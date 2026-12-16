"""List Sage Store runs whose Credits hold stayed open after the run ended; --retry settles each again."""
import json

from django.core.management.base import BaseCommand

from backend import store_runs
from backend.models import StoreRun


class Command(BaseCommand):
    help = 'List ended Sage Store runs with a pending settlement; --retry tries each one again.'

    def add_arguments(self, parser):
        parser.add_argument('--retry', action='store_true')
        parser.add_argument('--limit', type=int, default=200)

    def handle(self, *args, **options):
        runs = list(StoreRun.objects.filter(state__in=store_runs.TERMINAL).exclude(settle_error='').order_by(
            'finished_at')[:max(1, min(options['limit'], 1000))])
        result = {'pending': [{
            'run_id': run.number, 'account': str(run.account_id), 'workflow': run.workflow_id, 'state': run.state,
            'settle_error': run.settle_error, 'reserved': run.reserved,
            'attempts': run.engine.get('settle_attempts', 0),
            'next_retry_at': run.next_sync_at.isoformat() if run.next_sync_at else None,
            'finished_at': run.finished_at.isoformat() if run.finished_at else None} for run in runs]}
        if options['retry']:
            result['settled'], result['still_pending'] = [], []
            for run in runs:
                closed = store_runs.retry_settlement(run.pk)
                result['settled' if closed else 'still_pending'].append(run.number)
        self.stdout.write(json.dumps(result, ensure_ascii=False))
