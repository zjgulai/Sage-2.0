"""Regression tests for Wave Billing-PreGate + Dockerfile Hardening.

Covers:
  1. `bootstrap_sq4_roles` least-privilege 3 groups, idempotent re-run, hard SoD
     conflict rejection + rollback, and non-staff/inactive rejection.
  2. `settings.py` fail-closed refund/invoice env wiring + `account_summary`
     capability alignment (default strictly False).
  3. `execute_approved_refund` four hard gates (approval state, hard SoD
     created_by_id != approver_id, default-closed channel/egress gates, and
     idempotent Alipay/WeChat adapter execution + AuditEvent logging).
  4. `BillingIssue` Admin registration, read-only ledger fields, passkey gate,
     triage note validation, and audited resolution actions.
  5. `Dockerfile` exact 4-stage topology and `app`-stage `chmod -R a+rX`
     permission normalization before `USER 10001:10001`.
  6. Public catalog `mode` fail-closed alignment (`development` when closed,
     `production` when live checkout gate opens).
"""
from __future__ import annotations

from datetime import timedelta
from io import StringIO
import json
import os
from pathlib import Path
import re
import runpy
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import CommandError, call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from backend.billing import load_catalog
import backend.billing_prep_v042_tests as prep_v042
from backend.commerce.billing import account_summary
from backend.commerce.models import (
    BillingIssue,
    CreditBatch,
    CreditFreeze,
    CreditRefund,
    Order,
    PaymentAttempt,
    PaymentAttemptEvent,
    PaymentFact,
    Quote,
    ServiceRefund,
    Subscription,
)
from backend.commerce.tests import fixture_account, fixture_product
from backend.models import AuditEvent
from backend.security_tests import AccountSecurityFixture, ORIGIN, RP

ROOT = Path(__file__).resolve().parents[1]
SETTINGS_FILE = str(ROOT / 'backend' / 'settings.py')


