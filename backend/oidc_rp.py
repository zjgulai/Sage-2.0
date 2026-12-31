"""Website OIDC RP for Logto.

The browser talks to this module only through same-origin JSON endpoints. The
authorization code and ID token stay server-side; the Django session remains
the website session. Every failure is fail-closed and returns a fixed code.
"""
import base64
import hashlib
import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import urlencode, urlsplit

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from google.auth import exceptions as google_exceptions
from google.auth import jwt as google_jwt
from django.conf import settings
from django.contrib.auth import login, logout as django_logout
from django.core.signals import setting_changed
from django.db import DatabaseError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils.crypto import constant_time_compare

from .account import register_session, revoke_current_session
from .authentication import legal_terms_published
from .http import error
from .identity_link import IdentityLinkError, resolve_or_link, verified_phone_from_claims
from .models import AuditEvent
from .views import digest, payload

logger = logging.getLogger('sage')

CALLBACK_PATH = '/api/auth/oidc/callback'
FLOW_SESSION_KEY = 'oidc_flow'
ID_TOKEN_SESSION_KEY = 'oidc_id_token'
HTTP_TIMEOUT_SECONDS = 10
MAX_DOCUMENT_BYTES = 65536
MAX_ID_TOKEN_BYTES = 16384
MAX_JWKS_KEYS = 20
SUBJECT_PATTERN = re.compile(r'^[\x21-\x7e]{1,255}$')
_LOGTO_DIGITS_PHONE_PATTERN = re.compile(r'^[1-9][0-9]{6,19}$')
NAME_MAX_LENGTH = 150
CACHE_TTL_SECONDS = 300
JWKS_FORCE_REFRESH_SECONDS = 5
_cache_lock = threading.Condition()
_generation = 0
_discovery_cache = {}
_jwks_cache = {}
_jwks_forced_at = {}
_jwks_failures = {}
_jwks_inflight = {}


def reset_caches():
    global _generation
    with _cache_lock:
        _generation += 1
        _discovery_cache.clear()
        _jwks_cache.clear()
        _jwks_forced_at.clear()
        _jwks_failures.clear()
        _jwks_inflight.clear()
        _cache_lock.notify_all()


def _cache_scope_changed(*, setting, **kwargs):
    # Discovery and JWKS are derived from OIDC_* settings; never reuse them
    # across a configuration change (including override_settings contexts).
    if setting.startswith('OIDC_'):
        reset_caches()


setting_changed.connect(_cache_scope_changed, dispatch_uid='oidc_rp.cache_scope')


class OidcFailure(Exception):
    """Named failure; never carries provider text or tokens.

    `stage` is a fixed internal label used only for server-side logging so a
    fail-closed rejection can be told apart without leaking anything to the browser.
    """

    def __init__(self, code, stage=None):
        self.code = code
        self.stage = stage
        super().__init__(code)


class _JwksFetch:
    __slots__ = ('generation', 'scope', 'snapshot', 'force', 'keys', 'error', 'done')

    def __init__(self, generation, scope, snapshot, force):
        self.generation = generation
        self.scope = scope
        self.snapshot = snapshot
        self.force = force
        self.keys = None
        self.error = None
        self.done = False


def _host_allowed(host):
    if not host:
        return False
    host = host.lower()
    for allowed in settings.ALLOWED_HOSTS:
        allowed = str(allowed).lower()
        if allowed == '*' or host == allowed or (allowed.startswith('.') and host.endswith(allowed)):
            return True
    return False


def _https_url(value, *, path=None):
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
        return False
    if parsed.query or parsed.fragment:
        return False
    if path is not None and parsed.path != path:
        return False
    return True


def ready():
    """Configuration is complete enough to start a login; no network is used."""
    if not getattr(settings, 'AUTH_OIDC_ENABLED', False):
        return False
    if not all((settings.OIDC_ISSUER, settings.OIDC_CLIENT_ID, settings.OIDC_CLIENT_SECRET,
                settings.OIDC_REDIRECT_URI, settings.OIDC_POST_LOGOUT_REDIRECT_URI)):
        return False
    if not _https_url(settings.OIDC_ISSUER):
        return False
    redirect = urlsplit(settings.OIDC_REDIRECT_URI)
    if not _https_url(settings.OIDC_REDIRECT_URI, path=CALLBACK_PATH):
        return False
    if not _host_allowed(redirect.hostname):
        return False
    post_logout = urlsplit(settings.OIDC_POST_LOGOUT_REDIRECT_URI)
    if not _https_url(settings.OIDC_POST_LOGOUT_REDIRECT_URI) or not _host_allowed(post_logout.hostname):
        return False
    scopes = set(settings.OIDC_SCOPE.split())
    return 'openid' in scopes and 'email' in scopes and 'offline_access' not in scopes


