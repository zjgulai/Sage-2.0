"""User-sentiment-analysis execution adapter (internal).

The engine is an internal HTTP service; it never receives seller cookies and the
seller never sees this contract. Deliverables are copied into StoreDeliverable,
while every provider call is written to ExecutionLedger for internal costing.

Without SAGE_STORE_SENTIMENT_ENGINE_URL / _KEY the workflow is honestly
unavailable for real runs: submit raises NOT_CONFIGURED and the run fails with a
refund. Explicit synthetic benchmark refs (SYN0000101..SYN0000103) always use
the built-in deterministic corpus below and produce 0-charge deliverables
without any external call.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger('sage')
MAX_DELIVERABLE_BYTES = 8 * 1024 * 1024
KINDS = ('report', 'reviews', 'topics')
CONTENT_TYPES = {'report': 'text/markdown; charset=utf-8', 'reviews': 'text/csv; charset=utf-8',
                 'topics': 'text/csv; charset=utf-8'}
FILENAMES = {'report': 'sentiment-report.md', 'reviews': 'reviews.csv', 'topics': 'topic-coding.csv'}
SYNTHETIC_DEMO_ASINS = frozenset({'SYN0000101', 'SYN0000102', 'SYN0000103'})
SYNTHETIC_DEMO_COUNTS = {30: 32, 90: 128}
_SYNTHETIC_TOPICS = (
    {
        'topic': '包装防护',
        'sentiment': 'negative',
        'rating': 2,
        'texts': ('到货时外盒压瘪，内衬缓冲不足，密封扣有松动。', '外包装较薄，运输后盒角变形，建议加强内衬保护。'),
        'evidence_quote': '到货时外盒压瘪，内衬缓冲不足，密封扣有松动。',
    },
    {
        'topic': '清洗与拆装',
        'sentiment': 'negative',
        'rating': 2,
        'texts': ('硅胶圈拆装步骤偏多，夜间清洗不太方便，希望减少零件。', '每次拆洗要分开多个部件，晾干时间长，清洗说明可以更清楚。'),
        'evidence_quote': '硅胶圈拆装步骤偏多，夜间清洗不太方便，希望减少零件。',
    },
    {
        'topic': '噪音与夜用',
        'sentiment': 'negative',
        'rating': 2,
        'texts': ('夜间档位仍有明显噪音，宝宝容易被吵醒。', '放在卧室使用时声音偏大，安静模式还有提升空间。'),
        'evidence_quote': '夜间档位仍有明显噪音，宝宝容易被吵醒。',
    },
    {
        'topic': '材质与做工',
        'sentiment': 'positive',
        'rating': 5,
        'texts': ('材质柔软无异味，边缘做工细致，使用起来比较放心。', '整体做工扎实，接触面光滑，日常使用体验良好。'),
        'evidence_quote': '材质柔软无异味，边缘做工细致，使用起来比较放心。',
    },
    {
        'topic': '性价比与说明',
        'sentiment': 'neutral',
        'rating': 4,
        'texts': ('整体符合描述，价格适中，但说明书图示还可以更清楚。', '功能满足日常需要，配件齐全，希望能补充更详细的中文说明。'),
        'evidence_quote': '整体符合描述，价格适中，但说明书图示还可以更清楚。',
    },
)


class SentimentError(Exception):
    """TRANSPORT / NOT_CONFIGURED / BAD_RESPONSE / engine error codes."""

    def __init__(self, code, retryable=False, retry_after=None):
        super().__init__(code)
        self.code, self.retryable, self.retry_after = code, retryable, retry_after


_ASIN_RE = re.compile(r'\b(B0[A-Z0-9]{8}|[A-Z0-9]{10})\b')
_ASIN_URL_RE = re.compile(r'(?:/dp/|/gp/product/|/product/)([A-Z0-9]{10})(?:[/?#]|$)', re.I)
_ASIN_FULL_RE = re.compile(r'[A-Z0-9]{10}')
_CSV_DANGEROUS_PREFIX = ('=', '+', '-', '@', '\t', '\r')


def _is_safe_endpoint(url):
    try:
        parsed = urlsplit(str(url or ''))
    except ValueError:
        return False
    secure = parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost'))
    return bool(secure and parsed.hostname)


def _engine_configured():
    url = getattr(settings, 'STORE_SENTIMENT_ENGINE_URL', '')
    key = getattr(settings, 'STORE_SENTIMENT_ENGINE_KEY', '')
    return _is_safe_endpoint(url) and isinstance(key, str) and len(key) >= 16


def _llm_configured():
    key = getattr(settings, 'STORE_SENTIMENT_LLM_API_KEY', '')
    base = getattr(settings, 'STORE_SENTIMENT_LLM_BASE_URL', 'https://api.deepseek.com') or 'https://api.deepseek.com'
    return isinstance(key, str) and len(key.strip()) >= 12 and _is_safe_endpoint(base)


def _reviews_source_configured():
    from . import store_sdp01_adapter
    if store_sdp01_adapter.substrate_live_ready('user-sentiment-analysis'):
        return True
    corpus = getattr(settings, 'STORE_SENTIMENT_REVIEWS_CORPUS', None)
    if isinstance(corpus, (list, tuple)):
        return True
    path_str = str(getattr(settings, 'STORE_SENTIMENT_REVIEWS_JSONL', '') or '').strip()
    return bool(path_str) and Path(path_str).is_file()


def configured():
    from . import store_sdp01_adapter
    return (
        _engine_configured()
        or store_sdp01_adapter.substrate_live_ready('user-sentiment-analysis')
        or (_llm_configured() and _reviews_source_configured())
    )


def synthetic_demo_asin(product_ref):
    asin = _extract_asin(product_ref)
    return asin if asin in SYNTHETIC_DEMO_ASINS else None


def is_synthetic_demo_ref(product_ref):
    return synthetic_demo_asin(product_ref) is not None


def synthetic_demo_count(product_ref, days):
    if not is_synthetic_demo_ref(product_ref):
        return 0
    return SYNTHETIC_DEMO_COUNTS[30 if days == 30 else 90]


def _synthetic_review_rows(asin, window):
    total = SYNTHETIC_DEMO_COUNTS[window]
    rows = []
    for index in range(total):
        topic = _SYNTHETIC_TOPICS[index % len(_SYNTHETIC_TOPICS)]
        rating = topic['rating']
        if topic['sentiment'] == 'negative':
            rating = 1 if index % 11 == 0 else (2 if index % 2 == 0 else 3)
        elif topic['sentiment'] == 'positive':
            rating = 5 if index % 3 else 4
        else:
            rating = 4 if index % 2 == 0 else 3
        if index < SYNTHETIC_DEMO_COUNTS[30]:
            month, day = 12, (index % 18) + 1
        elif index < 80:
            month, day = 11, (index % 28) + 1
        else:
            month, day = 10, (index % 28) + 1
        text = topic['texts'][(index // len(_SYNTHETIC_TOPICS)) % len(topic['texts'])]
        rows.append({
            'review_id': f'SYN-R{index + 1:03d}',
            'rating': rating,
            'date': f'2026-{month:02d}-{day:02d}',
            'source_url': f'https://www.amazon.com/dp/{asin}',
            'text': f'{text}（合成评论 {index + 1:03d}）',
            'topic': topic['topic'],
            'sentiment': topic['sentiment'],
            'evidence_quote': topic['evidence_quote'],
        })
    return rows


def synthetic_demo_job(product_ref, days):
    """Deterministic built-in benchmark trial: no external call, 0 cost."""
    asin = synthetic_demo_asin(product_ref)
    if asin is None:
        raise SentimentError('BAD_RESPONSE')
    window = 30 if days == 30 else 90
    rows = _synthetic_review_rows(asin, window)
    valid_count = len(rows)
    topics = []
    for definition in _SYNTHETIC_TOPICS:
        topics.append({
            'topic': definition['topic'],
            'sentiment': definition['sentiment'],
            'count': sum(1 for row in rows if row['topic'] == definition['topic']),
            'evidence_quote': definition['evidence_quote'],
        })
    negative = sum(1 for row in rows if row['sentiment'] == 'negative')
    positive = sum(1 for row in rows if row['sentiment'] == 'positive')
    neutral = valid_count - negative - positive
    average_rating = sum(row['rating'] for row in rows) / valid_count
    lines = [
        f'# 用户情绪与主题分析报告（合成基准样例 {asin} · 近 {window} 天）',
        '',
        '> 本报告由 Sage 内置合成基准评论离线生成，供免授权示例试跑体验交付流程；'
        '不采集真实 Amazon 评论，不调用外部模型，本次 0 credit。',
        '',
        f'- 商品编号：{asin}',
        f'- 时间窗：近 {window} 天',
        f'- 有效评论数：{valid_count}',
        f'- 平均星级：{average_rating:.1f}',
        f'- 情绪分布：负面 {negative} 条 · 中性 {neutral} 条 · 正面 {positive} 条',
        '',
        '## 总体结论',
        '',
        '合成基准样本中，负面反馈主要集中于包装防护、清洗拆装与夜间噪音；'
        '正面反馈集中于材质做工与整体性价比。建议优先核验包装内衬缓冲、减少拆洗零件，'
        '并在详情页如实说明夜用噪音与清洁步骤。',
        '',
        '## 核心主题分布',
        '',
    ]
    for topic in topics:
        lines.append(f"- **{topic['topic']}**（{topic['sentiment']}，n={topic['count']}）：{topic['evidence_quote']}")
    lines.extend(['', '## 代表原话', ''])
    for definition in _SYNTHETIC_TOPICS:
        sample = next(row for row in rows if row['topic'] == definition['topic'])
        lines.append(f"- “{sample['text']}”（{sample['rating']} 星，{sample['date']}）")
    report_md = '\n'.join(lines) + '\n'
    reviews_csv = _render_csv(
        ['review_id', 'rating', 'date', 'source_url', 'text'],
        [(row['review_id'], row['rating'], row['date'], row['source_url'], row['text']) for row in rows],
    )
    topics_csv = _render_csv(
        ['topic', 'sentiment', 'count', 'evidence_quote'],
        [(topic['topic'], topic['sentiment'], topic['count'], topic['evidence_quote']) for topic in topics],
    )
    insights = [
        {'key': 'assortment', 'text': '合成基准样例显示，包装防护与清洗拆装是优先改良项；可优先评估内衬结构与零件简化。'},
        {'key': 'narrative', 'text': '建议在详情页如实说明清洗步骤与夜用噪音表现，避免夸大静音与省力卖点。'},
        {'key': 'competitor', 'text': '可对照同品类公开评论，重点关注包装破损与夜用场景的差评比例。'},
        {'key': 'echo', 'text': '评论回声：用户反复提及密封扣松动与硅胶圈拆装偏多，可安排客服话术答疑。'},
        {'key': 'market', 'text': '合成样本仅用于演示交付流程，不代表真实市场份额或销量结论。'},
    ]
    return {
        'status': 'succeeded',
        'valid_review_count': valid_count,
        'cost_micros': 0,
        'insights': insights,
        'deliverables': {'report': report_md, 'reviews': reviews_csv, 'topics': topics_csv},
    }


def account_ref(account):
    return 'sage_' + hashlib.sha256(('sentiment:' + str(account.pk)).encode()).hexdigest()[:32]


def sample_tier(count):
    """The billing tier for an Amazon valid-review count (29/30/49/50 edges)."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 30:
        return 'insufficient'
    return 'low' if count < 50 else 'ok'