class BootstrapSq4RolesTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.ops_user = user_model.objects.create_user(
            username='sq4-ops', email='ops@example.test', password='Fixture!82A', is_staff=True
        )
        self.risk_user = user_model.objects.create_user(
            username='sq4-risk', email='risk@example.test', password='Fixture!82A', is_staff=True
        )
        self.fin_user = user_model.objects.create_user(
            username='sq4-fin', email='fin@example.test', password='Fixture!82A', is_staff=True
        )
        self.operator = user_model.objects.create_user(
            username='sq4-admin', email='admin@example.test', password='Fixture!82A', is_staff=True
        )
        self.non_staff = user_model.objects.create_user(
            username='sq4-buyer', email='buyer@example.test', password='Fixture!82A', is_staff=False
        )
        self.inactive_staff = user_model.objects.create_user(
            username='sq4-inactive', email='inactive@example.test', password='Fixture!82A',
            is_staff=True, is_active=False,
        )

    def _group_perms(self, group_name: str) -> set[str]:
        group = Group.objects.get(name=group_name)
        return {
            f'{p.content_type.app_label}.{p.codename}'
            for p in group.permissions.select_related('content_type').all()
        }

    def test_dry_run_makes_zero_writes_and_apply_is_idempotent_least_privilege(self):
        dry_out = StringIO()
        call_command(
            'bootstrap_sq4_roles',
            '--dry-run',
            '--assign-ops', str(self.ops_user.pk),
            '--assign-risk', str(self.risk_user.pk),
            '--assign-finance', str(self.fin_user.pk),
            stdout=dry_out,
        )
        dry_data = json.loads(dry_out.getvalue())
        self.assertTrue(dry_data['dry_run'])
        self.assertFalse(dry_data['applied'])
        self.assertEqual(Group.objects.filter(name__in=('sage_ops', 'sage_risk', 'sage_finance')).count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action='governance.sq4_roles.applied').count(), 0)

        apply_out = StringIO()
        call_command(
            'bootstrap_sq4_roles',
            '--apply',
            '--assign-ops', str(self.ops_user.pk),
            '--assign-risk', self.risk_user.username,
            '--assign-finance', self.fin_user.email,
            '--operator', str(self.operator.pk),
            stdout=apply_out,
        )
        apply_data = json.loads(apply_out.getvalue())
        self.assertFalse(apply_data['dry_run'])
        self.assertTrue(apply_data['applied'])
        self.assertEqual(apply_data['operator_id'], self.operator.pk)

        ops_perms = self._group_perms('sage_ops')
        risk_perms = self._group_perms('sage_risk')
        fin_perms = self._group_perms('sage_finance')

        self.assertEqual(ops_perms, {
            'backend.manage_consultation',
            'backend.purge_consultation',
            'backend.view_registration_attribution',
            'backend.export_registration_attribution',
        })
        self.assertEqual(risk_perms, {
            'backend.manage_account_deletion',
            'backend.view_auditevent',
            'commerce.view_billingissue',
            'commerce.change_billingissue',
            'commerce.view_servicerefund',
            'commerce.view_creditrefund',
        })
        self.assertEqual(fin_perms, {
            'backend.manage_invoice',
            'commerce.view_servicerefund',
            'commerce.change_servicerefund',
            'commerce.view_creditrefund',
            'commerce.change_creditrefund',
            'commerce.view_billingissue',
        })
        # Hard segregation assertions: risk never gets financial final approval/invoice;
        # finance never gets ops/risk mutation permissions.
        self.assertTrue(risk_perms.isdisjoint({
            'backend.manage_invoice', 'commerce.change_servicerefund', 'commerce.change_creditrefund',
        }))
        self.assertTrue(fin_perms.isdisjoint({
            'backend.manage_consultation', 'backend.purge_consultation',
            'backend.view_registration_attribution', 'backend.export_registration_attribution',
            'backend.manage_account_deletion', 'commerce.change_billingissue',
        }))

        # Pollute a group with an extra permission, then re-run --apply idempotently.
        risk_group = Group.objects.get(name='sage_risk')
        risk_group.permissions.add(Permission.objects.get(codename='manage_invoice'))
        self.assertIn('backend.manage_invoice', self._group_perms('sage_risk'))

        rerun_out = StringIO()
        call_command(
            'bootstrap_sq4_roles',
            '--apply',
            '--assign-ops', str(self.ops_user.pk),
            '--assign-risk', str(self.risk_user.pk),
            '--assign-finance', str(self.fin_user.pk),
            stdout=rerun_out,
        )
        self.assertNotIn('backend.manage_invoice', self._group_perms('sage_risk'))
        self.assertEqual(AuditEvent.objects.filter(action='governance.sq4_roles.applied').count(), 2)
        self.assertEqual(list(self.ops_user.groups.values_list('name', flat=True)), ['sage_ops'])
        self.assertEqual(list(self.risk_user.groups.values_list('name', flat=True)), ['sage_risk'])
        self.assertEqual(list(self.fin_user.groups.values_list('name', flat=True)), ['sage_finance'])

    def test_rejects_non_staff_inactive_and_same_user_sod_conflicts_atomically(self):
        for bad_user in (self.non_staff, self.inactive_staff):
            with self.assertRaisesMessage(CommandError, 'USER_NOT_ACTIVE_STAFF'):
                call_command(
                    'bootstrap_sq4_roles', '--apply', '--assign-ops', str(bad_user.pk), stdout=StringIO()
                )
        self.assertEqual(Group.objects.filter(name__in=('sage_ops', 'sage_risk', 'sage_finance')).count(), 0)

        # Same user passed to two conflicting roles must roll back completely.
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'bootstrap_sq4_roles',
                '--apply',
                '--assign-ops', str(self.ops_user.pk),
                '--assign-finance', str(self.ops_user.pk),
                stdout=StringIO(),
            )
        self.assertEqual(Group.objects.filter(name__in=('sage_ops', 'sage_risk', 'sage_finance')).count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action='governance.sq4_roles.applied').count(), 0)

        # Assign ops_user to sage_ops first, then attempt adding same user to sage_risk.
        call_command('bootstrap_sq4_roles', '--apply', '--assign-ops', str(self.ops_user.pk), stdout=StringIO())
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'bootstrap_sq4_roles',
                '--apply',
                '--assign-risk', str(self.ops_user.pk),
                stdout=StringIO(),
            )
        self.assertEqual(list(self.ops_user.groups.values_list('name', flat=True)), ['sage_ops'])
        self.assertEqual(AuditEvent.objects.filter(action='governance.sq4_roles.applied').count(), 1)


