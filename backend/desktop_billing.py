"""Read-only commerce DTOs for `/api/desktop/*` (BR-20 / D-70 / D-86 #24).

Account-bound commerce reads require `X-Billing-Account` via fail-closed
`resolve_account_context`; no query parameter can select an account and missing
or unconfirmed account headers fail closed with `400 ACCOUNT_CONTEXT_REQUIRED`.
Nothing here writes, prices, invoices or charges.
"""
import uuid

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .commerce.billing import account_summary, credit_transactions_page, order_detail, orders_page
from .commerce.subscriptions import list_subscriptions
from .desktop_auth import (
    DesktopAuthError,
    authenticate_desktop_request,
    desktop_auth_error_response,
    desktop_display_name,
)
from .models import BillingAccount, InvoiceRequest, Membership

SOURCE = 'django-commerce'


def _refused(code, status, reason=None):
    body = {'state': 'refused', 'code': code}
    if reason:
        body['reason'] = reason
    return JsonResponse(body, status=status)


def resolve_account_context(request, user):
    """Fail-closed `X-Billing-Account` resolver for account-bound commerce reads."""
    has_personal = BillingAccount.objects.filter(kind='personal', personal_owner=user).exists()
    has_membership = Membership.objects.filter(user=user, is_active=True).exists()
    if not has_personal and not has_membership:
        raise DesktopAuthError('desktop-account-not-provisioned', 403)

    raw = (request.headers.get('X-Billing-Account') or '').strip()
    if raw == '':
        raise DesktopAuthError('ACCOUNT_CONTEXT_REQUIRED', 400)
    try:
        account_id = uuid.UUID(raw)
    except ValueError as exc:
        raise DesktopAuthError('ACCOUNT_CONTEXT_REQUIRED', 400) from exc

    member = Membership.objects.select_related('account').filter(
        user=user, account_id=account_id, is_active=True
    ).first()
    if member is not None:
        account = member.account
        role = member.role
    else:
        personal = BillingAccount.objects.filter(
            pk=account_id, kind='personal', personal_owner=user
        ).first()
        if personal is None:
            raise DesktopAuthError('ACCOUNT_MISMATCH', 403)
        account = personal
        role = 'owner'

    return account, {
        'account_id': str(account.pk),
        'kind': account.kind,
        'tenant_id': str(account.pk),
        'tenant_name': account.name,
        'role': role,
    }


def _offset(request):
    if any(key != 'offset' for key in request.GET):
        raise DesktopAuthError('desktop-request-invalid', 400)
    raw = request.GET.get('offset', '0')
    if not raw.isdigit() or len(raw) > 9:
        raise DesktopAuthError('desktop-request-invalid', 400)
    return int(raw)


def _no_query(request):
    if request.GET:
        raise DesktopAuthError('desktop-request-invalid', 400)


def _read(request, handler):
    if request.method != 'GET':
        return _refused('desktop-method-not-allowed', 405)
    try:
        user = authenticate_desktop_request(request)
    except DesktopAuthError as error:
        return desktop_auth_error_response(error)
    try:
        account, account_ctx = resolve_account_context(request, user)
        payload = handler(user, account, account_ctx, request)
    except DesktopAuthError as error:
        return desktop_auth_error_response(error)
    except ValueError as error:
        if str(error) == 'NOT_FOUND':
            return _refused('desktop-order-not-found', 404)
        return _refused('desktop-request-invalid', 400)
    return JsonResponse({'state': 'read', 'source': SOURCE, 'currency': 'CNY', **payload})


@csrf_exempt
def desktop_billing(request):
    def read(user, account, account_ctx, http_request):
        _no_query(http_request)
        summary = account_summary(account)
        return {
            'account': {'id': str(account.pk), 'displayName': desktop_display_name(user)},
            'account_context': account_ctx,
            'credits': summary['credits'],
            'capabilities': summary['capabilities'],
            'subscriptions': list_subscriptions(account),
        }
    return _read(request, read)


@csrf_exempt
def desktop_orders(request):
    def read(user, account, _account_ctx, http_request):
        return orders_page(account, _offset(http_request))
    return _read(request, read)


@csrf_exempt
def desktop_order_detail(request, order_id):
    def read(user, account, _account_ctx, http_request):
        _no_query(http_request)
        payload = order_detail(account, order_id)
        invoice = InvoiceRequest.objects.filter(order_id=payload['order']['id']).first()
        return {**payload, 'invoice': None if invoice is None else {
            'status': invoice.status, 'updatedAt': invoice.updated_at.isoformat()}}
    return _read(request, read)


@csrf_exempt
def desktop_subscriptions(request):
    def read(user, account, _account_ctx, http_request):
        _no_query(http_request)
        return {'items': list_subscriptions(account)}
    return _read(request, read)


@csrf_exempt
def desktop_usage(request):
    def read(user, account, _account_ctx, http_request):
        return credit_transactions_page(account, _offset(http_request), include_categories=True)
    return _read(request, read)
