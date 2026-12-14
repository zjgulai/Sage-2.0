"""Tests for Store v1.3 runnable workflow executors (B2.1):
- voc-opportunity-insight
- voc-nps-estimation
- ad-diagnosis
- data-collect (including alias external-data-collection)
"""
import json
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from . import store_runs, store_v13_executors
from .commerce.billing import grant_credits
from .models import ExecutionLedger, StoreRun, StoreWorkflow
from .store_key_tests import StoreKeyBase


class V13ExecutorsTests(StoreKeyBase):
    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='v13-files-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        for slug in store_v13_executors.V13_SLUGS:
            StoreWorkflow.objects.filter(pk=slug).update(status='listed')
        grant_credits(
            self.account,
            'purchased',
            'v13-seed',
            '2000',
            timezone.now() + timedelta(days=365),
        )

    def _drive(self, run_id: str, passes: int = 4) -> StoreRun:
        run = StoreRun.objects.get(number=run_id)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def _quote_and_run_web(self, payload: dict) -> StoreRun:
        quote_resp = self.post('/api/store/quotes', payload)
        self.assertEqual(quote_resp.status_code, 201, quote_resp.content)
        quote_id = quote_resp.json()['quote']['quote_id']
        run_resp = self.post('/api/store/runs', {'quote_id': quote_id})
        self.assertEqual(run_resp.status_code, 201, run_resp.content)
        return self._drive(run_resp.json()['run']['run_id'])

    def test_unconfigured_executors_fail_with_zero_charge(self):
        cases = [
            {'workflow': 'voc-opportunity-insight', 'product_ref': 'B08C1W5N87'},
            {'workflow': 'voc-nps-estimation', 'product_ref': 'B08C1W5N87'},
            {'workflow': 'ad-diagnosis', 'account_ref': 'meta-1', 'objective': 'ROAS'},
            {'workflow': 'external-data-collection', 'platform': 'TikTok', 'query': 'baby monitor', 'max_records': 10},
        ]
        for case in cases:
            run = self._quote_and_run_web(case)
            self.assertEqual(run.state, 'failed', case)
            self.assertEqual(run.failure_code, 'ENGINE_UNAVAILABLE', case)
            self.assertEqual(run.charged, 0, case)

    def test_voc_opportunity_and_nps_insufficient_then_delivered_with_llm(self):
        small_reviews = [
            {'asin': 'B0V13OPPS1', 'rating': 5, 'text': f'Review {i}', 'date': '2026-12-10'}
            for i in range(3)
        ]
        with override_settings(
            STORE_SENTIMENT_LLM_API_KEY='sk-optin-test-key-012345',
            STORE_SENTIMENT_REVIEWS_CORPUS=small_reviews,
        ):
            opp_small = self._quote_and_run_web({'workflow': 'voc-opportunity-insight', 'product_ref': 'B0V13OPPS1'})
            nps_small = self._quote_and_run_web({'workflow': 'voc-nps-estimation', 'product_ref': 'B0V13OPPS1'})
        self.assertEqual((opp_small.state, opp_small.failure_code, opp_small.charged), ('failed', 'SAMPLE_INSUFFICIENT', 0))
        self.assertEqual((nps_small.state, nps_small.failure_code, nps_small.charged), ('failed', 'SAMPLE_INSUFFICIENT', 0))

        corpus = [
            {'asin': 'B0V13OPPS1', 'review_id': f'R-{i}', 'rating': 2 if i % 4 == 0 else 5,
             'text': ('=HYPERLINK("http://evil.invalid","x") lid leaks' if i == 0 else f'Sturdy pump bottle {i}'),
             'date': '2026-12-10'}
            for i in range(8)
        ]

        class FakeLlmResp:
            def __init__(self, payload):
                self.status_code = 200
                self._payload = payload

            def json(self):
                return {'choices': [{'message': {'content': json.dumps(self._payload, ensure_ascii=False)}}],
                        'usage': {'total_tokens': 300}}

        opp_resp = FakeLlmResp({
            'summary': '密封盖防漏改良可明显提升复购。',
            'opportunities': [{'opportunity': '防漏硅胶密封圈', 'priority': 'P0', 'pain_count': 2,
                               'recommendation': '升级双唇硅胶垫', 'evidence_quote': 'lid leaks'}],
            'insights': [{'key': 'assortment', 'text': '优先改良瓶盖密封件'}],
        })
        nps_resp = FakeLlmResp({
            'summary': '代理 NPS 表现稳健。',
            'drivers': [{'bucket': 'promoter', 'driver': '材质耐用', 'count': 6, 'evidence_quote': 'Sturdy pump bottle'}],
            'insights': [{'key': 'market', 'text': '强调耐用卖点'}],
        })

        with override_settings(
            STORE_SENTIMENT_LLM_API_KEY='sk-optin-test-key-012345',
            STORE_SENTIMENT_REVIEWS_CORPUS=corpus,
        ):
            with patch('requests.post', return_value=opp_resp):
                opp_run = self._quote_and_run_web({'workflow': 'voc-opportunity-insight', 'product_ref': 'B0V13OPPS1'})
            with patch('requests.post', return_value=nps_resp):
                nps_run = self._quote_and_run_web({'workflow': 'voc-nps-estimation', 'product_ref': 'B0V13OPPS1'})

        self.assertEqual((opp_run.state, opp_run.charged, opp_run.sample_size), ('delivered', 200, 8))
        self.assertEqual((nps_run.state, nps_run.charged, nps_run.sample_size), ('delivered', 150, 8))
        self.assertEqual([d.kind for d in opp_run.deliverables.order_by('kind')], ['report', 'reviews', 'topics'])
        self.assertEqual([d.kind for d in nps_run.deliverables.order_by('kind')], ['report', 'reviews', 'topics'])
        reviews_bytes = store_runs.read_file(opp_run.deliverables.get(kind='reviews').storage_name)
        self.assertIn(b"'=HYPERLINK", reviews_bytes)
        self.assertTrue(ExecutionLedger.objects.filter(run=opp_run, provider='v13-executor').exists())
        seller_json = store_runs.run_dict(opp_run, detail=True)
        self.assertNotIn('cost_micros', seller_json)
        self.assertNotIn('ledger_rows', seller_json)

    def test_ad_diagnosis_and_data_collect_mcp_flow(self):
        key = self.new_key(
            workflows=['ad-diagnosis', 'external-data-collection'],
            per_run_cap=300,
        )['key']

        class AdLlmResp:
            status_code = 200

            @staticmethod
            def json():
                return {
                    'choices': [{'message': {'content': json.dumps({
                        'summary': '高花费低转化组需降预算止损。',
                        'findings': [{'priority': 'P0', 'campaign': 'Broad-US', 'issue': 'CPA 过高',
                                      'action': '日预算降 30%', 'expected_impact': '节省 120 USD/周'}],
                        'insights': [{'key': 'narrative', 'text': '补充卖点素材测试'}],
                    }, ensure_ascii=False)}}],
                    'usage': {'total_tokens': 250},
                }

        ad_quote = self.call(key, 'sage_quote', {
            'workflow': 'ad-diagnosis',
            'inputs': {
                'account_ref': 'meta-us-1',
                'objective': '降低 CPA',
                'report_rows': [
                    {'campaign': 'Broad-US', 'platform': 'Meta', 'spend': 500, 'impressions': 20000,
                     'clicks': 200, 'conversions': 2, 'revenue': 300},
                ],
            },
        })['structuredContent']

        with override_settings(STORE_SENTIMENT_LLM_API_KEY='sk-optin-test-key-012345'), patch('requests.post', return_value=AdLlmResp()):
            started = self.call(key, 'sage_run', {'quote_id': ad_quote['quote_id'], 'idempotency_key': 'v13-ad-run-1'})
            self.assertFalse(started['isError'], started)
            final_ad = self.call(key, 'sage_get_run', {'run_id': started['structuredContent']['run_id']})['structuredContent']

        self.assertEqual((final_ad['state'], final_ad['charged']), ('delivered', 200))
        self.assertEqual(len(final_ad['deliverables']), 3)

        # Data collection: empty match -> 0 charge, then valid deduped corpus -> charge exact valid count
        with override_settings(STORE_V13_DATA_COLLECT_CORPUS=[
            {'platform': 'TikTok', 'title': 'missing url only'},
        ]):
            empty_dc = self._quote_and_run_web({
                'workflow': 'external-data-collection',
                'platform': 'TikTok',
                'query': 'nursing pump',
                'max_records': 10,
            })
        self.assertEqual((empty_dc.state, empty_dc.failure_code, empty_dc.charged), ('failed', 'SAMPLE_INSUFFICIENT', 0))

        collect_corpus = [
            {'record_id': '1', 'platform': 'TikTok', 'author': '@mom1', 'title': '+FORMULA nursing pump review',
             'source_url': 'https://tiktok.com/@mom1/video/1', 'published_at': '2026-12-10'},
            {'record_id': '2', 'platform': 'TikTok', 'author': '@mom1', 'title': 'Duplicate url row',
             'source_url': 'https://tiktok.com/@mom1/video/1', 'published_at': '2026-12-10'},
            {'record_id': '3', 'platform': 'TikTok', 'author': '@mom2', 'title': 'Portable pump battery test',
             'source_url': 'https://tiktok.com/@mom2/video/2', 'published_at': '2026-12-10'},
            {'record_id': '4', 'platform': 'Instagram', 'author': '@other', 'title': 'Other platform ignored',
             'source_url': 'https://instagram.com/p/1', 'published_at': '2026-12-10'},
        ]
        dc_quote = self.call(key, 'sage_quote', {
            'workflow': 'external-data-collection',
            'inputs': {'platform': 'TikTok', 'query': 'pump', 'max_records': 10},
        })['structuredContent']
        self.assertEqual((dc_quote['workflow'], dc_quote['max_credits']), ('data-collect', 10))
        with override_settings(STORE_V13_DATA_COLLECT_CORPUS=collect_corpus):
            dc_started = self.call(key, 'sage_run', {'quote_id': dc_quote['quote_id'], 'idempotency_key': 'v13-dc-run-1'})
            dc_final = self.call(key, 'sage_get_run', {'run_id': dc_started['structuredContent']['run_id']})['structuredContent']
        self.assertEqual((dc_final['state'], dc_final['billable_units'], dc_final['charged']), ('delivered', 2, 2))
        dc_run = StoreRun.objects.get(number=dc_final['run_id'])
        dc_bytes = store_runs.read_file(dc_run.deliverables.get(kind='reviews').storage_name)
        self.assertIn(b"'+FORMULA nursing pump review", dc_bytes)