class BillingSwitchesAndCapabilitiesTests(TestCase):
    def test_refund_and_invoice_switches_default_false_and_fail_closed_outside_production(self):
        for flag in (
            'SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED',
            'BILLING_ALIPAY_LIVE_REFUND_ENABLED',
            'BILLING_WECHAT_LIVE_REFUND_ENABLED',
            'INVOICE_REQUEST_ENABLED',
            'INVOICE_FULFILLMENT_APPROVED',
        ):
            self.assertIs(getattr(settings, flag), False, flag)
        self.assertEqual(settings.INVOICE_SES_TEMPLATE_ID, '')

        # Outside production, env vars cannot open commercial/refund/invoice gates.
        with patch.dict(os.environ, {
            'SAGE_ENV': 'test',
            'SAGE_SECRET_KEY': 'x' * 64,
            'SAGE_ALLOWED_HOSTS': 'testserver',
            'SAGE_BILLING_ALIPAY_LIVE_REFUND_ENABLED': '1',
            'SAGE_BILLING_WECHAT_LIVE_REFUND_ENABLED': '1',
            'SAGE_INVOICE_REQUEST_ENABLED': '1',
            'SAGE_INVOICE_FULFILLMENT_APPROVED': '1',
            'SAGE_INVOICE_SES_TEMPLATE_ID': '99999',
        }, clear=True):
            loaded = runpy.run_path(SETTINGS_FILE)
            self.assertIs(loaded['BILLING_ALIPAY_LIVE_REFUND_ENABLED'], False)
            self.assertIs(loaded['BILLING_WECHAT_LIVE_REFUND_ENABLED'], False)
            self.assertIs(loaded['INVOICE_REQUEST_ENABLED'], False)
            self.assertIs(loaded['INVOICE_FULFILLMENT_APPROVED'], False)
            self.assertEqual(loaded['INVOICE_SES_TEMPLATE_ID'], '')

    def test_production_env_wiring_requires_credentials_and_egress_proxy(self):
        prod_base = {
            'SAGE_ENV': 'production',
            'SAGE_SECRET_KEY': 'x' * 64,
            'SAGE_ALLOWED_HOSTS': 'sagegogo.com',
            'SAGE_DB_NAME': 'sage_prod',
        }
        # Missing credentials & egress -> refund switches stay False; invoice fulfillment stays False without SES.
        with patch.dict(os.environ, {
            **prod_base,
            'SAGE_BILLING_ALIPAY_LIVE_REFUND_ENABLED': '1',
            'SAGE_BILLING_WECHAT_LIVE_REFUND_ENABLED': '1',
            'SAGE_INVOICE_REQUEST_ENABLED': '1',
            'SAGE_INVOICE_FULFILLMENT_APPROVED': '1',
            'SAGE_INVOICE_SES_TEMPLATE_ID': '12345',
        }, clear=True):
            loaded = runpy.run_path(SETTINGS_FILE)
            self.assertIs(loaded['BILLING_ALIPAY_LIVE_REFUND_ENABLED'], False)
            self.assertIs(loaded['BILLING_WECHAT_LIVE_REFUND_ENABLED'], False)
            self.assertIs(loaded['INVOICE_REQUEST_ENABLED'], True)
            self.assertIs(loaded['INVOICE_FULFILLMENT_APPROVED'], False)
            self.assertEqual(loaded['INVOICE_SES_TEMPLATE_ID'], '12345')

        # With credentials, egress proxy == 'http://egress:3128', and SES ready -> gates open cleanly.
        fake_sales = {
            'BILLING_SALES_ENABLED': True,
            'BILLING_ALIPAY_LIVE_ENABLED': True,
            'BILLING_ALIPAY_EGRESS_PROXY': 'http://egress:3128',
            'BILLING_WECHAT_LIVE_ENABLED': True,
            'BILLING_WECHAT_EGRESS_PROXY': 'http://egress:3128',
        }
        with patch.dict(os.environ, {
            **prod_base,
            'SAGE_ALIPAY_CREDENTIALS_ENABLED': '1',
            'SAGE_WECHAT_CREDENTIALS_ENABLED': '1',
            'SAGE_BILLING_SALES_CONFIG_ENABLED': '1',
            'SAGE_BILLING_ALIPAY_LIVE_REFUND_ENABLED': '1',
            'SAGE_BILLING_WECHAT_LIVE_REFUND_ENABLED': '1',
            'SAGE_INVOICE_REQUEST_ENABLED': '1',
            'SAGE_INVOICE_FULFILLMENT_APPROVED': '1',
            'SAGE_INVOICE_SES_TEMPLATE_ID': '54321',
            'SAGE_AUTH_EMAIL_ENABLED': '1',
            'SAGE_AUTH_EMAIL_TRANSPORT': 'ses',
            'SAGE_EMAIL_FROM': 'billing@sagegogo.com',
            'SAGE_SES_SECRET_ID': 'ses-id',
            'SAGE_SES_SECRET_KEY': 'ses-key',
            'SAGE_SES_REGION': 'ap-hongkong',
        }, clear=True), patch(
            'backend.alipay_credentials.load_alipay_credentials', return_value={'app_id': '1'}
        ), patch(
            'backend.wechat_credentials.load_wechat_credentials', return_value={'mch_id': '1'}
        ), patch(
            'backend.billing_sales_config.load_billing_sales', return_value=fake_sales
        ):
            loaded = runpy.run_path(SETTINGS_FILE)
            self.assertIs(loaded['BILLING_ALIPAY_LIVE_REFUND_ENABLED'], True)
            self.assertIs(loaded['BILLING_WECHAT_LIVE_REFUND_ENABLED'], True)
            self.assertIs(loaded['INVOICE_REQUEST_ENABLED'], True)
            self.assertIs(loaded['INVOICE_FULFILLMENT_APPROVED'], True)
            self.assertEqual(loaded['INVOICE_SES_TEMPLATE_ID'], '54321')

    def test_account_summary_capabilities_align_with_switches(self):
        _, account = fixture_account('cap-summary')
        default_caps = account_summary(account)['capabilities']
        self.assertEqual(default_caps, {
            'subscription': True,
            'invoices': False,
            'payment_methods': False,
            'refunds': False,
        })

        with override_settings(INVOICE_REQUEST_ENABLED=True):
            self.assertTrue(account_summary(account)['capabilities']['invoices'])
            self.assertFalse(account_summary(account)['capabilities']['refunds'])

        with override_settings(
            ENVIRONMENT='production',
            BILLING_ALIPAY_LIVE_ENABLED=True,
            BILLING_ALIPAY_LIVE_REFUND_ENABLED=True,
            BILLING_ALIPAY_LIVE={'app_id': '1'},
            BILLING_ALIPAY_EGRESS_PROXY='',
        ):
            self.assertFalse(account_summary(account)['capabilities']['refunds'])

        with override_settings(
            ENVIRONMENT='production',
            BILLING_ALIPAY_LIVE_ENABLED=True,
            BILLING_ALIPAY_LIVE_REFUND_ENABLED=True,
            BILLING_ALIPAY_LIVE={'app_id': '1'},
            BILLING_ALIPAY_EGRESS_PROXY='http://egress:3128',
        ):
            self.assertTrue(account_summary(account)['capabilities']['refunds'])


