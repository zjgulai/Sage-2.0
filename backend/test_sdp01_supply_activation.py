"""Wave C-1A 3-role 5-gate supply admission, rollback & telemetry drill for 13 target assets."""

from __future__ import annotations

import copy, hashlib, json, os, re, shutil, tempfile
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth, store_runs, store_sdp01_adapter as adapter, store_sdp01_live_policy as live_policy
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord
from .models import BillingAccount, ExternalIdentity, Membership, StoreWorkflow
from .sdp01_bridge_client import SDP01BridgeClient
from .sdp01_supply_packs import SDP01_SUPPLY_ROSTER_INTERNAL
from .store_v2_registry import REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_supply_admission import ExplicitGapAdmissionBlockedError, verify_published_review_gate
from .store_v2_wave2_bundles import canonical_json_bytes, reset_ephemeral_test_signing_key, verify_sagepack_bundle

MVP_WORKFLOW_SLUGS: tuple[str, ...] = (
    'content-review', 'data-collect', 'ad-diagnosis',
    'user-sentiment-analysis', 'voc-opportunity-insight', 'voc-nps-estimation',
)
SDP01_TOOL_SLUGS: tuple[str, ...] = (
    'voc-review-radar', 'viral-content-benchmark', 'ad-creative-benchmark',
    'competitor-listing-sentinel', 'category-trend-thermometer',
)
SDP01_KB_SLUGS: tuple[str, ...] = (
    'viral-mechanism-saturation-benchmark', 'crossborder-voc-taxonomy-baseline',
)
ALL_13_TARGET_SLUGS: tuple[str, ...] = (*MVP_WORKFLOW_SLUGS, *SDP01_TOOL_SLUGS, *SDP01_KB_SLUGS)
LOCKED_PLACEHOLDER_SLUGS: tuple[str, ...] = ('storyboard', 'viral-remake')
EXPLICIT_GAP_SLUG = 'cross-site-pricing-retrospective'

SAMPLE_SCOPE = {
    'schema_version': '1.0', 'brand': ['lute_home_demo'], 'market': ['US', 'DE'],
    'channel': ['amazon', 'shopify', 'tiktok_shop'], 'product': ['SYN0000101'],
    'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': 'none',
}
DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / 'Sage-Native-soul' / 'docs' / 'contracts'
SANITIZATION_RULES_PATH = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR)) / (
    'sage-d04-05-seller-sanitization-v1.json'
)


def _five_gates_payload() -> dict:
    return {'gates_checklist': {
        'gate_1_contract_and_pricing': {'passed': True, 'status': 'passed', 'evidence': 'Contract & price verified.'},
        'gate_2_clean_room_provenance': {'passed': True, 'status': 'passed', 'evidence': 'Zero real SKU provenance.'},
        'gate_3_d64_synthetic_fixture': {'passed': True, 'status': 'passed', 'evidence': 'SYN0000101-104 passed.'},
        'gate_4_cost_quota_and_appeal': {'passed': True, 'status': 'passed', 'evidence': 'Read-only & zero live charge.'},
        'gate_5_d04_05_seller_redaction': {'passed': True, 'status': 'passed', 'evidence': 'D04-05 24 rules 0 hits.'},
    }}


