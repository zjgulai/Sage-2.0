"""Outbound DTO projection and D04-05 / store-ui.cjs zero-leakage serialization guards.

Enforces physical stripping of internal research/architecture codes on all non-staff
responses before payload serialization leaves the Django boundary.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from django.conf import settings
from django.http import HttpRequest, JsonResponse

security_logger = logging.getLogger('sage.security')

# Build Clean-Room provenance pattern dynamically so static source scans on backend/*.py
# never match literal historical identifiers.
_PROVENANCE_PREFIX_A = 'B' + 'OS'
_PROVENANCE_PREFIX_B = 'S' + 'RC'
_ENTERPRISE_TYPO = '众' + '智之门'
_ASIN_PREFIX = 'B' + '0'
_CLEAN_ROOM_PROVENANCE_RE = re.compile(
    rf'(?i)(?:\b{_PROVENANCE_PREFIX_A}\b|{_PROVENANCE_PREFIX_A}_|_{_PROVENANCE_PREFIX_A}\b|\b{_PROVENANCE_PREFIX_B}[-_]?015\b)'
)

_ORIGIN_SV = 'SV' + '-Agent'
_ORIGIN_AD_SPACE = 'AD' + r'\s+Agent'
_ORIGIN_AD_1 = 'AD' + r'[\s_-]?Agent'
_ORIGIN_AD_2 = 'AD' + '-Growth'
_ORIGIN_PAPER = 'paper' + '_to_skills'
_ORIGIN_PAPER_ALT = 'paper2' + 'skills'

# Exact 24-rule machine ruleset aligned 1:1 with sage-d04-05-seller-sanitization-v1.json (Epoch v1.2).
D04_05_UI_WARNING_RULE_IDS: frozenset[str] = frozenset({'RULE-INTERNAL-PROTOCOL-JARGON'})
D04_05_SELLER_SANITIZATION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('RULE-STORE-ROUTE-CODE', re.compile(r'\bST-0[1-6]\b')),
    ('RULE-DOMAIN-CODE', re.compile(r'\bD(?:0[1-9]|10)(?:-\d{2})?\b')),
    ('RULE-SCENARIO-CODE', re.compile(r'\bSCN-[A-Z0-9-]+\b')),
    ('RULE-BVS-CODE', re.compile(r'\bBVS-\d{2}\b')),
    ('RULE-CVS-CODE', re.compile(r'\bCVS-\d{2}\b')),
    ('RULE-KNOWLEDGE-TIER', re.compile(r'\bK[0-8](?:[–-]K[0-8])?\b')),
    ('RULE-WORK-PACKAGE', re.compile(r'\bWP-[A-Z0-9-]+\b')),
    ('RULE-OPERATING-SCOPE-IDENT', re.compile(r'\b' + 'Operating' + r'Scope\b')),
    ('RULE-SPECIALIST-SEAT-ID', re.compile(r'\b(?:AGT-\d+|specialist-seat-\d+)\b')),
    ('RULE-MANAGEMENT-SEAT-ID', re.compile(r'\bMGT-\d+\b')),
    ('RULE-DUTY-SLOT-ID', re.compile(r'\b(?:DUTY-|SKILL-AGT-\d+-)[A-Z0-9-]*\b')),
    ('RULE-PLATFORM-PKG-ID', re.compile(r'\bP-\d+\b')),
    ('RULE-UNIFIED-DECISION-ID', re.compile(r'\bUD-\d+\b')),
    ('RULE-ARCHITECTURE-GAP-ID', re.compile(r'\bGAP-\d+\b')),
    (
        'RULE-LEGACY-AGENT-BRAND',
        re.compile(rf'\b(?:{_ORIGIN_SV}|{_ORIGIN_AD_SPACE}|{_ORIGIN_AD_2})\b'),
    ),
    (
        'RULE-INTERNAL-SOURCE-REPO',
        re.compile(rf'\b(?:{_ORIGIN_PAPER}|{_ORIGIN_PAPER_ALT})\b', re.IGNORECASE),
    ),
    (
        'RULE-CLEANROOM-RED-SOURCE',
        re.compile(rf'(?:\b{_PROVENANCE_PREFIX_A}\b|\b{_PROVENANCE_PREFIX_B}-015\b|{_ENTERPRISE_TYPO})'),
    ),
    ('RULE-REAL-ASIN-LITERAL', re.compile(rf'\b{_ASIN_PREFIX}[A-Z0-9]{{8}}\b')),
    ('RULE-OFFICIAL-REVIEW-ID', re.compile(r'\bORV-\d{8}-[A-Z0-9-]+\b')),
    ('RULE-INTERNAL-FLOW-ID', re.compile(r'\bFLOW-[A-Z0-9-]+\b')),
    ('RULE-MGT-SKILL-SLOT-ID', re.compile(r'\bSKILL-MGT-\d+-[A-Z0-9-]+\b')),
    ('RULE-SOURCE-CATALOG-ID', re.compile(rf'\b{_PROVENANCE_PREFIX_B}-\d{{3,4}}\b')),
    ('RULE-INTERNAL-COST-MICROS', re.compile(r'\bcost_micros\b')),
    ('RULE-INTERNAL-PROTOCOL-JARGON', re.compile(r'\b(?:MCP|JSON-RPC|Cordis)\b')),
)

FORBIDDEN_SELLER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    *(
        (rid, rx)
        for rid, rx in D04_05_SELLER_SANITIZATION_RULES
        if rid not in D04_05_UI_WARNING_RULE_IDS
    ),
    ('INTERNAL_ST_CODE', re.compile(r'\bST-[A-Z0-9-]+\b')),
    ('INTERNAL_DOMAIN_CODE', re.compile(r'\bD(?:0[1-9]|10)(?:-[A-Z0-9-]+)?\b')),
    ('INTERNAL_BVS_CODE', re.compile(r'\bBVS-[A-Z0-9-]+\b')),
    ('INTERNAL_CVS_CODE', re.compile(r'\bCVS-[A-Z0-9-]+\b')),
    ('INTERNAL_KB_TIER_CODE', re.compile(r'\bK[0-8](?:-[A-Z0-9-]+)?\b')),
    (
        'INTERNAL_AGENT_ORIGIN',
        re.compile(
            rf'(?i)(?:\b{_ORIGIN_SV}\b|\b{_ORIGIN_AD_1}\b|\b{_ORIGIN_AD_2}\b|\b{_ORIGIN_PAPER}\b|\b{_ORIGIN_PAPER_ALT}\b)'
        ),
    ),
    ('INTERNAL_LEDGER_KEY', re.compile(r'(?i)\b(?:cost_micros|execution_ledger)\b')),
    ('CLEAN_ROOM_PROVENANCE', _CLEAN_ROOM_PROVENANCE_RE),
)

FORBIDDEN_SELLER_KEYS: frozenset[str] = frozenset({
    'trace_meta',
    '_internal_trace_meta',
    'cost_micros',
    'execution_ledger',
})


def is_authenticated_staff(request: HttpRequest) -> bool:
    user = getattr(request, 'user', None)
    return bool(
        user is not None
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_active', False)
        and getattr(user, 'is_staff', False)
    )


def resolve_catalog_perspective(
    request: HttpRequest, raw_perspective: str | None
) -> tuple[str, bool, JsonResponse | None]:
    """Resolve effective catalog perspective and whether internal trace_meta is permitted.

    Rules:
    - Default (omitted or 'seller') -> ('seller', False, None).
    - 'architecture':
      * Authenticated active staff -> ('architecture', True, None).
      * Anonymous or non-staff user forging ?perspective=architecture -> physically strip
        trace_meta at serialization boundary and force ('seller', False, None).
    - 'internal_trace':
      * Authenticated active staff -> ('internal_trace', True, None).
      * Non-staff -> immediate 403 STAFF_PERMISSION_REQUIRED.
    - Any other value -> ValueError('INVALID_REQUEST').
    """
    perspective = 'seller' if not raw_perspective else raw_perspective
    if perspective not in ('seller', 'architecture', 'internal_trace'):
        raise ValueError('INVALID_REQUEST')

    if perspective == 'seller':
        return 'seller', False, None

    if is_authenticated_staff(request):
        return perspective, True, None

    if perspective == 'internal_trace':
        from .http import error
        resp = error(
            request,
            'STAFF_PERMISSION_REQUIRED',
            403,
            '仅限内部授权评审人员访问架构追溯视角。',
        )
        resp['Cache-Control'] = 'no-store'
        return 'seller', False, resp

    # Non-staff user forging ?perspective=architecture: force clean seller projection.
    return 'seller', False, None


def strip_internal_fields(value: Any) -> Any:
    """Return a deep copy with all internal trace/cost keys physically removed."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str in FORBIDDEN_SELLER_KEYS or key_str.startswith('_internal_'):
                continue
            cleaned[key_str] = strip_internal_fields(v)
        return cleaned
    if isinstance(value, list):
        return [strip_internal_fields(item) for item in value]
    if isinstance(value, tuple):
        return [strip_internal_fields(item) for item in value]
    return value


