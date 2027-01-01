"""Verification suite for 2026-12 official pricing catalog, purchase-2026-12 terms,
annual 12-month staggered credit grants (anti-12x-inflation red line), annual refund
assessment, and the Two-Step ¥0.01 smoke gate -> full catalog cutover."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from backend.billing_sales_config import load_billing_sales
from backend.commerce.billing import (
    create_order,
    create_quote,
    credit_refund_assessment,
    purchase_catalog,
    purchase_terms,
    record_confirmed_payment,
)
from backend.commerce.models import CreditBatch, Order, ProductVersion, Subscription
from backend.commerce.refunds import service_refund_assessment
from backend.commerce.subscriptions import _boundary, activate_subscription, grant_due_credits
from backend.commerce.tests import fixture_account
from backend.models import BillingAccount, Membership

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOUL_CONTRACTS_DIR = ROOT.parent / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_SOUL_CONTRACTS_DIR))
SOUL_COMMERCIAL_CATALOG = CONTRACTS_DIR / 'registries' / 'sage-commercial-catalog-purchase-2026-12.v1.json'
OFFICIAL_PRODUCTS = ROOT / 'backend' / 'commerce' / 'fixtures' / 'billing_products_2026_12.json'
SMOKE_1C_PRODUCT = ROOT / 'backend' / 'commerce' / 'fixtures' / 'billing_smoke_verify_1c.json'
REQUIRE_CONTRACTS = (
    os.environ.get('CI', '').lower() == 'true'
    or os.environ.get('SAGE_REQUIRE_CONTRACTS') == '1'
)


class BillingLaunch202612Tests(TransactionTestCase):
    def _load_soul_commercial_catalog(self) -> dict:
        if not SOUL_COMMERCIAL_CATALOG.is_file():
            if REQUIRE_CONTRACTS:
                raise AssertionError(
                    f'SOUL_CONTRACTS_REQUIRED_IN_CI: missing {SOUL_COMMERCIAL_CATALOG}'
                )
            self.skipTest(f'Soul commercial catalog not found at {SOUL_COMMERCIAL_CATALOG}')
        return json.loads(SOUL_COMMERCIAL_CATALOG.read_text(encoding='utf-8'))

    def _load_sales_settings(self) -> dict:
        catalog = self._load_soul_commercial_catalog()
        runtime_template = catalog['sales_runtime_template']
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', delete=False) as tmp:
            tmp_path = Path(tmp.name)
            json.dump(runtime_template, tmp, ensure_ascii=False)
        try:
            os.chmod(tmp_path, 0o400)
            loaded = load_billing_sales(str(tmp_path))
        finally:
            tmp_path.unlink(missing_ok=True)
        return loaded

    def test_soul_commercial_catalog_invariants_match_purchase_2026_12(self):
        catalog = self._load_soul_commercial_catalog()
        self.assertEqual(catalog['contract'], 'sage-commercial-catalog-purchase-2026-12')
        self.assertEqual(catalog['terms_version'], 'purchase-2026-12')
        self.assertEqual(catalog['status'], 'FROZEN')
        self.assertEqual(catalog['unit_economics']['fx_usd_cny'], '7.30')
        self.assertEqual(catalog['unit_economics']['max_variable_cost_per_credit_cny'], '0.025')
        self.assertEqual(len(catalog['plans']), 5)
        self.assertEqual(len(catalog['credit_packs']), 4)
        switches = catalog['decoupled_switches']
        self.assertTrue(switches['SAAS_SUBSCRIPTION_BILLING_ENABLED'])
        self.assertFalse(switches['SELF_SERVICE_REFUND_ENABLED'])
        self.assertFalse(switches['STORE_SUPPLY_ACTIVATION_ENABLED'])
        self.assertFalse(switches['STORE_WORKFLOW_LIVE_CHARGE_ENABLED'])
        self.assertFalse(switches['EXTERNAL_PLATFORM_WRITE_L2_L4_ENABLED'])

    def test_default_settings_keep_all_billing_gates_closed(self):
        for flag in (
            'BILLING_SALES_ENABLED',
            'BILLING_CREDITS_PURCHASE_ENABLED',
            'BILLING_ALIPAY_LIVE_ENABLED',
            'BILLING_ALIPAY_LIVE_REFUND_ENABLED',
            'BILLING_WECHAT_LIVE_ENABLED',
            'BILLING_WECHAT_LIVE_REFUND_ENABLED',
            'BILLING_RENEWAL_CHARGING_ENABLED',
            'BILLING_SEAT_PURCHASE_ENABLED',
        ):
            self.assertIs(getattr(settings, flag), False, flag)

    def test_sales_config_and_two_step_1cent_gate_prevent_arbitrage(self):
        sales_cfg = self._load_sales_settings()
        self.assertTrue(sales_cfg['BILLING_SALES_ENABLED'])
        self.assertTrue(sales_cfg['BILLING_ALIPAY_LIVE_ENABLED'])
        self.assertTrue(sales_cfg['BILLING_WECHAT_LIVE_ENABLED'])
        self.assertTrue(sales_cfg['BILLING_CREDITS_PURCHASE_ENABLED'])
        self.assertEqual(sales_cfg['BILLING_ALIPAY_EGRESS_PROXY'], 'http://egress:3128')
        self.assertEqual(sales_cfg['BILLING_WECHAT_EGRESS_PROXY'], 'http://egress:3128')
        self.assertNotIn('BILLING_ALIPAY_LIVE_REFUND_ENABLED', sales_cfg)
        self.assertNotIn('BILLING_WECHAT_LIVE_REFUND_ENABLED', sales_cfg)
        self.assertIn('purchase-2026-12', sales_cfg['BILLING_TERMS_DOCUMENTS'])

        user, personal_account = fixture_account('founder-smoke')
        user.is_staff = True
        user.save(update_fields=['is_staff'])
        Membership.objects.create(user=user, account=personal_account, role='owner')
        pub_user, pub_account = fixture_account('public-buyer')
        Membership.objects.create(user=pub_user, account=pub_account, role='owner')
        biz_account = BillingAccount.objects.create(kind='business', name='众妙之门 · 企业')
        Membership.objects.create(user=user, account=biz_account, role='owner')

        with override_settings(**sales_cfg):
            # Import all 12 official SKUs + 1 smoke SKU as drafts.
            call_command('import_billing_products', str(OFFICIAL_PRODUCTS), '--apply', stdout=StringIO())
            call_command('import_billing_products', str(SMOKE_1C_PRODUCT), '--apply', stdout=StringIO())
            self.assertEqual(ProductVersion.objects.filter(state='draft').count(), 13)
            self.assertEqual(ProductVersion.objects.filter(state='published').count(), 0)

            # Step 1 of Two-Step Gate: publish ONLY credits_verify_1c:1 (¥0.01, 1 Credit).
            call_command('publish_billing_products', 'credits_verify_1c:1', '--apply', stdout=StringIO())
            p_cat = purchase_catalog(personal_account)
            self.assertEqual([item['code'] for item in p_cat['items']], ['credits_verify_1c'])
            smoke_item = p_cat['items'][0]
            self.assertTrue(smoke_item['quote_available'])
            self.assertEqual(smoke_item['unit_amount_minor'], '1')
            self.assertEqual(smoke_item['credits_quantity'], '1')
            self.assertEqual({opt['channel'] for opt in smoke_item['purchase_options']}, {'alipay', 'wechat'})
            # Business catalog has 0 published SKUs during Step 1.
            self.assertEqual(purchase_catalog(biz_account)['items'], [])

            # Public non-staff buyer must not see or quote credits_verify_1c.
            self.assertEqual(purchase_catalog(pub_account)['items'], [])
            terms_doc = purchase_terms('purchase-2026-12')
            smoke_pv = ProductVersion.objects.get(code='credits_verify_1c', version=1)
            with self.assertRaisesMessage(ValueError, 'NOT_FOUND'):
                create_quote(
                    pub_account, pub_user, smoke_pv.pk, 1,
                    timezone.now() + timedelta(minutes=10),
                    channel='wechat', buyer_region='CN', terms_digest=terms_doc['digest'],
                )

            # Execute a simulated ¥0.01 order on credits_verify_1c:1 to ensure FK preservation after retirement.
            q = create_quote(
                personal_account, user, smoke_pv.pk, 1,
                timezone.now() + timedelta(minutes=10),
                channel='wechat', buyer_region='CN', terms_digest=terms_doc['digest'],
            )
            ord_res = create_order(
                personal_account, user,
                {'quote_id': q['id'], 'agreement_acceptance': 'purchase-2026-12'},
                'smoke-1c-order',
            )
            smoke_order = Order.objects.get(pk=ord_res['id'])
            self.assertEqual(smoke_order.amount_minor, 1)

            # Step 2 of Two-Step Gate: retire credits_verify_1c:1 and publish all 12 official SKUs.
            smoke_pv.state = 'retired'
            smoke_pv.save(update_fields=['state'])
            call_command(
                'publish_billing_products',
                'pro:1', 'pro:2',
                'pro_plus:1', 'pro_plus:2',
                'ultra:1', 'ultra:2',
                'teams:1', 'teams:2',
                'credits_pack_1k:1', 'credits_pack_5k:1',
                'credits_pack_10k_biz:1', 'credits_pack_50k_biz:1',
                '--apply',
                stdout=StringIO(),
            )
            p_cat_live = {(i['code'], i['billing_cycle']): i for i in purchase_catalog(personal_account)['items']}
            self.assertNotIn(('credits_verify_1c', ''), p_cat_live)
            self.assertEqual(p_cat_live[('pro', 'monthly')]['unit_amount_minor'], '19900')
            self.assertEqual(p_cat_live[('pro', 'annual')]['unit_amount_minor'], '199000')
            self.assertEqual(p_cat_live[('pro', 'annual')]['credits_quantity'], '2000')
            self.assertEqual(p_cat_live[('pro_plus', 'monthly')]['unit_amount_minor'], '49900')
            self.assertEqual(p_cat_live[('pro_plus', 'annual')]['unit_amount_minor'], '499000')
            self.assertEqual(p_cat_live[('pro_plus', 'annual')]['credits_quantity'], '6000')
            self.assertEqual(p_cat_live[('ultra', 'monthly')]['unit_amount_minor'], '199000')
            self.assertEqual(p_cat_live[('ultra', 'annual')]['unit_amount_minor'], '1990000')
            self.assertEqual(p_cat_live[('ultra', 'annual')]['credits_quantity'], '26000')
            self.assertEqual(p_cat_live[('credits_pack_1k', '')]['unit_amount_minor'], '11900')
            self.assertEqual(p_cat_live[('credits_pack_5k', '')]['unit_amount_minor'], '54900')

            b_cat_live = {(i['code'], i['billing_cycle']): i for i in purchase_catalog(biz_account)['items']}
            self.assertEqual(b_cat_live[('teams', 'monthly')]['unit_amount_minor'], '69900')
            self.assertEqual(b_cat_live[('teams', 'annual')]['unit_amount_minor'], '699000')
            self.assertEqual(b_cat_live[('teams', 'annual')]['credits_quantity'], '8000')
            self.assertEqual(b_cat_live[('credits_pack_10k_biz', '')]['unavailable_reason'], 'CREDITS_SUBSCRIPTION_REQUIRED')
            self.assertEqual(b_cat_live[('credits_pack_50k_biz', '')]['unavailable_reason'], 'CREDITS_SUBSCRIPTION_REQUIRED')

            # Historical ¥0.01 order FK remains intact.
            smoke_order.refresh_from_db()
            self.assertEqual(smoke_order.quote.product.state, 'retired')

    def test_annual_plan_grants_monthly_installments_totalling_12x_and_supports_refund_math(self):
        sales_cfg = self._load_sales_settings()
        user, account = fixture_account('annual-math')
        Membership.objects.create(user=user, account=account, role='owner')

        with override_settings(**sales_cfg):
            call_command('import_billing_products', str(OFFICIAL_PRODUCTS), '--apply', stdout=StringIO())
            terms_doc = purchase_terms('purchase-2026-12')

            t0 = datetime(2026, 12, 20, 4, 0, 0, tzinfo=dt_timezone.utc)
            with patch('django.utils.timezone.now', return_value=t0):
                # Publish under frozen clock so effective_at <= t0 regardless of when tests run.
                call_command('publish_billing_products', 'pro:2', '--apply', stdout=StringIO())
                pro_annual = ProductVersion.objects.get(code='pro', version=2)
                q = create_quote(
                    account, user, pro_annual.pk, 1, t0 + timedelta(minutes=10),
                    channel='wechat', buyer_region='CN', terms_digest=terms_doc['digest'],
                )
                ord_res = create_order(
                    account, user,
                    {'quote_id': q['id'], 'agreement_acceptance': 'purchase-2026-12'},
                    'annual-pro-order',
                )
                order_id = ord_res['id']
                record_confirmed_payment(
                    account, order_id,
                    channel='wechat',
                    merchant_reference='shenzhen-zhongmiao',
                    transaction_reference='wx_annual_test_001',
                    amount_minor=199000, currency='CNY', paid_at=t0,
                    evidence_hash='a' * 64,
                )
                activate_subscription(
                    account, order_id,
                    activated_at=t0, billing_timezone='Asia/Shanghai',
                    calendar_rule_version='next-midnight-v1',
                    mandate=None, renewal_setup_failure={'status': 'not_offered'},
                )

                sub = Subscription.objects.get(account=account)
                period = sub.periods.get()
                # Immediately at activation: ONLY service_month=0 (2,000 Credits) is granted, NEVER 24,000 or 288,000!
                batches_t0 = list(CreditBatch.objects.filter(subscription_period=period).order_by('service_month'))
                self.assertEqual(len(batches_t0), 1)
                self.assertEqual(batches_t0[0].service_month, 0)
                self.assertEqual(batches_t0[0].initial_quantity, '2000')

                # Within 24h & 0 usage: qualifies for full 199,000 refund.
                assess_24h = service_refund_assessment(account, user, sub.pk)
                self.assertEqual(assess_24h['policy'], 'full_within_24h')
                self.assertEqual(assess_24h['amount_minor'], '199000')

            # Advance into service_month=1 (after >24h, month 1 started, months 2..11 unstarted = 10 future months).
            t_m1 = _boundary(sub, 1) + timedelta(days=2)
            with patch('django.utils.timezone.now', return_value=t_m1):
                grant_due_credits(account)
                self.assertEqual(CreditBatch.objects.filter(subscription_period=period).count(), 2)
                self.assertFalse(CreditBatch.objects.filter(subscription_period=period, service_month__gte=2).exists())

                scope = credit_refund_assessment(account, order_id)
                self.assertEqual(scope['status'], 'scope_ready')
                self.assertEqual(scope['scope'], 'annual_future_service_months')
                self.assertEqual(scope['future_month_count'], 10)

                assess_future = service_refund_assessment(account, user, sub.pk)
                self.assertEqual(assess_future['policy'], 'future_months')

            # Advance through all 12 service months: exactly 12 batches × 2,000 = 24,000 Credits total.
            for month_idx in range(2, 12):
                t_m = _boundary(sub, month_idx) + timedelta(hours=1)
                with patch('django.utils.timezone.now', return_value=t_m):
                    grant_due_credits(account)

            all_batches = list(CreditBatch.objects.filter(subscription_period=period).order_by('service_month'))
            self.assertEqual(len(all_batches), 12)
            self.assertEqual([b.service_month for b in all_batches], list(range(12)))
            self.assertTrue(all(b.initial_quantity == '2000' for b in all_batches))
            self.assertEqual(sum(int(b.initial_quantity) for b in all_batches), 24000)
