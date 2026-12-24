"""Desktop governance contracts for the SageOS 2.7 desktop shell.

This app is deliberately independent from the historical `workbench` app: it owns its
own migration lineage (`desktop_governance.0001_initial`) so a future merge of the
billing-accounts branch cannot collide with `workbench/migrations/0001_initial.py`.

The models keep the desktop contract's truth separation:
  * one connector instance per `(account, connector_type, external_account_id)`;
  * five product states split across configuration / authorization / runtime;
  * six ownership layers with exact-layer membership (permission never bubbles upward);
  * `document_count` is nullable because "unknown" is not zero;
  * a workflow reference stores only its slug, inputs and optional threshold — a
    per-run cost cap is physically absent from this schema.
"""
import uuid

from django.conf import settings
from django.db import models


KNOWLEDGE_SCOPES = (
    'personal',
    'org',
    'business_domain',
    'business_scenario',
    'company',
    'sage_pack',
)
SCOPE_ALIASES = {
    'mine': 'personal',
    'domain': 'business_domain',
    'scenario': 'business_scenario',
}
BUSINESS_DOMAINS = (
    '经营与组织',
    '产品与创新',
    '供应与履约',
    '渠道经营',
    '品牌与增长',
    '服务与体验',
    '财务与合规',
    '数据与AI运行',
)
ACCESS_TIERS = ('retrieve', 'cite_external', 'write')
STEP_KEYS = (
    'save_connection',
    'verify_auth',
    'register_kb',
    'validate_range',
    'bind_expert',
    'verify_runtime',
)


def _choices(values):
    return [(value, value) for value in values]


class ConnectorConnection(models.Model):
    """One real connector instance. Renaming never changes the target service."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='desktop_connectors')
    connector_type = models.CharField(max_length=40)
    external_account_id = models.CharField(max_length=120)
    connection_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    display_name = models.CharField(max_length=120)
    config_state = models.CharField(max_length=20, default='saved',
                                    choices=_choices(('saved', 'pending_restart')))
    auth_state = models.CharField(max_length=20, default='unauthorized',
                                  choices=_choices(('authorized', 'reauth_required',
                                                    'unauthorized', 'revoked')))
    runtime_state = models.CharField(max_length=28, default='unavailable',
                                     choices=_choices(('verified_active',
                                                       'running_legacy_config',
                                                       'unavailable')))
    permission_tier = models.CharField(max_length=16, default='read_only',
                                       choices=_choices(('read_only', 'draft_write', 'execute')))
    verified_account_summary = models.CharField(max_length=200, null=True, blank=True)
    bound_knowledge_base_ids = models.JSONField(default=list, blank=True)
    # Impact projections persisted by the service that owns the binding fact. The desktop
    # merges its own local expert bindings; these fields are the server-side half.
    affected_expert_ids = models.JSONField(default=list, blank=True)
    affected_workflow_slugs = models.JSONField(default=list, blank=True)
    revocation_endpoint = models.URLField(max_length=500, blank=True, default='')
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['account', 'connector_type', 'external_account_id'],
            name='desktop_connector_instance_unique')]
        ordering = ['-created_at', '-id']


class KnowledgeBase(models.Model):
    """Six-layer knowledge ownership with an optional connector-derived range."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='desktop_knowledge_bases')
    base_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=120)
    scope = models.CharField(max_length=20, choices=_choices(KNOWLEDGE_SCOPES))
    # personal -> user id; org/company -> account id; domain/scenario -> owner id;
    # sage_pack -> the literal 'sage_pack'.
    owner_ref = models.CharField(max_length=120, blank=True, default='')
    access_tiers = models.JSONField(default=list, blank=True)
    source_range_json = models.JSONField(default=dict, blank=True)
    document_count = models.PositiveIntegerField(null=True, blank=True)
    connector = models.ForeignKey(ConnectorConnection, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name='knowledge_bases')
    connector_removed_reason = models.CharField(max_length=60, blank=True, default='')
    connector_removed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']


class KnowledgeResource(models.Model):
    """One addressable document / container inside a knowledge base."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    knowledge_base = models.ForeignKey(KnowledgeBase, on_delete=models.CASCADE,
                                       related_name='resources')
    external_id = models.CharField(max_length=160)
    container_id = models.CharField(max_length=160, blank=True, default='')
    label = models.CharField(max_length=200)
    is_dynamic_container = models.BooleanField(default=False)
    excerpt = models.TextField(blank=True, default='')

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['knowledge_base', 'external_id'],
            name='desktop_knowledge_resource_unique')]


class GovernanceDepartment(models.Model):
    """A department maps to exactly one of the eight business domains."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='governance_departments')
    name = models.CharField(max_length=60)
    business_domain_id = models.CharField(max_length=40, choices=_choices(BUSINESS_DOMAINS))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['account', 'name'],
                                               name='desktop_department_name_unique')]


