"""Desensitized cross-border sample datasets for workflow packs (Part 2: 16 packs)."""
from __future__ import annotations

from decimal import Decimal as D
from typing import Any

# Each entry: slug -> (scalars_dict, {slot_name: (row_tuple, ...), ...})
# Row tuples match exact column order of workflow_ir.json `required_columns`.
SAMPLES_PART2: dict[str, tuple[dict[str, Any], dict[str, tuple[tuple[Any, ...], ...]]]] = {
    'oem-supplier-sourcing-quote-rank': (
        {'base_currency': 'USD', 'sourcing_period': '2026-12', 'category_alias': 'KitchenAppliances'},
        {
            'supplier_capability_table': (
                ('VND-VN-01', 'Pacific Precision Mold', 'VN', D('93.00'), D('89.00'), D('86.00'), D('95.00'), D('0.30'), D('0.25'), D('0.25'), D('0.20'), True, True),
                ('VND-MY-02', 'Penang Alloy Works', 'MY', D('87.00'), D('85.00'), D('91.00'), D('89.00'), D('0.30'), D('0.25'), D('0.25'), D('0.20'), True, True),
            ),
            'moq_tiered_quote_table': (
                ('QT-VN-01', 'VND-VN-01', 'SKU-NH-171', 'FOB', 1000, 2200, D('11.40'), D('1.05'), D('0.92'), D('0.42')),
                ('QT-MY-02', 'VND-MY-02', 'SKU-NH-171', 'DDP', 1500, 2200, D('10.95'), D('1.30'), D('1.12'), D('0.48')),
            ),
        },
    ),
    'oem-should-cost-tco-negotiation': (
        {'base_currency': 'USD', 'negotiation_period': '2026-12', 'program_alias': 'Series-A-Refresh'},
        {
            'bom_should_cost_table': (
                ('BOM-A01', 'BLDC Motor Assembly', D('9.60'), D('8.35'), 14000),
                ('BOM-A02', 'Food-Grade Blade Module', D('3.95'), D('3.40'), 14000),
            ),
            'payment_tco_scenarios_table': (
                ('TERM-30', 'Net 30 Baseline', D('238000.00'), D('26500.00'), D('6400.00'), 30, 30, D('0.0800')),
                ('TERM-60', 'Net 60 Extended', D('238000.00'), D('26500.00'), D('6400.00'), 60, 30, D('0.0800')),
            ),
            'contract_clause_audit_table': (
                ('CLA-01', '来料质量索赔上限', D('22000.00'), D('28000.00'), False),
                ('CLA-02', '交期延误违约金上限', D('14000.00'), D('16000.00'), False),
            ),
        },
    ),
    'incoming-qc-aql-inspection-gate': (
        {'inspection_period': '2026-12', 'destination_market': 'US', 'inspection_standard': 'ISO-2859-1'},
        {
            'aql_lot_inspection_table': (
                ('LOT-2612A', 'SKU-NH-191', 'G-II', 3200, 200, 7, 8, 14, 15, 0, 2, 4),
                ('LOT-2612B', 'SKU-NH-192', 'G-II', 1200, 80, 5, 6, 10, 11, 0, 1, 3),
            ),
            'lab_spec_tolerance_table': (
                ('LAB-01', '额定功率偏差', 'W', D('451.00'), D('440.00'), D('465.00'), D('0.50')),
                ('LAB-02', '空载运行噪音', 'dB', D('61.80'), D('45.00'), D('68.00'), D('0.50')),
            ),
        },
    ),
    'supplier-otif-quality-scorecard': (
        {'base_currency': 'USD', 'review_period': '2026-Q4', 'portfolio_alias': 'Core-OEM-Panel'},
        {
            'supplier_performance_table': (
                ('VND-VN-01', 'Pacific Precision Mold', 'South-VN', 45, 44, 12000, 24, D('260000.00')),
                ('VND-MY-02', 'Penang Alloy Works', 'North-MY', 38, 36, 9500, 22, D('215000.00')),
            ),
        },
    ),
    'overseas-3pl-zone-network-cost': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'network_region': 'US-Lower48'},
        {
            'zip_zone_demand_table': (
                ('ZONE-W1', 'US-West', 'US-LAX-3PL', 'Zone-2', 1950, D('9.95'), D('7.15'), D('2.00')),
                ('ZONE-E1', 'US-East', 'US-EWR-3PL', 'Zone-3', 2250, D('13.60'), D('7.85'), D('2.30')),
            ),
            'warehouse_node_cost_table': (
                ('US-LAX-3PL', 'West', 85, D('23.50'), D('1650.00')),
                ('US-EWR-3PL', 'East', 95, D('25.50'), D('1950.00')),
            ),
        },
    ),
    'last-mile-carrier-sla-rate-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'audit_region': 'US-Domestic'},
        {
            'carrier_sla_lane_table': (
                ('UPS', 'Ground', 'Zone-2-4', 1350, 1323, 5),
                ('FEDEX', 'HomeDelivery', 'Zone-5-8', 980, 941, 7),
            ),
            'parcel_invoice_audit_table': (
                ('PCL-2601', 'UPS', 'Zone-3', D('4.00'), D('12.00'), D('10.00'), D('6.00'), D('139.00'), D('1.45'), D('1.20'), D('3.50'), D('14.20')),
                ('PCL-2602', 'FEDEX', 'Zone-6', D('5.00'), D('14.00'), D('10.00'), D('8.00'), D('139.00'), D('1.60'), D('1.45'), D('3.80'), D('21.15')),
            ),
        },
    ),
    'cross-warehouse-transfer-planner': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'region_scope': 'US-MultiNode'},
        {
            'warehouse_atp_table': (
                ('US-LAX-3PL', 'Shopify DTC', 'SKU-NH-231', 1750, 320, 220),
                ('US-FBA-EAST', 'Amazon US', 'SKU-NH-231', 190, 130, 45),
            ),
            'transfer_candidate_table': (
                ('XFR-2601', 'SKU-NH-231', 'US-LAX-3PL', 'US-FBA-EAST', 420, D('19.20'), D('1310.00'), D('336.00')),
                ('XFR-2602', 'SKU-NH-232', 'US-DFW-3PL', 'US-FBA-EAST', 260, D('14.80'), D('840.00'), D('218.00')),
            ),
        },
    ),
    'fba-3pl-shrinkage-claim-recovery': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'warehouse_scope': 'US-FBA-3PL'},
        {
            'shrinkage_ledger_table': (
                ('CLM-2601', 'US-FBA-ONT8', 'SKU-NH-241', 'INBOUND_SHORTAGE', 540, 512, D('25.00'), 20, 60, D('0.00')),
                ('CLM-2602', 'US-LAX-3PL', 'SKU-NH-242', 'BIN_LOSS', 320, 310, D('20.50'), 16, 45, D('41.00')),
            ),
            'refund_without_return_table': (
                ('REF-9101', 'Amazon US', 'SKU-NH-241', 'CLUST-NORTH', D('92.00'), False, 18, 10),
                ('REF-9102', 'Shopify DTC', 'SKU-NH-242', 'CLUST-SOUTH', D('68.00'), False, 13, 10),
            ),
        },
    ),
    'store-account-health-poa-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'account_group_scope': 'NA-EU-Core'},
        {
            'account_metrics_table': (
                ('SHOP-US-01', 'Amazon US', 2200, 11, 28, 2158, D('1.00'), D('4.00'), D('95.00'), 272, 200),
                ('SHOP-DE-02', 'Amazon DE', 1300, 16, 26, 1248, D('1.00'), D('4.00'), D('95.00'), 188, 200),
            ),
            'policy_violation_poa_table': (
                ('POA-2601', 'SHOP-DE-02', 'AUTHENTICITY', 12, D('19200.00'), 5, 4),
                ('POA-2602', 'SHOP-US-01', 'LISTING_POLICY', 4, D('3400.00'), 4, 4),
            ),
        },
    ),
    'brand-ip-contract-dispute-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'legal_entity_scope': 'US-DE-Holdings'},
        {
            'contract_redline_table': (
                ('RED-101', 'DIST-WEST', '产品责任上限', D('42000.00'), D('60000.00'), True, True),
                ('RED-102', 'SUP-EAST', '知识产权赔偿', D('85000.00'), D('75000.00'), True, False),
            ),
            'ip_dispute_exposure_table': (
                ('CASE-01', 'SKU-NH-261', 'TRADEMARK', D('16000.00'), D('11500.00'), D('4200.00'), D('8500.00')),
                ('CASE-02', 'SKU-NH-262', 'DESIGN_PATENT', D('6500.00'), D('4200.00'), D('1900.00'), D('3200.00')),
            ),
        },
    ),
    'product-safety-batch-recall-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'regulatory_scope': 'CPSC-EU-GPSR'},
        {
            'lot_trace_inventory_table': (
                ('BAT-2612A', 'SKU-NH-271', 'FBA-US', 1000, 600, 380, D('18.50'), D('6.20'), D('2.10'), D('10.00')),
                ('BAT-2612B', 'SKU-NH-272', '3PL-EU', 500, 180, 320, D('14.20'), D('4.80'), D('1.60'), D('8.00')),
            ),
            'safety_incident_severity_table': (
                ('SAF-01', 'BAT-2612A', 'CPSC', 3, True, 2),
                ('SAF-02', 'BAT-2612B', 'EU_GPSR', 1, False, 3),
            ),
        },
    ),
    'order-chargeback-fraud-risk-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'checkout_scope': 'DTC-Checkout-US'},
        {
            'order_risk_signal_table': (
                ('CHK-701', 'Shopify US', D('440.00'), D('0.3600'), True, True, False, 4, D('0.4200'), D('25.00')),
                ('CHK-702', 'Shopify US', D('195.00'), D('0.4100'), False, False, False, 1, D('0.0200'), D('25.00')),
            ),
            'cutoff_threshold_table': (
                (50, 19, D('6500.00'), 11, D('1320.00'), 2, D('580.00'), D('50.00')),
                (65, 16, D('5650.00'), 5, D('560.00'), 4, D('1050.00'), D('100.00')),
            ),
        },
    ),
    'omnichannel-expansion-pnl-model': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'expansion_scope': 'NA-UK-Omni'},
        {
            'channel_unit_pnl_table': (
                ('WALMART-US', 'US', D('130000.00'), D('0.31'), D('0.15'), D('0.12'), D('0.10'), D('0.07'), D('0.35'), D('6800.00'), D('44000.00')),
                ('TIKTOK-UK', 'GB', D('92000.00'), D('0.33'), D('0.10'), D('0.14'), D('0.15'), D('0.09'), D('0.32'), D('5600.00'), D('37000.00')),
            ),
            'entry_guardrail_table': (
                ('WALMART-US', D('16000.00'), D('6.00'), True),
                ('TIKTOK-UK', D('10500.00'), D('6.00'), True),
            ),
        },
    ),
    'b2b-ka-retail-rebate-quote-desk': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'retail_region_scope': 'NorthAmerica-KA'},
        {
            'ka_quote_tier_table': (
                ('QKA-01', 'KA-NORDIC-W', 'SKU-NH-301', 2200, D('44.00'), D('19.50'), D('0.06'), D('0.03'), D('0.02'), 60, D('0.08'), D('35.00')),
                ('QKA-02', 'KA-METRO-E', 'SKU-NH-302', 1600, D('58.00'), D('27.50'), D('0.08'), D('0.04'), D('0.02'), 90, D('0.08'), D('38.00')),
            ),
            'ka_credit_guardrail_table': (
                ('KA-NORDIC-W', D('260000.00'), D('88000.00'), True),
                ('KA-METRO-E', D('160000.00'), D('76000.00'), True),
            ),
        },
    ),
    'creator-affiliate-roi-commission': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'campaign_wave_label': 'Winter-Creator-W1'},
        {
            'creator_vetting_table': (
                ('nordickitchen_mia', 'TikTok', D('89.50'), D('6.40'), D('4.20'), D('75.00'), D('12.00')),
                ('brewcraft_owen', 'YouTube', D('82.00'), D('5.10'), D('7.60'), D('75.00'), D('12.00')),
            ),
            'creator_economics_table': (
                ('nordickitchen_mia', 12, D('24.00'), D('0.88'), D('850.00'), D('0.12'), D('0.48'), D('17500.00')),
                ('brewcraft_owen', 10, D('24.00'), D('0.74'), D('620.00'), D('0.10'), D('0.46'), D('9400.00')),
            ),
        },
    ),
    'integrated-campaign-budget-iroas': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'brand_alias': 'NordicHome Demo', 'campaign_theme': 'Holiday-Brand-Lift'},
        {
            'campaign_channel_budget_table': (
                ('META-BRAND', 'Wave-1', D('19000.00'), D('52000.00'), D('24000.00'), D('0.45')),
                ('YOUTUBE-PR', 'Wave-1', D('13000.00'), D('27000.00'), D('18000.00'), D('0.43')),
            ),
            'claim_consistency_table': (
                ('CRE-101', 'META-BRAND', 'US', True, True),
                ('CRE-102', 'YOUTUBE-PR', 'US', True, False),
            ),
        },
    ),
}
