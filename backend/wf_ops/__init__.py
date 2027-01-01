"""Modular deterministic operator registry and Wave WF-2 pack dispatchers."""
from __future__ import annotations

from typing import Any, Callable

from ..store_wf_calculators import (
    build_pnl_margin_waterfall, cashflow_13week_stress_test, classify_revenue_variances,
    reconcile_dual_basis_revenue, safety_stock_reorder_point,
)
from . import finance_ops, supply_ops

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
}

WF_PACK_RUNNERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    'payment-psp-reconciliation': finance_ops.run_payment_psp_reconciliation,
    'sku-unit-economics-clv': finance_ops.run_sku_unit_economics_clv,
    'crossborder-vat-tax-prep': finance_ops.run_crossborder_vat_tax_prep,
    'demand-forecast-anomaly-guard': supply_ops.run_demand_forecast_anomaly_guard,
    'demand-replenishment-planner': supply_ops.run_demand_replenishment_planner,
    'inventory-aging-clearance-pnl': supply_ops.run_inventory_aging_clearance_pnl,
    'first-leg-freight-route-compare': supply_ops.run_first_leg_freight_route_compare,
}


def dispatch_wf_operator(name: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
    if (fn := WF_OPERATOR_REGISTRY.get(name)) is None:
        raise KeyError(f'UNKNOWN_WF_OPERATOR:{name}')
    return fn(*args, **kwargs)


__all__ = ['WF_OPERATOR_REGISTRY', 'WF_PACK_RUNNERS', 'dispatch_wf_operator']
