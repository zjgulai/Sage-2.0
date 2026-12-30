"""Phase B-1A kilo-scale catalog search, lazy skill pack index, and starter-packs API tests."""
from __future__ import annotations

import copy
from pathlib import Path
import time
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from . import store_v2_wave2_bundles
from .models import BillingAccount, Membership
from .store_v2_serializers import scan_seller_payload_leaks
from .store_v2_skill_packs import (
    ALLOWED_CHANNELS,
    ALLOWED_SKILL_CATEGORIES,
    ALLOWED_SKILL_LAYERS,
    ISO_3166_ALPHA2,
    _to_registry_entry,
    _validate_meta,
    build_data_driven_skill_bundle,
    clear_skill_packs_cache,
    get_skill_pack_roster_internal,
    load_skill_pack_entries,
)
from .store_v2_skill_packs_tests import CANARY_SLUG, _create_active_subscription_period, _run_batch_cmd
from .store_v2_wave2_bundles import (
    build_artifact_delivery_descriptor,
    build_wave2_knowledge_bundle_payload,
    reset_ephemeral_test_signing_key,
    verify_sagepack_bundle,
)

EXPECTED_FACET_KEYS = frozenset({
    'by_kind', 'by_supply_state', 'by_biz_domain', 'by_plan_tier',
    'by_channel', 'by_market', 'by_skill_layer', 'by_seat_role',
})
EXPECTED_CATEGORY_KEYS = [
    '3c_electronics', 'bulky_home', 'beauty_personal_care', 'kids_pets', 'apparel_footwear',
]


