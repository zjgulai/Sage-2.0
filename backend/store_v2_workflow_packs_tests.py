"""Wave WF-1B declarative workflow packs, stdlib tabular I/O, E2E runner, and batch admission tests."""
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
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from jsonschema import Draft202012Validator

from . import desktop_auth, store_runs
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import AuditEvent, BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreRun, StoreWorkflow
from .store_sdp01_adapter import build_store_run_7x7_settlement
from .store_v2_registry import REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_supply_admission import execute_supply_state_transition
from .store_v2_wave2_bundles import reset_ephemeral_test_signing_key
from .store_v2_workflow_packs import (
    ALLOWED_VIEW_BLOCKS, WORKFLOW_PACKS_DIR, clear_workflow_packs_cache, get_workflow_pack_describe,
    get_workflow_pack_input_schema, get_workflow_pack_price, get_workflow_pack_spec,
    get_workflow_wire_seat_map, is_workflow_pack_slug, load_workflow_pack_entries,
)
from .store_wf_tabular import TabularParseError, build_xlsx_workbook, escape_excel_text, sniff_and_validate_tabular_upload

CANARY_SLUG = 'monthly-settlement-reconciliation'
XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
SAMPLE_SCOPE = {
    'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['US'], 'channel': ['amazon', 'shopify'],
    'product': ['SYN0000101'], 'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none',
}
EXPECTED_PLAN_PAYLOAD_KEYS = frozenset({
    'schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'created_by_user_id',
    'issued_at', 'expires_at', 'max_permission_tier', 'operating_scope', 'operating_scope_sha256',
    'sanbao_resource_mapping', 'items',
})
EXPECTED_WIRE_ITEM_KEYS = frozenset({
    'slug', 'asset_kind', 'pinned_version', 'capability_standard_version', 'engine_interface_version',
    'dependency_tier', 'required', 'permission_tier', 'sanbao_bucket', 'required_connectors',
    'seat_id', 'artifact_delivery', 'automation_slot',
})
ORDER_COLS = ['order_id', 'batch_id', 'marketplace', 'sku_code', 'currency', 'order_date', 'gross_sales', 'marketplace_tax_withheld', 'platform_fee', 'refund_amount']
SETTLE_COLS = ['batch_id', 'marketplace', 'currency', 'settlement_date', 'trade_date_fx_rate', 'settlement_date_fx_rate', 'settled_net_foreign', 'ledger_booked_base']
POOL_COLS = ['pool_id', 'pool_name', 'allocation_driver', 'pool_amount_base']


