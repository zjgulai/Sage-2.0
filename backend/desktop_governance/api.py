"""Server-side desktop governance ports for SageOS 2.7.

Every route authenticates the desktop bearer and resolves the billing account from
`X-Billing-Account` against an active membership. The account is therefore an
authenticated fact, never a request-selected free string.

Scope filtering for external knowledge happens here, before any excerpt is
serialized. `usageProtocol` is rejected when present: it is a retrieval instruction,
not a server-side range filter.

Write routes authenticate the desktop bearer (`desktop.commerce.read` via
`SAGE_DESKTOP_OIDC_SCOPE`) and additionally require an active account role of
`owner` or `billing_admin` for account-level mutations; knowledge writes also
enforce the six-layer scope intersection.
"""
import ipaddress
import json
import math
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from ..desktop_auth import DesktopAuthError, authenticate_desktop_request
from ..models import AuditEvent, Membership
from .models import (
    ACCESS_TIERS,
    BUSINESS_DOMAINS,
    KNOWLEDGE_SCOPES,
    SCOPE_ALIASES,
    BusinessScenarioMember,
    ConnectorConnection,
    DepartmentDomainMember,
    DepartmentMember,
    GovernanceDepartment,
    KnowledgeBase,
    KnowledgeResource,
    OperationRecord,
    OperationStep,
    WorkflowRef,
)

MAX_BODY_BYTES = 64 * 1024
MAX_CONTAINER_REFS = 32
MAX_QUERY_CHARS = 400
MAX_PREVIEW_ITEMS = 20
COST_CAP_KEYS = {
    'max_cost', 'max_cost_per_run', 'cost_cap', 'cost_limit', 'max_credits',
    'budget', 'budget_cap', 'per_run_cap',
}
COST_CAP_NORMALIZED = {key.replace('_', '') for key in COST_CAP_KEYS}
WORKFLOW_SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')


def _refused(code, status=400, reason=None):
    body = {'state': 'refused', 'code': code}
    if reason:
        body['reason'] = reason
    return JsonResponse(body, status=status)


def _read_json(request):
    if request.method != 'POST':
        return None, _refused('desktop-method-not-allowed', 405)
    if (request.content_type or '').split(';', 1)[0].strip().lower() != 'application/json':
        return None, _refused('desktop-content-type-required', 415)
    declared = request.META.get('CONTENT_LENGTH')
    if declared not in (None, ''):
        try:
            if int(declared) > MAX_BODY_BYTES:
                return None, _refused('desktop-request-too-large', 413)
        except (TypeError, ValueError):
            return None, _refused('desktop-request-invalid')
    raw = request.read(MAX_BODY_BYTES + 1)
    if len(raw) > MAX_BODY_BYTES:
        return None, _refused('desktop-request-too-large', 413)
    try:
        value = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, _refused('desktop-request-invalid')
    if not isinstance(value, dict):
        return None, _refused('desktop-request-invalid')
    return value, None


GOVERNANCE_WRITE_SCOPE = 'desktop.governance.write'
GOVERNANCE_READ_SCOPE_FALLBACK = 'desktop.commerce.read'
GOVERNANCE_WRITE_SCOPE_SUNSET = '2027-03-21'


