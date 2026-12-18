"""D-68 consumer test: shared desktop-bearer v1 fixtures against Store routes and envelopes.

Runs when the soul-repo contract home is present (sibling checkout or SAGE_CONTRACTS_DIR).
A single-repo CI checkout skips visibly with the skip reason; it does not silently pass.
"""
from decimal import Decimal
from functools import lru_cache
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
from unittest import mock, skipUnless

from django.test import Client, TestCase
from django.urls import resolve

from . import (
    desktop_auth,
    store_runs,
    store_v2_access,
    store_v2_registry,
    store_v2_serializers,
    store_v2_trial_remote,
)
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE
from .models import StoreAccessPlan, StoreAccessReceipt, StoreRunMatterBinding

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_PIN_PATH = REPO_ROOT / 'contracts-pin.json'
EXPECTED_SOUL_COMMIT = 'ce84a87d3a27a919bbcb6363eb111cf3007d153b'
EXPECTED_SOUL_PIN_SHA256 = '7f84f0db2e22ec972acc571a705582e6d23bebf2010f82638aa528ef60ff0262'
EXPECTED_PINNED_CONTRACT_COUNT = 18
EXPECTED_SANBAO_BUCKETS = ('工作流', '专家', '知识中心', '扩展', '自动化')
EXPECTED_CONTRACT_VERSION = '1.1'
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
SOUL_ROOT = CONTRACTS_DIR.parents[1]
SOUL_PIN_PATH = CONTRACTS_DIR / 'contracts-pin.json'
FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'desktop-bearer' / 'contract.fixtures.json'
SCHEMA_PATH = CONTRACTS_DIR / 'sage-desktop-bearer-v1.schema.json'
AVAILABLE = FIXTURES_PATH.is_file() and SCHEMA_PATH.is_file()
SKIP_REASON = f'shared contract home not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
REPLAY_SCHEMA_PATH = CONTRACTS_DIR / 'sage-matter-event-replay-v1.schema.json'
REPLAY_FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'matter-event-replay' / 'contract.fixtures.json'
REPLAY_AVAILABLE = REPLAY_SCHEMA_PATH.is_file() and REPLAY_FIXTURES_PATH.is_file()
REPLAY_SKIP_REASON = f'matter-event-replay contract not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
ACCESS_PLAN_SCHEMA_PATH = CONTRACTS_DIR / 'sage-access-plan-v1.schema.json'
ACCESS_PLAN_FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'access-plan' / 'contract.fixtures.json'
ACCESS_PLAN_AVAILABLE = ACCESS_PLAN_SCHEMA_PATH.is_file() and ACCESS_PLAN_FIXTURES_PATH.is_file()
ACCESS_PLAN_SKIP_REASON = f'access-plan contract not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
ACCESS_RECEIPT_SCHEMA_PATH = CONTRACTS_DIR / 'sage-access-receipt-v1.schema.json'
ACCESS_RECEIPT_FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'access-receipt' / 'contract.fixtures.json'
ACCESS_RECEIPT_AVAILABLE = ACCESS_RECEIPT_SCHEMA_PATH.is_file() and ACCESS_RECEIPT_FIXTURES_PATH.is_file()
ACCESS_RECEIPT_SKIP_REASON = f'access-receipt contract not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
CAPABILITY_BINDING_PATH = CONTRACTS_DIR / 'bindings' / 'capability-binding.v1.json'
SEAT_BINDINGS_PATH = CONTRACTS_DIR / 'bindings' / 'seat-bindings.v1.json'
BINDINGS_AVAILABLE = CAPABILITY_BINDING_PATH.is_file() and SEAT_BINDINGS_PATH.is_file()
BINDINGS_SKIP_REASON = f'bindings lists not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
SANITIZATION_SCHEMA_PATH = CONTRACTS_DIR / 'sage-d04-05-seller-sanitization-v1.schema.json'
SANITIZATION_RULESET_PATH = CONTRACTS_DIR / 'sage-d04-05-seller-sanitization-v1.json'
SANITIZATION_AVAILABLE = SANITIZATION_SCHEMA_PATH.is_file() and SANITIZATION_RULESET_PATH.is_file()
SANITIZATION_SKIP_REASON = f'seller sanitization contract not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'
CALC_SCHEMA_PATH = CONTRACTS_DIR / 'sage-deterministic-calculators-v1.schema.json'
CALC_FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'deterministic-calculators' / 'contract.fixtures.json'
CALC_AVAILABLE = CALC_SCHEMA_PATH.is_file() and CALC_FIXTURES_PATH.is_file()
CALC_SKIP_REASON = f'deterministic calculators contract not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'

SAMPLES = {
    'order_id': '11111111-1111-4111-8111-111111111111',
    'number': 'R123456789',
    'draft_id': '33333333-3333-4333-8333-333333333333',
    'operation_id': '55555555-5555-4555-8555-555555555555',
}


