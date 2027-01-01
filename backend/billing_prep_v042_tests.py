"""Regression tests for Wave Billing-0 prep hardening (v0.4.2)."""
from __future__ import annotations

from datetime import timedelta
from io import StringIO
import json
import os
from pathlib import Path
import stat
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from backend.billing import load_catalog
from backend.commerce.billing import (
    VERIFY_SMOKE_SKU_CODE,
    create_order,
    create_quote,
    purchase_catalog,
    purchase_quote_detail,
    purchase_terms,
)
from backend.commerce.models import (
    CreditBatch,
    CreditFreeze,
    CreditRefund,
    Order,
    PaymentFact,
    ProductVersion,
    Quote,
    ServiceRefund,
    Subscription,
)
from backend.commerce.refunds import approve_credit_refund, approve_service_refund
from backend.commerce.tests import fixture_account
from backend.models import AuditEvent, Membership, StoreAppeal, StoreQuote, StoreRun, StoreRunUnit, StoreWorkflow

ROOT = Path(__file__).resolve().parents[1]
SMOKE_1C_PRODUCT = ROOT / 'backend' / 'commerce' / 'fixtures' / 'billing_smoke_verify_1c.json'
OFFICIAL_PRODUCTS = ROOT / 'backend' / 'commerce' / 'fixtures' / 'billing_products_2026_12.json'

TERMS_FIXTURE = {
    'purchase-2026-12': {
        'approved': True,
        'zh': {'title': '购买条款', 'paragraphs': ['仅用于本地测试验证。']},
        'en': {'title': 'Purchase Terms', 'paragraphs': ['Local test verification only.']},
    }
}

CHANNELS_FIXTURE = {
    'alipay': {
        'enabled': True,
        'currency': 'CNY',
        'merchant_entity': 'test-merchant',
        'regions': ['CN'],
        'capabilities': ['one_time', 'term_monthly', 'term_annual'],
    },
    'wechat': {
        'enabled': True,
        'currency': 'CNY',
        'merchant_entity': 'test-merchant',
        'regions': ['CN'],
        'capabilities': ['one_time', 'term_monthly', 'term_annual'],
    },
}


