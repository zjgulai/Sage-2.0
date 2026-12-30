"""Subscription plan tier gating for data-driven skill packs.

NEVER attach `min_plan_tier`, `required_plan_tier`, or `tier_unlocked` to signed
`AccessPlan` payloads. Tier metadata lives on catalog DTOs and is enforced server-side
with HTTP 403 `SUBSCRIPTION_TIER_REQUIRED`.
"""
from __future__ import annotations

from typing import Any, Iterable
import uuid

from django.http import HttpRequest, JsonResponse

PLAN_TIER_ORDER: dict[str, int] = {
    'free': 0, 'pro': 1, 'pro_plus': 2, 'ultra': 3, 'teams': 3, 'enterprise': 4,
}
# Normalize billing-catalog.json codes (`trial`, `pro`, `pro_plus`, `ultra`, `teams`, `enterprise`).
_PLAN_CODE_ALIASES: dict[str, str] = {
    '': 'free', 'free': 'free', 'trial': 'free', 'pro': 'pro',
    'pro+': 'pro_plus', 'pro_plus': 'pro_plus', 'pro-plus': 'pro_plus',
    'ultra': 'ultra', 'teams': 'teams', 'team': 'teams', 'enterprise': 'enterprise',
}


class SkillTierDeniedError(PermissionError):
    """Raised when an account's active subscription tier is below a skill's `min_plan_tier`."""

    code = 'SUBSCRIPTION_TIER_REQUIRED'
    http_status = 403

    def __init__(
        self, *, slug: str, required_plan_tier: str, current_plan_tier: str, message: str | None = None,
    ) -> None:
        self.slug = slug
        self.required_plan_tier = required_plan_tier
        self.current_plan_tier = current_plan_tier
        self.message = message or f'该能力需要 {required_plan_tier} 及以上订阅层级（当前层级：{current_plan_tier}）。'
        super().__init__(self.message)


def normalize_plan_tier(raw_code: Any) -> str:
    if not isinstance(raw_code, str):
        return 'free'
    key = raw_code.strip().lower().replace(' ', '_').replace('-', '_')
    if ':' in key:
        key = key.split(':', 1)[0].strip()
    for suffix in ('_monthly', '_annual', '_yearly'):
        if key.endswith(suffix):
            key = key[: -len(suffix)]
            break
    if key in _PLAN_CODE_ALIASES:
        return _PLAN_CODE_ALIASES[key]
    return key if key in PLAN_TIER_ORDER else 'free'


def resolve_account_highest_plan_tier(account: Any) -> str:
    if account is None or getattr(account, 'pk', None) is None:
        return 'free'
    from backend.commerce.subscriptions import active_subscription_periods

    best_tier, best_rank = 'free', PLAN_TIER_ORDER['free']
    for period in active_subscription_periods(account):
        snapshot = getattr(period, 'snapshot', None) or {}
        if not isinstance(snapshot, dict):
            continue
        raw_code = snapshot.get('code')
        if not (isinstance(raw_code, str) and raw_code.strip()):
            entitlements = snapshot.get('entitlements')
            raw_code = entitlements.get('tier') if isinstance(entitlements, dict) else None
        tier = normalize_plan_tier(raw_code)
        if PLAN_TIER_ORDER[tier] > best_rank:
            best_tier, best_rank = tier, PLAN_TIER_ORDER[tier]
    return best_tier


def project_skill_tier_metadata(
    reg_entry: dict[str, Any] | None, account: Any, *, resolved_tier: str | None = None,
) -> dict[str, Any]:
    if not isinstance(reg_entry, dict):
        return {}
    raw_min = reg_entry.get('min_plan_tier')
    if not isinstance(raw_min, str) or not raw_min.strip():
        return {}
    req = normalize_plan_tier(raw_min)
    cur = normalize_plan_tier(resolved_tier) if resolved_tier is not None else resolve_account_highest_plan_tier(account)
    return {'required_plan_tier': req, 'tier_unlocked': PLAN_TIER_ORDER[cur] >= PLAN_TIER_ORDER[req]}


def assert_account_skill_tier_allowed(account: Any, entries: Iterable[dict[str, Any]]) -> None:
    tiered: list[tuple[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        raw_min = entry.get('min_plan_tier')
        if not isinstance(raw_min, str) or not raw_min.strip():
            continue
        req = normalize_plan_tier(raw_min)
        if PLAN_TIER_ORDER[req] > PLAN_TIER_ORDER['free']:
            tiered.append((str(entry.get('slug') or ''), req))
    if not tiered:
        return
    cur = resolve_account_highest_plan_tier(account)
    for slug, req in tiered:
        if PLAN_TIER_ORDER[cur] < PLAN_TIER_ORDER[req]:
            raise SkillTierDeniedError(slug=slug, required_plan_tier=req, current_plan_tier=cur)


def enforce_skill_tier_response(
    request: HttpRequest, account: Any, entries: Iterable[dict[str, Any]],
) -> JsonResponse | None:
    try:
        assert_account_skill_tier_allowed(account, entries)
    except SkillTierDeniedError as exc:
        resp = JsonResponse(
            {
                'error': {
                    'code': exc.code, 'message': exc.message, 'slug': exc.slug,
                    'required_plan_tier': exc.required_plan_tier,
                    'current_plan_tier': exc.current_plan_tier,
                },
                'request_id': str(getattr(request, 'request_id', uuid.uuid4())),
            },
            status=exc.http_status,
        )
        resp['Cache-Control'] = 'no-store'
        return resp
    return None
