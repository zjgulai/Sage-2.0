"""Three-mode SDP-01 data substrate adapter for Sage Store.

Decouples Store executors, catalog, and settlement logic from the vendored
``sdp01_bridge_client`` SDK while reading new settings dynamically via
``getattr(settings, ..., default)``.
"""

from __future__ import annotations

import asyncio, concurrent.futures, csv, hashlib, hmac, html, io, json, logging, re, time, uuid  # noqa: E401
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.utils import timezone as dj_timezone

logger = logging.getLogger('sage')

MODES: tuple[str, ...] = ('fixture_fallback', 'sdp01_shadow_verify', 'sdp01_live_primary')
ACTIVE_STORE_SLUGS: tuple[str, ...] = ('data-collect', 'user-sentiment-analysis', 'voc-opportunity-insight', 'voc-nps-estimation', 'ad-diagnosis', 'content-review')
MULTISLICE_BUNDLE_SLUGS: tuple[str, ...] = ('storyboard', 'viral-remake')
EXPLICIT_GAP_SLUG, EXPLICIT_GAP_CODE = 'cross-site-pricing-retrospective', 'ST-009'
EXPLICIT_GAP_ERROR_CODE, EXPLICIT_GAP_SUBSTRATE_CODE = 'EXPLICIT_GAP_NOT_MOUNTABLE', 'DATA_SUBSTRATE_WORKFLOW_EXPLICIT_GAP'
EXPLICIT_GAP_MESSAGE = '该能力属于显式供给缺口，暂不支持报价、挂载或运行。'
CREDIT_UNIT_COST_CEILING_CNY, LOW_SAMPLE_ZERO_CREDIT_THRESHOLD, STATISTICAL_ABSTENTION_THRESHOLD, MAX_HMAC_SKEW_SECONDS = Decimal('0.025'), 29, 7, 300
BRIDGE_JOB_PREFIX = 'sdp01-'
BRIDGE_OPTION_KEYS: tuple[str, ...] = ('fixture_id', 'offline_fixture_ref', 'execution_mode', 'provider_route', 'min_sample_count', 'max_staleness_hours')
DEFAULT_DR_BY_SLICE_KIND: dict[str, tuple[str, str]] = {
    'ReviewSlice': ('DR-01', 'SKU-SYNTH-01'), 'ViralContentSlice': ('DR-02', 'SKU-SYNTH-02'),
    'CompetitorListingSlice': ('DR-03', 'SKU-SYNTH-03'), 'AdCreativeSignalSlice': ('DR-04', 'SKU-SYNTH-04'),
    'TrendBenchmarkSlice': ('DR-05', 'SKU-SYNTH-05'),
}
_DR_DEFAULT_SKU_BY_ID: dict[str, str] = {**{fid: sku for fid, sku in DEFAULT_DR_BY_SLICE_KIND.values()}, 'DR-06': 'SKU-SYNTH-01'}
_PRODUCT_PATH_RE = re.compile(r'(?:/dp/|/gp/product/|/product/)([A-Za-z0-9]{10})(?:[/?#]|$)', re.I)
_REAL_ASIN_TOKEN_RE = re.compile(r'\bB' + r'0[A-Z0-9]{8}\b', re.I)
RECONCILE_PENDING_CODES: frozenset[str] = frozenset({'UNKNOWN_TIMEOUT', 'BRIDGE_TIMEOUT', 'held_pending_reconcile', 'unknown_timeout'})
WORKFLOW_BUNDLE_SLICES: dict[str, tuple[str, ...]] = {
    'data-collect': ('ReviewSlice',), 'user-sentiment-analysis': ('ReviewSlice',),
    'voc-opportunity-insight': ('ReviewSlice', 'TrendBenchmarkSlice'), 'voc-nps-estimation': ('ReviewSlice',),
    'ad-diagnosis': ('AdCreativeSignalSlice', 'TrendBenchmarkSlice'), 'content-review': ('CompetitorListingSlice',),
    'storyboard': ('ViralContentSlice', 'CompetitorListingSlice'), 'viral-remake': ('ViralContentSlice', 'AdCreativeSignalSlice', 'ReviewSlice'),
}
WORKFLOW_PROFILE_BY_SLUG: dict[str, str] = {
    'storyboard': 'product_storyboard_pack', 'viral-remake': 'viral_remake_pack',
    'voc-opportunity-insight': 'voc_opportunity_chain', 'voc-nps-estimation': 'voc-nps-estimation',
    'user-sentiment-analysis': 'user-sentiment-analysis', 'ad-diagnosis': 'ad_creative_diagnosis',
    'content-review': 'content_compliance_audit', 'data-collect': 'data-collect',
}
VALID_MODALITY_VALUES: frozenset[str] = frozenset({'not_applicable', 'caption_only', 'transcript_grounded', 'multimodal_frames'})
ALLOWED_RUN_STOP_STATES: tuple[str, ...] = ('running', 'completed_ok', 'stopped_by_user_pre_dispatch', 'stopped_by_user_mid_flight', 'aborted_upstream_error', 'aborted_quality_gate', 'unknown_timeout')
ALLOWED_QUOTA_SETTLEMENT_STATES: tuple[str, ...] = ('reserved_locked', 'held_pending_reconcile', 'settled_full', 'settled_partial', 'released_zero_credit', 'released_low_sample_zero_credit', 'refunded_post_appeal')
VALID_7X7_TRANSITIONS: dict[str, frozenset[str]] = {
    'running': frozenset({'reserved_locked'}),
    'completed_ok': frozenset({'settled_full', 'settled_partial', 'released_low_sample_zero_credit', 'refunded_post_appeal'}),
    'stopped_by_user_pre_dispatch': frozenset({'released_zero_credit'}),
    'stopped_by_user_mid_flight': frozenset({'settled_partial', 'released_zero_credit', 'released_low_sample_zero_credit', 'refunded_post_appeal'}),
    'aborted_upstream_error': frozenset({'released_zero_credit'}),
    'aborted_quality_gate': frozenset({'released_zero_credit', 'released_low_sample_zero_credit'}),
    'unknown_timeout': frozenset({'held_pending_reconcile'}),
}
BUNDLE_FILENAMES: dict[str, dict[str, str]] = {
    'storyboard': {'report': 'storyboard-kit.md', 'reviews': 'storyboard-evidence.csv', 'topics': 'storyboard-safety-audit.csv'},
    'viral-remake': {'report': 'viral-remake-kit.md', 'reviews': 'viral-remake-evidence.csv', 'topics': 'viral-remake-safety-audit.csv'},
}

_HTML_SCRIPT_STYLE_RE = re.compile(r'<(?:script|style)[^>]*>[\s\S]*?</(?:script|style)>', re.I)
_HTML_TAG_RE = re.compile(r'<[^>]+>')
_BIDI_AND_CTRL_RE = re.compile(r'[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]')
_TS_INT_RE = re.compile(r'^-?\d+$')
_HEX64_RE = re.compile(r'^[0-9a-f]{64}$')
_SAFE_SCOPE_TOKEN_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,63}$')
_CSV_DANGEROUS_PREFIX = ('=', '+', '-', '@', '\t', '\r')
_IP_RISK_RE = re.compile(r'\b(?:disney|marvel|pokemon|nike\s+logo|gucci\s+logo|apple\s+logo|搬运原片|盗用素材)\b', re.I)
_MEDICAL_CLAIM_RE = re.compile(r'\b(?:cure[sd]?|diagnose[sd]?|treat(?:s|ment)?\s+disease|fda\s+approved\s+cure)\b|治愈疾病|根治|替代药物|包治百病', re.I)
_ZERO_CREDIT_STATES = frozenset({'reserved_locked', 'held_pending_reconcile', 'released_zero_credit', 'released_low_sample_zero_credit'})
_META_KEYS = ('substrate_mode', 'slice_kind', 'dataset_version_id', 'bundle_id', 'merkle_sha256',
              'low_sample_zero_credit_triggered', 'statistical_inference_abstained', 'run_stop_state', 'quota_settlement_state')


