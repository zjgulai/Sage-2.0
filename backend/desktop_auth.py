"""Native bearer authentication for `/api/desktop/*` (BR-19).

The desktop app calls Django with a Logto **access token** held by Electron main.
This module is the resource-server face: it accepts only `Authorization: Bearer`,
verifies the token against cached JWKS, maps the exact `(issuer, subject)` to an
existing `ExternalIdentity`, and returns a minimal account DTO. It never creates a
mapping, never reads a Django session/cookie, and never logs token material.
"""
from datetime import datetime, timezone as dt_timezone
import base64
import hashlib
import json
import logging
import math
import os
import re
import threading
import time
import uuid
from urllib.parse import quote, urlsplit

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt

from .identity_link import (
    IdentityLinkError,
    _matching_user_ids,
    _normalize_email,
    _normalize_phone,
    mask_e164_phone_display,
    normalize_e164_phone,
    resolve_or_link,
    verified_phone_from_claims,
)
from .models import AuditEvent, BillingAccount, DesktopTokenRevocation, ExternalIdentity, LoginIdentity

logger = logging.getLogger('sage')

DEFAULT_AUDIENCE = 'https://api.sagegogo.com'
DEFAULT_CLIENT_ID = 'sage-desktop'
DEFAULT_SCOPE = 'desktop.commerce.read'
DEFAULT_LOGTO_MGMT_RESOURCE = 'https://default.logto.app/api'
LOGTO_MGMT_TIMEOUT_SECONDS = 3
DESKTOP_ACTIVATION_URL = '/pages/auth.html?return=%2Fpages%2Fauth.html%3Fdesktop_activated%3D1'
JWKS_TTL_SECONDS = 300
JWKS_TIMEOUT_SECONDS = 5
MAX_JWKS_BYTES = 65536
MAX_JWKS_KEYS = 20
MAX_TOKEN_BYTES = 16384
CLOCK_SKEW_SECONDS = 60
ALLOWED_ALGORITHMS = {
    'RS256': (hashes.SHA256, 'RSA'),
    'RS384': (hashes.SHA384, 'RSA'),
    'RS512': (hashes.SHA512, 'RSA'),
    'ES256': (hashes.SHA256, 'P-256'),
    'ES384': (hashes.SHA384, 'P-384'),
    'ES512': (hashes.SHA512, 'P-521'),
}

_jwks_lock = threading.Lock()
_jwks_cache = {}
_mgmt_token_lock = threading.Lock()
_mgmt_token_cache = {}
_HEX32_RE = re.compile(r'^[0-9a-f]{32}$')
_RAW_MAINLAND_11_RE = re.compile(r'^1[3-9]\d{9}$')


class DesktopAuthError(Exception):
    """Named, fail-closed refusal; the code is safe to return and audit."""

    def __init__(self, code, status, *, retry_after=None, reason=None, activation_url=None):
        self.code = code
        self.status = status
        self.retry_after = retry_after
        self.reason = reason
        self.activation_url = activation_url
        super().__init__(code)


def desktop_auth_error_response(error: DesktopAuthError) -> JsonResponse:
    body = {'state': 'refused', 'code': error.code}
    if error.reason:
        body['reason'] = error.reason
    if error.activation_url:
        body['activation_url'] = error.activation_url
    response = JsonResponse(body, status=error.status)
    if error.retry_after is not None:
        response['Retry-After'] = str(error.retry_after)
    return response


# STORE-24: version/epoch negotiation compatibility transition window ends 2027-01-31.
# During the window, legacy hosts that omit the negotiation headers remain accepted,
# while any supplied header strictly below the floor fails closed with HTTP 426:
#   - X-Sage-Desktop-Version < 0.2.11 -> HOST_VERSION_UNSUPPORTED
#   - X-Sage-Contract-Epoch < 1.1     -> UPGRADE_REQUIRED
MIN_DESKTOP_VERSION = (0, 2, 11)
MIN_CONTRACT_EPOCH = (1, 1)
VERSION_NEGOTIATION_COMPAT_UNTIL = '2027-01-31'
_SEMVER_RE = re.compile(r'^(\d+)\.(\d+)\.(\d+)(?:-[A-Za-z0-9.-]+)?$')
_EPOCH_RE = re.compile(r'^(\d+)\.(\d+)$')


def _enforce_version_negotiation(request):
    """Enforce X-Sage-Desktop-Version & X-Sage-Contract-Epoch negotiation floor (W2-04 / HTTP 426)."""
    raw_ver = (request.headers.get('X-Sage-Desktop-Version') or '').strip()
    if raw_ver:
        m = _SEMVER_RE.fullmatch(raw_ver)
        if not m:
            raise DesktopAuthError('HOST_VERSION_UNSUPPORTED', 426)
        parsed_ver = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if parsed_ver < MIN_DESKTOP_VERSION:
            raise DesktopAuthError('HOST_VERSION_UNSUPPORTED', 426)
    raw_epoch = (request.headers.get('X-Sage-Contract-Epoch') or '').strip()
    if raw_epoch:
        em = _EPOCH_RE.fullmatch(raw_epoch)
        if not em:
            raise DesktopAuthError('UPGRADE_REQUIRED', 426)
        parsed_epoch = (int(em.group(1)), int(em.group(2)))
        if parsed_epoch < MIN_CONTRACT_EPOCH:
            raise DesktopAuthError('UPGRADE_REQUIRED', 426)


