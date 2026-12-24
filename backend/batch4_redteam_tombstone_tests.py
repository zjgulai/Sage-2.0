"""H4-Cloud Drill-Tombstone: a permanent account-deletion tombstone defeats
fresh-iat ghost revives (batch4 red-team, deterministic, no network).

Red-team scenario: the account has been permanently erased via the real
`account._erase_account` path. An attacker forges a *brand-new, fully valid*
JWT for the same `(issuer, subject)` whose `iat` is 300 seconds AFTER the
deletion moment (so any subject-cutoff comparison would happily let it
through) and whose claims are otherwise flawless. The only thing that may
stop it is the `reason='account_deleted'` tombstone. Both resource endpoints
must hard-refuse with 401 `desktop-token-revoked` / `reason=account_deleted`,
and no user row may resurrect.

Notes on route fidelity: the repo wires the billing summary read at
`/api/desktop/billing` (urls.py; `desktop_billing.desktop_billing` ->
`account_summary`), so that is the endpoint exercised here. The JWKS source
is replaced with an in-memory key fixture (the repo's established
desktop_auth_tests pattern) - no network, deterministic.
"""
import base64
import json
import os
import time
from datetime import datetime, timezone as dt_timezone
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from . import account as account_module
from . import desktop_auth
from .models import AccountDeletionRequest, BillingAccount, DesktopTokenRevocation, ExternalIdentity

ISSUER = 'https://auth.example.test/oidc'
JWKS_URI = 'https://auth.example.test/oidc/jwks'
AUDIENCE = 'https://api.sagegogo.com'
CLIENT_ID = 'sage-desktop'
SCOPE = 'desktop.commerce.read'
SUBJECT = 'ghost-subject-tomb'


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _public_jwk(private_key, kid, alg):
    numbers = private_key.public_key().public_numbers()
    return {'kty': 'RSA', 'kid': kid, 'alg': alg, 'use': 'sig',
            'n': _b64(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, 'big')),
            'e': _b64(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, 'big'))}


def _sign(claims, private_key, kid, alg='RS256'):
    header = _b64(json.dumps({'alg': alg, 'kid': kid, 'typ': 'JWT'}).encode('utf-8'))
    body = _b64(json.dumps(claims).encode('utf-8'))
    signing_input = f'{header}.{body}'.encode('ascii')
    digest = {'RS256': hashes.SHA256(), 'RS384': hashes.SHA384(), 'RS512': hashes.SHA512()}[alg]
    signature = private_key.sign(signing_input, padding.PKCS1v15(), digest)
    return f'{header}.{body}.{_b64(signature)}'