def resolve_path(template):
    return re.sub(r'\{([a-z_]+)\}', lambda m: SAMPLES[m.group(1)], template)


def classify(body):
    if isinstance(body, dict):
        error = body.get('error')
        if isinstance(error, dict) and isinstance(error.get('code'), str):
            return 'error', error['code']
        if body.get('state') == 'refused' and isinstance(body.get('code'), str):
            return 'refused', body['code']
    return None, None


@skipUnless(AVAILABLE, SKIP_REASON)
class DesktopBearerContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.fixtures = json.loads(FIXTURES_PATH.read_text(encoding='utf-8'))
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.codes = {row['code']: row for row in cls.schema['refusal_codes']}
        cls.endpoints = {row['resource']: row for row in cls.schema['endpoints']}

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        env.start()
        self.addCleanup(env.stop)

    def test_pins_shared_contract_version(self):
        self.assertEqual(self.fixtures['contract'], 'sage-desktop-bearer-v1')
        self.assertEqual(self.fixtures['contract_version'], EXPECTED_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_CONTRACT_VERSION)

    def test_fixture_operations_exist_in_contract(self):
        for case in self.fixtures['cases']:
            if not case['expect']['accepted']:
                continue
            name = case['input']['resource'] if case['op'] == 'read' else case['input']['action']
            endpoint = self.endpoints.get(name)
            self.assertIsNotNone(endpoint, f"{case['id']}: {name} not in contract endpoints")
            self.assertEqual(endpoint['kind'], case['op'])

    def test_contract_paths_resolve_in_store_urls(self):
        for endpoint in self.schema['endpoints']:
            if endpoint.get('transport') == 'client':
                continue
            path = resolve_path(endpoint['path'])
            try:
                match = resolve(path)
            except Exception as exc:  # noqa: BLE001 - assertion reports the route that failed
                self.fail(f"{endpoint['resource']}: {path} does not resolve ({exc})")
            self.assertTrue(callable(match.func), endpoint['resource'])

    def test_refusal_envelopes_match_contract_closed_set(self):
        for fixture in self.fixtures['refusal_envelopes']:
            envelope, code = classify(fixture['body'])
            self.assertEqual((envelope, code), (fixture['expect']['envelope'], fixture['expect']['code']))
            row = self.codes.get(code)
            self.assertIsNotNone(row, f'{fixture["id"]}: {code} not in contract refusal_codes')
            self.assertIn(envelope, row['envelopes'])

    def test_store_endpoints_refuse_missing_bearer_with_contract_envelope(self):
        client = Client()
        for path in ('/api/desktop/account', '/api/desktop/store/accounts'):
            response = client.get(path)
            body = response.json()
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(classify(body), ('refused', 'desktop-bearer-required'), path)

    def test_unconfigured_auth_uses_contract_code(self):
        with mock.patch.dict(os.environ, {'SAGE_DESKTOP_OIDC_ISSUER': '', 'SAGE_DESKTOP_OIDC_JWKS_URI': ''}):
            response = Client().get('/api/desktop/account')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(classify(response.json()), ('refused', 'desktop-auth-unconfigured'))

    def test_v11_actions_and_refusal_codes_declared(self):
        for name in ('store-dataset-upload', 'store-matter-bind', 'store-matter-accept'):
            endpoint = self.endpoints.get(name)
            self.assertIsNotNone(endpoint, f'missing v1.1 action {name}')
            self.assertEqual(endpoint['kind'], 'action')
            self.assertEqual(endpoint['scope'], 'desktop.store')
        for code in ('INVALID_MATTER_REF', 'MATTER_ALREADY_BOUND', 'MATTER_BINDING_NOT_FOUND',
                     'INDEPENDENT_RECIPIENT_REQUIRED', 'RUN_NOT_DELIVERED'):
            self.assertIn(code, self.codes, f'missing v1.1 refusal code {code}')

    def test_matter_ref_pattern_matches_store_and_fixtures(self):
        pattern = self.schema['matter_ref_pattern']
        self.assertEqual(pattern, store_v2_trial_remote._MATTER_REF_RE.pattern)
        regex = re.compile(pattern)
        for item in self.fixtures.get('matter_ref_cases', []):
            self.assertEqual(bool(regex.fullmatch(item['value'])), item['valid'], item['value'])

    def test_web_matter_binding_routes_exist(self):
        bind_case = next(c for c in self.fixtures['cases'] if c['id'] == 'action-store-matter-bind')
        run_id = bind_case['input']['runId']
        for suffix in ('bind-matter', 'confirm-matter-receipt'):
            match = resolve(f'/api/store/v1/runs/{run_id}/{suffix}')
            self.assertTrue(callable(match.func), suffix)

    def test_account_context_policies_and_fixture_cases(self):
        allowed_policies = set(self.schema['identity_policy']['account_context']['policies'])
        self.assertEqual(
            allowed_policies,
            {
                'identity_only_no_account_header',
                'bootstrap_discovery_no_header',
                'optional_account_header',
                'required_fail_closed',
            },
        )
        for endpoint in self.schema['endpoints']:
            self.assertIn(endpoint.get('account_context_policy'), allowed_policies, endpoint['resource'])
        self.assertEqual(self.endpoints['account']['account_context_policy'], 'identity_only_no_account_header')
        self.assertEqual(self.endpoints['store-accounts']['account_context_policy'], 'bootstrap_discovery_no_header')
        for code in ('ACCOUNT_CONTEXT_REQUIRED', 'ACCOUNT_MISMATCH', 'PROVISIONING_RATE_LIMITED'):
            self.assertIn(code, self.codes, code)

        cases = self.fixtures.get('account_context_cases', [])
        self.assertGreaterEqual(len(cases), 6)
        for case in cases:
            endpoint = self.endpoints.get(case['resource'])
            self.assertIsNotNone(endpoint, case['id'])
            self.assertEqual(endpoint['account_context_policy'], case['policy'], case['id'])
            has_header = bool((case.get('headers') or {}).get('X-Billing-Account'))
            if case['policy'] in ('identity_only_no_account_header', 'bootstrap_discovery_no_header'):
                evaluated = {'accepted': True}
            elif not has_header:
                evaluated = {'accepted': False, 'http': 400, 'code': 'ACCOUNT_CONTEXT_REQUIRED'}
            elif case['headers']['X-Billing-Account'] == '99999999-9999-4999-8999-999999999999':
                evaluated = {'accepted': False, 'http': 403, 'code': 'ACCOUNT_MISMATCH'}
            else:
                evaluated = {'accepted': True}
            self.assertEqual(evaluated, case['expect'], case['id'])


