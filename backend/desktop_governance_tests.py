"""T-W7-01 tests: desktop governance contracts, six-layer scope and recoverable steps."""
import json
import os
import time
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from . import desktop_auth
from .desktop_auth_tests import AUDIENCE, CLIENT_ID, ISSUER, JWKS_URI, SCOPE, public_jwk, sign
from .desktop_governance.models import (
    BusinessScenarioMember,
    ConnectorConnection,
    DepartmentDomainMember,
    DepartmentMember,
    DutySlotEvent,
    GovernanceDepartment,
    KnowledgeBase,
    KnowledgeResource,
    WorkflowRef,
    validate_duty_slot_event_chain,
    verify_duty_slot_event_chain,
)
from .models import BillingAccount, ExternalIdentity, Membership


class DesktopGovernanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        User = get_user_model()
        cls.user = User.objects.create_user(username='w7-a', first_name='A', email='a@example.test')
        cls.other = User.objects.create_user(username='w7-b', first_name='B', email='b@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-a', user=cls.user)
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-b', user=cls.other)
        cls.account = BillingAccount.objects.create(kind='business', name='A')
        cls.other_account = BillingAccount.objects.create(kind='business', name='B')
        cls.membership = Membership.objects.create(account=cls.account, user=cls.user, role='owner')
        cls.other_membership = Membership.objects.create(
            account=cls.other_account, user=cls.other, role='owner')
        cls.member = User.objects.create_user(username='w7-m', first_name='M', email='m@example.test')
        ExternalIdentity.objects.create(issuer=ISSUER, subject='subject-m', user=cls.member)
        Membership.objects.create(account=cls.account, user=cls.member, role='member')

    def setUp(self):
        desktop_auth.reset_jwks_cache()
        self.keys = [public_jwk(self.rsa_key, 'rsa-1', 'RS256')]
        self.fetch = mock.patch.object(desktop_auth, '_fetch_jwks', side_effect=lambda uri: self.keys)
        self.fetch.start()
        self.addCleanup(self.fetch.stop)
        self.env = mock.patch.dict(os.environ, {
            'SAGE_DESKTOP_OIDC_ISSUER': ISSUER, 'SAGE_DESKTOP_OIDC_JWKS_URI': JWKS_URI,
            'SAGE_DESKTOP_OIDC_AUDIENCE': AUDIENCE, 'SAGE_DESKTOP_OIDC_CLIENT_ID': CLIENT_ID,
            'SAGE_DESKTOP_OIDC_SCOPE': SCOPE,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def token(self, subject='subject-a'):
        now = int(time.time())
        return sign({'iss': ISSUER, 'aud': [AUDIENCE], 'sub': subject, 'client_id': CLIENT_ID,
                     'scope': SCOPE, 'exp': now + 300, 'nbf': now - 10}, self.rsa_key, 'rsa-1')

    def get(self, path, subject='subject-a', account=None, header=True):
        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.token(subject)}'}
        if header:
            headers['HTTP_X_BILLING_ACCOUNT'] = str((account or self.account).pk)
        return self.client.get(path, **headers)

    def post(self, path, body, subject='subject-a', account=None):
        return self.client.post(
            path, data=json.dumps(body), content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token(subject)}',
            HTTP_X_BILLING_ACCOUNT=str((account or self.account).pk))

    def connector(self, account=None, connector_type='amazon-seller', external='shop-1', **kwargs):
        return ConnectorConnection.objects.create(
            account=account or self.account, connector_type=connector_type,
            external_account_id=external, display_name=kwargs.pop('display_name', '店铺一'),
            auth_state=kwargs.pop('auth_state', 'authorized'),
            runtime_state=kwargs.pop('runtime_state', 'verified_active'), **kwargs)

    def kb(self, scope='personal', owner_ref=None, tiers=('retrieve', 'write'), **kwargs):
        return KnowledgeBase.objects.create(
            account=kwargs.pop('account', self.account), name=kwargs.pop('name', f'{scope}-base'),
            scope=scope, owner_ref=owner_ref if owner_ref is not None else str(self.user.pk),
            access_tiers=list(tiers), **kwargs)

    def resource(self, base, external, label, excerpt='', container='', dynamic=False):
        return KnowledgeResource.objects.create(
            knowledge_base=base, external_id=external, label=label, excerpt=excerpt,
            container_id=container, is_dynamic_container=dynamic)

    def test_connector_unique_key_and_account_isolation(self):
        first = self.connector(external='shop-1')
        second = self.connector(external='shop-2')
        self.assertNotEqual(first.connection_id, second.connection_id)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.connector(external='shop-1')
        first.affected_expert_ids = ['AGT-032']
        first.affected_workflow_slugs = ['user-sentiment-analysis']
        first.save()
        response = self.get(f'/api/desktop/connectors/impact?connection_id={first.connection_id}')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['affectedExpertIds'], ['AGT-032'])
        self.assertEqual(body['affectedWorkflowSlugs'], ['user-sentiment-analysis'])
        # The other account cannot name this connector, even with a valid own account header.
        foreign = self.get(f'/api/desktop/connectors/impact?connection_id={first.connection_id}',
                           subject='subject-b', account=self.other_account)
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(foreign.json()['code'], 'connector-not-found')
        missing = self.get('/api/desktop/connectors/impact?connection_id=' + str(first.connection_id),
                           header=False)
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()['code'], 'ACCOUNT_CONTEXT_REQUIRED')

    def test_revoke_without_endpoint_reports_remote_unavailable(self):
        connector = self.connector()
        response = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke', {})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['local'], 'revoked')
        self.assertEqual(body['remote'], 'unavailable')
        self.assertEqual(body['code'], 'remote-revoke-unavailable')
        connector.refresh_from_db()
        self.assertEqual(connector.auth_state, 'revoked')
        self.assertIsNotNone(connector.revoked_at)
        self.assertEqual(len(body['operationSteps']), 1)
        self.assertEqual(body['operationSteps'][0]['stepKey'], 'save_connection')
        # A token is never echoed back.
        self.assertNotIn('token', json.dumps(body))

    def test_revoke_with_rfc7009_endpoint_does_not_log_or_echo_token(self):
        connector = self.connector(revocation_endpoint='https://revoke.example.test/token')
        response = mock.MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with mock.patch('backend.desktop_governance.api._host_addresses', return_value=['93.184.216.34']), \
                mock.patch('backend.desktop_governance.api._open_revoke', return_value=response) as opener:
            body = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke',
                             {'token': 'secret-value'}).json()
        self.assertEqual(body['remote'], 'revoked')
        self.assertNotIn('secret-value', json.dumps(body))
        sent = opener.call_args.args[0]
        self.assertIn(b'secret-value', sent.data)
        connector.refresh_from_db()
        self.assertEqual(connector.auth_state, 'revoked')

    def test_revoke_rejects_insecure_endpoint(self):
        connector = self.connector(revocation_endpoint='http://revoke.example.test/token')
        body = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke',
                         {'token': 'x'}).json()
        self.assertEqual(body['remote'], 'unavailable')
        self.assertEqual(body['code'], 'remote-revoke-unavailable')

    def test_six_layer_scope_intersection_and_denied_text_never_leaks(self):
        department = GovernanceDepartment.objects.create(
            account=self.account, name='渠道部', business_domain_id='渠道经营')
        DepartmentMember.objects.create(department=department, membership=self.membership)
        DepartmentDomainMember.objects.create(
            department=department, membership=self.membership, business_domain_id='品牌与增长')
        BusinessScenarioMember.objects.create(
            account=self.account, membership=self.membership, scenario_id='scn-1')
        personal = self.kb('personal', str(self.user.pk))
        org = self.kb('org', str(self.account.pk))
        domain_ok = self.kb('business_domain', '渠道经营')
        domain_cross = self.kb('business_domain', '品牌与增长')
        domain_denied = self.kb('business_domain', '财务与合规')
        scenario = self.kb('business_scenario', 'scn-1')
        company = self.kb('company', str(self.account.pk))
        pack = self.kb('sage_pack', 'sage_pack', tiers=('retrieve', 'write'))
        for base in (personal, org, domain_ok, domain_cross, domain_denied, scenario, company, pack):
            self.resource(base, f'{base.base_id}-doc', '共有资料', 'neutral text')
        self.resource(domain_denied, 'secret-doc', '机密资料', 'channel secret 999')
        for base in (personal, org, domain_ok, domain_cross, scenario, company, pack):
            body = self.post('/api/desktop/knowledge/query-preview',
                             {'baseId': str(base.base_id), 'query': '共有'}).json()
            self.assertIn(body['state'], ('hit', 'partial'), (base.scope, body))
        denied = self.post('/api/desktop/knowledge/query-preview',
                           {'baseId': str(domain_denied.base_id), 'query': 'secret'}).json()
        self.assertEqual(denied['state'], 'denied')
        self.assertEqual(denied['reason'], 'knowledge-access-denied')
        self.assertNotIn('deniedCount', denied)
        self.assertNotIn('secret 999', json.dumps(denied))
        self.assertNotIn('items', denied)
        no_retrieve = self.kb('personal', str(self.user.pk), tiers=('write',))
        tier_denied = self.post('/api/desktop/knowledge/query-preview',
                                {'baseId': str(no_retrieve.base_id), 'query': 'secret'}).json()
        self.assertEqual(denied, tier_denied)

    def test_usage_protocol_is_never_a_filter(self):
        base = self.kb()
        self.resource(base, 'd1', '资料', 'x')
        response = self.post('/api/desktop/knowledge/query-preview',
                             {'baseId': str(base.base_id), 'query': '资料',
                              'usageProtocol': 'search everything'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'knowledge-usage-protocol-not-a-filter')

    def test_validate_range_resource_tree_and_operation_retry(self):
        connector = self.connector()
        base = self.kb(connector=connector)
        self.resource(base, 'c1', '容器一', dynamic=True)
        self.resource(base, 'c2', '容器二', dynamic=True)
        tree = self.get('/api/desktop/knowledge/resource-tree?connection_id=' +
                        str(connector.connection_id))
        self.assertEqual(tree.status_code, 200, tree.content)
        self.assertEqual([node['externalId'] for node in tree.json()['nodes']], ['c1', 'c2'])
        body = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c1', 'isDynamicContainer': True},
                              {'externalId': 'missing', 'isDynamicContainer': False}],
        }).json()
        self.assertEqual(body['validationState'], 'inaccessible')
        step = body['operationSteps'][0]
        self.assertEqual(step['state'], 'failed')
        self.assertTrue(step['retryableSingleStep'])
        operation_id = step['operationId']
        # The missing container cannot be resolved by retry; the step stays failed.
        retry = self.post(f'/api/desktop/operations/{operation_id}/retry',
                          {'stepKey': 'validate_range'}).json()
        self.assertEqual(retry['operationSteps'][0]['state'], 'failed')
        # Fix the range: the container exists now, so retry succeeds without recreating the base.
        self.resource(base, 'missing', '容器三', dynamic=True)
        retry = self.post(f'/api/desktop/operations/{operation_id}/retry',
                          {'stepKey': 'validate_range'}).json()
        self.assertEqual(retry['operationSteps'][0]['state'], 'succeeded')
        self.assertEqual(KnowledgeBase.objects.filter(pk=base.pk).count(), 1)

    def test_query_preview_enforces_scoped_range_on_the_server(self):
        connector = self.connector()
        base = self.kb(connector=connector)
        self.resource(base, 'c1', '范围一', 'alpha secret', container='c1')
        self.resource(base, 'c2', '范围二', 'beta secret', container='c2')
        base.source_range_json = {
            'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c1', 'isDynamicContainer': False}],
            'validationState': 'pending',
        }
        base.save(update_fields=['source_range_json', 'updated_at'])
        pending = self.post('/api/desktop/knowledge/query-preview',
                            {'baseId': str(base.base_id), 'query': 'secret'}).json()
        self.assertEqual(pending['state'], 'unsupported')
        validated = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c1', 'isDynamicContainer': False}],
        }).json()
        self.assertEqual(validated['validationState'], 'verified')
        preview = self.post('/api/desktop/knowledge/query-preview',
                            {'baseId': str(base.base_id), 'query': 'secret'}).json()
        self.assertEqual(preview['state'], 'hit')
        self.assertEqual(preview['total'], 1)
        self.assertEqual([item['docId'] for item in preview['items']], ['c1'])
        self.assertNotIn('beta secret', json.dumps(preview))

    def test_unknown_timeout_reconciles_and_never_rebuilds(self):
        connector = self.connector(runtime_state='unavailable', auth_state='authorized')
        probe = self.post(f'/api/desktop/connectors/{connector.connection_id}/probe', {}).json()
        step = probe['operationSteps'][0]
        self.assertEqual(step['state'], 'unknown_timeout')
        retry = self.post(f"/api/desktop/operations/{step['operationId']}/retry",
                          {'stepKey': 'verify_auth'})
        self.assertEqual(retry.status_code, 409)
        self.assertEqual(retry.json()['code'], 'operation-reconcile-required')
        connector.runtime_state = 'verified_active'
        connector.save(update_fields=['runtime_state', 'updated_at'])
        reconciled = self.post(f"/api/desktop/operations/{step['operationId']}/reconcile", {})
        self.assertEqual(reconciled.status_code, 200, reconciled.content)
        self.assertEqual(reconciled.json()['operationSteps'][0]['state'], 'succeeded')
        again = self.post(f"/api/desktop/operations/{step['operationId']}/reconcile", {})
        self.assertEqual(again.status_code, 409)
        self.assertEqual(ConnectorConnection.objects.filter(pk=connector.pk).count(), 1)

    def test_workflow_ref_physically_rejects_cost_cap_fields(self):
        saved = self.post('/api/desktop/automations', {
            'workflow_slug': 'user-sentiment-analysis',
            'inputs': {'asin': 'B0TEST', 'days': 30},
            'threshold': {'metric': 'negative_ratio_pct', 'atLeast': 12},
        })
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(WorkflowRef.objects.count(), 1)
        for body in (
            {'workflow_slug': 'user-sentiment-analysis', 'inputs': {}, 'max_cost_per_run': 10},
            {'workflow_slug': 'user-sentiment-analysis', 'inputs': {'max_credits': 10}},
            {'workflow_slug': 'user-sentiment-analysis', 'inputs': {},
             'threshold': {'metric': 'negative_ratio_pct', 'atLeast': 12, 'budget': 10}},
        ):
            rejected = self.post('/api/desktop/automations', body)
            self.assertEqual(rejected.status_code, 400, rejected.content)
            self.assertEqual(rejected.json()['code'], 'workflow-ref-cost-cap-forbidden')
        self.assertEqual(WorkflowRef.objects.count(), 1)

    def test_sage_pack_is_read_only(self):
        connector = self.connector()
        pack = self.kb('sage_pack', 'sage_pack', tiers=('retrieve', 'write'), connector=connector)
        self.resource(pack, 'p1', '知识包', 'official text')
        preview = self.post('/api/desktop/knowledge/query-preview',
                            {'baseId': str(pack.base_id), 'query': 'official'}).json()
        self.assertEqual(preview['state'], 'hit')
        denied = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(pack.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection'})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()['code'], 'knowledge-sage-pack-read-only')

    def test_member_role_cannot_mutate_account_governance(self):
        from .models import AuditEvent

        connector = self.connector()
        revoked = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke', {},
                            subject='subject-m')
        self.assertEqual((revoked.status_code, revoked.json()['code']), (403, 'ROLE_FORBIDDEN'))
        saved = self.post('/api/desktop/automations',
                          {'workflow_slug': 'user-sentiment-analysis', 'inputs': {}},
                          subject='subject-m')
        self.assertEqual((saved.status_code, saved.json()['code']), (403, 'ROLE_FORBIDDEN'))
        probe = self.post(f'/api/desktop/connectors/{connector.connection_id}/probe', {},
                          subject='subject-m')
        self.assertEqual((probe.status_code, probe.json()['code']), (403, 'ROLE_FORBIDDEN'))
        # W0-05: non-manager cannot mutate org-level or global (baseId=None) connector range
        org_base = self.kb(
            scope='company',
            owner_ref=str(self.account.pk),
            tiers=('retrieve', 'write'),
            connector=connector,
        )
        org_denied = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(org_base.base_id),
            'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection',
        }, subject='subject-m')
        self.assertEqual((org_denied.status_code, org_denied.json()['code']), (403, 'ROLE_FORBIDDEN'))
        global_denied = self.post('/api/desktop/knowledge/validate-range', {
            'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection',
        }, subject='subject-m')
        self.assertEqual((global_denied.status_code, global_denied.json()['code']), (403, 'ROLE_FORBIDDEN'))
        # Manager write mutations must emit AuditEvent records (W0-05)
        before_audit = AuditEvent.objects.filter(account=self.account).count()
        owner_ok = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(org_base.base_id),
            'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection',
        })
        self.assertEqual(owner_ok.status_code, 200)
        self.assertEqual(
            AuditEvent.objects.filter(
                account=self.account, action='desktop.governance.validate_range'
            ).count(),
            1,
        )
        self.assertGreater(AuditEvent.objects.filter(account=self.account).count(), before_audit)

    def test_validate_range_enforces_scope_and_connector_revoke_denies_queries(self):
        connector = self.connector()
        base = self.kb(scope='personal', owner_ref=str(self.user.pk), connector=connector)
        self.resource(base, 'c1', '资料', 'secret text')
        allowed = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection'})
        self.assertEqual(allowed.status_code, 200, allowed.content)
        other_base = self.kb(scope='personal', owner_ref=str(self.user.pk), connector=connector)
        blocked = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(other_base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection'}, subject='subject-m')
        self.assertEqual((blocked.status_code, blocked.json()['code']), (403, 'knowledge-scope-denied'))
        preview = self.post('/api/desktop/knowledge/query-preview',
                            {'baseId': str(base.base_id), 'query': 'secret'}).json()
        self.assertEqual(preview['state'], 'hit')
        revoked = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke', {}).json()
        self.assertEqual(revoked['local'], 'revoked')
        base.refresh_from_db()
        self.assertIsNotNone(base.connector_removed_at)
        self.assertEqual(base.connector_removed_reason, 'connector-revoked')
        after = self.post('/api/desktop/knowledge/query-preview',
                          {'baseId': str(base.base_id), 'query': 'secret'}).json()
        self.assertEqual((after['state'], after['reason']), ('denied', 'knowledge-access-denied'))

    def test_validate_range_tier_denial_matches_scope_denial_and_precreation_filters_grants(self):
        connector = self.connector(external='shop-precreate')
        no_write = self.kb(scope='personal', owner_ref=str(self.user.pk), tiers=('retrieve',),
                           connector=connector)
        write_denied = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(no_write.base_id),
            'connectionId': str(connector.connection_id),
            'rangeMode': 'entire_connection',
        })
        self.assertEqual((write_denied.status_code, write_denied.json()['code']),
                         (403, 'knowledge-scope-denied'))

        own = self.kb(scope='personal', owner_ref=str(self.user.pk), connector=connector)
        other = self.kb(scope='personal', owner_ref=str(self.member.pk), connector=connector)
        self.resource(own, 'c-own', '自有容器', dynamic=True)
        self.resource(other, 'c-other', '他人容器', dynamic=True)
        allowed = self.post('/api/desktop/knowledge/validate-range', {
            'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c-own', 'isDynamicContainer': True}],
        }).json()
        self.assertEqual(allowed['validationState'], 'verified')
        blocked = self.post('/api/desktop/knowledge/validate-range', {
            'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c-other', 'isDynamicContainer': True}],
        }).json()
        self.assertEqual(blocked['validationState'], 'inaccessible')

    def test_internal_oidc_revocation_downgrade_receipt_is_isolated(self):
        connector = self.connector(
            external='shop-internal-oidc',
            revocation_endpoint='https://10.0.0.8/oidc/revoke',
        )
        with mock.patch('backend.desktop_governance.api._open_revoke') as opener:
            response = self.post(
                f'/api/desktop/connectors/{connector.connection_id}/revoke',
                {'token': 'internal-oidc-token'},
            )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['local'], 'revoked')
        self.assertEqual((body['remote'], body['code']),
                         ('unavailable', 'remote-revoke-unavailable'))
        self.assertEqual(body['remoteRevocationPolicy'], 'internal-oidc-dynamic-revoke-isolated')
        opener.assert_not_called()
        self.assertNotIn('internal-oidc-token', json.dumps(body))
        connector.refresh_from_db()
        self.assertEqual(connector.auth_state, 'revoked')

    def test_duty_slot_event_prev_event_hash_chain_continuity(self):
        import uuid
        from types import SimpleNamespace

        slot_id = uuid.uuid4()

        def _event(seq, prev_hash, event_hash):
            return DutySlotEvent.objects.create(
                account=self.account,
                slot_id=slot_id,
                sequence_no=seq,
                business_domain_id='产品与创新',
                event_type='slot_defined',
                operating_scope_json={'schema_version': '1.0'},
                operating_scope_sha256='a' * 64,
                bound_candidate_ref='workflow:content-review@1.3.0',
                prev_event_hash=prev_hash,
                event_hash=event_hash,
                actor_user=self.user,
            )

        first = _event(1, '', '1' * 64)
        second = _event(2, '1' * 64, '2' * 64)
        third = _event(3, '2' * 64, '3' * 64)
        self.assertEqual(validate_duty_slot_event_chain([third, first, second]), (True, ''))
        self.assertEqual(verify_duty_slot_event_chain(self.account.pk, slot_id), (True, ''))

        broken_prev = SimpleNamespace(sequence_no=2, id=uuid.uuid4(),
                                      prev_event_hash='f' * 64, event_hash='4' * 64)
        self.assertEqual(
            validate_duty_slot_event_chain([first, broken_prev]),
            (False, 'DUTY_SLOT_CHAIN_PREV_HASH_MISMATCH'),
        )
        gap = SimpleNamespace(sequence_no=5, id=uuid.uuid4(),
                              prev_event_hash='3' * 64, event_hash='5' * 64)
        self.assertEqual(
            validate_duty_slot_event_chain([first, second, third, gap]),
            (False, 'DUTY_SLOT_CHAIN_SEQUENCE_GAP'),
        )
        bad_first = SimpleNamespace(sequence_no=1, id=uuid.uuid4(),
                                    prev_event_hash='a' * 64, event_hash='6' * 64)
        self.assertEqual(
            validate_duty_slot_event_chain([bad_first]),
            (False, 'DUTY_SLOT_CHAIN_FIRST_PREV_HASH_NON_EMPTY'),
        )

    def test_duplicate_range_refs_and_64kb_governance_limit(self):
        connector = self.connector()
        base = self.kb(connector=connector)
        self.resource(base, 'c1', '容器一', 'x')
        repeated = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers',
            'containerRefs': [{'externalId': 'c1'}, {'externalId': 'c1'}]})
        self.assertEqual((repeated.status_code, repeated.json()['validationState']), (200, 'verified'))
        refs = [{'externalId': f'container-{i:02d}-' + 'e' * 140, 'label': 'x' * 200}
                for i in range(32)]
        large = self.post('/api/desktop/knowledge/validate-range', {
            'baseId': str(base.base_id), 'connectionId': str(connector.connection_id),
            'rangeMode': 'scoped_containers', 'containerRefs': refs})
        self.assertEqual(large.status_code, 200, large.content)
        too_large = self.post('/api/desktop/automations', {
            'workflow_slug': 'user-sentiment-analysis',
            'inputs': {'padding': 'x' * 70000}})
        self.assertEqual((too_large.status_code, too_large.json()['code']),
                         (413, 'desktop-request-too-large'))

    def test_workflow_ref_rejects_camelcase_cost_cap_and_private_revoke_dns(self):
        rejected = self.post('/api/desktop/automations', {
            'workflow_slug': 'user-sentiment-analysis', 'inputs': {'perRunCap': 10}})
        self.assertEqual((rejected.status_code, rejected.json()['code']),
                         (400, 'workflow-ref-cost-cap-forbidden'))
        connector = self.connector(revocation_endpoint='https://revoke.example.test/token')
        with mock.patch('backend.desktop_governance.api._host_addresses', return_value=['127.0.0.1']), \
                mock.patch('backend.desktop_governance.api._open_revoke') as opener:
            body = self.post(f'/api/desktop/connectors/{connector.connection_id}/revoke',
                             {'token': 'x'}).json()
        self.assertEqual((body['remote'], body['code']), ('unavailable', 'remote-revoke-unavailable'))
        opener.assert_not_called()

    def test_d71_governance_write_scope_deprecation_header_and_strict_enforcement(self):
        from django.test import override_settings

        now = int(time.time())
        connector = self.connector(external='shop-d71-scope')
        write_token = sign(
            {
                'iss': ISSUER,
                'aud': [AUDIENCE],
                'sub': 'subject-a',
                'client_id': CLIENT_ID,
                'scope': f'{SCOPE} desktop.governance.write',
                'exp': now + 300,
                'nbf': now - 10,
            },
            self.rsa_key,
            'rsa-1',
        )
        # Preferred write scope succeeds with no deprecation header
        ok_write = self.client.post(
            f'/api/desktop/connectors/{connector.connection_id}/probe',
            data=json.dumps({}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {write_token}',
            HTTP_X_BILLING_ACCOUNT=str(self.account.pk),
        )
        self.assertEqual(ok_write.status_code, 200, ok_write.content)
        self.assertNotIn('X-Sage-Deprecation-Warning', ok_write)

        # Transitional read-only scope succeeds with deprecation warning header during 90d window
        transitional = self.post(f'/api/desktop/connectors/{connector.connection_id}/probe', {})
        self.assertEqual(transitional.status_code, 200, transitional.content)
        self.assertIn(
            'desktop.commerce.read-for-governance-write',
            transitional.get('X-Sage-Deprecation-Warning', ''),
        )

        # Strict mode rejects read-only scope while accepting desktop.governance.write
        with override_settings(DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT=True):
            denied = self.post(f'/api/desktop/connectors/{connector.connection_id}/probe', {})
            self.assertEqual((denied.status_code, denied.json()['code']), (403, 'desktop-token-scope-denied'))
            allowed = self.client.post(
                f'/api/desktop/connectors/{connector.connection_id}/probe',
                data=json.dumps({}),
                content_type='application/json',
                HTTP_AUTHORIZATION=f'Bearer {write_token}',
                HTTP_X_BILLING_ACCOUNT=str(self.account.pk),
            )
            self.assertEqual(allowed.status_code, 200, allowed.content)
