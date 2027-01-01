"""Controlled, fail-closed, auditable CLI entrypoint for approved CreditRefund execution.

Wraps the existing payment adapters (`submit_alipay_refund`, `query_alipay_refund`,
`submit_wechat_refund`, `query_wechat_refund`) behind four hard gates:
  1. Approved-and-executable state gate (`review_state == 'approved'`, valid state).
  2. Hard SoD gate (`created_by_id != approver_id` and `operator_id != created_by_id`).
  3. Channel live-refund switch & restricted egress proxy gate (`http://egress:3128`)
     on `--execute`.
  4. Sanitized `AuditEvent` persistence & strict idempotency (already refunded or
     in-flight claimed refunds never trigger a duplicate external submission).
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from backend import payments
from backend.commerce.models import CreditRefund, PaymentAttempt, ServiceRefund
from backend.models import AuditEvent

REQUIRED_EGRESS_PROXY = 'http://egress:3128'
_SAFE_CODE_RE = re.compile(r'^[A-Z0-9_]{1,64}$')
_SAFE_RESULT_KEYS = (
    'id',
    'order_id',
    'payment_id',
    'state',
    'review_state',
    'status',
    'amount_minor',
    'currency',
    'query_status',
)


def _resolve_staff_operator(raw_operator_id: str):
    raw = str(raw_operator_id or '').strip()
    if not raw.isdigit():
        raise CommandError('OPERATOR_NOT_STAFF: --operator-id must be an active is_staff integer user ID')
    user = get_user_model().objects.filter(pk=int(raw), is_active=True, is_staff=True).first()
    if user is None:
        raise CommandError(f'OPERATOR_NOT_STAFF: operator_id={raw} is not an active is_staff user')
    return user


def _parse_refund_uuid(raw_refund_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw_refund_id).strip())
    except (ValueError, TypeError, AttributeError) as exc:
        raise CommandError('INVALID_REFUND_ID') from exc


def _claim_event_keys(channel: str, refund_id: uuid.UUID) -> list[str]:
    if channel == 'alipay':
        return [f'sandbox-refund-claim:{refund_id}', f'live-refund-claim:{refund_id}']
    if channel == 'wechat':
        return [f'wechat-refund-claim:{refund_id}']
    return []


def _channel_gate_status(channel: str) -> tuple[bool, str, bool]:
    if channel == 'alipay':
        enabled = getattr(settings, 'BILLING_ALIPAY_LIVE_REFUND_ENABLED', False) is True
        proxy = getattr(settings, 'BILLING_ALIPAY_EGRESS_PROXY', '')
        return enabled, proxy if isinstance(proxy, str) else '', proxy == REQUIRED_EGRESS_PROXY
    if channel == 'wechat':
        enabled = getattr(settings, 'BILLING_WECHAT_LIVE_REFUND_ENABLED', False) is True
        proxy = getattr(settings, 'BILLING_WECHAT_EGRESS_PROXY', '')
        return enabled, proxy if isinstance(proxy, str) else '', proxy == REQUIRED_EGRESS_PROXY
    return False, '', False


def _sanitize_adapter_result(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    clean = {}
    for key in _SAFE_RESULT_KEYS:
        if key in raw and isinstance(raw[key], (str, int, bool, type(None))):
            clean[key] = raw[key]
    return clean


def _safe_error_code(exc: Exception) -> str:
    candidate = str(exc).strip() if exc.args else ''
    return candidate if _SAFE_CODE_RE.fullmatch(candidate) else 'REFUND_EXECUTION_ERROR'


def _verify_sod(refund: CreditRefund, operator) -> tuple[int, int | None]:
    """Enforce hard SoD: created_by_id != approver_id and operator_id != created_by_id."""
    order = refund.payment.order
    order_creator_id = order.created_by_id
    requested_actors = set(
        AuditEvent.objects.filter(
            action='credit_refund.requested',
            request_id=refund.pk,
            actor_id__isnull=False,
        ).values_list('actor_id', flat=True)
    )
    creator_ids = {order_creator_id} | requested_actors

    approver_ids = list(
        AuditEvent.objects.filter(
            action='credit_refund.approved',
            request_id=refund.pk,
            actor_id__isnull=False,
        )
        .order_by('-created_at', '-id')
        .values_list('actor_id', flat=True)
    )

    def _matches_request_evidence(user_id: int) -> bool:
        digest = hashlib.sha256(
            f'credit-refund-20261016:{order.pk}:{user_id}:{refund.request_key}'.encode()
        ).hexdigest()
        return refund.review_evidence_hash == digest

    for approver_id in approver_ids:
        if approver_id in creator_ids or _matches_request_evidence(approver_id):
            raise CommandError(
                f'SEPARATION_OF_DUTIES_VIOLATION: created_by_id ({order_creator_id}) == approver_id ({approver_id})'
            )

    if operator.pk in creator_ids or _matches_request_evidence(operator.pk):
        raise CommandError(
            f'SEPARATION_OF_DUTIES_VIOLATION: operator_id ({operator.pk}) cannot execute self-created refund'
        )

    primary_approver_id = approver_ids[0] if approver_ids else None
    return order_creator_id, primary_approver_id


class Command(BaseCommand):
    help = (
        'Controlled, audited CLI for approved CreditRefund channel execution and query '
        '(Alipay / WeChat Pay) with four fail-closed security gates.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--refund-id', required=True, help='CreditRefund UUID.')
        parser.add_argument('--operator-id', required=True, help='Active is_staff operator user ID.')
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument(
            '--dry-run',
            action='store_true',
            default=False,
            help='Evaluate all four hard gates without writing AuditEvent or calling provider APIs.',
        )
        mode.add_argument(
            '--execute',
            action='store_true',
            default=False,
            help='Execute an approved refund (or idempotently reconcile if already claimed/refunded).',
        )
        mode.add_argument(
            '--query',
            action='store_true',
            default=False,
            help='Query provider refund status only (never submits a new refund).',
        )

    def handle(self, *args, **options):
        refund_uuid = _parse_refund_uuid(options['refund_id'])
        operator = _resolve_staff_operator(options['operator_id'])

        refund = (
            CreditRefund.objects.select_related('payment__order__account', 'freeze__batch')
            .filter(pk=refund_uuid)
            .first()
        )
        if refund is None:
            if ServiceRefund.objects.filter(pk=refund_uuid).exists():
                raise CommandError('SERVICE_REFUND_CHANNEL_EXECUTION_UNSUPPORTED')
            raise CommandError('REFUND_NOT_FOUND')

        payment = refund.payment
        order = payment.order
        account = order.account
        channel = payment.channel
        if channel not in ('alipay', 'wechat'):
            raise CommandError(f'UNSUPPORTED_REFUND_CHANNEL: {channel}')

        attempt = PaymentAttempt.objects.filter(account=account, order_id=order.pk).first()
        if attempt is None:
            raise CommandError('PAYMENT_ATTEMPT_NOT_FOUND')

        # Gate 1: Approved-and-executable state gate.
        if refund.review_state != 'approved':
            raise CommandError(f'REFUND_NOT_APPROVED: review_state={refund.review_state}')
        if refund.state not in ('reserved', 'refunded'):
            raise CommandError(f'REFUND_STATE_CONFLICT: state={refund.state}')

        # Gate 2: Hard Separation-of-Duties gate (created_by_id != approver_id, operator != creator).
        created_by_id, approver_id = _verify_sod(refund, operator)

        already_refunded = refund.state == 'refunded'
        in_flight_claimed = attempt.events.filter(
            event_key__in=_claim_event_keys(channel, refund.pk)
        ).exists()
        live_refund_enabled, _, egress_proxy_valid = _channel_gate_status(channel)

        base_summary = {
            'refund_id': str(refund.pk),
            'account_id': str(account.pk),
            'channel': channel,
            'amount_minor': refund.amount_minor,
            'currency': payment.currency,
            'review_state': refund.review_state,
            'state': refund.state,
            'created_by_id': created_by_id,
            'approver_id': approver_id,
            'operator_id': operator.pk,
            'already_refunded': already_refunded,
            'in_flight_claimed': in_flight_claimed,
            'live_refund_enabled': live_refund_enabled,
            'egress_proxy_valid': egress_proxy_valid,
            'sod_verified': True,
        }

        if options['dry_run']:
            self.stdout.write(json.dumps({
                **base_summary,
                'mode': 'dry_run',
                'eligible_to_submit': (
                    (not already_refunded)
                    and (not in_flight_claimed)
                    and live_refund_enabled
                    and egress_proxy_valid
                ),
                'provider_called': False,
            }, ensure_ascii=False))
            return

        if options['query']:
            if already_refunded:
                AuditEvent.objects.create(
                    actor=operator,
                    account=account,
                    action='billing.refund.queried',
                    request_id=refund.pk,
                )
                self.stdout.write(json.dumps({
                    **base_summary,
                    'mode': 'query',
                    'provider_called': False,
                    'idempotent_noop': True,
                }, ensure_ascii=False))
                return

            query_fn = payments.query_alipay_refund if channel == 'alipay' else payments.query_wechat_refund
            try:
                raw_result = query_fn(account, refund.pk)
            except (ValueError, RuntimeError) as exc:
                code = _safe_error_code(exc)
                AuditEvent.objects.create(
                    actor=operator,
                    account=account,
                    action='billing.refund.query_failed',
                    request_id=refund.pk,
                )
                raise CommandError(f'REFUND_QUERY_FAILED: {code}') from None

            refund.refresh_from_db()
            AuditEvent.objects.create(
                actor=operator,
                account=account,
                action='billing.refund.queried',
                request_id=refund.pk,
            )
            self.stdout.write(json.dumps({
                **base_summary,
                'state': refund.state,
                'mode': 'query',
                'provider_called': True,
                'provider_submitted': False,
                'result': _sanitize_adapter_result(raw_result),
            }, ensure_ascii=False))
            return

        # --execute mode
        # Gate 4 (idempotency short-circuit): already refunded never calls provider again.
        if already_refunded:
            AuditEvent.objects.create(
                actor=operator,
                account=account,
                action='billing.refund.execute_noop_refunded',
                request_id=refund.pk,
            )
            self.stdout.write(json.dumps({
                **base_summary,
                'mode': 'execute',
                'provider_called': False,
                'provider_submitted': False,
                'idempotent_noop': True,
            }, ensure_ascii=False))
            return

        # Gate 3: Strict channel live-refund switch & restricted egress proxy check.
        if not egress_proxy_valid:
            raise CommandError(
                f'REFUND_EGRESS_PROXY_REQUIRED: {channel} requires {REQUIRED_EGRESS_PROXY}'
            )
        if not in_flight_claimed and not live_refund_enabled:
            raise CommandError(
                f'REFUND_CHANNEL_DISABLED: {channel} live refund switch is closed'
            )

        # Gate 4 (in-flight idempotency): if claim already exists, reconcile via query only!
        if in_flight_claimed:
            query_fn = payments.query_alipay_refund if channel == 'alipay' else payments.query_wechat_refund
            try:
                raw_result = query_fn(account, refund.pk)
            except (ValueError, RuntimeError) as exc:
                code = _safe_error_code(exc)
                AuditEvent.objects.create(
                    actor=operator,
                    account=account,
                    action='billing.refund.execute_failed',
                    request_id=refund.pk,
                )
                raise CommandError(f'REFUND_RECONCILE_FAILED: {code}') from None

            refund.refresh_from_db()
            AuditEvent.objects.create(
                actor=operator,
                account=account,
                action='billing.refund.execute_reconciled',
                request_id=refund.pk,
            )
            self.stdout.write(json.dumps({
                **base_summary,
                'state': refund.state,
                'mode': 'execute',
                'provider_called': True,
                'provider_submitted': False,
                'reconciled_in_flight': True,
                'result': _sanitize_adapter_result(raw_result),
            }, ensure_ascii=False))
            return

        submit_fn = payments.submit_alipay_refund if channel == 'alipay' else payments.submit_wechat_refund
        try:
            raw_result = submit_fn(account, refund.pk)
        except (ValueError, RuntimeError) as exc:
            code = _safe_error_code(exc)
            AuditEvent.objects.create(
                actor=operator,
                account=account,
                action='billing.refund.execute_failed',
                request_id=refund.pk,
            )
            raise CommandError(f'REFUND_EXECUTION_FAILED: {code}') from None

        refund.refresh_from_db()
        AuditEvent.objects.create(
            actor=operator,
            account=account,
            action='billing.refund.execute_submitted',
            request_id=refund.pk,
        )
        self.stdout.write(json.dumps({
            **base_summary,
            'state': refund.state,
            'mode': 'execute',
            'provider_called': True,
            'provider_submitted': True,
            'result': _sanitize_adapter_result(raw_result),
        }, ensure_ascii=False))
