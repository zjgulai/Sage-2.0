"""Workspace credit circuit breaker and high-credit run confirmation guard (0 migrations).

Enforced inside `store_runs.start_run()` under `BillingAccount.select_for_update()`
so Web, Desktop App, and MCP runs share identical anti-drain limits without TOCTOU races.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings as django_settings
from django.utils import timezone

from .commerce.models import CreditEntry, Reservation

SHANGHAI_TZ = ZoneInfo('Asia/Shanghai')
BURST_WINDOW_MINUTES = 10

DEFAULT_SINGLE_RUN_CONFIRM_CREDITS = 200
DEFAULT_BURST_10M_CREDIT_LIMIT = 2400
DEFAULT_DAILY_CREDIT_LIMIT = 12000
DEFAULT_MONTHLY_CREDIT_LIMIT = 100000


def _parse_nonneg_int(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = int(str(raw).strip() if isinstance(raw, str) else raw)
    except (TypeError, ValueError):
        return None
    return val if val >= 0 else None


def _read_int_limit(primary: str, default: int, *, aliases: tuple[str, ...] = ()) -> int:
    for name in (primary, *aliases):
        if hasattr(django_settings, name):
            val = _parse_nonneg_int(getattr(django_settings, name))
            if val is not None:
                return val
    for name in (primary, *aliases):
        for env_key in (name, f'SAGE_{name}'):
            raw_env = os.environ.get(env_key, '').strip()
            if raw_env:
                val = _parse_nonneg_int(raw_env)
                if val is not None:
                    return val
    return default


def guard_limits() -> dict[str, int]:
    """Return active guard thresholds resolved dynamically from settings or environment."""
    return {
        'single_run_confirm_credits': _read_int_limit(
            'STORE_WORKFLOW_SINGLE_RUN_CONFIRM_CREDITS', DEFAULT_SINGLE_RUN_CONFIRM_CREDITS,
        ),
        'burst_10m_credit_limit': _read_int_limit(
            'STORE_WORKFLOW_BURST_10M_CREDIT_LIMIT', DEFAULT_BURST_10M_CREDIT_LIMIT,
            aliases=('STORE_WORKFLOW_BURST_CREDIT_CAP',),
        ),
        'daily_credit_limit': _read_int_limit(
            'STORE_WORKFLOW_DAILY_CREDIT_LIMIT', DEFAULT_DAILY_CREDIT_LIMIT,
            aliases=('STORE_WORKFLOW_DAILY_CREDIT_CAP',),
        ),
        'monthly_credit_limit': _read_int_limit(
            'STORE_WORKFLOW_MONTHLY_CREDIT_LIMIT', DEFAULT_MONTHLY_CREDIT_LIMIT,
            aliases=('STORE_WORKFLOW_MONTHLY_CREDIT_CAP',),
        ),
    }


def _parse_qty(raw: Any) -> Fraction:
    try:
        qty = Fraction(str(raw or '0').strip())
    except (ValueError, ZeroDivisionError):
        return Fraction(0)
    return qty if qty > 0 else Fraction(0)


def _format_num(value: Fraction) -> int | str:
    return int(value) if value.denominator == 1 else str(float(value))


def _window_bounds(now: datetime) -> dict[str, datetime]:
    local_now = now.astimezone(SHANGHAI_TZ)
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)
    month_reset = (
        month_start.replace(year=month_start.year + 1, month=1)
        if month_start.month == 12
        else month_start.replace(month=month_start.month + 1)
    )
    return {
        'burst_start': now - timedelta(minutes=BURST_WINDOW_MINUTES),
        'day_start': day_start,
        'day_reset': day_start + timedelta(days=1),
        'month_start': month_start,
        'month_reset': month_reset,
    }


def workspace_credit_usage(account: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Aggregate settled CreditEntry + open Reservation(state='reserved') for Store runs."""
    ref = now or timezone.now()
    bounds = _window_bounds(ref)
    earliest = min(bounds['month_start'], bounds['burst_start'])
    burst_settled = daily_settled = monthly_settled = Fraction(0)
    for raw_qty, created_at in CreditEntry.objects.filter(
        batch__account=account, reservation__task_key__startswith='store-run:',
        kind='settle', created_at__gte=earliest,
    ).values_list('quantity', 'created_at'):
        qty = _parse_qty(raw_qty)
        if not qty:
            continue
        if created_at >= bounds['burst_start']:
            burst_settled += qty
        if created_at >= bounds['day_start']:
            daily_settled += qty
        if created_at >= bounds['month_start']:
            monthly_settled += qty

    open_reserved = burst_reserved = Fraction(0)
    for raw_qty, created_at in Reservation.objects.filter(
        account=account, task_key__startswith='store-run:', state='reserved',
    ).values_list('quantity', 'created_at'):
        qty = _parse_qty(raw_qty)
        if not qty:
            continue
        open_reserved += qty
        if created_at >= bounds['burst_start']:
            burst_reserved += qty

    return {
        'burst_used': burst_settled + burst_reserved,
        'daily_used': daily_settled + open_reserved,
        'monthly_used': monthly_settled + open_reserved,
        'bounds': bounds,
    }