class DepartmentMember(models.Model):
    """Inherited domain membership: a department member belongs to its domain."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(GovernanceDepartment, on_delete=models.CASCADE,
                                   related_name='members')
    membership = models.ForeignKey('backend.Membership', on_delete=models.PROTECT,
                                   related_name='governance_department_memberships')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['department', 'membership'],
                                               name='desktop_department_member_unique')]


class DepartmentDomainMember(models.Model):
    """Manual cross-domain append. The inherited domain is not removed."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(GovernanceDepartment, on_delete=models.CASCADE,
                                   related_name='cross_domain_members')
    membership = models.ForeignKey('backend.Membership', on_delete=models.PROTECT,
                                   related_name='governance_cross_domain_memberships')
    business_domain_id = models.CharField(max_length=40, choices=_choices(BUSINESS_DOMAINS))

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['department', 'membership', 'business_domain_id'],
            name='desktop_cross_domain_member_unique')]


class BusinessScenarioMember(models.Model):
    """Store scenario membership. No periodic review (E14): the row is the fact."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='business_scenario_members')
    membership = models.ForeignKey('backend.Membership', on_delete=models.PROTECT,
                                   related_name='business_scenario_memberships')
    scenario_id = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['account', 'membership', 'scenario_id'],
            name='desktop_business_scenario_member_unique')]


class WorkflowRef(models.Model):
    """A cloud-side `workflow_ref` record. No per-run cost cap column exists."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='desktop_workflow_refs')
    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name='+')
    workflow_slug = models.CharField(max_length=64)
    inputs = models.JSONField(default=dict, blank=True)
    threshold = models.JSONField(null=True, blank=True)
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']


class OperationRecord(models.Model):
    """One in-object operation with separable steps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operation_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='desktop_operations')
    object_kind = models.CharField(max_length=20, choices=_choices(('connector', 'knowledge')))
    object_ref = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


class OperationStep(models.Model):
    """`unknown_timeout` can only be reconciled; it never rebuilds the object."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operation = models.ForeignKey(OperationRecord, on_delete=models.CASCADE,
                                  related_name='steps')
    step_key = models.CharField(max_length=32, choices=_choices(STEP_KEYS))
    state = models.CharField(max_length=20, default='pending',
                             choices=_choices(('succeeded', 'failed', 'pending',
                                               'unknown_timeout')))
    retained_object_summary = models.CharField(max_length=240, blank=True, default='')
    retryable_single_step = models.BooleanField(default=False)
    reason_code = models.CharField(max_length=80, blank=True, default='')
    attempts = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['operation', 'step_key'],
                                               name='desktop_operation_step_unique')]


DUTY_SLOT_EVENT_TYPES = (
    'slot_defined',
    'candidate_bound',
    'candidate_unbound',
    'slot_retired',
)
CANDIDATE_ASSET_KINDS = (
    'workflow',
    'workbench',
    'skill',
    'knowledge_base',
    'extension_package',
    'tool_service',
    'bundle',
)
CANDIDATE_ADMISSION_STATES = (
    'draft',
    'verified',
    'published',
    'superseded',
    'withdrawn',
)
COMPETENCY_EVIDENCE_KINDS = (
    'd64_synthetic_benchmark',
    'a6_compliance_audit',
    'schema_abi_contract',
    'd04_05_redaction_proof',
)
COMPETENCY_VERDICTS = ('passed', 'failed', 'undetermined')


class ImmutableGovernanceQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')

    def delete(self):
        raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')


class ImmutableGovernanceModel(models.Model):
    """Append-only governance ledger base; ORM updates and deletes are locked."""

    objects = ImmutableGovernanceQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        db_alias = self._state.db or 'default'
        if not self._state.adding or (
                self.pk and type(self).objects.using(db_alias).filter(pk=self.pk).exists()):
            raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')
        if args or kwargs.get('force_update') or kwargs.get('update_fields') is not None:
            raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')
        kwargs['force_insert'] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('IMMUTABLE_GOVERNANCE_LEDGER')


