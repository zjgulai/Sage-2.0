"""Idempotently reconcile offline merchant-console manual refunds into the local ledger."""
from __future__ import annotations

import hashlib
import json
import re
import uuid

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from backend.commerce.billing import _authorize_purchase, _lock_account, check_billing_integrity, reserve_credit_refund, resolve_credit_refund
from backend.commerce.models import CreditRefund, Order, ServiceRefund, Subscription, SubscriptionPeriod
from backend.commerce.refunds import _freeze_refunded_credits, _remaining_cash, approve_service_refund, record_service_refund_receipt, request_service_refund
from backend.commerce.subscriptions import active_subscription_periods, cancel_subscription
from backend.models import AuditEvent, Membership
from backend.store_skill_tier_policy import resolve_account_highest_plan_tier

_REF_INVALID_RE = re.compile(r'[\s\x00-\x1f\x7f]')


def _parse_order_uuid(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw or '').strip())
    except (ValueError, TypeError, AttributeError) as exc:
        raise CommandError('INVALID_ORDER_ID') from exc


def _validate_provider_ref(raw: str) -> str:
    ref = '' if raw is None else str(raw)
    if not (1 <= len(ref) <= 128) or _REF_INVALID_RE.search(ref):
        raise CommandError('INVALID_PROVIDER_REFUND_REF')
    return ref


def _resolve_operator(raw: str):
    token = str(raw or '').strip()
    if not token:
        raise CommandError('OPERATOR_NOT_STAFF: --operator is required')
    qs = get_user_model().objects.filter(is_active=True, is_staff=True)
    user = (qs.filter(pk=int(token)).first() if token.isdigit() else None) or qs.filter(username=token).first()
    if user is None:
        raise CommandError(f'OPERATOR_NOT_STAFF: {token} is not an active is_staff user')
    return user


def _resolve_requester(account, order: Order):
    if order.created_by_id:
        try:
            _authorize_purchase(account, order.created_by)
            return order.created_by
        except ValueError:
            pass
    member = (
        Membership.objects.select_related('user')
        .filter(account=account, role__in=('owner', 'billing_admin'), is_active=True, user__is_active=True)
        .order_by('id').first()
    )
    if member is None:
        raise CommandError('AUTHORIZED_REQUESTER_NOT_FOUND')
    return member.user


def _reconcile_credits(account, order: Order, operator, request_key: str, evidence_hash: str) -> tuple[CreditRefund, bool]:
    existing_qs = CreditRefund.objects.filter(payment__order=order).order_by('created_at', 'id')
    refunded_rows = list(existing_qs.filter(state='refunded'))
    matched = next((r for r in refunded_rows if r.request_key == request_key or r.evidence_hash == evidence_hash), None)
    if matched is not None:
        return matched, True
    if refunded_rows:
        raise CommandError('ORDER_ALREADY_REFUNDED')

    refund_obj = existing_qs.filter(request_key=request_key).exclude(state='released').first()
    if refund_obj is None:
        try:
            reserved = reserve_credit_refund(account, order.pk, request_key, review_evidence_hash=evidence_hash)
        except ValueError as exc:
            raise CommandError(f'CREDIT_REFUND_NOT_ELIGIBLE: {exc}') from exc
        refund_obj = CreditRefund.objects.select_for_update().get(pk=reserved['id'])

    if refund_obj.review_state == 'review':
        refund_obj.review_state = 'approved'
        refund_obj.save(update_fields=['review_state'])
        AuditEvent.objects.create(actor=operator, account=account, action='credit_refund.approved', request_id=refund_obj.pk)

    try:
        resolve_credit_refund(account, refund_obj.pk, 'refunded', evidence_hash=evidence_hash)
    except ValueError as exc:
        raise CommandError(f'CREDIT_REFUND_RESOLVE_FAILED: {exc}') from exc

    refund_obj.refresh_from_db()
    AuditEvent.objects.create(actor=operator, account=account, action='billing.manual_refund.reconciled', request_id=refund_obj.pk)
    return refund_obj, False