def revoke_desktop_token(issuer: str, subject: str, *, jti: str = '', reason: str = '',
                         now: datetime | None = None, revoked_by=None) -> DesktopTokenRevocation:
    """Persist an exact token revocation or advance an identity's monotonic cutoff."""
    for value, limit in ((issuer, 512), (subject, 255), (jti, 128), (reason, 200)):
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError('INVALID_ARGUMENT')
    if not issuer or not (subject or jti):
        raise ValueError('INVALID_ARGUMENT')
    cutoff = timezone.now() if now is None else now
    if not isinstance(cutoff, datetime) or not timezone.is_aware(cutoff):
        raise ValueError('INVALID_ARGUMENT')
    with transaction.atomic():
        query = DesktopTokenRevocation.objects.select_for_update().filter(issuer=issuer, jti=jti)
        if not jti:
            query = query.filter(subject=subject)
        record = query.order_by('-revoked_before', 'id').first()
        if record is None:
            return DesktopTokenRevocation.objects.create(
                issuer=issuer, subject=subject, jti=jti, revoked_before=cutoff,
                reason=reason, revoked_by=revoked_by,
            )
        if jti and subject and not record.subject:
            record.subject = subject
            record.save(update_fields=['subject'])
        # Exact jti revocation is permanent; subject cutoffs must never move backwards.
        if not jti and cutoff > record.revoked_before:
            record.revoked_before = cutoff
            if record.reason != 'account_deleted':
                record.reason = reason
            record.revoked_by = revoked_by
            record.save(update_fields=['revoked_before', 'reason', 'revoked_by'])
        return record


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _is_safe_https_url(url: str) -> bool:
    if not isinstance(url, str) or not url:
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return bool(
        parsed.scheme == 'https'
        and parsed.netloc
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
    )


def _desktop_account_email(user) -> str:
    raw_email = getattr(user, 'email', '')
    if isinstance(raw_email, str) and raw_email.strip():
        return raw_email.strip()
    email_identity = LoginIdentity.objects.filter(user=user, method='email').order_by('id').first()
    if email_identity is not None and isinstance(email_identity.identifier, str):
        return email_identity.identifier.strip()
    google_identity = LoginIdentity.objects.filter(user=user, method='google').order_by('id').first()
    if google_identity is not None and isinstance(google_identity.provider_email, str):
        return google_identity.provider_email.strip()
    return ''


def desktop_display_name(user) -> str:
    """Return a display-safe name without leaking raw phones or 32-hex usernames."""
    first_name = (getattr(user, 'first_name', '') or '').strip()
    if first_name:
        if normalize_e164_phone(first_name) is not None:
            masked = mask_e164_phone_display(first_name)
            if masked:
                return masked
        if _RAW_MAINLAND_11_RE.fullmatch(first_name):
            return f'{first_name[:3]}****{first_name[-4:]}'
        return first_name
    phone_identity = LoginIdentity.objects.filter(user=user, method='phone').order_by('id').first()
    if phone_identity is not None:
        masked = mask_e164_phone_display(phone_identity.identifier)
        if masked:
            return masked
    email = _desktop_account_email(user)
    if email and '@' in email:
        local = email.split('@', 1)[0].strip()
        if local:
            return local
    username = (getattr(user, 'username', '') or '').strip()
    if username and not _HEX32_RE.fullmatch(username):
        return username
    return 'Sage 用户'


def reset_logto_mgmt_token_cache():
    with _mgmt_token_lock:
        _mgmt_token_cache.clear()


def _logto_mgmt_setting(name: str) -> str:
    raw = os.environ.get(name, '')
    if not raw:
        raw = getattr(settings, name, '') or ''
    return raw.strip() if isinstance(raw, str) else ''


def _default_logto_api_base(issuer: str) -> str:
    base = issuer.rstrip('/')
    if base.endswith('/oidc'):
        return base[:-len('/oidc')] + '/api'
    return base + '/api'


def _grant_client_id(grant) -> str:
    if not isinstance(grant, dict):
        return ''
    for key in ('clientId', 'client_id'):
        val = grant.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    nested = grant.get('payload')
    if isinstance(nested, dict):
        for key in ('clientId', 'client_id'):
            val = nested.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ''


