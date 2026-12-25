"""Idempotent fail-closed CLI to provision the 3 distinct is_staff review actors.

Usage:
  manage.py store_provision_review_staff \
    --submitted-by <username:email:display_name> \
    --verified-by <username:email:display_name> \
    --decided-by <username:email:display_name> \
    [--confirm]
"""

from __future__ import annotations

import json
import uuid

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from backend.models import AuditEvent

_ROLE_ARG_SPECS: tuple[tuple[str, str], ...] = (
    ('submitted_by', '--submitted-by'),
    ('verified_by', '--verified-by'),
    ('decided_by', '--decided-by'),
)


def _parse_staff_spec(role: str, raw: str) -> dict[str, str]:
    if not isinstance(raw, str):
        raise CommandError(f'INVALID_STAFF_SPEC: {role} must be a non-empty string')
    parts = raw.split(':')
    if len(parts) != 3:
        raise CommandError(
            f'INVALID_STAFF_SPEC: {role} must use format <username:email:display_name>'
        )
    username, email, display_name = (part.strip() for part in parts)
    if not username or not email or not display_name:
        raise CommandError(
            f'INVALID_STAFF_SPEC: {role} requires non-empty username, email, and display_name'
        )
    if any(ch.isspace() for ch in username) or len(username) > 150:
        raise CommandError(f'INVALID_STAFF_SPEC: {role} username is invalid')
    local_part, sep, domain_part = email.partition('@')
    if not sep or not local_part or not domain_part or any(ch.isspace() for ch in email) or len(email) > 254:
        raise CommandError(f'INVALID_STAFF_SPEC: {role} email must contain a valid @ address')
    if len(display_name) > 150:
        raise CommandError(f'INVALID_STAFF_SPEC: {role} display_name exceeds length limit')
    return {
        'role': role,
        'username': username,
        'email': email,
        'display_name': display_name,
    }


def _validate_pairwise_distinct(specs: list[dict[str, str]]) -> None:
    seen_usernames: dict[str, str] = {}
    seen_emails: dict[str, str] = {}
    for spec in specs:
        u_key = spec['username'].lower()
        e_key = spec['email'].lower()
        if u_key in seen_usernames:
            raise CommandError(
                f"SEPARATION_OF_DUTIES_VIOLATION: duplicate username across {seen_usernames[u_key]} and {spec['role']}"
            )
        if e_key in seen_emails:
            raise CommandError(
                f"SEPARATION_OF_DUTIES_VIOLATION: duplicate email across {seen_emails[e_key]} and {spec['role']}"
            )
        seen_usernames[u_key] = spec['role']
        seen_emails[e_key] = spec['role']


def _resolve_existing_users(specs: list[dict[str, str]]) -> list[tuple[dict[str, str], object | None]]:
    user_model = get_user_model()
    matched_pks: dict[int, str] = {}
    resolved: list[tuple[dict[str, str], object | None]] = []

    for spec in specs:
        by_username = list(user_model.objects.filter(username__iexact=spec['username']).order_by('pk')[:2])
        if len(by_username) > 1:
            raise CommandError(
                f"SEPARATION_OF_DUTIES_VIOLATION: multiple existing users match username for {spec['role']}"
            )
        existing = by_username[0] if by_username else None

        by_email = list(user_model.objects.filter(email__iexact=spec['email']).order_by('pk')[:2])
        for email_user in by_email:
            if existing is None or email_user.pk != existing.pk:
                raise CommandError(
                    f"SEPARATION_OF_DUTIES_VIOLATION: email for {spec['role']} conflicts with existing user_id={email_user.pk}"
                )

        if existing is not None:
            if existing.pk in matched_pks:
                raise CommandError(
                    f"SEPARATION_OF_DUTIES_VIOLATION: {matched_pks[existing.pk]} and {spec['role']} map to the same user"
                )
            matched_pks[existing.pk] = spec['role']

        resolved.append((spec, existing))

    return resolved


class Command(BaseCommand):
    help = (
        'Idempotently provision the 3 distinct is_staff actors for Sage Store official '
        'admission review (dry-run unless --confirm is passed; never sets plaintext passwords).'
    )

    def add_arguments(self, parser):
        for _, flag in _ROLE_ARG_SPECS:
            parser.add_argument(
                flag,
                required=True,
                help='Actor specification in format <username:email:display_name>',
            )
        parser.add_argument(
            '--confirm',
            action='store_true',
            default=False,
            help='Persist auth.User records and AuditEvent inside transaction.atomic().',
        )

    def handle(self, *args, **options):
        specs = [_parse_staff_spec(role, options[role]) for role, _ in _ROLE_ARG_SPECS]
        _validate_pairwise_distinct(specs)
        resolved = _resolve_existing_users(specs)

        if not options['confirm']:
            plan = {
                'dry_run': True,
                'confirmed': False,
                'roles': [
                    {
                        'role': spec['role'],
                        'username': spec['username'],
                        'email': spec['email'],
                        'display_name': spec['display_name'],
                        'action': 'update' if existing is not None else 'create',
                        'existing_user_id': existing.pk if existing is not None else None,
                    }
                    for spec, existing in resolved
                ],
            }
            self.stdout.write(json.dumps(plan, ensure_ascii=False))
            return

        user_model = get_user_model()
        with transaction.atomic():
            resolved_tx = _resolve_existing_users(specs)
            users = []
            role_summaries = []
            for spec, existing in resolved_tx:
                if existing is None:
                    user = user_model(
                        username=spec['username'],
                        email=spec['email'],
                        first_name=spec['display_name'],
                        is_active=True,
                        is_staff=True,
                    )
                    user.set_unusable_password()
                    user.save()
                    created = True
                else:
                    user = existing
                    user.email = spec['email']
                    user.first_name = spec['display_name']
                    user.is_active = True
                    user.is_staff = True
                    user.save(update_fields=['email', 'first_name', 'is_active', 'is_staff'])
                    created = False
                users.append(user)
                role_summaries.append({
                    'role': spec['role'],
                    'user_id': user.pk,
                    'username': user.username,
                    'email': user.email,
                    'display_name': user.first_name,
                    'is_staff': bool(user.is_staff),
                    'is_active': bool(user.is_active),
                    'has_usable_password': bool(user.has_usable_password()),
                    'created': created,
                })

            if len({u.pk for u in users}) != 3:
                raise CommandError(
                    'SEPARATION_OF_DUTIES_VIOLATION: provisioned review staff must have 3 distinct PKs'
                )

            AuditEvent.objects.create(
                actor=None,
                account=None,
                action='store.review_staff_provisioned',
                request_id=uuid.uuid4(),
            )

        self.stdout.write(
            json.dumps(
                {
                    'dry_run': False,
                    'confirmed': True,
                    'distinct_staff_count': len({u.pk for u in users}),
                    'roles': role_summaries,
                },
                ensure_ascii=False,
            )
        )