def _b64url_decode(value):
    if not isinstance(value, str):
        raise OidcFailure('OIDC_REJECTED')
    try:
        return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    except (ValueError, TypeError) as exc:
        raise OidcFailure('OIDC_REJECTED') from exc


def _jwk_pem(key):
    if not isinstance(key, dict) or key.get('use') not in (None, 'sig'):
        return None
    kid = key.get('kid')
    if not isinstance(kid, str) or not kid:
        return None
    try:
        if key.get('kty') == 'RSA':
            if key.get('alg') not in (None, 'RS256'):
                return None
            n = int.from_bytes(_b64url_decode(key.get('n')), 'big')
            e = int.from_bytes(_b64url_decode(key.get('e')), 'big')
            public = rsa.RSAPublicNumbers(e, n).public_key()
        elif key.get('kty') == 'EC':
            curves = {'P-256': (ec.SECP256R1, 'ES256'), 'P-384': (ec.SECP384R1, 'ES384')}
            curve_info = curves.get(key.get('crv'))
            if curve_info is None or key.get('alg') not in (None, curve_info[1]):
                return None
            x = int.from_bytes(_b64url_decode(key.get('x')), 'big')
            y = int.from_bytes(_b64url_decode(key.get('y')), 'big')
            public = ec.EllipticCurvePublicNumbers(x, y, curve_info[0]()).public_key()
        else:
            return None
        return kid, public.public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    except (ValueError, TypeError, OidcFailure):
        return None


def _jwt_header(raw):
    parts = raw.split('.')
    if len(parts) != 3:
        raise OidcFailure('OIDC_REJECTED', 'header')
    try:
        header = json.loads(_b64url_decode(parts[0]).decode('utf-8'))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OidcFailure('OIDC_REJECTED', 'header') from exc
    if not isinstance(header, dict):
        raise OidcFailure('OIDC_REJECTED', 'header')
    return header


def _fetch_json(url, *, max_bytes):
    try:
        response = requests.get(url, timeout=HTTP_TIMEOUT_SECONDS, allow_redirects=False)
        if response.status_code != 200 or len(response.content) > max_bytes:
            raise OidcFailure('OIDC_UNAVAILABLE')
        document = response.json()
    except OidcFailure:
        raise
    except (requests.RequestException, ValueError, TypeError) as exc:
        raise OidcFailure('OIDC_UNAVAILABLE') from exc
    if not isinstance(document, dict):
        raise OidcFailure('OIDC_UNAVAILABLE')
    return document


def _discovery():
    issuer = settings.OIDC_ISSUER
    base = issuer.rstrip('/')
    now = time.monotonic()
    with _cache_lock:
        cached = _discovery_cache.get(base)
        if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
            return dict(cached[1])
        generation = _generation
    document = _fetch_json(base + '/.well-known/openid-configuration', max_bytes=MAX_DOCUMENT_BYTES)
    if document.get('issuer') != issuer:
        raise OidcFailure('OIDC_UNAVAILABLE')
    for key in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
        if not _https_url(document.get(key)):
            raise OidcFailure('OIDC_UNAVAILABLE')
    if 'end_session_endpoint' in document and not _https_url(document.get('end_session_endpoint')):
        raise OidcFailure('OIDC_UNAVAILABLE')
    with _cache_lock:
        if _generation == generation:
            _discovery_cache[base] = (time.monotonic(), dict(document))
    return document


def _jwks_certs(keys):
    certs = {}
    for key in keys:
        parsed = _jwk_pem(key)
        if parsed is not None:
            certs[parsed[0]] = parsed[1]
    return certs


def _keys_fingerprint(keys):
    return sorted(json.dumps(key, sort_keys=True, separators=(',', ':')) for key in keys)


