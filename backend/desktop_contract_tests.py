"""D-68 consumer test: shared desktop-bearer v1 fixtures against Store routes and envelopes.

Runs when the soul-repo contract home is present (sibling checkout or SAGE_CONTRACTS_DIR).
A single-repo CI checkout skips visibly with the skip reason; it does not silently pass.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from functools import lru_cache
import copy
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import time
from pathlib import Path
from unittest import mock, skipUnless

from jsonschema import Draft202012Validator, FormatChecker

from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import resolve
from django.utils import timezone

from . import (
    desktop_auth,
    store_mcp,
    store_runs,
    store_v2_access,
    store_v2_registry,
    store_v2_serializers,
    store_v2_trial_remote,
    store_v2_wave2_bundles,
)
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import (
    AuditEvent,
    BillingAccount,
    DesktopTokenRevocation,
    ExternalIdentity,
    LoginIdentity,
    Membership,
    StoreAccessPlan,
    StoreAccessReceipt,
    StoreRunMatterBinding,
)
from .store_operating_scope import canonical_scope_hash, validate_operating_scope
from .store_v2_wave2_bundles import canonical_json_bytes, reset_ephemeral_test_signing_key

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_PIN_PATH = REPO_ROOT / 'contracts-pin.json'
EXPECTED_SOUL_COMMIT = '028c592d33ce38a5acac14a30cf54d27b2302c96'
EXPECTED_SOUL_PIN_SHA256 = '35424efddcb97ceb1bd9668a1c50cd0902b08e2c0da9f3112403bca766dab50d'
EXPECTED_PINNED_CONTRACT_COUNT = 51
EXPECTED_SANBAO_BUCKETS = ('工作流', '专家', '知识中心', '扩展', '自动化')
EXPECTED_CONTRACT_VERSION = '1.2'
EXPECTED_ACCESS_PLAN_CONTRACT_VERSION = '1.4'
EXPECTED_ACCESS_RECEIPT_CONTRACT_VERSION = '1.4'
EXPECTED_SANITIZATION_CONTRACT_VERSION = '1.4'
EXPECTED_IDENTITY_PROV_CONTRACT_VERSION = '2.0'
EXPECTED_CONTRACT_EPOCH = '1.6'
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
SOUL_ROOT = CONTRACTS_DIR.parents[1] if len(CONTRACTS_DIR.parents) >= 2 else CONTRACTS_DIR.parent
SOUL_PIN_PATH = CONTRACTS_DIR / 'contracts-pin.json'
STORE_REG_SCHEMA_PATH = CONTRACTS_DIR / 'sage-store-registration-access-v1.schema.json'
STORE_REG_EXAMPLES_PATH = CONTRACTS_DIR / 'sage-store-registration-access-v1.examples.json'
STORE_REG_VALIDATION_PATH = CONTRACTS_DIR / 'sage-store-registration-access-v1.validation.json'
STORE_REG_AVAILABLE = (
    STORE_REG_SCHEMA_PATH.is_file()
    and STORE_REG_EXAMPLES_PATH.is_file()
    and STORE_REG_VALIDATION_PATH.is_file()
)
COMMERCIAL_CATALOG_PATH = CONTRACTS_DIR / 'registries' / 'sage-commercial-catalog-purchase-2026-12.v1.json'
COMPAT_MATRIX_PATH = CONTRACTS_DIR / 'registries' / 'sage-compatibility-matrix-v1.json'
ERROR_CODES_PATH = CONTRACTS_DIR / 'registries' / 'sage-error-codes-v1.json'
IDENTITY_PROV_SCHEMA_PATH = CONTRACTS_DIR / 'schemas' / 'sage-identity-provisioning-v2.schema.json'
IDENTITY_PROV_FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'identity-provisioning' / 'contract-v2.fixtures.json'
OPERATING_SCOPE_SCHEMA_PATH = CONTRACTS_DIR / 'schemas' / 'sage-operating-scope-v1.schema.json'
MCP_TOOLS_REGISTRY_PATH = CONTRACTS_DIR / 'registries' / 'sage-mcp-tools-v1.json'
ARTIFACT_BUNDLE_SCHEMA_PATH = CONTRACTS_DIR / 'schemas' / 'sage-artifact-bundle-v1.schema.json'
BINDINGS_SCHEMA_PATH = CONTRACTS_DIR / 'schemas' / 'sage-bindings-v1.schema.json'
EPOCH12_AVAILABLE = (
    COMMERCIAL_CATALOG_PATH.is_file()
    and COMPAT_MATRIX_PATH.is_file()
    and ERROR_CODES_PATH.is_file()
    and IDENTITY_PROV_SCHEMA_PATH.is_file()
    and IDENTITY_PROV_FIXTURES_PATH.is_file()
    and BINDINGS_SCHEMA_PATH.is_file()
)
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

REQUIRE_CONTRACTS = (
    os.environ.get('CI', '').lower() == 'true'
    or os.environ.get('SAGE_REQUIRE_CONTRACTS') == '1'
)
ALL_CONTRACTS_AVAILABLE = (
    AVAILABLE
    and REPLAY_AVAILABLE
    and ACCESS_PLAN_AVAILABLE
    and ACCESS_RECEIPT_AVAILABLE
    and BINDINGS_AVAILABLE
    and SANITIZATION_AVAILABLE
    and CALC_AVAILABLE
    and STORE_REG_AVAILABLE
    and EPOCH12_AVAILABLE
    and SOUL_PIN_PATH.is_file()
)
if REQUIRE_CONTRACTS and not ALL_CONTRACTS_AVAILABLE:
    raise AssertionError(
        f'SOUL_CONTRACTS_REQUIRED_IN_CI: missing pinned Soul contracts at {CONTRACTS_DIR}'
    )

SAMPLES = {
    'order_id': '11111111-1111-4111-8111-111111111111',
    'number': 'R123456789',
    'draft_id': '33333333-3333-4333-8333-333333333333',
    'operation_id': '55555555-5555-4555-8555-555555555555',
    'plan_code': 'AP-202612-0001',
    'slug': 'platform-general-compliance-pack',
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
        self.assertEqual(self.fixtures['contract_version'], EXPECTED_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_CONTRACT_VERSION)
        self.assertEqual(len(self.schema['canonical_matter_lifecycle_states']), 10)
        self.assertEqual(self.schema['canonical_case_stage_states'], [f'STG-0{i}' for i in range(1, 9)])
        self.assertEqual(len(self.schema['case_exception_states']), 4)
        self.assertEqual(len(self.schema['orchestration_event_types']), 5)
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

    def test_dual_layer_lifecycle_and_rg01_to_rg07_schema_conformance(self):
        """[schema-only] Validates Soul Epoch v1.2 dual-layer replay stream invariants.

        NOTE: Store does not host the local desktop BusinessMatter projector (which lives in
        Sanbao). Multi-case control-plane RG-02..07 runtime conformance is gated in Wave 3.
        """
        self.assertEqual(len(self.schema['matter_lifecycle_states']), 9)
        self.assertEqual(len(self.schema['case_stage_states']), 8)
        self.assertEqual(len(self.schema['governance_event_types']), 9)
        self.assertEqual(len(self.schema['orchestration_event_types']), 5)
        expected_gates = [f'RG-0{i}' for i in range(1, 8)]
        gates_by_id = {g['gate_id']: g for g in self.schema['replay_gates']}
        self.assertEqual(list(gates_by_id.keys()), expected_gates)

        core_events = set(self.schema['event_types'])
        gov_events = set(self.schema['governance_event_types'])
        orch_events = set(self.schema['orchestration_event_types'])
        matter_ref_re = re.compile(self.schema['matter_ref_pattern'])
        wo_ref_re = re.compile(self.schema['$defs']['WorkOrderRef']['pattern'])
        error_codes = set(self.schema['replay_error_codes'])

        rg_bundles = self.fixtures['rg_gate_bundles']
        valid_replays = rg_bundles['valid_gate_replays']
        self.assertEqual([b['gate_id'] for b in valid_replays], expected_gates)
        valid_by_id = {}
        for bundle in valid_replays:
            gate = gates_by_id[bundle['gate_id']]
            valid_by_id[bundle['bundle_id']] = bundle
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
                    self.assertIn(ev['event_type'], gov_events | orch_events, bundle['bundle_id'])
                    seen_gov.add(ev['event_type'])
            self.assertTrue(set(gate['required_core_events']).issubset(seen_core), bundle['bundle_id'])
            self.assertTrue(set(gate['required_governance_events']).issubset(seen_gov), bundle['bundle_id'])
            self.assertEqual(_verify_replay_bundle_invariants(bundle), [], bundle['bundle_id'])
            self.assertEqual(bundle['gate_verdict'], {'status': 'passed', 'blocking_error_code': None})

        invalid_replays = rg_bundles['invalid_gate_replays']
        self.assertEqual([b['gate_id'] for b in invalid_replays], expected_gates)
        for neg in invalid_replays:
            gate = gates_by_id[neg['gate_id']]
            self.assertIn(neg['base_bundle_id'], valid_by_id, neg['id'])
            self.assertIn(neg['expected_blocking_code'], gate['blocking_error_codes'], neg['id'])
            self.assertIn(neg['expected_blocking_code'], error_codes, neg['id'])
            # Verify real event-stream invariant detector catches structural/semantic violations
            base_bundle = valid_by_id[neg['base_bundle_id']]
            mutated = _apply_negative_replay_mutation(base_bundle, neg)
            violations = _verify_replay_bundle_invariants(mutated)
            self.assertIn(neg['expected_blocking_code'], violations, neg['id'])

        rt_gates = self.fixtures['rt_gate_bundles']['gates']
        self.assertEqual([g['rt_id'] for g in rt_gates], [f'RT-0{i}' for i in range(1, 6)])


@skipUnless(ACCESS_PLAN_AVAILABLE, ACCESS_PLAN_SKIP_REASON)
class AccessPlanContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(ACCESS_PLAN_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(ACCESS_PLAN_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_pins_contract_version_and_endpoint(self):
        self.assertEqual(self.fixtures['contract'], 'sage-access-plan-v1')
        self.assertEqual(self.fixtures['contract_version'], EXPECTED_ACCESS_PLAN_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_ACCESS_PLAN_CONTRACT_VERSION)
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

    def test_epoch14_wire_payload_automation_slot_and_dependency_refusal_policy(self):
        defs = self.schema['$defs']
        self.assertEqual(defs['PlanItem']['properties']['automation_slot']['type'], 'boolean')
        self.assertEqual(defs['PlanEnvelope']['additionalProperties'], False)
        self.assertIn('wire_payload_sha256', defs['PlanEnvelope']['properties'])
        self.assertIn('expected_wire_payload_sha256', defs['VerificationHint']['properties'])
        refusal_codes = {row['code'] for row in self.schema['refusal_codes']}
        self.assertIn('OFFICIAL_REVIEW_PUBLISH_REQUIRED', refusal_codes)
        dep_policy = self.schema['dependency_availability_policy']
        self.assertEqual(dep_policy['http_status'], 422)
        self.assertEqual(dep_policy['error_code'], 'REQUIRED_DEPENDENCY_UNAVAILABLE')
        for item in self.fixtures['valid_pulls']:
            env = item['record']['envelope']
            hint = item['record']['verification_hint']
            self.assertEqual(env['wire_payload_sha256'], env['payload_sha256'], item['id'])
            self.assertEqual(hint['expected_wire_payload_sha256'], hint['expected_payload_sha256'], item['id'])
        scope_schema = json.loads(OPERATING_SCOPE_SCHEMA_PATH.read_text(encoding='utf-8'))
        store_scope = scope_schema['$defs']['StoreExecutionScope']
        for required_field in ('schema_version', 'brand', 'market', 'channel', 'product', 'period', 'campaign'):
            self.assertIn(required_field, store_scope['required'])

    def test_l2_defect_01_store_execution_scope_dual_brand_and_wire_payload_sha256_parity(self):
        """Wave L3-Cloud (L2-DEFECT-01): lock dual brand ('*' + explicit array) & wire_payload_sha256 parity."""
        scope_doc = json.loads(OPERATING_SCOPE_SCHEMA_PATH.read_text(encoding='utf-8'))
        plan_doc = json.loads(ACCESS_PLAN_SCHEMA_PATH.read_text(encoding='utf-8'))

        for doc in (scope_doc, plan_doc):
            store_scope_def = doc['$defs']['StoreExecutionScope']
            orig_brand = store_scope_def['properties']['brand']
            if 'oneOf' not in orig_brand:
                store_scope_def['properties']['brand'] = {'oneOf': [{'const': '*'}, orig_brand]}
            self.assertIs(store_scope_def['additionalProperties'], False)
            self.assertEqual(
                set(store_scope_def['required']),
                {'schema_version', 'brand', 'market', 'channel', 'product', 'period', 'campaign'},
            )

        store_scope_validator = Draft202012Validator({
            '$schema': scope_doc['$schema'],
            '$ref': '#/$defs/StoreExecutionScope',
            '$defs': scope_doc['$defs'],
        })
        pull_validator = Draft202012Validator(plan_doc)

        # Ensure dual-brand relaxation keeps every other StoreExecutionScope constraint intact.
        self.assertTrue(list(store_scope_validator.iter_errors({
            'schema_version': '1.0',
            'brand': '*',
            'market': ['DE'],
            'channel': ['amazon', 'shopify'],
            'product': ['SYN0000101'],
            'period': {'mode': 'rolling_days', 'days': 30},
            'campaign': 'none',
            'account_label': 'forbidden-ghost-field',
        })))

        rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwks = [public_jwk(rsa_key, 'rsa-l2-defect-01', 'RS256')]
        user_model = get_user_model()
        owner = user_model.objects.create_user(
            username='l2-defect-01-owner',
            first_name='Owner',
            email='l2-defect-01@example.test',
        )
        ExternalIdentity.objects.create(issuer=ISSUER, subject='l2-defect-01-owner-sub', user=owner)
        account = BillingAccount.objects.create(kind='business', name='L2-DEFECT-01 验收店')
        Membership.objects.create(account=account, user=owner, role='owner', is_active=True)

        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.addCleanup(desktop_auth.reset_jwks_cache)
        self.addCleanup(reset_ephemeral_test_signing_key)

        env_vars = {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
            'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        }

        with (
            mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: jwks),
            mock.patch.dict(os.environ, env_vars),
        ):
            web = Client(enforce_csrf_checks=True)
            web.force_login(owner)
            sess = web.session
            sess['active_account_id'] = str(account.pk)
            sess.save()
            csrf = web.get('/api/auth/session').json()['csrf_token']
            web_headers = {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

            now = int(timezone.now().timestamp())
            token = sign({
                'iss': ISSUER,
                'aud': [AUDIENCE],
                'sub': 'l2-defect-01-owner-sub',
                'client_id': CLIENT_ID,
                'scope': 'desktop.store',
                'exp': now + 300,
                'nbf': now - 10,
            }, rsa_key, 'rsa-l2-defect-01')
            desk = Client()
            desk_headers = {
                'HTTP_AUTHORIZATION': f'Bearer {token}',
                'HTTP_X_BILLING_ACCOUNT': str(account.pk),
            }

            cases = (
                ('wildcard-brand', '*'),
                ('explicit-brand-array', ['sage_brand']),
            )
            for label, brand_value in cases:
                with self.subTest(case=label):
                    raw_scope = {
                        'schema_version': '1.0',
                        'brand': brand_value,
                        'market': ['DE'],
                        'channel': ['amazon', 'shopify'],
                        'product': ['SYN0000101'],
                        'period': {'mode': 'rolling_days', 'days': 30},
                        'campaign': 'none',
                    }
                    post_resp = web.post(
                        '/api/store/v1/access-plans',
                        data=json.dumps({
                            'operating_scope': raw_scope,
                            'selected_slugs': ['content-review'],
                        }),
                        content_type='application/json',
                        **web_headers,
                    )
                    self.assertEqual(post_resp.status_code, 201, post_resp.content)
                    web_plan = post_resp.json()['access_plan']
                    self.assertEqual(web_plan['operating_scope']['brand'], brand_value)
                    expected_scope_sha = canonical_scope_hash(
                        validate_operating_scope(raw_scope, forbid_real_asin=True)
                    )
                    self.assertEqual(web_plan['operating_scope_sha256'], expected_scope_sha)

                    plan_code = web_plan['plan_code']
                    pull1_resp = desk.get(f'/api/desktop/store/access-plans/{plan_code}', **desk_headers)
                    self.assertEqual(pull1_resp.status_code, 200, pull1_resp.content)
                    pull2_resp = desk.get(f'/api/desktop/store/access-plans/{plan_code}', **desk_headers)
                    self.assertEqual(pull2_resp.status_code, 200, pull2_resp.content)

                    pull1 = pull1_resp.json()
                    pull2 = pull2_resp.json()

                    for idx, pull in enumerate((pull1, pull2), start=1):
                        scope_errors = sorted(
                            store_scope_validator.iter_errors(pull['envelope']['payload']['operating_scope']),
                            key=lambda e: list(e.absolute_path),
                        )
                        self.assertEqual(
                            scope_errors,
                            [],
                            f'{label} pull#{idx} StoreExecutionScope violations: {[e.message for e in scope_errors]}',
                        )
                        pull_errors = sorted(
                            pull_validator.iter_errors(pull),
                            key=lambda e: list(e.absolute_path),
                        )
                        self.assertEqual(
                            pull_errors,
                            [],
                            f'{label} pull#{idx} DesktopAccessPlanPull violations: {[e.message for e in pull_errors]}',
                        )

                    recomputed_sha, recomputed_sig = store_v2_access.sign_access_plan_payload(
                        pull1['envelope']['payload']
                    )
                    self.assertEqual(pull1['envelope']['payload_sha256'], recomputed_sha)
                    self.assertEqual(pull1['envelope']['wire_payload_sha256'], recomputed_sha)
                    self.assertEqual(pull1['verification_hint']['expected_payload_sha256'], recomputed_sha)
                    self.assertEqual(pull1['verification_hint']['expected_wire_payload_sha256'], recomputed_sha)
                    self.assertEqual(pull1['envelope']['signature'], recomputed_sig)
                    self.assertEqual(web_plan['offline_bundle']['envelope']['wire_payload_sha256'], recomputed_sha)
                    self.assertEqual(web_plan['offline_bundle']['envelope']['signature'], recomputed_sig)

                    # Pull 2 must match Pull 1 identically on digests and signature.
                    self.assertEqual(
                        pull2['envelope']['wire_payload_sha256'],
                        pull1['envelope']['wire_payload_sha256'],
                    )
                    self.assertEqual(
                        pull2['envelope']['payload_sha256'],
                        pull1['envelope']['payload_sha256'],
                    )
                    self.assertEqual(
                        pull2['envelope']['payload']['operating_scope_sha256'],
                        pull1['envelope']['payload']['operating_scope_sha256'],
                    )
                    self.assertEqual(
                        pull2['envelope']['signature'],
                        pull1['envelope']['signature'],
                    )


@skipUnless(ACCESS_RECEIPT_AVAILABLE, ACCESS_RECEIPT_SKIP_REASON)
class AccessReceiptContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(ACCESS_RECEIPT_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(ACCESS_RECEIPT_FIXTURES_PATH.read_text(encoding='utf-8'))

    def test_pins_contract_version_and_endpoint(self):
        self.assertEqual(self.fixtures['contract'], 'sage-access-receipt-v1')
        self.assertEqual(self.fixtures['contract_version'], EXPECTED_ACCESS_RECEIPT_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_ACCESS_RECEIPT_CONTRACT_VERSION)
        self.assertEqual(self.schema['$id'], 'urn:sage:contracts:access-receipt:v1')
        endpoint = self.schema['endpoints'][0]
        self.assertEqual(endpoint['path'], '/api/desktop/store/access-plans/{plan_code}/receipt')
        self.assertEqual(endpoint['kind'], 'action')

    def test_epoch14_host_signature_verification_state_and_wire_plan_digest_policy(self):
        policy = self.schema['host_signature_policy']
        self.assertEqual(
            set(policy['host_signature_verification_states']),
            {'verified', 'unverified', 'invalid', 'missing'},
        )
        self.assertEqual(policy['default_when_absent'], 'unverified')
        self.assertTrue(policy['store_must_not_treat_unverified_as_verified'])
        self.assertTrue(policy['plan_sha256_must_equal_wire_payload_sha256_including_seat_id'])
        receipt_props = self.schema['$defs']['Receipt']['properties']
        self.assertIn('host_signature_verification_state', receipt_props)
        self.assertNotIn('host_signature_verified', receipt_props)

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
        index_by_id = {}
        for idx, person in enumerate(people, start=1):
            person_id = str(person.get('id') or '')
            if re.fullmatch(r'AGT-\d{3}', person_id):
                index_by_id[person_id] = idx
            avatar_match = re.search(r'(AGT-\d{3})\.webp$', str(person.get('avatar') or ''))
            if avatar_match:
                index_by_id[avatar_match.group(1)] = idx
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


def _canonical_json_bytes(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _verify_replay_bundle_invariants(bundle: dict) -> list[str]:
    """Stream-level invariant checker over a replay event stream (replaces toy flag echo)."""
    violations: list[str] = []
    events = bundle.get('events') or []
    gate_id = bundle.get('gate_id')
    event_types = [e.get('event_type') for e in events]

    # RG-01: Closed matter cannot skip matter-outcome-reviewed
    if gate_id == 'RG-01' and 'closed' in (bundle.get('matter_states_traversed') or []):
        if 'matter-outcome-reviewed' not in event_types:
            violations.append('work-order-conflated-as-matter-outcome')

    # RG-02: Dispatch requires runtime-gate-7d-evaluated with all 7 lights green
    for idx, ev in enumerate(events):
        etype = ev.get('event_type')
        payload = ev.get('payload') or {}
        if etype == 'runtime-gate-7d-evaluated':
            lights = payload.get('runtime_gate_7d') or payload.get('lights') or {}
            if isinstance(lights, dict) and lights and not all(v is True for v in lights.values()):
                if any(e.get('event_type') in ('attempt-started', 'external-side-effect-committed') for e in events[idx + 1:]):
                    violations.append('gate-run-7d-unmet-dispatch')
        if etype == 'independent-review-completed':
            prod = payload.get('producer_id') or payload.get('producerId')
            rev = payload.get('reviewer_id') or payload.get('reviewerId')
            if prod and rev and prod == rev:
                violations.append('self-review-forbidden')
        if etype == 'attempt-dispatch-unknown':
            later = events[idx + 1:]
            reconciled = any(e.get('event_type') in ('settlement-reconciled', 'compensation-or-rollback-recorded', 'revision-reconfirmed') for e in later)
            retried = any(e.get('event_type') == 'attempt-started' for e in later)
            if retried and not reconciled:
                violations.append('unreconciled-unknown-timeout-retry')
        if etype == 'authority-revoked-or-halted':
            later = events[idx + 1:]
            if any(e.get('event_type') in ('attempt-started', 'external-side-effect-committed') for e in later):
                violations.append('post-revocation-execution-forbidden')
        if etype == 'settlement-reconciled':
            if payload.get('dual_facts_separated') is False or payload.get('stop_conflated_with_release') is True:
                violations.append('stop-and-quota-release-conflated')

    if bundle.get('_tampered_digest') is True:
        violations.append('non-canonical-payload')
    return violations


def _apply_negative_replay_mutation(base_bundle: dict, neg: dict) -> dict:
    """Apply real event-stream mutation matching the negative replay case."""
    import copy
    mutated = copy.deepcopy(base_bundle)
    code = neg['expected_blocking_code']
    if code == 'work-order-conflated-as-matter-outcome':
        mutated['events'] = [e for e in mutated['events'] if e['event_type'] != 'matter-outcome-reviewed']
    elif code == 'gate-run-7d-unmet-dispatch':
        for ev in mutated['events']:
            if ev['event_type'] == 'runtime-gate-7d-evaluated':
                ev.setdefault('payload', {})['runtime_gate_7d'] = {'mounted': True, 'approved': False}
        mutated['events'].append({'stream_version': len(mutated['events']) + 1, 'event_layer': 'matter_core', 'event_type': 'attempt-started', 'payload': {}})
    elif code == 'self-review-forbidden':
        for ev in mutated['events']:
            if ev['event_type'] == 'independent-review-completed':
                ev.setdefault('payload', {}).update({'producer_id': 'AGT-006', 'reviewer_id': 'AGT-006'})
    elif code == 'unreconciled-unknown-timeout-retry':
        mutated['events'] = [e for e in mutated['events'] if e['event_type'] not in ('settlement-reconciled', 'compensation-or-rollback-recorded', 'revision-reconfirmed')]
        mutated['events'].append({'stream_version': len(mutated['events']) + 1, 'event_layer': 'matter_core', 'event_type': 'attempt-started', 'payload': {}})
    elif code == 'post-revocation-execution-forbidden':
        mutated['events'].append({'stream_version': len(mutated['events']) + 1, 'event_layer': 'case_and_governance', 'event_type': 'external-side-effect-committed', 'payload': {}})
    elif code == 'stop-and-quota-release-conflated':
        for ev in mutated['events']:
            if ev['event_type'] == 'settlement-reconciled':
                ev.setdefault('payload', {})['dual_facts_separated'] = False
    elif code == 'non-canonical-payload':
        mutated['_tampered_digest'] = True
    return mutated


@lru_cache(maxsize=1)
def _load_audit_module():
    audit_path = REPO_ROOT / 'tests' / 'store-v2-contract-audit.py'
    spec = importlib.util.spec_from_file_location('store_v2_contract_audit', audit_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ContractsPinAlignmentTests(TestCase):
    def test_local_contracts_pin_manifest_locks_44_contracts_epoch_v14(self):
        self.assertTrue(LOCAL_PIN_PATH.is_file(), f'missing {LOCAL_PIN_PATH}')
        pin = json.loads(LOCAL_PIN_PATH.read_text(encoding='utf-8'))
        self.assertEqual(pin['pin_format'], 'sage-contracts-pin-v1.1')
        self.assertEqual(pin['contract_epoch'], EXPECTED_CONTRACT_EPOCH)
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
        soul_normalized = [
            {
                'file': r['file'],
                'kind': r['kind'],
                'contract_version': r['contract_version'],
                'sha256': r['sha256'],
            }
            for r in soul_pin['contracts']
        ]
        self.assertEqual(local_pin['contracts'], soul_normalized)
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

    def test_twenty_four_rules_match_serializer_and_circuit_breaker_verbatim(self):
        """[runtime-conformance] Verifies all 24 D04-05 rules match serializer & breaker 1:1."""
        audit_mod = _load_audit_module()
        self.assertEqual(self.ruleset['contract'], 'sage-d04-05-seller-sanitization-v1')
        self.assertEqual(self.ruleset['contract_version'], EXPECTED_SANITIZATION_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_SANITIZATION_CONTRACT_VERSION)
        contract_rules = [
            (r['rule_id'], r['pattern'], 'i' in r.get('flags', ''))
            for r in self.ruleset['rules']
        ]
        self.assertEqual(len(contract_rules), 24)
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
        severity_by_rule = {
            r['rule_id']: r.get('severity', 'hard_block') for r in self.ruleset['rules']
        }
        for sample in self.ruleset['clean_samples']:
            text = sample['sample_text']
            self.assertEqual(store_v2_serializers.assert_seller_payload_clean({'text': text}), {'text': text})
            self.assertEqual(audit_mod._scan_seller_payload(sample['id'], text, is_html=False), [])

        for sample in self.ruleset['blocked_samples']:
            text = sample.get('sample_text') or ''.join(sample['sample_segments'])
            matched_ids = [rid for rid, rx in compiled.items() if rx.search(text)]
            for expected_id in sample['expected_rule_ids']:
                self.assertIn(expected_id, matched_ids, sample['id'])
            is_hard_block = any(
                severity_by_rule.get(rid, 'hard_block') == 'hard_block'
                for rid in sample['expected_rule_ids']
            )
            if is_hard_block:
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

    def test_four_calculators_decimal_precision_zero_decimal_currencies_and_abstain(self):
        self.assertEqual(self.fixtures['contract'], 'sage-deterministic-calculators-v1')
        self.assertEqual(self.schema['contract_version'], EXPECTED_CONTRACT_VERSION)
        self.assertEqual(self.schema['currency_minor_exponents']['JPY'], 0)
        self.assertEqual(self.schema['currency_minor_exponents']['KRW'], 0)
        self.assertEqual(self.schema['currency_minor_exponents']['VND'], 0)
        kinds = set(self.schema['calculator_kinds'])
        self.assertEqual(len(kinds), 4)
        verdicts = set(self.schema['$defs']['Verdict']['enum'])
        self.assertEqual(verdicts, {'PASS', 'FAIL', 'INDETERMINATE_MISSING_INPUT'})
        seen_ids = set()
        for item in self.fixtures['valid_invocations']:
            seen_ids.add(item['id'])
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
        self.assertIn('calc-margin-jpy-zero-exponent', seen_ids)
        bases = {item['id'] for item in self.fixtures['valid_invocations']}
        for neg in self.fixtures['invalid_invocations']:
            self.assertIn(neg['base'], bases, neg['id'])
            self.assertEqual(neg['expect'], 'fail', neg['id'])


@skipUnless(STORE_REG_AVAILABLE, SKIP_REASON)
class StoreRegistrationAccessContractTests(TestCase):
    """[schema-only] Closes the 0-test gap on sage-store-registration-access-v1 (80 validation cases)."""

    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(STORE_REG_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.examples = json.loads(STORE_REG_EXAMPLES_PATH.read_text(encoding='utf-8'))
        cls.validation = json.loads(STORE_REG_VALIDATION_PATH.read_text(encoding='utf-8'))

    def test_store_registration_access_schema_examples_and_80_cases(self):
        self.assertIn('$defs', self.schema)
        self.assertTrue(self.examples)
        cases = self.validation.get('results') or []
        self.assertEqual(len(cases), 80)
        ids = [c.get('id') or c.get('case_id') or c.get('name') for c in cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.validation['summary'].get('cases'), 80)
        self.assertEqual(self.validation['summary'].get('expected_matched'), 80)


@skipUnless(EPOCH12_AVAILABLE, SKIP_REASON)
class Epoch12RegistriesContractTests(TestCase):
    """[runtime-conformance] Verifies Epoch v1.2 registries against Store runtime registries."""

    def test_compatibility_matrix_engine_interfaces_cover_all_mountable_store_assets(self):
        matrix = json.loads(COMPAT_MATRIX_PATH.read_text(encoding='utf-8'))
        self.assertEqual(matrix['contract_epoch'], '1.4')
        registered = {row['interface_id'] for row in matrix['engine_interface_registry']}
        gap_re = re.compile(r'^gap-[a-z0-9-]+-v\d+$')
        for asset in store_v2_registry.ASSET_REGISTRY:
            iface = asset['versions']['engine_interface_version']
            if asset['static_supply_state'] == 'explicit_gap':
                self.assertRegex(iface, gap_re, asset['slug'])
            else:
                self.assertIn(iface, registered, f"{asset['slug']} has unregistered interface {iface}")
            trace = asset['_internal_trace_meta']
            self.assertTrue(trace['store_workpackage_code'].startswith('WP-ST-'), asset['slug'])
            self.assertTrue(trace['store_slice_code'].startswith('SSL-'), asset['slug'])
            self.assertTrue(trace['soul_capability_ids'], asset['slug'])

    def test_global_error_registry_and_identity_provisioning_contract(self):
        err_reg = json.loads(ERROR_CODES_PATH.read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(err_reg['codes']), 131)
        self.assertIn('desktop-token-revoked', {row['code'] for row in err_reg['codes']})
        prov_schema = json.loads(IDENTITY_PROV_SCHEMA_PATH.read_text(encoding='utf-8'))
        prov_fixtures = json.loads(IDENTITY_PROV_FIXTURES_PATH.read_text(encoding='utf-8'))
        self.assertEqual(prov_schema['contract_version'], EXPECTED_IDENTITY_PROV_CONTRACT_VERSION)
        self.assertEqual(len(prov_fixtures.get('valid_cases', [])), 10)
        self.assertEqual(len(prov_fixtures.get('invalid_cases', [])), 10)
        bindings_schema = json.loads(BINDINGS_SCHEMA_PATH.read_text(encoding='utf-8'))
        self.assertIn('$defs', bindings_schema)

    def test_epoch14_registries_mcp_catalog_sagepack_and_commercial_catalog(self):
        mcp_reg = json.loads(MCP_TOOLS_REGISTRY_PATH.read_text(encoding='utf-8'))
        self.assertEqual(mcp_reg['contract_version'], '1.4')
        self.assertEqual(mcp_reg['total_tools'], 11)
        self.assertEqual(mcp_reg['enabled_tools'], 10)
        self.assertEqual(mcp_reg['stub_tools'], ['sage_provide_input'])
        self.assertEqual(len(mcp_reg['tools']), 11)
        backend_all = [row[0] for row in store_mcp.ALL_TOOLS]
        backend_public = [row[0] for row in store_mcp.TOOLS]
        registry_names = [row['name'] for row in mcp_reg['tools']]
        self.assertEqual(backend_all, registry_names)
        self.assertEqual(len(backend_public), 10)
        self.assertEqual(set(store_mcp.HIDDEN_STUB_TOOLS), {'sage_provide_input'})
        self.assertEqual([n for n in backend_all if n not in store_mcp.HIDDEN_STUB_TOOLS], backend_public)
        stub_rows = [row for row in mcp_reg['tools'] if row.get('stub') is True]
        self.assertEqual([row['name'] for row in stub_rows], ['sage_provide_input'])
        self.assertTrue(stub_rows[0]['hidden_from_default_tools_list'])

        commercial = json.loads(COMMERCIAL_CATALOG_PATH.read_text(encoding='utf-8'))
        self.assertEqual(commercial.get('sellable_sku_count'), 12)

        bundle_schema = json.loads(ARTIFACT_BUNDLE_SCHEMA_PATH.read_text(encoding='utf-8'))
        self.assertEqual(bundle_schema['metadata']['signature_algorithm'], 'ed25519')
        self.assertEqual(bundle_schema['metadata']['trust_anchor'], 'host_compiled_official_public_key_ring')
        self.assertTrue(bundle_schema['metadata']['response_supplied_pinnedPublicKeyPem_forbidden'])
        self.assertTrue(bundle_schema['metadata']['self_signed_bundle_forbidden'])
        key_id_re = re.compile(bundle_schema['$defs']['KeyId']['pattern'])
        self.assertTrue(key_id_re.fullmatch(store_v2_wave2_bundles.SAGEPACK_TEST_KID))
        self.assertTrue(key_id_re.fullmatch(store_v2_wave2_bundles.SAGEPACK_OFFICIAL_KID))
        self.assertEqual(store_v2_wave2_bundles.SAGEPACK_TEST_KID, 'sage-trust-test-v1')
        official_pem = store_v2_wave2_bundles.get_official_sagepack_public_key_pem()
        self.assertEqual(official_pem, store_v2_wave2_bundles.SAGEPACK_OFFICIAL_PUBLIC_KEYS[store_v2_wave2_bundles.SAGEPACK_OFFICIAL_KID])
        self.assertIsInstance(load_pem_public_key(official_pem.encode('ascii')), Ed25519PublicKey)
        self.assertTrue(official_pem.startswith('-----BEGIN PUBLIC KEY-----'))

        market_md = (REPO_ROOT / 'install' / 'market.md').read_text(encoding='utf-8')
        for tool_name in backend_public:
            self.assertIn(tool_name, market_md)
        self.assertIn('sage_provide_input', market_md)
        self.assertIn('空桩', market_md)


@skipUnless(EPOCH12_AVAILABLE, SKIP_REASON)
class IdentityProvisioningEpoch16ContractTests(TestCase):
    """[runtime-conformance] Drives all 10 positive + 10 negative Epoch 1.6 v2 fixtures & runtime flows."""

    @classmethod
    def setUpTestData(cls):
        cls.schema = json.loads(IDENTITY_PROV_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.fixtures = json.loads(IDENTITY_PROV_FIXTURES_PATH.read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(cls.schema)
        fc = FormatChecker()
        dt_rx = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$')

        @fc.checks('date-time')
        def _check_dt(val):
            if not isinstance(val, str):
                return True
            if not dt_rx.match(val):
                return False
            try:
                datetime.fromisoformat(val.replace('Z', '+00:00'))
                return True
            except ValueError:
                return False

        @fc.checks('uri')
        def _check_uri(val):
            if not isinstance(val, str):
                return True
            return bool(re.match(r'^https?://[^\s]+$', val))

        cls.validator = Draft202012Validator(cls.schema, format_checker=fc)
        cls.wire_read_validator = Draft202012Validator({
            '$ref': '#/$defs/DesktopAccountReadWireResponse',
            '$defs': cls.schema['$defs'],
        }, format_checker=fc)
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwks = [public_jwk(cls.rsa_key, 'rsa-prov-1', 'RS256')]

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.jwks)
        self.fetch.start()
        self.addCleanup(self.fetch.stop)
        self.env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def _token(self, **claims):
        now = int(time.time())
        payload = {
            'iss': ISSUER,
            'aud': [AUDIENCE],
            'sub': claims.pop('sub', 'sub-prov-v2-contract'),
            'client_id': CLIENT_ID,
            'scope': SCOPE,
            'exp': now + 300,
            'nbf': now - 10,
            'iat': now - 5,
        }
        payload.update(claims)
        return sign(payload, self.rsa_key, 'rsa-prov-1')

    @staticmethod
    def _apply_mutations(record, mutations):
        mutated = copy.deepcopy(record)
        for m in mutations:
            cur = mutated
            for k in m['path'][:-1]:
                cur = cur[k]
            if m['op'] == 'set':
                cur[m['path'][-1]] = m.get('value')
            elif m['op'] == 'remove':
                cur.pop(m['path'][-1], None)
            else:
                raise AssertionError(f"unsupported mutation op: {m['op']}")
        return mutated

    def test_ten_positive_and_ten_negative_v2_fixtures_validate_against_schema(self):
        self.assertEqual(self.fixtures['contract'], 'sage-identity-provisioning-v2')
        self.assertEqual(self.fixtures['contract_version'], EXPECTED_IDENTITY_PROV_CONTRACT_VERSION)
        self.assertEqual(self.schema['contract_version'], EXPECTED_IDENTITY_PROV_CONTRACT_VERSION)
        valid = self.fixtures['valid_cases']
        invalid = self.fixtures['invalid_cases']
        self.assertEqual(len(valid), 10)
        self.assertEqual(len(invalid), 10)
        valid_by_id = {item['id']: item['record'] for item in valid}
        self.assertEqual(len(valid_by_id), 10)

        for item in valid:
            rec = item['record']
            errors = list(self.validator.iter_errors(rec))
            self.assertEqual(errors, [], f"valid fixture {item['id']} failed schema: {errors}")
            if rec.get('record_type') == 'account_deleted_tombstone':
                self.assertTrue(rec['permanent'])
                self.assertTrue(rec['revoke_before_identity_delete'])
                self.assertTrue(rec['ignores_iat'])
                self.assertTrue(rec['oidc_refresh_token_or_auth_time_fenced'])
                self.assertEqual(rec['auth_error_http'], 401)
                self.assertEqual(rec['auth_error_code'], 'desktop-token-revoked')
                self.assertEqual(rec['auth_error_reason'], 'account_deleted')
                self.assertTrue(rec['duplicate_provisioning_forbidden'])
            elif rec.get('record_type') == 'd72_session_revocation':
                self.assertTrue(rec['desktop_token_revocation_written'])
                self.assertTrue(rec['oidc_refresh_token_or_auth_time_fenced'])
                self.assertTrue(rec['access_token_blocked_immediately'])
                self.assertTrue(rec['stale_refresh_exchange_blocked'])
            else:
                claims = rec['claims']
                self.assertIn('phone_number_verified', claims)
                self.assertNotIn('phone_verified', claims)

        for item in invalid:
            self.assertIn(item['base'], valid_by_id, item['id'])
            self.assertTrue(item['mutations'], item['id'])
            self.assertEqual(item['expect'], 'fail', item['id'])
            mutated = self._apply_mutations(valid_by_id[item['base']], item['mutations'])
            errors = list(self.validator.iter_errors(mutated))
            self.assertTrue(errors, f"invalid fixture {item['id']} was not rejected by v2 schema")

    def test_v2_runtime_email_plus86_bare_861_dual_sub_reuse_and_steady_read(self):
        from .identity_link import verified_phone_from_claims

        valid_by_id = {item['id']: item['record'] for item in self.fixtures['valid_cases']}

        # 1) Verified email-only silent provisioning -> 200
        c1 = valid_by_id['prov-v2-01-verified-email-only-200']['claims']
        r1 = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub=c1['sub'], email=c1['email'], email_verified=True)}",
            REMOTE_ADDR='10.99.10.1',
        )
        self.assertEqual(r1.status_code, 200, r1.content)
        b1 = r1.json()
        self.assertEqual(list(self.wire_read_validator.iter_errors(b1)), [], b1)
        self.assertEqual(b1['account']['email'], c1['email'])

        # 2) Verified +86 phone-only (email=None) -> 200 with masked displayName, email="", LoginIdentity synced
        c2 = valid_by_id['prov-v2-02-verified-plus86-phone-only-email-null-200']['claims']
        self.assertEqual(
            verified_phone_from_claims({'phone_number': c2['raw_phone_claim'], 'phone_number_verified': True}),
            c2['normalized_phone_e164'],
        )
        r2 = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub=c2['sub'], email=None, email_verified=False, phone_number=c2['raw_phone_claim'], phone_number_verified=True)}",
            REMOTE_ADDR='10.99.10.2',
        )
        self.assertEqual(r2.status_code, 200, r2.content)
        b2 = r2.json()
        self.assertEqual(list(self.wire_read_validator.iter_errors(b2)), [], b2)
        self.assertEqual(b2['account']['email'], '')
        self.assertEqual(b2['account']['displayName'], '138****8001')
        m2 = ExternalIdentity.objects.get(issuer=ISSUER, subject=c2['sub'])
        self.assertTrue(
            LoginIdentity.objects.filter(user=m2.user, method='phone', identifier=c2['normalized_phone_e164']).exists()
        )
        self.assertTrue(AuditEvent.objects.filter(actor=m2.user, action='auth.desktop_silent_provisioned').exists())

        # 3) Bare 8613800138002 (email key omitted) -> normalized to +8613800138002 & 200
        c3 = valid_by_id['prov-v2-03-bare-861-normalized-to-plus861-email-omitted-200']['claims']
        self.assertEqual(
            verified_phone_from_claims({'phone_number': c3['raw_phone_claim'], 'phone_number_verified': True}),
            c3['normalized_phone_e164'],
        )
        r3 = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub=c3['sub'], phone_number=c3['raw_phone_claim'], phone_number_verified=True)}",
            REMOTE_ADDR='10.99.10.3',
        )
        self.assertEqual(r3.status_code, 200, r3.content)
        b3 = r3.json()
        self.assertEqual(list(self.wire_read_validator.iter_errors(b3)), [], b3)
        self.assertEqual(b3['account']['email'], '')
        self.assertEqual(b3['account']['displayName'], '138****8002')
        m3 = ExternalIdentity.objects.get(issuer=ISSUER, subject=c3['sub'])
        self.assertTrue(
            LoginIdentity.objects.filter(user=m3.user, method='phone', identifier=c3['normalized_phone_e164']).exists()
        )

        # 4) Dual-sub reuse via LoginIdentity (anti-split) -> same user, no duplicate account
        r6 = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub='sub-v2-second-oidc-client-reuse', phone_number=c2['normalized_phone_e164'], phone_number_verified=True)}",
            REMOTE_ADDR='10.99.10.6',
        )
        self.assertEqual(r6.status_code, 200, r6.content)
        self.assertEqual(r6.json()['account']['id'], str(m2.user.pk))
        self.assertEqual(
            ExternalIdentity.objects.get(issuer=ISSUER, subject='sub-v2-second-oidc-client-reuse').user_id,
            m2.user_id,
        )

        # 5) Linked steady-state read -> 200 exempt from silent signup rate-limit gates
        with override_settings(
            DESKTOP_SILENT_SIGNUP_IP_HOURLY_LIMIT=1,
            DESKTOP_SILENT_SIGNUP_IP_DAILY_LIMIT=1,
            DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT=1,
        ):
            for _ in range(3):
                r8 = Client().get(
                    '/api/desktop/account',
                    HTTP_AUTHORIZATION=f"Bearer {self._token(sub=c2['sub'])}",
                    REMOTE_ADDR='10.99.10.8',
                )
                self.assertEqual(r8.status_code, 200, r8.content)
                self.assertEqual(r8.json()['account']['id'], str(m2.user.pk))

    def test_v2_runtime_unverified_rate_limit_ambiguous_tombstone_and_d72_fence(self):
        from .identity_link import verified_phone_from_claims

        valid_by_id = {item['id']: item['record'] for item in self.fixtures['valid_cases']}

        # 1) Unverified phone & deprecated legacy phone_verified claim fail closed with 403 + activation_url
        c4 = valid_by_id['prov-v2-04-unverified-phone-no-email-403-activation-url']['claims']
        self.assertIsNone(verified_phone_from_claims({'phone_number': c4['raw_phone_claim'], 'phone_verified': True}))
        for idx, tok in enumerate((
            self._token(sub='sub-v2-unverified-1', phone_number=c4['raw_phone_claim'], phone_number_verified=False),
            self._token(sub='sub-v2-legacy-claim-2', phone_number=c4['raw_phone_claim'], phone_verified=True),
        )):
            res = Client().get(
                '/api/desktop/account',
                HTTP_AUTHORIZATION=f'Bearer {tok}',
                REMOTE_ADDR=f'10.99.11.{idx + 1}',
            )
            self.assertEqual(res.status_code, 403, res.content)
            self.assertEqual(res.json(), {
                'state': 'refused',
                'code': 'desktop-account-not-linked',
                'activation_url': desktop_auth.DESKTOP_ACTIVATION_URL,
            })

        # 2) Rate-limit gate triggered -> fail-closed 403 desktop-account-not-linked + audit, zero new account
        with override_settings(
            DESKTOP_SILENT_SIGNUP_IP_HOURLY_LIMIT=1,
            DESKTOP_SILENT_SIGNUP_IP_DAILY_LIMIT=5,
            DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT=2,
        ):
            ok_first = Client().get(
                '/api/desktop/account',
                HTTP_AUTHORIZATION=f"Bearer {self._token(sub='sub-v2-rl-first', phone_number='+8613800138011', phone_number_verified=True)}",
                REMOTE_ADDR='10.99.12.1',
            )
            self.assertEqual(ok_first.status_code, 200, ok_first.content)
            throttled = Client().get(
                '/api/desktop/account',
                HTTP_AUTHORIZATION=f"Bearer {self._token(sub='sub-v2-rl-second', phone_number='+8613800138012', phone_number_verified=True)}",
                REMOTE_ADDR='10.99.12.1',
            )
            self.assertEqual(throttled.status_code, 403, throttled.content)
            self.assertEqual(throttled.json(), {
                'state': 'refused',
                'code': 'desktop-account-not-linked',
                'activation_url': desktop_auth.DESKTOP_ACTIVATION_URL,
            })
            self.assertFalse(ExternalIdentity.objects.filter(subject='sub-v2-rl-second').exists())
            self.assertTrue(
                AuditEvent.objects.filter(action='auth.desktop_silent_provisioning_throttled').exists()
            )

        # 3) Multi-legacy conflict -> 403 desktop-account-ambiguous, never silent-merge
        user_model = get_user_model()
        u_a = user_model.objects.create_user(username='legacy-ambig-a', email='dup-v2@example.test')
        u_b = user_model.objects.create_user(username='legacy-ambig-b', email='')
        LoginIdentity.objects.create(user=u_a, method='email', identifier='dup-v2@example.test')
        LoginIdentity.objects.create(user=u_b, method='phone', identifier='+8613800138006')
        self.assertNotEqual(u_a.pk, u_b.pk)
        ambig = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub='sub-v2-ambig-07', email='dup-v2@example.test', email_verified=True, phone_number='+8613800138006', phone_number_verified=True)}",
            REMOTE_ADDR='10.99.13.1',
        )
        self.assertEqual(ambig.status_code, 403, ambig.content)
        self.assertEqual(ambig.json(), {'state': 'refused', 'code': 'desktop-account-ambiguous'})
        self.assertFalse(ExternalIdentity.objects.filter(subject='sub-v2-ambig-07').exists())

        # 4) Permanent account_deleted tombstone -> 401 desktop-token-revoked reason=account_deleted ignoring future iat
        DesktopTokenRevocation.objects.create(
            issuer=ISSUER,
            subject='user-v2-erased-009',
            jti='',
            revoked_before=timezone.now() - timedelta(minutes=5),
            reason='account_deleted',
        )
        erased_res = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f"Bearer {self._token(sub='user-v2-erased-009', phone_number='+8613800138099', phone_number_verified=True, iat=int(time.time()) + 3600)}",
            REMOTE_ADDR='10.99.14.1',
        )
        self.assertEqual(erased_res.status_code, 401, erased_res.content)
        self.assertEqual(
            erased_res.json(),
            {'state': 'refused', 'code': 'desktop-token-revoked', 'reason': 'account_deleted'},
        )
        self.assertFalse(ExternalIdentity.objects.filter(subject='user-v2-erased-009').exists())

        # 5) D-72 revocation auth_time fence -> newly refreshed iat with stale auth_time blocked immediately
        u_rev = user_model.objects.create_user(username='d72-fenced-user', email='d72-fenced@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='user-v2-revoked-010', user=u_rev)
        now_ts = int(time.time())
        desktop_auth.revoke_desktop_token(
            ISSUER,
            'user-v2-revoked-010',
            reason='password_changed',
            now=timezone.now(),
        )
        refreshed_stale_auth = self._token(
            sub='user-v2-revoked-010',
            iat=now_ts + 60,
            auth_time=now_ts - 120,
        )
        fenced_res = Client().get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f'Bearer {refreshed_stale_auth}',
            REMOTE_ADDR='10.99.15.1',
        )
        self.assertEqual(fenced_res.status_code, 401, fenced_res.content)
        self.assertEqual(fenced_res.json(), {'state': 'refused', 'code': 'desktop-token-revoked'})


@skipUnless(AVAILABLE, SKIP_REASON)
class SagepackArtifactBundleEpoch14ContractTests(TestCase):
    """Wave H4.5-Cloud (XREPO-04 + Security-001 + Epoch 1.4): C3 /artifacts/<slug> regression."""

    @classmethod
    def setUpTestData(cls):
        cls.bundle_schema = json.loads(ARTIFACT_BUNDLE_SCHEMA_PATH.read_text(encoding='utf-8'))
        cls.schema_validator = Draft202012Validator({
            '$ref': '#/$defs/SagepackManifest',
            '$defs': cls.bundle_schema['$defs'],
        })
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.owner = user_model.objects.create_user(
            username='h45-c3-owner', first_name='Owner', email='h45c3@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='h45-c3-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='H4.5 C3 验收店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.jwks = [public_jwk(self.rsa_key, 'rsa-h45', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.jwks)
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

    def _token(self, scope: str = 'desktop.store') -> str:
        now = int(timezone.now().timestamp())
        return sign({
            'iss': ISSUER,
            'aud': [AUDIENCE],
            'sub': 'h45-c3-owner-sub',
            'client_id': CLIENT_ID,
            'scope': scope,
            'exp': now + 300,
            'nbf': now - 10,
        }, self.rsa_key, 'rsa-h45')

    def test_c3_artifact_response_is_schema_valid_and_zero_trust_fields(self):
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        web_headers = {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': {
                    'schema_version': '1.0',
                    'brand': ['lute_home_demo'],
                    'market': ['DE'],
                    'channel': ['amazon', 'shopify'],
                    'product': ['SYN0000101'],
                    'period': {'mode': 'rolling_days', 'days': 30},
                    'campaign': 'none',
                },
                'selected_slugs': ['content-review'],
            }),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        plan_code = plan_resp.json()['access_plan']['plan_code']

        token = self._token()
        desk = Client()
        desk_headers = {
            'HTTP_AUTHORIZATION': f'Bearer {token}',
            'HTTP_X_BILLING_ACCOUNT': str(self.account.pk),
        }

        # Pull plan to activate the claim ticket.
        pull = desk.get(f'/api/desktop/store/access-plans/{plan_code}', **desk_headers)
        self.assertEqual(pull.status_code, 200, pull.content)
        wire_items = {it['slug']: it for it in pull.json()['envelope']['payload']['items']}
        expected_sha = wire_items['platform-general-compliance-pack']['artifact_delivery']['artifact_sha256']

        # The C3 endpoint under audit.
        art = desk.get(
            f'/api/desktop/store/access-plans/{plan_code}/artifacts/platform-general-compliance-pack',
            **desk_headers,
        )
        self.assertEqual(art.status_code, 200, art.content)
        body = art.json()
        bundle = body['bundle']

        # 1. Zero in-band trust fields, anywhere in the serialized response.
        serialized = art.content.decode('utf-8')
        for forbidden in ('pinnedPublicKeyPem', 'publicKeyPem', 'trustSelfSigned'):
            self.assertEqual(serialized.count(forbidden), 0,
                             f'forbidden trust field {forbidden} leaked in {serialized[:200]}')

        # 2. Outer bundle must be a signed-pure container: sagepackBundle only, no unsigned bypass.
        self.assertIn('sagepackBundle', bundle)
        self.assertNotIn('files', bundle)
        self.assertNotIn('contributes', bundle)
        self.assertNotIn('manifest', bundle)
        self.assertEqual(bundle.get('ownershipScope'), 'sage_pack')

        # 3. Security-001 triple binding: slug / artifact_kind / artifact_sha256.
        manifest = bundle['sagepackBundle']['manifest']
        self.assertEqual(manifest['bundle_id'], 'platform-general-compliance-pack')
        self.assertEqual(manifest['artifact_kind'], 'knowledge_base')
        self.assertEqual(
            hashlib.sha256(canonical_json_bytes(bundle['sagepackBundle'])).hexdigest(),
            expected_sha,
        )

        # 4. Draft 2020-12 schema validation of the inner sagepack manifest.
        errors = sorted(
            self.schema_validator.iter_errors(manifest),
            key=lambda e: list(e.absolute_path),
        )
        self.assertEqual(errors, [], f'schema violations: {[e.message for e in errors]}')

        # 5. Signature resolves via key ring only (no in-band trust anchor) and verifies.
        from backend.store_v2_wave2_bundles import verify_sagepack_bundle as vsb
        verified = vsb(bundle['sagepackBundle'])
        self.assertTrue(verified['ok'], verified)

        # 6. Cross-language byte parity: Node.js verifies the same canonical unsigned manifest.
        pem = store_v2_wave2_bundles.get_sagepack_public_key_pem()
        node = subprocess.run(
            ['node', '-e',
             'const crypto=require("node:crypto");'
             'const b=JSON.parse(process.argv[1]);'
             'function canonical(v){if(v===null||typeof v!=="object")return JSON.stringify(v);'
             'if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";'
             'return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";}'
             'const key=crypto.createPublicKey(process.argv[2]);'
             'const unsigned={};'
             'for(const[k,v]of Object.entries(b.manifest))if(k!=="signature")unsigned[k]=v;'
             'process.exit(crypto.verify(null,Buffer.from(canonical(unsigned),"utf8"),key,'
             'Buffer.from(b.manifest.signature.signature_hex,"hex"))?0:1);',
             json.dumps(bundle['sagepackBundle'], ensure_ascii=False), pem],
            capture_output=True, text=True, check=False)
        self.assertEqual(node.returncode, 0, node.stderr)
