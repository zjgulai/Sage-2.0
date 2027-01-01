"""Wave WF-2B batch admission, 7-pack E2E, catalog payload cliff, and desktop workflows tests."""
from __future__ import annotations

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
from .store_v2_supply_admission import execute_supply_state_transition
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key
from .store_v2_workflow_packs import ALLOWED_VIEW_BLOCKS, get_workflow_pack_spec, load_workflow_pack_entries
from .store_wf_tabular import build_xlsx_workbook, sniff_and_validate_tabular_upload

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
BATCH2 = 'wf_batch2_fin_scm'
ALL_EIGHT_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())


def _xlsx(sheet: str, cols: list[str], rows: list[list]) -> bytes:
    return build_xlsx_workbook([(sheet, cols, rows)])


def _run_admit(*args: str) -> dict:
    out = io.StringIO()
    call_command('store_workflow_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


def _build_batch2_cases() -> dict[str, dict]:
    """Self-contained synthetic positive inputs for all 7 Wave WF-2B workflows."""
    return {
        'payment-psp-reconciliation': {
            'price': 100, 'deltas': ('journal_balance_delta', 'reconciliation_closure_delta'),
            'args': {'base_currency': 'USD', 'reconciliation_period': '2026-10', 'materiality_threshold_base': '50.00'},
            'tables': {
                'psp_statement_table': ('PSP', ['batch_id', 'txn_id', 'order_id', 'psp_channel', 'currency', 'gross_amount_base', 'psp_fee_base', 'net_settlement_base'], [
                    ['PSP-S1', 'TXN-S1', 'ORD-S1', 'Stripe', 'USD', Decimal('12000.00'), Decimal('378.00'), Decimal('11622.00')],
                    ['PSP-P1', 'TXN-P1', 'ORD-P1', 'PayPal', 'EUR', Decimal('8500.00'), Decimal('340.00'), Decimal('8160.00')]]),
                'internal_order_table': ('Orders', ['order_id', 'psp_channel', 'order_gross_base', 'refund_amount_base', 'expected_net_base'], [
                    ['ORD-S1', 'Stripe', Decimal('12000.00'), Decimal('0.00'), Decimal('11652.00')],
                    ['ORD-P1', 'PayPal', Decimal('8500.00'), Decimal('0.00'), Decimal('8160.00')]]),
                'bank_receipt_table': ('Bank', ['receipt_id', 'batch_id', 'psp_channel', 'bank_received_base', 'value_date'], [
                    ['BNK-S1', 'PSP-S1', 'Stripe', Decimal('11622.00'), '2026-10-18'],
                    ['BNK-P1', 'PSP-P1', 'PayPal', Decimal('8135.00'), '2026-10-19']]),
            }},
        'sku-unit-economics-clv': {
            'price': 120, 'deltas': ('gl_cost_tieout_delta', 'ue_waterfall_closure_delta'),
            'args': {'base_currency': 'USD', 'analysis_period': '2026-10', 'annual_wacc_rate': '0.10'},
            'tables': {
                'cost_ledger_table': ('Costs', ['account_code', 'sku_code', 'channel', 'cost_behavior', 'gl_amount_base', 'variable_share_ratio'], [
                    ['5001-01', 'SKU-NH-101', 'Amazon US', 'VARIABLE', Decimal('42000.00'), Decimal('1.00')],
                    ['5002-02', 'SKU-NH-102', 'Shopify DTC', 'SEMI_VARIABLE', Decimal('18500.00'), Decimal('0.60')],
                    ['6601-01', 'SKU-NH-101', 'Shared', 'FIXED', Decimal('26000.00'), Decimal('0.00')]]),
                'cohort_metrics_table': ('Cohorts', ['cohort_id', 'sku_code', 'channel', 'acquired_users', 'cac_per_user_base', 'cm1_per_user_base', 'dcf_clv_12m_per_user_base', 'payback_months'], [
                    ['COH-AMZ', 'SKU-NH-101', 'Amazon US', 600, Decimal('42.50'), Decimal('38.00'), Decimal('148.20'), Decimal('4.20')],
                    ['COH-SHP', 'SKU-NH-102', 'Shopify DTC', 450, Decimal('56.00'), Decimal('44.00'), Decimal('196.40'), Decimal('4.80')]]),
            }},
        'crossborder-vat-tax-prep': {
            'price': 120, 'deltas': ('proceeds_normalization_delta', 'tax_liability_split_delta'),
            'args': {'base_currency': 'EUR', 'filing_period': '2026-Q3'},
            'tables': {
                'jurisdiction_sales_table': ('Sales', ['txn_group_id', 'jurisdiction_code', 'channel_type', 'price_tax_mode', 'gross_sales_base', 'output_tax_base', 'marketplace_withheld_tax_base', 'refund_tax_reversal_base'], [
                    ['TG-DE-AMZ', 'DE', 'marketplace', 'VAT_INCLUSIVE', Decimal('23800.00'), Decimal('3800.00'), Decimal('3610.00'), Decimal('190.00')],
                    ['TG-FR-DTC', 'FR', 'dtc_storefront', 'VAT_INCLUSIVE', Decimal('14400.00'), Decimal('2400.00'), Decimal('0.00'), Decimal('100.00')]]),
                'nexus_threshold_table': ('Nexus', ['jurisdiction_code', 'sales_threshold_base', 'orders_threshold', 'observed_orders', 'window_days', 'has_physical_warehouse'], [
                    ['DE', Decimal('10000.00'), 200, 480, 365, True],
                    ['FR', Decimal('10000.00'), 200, 210, 365, False]]),
            }},
        'demand-forecast-anomaly-guard': {
            'price': 100, 'deltas': ('forecast_bridge_closure_delta',),
            'args': {'base_currency': 'USD', 'planning_period': '2026-10'},
            'tables': {
                'demand_history_table': ('History', ['sku_code', 'marketplace', 'period_label', 'observed_sales_units', 'in_stock_days', 'calendar_days', 'stockout_lost_units', 'promo_spike_units', 'is_cold_start'], [
                    ['SKU-HN-101', 'Amazon US', '2026-10', Decimal('420.00'), 18, 30, Decimal('280.00'), Decimal('0.00'), False],
                    ['SKU-HN-102', 'Amazon EU', '2026-10', Decimal('640.00'), 30, 30, Decimal('0.00'), Decimal('40.00'), True]]),
            }},
        'demand-replenishment-planner': {
            'price': 120, 'deltas': ('replenishment_closure_delta',),
            'args': {'base_currency': 'USD', 'planning_week': '2026-W42'},
            'tables': {
                'sku_warehouse_inventory_table': ('Inventory', ['sku_code', 'warehouse_code', 'weekly_demand_mean', 'weekly_demand_std', 'protection_weeks', 'safety_stock_units', 'target_stock_units', 'on_hand_units', 'in_transit_units'], [
                    ['SKU-NL-101', 'US-WEST', Decimal('80.00'), Decimal('18.00'), Decimal('4.00'), 60, 380, 200, 80],
                    ['SKU-NL-102', 'US-EAST', Decimal('50.00'), Decimal('10.00'), Decimal('4.00'), 35, 235, 170, 50]]),
                'supplier_moq_pack_table': ('Supplier', ['sku_code', 'supplier_code', 'moq_units', 'case_pack_units', 'unit_cbm', 'tiered_unit_cost_base'], [
                    ['SKU-NL-101', 'SUP-A', 96, 24, Decimal('0.025'), Decimal('14.50')],
                    ['SKU-NL-102', 'SUP-A', 72, 24, Decimal('0.018'), Decimal('11.20')]]),
            }},
        'inventory-aging-clearance-pnl': {
            'price': 100, 'deltas': ('clearance_waterfall_closure_delta',),
            'args': {'base_currency': 'USD', 'snapshot_period': '2026-10', 'passive_hold_net_value_override': '2200.00'},
            'tables': {
                'batch_aging_ledger_table': ('Aging', ['batch_id', 'sku_code', 'warehouse_code', 'opening_units', 'inbound_units', 'outbound_units', 'damaged_locked_units', 'closing_total_units', 'age_days', 'risk_units_for_clearance', 'unit_book_cost_base'], [
                    ['BAT-101', 'SKU-AL-101', 'US-WEST', 300, 100, 50, 20, 350, 210, 200, Decimal('18.00')],
                    ['BAT-102', 'SKU-AL-102', 'DE-BER', 200, 0, 50, 0, 150, 45, 0, Decimal('14.00')]]),
                'eight_path_rules_table': ('Paths', ['path_code', 'path_rank', 'path_name_zh', 'capacity_cap_units', 'allocated_units', 'gross_proceeds_base', 'execution_cost_base'], [
                    ['PATH_01', 1, '站内折扣清仓', 80, 60, Decimal('1320.00'), Decimal('120.00')],
                    ['PATH_02', 2, '捆绑满减清仓', 60, 40, Decimal('760.00'), Decimal('80.00')],
                    ['PATH_03', 3, '会员闪购清仓', 50, 30, Decimal('540.00'), Decimal('60.00')],
                    ['PATH_04', 4, '跨仓调拨周转', 40, 20, Decimal('360.00'), Decimal('50.00')],
                    ['PATH_05', 5, '尾货分销出清', 40, 20, Decimal('220.00'), Decimal('30.00')],
                    ['PATH_06', 6, '折价返利回收', 20, 10, Decimal('90.00'), Decimal('16.00')],
                    ['PATH_07', 7, '公益捐赠抵扣', 20, 10, Decimal('60.00'), Decimal('20.00')],
                    ['PATH_08', 8, '环保销毁核销', 20, 10, Decimal('0.00'), Decimal('45.00')]]),
            }},
        'first-leg-freight-route-compare': {
            'price': 100, 'deltas': ('five_leg_sla_closure_delta', 'freight_cost_closure_delta'),
            'args': {'base_currency': 'USD', 'dispatch_period': '2026-10', 'baseline_unoptimized_cost_override': '3980.00'},
            'tables': {
                'shipment_cargo_table': ('Cargo', ['shipment_id', 'sku_code', 'destination_market', 'units', 'carton_count', 'length_cm', 'width_cm', 'height_cm', 'carton_gross_kg', 'contains_battery', 'declared_hs_code', 'master_hs_code', 'sla_limit_days'], [
                    ['SHP-101', 'SKU-GL-101', 'US-LAX', 600, 20, Decimal('60.00'), Decimal('50.00'), Decimal('40.00'), Decimal('12.00'), False, '39241000', '39241000', Decimal('25.00')],
                    ['SHP-102', 'SKU-GL-102', 'DE-HAM', 300, 10, Decimal('50.00'), Decimal('40.00'), Decimal('30.00'), Decimal('18.00'), True, '85094000', '85094000', Decimal('12.00')]]),
                'corridor_tariff_sla_table': ('Corridors', ['route_code', 'destination_market', 'transport_mode', 'dim_divisor', 'rate_per_kg_base', 'customs_fee_base', 'capacity_kg_cap', 'allows_battery', 'leg1_pickup_days', 'leg2_export_days', 'leg3_linehaul_days', 'leg4_import_days', 'leg5_inbound_days'], [
                    ['US-LAX-OCEAN', 'US-LAX', 'ocean_lcl', Decimal('6000.00'), Decimal('2.40'), Decimal('180.00'), Decimal('2000.00'), True, Decimal('2.00'), Decimal('2.00'), Decimal('14.00'), Decimal('3.00'), Decimal('2.50')],
                    ['DE-HAM-DG', 'DE-HAM', 'air_express_dg', Decimal('5000.00'), Decimal('7.50'), Decimal('160.00'), Decimal('800.00'), True, Decimal('1.00'), Decimal('1.50'), Decimal('4.50'), Decimal('2.00'), Decimal('1.50')]]),
            }},
    }


BATCH2_CASES = _build_batch2_cases()


class StoreWfOpsBatch2Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a = um.objects.create_user(username='wf2_sub', email='wf2_sub@example.test', is_staff=True)
        cls.staff_b = um.objects.create_user(username='wf2_ver', email='wf2_ver@example.test', is_staff=True)
        cls.staff_c = um.objects.create_user(username='wf2_dec', email='wf2_dec@example.test', is_staff=True)
        cls.owner = um.objects.create_user(username='wf2_owner', email='wf2_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf2-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF2 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf2-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf2', 'RS256')]
        for p in (
            mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: keys),
            mock.patch.dict(os.environ, {
                'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
                'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
                'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
            }),
        ):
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
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf2-owner-sub', 'client_id': CLIENT_ID,
                    'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf2')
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

    def _find_closure_delta(self, det_out: dict, key: str) -> str | None:
        if key in det_out:
            return det_out[key]
        kpis = det_out.get('kpis')
        if isinstance(kpis, dict) and key in kpis:
            return kpis[key]
        return next((v[key] for v in det_out.values() if isinstance(v, dict) and key in v), None)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_01_batch2_admit_dry_run_confirm_and_idempotent_rerun(self):
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before = ledger()
        dry = _run_admit(*self._staff_args(), '--batch', BATCH2, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 7, 0, before))
        pub = _run_admit(*self._staff_args(), '--batch', BATCH2, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 7, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 7, before[1] + 7, before[2] + 14))
        rerun = _run_admit(*self._staff_args(), '--batch', BATCH2, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 7, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch2_seven_workflows_positive_e2e_closure_and_zero_leaks(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--batch', BATCH2, '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf2-pos-1000', '1000', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH2_CASES.items():
            with self.subTest(workflow=slug):
                run_num = self._start_run(web, hdrs, slug, case)
                run_obj = StoreRun.objects.get(number=run_num)
                if run_obj.state not in store_runs.TERMINAL:
                    store_runs.advance(run_obj.pk, force=True)
                run_data = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_data['state'], run_data['billable_units'], run_data['charged']), ('delivered', 1, case['price']))
                self.assertEqual(scan_seller_payload_leaks(run_data), [])
                by_kind = {d['kind']: d for d in run_data['deliverables']}
                self.assertEqual(set(by_kind.keys()), {'workbook', 'report', 'result_json', 'ui_blocks'})
                res_json = self._fetch_signed(by_kind['result_json']['url']).json()
                Draft202012Validator(get_workflow_pack_spec(slug)['output_schema']).validate(res_json)
                for delta_key in case['deltas']:
                    self.assertEqual(self._find_closure_delta(res_json['deterministic_outputs'], delta_key), '0.00', delta_key)
                self.assertEqual(scan_seller_payload_leaks(res_json), [])
                ui_json = self._fetch_signed(by_kind['ui_blocks']['url']).json()
                self.assertEqual((ui_json['schema_version'], ui_json['external_write_authorized']), ('sage.deliverable_view.v1', False))
                self.assertEqual(({b['block_type'] for b in ui_json['blocks']}, scan_seller_payload_leaks(ui_json)), (ALLOWED_VIEW_BLOCKS, []))
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                with zipfile.ZipFile(io.BytesIO(wb_resp.content), 'r') as zf:
                    self.assertGreaterEqual(len([n for n in zf.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]), 2, slug)
                ct_b, cols_b, rows_b = sniff_and_validate_tabular_upload('workbook.xlsx', wb_resp.content)
                self.assertTrue(ct_b == 'application/x-xlsx' and cols_b and rows_b)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_resp.content.decode('utf-8'))), (200, []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_negative_missing_required_columns_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--batch', BATCH2, '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf2-neg-500', '500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, table_slot, missing_col in (
            ('payment-psp-reconciliation', 'bank_receipt_table', 'bank_received_base'),
            ('demand-replenishment-planner', 'supplier_moq_pack_table', 'moq_units'),
        ):
            with self.subTest(workflow=slug, missing_col=missing_col):
                case = BATCH2_CASES[slug]
                run_num = self._start_run(web, hdrs, slug, case, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (case['price'], case['price'], 'INDETERMINATE_MISSING_INPUT'))
                settlement = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((settlement['run_stop_state'], settlement['quota_settlement_state'], settlement['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_04_catalog_payload_cliff_and_25_workflow_projection(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        self.assertEqual(resp.status_code, 200)
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for item in items if item['declared_supply_state'] == 'runnable')
        gaps = sum(1 for item in items if item['declared_supply_state'] == 'explicit_gap')
        items_bytes = sum(len(json.dumps(it, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) for it in items)
        proj_25 = (raw_bytes - items_bytes) + (items_bytes / len(items)) * 25
        print(f'\n[catalog-cliff] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes} proj_25={proj_25:.0f}')
        self.assertEqual((len(items), runnable, gaps, scan_seller_payload_leaks(body)), (len(legacy_slugs) + len(ALL_EIGHT_PACKS) + 1, len(legacy_slugs) + len(ALL_EIGHT_PACKS), 1, []))
        self.assertNotIn('composition_previews', body)
        self.assertLess(raw_bytes, 200_000, f'catalog bytes={raw_bytes}')
        self.assertLess(proj_25, 200_000, f'proj_25={proj_25:.0f}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_desktop_workflows_bearer_16_runnable_and_exclusion_guards(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        hdrs = self._desktop_headers()
        pre = Client().get('/api/desktop/store/workflows', **hdrs)
        self.assertEqual((pre.status_code, set(i['slug'] for i in pre.json()['items']) & set(ALL_EIGHT_PACKS)), (200, set()))
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        full = Client().get('/api/desktop/store/workflows', **hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, len(legacy_slugs) + len(ALL_EIGHT_PACKS), len(legacy_slugs) + len(ALL_EIGHT_PACKS), []))
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_EIGHT_PACKS))
        self.assertLess(full_bytes, 262_144)
        self.assertTrue(execute_supply_state_transition('payment-psp-reconciliation', 'preparing', operator='ops', reason='Rollback guard test', confirm=True)['changed'])
        StoreWorkflow.objects.filter(pk='storyboard').update(status='preparing')
        after = Client().get('/api/desktop/store/workflows', **hdrs)
        by_slug = {i['slug']: i for i in after.json()['items']}
        self.assertNotIn('payment-psp-reconciliation', by_slug)
        self.assertEqual((after.status_code, by_slug['storyboard']['status'], by_slug['storyboard']['runnable']), (200, 'preparing', False))
        self.assertEqual((len(by_slug), sum(1 for i in by_slug.values() if i['runnable']), scan_seller_payload_leaks(after.json())), (len(legacy_slugs) + len(ALL_EIGHT_PACKS) - 1, len(legacy_slugs) + len(ALL_EIGHT_PACKS) - 2, []))