class StoreV2KiloCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.staff_a = user_model.objects.create_user(username='kilo_sub', email='ksub@example.test', is_staff=True)
        cls.staff_b = user_model.objects.create_user(username='kilo_ver', email='kver@example.test', is_staff=True)
        cls.staff_c = user_model.objects.create_user(username='kilo_dec', email='kdec@example.test', is_staff=True)
        cls.pro_user = user_model.objects.create_user(username='kilo_pro', email='kpro@example.test')
        cls.ultra_user = user_model.objects.create_user(username='kilo_ultra', email='kultra@example.test')
        cls.pro_account = BillingAccount.objects.create(kind='business', name='Kilo Pro 测试店')
        cls.ultra_account = BillingAccount.objects.create(kind='business', name='Kilo Ultra 测试店')
        pro_m = Membership.objects.create(account=cls.pro_account, user=cls.pro_user, role='owner', is_active=True)
        ultra_m = Membership.objects.create(account=cls.ultra_account, user=cls.ultra_user, role='owner', is_active=True)
        _create_active_subscription_period(cls.pro_account, cls.pro_user, pro_m, plan_code='pro')
        _create_active_subscription_period(cls.ultra_account, cls.ultra_user, ultra_m, plan_code='ultra')

    def _logged_client(self, user, account: BillingAccount) -> tuple[Client, dict[str, str]]:
        client = Client()
        client.force_login(user)
        sess = client.session
        sess['active_account_id'] = str(account.pk)
        sess.save()
        return client, {'HTTP_X_BILLING_ACCOUNT': str(account.pk)}

    def test_compact_catalog_sql_budget_payload_size_facets_and_zero_leaks(self):
        for label, user, acc in (('pro', self.pro_user, self.pro_account), ('ultra', self.ultra_user, self.ultra_account)):
            client, hdrs = self._logged_client(user, acc)
            with CaptureQueriesContext(connection) as queries:
                resp = client.get('/api/store/v1/catalog?view=compact&page_size=24', **hdrs)
            self.assertEqual(resp.status_code, 200, (label, resp.content))
            raw_bytes = len(resp.content)
            self.assertLessEqual(len(queries), 10, f'{label} compact SQL={len(queries)}')
            self.assertLess(raw_bytes, 50_000, f'{label} compact bytes={raw_bytes}')
            body = resp.json()
            self.assertEqual(scan_seller_payload_leaks(body), [])
            self.assertEqual(set(body['facets'].keys()), EXPECTED_FACET_KEYS)
            self.assertNotIn('composition_previews', body)
            self.assertEqual(len(body['items']), 24)
            for item in body['items']:
                for heavy in ('gates_7d', 'deliverable_anatomy', 'negative_boundaries', 'composition_previews'):
                    self.assertNotIn(heavy, item)
                self.assertEqual(set(item['capability_graph'].keys()), {'l1_domain', 'l1_domain_zh', 'l1_domain_en', 'l2_value_stream'})
                self.assertEqual(set(item['pricing'].keys()), {'billing_mode', 'unit_price_credits', 'display_text', 'trial_available'})
                self.assertEqual(set(item['workspace_reuse'].keys()), {'evaluated', 'reused_count', 'delta_count'})
                self.assertIn('supported_operating_scope', item)
                self.assertIn('runtime_gate_state', item)
                self.assertIn('skill_layer', item)
                self.assertIn('category', item)
            for role_key in body['facets']['by_seat_role']:
                self.assertFalse(role_key.upper().startswith(('AGT-', 'MGT-', 'EXT-', 'SPECIALIST-SEAT')))

    def test_seat_role_anti_probing_alias_and_faceted_filters(self):
        client = Client()
        for probe in ('AGT-006', 'agt-006', 'MGT-001', 'EXT-001', 'specialist-seat-01', 'BAD_ROLE'):
            with self.subTest(probe=probe):
                r = client.get('/api/store/v1/catalog', {'view': 'compact', 'seat_role': probe})
                self.assertEqual((r.status_code, r.json()['error']['code']), (422, 'INVALID_REQUEST'))

        alias_resp = client.get('/api/store/v1/catalog', {'view': 'compact', 'seat_role': 'amazon-business-director'})
        self.assertEqual(alias_resp.status_code, 200, alias_resp.content)
        alias_items = alias_resp.json()['items']
        self.assertGreaterEqual(len(alias_items), 4)
        self.assertTrue(all(item.get('seat_role') == 'amazon-store-operator' for item in alias_items))

        # Multi-domain, pf-*, interface_l4 l1/l2, shopify_dtc compat, category, plan_tier, skill_layer
        for qs in (
            {'view': 'compact', 'biz_domain': '4,8'},
            {'view': 'compact', 'problem_family': 'pf-compliance-audit'},
            {'view': 'compact', 'interface_l4': 'l2'},
            {'view': 'compact', 'interface_l4': 'l1'},
            {'view': 'compact', 'platform': 'shopify_dtc'},
            {'view': 'compact', 'category': '3c_electronics'},
            {'view': 'compact', 'category': '3c-electronics'},
            {'view': 'compact', 'plan_tier': 'ultra', 'skill_layer': 'atomic'},
        ):
            r = client.get('/api/store/v1/catalog', qs)
            self.assertEqual(r.status_code, 200, (qs, r.content))
            self.assertGreater(r.json()['pagination']['total_items'], 0, qs)
            self.assertEqual(scan_seller_payload_leaks(r.json()), [])

        self.assertEqual(client.get('/api/store/v1/catalog', {'view': 'compact', 'page_size': '301'}).status_code, 422)
        self.assertEqual(client.get('/api/store/v1/catalog', {'view': 'compact', 'category': 'unknown_cat'}).status_code, 422)

    @override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True, STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False)
    def test_starter_packs_three_axis_contract_size_latency_and_tier_counts(self):
        admit = _run_batch_cmd(
            '--submitter-id', str(self.staff_a.pk), '--verifier-id', str(self.staff_b.pk),
            '--decider-id', str(self.staff_c.pk), '--batch', 'batch1', '--confirm',
        )
        self.assertTrue(admit['ok'])

        client, hdrs = self._logged_client(self.pro_user, self.pro_account)
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as queries:
            resp = client.get('/api/store/v1/catalog/starter-packs', **hdrs)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertLessEqual(len(queries), 5, f'starter-packs SQL={len(queries)}')
        self.assertLess(len(resp.content), 100_000, f'starter-packs bytes={len(resp.content)}')
        self.assertLess(elapsed_ms, 500.0)

        body = resp.json()
        self.assertEqual(scan_seller_payload_leaks(body), [])
        self.assertEqual(body['current_plan_tier'], 'pro')
        self.assertEqual(body['counts'], {'scenario_packs': 20, 'seat_roles': 53, 'category_packs': 5})
        self.assertEqual((len(body['scenario_packs']), len(body['seat_roles']), len(body['category_packs'])), (20, 53, 5))
        self.assertEqual([c['category_key'] for c in body['category_packs']], EXPECTED_CATEGORY_KEYS)
        for role in body['seat_roles']:
            self.assertNotIn('seat_id', role)
            self.assertLessEqual(len(role['installable_slugs']), 64)
            self.assertLessEqual(len(role['preview_skills']), 8)
        for pack in (*body['scenario_packs'], *body['category_packs']):
            self.assertLessEqual(len(pack['installable_slugs']), 24)
            self.assertLessEqual(len(pack['preview_skills']), 8)

        en_resp = client.get('/api/store/v1/catalog/starter-packs?lang=en&axis=category', **hdrs)
        self.assertEqual(en_resp.status_code, 200)
        self.assertEqual((len(en_resp.json()['scenario_packs']), len(en_resp.json()['seat_roles']), len(en_resp.json()['category_packs'])), (0, 0, 5))
        self.assertEqual(client.post('/api/store/v1/catalog/starter-packs', **hdrs).status_code, 405)

    def test_lazy_index_no_body_reads_meta_schema_and_bundle_caches(self):
        self.assertEqual(len(ISO_3166_ALPHA2), 249)
        for invalid_code in ('UK', 'EU', 'GLOBAL'):
            self.assertNotIn(invalid_code, ISO_3166_ALPHA2)

        # Startup scan reads ONLY meta.json, never SKILL.md / rubric.json body
        orig_read_text = Path.read_text
        body_reads: list[str] = []

        def _guarded_read_text(path_obj: Path, *args, **kwargs):
            if path_obj.name != 'meta.json':
                body_reads.append(path_obj.name)
            return orig_read_text(path_obj, *args, **kwargs)

        clear_skill_packs_cache()
        with mock.patch.object(Path, 'read_text', _guarded_read_text):
            entries = load_skill_pack_entries()
            roster = get_skill_pack_roster_internal()
        self.assertGreaterEqual(len(entries), 438)
        self.assertEqual(len(roster), len(entries))
        self.assertEqual(body_reads, [])
        self.assertEqual(roster[CANARY_SLUG]['skill_layer'], 'atomic')
        self.assertEqual(roster[CANARY_SLUG]['category'], 'general')

        # Lazy on-demand read populates bundle files cleanly without mutation leakage
        bundle = build_data_driven_skill_bundle(CANARY_SLUG, '')
        self.assertIsNotNone(bundle)
        self.assertEqual([f['path'] for f in bundle['files']], ['SKILL.md', 'rubric.json'])

        # Meta schema positive + negative checks (optional keys, ISO-3166 markets, channels)
        canary = next(e for e in entries if e['slug'] == CANARY_SLUG)
        tr = canary['_internal_trace_meta']
        base_meta = {
            'slug': CANARY_SLUG, 'asset_kind': 'skill', 'sanbao_bucket': '扩展',
            'pinned_version': canary['versions']['solution_release_version'],
            'capability_standard_version': canary['versions']['capability_standard_version'],
            'engine_interface_version': canary['versions']['engine_interface_version'],
            'permission_tier': 'read_only', 'automation_slot': False, 'billing_mode': 'included_with_workspace',
            'unit_price_credits': 0, 'min_plan_tier': 'free', 'static_supply_state': 'preparing',
            'biz_domain_id': canary['biz_domain_id'], 'problem_family': canary['problem_family'],
            'interface_l4': canary['interface_l4'], 'channels': ['amazon', 'shopify_dtc', 'walmart'],
            'markets': ['US', 'DE', 'GB'], 'fixture_ref': canary['fixture_ref'], 'clause_prefix': 'C-',
            'name_zh': canary['name_zh'], 'name_en': canary['name_en'],
            'summary_zh': canary['summary_zh'], 'summary_en': canary['summary_en'],
            'not_done_zh': canary['not_done_zh'], 'not_done_en': canary['not_done_en'],
            'graph': {k: canary[k] for k in ('l2_zh', 'l2_en', 'l3_zh', 'l3_en', 'l4_zh', 'l4_en')},
            'delivery': {'seat_id': tr['seat_id'], 'duty_slot_ids': list(tr['duty_slot_ids']), 'knowledge_evidence_tier': tr['kb_tier_code'], 'half_life_days': tr['half_life_days']},
            '_internal_trace_meta': {'store_id': tr['store_id'], 'ssl_id': tr['ssl_id'], 'wp_id': tr['wp_id'], 'soul_capability_ids': list(tr['soul_capability_ids']), 'batch': 'batch1'},
            'skill_layer': 'channel_market', 'category': '3c_electronics',
        }
        reg = _to_registry_entry(_validate_meta(CANARY_SLUG, copy.deepcopy(base_meta)))
        self.assertEqual((reg['skill_layer'], reg['category'], reg['markets']), ('channel_market', '3c_electronics', ['US', 'DE', 'GB']))
        self.assertTrue(ALLOWED_SKILL_LAYERS and ALLOWED_SKILL_CATEGORIES and ALLOWED_CHANNELS)

        for field, bad_val, expected_err in (
            ('markets', ['UK'], 'SKILL_PACK_MARKETS_INVALID'),
            ('markets', ['EU'], 'SKILL_PACK_MARKETS_INVALID'),
            ('markets', ['GLOBAL'], 'SKILL_PACK_MARKETS_INVALID'),
            ('markets', ['us'], 'SKILL_PACK_MARKETS_INVALID'),
            ('markets', [], 'SKILL_PACK_MARKETS_INVALID'),
            ('markets', ['US', 'US'], 'SKILL_PACK_MARKETS_INVALID'),
            ('channels', ['unknown_mp'], 'SKILL_PACK_CHANNELS_INVALID'),
            ('skill_layer', 'super_layer', 'SKILL_PACK_SKILL_LAYER_INVALID'),
            ('category', 'invalid_cat', 'SKILL_PACK_CATEGORY_INVALID'),
            ('unexpected_extra_key', 'x', 'SKILL_PACK_META_UNKNOWN_KEYS'),
        ):
            bad_meta = copy.deepcopy(base_meta)
            bad_meta[field] = bad_val
            with self.subTest(field=field, bad_val=bad_val):
                with self.assertRaises(ValueError) as ctx:
                    _validate_meta(CANARY_SLUG, bad_meta)
                self.assertIn(expected_err, str(ctx.exception))

        # Artifact SHA-256 & verification key caches populate and reset together
        reset_ephemeral_test_signing_key()
        desc = build_artifact_delivery_descriptor(CANARY_SLUG, 'skill', '')
        self.assertEqual(len(desc['artifact_sha256']), 64)
        kb = build_wave2_knowledge_bundle_payload('platform-general-compliance-pack', '1.2.0')
        self.assertTrue(verify_sagepack_bundle(kb['sagepackBundle'])['ok'])
        self.assertGreaterEqual(store_v2_wave2_bundles._cached_skill_artifact_sha256.cache_info().currsize, 1)
        self.assertGreaterEqual(store_v2_wave2_bundles._resolve_verification_public_key.cache_info().currsize, 1)
        reset_ephemeral_test_signing_key()
        self.assertEqual(store_v2_wave2_bundles._cached_skill_artifact_sha256.cache_info().currsize, 0)
        self.assertEqual(store_v2_wave2_bundles._resolve_verification_public_key.cache_info().currsize, 0)
