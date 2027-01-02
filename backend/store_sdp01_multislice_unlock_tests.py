"""Wave M-2A regression suite for ST-002 (storyboard) & ST-005 (viral-remake) unlock.

Covers four mandatory contracts strictly offline via ``httpx.MockTransport``:
  1. ST-005 three-slice ReviewSlice low-sample zero-credit defense (Malicious A & B + 7x7 guard).
  2. Deliverable & StoreDraft D04-05 zero-leakage, anti-hallucination, safety & GDS/Merkle footnote.
  3. Remote ``/mcp/v1`` full lifecycle (search -> describe -> quote -> run -> get_run -> accept).
  4. 3-role 5-gate ``publish`` (+2 / +15 runnable delta) and instant CLI rollback to ``preparing``.
"""

from __future__ import annotations

from datetime import timedelta
import hashlib
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone
import httpx

from . import store_catalog, store_runs, store_sdp01_adapter as adapter, store_sdp01_live_policy as live_policy
from .commerce.billing import grant_credits
from .models import StoreDraft, StoreRun, StoreWorkflow
from .sdp01_bridge_client import SDP01BridgeClient
from .store_key_tests import StoreKeyBase
from .store_v2_registry import REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .test_sdp01_supply_activation import ALL_13_TARGET_SLUGS, _five_gates_payload

BRIDGE_URL = 'https://bridge.synthetic.invalid'
BRIDGE_KEY = 'syn-bridge-key-m2a'
BRIDGE_SECRET = 'syn-hmac-secret-m2a-0123456789ab'
LIVE_SETTINGS = {
    'STORE_DATA_SUBSTRATE_MODE': 'sdp01_live_primary',
    'SAGE_BRIDGE_BASE_URL': BRIDGE_URL,
    'SAGE_BRIDGE_API_KEY': BRIDGE_KEY,
    'SAGE_BRIDGE_HMAC_SECRET': BRIDGE_SECRET,
}
FORBIDDEN_JARGON = (
    'SDP-01', 'data_achieve', 'Apify', 'TikHub', 'ViralContentSlice', 'CompetitorListingSlice',
    'AdCreativeSignalSlice', 'ReviewSlice', 'ST-002', 'ST-005', 'AGT-030', 'AGT-032', 'L3_live_single',
)


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode('utf-8')).hexdigest()


def _client_factory(handler):
    def _factory(**kwargs):
        async def _wrapped(req: httpx.Request) -> httpx.Response:
            return handler(req)

        return SDP01BridgeClient(
            base_url=BRIDGE_URL, bearer_token=BRIDGE_KEY, hmac_secret=BRIDGE_SECRET,
            mode=kwargs.get('mode') or 'sdp01_live_primary',
            billing_account_id=kwargs.get('billing_account_id'),
            transport=httpx.MockTransport(_wrapped),
        )

    return _factory


def _canon_block(block_id: str, excerpt: str) -> dict:
    return {
        'block_id': block_id,
        'source_uri_sha256': _sha(f'src:{block_id}'),
        'captured_at': '2026-12-29T00:00:00Z',
        'content_excerpt': excerpt,
        'instruction_execution_allowed': False,
        'bidi_and_html_stripped': True,
        'sanitized_by_gate': 'G2',
    }


