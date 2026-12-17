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

from . import desktop_auth
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE

EXPECTED_CONTRACT_VERSION = '1.0'
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
FIXTURES_PATH = CONTRACTS_DIR / 'fixtures' / 'desktop-bearer' / 'contract.fixtures.json'
SCHEMA_PATH = CONTRACTS_DIR / 'sage-desktop-bearer-v1.schema.json'
AVAILABLE = FIXTURES_PATH.is_file() and SCHEMA_PATH.is_file()
SKIP_REASON = f'shared contract home not found at {CONTRACTS_DIR}; set SAGE_CONTRACTS_DIR'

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
