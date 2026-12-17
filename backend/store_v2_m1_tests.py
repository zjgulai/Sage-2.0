"""Sage Store v2 M1 automated verification suite (TKT-01).

Covers:
1. Migration round-trip reversibility:
   - backend: 0024 -> 0023 -> 0024
   - desktop_governance: 0002 -> 0001 -> 0002 (including trigger/function teardown)
2. Append-only dual-lock on UD-04 governance ledger models (ORM + raw SQL triggers)
   and Store v2 0024 database integrity constraints.
3. Native Clean-Room 6-dimension OperatingScope validator + source forbidden-term scan.
4. D-64 synthetic fixture compliance, zero real-ASIN scan, and ORM seeding.
"""

import ast
from datetime import timedelta
import hashlib
from io import StringIO
import json
from pathlib import Path
import re
import uuid

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from .desktop_governance.models import (
    CapabilityCandidateRecord,
    CompetencyEvidenceRecord,
    ConnectorConnection,
    DutySlotEvent,
    KnowledgeBase,
)
from .models import (
    BillingAccount,
    Membership,
    StoreBetaAccess,
    StoreGapFeedback,
    StoreOfficialReviewRecord,
    StoreQuote,
    StoreRun,
    StoreRunMatterBinding,
    StoreWorkflow,
)
from .store_operating_scope import (
    ALLOWED_CHANNELS,
    OperatingScopeValidationError,
    canonical_scope_hash,
    canonical_scope_json,
    diff_operating_scope,
    is_subscope,
    serialize_operating_scope,
    validate_operating_scope,
)

BACKEND_DIR = Path(__file__).resolve().parent
OPERATING_SCOPE_PATH = BACKEND_DIR / 'store_operating_scope.py'
SYNTHETIC_FIXTURE_PATH = BACKEND_DIR / 'fixtures' / 'store_synthetic_v1.json'

STORE_V2_0024_TABLES = frozenset({
    'backend_storegapfeedback',
    'backend_storeaccessplan',
    'backend_storeaccessreceipt',
    'backend_storerunmatterbinding',
    'backend_storelifecycleexitticket',
    'backend_storeofficialreviewrecord',
})

UD04_0002_TABLES = frozenset({
    'desktop_governance_dutyslotevent',
    'desktop_governance_capabilitycandidaterecord',
    'desktop_governance_competencyevidencerecord',
})


def seed_synthetic_store_v1(fixture_data: dict) -> dict:
    """Seed D-64 synthetic tenants, governance records, and public gap registry rows."""
    user_model = get_user_model()
    accounts_by_key: dict[str, BillingAccount] = {}
    users_by_username: dict[str, object] = {}

    for tenant in fixture_data['tenants']:
        created_members: list[tuple[dict, object]] = []
        owner_user = None
        for member in tenant['members']:
            user, _ = user_model.objects.update_or_create(
                username=member['username'],
                defaults={'email': member['email']},
            )
            users_by_username[member['username']] = user
            created_members.append((member, user))
            if member['role'] == 'owner':
                owner_user = user

        account_defaults = {
            'kind': tenant['kind'],
            'name': tenant['name'],
            'personal_owner': owner_user if tenant['kind'] == 'personal' else None,
        }
        account, _ = BillingAccount.objects.update_or_create(
            id=uuid.UUID(tenant['account_id']),
            defaults=account_defaults,
        )
        accounts_by_key[tenant['tenant_key']] = account

        for member, user in created_members:
            Membership.objects.update_or_create(
                account=account,
                user=user,
                defaults={'role': member['role'], 'is_active': True},
            )

        for workflow_slug in tenant['beta_workflows']:
            workflow = StoreWorkflow.objects.get(pk=workflow_slug)
            StoreBetaAccess.objects.update_or_create(
                workflow=workflow,
                account=account,
            )

        gov_seed = tenant.get('desktop_governance_seed', {})
        for conn in gov_seed.get('connectors', []):
            ConnectorConnection.objects.update_or_create(
                account=account,
                connector_type=conn['connector_type'],
                external_account_id=conn['external_account_id'],
                defaults={
                    'connection_id': uuid.UUID(conn['connection_id']),
                    'display_name': conn['display_name'],
                    'config_state': conn['config_state'],
                    'auth_state': conn['auth_state'],
                    'runtime_state': conn['runtime_state'],
                    'permission_tier': conn['permission_tier'],
                },
            )
        for kb in gov_seed.get('knowledge_bases', []):
            KnowledgeBase.objects.update_or_create(
                base_id=uuid.UUID(kb['base_id']),
                defaults={
                    'account': account,
                    'name': kb['name'],
                    'scope': kb['scope'],
                    'owner_ref': str(account.id),
                    'access_tiers': kb['access_tiers'],
                    'document_count': kb['document_count'],
                },
            )

    seeded_gaps: list[StoreGapFeedback] = []
    scope_template = {
        'schema_version': '1.0',
        'brand': '*',
        'market': '*',
        'channel': ['amazon'],
        'product': '*',
        'period': {'mode': 'rolling_days', 'days': 30},
        'campaign': 'none',
    }
    scope_sha = canonical_scope_hash(validate_operating_scope(scope_template, forbid_real_asin=True))
    today = timezone.now().date()
    for idx, gap in enumerate(fixture_data.get('public_gap_registry_seed', []), start=1):
        client_req_id = uuid.UUID(f'00000000-0000-4000-8000-00000000090{idx}')
        actor_hash = hashlib.sha256(f"synthetic-seed-{gap['feedback_number']}".encode()).hexdigest()
        payload_hash = hashlib.sha256(gap['public_title_en'].encode()).hexdigest()
        row, _ = StoreGapFeedback.objects.update_or_create(
            feedback_number=gap['feedback_number'],
            defaults={
                'client_request_id': client_req_id,
                'actor_scope_hash': actor_hash,
                'idempotency_day': today,
                'payload_sha256': payload_hash,
                'gap_route': 'unsupplied',
                'attach_enterprise_data': False,
                'asset_kind': gap['asset_kind'],
                'business_domain': gap['business_domain'],
                'scenario_title': gap['public_title_zh'],
                'expected_outcome': gap['public_summary_zh'],
                'expected_deliverable': gap['public_title_zh'],
                'operating_scope_json': scope_template,
                'operating_scope_sha256': scope_sha,
                'registry_state': gap['registry_state'],
                'public_visible': gap['public_visible'],
                'public_title_zh': gap['public_title_zh'],
                'public_title_en': gap['public_title_en'],
                'public_summary_zh': gap['public_summary_zh'],
                'public_summary_en': gap['public_summary_en'],
                'boundary_reason': gap['boundary_reason'],
            },
        )
        seeded_gaps.append(row)

    return {
        'accounts': accounts_by_key,
        'users': users_by_username,
        'public_gaps': seeded_gaps,
    }


