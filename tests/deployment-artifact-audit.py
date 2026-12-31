#!/usr/bin/env python3
"""Static regression checks for the offline deployment artifacts."""
import ast
import base64
import copy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs


ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / 'drafts' / 'restricted-deploy'
PROD = DEPLOY / 'prod-20261107'
LOGTO = DEPLOY / 'logto'


def contents(path):
    return path.read_text(encoding='utf-8')


def extract_nginx_block(text, header):
    pattern = re.compile(re.escape(header) + r'\s*\{', re.M)
    match = pattern.search(text)
    assert match, f'Missing nginx block: {header}'
    depth = 1
    idx = match.end()
    while idx < len(text) and depth > 0:
        if text[idx] == '{':
            depth += 1
        elif text[idx] == '}':
            depth -= 1
        idx += 1
    assert depth == 0, f'Unbalanced braces in nginx block: {header}'
    return text[match.end():idx - 1]


def audit_store_vhost_hardening(store_vhost):
    # 1. /mcp/v1 disables proxy buffering for SSE/Streamable HTTP
    mcp_block = extract_nginx_block(store_vhost, 'location = /mcp/v1')
    assert 'proxy_buffering off;' in mcp_block, 'store.sagegogo.com.conf /mcp/v1 missing proxy_buffering off;'

    # 2. /oauth/device/ and /oauth/token/ 308 canonical redirects inheriting server headers
    for path, target in (
        ('/oauth/device/', 'https://store.sagegogo.com/oauth/device'),
        ('/oauth/token/', 'https://store.sagegogo.com/oauth/token'),
    ):
        block = extract_nginx_block(store_vhost, f'location = {path}')
        assert f'return 308 {target};' in block, f'store.sagegogo.com.conf {path} missing 308 redirect to {target}'
        assert 'add_header' not in block, f'store.sagegogo.com.conf {path} must inherit server-level add_header'

    # 3. Hardened CORS origin normalization & derived preflight maps
    origin_map = extract_nginx_block(store_vhost, 'map $http_origin $sage_standalone_cors_origin')
    assert 'default "";' in origin_map
    assert '*' not in origin_map
    for allowed in (
        '"https://sagegogo.com" "https://sagegogo.com";',
        '"https://sagegogo.com/" "https://sagegogo.com";',
        '"https://store.sagegogo.com" "https://store.sagegogo.com";',
        '"https://store.sagegogo.com/" "https://store.sagegogo.com";',
    ):
        assert allowed in origin_map, f'store.sagegogo.com.conf origin map missing {allowed}'

    for derived_var, expected_val in (
        ('$sage_standalone_cors_methods', '"GET, POST, OPTIONS";'),
        ('$sage_standalone_cors_headers', '"Authorization, Content-Type, Accept, MCP-Protocol-Version, Last-Event-ID";'),
        ('$sage_standalone_cors_max_age', '"86400";'),
    ):
        derived_map = extract_nginx_block(store_vhost, f'map $sage_standalone_cors_origin {derived_var}')
        assert 'default "";' in derived_map, f'{derived_var} must default to empty string'
        assert expected_val in derived_map, f'{derived_var} missing {expected_val}'

    reject_map = extract_nginx_block(
        store_vhost,
        'map "$request_method:$http_origin:$sage_standalone_cors_origin" $sage_standalone_reject_preflight',
    )
    assert 'default 0;' in reject_map
    assert '"~^OPTIONS:.+:$" 1;' in reject_map

    oauth_block = extract_nginx_block(store_vhost, r'location ~ ^/(oauth/(device|token)|install/market\.md)$')
    required_sec_headers = (
        'add_header Strict-Transport-Security "max-age=31536000" always;',
        'add_header X-Content-Type-Options nosniff always;',
        'add_header X-Frame-Options SAMEORIGIN always;',
        'add_header Referrer-Policy strict-origin-when-cross-origin always;',
        'add_header X-Robots-Tag "noindex, nofollow, noarchive" always;',
        'add_header Cache-Control "no-store" always;',
        'add_header Vary Origin always;',
    )
    for label, loc_block in (('/mcp/v1', mcp_block), ('/oauth|install', oauth_block)):
        assert 'default_type application/json;' in loc_block, f'{label} missing default_type application/json;'
        assert loc_block.index('if ($sage_standalone_reject_preflight)') < loc_block.index(
            'if ($request_method = OPTIONS)'
        ), f'{label} must evaluate preflight rejection before 204 OPTIONS'
        reject_if = extract_nginx_block(loc_block, 'if ($sage_standalone_reject_preflight)')
        assert 'default_type' not in reject_if, f'{label} default_type is invalid inside nginx if block'
        assert (
            'return 403 \'{"error":"invalid_request","error_description":"Request rejected."}\';'
            in reject_if
        )
        assert 'Access-Control-Allow-' not in reject_if, f'{label} 403 reject block leaked CORS headers'
        assert 'Access-Control-Max-Age' not in reject_if, f'{label} 403 reject block leaked Max-Age'
        for hdr_line in required_sec_headers:
            assert hdr_line in reject_if, f'{label} 403 reject block missing {hdr_line}'

        options_if = extract_nginx_block(loc_block, 'if ($request_method = OPTIONS)')
        assert 'return 204;' in options_if
        for hdr_line in required_sec_headers:
            assert hdr_line in options_if, f'{label} OPTIONS 204 block missing {hdr_line}'
        for cors_line in (
            'add_header Access-Control-Allow-Origin $sage_standalone_cors_origin always;',
            'add_header Access-Control-Allow-Methods $sage_standalone_cors_methods always;',
            'add_header Access-Control-Allow-Headers $sage_standalone_cors_headers always;',
            'add_header Access-Control-Max-Age $sage_standalone_cors_max_age always;',
        ):
            assert cors_line in options_if, f'{label} OPTIONS 204 block missing {cors_line}'


