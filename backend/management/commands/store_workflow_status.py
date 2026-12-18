"""Operator-only workflow status changes gated by 3-staff 5-gate official publish review."""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from backend import store_catalog
from backend.models import StoreWorkflow, StoreWorkflowAudit
from backend.store_v2_supply_admission import (
    OfficialReviewPublishRequiredError,
    verify_published_review_gate,
)


class Command(BaseCommand):
    help = (
        'Change a Sage Store workflow status; listing requires a published 3-staff '
        'StoreOfficialReviewRecord, while rollback to preparing is immediate.'
    )

    def add_arguments(self, parser):
        parser.add_argument('slug')
        parser.add_argument('status', choices=('preparing', 'listed'))
        parser.add_argument('--operator', required=True)
        parser.add_argument('--reason', required=True)
        parser.add_argument('--solution-version', default=None)
        parser.add_argument('--review-number', default=None)
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        workflow = StoreWorkflow.objects.filter(pk=options['slug']).first()
        if workflow is None:
            raise CommandError('WORKFLOW_NOT_FOUND')
        operator = options['operator'].strip()
        reason = options['reason'].strip()
        if not operator or not reason or len(operator) > 120 or len(reason) > 500:
            raise CommandError('INVALID_ARGUMENT')
        if workflow.status == options['status']:
            self.stdout.write(json.dumps({'workflow': workflow.slug, 'status': workflow.status,
                                          'changed': False}))
            return
        if options['status'] == 'listed':
            if store_catalog.PRICES.get(workflow.slug, (None, True))[1]:
                raise CommandError('PRICE_PLACEHOLDER: set the real price before listing this workflow')
            try:
                verify_published_review_gate(
                    workflow.slug,
                    solution_version=options.get('solution_version'),
                    review_number=options.get('review_number'),
                )
            except OfficialReviewPublishRequiredError as exc:
                raise CommandError(str(exc)) from exc
        if not options['confirm']:
            self.stdout.write(json.dumps({'workflow': workflow.slug, 'from_status': workflow.status,
                                          'to_status': options['status'], 'changed': False,
                                          'dry_run': True}))
            return
        with transaction.atomic():
            row = StoreWorkflow.objects.select_for_update().get(pk=workflow.pk)
            if row.status == options['status']:
                self.stdout.write(json.dumps({'workflow': row.slug, 'status': row.status,
                                              'changed': False}))
                return
            if options['status'] == 'listed':
                try:
                    verify_published_review_gate(
                        row.slug,
                        solution_version=options.get('solution_version'),
                        review_number=options.get('review_number'),
                    )
                except OfficialReviewPublishRequiredError as exc:
                    raise CommandError(str(exc)) from exc
            from_status = row.status
            row.status = options['status']
            row.status_changed_at = timezone.now()
            row.save(update_fields=['status', 'status_changed_at'])
            StoreWorkflowAudit.objects.create(workflow=row, from_status=from_status,
                                              to_status=row.status, operator=operator,
                                              reason=reason)
        self.stdout.write(json.dumps({'workflow': row.slug, 'from_status': from_status,
                                      'to_status': row.status, 'changed': True}))
