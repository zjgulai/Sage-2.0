"""Wave Growth-2A (Batch 6 / ST-933..940) admission, 8-pack E2E, 0-credit sample-run, template roundtrip, catalog 49 & desktop 48 budget tests."""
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

from . import desktop_auth, store, store_runs, store_sdp01_workflow_bridge as sdp01_bridge, store_wf_samples
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreRun, StoreWorkflow
from .store_sdp01_adapter import build_store_run_7x7_settlement
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key
from .store_v2_workflow_packs import ALLOWED_VIEW_BLOCKS, _scan_d04_05_24, get_workflow_pack_spec, load_workflow_pack_entries
from .store_wf_tabular import _parse_xlsx, build_xlsx_workbook, sniff_and_validate_tabular_upload
from .wf_ops import WF_OPERATOR_REGISTRY, WF_PACK_RUNNERS, rd_live_views

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
WF_OPS_DIR = Path(__file__).resolve().parent / 'wf_ops'
ALL_FORTY_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
WF7_SLUGS = rd_live_views.WF7_RD_LIVE_SLUGS
ACCESS_PLAN_13_KEYS = frozenset({'schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'created_by_user_id', 'issued_at', 'expires_at', 'max_permission_tier', 'operating_scope', 'operating_scope_sha256', 'sanbao_resource_mapping', 'items'})
SAMPLE_SCOPE = {'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['US'], 'channel': ['amazon', 'shopify'], 'product': ['SYN0000101'], 'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none'}
SDP01_EXPECTED = {
    'listing-claim-compliance-gate': 'content_compliance_audit', 'livestream-conversion-risk-audit': 'viral_remake_pack',
    'pdp-video-cro-funnel-experiment': 'ad_creative_diagnosis', 'search-ranking-drift-bias-audit': 'voc_opportunity_chain',
    'product-prd-acceptance-gate': None, 'customs-hs-origin-duty-gate': None, 'mega-promo-war-room-margin-pnl': None, 'member-tier-perks-cost-roi': None,
}


def _xlsx(sheet: str, cols: list[str], rows: list[list]) -> bytes:
    return build_xlsx_workbook([(sheet, cols, rows)])


def _run_admit(*args: str) -> dict:
    out = io.StringIO()
    call_command('store_workflow_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


def _dec(rows: list[list], cols: set[int]) -> list[list]:
    return [[Decimal(v) if i in cols and isinstance(v, str) else v for i, v in enumerate(r)] for r in rows]


def _build_batch6_cases() -> dict[str, dict]:
    """Self-contained synthetic positive inputs for all 8 Wave Growth-2A workflows (ST-933..940)."""
    base = {'base_currency': 'USD', 'analysis_period': '2027-01', 'brand_alias': 'Northstar Home'}
    sf = {'base_currency': 'USD', 'analysis_period': '2027-01', 'storefront_alias': 'Northstar DTC'}
    return {
        'product-prd-acceptance-gate': {
            'price': 100, 'deltas': ('prd_gate_closure_delta',), 'args': {**base, 'launch_wave_label': '2027Q1-Hardware-Gate'},
            'tables': {
                'prd_acceptance_table': ('PrdGate', ['item_id', 'sku_code', 'market', 'total_must_criteria', 'passed_must_criteria', 'criteria_weight', 'readiness_score_pct'], _dec([
                    ['PRD-01', 'SKU-RD-101', 'US', 10, 10, '0.60', '92.00'], ['PRD-02', 'SKU-RD-102', 'DE', 8, 7, '0.40', '84.50']], {5, 6})),
                'milestone_schedule_table': ('Milestones', ['milestone_id', 'sku_code', 'stage_name', 'planned_duration_days', 'baseline_day', 'forecast_day', 'daily_planned_units', 'unit_contribution_margin_base'], _dec([
                    ['MIL-01', 'SKU-RD-101', 'DVT Tooling', 20, 30, 33, 80, '18.50'], ['MIL-02', 'SKU-RD-102', 'PVT Drop Test', 15, 45, 45, 60, '15.00']], {7})),
            }},
        'search-ranking-drift-bias-audit': {
            'price': 100, 'deltas': ('ranking_audit_closure_delta',), 'args': {**base, 'experiment_label': 'Rank-v4-Audit'},
            'tables': {
                'feature_drift_bin_table': ('DriftBins', ['bin_id', 'feature_name', 'expected_share', 'actual_share'], _dec([
                    ['BIN-01', 'price_tier_low', '0.3500', '0.3200'], ['BIN-02', 'price_tier_mid', '0.4000', '0.4200'], ['BIN-03', 'price_tier_high', '0.2500', '0.2600']], {2, 3})),
                'ranking_slot_perf_table': ('SlotPerf', ['slot_id', 'slot_name', 'impressions', 'ctr_t0', 'cvr_t0', 'aov_t0_base', 'ctr_t1', 'cvr_t1', 'aov_t1_base', 'gross_margin_rate'], _dec([
                    ['SLT-01', 'Home Hero Grid', 80000, '0.0420', '0.0500', '78.00', '0.0440', '0.0520', '80.00', '0.44'],
                    ['SLT-02', 'Search Top Row', 55000, '0.0560', '0.0600', '68.00', '0.0540', '0.0580', '69.00', '0.42']], {3, 4, 5, 6, 7, 8, 9})),
            }},
        'listing-claim-compliance-gate': {
            'price': 100, 'deltas': ('compliance_gate_closure_delta',), 'args': {**base, 'compliance_batch_label': 'US-EU-Claim-Gate'},
            'tables': {
                'claim_evidence_table': ('Claims', ['claim_id', 'sku_code', 'market', 'claim_category', 'evidence_attached', 'launch_date', 'cert_expiry_date', 'min_buffer_days'], [
                    ['CLM-01', 'SKU-CM-201', 'US', 'BPA_FREE_CERT', True, '2027-01-10', '2027-09-20', 60], ['CLM-02', 'SKU-CM-202', 'EU', 'CE_EMC_LAB', False, '2027-01-10', '2027-02-15', 60]]),
                'restricted_policy_table': ('Policy', ['rule_id', 'sku_code', 'market', 'regulation_code', 'sku_monthly_gmv_base', 'takedown_prob_rate', 'penalty_cap_base', 'policy_breach_flag'], _dec([
                    ['RUL-01', 'SKU-CM-201', 'US', 'US-FDA-CONTACT', '24000.00', '0.2000', '5000.00', True], ['RUL-02', 'SKU-CM-202', 'EU', 'EU-CE-GPSR', '16000.00', '0.0800', '3000.00', False]], {4, 5, 6})),
            }},
        'customs-hs-origin-duty-gate': {
            'price': 120, 'deltas': ('customs_duty_closure_delta',), 'args': {**base, 'shipment_batch_label': 'HS-Batch-2701'},
            'tables': {
                'customs_declaration_table': ('Customs', ['decl_id', 'sku_code', 'destination_market', 'hs_code', 'fob_value_base', 'non_originating_bom_base', 'fta_min_rvc_rate', 'intl_freight_base', 'insurance_base', 'mfn_duty_rate', 'additional_tariff_rate', 'fta_pref_discount_rate'], _dec([
                    ['DCL-01', 'SKU-HS-301', 'US', '8516.79.0000', '36000.00', '14000.00', '0.5000', '2600.00', '200.00', '0.0500', '0.0750', '0.0350'],
                    ['DCL-02', 'SKU-HS-302', 'DE', '8509.40.0000', '22000.00', '12000.00', '0.5500', '1900.00', '150.00', '0.0420', '0.0000', '0.0200']], {4, 5, 6, 7, 8, 9, 10, 11})),
                'hs_permit_compliance_table': ('Permits', ['permit_line_id', 'sku_code', 'hs_code', 'required_hs_permits', 'verified_mandatory_permits', 'shipment_value_base', 'demurrage_rate_per_day', 'expected_hold_days'], _dec([
                    ['PRM-01', 'SKU-HS-301', '8516.79.0000', 3, 3, '38800.00', '0.0040', 4], ['PRM-02', 'SKU-HS-302', '8509.40.0000', 4, 3, '24050.00', '0.0050', 6]], {5, 6})),
            }},
        'livestream-conversion-risk-audit': {
            'price': 100, 'deltas': ('livestream_pnl_closure_delta',), 'args': {**sf, 'session_label': 'Winter-Prime-Live'},
            'tables': {
                'live_slot_conversion_table': ('LiveSlots', ['slot_id', 'sku_code', 'total_views', 'sku_gmv_base', 'gross_margin_rate', 'platform_fee_rate', 'paid_boost_spend_base', 'host_commission_base'], _dec([
                    ['LVS-01', 'SKU-LV-401', 35000, '4900.00', '0.52', '0.08', '420.00', '310.00'], ['LVS-02', 'SKU-LV-402', 24000, '2640.00', '0.46', '0.08', '380.00', '220.00']], {3, 4, 5, 6, 7})),
                'minute_traffic_table': ('Traffic', ['checkpoint_id', 'minute_label', 'curr_min_viewers', 'rolling_mean_viewers', 'rolling_std_viewers'], _dec([
                    ['MCP-01', '18:10 UTC', 1240, '1180.00', '110.00'], ['MCP-02', '18:25 UTC', 760, '1150.00', '120.00']], {3, 4})),
                'compliance_event_table': ('LiveRisk', ['event_id', 'risk_category', 'severity_weight', 'hit_count'], _dec([
                    ['CEV-01', 'price_anchor_disclosure_gap', '1.50', 2], ['CEV-02', 'exaggerated_efficacy_phrase', '2.00', 1]], {2})),
            }},
        'mega-promo-war-room-margin-pnl': {
            'price': 120, 'deltas': ('promo_pnl_waterfall_closure_delta',), 'args': {**sf, 'campaign_event_name': 'Winter Mega Deal'},
            'tables': {
                'promo_sku_pnl_table': ('PromoPnl', ['promo_sku_id', 'sku_code', 'min_30d_price_base', 'required_discount_pct', 'promo_price_base', 'unit_var_cost_base', 'min_unit_margin_floor_base', 'baseline_units', 'incremental_units', 'platform_deal_fee_base', 'promo_ad_spend_base'], _dec([
                    ['PMO-01', 'SKU-PM-501', '80.00', '0.15', '66.00', '30.00', '25.00', 260, 440, '1200.00', '3400.00'],
                    ['PMO-02', 'SKU-PM-502', '120.00', '0.20', '94.00', '44.00', '35.00', 150, 300, '1400.00', '3600.00']], {2, 3, 4, 5, 6, 9, 10})),
                'war_room_pacing_table': ('Pacing', ['slot_id', 'channel_slot', 'planned_gmv_to_hour_base', 'actual_gmv_to_hour_base', 'remaining_sellable_units', 'trailing_hourly_velocity'], _dec([
                    ['WRS-01', 'Lightning Deal Slot 1', '42000.00', '45600.00', 1200, '50.00'], ['WRS-02', 'Brand Storefront Hero', '28000.00', '24500.00', 320, '40.00']], {2, 3, 5})),
            }},
        'member-tier-perks-cost-roi': {
            'price': 100, 'deltas': ('perk_recon_and_roi_closure_delta',), 'args': {**sf, 'program_alias': 'Northstar Club'},
            'tables': {
                'perk_issuance_recon_table': ('PerkRecon', ['recon_id', 'tier_code', 'perk_type', 'entitled_value_base', 'issued_value_base'], _dec([
                    ['PKR-01', 'SILVER', 'welcome_coupon', '2000.00', '2000.00'], ['PKR-02', 'GOLD', 'free_shipping_voucher', '3200.00', '3350.00']], {3, 4})),
                'member_tier_economics_table': ('TierEcon', ['tier_id', 'tier_code', 'active_members', 'coupon_burn_base', 'points_liability_base', 'free_ship_subsidy_base', 'gift_cogs_base', 'member_gross_margin_base', 'matched_incremental_margin_base', 'subscription_fee_rev_base'], _dec([
                    ['MTR-01', 'SILVER', 1000, '1500.00', '700.00', '550.00', '300.00', '21000.00', '5600.00', '2100.00'],
                    ['MTR-02', 'GOLD', 450, '1950.00', '950.00', '800.00', '550.00', '31000.00', '8400.00', '2900.00']], {3, 4, 5, 6, 7, 8, 9})),
            }},
        'pdp-video-cro-funnel-experiment': {
            'price': 100, 'deltas': ('cro_funnel_closure_delta',), 'args': {**sf, 'funnel_scope_label': 'PDP-Video-CRO-Q1'},
            'tables': {
                'funnel_stage_dropoff_table': ('Funnel', ['stage_id', 'stage_name', 'prev_step_sessions', 'curr_step_sessions', 'target_cvr_lift', 'aov_base', 'product_cm_rate'], _dec([
                    ['FST-01', 'PDP View to ATC', 65000, 5850, '0.015', '86.00', '0.45'], ['FST-02', 'ATC to Paid Order', 5850, 3510, '0.030', '86.00', '0.45']], {4, 5, 6})),
                'cro_experiment_hypothesis_table': ('Experiments', ['experiment_id', 'hypothesis_title', 'baseline_cvr', 'target_cvr', 'z_alpha', 'z_beta', 'daily_arm_sessions', 'impact_score', 'confidence_score', 'ease_score'], _dec([
                    ['EXP-01', '15s Hero Video Hook', '0.090', '0.106', '1.96', '0.84', 1100, '8.50', '8.20', '7.80'],
                    ['EXP-02', 'Express Checkout Badge', '0.600', '0.645', '1.96', '0.84', 420, '7.90', '8.50', '8.40']], {2, 3, 4, 5, 7, 8, 9})),
            }},
    }


BATCH6_CASES = _build_batch6_cases()


class StoreWfOpsBatch6Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a, cls.staff_b, cls.staff_c = (um.objects.create_user(username=u, email=f'{u}@example.test', is_staff=True) for u in ('wf7_sub', 'wf7_ver', 'wf7_dec'))
        cls.owner = um.objects.create_user(username='wf7_owner', email='wf7_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf7-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF7 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf7-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf7', 'RS256')]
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
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf7-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf7')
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
    def test_01_batch6_admit_idempotent_registry_and_sdp01_mapping(self):
        self.assertGreaterEqual(len(ALL_FORTY_PACKS), 40)
        self.assertGreaterEqual(len(WF_OPERATOR_REGISTRY), 128)
        self.assertEqual((len(WF_PACK_RUNNERS), set(WF7_SLUGS)), (len(ALL_FORTY_PACKS) - 1, set(BATCH6_CASES.keys())))
        for slug, expected_profile in SDP01_EXPECTED.items():
            m = sdp01_bridge.get_pack_sdp01_mapping(slug)
            self.assertEqual(m['workflow_profile'] if m else None, expected_profile, slug)
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before, slug_arg = ledger(), ('--slugs', ','.join(WF7_SLUGS))
        dry = _run_admit(*self._staff_args(), *slug_arg, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 8, 0, before))
        pub = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 8, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 8, before[1] + 8, before[2] + 16))
        rerun = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 8, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch6_eight_workflows_positive_e2e_views_and_zero_float_ast(self):
        float_hits = [f'{py.name}:{node.lineno}' for py in sorted(WF_OPS_DIR.glob('*.py')) for node in ast.walk(ast.parse(py.read_text(encoding='utf-8')))
                      if (isinstance(node, ast.Constant) and isinstance(node.value, float))
                      or (isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == 'float') or (isinstance(node.func, ast.Attribute) and node.func.attr == 'float')))]
        self.assertEqual(float_hits, [], f'float literals/calls in wf_ops: {float_hits}')
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF7_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf7-pos-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH6_CASES.items():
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
                self.assertEqual(rd_live_views.validate_rd_live_view_guards(spec['view_template'], res_json), [])
                bundle = rd_live_views.assemble_rd_live_deliverables(slug, spec['meta']['name_zh'], spec, res_json)
                self.assertEqual((bundle['ui_blocks']['schema_version'], bundle['ui_blocks']['external_write_authorized'], scan_seller_payload_leaks(bundle['ui_blocks']), scan_seller_payload_leaks(bundle['report_md'])), ('sage.deliverable_view.v1', False, [], []))
                self._assert_xlsx(bundle['workbook_bytes'], f'{slug}:wf7_wb')
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                self._assert_xlsx(wb_resp.content, slug)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                rep_txt = rep_resp.content.decode('utf-8')
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_txt), _scan_d04_05_24(rep_txt)), (200, [], []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_all_eight_negative_missing_column_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF7_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf7-neg-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, case in BATCH6_CASES.items():
            table_slot, (_, cols, _) = next(iter(case['tables'].items()))
            missing_col = cols[-1]
            with self.subTest(workflow=slug, missing_col=missing_col):
                run_num = self._start_run(web, hdrs, slug, case, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (case['price'], case['price'], 'INDETERMINATE_MISSING_INPUT'))
                s = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((s['run_stop_state'], s['quota_settlement_state'], s['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True)
    def test_04_batch6_sample_run_zero_credit_guest_preview_and_17_slot_templates(self):
        web, hdrs = self._web_client()
        guest, slot_count = Client(), 0
        for idx, slug in enumerate(WF7_SLUGS):
            spec = get_workflow_pack_spec(slug)
            r = web.post('/api/store/v1/trials/sample-run', json.dumps({'workflow': slug, 'lang': 'zh'}), content_type='application/json', **hdrs)
            self.assertEqual(r.status_code, 201, (slug, r.content[:200]))
            body, run_obj = r.json(), r.json()['run']
            self.assertEqual((body.get('sample_trial'), run_obj['state'], run_obj['reserved'], run_obj['max_credits'], run_obj['charged']), (True, 'delivered', 0, 0, 0))
            self.assertEqual(({b['block_type'] for b in run_obj['deliverable_view']['blocks']}, scan_seller_payload_leaks(body)), (ALLOWED_VIEW_BLOCKS, []))
            dl = guest.get(next(d for d in run_obj['deliverables'] if d['kind'] == 'workbook')['url'])
            self.assertEqual((dl.status_code, dl.content[:4]), (200, b'PK\x03\x04'), slug)
            g = guest.get(f'/api/store/v1/trials/synthetic?slug={slug}&include_preview=1&lang=zh')
            gb = g.json()
            self.assertEqual((g.status_code, gb.get('preview_cached'), {b['block_type'] for b in gb['deliverable_view']['blocks']}, scan_seller_payload_leaks(gb)), (200, True, ALLOWED_VIEW_BLOCKS, []))
            for upload in spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ():
                slot, req_cols = str(upload['slot']), [str(c) for c in (upload.get('required_columns') or ())]
                slot_count += 1
                tr = guest.get(f"/api/store/v1/catalog/{slug}/templates/{slot}.xlsx?lang={'en' if (idx % 2 == 0 and slot_count % 2 == 0) else 'zh'}")
                self.assertEqual((tr.status_code, tr['Content-Type'], len(tr['Content-Type'])), (200, XLSX_MIME, 65), f'{slug}:{slot}')
                with zipfile.ZipFile(io.BytesIO(tr.content)) as zf:
                    self.assertTrue({'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'}.issubset(zf.namelist()), f'{slug}:{slot}')
                ct, cols, rows = _parse_xlsx(tr.content, 1000)
                self.assertEqual((ct, cols), ('application/x-xlsx', req_cols), f'{slug}:{slot}')
                self.assertEqual(len(rows), min(2, len(store_wf_samples.get_slot_typed_rows(slug, slot)[1])), f'{slug}:{slot}')
            self.assertTrue(store_wf_samples.is_verified_sample_input(slug, store_wf_samples.build_sample_quote_input(slug)), slug)
        self.assertEqual(slot_count, 17)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_catalog_49_workflows_desktop_48_runnable_and_access_plan_13_keys(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for it in items if it['declared_supply_state'] == 'runnable')
        gaps = sum(1 for it in items if it['declared_supply_state'] == 'explicit_gap')
        print(f'\n[wf7-catalog] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes}')
        self.assertEqual((resp.status_code, len(items), runnable, gaps, scan_seller_payload_leaks(body)), (200, len(legacy_slugs) + len(ALL_FORTY_PACKS) + 1, len(legacy_slugs) + len(ALL_FORTY_PACKS), 1, []))
        self.assertTrue(len(items) >= 49 and 'composition_previews' not in body and raw_bytes < 105_000 and raw_bytes < 262_144, f'catalog bytes={raw_bytes}')
        d_hdrs = self._desktop_headers()
        full = Client().get('/api/desktop/store/workflows', **d_hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[wf7-desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, len(legacy_slugs) + len(ALL_FORTY_PACKS), len(legacy_slugs) + len(ALL_FORTY_PACKS), []))
        self.assertTrue(len(full_body['items']) >= 48 and full_bytes < 16_000, f'desktop workflows bytes={full_bytes}')
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_FORTY_PACKS))
        web, w_hdrs = self._web_client()
        issued = web.post('/api/store/v1/access-plans', json.dumps({'plan_kind': 'initial', 'operating_scope': SAMPLE_SCOPE, 'selected_slugs': ['product-prd-acceptance-gate']}), content_type='application/json', **w_hdrs)
        self.assertEqual((issued.status_code, scan_seller_payload_leaks(issued.json())), (201, []), issued.content)
        pulled = Client().get(f"/api/desktop/store/access-plans/{issued.json()['access_plan']['plan_code']}", **d_hdrs)
        self.assertEqual(pulled.status_code, 200, pulled.content)
        pb = pulled.json()
        wire_item = pb['envelope']['payload']['items'][0]
        self.assertEqual((set(pb['envelope']['payload'].keys()), pb['envelope']['payload']['max_permission_tier'], wire_item['seat_id']), (ACCESS_PLAN_13_KEYS, 'read_only', 'AGT-013'))
        self.assertEqual([h for h in scan_seller_payload_leaks(pb) if h != ('RULE-SPECIALIST-SEAT-ID', '$.envelope.payload.items[0].seat_id')], [])
