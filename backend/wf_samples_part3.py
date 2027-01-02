"""Desensitized cross-border sample datasets for workflow packs (Part 3: 8 packs ST-933..ST-940)."""
from __future__ import annotations

from decimal import Decimal as D
from typing import Any

# Each entry: slug -> (scalars_dict, {slot_name: (row_tuple, ...), ...})
# Row tuples match exact column order of workflow_ir.json `required_columns`.
SAMPLES_PART3: dict[str, tuple[dict[str, Any], dict[str, tuple[tuple[Any, ...], ...]]]] = {
    'product-prd-acceptance-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'brand_alias': 'Solstice Brew Studio', 'launch_wave_label': 'Demo Public Trial Espresso Grinder Gate'},
        {
            'prd_acceptance_table': (
                ('DEMO-PRD-901', 'DEMO-GRD-11', 'US', 9, 9, D('0.60'), D('89.50')),
                ('DEMO-PRD-902', 'DEMO-GRD-11', 'US', 7, 7, D('0.40'), D('86.50')),
            ),
            'milestone_schedule_table': (
                ('DEMO-MIL-901', 'DEMO-GRD-11', 'Demo DVT Burr Calibration', 18, 28, 30, 73, D('16.75')),
                ('DEMO-MIL-902', 'DEMO-GRD-11', 'Demo PVT Safety Packaging', 14, 42, 43, 73, D('16.75')),
            ),
        },
    ),
    'search-ranking-drift-bias-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'brand_alias': 'CedarTrail Lifestyle DTC', 'experiment_label': 'Demo Public Trial Ranking Stability Audit'},
        {
            'feature_drift_bin_table': (
                ('DEMO-BIN-901', 'demo_price_tier_a', D('0.3300'), D('0.3100')),
                ('DEMO-BIN-902', 'demo_price_tier_b', D('0.4200'), D('0.4300')),
                ('DEMO-BIN-903', 'demo_price_tier_c', D('0.2500'), D('0.2600')),
            ),
            'ranking_slot_perf_table': (
                ('DEMO-SLOT-901', 'Demo Homepage Discovery', 74500, D('0.0410'), D('0.0480'), D('77.50'), D('0.0435'), D('0.0505'), D('79.00'), D('0.43')),
                ('DEMO-SLOT-902', 'Demo Search Listing Grid', 53200, D('0.0580'), D('0.0610'), D('69.50'), D('0.0600'), D('0.0635'), D('71.00'), D('0.41')),
            ),
        },
    ),
    'listing-claim-compliance-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'brand_alias': 'HarborPure Kitchen Demo', 'compliance_batch_label': 'Demo Public Trial Claim Compliance Gate'},
        {
            'claim_evidence_table': (
                ('DEMO-CLM-901', 'DEMO-CUP-11', 'US', 'FOOD_GRADE_SILICONE', True, '2026-06-10', '2027-01-25', 60),
                ('DEMO-CLM-902', 'DEMO-CUP-12', 'US', 'DISHWASHER_SAFE_TEST', True, '2026-06-10', '2026-07-15', 60),
            ),
            'restricted_policy_table': (
                ('DEMO-RUL-901', 'DEMO-CUP-11', 'US', 'US-CPSC-CHILDREN-LEAD', D('19450.00'), D('0.2500'), D('4350.00'), True),
                ('DEMO-RUL-902', 'DEMO-CUP-12', 'US', 'US-FTC-MADE-IN-LABEL', D('13750.00'), D('0.0800'), D('2650.00'), False),
            ),
        },
    ),
    'customs-hs-origin-duty-gate': (
        {'base_currency': 'USD', 'analysis_period': '2026-06', 'brand_alias': 'BeaconPort Logistics Demo', 'shipment_batch_label': 'Demo Public Trial Customs Duty Gate'},
        {
            'customs_declaration_table': (
                ('DEMO-DECL-901', 'DEMO-WAF-11', 'US', '8516.72.0000', D('31250.00'), D('11750.00'), D('0.5200'), D('2340.00'), D('185.00'), D('0.0530'), D('0.0750'), D('0.0400')),
                ('DEMO-DECL-902', 'DEMO-MUG-12', 'US', '9617.00.1000', D('18640.00'), D('10250.00'), D('0.5200'), D('1420.00'), D('115.00'), D('0.0720'), D('0.1000'), D('0.0300')),
            ),
            'hs_permit_compliance_table': (
                ('DEMO-PERM-901', 'DEMO-WAF-11', '8516.72.0000', 3, 3, D('33775.00'), D('0.0045'), 5),
                ('DEMO-PERM-902', 'DEMO-MUG-12', '9617.00.1000', 2, 2, D('20175.00'), D('0.0045'), 5),
            ),
        },
    ),
    'livestream-conversion-risk-audit': (
        {'base_currency': 'USD', 'analysis_period': '2026-08', 'storefront_alias': 'DemoPulse Kitchen US', 'session_label': 'Summer Live Trial Session'},
        {
            'live_slot_conversion_table': (
                ('DEMO-SL-01', 'DEMO-SKU-LV-01', 31500, D('3780.00'), D('0.51'), D('0.07'), D('335.00'), D('275.00')),
                ('DEMO-SL-02', 'DEMO-SKU-LV-02', 26400, D('2640.00'), D('0.49'), D('0.07'), D('245.00'), D('195.00')),
            ),
            'minute_traffic_table': (
                ('DEMO-CP-01', '16:15 UTC', 1185, D('1145.00'), D('115.00')),
                ('DEMO-CP-02', '16:45 UTC', 1240, D('1195.00'), D('105.00')),
            ),
            'compliance_event_table': (
                ('DEMO-EV-01', 'price_anchor_disclosure_gap', D('1.25'), 2),
            ),
        },
    ),
    'mega-promo-war-room-margin-pnl': (
        {'base_currency': 'USD', 'analysis_period': '2026-09', 'campaign_event_name': 'Autumn Deal Trial US', 'storefront_alias': 'DemoCraft Home US'},
        {
            'promo_sku_pnl_table': (
                ('DEMO-PM-01', 'DEMO-SKU-PM-01', D('74.00'), D('0.15'), D('62.00'), D('29.00'), D('24.00'), 240, 410, D('1150.00'), D('3150.00')),
                ('DEMO-PM-02', 'DEMO-SKU-PM-02', D('108.00'), D('0.20'), D('86.00'), D('41.00'), D('32.00'), 130, 270, D('1350.00'), D('3450.00')),
            ),
            'war_room_pacing_table': (
                ('DEMO-WR-01', 'Demo Deal Slot A', D('38500.00'), D('41200.00'), 1440, D('48.00')),
            ),
        },
    ),
    'member-tier-perks-cost-roi': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'program_alias': 'DemoClub US Trial Loyalty', 'storefront_alias': 'DemoCraft US DTC'},
        {
            'perk_issuance_recon_table': (
                ('DEMO-RC-01', 'SILVER', 'welcome_coupon', D('1725.00'), D('1725.00')),
                ('DEMO-RC-02', 'GOLD', 'free_shipping_voucher', D('2675.00'), D('2675.00')),
            ),
            'member_tier_economics_table': (
                ('DEMO-TR-01', 'SILVER', 950, D('1425.00'), D('675.00'), D('525.00'), D('275.00'), D('19850.00'), D('5125.00'), D('1975.00')),
                ('DEMO-TR-02', 'GOLD', 420, D('1875.00'), D('925.00'), D('775.00'), D('525.00'), D('29450.00'), D('7925.00'), D('2725.00')),
            ),
        },
    ),
    'pdp-video-cro-funnel-experiment': (
        {'base_currency': 'USD', 'analysis_period': '2026-12', 'storefront_alias': 'DemoStore US Trial', 'funnel_scope_label': 'Demo PDP Video & Checkout Trial'},
        {
            'funnel_stage_dropoff_table': (
                ('DEMO-STG-01', 'PDP View to Add-to-Cart', 62500, 5625, D('0.014'), D('84.00'), D('0.46')),
                ('DEMO-STG-02', 'Cart to Paid Order', 5625, 3375, D('0.032'), D('84.00'), D('0.46')),
            ),
            'cro_experiment_hypothesis_table': (
                ('DEMO-EXP-01', 'Demo 12s Hero Video Feature Cut', D('0.088'), D('0.104'), D('1.96'), D('0.84'), 1050, D('8.20'), D('8.10'), D('7.60')),
                ('DEMO-EXP-02', 'Demo Checkout Express Pay Placement', D('0.580'), D('0.625'), D('1.96'), D('0.84'), 380, D('7.80'), D('8.40'), D('8.20')),
            ),
        },
    ),
}