class ExecuteApprovedRefundCliTests(TransactionTestCase):
    def setUp(self):
        self.creator, self.account = fixture_account('refund-cli-creator')
        user_model = get_user_model()
        self.approver = user_model.objects.create_user(
            username='refund-cli-approver', password='Fixture!82A', is_staff=True
        )
        self.operator = user_model.objects.create_user(
            username='refund-cli-operator', password='Fixture!82A', is_staff=True
        )
        self.non_staff = user_model.objects.create_user(
            username='refund-cli-nonstaff', password='Fixture!82A', is_staff=False
        )
        self.product = fixture_product()

    def _make_credit_refund(self, *, channel='alipay', review_state='approved', state='reserved',
                            approved_by=None, key_suffix='1'):
        now = timezone.now()
        quote = Quote.objects.create(
            account=self.account, product=self.product, snapshot={}, amount_minor=500,
            currency='CNY', expires_at=now + timedelta(minutes=10),
        )
        order = Order.objects.create(
            account=self.account, created_by=self.creator, quote=quote,
            idempotency_key=f'exec-refund-order-{channel}-{key_suffix}',
            request_hash='a' * 64, snapshot={'channel': channel}, amount_minor=500,
            currency='CNY', status='fulfilled', paid_at=now,
        )
        payment = PaymentFact.objects.create(
            order=order, channel=channel, merchant_reference='test-merchant',
            transaction_reference=f'tx-{channel}-{key_suffix}', amount_minor=500,
            currency='CNY', paid_at=now, evidence_hash='b' * 64, disposition='accepted',
        )
        attempt = PaymentAttempt.objects.create(
            account=self.account, order=order, intent_key=f'att-{channel}-{key_suffix}',
            state='succeeded', expires_at=now + timedelta(minutes=10), dispatched_at=now,
            dispatch_authorization={'channel': channel, 'environment': 'LIVE'},
        )
        batch = CreditBatch.objects.create(
            account=self.account, source='purchased',
            source_key=f'batch-{channel}-{key_suffix}', order=order,
            initial_quantity='10', expires_at=now + timedelta(days=30),
        )
        freeze = CreditFreeze.objects.create(
            batch=batch, quantity='10', request_key=f'freeze-{channel}-{key_suffix}',
            state='refunded' if state == 'refunded' else 'frozen',
        )
        refund = CreditRefund.objects.create(
            payment=payment, freeze=freeze, request_key=f'req-{channel}-{key_suffix}',
            amount_minor=500, review_evidence_hash='c' * 64,
            review_state=review_state, state=state,
            resolved_at=now if state == 'refunded' else None,
        )
        AuditEvent.objects.create(
            actor=self.creator, account=self.account,
            action='credit_refund.requested', request_id=refund.pk,
        )
        if approved_by is not None:
            AuditEvent.objects.create(
                actor=approved_by, account=self.account,
                action='credit_refund.approved', request_id=refund.pk,
            )
        return refund, attempt, order

    def test_blocks_unapproved_self_approved_non_staff_and_default_closed_gates(self):
        # 1. Unapproved refund blocked.
        unapproved, _, _ = self._make_credit_refund(review_state='review', key_suffix='unapproved')
        with self.assertRaisesMessage(CommandError, 'REFUND_NOT_APPROVED'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(unapproved.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=StringIO(),
            )

        # 2. Non-staff operator blocked.
        approved, _, order = self._make_credit_refund(
            review_state='approved', approved_by=self.approver, key_suffix='nonstaff'
        )
        with self.assertRaisesMessage(CommandError, 'OPERATOR_NOT_STAFF'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(approved.pk),
                '--execute',
                '--operator-id', str(self.non_staff.pk),
                stdout=StringIO(),
            )

        # 3. Historical dirty self-approved refund (created_by_id == approver_id) blocked!
        dirty_self, _, _ = self._make_credit_refund(
            review_state='approved', approved_by=self.creator, key_suffix='dirty-sod'
        )
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(dirty_self.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=StringIO(),
            )

        # 4. Creator trying to self-execute blocked even if peer approved.
        self.creator.is_staff = True
        self.creator.save(update_fields=['is_staff'])
        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(approved.pk),
                '--execute',
                '--operator-id', str(self.creator.pk),
                stdout=StringIO(),
            )

        # 5. Default-closed egress / live refund switch blocks --execute fail-closed.
        with self.assertRaisesMessage(CommandError, 'REFUND_EGRESS_PROXY_REQUIRED'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(approved.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=StringIO(),
            )
        with override_settings(BILLING_ALIPAY_EGRESS_PROXY='http://egress:3128'):
            with self.assertRaisesMessage(CommandError, 'REFUND_CHANNEL_DISABLED'):
                call_command(
                    'execute_approved_refund',
                    '--refund-id', str(approved.pk),
                    '--execute',
                    '--operator-id', str(self.operator.pk),
                    stdout=StringIO(),
                )

        # 6. ServiceRefund UUID rejected cleanly (channel adapter is CreditRefund-only).
        now = timezone.now()
        sub = Subscription.objects.create(
            account=self.account, initial_order=order, original_anchor=now,
            billing_timezone='Asia/Shanghai', calendar_rule_version='next-midnight-v1',
            billing_cycle='annual', mandate={},
        )
        srv = ServiceRefund.objects.create(
            account=self.account, subscription=sub, created_by=self.creator,
            request_key='srv-unsupported', request_hash='d' * 64, status='approved',
            amount_minor=500, allocations=[], pending_from=now,
        )
        with self.assertRaisesMessage(CommandError, 'SERVICE_REFUND_CHANNEL_EXECUTION_UNSUPPORTED'):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(srv.pk),
                '--dry-run',
                '--operator-id', str(self.operator.pk),
                stdout=StringIO(),
            )

    def test_alipay_and_wechat_execution_idempotency_query_and_audit(self):
        alipay_ref, alipay_att, _ = self._make_credit_refund(
            channel='alipay', approved_by=self.approver, key_suffix='ali-ok'
        )
        wechat_ref, wechat_att, _ = self._make_credit_refund(
            channel='wechat', approved_by=self.approver, key_suffix='wx-ok'
        )

        # Dry-run writes zero AuditEvents and calls zero providers.
        dry_out = StringIO()
        with override_settings(
            BILLING_ALIPAY_LIVE_REFUND_ENABLED=True,
            BILLING_ALIPAY_EGRESS_PROXY='http://egress:3128',
        ):
            call_command(
                'execute_approved_refund',
                '--refund-id', str(alipay_ref.pk),
                '--dry-run',
                '--operator-id', str(self.operator.pk),
                stdout=dry_out,
            )
        dry_json = json.loads(dry_out.getvalue())
        self.assertTrue(dry_json['eligible_to_submit'])
        self.assertFalse(dry_json['provider_called'])
        self.assertEqual(AuditEvent.objects.filter(action__startswith='billing.refund.').count(), 0)

        # Alipay --execute under open gate invokes submit_alipay_refund once & logs AuditEvent.
        with override_settings(
            BILLING_ALIPAY_LIVE_REFUND_ENABLED=True,
            BILLING_ALIPAY_EGRESS_PROXY='http://egress:3128',
        ), patch('backend.payments.submit_alipay_refund', return_value={
            'id': str(alipay_ref.pk), 'state': 'reserved', 'query_status': 'unknown',
        }) as submit_ali, patch('backend.payments.query_alipay_refund', return_value={
            'id': str(alipay_ref.pk), 'state': 'refunded',
        }) as query_ali:
            out = StringIO()
            call_command(
                'execute_approved_refund',
                '--refund-id', str(alipay_ref.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=out,
            )
            submit_ali.assert_called_once_with(self.account, alipay_ref.pk)
            query_ali.assert_not_called()
            self.assertTrue(json.loads(out.getvalue())['provider_submitted'])
            self.assertEqual(
                AuditEvent.objects.filter(
                    action='billing.refund.execute_submitted',
                    actor=self.operator,
                    request_id=alipay_ref.pk,
                ).count(),
                1,
            )

            # Simulate durable in-flight claim event: re-running --execute MUST ONLY query, never re-submit!
            PaymentAttemptEvent.objects.create(
                attempt=alipay_att,
                event_key=f'live-refund-claim:{alipay_ref.pk}',
                outcome='unknown',
                source='local',
                request_hash='e' * 64,
                evidence_hash='',
                applied=True,
            )
            out_reconcile = StringIO()
            call_command(
                'execute_approved_refund',
                '--refund-id', str(alipay_ref.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=out_reconcile,
            )
            self.assertEqual(submit_ali.call_count, 1)
            query_ali.assert_called_once_with(self.account, alipay_ref.pk)
            rec_json = json.loads(out_reconcile.getvalue())
            self.assertFalse(rec_json['provider_submitted'])
            self.assertTrue(rec_json['reconciled_in_flight'])
            self.assertEqual(
                AuditEvent.objects.filter(
                    action='billing.refund.execute_reconciled',
                    actor=self.operator,
                    request_id=alipay_ref.pk,
                ).count(),
                1,
            )

            # --query calls only query_alipay_refund.
            q_out = StringIO()
            call_command(
                'execute_approved_refund',
                '--refund-id', str(alipay_ref.pk),
                '--query',
                '--operator-id', str(self.operator.pk),
                stdout=q_out,
            )
            self.assertEqual(submit_ali.call_count, 1)
            self.assertEqual(query_ali.call_count, 2)
            self.assertEqual(
                AuditEvent.objects.filter(
                    action='billing.refund.queried',
                    actor=self.operator,
                    request_id=alipay_ref.pk,
                ).count(),
                1,
            )

        # WeChat --execute under open gate invokes submit_wechat_refund, and already-refunded is strict noop.
        def _mark_wx_refunded(account, refund_id):
            CreditRefund.objects.filter(pk=refund_id).update(state='refunded', resolved_at=timezone.now())
            return {'id': str(refund_id), 'state': 'refunded'}

        with override_settings(
            BILLING_WECHAT_LIVE_REFUND_ENABLED=True,
            BILLING_WECHAT_EGRESS_PROXY='http://egress:3128',
        ), patch('backend.payments.submit_wechat_refund', side_effect=_mark_wx_refunded) as submit_wx:
            out_wx = StringIO()
            call_command(
                'execute_approved_refund',
                '--refund-id', str(wechat_ref.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=out_wx,
            )
            submit_wx.assert_called_once_with(self.account, wechat_ref.pk)
            self.assertEqual(json.loads(out_wx.getvalue())['state'], 'refunded')

            # Second --execute on refunded row must NOT call provider again.
            out_wx_noop = StringIO()
            call_command(
                'execute_approved_refund',
                '--refund-id', str(wechat_ref.pk),
                '--execute',
                '--operator-id', str(self.operator.pk),
                stdout=out_wx_noop,
            )
            self.assertEqual(submit_wx.call_count, 1)
            noop_json = json.loads(out_wx_noop.getvalue())
            self.assertTrue(noop_json['idempotent_noop'])
            self.assertFalse(noop_json['provider_called'])
            self.assertEqual(
                AuditEvent.objects.filter(
                    action='billing.refund.execute_noop_refunded',
                    actor=self.operator,
                    request_id=wechat_ref.pk,
                ).count(),
                1,
            )


@override_settings(PASSKEY_RP_ID=RP, PASSKEY_ORIGIN=ORIGIN)
class BillingIssueAdminTests(AccountSecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.issue = BillingIssue.objects.create(
            account=self.account,
            code='PAID_DELIVERY_PENDING',
            object_type='order',
            object_id=self.account.pk,
            state='open',
            last_seen_at=self.now,
        )

    def _grant(self, *codenames):
        perms = Permission.objects.filter(
            content_type__app_label='commerce',
            codename__in=codenames,
        )
        self.user.user_permissions.add(*perms)

    def test_billing_issue_registered_readonly_ledger_and_audited_resolution(self):
        self.assertIn(BillingIssue, admin.site._registry)
        model_admin = admin.site._registry[BillingIssue]
        self.assertEqual(
            model_admin.readonly_fields,
            ('id', 'account', 'code', 'object_type', 'object_id', 'first_seen_at', 'last_seen_at'),
        )

        # Without passkey confirmation, triage action is rejected with 403.
        self._grant('view_billingissue', 'change_billingissue')
        resp_denied = self.client.post('/sales/commerce/billingissue/', {
            'action': 'resolve_issues',
            '_selected_action': str(self.issue.pk),
            'index': '0',
        })
        self.assertEqual(resp_denied.status_code, 403)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.state, 'open')

        # With passkey confirmation, mark_in_review -> resolve_issues records AuditEvent + LogEntry.
        self.authorize()
        self.bind()
        resp_review = self.client.post('/sales/commerce/billingissue/', {
            'action': 'mark_in_review',
            '_selected_action': str(self.issue.pk),
            'index': '0',
        })
        self.assertEqual(resp_review.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.state, 'in_review')
        self.assertEqual(
            AuditEvent.objects.filter(
                actor=self.user,
                account=self.account,
                action='billing_issue.in_review',
                request_id=self.issue.pk,
            ).count(),
            1,
        )

        resp_resolve = self.client.post('/sales/commerce/billingissue/', {
            'action': 'resolve_issues',
            '_selected_action': str(self.issue.pk),
            'index': '0',
        })
        self.assertEqual(resp_resolve.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.state, 'resolved')
        self.assertEqual(
            AuditEvent.objects.filter(
                actor=self.user,
                account=self.account,
                action='billing_issue.resolved',
                request_id=self.issue.pk,
            ).count(),
            1,
        )
        # Re-running resolve action on already-resolved issue is idempotent (no duplicate AuditEvent).
        resp_repeat = self.client.post('/sales/commerce/billingissue/', {
            'action': 'resolve_issues',
            '_selected_action': str(self.issue.pk),
            'index': '0',
        })
        self.assertEqual(resp_repeat.status_code, 302)
        self.assertEqual(
            AuditEvent.objects.filter(
                action='billing_issue.resolved', request_id=self.issue.pk
            ).count(),
            1,
        )

        # Detail changeform requires triage_note when resolving and logs sanitized note in LogEntry.
        issue2 = BillingIssue.objects.create(
            account=self.account,
            code='service_refund_unconfirmed',
            object_type='service_refund',
            object_id=self.account.pk,
            state='open',
            last_seen_at=self.now,
        )
        resp_missing_note = self.client.post(f'/sales/commerce/billingissue/{issue2.pk}/change/', {
            'state': 'resolved',
            'triage_note': '',
        })
        self.assertEqual(resp_missing_note.status_code, 200)
        issue2.refresh_from_db()
        self.assertEqual(issue2.state, 'open')

        resp_with_note = self.client.post(f'/sales/commerce/billingissue/{issue2.pk}/change/', {
            'state': 'resolved',
            'triage_note': 'Verified provider ledger reconciliation complete.',
        })
        self.assertEqual(resp_with_note.status_code, 302)
        issue2.refresh_from_db()
        self.assertEqual(issue2.state, 'resolved')
        self.assertEqual(
            AuditEvent.objects.filter(
                actor=self.user,
                account=self.account,
                action='billing_issue.resolved',
                request_id=issue2.pk,
            ).count(),
            1,
        )
        entry = LogEntry.objects.filter(object_id=str(issue2.pk)).order_by('-action_time').first()
        self.assertIsNotNone(entry)
        self.assertIn('Verified provider ledger reconciliation complete.', entry.change_message)


class DockerfileHardeningTests(TestCase):
    def test_dockerfile_keeps_four_stages_and_normalizes_app_permissions(self):
        text = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        stages: dict[str, list[str]] = {}
        current = None
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue
            match = re.match(r'^FROM\s+\S+\s+AS\s+(\S+)$', line, re.I)
            if match:
                current = match.group(1)
                stages[current] = []
                continue
            assert current is not None
            stages[current].append(line)

        self.assertEqual(list(stages.keys()), ['store-build', 'build', 'app', 'web'])
        app_lines = stages['app']
        last_copy = max(i for i, l in enumerate(app_lines) if l.startswith('COPY '))
        user_idx = app_lines.index('USER 10001:10001')
        chmod_indices = [i for i, l in enumerate(app_lines) if l.startswith('RUN ') and 'chmod -R a+rX' in l]
        self.assertTrue(chmod_indices)
        chmod_idx = chmod_indices[-1]
        self.assertLess(last_copy, chmod_idx)
        self.assertLess(chmod_idx, user_idx)
        chmod_line = app_lines[chmod_idx]
        for path in ('/app/backend', '/app/manage.py', '/app/src', '/app/deploy'):
            self.assertIn(path, chmod_line)
        for forbidden in ('/run/secrets', '/app/media', '/app/store-files', '777', 'a+w'):
            self.assertNotIn(forbidden, chmod_line)


class PublicCatalogModeTests(TestCase):
    def test_catalog_mode_stays_development_when_closed(self):
        direct = load_catalog()
        self.assertIs(direct['checkout_enabled'], False)
        self.assertEqual(direct['mode'], 'development')

        resp = self.client.get('/api/billing/catalog')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIs(body['checkout_enabled'], False)
        self.assertEqual(body['mode'], 'development')

    def test_catalog_mode_switches_to_production_when_live_checkout_opens(self):
        call_command('import_billing_products', str(prep_v042.OFFICIAL_PRODUCTS), '--apply', stdout=StringIO())
        with override_settings(
            ENVIRONMENT='test',
            SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED=True,
            BILLING_SALES_ENABLED=True,
            BILLING_APPROVED_CHANNELS=prep_v042.CHANNELS_FIXTURE,
            BILLING_TERMS_DOCUMENTS=prep_v042.TERMS_FIXTURE,
            BILLING_CREDITS_PURCHASE_ENABLED=True,
            BILLING_ALIPAY_SANDBOX={'app_id': 'sandbox-app-1'},
            BILLING_WECHAT_NATIVE={},
        ):
            call_command('publish_billing_products', 'pro:1', 'credits_pack_1k:1', '--apply', stdout=StringIO())
            resp = self.client.get('/api/billing/catalog')
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertIs(body['checkout_enabled'], True)
            self.assertEqual(body['blockers'], [])
            self.assertEqual(body['mode'], 'production')
