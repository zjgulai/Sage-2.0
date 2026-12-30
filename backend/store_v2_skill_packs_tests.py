"""Wave S-2A declarative skill pack registry, invariants, tier policy, and batch admission tests."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta
import hashlib
from io import StringIO
import json
import os
from unittest import mock
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth, store_v2_wave2_bundles
from .commerce.models import Order, PaidSeat, ProductVersion, Quote, Subscription, SubscriptionPeriod
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import CapabilityCandidateRecord, CompetencyEvidenceRecord
from .models import AuditEvent, BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord
from .store_skill_pack_invariants import (
    scan_skill_files_ast_and_redaction,
    verify_declarative_skill_admission_invariants,
)
from .store_v2_registry import ASSET_REGISTRY, REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_skill_packs import build_data_driven_skill_bundle, get_skill_pack_roster_internal, load_skill_pack_entries
from .store_v2_supply_admission import OfficialReviewPublishRequiredError, execute_supply_state_transition
from .store_v2_wave2_bundles import (
    build_artifact_delivery_descriptor, build_wave2_skill_bundle_payload,
    canonical_json_bytes, reset_ephemeral_test_signing_key,
)

CANARY_SLUG = 'customer-review-evidence-audit'
SAMPLE_SCOPE = {
    'schema_version': '1.0',
    'brand': ['lute_home_demo'],
    'market': ['US'],
    'channel': ['amazon', 'shopify'],
    'product': ['SYN0000101'],
    'period': {'mode': 'rolling_days', 'days': 30},
    'campaign': 'none',
}
FORBIDDEN_WIRE_KEYS = frozenset({
    'min_plan_tier', 'required_plan_tier', 'tier_unlocked', 'duty_slot_id', 'wr_level',
})
EXPECTED_PLAN_PAYLOAD_KEYS = frozenset({
    'schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'created_by_user_id',
    'issued_at', 'expires_at', 'max_permission_tier', 'operating_scope', 'operating_scope_sha256',
    'sanbao_resource_mapping', 'items',
})


def _create_active_subscription_period(
    account: BillingAccount, owner, member: Membership, *, plan_code: str = 'pro'
) -> SubscriptionPeriod:
    now = timezone.now()
    product = ProductVersion.objects.create(
        code=plan_code, version=1, kind='subscription', audience='business',
        billing_cycle='monthly', currency='CNY', unit_amount_minor=19900,
        entitlements={'tier': plan_code}, state='active', effective_at=now - timedelta(days=1),
    )
    quote = Quote.objects.create(
        account=account, product=product, snapshot={'code': plan_code},
        amount_minor=19900, currency='CNY', expires_at=now + timedelta(days=1),
    )
    order = Order.objects.create(
        account=account, created_by=owner, quote=quote,
        idempotency_key=f'ord-{uuid.uuid4().hex}', request_hash='a' * 64,
        snapshot={'code': plan_code}, amount_minor=19900, currency='CNY',
        status='paid', paid_at=now - timedelta(hours=1),
    )
    sub = Subscription.objects.create(
        account=account, initial_order=order, original_anchor=now - timedelta(days=1),
        billing_timezone='UTC', calendar_rule_version='v1', billing_cycle='monthly',
        mandate={'type': 'test'}, auto_renew=False,
    )
    seat = PaidSeat.objects.create(subscription=sub, position=1, membership=member)
    return SubscriptionPeriod.objects.create(
        subscription=sub, order=order, cycle_index=0,
        starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=29),
        snapshot={'code': plan_code, 'seat_quantity': 1, 'seat_ids': [str(seat.pk)]},
    )


def _run_batch_cmd(*args: str) -> dict:
    out = StringIO()
    call_command('store_skill_batch_admit', *args, stdout=out)
    return json.loads(out.getvalue())


class StoreV2SkillPacksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='sk_sub', email='sk_sub@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='sk_ver', email='sk_ver@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='sk_dec', email='sk_dec@example.test', is_staff=True)
        cls.owner = user_model.objects.create_user(username='sk_owner', email='sk_owner@example.test')
        cls.pro_owner = user_model.objects.create_user(username='sk_pro', email='sk_pro@example.test')
        cls.plus_owner = user_model.objects.create_user(username='sk_plus', email='sk_plus@example.test')
        for sub, usr in (('sk-owner-sub', cls.owner), ('sk-pro-sub', cls.pro_owner), ('sk-plus-sub', cls.plus_owner)):
            ExternalIdentity.objects.create(issuer=ISSUER, subject=sub, user=usr)
        cls.account = BillingAccount.objects.create(kind='business', name='Skill Free 测试店')
        cls.pro_account = BillingAccount.objects.create(kind='business', name='Skill Pro 测试店')
        cls.plus_account = BillingAccount.objects.create(kind='business', name='Skill Plus 测试店')
        Membership.objects.create(account=cls.account, user=cls.owner, role='owner', is_active=True)
        for acc, usr, tier in ((cls.pro_account, cls.pro_owner, 'pro'), (cls.plus_account, cls.plus_owner, 'pro_plus')):
            _create_active_subscription_period(acc, usr, Membership.objects.create(account=acc, user=usr, role='owner', is_active=True), plan_code=tier)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-sk', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        fetch_patch.start()
        self.addCleanup(fetch_patch.stop)
        env_patch = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
            'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
            'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
            'SAGE_DESKTOP_STORE_SCOPE': 'desktop.store',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _web_client(self, user, account: BillingAccount) -> tuple[Client, dict[str, str]]:
        web = Client(enforce_csrf_checks=True)
        web.force_login(user)
        sess = web.session
        sess['active_account_id'] = str(account.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

    def _desktop_headers(self, subject: str, account: BillingAccount) -> dict[str, str]:
        now = int(timezone.now().timestamp())
        token = sign({
            'iss': ISSUER, 'aud': [AUDIENCE], 'sub': subject, 'client_id': CLIENT_ID,
            'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10,
        }, self.rsa_key, 'rsa-sk')
        return {'HTTP_AUTHORIZATION': f'Bearer {token}', 'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

    def test_catalog_pagination_detail_and_zero_d04_05_leaks(self):
        client = Client()
        S1_S4_BATCHES = {'batch1', 'batch2a', 'batch2b', 'batch3a', 'batch3b', 'batch4a', 'batch4b'}
        packs = load_skill_pack_entries()
        roster = get_skill_pack_roster_internal()
        self.assertGreaterEqual(len(packs), 154)
        s1_s4_roster = {s: r for s, r in roster.items() if r['batch'] in S1_S4_BATCHES}
        self.assertEqual(len(s1_s4_roster), 154)
        s1_s4_packs = [p for p in packs if p['slug'] in s1_s4_roster]
        self.assertEqual(dict(Counter(p['min_plan_tier'] for p in s1_s4_packs)), {'free': 10, 'pro': 44, 'pro_plus': 56, 'ultra': 44})
        self.assertEqual(dict(Counter(r['batch'] for r in s1_s4_roster.values())), {'batch1': 22, 'batch2a': 18, 'batch2b': 18, 'batch3a': 24, 'batch3b': 24, 'batch4a': 24, 'batch4b': 24})
        s2_rows = [r for r in roster.values() if r['batch'] in {'batch2a', 'batch2b'}]
        self.assertEqual((len(s2_rows), all(r['duty_slot_ids'] == () for r in s2_rows)), (36, True))
        allowed_calcs = {
            'gross_margin_breakeven_roas', 'first_leg_dimensional_freight',
            'listing_compliance_threshold', 'tiered_1688_procurement_quote',
        }
        self.assertTrue(all(set(r['required_calculators']) <= allowed_calcs for r in roster.values()))
        all_items, first_body, page, total_pages = [], {}, 1, 1
        while page <= total_pages:
            cat = client.get(f'/api/store/v1/catalog?page_size=300&page={page}')
            self.assertEqual(cat.status_code, 200, cat.content)
            body = cat.json()
            self.assertEqual(scan_seller_payload_leaks(body), [])
            if page == 1:
                first_body = body
                total_pages = max(1, int(body['pagination']['total_pages']))
            all_items.extend(body['items'])
            page += 1
        expected_total = len(ASSET_REGISTRY)
        self.assertEqual(first_body['summary_counts']['total'], expected_total)
        self.assertEqual(first_body['summary_counts']['by_kind']['skill'], sum(1 for e in ASSET_REGISTRY if e['asset_kind'] == 'skill'))
        self.assertEqual(len(all_items), expected_total)

        detail = client.get(f'/api/store/v1/catalog/{CANARY_SLUG}')
        self.assertEqual(detail.status_code, 200, detail.content)
        dbody = detail.json()
        self.assertEqual(scan_seller_payload_leaks(dbody), [])
        item = dbody['item']
        self.assertEqual(item['asset_kind'], 'skill')
        self.assertEqual(item['required_plan_tier'], 'free')
        self.assertIs(item['tier_unlocked'], True)
        self.assertEqual(item['declared_supply_state'], 'preparing')
        self.assertEqual(item['versions']['engine_interface_version'], 'skill-cv-v1')

    def test_invariants_accept_canary_and_reject_bad_payloads(self):
        entry = REGISTRY_BY_SLUG[CANARY_SLUG]
        ok_res = verify_declarative_skill_admission_invariants(CANARY_SLUG, entry)
        self.assertIsNotNone(ok_res)
        self.assertEqual(ok_res['slug'], CANARY_SLUG)
        self.assertEqual(ok_res['asset_kind'], 'skill')
        self.assertEqual(ok_res['key_id'], 'sage-trust-test-v1')
        self.assertEqual(ok_res['verified_files'], ['SKILL.md', 'rubric.json'])
        self.assertEqual(len(ok_res['governance_bundle_sha256']), 64)

        base_bundle = build_data_driven_skill_bundle(CANARY_SLUG, '1.0.0')
        self.assertIsNotNone(base_bundle)
        base_files = base_bundle['files']
        self.assertEqual(scan_skill_files_ast_and_redaction(base_files, entry), [])

        bad_asin = 'B' + '0' + '9X123456'
        bad_ip = '203' + '.0.113.42'
        proto_mcp = 'M' + 'CP'
        proto_rpc = 'JSON' + '-RPC'
        cases = (
            ('too_long', [{'path': 'SKILL.md', 'content': '---\nname: x\n---\n' + ('a' * 8001)}]),
            ('bad_asin', [{'path': 'SKILL.md', 'content': f'---\nname: x\n---\nCheck item {bad_asin}.'}]),
            ('traversal', [{'path': '../SKILL.md', 'content': '---\nname: x\n---\nValid body text.'}]),
            ('zero_width', [{'path': 'SKILL.md', 'content': '---\nname: x\n---\nClean\u200btext.'}]),
            ('rule24_mcp', [{'path': 'SKILL.md', 'content': f'---\nname: x\n---\nUses {proto_mcp} tool.'}]),
            ('rule24_rpc', [{'path': 'SKILL.md', 'content': f'---\nname: x\n---\nCalls {proto_rpc} endpoint.'}]),
            ('raw_ip', [{'path': 'SKILL.md', 'content': f'---\nname: x\n---\nFetch http://{bad_ip}/data.'}]),
        )
        for label, files in cases:
            with self.subTest(case=label):
                issues = scan_skill_files_ast_and_redaction(files, entry)
                self.assertTrue(issues, f'expected invariant failure for {label}')

        pack_slugs = sorted(p['slug'] for p in load_skill_pack_entries())
        sample_slugs = list(dict.fromkeys(pack_slugs[:6] + pack_slugs[-4:] + [CANARY_SLUG, 'review-topic-clustering', 'safety-distance-measure']))
        for slug in sample_slugs:
            res = verify_declarative_skill_admission_invariants(slug, REGISTRY_BY_SLUG[slug])
            self.assertIsNotNone(res, slug)
            ver = REGISTRY_BY_SLUG[slug]['versions']['solution_release_version']
            b = build_wave2_skill_bundle_payload(slug, ver)
            desc = build_artifact_delivery_descriptor(slug, 'skill', ver)
            self.assertEqual(hashlib.sha256(canonical_json_bytes(b['files'])).hexdigest(), desc['artifact_sha256'], slug)
        self.assertIsNone(verify_declarative_skill_admission_invariants('proxy-nps-confidence', REGISTRY_BY_SLUG['proxy-nps-confidence']))
        with mock.patch.dict(entry, {'permission_tier': 'write'}):
            with self.assertRaises(OfficialReviewPublishRequiredError):
                verify_declarative_skill_admission_invariants(CANARY_SLUG, entry)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_batch_admission_dry_run_sod_publish_idempotent_resume_and_rollback_lock(self):
        # 1. Dry run performs 0 DB writes
        before = (
            StoreOfficialReviewRecord.objects.count(),
            CapabilityCandidateRecord.objects.count(),
            CompetencyEvidenceRecord.objects.count(),
            AuditEvent.objects.count(),
        )
        packs = load_skill_pack_entries()
        dry = _run_batch_cmd(
            '--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk),
            '--decider-id', str(self.staff_c.pk), '--all-skill-packs', '--dry-run',
        )
        self.assertTrue(dry['dry_run'] and dry['ok'])
        self.assertEqual(dry['counts']['would_publish'], len(packs))
        self.assertEqual(before, (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count(), AuditEvent.objects.count()))

        # 2. Duplicate actor IDs fail closed; proxy-nps-confidence fails closed as explicit_gap
        with self.assertRaises(CommandError) as sod_ctx:
            _run_batch_cmd('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_a.pk), '--decider-id', str(self.staff_c.pk), '--slugs', CANARY_SLUG, '--confirm')
        self.assertIn('SEPARATION_OF_DUTIES_VIOLATION', str(sod_ctx.exception))
        gap_out = StringIO()
        with self.assertRaises(CommandError) as gap_ctx:
            call_command('store_skill_batch_admit', '--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk), '--slugs', 'proxy-nps-confidence', '--confirm', stdout=gap_out)
        self.assertIn('EXPLICIT_GAP_SKILL_BLOCKED', str(gap_ctx.exception))
        self.assertEqual(before, (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count(), AuditEvent.objects.count()))

        # 3. Real --confirm publishes canary with 3 distinct staff -> +1 review, +1 candidate, +2 evidence
        pub = _run_batch_cmd('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk), '--slugs', CANARY_SLUG, '--confirm')
        self.assertTrue(pub['ok'] and not pub['dry_run'])
        self.assertEqual(pub['counts']['published'], 1)
        self.assertEqual((StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count()), (before[0] + 1, before[1] + 1, before[2] + 2))

        detail = Client().get(f'/api/store/v1/catalog/{CANARY_SLUG}').json()
        self.assertEqual(detail['item']['declared_supply_state'], 'runnable')

        # 4. AccessPlan closed 13-key wire schema + atomic_skill_bundle artifact pull
        web, web_headers = self._web_client(self.owner, self.account)
        plan_resp = web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [CANARY_SLUG]}),
            content_type='application/json',
            **web_headers,
        )
        self.assertEqual(plan_resp.status_code, 201, plan_resp.content)
        self.assertEqual(scan_seller_payload_leaks(plan_resp.json()), [])
        plan_code = plan_resp.json()['access_plan']['plan_code']

        d_headers = self._desktop_headers('sk-owner-sub', self.account)
        pull = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **d_headers)
        self.assertEqual(pull.status_code, 200, pull.content)
        payload = pull.json()['envelope']['payload']
        self.assertEqual(set(payload.keys()), EXPECTED_PLAN_PAYLOAD_KEYS)
        self.assertFalse(FORBIDDEN_WIRE_KEYS & set(payload.keys()))
        wire_item = payload['items'][0]
        self.assertFalse(FORBIDDEN_WIRE_KEYS & set(wire_item.keys()))
        self.assertEqual(wire_item['seat_id'], 'AGT-006')
        expected_sha = wire_item['artifact_delivery']['artifact_sha256']
        self.assertEqual(wire_item['artifact_delivery']['delivery_mode'], 'atomic_skill_bundle')

        art_resp = self.client.get(
            f'/api/desktop/store/access-plans/{plan_code}/artifacts/{CANARY_SLUG}', **d_headers
        )
        self.assertEqual(art_resp.status_code, 200, art_resp.content)
        art_json = art_resp.json()
        self.assertEqual(art_json['artifact_delivery']['delivery_mode'], 'atomic_skill_bundle')
        bundle = art_json['bundle']
        self.assertNotIn('sagepackBundle', bundle)
        raw_art = art_resp.content.decode('utf-8')
        for trust_key in ('pinnedPublicKeyPem', 'publicKeyPem', 'trustSelfSigned'):
            self.assertNotIn(trust_key, raw_art)
        self.assertEqual([f['path'] for f in bundle['files']], ['SKILL.md', 'rubric.json'])
        self.assertEqual(hashlib.sha256(canonical_json_bytes(bundle['files'])).hexdigest(), expected_sha)

        # 5. --batch batch1/batch2a/batch2b --confirm publish all 58 & re-runs are idempotent
        staff_args = ('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk))
        b1 = _run_batch_cmd(*staff_args, '--batch', 'batch1', '--confirm')
        self.assertEqual((b1['ok'], b1['counts']['published'], b1['counts']['skipped_already_published'], b1['counts']['failed']), (True, 21, 1, 0))
        b2a = _run_batch_cmd(*staff_args, '--batch', 'batch2a', '--confirm')
        self.assertEqual((b2a['ok'], b2a['counts']['published'], b2a['counts']['failed']), (True, 18, 0))
        b2b = _run_batch_cmd(*staff_args, '--batch', 'batch2b', '--confirm')
        self.assertEqual((b2b['ok'], b2b['counts']['published'], b2b['counts']['failed']), (True, 18, 0))
        counts_mid = (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count())
        b2a_re = _run_batch_cmd(*staff_args, '--batch', 'batch2a', '--confirm')
        self.assertEqual((b2a_re['ok'], b2a_re['counts']['skipped_already_published'], b2a_re['counts'].get('published', 0), b2a_re['counts']['failed']), (True, 18, 0, 0))
        rerun = _run_batch_cmd(*staff_args, '--slugs', CANARY_SLUG, '--confirm')
        self.assertEqual((rerun['ok'], rerun['counts']['skipped_already_published']), (True, 1))
        self.assertEqual(counts_mid, (StoreOfficialReviewRecord.objects.count(), CapabilityCandidateRecord.objects.count(), CompetencyEvidenceRecord.objects.count()))

        # 5b. Real free/pro/pro_plus tier matrix across free, pro, and pro_plus accounts
        accts = ((0, self.owner, self.account, 'sk-owner-sub'), (1, self.pro_owner, self.pro_account, 'sk-pro-sub'), (2, self.plus_owner, self.plus_account, 'sk-plus-sub'))
        for min_rank, sk_slug in ((0, 'ad-roas-cpa-anomaly-diagnosis'), (1, 'four-axis-independent-review'), (2, 'portfolio-stop-loss-assessment')):
            for rank, usr, acc, sub in accts:
                wc, wh = self._web_client(usr, acc)
                pr = wc.post('/api/store/v1/access-plans', data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [sk_slug]}), content_type='application/json', **wh)
                if rank < min_rank:
                    self.assertEqual((pr.status_code, pr.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), (rank, sk_slug))
                else:
                    self.assertEqual(pr.status_code, 201, (rank, sk_slug, pr.content))
                    ar = self.client.get(f"/api/desktop/store/access-plans/{pr.json()['access_plan']['plan_code']}/artifacts/{sk_slug}", **self._desktop_headers(sub, acc))
                    self.assertEqual((ar.status_code, ar.json()['artifact_delivery']['delivery_mode']), (200, 'atomic_skill_bundle'), (rank, sk_slug))

        # 6. Emergency rollback (withdrawn) locks out batch re-admission
        rb = execute_supply_state_transition(
            CANARY_SLUG, 'preparing', operator='ops', reason='Emergency rollback drill', confirm=True
        )
        self.assertTrue(rb['changed'])
        out_rb = StringIO()
        with self.assertRaises(CommandError) as rb_ctx:
            call_command(
                'store_skill_batch_admit',
                '--submitter-id', str(self.staff_a.pk),
                '--verifier-id', str(self.staff_b.pk),
                '--decider-id', str(self.staff_c.pk),
                '--slugs', CANARY_SLUG,
                '--confirm',
                stdout=out_rb,
            )
        self.assertIn('WITHDRAWN_ROLLBACK_LOCKED', str(rb_ctx.exception))
        rb_receipt = json.loads(out_rb.getvalue())
        self.assertFalse(rb_receipt['ok'])
        self.assertEqual(rb_receipt['results'][0]['status'], 'blocked_withdrawn_rollback')

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_batch_resume_and_pro_tier_gating_on_access_plan_and_artifact_pull(self):
        # Open review blocks without --resume, completes with --resume (respecting SoD)
        StoreOfficialReviewRecord.objects.create(
            review_number='ORV-20261230-OPEN', candidate_slug=CANARY_SLUG, asset_kind='skill',
            capability_standard_version='1.2.0', solution_release_version='1.0.0',
            engine_interface_version='skill-cv-v1', workflow=None,
            submitted_by=self.staff_a, submission_notes='Pending test review.',
            verdict='pending_verification',
        )
        with self.assertRaises(CommandError) as open_ctx:
            _run_batch_cmd(
                '--submitter-id', str(self.staff_a.pk),
                '--verifier-id', str(self.staff_b.pk),
                '--decider-id', str(self.staff_c.pk),
                '--slugs', CANARY_SLUG,
                '--confirm',
            )
        self.assertIn('OPEN_REVIEW_EXISTS_REQUIRE_RESUME', str(open_ctx.exception))

        resumed = _run_batch_cmd(
            '--submitter-id', str(self.staff_a.pk),
            '--verifier-id', str(self.staff_b.pk),
            '--decider-id', str(self.staff_c.pk),
            '--slugs', CANARY_SLUG,
            '--confirm', '--resume',
        )
        self.assertTrue(resumed['ok'])
        self.assertTrue(resumed['results'][0]['resumed'])

        # Issue plan for free account before elevating skill tier to test artifact pull 403
        free_web, free_headers = self._web_client(self.owner, self.account)
        pre_plan = free_web.post(
            '/api/store/v1/access-plans',
            data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [CANARY_SLUG]}),
            content_type='application/json',
            **free_headers,
        )
        self.assertEqual(pre_plan.status_code, 201, pre_plan.content)
        free_plan_code = pre_plan.json()['access_plan']['plan_code']

        entry = REGISTRY_BY_SLUG[CANARY_SLUG]
        with mock.patch.dict(entry, {'min_plan_tier': 'pro'}):
            # Catalog reflects tier lock for free and unlocked for pro
            self.assertIs(
                free_web.get(f'/api/store/v1/catalog/{CANARY_SLUG}').json()['item']['tier_unlocked'],
                False,
            )
            # Free denied on POST /api/store/v1/access-plans
            denied_plan = free_web.post(
                '/api/store/v1/access-plans',
                data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [CANARY_SLUG]}),
                content_type='application/json',
                **free_headers,
            )
            self.assertEqual(
                (denied_plan.status_code, denied_plan.json()['error']['code']),
                (403, 'SUBSCRIPTION_TIER_REQUIRED'),
            )
            # Free denied on GET /api/desktop/store/access-plans/<code>/artifacts/<slug>
            denied_art = self.client.get(
                f'/api/desktop/store/access-plans/{free_plan_code}/artifacts/{CANARY_SLUG}',
                **self._desktop_headers('sk-owner-sub', self.account),
            )
            self.assertEqual(
                (denied_art.status_code, denied_art.json()['error']['code']),
                (403, 'SUBSCRIPTION_TIER_REQUIRED'),
            )

            # Pro allowed on both access-plan creation and artifact pull
            pro_web, pro_headers = self._web_client(self.pro_owner, self.pro_account)
            self.assertIs(
                pro_web.get(f'/api/store/v1/catalog/{CANARY_SLUG}').json()['item']['tier_unlocked'],
                True,
            )
            ok_plan = pro_web.post(
                '/api/store/v1/access-plans',
                data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': [CANARY_SLUG]}),
                content_type='application/json',
                **pro_headers,
            )
            self.assertEqual(ok_plan.status_code, 201, ok_plan.content)
            pro_plan_code = ok_plan.json()['access_plan']['plan_code']
            ok_art = self.client.get(
                f'/api/desktop/store/access-plans/{pro_plan_code}/artifacts/{CANARY_SLUG}',
                **self._desktop_headers('sk-pro-sub', self.pro_account),
            )
            self.assertEqual(ok_art.status_code, 200, ok_art.content)

    def test_signing_key_cache_reuses_and_resets(self):
        k1 = store_v2_wave2_bundles._resolve_signing_private_key()
        k2 = store_v2_wave2_bundles._resolve_signing_private_key()
        self.assertIs(k1[0], k2[0])
        reset_ephemeral_test_signing_key()
        k3 = store_v2_wave2_bundles._resolve_signing_private_key()
        self.assertIsNot(k1[0], k3[0])
