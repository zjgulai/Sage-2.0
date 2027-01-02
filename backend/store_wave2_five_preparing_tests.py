"""Tests for final 5 Wave-2 preparing assets, 3-staff admission, zero-preparing catalog, and desktop pulls."""

from __future__ import annotations

from collections import Counter
import hashlib
from io import StringIO
import json
import os
import re
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord, StoreWorkflow
from .store_v2_registry import ASSET_REGISTRY
from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks
from .store_v2_wave2_admission_tests import SAMPLE_SCOPE
from .store_v2_wave2_bundles import canonical_json_bytes, reset_ephemeral_test_signing_key, verify_sagepack_bundle

FIVE_PREPARING_SLUGS: tuple[str, ...] = (
    'creative-compliance-workbench',
    'voc-evidence-workbench',
    'category-rubric-maternity-baby',
    'multi-market-locale-glossary',
    'public-review-collector-service',
)
PLAN_ITEM_CLOSED_KEYS: frozenset[str] = frozenset({
    'slug', 'asset_kind', 'pinned_version', 'capability_standard_version',
    'engine_interface_version', 'dependency_tier', 'required', 'permission_tier',
    'sanbao_bucket', 'required_connectors', 'seat_id', 'artifact_delivery', 'automation_slot',
})
WORKBENCH_SPECS = {'creative-compliance-workbench': 'AGT-030', 'voc-evidence-workbench': 'AGT-006'}
DOWNLOADABLE_SPECS = {
    'category-rubric-maternity-baby': ('AGT-044', 'host_extension_bundle'),
    'multi-market-locale-glossary': ('AGT-028', 'host_extension_bundle'),
    'public-review-collector-service': ('AGT-006', 'signed_sagepack_archive'),
}
HEX64_RE = re.compile(r'^[0-9a-f]{64}$')


def _run_admit_cmd(*args: str) -> dict:
    out = StringIO()
    call_command('store_wave2_preparing_admit', *args, stdout=out)
    return json.loads(out.getvalue().strip())


def _sweep_compact_catalog(client: Client) -> tuple[dict, dict[str, dict]]:
    items_by_slug: dict[str, dict] = {}
    summary: dict = {}
    for page in range(1, 5):
        resp = client.get('/api/store/v1/catalog', {'view': 'compact', 'page': str(page), 'page_size': '300'})
        if resp.status_code != 200:
            raise AssertionError(f'compact catalog page {page} failed: {resp.status_code} {resp.content}')
        body = resp.json()
        if scan_seller_payload_leaks(body):
            raise AssertionError(f'seller payload leak on page {page}')
        summary = body['summary_counts']
        for item in body['items']:
            items_by_slug[item['slug']] = item
        if page >= body['pagination']['total_pages']:
            break
    return summary, items_by_slug


