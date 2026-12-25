"""Sage Store for the desktop App: bearer-only `/api/desktop/store/*` on the web Store handlers."""
import json
import os
from datetime import timedelta
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import desktop_auth, store_review, store_runs
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .models import AuditEvent, BillingAccount, ExternalIdentity, Membership, StoreAppeal, StoreDemandSignup, StoreQuote, StoreRun, StoreWorkflow
from .store_key_tests import make_user, personal
from .store_run_tests import PNG, BenchMixin
from .store_v2_serializers import assert_seller_payload_clean

STORE_SCOPE = 'desktop.store'


class DesktopStoreBase(BenchMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.start_bench()
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        desktop_auth.reset_jwks_cache()
        keys = [public_jwk(self.rsa_key, 'rsa-1', 'RS256')]
        fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: keys)
        fetch.start()
        self.addCleanup(fetch.stop)
        env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE, 'SAGE_DESKTOP_STORE_SCOPE': STORE_SCOPE,
        })
        env.start()
        self.addCleanup(env.stop)
        self.owner = self.identity('owner')
        self.account = personal(self.owner)
        self.client = Client(enforce_csrf_checks=True)

    def identity(self, name):
        user = make_user(name)
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-' + name, user=user)
        return user

    def token(self, user=None, scope=f'{SCOPE} {STORE_SCOPE}'):
        now = int(timezone.now().timestamp())
        return sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': 'subject-' + (user or self.owner).username,
                     'client_id': CLIENT_ID, 'scope': scope, 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-1')

    def headers(self, user=None, account=None, scope=None):
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + (self.token(user) if scope is None else self.token(user, scope))}
        account = self.account if account is None else account
        if account:
            headers['HTTP_X_BILLING_ACCOUNT'] = str(account.pk if hasattr(account, 'pk') else account)
        return headers

    def get(self, path, user=None, account=None, **extra):
        return self.client.get('/api/desktop/store/' + path, **{**self.headers(user, account), **extra})

    def post(self, path, data, user=None, account=None):
        return self.client.post('/api/desktop/store/' + path, json.dumps(data), content_type='application/json',
                                **self.headers(user, account))

    def grant(self, quantity='100', account=None):
        grant_credits(account or self.account, 'purchased', 'fixture-' + quantity, quantity,
                      timezone.now() + timedelta(days=30))

    def upload(self, count=1, user=None, account=None):
        ids = []
        for index in range(count):
            response = self.client.post('/api/desktop/store/files', {
                'purpose': 'input', 'file': SimpleUploadedFile(f'{index + 1}-poster.png', PNG, 'image/png')},
                **self.headers(user, account))
            self.assertEqual(response.status_code, 201, response.content)
            ids.append(response.json()['file']['id'])
        return ids

    def quote(self, count=1, user=None, account=None):
        response = self.post('quotes', {'workflow': 'content-review', 'category': '吸奶器',
                                        'file_ids': self.upload(count, user, account)}, user, account)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()['quote']

    def start(self, quote_id, user=None, account=None, expect=201):
        response = self.post('runs', {'quote_id': quote_id}, user, account)
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()['run']


