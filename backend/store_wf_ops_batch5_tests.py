"""Wave WF-6B batch admission, 8-pack E2E, catalog 41-workflow budget, desktop 40-runnable, and AccessPlan 13-key tests."""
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
from .wf_ops import WF_OPERATOR_REGISTRY, WF_PACK_RUNNERS, risk_omni_views

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
WF_OPS_DIR = Path(__file__).resolve().parent / 'wf_ops'
ALL_THIRTYTWO_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
WF6_SLUGS = risk_omni_views.WF6_RISK_OMNI_SLUGS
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


def _build_batch5_cases() -> dict[str, dict]:
    """Self-contained synthetic positive inputs for all 8 Wave WF-6B workflows (ST-925..932)."""
    return {
        'store-account-health-poa-audit': {
            'price': 100, 'deltas': ('account_health_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'account_group_scope': 'US-EU-Core'},
            'tables': {
                'account_metrics_table': ('Health', ['store_code', 'marketplace', 'total_orders', 'defect_orders', 'late_ship_orders', 'valid_tracking_orders', 'odr_limit_pct', 'lsr_limit_pct', 'vtr_min_pct', 'ahr_score', 'ahr_deactivation_floor'], _dec_rows([
                    ['AMZ-US-01', 'Amazon US', 2000, 12, 30, 1960, '1.00', '4.00', '95.00', 260, 200],
                    ['AMZ-DE-02', 'Amazon DE', 1200, 15, 24, 1152, '1.00', '4.00', '95.00', 185, 200]], {6, 7, 8})),
                'policy_violation_poa_table': ('POA', ['violation_id', 'store_code', 'policy_category', 'severity_points', 'at_risk_funds_base', 'required_evidence_items', 'verified_evidence_items'], _dec_rows([
                    ['VIO-101', 'AMZ-DE-02', 'AUTHENTICITY', 12, '18500.00', 5, 4],
                    ['VIO-102', 'AMZ-US-01', 'LISTING_POLICY', 4, '3200.00', 4, 4]], {4})),
            }},
        'brand-ip-contract-dispute-audit': {
            'price': 120, 'deltas': ('contract_exposure_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'legal_entity_scope': 'US-LLC'},
            'tables': {
                'contract_redline_table': ('Redline', ['clause_id', 'counterparty_code', 'clause_topic', 'counterparty_liability_cap_base', 'standard_liability_cap_base', 'signatory_authorized', 'jurisdiction_acceptable'], _dec_rows([
                    ['CL-101', 'DIST-WEST', '产品责任上限', '40000.00', '60000.00', True, True],
                    ['CL-102', 'SUP-EAST', '知识产权赔偿', '80000.00', '75000.00', True, False]], {3, 4})),
                'ip_dispute_exposure_table': ('IPDispute', ['dispute_id', 'sku_code', 'ip_right_type', 'frozen_escrow_base', 'estimated_settlement_base', 'defense_legal_fee_base', 'insurance_recovery_base'], _dec_rows([
                    ['DSP-01', 'SKU-NH-701', 'TRADEMARK', '15000.00', '12000.00', '4500.00', '8000.00'],
                    ['DSP-02', 'SKU-NH-702', 'DESIGN_PATENT', '6000.00', '4000.00', '2000.00', '3000.00']], {3, 4, 5, 6})),
            }},
        'product-safety-batch-recall-gate': {
            'price': 100, 'deltas': ('recall_cost_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'regulatory_scope': 'CPSC-EU'},
            'tables': {
                'lot_trace_inventory_table': ('Lots', ['lot_id', 'sku_code', 'channel_node', 'produced_units', 'shipped_to_buyer_units', 'warehouse_hold_units', 'unit_cogs_base', 'reverse_logistics_unit_base', 'disposal_unit_base', 'remediation_credit_unit_base'], _dec_rows([
                    ['LOT-27A', 'SKU-NH-801', 'FBA-US', 1000, 620, 350, '18.00', '6.50', '2.00', '10.00'],
                    ['LOT-27B', 'SKU-NH-802', '3PL-EU', 500, 200, 300, '14.00', '5.00', '1.50', '8.00']], {6, 7, 8, 9})),
                'safety_incident_severity_table': ('Incidents', ['incident_id', 'lot_id', 'regulatory_regime', 'reported_incidents', 'injury_or_thermal_flag', 'mandatory_report_threshold'], [
                    ['INC-01', 'LOT-27A', 'CPSC', 3, True, 2],
                    ['INC-02', 'LOT-27B', 'EU_GPSR', 1, False, 3]]),
            }},
        'order-chargeback-fraud-risk-gate': {
            'price': 100, 'deltas': ('fraud_cutoff_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'checkout_scope': 'Shopify-US'},
            'tables': {
                'order_risk_signal_table': ('Orders', ['order_ref', 'channel', 'order_amount_base', 'unit_margin_rate', 'avs_mismatch', 'cvv_mismatch', 'bin_ip_country_mismatch', 'velocity_24h_count', 'fraud_prob_rate', 'chargeback_fee_base'], _dec_rows([
                    ['ORD-F01', 'Shopify US', '420.00', '0.3500', True, True, False, 4, '0.4500', '25.00'],
                    ['ORD-F02', 'Shopify US', '180.00', '0.4000', False, False, False, 1, '0.0200', '25.00']], {2, 3, 8, 9})),
                'cutoff_threshold_table': ('Cutoffs', ['cutoff_score', 'blocked_fraud_orders', 'blocked_fraud_gmv_base', 'false_decline_orders', 'false_decline_margin_loss_base', 'escaped_fraud_orders', 'escaped_fraud_loss_base', 'escaped_cb_fees_base'], _dec_rows([
                    [50, 18, '6200.00', 12, '1400.00', 2, '600.00', '50.00'],
                    [65, 15, '5400.00', 5, '580.00', 4, '1100.00', '100.00'],
                    [80, 10, '3800.00', 1, '120.00', 9, '2700.00', '225.00']], {2, 4, 6, 7})),
            }},
        'omnichannel-expansion-pnl-model': {
            'price': 120, 'deltas': ('expansion_pnl_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'expansion_scope': 'NA-UK'},
            'tables': {
                'channel_unit_pnl_table': ('Channels', ['channel_code', 'market_code', 'projected_monthly_gmv_base', 'cogs_rate', 'commission_rate', 'fulfillment_rate', 'ad_spend_rate', 'cannibalization_rate', 'existing_channel_cm_rate', 'fixed_monthly_opex_base', 'one_time_launch_capex_base'], _dec_rows([
                    ['WALMART-US', 'US', '120000.00', '0.32', '0.15', '0.12', '0.10', '0.08', '0.35', '6500.00', '42000.00'],
                    ['TIKTOK-UK', 'GB', '85000.00', '0.34', '0.10', '0.14', '0.16', '0.10', '0.32', '5500.00', '36000.00']], {2, 3, 4, 5, 6, 7, 8, 9, 10})),
                'entry_guardrail_table': ('Guardrails', ['channel_code', 'min_incremental_ebitda_base', 'max_payback_months', 'compliance_ready'], _dec_rows([
                    ['WALMART-US', '15000.00', '6.00', True],
                    ['TIKTOK-UK', '10000.00', '6.00', True]], {1, 2})),
            }},
        'b2b-ka-retail-rebate-quote-desk': {
            'price': 120, 'deltas': ('ka_pocket_margin_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'retail_region_scope': 'US-KA'},
            'tables': {
                'ka_quote_tier_table': ('Quotes', ['quote_line_id', 'ka_account_code', 'sku_code', 'order_units', 'list_wholesale_unit_base', 'unit_cogs_base', 'tier_rebate_rate', 'mdf_coop_rate', 'chargeback_allowance_rate', 'payment_term_days', 'annual_wacc_rate', 'min_pocket_margin_pct'], _dec_rows([
                    ['QL-01', 'KA-TARGET', 'SKU-NH-901', 2000, '42.00', '19.00', '0.06', '0.03', '0.02', 60, '0.08', '35.00'],
                    ['QL-02', 'KA-BESTBUY', 'SKU-NH-902', 1500, '56.00', '27.00', '0.08', '0.04', '0.02', 90, '0.08', '38.00']], {4, 5, 6, 7, 8, 10, 11})),
                'ka_credit_guardrail_table': ('Credit', ['ka_account_code', 'credit_limit_base', 'existing_ar_base', 'credit_insured'], _dec_rows([
                    ['KA-TARGET', '250000.00', '90000.00', True],
                    ['KA-BESTBUY', '150000.00', '80000.00', True]], {1, 2})),
            }},
        'creator-affiliate-roi-commission': {
            'price': 100, 'deltas': ('creator_roi_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'campaign_wave_label': '2027Q1-Launch'},
            'tables': {
                'creator_vetting_table': ('Vetting', ['creator_handle', 'platform', 'audience_fit_score', 'real_engagement_rate_pct', 'suspicious_follower_pct', 'min_fit_score', 'max_suspicious_pct'], _dec_rows([
                    ['@homechef_amy', 'TikTok', '88.50', '6.20', '4.50', '75.00', '12.00'],
                    ['@dailygear_leo', 'YouTube', '81.00', '4.80', '8.00', '75.00', '12.00']], {2, 3, 4, 5, 6})),
                'creator_economics_table': ('Econ', ['creator_handle', 'samples_sent_units', 'sample_unit_cost_base', 'post_completion_rate', 'flat_fee_base', 'commission_rate', 'product_cm_rate', 'expected_attributed_gmv_base'], _dec_rows([
                    ['@homechef_amy', 12, '25.00', '0.85', '800.00', '0.12', '0.48', '16000.00'],
                    ['@dailygear_leo', 10, '25.00', '0.70', '600.00', '0.10', '0.45', '8500.00']], {2, 3, 4, 5, 6, 7})),
            }},
        'integrated-campaign-budget-iroas': {
            'price': 100, 'deltas': ('campaign_halo_closure_delta',),
            'args': {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home', 'campaign_theme': 'Spring Refresh'},
            'tables': {
                'campaign_channel_budget_table': ('Campaign', ['channel_id', 'campaign_wave', 'allocated_budget_base', 'direct_incremental_gmv_base', 'halo_lift_gmv_base', 'blended_cm_rate'], _dec_rows([
                    ['META-BRAND', 'Wave-1', '18000.00', '48000.00', '22000.00', '0.44'],
                    ['YOUTUBE-PR', 'Wave-1', '12000.00', '24000.00', '16000.00', '0.42']], {2, 3, 4, 5})),
                'claim_consistency_table': ('Claims', ['asset_id', 'channel_id', 'market_code', 'core_claim_aligned', 'substantiation_attached'], [
                    ['AST-101', 'META-BRAND', 'US', True, True],
                    ['AST-102', 'YOUTUBE-PR', 'US', True, False]]),
            }},
    }


BATCH5_CASES = _build_batch5_cases()


class StoreWfOpsBatch5Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a, cls.staff_b, cls.staff_c = (um.objects.create_user(username=u, email=f'{u}@example.test', is_staff=True) for u in ('wf6_sub', 'wf6_ver', 'wf6_dec'))
        cls.owner = um.objects.create_user(username='wf6_owner', email='wf6_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf6-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF6 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf6-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf6', 'RS256')]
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
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf6-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf6')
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
    def test_01_batch5_admit_dry_run_confirm_and_idempotent_rerun(self):
        self.assertGreaterEqual(len(ALL_THIRTYTWO_PACKS), 32)
        self.assertGreaterEqual(len(WF_OPERATOR_REGISTRY), 104)
        self.assertEqual(len(WF_PACK_RUNNERS), len(ALL_THIRTYTWO_PACKS) - 1)
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before, slug_arg = ledger(), ('--slugs', ','.join(WF6_SLUGS))
        dry = _run_admit(*self._staff_args(), *slug_arg, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 8, 0, before))
        pub = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 8, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 8, before[1] + 8, before[2] + 16))
        rerun = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 8, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch5_eight_workflows_positive_e2e_views_and_zero_float_ast(self):
        float_hits = [f'{py.name}:{node.lineno}' for py in sorted(WF_OPS_DIR.glob('*.py')) for node in ast.walk(ast.parse(py.read_text(encoding='utf-8')))
                      if (isinstance(node, ast.Constant) and isinstance(node.value, float))
                      or (isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == 'float') or (isinstance(node.func, ast.Attribute) and node.func.attr == 'float')))]
        self.assertEqual(float_hits, [], f'float literals/calls in wf_ops: {float_hits}')
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF6_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf6-pos-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH5_CASES.items():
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
                self.assertEqual(risk_omni_views.validate_risk_omni_view_guards(spec['view_template'], res_json), [])
                bundle = risk_omni_views.assemble_risk_omni_deliverables(slug, spec['meta']['name_zh'], spec, res_json)
                self.assertEqual((bundle['ui_blocks']['schema_version'], bundle['ui_blocks']['external_write_authorized'], scan_seller_payload_leaks(bundle['ui_blocks']), scan_seller_payload_leaks(bundle['report_md'])), ('sage.deliverable_view.v1', False, [], []))
                self._assert_xlsx(bundle['workbook_bytes'], f'{slug}:wf6_wb')
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                self._assert_xlsx(wb_resp.content, slug)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                rep_txt = rep_resp.content.decode('utf-8')
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_txt), _scan_d04_05_24(rep_txt)), (200, [], []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_negative_missing_required_columns_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF6_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf6-neg-500', '500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, table_slot, missing_col in (('store-account-health-poa-audit', 'account_metrics_table', 'defect_orders'), ('omnichannel-expansion-pnl-model', 'channel_unit_pnl_table', 'commission_rate')):
            with self.subTest(workflow=slug, missing_col=missing_col):
                case = BATCH5_CASES[slug]
                run_num = self._start_run(web, hdrs, slug, case, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (case['price'], case['price'], 'INDETERMINATE_MISSING_INPUT'))
                s = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((s['run_stop_state'], s['quota_settlement_state'], s['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_04_catalog_41_workflows_and_payload_budget(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for it in items if it['declared_supply_state'] == 'runnable')
        gaps = sum(1 for it in items if it['declared_supply_state'] == 'explicit_gap')
        print(f'\n[wf6-catalog] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes}')
        self.assertEqual((resp.status_code, len(items), runnable, gaps, scan_seller_payload_leaks(body)), (200, len(legacy_slugs) + len(ALL_THIRTYTWO_PACKS) + 1, len(legacy_slugs) + len(ALL_THIRTYTWO_PACKS), 1, []))
        self.assertNotIn('composition_previews', body)
        self.assertLess(raw_bytes, 210_000, f'catalog bytes={raw_bytes}')
        self.assertLess(raw_bytes, 262_144, f'catalog cliff bytes={raw_bytes}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_desktop_workflows_40_runnable_and_access_plan_13_keys(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        d_hdrs = self._desktop_headers()
        full = Client().get('/api/desktop/store/workflows', **d_hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[wf6-desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, len(legacy_slugs) + len(ALL_THIRTYTWO_PACKS), len(legacy_slugs) + len(ALL_THIRTYTWO_PACKS), []))
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_THIRTYTWO_PACKS))
        self.assertLess(full_bytes, 15_000, f'desktop workflows bytes={full_bytes}')
        web, w_hdrs = self._web_client()
        issued = web.post('/api/store/v1/access-plans', json.dumps({'plan_kind': 'initial', 'operating_scope': SAMPLE_SCOPE, 'selected_slugs': ['store-account-health-poa-audit']}), content_type='application/json', **w_hdrs)
        self.assertEqual((issued.status_code, scan_seller_payload_leaks(issued.json())), (201, []), issued.content)
        pulled = Client().get(f"/api/desktop/store/access-plans/{issued.json()['access_plan']['plan_code']}", **d_hdrs)
        self.assertEqual(pulled.status_code, 200, pulled.content)
        pb = pulled.json()
        wire_item = pb['envelope']['payload']['items'][0]
        self.assertEqual((set(pb['envelope']['payload'].keys()), pb['envelope']['payload']['max_permission_tier'], wire_item['seat_id']), (ACCESS_PLAN_13_KEYS, 'read_only', 'AGT-027'))
        self.assertEqual([h for h in scan_seller_payload_leaks(pb) if h != ('RULE-SPECIALIST-SEAT-ID', '$.envelope.payload.items[0].seat_id')], [])
