"""Sage Store v2 M2 automated verification suite (TKT-05 & TKT-06).

Covers:
1. Declarative 6-class Catalog API (/api/store/v1/catalog & /api/store/v1/catalog/<slug>):
   - Real-time DB StoreWorkflow fusion (6 executor-wired + 2 pure-registry workflows)
   - 5 Wave-2 asset classes + 3+50 specialist templates + 3 scenario solution bundles
   - Facet filtering (biz_domain 1..10, problem_family, asset_type, platform,
     supply_state, interface_l4, q, page, page_size)
   - Strict declared_supply_state vs runtime_gate_state separation (zero false green / runnable)
   - 7-dimension gates with mandatory (blocker_reason, owner_role, remediation_action)
   - D04-05 & store-ui.cjs server-side physical stripping of trace_meta & internal codes
2. Sanitized Gap Feedback & 3-State Public Registry (/api/store/v1/gaps/*):
   - CSRF enforcement, 3-way route guard (only unsupplied persists), attach_enterprise_data=False
     & sanitized_ack=True, Clean-Room 6D OperatingScope validation
   - Sensitive data regex circuit breaker (Amazon ASIN, secrets/tokens, email, phone,
     local absolute paths, forbidden provenance terms) with zero plaintext logging
   - 24h client_request_id idempotent replay (200 OK), conflict detection (409),
     race-condition IntegrityError recovery, and GET /feedback/<id> actor-scoped lookup
   - Public 3-state registry (accepted, evaluating, not_undertaken with non-empty boundary_reason)
3. Internal Official Supply Review API (/api/store/internal/official/*):
   - is_staff permission lock (403 for anonymous & non-staff tenant owners)
   - Row-locked 3-role Separation of Duties (producer != verifier != publisher -> 409)
   - Five hard admission gates check before publish (-> 422 ADMISSION_GATE_INCOMPLETE)
   - Placeholder price listing safety guard & full 3-staff submit -> verify -> publish / not_undertaken lifecycle
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from unittest.mock import patch
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from .desktop_governance.models import (
    CapabilityCandidateRecord,
    CompetencyEvidenceRecord,
)
from .models import (
    StoreGapFeedback,
    StoreOfficialReviewRecord,
    StoreWorkflow,
    StoreWorkflowAudit,
)
from .store_v2_m1_tests import SYNTHETIC_FIXTURE_PATH, seed_synthetic_store_v1
from .store_v2_serializers import assert_seller_payload_clean

# Build negative-probe tokens via concatenation so static source scans on backend/*tests.py
# never match literal real ASINs or Clean-Room forbidden words.
_FORBIDDEN_RESPONSE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('TRACE_META_KEY', re.compile(r'"trace_meta"')),
    ('ST_CODE', re.compile(r'\bST-0[A-Z0-9-]*\b|\bST-[A-Z0-9-]+\b')),
    ('D01_D10_CODE', re.compile(r'\bD(?:0[1-9]|10)(?:-[A-Z0-9-]*)?\b')),
    ('SCN_CODE', re.compile(r'\bSCN-[A-Z0-9-]+\b')),
    ('BVS_CODE', re.compile(r'\bBVS-[A-Z0-9-]+\b')),
    ('CVS_CODE', re.compile(r'\bCVS-[A-Z0-9-]+\b')),
    ('K0_K8_CODE', re.compile(r'\bK[0-8](?:[–-]K[0-8]|-[A-Z0-9-]+)?\b')),
    ('WP_CODE', re.compile(r'\bWP-[A-Z0-9-]+\b')),
    ('OPERATING_SCOPE_IDENT', re.compile(r'\b' + 'Operating' + r'Scope\b')),
    ('SPECIALIST_SEAT_ID', re.compile(r'\b(?:AGT-\d+|specialist-seat-\d+)\b')),
    ('MANAGEMENT_SEAT_ID', re.compile(r'\bMGT-\d+\b')),
    ('DUTY_SLOT_ID', re.compile(r'\b(?:DUTY-|SKILL-AGT-\d+-)[A-Z0-9-]*\b')),
    ('PLATFORM_PKG_ID', re.compile(r'\bP-\d+\b')),
    ('UNIFIED_DECISION_ID', re.compile(r'\bUD-\d+\b')),
    ('ARCHITECTURE_GAP_ID', re.compile(r'\bGAP-\d+\b')),
    (
        'ORIGIN_TERMS',
        re.compile(
            r'(?i)\b(?:'
            + 'SV' + '-Agent'
            + r'|' + 'AD' + r'[\s_-]?Agent'
            + r'|' + 'AD' + '-Growth'
            + r'|' + 'paper' + '_to_skills'
            + r')\b'
        ),
    ),
)


class StoreV2CatalogAndRedactionTests(TestCase):
    """TKT-05 Part A: 6-class Catalog projection, dual-state 7D gates, and D04-05 physical stripping."""

    @classmethod
    def setUpTestData(cls):
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.syn_account = seeded['accounts']['tenant_syn_01']
        cls.syn_owner = seeded['users']['syn_aurora_owner']

        user_model = get_user_model()
        cls.staff_user = user_model.objects.create_user(
            username='syn_internal_architect',
            email='architect@synthetic.sage.invalid',
            is_staff=True,
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def _assert_zero_internal_code_hits(self, raw_text: str, context_label: str) -> None:
        for rule_name, pattern in _FORBIDDEN_RESPONSE_PATTERNS:
            hits = pattern.findall(raw_text)
            self.assertEqual(
                len(hits),
                0,
                f'[{context_label}] Forbidden pattern {rule_name} leaked in raw response: {hits}',
            )

    def test_d04_05_physical_stripping_for_anonymous_and_normal_user_vs_staff(self):
        # 1. Anonymous visitor forging ?perspective=architecture
        anon_list = self.client.get('/api/store/v1/catalog', {'perspective': 'architecture'})
        self.assertEqual(anon_list.status_code, 200)
        self.assertEqual(anon_list['Cache-Control'], 'no-store')
        self._assert_zero_internal_code_hits(anon_list.content.decode('utf-8'), 'anon-list-arch')
        anon_json = anon_list.json()
        self.assertEqual(anon_json['perspective'], 'seller')
        self.assertTrue(all('trace_meta' not in item for item in anon_json['items']))

        anon_detail = self.client.get(
            '/api/store/v1/catalog/industrial-content-audit',
            {'perspective': 'architecture'},
        )
        self.assertEqual(anon_detail.status_code, 200)
        self._assert_zero_internal_code_hits(anon_detail.content.decode('utf-8'), 'anon-detail-arch')
        self.assertEqual(anon_detail.json()['canonical_slug'], 'content-review')
        self.assertNotIn('trace_meta', anon_detail.json()['item'])

        # 2. Logged-in business account owner (is_staff=False) forging ?perspective=architecture
        self.client.force_login(self.syn_owner)
        owner_list = self.client.get(
            '/api/store/v1/catalog',
            {'perspective': 'architecture'},
            HTTP_X_BILLING_ACCOUNT=str(self.syn_account.id),
        )
        self.assertEqual(owner_list.status_code, 200)
        self._assert_zero_internal_code_hits(owner_list.content.decode('utf-8'), 'owner-list-arch')
        owner_json = owner_list.json()
        self.assertEqual(owner_json['perspective'], 'seller')
        self.assertTrue(all('trace_meta' not in item for item in owner_json['items']))

        # Explicit ?perspective=internal_trace by non-staff is rejected with 403 (0 leaks)
        owner_trace = self.client.get('/api/store/v1/catalog', {'perspective': 'internal_trace'})
        self.assertEqual(owner_trace.status_code, 403)
        self.assertEqual(owner_trace.json()['error']['code'], 'STAFF_PERMISSION_REQUIRED')
        self._assert_zero_internal_code_hits(owner_trace.content.decode('utf-8'), 'owner-403-trace')

        # 3. Authenticated is_staff=True user requesting ?perspective=architecture receives trace_meta
        self.client.force_login(self.staff_user)
        staff_list = self.client.get('/api/store/v1/catalog', {'perspective': 'architecture'})
        self.assertEqual(staff_list.status_code, 200)
        self.assertIn('no-store', staff_list['Cache-Control'])
        self.assertEqual(staff_list['Vary'], 'Cookie')
        staff_json = staff_list.json()
        self.assertEqual(staff_json['perspective'], 'architecture')
        self.assertGreaterEqual(len(staff_json['items']), 20)
        for item in staff_json['items']:
            self.assertIn('trace_meta', item)
            self.assertTrue(item['trace_meta']['store_ticket_code'].startswith('ST-0'))
            self.assertTrue(item['trace_meta']['work_package_code'].startswith('WP-'))

        # 4. Outbound redaction circuit breaker trips immediately in test mode on polluted strings
        polluted_samples = (
            'ST-019',
            'D04-05',
            'SCN-007',
            'BVS-02',
            'CVS-04',
            'K4',
            'WP-D01-06',
            'Operating' + 'Scope',
            'AGT-006',
            'specialist-seat-06',
            'MGT-001',
            'DUTY-AGT-004-01',
            'SKILL-AGT-006-02',
            'P-10',
            'UD-29',
            'GAP-07',
            'SV' + '-Agent',
            'AD' + ' Agent',
            'AD' + '-Growth',
            'paper' + '_to_skills',
        )
        for sample in polluted_samples:
            with self.subTest(sample=sample):
                with self.assertRaises(AssertionError):
                    assert_seller_payload_clean({'summary': f' polluted {sample} payload '})

    @override_settings(STORE_SDP01_MULTISLICE_BUNDLE_ENABLED=False)
    def test_default_preparing_workflows_never_report_runnable_and_six_classes_complete(self):
        # Anonymous baseline: all 8 DB workflows are in default 'preparing' status
        resp = self.client.get('/api/store/v1/catalog')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        # Verify all 6 asset classes + Wave-2 explicit gaps + 3+50 specialists + 3 bundles
        self.assertEqual(
            set(data['summary_counts']['by_kind'].keys()),
            {'workflow', 'workbench', 'skill', 'knowledge_base', 'extension_package', 'tool_service'},
        )
        for kind, count in data['summary_counts']['by_kind'].items():
            self.assertGreaterEqual(count, 2, f'Expected >=2 assets for {kind}')

        comp = data['composition_previews']
        self.assertEqual(comp['specialist_architecture']['orchestrator_count'], 3)
        self.assertEqual(comp['specialist_architecture']['specialist_count'], 50)
        self.assertEqual(comp['specialist_architecture']['domain_count'], 8)
        self.assertEqual(len(comp['solution_bundles']), 3)

        db_workflow_slugs = {
            'content-review',
            'user-sentiment-analysis',
            'data-collect',
            'ad-diagnosis',
            'voc-opportunity-insight',
            'voc-nps-estimation',
            'storyboard',
            'viral-remake',
        }
        items_by_slug = {item['slug']: item for item in data['items']}
        self.assertTrue(db_workflow_slugs.issubset(items_by_slug.keys()))

        for wf_slug in db_workflow_slugs:
            wf_item = items_by_slug[wf_slug]
            self.assertEqual(wf_item['legacy_workflow_status'], 'preparing')
            self.assertEqual(wf_item['declared_supply_state'], 'preparing')
            self.assertNotEqual(wf_item['runtime_gate_state'], 'runnable')
            self.assertNotEqual(wf_item['runtime_gate_state'], 'ready')
            if wf_slug in ('storyboard', 'viral-remake'):
                self.assertFalse(wf_item['executor_wired'])
                self.assertEqual(wf_item['runtime_gate_state'], 'not_executable')
            else:
                self.assertTrue(wf_item['executor_wired'])
                self.assertEqual(wf_item['runtime_gate_state'], 'degraded_sample_only')

            # Verify 3-tier versions, dependencies, DeliverableAnatomy 3 states, and 7D gates
            self.assertEqual(
                set(wf_item['versions'].keys()),
                {'capability_standard_version', 'solution_release_version', 'engine_interface_version'},
            )
            self.assertEqual(set(wf_item['dependencies'].keys()), {'all', 'one', 'optional'})
            self.assertTrue(wf_item['deliverable_anatomy']['synthetic'])
            self.assertEqual(len(wf_item['deliverable_anatomy']['benchmark_states']), 3)

            gates = wf_item['gates_7d']
            self.assertEqual([g['order'] for g in gates], [1, 2, 3, 4, 5, 6, 7])
            for gate in gates:
                if gate['state'] not in ('passed', 'not_applicable'):
                    self.assertTrue(gate['blocker_reason'])
                    self.assertTrue(gate['owner_role'])
                    self.assertIsInstance(gate['remediation_action'], dict)
                    self.assertTrue(gate['remediation_action']['action_code'])
                    self.assertTrue(gate['remediation_action']['target_route'])

        # False-green negative guards:
        # 1) Pure-registry workflow 'storyboard' set to listed in DB still cannot be ready/runnable
        StoreWorkflow.objects.filter(pk='storyboard').update(status='listed')
        # 2) Executor-wired workflow 'voc-opportunity-insight' set to listed but unconfigured engine
        StoreWorkflow.objects.filter(pk='voc-opportunity-insight').update(status='listed')

        after_resp = self.client.get('/api/store/v1/catalog').json()
        after_map = {item['slug']: item for item in after_resp['items']}
        self.assertEqual(after_map['storyboard']['runtime_gate_state'], 'not_executable')
        self.assertEqual(after_map['voc-opportunity-insight']['declared_supply_state'], 'runnable')
        self.assertEqual(after_map['voc-opportunity-insight']['runtime_gate_state'], 'degraded_sample_only')

    def test_catalog_facets_pagination_and_tenant_workspace_reuse(self):
        self.client.force_login(self.syn_owner)
        res_filtered = self.client.get(
            '/api/store/v1/catalog',
            {
                'biz_domain': '2',
                'asset_type': 'workflow',
                'platform': 'amazon',
                'interface_l4': 'web_and_mcp',
                'q': '审核',
                'page': '1',
                'page_size': '5',
            },
            HTTP_X_BILLING_ACCOUNT=str(self.syn_account.id),
        )
        self.assertEqual(res_filtered.status_code, 200)
        body = res_filtered.json()
        self.assertEqual(body['account_id'], str(self.syn_account.id))
        self.assertEqual(body['pagination']['page'], 1)
        self.assertEqual(body['pagination']['page_size'], 5)
        self.assertEqual([item['slug'] for item in body['items']], ['content-review'])
        cr_item = body['items'][0]
        self.assertTrue(cr_item['workspace_reuse']['evaluated'])
        self.assertGreaterEqual(cr_item['workspace_reuse']['reused_count'], 1)

        # Explicit gap filter returns Wave-2 explicit gaps across classes
        gap_items = self.client.get('/api/store/v1/catalog', {'supply_state': 'explicit_gap'}).json()['items']
        self.assertGreaterEqual(len(gap_items), 5)
        self.assertTrue(all(item['declared_supply_state'] == 'explicit_gap' for item in gap_items))

        # Out-of-range biz_domain or unknown query parameters return 422
        self.assertEqual(self.client.get('/api/store/v1/catalog', {'biz_domain': '0'}).status_code, 422)
        self.assertEqual(self.client.get('/api/store/v1/catalog', {'biz_domain': '11'}).status_code, 422)
        self.assertEqual(self.client.get('/api/store/v1/catalog', {'unknown_param': '1'}).status_code, 422)


class StoreV2GapFeedbackAndRegistryTests(TestCase):
    """TKT-05 Part B: 3-way route guard, regex circuit breaker, 24h idempotency, and 3-state registry."""

    @classmethod
    def setUpTestData(cls):
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.syn_account = seeded['accounts']['tenant_syn_01']
        cls.user_a = seeded['users']['syn_aurora_owner']
        cls.user_b = seeded['users']['syn_harbor_owner']

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.csrf_token = self.client.get('/api/auth/session').json()['csrf_token']

    def _valid_gap_payload(self, **overrides) -> dict:
        base = {
            'client_request_id': str(uuid.uuid4()),
            'gap_route': 'unsupplied',
            'attach_enterprise_data': False,
            'sanitized_ack': True,
            'asset_kind': 'workflow',
            'business_domain': '渠道经营',
            'scenario_title': '多站点退货原因公开评价对比周报',
            'expected_outcome': '希望基于公开退货评论汇总尺码偏大与包装破损占比，输出包装改良优先级只读建议。',
            'expected_deliverable': 'Markdown 诊断摘要 + 主题聚类 CSV',
            'operating_scope': {
                'schema_version': '1.0',
                'brand': ['aurora_syn'],
                'market': ['DE', 'US'],
                'channel': ['amazon', 'shopify'],
                'product': ['[REDACTED_PRODUCT]'],
                'period': {'mode': 'rolling_days', 'days': 30},
                'campaign': 'none',
            },
            'source_search_query': '退货原因周报',
        }
        base.update(overrides)
        return base

    def _post_gap(self, payload: dict, *, with_csrf: bool = True):
        headers = {'HTTP_X_CSRFTOKEN': self.csrf_token} if with_csrf else {}
        return self.client.post(
            '/api/store/v1/gaps/feedback',
            json.dumps(payload, ensure_ascii=False),
            content_type='application/json',
            **headers,
        )

    def test_csrf_route_guard_private_data_and_operating_scope_validation(self):
        initial_count = StoreGapFeedback.objects.count()

        # 1. Missing CSRF rejected with 403
        no_csrf = self._post_gap(self._valid_gap_payload(), with_csrf=False)
        self.assertEqual(no_csrf.status_code, 403)
        self.assertEqual(no_csrf.json()['error']['code'], 'CSRF_FAILED')

        # 2. Three-way route guard: unconnected & missing_input return 422 ROUTE_NOT_ELIGIBLE
        for non_eligible, expected_target in (
            ('unconnected', '/store/access/'),
            ('missing_input', '/store/trial/'),
        ):
            res = self._post_gap(self._valid_gap_payload(gap_route=non_eligible))
            self.assertEqual(res.status_code, 422)
            err = res.json()['error']
            self.assertEqual(err['code'], 'ROUTE_NOT_ELIGIBLE')
            self.assertEqual(err['recommended_route'], expected_target)

        # 3. Zero enterprise data & sanitized_ack checks
        ent_res = self._post_gap(self._valid_gap_payload(attach_enterprise_data=True))
        self.assertEqual(ent_res.status_code, 422)
        self.assertEqual(ent_res.json()['error']['code'], 'ENTERPRISE_DATA_FORBIDDEN')

        ack_res = self._post_gap(self._valid_gap_payload(sanitized_ack=False))
        self.assertEqual(ack_res.status_code, 422)
        self.assertEqual(ack_res.json()['error']['code'], 'SANITIZED_ACK_REQUIRED')

        # 4. Invalid 6D OperatingScope rejected via store_operating_scope.py
        bad_scope = dict(self._valid_gap_payload()['operating_scope'])
        bad_scope['market'] = ['XX']
        scope_res = self._post_gap(self._valid_gap_payload(operating_scope=bad_scope))
        self.assertEqual(scope_res.status_code, 422)
        self.assertEqual(scope_res.json()['error']['code'], 'INVALID_OPERATING_SCOPE')

        self.assertEqual(StoreGapFeedback.objects.count(), initial_count)

    def test_sensitive_data_regex_circuit_breaker_and_zero_plaintext_logs(self):
        initial_count = StoreGapFeedback.objects.count()

        probe_asin = 'B0' + '9X123456'
        probe_sk = 'sk-' + 'sage-secret12345'
        probe_akia = 'AKIA' + 'IOSFODNN7EXAMPLE'
        probe_bearer = 'Bearer ' + 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9'
        probe_email = 'merchant_ops' + '@' + 'example.test'
        probe_phone = '+86 13800001234'
        probe_mac_path = '/Users/' + 'seller/Desktop/private_orders.csv'
        probe_opt_path = '/opt/' + 'internal_dump/report.json'
        probe_win_path = 'C:\\' + 'Users\\seller\\keys.txt'
        probe_prov_a = 'B' + 'OS'
        probe_prov_b = 'S' + 'RC-015'

        cases = (
            ('expected_outcome', f'请帮我对比商品 {probe_asin} 的近三十天差评结构。', 'REAL_AMAZON_ASIN', probe_asin),
            ('expected_outcome', f'测试接口密钥 {probe_sk} 调用异常排查。', 'API_SECRET_OR_TOKEN', probe_sk),
            ('scenario_title', f'授权凭据 {probe_akia} 只读拉取场景', 'API_SECRET_OR_TOKEN', probe_akia),
            ('expected_outcome', f'请求头携带 {probe_bearer} 时失败。', 'API_SECRET_OR_TOKEN', probe_bearer),
            ('expected_outcome', f'报告生成后请抄送邮箱 {probe_email} 进行归档。', 'EMAIL_ADDRESS', probe_email),
            ('expected_outcome', f'紧急异常请短信通知负责人 {probe_phone} 处理。', 'PHONE_NUMBER', '13800001234'),
            ('expected_outcome', f'希望直接读取本地文件 {probe_mac_path} 分析退货。', 'LOCAL_ABSOLUTE_PATH', probe_mac_path),
            ('expected_deliverable', f'导出至目录 {probe_opt_path}', 'LOCAL_ABSOLUTE_PATH', probe_opt_path),
            ('expected_outcome', f'Windows 客户端路径 {probe_win_path} 导入失败。', 'LOCAL_ABSOLUTE_PATH', probe_win_path),
            ('scenario_title', f'迁移旧版 {probe_prov_a} 报表字段需求', 'FORBIDDEN_PROVENANCE_TERM', probe_prov_a),
            ('expected_outcome', f'参考历史编号 {probe_prov_b} 规则设计。', 'FORBIDDEN_PROVENANCE_TERM', probe_prov_b),
        )

        with self.assertLogs('sage.security', level='WARNING') as captured_logs:
            for field_name, bad_value, expected_rule, raw_secret in cases:
                with self.subTest(rule=expected_rule, field=field_name):
                    res = self._post_gap(self._valid_gap_payload(**{field_name: bad_value}))
                    self.assertEqual(res.status_code, 422, res.content)
                    err = res.json()['error']
                    self.assertEqual(err['code'], 'SANITIZATION_FAILED')
                    self.assertIn(expected_rule, err['categories'])
                    self.assertTrue(any(m['rule'] == expected_rule for m in err['matches']))

        self.assertEqual(StoreGapFeedback.objects.count(), initial_count)
        joined_logs = '\n'.join(captured_logs.output)
        for _, _, _, raw_secret in cases:
            if len(raw_secret) >= 6:
                self.assertNotIn(raw_secret, joined_logs)

    def test_24h_idempotency_replay_race_recovery_and_receipt_lookup(self):
        self.client.force_login(self.user_a)
        self.csrf_token = self.client.get('/api/auth/session').json()['csrf_token']

        initial_count = StoreGapFeedback.objects.count()
        req_id = str(uuid.uuid4())
        payload = self._valid_gap_payload(client_request_id=req_id)

        # 1. First submission creates 1 row (201 Created)
        first = self._post_gap(payload)
        self.assertEqual(first.status_code, 201, first.content)
        first_receipt = first.json()['receipt']
        self.assertFalse(first_receipt['idempotent_replay'])
        self.assertEqual(first_receipt['client_request_id'], req_id)
        self.assertEqual(StoreGapFeedback.objects.count(), initial_count + 1)

        # 2. Exact replay returns 200 OK with original feedback_number and 0 extra rows
        replay = self._post_gap(payload)
        self.assertEqual(replay.status_code, 200)
        replay_receipt = replay.json()['receipt']
        self.assertTrue(replay_receipt['idempotent_replay'])
        self.assertEqual(replay_receipt['feedback_number'], first_receipt['feedback_number'])
        self.assertEqual(StoreGapFeedback.objects.count(), initial_count + 1)

        # 3. Concurrent race hitting real DB UniqueConstraint IntegrityError recovers via savepoint -> 200 OK
        # Bypass the pre-insert optimistic lookup once while `first` is already committed in DB,
        # forcing StoreGapFeedback.objects.create() to hit `store_gap_actor_client_req_unique`.
        real_filter = StoreGapFeedback.objects.filter
        bypass_calls = {'remaining': 2}

        def _filter_race_window(*args, **kwargs):
            qs = real_filter(*args, **kwargs)
            if kwargs.get('client_request_id') == uuid.UUID(req_id) and bypass_calls['remaining'] > 0:
                bypass_calls['remaining'] -= 1
                return qs.none()
            return qs

        with patch.object(StoreGapFeedback.objects, 'filter', side_effect=_filter_race_window):
            raced_resp = self._post_gap(payload)
        self.assertEqual(raced_resp.status_code, 200, raced_resp.content)
        self.assertTrue(raced_resp.json()['receipt']['idempotent_replay'])
        self.assertEqual(raced_resp.json()['receipt']['feedback_number'], first_receipt['feedback_number'])
        self.assertEqual(StoreGapFeedback.objects.filter(client_request_id=req_id).count(), 1)

        # 4. Mutated payload with same client_request_id returns 409 IDEMPOTENCY_CONFLICT
        tampered = dict(payload, scenario_title='篡改后的不同业务场景标题')
        conflict = self._post_gap(tampered)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()['error']['code'], 'IDEMPOTENCY_CONFLICT')

        # 5. Weak-network GET /api/store/v1/gaps/feedback/<id> returns receipt to owner, 404 to others
        verify_ok = self.client.get(f'/api/store/v1/gaps/feedback/{req_id}')
        self.assertEqual(verify_ok.status_code, 200)
        self.assertEqual(verify_ok.json()['receipt']['feedback_number'], first_receipt['feedback_number'])

        verify_missing = self.client.get(f'/api/store/v1/gaps/feedback/{uuid.uuid4()}')
        self.assertEqual(verify_missing.status_code, 404)

        self.client.force_login(self.user_b)
        verify_cross_user = self.client.get(f'/api/store/v1/gaps/feedback/{req_id}')
        self.assertEqual(verify_cross_user.status_code, 404)

    def test_public_gap_registry_exposes_all_three_states_and_boundary_reasons(self):
        # Seed an additional public `evaluating` row alongside synthetic `accepted` and `not_undertaken`,
        # plus one private unreviewed row that must never appear publicly.
        sample_row = StoreGapFeedback.objects.filter(public_visible=True).first()
        assert sample_row is not None
        StoreGapFeedback.objects.create(
            feedback_number='GFB-20261217-EVAL',
            client_request_id=uuid.uuid4(),
            actor_scope_hash='1' * 64,
            idempotency_day=sample_row.idempotency_day,
            payload_sha256='2' * 64,
            gap_route='unsupplied',
            attach_enterprise_data=False,
            asset_kind='skill',
            business_domain='服务与体验',
            scenario_title='多语种售后退货标签语义归因评估',
            expected_outcome='公开退货评价聚合评估中。',
            operating_scope_json=sample_row.operating_scope_json,
            operating_scope_sha256=sample_row.operating_scope_sha256,
            registry_state='evaluating',
            public_visible=True,
            public_title_zh='多语种售后退货标签语义归因',
            public_title_en='Multilingual return-reason tag attribution',
            public_summary_zh='正在评估公开数据源可度量性与结果计费单元边界。',
            public_summary_en='Evaluating public data measurability and outcome unit boundaries.',
        )
        StoreGapFeedback.objects.create(
            feedback_number='GFB-20261217-PRIV',
            client_request_id=uuid.uuid4(),
            actor_scope_hash='3' * 64,
            idempotency_day=sample_row.idempotency_day,
            payload_sha256='4' * 64,
            gap_route='unsupplied',
            attach_enterprise_data=False,
            asset_kind='workflow',
            business_domain='渠道经营',
            scenario_title='尚未人工复核的不公开草稿',
            expected_outcome='未经人工复核不得直接上屏。',
            operating_scope_json=sample_row.operating_scope_json,
            operating_scope_sha256=sample_row.operating_scope_sha256,
            registry_state='evaluating',
            public_visible=False,
        )

        resp = self.client.get('/api/store/v1/gaps/registry')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        returned_numbers = {item['feedback_number'] for item in body['items']}
        self.assertNotIn('GFB-20261217-PRIV', returned_numbers)

        returned_states = {item['registry_state'] for item in body['items']}
        self.assertEqual(returned_states, {'accepted', 'evaluating', 'not_undertaken'})

        not_undertaken_items = [
            item for item in body['items'] if item['registry_state'] == 'not_undertaken'
        ]
        self.assertGreaterEqual(len(not_undertaken_items), 1)
        for item in not_undertaken_items:
            self.assertTrue(item['boundary_reason'].strip())


class StoreV2InternalOfficialReviewTests(TestCase):
    """TKT-06: Internal official review is_staff lock, 3-role SoD, 5 hard gates, and publish flow."""

    @classmethod
    def setUpTestData(cls):
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.non_staff_owner = seeded['users']['syn_aurora_owner']

        user_model = get_user_model()
        cls.staff_producer = user_model.objects.create_user(
            username='staff_producer_a',
            email='producer@synthetic.sage.invalid',
            is_staff=True,
        )
        cls.staff_verifier = user_model.objects.create_user(
            username='staff_verifier_b',
            email='verifier@synthetic.sage.invalid',
            is_staff=True,
        )
        cls.staff_publisher = user_model.objects.create_user(
            username='staff_publisher_c',
            email='publisher@synthetic.sage.invalid',
            is_staff=True,
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def _login_with_csrf(self, user) -> str:
        self.client.force_login(user)
        return self.client.get('/api/auth/session').json()['csrf_token']

    def _post_json(self, url: str, payload: dict, csrf_token: str):
        return self.client.post(
            url,
            json.dumps(payload, ensure_ascii=False),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

    def _five_gates(self, *, all_passed: bool = True) -> dict:
        return {
            'gate_1_contract_and_pricing': {
                'passed': True,
                'evidence': '双语契约、结果计费口径与第三方许可证全部核验合规',
            },
            'gate_2_clean_room_provenance': {
                'passed': True,
                'evidence': 'Clean-Room 禁词扫描与真实客户 ASIN 剥离扫描 0 命中',
            },
            'gate_3_d64_synthetic_fixture': {
                'passed': True,
                'evidence': '基于 store_synthetic_v1.json 完成确定性合成回归与 L2 证据核验',
            },
            'gate_4_cost_quota_and_appeal': {
                'passed': all_passed,
                'evidence': '双人交叉盲测、配额上限与 72h 申诉退费链路验证记录',
            },
            'gate_5_d04_05_seller_redaction': {
                'passed': True,
                'evidence': '卖家默认序列化快照经 D04-05 正则扫描 0 命中',
            },
        }

    def test_non_staff_access_rejected_403_across_all_internal_endpoints(self):
        endpoints = (
            ('GET', '/api/store/internal/official/reviews'),
            ('POST', '/api/store/internal/official/reviews'),
            ('GET', '/api/store/internal/official/reviews/ORV-20261217-0001'),
            ('POST', '/api/store/internal/official/reviews/ORV-20261217-0001/verify'),
            ('POST', '/api/store/internal/official/reviews/ORV-20261217-0001/decide'),
        )

        # 1. Anonymous visitor
        anon_csrf = self.client.get('/api/auth/session').json()['csrf_token']
        for method, url in endpoints:
            resp = (
                self.client.get(url)
                if method == 'GET'
                else self._post_json(url, {}, anon_csrf)
            )
            self.assertEqual(resp.status_code, 403, (method, url))
            self.assertEqual(resp.json()['error']['code'], 'STAFF_PERMISSION_REQUIRED')
            self.assertIn('no-store', resp['Cache-Control'])
            self.assertIn('noindex', resp['X-Robots-Tag'])

        # 2. Logged-in enterprise account owner with is_staff=False
        owner_csrf = self._login_with_csrf(self.non_staff_owner)
        for method, url in endpoints:
            resp = (
                self.client.get(url)
                if method == 'GET'
                else self._post_json(url, {}, owner_csrf)
            )
            self.assertEqual(resp.status_code, 403, (method, url))
            self.assertEqual(resp.json()['error']['code'], 'STAFF_PERMISSION_REQUIRED')

    def test_separation_of_duties_409_and_incomplete_gates_422(self):
        csrf_a = self._login_with_csrf(self.staff_producer)
        created = self._post_json(
            '/api/store/internal/official/reviews',
            {
                'candidate_slug': 'content-review',
                'asset_kind': 'workflow',
                'capability_standard_version': '1.2.0',
                'solution_release_version': '1.4.0',
                'engine_interface_version': 'mcp-review-v1',
                'submission_notes': '提交新版本准入核验',
            },
            csrf_a,
        )
        self.assertEqual(created.status_code, 201, created.content)
        review_no = created.json()['review']['review_number']

        # 1. Self-verification by producer -> 409 SEPARATION_OF_DUTIES_VIOLATION
        self_verify = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/verify',
            {'gates': self._five_gates(all_passed=True)},
            csrf_a,
        )
        self.assertEqual(self_verify.status_code, 409)
        self.assertEqual(self_verify.json()['error']['code'], 'SEPARATION_OF_DUTIES_VIOLATION')

        # 2. Self-publish by producer -> 409 SEPARATION_OF_DUTIES_VIOLATION
        self_decide = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'publish', 'decision_reason': '企图自审自发'},
            csrf_a,
        )
        self.assertEqual(self_decide.status_code, 409)
        self.assertEqual(self_decide.json()['error']['code'], 'SEPARATION_OF_DUTIES_VIOLATION')

        # 3. Third staff attempting publish BEFORE 5 gates verified -> 422 ADMISSION_GATE_INCOMPLETE
        csrf_c = self._login_with_csrf(self.staff_publisher)
        premature_pub = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'publish'},
            csrf_c,
        )
        self.assertEqual(premature_pub.status_code, 422)
        self.assertEqual(premature_pub.json()['error']['code'], 'ADMISSION_GATE_INCOMPLETE')

        # 4. Second staff verifies with 1 failed gate (4/5 passed)
        csrf_b = self._login_with_csrf(self.staff_verifier)
        partial_verify = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/verify',
            {'gates': self._five_gates(all_passed=False)},
            csrf_b,
        )
        self.assertEqual(partial_verify.status_code, 200)
        self.assertEqual(partial_verify.json()['review']['verdict'], 'pending_verification')

        # Verifier attempting to also act as publisher -> 409 SEPARATION_OF_DUTIES_VIOLATION
        verifier_decide = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'publish'},
            csrf_b,
        )
        self.assertEqual(verifier_decide.status_code, 409)
        self.assertEqual(verifier_decide.json()['error']['code'], 'SEPARATION_OF_DUTIES_VIOLATION')

        # 5. Third staff attempting publish while gate #4 is failed -> 422 ADMISSION_GATE_INCOMPLETE
        csrf_c = self._login_with_csrf(self.staff_publisher)
        incomplete_pub = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'publish'},
            csrf_c,
        )
        self.assertEqual(incomplete_pub.status_code, 422)
        self.assertEqual(incomplete_pub.json()['error']['code'], 'ADMISSION_GATE_INCOMPLETE')
        self.assertIn('gate_4_cost_quota_and_appeal', incomplete_pub.json()['error']['unmet_gates'])

        # 6. Mandatory decision_reason on return_for_revision & not_undertaken
        missing_rev_reason = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'return_for_revision', 'decision_reason': '   '},
            csrf_c,
        )
        self.assertEqual(missing_rev_reason.status_code, 422)

        missing_nu_reason = self._post_json(
            f'/api/store/internal/official/reviews/{review_no}/decide',
            {'verdict': 'not_undertaken'},
            csrf_c,
        )
        self.assertEqual(missing_nu_reason.status_code, 422)

    def test_three_distinct_staff_full_flows_publish_and_not_undertaken(self):
        # Flow 1: submit (staff A) -> verify 5 gates (staff B) -> publish (staff C)
        csrf_a = self._login_with_csrf(self.staff_producer)
        sub_res = self._post_json(
            '/api/store/internal/official/reviews',
            {
                'candidate_slug': 'content-review',
                'asset_kind': 'workflow',
                'capability_standard_version': '1.2.0',
                'solution_release_version': '1.4.0',
                'engine_interface_version': 'mcp-review-v1',
                'submission_notes': '五道门全量就绪，申请正式签发上架',
            },
            csrf_a,
        )
        self.assertEqual(sub_res.status_code, 201)
        rev_pub_no = sub_res.json()['review']['review_number']

        csrf_b = self._login_with_csrf(self.staff_verifier)
        ver_res = self._post_json(
            f'/api/store/internal/official/reviews/{rev_pub_no}/verify',
            {'gates': self._five_gates(all_passed=True)},
            csrf_b,
        )
        self.assertEqual(ver_res.status_code, 200)
        self.assertEqual(ver_res.json()['review']['verdict'], 'verified_ready')

        # While PRICES still has placeholder=True, workflow listing is safely blocked (409)
        csrf_c = self._login_with_csrf(self.staff_publisher)
        with patch.dict('backend.store_catalog.PRICES', {'content-review': (10, True)}), \
                override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True):
            placeholder_blocked = self._post_json(
                f'/api/store/internal/official/reviews/{rev_pub_no}/decide',
                {'verdict': 'publish', 'decision_reason': '占位价未解除前探测'},
                csrf_c,
            )
        self.assertEqual(placeholder_blocked.status_code, 409)
        self.assertEqual(placeholder_blocked.json()['error']['code'], 'GATE_PRICING_PLACEHOLDER_BLOCKED')
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')

        # With real price finalized (10, False) and default STORE_SUPPLY_ACTIVATION_ENABLED=False,
        # publish is fail-closed with 409 STORE_SUPPLY_ACTIVATION_DISABLED.
        disabled_blocked = self._post_json(
            f'/api/store/internal/official/reviews/{rev_pub_no}/decide',
            {'verdict': 'publish', 'decision_reason': '总闸关闭态探测'},
            csrf_c,
        )
        self.assertEqual(disabled_blocked.status_code, 409)
        self.assertEqual(disabled_blocked.json()['error']['code'], 'STORE_SUPPLY_ACTIVATION_DISABLED')
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')

        # With real price finalized and activation switch explicitly enabled, publish succeeds atomically
        with override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True):
            pub_res = self._post_json(
                f'/api/store/internal/official/reviews/{rev_pub_no}/decide',
                {'verdict': 'publish', 'decision_reason': '五道准入硬门全过且正式定价已锁定，准予发布'},
                csrf_c,
            )
        self.assertEqual(pub_res.status_code, 200, pub_res.content)
        pub_data = pub_res.json()['review']
        self.assertEqual(pub_data['verdict'], 'publish')
        self.assertEqual(
            len({pub_data['producer_user_id'], pub_data['verifier_user_id'], pub_data['publisher_user_id']}),
            3,
        )
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'listed')
        self.assertEqual(StoreWorkflowAudit.objects.filter(workflow_id='content-review', to_status='listed').count(), 1)
        self.assertTrue(
            CapabilityCandidateRecord.objects.filter(
                candidate_ref='workflow:content-review@1.4.0',
                admission_state='published',
                published_review_ref=rev_pub_no,
            ).exists()
        )
        self.assertGreaterEqual(
            CompetencyEvidenceRecord.objects.filter(
                candidate_ref='workflow:content-review@1.4.0',
                verdict='passed',
            ).count(),
            2,
        )

        # Flow 2: submit (staff A) -> verify (staff B) -> not_undertaken (staff C)
        csrf_a = self._login_with_csrf(self.staff_producer)
        sub_nu = self._post_json(
            '/api/store/internal/official/reviews',
            {
                'candidate_slug': 'cross-carrier-tracking-readonly-service',
                'asset_kind': 'tool_service',
                'capability_standard_version': '0.9.0',
                'solution_release_version': '0.9.0',
                'engine_interface_version': 'gap-svc-v1',
            },
            csrf_a,
        )
        self.assertEqual(sub_nu.status_code, 201)
        rev_nu_no = sub_nu.json()['review']['review_number']

        csrf_b = self._login_with_csrf(self.staff_verifier)
        self.assertEqual(
            self._post_json(
                f'/api/store/internal/official/reviews/{rev_nu_no}/verify',
                {'gates': self._five_gates(all_passed=False)},
                csrf_b,
            ).status_code,
            200,
        )

        csrf_c = self._login_with_csrf(self.staff_publisher)
        nu_res = self._post_json(
            f'/api/store/internal/official/reviews/{rev_nu_no}/decide',
            {
                'verdict': 'not_undertaken',
                'decision_reason': '涉及外部承运商受限接口且缺乏公开合规授权边界，明确不予承接。',
            },
            csrf_c,
        )
        self.assertEqual(nu_res.status_code, 200, nu_res.content)
        nu_review = nu_res.json()['review']
        self.assertEqual(nu_review['verdict'], 'not_undertaken')
        self.assertIn('明确不予承接', nu_review['boundary_reason'])
        self.assertEqual(StoreOfficialReviewRecord.objects.count(), 2)

        # Verify GET list and GET detail reflect both finalized reviews
        list_res = self.client.get('/api/store/internal/official/reviews')
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()['items']), 2)

        detail_res = self.client.get(f'/api/store/internal/official/reviews/{rev_pub_no}')
        self.assertEqual(detail_res.status_code, 200)
        self.assertEqual(detail_res.json()['review']['verdict'], 'publish')
