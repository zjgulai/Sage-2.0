"""BR-19 tests: native bearer resource authentication for `/api/desktop/*`."""
import base64
import json
import os
import time
from datetime import timedelta
from io import StringIO
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, TestCase
from django.utils import timezone

from . import desktop_auth
from .models import AuditEvent, BillingAccount, DesktopTokenRevocation, ExternalIdentity

ISSUER = 'https://auth.example.test/oidc'
JWKS_URI = 'https://auth.example.test/oidc/jwks'
AUDIENCE = 'https://api.sagegogo.com'
CLIENT_ID = 'sage-desktop'
SCOPE = 'desktop.commerce.read'
ORIGINAL_FETCH_JWKS = desktop_auth._fetch_jwks


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def public_jwk(private_key, kid, alg):
    if isinstance(private_key, rsa.RSAPrivateKey):
        numbers = private_key.public_key().public_numbers()
        return {'kty': 'RSA', 'kid': kid, 'alg': alg, 'use': 'sig',
                'n': b64(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, 'big')),
                'e': b64(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, 'big'))}
    numbers = private_key.public_key().public_numbers()
    size = (numbers.curve.key_size + 7) // 8
    curve = {'secp256r1': 'P-256', 'secp384r1': 'P-384', 'secp521r1': 'P-521'}[numbers.curve.name]
    return {'kty': 'EC', 'kid': kid, 'alg': alg, 'use': 'sig', 'crv': curve,
            'x': b64(numbers.x.to_bytes(size, 'big')), 'y': b64(numbers.y.to_bytes(size, 'big'))}


def sign(claims, private_key, kid, alg='RS256'):
    header = b64(json.dumps({'alg': alg, 'kid': kid, 'typ': 'JWT'}).encode('utf-8'))
    body = b64(json.dumps(claims).encode('utf-8'))
    signing_input = f'{header}.{body}'.encode('ascii')
    if alg.startswith('RS'):
        digest = {'RS256': hashes.SHA256(), 'RS384': hashes.SHA384(), 'RS512': hashes.SHA512()}[alg]
        signature = private_key.sign(signing_input, padding.PKCS1v15(), digest)
    else:
        digest = {'ES256': hashes.SHA256(), 'ES384': hashes.SHA384(), 'ES512': hashes.SHA512()}[alg]
        der = private_key.sign(signing_input, ec.ECDSA(digest))
        r, s = decode_dss_signature(der)
        size = (private_key.curve.key_size + 7) // 8
        signature = r.to_bytes(size, 'big') + s.to_bytes(size, 'big')
    return f'{header}.{body}.{b64(signature)}'


class DesktopBearerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.ec_key = ec.generate_private_key(ec.SECP256R1())
        cls.user = get_user_model().objects.create_user(
            username='br19-user', first_name='BR19', email='br19@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-1', user=cls.user)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [public_jwk(self.rsa_key, 'rsa-1', 'RS256'), public_jwk(self.ec_key, 'ec-1', 'ES256')]
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        self.fetch_mock = self.fetch.start()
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

    def claims(self, **overrides):
        now = int(time.time())
        payload = {'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'subject-1', 'client_id': CLIENT_ID,
                   'scope': SCOPE, 'exp': now + 300, 'nbf': now - 10}
        payload.update(overrides)
        return payload

    def token(self, claims=None, **overrides):
        return sign(claims if claims is not None else self.claims(**overrides), self.rsa_key, 'rsa-1')

    def get(self, authorization=None, **extra):
        headers = {} if authorization is None else {'HTTP_AUTHORIZATION': authorization}
        headers.update(extra)
        return self.client.get('/api/desktop/account', **headers)

    def assertRefused(self, response, status, code, *, activation_url=None):
        self.assertEqual(response.status_code, status)
        expected = {'state': 'refused', 'code': code}
        if activation_url is not None:
            expected['activation_url'] = activation_url
        self.assertEqual(response.json(), expected)

    def test_valid_rs256_token_reads_the_minimal_account(self):
        response = self.get(f'Bearer {self.token()}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'state': 'read', 'account': {
            'id': str(self.user.pk), 'displayName': 'BR19', 'email': 'br19@example.test'}})

    def test_valid_es256_token_is_accepted(self):
        response = self.get(f'Bearer {sign(self.claims(), self.ec_key, "ec-1", "ES256")}')
        self.assertEqual(response.status_code, 200, response.content)

    def test_issuer_audience_client_and_time_are_enforced(self):
        cases = [
            ({'iss': 'https://other.example/oidc'}, 'desktop-token-issuer-mismatch'),
            ({'aud': ['https://other.example/api']}, 'desktop-token-audience-mismatch'),
            ({'client_id': 'sage-web'}, 'desktop-token-client-mismatch'),
            ({'exp': int(time.time()) - 3600}, 'desktop-token-expired'),
            ({'nbf': int(time.time()) + 3600}, 'desktop-token-not-yet-valid'),
        ]
        for overrides, code in cases:
            with self.subTest(code=code):
                self.assertRefused(self.get(f'Bearer {self.token(**overrides)}'), 401, code)

    def test_scope_is_required(self):
        self.assertRefused(self.get(f'Bearer {self.token(scope="openid profile")}'), 403, 'desktop-token-scope-denied')

    def test_unknown_kid_refreshes_once_then_refuses(self):
        token = sign(self.claims(), self.rsa_key, 'missing-kid')
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-unknown-key')
        self.assertEqual(self.fetch_mock.call_count, 2)
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-unknown-key')
        self.assertEqual(self.fetch_mock.call_count, 3)

    def test_tampered_signature_is_refused(self):
        token = self.token()
        tampered = token[:-4] + ('AAAA' if not token.endswith('AAAA') else 'BBBB')
        self.assertRefused(self.get(f'Bearer {tampered}'), 401, 'desktop-token-signature-invalid')

    def test_cookie_query_and_body_tokens_do_not_authenticate(self):
        token = self.token()
        response = self.client.get('/api/desktop/account', HTTP_COOKIE=f'sessionid={token}')
        self.assertRefused(response, 401, 'desktop-bearer-required')
        response = self.client.get(f'/api/desktop/account?access_token={token}')
        self.assertRefused(response, 401, 'desktop-bearer-required')
        response = self.client.generic('POST', '/api/desktop/account',
                                       data=json.dumps({'access_token': token}), content_type='application/json')
        self.assertRefused(response, 405, 'desktop-method-not-allowed')

    def test_unmapped_subject_is_refused_without_creating_a_mapping(self):
        before = ExternalIdentity.objects.count()
        self.assertEqual(
            desktop_auth.DESKTOP_ACTIVATION_URL,
            '/pages/auth.html?return=%2Fpages%2Fauth.html%3Fdesktop_activated%3D1',
        )
        self.assertRefused(
            self.get(f'Bearer {self.token(sub="subject-unknown")}'),
            403,
            'desktop-account-not-linked',
            activation_url=desktop_auth.DESKTOP_ACTIVATION_URL,
        )
        self.assertEqual(ExternalIdentity.objects.count(), before)

    def test_disabled_account_is_refused(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertRefused(self.get(f'Bearer {self.token()}'), 403, 'desktop-account-disabled')

    def test_missing_or_malformed_authorization_is_refused(self):
        self.assertRefused(self.get(), 401, 'desktop-bearer-required')
        self.assertRefused(self.get('Basic abc'), 401, 'desktop-bearer-required')
        self.assertRefused(self.get('Bearer not-a-jwt'), 401, 'desktop-token-malformed')

    def test_unconfigured_or_unavailable_jwks_fails_closed(self):
        with mock.patch.dict(os.environ, {'SAGE_DESKTOP_OIDC_ISSUER': '', 'SAGE_DESKTOP_OIDC_JWKS_URI': ''}):
            self.assertRefused(self.get(f'Bearer {self.token()}'), 503, 'desktop-auth-unconfigured')
        self.fetch_mock.side_effect = desktop_auth.DesktopAuthError('desktop-jwks-unavailable', 503)
        desktop_auth.reset_jwks_cache()
        self.assertRefused(self.get(f'Bearer {self.token()}'), 503, 'desktop-jwks-unavailable')

    def test_jwks_is_cached_between_requests(self):
        token = self.token()
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        self.assertEqual(self.fetch_mock.call_count, 1)

    def test_linked_account_read_does_not_consume_provisioning_quota(self):
        from django.test import override_settings

        token = self.token()
        with override_settings(
            DESKTOP_PROVISIONING_IP_HOURLY_LIMIT=2,
            DESKTOP_PROVISIONING_DEVICE_DAILY_LIMIT=1,
        ):
            for _ in range(20):
                res = self.get(
                    f'Bearer {token}',
                    HTTP_X_DESKTOP_DEVICE_FINGERPRINT='fp-linked-steady',
                )
                self.assertEqual(res.status_code, 200)

    def test_d69_silent_provisioning_requires_verified_contact_and_creates_personal_account(self):
        from .models import BillingAccount, Membership

        # Unverified email must remain fail-closed without provisioning
        before_identities = ExternalIdentity.objects.count()
        unverified_tok = self.token(
            sub='subject-unverified-01',
            email='unverified@example.test',
            email_verified=False,
        )
        self.assertRefused(
            self.get(f'Bearer {unverified_tok}', REMOTE_ADDR='10.20.0.1'),
            403,
            'desktop-account-not-linked',
            activation_url=desktop_auth.DESKTOP_ACTIVATION_URL,
        )
        self.assertEqual(ExternalIdentity.objects.count(), before_identities)

        # Verified email silently provisions personal account + owner membership + ExternalIdentity
        verified_tok = self.token(
            sub='subject-silent-prov-01',
            email='silent.seller@example.test',
            email_verified=True,
            name='Silent Seller',
        )
        res = self.get(f'Bearer {verified_tok}', REMOTE_ADDR='10.20.0.2')
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()['state'], 'read')
        mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-silent-prov-01')
        account = BillingAccount.objects.get(personal_owner=mapping.user, kind='personal')
        self.assertTrue(
            Membership.objects.filter(account=account, user=mapping.user, role='owner', is_active=True).exists()
        )

    def test_d69_provisioning_rate_limits_enforce_ip_hourly_and_device_daily_with_retry_after(self):
        # IP 3/h ceiling -> 4th unlinked probe returns 429 + Retry-After
        for idx in range(3):
            tok = self.token(sub=f'subject-ip-probe-{idx}')
            res = self.get(f'Bearer {tok}', REMOTE_ADDR='10.21.0.9')
            self.assertEqual(res.status_code, 403)
        fourth = self.get(f'Bearer {self.token(sub="subject-ip-probe-3")}', REMOTE_ADDR='10.21.0.9')
        self.assertRefused(fourth, 429, 'PROVISIONING_RATE_LIMITED')
        self.assertEqual(fourth['Retry-After'], '3600')

        # Device 2/d ceiling across distinct IPs -> 3rd returns 429 + Retry-After: 86400
        for idx in range(2):
            tok = self.token(sub=f'subject-dev-probe-{idx}')
            res = self.get(
                f'Bearer {tok}',
                REMOTE_ADDR=f'10.22.0.{idx + 1}',
                HTTP_X_DESKTOP_DEVICE_FINGERPRINT='dev-fp-burst-01',
            )
            self.assertEqual(res.status_code, 403)
        third_dev = self.get(
            f'Bearer {self.token(sub="subject-dev-probe-2")}',
            REMOTE_ADDR='10.22.0.3',
            HTTP_X_DESKTOP_DEVICE_FINGERPRINT='dev-fp-burst-01',
        )
        self.assertRefused(third_dev, 429, 'PROVISIONING_RATE_LIMITED')
        self.assertEqual(third_dev['Retry-After'], '86400')

    def test_d72_instant_revocation_blocks_by_jti_and_subject_revoked_before(self):
        from datetime import datetime, timedelta, timezone as dt_timezone
        from .models import DesktopTokenRevocation

        now = int(time.time())
        jti_token = self.token(jti='jti-revoke-01', iat=now)
        self.assertEqual(self.get(f'Bearer {jti_token}').status_code, 200)
        DesktopTokenRevocation.objects.create(
            issuer=ISSUER,
            subject='subject-1',
            jti='jti-revoke-01',
            revoked_before=timezone.now(),
            reason='security_incident',
            revoked_by=self.user,
        )
        self.assertRefused(self.get(f'Bearer {jti_token}'), 401, 'desktop-token-revoked')

        # Subject-wide cutoff revokes tokens minted at/before cutoff while allowing fresh re-login
        cutoff = datetime.fromtimestamp(now + 10, tz=dt_timezone.utc)
        DesktopTokenRevocation.objects.create(
            issuer=ISSUER,
            subject='subject-1',
            jti='',
            revoked_before=cutoff,
            reason='user_logout_all_devices',
            revoked_by=self.user,
        )
        old_token = self.token(jti='jti-old-02', iat=now)
        self.assertRefused(self.get(f'Bearer {old_token}'), 401, 'desktop-token-revoked')
        fresh_token = self.token(jti='jti-fresh-03', iat=int((cutoff + timedelta(seconds=5)).timestamp()))
        self.assertEqual(self.get(f'Bearer {fresh_token}').status_code, 200)

    def test_version_negotiation_headers_enforce_http_426_floor(self):
        # STORE-24: exact floor constants and 2027-01-31 transition window are pinned.
        self.assertEqual(desktop_auth.MIN_DESKTOP_VERSION, (0, 2, 11))
        self.assertEqual(desktop_auth.MIN_CONTRACT_EPOCH, (1, 1))
        self.assertEqual(desktop_auth.VERSION_NEGOTIATION_COMPAT_UNTIL, '2027-01-31')
        tok = self.token()
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_DESKTOP_VERSION='0.2.10'),
            426,
            'HOST_VERSION_UNSUPPORTED',
        )
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_DESKTOP_VERSION='0.2.9'),
            426,
            'HOST_VERSION_UNSUPPORTED',
        )
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_CONTRACT_EPOCH='1.0'),
            426,
            'UPGRADE_REQUIRED',
        )
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_DESKTOP_VERSION='0.2.11.0'),
            426,
            'HOST_VERSION_UNSUPPORTED',
        )
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_CONTRACT_EPOCH='1'),
            426,
            'UPGRADE_REQUIRED',
        )
        # Exact boundary (0.2.11 / 1.1) passes; missing headers stay accepted in window.
        self.assertEqual(
            self.get(
                f'Bearer {tok}',
                HTTP_X_SAGE_DESKTOP_VERSION='0.2.11',
                HTTP_X_SAGE_CONTRACT_EPOCH='1.1',
            ).status_code,
            200,
        )
        ok = self.get(
            f'Bearer {tok}',
            HTTP_X_SAGE_DESKTOP_VERSION='0.2.11',
            HTTP_X_SAGE_CONTRACT_EPOCH='1.3',
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.get(f'Bearer {tok}').status_code, 200)


    def revoke(self, token=None, data=None, **extra):
        headers = {} if token is None else {'HTTP_AUTHORIZATION': f'Bearer {token}'}
        return self.client.post('/api/desktop/token/revoke', json.dumps({} if data is None else data),
                                content_type='application/json', **headers, **extra)

    def run_revoke_command(self, **options):
        output = StringIO()
        call_command('revoke_desktop_token', stdout=output, **options)
        return json.loads(output.getvalue())

    def test_verified_claims_are_exposed_without_changing_return_value(self):
        payload = self.claims(jti='verified-jti', iat=int(time.time()))
        request = RequestFactory().get('/api/desktop/account',
                                       HTTP_AUTHORIZATION=f'Bearer {self.token(payload)}')
        self.assertEqual(desktop_auth.authenticate_desktop_request(request), self.user)
        self.assertEqual(request.desktop_token_claims, payload)
        self.assertEqual(request.desktop_token_issuer, ISSUER)
        self.assertEqual(request.desktop_token_subject, 'subject-1')
        self.assertEqual(request.desktop_token_jti, 'verified-jti')

    def test_revoke_endpoint_revokes_only_current_jti_and_audits_bearer_user(self):
        account = BillingAccount.objects.create(kind='personal', personal_owner=self.user, name='BR19')
        other_user = get_user_model().objects.create_user(username='cookie-user')
        self.client.force_login(other_user)
        token = self.token(jti='logout-jti', iat=int(time.time()))
        response = self.revoke(token)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'state': 'revoked', 'revoked': True, 'jti': True})
        record = DesktopTokenRevocation.objects.get(issuer=ISSUER, jti='logout-jti')
        self.assertEqual(record.subject, 'subject-1')
        self.assertEqual(record.reason, 'desktop_self_logout')
        self.assertEqual(record.revoked_by, self.user)
        audit = AuditEvent.objects.get(action='desktop.token_revoked')
        self.assertEqual(audit.actor, self.user)
        self.assertEqual(audit.account, account)
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        self.assertEqual(self.get(f'Bearer {self.token(jti="other-jti")}').status_code, 200)

    def test_revoke_endpoint_without_jti_revokes_legacy_token_without_iat(self):
        token = self.token()
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        response = self.revoke(token, {'reason': 'user_logout'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()['jti'])
        record = DesktopTokenRevocation.objects.get(issuer=ISSUER, subject='subject-1', jti='')
        self.assertEqual(record.reason, 'user_logout')
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        fresh = self.token(iat=int(record.revoked_before.timestamp()) + 5)
        self.assertEqual(self.get(f'Bearer {fresh}').status_code, 200)
        self.assertIsNone(AuditEvent.objects.get(action='desktop.token_revoked').account)

    def test_revoke_endpoint_refuses_wrong_method_missing_bearer_scope_and_old_version(self):
        self.assertRefused(self.client.get('/api/desktop/token/revoke'), 405, 'desktop-method-not-allowed')
        self.client.force_login(self.user)
        self.assertRefused(self.revoke(), 401, 'desktop-bearer-required')
        self.assertRefused(self.revoke(self.token(scope='openid')), 403, 'desktop-token-scope-denied')
        self.assertRefused(self.revoke(self.token(), HTTP_X_SAGE_DESKTOP_VERSION='0.2.10'),
                           426, 'HOST_VERSION_UNSUPPORTED')
        self.assertFalse(DesktopTokenRevocation.objects.exists())
        self.assertFalse(AuditEvent.objects.filter(action='desktop.token_revoked').exists())

    def test_revoke_endpoint_rejects_invalid_reason_or_json_without_writes(self):
        token = self.token(jti='invalid-request-jti')
        for data in ({'reason': 'x' * 201}, {'reason': 12}, {'reason': ''}, {'unexpected': True}, []):
            with self.subTest(data=data):
                self.assertRefused(self.revoke(token, data), 400, 'desktop-request-invalid')
        response = self.client.post('/api/desktop/token/revoke', '{invalid',
                                    content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertRefused(response, 400, 'desktop-request-invalid')
        self.assertFalse(DesktopTokenRevocation.objects.exists())

    def test_all_sessions_revoke_immediately_revokes_all_mapped_desktop_identities(self):
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-2', user=self.user)
        foreign_user = get_user_model().objects.create_user(username='foreign-desktop')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='foreign-subject', user=foreign_user)
        tokens = [self.token(jti='all-one', iat=int(time.time())),
                  self.token(sub='subject-2', jti='all-two', iat=int(time.time()))]
        for token in tokens:
            self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        self.client.force_login(self.user)
        response = self.client.post('/api/account/sessions/revoke', json.dumps({'other_sessions': True}),
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['revoked_count'], 0)
        for token in tokens:
            self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        self.assertEqual(set(DesktopTokenRevocation.objects.values_list('subject', flat=True)),
                         {'subject-1', 'subject-2'})
        self.assertTrue(AuditEvent.objects.filter(action='auth.desktop_tokens_revoked', actor=self.user).exists())
        self.assertEqual(self.client.get('/api/account/profile').status_code, 200)
        self.assertEqual(self.get(f'Bearer {self.token(sub="foreign-subject")}').status_code, 200)

    def test_domain_revoke_is_idempotent_and_subject_cutoff_is_monotonic(self):
        now = timezone.now()
        exact = desktop_auth.revoke_desktop_token(ISSUER, 'subject-1', jti='idempotent-jti', now=now)
        again = desktop_auth.revoke_desktop_token(ISSUER, 'subject-1', jti='idempotent-jti',
                                                 now=now + timedelta(seconds=5))
        self.assertEqual(exact.pk, again.pk)
        cutoff = desktop_auth.revoke_desktop_token(ISSUER, 'subject-1', now=now, revoked_by=self.user)
        earlier = desktop_auth.revoke_desktop_token(ISSUER, 'subject-1', now=now - timedelta(seconds=5))
        self.assertEqual(cutoff.pk, earlier.pk)
        self.assertEqual(earlier.revoked_before, now)
        later = desktop_auth.revoke_desktop_token(ISSUER, 'subject-1', now=now + timedelta(seconds=5))
        self.assertEqual(cutoff.pk, later.pk)
        self.assertEqual(later.revoked_before, now + timedelta(seconds=5))
        self.assertEqual(DesktopTokenRevocation.objects.count(), 2)

    def test_domain_all_tokens_returns_identity_count_and_audits_actor(self):
        actor = get_user_model().objects.create_user(username='ops-revoker')
        ExternalIdentity.objects.create(issuer='https://other.example.test', subject='subject-other', user=self.user)
        count = desktop_auth.revoke_all_user_desktop_tokens(self.user, reason='security_incident', actor=actor)
        self.assertEqual(count, 2)
        self.assertEqual(DesktopTokenRevocation.objects.filter(jti='', revoked_by=actor).count(), 2)
        self.assertEqual(AuditEvent.objects.get(action='auth.desktop_tokens_revoked').actor, actor)

    def test_revoke_command_dry_run_uses_environment_issuer_without_writing(self):
        output = self.run_revoke_command(subject='subject-1', reason='ops_dry_run')
        self.assertEqual(output['dry_run'], True)
        self.assertEqual(output['issuer'], ISSUER)
        self.assertEqual(output['subject'], 'subject-1')
        self.assertEqual(output['jti'], '')
        self.assertTrue(output['revoked_before'])
        self.assertFalse(DesktopTokenRevocation.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_revoke_command_confirm_jti_only_and_optional_actor(self):
        token = self.token(jti='ops-jti', iat=int(time.time()))
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        output = self.run_revoke_command(issuer=ISSUER, jti='ops-jti', reason='security_incident',
                                         confirm=True, revoked_by_username=self.user.username)
        self.assertFalse(output['dry_run'])
        self.assertEqual(output['audit_action'], 'desktop.token_revoked')
        record = DesktopTokenRevocation.objects.get(pk=output['revocation_id'])
        self.assertEqual(record.jti, 'ops-jti')
        self.assertEqual(record.subject, '')
        self.assertEqual(record.revoked_by, self.user)
        self.assertEqual(AuditEvent.objects.get(action='desktop.token_revoked').actor, self.user)
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        repeated = self.run_revoke_command(issuer=ISSUER, subject='subject-1', jti='ops-jti',
                                           reason='security_incident', confirm=True)
        self.assertEqual(repeated['revocation_id'], output['revocation_id'])
        self.assertEqual(DesktopTokenRevocation.objects.get(pk=record.pk).subject, 'subject-1')
        self.assertEqual(DesktopTokenRevocation.objects.count(), 1)

    def test_revoke_command_confirm_subject_revokes_old_not_new_tokens(self):
        old = self.token(jti='ops-old-jti', iat=int(time.time()))
        self.assertEqual(self.get(f'Bearer {old}').status_code, 200)
        output = self.run_revoke_command(issuer=ISSUER, subject='subject-1', reason='ops_subject', confirm=True)
        record = DesktopTokenRevocation.objects.get(pk=output['revocation_id'])
        self.assertEqual(record.jti, '')
        self.assertEqual(record.subject, 'subject-1')
        self.assertIsNone(record.revoked_by)
        self.assertIsNone(AuditEvent.objects.get(action='desktop.token_revoked').actor)
        self.assertRefused(self.get(f'Bearer {old}'), 401, 'desktop-token-revoked')
        fresh = self.token(jti='ops-new-jti', iat=int(record.revoked_before.timestamp()) + 5)
        self.assertEqual(self.get(f'Bearer {fresh}').status_code, 200)

    def test_revoke_command_validates_required_fields_lengths_and_operator(self):
        invalid = [
            {'issuer': '', 'subject': 'subject-1', 'reason': 'ops'},
            {'subject': 'subject-1'},
            {'subject': 'subject-1', 'reason': '  '},
            {'reason': 'ops'},
            {'subject': 'subject-1', 'reason': 'x' * 201},
            {'subject': 'x' * 256, 'reason': 'ops'},
            {'jti': 'x' * 129, 'reason': 'ops'},
            {'subject': 'subject-1', 'reason': 'ops', 'revoked_by_username': 'missing-user'},
        ]
        for options in invalid:
            with self.subTest(options=options), self.assertRaises(CommandError):
                self.run_revoke_command(**options)
        with mock.patch.dict(os.environ, {'SAGE_DESKTOP_OIDC_ISSUER': ''}):
            with self.assertRaisesMessage(CommandError, 'INVALID_ARGUMENT: --issuer is required'):
                self.run_revoke_command(subject='subject-1', reason='ops')
        self.assertFalse(DesktopTokenRevocation.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_revoke_and_audit_share_one_transaction(self):
        token = self.token(jti='audit-rollback-jti')
        with mock.patch.object(desktop_auth.AuditEvent.objects, 'create', side_effect=RuntimeError('audit failed')):
            with self.assertRaisesMessage(RuntimeError, 'audit failed'):
                self.revoke(token)
        self.assertFalse(DesktopTokenRevocation.objects.exists())
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)

    def test_verified_phone_from_claims_standard_e164_and_legacy_removed(self):
        from .identity_link import verified_phone_from_claims
        # D-69.1: bare Logto mainland 861... normalizes symmetrically to +861...
        self.assertEqual(
            verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '8613800138000'}),
            '+8613800138000',
        )
        # Display separators are normalized when the leading '+' is present.
        self.assertEqual(
            verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '+86 138-0013-8000'}),
            '+8613800138000',
        )
        self.assertEqual(
            verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '+14155552671'}),
            '+14155552671',
        )
        # Legacy `phone_verified` fallback stays removed; even a '+' number fails closed.
        self.assertIsNone(
            verified_phone_from_claims({'phone_verified': True, 'phone_number': '+8613800138000'}),
        )
        self.assertIsNone(verified_phone_from_claims(
            {'phone_number_verified': False, 'phone_verified': True, 'phone_number': '8613800138000'}))
        self.assertIsNone(verified_phone_from_claims({'phone_number_verified': True, 'phone_number': 8613800138000}))
        self.assertIsNone(verified_phone_from_claims({'phone_verified': True, 'phone_number': None}))
        self.assertIsNone(verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '123'}))
        self.assertIsNone(verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '13800138000'}))
        self.assertIsNone(verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '+8612000138000'}))
        self.assertIsNone(verified_phone_from_claims(None))

    def test_d69_1_pure_phone_verified_provisions_200_with_v041_compat_and_invalid_phone_refuses(self):
        from django.contrib.auth import get_user_model
        from .models import LoginIdentity

        # Valid pure-phone Access Token (both bare 861..., +86..., and international E.164) -> 200
        valid_cases = [
            ('subject-phone-bare86', '8613800138101', '+8613800138101', '138****8101', '10.23.1.1'),
            ('subject-phone-plus86', '+86 138-0013-8102', '+8613800138102', '138****8102', '10.23.1.2'),
            ('subject-phone-intl', '+14155552671', '+14155552671', '+141****671', '10.23.1.3'),
        ]
        for sub, raw_phone, expected_e164, expected_display, ip in valid_cases:
            with self.subTest(sub=sub):
                token = self.token(sub=sub, phone_number=raw_phone, phone_number_verified=True)
                res = self.get(f'Bearer {token}', REMOTE_ADDR=ip)
                self.assertEqual(res.status_code, 200, res.content)
                body = res.json()
                # Sage.app v0.4.1 parseAccount exact keys invariant
                self.assertEqual(set(body.keys()), {'state', 'account'})
                self.assertEqual(body['state'], 'read')
                self.assertEqual(set(body['account'].keys()), {'id', 'displayName', 'email'})
                self.assertEqual(body['account']['email'], '')
                self.assertIsInstance(body['account']['email'], str)
                self.assertEqual(body['account']['displayName'], expected_display)
                mapping = ExternalIdentity.objects.select_related('user').get(issuer=ISSUER, subject=sub)
                self.assertTrue(
                    LoginIdentity.objects.filter(
                        user=mapping.user, method='phone', identifier=expected_e164,
                    ).exists()
                )
                self.assertTrue(
                    AuditEvent.objects.filter(
                        actor=mapping.user, action='auth.desktop_silent_provisioned',
                    ).exists()
                )
                # /api/desktop/billing also uses masked displayName, never 32-hex username
                account = BillingAccount.objects.get(personal_owner=mapping.user, kind='personal')
                billing_res = self.client.get(
                    '/api/desktop/billing',
                    HTTP_AUTHORIZATION=f'Bearer {token}',
                    HTTP_X_BILLING_ACCOUNT=str(account.pk),
                )
                self.assertEqual(billing_res.status_code, 200, billing_res.content)
                self.assertEqual(billing_res.json()['account']['displayName'], expected_display)

        # Invalid, unverified, or legacy phone_verified claims remain fail-closed 403
        users_before = get_user_model().objects.count()
        identities_before = ExternalIdentity.objects.count()
        bad_cases = [
            {'phone_verified': True, 'phone_number': '8613800138000'},
            {'phone_number_verified': False, 'phone_number': '+8613800138000'},
            {'phone_number_verified': True, 'phone_number': 8613800138000},
            {'phone_number_verified': True, 'phone_number': 'not-a-phone'},
            {'phone_number_verified': True, 'phone_number': '13800138000'},
            {'phone_number_verified': True, 'phone_number': '+8612000138000'},
            {'email_verified': True, 'email': 'bad-email@example.test',
             'phone_number_verified': True, 'phone_number': 12345},
        ]
        for idx, extra in enumerate(bad_cases):
            with self.subTest(extra=extra):
                token = self.token(sub=f'subject-phone-bad-{idx}', **extra)
                res = self.get(f'Bearer {token}', REMOTE_ADDR=f'10.23.0.{idx + 1}')
                self.assertEqual(res.status_code, 403, res.content)
                self.assertEqual(res.json(), {
                    'state': 'refused',
                    'code': 'desktop-account-not-linked',
                    'activation_url': desktop_auth.DESKTOP_ACTIVATION_URL,
                })
        self.assertEqual(get_user_model().objects.count(), users_before)
        self.assertEqual(ExternalIdentity.objects.count(), identities_before)

    def test_d69_verified_email_with_phone_links_existing_phone_account(self):
        from django.contrib.auth import get_user_model
        from .models import LoginIdentity
        standard_user = get_user_model().objects.create_user(username='phone-standard', first_name='Standard')
        LoginIdentity.objects.create(user=standard_user, method='phone', identifier='+8613800138000')
        legacy_user = get_user_model().objects.create_user(username='phone-legacy', first_name='Legacy')
        LoginIdentity.objects.create(user=legacy_user, method='phone', identifier='+8613800138001')
        cases = [
            ('subject-email-phone-std', 'std@example.test', standard_user.pk,
             {'phone_number_verified': True, 'phone_number': '+86 138-0013-8000'}),
            ('subject-email-phone-legacy', 'legacy@example.test', None,
             {'phone_verified': True, 'phone_number': '8613800138001'}),
        ]
        for idx, (subject, email, expected_user_id, extra) in enumerate(cases):
            with self.subTest(subject=subject):
                token = self.token(sub=subject, email=email, email_verified=True, name='Linked', **extra)
                res = self.get(f'Bearer {token}', REMOTE_ADDR=f'10.24.0.{idx + 1}')
                self.assertEqual(res.status_code, 200, res.content)
                mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject=subject)
                if expected_user_id is None:
                    # Legacy phone_verified is ignored; verified email provisions a new account.
                    self.assertNotEqual(mapping.user_id, legacy_user.pk)
                else:
                    self.assertEqual(mapping.user_id, expected_user_id)

    def test_d69_silent_provisioning_persists_agreement_version(self):
        from django.test import override_settings
        from .models import AccountProfile
        with override_settings(
            AUTH_REGISTRATION_TERMS_READY=True,
            AUTH_REGISTRATION_TERMS_VERSION='NONPRODUCTION-FIXTURE-ONLY',
        ):
            token = self.token(sub='subject-agreement', email='agreement@example.test', email_verified=True)
            res = self.get(f'Bearer {token}', REMOTE_ADDR='10.25.0.1')
        self.assertEqual(res.status_code, 200, res.content)
        mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-agreement')
        self.assertEqual(AccountProfile.objects.get(user=mapping.user).agreement_version,
                         'NONPRODUCTION-FIXTURE-ONLY')

    def test_account_erasure_tombstones_old_and_future_iat_tokens_without_ghost_users(self):
        from django.contrib.auth import get_user_model
        from .account import _erase_account
        from .models import AccountDeletionRequest
        now_ts = int(time.time())
        old_token = self.token(jti='erase-old', iat=now_ts)
        future_token = self.token(jti='erase-future', iat=now_ts + 3600)
        legacy_token = self.token(sub='subject-1')
        self.assertEqual(self.get(f'Bearer {old_token}').status_code, 200)
        users_before = get_user_model().objects.count()
        accounts_before = BillingAccount.objects.count()
        row = AccountDeletionRequest.objects.create(
            user=self.user, policy_version='fixture',
            first_response_due_at=timezone.now(), completion_due_at=timezone.now(),
            retain_until=timezone.now(),
        )
        _erase_account(self.user, row)
        self.assertFalse(ExternalIdentity.objects.filter(user=self.user).exists())
        tombstone = DesktopTokenRevocation.objects.get(
            issuer=ISSUER, subject='subject-1', jti='', reason='account_deleted')
        self.assertEqual(tombstone.revoked_by, self.user)
        for token in (old_token, future_token, legacy_token):
            res = self.get(f'Bearer {token}')
            self.assertEqual(res.status_code, 401, res.content)
            self.assertEqual(res.json(), {
                'state': 'refused', 'code': 'desktop-token-revoked', 'reason': 'account_deleted'})
        self.assertEqual(get_user_model().objects.count(), users_before)
        self.assertEqual(BillingAccount.objects.count(), accounts_before)

    def test_account_deleted_tombstone_blocks_d69_relink_with_future_iat(self):
        from django.contrib.auth import get_user_model
        DesktopTokenRevocation.objects.create(
            issuer=ISSUER, subject='subject-tombstone-d69', jti='',
            revoked_before=timezone.now() - timedelta(minutes=5),
            reason='account_deleted', revoked_by=self.user,
        )
        before = get_user_model().objects.count()
        token = self.token(
            sub='subject-tombstone-d69', email='ghost@example.test', email_verified=True,
            iat=int(time.time()) + 3600,
        )
        res = self.get(f'Bearer {token}', REMOTE_ADDR='10.26.0.1')
        self.assertEqual(res.status_code, 401, res.content)
        self.assertEqual(res.json(), {
            'state': 'refused', 'code': 'desktop-token-revoked', 'reason': 'account_deleted'})
        self.assertEqual(get_user_model().objects.count(), before)
        self.assertFalse(ExternalIdentity.objects.filter(subject='subject-tombstone-d69').exists())

    def test_password_change_and_reset_revoke_desktop_tokens(self):
        import uuid
        from django.test import RequestFactory
        from .authentication import change_password
        token = self.token(jti='pw-change-jti', iat=int(time.time()))
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        request = RequestFactory().post('/api/auth/recovery/complete')
        request.request_id = uuid.uuid4()
        change_password(request, self.user, 'br19@example.test', 'Aa9!pqrs',
                        expires_at=timezone.now() + timedelta(minutes=5), method='email')
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        record = DesktopTokenRevocation.objects.get(
            issuer=ISSUER, subject='subject-1', jti='', reason='password_changed')
        self.assertEqual(record.revoked_by, self.user)

    def test_password_reset_endpoint_revokes_desktop_tokens(self):
        from django.test import Client
        from .models import LoginChallenge, LoginIdentity
        from .views import digest
        LoginIdentity.objects.create(user=self.user, method='email', identifier='br19@example.test')
        token = self.token(jti='pw-reset-jti', iat=int(time.time()))
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        client = Client()
        client.force_login(self.user)
        self.assertEqual(client.get('/api/account/profile').status_code, 200)
        binding = 'fixture-password-reset-binding'
        session = client.session
        session['login_binding'] = binding
        session.save()
        challenge = LoginChallenge.objects.create(
            password_user=self.user, purpose='password_reset', method='email',
            identifier='br19@example.test', delivered=True,
            session_digest=digest(binding),
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        code = '123456'
        challenge.code_digest = digest(str(challenge.pk) + ':' + code)
        challenge.save(update_fields=['code_digest'])
        response = client.post('/api/auth/password-reset', json.dumps({
            'challenge_id': str(challenge.pk), 'code': code, 'password': 'Aa9!pqrs'}),
            content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'status': 'password_reset'})
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')
        self.assertTrue(DesktopTokenRevocation.objects.filter(
            issuer=ISSUER, subject='subject-1', reason='password_changed').exists())

    def test_phone_binding_first_password_revokes_desktop_tokens(self):
        from django.contrib.auth import get_user_model
        from django.test import override_settings
        from .authentication_tests import PHONE_FIXTURE
        from .models import AccountSession, LoginIdentity
        user = get_user_model().objects.create_user(username='google-only-pw', first_name='Google')
        user.set_unusable_password()
        user.save(update_fields=['password'])
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-google-bind', user=user)
        LoginIdentity.objects.create(
            user=user, method='google', identifier='google-sub-bind', provider_email='g@example.test')
        token = self.token(sub='subject-google-bind', jti='bind-jti', iat=int(time.time()))
        self.assertEqual(self.get(f'Bearer {token}').status_code, 200)
        self.client.force_login(user)
        self.client.get('/api/account/profile')
        AccountSession.objects.filter(
            user=user, session_key=self.client.session.session_key).update(google_verified_at=timezone.now())
        settings_override = {
            **PHONE_FIXTURE,
            'SMS_BINDING_TEMPLATE_ID': '129',
            'SMS_BINDING_TEMPLATE_APPROVED': True,
        }
        with override_settings(**settings_override):
            with mock.patch('backend.sms.send_code', return_value=1) as send:
                res = self.client.post(
                    '/api/account/phone/challenges',
                    json.dumps({'phone': '+8613800138000', 'new_password': 'Aa9!pqrs'}),
                    content_type='application/json',
                )
            self.assertEqual(res.status_code, 201, res.content)
            code = send.call_args.args[1]
            res = self.client.post(
                '/api/account/phone/verify',
                json.dumps({'challenge_id': res.json()['challenge_id'], 'code': code}),
                content_type='application/json',
            )
        self.assertEqual(res.status_code, 200, res.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password('Aa9!pqrs'))
        self.assertTrue(DesktopTokenRevocation.objects.filter(
            issuer=ISSUER, subject='subject-google-bind', reason='password_changed').exists())
        self.assertRefused(self.get(f'Bearer {token}'), 401, 'desktop-token-revoked')

    def test_fetch_jwks_refuses_http_redirects(self):
        response = mock.Mock(status_code=302, content=b'{"keys":[]}')
        with mock.patch('backend.desktop_auth.requests.get', return_value=response) as get:
            with self.assertRaises(desktop_auth.DesktopAuthError) as caught:
                ORIGINAL_FETCH_JWKS(JWKS_URI)
        self.assertEqual(get.call_args.kwargs, {
            'timeout': desktop_auth.JWKS_TIMEOUT_SECONDS, 'allow_redirects': False})
        self.assertEqual(caught.exception.code, 'desktop-jwks-unavailable')
        self.assertEqual(caught.exception.status, 503)

    def test_malformed_revocation_claims_fail_closed(self):
        for claims in (
            {'jti': 'x' * 129},
            {'jti': 123},
            {'iat': 'yesterday'},
            {'iat': 1e100},
            {'auth_time': 'yesterday'},
            {'auth_time': True},
            {'auth_time': 1e100},
        ):
            with self.subTest(claims=claims):
                self.assertRefused(self.get(f'Bearer {self.token(**claims)}'), 401, 'desktop-token-malformed')

    def test_d69_1_silent_signup_abuse_gate_throttles_ip_and_identifier_hashes_with_403_and_audit(self):
        from django.test import override_settings
        from .models import LoginIdentity

        # Dimension 1: IP hourly limit (3/h default) -> 4th new silent signup fails closed with 403 + AuditEvent
        for idx in range(3):
            tok = self.token(
                sub=f'subject-ip-gate-{idx}',
                phone_number=f'+861390013800{idx}',
                phone_number_verified=True,
            )
            res = self.get(f'Bearer {tok}', REMOTE_ADDR='10.77.0.1')
            self.assertEqual(res.status_code, 200, res.content)

        users_before = get_user_model().objects.count()
        with self.assertLogs('sage', level='WARNING') as logs:
            blocked = self.get(
                f'Bearer {self.token(sub="subject-ip-gate-3", phone_number="+8613900138003", phone_number_verified=True)}',
                REMOTE_ADDR='10.77.0.1',
            )
        self.assertRefused(
            blocked, 403, 'desktop-account-not-linked',
            activation_url=desktop_auth.DESKTOP_ACTIVATION_URL,
        )
        self.assertEqual(get_user_model().objects.count(), users_before)
        self.assertTrue(
            AuditEvent.objects.filter(
                actor=None, action='auth.desktop_silent_provisioning_throttled',
            ).exists()
        )
        joined = '\n'.join(logs.output)
        self.assertIn('dimension=ip_hourly', joined)
        self.assertIn('sub_hash=', joined)
        self.assertIn('ip_hash=', joined)
        self.assertIn('id_hash=', joined)
        # Zero plaintext IP, phone, or subject in logs
        self.assertNotIn('10.77.0.1', joined)
        self.assertNotIn('+8613900138003', joined)
        self.assertNotIn('subject-ip-gate-3', joined)

        # Dimension 2: Phone/Email SHA-256 hash daily limit (default 2/24h) -> 3rd attempt fails closed 403
        with override_settings(
            DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT=1,
            DESKTOP_PROVISIONING_IP_HOURLY_LIMIT=10,
        ):
            first_phone = self.token(
                sub='subject-id-gate-1',
                phone_number='+8613900138111',
                phone_number_verified=True,
            )
            self.assertEqual(self.get(f'Bearer {first_phone}', REMOTE_ADDR='10.77.1.1').status_code, 200)
            # Remove LoginIdentity to simulate re-provisioning attempt for the same phone number
            LoginIdentity.objects.filter(method='phone', identifier='+8613900138111').delete()
            users_before_id = get_user_model().objects.count()
            with self.assertLogs('sage', level='WARNING') as id_logs:
                blocked_id = self.get(
                    f'Bearer {self.token(sub="subject-id-gate-2", phone_number="+8613900138111", phone_number_verified=True)}',
                    REMOTE_ADDR='10.77.1.2',
                )
            self.assertRefused(
                blocked_id, 403, 'desktop-account-not-linked',
                activation_url=desktop_auth.DESKTOP_ACTIVATION_URL,
            )
            self.assertEqual(get_user_model().objects.count(), users_before_id)
            id_joined = '\n'.join(id_logs.output)
            self.assertIn('dimension=phone_daily', id_joined)
            self.assertNotIn('+8613900138111', id_joined)

        # Existing account cross-device link is exempt from silent-signup abuse gate
        existing = get_user_model().objects.create_user(username='legacy-cross-device', first_name='Legacy')
        LoginIdentity.objects.create(user=existing, method='phone', identifier='+8613900138222')
        with override_settings(
            DESKTOP_SILENT_SIGNUP_IP_HOURLY_LIMIT=0,
            DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT=0,
            DESKTOP_PROVISIONING_IP_HOURLY_LIMIT=10,
        ):
            res_existing = self.get(
                f'Bearer {self.token(sub="subject-legacy-link", phone_number="+8613900138222", phone_number_verified=True)}',
                REMOTE_ADDR='10.77.2.1',
            )
        self.assertEqual(res_existing.status_code, 200, res_existing.content)
        self.assertEqual(
            ExternalIdentity.objects.get(issuer=ISSUER, subject='subject-legacy-link').user_id,
            existing.pk,
        )

    def test_d69_1_dual_sub_phone_reuse_and_ambiguous_conflict_refusal(self):
        from .models import LoginIdentity

        # Sub A provisions pure-phone user and writes LoginIdentity
        tok_a = self.token(sub='subject-split-a', phone_number='8613800138777', phone_number_verified=True)
        res_a = self.get(f'Bearer {tok_a}', REMOTE_ADDR='10.78.0.1')
        self.assertEqual(res_a.status_code, 200, res_a.content)
        users_after_a = get_user_model().objects.count()

        # Sub B with same phone links to the same user (no split!)
        tok_b = self.token(sub='subject-split-b', phone_number='+8613800138777', phone_number_verified=True)
        res_b = self.get(f'Bearer {tok_b}', REMOTE_ADDR='10.78.0.2')
        self.assertEqual(res_b.status_code, 200, res_b.content)
        self.assertEqual(get_user_model().objects.count(), users_after_a)
        self.assertEqual(res_b.json()['account']['id'], res_a.json()['account']['id'])

        # Two conflicting legacy accounts stay fail-closed 403 desktop-account-ambiguous
        u1 = get_user_model().objects.create_user(username='ambig-u1')
        u2 = get_user_model().objects.create_user(username='ambig-u2')
        LoginIdentity.objects.create(user=u1, method='email', identifier='ambig@example.test')
        LoginIdentity.objects.create(user=u2, method='phone', identifier='+8613800138778')
        tok_ambig = self.token(
            sub='subject-ambig',
            email='ambig@example.test',
            email_verified=True,
            phone_number='+8613800138778',
            phone_number_verified=True,
        )
        res_ambig = self.get(f'Bearer {tok_ambig}', REMOTE_ADDR='10.78.0.3')
        self.assertRefused(res_ambig, 403, 'desktop-account-ambiguous')
        self.assertFalse(ExternalIdentity.objects.filter(subject='subject-ambig').exists())

    def test_d72_auth_time_fence_blocks_refreshed_iat_from_stale_session(self):
        from datetime import datetime, timezone as dt_timezone

        now = int(time.time())
        cutoff = datetime.fromtimestamp(now, tz=dt_timezone.utc)
        DesktopTokenRevocation.objects.create(
            issuer=ISSUER,
            subject='subject-1',
            jti='',
            revoked_before=cutoff,
            reason='user_logout_all_devices',
            revoked_by=self.user,
        )
        # Refreshed Access Token has iat > cutoff, but auth_time <= cutoff -> STILL 401!
        stale_refresh = self.token(jti='fresh-jti-stale-auth', iat=now + 60, auth_time=now - 30)
        self.assertRefused(self.get(f'Bearer {stale_refresh}'), 401, 'desktop-token-revoked')

        # Refreshed Access Token without auth_time, accompanied by ID Token carrying stale auth_time -> STILL 401!
        fresh_access = self.token(jti='fresh-jti-id-fence', iat=now + 60)
        stale_id = sign(
            {
                'iss': ISSUER,
                'aud': CLIENT_ID,
                'azp': CLIENT_ID,
                'sub': 'subject-1',
                'auth_time': now - 30,
                'exp': now + 300,
                'nbf': now - 10,
            },
            self.rsa_key,
            'rsa-1',
        )
        self.assertRefused(
            self.get(f'Bearer {fresh_access}', HTTP_X_SAGE_OIDC_ID_TOKEN=stale_id),
            401,
            'desktop-token-revoked',
        )

        # Genuine re-authentication: both iat and auth_time are after cutoff -> 200
        fresh_reauth = self.token(jti='fresh-jti-reauth', iat=now + 60, auth_time=now + 30)
        self.assertEqual(self.get(f'Bearer {fresh_reauth}').status_code, 200)

    def test_d72_single_desktop_session_revoke_and_logout_all_devices(self):
        from .models import AccountSession

        ext2 = ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-2', user=self.user)
        now = int(time.time())
        tok1 = self.token(sub='subject-1', jti='single-1', iat=now)
        tok2 = self.token(sub='subject-2', jti='single-2', iat=now)
        self.assertEqual(self.get(f'Bearer {tok1}').status_code, 200)
        self.assertEqual(self.get(f'Bearer {tok2}').status_code, 200)

        self.client.force_login(self.user)
        self.client.get('/api/account/profile')

        # 1) Explicit desktop:<ext_id> revokes ONLY subject-2
        with mock.patch('backend.desktop_auth.revoke_logto_user_grants', return_value=1) as revoke_grants:
            res = self.client.post(
                '/api/account/sessions/revoke',
                json.dumps({'session_id': f'desktop:{ext2.pk}'}),
                content_type='application/json',
            )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()['revoked_count'], 1)
        revoke_grants.assert_called_once_with(
            ISSUER, 'subject-2', reason='single_desktop_session_revoke', desktop_only=True,
        )
        self.assertRefused(self.get(f'Bearer {tok2}'), 401, 'desktop-token-revoked')
        self.assertEqual(self.get(f'Bearer {tok1}').status_code, 200)
        self.assertEqual(self.client.get('/api/account/profile').status_code, 200)

        # Foreign desktop session_id returns 404
        foreign = get_user_model().objects.create_user(username='foreign-desk-rev')
        foreign_ext = ExternalIdentity.objects.create(issuer=ISSUER, subject='foreign-sub', user=foreign)
        res_foreign = self.client.post(
            '/api/account/sessions/revoke',
            json.dumps({'session_id': f'desktop:{foreign_ext.pk}'}),
            content_type='application/json',
        )
        self.assertEqual(res_foreign.status_code, 404)

        # 2) Explicit {"desktop_sessions": true} revokes remaining desktop subject-1
        with mock.patch('backend.desktop_auth.revoke_logto_user_grants', return_value=1) as revoke_grants:
            res_all_desk = self.client.post(
                '/api/account/sessions/revoke',
                json.dumps({'desktop_sessions': True}),
                content_type='application/json',
            )
        self.assertEqual(res_all_desk.status_code, 200, res_all_desk.content)
        self.assertEqual(res_all_desk.json()['revoked_count'], 2)
        self.assertEqual(revoke_grants.call_count, 2)
        self.assertTrue(all(call.kwargs['desktop_only'] is True for call in revoke_grants.call_args_list))
        self.assertRefused(self.get(f'Bearer {tok1}'), 401, 'desktop-token-revoked')
        self.assertEqual(self.client.get('/api/account/profile').status_code, 200)

        # 3) Single AccountSession with desktop/Electron/Sage.app client revokes desktop tokens too
        DesktopTokenRevocation.objects.all().delete()
        tok1_again = self.token(sub='subject-1', jti='desk-client-1', iat=now)
        self.assertEqual(self.get(f'Bearer {tok1_again}').status_code, 200)
        desktop_sess = AccountSession.objects.create(
            user=self.user, session_key='desktop-client-session-key', client='Sage.app / macOS',
        )
        with mock.patch('backend.desktop_auth.revoke_logto_user_grants', return_value=1) as revoke_grants:
            res_client = self.client.post(
                '/api/account/sessions/revoke',
                json.dumps({'session_id': str(desktop_sess.pk)}),
                content_type='application/json',
            )
        self.assertEqual(res_client.status_code, 200, res_client.content)
        self.assertRefused(self.get(f'Bearer {tok1_again}'), 401, 'desktop-token-revoked')
        self.assertGreaterEqual(revoke_grants.call_count, 1)

        # 4) Non-OIDC /api/auth/logout with all_devices=True revokes all web sessions + desktop tokens
        DesktopTokenRevocation.objects.all().delete()
        tok_logout = self.token(sub='subject-1', jti='logout-all-1', iat=now)
        self.assertEqual(self.get(f'Bearer {tok_logout}').status_code, 200)
        other_browser = self.client_class()
        other_browser.force_login(self.user)
        other_browser.get('/api/account/profile')
        res_logout = self.client.post(
            '/api/auth/logout',
            json.dumps({'all_devices': True}),
            content_type='application/json',
        )
        self.assertEqual(res_logout.status_code, 200, res_logout.content)
        self.assertEqual(other_browser.get('/api/account/profile').status_code, 401)
        self.assertRefused(self.get(f'Bearer {tok_logout}'), 401, 'desktop-token-revoked')

    def test_d72_logto_grant_revocation_m2m_success_filter_and_500_nonblocking(self):
        desktop_auth.reset_logto_mgmt_token_cache()
        self.addCleanup(desktop_auth.reset_logto_mgmt_token_cache)

        # Unconfigured -> 0 without network
        with mock.patch('backend.desktop_auth.requests.get') as mocked_get, \
                mock.patch('backend.desktop_auth.requests.post') as mocked_post:
            self.assertEqual(desktop_auth.revoke_logto_user_grants(ISSUER, 'subject-1', reason='test'), 0)
            mocked_get.assert_not_called()
            mocked_post.assert_not_called()

        mgmt_env = {
            'SAGE_LOGTO_MANAGEMENT_CLIENT_ID': 'm2m-client',
            'SAGE_LOGTO_MANAGEMENT_CLIENT_SECRET': 'super-secret-value-never-log',
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
        }
        grants_payload = [
            {'id': 'grant-desk-1', 'payload': {'clientId': CLIENT_ID}},
            {'id': 'grant-web-2', 'payload': {'clientId': 'sage-web-client'}},
        ]
        token_resp = mock.Mock(status_code=200, json=lambda: {'access_token': 'm2m-tok-xyz', 'expires_in': 3600})
        list_resp = mock.Mock(status_code=200, json=lambda: grants_payload)
        del_resp = mock.Mock(status_code=204)

        with mock.patch.dict(os.environ, mgmt_env), \
                mock.patch('backend.desktop_auth.requests.post', return_value=token_resp) as post_m, \
                mock.patch('backend.desktop_auth.requests.get', return_value=list_resp) as get_m, \
                mock.patch('backend.desktop_auth.requests.delete', return_value=del_resp) as del_m:
            # desktop_only=True deletes only the desktop grant
            count_desk = desktop_auth.revoke_logto_user_grants(
                ISSUER, 'subject-1', reason='single_desktop_session_revoke', desktop_only=True,
            )
            self.assertEqual(count_desk, 1)
            self.assertEqual(post_m.call_count, 1)
            self.assertEqual(post_m.call_args.args[0], f'{ISSUER}/token')
            self.assertEqual(get_m.call_args.args[0], 'https://auth.example.test/api/users/subject-1/grants')
            self.assertEqual(del_m.call_count, 1)
            self.assertEqual(
                del_m.call_args.args[0],
                'https://auth.example.test/api/users/subject-1/grants/grant-desk-1',
            )

            # Second call reuses cached M2M token; desktop_only=False deletes both grants
            count_all = desktop_auth.revoke_logto_user_grants(
                ISSUER, 'subject-1', reason='password_changed', desktop_only=False,
            )
            self.assertEqual(count_all, 2)
            self.assertEqual(post_m.call_count, 1)
            self.assertEqual(del_m.call_count, 3)

        # Logto 500 must NOT block local DesktopTokenRevocation and must never leak secret/token
        desktop_auth.reset_logto_mgmt_token_cache()
        err_resp = mock.Mock(status_code=500, json=lambda: {'error': 'internal'})
        with mock.patch.dict(os.environ, mgmt_env), \
                mock.patch('backend.desktop_auth.requests.post', return_value=token_resp), \
                mock.patch('backend.desktop_auth.requests.get', return_value=err_resp), \
                self.assertLogs('sage', level='WARNING') as warn_logs:
            count = desktop_auth.revoke_all_user_desktop_tokens(self.user, reason='security_incident')
        self.assertEqual(count, 1)
        self.assertTrue(
            DesktopTokenRevocation.objects.filter(
                issuer=ISSUER, subject='subject-1', reason='security_incident',
            ).exists()
        )
        warn_text = '\n'.join(warn_logs.output)
        self.assertIn('logto_grant_list_failed', warn_text)
        self.assertNotIn('super-secret-value-never-log', warn_text)
        self.assertNotIn('m2m-tok-xyz', warn_text)
        self.assertNotIn('subject-1', warn_text)


