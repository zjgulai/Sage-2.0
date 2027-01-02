"""Desensitized cross-border sample datasets for workflow packs (Part 1: 16 packs)."""
from __future__ import annotations

from decimal import Decimal as D
from typing import Any

# Each entry: slug -> (scalars_dict, {slot_name: (row_tuple, ...), ...})
# Row tuples match exact column order of workflow_ir.json `required_columns`.
SAMPLES_PART1: dict[str, tuple[dict[str, Any], dict[str, tuple[tuple[Any, ...], ...]]]] = {
    'monthly-settlement-reconciliation': (
        {'base_currency': 'USD', 'settlement_period': '2026-12', 'fx_basis': 'trade_date_weighted',
         'variance_materiality_threshold': '0.0050', 'brand_alias': 'NordicHome Demo'},
        {
            'orders_table': (
                ('AMZ-2612-801', 'STL-US-2612', 'Amazon US', 'SKU-NH-101', 'USD', '2026-12-04', D('1200.00'), D('60.00'), D('180.00'), D('0.00')),
                ('AMZ-2612-802', 'STL-EU-2612', 'Amazon EU', 'SKU-NH-102', 'EUR', '2026-12-09', D('900.00'), D('45.00'), D('135.00'), D('20.00')),
                ('SHP-2612-803', 'STL-DTC-2612', 'Shopify DTC', 'SKU-NH-103', 'USD', '2026-12-16', D('650.00'), D('0.00'), D('19.50'), D('30.50')),
            ),
            'settlement_table': (
                ('STL-US-2612', 'Amazon US', 'USD', '2026-12-12', D('1.0000'), D('1.0000'), D('960.00'), D('960.00')),
                ('STL-EU-2612', 'Amazon EU', 'EUR', '2026-12-19', D('1.0800'), D('1.0500'), D('700.00'), D('735.00')),
                ('STL-DTC-2612', 'Shopify DTC', 'USD', '2026-12-23', D('1.0000'), D('1.0000'), D('580.00'), D('580.00')),
            ),
            'cost_pool_table': (
                ('CPL-01', '跨境头程履约费池', 'units', D('180.00')),
                ('CPL-02', '多站点联合推广费池', 'net_revenue', D('120.50')),
            ),
        },
    ),
    'payment-psp-reconciliation': (
        {'base_currency': 'USD', 'reconciliation_period': '2026-12', 'materiality_threshold_base': '15.00', 'brand_alias': 'NordicHome Demo'},
        {
            'psp_statement_table': (
                ('PBAT-2612A', 'TX-8801', 'ORD-8801', 'Stripe', 'USD', D('15000.00'), D('465.00'), D('14535.00')),
                ('PBAT-2612B', 'TX-8802', 'ORD-8802', 'PayPal', 'USD', D('9600.00'), D('374.40'), D('9225.60')),
            ),
            'internal_order_table': (
                ('ORD-8801', 'Stripe', D('15000.00'), D('0.00'), D('14565.00')),
                ('ORD-8802', 'PayPal', D('9600.00'), D('0.00'), D('9225.60')),
            ),
            'bank_receipt_table': (
                ('RCP-8801', 'PBAT-2612A', 'Stripe', D('14535.00'), '2026-12-15'),
                ('RCP-8802', 'PBAT-2612B', 'PayPal', D('9215.60'), '2026-12-18'),
            ),
        },
    ),
    'sku-unit-economics-clv': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'annual_wacc_rate': '0.1000', 'brand_alias': 'NordicHome Demo'},
        {
            'cost_ledger_table': (
                ('6401-01', 'SKU-NH-201', 'Amazon US', 'VARIABLE', D('38500.00'), D('1.00')),
                ('6402-02', 'SKU-NH-202', 'Shopify DTC', 'SEMI_VARIABLE', D('21000.00'), D('0.65')),
            ),
            'cohort_metrics_table': (
                ('COH-2612-AMZ', 'SKU-NH-201', 'Amazon US', 540, D('41.00'), D('39.50'), D('154.00'), D('3.90')),
                ('COH-2612-DTC', 'SKU-NH-202', 'Shopify DTC', 420, D('52.00'), D('46.00'), D('198.00'), D('4.40')),
            ),
            'budget_bounds_table': (
                ('Amazon US', D('24000.00'), D('15000.00'), D('32000.00'), D('26000.00')),
                ('Shopify DTC', D('16000.00'), D('10000.00'), D('24000.00'), D('14000.00')),
            ),
        },
    ),
    'crossborder-vat-tax-prep': (
        {'base_currency': 'EUR', 'filing_period': '2026-Q4', 'brand_alias': 'NordicHome Demo'},
        {
            'jurisdiction_sales_table': (
                ('TXG-DE-AMZ', 'DE', 'marketplace', 'VAT_INCLUSIVE', D('29750.00'), D('4750.00'), D('4510.00'), D('240.00')),
                ('TXG-FR-DTC', 'FR', 'dtc_storefront', 'VAT_INCLUSIVE', D('16800.00'), D('2800.00'), D('0.00'), D('140.00')),
            ),
            'nexus_threshold_table': (
                ('DE', D('10000.00'), 200, 520, 365, True),
                ('FR', D('10000.00'), 200, 245, 365, False),
            ),
            'msrp_pricing_table': (
                ('SKU-NH-301', 'DE', D('19.20'), D('0.1500'), D('0.1900'), D('0.2400')),
                ('SKU-NH-302', 'FR', D('23.50'), D('0.1500'), D('0.2000'), D('0.2200')),
            ),
        },
    ),
    'demand-forecast-anomaly-guard': (
        {'base_currency': 'USD', 'planning_period': '2026-12', 'brand_alias': 'NordicHome Demo'},
        {
            'demand_history_table': (
                ('SKU-NH-401', 'Amazon US', '2026-11', D('480.00'), 20, 30, D('240.00'), D('0.00'), False),
                ('SKU-NH-402', 'Amazon EU', '2026-11', D('610.00'), 30, 30, D('0.00'), D('55.00'), True),
            ),
            'forecast_override_table': (
                ('REQ-2612-01', 'SKU-NH-401', 'Amazon US', D('130.00'), D('130.00'), 'APPROVED'),
                ('REQ-2612-02', 'SKU-NH-402', 'Amazon EU', D('290.00'), D('249.75'), 'CLAMPED'),
            ),
        },
    ),
    'demand-replenishment-planner': (
        {'base_currency': 'USD', 'planning_week': '2026-W50', 'brand_alias': 'NordicHome Demo'},
        {
            'sku_warehouse_inventory_table': (
                ('SKU-NH-501', 'US-WEST', D('90.00'), D('16.00'), D('4.00'), 64, 424, 210, 84),
                ('SKU-NH-502', 'US-EAST', D('55.00'), D('11.00'), D('4.00'), 40, 260, 150, 48),
            ),
            'supplier_moq_pack_table': (
                ('SKU-NH-501', 'FAC-SZ-01', 96, 24, D('0.024'), D('13.80')),
                ('SKU-NH-502', 'FAC-SZ-01', 72, 24, D('0.019'), D('10.90')),
            ),
            'resource_constraints_table': (
                ('LIM-BUD-01', 'category_budget_base', 'ALL', D('28000.00'), D('0.00'), D('28000.00')),
                ('LIM-CBM-01', 'warehouse_cbm', 'US-WEST', D('16.00'), D('0.00'), D('16.00')),
            ),
        },
    ),
    'inventory-aging-clearance-pnl': (
        {'base_currency': 'USD', 'snapshot_period': '2026-12', 'brand_alias': 'NordicHome Demo'},
        {
            'batch_aging_ledger_table': (
                ('AGE-26A', 'SKU-NH-601', 'US-WEST', 320, 80, 60, 20, 340, 195, 180, D('17.50')),
                ('AGE-26B', 'SKU-NH-602', 'DE-BER', 210, 30, 50, 0, 190, 52, 0, D('13.50')),
            ),
            'eight_path_rules_table': (
                ('PATH_01', 1, '站内阶梯折扣清仓', 120, 110, D('2310.00'), D('198.00')),
                ('PATH_02', 2, '组合捆绑满减清仓', 90, 70, D('1295.00'), D('126.00')),
            ),
        },
    ),
    'first-leg-freight-route-compare': (
        {'base_currency': 'USD', 'dispatch_period': '2026-12', 'brand_alias': 'NordicHome Demo'},
        {
            'shipment_cargo_table': (
                ('SHP-2612A', 'SKU-NH-701', 'US-LAX', 640, 20, D('58.00'), D('48.00'), D('38.00'), D('13.50'), False, '39241000', '39241000', D('26.00')),
                ('SHP-2612B', 'SKU-NH-702', 'DE-HAM', 320, 10, D('48.00'), D('38.00'), D('32.00'), D('16.00'), True, '85094000', '85094000', D('14.00')),
            ),
            'corridor_tariff_sla_table': (
                ('LAX-SEA-FAST', 'US-LAX', 'ocean_lcl', D('6000.00'), D('2.35'), D('175.00'), D('2400.00'), True, D('2.00'), D('2.00'), D('14.00'), D('3.00'), D('2.50')),
                ('HAM-AIR-DG', 'DE-HAM', 'air_express_dg', D('5000.00'), D('7.20'), D('155.00'), D('900.00'), True, D('1.00'), D('1.50'), D('4.50'), D('2.00'), D('1.50')),
            ),
            'customs_doc_audit_table': (
                ('SHP-2612A', True, True, True, True),
                ('SHP-2612B', True, True, True, True),
            ),
        },
    ),
    'category-strategy-tam-planner': (
        {'base_currency': 'USD', 'planning_period': '2026-12', 'brand_alias': 'NordicHome Demo'},
        {
            'market_sizing_table': (
                ('CAT-KIT-01', '厨房真空收纳', 'US', 'Amazon US', 1350000, D('0.17'), D('1.25'), D('46.00'), D('0.44'), D('0.08'), D('680000.00')),
                ('CAT-CLN-02', '无线桌面清洁', 'US', 'Shopify DTC', 980000, D('0.14'), D('1.40'), D('38.00'), D('0.42'), D('0.09'), D('410000.00')),
            ),
            'category_target_table': (
                ('CAT-KIT-01', D('340000.00'), D('430000.00'), D('400000.00'), D('0.36'), D('0.04'), D('54000.00'), D('148000.00'), False),
                ('CAT-CLN-02', D('225000.00'), D('280000.00'), D('305000.00'), D('0.41'), D('0.03'), D('41000.00'), D('102000.00'), False),
            ),
            'opportunity_score_table': (
                ('CAT-KIT-01', D('86.00'), D('84.00'), D('14.00'), D('156.00')),
                ('CAT-CLN-02', D('84.00'), D('89.00'), D('11.00'), D('162.00')),
            ),
        },
    ),
    'assortment-price-band-health': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo'},
        {
            'sku_channel_sales_table': (
                ('ASL-101', 'SKU-NH-801', 'CAT-COOK', 'BAND-MID', 'Amazon US', 'MATURE', 1150, D('80500.00'), D('4800.00'), D('3700.00'), D('72000.00'), D('28080.00'), D('85.50')),
                ('ASL-102', 'SKU-NH-801', 'CAT-COOK', 'BAND-MID', 'Shopify DTC', 'MATURE', 520, D('36400.00'), D('2200.00'), D('1200.00'), D('33000.00'), D('14190.00'), D('89.00')),
            ),
            'price_band_baseline_table': (
                ('BAND-LOW', '入门带 0-39 USD', D('48000.00'), D('44000.00')),
                ('BAND-MID', '核心带 40-89 USD', D('96000.00'), D('105000.00')),
            ),
            'basket_affinity_table': (
                ('SKU-NH-801', 'SKU-NH-805', 164, D('5412.00')),
                ('SKU-NH-802', 'SKU-NH-806', 98, D('4312.00')),
            ),
        },
    ),
    'target-margin-pricing-simulator': (
        {'base_currency': 'USD', 'simulation_window': '2026-12', 'promo_event_label': 'Winter-Promo', 'brand_alias': 'NordicHome Demo'},
        {
            'sku_cost_stack_table': (
                ('SKU-NH-901', 'Amazon US', D('82.00'), D('19.00'), D('8.60'), D('0.15'), D('0.00'), D('0.04'), D('6.00'), D('0.32'), D('0.18')),
                ('SKU-NH-902', 'Shopify DTC', D('96.00'), D('23.50'), D('9.00'), D('0.00'), D('0.03'), D('0.05'), D('8.00'), D('0.38'), D('0.22')),
            ),
            'competitor_quote_table': (
                ('CMP-101', 'SKU-NH-901', 'RivalHome A', 'Amazon US', D('79.90'), True, False),
                ('CMP-102', 'SKU-NH-901', 'RivalHome B', 'Amazon US', D('84.50'), True, False),
            ),
            'six_tier_step_table': (
                ('STEP-1', D('-0.10'), D('-1.60')),
                ('STEP-2', D('-0.05'), D('-1.35')),
            ),
        },
    ),
    'multilingual-listing-launch-gate': (
        {'base_currency': 'EUR', 'audit_period': '2026-12', 'compliance_standard_tag': 'EU-GPSR', 'brand_alias': 'NordicHome Demo'},
        {
            'erp_spec_conversion_table': (
                ('SKU-NH-111', 'DE', 'NET_WEIGHT', D('920.00'), 'g', D('0.001000'), 'kg', D('0.92')),
                ('SKU-NH-111', 'DE', 'PKG_LENGTH', D('26.40'), 'cm', D('1.000000'), 'cm', D('26.40')),
            ),
            'sku_tax_duty_table': (
                ('SKU-NH-111', 'DE', 'Amazon DE', '8509.40.00', D('210.00'), D('26.00'), D('150.00'), D('0.04'), D('0.19'), D('0.15'), D('0.35')),
                ('SKU-NH-112', 'GB', 'Amazon UK', '3924.10.00', D('185.00'), D('22.50'), D('135.00'), D('0.06'), D('0.20'), D('0.15'), D('0.30')),
            ),
        },
    ),
    'omnichannel-rfm-clv-segmentation': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'baseline_as_of_date': '2026-12-31', 'brand_alias': 'NordicHome Demo'},
        {
            'customer_rfm_snapshot_table': (
                ('USR-NA-001', 'Shopify DTC', 'TIER-GOLD', 'TIER-PLATINUM', 11, 10, D('1620.00'), D('70.00'), D('45.00'), D('1240.00')),
                ('USR-NA-002', 'Amazon US', 'TIER-PLATINUM', 'TIER-PLATINUM', 17, 12, D('1940.00'), D('95.00'), D('58.00'), D('1420.00')),
            ),
            'id_stitching_summary_table': (
                ('Shopify DTC', 460, 438, 12, 1),
                ('Amazon US', 540, 512, 14, 2),
            ),
        },
    ),
    'customer-churn-winback-lift': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'observation_window_days': 30, 'brand_alias': 'NordicHome Demo'},
        {
            'churn_screening_pool_table': (
                ('SEG-01', 'AT_RISK_DAY_60_90', 280, 7, 5, 8, 5, 130, 125),
                ('SEG-02', 'LAPSED_DAY_91_150', 320, 9, 6, 5, 6, 150, 144),
            ),
            'winback_experiment_strata_table': (
                ('SEG-01', 130, 27, D('3240.00'), 125, 11, D('1265.00'), D('195.00'), D('510.00')),
                ('SEG-02', 150, 23, D('2875.00'), 144, 9, D('1080.00'), D('230.00'), D('540.00')),
            ),
        },
    ),
    'reverse-rma-disposition-cost': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'warehouse_code': 'US-LAX-RMA'},
        {
            'rma_qc_reconciliation_table': (
                ('RMA-2612-01', 'SKU-NH-211', 'Amazon US', 'CHANGED_MIND', 14, 14, 0, D('88.00'), 'GRADE-A', 'GRADE-A', D('0.00'), 'RESTOCK_REVIEW_ONLY'),
                ('RMA-2612-02', 'SKU-NH-212', 'Shopify DTC', 'SIZE_EXCHANGE', 10, 10, 0, D('115.00'), 'GRADE-A', 'GRADE-A', D('0.00'), 'RESTOCK_REVIEW_ONLY'),
            ),
            'reverse_cost_ledger_table': (
                ('RMA-2612-01', D('1232.00'), D('1170.40'), D('86.00'), D('28.00'), D('61.60'), D('0.00')),
                ('RMA-2612-02', D('1150.00'), D('1092.50'), D('72.00'), D('22.00'), D('57.50'), D('0.00')),
            ),
        },
    ),
    'multichannel-ad-budget-iroas': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'total_budget_pool_base': '90000.00',
         'contingency_reserve_budget_base': '10000.00', 'brand_alias': 'NordicHome Demo', 'campaign_window_label': 'Q4-Peak'},
        {
            'channel_budget_pool_table': (
                ('Amazon US', 'US', 'PEAK', D('44000.00'), D('48000.00'), D('52000.00'), D('1.05'), D('27.50'), D('46.00')),
                ('Shopify DTC', 'US', 'WARMUP', D('30000.00'), D('32000.00'), D('36000.00'), D('1.15'), D('33.00'), D('54.00')),
            ),
            'geo_holdout_pairs_table': (
                ('GEO-US-01', 'US', 'Amazon US', False, D('96000.00'), D('162000.00'), D('94000.00'), D('108000.00'), D('13000.00'), D('56800.00')),
                ('GEO-US-02', 'US', 'Shopify DTC', False, D('64000.00'), D('106000.00'), D('62000.00'), D('71000.00'), D('9500.00'), D('36900.00')),
            ),
        },
    ),
}