def enforce_run_credit_guard(
    *, account: Any, quote: Any, key: Any = None,
    confirm_max_credits: Any = None, now: datetime | None = None, synthetic_demo: bool = False,
) -> None:
    """Block high-credit unconfirmed runs (409) and sliding-window cap breaches (429)."""
    from .store_runs import StoreError

    needed = int(getattr(quote, 'max_credits', 0) or 0)
    if synthetic_demo or needed <= 0:
        return
    if confirm_max_credits is not None and (type(confirm_max_credits) is not int or confirm_max_credits < 0):
        raise StoreError('INPUT_INVALID', 422, 'confirm_max_credits 必须为非负整数。')

    limits = guard_limits()
    confirm_threshold = limits['single_run_confirm_credits']
    if needed > confirm_threshold and (type(confirm_max_credits) is not int or confirm_max_credits != needed):
        raise StoreError(
            'HIGH_CREDIT_CONFIRM_REQUIRED', 409,
            f'本次预计最高消耗 {needed} credits（超过单次确认阈值 {confirm_threshold} credits），请显式传入 confirm_max_credits={needed} 确认后再启动。',
            needed=needed, confirm_threshold=confirm_threshold, required_confirm_max_credits=needed,
        )

    usage = workspace_credit_usage(account, now=now)
    bounds, needed_frac = usage['bounds'], Fraction(needed)
    checks = (
        ('WORKSPACE_BURST_CREDIT_CAP_EXCEEDED', '10m', usage['burst_used'], limits['burst_10m_credit_limit'],
         f'当前工作区近 {BURST_WINDOW_MINUTES} 分钟点数消耗已触及突发保护上限（{limits["burst_10m_credit_limit"]} credits），请稍后再试。',
         {'burst_used': _format_num(usage['burst_used']), 'burst_limit': limits['burst_10m_credit_limit'], 'retry_after': BURST_WINDOW_MINUTES * 60}),
        ('WORKSPACE_DAILY_CREDIT_CAP_EXCEEDED', 'daily', usage['daily_used'], limits['daily_credit_limit'],
         f'当前工作区今日点数消耗已触及单日保护上限（{limits["daily_credit_limit"]} credits），请明日再试或联系管理员调整。',
         {'daily_used': _format_num(usage['daily_used']), 'daily_limit': limits['daily_credit_limit'], 'reset_at': bounds['day_reset'].isoformat()}),
        ('WORKSPACE_MONTHLY_CREDIT_CAP_EXCEEDED', 'monthly', usage['monthly_used'], limits['monthly_credit_limit'],
         f'当前工作区本月点数消耗已触及单月保护上限（{limits["monthly_credit_limit"]} credits），请下月再试或联系管理员调整。',
         {'monthly_used': _format_num(usage['monthly_used']), 'monthly_limit': limits['monthly_credit_limit'], 'reset_at': bounds['month_reset'].isoformat()}),
    )
    for code, window, used, limit, msg, extra in checks:
        if used + needed_frac > limit:
            raise StoreError(code, 429, msg, window=window, needed=needed, used=_format_num(used), limit=limit, **extra)
