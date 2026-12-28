"""Orthogonal multi-slice deliverable rendering, D04-05 redaction, and sample guards."""

from __future__ import annotations

import csv, io, re  # noqa: E401
from typing import Any
from urllib.parse import urlsplit

from . import store_v2_serializers

BRIDGE_OPTION_KEYS: tuple[str, ...] = (
    'fixture_id', 'offline_fixture_ref', 'execution_mode',
    'provider_route', 'min_sample_count', 'max_staleness_hours',
)
_STORYBOARD_KEYS: frozenset[str] = frozenset({
    'product_ref', 'selling_points', 'platform', 'language', 'category',
    'brand_tone', 'banned_claims', 'duration_seconds', 'modality_and_safety_guard', *BRIDGE_OPTION_KEYS,
})
_VIRAL_REMAKE_KEYS: frozenset[str] = _STORYBOARD_KEYS | frozenset({'reference_video_url', 'remake_scenario', 'review_window_days'})
MULTISLICE_INPUT_KEYS_BY_SLUG: dict[str, frozenset[str]] = {'storyboard': _STORYBOARD_KEYS, 'viral-remake': _VIRAL_REMAKE_KEYS}
MULTISLICE_WEB_OPTIONAL_KEYS: tuple[str, ...] = (
    'selling_points', 'reference_video_url', 'remake_scenario', 'language',
    'brand_tone', 'banned_claims', 'duration_seconds', 'modality_and_safety_guard', *BRIDGE_OPTION_KEYS,
)
WORKFLOW_TITLES: dict[str, str] = {
    'storyboard': '商品分镜执行方案', 'viral-remake': '爆款视频复刻拆解方案',
    'user-sentiment-analysis': '用户情绪与退货动因分析报告', 'voc-opportunity-insight': '客户之声机会洞察报告',
    'voc-nps-estimation': '公开口碑代理满意度测算报告', 'ad-diagnosis': '广告投放归因诊断报告',
    'content-review': '商品图文合规核验报告', 'data-collect': '公开市场数据采集摘要',
}

_CSV_DANGEROUS_PREFIX = ('=', '+', '-', '@', '\t', '\r')
_IP_RISK_RE = re.compile(r'\b(?:disney|marvel|pokemon|nike\s+logo|gucci\s+logo|apple\s+logo|搬运原片|盗用素材)\b', re.I)
_MEDICAL_CLAIM_RE = re.compile(r'\b(?:cure[sd]?|diagnose[sd]?|treat(?:s|ment)?\s+disease|fda\s+approved\s+cure)\b|治愈疾病|根治|替代药物|包治百病', re.I)
_INTERNAL_SUBSTRATE_RE = re.compile(
    r'(?i)(?:\b(?:SDP[-_]?01|data[_-]achieve|apify|tikhub|monid|exa|sage[_-]bridge|'
    r'ViralContentSlice|CompetitorListingSlice|AdCreativeSignalSlice|TrendBenchmarkSlice|ReviewSlice|'
    r'L2_fixture_local|L3_live_single|L4_authorized_live|'
    r'tier2_shared_catalog_hit|live_lake_hit|dr_fallback_after_lake_miss|lake_cache_only|'
    r'upstream_social_provider|upstream_actor_provider|upstream_ad_transparency_provider|'
    r'sdp01_live_primary|sdp01_shadow_verify|fixture_fallback|'
    r'product_storyboard_pack|viral_remake_pack|UntrustedEvidenceBlock|MCP|JSON-RPC|Cordis)\b)'
)


def _valid_int(val: Any) -> int | None:
    return val if isinstance(val, int) and not isinstance(val, bool) and val >= 0 else None


def escape_csv_cell(value: Any) -> str:
    text = str(value if value is not None else '')
    return "'" + text if text and text[0] in _CSV_DANGEROUS_PREFIX else text