class DutySlotEvent(ImmutableGovernanceModel):
    """Append-only duty slot event stream owned by the control-plane governance domain."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey('backend.BillingAccount', on_delete=models.PROTECT,
                                related_name='desktop_duty_slot_events')
    slot_id = models.UUIDField()
    sequence_no = models.PositiveIntegerField()
    business_domain_id = models.CharField(max_length=40, choices=_choices(BUSINESS_DOMAINS))
    event_type = models.CharField(max_length=32, choices=_choices(DUTY_SLOT_EVENT_TYPES))
    operating_scope_json = models.JSONField(default=dict)
    operating_scope_sha256 = models.CharField(max_length=64)
    bound_candidate_ref = models.CharField(max_length=80, blank=True, default='')
    prev_event_hash = models.CharField(max_length=64, blank=True, default='')
    event_hash = models.CharField(max_length=64, unique=True)
    actor_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name='+')
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sequence_no', 'id']
        constraints = [models.UniqueConstraint(
            fields=['account', 'slot_id', 'sequence_no'],
            name='desktop_duty_slot_seq_unique')]


# Wave 2 migration registry: PostgreSQL `BEFORE TRUNCATE` statement triggers for
# `desktop_governance_dutyslotevent` (plus the other UD-04 ledger tables) are
# registered for Wave 2 because TRUNCATE bypasses row-level BEFORE UPDATE/DELETE
# triggers; SQLite has no TRUNCATE statement and relies on its DELETE triggers.

def validate_duty_slot_event_chain(events) -> tuple[bool, str]:
    """Verify `prev_event_hash` / `sequence_no` continuity for one slot stream.

    Returns `(ok, reason_code)`; `reason_code` is empty when the chain is intact.
    """
    ordered = sorted(events, key=lambda event: (event.sequence_no, str(event.id)))
    previous_hash = ''
    previous_seq = None
    for index, event in enumerate(ordered):
        seq = event.sequence_no
        if not isinstance(seq, int) or seq <= 0:
            return False, 'DUTY_SLOT_CHAIN_SEQUENCE_INVALID'
        if previous_seq is not None and seq != previous_seq + 1:
            return False, 'DUTY_SLOT_CHAIN_SEQUENCE_GAP'
        if index == 0:
            if event.prev_event_hash != '':
                return False, 'DUTY_SLOT_CHAIN_FIRST_PREV_HASH_NON_EMPTY'
        elif event.prev_event_hash != previous_hash:
            return False, 'DUTY_SLOT_CHAIN_PREV_HASH_MISMATCH'
        if not isinstance(event.event_hash, str) or len(event.event_hash) != 64:
            return False, 'DUTY_SLOT_CHAIN_EVENT_HASH_INVALID'
        previous_hash = event.event_hash
        previous_seq = seq
    return True, ''


def verify_duty_slot_event_chain(account_id, slot_id) -> tuple[bool, str]:
    """Query one `(account, slot_id)` stream in sequence order and verify its hash chain."""
    events = DutySlotEvent.objects.filter(
        account_id=account_id, slot_id=slot_id).order_by('sequence_no', 'id')
    return validate_duty_slot_event_chain(list(events))


class CapabilityCandidateRecord(ImmutableGovernanceModel):
    """Append-only capability candidate admission snapshot projected read-only to Store."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    candidate_ref = models.CharField(max_length=80)
    asset_kind = models.CharField(max_length=24, choices=_choices(CANDIDATE_ASSET_KINDS))
    slug = models.CharField(max_length=64)
    capability_standard_version = models.CharField(max_length=32)
    solution_release_version = models.CharField(max_length=32)
    engine_interface_version = models.CharField(max_length=32)
    admission_state = models.CharField(max_length=20,
                                       choices=_choices(CANDIDATE_ADMISSION_STATES))
    manifest_sha256 = models.CharField(max_length=64)
    published_review_ref = models.CharField(max_length=32, blank=True, default='')
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at', '-id']
        constraints = [models.UniqueConstraint(
            fields=['candidate_ref', 'admission_state'],
            name='desktop_capability_candidate_state_unique')]


class CompetencyEvidenceRecord(ImmutableGovernanceModel):
    """Append-only competency verification evidence ledger."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    candidate_ref = models.CharField(max_length=80)
    evidence_kind = models.CharField(max_length=40,
                                     choices=_choices(COMPETENCY_EVIDENCE_KINDS))
    verdict = models.CharField(max_length=16, choices=_choices(COMPETENCY_VERDICTS))
    artifact_sha256 = models.CharField(max_length=64)
    public_summary_zh = models.CharField(max_length=300, blank=True, default='')
    public_summary_en = models.CharField(max_length=360, blank=True, default='')
    verifier_role = models.CharField(max_length=40)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at', '-id']
        constraints = [models.UniqueConstraint(
            fields=['candidate_ref', 'evidence_kind', 'artifact_sha256'],
            name='desktop_competency_evidence_unique')]
