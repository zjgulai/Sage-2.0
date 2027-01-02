"""Desensitized cross-border sample datasets for workflow packs (Part 4: 8 packs ST-941..ST-948)."""
from __future__ import annotations

from decimal import Decimal as D
from typing import Any

# Each entry: slug -> (scalars_dict, {slot_name: (row_tuple, ...), ...})
# Row tuples match exact column order of workflow_ir.json `required_columns`.
SAMPLES_PART4: dict[str, tuple[dict[str, Any], dict[str, tuple[tuple[Any, ...], ...]]]] = {
    # DEMO-ST-941-01
    'annual-budget-rolling-forecast': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'group_alias': 'BeaconHarbor Global Demo', 'budget_cycle_label': 'Demo Public Trial FY2026 Rolling Forecast'},
        {
            'budget_three_statement_table': (
                ('DEMO-ENT-9411', 'US', 'DEMO-BH-US', D('335120.00'), D('134048.00'), D('43566.00'), D('40214.00'), D('33512.00'), D('12380.00'), D('8940.00'), D('14660.00'), D('104350.00'), D('152150.00')),
                ('DEMO-ENT-9412', 'US', 'DEMO-BH-CA', D('178450.00'), D('69595.00'), D('21414.00'), D('24983.00'), D('21414.00'), D('6244.00'), D('4320.00'), D('7180.00'), D('56720.00'), D('80020.00')),
            ),
            'rolling_forecast_period_table': (
                ('DEMO-PER-9411', 'US', '2026-Q1', 'CLOSED', D('124300.00'), D('128950.00'), D('0.00')),
                ('DEMO-PER-9412', 'US', '2026-Q2', 'CLOSED', D('127800.00'), D('131420.00'), D('0.00')),
                ('DEMO-PER-9413', 'US', '2026-Q3', 'OPEN', D('129650.00'), D('0.00'), D('132180.00')),
                ('DEMO-PER-9414', 'US', '2026-Q4', 'OPEN', D('131820.00'), D('0.00'), D('135240.00')),
            ),
            'assumption_shock_table': (
                ('DEMO-STRESS-9411', '公开样本旺季增量情景', D('101240.00'), D('37600.00'), D('0.4100'), D('3280.00'), D('4890.00')),
                ('DEMO-STRESS-9412', '公开样本运费温和上浮情景', D('101240.00'), D('-14350.00'), D('0.4100'), D('5190.00'), D('2740.00')),
            ),
        },
    ),
    # DEMO-ST-942-01
    'fx-hedge-exposure-landed-cost': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'treasury_alias': 'BeaconHarbor FX Treasury Demo', 'fx_cycle_label': 'Demo Public Trial FX Hedge & Landed Cost'},
        {
            'fx_exposure_hedge_table': (
                ('DEMO-FX-9421', 'DE', 'EUR', D('168500.00'), D('41200.00'), D('1.0940'), D('1.0580'), D('1.0870'), D('0.7000')),
                ('DEMO-FX-9422', 'CA', 'CAD', D('134800.00'), D('29400.00'), D('0.7420'), D('0.7180'), D('0.7360'), D('0.7500')),
            ),
            'fx_repricing_threshold_table': (
                ('DEMO-RP-9421', 'DEMO-BLEND-91', 'EUR', D('26.40'), D('54.00'), D('0.2300'), D('0.1500'), D('1.0580')),
                ('DEMO-RP-9422', 'DEMO-THERM-92', 'CAD', D('19.80'), D('49.00'), D('0.2400'), D('0.1500'), D('0.7180')),
            ),
            'landed_cost_stack_table': (
                ('DEMO-LC-9421', 'DEMO-BLEND-91', 'DE', D('15320.00'), D('3460.00'), D('1290.00'), D('595.00'), D('315.00')),
                ('DEMO-LC-9422', 'DEMO-THERM-92', 'CA', D('13780.00'), D('2890.00'), D('1140.00'), D('520.00'), D('275.00')),
            ),
        },
    ),
    # DEMO-ST-943-01
    'group-kpi-variance-correction': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'group_alias': 'DemoNorth Global Trial Group', 'review_cycle_label': 'DEMO-Q4-M3-Review', 'group_gmv_target_base': D('487500.00'), 'group_ebit_target_base': D('69250.00')},
        {
            'dept_kpi_rollup_table': (
                ('DEMO-BU-NA-01', 'DEMO-NA-CORE', 'US', D('295250.00'), D('41750.00'), 3500, 3650, D('84.00'), D('85.50'), D('25.20'), D('26.10')),
                ('DEMO-BU-NA-02', 'DEMO-NA-GROW', 'US', D('192250.00'), D('27500.00'), 2600, 2450, D('74.00'), D('73.20'), D('21.40'), D('20.80')),
            ),
            'gap_closure_lever_table': (
                ('DEMO-LVR-01', 'DEMO-NA-GROW', 'bundle_mix_uplift', 320, D('23.50'), D('1325.00'), D('0.8500')),
            ),
        },
    ),
    # DEMO-ST-944-01
    'retail-internal-control-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'entity_group_alias': 'DemoAudit US Trial Entity', 'audit_contact_alias': 'demo-audit@example.com', 'materiality_threshold_base': D('27350.00')},
        {
            'control_sampling_table': (
                ('DEMO-CTRL-01', 'procurement_three_way_match', 45, 1, D('0.0220'), D('0.0500'), D('3125.00'), 22),
                ('DEMO-CTRL-02', 'treasury_payment_dual_sign', 35, 0, D('0.0210'), D('0.0450'), D('0.00'), 0),
            ),
            'procurement_sod_table': (
                ('DEMO-TXN-01', 'DEMO-ENT-US', 'DEMO-USR-REQ-01', 'DEMO-USR-APR-02', 'DEMO-USR-PAY-03', 220, D('51.50'), 220, D('11330.00')),
                ('DEMO-TXN-02', 'DEMO-ENT-US', 'DEMO-USR-REQ-04', 'DEMO-USR-APR-05', 'DEMO-USR-PAY-06', 180, D('68.25'), 180, D('12285.00')),
            ),
        },
    ),
    # DEMO-ST-945-01
    'presale-advisory-routing-guard': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'desk_alias': 'DemoBridge US Trial Presale Desk', 'storefront_alias': 'DemoBridge Home US'},
        {
            'presale_routing_sla_table': (
                ('DEMO-PQ-01', 'en-US', 'overseas_warehouse', 360, 342, 27, 44, D('27.25')),
                ('DEMO-PQ-02', 'fr-CA', 'direct_parcel_ddp', 190, 181, 19, 26, D('31.75')),
            ),
            'presale_reply_guardrail_table': (
                ('DEMO-PA-01', 'en-US', 'size_chart_and_fabric_spec', 140, 137, 0, D('129.50')),
                ('DEMO-PA-02', 'fr-CA', 'duty_clear_and_care_guide', 85, 83, 0, D('153.25')),
            ),
        },
    ),
    # DEMO-ST-946-01
    'multilingual-complaint-sla-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'desk_alias': 'DemoCare US Trial Complaint Desk', 'storefront_alias': 'DemoCare US Store'},
        {
            'complaint_sla_ticket_table': (
                ('DEMO-CM-01', 'en-US', 'shopify_support_queue', D('195.00'), False, D('0.1200'), D('16.00'), D('64.00'), D('355.00'), D('0.2000')),
                ('DEMO-CM-02', 'fr-CA', 'amazon_atoz_queue', D('165.00'), False, D('0.1400'), D('18.00'), D('58.00'), D('275.00'), D('0.2000')),
            ),
            'fault_attribution_table': (
                ('DEMO-FL-01', 'CARRIER_LOGISTICS', 1, D('55.00')),
                ('DEMO-FL-02', 'FACTORY_QUALITY', 1, D('45.00')),
            ),
        },
    ),
    # DEMO-ST-947-01
    'pr-media-sentiment-fact-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'brand_alias': 'SolsticeCraft Living Demo', 'campaign_cycle_label': 'Demo Public Trial Media Sentiment Fact Gate'},
        {
            'media_coverage_sentiment_table': (
                ('DEMO-COV-901', 'Cascadia Tech Ledger', 'TIER1', 'US', D('3.60'), D('-21.50'), 53, 365, 19, D('11.50')),
                ('DEMO-COV-902', 'Bayview Home Chronicle', 'TIER2', 'US', D('2.40'), D('47.50'), 31, 235, 5, D('7.50')),
            ),
            'pr_fact_claim_table': (
                ('DEMO-CLM-901', 'Battery Durability Test Summary', 7, 7, True, D('16750.00')),
                ('DEMO-CLM-902', 'Recycled Enclosure Material Note', 4, 4, True, D('13350.00')),
            ),
        },
    ),
    # DEMO-ST-948-01
    'retail-data-quality-lineage-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'warehouse_alias': 'Pinecrest Commerce Demo', 'migration_wave_label': 'Demo Public Trial Retail DQ & Lineage Gate'},
        {
            'dq_dimension_audit_table': (
                ('DEMO-DQ-9-01', 'completeness', D('0.2000'), 52000, 145, D('0.9950')),
                ('DEMO-DQ-9-02', 'uniqueness', D('0.1500'), 52000, 52, D('0.9980')),
                ('DEMO-DQ-9-03', 'timeliness', D('0.1500'), 42000, 798, D('0.9900')),
                ('DEMO-DQ-9-04', 'validity', D('0.2000'), 52000, 168, D('0.9950')),
                ('DEMO-DQ-9-05', 'consistency', D('0.1500'), 42000, 136, D('0.9940')),
                ('DEMO-DQ-9-06', 'accuracy', D('0.1500'), 52000, 114, D('0.9950')),
            ),
            'lineage_blast_radius_table': (
                ('DEMO-LIN-901', 'dwd_oms_demo_order_fact', 'ads_demo_channel_margin', True, D('243500.00'), 11, 2),
                ('DEMO-LIN-902', 'dwd_wms_demo_stock_snap', 'ads_demo_stock_cover', False, D('178250.00'), 9, 0),
            ),
            'cross_system_recon_table': (
                ('DEMO-REC-901', 'DEMO_WEST_WMS_HUB', D('364250.00'), D('361420.00'), D('0.0050')),
                ('DEMO-REC-902', 'DEMO_EAST_3PL_HUB', D('158750.00'), D('158310.00'), D('0.0050')),
            ),
        },
    ),
}
