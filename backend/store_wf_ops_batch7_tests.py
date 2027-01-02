"""Wave Growth-3A (Batch 7 / ST-941..948) 8-pack E2E, 0-credit samples, dual-lang templates, SDP-01 bridge hardening & 57/56 catalog budget tests."""
from __future__ import annotations

import ast
from datetime import timedelta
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
import httpx
from jsonschema import Draft202012Validator

from . import desktop_auth, store, store_runs, store_sdp01_adapter as sdp01_adapter, store_sdp01_workflow_bridge as sdp01_bridge, store_v2_workflow_runner as wf_runner, store_wf_samples
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreRun, StoreWorkflow
from .sdp01_bridge_client import SDP01BridgeClient
from .store_sdp01_adapter import build_store_run_7x7_settlement
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key
from .store_v2_workflow_packs import ALLOWED_VIEW_BLOCKS, _scan_d04_05_24, get_workflow_pack_spec, load_workflow_pack_entries
from .store_wf_tabular import _parse_xlsx, build_xlsx_workbook, sniff_and_validate_tabular_upload
from .wf_ops import WF_OPERATOR_REGISTRY, WF_PACK_RUNNERS, treasury_cs_views

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
WF_OPS_DIR = Path(__file__).resolve().parent / 'wf_ops'
ALL_FORTY_EIGHT_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
WF8_SLUGS = treasury_cs_views.WF8_TREASURY_CS_SLUGS
ACCESS_PLAN_13_KEYS = frozenset({'schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'created_by_user_id', 'issued_at', 'expires_at', 'max_permission_tier', 'operating_scope', 'operating_scope_sha256', 'sanbao_resource_mapping', 'items'})
SAMPLE_SCOPE = {'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['US'], 'channel': ['amazon', 'shopify'], 'product': ['SYN0000101'], 'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none'}
BRIDGE_URL, BRIDGE_KEY, BRIDGE_SECRET = 'https://bridge.synthetic.invalid', 'syn-key-wf8', 'syn-hmac-secret-wf8-0123456789ab'
PACK_META: dict[str, tuple[int, str]] = {
    'annual-budget-rolling-forecast': (120, 'budget_closure_delta'), 'fx-hedge-exposure-landed-cost': (120, 'fx_landed_closure_delta'),
    'group-kpi-variance-correction': (120, 'kpi_variance_closure_delta'), 'retail-internal-control-audit': (100, 'ic_audit_closure_delta'),
    'presale-advisory-routing-guard': (100, 'presale_guard_closure_delta'), 'multilingual-complaint-sla-audit': (100, 'complaint_audit_closure_delta'),
    'pr-media-sentiment-fact-audit': (100, 'pr_fact_audit_closure_delta'), 'retail-data-quality-lineage-gate': (120, 'data_governance_closure_delta'),
}
SDP01_EXPECTED: dict[str, str | None] = {
    'presale-advisory-routing-guard': 'voc_opportunity_chain', 'pr-media-sentiment-fact-audit': 'viral_remake_pack',
    'annual-budget-rolling-forecast': None, 'fx-hedge-exposure-landed-cost': None, 'group-kpi-variance-correction': None,
    'retail-internal-control-audit': None, 'multilingual-complaint-sla-audit': None, 'retail-data-quality-lineage-gate': None,
}


def _xlsx(sheet: str, cols: list[str], rows: list[list]) -> bytes:
    return build_xlsx_workbook([(sheet, cols, rows)])


def _run_admit(*args: str) -> dict:
    out = io.StringIO()
    call_command('store_workflow_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


def _mock_bridge_client(handler) -> SDP01BridgeClient:
    async def _wrapped(req: httpx.Request) -> httpx.Response:
        return handler(req)
    return SDP01BridgeClient(base_url=BRIDGE_URL, bearer_token=BRIDGE_KEY, hmac_secret=BRIDGE_SECRET, mode='sdp01_live_primary', transport=httpx.MockTransport(_wrapped))


def _pack_xlsx_case(slug: str) -> tuple[dict, dict[str, tuple[list[str], list[list]]]]:
    spec, canon = get_workflow_pack_spec(slug), store_wf_samples.get_canonical_sample_inputs(slug)
    slots = [str(u['slot']) for u in (spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ())]
    return {k: v for k, v in canon.items() if k not in slots}, {slot: store_wf_samples.get_slot_typed_rows(slug, slot) for slot in slots}


class StoreWfOpsBatch7Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a, cls.staff_b, cls.staff_c = (um.objects.create_user(username=u, email=f'{u}@example.test', is_staff=True) for u in ('wf8_sub', 'wf8_ver', 'wf8_dec'))
        cls.owner = um.objects.create_user(username='wf8_owner', email='wf8_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf8-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='WF8 联合测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf8-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        keys = [public_jwk(self.rsa_key, 'rsa-wf8', 'RS256')]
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
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf8-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf8')
        return {'HTTP_AUTHORIZATION': f'Bearer {tok}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _upload(self, web: Client, hdrs: dict[str, str], fname: str, raw: bytes) -> str:
        resp = web.post('/api/store/files', {'purpose': 'wf_table', 'file': SimpleUploadedFile(fname, raw, XLSX_MIME)}, **hdrs)
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()['file']['id']

    def _start_run(self, web: Client, hdrs: dict[str, str], slug: str, *, drop: tuple[str, str] | None = None) -> str:
        scalars, tables = _pack_xlsx_case(slug)
        inputs = dict(scalars)
        for idx, (slot, (cols, rows)) in enumerate(tables.items(), start=1):
            if drop and drop[0] == slot:
                ci = cols.index(drop[1])
                cols, rows = [c for i, c in enumerate(cols) if i != ci], [[v for i, v in enumerate(r) if i != ci] for r in rows]
            inputs[slot] = {'file_id': self._upload(web, hdrs, f'{slot}.xlsx', _xlsx(f'Data{idx}', cols, rows))}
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
    def test_01_batch7_admit_idempotent_registry_and_sdp01_17_mappings(self):
        self.assertEqual((len(ALL_FORTY_EIGHT_PACKS), len(WF_OPERATOR_REGISTRY), len(WF_PACK_RUNNERS), len(sdp01_bridge.WORKFLOW_PACK_SDP01_MAP)), (48, 152, 47, 17))
        self.assertEqual(set(WF8_SLUGS), set(PACK_META.keys()))
        for slug, expected_profile in SDP01_EXPECTED.items():
            m = sdp01_bridge.get_pack_sdp01_mapping(slug)
            self.assertEqual(m['workflow_profile'] if m else None, expected_profile, slug)
        ledger = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        before, slug_arg = ledger(), ('--slugs', ','.join(WF8_SLUGS))
        dry = _run_admit(*self._staff_args(), *slug_arg, '--dry-run')
        self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts'].get('failed', 0), ledger()), (True, True, 8, 0, before))
        pub = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts'].get('failed', 0)), (True, False, 8, 0))
        after = ledger()
        self.assertEqual(after, (before[0] + 8, before[1] + 8, before[2] + 16))
        rerun = _run_admit(*self._staff_args(), *slug_arg, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), ledger()), (True, 8, 0, after))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_02_batch7_eight_workflows_positive_e2e_views_and_zero_float_ast(self):
        float_hits = [f'{py.name}:{node.lineno}' for py in sorted(WF_OPS_DIR.glob('*.py')) for node in ast.walk(ast.parse(py.read_text(encoding='utf-8')))
                      if (isinstance(node, ast.Constant) and isinstance(node.value, float))
                      or (isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == 'float') or (isinstance(node.func, ast.Attribute) and node.func.attr == 'float')))]
        self.assertEqual(float_hits, [], f'float literals/calls in wf_ops: {float_hits}')
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF8_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf8-pos-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, (price, delta_key) in PACK_META.items():
            with self.subTest(workflow=slug):
                spec, run_num = get_workflow_pack_spec(slug), self._start_run(web, hdrs, slug)
                run_obj = StoreRun.objects.get(number=run_num)
                if run_obj.state not in store_runs.TERMINAL:
                    store_runs.advance(run_obj.pk, force=True)
                run_data = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_data['state'], run_data['billable_units'], run_data['charged'], scan_seller_payload_leaks(run_data)), ('delivered', 1, price, []))
                by_kind = {d['kind']: d for d in run_data['deliverables']}
                self.assertEqual(set(by_kind.keys()), {'workbook', 'report', 'result_json', 'ui_blocks'})
                res_json = self._fetch_signed(by_kind['result_json']['url']).json()
                Draft202012Validator(spec['output_schema']).validate(res_json)
                self.assertEqual(res_json['deterministic_outputs']['kpis'].get(delta_key), '0.00', (slug, delta_key))
                self.assertEqual((scan_seller_payload_leaks(res_json), _scan_d04_05_24(res_json)), ([], []))
                ui_json = self._fetch_signed(by_kind['ui_blocks']['url']).json()
                self.assertEqual((ui_json['schema_version'], ui_json['external_write_authorized'], {b['block_type'] for b in ui_json['blocks']}, scan_seller_payload_leaks(ui_json)), ('sage.deliverable_view.v1', False, ALLOWED_VIEW_BLOCKS, []))
                self.assertTrue(all(b.get('dismissible') is False for b in ui_json['blocks'] if b['block_type'] == 'evidence_passport'))
                self.assertEqual(treasury_cs_views.validate_treasury_cs_view_guards(spec['view_template'], res_json), [])
                bundle = treasury_cs_views.assemble_treasury_cs_deliverables(slug, spec['meta']['name_zh'], spec, res_json)
                self.assertEqual((bundle['ui_blocks']['schema_version'], bundle['ui_blocks']['external_write_authorized'], scan_seller_payload_leaks(bundle['ui_blocks']), scan_seller_payload_leaks(bundle['report_md'])), ('sage.deliverable_view.v1', False, [], []))
                self._assert_xlsx(bundle['workbook_bytes'], f'{slug}:wf8_wb')
                wb_resp = self._fetch_signed(by_kind['workbook']['url'])
                self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
                self._assert_xlsx(wb_resp.content, slug)
                rep_resp = self._fetch_signed(by_kind['report']['url'])
                rep_txt = rep_resp.content.decode('utf-8')
                self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_txt), _scan_d04_05_24(rep_txt)), (200, [], []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_all_eight_negative_missing_column_zero_credit_abstention(self):
        self.assertTrue(_run_admit(*self._staff_args(), '--slugs', ','.join(WF8_SLUGS), '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf8-neg-1500', '1500', timezone.now() + timedelta(days=30))
        web, hdrs = self._web_client()
        for slug, (price, _) in PACK_META.items():
            _, tables = _pack_xlsx_case(slug)
            table_slot, (cols, _) = next(iter(tables.items()))
            missing_col = cols[-1]
            with self.subTest(workflow=slug, missing_col=missing_col):
                run_num = self._start_run(web, hdrs, slug, drop=(table_slot, missing_col))
                run_obj = StoreRun.objects.get(number=run_num)
                det = web.get(f'/api/store/runs/{run_num}', **hdrs).json()['run']
                self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
                self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (price, price, 'INDETERMINATE_MISSING_INPUT'))
                s = build_store_run_7x7_settlement(run_obj)
                self.assertEqual((s['run_stop_state'], s['quota_settlement_state'], s['settled_credits']), ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True)
    def test_04_batch7_sample_run_zero_credit_guest_preview_and_19_slot_dual_lang_templates(self):
        web, hdrs = self._web_client()
        guest, slot_count = Client(), 0
        for slug in WF8_SLUGS:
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
                expected_rows = min(2, len(store_wf_samples.get_slot_typed_rows(slug, slot)[1]))
                for lang in ('zh', 'en'):
                    tr = guest.get(f'/api/store/v1/catalog/{slug}/templates/{slot}.xlsx?lang={lang}')
                    self.assertEqual((tr.status_code, tr['Content-Type'], len(tr['Content-Type'])), (200, XLSX_MIME, 65), f'{slug}:{slot}:{lang}')
                    with zipfile.ZipFile(io.BytesIO(tr.content)) as zf:
                        self.assertTrue({'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'}.issubset(zf.namelist()), f'{slug}:{slot}:{lang}')
                    ct, cols, rows = _parse_xlsx(tr.content, 1000)
                    self.assertEqual((ct, cols, len(rows)), ('application/x-xlsx', req_cols, expected_rows), f'{slug}:{slot}:{lang}')
            self.assertTrue(store_wf_samples.is_verified_sample_input(slug, store_wf_samples.build_sample_quote_input(slug)), slug)
        self.assertEqual(slot_count, 19)

    @override_settings(STORE_WF_PACK_SDP01_HYBRID_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False, STORE_DATA_SUBSTRATE_MODE='sdp01_live_primary', SAGE_BRIDGE_BASE_URL=BRIDGE_URL, SAGE_BRIDGE_API_KEY=BRIDGE_KEY, SAGE_BRIDGE_HMAC_SECRET=BRIDGE_SECRET)
    def test_05_sdp01_hybrid_bridge_four_hardening_scenarios(self):
        # (1) LIVE_CHARGE=False locks provider_route='lake_cache_only' for both multi-slice bundle & single-slice requests
        seen_routes: list[tuple[str, str]] = []
        bundle_slug, single_slug = 'category-strategy-tam-planner', 'presale-advisory-routing-guard'
        b_merkle, s_merkle = 'b' * 64, 'c' * 64

        def _ok_handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST':
                body = json.loads(req.content.decode('utf-8'))
                seen_routes.append((req.url.path, str(body.get('provider_route'))))
                if 'resolve-bundle' in req.url.path:
                    return httpx.Response(200, json={'record_type': 'workflow_evidence_bundle', 'bundle_id': 'WEB-WF8-01', 'workflow_profile': 'voc_opportunity_chain', 'sample_count': 42, 'bundle_merkle_sha256': b_merkle, 'resolution_tier': 'lake_cache_hit', 'cache_disposition': 'hit', 'slice_refs': [{'dataset_version_id': 'GDS-WF8-T1', 'slice_kind': 'TrendBenchmarkSlice', 'merkle_sha256': s_merkle, 'record_count': 22}, {'dataset_version_id': 'GDS-WF8-R1', 'slice_kind': 'ReviewSlice', 'merkle_sha256': s_merkle, 'record_count': 20}]})
                return httpx.Response(200, json={'dataset_version_id': 'GDS-WF8-S1', 'slice_kind': 'ReviewSlice', 'merkle_sha256': s_merkle, 'sample_count': 36, 'source_evidence_grade': 'L3_live_single', 'resolution_tier': 'lake_cache_hit', 'cache_disposition': 'hit'})
            sk, dvid = req.url.path.split('/')[-2:]
            return httpx.Response(200, json={'dataset_version_id': dvid, 'slice_kind': sk, 'merkle_sha256': s_merkle, 'source_evidence_grade': 'L3_live_single', 'untrusted_evidence_blocks': [{'block_id': f'UEB-{dvid}', 'content_excerpt': 'Synthetic benchmark.', 'instruction_execution_allowed': False}], 'payload': {'payload_kind': sk, 'valid_sample_count': 22}})

        cli = _mock_bridge_client(_ok_handler)
        r_single = sdp01_bridge.fetch_supplementary_benchmark(single_slug, get_workflow_pack_spec(single_slug), store_wf_samples.get_canonical_sample_inputs(single_slug), client=cli)
        r_bundle = sdp01_bridge.fetch_supplementary_benchmark(bundle_slug, get_workflow_pack_spec(bundle_slug), store_wf_samples.get_canonical_sample_inputs(bundle_slug), client=cli)
        self.assertEqual([r for _, r in seen_routes], ['lake_cache_only', 'lake_cache_only'])
        self.assertEqual(sdp01_adapter._build_bundle_payload('storyboard', {'provider_route': 'upstream_actor_provider'})['provider_route'], 'lake_cache_only')
        self.assertEqual(sdp01_adapter._build_resolve_payload('content-review', {'execution_mode': 'live_controlled', 'provider_route': 'upstream_actor_provider'})['provider_route'], 'lake_cache_only')
        self.assertTrue(r_single['attached'] and r_bundle['attached'])

        # (2) Upstream HTTP 409 does NOT fall back to DR-01..05 / L2_fixture_local; cleanly degrades attached=False
        req_409: list[dict] = []
        cli_409 = _mock_bridge_client(lambda req: (req_409.append(json.loads(req.content.decode('utf-8'))), httpx.Response(409, json={'error': {'code': 'DATA_SUBSTRATE_LAKE_CACHE_MISS', 'message': 'lake miss'}}))[1])
        for s in (single_slug, bundle_slug):
            res_409 = sdp01_bridge.fetch_supplementary_benchmark(s, get_workflow_pack_spec(s), store_wf_samples.get_canonical_sample_inputs(s), client=cli_409)
            self.assertEqual((res_409['attached'], res_409['trace']['status']), (False, 'degraded_bridge_error'), s)
        self.assertEqual(len(req_409), 2)
        self.assertTrue(all(r.get('execution_mode') != 'offline' and 'offline_fixture_ref' not in r for r in req_409))
        l2_cli = _mock_bridge_client(lambda req: httpx.Response(200, json={'dataset_version_id': 'GDS-L2-01', 'slice_kind': 'ReviewSlice', 'merkle_sha256': s_merkle, 'sample_count': 30, 'source_evidence_grade': 'L2_fixture_local', 'resolution_tier': 'dr_fallback_after_lake_miss'}))
        res_l2 = sdp01_bridge.fetch_supplementary_benchmark(single_slug, get_workflow_pack_spec(single_slug), store_wf_samples.get_canonical_sample_inputs(single_slug), client=l2_cli)
        self.assertEqual((res_l2['attached'], res_l2['trace']['status']), (False, 'degraded_unqualified_benchmark'))

        # (3) Multi-slice bundle L3_live_single populates non-empty merkle_sha256 & truncates passport <= (300, 500, 400) passing Draft 2020-12
        b_spec = get_workflow_pack_spec(bundle_slug)
        b_inputs = store_wf_samples.get_canonical_sample_inputs(bundle_slug)
        res_json = wf_runner.execute_workflow_pack_payload(b_spec, b_inputs, sample_trial=True)['result_json']
        ep = res_json['evidence_passport']
        ep['data_completeness_zh'], ep['methodology_zh'], ep['abstention_boundaries_zh'] = '据' * 295, '法' * 495, '界' * 395
        trace = sdp01_bridge.apply_supplementary_benchmark(bundle_slug, b_spec, b_inputs, res_json, client=cli)
        self.assertEqual((trace['status'], trace['merkle_sha256'], trace['source_evidence_grade']), ('attached', b_merkle, 'L3_live_single'))
        self.assertTrue(len(ep['data_completeness_zh']) <= 300 and len(ep['methodology_zh']) <= 500 and len(ep['abstention_boundaries_zh']) <= 400)
        Draft202012Validator(b_spec['output_schema']).validate(res_json)
        self.assertEqual(scan_seller_payload_leaks(res_json), [])

        # (4) 'UK' auto-normalizes to 'GB' and 'EU'/'GLOBAL' rejected
        self.assertEqual(sdp01_bridge._normalize_markets(['UK', 'EU', 'GLOBAL', 'DE', 'uk']), ['GB', 'DE'])
        self.assertEqual(sdp01_bridge._normalize_markets(['EU', 'GLOBAL']), ['US'])
        scope, _ = sdp01_bridge.build_pack_operating_scope(single_slug, {'meta': {'markets': ['UK', 'EU', 'GLOBAL'], 'channels': ['Amazon UK']}}, {})
        self.assertEqual(scope['market'], ['GB'])

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_06_catalog_57_workflows_desktop_56_runnable_and_access_plan_13_keys(self):
        legacy_slugs = [s for s, _, _ in store.WORKFLOW_CATALOG]
        StoreWorkflow.objects.filter(slug__in=legacy_slugs).update(status='listed')
        self.assertTrue(_run_admit(*self._staff_args(), '--all-workflow-packs', '--confirm')['ok'])
        resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        body, raw_bytes = resp.json(), len(resp.content)
        items = body['items']
        runnable = sum(1 for it in items if it['declared_supply_state'] == 'runnable')
        gaps = sum(1 for it in items if it['declared_supply_state'] == 'explicit_gap')
        print(f'\n[wf8-catalog] items={len(items)} runnable={runnable} gap={gaps} raw_bytes={raw_bytes}')
        self.assertEqual((resp.status_code, len(items), runnable, gaps, scan_seller_payload_leaks(body)), (200, 57, 56, 1, []))
        self.assertTrue('composition_previews' not in body and raw_bytes < 105_000 and raw_bytes < 262_144, f'catalog bytes={raw_bytes}')
        d_hdrs = self._desktop_headers()
        full = Client().get('/api/desktop/store/workflows', **d_hdrs)
        full_body, full_bytes = full.json(), len(full.content)
        print(f'[wf8-desktop-workflows] items={len(full_body["items"])} bytes={full_bytes}')
        self.assertEqual((full.status_code, len(full_body['items']), sum(1 for i in full_body['items'] if i['runnable']), scan_seller_payload_leaks(full_body)), (200, 56, 56, []))
        self.assertTrue(full_bytes < 18_000, f'desktop workflows bytes={full_bytes}')
        self.assertEqual(set(i['slug'] for i in full_body['items']), set(legacy_slugs) | set(ALL_FORTY_EIGHT_PACKS))
        web, w_hdrs = self._web_client()
        issued = web.post('/api/store/v1/access-plans', json.dumps({'plan_kind': 'initial', 'operating_scope': SAMPLE_SCOPE, 'selected_slugs': ['annual-budget-rolling-forecast']}), content_type='application/json', **w_hdrs)
        self.assertEqual((issued.status_code, scan_seller_payload_leaks(issued.json())), (201, []), issued.content)
        pulled = Client().get(f"/api/desktop/store/access-plans/{issued.json()['access_plan']['plan_code']}", **d_hdrs)
        self.assertEqual(pulled.status_code, 200, pulled.content)
        pb = pulled.json()
        wire_item = pb['envelope']['payload']['items'][0]
        self.assertEqual((set(pb['envelope']['payload'].keys()), pb['envelope']['payload']['max_permission_tier'], wire_item['seat_id']), (ACCESS_PLAN_13_KEYS, 'read_only', 'AGT-041'))
        self.assertEqual([h for h in scan_seller_payload_leaks(pb) if h != ('RULE-SPECIALIST-SEAT-ID', '$.envelope.payload.items[0].seat_id')], [])