def _load_jwks(uri, *, issuer=None, force=False):
    base = (issuer if isinstance(issuer, str) and issuer else settings.OIDC_ISSUER).rstrip('/')
    scope = (base, uri)
    while True:
        now = time.monotonic()
        with _cache_lock:
            generation = _generation
            cached = _jwks_cache.get(scope)
            fresh = cached is not None and now - cached[0] < CACHE_TTL_SECONDS
            if fresh and not force:
                return list(cached[1]), False
            failure = _jwks_failures.get(scope)
            failure_recent = (
                failure is not None and now - failure[0] < JWKS_FORCE_REFRESH_SECONDS)
            inflight = _jwks_inflight.get(scope)
            if fresh:
                # Fresh cache: concurrent force callers reuse the snapshot instead
                # of blocking on or starting another provider fetch.
                if inflight is not None and inflight.generation == generation:
                    return list(cached[1]), False
                if failure_recent:
                    raise OidcFailure(failure[1], failure[2])
                forced_at = _jwks_forced_at.get(scope)
                if forced_at is not None and now - forced_at < JWKS_FORCE_REFRESH_SECONDS:
                    return list(cached[1]), False
                _jwks_forced_at[scope] = now
                attempt = _JwksFetch(generation, scope, cached, True)
                _jwks_inflight[scope] = attempt
            else:
                # Cold or expired cache: coalesce all concurrent callers onto one
                # per-scope fetch; waiters are woken on completion or reset.
                if inflight is not None and inflight.generation == generation:
                    while (not inflight.done and _generation == generation and
                            _jwks_inflight.get(scope) is inflight):
                        _cache_lock.wait()
                    if _generation != generation:
                        continue
                    if inflight.done:
                        if inflight.error is not None:
                            raise OidcFailure(inflight.error.code, inflight.error.stage)
                        if inflight.keys is not None:
                            return list(inflight.keys), True
                    continue
                if failure_recent:
                    raise OidcFailure(failure[1], failure[2])
                attempt = _JwksFetch(generation, scope, cached, bool(force))
                _jwks_inflight[scope] = attempt
        try:
            try:
                document = _fetch_json(uri, max_bytes=MAX_DOCUMENT_BYTES)
                keys = document.get('keys')
                if not isinstance(keys, list) or not keys or len(keys) > MAX_JWKS_KEYS:
                    raise OidcFailure('OIDC_REJECTED', 'jwks')
                keys_copy = list(keys)
                fingerprint = _keys_fingerprint(keys_copy)
                fetched_at = time.monotonic()
            except BaseException as exc:
                failure_error = exc if isinstance(exc, OidcFailure) else OidcFailure('OIDC_UNAVAILABLE')
                with _cache_lock:
                    attempt.error = failure_error
                    if _generation == attempt.generation and _jwks_inflight.get(scope) is attempt:
                        failed_at = time.monotonic()
                        _jwks_failures[scope] = (failed_at, failure_error.code, failure_error.stage)
                        if attempt.force:
                            _jwks_forced_at[scope] = failed_at
                if isinstance(exc, OidcFailure):
                    raise
                if isinstance(exc, Exception):
                    raise failure_error from exc
                raise
            with _cache_lock:
                committed = (
                    _generation == attempt.generation and
                    _jwks_inflight.get(scope) is attempt and
                    _jwks_cache.get(scope) is attempt.snapshot
                )
                if committed:
                    attempt.keys = keys_copy
                    _jwks_cache[scope] = (fetched_at, keys_copy)
                    _jwks_failures.pop(scope, None)
                    if attempt.force:
                        if (attempt.snapshot is not None and
                                fingerprint != _keys_fingerprint(attempt.snapshot[1])):
                            _jwks_forced_at.pop(scope, None)
                        else:
                            _jwks_forced_at[scope] = fetched_at
            if not committed:
                raise OidcFailure('OIDC_UNAVAILABLE')
            return keys_copy, True
        finally:
            with _cache_lock:
                if not attempt.done:
                    if attempt.error is None and attempt.keys is None:
                        attempt.error = OidcFailure('OIDC_UNAVAILABLE')
                    attempt.done = True
                if _jwks_inflight.get(scope) is attempt:
                    _jwks_inflight.pop(scope, None)
                _cache_lock.notify_all()


def _safe_return_to(value, language):
    from .google_auth import safe_return
    language = language if language in ('zh', 'en') else 'zh'
    return safe_return(value, language)


def _agreement_version(value):
    if not legal_terms_published():
        return None
    if value is True:
        return settings.AUTH_REGISTRATION_TERMS_VERSION
    if (isinstance(value, str) and value == settings.AUTH_REGISTRATION_TERMS_VERSION and
            value == value.strip() and 1 <= len(value) <= 128):
        return value
    return None


