"""User-sentiment-analysis: quote input, estimate, sample tiers, ledger isolation.

The execution engine is replaced by an in-process fake. Boundaries 29/30/49/50
are settled once each; the seller response is asserted to carry no internal
ledger fields (A5).
"""
import json
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import store_runs, store_sentiment
from .commerce.billing import grant_credits
from .models import StoreBetaAccess, ExecutionLedger, StoreRun, StoreWorkflow
from .store_key_tests import StoreKeyBase, make_user

SLUG = 'user-sentiment-analysis'
INPUT = {'product_ref': 'https://www.amazon.com/dp/B08C1W5N87', 'asin': 'B08C1W5N87',
         'review_window_days': 90}


class FakeEngine:
    def __init__(self, count=50, status='succeeded'):
        self.count, self.status = count, status
        self.submitted, self.cancelled = [], []
        self.jobs = {}

    def submit(self, run, product_ref, days):
        job = f'job-{run.number}'
        self.submitted.append((product_ref, days))
        self.jobs[job] = run.number
        return job

    def get_job(self, job_id):
        payload = {
            'report': '# report\n\n- evidence: synthetic\n',
            'reviews': 'review_id,rating,text\nR1,5,"synthetic body"\n',
            'topics': 'topic,count\npackaging,1\n',
        }
        return {'status': self.status, 'valid_review_count': self.count, 'cost_micros': 1200,
                'p90_seconds': 240.0, 'deliverables': payload,
                'insights': [{'key': key, 'text': f'{key} 的对外文案草稿'}
                             for key in ('assortment', 'narrative', 'competitor', 'echo', 'market')]}

    def cancel(self, job_id):
        self.cancelled.append(job_id)
        self.status = 'cancelled'
        return {'status': 'cancelled'}


