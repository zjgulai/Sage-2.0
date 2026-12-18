"""Controlled Wave-2 supply activation & instant circuit-breaker rollback CLI.

Usage:
  manage.py store_supply_activate <slug> <preparing|active|runnable|listed> \
    --operator <name> --reason <text> [--solution-version <ver>] [--review-number <ORV-...>] [--confirm]
"""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand, CommandError

from backend.store_v2_supply_admission import (
    OfficialReviewPublishRequiredError,
    execute_supply_state_transition,
)


class Command(BaseCommand):
    help = (
        'Activate a Wave-2 supply asset or StoreWorkflow only after 3-staff 5-gate '
        'store-official publish review, or roll back immediately to preparing.'
    )

    def add_arguments(self, parser):
        parser.add_argument('slug')
        parser.add_argument('status', choices=('preparing', 'active', 'runnable', 'listed'))
        parser.add_argument('--operator', required=True)
        parser.add_argument('--reason', required=True)
        parser.add_argument('--solution-version', default=None)
        parser.add_argument('--review-number', default=None)
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        try:
            result = execute_supply_state_transition(
                options['slug'],
                options['status'],
                operator=options['operator'],
                reason=options['reason'],
                solution_version=options.get('solution_version'),
                review_number=options.get('review_number'),
                confirm=bool(options.get('confirm')),
            )
        except OfficialReviewPublishRequiredError as exc:
            raise CommandError(str(exc)) from exc
        except LookupError as exc:
            raise CommandError(str(exc)) from exc
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(result, ensure_ascii=False))