@skipUnless(REPLAY_AVAILABLE, REPLAY_SKIP_REASON)
class MatterEventReplayContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(REPLAY_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(REPLAY_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_pins_contract_version_and_record_defs(self):
        self.assertEqual(self.fixtures['contract'], 'sage-matter-event-replay-v1')
        self.assertEqual(self.fixtures['contract_version'], '1.0')
        self.assertEqual(self.schema['contract_version'], '1.0')
        for name in ('MatterExport', 'MatterEventEnvelope', 'ObservationTimer',
                     'OutcomeReviewRecord', 'ReplayValidation', 'IdempotencyKey', 'MatterRef'):
            self.assertIn(name, self.schema['$defs'], f'missing $defs.{name}')

    def test_valid_exports_are_replayable(self):
        event_types = set(self.schema['event_types'])
        regex = re.compile(self.schema['matter_ref_pattern'])
        for item in self.fixtures['valid_exports']:
            record = item['record']
            self.assertEqual(record['schema_version'], '1.0', item['id'])
            self.assertTrue(regex.fullmatch(record['matter_ref']), item['id'])
            ids = set()
            for index, event in enumerate(record['stream']):
                self.assertEqual(event['stream_version'], index + 1, item['id'])
                self.assertNotIn(event['event_id'], ids, item['id'])
                ids.add(event['event_id'])
                self.assertIn(event['event_type'], event_types, item['id'])
                self.assertIsInstance(event['payload'], dict, item['id'])

    def test_invalid_exports_mutate_known_bases(self):
        bases = {item['id'] for item in self.fixtures['valid_exports']}
        for item in self.fixtures['invalid_exports']:
            self.assertIn(item['base'], bases, item['id'])
            self.assertTrue(item['mutations'], item['id'])
            self.assertEqual(item['expect'], 'fail', item['id'])

    def test_store_matter_binding_keeps_no_rerun_zero_charge_independent_acceptance(self):
        names = {constraint.name for constraint in StoreRunMatterBinding._meta.constraints}
        self.assertIn('store_matter_no_rerun', names)
        self.assertIn('store_matter_zero_extra_charge', names)
        self.assertIn('store_matter_requires_independent_accept', names)

    def test_dual_layer_lifecycle_and_rg01_to_rg07_gate_bundles(self):
        self.assertEqual(len(self.schema['matter_lifecycle_states']), 9)
        self.assertEqual(len(self.schema['case_stage_states']), 8)
        self.assertEqual(len(self.schema['governance_event_types']), 9)
        expected_gates = [f'RG-0{i}' for i in range(1, 8)]
        gates_by_id = {g['gate_id']: g for g in self.schema['replay_gates']}
        self.assertEqual(list(gates_by_id.keys()), expected_gates)

        core_events = set(self.schema['event_types'])
        gov_events = set(self.schema['governance_event_types'])
        matter_ref_re = re.compile(self.schema['matter_ref_pattern'])
        wo_ref_re = re.compile(self.schema['$defs']['WorkOrderRef']['pattern'])
        error_codes = set(self.schema['replay_error_codes'])

        rg_bundles = self.fixtures['rg_gate_bundles']
        valid_replays = rg_bundles['valid_gate_replays']
        self.assertEqual([b['gate_id'] for b in valid_replays], expected_gates)
        valid_bundle_ids = set()
        for bundle in valid_replays:
            gate = gates_by_id[bundle['gate_id']]
            valid_bundle_ids.add(bundle['bundle_id'])
            self.assertTrue(matter_ref_re.fullmatch(bundle['matter_ref']), bundle['bundle_id'])
            self.assertTrue(wo_ref_re.fullmatch(bundle['case_ref']), bundle['bundle_id'])
            self.assertTrue(set(gate['required_matter_states']).issubset(bundle['matter_states_traversed']))
            self.assertTrue(set(gate['required_case_stages']).issubset(bundle['case_stages_traversed']))
            seen_core: set[str] = set()
            seen_gov: set[str] = set()
            for idx, ev in enumerate(bundle['events'], start=1):
                self.assertEqual(ev['stream_version'], idx, bundle['bundle_id'])
                if ev['event_layer'] == 'matter_core':
                    self.assertIn(ev['event_type'], core_events, bundle['bundle_id'])
                    seen_core.add(ev['event_type'])
                else:
                    self.assertEqual(ev['event_layer'], 'case_and_governance', bundle['bundle_id'])
                    self.assertIn(ev['event_type'], gov_events, bundle['bundle_id'])
                    seen_gov.add(ev['event_type'])
            self.assertTrue(set(gate['required_core_events']).issubset(seen_core), bundle['bundle_id'])
            self.assertTrue(set(gate['required_governance_events']).issubset(seen_gov), bundle['bundle_id'])
            self.assertEqual(bundle['gate_verdict'], {'status': 'passed', 'blocking_error_code': None})

        invalid_replays = rg_bundles['invalid_gate_replays']
        self.assertEqual([b['gate_id'] for b in invalid_replays], expected_gates)
        for neg in invalid_replays:
            gate = gates_by_id[neg['gate_id']]
            self.assertIn(neg['base_bundle_id'], valid_bundle_ids, neg['id'])
            self.assertIn(neg['expected_blocking_code'], gate['blocking_error_codes'], neg['id'])
            self.assertIn(neg['expected_blocking_code'], error_codes, neg['id'])
            sv = neg['semantic_violation']
            evaluated = _evaluate_rg_semantic_violation(sv)
            self.assertEqual(evaluated, neg['expected_blocking_code'], neg['id'])


@skipUnless(ACCESS_PLAN_AVAILABLE, ACCESS_PLAN_SKIP_REASON)
class AccessPlanContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(ACCESS_PLAN_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(ACCESS_PLAN_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_pins_contract_version_and_endpoint(self):
        self.assertEqual(self.fixtures['contract'], 'sage-access-plan-v1')
        self.assertEqual(self.fixtures['contract_version'], '1.0')
        self.assertEqual(self.schema['contract_version'], '1.0')
        self.assertEqual(self.schema['$id'], 'urn:sage:contracts:access-plan:v1')
        self.assertEqual(len(self.schema['endpoints']), 1)
        endpoint = self.schema['endpoints'][0]
        self.assertEqual(endpoint['path'], '/api/desktop/store/access-plans/{plan_code}')
        self.assertEqual(endpoint['scope'], 'desktop.store')

    def test_model_enums_match_contract(self):
        defs = self.schema['$defs']
        plan_states = {value for value, _ in StoreAccessPlan._meta.get_field('plan_state').choices}
        self.assertEqual(plan_states, set(defs['PlanState']['enum']))
        self.assertEqual(set(store_v2_access.ALLOWED_PLAN_KINDS), set(defs['PlanKind']['enum']))
        self.assertEqual(store_v2_access._PLAN_CODE_RE.pattern, self.schema['plan_code_pattern'])
        self.assertEqual(defs['PlanPayload']['properties']['max_permission_tier']['const'], 'read_only')

    def test_valid_pulls_carry_consistent_digest_and_account(self):
        for item in self.fixtures['valid_pulls']:
            record = item['record']
            hint = record['verification_hint']
            self.assertEqual(record['plan_id'], record['envelope']['payload']['plan_id'], item['id'])
            self.assertEqual(record['plan_code'], record['envelope']['payload']['plan_code'], item['id'])
            self.assertEqual(record['account_id'], hint['expected_account_id'], item['id'])
            self.assertEqual(record['envelope']['payload_sha256'], hint['expected_payload_sha256'], item['id'])

    def test_invalid_pulls_mutate_known_bases(self):
        bases = {item['id'] for item in self.fixtures['valid_pulls']}
        for item in self.fixtures['invalid_pulls']:
            self.assertIn(item['base'], bases, item['id'])
            self.assertTrue(item['mutations'], item['id'])
            self.assertEqual(item['expect'], 'fail', item['id'])

    def test_refusal_codes_closed_set(self):
        codes = {row['code'] for row in self.schema['refusal_codes']}
        for code in ('ACCESS_PLAN_NOT_FOUND', 'ACCOUNT_MISMATCH', 'ACCESS_PLAN_EXPIRED_OR_SUPERSEDED',
                     'CLAIM_TICKET_EXPIRED', 'INVALID_CLAIM_TICKET', 'INVALID_REQUEST',
                     'ACCOUNT_CONTEXT_REQUIRED', 'PROVISIONING_RATE_LIMITED',
                     'EXPLICIT_GAP_NOT_MOUNTABLE', 'PLAN_SNAPSHOT_MISMATCH', 'access-plan-partial-blocked'):
            self.assertIn(code, codes)

    def test_five_sanbao_buckets_immutable_seat_id_and_canonical_digest(self):
        defs = self.schema['$defs']
        self.assertEqual(tuple(defs['SanbaoBucket']['enum']), EXPECTED_SANBAO_BUCKETS)
        self.assertEqual(set(store_v2_access._SANBAO_BUCKET_MAP.values()) | {('自动化', 'automation')}, {
            ('工作流', 'workflow'),
            ('专家', 'specialist_workbench'),
            ('知识中心', 'knowledge_base'),
            ('扩展', 'extension_package'),
            ('扩展', 'connector'),
            ('扩展', 'skill'),
            ('自动化', 'automation'),
        })

        seat_re = re.compile(self.schema['seat_id_pattern'])
        for valid_seat in ('MGT-001', 'MGT-002', 'MGT-003', 'AGT-001', 'AGT-006', 'AGT-023', 'AGT-030', 'AGT-050'):
            self.assertTrue(seat_re.fullmatch(valid_seat), valid_seat)
        for invalid_seat in ('MGT-000', 'MGT-004', 'AGT-000', 'AGT-051', 'AGT-6', 'specialist-seat-06'):
            self.assertIsNone(seat_re.fullmatch(invalid_seat), invalid_seat)

        gap_iface_re = re.compile(defs['ExplicitGapEngineInterface']['pattern'])
        self.assertTrue(gap_iface_re.fullmatch('gap-workbench-v1'))
        for item in self.fixtures['valid_pulls']:
            payload = item['record']['envelope']['payload']
            digest, _ = store_v2_access.sign_access_plan_payload(payload)
            self.assertEqual(digest, item['record']['envelope']['payload_sha256'], item['id'])
            self.assertEqual(set(payload['sanbao_resource_mapping'].keys()), set(EXPECTED_SANBAO_BUCKETS), item['id'])
            for plan_item in payload['items']:
                self.assertIn(plan_item['sanbao_bucket'], EXPECTED_SANBAO_BUCKETS, item['id'])
                self.assertIsNone(gap_iface_re.fullmatch(plan_item['engine_interface_version']), item['id'])
                if 'seat_id' in plan_item:
                    self.assertTrue(seat_re.fullmatch(plan_item['seat_id']), item['id'])
        partial_pull = next(p for p in self.fixtures['valid_pulls'] if p['id'] == 'pull-partial-blocked')
        non_empty_buckets = {
            bucket for bucket, slugs in partial_pull['record']['envelope']['payload']['sanbao_resource_mapping'].items() if slugs
        }
        self.assertEqual(non_empty_buckets, set(EXPECTED_SANBAO_BUCKETS))


@skipUnless(ACCESS_RECEIPT_AVAILABLE, ACCESS_RECEIPT_SKIP_REASON)
class AccessReceiptContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(ACCESS_RECEIPT_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(ACCESS_RECEIPT_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_pins_contract_version_and_endpoint(self):
        self.assertEqual(self.fixtures['contract'], 'sage-access-receipt-v1')
        self.assertEqual(self.fixtures['contract_version'], '1.0')
        self.assertEqual(self.schema['contract_version'], '1.0')
        self.assertEqual(self.schema['$id'], 'urn:sage:contracts:access-receipt:v1')
        endpoint = self.schema['endpoints'][0]
        self.assertEqual(endpoint['path'], '/api/desktop/store/access-plans/{plan_code}/receipt')
        self.assertEqual(endpoint['kind'], 'action')

    def test_model_enums_and_idempotency_match_contract(self):
        defs = self.schema['$defs']
        overall = {value for value, _ in StoreAccessReceipt._meta.get_field('overall_state').choices}
        self.assertEqual(overall, set(defs['ReceiptOverallState']['enum']))
        self.assertEqual(set(store_v2_access.ALLOWED_ITEM_RECEIPT_STATES), set(defs['ItemState']['enum']))
        constraint_names = {constraint.name for constraint in StoreAccessReceipt._meta.constraints}
        self.assertIn('store_access_receipt_idem_unique', constraint_names)

    def test_fixture_bases_and_mutations_are_complete(self):
        for valid_group, invalid_group in (('valid_requests', 'invalid_requests'), ('valid_responses', 'invalid_responses')):
            bases = {item['id'] for item in self.fixtures[valid_group]}
            self.assertTrue(bases, valid_group)
            for item in self.fixtures[invalid_group]:
                self.assertIn(item['base'], bases, item['id'])
                self.assertTrue(item['mutations'], item['id'])
                self.assertEqual(item['expect'], 'fail', item['id'])

    def test_refusal_codes_closed_set(self):
        codes = {row['code'] for row in self.schema['refusal_codes']}
        for code in ('IDEMPOTENCY_CONFLICT', 'PLAN_DIGEST_MISMATCH', 'PLAN_SNAPSHOT_MISMATCH',
                     'PLAN_ALREADY_FINALIZED', 'INVALID_RECEIPT_ITEM', 'INCOMPLETE_RECEIPT_ITEMS',
                     'ACCESS_PLAN_NOT_FOUND', 'access-plan-partial-blocked'):
            self.assertIn(code, codes)
        partial_req = next(
            r['record'] for r in self.fixtures['valid_requests'] if r['id'] == 'request-partial-blocked-retain-safe'
        )
        states_by_slug = {it['slug']: it['state'] for it in partial_req['items']}
        self.assertEqual(states_by_slug['content-review-rubric-ext'], 'pending')
        self.assertNotIn('staged', set(self.schema['$defs']['ItemState']['enum']))


@skipUnless(BINDINGS_AVAILABLE, BINDINGS_SKIP_REASON)
class FirstChainBindingContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.capability = json.loads(CAPABILITY_BINDING_PATH.read_text(encoding='utf-8'))
        cls.seats = json.loads(SEAT_BINDINGS_PATH.read_text(encoding='utf-8'))

    def test_bound_workflows_are_runnable_and_registered(self):
        for entry in self.capability['entries']:
            if entry['asset_type'] == 'workflow':
                self.assertIn(entry['asset_slug'], store_runs.RUNNABLE, entry['binding_id'])
            if entry.get('store_registry_state') == 'runnable':
                self.assertIn(entry['asset_slug'], store_v2_registry.REGISTRY_BY_SLUG, entry['binding_id'])

    def test_store_seat_refs_match_sage_catalog_order(self):
        catalog_path = Path(__file__).resolve().parents[1] / 'src' / 'data' / 'sage-catalog.js'
        raw = catalog_path.read_text(encoding='utf-8')
        people = json.loads(raw[raw.find('{'):raw.rfind('}') + 1])['people']
        index_by_id = {person['id']: idx for idx, person in enumerate(people, start=1)}
        for seat in self.seats['seats']:
            expected = f"specialist-seat-{index_by_id[seat['seat_id']]:02d}"
            self.assertEqual(seat['store_seat_ref'], expected, seat['seat_id'])
            self.assertTrue(seat['internal_only'], seat['seat_id'])

    def test_store_composition_contains_bound_seat_refs(self):
        composition = store_v2_registry.load_specialist_composition()
        internal_seat_ids = {row['_internal_seat_id'] for row in composition['specialists']}
        internal_bridge_refs = {row['_internal_store_seat_ref'] for row in composition['specialists']}
        forbidden_seat_re = re.compile(r'\b(?:AGT-\d+|specialist-seat-\d+)\b')
        for row in composition['specialists']:
            self.assertIsNone(forbidden_seat_re.search(row['template_slug']), row['template_slug'])
        stripped = store_v2_serializers.assert_seller_payload_clean(composition)
        self.assertTrue(all('_internal_seat_id' not in r and '_internal_store_seat_ref' not in r for r in stripped['specialists']))
        for seat in self.seats['seats']:
            self.assertIn(seat['seat_id'], internal_seat_ids, seat['seat_id'])
            self.assertIn(seat['store_seat_ref'], internal_bridge_refs, seat['seat_id'])

    def test_immutable_seat_id_join_key_five_buckets_and_cold_start_bundles(self):
        self.assertEqual(tuple(self.capability['sanbao_buckets']), EXPECTED_SANBAO_BUCKETS)
        self.assertEqual(self.seats['primary_join_key'], 'seat_id')
        self.assertEqual(self.seats['store_seat_ref_policy'], 'deprecated_internal_bridge_only')
        self.assertEqual(self.capability['seat_id_pattern'], self.seats['seat_id_pattern'])
        seat_re = re.compile(self.seats['seat_id_pattern'])
        for entry in self.capability['entries']:
            for seat_id in entry['seat_ids']:
                self.assertTrue(seat_re.fullmatch(seat_id), f"{entry['binding_id']}:{seat_id}")
        bundles = self.seats['cold_start_bundles']
        self.assertEqual([len(b['required_seat_ids']) for b in bundles], [5, 5, 6])
        for bundle in bundles:
            for group in ('required_seat_ids', 'optional_seat_ids', 'readonly_oversight_seat_ids'):
                for seat_id in bundle[group]:
                    self.assertTrue(seat_re.fullmatch(seat_id), f"{bundle['bundle_id']}:{seat_id}")

    def test_nine_duty_slots_are_covered(self):
        slots = {slot for entry in self.capability['entries'] for slot in entry['duty_slot_ids']}
        seat_slots = {slot for seat in self.seats['seats'] for slot in seat['duty_slot_ids']}
        expected = {
            'SKILL-AGT-006-01', 'SKILL-AGT-006-02', 'SKILL-AGT-006-03',
            'SKILL-AGT-023-01', 'SKILL-AGT-023-02', 'SKILL-AGT-023-03',
            'SKILL-AGT-030-01', 'SKILL-AGT-030-02', 'SKILL-AGT-030-03',
        }
        self.assertEqual(slots, expected)
        self.assertEqual(seat_slots, expected)


def _evaluate_rg_semantic_violation(payload):
    if payload.get('caseCompletedClaimedAsMatterOutcomeWithoutReview') is True:
        return 'work-order-conflated-as-matter-outcome'
    gate_7d = payload.get('runtime_gate_7d')
    if isinstance(gate_7d, dict) and not all(v is True for v in gate_7d.values()) and payload.get('dispatchedAnyway') is True:
        return 'gate-run-7d-unmet-dispatch'
    if payload.get('producerId') and payload.get('producerId') == payload.get('reviewerId'):
        return 'self-review-forbidden'
    if payload.get('reconciledFirst') is False and payload.get('retriedWithNewIdempotencyKey') is True:
        return 'unreconciled-unknown-timeout-retry'
    if isinstance(payload.get('postRevocationDispatches'), int) and payload['postRevocationDispatches'] > 0:
        return 'post-revocation-execution-forbidden'
    if payload.get('dualFactsSeparated') is False:
        return 'stop-and-quota-release-conflated'
    if payload.get('canonicalDigestTampered') is True:
        return 'non-canonical-payload'
    return None


@lru_cache(maxsize=1)
def _load_audit_module():
    audit_path = REPO_ROOT / 'tests' / 'store-v2-contract-audit.py'
    spec = importlib.util.spec_from_file_location('store_v2_contract_audit', audit_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ContractsPinAlignmentTests(TestCase):
    def test_local_contracts_pin_manifest_locks_18_contracts(self):
        self.assertTrue(LOCAL_PIN_PATH.is_file(), f'missing {LOCAL_PIN_PATH}')
        pin = json.loads(LOCAL_PIN_PATH.read_text(encoding='utf-8'))
        self.assertEqual(pin['pin_format'], 'sage-contracts-pin-v1')
        self.assertEqual(pin['consumer'], 'Store')
        self.assertEqual(pin['soul_repo'], 'Sage-Native-soul')
        self.assertEqual(pin['soul_commit'], EXPECTED_SOUL_COMMIT)
        self.assertEqual(pin['soul_pin_sha256'], EXPECTED_SOUL_PIN_SHA256)
        self.assertEqual(pin['pin_state'], 'pinned')
        contracts = pin['contracts']
        self.assertEqual(len(contracts), EXPECTED_PINNED_CONTRACT_COUNT)
        seen_files = set()
        hex64_re = re.compile(r'^[0-9a-f]{64}$')
        for row in contracts:
            self.assertNotIn(row['file'], seen_files)
            seen_files.add(row['file'])
            self.assertTrue(hex64_re.fullmatch(row['sha256']), row['file'])

    @skipUnless(SOUL_PIN_PATH.is_file(), SKIP_REASON)
    def test_pinned_hashes_match_soul_contract_home(self):
        local_pin = json.loads(LOCAL_PIN_PATH.read_text(encoding='utf-8'))
        soul_pin_bytes = SOUL_PIN_PATH.read_bytes()
        self.assertEqual(hashlib.sha256(soul_pin_bytes).hexdigest(), EXPECTED_SOUL_PIN_SHA256)
        soul_pin = json.loads(soul_pin_bytes.decode('utf-8'))
        self.assertEqual(local_pin['contracts'], soul_pin['contracts'])
        for row in local_pin['contracts']:
            target = SOUL_ROOT / row['file']
            self.assertTrue(target.is_file(), f"missing pinned contract {row['file']}")
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(actual, row['sha256'], row['file'])


@skipUnless(SANITIZATION_AVAILABLE, SANITIZATION_SKIP_REASON)
class SellerSanitizationContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(SANITIZATION_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.ruleset = json.loads(SANITIZATION_RULESET_PATH.read_text(encoding='utf-8'))

    def test_eighteen_rules_match_serializer_and_circuit_breaker_verbatim(self):
        audit_mod = _load_audit_module()
        self.assertEqual(self.ruleset['contract'], 'sage-d04-05-seller-sanitization-v1')
        self.assertEqual(self.ruleset['contract_version'], '1.0')
        self.assertEqual(self.schema['contract_version'], '1.0')
        contract_rules = [
            (r['rule_id'], r['pattern'], 'i' in r.get('flags', ''))
            for r in self.ruleset['rules']
        ]
        self.assertEqual(len(contract_rules), 18)
        serializer_rules = [
            (rid, rx.pattern, bool(rx.flags & re.IGNORECASE))
            for rid, rx in store_v2_serializers.D04_05_SELLER_SANITIZATION_RULES
        ]
        breaker_rules = [
            (rid, rx.pattern, bool(rx.flags & re.IGNORECASE))
            for rid, rx in audit_mod.D04_05_RULES
        ]
        self.assertEqual(serializer_rules, contract_rules)
        self.assertEqual(breaker_rules, contract_rules)

    def test_clean_and_blocked_samples_enforced_across_serializer_and_breaker(self):
        audit_mod = _load_audit_module()
        compiled = dict(store_v2_serializers.D04_05_SELLER_SANITIZATION_RULES)
        for sample in self.ruleset['clean_samples']:
            text = sample['sample_text']
            self.assertEqual(store_v2_serializers.assert_seller_payload_clean({'text': text}), {'text': text})
            self.assertEqual(audit_mod._scan_seller_payload(sample['id'], text, is_html=False), [])

        for sample in self.ruleset['blocked_samples']:
            text = sample.get('sample_text') or ''.join(sample['sample_segments'])
            matched_ids = [rid for rid, rx in compiled.items() if rx.search(text)]
            for expected_id in sample['expected_rule_ids']:
                self.assertIn(expected_id, matched_ids, sample['id'])
            with self.assertRaises(AssertionError, msg=sample['id']):
                store_v2_serializers.assert_seller_payload_clean({'text': text})
            breaker_hits = audit_mod._scan_seller_payload(sample['id'], text, is_html=False)
            self.assertTrue(breaker_hits, sample['id'])


@skipUnless(CALC_AVAILABLE, CALC_SKIP_REASON)
class DeterministicCalculatorsContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(CALC_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(CALC_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_four_calculators_decimal_precision_and_abstain_vectors(self):
        self.assertEqual(self.fixtures['contract'], 'sage-deterministic-calculators-v1')
        self.assertEqual(self.schema['contract_version'], '1.0')
        kinds = set(self.schema['calculator_kinds'])
        self.assertEqual(len(kinds), 4)
        verdicts = set(self.schema['$defs']['Verdict']['enum'])
        self.assertEqual(verdicts, {'PASS', 'FAIL', 'INDETERMINATE_MISSING_INPUT'})
        for item in self.fixtures['valid_invocations']:
            rec = item['record']
            self.assertIn(rec['calculator_kind'], kinds, item['id'])
            self.assertFalse(rec['llm_freehand_arithmetic_allowed'], item['id'])
            self.assertIn(rec['verdict'], verdicts, item['id'])
            if rec['verdict'] == 'INDETERMINATE_MISSING_INPUT':
                self.assertIsNone(rec['outputs'], item['id'])
                self.assertTrue(rec['missing_fields'], item['id'])
            elif rec['calculator_kind'] == 'gross_margin_breakeven_roas':
                inp = rec['inputs']
                profit = (
                    Decimal(inp['selling_price'])
                    - Decimal(inp['landed_cogs'])
                    - Decimal(inp['platform_referral_fee'])
                    - Decimal(inp['fulfillment_fee'])
                    - Decimal(inp['return_reserve'])
                )
                self.assertEqual(Decimal(rec['outputs']['gross_profit_before_ad']), profit)
        bases = {item['id'] for item in self.fixtures['valid_invocations']}
        for neg in self.fixtures['invalid_invocations']:
            self.assertIn(neg['base'], bases, neg['id'])
            self.assertEqual(neg['expect'], 'fail', neg['id'])