def audit_logto_branding_artifacts():
    brand_path = LOGTO / 'sign-in-exp.brand.json'
    sync_script = LOGTO / 'sync-logto-branding.py'
    assert brand_path.is_file(), f'Missing {brand_path}'
    assert sync_script.is_file(), f'Missing {sync_script}'
    assert sync_script.stat().st_mode & 0o111, 'sync-logto-branding.py must be executable (0755)'

    # Brand JSON strict schema & CSS assertions
    brand = json.loads(contents(brand_path))
    expected_keys = (
        'branding',
        'color',
        'termsOfUseUrl',
        'privacyPolicyUrl',
        'languageInfo',
        'customCss',
    )
    assert set(brand.keys()) == set(expected_keys), f'Unexpected brand JSON keys: {sorted(brand.keys())}'
    for forbidden in ('signIn', 'signUp', 'signInMode'):
        assert forbidden not in brand
    assert brand['branding'] == {
        'logoUrl': 'https://sagegogo.com/assets/brand/sage-logo-product.svg',
        'darkLogoUrl': 'https://sagegogo.com/assets/brand/sage-logo-website.svg',
        'favicon': 'https://sagegogo.com/assets/favicon.svg',
    }
    assert brand['color'] == {
        'primaryColor': '#396397',
        'darkPrimaryColor': '#7AA5DC',
        'isDarkModeEnabled': True,
    }
    assert brand['termsOfUseUrl'] == 'https://sagegogo.com/pages/terms.html'
    assert brand['privacyPolicyUrl'] == 'https://sagegogo.com/pages/privacy.html'
    assert brand['languageInfo'] == {'autoDetect': True, 'fallbackLanguage': 'zh-CN'}

    css = brand['customCss']
    assert isinstance(css, str) and css.strip()
    css_lower = css.lower()
    for banned in ('linear-gradient', 'radial-gradient', 'conic-gradient', 'body.light', 'body.dark'):
        assert banned not in css_lower, f'customCss must not contain {banned}'
    for required_token in (
        'html[data-theme="light"]',
        'html[data-theme="dark"]',
        'body.desktop',
        '[class*="_viewBox"]',
        '--color-bg-body',
        '--color-bg-float-base',
        'body.desktop [class$="_main"]',
        'button[class*="_primary"]',
        '[class*="_inputField"] > div',
        '[class*="_cardWrapper"]',
        'body.desktop [class$="_signature"]',
        '#F8FAFC',
        '#111822',
        '#FFFFFF',
        '#17202E',
        '#E2E8F0',
        '#253245',
        '#0F172A',
        '#1E293B',
        '#F1F5F9',
        '#396397',
        '#7AA5DC',
        '14px',
        '8px',
    ):
        assert required_token in css, f'customCss missing {required_token}'

    # Sync script stdlib-only check
    script_src = contents(sync_script)
    tree = ast.parse(script_src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split('.')[0]
                assert root_mod in sys.stdlib_module_names, f'Non-stdlib import: {root_mod}'
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_mod = node.module.split('.')[0]
            assert root_mod in sys.stdlib_module_names, f'Non-stdlib import: {root_mod}'

    # End-to-end mock HTTPServer tests for sync-logto-branding.py
    mock_secret = 'mock-logto-m2m-secret-do-not-leak-9f8e7d'
    mock_token = 'mock-logto-access-token-do-not-leak-1a2b3c'
    expected_basic = 'Basic ' + base64.b64encode(f'm-default:{mock_secret}'.encode('utf-8')).decode('ascii')
    initial_state = {
        'id': 'default',
        'tenantId': 'default',
        'branding': {},
        'color': {
            'primaryColor': '#6139F6',
            'darkPrimaryColor': '#8566F8',
            'isDarkModeEnabled': False,
        },
        'termsOfUseUrl': None,
        'privacyPolicyUrl': None,
        'languageInfo': {'autoDetect': True, 'fallbackLanguage': 'en'},
        'customCss': None,
        'signIn': {'methods': [{'identifier': 'email', 'password': True, 'verificationCode': True}]},
        'signUp': {'identifiers': ['email'], 'password': True, 'verify': True},
        'signInMode': 'SignInAndRegister',
    }
    state = {'current': copy.deepcopy(initial_state), 'patches': [], 'corrupt_auth': False}

    class MockLogtoHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get('Content-Length', '0'))
            body = self.rfile.read(length).decode('utf-8')
            if self.path != '/oidc/token':
                self.send_error(404)
                return
            assert self.headers.get('Host') == '127.0.0.1:3202', f'Unexpected token Host: {self.headers.get("Host")}'
            assert self.headers.get('Authorization') == expected_basic, 'Bad Basic Auth header on token exchange'
            form = parse_qs(body, keep_blank_values=True)
            assert form == {
                'grant_type': ['client_credentials'],
                'resource': ['https://default.logto.app/api'],
                'scope': ['all'],
            }, f'Unexpected token form payload: {form}'
            payload = json.dumps({'access_token': mock_token, 'token_type': 'Bearer', 'expires_in': 3600}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path != '/api/sign-in-exp':
                self.send_error(404)
                return
            assert self.headers.get('Host') == 'auth.sagegogo.com', f'Unexpected API Host: {self.headers.get("Host")}'
            assert self.headers.get('Authorization') == f'Bearer {mock_token}', 'Bad Bearer token on GET'
            payload = json.dumps(state['current']).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_PATCH(self):
            if self.path != '/api/sign-in-exp':
                self.send_error(404)
                return
            assert self.headers.get('Host') == 'auth.sagegogo.com', f'Unexpected API Host: {self.headers.get("Host")}'
            assert self.headers.get('Authorization') == f'Bearer {mock_token}', 'Bad Bearer token on PATCH'
            length = int(self.headers.get('Content-Length', '0'))
            patch_body = json.loads(self.rfile.read(length).decode('utf-8'))
            state['patches'].append(patch_body)
            state['current'].update(patch_body)
            if state['corrupt_auth']:
                state['current']['signInMode'] = 'SignIn'
            payload = json.dumps(state['current']).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            pass

    server = HTTPServer(('127.0.0.1', 0), MockLogtoHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_env = {
            **os.environ,
            'LOGTO_M2M_SECRET': mock_secret,
            'LOGTO_ADMIN_TOKEN_URL': f'http://127.0.0.1:{port}/oidc/token',
            'LOGTO_ADMIN_HOST': '127.0.0.1:3202',
            'LOGTO_CORE_API_URL': f'http://127.0.0.1:{port}/api/sign-in-exp',
            'LOGTO_PUBLIC_HOST': 'auth.sagegogo.com',
        }

        def run_sync(*cli_args):
            proc = subprocess.run(
                [sys.executable, str(sync_script), *cli_args],
                env=base_env,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            combined = proc.stdout + '\n' + proc.stderr
            assert mock_secret not in combined, 'sync-logto-branding.py leaked LOGTO_M2M_SECRET!'
            assert mock_token not in combined, 'sync-logto-branding.py leaked access_token!'
            return proc

        with tempfile.TemporaryDirectory(prefix='sage-logto-sync-test-') as tmp:
            backup_dir = Path(tmp) / 'backups'

            # 1. --dry-run: read-only, no backup dir created, no PATCH sent
            res = run_sync('--brand-file', str(brand_path), '--backup-dir', str(backup_dir), '--dry-run')
            assert res.returncode == 0, res.stderr
            dry_summary = json.loads(res.stdout)
            assert dry_summary['mode'] == 'dry-run' and dry_summary['patched'] is False
            assert set(dry_summary['changed_keys']) == set(expected_keys)
            assert not backup_dir.exists()
            assert len(state['patches']) == 0

            # 2. First sync: creates 0700 dir + 0600 baseline backup, PATCHes 6 keys, verifies read-back
            res = run_sync('--brand-file', str(brand_path), '--backup-dir', str(backup_dir))
            assert res.returncode == 0, res.stderr
            sync_summary = json.loads(res.stdout)
            assert sync_summary['mode'] == 'sync' and sync_summary['patched'] is True
            assert sync_summary['backup_kind'] == 'baseline'
            assert sync_summary['preserved_auth_keys_unchanged'] is True
            baseline_file = backup_dir / 'sign-in-exp-pre-auth1.json'
            assert baseline_file.is_file()
            assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
            assert stat.S_IMODE(baseline_file.stat().st_mode) == 0o600
            assert json.loads(baseline_file.read_text(encoding='utf-8')) == initial_state
            assert len(state['patches']) == 1
            assert set(state['patches'][0].keys()) == set(expected_keys)
            for k in expected_keys:
                assert state['current'][k] == brand[k]
            for auth_k in ('signIn', 'signUp', 'signInMode'):
                assert state['current'][auth_k] == initial_state[auth_k]

            # 3. Second sync: preserves original baseline untouched and writes 0600 timestamped snapshot
            res = run_sync('--brand-file', str(brand_path), '--backup-dir', str(backup_dir))
            assert res.returncode == 0, res.stderr
            sync2_summary = json.loads(res.stdout)
            assert sync2_summary['backup_kind'] == 'snapshot'
            assert json.loads(baseline_file.read_text(encoding='utf-8')) == initial_state
            snapshots = sorted(backup_dir.glob('sign-in-exp-snapshot-*.json'))
            assert len(snapshots) == 1
            assert stat.S_IMODE(snapshots[0].stat().st_mode) == 0o600

            # 4. --rollback (default baseline & explicit path): restores ALLOWED_BRAND_KEYS without touching auth fields
            res = run_sync('--backup-dir', str(backup_dir), '--rollback')
            assert res.returncode == 0, res.stderr
            rb_summary = json.loads(res.stdout)
            assert rb_summary['mode'] == 'rollback' and rb_summary['patched'] is True
            assert set(state['patches'][-1].keys()) == set(expected_keys)
            for forbidden in ('signIn', 'signUp', 'signInMode', 'id', 'tenantId'):
                assert forbidden not in state['patches'][-1]
            for k in expected_keys:
                assert state['current'][k] == initial_state[k]
            for auth_k in ('signIn', 'signUp', 'signInMode'):
                assert state['current'][auth_k] == initial_state[auth_k]

            res_explicit_rb = run_sync('--rollback', str(snapshots[0]))
            assert res_explicit_rb.returncode == 0, res_explicit_rb.stderr
            assert json.loads(res_explicit_rb.stdout)['source_file'] == str(snapshots[0])
            for k in expected_keys:
                assert state['current'][k] == brand[k]

            # 4b. --backup-file explicit path creates 0600 baseline at custom path
            custom_backup = Path(tmp) / 'custom-dir' / 'custom-baseline.json'
            res_custom = run_sync('--brand-file', str(brand_path), '--backup-file', str(custom_backup))
            assert res_custom.returncode == 0, res_custom.stderr
            assert custom_backup.is_file() and stat.S_IMODE(custom_backup.stat().st_mode) == 0o600
            assert stat.S_IMODE(custom_backup.parent.stat().st_mode) == 0o700

            # 5. Disallowed keys rejected before any PATCH
            bad_brand = Path(tmp) / 'bad-brand.json'
            bad_payload = {**brand, 'signInMode': 'SignIn'}
            bad_brand.write_text(json.dumps(bad_payload), encoding='utf-8')
            patches_before = len(state['patches'])
            res = run_sync('--brand-file', str(bad_brand), '--backup-dir', str(backup_dir))
            assert res.returncode != 0
            assert 'signInMode' in res.stderr
            assert len(state['patches']) == patches_before

            # 6. Post-PATCH auth field drift fails verification cleanly without leaking secrets
            state['corrupt_auth'] = True
            res = run_sync('--brand-file', str(brand_path), '--backup-dir', str(backup_dir))
            assert res.returncode != 0
            assert 'signInMode' in res.stderr
    finally:
        server.shutdown()
        server.server_close()


def main():
    package = contents(PROD / 'package-deployment.sh')
    assert 'docker save -o "$RAW_ARCHIVE"' in package
    assert 'docker save "$APP_TAG" "$WEB_TAG" | gzip' not in package
    assert 'Unexpected app image platform' in package
    assert 'Unexpected web image platform' in package
    assert 'compose.egress.yaml' in package
    assert 'git -C "$ROOT" archive --format=tar "$SHA"' in package
    assert package.index('COPYFILE_DISABLE=1 tar --no-xattrs -czf "$TMP_BUNDLE" -C "$TMP_CANDIDATE" .') < package.index('mv "$TMP_CANDIDATE" "$CANDIDATE"')

    backup = contents(PROD / 'sage-prod-backup.sh')
    assert backup.index('pg_restore --file=/dev/null "$TMP"') < backup.index('mv "$TMP" "$FINAL"')
    assert backup.index('mv "$TMP" "$FINAL"') < backup.index("find \"$DEST\" -name 'sage_preview_*.dump'")

    archive = contents(PROD / 'sage-log-archive.sh')
    assert 'DEST=$MONTH/$(date -u +%Y%m%d-%H%M%S)' in archive
    assert '"$p" "$p".*' in archive
    assert 'host nginx logs missing' in archive
    assert 'sagegogo-access.log*' in archive

    host_nginx = contents(PROD / 'nginx-sagegogo.conf')
    access_log = 'access_log /var/log/nginx/sagegogo-access.log sage_edge;'
    assert host_nginx.count(access_log) == 4
    assert host_nginx.count('error_log  /var/log/nginx/sagegogo-error.log crit;') == 4
    store_edge = host_nginx[host_nginx.index('server_name store.sagegogo.com;\n\n'):]
    assert store_edge.count('proxy_set_header Host sagegogo.com;') == 2
    assert 'proxy_set_header Host $host;' not in store_edge
    assert 'return 301 https://sagegogo.com$request_uri;' in store_edge

    gateway = contents(DEPLOY / 'docker-nginx.conf')
    assert 'absolute_redirect off;' in gateway
    assert 'json))$" "no-cache"' in gateway
    assert 'location = /releases {' in gateway
    assert 'return 302 /releases/latest-mac.json;' in gateway
    assert 'location /releases/ { alias /srv/sage/dist/downloads/; }' in gateway
    assert 'location ^~ /releases/' not in gateway

    store_nginx = contents(DEPLOY / 'store-nginx.conf')
    store_vhost = contents(DEPLOY / 'store.sagegogo.com.conf')
    hide_headers = (
        'proxy_hide_header Strict-Transport-Security;',
        'proxy_hide_header X-Content-Type-Options;',
        'proxy_hide_header X-Frame-Options;',
        'proxy_hide_header Referrer-Policy;',
    )
    for text, label in (
        (gateway, 'docker-nginx.conf'),
        (store_nginx, 'store-nginx.conf'),
        (store_vhost, 'store.sagegogo.com.conf'),
    ):
        for directive in hide_headers:
            assert directive in text, f'{label} missing {directive}'
    assert 'location = /.well-known/oauth-protected-resource/mcp/v1 {' in store_vhost
    assert '$store_cache_control' in store_vhost
    assert 'X-Robots-Tag "noindex, nofollow, noarchive" always;' in store_vhost
    for loc_header in (r'location\s*=\s*/\s*\{', r'location\s*/\s*\{'):
        matches = list(re.finditer(loc_header + r'([^}]*)\}', store_vhost))
        assert matches, f'store.sagegogo.com.conf missing {loc_header}'
        for match in matches:
            assert 'add_header' not in match.group(1), (
                f'store.sagegogo.com.conf {loc_header} must inherit server-level add_header'
            )
    audit_store_vhost_hardening(store_vhost)
    audit_logto_branding_artifacts()

    phase_a = contents(PROD / 'phase-a-procedure.md')
    assert phase_a.index('sage-log-archive.sh') < phase_a.index('stop app web')
    assert 'com.docker.compose.project.config_files' in phase_a

    cron = contents(PROD / 'sage-prod-cron.sh')
    assert 'LOCK_DIR=/var/lock/sage-prod' in cron
    assert '/tmp/sage-prod-cron-' not in cron
    assert 'sage-compose.sh' in cron
    assert '-f compose.yaml' not in cron

    for name in ('compose.auth.yaml', 'compose.alipay.yaml', 'compose.wechat.yaml', 'compose.sales.yaml', 'compose.store-standalone.yaml', 'docker-nginx.conf'):
        assert name in package
    helper = contents(PROD / 'sage-compose.sh')
    order = ['compose.sales.yaml', 'compose.wechat.yaml', 'compose.alipay.yaml', 'compose.egress.yaml', 'compose.auth.yaml', 'compose.offline.yaml']
    positions = [helper.index('/' + name) for name in order]
    assert positions == sorted(positions), 'overlays must be prepended in reverse order'
    assert 'compose.public.yaml' not in helper
    assert 'Unknown compose overlay' in helper
    assert (PROD / 'sage-compose.sh').stat().st_mode & 0o111

    compose = contents(DEPLOY / 'compose.yaml')
    egress = contents(DEPLOY / 'compose.egress.yaml')
    assert 'max-file: "36"' in compose
    assert 'max-file: "36"' in egress
    assert '${SAGE_PUBLIC_HTTPS_PORT:-9444}:8443' in compose

    store_overlay = contents(DEPLOY / 'compose.store.yaml')
    standalone = contents(DEPLOY / 'compose.store-standalone.yaml')
    for text, label in ((store_overlay, 'compose.store.yaml'),
                        (standalone, 'compose.store-standalone.yaml')):
        for key in ('SAGE_STORE_SENTIMENT_ENGINE_KEY:', 'SAGE_STORE_SENTIMENT_LLM_API_KEY:',
                    'SAGE_STORE_WORKFLOW_LIVE_CHARGE_ENABLED:'):
            assert key not in text, f'{label} still passes {key}'
        assert 'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE: /run/secrets/sagepack_private_key.pem' in text
        assert 'source: sagepack_private_key' in text
        assert 'target: sagepack_private_key.pem' in text
        assert 'sagepack_private_key:' in text
    assert 'SAGE_OIDC_CLIENT_SECRET:' not in standalone
    assert 'SAGE_STORE_V13_AD_REPORTS_JSONL:' in standalone
    assert 'SAGE_STORE_V13_DATA_COLLECT_JSONL:' in standalone
    entrypoint = contents(DEPLOY / 'docker-entrypoint.py')
    assert 'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE' in entrypoint
    assert '_validate_production_sagepack_key' in entrypoint
    assert 'Ed25519PrivateKey' in entrypoint
    print('deployment artifact audit passed')


if __name__ == '__main__':
    main()