class StoreWave2FivePreparingAssetsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        um = get_user_model()
        cls.staff_a = um.objects.create_user(username='w2_five_sub', email='fsub@example.test', is_staff=True)
        cls.staff_b = um.objects.create_user(username='w2_five_ver', email='fver@example.test', is_staff=True)
        cls.staff_c = um.objects.create_user(username='w2_five_dec', email='fdec@example.test', is_staff=True)
        cls.owner = um.objects.create_user(username='w2_five_owner', first_name='Seller', email='fo@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='w2-five-owner-sub', user=cls.owner)
        cls.account = BillingAccount.objects.create(kind='business', name='Wave2 五资产验收测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-w2-five', 'RS256')]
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

    def _staff_args(self) -> tuple[str, ...]:
        return ('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk))

    def _desktop_headers(self) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        token = sign(
            {'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'w2-five-owner-sub', 'client_id': CLIENT_ID, 'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10},
            self.rsa_key, 'rsa-w2-five',
        )
        return {'HTTP_AUTHORIZATION': f'Bearer {token}', 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _seller_web_client(self) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        sess = web.session
        sess['active_account_id'] = str(self.account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}

    def _assert_zero_d04_05_all_24(self, value: object, *, label: str) -> None:
        self.assertEqual(len(D04_05_SELLER_SANITIZATION_RULES), 24)
        self.assertEqual(scan_seller_payload_leaks(value), [], f'{label}: scan_seller_payload_leaks failed')
        raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        for rule_id, regex in D04_05_SELLER_SANITIZATION_RULES:
            self.assertIsNone(regex.search(raw), f'{label}: D04-05 {rule_id} matched')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_pre_admission_dry_run_sod_confirm_and_idempotency(self):
        _, pre_items = _sweep_compact_catalog(self.client)
        for slug in FIVE_PREPARING_SLUGS:
            self.assertEqual(pre_items[slug]['declared_supply_state'], 'preparing', slug)

        def _counts() -> tuple[int, int, int]:
            return (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())

        base = _counts()
        dry = _run_admit_cmd(*self._staff_args(), '--dry-run')
        self.assertTrue(dry['ok'] and dry['dry_run'])
        self.assertEqual((dry['counts'].get('would_publish'), dry['counts'].get('failed')), (5, 0))
        self.assertEqual(_counts(), base)

        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'store_wave2_preparing_admit',
                '--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_a.pk),
                '--decider-id', str(self.staff_c.pk), '--dry-run', stdout=StringIO(),
            )

        first = _run_admit_cmd(*self._staff_args(), '--confirm')
        self.assertTrue(first['ok'])
        self.assertEqual((first['counts'].get('published'), first['counts'].get('failed')), (5, 0))
        after = _counts()
        self.assertEqual((after[0] - base[0], after[1] - base[1], after[2] - base[2]), (5, 5, 10))

        again = _run_admit_cmd(*self._staff_args(), '--confirm')
        self.assertTrue(again['ok'])
        self.assertEqual((again['counts'].get('skipped_already_published'), again['counts'].get('failed')), (5, 0))
        self.assertEqual(_counts(), after)

    @override_settings(
        STORE_SUPPLY_ACTIVATION_ENABLED=True,
        STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=True,
        STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False,
    )
    def test_full_store_six_pillar_zero_preparing_readiness(self):
        StoreWorkflow.objects.update(status='listed')
        five_set = set(FIVE_PREPARING_SLUGS)
        CapabilityCandidateRecord.objects.bulk_create([
            CapabilityCandidateRecord(
                candidate_ref=f'cand-wf9a-{e["slug"]}', asset_kind=e['asset_kind'], slug=e['slug'],
                capability_standard_version=e['versions']['capability_standard_version'],
                solution_release_version=e['versions']['solution_release_version'],
                engine_interface_version=e['versions']['engine_interface_version'],
                admission_state='published', manifest_sha256='0' * 64, published_review_ref='ORV-20270102-TEST01',
            )
            for e in ASSET_REGISTRY if e['static_supply_state'] == 'preparing' and e['slug'] not in five_set
        ])
        receipt = _run_admit_cmd(*self._staff_args(), '--confirm')
        self.assertEqual((receipt['ok'], receipt['counts'].get('published'), receipt['counts'].get('failed')), (True, 5, 0))

        summary, items_by_slug = _sweep_compact_catalog(self.client)
        expected_total = len(ASSET_REGISTRY)
        expected_gaps = sum(1 for e in ASSET_REGISTRY if e['static_supply_state'] == 'explicit_gap')
        expected_runnable_by_kind = Counter(e['asset_kind'] for e in ASSET_REGISTRY if e['static_supply_state'] != 'explicit_gap')
        self.assertEqual((summary['total'], len(items_by_slug)), (expected_total, expected_total))
        self.assertEqual(summary['by_supply_state'], {'runnable': expected_total - expected_gaps, 'preparing': 0, 'explicit_gap': expected_gaps})
        runnable_by_kind = Counter(it['asset_kind'] for it in items_by_slug.values() if it['declared_supply_state'] == 'runnable')
        self.assertEqual(dict(runnable_by_kind), dict(expected_runnable_by_kind))
        self.assertTrue(all(v > 0 for v in runnable_by_kind.values()))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_access_plan_issuance_and_desktop_artifact_pull_for_five_assets(self):
        self.assertTrue(_run_admit_cmd(*self._staff_args(), '--confirm')['ok'])

        web, web_headers = self._seller_web_client()
        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': list(FIVE_PREPARING_SLUGS)}),
            content_type='application/json', **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        self.assertEqual(scan_seller_payload_leaks(plan_resp.json()), [])
        plan_code = plan_resp.json()['access_plan']['plan_code']

        desktop_headers = self._desktop_headers()
        pull_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **desktop_headers)
        self.assertEqual(pull_resp.status_code, 200, pull_resp.content)
        wire_items_list = pull_resp.json()['envelope']['payload']['items']
        for item in wire_items_list:
            keys = frozenset(item.keys())
            self.assertLessEqual(keys, PLAN_ITEM_CLOSED_KEYS, item.get('slug'))
            self.assertTrue((PLAN_ITEM_CLOSED_KEYS - {'automation_slot', 'seat_id', 'artifact_delivery'}).issubset(keys))
        wire_by_slug = {it['slug']: it for it in wire_items_list}
        for slug in FIVE_PREPARING_SLUGS:
            self.assertTrue((PLAN_ITEM_CLOSED_KEYS - {'automation_slot'}).issubset(wire_by_slug[slug].keys()), slug)

        for slug, expected_seat in WORKBENCH_SPECS.items():
            item, delivery = wire_by_slug[slug], wire_by_slug[slug]['artifact_delivery']
            self.assertEqual(
                (item['seat_id'], delivery['delivery_mode'], delivery['signature_alg'], delivery['requires_host_restart']),
                (expected_seat, 'claim_check_workbench', 'none_remote_ref', False),
            )
            self.assertNotIn('artifact_sha256', delivery)
            self.assertEqual(self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{slug}', **desktop_headers).status_code, 404)

        for slug, (expected_seat, expected_mode) in DOWNLOADABLE_SPECS.items():
            item, delivery = wire_by_slug[slug], wire_by_slug[slug]['artifact_delivery']
            self.assertEqual(
                (item['seat_id'], delivery['delivery_mode'], delivery['signature_alg'], delivery['requires_host_restart']),
                (expected_seat, expected_mode, 'ed25519', False),
            )
            self.assertRegex(delivery['artifact_sha256'], HEX64_RE)

            art_resp = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{slug}', **desktop_headers)
            self.assertEqual(art_resp.status_code, 200, (slug, art_resp.content))
            art_body = art_resp.json()
            bundle = art_body['bundle']
            for forbidden in ('files', 'manifest', 'contributes'):
                self.assertNotIn(forbidden, bundle, (slug, forbidden))
            sagepack = bundle['sagepackBundle']
            verified = verify_sagepack_bundle(sagepack)
            self.assertEqual((verified.get('ok'), verified.get('signatureValid')), (True, True), (slug, verified))
            self.assertEqual(hashlib.sha256(canonical_json_bytes(sagepack)).hexdigest(), delivery['artifact_sha256'], slug)
            self._assert_zero_d04_05_all_24(art_body, label=f'response:{slug}')
            for inner in verified['files']:
                self._assert_zero_d04_05_all_24(inner['path'], label=f'path:{slug}:{inner["path"]}')
                self._assert_zero_d04_05_all_24(inner['content'], label=f'file:{slug}:{inner["path"]}')
