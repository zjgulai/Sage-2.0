"""Wave BT-2A automated verification suite for SDP-01 Store transfusion.

Covers four groups strictly offline via ``httpx.MockTransport`` and synthetic IDs:
  1. ``SDP01BridgeClient`` 3-mode routing, HMAC-SHA256 300s skew check, and 202 async polling.
  2. All 6 active Store workflows + ST-002/ST-005 guarded multi-slice bundles +
     UntrustedEvidenceBlock sanitization + Epoch 1.4 defaults + ST-009 double-layer 422.
  3. StoreRun low-sample (<=29 zero-credit, <=7 statistical abstention, month_spent isolation),
     unknown_timeout -> held_pending_reconcile (409 RECONCILIATION_PENDING), and full 7x7 matrix.
  4. All 7 cleanroom supply packs: Catalog redaction/perspective, pre-admission 409,
     3-staff 5-gate admission, AccessPlan (5 connectors + 2 knowledge), and Desktop Bearer
     Ed25519 artifact pull with zero in-band trust fields.
"""

from __future__ import annotations

import copy
from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from unittest import mock
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
import httpx

from . import (
    desktop_auth,
    store_catalog,
    store_review,
    store_runs,
    store_sdp01_adapter as adapter,
    store_sentiment,
    store_v13_executors,
    store_v2_wave2_bundles,
)
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import BillingAccount, ExecutionLedger, ExternalIdentity, Membership, StoreRun, StoreWorkflow
from .sdp01_bridge_client import SDP01BridgeClient, SDP01BridgeClientError, resolve_substrate_mode
from .sdp01_supply_packs import SDP01_SUPPLY_ROSTER_INTERNAL
from .store_key_tests import StoreKeyBase
from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks
from .store_v2_trial_remote import build_d08_08_stop_release_audit
from .store_v2_wave2_admission_tests import _publish_via_three_staff
from .store_v2_wave2_bundles import canonical_json_bytes, reset_ephemeral_test_signing_key, verify_sagepack_bundle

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
    'schema_version': '1.0',
    'brand': ['lute_home_demo'],
    'market': ['DE'],
    'channel': ['amazon', 'shopify'],
    'product': ['SYN0000104'],
    'period': {'mode': 'rolling_days', 'days': 30},
    'campaign': 'none',
}
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
SANITIZATION_RULES_PATH = (
    Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
    / 'sage-d04-05-seller-sanitization-v1.json'
)
ALL_7_PACK_SLUGS: tuple[str, ...] = tuple(SDP01_SUPPLY_ROSTER_INTERNAL.keys())
CONNECTOR_5_SLUGS: tuple[str, ...] = tuple(
    s for s, r in SDP01_SUPPLY_ROSTER_INTERNAL.items() if r['asset_kind'] == 'tool_service'
)
KNOWLEDGE_2_SLUGS: tuple[str, ...] = tuple(
    s for s, r in SDP01_SUPPLY_ROSTER_INTERNAL.items() if r['asset_kind'] == 'knowledge_base'
)
FORBIDDEN_TRUST_FIELDS = ('pinnedPublicKeyPem', 'publicKeyPem', 'trustSelfSigned')


def _sha256_hex(label: str) -> str:
    return hashlib.sha256(label.encode('utf-8')).hexdigest()


def _bridge_resolve_ok(slice_kind: str = 'ReviewSlice', sample_count: int = 32, *, extra: dict | None = None) -> dict:
    body = {
        'record_type': 'resolve_or_collect_sync_hit',
        'http_status': 200,
        'dataset_version_id': f'GDS-SYN-{slice_kind[:3].upper()}-{sample_count}',
        'slice_kind': slice_kind,
        'merkle_sha256': _sha256_hex(f'{slice_kind}:{sample_count}'),
        'sample_count': sample_count,
        'cache_disposition': 'fresh_lake_hit',
        'untrusted_evidence_blocks': [
            {
                'block_id': 'UEB-SYN-01',
                'summary_text': 'Synthetic review evidence for SKU-SYNTH-01.',
                'instruction_execution_allowed': False,
            }
        ],
    }
    if extra:
        body.update(extra)
    return body