def _request(method, path, payload=None, *, timeout=None):
    import requests
    if not configured():
        raise SentimentError('NOT_CONFIGURED')
    url = settings.STORE_SENTIMENT_ENGINE_URL.rstrip('/') + path
    headers = {'Authorization': 'Bearer ' + settings.STORE_SENTIMENT_ENGINE_KEY,
               'Content-Type': 'application/json', 'Accept': 'application/json'}
    try:
        response = requests.request(method, url, data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None,
                                    headers=headers, timeout=timeout or getattr(settings, 'STORE_SENTIMENT_ENGINE_TIMEOUT', 20),
                                    allow_redirects=False)
    except requests.RequestException:
        logger.warning('store_sentiment_transport path=%s', path)
        raise SentimentError('TRANSPORT', retryable=True) from None
    if response.status_code != 200:
        retry = response.headers.get('Retry-After')
        logger.warning('store_sentiment_http path=%s status=%s', path, response.status_code)
        raise SentimentError('TRANSPORT' if response.status_code >= 500 else 'REJECTED',
                             retryable=response.status_code in (429, 500, 502, 503, 504),
                             retry_after=int(retry) if str(retry or '').isdigit() else None)
    try:
        data = response.json()
    except ValueError:
        raise SentimentError('BAD_RESPONSE', retryable=True) from None
    if not isinstance(data, dict):
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return data


