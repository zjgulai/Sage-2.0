"""Idempotent, auditable S-Q4 separation-of-duties (SoD) role governance CLI.

Synchronizes three least-privilege auth_group roles with strict SoD enforcement:
  - sage_ops     : consultation management & registration attribution read/export
  - sage_risk    : account deletion governance, audit inspection & billing issue triage
  - sage_finance : invoice management & refund financial approval

Default mode is --dry-run (zero DB writes). Pass --apply to persist groups,
exact permission sets, optional staff assignments, and an AuditEvent.
"""
from __future__ import annotations

import json
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from backend.models import AuditEvent

SQ4_ROLE_PERMISSIONS: dict[str, tuple[tuple[str, str], ...]] = {
    'sage_ops': (
        ('backend', 'manage_consultation'),
        ('backend', 'purge_consultation'),
        ('backend', 'view_registration_attribution'),
        ('backend', 'export_registration_attribution'),
    ),
    'sage_risk': (
        ('backend', 'manage_account_deletion'),
        ('backend', 'view_auditevent'),
        ('commerce', 'view_billingissue'),
        ('commerce', 'change_billingissue'),
        ('commerce', 'view_servicerefund'),
        ('commerce', 'view_creditrefund'),
    ),
    'sage_finance': (
        ('backend', 'manage_invoice'),
        ('commerce', 'view_servicerefund'),
        ('commerce', 'change_servicerefund'),
        ('commerce', 'view_creditrefund'),
        ('commerce', 'change_creditrefund'),
        ('commerce', 'view_billingissue'),
    ),
}

SQ4_GROUP_NAMES: tuple[str, ...] = tuple(SQ4_ROLE_PERMISSIONS.keys())

_ASSIGN_ARG_MAP: tuple[tuple[str, str], ...] = (
    ('assign_ops', 'sage_ops'),
    ('assign_risk', 'sage_risk'),
    ('assign_finance', 'sage_finance'),
)


def _perm_label(app_label: str, codename: str) -> str:
    return f'{app_label}.{codename}'


def _resolve_permissions() -> dict[str, list[Permission]]:
    resolved: dict[str, list[Permission]] = {}
    missing: list[str] = []
    for group_name, specs in SQ4_ROLE_PERMISSIONS.items():
        perms: list[Permission] = []
        for app_label, codename in specs:
            perm = Permission.objects.filter(
                content_type__app_label=app_label,
                codename=codename,
            ).select_related('content_type').first()
            if perm is None:
                missing.append(_perm_label(app_label, codename))
            else:
                perms.append(perm)
        resolved[group_name] = perms
    if missing:
        raise CommandError(f"MISSING_PERMISSIONS: {', '.join(sorted(missing))}")
    return resolved


def _resolve_staff_user(raw_ref: str, *, label: str):
    ref = (raw_ref or '').strip()
    if not ref or len(ref) > 150:
        raise CommandError(f'INVALID_USER_REF: {label}')
    user_model = get_user_model()
    query = Q(username__iexact=ref) | Q(email__iexact=ref)
    if ref.isdigit():
        query |= Q(pk=int(ref))
    matches = list(user_model.objects.filter(query).order_by('pk')[:2])
    if not matches:
        raise CommandError(f'USER_NOT_FOUND: {label}={ref}')
    if len(matches) > 1:
        raise CommandError(f'AMBIGUOUS_USER_REF: {label}={ref}')
    user = matches[0]
    if not user.is_active or not user.is_staff:
        raise CommandError(
            f'USER_NOT_ACTIVE_STAFF: {label} user_id={user.pk} requires is_active=True and is_staff=True'
        )
    return user


def _validate_sod_assignments(assignments: dict[str, list]):
    """Reject any user assigned to >= 2 conflicting SQ4 groups (in args or existing DB)."""
    user_to_group: dict[int, str] = {}
    for group_name, users in assignments.items():
        for user in users:
            prev = user_to_group.get(user.pk)
            if prev is not None and prev != group_name:
                raise CommandError(
                    f'SEPARATION_OF_DUTIES_VIOLATION: user_id={user.pk} cannot hold both {prev} and {group_name}'
                )
            user_to_group[user.pk] = group_name

    # Check against existing conflicting SQ4 group memberships in DB.
    if user_to_group:
        existing_groups = Group.objects.filter(name__in=SQ4_GROUP_NAMES).prefetch_related('user_set')
        for group in existing_groups:
            for member in group.user_set.all():
                target = user_to_group.get(member.pk)
                if target is not None and target != group.name:
                    raise CommandError(
                        f'SEPARATION_OF_DUTIES_VIOLATION: user_id={member.pk} already belongs to '
                        f'{group.name} and cannot be assigned to {target}'
                    )


def _assert_global_sq4_sod_invariant() -> None:
    """Verify no user in the database simultaneously holds >= 2 SQ4 groups."""
    memberships: dict[int, list[str]] = {}
    for group in Group.objects.filter(name__in=SQ4_GROUP_NAMES).prefetch_related('user_set'):
        for member in group.user_set.all():
            memberships.setdefault(member.pk, []).append(group.name)
    conflicts = {uid: sorted(groups) for uid, groups in memberships.items() if len(groups) > 1}
    if conflicts:
        detail = ', '.join(f'user_id={uid}:{groups}' for uid, groups in sorted(conflicts.items()))
        raise CommandError(f'SEPARATION_OF_DUTIES_VIOLATION: conflicting SQ4 memberships detected ({detail})')


