"""Operator desktop bearer revocation; dry-run until explicitly confirmed."""
import json
import os
import uuid

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from backend.desktop_auth import revoke_desktop_token
from backend.models import AuditEvent


class Command(BaseCommand):
    help = ('Revoke a desktop token by issuer + jti, or all tokens by issuer + subject. '
            '--reason is required; without --confirm nothing changes.')

    def add_arguments(self, parser):
        parser.add_argument('--issuer', default=os.environ.get('SAGE_DESKTOP_OIDC_ISSUER', '').strip())
        parser.add_argument('--subject', default='')
        parser.add_argument('--jti', default='')
        parser.add_argument('--reason')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument('--revoked-by-username', default='')

    def handle(self, *args, **options):
        values = {}
        for field, limit in (('issuer', 512), ('subject', 255), ('jti', 128), ('reason', 200)):
            raw = options.get(field) or ''
            if not isinstance(raw, str) or len(raw) > limit:
                raise CommandError(f'INVALID_ARGUMENT: --{field} exceeds {limit} characters')
            values[field] = raw.strip()
        if not values['issuer']:
            raise CommandError('INVALID_ARGUMENT: --issuer is required')
        if not (values['subject'] or values['jti']):
            raise CommandError('INVALID_ARGUMENT: --subject or --jti is required')
        if not values['reason']:
            raise CommandError('INVALID_ARGUMENT: --reason is required')
        actor = None
        username = options['revoked_by_username'].strip()
        if username:
            User = get_user_model()
            try:
                actor = User.objects.get(**{User.USERNAME_FIELD: username})
            except User.DoesNotExist as error:
                raise CommandError('INVALID_ARGUMENT: --revoked-by-username not found') from error
        now = timezone.now()
        output = {'dry_run': not options['confirm'], **values, 'revoked_before': now.isoformat()}
        if options['confirm']:
            with transaction.atomic():
                record = revoke_desktop_token(values['issuer'], values['subject'], jti=values['jti'],
                                              reason=values['reason'], now=now, revoked_by=actor)
                AuditEvent.objects.create(actor=actor, action='desktop.token_revoked', request_id=uuid.uuid4())
            output.update(revocation_id=str(record.pk), revoked_before=record.revoked_before.isoformat(),
                          audit_action='desktop.token_revoked')
        self.stdout.write(json.dumps(output, ensure_ascii=False))
