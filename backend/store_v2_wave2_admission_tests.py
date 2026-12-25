"""Wave 2 (W2-1) supply admission gate, signed .sagepack/SKILL.md delivery, [5,5,6] bundles & Bearer 400/429 tests."""

from __future__ import annotations

import copy
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
from unittest import mock, skipUnless

from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth, store_catalog
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, ConnectorConnection
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreWorkflow
from .store_v2_access import sign_access_plan_payload, verify_access_plan_signature
from .store_v2_registry import REGISTRY_BY_SLUG, SOLUTION_BUNDLES
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_supply_admission import (
    OfficialReviewPublishRequiredError,
    assert_supply_activation_enabled,
    verify_published_review_gate,
)
from .store_v2_wave2_bundles import canonical_json_bytes, reset_ephemeral_test_signing_key
from .store_v2_wave2_bundles import verify_sagepack_bundle
from .store_v2_wave2_bundles import Encoding, PublicFormat  # re-exported crypto enums
from . import store_v2_wave2_bundles

DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
ACCESS_PLAN_SCHEMA_PATH = CONTRACTS_DIR / 'sage-access-plan-v1.schema.json'
SEAT_BINDINGS_PATH = CONTRACTS_DIR / 'bindings' / 'seat-bindings.v1.json'
SANITIZATION_RULES_PATH = CONTRACTS_DIR / 'sage-d04-05-seller-sanitization-v1.json'
CONTRACTS_AVAILABLE = (
    ACCESS_PLAN_SCHEMA_PATH.is_file()
    and SEAT_BINDINGS_PATH.is_file()
    and SANITIZATION_RULES_PATH.is_file()
)
REQUIRE_CONTRACTS = (
    os.environ.get('CI', '').lower() == 'true'
    or os.environ.get('SAGE_REQUIRE_CONTRACTS') == '1'
)
if REQUIRE_CONTRACTS and not CONTRACTS_AVAILABLE:
    raise AssertionError(
        f'SOUL_CONTRACTS_REQUIRED_IN_CI: missing Wave 2 Soul contracts at {CONTRACTS_DIR}'
    )
SKIP_REASON = f'shared contract home not found at {CONTRACTS_DIR}'

SAMPLE_SCOPE = {
    'schema_version': '1.0',
    'brand': ['lute_home_demo'],
    'market': ['DE'],
    'channel': ['amazon', 'shopify'],
    'product': ['SYN0000101'],
    'period': {'mode': 'rolling_days', 'days': 30},
    'campaign': 'none',
}


def _validate_schema_node(value: object, node: dict, defs: dict, path: str = '$') -> list[str]:
    """Pure-stdlib Draft 2020-12 validator covering all keywords in sage-access-plan-v1.schema.json."""
    errors: list[str] = []
    if '$ref' in node:
        ref_name = node['$ref'].split('/')[-1]
        errors.extend(_validate_schema_node(value, defs[ref_name], defs, path))
    if 'const' in node and value != node['const']:
        errors.append(f"{path}: expected const {node['const']!r}, got {value!r}")
    if 'enum' in node and value not in node['enum']:
        errors.append(f"{path}: {value!r} not in enum {node['enum']!r}")
    expected_type = node.get('type')
    if expected_type == 'object':
        if not isinstance(value, dict):
            return [*errors, f'{path}: expected object']
        for req in node.get('required', ()):
            if req not in value:
                errors.append(f'{path}: missing required key {req!r}')
        props = node.get('properties', {})
        if node.get('additionalProperties') is False:
            extra = set(value.keys()) - set(props.keys())
            if extra:
                errors.append(f'{path}: unexpected additional keys {sorted(extra)!r}')
        for k, v in value.items():
            if k in props:
                errors.extend(_validate_schema_node(v, props[k], defs, f'{path}.{k}'))
    elif expected_type == 'array':
        if not isinstance(value, list):
            return [*errors, f'{path}: expected array']
        if 'minItems' in node and len(value) < node['minItems']:
            errors.append(f'{path}: length {len(value)} < minItems')
        if 'maxItems' in node and len(value) > node['maxItems']:
            errors.append(f'{path}: length {len(value)} > maxItems')
        if 'items' in node:
            for idx, item in enumerate(value):
                errors.extend(_validate_schema_node(item, node['items'], defs, f'{path}[{idx}]'))
    elif expected_type == 'string':
        if not isinstance(value, str):
            return [*errors, f'{path}: expected string']
        if 'minLength' in node and len(value) < node['minLength']:
            errors.append(f'{path}: len < minLength')
        if 'maxLength' in node and len(value) > node['maxLength']:
            errors.append(f'{path}: len > maxLength')
        if 'pattern' in node and not re.search(node['pattern'], value):
            errors.append(f"{path}: {value!r} does not match {node['pattern']!r}")
    elif expected_type == 'boolean' and type(value) is not bool:
        errors.append(f'{path}: expected boolean')
    for sub in node.get('allOf', ()):
        errors.extend(_validate_schema_node(value, sub, defs, path))
    if 'not' in node and not _validate_schema_node(value, node['not'], defs, path):
        errors.append(f"{path}: matched forbidden 'not' schema")
    return errors


