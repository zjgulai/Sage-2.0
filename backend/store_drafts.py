"""Outward-copy drafts for the five insight handoffs (A6).

Four of the five handoffs produce seller-facing copy and must pass 律衡 AGT-043
review before copy/export. The echo handoff points at the batch-transfer guard
(AGT-018) and is not review-gated here.

State is a real persisted fact: drafting -> lvh_reviewing -> reviewed_ready.
Only reviewed_ready may leave the product; the guard is server-side, so a client
claim never unlocks copy/export.
"""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from .models import StoreDraft

HANDOFFS = (
    {'key': 'assortment', 'expert_id': 'AGT-022', 'expert_name': '觅位', 'label': '选品机会', 'gated': True},
    {'key': 'narrative', 'expert_id': 'AGT-030', 'expert_name': '叙事', 'label': '品牌叙事', 'gated': True},
    {'key': 'competitor', 'expert_id': 'AGT-039', 'expert_name': '同行', 'label': '竞品对照', 'gated': True},
    {'key': 'echo', 'expert_id': 'AGT-038', 'expert_name': '回声', 'label': '评论回声', 'gated': False},
    {'key': 'market', 'expert_id': 'AGT-021', 'expert_name': '北辰', 'label': '市场方向', 'gated': True},
)
GATED = tuple(item for item in HANDOFFS if item['gated'])
REVIEW_TITLE = '宣称风险提示'


class DraftError(Exception):
    """REVIEW_REQUIRED / NOT_FOUND / INPUT_INVALID."""

    def __init__(self, code, status, message):
        super().__init__(code)
        self.code, self.status, self.message = code, status, message


def ensure_for_run(run):
    """Create the gated drafts from the run's insights; echo creates none."""
    insights = run.engine.get('insights') if isinstance(run.engine, dict) else None
    if not isinstance(insights, list):
        return []
    by_key = {item.get('key'): item for item in insights if isinstance(item, dict)}
    created = []
    for handoff in GATED:
        insight = by_key.get(handoff['key'])
        if insight is None:
            continue
        body = insight.get('text') if isinstance(insight.get('text'), str) else ''
        draft, _ = StoreDraft.objects.get_or_create(
            run=run, insight_key=handoff['key'],
            defaults={'expert_id': handoff['expert_id'], 'title': REVIEW_TITLE, 'body': body,
                      'state': 'lvh_reviewing'})
        created.append(draft)
    return created


def drafts_for_run(run):
    return list(run.drafts.order_by('created_at'))


def start_review(draft):
    """drafting -> lvh_reviewing. Already reviewed drafts stay put."""
    if draft.state == 'drafting':
        draft.state = 'lvh_reviewing'
        draft.save(update_fields=['state', 'updated_at'])
    return draft


def review_verdict(draft, verdict, *, operator='', note=''):
    """Internal reviewer verdict: only `ready` unlocks copy/export.

    Only a draft still in review can be decided, so a rejected draft cannot be
    approved and an approved one cannot be pulled back without a new review.
    """
    if verdict not in ('ready', 'rejected'):
        raise DraftError('INPUT_INVALID', 422, '复核结论只能是通过或退回。')
    with transaction.atomic():
        locked = StoreDraft.objects.select_for_update().get(pk=draft.pk)
        if locked.state != 'lvh_reviewing':
            raise DraftError('DRAFT_NOT_IN_REVIEW', 409, '这份草稿不在复核中，不能给出复核结论。')
        locked.state = 'reviewed_ready' if verdict == 'ready' else 'drafting'
        locked.reviewed_by, locked.review_note, locked.reviewed_at = operator[:120], note, timezone.now()
        locked.save(update_fields=['state', 'reviewed_by', 'review_note', 'reviewed_at', 'updated_at'])
    return locked


def copy_or_export(run, draft_id, action):
    """The hard gate: anything but reviewed_ready is 403 REVIEW_REQUIRED."""
    draft = run.drafts.filter(pk=draft_id).first()
    if draft is None:
        raise DraftError('NOT_FOUND', 404, '没有找到这份草稿。')
    if draft.state != 'reviewed_ready':
        raise DraftError('REVIEW_REQUIRED', 403, '对外文案还没通过复核，暂不能复制或导出。')
    if action not in ('copy', 'export'):
        raise DraftError('NOT_FOUND', 404, '没有这个操作。')
    return {'draft_id': str(draft.pk), 'title': draft.title, 'body': draft.body,
            'expert_id': draft.expert_id, 'state': draft.state}


def draft_dict(draft):
    return {'draft_id': str(draft.pk), 'insight_key': draft.insight_key, 'expert_id': draft.expert_id,
            'state': draft.state, 'title': draft.title, 'body': draft.body if draft.state == 'reviewed_ready' else '',
            'can_copy': draft.state == 'reviewed_ready'}