class Command(BaseCommand):
    help = (
        'Idempotently bootstrap and verify the three S-Q4 SoD auth_group roles '
        '(sage_ops, sage_risk, sage_finance) with least-privilege permissions and AuditEvent logging.'
    )

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            '--dry-run',
            action='store_true',
            default=False,
            help='Preview exact group/permission/assignment diffs without writing to the database.',
        )
        mode.add_argument(
            '--apply',
            action='store_true',
            default=False,
            help='Persist groups, align exact permissions, apply assignments, and log an AuditEvent.',
        )
        parser.add_argument(
            '--assign-ops',
            action='append',
            default=[],
            metavar='USER_REF',
            help='Assign an active is_staff user (by ID, username, or email) to sage_ops.',
        )
        parser.add_argument(
            '--assign-risk',
            action='append',
            default=[],
            metavar='USER_REF',
            help='Assign an active is_staff user (by ID, username, or email) to sage_risk.',
        )
        parser.add_argument(
            '--assign-finance',
            action='append',
            default=[],
            metavar='USER_REF',
            help='Assign an active is_staff user (by ID, username, or email) to sage_finance.',
        )
        parser.add_argument(
            '--operator',
            default='',
            help='Optional active is_staff operator identifier recorded as AuditEvent.actor.',
        )

    def _collect_assignments(self, options) -> dict[str, list]:
        assignments: dict[str, list] = {name: [] for name in SQ4_GROUP_NAMES}
        for opt_key, group_name in _ASSIGN_ARG_MAP:
            seen_pks: set[int] = set()
            for raw_ref in options.get(opt_key) or []:
                user = _resolve_staff_user(raw_ref, label=f'--{opt_key.replace("_", "-")}')
                if user.pk not in seen_pks:
                    seen_pks.add(user.pk)
                    assignments[group_name].append(user)
        return assignments

    def _compute_plan(self, desired_perms: dict[str, list[Permission]], assignments: dict[str, list]) -> list[dict]:
        plan: list[dict] = []
        for group_name in SQ4_GROUP_NAMES:
            existing = Group.objects.filter(name=group_name).first()
            desired_labels = sorted(
                _perm_label(p.content_type.app_label, p.codename) for p in desired_perms[group_name]
            )
            if existing is None:
                current_labels: list[str] = []
                existing_member_ids: set[int] = set()
            else:
                current_labels = sorted(
                    _perm_label(p.content_type.app_label, p.codename)
                    for p in existing.permissions.select_related('content_type').all()
                )
                existing_member_ids = set(existing.user_set.values_list('pk', flat=True))
            add_perms = sorted(set(desired_labels) - set(current_labels))
            remove_perms = sorted(set(current_labels) - set(desired_labels))
            assign_user_ids = [u.pk for u in assignments[group_name] if u.pk not in existing_member_ids]
            already_assigned_ids = [u.pk for u in assignments[group_name] if u.pk in existing_member_ids]
            plan.append({
                'group': group_name,
                'exists': existing is not None,
                'desired_permissions': desired_labels,
                'add_permissions': add_perms,
                'remove_permissions': remove_perms,
                'assign_user_ids': assign_user_ids,
                'already_assigned_user_ids': already_assigned_ids,
                'changed': (existing is None) or bool(add_perms or remove_perms or assign_user_ids),
            })
        return plan

    def handle(self, *args, **options):
        apply_changes = bool(options['apply'])
        operator = None
        if (options.get('operator') or '').strip():
            operator = _resolve_staff_user(options['operator'], label='--operator')

        desired_perms = _resolve_permissions()
        assignments = self._collect_assignments(options)
        _validate_sod_assignments(assignments)
        _assert_global_sq4_sod_invariant()

        if not apply_changes:
            plan = self._compute_plan(desired_perms, assignments)
            self.stdout.write(json.dumps({
                'dry_run': True,
                'applied': False,
                'groups': plan,
            }, ensure_ascii=False))
            return

        event_uuid = uuid.uuid4()
        with transaction.atomic():
            # Re-verify inside atomic transaction so any conflict rolls back the entire batch.
            desired_perms = _resolve_permissions()
            assignments = self._collect_assignments(options)
            _validate_sod_assignments(assignments)
            _assert_global_sq4_sod_invariant()

            plan_before = self._compute_plan(desired_perms, assignments)
            applied_groups: list[dict] = []
            for entry in plan_before:
                group_name = entry['group']
                group, created = Group.objects.get_or_create(name=group_name)
                group.permissions.set(desired_perms[group_name])
                for user in assignments[group_name]:
                    user.groups.add(group)
                applied_groups.append({
                    **entry,
                    'created': created,
                    'member_count': group.user_set.count(),
                })

            _assert_global_sq4_sod_invariant()
            AuditEvent.objects.create(
                actor=operator,
                account=None,
                action='governance.sq4_roles.applied',
                request_id=event_uuid,
            )

        self.stdout.write(json.dumps({
            'dry_run': False,
            'applied': True,
            'event_id': str(event_uuid),
            'operator_id': operator.pk if operator is not None else None,
            'groups': applied_groups,
        }, ensure_ascii=False))
