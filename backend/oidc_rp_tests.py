"""OIDC RP state, token, binding, session and rollback tests."""
import base64
import json
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from google.auth import crypt, jwt
from google.auth.crypt import es
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from . import oidc_rp
from .authentication_tests import AUTH_FIXTURE
from .models import AccountProfile, AccountSession, AuditEvent, ExternalIdentity, LoginIdentity

ISSUER = 'https://idp.example.invalid/oidc'
CLIENT_ID = 'fixture-client'
CLIENT_SECRET = 'fixture-secret'
REDIRECT_URI = 'https://sage.example.invalid/api/auth/oidc/callback'
POST_LOGOUT_URI = 'https://sage.example.invalid/'

OIDC_FIXTURE = dict(AUTH_FIXTURE,
    AUTH_OIDC_ENABLED=True, OIDC_ISSUER=ISSUER, OIDC_CLIENT_ID=CLIENT_ID,
    OIDC_CLIENT_SECRET=CLIENT_SECRET, OIDC_REDIRECT_URI=REDIRECT_URI,
    OIDC_POST_LOGOUT_REDIRECT_URI=POST_LOGOUT_URI,
    OIDC_SCOPE='openid profile email phone', AUTH_LEGACY_LOGIN_ENABLED=False,
    ALLOWED_HOSTS=['sage.example.invalid', 'testserver'])


class Response:
    def __init__(self, status, payload):
        self.status_code = status
        self.content = json.dumps(payload).encode()
        self._payload = payload

    def json(self):
        return self._payload


