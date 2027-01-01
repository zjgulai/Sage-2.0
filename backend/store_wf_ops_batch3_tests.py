"""Wave WF-3B batch admission, 8-pack E2E, catalog 25-workflow budget, desktop 24-runnable, and AccessPlan 13-key tests."""
from __future__ import annotations

import ast
from datetime import timedelta
from decimal import Decimal
import io, json, os, shutil, tempfile, zipfile  # noqa: E401
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from jsonschema import Draft202012Validator

from . import desktop_auth, store, store_runs
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreRun, StoreWorkflow
from .store_sdp01_adapter import build_store_run_7x7_settlement
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key
from .store_v2_workflow_packs import ALLOWED_VIEW_BLOCKS, _scan_d04_05_24, get_workflow_pack_spec, load_workflow_pack_entries
from .store_wf_tabular import build_xlsx_workbook, sniff_and_validate_tabular_upload
from .wf_ops import growth_merch_views

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
WF_OPS_DIR = Path(__file__).resolve().parent / 'wf_ops'
ALL_SIXTEEN_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
WF3_SLUGS = ('category-strategy-tam-planner', 'assortment-price-band-health', 'target-margin-pricing-simulator', 'multilingual-listing-launch-gate',
             'omnichannel-rfm-clv-segmentation', 'customer-churn-winback-lift', 'reverse-rma-disposition-cost', 'multichannel-ad-budget-iroas')
ACCESS_PLAN_13_KEYS = frozenset({'schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'created_by_user_id', 'issued_at', 'expires_at',
                                 'max_permission_tier', 'operating_scope', 'operating_scope_sha256', 'sanbao_resource_mapping', 'items'})
SAMPLE_SCOPE = {'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['US'], 'channel': ['amazon', 'shopify'],
                'product': ['SYN0000101'], 'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none'}


def _xlsx(sheet: str, cols: list[str], rows: list[list]) -> bytes:
    return build_xlsx_workbook([(sheet, cols, rows)])


