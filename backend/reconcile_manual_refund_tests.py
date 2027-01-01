"""Tests for reconcile_manual_refund CLI command and instant tier downgrade."""
from __future__ import annotations

from datetime import timedelta
from io import StringIO
import json
import os
from pathlib import Path
from unittest import mock
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth
from .commerce.billing import (
    _persist_confirmed_payment, check_billing_integrity, create_order, create_quote,
    credits_summary, fulfill_paid_order, reserve_credits, settle_credits,
)
from .commerce.models import CreditRefund, Order, ProductVersion, ServiceRefund, ServiceRefundReceipt, Subscription
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import AuditEvent, BillingAccount, ExternalIdentity, Membership
from .store_skill_tier_policy import project_skill_tier_metadata, resolve_account_highest_plan_tier
from .store_v2_registry import ASSET_REGISTRY
from .store_v2_skill_packs_tests import SAMPLE_SCOPE, _run_batch_cmd
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key

OFFICIAL_PRODUCTS = str(Path(__file__).resolve().parents[1] / 'backend/commerce/fixtures/billing_products_2026_12.json')
PRO_SKILL_SLUG = 'ai-shopping-assistant-intent-fit'
CHANNELS = {
    'alipay': {
        'enabled': True, 'currency': 'CNY', 'merchant_entity': 'test-merchant',
        'regions': ['CN'], 'capabilities': ['one_time', 'term_monthly', 'term_annual'],
    },
}


def _run_reconcile(*args: str) -> dict:
    out = StringIO()
    call_command('reconcile_manual_refund', *args, stdout=out)
    return json.loads(out.getvalue())


def _unlocked_skill_count(account: BillingAccount) -> int:
    tier = resolve_account_highest_plan_tier(account)
    return sum(
        1 for entry in ASSET_REGISTRY
        if entry.get('asset_kind') == 'skill' and entry.get('static_supply_state') != 'explicit_gap'
        and project_skill_tier_metadata(entry, account, resolved_tier=tier).get('tier_unlocked', True)
    )


class ReconcileManualRefundTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        call_command('import_billing_products', OFFICIAL_PRODUCTS, '--apply', stdout=StringIO())
        um = get_user_model()
        cls.operator = um.objects.create_user(username='rmr_op', email='rmr_op@example.test', is_staff=True)
        cls.non_staff = um.objects.create_user(username='rmr_buyer', email='rmr_buyer@example.test')
        cls.inactive_staff = um.objects.create_user(username='rmr_dead', email='rmr_dead@example.test', is_staff=True, is_active=False)
        cls.staff_a = um.objects.create_user(username='rmr_sub', email='rmr_sub@example.test', is_staff=True)
        cls.staff_b = um.objects.create_user(username='rmr_ver', email='rmr_ver@example.test', is_staff=True)
        cls.staff_c = um.objects.create_user(username='rmr_dec', email='rmr_dec@example.test', is_staff=True)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-rmr', 'RS256')]
        patch_jwks = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        patch_jwks.start()
        self.addCleanup(patch_jwks.stop)
        patch_env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        patch_env.start()
        self.addCleanup(patch_env.stop)

    def _create_personal_account(self, tag: str):
        user = get_user_model().objects.create_user(username=f'rmr_u_{tag}', email=f'rmr_{tag}@example.test')
        sub = f'rmr-sub-{tag}'
        ExternalIdentity.objects.create(issuer=ISSUER, subject=sub, user=user)
        account = BillingAccount.objects.create(kind='personal', name=f'Personal {tag}', personal_owner=user)
        Membership.objects.create(account=account, user=user, role='owner', is_active=True)
        return user, account, sub

    def _purchase_and_fulfill(self, account: BillingAccount, user, code: str, version: int) -> Order:
        now = timezone.now()
        product = ProductVersion.objects.get(code=code, version=version)
        if product.state != 'published':
            product.state, product.effective_at = 'published', now - timedelta(hours=1)
            product.save(update_fields=['state', 'effective_at'])
        with override_settings(
            BILLING_SALES_ENABLED=True, BILLING_CREDITS_PURCHASE_ENABLED=True, BILLING_APPROVED_CHANNELS=CHANNELS
        ):
            quote = create_quote(account, user, product.pk, 1, now + timedelta(minutes=30), channel='alipay', buyer_region='CN')
            order_dict = create_order(
                account, user, {'quote_id': quote['id'], 'agreement_acceptance': product.terms_version}, f'ord-{uuid.uuid4().hex}'
            )
        order = Order.objects.get(pk=order_dict['id'])
        _persist_confirmed_payment(
            account, order.pk, channel='alipay', merchant_reference='test-merchant',
            transaction_reference=f'tx-{uuid.uuid4().hex}', amount_minor=order.amount_minor,
            currency='CNY', paid_at=now - timedelta(minutes=2), evidence_hash='a' * 64,
        )
        fulfill_paid_order(account, order.pk)
        order.refresh_from_db()
        return order

    def _web_client(self, user, account: BillingAccount) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(user)
        sess = web.session
        sess['active_account_id'] = str(account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

    def _desktop_headers(self, sub: str, account: BillingAccount) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        token = sign({
            'iss': ISSUER, 'aud': [AUDIENCE], 'sub': sub, 'client_id': CLIENT_ID,
            'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10,
        }, self.rsa_key, 'rsa-rmr')
        return {'HTTP_AUTHORIZATION': f'Bearer {token}', 'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

    def test_operator_gate_and_dry_run_writes_zero_rows(self):
        buyer, acc, _ = self._create_personal_account('dry')
        order = self._purchase_and_fulfill(acc, buyer, 'credits_pack_1k', 1)
        for bad_op in (self.non_staff.username, str(self.inactive_staff.pk), 'missing_user'):
            with self.assertRaisesMessage(CommandError, 'OPERATOR_NOT_STAFF'):
                _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'RF-BAD-1', '--operator', bad_op)
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            buyer.is_staff = True
            buyer.save(update_fields=['is_staff'])
            _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'RF-SOD-1', '--operator', str(buyer.pk))
        dry = _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'RF-DRY-1', '--operator', self.operator.username)
        self.assertEqual((dry['mode'], dry['applied'], dry['integrity_findings_count']), ('dry_run', False, 0))
        self.assertEqual((CreditRefund.objects.count(), ServiceRefund.objects.count()), (0, 0))
        self.assertEqual(AuditEvent.objects.filter(action__startswith='billing.manual_refund.').count(), 0)

    def test_credit_pack_reconciliation_and_idempotency(self):
        buyer, acc, _ = self._create_personal_account('cred')
        order = self._purchase_and_fulfill(acc, buyer, 'credits_pack_1k', 1)
        self.assertEqual(credits_summary(acc)['available'], '1000')
        first = _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-CRED-1', '--operator', str(self.operator.pk), '--apply')
        self.assertEqual((first['applied'], first['idempotent_noop'], first['kind'], first['amount_minor']), (True, False, 'credits', 11900))
        refund = CreditRefund.objects.get(pk=first['refund_id'])
        self.assertEqual((refund.state, credits_summary(acc)['available']), ('refunded', '0'))
        self.assertEqual(check_billing_integrity(acc)['findings'], [])
        self.assertTrue(AuditEvent.objects.filter(action='billing.manual_refund.reconciled', request_id=refund.pk).exists())
        second = _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-CRED-1', '--operator', self.operator.username, '--apply')
        self.assertEqual((second['idempotent_noop'], second['refund_id']), (True, first['refund_id']))
        with self.assertRaisesMessage(CommandError, 'ORDER_ALREADY_REFUNDED'):
            _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-CRED-OTHER', '--operator', self.operator.username, '--apply')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_pro_subscription_refund_downgrades_tier_and_blocks_access_plan_and_artifact(self):
        admit = _run_batch_cmd(
            '--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk),
            '--decider-id', str(self.staff_c.pk), '--slugs', PRO_SKILL_SLUG, '--confirm',
        )
        self.assertTrue(admit['ok'])
        buyer, acc, sub = self._create_personal_account('pro')
        order = self._purchase_and_fulfill(acc, buyer, 'pro', 1)
        self.assertEqual((resolve_account_highest_plan_tier(acc), _unlocked_skill_count(acc)), ('pro', 240))

        web, hdrs = self._web_client(buyer, acc)
        payload = json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [PRO_SKILL_SLUG]})
        ok_resp = web.post('/api/store/v1/access-plans', data=payload, content_type='application/json', **hdrs)
        self.assertEqual(ok_resp.status_code, 201, ok_resp.content)
        plan_code = ok_resp.json()['access_plan']['plan_code']

        res = _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-PRO-1', '--operator', self.operator.username, '--apply')
        self.assertEqual((res['applied'], res['idempotent_noop'], res['resolved_plan_tier'], res['integrity_findings_count']), (True, False, 'free', 0))
        self.assertEqual((resolve_account_highest_plan_tier(acc), _unlocked_skill_count(acc)), ('free', 24))
        denied_plan = web.post('/api/store/v1/access-plans', data=payload, content_type='application/json', **hdrs)
        self.assertEqual((denied_plan.status_code, denied_plan.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'))
        denied_art = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{PRO_SKILL_SLUG}', **self._desktop_headers(sub, acc))
        self.assertEqual((denied_art.status_code, denied_art.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'))
        rerun = _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-PRO-1', '--operator', self.operator.username, '--apply')
        self.assertTrue(rerun['idempotent_noop'])

    def test_force_used_test_order_refunds_remaining_credits_and_audits(self):
        buyer, acc, _ = self._create_personal_account('force')
        order = self._purchase_and_fulfill(acc, buyer, 'pro', 1)
        hold = reserve_credits(acc, 'task-used-250', '250')
        settle_credits(acc, hold['id'], '250')
        self.assertEqual((credits_summary(acc)['available'], credits_summary(acc)['consumed']), ('1750', '250'))

        with self.assertRaisesMessage(CommandError, 'SERVICE_REFUND_NOT_ELIGIBLE'):
            _run_reconcile('--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-FORCE-1', '--operator', self.operator.username, '--apply')
        res = _run_reconcile(
            '--order', str(order.pk), '--provider-refund-ref', 'ALI-RF-FORCE-1',
            '--operator', self.operator.username, '--force-used-test-order', '--apply',
        )
        self.assertEqual((res['applied'], res['resolved_plan_tier'], res['integrity_findings_count']), (True, 'free', 0))
        self.assertIsNotNone(Subscription.objects.get(initial_order=order).refund_cutoff_at)
        refund = ServiceRefund.objects.get(pk=res['refund_id'])
        self.assertEqual(refund.status, 'refunded')
        self.assertTrue(ServiceRefundReceipt.objects.filter(refund=refund, outcome='refunded', provider_reference='ALI-RF-FORCE-1').exists())
        summary = credits_summary(acc)
        self.assertEqual((summary['available'], summary['consumed'], summary['refunded']), ('0', '250', '1750'))
        self.assertEqual((check_billing_integrity(acc)['findings'], resolve_account_highest_plan_tier(acc)), ([], 'free'))
        self.assertTrue(AuditEvent.objects.filter(action='billing.manual_refund.force_test_reconciled', request_id=refund.pk).exists())