class OidcFixture(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.signer = crypt.RSASigner.from_string(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()), key_id='fixture')
        numbers = key.public_key().public_numbers()
        cls.jwks = {'keys': [{'kty': 'RSA', 'kid': 'fixture', 'use': 'sig', 'alg': 'RS256',
            'n': cls._b64(numbers.n), 'e': cls._b64(numbers.e)}]}

    @staticmethod
    def _b64(value):
        raw = value.to_bytes((value.bit_length() + 7) // 8, 'big')
        return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()

    def setUp(self):
        oidc_rp.reset_caches()
        self.addCleanup(oidc_rp.reset_caches)
        self.client = Client(enforce_csrf_checks=True)
        self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
        self.discovery = {
            'issuer': ISSUER,
            'authorization_endpoint': ISSUER + '/auth',
            'token_endpoint': ISSUER + '/token',
            'jwks_uri': ISSUER + '/jwks',
            'end_session_endpoint': ISSUER + '/session/end',
            'token_endpoint_auth_methods_supported': ['client_secret_post'],
        }
        self.last_token_data = None
        self.get_calls = []
        self.post_calls = []
        getter = patch('backend.oidc_rp.requests.get', side_effect=self._get)
        poster = patch('backend.oidc_rp.requests.post', side_effect=self._post)
        getter.start(); poster.start()
        self.addCleanup(getter.stop); self.addCleanup(poster.stop)

    def _get(self, url, **kwargs):
        self.get_calls.append(url)
        if url.endswith('/.well-known/openid-configuration'):
            return Response(200, self.discovery)
        if url == ISSUER + '/jwks':
            return Response(200, self.jwks)
        return Response(404, {})

    def _post(self, url, data=None, **kwargs):
        self.post_calls.append((url, data, kwargs))
        self.last_token_data = data
        claims = self.claims or {}
        token = jwt.encode(self.signer, claims)
        if isinstance(token, bytes):
            token = token.decode()
        return Response(200, {'id_token': token, 'access_token': 'ignored'})

    def claims_for(self, nonce, **overrides):
        now = int(timezone.now().timestamp())
        claims = {'iss': ISSUER, 'sub': 'subject-1', 'aud': CLIENT_ID, 'iat': now - 10,
            'exp': now + 300, 'nonce': nonce, 'email': 'user@example.invalid',
            'email_verified': True, 'name': 'Fixture User'}
        claims.update(overrides)
        return claims

    def start(self, *, language='zh', intent='login', return_to='/pages/pricing.html', **overrides):
        body = {'return_to': return_to, 'language': language, 'intent': intent,
            'agreement_acceptance': AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION']}
        body.update(overrides)
        return self.client.post('/api/auth/oidc/start', json.dumps(body),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)

    def authorization(self):
        response = self.start()
        self.assertEqual(response.status_code, 201)
        url = urlsplit(response.json()['authorization_url'])
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        self.claim_token = None
        return query

    def callback(self, query, claims, **overrides):
        self.claims = claims
        params = {'state': query['state'], 'code': 'fixture-code'}
        params.update(overrides)
        return self.client.get('/api/auth/oidc/callback?' + urlencode(params))

    def login(self, **claim_overrides):
        query = self.authorization()
        claims = self.claims_for(query['nonce'], **claim_overrides)
        response = self.callback(query, claims)
        return response, query, claims


def _new_rsa_provider(kid='fixture'):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signer = crypt.RSASigner.from_string(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()), key_id=kid)
    numbers = key.public_key().public_numbers()
    return signer, {'keys': [{'kty': 'RSA', 'kid': kid, 'use': 'sig', 'alg': 'RS256',
        'n': OidcFixture._b64(numbers.n), 'e': OidcFixture._b64(numbers.e)}]}


@override_settings(**OIDC_FIXTURE)
class OidcStartTests(OidcFixture):
    def test_start_requires_csrf_and_builds_pkce_url(self):
        body = json.dumps({'return_to': '/pages/pricing.html', 'language': 'zh'})
        response = self.client.post('/api/auth/oidc/start', body, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        query = self.authorization()
        self.assertEqual(query['client_id'], CLIENT_ID)
        self.assertEqual(query['redirect_uri'], REDIRECT_URI)
        self.assertEqual(query['code_challenge_method'], 'S256')
        self.assertIn('email', query['scope'].split())
        self.assertNotIn('offline_access', query['scope'].split())
        self.assertNotIn('resource', query)
        flow = self.client.session['oidc_flow']
        self.assertIn('state_digest', flow)
        self.assertIn('nonce_digest', flow)
        self.assertEqual(flow['return_to'], '/pages/pricing.html')
        self.assertEqual(query['first_screen'], 'sign_in')

    def test_start_forwards_first_screen_for_sign_in_login_and_register(self):
        cases = [
            ({'intent': 'sign_in'}, 'sign_in', 'sign_in'),
            ({'intent': 'login'}, 'login', 'sign_in'),
            ({'intent': 'register'}, 'register', 'register'),
            ({}, 'sign_in', 'sign_in'),
        ]
        for extra, expected_intent, expected_screen in cases:
            with self.subTest(extra=extra):
                body = {
                    'return_to': '/pages/auth.html?desktop_activated=1',
                    'language': 'zh',
                    'agreement_acceptance': AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'],
                }
                body.update(extra)
                response = self.client.post(
                    '/api/auth/oidc/start',
                    json.dumps(body),
                    content_type='application/json',
                    HTTP_X_CSRFTOKEN=self.csrf,
                )
                self.assertEqual(response.status_code, 201, response.content)
                query = {key: values[0] for key, values in parse_qs(
                    urlsplit(response.json()['authorization_url']).query).items()}
                self.assertEqual(query['first_screen'], expected_screen)
                flow = self.client.session['oidc_flow']
                self.assertEqual(flow['intent'], expected_intent)
                self.assertEqual(flow['return_to'], '/pages/auth.html?desktop_activated=1')
        bad = self.start(intent='unknown')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()['error']['code'], 'INVALID_REQUEST')

    def test_register_rejects_unapproved_agreement(self):
        response = self.start(intent='register', agreement_acceptance='attacker-version')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['error']['code'], 'TERMS_UNAVAILABLE')

    def test_register_defaults_to_ready_agreement(self):
        response = self.start(intent='register')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.session['oidc_flow']['agreement_version'],
                         AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'])

    def test_register_allows_disabled_legacy_registration_and_rejects_malformed_legal_url(self):
        with override_settings(AUTH_REGISTRATION_ENABLED=False):
            response = self.start(intent='register')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.session['oidc_flow']['agreement_version'],
                         AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'])
        with override_settings(AUTH_REGISTRATION_ENABLED=False,
                               AUTH_REGISTRATION_TERMS_URL='http://insecure.invalid/terms'):
            bad_response = self.start(intent='register')
        self.assertEqual(bad_response.status_code, 422)
        self.assertEqual(bad_response.json()['error']['code'], 'TERMS_UNAVAILABLE')

    def test_start_rejects_unconfigured(self):
        with override_settings(OIDC_CLIENT_SECRET=''):
            response = self.start()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['error']['code'], 'OIDC_UNAVAILABLE')

    def test_start_rejects_authenticated(self):
        user = get_user_model().objects.create_user(username='signed-in')
        self.client.force_login(user)
        response = self.start()
        self.assertEqual(response.status_code, 409)

    def test_discovery_and_jwks_are_cached_across_requests(self):
        self.authorization()
        self.assertEqual(sum('/.well-known/openid-configuration' in url for url in self.get_calls), 1)
        self.assertEqual(sum(url == ISSUER + '/jwks' for url in self.get_calls), 0)
        query = self.authorization()
        self.assertEqual(sum('/.well-known/openid-configuration' in url for url in self.get_calls), 1)
        self.claims = self.claims_for(query['nonce'])
        response = self.client.get('/api/auth/oidc/callback?' + urlencode({
            'state': query['state'], 'code': 'fixture-code'}))
        self.assertEqual(response.status_code, 303)
        self.assertEqual(sum('/.well-known/openid-configuration' in url for url in self.get_calls), 1)
        self.assertEqual(sum(url == ISSUER + '/jwks' for url in self.get_calls), 1)
        other = Client(enforce_csrf_checks=True)
        csrf = other.get('/api/auth/session').json()['csrf_token']
        res = other.post('/api/auth/oidc/start',
            json.dumps({'return_to': '/pages/pricing.html', 'language': 'zh'}),
            content_type='application/json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(sum('/.well-known/openid-configuration' in url for url in self.get_calls), 1)
        base = ISSUER.rstrip('/')
        ts, doc = oidc_rp._discovery_cache[base]
        oidc_rp._discovery_cache[base] = (ts - oidc_rp.CACHE_TTL_SECONDS - 1, doc)
        fresh = Client(enforce_csrf_checks=True)
        fresh_csrf = fresh.get('/api/auth/session').json()['csrf_token']
        expired = fresh.post('/api/auth/oidc/start',
            json.dumps({'return_to': '/pages/pricing.html', 'language': 'zh'}),
            content_type='application/json', HTTP_X_CSRFTOKEN=fresh_csrf)
        self.assertEqual(expired.status_code, 201)
        self.assertEqual(sum('/.well-known/openid-configuration' in url for url in self.get_calls), 2)

    def test_ready_rejects_insecure_redirect_and_missing_scope(self):
        with override_settings(OIDC_REDIRECT_URI='http://sage.example.invalid/api/auth/oidc/callback'):
            self.assertFalse(oidc_rp.ready())
        with override_settings(OIDC_SCOPE='openid profile'):
            self.assertFalse(oidc_rp.ready())
        with override_settings(OIDC_SCOPE='openid email offline_access'):
            self.assertFalse(oidc_rp.ready())


@override_settings(**OIDC_FIXTURE)
class OidcCacheRotationTests(OidcFixture):
    def _fresh_client(self):
        client = Client(enforce_csrf_checks=True)
        return client, client.get('/api/auth/session').json()['csrf_token']

    def _login(self, client, csrf, **claim_overrides):
        response = client.post('/api/auth/oidc/start', json.dumps({
            'return_to': '/pages/pricing.html', 'language': 'zh'}),
            content_type='application/json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 201)
        query = {key: values[0] for key, values in parse_qs(
            urlsplit(response.json()['authorization_url']).query).items()}
        self.claims = self.claims_for(query['nonce'], **claim_overrides)
        return client.get('/api/auth/oidc/callback?' + urlencode({
            'state': query['state'], 'code': 'fixture-code'}))

    def _jwks_fetches(self):
        return sum(url == ISSUER + '/jwks' for url in self.get_calls)

    def test_same_issuer_same_kid_rotation_refreshes_across_calls(self):
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertTrue(client.get('/api/auth/session').json()['authenticated'])
        self.assertEqual(self._jwks_fetches(), 1)
        self.signer, self.jwks = _new_rsa_provider()
        client, csrf = self._fresh_client()
        response = self._login(client, csrf)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], '/pages/pricing.html')
        self.assertTrue(client.get('/api/auth/session').json()['authenticated'])
        self.assertEqual(self._jwks_fetches(), 2)
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertEqual(self._jwks_fetches(), 2)
        self.signer, self.jwks = _new_rsa_provider()
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertEqual(self._jwks_fetches(), 3)

    def test_forced_refresh_rate_limits_unchanged_key_set(self):
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertEqual(self._jwks_fetches(), 1)
        self.signer, _ = _new_rsa_provider()
        for _ in range(2):
            client, csrf = self._fresh_client()
            response = self._login(client, csrf, sub='subject-bad-signature')
            self.assertEqual(response.status_code, 303)
            self.assertIn('oidc=rejected', response['Location'])
        self.assertEqual(self._jwks_fetches(), 2)
        self.assertTrue(oidc_rp._jwks_forced_at)
        for scope, stamp in list(oidc_rp._jwks_forced_at.items()):
            oidc_rp._jwks_forced_at[scope] = stamp - oidc_rp.JWKS_FORCE_REFRESH_SECONDS - 1
        client, csrf = self._fresh_client()
        response = self._login(client, csrf, sub='subject-bad-signature')
        self.assertIn('oidc=rejected', response['Location'])
        self.assertEqual(self._jwks_fetches(), 3)

    def test_same_value_override_settings_resets_cache_scope(self):
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertTrue(oidc_rp._discovery_cache)
        self.assertTrue(oidc_rp._jwks_cache)
        with override_settings(**OIDC_FIXTURE):
            self.assertEqual(oidc_rp._discovery_cache, {})
            self.assertEqual(oidc_rp._jwks_cache, {})

    def test_cross_issuer_kid_rotation_uses_isolated_cache_scope(self):
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertIn((ISSUER.rstrip('/'), ISSUER + '/jwks'), oidc_rp._jwks_cache)
        other = 'https://other-idp.example.invalid/oidc'
        signer, jwks = _new_rsa_provider()
        self.signer, self.jwks = signer, jwks
        self.discovery = dict(self.discovery, issuer=other,
            authorization_endpoint=other + '/auth', token_endpoint=other + '/token',
            jwks_uri=ISSUER + '/jwks', end_session_endpoint=other + '/session/end')
        with override_settings(OIDC_ISSUER=other):
            self.assertEqual(oidc_rp._discovery_cache, {})
            self.assertEqual(oidc_rp._jwks_cache, {})
            client, csrf = self._fresh_client()
            response = self._login(client, csrf, iss=other)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response['Location'], '/pages/pricing.html')
            self.assertTrue(client.get('/api/auth/session').json()['authenticated'])
            self.assertIn((other.rstrip('/'), ISSUER + '/jwks'), oidc_rp._jwks_cache)
        self.assertEqual(self._jwks_fetches(), 2)

    def test_forced_refresh_limit_is_per_scope_not_attacker_kid(self):
        client, csrf = self._fresh_client()
        self.assertEqual(self._login(client, csrf).status_code, 303)
        self.assertEqual(self._jwks_fetches(), 1)
        for index, kid in enumerate(('fixture', 'attacker-1', 'attacker-2', 'fixture', 'attacker-3')):
            signer, _ = _new_rsa_provider(kid)
            self.signer = signer
            client, csrf = self._fresh_client()
            response = self._login(client, csrf, sub=f'subject-bad-{index}')
            self.assertEqual(response.status_code, 303)
            self.assertIn('oidc=rejected', response['Location'])
        self.assertEqual(self._jwks_fetches(), 2)


