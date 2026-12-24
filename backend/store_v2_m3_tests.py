"""Sage Store v2 M3 automated verification suite (TKT-09).

Covers:
1. Synthetic sandbox trials & remote run governance (`store_v2_trial_remote.py`):
   - Wave-1 `SOURCED_SYNTHETIC` zero-cost sandbox vs Wave-2 5-class `explicit_gap` redirect
   - `execution_mode="standalone"`, `D08-08` dual-core stop vs reservation release audit
   - `bind-matter` regex validation, `client_request_id` idempotency, zero extra charge/rerun,
     `requires_independent_receiver_acceptance=True`, and creator self-accept 409 block
2. AccessPlan HMAC-SHA256 snapshot & Desktop Bearer AccessReceipt (`store_v2_access.py` + `desktop_store.py`):
   - Zero-credential `sage://store/access-plan?code=...` & `.sage-plan.json`, Sanbao 5-bucket mapping
   - Web Session rejected on `/api/desktop/store/access-plans/<code>/receipt` (401 bearer-required)
   - Web track has zero self-sign receipt endpoints
   - Cross-tenant 403/404 blocks, digest mismatch 422, partial success locked to `partial_blocked`
3. Lifecycle governance 5 sub-domains (`store_v2_governance.py`):
   - `owned` 7D gates + `D04-05` zero internal code leak
   - `entitlements` personal verified vs enterprise pending primary admin (`formal_activation_allowed`)
     + `license_is_not_auto_mount` / `unsubscribe_is_not_auto_uninstall`
   - `versions/switch` 4D escalation block (`409 REQUIRES_UPGRADE_ACCESS_PLAN`) vs safe `pin`
   - `exit` 6-boolean matrix validation, mandatory `handover_assignee` (`422`), and `#WO-108` /
     cross-capability shared dependency lock (`409 SHARED_DEPENDENCY_LOCKED`)
"""

from __future__ import annotations

from datetime import timedelta
import json
import os
from pathlib import Path
from unittest import mock
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import Client, TestCase
from django.utils import timezone

from . import desktop_auth, store_runs
from .commerce.billing import grant_credits
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import WorkflowRef
from .models import (
    ExternalIdentity,
    Membership,
    StoreApiKey,
    StoreQuote,
    StoreRun,
    StoreWorkflow,
)
from .store_v2_m1_tests import SYNTHETIC_FIXTURE_PATH, seed_synthetic_store_v1

STORE_SCOPE = 'desktop.store'