def _auth(request, *, write=False):
    from datetime import date
    from django.conf import settings

    if write:
        strict = bool(
            getattr(settings, 'DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT', False)
            or getattr(settings, 'SAGE_DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT', False)
        )
        past_sunset = timezone.now().date() > date.fromisoformat(GOVERNANCE_WRITE_SCOPE_SUNSET)
        accepted = (
            (GOVERNANCE_WRITE_SCOPE,)
            if (strict or past_sunset)
            else (GOVERNANCE_WRITE_SCOPE, GOVERNANCE_READ_SCOPE_FALLBACK)
        )
        user = authenticate_desktop_request(request, scope=accepted)
        token_scopes = getattr(request, 'desktop_token_scopes', set())
        if GOVERNANCE_WRITE_SCOPE not in token_scopes:
            request._sage_deprecation_warning = (
                f'{GOVERNANCE_READ_SCOPE_FALLBACK}-for-governance-write; sunset={GOVERNANCE_WRITE_SCOPE_SUNSET}'
            )
    else:
        user = authenticate_desktop_request(request)
    raw = (request.headers.get('X-Billing-Account') or '').strip()
    try:
        account_id = uuid.UUID(raw)
    except (ValueError, AttributeError):
        raise DesktopAuthError('ACCOUNT_CONTEXT_REQUIRED', 400)
    membership = Membership.objects.filter(
        account_id=account_id, user=user, is_active=True).select_related('account').order_by('pk').first()
    if membership is None:
        raise DesktopAuthError('ACCOUNT_FORBIDDEN', 403)
    return user, membership


def _guarded(handler):
    @csrf_exempt
    def view(request, *args, **kwargs):
        try:
            response = handler(request, *args, **kwargs)
        except DesktopAuthError as error:
            resp = _refused(error.code, error.status, error.reason)
            if error.retry_after is not None:
                resp['Retry-After'] = str(error.retry_after)
            return resp
        deprecation = getattr(request, '_sage_deprecation_warning', None)
        if deprecation:
            response['X-Sage-Deprecation-Warning'] = deprecation
        return response
    return view


def _account_id(membership):
    return str(membership.account_id)


def _require_manager(membership):
    if membership.role not in ('owner', 'billing_admin'):
        raise DesktopAuthError('ROLE_FORBIDDEN', 403)


def _record_governance_audit(user, membership, action, request=None):
    raw_rid = (request.headers.get('X-Request-Id') or '').strip() if request is not None else ''
    try:
        request_id = uuid.UUID(raw_rid)
    except (ValueError, AttributeError):
        request_id = uuid.uuid4()
    AuditEvent.objects.create(
        actor=user,
        account=membership.account,
        action=action[:60],
        request_id=request_id,
    )


def _scope_of(value):
    if not isinstance(value, str):
        return None
    scope = SCOPE_ALIASES.get(value, value)
    return scope if scope in KNOWLEDGE_SCOPES else None


def _actor_grants(user, membership):
    account = membership.account
    department_ids = list(DepartmentMember.objects.filter(
        membership=membership, department__account=account).values_list(
            'department_id', flat=True))
    domain_ids = set(GovernanceDepartment.objects.filter(
        id__in=department_ids).values_list('business_domain_id', flat=True))
    domain_ids.update(DepartmentDomainMember.objects.filter(
        membership=membership, department__account=account).values_list(
            'business_domain_id', flat=True))
    scenario_ids = set(BusinessScenarioMember.objects.filter(
        membership=membership, account=account).values_list('scenario_id', flat=True))
    return {
        'personal': str(user.pk),
        'org': str(account.pk),
        'business_domain': domain_ids,
        'business_scenario': scenario_ids,
        'company': str(account.pk),
    }


def _can_access(grants, base):
    if base.scope == 'sage_pack':
        return True
    if base.scope == 'personal':
        return base.owner_ref != '' and base.owner_ref == grants['personal']
    if base.scope in ('org', 'company'):
        return base.owner_ref != '' and base.owner_ref == grants[base.scope]
    if base.scope == 'business_domain':
        return base.owner_ref != '' and base.owner_ref in grants['business_domain']
    if base.scope == 'business_scenario':
        return base.owner_ref != '' and base.owner_ref in grants['business_scenario']
    return False


def _effective_tiers(base):
    tiers = [tier for tier in base.access_tiers if tier in ACCESS_TIERS]
    if base.scope == 'sage_pack':
        tiers = [tier for tier in tiers if tier != 'write']
    return tiers


def _has_tier(base, tier):
    return tier in _effective_tiers(base)