class PublicCatalogGateTests(TestCase):
    def test_public_checkout_flag_defaults_false_and_catalog_fails_closed(self):
        self.assertIs(settings.SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED, False)
        self.assertIs(settings.BILLING_PUBLIC_CHECKOUT_ENABLED, False)
        data = load_catalog()
        self.assertFalse(data['checkout_enabled'])
        self.assertEqual(
            data['blockers'],
            ['AUTH_NOT_CONNECTED', 'ENTITLEMENTS_NOT_CONFIGURED', 'CHANNEL_NOT_CONNECTED'],
        )
        self.assertTrue(all(not plan['purchasable'] for plan in data['plans']))
        self.assertTrue(all(not pack['purchasable'] for pack in data['credit_packs']))
        self.assertTrue(all(not ch['enabled'] and not any(ch['capabilities'].values()) for ch in data['channels']))

        resp = self.client.get('/api/billing/catalog')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertFalse(body['checkout_enabled'])
        self.assertNotIn('AUTH_NOT_CONNECTED', body['blockers'])

    def test_public_catalog_true_without_credentials_still_fails_closed(self):
        with override_settings(
            SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED=True,
            BILLING_SALES_ENABLED=True,
            BILLING_APPROVED_CHANNELS=CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=TERMS_FIXTURE,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_ALIPAY_LIVE_ENABLED=False,
            BILLING_ALIPAY_LIVE={},
            BILLING_ALIPAY_SANDBOX={},
            BILLING_WECHAT_LIVE_ENABLED=False,
            BILLING_WECHAT_NATIVE={},
        ):
            data = load_catalog()
            self.assertFalse(data['checkout_enabled'])
            self.assertTrue(all(not plan['purchasable'] for plan in data['plans']))
            self.assertTrue(all(not pack['purchasable'] for pack in data['credit_packs']))

    def test_public_catalog_opens_when_gate_sales_and_channel_creds_ready(self):
        call_command('import_billing_products', str(OFFICIAL_PRODUCTS), '--apply', stdout=StringIO())
        call_command('import_billing_products', str(SMOKE_1C_PRODUCT), '--apply', stdout=StringIO())
        with override_settings(
            ENVIRONMENT='test',
            SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED=True,
            BILLING_SALES_ENABLED=True,
            BILLING_APPROVED_CHANNELS=CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=TERMS_FIXTURE,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_ALIPAY_SANDBOX={'app_id': 'sandbox-app-1'},
            BILLING_WECHAT_NATIVE={},
        ):
            call_command('publish_billing_products', 'pro:1', 'credits_pack_1k:1', '--apply', stdout=StringIO())
            data = self.client.get('/api/billing/catalog').json()
            self.assertTrue(data['checkout_enabled'])
            self.assertEqual(data['blockers'], [])
            plans = {p['code']: p for p in data['plans']}
            packs = {p['code']: p for p in data['credit_packs']}
            channels = {c['code']: c for c in data['channels']}
            self.assertFalse(plans['trial']['purchasable'])
            self.assertFalse(plans['enterprise']['purchasable'])
            self.assertTrue(plans['pro']['purchasable'])
            self.assertFalse(plans['ultra']['purchasable'])
            self.assertTrue(packs['credits_pack_1k']['purchasable'])
            self.assertFalse(packs['credits_pack_5k']['purchasable'])
            self.assertTrue(channels['alipay']['enabled'])
            self.assertFalse(channels['alipay']['recurring'])
            self.assertTrue(channels['alipay']['capabilities']['one_time'])
            self.assertTrue(channels['alipay']['capabilities']['monthly'])
            self.assertTrue(channels['alipay']['capabilities']['annual'])
            self.assertFalse(channels['alipay']['capabilities']['auto_topup'])
            self.assertFalse(channels['wechat']['enabled'])

        # Production mode requires live flags + egress proxy + live credentials.
        with override_settings(
            ENVIRONMENT='production',
            SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED=True,
            BILLING_SALES_ENABLED=True,
            BILLING_APPROVED_CHANNELS=CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=TERMS_FIXTURE,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_ALIPAY_SANDBOX={'app_id': 'sandbox-app-1'},
            BILLING_ALIPAY_LIVE_ENABLED=False,
            BILLING_ALIPAY_EGRESS_PROXY='',
            BILLING_ALIPAY_LIVE={},
            BILLING_WECHAT_NATIVE={'mch_id': 'dummy'},
            BILLING_WECHAT_LIVE_ENABLED=False,
            BILLING_WECHAT_EGRESS_PROXY='',
        ):
            prod_closed = load_catalog()
            self.assertFalse(prod_closed['checkout_enabled'])

        with override_settings(
            ENVIRONMENT='production',
            SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED=True,
            BILLING_SALES_ENABLED=True,
            BILLING_APPROVED_CHANNELS=CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=TERMS_FIXTURE,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_ALIPAY_LIVE_ENABLED=True,
            BILLING_ALIPAY_EGRESS_PROXY='http://egress:3128',
            BILLING_ALIPAY_LIVE={'app_id': 'live-app-1'},
            BILLING_WECHAT_LIVE_ENABLED=False,
            BILLING_WECHAT_EGRESS_PROXY='',
            BILLING_WECHAT_NATIVE={},
        ):
            prod_open = load_catalog()
            self.assertTrue(prod_open['checkout_enabled'])
            self.assertEqual(prod_open['blockers'], [])