def estimate(product_ref, days):
    """Quote-time review-count estimate; never invents a number when unknown."""
    from . import store_sdp01_adapter
    if is_synthetic_demo_ref(product_ref):
        return {'state': 'ok', 'estimated_reviews': synthetic_demo_count(product_ref, days)}
    mode = store_sdp01_adapter.get_substrate_mode()
    if mode == 'sdp01_shadow_verify':
        scope, scope_hash = store_sdp01_adapter.build_operating_scope('user-sentiment-analysis', {'product_ref': product_ref, 'review_window_days': days})
        store_sdp01_adapter.run_shadow_probe('resolve', {'slice_kind': 'ReviewSlice', 'operating_scope': scope, 'operating_scope_sha256': scope_hash}, slug='user-sentiment-analysis')
    if not _engine_configured() and store_sdp01_adapter.substrate_live_ready('user-sentiment-analysis'):
        try:
            res = store_sdp01_adapter.resolve_live_slice('user-sentiment-analysis', {'product_ref': product_ref, 'asin': _extract_asin(product_ref), 'review_window_days': days})
        except store_sdp01_adapter.AdapterError as exc:
            raise SentimentError(exc.code, retryable=exc.retryable, retry_after=exc.retry_after or None) from None
        return {'state': 'unknown', 'estimated_reviews': None} if res['status'] == 'accepted' else {'state': 'ok', 'estimated_reviews': res['sample_count']}
    if not _engine_configured() and _llm_configured():
        reviews = _load_local_reviews(product_ref, days, raise_if_missing=False)
        if reviews is None:
            return {'state': 'unknown', 'estimated_reviews': None}
        return {'state': 'ok', 'estimated_reviews': len(reviews)}
    data = _request('POST', '/estimate', {'product_ref': product_ref, 'days': days})
    count = data.get('estimated_reviews')
    if count is None:
        return {'state': 'unknown', 'estimated_reviews': None}
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return {'state': 'ok', 'estimated_reviews': count}


