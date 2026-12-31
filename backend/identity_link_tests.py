"""G2: verified external subjects map to one Django account, fail closed otherwise."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from .account import _erase_account

from .identity_link import (
    IdentityLinkError,
    mask_e164_phone_display,
    normalize_e164_phone,
    resolve_or_link,
    verified_phone_from_claims,
)
from .models import (AccountDeletionRequest, AccountProfile, BillingAccount, ExternalIdentity,
                     LoginIdentity, Membership)

ISSUER = 'https://auth.staging.sagegogo.com/oidc'
terms = 'terms-2026-11-25'


def new_user(username='g2-user'):
    return get_user_model().objects.create_user(username=username)


class IdentityLinkTests(TestCase):
    def test_new_subject_provisions_personal_account_and_terms(self):
        result = resolve_or_link(
            issuer=ISSUER, subject='sub-new', verified_email='new@example.com',
            display_name='New Person', agreement_version=terms)
        self.assertTrue(result.created)
        self.assertEqual(ExternalIdentity.objects.filter(user=result.user).count(), 1)
        account = BillingAccount.objects.get(personal_owner=result.user)
        self.assertEqual(account.kind, 'personal')
        self.assertTrue(Membership.objects.filter(account=account, user=result.user, role='owner').exists())
        profile = AccountProfile.objects.get(user=result.user)
        self.assertEqual(profile.agreement_version, terms)
        self.assertIsNotNone(profile.agreement_accepted_at)

    def test_verified_email_links_existing_user(self):
        user = new_user()
        LoginIdentity.objects.create(user=user, method='email', identifier='Case@Example.com')
        result = resolve_or_link(issuer=ISSUER, subject='sub-email', verified_email='case@example.com')
        self.assertFalse(result.created)
        self.assertEqual(result.user, user)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_google_provider_email_links_existing_user(self):
        user = new_user()
        LoginIdentity.objects.create(user=user, method='google', identifier='google-sub',
                                     provider_email='google@example.com')
        result = resolve_or_link(issuer=ISSUER, subject='sub-google', verified_email='google@example.com')
        self.assertFalse(result.created)
        self.assertEqual(result.user, user)

    def test_phone_links_existing_user(self):
        user = new_user()
        LoginIdentity.objects.create(user=user, method='phone', identifier='+15550100')
        result = resolve_or_link(issuer=ISSUER, subject='sub-phone', verified_phone='+15550100')
        self.assertFalse(result.created)
        self.assertEqual(result.user, user)

    def test_ambiguous_email_and_phone_fails_closed(self):
        first = new_user('first')
        second = new_user('second')
        LoginIdentity.objects.create(user=first, method='email', identifier='both@example.com')
        LoginIdentity.objects.create(user=second, method='phone', identifier='+15550101')
        with self.assertRaises(IdentityLinkError) as raised:
            resolve_or_link(issuer=ISSUER, subject='sub-ambiguous',
                            verified_email='both@example.com', verified_phone='+15550101')
        self.assertEqual(raised.exception.code, 'ambiguous-identity')
        self.assertFalse(ExternalIdentity.objects.exists())

    def test_same_subject_is_idempotent(self):
        first = resolve_or_link(issuer=ISSUER, subject='sub-same', verified_email='same@example.com')
        second = resolve_or_link(issuer=ISSUER, subject='sub-same', verified_email='same@example.com')
        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(first.user, second.user)
        self.assertEqual(ExternalIdentity.objects.count(), 1)

    def test_existing_user_without_account_gets_personal_account(self):
        user = new_user()
        LoginIdentity.objects.create(user=user, method='email', identifier='bare@example.com')
        result = resolve_or_link(issuer=ISSUER, subject='sub-bare', verified_email='bare@example.com')
        self.assertEqual(result.user, user)
        self.assertTrue(BillingAccount.objects.filter(personal_owner=user, kind='personal').exists())

    def test_inactive_account_fails_closed(self):
        user = new_user()
        user.is_active = False
        user.save(update_fields=['is_active'])
        LoginIdentity.objects.create(user=user, method='email', identifier='inactive@example.com')
        with self.assertRaises(IdentityLinkError) as raised:
            resolve_or_link(issuer=ISSUER, subject='sub-inactive', verified_email='inactive@example.com')
        self.assertEqual(raised.exception.code, 'account-disabled')
        self.assertFalse(ExternalIdentity.objects.exists())

    def test_unverified_user_email_is_not_a_link_key(self):
        user = new_user('unverified')
        user.email = 'unverified@example.com'
        user.save(update_fields=['email'])
        result = resolve_or_link(issuer=ISSUER, subject='sub-unverified',
                                 verified_email='unverified@example.com')
        self.assertTrue(result.created)
        self.assertNotEqual(result.user, user)

    def test_existing_profile_terms_are_updated(self):
        user = new_user()
        LoginIdentity.objects.create(user=user, method='email', identifier='terms@example.com')
        AccountProfile.objects.create(user=user, agreement_version='old', agreement_accepted_at=timezone.now())
        resolve_or_link(issuer=ISSUER, subject='sub-terms', verified_email='terms@example.com',
                        agreement_version=terms)
        profile = AccountProfile.objects.get(user=user)
        self.assertEqual(profile.agreement_version, terms)

    def test_account_deletion_removes_external_identity(self):
        result = resolve_or_link(issuer=ISSUER, subject='sub-delete',
                                 verified_email='delete@example.com')
        row = AccountDeletionRequest.objects.create(
            user=result.user, status='requested', policy_version='fixture',
            retain_until=timezone.now() + timedelta(days=30))
        _erase_account(result.user, row)
        self.assertFalse(ExternalIdentity.objects.filter(user=result.user).exists())

    def test_invalid_issuer_and_subject_fail_closed(self):
        for issuer, subject, code in [
            ('http://auth.example.com/oidc', 'sub', 'invalid-issuer'),
            (ISSUER, '', 'invalid-subject'),
            (ISSUER, 'x' * 256, 'invalid-subject'),
        ]:
            with self.assertRaises(IdentityLinkError) as raised:
                resolve_or_link(issuer=issuer, subject=subject)
            self.assertEqual(raised.exception.code, code)

    def test_normalize_e164_phone_and_mask_display(self):
        valid_cases = [
            ('8613800138000', '+8613800138000'),
            ('86 138-0013-8000', '+8613800138000'),
            ('+8613800138000', '+8613800138000'),
            ('+86 (138) 0013-8000', '+8613800138000'),
            ('+15550100', '+15550100'),
            ('+1 (415) 555-2671', '+14155552671'),
        ]
        for raw, expected in valid_cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_e164_phone(raw), expected)

        invalid_cases = [
            None, '', '   ', 8613800138000, '13800138000', '008613800138000',
            '+8612000138000', '+861380013800', '+86138001380001',
            '8612000138000', '14155552671', '+0123456789', '+123456',
            '+1234567890123456', '+8613800138000\n', '+8613800138000\x7f',
            '+86\t13800138000', 'not-a-phone',
        ]
        for raw in invalid_cases:
            with self.subTest(invalid=raw):
                self.assertIsNone(normalize_e164_phone(raw))

        self.assertEqual(mask_e164_phone_display('+8613800138000'), '138****8000')
        self.assertEqual(mask_e164_phone_display('8613800138000'), '138****8000')
        self.assertEqual(mask_e164_phone_display('+14155552671'), '+141****671')
        self.assertEqual(mask_e164_phone_display('invalid'), '')

        self.assertEqual(
            verified_phone_from_claims({'phone_number_verified': True, 'phone_number': '8613800138000'}),
            '+8613800138000',
        )
        self.assertIsNone(
            verified_phone_from_claims({'phone_verified': True, 'phone_number': '+8613800138000'}),
        )

    def test_provision_user_writes_login_identities_and_prevents_dual_sub_split(self):
        first = resolve_or_link(
            issuer=ISSUER,
            subject='sub-web-phone',
            verified_phone='8613800138000',
            agreement_version=terms,
        )
        self.assertTrue(first.created)
        self.assertEqual(first.user.first_name, '138****8000')
        self.assertEqual(first.user.email, '')
        self.assertTrue(
            LoginIdentity.objects.filter(
                user=first.user, method='phone', identifier='+8613800138000',
            ).exists()
        )

        # Second distinct sub with the same verified phone links cleanly without splitting.
        second = resolve_or_link(
            issuer=ISSUER,
            subject='sub-desktop-phone',
            verified_phone='+86 138-0013-8000',
            agreement_version=terms,
        )
        self.assertFalse(second.created)
        self.assertEqual(second.user, first.user)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(ExternalIdentity.objects.filter(user=first.user).count(), 2)

    def test_concurrent_dual_sub_login_identity_race_rolls_back_without_orphan_user(self):
        winner = new_user('winner-phone')
        LoginIdentity.objects.create(user=winner, method='phone', identifier='+8613800138009')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='sub-winner', user=winner)

        # Simulate stale initial lookup returning empty before a concurrent LoginIdentity insert wins.
        original_matching = resolve_or_link.__globals__['_matching_user_ids']
        call_count = {'n': 0}

        def stale_then_fresh(email, phone):
            call_count['n'] += 1
            if call_count['n'] == 1:
                return set()
            return original_matching(email, phone)

        with mock.patch('backend.identity_link._matching_user_ids', side_effect=stale_then_fresh):
            linked = resolve_or_link(
                issuer=ISSUER,
                subject='sub-racer',
                verified_phone='+8613800138009',
            )
        self.assertFalse(linked.created)
        self.assertEqual(linked.user, winner)
        # Savepoint rolled back the loser's provisioned user: zero orphan users.
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(
            ExternalIdentity.objects.filter(issuer=ISSUER, subject='sub-racer', user=winner).exists()
        )

    def test_concurrent_race_with_ambiguous_identities_still_fails_closed(self):
        u1 = new_user('race-email')
        u2 = new_user('race-phone')
        LoginIdentity.objects.create(user=u1, method='email', identifier='race@example.com')
        LoginIdentity.objects.create(user=u2, method='phone', identifier='+8613800138010')
        original_matching = resolve_or_link.__globals__['_matching_user_ids']
        calls = {'n': 0}

        def stale_then_ambiguous(email, phone):
            calls['n'] += 1
            if calls['n'] == 1:
                return set()
            return original_matching(email, phone)

        with mock.patch('backend.identity_link._matching_user_ids', side_effect=stale_then_ambiguous):
            with self.assertRaises(IdentityLinkError) as raised:
                resolve_or_link(
                    issuer=ISSUER,
                    subject='sub-race-ambiguous',
                    verified_email='race@example.com',
                    verified_phone='+8613800138010',
                )
        self.assertEqual(raised.exception.code, 'ambiguous-identity')
        self.assertEqual(get_user_model().objects.count(), 2)
        self.assertFalse(ExternalIdentity.objects.filter(subject='sub-race-ambiguous').exists())