class SentimentBase(StoreKeyBase):
    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp(prefix='sentiment-files-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        overrides = override_settings(STORE_FILE_ROOT=Path(root))
        overrides.enable()
        self.addCleanup(overrides.disable)
        StoreWorkflow.objects.filter(pk=SLUG).update(status='listed')
        self.grant('1000')

    def grant(self, quantity):
        grant_credits(self.account, 'purchased', 'sentiment-' + quantity, quantity,
                      timezone.now() + timedelta(days=365))

    def quote(self, **changes):
        data = {'workflow': SLUG, 'product_ref': INPUT['product_ref'], 'review_window_days': 90}
        data.update(changes)
        return self.post('/api/store/quotes', data)

    def start(self, code):
        return self.post('/api/store/runs', {'quote_id': code})

    def drive(self, number, passes=4):
        run = StoreRun.objects.get(number=number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def engine(self, fake):
        return patch.multiple('backend.store_sentiment', configured=lambda: True, submit=fake.submit,
                              get_job=fake.get_job, cancel=fake.cancel)

    def start_and_drive(self, fake):
        quote = self.quote().json()['quote']
        with self.engine(fake):
            number = self.start(quote['quote_id']).json()['run']['run_id']
            return self.drive(number)


class SentimentQuoteTests(SentimentBase):
    def test_catalog_lists_preparing_workflow_and_beta_is_free(self):
        StoreWorkflow.objects.filter(pk=SLUG).update(status='preparing')
        data = self.client.get('/api/store/workflows').json()
        item = next(row for row in data['items'] if row['slug'] == SLUG)
        self.assertEqual((item['status'], item['runnable'], item['unit_price']), ('preparing', False, 200))
        StoreBetaAccess.objects.create(workflow_id=SLUG, account=self.account)
        data = self.client.get('/api/store/workflows').json()
        item = next(row for row in data['items'] if row['slug'] == SLUG)
        self.assertEqual((item['status'], item['runnable']), ('listed', True))

    def test_quote_requires_amazon_ref_and_valid_window(self):
        bad = self.quote(product_ref='https://example.com/dp/B08C1W5N87')
        self.assertEqual((bad.status_code, bad.json()['error']['code']), (422, 'INPUT_INVALID'))
        bad = self.quote(review_window_days=365)
        self.assertEqual((bad.status_code, bad.json()['error']['code']), (422, 'INPUT_INVALID'))
        good = self.quote()
        self.assertEqual(good.status_code, 201, good.content)
        quote = good.json()['quote']
        self.assertEqual((quote['workflow'], quote['units'], quote['unit_price'], quote['max_credits']),
                         (SLUG, 1, 200, 200))
        self.assertEqual(quote['input'], INPUT)

    def test_beta_quote_holds_zero_and_delivers_free(self):
        StoreWorkflow.objects.filter(pk=SLUG).update(status='preparing')
        StoreBetaAccess.objects.create(workflow_id=SLUG, account=self.account)
        quote = self.quote().json()['quote']
        self.assertEqual((quote['beta'], quote['max_credits']), (True, 0))
        with self.engine(FakeEngine(60)):
            run = self.drive(self.start(quote['quote_id']).json()['run']['run_id'])
        self.assertEqual((run.state, run.charged, run.beta), ('delivered', 0, True))

    def test_retry_failed_sentiment_run_restores_inputs(self):
        quote = self.quote(review_window_days=30).json()['quote']
        started = self.start(quote['quote_id']).json()['run']
        self.assertEqual((started['state'], started['failure_code']), ('failed', 'ENGINE_UNAVAILABLE'))
        retry = self.post(f"/api/store/runs/{started['run_id']}/retry", {})
        self.assertEqual(retry.status_code, 201, retry.content)
        retried = retry.json()['quote']
        self.assertEqual(retried['workflow'], SLUG)
        self.assertEqual(retried['input']['product_ref'], INPUT['product_ref'])
        self.assertEqual(retried['input']['asin'], INPUT['asin'])
        self.assertEqual(retried['input']['review_window_days'], 30)

    def test_lowercase_asin_and_url_normalized(self):
        data = self.quote(product_ref='https://www.amazon.com/dp/b08c1w5n87').json()['quote']
        self.assertEqual(data['input']['asin'], INPUT['asin'])
        data = self.quote(product_ref='b08c1w5n87').json()['quote']
        self.assertEqual(data['input']['asin'], INPUT['asin'])


class SentimentEstimateTests(SentimentBase):
    def test_estimate_unconfigured_is_honestly_unknown(self):
        response = self.post('/api/store/sentiment/estimate', {'product_ref': INPUT['product_ref'],
                                                               'review_window_days': 30})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['estimate'], {'state': 'unavailable', 'estimated_reviews': None,
                                                       'tier': None, 'suggest_90_days': False})

    def test_estimate_below_30_suggests_90_days(self):
        with patch('backend.store_sentiment.estimate', lambda ref, days: {'state': 'ok', 'estimated_reviews': 12}):
            response = self.post('/api/store/sentiment/estimate', {'product_ref': INPUT['product_ref'],
                                                                   'review_window_days': 30})
        self.assertEqual(response.json()['estimate'],
                         {'state': 'ok', 'estimated_reviews': 12, 'tier': 'insufficient', 'suggest_90_days': True})


class SentimentSettlementTests(SentimentBase):
    def _run(self, count, status='succeeded'):
        return self.start_and_drive(FakeEngine(count, status))

    def test_boundaries_29_30_49_50(self):
        cases = {29: ('failed', 0, 'SAMPLE_INSUFFICIENT', 29, 'insufficient'),
                 30: ('delivered', 200, '', 30, 'low'),
                 49: ('delivered', 200, '', 49, 'low'),
                 50: ('delivered', 200, '', 50, 'ok')}
        for count, expected in cases.items():
            with self.subTest(count=count):
                run = self._run(count)
                self.assertEqual((run.state, run.charged, run.failure_code, run.sample_size, run.sample_tier),
                                 expected)

    def test_insufficient_sample_never_exposes_deliverables(self):
        run = self._run(29)
        self.assertEqual((run.state, run.sample_tier, run.charged), ('failed', 'insufficient', 0))
        detail = self.client.get('/api/store/runs/' + run.number,
                                 HTTP_X_BILLING_ACCOUNT=str(self.account.pk)).json()
        self.assertEqual(detail['run']['deliverables'], [])

    def test_engine_error_and_cancel_charge_nothing(self):
        failed = self._run(0, status='failed')
        self.assertEqual((failed.state, failed.charged, failed.failure_code), ('failed', 0, 'ENGINE_FAILED'))
        quote = self.quote().json()['quote']
        with self.engine(FakeEngine(60)):
            number = self.start(quote['quote_id']).json()['run']['run_id']
            store_runs.request_cancel(StoreRun.objects.get(number=number))
            cancelled = self.drive(number)
        self.assertEqual((cancelled.state, cancelled.charged, cancelled.refunded), ('cancelled', 0, 0))

    def test_cancel_while_running_is_zero_charge_even_if_engine_succeeds(self):
        quote = self.quote().json()['quote']
        with self.engine(FakeEngine(60)):
            number = self.start(quote['quote_id']).json()['run']['run_id']
        run = StoreRun.objects.get(number=number)
        self.assertEqual(run.state, 'running')
        StoreRun.objects.filter(pk=run.pk).update(cancel_requested=True, next_sync_at=timezone.now())

        def failing_cancel(job_id):
            raise store_sentiment.SentimentError('TRANSPORT', retryable=True)

        with patch.multiple('backend.store_sentiment', configured=lambda: True,
                            submit=lambda *a, **k: run.job_id,
                            get_job=FakeEngine(60).get_job, cancel=failing_cancel):
            store_runs.advance(run.pk, force=True)
        run.refresh_from_db()
        self.assertEqual((run.state, run.charged, run.refunded), ('cancelled', 0, 0))

    def test_deliverables_and_ledger_isolation(self):
        run = self._run(60)
        self.assertEqual(sorted(row.kind for row in run.deliverables.all()), ['report', 'reviews', 'topics'])
        self.assertTrue(ExecutionLedger.objects.filter(run=run).exists())
        detail = self.client.get('/api/store/runs/' + run.number,
                                 HTTP_X_BILLING_ACCOUNT=str(self.account.pk)).json()
        body = json.dumps(detail)
        for forbidden in ('execution_ledger', 'ExecutionLedger', 'cost_micros', 'provider_call', 'ledger'):
            self.assertNotIn(forbidden, body)
        self.assertEqual([item['kind'] for item in detail['run']['deliverables']], ['report', 'reviews', 'topics'])
        link = detail['run']['deliverables'][0]['url']
        parts = urlsplit(link)
        from urllib.parse import parse_qs
        query = parse_qs(parts.query)
        self.assertTrue(store_runs.link_valid('download', f'{run.number}/report',
                                              query['exp'][0], query['sig'][0]))
        row = run.deliverables.get(kind='report')
        self.assertIsNotNone(store_runs.read_file(row.storage_name))
        download = Client().get(parts.path + '?' + parts.query)
        self.assertEqual(download.status_code, 200, (link, download.content))
        self.assertIn(b'report', download.content)


class SentimentTierUnitTests(TestCase):
    def test_tier_edges(self):
        self.assertEqual([store_sentiment.sample_tier(n) for n in (0, 29, 30, 49, 50, 80)],
                         ['insufficient', 'insufficient', 'low', 'low', 'ok', 'ok'])
        self.assertEqual(store_sentiment.sample_tier(None), 'insufficient')
        self.assertEqual(store_sentiment.sample_tier(True), 'insufficient')


class SentimentMcpAndOptInLlmTests(SentimentBase):
    def test_mcp_sage_quote_accepts_sentiment_inputs_and_desktop_aliases(self):
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        created = self.new_key(workflows=[SLUG, 'industrial-content-audit'])
        self.assertEqual(created['item']['workflows'], ['content-review', SLUG])

        described = self.call(created['key'], 'sage_describe', {'workflow': 'industrial-content-audit', 'lang': 'zh'})
        self.assertEqual(described['structuredContent']['workflow'], 'content-review')

        quoted = self.call(created['key'], 'sage_quote', {
            'workflow': SLUG,
            'inputs': {'product_ref': INPUT['product_ref'], 'review_window_days': 90},
        })
        self.assertFalse(quoted.get('isError', False), quoted)
        self.assertTrue(quoted['structuredContent']['quote_id'].startswith('Q'))

        bad_sentiment = self.call(created['key'], 'sage_quote', {
            'workflow': SLUG,
            'inputs': {'product_ref': INPUT['product_ref'], 'unknown_param': 1},
        })
        self.assertTrue(bad_sentiment.get('isError'))
        self.assertEqual(json.loads(bad_sentiment['content'][0]['text'])['error']['code'], 'INVALID_ARGUMENTS')

    def test_opt_in_llm_sentiment_adapter_and_insufficient_sample(self):
        self.assertFalse(store_sentiment.configured())

        small_corpus = [{'asin': 'B0TEST1234', 'rating': 4, 'text': f'Review {i}', 'date': '2026-12-10'} for i in range(10)]
        with override_settings(
            STORE_SENTIMENT_LLM_API_KEY='sk-optin-test-key-012345',
            STORE_SENTIMENT_REVIEWS_CORPUS=small_corpus,
        ):
            self.assertTrue(store_sentiment.configured())
            est = store_sentiment.estimate('B0TEST1234', 90)
            self.assertEqual(est, {'state': 'ok', 'estimated_reviews': 10})
            quote_small = self.quote(product_ref='https://www.amazon.com/dp/B0TEST1234', review_window_days=90).json()['quote']
            run_id_small = self.start(quote_small['quote_id']).json()['run']['run_id']
            small_run = self.drive(run_id_small)
            self.assertEqual((small_run.state, small_run.failure_code, small_run.charged, small_run.sample_tier),
                             ('failed', 'SAMPLE_INSUFFICIENT', 0, 'insufficient'))

        large_corpus = [
            {
                'asin': 'B0TEST1234',
                'review_id': f'R-{i}',
                'rating': 2 if i % 3 == 0 else 5,
                'text': ('=SUM(A1) battery drains fast' if i == 0 else f'Solid product review {i}'),
                'date': '2026-12-10',
            }
            for i in range(35)
        ]

        class FakeLlmResponse:
            status_code = 200

            @staticmethod
            def json():
                return {
                    'choices': [{'message': {'content': json.dumps({
                        'summary': '整体反馈良好，续航待提升。',
                        'topics': [{'topic': '续航', 'sentiment': 'negative', 'count': 12, 'evidence_quote': 'drains fast'}],
                        'insights': [{'key': 'battery', 'text': '续航反馈集中'}],
                    }, ensure_ascii=False)}}],
                    'usage': {'total_tokens': 420},
                }

        with override_settings(
            STORE_SENTIMENT_LLM_API_KEY='sk-optin-test-key-012345',
            STORE_SENTIMENT_LLM_BASE_URL='https://api.deepseek.com',
            STORE_SENTIMENT_LLM_MODEL='deepseek-chat',
            STORE_SENTIMENT_REVIEWS_CORPUS=large_corpus,
        ), patch('requests.post', return_value=FakeLlmResponse()) as post_mock:
            quote_ok = self.quote(product_ref='https://www.amazon.com/dp/B0TEST1234', review_window_days=90).json()['quote']
            run_id_ok = self.start(quote_ok['quote_id']).json()['run']['run_id']
            ok_run = self.drive(run_id_ok)

        post_mock.assert_called_once()
        self.assertEqual((ok_run.state, ok_run.sample_size, ok_run.sample_tier, ok_run.charged),
                         ('delivered', 35, 'low', 200))
        reviews_row = ok_run.deliverables.get(kind='reviews')
        reviews_bytes = store_runs.read_file(reviews_row.storage_name)
        self.assertIn(b"'=SUM(A1) battery drains fast", reviews_bytes)
        self.assertEqual([d.kind for d in ok_run.deliverables.order_by('kind')], ['report', 'reviews', 'topics'])

    def test_opt_in_llm_job_persists_across_processes(self):
        corpus = [{'asin': 'B0TEST1234', 'rating': 5, 'text': f'Review {i}', 'date': '2026-12-10'}
                  for i in range(30)]

        class FakeLlmResponse:
            status_code = 200

            @staticmethod
            def json():
                return {'choices': [{'message': {'content': json.dumps({
                    'summary': 'ok', 'topics': [], 'insights': []})}}],
                        'usage': {'total_tokens': 100}}

        with override_settings(
            STORE_SENTIMENT_LLM_API_KEY='unit-test-llm-key',
            STORE_SENTIMENT_REVIEWS_CORPUS=corpus,
        ), patch('requests.post', return_value=FakeLlmResponse()):
            quote = self.quote(product_ref='https://www.amazon.com/dp/B0TEST1234').json()['quote']
            started = self.start(quote['quote_id']).json()['run']
        run = StoreRun.objects.get(number=started['run_id'])
        self.assertEqual(run.state, 'running')
        self.assertEqual(store_sentiment.get_job(run.job_id)['valid_review_count'], 30)
        with patch.multiple('backend.store_sentiment', configured=lambda: True,
                            submit=lambda *a, **k: run.job_id,
                            get_job=store_sentiment.get_job, cancel=store_sentiment.cancel):
            store_runs.advance(run.pk, force=True)
        run.refresh_from_db()
        self.assertEqual((run.state, run.charged, run.sample_size), ('delivered', 200, 30))
