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

    def assertRefused(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json(), {'state': 'refused', 'code': code})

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
        self.assertRefused(self.get(f'Bearer {self.token(sub="subject-unknown")}'), 403, 'desktop-account-not-linked')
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
        tok = self.token()
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_DESKTOP_VERSION='0.2.10'),
            426,
            'HOST_VERSION_UNSUPPORTED',
        )
        self.assertRefused(
            self.get(f'Bearer {tok}', HTTP_X_SAGE_CONTRACT_EPOCH='1.0'),
            426,
            'UPGRADE_REQUIRED',
        )
        ok = self.get(
            f'Bearer {tok}',
            HTTP_X_SAGE_DESKTOP_VERSION='0.2.11',
            HTTP_X_SAGE_CONTRACT_EPOCH='1.3',
        )
        self.assertEqual(ok.status_code, 200)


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

    def test_malformed_revocation_claims_fail_closed(self):
        for claims in ({'jti': 'x' * 129}, {'jti': 123}, {'iat': 'yesterday'}, {'iat': 1e100}):
            with self.subTest(claims=claims):
                self.assertRefused(self.get(f'Bearer {self.token(**claims)}'), 401, 'desktop-token-malformed')
