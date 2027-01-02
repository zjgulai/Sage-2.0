"""Read-only daily billing reconciliation (Beijing day 3-table balance + 12 full-ledger anomaly probes)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone as dt_timezone
from fractions import Fraction
import json, re
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from backend.commerce.billing import _balances, _is_appeal_refund_entry, _quantity, _text
from backend.commerce.models import (CreditBatch, CreditEntry, CreditFreeze, CreditRefund, Order, PaymentAttempt,
                                     PaymentFact, Reservation, SeatPurchaseChange, ServiceRefund, ServiceRefundReceipt, SubscriptionPeriod)
from backend.commerce.subscriptions import active_subscription_periods
from backend.models import StoreRun

_BEIJING_TZ, _DATE_RE, _RUN_TERMINAL = ZoneInfo('Asia/Shanghai'), re.compile(r'^\d{4}-\d{2}-\d{2}$'), ('delivered', 'failed', 'cancelled')
_PROBE_KEYS = (
    'ORPHAN_ORDER_NO_ACCEPTED_FACT', 'ORPHAN_FACT_ORDER_NOT_FULFILLED', 'ABNORMAL_PAYMENT_FACT_REVIEW',
    'UNRECONCILED_PAYMENT_ATTEMPT', 'CREDITS_ORDER_ENTITLEMENT_MISMATCH', 'SUBSCRIPTION_ORDER_ENTITLEMENT_MISMATCH',
    'CREDIT_LEDGER_NON_CONSERVATION', 'REFUNDED_SERVICE_ENTITLEMENT_LEAK', 'REFUNDED_CREDIT_PACK_LEDGER_MISMATCH',
    'RESERVATION_LEDGER_MISMATCH', 'STALE_OPEN_RESERVATION', 'STORE_RUN_RESERVATION_MISMATCH',
)


def _parse_target_date(raw: str | None) -> date:
    if raw is None:
        return timezone.now().astimezone(_BEIJING_TZ).date()
    token = str(raw).strip()
    try:
        if not _DATE_RE.fullmatch(token):
            raise ValueError
        return date.fromisoformat(token)
    except ValueError as exc:
        raise CommandError('INVALID_DATE: expected YYYY-MM-DD') from exc


def _order_kind(order: Order) -> str:
    snap = order.snapshot if isinstance(order.snapshot, dict) else {}
    return str(snap.get('kind') or (order.quote.product.kind if order.quote_id else ''))


def _credits_entitlement_ok(order: Order) -> bool:
    batch = CreditBatch.objects.filter(order=order, source='purchased', account_id=order.account_id).first()
    if batch is None:
        return False
    snap = order.snapshot if isinstance(order.snapshot, dict) else {}
    try:
        expected, initial = _quantity(snap.get('credits_quantity'), positive=True), _quantity(batch.initial_quantity, positive=True)
        grants = sum((_quantity(e.quantity, positive=True) for e in batch.entries.filter(kind='grant') if not _is_appeal_refund_entry(batch, e)), Fraction(0))
    except (ValueError, TypeError):
        return False
    return initial == expected and grants == initial


def _subscription_entitlement_ok(order: Order, now: datetime) -> bool:
    snap = order.snapshot if isinstance(order.snapshot, dict) else {}
    if snap.get('seat_purchase_change_id'):
        return SeatPurchaseChange.objects.filter(order=order, state='activated', account_id=order.account_id).exists()
    period = SubscriptionPeriod.objects.select_related('subscription').filter(order=order, subscription__account_id=order.account_id).first()
    if period is None:
        return False
    sub = period.subscription
    cutoff = min((v for v in (sub.superseded_at, sub.refund_cutoff_at) if v is not None), default=None)
    try:
        qty = _quantity((period.snapshot or {}).get('credits_quantity', '0'))
    except (ValueError, TypeError):
        return False
    if period.starts_at <= now and (cutoff is None or cutoff > period.starts_at) and qty > 0:
        return CreditBatch.objects.filter(subscription_period=period, service_month=0).exists()
    return True


def _sum_entries(qs) -> tuple[int, str]:
    total, count = Fraction(0), 0
    for raw_qty in qs.values_list('quantity', flat=True).iterator():
        count += 1
        try:
            total += _quantity(raw_qty)
        except ValueError:
            pass
    return count, _text(total)


def _reservation_ledger_ok(res: Reservation) -> bool:
    try:
        qty = _quantity(res.quantity, positive=True)
        settled = _quantity(res.settled_quantity) if res.settled_quantity is not None else None
        sums = {'reserve': Fraction(0), 'settle': Fraction(0), 'release': Fraction(0)}
        for k, raw_q, acct_id in res.entries.values_list('kind', 'quantity', 'batch__account_id'):
            if k not in sums or acct_id != res.account_id:
                return False
            sums[k] += _quantity(raw_q, positive=True)
    except (ValueError, TypeError):
        return False
    if res.state == 'pending':
        return res.shared_task_id is not None and not any(sums.values())
    if sums['reserve'] != qty:
        return False
    if res.state == 'reserved':
        return sums['settle'] == 0 and sums['release'] == 0
    return ((settled is not None and sums['settle'] == settled and sums['settle'] + sums['release'] == qty) if res.state == 'settled'
            else (res.state == 'released' and sums['settle'] == 0 and sums['release'] == qty and settled in (None, 0)))


def _store_run_reservation_ok(run: StoreRun, res_map: dict[str, Reservation]) -> bool:
    eng = run.engine if isinstance(run.engine, dict) else {}
    pending = bool(run.settle_error or eng.get('quota_settlement_state') == 'held_pending_reconcile' or eng.get('reconciliation_required'))
    if not run.reservation_id:
        return run.reserved == 0 and run.charged == 0 and not (run.state in _RUN_TERMINAL and pending)
    res = res_map.get(run.reservation_id)
    try:
        if res is None or res.account_id != run.account_id or _quantity(res.quantity, positive=True) != Fraction(run.reserved):
            return False
        settled = _quantity(res.settled_quantity) if res.settled_quantity is not None else Fraction(0)
    except (ValueError, TypeError):
        return False
    if run.state in ('queued', 'running'):
        return res.state == 'reserved'
    return (run.state in _RUN_TERMINAL and not pending and res.state != 'reserved'
            and ((res.state in ('released', 'settled') and settled == 0) if run.charged == 0
                 else (res.state == 'settled' and settled == Fraction(run.charged))))


def _collect_part_a(start_utc: datetime, end_utc: datetime, now: datetime) -> tuple[dict, bool]:
    paid_orders = list(Order.objects.select_related('quote__product').filter(
        Q(paid_at__gte=start_utc, paid_at__lt=end_utc) | Q(status__in=('fulfilled', 'paid_pending_entitlement'), paid_at__isnull=True,
                                                           created_at__gte=start_utc, created_at__lt=end_utc)).order_by('id'))
    fulfilled = [o for o in paid_orders if o.status == 'fulfilled' and o.paid_at is not None]
    paid_cnt, paid_minor, ful_cnt, ful_minor = len(paid_orders), sum(o.amount_minor for o in paid_orders), len(fulfilled), sum(o.amount_minor for o in fulfilled)
    facts = list(PaymentFact.objects.filter(disposition='accepted', paid_at__gte=start_utc, paid_at__lt=end_utc).order_by('id'))
    fact_cnt, fact_minor = len(facts), sum(f.amount_minor for f in facts)
    by_ch = {ch: {'count': 0, 'amount_minor': 0} for ch in ('alipay', 'wechat', 'other')}
    for f in facts:
        b = by_ch[f.channel if f.channel in ('alipay', 'wechat') else 'other']
        b['count'], b['amount_minor'] = b['count'] + 1, b['amount_minor'] + f.amount_minor
    svc = list(ServiceRefundReceipt.objects.filter(outcome='refunded', created_at__gte=start_utc, created_at__lt=end_utc).values_list('amount_minor', flat=True))
    cred = list(CreditRefund.objects.filter(state='refunded', resolved_at__gte=start_utc, resolved_at__lt=end_utc).values_list('amount_minor', flat=True))
    svc_minor, cred_minor, total_refunded = sum(svc), sum(cred), sum(svc) + sum(cred)
    new_periods = SubscriptionPeriod.objects.filter(created_at__gte=start_utc, created_at__lt=end_utc).count()
    day_e = CreditEntry.objects.filter(created_at__gte=start_utc, created_at__lt=end_utc)
    ap_q = Q(event_key__startswith='appeal_refund:') | Q(batch__source_key__startswith='store-appeal:')
    g_cnt, g_qty = _sum_entries(day_e.filter(kind='grant').exclude(ap_q))
    ap_cnt, ap_qty = _sum_entries(day_e.filter(kind='grant').filter(ap_q))
    r_cnt, r_qty = _sum_entries(day_e.filter(kind='refund'))
    wf = {k: _sum_entries(day_e.filter(kind=k)) for k in ('reserve', 'settle', 'release')}
    open_cnt, open_qty = _sum_entries(Reservation.objects.filter(state='reserved'))
    mismatches = sum(0 if (_credits_entitlement_ok(o) if _order_kind(o) == 'credits' else (_subscription_entitlement_ok(o, now) if _order_kind(o) == 'subscription' else False)) else 1 for o in fulfilled)
    balanced = paid_cnt == ful_cnt == fact_cnt and paid_minor == ful_minor == fact_minor and mismatches == 0
    return {
        'orders': {'paid_order_count': paid_cnt, 'paid_order_amount_minor': paid_minor, 'fulfilled_order_count': ful_cnt, 'fulfilled_order_amount_minor': ful_minor},
        'payments_and_refunds': {
            'accepted_fact_count': fact_cnt, 'accepted_fact_amount_minor': fact_minor, 'by_channel': by_ch,
            'service_refund_count': len(svc), 'service_refund_amount_minor': svc_minor, 'credit_refund_count': len(cred),
            'credit_refund_amount_minor': cred_minor, 'total_refunded_minor': total_refunded, 'net_cash_flow_minor': fact_minor - total_refunded},
        'entitlements': {
            'new_subscription_period_count': new_periods, 'credit_grant_count': g_cnt, 'credit_grant_quantity': g_qty,
            'credit_appeal_refund_count': ap_cnt, 'credit_appeal_refund_quantity': ap_qty,
            'credit_refund_count': r_cnt, 'credit_refund_quantity': r_qty, 'entitlement_mismatch_count': mismatches},
        'workflow_credits': {
            **{f'{k}_{s}': wf[k][i] for k in ('reserve', 'settle', 'release') for i, s in enumerate(('count', 'quantity'))},
            'appeal_refund_count': ap_cnt, 'appeal_refund_quantity': ap_qty, 'open_reservation_count': open_cnt, 'open_reservation_credits': open_qty},
    }, balanced


def _collect_probes(now: datetime) -> tuple[dict[str, int], dict[str, list[str]]]:
    counts, samples = {k: 0 for k in _PROBE_KEYS}, {k: [] for k in _PROBE_KEYS}

    def rec(key: str, obj_id) -> None:
        counts[key] += 1
        if len(samples[key]) < 20:
            samples[key].append(str(obj_id))

    def rec_qs(key: str, qs) -> None:
        for pk in qs.order_by('id').values_list('id', flat=True):
            rec(key, pk)

    for order in Order.objects.filter(Q(status__in=('fulfilled', 'paid_pending_entitlement')) | Q(paid_at__isnull=False)).order_by('id'):
        if sum(order.payment_facts.filter(disposition='accepted', currency=order.currency).values_list('amount_minor', flat=True)) != order.amount_minor:
            rec('ORPHAN_ORDER_NO_ACCEPTED_FACT', order.pk)
    rec_qs('ORPHAN_FACT_ORDER_NOT_FULFILLED', PaymentFact.objects.filter(disposition='accepted').exclude(order__status='fulfilled', order__paid_at__isnull=False))
    rec_qs('ABNORMAL_PAYMENT_FACT_REVIEW', PaymentFact.objects.exclude(disposition='accepted'))
    rec_qs('UNRECONCILED_PAYMENT_ATTEMPT', PaymentAttempt.objects.filter(Q(needs_reconciliation=True) | Q(state__in=('unknown', 'review'))))
    for order in Order.objects.filter(status='fulfilled').select_related('quote__product').order_by('id'):
        kind = _order_kind(order)
        if kind == 'credits' and not _credits_entitlement_ok(order):
            rec('CREDITS_ORDER_ENTITLEMENT_MISMATCH', order.pk)
        elif kind == 'subscription' and not _subscription_entitlement_ok(order, now):
            rec('SUBSCRIPTION_ORDER_ENTITLEMENT_MISMATCH', order.pk)
    for batch in CreditBatch.objects.order_by('id'):
        try:
            _balances(batch)
        except ValueError:
            rec('CREDIT_LEDGER_NON_CONSERVATION', batch.pk)
    for sr in ServiceRefund.objects.filter(purpose='service').filter(Q(status='refunded') | Q(receipts__outcome='refunded')).distinct().select_related('subscription', 'account').order_by('id'):
        sub = sr.subscription
        rcpt_sum = sum(sr.receipts.filter(outcome='refunded').values_list('amount_minor', flat=True))
        bad_freeze = CreditFreeze.objects.filter(batch__account_id=sr.account_id, request_key=f'service-refund:{sr.pk}').exclude(state='refunded').exists()
        active_leak = bool(sub.refund_cutoff_at is not None and sub.refund_cutoff_at <= now and active_subscription_periods(sr.account, now).filter(subscription=sub).exists())
        if sr.status != 'refunded' or rcpt_sum != sr.amount_minor or sub.refund_cutoff_at is None or sub.refund_cutoff_at > sr.pending_from or sub.auto_renew or bad_freeze or active_leak:
            rec('REFUNDED_SERVICE_ENTITLEMENT_LEAK', sr.pk)
    exp_hold = {'reserved': 'frozen', 'released': 'released', 'refunded': 'refunded'}
    for item in CreditRefund.objects.select_related('freeze__batch', 'payment__order').order_by('id'):
        hold = item.freeze
        frz_ok = CreditEntry.objects.filter(batch=hold.batch, event_key=f'freeze:{hold.pk}', kind='freeze', quantity=hold.quantity).exists()
        res_qs = CreditEntry.objects.filter(batch=hold.batch, event_key=f'resolve-freeze:{hold.pk}')
        res_ok = not res_qs.exists() if item.state == 'reserved' else res_qs.filter(kind='refund' if item.state == 'refunded' else 'unfreeze', quantity=hold.quantity).exists()
        if (hold.batch.account_id != item.payment.order.account_id or hold.batch.order_id != item.payment.order_id or not frz_ok or not res_ok
                or hold.state != exp_hold.get(item.state) or (item.state != 'reserved' and (not item.resolved_at or item.evidence_hash != hold.evidence_hash))):
            rec('REFUNDED_CREDIT_PACK_LEDGER_MISMATCH', item.pk)
    for fact in PaymentFact.objects.filter(credit_refunds__isnull=False).distinct().order_by('id'):
        if sum(fact.credit_refunds.exclude(state='released').values_list('amount_minor', flat=True)) > fact.amount_minor:
            rec('REFUNDED_CREDIT_PACK_LEDGER_MISMATCH', fact.pk)
    res_map = {str(r.pk): r for r in Reservation.objects.order_by('id')}
    for res in res_map.values():
        if not _reservation_ledger_ok(res):
            rec('RESERVATION_LEDGER_MISMATCH', res.pk)
    rec_qs('STALE_OPEN_RESERVATION', Reservation.objects.filter(state='reserved', shared_task__isnull=True, created_at__lte=now - timedelta(hours=6)))
    for run in StoreRun.objects.order_by('id'):
        if not _store_run_reservation_ok(run, res_map):
            rec('STORE_RUN_RESERVATION_MISMATCH', run.pk)
    return counts, samples


class Command(BaseCommand):
    help = 'Read-only daily billing reconciliation (Beijing day 3-table balance + 12 full-ledger anomaly probes).'

    def add_arguments(self, parser):
        parser.add_argument('--date', default=None, help='Beijing natural date YYYY-MM-DD (default: today).')
        parser.add_argument('--json', action='store_true', default=False, help='Output compact JSON to stdout.')

    def handle(self, *args, **options):
        target = _parse_target_date(options['date'])
        day_start = datetime(target.year, target.month, target.day, tzinfo=_BEIJING_TZ)
        start_utc, end_utc = day_start.astimezone(dt_timezone.utc), (day_start + timedelta(days=1)).astimezone(dt_timezone.utc)
        was_in_atomic = connection.in_atomic_block
        with transaction.atomic():
            if connection.vendor == 'postgresql' and not was_in_atomic:
                with connection.cursor() as cursor:
                    cursor.execute('SET LOCAL transaction_read_only = on')
            now = timezone.now()
            part_a, daily_balanced = _collect_part_a(start_utc, end_utc, now)
            probes, probe_samples = _collect_probes(now)
        ok = daily_balanced and all(count == 0 for count in probes.values())
        payload = {'date': target.isoformat(), 'timezone': 'Asia/Shanghai',
                   'window': {'start_utc': start_utc.isoformat(), 'end_utc': end_utc.isoformat(), 'bounds': '[start,end)'},
                   'daily_balanced': daily_balanced, 'part_a': part_a, 'probes': probes, 'probe_samples': probe_samples, 'ok': ok}
        self.stdout.write(json.dumps(payload, ensure_ascii=False, indent=None if options['json'] else 2))
        if not ok:
            raise CommandError('DAILY_BILLING_RECONCILIATION_FAILED', returncode=1)