def _knowledge_base(membership, base_id):
    try:
        base_uuid = uuid.UUID(str(base_id))
    except (ValueError, AttributeError):
        return None
    return KnowledgeBase.objects.filter(account=membership.account,
                                        base_id=base_uuid).order_by('pk').first()


def _connector(membership, connection_id):
    try:
        conn_uuid = uuid.UUID(str(connection_id))
    except (ValueError, AttributeError):
        return None
    return ConnectorConnection.objects.filter(
        account=membership.account, connection_id=conn_uuid).order_by('pk').first()


def _step_payload(step):
    payload = {
        'operationId': str(step.operation.operation_id),
        'stepKey': step.step_key,
        'state': step.state,
        'retryableSingleStep': step.retryable_single_step,
    }
    if step.retained_object_summary:
        payload['retainedObjectSummary'] = step.retained_object_summary
    if step.reason_code:
        payload['reasonCode'] = step.reason_code
    return payload


def _operation(membership, kind, ref, step_key, state, retained='', retryable=False,
               reason=''):
    operation = OperationRecord.objects.create(
        account=membership.account, object_kind=kind, object_ref=str(ref))
    step = OperationStep.objects.create(
        operation=operation, step_key=step_key, state=state,
        retained_object_summary=retained[:240], retryable_single_step=retryable,
        reason_code=reason[:80])
    return operation, step


def _range_ids(source_range):
    raw = source_range.get('containerRefs') if isinstance(source_range, dict) else None
    if not isinstance(raw, list):
        return []
    ids = []
    for entry in raw:
        if isinstance(entry, dict) and isinstance(entry.get('externalId'), str):
            ids.append(entry['externalId'][:160])
    return ids


def _range_mode(source_range):
    mode = source_range.get('rangeMode') if isinstance(source_range, dict) else None
    return mode if mode in ('entire_connection', 'scoped_containers') else None


def _range_validation(source_range):
    value = source_range.get('validationState') if isinstance(source_range, dict) else None
    return value if value in ('pending', 'verified', 'inaccessible', 'unsupported',
                              'stale') else 'pending'


def _set_range(base, connection_id, mode, refs, validation):
    base.source_range_json = {
        'connectionId': str(connection_id),
        'rangeMode': mode,
        'containerRefs': refs,
        'validationState': validation,
    }
    base.save(update_fields=['source_range_json', 'updated_at'])


def _public_address(address):
    try:
        ip = ipaddress.ip_address(str(address))
    except ValueError:
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified)


def _host_addresses(host):
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({info[4][0] for info in infos if info and info[4]})


def _valid_revocation_endpoint(url):
    parsed = urllib.parse.urlparse(url or '')
    if parsed.scheme != 'https' or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host == 'localhost' or host.endswith('.local'):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        addresses = _host_addresses(host)
        return bool(addresses) and all(_public_address(address) for address in addresses)
    return _public_address(ip)


# STORE-35 / STORE-36: internal OIDC dynamic-revocation downgrade receipt policy.
# Revocation endpoints hosted on private / loopback / link-local / reserved addresses
# (e.g. an internal OIDC provider) stay isolated behind the SSRF boundary and are never
# dialled from the API process. `connector_revoke` commits the local revoke first and
# reports this explicit downgrade receipt when the remote leg is unreachable by policy,
# instead of treating the remote revoke as succeeded or fabricating a failure.
REMOTE_REVOKE_ISOLATED_POLICY = 'internal-oidc-dynamic-revoke-isolated'
REMOTE_REVOKE_UNAVAILABLE_RECEIPT = ('unavailable', 'remote-revoke-unavailable')


def _remote_revoke_is_isolated_internal(endpoint):
    """True when the revocation endpoint is intentionally isolated (SSRF boundary)."""
    return not _valid_revocation_endpoint(endpoint)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, 'redirect refused', headers, fp)


def _open_revoke(request):
    opener = urllib.request.build_opener(_NoRedirectHandler)
    return opener.open(request, timeout=5)