class StoreV2TrialAndRemoteGovernanceTests(TestCase):
    """TKT-09 Part 1: Synthetic sandbox, D08-08 stop/release separation, and bind-matter."""

    @classmethod
    def setUpTestData(cls):
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.biz_account = seeded['accounts']['tenant_syn_01']
        cls.owner_user = seeded['users']['syn_aurora_owner']
        cls.operator_user = seeded['users']['syn_aurora_operator']
        cls.foreign_account = seeded['accounts']['tenant_syn_02']
        cls.foreign_user = seeded['users']['syn_harbor_owner']
        grant_credits(
            cls.biz_account,
            'purchased',
            'syn-m3-grant',
            '500',
            timezone.now() + timedelta(days=30),
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def _login(self, user) -> str:
        self.client.force_login(user)
        return self.client.get('/api/auth/session').json()['csrf_token']

    def _create_run(self, *, state: str = 'delivered', settle_error: str = '') -> StoreRun:
        now = timezone.now()
        wf = StoreWorkflow.objects.get(pk='content-review')
        q_code = store_runs._code('Q', 7)
        r_num = store_runs._code('R', 9)
        quote = StoreQuote.objects.create(
            code=q_code,
            account=self.biz_account,
            workflow=wf,
            source='web',
            created_by=self.owner_user,
            category='家居',
            units=3,
            unit_price=10,
            list_max=30,
            max_credits=30,
            expires_at=now + timedelta(minutes=30),
        )
        return StoreRun.objects.create(
            number=r_num,
            account=self.biz_account,
            workflow=wf,
            quote=quote,
            source='web',
            started_by=self.owner_user,
            state=state,
            category='家居',
            unit_price=10,
            units=3,
            reserved=30,
            charged=10 if state == 'delivered' else 0,
            reservation_id='rsv_syn_m3_01',
            settle_error=settle_error,
            finished_at=now if state in ('delivered', 'cancelled', 'failed') else None,
            retain_until=now + timedelta(days=30),
        )

    def test_synthetic_sandbox_wave1_zero_cost_vs_wave2_explicit_gap(self):
        quotes_before = StoreQuote.objects.count()
        runs_before = StoreRun.objects.count()

        wf_res = self.client.get(
            '/api/store/v1/trials/synthetic',
            {'slug': 'industrial-content-audit', 'instance': 'inst_syn_01'},
        )
        self.assertEqual(wf_res.status_code, 200)
        wf_body = wf_res.json()
        self.assertEqual(wf_body['slug'], 'content-review')
        self.assertEqual(wf_body['source_tier'], 'SOURCED_SYNTHETIC')
        self.assertTrue(wf_body['sandbox_eligible'])
        self.assertEqual(wf_body['quota_and_isolation_policy']['credits_consumed'], 0)
        self.assertEqual(wf_body['quota_and_isolation_policy']['max_trial_images'], 5)
        self.assertEqual(wf_body['quota_and_isolation_policy']['auto_recycle_hours'], 72)
        self.assertEqual(len(wf_body['deliverable_anatomy']['benchmark_states']), 3)

        for wave2_slug in (
            'creative-compliance-workbench',
            'review-topic-clustering',
            'platform-general-compliance-pack',
            'category-rubric-maternity-baby',
            'public-review-collector-service',
        ):
            gap_res = self.client.get('/api/store/v1/trials/synthetic', {'slug': wave2_slug})
            self.assertEqual(gap_res.status_code, 200)
            gap_body = gap_res.json()
            self.assertFalse(gap_body['sandbox_eligible'])
            self.assertEqual(gap_body['supply_state'], 'explicit_gap')
            self.assertIn('/store/gap/', gap_body['gap_redirect']['recommended_route'])

        self.assertEqual(StoreQuote.objects.count(), quotes_before)
        self.assertEqual(StoreRun.objects.count(), runs_before)

    def test_default_account_fallback_only_auto_selects_unique_active_membership(self):
        from django.contrib.auth import get_user_model
        from .models import BillingAccount

        solo = get_user_model().objects.create_user(username='solo-trial-user', first_name='Solo')
        first_account = BillingAccount.objects.create(
            kind='personal', personal_owner=solo, name='Solo Personal'
        )
        Membership.objects.create(account=first_account, user=solo, role='owner', is_active=True)
        single_client = Client()
        single_client.force_login(solo)
        single = single_client.get('/api/store/v1/access-plans')
        self.assertEqual(single.status_code, 200, single.content)

        second_account = BillingAccount.objects.create(kind='business', name='Solo Second')
        Membership.objects.create(account=second_account, user=solo, role='owner', is_active=True)
        multi_client = Client()
        multi_client.force_login(solo)
        ambiguous = multi_client.get('/api/store/v1/access-plans')
        self.assertEqual(ambiguous.status_code, 400, ambiguous.content)
        self.assertEqual(ambiguous.json()['error']['code'], 'ACCOUNT_REQUIRED')
        explicit = multi_client.get(
            '/api/store/v1/access-plans',
            HTTP_X_BILLING_ACCOUNT=str(first_account.id),
        )
        self.assertEqual(explicit.status_code, 200, explicit.content)

    def test_d08_08_stop_and_release_separation_never_fabricates_release(self):
        csrf = self._login(self.owner_user)
        headers = {
            'HTTP_X_CSRFTOKEN': csrf,
            'HTTP_X_BILLING_ACCOUNT': str(self.biz_account.id),
        }

        # Cancelled run with unsettled ledger error MUST report reconciliation_pending (NOT released)
        unsettled_run = self._create_run(state='cancelled', settle_error='LEDGER_BUSY')
        gov_res = self.client.get(
            f'/api/store/v1/runs/{unsettled_run.number}/governance',
            HTTP_X_BILLING_ACCOUNT=str(self.biz_account.id),
        )
        self.assertEqual(gov_res.status_code, 200)
        gov = gov_res.json()
        self.assertEqual(gov['execution_mode'], 'standalone')
        self.assertFalse(gov['auto_create_matter'])
        audit = gov['stop_and_release_audit']
        self.assertEqual(audit['execution_stop_state'], 'stopped')
        self.assertEqual(audit['reservation_release_state'], 'reconciliation_pending')
        self.assertEqual(audit['released_credits'], 0)
        self.assertTrue(audit['reconciliation_pending'])

        # Stopping a queued run separates stop request from credit settlement verification
        queued_run = self._create_run(state='queued')
        with mock.patch('backend.store_runs.advance'):
            stop_res = self.client.post(
                f'/api/store/v1/runs/{queued_run.number}/stop',
                json.dumps({}),
                content_type='application/json',
                **headers,
            )
        self.assertEqual(stop_res.status_code, 200, stop_res.content)
        stop_audit = stop_res.json()['stop_and_release_audit']
        self.assertEqual(stop_audit['execution_stop_state'], 'stop_requested')
        self.assertEqual(stop_audit['reservation_release_state'], 'held')
        self.assertEqual(stop_audit['released_credits'], 0)

    def test_bind_matter_idempotency_invalid_regex_zero_charge_and_independent_receiver(self):
        csrf = self._login(self.owner_user)
        acct_hdr = str(self.biz_account.id)
        delivered_run = self._create_run(state='delivered')

        quotes_before = StoreQuote.objects.count()
        runs_before = StoreRun.objects.count()
        avail_before = store_runs.funding(self.biz_account, 'web', None)['available']

        # 1. Invalid matter numbers (lowercase, real-ASIN shape, overlong digits, PII text) -> 422
        bad_refs = (
            'm-204',
            'B0' + '9X123456',
            'M-1234567',
            'ABCDE-12',
            'M-204 带私密客户备注文本',
            'ops' + '@' + 'example.test',
        )
        for bad in bad_refs:
            res = self.client.post(
                f'/api/store/v1/runs/{delivered_run.number}/bind-matter',
                json.dumps({'matter_ref': bad}),
                content_type='application/json',
                HTTP_X_CSRFTOKEN=csrf,
                HTTP_X_BILLING_ACCOUNT=acct_hdr,
            )
            self.assertEqual(res.status_code, 422, (bad, res.content))
            self.assertEqual(res.json()['error']['code'], 'INVALID_MATTER_REF')

        # 2. First valid bind succeeds (201) and repeat with same client_request_id is idempotent (200)
        req_id = str(uuid.uuid4())
        first = self.client.post(
            f'/api/store/v1/runs/{delivered_run.number}/bind-matter',
            json.dumps({'matter_ref': 'M-204', 'client_request_id': req_id}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(first.status_code, 201, first.content)
        b_data = first.json()['matter_binding']
        self.assertEqual(b_data['matter_ref'], 'M-204')
        self.assertFalse(b_data['re_executed'])
        self.assertEqual(b_data['additional_credits_charged'], 0)
        self.assertIs(b_data['requires_independent_receiver_acceptance'], True)

        replay = self.client.post(
            f'/api/store/v1/runs/{delivered_run.number}/bind-matter',
            json.dumps({'matter_ref': '#M-204', 'client_request_id': req_id}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.json()['idempotent_replay'])

        # 3. Zero extra StoreQuote / StoreRun / credit deduction
        self.assertEqual(StoreQuote.objects.count(), quotes_before)
        self.assertEqual(StoreRun.objects.count(), runs_before)
        self.assertEqual(store_runs.funding(self.biz_account, 'web', None)['available'], avail_before)

        # 4. Creator cannot self-accept; independent colleague succeeds
        self_accept = self.client.post(
            f'/api/store/v1/runs/{delivered_run.number}/confirm-matter-receipt',
            json.dumps({'decision': 'accept'}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(self_accept.status_code, 409)
        self.assertEqual(self_accept.json()['error']['code'], 'INDEPENDENT_RECIPIENT_REQUIRED')

        op_csrf = self._login(self.operator_user)
        indep_accept = self.client.post(
            f'/api/store/v1/runs/{delivered_run.number}/confirm-matter-receipt',
            json.dumps({'decision': 'accept'}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=op_csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(indep_accept.status_code, 200)
        self.assertEqual(
            indep_accept.json()['matter_binding']['recipient_acceptance_state'],
            'accepted_by_recipient',
        )


class StoreV2AccessPlanAndDesktopReceiptTests(TestCase):
    """TKT-09 Part 2: Web AccessPlan HMAC snapshot vs Desktop Bearer AccessReceipt pairing."""

    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.account_a = seeded['accounts']['tenant_syn_01']
        cls.user_a = seeded['users']['syn_aurora_owner']
        cls.account_b = seeded['accounts']['tenant_syn_02']
        cls.user_b = seeded['users']['syn_harbor_owner']

        ExternalIdentity.objects.create(issuer=ISSUER, subject='sub-aurora', user=cls.user_a)
        ExternalIdentity.objects.create(issuer=ISSUER, subject='sub-harbor', user=cls.user_b)

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        keys = [public_jwk(self.rsa_key, 'rsa-m3', 'RS256')]
        fetch_patch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: keys)
        fetch_patch.start()
        self.addCleanup(fetch_patch.stop)
        env_patch = mock.patch.dict(
            os.environ,
            {
                'SAGE_DESKTOP_OIDC_ISSUER': ISSUER,
                'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
                'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE,
                'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
                'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
                'SAGE_DESKTOP_STORE_SCOPE': STORE_SCOPE,
            },
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.web_client = Client(enforce_csrf_checks=True)
        self.desktop_client = Client(enforce_csrf_checks=True)

    def _bearer_token(self, subject: str) -> str:
        now = int(timezone.now().timestamp())
        return sign(
            {
                'iss': ISSUER,
                'aud': [AUDIENCE],
                'sub': subject,
                'client_id': CLIENT_ID,
                'scope': f'{SCOPE} {STORE_SCOPE}',
                'exp': now + 300,
                'nbf': now - 10,
            },
            self.rsa_key,
            'rsa-m3',
        )

    def _scope_payload(self) -> dict:
        return {
            'schema_version': '1.0',
            'brand': ['aurora_syn'],
            'market': ['US'],
            'channel': ['amazon'],
            'product': ['SYN0000101'],
            'period': {'mode': 'rolling_days', 'days': 90},
            'campaign': '*',
        }

    def test_web_session_rejected_on_desktop_receipt_and_partial_blocked_pairing(self):
        self.web_client.force_login(self.user_a)
        csrf_a = self.web_client.get('/api/auth/session').json()['csrf_token']

        # 1. Issue signed AccessPlan on Web track (plus client_request_id idempotent replay)
        req_id = str(uuid.uuid4())
        plan_req = {
            'client_request_id': req_id,
            'plan_kind': 'initial',
            'operating_scope': self._scope_payload(),
            'selected_slugs': ['content-review'],
        }
        created = self.web_client.post(
            '/api/store/v1/access-plans',
            json.dumps(plan_req),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf_a,
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(created.status_code, 201, created.content)
        plan = created.json()['access_plan']
        plan_code = plan['plan_code']
        self.assertEqual(plan['receipt_overall_state'], 'unknown')
        self.assertEqual(plan['launch_uri'], f'sage://store/access-plan?code={plan_code}')
        self.assertEqual(
            set(plan['sanbao_resource_mapping'].keys()),
            {'工作流', '专家', '知识中心', '扩展', '自动化'},
        )

        # Zero credentials in launch_uri and offline_bundle
        bundle_raw = json.dumps(plan['offline_bundle'], ensure_ascii=False)
        for forbidden_cred in ('sk-sage-', 'sessionid', 'csrftoken', 'Bearer '):
            self.assertNotIn(forbidden_cred, plan['launch_uri'])
            self.assertNotIn(forbidden_cred, bundle_raw)

        replay = self.web_client.post(
            '/api/store/v1/access-plans',
            json.dumps(plan_req),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf_a,
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()['access_plan']['plan_code'], plan_code)

        # 2. Web track has NO self-sign endpoint, and Web Session hitting desktop receipt is refused 401
        self.assertEqual(
            self.web_client.post(
                f'/api/store/v1/access-plans/{plan_code}/receipt',
                json.dumps({}),
                content_type='application/json',
                HTTP_X_CSRFTOKEN=csrf_a,
                HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
            ).status_code,
            404,
        )
        web_to_desktop = self.web_client.post(
            f'/api/desktop/store/access-plans/{plan_code}/receipt',
            json.dumps({'idempotency_key': 'web-forge'}),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf_a,
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(
            (web_to_desktop.status_code, web_to_desktop.json()),
            (401, {'state': 'refused', 'code': 'desktop-bearer-required'}),
        )

        # 3. Cross-account isolation on both Web and Desktop tracks -> 403/404
        self.assertEqual(
            self.web_client.get(
                f'/api/store/v1/access-plans/{plan_code}',
                HTTP_X_BILLING_ACCOUNT=str(self.account_b.id),
            ).status_code,
            403,
        )
        other_web = Client(enforce_csrf_checks=True)
        other_web.force_login(self.user_b)
        self.assertEqual(
            other_web.get(
                f'/api/store/v1/access-plans/{plan_code}',
                HTTP_X_BILLING_ACCOUNT=str(self.account_b.id),
            ).status_code,
            404,
        )

        token_b = self._bearer_token('sub-harbor')
        cross_desktop_get = self.desktop_client.get(
            f'/api/desktop/store/access-plans/{plan_code}',
            HTTP_AUTHORIZATION=f'Bearer {token_b}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_b.id),
        )
        self.assertEqual(cross_desktop_get.status_code, 403)
        self.assertEqual(cross_desktop_get.json()['error']['code'], 'ACCOUNT_MISMATCH')

        # 4. Valid Desktop Bearer pulls plan & reports partial component success -> strictly partial_blocked
        token_a = self._bearer_token('sub-aurora')
        pulled = self.desktop_client.get(
            f'/api/desktop/store/access-plans/{plan_code}',
            HTTP_AUTHORIZATION=f'Bearer {token_a}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(pulled.status_code, 200)
        plan_sha = pulled.json()['envelope']['payload_sha256']
        plan_items = pulled.json()['envelope']['payload']['items']

        # Missing host_version must be rejected instead of fabricated with a default
        missing_version_rcpt = self.desktop_client.post(
            f'/api/desktop/store/access-plans/{plan_code}/receipt',
            json.dumps({
                'idempotency_key': 'rcpt-no-version',
                'host_instance_id': 'sanbao-mac-01',
                'plan_sha256': plan_sha,
                'retain_safe_components': True,
                'items': [{'slug': it['slug'], 'state': 'succeeded'} for it in plan_items],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token_a}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(missing_version_rcpt.status_code, 422)
        self.assertEqual(missing_version_rcpt.json()['error']['code'], 'INVALID_REQUEST')

        # Tampered digest rejected 422
        tampered_rcpt = self.desktop_client.post(
            f'/api/desktop/store/access-plans/{plan_code}/receipt',
            json.dumps({
                'idempotency_key': 'rcpt-tamper',
                'host_instance_id': 'sanbao-mac-01',
                'host_version': '0.2.11',
                'plan_sha256': '0' * 64,
                'retain_safe_components': True,
                'items': [{'slug': it['slug'], 'state': 'succeeded'} for it in plan_items],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token_a}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(tampered_rcpt.status_code, 422)
        self.assertEqual(tampered_rcpt.json()['error']['code'], 'PLAN_DIGEST_MISMATCH')

        # Partial component success (one required component failed, others succeeded with retain_safe=True)
        partial_items = [
            {
                'slug': it['slug'],
                'state': 'failed' if it['slug'] == 'content-review' else 'succeeded',
                'retained_safe': it['slug'] != 'content-review',
                'reason_code': 'HOST_CONNECTOR_PENDING' if it['slug'] == 'content-review' else '',
            }
            for it in plan_items
        ]
        partial_res = self.desktop_client.post(
            f'/api/desktop/store/access-plans/{plan_code}/receipt',
            json.dumps({
                'idempotency_key': 'rcpt-partial-01',
                'host_instance_id': 'sanbao-mac-01',
                'host_version': '0.2.11',
                'plan_sha256': plan_sha,
                'retain_safe_components': True,
                'items': partial_items,
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token_a}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(partial_res.status_code, 200, partial_res.content)
        self.assertEqual(partial_res.json()['plan_state'], 'partial_blocked')
        self.assertEqual(partial_res.json()['receipt']['overall_state'], 'partial_blocked')
        self.assertEqual(partial_res.json()['receipt']['host_signature_verification_state'], 'unverified')

        web_after = self.web_client.get(
            f'/api/store/v1/access-plans/{plan_code}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        ).json()['access_plan']
        self.assertEqual(web_after['plan_state'], 'partial_blocked')
        self.assertEqual(web_after['receipt_overall_state'], 'partial_blocked')

        list_res = self.web_client.get(
            '/api/store/v1/access-plans',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.json()['items'][0]['plan_code'], plan_code)

        # 5. Full component remediation transitions partial_blocked -> succeeded and locks final state
        full_res = self.desktop_client.post(
            f'/api/desktop/store/access-plans/{plan_code}/receipt',
            json.dumps({
                'idempotency_key': 'rcpt-full-02',
                'host_instance_id': 'sanbao-mac-01',
                'host_version': '0.2.11',
                'plan_sha256': plan_sha,
                'retain_safe_components': True,
                'items': [{'slug': it['slug'], 'state': 'succeeded'} for it in plan_items],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token_a}',
            HTTP_X_BILLING_ACCOUNT=str(self.account_a.id),
        )
        self.assertEqual(full_res.status_code, 200)
        self.assertEqual(full_res.json()['plan_state'], 'succeeded')


class StoreV2LifecycleGovernanceTests(TestCase):
    """TKT-09 Part 3: owned, entitlements, versions/switch 409 guard, and 6-step exit locks."""

    @classmethod
    def setUpTestData(cls):
        fixture_data = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
        seeded = seed_synthetic_store_v1(fixture_data)
        cls.biz_account = seeded['accounts']['tenant_syn_01']
        cls.biz_owner = seeded['users']['syn_aurora_owner']
        cls.biz_operator = seeded['users']['syn_aurora_operator']
        cls.personal_account = seeded['accounts']['tenant_syn_02']
        cls.personal_owner = seeded['users']['syn_harbor_owner']

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def _login(self, user) -> str:
        self.client.force_login(user)
        return self.client.get('/api/auth/session').json()['csrf_token']

    def _full_exit_matrix(self) -> dict[str, bool]:
        return {
            'revoke_credentials': True,
            'stop_inflight_and_triggers': True,
            'reconcile_obligations': True,
            'unmount_workspace_refs': True,
            'terminate_entitlement_binding': True,
            'export_history_and_purge_request': True,
        }

    def test_owned_and_entitlements_boundaries(self):
        # 1. Personal account is verified immediately; business account before owner confirmation is False
        self._login(self.personal_owner)
        p_ent = self.client.get(
            '/api/store/v1/governance/entitlements',
            HTTP_X_BILLING_ACCOUNT=str(self.personal_account.id),
        ).json()
        self.assertTrue(p_ent['formal_activation_allowed'])
        self.assertTrue(p_ent['license_is_not_auto_mount'])
        self.assertTrue(p_ent['unsubscribe_is_not_auto_uninstall'])
        self.assertFalse(p_ent['live_rmb_deduction_enabled'])

        self._login(self.biz_operator)
        b_ent = self.client.get(
            '/api/store/v1/governance/entitlements',
            HTTP_X_BILLING_ACCOUNT=str(self.biz_account.id),
        ).json()
        self.assertFalse(b_ent['formal_activation_allowed'])
        self.assertEqual(
            b_ent['entity_verification']['verification_state'],
            'pending_primary_admin_confirmation',
        )

        # 2. Owned view projects adopted capabilities with 7D gates & zero D04-05 leaks
        owned_res = self.client.get(
            '/api/store/v1/governance/owned',
            HTTP_X_BILLING_ACCOUNT=str(self.biz_account.id),
        )
        self.assertEqual(owned_res.status_code, 200)
        raw_owned = owned_res.content.decode('utf-8')
        self.assertNotIn('"trace_meta"', raw_owned)
        self.assertGreaterEqual(owned_res.json()['total'], 3)

    def test_version_switch_blocks_4d_escalation_409_and_allows_safe_pin(self):
        csrf = self._login(self.biz_owner)
        acct_hdr = str(self.biz_account.id)

        ver_list = self.client.get(
            '/api/store/v1/governance/versions',
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(ver_list.status_code, 200)
        self.assertTrue(ver_list.json()['pin_disclaimers']['does_not_extend_commercial_entitlement'])

        # 1. Upgrade hitting added external connector (`1.4.0` on voc-opportunity-insight) -> 409
        esc_conn = self.client.post(
            '/api/store/v1/governance/versions/switch',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'strategy': 'EXTEND',
                'target_version': '1.4.0',
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(esc_conn.status_code, 409, esc_conn.content)
        self.assertEqual(esc_conn.json()['error']['code'], 'REQUIRES_UPGRADE_ACCESS_PLAN')
        self.assertIn('upgrade_plan_prefill', esc_conn.json()['error'])

        # 2. Upgrade expanding 6D OperatingScope (`market` adding DE & GB) -> 409
        esc_scope = self.client.post(
            '/api/store/v1/governance/versions/switch',
            json.dumps({
                'slug': 'content-review',
                'strategy': 'FOLLOW',
                'target_version': '1.3.1',
                'requested_operating_scope': {
                    'schema_version': '1.0',
                    'brand': '*',
                    'market': ['DE', 'GB', 'US'],
                    'channel': ['amazon'],
                    'product': '*',
                    'period': {'mode': 'rolling_days', 'days': 90},
                    'campaign': '*',
                },
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(esc_scope.status_code, 409)
        self.assertEqual(esc_scope.json()['error']['code'], 'REQUIRES_UPGRADE_ACCESS_PLAN')

        # 3. Safe INDEPENDENT pin with zero escalation -> 200 OK
        safe_pin = self.client.post(
            '/api/store/v1/governance/versions/switch',
            json.dumps({
                'slug': 'content-review',
                'strategy': 'INDEPENDENT',
                'action': 'pin',
                'target_version': '1.3.0',
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(safe_pin.status_code, 200, safe_pin.content)
        vb = safe_pin.json()['version_binding']
        self.assertTrue(vb['is_pinned'])
        self.assertTrue(vb['pin_disclaimers']['does_not_retain_revoked_permissions'])

    def test_exit_missing_handover_422_shared_lock_409_and_6step_execution(self):
        csrf = self._login(self.biz_owner)
        acct_hdr = str(self.biz_account.id)
        operator_member = Membership.objects.get(account=self.biz_account, user=self.biz_operator)

        WorkflowRef.objects.create(
            account=self.biz_account,
            owner_user=self.biz_owner,
            workflow_slug='voc-opportunity-insight',
            enabled=True,
        )
        StoreApiKey.objects.create(
            account=self.biz_account,
            name='Syn Key',
            display_prefix='sk-sage-syn',
            last4='1234',
            key_hash='9' * 64,
            workflows=['content-review', 'voc-opportunity-insight'],
            monthly_budget=1000,
            per_run_cap=200,
            validity_days=90,
            created_by=self.biz_owner,
            expires_at=timezone.now() + timedelta(days=90),
        )

        # 1. Missing handover_assignee -> 422 HANDOVER_ASSIGNEE_REQUIRED
        no_handover = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'actions_matrix': self._full_exit_matrix(),
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(no_handover.status_code, 422)
        self.assertEqual(no_handover.json()['error']['code'], 'HANDOVER_ASSIGNEE_REQUIRED')

        # 2. Incomplete / silently-merged 6-action boolean matrix -> 422 INVALID_EXIT_ACTIONS_MATRIX
        bad_matrix = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'handover_assignee': str(operator_member.pk),
                'actions_matrix': {'revoke_credentials': True},
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(bad_matrix.status_code, 422)
        self.assertEqual(bad_matrix.json()['error']['code'], 'INVALID_EXIT_ACTIONS_MATRIX')

        # 3. Zero-side-effect preview + active work order (#WO-108) / shared lock -> 409 SHARED_DEPENDENCY_LOCKED
        preview_res = self.client.post(
            '/api/store/v1/governance/exit/preview',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'actions_matrix': self._full_exit_matrix(),
                'active_work_orders': ['#WO-108'],
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(preview_res.status_code, 200)
        self.assertTrue(preview_res.json()['preview']['blocked_by_shared_lock'])
        self.assertTrue(
            WorkflowRef.objects.get(account=self.biz_account, workflow_slug='voc-opportunity-insight').enabled
        )

        wo_locked = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'handover_assignee': str(operator_member.pk),
                'actions_matrix': self._full_exit_matrix(),
                'active_work_orders': ['#WO-108'],
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(wo_locked.status_code, 409)
        self.assertEqual(wo_locked.json()['error']['code'], 'SHARED_DEPENDENCY_LOCKED')

        shared_pack_locked = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'platform-general-compliance-pack',
                'handover_assignee': str(operator_member.pk),
                'actions_matrix': self._full_exit_matrix(),
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(shared_pack_locked.status_code, 409)
        self.assertEqual(shared_pack_locked.json()['error']['code'], 'SHARED_DEPENDENCY_LOCKED')

        # 4. Safe 6-step exit execution succeeds (201) + idempotent replay (200) + detail GET
        idem = 'exit-voc-01'
        exec_res = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'idempotency_key': idem,
                'handover_assignee': str(operator_member.pk),
                'actions_matrix': self._full_exit_matrix(),
                'confirm': True,
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(exec_res.status_code, 201, exec_res.content)
        ticket = exec_res.json()['exit_ticket']
        self.assertEqual(len(ticket['steps']), 6)
        self.assertFalse(
            WorkflowRef.objects.get(
                account=self.biz_account, workflow_slug='voc-opportunity-insight'
            ).enabled
        )
        self.assertNotIn(
            'voc-opportunity-insight',
            StoreApiKey.objects.get(account=self.biz_account, name='Syn Key').workflows,
        )

        replay = self.client.post(
            '/api/store/v1/governance/exit/execute',
            json.dumps({
                'slug': 'voc-opportunity-insight',
                'idempotency_key': idem,
                'handover_assignee': str(operator_member.pk),
                'actions_matrix': self._full_exit_matrix(),
                'confirm': True,
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.json()['exit_ticket']['idempotent_replay'])

        detail = self.client.get(
            f"/api/store/v1/governance/exit/{ticket['exit_code']}",
            HTTP_X_BILLING_ACCOUNT=acct_hdr,
        )
        self.assertEqual(detail.status_code, 200)