class SDP01SupplyActivationDrillTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.submitter = um.objects.create_user(username='c1a_submitter', first_name='提报员', email='submit@synthetic.sage.invalid', is_staff=True)
        cls.reviewer = um.objects.create_user(username='c1a_reviewer', first_name='复核员', email='review@synthetic.sage.invalid', is_staff=True)
        cls.approver = um.objects.create_user(username='c1a_approver', first_name='终裁员', email='approve@synthetic.sage.invalid', is_staff=True)
        cls.seller = um.objects.create_user(username='c1a_seller', first_name='演示卖家', email='seller@synthetic.sage.invalid')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='c1a-seller-sub', user=cls.seller)
        cls.account = BillingAccount.objects.create(kind='business', name='Wave C-1A 三权演练沙盒店')
        Membership.objects.create(account=cls.account, user=cls.seller, role='owner', is_active=True)
        cls.d04_05_rules: list[tuple[str, re.Pattern[str]]] = []
        if SANITIZATION_RULES_PATH.is_file():
            doc = json.loads(SANITIZATION_RULES_PATH.read_text(encoding='utf-8'))
            cls.d04_05_rules = [
                (r['rule_id'], re.compile(r['pattern'], re.IGNORECASE if 'i' in r.get('flags', '') else 0))
                for r in doc['rules']
            ]

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-c1a', 'RS256')]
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

    def _staff_client(self, user) -> tuple[Client, dict[str, str]]:
        c = Client(enforce_csrf_checks=True)
        c.force_login(user)
        return c, {'HTTP_X_CSRFTOKEN': c.get('/api/auth/session').json()['csrf_token']}

    def _seller_web_client(self) -> tuple[Client, dict[str, str]]:
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.seller)
        s = c.session
        s['active_account_id'] = str(self.account.pk)
        s.save()
        return c, {'HTTP_X_CSRFTOKEN': c.get('/api/auth/session').json()['csrf_token'], 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _desktop_headers(self) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        tok = sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'c1a-seller-sub', 'client_id': CLIENT_ID,
                    'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-c1a')
        return {'HTTP_AUTHORIZATION': f'Bearer {tok}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _submit(self, client: Client, headers: dict[str, str], slug: str) -> str:
        reg = REGISTRY_BY_SLUG[slug]
        v = reg['versions']
        res = client.post(
            '/api/store/internal/official/reviews',
            data=json.dumps({
                'candidate_slug': slug, 'asset_kind': reg['asset_kind'],
                'capability_standard_version': v['capability_standard_version'],
                'solution_release_version': v['solution_release_version'],
                'engine_interface_version': v['engine_interface_version'],
                'submission_notes': f'Wave C-1A clean-room SYN0000101 admission for {slug}.',
            }),
            content_type='application/json', **headers,
        )
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()['review']['review_number']

    def _verify_and_decide(self, c_rev, h_rev, c_app, h_app, review_number: str, *, verdict: str = 'publish'):
        ver = c_rev.post(
            f'/api/store/internal/official/reviews/{review_number}/verify',
            data=json.dumps(_five_gates_payload()), content_type='application/json', **h_rev,
        )
        self.assertEqual(ver.status_code, 200, ver.content)
        self.assertEqual(ver.json()['review']['verdict'], 'verified_ready')
        return c_app.post(
            f'/api/store/internal/official/reviews/{review_number}/decide',
            data=json.dumps({'verdict': verdict, 'decision_reason': f'Wave C-1A decision for {review_number}.'}),
            content_type='application/json', **h_app,
        )

    def _assert_zero_d04_05_leaks(self, payload: object) -> None:
        self.assertEqual(scan_seller_payload_leaks(payload), [])
        if self.d04_05_rules:
            self.assertEqual(len(self.d04_05_rules), 24)
            serialized = json.dumps(payload, ensure_ascii=False)
            for rule_id, regex in self.d04_05_rules:
                if rule_id != 'RULE-INTERNAL-PROTOCOL-JARGON':
                    self.assertIsNone(regex.search(serialized), f'D04-05 rule {rule_id} matched')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True)
    def test_negative_sod_placeholder_explicit_gap_live_charge_and_tampered_pack_guards(self):
        c_sub, h_sub = self._staff_client(self.submitter)
        c_rev, h_rev = self._staff_client(self.reviewer)
        c_app, h_app = self._staff_client(self.approver)

        # 1. Negative SoD: submitter==verifier, submitter==approver, verifier==approver -> 409
        orv = self._submit(c_sub, h_sub, 'voc-review-radar')
        self_ver = c_sub.post(f'/api/store/internal/official/reviews/{orv}/verify',
                              data=json.dumps(_five_gates_payload()), content_type='application/json', **h_sub)
        self.assertEqual((self_ver.status_code, self_ver.json()['error']['code']), (409, 'SEPARATION_OF_DUTIES_VIOLATION'))

        self.assertEqual(c_rev.post(f'/api/store/internal/official/reviews/{orv}/verify',
                                    data=json.dumps(_five_gates_payload()), content_type='application/json', **h_rev).status_code, 200)
        for bad_c, bad_h in ((c_sub, h_sub), (c_rev, h_rev)):
            bad_d = bad_c.post(f'/api/store/internal/official/reviews/{orv}/decide',
                               data=json.dumps({'verdict': 'publish', 'decision_reason': 'SoD probe'}),
                               content_type='application/json', **bad_h)
            self.assertEqual((bad_d.status_code, bad_d.json()['error']['code']), (409, 'SEPARATION_OF_DUTIES_VIOLATION'))

        # 2. Negative live-charge lock & tampered .sagepack signature guard
        with override_settings(STORE_WORKFLOW_LIVE_CHARGE_ENABLED=True):
            chg = c_app.post(f'/api/store/internal/official/reviews/{orv}/decide',
                             data=json.dumps({'verdict': 'publish', 'decision_reason': 'Live charge probe'}),
                             content_type='application/json', **h_app)
            self.assertEqual((chg.status_code, chg.json()['error']['code']), (409, 'STORE_WORKFLOW_LIVE_CHARGE_LOCKED'))

        with mock.patch('backend.store_v2_supply_admission.verify_sagepack_bundle',
                        return_value={'ok': False, 'code': 'sagepack-signature-invalid'}):
            sig = c_app.post(f'/api/store/internal/official/reviews/{orv}/decide',
                             data=json.dumps({'verdict': 'publish', 'decision_reason': 'Tampered sig probe'}),
                             content_type='application/json', **h_app)
            self.assertEqual((sig.status_code, sig.json()['error']['code']), (422, 'ADMISSION_GATE_INCOMPLETE'))

        # 3. Negative placeholder lock mechanism: patched placeholder blocks publish & CLI activate -> 409
        for locked_slug in LOCKED_PLACEHOLDER_SLUGS:
            with mock.patch.dict('backend.store_catalog.PRICES', {locked_slug: (300, True)}):
                dec_ph = self._verify_and_decide(c_rev, h_rev, c_app, h_app, self._submit(c_sub, h_sub, locked_slug))
                self.assertEqual((dec_ph.status_code, dec_ph.json()['error']['code']), (409, 'GATE_PRICING_PLACEHOLDER_BLOCKED'))
                self.assertEqual(StoreWorkflow.objects.get(pk=locked_slug).status, 'preparing')
                with self.assertRaisesMessage(CommandError, 'PRICE_PLACEHOLDER'):
                    call_command('store_supply_activate', locked_slug, 'listed',
                                 operator='c1a_approver', reason='Placeholder probe', confirm=True, stdout=StringIO())

        # 4. Negative permanent explicit_gap lock: ST-009 -> 422
        dec_gap = self._verify_and_decide(c_rev, h_rev, c_app, h_app, self._submit(c_sub, h_sub, EXPLICIT_GAP_SLUG))
        self.assertEqual((dec_gap.status_code, dec_gap.json()['error']['code']), (422, 'EXPLICIT_GAP_WORKFLOW_BLOCKED'))
        with self.assertRaises(ExplicitGapAdmissionBlockedError):
            verify_published_review_gate(EXPLICIT_GAP_SLUG)
        with self.assertRaisesMessage(CommandError, 'EXPLICIT_GAP_WORKFLOW_BLOCKED'):
            call_command('store_supply_activate', EXPLICIT_GAP_SLUG, 'listed',
                         operator='c1a_approver', reason='Explicit gap probe', confirm=True, stdout=StringIO())

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True)
    def test_full_13_assets_activation_access_plan_sagepack_and_instant_rollback(self):
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)
        c_sub, h_sub = self._staff_client(self.submitter)
        c_rev, h_rev = self._staff_client(self.reviewer)
        c_app, h_app = self._staff_client(self.approver)

        before_cat = self.client.get('/api/store/v1/catalog').json()
        before_counts = dict(before_cat['summary_counts']['by_supply_state'])
        before_by_slug = {it['slug']: it for it in before_cat['items']}
        for slug in ALL_13_TARGET_SLUGS:
            self.assertEqual(before_by_slug[slug]['declared_supply_state'], 'preparing', slug)

        # 1. Activate all 13 target assets (6 MVP workflows + 7 SDP-01 packs)
        review_by_slug: dict[str, str] = {}
        for slug in ALL_13_TARGET_SLUGS:
            orv = self._submit(c_sub, h_sub, slug)
            dec = self._verify_and_decide(c_rev, h_rev, c_app, h_app, orv)
            self.assertEqual(dec.status_code, 200, f'{slug}: {dec.content!r}')
            self.assertEqual(dec.json()['review']['verdict'], 'publish', slug)
            review_by_slug[slug] = orv

        # 2. Catalog delta (+13 runnable, -13 preparing), locked assets & D04-05 0 leaks
        after_cat = self.client.get('/api/store/v1/catalog').json()
        self._assert_zero_d04_05_leaks(after_cat)
        after_counts = after_cat['summary_counts']['by_supply_state']
        self.assertEqual(after_counts['runnable'], before_counts['runnable'] + 13)
        self.assertEqual(after_counts['preparing'], before_counts['preparing'] - 13)
        self.assertEqual(after_counts['explicit_gap'], before_counts['explicit_gap'])

        after_by_slug = {it['slug']: it for it in after_cat['items']}
        for slug in MVP_WORKFLOW_SLUGS:
            self.assertEqual((after_by_slug[slug]['legacy_workflow_status'], after_by_slug[slug]['declared_supply_state']), ('listed', 'runnable'), slug)
            self.assertIs(after_by_slug[slug]['pricing']['price_placeholder'], False, slug)
        for slug in (*SDP01_TOOL_SLUGS, *SDP01_KB_SLUGS):
            self.assertEqual(after_by_slug[slug]['declared_supply_state'], 'runnable', slug)
            self.assertGreaterEqual(len(after_by_slug[slug].get('competency_evidence', [])), 2, slug)
        for locked_slug in LOCKED_PLACEHOLDER_SLUGS:
            self.assertEqual(after_by_slug[locked_slug]['declared_supply_state'], 'preparing', locked_slug)
        self.assertEqual(after_by_slug[EXPLICIT_GAP_SLUG]['declared_supply_state'], 'explicit_gap')

        for slug in ('content-review', 'voc-review-radar', 'crossborder-voc-taxonomy-baseline'):
            out = StringIO()
            call_command('store_supply_activate', slug, 'listed', review_number=review_by_slug[slug],
                         operator='c1a_approver', reason='Idempotent check', confirm=True, stdout=out)
            self.assertFalse(json.loads(out.getvalue())['changed'], slug)

        # 3. AccessPlan 5 buckets + Desktop Bearer pull + Ed25519 .sagepack for all 7 packs
        web, web_headers = self._seller_web_client()
        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({
                'operating_scope': SAMPLE_SCOPE,
                'selected_slugs': [
                    {'slug': 'content-review', 'enable_automation': True},
                    'data-collect', 'ad-diagnosis', 'user-sentiment-analysis', 'voc-opportunity-insight',
                    *SDP01_TOOL_SLUGS, *SDP01_KB_SLUGS,
                ],
            }),
            content_type='application/json', **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        plan_body = plan_resp.json()
        self._assert_zero_d04_05_leaks(plan_body)
        plan_code = plan_body['access_plan']['plan_code']
        buckets = plan_body['access_plan']['sanbao_resource_mapping']
        self.assertEqual(set(buckets.keys()), {'工作流', '专家', '知识中心', '扩展', '自动化'})
        for bname in ('工作流', '专家', '知识中心', '扩展', '自动化'):
            self.assertTrue(buckets[bname], f'Bucket {bname} must be non-empty')
        for slug in SDP01_TOOL_SLUGS:
            self.assertIn(slug, buckets['扩展'])
        for slug in SDP01_KB_SLUGS:
            self.assertIn(slug, buckets['知识中心'])

        desktop_headers = self._desktop_headers()
        pull = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **desktop_headers)
        self.assertEqual(pull.status_code, 200, pull.content)
        wire_items = {it['slug']: it for it in pull.json()['envelope']['payload']['items']}

        for slug in (*SDP01_TOOL_SLUGS, *SDP01_KB_SLUGS):
            art_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{slug}', **desktop_headers)
            self.assertEqual(art_resp.status_code, 200, f'{slug}: {art_resp.content!r}')
            raw_text = art_resp.content.decode('utf-8')
            for forbidden in ('pinnedPublicKeyPem', 'publicKeyPem', 'trustSelfSigned'):
                self.assertNotIn(forbidden, raw_text)
            bundle = art_resp.json()['bundle']
            self.assertEqual(bundle['ownershipScope'], 'sage_pack')
            self.assertEqual(hashlib.sha256(canonical_json_bytes(bundle['sagepackBundle'])).hexdigest(),
                             wire_items[slug]['artifact_delivery']['artifact_sha256'])
            verified = verify_sagepack_bundle(bundle['sagepackBundle'])
            self.assertTrue(verified['ok'] and verified['signatureValid'], f'{slug}: {verified}')
            self.assertEqual(wire_items[slug]['seat_id'], SDP01_SUPPLY_ROSTER_INTERNAL[slug]['seat_id'])

        # 4. Instant circuit-breaker rollback (`listed -> preparing`) with master switch OFF
        rollback_targets = ('content-review', 'voc-review-radar', 'crossborder-voc-taxonomy-baseline')
        with override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=False):
            for slug in rollback_targets:
                out = StringIO()
                call_command('store_supply_activate', slug, 'preparing',
                             operator='c1a_approver', reason='Wave C-1A rollback drill', confirm=True, stdout=out)
                rb = json.loads(out.getvalue())
                self.assertEqual((rb['to_status'], rb['changed']), ('preparing', True), slug)
                latest = CapabilityCandidateRecord.objects.filter(slug=slug).order_by('-recorded_at', '-id').first()
                self.assertIsNotNone(latest)
                self.assertEqual(latest.admission_state, 'withdrawn', slug)

        rb_cat = self.client.get('/api/store/v1/catalog').json()
        self.assertEqual(rb_cat['summary_counts']['by_supply_state']['runnable'], before_counts['runnable'] + 10)
        self.assertEqual(rb_cat['summary_counts']['by_supply_state']['preparing'], before_counts['preparing'] - 10)
        rb_by_slug = {it['slug']: it for it in rb_cat['items']}
        for slug in rollback_targets:
            self.assertEqual(rb_by_slug[slug]['declared_supply_state'], 'preparing', slug)
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')
        for pack_slug in ('voc-review-radar', 'crossborder-voc-taxonomy-baseline'):
            rev = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{pack_slug}', **desktop_headers)
            self.assertEqual((rev.status_code, rev.json()['error']['code']), (409, 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'))

    def test_stage3_bridge_estimated_cost_cny_persisted_into_run_engine(self):
        root = tempfile.mkdtemp(prefix='sdp01-c1a-cost-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for slug in ('user-sentiment-analysis', 'voc-opportunity-insight'):
            StoreWorkflow.objects.filter(pk=slug).update(status='listed')
        grant_credits(self.account, 'purchased', 'c1a-cost-seed', '1000', timezone.now() + timedelta(days=365))

        blocks = [{
            'block_id': 'UEB-COST-01', 'source_uri_sha256': hashlib.sha256(b'cost-src-01').hexdigest(),
            'captured_at': '2026-12-28T00:00:00Z', 'content_excerpt': 'Verified bridge excerpt for cost telemetry.',
            'instruction_execution_allowed': False, 'bidi_and_html_stripped': True, 'sanitized_by_gate': 'G2',
        }]
        merkle = live_policy.compute_blocks_merkle_sha256(blocks)
        shared_scope = {'schema_version': '1.0', 'brand': ['sage_catalog'], 'market': ['US'],
                        'channel': ['amazon'], 'product': '*', 'period': {'mode': 'rolling_days', 'days': 30}, 'campaign': '*'}
        slc_doc = {
            'dataset_version_id': 'GDS-20261228-COST01', 'slice_kind': 'ReviewSlice',
            'operating_scope': copy.deepcopy(shared_scope), 'operating_scope_sha256': live_policy.canonical_sha256(shared_scope),
            'provenance_passport': {'source_evidence_grade': 'L3_live_single'}, 'scope_isolation': {'isolation_level': 'L3'},
            'untrusted_evidence_blocks': copy.deepcopy(blocks), 'merkle_sha256': merkle,
        }

        def _handler(req: httpx.Request) -> httpx.Response:
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/resolve':
                return httpx.Response(200, json={
                    'record_type': 'resolve_or_collect_sync_hit', 'http_status': 200,
                    'dataset_version_id': 'GDS-20261228-COST01', 'slice_kind': 'ReviewSlice',
                    'merkle_sha256': merkle, 'sample_count': 36, 'cache_disposition': 'fresh_lake_hit', 'estimated_cost_cny': '0.000000',
                })
            if req.method == 'POST' and req.url.path == '/api/sage-bridge/v1/workflows/resolve-bundle':
                return httpx.Response(200, json={
                    'record_type': 'workflow_evidence_bundle', 'bundle_id': 'WEB-SYN-COST01',
                    'workflow_profile': 'voc-opportunity-insight', 'bundle_merkle_sha256': hashlib.sha256(b'cost-bundle').hexdigest(),
                    'actual_total_cost_cny': '0.000000',
                    'slice_refs': [{'dataset_version_id': 'GDS-20261228-COST01', 'slice_kind': 'ReviewSlice',
                                    'merkle_sha256': merkle, 'record_count': 36, 'cache_disposition': 'fresh_lake_hit'}],
                })
            if req.method == 'GET' and req.url.path == '/api/sage-bridge/v1/slices/ReviewSlice/GDS-20261228-COST01':
                return httpx.Response(200, json=slc_doc)
            return httpx.Response(404)

        def _factory(**kwargs):
            async def _wrapped(request: httpx.Request) -> httpx.Response:
                return _handler(request)
            return SDP01BridgeClient(
                base_url='https://bridge.synthetic.invalid', bearer_token='syn-key',
                hmac_secret='syn-secret-0123456789abcdef', mode='sdp01_live_primary',
                billing_account_id=kwargs.get('billing_account_id'), transport=httpx.MockTransport(_wrapped),
            )

        live_cfg = {
            'STORE_FILE_ROOT': Path(root), 'STORE_DATA_SUBSTRATE_MODE': 'sdp01_live_primary',
            'SAGE_BRIDGE_BASE_URL': 'https://bridge.synthetic.invalid',
            'SAGE_BRIDGE_API_KEY': 'syn-key', 'SAGE_BRIDGE_HMAC_SECRET': 'syn-secret-0123456789abcdef',
        }
        with override_settings(**live_cfg), mock.patch.object(adapter, 'build_bridge_client', side_effect=_factory):
            for slug in ('user-sentiment-analysis', 'voc-opportunity-insight'):
                q = store_runs.create_quote(self.account, slug, source='web', user=self.seller,
                                            product_ref='https://www.amazon.com/dp/SYN0000104', review_window_days=90)
                run, _ = store_runs.start_run(self.account, q.code, user=self.seller)
                for _ in range(5):
                    run.refresh_from_db()
                    if run.state in store_runs.TERMINAL:
                        break
                    store_runs.advance(run.pk, force=True)
                run.refresh_from_db()
                self.assertEqual(run.state, 'delivered', slug)
                self.assertEqual(run.engine.get('estimated_cost_cny'), '0.000000', slug)
                self.assertEqual(run.engine.get('source_evidence_grade'), 'L3_live_single', slug)