def _get_logto_mgmt_bearer_token(issuer: str, *, sub_hash: str, safe_reason: str) -> tuple[str | None, tuple | None]:
    static_bearer = _logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_BEARER_TOKEN')
    if static_bearer:
        return static_bearer, None
    client_id = _logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_CLIENT_ID')
    client_secret = _logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_CLIENT_SECRET')
    if not client_id or not client_secret:
        return None, None
    token_url = _logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_TOKEN_URL') or (issuer.rstrip('/') + '/token')
    if not _is_safe_https_url(token_url):
        logger.warning(
            'logto_mgmt_token_url_rejected sub_hash=%s reason=%s',
            sub_hash[:16], safe_reason,
        )
        return None, None
    resource = _logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_RESOURCE') or DEFAULT_LOGTO_MGMT_RESOURCE
    cache_key = (token_url, client_id, _sha256_hex(client_secret), resource)
    now = time.monotonic()
    with _mgmt_token_lock:
        cached = _mgmt_token_cache.get(cache_key)
        if cached is not None and cached[0] > now:
            return cached[1], cache_key
    try:
        resp = requests.post(
            token_url,
            data={
                'grant_type': 'client_credentials',
                'resource': resource,
                'scope': 'all',
            },
            auth=(client_id, client_secret),
            timeout=LOGTO_MGMT_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        if resp.status_code != 200:
            logger.warning(
                'logto_mgmt_token_exchange_failed status=%s sub_hash=%s reason=%s',
                resp.status_code, sub_hash[:16], safe_reason,
            )
            return None, None
        doc = resp.json()
    except (requests.RequestException, ValueError, TypeError, OSError) as exc:
        logger.warning(
            'logto_mgmt_token_exchange_error exc=%s sub_hash=%s reason=%s',
            exc.__class__.__name__, sub_hash[:16], safe_reason,
        )
        return None, None
    access_token = doc.get('access_token') if isinstance(doc, dict) else None
    if not isinstance(access_token, str) or not access_token.strip():
        logger.warning(
            'logto_mgmt_token_exchange_invalid_shape sub_hash=%s reason=%s',
            sub_hash[:16], safe_reason,
        )
        return None, None
    raw_expires = doc.get('expires_in', 300)
    try:
        ttl = max(0, int(raw_expires) - 30)
    except (TypeError, ValueError):
        ttl = 270
    if ttl > 0:
        with _mgmt_token_lock:
            _mgmt_token_cache[cache_key] = (time.monotonic() + ttl, access_token)
    return access_token, cache_key


def revoke_logto_user_grants(issuer: str, subject: str, *, reason: str = '', desktop_only: bool = False) -> int:
    """Best-effort non-blocking Logto Management API grant revocation (D-72).

    Returns the count of deleted grants, or 0 when unconfigured or on any
    network/HTTP error. Never raises and never logs tokens, secrets or raw subs.
    """
    if not isinstance(issuer, str) or not issuer.strip() or not isinstance(subject, str) or not subject.strip():
        return 0
    issuer = issuer.strip()
    subject = subject.strip()
    safe_reason = re.sub(r'[^A-Za-z0-9_.:-]', '_', (reason or '')[:64]) or 'unspecified'
    sub_hash = _sha256_hex(f'{issuer}\0{subject}')
    bearer, cache_key = _get_logto_mgmt_bearer_token(issuer, sub_hash=sub_hash, safe_reason=safe_reason)
    if not bearer:
        return 0
    api_base = (_logto_mgmt_setting('SAGE_LOGTO_MANAGEMENT_API_BASE') or _default_logto_api_base(issuer)).rstrip('/')
    if not _is_safe_https_url(api_base):
        logger.warning(
            'logto_mgmt_api_base_rejected sub_hash=%s reason=%s',
            sub_hash[:16], safe_reason,
        )
        return 0
    desktop_client_id = (
        os.environ.get('SAGE_DESKTOP_OIDC_CLIENT_ID', DEFAULT_CLIENT_ID).strip() or DEFAULT_CLIENT_ID
    )
    quoted_sub = quote(subject, safe='')
    grants_url = f'{api_base}/users/{quoted_sub}/grants'
    headers = {'Authorization': f'Bearer {bearer}'}
    try:
        list_resp = requests.get(
            grants_url,
            headers=headers,
            timeout=LOGTO_MGMT_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        if list_resp.status_code == 401 and cache_key is not None:
            with _mgmt_token_lock:
                _mgmt_token_cache.pop(cache_key, None)
        if list_resp.status_code == 404:
            return 0
        if list_resp.status_code != 200:
            logger.warning(
                'logto_grant_list_failed status=%s sub_hash=%s reason=%s desktop_only=%s',
                list_resp.status_code, sub_hash[:16], safe_reason, desktop_only,
            )
            return 0
        body = list_resp.json()
    except (requests.RequestException, ValueError, TypeError, OSError) as exc:
        logger.warning(
            'logto_grant_list_error exc=%s sub_hash=%s reason=%s desktop_only=%s',
            exc.__class__.__name__, sub_hash[:16], safe_reason, desktop_only,
        )
        return 0
    if isinstance(body, list):
        grants = body
    elif isinstance(body, dict) and isinstance(body.get('grants'), list):
        grants = body['grants']
    else:
        return 0
    revoked = 0
    for grant in grants:
        if not isinstance(grant, dict):
            continue
        if desktop_only and _grant_client_id(grant) != desktop_client_id:
            continue
        grant_id = grant.get('id')
        if not isinstance(grant_id, str) or not grant_id.strip() or len(grant_id) > 255:
            continue
        del_url = f'{api_base}/users/{quoted_sub}/grants/{quote(grant_id.strip(), safe="")}'
        try:
            del_resp = requests.delete(
                del_url,
                headers=headers,
                timeout=LOGTO_MGMT_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            if del_resp.status_code in (200, 204, 404):
                revoked += 1
            else:
                logger.warning(
                    'logto_grant_delete_failed status=%s sub_hash=%s reason=%s desktop_only=%s',
                    del_resp.status_code, sub_hash[:16], safe_reason, desktop_only,
                )
        except (requests.RequestException, ValueError, TypeError, OSError) as exc:
            logger.warning(
                'logto_grant_delete_error exc=%s sub_hash=%s reason=%s desktop_only=%s',
                exc.__class__.__name__, sub_hash[:16], safe_reason, desktop_only,
            )
    return revoked


def revoke_all_user_desktop_tokens(
    user,
    *,
    reason: str = '',
    now: datetime | None = None,
    actor=None,
    desktop_only: bool = False,
) -> int:
    """Revoke every mapped desktop identity without copying credential data to audit."""
    cutoff = timezone.now() if now is None else now
    actor = user if actor is None else actor
    with transaction.atomic():
        identities = list(ExternalIdentity.objects.select_for_update().filter(user=user)
                          .order_by('pk').values_list('issuer', 'subject'))
        for issuer, subject in identities:
            revoke_desktop_token(issuer, subject, reason=reason, now=cutoff, revoked_by=actor)
        AuditEvent.objects.create(actor=actor, action='auth.desktop_tokens_revoked', request_id=uuid.uuid4())
    for issuer, subject in identities:
        revoke_logto_user_grants(issuer, subject, reason=reason, desktop_only=desktop_only)
    return len(identities)


def _account_deleted_tombstone(issuer, subject):
    """Permanent erasure tombstone: blocks every token for this subject forever."""
    return DesktopTokenRevocation.objects.filter(
        issuer=issuer, subject=subject, reason='account_deleted').exists()


def _parse_jwt_timestamp(raw_value) -> datetime:
    if (not isinstance(raw_value, (int, float)) or isinstance(raw_value, bool)
            or (isinstance(raw_value, float) and not math.isfinite(raw_value))):
        raise DesktopAuthError('desktop-token-malformed', 401)
    try:
        return datetime.fromtimestamp(raw_value, tz=dt_timezone.utc)
    except (OverflowError, OSError, ValueError) as error:
        raise DesktopAuthError('desktop-token-malformed', 401) from error


def _check_token_revocation(issuer, subject, payload, *, id_claims=None):
    """D-72 instant bearer revocation check (jti, iat + auth_time fence, account_deleted tombstone)."""
    if _account_deleted_tombstone(issuer, subject):
        raise DesktopAuthError('desktop-token-revoked', 401, reason='account_deleted')
    raw_jti = payload.get('jti')
    if raw_jti is not None and (not isinstance(raw_jti, str) or len(raw_jti) > 128):
        raise DesktopAuthError('desktop-token-malformed', 401)
    jti = raw_jti.strip() if isinstance(raw_jti, str) else ''
    if jti and DesktopTokenRevocation.objects.filter(issuer=issuer, jti=jti).exists():
        raise DesktopAuthError('desktop-token-revoked', 401)
    revocations = DesktopTokenRevocation.objects.filter(issuer=issuer, subject=subject, jti='')
    timestamps = []
    raw_iat = payload.get('iat')
    if raw_iat is not None:
        timestamps.append(_parse_jwt_timestamp(raw_iat))
    raw_auth_time = payload.get('auth_time')
    if raw_auth_time is not None:
        timestamps.append(_parse_jwt_timestamp(raw_auth_time))
    if isinstance(id_claims, dict) and id_claims.get('auth_time') is not None:
        timestamps.append(_parse_jwt_timestamp(id_claims.get('auth_time')))
    if timestamps:
        effective_ts = min(timestamps)
        revocations = revocations.filter(revoked_before__gte=effective_ts)
    # A legacy token without iat/auth_time cannot prove it was minted after a subject cutoff.
    if revocations.exists():
        raise DesktopAuthError('desktop-token-revoked', 401)


def _config():
    issuer = os.environ.get('SAGE_DESKTOP_OIDC_ISSUER', '').strip()
    jwks_uri = os.environ.get('SAGE_DESKTOP_OIDC_JWKS_URI', '').strip()
    if issuer == '' or jwks_uri == '':
        raise DesktopAuthError('desktop-auth-unconfigured', 503)
    return {
        'issuer': issuer,
        'jwks_uri': jwks_uri,
        'audience': os.environ.get('SAGE_DESKTOP_OIDC_AUDIENCE', DEFAULT_AUDIENCE).strip() or DEFAULT_AUDIENCE,
        'client_id': os.environ.get('SAGE_DESKTOP_OIDC_CLIENT_ID', DEFAULT_CLIENT_ID).strip() or DEFAULT_CLIENT_ID,
        'scope': os.environ.get('SAGE_DESKTOP_OIDC_SCOPE', DEFAULT_SCOPE).strip() or DEFAULT_SCOPE,
    }


def reset_jwks_cache():
    with _jwks_lock:
        _jwks_cache.clear()


def _b64url(value):
    padding_needed = '=' * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(value + padding_needed)
    except (ValueError, TypeError) as error:
        raise DesktopAuthError('desktop-token-malformed', 401) from error


def _json_object(raw):
    try:
        parsed = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DesktopAuthError('desktop-token-malformed', 401) from error
    if not isinstance(parsed, dict):
        raise DesktopAuthError('desktop-token-malformed', 401)
    return parsed


def _fetch_jwks(uri):
    try:
        response = requests.get(uri, timeout=JWKS_TIMEOUT_SECONDS, allow_redirects=False)
    except requests.RequestException as error:
        raise DesktopAuthError('desktop-jwks-unavailable', 503) from error
    if response.status_code != 200 or len(response.content) > MAX_JWKS_BYTES:
        raise DesktopAuthError('desktop-jwks-unavailable', 503)
    try:
        document = response.json()
    except ValueError as error:
        raise DesktopAuthError('desktop-jwks-unavailable', 503) from error
    keys = document.get('keys') if isinstance(document, dict) else None
    if not isinstance(keys, list) or not keys or len(keys) > MAX_JWKS_KEYS:
        raise DesktopAuthError('desktop-jwks-unavailable', 503)
    parsed = []
    for key in keys:
        if not isinstance(key, dict) or key.get('use', 'sig') != 'sig':
            continue
        if not isinstance(key.get('kid'), str) or key['kid'] == '':
            continue
        if key.get('kty') == 'RSA' and isinstance(key.get('n'), str) and isinstance(key.get('e'), str):
            parsed.append(key)
        elif key.get('kty') == 'EC' and isinstance(key.get('crv'), str) \
                and isinstance(key.get('x'), str) and isinstance(key.get('y'), str):
            parsed.append(key)
    if not parsed:
        raise DesktopAuthError('desktop-jwks-unavailable', 503)
    return parsed


def _load_jwks(uri, *, force=False):
    now = time.monotonic()
    with _jwks_lock:
        cached = _jwks_cache.get(uri)
        if cached is not None and not force and now - cached[0] < JWKS_TTL_SECONDS:
            return cached[1]
    keys = _fetch_jwks(uri)
    with _jwks_lock:
        _jwks_cache[uri] = (now, keys)
    return keys


def _public_key(key):
    if key['kty'] == 'RSA':
        n = int.from_bytes(_b64url(key['n']), 'big')
        e = int.from_bytes(_b64url(key['e']), 'big')
        return rsa.RSAPublicNumbers(e, n).public_key()
    curve = {'P-256': ec.SECP256R1(), 'P-384': ec.SECP384R1(), 'P-521': ec.SECP521R1()}.get(key['crv'])
    if curve is None:
        raise DesktopAuthError('desktop-token-unknown-key', 401)
    x = int.from_bytes(_b64url(key['x']), 'big')
    y = int.from_bytes(_b64url(key['y']), 'big')
    return ec.EllipticCurvePublicNumbers(x, y, curve).public_key()


def _verify(alg, key, signing_input, signature):
    if alg.startswith('RS'):
        key.verify(signature, signing_input, padding.PKCS1v15(), ALLOWED_ALGORITHMS[alg][0]())
        return
    if len(signature) % 2 != 0:
        raise DesktopAuthError('desktop-token-signature-invalid', 401)
    half = len(signature) // 2
    der = encode_dss_signature(
        int.from_bytes(signature[:half], 'big'),
        int.from_bytes(signature[half:], 'big'),
    )
    key.verify(der, signing_input, ec.ECDSA(ALLOWED_ALGORITHMS[alg][0]()))


def _token_from_request(request):
    header = request.META.get('HTTP_AUTHORIZATION', '')
    if not isinstance(header, str) or not header.startswith('Bearer '):
        raise DesktopAuthError('desktop-bearer-required', 401)
    token = header[len('Bearer '):].strip()
    if token == '' or len(token) > MAX_TOKEN_BYTES or any(char.isspace() for char in token):
        raise DesktopAuthError('desktop-token-malformed', 401)
    return token


def _validate_claims(payload, config, now):
    if payload.get('iss') != config['issuer']:
        raise DesktopAuthError('desktop-token-issuer-mismatch', 401)
    audience = payload.get('aud')
    audiences = audience if isinstance(audience, list) else [audience]
    if config['audience'] not in audiences:
        raise DesktopAuthError('desktop-token-audience-mismatch', 401)
    if payload.get('client_id') != config['client_id']:
        raise DesktopAuthError('desktop-token-client-mismatch', 401)
    subject = payload.get('sub')
    if not isinstance(subject, str) or subject == '' or len(subject) > 255:
        raise DesktopAuthError('desktop-token-malformed', 401)
    expires = payload.get('exp')
    if not isinstance(expires, (int, float)) or isinstance(expires, bool):
        raise DesktopAuthError('desktop-token-malformed', 401)
    if expires <= now - CLOCK_SKEW_SECONDS:
        raise DesktopAuthError('desktop-token-expired', 401)
    not_before = payload.get('nbf')
    if not_before is not None:
        if not isinstance(not_before, (int, float)) or isinstance(not_before, bool):
            raise DesktopAuthError('desktop-token-malformed', 401)
        if not_before > now + CLOCK_SKEW_SECONDS:
            raise DesktopAuthError('desktop-token-not-yet-valid', 401)
    scope = payload.get('scope')
    scopes = scope.split() if isinstance(scope, str) else []
    required_scope = config['scope']
    accepted_scopes = (
        required_scope if isinstance(required_scope, (tuple, list, set, frozenset)) else (required_scope,)
    )
    if not any(req in scopes for req in accepted_scopes):
        raise DesktopAuthError('desktop-token-scope-denied', 403)
    return subject, scopes


def _verify_desktop_id_token(raw_id_token, access_claims, config, now, *, allow_force_refresh=True):
    """Verify a companion OIDC ID token sent in `X-Sage-Oidc-Id-Token` against the same JWKS cache."""
    if (not isinstance(raw_id_token, str) or raw_id_token == ''
            or len(raw_id_token) > MAX_TOKEN_BYTES
            or any(char.isspace() for char in raw_id_token)):
        raise DesktopAuthError('invalid-id-token', 401)
    parts = raw_id_token.split('.')
    if len(parts) != 3:
        raise DesktopAuthError('invalid-id-token', 401)
    try:
        header = _json_object(_b64url(parts[0]))
    except DesktopAuthError as error:
        raise DesktopAuthError('invalid-id-token', 401) from error
    alg = header.get('alg')
    kid = header.get('kid')
    if alg not in ALLOWED_ALGORITHMS or not isinstance(kid, str) or kid == '':
        raise DesktopAuthError('invalid-id-token', 401)
    keys = _load_jwks(config['jwks_uri'])
    key = next((candidate for candidate in keys if candidate.get('kid') == kid), None)
    if key is None and allow_force_refresh:
        keys = _load_jwks(config['jwks_uri'], force=True)
        key = next((candidate for candidate in keys if candidate.get('kid') == kid), None)
    if key is None or key.get('alg', alg) != alg:
        raise DesktopAuthError('invalid-id-token', 401)
    if ALLOWED_ALGORITHMS[alg][1] == 'RSA' and key['kty'] != 'RSA':
        raise DesktopAuthError('invalid-id-token', 401)
    if ALLOWED_ALGORITHMS[alg][1] != 'RSA' and key.get('crv') != ALLOWED_ALGORITHMS[alg][1]:
        raise DesktopAuthError('invalid-id-token', 401)
    try:
        signing_input = f'{parts[0]}.{parts[1]}'.encode('ascii')
        public_key = _public_key(key)
        _verify(alg, public_key, signing_input, _b64url(parts[2]))
    except (DesktopAuthError, InvalidSignature, ValueError, TypeError, UnicodeEncodeError) as error:
        raise DesktopAuthError('invalid-id-token', 401) from error
    try:
        id_claims = _json_object(_b64url(parts[1]))
    except DesktopAuthError as error:
        raise DesktopAuthError('invalid-id-token', 401) from error
    id_iss = id_claims.get('iss')
    access_iss = access_claims.get('iss')
    if (not isinstance(id_iss, str) or not id_iss
            or not isinstance(access_iss, str) or not access_iss
            or not constant_time_compare(id_iss, access_iss)):
        raise DesktopAuthError('invalid-id-token', 401)
    id_sub = id_claims.get('sub')
    access_sub = access_claims.get('sub')
    if (not isinstance(id_sub, str) or not id_sub
            or not isinstance(access_sub, str) or not access_sub
            or not constant_time_compare(id_sub, access_sub)):
        raise DesktopAuthError('invalid-id-token', 401)
    client_id = config['client_id']
    aud = id_claims.get('aud')
    if isinstance(aud, str):
        aud_ok = constant_time_compare(aud, client_id)
    elif isinstance(aud, list):
        aud_ok = any(isinstance(item, str) and constant_time_compare(item, client_id) for item in aud)
    else:
        aud_ok = False
    if not aud_ok:
        raise DesktopAuthError('invalid-id-token', 401)
    if 'azp' in id_claims:
        azp = id_claims['azp']
        if not isinstance(azp, str) or not constant_time_compare(azp, client_id):
            raise DesktopAuthError('invalid-id-token', 401)
    expires = id_claims.get('exp')
    if (not isinstance(expires, (int, float)) or isinstance(expires, bool)
            or (isinstance(expires, float) and not math.isfinite(expires))
            or expires <= now - CLOCK_SKEW_SECONDS):
        raise DesktopAuthError('invalid-id-token', 401)
    not_before = id_claims.get('nbf')
    if not_before is not None:
        if (not isinstance(not_before, (int, float)) or isinstance(not_before, bool)
                or (isinstance(not_before, float) and not math.isfinite(not_before))
                or not_before > now + CLOCK_SKEW_SECONDS):
            raise DesktopAuthError('invalid-id-token', 401)
    return id_claims


def _int_setting(name: str, env_name: str, default: int) -> int:
    val = getattr(settings, name, None)
    if val is not None:
        return int(val)
    raw = os.environ.get(env_name, '').strip()
    if raw:
        return int(raw)
    return default


class _SilentSignupThrottled(Exception):
    def __init__(self, dimension: str, id_hash: str):
        self.dimension = dimension
        self.id_hash = id_hash
        super().__init__(dimension)


def enforce_silent_signup_abuse_gate(request, *, issuer: str, subject: str,
                                     verified_email: str, verified_phone: str):
    """D-69.1 dual-dimension anti-abuse gate before silently creating a new cloud account.

    - Dimension 1: hashed client IP (hourly default 3/3600s, daily default 5/86400s).
    - Dimension 2: hashed verified phone/email identifier (daily default 2/86400s).
    Fails closed to 403 `desktop-account-not-linked` + `activation_url`, writes
    `AuditEvent('auth.desktop_silent_provisioning_throttled')`, and emits a
    sanitized warning log with zero plaintext PII.
    """
    from .http import client_ip
    from .views import throttle

    ip_hourly = _int_setting(
        'DESKTOP_SILENT_SIGNUP_IP_HOURLY_LIMIT',
        'SAGE_DESKTOP_SILENT_SIGNUP_IP_HOURLY_LIMIT',
        3,
    )
    ip_daily = _int_setting(
        'DESKTOP_SILENT_SIGNUP_IP_DAILY_LIMIT',
        'SAGE_DESKTOP_SILENT_SIGNUP_IP_DAILY_LIMIT',
        5,
    )
    id_daily = _int_setting(
        'DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT',
        'SAGE_DESKTOP_SILENT_SIGNUP_IDENTIFIER_DAILY_LIMIT',
        2,
    )
    ip_addr = client_ip(request) or 'unknown'
    ip_hash = _sha256_hex(ip_addr)
    sub_hash = _sha256_hex(f'{issuer}\0{subject}')
    phone_hash = _sha256_hex('phone:' + verified_phone) if verified_phone else ''
    email_hash = _sha256_hex('email:' + verified_email.lower()) if verified_email else ''
    try:
        with transaction.atomic():
            if not throttle(f'desktop-silent-ip-1h:{ip_hash}', ip_hourly, window_seconds=3600):
                raise _SilentSignupThrottled('ip_hourly', phone_hash or email_hash)
            if not throttle(f'desktop-silent-ip-24h:{ip_hash}', ip_daily, window_seconds=86400):
                raise _SilentSignupThrottled('ip_daily', phone_hash or email_hash)
            if phone_hash and not throttle(f'desktop-silent-id-24h:{phone_hash}', id_daily, window_seconds=86400):
                raise _SilentSignupThrottled('phone_daily', phone_hash)
            if email_hash and not throttle(f'desktop-silent-id-24h:{email_hash}', id_daily, window_seconds=86400):
                raise _SilentSignupThrottled('email_daily', email_hash)
    except _SilentSignupThrottled as throttled:
        req_id = getattr(request, 'request_id', None) or uuid.uuid4()
        AuditEvent.objects.create(
            actor=None,
            account=None,
            action='auth.desktop_silent_provisioning_throttled',
            request_id=req_id,
        )
        logger.warning(
            'desktop_silent_provisioning_throttled dimension=%s sub_hash=%s ip_hash=%s id_hash=%s request_id=%s',
            throttled.dimension,
            sub_hash,
            ip_hash,
            throttled.id_hash,
            req_id,
        )
        raise DesktopAuthError(
            'desktop-account-not-linked',
            403,
            activation_url=DESKTOP_ACTIVATION_URL,
        ) from throttled


def authenticate_desktop_request(request, scope=None):
    """Return the mapped Django user or raise DesktopAuthError.

    Supports:
      - Version negotiation floor (`X-Sage-Desktop-Version` / `X-Sage-Contract-Epoch` -> HTTP 426)
      - D-72 instant revocation via `DesktopTokenRevocation` (`401 desktop-token-revoked`)
        including `auth_time` fencing across access token and companion ID token
      - D-69.1 symmetric silent provisioning for verified email or verified E.164 phone,
        guarded by probe rate limits (429) and dual-dimension new-signup abuse gate (403).
    """
    _enforce_version_negotiation(request)
    config = _config()
    if scope is not None:
        config['scope'] = scope
    token = _token_from_request(request)
    parts = token.split('.')
    if len(parts) != 3:
        raise DesktopAuthError('desktop-token-malformed', 401)
    header = _json_object(_b64url(parts[0]))
    alg = header.get('alg')
    kid = header.get('kid')
    if alg not in ALLOWED_ALGORITHMS or not isinstance(kid, str) or kid == '':
        raise DesktopAuthError('desktop-token-unsupported-algorithm', 401)
    keys = _load_jwks(config['jwks_uri'])
    jwks_force_refreshed = False
    key = next((candidate for candidate in keys if candidate.get('kid') == kid), None)
    if key is None:
        jwks_force_refreshed = True
        keys = _load_jwks(config['jwks_uri'], force=True)
        key = next((candidate for candidate in keys if candidate.get('kid') == kid), None)
    if key is None or key.get('alg', alg) != alg:
        raise DesktopAuthError('desktop-token-unknown-key', 401)
    if ALLOWED_ALGORITHMS[alg][1] == 'RSA' and key['kty'] != 'RSA':
        raise DesktopAuthError('desktop-token-unknown-key', 401)
    if ALLOWED_ALGORITHMS[alg][1] != 'RSA' and key.get('crv') != ALLOWED_ALGORITHMS[alg][1]:
        raise DesktopAuthError('desktop-token-unknown-key', 401)
    signing_input = f'{parts[0]}.{parts[1]}'.encode('ascii')
    try:
        public_key = _public_key(key)
    except (ValueError, TypeError) as error:
        raise DesktopAuthError('desktop-token-unknown-key', 401) from error
    try:
        _verify(alg, public_key, signing_input, _b64url(parts[2]))
    except InvalidSignature as error:
        raise DesktopAuthError('desktop-token-signature-invalid', 401) from error
    payload = _json_object(_b64url(parts[1]))
    now = time.time()
    subject, scopes = _validate_claims(payload, config, now)
    _check_token_revocation(config['issuer'], subject, payload)
    raw_id_token = (request.headers.get('X-Sage-Oidc-Id-Token') or '').strip()
    id_claims = None
    if raw_id_token:
        id_claims = _verify_desktop_id_token(
            raw_id_token,
            payload,
            config,
            now,
            allow_force_refresh=not jwks_force_refreshed,
        )
        if id_claims.get('auth_time') is not None:
            _check_token_revocation(config['issuer'], subject, payload, id_claims=id_claims)
    request.desktop_token_scopes = set(scopes)
    try:
        mapping = ExternalIdentity.objects.select_related('user').get(
            issuer=config['issuer'], subject=subject)
    except ExternalIdentity.DoesNotExist as error:
        if _account_deleted_tombstone(config['issuer'], subject):
            raise DesktopAuthError('desktop-token-revoked', 401, reason='account_deleted') from error
        access_has_email = isinstance(payload.get('email'), str) and bool(payload.get('email').strip())
        access_has_phone = isinstance(payload.get('phone_number'), str) and bool(payload.get('phone_number').strip())
        access_has_contact = access_has_email or access_has_phone
        not_linked_activation_url = DESKTOP_ACTIVATION_URL
        from .oidc_rp import OidcFailure, _display_name, _verified_oidc_phone
        if not access_has_contact and id_claims is not None:
            if id_claims.get('email_verified') is True:
                raw_id_email = id_claims.get('email')
                if raw_id_email is not None and not isinstance(raw_id_email, str):
                    raise DesktopAuthError('invalid-id-token', 401)
                verified_email = (raw_id_email or '').strip() or None
            else:
                verified_email = None
            try:
                verified_phone = _verified_oidc_phone(id_claims)
            except OidcFailure as phone_err:
                enforce_desktop_provisioning_rate_limit(request)
                raise DesktopAuthError(
                    'desktop-account-not-linked', 403, activation_url=DESKTOP_ACTIVATION_URL,
                ) from phone_err
            if not verified_email and not verified_phone:
                enforce_desktop_provisioning_rate_limit(request)
                raise DesktopAuthError(
                    'desktop-account-not-linked', 403, activation_url=DESKTOP_ACTIVATION_URL,
                ) from error
            display_name = _display_name(id_claims)
            not_linked_activation_url = DESKTOP_ACTIVATION_URL
        else:
            raw_email = payload.get('email') if payload.get('email_verified') is True else None
            verified_email = raw_email.strip() if isinstance(raw_email, str) and raw_email.strip() else None
            verified_phone = None
            if payload.get('phone_number_verified') is True:
                if not isinstance(payload.get('phone_number'), str):
                    enforce_desktop_provisioning_rate_limit(request)
                    raise DesktopAuthError(
                        'desktop-account-not-linked', 403, activation_url=DESKTOP_ACTIVATION_URL,
                    ) from error
                verified_phone = verified_phone_from_claims(payload)
                if verified_phone is None:
                    enforce_desktop_provisioning_rate_limit(request)
                    raise DesktopAuthError(
                        'desktop-account-not-linked', 403, activation_url=DESKTOP_ACTIVATION_URL,
                    ) from error
            if not verified_email and not verified_phone:
                enforce_desktop_provisioning_rate_limit(request)
                raise DesktopAuthError(
                    'desktop-account-not-linked', 403, activation_url=DESKTOP_ACTIVATION_URL,
                ) from error
            display_name = _display_name(payload)
        try:
            norm_email = _normalize_email(verified_email)
            norm_phone = _normalize_phone(verified_phone)
        except IdentityLinkError as norm_err:
            enforce_desktop_provisioning_rate_limit(request)
            raise DesktopAuthError(
                'desktop-account-not-linked', 403, activation_url=not_linked_activation_url,
            ) from norm_err
        matching_ids = _matching_user_ids(norm_email, norm_phone)
        if not matching_ids:
            enforce_silent_signup_abuse_gate(
                request,
                issuer=config['issuer'],
                subject=subject,
                verified_email=norm_email,
                verified_phone=norm_phone,
            )
        enforce_desktop_provisioning_rate_limit(request)
        agreement_version = None
        if getattr(settings, 'AUTH_REGISTRATION_TERMS_READY', False):
            version = getattr(settings, 'AUTH_REGISTRATION_TERMS_VERSION', '')
            if isinstance(version, str) and 1 <= len(version) <= 128:
                agreement_version = version
        try:
            linked = resolve_or_link(
                issuer=config['issuer'],
                subject=subject,
                verified_email=norm_email or None,
                verified_phone=norm_phone or None,
                display_name=display_name,
                agreement_version=agreement_version,
            )
        except IdentityLinkError as link_err:
            if link_err.code == 'ambiguous-identity':
                raise DesktopAuthError('desktop-account-ambiguous', 403) from link_err
            if link_err.code == 'account-disabled':
                raise DesktopAuthError('desktop-account-disabled', 403) from link_err
            raise DesktopAuthError(
                'desktop-account-not-linked', 403, activation_url=not_linked_activation_url,
            ) from link_err
        if linked.created:
            personal_account = BillingAccount.objects.filter(
                kind='personal', personal_owner=linked.user,
            ).first()
            AuditEvent.objects.create(
                actor=linked.user,
                account=personal_account,
                action='auth.desktop_silent_provisioned',
                request_id=getattr(request, 'request_id', None) or uuid.uuid4(),
            )
        user = linked.user
    except ExternalIdentity.MultipleObjectsReturned as error:
        raise DesktopAuthError('desktop-account-ambiguous', 403) from error
    else:
        user = mapping.user
    if not user.is_active:
        raise DesktopAuthError('desktop-account-disabled', 403)
    request.desktop_token_claims = payload
    request.desktop_token_issuer = config['issuer']
    request.desktop_token_subject = subject
    request.desktop_token_jti = (payload.get('jti') or '').strip()
    return user


def enforce_desktop_provisioning_rate_limit(request):
    """Guard desktop identity/provisioning probes with D-69 sliding windows (IP 3/h·10/d, device 2/d)."""
    from django.conf import settings
    from django.db import transaction

    from .http import client_ip
    from .views import throttle

    ip_hourly = int(getattr(settings, 'DESKTOP_PROVISIONING_IP_HOURLY_LIMIT', 3))
    ip_daily = int(getattr(settings, 'DESKTOP_PROVISIONING_IP_DAILY_LIMIT', 10))
    dev_daily = int(getattr(settings, 'DESKTOP_PROVISIONING_DEVICE_DAILY_LIMIT', 2))
    legacy_ip = int(getattr(settings, 'DESKTOP_PROVISIONING_IP_LIMIT', max(ip_hourly, ip_daily)))
    legacy_device = int(getattr(settings, 'DESKTOP_PROVISIONING_DEVICE_LIMIT', dev_daily))
    ip_hourly, ip_daily = min(ip_hourly, legacy_ip), min(ip_daily, legacy_ip)
    dev_daily = min(dev_daily, legacy_device)
    ip_addr = client_ip(request) or 'unknown'
    device_fp = (request.headers.get('X-Desktop-Device-Fingerprint') or '').strip()[:128]
    with transaction.atomic():
        if not throttle(f'desktop-prov-ip-1h:{ip_addr}', ip_hourly, window_seconds=3600):
            raise DesktopAuthError('PROVISIONING_RATE_LIMITED', 429, retry_after=3600)
        if not throttle(f'desktop-prov-ip-24h:{ip_addr}', ip_daily, window_seconds=86400):
            raise DesktopAuthError('PROVISIONING_RATE_LIMITED', 429, retry_after=86400)
        if device_fp and not throttle(f'desktop-prov-dev-24h:{device_fp}', dev_daily, window_seconds=86400):
            raise DesktopAuthError('PROVISIONING_RATE_LIMITED', 429, retry_after=86400)


@csrf_exempt
def desktop_account(request):
    if request.method != 'GET':
        return JsonResponse({'state': 'refused', 'code': 'desktop-method-not-allowed'}, status=405)
    try:
        # Provisioning rate limits apply only on unlinked first-login probes inside
        # `authenticate_desktop_request`, never on normal linked account reads (W0-05 / F5).
        user = authenticate_desktop_request(request)
    except DesktopAuthError as error:
        return desktop_auth_error_response(error)
    return JsonResponse({
        'state': 'read',
        'account': {
            'id': str(user.pk),
            'displayName': desktop_display_name(user),
            'email': _desktop_account_email(user),
        },
    })


@csrf_exempt
def desktop_token_revoke(request):
    """Self logout accepts only the verified bearer, never a cookie-selected user."""
    if request.method != 'POST':
        return JsonResponse({'state': 'refused', 'code': 'desktop-method-not-allowed'}, status=405)
    try:
        user = authenticate_desktop_request(request)
        request.user = user
        from django.core.exceptions import RequestDataTooBig
        try:
            raw = request.body
        except RequestDataTooBig as error:
            raise DesktopAuthError('desktop-request-too-large', 413) from error
        if len(raw) > 4096:
            raise DesktopAuthError('desktop-request-too-large', 413)
        data = {}
        if raw:
            if request.content_type != 'application/json':
                raise DesktopAuthError('desktop-content-type-required', 415)
            try:
                data = json.loads(raw)
            except (ValueError, UnicodeDecodeError, RecursionError) as error:
                raise DesktopAuthError('desktop-request-invalid', 400) from error
        if not isinstance(data, dict) or set(data) - {'reason'}:
            raise DesktopAuthError('desktop-request-invalid', 400)
        reason = data.get('reason', 'desktop_self_logout')
        if not isinstance(reason, str) or len(reason) > 200 or not reason.strip():
            raise DesktopAuthError('desktop-request-invalid', 400)
        clean_reason = reason.strip()
        with transaction.atomic():
            revoke_desktop_token(request.desktop_token_issuer, request.desktop_token_subject,
                                 jti=request.desktop_token_jti, reason=clean_reason, revoked_by=user)
            account = BillingAccount.objects.filter(kind='personal', personal_owner=user).first()
            AuditEvent.objects.create(actor=user, account=account, action='desktop.token_revoked',
                                      request_id=uuid.uuid4())
        if not request.desktop_token_jti:
            revoke_logto_user_grants(
                request.desktop_token_issuer,
                request.desktop_token_subject,
                reason=clean_reason,
                desktop_only=True,
            )
    except DesktopAuthError as error:
        return desktop_auth_error_response(error)
    return JsonResponse({'state': 'revoked', 'revoked': True, 'jti': bool(request.desktop_token_jti)})
