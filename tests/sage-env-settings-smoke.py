#!/usr/bin/env python3
"""SAGE_* env<->settings alignment check and real Django WSGI loopback HTTP smoke."""
import os
from pathlib import Path
import re
import sys
import threading
import urllib.error
import urllib.request
from wsgiref.simple_server import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def check_env_settings_alignment():
    settings_text = (ROOT / 'backend' / 'settings.py').read_text(encoding='utf-8')
    env_vars = sorted(set(re.findall(r'SAGE_[A-Z0-9_]+', settings_text)))
    assert len(env_vars) >= 40, f'Unexpected SAGE_ env count: {len(env_vars)}'
    for required in (
        'SAGE_ENV',
        'SAGE_ALLOWED_HOSTS',
        'SAGE_DB_HOST',
        'SAGE_DB_PORT',
        'SAGE_DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT',
    ):
        assert required in env_vars, f'Missing {required} in backend/settings.py'
    for flag in (
        'BILLING_SALES_ENABLED',
        'BILLING_RENEWAL_CHARGING_ENABLED',
        'BILLING_ALIPAY_LIVE_ENABLED',
        'BILLING_ALIPAY_LIVE_REFUND_ENABLED',
        'BILLING_WECHAT_LIVE_ENABLED',
        'BILLING_WECHAT_LIVE_REFUND_ENABLED',
        'BILLING_CREDITS_PURCHASE_ENABLED',
        'BILLING_SEAT_PURCHASE_ENABLED',
        'STORE_WORKFLOW_LIVE_CHARGE_ENABLED',
    ):
        assert re.search(rf'^{flag}\s*=\s*False\b', settings_text, re.M), f'{flag} must default False'
    code_files = list((ROOT / 'backend').rglob('*.py')) + [
        ROOT / 'drafts' / 'restricted-deploy' / 'egress_proxy.py',
        ROOT / 'drafts' / 'restricted-deploy' / 'docker-entrypoint.py',
    ]
    known_code_envs = set(env_vars)
    for code_file in code_files:
        known_code_envs.update(re.findall(r'SAGE_[A-Z0-9_]+', code_file.read_text(encoding='utf-8', errors='replace')))
    infra_envs = {
        'SAGE_IMAGE_TAG', 'SAGE_STAGING_IMAGE_TAG', 'SAGE_STORE_IMAGE_TAG',
        'SAGE_DOCKER_SECRETS_DIR', 'SAGE_APP_IP', 'SAGE_GATEWAY_IP',
        'SAGE_FRONTEND_SUBNET', 'SAGE_EDGE_SUBNET', 'SAGE_STORE_SUBNET',
        'SAGE_STORE_WEB_IP', 'SAGE_STORE_APP_IP', 'SAGE_PUBLIC_HTTPS_PORT',
        'SAGE_HTTPS_PORT', 'SAGE_STAGING_PROXY_IP', 'SAGE_DOWNLOADS_DIR',
        'SAGE_STORE_EGRESS_HOSTS', 'SAGE_DB_PASSWORD',
    }
    compose_dir = ROOT / 'drafts' / 'restricted-deploy'
    for compose_file in sorted(compose_dir.glob('compose*.yaml')):
        text = compose_file.read_text(encoding='utf-8')
        for env_name in sorted(set(re.findall(r'\b(SAGE_[A-Z0-9_]+)\b', text))):
            if env_name in infra_envs:
                continue
            assert env_name in known_code_envs, f'{compose_file.name}: {env_name} missing in backend/settings or deploy code'
    return len(env_vars)


def check_django_http_smoke():
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    os.environ['SAGE_ENV'] = 'test'
    os.environ.pop('SAGE_DB_NAME', None)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
    import django
    django.setup()
    from django.core.wsgi import get_wsgi_application

    server = make_server('127.0.0.1', 0, get_wsgi_application(), handler_class=QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f'http://127.0.0.1:{port}'
        with urllib.request.urlopen(base + '/health/live', timeout=5) as resp:
            body = resp.read().decode('utf-8')
            assert resp.status == 200 and '"alive"' in body, f'/health/live failed: {resp.status} {body}'

        req_opt = urllib.request.Request(base + '/mcp/v1', method='OPTIONS')
        with urllib.request.urlopen(req_opt, timeout=5) as resp:
            assert resp.status == 204, f'OPTIONS /mcp/v1 failed: {resp.status}'

        req_evil = urllib.request.Request(
            base + '/mcp/v1',
            data=b'{}',
            method='POST',
            headers={'Origin': 'https://evil.example', 'Content-Type': 'application/json'},
        )
        try:
            urllib.request.urlopen(req_evil, timeout=5)
            raise AssertionError('Cross-origin POST /mcp/v1 unexpectedly succeeded')
        except urllib.error.HTTPError as exc:
            assert exc.code == 403, f'Expected 403 for cross-origin POST /mcp/v1, got {exc.code}'
    finally:
        server.shutdown()
        server.server_close()
    return 3


def main():
    env_count = check_env_settings_alignment()
    http_checks = check_django_http_smoke()
    print(f'sage-env-settings-smoke: PASS ({env_count} SAGE_* env refs aligned, {http_checks} Django HTTP checks)')


if __name__ == '__main__':
    main()