def submit(run, product_ref, days):
    from . import store_sdp01_adapter
    if is_synthetic_demo_ref(product_ref):
        return _store_llm_job(run, synthetic_demo_job(product_ref, days))
    if store_sdp01_adapter.get_substrate_mode() == 'sdp01_shadow_verify':
        scope, scope_hash = store_sdp01_adapter.build_operating_scope('user-sentiment-analysis', {'product_ref': product_ref, 'review_window_days': days})
        store_sdp01_adapter.run_shadow_probe('resolve', {'slice_kind': 'ReviewSlice', 'operating_scope': scope, 'operating_scope_sha256': scope_hash}, run=run, slug='user-sentiment-analysis')
    if not _engine_configured() and store_sdp01_adapter.substrate_live_ready('user-sentiment-analysis'):
        raw_in = run.engine.get('input') if isinstance(getattr(run, 'engine', None), dict) and isinstance(run.engine.get('input'), dict) else {}
        live_in = {k: raw_in[k] for k in store_sdp01_adapter.BRIDGE_OPTION_KEYS if k in raw_in and raw_in[k] is not None}
        live_in.update({'product_ref': product_ref, 'asin': _extract_asin(product_ref), 'review_window_days': days})
        try:
            payload = store_sdp01_adapter.execute_live_workflow('user-sentiment-analysis', run, live_in)
        except store_sdp01_adapter.AdapterError as exc:
            raise SentimentError(exc.code, retryable=exc.retryable, retry_after=exc.retry_after or None) from None
        return payload['job_id'] if payload.get('status') == 'accepted' else _store_llm_job(run, payload)
    if not _engine_configured() and _llm_configured():
        return _llm_submit(run, product_ref, days)
    data = _request('POST', '/jobs', {'request_id': f'{run.number}:attempt-{run.submit_attempts or 1}',
                                     'run_ref': run.number, 'product_ref': product_ref, 'days': days,
                                     'account_ref': account_ref(run.account)})
    job_id = data.get('job_id')
    if not isinstance(job_id, str) or not job_id or len(job_id) > 128:
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return job_id


