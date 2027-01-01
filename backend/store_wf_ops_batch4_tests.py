"""Wave WF-5B batch admission, 8-pack E2E, catalog 33-workflow budget, desktop 32-runnable, and AccessPlan 13-key tests."""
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
from .wf_ops import src_3pl_views

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
WF_OPS_DIR = Path(__file__).resolve().parent / 'wf_ops'
ALL_TWENTYFOUR_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
WF5_SLUGS = src_3pl_views.WF5_SRC_3PL_SLUGS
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


def _build_batch4_cases() -> dict[str, dict]:
    """Self-contained synthetic positive inputs for all 8 Wave WF-5B workflows (ST-917..924)."""
    return {
        'oem-supplier-sourcing-quote-rank': {
            'price': 100, 'deltas': ('sourcing_rank_closure_delta',),
            'args': {'base_currency': 'USD', 'sourcing_period': '2027-01', 'category_alias': 'Kitchen Tools'},
            'tables': {
                'supplier_capability_table': ('Cap', ['supplier_id', 'supplier_name', 'origin_country', 'quality_score', 'delivery_score', 'cost_score', 'compliance_score', 'quality_weight', 'delivery_weight', 'cost_weight', 'compliance_weight', 'cert_iso9001_valid', 'export_cert_valid'], _dec_rows([
                    ['SUP-01', 'Apex Mold Tech', 'VN', '92.00', '88.00', '85.00', '94.00', '0.30', '0.25', '0.25', '0.20', True, True],
                    ['SUP-02', 'Harbor Metal Works', 'MY', '86.00', '84.00', '90.00', '88.00', '0.30', '0.25', '0.25', '0.20', True, True],
                    ['SUP-03', 'Crest Plastic Mfg', 'TH', '80.00', '79.00', '92.00', '76.00', '0.30', '0.25', '0.25', '0.20', True, False]], {3, 4, 5, 6, 7, 8, 9, 10})),
                'moq_tiered_quote_table': ('Quotes', ['quote_id', 'supplier_id', 'sku_code', 'incoterm', 'tier_moq_units', 'order_qty_units', 'exw_unit_price_base', 'inland_export_freight_unit_base', 'duty_tariff_unit_base', 'tooling_amort_unit_base'], _dec_rows([
                    ['Q-101', 'SUP-01', 'SKU-KT-01', 'FOB', 1000, 2000, '11.20', '1.10', '0.95', '0.45'],
                    ['Q-102', 'SUP-02', 'SKU-KT-01', 'DDP', 1500, 2000, '10.80', '1.35', '1.15', '0.50'],
                    ['Q-103', 'SUP-03', 'SKU-KT-01', 'EXW', 2500, 2000, '10.20', '1.50', '1.20', '0.60']], {6, 7, 8, 9})),
            }},
        'oem-should-cost-tco-negotiation': {
            'price': 120, 'deltas': ('should_cost_tco_closure_delta',),
            'args': {'base_currency': 'USD', 'negotiation_period': '2027-01', 'program_alias': 'Blender Gen2'},
            'tables': {
                'bom_should_cost_table': ('BOM', ['bom_item_id', 'component_name', 'supplier_quoted_unit_base', 'should_cost_unit_base', 'annual_volume_units'], _dec_rows([
                    ['BOM-01', 'Brushless Motor Core', '9.40', '8.20', 12000],
                    ['BOM-02', 'Stainless Blade Set', '3.80', '3.30', 12000],
                    ['BOM-03', 'ABS Housing Shell', '4.10', '3.70', 12000]], {2, 3})),
                'payment_tco_scenarios_table': ('TCO', ['option_id', 'payment_term_label', 'annual_po_spend_base', 'logistics_duty_tco_base', 'quality_rework_tco_base', 'payment_term_days', 'baseline_term_days', 'annual_wacc_rate'], _dec_rows([
                    ['OPT-A', 'Net 30 Baseline', '207600.00', '24000.00', '6200.00', 30, 30, '0.0800'],
                    ['OPT-B', 'Net 60 Extended', '207600.00', '24000.00', '6200.00', 60, 30, '0.0800'],
                    ['OPT-C', 'Net 90 Supply Chain', '205000.00', '24000.00', '5800.00', 90, 30, '0.0800']], {2, 3, 4, 7})),
                'contract_clause_audit_table': ('Clauses', ['clause_id', 'clause_topic_zh', 'quoted_cap_value_base', 'benchmark_cap_value_base', 'is_redline_breach'], _dec_rows([
                    ['CL-01', '品质索赔上限', '18000.00', '25000.00', False],
                    ['CL-02', '延期违约金上限', '12000.00', '15000.00', False]], {2, 3})),
            }},
        'incoming-qc-aql-inspection-gate': {
            'price': 100, 'deltas': ('aql_gate_closure_delta',),
            'args': {'inspection_period': '2027-01', 'destination_market': 'US', 'inspection_standard': 'ISO 2859-1'},
            'tables': {
                'aql_lot_inspection_table': ('Lots', ['lot_id', 'sku_code', 'inspection_level', 'lot_size_units', 'sample_size_units', 'aql_major_ac', 'aql_major_re', 'aql_minor_ac', 'aql_minor_re', 'critical_defects', 'major_defects', 'minor_defects'], [
                    ['LOT-2701A', 'SKU-QC-01', 'G-II', 3200, 200, 7, 8, 14, 15, 0, 2, 5],
                    ['LOT-2701B', 'SKU-QC-02', 'G-II', 1200, 80, 5, 6, 10, 11, 0, 1, 3]]),
                'lab_spec_tolerance_table': ('Lab', ['spec_id', 'parameter_name_zh', 'unit_label', 'measured_value', 'lower_spec_limit', 'upper_spec_limit', 'spec_weight'], _dec_rows([
                    ['SPEC-01', '额定功率偏差', 'W', '452.00', '440.00', '465.00', '0.50'],
                    ['SPEC-02', '空载噪音上限', 'dB', '62.50', '45.00', '68.00', '0.50']], {3, 4, 5, 6})),
            }},
        'supplier-otif-quality-scorecard': {
            'price': 100, 'deltas': ('scorecard_closure_delta',),
            'args': {'base_currency': 'USD', 'review_period': '2027-Q1', 'portfolio_alias': 'Core Home OEM'},
            'tables': {
                'supplier_performance_table': ('Perf', ['supplier_id', 'supplier_name', 'origin_region', 'total_shipments', 'on_time_and_in_full_shipments', 'inspected_units', 'defect_units', 'annual_spend_base'], _dec_rows([
                    ['SUP-A1', 'Meridian Craft', 'East-VN', 40, 39, 10000, 22, '240000.00'],
                    ['SUP-A2', 'Summit Foundry', 'South-MY', 35, 34, 8000, 20, '220000.00'],
                    ['SUP-A3', 'Pacific Molding', 'Central-TH', 30, 29, 7500, 18, '210000.00'],
                    ['SUP-A4', 'Delta Assembly', 'North-MX', 25, 24, 6000, 15, '190000.00']], {7})),
            }},
        'overseas-3pl-zone-network-cost': {
            'price': 120, 'deltas': ('network_cost_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'network_region': 'US'},
            'tables': {
                'zip_zone_demand_table': ('Zones', ['zone_cluster_id', 'destination_region', 'assigned_warehouse_node', 'shipping_zone', 'order_count', 'single_node_ship_cost_per_order_base', 'multi_node_ship_cost_per_order_base', 'transit_days_multi_node'], _dec_rows([
                    ['ZC-WEST', 'US-West', 'US-LAX-3PL', 'Zone-2', 1800, '9.80', '7.20', '2.10'],
                    ['ZC-EAST', 'US-East', 'US-EWR-3PL', 'Zone-3', 2100, '13.40', '7.90', '2.40'],
                    ['ZC-CENT', 'US-Central', 'US-DFW-3PL', 'Zone-3', 1200, '11.50', '8.10', '2.60']], {5, 6, 7})),
                'warehouse_node_cost_table': ('Nodes', ['warehouse_node', 'region_hub', 'pallet_slots', 'monthly_storage_rate_per_pallet_base', 'inbound_drayage_fixed_base'], _dec_rows([
                    ['US-LAX-3PL', 'West', 80, '24.00', '1600.00'],
                    ['US-EWR-3PL', 'East', 90, '26.00', '1900.00'],
                    ['US-DFW-3PL', 'Central', 60, '22.00', '1400.00']], {3, 4})),
            }},
        'last-mile-carrier-sla-rate-audit': {
            'price': 120, 'deltas': ('carrier_audit_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'audit_region': 'US'},
            'tables': {
                'carrier_sla_lane_table': ('SLA', ['carrier_code', 'service_level', 'lane_zone', 'total_parcels', 'on_time_parcels', 'damaged_parcels'], [
                    ['UPS', 'Ground', 'Zone-2-4', 1200, 1176, 6],
                    ['FEDEX', 'HomeDelivery', 'Zone-5-8', 950, 912, 8]]),
                'parcel_invoice_audit_table': ('Invoices', ['parcel_id', 'carrier_code', 'shipping_zone', 'actual_weight_lb', 'length_in', 'width_in', 'height_in', 'dim_divisor', 'contract_rate_per_lb_base', 'expected_fuel_surcharge_base', 'expected_residential_surcharge_base', 'billed_total_charge_base'], _dec_rows([
                    ['PKG-001', 'UPS', 'Zone-3', '4.00', '12.00', '10.00', '6.00', '139.00', '1.45', '1.20', '3.50', '13.95'],
                    ['PKG-002', 'FEDEX', 'Zone-6', '5.00', '14.00', '10.00', '8.00', '139.00', '1.60', '1.45', '3.80', '20.95']], {3, 4, 5, 6, 7, 8, 9, 10, 11})),
            }},
        'cross-warehouse-transfer-planner': {
            'price': 100, 'deltas': ('transfer_plan_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'region_scope': 'US'},
            'tables': {
                'warehouse_atp_table': ('ATP', ['warehouse_node', 'channel_pool', 'sku_code', 'on_hand_units', 'reserved_units', 'inbound_available_units'], [
                    ['US-LAX-3PL', 'Shopify DTC', 'SKU-NH-501', 1600, 300, 200],
                    ['US-FBA-EAST', 'Amazon US', 'SKU-NH-501', 180, 120, 40],
                    ['US-DFW-3PL', 'Walmart Marketplace', 'SKU-NH-502', 900, 150, 100]]),
                'transfer_candidate_table': ('Transfer', ['transfer_id', 'sku_code', 'origin_warehouse', 'target_warehouse', 'transfer_units', 'unit_gross_margin_base', 'transfer_freight_cost_base', 'placement_handling_fee_base'], _dec_rows([
                    ['TRF-01', 'SKU-NH-501', 'US-LAX-3PL', 'US-FBA-EAST', 400, '18.50', '1280.00', '320.00'],
                    ['TRF-02', 'SKU-NH-502', 'US-DFW-3PL', 'US-FBA-EAST', 250, '14.00', '820.00', '210.00']], {5, 6, 7})),
            }},
        'fba-3pl-shrinkage-claim-recovery': {
            'price': 100, 'deltas': ('shrinkage_claim_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'warehouse_scope': 'US-FBA-3PL'},
            'tables': {
                'shrinkage_ledger_table': ('Shrinkage', ['event_id', 'warehouse_node', 'sku_code', 'event_type', 'shipped_or_book_units', 'received_or_counted_units', 'unit_reimbursement_value_base', 'days_since_event', 'claim_window_limit_days', 'already_reimbursed_base'], _dec_rows([
                    ['SHR-01', 'US-FBA-ONT8', 'SKU-NH-601', 'INBOUND_SHORTAGE', 500, 472, '24.00', 22, 60, '0.00'],
                    ['SHR-02', 'US-LAX-3PL', 'SKU-NH-602', 'BIN_LOSS', 300, 290, '19.50', 18, 45, '39.00']], {6, 9})),
                'refund_without_return_table': ('RWR', ['order_ref', 'channel', 'sku_code', 'buyer_cluster_tag', 'refunded_amount_base', 'return_received', 'days_past_return_due', 'return_due_grace_days'], _dec_rows([
                    ['ORD-9001', 'Amazon US', 'SKU-NH-601', 'CLUST-ALPHA', '89.00', False, 19, 10],
                    ['ORD-9002', 'Shopify DTC', 'SKU-NH-602', 'CLUST-BETA', '64.00', False, 14, 10]], {4})),
            }},
    }


BATCH4_CASES = _build_batch4_cases()


class StoreWfOpsBatch4Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a, cls.staff_b, cls.staff_c = (um.objects.create_user(username=u, email=f'{u}@example.test', is_staff=True) for u in ('wf5_sub', 'wf5_ver', 'wf5_dec'))
        cls.owner = um.objects.create_user(username='wf5_owner', email='wf5_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf5-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF5 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf5-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf5', 'RS256')]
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
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf5-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf5')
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
    def test_01_batch4_admit_dry_run_confirm_and_idempotent_rerun(self):
        self.assertGreaterEqual(len(ALL_TWENTYFOUR_PACKS), 24)
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before, slug_arg = ledger(), ('--slugs', ','.join(WF5_SLUGS))
        dry = _run_admit(*self._staff_args(), *slug_arg, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 8, 0, before))
        pub = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 8, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 8, before[1] + 8, before[2] + 16))
        rerun = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 8, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch4_eight_workflows_positive_e2e_views_and_zero_float_ast(self):
        float_hits = [f'{py.name}:{node.lineno}' for py in sorted(WF_OPS_DIR.glob('*.py')) for node in ast.walk(ast.parse(py.read_text(encoding='utf-8'))) if isinstance(node, ast.Constant) and isinstance(node.value, float)]
        self.assertEqual(float_hits, [], f'float literals in wf_ops: {float_hits}')
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF5_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf5-pos-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH4_CASES.items():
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
                self.assertEqual(src_3pl_views.validate_src_3pl_view_guards(spec['view_template'], res_json), [])
                bundle = src_3pl_views.assemble_src_3pl_deliverables(slug, spec['meta']['name_zh'], spec, res_json)
                self.assertEqual((bundle['ui_blocks']['schema_version'], bundle['ui_blocks']['external_write_authorized'], scan_seller_payload_leaks(bundle['ui_blocks']), scan_seller_payload_leaks(bundle['report_md'])), ('sage.deliverable_view.v1', False, [], []))
                self._assert_xlsx(bundle['workbook_bytes'], f'{slug}:wf5_wb')
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                self._assert_xlsx(wb_resp.content, slug)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                rep_txt = rep_resp.content.decode('utf-8')
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_txt), _scan_d04_05_24(rep_txt)), (200, [], []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_negative_missing_required_columns_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF5_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf5-neg-500', '500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, table_slot, missing_col in (('oem-supplier-sourcing-quote-rank', 'moq_tiered_quote_table', 'exw_unit_price_base'), ('overseas-3pl-zone-network-cost', 'zip_zone_demand_table', 'multi_node_ship_cost_per_order_base')):
            with self.subTest(workflow=slug, missing_col=missing_col):
                case = BATCH4_CASES[slug]
                run_num = self._start_run(web, hdrs, slug, case, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (case['price'], case['price'], 'INDETERMINATE_MISSING_INPUT'))
                s = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((s['run_stop_state'], s['quota_settlement_state'], s['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_04_catalog_33_workflows_and_payload_budget(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for it in items if it['declared_supply_state'] == 'runnable')
        gaps = sum(1 for it in items if it['declared_supply_state'] == 'explicit_gap')
        print(f'\n[wf5-catalog] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes}')
        self.assertEqual((resp.status_code, len(items), runnable, gaps, scan_seller_payload_leaks(body)), (200, len(legacy_slugs) + len(ALL_TWENTYFOUR_PACKS) + 1, len(legacy_slugs) + len(ALL_TWENTYFOUR_PACKS), 1, []))
        self.assertNotIn('composition_previews', body)
        self.assertLess(raw_bytes, 210_000, f'catalog bytes={raw_bytes}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_desktop_workflows_32_runnable_and_access_plan_13_keys(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        d_hdrs = self._desktop_headers()
        full = Client().get('/api/desktop/store/workflows', **d_hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[wf5-desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, len(legacy_slugs) + len(ALL_TWENTYFOUR_PACKS), len(legacy_slugs) + len(ALL_TWENTYFOUR_PACKS), []))
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_TWENTYFOUR_PACKS))
        self.assertLess(full_bytes, 15_000, f'desktop workflows bytes={full_bytes}')
        web, w_hdrs = self._web_client()
        issued = web.post('/api/store/v1/access-plans', json.dumps({'plan_kind': 'initial', 'operating_scope': SAMPLE_SCOPE, 'selected_slugs': ['oem-supplier-sourcing-quote-rank']}), content_type='application/json', **w_hdrs)
        self.assertEqual((issued.status_code, scan_seller_payload_leaks(issued.json())), (201, []), issued.content)
        pulled = Client().get(f"/api/desktop/store/access-plans/{issued.json()['access_plan']['plan_code']}", **d_hdrs)
        self.assertEqual(pulled.status_code, 200, pulled.content)
        pb = pulled.json()
        wire_item = pb['envelope']['payload']['items'][0]
        self.assertEqual((set(pb['envelope']['payload'].keys()), pb['envelope']['payload']['max_permission_tier'], wire_item['seat_id']), (ACCESS_PLAN_13_KEYS, 'read_only', 'AGT-014'))
        self.assertEqual([h for h in scan_seller_payload_leaks(pb) if h != ('RULE-SPECIALIST-SEAT-ID', '$.envelope.payload.items[0].seat_id')], [])