LOGTO_DESKTOP_CLIENT_ID = '4vbx77q3uad757gpcl9oj'


class DesktopOidcIdTokenFirstLoginTests(TestCase):
    """L2-DEFECT-03: first-login silent provisioning via companion `X-Sage-Oidc-Id-Token`."""

    @classmethod
    def setUpTestData(cls):
        cls.es384_key = ec.generate_private_key(ec.SECP384R1())
        cls.es256_key = ec.generate_private_key(ec.SECP256R1())
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [
            public_jwk(self.es384_key, 'es384-1', 'ES384'),
            public_jwk(self.es256_key, 'es256-1', 'ES256'),
            public_jwk(self.rsa_key, 'rsa-1', 'RS256'),
        ]
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        self.fetch_mock = self.fetch.start()
        self.addCleanup(self.fetch.stop)
        self.env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': LOGTO_DESKTOP_CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def _access_claims(self, **overrides):
        now = int(time.time())
        claims = {
            'iss': ISSUER,
            'aud': [AUDIENCE],
            'sub': 'logto-sub-es384-01',
            'client_id': LOGTO_DESKTOP_CLIENT_ID,
            'scope': f'{SCOPE} desktop.store',
            'exp': now + 300,
            'nbf': now - 10,
        }
        claims.update(overrides)
        return claims

    def _id_claims(self, **overrides):
        now = int(time.time())
        claims = {
            'iss': ISSUER,
            'aud': LOGTO_DESKTOP_CLIENT_ID,
            'azp': LOGTO_DESKTOP_CLIENT_ID,
            'sub': 'logto-sub-es384-01',
            'email': 'seller.first@example.test',
            'email_verified': True,
            'phone_number': '8613800138000',
            'phone_number_verified': True,
            'name': 'Logto Seller',
            'exp': now + 300,
            'nbf': now - 10,
        }
        claims.update(overrides)
        return claims

    def _access_token(self, **overrides):
        return sign(self._access_claims(**overrides), self.es384_key, 'es384-1', 'ES384')

    def _id_token(self, claims=None, *, key=None, kid='es384-1', alg='ES384', **overrides):
        payload = claims if claims is not None else self._id_claims(**overrides)
        signing_key = self.es384_key if key is None else key
        return sign(payload, signing_key, kid, alg)

    def test_es384_first_login_provisions_and_subsequent_bare_access_token_succeeds(self):
        from .models import Membership

        users_before = get_user_model().objects.count()
        access = self._access_token(sub='logto-es384-first')
        id_tok = self._id_token(sub='logto-es384-first', email='es384.first@example.test')
        res = self.client.get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f'Bearer {access}',
            HTTP_X_SAGE_OIDC_ID_TOKEN=id_tok,
            REMOTE_ADDR='10.88.1.1',
        )
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body['state'], 'read')
        self.assertEqual(body['account']['displayName'], 'Logto Seller')
        self.assertEqual(get_user_model().objects.count(), users_before + 1)

        mapping = ExternalIdentity.objects.select_related('user').get(
            issuer=ISSUER, subject='logto-es384-first',
        )
        self.assertEqual(body['account']['id'], str(mapping.user.pk))
        account = BillingAccount.objects.get(personal_owner=mapping.user, kind='personal')
        self.assertTrue(
            Membership.objects.filter(
                account=account, user=mapping.user, role='owner', is_active=True,
            ).exists()
        )

        # Follow-up bare ES384 access_token without X-Sage-Oidc-Id-Token succeeds directly.
        followup = self.client.get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f'Bearer {access}',
            REMOTE_ADDR='10.88.1.2',
        )
        self.assertEqual(followup.status_code, 200, followup.content)
        self.assertEqual(followup.json()['account']['id'], str(mapping.user.pk))

    def test_es384_id_token_links_existing_phone_user_without_duplicate(self):
        from .models import LoginIdentity

        existing = get_user_model().objects.create_user(
            username='existing-phone-seller', first_name='Existing Phone', email='existing@example.test',
        )
        LoginIdentity.objects.create(user=existing, method='phone', identifier='+8613800138000')
        users_before = get_user_model().objects.count()

        access = self._access_token(sub='logto-es384-phone-link')
        id_tok = self._id_token(
            sub='logto-es384-phone-link',
            email='new.alias@example.test',
            email_verified=True,
            phone_number='8613800138000',
            phone_number_verified=True,
        )
        res = self.client.get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f'Bearer {access}',
            HTTP_X_SAGE_OIDC_ID_TOKEN=id_tok,
            REMOTE_ADDR='10.88.1.3',
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(get_user_model().objects.count(), users_before)
        mapping = ExternalIdentity.objects.get(issuer=ISSUER, subject='logto-es384-phone-link')
        self.assertEqual(mapping.user_id, existing.pk)

    def test_rs256_and_es256_id_tokens_also_provision_on_first_login(self):
        cases = [
            ('logto-rs256-first', 'rs256.first@example.test', self.rsa_key, 'rsa-1', 'RS256', '10.88.1.4'),
            ('logto-es256-first', 'es256.first@example.test', self.es256_key, 'es256-1', 'ES256', '10.88.1.5'),
        ]
        for sub, email, key, kid, alg, ip in cases:
            with self.subTest(alg=alg):
                access = self._access_token(sub=sub)
                claims = self._id_claims(sub=sub, email=email, aud=[LOGTO_DESKTOP_CLIENT_ID, 'other-aud'])
                claims.pop('phone_number', None)
                claims.pop('phone_number_verified', None)
                id_tok = self._id_token(claims, key=key, kid=kid, alg=alg)
                res = self.client.get(
                    '/api/desktop/account',
                    HTTP_AUTHORIZATION=f'Bearer {access}',
                    HTTP_X_SAGE_OIDC_ID_TOKEN=id_tok,
                    REMOTE_ADDR=ip,
                )
                self.assertEqual(res.status_code, 200, res.content)
                self.assertTrue(ExternalIdentity.objects.filter(issuer=ISSUER, subject=sub).exists())

    def test_invalid_id_tokens_hard_refuse_401_without_db_writes_or_rate_limit_burn(self):
        now = int(time.time())
        valid_es384 = self._id_token(sub='logto-bad-id-sub')
        tampered = valid_es384[:-4] + ('AAAA' if not valid_es384.endswith('AAAA') else 'BBBB')
        wrong_key = ec.generate_private_key(ec.SECP384R1())
        forged_es384 = sign(self._id_claims(sub='logto-bad-id-sub'), wrong_key, 'es384-1', 'ES384')
        unknown_kid = sign(self._id_claims(sub='logto-bad-id-sub'), self.es384_key, 'missing-kid', 'ES384')

        bad_tokens = [
            ('sub_mismatch', self._id_token(sub='different-subject')),
            ('iss_mismatch', self._id_token(sub='logto-bad-id-sub', iss='https://evil.example/oidc')),
            ('aud_missing_client', self._id_token(sub='logto-bad-id-sub', aud=['other-client'])),
            ('azp_mismatch', self._id_token(sub='logto-bad-id-sub', azp='wrong-client')),
            ('expired_3600', self._id_token(sub='logto-bad-id-sub', exp=now - 3600)),
            ('expired_61', self._id_token(sub='logto-bad-id-sub', exp=now - 61)),
            ('future_nbf', self._id_token(sub='logto-bad-id-sub', nbf=now + 300)),
            ('tampered_es384', tampered),
            ('forged_es384', forged_es384),
            ('unknown_kid', unknown_kid),
            ('malformed_not_jwt', 'not-a-jwt'),
            ('malformed_whitespace', f'{valid_es384[:10]} {valid_es384[10:]}'),
            ('malformed_too_large', 'a.' + ('b' * desktop_auth.MAX_TOKEN_BYTES) + '.c'),
        ]
        users_before = get_user_model().objects.count()
        identities_before = ExternalIdentity.objects.count()
        accounts_before = BillingAccount.objects.count()
        access = self._access_token(sub='logto-bad-id-sub')

        for label, bad_id_token in bad_tokens:
            with self.subTest(case=label):
                res = self.client.get(
                    '/api/desktop/account',
                    HTTP_AUTHORIZATION=f'Bearer {access}',
                    HTTP_X_SAGE_OIDC_ID_TOKEN=bad_id_token,
                    REMOTE_ADDR='10.88.2.1',
                )
                self.assertEqual(res.status_code, 401, res.content)
                self.assertEqual(res.json(), {'state': 'refused', 'code': 'invalid-id-token'})

        self.assertEqual(get_user_model().objects.count(), users_before)
        self.assertEqual(ExternalIdentity.objects.count(), identities_before)
        self.assertEqual(BillingAccount.objects.count(), accounts_before)

        # Invalid ID tokens must not consume D-69 provisioning rate limits for the same IP.
        good_res = self.client.get(
            '/api/desktop/account',
            HTTP_AUTHORIZATION=f'Bearer {access}',
            HTTP_X_SAGE_OIDC_ID_TOKEN=valid_es384,
            REMOTE_ADDR='10.88.2.1',
        )
        self.assertEqual(good_res.status_code, 200, good_res.content)

    def test_pure_phone_id_token_provisions_200_v041_compat_and_unverified_refuses_403(self):
        from .models import LoginIdentity

        # D-69.1: verified pure phone via X-Sage-Oidc-Id-Token (email omitted or email_verified=False) -> 200
        no_email_claims = self._id_claims(sub='logto-phone-only-no-email', phone_number='8613800138901')
        no_email_claims.pop('email', None)
        no_email_claims.pop('email_verified', None)
        no_email_claims.pop('name', None)
        unverified_email_claims = self._id_claims(
            sub='logto-phone-only-unverified-email',
            email='unverified@example.test',
            email_verified=False,
            phone_number='8613800138902',
        )
        unverified_email_claims.pop('name', None)

        for label, sub, claims, expected_display, expected_e164, ip in (
            ('no_email_account', 'logto-phone-only-no-email', no_email_claims, '138****8901', '+8613800138901', '10.88.3.1'),
            ('unverified_email_account', 'logto-phone-only-unverified-email', unverified_email_claims, '138****8902', '+8613800138902', '10.88.3.2'),
        ):
            with self.subTest(case=label):
                access = self._access_token(sub=sub)
                id_tok = self._id_token(claims)
                res = self.client.get(
                    '/api/desktop/account',
                    HTTP_AUTHORIZATION=f'Bearer {access}',
                    HTTP_X_SAGE_OIDC_ID_TOKEN=id_tok,
                    REMOTE_ADDR=ip,
                )
                self.assertEqual(res.status_code, 200, res.content)
                body = res.json()
                self.assertEqual(set(body.keys()), {'state', 'account'})
                self.assertEqual(body['state'], 'read')
                self.assertEqual(set(body['account'].keys()), {'id', 'displayName', 'email'})
                self.assertEqual(body['account']['displayName'], expected_display)
                self.assertEqual(body['account']['email'], '')
                mapping = ExternalIdentity.objects.select_related('user').get(issuer=ISSUER, subject=sub)
                self.assertTrue(
                    LoginIdentity.objects.filter(
                        user=mapping.user, method='phone', identifier=expected_e164,
                    ).exists()
                )
                # /api/desktop/store/accounts also works immediately for pure phone users
                store_res = self.client.get(
                    '/api/desktop/store/accounts',
                    HTTP_AUTHORIZATION=f'Bearer {access}',
                    REMOTE_ADDR=ip,
                )
                self.assertEqual(store_res.status_code, 200, store_res.content)

        # Unverified phone or malformed phone without verified email still fails closed 403
        users_before = get_user_model().objects.count()
        identities_before = ExternalIdentity.objects.count()
        accounts_before = BillingAccount.objects.count()

        unverified_phone_claims = self._id_claims(
            sub='logto-unverified-phone-only',
            email='unverified@example.test',
            email_verified=False,
            phone_number='8613800138903',
            phone_number_verified=False,
        )
        malformed_phone_claims = self._id_claims(
            sub='logto-malformed-phone-only',
            email='unverified@example.test',
            email_verified=False,
            phone_number='13800138904',
            phone_number_verified=True,
        )
        for label, sub, claims, ip in (
            ('unverified_phone', 'logto-unverified-phone-only', unverified_phone_claims, '10.88.3.10'),
            ('malformed_phone', 'logto-malformed-phone-only', malformed_phone_claims, '10.88.3.11'),
        ):
            with self.subTest(case=label):
                access = self._access_token(sub=sub)
                id_tok = self._id_token(claims)
                res = self.client.get(
                    '/api/desktop/account',
                    HTTP_AUTHORIZATION=f'Bearer {access}',
                    HTTP_X_SAGE_OIDC_ID_TOKEN=id_tok,
                    REMOTE_ADDR=ip,
                )
                self.assertEqual(res.status_code, 403, res.content)
                self.assertEqual(res.json(), {
                    'state': 'refused',
                    'code': 'desktop-account-not-linked',
                    'activation_url': desktop_auth.DESKTOP_ACTIVATION_URL,
                })

        self.assertEqual(get_user_model().objects.count(), users_before)
        self.assertEqual(ExternalIdentity.objects.count(), identities_before)
        self.assertEqual(BillingAccount.objects.count(), accounts_before)