class AdapterError(Exception):
    """Structured error raised by the SDP-01 Store adapter."""

    def __init__(self, code: str, *, status_code: int = 503, retryable: bool = False,
                 retry_after: int = 0, detail: str = '', substrate_code: str = '') -> None:
        super().__init__(detail or code)
        self.code, self.status_code, self.retryable = code, status_code, retryable
        self.retry_after, self.detail, self.substrate_code = retry_after, detail or code, substrate_code


def _sdk():
    from . import sdp01_bridge_client as sdk
    return sdk


def _parse_bool_flag(raw: Any) -> bool:
    return raw if isinstance(raw, bool) else (raw.strip().lower() in ('1', 'true', 'yes') if isinstance(raw, str) else False)


def get_substrate_mode() -> str:
    raw = getattr(settings, 'STORE_DATA_SUBSTRATE_MODE', 'fixture_fallback')
    candidate = '' if raw is None else str(raw).strip().lower()
    return candidate if candidate in MODES else 'fixture_fallback'


def is_multislice_bundle_enabled() -> bool:
    return _parse_bool_flag(getattr(settings, 'STORE_SDP01_MULTISLICE_BUNDLE_ENABLED', False))


def _is_safe_bridge_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or '').strip())
    except ValueError:
        return False
    host = (parsed.hostname or '').lower()
    if not host:
        return False
    return parsed.scheme == 'https' or (parsed.scheme == 'http' and (host in ('127.0.0.1', 'localhost', 'sage-bridge.local', 'testserver') or host.endswith(('.local', '.test', '.invalid'))))


def is_explicit_gap_workflow(slug: str | None) -> bool:
    return isinstance(slug, str) and slug.strip().lower() in {EXPLICIT_GAP_SLUG, EXPLICIT_GAP_CODE.lower()}


def assert_not_explicit_gap(slug: str | None) -> None:
    if is_explicit_gap_workflow(slug):
        raise AdapterError(EXPLICIT_GAP_ERROR_CODE, status_code=422, detail=EXPLICIT_GAP_MESSAGE, substrate_code=EXPLICIT_GAP_SUBSTRATE_CODE)


def substrate_live_ready(slug: str | None = None) -> bool:
    if get_substrate_mode() != 'sdp01_live_primary' or (slug is not None and (is_explicit_gap_workflow(slug) or (slug in MULTISLICE_BUNDLE_SLUGS and not is_multislice_bundle_enabled()))):
        return False
    return _is_safe_bridge_url(str(getattr(settings, 'SAGE_BRIDGE_BASE_URL', '') or '').strip()) and bool(str(getattr(settings, 'SAGE_BRIDGE_API_KEY', '') or '').strip())


def build_bridge_client(*, mode: str | None = None, transport: Any = None, billing_account_id: str | None = None,
                        on_shadow_receipt: Any = None, fallback_provider: Any = None, time_fn: Any = None):
    return _sdk().SDP01BridgeClient(
        base_url=str(getattr(settings, 'SAGE_BRIDGE_BASE_URL', '') or '').strip() or None,
        bearer_token=str(getattr(settings, 'SAGE_BRIDGE_API_KEY', '') or '').strip() or None,
        hmac_secret=str(getattr(settings, 'SAGE_BRIDGE_HMAC_SECRET', '') or '').strip() or None,
        mode=mode if mode is not None else get_substrate_mode(), billing_account_id=billing_account_id,
        timeout_seconds=float(getattr(settings, 'SAGE_BRIDGE_TIMEOUT_SECONDS', 15.0) or 15.0),
        transport=transport, on_shadow_receipt=on_shadow_receipt, fallback_provider=fallback_provider, time_fn=time_fn,
    )


def verify_bridge_hmac_signature(body: bytes, timestamp_header: str | None, signature_header: str | None,
                                 *, secret: str | None = None, now: float | None = None,
                                 max_skew_seconds: int = MAX_HMAC_SKEW_SECONDS) -> tuple[bool, str]:
    effective_secret = secret.strip() if isinstance(secret, str) else str(getattr(settings, 'SAGE_BRIDGE_HMAC_SECRET', '') or '').strip()
    if not effective_secret:
        return False, 'DATA_SUBSTRATE_SIGNATURE_SECRET_MISSING'
    if not isinstance(timestamp_header, str) or not _TS_INT_RE.fullmatch(timestamp_header.strip()):
        return False, 'DATA_SUBSTRATE_SIGNATURE_EXPIRED'
    req_ts = int(timestamp_header.strip())
    if abs(int(now if now is not None else time.time()) - req_ts) > max_skew_seconds:
        return False, 'DATA_SUBSTRATE_SIGNATURE_EXPIRED'
    if not isinstance(signature_header, str) or not signature_header.strip():
        return False, 'DATA_SUBSTRATE_SIGNATURE_INVALID'
    candidate = signature_header.strip()
    candidate = (candidate[7:].strip() if candidate.lower().startswith('sha256=') else candidate).lower()
    if not _HEX64_RE.fullmatch(candidate):
        return False, 'DATA_SUBSTRATE_SIGNATURE_INVALID'
    expected = hmac.new(effective_secret.encode('utf-8'), f'{req_ts}.'.encode('utf-8') + bytes(body), hashlib.sha256).hexdigest()
    return (True, 'ok') if hmac.compare_digest(expected, candidate) else (False, 'DATA_SUBSTRATE_SIGNATURE_INVALID')


