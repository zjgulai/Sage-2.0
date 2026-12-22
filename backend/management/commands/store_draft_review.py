"""Operator review of Sage Store outward-copy drafts; only an approved draft can be copied or exported."""
import json
import uuid

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from backend import store_drafts
from backend.models import AuditEvent, StoreDraft
from backend.store_draft_precheck import check_draft_compliance

DEFAULT_AUTO_VERIFY_REASON = 'auto-verify-clean: zero forbidden terms and zero overreach claims'


def _clamp_limit(value):
    return max(1, min(value, 500))


class Command(BaseCommand):
    help = ('List drafts waiting for review with deterministic precheck, decide one: <draft_id> '
            '--ready|--reject --operator NAME --reason TEXT [--confirm], or batch verify clean '
            'drafts with --auto-verify-clean --operator NAME [--reason TEXT] [--confirm]. '
            'Without --confirm nothing changes.')

    def add_arguments(self, parser):
        parser.add_argument('draft', nargs='?')
        parser.add_argument('--run', default='')
        parser.add_argument('--limit', type=int, default=50)
        parser.add_argument('--ready', action='store_true')
        parser.add_argument('--reject', action='store_true')
        parser.add_argument('--operator')
        parser.add_argument('--reason')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument('--list-pending', action='store_true', dest='list_pending')
        parser.add_argument('--auto-verify-clean', action='store_true', dest='auto_verify_clean')

    def _pending_queryset(self, run):
        rows = StoreDraft.objects.select_related('run').filter(state='lvh_reviewing')
        if run:
            rows = rows.filter(run__number=run.strip().upper())
        return rows.order_by('created_at', 'pk')

    def _list_pending(self, options):
        rows = self._pending_queryset(options['run'])[:_clamp_limit(options['limit'])]
        self.stdout.write(json.dumps({'pending': [
            {'draft_id': str(row.pk), 'run': row.run.number, 'workflow': row.run.workflow_id,
             'insight_key': row.insight_key, 'expert_id': row.expert_id, 'state': row.state,
             'title': row.title, 'body': row.body, 'created_at': row.created_at.isoformat(),
             'precheck': check_draft_compliance(row)}
            for row in rows]}, ensure_ascii=False))

    def _handle_auto_verify_clean(self, options):
        operator = (options['operator'] or '').strip()
        if not operator or len(operator) > 120:
            raise CommandError('INVALID_ARGUMENT: --operator is required (max 120 characters)')
        reason = (options['reason'] or '').strip() or DEFAULT_AUTO_VERIFY_REASON
        confirm = bool(options['confirm'])
        rows = self._pending_queryset(options['run'])[:_clamp_limit(options['limit'])]
        auto_verified, needs_manual_review = [], []
        for draft in rows:
            precheck = check_draft_compliance(draft)
            if not precheck['clean']:
                needs_manual_review.append({
                    'draft_id': str(draft.pk), 'run': draft.run.number,
                    'insight_key': draft.insight_key, 'expert_id': draft.expert_id,
                    'state': draft.state, 'risk_flags': precheck['risk_flags'], 'precheck': precheck,
                })
                continue
            if confirm:
                try:
                    with transaction.atomic():
                        updated = store_drafts.review_verdict(draft, 'ready', operator=operator, note=reason)
                        AuditEvent.objects.create(
                            actor=None, account_id=draft.run.account_id,
                            action='store.draft_auto_verified', request_id=uuid.uuid4(),
                        )
                except store_drafts.DraftError:
                    conflict = {'clean': False, 'risk_flags': ['state_changed']}
                    needs_manual_review.append({
                        'draft_id': str(draft.pk), 'run': draft.run.number,
                        'insight_key': draft.insight_key, 'expert_id': draft.expert_id,
                        'state': draft.state, 'risk_flags': conflict['risk_flags'], 'precheck': conflict,
                    })
                    continue
                state = updated.state
            else:
                state = draft.state
            auto_verified.append({
                'draft_id': str(draft.pk), 'run': draft.run.number,
                'insight_key': draft.insight_key, 'expert_id': draft.expert_id,
                'state': state, 'precheck': precheck,
            })
        self.stdout.write(json.dumps({
            'mode': 'auto-verify-clean', 'dry_run': not confirm, 'operator': operator,
            'auto_verified': auto_verified, 'needs_manual_review': needs_manual_review,
            'counts': {'auto_verified': len(auto_verified), 'needs_manual_review': len(needs_manual_review)},
        }, ensure_ascii=False))

    def handle(self, *args, **options):
        has_draft_arg = options['draft'] is not None
        if options['auto_verify_clean']:
            if has_draft_arg or options['ready'] or options['reject'] or options['list_pending']:
                raise CommandError('INVALID_ARGUMENT: --auto-verify-clean cannot be combined with '
                                   'draft, --ready, --reject, or --list-pending')
            self._handle_auto_verify_clean(options)
            return
        if options['list_pending']:
            if has_draft_arg or options['ready'] or options['reject']:
                raise CommandError('INVALID_ARGUMENT: --list-pending cannot be combined with '
                                   'draft, --ready, or --reject')
            self._list_pending(options)
            return
        if not options['draft']:
            if options['ready'] or options['reject']:
                raise CommandError('INVALID_ARGUMENT: choose exactly one of --ready or --reject with a draft id')
            self._list_pending(options)
            return
        if options['ready'] == options['reject']:
            raise CommandError('INVALID_ARGUMENT: choose exactly one of --ready or --reject')
        operator = (options['operator'] or '').strip()
        reason = (options['reason'] or '').strip()
        if not operator or len(operator) > 120 or not reason:
            raise CommandError('INVALID_ARGUMENT: --operator and --reason are required')
        try:
            draft = StoreDraft.objects.select_related('run').filter(pk=options['draft'].strip()).first()
        except (ValueError, ValidationError):
            draft = None
        if draft is None:
            raise CommandError('DRAFT_NOT_FOUND')
        if draft.state != 'lvh_reviewing':
            raise CommandError(f'DRAFT_NOT_IN_REVIEW: state={draft.state}')
        verdict = 'ready' if options['ready'] else 'rejected'
        if not options['confirm']:
            self.stdout.write(json.dumps({'draft_id': str(draft.pk), 'run': draft.run.number, 'state': draft.state,
                                          'verdict': verdict, 'dry_run': True}))
            return
        try:
            draft = store_drafts.review_verdict(draft, verdict, operator=operator, note=reason)
        except store_drafts.DraftError as exc:
            raise CommandError(exc.code) from exc
        self.stdout.write(json.dumps({'draft_id': str(draft.pk), 'run': draft.run.number, 'state': draft.state,
                                      'reviewed_by': draft.reviewed_by}, ensure_ascii=False))
