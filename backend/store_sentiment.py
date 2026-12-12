"""User-sentiment-analysis execution adapter (internal).

The engine is an internal HTTP service; it never receives seller cookies and the
seller never sees this contract. Deliverables are copied into StoreDeliverable,
while every provider call is written to ExecutionLedger for internal costing.

Without SAGE_STORE_SENTIMENT_ENGINE_URL / _KEY the workflow is honestly
unavailable: submit raises NOT_CONFIGURED and the run fails with a refund.
"""
from __future__ import annotations

import hashlib
import json
import logging
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger('sage')
MAX_DELIVERABLE_BYTES = 8 * 1024 * 1024
KINDS = ('report', 'reviews', 'topics')
CONTENT_TYPES = {'report': 'text/markdown; charset=utf-8', 'reviews': 'text/csv; charset=utf-8',
                 'topics': 'text/csv; charset=utf-8'}
FILENAMES = {'report': 'sentiment-report.md', 'reviews': 'reviews.csv', 'topics': 'topic-coding.csv'}


class SentimentError(Exception):
    """TRANSPORT / NOT_CONFIGURED / BAD_RESPONSE / engine error codes."""

    def __init__(self, code, retryable=False, retry_after=None):
        super().__init__(code)
        self.code, self.retryable, self.retry_after = code, retryable, retry_after


def configured():
    url = getattr(settings, 'STORE_SENTIMENT_ENGINE_URL', '')
    key = getattr(settings, 'STORE_SENTIMENT_ENGINE_KEY', '')
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    secure = parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost'))
    return bool(secure and parsed.hostname and isinstance(key, str) and len(key) >= 16)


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
    data = _request('POST', '/estimate', {'product_ref': product_ref, 'days': days})
    count = data.get('estimated_reviews')
    if count is None:
        return {'state': 'unknown', 'estimated_reviews': None}
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return {'state': 'ok', 'estimated_reviews': count}


def submit(run, product_ref, days):
    data = _request('POST', '/jobs', {'request_id': f'{run.number}:attempt-{run.submit_attempts or 1}',
                                     'run_ref': run.number, 'product_ref': product_ref, 'days': days,
                                     'account_ref': account_ref(run.account)})
    job_id = data.get('job_id')
    if not isinstance(job_id, str) or not job_id or len(job_id) > 128:
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return job_id


def get_job(job_id):
    data = _request('GET', '/jobs/' + job_id)
    status = data.get('status')
    if status not in ('queued', 'running', 'succeeded', 'failed', 'cancelled'):
        raise SentimentError('BAD_RESPONSE', retryable=True)
    return data


def cancel(job_id):
    return _request('POST', '/jobs/' + job_id + '/cancel', {})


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