class StoreV2MigrationReversibilityTests(TransactionTestCase):
    """Verify round-trip reversible migrations on real test database schema."""

    def _restore_all_leaf_migrations(self) -> None:
        executor = MigrationExecutor(connection)
        targets = executor.loader.graph.leaf_nodes()
        plan = executor.migration_plan(targets)
        if plan:
            executor.migrate(targets, plan=plan)

    def _count_ud04_db_triggers_and_functions(self) -> tuple[int, int]:
        with connection.cursor() as cursor:
            if connection.vendor == 'postgresql':
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM pg_trigger t
                    JOIN pg_class c ON c.oid = t.tgrelid
                    WHERE NOT t.tgisinternal
                      AND t.tgname LIKE 'trg_immutable_%'
                      AND c.relname IN (
                          'desktop_governance_dutyslotevent',
                          'desktop_governance_capabilitycandidaterecord',
                          'desktop_governance_competencyevidencerecord'
                      );
                    """
                )
                trigger_count = cursor.fetchone()[0]
                cursor.execute(
                    "SELECT COUNT(*) FROM pg_proc WHERE proname = 'desktop_gov_immutable_guard';"
                )
                fn_count = cursor.fetchone()[0]
                return trigger_count, fn_count

            if connection.vendor == 'sqlite':
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM sqlite_master
                    WHERE type = 'trigger'
                      AND name LIKE 'trg_immutable_%';
                    """
                )
                trigger_count = cursor.fetchone()[0]
                return trigger_count, 0

            return 0, 0

    def test_migrations_check_dry_run_has_zero_drift(self):
        out = StringIO()
        call_command('makemigrations', check=True, dry_run=True, stdout=out, stderr=out)

    def test_backend_0024_round_trip_reversible(self):
        self.addCleanup(self._restore_all_leaf_migrations)

        initial_tables = set(connection.introspection.table_names())
        self.assertTrue(STORE_V2_0024_TABLES.issubset(initial_tables))
        self.assertIn('backend_storeworkflow', initial_tables)

        # Step 1: 0024 -> 0023
        backward_executor = MigrationExecutor(connection)
        backward_targets = [('backend', '0023_store_v13_voc_workflows')]
        backward_plan = backward_executor.migration_plan(backward_targets)
        self.assertTrue(backward_plan)
        backward_executor.migrate(backward_targets, plan=backward_plan)

        after_rollback_tables = set(connection.introspection.table_names())
        self.assertTrue(STORE_V2_0024_TABLES.isdisjoint(after_rollback_tables))
        # Existing Store tables remain completely intact.
        for legacy_table in ('backend_storeworkflow', 'backend_storequote', 'backend_storerun', 'backend_storeapikey'):
            self.assertIn(legacy_table, after_rollback_tables)

        # Step 2: 0023 -> 0024
        forward_executor = MigrationExecutor(connection)
        forward_targets = [('backend', '0024_store_v2_catalog_gaps_access')]
        forward_plan = forward_executor.migration_plan(forward_targets)
        self.assertTrue(forward_plan)
        forward_executor.migrate(forward_targets, plan=forward_plan)

        restored_tables = set(connection.introspection.table_names())
        self.assertTrue(STORE_V2_0024_TABLES.issubset(restored_tables))

        class _ProbeRollback(Exception):
            pass

        try:
            with transaction.atomic():
                row = StoreGapFeedback.objects.create(
                    feedback_number='GAP-20261217-RT01',
                    client_request_id=uuid.uuid4(),
                    actor_scope_hash='a' * 64,
                    idempotency_day=timezone.now().date(),
                    payload_sha256='b' * 64,
                    gap_route='unsupplied',
                    attach_enterprise_data=False,
                    asset_kind='workflow',
                    business_domain='产品与创新',
                    scenario_title='Synthetic round-trip migration check',
                    expected_outcome='Structured report.',
                    operating_scope_json={'schema_version': '1.0'},
                    operating_scope_sha256='c' * 64,
                )
                self.assertEqual(row.registry_state, 'evaluating')
                raise _ProbeRollback()
        except _ProbeRollback:
            pass

    def test_desktop_governance_0002_round_trip_reversible(self):
        self.addCleanup(self._restore_all_leaf_migrations)

        initial_tables = set(connection.introspection.table_names())
        self.assertTrue(UD04_0002_TABLES.issubset(initial_tables))
        initial_triggers, initial_fns = self._count_ud04_db_triggers_and_functions()
        if connection.vendor == 'postgresql':
            self.assertEqual((initial_triggers, initial_fns), (3, 1))
        elif connection.vendor == 'sqlite':
            self.assertEqual(initial_triggers, 6)

        # Step 1: 0002 -> 0001
        backward_executor = MigrationExecutor(connection)
        backward_targets = [('desktop_governance', '0001_initial')]
        backward_plan = backward_executor.migration_plan(backward_targets)
        self.assertTrue(backward_plan)
        backward_executor.migrate(backward_targets, plan=backward_plan)

        after_rollback_tables = set(connection.introspection.table_names())
        self.assertTrue(UD04_0002_TABLES.isdisjoint(after_rollback_tables))
        self.assertIn('desktop_governance_connectorconnection', after_rollback_tables)
        rolled_back_triggers, rolled_back_fns = self._count_ud04_db_triggers_and_functions()
        self.assertEqual((rolled_back_triggers, rolled_back_fns), (0, 0))

        # Step 2: 0001 -> 0002
        forward_executor = MigrationExecutor(connection)
        forward_targets = [('desktop_governance', '0002_ud04_capability_ledger')]
        forward_plan = forward_executor.migration_plan(forward_targets)
        self.assertTrue(forward_plan)
        forward_executor.migrate(forward_targets, plan=forward_plan)

        restored_tables = set(connection.introspection.table_names())
        self.assertTrue(UD04_0002_TABLES.issubset(restored_tables))
        restored_triggers, restored_fns = self._count_ud04_db_triggers_and_functions()
        if connection.vendor == 'postgresql':
            self.assertEqual((restored_triggers, restored_fns), (3, 1))
        elif connection.vendor == 'sqlite':
            self.assertEqual(restored_triggers, 6)

        class _TriggerProbeRollback(Exception):
            pass

        try:
            with transaction.atomic():
                candidate = CapabilityCandidateRecord.objects.create(
                    candidate_ref='workflow:content-review@1.3.0',
                    asset_kind='workflow',
                    slug='content-review',
                    capability_standard_version='1.2.0',
                    solution_release_version='1.3.0',
                    engine_interface_version='mcp-review-v1',
                    admission_state='published',
                    manifest_sha256='c' * 64,
                )
                with self.assertRaises(DatabaseError), transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(
                            'DELETE FROM desktop_governance_capabilitycandidaterecord WHERE candidate_ref = %s',
                            [candidate.candidate_ref],
                        )
                self.assertEqual(CapabilityCandidateRecord.objects.count(), 1)
                raise _TriggerProbeRollback()
        except _TriggerProbeRollback:
            pass


