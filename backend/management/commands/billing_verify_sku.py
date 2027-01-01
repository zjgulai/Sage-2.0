"""Staff-audited CLI to inspect, publish, or retire credits_verify_1c:1."""
from __future__ import annotations

import json
import os
from pathlib import Path
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from backend.commerce.models import ProductVersion
from backend.models import AuditEvent

VERIFY_SKU_CODE = 'credits_verify_1c'
VERIFY_SKU_VERSION = 1


def _resolve_staff_operator(raw_operator: str):
    operator = (raw_operator or '').strip()
    if not operator or len(operator) > 120:
        raise CommandError('OPERATOR_NOT_STAFF')
    matches = list(
        get_user_model()
        .objects.filter(is_active=True, is_staff=True)
        .filter(Q(username__iexact=operator) | Q(email__iexact=operator))[:2]
    )
    if len(matches) != 1:
        raise CommandError('OPERATOR_NOT_STAFF')
    return matches[0]


def _check_invariants(product: ProductVersion | None) -> ProductVersion:
    if product is None:
        raise CommandError('VERIFY_SKU_NOT_FOUND')
    if (
        product.code != VERIFY_SKU_CODE
        or product.version != VERIFY_SKU_VERSION
        or product.kind != 'credits'
        or product.audience != 'personal'
        or product.currency != 'CNY'
        or product.unit_amount_minor != 1
        or product.credits_quantity != '1'
    ):
        raise CommandError('VERIFY_SKU_INVARIANT_VIOLATION')
    return product


def _append_audit_jsonl(audit_path: Path, entry: dict) -> None:
    if audit_path.is_dir() or audit_path.is_symlink():
        raise CommandError('INVALID_AUDIT_LOG_PATH')
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(audit_path.parent, 0o700)
    line = (json.dumps(entry, ensure_ascii=False) + '\n').encode('utf-8')
    fd = os.open(audit_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)
    os.chmod(audit_path, 0o600)


class Command(BaseCommand):
    help = 'Inspect, publish, or retire the staff-only credits_verify_1c:1 verification SKU with audit logging.'

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--publish', action='store_true')
        mode.add_argument('--retire', action='store_true')
        mode.add_argument('--status', action='store_true')
        parser.add_argument('--operator', default='')
        parser.add_argument('--reason', default='billing_verify_sku CLI transition')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument(
            '--audit-log',
            default=str(Path(settings.STORE_FILE_ROOT) / 'audit' / 'billing_verify_sku.jsonl'),
        )

    def handle(self, *args, **options):
        sku_label = f'{VERIFY_SKU_CODE}:{VERIFY_SKU_VERSION}'
        if options['status']:
            product = _check_invariants(
                ProductVersion.objects.filter(code=VERIFY_SKU_CODE, version=VERIFY_SKU_VERSION).first()
            )
            self.stdout.write(json.dumps({
                'sku': sku_label,
                'state': product.state,
                'effective_at': product.effective_at.isoformat() if product.effective_at else None,
                'unit_amount_minor': product.unit_amount_minor,
                'credits_quantity': product.credits_quantity,
                'staff_only': True,
            }, ensure_ascii=False))
            return

        staff_user = _resolve_staff_operator(options['operator'])
        reason = (options['reason'] or '').strip()
        if not reason or len(reason) > 500:
            raise CommandError('INVALID_REASON')

        audit_path = Path(options['audit_log'])
        if audit_path.is_dir() or audit_path.is_symlink():
            raise CommandError('INVALID_AUDIT_LOG_PATH')

        target_state = 'published' if options['publish'] else 'retired'
        action = (
            'billing.verify_sku.published' if options['publish'] else 'billing.verify_sku.retired'
        )
        if options['dry_run']:
            product = _check_invariants(
                ProductVersion.objects.filter(code=VERIFY_SKU_CODE, version=VERIFY_SKU_VERSION).first()
            )
            self.stdout.write(json.dumps({
                'sku': sku_label,
                'action': action,
                'from_state': product.state,
                'to_state': target_state,
                'changed': product.state != target_state,
                'operator_id': staff_user.pk,
                'operator_username': staff_user.username,
                'reason': reason,
                'staff_only': True,
                'dry_run': True,
            }, ensure_ascii=False))
            return

        event_uuid = uuid.uuid4()
        now = timezone.now()
        with transaction.atomic():
            product = _check_invariants(
                ProductVersion.objects.select_for_update()
                .filter(code=VERIFY_SKU_CODE, version=VERIFY_SKU_VERSION)
                .first()
            )
            from_state = product.state
            changed = from_state != target_state
            if changed:
                product.state = target_state
                if target_state == 'published' and from_state == 'draft':
                    product.effective_at = now
                    product.save(update_fields=['state', 'effective_at'])
                else:
                    product.save(update_fields=['state'])
            AuditEvent.objects.create(
                actor=staff_user,
                account=None,
                action=action,
                request_id=event_uuid,
            )

        entry = {
            'timestamp': now.isoformat(),
            'event_id': str(event_uuid),
            'action': action,
            'sku': sku_label,
            'from_state': from_state,
            'to_state': target_state,
            'changed': changed,
            'operator_id': staff_user.pk,
            'operator_username': staff_user.username,
            'reason': reason,
            'staff_only': True,
        }
        _append_audit_jsonl(audit_path, entry)
        self.stdout.write(json.dumps({**entry, 'audit_log': str(audit_path)}, ensure_ascii=False))
