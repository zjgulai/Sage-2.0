"""Fail-closed 3-staff 5-gate batch admission CLI for declarative skill packs.

Usage:
  manage.py store_skill_batch_admit \
    --submitter-id <id> --verifier-id <id> --decider-id <id> \
    (--slugs s1,s2 | --all-skill-packs) [--dry-run | --confirm] [--resume]
"""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand, CommandError

from backend.store_skill_batch_admission import (
    BatchAdmissionError,
    parse_slug_list,
    run_skill_batch_admission,
)
from backend.store_v2_skill_packs import get_skill_pack_roster_internal


class Command(BaseCommand):
    help = (
        'Batch-admit declarative skill packs through 3-staff Separation of Duties '
        'and all 5 hard admission gates (defaults to --dry-run unless --confirm).'
    )

    def add_arguments(self, parser):
        parser.add_argument('--submitter-id', type=int, required=True)
        parser.add_argument('--verifier-id', type=int, required=True)
        parser.add_argument('--decider-id', type=int, required=True)
        parser.add_argument('--slugs', default='')
        parser.add_argument('--all-skill-packs', action='store_true')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument('--resume', action='store_true')

    def handle(self, *args, **options):
        if options.get('dry_run') and options.get('confirm'):
            raise CommandError('INVALID_ARGUMENT: cannot pass both --dry-run and --confirm')
        raw_slugs = str(options.get('slugs') or '').strip()
        all_packs = bool(options.get('all_skill_packs'))
        if bool(raw_slugs) == all_packs:
            raise CommandError('INVALID_ARGUMENT: specify exactly one of --slugs or --all-skill-packs')

        try:
            slugs = (
                sorted(get_skill_pack_roster_internal().keys())
                if all_packs
                else parse_slug_list(raw_slugs)
            )
            dry_run = not bool(options.get('confirm'))
            receipt = run_skill_batch_admission(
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