class StoreV2AppendOnlyAndConstraintTests(TestCase):
    """Verify UD-04 ORM + DB trigger dual-lock and 0024 CheckConstraints."""

    def setUp(self):
        user_model = get_user_model()
        self.user_a = user_model.objects.create_user(username='syn_actor_a')
        self.user_b = user_model.objects.create_user(username='syn_actor_b')
        self.user_c = user_model.objects.create_user(username='syn_actor_c')
        self.account = BillingAccount.objects.create(
            kind='business',
            name='Synthetic Governance Corp',
        )
        self.duty_event = DutySlotEvent.objects.create(
            account=self.account,
            slot_id=uuid.uuid4(),
            sequence_no=1,
            business_domain_id='产品与创新',
            event_type='slot_defined',
            operating_scope_json={'schema_version': '1.0'},
            operating_scope_sha256='1' * 64,
            bound_candidate_ref='workflow:content-review@1.3.0',
            prev_event_hash='',
            event_hash='2' * 64,
            actor_user=self.user_a,
        )
        self.candidate = CapabilityCandidateRecord.objects.create(
            candidate_ref='workflow:content-review@1.3.0',
            asset_kind='workflow',
            slug='content-review',
            capability_standard_version='1.2.0',
            solution_release_version='1.3.0',
            engine_interface_version='mcp-review-v1',
            admission_state='published',
            manifest_sha256='3' * 64,
        )
        self.evidence = CompetencyEvidenceRecord.objects.create(
            candidate_ref='workflow:content-review@1.3.0',
            evidence_kind='d64_synthetic_benchmark',
            verdict='passed',
            artifact_sha256='4' * 64,
            public_summary_zh='合成基准核验通过',
            public_summary_en='Synthetic benchmark passed',
            verifier_role='independent_verifier',
        )

    def test_ud04_orm_layer_blocks_save_update_and_delete(self):
        cases = (
            (DutySlotEvent, self.duty_event, 'bound_candidate_ref', 'tampered'),
            (CapabilityCandidateRecord, self.candidate, 'admission_state', 'withdrawn'),
            (CompetencyEvidenceRecord, self.evidence, 'verdict', 'failed'),
        )
        for model_cls, instance, field_name, new_val in cases:
            with self.subTest(model=model_cls.__name__):
                setattr(instance, field_name, new_val)
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    instance.save()
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    instance.save(update_fields=[field_name])
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    instance.save(force_update=True)
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    instance.delete()
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    model_cls.objects.filter(pk=instance.pk).update(**{field_name: new_val})
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    model_cls.objects.filter(pk=instance.pk).delete()
                with self.assertRaisesMessage(ValueError, 'IMMUTABLE_GOVERNANCE_LEDGER'):
                    model_cls.objects.bulk_update([instance], [field_name])

    def test_ud04_db_trigger_blocks_raw_sql_update_and_delete(self):
        sql_cases = (
            (
                'desktop_governance_dutyslotevent',
                "UPDATE desktop_governance_dutyslotevent SET bound_candidate_ref = 'tampered' WHERE event_hash = %s",
                'DELETE FROM desktop_governance_dutyslotevent WHERE event_hash = %s',
                self.duty_event.event_hash,
                DutySlotEvent,
            ),
            (
                'desktop_governance_capabilitycandidaterecord',
                "UPDATE desktop_governance_capabilitycandidaterecord SET admission_state = 'withdrawn' WHERE candidate_ref = %s",
                'DELETE FROM desktop_governance_capabilitycandidaterecord WHERE candidate_ref = %s',
                self.candidate.candidate_ref,
                CapabilityCandidateRecord,
            ),
            (
                'desktop_governance_competencyevidencerecord',
                "UPDATE desktop_governance_competencyevidencerecord SET verdict = 'failed' WHERE artifact_sha256 = %s",
                'DELETE FROM desktop_governance_competencyevidencerecord WHERE artifact_sha256 = %s',
                self.evidence.artifact_sha256,
                CompetencyEvidenceRecord,
            ),
        )
        for table_name, update_sql, delete_sql, param, model_cls in sql_cases:
            with self.subTest(table=table_name):
                with self.assertRaises(DatabaseError) as upd_ctx, transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(update_sql, [param])
                self.assertIn('IMMUTABLE_GOVERNANCE_LEDGER', str(upd_ctx.exception))

                with self.assertRaises(DatabaseError) as del_ctx, transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(delete_sql, [param])
                self.assertIn('IMMUTABLE_GOVERNANCE_LEDGER', str(del_ctx.exception))
                self.assertEqual(model_cls.objects.count(), 1)

    def test_store_v2_0024_database_constraints(self):
        today = timezone.now().date()
        # 1. StoreGapFeedback: non-unsupplied route rejected
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreGapFeedback.objects.create(
                feedback_number='GAP-20261217-BAD1',
                client_request_id=uuid.uuid4(),
                actor_scope_hash='e' * 64,
                idempotency_day=today,
                payload_sha256='f' * 64,
                gap_route='unconnected',
                attach_enterprise_data=False,
                asset_kind='workflow',
                business_domain='渠道经营',
                scenario_title='invalid route',
                expected_outcome='none',
                operating_scope_json={},
                operating_scope_sha256='a' * 64,
            )

        # 2. StoreGapFeedback: attach_enterprise_data=True rejected
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreGapFeedback.objects.create(
                feedback_number='GAP-20261217-BAD2',
                client_request_id=uuid.uuid4(),
                actor_scope_hash='e' * 64,
                idempotency_day=today,
                payload_sha256='f' * 64,
                gap_route='unsupplied',
                attach_enterprise_data=True,
                asset_kind='workflow',
                business_domain='渠道经营',
                scenario_title='enterprise data leak attempt',
                expected_outcome='none',
                operating_scope_json={},
                operating_scope_sha256='a' * 64,
            )

        # 3. StoreGapFeedback: not_undertaken without boundary_reason rejected
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreGapFeedback.objects.create(
                feedback_number='GAP-20261217-BAD3',
                client_request_id=uuid.uuid4(),
                actor_scope_hash='e' * 64,
                idempotency_day=today,
                payload_sha256='f' * 64,
                gap_route='unsupplied',
                attach_enterprise_data=False,
                asset_kind='workflow',
                business_domain='渠道经营',
                scenario_title='missing boundary reason',
                expected_outcome='none',
                operating_scope_json={},
                operating_scope_sha256='a' * 64,
                registry_state='not_undertaken',
                boundary_reason='',
            )

        # 4. StoreOfficialReviewRecord: three-role Separation of Duties enforced
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreOfficialReviewRecord.objects.create(
                review_number='REV-20261217-SOD1',
                candidate_slug='content-review',
                asset_kind='workflow',
                capability_standard_version='1.2.0',
                solution_release_version='1.3.0',
                engine_interface_version='mcp-review-v1',
                submitted_by=self.user_a,
                verified_by=self.user_a,
            )

        valid_review = StoreOfficialReviewRecord.objects.create(
            review_number='REV-20261217-OK01',
            candidate_slug='content-review',
            asset_kind='workflow',
            capability_standard_version='1.2.0',
            solution_release_version='1.3.0',
            engine_interface_version='mcp-review-v1',
            submitted_by=self.user_a,
            verified_by=self.user_b,
            decided_by=self.user_c,
            verdict='publish',
        )
        self.assertEqual(valid_review.verdict, 'publish')

        # 5. StoreRunMatterBinding: no rerun, zero extra charge, requires independent acceptance
        now = timezone.now()
        workflow = StoreWorkflow.objects.get(pk='content-review')
        quote = StoreQuote.objects.create(
            code='QTM10001',
            account=self.account,
            workflow=workflow,
            source='web',
            created_by=self.user_a,
            category='家居',
            units=1,
            unit_price=10,
            list_max=10,
            max_credits=10,
            expires_at=now + timedelta(hours=1),
        )
        run = StoreRun.objects.create(
            number='SR-20261217-M101',
            account=self.account,
            workflow=workflow,
            quote=quote,
            source='web',
            started_by=self.user_a,
            state='delivered',
            category='家居',
            unit_price=10,
            units=1,
            retain_until=now + timedelta(days=30),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreRunMatterBinding.objects.create(
                run=run,
                account=self.account,
                matter_ref='M-204',
                bound_by=self.user_a,
                re_executed=True,
            )


class CleanRoomOperatingScopeTests(TestCase):
    """Verify WP-D01-06 native 6-dimension OperatingScope validator & Clean-Room source rules."""

    def _base_scope_dict(self) -> dict:
        return {
            'schema_version': '1.0',
            'brand': ['zeta_lab', 'aurora_syn'],
            'market': ['US', 'DE'],
            'channel': ['shopify', 'amazon'],
            'product': [' SYN0000102 ', 'SYN0000101'],
            'period': {'mode': 'rolling_days', 'days': 90},
            'campaign': ['q4_bfcm_syn', 'always_on_syn'],
        }

    def test_source_file_has_zero_forbidden_terms_and_pure_stdlib_imports(self):
        source_text = OPERATING_SCOPE_PATH.read_text(encoding='utf-8')
        prov_a_hits = re.findall('B' + 'OS', source_text, flags=re.IGNORECASE)
        prov_b_hits = re.findall('S' + 'RC[-_]?015', source_text, flags=re.IGNORECASE)
        self.assertEqual(len(prov_a_hits), 0, f'Forbidden substring found: {prov_a_hits}')
        self.assertEqual(len(prov_b_hits), 0, f'Forbidden identifier found: {prov_b_hits}')

        tree = ast.parse(source_text, filename=str(OPERATING_SCOPE_PATH))
        allowed_modules = {'dataclasses', 'datetime', 'hashlib', 'json', 're', 'typing'}
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, 'Relative imports are forbidden in store_operating_scope.py')
                if node.module:
                    imported_modules.add(node.module.split('.')[0])
        self.assertTrue(
            imported_modules.issubset(allowed_modules),
            f'Disallowed imports detected: {imported_modules - allowed_modules}',
        )

    def test_valid_6d_scopes_normalization_and_canonical_hash(self):
        raw_a = self._base_scope_dict()
        scope_a = validate_operating_scope(raw_a, forbid_real_asin=True)
        self.assertEqual(scope_a.brand, ('aurora_syn', 'zeta_lab'))
        self.assertEqual(scope_a.market, ('DE', 'US'))
        self.assertEqual(scope_a.channel, ('amazon', 'shopify'))
        self.assertEqual(scope_a.product, ('SYN0000101', 'SYN0000102'))
        self.assertEqual(scope_a.campaign, ('always_on_syn', 'q4_bfcm_syn'))

        # Reversed input order must yield identical canonical JSON and SHA-256 digest.
        raw_b = {
            'schema_version': '1.0',
            'brand': ['aurora_syn', 'zeta_lab'],
            'market': ['DE', 'US'],
            'channel': ['amazon', 'shopify'],
            'product': ['SYN0000101', 'SYN0000102'],
            'period': {'mode': 'rolling_days', 'days': 90},
            'campaign': ['always_on_syn', 'q4_bfcm_syn'],
        }
        scope_b = validate_operating_scope(raw_b, forbid_real_asin=True)
        self.assertEqual(scope_a, scope_b)
        self.assertEqual(canonical_scope_json(scope_a), canonical_scope_json(scope_b))
        digest = canonical_scope_hash(scope_a)
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(digest, canonical_scope_hash(scope_b))

        # Round-trip serialize -> validate identity across all 3 period modes + wildcards.
        variants = [
            serialize_operating_scope(scope_a),
            {
                'schema_version': '1.0',
                'brand': '*',
                'market': '*',
                'channel': list(ALLOWED_CHANNELS),
                'product': '*',
                'period': {'mode': 'unbounded'},
                'campaign': '*',
            },
            {
                'schema_version': '1.0',
                'brand': ['harbor_syn'],
                'market': ['JP'],
                'channel': ['youtube'],
                'product': ['SYN0000103'],
                'period': {
                    'mode': 'date_range',
                    'start_date': '2026-01-01',
                    'end_date': '2026-12-31',
                },
                'campaign': 'none',
            },
        ]
        for payload in variants:
            parsed = validate_operating_scope(payload, forbid_real_asin=True)
            reparsed = validate_operating_scope(serialize_operating_scope(parsed), forbid_real_asin=True)
            self.assertEqual(parsed, reparsed)

    def test_subscope_containment_and_privilege_expansion_diff(self):
        granted = validate_operating_scope({
            'schema_version': '1.0',
            'brand': ['aurora_syn', 'harbor_syn'],
            'market': ['DE', 'JP', 'US'],
            'channel': ['amazon', 'shopify', 'youtube'],
            'product': '*',
            'period': {'mode': 'rolling_days', 'days': 90},
            'campaign': '*',
        })
        narrower = validate_operating_scope({
            'schema_version': '1.0',
            'brand': ['aurora_syn'],
            'market': ['US'],
            'channel': ['amazon'],
            'product': ['SYN0000101'],
            'period': {'mode': 'rolling_days', 'days': 30},
            'campaign': 'none',
        })
        self.assertTrue(is_subscope(narrower, granted))
        self.assertFalse(is_subscope(granted, narrower))

        diff_narrow = diff_operating_scope(granted, narrower)
        self.assertFalse(diff_narrow['is_expansion'])
        self.assertEqual(diff_narrow['expanded_dimensions'], [])
        self.assertEqual(
            diff_narrow['narrowed_dimensions'],
            ['brand', 'market', 'channel', 'product', 'period', 'campaign'],
        )

        expanded = validate_operating_scope({
            'schema_version': '1.0',
            'brand': ['aurora_syn'],
            'market': ['GB', 'US'],
            'channel': ['amazon'],
            'product': ['SYN0000101'],
            'period': {'mode': 'rolling_days', 'days': 180},
            'campaign': 'none',
        })
        diff_exp = diff_operating_scope(granted, expanded)
        self.assertTrue(diff_exp['is_expansion'])
        self.assertEqual(diff_exp['expanded_dimensions'], ['market', 'period'])

        # Cross-mode period (rolling_days vs date_range) is conservatively non-subscope.
        fixed_range = validate_operating_scope({
            'schema_version': '1.0',
            'brand': ['aurora_syn'],
            'market': ['US'],
            'channel': ['amazon'],
            'product': ['SYN0000101'],
            'period': {'mode': 'date_range', 'start_date': '2026-11-01', 'end_date': '2026-11-15'},
            'campaign': 'none',
        })
        self.assertFalse(is_subscope(fixed_range, granted))

    def test_rejects_missing_extra_overlong_illegal_secret_and_real_asin(self):
        base = self._base_scope_dict()

        # Non-dict root
        with self.assertRaises(OperatingScopeValidationError) as ctx:
            validate_operating_scope(['not', 'a', 'dict'])  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.reason_code, 'INVALID_CONTAINER_TYPE')

        # Missing dimension
        missing_market = dict(base)
        del missing_market['market']
        with self.assertRaises(OperatingScopeValidationError) as ctx:
            validate_operating_scope(missing_market)
        self.assertEqual(ctx.exception.reason_code, 'UNKNOWN_OR_MISSING_DIMENSION')

        # Extra unknown dimension
        with_extra = {**base, 'tenant_secret': '123'}
        with self.assertRaises(OperatingScopeValidationError) as ctx:
            validate_operating_scope(with_extra)
        self.assertEqual(ctx.exception.reason_code, 'UNKNOWN_OR_MISSING_DIMENSION')

        # Invalid schema_version
        with self.assertRaises(OperatingScopeValidationError) as ctx:
            validate_operating_scope({**base, 'schema_version': '2.0'})
        self.assertEqual(ctx.exception.reason_code, 'UNSUPPORTED_SCHEMA_VERSION')

        # Over-length tokens & over-cardinality lists
        invalid_payloads = [
            ({**base, 'brand': []}, 'brand', 'CARDINALITY_OUT_OF_RANGE'),
            ({**base, 'brand': [f'brand_{i:02d}' for i in range(51)]}, 'brand', 'CARDINALITY_OUT_OF_RANGE'),
            ({**base, 'brand': ['a' * 65]}, 'brand', 'INVALID_BRAND_TOKEN'),
            ({**base, 'brand': ['UpperBrand']}, 'brand', 'INVALID_BRAND_TOKEN'),
            ({**base, 'brand': ['dup_brand', 'dup_brand']}, 'brand', 'DUPLICATE_ITEMS'),
            ({**base, 'market': ['XX']}, 'market', 'INVALID_MARKET_CODE'),
            ({**base, 'market': ['UK']}, 'market', 'INVALID_MARKET_CODE'),
            ({**base, 'market': ['us']}, 'market', 'INVALID_MARKET_CODE'),
            ({**base, 'channel': ['ebay']}, 'channel', 'UNSUPPORTED_CHANNEL'),
            ({**base, 'product': ['p' * 121]}, 'product', 'INVALID_PRODUCT_TOKEN'),
            ({**base, 'product': ['bad<script>']}, 'product', 'INVALID_PRODUCT_TOKEN'),
            ({**base, 'product': ['../etc/passwd']}, 'product', 'INVALID_PRODUCT_TOKEN'),
            ({**base, 'product': ['sk-live-secret123456']}, 'product', 'SENSITIVE_TOKEN_DETECTED'),
            ({**base, 'campaign': ['Bearer eyJhbGciOiJIUzI1NiJ9']}, 'campaign', 'INVALID_CAMPAIGN_TOKEN'),
            ({**base, 'campaign': ['sk-proj-1234567890']}, 'campaign', 'SENSITIVE_TOKEN_DETECTED'),
            ({**base, 'campaign': ['*']}, 'campaign', 'RESERVED_CAMPAIGN_SENTINEL_IN_LIST'),
            ({**base, 'campaign': ['none']}, 'campaign', 'RESERVED_CAMPAIGN_SENTINEL_IN_LIST'),
            ({**base, 'period': {'mode': 'rolling_days', 'days': True}}, 'period', 'ROLLING_DAYS_OUT_OF_RANGE'),
            ({**base, 'period': {'mode': 'rolling_days', 'days': 0}}, 'period', 'ROLLING_DAYS_OUT_OF_RANGE'),
            ({**base, 'period': {'mode': 'rolling_days', 'days': 367}}, 'period', 'ROLLING_DAYS_OUT_OF_RANGE'),
            ({**base, 'period': {'mode': 'unbounded', 'days': 30}}, 'period', 'FORBIDDEN_PERIOD_PARAMETERS'),
            (
                {**base, 'period': {'mode': 'date_range', 'start_date': '2026-12-10', 'end_date': '2026-12-01'}},
                'period',
                'INVERTED_DATE_RANGE',
            ),
            (
                {**base, 'period': {'mode': 'date_range', 'start_date': '2024-01-01', 'end_date': '2026-12-31'}},
                'period',
                'DATE_RANGE_SPAN_EXCEEDED',
            ),
            (
                {**base, 'period': {'mode': 'date_range', 'start_date': '2026-02-30', 'end_date': '2026-03-01'}},
                'period',
                'INVALID_PERIOD_DATE',
            ),
        ]
        for bad_payload, expected_field, expected_code in invalid_payloads:
            with self.subTest(field=expected_field, code=expected_code):
                with self.assertRaises(OperatingScopeValidationError) as ctx:
                    validate_operating_scope(bad_payload)
                self.assertEqual(ctx.exception.field, expected_field)
                self.assertEqual(ctx.exception.reason_code, expected_code)
                self.assertEqual(ctx.exception.to_dict()['error'], 'INVALID_OPERATING_SCOPE')

        # Real Amazon ASIN rejected when forbid_real_asin=True
        with self.assertRaises(OperatingScopeValidationError) as asin_ctx:
            validate_operating_scope({**base, 'product': ['B08N5WRWNW']}, forbid_real_asin=True)
        self.assertEqual(asin_ctx.exception.field, 'product')
        self.assertEqual(asin_ctx.exception.reason_code, 'REAL_ASIN_FORBIDDEN')