def _run_wf_admit(*args: str) -> dict:
    out = io.StringIO()
    call_command('store_workflow_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


def _sample_orders_xlsx(*, drop_refund: bool = False) -> bytes:
    rows = [
        ['ORD-1001', 'BAT-US-01', 'Amazon US', 'SKU-ALPHA-01', 'USD', '2026-12-03', Decimal('1000.00'), Decimal('50.00'), Decimal('150.00'), Decimal('0.00')],
        ['ORD-1002', 'BAT-EU-01', 'Amazon EU', 'SKU-BETA-02', 'EUR', '2026-12-08', Decimal('800.00'), Decimal('40.00'), Decimal('120.00'), Decimal('40.00')],
        ['ORD-1003', 'BAT-TT-01', 'TikTok Shop US', 'SKU-ALPHA-01', 'USD', '2026-12-14', Decimal('500.00'), Decimal('25.00'), Decimal('75.00'), Decimal('0.00')],
        ['ORD-1004', 'BAT-SH-01', 'Shopify DTC', 'SKU-GAMMA-03', 'USD', '2026-12-26', Decimal('300.00'), Decimal('0.00'), Decimal('30.00'), Decimal('20.00')],
    ]
    return build_xlsx_workbook([('Orders', ORDER_COLS[:-1], [r[:-1] for r in rows])] if drop_refund else [('Orders', ORDER_COLS, rows)])


def _sample_settlement_xlsx() -> bytes:
    return build_xlsx_workbook([('Settlement', SETTLE_COLS, [
        ['BAT-US-01', 'Amazon US', 'USD', '2026-12-10', Decimal('1.0000'), Decimal('1.0000'), Decimal('800.00'), Decimal('800.00')],
        ['BAT-EU-01', 'Amazon EU', 'EUR', '2026-12-18', Decimal('1.1000'), Decimal('1.0500'), Decimal('600.00'), Decimal('630.00')],
        ['BAT-TT-01', 'TikTok Shop US', 'USD', '2026-12-22', Decimal('1.0000'), Decimal('1.0000'), Decimal('380.00'), Decimal('380.00')],
    ])])


def _sample_cost_pool_xlsx() -> bytes:
    return build_xlsx_workbook([('CostPools', POOL_COLS, [
        ['POOL_01', '跨境头程履约池', 'units', Decimal('100.00')],
        ['POOL_02', '多站点公共营销池', 'net_revenue', Decimal('77.77')],
    ])])


def _copy_pack(tmp_root: Path, slug: str = CANARY_SLUG) -> Path:
    dst = tmp_root / slug
    shutil.copytree(WORKFLOW_PACKS_DIR / CANARY_SLUG, dst)
    return dst


def _mutate_meta(pack_dir: Path, mutator) -> None:
    mp = pack_dir / 'meta.json'
    meta = json.loads(mp.read_text(encoding='utf-8'))
    mutator(meta)
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')


class StoreV2WorkflowPacksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a = um.objects.create_user(username='wf_sub', email='wf_sub@example.test', is_staff=True)
        cls.staff_b = um.objects.create_user(username='wf_ver', email='wf_ver@example.test', is_staff=True)
        cls.staff_c = um.objects.create_user(username='wf_dec', email='wf_dec@example.test', is_staff=True)
        cls.owner = um.objects.create_user(username='wf_owner', email='wf_owner@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='wf-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='Workflow 测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='wf-pack-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-wf', 'RS256')]
        for p in (
            mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys),
            mock.patch.dict(os.environ, {
                'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
                'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
                'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
            }),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _web_client(self) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        return web, {'HTTP_X_CSRFTOKEN': web.get('/api/auth/session').json()['csrf_token'], 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _desktop_headers(self) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'wf-owner-sub', 'client_id': CLIENT_ID,
                    'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-wf')
        return {'HTTP_AUTHORIZATION': f'Bearer {tok}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _staff_args(self) -> tuple[str, ...]:
        return ('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk))

    def _upload_wf_xlsx(self, web: Client, headers: dict[str, str], filename: str, raw: bytes) -> str:
        resp = web.post('/api/store/files', {'purpose': 'wf_table', 'file': SimpleUploadedFile(filename, raw, XLSX_MIME)}, **headers)
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()['file']['id']

    def _quote_and_start(self, web: Client, headers: dict[str, str], inputs: dict) -> str:
        q_resp = web.post('/api/store/quotes', data=json.dumps({'workflow': CANARY_SLUG, 'inputs': inputs}), content_type='application/json', **headers)
        self.assertEqual(q_resp.status_code, 201, q_resp.content)
        s_resp = web.post('/api/store/runs', data=json.dumps({'quote_id': q_resp.json()['quote']['quote_id']}), content_type='application/json', **headers)
        self.assertEqual(s_resp.status_code, 201, s_resp.content)
        return s_resp.json()['run']['run_id']

    def _fetch_signed(self, url: str):
        parts = urlsplit(url)
        return Client().get(f'{parts.path}?{parts.query}')

    def test_01_canary_lazy_loading_slug_limit_and_d45_seat_rejection(self):
        clear_workflow_packs_cache()
        self.assertIn(CANARY_SLUG, [e['slug'] for e in load_workflow_pack_entries()])
        self.assertTrue(is_workflow_pack_slug(CANARY_SLUG))
        self.assertEqual(REGISTRY_BY_SLUG[CANARY_SLUG]['versions']['engine_interface_version'], 'mcp-v1')
        self.assertEqual((get_workflow_pack_price(CANARY_SLUG), get_workflow_wire_seat_map()[CANARY_SLUG]), ((120, False), 'AGT-040'))
        self.assertTrue(get_workflow_pack_input_schema(CANARY_SLUG) and get_workflow_pack_describe(CANARY_SLUG, 'zh'))
        spec = get_workflow_pack_spec(CANARY_SLUG)
        self.assertEqual(spec['meta']['engine_interface_version'], 'mcp-v1')
        self.assertLessEqual(len(spec['slug']), 40)

        with tempfile.TemporaryDirectory() as td:
            _copy_pack(Path(td))
            self.assertEqual([e['slug'] for e in load_workflow_pack_entries(Path(td))], [CANARY_SLUG])
            self.assertIsNotNone(get_workflow_pack_spec(CANARY_SLUG, packs_dir=Path(td)))

        long_slug = 'w' * 41
        with tempfile.TemporaryDirectory() as td:
            _mutate_meta(_copy_pack(Path(td), slug=long_slug), lambda m: m.__setitem__('slug', long_slug))
            with self.assertRaisesRegex(ValueError, 'WF_PACK_SLUG_INVALID'):
                load_workflow_pack_entries(Path(td))

        for mgt_seat in ('MGT-001', 'MGT-002', 'MGT-003'):
            with self.subTest(seat_id=mgt_seat), tempfile.TemporaryDirectory() as td:
                _mutate_meta(_copy_pack(Path(td)), lambda m, s=mgt_seat: m['delivery'].__setitem__('seat_id', s))
                with self.assertRaisesRegex(ValueError, 'WF_PACK_SEAT_ID_INVALID'):
                    load_workflow_pack_entries(Path(td))

        for label, err_re, fn in (
            ('artifact_sha256', 'WF_PACK_ARTIFACT_SHA256_FORBIDDEN', lambda d: _mutate_meta(d, lambda m: m['delivery'].__setitem__('artifact_sha256', '0' * 64))),
            ('extra_dir', 'WF_PACK_EXTRA_ENTRY_FORBIDDEN', lambda d: (d / 'golden_eval').mkdir()),
            ('symlink', 'WF_PACK_SYMLINK_FORBIDDEN', lambda d: (d / 'link.json').symlink_to(d / 'meta.json')),
        ):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                fn(_copy_pack(Path(td)))
                with self.assertRaisesRegex(ValueError, err_re):
                    load_workflow_pack_entries(Path(td))

        with tempfile.TemporaryDirectory() as td:
            (_copy_pack(Path(td)) / 'workflow_ir.json').write_text('{"tampered":true}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'WF_PACK_SHA256_MISMATCH'):
                get_workflow_pack_spec(CANARY_SLUG, packs_dir=Path(td))

    def test_02_tabular_csv_xlsx_roundtrip_zipbomb_xxe_and_formula_neutralization(self):
        self.assertEqual(
            sniff_and_validate_tabular_upload('orders.csv', b'order_id,sku_code,gross_sales\nORD-1,SKU-ALPHA-01,100.50\n'),
            ('text/csv', ['order_id', 'sku_code', 'gross_sales'], [{'order_id': 'ORD-1', 'sku_code': 'SKU-ALPHA-01', 'gross_sales': '100.50'}]),
        )
        wb = build_xlsx_workbook([
            ('Orders', ['sku_code', 'note', 'amt'], [
                ['SKU-ALPHA-01', '=CMD()', Decimal('12.50')], ['SKU-BETA-02', '+1', Decimal('3.25')],
                ['SKU-GAMMA-03', '-AT', Decimal('1.00')], ['SKU-DELTA-04', '@SUM', Decimal('2.00')],
            ]),
            ('Summary', ['metric', 'value'], [['rows', 4]]),
        ])
        with zipfile.ZipFile(io.BytesIO(wb), 'r') as zf:
            self.assertTrue({'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'} <= set(zf.namelist()))
        ct_x, cols_x, rows_x = sniff_and_validate_tabular_upload('multi.xlsx', wb)
        self.assertEqual((ct_x, cols_x, [r['note'] for r in rows_x]), ('application/x-xlsx', ['sku_code', 'note', 'amt'], ["'=CMD()", "'+1", "'-AT", "'@SUM"]))
        self.assertEqual([escape_excel_text(p) for p in ('=CMD()', '+1', '-AT', '@SUM')], ["'=CMD()", "'+1", "'-AT", "'@SUM"])

        for label, fname, payload_bytes, expected_code in (
            ('zip_bomb', 'bomb.xlsx', b'A' * (26 * 1024 * 1024), 'ZIP_BOMB_BLOCKED'),
            ('xxe_dtd', 'xxe.xlsx', b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><worksheet/>', 'XXE_DTD_BLOCKED'),
        ):
            with self.subTest(case=label):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr('xl/worksheets/sheet1.xml', payload_bytes)
                with self.assertRaises(TabularParseError) as ctx:
                    sniff_and_validate_tabular_upload(fname, buf.getvalue())
                self.assertEqual(ctx.exception.code, expected_code)

        probe_asin = 'B' + '0' + '9X123456'
        with self.assertRaises(TabularParseError) as asin_ctx:
            sniff_and_validate_tabular_upload('bad.csv', f'sku\n{probe_asin}\n'.encode('utf-8'))
        self.assertEqual(asin_ctx.exception.code, 'REAL_ASIN_BLOCKED')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_03_e2e_authenticated_xlsx_run_closure_deliverables_and_zero_leaks(self):
        self.assertTrue(_run_wf_admit(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf-e2e-500', '500', timezone.now() + timedelta(days=30))
        web, headers = self._web_client()
        run_num = self._quote_and_start(web, headers, {
            'base_currency': 'USD', 'settlement_period': '2026-12', 'fx_basis': 'trade_date_weighted',
            'variance_materiality_threshold': '0.0050',
            'orders_table': {'file_id': self._upload_wf_xlsx(web, headers, 'orders.xlsx', _sample_orders_xlsx())},
            'settlement_table': {'file_id': self._upload_wf_xlsx(web, headers, 'settlement.xlsx', _sample_settlement_xlsx())},
            'cost_pool_table': {'file_id': self._upload_wf_xlsx(web, headers, 'cost_pools.xlsx', _sample_cost_pool_xlsx())},
        })
        run_obj = StoreRun.objects.get(number=run_num)
        if run_obj.state not in store_runs.TERMINAL:
            store_runs.advance(run_obj.pk, force=True)

        run_data = web.get(f'/api/store/runs/{run_num}', **headers).json()['run']
        self.assertEqual((run_data['state'], run_data['charged'], run_data['billable_units']), ('delivered', 120, 1))
        self.assertEqual(scan_seller_payload_leaks(run_data), [])
        by_kind = {d['kind']: d for d in run_data['deliverables']}
        self.assertEqual(set(by_kind.keys()), {'workbook', 'report', 'result_json', 'ui_blocks'})

        res_json = self._fetch_signed(by_kind['result_json']['url']).json()
        Draft202012Validator(get_workflow_pack_spec(CANARY_SLUG)['output_schema']).validate(res_json)
        kpis = res_json['deterministic_outputs']['kpis']
        self.assertEqual((kpis['reconciliation_closure_delta'], kpis['waterfall_closure_delta']), ('0.00', '0.00'))
        self.assertEqual(scan_seller_payload_leaks(res_json), [])

        ui_json = self._fetch_signed(by_kind['ui_blocks']['url']).json()
        self.assertEqual((ui_json['schema_version'], ui_json['external_write_authorized']), ('sage.deliverable_view.v1', False))
        self.assertEqual(({b['block_type'] for b in ui_json['blocks']}, scan_seller_payload_leaks(ui_json)), (ALLOWED_VIEW_BLOCKS, []))

        wb_resp = self._fetch_signed(by_kind['workbook']['url'])
        self.assertEqual((wb_resp.status_code, wb_resp['Content-Type'], len(wb_resp['Content-Type'])), (200, XLSX_MIME, 65))
        ct_back, cols_back, rows_back = sniff_and_validate_tabular_upload('workbook.xlsx', wb_resp.content)
        self.assertTrue(ct_back == 'application/x-xlsx' and cols_back and rows_back)
        rep_resp = self._fetch_signed(by_kind['report']['url'])
        self.assertEqual((rep_resp.status_code, scan_seller_payload_leaks(rep_resp.content.decode('utf-8'))), (200, []))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_04_missing_required_column_triggers_zero_credit_abstention(self):
        self.assertTrue(_run_wf_admit(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')['ok'])
        grant_credits(self.account, 'purchased', 'wf-miss-300', '300', timezone.now() + timedelta(days=30))
        web, headers = self._web_client()
        run_num = self._quote_and_start(web, headers, {
            'base_currency': 'USD', 'settlement_period': '2026-12', 'fx_basis': 'trade_date_weighted',
            'variance_materiality_threshold': '0.0050',
            'orders_table': {'file_id': self._upload_wf_xlsx(web, headers, 'orders_missing.xlsx', _sample_orders_xlsx(drop_refund=True))},
            'settlement_table': {'file_id': self._upload_wf_xlsx(web, headers, 'settlement.xlsx', _sample_settlement_xlsx())},
        })
        run_obj = StoreRun.objects.get(number=run_num)
        det = web.get(f'/api/store/runs/{run_num}', **headers).json()['run']
        self.assertEqual((run_obj.failure_code, run_obj.engine['billable_count'], run_obj.charged), ('INDETERMINATE_MISSING_INPUT', 0, 0))
        self.assertEqual((det['unfrozen_credits'], run_obj.reserved, det['deliverable_view']['data']['verdict']), (120, 120, 'INDETERMINATE_MISSING_INPUT'))
        settlement = build_store_run_7x7_settlement(run_obj)
        self.assertEqual((settlement['run_stop_state'], settlement['quota_settlement_state'], settlement['settled_credits']),
                         ('aborted_quality_gate', 'released_zero_credit', 0))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_05_catalog_size_detail_schema_and_desktop_access_plan_wire_contract(self):
        self.assertTrue(_run_wf_admit(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')['ok'])
        cat_resp = Client().get('/api/store/v1/catalog?asset_type=workflow')
        self.assertEqual(cat_resp.status_code, 200)
        self.assertLess(len(cat_resp.content), 250_000)
        cat_body = cat_resp.json()
        wf_map = {item['slug']: item for item in cat_body['items']}
        self.assertEqual((scan_seller_payload_leaks(cat_body), CANARY_SLUG in wf_map, 'input_schema' in wf_map[CANARY_SLUG]), ([], True, False))

        det_resp = Client().get(f'/api/store/v1/catalog/{CANARY_SLUG}')
        det_body = det_resp.json()
        self.assertEqual((det_resp.status_code, scan_seller_payload_leaks(det_body)), (200, []))
        self.assertIn('orders_table', det_body['item']['input_schema']['properties'])

        web, headers = self._web_client()
        plan_resp = web.post('/api/store/v1/access-plans', data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [CANARY_SLUG]}),
                             content_type='application/json', **headers)
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        pull = Client().get(f"/api/desktop/store/access-plans/{plan_resp.json()['access_plan']['plan_code']}", **self._desktop_headers())
        self.assertEqual(pull.status_code, 200, pull.content)
        payload = pull.json()['envelope']['payload']
        self.assertEqual(set(payload.keys()), EXPECTED_PLAN_PAYLOAD_KEYS)
        wire_item = payload['items'][0]
        self.assertTrue(set(wire_item.keys()) <= EXPECTED_WIRE_ITEM_KEYS)
        self.assertEqual((wire_item['engine_interface_version'], wire_item['seat_id']), ('mcp-v1', 'AGT-040'))
        self.assertEqual(wire_item['artifact_delivery'], {'delivery_mode': 'remote_managed_run', 'signature_alg': 'none_remote_ref', 'requires_host_restart': False})
        self.assertNotIn('artifact_sha256', wire_item['artifact_delivery'])

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_06_batch_admit_dry_run_idempotent_confirm_and_rollback_lock(self):
        counts = lambda: (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(),
                          CompetencyEvidenceRecord.objects.count(), StoreWorkflow.objects.count(), AuditEvent.objects.count())
        before = counts()
        dry = _run_wf_admit(*self._staff_args(), '--all-workflow-packs', '--dry-run')
        self.assertEqual((dry['dry_run'], dry['ok'], dry['counts']['would_publish'], counts()), (True, True, len(load_workflow_pack_entries()), before))

        pub = _run_wf_admit(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')
        self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published']), (True, False, 1))
        after_pub = counts()[:3]
        self.assertEqual((after_pub, StoreWorkflow.objects.get(pk=CANARY_SLUG).status), ((before[0] + 1, before[1] + 1, before[2] + 2), 'listed'))

        rerun = _run_wf_admit(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published'], rerun['counts'].get('published', 0), counts()[:3]), (True, 1, 0, after_pub))

        self.assertTrue(execute_supply_state_transition(CANARY_SLUG, 'preparing', operator='ops', reason='Emergency rollback drill', confirm=True)['changed'])
        out_rb = io.StringIO()
        with self.assertRaises(CommandError) as rb_ctx:
            call_command('store_workflow_batch_admit', *self._staff_args(), '--slugs', CANARY_SLUG, '--confirm', stdout=out_rb)
        self.assertIn('WITHDRAWN_ROLLBACK_LOCKED', str(rb_ctx.exception))
        rb_json = json.loads(out_rb.getvalue())
        self.assertEqual((rb_json['ok'], rb_json['results'][0]['status']), (False, 'blocked_withdrawn_rollback'))
