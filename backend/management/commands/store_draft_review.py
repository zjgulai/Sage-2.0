"""Operator review of Sage Store outward-copy drafts; only an approved draft can be copied or exported."""
import json

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from backend import store_drafts
from backend.models import StoreDraft


class Command(BaseCommand):
    help = ('List drafts waiting for review, or decide one: <draft_id> --ready|--reject '
            '--operator NAME --reason TEXT [--confirm]. Without --confirm nothing changes.')

    def add_arguments(self, parser):
        parser.add_argument('draft', nargs='?')
        parser.add_argument('--run', default='')
        parser.add_argument('--limit', type=int, default=50)
        parser.add_argument('--ready', action='store_true')
        parser.add_argument('--reject', action='store_true')
        parser.add_argument('--operator')
        parser.add_argument('--reason')
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        if not options['draft']:
            rows = StoreDraft.objects.select_related('run').filter(state='lvh_reviewing')
            if options['run']:
                rows = rows.filter(run__number=options['run'].strip().upper())
            limit = max(1, min(options['limit'], 500))
            self.stdout.write(json.dumps({'pending': [
                {'draft_id': str(row.pk), 'run': row.run.number, 'workflow': row.run.workflow_id,
                 'insight_key': row.insight_key, 'expert_id': row.expert_id, 'state': row.state,
                 'title': row.title, 'body': row.body, 'created_at': row.created_at.isoformat()}
                for row in rows.order_by('created_at')[:limit]]}, ensure_ascii=False))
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