class SyntheticFixtureComplianceTests(TestCase):
    """Verify D-64 synthetic fixture purity, zero real ASIN, and ORM seeding."""

    def test_store_synthetic_v1_json_purity_and_zero_real_asin(self):
        raw_text = SYNTHETIC_FIXTURE_PATH.read_text(encoding='utf-8')
        asin_matches = re.findall(r'\bB0[A-Z0-9]{8}\b', raw_text, flags=re.IGNORECASE)
        self.assertEqual(len(asin_matches), 0, f'Real ASIN detected in synthetic fixture: {asin_matches}')

        data = json.loads(raw_text)
        self.assertIs(data.get('synthetic'), True)
        self.assertEqual(data.get('fixture_standard'), 'D-64-v1')
        self.assertEqual(len(data['tenants']), 2)
        self.assertEqual({t['kind'] for t in data['tenants']}, {'business', 'personal'})
        self.assertEqual(len(data['instances']), 3)
        self.assertEqual(len(data['public_gap_registry_seed']), 2)

        for tenant in data['tenants']:
            self.assertIs(tenant.get('synthetic'), True)
            for member in tenant['members']:
                self.assertIs(member.get('synthetic'), True)
                self.assertTrue(member['email'].endswith('@synthetic.sage.invalid'))
            gov = tenant['desktop_governance_seed']
            self.assertIs(gov.get('synthetic'), True)
            for conn in gov['connectors']:
                self.assertIs(conn.get('synthetic'), True)
            for kb in gov['knowledge_bases']:
                self.assertIs(kb.get('synthetic'), True)

        for instance in data['instances']:
            self.assertIs(instance.get('synthetic'), True)
            scope = validate_operating_scope(instance['operating_scope'], forbid_real_asin=True)
            self.assertEqual(scope.schema_version, '1.0')

        for gap in data['public_gap_registry_seed']:
            self.assertIs(gap.get('synthetic'), True)
            if gap['registry_state'] == 'not_undertaken':
                self.assertTrue(gap['boundary_reason'].strip())

    def test_seed_synthetic_fixture_into_orm_models(self):
        data = json.loads(SYNTHETIC_FIXTURE_PATH.read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(data)
        self.assertEqual(len(seeded['accounts']), 2)
        self.assertEqual(len(seeded['users']), 3)
        self.assertEqual(len(seeded['public_gaps']), 2)
        self.assertEqual(
            ConnectorConnection.objects.filter(account=seeded['accounts']['tenant_syn_01']).count(),
            1,
        )
        self.assertEqual(
            KnowledgeBase.objects.filter(account=seeded['accounts']['tenant_syn_01']).count(),
            1,
        )
        self.assertEqual(
            StoreBetaAccess.objects.filter(account=seeded['accounts']['tenant_syn_01']).count(),
            3,
        )