def get_job(job_id):
    from . import store_sdp01_adapter
    if store_sdp01_adapter.is_bridge_job_id(job_id):
        try:
            polled = store_sdp01_adapter.poll_bridge_job(job_id, slug='user-sentiment-analysis')
        except store_sdp01_adapter.AdapterError as exc:
            raise SentimentError(exc.code, retryable=exc.retryable, retry_after=exc.retry_after or None) from None
        return polled
    if isinstance(job_id, str) and job_id.startswith('llm-'):
        job = _load_llm_job(job_id)
        if job is None:
            raise SentimentError('BAD_RESPONSE', retryable=False)
        return job
    data = _request('GET', '/jobs/' + job_id)
    status = data.get('status')
    if status not in ('queued', 'running', 'succeeded', 'failed', 'cancelled'):
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return data


def cancel(job_id):
    if isinstance(job_id, str) and (job_id.startswith('llm-') or job_id.startswith('sdp01-')):
        return {'job_id': job_id, 'status': 'cancelled'}
    return _request('POST', '/jobs/' + job_id + '/cancel', {})


def _csv_cell(value):
    text = str(value if value is not None else '')
    if text and text[0] in _CSV_DANGEROUS_PREFIX:
        return "'" + text
    return text


def _extract_asin(product_ref):
    text = str(product_ref or '').strip()
    if not text:
        return ''
    url_match = _ASIN_URL_RE.search(text)
    if url_match:
        return url_match.group(1).upper()
    upper = text.upper()
    if _ASIN_FULL_RE.fullmatch(upper):
        return upper
    match = _ASIN_RE.search(upper)
    return match.group(1) if match else upper


def _parse_review_date(raw):
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip().replace('Z', '+00:00')
    try:
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _load_local_reviews(product_ref, days, *, raise_if_missing=True, extra_asins=(), category_scope=None):
    corpus = getattr(settings, 'STORE_SENTIMENT_REVIEWS_CORPUS', None)
    records = None
    if isinstance(corpus, (list, tuple)):
        records = [row for row in corpus if isinstance(row, dict)]
    else:
        path_str = str(getattr(settings, 'STORE_SENTIMENT_REVIEWS_JSONL', '') or '').strip()
        if not path_str:
            if raise_if_missing:
                raise SentimentError('NOT_CONFIGURED', retryable=False)
            return None
        path = Path(path_str)
        if not path.is_file():
            if raise_if_missing:
                raise SentimentError('NOT_CONFIGURED', retryable=False)
            return None
        records = []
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
                    records.append(item)

    target_asin = _extract_asin(product_ref)
    target_asins = set()
    if target_asin:
        target_asins.add(target_asin)
    for extra in (extra_asins or ()):
        asin = _extract_asin(extra)
        if asin:
            target_asins.add(asin)
    scope_norm = str(category_scope or '').strip().lower()
    fallback_asin = target_asin or next(iter(sorted(target_asins)), '')
    cutoff = datetime.now(timezone.utc) - timedelta(days=int(days or 90))
    filtered = []
    for row in records:
        row_asin = str(row.get('asin') or '').strip().upper()
        row_scope = str(row.get('category') or row.get('category_scope') or '').strip().lower()
        if target_asins:
            if row_asin not in target_asins:
                continue
        elif scope_norm:
            if not row_scope or (scope_norm not in row_scope and row_scope not in scope_norm):
                continue
        else:
            continue
        body = str(row.get('text') or row.get('body') or '').strip()
        if not body:
            continue
        dt = _parse_review_date(row.get('date') or row.get('reviewed_at'))
        if dt is not None and dt < cutoff:
            continue
        rating = row.get('rating', 5)
        try:
            rating_num = float(rating)
        except (TypeError, ValueError):
            rating_num = 5.0
        filtered.append({
            'review_id': str(row.get('review_id') or row.get('id') or f'rev-{len(filtered) + 1}'),
            'rating': rating_num,
            'date': str(row.get('date') or row.get('reviewed_at') or ''),
            'text': body[:800],
            'source_url': str(row.get('url') or row.get('source_url') or f'https://www.amazon.com/dp/{fallback_asin}'),
        })
    return filtered