class VerifySkuIsolationAndCliTests(TestCase):
    def setUp(self):
        self.staff_user, self.staff_account = fixture_account('staff-verify')
        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=['is_staff'])
        Membership.objects.create(user=self.staff_user, account=self.staff_account, role='owner')

        self.buyer_user, self.buyer_account = fixture_account('buyer-verify')
        Membership.objects.create(user=self.buyer_user, account=self.buyer_account, role='owner')

        call_command('import_billing_products', str(SMOKE_1C_PRODUCT), '--apply', stdout=StringIO())
        self.smoke_pv = ProductVersion.objects.get(code=VERIFY_SMOKE_SKU_CODE, version=1)

    def _login(self, user, account):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        session = client.get('/api/auth/session').json()
        client.defaults['HTTP_X_CSRFTOKEN'] = session['csrf_token']
        client.defaults['HTTP_X_BILLING_ACCOUNT'] = str(account.pk)
        return client

    def test_verify_sku_staff_isolation_across_catalog_quote_and_order(self):
        sales_cfg = dict(
            BILLING_SALES_ENABLED=True,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_APPROVED_CHANNELS=CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=TERMS_FIXTURE,
        )
        with override_settings(**sales_cfg):
            call_command('publish_billing_products', 'credits_verify_1c:1', '--apply', stdout=StringIO())
            terms = purchase_terms('purchase-2026-12')

            # Staff can see, quote, read, and order.
            staff_cat = purchase_catalog(self.staff_account, user=self.staff_user)
            self.assertEqual([i['code'] for i in staff_cat['items']], [VERIFY_SMOKE_SKU_CODE])
            staff_client = self._login(self.staff_user, self.staff_account)
            q_resp = staff_client.post(
                '/api/billing/purchase-quotes',
                json.dumps({
                    'product_id': str(self.smoke_pv.pk),
                    'seat_quantity': 1,
                    'channel': 'alipay',
                    'buyer_region': 'CN',
                }),
                content_type='application/json',
            )
            self.assertEqual(q_resp.status_code, 201, q_resp.content)
            quote_id = q_resp.json()['id']
            self.assertEqual(staff_client.get(f'/api/billing/purchase-quotes/{quote_id}').status_code, 200)

            # Non-staff buyer is completely isolated across all four surfaces.
            self.assertEqual(purchase_catalog(self.buyer_account, user=self.buyer_user)['items'], [])
            buyer_client = self._login(self.buyer_user, self.buyer_account)
            buyer_q = buyer_client.post(
                '/api/billing/purchase-quotes',
                json.dumps({
                    'product_id': str(self.smoke_pv.pk),
                    'seat_quantity': 1,
                    'channel': 'alipay',
                    'buyer_region': 'CN',
                }),
                content_type='application/json',
            )
            self.assertEqual(buyer_q.status_code, 404, buyer_q.content)
            with self.assertRaisesMessage(ValueError, 'NOT_FOUND'):
                create_quote(
                    self.buyer_account, self.buyer_user, self.smoke_pv.pk, 1,
                    timezone.now() + timedelta(minutes=10),
                    channel='alipay', buyer_region='CN', terms_digest=terms['digest'],
                )

            # Pre-existing quote (e.g. staff demoted before checkout) is blocked on detail and create_order.
            demote_quote = Quote.objects.create(
                account=self.buyer_account,
                product=self.smoke_pv,
                snapshot={
                    'product_id': str(self.smoke_pv.pk),
                    'code': self.smoke_pv.code,
                    'version': self.smoke_pv.version,
                    'kind': 'credits',
                    'audience': 'personal',
                    'billing_cycle': '',
                    'seat_quantity': 1,
                    'currency': 'CNY',
                    'unit_amount_minor': 1,
                    'amount_minor': 1,
                    'credits_quantity': '1',
                    'entitlements': self.smoke_pv.entitlements,
                    'entitlement_version': self.smoke_pv.entitlement_version,
                    'credit_rule_version': self.smoke_pv.credit_rule_version,
                    'terms_version': 'purchase-2026-12',
                    'channel': 'alipay',
                    'buyer_region': 'CN',
                    'merchant_entity': 'test-merchant',
                    'terms_document_digest': terms['digest'],
                },
                amount_minor=1,
                currency='CNY',
                expires_at=timezone.now() + timedelta(minutes=10),
            )
            with self.assertRaisesMessage(ValueError, 'NOT_FOUND'):
                purchase_quote_detail(self.buyer_account, demote_quote.pk, user=self.buyer_user)
            self.assertEqual(buyer_client.get(f'/api/billing/purchase-quotes/{demote_quote.pk}').status_code, 404)
            with self.assertRaisesMessage(ValueError, 'FORBIDDEN'):
                create_order(
                    self.buyer_account,
                    self.buyer_user,
                    {'quote_id': str(demote_quote.pk), 'agreement_acceptance': 'purchase-2026-12'},
                    'buyer-smoke-order-blocked',
                )

    def test_billing_verify_sku_cli_transitions_audit_and_rejects_non_staff(self):
        with tempfile.TemporaryDirectory(prefix='verify-sku-audit-') as tmp:
            audit_file = Path(tmp) / 'audit' / 'billing_verify_sku.jsonl'

            status_out = StringIO()
            call_command('billing_verify_sku', '--status', stdout=status_out)
            self.assertEqual(json.loads(status_out.getvalue())['state'], 'draft')

            # Reject unknown and non-staff operators.
            for bad_op in ('', 'missing-op', self.buyer_user.username):
                with self.assertRaisesMessage(CommandError, 'OPERATOR_NOT_STAFF'):
                    call_command(
                        'billing_verify_sku', '--publish',
                        '--operator', bad_op, '--audit-log', str(audit_file), stdout=StringIO(),
                    )
            self.assertFalse(audit_file.exists())

            # Dry-run makes no DB or audit-file mutations.
            dry_out = StringIO()
            call_command(
                'billing_verify_sku', '--publish', '--dry-run',
                '--operator', self.staff_user.username, '--reason', 'dry run check',
                '--audit-log', str(audit_file), stdout=dry_out,
            )
            dry_data = json.loads(dry_out.getvalue())
            self.assertTrue(dry_data['dry_run'])
            self.assertTrue(dry_data['changed'])
            self.smoke_pv.refresh_from_db()
            self.assertEqual(self.smoke_pv.state, 'draft')
            self.assertFalse(audit_file.exists())

            # Publish writes DB, AuditEvent, and 0600 JSONL inside 0700 dir.
            pub_out = StringIO()
            call_command(
                'billing_verify_sku', '--publish', '--confirm',
                '--operator', self.staff_user.username, '--reason', 'wave billing-0 smoke',
                '--audit-log', str(audit_file), stdout=pub_out,
            )
            pub_data = json.loads(pub_out.getvalue())
            self.assertEqual((pub_data['from_state'], pub_data['to_state'], pub_data['changed']), ('draft', 'published', True))
            self.smoke_pv.refresh_from_db()
            self.assertEqual(self.smoke_pv.state, 'published')
            self.assertIsNotNone(self.smoke_pv.effective_at)
            self.assertEqual(stat.S_IMODE(audit_file.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(audit_file.stat().st_mode), 0o600)
            self.assertEqual(AuditEvent.objects.filter(action='billing.verify_sku.published', actor=self.staff_user).count(), 1)

            # Retire transitions state to retired and appends second JSONL audit line.
            ret_out = StringIO()
            call_command(
                'billing_verify_sku', '--retire',
                '--operator', self.staff_user.username, '--reason', 'smoke done',
                '--audit-log', str(audit_file), stdout=ret_out,
            )
            ret_data = json.loads(ret_out.getvalue())
            self.assertEqual((ret_data['from_state'], ret_data['to_state'], ret_data['changed']), ('published', 'retired', True))
            self.smoke_pv.refresh_from_db()
            self.assertEqual(self.smoke_pv.state, 'retired')
            lines = [json.loads(line) for line in audit_file.read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertEqual([line['action'] for line in lines], ['billing.verify_sku.published', 'billing.verify_sku.retired'])
            self.assertTrue(all(line['staff_only'] is True for line in lines))
            self.assertEqual(AuditEvent.objects.filter(action='billing.verify_sku.retired', actor=self.staff_user).count(), 1)

            # Invariant violation fails closed.
            ProductVersion.objects.filter(pk=self.smoke_pv.pk).update(unit_amount_minor=2)
            with self.assertRaisesMessage(CommandError, 'VERIFY_SKU_INVARIANT_VIOLATION'):
                call_command('billing_verify_sku', '--status', stdout=StringIO())


class HardSoDAndAppealOperatorTests(TestCase):
    def setUp(self):
        self.requester = get_user_model().objects.create_user(username='sod-req', password='Fixture!82A')
        self.staff_creator, self.account = fixture_account('sod-staff-creator')
        self.staff_creator.is_staff = True
        self.staff_creator.save(update_fields=['is_staff'])
        self.staff_approver = get_user_model().objects.create_user(
            username='sod-staff-approver', password='Fixture!82A', is_staff=True
        )
        perms = Permission.objects.filter(
            content_type__app_label='commerce', codename__in=('change_servicerefund', 'change_creditrefund')
        )
        self.staff_creator.user_permissions.add(*perms)
        self.staff_approver.user_permissions.add(*perms)

    def test_refund_hard_sod_blocks_self_approval_and_allows_peer_staff(self):
        from backend.commerce.tests import fixture_product
        now = timezone.now()
        product = fixture_product()
        quote = Quote.objects.create(
            account=self.account, product=product, snapshot={}, amount_minor=500,
            currency='CNY', expires_at=now + timedelta(minutes=10),
        )
        order = Order.objects.create(
            account=self.account, created_by=self.staff_creator, quote=quote,
            idempotency_key='sod-v042-order', request_hash='a' * 64, snapshot={},
            amount_minor=500, currency='CNY', status='fulfilled', paid_at=now,
        )
        payment = PaymentFact.objects.create(
            order=order, channel='alipay', merchant_reference='test-merchant',
            transaction_reference='sod-v042-tx', amount_minor=500, currency='CNY',
            paid_at=now, evidence_hash='b' * 64, disposition='accepted',
        )
        sub = Subscription.objects.create(
            account=self.account, initial_order=order, original_anchor=now,
            billing_timezone='Asia/Shanghai', calendar_rule_version='next-midnight-v1',
            billing_cycle='annual', mandate={},
        )
        srv = ServiceRefund.objects.create(
            account=self.account, subscription=sub, created_by=self.staff_creator,
            request_key='sod-v042-srv', request_hash='c' * 64, status='review',
            amount_minor=500, allocations=[{'payment_id': str(payment.pk), 'amount_minor': 500}],
            pending_from=now,
        )
        batch = CreditBatch.objects.create(
            account=self.account, source='purchased', source_key='sod-v042-batch',
            initial_quantity='10', expires_at=now + timedelta(days=30),
        )
        freeze = CreditFreeze.objects.create(
            batch=batch, quantity='10', request_key='sod-v042-freeze', state='frozen',
        )
        cred = CreditRefund.objects.create(
            payment=payment, freeze=freeze, request_key='sod-v042-cred',
            amount_minor=200, review_evidence_hash='d' * 64, review_state='review', state='reserved',
        )
        with self.assertRaisesMessage(ValueError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            approve_service_refund(self.account, srv.pk, self.staff_creator, evidence_hash='e' * 64)
        with self.assertRaisesMessage(ValueError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            approve_credit_refund(self.account, cred.pk, self.staff_creator)

        # Even if another user created the order, recording credit_refund.requested blocks self-approval.
        other_quote = Quote.objects.create(
            account=self.account, product=product, snapshot={}, amount_minor=500,
            currency='CNY', expires_at=now + timedelta(minutes=10),
        )
        other_order = Order.objects.create(
            account=self.account, created_by=self.requester, quote=other_quote,
            idempotency_key='sod-v042-order-2', request_hash='f' * 64, snapshot={},
            amount_minor=500, currency='CNY', status='fulfilled', paid_at=now,
        )
        other_payment = PaymentFact.objects.create(
            order=other_order, channel='alipay', merchant_reference='test-merchant',
            transaction_reference='sod-v042-tx-2', amount_minor=500, currency='CNY',
            paid_at=now, evidence_hash='1' * 64, disposition='accepted',
        )
        other_freeze = CreditFreeze.objects.create(
            batch=batch, quantity='5', request_key='sod-v042-freeze-2', state='frozen',
        )
        other_cred = CreditRefund.objects.create(
            payment=other_payment, freeze=other_freeze, request_key='sod-v042-cred-2',
            amount_minor=100, review_evidence_hash='2' * 64, review_state='review', state='reserved',
        )
        AuditEvent.objects.create(
            actor=self.staff_approver, account=self.account,
            action='credit_refund.requested', request_id=other_cred.pk,
        )
        with self.assertRaisesMessage(ValueError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            approve_credit_refund(self.account, other_cred.pk, self.staff_approver)

        # Peer staff succeeds on srv and cred.
        self.assertEqual(
            approve_service_refund(self.account, srv.pk, self.staff_approver, evidence_hash='3' * 64)['status'],
            'approved',
        )
        self.assertEqual(
            approve_credit_refund(self.account, cred.pk, self.staff_approver)['status'],
            'approved',
        )

    def test_store_appeal_decide_enforces_staff_operator_and_sod(self):
        wf, _ = StoreWorkflow.objects.get_or_create(
            slug='content-review',
            defaults={'name_zh': '工业级内容审核', 'name_en': 'Industrial-grade content review'},
        )
        quote = StoreQuote.objects.create(
            code='QV042APP', account=self.account, workflow=wf, source='web',
            category='吸奶器', units=1, unit_price=10, list_max=10, max_credits=10,
            expires_at=timezone.now() + timedelta(days=1),
        )
        run = StoreRun.objects.create(
            number='RV042APP', account=self.account, workflow=wf, quote=quote,
            source='web', started_by=self.staff_creator, state='delivered', category='吸奶器',
            unit_price=10, units=1, reserved=10, charged=10, billable_units=1,
            retain_until=timezone.now() + timedelta(days=30),
        )
        StoreRunUnit.objects.create(run=run, position=1, filename='a.png', state='reviewed', billable=True)
        appeal = StoreAppeal.objects.create(
            number='AV042APP', account=self.account, run=run, created_by=self.staff_creator,
            units=['1'], reason='test appeal', state='open',
        )
        for bad in ('unknown-staff', self.requester.username):
            with self.assertRaisesMessage(CommandError, 'OPERATOR_NOT_STAFF'):
                call_command(
                    'store_appeal_decide', appeal.number, '--rejected', '1',
                    '--reason', 'nope', '--operator', bad, '--confirm', stdout=StringIO(),
                )
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'store_appeal_decide', appeal.number, '--rejected', '1',
                '--reason', 'self decide', '--operator', self.staff_creator.username,
                '--confirm', stdout=StringIO(),
            )
        out = StringIO()
        call_command(
            'store_appeal_decide', appeal.number, '--rejected', '1',
            '--reason', 'reviewed by peer staff', '--operator', self.staff_approver.username,
            '--confirm', stdout=out,
        )
        self.assertEqual(json.loads(out.getvalue())['appeal'], appeal.number)
        appeal.refresh_from_db()
        self.assertEqual(appeal.state, 'decided')
        self.assertEqual(appeal.decided_by, self.staff_approver.username)