class DesktopStoreAuthTests(DesktopStoreBase):
    def assertRefused(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {'state': 'refused', 'code': code}))

    def test_bearer_with_store_scope_is_the_only_way_in(self):
        self.assertRefused(self.client.get('/api/desktop/store/accounts'), 401, 'desktop-bearer-required')
        self.assertRefused(self.get('accounts', account=False, **{'HTTP_AUTHORIZATION': 'Bearer ' + self.token(scope=SCOPE)}),
                           403, 'desktop-token-scope-denied')
        session = Client(enforce_csrf_checks=True)
        session.force_login(self.owner)
        self.assertRefused(session.get('/api/desktop/store/accounts'), 401, 'desktop-bearer-required')
        with mock.patch.dict(os.environ, {'SAGE_DESKTOP_STORE_SCOPE': 'sage.store.write'}):
            self.assertRefused(self.get('accounts', account=False), 403, 'desktop-token-scope-denied')
        self.assertEqual(self.get('accounts', account=False).status_code, 200)

    def test_a_session_for_someone_else_never_changes_the_actor(self):
        other = self.identity('other')
        personal(other)
        self.client.force_login(other)
        body = self.get('accounts', account=False).json()
        self.assertEqual(body['user']['id'], str(self.owner.pk))
        self.assertEqual([row['id'] for row in body['accounts']], [str(self.account.pk)])

    def test_accounts_lists_only_active_memberships(self):
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=self.owner, role='member')
        left = BillingAccount.objects.create(kind='business', name='已离开')
        Membership.objects.create(account=left, user=self.owner, role='member', is_active=False)
        body = self.get('accounts', account=False).json()
        self.assertEqual(body['user'], {'id': str(self.owner.pk), 'display_name': 'owner'})
        self.assertEqual(body['accounts'], [
            {'id': str(self.account.pk), 'name': 'owner · 个人', 'kind': 'personal', 'role': 'owner'},
            {'id': str(business.pk), 'name': '众妙之门', 'kind': 'business', 'role': 'member'}])
        self.assertEqual(self.get('accounts?x=1', account=False).json()['error']['code'], 'INVALID_REQUEST')
        refused = self.client.post('/api/desktop/store/accounts', **self.headers(account=False))
        self.assertEqual((refused.status_code, refused['Allow']), (405, 'GET'))

    def test_account_header_is_required_and_must_be_an_active_membership(self):
        missing = self.get('runs', account=False)
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))
        other = self.identity('other')
        foreign = personal(other)
        left = BillingAccount.objects.create(kind='business', name='已离开')
        Membership.objects.create(account=left, user=self.owner, role='member', is_active=False)
        for account in (foreign, left, 'not-a-uuid'):
            refused = self.get('runs', account=account)
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (403, 'ACCOUNT_UNAVAILABLE'))
        self.assertEqual(self.get('runs').status_code, 200)
        unknown = self.get('nothing-here')
        self.assertEqual((unknown.status_code, unknown.json()['error']['code']), (404, 'NOT_FOUND'))


