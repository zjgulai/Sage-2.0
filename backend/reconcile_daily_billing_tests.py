"""Tests for read-only reconcile_daily_billing CLI command."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
import json
from pathlib import Path
import uuid
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .commerce.billing import _persist_confirmed_payment, create_order, create_quote, fulfill_paid_order
from .commerce.models import Order, ProductVersion, Subscription
from .models import BillingAccount, Membership

OFFICIAL_PRODUCTS = str(Path(__file__).resolve().parents[1] / 'backend/commerce/fixtures/billing_products_2026_12.json')
BEIJING_TZ = ZoneInfo('Asia/Shanghai')
CHANNELS = {
    'alipay': {
        'enabled': True, 'currency': 'CNY', 'merchant_entity': 'test-merchant-ali',
        'regions': ['CN'], 'capabilities': ['one_time', 'term_monthly', 'term_annual'],
    },
    'wechat': {
        'enabled': True, 'currency': 'CNY', 'merchant_entity': 'test-merchant-wx',
        'regions': ['CN'], 'capabilities': ['one_time', 'term_monthly', 'term_annual'],
    },
}
ALL_PROBES = (
    'ORPHAN_ORDER_NO_ACCEPTED_FACT',
    'ORPHAN_FACT_ORDER_NOT_FULFILLED',
    'ABNORMAL_PAYMENT_FACT_REVIEW',
    'UNRECONCILED_PAYMENT_ATTEMPT',
    'CREDITS_ORDER_ENTITLEMENT_MISMATCH',
    'SUBSCRIPTION_ORDER_ENTITLEMENT_MISMATCH',
    'CREDIT_LEDGER_NON_CONSERVATION',
    'REFUNDED_SERVICE_ENTITLEMENT_LEAK',
    'REFUNDED_CREDIT_PACK_LEDGER_MISMATCH',
    'RESERVATION_LEDGER_MISMATCH',
    'STALE_OPEN_RESERVATION',
    'STORE_RUN_RESERVATION_MISMATCH',
)


def _run_daily(*args: str) -> tuple[dict, CommandError | None]:
    out = StringIO()
    err = None
    try:
        call_command('reconcile_daily_billing', *args, stdout=out)
    except CommandError as exc:
        err = exc
    raw = out.getvalue().strip()
    return (json.loads(raw) if raw else {}), err


def _today_paid_at() -> datetime:
    now = timezone.now()
    today_bj = now.astimezone(BEIJING_TZ).date()
    day_start = datetime(today_bj.year, today_bj.month, today_bj.day, tzinfo=BEIJING_TZ).astimezone(dt_timezone.utc)
    return max(day_start, now - timedelta(seconds=2))


class ReconcileDailyBillingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('import_billing_products', OFFICIAL_PRODUCTS, '--apply', stdout=StringIO())
        um = get_user_model()
        cls.operator = um.objects.create_user(username='rdb_op', email='rdb_op@example.test', is_staff=True)

    def _create_personal_account(self, tag: str):
        user = get_user_model().objects.create_user(username=f'rdb_u_{tag}', email=f'rdb_{tag}@example.test')
        account = BillingAccount.objects.create(kind='personal', name=f'Personal {tag}', personal_owner=user)
        Membership.objects.create(account=account, user=user, role='owner', is_active=True)
        return user, account

    def _create_order(self, account: BillingAccount, user, code: str, version: int, channel: str) -> Order:
        now = timezone.now()
        product = ProductVersion.objects.get(code=code, version=version)
        if product.state != 'published':
            product.state, product.effective_at = 'published', now - timedelta(hours=1)
            product.save(update_fields=['state', 'effective_at'])
        with override_settings(
            BILLING_SALES_ENABLED=True, BILLING_CREDITS_PURCHASE_ENABLED=True, BILLING_APPROVED_CHANNELS=CHANNELS,
        ):
            quote = create_quote(account, user, product.pk, 1, now + timedelta(minutes=30), channel=channel, buyer_region='CN')
            order_dict = create_order(
                account, user, {'quote_id': quote['id'], 'agreement_acceptance': product.terms_version}, f'ord-{uuid.uuid4().hex}',
            )
        return Order.objects.get(pk=order_dict['id'])

    def _purchase_and_fulfill(self, account: BillingAccount, user, code: str, version: int, channel: str) -> Order:
        order = self._create_order(account, user, code, version, channel)
        _persist_confirmed_payment(
            account, order.pk, channel=channel, merchant_reference=CHANNELS[channel]['merchant_entity'],
            transaction_reference=f'tx-{uuid.uuid4().hex}', amount_minor=order.amount_minor,
            currency='CNY', paid_at=_today_paid_at(), evidence_hash='a' * 64,
        )
        fulfill_paid_order(account, order.pk)
        order.refresh_from_db()
        return order

    def test_clean_empty_ledger_and_invalid_date(self):
        data, err = _run_daily('--json')
        self.assertIsNone(err)
        self.assertTrue(data['ok'])
        self.assertTrue(data['daily_balanced'])
        self.assertEqual(data['timezone'], 'Asia/Shanghai')
        self.assertEqual(set(data['probes'].keys()), set(ALL_PROBES))
        self.assertTrue(all(v == 0 for v in data['probes'].values()))
        self.assertEqual(data['part_a']['orders']['paid_order_count'], 0)
        self.assertEqual(data['part_a']['payments_and_refunds']['net_cash_flow_minor'], 0)

        with self.assertRaisesMessage(CommandError, 'INVALID_DATE: expected YYYY-MM-DD'):
            call_command('reconcile_daily_billing', '--date', '2026-02-30', stdout=StringIO())

    def test_daily_orders_alipay_and_wechat_balance(self):
        buyer, acc = self._create_personal_account('day')
        pro_order = self._purchase_and_fulfill(acc, buyer, 'pro', 1, 'alipay')
        pack_order = self._purchase_and_fulfill(acc, buyer, 'credits_pack_1k', 1, 'wechat')

        data, err = _run_daily('--json')
        self.assertIsNone(err)
        self.assertTrue(data['ok'])
        self.assertTrue(data['daily_balanced'])
        self.assertTrue(all(v == 0 for v in data['probes'].values()))

        total_minor = pro_order.amount_minor + pack_order.amount_minor
        orders = data['part_a']['orders']
        pay = data['part_a']['payments_and_refunds']
        ent = data['part_a']['entitlements']
        self.assertEqual((orders['paid_order_count'], orders['fulfilled_order_count']), (2, 2))
        self.assertEqual((orders['paid_order_amount_minor'], orders['fulfilled_order_amount_minor']), (total_minor, total_minor))
        self.assertEqual((pay['accepted_fact_count'], pay['accepted_fact_amount_minor']), (2, total_minor))
        self.assertEqual(pay['by_channel']['alipay'], {'count': 1, 'amount_minor': pro_order.amount_minor})
        self.assertEqual(pay['by_channel']['wechat'], {'count': 1, 'amount_minor': pack_order.amount_minor})
        self.assertEqual(pay['by_channel']['other'], {'count': 0, 'amount_minor': 0})
        self.assertEqual((pay['total_refunded_minor'], pay['net_cash_flow_minor']), (0, total_minor))
        self.assertEqual((ent['new_subscription_period_count'], ent['credit_grant_count'], ent['entitlement_mismatch_count']), (1, 2, 0))
        self.assertEqual(ent['credit_grant_quantity'], '3000')

    def test_manual_refunds_on_pro_and_credits_pack_stay_balanced(self):
        buyer, acc = self._create_personal_account('ref')
        pro_order = self._purchase_and_fulfill(acc, buyer, 'pro', 1, 'alipay')
        pack_order = self._purchase_and_fulfill(acc, buyer, 'credits_pack_1k', 1, 'wechat')

        call_command(
            'reconcile_manual_refund', '--order', str(pro_order.pk),
            '--provider-refund-ref', 'ALI-RDB-PRO-1', '--operator', self.operator.username, '--apply', stdout=StringIO(),
        )
        call_command(
            'reconcile_manual_refund', '--order', str(pack_order.pk),
            '--provider-refund-ref', 'WX-RDB-PACK-1', '--operator', self.operator.username, '--apply', stdout=StringIO(),
        )

        data, err = _run_daily('--json')
        self.assertIsNone(err)
        self.assertTrue(data['ok'])
        self.assertTrue(data['daily_balanced'])
        self.assertTrue(all(v == 0 for v in data['probes'].values()))

        total_minor = pro_order.amount_minor + pack_order.amount_minor
        pay = data['part_a']['payments_and_refunds']
        ent = data['part_a']['entitlements']
        self.assertEqual((pay['service_refund_count'], pay['service_refund_amount_minor']), (1, pro_order.amount_minor))
        self.assertEqual((pay['credit_refund_count'], pay['credit_refund_amount_minor']), (1, pack_order.amount_minor))
        self.assertEqual((pay['total_refunded_minor'], pay['net_cash_flow_minor']), (total_minor, 0))
        self.assertEqual((ent['credit_refund_count'], ent['credit_refund_quantity']), (2, '3000'))

    def test_anomaly_orphan_fulfilled_order_raises_nonzero(self):
        buyer, acc = self._create_personal_account('orphan')
        order = self._create_order(acc, buyer, 'credits_pack_1k', 1, 'alipay')
        Order.objects.filter(pk=order.pk).update(status='fulfilled', paid_at=_today_paid_at())

        data, err = _run_daily('--json')
        self.assertIsInstance(err, CommandError)
        self.assertEqual(getattr(err, 'returncode', 1), 1)
        self.assertFalse(data['ok'])
        self.assertFalse(data['daily_balanced'])
        self.assertEqual(data['probes']['ORPHAN_ORDER_NO_ACCEPTED_FACT'], 1)
        self.assertIn(str(order.pk), data['probe_samples']['ORPHAN_ORDER_NO_ACCEPTED_FACT'])

    def test_anomaly_refunded_service_entitlement_leak_raises_nonzero(self):
        buyer, acc = self._create_personal_account('leak')
        pro_order = self._purchase_and_fulfill(acc, buyer, 'pro', 1, 'alipay')
        call_command(
            'reconcile_manual_refund', '--order', str(pro_order.pk),
            '--provider-refund-ref', 'ALI-RDB-LEAK-1', '--operator', self.operator.username, '--apply', stdout=StringIO(),
        )
        sub = Subscription.objects.get(initial_order=pro_order)
        Subscription.objects.filter(pk=sub.pk).update(refund_cutoff_at=None)

        data, err = _run_daily('--json')
        self.assertIsInstance(err, CommandError)
        self.assertEqual(getattr(err, 'returncode', 1), 1)
        self.assertFalse(data['ok'])
        self.assertEqual(data['probes']['REFUNDED_SERVICE_ENTITLEMENT_LEAK'], 1)