def _stratified_sample(reviews, max_items=60):
    if len(reviews) <= max_items:
        return list(reviews)
    step = len(reviews) / max_items
    return [reviews[int(i * step)] for i in range(max_items)]


def _chat_endpoint(base_url):
    clean = str(base_url or 'https://api.deepseek.com').rstrip('/')
    return clean + ('/chat/completions' if clean.endswith('/v1') else '/v1/chat/completions')


def _call_llm_coding(product_ref, days, sampled_reviews):
    import requests
    api_key = str(getattr(settings, 'STORE_SENTIMENT_LLM_API_KEY', '')).strip()
    base_url = getattr(settings, 'STORE_SENTIMENT_LLM_BASE_URL', 'https://api.deepseek.com') or 'https://api.deepseek.com'
    model = str(getattr(settings, 'STORE_SENTIMENT_LLM_MODEL', 'deepseek-chat') or 'deepseek-chat').strip()
    prompt_reviews = '\n'.join(
        f"[{row['review_id']}|rating={row['rating']}] {row['text'][:240]}"
        for row in sampled_reviews
    )
    payload = {
        'model': model,
        'temperature': 0.1,
        'response_format': {'type': 'json_object'},
        'messages': [
            {
                'role': 'system',
                'content': (
                    'You are a strict Amazon VOC sentiment analyst. Return valid JSON with keys: '
                    '"summary" (concise Chinese overview), '
                    '"topics" (array of objects with topic, sentiment [positive|neutral|negative], count, evidence_quote), '
                    '"insights" (array of objects with key, text).'
                ),
            },
            {
                'role': 'user',
                'content': f'Product: {product_ref}\nWindow days: {days}\nSampled reviews ({len(sampled_reviews)}):\n{prompt_reviews}',
            },
        ],
    }
    try:
        resp = requests.post(
            _chat_endpoint(base_url),
            json=payload,
            headers={'Authorization': 'Bearer ' + api_key, 'Content-Type': 'application/json'},
            timeout=getattr(settings, 'STORE_SENTIMENT_LLM_TIMEOUT', 20),
            allow_redirects=False,
        )
    except requests.RequestException:
        logger.warning('store_sentiment_llm_transport product=%s', _extract_asin(product_ref))
        raise SentimentError('TRANSPORT', retryable=True) from None
    if resp.status_code != 200:
        raise SentimentError('TRANSPORT' if resp.status_code >= 500 or resp.status_code == 429 else 'REJECTED',
                             retryable=resp.status_code in (429, 500, 502, 503, 504))
    try:
        body = resp.json()
        content = body['choices'][0]['message']['content']
        parsed = json.loads(content) if isinstance(content, str) else content
        if not isinstance(parsed, dict):
            raise ValueError('not dict')
    except (ValueError, KeyError, IndexError, TypeError):
        raise SentimentError('BAD_RESPONSE', retryable=True) from None
    usage = body.get('usage') if isinstance(body, dict) and isinstance(body.get('usage'), dict) else {}
    total_tokens = int(usage.get('total_tokens') or 0)
    return parsed, max(0, total_tokens * 2)


def _render_csv(headers, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_csv_cell(col) for col in row])
    return buf.getvalue()


def _llm_job_name(run):
    return f'{run.account.pk.hex}/{run.pk.hex}-llm-job.json'


