"""D-68 consumer test: shared desktop-bearer v1 fixtures against Store routes and envelopes.

Runs when the soul-repo contract home is present (sibling checkout or SAGE_CONTRACTS_DIR).
A single-repo CI checkout skips visibly with the skip reason; it does not silently pass.
"""
import json
import os
import re
from pathlib import Path
from unittest import mock, skipUnless

from django.test import Client, TestCase
from django.urls import resolve

from . import desktop_auth, store_runs, store_v2_access, store_v2_registry, store_v2_trial_remote
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE
from .models import StoreAccessPlan, StoreAccessReceipt, StoreRunMatterBinding

EXPECTED_CONTRACT_VERSION = '1.1'
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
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
                     'CLAIM_TICKET_EXPIRED', 'INVALID_CLAIM_TICKET', 'INVALID_REQUEST'):
            self.assertIn(code, codes)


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
        for code in ('IDEMPOTENCY_CONFLICT', 'PLAN_DIGEST_MISMATCH', 'PLAN_ALREADY_FINALIZED',
                     'INVALID_RECEIPT_ITEM', 'INCOMPLETE_RECEIPT_ITEMS', 'ACCESS_PLAN_NOT_FOUND'):
            self.assertIn(code, codes)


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
        refs = {row['template_slug'] for row in composition['specialists']}
        for seat in self.seats['seats']:
            self.assertIn(seat['store_seat_ref'], refs, seat['seat_id'])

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
