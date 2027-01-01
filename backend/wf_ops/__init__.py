"""Modular deterministic operator registry and Wave WF-2/WF-3/WF-5 pack dispatchers."""
from __future__ import annotations

from typing import Any, Callable

from ..store_wf_calculators import (
    build_pnl_margin_waterfall, cashflow_13week_stress_test, classify_revenue_variances,
    reconcile_dual_basis_revenue, safety_stock_reorder_point,
)
from . import finance_ops, growth_ops, logistics_ops, merch_ops, sourcing_ops, supply_ops
from .growth_merch_views import (
    WF3_GROWTH_MERCH_SLUGS, assemble_growth_merch_deliverables,
    build_growth_merch_ui_blocks, build_growth_merch_workbook, validate_growth_merch_view_guards,
)
from .src_3pl_views import (
    WF5_SRC_3PL_SLUGS, assemble_src_3pl_deliverables,
    build_src_3pl_ui_blocks, build_src_3pl_workbook, validate_src_3pl_view_guards,
)

WF_OPERATOR_REGISTRY: dict[str, Callable[..., dict[str, Any]]] = {
    'reconcile_dual_basis_revenue': reconcile_dual_basis_revenue,
    'classify_revenue_variances': classify_revenue_variances,
    'build_pnl_margin_waterfall': build_pnl_margin_waterfall,
    'safety_stock_reorder_point': safety_stock_reorder_point,
    'cashflow_13week_stress_test': cashflow_13week_stress_test,
    'verify_psp_batch_completeness': finance_ops.verify_psp_batch_completeness,
    'three_way_match_payment_txns': finance_ops.three_way_match_payment_txns,
    'generate_adjustment_journal_drafts': finance_ops.generate_adjustment_journal_drafts,
    'separate_fixed_variable_costs': finance_ops.separate_fixed_variable_costs,
    'compute_cohort_dcf_clv_payback': finance_ops.compute_cohort_dcf_clv_payback,
    'optimize_constrained_cac_budget': finance_ops.optimize_constrained_cac_budget,
    'normalize_tax_net_proceeds': finance_ops.normalize_tax_net_proceeds,
    'evaluate_economic_nexus_thresholds': finance_ops.evaluate_economic_nexus_thresholds,
    'solve_tax_consistent_msrp': finance_ops.solve_tax_consistent_msrp,
    'scan_demand_anomalies_with_stockout_guard': supply_ops.scan_demand_anomalies_with_stockout_guard,
    'apply_clamped_forecast_adjustments': supply_ops.apply_clamped_forecast_adjustments,
    'compute_safety_stock_and_target_level': supply_ops.compute_safety_stock_and_target_level,
    'round_replenishment_qty_moq_casepack': supply_ops.round_replenishment_qty_moq_casepack,
    'enforce_multi_resource_constraints': supply_ops.enforce_multi_resource_constraints,
    'compute_sellable_inventory_turnover': supply_ops.compute_sellable_inventory_turnover,
    'classify_batch_inventory_risk': supply_ops.classify_batch_inventory_risk,
    'run_eight_path_clearance_waterfall': supply_ops.run_eight_path_clearance_waterfall,
    'verify_customs_docs_and_hs_codes': supply_ops.verify_customs_docs_and_hs_codes,
    'audit_five_leg_logistics_sla': supply_ops.audit_five_leg_logistics_sla,
    'optimize_cross_border_fulfillment_routes': supply_ops.optimize_cross_border_fulfillment_routes,
    'compute_bottom_up_tam_sam_som': merch_ops.compute_bottom_up_tam_sam_som,
    'assign_category_roles_decision_tree': merch_ops.assign_category_roles_decision_tree,
    'balance_group_gmv_margin_targets': merch_ops.balance_group_gmv_margin_targets,
    'rank_opportunity_with_constraint_penalties': merch_ops.rank_opportunity_with_constraint_penalties,
    'analyze_eight_dim_sales_structure': merch_ops.analyze_eight_dim_sales_structure,
    'score_assortment_rag_health': merch_ops.score_assortment_rag_health,
    'verify_five_layer_assortment_closure': merch_ops.verify_five_layer_assortment_closure,
    'normalize_and_clean_competitor_quotes': merch_ops.normalize_and_clean_competitor_quotes,
    'solve_target_margin_and_floor_price': merch_ops.solve_target_margin_and_floor_price,
    'simulate_six_tier_price_sensitivity': merch_ops.simulate_six_tier_price_sensitivity,
    'audit_price_rules_and_promo_stacking': merch_ops.audit_price_rules_and_promo_stacking,
    'convert_metric_to_locale_specs': merch_ops.convert_metric_to_locale_specs,
    'diff_historical_listing_export_defects': merch_ops.diff_historical_listing_export_defects,
    'compute_cross_border_sku_tax_fee_matrix': merch_ops.compute_cross_border_sku_tax_fee_matrix,
    'run_prelaunch_listing_readiness_gate': merch_ops.run_prelaunch_listing_readiness_gate,
    'stitch_omnichannel_customer_events': growth_ops.stitch_omnichannel_customer_events,
    'score_rfm_tiers_with_boundary_rules': growth_ops.score_rfm_tiers_with_boundary_rules,
    'compute_tier_migration_and_attribution': growth_ops.compute_tier_migration_and_attribution,
    'calculate_retention_linked_member_clv': growth_ops.calculate_retention_linked_member_clv,
    'engineer_lifecycle_churn_features': growth_ops.engineer_lifecycle_churn_features,
    'score_churn_risk_and_scrub_contactable': growth_ops.score_churn_risk_and_scrub_contactable,
    'evaluate_stratified_winback_incrementality': growth_ops.evaluate_stratified_winback_incrementality,
    'audit_experiment_data_closure': growth_ops.audit_experiment_data_closure,
    'verify_reverse_waybill_and_rma_crossmatch': growth_ops.verify_reverse_waybill_and_rma_crossmatch,
    'reconcile_rma_vs_qc_four_dimensions': growth_ops.reconcile_rma_vs_qc_four_dimensions,
    'match_return_disposition_rules': growth_ops.match_return_disposition_rules,
    'attribute_reverse_fulfillment_costs': growth_ops.attribute_reverse_fulfillment_costs,
    'allocate_multichannel_ad_budget': growth_ops.allocate_multichannel_ad_budget,
    'backsolve_three_stage_cpa_and_kpi_funnel': growth_ops.backsolve_three_stage_cpa_and_kpi_funnel,
    'evaluate_geo_holdout_did_iroas': growth_ops.evaluate_geo_holdout_did_iroas,
    'audit_ad_compliance_and_inventory_guardrails': growth_ops.audit_ad_compliance_and_inventory_guardrails,
    'score_supplier_capability_weighted_matrix': sourcing_ops.score_supplier_capability_weighted_matrix,
    'compare_moq_tiered_landed_quotes': sourcing_ops.compare_moq_tiered_landed_quotes,
    'rank_shortlist_with_qualification_gates': sourcing_ops.rank_shortlist_with_qualification_gates,
    'decompose_bom_should_cost_waterfall': sourcing_ops.decompose_bom_should_cost_waterfall,
    'compute_procurement_tco_and_payment_npv': sourcing_ops.compute_procurement_tco_and_payment_npv,
    'audit_commercial_contract_clause_deltas': sourcing_ops.audit_commercial_contract_clause_deltas,
    'resolve_iso2859_aql_sampling_plan': sourcing_ops.resolve_iso2859_aql_sampling_plan,
    'verify_lab_inspection_spec_tolerances': sourcing_ops.verify_lab_inspection_spec_tolerances,
    'classify_lot_defect_acceptance_verdict': sourcing_ops.classify_lot_defect_acceptance_verdict,
    'compute_supplier_otif_and_dppm_metrics': sourcing_ops.compute_supplier_otif_and_dppm_metrics,
    'calculate_spend_hhi_concentration_index': sourcing_ops.calculate_spend_hhi_concentration_index,
    'assign_vendor_tier_and_rectification_gate': sourcing_ops.assign_vendor_tier_and_rectification_gate,
    'cluster_order_zip_zone_demand': logistics_ops.cluster_order_zip_zone_demand,
    'simulate_multi_node_3pl_storage_and_zone_shipping': logistics_ops.simulate_multi_node_3pl_storage_and_zone_shipping,
    'solve_cost_sla_pareto_warehouse_split': logistics_ops.solve_cost_sla_pareto_warehouse_split,
    'compute_carrier_lane_otd_and_damage_rates': logistics_ops.compute_carrier_lane_otd_and_damage_rates,
    'audit_dim_weight_fuel_residential_surcharges': logistics_ops.audit_dim_weight_fuel_residential_surcharges,
    'rank_carrier_rate_cards_by_zone_weight_band': logistics_ops.rank_carrier_rate_cards_by_zone_weight_band,
    'allocate_multichannel_available_to_promise': logistics_ops.allocate_multichannel_available_to_promise,
    'evaluate_interwarehouse_transfer_net_benefit': logistics_ops.evaluate_interwarehouse_transfer_net_benefit,
    'prioritize_stockout_avoidance_transfer_plan': logistics_ops.prioritize_stockout_avoidance_transfer_plan,
    'reconcile_inbound_receiving_and_bin_shrinkage': logistics_ops.reconcile_inbound_receiving_and_bin_shrinkage,
    'compute_reimbursement_claim_window_and_value': logistics_ops.compute_reimbursement_claim_window_and_value,
    'detect_serial_refund_without_return_leakage': logistics_ops.detect_serial_refund_without_return_leakage,
}