def _run_admit(*args: str) -> dict:
    out = io.StringIO()
    call_command('store_workflow_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


def _dec_rows(rows: list[list], cols: set[int]) -> list[list]:
    return [[Decimal(v) if i in cols and isinstance(v, str) else v for i, v in enumerate(r)] for r in rows]


def _build_batch3_cases() -> dict[str, dict]:
    """Self-contained synthetic positive inputs for all 8 Wave WF-3B workflows (ST-909..916)."""
    return {
        'category-strategy-tam-planner': {
            'price': 120, 'deltas': ('funnel_monotonicity_closure_delta', 'gmv_rebalance_closure_delta'),
            'args': {'base_currency': 'USD', 'planning_period': '2027-01', 'brand_alias': 'Northstar Home'},
            'tables': {
                'market_sizing_table': ('Sizing', ['subcat_id', 'subcat_name_zh', 'market_code', 'channel', 'addressable_households', 'tam_penetration_rate', 'annual_units_per_buyer', 'tam_asp_base', 'sam_reach_ratio', 'som_share_cap_ratio', 'supply_cap_gmv_base'], _dec_rows([
                    ['SUB-KIT-01', '厨房收纳套装', 'US', 'Amazon US', 1200000, '0.18', '1.20', '48.00', '0.45', '0.08', '620000.00'],
                    ['SUB-CLN-02', '环保清洁工具', 'US', 'Shopify DTC', 950000, '0.15', '1.50', '36.00', '0.40', '0.10', '350000.00'],
                    ['SUB-STO-03', '模块化衣橱架', 'US', 'Walmart Marketplace', 800000, '0.12', '1.00', '82.00', '0.35', '0.06', '140000.00'],
                    ['SUB-OUT-04', '便携露营灯具', 'US', 'TikTok Shop US', 600000, '0.10', '1.10', '54.00', '0.30', '0.05', '90000.00']], {5, 6, 7, 8, 9, 10})),
                'category_target_table': ('Targets', ['subcat_id', 'baseline_gmv_base', 'draft_target_gmv_base', 'balanced_target_gmv_base', 'target_gross_margin_rate', 'return_rate', 'ad_budget_alloc_base', 'inventory_budget_alloc_base', 'is_compliance_frozen'], _dec_rows([
                    ['SUB-KIT-01', '320000.00', '410000.00', '380000.00', '0.34', '0.04', '52000.00', '140000.00', False],
                    ['SUB-CLN-02', '210000.00', '250000.00', '290000.00', '0.42', '0.03', '38000.00', '95000.00', False],
                    ['SUB-STO-03', '95000.00', '130000.00', '120000.00', '0.28', '0.06', '16000.00', '50000.00', False],
                    ['SUB-OUT-04', '40000.00', '50000.00', '50000.00', '0.31', '0.05', '6000.00', '18000.00', True]], {1, 2, 3, 4, 5, 6, 7})),
                'opportunity_score_table': ('Scores', ['subcat_id', 'attractiveness_score', 'capability_fit_score', 'constraint_penalty_score', 'net_priority_score'], _dec_rows([
                    ['SUB-CLN-02', '84.00', '88.00', '12.00', '160.00'], ['SUB-KIT-01', '86.00', '82.00', '18.00', '150.00'],
                    ['SUB-STO-03', '72.00', '68.00', '22.00', '118.00'], ['SUB-OUT-04', '65.00', '60.00', '35.00', '90.00']], {1, 2, 3, 4})),
            }},
        'assortment-price-band-health': {
            'price': 100, 'deltas': ('five_layer_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-11', 'brand_alias': 'Lumina Kitchen'},
            'tables': {
                'sku_channel_sales_table': ('Sales', ['record_id', 'sku_code', 'category_code', 'price_band_code', 'channel', 'lifecycle_stage', 'units_sold', 'gross_sales_base', 'coupon_discount_base', 'return_refund_base', 'net_sales_base', 'gross_profit_base', 'health_score'], _dec_rows([
                    ['REC-101', 'SKU-LK-201', 'CAT-CKW', 'PBAND-02', 'Amazon US', 'MATURE', 1200, '78000.00', '4500.00', '3500.00', '70000.00', '26600.00', '84.00'], ['REC-102', 'SKU-LK-201', 'CAT-CKW', 'PBAND-02', 'Shopify DTC', 'MATURE', 500, '33500.00', '2000.00', '1500.00', '30000.00', '12600.00', '88.00'],
                    ['REC-103', 'SKU-LK-202', 'CAT-CKW', 'PBAND-03', 'Shopify DTC', 'GROWTH', 400, '48000.00', '2000.00', '1000.00', '45000.00', '20250.00', '90.00'], ['REC-104', 'SKU-LK-203', 'CAT-PET', 'PBAND-02', 'Amazon US', 'GROWTH', 800, '44000.00', '2500.00', '1500.00', '40000.00', '14800.00', '80.00'],
                    ['REC-105', 'SKU-LK-204', 'CAT-PET', 'PBAND-01', 'Walmart Marketplace', 'MATURE', 900, '28500.00', '1500.00', '2000.00', '25000.00', '5750.00', '64.00'], ['REC-106', 'SKU-LK-205', 'CAT-ORG', 'PBAND-01', 'Walmart Marketplace', 'LAUNCH', 600, '21500.00', '1000.00', '500.00', '20000.00', '6800.00', '76.00']], {7, 8, 9, 10, 11, 12})),
                'price_band_baseline_table': ('Bands', ['price_band_code', 'band_label_zh', 'prior_net_sales_base', 'current_net_sales_base'], _dec_rows([['PBAND-01', '入门带 0-39 USD', '52000.00', '45000.00'], ['PBAND-02', '主销带 40-89 USD', '118000.00', '140000.00'], ['PBAND-03', '高端带 90+ USD', '26000.00', '45000.00']], {2, 3})),
                'basket_affinity_table': ('Affinity', ['anchor_sku_code', 'attached_sku_code', 'co_order_count', 'attached_net_sales_base'], _dec_rows([['SKU-LK-201', 'SKU-LK-205', 148, '4920.00'], ['SKU-LK-202', 'SKU-LK-203', 92, '4600.00']], {3})),
            }},
        'target-margin-pricing-simulator': {
            'price': 120, 'deltas': ('pricing_stack_closure_delta',),
            'args': {'base_currency': 'USD', 'simulation_window': '2027-02', 'promo_event_label': 'Spring Refresh', 'brand_alias': 'Northstar Home'},
            'tables': {
                'sku_cost_stack_table': ('Costs', ['sku_code', 'channel', 'proposed_list_price_base', 'unit_cogs_base', 'fulfillment_fee_base', 'referral_fee_rate', 'payment_fee_rate', 'return_reserve_rate', 'max_stack_coupon_base', 'target_margin_rate', 'redline_floor_margin_rate'], _dec_rows([
                    ['SKU-NH-301', 'Amazon US', '79.00', '18.50', '8.40', '0.15', '0.00', '0.04', '5.00', '0.32', '0.18'],
                    ['SKU-NH-302', 'Shopify DTC', '98.00', '24.00', '9.20', '0.00', '0.03', '0.05', '8.00', '0.40', '0.22'],
                    ['SKU-NH-303', 'Walmart Marketplace', '64.00', '16.00', '7.10', '0.15', '0.00', '0.04', '4.00', '0.30', '0.15']], {2, 3, 4, 5, 6, 7, 8, 9, 10})),
                'competitor_quote_table': ('Quotes', ['quote_id', 'sku_code', 'competitor_alias', 'channel', 'normalized_unit_price_base', 'is_authorized_seller', 'is_outlier_excluded'], _dec_rows([
                    ['QT-101', 'SKU-NH-301', 'PeerLine A', 'Amazon US', '76.50', True, False], ['QT-102', 'SKU-NH-301', 'PeerLine B', 'Amazon US', '79.90', True, False], ['QT-103', 'SKU-NH-301', 'GrayBroker X', 'Amazon US', '51.00', False, True], ['QT-104', 'SKU-NH-302', 'CraftHome C', 'Shopify DTC', '95.00', True, False],
                    ['QT-105', 'SKU-NH-302', 'CraftHome D', 'Shopify DTC', '99.00', True, False], ['QT-106', 'SKU-NH-302', 'OutlierLot Z', 'Shopify DTC', '168.00', True, True], ['QT-107', 'SKU-NH-303', 'ValuePeak E', 'Walmart Marketplace', '61.50', True, False], ['QT-108', 'SKU-NH-303', 'ValuePeak F', 'Walmart Marketplace', '64.90', True, False]], {4})),
                'six_tier_step_table': ('Tiers', ['tier_code', 'price_change_rate', 'volume_elasticity_factor'], _dec_rows([
                    ['TIER-1', '-0.10', '-1.60'], ['TIER-2', '-0.05', '-1.40'], ['TIER-3', '0.00', '0.00'],
                    ['TIER-4', '0.05', '-1.30'], ['TIER-5', '0.10', '-1.50'], ['TIER-6', '0.15', '-1.80']], {1, 2})),
            }},
        'multilingual-listing-launch-gate': {
            'price': 100, 'deltas': ('landed_cost_closure_delta',),
            'args': {'base_currency': 'EUR', 'audit_period': '2027-01', 'compliance_standard_tag': 'CE / UKCA', 'brand_alias': 'Lumina Kitchen'},
            'tables': {
                'erp_spec_conversion_table': ('Specs', ['sku_code', 'target_market', 'field_code', 'metric_source_value', 'source_unit', 'conversion_factor', 'target_unit', 'historical_exported_value'], _dec_rows([
                    ['SKU-LK-401', 'DE', 'NET_WEIGHT', '850.00', 'g', '0.001000', 'kg', '0.85'], ['SKU-LK-401', 'DE', 'PKG_LENGTH', '24.50', 'cm', '1.000000', 'cm', '24.50'],
                    ['SKU-LK-402', 'GB', 'NET_WEIGHT', '1200.00', 'g', '0.001000', 'kg', '1.20'], ['SKU-LK-402', 'GB', 'LIQUID_VOL', '500.00', 'ml', '0.001000', 'L', '0.50']], {3, 5, 7})),
                'sku_tax_duty_table': ('TaxDuty', ['sku_code', 'target_market', 'channel', 'hs_code', 'declared_value_base', 'freight_alloc_base', 'de_minimis_threshold_base', 'duty_rate', 'vat_rate', 'channel_commission_rate', 'payment_fixed_fee_base'], _dec_rows([
                    ['SKU-LK-401', 'DE', 'Amazon DE', '8509.40.00', '220.00', '28.00', '150.00', '0.04', '0.19', '0.15', '0.35'],
                    ['SKU-LK-402', 'GB', 'Amazon UK', '3924.10.00', '195.00', '24.50', '135.00', '0.06', '0.20', '0.15', '0.30'],
                    ['SKU-LK-403', 'DE', 'Shopify DTC', '9405.20.00', '180.00', '21.00', '150.00', '0.03', '0.19', '0.03', '0.25']], {4, 5, 6, 7, 8, 9, 10})),
            }},
        'omnichannel-rfm-clv-segmentation': {
            'price': 100, 'deltas': ('migration_conservation_delta', 'clv_closure_delta'),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-10', 'baseline_as_of_date': '2026-11-01', 'brand_alias': 'Northstar Home'},
            'tables': {
                'customer_rfm_snapshot_table': ('RFM', ['customer_id', 'primary_channel', 't1_tier', 't2_tier', 'recency_days', 'valid_orders_365d', 'net_gmv_365d_base', 'returns_deduction_base', 'benefit_cost_base', 'retention_clv_pred_base'], _dec_rows([
                    ['MEM-US-001', 'Shopify DTC', 'TIER-GOLD', 'TIER-PLATINUM', 12, 9, '1480.00', '65.00', '42.00', '1120.50'], ['MEM-US-002', 'Amazon US', 'TIER-PLATINUM', 'TIER-PLATINUM', 19, 11, '1820.00', '90.00', '55.00', '1340.00'],
                    ['MEM-US-003', 'Shopify DTC', 'TIER-SILVER', 'TIER-GOLD', 24, 6, '890.00', '40.00', '28.00', '680.25'], ['MEM-US-004', 'Klaviyo Email', 'TIER-SILVER', 'TIER-GOLD', 28, 5, '760.00', '22.50', '24.50', '595.00'],
                    ['MEM-US-005', 'Amazon US', 'TIER-GOLD', 'TIER-GOLD', 33, 5, '720.00', '35.00', '21.00', '540.00'], ['MEM-US-006', 'TikTok Shop US', 'TIER-STANDARD', 'TIER-SILVER', 41, 4, '460.00', '18.00', '15.00', '365.40'],
                    ['MEM-US-007', 'Amazon US', 'TIER-GOLD', 'TIER-SILVER', 95, 2, '340.00', '45.00', '16.00', '210.00'], ['MEM-US-008', 'TikTok Shop US', 'TIER-STANDARD', 'TIER-DORMANT', 210, 1, '95.00', '0.00', '5.00', '45.00']], {6, 7, 8, 9})),
                'id_stitching_summary_table': ('Stitch', ['source_channel', 'raw_event_records', 'deduped_event_records', 'matched_customers', 'conflict_records'], [
                    ['Shopify DTC', 420, 398, 10, 1], ['Amazon US', 510, 482, 11, 2], ['Klaviyo Email', 195, 186, 8, 0], ['TikTok Shop US', 140, 129, 5, 1]]),
            }},
        'customer-churn-winback-lift': {
            'price': 100, 'deltas': ('sample_conservation_delta', 'winback_roi_closure_delta'),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-10', 'observation_window_days': 14, 'brand_alias': 'Northstar Home'},
            'tables': {
                'churn_screening_pool_table': ('Pool', ['stratum_code', 'lifecycle_stage', 'total_pool_members', 'suppressed_blacklist', 'suppressed_open_ticket', 'suppressed_recent_order', 'suppressed_invalid_contact', 'treatment_assigned_members', 'control_assigned_members'], [
                    ['STRAT-01', 'AT_RISK_DAY_60_90', 260, 6, 5, 9, 4, 120, 116], ['STRAT-02', 'LAPSED_DAY_91_150', 310, 8, 6, 4, 7, 145, 140], ['STRAT-03', 'DORMANT_DAY_151_240', 220, 5, 4, 2, 5, 104, 100]]),
                'winback_experiment_strata_table': ('Strata', ['stratum_code', 'treatment_members', 'treatment_converters', 'treatment_gross_profit_base', 'control_members', 'control_converters', 'control_gross_profit_base', 'outreach_touch_cost_base', 'coupon_subsidy_cost_base'], _dec_rows([
                    ['STRAT-01', 120, 24, '2940.00', 116, 10, '1160.00', '185.00', '480.00'],
                    ['STRAT-02', 145, 21, '2625.00', 140, 8, '980.00', '220.00', '525.00'],
                    ['STRAT-03', 104, 13, '1690.00', 100, 4, '520.00', '160.00', '325.00']], {3, 6, 7, 8})),
            }},
        'reverse-rma-disposition-cost': {
            'price': 100, 'deltas': ('rma_cost_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-10', 'brand_alias': 'Northstar Home', 'warehouse_code': 'US-LAX-3PL'},
            'tables': {
                'rma_qc_reconciliation_table': ('RMA', ['rma_id', 'sku_code', 'channel', 'return_reason', 'authorized_units', 'qc_received_units', 'unauthorized_units', 'unit_retail_value_base', 'expected_grade', 'actual_qc_grade', 'missing_accessory_deduction_base', 'disposition_route'], _dec_rows([
                    ['RMA-US-261001', 'SKU-NH-201', 'Amazon US', 'CHANGED_MIND', 12, 12, 0, '85.00', 'GRADE-A', 'GRADE-A', '0.00', 'RESTOCK_REVIEW_ONLY'],
                    ['RMA-US-261002', 'SKU-NH-204', 'Shopify DTC', 'SIZE_EXCHANGE', 8, 8, 0, '120.00', 'GRADE-A', 'GRADE-A', '0.00', 'RESTOCK_REVIEW_ONLY'],
                    ['RMA-US-261003', 'SKU-NH-209', 'TikTok Shop US', 'COLOR_PREFERENCE', 10, 10, 0, '64.00', 'GRADE-B', 'GRADE-B', '0.00', 'REFURB_RELIST_REVIEW']], {7, 10})),
                'reverse_cost_ledger_table': ('Costs', ['rma_id', 'gross_return_value_base', 'salvage_gross_recovery_base', 'reverse_freight_cost_base', 'qc_handling_cost_base', 'grade_depreciation_loss_base', 'refurbishment_cost_base'], _dec_rows([
                    ['RMA-US-261001', '1020.00', '969.00', '78.00', '24.00', '51.00', '0.00'],
                    ['RMA-US-261002', '960.00', '912.00', '64.00', '18.00', '48.00', '0.00'],
                    ['RMA-US-261003', '640.00', '512.00', '52.00', '22.00', '128.00', '35.00']], {1, 2, 3, 4, 5, 6})),
            }},
        'multichannel-ad-budget-iroas': {
            'price': 120, 'deltas': ('budget_pool_closure_delta', 'geo_iroas_closure_delta'),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-10', 'total_budget_pool_base': '120000.00', 'contingency_reserve_budget_base': '12000.00', 'brand_alias': 'Northstar Home', 'campaign_window_label': 'BFCM Peak'},
            'tables': {
                'channel_budget_pool_table': ('Channels', ['channel', 'market_code', 'stage_phase', 'prior_budget_base', 'allocated_active_budget_base', 'channel_cap_base', 'cpa_tolerance_multiplier', 'target_cpa_base', 'inventory_cover_days'], _dec_rows([
                    ['Amazon US', 'US', 'PEAK', '36000.00', '40000.00', '45000.00', '1.05', '28.00', '48.00'],
                    ['Shopify DTC', 'US', 'WARMUP', '26000.00', '28000.00', '32000.00', '1.15', '34.00', '52.00'],
                    ['Google Shopping', 'US', 'PEAK', '24000.00', '24000.00', '28000.00', '1.00', '26.50', '45.00'],
                    ['Meta Paid Social', 'US', 'ENCORE', '18000.00', '16000.00', '22000.00', '0.95', '31.00', '40.00']], {3, 4, 5, 6, 7, 8})),
                'geo_holdout_pairs_table': ('Geo', ['pair_id', 'market_code', 'channel', 'is_contaminated_excluded', 'treat_pre_rev_base', 'treat_post_rev_base', 'ctrl_pre_rev_base', 'ctrl_post_rev_base', 'incremental_ad_spend_base', 'platform_attributed_rev_base'], _dec_rows([
                    ['GEO-PAIR-01', 'US', 'Amazon US', False, '90000.00', '152000.00', '88000.00', '102000.00', '12000.00', '52500.00'],
                    ['GEO-PAIR-02', 'US', 'Shopify DTC', False, '60000.00', '99000.00', '58000.00', '66000.00', '9000.00', '34200.00'],
                    ['GEO-PAIR-03', 'US', 'Google Shopping', False, '54000.00', '82500.00', '52000.00', '59500.00', '6000.00', '23800.00']], {4, 5, 6, 7, 8, 9})),
            }},
    }


BATCH3_CASES = _build_batch3_cases()


class StoreWfOpsBatch3Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a, cls.staff_b, cls.staff_c = (um.objects.create_user(username=u, email=f'{u}@example.test', is_staff=True) for u in ('wf3_sub', 'wf3_ver', 'wf3_dec'))
        cls.owner = um.objects.create_user(username='wf3_owner', email='wf3_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf3-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF3 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf3-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf3', 'RS256')]
        for p in (mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: keys), mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI, 'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID, 'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store'})):
            p.start()
            self.addCleanup(p.stop)

    def _staff_args(self) -> tuple[str, ...]:
        return ('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk))

    def _web_client(self) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        return web, {'HTTP_X_CSRFTOKEN': web.get('/api/auth/session').json()['csrf_token'], 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _desktop_headers(self) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf3-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf3')
        return {'HTTP_AUTHORIZATION': f'Bearer {tok}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _upload(self, web: Client, hdrs: dict[str, str], fname: str, raw: bytes) -> str:
        resp = web.post('/api/store/files', {'purpose': 'wf_table', 'file': SimpleUploadedFile(fname, raw, XLSX_MIME)}, **hdrs)
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()['file']['id']

    def _start_run(self, web: Client, hdrs: dict[str, str], slug: str, case: dict, *, drop: tuple[str, str] | None = None) -> str:
        inputs = dict(case['args'])
        for slot, (sheet, cols, rows) in case['tables'].items():
            if drop and drop[0] == slot:
                idx = cols.index(drop[1])
                cols, rows = [c for i, c in enumerate(cols) if i != idx], [[v for i, v in enumerate(r) if i != idx] for r in rows]
            inputs[slot] = {'file_id': self._upload(web, hdrs, f'{slot}.xlsx', _xlsx(sheet, cols, rows))}
        q = web.post('/api/store/quotes', json.dumps({'workflow': slug, 'inputs': inputs}), content_type='application/json', **hdrs)
        self.assertEqual(q.status_code, 201, (slug, q.content))
        s = web.post('/api/store/runs', json.dumps({'quote_id': q.json()['quote']['quote_id']}), content_type='application/json', **hdrs)
        self.assertEqual(s.status_code, 201, (slug, s.content))
        return s.json()['run']['run_id']

    def _fetch_signed(self, url: str):
        p = urlsplit(url)
        return Client().get(f'{p.path}?{p.query}')

    def _assert_xlsx(self, raw: bytes, slug: str) -> None:
        with zipfile.ZipFile(io.BytesIO(raw), 'r') as zf:
            self.assertGreaterEqual(len([n for n in zf.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]), 2, slug)
        ct_b, cols_b, rows_b = sniff_and_validate_tabular_upload('workbook.xlsx', raw)
        self.assertTrue(ct_b == 'application/x-xlsx' and cols_b and rows_b, slug)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_01_batch3_admit_dry_run_confirm_and_idempotent_rerun(self):
        self.assertGreaterEqual(len(ALL_SIXTEEN_PACKS), 16)
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before, slug_arg = ledger(), ('--slugs', ','.join(WF3_SLUGS))
        dry = _run_admit(*self._staff_args(), *slug_arg, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 8, 0, before))
        pub = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 8, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 8, before[1] + 8, before[2] + 16))
        rerun = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 8, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch3_eight_workflows_positive_e2e_views_and_zero_float_ast(self):
        float_hits = [f'{py.name}:{node.lineno}' for py in sorted(WF_OPS_DIR.glob('*.py')) for node in ast.walk(ast.parse(py.read_text(encoding='utf-8'))) if isinstance(node, ast.Constant) and isinstance(node.value, float)]
        self.assertEqual(float_hits, [], f'float literals in wf_ops: {float_hits}')
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF3_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf3-pos-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH3_CASES.items():
            with self.subTest(workflow=slug):
                spec, run_num = get_workflow_pack_spec(slug), self._start_run(web, hdrs, slug, case)
                run_obj = StoreRun.objects.get(number=run_num)
                if run_obj.state not in store_runs.TERMINAL:
                    store_runs.advance(run_obj.pk, force=True)
                run_data = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_data['state'], run_data['billable_units'], run_data['charged'], scan_seller_payload_leaks(run_data)), ('delivered', 1, case['price'], []))
                by_kind = {d['kind']: d for d in run_data['deliverables']}
                self.assertEqual(set(by_kind.keys()), {'workbook', 'report', 'result_json', 'ui_blocks'})
                res_json = self._fetch_signed(by_kind['result_json']['url']).json()
                Draft202012Validator(spec['output_schema']).validate(res_json)
                for delta_key in case['deltas']:
                    self.assertEqual(res_json['deterministic_outputs']['kpis'].get(delta_key), '0.00', (slug, delta_key))
                self.assertEqual((scan_seller_payload_leaks(res_json), _scan_d04_05_24(res_json)), ([], []))
                ui_json = self._fetch_signed(by_kind['ui_blocks']['url']).json()
                self.assertEqual((ui_json['schema_version'], ui_json['external_write_authorized'], {b['block_type'] for b in ui_json['blocks']}, scan_seller_payload_leaks(ui_json)), ('sage.deliverable_view.v1', False, ALLOWED_VIEW_BLOCKS, []))
                self.assertTrue(all(b.get('dismissible') is False for b in ui_json['blocks'] if b['block_type'] == 'evidence_passport'))
                self.assertEqual(growth_merch_views.validate_growth_merch_view_guards(spec['view_template'], res_json), [])
                gm_ui = growth_merch_views.build_growth_merch_ui_blocks(spec, res_json)
                self.assertEqual((gm_ui['schema_version'], gm_ui['external_write_authorized'], scan_seller_payload_leaks(gm_ui)), ('sage.deliverable_view.v1', False, []))
                self._assert_xlsx(growth_merch_views.build_growth_merch_workbook(spec, res_json), f'{slug}:gm_wb')
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                self._assert_xlsx(wb_resp.content, slug)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_resp.content.decode('utf-8'))), (200, []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_negative_missing_required_columns_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF3_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf3-neg-500', '500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, table_slot, missing_col in (('category-strategy-tam-planner', 'market_sizing_table', 'supply_cap_gmv_base'), ('multichannel-ad-budget-iroas', 'geo_holdout_pairs_table', 'treat_post_rev_base')):
            with self.subTest(workflow=slug, missing_col=missing_col):
                case = BATCH3_CASES[slug]
                run_num = self._start_run(web, hdrs, slug, case, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (case['price'], case['price'], 'INDETERMINATE_MISSING_INPUT'))
                s = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((s['run_stop_state'], s['quota_settlement_state'], s['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_04_catalog_25_workflows_and_payload_budget(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for it in items if it['declared_supply_state'] == 'runnable')
        gaps = sum(1 for it in items if it['declared_supply_state'] == 'explicit_gap')
        print(f'\n[wf3-catalog] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes}')
        self.assertEqual((resp.status_code, len(items), runnable, gaps, scan_seller_payload_leaks(body)), (200, len(legacy_slugs) + len(ALL_SIXTEEN_PACKS) + 1, len(legacy_slugs) + len(ALL_SIXTEEN_PACKS), 1, []))
        self.assertNotIn('composition_previews', body)
        self.assertLess(raw_bytes, 200_000, f'catalog bytes={raw_bytes}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_desktop_workflows_24_runnable_and_access_plan_13_keys(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        d_hdrs = self._desktop_headers()
        full = Client().get('/api/desktop/store/workflows', **d_hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[wf3-desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, len(legacy_slugs) + len(ALL_SIXTEEN_PACKS), len(legacy_slugs) + len(ALL_SIXTEEN_PACKS), []))
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_SIXTEEN_PACKS))
        self.assertLess(full_bytes, 262_144)
        web, w_hdrs = self._web_client()
        issued = web.post('/api/store/v1/access-plans', json.dumps({'plan_kind': 'initial', 'operating_scope': SAMPLE_SCOPE, 'selected_slugs': ['category-strategy-tam-planner']}), content_type='application/json', **w_hdrs)
        self.assertEqual((issued.status_code, scan_seller_payload_leaks(issued.json())), (201, []), issued.content)
        pulled = Client().get(f"/api/desktop/store/access-plans/{issued.json()['access_plan']['plan_code']}", **d_hdrs)
        self.assertEqual(pulled.status_code, 200, pulled.content)
        pb = pulled.json()
        wire_item = pb['envelope']['payload']['items'][0]
        self.assertEqual((set(pb['envelope']['payload'].keys()), pb['envelope']['payload']['max_permission_tier'], wire_item['seat_id']), (ACCESS_PLAN_13_KEYS, 'read_only', 'AGT-008'))
        self.assertEqual([h for h in scan_seller_payload_leaks(pb) if h != ('RULE-SPECIALIST-SEAT-ID', '$.envelope.payload.items[0].seat_id')], [])
