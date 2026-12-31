"""Real browser/HTTP contracts on an isolated database and external IdP fixture."""
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings

from .models import AccountProfile, AccountSession, Consultation
from .authentication_tests import AUTH_FIXTURE
from .browser_tests import OidcBrowserFixture, resolve_playwright_module


@override_settings(**AUTH_FIXTURE)
@override_settings(LOCAL=True, INVITATION_CODES_READY=True,
    BILLING_SALES_ENABLED=False)
class WebsiteBrowserTests(LiveServerTestCase):
    host = '127.0.0.1'

    def test_account_and_anonymous_consultation_persist_with_no_financial_write(self):
        self.assertEqual(settings.ENVIRONMENT, 'test')
        provider = OidcBrowserFixture(self, subject='website-browser', claims={
            'name': 'Website', 'email': 'website-browser@example.test', 'email_verified': True},
            logout_path='/pages/profile.html')
        def rejection_checked():
            self.assertEqual(get_user_model().objects.count(), 0)
            self.assertFalse(AccountSession.objects.exists())
            return 'rejection checked'
        resolve_playwright_module(self)
        with tempfile.TemporaryDirectory(prefix='sage-avatar-browser-') as media:
            with override_settings(MEDIA_ROOT=media, AVATAR_LOCAL_FLOCK_VERIFIED=True):
                provider.run('website-account-live.cjs', handlers={
                    'rejected fixture check': rejection_checked})
        self.assertEqual(len(provider.exchanges), 4)
        user = get_user_model().objects.get()
        from .models import AuditEvent, ExternalIdentity, LoginIdentity
        identity = ExternalIdentity.objects.get(issuer=settings.OIDC_ISSUER, subject='website-browser')
        self.assertEqual(identity.user_id, user.pk)
        self.assertTrue(
            LoginIdentity.objects.filter(
                user=user, method='email', identifier='website-browser@example.test',
            ).exists()
        )
        self.assertFalse(user.has_usable_password())
        self.assertEqual(AccountProfile.objects.get(user=user).agreement_version,
                         AUTH_FIXTURE['AUTH_REGISTRATION_TERMS_VERSION'])
        self.assertEqual(user.first_name, 'Browser fixture')
        self.assertTrue(AccountProfile.objects.get(user=user).product_updates)
        self.assertEqual(AccountProfile.objects.get(user=user).avatar_name, '')
        self.assertEqual(AccountSession.objects.filter(user=user, revoked_at__isnull=False).count(), 3)
        self.assertEqual(AuditEvent.objects.filter(actor=user, action='auth.oidc_registered').count(), 1)
        self.assertFalse(AuditEvent.objects.filter(action__in=['auth.registered', 'auth.password_reset']).exists())
        self.assertEqual(Consultation.objects.count(), 2)
        self.assertEqual(set(Consultation.objects.values_list('status', flat=True)), {'pending'})
        from .commerce.models import Order, CreditBatch, PaymentFact
        self.assertEqual((Order.objects.count(), CreditBatch.objects.count(), PaymentFact.objects.count()), (0, 0, 0))


@override_settings(LOCAL=True, AUTH_PHONE_ENABLED=True, AUTH_LEGACY_LOGIN_ENABLED=False,
    BILLING_SALES_ENABLED=False)
class PhoneWebsiteBrowserTests(LiveServerTestCase):
    host = '127.0.0.1'

    def test_closed_legacy_phone_entry_stays_hidden_and_never_sends_sms(self):
        from .models import LoginChallenge
        self.assertEqual(settings.ENVIRONMENT, 'test')
        provider = OidcBrowserFixture(self, subject='unused-phone-browser', claims={})
        provider.run('phone-auth-live.cjs')
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertFalse(LoginChallenge.objects.exists())