WF_PACK_RUNNERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    'payment-psp-reconciliation': finance_ops.run_payment_psp_reconciliation,
    'sku-unit-economics-clv': finance_ops.run_sku_unit_economics_clv,
    'crossborder-vat-tax-prep': finance_ops.run_crossborder_vat_tax_prep,
    'demand-forecast-anomaly-guard': supply_ops.run_demand_forecast_anomaly_guard,
    'demand-replenishment-planner': supply_ops.run_demand_replenishment_planner,
    'inventory-aging-clearance-pnl': supply_ops.run_inventory_aging_clearance_pnl,
    'first-leg-freight-route-compare': supply_ops.run_first_leg_freight_route_compare,
    'category-strategy-tam-planner': merch_ops.run_category_strategy_tam_planner,
    'assortment-price-band-health': merch_ops.run_assortment_price_band_health,
    'target-margin-pricing-simulator': merch_ops.run_target_margin_pricing_simulator,
    'multilingual-listing-launch-gate': merch_ops.run_multilingual_listing_launch_gate,
    'omnichannel-rfm-clv-segmentation': growth_ops.run_omnichannel_rfm_clv_segmentation,
    'customer-churn-winback-lift': growth_ops.run_customer_churn_winback_lift,
    'reverse-rma-disposition-cost': growth_ops.run_reverse_rma_disposition_cost,
    'multichannel-ad-budget-iroas': growth_ops.run_multichannel_ad_budget_iroas,
    'oem-supplier-sourcing-quote-rank': sourcing_ops.run_oem_supplier_sourcing_quote_rank,
    'oem-should-cost-tco-negotiation': sourcing_ops.run_oem_should_cost_tco_negotiation,
    'incoming-qc-aql-inspection-gate': sourcing_ops.run_incoming_qc_aql_inspection_gate,
    'supplier-otif-quality-scorecard': sourcing_ops.run_supplier_otif_quality_scorecard,
    'overseas-3pl-zone-network-cost': logistics_ops.run_overseas_3pl_zone_network_cost,
    'last-mile-carrier-sla-rate-audit': logistics_ops.run_last_mile_carrier_sla_rate_audit,
    'cross-warehouse-transfer-planner': logistics_ops.run_cross_warehouse_transfer_planner,
    'fba-3pl-shrinkage-claim-recovery': logistics_ops.run_fba_3pl_shrinkage_claim_recovery,
}


def dispatch_wf_operator(name: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
    if (fn := WF_OPERATOR_REGISTRY.get(name)) is None:
        raise KeyError(f'UNKNOWN_WF_OPERATOR:{name}')
    return fn(*args, **kwargs)


__all__ = [
    'WF3_GROWTH_MERCH_SLUGS', 'WF5_SRC_3PL_SLUGS', 'WF_OPERATOR_REGISTRY', 'WF_PACK_RUNNERS',
    'assemble_growth_merch_deliverables', 'assemble_src_3pl_deliverables',
    'build_growth_merch_ui_blocks', 'build_growth_merch_workbook',
    'build_src_3pl_ui_blocks', 'build_src_3pl_workbook', 'dispatch_wf_operator',
    'validate_growth_merch_view_guards', 'validate_src_3pl_view_guards',
]