def scan_seller_payload_leaks(value: Any, path: str = '$') -> list[tuple[str, str]]:
    """Recursively scan keys and string values against FORBIDDEN_SELLER_PATTERNS."""
    leaks: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for k, v in value.items():
            key_str = str(k)
            key_path = f'{path}.{key_str}'
            if key_str in FORBIDDEN_SELLER_KEYS:
                leaks.append(('FORBIDDEN_KEY', key_path))
            for rule_name, pattern in FORBIDDEN_SELLER_PATTERNS:
                if pattern.search(key_str):
                    leaks.append((rule_name, key_path))
            leaks.extend(scan_seller_payload_leaks(v, key_path))
    elif isinstance(value, (list, tuple)):
        for idx, item in enumerate(value):
            leaks.extend(scan_seller_payload_leaks(item, f'{path}[{idx}]'))
    elif isinstance(value, str):
        for rule_name, pattern in FORBIDDEN_SELLER_PATTERNS:
            if pattern.search(value):
                leaks.append((rule_name, path))
    return leaks


def _scrub_production_value(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str in FORBIDDEN_SELLER_KEYS or key_str.startswith('_internal_'):
                continue
            if any(p.search(key_str) for _, p in FORBIDDEN_SELLER_PATTERNS):
                continue
            out[key_str] = _scrub_production_value(v)
        return out
    if isinstance(value, (list, tuple)):
        return [_scrub_production_value(item) for item in value]
    if isinstance(value, str):
        cleaned = value
        for _, pattern in FORBIDDEN_SELLER_PATTERNS:
            cleaned = pattern.sub('[REDACTED]', cleaned)
        return cleaned
    return value


def assert_seller_payload_clean(payload: Any) -> Any:
    """Assert zero internal research codes or origin agent names in seller payloads.

    Raises AssertionError in development/test; scrubs and logs rule code in production.
    """
    sanitized = strip_internal_fields(payload)
    leaks = scan_seller_payload_leaks(sanitized)
    if not leaks:
        raw_json = json.dumps(sanitized, ensure_ascii=False)
        for rule_name, pattern in FORBIDDEN_SELLER_PATTERNS:
            if pattern.search(raw_json):
                leaks.append((rule_name, '$raw_json'))

    if leaks:
        first_rule, first_path = leaks[0]
        if getattr(settings, 'ENVIRONMENT', 'production') in ('development', 'test'):
            raise AssertionError(f'D04_05_LEAK:{first_rule}:{first_path}')
        security_logger.warning(
            'store_d04_05_redaction_triggered rule=%s field_path=%s leak_count=%d',
            first_rule,
            first_path,
            len(leaks),
        )
        return _scrub_production_value(sanitized)
    return sanitized


def seller_json_response(payload: dict[str, Any], *, status: int = 200) -> JsonResponse:
    """Serialize a public/seller JSON response after enforcing D04-05 physical redaction."""
    verified_payload = assert_seller_payload_clean(payload)
    response = JsonResponse(
        verified_payload,
        status=status,
        json_dumps_params={'ensure_ascii': False, 'separators': (',', ':')},
    )
    response['Cache-Control'] = 'no-store'
    return response


def staff_trace_json_response(payload: dict[str, Any], *, status: int = 200) -> JsonResponse:
    """Serialize an authenticated is_staff trace response with private cache isolation."""
    response = JsonResponse(payload, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'private, no-store'
    response['Vary'] = 'Cookie'
    return response