class DesktopStoreRunTests(DesktopStoreBase):
    def test_upload_quote_and_run_from_the_app(self):
        self.grant()
        funding = self.get('funding?workflow=content-review').json()
        self.assertEqual((funding['runnable'], funding['trial_available'], funding['funding']['available']),
                         (True, True, '100'))
        quote = self.quote(7)
        self.assertEqual((quote['units'], quote['trial_units'], quote['paid_units'], quote['max_credits']),
                         (7, 5, 2, 20))
        self.assertEqual(StoreQuote.objects.get(code=quote['quote_id']).source, 'app')
        run = self.start(quote['quote_id'])
        self.assertEqual((run['state'], run['source'], run['reserved']), ('running', 'app', 20))
        self.assertEqual(self.start(quote['quote_id'], expect=200)['run_id'], run['run_id'])
        row = self.drive(run['run_id'])
        self.assertEqual((row.state, row.source, row.started_by, row.charged), ('delivered', 'app', self.owner, 20))
        detail = self.get(f"runs/{run['run_id']}").json()['run']
        self.assertEqual((detail['source'], len(detail['unit_rows'])), ('app', 7))
        listed = self.get('runs').json()
        self.assertEqual([item['run_id'] for item in listed['items']], [run['run_id']])
        usage = self.get('usage?group=source').json()
        self.assertEqual([(item['id'], item['units']) for item in usage['items']], [('app', 7)])

        web = Client()
        web.force_login(self.owner)
        session = web.get('/api/auth/session').json()
        self.assertEqual(session['active_account_id'], str(self.account.pk))
        self.assertEqual([item['run_id'] for item in web.get('/api/store/runs').json()['items']], [run['run_id']])
        self.assertEqual(web.get(f"/api/store/runs/{run['run_id']}").json()['run']['source'], 'app')

    @override_settings(STORE_REVIEW_KEY='')
    def test_unconfigured_workbench_returns_preparation_prompt(self):
        quote = self.quote(1)
        response = self.post('runs', {'quote_id': quote['quote_id']})
        self.assertEqual(response.status_code, 409, response.content)
        error = response.json()['error']
        self.assertEqual(error['code'], 'WORKFLOW_NOT_READY')
        self.assertIn('准备', error['message'])
        for jargon in ('ENGINE', 'LLM', 'API', '503'):
            self.assertNotIn(jargon, error['message'])
        self.assertFalse(StoreRun.objects.filter(quote__code=quote['quote_id']).exists())

    def test_unconfigured_sentiment_synthetic_demo_runs_from_desktop(self):
        with override_settings(
            STORE_SENTIMENT_ENGINE_URL='', STORE_SENTIMENT_ENGINE_KEY='',
            STORE_SENTIMENT_LLM_API_KEY='', STORE_SENTIMENT_LLM_BASE_URL='https://api.deepseek.com',
            STORE_SENTIMENT_REVIEWS_JSONL='', STORE_SENTIMENT_REVIEWS_CORPUS=None,
        ):
            StoreWorkflow.objects.filter(pk='user-sentiment-analysis').update(status='preparing')
            listed = self.get('workflows').json()['items']
            sentiment = next(row for row in listed if row['slug'] == 'user-sentiment-analysis')
            self.assertEqual((sentiment['status'], sentiment['runnable']), ('preparing', False))

            quote_response = self.post('quotes', {
                'workflow': 'user-sentiment-analysis',
                'product_ref': 'https://www.amazon.com/dp/SYN0000101',
                'review_window_days': 90,
            })
            self.assertEqual(quote_response.status_code, 201, quote_response.content)
            quote = quote_response.json()['quote']
            self.assertEqual((quote['unit_price'], quote['max_credits'], quote['beta']), (0, 0, False))
            self.assertIn('合成基准', quote['summary'])

            started = self.post('runs', {'quote_id': quote['quote_id']})
            self.assertEqual(started.status_code, 201, started.content)
            run = started.json()['run']
            self.assertEqual((run['source'], run['state'], run['charged'], run['sample_size']),
                             ('app', 'delivered', 0, 128))
            self.assertEqual([item['kind'] for item in run['deliverables']], ['report', 'reviews', 'topics'])

    def test_retry_a_failed_app_run_makes_a_new_app_quote(self):
        self.bench.submit_errors = [store_review.ReviewError('BAD_RESPONSE', retryable=False)]
        run = self.start(self.quote(1)['quote_id'])
        self.assertEqual((run['state'], run['failure_code']), ('failed', 'INPUT_REJECTED'))
        self.assertEqual((run['is_partial_delivery'], run['unfrozen_credits'], run['failed_units'],
                          run['succeeded_units'], run['pending_units'], run['total_units']),
                         (False, run['max_credits'], 1, 0, 0, 1))
        self.assertEqual(len(run['retained_input_file_ids']), 1)
        retry = self.post(f"runs/{run['run_id']}/retry", {})
        self.assertEqual((retry.status_code, retry.json()['quote']['units']), (201, 1))
        retried_quote = retry.json()['quote']
        self.assertEqual(StoreQuote.objects.get(code=retried_quote['quote_id']).source, 'app')
        retried_run = self.start(retried_quote['quote_id'])
        self.assertEqual(retried_run['retained_input_file_ids'], run['retained_input_file_ids'])
        other = self.identity('other')
        Membership.objects.create(account=self.account, user=other, role='billing_admin')
        refused = self.post(f"runs/{run['run_id']}/retry", {}, user=other)
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (409, 'RUN_NOT_RETRYABLE'))

    def test_desktop_appeal_materials_decision_billing_and_usage_round_trip(self):
        self.grant('100')
        trial_run = self.start(self.quote(1)['quote_id'])
        self.drive(trial_run['run_id'])
        self.assertEqual((trial_run['is_partial_delivery'],), (False,))

        paid_run = self.start(self.quote(2)['quote_id'])
        self.drive(paid_run['run_id'])
        paid_detail = self.get(f"runs/{paid_run['run_id']}").json()['run']
        self.assertEqual((paid_detail['charged'], paid_detail['unfrozen_credits'], paid_detail['is_partial_delivery'],
                          paid_detail['succeeded_units'], paid_detail['failed_units'], paid_detail['total_units']),
                         (20, 0, False, 2, 0, 2))

        filed = self.post(f"runs/{paid_run['run_id']}/appeal", {
            'units': ['1', '2'], 'item': 'legal', 'reason': '第 1 张误判',
        })
        self.assertEqual(filed.status_code, 200, filed.content)
        added = self.post(f"runs/{paid_run['run_id']}/materials", {'note': '补充原图对比'})
        self.assertEqual(added.status_code, 200, added.content)
        open_appeal = added.json()['run']['appeal']
        self.assertEqual((open_appeal['materials_count'], len(open_appeal['materials']),
                          open_appeal['decided_credits_refunded'], open_appeal['reviewer_role_label']),
                         (1, 1, 0, '律衡合规复核'))
        assert_seller_payload_clean(added.json()['run'])

        appeal = StoreAppeal.objects.get(run__number=paid_run['run_id'])
        store_runs.decide_appeal(appeal, {'1': 'upheld', '2': 'rejected'}, '第 1 张确实误判', 'secret-op-name')

        detail = self.get(f"runs/{paid_run['run_id']}").json()['run']
        decided = detail['appeal']
        self.assertEqual((decided['decided_credits_refunded'], decided['decision_reason'],
                          decided['reviewer_role_label'], decided['materials_count']),
                         (10, '第 1 张确实误判', '律衡合规复核', 1))
        self.assertNotIn('decided_by', decided)
        self.assertNotIn('secret-op-name', json.dumps(detail, ensure_ascii=False))
        assert_seller_payload_clean(detail)

        billing = self.client.get('/api/desktop/billing', **self.headers()).json()
        self.assertEqual((billing['credits']['refunded'], billing['credits']['available']), ('10', '90'))

        # Partial delivery of 3 paid images (2 reviewed billable + 1 rejected) emits reservation_unfreeze.
        self.bench.rejected = ['u3']
        partial_run = self.start(self.quote(3)['quote_id'])
        self.drive(partial_run['run_id'])
        partial = self.get(f"runs/{partial_run['run_id']}").json()['run']
        self.assertEqual((partial['is_partial_delivery'], partial['succeeded_units'], partial['failed_units'],
                          partial['pending_units'], partial['total_units'],
                          partial['unfrozen_credits'], partial['unit_price_credits']),
                         (True, 2, 1, 0, 3, 10, 10))

        usage_items = self.client.get('/api/desktop/usage', **self.headers()).json()['items']
        appeal_entry = next(row for row in usage_items if row['entry_category'] == 'appeal_refund')
        self.assertEqual((appeal_entry['ledger_category'], appeal_entry['reference_type'],
                          appeal_entry['appeal_number'], appeal_entry['run_number']),
                         ('refund', 'appeal_refund', appeal.number, paid_run['run_id']))
        unfreeze_entry = next(row for row in usage_items if row['entry_category'] == 'reservation_unfreeze')
        self.assertEqual((unfreeze_entry['ledger_category'], unfreeze_entry['reference_type'],
                          unfreeze_entry['run_number'], unfreeze_entry['appeal_number']),
                         ('unfreeze', 'reservation_unfreeze', partial_run['run_id'], None))
        self.assertNotEqual(appeal_entry['ledger_category'], unfreeze_entry['ledger_category'])
        self.assertTrue(any(row['entry_category'] == 'run_reserve' and row['run_number'] == paid_run['run_id']
                            and row['reference_type'] == 'store_run' for row in usage_items))
        self.assertTrue(any(row['entry_category'] == 'run_charge' and row['run_number'] == paid_run['run_id']
                            and row['reference_type'] == 'store_run' for row in usage_items))

    def test_quotes_and_runs_stay_inside_the_named_account_and_role(self):
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=self.owner, role='owner')
        employee = self.identity('employee')
        Membership.objects.create(account=business, user=employee, role='member')
        colleague = self.identity('colleague')
        Membership.objects.create(account=business, user=colleague, role='member')
        self.grant(account=business)
        run = self.start(self.quote(1, employee, business)['quote_id'], employee, business)
        self.assertEqual(StoreRun.objects.get(number=run['run_id']).account, business)

        self.assertEqual([item['run_id'] for item in self.get('runs', account=business).json()['items']],
                         [run['run_id']])
        self.assertEqual(self.get('runs').json()['items'], [])
        self.assertEqual(self.get(f"runs/{run['run_id']}").status_code, 404)
        mine = self.get('runs', colleague, business).json()
        self.assertEqual((mine['scope'], mine['items']), ('mine', []))
        self.assertEqual(self.get(f"runs/{run['run_id']}", colleague, business).status_code, 404)
        foreign_quote = self.quote(1)
        start = self.post('runs', {'quote_id': foreign_quote['quote_id']}, employee, business)
        self.assertEqual((start.status_code, start.json()['error']['code']), (409, 'QUOTE_EXPIRED'))
        file_id = self.upload(1)[0]
        cross = self.post('quotes', {'workflow': 'content-review', 'category': '吸奶器', 'file_ids': [file_id]},
                          employee, business)
        self.assertEqual((cross.status_code, cross.json()['error']['code']), (422, 'INPUT_INVALID'))


