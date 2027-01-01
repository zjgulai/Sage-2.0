"""Fail-closed 3-staff 5-gate batch admission CLI for declarative workflow packs.

Usage:
  manage.py store_workflow_batch_admit \
    --submitter-id <id> --verifier-id <id> --decider-id <id> \
    (--all-workflow-packs | [--batch <name>] [--slugs w1,w2]) [--dry-run | --confirm] [--resume]
"""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand, CommandError

from backend.store_v2_workflow_packs import get_workflow_pack_roster_internal
from backend.store_workflow_batch_admission import (
    BatchAdmissionError,
    parse_slug_list,
    run_workflow_batch_admission,
)


class Command(BaseCommand):
    help = (
        'Batch-admit declarative workflow packs through 3-staff Separation of Duties '
        'and all 5 hard admission gates (defaults to --dry-run unless --confirm).'
    )

    def add_arguments(self, parser):
        parser.add_argument('--submitter-id', type=int, required=True)
        parser.add_argument('--verifier-id', type=int, required=True)
        parser.add_argument('--decider-id', type=int, required=True)
        parser.add_argument('--slugs', default='')
        parser.add_argument('--batch', default='')
        parser.add_argument('--all-workflow-packs', action='store_true')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument('--resume', action='store_true')

    def handle(self, *args, **options):
        if options.get('dry_run') and options.get('confirm'):
            raise CommandError('INVALID_ARGUMENT: cannot pass both --dry-run and --confirm')
        raw_slugs = str(options.get('slugs') or '').strip()
        batch_name = str(options.get('batch') or '').strip()
        all_packs = bool(options.get('all_workflow_packs'))
        if (all_packs and (raw_slugs or batch_name)) or not (all_packs or raw_slugs or batch_name):
            raise CommandError('INVALID_ARGUMENT: specify --all-workflow-packs, or --batch and/or --slugs')

        try:
            roster = get_workflow_pack_roster_internal()
            if all_packs:
                slugs = sorted(roster.keys())
            else:
                slugs = []
                if batch_name:
                    matched = sorted(k for k, v in roster.items() if v.get('batch') == batch_name)
                    if not matched:
                        raise CommandError(f'UNKNOWN_BATCH: no workflow packs matched batch {batch_name!r}')
                    slugs.extend(matched)
                if raw_slugs:
                    slugs.extend(s for s in parse_slug_list(raw_slugs) if s not in slugs)
            dry_run = not bool(options.get('confirm'))
            receipt = run_workflow_batch_admission(
                slugs,
                submitter_id=options['submitter_id'],
                verifier_id=options['verifier_id'],
                decider_id=options['decider_id'],
                dry_run=dry_run,
                resume=bool(options.get('resume')),
            )
        except BatchAdmissionError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(receipt, ensure_ascii=False))
        if not receipt.get('ok'):
            failed_codes = [
                f"{r.get('slug')}:{r.get('error_code')}"
                for r in receipt.get('results', ())
                if r.get('error_code')
            ]
            raise CommandError(f"BATCH_ADMISSION_FAILED: {', '.join(failed_codes)}")