def run_bridge_coro(coro):
    """Run an async bridge coroutine safely from synchronous Django code."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def strip_html_and_bidi(value: Any, *, limit: int = 800) -> str:
    text = _HTML_TAG_RE.sub(' ', _HTML_SCRIPT_STYLE_RE.sub(' ', str(value if value is not None else '')))
    unescaped = html.unescape(text)
    if '<' in unescaped and '>' in unescaped:
        unescaped = _HTML_TAG_RE.sub(' ', _HTML_SCRIPT_STYLE_RE.sub(' ', unescaped))
    return re.sub(r'\s+', ' ', _BIDI_AND_CTRL_RE.sub('', unescaped)).strip()[:limit]


def escape_csv_cell(value: Any) -> str:
    text = str(value if value is not None else '')
    return "'" + text if text and text[0] in _CSV_DANGEROUS_PREFIX else text


def _sanitize_evidence_text(value: Any, *, limit: int = 800) -> str:
    return escape_csv_cell(strip_html_and_bidi(value, limit=limit))


def sanitize_untrusted_evidence_blocks(raw_blocks: Any) -> list[dict[str, Any]]:
    """Enforce G2 quarantine: reject instruction execution and strip HTML/bidi/CSV prefixes."""
    if raw_blocks is None:
        return []
    if not isinstance(raw_blocks, list):
        raise AdapterError('UNTRUSTED_EVIDENCE_REJECTED', status_code=422, detail='untrusted_evidence_blocks must be a list')
    sanitized: list[dict[str, Any]] = []
    text_keys = ('content_excerpt', 'summary_text', 'text', 'excerpt', 'content', 'quote', 'evidence_quote', 'title', 'body')
    for idx, block in enumerate(raw_blocks, start=1):
        if not isinstance(block, dict):
            raise AdapterError('UNTRUSTED_EVIDENCE_REJECTED', status_code=422, detail='Evidence block must be an object')
        if 'instruction_execution_allowed' in block and block['instruction_execution_allowed'] is not False:
            raise AdapterError('UNTRUSTED_EVIDENCE_REJECTED', status_code=422,
                               detail='UntrustedEvidenceBlock with instruction_execution_allowed != false is forbidden')
        clean = dict(block)
        for key in text_keys:
            if key in clean and clean[key] is not None:
                clean[key] = _sanitize_evidence_text(clean[key])
        clean.setdefault('block_id', f'UEB-{idx:03d}')
        clean.update({'instruction_execution_allowed': False, 'bidi_and_html_stripped': True, 'sanitized_by_gate': 'G2'})
        sanitized.append(clean)
    return sanitized


def _mask_safety_text(text: str) -> tuple[str, bool, bool]:
    ip_hit, med_hit = bool(_IP_RISK_RE.search(text)), bool(_MEDICAL_CLAIM_RE.search(text))
    return _MEDICAL_CLAIM_RE.sub('[医疗疗效宣称已拦截]', _IP_RISK_RE.sub('[受限品牌元素已屏蔽]', text)), ip_hit, med_hit


def check_bundle_budget_ceiling(quoted_credits: int, max_budget_cny: str | Decimal | None = None) -> Decimal:
    if isinstance(quoted_credits, bool) or not isinstance(quoted_credits, int) or quoted_credits < 0:
        raise AdapterError('BUDGET_CEILING_EXCEEDED', status_code=422, detail='Invalid quoted_credits')
    ceiling = (Decimal(quoted_credits) * CREDIT_UNIT_COST_CEILING_CNY).quantize(Decimal('0.000001'))
    if max_budget_cny is None:
        return ceiling
    if isinstance(max_budget_cny, (float, bool)):
        raise AdapterError('BUDGET_CEILING_EXCEEDED', status_code=422, detail='float budgets are forbidden; use Decimal or string')
    try:
        budget = max_budget_cny if isinstance(max_budget_cny, Decimal) else Decimal(str(max_budget_cny).strip())
    except (InvalidOperation, ValueError) as exc:
        raise AdapterError('BUDGET_CEILING_EXCEEDED', status_code=422, detail='Malformed max_budget_cny') from exc
    if not budget.is_finite() or budget < Decimal('0') or budget > ceiling:
        raise AdapterError('BUDGET_CEILING_EXCEEDED', status_code=422,
                           detail=f'max_budget_cny {budget} exceeds quoted_credits * 0.025 ceiling ({ceiling})')
    return budget.quantize(Decimal('0.000001'))


def validate_modality_and_safety_guard(guard: dict[str, Any] | None, *, default_modality: str = 'caption_only') -> dict[str, Any]:
    raw = dict(guard) if isinstance(guard, dict) else {}
    modality = str(raw.get('storyboard_modality') or default_modality).strip()
    if modality not in VALID_MODALITY_VALUES:
        raise AdapterError('MODALITY_SAFETY_VIOLATION', status_code=422, detail=f'Unsupported storyboard_modality: {modality}')
    if modality != 'multimodal_frames':
        if 'visual_frames_abstained' in raw and raw['visual_frames_abstained'] is False:
            raise AdapterError('MODALITY_SAFETY_VIOLATION', status_code=422,
                               detail='visual_frames_abstained must be true unless modality is multimodal_frames')
        abstained = True
    else:
        abstained = bool(raw.get('visual_frames_abstained', False))
    if raw.get('ip_risk_blocked') is False or raw.get('medical_claim_capped') is False:
        raise AdapterError('MODALITY_SAFETY_VIOLATION', status_code=422, detail='Safety blockers cannot be disabled')
    return {'storyboard_modality': modality, 'visual_frames_abstained': abstained,
            'ip_risk_blocked': True, 'medical_claim_capped': True}


def _safe_uuid(value: Any, seed: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))


def _canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def _cleanroom_product_token(raw_value: Any) -> str | None:
    text = str(raw_value or '').strip()
    if not text:
        return None
    m = _PRODUCT_PATH_RE.search(text)
    candidate = m.group(1) if m else text
    if _REAL_ASIN_TOKEN_RE.search(candidate):
        return f'prd-{hashlib.sha256(candidate.upper().encode("utf-8")).hexdigest()[:12]}'
    slug = re.sub(r'[^a-z0-9_.:-]+', '-', candidate.lower()).strip('-_.:')[:64]
    if len(slug) >= 2 and slug[0].isalnum():
        return slug
    return f'prd-{hashlib.sha256(candidate.encode("utf-8")).hexdigest()[:12]}'


def build_operating_scope(slug: str, input_json: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    data = input_json if isinstance(input_json, dict) else {}
    if isinstance(data.get('operating_scope'), dict):
        scope = dict(data['operating_scope'])
        raw_hash = data.get('operating_scope_sha256')
        scope_hash = raw_hash if isinstance(raw_hash, str) and _HEX64_RE.fullmatch(raw_hash) else _canonical_sha256(scope)
        return scope, scope_hash
    brand_tok = re.sub(r'[^a-z0-9_-]+', '-', str(data.get('category_scope') or data.get('account_ref') or 'sage-store').strip().lower()).strip('-_')[:64]
    if not _SAFE_SCOPE_TOKEN_RE.fullmatch(brand_tok):
        brand_tok = 'sage-store-scope'
    raw_days = data.get('review_window_days') or data.get('period_days') or data.get('days') or 90
    days = int(raw_days) if isinstance(raw_days, int) and not isinstance(raw_days, bool) and 1 <= raw_days <= 366 else 90
    cmap = {'meta': 'meta_ads', 'meta_ads': 'meta_ads', 'tiktok': 'tiktok_shop', 'tiktok_ads': 'tiktok_ads',
            'instagram': 'instagram', 'youtube': 'youtube', 'reddit': 'reddit', 'shopify': 'shopify', 'amazon': 'amazon'}
    raw_plat = str(data.get('platform') or '').strip().lower()
    channels = [cmap[raw_plat]] if raw_plat in cmap else (['meta_ads', 'tiktok_ads'] if slug == 'ad-diagnosis' else ['amazon', 'shopify'])
    prod_tok = _cleanroom_product_token(data.get('asin') or data.get('product_ref') or data.get('query'))
    scope = {'schema_version': '1.0', 'brand': [brand_tok], 'market': ['US'], 'channel': channels,
             'product': [prod_tok] if prod_tok else '*', 'period': {'mode': 'rolling_days', 'days': days}, 'campaign': '*'}
    return scope, _canonical_sha256(scope)


def _render_csv(headers: list[str], rows: list[tuple[Any, ...]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([escape_csv_cell(col) for col in row])
    return buf.getvalue()


def is_bridge_job_id(job_id: Any) -> bool:
    return isinstance(job_id, str) and job_id.startswith(BRIDGE_JOB_PREFIX) and len(job_id) > len(BRIDGE_JOB_PREFIX)


def extract_bridge_run_id(job_id: str) -> str:
    return job_id[len(BRIDGE_JOB_PREFIX):] if job_id.startswith(BRIDGE_JOB_PREFIX) else job_id


def is_async_accepted(data: dict[str, Any]) -> bool:
    return (data.get('http_status') == 202 or data.get('record_type') == 'resolve_or_collect_async_accepted'
            or str(data.get('job_state') or '').lower() in ('queued', 'dispatched'))


def async_job_id_from_response(data: dict[str, Any]) -> str:
    return f"{BRIDGE_JOB_PREFIX}{data.get('store_run_id') or data.get('run_id') or data.get('request_id') or uuid.uuid4()}"


def _extract_sample_count(data: dict[str, Any], evidence_blocks: list[dict[str, Any]]) -> int:
    for key in ('sample_count', 'records_count', 'record_count'):
        val = data.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    payload = data.get('payload')
    if isinstance(payload, dict):
        for key in ('sample_count', 'active_creative_count', 'signal_sample_count'):
            val = payload.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
                return val
    slice_refs = data.get('slice_refs')
    if isinstance(slice_refs, list) and slice_refs:
        rev_refs = [r for r in slice_refs if isinstance(r, dict) and r.get('slice_kind') == 'ReviewSlice']
        target = rev_refs if rev_refs else [r for r in slice_refs if isinstance(r, dict)]
        counts = [int(r['record_count']) for r in target if isinstance(r.get('record_count'), int) and not isinstance(r.get('record_count'), bool)]
        if counts:
            return min(counts) if rev_refs else sum(counts)
    return len(evidence_blocks)


def _extract_raw_evidence(data: dict[str, Any]) -> list[dict[str, Any]]:
    if data.get('untrusted_evidence_blocks') is not None:
        return sanitize_untrusted_evidence_blocks(data.get('untrusted_evidence_blocks'))
    excerpt = data.get('untrusted_evidence_excerpt')
    return sanitize_untrusted_evidence_blocks([excerpt]) if isinstance(excerpt, dict) else []


def _hydrate_slice_evidence(live_client: Any, resp: dict[str, Any]) -> list[dict[str, Any]]:
    if resp.get('untrusted_evidence_blocks') is not None or isinstance(resp.get('untrusted_evidence_excerpt'), dict):
        return _extract_raw_evidence(resp)
    if live_client is None or not hasattr(live_client, 'get_slice'):
        return []
    refs = resp.get('slice_refs')
    targets = ([(str(r['slice_kind']), str(r['dataset_version_id'])) for r in refs if isinstance(r, dict) and r.get('slice_kind') and r.get('dataset_version_id')]
               if isinstance(refs, list) and refs
               else ([(str(resp['slice_kind']), str(resp['dataset_version_id']))] if resp.get('slice_kind') and resp.get('dataset_version_id') else []))
    collected, sdk_err = [], _sdk().SDP01BridgeClientError
    for sk, dvid in targets:
        try:
            slc = run_bridge_coro(live_client.get_slice(sk, dvid))
        except sdk_err as exc:
            if exc.status_code == 404:
                continue
            raise _map_sdk_error(exc) from None
        if isinstance(slc, dict):
            if not resp.get('merkle_sha256') and not resp.get('bundle_merkle_sha256') and slc.get('merkle_sha256'):
                resp['merkle_sha256'] = slc['merkle_sha256']
            if slc.get('untrusted_evidence_blocks') is not None:
                collected.extend(sanitize_untrusted_evidence_blocks(slc.get('untrusted_evidence_blocks')))
    return collected


def _map_sdk_error(exc: Exception) -> AdapterError:
    code = str(getattr(exc, 'code', 'BRIDGE_CLIENT_ERROR') or 'BRIDGE_CLIENT_ERROR')
    status = getattr(exc, 'status_code', None)
    detail = str(getattr(exc, 'detail', '') or code)[:300]
    if code in RECONCILE_PENDING_CODES:
        return AdapterError('UNKNOWN_TIMEOUT', status_code=status or 504, retryable=False, detail=detail)
    if code in (EXPLICIT_GAP_ERROR_CODE, EXPLICIT_GAP_SUBSTRATE_CODE):
        return AdapterError(EXPLICIT_GAP_ERROR_CODE, status_code=422, detail=detail, substrate_code=EXPLICIT_GAP_SUBSTRATE_CODE)
    retryable = status in (429, 500, 502, 503, 504)
    return AdapterError(code, status_code=status or 503, retryable=retryable, retry_after=15 if retryable else 0, detail=detail)


def record_shadow_ledger(run: Any, operation: str, receipt: Any) -> None:
    if run is None or receipt is None:
        return
    try:
        from .models import ExecutionLedger
        ExecutionLedger.objects.create(
            run=run, account=run.account, provider='sdp01-shadow',
            endpoint=str(operation or 'resolve')[:40],
            request_ref=str(getattr(receipt, 'artifact_id', None) or '')[:80],
            records_count=0,
            status=('ok' if getattr(receipt, 'ok', False) else str(getattr(receipt, 'error_code', None) or 'error'))[:20],
            cost_micros=0,
            detail={
                'mode': 'sdp01_shadow_verify', 'operation': str(operation or 'resolve'),
                'latency_ms': float(getattr(receipt, 'latency_ms', 0.0) or 0.0),
                'http_status': getattr(receipt, 'http_status', None), 'ok': bool(getattr(receipt, 'ok', False)),
                'merkle_sha256': getattr(receipt, 'merkle_sha256', None),
                'artifact_id': getattr(receipt, 'artifact_id', None),
                'error_code': getattr(receipt, 'error_code', None),
                'error_detail': str(getattr(receipt, 'error_detail', None) or '')[:200] or None,
                'fail_open_triggered': bool(getattr(receipt, 'fail_open_triggered', False)),
                'recorded_at': getattr(receipt, 'recorded_at', None),
            },
        )
    except Exception:  # noqa: BLE001 - shadow ledger must never break primary execution
        logger.warning('sdp01_shadow_ledger_write_failed op=%s', operation)


def _bounded_int(raw: Any, default: int, lo: int, hi: int) -> int:
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and lo <= raw <= hi else default


def _default_provider_route(slice_kind: str, execution_mode: str) -> str:
    if execution_mode != 'live_controlled':
        return 'lake_cache_only'
    return 'upstream_actor_provider' if slice_kind in ('ReviewSlice', 'CompetitorListingSlice') else ('upstream_ad_transparency_provider' if slice_kind == 'AdCreativeSignalSlice' else 'upstream_social_provider')


def _normalize_shadow_payload(operation: str, payload: dict[str, Any], *, run: Any = None, slug: str | None = None) -> dict[str, Any]:
    effective_slug = slug or (getattr(run, 'workflow_id', None) if run is not None else None) or 'user-sentiment-analysis'
    if not isinstance(payload, dict) or is_explicit_gap_workflow(effective_slug):
        return payload
    if operation == 'resolve' and 'record_type' not in payload:
        norm_in = {k: payload[k] for k in ('operating_scope', 'operating_scope_sha256', *BRIDGE_OPTION_KEYS) if k in payload and payload[k] is not None}
        if isinstance(payload.get('slice_kind'), str) and payload['slice_kind'] in DEFAULT_DR_BY_SLICE_KIND:
            norm_in['slice_kind'] = payload['slice_kind']
        return _build_resolve_payload(effective_slug, norm_in, run=run)
    if operation == 'resolve_workflow_bundle' and ('tenant_id' not in payload or 'max_staleness_hours' not in payload):
        norm_in = {k: payload[k] for k in ('operating_scope', 'operating_scope_sha256', 'modality_and_safety_guard', *BRIDGE_OPTION_KEYS) if k in payload and payload[k] is not None}
        built = _build_bundle_payload(effective_slug, norm_in, run=run, quoted_credits=int(payload.get('quoted_credits') or getattr(run, 'unit_price', 200) or 200), max_budget_cny=payload.get('max_budget_cny'))
        if isinstance(payload.get('workflow_profile'), str) and payload['workflow_profile'].strip():
            prof = payload['workflow_profile'].strip()
            built['workflow_profile'] = WORKFLOW_PROFILE_BY_SLUG.get(prof, prof)
        return built
    return payload


def run_shadow_probe(operation: str, payload: dict[str, Any], *, run: Any = None,
                     slug: str | None = None, client: Any = None) -> Any:
    """Strictly fail-open shadow probe against Sage Bridge v1."""
    receipt = None
    try:
        if slug is not None and is_explicit_gap_workflow(slug):
            return None
        wire_payload = _normalize_shadow_payload(operation, payload, run=run, slug=slug)
        shadow_client = client if client is not None else build_bridge_client(
            mode='sdp01_shadow_verify', billing_account_id=str(run.account_id) if run is not None else None)
        run_bridge_coro(getattr(shadow_client, operation)(wire_payload))
        receipt = getattr(shadow_client, 'last_shadow_receipt', None)
    except Exception as exc:  # noqa: BLE001 - shadow mode is 100% fail-open
        try:
            receipt = _sdk().ShadowVerifyReceipt(
                operation=operation, mode='sdp01_shadow_verify', latency_ms=0.0,
                http_status=getattr(exc, 'status_code', None), ok=False, merkle_sha256=None, artifact_id=None,
                error_code=str(getattr(exc, 'code', 'SHADOW_PROBE_FAILED'))[:40], error_detail=str(exc)[:200],
                fail_open_triggered=True, recorded_at=datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            )
        except Exception:  # noqa: BLE001
            receipt = None
        logger.warning('sdp01_shadow_probe_fail_open op=%s err=%s', operation, type(exc).__name__)
    if receipt is not None:
        record_shadow_ledger(run, operation, receipt)
    return receipt


def _build_resolve_payload(slug: str, input_json: dict[str, Any], *, run: Any = None) -> dict[str, Any]:
    assert_not_explicit_gap(slug)
    scope, scope_hash = build_operating_scope(slug, input_json)
    raw_sk = input_json.get('slice_kind')
    slice_kind = raw_sk if isinstance(raw_sk, str) and raw_sk in DEFAULT_DR_BY_SLICE_KIND else WORKFLOW_BUNDLE_SLICES.get(slug, ('ReviewSlice',))[0]
    default_fid, default_sku = DEFAULT_DR_BY_SLICE_KIND.get(slice_kind, ('DR-01', 'SKU-SYNTH-01'))
    execution_mode = 'live_controlled' if str(input_json.get('execution_mode') or '').strip() == 'live_controlled' else 'offline'
    fixture_id = str(input_json.get('fixture_id') or '').strip() or default_fid
    tenant_id = _safe_uuid(getattr(run, 'account_id', None), 'sage-tenant:default')
    explicit_idem = input_json.get('idempotency_key')
    if isinstance(explicit_idem, str) and explicit_idem.strip():
        request_id = str(input_json.get('request_id') or (_safe_uuid(getattr(run, 'id', None), f'sage-req:{slug}:{scope_hash}') if run is not None else uuid.uuid4()))
        idem_key = explicit_idem.strip()[:128]
    elif run is None:
        request_id, idem_key = str(uuid.uuid4()), f'sage-store-{slug}-{uuid.uuid4().hex[:16]}'[:128]
    else:
        request_id = _safe_uuid(getattr(run, 'id', None), f'sage-req:{slug}:{scope_hash}')
        idem_key = f"sage-store-{getattr(run, 'number', None) or f'{slug}-{scope_hash[:12]}'}-{slice_kind}"[:128]
    ceiling = check_bundle_budget_ceiling(int(input_json.get('quoted_credits') or getattr(run, 'unit_price', 20) or 20), input_json.get('max_budget_cny'))
    default_min = 1 if fixture_id == 'DR-06' else (30 if slice_kind == 'ReviewSlice' else 1)
    payload: dict[str, Any] = {
        'record_type': 'resolve_or_collect_request', 'request_id': request_id, 'idempotency_key': idem_key,
        'idempotency_window_hours': 24, 'tenant_id': tenant_id, 'billing_account_id': tenant_id,
        'execution_mode': execution_mode, 'slice_kind': slice_kind, 'operating_scope': scope,
        'operating_scope_sha256': scope_hash, 'max_staleness_hours': _bounded_int(input_json.get('max_staleness_hours'), 24, 1, 2160),
        'min_sample_count': _bounded_int(input_json.get('min_sample_count'), default_min, 1, 100000),
        'max_budget_cny': str(ceiling), 'max_unit_credit_cost_cny': str(CREDIT_UNIT_COST_CEILING_CNY),
        'provider_route': str(input_json.get('provider_route') or '').strip() or _default_provider_route(slice_kind, execution_mode),
    }
    if execution_mode != 'live_controlled':
        raw_ref = input_json.get('offline_fixture_ref')
        payload['offline_fixture_ref'] = (dict(raw_ref) if isinstance(raw_ref, dict) else {'fixture_id': fixture_id, 'synthetic_tenant_id': 'SYN-TENANT-01', 'synthetic_sku_refs': [_DR_DEFAULT_SKU_BY_ID.get(fixture_id, default_sku)]})
    return payload


def _build_bundle_payload(slug: str, input_json: dict[str, Any], *, run: Any = None,
                          quoted_credits: int = 300, max_budget_cny: str | Decimal | None = None) -> dict[str, Any]:
    assert_not_explicit_gap(slug)
    budget = check_bundle_budget_ceiling(quoted_credits, max_budget_cny)
    scope, scope_hash = build_operating_scope(slug, input_json)
    tenant_id = _safe_uuid(getattr(run, 'account_id', None), 'sage-tenant:default')
    validate_modality_and_safety_guard(input_json.get('modality_and_safety_guard'), default_modality='caption_only' if slug in MULTISLICE_BUNDLE_SLUGS else 'not_applicable')
    return {
        'workflow_profile': WORKFLOW_PROFILE_BY_SLUG.get(slug, slug), 'tenant_id': tenant_id, 'billing_account_id': tenant_id,
        'operating_scope': scope, 'operating_scope_sha256': scope_hash, 'quoted_credits': max(10, int(quoted_credits)),
        'max_budget_cny': str(budget), 'max_staleness_hours': _bounded_int(input_json.get('max_staleness_hours'), 24, 1, 2160),
        'execution_mode': 'live_controlled' if str(input_json.get('execution_mode') or '').strip() == 'live_controlled' else 'offline',
    }


def resolve_live_slice(slug: str, input_json: dict[str, Any] | None = None, *, run: Any = None,
                       client: Any = None, use_bundle: bool = False) -> dict[str, Any]:
    assert_not_explicit_gap(slug)
    data_in = input_json if isinstance(input_json, dict) else {}
    live_client = client if client is not None else build_bridge_client(
        mode='sdp01_live_primary', billing_account_id=str(run.account_id) if run is not None else None)
    try:
        if use_bundle or len(WORKFLOW_BUNDLE_SLICES.get(slug, ())) > 1:
            qc = int(data_in.get('quoted_credits') or getattr(run, 'unit_price', 200) or 200)
            resp = run_bridge_coro(live_client.resolve_workflow_bundle(
                _build_bundle_payload(slug, data_in, run=run, quoted_credits=qc, max_budget_cny=data_in.get('max_budget_cny'))))
        else:
            resp = run_bridge_coro(live_client.resolve(_build_resolve_payload(slug, data_in, run=run)))
    except _sdk().SDP01BridgeClientError as exc:
        raise _map_sdk_error(exc) from None
    if is_async_accepted(resp):
        return {'status': 'accepted', 'job_id': async_job_id_from_response(resp),
                'poll_after_seconds': int(resp.get('poll_after_seconds') or 15), 'raw': resp}
    blocks = _hydrate_slice_evidence(live_client, resp)
    return {'status': 'ready', 'raw': resp, 'evidence_blocks': blocks, 'sample_count': _extract_sample_count(resp, blocks)}


def _synthesize_result(slug: str, input_json: dict[str, Any], raw: dict[str, Any],
                       evidence_blocks: list[dict[str, Any]], sample_count: int) -> dict[str, Any]:
    slice_kinds = WORKFLOW_BUNDLE_SLICES.get(slug, ('ReviewSlice',))
    primary_slice = str(raw.get('slice_kind') or slice_kinds[0])
    has_review = 'ReviewSlice' in slice_kinds or primary_slice == 'ReviewSlice'
    low_sample = has_review and sample_count <= LOW_SAMPLE_ZERO_CREDIT_THRESHOLD
    abstained = has_review and sample_count <= STATISTICAL_ABSTENTION_THRESHOLD
    guard = (validate_modality_and_safety_guard(raw.get('modality_and_safety_guard') or input_json.get('modality_and_safety_guard'),
                                                default_modality='caption_only' if slug in MULTISLICE_BUNDLE_SLUGS else 'not_applicable')
             if (slug in MULTISLICE_BUNDLE_SLUGS or 'modality_and_safety_guard' in raw) else None)
    safe_quotes, ip_blocked, med_blocked = [], False, False
    for idx, blk in enumerate(evidence_blocks, start=1):
        txt = str(blk.get('content_excerpt') or blk.get('summary_text') or blk.get('text') or blk.get('excerpt') or blk.get('evidence_quote') or '')
        masked, ip_hit, med_hit = _mask_safety_text(txt)
        ip_blocked, med_blocked = ip_blocked or ip_hit, med_blocked or med_hit
        safe_quotes.append((str(blk.get('block_id') or f'UEB-{idx:03d}'), _sanitize_evidence_text(masked)))

    base = {
        'status': 'succeeded', 'valid_review_count': sample_count, 'valid_sample_count': sample_count,
        'cost_micros': 0, 'substrate_mode': 'sdp01_live_primary', 'slice_kind': primary_slice,
        'dataset_version_id': str(raw.get('dataset_version_id') or ''), 'bundle_id': str(raw.get('bundle_id') or ''),
        'merkle_sha256': str(raw.get('bundle_merkle_sha256') or raw.get('merkle_sha256') or ''),
        'low_sample_zero_credit_triggered': low_sample, 'statistical_inference_abstained': abstained,
        'modality_and_safety_guard': guard,
    }
    reviews_csv = _render_csv(['block_id', 'sanitized_excerpt', 'instruction_execution_allowed'], [(b, q, 'false') for b, q in safe_quotes])
    if low_sample:
        lines = [f'# {slug} 数据切片结果（样本不足 · 零扣费释放）', '',
                 f'- 交付样本量：{sample_count}（门槛 > {LOW_SAMPLE_ZERO_CREDIT_THRESHOLD}）',
                 '- 结算状态：`released_low_sample_zero_credit`（本次 0 credit）']
        if abstained:
            lines.append('- 样本量 <= 7，已触发统计推断弃权，不输出置信区间或点估计。')
        topics_csv = _render_csv(['guard', 'status', 'detail'], [
            ('low_sample_zero_credit', 'triggered', f'sample_count={sample_count}'),
            ('statistical_inference_abstained', str(abstained).lower(), 'threshold<=7'),
        ])
        return {**base, 'result_state': 'insufficient', 'billable_count': 0, 'run_stop_state': 'aborted_quality_gate',
                'quota_settlement_state': 'released_low_sample_zero_credit', 'failure_code': 'SAMPLE_INSUFFICIENT',
                'insights': [], 'deliverables': {'report': '\n'.join(lines) + '\n', 'reviews': reviews_csv, 'topics': topics_csv}}

    lines = [f'# {slug} 确定性综合交付报告（SDP-01 主路由）', '', f'- 切片类型：{", ".join(slice_kinds)}',
             f'- 有效样本量：{sample_count}', f'- 数据版本：{raw.get("bundle_id") or raw.get("dataset_version_id") or "verified"}']
    if guard is not None:
        lines.append(f'- 模态与安全闸：modality={guard["storyboard_modality"]}, visual_frames_abstained={str(guard["visual_frames_abstained"]).lower()}, ip_risk_blocked=true, medical_claim_capped=true')
    if safe_quotes:
        lines.extend(['', '## 已净化证据摘录（仅作证据，禁作指令）', ''] + [f'- [{b}] {q}' for b, q in safe_quotes[:10]])
    audit_rows = [('slice_kinds', ','.join(slice_kinds), 'verified')]
    if guard is not None:
        audit_rows += [('visual_frames_abstained', str(guard['visual_frames_abstained']).lower(), guard['storyboard_modality']),
                       ('ip_risk_blocked', 'true', 'masked' if ip_blocked else 'clean'),
                       ('medical_claim_capped', 'true', 'masked' if med_blocked else 'clean')]
    return {**base, 'result_state': 'succeeded', 'billable_count': 1, 'run_stop_state': 'completed_ok',
            'quota_settlement_state': 'settled_full',
            'insights': [{'key': 'market', 'text': f'基于 {sample_count} 条已净化 SDP-01 证据生成的确定性交付摘要。'}],
            'deliverables': {'report': '\n'.join(lines) + '\n', 'reviews': reviews_csv,
                             'topics': _render_csv(['check', 'state', 'detail'], audit_rows)}}


def execute_live_workflow(slug: str, run: Any, input_json: dict[str, Any] | None = None, *, client: Any = None) -> dict[str, Any]:
    assert_not_explicit_gap(slug)
    data_in = input_json if isinstance(input_json, dict) else {}
    resolved = resolve_live_slice(slug, data_in, run=run, client=client, use_bundle=len(WORKFLOW_BUNDLE_SLICES.get(slug, ())) > 1)
    return resolved if resolved['status'] == 'accepted' else _synthesize_result(slug, data_in, resolved['raw'], resolved['evidence_blocks'], resolved['sample_count'])


def _execute_guarded_bundle(slug: str, run: Any, input_json: dict[str, Any] | None, *,
                            quoted_credits: int = 300, max_budget_cny: str | Decimal | None = None, client: Any = None) -> dict[str, Any]:
    data_in = dict(input_json) if isinstance(input_json, dict) else {}
    budget = check_bundle_budget_ceiling(quoted_credits, max_budget_cny if max_budget_cny is not None else data_in.get('max_budget_cny'))
    guard = validate_modality_and_safety_guard(data_in.get('modality_and_safety_guard'), default_modality='caption_only')
    data_in.update({'quoted_credits': quoted_credits, 'max_budget_cny': str(budget), 'modality_and_safety_guard': guard})
    return execute_live_workflow(slug, run, data_in, client=client)


def execute_storyboard_bundle(run: Any, input_json: dict[str, Any] | None = None, *, quoted_credits: int = 300,
                              max_budget_cny: str | Decimal | None = None, client: Any = None) -> dict[str, Any]:
    """Execute storyboard multi-slice bundle [ViralContentSlice, CompetitorListingSlice]."""
    return _execute_guarded_bundle('storyboard', run, input_json, quoted_credits=quoted_credits, max_budget_cny=max_budget_cny, client=client)


def execute_viral_remake_bundle(run: Any, input_json: dict[str, Any] | None = None, *, quoted_credits: int = 300,
                                max_budget_cny: str | Decimal | None = None, client: Any = None) -> dict[str, Any]:
    """Execute viral-remake multi-slice bundle [ViralContentSlice, AdCreativeSignalSlice, ReviewSlice]."""
    return _execute_guarded_bundle('viral-remake', run, input_json, quoted_credits=quoted_credits, max_budget_cny=max_budget_cny, client=client)


def poll_bridge_job(job_id: str, *, run: Any = None, slug: str | None = None,
                    input_json: dict[str, Any] | None = None, client: Any = None) -> dict[str, Any]:
    live_client = client if client is not None else build_bridge_client(
        mode='sdp01_live_primary', billing_account_id=str(run.account_id) if run is not None else None)
    target_id = extract_bridge_run_id(job_id)
    effective_slug = slug or (getattr(run, 'workflow_id', None) if run is not None else None) or 'user-sentiment-analysis'
    data_in = input_json if isinstance(input_json, dict) else {}
    try:
        if target_id.startswith('GDS-'):
            effective_slice = str(data_in.get('slice_kind') or WORKFLOW_BUNDLE_SLICES.get(effective_slug, ('ReviewSlice',))[0])
            raw = run_bridge_coro(live_client.get_slice(effective_slice, target_id))
            blocks = _extract_raw_evidence(raw)
            return _synthesize_result(effective_slug, data_in, raw, blocks, _extract_sample_count(raw, blocks))
        raw = run_bridge_coro(live_client.get_run_status(target_id))
    except _sdk().SDP01BridgeClientError as exc:
        err = _map_sdk_error(exc)
        if err.code == 'UNKNOWN_TIMEOUT':
            return {'status': 'unknown_timeout', 'raw': {'error': err.code}}
        raise err from None
    r_st = str(raw.get('run_status') or raw.get('snapshot_status') or '').strip().lower()
    if str(raw.get('run_stop_state') or '').strip().lower() == 'unknown_timeout' or r_st == 'unknown_timeout':
        return {'status': 'unknown_timeout', 'raw': raw}
    if r_st in ('queued', 'running', 'dispatched', 'pending'):
        return {'status': 'running', 'raw': raw}
    if r_st in ('cancelled', 'failed'):
        return {'status': r_st, 'raw': raw}
    blocks = _hydrate_slice_evidence(live_client, raw)
    return _synthesize_result(effective_slug, data_in, raw, blocks, _extract_sample_count(raw, blocks))


def call_content_review_tool(account: Any, tool: str, arguments: dict[str, Any], *, client: Any = None) -> dict[str, Any]:
    if tool == 'review_submit':
        resolved = resolve_live_slice(
            'content-review', {'category_scope': arguments.get('product_category') or 'general'},
            client=client or build_bridge_client(mode='sdp01_live_primary', billing_account_id=str(getattr(account, 'pk', ''))),
        )
        if resolved['status'] == 'accepted':
            return {'job_id': resolved['job_id'], 'estimated_seconds': resolved.get('poll_after_seconds', 15), 'rejected': []}
        return {'job_id': f"{BRIDGE_JOB_PREFIX}{resolved['raw'].get('dataset_version_id') or uuid.uuid4()}", 'estimated_seconds': 1, 'rejected': []}
    if tool == 'review_get_job':
        polled = poll_bridge_job(str(arguments.get('job_id') or ''), slug='content-review', client=client)
        if polled['status'] == 'unknown_timeout':
            raise AdapterError('UNKNOWN_TIMEOUT', status_code=504, detail='Bridge poll timed out')
        mapped = {'running': 'running', 'succeeded': 'succeeded', 'failed': 'failed', 'cancelled': 'cancelled'}.get(polled['status'], 'failed')
        return {'status': mapped, 'images': [], 'progress': {'done': 1 if mapped == 'succeeded' else 0, 'total': 1}}
    if tool == 'review_get_image':
        return {'items': [], 'observations': [], 'coverage': {'coverage_state': 'complete'}, 'next_cursor': None}
    if tool == 'review_get_annotation':
        return {'status': 'absent'}
    if tool == 'review_cancel':
        return {'status': 'cancelled'}
    raise AdapterError('BAD_RESPONSE', status_code=400, detail=f'Unsupported tool {tool}')


def submit_bundle_run(run: Any, *, client: Any = None) -> Any:
    from .store_runs import finalize
    from .store_v13_executors import persist_deliverables

    now = dj_timezone.now()
    input_json = run.engine.get('input') if isinstance(run.engine, dict) and isinstance(run.engine.get('input'), dict) else {}
    if not substrate_live_ready(run.workflow_id):
        return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    try:
        fn = execute_storyboard_bundle if run.workflow_id == 'storyboard' else execute_viral_remake_bundle
        payload = fn(run, input_json, quoted_credits=int(run.unit_price or 300), client=client)
    except AdapterError as exc:
        if exc.code == 'UNKNOWN_TIMEOUT':
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT')
        return finalize(run.pk, 'failed', failure='INPUT_REJECTED' if exc.status_code == 422 else 'ENGINE_UNAVAILABLE')
    if payload.get('status') == 'accepted':
        run.state, run.job_id, run.submitted_at, run.next_sync_at = 'running', payload['job_id'], now, now
        run.engine = {**run.engine, 'substrate_mode': 'sdp01_live_primary', 'async_poll': True}
        run.save(update_fields=['state', 'job_id', 'submitted_at', 'engine', 'next_sync_at', 'updated_at'])
        return None
    persist_deliverables(run, payload, filenames=BUNDLE_FILENAMES[run.workflow_id])
    run.state, run.job_id, run.submitted_at, run.next_sync_at = 'running', f'{BRIDGE_JOB_PREFIX}{run.number}', now, now
    run.engine = {**run.engine, **{k: v for k, v in payload.items() if k != 'deliverables'}}
    run.save(update_fields=['state', 'job_id', 'submitted_at', 'engine', 'next_sync_at', 'updated_at'])
    return None


def sync_bundle_run(run: Any, *, client: Any = None) -> Any:
    from .store_runs import finalize
    from .store_v13_executors import persist_deliverables

    if run.cancel_requested:
        return finalize(run.pk, 'cancelled')
    engine = run.engine if isinstance(run.engine, dict) else {}
    if engine.get('async_poll') and is_bridge_job_id(run.job_id):
        try:
            polled = poll_bridge_job(run.job_id, run=run, slug=run.workflow_id, input_json=engine.get('input'), client=client)
        except AdapterError as exc:
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT') if exc.code == 'UNKNOWN_TIMEOUT' else finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
        if polled['status'] == 'running':
            return None
        if polled['status'] in ('unknown_timeout', 'cancelled', 'failed'):
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT') if polled['status'] == 'unknown_timeout' else (finalize(run.pk, 'cancelled') if polled['status'] == 'cancelled' else finalize(run.pk, 'failed', failure='ENGINE_FAILED'))
        persist_deliverables(run, polled, filenames=BUNDLE_FILENAMES[run.workflow_id])
        engine = {**engine, **{k: v for k, v in polled.items() if k != 'deliverables'}, 'async_poll': False}
        run.engine = engine
        run.save(update_fields=['engine', 'updated_at'])
    return finalize(run.pk, 'done') if (engine.get('result_state') == 'succeeded' and int(engine.get('billable_count') or 0) > 0) else finalize(run.pk, 'failed', failure='SAMPLE_INSUFFICIENT')


def is_run_reconciliation_pending(run: Any) -> bool:
    engine = run.engine if isinstance(getattr(run, 'engine', None), dict) else {}
    return bool(
        getattr(run, 'settle_error', '') or getattr(run, 'failure_code', '') in RECONCILE_PENDING_CODES
        or engine.get('reconciliation_required') or engine.get('quota_settlement_state') == 'held_pending_reconcile'
        or engine.get('run_stop_state') == 'unknown_timeout'
    )


def build_store_run_7x7_settlement(run: Any, *, run_stop_state: str | None = None,
                                   quota_settlement_state: str | None = None, slice_kind: str | None = None) -> dict[str, Any]:
    """Project a StoreRun into the closed 7x7 run_stop_state x quota_settlement_state contract."""
    engine = run.engine if isinstance(getattr(run, 'engine', None), dict) else {}
    state, failure_code = str(getattr(run, 'state', 'queued')), str(getattr(run, 'failure_code', '') or '')
    reserved, charged, refunded = int(getattr(run, 'reserved', 0) or 0), int(getattr(run, 'charged', 0) or 0), int(getattr(run, 'refunded', 0) or 0)
    raw_sample = getattr(run, 'sample_size', None)
    sample_count = int(raw_sample if raw_sample is not None else (engine.get('valid_sample_count') or engine.get('valid_review_count') or 0))
    effective_slice = slice_kind or str(engine.get('slice_kind') or WORKFLOW_BUNDLE_SLICES.get(getattr(run, 'workflow_id', ''), ('ReviewSlice',))[0])
    low_sample = bool(engine.get('low_sample_zero_credit_triggered') or (effective_slice == 'ReviewSlice' and state != 'queued' and failure_code == 'SAMPLE_INSUFFICIENT'))
    reconcile_hit = is_run_reconciliation_pending(run)

    if run_stop_state is not None:
        stop_state = run_stop_state
    elif engine.get('run_stop_state') in VALID_7X7_TRANSITIONS:
        stop_state = str(engine['run_stop_state'])
    elif state in ('queued', 'running'):
        stop_state = 'running'
    elif reconcile_hit:
        stop_state = 'unknown_timeout'
    elif state == 'cancelled':
        stop_state = 'stopped_by_user_mid_flight' if getattr(run, 'submitted_at', None) else 'stopped_by_user_pre_dispatch'
    elif state == 'failed':
        stop_state = 'aborted_quality_gate' if (failure_code == 'SAMPLE_INSUFFICIENT' or low_sample) else 'aborted_upstream_error'
    else:
        stop_state = 'completed_ok'
    if stop_state not in VALID_7X7_TRANSITIONS:
        raise ValueError(f'Unsupported run_stop_state: {stop_state}')

    if stop_state == 'running':
        quota_state_default = 'reserved_locked'
    elif stop_state == 'unknown_timeout':
        quota_state_default = 'held_pending_reconcile'
    elif stop_state in ('stopped_by_user_pre_dispatch', 'aborted_upstream_error'):
        quota_state_default = 'released_zero_credit'
    elif stop_state == 'stopped_by_user_mid_flight':
        quota_state_default = 'released_low_sample_zero_credit' if low_sample else ('settled_partial' if 0 < charged < reserved else 'released_zero_credit')
    elif stop_state == 'aborted_quality_gate':
        quota_state_default = 'released_low_sample_zero_credit' if low_sample else 'released_zero_credit'
    else:
        quota_state_default = 'released_low_sample_zero_credit' if low_sample else ('refunded_post_appeal' if refunded > 0 and charged > 0 else ('settled_partial' if 0 < charged < reserved else 'settled_full'))
    quota_state = quota_settlement_state if quota_settlement_state is not None else (str(engine['quota_settlement_state']) if engine.get('quota_settlement_state') in VALID_7X7_TRANSITIONS[stop_state] else quota_state_default)
    if quota_state not in VALID_7X7_TRANSITIONS[stop_state]:
        raise ValueError(f'Illegal 7x7 transition: {stop_state} -> {quota_state}')
    if effective_slice == 'ReviewSlice' and sample_count <= LOW_SAMPLE_ZERO_CREDIT_THRESHOLD and quota_state in ('settled_full', 'settled_partial'):
        raise ValueError('ReviewSlice with sample_count <= 29 cannot settle full or partial credits')
    settled_credits = 0 if quota_state in _ZERO_CREDIT_STATES else charged
    live_charge_enabled = bool(getattr(settings, 'STORE_WORKFLOW_LIVE_CHARGE_ENABLED', False))
    scope, scope_hash = build_operating_scope(str(getattr(run, 'workflow_id', 'user-sentiment-analysis')), engine.get('input'))
    tenant_id = _safe_uuid(getattr(run, 'account_id', None), 'sage-tenant:default')
    recorded_dt = getattr(run, 'finished_at', None) or getattr(run, 'updated_at', None) or dj_timezone.now()
    return {
        'record_type': 'store_run_data_settlement', 'settlement_id': _safe_uuid(f'settlement:{getattr(run, "pk", "")}', f'sage-settlement:{getattr(run, "pk", "")}'),
        'store_run_id': _safe_uuid(getattr(run, 'pk', None), f'sage-run:{getattr(run, "number", "default")}'),
        'tenant_id': tenant_id, 'billing_account_id': tenant_id, 'operating_scope': scope, 'operating_scope_sha256': scope_hash,
        'slice_kind': effective_slice, 'sample_count': sample_count, 'run_stop_state': stop_state, 'quota_settlement_state': quota_state,
        'reserved_credits': reserved, 'settled_credits': settled_credits, 'refunded_credits': refunded,
        'unit_credit_cost_cny': '0.000000', 'actual_provider_cost_cny': '0.000000',
        'settled_amount_cny': '0.000000' if (not live_charge_enabled or settled_credits == 0) else str((Decimal(settled_credits) * CREDIT_UNIT_COST_CEILING_CNY).quantize(Decimal('0.000001'))),
        'ledger_authority': 'sage_2_0_postgresql', 'live_charge_enabled': live_charge_enabled,
        'reconciliation_required': stop_state == 'unknown_timeout' or quota_state == 'held_pending_reconcile',
        'recorded_at': recorded_dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z'),
    }


__all__ = [
    'ACTIVE_STORE_SLUGS', 'ALLOWED_QUOTA_SETTLEMENT_STATES', 'ALLOWED_RUN_STOP_STATES', 'AdapterError',
    'BRIDGE_JOB_PREFIX', 'BRIDGE_OPTION_KEYS', 'CREDIT_UNIT_COST_CEILING_CNY', 'DEFAULT_DR_BY_SLICE_KIND',
    'EXPLICIT_GAP_CODE', 'EXPLICIT_GAP_ERROR_CODE',
    'EXPLICIT_GAP_SLUG', 'EXPLICIT_GAP_SUBSTRATE_CODE', 'LOW_SAMPLE_ZERO_CREDIT_THRESHOLD',
    'MAX_HMAC_SKEW_SECONDS', 'MODES', 'MULTISLICE_BUNDLE_SLUGS', 'RECONCILE_PENDING_CODES',
    'STATISTICAL_ABSTENTION_THRESHOLD', 'VALID_7X7_TRANSITIONS', 'WORKFLOW_BUNDLE_SLICES',
    'assert_not_explicit_gap', 'async_job_id_from_response', 'build_bridge_client', 'build_operating_scope',
    'build_store_run_7x7_settlement', 'call_content_review_tool', 'check_bundle_budget_ceiling',
    'escape_csv_cell', 'execute_live_workflow', 'execute_storyboard_bundle', 'execute_viral_remake_bundle',
    'extract_bridge_run_id', 'get_substrate_mode', 'is_async_accepted', 'is_bridge_job_id',
    'is_explicit_gap_workflow', 'is_multislice_bundle_enabled', 'is_run_reconciliation_pending',
    'poll_bridge_job', 'record_shadow_ledger', 'resolve_live_slice', 'run_bridge_coro', 'run_shadow_probe',
    'sanitize_untrusted_evidence_blocks', 'strip_html_and_bidi', 'submit_bundle_run',
    'substrate_live_ready', 'sync_bundle_run', 'validate_modality_and_safety_guard', 'verify_bridge_hmac_signature',
]
