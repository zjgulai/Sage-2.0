"""Sage Store v1.3 runnable workflow executors (B2.1).

Covers:
  - voc-opportunity-insight
  - voc-nps-estimation
  - ad-diagnosis
  - data-collect (alias: external-data-collection)

Design invariants:
  - No fabricated results when LLM/corpus engines are unconfigured -> honest zero-charge ENGINE_UNAVAILABLE.
  - Sample / row threshold below minimum -> honest zero-charge SAMPLE_INSUFFICIENT.
  - All CSV outputs escape leading formula prefixes via store_sentiment._csv_cell.
  - All provider telemetry is written to ExecutionLedger and isolated from seller responses.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import store_sentiment
from .models import ExecutionLedger, StoreDeliverable, StoreRun

logger = logging.getLogger('sage')

VOC_INSIGHT_SLUG = 'voc-opportunity-insight'
VOC_NPS_SLUG = 'voc-nps-estimation'
AD_DIAGNOSIS_SLUG = 'ad-diagnosis'
DATA_COLLECT_SLUG = 'data-collect'
V13_SLUGS = (VOC_INSIGHT_SLUG, VOC_NPS_SLUG, AD_DIAGNOSIS_SLUG, DATA_COLLECT_SLUG)

MIN_VOC_SAMPLES = 5
MIN_AD_ROWS = 1
MAX_COLLECT_RECORDS = 500
MAX_DELIVERABLE_BYTES = store_sentiment.MAX_DELIVERABLE_BYTES

SUPPORTED_PLATFORMS = {
    'tiktok': 'TikTok',
    'instagram': 'Instagram',
    'reddit': 'Reddit',
    'amazon': 'Amazon',
    'youtube': 'YouTube',
}

FILENAMES_BY_WORKFLOW = {
    VOC_INSIGHT_SLUG: {
        'report': 'voc-opportunity-report.md',
        'reviews': 'voc-demand-evidence.csv',
        'topics': 'voc-opportunity-clusters.csv',
    },
    VOC_NPS_SLUG: {
        'report': 'voc-nps-report.md',
        'reviews': 'voc-nps-reviews.csv',
        'topics': 'voc-nps-drivers.csv',
    },
    AD_DIAGNOSIS_SLUG: {
        'report': 'ad-diagnosis-report.md',
        'reviews': 'ad-diagnosis-metrics.csv',
        'topics': 'ad-diagnosis-actions.csv',
    },
    DATA_COLLECT_SLUG: {
        'report': 'data-collect-summary.md',
        'reviews': 'data-collect-records.csv',
        'topics': 'data-collect-audit.csv',
    },
}

class ExecutorError(Exception):
    def __init__(self, code: str, *, retryable: bool = False, retry_after: int = 0):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after


def _clean_text(value, limit: int = 200) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ''


def _reviews_source_configured() -> bool:
    from . import store_sdp01_adapter
    if store_sdp01_adapter.substrate_live_ready(VOC_INSIGHT_SLUG):
        return True
    corpus = getattr(settings, 'STORE_SENTIMENT_REVIEWS_CORPUS', None)
    if isinstance(corpus, (list, tuple)):
        return True
    path_str = str(getattr(settings, 'STORE_SENTIMENT_REVIEWS_JSONL', '') or '').strip()
    return bool(path_str) and Path(path_str).is_file()


def _ad_source_configured() -> bool:
    from . import store_sdp01_adapter
    if store_sdp01_adapter.substrate_live_ready(AD_DIAGNOSIS_SLUG):
        return True
    corpus = getattr(settings, 'STORE_V13_AD_REPORTS_CORPUS', None)
    if isinstance(corpus, (list, tuple)):
        return True
    path_str = str(getattr(settings, 'STORE_V13_AD_REPORTS_JSONL', '') or '').strip()
    return bool(path_str) and Path(path_str).is_file()


def _data_collect_source_configured() -> bool:
    from . import store_sdp01_adapter
    if store_sdp01_adapter.substrate_live_ready(DATA_COLLECT_SLUG):
        return True
    corpus = getattr(settings, 'STORE_V13_DATA_COLLECT_CORPUS', None)
    if isinstance(corpus, (list, tuple)):
        return True
    path_str = str(getattr(settings, 'STORE_V13_DATA_COLLECT_JSONL', '') or '').strip()
    return bool(path_str) and Path(path_str).is_file()


def configured(slug: str, input_json: dict | None = None) -> bool:
    """Return True only when required local corpus/LLM credentials or SDP-01 live primary are wired."""
    from . import store_sdp01_adapter
    if slug in V13_SLUGS and store_sdp01_adapter.substrate_live_ready(slug):
        return True
    if slug in (VOC_INSIGHT_SLUG, VOC_NPS_SLUG):
        return store_sentiment._llm_configured() and _reviews_source_configured()
    if slug == AD_DIAGNOSIS_SLUG:
        inline_present = isinstance(input_json, dict) and 'report_rows' in input_json
        return store_sentiment._llm_configured() and (_ad_source_configured() or inline_present)
    if slug == DATA_COLLECT_SLUG:
        return _data_collect_source_configured()
    return False


def unit_filename(slug: str) -> str:
    return {
        VOC_INSIGHT_SLUG: 'VOC opportunity dataset',
        VOC_NPS_SLUG: 'Amazon ratings & reviews',
        AD_DIAGNOSIS_SLUG: 'Ad performance report',
        DATA_COLLECT_SLUG: 'Public data collection',
    }.get(slug, slug)


def quote_summary(quote, lang: str = 'zh') -> str:
    price = quote.unit_price
    placeholder = (' · 占位价' if lang != 'en' else ' · placeholder price') if quote.price_placeholder else ''
    if quote.workflow_id == DATA_COLLECT_SLUG:
        max_records = (quote.input_json or {}).get('max_records', MAX_COLLECT_RECORDS)
        if quote.beta:
            return (
                f'预计消耗 0 credit（内测期间不收费；原价 {price} credits / 次，本次上限 {max_records} 条；0 条有效记录不收费{placeholder}）'
                if lang != 'en'
                else f'Estimated 0 credits (free during beta; list price {price} credits / run, up to {max_records} records; 0 valid records = no charge{placeholder})'
            )
        return (
            f'预计消耗 {quote.max_credits} credits（{price} credits / 次，本次上限 {max_records} 条；0 条有效记录不收费{placeholder}）'
            if lang != 'en'
            else f'Estimated {quote.max_credits} credits ({price} credits / run, up to {max_records} records; 0 valid records = no charge{placeholder})'
        )
    if quote.beta:
        return (
            f'预计消耗 0 credit（内测期间不收费，原价 {price} credits / 份{placeholder}）'
            if lang != 'en'
            else f'Estimated 0 credits (free during beta; list price {price} credits / report{placeholder})'
        )
    return (
        f'预计消耗 {quote.max_credits} credits（{price} credits / 份{placeholder}）'
        if lang != 'en'
        else f'Estimated {quote.max_credits} credits ({price} credits / report{placeholder})'
    )


def normalize_v13_input(
    slug: str,
    *,
    category: str | None = None,
    product_ref: str | None = None,
    review_window_days: int | None = None,
    diagnosis_input: dict | None = None,
    extra: dict | None = None,
) -> tuple[dict, int, str]:
    """Validate and normalize inputs for the four v1.3 workflows."""
    from .store_runs import StoreError, _sentiment_input

    payload = extra if isinstance(extra, dict) else {}

    def _with_bridge_opts(norm: dict) -> dict:
        from . import store_sdp01_adapter
        for opt_key in store_sdp01_adapter.BRIDGE_OPTION_KEYS:
            if opt_key in payload and payload[opt_key] is not None:
                norm[opt_key] = payload[opt_key]
        return norm

    if slug == VOC_NPS_SLUG:
        ref = product_ref if product_ref is not None else payload.get('product_ref')
        days = review_window_days if review_window_days is not None else payload.get('review_window_days')
        return _with_bridge_opts(_sentiment_input(ref, days)), 1, ''

    if slug == VOC_INSIGHT_SLUG:
        ref = product_ref if product_ref is not None else payload.get('product_ref')
        scope = _clean_text(payload.get('category_scope') or category, 200)
        competitors_raw = payload.get('competitor_refs')
        competitors: list[str] = []
        if competitors_raw is not None:
            if not isinstance(competitors_raw, list) or len(competitors_raw) > 5 or any(
                not isinstance(item, str) or not item.strip() for item in competitors_raw
            ):
                raise StoreError('INPUT_INVALID', 422, 'competitor_refs 最多填写 5 个竞品 ASIN 或链接。')
            competitors = [item.strip()[:200] for item in competitors_raw]
        days = review_window_days if review_window_days is not None else payload.get('review_window_days')
        if ref is not None and str(ref).strip():
            norm = _sentiment_input(ref, days)
            norm['competitor_refs'] = competitors
            if scope:
                norm['category_scope'] = scope
            return _with_bridge_opts(norm), 1, ''
        if scope:
            win = 90 if days is None else days
            if not isinstance(win, int) or isinstance(win, bool) or win not in (30, 90):
                raise StoreError('INPUT_INVALID', 422, '评论时间窗只能选近 30 天或近 90 天。')
            return _with_bridge_opts({'product_ref': '', 'asin': '', 'category_scope': scope, 'review_window_days': win, 'competitor_refs': competitors}), 1, ''
        raise StoreError('INPUT_INVALID', 422, '请填 Amazon 商品链接、ASIN 或品类范围。')

    if slug == AD_DIAGNOSIS_SLUG:
        raw = dict(diagnosis_input) if isinstance(diagnosis_input, dict) else {}
        for key in ('account_ref', 'objective', 'platform', 'target_metric', 'period_days', 'report_rows', 'category'):
            if key in payload and key not in raw and payload[key] is not None:
                raw[key] = payload[key]
        account_ref = _clean_text(raw.get('account_ref'), 200)
        objective = _clean_text(raw.get('objective'), 500)
        platform = _clean_text(raw.get('platform'), 40)
        target_metric = _clean_text(raw.get('target_metric'), 40)
        cat = _clean_text(raw.get('category') or category, 80)
        period_days = raw.get('period_days', 30)
        if not isinstance(period_days, int) or isinstance(period_days, bool) or not 1 <= period_days <= 365:
            raise StoreError('INPUT_INVALID', 422, 'period_days 必须是 1 到 365 的整数。')
        normalized = {
            'account_ref': account_ref,
            'objective': objective,
            'platform': platform,
            'target_metric': target_metric,
            'period_days': period_days,
        }
        if 'report_rows' in raw:
            rows = raw.get('report_rows')
            if not isinstance(rows, list) or len(rows) > 500:
                raise StoreError('INPUT_INVALID', 422, 'report_rows 必须是最多 500 行的列表。')
            normalized['report_rows'] = [row for row in rows if isinstance(row, dict)]
        return _with_bridge_opts(normalized), 1, cat

    if slug == DATA_COLLECT_SLUG:
        raw_platform = _clean_text(payload.get('platform'), 40).lower()
        platform = SUPPORTED_PLATFORMS.get(raw_platform)
        if platform is None:
            raise StoreError('INPUT_INVALID', 422, '来源平台仅支持 TikTok、Instagram、Reddit、Amazon、YouTube。')
        query = _clean_text(payload.get('query') or payload.get('keywords'), 200)
        if not query:
            raise StoreError('INPUT_INVALID', 422, '请填写采集关键词、店铺、商品链接或账号。')
        max_records = payload.get('max_records', 20)
        if not isinstance(max_records, int) or isinstance(max_records, bool) or not 1 <= max_records <= MAX_COLLECT_RECORDS:
            raise StoreError('INPUT_INVALID', 422, f'max_records 必须是 1 到 {MAX_COLLECT_RECORDS} 的整数。')
        days = payload.get('days', 30)
        if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 365:
            raise StoreError('INPUT_INVALID', 422, 'days 必须是 1 到 365 的整数。')
        fields = payload.get('fields')
        clean_fields: list[str] = []
        if fields is not None:
            if not isinstance(fields, list) or len(fields) > 12 or any(not isinstance(f, str) or not f.strip() for f in fields):
                raise StoreError('INPUT_INVALID', 422, 'fields 最多传 12 个非空字段名。')
            clean_fields = [f.strip()[:60] for f in fields]
        return _with_bridge_opts({
            'platform': platform,
            'query': query,
            'max_records': max_records,
            'days': days,
            'fields': clean_fields,
        }), 1, ''

    raise StoreError('WORKFLOW_NOT_READY', 409, '这个工作流暂时不能运行。')


def _load_records(corpus_attr: str, jsonl_attr: str) -> list[dict]:
    corpus = getattr(settings, corpus_attr, None)
    if isinstance(corpus, (list, tuple)):
        return [row for row in corpus if isinstance(row, dict)]
    path_str = str(getattr(settings, jsonl_attr, '') or '').strip()
    if not path_str:
        raise ExecutorError('NOT_CONFIGURED', retryable=False)
    path = Path(path_str)
    if not path.is_file():
        raise ExecutorError('TRANSPORT', retryable=True, retry_after=30)
    rows: list[dict] = []
    with path.open('r', encoding='utf-8') as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                item = json.loads(stripped)
            except ValueError:
                continue
            if isinstance(item, dict):
                rows.append(item)
    return rows


def _call_llm_json(system_prompt: str, user_prompt: str, context_ref: str) -> tuple[dict, int]:
    import requests

    api_key = str(getattr(settings, 'STORE_SENTIMENT_LLM_API_KEY', '') or '').strip()
    base_url = getattr(settings, 'STORE_SENTIMENT_LLM_BASE_URL', 'https://api.deepseek.com') or 'https://api.deepseek.com'
    model = str(getattr(settings, 'STORE_SENTIMENT_LLM_MODEL', 'deepseek-chat') or 'deepseek-chat').strip()
    payload = {
        'model': model,
        'temperature': 0.1,
        'response_format': {'type': 'json_object'},
        'messages': [
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': user_prompt},
        ],
    }
    try:
        resp = requests.post(
            store_sentiment._chat_endpoint(base_url),
            json=payload,
            headers={'Authorization': 'Bearer ' + api_key, 'Content-Type': 'application/json'},
            timeout=getattr(settings, 'STORE_SENTIMENT_LLM_TIMEOUT', 20),
            allow_redirects=False,
        )
    except requests.RequestException:
        logger.warning('store_v13_llm_transport ref=%s', context_ref)
        raise ExecutorError('TRANSPORT', retryable=True, retry_after=30) from None
    if resp.status_code != 200:
        raise ExecutorError(
            'TRANSPORT' if resp.status_code >= 500 or resp.status_code == 429 else 'REJECTED',
            retryable=resp.status_code in (429, 500, 502, 503, 504),
            retry_after=30,
        )
    try:
        body = resp.json()
        content = body['choices'][0]['message']['content']
        parsed = json.loads(content) if isinstance(content, str) else content
        if not isinstance(parsed, dict):
            raise ValueError('expected dict JSON response')
    except (ValueError, KeyError, IndexError, TypeError):
        raise ExecutorError('BAD_RESPONSE', retryable=True, retry_after=15) from None
    usage = body.get('usage') if isinstance(body, dict) and isinstance(body.get('usage'), dict) else {}
    total_tokens = int(usage.get('total_tokens') or 0)
    return parsed, max(0, total_tokens * 2)


def _execute_voc_opportunity(run: StoreRun, input_json: dict) -> dict:
    ref = input_json.get('asin') or input_json.get('product_ref') or ''
    competitor_refs = input_json.get('competitor_refs') if isinstance(input_json.get('competitor_refs'), list) else []
    days = int(input_json.get('review_window_days') or 90)
    try:
        reviews = store_sentiment._load_local_reviews(
            ref, days, raise_if_missing=True, extra_asins=competitor_refs,
            category_scope=input_json.get('category_scope'))
    except store_sentiment.SentimentError as exc:
        raise ExecutorError(exc.code, retryable=exc.retryable) from None
    valid_count = len(reviews)
    if valid_count < MIN_VOC_SAMPLES:
        return {
            'status': 'succeeded',
            'result_state': 'insufficient',
            'valid_sample_count': valid_count,
            'billable_count': 0,
            'cost_micros': 0,
            'insights': [],
            'deliverables': {
                'report': f'# VOC 机会点洞察（样本不足）\n\n目标范围 `{ref or input_json.get("category_scope", "")}` 仅获取到 {valid_count} 条有效评论，低于 {MIN_VOC_SAMPLES} 条最低门槛；本次运行不计费。\n',
                'reviews': store_sentiment._render_csv(['review_id', 'rating', 'date', 'source_url', 'text'], [
                    (r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews
                ]),
                'topics': store_sentiment._render_csv(['opportunity', 'priority', 'pain_count', 'evidence_quote'], []),
            },
        }
    sampled = store_sentiment._stratified_sample(reviews, max_items=60)
    prompt_reviews = '\n'.join(f"[{r['review_id']}|rating={r['rating']}] {r['text'][:240]}" for r in sampled)
    coded, cost_micros = _call_llm_json(
        'You are a strict cross-border e-commerce VOC product opportunity analyst. Return valid JSON with keys: '
        '"summary" (concise Chinese overview), '
        '"opportunities" (array of objects with opportunity, priority [P0|P1|P2], pain_count, recommendation, evidence_quote), '
        '"insights" (array of objects with key [assortment|narrative|competitor|market|echo], text).',
        f'Scope: {ref or input_json.get("category_scope")}\n'
        + (f'Competitors: {", ".join(str(item) for item in competitor_refs[:5])}\n' if competitor_refs else '')
        + f'Window days: {days}\nSampled reviews ({len(sampled)}):\n{prompt_reviews}',
        context_ref=run.number,
    )
    opps = [item for item in (coded.get('opportunities') or []) if isinstance(item, dict)]
    insights = [
        {'key': str(item.get('key') or ''), 'text': str(item.get('text') or '')}
        for item in (coded.get('insights') or [])
        if isinstance(item, dict) and isinstance(item.get('key'), str)
    ]
    summary = str(coded.get('summary') or f'基于 {valid_count} 条有效评论提炼出的产品机会与改良方向。')
    lines = [
        f'# VOC 机会点洞察报告 ({ref or input_json.get("category_scope", "")} · 近 {days} 天)',
        '',
        f'有效样本数：{valid_count}（抽样 {len(sampled)} 条聚类与归因）',
        '',
        '## 总体结论',
        '',
        summary,
        '',
        '## 优先机会点与改良路线',
        '',
    ]
    for item in opps:
        lines.append(
            f"- **[{item.get('priority', 'P1')}] {item.get('opportunity', '未命名机会点')}** "
            f"(pain_count={item.get('pain_count', 0)}): {item.get('recommendation', '')} "
            f"｜原话证据：「{item.get('evidence_quote', '')}」"
        )
    return {
        'status': 'succeeded',
        'result_state': 'succeeded',
        'valid_sample_count': valid_count,
        'billable_count': 1,
        'cost_micros': cost_micros,
        'insights': insights,
        'deliverables': {
            'report': '\n'.join(lines) + '\n',
            'reviews': store_sentiment._render_csv(['review_id', 'rating', 'date', 'source_url', 'text'], [
                (r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews
            ]),
            'topics': store_sentiment._render_csv(['opportunity', 'priority', 'pain_count', 'recommendation', 'evidence_quote'], [
                (o.get('opportunity', ''), o.get('priority', 'P1'), o.get('pain_count', 0),
                 o.get('recommendation', ''), o.get('evidence_quote', '')) for o in opps
            ]),
        },
    }


def _execute_voc_nps(run: StoreRun, input_json: dict) -> dict:
    ref = input_json.get('asin') or input_json.get('product_ref') or ''
    days = int(input_json.get('review_window_days') or 90)
    try:
        reviews = store_sentiment._load_local_reviews(ref, days, raise_if_missing=True)
    except store_sentiment.SentimentError as exc:
        raise ExecutorError(exc.code, retryable=exc.retryable) from None
    valid_count = len(reviews)
    if valid_count < MIN_VOC_SAMPLES:
        return {
            'status': 'succeeded',
            'result_state': 'insufficient',
            'valid_sample_count': valid_count,
            'billable_count': 0,
            'cost_micros': 0,
            'insights': [],
            'deliverables': {
                'report': f'# VOC NPS 测算（样本不足）\n\n商品 `{ref}` 仅获取到 {valid_count} 条有效公开评价，低于 {MIN_VOC_SAMPLES} 条最低门槛；本次运行不计费。\n',
                'reviews': store_sentiment._render_csv(['review_id', 'rating', 'date', 'source_url', 'text'], [
                    (r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews
                ]),
                'topics': store_sentiment._render_csv(['bucket', 'driver', 'count', 'share_pct', 'evidence_quote'], []),
            },
        }
    promoters = sum(1 for r in reviews if r['rating'] >= 4.5)
    passives = sum(1 for r in reviews if 3.5 <= r['rating'] < 4.5)
    detractors = sum(1 for r in reviews if r['rating'] < 3.5)
    p_share = promoters / valid_count
    d_share = detractors / valid_count
    proxy_nps = round((p_share - d_share) * 100, 1)
    # Standard variance bound of (I_promoter - I_detractor) in [-1, 1] scaled to percentage points
    variance = max(0.0, (p_share + d_share) - (p_share - d_share) ** 2)
    margin = round(1.96 * math.sqrt(variance / valid_count) * 100, 1)
    ci_low = round(max(-100.0, proxy_nps - margin), 1)
    ci_high = round(min(100.0, proxy_nps + margin), 1)

    sampled = store_sentiment._stratified_sample(reviews, max_items=60)
    prompt_reviews = '\n'.join(f"[{r['review_id']}|rating={r['rating']}] {r['text'][:240]}" for r in sampled)
    coded, cost_micros = _call_llm_json(
        'You are a quantitative VOC NPS analyst. Note this is a public-review proxy NPS, NOT a direct survey. '
        'Return valid JSON with keys: "summary" (concise Chinese overview), '
        '"drivers" (array of objects with bucket [promoter|detractor], driver, count, evidence_quote), '
        '"insights" (array of objects with key [assortment|narrative|competitor|market|echo], text).',
        f'Product: {ref}\nWindow days: {days}\nProxy NPS={proxy_nps} (95% CI [{ci_low}, {ci_high}], '
        f'promoters={promoters}, passives={passives}, detractors={detractors}, n={valid_count})\nReviews:\n{prompt_reviews}',
        context_ref=run.number,
    )
    drivers = [item for item in (coded.get('drivers') or []) if isinstance(item, dict)]
    insights = [
        {'key': str(item.get('key') or ''), 'text': str(item.get('text') or '')}
        for item in (coded.get('insights') or [])
        if isinstance(item, dict) and isinstance(item.get('key'), str)
    ]
    summary = str(coded.get('summary') or f'基于 {valid_count} 条公开评分计算的代理 NPS 测算结果。')
    lines = [
        f'# VOC NPS 代理测算报告 ({ref} · 近 {days} 天)',
        '',
        '> 口径声明：本值为基于公开评分与评论的**代理测算值**，不替代真实问卷直采 NPS。',
        '',
        f'- 样本量：{valid_count} 条（5★推荐 {promoters} / 4★中立 {passives} / 1–3★贬损 {detractors}）',
        f'- 代理 NPS 点估计：**{proxy_nps}**（95% 置信区间：`[{ci_low}, {ci_high}]`）',
        '',
        '## 总体结论',
        '',
        summary,
        '',
        '## 推荐 / 贬损关键归因',
        '',
    ]
    for drv in drivers:
        lines.append(
            f"- **[{drv.get('bucket', 'driver')}] {drv.get('driver', '未命名因素')}** "
            f"(n={drv.get('count', 0)}): {drv.get('evidence_quote', '')}"
        )
    return {
        'status': 'succeeded',
        'result_state': 'succeeded',
        'valid_sample_count': valid_count,
        'billable_count': 1,
        'cost_micros': cost_micros,
        'insights': insights,
        'deliverables': {
            'report': '\n'.join(lines) + '\n',
            'reviews': store_sentiment._render_csv(['review_id', 'rating', 'date', 'source_url', 'text'], [
                (r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews
            ]),
            'topics': store_sentiment._render_csv(['bucket', 'driver', 'count', 'proxy_nps', 'ci_band', 'evidence_quote'], [
                (d.get('bucket', ''), d.get('driver', ''), d.get('count', 0), proxy_nps, f'[{ci_low}, {ci_high}]',
                 d.get('evidence_quote', '')) for d in drivers
            ]),
        },
    }


def _parse_ad_rows(raw_rows: list[dict]) -> list[dict]:
    parsed = []
    for idx, row in enumerate(raw_rows, 1):
        name = _clean_text(row.get('campaign') or row.get('adset') or row.get('name') or f'campaign-{idx}', 120)
        try:
            spend = float(row['spend'])
            impressions = int(row['impressions'])
            clicks = int(row['clicks'])
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(spend) or spend < 0 or impressions < 0 or clicks < 0:
            continue
        conversions = row.get('conversions', 0)
        revenue = row.get('revenue', row.get('conversion_value', 0))
        try:
            conversions_f = float(conversions or 0)
            revenue_f = float(revenue or 0)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(conversions_f) and math.isfinite(revenue_f)) or conversions_f < 0 or revenue_f < 0:
            continue
        ctr = round((clicks / impressions) * 100, 2) if impressions else 0.0
        cpc = round(spend / clicks, 2) if clicks else 0.0
        cpa = round(spend / conversions_f, 2) if conversions_f > 0 else 0.0
        roas = round(revenue_f / spend, 2) if spend > 0 else 0.0
        parsed.append({
            'campaign': name,
            'platform': _clean_text(row.get('platform') or 'Meta', 40),
            'spend': round(spend, 2),
            'impressions': impressions,
            'clicks': clicks,
            'conversions': round(conversions_f, 2),
            'revenue': round(revenue_f, 2),
            'ctr_pct': ctr,
            'cpc': cpc,
            'cpa': cpa,
            'roas': roas,
        })
    return parsed


def _execute_ad_diagnosis(run: StoreRun, input_json: dict) -> dict:
    inline_rows = 'report_rows' in input_json and isinstance(input_json['report_rows'], list)
    if inline_rows:
        raw_rows = input_json['report_rows']
    else:
        raw_rows = _load_records('STORE_V13_AD_REPORTS_CORPUS', 'STORE_V13_AD_REPORTS_JSONL')
    target_account = _clean_text(input_json.get('account_ref'), 120).lower()
    if target_account and not inline_rows:
        filtered = [r for r in raw_rows
                    if str(r.get('account_ref') or '').strip().lower() == target_account]
    else:
        filtered = raw_rows
    valid_rows = _parse_ad_rows(filtered)
    if len(valid_rows) < MIN_AD_ROWS:
        return {
            'status': 'succeeded',
            'result_state': 'insufficient',
            'valid_sample_count': len(valid_rows),
            'billable_count': 0,
            'cost_micros': 0,
            'insights': [],
            'deliverables': {
                'report': '# 广告诊断报告（报表数据不足）\n\n未检测到包含 `spend`、`impressions`、`clicks` 字段的有效广告报表记录，本次运行不计费。\n',
                'reviews': store_sentiment._render_csv(['campaign', 'platform', 'spend', 'impressions', 'clicks', 'conversions', 'revenue', 'ctr_pct', 'cpc', 'cpa', 'roas'], []),
                'topics': store_sentiment._render_csv(['priority', 'campaign', 'issue', 'action', 'expected_impact'], []),
            },
        }
    total_spend = round(sum(r['spend'] for r in valid_rows), 2)
    total_rev = round(sum(r['revenue'] for r in valid_rows), 2)
    blended_roas = round(total_rev / total_spend, 2) if total_spend > 0 else 0.0
    table_lines = '\n'.join(
        f"- {r['campaign']} ({r['platform']}): spend={r['spend']}, imp={r['impressions']}, clicks={r['clicks']}, "
        f"ctr={r['ctr_pct']}%, conv={r['conversions']}, rev={r['revenue']}, roas={r['roas']}"
        for r in valid_rows[:40]
    )
    coded, cost_micros = _call_llm_json(
        'You are a strict cross-border performance advertising auditor. '
        'Output ONLY read-only adjustment recommendations without claiming bids/budgets were changed. '
        'Return valid JSON with keys: "summary" (concise Chinese overview), '
        '"findings" (array of objects with priority [P0|P1|P2], campaign, issue, action, expected_impact), '
        '"insights" (array of objects with key [assortment|narrative|competitor|market|echo], text).',
        f"Account: {input_json.get('account_ref') or 'default'}\nObjective: {input_json.get('objective') or 'ROAS 优化'}\n"
        f"Blended Spend={total_spend}, Revenue={total_rev}, ROAS={blended_roas}\nCampaign rows:\n{table_lines}",
        context_ref=run.number,
    )
    findings = [item for item in (coded.get('findings') or []) if isinstance(item, dict)]
    insights = [
        {'key': str(item.get('key') or ''), 'text': str(item.get('text') or '')}
        for item in (coded.get('insights') or [])
        if isinstance(item, dict) and isinstance(item.get('key'), str)
    ]
    summary = str(coded.get('summary') or f'基于 {len(valid_rows)} 条广告活动数据的只读诊断结论。')
    lines = [
        f"# 广告诊断报告 ({input_json.get('account_ref') or '当前账户'} · 周期 {input_json.get('period_days', 30)} 天)",
        '',
        '> 权限边界：本报告与调整清单均为**只读建议**，不会直接修改你的出价或预算。',
        '',
        f'- 汇总消耗：{total_spend} ｜ 汇总转化收入：{total_rev} ｜ 综合 ROAS：**{blended_roas}**',
        '',
        '## 诊断摘要',
        '',
        summary,
        '',
        '## 按影响排序的问题与调整建议',
        '',
    ]
    for f in findings:
        lines.append(
            f"- **[{f.get('priority', 'P1')}] {f.get('campaign', '')}**：{f.get('issue', '')} "
            f"→ 建议：{f.get('action', '')}（预期：{f.get('expected_impact', '')}）"
        )
    return {
        'status': 'succeeded',
        'result_state': 'succeeded',
        'valid_sample_count': len(valid_rows),
        'billable_count': 1,
        'cost_micros': cost_micros,
        'insights': insights,
        'deliverables': {
            'report': '\n'.join(lines) + '\n',
            'reviews': store_sentiment._render_csv(
                ['campaign', 'platform', 'spend', 'impressions', 'clicks', 'conversions', 'revenue', 'ctr_pct', 'cpc', 'cpa', 'roas'],
                [(r['campaign'], r['platform'], r['spend'], r['impressions'], r['clicks'], r['conversions'],
                  r['revenue'], r['ctr_pct'], r['cpc'], r['cpa'], r['roas']) for r in valid_rows],
            ),
            'topics': store_sentiment._render_csv(['priority', 'campaign', 'issue', 'action', 'expected_impact'], [
                (f.get('priority', 'P1'), f.get('campaign', ''), f.get('issue', ''), f.get('action', ''),
                 f.get('expected_impact', '')) for f in findings
            ]),
        },
    }


def _execute_data_collect(run: StoreRun, input_json: dict) -> dict:
    raw_records = _load_records('STORE_V13_DATA_COLLECT_CORPUS', 'STORE_V13_DATA_COLLECT_JSONL')
    platform = str(input_json.get('platform') or '').strip()
    query = str(input_json.get('query') or '').strip().lower()
    days = int(input_json.get('days') or 30)
    max_records = max(1, min(int(input_json.get('max_records') or 20), MAX_COLLECT_RECORDS))
    cutoff = datetime.now(dt_timezone.utc) - timedelta(days=days)

    valid_rows: list[dict] = []
    seen_keys: set[str] = set()
    duplicates = 0
    missing_fields = 0

    for idx, row in enumerate(raw_records):
        row_plat = _clean_text(row.get('platform') or '', 40)
        if row_plat and platform and row_plat.lower() != platform.lower():
            continue
        title = _clean_text(row.get('title') or row.get('text') or row.get('content'), 600)
        source_url = _clean_text(row.get('source_url') or row.get('url'), 400)
        record_id = _clean_text(row.get('record_id') or row.get('id') or '', 100)
        if not title or not source_url:
            missing_fields += 1
            continue
        blob = f'{title} {row.get("keywords", "")} {source_url}'.lower()
        if query and not any(tok in blob for tok in query.split()):
            continue
        dt = store_sentiment._parse_review_date(row.get('published_at') or row.get('date') or row.get('collected_at'))
        if dt is not None and dt < cutoff:
            continue
        dedup_key = f'{platform.lower()}:{(source_url or record_id).lower()}'
        if dedup_key in seen_keys:
            duplicates += 1
            continue
        seen_keys.add(dedup_key)
        valid_rows.append({
            'record_id': record_id or f'dc-{len(valid_rows) + 1}',
            'platform': row_plat or platform,
            'author': _clean_text(row.get('author') or row.get('creator') or '', 120),
            'title': title,
            'source_url': source_url,
            'collected_at': _clean_text(row.get('collected_at') or timezone.now().isoformat(), 64),
        })
        if len(valid_rows) >= max_records:
            break

    valid_count = len(valid_rows)
    cost_micros = 0
    llm_note = ''
    if valid_count > 0 and store_sentiment._llm_configured():
        try:
            preview = '\n'.join(f"- [{r['record_id']}] {r['title'][:120]} ({r['source_url']})" for r in valid_rows[:25])
            coded, cost_micros = _call_llm_json(
                'You summarize collected public commerce records concisely in Chinese. Return JSON with key "summary".',
                f'Platform: {platform}\nQuery: {input_json.get("query")}\nValid count: {valid_count}\nRecords:\n{preview}',
                context_ref=run.number,
            )
            llm_note = str(coded.get('summary') or '')
        except ExecutorError:
            llm_note = ''

    audit_csv = store_sentiment._render_csv(
        ['platform', 'query', 'valid_count', 'duplicate_count', 'missing_fields_count'],
        [(platform, input_json.get('query', ''), valid_count, duplicates, missing_fields)],
    )
    records_csv = store_sentiment._render_csv(
        ['record_id', 'platform', 'author', 'title', 'source_url', 'collected_at'],
        [(r['record_id'], r['platform'], r['author'], r['title'], r['source_url'], r['collected_at']) for r in valid_rows],
    )
    if valid_count == 0:
        report_md = (
            f'# 外部数据采集说明（0 条有效记录 · 不计费）\n\n'
            f'- 来源平台：{platform}\n- 条件：`{input_json.get("query", "")}`\n'
            f'- 有效：{valid_count} 条 ｜ 重复去重：{duplicates} 条 ｜ 缺关键字段剔除：{missing_fields} 条\n'
        )
        return {
            'status': 'succeeded',
            'result_state': 'insufficient',
            'valid_sample_count': 0,
            'billable_count': 0,
            'cost_micros': 0,
            'insights': [],
            'deliverables': {'report': report_md, 'reviews': records_csv, 'topics': audit_csv},
        }
    lines = [
        f'# 外部数据采集数据集说明 ({platform})',
        '',
        f'- 检索条件：`{input_json.get("query", "")}`（近 {days} 天，上限 {max_records} 条）',
        f'- 有效记录：**{valid_count} 条** ｜ 去重剔除：{duplicates} 条 ｜ 缺关键字段剔除：{missing_fields} 条',
        '',
    ]
    if llm_note:
        lines.extend(['## 数据概览', '', llm_note, ''])
    return {
        'status': 'succeeded',
        'result_state': 'succeeded',
        'valid_sample_count': valid_count,
        'billable_count': 1,
        'cost_micros': cost_micros,
        'insights': [],
        'deliverables': {'report': '\n'.join(lines) + '\n', 'reviews': records_csv, 'topics': audit_csv},
    }


def persist_deliverables(run: StoreRun, data: dict, *, filenames: dict[str, str] | None = None) -> list[str]:
    from .store_runs import _write

    files = data.get('deliverables')
    if not isinstance(files, dict):
        raise ExecutorError('BAD_RESPONSE', retryable=True)
    name_map = filenames if isinstance(filenames, dict) else FILENAMES_BY_WORKFLOW[run.workflow_id]
    stored: list[str] = []
    for kind in store_sentiment.KINDS:
        text = files.get(kind)
        if not isinstance(text, str) or not text.strip():
            raise ExecutorError('BAD_RESPONSE', retryable=True)
        encoded = text.encode('utf-8')
        if len(encoded) > MAX_DELIVERABLE_BYTES:
            raise ExecutorError('BAD_RESPONSE', retryable=True)
        name = f'{run.account.pk.hex}/{run.pk.hex}-{kind}'
        _write(name, encoded)
        StoreDeliverable.objects.update_or_create(
            run=run,
            kind=kind,
            defaults={
                'filename': name_map[kind],
                'content_type': store_sentiment.CONTENT_TYPES[kind],
                'size': len(encoded),
                'sha256': hashlib.sha256(encoded).hexdigest(),
                'storage_name': name,
            },
        )
        stored.append(kind)
    return stored


def record_ledger(run: StoreRun, endpoint: str, *, request_ref: str = '', records_count: int = 0,
                  status: str = '', cost_micros: int = 0, detail: dict | None = None) -> None:
    ExecutionLedger.objects.create(
        run=run,
        account=run.account,
        provider='v13-executor',
        endpoint=endpoint[:40],
        request_ref=request_ref[:80],
        records_count=max(0, records_count or 0),
        status=status[:20],
        cost_micros=max(0, cost_micros or 0),
        detail=detail if isinstance(detail, dict) else {},
    )


def submit_run(run: StoreRun) -> StoreRun | None:
    from . import store_sdp01_adapter
    from .store_runs import RETRY_DEADLINE, _later, finalize

    now = timezone.now()
    input_json = run.engine.get('input') if isinstance(run.engine, dict) and isinstance(run.engine.get('input'), dict) else {}
    if store_sdp01_adapter.get_substrate_mode() == 'sdp01_shadow_verify':
        scope, scope_hash = store_sdp01_adapter.build_operating_scope(run.workflow_id, input_json)
        store_sdp01_adapter.run_shadow_probe('resolve_workflow_bundle', {'workflow_profile': run.workflow_id, 'operating_scope': scope, 'operating_scope_sha256': scope_hash}, run=run, slug=run.workflow_id)
    if not configured(run.workflow_id, input_json):
        return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    attempt = run.submit_attempts or 1
    try:
        if store_sdp01_adapter.substrate_live_ready(run.workflow_id):
            payload = store_sdp01_adapter.execute_live_workflow(run.workflow_id, run, input_json)
        elif run.workflow_id == VOC_INSIGHT_SLUG:
            payload = _execute_voc_opportunity(run, input_json)
        elif run.workflow_id == VOC_NPS_SLUG:
            payload = _execute_voc_nps(run, input_json)
        elif run.workflow_id == AD_DIAGNOSIS_SLUG:
            payload = _execute_ad_diagnosis(run, input_json)
        elif run.workflow_id == DATA_COLLECT_SLUG:
            payload = _execute_data_collect(run, input_json)
        else:
            return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    except store_sdp01_adapter.AdapterError as exc:
        record_ledger(run, run.workflow_id, request_ref=str(attempt), status=exc.code)
        if exc.code == 'UNKNOWN_TIMEOUT':
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT')
        return finalize(run.pk, 'failed', failure='INPUT_REJECTED' if exc.status_code == 422 else 'ENGINE_UNAVAILABLE')
    except ExecutorError as exc:
        record_ledger(run, run.workflow_id, request_ref=str(attempt), status=exc.code)
        if exc.retryable and now - run.created_at < RETRY_DEADLINE:
            run.engine = {**run.engine, 'waiting': 'ENGINE_UNAVAILABLE'}
            return _later(run, max(15, exc.retry_after or 0), engine=run.engine, submit_attempts=attempt + 1)
        failure = 'ENGINE_UNAVAILABLE' if exc.retryable or exc.code == 'NOT_CONFIGURED' else 'INPUT_REJECTED'
        return finalize(run.pk, 'failed', failure=failure)

    if payload.get('status') == 'accepted':
        with transaction.atomic():
            locked = StoreRun.objects.select_for_update().get(pk=run.pk)
            if locked.state == 'queued':
                locked.state, locked.job_id, locked.submitted_at, locked.submit_attempts = 'running', payload['job_id'], now, attempt
                locked.engine = {**{k: v for k, v in locked.engine.items() if k != 'waiting'}, 'substrate_mode': 'sdp01_live_primary', 'async_poll': True}
                locked.next_sync_at = now + timedelta(seconds=int(payload.get('poll_after_seconds') or 15))
                locked.save()
        return None
    job_id = f'v13-{run.number}'
    sample_count = int(payload.get('valid_sample_count') or 0)
    billable_count = int(payload.get('billable_count') or 0)
    cost_micros = int(payload.get('cost_micros') or 0)
    result_state = str(payload.get('result_state') or payload.get('status') or 'succeeded')
    insights = [
        {'key': item.get('key'), 'text': item.get('text')}
        for item in payload.get('insights', [])
        if isinstance(item, dict) and isinstance(item.get('key'), str)
    ] if isinstance(payload.get('insights'), list) else []
    record_ledger(run, 'submit', request_ref=job_id, status='submitted')
    record_ledger(run, 'job', request_ref=job_id, records_count=sample_count,
                  status=result_state, cost_micros=cost_micros)
    try:
        persist_deliverables(run, payload)
    except ExecutorError:
        return finalize(run.pk, 'failed', failure='ENGINE_BAD_RESULT')
    extra_meta = {k: payload[k] for k in (
        'substrate_mode', 'slice_kind', 'dataset_version_id', 'bundle_id', 'merkle_sha256',
        'low_sample_zero_credit_triggered', 'statistical_inference_abstained', 'run_stop_state', 'quota_settlement_state', 'source_evidence_grade', 'resolution_tier', 'cache_disposition', 'estimated_cost_cny',
    ) if k in payload}
    with transaction.atomic():
        locked = StoreRun.objects.select_for_update().get(pk=run.pk)
        if locked.state == 'queued':
            engine = {key: value for key, value in locked.engine.items() if key != 'waiting'}
            engine.update({'valid_sample_count': sample_count, 'billable_count': billable_count, 'cost_micros': cost_micros,
                           'result_state': result_state, 'insights': insights, **extra_meta})
            locked.state, locked.job_id, locked.submitted_at, locked.submit_attempts = 'running', job_id, now, attempt
            locked.engine, locked.next_sync_at = engine, now
            locked.save()
    return None


def sync_run(run: StoreRun):
    from . import store_sdp01_adapter
    from .store_runs import RUN_DEADLINE, _later, finalize

    if run.cancel_requested:
        return finalize(run.pk, 'cancelled')
    if run.submitted_at and timezone.now() - run.submitted_at > RUN_DEADLINE:
        return finalize(run.pk, 'failed', failure='TIMEOUT')
    engine = run.engine if isinstance(run.engine, dict) else {}
    if engine.get('async_poll') and store_sdp01_adapter.is_bridge_job_id(run.job_id):
        try:
            polled = store_sdp01_adapter.poll_bridge_job(run.job_id, run=run, slug=run.workflow_id, input_json=engine.get('input'))
        except store_sdp01_adapter.AdapterError as exc:
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT') if exc.code == 'UNKNOWN_TIMEOUT' else finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
        if polled['status'] == 'running':
            return _later(run, 15)
        if polled['status'] in ('unknown_timeout', 'cancelled', 'failed'):
            return finalize(run.pk, 'unknown_timeout', failure='UNKNOWN_TIMEOUT') if polled['status'] == 'unknown_timeout' else (finalize(run.pk, 'cancelled') if polled['status'] == 'cancelled' else finalize(run.pk, 'failed', failure='ENGINE_FAILED'))
        persist_deliverables(run, polled)
        engine = {**engine, **{k: v for k, v in polled.items() if k != 'deliverables'}, 'async_poll': False}
        run.engine = engine
        run.save(update_fields=['engine', 'updated_at'])
    if 'valid_sample_count' not in engine or 'billable_count' not in engine or 'result_state' not in engine:
        return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    result_state = str(engine.get('result_state') or '')
    billable_count = engine.get('billable_count')
    billable_count = billable_count if isinstance(billable_count, int) and not isinstance(billable_count, bool) and billable_count >= 0 else 0
    if result_state != 'succeeded' or billable_count <= 0:
        return finalize(run.pk, 'failed', failure='SAMPLE_INSUFFICIENT')
    return finalize(run.pk, 'done')