@override_settings(**OIDC_FIXTURE)
class OidcJwksFetchTests(SimpleTestCase):
    URI = ISSUER + '/jwks'
    SCOPE = (ISSUER.rstrip('/'), URI)

    @staticmethod
    def _keys(tag):
        return [{'kty': 'RSA', 'kid': 'fixture', 'use': 'sig', 'alg': 'RS256', 'n': tag, 'e': 'AQAB'}]

    def setUp(self):
        oidc_rp.reset_caches()
        self.addCleanup(oidc_rp.reset_caches)

    def _seed_expired(self, keys):
        oidc_rp._jwks_cache[self.SCOPE] = (
            time.monotonic() - oidc_rp.CACHE_TTL_SECONDS - 1, keys)

    @staticmethod
    def _join(*threads):
        for thread in threads:
            thread.join(5)

    def test_cold_and_expired_concurrent_fetches_single_flight(self):
        for label in ('cold', 'expired'):
            with self.subTest(label=label):
                oidc_rp.reset_caches()
                if label == 'expired':
                    self._seed_expired(self._keys('K0'))
                started = threading.Event()
                release = threading.Event()
                fetched = self._keys('K1')
                calls = []
                call_lock = threading.Lock()
                def fetch(uri, **kwargs):
                    with call_lock:
                        calls.append(uri)
                    started.set()
                    self.assertTrue(release.wait(5), 'fetch was not released')
                    return {'keys': fetched}
                results, errors = [], []
                result_lock = threading.Lock()
                def worker():
                    try:
                        value = oidc_rp._load_jwks(self.URI, issuer=ISSUER)
                        with result_lock:
                            results.append(value)
                    except BaseException as exc:
                        with result_lock:
                            errors.append(exc)
                threads = []
                try:
                    with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                        threads = [threading.Thread(target=worker, daemon=True) for _ in range(6)]
                        for thread in threads:
                            thread.start()
                        self.assertTrue(started.wait(5), 'fetch did not start')
                        time.sleep(0.05)
                        release.set()
                        self._join(*threads)
                finally:
                    release.set()
                    for thread in threads:
                        thread.join(5)
                self.assertEqual(errors, [])
                self.assertEqual(len(calls), 1)
                self.assertEqual(len(results), 6)
                self.assertTrue(all(keys == fetched for keys, _ in results))

    def test_fetch_failures_are_rate_limited_across_cold_expired_and_force(self):
        for label in ('cold', 'expired', 'fresh-force'):
            with self.subTest(label=label):
                oidc_rp.reset_caches()
                if label == 'expired':
                    self._seed_expired(self._keys('K0'))
                elif label == 'fresh-force':
                    oidc_rp._jwks_cache[self.SCOPE] = (time.monotonic(), self._keys('K0'))
                with patch.object(oidc_rp, '_fetch_json',
                        side_effect=oidc_rp.OidcFailure('OIDC_UNAVAILABLE')) as mocked:
                    for _ in range(5):
                        with self.assertRaises(oidc_rp.OidcFailure) as caught:
                            oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True)
                        self.assertEqual(caught.exception.code, 'OIDC_UNAVAILABLE')
                    self.assertEqual(mocked.call_count, 1)
                failure = oidc_rp._jwks_failures[self.SCOPE]
                self.assertEqual((failure[1], failure[2]), ('OIDC_UNAVAILABLE', None))
                self.assertIn(self.SCOPE, oidc_rp._jwks_forced_at)
                oidc_rp._jwks_failures[self.SCOPE] = (
                    failure[0] - oidc_rp.JWKS_FORCE_REFRESH_SECONDS - 1, failure[1], failure[2])
                oidc_rp._jwks_forced_at[self.SCOPE] -= oidc_rp.JWKS_FORCE_REFRESH_SECONDS + 1
                fresh_keys = self._keys('K1')
                with patch.object(oidc_rp, '_fetch_json',
                        return_value={'keys': fresh_keys}) as mocked:
                    self.assertEqual(oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True),
                                     (fresh_keys, True))
                    self.assertEqual(mocked.call_count, 1)
                self.assertNotIn(self.SCOPE, oidc_rp._jwks_failures)

    def test_rejected_jwks_shape_preserves_code_and_stage_during_cooldown(self):
        self._seed_expired(self._keys('K0'))
        with patch.object(oidc_rp, '_fetch_json', return_value={'keys': []}) as mocked:
            for _ in range(3):
                with self.assertRaises(oidc_rp.OidcFailure) as caught:
                    oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True)
                self.assertEqual((caught.exception.code, caught.exception.stage),
                                 ('OIDC_REJECTED', 'jwks'))
            self.assertEqual(mocked.call_count, 1)

    def test_reset_during_inflight_fetch_discards_late_response(self):
        self._seed_expired(self._keys('K0'))
        started = threading.Event()
        release = threading.Event()
        new_keys = self._keys('K2')
        calls = []
        call_lock = threading.Lock()
        def fetch(uri, **kwargs):
            with call_lock:
                calls.append(uri)
                index = len(calls)
            if index == 1:
                started.set()
                self.assertTrue(release.wait(5), 'old fetch was not released')
                return {'keys': self._keys('K1')}
            return {'keys': new_keys}
        old_results, old_errors, waiter_results, waiter_errors = [], [], [], []
        def old_request():
            try:
                old_results.append(oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True))
            except BaseException as exc:
                old_errors.append(exc)
        def waiter_request():
            try:
                waiter_results.append(oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True))
            except BaseException as exc:
                waiter_errors.append(exc)
        old = waiter = None
        try:
            with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                old = threading.Thread(target=old_request, daemon=True)
                old.start()
                self.assertTrue(started.wait(5), 'old fetch did not start')
                waiter = threading.Thread(target=waiter_request, daemon=True)
                waiter.start()
                time.sleep(0.05)
                oidc_rp.reset_caches()
                self.assertEqual(oidc_rp._jwks_cache, {})
                self.assertEqual(oidc_rp._jwks_forced_at, {})
                self.assertEqual(getattr(oidc_rp, '_jwks_failures', {}), {})
                self._join(waiter)
                self.assertFalse(waiter.is_alive())
                release.set()
                self._join(old)
                self.assertFalse(old.is_alive())
        finally:
            release.set()
            for thread in (old, waiter):
                if thread is not None:
                    thread.join(5)
        self.assertEqual(waiter_errors, [])
        self.assertEqual(waiter_results, [(new_keys, True)])
        self.assertEqual(len(old_errors), 1)
        self.assertIsInstance(old_errors[0], oidc_rp.OidcFailure)
        self.assertEqual(old_errors[0].code, 'OIDC_UNAVAILABLE')
        self.assertEqual(old_results, [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(oidc_rp._jwks_cache[self.SCOPE][1], new_keys)

    def test_reset_during_inflight_fetch_leaves_cache_empty(self):
        oidc_rp._jwks_cache[self.SCOPE] = (time.monotonic(), self._keys('K0'))
        started = threading.Event()
        release = threading.Event()
        errors = []
        def fetch(uri, **kwargs):
            started.set()
            self.assertTrue(release.wait(5), 'fetch was not released')
            return {'keys': self._keys('K1')}
        def request():
            try:
                oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True)
            except BaseException as exc:
                errors.append(exc)
        thread = None
        try:
            with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                thread = threading.Thread(target=request, daemon=True)
                thread.start()
                self.assertTrue(started.wait(5), 'fetch did not start')
                oidc_rp.reset_caches()
                release.set()
                self._join(thread)
                self.assertFalse(thread.is_alive())
        finally:
            release.set()
            if thread is not None:
                thread.join(5)
        self.assertEqual(oidc_rp._jwks_cache, {})
        self.assertEqual(oidc_rp._jwks_forced_at, {})
        self.assertEqual(oidc_rp._jwks_failures, {})
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], oidc_rp.OidcFailure)
        self.assertEqual(errors[0].code, 'OIDC_UNAVAILABLE')

    def test_concurrent_waiters_receive_fetch_failure_code_and_stage(self):
        started = threading.Event()
        release = threading.Event()
        calls = []
        def fetch(uri, **kwargs):
            calls.append(uri)
            started.set()
            self.assertTrue(release.wait(5), 'fetch was not released')
            raise oidc_rp.OidcFailure('OIDC_REJECTED', 'jwks')
        errors = []
        def worker():
            try:
                oidc_rp._load_jwks(self.URI, issuer=ISSUER)
            except BaseException as exc:
                errors.append(exc)
        threads = []
        try:
            with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                threads = [threading.Thread(target=worker, daemon=True) for _ in range(3)]
                for thread in threads:
                    thread.start()
                self.assertTrue(started.wait(5), 'fetch did not start')
                time.sleep(0.05)
                release.set()
                self._join(*threads)
                for thread in threads:
                    self.assertFalse(thread.is_alive())
        finally:
            release.set()
            for thread in threads:
                thread.join(5)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(errors), 3)
        self.assertTrue(all((exc.code, exc.stage) == ('OIDC_REJECTED', 'jwks')
                            for exc in errors))

    def test_late_response_cannot_overwrite_newer_cache_snapshot(self):
        oidc_rp._jwks_cache[self.SCOPE] = (time.monotonic(), self._keys('K0'))
        started = threading.Event()
        release = threading.Event()
        errors = []
        def fetch(uri, **kwargs):
            started.set()
            self.assertTrue(release.wait(5), 'fetch was not released')
            return {'keys': self._keys('K1')}
        def request():
            try:
                oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True)
            except BaseException as exc:
                errors.append(exc)
        thread = None
        newer = (time.monotonic(), self._keys('K2'))
        try:
            with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                thread = threading.Thread(target=request, daemon=True)
                thread.start()
                self.assertTrue(started.wait(5), 'fetch did not start')
                with oidc_rp._cache_lock:
                    oidc_rp._jwks_cache[self.SCOPE] = newer
                    oidc_rp._jwks_forced_at[self.SCOPE] = 123.0
                release.set()
                self._join(thread)
                self.assertFalse(thread.is_alive())
        finally:
            release.set()
            if thread is not None:
                thread.join(5)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], oidc_rp.OidcFailure)
        self.assertEqual(errors[0].code, 'OIDC_UNAVAILABLE')
        self.assertEqual(oidc_rp._jwks_cache[self.SCOPE], newer)
        self.assertEqual(oidc_rp._jwks_forced_at[self.SCOPE], 123.0)

    def test_inflight_force_refresh_blocks_second_fetch_after_window(self):
        oidc_rp._jwks_cache[self.SCOPE] = (time.monotonic(), self._keys('K0'))
        started = threading.Event()
        release = threading.Event()
        calls = []
        def fetch(uri, **kwargs):
            calls.append(uri)
            started.set()
            self.assertTrue(release.wait(5), 'fetch was not released')
            return {'keys': self._keys('K1')}
        first_results, second_results, errors = [], [], []
        def run(results):
            try:
                results.append(oidc_rp._load_jwks(self.URI, issuer=ISSUER, force=True))
            except BaseException as exc:
                errors.append(exc)
        first = second = None
        try:
            with patch.object(oidc_rp, '_fetch_json', side_effect=fetch):
                first = threading.Thread(target=run, args=(first_results,), daemon=True)
                first.start()
                self.assertTrue(started.wait(5), 'first fetch did not start')
                with oidc_rp._cache_lock:
                    oidc_rp._jwks_forced_at[self.SCOPE] = (
                        time.monotonic() - oidc_rp.JWKS_FORCE_REFRESH_SECONDS - 1)
                second = threading.Thread(target=run, args=(second_results,), daemon=True)
                second.start()
                deadline = time.monotonic() + 0.2
                while len(calls) == 1 and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertEqual(len(calls), 1)
                release.set()
                self._join(first, second)
                self.assertFalse(first.is_alive())
                self.assertFalse(second.is_alive())
        finally:
            release.set()
            for thread in (first, second):
                if thread is not None:
                    thread.join(5)
        self.assertEqual(errors, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(first_results, [(self._keys('K1'), True)])
        self.assertEqual(second_results, [(self._keys('K0'), False)])


@override_settings(**OIDC_FIXTURE)
class OidcCallbackTests(OidcFixture):
    def test_new_user_creates_account_and_rotates_session(self):
        query = self.authorization()
        old_key = self.client.session.session_key
        self.claims = self.claims_for(query['nonce'])
        self.post_calls.clear()
        response = self.client.get('/api/auth/oidc/callback?' + urlencode({
            'state': query['state'], 'code': 'fixture-code'}))
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], '/pages/pricing.html')
        self.assertEqual(response['Referrer-Policy'], 'no-referrer')
        self.assertEqual(response['Cache-Control'], 'no-store')
        user = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-1').user
        self.assertEqual(ExternalIdentity.objects.filter(user=user, issuer=ISSUER).count(), 1)
        self.assertEqual(AccountProfile.objects.get(user=user).agreement_version,
            AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'])
        self.assertTrue(AccountSession.objects.filter(user=user, revoked_at__isnull=True).exists())
        self.assertTrue(AuditEvent.objects.filter(actor=user, action='auth.oidc_registered').exists())
        self.assertNotEqual(self.client.session.session_key, old_key)
        self.assertTrue(self.client.get('/api/auth/session').json()['authenticated'])

    def test_malformed_verified_phone_claim_is_rejected_not_500(self):
        for bad in (12345, None, 'not-a-phone', '123', '008613800138000', '13800138000', '+8612000138000'):
            with self.subTest(phone_number=bad):
                self.client = Client(enforce_csrf_checks=True)
                self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
                with self.assertLogs('sage', level='WARNING') as logs:
                    response, _, _ = self.login(phone_number_verified=True, phone_number=bad)
                self.assertEqual(response.status_code, 303)
                self.assertIn('oidc=rejected', response['Location'])
                self.assertFalse(self.client.get('/api/auth/session').json()['authenticated'])
                self.assertEqual(ExternalIdentity.objects.count(), 0)
                joined = '\n'.join(logs.output)
                self.assertIn('oidc_callback_rejected', joined)
                self.assertIn('stage=phone_claim', joined)
                self.assertIn('code=OIDC_REJECTED', joined)
                if isinstance(bad, str):
                    self.assertNotIn(bad, joined)

    def test_logto_digits_only_verified_phone_creates_account_without_email(self):
        response, _, _ = self.login(
            sub='subject-logto-phone-new', email=None, email_verified=False,
            phone_number='8613800138000', phone_number_verified=True)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], '/pages/pricing.html')
        mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-logto-phone-new')
        self.assertTrue(
            LoginIdentity.objects.filter(
                user=mapping.user, method='phone', identifier='+8613800138000',
            ).exists()
        )
        self.assertTrue(self.client.get('/api/auth/session').json()['authenticated'])
        self.assertEqual(AccountProfile.objects.get(user=mapping.user).agreement_version,
                         AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'])

    def test_logto_digits_only_verified_phone_links_existing_e164_identity(self):
        existing = get_user_model().objects.create_user(username='existing-phone-user')
        LoginIdentity.objects.create(user=existing, method='phone', identifier='+8613800138000')
        response, _, _ = self.login(
            sub='subject-logto-phone-link', email=None, email_verified=False,
            phone_number='8613800138000', phone_number_verified=True)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], '/pages/pricing.html')
        mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-logto-phone-link')
        self.assertEqual(mapping.user_id, existing.pk)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(self.client.get('/api/auth/session').json()['authenticated'])

    def test_standard_and_legacy_verified_phone_claims_link_existing_phone_account(self):
        from django.contrib.auth import get_user_model
        from .models import LoginIdentity
        standard = get_user_model().objects.create_user(username='oidc-phone-std')
        LoginIdentity.objects.create(user=standard, method='phone', identifier='+8613800138000')
        legacy = get_user_model().objects.create_user(username='oidc-phone-legacy')
        LoginIdentity.objects.create(user=legacy, method='phone', identifier='+8613800138001')
        for subject, phone, expected, extra, should_link in (
            ('subject-oidc-phone-std', '+86 138-0013-8000', standard, {'phone_number_verified': True}, True),
            ('subject-oidc-phone-legacy', '8613800138001', legacy, {'phone_verified': True}, False),
        ):
            with self.subTest(subject=subject):
                self.client = Client(enforce_csrf_checks=True)
                self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
                response, _, _ = self.login(
                    sub=subject, email=f'{subject}@example.invalid', email_verified=False,
                    phone_number=phone, **extra)
                self.assertEqual(response.status_code, 303)
                mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject=subject)
                if should_link:
                    self.assertEqual(mapping.user_id, expected.pk)
                else:
                    self.assertNotEqual(mapping.user_id, expected.pk)

    def test_es384_signed_id_token_is_accepted(self):
        key = ec.generate_private_key(ec.SECP384R1())
        numbers = key.public_key().public_numbers()
        self.signer = es.EsSigner(key, key_id='fixture')
        self.jwks = {'keys': [{'kty': 'EC', 'kid': 'fixture', 'use': 'sig', 'alg': 'ES384',
            'crv': 'P-384', 'x': self._b64(numbers.x), 'y': self._b64(numbers.y)}]}
        response, _, _ = self.login()
        self.assertEqual(response.status_code, 303)
        self.assertTrue(ExternalIdentity.objects.filter(issuer=ISSUER, subject='subject-1').exists())

    def test_existing_verified_email_links_same_user(self):
        user = get_user_model().objects.create_user(username='existing', first_name='Existing')
        LoginIdentity.objects.create(user=user, method='email', identifier='user@example.invalid')
        response, _, _ = self.login()
        self.assertEqual(response.status_code, 303)
        self.assertEqual(ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-1').user_id, user.pk)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(AuditEvent.objects.filter(actor=user, action='auth.oidc_verified').exists())

    def test_unverified_email_does_not_link_existing_user(self):
        user = get_user_model().objects.create_user(username='existing')
        LoginIdentity.objects.create(user=user, method='email', identifier='user@example.invalid')
        response, _, _ = self.login(email_verified=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(get_user_model().objects.count(), 2)
        self.assertFalse(ExternalIdentity.objects.filter(user=user).exists())

    def test_username_claim_supplies_display_name_when_name_absent(self):
        for key, tag in (('username', 'uname'), ('preferred_username', 'pref')):
            with self.subTest(claim=key):
                self.client = Client(enforce_csrf_checks=True)
                self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
                response, _, _ = self.login(sub='subject-' + tag,
                    email='nameless-' + tag + '@example.invalid',
                    name=None, given_name=None, family_name=None, **{key: 'logto-' + tag})
                self.assertEqual(response.status_code, 303)
                user = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-' + tag).user
                self.assertEqual(user.first_name, 'logto-' + tag)

    def test_unusable_username_claim_leaves_display_name_empty(self):
        for claim, tag in (({'username': 'bad\nname'}, 'ctrl'), ({'preferred_username': 'y' * 151}, 'long')):
            with self.subTest(claim=claim):
                self.client = Client(enforce_csrf_checks=True)
                self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
                response, _, _ = self.login(sub='subject-' + tag,
                    email='badname-' + tag + '@example.invalid',
                    name='', given_name=None, family_name=None, **claim)
                self.assertEqual(response.status_code, 303)
                user = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-' + tag).user
                self.assertEqual(user.first_name, '')
                self.assertTrue(self.client.get('/api/auth/session').json()['authenticated'])

    def test_state_mismatch_is_rejected_without_network(self):
        self.authorization()
        before = len(self.get_calls)
        response = self.client.get('/api/auth/oidc/callback?' + urlencode({
            'state': 'wrong-state', 'code': 'fixture-code'}))
        self.assertEqual(response.status_code, 303)
        self.assertIn('oidc=invalid_request', response['Location'])
        self.assertEqual(len(self.get_calls), before)
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_duplicate_state_is_rejected(self):
        query = self.authorization()
        response = self.client.get('/api/auth/oidc/callback?' + urlencode([
            ('state', query['state']), ('state', query['state']), ('code', 'fixture-code')]))
        self.assertEqual(response.status_code, 303)
        self.assertIn('oidc=invalid_request', response['Location'])
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_wrong_nonce_issuer_and_audience_are_rejected(self):
        for override in ({'nonce': 'wrong'}, {'iss': 'https://other.invalid/oidc'},
                         {'aud': 'other-client'}):
            with self.subTest(override=override):
                self.client = Client(enforce_csrf_checks=True)
                self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
                query = self.authorization()
                claims = self.claims_for(query['nonce'])
                claims.update(override)
                response = self.callback(query, claims)
                self.assertEqual(response.status_code, 303)
                self.assertIn('oidc=rejected', response['Location'])
                self.assertFalse(self.client.get('/api/auth/session').json()['authenticated'])
                self.assertEqual(get_user_model().objects.count(), 0)
                self.assertEqual(ExternalIdentity.objects.count(), 0)

    def test_expired_flow_is_rejected(self):
        query = self.authorization()
        flow = self.client.session['oidc_flow']
        flow['created_at'] -= 10_000
        session = self.client.session
        session['oidc_flow'] = flow
        session.save()
        response = self.client.get('/api/auth/oidc/callback?' + urlencode({
            'state': query['state'], 'code': 'fixture-code'}))
        self.assertIn('oidc=invalid_request', response['Location'])


@override_settings(**OIDC_FIXTURE)
class OidcLogoutTests(OidcFixture):
    def test_logout_revokes_session_and_returns_end_session(self):
        response, _, _ = self.login()
        self.assertEqual(response.status_code, 303)
        self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
        old_key = self.client.session.session_key
        response = self.client.post('/api/auth/oidc/logout', json.dumps({}),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertTrue(payload['provider_signout'])
        self.assertIn(ISSUER + '/session/end?', payload['logout_url'])
        self.assertIn('post_logout_redirect_uri=', payload['logout_url'])
        self.assertFalse(self.client.get('/api/auth/session').json()['authenticated'])
        self.assertTrue(AccountSession.objects.get(session_key=old_key).revoked_at)

    def test_logout_stays_local_when_discovery_fails(self):
        response, _, _ = self.login()
        self.assertEqual(response.status_code, 303)
        self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
        self.discovery['token_endpoint'] = 'http://insecure.invalid/token'
        oidc_rp.reset_caches()
        response = self.client.post('/api/auth/oidc/logout', json.dumps({}),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['provider_signout'])
        self.assertFalse(self.client.get('/api/auth/session').json()['authenticated'])

    def test_logout_all_devices_revokes_all_browser_sessions_and_desktop_tokens(self):
        from .models import DesktopTokenRevocation

        response, _, _ = self.login()
        self.assertEqual(response.status_code, 303)
        user = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-1').user

        other = Client(enforce_csrf_checks=True)
        other.force_login(user)
        other.get('/api/account/profile')
        self.assertEqual(AccountSession.objects.filter(user=user, revoked_at__isnull=True).count(), 2)

        self.csrf = self.client.get('/api/auth/session').json()['csrf_token']
        bad = self.client.post(
            '/api/auth/oidc/logout',
            json.dumps({'all_devices': 'yes'}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self.csrf,
        )
        self.assertEqual(bad.status_code, 422)

        res = self.client.post(
            '/api/auth/oidc/logout',
            json.dumps({'all_devices': True}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self.csrf,
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertTrue(res.json()['ok'])
        self.assertFalse(self.client.get('/api/auth/session').json()['authenticated'])
        self.assertEqual(other.get('/api/account/profile').status_code, 401)
        self.assertEqual(AccountSession.objects.filter(user=user, revoked_at__isnull=True).count(), 0)
        self.assertTrue(
            DesktopTokenRevocation.objects.filter(
                issuer=ISSUER, subject='subject-1', jti='', reason='user_logout_all_devices',
            ).exists()
        )


@override_settings(**OIDC_FIXTURE)
class OidcLegacySwitchTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.csrf = self.client.get('/api/auth/session').json()['csrf_token']

    def test_legacy_entry_is_closed_when_switch_is_off(self):
        response = self.client.post('/api/auth/' + 'pass' + 'word' + '-login', json.dumps({
            'identifier': 'user@example.invalid', 'pass' + 'word': 'x'}),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['error']['code'], 'LEGACY_AUTH_DISABLED')

    def test_password_change_is_not_gated(self):
        response = self.client.post('/api/auth/' + 'pass' + 'word' + '-challenges', json.dumps({
            'identifier': 'user@example.invalid', 'method': 'email'}),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertNotEqual(response.status_code, 503)

    def test_switch_rolls_back(self):
        with override_settings(AUTH_LEGACY_LOGIN_ENABLED=True):
            response = self.client.post('/api/auth/' + 'pass' + 'word' + '-login', json.dumps({
                'identifier': 'user@example.invalid', 'pass' + 'word': 'x'}),
                content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertNotEqual(response.status_code, 503)

    def test_switch_closes_sign_in_entries_only(self):
        """2026-12-08 ruling: the switch covers password sign-in and its own support paths."""
        for path in ('password-login', 'register/start', 'register/verify', 'captcha', 'resend'):
            with self.subTest(path=path):
                response = self.client.post('/api/auth/' + path, json.dumps({}),
                    content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()['error']['code'], 'LEGACY_AUTH_DISABLED')

    def test_account_maintenance_stays_reachable_when_switch_is_off(self):
        """Recovery, cancellation, invitation checks and password-change challenges are not
        sign-in entries: contract section 11 requires them to keep working in the dual-rail
        window, so they must never be answered with the gate's 503."""
        for path in ('cancel', 'recovery/start', 'recovery/verify', 'recovery/complete',
                     'invitation-check', 'challenges', 'verify', 'google/start'):
            with self.subTest(path=path):
                response = self.client.post('/api/auth/' + path, json.dumps({}),
                    content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
                self.assertNotEqual(response.status_code, 503,
                    msg='%s was closed by the legacy-login switch' % path)