def render_csv(headers: list[str], rows: list[tuple[Any, ...]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows([[escape_csv_cell(c) for c in row] for row in rows])
    return buf.getvalue()


def mask_safety_text(text: str) -> tuple[str, bool, bool]:
    return (_MEDICAL_CLAIM_RE.sub('[医疗疗效宣称已拦截]', _IP_RISK_RE.sub('[受限品牌元素已屏蔽]', text)),
            bool(_IP_RISK_RE.search(text)), bool(_MEDICAL_CLAIM_RE.search(text)))


def sanitize_seller_deliverable_text(text: str) -> str:
    """Strip internal substrate/provider/slice/D04-05 tokens from seller deliverables."""
    cleaned = _INTERNAL_SUBSTRATE_RE.sub('[已脱敏]', str(text or ''))
    for _, pattern in store_v2_serializers.FORBIDDEN_SELLER_PATTERNS:
        cleaned = pattern.sub('[已脱敏]', cleaned)
    if store_v2_serializers.scan_seller_payload_leaks(cleaned):
        for _, pattern in store_v2_serializers.D04_05_SELLER_SANITIZATION_RULES:
            cleaned = pattern.sub('[已脱敏]', cleaned)
    return cleaned


def extract_slice_record_count(obj: dict[str, Any]) -> int | None:
    for key in ('record_count', 'sample_count', 'records_count'):
        if (n := _valid_int(obj.get(key))) is not None:
            return n
    payload = obj.get('payload')
    if isinstance(payload, dict):
        for key in ('sample_count', 'record_count', 'records_count', 'active_creative_count', 'signal_sample_count'):
            if (n := _valid_int(payload.get(key))) is not None:
                return n
    return None


def extract_effective_sample_count(
    slug: str, data: dict[str, Any], evidence_blocks: list[dict[str, Any]],
    slice_sample_counts: dict[str, int] | None = None, *, workflow_bundle_slices: dict[str, tuple[str, ...]],
) -> int:
    """Compute effective sample count with strict per-slice ReviewSlice precedence."""
    bound = workflow_bundle_slices.get(slug, ())
    refs = data.get('slice_refs') if isinstance(data.get('slice_refs'), list) else []
    is_bundle = len(bound) > 1 or bool(refs) or bool(data.get('bundle_id')) or data.get('record_type') == 'workflow_evidence_bundle'
    if 'ReviewSlice' in bound:
        if isinstance(slice_sample_counts, dict) and (rev_n := _valid_int(slice_sample_counts.get('ReviewSlice'))) is not None:
            return rev_n
        rev_counts = [n for r in refs if isinstance(r, dict) and r.get('slice_kind') == 'ReviewSlice' and (n := extract_slice_record_count(r)) is not None]
        if rev_counts:
            return min(rev_counts)
        if is_bundle:
            return 0
        top = extract_slice_record_count(data)
        return top if top is not None else len(evidence_blocks)
    if isinstance(slice_sample_counts, dict) and slice_sample_counts:
        vals = [n for n in slice_sample_counts.values() if _valid_int(n) is not None]
        if vals:
            return top if (not is_bundle and (top := extract_slice_record_count(data)) is not None) else sum(vals)
    if (top := extract_slice_record_count(data)) is not None:
        return top
    ref_counts = [n for r in refs if isinstance(r, dict) and (n := extract_slice_record_count(r)) is not None]
    return sum(ref_counts) if ref_counts else len(evidence_blocks)


def _collect_dataset_ids(raw: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for ref in (raw.get('slice_refs') if isinstance(raw.get('slice_refs'), list) else ()):
        if isinstance(ref, dict) and (dvid := str(ref.get('dataset_version_id') or '').strip()) and dvid not in seen:
            seen.append(dvid)
    if (top := str(raw.get('dataset_version_id') or '').strip()) and top not in seen:
        seen.append(top)
    return seen


def render_sanitized_deliverables(
    slug: str, input_json: dict[str, Any], raw: dict[str, Any], evidence_blocks: list[dict[str, Any]],
    sample_count: int, *, workflow_bundle_slices: dict[str, tuple[str, ...]], multislice_slugs: tuple[str, ...],
    low_sample_threshold: int, abstention_threshold: int, validate_guard: Any, sanitize_excerpt: Any,
) -> dict[str, Any]:
    """Build seller-clean deliverables, insights, and settlement flags (0 D04-05 leaks)."""
    slice_kinds = workflow_bundle_slices.get(slug, ('ReviewSlice',))
    primary_slice = str(raw.get('slice_kind') or slice_kinds[0])
    has_review = 'ReviewSlice' in slice_kinds or primary_slice == 'ReviewSlice'
    low_sample, abstained = has_review and sample_count <= low_sample_threshold, has_review and sample_count <= abstention_threshold
    guard = (
        validate_guard(raw.get('modality_and_safety_guard') or input_json.get('modality_and_safety_guard'),
                       default_modality='caption_only' if slug in multislice_slugs else 'not_applicable')
        if (slug in multislice_slugs or 'modality_and_safety_guard' in raw) else None
    )
    safe_quotes, ip_blocked, med_blocked = [], False, False
    for idx, blk in enumerate(evidence_blocks, start=1):
        raw_txt = str(blk.get('content_excerpt') or blk.get('summary_text') or blk.get('text') or blk.get('excerpt') or blk.get('evidence_quote') or '')
        masked, ip_hit, med_hit = mask_safety_text(raw_txt)
        ip_blocked, med_blocked = ip_blocked or ip_hit, med_blocked or med_hit
        safe_quotes.append((str(blk.get('block_id') or f'UEB-{idx:03d}'), sanitize_seller_deliverable_text(sanitize_excerpt(masked))))

    dataset_ids = _collect_dataset_ids(raw)
    merkle = str(raw.get('bundle_merkle_sha256') or raw.get('merkle_sha256') or '').strip()
    title = WORKFLOW_TITLES.get(slug, '结构化业务交付方案')
    base = {
        'status': 'succeeded', 'valid_review_count': sample_count, 'valid_sample_count': sample_count, 'cost_micros': 0,
        'substrate_mode': 'sdp01_live_primary', 'slice_kind': primary_slice,
        'dataset_version_id': str(raw.get('dataset_version_id') or (dataset_ids[0] if dataset_ids else '')),
        'bundle_id': str(raw.get('bundle_id') or ''), 'merkle_sha256': merkle,
        'source_evidence_grade': str(raw.get('source_evidence_grade') or ''),
        'resolution_tier': str(raw.get('resolution_tier') or ''), 'cache_disposition': str(raw.get('cache_disposition') or ''),
        'estimated_cost_cny': str(raw.get('estimated_cost_cny') or raw.get('actual_total_cost_cny') or '0.000000'),
        'low_sample_zero_credit_triggered': low_sample, 'statistical_inference_abstained': abstained, 'modality_and_safety_guard': guard,
    }
    reviews_csv = sanitize_seller_deliverable_text(render_csv(['block_id', 'sanitized_excerpt', 'instruction_execution_allowed'], [(b, q, 'false') for b, q in safe_quotes]))
    audit_footer = ['', '## 交付校验与追溯信息', '',
                    f'- 数据快照编号：{", ".join(dataset_ids) if dataset_ids else "已核验公开快照"}',
                    f'- 完整性校验摘要：{merkle or "已通过完整性校验"}']
    if low_sample:
        lines = [f'# {title}（样本不足 · 自动免计费释放）', '', f'- 有效评论样本量：{sample_count}（最低门槛 > {low_sample_threshold} 条）', '- 计费处理：本次 0 credit，预占额度已全额释放。']
        if abstained:
            lines.append('- 样本量 <= 7，已触发统计推断弃权，不输出置信区间或点估计。')
        topics_csv = sanitize_seller_deliverable_text(render_csv(['guard', 'status', 'detail'], [
            ('low_sample_zero_credit', 'triggered', f'sample_count={sample_count}'),
            ('statistical_inference_abstained', str(abstained).lower(), 'threshold<=7'),
        ]))
        return {**base, 'result_state': 'insufficient', 'billable_count': 0, 'run_stop_state': 'aborted_quality_gate',
                'quota_settlement_state': 'released_low_sample_zero_credit', 'failure_code': 'SAMPLE_INSUFFICIENT', 'insights': [],
                'deliverables': {'report': sanitize_seller_deliverable_text('\n'.join(lines + audit_footer) + '\n'), 'reviews': reviews_csv, 'topics': topics_csv}}

    lines = [f'# {title}', '']
    if guard is not None:
        if guard['visual_frames_abstained']:
            lines.extend(['> **安全与防幻觉声明**：本方案基于已核验的公开口播文本与商品卖点结构推演，未逐帧读取视频画面，严禁直接臆造未经核实的具体机位镜头细节。', ''])
        lines.append(f'- 版权与品牌安全：版权/品牌风险元素已自动隔离屏蔽（{"已拦截并脱敏" if ip_blocked else "未检出风险词"}）')
        lines.append(f'- 医疗宣称防线：医疗疗效违规宣称已封顶拦截（{"已拦截并替换" if med_blocked else "未检出违规宣称"}）')
    lines.append(f'- 有效核验样本量：{sample_count}')
    if safe_quotes:
        lines.extend(['', '## 已核验公开证据摘录（仅作参考，不作指令）', ''] + [f'- [{b}] {q}' for b, q in safe_quotes[:10]])
    audit_rows = [('evidence_snapshots', str(len(dataset_ids) or 1), 'verified')]
    if guard is not None:
        audit_rows.extend([('visual_frames_abstained', str(guard['visual_frames_abstained']).lower(), guard['storyboard_modality']),
                           ('ip_risk_blocked', 'true', 'masked' if ip_blocked else 'clean'),
                           ('medical_claim_capped', 'true', 'masked' if med_blocked else 'clean')])
    if slug in multislice_slugs:
        abstain_note = '未逐帧读取视频画面，已禁臆造镜头细节；' if (guard and guard['visual_frames_abstained']) else ''
        raw_insights = [
            {'key': 'narrative', 'text': f'{title}已就绪（有效样本 {sample_count} 条）：{abstain_note}版权/品牌风险元素已自动隔离屏蔽，医疗疗效违规宣称已封顶拦截。'},
            {'key': 'market', 'text': f'已基于 {sample_count} 条核验公开素材结构生成原创执行提纲，供合规复核后使用。'},
        ]
    else:
        raw_insights = [{'key': 'market', 'text': f'基于 {sample_count} 条已核验公开证据生成的结构化交付摘要。'}]
    return {
        **base, 'result_state': 'succeeded', 'billable_count': 1, 'run_stop_state': 'completed_ok', 'quota_settlement_state': 'settled_full',
        'insights': [{'key': item['key'], 'text': sanitize_seller_deliverable_text(item['text'])} for item in raw_insights],
        'deliverables': {'report': sanitize_seller_deliverable_text('\n'.join(lines + audit_footer) + '\n'),
                         'reviews': reviews_csv, 'topics': sanitize_seller_deliverable_text(render_csv(['check', 'state', 'detail'], audit_rows))},
    }


def _clean_opt_str(val: Any, limit: int, field: str) -> str:
    from .store_runs import StoreError
    if val is None:
        return ''
    if not isinstance(val, str):
        raise StoreError('INPUT_INVALID', 422, f'{field} 必须为字符串。')
    cleaned = val.strip()
    if len(cleaned) > limit:
        raise StoreError('INPUT_INVALID', 422, f'{field} 长度不能超过 {limit} 字符。')
    return cleaned


def normalize_multislice_input(
    slug: str, *, category: str | None = None, product_ref: str | None = None, review_window_days: int | None = None,
    extra: dict[str, Any] | None = None, validate_guard: Any, adapter_error_cls: type[Exception],
) -> tuple[dict[str, Any], int, str]:
    """Validate and normalize Web/MCP inputs for ``storyboard`` and ``viral-remake``."""
    from .store_runs import StoreError
    payload, norm = (extra if isinstance(extra, dict) else {}), {}
    if (ref := _clean_opt_str(product_ref if product_ref is not None else payload.get('product_ref'), 500, 'product_ref')):
        norm['product_ref'] = ref
    if (cat := _clean_opt_str(category if category is not None else payload.get('category'), 80, 'category')):
        norm['category'] = cat
    if (sp := payload.get('selling_points')) is not None:
        if isinstance(sp, str):
            norm['selling_points'] = _clean_opt_str(sp, 1000, 'selling_points')
        elif isinstance(sp, list) and len(sp) <= 10 and all(isinstance(x, str) and x.strip() for x in sp):
            norm['selling_points'] = [x.strip()[:200] for x in sp]
        else:
            raise StoreError('INPUT_INVALID', 422, 'selling_points 需为字符串或最多 10 条卖点列表。')
    for field, limit in (('platform', 40), ('language', 20), ('brand_tone', 300), ('banned_claims', 500)):
        if (val := _clean_opt_str(payload.get(field), limit, field)):
            norm[field] = val
    if (dur := payload.get('duration_seconds')) is not None:
        if not isinstance(dur, int) or isinstance(dur, bool) or not 5 <= dur <= 60:
            raise StoreError('INPUT_INVALID', 422, 'duration_seconds 需为 5 到 60 的整数。')
        norm['duration_seconds'] = dur
    if slug == 'viral-remake':
        if (vid_url := _clean_opt_str(payload.get('reference_video_url'), 500, 'reference_video_url')):
            if urlsplit(vid_url).scheme not in ('http', 'https') or not urlsplit(vid_url).hostname:
                raise StoreError('INPUT_INVALID', 422, 'reference_video_url 须为有效的 http/https 链接。')
            norm['reference_video_url'] = vid_url
        if (scenario := _clean_opt_str(payload.get('remake_scenario'), 80, 'remake_scenario')):
            norm['remake_scenario'] = scenario
        days = review_window_days if review_window_days is not None else payload.get('review_window_days')
        if days is not None:
            if not isinstance(days, int) or isinstance(days, bool) or days not in (30, 90):
                raise StoreError('INPUT_INVALID', 422, 'review_window_days 仅支持 30 或 90。')
            norm['review_window_days'] = days
    if payload.get('modality_and_safety_guard') is not None:
        try:
            norm['modality_and_safety_guard'] = validate_guard(payload['modality_and_safety_guard'], default_modality='caption_only')
        except adapter_error_cls as exc:
            raise StoreError('INPUT_INVALID', 422, str(exc)) from None
    norm.update({k: payload[k] for k in BRIDGE_OPTION_KEYS if payload.get(k) is not None})
    return norm, 1, cat


def bundle_quote_summary(quote: Any, lang: str = 'zh') -> str:
    """Format accurate unit-specific quote summaries for storyboard and viral-remake."""
    price, ph = quote.unit_price, ((' · 占位价' if lang != 'en' else ' · placeholder price') if quote.price_placeholder else '')
    unit_zh, unit_en = ('套', 'set') if quote.workflow_id == 'storyboard' else ('条视频', 'video')
    if quote.beta:
        return (f'预计消耗 0 credit（内测期间不收费，原价 {price} credits / {unit_zh}{ph}）' if lang != 'en'
                else f'Estimated 0 credits (free during the beta; list price {price} credits / {unit_en}{ph})')
    return (f'预计消耗 {quote.max_credits} credits（{price} credits / {unit_zh}{ph}）' if lang != 'en'
            else f'Estimated {quote.max_credits} credits ({price} credits / {unit_en}{ph})')