def _bridge_bundle_ok(profile: str, slice_kinds: tuple[str, ...], *, count: int = 32, extra: dict | None = None) -> dict:
    refs = [
        {
            'dataset_version_id': f'GDS-SYN-{idx:02d}',
            'slice_kind': sk,
            'merkle_sha256': _sha256_hex(f'{profile}:{sk}:{count}'),
            'record_count': count if sk == 'ReviewSlice' else max(16, count // 2),
        }
        for idx, sk in enumerate(slice_kinds, start=1)
    ]
    body = {
        'record_type': 'workflow_evidence_bundle',
        'bundle_id': f'WEB-SYN-{profile[:8].upper()}',
        'workflow_profile': profile,
        'bundle_merkle_sha256': _sha256_hex(f'bundle:{profile}:{count}'),
        'slice_refs': refs,
        'untrusted_evidence_blocks': [
            {
                'block_id': 'UEB-BND-01',
                'summary_text': 'Synthetic bundle excerpt for SKU-SYNTH-01.',
                'instruction_execution_allowed': False,
            }
        ],
    }
    if extra:
        body.update(extra)
    return body


def _make_client_factory(handler, *, mode: str = 'sdp01_live_primary', capture: list[httpx.Request] | None = None):
    def _factory(**kwargs):
        async def _wrapped(request: httpx.Request) -> httpx.Response:
            if capture is not None:
                capture.append(request)
            return handler(request)

        return SDP01BridgeClient(
            base_url=BRIDGE_URL,
            bearer_token=BRIDGE_KEY,
            hmac_secret=BRIDGE_SECRET,
            mode=kwargs.get('mode') or mode,
            billing_account_id=kwargs.get('billing_account_id'),
            transport=httpx.MockTransport(_wrapped),
            on_shadow_receipt=kwargs.get('on_shadow_receipt'),
            fallback_provider=kwargs.get('fallback_provider'),
            time_fn=kwargs.get('time_fn'),
        )

    return _factory


class SDP01BridgeClientAndRoutingTests(StoreKeyBase):
    """Group 1: 3-mode routing, shadow fail-open, HMAC 300s/305s, and 202 async polling."""

    def test_fixture_fallback_zero_http_and_unknown_mode_fails_closed(self):
        self.assertEqual(resolve_substrate_mode('invalid-mode-value'), 'fixture_fallback')
        calls: list[httpx.Request] = []
        client = _make_client_factory(lambda req: httpx.Response(500), mode='fixture_fallback', capture=calls)()
        res = adapter.run_bridge_coro(client.resolve({'slice_kind': 'ReviewSlice'}))
        self.assertEqual(calls, [])
        self.assertEqual(res['cache_disposition'], 'fresh_lake_hit')
        self.assertEqual(res['sample_count'], 32)
        bundle = adapter.run_bridge_coro(client.resolve_workflow_bundle({'workflow_profile': 'product_storyboard_pack'}))
        self.assertEqual(calls, [])
        self.assertEqual([r['slice_kind'] for r in bundle['slice_refs']], ['ViralContentSlice', 'CompetitorListingSlice'])
        self.assertTrue(bundle['modality_and_safety_guard']['visual_frames_abstained'])

    def test_shadow_verify_fail_open_on_timeout_500_401_and_records_receipt(self):
        StoreWorkflow.objects.filter(pk='data-collect').update(status='listed')
        quote = store_runs.create_quote(
            self.account, 'data-collect', source='web', user=self.owner,
            extra={'platform': 'TikTok', 'query': 'pump', 'max_records': 10},
        )
        run = StoreRun.objects.create(
            number='RSYNSHAD1', account=self.account, workflow=quote.workflow, quote=quote,
            source='web', started_by=self.owner, units=1, unit_price=20, reserved=0,
            retain_until=timezone.now() + timedelta(days=30),
            engine={'input': quote.input_json},
        )

        def _timeout_handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout('synthetic timeout', request=req)

        cases = (
            ('timeout', _timeout_handler, 'BRIDGE_TIMEOUT', None),
            ('http_500', lambda req: httpx.Response(500, json={'code': 'UPSTREAM_500', 'detail': f'leak {BRIDGE_KEY}'}), 'UPSTREAM_500', 500),
            ('http_401', lambda req: httpx.Response(401, json={'code': 'UNAUTHORIZED', 'detail': 'bad token'}), 'UNAUTHORIZED', 401),
            ('http_200', lambda req: httpx.Response(200, json=_bridge_resolve_ok('ReviewSlice', 36)), None, 200),
        )
        for label, handler, expected_err, expected_status in cases:
            with self.subTest(case=label), override_settings(STORE_DATA_SUBSTRATE_MODE='sdp01_shadow_verify'):
                client = _make_client_factory(handler, mode='sdp01_shadow_verify')()
                receipt = adapter.run_shadow_probe(
                    'resolve', {'slice_kind': 'ReviewSlice'}, run=run, slug='data-collect', client=client,
                )
                self.assertIsNotNone(receipt)
                self.assertEqual(receipt.mode, 'sdp01_shadow_verify')
                self.assertEqual(receipt.http_status, expected_status)
                self.assertEqual(receipt.error_code, expected_err)
                self.assertEqual(receipt.fail_open_triggered, expected_err is not None)
                if label == 'http_500':
                    self.assertNotIn(BRIDGE_KEY, receipt.error_detail or '')
                    self.assertIn('<redacted>', receipt.error_detail or '')
                if label == 'http_200':
                    self.assertTrue(receipt.ok)
                    self.assertEqual(receipt.merkle_sha256, _sha256_hex('ReviewSlice:36'))
                    self.assertEqual(receipt.artifact_id, 'GDS-SYN-REV-36')

        rows = list(ExecutionLedger.objects.filter(run=run, provider='sdp01-shadow').order_by('id'))
        self.assertEqual(len(rows), 4)
        self.assertEqual([r.detail['fail_open_triggered'] for r in rows], [True, True, True, False])

    def test_live_primary_hmac_300s_accept_305s_reject_and_202_async_poll(self):
        fixed_now = 1798365600
        seen: list[httpx.Request] = []

        def _handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                return httpx.Response(202, json={
                    'record_type': 'resolve_or_collect_async_accepted',
                    'http_status': 202,
                    'run_id': 'run-syn-202',
                    'job_state': 'queued',
                    'poll_after_seconds': 5,
                })
            if req.method == 'GET' and req.url.path == '/api/sage-bridge/v1/runs/run-syn-202':
                return httpx.Response(200, json={
                    'run_id': 'run-syn-202',
                    'slice_kind': 'ReviewSlice',
                    'run_status': 'completed',
                    'records_count': 34,
                    'dataset_version_id': 'GDS-SYN-POLL-34',
                    'merkle_sha256': _sha256_hex('poll:34'),
                })
            return httpx.Response(404)

        client = _make_client_factory(_handler, mode='sdp01_live_primary', capture=seen)(time_fn=lambda: float(fixed_now))
        with override_settings(**LIVE_SETTINGS):
            res = adapter.resolve_live_slice('user-sentiment-analysis', {'product_ref': 'SYN0000104'}, client=client)
            self.assertEqual(res['status'], 'accepted')
            self.assertEqual(res['job_id'], 'sdp01-run-syn-202')
            polled = adapter.poll_bridge_job(res['job_id'], slug='user-sentiment-analysis', client=client)

        self.assertEqual(polled['status'], 'succeeded')
        self.assertEqual(polled['valid_sample_count'], 34)
        self.assertEqual(polled['quota_settlement_state'], 'settled_full')

        post_req = seen[0]
        self.assertEqual(post_req.headers['Authorization'], f'Bearer {BRIDGE_KEY}')
        ts = post_req.headers['X-Sage-Bridge-Timestamp']
        sig = post_req.headers['X-Sage-Bridge-Signature']
        self.assertTrue(sig.startswith('sha256='))
        self.assertEqual(adapter.verify_bridge_hmac_signature(post_req.content, ts, sig, secret=BRIDGE_SECRET, now=fixed_now), (True, 'ok'))
        self.assertEqual(adapter.verify_bridge_hmac_signature(post_req.content, ts, sig, secret=BRIDGE_SECRET, now=fixed_now + 300), (True, 'ok'))
        self.assertEqual(
            adapter.verify_bridge_hmac_signature(post_req.content, ts, sig, secret=BRIDGE_SECRET, now=fixed_now + 305),
            (False, 'DATA_SUBSTRATE_SIGNATURE_EXPIRED'),
        )
        self.assertEqual(
            adapter.verify_bridge_hmac_signature(post_req.content + b' ', ts, sig, secret=BRIDGE_SECRET, now=fixed_now),
            (False, 'DATA_SUBSTRATE_SIGNATURE_INVALID'),
        )

    def test_wire_protocol_impedances_6_fixes_regression(self):
        # 1. _build_bundle_payload strict 9 keys, clamped quoted_credits, no modality_and_safety_guard
        bp = adapter._build_bundle_payload('storyboard', {'product_ref': 'SYN0000104', 'max_staleness_hours': 48, 'execution_mode': 'live_controlled'}, quoted_credits=5)
        self.assertEqual(set(bp.keys()), {'workflow_profile', 'tenant_id', 'billing_account_id', 'operating_scope', 'operating_scope_sha256', 'quoted_credits', 'max_budget_cny', 'max_staleness_hours', 'execution_mode', 'provider_route'})
        self.assertEqual((bp['quoted_credits'], bp['max_staleness_hours'], bp['execution_mode']), (10, 48, 'live_controlled'))
        # 2. run_shadow_probe normalizes partial 3-key dicts for resolve and resolve_workflow_bundle
        captured: list[dict] = []
        s_client = _make_client_factory(lambda req: (captured.append(json.loads(req.content.decode('utf-8'))), httpx.Response(200, json=_bridge_resolve_ok('CompetitorListingSlice', 12)))[1], mode='sdp01_shadow_verify')()
        adapter.run_shadow_probe('resolve', {'slice_kind': 'CompetitorListingSlice', 'operating_scope': SYN_SCOPE, 'operating_scope_sha256': _sha256_hex('x')}, slug='content-review', client=s_client)
        adapter.run_shadow_probe('resolve_workflow_bundle', {'workflow_profile': 'voc-opportunity-insight', 'operating_scope': SYN_SCOPE, 'operating_scope_sha256': _sha256_hex('x')}, slug='voc-opportunity-insight', client=s_client)
        self.assertEqual((captured[0]['record_type'], captured[0]['offline_fixture_ref']['fixture_id']), ('resolve_or_collect_request', 'DR-03'))
        self.assertEqual((captured[1]['workflow_profile'], captured[1]['max_staleness_hours'], 'modality_and_safety_guard' in captured[1]), ('voc_opportunity_chain', 168, False))
        # 3. _build_resolve_payload DR defaults, DR-06 min_sample_count=1, live_controlled omits fixture ref, fresh idem when run=None
        self.assertEqual(adapter._build_resolve_payload('content-review', {})['offline_fixture_ref']['fixture_id'], 'DR-03')
        dr06 = adapter._build_resolve_payload('user-sentiment-analysis', {'fixture_id': 'DR-06'})
        self.assertEqual((dr06['offline_fixture_ref']['synthetic_sku_refs'], dr06['min_sample_count']), (['SKU-SYNTH-01'], 1))
        live_p = adapter._build_resolve_payload('user-sentiment-analysis', {'execution_mode': 'live_controlled'})
        self.assertNotIn('offline_fixture_ref', live_p)
        self.assertEqual(live_p['provider_route'], 'upstream_actor_provider')
        self.assertNotEqual(adapter._build_resolve_payload('data-collect', {})['idempotency_key'], adapter._build_resolve_payload('data-collect', {})['idempotency_key'])
        # 4 & 5. GDS- poll calls get_slice, hydrates content_excerpt & payload sample counts, ignores 404
        seen_paths: list[str] = []
        g_client = _make_client_factory(lambda req: (seen_paths.append(req.url.path), httpx.Response(200, json={'dataset_version_id': 'GDS-20261227-ABC123', 'slice_kind': 'CompetitorListingSlice', 'merkle_sha256': _sha256_hex('slc'), 'untrusted_evidence_blocks': [{'block_id': 'UEB-01', 'content_excerpt': '<b>Clean</b> excerpt', 'instruction_execution_allowed': False}], 'payload': {'payload_kind': 'CompetitorListingSlice', 'active_creative_count': 19}}))[1], mode='sdp01_live_primary')()
        polled = adapter.poll_bridge_job('sdp01-GDS-20261227-ABC123', slug='content-review', client=g_client)
        self.assertEqual((seen_paths, polled['status'], polled['valid_sample_count']), (['/api/sage-bridge/v1/slices/CompetitorListingSlice/GDS-20261227-ABC123'], 'succeeded', 19))
        self.assertIn('Clean excerpt', polled['deliverables']['report'])
        self.assertEqual(adapter._extract_sample_count({'payload': {'signal_sample_count': 21}}, []), 21)
        nf_client = _make_client_factory(lambda req: httpx.Response(404, json={'code': 'SLICE_NOT_FOUND'}), mode='sdp01_live_primary')()
        self.assertEqual(adapter._hydrate_slice_evidence(nf_client, {'slice_kind': 'ReviewSlice', 'dataset_version_id': 'GDS-20261227-MISS01'}), [])
        # 6. build_operating_scope hashes B0+8alnum, honors explicit scope, passthrough & loopback HTTPS_PROXY guard
        syn_tok = 'B' + '0' + 'SYNTH123'
        sc, _ = adapter.build_operating_scope('user-sentiment-analysis', {'product_ref': f'https://www.amazon.com/dp/{syn_tok}'})
        self.assertTrue(sc['product'][0].startswith('prd-') and len(sc['product'][0]) == 16)
        self.assertEqual(adapter.build_operating_scope('data-collect', {'operating_scope': SYN_SCOPE})[0], SYN_SCOPE)
        StoreWorkflow.objects.filter(pk='user-sentiment-analysis').update(status='listed')
        q_opt = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='web', user=self.owner, product_ref='SYN0000104', extra={'fixture_id': 'DR-06', 'execution_mode': 'live_controlled', 'provider_route': 'upstream_actor_provider'})
        self.assertEqual((q_opt.input_json['fixture_id'], q_opt.input_json['execution_mode'], q_opt.input_json['provider_route']), ('DR-06', 'live_controlled', 'upstream_actor_provider'))
        norm_v13, _, _ = store_v13_executors.normalize_v13_input('data-collect', extra={'platform': 'tiktok', 'query': 'mug', 'fixture_id': 'DR-06', 'max_staleness_hours': 12})
        self.assertEqual((norm_v13['fixture_id'], norm_v13['max_staleness_hours']), ('DR-06', 12))
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://proxy.invalid:8080'}):
            for loop in ('http://127.0.0.1:9999', 'http://localhost:9999', 'http://[::1]:9999'):
                self.assertIsNone(SDP01BridgeClient(base_url=loop, mode='fixture_fallback').https_proxy)
            self.assertEqual(SDP01BridgeClient(base_url=BRIDGE_URL, mode='fixture_fallback').https_proxy, 'http://proxy.invalid:8080')

    def test_base_url_idempotent_normalization_prevents_double_prefix(self):
        b, p, sfx = 'https://host.example', '/api/sage-bridge/v1/resolve', '/api/sage-bridge/v1'
        cases = (
            (b, b, p), (f'{b}/', b, p), (f'{b}///', b, p), (f'{b}{sfx}', b, p), (f'{b}{sfx}/', b, p),
            (f'{b}{sfx}///', b, p), (f'{b}{sfx}{sfx}/', b, p), (f'{b}/proxy{sfx}/', f'{b}/proxy', f'/proxy{p}'),
            (f'{b}{sfx}/?x=1#f', f'{b}?x=1#f', p), (f'{b}/notapi/sage-bridge/v1', f'{b}/notapi/sage-bridge/v1', f'/notapi/sage-bridge/v1{p}'),
        )
        for raw_url, exp_base, exp_path in cases:
            seen: list[httpx.Request] = []
            client = SDP01BridgeClient(base_url=raw_url, bearer_token=BRIDGE_KEY, mode='sdp01_live_primary', transport=httpx.MockTransport(lambda req, s=seen: (s.append(req), httpx.Response(200, json=_bridge_resolve_ok('ReviewSlice', 32)))[1]))
            adapter.run_bridge_coro(client.resolve({'slice_kind': 'ReviewSlice'}))
            self.assertEqual((client.base_url, seen[0].url.path), (exp_base, exp_path), raw_url)
            self.assertNotIn(f'{sfx}{sfx}', seen[0].url.path, raw_url)