def _force_used_service_refund(
    account, subscription: Subscription, order: Order, requester, request_key: str, evidence_hash: str
) -> ServiceRefund:
    payments = list(order.payment_facts.filter(disposition='accepted').order_by('id'))
    if not payments or sum(p.amount_minor for p in payments) != order.amount_minor:
        raise CommandError('PAYMENT_NOT_CONFIRMED')
    allocations = [{'payment_id': str(p.pk), 'amount_minor': rem} for p in payments if (rem := _remaining_cash(p)) > 0]
    if not allocations:
        raise CommandError('NO_REMAINING_REFUNDABLE_CASH')

    if subscription.auto_renew:
        cancel_subscription(account, requester, subscription.pk)
        subscription.refresh_from_db()
    now = timezone.now()
    subscription.refund_cutoff_at = now
    subscription.save(update_fields=['refund_cutoff_at'])

    fingerprint = hashlib.sha256(json.dumps({
        'subscription_id': str(subscription.pk), 'actor_id': str(requester.pk),
        'order_id': str(order.pk), 'policy': 'force-used-test-manual-refund',
    }, sort_keys=True).encode()).hexdigest()
    refund_obj = ServiceRefund.objects.create(
        account=account, subscription=subscription, created_by=requester,
        request_key=request_key, request_hash=fingerprint, status='approved', purpose='service',
        amount_minor=sum(item['amount_minor'] for item in allocations),
        allocations=allocations, pending_from=now, evidence_hash=evidence_hash,
    )
    _freeze_refunded_credits(account, refund_obj, list(subscription.periods.values_list('pk', flat=True)))
    return refund_obj


def _reconcile_subscription(
    account, order: Order, operator, request_key: str, evidence_hash: str, provider_ref: str, force_used: bool
) -> tuple[ServiceRefund, bool, bool]:
    period = SubscriptionPeriod.objects.select_related('subscription').filter(order=order).first()
    subscription = period.subscription if period else Subscription.objects.filter(account=account, initial_order=order).first()
    if subscription is None:
        raise CommandError('SUBSCRIPTION_NOT_FOUND')
    subscription = Subscription.objects.select_for_update().get(pk=subscription.pk)
    requester = _resolve_requester(account, order)

    existing = list(ServiceRefund.objects.filter(subscription=subscription, purpose='service').exclude(status='terminated').order_by('-created_at', '-id'))
    refunded_existing = [r for r in existing if r.status == 'refunded']
    matched = next((r for r in refunded_existing if r.receipts.filter(outcome='refunded', provider_reference=provider_ref).exists()), None)
    if matched is not None:
        return matched, True, False
    if refunded_existing:
        raise CommandError('SUBSCRIPTION_ALREADY_REFUNDED')

    used_force = False
    refund_obj = next((r for r in existing if r.status != 'refunded'), None)
    if refund_obj is None:
        try:
            created = request_service_refund(account, requester, subscription.pk, request_key)
            refund_obj = ServiceRefund.objects.select_for_update().get(pk=created['id'])
        except ValueError as exc:
            if not force_used:
                raise CommandError(f'SERVICE_REFUND_NOT_ELIGIBLE: {exc}') from exc
            refund_obj = _force_used_service_refund(account, subscription, order, requester, request_key, evidence_hash)
            used_force = True

    if refund_obj.status == 'review':
        if operator.has_perm('commerce.change_servicerefund') and refund_obj.created_by_id != operator.pk:
            approve_service_refund(account, refund_obj.pk, operator, evidence_hash=evidence_hash)
            refund_obj.refresh_from_db()
        else:
            refund_obj.status, refund_obj.evidence_hash = 'approved', evidence_hash
            refund_obj.save(update_fields=['status', 'evidence_hash', 'updated_at'])
            AuditEvent.objects.create(actor=operator, account=account, action='service_refund.approved', request_id=refund_obj.pk)

    for alloc in refund_obj.allocations:
        pid = alloc['payment_id']
        if not refund_obj.receipts.filter(payment_id=pid, outcome='refunded').exists():
            try:
                record_service_refund_receipt(
                    account, refund_obj.pk, pid,
                    event_key=f'manual-refund:{evidence_hash[:24]}:{pid}', outcome='refunded',
                    amount_minor=int(alloc['amount_minor']), provider_reference=provider_ref, evidence_hash=evidence_hash,
                )
            except ValueError as exc:
                raise CommandError(f'SERVICE_REFUND_RECEIPT_FAILED: {exc}') from exc

    refund_obj.refresh_from_db()
    action = 'billing.manual_refund.force_test_reconciled' if used_force else 'billing.manual_refund.reconciled'
    AuditEvent.objects.create(actor=operator, account=account, action=action, request_id=refund_obj.pk)
    return refund_obj, False, used_force


