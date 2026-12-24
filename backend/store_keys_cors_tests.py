"""Cross-origin (CORS) contract tests for the public Store OAuth device endpoints."""
from urllib.parse import urlencode

from django.test import Client, TestCase

from .store_keys import DEVICE_GRANT, allowed_cors_origin, cors_headers

ALLOWED_ORIGINS = ('https://sagegogo.com', 'https://store.sagegogo.com')


def form(path, data, **headers):
    return Client().post(path, urlencode(data), content_type='application/x-www-form-urlencoded', **headers)


class StoreKeysCorsTests(TestCase):
    def test_only_canonical_origins_are_whitelisted(self):
        for origin in ALLOWED_ORIGINS:
            self.assertEqual(allowed_cors_origin(origin), origin)
            self.assertEqual(allowed_cors_origin(origin + '/'), origin)
        for origin in ('', None, 'https://evil.example', 'http://sagegogo.com',
                       'https://store.sagegogo.com.evil.example'):
            self.assertEqual(allowed_cors_origin(origin), '')
        request = type('Request', (), {'headers': {'Origin': 'https://evil.example'}})()
        self.assertEqual(cors_headers(request), {})
        request.headers['Origin'] = 'https://store.sagegogo.com'
        headers = cors_headers(request)
        self.assertEqual(headers['Access-Control-Allow-Origin'], 'https://store.sagegogo.com')
        self.assertNotIn('*', headers['Access-Control-Allow-Origin'])
        self.assertIn('POST', headers['Access-Control-Allow-Methods'])
        self.assertIn('Authorization', headers['Access-Control-Allow-Headers'])

    def test_options_preflight_allowed_origins(self):
        for path in ('/oauth/device', '/oauth/token'):
            for origin in ALLOWED_ORIGINS:
                response = Client().options(path, HTTP_ORIGIN=origin,
                                            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST')
                self.assertEqual(response.status_code, 204, path)
                self.assertEqual(response['Access-Control-Allow-Origin'], origin)
                self.assertIn('POST', response['Access-Control-Allow-Methods'])
                self.assertIn('Authorization', response['Access-Control-Allow-Headers'])
                self.assertEqual(response['Vary'], 'Origin')
                self.assertEqual(response['Cache-Control'], 'no-store')

    def test_options_preflight_rejects_foreign_origin(self):
        response = Client().options('/oauth/device', HTTP_ORIGIN='https://evil.example',
                                    HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST')
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('Access-Control-Allow-Origin', response)
        self.assertEqual(response['Vary'], 'Origin')

    def test_options_without_origin_advertises_allow(self):
        response = Client().options('/oauth/device')
        self.assertEqual(response.status_code, 204)
        self.assertIn('POST', response['Allow'])
        self.assertNotIn('Access-Control-Allow-Origin', response)

    def test_cross_origin_response_headers_and_method_contract(self):
        allowed = 'https://store.sagegogo.com'
        started = form('/oauth/device', {'client_name': 'Synthetic Tool'}, HTTP_ORIGIN=allowed)
        self.assertEqual(started.status_code, 200)
        self.assertEqual(started['Access-Control-Allow-Origin'], allowed)
        self.assertEqual(started['Vary'], 'Origin')

        # Error responses keep the CORS header so browsers can read the OAuth error body.
        polled = form('/oauth/token', {'grant_type': DEVICE_GRANT, 'device_code': 'x' * 43},
                      HTTP_ORIGIN=allowed)
        self.assertEqual(polled.status_code, 400)
        self.assertEqual(polled['Access-Control-Allow-Origin'], allowed)

        # Foreign origins stay rejected and never receive an Allow-Origin header.
        evil = form('/oauth/device', {'client_name': 'Synthetic Tool'}, HTTP_ORIGIN='https://evil.example')
        self.assertEqual(evil.status_code, 400)
        self.assertNotIn('Access-Control-Allow-Origin', evil)

        # Non-POST methods on the device endpoint keep the existing 405 contract.
        self.assertEqual(Client().get('/oauth/device').status_code, 405)

    def test_mcp_v1_shares_cors_preflight_and_origin_policy(self):
        preflight = Client().options(
            '/mcp/v1',
            HTTP_ORIGIN='https://store.sagegogo.com',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
        )
        self.assertEqual(preflight.status_code, 204)
        self.assertEqual(preflight['Access-Control-Allow-Origin'], 'https://store.sagegogo.com')
        self.assertIn('POST', preflight['Allow'])
        self.assertEqual(preflight['Vary'], 'Origin')
        evil = Client().options(
            '/mcp/v1',
            HTTP_ORIGIN='https://evil.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
        )
        self.assertEqual(evil.status_code, 403)
        self.assertNotIn('Access-Control-Allow-Origin', evil)