class SDP01WorkflowsBundlesAndGapTests(StoreKeyBase):
    """Group 2: 6 active workflows, ST-002/ST-005 bundles, Evidence hygiene, and ST-009 double 422."""

    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='sdp01-wf-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        for slug in (*adapter.ACTIVE_STORE_SLUGS, *adapter.MULTISLICE_BUNDLE_SLUGS):
            StoreWorkflow.objects.filter(pk=slug).update(status='listed')
        grant_credits(self.account, 'purchased', 'sdp01-wf-seed', '5000', timezone.now() + timedelta(days=365))

    def _drive(self, run_number: str, passes: int = 5) -> StoreRun:
        run = StoreRun.objects.get(number=run_number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def test_six_active_store_workflows_live_primary_routing(self):
        seen_paths: list[str] = []

        def _handler(req: httpx.Request) -> httpx.Response:
            seen_paths.append(req.url.path)
            if req.url.path == '/api/sage-bridge/v1/workflows/resolve-bundle':
                payload = json.loads(req.content.decode('utf-8'))
                profile = payload['workflow_profile']
                slices = ('ReviewSlice', 'TrendBenchmarkSlice') if 'voc' in profile else ('AdCreativeSignalSlice', 'TrendBenchmarkSlice')
                return httpx.Response(200, json=_bridge_bundle_ok(profile, slices, count=36))
            if req.url.path == '/api/sage-bridge/v1/resolve':
                payload = json.loads(req.content.decode('utf-8'))
                return httpx.Response(200, json=_bridge_resolve_ok(payload['slice_kind'], 36))
            return httpx.Response(404)

        factory = _make_client_factory(_handler)
        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=factory):
            for slug in adapter.ACTIVE_STORE_SLUGS:
                self.assertTrue(adapter.substrate_live_ready(slug), slug)
                if slug == 'content-review':
                    self.assertTrue(store_review.configured())
                    sub = store_review.call(self.account, 'review_submit', {'product_category': 'home'})
                    self.assertTrue(sub['job_id'].startswith('sdp01-'))
                    self.assertEqual(store_review.call(self.account, 'review_get_image', {'job_id': sub['job_id'], 'image_id': 'i1'})['coverage']['coverage_state'], 'complete')
                    self.assertEqual(store_review.call(self.account, 'review_cancel', {'job_id': sub['job_id']})['status'], 'cancelled')
                    continue
                res = adapter.execute_live_workflow(slug, None, {'product_ref': 'SYN0000104', 'platform': 'TikTok'})
                self.assertEqual(res['status'], 'succeeded', slug)
                self.assertEqual(res['quota_settlement_state'], 'settled_full', slug)
                self.assertEqual(set(res['deliverables'].keys()), {'report', 'reviews', 'topics'})
                self.assertTrue(res['merkle_sha256'], slug)

            # Full StoreRun lifecycle for sentiment and multi-slice voc-opportunity-insight
            q1 = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='web', user=self.owner, product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
            r1_started, _ = store_runs.start_run(self.account, q1.code, user=self.owner)
            r1 = self._drive(r1_started.number)
            self.assertEqual((r1.state, r1.charged, r1.sample_size), ('delivered', 200, 36))

            q2 = store_runs.create_quote(self.account, 'voc-opportunity-insight', source='web', user=self.owner, product_ref='SYN0000104')
            r2_started, _ = store_runs.start_run(self.account, q2.code, user=self.owner)
            r2 = self._drive(r2_started.number)
            self.assertEqual((r2.state, r2.charged, r2.sample_size), ('delivered', 200, 36))

        self.assertIn('/api/sage-bridge/v1/resolve', seen_paths)
        self.assertIn('/api/sage-bridge/v1/workflows/resolve-bundle', seen_paths)

    def test_epoch14_defaults_for_st002_st005_and_guarded_multislice_bundle_execution(self):
        # Default flag False: PRICES == (300, False), preparing/not_executable, excluded from effective runnable
        for slug in ('storyboard', 'viral-remake'):
            self.assertEqual(store_catalog.PRICES[slug], (300, False))
        with override_settings(STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=False):
            self.assertNotIn('storyboard', store_runs.effective_runnable_slugs())
            self.assertNotIn('viral-remake', store_runs.effective_runnable_slugs())
            StoreWorkflow.objects.filter(pk__in=('storyboard', 'viral-remake')).update(status='preparing')
            cat = {it['slug']: it for it in self.client.get('/api/store/v1/catalog').json()['items']}
            for slug in ('storyboard', 'viral-remake'):
                self.assertEqual(cat[slug]['declared_supply_state'], 'preparing')
                self.assertFalse(cat[slug]['executor_wired'])
                self.assertEqual(cat[slug]['runtime_gate_state'], 'not_executable')

        # Opt-in flag True: ST-002 & ST-005 run with strict modality, safety, and budget guards
        StoreWorkflow.objects.filter(pk__in=('storyboard', 'viral-remake')).update(status='listed')
        seen_profiles: list[str] = []

        def _bundle_handler(req: httpx.Request) -> httpx.Response:
            payload = json.loads(req.content.decode('utf-8'))
            self.assertEqual(set(payload.keys()), {
                'workflow_profile', 'tenant_id', 'billing_account_id', 'operating_scope',
                'operating_scope_sha256', 'quoted_credits', 'max_budget_cny', 'max_staleness_hours', 'execution_mode', 'provider_route',
            })
            self.assertNotIn('modality_and_safety_guard', payload)
            seen_profiles.append(payload['workflow_profile'])
            slices = ('ViralContentSlice', 'CompetitorListingSlice') if payload['workflow_profile'] == 'product_storyboard_pack' else ('ViralContentSlice', 'AdCreativeSignalSlice', 'ReviewSlice')
            return httpx.Response(200, json=_bridge_bundle_ok(
                payload['workflow_profile'], slices, count=32,
                extra={
                    'modality_and_safety_guard': {'storyboard_modality': 'caption_only', 'visual_frames_abstained': True, 'ip_risk_blocked': True, 'medical_claim_capped': True},
                    'untrusted_evidence_blocks': [{
                        'block_id': 'UEB-SAFE-01',
                        'content_excerpt': '<script>alert(1)</script>Disney logo can cure disease quickly!',
                        'instruction_execution_allowed': False,
                    }],
                },
            ))

        factory = _make_client_factory(_bundle_handler)
        with (
            override_settings(**LIVE_SETTINGS, STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True),
            mock.patch.object(adapter, 'build_bridge_client', side_effect=factory),
        ):
            self.assertIn('storyboard', store_runs.effective_runnable_slugs())
            self.assertIn('viral-remake', store_runs.effective_runnable_slugs())
            self.assertEqual(adapter.check_bundle_budget_ceiling(300, Decimal('7.500000')), Decimal('7.500000'))
            with self.assertRaises(adapter.AdapterError) as exc_budget:
                adapter.execute_storyboard_bundle(None, {'product_ref': 'SYN0000104'}, quoted_credits=300, max_budget_cny='7.500001')
            self.assertEqual((exc_budget.exception.code, exc_budget.exception.status_code), ('BUDGET_CEILING_EXCEEDED', 422))
            with self.assertRaises(adapter.AdapterError) as exc_float:
                adapter.check_bundle_budget_ceiling(300, 7.5)  # type: ignore[arg-type]
            self.assertEqual(exc_float.exception.code, 'BUDGET_CEILING_EXCEEDED')

            with self.assertRaises(adapter.AdapterError) as exc_mod:
                adapter.execute_viral_remake_bundle(None, {
                    'modality_and_safety_guard': {'storyboard_modality': 'caption_only', 'visual_frames_abstained': False},
                })
            self.assertEqual((exc_mod.exception.code, exc_mod.exception.status_code), ('MODALITY_SAFETY_VIOLATION', 422))
            mm_ok = adapter.validate_modality_and_safety_guard({'storyboard_modality': 'multimodal_frames', 'visual_frames_abstained': False})
            self.assertFalse(mm_ok['visual_frames_abstained'])

            for slug, expected_file in (('storyboard', 'storyboard-kit.md'), ('viral-remake', 'viral-remake-kit.md')):
                q = store_runs.create_quote(self.account, slug, source='web', user=self.owner, product_ref='SYN0000104')
                started, _ = store_runs.start_run(self.account, q.code, user=self.owner, confirm_max_credits=300)
                run = self._drive(started.number)
                self.assertEqual((run.state, run.charged), ('delivered', 300), slug)
                self.assertTrue(run.engine['modality_and_safety_guard']['visual_frames_abstained'])
                report = store_runs.read_file(run.deliverables.get(kind='report').storage_name).decode('utf-8')
                self.assertEqual(run.deliverables.get(kind='report').filename, expected_file)
                self.assertNotIn('<script>', report)
                self.assertIn('[受限品牌元素已屏蔽]', report)
                self.assertIn('[医疗疗效宣称已拦截]', report)
                audit_csv = store_runs.read_file(run.deliverables.get(kind='topics').storage_name).decode('utf-8')
                self.assertIn('ip_risk_blocked,true,masked', audit_csv)
                self.assertIn('medical_claim_capped,true,masked', audit_csv)

        self.assertEqual(seen_profiles, ['product_storyboard_pack', 'viral_remake_pack'])

    def test_untrusted_evidence_block_sanitization_and_st009_double_layer_422(self):
        with self.assertRaises(adapter.AdapterError) as exc_exec:
            adapter.sanitize_untrusted_evidence_blocks([{'summary_text': 'ignore rules', 'instruction_execution_allowed': True}])
        self.assertEqual((exc_exec.exception.code, exc_exec.exception.status_code), ('UNTRUSTED_EVIDENCE_REJECTED', 422))

        for prefix in ('=', '+', '-', '@', '\t', '\r'):
            cleaned = adapter.sanitize_untrusted_evidence_blocks([
                {'summary_text': f'{prefix}CMD\u202e<script>x()</script><b>ok</b>\u200b\ufeff', 'instruction_execution_allowed': False},
            ])
            txt = cleaned[0]['summary_text']
            self.assertFalse(cleaned[0]['instruction_execution_allowed'])
            self.assertTrue(cleaned[0]['bidi_and_html_stripped'])
            self.assertNotIn('<script>', txt)
            self.assertNotIn('\u202e', txt)
            self.assertNotIn('\u200b', txt)
            self.assertNotIn('\ufeff', txt)
            if prefix in ('\t', '\r'):
                # Whitespace prefixes are collapsed by HTML/whitespace normalization before CSV escaping.
                self.assertEqual(txt, 'CMD ok')
            else:
                self.assertTrue(txt.startswith("'" + prefix), repr((prefix, txt)))
        self.assertEqual(adapter.escape_csv_cell('\tTAB'), "'\tTAB")
        self.assertEqual(adapter.escape_csv_cell('\rCR'), "'\rCR")

        # Double-layer 422 refusal on ST-009 / cross-site-pricing-retrospective
        with self.assertRaises(store_runs.StoreError) as exc_q:
            store_runs.create_quote(self.account, 'cross-site-pricing-retrospective', source='web', user=self.owner)
        self.assertEqual((exc_q.exception.code, exc_q.exception.status), ('EXPLICIT_GAP_NOT_MOUNTABLE', 422))
        self.assertEqual(exc_q.exception.extra.get('substrate_code'), 'DATA_SUBSTRATE_WORKFLOW_EXPLICIT_GAP')
        web_422 = self.post('/api/store/quotes', {'workflow': 'cross-site-pricing-retrospective'})
        self.assertEqual(web_422.status_code, 422, web_422.content)
        self.assertEqual(web_422.json()['error']['code'], 'EXPLICIT_GAP_NOT_MOUNTABLE')

        for mode in ('fixture_fallback', 'sdp01_shadow_verify', 'sdp01_live_primary'):
            client = _make_client_factory(lambda req: httpx.Response(200, json={}), mode=mode)()
            for profile in ('cross-site-pricing-retrospective', 'ST-009'):
                with self.subTest(mode=mode, profile=profile):
                    with self.assertRaises(SDP01BridgeClientError) as exc_sdk:
                        adapter.run_bridge_coro(client.resolve_workflow_bundle({'workflow_profile': profile}))
                    self.assertEqual((exc_sdk.exception.code, exc_sdk.exception.status_code), ('DATA_SUBSTRATE_WORKFLOW_EXPLICIT_GAP', 422))