class Command(BaseCommand):
    help = 'Idempotently reconcile an offline merchant-console refund into the local billing ledger.'

    def add_arguments(self, parser):
        parser.add_argument('--order', required=True, help='Order UUID.')
        parser.add_argument('--provider-refund-ref', required=True, help='Provider refund reference (1..128 chars).')
        parser.add_argument('--operator', required=True, help='Active is_staff username or integer user PK.')
        parser.add_argument('--force-used-test-order', action='store_true', default=False)
        parser.add_argument('--apply', action='store_true', default=False)

    def handle(self, *args, **options):
        order_uuid = _parse_order_uuid(options['order'])
        provider_ref = _validate_provider_ref(options['provider_refund_ref'])
        operator = _resolve_operator(options['operator'])
        force_used, apply = bool(options['force_used_test_order']), bool(options['apply'])

        with transaction.atomic():
            order = Order.objects.select_related('account', 'created_by', 'quote__product').filter(pk=order_uuid).first()
            if order is None:
                raise CommandError('ORDER_NOT_FOUND')
            account = _lock_account(order.account)
            if not force_used and order.created_by_id == operator.pk:
                raise CommandError('SEPARATION_OF_DUTIES_VIOLATION: operator cannot reconcile self-created order')

            evidence_hash = hashlib.sha256(f'manual-refund:{order.pk}:{provider_ref}'.encode()).hexdigest()
            request_key = f'manual-refund:{evidence_hash[:32]}'
            kind = (order.snapshot or {}).get('kind') or order.quote.product.kind
            if kind == 'credits':
                refund_obj, idempotent_noop = _reconcile_credits(account, order, operator, request_key, evidence_hash)
            elif kind == 'subscription':
                refund_obj, idempotent_noop, _ = _reconcile_subscription(
                    account, order, operator, request_key, evidence_hash, provider_ref, force_used
                )
            else:
                raise CommandError(f'UNSUPPORTED_ORDER_KIND: {kind}')

            findings = check_billing_integrity(account)['findings']
            if findings:
                raise CommandError(f'BILLING_INTEGRITY_FAILED: {json.dumps(findings, ensure_ascii=False)}')
            resolved_tier = resolve_account_highest_plan_tier(account)
            if not active_subscription_periods(account).exists() and resolved_tier != 'free':
                raise CommandError(f'TIER_DOWNGRADE_FAILED: {resolved_tier}')

            summary = {
                'mode': 'apply' if apply else 'dry_run', 'applied': apply, 'idempotent_noop': idempotent_noop,
                'order_id': str(order.pk), 'account_id': str(account.pk), 'kind': kind,
                'refund_id': str(refund_obj.pk), 'amount_minor': int(refund_obj.amount_minor),
                'resolved_plan_tier': resolved_tier, 'integrity_findings_count': len(findings),
                'operator_id': operator.pk,
            }
            if not apply:
                transaction.set_rollback(True)

        self.stdout.write(json.dumps(summary, ensure_ascii=False))