def _flow_error(request, code, language='zh'):
    """One-shot failure redirect. The query carries only a fixed code."""
    path = '/pages/auth-en.html' if language == 'en' else '/pages/auth.html'
    response = HttpResponse(status=303)
    response['Location'] = path + '?oidc=' + code
    _clear_callback_query(request)
    response['Cache-Control'] = 'no-store'
    response['Referrer-Policy'] = 'no-referrer'
    return response


def _clear_callback_query(request):
    request.META['QUERY_STRING'] = ''
    for key in ('RAW_URI', 'REQUEST_URI'):
        if key in request.META:
            request.META[key] = request.path


def _redirect(request, target):
    response = HttpResponse(status=303)
    response['Location'] = target
    _clear_callback_query(request)
    response['Cache-Control'] = 'no-store'
    response['Referrer-Policy'] = 'no-referrer'
    return response


def start(request):
    if request.user.is_authenticated:
        return error(request, 'ALREADY_AUTHENTICATED', 409, '当前已登录。')
    data = payload(request, ('return_to', 'language'), optional=('intent', 'agreement_acceptance'))
    language = data.get('language')
    if language not in ('zh', 'en'):
        return error(request, 'INVALID_REQUEST', 400)
    intent = data.get('intent', 'sign_in')
    if intent not in ('login', 'sign_in', 'register'):
        return error(request, 'INVALID_REQUEST', 400)
    raw_acceptance = data.get('agreement_acceptance')
    if raw_acceptance is None and legal_terms_published():
        agreement_version = settings.AUTH_REGISTRATION_TERMS_VERSION
    else:
        agreement_version = _agreement_version(raw_acceptance)
    if intent == 'register' and agreement_version is None:
        return error(request, 'TERMS_UNAVAILABLE', 422, '注册条款尚未就绪。')
    if not ready():
        return error(request, 'OIDC_UNAVAILABLE', 503, '统一登录尚未就绪。')

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    try:
        discovery = _discovery()
    except OidcFailure as exc:
        return error(request, exc.code, 503, '统一登录暂不可用。')

    request.session[FLOW_SESSION_KEY] = {
        'state_digest': digest(state),
        'nonce_digest': digest(nonce),
        'code_verifier': verifier,
        'return_to': _safe_return_to(data['return_to'], language),
        'language': language,
        'intent': intent,
        'agreement_version': agreement_version,
        'created_at': time.time(),
    }
    params = {
        'client_id': settings.OIDC_CLIENT_ID,
        'response_type': 'code',
        'redirect_uri': settings.OIDC_REDIRECT_URI,
        'scope': settings.OIDC_SCOPE,
        'state': state,
        'nonce': nonce,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
        'first_screen': 'register' if intent == 'register' else 'sign_in',
    }
    return JsonResponse({'authorization_url': discovery['authorization_endpoint'] + '?' + urlencode(params)},
                        status=201)


def _exchange_code(code, verifier, discovery):
    methods = discovery.get('token_endpoint_auth_methods_supported') or []
    basic = 'client_secret_basic' in methods and 'client_secret_post' not in methods
    data = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': settings.OIDC_REDIRECT_URI,
        'client_id': settings.OIDC_CLIENT_ID,
        'code_verifier': verifier,
    }
    auth = None
    if basic:
        auth = (settings.OIDC_CLIENT_ID, settings.OIDC_CLIENT_SECRET)
    else:
        data['client_secret'] = settings.OIDC_CLIENT_SECRET
    try:
        response = requests.post(discovery['token_endpoint'], data=data, auth=auth,
            timeout=HTTP_TIMEOUT_SECONDS, allow_redirects=False)
        if response.status_code != 200 or len(response.content) > MAX_DOCUMENT_BYTES:
            raise OidcFailure('OIDC_REJECTED', 'exchange_status')
        document = response.json()
    except OidcFailure:
        raise
    except (requests.RequestException, ValueError, TypeError) as exc:
        raise OidcFailure('OIDC_UNAVAILABLE') from exc
    if not isinstance(document, dict):
        raise OidcFailure('OIDC_REJECTED', 'exchange_shape')
    token = document.get('id_token')
    if not isinstance(token, str) or not token or len(token) > MAX_ID_TOKEN_BYTES:
        raise OidcFailure('OIDC_REJECTED', 'exchange_token')
    return token


def _decode_id_token(raw, certs):
    try:
        return google_jwt.decode(raw, certs=certs, audience=None, clock_skew_in_seconds=60)
    except (google_exceptions.GoogleAuthError, ValueError, TypeError) as exc:
        raise OidcFailure('OIDC_REJECTED', 'decode') from exc