def _five_gates_payload(*, all_passed: bool = True) -> dict:
    return {
        'gates_checklist': {
            'gate_1_contract_and_pricing': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Three-version contract and Clean-Room scan verified 0 hits.',
            },
            'gate_2_clean_room_provenance': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Zero customer brand or real SKU provenance verified.',
            },
            'gate_3_d64_synthetic_fixture': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Synthetic benchmark SYN0000101-103 positive and zero-charge cases passed.',
            },
            'gate_4_cost_quota_and_appeal': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Daily quota ceiling, ledger isolation, and 3-day appeal refund verified.',
            },
            'gate_5_d04_05_seller_redaction': {
                'passed': all_passed,
                'status': 'passed' if all_passed else 'failed',
                'evidence': '18 seller sanitization rules scanned across public DTOs.',
            },
        }
    }


def _staff_client(user) -> tuple[Client, dict[str, str]]:
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    csrf_token = client.get('/api/auth/session').json()['csrf_token']
    return client, {'HTTP_X_CSRFTOKEN': csrf_token}


def _publish_via_three_staff(
    testcase: TestCase,
    *,
    producer,
    verifier,
    publisher,
    slug: str,
    asset_kind: str,
    cap_ver: str = '1.0.0',
    sol_ver: str = '1.0.0',
    eng_ver: str = 'sage-pack-v1',
) -> str:
    c_prod, h_prod = _staff_client(producer)
    created = c_prod.post(
        '/api/store/internal/official/reviews',
        data=json.dumps({
            'candidate_slug': slug,
            'asset_kind': asset_kind,
            'capability_standard_version': cap_ver,
            'solution_release_version': sol_ver,
            'engine_interface_version': eng_ver,
            'submission_notes': f'Clean-Room synthetic fixture SYN0000101 verification for {slug}.',
        }),
        content_type='application/json',
        **h_prod,
    )
    testcase.assertEqual(created.status_code, 201, created.content)
    review_number = created.json()['review']['review_number']

    # Producer attempting self-verification must be blocked by SoD
    sod_violation = c_prod.post(
        f'/api/store/internal/official/reviews/{review_number}/verify',
        data=json.dumps(_five_gates_payload()),
        content_type='application/json',
        **h_prod,
    )
    testcase.assertEqual(
        (sod_violation.status_code, sod_violation.json()['error']['code']),
        (409, 'SEPARATION_OF_DUTIES_VIOLATION'),
    )

    c_ver, h_ver = _staff_client(verifier)
    verified = c_ver.post(
        f'/api/store/internal/official/reviews/{review_number}/verify',
        data=json.dumps(_five_gates_payload()),
        content_type='application/json',
        **h_ver,
    )
    testcase.assertEqual(verified.status_code, 200, verified.content)
    testcase.assertEqual(verified.json()['review']['verdict'], 'verified_ready')

    c_pub, h_pub = _staff_client(publisher)
    decided = c_pub.post(
        f'/api/store/internal/official/reviews/{review_number}/decide',
        data=json.dumps({
            'verdict': 'publish',
            'decision_reason': f'Wave 2 official 5-gate admission approved for {slug}.',
        }),
        content_type='application/json',
        **h_pub,
    )
    testcase.assertEqual(decided.status_code, 200, decided.content)
    testcase.assertEqual(decided.json()['review']['verdict'], 'publish')
    return review_number