class Batch4RedTeamTombstoneTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.user = get_user_model().objects.create_user(
            username='tomb-drill-user', first_name='Tomb', email='tomb-drill@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject=SUBJECT, user=cls.user)
        cls.billing = BillingAccount.objects.create(kind='personal', name='Tomb \u4e2a\u4eba',
                                                    personal_owner=cls.user)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [_public_jwk(self.rsa_key, 'tomb-rsa-1', 'RS256')]
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks',
                                      side_effect=lambda uri: self.keys)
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

    def _forge_ghost_token(self, iat):
        """A brand-new, fully valid JWT: signed with the accepted key, not
        yet expired, in-window, correct scope - but its iat is LATER than the
        deletion moment, so only the account_deleted tombstone can block it."""
        now = int(time.time())
        claims = {'iss': ISSUER, 'aud': [AUDIENCE], 'sub': SUBJECT,
                  'client_id': CLIENT_ID, 'scope': SCOPE,
                  'exp': now + 3600, 'nbf': now - 60, 'iat': iat,
                  'jti': 'ghost-jti-tombstone',
                  'email': 'tomb-drill@example.test', 'email_verified': True}
        return _sign(claims, self.rsa_key, 'tomb-rsa-1', 'RS256')

    def _erase_for_real(self):
        """Run the real account-deletion erase path; `row` is the
        AccountDeletionRequest row the call sites (account.py lines 573/604)
        hand to _erase_account."""
        policy = account_module.settings.ACCOUNT_DELETION_POLICY_VERSION or 'drill'
        row = AccountDeletionRequest.objects.create(
            user=self.user, policy_version=policy, blockers=[],
            retain_until=timezone.now())
        account_module._erase_account(self.user, row)
        return row

    def test_fresh_iat_ghost_token_is_tombstoned_on_both_endpoints(self):
        ghost_issued_at = int(time.time())
        row = self._erase_for_real()

        # Ground truth: erasure persisted the tombstone and the identity is gone.
        self.assertTrue(DesktopTokenRevocation.objects.filter(
            issuer=ISSUER, subject=SUBJECT, reason='account_deleted').exists())
        self.assertFalse(ExternalIdentity.objects.filter(issuer=ISSUER, subject=SUBJECT).exists())
        row.refresh_from_db()
        self.assertEqual(row.status, 'completed')
        self.assertTrue(row.completed_at is not None)

        deleted_user_count = get_user_model().objects.count()
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

        # The ghost token: fully valid, iat 300s AFTER the deletion moment.
        forged = self._forge_ghost_token(iat=ghost_issued_at + 300)
        header_claims = json.loads(base64.urlsafe_b64decode(forged.split('.')[0] + '=='))
        self.assertEqual(header_claims['alg'], 'RS256')

        account_resp = self.client.get(
            '/api/desktop/account', HTTP_AUTHORIZATION=f'Bearer {forged}')
        self.assertEqual(account_resp.status_code, 401, account_resp.content)
        account_body = account_resp.json()
        self.assertEqual(account_body['state'], 'refused')
        self.assertEqual(account_body['code'], 'desktop-token-revoked')
        self.assertEqual(account_body['reason'], 'account_deleted')

        billing_resp = self.client.get(
            '/api/desktop/billing', HTTP_AUTHORIZATION=f'Bearer {forged}',
            HTTP_X_BILLING_ACCOUNT=str(self.billing.pk))
        self.assertEqual(billing_resp.status_code, 401, billing_resp.content)
        billing_body = billing_resp.json()
        self.assertEqual(billing_body['state'], 'refused')
        self.assertEqual(billing_body['code'], 'desktop-token-revoked')
        self.assertEqual(billing_body['reason'], 'account_deleted')

        # Zero resurrection: no new user row after the ghost requests.
        self.assertEqual(get_user_model().objects.count(), deleted_user_count)

    def test_fresh_iat_ghost_cannot_even_reach_account_resolution(self):
        """The tombstone fires before any provisioning/revive side-effect:
        repeated ghost requests with fresh jti/iat still die, and no new
        revocation row is written by the refused requests."""
        self._erase_for_real()
        revoked_rows = DesktopTokenRevocation.objects.count()

        forged_a = self._forge_ghost_token(iat=int(time.time()) + 300)
        first = self.client.get('/api/desktop/account',
                                HTTP_AUTHORIZATION=f'Bearer {forged_a}')
        forged_b = self._forge_ghost_token(iat=int(time.time()) + 400)
        second = self.client.get(
            '/api/desktop/billing', HTTP_AUTHORIZATION=f'Bearer {forged_b}')
        for response in (first, second):
            self.assertEqual(response.status_code, 401, response.content)
            self.assertEqual(response.json()['code'], 'desktop-token-revoked')
            self.assertEqual(response.json()['reason'], 'account_deleted')
        self.assertEqual(DesktopTokenRevocation.objects.count(), revoked_rows)

    def test_token_iat_later_than_deletion_is_the_adversarial_case(self):
        """Pin the threat model: a post-deletion iat passes the subject-cutoff
        branch, so the refusal MUST come from the account_deleted tombstone.
        With the reason stripped, the same token would be allowed by cutoff math."""
        self._erase_for_real()
        ghost_iat = int(time.time()) + 300
        forged = self._forge_ghost_token(iat=ghost_iat)

        revocations = list(DesktopTokenRevocation.objects.filter(
            issuer=ISSUER, subject=SUBJECT, jti=''))
        self.assertTrue(revocations)
        payload_iat = datetime.fromtimestamp(ghost_iat, tz=dt_timezone.utc)
        # Every subject-cutoff row's revoked_before is BEFORE the ghost iat,
        # so the legacy-cutoff filter alone would find nothing.
        for record in revocations:
            self.assertLess(record.revoked_before, payload_iat)
            self.assertEqual(record.reason, 'account_deleted')

        response = self.client.get('/api/desktop/account',
                                   HTTP_AUTHORIZATION=f'Bearer {forged}')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {'state': 'refused',
                                           'code': 'desktop-token-revoked',
                                           'reason': 'account_deleted'})
