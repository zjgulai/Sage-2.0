"""Wave S-5B commercial tier gating, catalog pagination scale, 24-skill plan, and dynamic batch tests."""

from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
import os
from types import SimpleNamespace
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth, store_v2_wave2_bundles
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import BillingAccount, ExternalIdentity, Membership, StoreOfficialReviewRecord
from .store_skill_tier_policy import normalize_plan_tier, resolve_account_highest_plan_tier
from .store_v2_registry import ASSET_REGISTRY, REGISTRY_BY_SLUG
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_skill_packs import _to_registry_entry, _validate_meta, get_skill_pack_roster_internal, load_skill_pack_entries
from .store_v2_skill_packs_tests import (
    CANARY_SLUG, EXPECTED_PLAN_PAYLOAD_KEYS, FORBIDDEN_WIRE_KEYS,
    SAMPLE_SCOPE, _create_active_subscription_period, _run_batch_cmd,
)
from .store_v2_wave2_bundles import (
    build_wave2_skill_bundle_payload, canonical_json_bytes,
    reset_ephemeral_test_signing_key, resolve_desktop_wire_seat_id,
)


class StoreSkillCommercialTierTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='sc_sub', email='sc_sub@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='sc_ver', email='sc_ver@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='sc_dec', email='sc_dec@example.test', is_staff=True)
        cls.accounts: dict[str, tuple[object, BillingAccount, str]] = {}
        for tier in ('free', 'pro', 'pro_plus', 'ultra', 'teams'):
            sub = f'sc-{tier}-sub'
            user = user_model.objects.create_user(username=f'sc_{tier}', email=f'sc_{tier}@example.test')
            ExternalIdentity.objects.create(issuer=ISSUER, subject=sub, user=user)
            acc = BillingAccount.objects.create(kind='business', name=f'Tier {tier} 测试店')
            member = Membership.objects.create(account=acc, user=user, role='owner', is_active=True)
            if tier != 'free':
                _create_active_subscription_period(acc, user, member, plan_code=tier)
            cls.accounts[tier] = (user, acc, sub)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        reset_ephemeral_test_signing_key()
        self.keys = [public_jwk(self.rsa_key, 'rsa-sc', 'RS256')]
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

    def _staff_args(self) -> tuple[str, ...]:
        return ('--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk), '--decider-id', str(self.staff_c.pk))

    def _web_client(self, tier: str) -> tuple[Client, dict[str, str]]:
        user, acc, _ = self.accounts[tier]
        web = Client(enforce_csrf_checks=True)
        web.force_login(user)
        sess = web.session
        sess['active_account_id'] = str(acc.pk)
        sess.save()
        csrf = web.get('/api/auth/session').json()['csrf_token']
        return web, {'HTTP_X_CSRFTOKEN': csrf, 'HTTP_X_BILLING_ACCOUNT': str(acc.pk)}

    def _desktop_headers(self, tier: str) -> dict[str, str]:
        _, acc, sub = self.accounts[tier]
        now = int(timezone.now().timestamp())
        token = sign({
            'iss': ISSUER, 'aud': [AUDIENCE], 'sub': sub, 'client_id': CLIENT_ID,
            'scope': 'desktop.store', 'exp': now + 300, 'nbf': now - 10,
        }, self.rsa_key, 'rsa-sc')
        return {'HTTP_AUTHORIZATION': f'Bearer {token}', 'HTTP_X_BILLING_ACCOUNT': str(acc.pk)}

    def _post_plan(self, web: Client, hdrs: dict[str, str], slugs: list[str]):
        return web.post('/api/store/v1/access-plans', data=json.dumps({'operating_scope': SAMPLE_SCOPE, 'selected_slugs': slugs}), content_type='application/json', **hdrs)

    def test_catalog_default_page_size_bounds_and_bundle_cache_isolation(self):
        client = Client()
        default_resp = client.get('/api/store/v1/catalog')
        self.assertEqual(default_resp.status_code, 200, default_resp.content)
        default_body = default_resp.json()
        expected_total = len(ASSET_REGISTRY)
        self.assertEqual(default_body['pagination']['page_size'], 200)
        self.assertEqual(default_body['summary_counts']['total'], expected_total)
        self.assertEqual(len(default_body['items']), min(200, expected_total))

        max_resp = client.get('/api/store/v1/catalog?page_size=300')
        self.assertEqual(max_resp.status_code, 200, max_resp.content)
        self.assertEqual(max_resp.json()['pagination']['page_size'], 300)

        over_resp = client.get('/api/store/v1/catalog?page_size=301')
        self.assertEqual(over_resp.status_code, 422, over_resp.content)
        self.assertEqual(over_resp.json()['error']['code'], 'INVALID_REQUEST')

        first = build_wave2_skill_bundle_payload(CANARY_SLUG, '1.0.0')
        self.assertIsNotNone(first)
        orig_content = first['files'][0]['content']
        first['name'] = 'mutated'
        first['files'][0]['content'] = 'corrupted'
        first['files'].append({'path': 'extra.md', 'content': 'bad'})
        second = build_wave2_skill_bundle_payload(CANARY_SLUG, '1.0.0')
        self.assertEqual(second['files'][0]['content'], orig_content)
        self.assertEqual(len(second['files']), len(first['files']) - 1)
        self.assertNotEqual(second['name'], 'mutated')
        self.assertGreaterEqual(store_v2_wave2_bundles._cached_skill_bundle_tuple.cache_info().currsize, 1)
        reset_ephemeral_test_signing_key()
        self.assertEqual(store_v2_wave2_bundles._cached_skill_bundle_tuple.cache_info().currsize, 0)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_ultra_and_teams_tier_gating_normalization_and_meta_validation(self):
        cases = (
            ('ultra:1', 'ultra'), ('teams:2', 'teams'), ('ultra_annual', 'ultra'),
            ('teams_yearly', 'teams'), ('ultra_monthly', 'ultra'), ('pro_plus_annual:3', 'pro_plus'),
            ('pro-plus:1', 'pro_plus'), ('team_monthly', 'teams'), ('pro+:2', 'pro_plus'),
            ('free_yearly', 'free'), ('unknown_annual', 'free'), (None, 'free'),
        )
        for raw_code, expected in cases:
            with self.subTest(raw_code=raw_code):
                self.assertEqual(normalize_plan_tier(raw_code), expected)

        _, free_acc, _ = self.accounts['free']
        fake_periods = [
            SimpleNamespace(snapshot={'entitlements': {'tier': 'ultra'}}),
            SimpleNamespace(snapshot={'code': '  ', 'entitlements': {'tier': 'teams'}}),
        ]
        with mock.patch('backend.commerce.subscriptions.active_subscription_periods', return_value=fake_periods):
            self.assertEqual(resolve_account_highest_plan_tier(free_acc), 'ultra')
        with mock.patch(
            'backend.commerce.subscriptions.active_subscription_periods',
            return_value=[SimpleNamespace(snapshot={'code': None, 'entitlements': {'tier': 'teams'}})],
        ):
            self.assertEqual(resolve_account_highest_plan_tier(free_acc), 'teams')

        canary_rec = next(r for r in load_skill_pack_entries() if r['slug'] == CANARY_SLUG)
        trace = canary_rec['_internal_trace_meta']
        raw_meta = {
            'slug': CANARY_SLUG, 'asset_kind': 'skill', 'sanbao_bucket': '扩展',
            'pinned_version': canary_rec['versions']['solution_release_version'],
            'capability_standard_version': canary_rec['versions']['capability_standard_version'],
            'engine_interface_version': canary_rec['versions']['engine_interface_version'],
            'permission_tier': 'read_only', 'automation_slot': False, 'billing_mode': 'included_with_workspace',
            'unit_price_credits': 0, 'min_plan_tier': 'ultra', 'static_supply_state': 'preparing',
            'biz_domain_id': canary_rec['biz_domain_id'], 'problem_family': canary_rec['problem_family'],
            'interface_l4': canary_rec['interface_l4'], 'channels': list(canary_rec['channels']),
            'markets': canary_rec['markets'], 'fixture_ref': canary_rec['fixture_ref'], 'clause_prefix': 'C-',
            'name_zh': canary_rec['name_zh'], 'name_en': canary_rec['name_en'],
            'summary_zh': canary_rec['summary_zh'], 'summary_en': canary_rec['summary_en'],
            'not_done_zh': canary_rec['not_done_zh'], 'not_done_en': canary_rec['not_done_en'],
            'graph': {k: canary_rec[k] for k in ('l2_zh', 'l2_en', 'l3_zh', 'l3_en', 'l4_zh', 'l4_en')},
            'delivery': {'seat_id': trace['seat_id'], 'duty_slot_ids': list(trace['duty_slot_ids']), 'knowledge_evidence_tier': trace['kb_tier_code'], 'half_life_days': trace['half_life_days']},
            '_internal_trace_meta': {'store_id': trace['store_id'], 'ssl_id': trace['ssl_id'], 'wp_id': trace['wp_id'], 'soul_capability_ids': list(trace['soul_capability_ids']), 'batch': '  batch3a  '},
        }
        for tier in ('ultra', 'teams'):
            meta = copy.deepcopy(raw_meta)
            meta['min_plan_tier'] = tier
            entry = _to_registry_entry(_validate_meta(CANARY_SLUG, meta))
            self.assertEqual(entry['min_plan_tier'], tier)
            self.assertEqual(entry['_internal_trace_meta']['batch'], 'batch3a')
        for bad_batch in (123, None, ['batch3a']):
            meta = copy.deepcopy(raw_meta)
            meta['_internal_trace_meta']['batch'] = bad_batch
            with self.assertRaises(ValueError):
                _validate_meta(CANARY_SLUG, meta)

        admit = _run_batch_cmd(*self._staff_args(), '--slugs', CANARY_SLUG, '--confirm')
        self.assertTrue(admit['ok'])

        pre_codes: dict[str, str] = {}
        for tier in ('free', 'pro', 'pro_plus'):
            web, hdrs = self._web_client(tier)
            resp = self._post_plan(web, hdrs, [CANARY_SLUG])
            self.assertEqual(resp.status_code, 201, (tier, resp.content))
            pre_codes[tier] = resp.json()['access_plan']['plan_code']

        with mock.patch.dict(REGISTRY_BY_SLUG[CANARY_SLUG], {'min_plan_tier': 'ultra'}):
            for tier in ('free', 'pro', 'pro_plus'):
                web, hdrs = self._web_client(tier)
                item = web.get(f'/api/store/v1/catalog/{CANARY_SLUG}').json()['item']
                self.assertEqual((item['required_plan_tier'], item['tier_unlocked']), ('ultra', False), tier)
                denied_plan = self._post_plan(web, hdrs, [CANARY_SLUG])
                self.assertEqual((denied_plan.status_code, denied_plan.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), tier)
                denied_art = self.client.get(f'/api/desktop/store/access-plans/{pre_codes[tier]}/artifacts/{CANARY_SLUG}', **self._desktop_headers(tier))
                self.assertEqual((denied_art.status_code, denied_art.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), tier)
            for tier in ('ultra', 'teams'):
                web, hdrs = self._web_client(tier)
                item = web.get(f'/api/store/v1/catalog/{CANARY_SLUG}').json()['item']
                self.assertEqual((item['required_plan_tier'], item['tier_unlocked']), ('ultra', True), tier)
                ok_plan = self._post_plan(web, hdrs, [CANARY_SLUG])
                self.assertEqual(ok_plan.status_code, 201, (tier, ok_plan.content))
                plan_code = ok_plan.json()['access_plan']['plan_code']
                ok_art = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{CANARY_SLUG}', **self._desktop_headers(tier))
                self.assertEqual((ok_art.status_code, ok_art.json()['artifact_delivery']['delivery_mode']), (200, 'atomic_skill_bundle'), tier)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_batch_admit_24_skills_and_single_access_plan_closed_wire_schema(self):
        slugs_24 = sorted(get_skill_pack_roster_internal().keys())[:24]
        self.assertEqual(len(slugs_24), 24)
        admit = _run_batch_cmd(*self._staff_args(), '--slugs', ','.join(slugs_24), '--confirm')
        self.assertTrue(admit['ok'])
        self.assertEqual(admit['counts']['published'], 24)
        web, hdrs = self._web_client('ultra')
        resp = self._post_plan(web, hdrs, slugs_24)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(scan_seller_payload_leaks(resp.json()), [])
        plan_code = resp.json()['access_plan']['plan_code']
        pull = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **self._desktop_headers('ultra'))
        self.assertEqual(pull.status_code, 200, pull.content)
        payload = pull.json()['envelope']['payload']
        self.assertEqual(set(payload.keys()), EXPECTED_PLAN_PAYLOAD_KEYS)
        self.assertFalse(FORBIDDEN_WIRE_KEYS & set(payload.keys()))
        for item in payload['items']:
            self.assertFalse(FORBIDDEN_WIRE_KEYS & set(item.keys()))
        self.assertEqual(len(payload['sanbao_resource_mapping']['扩展']), 24)
        self.assertEqual(len(payload['items']), 24)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_dynamic_batch_admission_dry_run_batch3a_and_batch4b(self):
        base_roster = get_skill_pack_roster_internal()
        keys = sorted(base_roster.keys())
        candidates = [k for k in keys if base_roster[k]['batch'] not in {'batch3a', 'batch4b'}]
        patched_roster = {slug: dict(info) for slug, info in base_roster.items()}
        for slug in candidates[:2]:
            patched_roster[slug]['batch'] = 'batch3a'
        for slug in candidates[2:4]:
            patched_roster[slug]['batch'] = 'batch4b'
        expected_3a = sorted(s for s, info in patched_roster.items() if info['batch'] == 'batch3a')
        expected_4b = sorted(s for s, info in patched_roster.items() if info['batch'] == 'batch4b')
        before = StoreOfficialReviewRecord.objects.count()
        with mock.patch('backend.management.commands.store_skill_batch_admit.get_skill_pack_roster_internal', return_value=patched_roster):
            r3a = _run_batch_cmd(*self._staff_args(), '--batch', 'batch3a', '--dry-run')
            r4b = _run_batch_cmd(*self._staff_args(), '--batch', 'batch4b', '--dry-run')
        self.assertEqual((r3a['ok'], r3a['dry_run'], r3a['counts']['would_publish']), (True, True, len(expected_3a)))
        self.assertEqual([r['slug'] for r in r3a['results']], expected_3a)
        self.assertEqual((r4b['ok'], r4b['dry_run'], r4b['counts']['would_publish']), (True, True, len(expected_4b)))
        self.assertEqual([r['slug'] for r in r4b['results']], expected_4b)
        self.assertEqual(StoreOfficialReviewRecord.objects.count(), before)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_tier_s3_batch3a_batch3b_idempotent_admit_and_real_ultra_gating(self):
        staff = self._staff_args()
        roster = get_skill_pack_roster_internal()
        for batch in ('batch3a', 'batch3b'):
            expected_n = sum(1 for info in roster.values() if info['batch'] == batch)
            dry = _run_batch_cmd(*staff, '--batch', batch, '--dry-run')
            self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts']['failed']), (True, True, expected_n, 0), batch)
            pub = _run_batch_cmd(*staff, '--batch', batch, '--confirm')
            self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts']['failed']), (True, False, expected_n, 0), batch)
            re_run = _run_batch_cmd(*staff, '--batch', batch, '--confirm')
            self.assertEqual((re_run['ok'], re_run['counts']['skipped_already_published'], re_run['counts'].get('published', 0), re_run['counts']['failed']), (True, expected_n, 0, 0), batch)

        ultra_slug = 'ceo-annual-gmv-netprofit-decomposition'
        for tier in ('free', 'pro', 'pro_plus'):
            web, hdrs = self._web_client(tier)
            item = web.get(f'/api/store/v1/catalog/{ultra_slug}').json()['item']
            self.assertEqual((item['required_plan_tier'], item['tier_unlocked'], item['declared_supply_state']), ('ultra', False, 'runnable'), tier)
            denied = self._post_plan(web, hdrs, [ultra_slug])
            self.assertEqual((denied.status_code, denied.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), tier)

        for tier in ('ultra', 'teams'):
            web, hdrs = self._web_client(tier)
            item = web.get(f'/api/store/v1/catalog/{ultra_slug}').json()['item']
            self.assertEqual((item['required_plan_tier'], item['tier_unlocked'], item['declared_supply_state']), ('ultra', True, 'runnable'), tier)
            ok_plan = self._post_plan(web, hdrs, [ultra_slug])
            self.assertEqual(ok_plan.status_code, 201, (tier, ok_plan.content))
            self.assertEqual(scan_seller_payload_leaks(ok_plan.json()), [])
            plan_code = ok_plan.json()['access_plan']['plan_code']
            d_hdrs = self._desktop_headers(tier)
            pull = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **d_hdrs)
            self.assertEqual(pull.status_code, 200, pull.content)
            payload = pull.json()['envelope']['payload']
            self.assertEqual(set(payload.keys()), EXPECTED_PLAN_PAYLOAD_KEYS)
            self.assertFalse(FORBIDDEN_WIRE_KEYS & set(payload.keys()))
            wire_item = payload['items'][0]
            self.assertFalse(FORBIDDEN_WIRE_KEYS & set(wire_item.keys()))
            self.assertEqual(wire_item['seat_id'], 'AGT-001')
            expected_sha = wire_item['artifact_delivery']['artifact_sha256']
            art = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{ultra_slug}', **d_hdrs)
            self.assertEqual(art.status_code, 200, art.content)
            art_json = art.json()
            self.assertEqual(art_json['artifact_delivery']['delivery_mode'], 'atomic_skill_bundle')
            bundle = art_json['bundle']
            self.assertNotIn('sagepackBundle', bundle)
            self.assertEqual([f['path'] for f in bundle['files']], ['SKILL.md', 'rubric.json'])
            self.assertEqual(hashlib.sha256(canonical_json_bytes(bundle['files'])).hexdigest(), expected_sha)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_tier_s4_batch4a_batch4b_idempotent_admit_ultra_gating_and_53_seats(self):
        expected_seats = {f'MGT-{i:03d}' for i in range(1, 4)} | {f'AGT-{i:03d}' for i in range(1, 51)}
        covered_seats = {
            resolve_desktop_wire_seat_id(s) for s, e in REGISTRY_BY_SLUG.items()
            if e.get('asset_kind') == 'skill' and e.get('static_supply_state') != 'explicit_gap'
        }
        self.assertEqual((len(covered_seats), covered_seats), (53, expected_seats))

        staff = self._staff_args()
        roster = get_skill_pack_roster_internal()
        for batch in ('batch4a', 'batch4b'):
            expected_n = sum(1 for info in roster.values() if info['batch'] == batch)
            dry = _run_batch_cmd(*staff, '--batch', batch, '--dry-run')
            self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts']['failed']), (True, True, expected_n, 0), batch)
            pub = _run_batch_cmd(*staff, '--batch', batch, '--confirm')
            self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts']['failed']), (True, False, expected_n, 0), batch)
            re_run = _run_batch_cmd(*staff, '--batch', batch, '--confirm')
            self.assertEqual((re_run['ok'], re_run['counts']['skipped_already_published'], re_run['counts'].get('published', 0), re_run['counts']['failed']), (True, expected_n, 0, 0), batch)

        ultra_slug = 'guard-chargeback-dispute-packet'
        for tier in ('free', 'pro', 'pro_plus'):
            web, hdrs = self._web_client(tier)
            item = web.get(f'/api/store/v1/catalog/{ultra_slug}').json()['item']
            self.assertEqual((item['required_plan_tier'], item['tier_unlocked'], item['declared_supply_state']), ('ultra', False, 'runnable'), tier)
            denied = self._post_plan(web, hdrs, [ultra_slug])
            self.assertEqual((denied.status_code, denied.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), tier)

        for tier in ('ultra', 'teams'):
            web, hdrs = self._web_client(tier)
            item = web.get(f'/api/store/v1/catalog/{ultra_slug}').json()['item']
            self.assertEqual((item['required_plan_tier'], item['tier_unlocked'], item['declared_supply_state']), ('ultra', True, 'runnable'), tier)
            ok_plan = self._post_plan(web, hdrs, [ultra_slug])
            self.assertEqual(ok_plan.status_code, 201, (tier, ok_plan.content))
            self.assertEqual(scan_seller_payload_leaks(ok_plan.json()), [])
            plan_code = ok_plan.json()['access_plan']['plan_code']
            d_hdrs = self._desktop_headers(tier)
            pull = self.client.get(f'/api/desktop/store/access-plans/{plan_code}', **d_hdrs)
            self.assertEqual(pull.status_code, 200, pull.content)
            payload = pull.json()['envelope']['payload']
            self.assertEqual(set(payload.keys()), EXPECTED_PLAN_PAYLOAD_KEYS)
            self.assertFalse(FORBIDDEN_WIRE_KEYS & set(payload.keys()))
            wire_item = payload['items'][0]
            self.assertFalse(FORBIDDEN_WIRE_KEYS & set(wire_item.keys()))
            self.assertEqual(wire_item['seat_id'], 'AGT-040')
            expected_sha = wire_item['artifact_delivery']['artifact_sha256']
            art = self.client.get(f'/api/desktop/store/access-plans/{plan_code}/artifacts/{ultra_slug}', **d_hdrs)
            self.assertEqual(art.status_code, 200, art.content)
            art_json = art.json()
            self.assertEqual(art_json['artifact_delivery']['delivery_mode'], 'atomic_skill_bundle')
            bundle = art_json['bundle']
            self.assertNotIn('sagepackBundle', bundle)
            self.assertEqual([f['path'] for f in bundle['files']], ['SKILL.md', 'rubric.json'])
            self.assertEqual(hashlib.sha256(canonical_json_bytes(bundle['files'])).hexdigest(), expected_sha)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_wave_b2_rehomed_seats_and_three_page_614_catalog_scan(self):
        roster = get_skill_pack_roster_internal()
        expected_total = len(ASSET_REGISTRY)
        self.assertEqual(len(roster), 850)
        self.assertGreaterEqual(expected_total, 882)
        self.assertEqual(
            dict(Counter(REGISTRY_BY_SLUG[s]['min_plan_tier'] for s in roster)),
            {'free': 22, 'pro': 216, 'pro_plus': 300, 'ultra': 312},
        )

        rehomed_14 = {
            'ceo-org-capacity-bottleneck-audit': 'AGT-004', 'rd-8d-capa-complaint-loop': 'AGT-018',
            'rd-ecn-change-control-gate': 'AGT-011', 'scm-peak-capacity-countdown-lock': 'AGT-015',
            'crm-crisis-comms-tiered-response': 'AGT-029', 'crm-nps-referral-advocacy-loop': 'AGT-034',
            'guard-preship-fraud-order-hold': 'AGT-023', 'guard-procurement-kickback-audit': 'AGT-005',
            'data-forecast-error-bias-correction': 'AGT-016', 'data-full-funnel-attribution-cal': 'AGT-035',
            'guard-brand-registry-anticounterfeit': 'AGT-043', 'guard-chargeback-dispute-packet': 'AGT-040',
            'guard-promo-abuse-fake-order-screen': 'AGT-026', 'guard-single-source-bcp-plan': 'AGT-014',
        }
        for slug, expected_seat in rehomed_14.items():
            self.assertEqual(resolve_desktop_wire_seat_id(slug), expected_seat, slug)

        b2_seats = {
            resolve_desktop_wire_seat_id(slug) for slug, info in roster.items()
            if info['batch'].startswith('wave_b2_s')
        }
        for seat in ('AGT-012', 'AGT-038', 'AGT-046', 'AGT-047', 'AGT-049', 'AGT-050'):
            self.assertIn(seat, b2_seats, seat)

        client = Client()
        expected_pages = (expected_total + 299) // 300
        pages = [client.get(f'/api/store/v1/catalog?page_size=300&page={p}') for p in range(1, expected_pages + 1)]
        self.assertEqual([r.status_code for r in pages], [200] * expected_pages)
        bodies = [r.json() for r in pages]
        expected_counts = [min(300, expected_total - 300 * i) for i in range(expected_pages)]
        self.assertEqual([len(b['items']) for b in bodies], expected_counts)
        self.assertEqual([b['pagination']['total_pages'] for b in bodies], [expected_pages] * expected_pages)
        self.assertEqual(len({i['slug'] for b in bodies for i in b['items']}), expected_total)
        self.assertTrue(all(scan_seller_payload_leaks(b) == [] for b in bodies))

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_wave_b2_b3_b4_table_driven_batches_and_tier_gating(self):
        roster, staff = get_skill_pack_roster_internal(), self._staff_args()
        self.assertEqual(sum(s.startswith('combo-') for s in roster), 50)
        wave_specs = (
            ('wave_b2_s', 5, 28, {'free': 12, 'pro': 6, 'pro_plus': 7, 'ultra': 115}, False, True, ()),
            ('wave_b3_s', 6, 24, {'pro_plus': 134, 'ultra': 10}, True, False, (('pro_plus', 'pro'), ('ultra', 'pro_plus'))),
            ('wave_b4_s', 6, 24, {'pro': 77, 'pro_plus': 38, 'ultra': 29}, True, False, (('pro', 'free'), ('pro_plus', 'pro'), ('ultra', 'pro_plus'))),
            ('wave_b5_s', 6, 24, {'pro': 89, 'pro_plus': 3, 'ultra': 52}, True, False, (('pro', 'free'), ('pro_plus', 'pro'), ('ultra', 'pro_plus'))),
            ('wave_b6_s', 5, (25, 25, 25, 25, 24), {'pro_plus': 62, 'ultra': 62}, True, False, (('ultra', 'pro_plus', 'combo-'), ('pro_plus', 'pro', '!combo-'), ('ultra', 'pro_plus', '!combo-'))),
        )
        for prefix, n_batches, per_batch, exp_tiers, check_empty_duty, confirm_all, tier_checks in wave_specs:
            sub = {s: i for s, i in roster.items() if i['batch'].startswith(prefix)}
            batches = [f'{prefix}{n}' for n in range(1, n_batches + 1)]
            exp_b = dict(zip(batches, per_batch if isinstance(per_batch, tuple) else (per_batch,) * n_batches))
            self.assertEqual((len(sub), {b: sum(i['batch'] == b for i in sub.values()) for b in batches}), (sum(exp_b.values()), exp_b), prefix)
            if check_empty_duty:
                self.assertTrue(all(tuple(REGISTRY_BY_SLUG[s]['_internal_trace_meta']['duty_slot_ids']) == () for s in sub), prefix)
            self.assertEqual(dict(Counter(REGISTRY_BY_SLUG[s]['min_plan_tier'] for s in sub)), exp_tiers, prefix)
            for b in batches:
                dry = _run_batch_cmd(*staff, '--batch', b, '--dry-run')
                self.assertEqual((dry['ok'], dry['dry_run'], dry['counts']['would_publish'], dry['counts']['failed']), (True, True, exp_b[b], 0), b)
                if confirm_all:
                    pub = _run_batch_cmd(*staff, '--batch', b, '--confirm')
                    self.assertEqual((pub['ok'], pub['dry_run'], pub['counts']['published'], pub['counts']['failed']), (True, False, exp_b[b], 0), b)
            if tier_checks:
                samples = []
                for ok_t, deny_t, *flt in tier_checks:
                    match = (lambda s, f=flt[0]: (not s.startswith(f[1:]) if f.startswith('!') else s.startswith(f))) if flt else (lambda _: True)
                    samples.append((sorted(s for s in sub if REGISTRY_BY_SLUG[s]['min_plan_tier'] == ok_t and match(s))[0], deny_t, ok_t))
                pub = _run_batch_cmd(*staff, '--slugs', ','.join(s for s, _, _ in samples), '--confirm')
                self.assertEqual((pub['ok'], pub['counts']['published'], pub['counts']['failed']), (True, len(samples), 0), prefix)
                for slug, deny_tier, ok_tier in samples:
                    denied = self._post_plan(*self._web_client(deny_tier), [slug])
                    self.assertEqual((denied.status_code, denied.json()['error']['code']), (403, 'SUBSCRIPTION_TIER_REQUIRED'), (prefix, slug))
                    ok_plan = self._post_plan(*self._web_client(ok_tier), [slug])
                    self.assertEqual(ok_plan.status_code, 201, (prefix, slug, ok_plan.content))
                    art = self.client.get(f"/api/desktop/store/access-plans/{ok_plan.json()['access_plan']['plan_code']}/artifacts/{slug}", **self._desktop_headers(ok_tier))
                    self.assertEqual((art.status_code, art.json()['artifact_delivery']['delivery_mode']), (200, 'atomic_skill_bundle'), (prefix, slug))