def _verify_id_token(raw, flow, discovery):
    header = _jwt_header(raw)
    if header.get('alg') not in ('RS256', 'ES256', 'ES384'):
        raise OidcFailure('OIDC_REJECTED', 'alg')
    jwks_uri = discovery['jwks_uri']
    issuer = discovery['issuer']
    kid = header.get('kid')
    keys, fetched = _load_jwks(jwks_uri, issuer=issuer)
    certs = _jwks_certs(keys)
    force_attempted = fetched
    if isinstance(kid, str) and kid and kid not in certs and not force_attempted:
        force_attempted = True
        fresh_keys, refreshed = _load_jwks(jwks_uri, issuer=issuer, force=True)
        if refreshed:
            certs = _jwks_certs(fresh_keys)
    if not certs:
        raise OidcFailure('OIDC_REJECTED', 'jwks')
    try:
        claims = _decode_id_token(raw, certs)
    except OidcFailure:
        if force_attempted:
            raise
        # The cached key may be stale after a same-kid rotation; refresh once.
        fresh_keys, refreshed = _load_jwks(jwks_uri, issuer=issuer, force=True)
        if not refreshed:
            raise
        certs = _jwks_certs(fresh_keys)
        if not certs:
            raise OidcFailure('OIDC_REJECTED', 'jwks')
        claims = _decode_id_token(raw, certs)
    if not isinstance(claims, dict):
        raise OidcFailure('OIDC_REJECTED', 'claims')
    if not isinstance(claims.get('iss'), str) or not constant_time_compare(claims['iss'], settings.OIDC_ISSUER):
        raise OidcFailure('OIDC_REJECTED', 'iss')
    audience = claims.get('aud')
    if isinstance(audience, str):
        audience_ok = constant_time_compare(audience, settings.OIDC_CLIENT_ID)
    elif isinstance(audience, list):
        audience_ok = settings.OIDC_CLIENT_ID in audience
    else:
        audience_ok = False
    if not audience_ok:
        raise OidcFailure('OIDC_REJECTED', 'aud')
    if 'azp' in claims and (not isinstance(claims['azp'], str) or
            not constant_time_compare(claims['azp'], settings.OIDC_CLIENT_ID)):
        raise OidcFailure('OIDC_REJECTED', 'azp')
    nonce = claims.get('nonce')
    if not isinstance(nonce, str) or not constant_time_compare(digest(nonce), flow['nonce_digest']):
        raise OidcFailure('OIDC_REJECTED', 'nonce')
    if not isinstance(claims.get('sub'), str) or not SUBJECT_PATTERN.fullmatch(claims['sub']):
        raise OidcFailure('OIDC_REJECTED', 'sub')
    return claims


def _display_name(claims):
    name = claims.get('name')
    if not isinstance(name, str):
        given = claims.get('given_name') if isinstance(claims.get('given_name'), str) else ''
        family = claims.get('family_name') if isinstance(claims.get('family_name'), str) else ''
        name = (given + ' ' + family).strip()
    if not name.strip():
        for key in ('username', 'preferred_username'):
            candidate = claims.get(key)
            if isinstance(candidate, str) and candidate.strip():
                name = candidate
                break
    name = name.strip()
    if not name or len(name) > NAME_MAX_LENGTH or any(ord(char) < 32 or ord(char) == 127 for char in name):
        return None
    return name


def _verified_oidc_phone(claims):
    if claims.get('phone_number_verified') is not True:
        return None
    raw = claims.get('phone_number')
    if not isinstance(raw, str) or not raw:
        raise OidcFailure('OIDC_REJECTED', 'phone_claim')
    cleaned = re.sub(r'[\s()\-]', '', raw)
    if _LOGTO_DIGITS_PHONE_PATTERN.fullmatch(cleaned):
        cleaned = '+' + cleaned
    phone = verified_phone_from_claims({'phone_number_verified': True, 'phone_number': cleaned})
    if phone is None:
        raise OidcFailure('OIDC_REJECTED', 'phone_claim')
    return phone


def _link_error_code(code):
    if code == 'ambiguous-identity':
        return 'OIDC_IDENTITY_AMBIGUOUS'
    if code == 'account-disabled':
        return 'OIDC_ACCOUNT_DISABLED'
    if code in ('account-unavailable', 'account-inconsistent'):
        return 'OIDC_ACCOUNT_UNAVAILABLE'
    return 'OIDC_REJECTED'