class StoreWave2AdmissionIronGateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='w2_producer', email='prod@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='w2_verifier', email='ver@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='w2_publisher', email='pub@example.test', is_staff=True)
        cls.seller = user_model.objects.create_user(username='w2_seller', email='seller@example.test')
        cls.account = BillingAccount.objects.create(kind='business', name='Wave2 沙盒卖家测试店')
        Membership.objects.create(account=cls.account, user=cls.seller, role='owner', is_active=True)

    def test_commercial_billing_switches_remain_default_false(self):
        self.assertFalse(settings.BILLING_SALES_ENABLED)
        self.assertFalse(settings.BILLING_CREDITS_PURCHASE_ENABLED)
        self.assertFalse(settings.BILLING_ALIPAY_LIVE_ENABLED)
        self.assertFalse(settings.BILLING_WECHAT_LIVE_ENABLED)
        for name in (
            'BILLING_SALES_ENABLED', 'BILLING_RENEWAL_CHARGING_ENABLED',
            'BILLING_ALIPAY_LIVE_ENABLED', 'BILLING_ALIPAY_LIVE_REFUND_ENABLED',
            'BILLING_WECHAT_LIVE_ENABLED', 'BILLING_WECHAT_LIVE_REFUND_ENABLED',
            'BILLING_CREDITS_PURCHASE_ENABLED', 'BILLING_SEAT_PURCHASE_ENABLED',
            'STORE_WORKFLOW_LIVE_CHARGE_ENABLED',
        ):
            with self.subTest(setting=name):
                self.assertIs(getattr(settings, name), False)

    def test_store_v2_access_live_deduction_reads_hard_locked_setting(self):
        from . import store_v2_access
        member = Membership.objects.get(account=self.account, user=self.seller)
        reuse_diff, _ = store_v2_access._compute_reuse_and_sanbao_mapping(self.account, member, [])
        self.assertFalse(reuse_diff['quota_impact']['live_deduction_enabled'])
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)
        with override_settings(STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True):
            reuse_diff, _ = store_v2_access._compute_reuse_and_sanbao_mapping(self.account, member, [])
            self.assertTrue(reuse_diff['quota_impact']['live_deduction_enabled'])
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)

    def test_unreviewed_or_incomplete_gate_activation_is_blocked_fail_closed(self):
        with mock.patch.dict(store_catalog.PRICES, {'content-review': (10, False)}):
            with self.assertRaisesMessage(CommandError, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'):
                call_command(
                    'store_workflow_status',
                    'content-review',
                    'listed',
                    operator='ops_admin',
                    reason='Attempt bypass without official review',
                    confirm=True,
                )
            with self.assertRaisesMessage(CommandError, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'):
                call_command(
                    'store_supply_activate',
                    'content-review',
                    'active',
                    operator='ops_admin',
                    reason='Attempt bypass via unified command',
                    confirm=True,
                )

        with self.assertRaisesMessage(CommandError, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'):
            call_command(
                'store_supply_activate',
                'eu-packaging-epr-compliance-pack',
                'runnable',
                operator='ops_admin',
                reason='Attempt Wave-2 pack activation without review',
                confirm=True,
            )

        # Create a pending/verified_ready record (not yet decided='publish') -> must still block
        c_prod, h_prod = _staff_client(self.staff_a)
        created = c_prod.post(
            '/api/store/internal/official/reviews',
            data=json.dumps({
                'candidate_slug': 'safety-distance-measure',
                'asset_kind': 'skill',
                'capability_standard_version': '1.0.0',
                'solution_release_version': '1.0.0',
                'engine_interface_version': 'skill-cv-v1',
            }),
            content_type='application/json',
            **h_prod,
        ).json()['review']['review_number']

        c_ver, h_ver = _staff_client(self.staff_b)
        c_ver.post(
            f'/api/store/internal/official/reviews/{created}/verify',
            data=json.dumps(_five_gates_payload()),
            content_type='application/json',
            **h_ver,
        )
        with self.assertRaisesMessage(CommandError, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'):
            call_command(
                'store_supply_activate',
                'safety-distance-measure',
                'runnable',
                review_number=created,
                operator='ops_admin',
                reason='Verified ready is not publish',
                confirm=True,
            )

    @override_settings(
        STORE_REVIEW_MCP_URL='https://audit-sandbox.example.test/mcp',
        STORE_REVIEW_KEY='sandbox_kid.sandbox_secret_token_12345',
        STORE_SUPPLY_ACTIVATION_ENABLED=True,
    )
    def test_three_staff_five_gate_publish_turns_catalog_ready_and_emergency_rollback_reverts(self):
        seller_client = Client()
        seller_client.force_login(self.seller)
        sess = seller_client.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()

        before_item = next(
            it
            for it in seller_client.get('/api/store/v1/catalog').json()['items']
            if it['slug'] == 'content-review'
        )
        self.assertEqual(before_item['declared_supply_state'], 'preparing')
        self.assertEqual(before_item['runtime_gate_state'], 'degraded_sample_only')

        with mock.patch.dict(store_catalog.PRICES, {'content-review': (10, False)}):
            orv = _publish_via_three_staff(
                self,
                producer=self.staff_a,
                verifier=self.staff_b,
                publisher=self.staff_c,
                slug='content-review',
                asset_kind='workflow',
                cap_ver='1.2.0',
                sol_ver='1.2.0',
                eng_ver='mcp-review-v1',
            )

            # Decoupled commercial guard (D-87.3 / W0-01 / F1): SaaS plan/credits-pack live sales
            # must NOT deadlock 3-staff 5-gate sandbox supply activation, while workflow-level
            # live RMB charging stays strictly Fail-Closed until Wave 4.
            with override_settings(
                BILLING_SALES_ENABLED=True,
                BILLING_CREDITS_PURCHASE_ENABLED=True,
                BILLING_ALIPAY_LIVE_ENABLED=True,
                STORE_SUPPLY_ACTIVATION_ENABLED=True,
                STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False,
            ):
                assert_supply_activation_enabled()
                verified = verify_published_review_gate(slug='content-review', review_number=orv)
                self.assertEqual(verified.review_number, orv)

            with override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=False):
                with self.assertRaises(OfficialReviewPublishRequiredError):
                    assert_supply_activation_enabled()

            with override_settings(STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True):
                with self.assertRaises(OfficialReviewPublishRequiredError):
                    verify_published_review_gate(slug='content-review', review_number=orv)

            # Mismatched solution_version must fail closed with OFFICIAL_REVIEW_PUBLISH_REQUIRED
            with self.assertRaisesMessage(CommandError, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'):
                call_command(
                    'store_workflow_status',
                    'content-review',
                    'listed',
                    solution_version='9.9.9',
                    operator='ops_release',
                    reason='Mismatched version must fail closed',
                    confirm=True,
                )

            call_command(
                'store_supply_activate',
                'content-review',
                'active',
                review_number=orv,
                solution_version='1.2.0',
                operator='ops_release',
                reason=f'Activate sandbox trial under {orv}',
                confirm=True,
                stdout=StringIO(),
            )
            self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'listed')

            active_item = next(
                it
                for it in seller_client.get('/api/store/v1/catalog').json()['items']
                if it['slug'] == 'content-review'
            )
            self.assertEqual(active_item['declared_supply_state'], 'runnable')
            # content-review grants 5 trial units on first order, so runtime_gate_state turns 'ready'
            self.assertEqual(active_item['runtime_gate_state'], 'ready')

            # Emergency rollback via store_workflow_status (`listed -> preparing`) succeeds immediately
            # without a new review AND appends `withdrawn` to CapabilityCandidateRecord
            call_command(
                'store_workflow_status',
                'content-review',
                'preparing',
                operator='ops_oncall',
                reason='Emergency circuit breaker drill',
                confirm=True,
                stdout=StringIO(),
            )
            self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')
            latest_cand = (
                CapabilityCandidateRecord.objects.filter(slug='content-review')
                .order_by('-recorded_at', '-id')
                .first()
            )
            self.assertIsNotNone(latest_cand)
            self.assertEqual(latest_cand.admission_state, 'withdrawn')

            rolled_back = next(
                it
                for it in seller_client.get('/api/store/v1/catalog').json()['items']
                if it['slug'] == 'content-review'
            )
            self.assertEqual(rolled_back['declared_supply_state'], 'preparing')
            self.assertEqual(rolled_back['runtime_gate_state'], 'degraded_sample_only')


@skipUnless(CONTRACTS_AVAILABLE, SKIP_REASON)
class StoreWave2BundleAndAccessPlanContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='w2_b_prod', email='bp@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='w2_b_ver', email='bv@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='w2_b_pub', email='bpub@example.test', is_staff=True)
        cls.owner = user_model.objects.create_user(username='w2_b_owner', first_name='Owner', email='bo@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='w2-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='Wave2 跨端挂载验收店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

        cls.access_plan_schema = json.loads(ACCESS_PLAN_SCHEMA_PATH.read_text(encoding='utf-8'))
        san_doc = json.loads(SANITIZATION_RULES_PATH.read_text(encoding='utf-8'))
        cls.d04_05_rules = [
            (rule['rule_id'], re.compile(rule['pattern'], re.IGNORECASE if 'i' in rule.get('flags', '') else 0))
            for rule in san_doc['rules']
        ]

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.verify_pem = store_v2_wave2_bundles._deterministic_test_signing_key().public_key().public_bytes(
            store_v2_wave2_bundles.Encoding.PEM,
            store_v2_wave2_bundles.PublicFormat.SubjectPublicKeyInfo,
        ).decode('ascii')
        self.keys = [public_jwk(self.rsa_key, 'rsa-w2', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        fetch_patch.start()
        self.addCleanup(fetch_patch.stop)
        env_patch = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
            'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _desktop_token(self, scope: str = 'desktop.store') -> str:
        now = int(timezone.now().timestamp())
        return sign(
            {
                'iss': ISSUER,
                'aud': [AUDIENCE],
                'sub': 'w2-owner-sub',
                'client_id': CLIENT_ID,
                'scope': scope,
                'exp': now + 300,
                'nbf': now - 10,
            },
            self.rsa_key,
            'rsa-w2',
        )

    def _seller_web_client(self) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _assert_zero_d04_05_leaks(self, payload: object) -> None:
        self.assertEqual(len(self.d04_05_rules), 24)
        self.assertEqual(scan_seller_payload_leaks(payload), [])
        serialized = json.dumps(payload, ensure_ascii=False)
        for rule_id, regex in self.d04_05_rules:
            if rule_id == 'RULE-INTERNAL-PROTOCOL-JARGON':
                continue
            self.assertIsNone(regex.search(serialized), f'D04-05 rule {rule_id} matched in {serialized[:300]}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True)
    def test_wave2_sagepack_and_skill_e2e_access_plan_schema_and_signature_verification(self):
        web, web_headers = self._seller_web_client()

        # Before official review publish: eu-packaging-epr-compliance-pack remains explicit_gap & unmountable
        gap_attempt = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': ['eu-packaging-epr-compliance-pack'],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(
            (gap_attempt.status_code, gap_attempt.json()['error']['code']),
            (422, 'EXPLICIT_GAP_NOT_MOUNTABLE'),
        )

        # Before official review publish: preparing skill omits artifact_sha256 and blocks artifact download
        prep_plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': ['safety-distance-measure'],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(prep_plan_resp.status_code, 201, prep_plan_resp.content)
        prep_code = prep_plan_resp.json()['access_plan']['plan_code']
        desktop_headers = {
            'HTTP_AUTHORIZATION': f'Bearer {self._desktop_token()}',
            'HTTP_X_BILLING_ACCOUNT': str(self.account.pk),
        }
        blocked_pull = self.client.get(
            f'/api/desktop/store/access-plans/{prep_code}/artifacts/safety-distance-measure',
            **desktop_headers,
        )
        self.assertEqual(
            (blocked_pull.status_code, blocked_pull.json()['error']['code']),
            (409, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'),
        )

        # Publish workflow + .sagepack knowledge pack + SKILL.md skill pack via 3-staff 5-gate workflow
        with mock.patch.dict(store_catalog.PRICES, {'content-review': (10, False)}):
            _publish_via_three_staff(
                self,
                producer=self.staff_a,
                verifier=self.staff_b,
                publisher=self.staff_c,
                slug='content-review',
                asset_kind='workflow',
                cap_ver='1.2.0',
                sol_ver='1.2.0',
                eng_ver='mcp-review-v1',
            )
        _publish_via_three_staff(
            self,
            producer=self.staff_a,
            verifier=self.staff_b,
            publisher=self.staff_c,
            slug='eu-packaging-epr-compliance-pack',
            asset_kind='knowledge_base',
            cap_ver='1.0.0',
            sol_ver='1.0.0',
            eng_ver='sage-pack-v1',
        )
        _publish_via_three_staff(
            self,
            producer=self.staff_a,
            verifier=self.staff_b,
            publisher=self.staff_c,
            slug='safety-distance-measure',
            asset_kind='skill',
            cap_ver='1.0.0',
            sol_ver='1.0.0',
            eng_ver='skill-cv-v1',
        )

        # Catalog public projection reflects admitted versions and zero D04-05 leaks
        catalog_body = web.get('/api/store/v1/catalog').json()
        self._assert_zero_d04_05_leaks(catalog_body)
        by_slug = {it['slug']: it for it in catalog_body['items']}
        self.assertEqual(by_slug['eu-packaging-epr-compliance-pack']['declared_supply_state'], 'runnable')
        self.assertEqual(
            by_slug['eu-packaging-epr-compliance-pack']['versions']['engine_interface_version'],
            'sage-pack-v1',
        )
        self.assertEqual(by_slug['safety-distance-measure']['declared_supply_state'], 'runnable')
        self.assertEqual(by_slug['safety-distance-measure']['runtime_gate_state'], 'ready')

        # Issue Web AccessPlan combining workflow + .sagepack knowledge pack + SKILL.md skill pack
        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': [
                    'content-review',
                    'eu-packaging-epr-compliance-pack',
                    'safety-distance-measure',
                ],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        web_plan_body = plan_resp.json()
        self._assert_zero_d04_05_leaks(web_plan_body)
        plan_code = web_plan_body['access_plan']['plan_code']

        # Desktop Bearer pull must strictly validate against sage-access-plan-v1.schema.json DesktopAccessPlanPull
        pull_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **desktop_headers)
        self.assertEqual(pull_resp.status_code, 200, pull_resp.content)
        pull_body = pull_resp.json()
        # Seller envelope must reuse the single canonical wire digest (never re-sign a stripped payload)
        seller_env = web_plan_body['access_plan']['offline_bundle']['envelope']
        self.assertEqual(seller_env['payload_sha256'], pull_body['envelope']['payload_sha256'])
        self.assertEqual(seller_env['wire_payload_sha256'], pull_body['envelope']['payload_sha256'])
        self.assertEqual(
            sign_access_plan_payload(pull_body['envelope']['payload'])[0],
            seller_env['payload_sha256'],
        )
        self.assertTrue(
            verify_access_plan_signature(pull_body['envelope']['payload'], seller_env['signature'])
        )
        self.assertEqual(pull_body['envelope']['wire_payload_sha256'], seller_env['wire_payload_sha256'])
        self.assertEqual(pull_body['verification_hint']['expected_wire_payload_sha256'], seller_env['payload_sha256'])
        self.assertNotIn('host_signature_verified', seller_env)
        self.assertNotIn('seat_id', json.dumps(seller_env['display_summary'], ensure_ascii=False))
        self.assertNotIn('payload', seller_env)
        defs = self.access_plan_schema['$defs']
        errors = _validate_schema_node(pull_body, defs['DesktopAccessPlanPull'], defs)
        self.assertEqual(errors, [])
        bad_pull = json.loads(json.dumps(pull_body))
        bad_pull['envelope']['payload']['items'][0]['engine_interface_version'] = 'gap-pack-v1'
        self.assertTrue(_validate_schema_node(bad_pull, defs['DesktopAccessPlanPull'], defs))

        wire_items = {it['slug']: it for it in pull_body['envelope']['payload']['items']}
        self.assertEqual(wire_items['content-review']['seat_id'], 'AGT-030')
        self.assertEqual(
            wire_items['eu-packaging-epr-compliance-pack']['artifact_delivery']['delivery_mode'],
            'signed_sagepack_archive',
        )
        self.assertEqual(
            wire_items['eu-packaging-epr-compliance-pack']['artifact_delivery']['signature_alg'],
            'ed25519',
        )
        self.assertEqual(
            wire_items['safety-distance-measure']['artifact_delivery']['delivery_mode'],
            'atomic_skill_bundle',
        )

        # Pull signed .sagepack knowledge pack and verify Ed25519 signature + governance metadata
        kb_art_resp = self.client.get(
            f'/api/desktop/store/access-plans/{plan_code}/artifacts/eu-packaging-epr-compliance-pack',
            **desktop_headers,
        )
        self.assertEqual(kb_art_resp.status_code, 200, kb_art_resp.content)
        kb_art = kb_art_resp.json()
        kb_bundle = kb_art['bundle']
        self.assertEqual(kb_bundle['ownershipScope'], 'sage_pack')
        expected_kb_sha = wire_items['eu-packaging-epr-compliance-pack']['artifact_delivery']['artifact_sha256']
        self.assertEqual(
            hashlib.sha256(canonical_json_bytes(kb_bundle['sagepackBundle'])).hexdigest(),
            expected_kb_sha,
        )
        # XREPO-04: serialized response must contain zero in-band trust fields.
        for forbidden_token in ('pinnedPublicKeyPem', 'publicKeyPem', 'trustSelfSigned'):
            self.assertNotIn(forbidden_token, kb_art_resp.content.decode('utf-8'))
        verified_pack = verify_sagepack_bundle(kb_bundle['sagepackBundle'])
        self.assertTrue(verified_pack['ok'], verified_pack)
        gov_file = next(f for f in verified_pack['files'] if f['path'] == 'metadata/pack-governance.json')
        gov_meta = json.loads(gov_file['content'])
        self.assertEqual(gov_meta['ownershipScope'], 'sage_pack')
        self.assertEqual(gov_meta['source_tier'], 'K1')
        self.assertEqual(gov_meta['half_life_days'], 120)

        tampered = copy.deepcopy(kb_bundle['sagepackBundle'])
        sig_hex = tampered['manifest']['signature']['signature_hex']
        tampered['manifest']['signature']['signature_hex'] = ('a' if not sig_hex.startswith('a') else 'b') + sig_hex[1:]
        self.assertEqual(
            verify_sagepack_bundle(tampered)['code'],
            'sagepack-signature-invalid',
        )

        # Cross-language Ed25519 signature verification using Node.js crypto matching Sanbao sagepack-bundle.ts
        node_verify = subprocess.run(
            [
                'node',
                '-e',
                'const crypto=require("node:crypto");'
                'const b=JSON.parse(process.argv[1]);'
                'function canonical(v){if(v===null||typeof v!=="object")return JSON.stringify(v);'
                'if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";'
                'return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";}'
                'const key=crypto.createPublicKey(process.argv[2]);'
                'const unsigned={};'
                'for(const[k,v]of Object.entries(b.manifest))if(k!=="signature")unsigned[k]=v;'
                'const ok=crypto.verify(null,Buffer.from(canonical(unsigned),"utf8"),key,'
                'Buffer.from(b.manifest.signature.signature_hex,"hex"));'
                'process.exit(ok?0:1);',
                json.dumps(kb_bundle['sagepackBundle'], ensure_ascii=False),
                self.verify_pem,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(node_verify.returncode, 0, node_verify.stderr)

        # Pull SKILL.md skill bundle and verify 4 deterministic calculators, M2 evidence cap & negative boundary
        sk_art_resp = self.client.get(
            f'/api/desktop/store/access-plans/{plan_code}/artifacts/safety-distance-measure',
            **desktop_headers,
        )
        self.assertEqual(sk_art_resp.status_code, 200, sk_art_resp.content)
        sk_bundle = sk_art_resp.json()['bundle']
        expected_sk_sha = wire_items['safety-distance-measure']['artifact_delivery']['artifact_sha256']
        self.assertEqual(hashlib.sha256(canonical_json_bytes(sk_bundle['files'])).hexdigest(), expected_sk_sha)
        skill_md_text = sk_bundle['files'][0]['content']
        self.assertIn('evidence_cap: M2_SYNTHETIC_VALIDATED', skill_md_text)
        self.assertIn('urn:sage:contracts:deterministic-calculators:v1', skill_md_text)
        for calc_kind in (
            'gross_margin_breakeven_roas',
            'first_leg_dimensional_freight',
            'listing_compliance_threshold',
            'tiered_1688_procurement_quote',
        ):
            self.assertIn(calc_kind, skill_md_text)
        self.assertIn('INDETERMINATE_MISSING_INPUT', skill_md_text)
        self.assertIn('permission_ceiling: read_only', skill_md_text)

        # Cold-start bundle (`existing-gmv-growth-pack`) expands required (`all`) + Stage-2 (`optional`) wire items
        bundle_plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': ['existing-gmv-growth-pack'],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(bundle_plan_resp.status_code, 201, bundle_plan_resp.content)
        self._assert_zero_d04_05_leaks(bundle_plan_resp.json())
        bundle_code = bundle_plan_resp.json()['access_plan']['plan_code']
        bundle_pull = self.client.get(f'/api/desktop/store/access-plans/{bundle_code}', **desktop_headers).json()
        self.assertEqual(_validate_schema_node(bundle_pull, defs['DesktopAccessPlanPull'], defs), [])
        bundle_wire = {it['slug']: it for it in bundle_pull['envelope']['payload']['items']}
        self.assertEqual(bundle_wire['ad-diagnosis']['dependency_tier'], 'all')
        self.assertTrue(bundle_wire['ad-diagnosis']['required'])
        self.assertEqual(bundle_wire['ad-diagnosis']['seat_id'], 'AGT-023')
        self.assertEqual(bundle_wire['viral-remake']['dependency_tier'], 'optional')
        self.assertFalse(bundle_wire['viral-remake']['required'])
        self.assertEqual(bundle_wire['viral-remake']['seat_id'], 'AGT-032')

        # Emergency rollback immediately cuts off artifact download with 409 OFFICIAL_REVIEW_PUBLISH_REQUIRED
        call_command(
            'store_supply_activate',
            'eu-packaging-epr-compliance-pack',
            'preparing',
            operator='ops_oncall',
            reason='Emergency revoke Wave-2 pack',
            confirm=True,
            stdout=StringIO(),
        )
        revoked_pull = self.client.get(
            f'/api/desktop/store/access-plans/{plan_code}/artifacts/eu-packaging-epr-compliance-pack',
            **desktop_headers,
        )
        self.assertEqual(
            (revoked_pull.status_code, revoked_pull.json()['error']['code']),
            (409, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'),
        )

    def test_required_dependency_explicit_gap_blocks_access_plan_creation(self):
        web, web_headers = self._seller_web_client()
        resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': ['voc-nps-estimation'],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(resp.status_code, 422, resp.content)
        body = resp.json()
        self.assertEqual(body['error']['code'], 'REQUIRED_DEPENDENCY_UNAVAILABLE')
        self.assertIn('proxy-nps-confidence', body['error']['message'])
        self.assertIn('EXPLICIT_GAP_NOT_MOUNTABLE', body['error']['message'])


@skipUnless(CONTRACTS_AVAILABLE, SKIP_REASON)
class StoreWave2ColdStartSeatsAndDesktopBearerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.user = user_model.objects.create_user(username='w2_bearer_u', first_name='BearerU', email='bu@example.test')
        cls.other = user_model.objects.create_user(username='w2_bearer_o', first_name='OtherU', email='bo2@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='w2-bearer-sub', user=cls.user)
        cls.account = BillingAccount.objects.create(kind='personal', personal_owner=cls.user, name='Bearer Personal')
        Membership.objects.create(account=cls.account, user=cls.user, role='owner', is_active=True)
        cls.other_account = BillingAccount.objects.create(kind='personal', personal_owner=cls.other, name='Foreign')
        Membership.objects.create(account=cls.other_account, user=cls.other, role='owner', is_active=True)
        cls.connector = ConnectorConnection.objects.create(
            account=cls.account,
            connector_type='shopify',
            external_account_id='shop-w2',
            display_name='Shop W2',
            config_state='configured',
            auth_state='authorized',
            runtime_state='healthy',
            permission_tier='read_only',
        )
        cls.seat_bindings = json.loads(SEAT_BINDINGS_PATH.read_text(encoding='utf-8'))

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [public_jwk(self.rsa_key, 'rsa-b', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        fetch_patch.start()
        self.addCleanup(fetch_patch.stop)
        env_patch = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
            'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _token(self, scope: str = f'{SCOPE} desktop.store', subject: str = 'w2-bearer-sub') -> str:
        now = int(timezone.now().timestamp())
        return sign(
            {
                'iss': ISSUER,
                'aud': [AUDIENCE],
                'sub': subject,
                'client_id': CLIENT_ID,
                'scope': scope,
                'exp': now + 300,
                'nbf': now - 10,
            },
            self.rsa_key,
            'rsa-b',
        )

    def test_cold_start_solution_bundles_align_with_5_5_6_seat_bindings_and_hide_seat_ids_publicly(self):
        contract_bundles = {b['slug']: b for b in self.seat_bindings['cold_start_bundles']}
        local_bundles = {b['_internal_contract_slug']: b for b in SOLUTION_BUNDLES}
        self.assertEqual(set(local_bundles.keys()), set(contract_bundles.keys()))
        counts = [len(b['_internal_required_seat_ids']) for b in SOLUTION_BUNDLES]
        self.assertEqual(counts, [5, 5, 6])

        for slug, c_bundle in contract_bundles.items():
            l_bundle = local_bundles[slug]
            self.assertEqual(list(l_bundle['_internal_required_seat_ids']), c_bundle['required_seat_ids'])
            self.assertEqual(list(l_bundle['_internal_optional_seat_ids']), c_bundle['optional_seat_ids'])
            self.assertEqual(
                list(l_bundle['_internal_readonly_oversight_seat_ids']),
                c_bundle['readonly_oversight_seat_ids'],
            )
            for asset_slug in l_bundle['included_assets']:
                self.assertIn(asset_slug, REGISTRY_BY_SLUG)

        public_catalog = self.client.get('/api/store/v1/catalog').json()
        public_bundles = public_catalog['composition_previews']['solution_bundles']
        self.assertEqual(scan_seller_payload_leaks(public_bundles), [])
        self.assertEqual(
            [b['required_seat_count'] for b in public_bundles],
            [5, 5, 6],
        )

    @override_settings(
        DESKTOP_PROVISIONING_IP_HOURLY_LIMIT=2,
        DESKTOP_PROVISIONING_IP_DAILY_LIMIT=10,
        DESKTOP_PROVISIONING_DEVICE_DAILY_LIMIT=1,
        DESKTOP_SUPPLY_RATE_LIMIT=2,
    )
    def test_desktop_bearer_400_account_context_required_and_429_provisioning_rate_limited(self):
        auth_header = {'HTTP_AUTHORIZATION': f'Bearer {self._token()}'}

        # Bootstrap & identity endpoints succeed without X-Billing-Account
        self.assertEqual(self.client.get('/api/desktop/account', **auth_header).status_code, 200)
        self.assertEqual(self.client.get('/api/desktop/store/accounts', **auth_header).status_code, 200)

        # Account-bound endpoints fail closed with 400 ACCOUNT_CONTEXT_REQUIRED when header is missing
        r_billing = self.client.get('/api/desktop/billing', **auth_header)
        self.assertEqual((r_billing.status_code, r_billing.json()['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))

        r_store = self.client.get('/api/desktop/store/runs', **auth_header)
        self.assertEqual((r_store.status_code, r_store.json()['error']['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))

        r_gov = self.client.get(
            f'/api/desktop/connectors/impact?connection_id={self.connector.connection_id}',
            **auth_header,
        )
        self.assertEqual((r_gov.status_code, r_gov.json()['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))

        # Linked normal account reads must NOT consume D-69 provisioning quota (W0-05 / F5).
        fp_headers = {**auth_header, 'HTTP_X_DESKTOP_DEVICE_FINGERPRINT': 'fp-macbook-w2'}
        for _ in range(5):
            self.assertEqual(self.client.get('/api/desktop/account', **fp_headers).status_code, 200)

        # Unlinked first-login probes DO enforce device-fingerprint & IP provisioning rate limit -> 429
        unlinked_token = self._token(subject='unlinked-probe-w2')
        unlinked_headers = {
            'HTTP_AUTHORIZATION': f'Bearer {unlinked_token}',
            'HTTP_X_DESKTOP_DEVICE_FINGERPRINT': 'fp-macbook-w2-unlinked',
        }
        r_probe_1 = self.client.get('/api/desktop/account', **unlinked_headers)
        self.assertEqual((r_probe_1.status_code, r_probe_1.json()['code']), (403, 'desktop-account-not-linked'))
        r_rate_auth = self.client.get('/api/desktop/account', **unlinked_headers)
        self.assertEqual((r_rate_auth.status_code, r_rate_auth.json()['code']), (429, 'PROVISIONING_RATE_LIMITED'))

        # Supply endpoint rate limit -> 429 PROVISIONING_RATE_LIMITED
        self.assertEqual(self.client.get('/api/desktop/store/accounts', **auth_header).status_code, 200)
        r_rate_supply = self.client.get('/api/desktop/store/accounts', **auth_header)
        self.assertEqual(
            (r_rate_supply.status_code, r_rate_supply.json()['error']['code']),
            (429, 'PROVISIONING_RATE_LIMITED'),
        )
