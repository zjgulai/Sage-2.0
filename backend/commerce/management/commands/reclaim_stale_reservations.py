"""Safely reclaim stale open whole-task Reservations (dry-run by default; never blindly releases unknown_timeout)."""
from __future__ import annotations

from datetime import timedelta
import json, uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from backend import store_runs
from backend.commerce import billing
from backend.commerce.billing import _lock_account
from backend.commerce.models import Reservation
from backend.models import BillingAccount, StoreRun

_STORE_RUN_PREFIX = 'store-run:'
_RECLAIM_KEY = {'finalize': 'reclaimed_via_finalize', 'retry': 'reclaimed_via_retry', 'orphan': 'reclaimed_orphan'}


def _parse_store_run_id(task_key: str) -> uuid.UUID | None:
    if not task_key or not task_key.startswith(_STORE_RUN_PREFIX):
        return None
    try:
        return uuid.UUID(task_key[len(_STORE_RUN_PREFIX):])
    except ValueError:
        return None


def _is_pending_reconcile(run: StoreRun) -> bool:
    eng = run.engine if isinstance(run.engine, dict) else {}
    return (run.failure_code == 'UNKNOWN_TIMEOUT' or run.settle_error == 'UNKNOWN_TIMEOUT'
            or eng.get('run_stop_state') == 'unknown_timeout'
            or eng.get('quota_settlement_state') == 'held_pending_reconcile'
            or bool(eng.get('reconciliation_required')))


def _classify(res: Reservation, run: StoreRun | None, include_unknown: bool) -> str:
    if run is None:
        return 'orphan'
    if _is_pending_reconcile(run) and not include_unknown:
        return 'skipped_pending_reconcile'
    if run.reservation_id and run.reservation_id != str(res.pk):
        return 'manual_review_required'
    if run.state in ('queued', 'running'):
        return 'finalize' if run.reservation_id == str(res.pk) else 'manual_review_required'
    if run.state in store_runs.TERMINAL:
        return 'retry' if (run.settle_error or run.charged == 0) else 'manual_review_required'
    return 'manual_review_required'


def _release_hold(account: BillingAccount, reservation_id: uuid.UUID) -> None:
    try:
        billing.release_credits(account, reservation_id)
    except ValueError as exc:
        if str(exc) != 'CONFIG_INCOMPLETE':
            raise
        billing.release_lapsed_credits(account, reservation_id)


def _apply_one(res_id: uuid.UUID, account_id: uuid.UUID, task_key: str, include_unknown: bool) -> tuple[str, str | None, str | None]:
    run_uuid = _parse_store_run_id(task_key)
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().filter(pk=run_uuid).first() if run_uuid else None
        account = _lock_account(BillingAccount(pk=account_id))
        res = Reservation.objects.select_for_update().filter(pk=res_id).first()
        if res is None or res.state != 'reserved':
            return 'already_closed', None, None
        action, run_no = _classify(res, run, include_unknown), (run.number if run is not None else None)
        if action in ('skipped_pending_reconcile', 'manual_review_required'):
            return action, run_no, res.quantity
        was_pending = run is not None and _is_pending_reconcile(run)
        if action == 'finalize' and run is not None:
            store_runs.finalize(run.pk, 'failed', failure='STALE_TIMEOUT')
            res.refresh_from_db()
            if res.state == 'reserved' and include_unknown:
                store_runs.retry_settlement(run.pk)
                res.refresh_from_db()
            if res.state == 'reserved':
                return 'error', run_no, res.quantity
        elif action == 'retry' and run is not None:
            if run.settle_error:
                ok = store_runs.retry_settlement(run.pk)
                res.refresh_from_db()
                if not (ok and res.state != 'reserved'):
                    return 'error', run_no, res.quantity
            else:
                _release_hold(account, res.pk)
        else:
            _release_hold(account, res.pk)
        if run is not None and include_unknown and was_pending:
            run.refresh_from_db()
            eng = run.engine if isinstance(run.engine, dict) else {}
            run.engine = {**eng, 'quota_settlement_state': 'released_zero_credit', 'reconciliation_required': False}
            run.save(update_fields=['engine', 'updated_at'])
        return action, run_no, res.quantity


class Command(BaseCommand):
    help = 'Safely reclaim stale open whole-task Reservations (dry-run by default; preserves unknown_timeout).'

    def add_arguments(self, parser):
        parser.add_argument('--max-age-minutes', type=int, default=360)
        parser.add_argument('--limit', type=int, default=200)
        parser.add_argument('--apply', action='store_true', default=False)
        parser.add_argument('--include-unknown-timeout', action='store_true', default=False)
        parser.add_argument('--json', action='store_true', default=False)

    def handle(self, *args, **options):
        max_age = options['max_age_minutes']
        if max_age < 0:
            raise CommandError('INVALID_MAX_AGE_MINUTES: must be >= 0')
        limit, apply, include_unknown = max(1, min(options['limit'], 1000)), bool(options['apply']), bool(options['include_unknown_timeout'])
        rows = list(Reservation.objects.filter(state='reserved', shared_task__isnull=True, created_at__lte=timezone.now() - timedelta(minutes=max_age))
                    .order_by('created_at', 'id').values_list('id', 'account_id', 'task_key', 'quantity')[:limit])
        summary = {'mode': 'apply' if apply else 'dry_run', 'applied': apply, 'max_age_minutes': max_age, 'include_unknown_timeout': include_unknown,
                   'scanned': len(rows), 'reclaimed_via_finalize': 0, 'reclaimed_via_retry': 0, 'reclaimed_orphan': 0,
                   'skipped_pending_reconcile': 0, 'manual_review_required': 0, 'errors': 0, 'planned': {'finalize': 0, 'retry': 0, 'orphan': 0}, 'samples': []}

        def record(res_id, task_key, qty, action, run_no):
            if len(summary['samples']) < 20:
                summary['samples'].append({'reservation_id': str(res_id), 'task_key': task_key, 'quantity': qty, 'action': action, 'run_number': run_no})

        if not apply:
            was_atomic = connection.in_atomic_block
            with transaction.atomic():
                if connection.vendor == 'postgresql' and not was_atomic:
                    with connection.cursor() as cursor:
                        cursor.execute('SET LOCAL transaction_read_only = on')
                for res_id, _, task_key, qty in rows:
                    res = Reservation.objects.filter(pk=res_id, state='reserved').first()
                    if res is None:
                        continue
                    run_uuid = _parse_store_run_id(task_key)
                    run = StoreRun.objects.filter(pk=run_uuid).first() if run_uuid else None
                    action = _classify(res, run, include_unknown)
                    (summary['planned'] if action in summary['planned'] else summary)[action] += 1
                    record(res_id, task_key, qty, action, run.number if run else None)
        else:
            for res_id, account_id, task_key, qty in rows:
                try:
                    action, run_no, cur_qty = _apply_one(res_id, account_id, task_key, include_unknown)
                except Exception:
                    action, run_no, cur_qty = 'error', None, qty
                if action == 'already_closed':
                    continue
                if action in _RECLAIM_KEY:
                    summary['planned'][action] += 1
                    summary[_RECLAIM_KEY[action]] += 1
                else:
                    summary['errors' if action == 'error' else action] += 1
                record(res_id, task_key, cur_qty or qty, action, run_no)
        self.stdout.write(json.dumps(summary, ensure_ascii=False, indent=None if options['json'] else 2))
        if summary['manual_review_required'] > 0 or summary['errors'] > 0:
            raise CommandError('STALE_RESERVATION_RECLAIM_ATTENTION_REQUIRED', returncode=1)
