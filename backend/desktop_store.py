"""Sage Store for the desktop App: `/api/desktop/store/*`.

Authentication is the native bearer access token only (see `desktop_auth`); a Django
session or cookie never selects the user or the account. Store writes need their own
scope, read from `SAGE_DESKTOP_STORE_SCOPE` (default `desktop.store`).

The App names the billing account in `X-Billing-Account`. It must be one of the
user's active memberships; account-bound routes refuse without it. Runs, quotes,
uploads, usage and funding reuse the web Store handlers with `source='app'`, so
prices, Credits holds and visibility rules are the same as on the web.

Authentication refusals use the desktop `{'state': 'refused', 'code': ...}` shape;
everything after that uses the web Store `{'error': {...}}` shape.
"""
import json
import logging
import os
import uuid

from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import store, store_web
from .desktop_auth import DesktopAuthError, authenticate_desktop_request, desktop_auth_error_response
from .http import error
from .models import Membership

logger = logging.getLogger('sage')

DEFAULT_STORE_SCOPE = 'desktop.store'
SOURCE = 'app'


def store_scope():
    return os.environ.get('SAGE_DESKTOP_STORE_SCOPE', DEFAULT_STORE_SCOPE).strip() or DEFAULT_STORE_SCOPE


def _method(request, allowed):
    if request.method == allowed:
        return None
    response = error(request, 'METHOD_NOT_ALLOWED', 405)
    response['Allow'] = allowed
    return response


def _member(request, user, required):
    """(membership, refusal) for the account the App named in `X-Billing-Account`."""
    raw = request.headers.get('X-Billing-Account', '')
    if raw == '':
        if required:
            return None, error(request, 'ACCOUNT_CONTEXT_REQUIRED', 400, '请先选择账户。')
        return None, None
    try:
        account_id = uuid.UUID(raw)
    except ValueError:
        account_id = None
    member = account_id and Membership.objects.select_related('account').filter(
        user=user, account_id=account_id, is_active=True).first()
    if not member:
        return None, error(request, 'ACCOUNT_UNAVAILABLE', 403, '这个账户已不可用，请重新选择账户。')
    return member, None


def _enforce_supply_rate_limit(request, user, path):
    if path not in ('accounts', 'quotes', 'signups') and not path.startswith('access-plans/'):
        return None
    from django.conf import settings
    from django.db import transaction

    from .views import throttle

    limit = int(getattr(settings, 'DESKTOP_SUPPLY_RATE_LIMIT', 120))
    bucket = 'accounts' if path == 'accounts' else 'supply'
    with transaction.atomic():
        if not throttle(f'desktop-store-{bucket}:{user.pk}', limit):
            return error(request, 'PROVISIONING_RATE_LIMITED', 429, '供给与建档请求过于频繁，请稍后重试。')
    return None


def accounts(request, user):
    if request.GET:
        raise ValueError('INVALID_REQUEST')
    rows = Membership.objects.select_related('account').filter(user=user, is_active=True).order_by('id')
    return JsonResponse({
        'user': {'id': str(user.pk), 'display_name': user.first_name or user.username},
        'accounts': [{'id': str(row.account_id), 'name': row.account.name, 'kind': row.account.kind,
                      'role': row.role} for row in rows]})


def _desktop_workflows(request, member):
    from . import store_runs
    from .desktop_governance.models import CapabilityCandidateRecord
    from .models import StoreDemandSignup, StoreOfficialReviewRecord, StoreWorkflow
    from .store_v2_serializers import seller_json_response
    from .store_v2_workflow_packs import load_workflow_pack_entries

    legacy_resp = store.workflows(request, member)
    body = json.loads(legacy_resp.content)
    legacy_slugs = {s for s, _, _ in store.WORKFLOW_CATALOG}
    legacy_items = [item for item in body.get('items', ()) if item.get('slug') in legacy_slugs]
    pack_entries = load_workflow_pack_entries()
    pack_items = []
    if pack_entries:
        pack_slugs = [entry['slug'] for entry in pack_entries]
        runnable = set(store_runs.effective_runnable_slugs())
        latest_state = {}
        for slug, state in (CapabilityCandidateRecord.objects.filter(slug__in=pack_slugs)
                            .order_by('-recorded_at', '-id').values_list('slug', 'admission_state')):
            latest_state.setdefault(slug, state)
        published_reviews = set(StoreOfficialReviewRecord.objects.filter(
            candidate_slug__in=pack_slugs, verdict='publish').values_list('candidate_slug', flat=True))
        wf_rows = {row.slug: row for row in StoreWorkflow.objects.filter(slug__in=pack_slugs)}
        beta = store_runs.beta_slugs(member.account) if member is not None else set()
        signups = ({row.workflow_id: store._signup_dict(row)
                    for row in StoreDemandSignup.objects.filter(user=request.user, workflow_id__in=pack_slugs)}
                   if request.user.is_authenticated else {})
        for entry in pack_entries:
            slug = entry['slug']
            wf = wf_rows.get(slug)
            if (latest_state.get(slug) != 'published' or slug not in published_reviews
                    or slug not in runnable
                    or not ((wf is not None and wf.status == 'listed') or slug in beta)):
                continue
            item = {
                'slug': slug, 'status': 'listed',
                'name_zh': wf.name_zh if wf is not None else entry['name_zh'],
                'name_en': wf.name_en if wf is not None else entry['name_en'],
                'signup': signups.get(slug), 'runnable': True,
                'unit_price': entry['unit_price_credits'],
            }
            if member is not None:
                item['trial_available'] = False
            pack_items.append(item)
    return seller_json_response({**body, 'items': [*legacy_items, *pack_items]})


def _route(request, user, path):
    throttled = _enforce_supply_rate_limit(request, user, path)
    if throttled is not None:
        return throttled
    if path == 'accounts':
        return _method(request, 'GET') or accounts(request, user)
    if path in ('workflows', 'signups'):
        refused = _method(request, 'GET' if path == 'workflows' else 'POST')
        if refused:
            return refused
        member, refused = _member(request, user, required=path == 'signups')
        if refused:
            return refused
        return _desktop_workflows(request, member) if path == 'workflows' else store.signup(request, member)
    member, refused = _member(request, user, required=True)
    if refused:
        return refused
    if path.startswith('access-plans/'):
        from . import store_v2_access
        access_result = store_v2_access.desktop_dispatch(request, member, path)
        if access_result is not None:
            return access_result
    import re
    matter_match = re.fullmatch(r'runs/(R[0-9A-Z]{9})/(bind-matter|confirm-matter-receipt)', path)
    if matter_match:
        from . import store_v2_trial_remote
        run_num, action = matter_match.groups()
        if action == 'bind-matter':
            return store_v2_trial_remote.run_bind_matter_view(request, run_num, member=member)
        return store_v2_trial_remote.run_confirm_matter_receipt_view(request, run_num, member=member)
    result = store_web.dispatch(request, 'store/' + path, member=member, source=SOURCE)
    return error(request, 'NOT_FOUND', 404) if result is None else result


@csrf_exempt
def store_api(request, path):
    try:
        user = authenticate_desktop_request(request, scope=store_scope())
    except DesktopAuthError as refusal:
        return desktop_auth_error_response(refusal)
    # The Store handlers read the actor from request.user; never let a session supply it.
    request.user = user
    from .views import value_error_response
    try:
        return _route(request, user, path)
    except DatabaseError:
        logger.error('desktop_store_database_unavailable request_id=%s', request.request_id)
        return error(request, 'DATABASE_UNAVAILABLE', 503)
    except ValueError as exc:
        return value_error_response(request, str(exc))