def _remote_revoke(endpoint, token):
    if _remote_revoke_is_isolated_internal(endpoint):
        return REMOTE_REVOKE_UNAVAILABLE_RECEIPT
    if token is None or token == '':
        return 'token-required', 'remote-revoke-token-required'
    data = urllib.parse.urlencode({'token': token, 'token_type_hint': 'access_token'}).encode('utf-8')
    request = urllib.request.Request(endpoint, data=data, method='POST', headers={
        'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with _open_revoke(request) as response:
            return ('revoked', '') if response.status in (200, 204) else (
                'failed', 'remote-revoke-failed')
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError):
        return 'failed', 'remote-revoke-failed'


def _validate_range_state(membership, base):
    """Re-evaluate a persisted range without creating or rebuilding anything."""
    source = base.source_range_json if isinstance(base.source_range_json, dict) else {}
    mode = _range_mode(source)
    if mode is None:
        return 'failed', 'knowledge-range-missing'
    connector = _connector(membership, source.get('connectionId'))
    if connector is None or connector.revoked_at is not None:
        return 'failed', 'connector-removed'
    if connector.runtime_state == 'unavailable':
        return 'unknown_timeout', 'connector-runtime-unavailable'
    if connector.auth_state != 'authorized':
        return 'failed', 'connector-auth-not-authorized'
    if mode == 'entire_connection':
        return 'succeeded', ''
    ids = _range_ids(source)
    if len(ids) == 0:
        return 'failed', 'range-container-unresolved'
    found = set(base.resources.filter(external_id__in=ids).values_list(
        'external_id', flat=True))
    if len(found) != len(set(ids)):
        return 'failed', 'range-container-unresolved'
    return 'succeeded', ''


def _evaluate_step(step):
    operation = step.operation
    if step.step_key == 'verify_auth' and operation.object_kind == 'connector':
        connector = ConnectorConnection.objects.filter(
            account=operation.account, connection_id=operation.object_ref).order_by('pk').first()
        if connector is None:
            return 'failed', 'connector-not-found'
        if connector.revoked_at is not None:
            return 'failed', 'connector-revoked'
        if connector.runtime_state == 'unavailable':
            return 'unknown_timeout', 'connector-runtime-unavailable'
        if connector.auth_state != 'authorized':
            return 'failed', 'connector-auth-not-authorized'
        return 'succeeded', ''
    if step.step_key == 'validate_range' and operation.object_kind == 'knowledge':
        base = KnowledgeBase.objects.filter(
            account=operation.account, base_id=operation.object_ref).order_by('pk').first()
        if base is None:
            return 'failed', 'knowledge-base-not-found'
        membership = Membership.objects.filter(
            account=operation.account, is_active=True).order_by('pk').first()
        if membership is None:
            return 'failed', 'account-membership-missing'
        return _validate_range_state(membership, base)
    return 'failed', 'operation-step-handler-unavailable'


@_guarded
def connector_impact(request):
    if request.method != 'GET':
        return _refused('desktop-method-not-allowed', 405)
    _user, membership = _auth(request)
    allowed = {'connection_id'}
    if any(key not in allowed for key in request.GET):
        return _refused('desktop-request-invalid')
    connector = _connector(membership, request.GET.get('connection_id'))
    if connector is None:
        return _refused('connector-not-found', 404)
    return JsonResponse({
        'state': 'read',
        'connectionId': str(connector.connection_id),
        'connectorType': connector.connector_type,
        'displayName': connector.display_name,
        'authState': connector.auth_state,
        'boundKnowledgeBaseIds': connector.bound_knowledge_base_ids,
        'affectedExpertIds': connector.affected_expert_ids,
        'affectedWorkflowSlugs': connector.affected_workflow_slugs,
        'remoteRevocation': 'configured' if connector.revocation_endpoint else 'unavailable',
    })


@_guarded
def connector_probe(request, connection_id):
    _user, membership = _auth(request, write=True)
    _require_manager(membership)
    body, error = _read_json(request)
    if error is not None:
        return error
    if body:
        return _refused('desktop-request-invalid')
    connector = _connector(membership, connection_id)
    if connector is None:
        return _refused('connector-not-found', 404)
    if connector.revoked_at is not None:
        state, reason = 'failed', 'connector-revoked'
    elif connector.runtime_state == 'unavailable':
        state, reason = 'unknown_timeout', 'connector-runtime-unavailable'
    elif connector.auth_state != 'authorized':
        state, reason = 'failed', 'connector-auth-not-authorized'
    else:
        state, reason = 'succeeded', ''
    _, step = _operation(
        membership, 'connector', connector.connection_id, 'verify_auth', state,
        retained=f'{connector.display_name} · {connector.connector_type}',
        retryable=state == 'failed', reason=reason)
    _record_governance_audit(_user, membership, 'desktop.governance.connector_probe', request)
    return JsonResponse({'state': 'read', 'operationSteps': [_step_payload(step)]})


@_guarded
def connector_revoke(request, connection_id):
    _user, membership = _auth(request, write=True)
    _require_manager(membership)
    body, error = _read_json(request)
    if error is not None:
        return error
    token = body.get('token') if isinstance(body.get('token'), str) else None
    if any(key not in {'token'} for key in body):
        return _refused('desktop-request-invalid')
    connector = _connector(membership, connection_id)
    if connector is None:
        return _refused('connector-not-found', 404)
    now = timezone.now()
    with transaction.atomic():
        connector.auth_state = 'revoked'
        connector.runtime_state = 'unavailable'
        connector.revoked_at = now
        connector.save(update_fields=['auth_state', 'runtime_state', 'revoked_at', 'updated_at'])
        KnowledgeBase.objects.filter(
            account=membership.account, connector=connector, connector_removed_at__isnull=True,
        ).update(connector_removed_at=now, connector_removed_reason='connector-revoked', updated_at=now)
    remote, code = _remote_revoke(connector.revocation_endpoint, token)
    _, step = _operation(
        membership, 'connector', connector.connection_id, 'save_connection', 'succeeded',
        retained=f'{connector.display_name} · 本机授权已撤销')
    _record_governance_audit(_user, membership, 'desktop.governance.connector_revoke', request)
    payload = {
        'state': 'saved',
        'connectionId': str(connector.connection_id),
        'local': 'revoked',
        'remote': remote,
        'operationSteps': [_step_payload(step)],
    }
    if code:
        payload['code'] = code
    if remote == 'unavailable':
        payload['remoteRevocationPolicy'] = REMOTE_REVOKE_ISOLATED_POLICY
    return JsonResponse(payload)


@_guarded
def knowledge_validate_range(request):
    _user, membership = _auth(request, write=True)
    body, error = _read_json(request)
    if error is not None:
        return error
    if any(key not in {'baseId', 'connectionId', 'rangeMode', 'containerRefs'} for key in body):
        return _refused('desktop-request-invalid')
    base = None
    if body.get('baseId') is not None:
        base = _knowledge_base(membership, body.get('baseId'))
        if base is None:
            return _refused('knowledge-base-not-found', 404)
        if base.scope == 'sage_pack':
            return _refused('knowledge-sage-pack-read-only', 403)
        if base.scope != 'personal':
            _require_manager(membership)
        if not _can_access(_actor_grants(_user, membership), base) or not _has_tier(base, 'write'):
            return _refused('knowledge-scope-denied', 403)
    else:
        _require_manager(membership)
    connector = _connector(membership, body.get('connectionId'))
    if connector is None:
        return _refused('connector-not-found', 404)
    if base is not None and base.connector_id is not None and base.connector_id != connector.id:
        return _refused('knowledge-range-connection-mismatch', 409)
    mode = body.get('rangeMode')
    if mode not in ('entire_connection', 'scoped_containers'):
        return _refused('knowledge-range-mode-invalid')
    raw_refs = body.get('containerRefs', [])
    if not isinstance(raw_refs, list) or len(raw_refs) > MAX_CONTAINER_REFS:
        return _refused('knowledge-range-containers-invalid')
    refs = []
    for entry in raw_refs:
        if not isinstance(entry, dict):
            return _refused('knowledge-range-containers-invalid')
        external = entry.get('externalId')
        if not isinstance(external, str) or external.strip() == '' or len(external) > 160:
            return _refused('knowledge-range-containers-invalid')
        refs.append({
            'externalId': external,
            'isDynamicContainer': entry.get('isDynamicContainer') is True,
            **({'label': entry['label'][:200]} if isinstance(entry.get('label'), str) else {}),
        })
    if mode == 'scoped_containers' and len(refs) == 0:
        return _refused('knowledge-range-containers-required')
    if connector.revoked_at is not None:
        validation, state, reason = 'unsupported', 'failed', 'connector-removed'
    elif connector.runtime_state == 'unavailable':
        validation, state, reason = 'pending', 'unknown_timeout', 'connector-runtime-unavailable'
    elif connector.auth_state != 'authorized':
        validation, state, reason = 'inaccessible', 'failed', 'connector-auth-not-authorized'
    elif mode == 'entire_connection':
        validation, state, reason = 'verified', 'succeeded', ''
    else:
        if base is not None:
            resources = base.resources
        else:
            grants = _actor_grants(_user, membership)
            candidate_bases = [
                kb for kb in KnowledgeBase.objects.filter(
                    account=membership.account, connector=connector).order_by('pk')
                if _can_access(grants, kb)
            ]
            resources = KnowledgeResource.objects.filter(knowledge_base__in=candidate_bases)
        wanted = {ref['externalId'] for ref in refs}
        found = set(resources.filter(
            external_id__in=list(wanted)).values_list(
            'external_id', flat=True))
        if len(found) == len(wanted):
            validation, state, reason = 'verified', 'succeeded', ''
        else:
            validation, state, reason = 'inaccessible', 'failed', 'range-container-unresolved'
    if base is not None:
        _set_range(base, connector.connection_id, mode, refs, validation)
        _, step = _operation(
            membership, 'knowledge', base.base_id, 'validate_range', state,
            retained=f'{base.name} · {validation}', retryable=state == 'failed', reason=reason)
        operation_steps = [_step_payload(step)]
    else:
        # Pre-creation validation has no persisted base to attach a step receipt to.
        operation_steps = []
    _record_governance_audit(_user, membership, 'desktop.governance.validate_range', request)
    return JsonResponse({
        'state': 'read',
        'baseId': str(base.base_id) if base is not None else None,
        'validationState': validation,
        'operationSteps': operation_steps,
    })


@_guarded
def knowledge_resource_tree(request):
    if request.method != 'GET':
        return _refused('desktop-method-not-allowed', 405)
    _user, membership = _auth(request)
    if any(key != 'connection_id' for key in request.GET):
        return _refused('desktop-request-invalid')
    connector = _connector(membership, request.GET.get('connection_id'))
    if connector is None:
        return _refused('connector-not-found', 404)
    bases = KnowledgeBase.objects.filter(account=membership.account, connector=connector)
    nodes = [{
        'externalId': resource.external_id,
        'label': resource.label,
        'isDynamicContainer': resource.is_dynamic_container,
        **({'containerId': resource.container_id} if resource.container_id else {}),
    } for resource in KnowledgeResource.objects.filter(
        knowledge_base__in=bases).order_by('label', 'external_id')]
    payload = {'state': 'read', 'nodes': nodes}
    if not nodes:
        payload['reason'] = 'resource-tree-empty'
    return JsonResponse(payload)


@_guarded
def knowledge_query_preview(request):
    _user, membership = _auth(request)
    body, error = _read_json(request)
    if error is not None:
        return error
    if 'usageProtocol' in body or 'usage_protocol' in body:
        return _refused('knowledge-usage-protocol-not-a-filter')
    if any(key not in {'baseId', 'query'} for key in body):
        return _refused('desktop-request-invalid')
    base = _knowledge_base(membership, body.get('baseId'))
    if base is None:
        return _refused('knowledge-base-not-found', 404)
    query = body.get('query')
    if not isinstance(query, str) or query.strip() == '' or len(query) > MAX_QUERY_CHARS:
        return _refused('knowledge-query-invalid')
    query = query.strip()

    def _denied():
        # Symmetric refusal for connector/scope/tier denials: never reveal match counts,
        # scope labels or tier presence to an unauthorized caller.
        return JsonResponse({'state': 'denied', 'reason': 'knowledge-access-denied'})

    connector = base.connector
    if base.connector_removed_at is not None or (connector is not None and (
            connector.revoked_at is not None or connector.auth_state != 'authorized'
            or connector.runtime_state == 'unavailable')):
        return _denied()
    grants = _actor_grants(_user, membership)
    if not _can_access(grants, base):
        return _denied()
    if not _has_tier(base, 'retrieve'):
        return _denied()
    source = base.source_range_json if isinstance(base.source_range_json, dict) else {}
    mode = _range_mode(source)
    resources = KnowledgeResource.objects.filter(knowledge_base=base)
    partial = False
    if mode == 'entire_connection' and _range_validation(source) != 'verified':
        return JsonResponse({'state': 'unsupported',
                             'reason': 'knowledge-range-unverified'})
    if mode == 'scoped_containers':
        if _range_validation(source) != 'verified':
            return JsonResponse({'state': 'unsupported',
                                 'reason': 'knowledge-range-unverified'})
        ids = _range_ids(source)
        if len(ids) == 0:
            return JsonResponse({'state': 'unsupported',
                                 'reason': 'knowledge-range-empty'})
        resolved = set(resources.filter(external_id__in=ids).values_list(
            'external_id', flat=True))
        resolved.update(resources.filter(container_id__in=ids).values_list(
            'container_id', flat=True))
        partial = len(resolved) != len(set(ids))
        resources = resources.filter(Q(external_id__in=ids) | Q(container_id__in=ids))
    needle = query.lower()
    matched = [resource for resource in resources.order_by('label', 'external_id')
               if needle in resource.label.lower() or needle in resource.excerpt.lower()]
    total = len(matched)
    items = [{
        'docId': resource.external_id,
        'title': resource.label,
        'excerpt': resource.excerpt[:400],
    } for resource in matched[:MAX_PREVIEW_ITEMS]]
    if total == 0:
        return JsonResponse({'state': 'empty'})
    if partial:
        return JsonResponse({'state': 'partial', 'total': total, 'items': items,
                             'reason': 'knowledge-range-partial'})
    return JsonResponse({'state': 'hit', 'total': total, 'items': items})


def _contains_cost_cap(value):
    if isinstance(value, dict):
        for key, entry in value.items():
            normalized = str(key).strip().lower().replace('_', '').replace('-', '')
            if str(key).strip().lower() in COST_CAP_KEYS or normalized in COST_CAP_NORMALIZED:
                return True
            if _contains_cost_cap(entry):
                return True
    elif isinstance(value, list):
        return any(_contains_cost_cap(entry) for entry in value)
    return False


@_guarded
def workflow_ref_save(request):
    user, membership = _auth(request, write=True)
    _require_manager(membership)
    body, error = _read_json(request)
    if error is not None:
        return error
    if _contains_cost_cap(body):
        return _refused('workflow-ref-cost-cap-forbidden')
    if any(key not in {'workflow_slug', 'inputs', 'threshold'} for key in body):
        return _refused('desktop-request-invalid')
    slug = body.get('workflow_slug')
    if not isinstance(slug, str) or WORKFLOW_SLUG.match(slug) is None:
        return _refused('workflow-ref-slug-invalid')
    inputs = body.get('inputs', {})
    if not isinstance(inputs, dict) or len(inputs) > 20:
        return _refused('workflow-ref-inputs-invalid')
    for key, value in inputs.items():
        if not isinstance(key, str) or key == '' or len(key) > 64:
            return _refused('workflow-ref-inputs-invalid')
        if isinstance(value, str) and len(value) > 512:
            return _refused('workflow-ref-inputs-invalid')
        if not isinstance(value, (str, int, float, bool)):
            return _refused('workflow-ref-inputs-invalid')
        if isinstance(value, float) and not math.isfinite(value):
            return _refused('workflow-ref-inputs-invalid')
    threshold = body.get('threshold')
    if threshold is not None:
        if not isinstance(threshold, dict) or set(threshold) != {'metric', 'atLeast'}:
            return _refused('workflow-ref-threshold-invalid')
        if threshold.get('metric') != 'negative_ratio_pct':
            return _refused('workflow-ref-threshold-invalid')
        at_least = threshold.get('atLeast')
        if not isinstance(at_least, (int, float)) or isinstance(at_least, bool) \
                or not math.isfinite(at_least) or not 0 < at_least <= 100:
            return _refused('workflow-ref-threshold-invalid')
    record = WorkflowRef.objects.create(
        account=membership.account, owner_user=user, workflow_slug=slug,
        inputs=inputs, threshold=threshold)
    _record_governance_audit(user, membership, 'desktop.governance.workflow_ref_save', request)
    return JsonResponse({'state': 'saved', 'workflowRefId': str(record.id),
                         'workflowSlug': record.workflow_slug})


@_guarded
def operation_retry(request, operation_id):
    _user, membership = _auth(request, write=True)
    _require_manager(membership)
    body, error = _read_json(request)
    if error is not None:
        return error
    if set(body) != {'stepKey'}:
        return _refused('desktop-request-invalid')
    step = OperationStep.objects.select_related('operation').filter(
        operation__account=membership.account,
        operation__operation_id=operation_id,
        step_key=body.get('stepKey')).order_by('pk').first()
    if step is None:
        return _refused('operation-step-not-found', 404)
    if step.state == 'unknown_timeout':
        return _refused('operation-reconcile-required', 409)
    if step.state != 'failed' or not step.retryable_single_step:
        return _refused('operation-step-not-retryable', 409)
    state, reason = _evaluate_step(step)
    step.state = state
    step.reason_code = reason[:80]
    step.retryable_single_step = state == 'failed'
    step.attempts += 1
    step.save(update_fields=['state', 'reason_code', 'retryable_single_step',
                             'attempts', 'updated_at'])
    _record_governance_audit(_user, membership, 'desktop.governance.operation_retry', request)
    return JsonResponse({'state': 'read', 'operationSteps': [_step_payload(step)]})


@_guarded
def operation_reconcile(request, operation_id):
    _user, membership = _auth(request, write=True)
    _require_manager(membership)
    body, error = _read_json(request)
    if error is not None:
        return error
    if body:
        return _refused('desktop-request-invalid')
    steps = OperationStep.objects.select_related('operation').filter(
        operation__account=membership.account,
        operation__operation_id=operation_id)
    step = steps.filter(state='unknown_timeout').order_by('pk').first()
    if step is None:
        if not steps.exists():
            return _refused('operation-step-not-found', 404)
        return _refused('operation-reconcile-not-required', 409)
    state, reason = _evaluate_step(step)
    if state == 'unknown_timeout':
        return _refused('operation-reconcile-inconclusive', 409)
    step.state = state
    step.reason_code = reason[:80]
    step.retryable_single_step = state == 'failed'
    step.attempts += 1
    step.save(update_fields=['state', 'reason_code', 'retryable_single_step',
                             'attempts', 'updated_at'])
    _record_governance_audit(_user, membership, 'desktop.governance.operation_reconcile', request)
    return JsonResponse({'state': 'read', 'operationSteps': [_step_payload(step)]})