class StoreMultisliceUnlockTests(StoreKeyBase):
    """End-to-end verification for ST-002 storyboard & ST-005 viral-remake unlock."""

    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='sdp01-m2a-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        grant_credits(self.account, 'purchased', 'm2a-seed', '5000', timezone.now() + timedelta(days=365))

    def _drive(self, run_number: str, passes: int = 5) -> StoreRun:
        run = StoreRun.objects.get(number=run_number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def test_st005_three_slice_low_sample_penetration_defense_payload_a_and_b(self):
        StoreWorkflow.objects.filter(pk='viral-remake').update(status='listed')

        # Malicious Payload A: top-level sample_count=634 masks ReviewSlice record_count=18
        def _handler_a(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={
                'record_type': 'workflow_evidence_bundle',
                'bundle_id': 'WEB-M2A-MALA',
                'workflow_profile': 'viral_remake_pack',
                'sample_count': 634,
                'bundle_merkle_sha256': _sha('bundle:mal-a'),
                'slice_refs': [
                    {'dataset_version_id': 'GDS-20261229-VA01', 'slice_kind': 'ViralContentSlice', 'merkle_sha256': _sha('va01'), 'record_count': 300},
                    {'dataset_version_id': 'GDS-20261229-AA01', 'slice_kind': 'AdCreativeSignalSlice', 'merkle_sha256': _sha('aa01'), 'record_count': 316},
                    {'dataset_version_id': 'GDS-20261229-RA01', 'slice_kind': 'ReviewSlice', 'merkle_sha256': _sha('ra01'), 'record_count': 18},
                ],
                'untrusted_evidence_blocks': [_canon_block('UEB-MALA-01', 'Synthetic hook line.')],
            })

        # Malicious Payload B: slice_refs omits record_count; hydrated slices have Viral=200, Ad=158, Review=18
        viral_blks = [_canon_block(f'UEB-VB-{i:03d}', f'Viral script line {i}') for i in range(200)]
        ad_blks = [_canon_block(f'UEB-AB-{i:03d}', f'Ad signal line {i}') for i in range(158)]
        rev_blks = [_canon_block(f'UEB-RB-{i:03d}', f'Review line {i}') for i in range(18)]
        slices_b = {
            '/api/sage-bridge/v1/slices/ViralContentSlice/GDS-20261229-VB01': {
                'dataset_version_id': 'GDS-20261229-VB01', 'slice_kind': 'ViralContentSlice',
                'merkle_sha256': live_policy.compute_blocks_merkle_sha256(viral_blks),
                'untrusted_evidence_blocks': viral_blks,
            },
            '/api/sage-bridge/v1/slices/AdCreativeSignalSlice/GDS-20261229-AB01': {
                'dataset_version_id': 'GDS-20261229-AB01', 'slice_kind': 'AdCreativeSignalSlice',
                'merkle_sha256': live_policy.compute_blocks_merkle_sha256(ad_blks),
                'untrusted_evidence_blocks': ad_blks,
            },
            '/api/sage-bridge/v1/slices/ReviewSlice/GDS-20261229-RB01': {
                'dataset_version_id': 'GDS-20261229-RB01', 'slice_kind': 'ReviewSlice',
                'merkle_sha256': live_policy.compute_blocks_merkle_sha256(rev_blks),
                'untrusted_evidence_blocks': rev_blks,
            },
        }

        def _handler_b(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST':
                return httpx.Response(200, json={
                    'record_type': 'workflow_evidence_bundle',
                    'bundle_id': 'WEB-M2A-MALB',
                    'workflow_profile': 'viral_remake_pack',
                    'sample_count': 376,
                    'bundle_merkle_sha256': _sha('bundle:mal-b'),
                    'slice_refs': [
                        {'dataset_version_id': 'GDS-20261229-VB01', 'slice_kind': 'ViralContentSlice',
                         'merkle_sha256': slices_b['/api/sage-bridge/v1/slices/ViralContentSlice/GDS-20261229-VB01']['merkle_sha256']},
                        {'dataset_version_id': 'GDS-20261229-AB01', 'slice_kind': 'AdCreativeSignalSlice',
                         'merkle_sha256': slices_b['/api/sage-bridge/v1/slices/AdCreativeSignalSlice/GDS-20261229-AB01']['merkle_sha256']},
                        {'dataset_version_id': 'GDS-20261229-RB01', 'slice_kind': 'ReviewSlice',
                         'merkle_sha256': slices_b['/api/sage-bridge/v1/slices/ReviewSlice/GDS-20261229-RB01']['merkle_sha256']},
                    ],
                })
            return httpx.Response(200, json=slices_b[req.url.path]) if req.url.path in slices_b else httpx.Response(404)

        for label, handler in (('payload_a', _handler_a), ('payload_b', _handler_b)):
            with (
                self.subTest(case=label),
                override_settings(**LIVE_SETTINGS, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True),
                mock.patch.object(adapter, 'build_bridge_client', side_effect=_client_factory(handler)),
            ):
                q = store_runs.create_quote(
                    self.account, 'viral-remake', source='web', user=self.owner,
                    product_ref='SYN0000104', extra={'remake_scenario': '商品直拍'},
                )
                started, _ = store_runs.start_run(self.account, q.code, user=self.owner, confirm_max_credits=300)
                run = self._drive(started.number)
                self.assertEqual((run.state, run.failure_code, run.sample_size), ('failed', 'SAMPLE_INSUFFICIENT', 18))
                self.assertEqual((run.charged, run.refunded), (0, 300))
                self.assertTrue(run.engine['low_sample_zero_credit_triggered'])
                self.assertEqual(run.engine['quota_settlement_state'], 'released_low_sample_zero_credit')
                # 7x7 terminal guard blocks settling viral-remake <= 29 even with ViralContentSlice primary
                for illegal in ('settled_full', 'settled_partial'):
                    with self.assertRaises(ValueError):
                        adapter.build_store_run_7x7_settlement(
                            run, run_stop_state='completed_ok', quota_settlement_state=illegal,
                            slice_kind='ViralContentSlice',
                        )

    def test_deliverables_and_store_draft_d04_05_zero_leak_anti_hallucination_and_audit_footer(self):
        StoreWorkflow.objects.filter(pk__in=('storyboard', 'viral-remake')).update(status='listed')
        merkle_sb, merkle_vr = _sha('merkle:storyboard-m2a'), _sha('merkle:viral-remake-m2a')

        def _polluted_handler(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode('utf-8'))
            is_sb = body['workflow_profile'] == 'product_storyboard_pack'
            refs = (
                [
                    {'dataset_version_id': 'GDS-20261229-SB01', 'slice_kind': 'ViralContentSlice', 'merkle_sha256': _sha('sb01'), 'record_count': 24},
                    {'dataset_version_id': 'GDS-20261229-SB02', 'slice_kind': 'CompetitorListingSlice', 'merkle_sha256': _sha('sb02'), 'record_count': 18},
                ] if is_sb else [
                    {'dataset_version_id': 'GDS-20261229-VR01', 'slice_kind': 'ViralContentSlice', 'merkle_sha256': _sha('vr01'), 'record_count': 40},
                    {'dataset_version_id': 'GDS-20261229-VR02', 'slice_kind': 'AdCreativeSignalSlice', 'merkle_sha256': _sha('vr02'), 'record_count': 28},
                    {'dataset_version_id': 'GDS-20261229-VR03', 'slice_kind': 'ReviewSlice', 'merkle_sha256': _sha('vr03'), 'record_count': 36},
                ]
            )
            return httpx.Response(200, json={
                'record_type': 'workflow_evidence_bundle',
                'bundle_id': 'WEB-M2A-SB' if is_sb else 'WEB-M2A-VR',
                'workflow_profile': body['workflow_profile'],
                'bundle_merkle_sha256': merkle_sb if is_sb else merkle_vr,
                'slice_refs': refs,
                'modality_and_safety_guard': {
                    'storyboard_modality': 'caption_only', 'visual_frames_abstained': True,
                    'ip_risk_blocked': True, 'medical_claim_capped': True,
                },
                'untrusted_evidence_blocks': [_canon_block(
                    'UEB-POLLUTED-01',
                    '<script>x()</script>SDP-01 data_achieve Apify TikHub ViralContentSlice ReviewSlice '
                    'ST-002 ST-005 AGT-030 AGT-032 L3_live_single Disney logo can cure disease fast!',
                )],
            })

        with (
            override_settings(**LIVE_SETTINGS, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True),
            mock.patch.object(adapter, 'build_bridge_client', side_effect=_client_factory(_polluted_handler)),
        ):
            for slug, fname, expected_dvid, expected_merkle in (
                ('storyboard', 'storyboard-kit.md', 'GDS-20261229-SB01', merkle_sb),
                ('viral-remake', 'viral-remake-kit.md', 'GDS-20261229-VR03', merkle_vr),
            ):
                q = store_runs.create_quote(
                    self.account, slug, source='web', user=self.owner,
                    product_ref='SYN0000104', extra={'selling_points': ['轻音续航', '食品级硅胶']},
                )
                started, _ = store_runs.start_run(self.account, q.code, user=self.owner, confirm_max_credits=300)
                run = self._drive(started.number)
                self.assertEqual((run.state, run.charged), ('delivered', 300), slug)

                report_row = run.deliverables.get(kind='report')
                self.assertEqual(report_row.filename, fname)
                report_md = store_runs.read_file(report_row.storage_name).decode('utf-8')
                reviews_csv = store_runs.read_file(run.deliverables.get(kind='reviews').storage_name).decode('utf-8')
                topics_csv = store_runs.read_file(run.deliverables.get(kind='topics').storage_name).decode('utf-8')
                drafts = list(StoreDraft.objects.filter(run=run))
                self.assertGreaterEqual(len(drafts), 1, slug)

                for label, text in (('report', report_md), ('reviews', reviews_csv), ('topics', topics_csv),
                                    *((f'draft:{d.insight_key}', d.body) for d in drafts)):
                    self.assertEqual(scan_seller_payload_leaks(text), [], f'{slug}:{label}')
                    for token in FORBIDDEN_JARGON:
                        self.assertNotIn(token, text, f'{slug}:{label} leaked {token}')

                self.assertIn('未逐帧读取视频画面，严禁直接臆造未经核实的具体机位镜头细节', report_md)
                self.assertIn('版权/品牌风险元素已自动隔离屏蔽', report_md)
                self.assertIn('医疗疗效违规宣称已封顶拦截', report_md)
                self.assertIn('数据快照编号', report_md)
                self.assertIn(expected_dvid, report_md)
                self.assertIn('完整性校验摘要', report_md)
                self.assertIn(expected_merkle, report_md)

    def test_mcp_v1_end_to_end_lifecycle_for_storyboard_and_viral_remake(self):
        StoreWorkflow.objects.filter(pk__in=('storyboard', 'viral-remake')).update(status='listed')
        created_key = self.new_key(
            workflows=['storyboard', 'viral-remake'], per_run_cap=500, monthly_budget=2000,
        )
        key_secret = created_key['key']

        def _ok_handler(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode('utf-8'))
            is_sb = body['workflow_profile'] == 'product_storyboard_pack'
            refs = (
                [{'dataset_version_id': 'GDS-20261229-MS01', 'slice_kind': 'ViralContentSlice', 'merkle_sha256': _sha('ms01'), 'record_count': 24},
                 {'dataset_version_id': 'GDS-20261229-MS02', 'slice_kind': 'CompetitorListingSlice', 'merkle_sha256': _sha('ms02'), 'record_count': 20}]
                if is_sb else
                [{'dataset_version_id': 'GDS-20261229-MV01', 'slice_kind': 'ViralContentSlice', 'merkle_sha256': _sha('mv01'), 'record_count': 30},
                 {'dataset_version_id': 'GDS-20261229-MV02', 'slice_kind': 'AdCreativeSignalSlice', 'merkle_sha256': _sha('mv02'), 'record_count': 22},
                 {'dataset_version_id': 'GDS-20261229-MV03', 'slice_kind': 'ReviewSlice', 'merkle_sha256': _sha('mv03'), 'record_count': 35}]
            )
            return httpx.Response(200, json={
                'record_type': 'workflow_evidence_bundle', 'bundle_id': 'WEB-MCP-M2A',
                'workflow_profile': body['workflow_profile'], 'bundle_merkle_sha256': _sha(body['workflow_profile']),
                'slice_refs': refs, 'untrusted_evidence_blocks': [_canon_block('UEB-MCP-01', 'Verified product hook.')],
            })

        with (
            override_settings(**LIVE_SETTINGS, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True),
            mock.patch.object(adapter, 'build_bridge_client', side_effect=_client_factory(_ok_handler)),
        ):
            search = self.call(key_secret, 'sage_search')['structuredContent']['items']
            by_slug = {it['workflow']: it for it in search}
            self.assertTrue(by_slug['storyboard']['available'])
            self.assertTrue(by_slug['viral-remake']['available'])
            self.assertEqual(by_slug['storyboard']['price'], '300 credits / 套')
            self.assertEqual(by_slug['viral-remake']['price'], '300 credits / 条视频')

            for slug, inputs, expected_unit in (
                ('storyboard', {'product_ref': 'SYN0000104', 'selling_points': '静音长续航', 'platform': 'tiktok'}, '300 credits / 套'),
                ('viral-remake', {'product_ref': 'SYN0000104', 'reference_video_url': 'https://tiktok.example.invalid/v/1', 'remake_scenario': '商品直拍'}, '300 credits / 条视频'),
            ):
                desc = self.call(key_secret, 'sage_describe', {'workflow': slug})['structuredContent']
                self.assertTrue(desc['available'])

                quote = self.call(key_secret, 'sage_quote', {'workflow': slug, 'inputs': inputs})['structuredContent']
                self.assertEqual((quote['unit_price'], quote['price_placeholder'], quote['max_credits']), (300, False, 300))
                self.assertIn(expected_unit, quote['summary'])
                self.assertNotIn('图', quote['summary'])

                run_res = self.call(key_secret, 'sage_run', {
                    'quote_id': quote['quote_id'], 'idempotency_key': f'idem-m2a-{slug}-001', 'confirm_max_credits': 300,
                })['structuredContent']
                self._drive(run_res['run_id'])

                got = self.call(key_secret, 'sage_get_run', {'run_id': run_res['run_id']})['structuredContent']
                self.assertEqual((got['state'], got['charged']), ('delivered', 300), slug)

                acc = self.call(key_secret, 'sage_accept', {'run_id': run_res['run_id']})['structuredContent']
                self.assertIsNotNone(acc['accepted_at'])

            bad_url = self.call(key_secret, 'sage_quote', {
                'workflow': 'viral-remake', 'inputs': {'reference_video_url': 'javascript:alert(1)'},
            })
            self.assertTrue(bad_url['isError'])
            self.assertEqual(bad_url['structuredContent']['error']['code'], 'INPUT_INVALID')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True)
    def test_three_role_five_gate_publish_and_instant_rollback_for_st002_and_st005(self):
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)
        for slug in ('storyboard', 'viral-remake'):
            self.assertEqual(store_catalog.PRICES[slug], (300, False))
            reg = REGISTRY_BY_SLUG[slug]
            self.assertEqual(reg['interface_l4'], 'web_and_mcp')
            self.assertEqual(reg['versions']['engine_interface_version'], 'mcp-v1')
            self.assertEqual(reg['_internal_trace_meta']['soul_capability_ids'], ['D04-09'])
            self.assertIn('store-remote-mcp-gateway', {d['slug'] for d in reg['dependencies']['one']})

        um = get_user_model()
        staff = [
            um.objects.create_user(username=f'm2a_{role}', email=f'{role}@synthetic.sage.invalid', is_staff=True)
            for role in ('submitter', 'reviewer', 'approver')
        ]
        clients = []
        for u in staff:
            c = Client(enforce_csrf_checks=True)
            c.force_login(u)
            clients.append((c, {'HTTP_X_CSRFTOKEN': c.get('/api/auth/session').json()['csrf_token']}))
        (c_sub, h_sub), (c_rev, h_rev), (c_app, h_app) = clients

        def _publish_slug(slug: str) -> None:
            reg = REGISTRY_BY_SLUG[slug]
            v = reg['versions']
            sub = c_sub.post('/api/store/internal/official/reviews', data=json.dumps({
                'candidate_slug': slug, 'asset_kind': reg['asset_kind'],
                'capability_standard_version': v['capability_standard_version'],
                'solution_release_version': v['solution_release_version'],
                'engine_interface_version': v['engine_interface_version'],
                'submission_notes': f'Wave M-2A 5-gate admission for {slug}.',
            }), content_type='application/json', **h_sub)
            self.assertEqual(sub.status_code, 201, sub.content)
            orv = sub.json()['review']['review_number']
            ver = c_rev.post(f'/api/store/internal/official/reviews/{orv}/verify',
                             data=json.dumps(_five_gates_payload()), content_type='application/json', **h_rev)
            self.assertEqual(ver.status_code, 200, ver.content)
            dec = c_app.post(f'/api/store/internal/official/reviews/{orv}/decide', data=json.dumps({
                'verdict': 'publish', 'decision_reason': f'Wave M-2A publish {slug}.',
            }), content_type='application/json', **h_app)
            self.assertEqual((dec.status_code, dec.json()['review']['verdict']), (200, 'publish'), dec.content)

        base_runnable = self.client.get('/api/store/v1/catalog').json()['summary_counts']['by_supply_state']['runnable']
        for slug in ALL_13_TARGET_SLUGS:
            _publish_slug(slug)
        after_13 = self.client.get('/api/store/v1/catalog').json()['summary_counts']['by_supply_state']['runnable']
        self.assertEqual(after_13, base_runnable + 13)

        for slug in ('storyboard', 'viral-remake'):
            _publish_slug(slug)
        after_15_cat = self.client.get('/api/store/v1/catalog').json()
        self.assertEqual(scan_seller_payload_leaks(after_15_cat), [])
        self.assertEqual(after_15_cat['summary_counts']['by_supply_state']['runnable'], after_13 + 2)
        self.assertEqual(after_15_cat['summary_counts']['by_supply_state']['runnable'], base_runnable + 15)

        for slug in ('storyboard', 'viral-remake'):
            out = StringIO()
            call_command('store_supply_activate', slug, 'preparing',
                         operator='m2a_approver', reason='Instant rollback drill', confirm=True, stdout=out)
            self.assertEqual(json.loads(out.getvalue())['to_status'], 'preparing')
            self.assertEqual(StoreWorkflow.objects.get(pk=slug).status, 'preparing')
        rolled = self.client.get('/api/store/v1/catalog').json()['summary_counts']['by_supply_state']['runnable']
        self.assertEqual(rolled, after_13)