def _store_llm_job(run, payload):
    from .store_runs import _write
    _write(_llm_job_name(run), json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    return f'llm-{run.number}'


def _load_llm_job(job_id):
    if not isinstance(job_id, str) or not job_id.startswith('llm-'):
        return None
    from .models import StoreRun
    from .store_runs import read_file
    number = job_id[4:]
    if not number:
        return None
    row = StoreRun.objects.select_related('account').filter(number=number).first()
    if row is None:
        return None
    content = read_file(_llm_job_name(row))
    if content is None:
        return None
    try:
        data = json.loads(content.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _llm_submit(run, product_ref, days):
    reviews = _load_local_reviews(product_ref, days, raise_if_missing=True)
    valid_count = len(reviews)
    if valid_count < 30:
        reviews_csv = _render_csv(['review_id', 'rating', 'date', 'source_url', 'text'],
                                  [(r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews])
        topics_csv = _render_csv(['topic', 'sentiment', 'count', 'evidence_quote'], [])
        report_md = f'# 用户情绪分析（样本不足）\n\n商品 `{_extract_asin(product_ref)}` 在近 {days} 天仅获取到 {valid_count} 条有效公开评论，低于 30 条交付门槛；本次运行不计费。\n'
        payload = {
            'status': 'succeeded',
            'valid_review_count': valid_count,
            'cost_micros': 0,
            'insights': [],
            'deliverables': {'report': report_md, 'reviews': reviews_csv, 'topics': topics_csv},
        }
        return _store_llm_job(run, payload)

    sampled = _stratified_sample(reviews)
    coded, cost_micros = _call_llm_coding(product_ref, days, sampled)
    topics = [t for t in (coded.get('topics') or []) if isinstance(t, dict)]
    insights = [{'key': str(i.get('key') or ''), 'text': str(i.get('text') or '')}
                for i in (coded.get('insights') or []) if isinstance(i, dict) and isinstance(i.get('key'), str)]
    summary = str(coded.get('summary') or f'基于 {valid_count} 条有效公开评论的情绪与主题编码分析。')
    lines = [f'# 用户情绪与主题分析报告 ({_extract_asin(product_ref)} · 近 {days} 天)', '', f'有效评论数：{valid_count}（分层抽样 {len(sampled)} 条进行主题编码）', '', '## 总体结论', '', summary, '', '## 核心主题分布', '']
    for topic in topics:
        lines.append(f"- **{topic.get('topic', '未命名主题')}** ({topic.get('sentiment', 'neutral')}, n={topic.get('count', 0)}): {topic.get('evidence_quote', '')}")
    report_md = '\n'.join(lines) + '\n'
    reviews_csv = _render_csv(
        ['review_id', 'rating', 'date', 'source_url', 'text'],
        [(r['review_id'], r['rating'], r['date'], r['source_url'], r['text']) for r in reviews],
    )
    topics_csv = _render_csv(
        ['topic', 'sentiment', 'count', 'evidence_quote'],
        [(t.get('topic', ''), t.get('sentiment', 'neutral'), t.get('count', 0), t.get('evidence_quote', '')) for t in topics],
    )
    payload = {
        'status': 'succeeded',
        'valid_review_count': valid_count,
        'cost_micros': cost_micros,
        'insights': insights,
        'deliverables': {'report': report_md, 'reviews': reviews_csv, 'topics': topics_csv},
    }
    return _store_llm_job(run, payload)


def _text_deliverables(data):
    files = data.get('deliverables')
    if not isinstance(files, dict):
        raise SentimentError('BAD_RESPONSE', retryable=True)
    result = {}
    for kind in KINDS:
        text = files.get(kind)
        if not isinstance(text, str) or not text.strip():
            raise SentimentError('BAD_RESPONSE', retryable=True)
        encoded = text.encode('utf-8')
        if len(encoded) > MAX_DELIVERABLE_BYTES:
            raise SentimentError('BAD_RESPONSE', retryable=True)
        result[kind] = encoded
    return result


def persist_deliverables(run, data):
    """Write the three seller-facing files and their rows; returns the kinds stored."""
    from .models import StoreDeliverable
    from .store_runs import _write
    contents = _text_deliverables(data)
    stored = []
    for kind in KINDS:
        content = contents[kind]
        name = f'{run.account.pk.hex}/{run.pk.hex}-{kind}'
        _write(name, content)
        StoreDeliverable.objects.update_or_create(
            run=run, kind=kind,
            defaults={'filename': FILENAMES[kind], 'content_type': CONTENT_TYPES[kind], 'size': len(content),
                      'sha256': hashlib.sha256(content).hexdigest(), 'storage_name': name})
        stored.append(kind)
    return stored


def record_ledger(run, endpoint, *, request_ref='', records_count=0, status='', cost_micros=0, detail=None):
    from .models import ExecutionLedger
    ExecutionLedger.objects.create(run=run, account=run.account, provider='sentiment-engine', endpoint=endpoint,
                                   request_ref=request_ref[:80], records_count=max(0, records_count or 0),
                                   status=status[:20], cost_micros=max(0, cost_micros or 0),
                                   detail=detail if isinstance(detail, dict) else {})
