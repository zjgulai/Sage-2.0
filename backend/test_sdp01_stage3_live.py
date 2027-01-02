"""Stage 3 live-primary SDP-01 Store verification suite (offline via MockTransport).

Covers default ``live_controlled`` + ``lake_cache_only`` routing, K5-K8 tiered
``max_staleness_hours`` defaults and 3-tier precedence overrides, shared sanitized
catalog (``product="*"``) L3 scope/Merkle verification + tampering checks, single-shot
409 ``DATA_SUBSTRATE_LAKE_CACHE_MISS`` DR fallback (single & bundle + opt-out), and
explicit ``DR-06`` low-sample zero-credit release under Stage 3.
"""

from __future__ import annotations

import copy, hashlib, json, shutil, tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

import httpx
from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from . import store_runs, store_sdp01_adapter as adapter, store_sdp01_live_policy as live_policy
from .commerce.billing import grant_credits
from .models import StoreRun, StoreWorkflow
from .sdp01_bridge_client import SDP01BridgeClient
from .store_key_tests import StoreKeyBase

BRIDGE_URL = 'https://bridge.synthetic.invalid'
BRIDGE_KEY = 'syn-bridge-key-001'
BRIDGE_SECRET = 'syn-hmac-secret-0123456789abcdef'
LIVE_SETTINGS = {
    'STORE_DATA_SUBSTRATE_MODE': 'sdp01_live_primary',
    'SAGE_BRIDGE_BASE_URL': BRIDGE_URL,
    'SAGE_BRIDGE_API_KEY': BRIDGE_KEY,
    'SAGE_BRIDGE_HMAC_SECRET': BRIDGE_SECRET,
}
SYN_SCOPE = {
    'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['DE'],
    'channel': ['amazon', 'shopify'], 'product': ['SYN0000104'],
    'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none',
}
SHARED_SCOPE = {
    'schema_version': '1.0', 'brand': ['sage_catalog'], 'market': ['US'],
    'channel': ['amazon'], 'product': '*',
    'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': '*',
}
MISS_409 = {
    'code': 'DATA_SUBSTRATE_LAKE_CACHE_MISS',
    'detail': 'Lake cache missed and provider_route is lake_cache_only.',
}


def _sha256_hex(label: str) -> str:
    return hashlib.sha256(label.encode('utf-8')).hexdigest()


def _canonical_blocks(block_id: str, excerpt: str) -> list[dict]:
    return [{
        'block_id': block_id,
        'source_uri_sha256': _sha256_hex(f'source:{block_id}'),
        'captured_at': '2026-12-28T00:00:00Z',
        'content_excerpt': excerpt,
        'instruction_execution_allowed': False,
        'bidi_and_html_stripped': True,
        'sanitized_by_gate': 'G2',
    }]


def _canonical_slice(
    dataset_version_id: str, slice_kind: str, *, scope: dict, blocks: list[dict],
    evidence_grade: str, isolation_level: str, merkle_sha256: str | None = None,
) -> dict:
    return {
        'dataset_version_id': dataset_version_id, 'slice_kind': slice_kind,
        'operating_scope': copy.deepcopy(scope),
        'operating_scope_sha256': live_policy.canonical_sha256(scope),
        'provenance_passport': {'source_evidence_grade': evidence_grade},
        'scope_isolation': {'isolation_level': isolation_level},
        'untrusted_evidence_blocks': copy.deepcopy(blocks),
        'merkle_sha256': merkle_sha256 or live_policy.compute_blocks_merkle_sha256(blocks),
    }


def _resolve_hit(dataset_version_id: str, slice_kind: str, sample_count: int, merkle_sha256: str) -> dict:
    return {
        'record_type': 'resolve_or_collect_sync_hit', 'http_status': 200,
        'dataset_version_id': dataset_version_id, 'slice_kind': slice_kind,
        'merkle_sha256': merkle_sha256, 'sample_count': sample_count,
        'cache_disposition': 'fresh_lake_hit',
    }


def _bundle_hit(profile: str, slice_refs: list[dict]) -> dict:
    return {
        'record_type': 'workflow_evidence_bundle',
        'bundle_id': f'WEB-SYN-{profile[:8].upper()}',
        'workflow_profile': profile,
        'bundle_merkle_sha256': _sha256_hex(f'bundle:{profile}'),
        'slice_refs': slice_refs,
    }