def callback(request):
    for name in ('state', 'code', 'error'):
        if len(request.GET.getlist(name)) > 1:
            request.session.pop(FLOW_SESSION_KEY, None)
            return _flow_error(request, 'invalid_request')
    flow = request.session.pop(FLOW_SESSION_KEY, None)
    if not isinstance(flow, dict):
        return _flow_error(request, 'invalid_request')
    language = 'en' if flow.get('language') == 'en' else 'zh'
    if request.GET.get('error'):
        return _flow_error(request, 'provider_error', language)
    created_at = flow.get('created_at')
    if not isinstance(created_at, (int, float)) or time.time() - created_at > settings.AUTH_CODE_TTL_SECONDS:
        return _flow_error(request, 'invalid_request', language)
    state = request.GET.get('state', '')
    code = request.GET.get('code', '')
    if not isinstance(flow.get('state_digest'), str) or not isinstance(state, str) or not state or \
            not constant_time_compare(digest(state), flow['state_digest']):
        return _flow_error(request, 'invalid_request', language)
    if not isinstance(code, str) or not code or len(code) > 4096:
        return _flow_error(request, 'invalid_request', language)
    if not ready() or not isinstance(flow.get('code_verifier'), str):
        return _flow_error(request, 'unavailable', language)
    try:
        discovery = _discovery()
        raw_id_token = _exchange_code(code, flow['code_verifier'], discovery)
        claims = _verify_id_token(raw_id_token, flow, discovery)
    except OidcFailure as exc:
        code_name = 'unavailable' if exc.code == 'OIDC_UNAVAILABLE' else 'rejected'
        logger.warning('oidc_callback_rejected stage=%s code=%s request_id=%s',
                       exc.stage or 'provider', exc.code, request.request_id)
        return _flow_error(request, code_name, language)

    verified_email = claims.get('email') if claims.get('email_verified') is True else None
    if verified_email is not None and not isinstance(verified_email, str):
        logger.warning('oidc_callback_rejected stage=email_claim code=OIDC_REJECTED request_id=%s',
                       request.request_id)
        return _flow_error(request, 'rejected', language)
    try:
        verified_phone = _verified_oidc_phone(claims)
    except OidcFailure as exc:
        logger.warning('oidc_callback_rejected stage=%s code=%s request_id=%s',
                       exc.stage or 'phone_claim', exc.code, request.request_id)
        return _flow_error(request, 'rejected', language)
    try:
        with transaction.atomic():
            account = resolve_or_link(
                issuer=settings.OIDC_ISSUER,
                subject=claims['sub'],
                verified_email=verified_email,
                verified_phone=verified_phone,
                display_name=_display_name(claims),
                agreement_version=flow.get('agreement_version') or (settings.AUTH_REGISTRATION_TERMS_VERSION if legal_terms_published() else None),
            )
            login(request, account.user, backend='django.contrib.auth.backends.ModelBackend')
            register_session(request)
            AuditEvent.objects.create(actor=account.user,
                action='auth.oidc_registered' if account.created else 'auth.oidc_verified',
                request_id=request.request_id)
            request.session[ID_TOKEN_SESSION_KEY] = raw_id_token
    except IdentityLinkError as exc:
        logger.warning('oidc_callback_link_refused ref=%s request_id=%s', exc.code, request.request_id)
        return _flow_error(request, _link_error_code(exc.code).lower().replace('oidc_', ''), language)
    except DatabaseError:
        django_logout(request)
        logger.error('oidc_callback_database_unavailable request_id=%s', request.request_id)
        return _flow_error(request, 'unavailable', language)
    return _redirect(request, flow.get('return_to') or _safe_return_to('/', language))


def logout(request):
    payload(request, ())
    id_token = request.session.get(ID_TOKEN_SESSION_KEY)
    revoke_current_session(request)
    django_logout(request)
    provider_signout = False
    logout_url = None
    if ready():
        try:
            discovery = _discovery()
            endpoint = discovery.get('end_session_endpoint')
            if isinstance(endpoint, str) and _https_url(endpoint):
                params = {
                    'client_id': settings.OIDC_CLIENT_ID,
                    'post_logout_redirect_uri': settings.OIDC_POST_LOGOUT_REDIRECT_URI,
                }
                if isinstance(id_token, str) and id_token:
                    params['id_token_hint'] = id_token
                logout_url = endpoint + '?' + urlencode(params)
                provider_signout = True
        except OidcFailure:
            pass
    return JsonResponse({'ok': True, 'provider_signout': provider_signout, 'logout_url': logout_url})