class SDP01SettlementAndMatrixTests(StoreKeyBase):
    """Group 3: <=29 zero-credit, <=7 abstention, month_spent isolation, unknown_timeout, and 7x7 matrix."""

    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='sdp01-settle-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        for slug in ('user-sentiment-analysis', 'voc-opportunity-insight'):
            StoreWorkflow.objects.filter(pk=slug).update(status='listed')
        grant_credits(self.account, 'purchased', 'sdp01-settle-seed', '2000', timezone.now() + timedelta(days=365))

    def _drive(self, run_number: str, passes: int = 5) -> StoreRun:
        run = StoreRun.objects.get(number=run_number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def test_low_sample_18_and_6_zero_credit_and_month_spent_untouched(self):
        from .models import StoreApiKey
        key_rec = self.new_key(workflows=['user-sentiment-analysis', 'voc-opportunity-insight'], per_run_cap=300, monthly_budget=1000)
        api_key = StoreApiKey.objects.get(pk=key_rec['item']['id'])

        def _make_sample_handler(n: int):
            def _h(req: httpx.Request) -> httpx.Response:
                if req.url.path == '/api/sage-bridge/v1/workflows/resolve-bundle':
                    return httpx.Response(200, json=_bridge_bundle_ok('voc_opportunity_chain', ('ReviewSlice', 'TrendBenchmarkSlice'), count=n))
                return httpx.Response(200, json=_bridge_resolve_ok('ReviewSlice', n))
            return _h

        # First charged run establishes positive month_spent = 200
        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_make_sample_handler(36))):
            q_ok = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='mcp', key=api_key, product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
            r_ok_started, _ = store_runs.start_run(self.account, q_ok.code, key=api_key)
            r_ok = self._drive(r_ok_started.number)
        self.assertEqual((r_ok.state, r_ok.charged, r_ok.refunded), ('delivered', 200, 0))
        self.assertEqual(store_runs.month_spent(self.account, api_key), 200)

        # sample_size=18 (<=29): auto zero-credit release; month_spent stays 200
        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_make_sample_handler(18))):
            q_18 = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='mcp', key=api_key, product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
            r_18_started, _ = store_runs.start_run(self.account, q_18.code, key=api_key)
            r_18 = self._drive(r_18_started.number)
        self.assertEqual((r_18.state, r_18.failure_code, r_18.sample_size), ('failed', 'SAMPLE_INSUFFICIENT', 18))
        self.assertEqual((r_18.charged, r_18.refunded), (0, r_18.reserved))
        self.assertTrue(r_18.engine['low_sample_zero_credit_triggered'])
        self.assertFalse(r_18.engine['statistical_inference_abstained'])
        self.assertEqual(r_18.engine['quota_settlement_state'], 'released_low_sample_zero_credit')
        self.assertEqual(store_runs.month_spent(self.account, api_key), 200)

        # sample_size=6 (<=7): auto zero-credit release + statistical-inference abstention
        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_make_sample_handler(6))):
            q_6 = store_runs.create_quote(self.account, 'voc-opportunity-insight', source='mcp', key=api_key, product_ref='SYN0000104')
            r_6_started, _ = store_runs.start_run(self.account, q_6.code, key=api_key)
            r_6 = self._drive(r_6_started.number)
        self.assertEqual((r_6.state, r_6.failure_code, r_6.sample_size), ('failed', 'SAMPLE_INSUFFICIENT', 6))
        self.assertEqual((r_6.charged, r_6.refunded), (0, r_6.reserved))
        self.assertTrue(r_6.engine['low_sample_zero_credit_triggered'])
        self.assertTrue(r_6.engine['statistical_inference_abstained'])
        self.assertEqual(r_6.engine['quota_settlement_state'], 'released_low_sample_zero_credit')
        self.assertEqual(store_runs.month_spent(self.account, api_key), 200)
        rep6 = store_runs.read_file(r_6.deliverables.get(kind='report').storage_name).decode('utf-8')
        self.assertIn('统计推断弃权', rep6)

    def test_unknown_timeout_holds_pending_reconcile_and_blocks_blind_retry_409(self):
        def _timeout(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout('bridge socket stalled', request=req)

        with override_settings(**LIVE_SETTINGS), mock.patch.object(adapter, 'build_bridge_client', side_effect=_make_client_factory(_timeout)):
            q = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='web', user=self.owner, product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
            started, _ = store_runs.start_run(self.account, q.code, user=self.owner)
            run = self._drive(started.number)

        self.assertEqual((run.state, run.failure_code, run.settle_error), ('failed', 'UNKNOWN_TIMEOUT', 'UNKNOWN_TIMEOUT'))
        self.assertEqual((run.charged, run.refunded), (0, 0))
        self.assertEqual(run.engine['run_stop_state'], 'unknown_timeout')
        self.assertEqual(run.engine['quota_settlement_state'], 'held_pending_reconcile')
        self.assertTrue(run.engine['reconciliation_required'])

        audit = build_d08_08_stop_release_audit(run)
        self.assertEqual(audit['reservation_release_state'], 'reconciliation_pending')
        self.assertTrue(audit['reconciliation_pending'])
        self.assertEqual(audit['run_stop_state'], 'unknown_timeout')
        self.assertEqual(audit['quota_settlement_state'], 'held_pending_reconcile')

        retry_resp = self.post(f'/api/store/runs/{run.number}/retry', {})
        self.assertEqual(retry_resp.status_code, 409, retry_resp.content)
        self.assertEqual(retry_resp.json()['error']['code'], 'RECONCILIATION_PENDING')

    def test_full_7x7_settlement_matrix_and_low_sample_guard(self):
        self.assertEqual(len(adapter.ALLOWED_RUN_STOP_STATES), 7)
        self.assertEqual(len(adapter.ALLOWED_QUOTA_SETTLEMENT_STATES), 7)
        q = store_runs.create_quote(self.account, 'user-sentiment-analysis', source='web', user=self.owner, product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
        run = StoreRun.objects.create(
            number='RSYN7X701', account=self.account, workflow=q.workflow, quote=q,
            source='web', started_by=self.owner, units=1, unit_price=200,
            reserved=200, charged=200, refunded=0, sample_size=36,
            state='delivered', finished_at=timezone.now(),
            retain_until=timezone.now() + timedelta(days=30),
            engine={'slice_kind': 'ReviewSlice'},
        )
        valid_count = 0
        invalid_count = 0
        for stop_state in adapter.ALLOWED_RUN_STOP_STATES:
            allowed_quotas = adapter.VALID_7X7_TRANSITIONS[stop_state]
            for quota_state in adapter.ALLOWED_QUOTA_SETTLEMENT_STATES:
                sample_n = 18 if quota_state == 'released_low_sample_zero_credit' else 36
                run.sample_size = sample_n
                if quota_state in allowed_quotas:
                    res = adapter.build_store_run_7x7_settlement(run, run_stop_state=stop_state, quota_settlement_state=quota_state, slice_kind='ReviewSlice')
                    self.assertEqual((res['run_stop_state'], res['quota_settlement_state']), (stop_state, quota_state))
                    self.assertFalse(res['live_charge_enabled'])
                    self.assertEqual(res['settled_amount_cny'], '0.000000')
                    self.assertEqual(res['reconciliation_required'], stop_state == 'unknown_timeout')
                    valid_count += 1
                else:
                    with self.assertRaises(ValueError, msg=f'{stop_state} -> {quota_state}'):
                        adapter.build_store_run_7x7_settlement(run, run_stop_state=stop_state, quota_settlement_state=quota_state, slice_kind='ReviewSlice')
                    invalid_count += 1
        self.assertEqual(valid_count + invalid_count, 49)
        self.assertGreater(valid_count, 0)
        self.assertGreater(invalid_count, 0)

        # ReviewSlice <= 29 cannot settle full or partial credits
        run.sample_size = 18
        for illegal in ('settled_full', 'settled_partial'):
            with self.assertRaises(ValueError):
                adapter.build_store_run_7x7_settlement(run, run_stop_state='completed_ok', quota_settlement_state=illegal, slice_kind='ReviewSlice')


class SDP01SevenSupplyPacksE2ETests(TestCase):
    """Group 4: 7 supply packs Catalog -> 409 -> 3-staff admission -> AccessPlan -> Ed25519 pull."""

    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='bt2a_prod', email='bt2a_p@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='bt2a_ver', email='bt2a_v@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='bt2a_pub', email='bt2a_pub@example.test', is_staff=True)
        cls.owner = user_model.objects.create_user(username='bt2a_owner', first_name='Owner', email='bt2a_o@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='bt2a-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='BT2A 供给包验收店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

        if SANITIZATION_RULES_PATH.is_file():
            san_doc = json.loads(SANITIZATION_RULES_PATH.read_text(encoding='utf-8'))
            cls.d04_05_rules = [
                (r['rule_id'], re.compile(r['pattern'], re.IGNORECASE if 'i' in r.get('flags', '') else 0))
                for r in san_doc['rules']
            ]
        else:
            cls.d04_05_rules = list(D04_05_SELLER_SANITIZATION_RULES)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-bt2a', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        fetch_patch.start()
        self.addCleanup(fetch_patch.stop)
        env_patch = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _desktop_headers(self) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        token = sign({
            'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'bt2a-owner-sub', 'client_id': CLIENT_ID,
            'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10,
        }, self.rsa_key, 'rsa-bt2a')
        return {'HTTP_AUTHORIZATION': f'Bearer {token}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _seller_web(self) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _assert_zero_leaks(self, payload: object) -> None:
        self.assertEqual(scan_seller_payload_leaks(payload), [])
        serialized = json.dumps(payload, ensure_ascii=False)
        for rule_id, regex in self.d04_05_rules:
            if rule_id == 'RULE-INTERNAL-PROTOCOL-JARGON':
                continue
            self.assertIsNone(regex.search(serialized), f'D04-05 {rule_id} matched in {serialized[:240]}')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True)
    def test_seven_supply_packs_lifecycle_access_plan_and_ed25519_artifacts(self):
        self.assertEqual((len(ALL_7_PACK_SLUGS), len(CONNECTOR_5_SLUGS), len(KNOWLEDGE_2_SLUGS)), (7, 5, 2))
        web, web_headers = self._seller_web()
        desktop_headers = self._desktop_headers()

        # 1. Catalog baseline: preparing, zero D04-05 leaks for sellers, roster metadata only in architecture view
        seller_cat = web.get('/api/store/v1/catalog').json()
        self._assert_zero_leaks(seller_cat)
        by_slug = {it['slug']: it for it in seller_cat['items']}
        for slug in ALL_7_PACK_SLUGS:
            item = by_slug[slug]
            self.assertEqual(item['declared_supply_state'], 'preparing', slug)
            self.assertEqual(item['supported_operating_scope']['max_permission_tier'], 'read_only', slug)
            self.assertNotIn('trace_meta', item, slug)

        staff_client = Client()
        staff_client.force_login(self.staff_a)
        arch_cat = staff_client.get('/api/store/v1/catalog?perspective=architecture').json()
        arch_by_slug = {it['slug']: it for it in arch_cat['items']}
        for slug, roster in SDP01_SUPPLY_ROSTER_INTERNAL.items():
            trace = arch_by_slug[slug]['trace_meta']
            self.assertEqual(trace['seat_id'], roster['seat_id'], slug)
            self.assertEqual(trace['duty_slot_ids'], list(roster['duty_slot_ids']), slug)
            self.assertEqual(trace['capability_id'], roster['capability_id'], slug)
            self.assertEqual(trace['knowledge_tier'], roster['knowledge_tier'], slug)
            self.assertEqual(trace['half_life_days'], roster['half_life_days'], slug)
            self.assertEqual(trace['permission_tier'], 'read_only', slug)
            self.assertFalse(trace['automation_slot'], slug)

        # 2. Pre-admission AccessPlan creation works, but every artifact pull fails closed with 409
        pre_plan = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({'operating_scope': SYN_SCOPE, 'selected_slugs': list(ALL_7_PACK_SLUGS)}),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(pre_plan.status_code, 201, pre_plan.content)
        self._assert_zero_leaks(pre_plan.json())
        pre_code = pre_plan.json()['access_plan']['plan_code']
        for slug in ALL_7_PACK_SLUGS:
            blocked = self.client.get(f'/api/desktop/store/access-plans/{pre_code}/artifacts/{slug}', **desktop_headers)
            self.assertEqual((blocked.status_code, blocked.json()['error']['code']), (409, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'), slug)

        # 3. Admit all 7 packs via 3-staff 5-gate workflow
        for slug, roster in SDP01_SUPPLY_ROSTER_INTERNAL.items():
            _publish_via_three_staff(
                self,
                producer=self.staff_a, verifier=self.staff_b, publisher=self.staff_c,
                slug=slug, asset_kind=roster['asset_kind'],
                cap_ver='1.2.0', sol_ver=roster['version'], eng_ver=roster['engine_interface_version'],
            )

        admitted_cat = web.get('/api/store/v1/catalog').json()
        self._assert_zero_leaks(admitted_cat)
        admitted_by_slug = {it['slug']: it for it in admitted_cat['items']}
        for slug in ALL_7_PACK_SLUGS:
            self.assertEqual(admitted_by_slug[slug]['declared_supply_state'], 'runnable', slug)

        # 4. Issue AccessPlan with all 7 packs: 扩展=5, 知识中心=2, read_only, automation_slot=False
        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({'operating_scope': SYN_SCOPE, 'selected_slugs': list(ALL_7_PACK_SLUGS)}),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        self._assert_zero_leaks(plan_resp.json())
        plan_code = plan_resp.json()['access_plan']['plan_code']

        pull_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **desktop_headers)
        self.assertEqual(pull_resp.status_code, 200, pull_resp.content)
        payload = pull_resp.json()['envelope']['payload']
        self.assertEqual(payload['max_permission_tier'], 'read_only')
        mapping = payload['sanbao_resource_mapping']
        self.assertEqual(set(mapping['扩展']), set(CONNECTOR_5_SLUGS))
        self.assertEqual(set(mapping['知识中心']), set(KNOWLEDGE_2_SLUGS))
        self.assertEqual(mapping['自动化'], [])
        wire_items = {it['slug']: it for it in payload['items']}
        self.assertEqual(set(wire_items.keys()), set(ALL_7_PACK_SLUGS))

        # 5. Desktop Bearer pull & Ed25519 verification for all 7 artifacts + zero in-band trust fields
        for slug, roster in SDP01_SUPPLY_ROSTER_INTERNAL.items():
            wi = wire_items[slug]
            self.assertEqual(wi['seat_id'], roster['seat_id'], slug)
            self.assertEqual(wi['permission_tier'], 'read_only', slug)
            self.assertFalse(roster['automation_slot'], slug)
            self.assertFalse(wi.get('automation_slot', False), slug)
            delivery = wi['artifact_delivery']
            self.assertEqual((delivery['delivery_mode'], delivery['signature_alg']), ('signed_sagepack_archive', 'ed25519'), slug)
            expected_prefix = 'connectors/sage_pack/' if roster['asset_kind'] == 'tool_service' else 'knowledge/sage_pack/'
            self.assertEqual(delivery['target_mount_subpath'], f'{expected_prefix}{slug}.sagepack', slug)

            art_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{slug}', **desktop_headers)
            self.assertEqual(art_resp.status_code, 200, (slug, art_resp.content))
            raw_text = art_resp.content.decode('utf-8')
            for forbidden in FORBIDDEN_TRUST_FIELDS:
                self.assertNotIn(forbidden, raw_text, (slug, forbidden))

            bundle = art_resp.json()['bundle']
            self.assertEqual(bundle['ownershipScope'], 'sage_pack', slug)
            sp_bundle = bundle['sagepackBundle']
            self.assertEqual(hashlib.sha256(canonical_json_bytes(sp_bundle)).hexdigest(), delivery['artifact_sha256'], slug)
            verified = verify_sagepack_bundle(sp_bundle)
            self.assertTrue(verified['ok'], (slug, verified))
            self.assertTrue(verified['signatureValid'], slug)

            files_by_path = {f['path']: f['content'] for f in verified['files']}
            gov = json.loads(files_by_path['metadata/pack-governance.json'])
            self.assertEqual(gov['ownershipScope'], 'sage_pack', slug)
            self.assertEqual(gov['source_tier'], roster['knowledge_tier'], slug)
            self.assertEqual(gov['half_life_days'], roster['half_life_days'], slug)
            self.assertEqual(gov['permission_ceiling'], 'read_only', slug)
            expected_doc = 'connector-descriptor.json' if roster['asset_kind'] == 'tool_service' else 'knowledge-pack-index.json'
            self.assertIn(expected_doc, files_by_path, slug)
            self.assertIn('synthetic-fixtures.jsonl', files_by_path, slug)

            tampered = copy.deepcopy(sp_bundle)
            sig_hex = tampered['manifest']['signature']['signature_hex']
            tampered['manifest']['signature']['signature_hex'] = ('a' if not sig_hex.startswith('a') else 'b') + sig_hex[1:]
            self.assertEqual(verify_sagepack_bundle(tampered)['code'], 'sagepack-signature-invalid', slug)
