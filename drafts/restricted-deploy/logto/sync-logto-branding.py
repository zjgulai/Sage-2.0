#!/usr/bin/env python3
"""Idempotent Logto sign-in experience branding & auth policy sync/rollback helper.

Strictly limited to ALLOWED_BRAND_KEYS (6 visual/legal brand keys plus optional
signUp/signIn/signInMode policy keys); preserves all unsubmitted security
policies (e.g. mfa, socialSignIn, passwordPolicy), never embeds credentials,
and never prints secrets or tokens.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
from typing import Any
from urllib.parse import urlencode, urlsplit

ALLOWED_BRAND_KEYS = (
    'branding',
    'color',
    'termsOfUseUrl',
    'privacyPolicyUrl',
    'languageInfo',
    'customCss',
    'signUp',
    'signIn',
    'signInMode',
)
CORE_BRAND_KEYS = (
    'branding',
    'color',
    'termsOfUseUrl',
    'privacyPolicyUrl',
    'languageInfo',
    'customCss',
)
PRESERVED_SECURITY_KEYS = (
    'mfa',
    'socialSignIn',
    'passwordPolicy',
    'socialSignInConnectorTargets',
    'singleSignOnEnabled',
    'captchaPolicy',
    'sentinelPolicy',
    'emailBlocklistPolicy',
    'agreeToTermsPolicy',
)

DEFAULT_BRAND_FILE = Path(__file__).resolve().parent / 'sign-in-exp.brand.json'
DEFAULT_BACKUP_DIR = Path('/opt/sage-logto-backups')
DEFAULT_BASELINE_FILENAME = 'sign-in-exp-pre-auth2.json'
DEFAULT_DB_CONTAINER = 'sage-logto-production-logto-db-1'
DEFAULT_DB_USER = 'logto'
DEFAULT_DB_NAME = 'logto'
DEFAULT_M2M_APP_ID = 'm-default'
DEFAULT_ADMIN_TOKEN_URL = 'http://127.0.0.1:3202/oidc/token'
DEFAULT_ADMIN_HOST = '127.0.0.1:3202'
DEFAULT_CORE_API_URL = 'http://127.0.0.1:3201/api/sign-in-exp'
DEFAULT_PUBLIC_HOST = 'auth.sagegogo.com'
DEFAULT_MANAGEMENT_RESOURCE = 'https://default.logto.app/api'
DEFAULT_MANAGEMENT_SCOPE = 'all'

_APP_ID_RE = re.compile(r'^[A-Za-z0-9_-]+$')
_ROLLBACK_DEFAULT_SENTINEL = '__DEFAULT__'


def _redact(text: str, secrets_to_mask: list[str]) -> str:
    cleaned = text
    for item in secrets_to_mask:
        if item:
            cleaned = cleaned.replace(item, '[REDACTED]')
    return cleaned


def load_json_object(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f'{label} not found: {path}')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ValueError(f'{label} is not valid JSON ({path}): {exc.msg}') from exc
    if not isinstance(data, dict):
        raise ValueError(f'{label} must be a JSON object: {path}')
    return data


def validate_brand_payload(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError('Brand payload must be a JSON object')
    extra = sorted(k for k in data if k not in ALLOWED_BRAND_KEYS)
    if extra:
        raise ValueError(
            f'Brand config contains disallowed keys (only {list(ALLOWED_BRAND_KEYS)} allowed): {extra}'
        )
    missing = [k for k in CORE_BRAND_KEYS if k not in data]
    if missing:
        raise ValueError(f'Brand config missing required brand keys: {missing}')
    return {k: data[k] for k in ALLOWED_BRAND_KEYS if k in data}


def extract_rollback_payload(backup_data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(backup_data, dict):
        raise ValueError('Backup payload must be a JSON object')
    missing = [k for k in CORE_BRAND_KEYS if k not in backup_data]
    if missing:
        raise ValueError(f'Backup JSON missing expected brand keys: {missing}')
    return {k: backup_data[k] for k in ALLOWED_BRAND_KEYS if k in backup_data}


def resolve_m2m_secret(app_id: str, timeout: int) -> str:
    env_secret = os.environ.get('LOGTO_M2M_SECRET', '').strip()
    if env_secret:
        return env_secret
    if not _APP_ID_RE.match(app_id):
        raise ValueError(f'Unsafe LOGTO_M2M_APP_ID value: {app_id!r}')
    container = os.environ.get('LOGTO_DB_CONTAINER', DEFAULT_DB_CONTAINER).strip() or DEFAULT_DB_CONTAINER
    db_user = os.environ.get('LOGTO_DB_USER', DEFAULT_DB_USER).strip() or DEFAULT_DB_USER
    db_name = os.environ.get('LOGTO_DB_NAME', DEFAULT_DB_NAME).strip() or DEFAULT_DB_NAME
    sql = f"SELECT secret FROM applications WHERE id = '{app_id}' LIMIT 1;"
    cmd = ['docker', 'exec', container, 'psql', '-U', db_user, '-d', db_name, '-tA', '-c', sql]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except OSError as exc:
        raise RuntimeError(f'Unable to invoke docker exec against {container}: {exc.strerror or exc}') from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f'Timed out querying M2M secret from container {container}') from exc
    if proc.returncode != 0:
        raise RuntimeError(
            f'Failed to query M2M secret from container {container} (exit code {proc.returncode})'
        )
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f'M2M application {app_id!r} secret not found in container {container}')
    return lines[0]


def http_json_request(
    method: str,
    url: str,
    *,
    host_header: str,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 15,
    sensitive: bool = False,
) -> dict[str, Any]:
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise ValueError(f'Unsupported URL: {url}')
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    target = parsed.path or '/'
    if parsed.query:
        target = f'{target}?{parsed.query}'

    req_headers: dict[str, str] = {'Host': host_header, 'Accept': 'application/json'}
    if headers:
        req_headers.update(headers)
    if body is not None:
        req_headers['Content-Length'] = str(len(body))

    if parsed.scheme == 'https':
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(
            parsed.hostname, port, timeout=timeout, context=ssl.create_default_context()
        )
    else:
        conn = http.client.HTTPConnection(parsed.hostname, port, timeout=timeout)

    try:
        conn.request(method, target, body=body, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        status = resp.status
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError(f'{method} {parsed.path or "/"} network error: {type(exc).__name__}') from exc
    finally:
        conn.close()

    if status < 200 or status >= 300:
        detail = ''
        if not sensitive and raw:
            try:
                err_obj = json.loads(raw.decode('utf-8', errors='replace'))
                if isinstance(err_obj, dict):
                    code = err_obj.get('code') or err_obj.get('error') or ''
                    msg = err_obj.get('message') or err_obj.get('error_description') or ''
                    parts = [str(x) for x in (code, msg) if x]
                    if parts:
                        detail = f' ({": ".join(parts)})'
            except json.JSONDecodeError:
                pass
        raise RuntimeError(f'{method} {parsed.path or "/"} failed with HTTP {status}{detail}')

    try:
        decoded = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f'{method} {parsed.path or "/"} returned invalid JSON') from exc
    if not isinstance(decoded, dict):
        raise RuntimeError(f'{method} {parsed.path or "/"} returned non-object JSON')
    return decoded


def fetch_access_token(
    token_url: str,
    admin_host: str,
    app_id: str,
    secret: str,
    *,
    timeout: int,
) -> str:
    basic = base64.b64encode(f'{app_id}:{secret}'.encode('utf-8')).decode('ascii')
    resource = os.environ.get('LOGTO_MANAGEMENT_RESOURCE', DEFAULT_MANAGEMENT_RESOURCE).strip() or DEFAULT_MANAGEMENT_RESOURCE
    scope = os.environ.get('LOGTO_MANAGEMENT_SCOPE', DEFAULT_MANAGEMENT_SCOPE).strip() or DEFAULT_MANAGEMENT_SCOPE
    form_body = urlencode(
        {
            'grant_type': 'client_credentials',
            'resource': resource,
            'scope': scope,
        }
    ).encode('utf-8')
    payload = http_json_request(
        'POST',
        token_url,
        host_header=admin_host,
        headers={
            'Authorization': f'Basic {basic}',
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        body=form_body,
        timeout=timeout,
        sensitive=True,
    )
    token = payload.get('access_token')
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError('Token endpoint response did not include access_token')
    return token


def get_sign_in_exp(core_url: str, public_host: str, access_token: str, *, timeout: int) -> dict[str, Any]:
    return http_json_request(
        'GET',
        core_url,
        host_header=public_host,
        headers={'Authorization': f'Bearer {access_token}'},
        timeout=timeout,
    )


def patch_sign_in_exp(
    core_url: str,
    public_host: str,
    access_token: str,
    payload: dict[str, Any],
    *,
    timeout: int,
) -> dict[str, Any]:
    checked = validate_brand_payload(payload)
    body = json.dumps(checked, ensure_ascii=False).encode('utf-8')
    return http_json_request(
        'PATCH',
        core_url,
        host_header=public_host,
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json',
        },
        body=body,
        timeout=timeout,
    )


def ensure_secure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def write_secure_json(path: Path, data: dict[str, Any]) -> None:
    ensure_secure_dir(path.parent)
    tmp_path = path.parent / f'.{path.name}.tmp.{os.getpid()}'
    serialized = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(tmp_path, 0o600)
        with os.fdopen(fd, 'wb') as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_backup_before_patch(
    before_data: dict[str, Any],
    backup_dir: Path,
    primary_backup: Path,
) -> tuple[Path, str]:
    ensure_secure_dir(backup_dir)
    if not primary_backup.exists():
        write_secure_json(primary_backup, before_data)
        return primary_backup, 'baseline'

    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    snapshot_path = backup_dir / f'sign-in-exp-snapshot-{stamp}.json'
    if snapshot_path.exists():
        stamp_us = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        snapshot_path = backup_dir / f'sign-in-exp-snapshot-{stamp_us}.json'
    write_secure_json(snapshot_path, before_data)
    return snapshot_path, 'snapshot'


def verify_post_patch(
    before: dict[str, Any],
    desired: dict[str, Any],
    after: dict[str, Any],
) -> None:
    submitted_keys = [k for k in ALLOWED_BRAND_KEYS if k in desired]
    mismatched_submitted = [k for k in submitted_keys if after.get(k) != desired[k]]
    if mismatched_submitted:
        raise RuntimeError(
            f'Post-PATCH verification failed: submitted fields mismatch on {mismatched_submitted}'
        )
    unsubmitted_allowed = [k for k in ALLOWED_BRAND_KEYS if k not in desired]
    preserved_keys = list(dict.fromkeys([*unsubmitted_allowed, *PRESERVED_SECURITY_KEYS]))
    drifted_preserved = [k for k in preserved_keys if after.get(k) != before.get(k)]
    if drifted_preserved:
        raise RuntimeError(
            f'Post-PATCH verification failed: preserved policy fields drifted on {drifted_preserved}'
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Safely sync or roll back whitelisted Logto sign-in experience branding and auth policy fields.'
    )
    parser.add_argument(
        '--brand-file',
        type=Path,
        default=DEFAULT_BRAND_FILE,
        help=f'Path to brand JSON file (default: {DEFAULT_BRAND_FILE})',
    )
    parser.add_argument(
        '--backup-dir',
        type=Path,
        default=None,
        help=f'Directory for baseline & timestamped backups (default: {DEFAULT_BACKUP_DIR})',
    )
    parser.add_argument(
        '--backup-file',
        type=Path,
        default=None,
        help=f'Baseline backup file path (default: <backup-dir>/{DEFAULT_BASELINE_FILENAME})',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Read-only diff against live Logto; writes no backup and sends no PATCH.',
    )
    parser.add_argument(
        '--rollback',
        nargs='?',
        const=_ROLLBACK_DEFAULT_SENTINEL,
        default=None,
        metavar='PATH',
        help=f'Idempotently roll back ALLOWED_BRAND_KEYS from backup JSON (default: {DEFAULT_BACKUP_DIR / DEFAULT_BASELINE_FILENAME})',
    )
    parser.add_argument(
        '--timeout',
        type=int,
        default=15,
        help='HTTP and docker exec timeout in seconds (default: 15)',
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace, secrets_to_mask: list[str]) -> dict[str, Any]:
    env_backup_dir = os.environ.get('LOGTO_BACKUP_DIR', '').strip()
    default_backup_dir = Path(env_backup_dir) if env_backup_dir else DEFAULT_BACKUP_DIR
    if args.backup_file is not None:
        primary_backup = args.backup_file
        backup_dir = args.backup_dir if args.backup_dir is not None else primary_backup.parent
    else:
        backup_dir = args.backup_dir if args.backup_dir is not None else default_backup_dir
        primary_backup = backup_dir / DEFAULT_BASELINE_FILENAME

    is_rollback = args.rollback is not None
    if is_rollback:
        source_path = (
            primary_backup
            if args.rollback == _ROLLBACK_DEFAULT_SENTINEL
            else Path(args.rollback)
        )
        raw_source = load_json_object(source_path, 'Rollback backup file')
        desired = extract_rollback_payload(raw_source)
        mode = 'rollback-dry-run' if args.dry_run else 'rollback'
    else:
        source_path = args.brand_file
        raw_source = load_json_object(source_path, 'Brand config file')
        desired = validate_brand_payload(raw_source)
        mode = 'dry-run' if args.dry_run else 'sync'

    app_id = os.environ.get('LOGTO_M2M_APP_ID', DEFAULT_M2M_APP_ID).strip() or DEFAULT_M2M_APP_ID
    token_url = os.environ.get('LOGTO_ADMIN_TOKEN_URL', DEFAULT_ADMIN_TOKEN_URL).strip() or DEFAULT_ADMIN_TOKEN_URL
    admin_host = os.environ.get('LOGTO_ADMIN_HOST', DEFAULT_ADMIN_HOST).strip() or DEFAULT_ADMIN_HOST
    core_url = os.environ.get('LOGTO_CORE_API_URL', DEFAULT_CORE_API_URL).strip() or DEFAULT_CORE_API_URL
    public_host = os.environ.get('LOGTO_PUBLIC_HOST', DEFAULT_PUBLIC_HOST).strip() or DEFAULT_PUBLIC_HOST

    secret = resolve_m2m_secret(app_id, timeout=args.timeout)
    secrets_to_mask.append(secret)

    access_token = fetch_access_token(
        token_url,
        admin_host,
        app_id,
        secret,
        timeout=args.timeout,
    )
    secrets_to_mask.append(access_token)

    before = get_sign_in_exp(core_url, public_host, access_token, timeout=args.timeout)
    submitted_keys = [k for k in ALLOWED_BRAND_KEYS if k in desired]
    changed_keys = [k for k in submitted_keys if before.get(k) != desired[k]]
    unchanged_keys = [k for k in submitted_keys if before.get(k) == desired[k]]

    if args.dry_run:
        return {
            'status': 'ok',
            'mode': mode,
            'source_file': str(source_path),
            'core_api_url': core_url,
            'public_host': public_host,
            'submitted_keys': submitted_keys,
            'changed_keys': changed_keys,
            'unchanged_keys': unchanged_keys,
            'verified_keys': [],
            'preserved_security_keys_unchanged': True,
            'backup_path': None,
            'baseline_backup_path': str(primary_backup) if primary_backup.exists() else None,
            'backup_kind': None,
            'patched': False,
        }

    backup_path: Path | None = None
    backup_kind: str | None = None
    if not is_rollback:
        backup_path, backup_kind = write_backup_before_patch(before, backup_dir, primary_backup)

    patch_sign_in_exp(core_url, public_host, access_token, desired, timeout=args.timeout)
    after = get_sign_in_exp(core_url, public_host, access_token, timeout=args.timeout)
    verify_post_patch(before, desired, after)

    return {
        'status': 'ok',
        'mode': mode,
        'source_file': str(source_path),
        'core_api_url': core_url,
        'public_host': public_host,
        'submitted_keys': submitted_keys,
        'changed_keys': changed_keys,
        'unchanged_keys': unchanged_keys,
        'verified_keys': submitted_keys,
        'preserved_security_keys_unchanged': True,
        'backup_path': str(backup_path) if backup_path is not None else None,
        'baseline_backup_path': str(primary_backup) if primary_backup.exists() else None,
        'backup_kind': backup_kind,
        'patched': True,
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    known_secrets: list[str] = []
    env_secret = os.environ.get('LOGTO_M2M_SECRET', '').strip()
    if env_secret:
        known_secrets.append(env_secret)
    try:
        summary = run(args, known_secrets)
    except Exception as exc:
        err_payload = {
            'status': 'error',
            'error_type': type(exc).__name__,
            'message': _redact(str(exc), known_secrets),
        }
        print(json.dumps(err_payload, ensure_ascii=False), file=sys.stderr)
        return 1
    output = _redact(json.dumps(summary, ensure_ascii=False, indent=2), known_secrets)
    print(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