class DesktopStoreCatalogTests(DesktopStoreBase):
    def test_workflows_with_and_without_an_account(self):
        anonymous = self.get('workflows', account=False).json()
        self.assertEqual((anonymous['authenticated'], anonymous['account_id']), (True, None))
        review = next(item for item in anonymous['items'] if item['slug'] == 'content-review')
        self.assertNotIn('trial_available', review)
        named = self.get('workflows').json()
        self.assertEqual(named['account_id'], str(self.account.pk))
        review = next(item for item in named['items'] if item['slug'] == 'content-review')
        self.assertTrue(review['trial_available'])
        other = personal(self.identity('other'))
        self.assertEqual(self.get('workflows', account=other).status_code, 403)

    def test_signup_records_the_named_account(self):
        workflow = StoreWorkflow.objects.filter(status='preparing').first()
        self.assertIsNotNone(workflow)
        missing = self.post('signups', {'workflow': workflow.slug, 'notify': True}, account=False)
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (400, 'ACCOUNT_CONTEXT_REQUIRED'))
        created = self.post('signups', {'workflow': workflow.slug, 'notify': True})
        self.assertEqual((created.status_code, created.json()['created']), (201, True))
        signup = StoreDemandSignup.objects.get(workflow=workflow, user=self.owner)
        self.assertEqual(signup.account, self.account)
        again = self.post('signups', {'workflow': workflow.slug, 'notify': False})
        self.assertEqual((again.status_code, again.json()['created']), (200, False))
        self.assertEqual(self.get('signups').status_code, 405)

