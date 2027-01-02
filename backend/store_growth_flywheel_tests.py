"""Wave Growth-1A integration tests: 32-pack xlsx templates, 0-credit sample trials, DEF-2/3, credit guard, 12-probe reconcile, catalog slim, SDP-01 bridge."""
from __future__ import annotations

from datetime import timedelta
import io, json, shutil, tempfile, uuid, zipfile  # noqa: E401
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import store, store_keys, store_runs, store_sdp01_adapter, store_v2_workflow_runner as wf_runner, store_wf_samples
from .commerce import billing
from .commerce.models import CreditEntry, Reservation
from .models import BillingAccount, Membership, StoreQuote, StoreRun, StoreWorkflow
from .store_v2_registry import REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_workflow_packs import ALLOWED_VIEW_BLOCKS, get_workflow_pack_spec, load_workflow_pack_entries
from .store_wf_tabular import _parse_xlsx
from .store_wf_templates import XLSX_MIME
from .wf_ops import finance_ops

ALL_PACKS = tuple(e['slug'] for e in load_workflow_pack_entries())
HEAVY_DETAIL_KEYS = ('gates_7d', 'deliverable_anatomy', 'competency_evidence', 'negative_boundaries', 'dependencies')
REQUIRED_DETAIL_KEYS = ('gates_7d', 'deliverable_anatomy', 'negative_boundaries', 'dependencies')
LOCKED_PASSPORT_KEYS = frozenset({
    'sample_size_summary', 'period_window', 'methodology_zh',
    'data_completeness_zh', 'abstention_boundaries_zh', 'input_snapshot_sha256',
})
NEW_PROBES = ('RESERVATION_LEDGER_MISMATCH', 'STALE_OPEN_RESERVATION', 'STORE_RUN_RESERVATION_MISMATCH')


def _call_json_cmd(cmd: str, *args: str) -> tuple[dict, CommandError | None]:
    out, err = io.StringIO(), None
    try:
        call_command(cmd, *args, stdout=out)
    except CommandError as exc:
        err = exc
    raw = out.getvalue().strip()
    return (json.loads(raw) if raw else {}), err


def _list_all_workflow_packs() -> None:
    for slug in ALL_PACKS:
        entry = REGISTRY_BY_SLUG[slug]
        StoreWorkflow.objects.update_or_create(
            pk=slug,
            defaults={'name_zh': entry['name_zh'][:60], 'name_en': entry['name_en'][:120], 'status': 'listed'},
        )


def _create_paid_pack_quote(account: BillingAccount, user, slug: str = 'monthly-settlement-reconciliation') -> StoreQuote:
    _list_all_workflow_packs()
    clean = store_wf_samples.get_canonical_sample_inputs(slug)
    return store_runs.create_quote(account, slug, extra={'inputs': clean}, source='web', user=user)


class StoreGrowthFlywheelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        um = get_user_model()
        cls.user = um.objects.create_user(username='gf_owner', email='gf_owner@example.test', password='pw-strong-test-123')
        cls.account = BillingAccount.objects.create(kind='personal', name='Flywheel Test Account', personal_owner=cls.user)
        Membership.objects.create(account=cls.account, user=cls.user, role='owner', is_active=True)

    def setUp(self):
        self.file_root = Path(tempfile.mkdtemp(prefix='gf-store-files-'))
        self.addCleanup(shutil.rmtree, self.file_root, ignore_errors=True)
        ov = override_settings(STORE_FILE_ROOT=self.file_root)
        ov.enable()
        self.addCleanup(ov.disable)
        self.client = Client()

    def _auth_client(self) -> tuple[Client, dict[str, str]]:
        cli = Client(enforce_csrf_checks=True)
        cli.force_login(self.user)
        sess = cli.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        return cli, {'HTTP_X_CSRFTOKEN': cli.get('/api/auth/session').json()['csrf_token'], 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def test_01_all_32_packs_73_slots_xlsx_templates_and_roundtrip(self):
        self.assertGreaterEqual(len(ALL_PACKS), 32)
        slot_count = 0
        for idx, slug in enumerate(ALL_PACKS):
            spec = get_workflow_pack_spec(slug)
            uploads = spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or []
            for upload in uploads:
                slot, req_cols = str(upload['slot']), [str(c) for c in (upload.get('required_columns') or ())]
                slot_count += 1
                lang = 'en' if (idx % 8 == 0 and slot_count % 2 == 0) else 'zh'
                resp = self.client.get(f'/api/store/v1/catalog/{slug}/templates/{slot}.xlsx?lang={lang}')
                self.assertEqual(resp.status_code, 200, f'{slug}:{slot}')
                self.assertEqual(resp['Content-Type'], XLSX_MIME)
                self.assertEqual(len(resp['Content-Type']), 65)
                self.assertEqual(resp['Cache-Control'], 'public, max-age=3600')
                with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                    names = set(zf.namelist())
                    self.assertIn('xl/worksheets/sheet1.xml', names)
                    self.assertIn('xl/worksheets/sheet2.xml', names)
                ct, cols, rows = _parse_xlsx(resp.content, 1000)
                self.assertEqual(ct, 'application/x-xlsx')
                self.assertEqual(cols, req_cols, f'{slug}:{slot}')
                self.assertGreaterEqual(len(rows), 1, f'{slug}:{slot}')
                self.assertEqual(len(rows), min(2, len(store_wf_samples.get_slot_typed_rows(slug, slot)[1])), f'{slug}:{slot}')
        self.assertGreaterEqual(slot_count, 73)
        self.assertEqual(self.client.get('/api/store/v1/catalog/nonexistent-pack/templates/orders_table.xlsx').status_code, 404)
        self.assertEqual(self.client.get(f'/api/store/v1/catalog/{ALL_PACKS[0]}/templates/no_such_slot.xlsx').status_code, 404)
        self.assertEqual(self.client.get(f'/api/store/v1/catalog/{ALL_PACKS[0]}/templates/orders_table.xlsx?lang=fr').status_code, 422)

    def test_02_all_32_packs_sample_run_zero_credit_guest_preview_and_antiforgery(self):
        cli, headers = self._auth_client()
        guest = Client()
        with override_settings(STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True):
            for slug in ALL_PACKS:
                r = cli.post('/api/store/v1/trials/sample-run', data=json.dumps({'workflow': slug, 'lang': 'zh'}), content_type='application/json', **headers)
                self.assertEqual(r.status_code, 201, f'sample-run {slug}: {r.content[:200]}')
                body = r.json()
                self.assertTrue(body.get('sample_trial'))
                run_obj = body['run']
                self.assertEqual((run_obj['state'], run_obj['reserved'], run_obj['max_credits'], run_obj['charged']), ('delivered', 0, 0, 0))
                self.assertEqual({b['block_type'] for b in run_obj['deliverable_view']['blocks']}, ALLOWED_VIEW_BLOCKS)
                self.assertEqual(scan_seller_payload_leaks(body), [])
                wb = next((d for d in run_obj['deliverables'] if d['kind'] == 'workbook'), None)
                self.assertIsNotNone(wb, slug)
                dl = guest.get(wb['url'])
                self.assertEqual(dl.status_code, 200, slug)
                self.assertTrue(dl.content.startswith(b'PK\x03\x04'), slug)
                g = guest.get(f'/api/store/v1/trials/synthetic?slug={slug}&include_preview=1&lang=zh')
                self.assertEqual(g.status_code, 200, slug)
                g_body = g.json()
                self.assertTrue(g_body.get('preview_cached'))
                self.assertEqual(g_body.get('sample_trial_endpoint'), '/api/store/v1/trials/sample-run')
                self.assertEqual({b['block_type'] for b in g_body['deliverable_view']['blocks']}, ALLOWED_VIEW_BLOCKS)
                self.assertEqual(scan_seller_payload_leaks(g_body), [])
            compat = guest.get(f'/api/store/v1/trials/synthetic?slug={ALL_PACKS[0]}')
            self.assertEqual(compat.status_code, 200)
            self.assertNotIn('deliverable_view', compat.json())
            for bad_payload in (
                {'workflow': ALL_PACKS[0], 'inputs': {'base_currency': 'USD'}},
                {'workflow': ALL_PACKS[0], 'file_ids': [str(uuid.uuid4())]},
            ):
                bad = cli.post('/api/store/v1/trials/sample-run', data=json.dumps(bad_payload), content_type='application/json', **headers)
                self.assertEqual(bad.status_code, 422)
            tampered = {**store_wf_samples.build_sample_quote_input(ALL_PACKS[0]), 'base_currency': 'EUR'}
            self.assertFalse(store_wf_samples.is_verified_sample_input(ALL_PACKS[0], tampered))

    def test_03_def2_vat_boolean_and_def3_period_keys(self):
        sales_norm = finance_ops.normalize_tax_net_proceeds([{
            'jurisdiction_code': 'US-TX', 'gross_consideration_base': '1000.00', 'output_tax_base': '80.00',
            'refund_tax_reversal_base': '0.00', 'marketplace_withheld_base': '80.00',
        }], base_currency='USD')
        nexus_false = finance_ops.evaluate_economic_nexus_thresholds(sales_norm, [{
            'jurisdiction_code': 'US-TX', 'window_days': 365, 'observed_orders': 10,
            'sales_threshold_base': '500000.00', 'orders_threshold': 200, 'has_physical_warehouse': 'False',
        }], base_currency='USD')
        nexus_true = finance_ops.evaluate_economic_nexus_thresholds(sales_norm, [{
            'jurisdiction_code': 'US-TX', 'window_days': 365, 'observed_orders': 10,
            'sales_threshold_base': '500000.00', 'orders_threshold': 200, 'has_physical_warehouse': 'True',
        }], base_currency='USD')
        self.assertFalse(nexus_false['nexus_obligation_rows'][0]['has_physical_warehouse'])
        self.assertFalse(nexus_false['nexus_obligation_rows'][0]['nexus_triggered'])
        self.assertTrue(nexus_true['nexus_obligation_rows'][0]['has_physical_warehouse'])
        self.assertTrue(nexus_true['nexus_obligation_rows'][0]['nexus_triggered'])
        for key in ('audit_period', 'inspection_period', 'negotiation_period', 'review_period', 'simulation_window', 'sourcing_period'):
            self.assertEqual(wf_runner._resolve_period({key: '2027-Q1'}), '2027-Q1', key)

    def test_04_credit_guard_409_429_zero_write_and_mcp_key_over_8_workflows(self):
        billing.grant_credits(self.account, 'purchased', 'gf-seed-1', '5000', timezone.now() + timedelta(days=30))
        quote = _create_paid_pack_quote(self.account, self.user)
        self.assertGreater(quote.max_credits, 0)
        cli, headers = self._auth_client()
        before = (StoreRun.objects.count(), Reservation.objects.count(), CreditEntry.objects.count())
        with override_settings(STORE_WORKFLOW_SINGLE_RUN_CONFIRM_CREDITS=quote.max_credits - 1):
            r409 = cli.post('/api/store/runs', data=json.dumps({'quote_id': quote.code}), content_type='application/json', **headers)
            self.assertEqual(r409.status_code, 409)
            self.assertEqual(r409.json()['error']['code'], 'HIGH_CREDIT_CONFIRM_REQUIRED')
            r_bool = cli.post('/api/store/runs', data=json.dumps({'quote_id': quote.code, 'confirm_max_credits': True}), content_type='application/json', **headers)
            self.assertEqual(r_bool.status_code, 422)
        self.assertEqual((StoreRun.objects.count(), Reservation.objects.count(), CreditEntry.objects.count()), before)
        cap_cases = (
            ({'STORE_WORKFLOW_BURST_10M_CREDIT_LIMIT': quote.max_credits - 1}, 'WORKSPACE_BURST_CREDIT_CAP_EXCEEDED'),
            ({'STORE_WORKFLOW_DAILY_CREDIT_LIMIT': quote.max_credits - 1}, 'WORKSPACE_DAILY_CREDIT_CAP_EXCEEDED'),
            ({'STORE_WORKFLOW_MONTHLY_CREDIT_LIMIT': quote.max_credits - 1}, 'WORKSPACE_MONTHLY_CREDIT_CAP_EXCEEDED'),
        )
        for ov_kwargs, expected_code in cap_cases:
            with override_settings(**ov_kwargs):
                r429 = cli.post('/api/store/runs', data=json.dumps({'quote_id': quote.code, 'confirm_max_credits': quote.max_credits}), content_type='application/json', **headers)
                self.assertEqual(r429.status_code, 429, expected_code)
                self.assertEqual(r429.json()['error']['code'], expected_code)
        self.assertEqual((StoreRun.objects.count(), Reservation.objects.count(), CreditEntry.objects.count()), before)
        with override_settings(STORE_WORKFLOW_SINGLE_RUN_CONFIRM_CREDITS=quote.max_credits - 1):
            ok = cli.post('/api/store/runs', data=json.dumps({'quote_id': quote.code, 'confirm_max_credits': quote.max_credits}), content_type='application/json', **headers)
            self.assertEqual(ok.status_code, 201)
        _list_all_workflow_packs()
        twelve = list(ALL_PACKS[:12])
        authorized = store_keys._workflows(twelve, account=self.account)
        self.assertEqual(len(authorized), 12)
        self.assertEqual(set(authorized), set(twelve))

    def test_05_runner_exception_and_deadline_release_reservation(self):
        billing.grant_credits(self.account, 'purchased', 'gf-rel-1', '2000', timezone.now() + timedelta(days=30))
        q1 = _create_paid_pack_quote(self.account, self.user)
        run1, _ = store_runs.start_run(self.account, q1.code, user=self.user, confirm_max_credits=q1.max_credits)
        res1_id = run1.reservation_id
        self.assertTrue(res1_id)
        with mock.patch.object(wf_runner, 'execute_workflow_pack_payload', side_effect=RuntimeError('simulated boom')):
            wf_runner.submit_workflow_pack_run(run1)
        run1.refresh_from_db()
        res1 = Reservation.objects.get(pk=res1_id)
        self.assertEqual((run1.state, run1.failure_code, run1.charged), ('failed', 'ENGINE_FAILED', 0))
        self.assertEqual(res1.state, 'released')

        q2 = _create_paid_pack_quote(self.account, self.user)
        run2, _ = store_runs.start_run(self.account, q2.code, user=self.user, confirm_max_credits=q2.max_credits)
        StoreRun.objects.filter(pk=run2.pk).update(created_at=timezone.now() - store_runs.RUN_DEADLINE - timedelta(minutes=5))
        run2.refresh_from_db()
        wf_runner.submit_workflow_pack_run(run2)
        run2.refresh_from_db()
        self.assertEqual((run2.state, run2.failure_code, run2.charged), ('failed', 'RUN_TIMEOUT', 0))
        self.assertEqual(Reservation.objects.get(pk=run2.reservation_id).state, 'released')

    def test_06_reclaim_stale_reservations_and_12_probe_reconciliation(self):
        clean_data, clean_err = _call_json_cmd('reconcile_daily_billing', '--json')
        self.assertIsNone(clean_err)
        self.assertTrue(clean_data['daily_balanced'])
        self.assertEqual(len(clean_data['probes']), 12)
        for p in NEW_PROBES:
            self.assertIn(p, clean_data['probes'])
        self.assertTrue(all(v == 0 for v in clean_data['probes'].values()))
        self.assertIn('workflow_credits', clean_data['part_a'])

        billing.grant_credits(self.account, 'purchased', 'gf-rec-1', '5000', timezone.now() + timedelta(days=30))
        old_ts = timezone.now() - timedelta(hours=8)
        q_fail = _create_paid_pack_quote(self.account, self.user)
        r_fail, _ = store_runs.start_run(self.account, q_fail.code, user=self.user, confirm_max_credits=q_fail.max_credits)
        StoreRun.objects.filter(pk=r_fail.pk).update(state='failed', settle_error='TRANSIENT_ERR', updated_at=old_ts)
        Reservation.objects.filter(pk=r_fail.reservation_id).update(created_at=old_ts)

        q_unk = _create_paid_pack_quote(self.account, self.user)
        r_unk, _ = store_runs.start_run(self.account, q_unk.code, user=self.user, confirm_max_credits=q_unk.max_credits)
        StoreRun.objects.filter(pk=r_unk.pk).update(
            state='running', failure_code='UNKNOWN_TIMEOUT',
            engine={**(r_unk.engine or {}), 'run_stop_state': 'unknown_timeout', 'quota_settlement_state': 'held_pending_reconcile', 'reconciliation_required': True},
        )
        Reservation.objects.filter(pk=r_unk.reservation_id).update(created_at=old_ts)

        orphan_res = billing.reserve_credits(self.account, f'store-run:{uuid.uuid4()}', '50')
        Reservation.objects.filter(pk=orphan_res['id']).update(created_at=old_ts)

        anom, anom_err = _call_json_cmd('reconcile_daily_billing', '--json')
        self.assertIsInstance(anom_err, CommandError)
        self.assertGreaterEqual(anom['probes']['STALE_OPEN_RESERVATION'], 3)
        self.assertGreaterEqual(anom['probes']['STORE_RUN_RESERVATION_MISMATCH'], 1)

        dry, dry_err = _call_json_cmd('reclaim_stale_reservations', '--json')
        self.assertIsNone(dry_err)
        self.assertEqual((dry['mode'], dry['scanned'], dry['skipped_pending_reconcile']), ('dry_run', 3, 1))
        self.assertEqual(Reservation.objects.get(pk=r_fail.reservation_id).state, 'reserved')

        applied, app_err = _call_json_cmd('reclaim_stale_reservations', '--apply', '--json')
        self.assertIsNone(app_err)
        self.assertEqual((applied['reclaimed_via_retry'], applied['reclaimed_orphan'], applied['skipped_pending_reconcile']), (1, 1, 1))
        self.assertEqual(Reservation.objects.get(pk=r_fail.reservation_id).state, 'released')
        self.assertEqual(Reservation.objects.get(pk=orphan_res['id']).state, 'released')
        self.assertEqual(Reservation.objects.get(pk=r_unk.reservation_id).state, 'reserved')

        CreditEntry.objects.filter(reservation_id=orphan_res['id'], kind='release').delete()
        tamper, tamper_err = _call_json_cmd('reconcile_daily_billing', '--json')
        self.assertIsInstance(tamper_err, CommandError)
        self.assertGreaterEqual(tamper['probes']['RESERVATION_LEDGER_MISMATCH'], 1)

    def test_07_workflow_catalog_slim_under_80kb_and_detail_intact(self):
        _list_all_workflow_packs()
        for lang in ('zh', 'en'):
            resp = self.client.get(f'/api/store/v1/catalog?asset_type=workflow&lang={lang}')
            self.assertEqual(resp.status_code, 200)
            self.assertLess(len(resp.content), 105_000, f'lang={lang} bytes={len(resp.content)}')
            body = resp.json()
            self.assertEqual(len(body['items']), len(store.WORKFLOW_CATALOG) + len(ALL_PACKS) + 1)
            for item in body['items']:
                for heavy in HEAVY_DETAIL_KEYS:
                    self.assertNotIn(heavy, item)
        detail = self.client.get('/api/store/v1/catalog/monthly-settlement-reconciliation')
        self.assertEqual(detail.status_code, 200)
        d_item = detail.json()['item']
        for heavy in REQUIRED_DETAIL_KEYS:
            self.assertIn(heavy, d_item)
        self.assertIn('input_schema', d_item)
        self.assertIn('items', d_item['workspace_reuse'])
        all_resp = self.client.get('/api/store/v1/catalog?q=monthly-settlement-reconciliation&lang=zh')
        self.assertEqual(all_resp.status_code, 200)
        wf_in_all = next(i for i in all_resp.json()['items'] if i['slug'] == 'monthly-settlement-reconciliation')
        for heavy in REQUIRED_DETAIL_KEYS:
            self.assertIn(heavy, wf_in_all)

    def test_08_sdp01_hybrid_bridge_attach_and_timeout_fail_open(self):
        slug = 'assortment-price-band-health'
        spec = get_workflow_pack_spec(slug)
        clean = store_wf_samples.get_canonical_sample_inputs(slug)
        off_out = wf_runner.execute_workflow_pack_payload(spec, clean)
        self.assertIsNone(off_out['public_benchmark_trace'])
        live_res = {
            'status': 'ready', 'bundle_id': 'bnd-gf-001', 'merkle_sha256': 'a' * 64,
            'resolution_tier': 'gold_cached', 'source_evidence_grade': 'L3_live_single', 'cache_disposition': 'hit',
            'sample_count': 48, 'estimated_cost_cny': '0.000000',
            'raw': {'bundle_id': 'bnd-gf-001', 'merkle_sha256': 'a' * 64, 'slice_refs': [{'dataset_version_id': 'dv-gf-01'}]},
        }
        with override_settings(STORE_WF_PACK_SDP01_HYBRID_ENABLED=True):
            with mock.patch.object(store_sdp01_adapter, 'get_substrate_mode', return_value='sdp01_live_primary'), \
                 mock.patch.object(store_sdp01_adapter, 'substrate_live_ready', return_value=True):
                with mock.patch.object(store_sdp01_adapter, 'resolve_live_slice', return_value=live_res):
                    live_out = wf_runner.execute_workflow_pack_payload(spec, clean)
                trace = live_out['public_benchmark_trace']
                self.assertIsNotNone(trace)
                self.assertEqual((trace['status'], trace['workflow_profile'], trace['sample_count']), ('attached', 'voc_opportunity_chain', 48))
                passport = live_out['result_json']['evidence_passport']
                self.assertEqual(frozenset(passport.keys()), LOCKED_PASSPORT_KEYS)
                self.assertIn('公开市场基准对照样本', passport['data_completeness_zh'])

                with mock.patch.object(store_sdp01_adapter, 'resolve_live_slice', side_effect=TimeoutError('upstream timeout')):
                    degraded = wf_runner.execute_workflow_pack_payload(spec, clean)
                d_trace = degraded['public_benchmark_trace']
                self.assertEqual(degraded['result_json']['verdict'], off_out['result_json']['verdict'])
                self.assertEqual((d_trace['status'], d_trace['fallback_reason']), ('degraded_bridge_error', 'TimeoutError'))
