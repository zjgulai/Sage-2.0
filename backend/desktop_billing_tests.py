"""BR-20 tests: personal commerce DTOs stay inside the authenticated account."""
import os
from datetime import timedelta
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from . import desktop_auth
from .commerce.models import CreditBatch, CreditEntry, Order, ProductVersion, Quote, Subscription
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import BillingAccount, ExternalIdentity, InvoiceRequest


class DesktopBillingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        User = get_user_model()
        cls.user = User.objects.create_user(username='br20-a', first_name='A', email='a@example.test')
        cls.other = User.objects.create_user(username='br20-b', first_name='B', email='b@example.test')
        cls.unprovisioned = User.objects.create_user(username='br20-c', first_name='C', email='c@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-a', user=cls.user)
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-c', user=cls.unprovisioned)
        cls.account = BillingAccount.objects.create(kind='personal', personal_owner=cls.user, name='A')
        cls.other_account = BillingAccount.objects.create(kind='personal', personal_owner=cls.other, name='B')
        cls.product = ProductVersion.objects.create(
            code='personal-monthly', version=1, kind='subscription', audience='personal',
            billing_cycle='monthly', currency='CNY', unit_amount_minor=9900,
            credits_quantity='100', entitlements={}, state='draft')
        now = timezone.now()
        cls.orders = [cls.make_order(cls.account, cls.user, index) for index in range(55)]
        cls.other_order = cls.make_order(cls.other_account, cls.other, 1)
        cls.subscription = Subscription.objects.create(
            account=cls.account, initial_order=cls.orders[0], original_anchor=now,
            billing_timezone='Asia/Shanghai', calendar_rule_version='v1',
            billing_cycle='monthly', mandate={})
        cls.batch = CreditBatch.objects.create(
            account=cls.account, source='subscription', source_key='br20-month-1',
            initial_quantity='100', expires_at=now + timedelta(days=30))
        CreditEntry.objects.create(batch=cls.batch, kind='grant', quantity='100', event_key='grant:1')
        InvoiceRequest.objects.create(
            account=cls.account, order=cls.orders[0], created_by=cls.user,
            recipient_email='a@example.test', title='BR20', status='issued',
            request_key='br20-invoice', request_hash='a' * 64)

    @classmethod
    def make_order(cls, account, user, index):
        quote = Quote.objects.create(
            account=account, product=cls.product, snapshot={}, amount_minor=9900,
            currency='CNY', expires_at=timezone.now() + timedelta(days=1))
        return Order.objects.create(
            account=account, created_by=user, quote=quote, idempotency_key=f'br20-{account.pk}-{index}',
            request_hash='b' * 64, snapshot={'code': 'personal-monthly', 'billing_cycle': 'monthly', 'seat_quantity': 1},
            amount_minor=9900, currency='CNY', status='fulfilled')

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [public_jwk(self.rsa_key, 'rsa-1', 'RS256')]
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        self.fetch_mock = self.fetch.start()
        self.addCleanup(self.fetch.stop)
        self.env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def token(self, subject='subject-a'):
        now = int(timezone.now().timestamp())
        return sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': subject, 'client_id': CLIENT_ID,
                     'scope': SCOPE, 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-1')

    def get(self, path, subject='subject-a', account='default'):
        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.token(subject)}'}
        if account == 'default':
            if subject == 'subject-a':
                headers['HTTP_X_BILLING_ACCOUNT'] = str(self.account.pk)
        elif account is not None:
            headers['HTTP_X_BILLING_ACCOUNT'] = str(getattr(account, 'pk', account))
        return self.client.get(path, **headers)

    def test_billing_summary_is_personal_credits_and_subscriptions(self):
        response = self.get('/api/desktop/billing')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['state'], 'read')
        self.assertEqual(body['source'], 'django-commerce')
        self.assertEqual(body['account']['id'], str(self.account.pk))
        self.assertEqual(body['account_context']['account_id'], str(self.account.pk))
        self.assertEqual(body['account_context']['kind'], 'personal')
        self.assertEqual(body['credits']['available'], '100')
        self.assertEqual([item['id'] for item in body['subscriptions']], [str(self.subscription.pk)])
        self.assertTrue(body['capabilities']['subscription'])

    def test_missing_or_mismatched_account_context_fails_closed(self):
        missing = self.get('/api/desktop/billing', account=None)
        self.assertEqual((missing.status_code, missing.json()['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))
        malformed = self.get('/api/desktop/orders', account='not-a-uuid')
        self.assertEqual((malformed.status_code, malformed.json()['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))
        foreign = self.get('/api/desktop/billing', account=self.other_account)
        self.assertEqual((foreign.status_code, foreign.json()['code']), (403, 'ACCOUNT_MISMATCH'))

    def test_orders_paginate_and_never_cross_accounts(self):
        first = self.get('/api/desktop/orders')
        self.assertEqual(first.status_code, 200, first.content)
        page = first.json()
        self.assertEqual(len(page['items']), 50)
        self.assertEqual(page['next_offset'], 50)
        self.assertTrue(all(item['account_id'] == str(self.account.pk) for item in page['items']))
        second = self.get('/api/desktop/orders?offset=50')
        self.assertEqual(len(second.json()['items']), 5)
        self.assertIsNone(second.json()['next_offset'])
        self.assertNotIn(str(self.other_order.pk), [item['id'] for item in page['items']])

    def test_order_detail_carries_invoice_status_and_hides_foreign_orders(self):
        detail = self.get(f'/api/desktop/orders/{self.orders[0].pk}')
        self.assertEqual(detail.status_code, 200, detail.content)
        body = detail.json()
        self.assertEqual(body['invoice'], {'status': 'issued', 'updatedAt': body['invoice']['updatedAt']})
        self.assertNotIn('document', body['invoice'])
        foreign = self.get(f'/api/desktop/orders/{self.other_order.pk}')
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(foreign.json()['code'], 'desktop-order-not-found')

    def test_usage_is_paginated_and_scoped(self):
        body = self.get('/api/desktop/usage').json()
        self.assertEqual(body['total'], 1)
        self.assertEqual(body['items'][0]['kind'], 'grant')
        self.assertEqual(body['items'][0]['quantity'], '100')
        self.assertEqual(body['items'][0]['ledger_category'], 'grant')
        self.assertEqual(body['items'][0]['entry_category'], 'subscription_grant')
        self.assertEqual(body['items'][0]['reference_type'], 'grant')
        self.assertIsNone(body['items'][0]['run_number'])
        self.assertIsNone(body['items'][0]['appeal_number'])
        self.assertIsNone(body['next_offset'])

    def test_usage_categories_and_billing_distinguish_appeal_refund_and_unfreeze(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from .commerce.billing import (
            freeze_credits, grant_credits, release_credits, reserve_credits,
            resolve_credit_freeze, settle_credits,
        )
        from .models import StoreAppeal, StoreQuote, StoreRun, StoreWorkflow

        now = timezone.now()
        purchased = grant_credits(
            self.account, 'purchased', 'br20-purchased-cat', '50', now + timedelta(days=30),
        )
        task_settle = reserve_credits(self.account, 'br20-task-settle', '10')
        settle_credits(self.account, task_settle['id'], '4')
        task_release = reserve_credits(self.account, 'br20-task-release', '6')
        release_credits(self.account, task_release['id'])
        hold_unfreeze = freeze_credits(self.account, purchased['id'], 'br20-freeze-unfreeze', '5')
        resolve_credit_freeze(self.account, hold_unfreeze['id'], 'released', evidence_hash='c' * 64)
        hold_refund = freeze_credits(self.account, purchased['id'], 'br20-freeze-refund', '7')
        resolve_credit_freeze(self.account, hold_refund['id'], 'refunded', evidence_hash='d' * 64)

        workflow, _ = StoreWorkflow.objects.get_or_create(
            slug='content-review', defaults={'name_zh': '内容审核', 'name_en': 'Content review', 'status': 'listed'},
        )
        quote = StoreQuote.objects.create(
            code='QBR20TEST', account=self.account, workflow=workflow, source='app',
            category='吸奶器', units=2, unit_price=10, list_max=20, max_credits=20,
            expires_at=now + timedelta(days=1),
        )
        run = StoreRun.objects.create(
            number='RBR20001', account=self.account, workflow=workflow, quote=quote, source='app',
            started_by=self.user, state='delivered', category='吸奶器', unit_price=10, units=2,
            reservation_id=task_settle['id'], reserved=10, charged=4, retain_until=now + timedelta(days=30),
        )
        legacy_quote = StoreQuote.objects.create(
            code='QBR20LEG', account=self.account, workflow=workflow, source='app',
            category='吸奶器', units=1, unit_price=10, list_max=10, max_credits=10,
            expires_at=now + timedelta(days=1),
        )
        legacy_run = StoreRun.objects.create(
            number='RBR20002', account=self.account, workflow=workflow, quote=legacy_quote, source='app',
            started_by=self.user, state='delivered', category='吸奶器', unit_price=10, units=1,
            reservation_id=task_release['id'], reserved=6, charged=0, retain_until=now + timedelta(days=30),
        )
        StoreAppeal.objects.create(
            number='ABR20LEG', run=legacy_run, account=self.account, created_by=self.user,
            units=['1'], item='legal', reason='legacy', state='decided', refund_credits=3,
        )
        grant_credits(
            self.account, 'purchased', 'store-appeal:ABR20NEW', '8', now + timedelta(days=365),
            event_key='appeal_refund:ABR20NEW:RBR20001',
        )
        grant_credits(
            self.account, 'purchased', 'store-appeal:ABR20LEG', '3', now + timedelta(days=365),
        )

        billing = self.get('/api/desktop/billing').json()
        self.assertEqual(billing['credits']['refunded'], '18')
        # 100 (sub) + 50 (purchased) - 4 (settled) - 7 (cash refund) + 8 (appeal) + 3 (legacy appeal) = 150
        self.assertEqual(billing['credits']['available'], '150')

        CreditEntry.objects.create(batch=self.batch, kind='bogus', quantity='1', event_key='unknown:1')
        with CaptureQueriesContext(connection) as queries:
            response = self.get('/api/desktop/usage')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(all(
            not query['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE')) for query in queries
        ))
        by_category = {}
        for row in response.json()['items']:
            by_category.setdefault((row['entry_category'], row['appeal_number'], row['run_number']), []).append(row)

        def one(entry_category, appeal_number=None, run_number=None):
            rows = by_category[(entry_category, appeal_number, run_number)]
            self.assertEqual(len(rows), 1)
            return rows[0]

        appeal_new = one('appeal_refund', 'ABR20NEW', 'RBR20001')
        self.assertEqual((appeal_new['ledger_category'], appeal_new['reference_type']), ('refund', 'appeal_refund'))
        appeal_leg = one('appeal_refund', 'ABR20LEG', 'RBR20002')
        self.assertEqual((appeal_leg['ledger_category'], appeal_leg['reference_type']), ('refund', 'appeal_refund'))
        cash_refund = one('credit_refund')
        self.assertEqual((cash_refund['ledger_category'], cash_refund['reference_type']), ('refund', 'credit_refund'))
        res_unfreeze = one('reservation_unfreeze', None, 'RBR20002')
        self.assertEqual((res_unfreeze['ledger_category'], res_unfreeze['reference_type']), ('unfreeze', 'reservation_unfreeze'))
        cred_unfreeze = one('credit_unfreeze')
        self.assertEqual((cred_unfreeze['ledger_category'], cred_unfreeze['reference_type']), ('unfreeze', 'credit_unfreeze'))
        run_reserve = one('run_reserve', None, 'RBR20001')
        self.assertEqual((run_reserve['ledger_category'], run_reserve['reference_type']), ('reserve', 'store_run'))
        run_charge = one('run_charge', None, 'RBR20001')
        self.assertEqual((run_charge['ledger_category'], run_charge['reference_type']), ('charge', 'store_run'))
        cred_freeze_rows = by_category[('credit_freeze', None, None)]
        self.assertEqual(len(cred_freeze_rows), 2)
        self.assertTrue(all(r['ledger_category'] == 'reserve' and r['reference_type'] == 'credit_freeze' for r in cred_freeze_rows))
        purchased_grant = one('purchased_grant')
        self.assertEqual((purchased_grant['ledger_category'], purchased_grant['reference_type']), ('grant', 'grant'))
        unknown = one('unknown')
        self.assertEqual((unknown['ledger_category'], unknown['reference_type']), ('unknown', None))

    def test_subscriptions_are_scoped(self):
        body = self.get('/api/desktop/subscriptions').json()
        self.assertEqual([item['id'] for item in body['items']], [str(self.subscription.pk)])

    def test_account_parameter_cannot_select_another_ledger(self):
        response = self.get(f'/api/desktop/orders?account_id={self.other_account.pk}')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'desktop-request-invalid')

    def test_unprovisioned_identity_is_named(self):
        response = self.get('/api/desktop/billing', subject='subject-c')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 'desktop-account-not-provisioned')

    def test_bearer_is_required_and_method_is_get_only(self):
        self.assertEqual(self.client.get('/api/desktop/billing').status_code, 401)
        response = self.client.post('/api/desktop/billing', HTTP_AUTHORIZATION=f'Bearer {self.token()}')
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()['code'], 'desktop-method-not-allowed')