class DesktopStoreSharedTests(DesktopStoreBase):
    def test_web_runs_show_in_the_app_with_working_signed_links(self):
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.owner)
        headers = {'HTTP_X_CSRFTOKEN': web.get('/api/auth/session').json()['csrf_token'],
                   'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}
        upload = {'purpose': 'input', 'file': SimpleUploadedFile('1.png', PNG, 'image/png')}
        file_id = web.post('/api/store/files', upload, **headers).json()['file']['id']
        quote = web.post('/api/store/quotes', json.dumps({'workflow': 'content-review', 'category': '吸奶器',
                                                         'file_ids': [file_id]}),
                         content_type='application/json', **headers).json()['quote']
        run = web.post('/api/store/runs', json.dumps({'quote_id': quote['quote_id']}),
                       content_type='application/json', **headers).json()['run']
        self.drive(run['run_id'])
        detail = self.get(f"runs/{run['run_id']}").json()['run']
        self.assertEqual((detail['source'], detail['state']), ('web', 'delivered'))
        link = detail['summary_csv']['zh']
        self.assertEqual(self.fetch(link).status_code, 200)
        self.assertEqual(self.fetch(link.replace('sig=', 'sig=0')).status_code, 404)
        StoreRun.objects.filter(number=run['run_id']).update(purged_at=timezone.now())
        self.assertEqual(self.fetch(link).status_code, 404)

    def test_billing_admin_sees_account_runs_and_limits_and_audit_follow_the_web(self):
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=self.owner, role='member')
        admin = self.identity('admin')
        Membership.objects.create(account=business, user=admin, role='billing_admin')
        run = self.start(self.quote(1, account=business)['quote_id'], account=business)
        listed = self.get('runs', admin, business).json()
        self.assertEqual((listed['scope'], [item['run_id'] for item in listed['items']]), ('account', [run['run_id']]))
        with mock.patch('backend.store_web.UPLOADS_PER_HOUR', 1):
            limited = self.client.post('/api/desktop/store/files', {
                'purpose': 'input', 'file': SimpleUploadedFile('2.png', PNG, 'image/png')}, **self.headers(account=business))
        self.assertEqual((limited.status_code, limited.json()['error']['code']), (429, 'RATE_LIMITED'))
        workflow = StoreWorkflow.objects.filter(status='preparing').first()
        self.post('signups', {'workflow': workflow.slug, 'notify': True}, account=business)
        self.assertTrue(AuditEvent.objects.filter(actor=self.owner, account=business, action='store.demand_signup').exists())