def _make_client_factory(handler, *, mode: str = 'sdp01_live_primary'):
    def _factory(**kwargs):
        async def _wrapped(request: httpx.Request) -> httpx.Response:
            return handler(request)

        return SDP01BridgeClient(
            base_url=BRIDGE_URL, bearer_token=BRIDGE_KEY, hmac_secret=BRIDGE_SECRET,
            mode=kwargs.get('mode') or mode, billing_account_id=kwargs.get('billing_account_id'),
            transport=httpx.MockTransport(_wrapped),
            on_shadow_receipt=kwargs.get('on_shadow_receipt'),
            fallback_provider=kwargs.get('fallback_provider'), time_fn=kwargs.get('time_fn'),
        )

    return _factory


class SDP01Stage3LivePrimaryTests(StoreKeyBase):
    """Stage 3 live-primary routing, L3 shared catalog integrity, and DR fallback."""

    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='sdp01-s3-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        for slug in ('user-sentiment-analysis', 'voc-opportunity-insight', 'content-review'):
            StoreWorkflow.objects.filter(pk=slug).update(status='listed')
        grant_credits(self.account, 'purchased', 'sdp01-s3-seed', '3000', timezone.now() + timedelta(days=365))

    def _drive(self, run_number: str, passes: int = 5) -> StoreRun:
        run = StoreRun.objects.get(number=run_number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def test_stage3_and_shadow_default_live_controlled_lake_cache_only(self):
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)
        for mode in ('sdp01_live_primary', 'sdp01_shadow_verify'):
            sent: dict[str, list[dict]] = {'resolve': [], 'bundle': []}

            def _handler(req: httpx.Request, bucket: dict[str, list[dict]] = sent) -> httpx.Response:
                if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/workflows/resolve-bundle':
                    body = json.loads(req.content.decode('utf-8'))
                    bucket['bundle'].append(body)
                    refs = [
                        {'dataset_version_id': 'GDS-20261228-B1', 'slice_kind': 'ReviewSlice',
                         'merkle_sha256': _sha256_hex('b1'), 'record_count': 32, 'cache_disposition': 'fresh_lake_hit'},
                        {'dataset_version_id': 'GDS-20261228-B2', 'slice_kind': 'TrendBenchmarkSlice',
                         'merkle_sha256': _sha256_hex('b2'), 'record_count': 16, 'cache_disposition': 'fresh_lake_hit'},
                    ]
                    return httpx.Response(200, json=_bundle_hit(body['workflow_profile'], refs))
                if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                    body = json.loads(req.content.decode('utf-8'))
                    bucket['resolve'].append(body)
                    return httpx.Response(200, json=_resolve_hit('GDS-20261228-S3DEF', body['slice_kind'], 32, _sha256_hex('s3def')))
                return httpx.Response(404)

            with self.subTest(mode=mode), override_settings(**{**LIVE_SETTINGS, 'STORE_DATA_SUBSTRATE_MODE': mode}):
                rp = adapter._build_resolve_payload('user-sentiment-analysis', {})
                self.assertEqual((rp['execution_mode'], rp['provider_route']), ('live_controlled', 'lake_cache_only'))
                self.assertNotIn('offline_fixture_ref', rp)

                adapter.resolve_live_slice(
                    'user-sentiment-analysis', {'product_ref': 'SYN0000104'},
                    client=_make_client_factory(_handler)(),
                )
                self.assertEqual((sent['resolve'][-1]['execution_mode'], sent['resolve'][-1]['provider_route']), ('live_controlled', 'lake_cache_only'))
                self.assertNotIn('offline_fixture_ref', sent['resolve'][-1])

                s_sent: list[dict] = []
                s_client = _make_client_factory(
                    lambda req, cap=s_sent: (
                        cap.append(json.loads(req.content.decode('utf-8'))),
                        httpx.Response(200, json=_resolve_hit('GDS-20261228-SHD1', 'CompetitorListingSlice', 12, _sha256_hex('shd1'))),
                    )[1],
                    mode='sdp01_shadow_verify',
                )()
                adapter.run_shadow_probe(
                    'resolve',
                    {'slice_kind': 'CompetitorListingSlice', 'operating_scope': SYN_SCOPE,
                     'operating_scope_sha256': live_policy.canonical_sha256(SYN_SCOPE)},
                    slug='content-review', client=s_client,
                )
                self.assertEqual((s_sent[0]['execution_mode'], s_sent[0]['provider_route']), ('live_controlled', 'lake_cache_only'))
                self.assertNotIn('offline_fixture_ref', s_sent[0])

                self.assertEqual(adapter._build_bundle_payload('voc-opportunity-insight', {})['execution_mode'], 'live_controlled')
                adapter.execute_live_workflow(
                    'voc-opportunity-insight', None, {'product_ref': 'SYN0000104'},
                    client=_make_client_factory(_handler)(),
                )
                self.assertEqual(sent['bundle'][-1]['execution_mode'], 'live_controlled')

                with override_settings(SAGE_BRIDGE_DEFAULT_PROVIDER_ROUTE='upstream_actor_provider'):
                    locked_p = adapter._build_resolve_payload('user-sentiment-analysis', {})
                    self.assertEqual((locked_p['execution_mode'], locked_p['provider_route']), ('live_controlled', 'lake_cache_only'))
                    self.assertNotIn('offline_fixture_ref', locked_p)

    def test_shared_sanitized_catalog_l3_slice_scope_and_merkle_verification(self):
        dvid = 'GDS-20261228-GL3LIVE01'
        blocks = _canonical_blocks('UEB-GL3-01', '<b>Clean</b>\u202e catalog review excerpt.')
        merkle = live_policy.compute_blocks_merkle_sha256(blocks)
        slc_doc = _canonical_slice(
            dvid, 'ReviewSlice', scope=SHARED_SCOPE, blocks=blocks,
            evidence_grade='L3_live_single', isolation_level='L3', merkle_sha256=merkle,
        )

        def _ok_handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                return httpx.Response(200, json=_resolve_hit(dvid, 'ReviewSlice', 36, merkle))
            if req.method == 'GET' and req.url.path == f'/api/sage-bridge/v1/slices/ReviewSlice/{dvid}':
                return httpx.Response(200, json=slc_doc)
            return httpx.Response(404)

        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_ok_handler)):
            q = store_runs.create_quote(
                self.account, 'user-sentiment-analysis', source='web', user=self.owner,
                product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90,
            )
            started, _ = store_runs.start_run(self.account, q.code, user=self.owner)
            run = self._drive(started.number)

        self.assertEqual((run.state, run.charged, run.sample_size), ('delivered', 200, 36))
        self.assertEqual(run.engine['source_evidence_grade'], 'L3_live_single')
        self.assertEqual(run.engine['resolution_tier'], 'tier2_shared_catalog_hit')
        self.assertEqual(run.engine['dataset_version_id'], dvid)
        report = store_runs.read_file(run.deliverables.get(kind='report').storage_name).decode('utf-8')
        self.assertIn('Clean', report)
        self.assertNotIn('<b>', report)
        self.assertNotIn('\u202e', report)

        # Negative tampering checks: mutated content_excerpt and mutated operating_scope
        bad_merkle_slc = copy.deepcopy(slc_doc)
        bad_merkle_slc['untrusted_evidence_blocks'][0]['content_excerpt'] = 'Tampered excerpt.'
        bad_scope_slc = copy.deepcopy(slc_doc)
        bad_scope_slc['operating_scope']['market'] = ['DE']
        for tampered, expected_code in (
            (bad_merkle_slc, 'SLICE_MERKLE_MISMATCH'),
            (bad_scope_slc, 'SLICE_SCOPE_HASH_MISMATCH'),
        ):
            with self.subTest(expected=expected_code), override_settings(**LIVE_SETTINGS):
                t_client = _make_client_factory(lambda req, doc=tampered: (
                    httpx.Response(200, json=_resolve_hit(dvid, 'ReviewSlice', 36, merkle))
                    if req.method == 'POST' else httpx.Response(200, json=doc)
                ))()
                with self.assertRaises(adapter.AdapterError) as exc_t:
                    adapter.resolve_live_slice('user-sentiment-analysis', {'product_ref': 'SYN0000104'}, client=t_client)
                self.assertEqual(exc_t.exception.code, expected_code)

    def test_409_lake_cache_miss_graceful_dr_fallback_single_and_bundle(self):
        dr_blocks = _canonical_blocks('UEB-DRFB-01', 'Synthetic DR fallback review.')
        dr_merkle = live_policy.compute_blocks_merkle_sha256(dr_blocks)
        dr_slc = _canonical_slice(
            'GDS-20261228-DRFB01', 'ReviewSlice', scope=SHARED_SCOPE, blocks=dr_blocks,
            evidence_grade='L2_fixture_local', isolation_level='L2', merkle_sha256=dr_merkle,
        )
        trend_blocks = _canonical_blocks('UEB-DRFB-02', 'Synthetic DR trend fallback.')
        trend_merkle = live_policy.compute_blocks_merkle_sha256(trend_blocks)
        trend_slc = _canonical_slice(
            'GDS-20261228-DRFB02', 'TrendBenchmarkSlice', scope=SHARED_SCOPE, blocks=trend_blocks,
            evidence_grade='L2_fixture_local', isolation_level='L2', merkle_sha256=trend_merkle,
        )
        slices = {
            '/api/sage-bridge/v1/slices/ReviewSlice/GDS-20261228-DRFB01': dr_slc,
            '/api/sage-bridge/v1/slices/TrendBenchmarkSlice/GDS-20261228-DRFB02': trend_slc,
        }

        single_reqs: list[dict] = []

        def _single_handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                single_reqs.append(json.loads(req.content.decode('utf-8')))
                if len(single_reqs) == 1:
                    return httpx.Response(409, json=MISS_409)
                return httpx.Response(200, json=_resolve_hit('GDS-20261228-DRFB01', 'ReviewSlice', 32, dr_merkle))
            return httpx.Response(200, json=slices[req.url.path]) if req.url.path in slices else httpx.Response(404)

        with override_settings(**LIVE_SETTINGS):
            res_s = adapter.execute_live_workflow(
                'user-sentiment-analysis', None, {'product_ref': 'SYN0000104'},
                client=_make_client_factory(_single_handler)(),
            )
        self.assertEqual(len(single_reqs), 2)
        self.assertEqual((single_reqs[0]['execution_mode'], single_reqs[0]['provider_route']), ('live_controlled', 'lake_cache_only'))
        self.assertEqual((single_reqs[1]['execution_mode'], single_reqs[1]['offline_fixture_ref']['fixture_id']), ('offline', 'DR-01'))
        self.assertNotEqual(single_reqs[0]['request_id'], single_reqs[1]['request_id'])
        self.assertTrue(single_reqs[1]['idempotency_key'].endswith(':dr-fb'))
        self.assertEqual((res_s['status'], res_s['resolution_tier'], res_s['source_evidence_grade']), ('succeeded', 'dr_fallback_after_lake_miss', 'L2_fixture_local'))

        bundle_reqs: list[dict] = []

        def _bundle_handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/workflows/resolve-bundle':
                body = json.loads(req.content.decode('utf-8'))
                bundle_reqs.append(body)
                if len(bundle_reqs) == 1:
                    return httpx.Response(409, json=MISS_409)
                refs = [
                    {'dataset_version_id': 'GDS-20261228-DRFB01', 'slice_kind': 'ReviewSlice', 'merkle_sha256': dr_merkle, 'record_count': 32},
                    {'dataset_version_id': 'GDS-20261228-DRFB02', 'slice_kind': 'TrendBenchmarkSlice', 'merkle_sha256': trend_merkle, 'record_count': 16},
                ]
                return httpx.Response(200, json=_bundle_hit(body['workflow_profile'], refs))
            return httpx.Response(200, json=slices[req.url.path]) if req.url.path in slices else httpx.Response(404)

        with override_settings(**LIVE_SETTINGS):
            res_b = adapter.execute_live_workflow(
                'voc-opportunity-insight', None, {'product_ref': 'SYN0000104'},
                client=_make_client_factory(_bundle_handler)(),
            )
        self.assertEqual([r['execution_mode'] for r in bundle_reqs], ['live_controlled', 'offline'])
        self.assertEqual((res_b['status'], res_b['resolution_tier'], res_b['source_evidence_grade']), ('succeeded', 'dr_fallback_after_lake_miss', 'L2_fixture_local'))

        opt_out_reqs: list[httpx.Request] = []
        with override_settings(**LIVE_SETTINGS):
            opt_client = _make_client_factory(lambda req: (opt_out_reqs.append(req), httpx.Response(409, json=MISS_409))[1])()
            with self.assertRaises(adapter.AdapterError) as exc_opt:
                adapter.execute_live_workflow(
                    'user-sentiment-analysis', None,
                    {'product_ref': 'SYN0000104', 'allow_lake_miss_fallback': False},
                    client=opt_client,
                )
        self.assertEqual(len(opt_out_reqs), 1)
        self.assertEqual((exc_opt.exception.code, exc_opt.exception.status_code), ('DATA_SUBSTRATE_LAKE_CACHE_MISS', 409))

    def test_explicit_dr06_in_stage3_still_zero_credit_releases_low_sample(self):
        dvid = 'GDS-20261228-DR06LOW18'
        blocks = _canonical_blocks('UEB-DR06-01', 'Synthetic low-sample DR-06 review.')
        merkle = live_policy.compute_blocks_merkle_sha256(blocks)
        slc_doc = _canonical_slice(
            dvid, 'ReviewSlice', scope=SHARED_SCOPE, blocks=blocks,
            evidence_grade='L2_fixture_local', isolation_level='L2', merkle_sha256=merkle,
        )
        submit_reqs: list[dict] = []

        def _handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                submit_reqs.append(json.loads(req.content.decode('utf-8')))
                return httpx.Response(200, json=_resolve_hit(dvid, 'ReviewSlice', 18, merkle))
            if req.method == 'GET' and req.url.path == f'/api/sage-bridge/v1/slices/ReviewSlice/{dvid}':
                return httpx.Response(200, json=slc_doc)
            return httpx.Response(404)

        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_handler)):
            q = store_runs.create_quote(
                self.account, 'user-sentiment-analysis', source='web', user=self.owner,
                product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90,
                extra={'fixture_id': 'DR-06'},
            )
            submit_reqs.clear()
            started, _ = store_runs.start_run(self.account, q.code, user=self.owner)
            run = self._drive(started.number)

        self.assertEqual(len(submit_reqs), 1)
        self.assertEqual((submit_reqs[0]['execution_mode'], submit_reqs[0]['offline_fixture_ref']['fixture_id'], submit_reqs[0]['min_sample_count']), ('offline', 'DR-06', 1))
        self.assertEqual((run.state, run.failure_code, run.sample_size), ('failed', 'SAMPLE_INSUFFICIENT', 18))
        self.assertEqual((run.charged, run.refunded), (0, run.reserved))
        self.assertEqual(run.engine['quota_settlement_state'], 'released_low_sample_zero_credit')
        self.assertEqual(run.engine['source_evidence_grade'], 'L2_fixture_local')

    def test_tiered_max_staleness_hours_defaults_and_three_tier_precedence(self):
        bundle_9_keys = {
            'workflow_profile', 'tenant_id', 'billing_account_id',
            'operating_scope', 'operating_scope_sha256', 'quoted_credits',
            'max_budget_cny', 'max_staleness_hours', 'execution_mode', 'provider_route',
        }
        self.assertEqual(live_policy.MAX_STALENESS_HOURS_CEILING, 2160)
        self.assertEqual(
            live_policy.SLICE_DEFAULT_MAX_STALENESS_HOURS,
            {
                'ReviewSlice': 168, 'ViralContentSlice': 168, 'AdCreativeSignalSlice': 168,
                'CompetitorListingSlice': 720, 'TrendBenchmarkSlice': 720,
            },
        )

        # (1) ST-001 (content-review) -> 720; ST-002..ST-008 -> 168 (strictest-link min)
        with override_settings(SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS=''):
            self.assertEqual(live_policy.resolve_max_staleness_hours(None, adapter.WORKFLOW_BUNDLE_SLICES['content-review']), 720)
            self.assertEqual(live_policy.resolve_max_staleness_hours(None, ('TrendBenchmarkSlice',)), 720)
            self.assertEqual(live_policy.resolve_max_staleness_hours(None, None), 168)
            self.assertEqual(live_policy.resolve_max_staleness_hours(None, ()), 168)

            st001_rp = adapter._build_resolve_payload('content-review', {})
            self.assertEqual((st001_rp['max_staleness_hours'], st001_rp['idempotency_window_hours']), (720, 24))
            self.assertEqual(adapter._build_bundle_payload('content-review', {})['max_staleness_hours'], 720)

            st002_to_008 = (
                'storyboard', 'data-collect', 'user-sentiment-analysis',
                'viral-remake', 'voc-nps-estimation', 'voc-opportunity-insight', 'ad-diagnosis',
            )
            for slug in st002_to_008:
                with self.subTest(slug=slug):
                    slices = adapter.WORKFLOW_BUNDLE_SLICES[slug]
                    self.assertEqual(live_policy.resolve_max_staleness_hours(None, slices), 168)
                    if len(slices) == 1:
                        rp = adapter._build_resolve_payload(slug, {})
                        self.assertEqual((rp['max_staleness_hours'], rp['idempotency_window_hours']), (168, 24))
                    else:
                        bp = adapter._build_bundle_payload(slug, {})
                        self.assertEqual(set(bp.keys()), bundle_9_keys)
                        self.assertEqual(bp['max_staleness_hours'], 168)

        # (2) SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS ("336" and int 336) globally overrides single & bundle
        for env_val in ('336', ' 336 ', 336):
            with self.subTest(env_val=env_val), override_settings(SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS=env_val):
                self.assertEqual(adapter._build_resolve_payload('content-review', {})['max_staleness_hours'], 336)
                self.assertEqual(adapter._build_resolve_payload('user-sentiment-analysis', {})['max_staleness_hours'], 336)
                bp_sb = adapter._build_bundle_payload('storyboard', {})
                bp_voc = adapter._build_bundle_payload('voc-opportunity-insight', {})
                self.assertEqual((bp_sb['max_staleness_hours'], bp_voc['max_staleness_hours']), (336, 336))
                self.assertEqual(set(bp_sb.keys()), bundle_9_keys)

        # (3) Explicit caller max_staleness_hours=48 overrides SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS="336"
        with override_settings(SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS='336'):
            for explicit, expected in ((48, 48), ('48', 48), (1, 1), (2160, 2160)):
                with self.subTest(explicit=explicit):
                    self.assertEqual(
                        adapter._build_resolve_payload('content-review', {'max_staleness_hours': explicit})['max_staleness_hours'],
                        expected,
                    )
                    self.assertEqual(
                        adapter._build_bundle_payload('storyboard', {'max_staleness_hours': explicit})['max_staleness_hours'],
                        expected,
                    )

        # (4) Invalid/empty/bool/out-of-range values in caller raw or settings env safely fall back to 720 / 168
        invalid_values = ('', '   ', 'abc', True, False, 0, -1, 2161, 9999, '0', '-1', '2161', '9999')
        with override_settings(SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS=''):
            for bad in invalid_values:
                with self.subTest(caller_bad=bad):
                    self.assertEqual(
                        adapter._build_resolve_payload('content-review', {'max_staleness_hours': bad})['max_staleness_hours'],
                        720,
                    )
                    self.assertEqual(
                        adapter._build_resolve_payload('user-sentiment-analysis', {'max_staleness_hours': bad})['max_staleness_hours'],
                        168,
                    )
                    self.assertEqual(
                        adapter._build_bundle_payload('storyboard', {'max_staleness_hours': bad})['max_staleness_hours'],
                        168,
                    )
        for bad in invalid_values:
            with self.subTest(env_bad=bad), override_settings(SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS=bad):
                self.assertEqual(adapter._build_resolve_payload('content-review', {})['max_staleness_hours'], 720)
                self.assertEqual(adapter._build_resolve_payload('user-sentiment-analysis', {})['max_staleness_hours'], 168)
                self.assertEqual(adapter._build_bundle_payload('voc-opportunity-insight', {})['max_staleness_hours'], 168)
                self.assertEqual(
                    adapter._build_resolve_payload('content-review', {'max_staleness_hours': bad})['max_staleness_hours'],
                    720,
                )
