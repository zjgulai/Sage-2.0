#!/usr/bin/env python3
"""Contract audit for TKT-04: multi-stage Dockerfile, build.py export bridge, and docker-nginx.conf gates."""
import base64
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
from pathlib import Path
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time


ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / 'Dockerfile'
DOCKERIGNORE = ROOT / '.dockerignore'
BUILD_PY = ROOT / 'build.py'
DOCKER_NGINX = ROOT / 'drafts' / 'restricted-deploy' / 'docker-nginx.conf'
STORE_VHOST = ROOT / 'drafts' / 'restricted-deploy' / 'store.sagegogo.com.conf'
HOST_NGINX = ROOT / 'drafts' / 'restricted-deploy' / 'prod-20261107' / 'nginx-sagegogo.conf'
DEDUP_HEADERS = (
    'strict-transport-security',
    'x-content-type-options',
    'x-frame-options',
    'referrer-policy',
    'cache-control',
    'x-robots-tag',
)


def parse_unique_headers(raw_headers, path):
    counts = {}
    parsed = {}
    for key, value in raw_headers:
        lower = key.lower()
        counts[lower] = counts.get(lower, 0) + 1
        parsed[lower] = value
    dups = {k: counts[k] for k in DEDUP_HEADERS if counts.get(k, 0) > 1}
    assert not dups, f'Duplicate headers on {path}: {dups} (raw={raw_headers})'
    return parsed


def start_mock_catalog_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = b'{"ok":true,"items":[]}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Strict-Transport-Security', 'max-age=31536000')
            self.send_header('Referrer-Policy', 'same-origin')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            pass

    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def load_build_module():
    spec = importlib.util.spec_from_file_location('sage_build_module', BUILD_PY)
    assert spec and spec.loader, 'Unable to load build.py module spec'
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_dockerfile_stages(text):
    stages = {}
    current = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        match = re.match(r'^FROM\s+(\S+)\s+AS\s+(\S+)$', line, re.I)
        if match:
            image, name = match.group(1), match.group(2)
            current = name
            stages[current] = {'image': image, 'lines': []}
            continue
        assert current is not None, f'Instruction before FROM: {line}'
        stages[current]['lines'].append(line)
    return stages


def audit_dockerfile_and_ignore():
    dockerfile = DOCKERFILE.read_text(encoding='utf-8')
    stages = parse_dockerfile_stages(dockerfile)
    assert list(stages.keys()) == ['store-build', 'build', 'app', 'web'], (
        f'Expected exact 4-stage build topology [store-build, build, app, web], got {list(stages.keys())}'
    )

    store_stage = stages['store-build']
    assert store_stage['image'].startswith('node:22-alpine@sha256:'), (
        f'store-build must pin node:22-alpine by sha256 digest, got {store_stage["image"]}'
    )
    store_body = '\n'.join(store_stage['lines'])
    assert 'COPY web-store/package.json web-store/package-lock.json ./' in store_body
    assert 'npm ci --ignore-scripts' in store_body
    assert 'npm run build' in store_body
    assert 'npm run build:internal' in store_body

    build_body = '\n'.join(stages['build']['lines'])
    assert 'COPY --from=store-build /web-store/out /app/web-store/out' in build_body
    assert 'COPY --from=store-build /web-store/out-internal /app/web-store/out-internal' in build_body
    assert 'python build.py --release' in build_body

    for runtime_name, expected_uid in (('app', 'USER 10001:10001'), ('web', 'USER 101:101')):
        runtime_body = '\n'.join(stages[runtime_name]['lines'])
        assert expected_uid in runtime_body, f'{runtime_name} UID drifted'
        assert '--from=store-build' not in runtime_body, f'{runtime_name} must not copy directly from store-build'
        assert 'node_modules' not in runtime_body, f'{runtime_name} must not retain node_modules'
        assert not re.search(r'\b(node|npm|npx)\b', runtime_body), f'{runtime_name} must not invoke Node runtime'

    web_body = '\n'.join(stages['web']['lines'])
    assert 'COPY --from=build /app/dist /srv/sage/dist' in web_body

    ignore_lines = [line.strip() for line in DOCKERIGNORE.read_text(encoding='utf-8').splitlines() if line.strip()]
    for required in ('!web-store/', '!web-store/**', '**/node_modules', 'web-store/.next', 'web-store/out', 'web-store/out-internal'):
        assert required in ignore_lines, f'.dockerignore missing required rule: {required}'

    # Host nginx-sagegogo.conf hardening: OAuth metadata allowed before dotfile deny,
    # 308 slash normalization, sanitized sage_edge logs, 65s timeouts, and CORS preflight.
    host_nginx = HOST_NGINX.read_text(encoding='utf-8')
    assert 'location = /.well-known/oauth-protected-resource' in host_nginx
    host_dotfile_deny = 'location ~ /\\.'
    if host_dotfile_deny in host_nginx:
        assert host_nginx.index('location = /.well-known/oauth-protected-resource') < host_nginx.index(
            host_dotfile_deny
        )
    # The container gateway owns the dotfile deny; OAuth metadata must win over it.
    gateway_nginx = DOCKER_NGINX.read_text(encoding='utf-8')
    assert gateway_nginx.index('location = /.well-known/oauth-protected-resource') < gateway_nginx.index(
        'location ~ /\\.'
    )
    assert 'location = /mcp/v1/' in host_nginx and 'return 308 /mcp/v1;' in host_nginx
    assert 'log_format sage_edge' in host_nginx
    assert 'proxy_read_timeout 65s;' in host_nginx
    assert 'proxy_buffering off;' in host_nginx
    assert 'Access-Control-Allow-Origin $sage_edge_cors_origin;' in host_nginx


def audit_build_release_artifacts():
    build_mod = load_build_module()
    dist = ROOT / 'dist'
    store_dir = dist / 'store'
    internal_dir = dist / 'internal' / 'store-official'

    assert (store_dir / 'index.html').is_file(), 'Missing dist/store/index.html'
    assert (internal_dir / 'index.html').is_file(), 'Missing dist/internal/store-official/index.html'
    assert any((store_dir / '_next' / 'static').rglob('*.js')), 'Missing dist/store/_next/static/*.js chunks'
    assert any((internal_dir / '_next' / 'static').rglob('*.js')), 'Missing dist/internal/store-official/_next/static/*.js chunks'

    store_htmls = sorted(store_dir.rglob('*.html'))
    internal_htmls = sorted(internal_dir.rglob('*.html'))
    assert len(store_htmls) >= 52, f'Expected >= 52 /store/ HTML pages, got {len(store_htmls)}'
    assert len(internal_htmls) >= 1, 'Expected >= 1 /internal/store-official/ HTML pages'

    # Run build.py's own verifier on live dist/
    build_mod.verify_store_static_tree(dist)

    for sitemap_path in (ROOT / 'sitemap.xml', dist / 'sitemap.xml'):
        sitemap = sitemap_path.read_text(encoding='utf-8')
        lowered = sitemap.lower()
        assert 'store' not in lowered, f'{sitemap_path.relative_to(ROOT)} leaked /store URL'
        assert 'internal' not in lowered, f'{sitemap_path.relative_to(ROOT)} leaked /internal URL'
        assert '/internal/app-crowdtest' not in lowered, f'{sitemap_path.relative_to(ROOT)} leaked /internal/app-crowdtest'

    public_leak_roots = (store_dir, ROOT / 'pages', dist / 'pages')
    for public_root in public_leak_roots:
        for pub_file in sorted(public_root.rglob('*')):
            if not pub_file.is_file() or pub_file.suffix.lower() not in {'.html', '.js', '.css', '.txt', '.json', '.xml', '.svg'}:
                continue
            pub_text = pub_file.read_text(encoding='utf-8', errors='replace').lower()
            assert '/internal/app-crowdtest' not in pub_text and 'app-crowdtest' not in pub_text, (
                f'Public artifact {pub_file.relative_to(ROOT)} leaked /internal/app-crowdtest'
            )

    # Negative tests on verify_store_static_tree using an isolated sandbox copy
    with tempfile.TemporaryDirectory(prefix='sage-store-bridge-audit-') as tmp:
        sandbox = Path(tmp) / 'dist'
        shutil.copytree(store_dir, sandbox / 'store')
        shutil.copytree(internal_dir, sandbox / 'internal' / 'store-official')
        shutil.copy2(dist / 'sitemap.xml', sandbox / 'sitemap.xml')
        build_mod.verify_store_static_tree(sandbox)

        # Negative 1: strip noindex, nofollow
        sample_html = sandbox / 'store' / 'index.html'
        original_html = sample_html.read_text(encoding='utf-8')
        sample_html.write_text(re.sub(r'noindex\s*,\s*nofollow', 'index, follow', original_html, flags=re.I), encoding='utf-8')
        try:
            build_mod.verify_store_static_tree(sandbox)
        except ValueError as exc:
            assert 'noindex, nofollow' in str(exc)
        else:
            raise AssertionError('verify_store_static_tree accepted HTML without noindex, nofollow')
        sample_html.write_text(original_html, encoding='utf-8')

        # Negative 2: strip ICP license
        sample_html.write_text(original_html.replace(build_mod.ICP_LICENSE, 'MISSING_ICP'), encoding='utf-8')
        try:
            build_mod.verify_store_static_tree(sandbox)
        except ValueError as exc:
            assert 'ICP' in str(exc)
        else:
            raise AssertionError('verify_store_static_tree accepted HTML without ICP license')
        sample_html.write_text(original_html, encoding='utf-8')

        # Negative 3: leak store-official into public bundle
        leak_probe = sandbox / 'store' / '_leak_probe.js'
        leak_probe.write_text('const hidden = "/internal/store-official/";\n', encoding='utf-8')
        try:
            build_mod.verify_store_static_tree(sandbox)
        except ValueError as exc:
            assert 'store-official' in str(exc)
        else:
            raise AssertionError('verify_store_static_tree accepted internal token leak in public dist/store')
        leak_probe.unlink()

        # Negative 4: pollute sitemap.xml with /store/ or /internal/
        original_sitemap = (sandbox / 'sitemap.xml').read_text(encoding='utf-8')
        for bad_url in ('https://sagegogo.com/store/', 'https://sagegogo.com/internal/store-official/'):
            (sandbox / 'sitemap.xml').write_text(
                original_sitemap.replace('</urlset>', f'<url><loc>{bad_url}</loc></url></urlset>'),
                encoding='utf-8',
            )
            try:
                build_mod.verify_store_static_tree(sandbox)
            except ValueError as exc:
                assert 'sitemap.xml' in str(exc)
            else:
                raise AssertionError(f'verify_store_static_tree accepted polluted sitemap URL: {bad_url}')

    return len(store_htmls), len(internal_htmls)


def parse_nginx_cache_map(gateway_text):
    match = re.search(
        r'map\s+"\$sage_asset_version:\$uri"\s+\$sage_cache_control\s*\{(.*?)\n\s*\}',
        gateway_text,
        re.S,
    )
    assert match, 'Could not locate $sage_cache_control map block in docker-nginx.conf'
    default_value = ''
    rules = []
    for raw_line in match.group(1).splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        assert line.endswith(';'), f'Malformed map entry: {line}'
        line = line[:-1].strip()
        if line.startswith('default '):
            default_value = line[len('default '):].strip().strip('"')
            continue
        entry = re.match(r'^"~(.+)"\s+"(.*)"$', line)
        assert entry, f'Unsupported map rule format: {line}'
        rules.append((re.compile(entry.group(1)), entry.group(2)))

    def evaluate(arg_v, uri):
        version = 'versioned' if arg_v else 'plain'
        key = f'{version}:{uri}'
        for pattern, value in rules:
            if pattern.search(key):
                return value
        return default_value

    return evaluate


def extract_location_block(gateway_text, header):
    pattern = re.compile(re.escape(header) + r'\s*\{', re.M)
    match = pattern.search(gateway_text)
    assert match, f'Missing nginx block: {header}'
    depth = 1
    idx = match.end()
    while idx < len(gateway_text) and depth > 0:
        char = gateway_text[idx]
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        idx += 1
    assert depth == 0, f'Unbalanced braces in block: {header}'
    return gateway_text[match.end():idx - 1]


def audit_docker_nginx():
    gateway = DOCKER_NGINX.read_text(encoding='utf-8')
    assert 'json))$" "no-cache"' in gateway, 'Regression: deployment-artifact-audit literal lost'

    evaluate_cache = parse_nginx_cache_map(gateway)
    expected_cache_matrix = [
        ('', '/store/_next/static/css/57dbb65160ceaee3.css', 'public, max-age=31536000, immutable'),
        ('', '/store/_next/static/chunks/main-app-df36b127203da9b4.js', 'public, max-age=31536000, immutable'),
        ('', '/store/_next/static/media/font.1a2b3c.woff2', 'public, max-age=31536000, immutable'),
        ('', '/internal/store-official/_next/static/css/39b087fa85cc0acd.css', 'public, max-age=31536000, immutable'),
        ('', '/internal/store-official/_next/static/chunks/webpack-aa13ae5d7abf5bef.js', 'public, max-age=31536000, immutable'),
        ('', '/store/', 'no-cache'),
        ('', '/store/index.html', 'no-cache'),
        ('', '/store/en/', 'no-cache'),
        ('', '/store/detail/content-review/', 'no-cache'),
        ('', '/store/gap/index.txt', 'no-cache'),
        ('', '/internal/store-official/', 'private, no-store'),
        ('', '/internal/store-official/index.html', 'private, no-store'),
        ('', '/internal/app-crowdtest/', 'private, no-cache'),
        ('', '/internal/app-crowdtest/index.html', 'private, no-cache'),
        ('', '/internal/app-crowdtest/harness.js', 'private, no-cache'),
        ('', '/internal/app-crowdtest/assets/fonts/manrope-var.woff2', 'private, max-age=86400'),
        ('', '/internal/app-crowdtest/assets/experts/probe.webp', 'private, max-age=86400'),
        ('v1', '/internal/app-crowdtest/assets/experts/probe.webp', 'private, max-age=86400'),
        ('', '/api/auth/session', ''),
        ('', '/api/store/internal/official/reviews', ''),
        ('', '/sales/', ''),
        ('', '/', 'no-cache'),
        ('', '/index.html', 'no-cache'),
        ('', '/robots.txt', 'no-cache'),
        ('', '/releases', 'no-cache'),
        ('', '/releases/', 'no-cache'),
        ('', '/releases/latest-mac.json', 'no-cache'),
        ('', '/releases/Sanbao-0.3.3-arm64.dmg', 'public, max-age=31536000, immutable'),
        ('', '/releases/Sanbao-0.3.3-arm64.zip', 'public, max-age=31536000, immutable'),
        ('', '/.well-known/oauth-protected-resource', 'no-cache'),
        ('', '/.well-known/oauth-protected-resource/mcp/v1', 'no-cache'),
        ('a1b2c3d4e5f6', '/assets/earth-texture.webp', 'public, max-age=31536000, immutable'),
        ('', '/assets/og/sage-share.jpg', 'public, max-age=86400'),
    ]
    for arg_v, uri, expected in expected_cache_matrix:
        actual = evaluate_cache(arg_v, uri)
        assert actual == expected, f'Cache-Control drift for v={arg_v!r} uri={uri!r}: expected {expected!r}, got {actual!r}'

    # Redirect blocks without internal port leak
    for exact_path in ('/store', '/internal/store-official'):
        block = extract_location_block(gateway, f'location = {exact_path}')
        assert 'absolute_redirect off;' in block, f'{exact_path} missing absolute_redirect off'
        assert f'return 308 {exact_path}/;' in block, f'{exact_path} missing 308 trailing-slash redirect'

    crowdtest_exact = extract_location_block(gateway, 'location = /internal/app-crowdtest')
    assert 'auth_basic "Sage internal";' in crowdtest_exact
    assert 'auth_basic_user_file /run/secrets/preview_htpasswd;' in crowdtest_exact
    assert 'absolute_redirect off;' in crowdtest_exact
    assert '@internal_app_crowdtest_slash' in crowdtest_exact
    crowdtest_slash = extract_location_block(gateway, 'location @internal_app_crowdtest_slash')
    assert 'absolute_redirect off;' in crowdtest_slash
    assert 'return 308 /internal/app-crowdtest/;' in crowdtest_slash

    # Internal API Basic Auth gates (both exact /api/store/internal and prefix ^~ /api/store/internal/)
    for api_header in ('location = /api/store/internal', 'location ^~ /api/store/internal/'):
        api_block = extract_location_block(gateway, api_header)
        assert 'auth_basic "Sage internal";' in api_block, f'{api_header} missing auth_basic'
        assert 'auth_basic_user_file /run/secrets/preview_htpasswd;' in api_block, f'{api_header} missing htpasswd'
        assert 'gzip off;' in api_block, f'{api_header} missing gzip off'
        assert 'proxy_pass http://app:8000;' in api_block, f'{api_header} missing proxy_pass'
        assert 'proxy_set_header' not in api_block, (
            f'{api_header} must inherit server-level proxy_set_header (preserving Host & stripping Authorization)'
        )

    required_headers = (
        'add_header X-Content-Type-Options nosniff always;',
        'add_header X-Frame-Options DENY always;',
        'add_header Referrer-Policy no-referrer always;',
        "add_header Strict-Transport-Security 'max-age=31536000' always;",
        'add_header Cache-Control $sage_cache_control;',
        'add_header X-Robots-Tag "noindex, nofollow, noarchive" always;',
    )
    for static_header, require_auth in (
        ('location ^~ /internal/store-official/', True),
        ('location ^~ /store/', False),
    ):
        block = extract_location_block(gateway, static_header)
        if require_auth:
            assert 'auth_basic "Sage internal";' in block
            assert 'auth_basic_user_file /run/secrets/preview_htpasswd;' in block
            assert 'gzip off;' in block
        else:
            assert 'auth_basic' not in block, 'Public /store/ must not require gateway Basic Auth'
        for header_line in required_headers:
            assert header_line in block, f'{static_header} dropped security/cache header: {header_line}'
        assert 'try_files $uri $uri/ =404;' in block, f'{static_header} missing strict static try_files =404'

    crowdtest_required_headers = tuple(
        'add_header X-Frame-Options SAMEORIGIN always;' if 'X-Frame-Options' in h else h
        for h in required_headers
    )
    crowdtest_csp = (
        'add_header Content-Security-Policy "default-src \'self\'; script-src \'self\'; '
        'style-src \'self\' \'unsafe-inline\'; img-src \'self\' data: blob:; font-src \'self\'; '
        'connect-src \'self\'; frame-src \'self\'; object-src \'none\'; base-uri \'self\'; '
        'frame-ancestors \'self\'" always;'
    )
    crowdtest_block = extract_location_block(gateway, 'location ^~ /internal/app-crowdtest/')
    assert 'root /usr/share/nginx/html;' in crowdtest_block
    assert 'auth_basic "Sage internal";' in crowdtest_block
    assert 'auth_basic_user_file /run/secrets/preview_htpasswd;' in crowdtest_block
    assert 'add_header X-Frame-Options DENY' not in crowdtest_block
    for header_line in crowdtest_required_headers:
        assert header_line in crowdtest_block, f'app-crowdtest missing security/cache header: {header_line}'
    assert crowdtest_csp in crowdtest_block, 'app-crowdtest missing offline sandbox CSP'
    assert 'location ~ /\\. { return 404; }' in crowdtest_block
    assert 'try_files $uri $uri/ =404;' in crowdtest_block

    # Verify compatibility with docker-audit.py log-probe auth_basic line stripping
    stripped = '\n'.join(
        line for line in gateway.splitlines() if not line.strip().startswith(('ssl_', 'auth_basic'))
    )
    assert 'auth_basic' not in stripped, 'auth_basic directives must sit on dedicated lines for docker-audit log probe'
    return len(expected_cache_matrix)


def find_store_enabled_web_image():
    if not shutil.which('docker') or not shutil.which('openssl'):
        return None, False
    info = subprocess.run(['docker', 'info'], capture_output=True, text=True)
    if info.returncode != 0:
        return None, False
    candidates = []
    if len(sys.argv) == 3 and sys.argv[1] == '--web-image':
        candidates.append(sys.argv[2])
    listed = subprocess.run(
        ['docker', 'images', 'sage-web', '--format', '{{.Repository}}:{{.Tag}}'],
        capture_output=True,
        text=True,
    )
    if listed.returncode == 0:
        for line in listed.stdout.splitlines():
            tag = line.strip()
            if tag and '<none>' not in tag and tag not in candidates:
                candidates.append(tag)
    for image in candidates:
        probe = subprocess.run(
            ['docker', 'run', '--rm', '--entrypoint', '/bin/sh', image, '-c',
             'test -f /srv/sage/dist/store/index.html && test -f /srv/sage/dist/internal/store-official/index.html'],
            capture_output=True,
        )
        if probe.returncode == 0:
            return image, False
    stages = parse_dockerfile_stages(DOCKERFILE.read_text(encoding='utf-8'))
    pinned_nginx = stages['web']['image']
    inspect_base = subprocess.run(['docker', 'image', 'inspect', pinned_nginx], capture_output=True)
    if inspect_base.returncode == 0 and (ROOT / 'dist' / 'store' / 'index.html').is_file():
        return pinned_nginx, True
    return None, False


def free_loopback_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def audit_live_store_vhost(image, base_tmp):
    store_sec = base_tmp / 'store_secrets'
    store_sec.mkdir()
    cert_path = store_sec / 'fullchain.pem'
    key_path = store_sec / 'privkey.pem'
    subprocess.run(
        [
            'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=store.sagegogo.com',
            '-addext', 'subjectAltName=DNS:store.sagegogo.com',
            '-keyout', str(key_path), '-out', str(cert_path),
        ],
        check=True, capture_output=True,
    )
    rewritten = (
        STORE_VHOST.read_text(encoding='utf-8')
        .replace('listen 80;', 'listen 8080;')
        .replace('listen 443 ssl;', 'listen 8443 ssl;')
        .replace('/etc/letsencrypt/live/store.sagegogo.com/fullchain.pem', '/run/store-sec/fullchain.pem')
        .replace('/etc/letsencrypt/live/store.sagegogo.com/privkey.pem', '/run/store-sec/privkey.pem')
        .replace('/var/log/nginx/store.sagegogo.com.access.log', '/dev/stdout')
        .replace('/var/log/nginx/store.sagegogo.com.error.log', '/dev/stderr')
        .replace('/etc/pki/tls/certs/ca-bundle.crt', '/run/store-sec/fullchain.pem')
    )
    store_conf = base_tmp / 'store.conf'
    store_conf.write_text(rewritten, encoding='utf-8')
    wrapper = base_tmp / 'store-nginx-wrapper.conf'
    wrapper.write_text(
        'pid /tmp/nginx.pid;\nerror_log /dev/stderr warn;\n'
        'events { worker_connections 64; }\n'
        'http { include /etc/nginx/mime.types; default_type application/octet-stream;\n'
        'client_body_temp_path /tmp/client; proxy_temp_path /tmp/proxy;\n'
        'fastcgi_temp_path /tmp/fastcgi; uwsgi_temp_path /tmp/uwsgi; scgi_temp_path /tmp/scgi;\n'
        'include /etc/nginx/store.conf; }\n',
        encoding='utf-8',
    )
    for item in (*store_sec.iterdir(), store_conf, wrapper):
        item.chmod(0o644)
    port = free_loopback_port()
    name = f'sage-store-vhost-audit-{port}'
    subprocess.run(
        [
            'docker', 'run', '-d', '--rm', '--pull', 'never', '--name', name,
            '--read-only', '--tmpfs', '/tmp', '-p', f'127.0.0.1:{port}:8443',
            '-v', f'{wrapper}:/etc/nginx/nginx.conf:ro',
            '-v', f'{store_conf}:/etc/nginx/store.conf:ro',
            '-v', f'{store_sec}:/run/store-sec:ro',
            '--entrypoint', 'nginx', image, '-g', 'daemon off;',
        ],
        check=True, capture_output=True,
    )
    try:
        ctx = ssl.create_default_context(cafile=str(cert_path))

        def sreq(path, method='GET', headers=None):
            for _ in range(50):
                try:
                    conn = http.client.HTTPSConnection('127.0.0.1', port, timeout=5, context=ctx)
                    conn.sock = ctx.wrap_socket(
                        socket.create_connection(('127.0.0.1', port), 5),
                        server_hostname='store.sagegogo.com',
                    )
                    req_hdrs = {'Host': 'store.sagegogo.com'}
                    if headers:
                        req_hdrs.update(headers)
                    conn.request(method, path, headers=req_hdrs)
                    resp = conn.getresponse()
                    body = resp.read()
                    hdrs = parse_unique_headers(resp.getheaders(), f'store:{method}:{path}')
                    conn.close()
                    return resp.status, hdrs, body
                except (ConnectionRefusedError, ssl.SSLError, OSError):
                    time.sleep(0.1)
            raise AssertionError('Live store vhost probe did not become ready')

        expected_sec = {
            'x-content-type-options': 'nosniff',
            'x-frame-options': 'SAMEORIGIN',
            'referrer-policy': 'strict-origin-when-cross-origin',
            'x-robots-tag': 'noindex, nofollow, noarchive',
        }
        checks = 0
        st, hdr, body = sreq('/.well-known/oauth-protected-resource/mcp/v1')
        assert st == 200 and b'https://store.sagegogo.com/mcp/v1' in body
        assert hdr.get('cache-control') == 'no-cache'
        assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
        for k, v in expected_sec.items():
            assert hdr.get(k) == v, f'store well-known {k}: expected {v!r}, got {hdr.get(k)!r}'
        checks += 1
        for path, loc in (('/', 'https://sagegogo.com/store/'), ('/pages/pricing.html', 'https://sagegogo.com/pages/pricing.html')):
            st, hdr, _ = sreq(path)
            assert st == 301 and hdr.get('location') == loc, f'store {path}: {st} {hdr}'
            assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
            for k, v in expected_sec.items():
                assert hdr.get(k) == v, f'store {path} {k}: expected {v!r}, got {hdr.get(k)!r}'
            checks += 1

        # POST trailing-slash normalization on OAuth device/token endpoints (308 preserves POST)
        for path, loc in (
            ('/oauth/device/', 'https://store.sagegogo.com/oauth/device'),
            ('/oauth/token/', 'https://store.sagegogo.com/oauth/token'),
        ):
            st, hdr, _ = sreq(path, method='POST')
            assert st == 308 and hdr.get('location') == loc, f'store POST {path}: {st} {hdr}'
            assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
            for k, v in expected_sec.items():
                assert hdr.get(k) == v, f'store POST {path} {k}: expected {v!r}, got {hdr.get(k)!r}'
            checks += 1

        # OPTIONS preflight on /mcp/v1 & /oauth/*: whitelisted origin -> 204 + ACAO;
        # no origin -> 204 without CORS headers; foreign origin -> 403 + zero access-control-allow-*
        for path in ('/mcp/v1', '/oauth/device', '/oauth/token'):
            for raw_origin, canonical in (
                ('https://store.sagegogo.com', 'https://store.sagegogo.com'),
                ('https://sagegogo.com', 'https://sagegogo.com'),
                ('https://store.sagegogo.com/', 'https://store.sagegogo.com'),
            ):
                st, hdr, _ = sreq(path, method='OPTIONS', headers={'Origin': raw_origin})
                assert st == 204, f'store OPTIONS {path} origin={raw_origin}: expected 204, got {st}'
                assert hdr.get('access-control-allow-origin') == canonical, f'store OPTIONS {path} ACAO: {hdr}'
                assert hdr.get('access-control-allow-methods') == 'GET, POST, OPTIONS'
                assert 'Authorization' in hdr.get('access-control-allow-headers', '')
                assert hdr.get('access-control-max-age') == '86400'
                assert hdr.get('cache-control') == 'no-store'
                assert hdr.get('vary') == 'Origin'
                assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
                for k, v in expected_sec.items():
                    assert hdr.get(k) == v, f'store OPTIONS {path} {k}: expected {v!r}, got {hdr.get(k)!r}'
                checks += 1

            st, hdr, _ = sreq(path, method='OPTIONS')
            assert st == 204, f'store OPTIONS {path} no-origin: expected 204, got {st}'
            assert not any(k.startswith('access-control-allow-') for k in hdr), f'no-origin leaked CORS: {hdr}'
            assert 'access-control-max-age' not in hdr, f'no-origin leaked Max-Age: {hdr}'
            assert hdr.get('cache-control') == 'no-store'
            assert hdr.get('vary') == 'Origin'
            assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
            for k, v in expected_sec.items():
                assert hdr.get(k) == v, f'store OPTIONS {path} no-origin {k}: expected {v!r}, got {hdr.get(k)!r}'
            checks += 1

            for foreign in (
                'https://evil.example',
                'http://store.sagegogo.com',
                'https://store.sagegogo.com.evil.example',
                'null',
            ):
                st, hdr, body = sreq(path, method='OPTIONS', headers={'Origin': foreign})
                assert st == 403, f'store OPTIONS {path} foreign={foreign}: expected 403, got {st}'
                assert hdr.get('content-type', '').startswith('application/json'), (
                    f'store OPTIONS {path} foreign content-type: {hdr}'
                )
                assert json.loads(body.decode('utf-8')) == {
                    'error': 'invalid_request',
                    'error_description': 'Request rejected.',
                }, f'store OPTIONS {path} foreign body: {body!r}'
                assert not any(k.startswith('access-control-allow-') for k in hdr), (
                    f'store OPTIONS {path} foreign={foreign} leaked CORS headers: {hdr}'
                )
                assert 'access-control-max-age' not in hdr
                assert hdr.get('cache-control') == 'no-store'
                assert hdr.get('vary') == 'Origin'
                assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
                for k, v in expected_sec.items():
                    assert hdr.get(k) == v, f'store OPTIONS {path} foreign {k}: expected {v!r}, got {hdr.get(k)!r}'
                checks += 1
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True)
    return checks


def audit_live_web_container(image, *, mount_dist=False):
    # Verify zero Node.js/npm binaries and zero node_modules in runtime web image
    no_node = subprocess.run(
        ['docker', 'run', '--rm', '--entrypoint', '/bin/sh', image, '-c',
         '! which node >/dev/null 2>&1 && ! which npm >/dev/null 2>&1 && (test ! -d /srv/sage || test -z "$(find /srv/sage -name node_modules)")'],
        capture_output=True,
    )
    assert no_node.returncode == 0, f'Runtime web image {image} unexpectedly contains node/npm or node_modules'

    public_css = next((ROOT / 'dist' / 'store' / '_next' / 'static' / 'css').glob('*.css')).name
    internal_css = next((ROOT / 'dist' / 'internal' / 'store-official' / '_next' / 'static' / 'css').glob('*.css')).name

    with tempfile.TemporaryDirectory(prefix='sage-store-live-gw-') as tmp:
        base_tmp = Path(tmp)
        sec_dir = base_tmp / 'secrets'
        sec_dir.mkdir()
        crowdtest_dir = base_tmp / 'crowdtest'
        (crowdtest_dir / 'assets' / 'fonts').mkdir(parents=True)
        (crowdtest_dir / 'index.html').write_text(
            '<!doctype html><html><head><meta name="robots" content="noindex, nofollow"></head>'
            '<body><div id="sage-desktop-root"></div><script src="./harness.js"></script></body></html>',
            encoding='utf-8',
        )
        (crowdtest_dir / 'harness.js').write_text('window.__CROWDTEST_PROBE__ = 1;\n', encoding='utf-8')
        (crowdtest_dir / 'assets' / 'fonts' / 'probe.woff2').write_bytes(b'wOF2probe')
        (crowdtest_dir / '.hidden').write_text('secret', encoding='utf-8')
        for p in [crowdtest_dir, *crowdtest_dir.rglob('*')]:
            p.chmod(0o755 if p.is_dir() else 0o644)

        downloads_dir = base_tmp / 'downloads'
        downloads_dir.mkdir()
        (downloads_dir / 'latest-mac.json').write_text('{"version":"0.3.3"}\n', encoding='utf-8')
        (downloads_dir / 'Sanbao-0.3.3-arm64.dmg').write_bytes(b'dmg-probe')
        (downloads_dir / 'Sanbao-0.3.3-arm64.zip').write_bytes(b'zip-probe')
        for p in [downloads_dir, *downloads_dir.iterdir()]:
            p.chmod(0o755 if p.is_dir() else 0o644)

        mock_server, mock_port = start_mock_catalog_server()
        probe_conf = base_tmp / 'docker-nginx-probe.conf'
        probe_conf.write_text(
            DOCKER_NGINX.read_text(encoding='utf-8').replace('http://app:8000', f'http://app:{mock_port}'),
            encoding='utf-8',
        )
        probe_conf.chmod(0o644)

        subprocess.run(
            [
                'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                '-subj', '/CN=sagegogo.com',
                '-addext', 'subjectAltName=DNS:sagegogo.com,DNS:www.sagegogo.com',
                '-keyout', str(sec_dir / 'tls_key'),
                '-out', str(sec_dir / 'tls_certificate'),
            ],
            check=True,
            capture_output=True,
        )
        pw = secrets.token_urlsafe(24)
        apr1 = subprocess.run(
            ['openssl', 'passwd', '-apr1', '-stdin'],
            input=pw + '\n',
            text=True,
            check=True,
            capture_output=True,
        ).stdout.strip()
        (sec_dir / 'preview_htpasswd').write_text(f'audit:{apr1}\n', encoding='utf-8')
        for item in sec_dir.iterdir():
            item.chmod(0o644)

        https_port = free_loopback_port()
        name = f'sage-store-infra-bridge-{https_port}'
        extra_mounts = [
            '-v', f'{crowdtest_dir}:/usr/share/nginx/html/internal/app-crowdtest:ro',
            '-v', f'{downloads_dir}:/srv/sage/dist/downloads:ro',
        ]
        if mount_dist:
            extra_mounts.extend(['-v', f'{ROOT / "dist"}:/srv/sage/dist:ro'])
        subprocess.run(
            [
                'docker', 'run', '-d', '--rm', '--pull', 'never', '--name', name,
                '--read-only', '--tmpfs', '/tmp', '--add-host', 'app:host-gateway',
                '-p', f'127.0.0.1:{https_port}:8444',
                '-v', f'{probe_conf}:/etc/nginx/nginx.conf:ro',
                '-v', f'{sec_dir}:/run/secrets:ro',
                *extra_mounts,
                '--entrypoint', 'nginx', image, '-g', 'daemon off;',
            ],
            check=True,
            capture_output=True,
        )
        try:
            ctx = ssl.create_default_context(cafile=str(sec_dir / 'tls_certificate'))
            valid_auth = 'Basic ' + base64.b64encode(f'audit:{pw}'.encode()).decode()
            wrong_auth = 'Basic ' + base64.b64encode(b'audit:wrong').decode()

            def req(path, headers=None):
                for _ in range(50):
                    try:
                        conn = http.client.HTTPSConnection('127.0.0.1', https_port, timeout=5, context=ctx)
                        conn.sock = ctx.wrap_socket(
                            socket.create_connection(('127.0.0.1', https_port), 5),
                            server_hostname='sagegogo.com',
                        )
                        hdrs = {'Host': 'sagegogo.com'}
                        if headers:
                            hdrs.update(headers)
                        conn.request('GET', path, headers=hdrs)
                        resp = conn.getresponse()
                        body = resp.read()
                        lower_headers = parse_unique_headers(resp.getheaders(), path)
                        conn.close()
                        return resp.status, lower_headers, body
                    except (ConnectionRefusedError, ssl.SSLError, OSError):
                        time.sleep(0.1)
                raise AssertionError('Live nginx gateway probe did not become ready')

            # Wait ready
            assert req('/index.html')[0] == 200

            # 1. Trailing-slash 308 redirects without internal port leak
            st, hdr, _ = req('/store')
            assert st == 308 and hdr.get('location') == '/store/', f'Unexpected /store redirect: {st} {hdr}'
            st, hdr, _ = req('/internal/store-official')
            assert st == 308 and hdr.get('location') == '/internal/store-official/', (
                f'Unexpected /internal/store-official redirect: {st} {hdr}'
            )

            # 2. Public /store/ HTML: 200 + no-cache + ETag 304 + full security headers
            st, hdr, body = req('/store/')
            assert st == 200 and b'<!DOCTYPE html>' in body
            assert hdr.get('cache-control') == 'no-cache'
            assert hdr.get('etag'), 'Missing ETag on /store/'
            assert hdr.get('x-robots-tag') == 'noindex, nofollow, noarchive'
            assert hdr.get('x-frame-options') == 'DENY'
            assert hdr.get('x-content-type-options') == 'nosniff'
            assert hdr.get('referrer-policy') == 'no-referrer'
            assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
            assert req('/store/', {'If-None-Match': hdr['etag']})[0] == 304

            # 3. Public /store/_next/static/ immutable cache & strict 404 / dotfile 404
            st, hdr, _ = req(f'/store/_next/static/css/{public_css}')
            assert st == 200 and hdr.get('cache-control') == 'public, max-age=31536000, immutable'
            assert req('/store/nonexistent-probe-route/')[0] == 404
            assert req('/store/.hidden')[0] == 404

            # 4. Internal static & API Basic Auth second gate (401 unauthenticated / wrong password)
            for protected in (
                '/internal/store-official/',
                f'/internal/store-official/_next/static/css/{internal_css}',
                '/internal/app-crowdtest',
                '/internal/app-crowdtest/',
                '/internal/app-crowdtest/harness.js',
                '/internal/app-crowdtest/assets/fonts/probe.woff2',
                '/api/store/internal',
                '/api/store/internal/',
                '/api/store/internal/official',
                '/api/store/internal/official/reviews',
            ):
                st_anon, hdr_anon, _ = req(protected)
                assert st_anon == 401 and 'Basic' in hdr_anon.get('www-authenticate', ''), (
                    f'Expected 401 Basic Auth on {protected}, got {st_anon}'
                )
                st_bad, _, _ = req(protected, {'Authorization': wrong_auth})
                assert st_bad == 401, f'Wrong Basic Auth accepted on {protected}: {st_bad}'

            # 5. Authenticated internal static UI & hashed chunks
            st, hdr, body = req('/internal/store-official/', {'Authorization': valid_auth})
            assert st == 200 and b'<!DOCTYPE html>' in body
            assert hdr.get('cache-control') == 'private, no-store'
            assert hdr.get('x-robots-tag') == 'noindex, nofollow, noarchive'
            assert hdr.get('x-frame-options') == 'DENY'

            st, hdr, _ = req(
                f'/internal/store-official/_next/static/css/{internal_css}',
                {'Authorization': valid_auth},
            )
            assert st == 200 and hdr.get('cache-control') == 'public, max-age=31536000, immutable'

            # 6. Authenticated /internal/app-crowdtest slash redirect, HTML CSP/cache/noindex, asset cache & dotfile 404
            st, hdr, _ = req('/internal/app-crowdtest', {'Authorization': valid_auth})
            assert st == 308 and hdr.get('location') == '/internal/app-crowdtest/', (
                f'Unexpected authenticated /internal/app-crowdtest redirect: {st} {hdr}'
            )

            st, hdr, body = req('/internal/app-crowdtest/', {'Authorization': valid_auth})
            assert st == 200 and b'sage-desktop-root' in body
            assert hdr.get('cache-control') == 'private, no-cache', f'Unexpected crowdtest HTML cache: {hdr}'
            assert 'noindex' in hdr.get('x-robots-tag', ''), f'Missing noindex on crowdtest: {hdr}'
            csp = hdr.get('content-security-policy', '')
            assert (
                "connect-src 'self'" in csp
                and "script-src 'self'" in csp
                and "frame-src 'self'" in csp
                and "frame-ancestors 'self'" in csp
            ), f'Unexpected crowdtest CSP: {csp}'
            assert hdr.get('x-frame-options') == 'SAMEORIGIN'
            assert hdr.get('x-content-type-options') == 'nosniff'
            assert hdr.get('referrer-policy') == 'no-referrer'
            assert 'max-age=31536000' in hdr.get('strict-transport-security', '')

            st, hdr, _ = req('/internal/app-crowdtest/assets/fonts/probe.woff2', {'Authorization': valid_auth})
            assert st == 200 and hdr.get('cache-control') == 'private, max-age=86400', (
                f'Unexpected crowdtest asset cache: {st} {hdr}'
            )
            assert "connect-src 'self'" in hdr.get('content-security-policy', '')
            assert req('/internal/app-crowdtest/.hidden', {'Authorization': valid_auth})[0] == 404

            # 7. Releases feed & immutable archives, RFC 9728 well-known metadata, and catalog dedup
            st, hdr, _ = req('/releases')
            assert st == 302 and hdr.get('location') == '/releases/latest-mac.json'
            assert hdr.get('cache-control') == 'no-cache'
            st, hdr, _ = req('/releases/latest-mac.json')
            assert st == 200 and hdr.get('cache-control') == 'no-cache'
            for archive in ('/releases/Sanbao-0.3.3-arm64.dmg', '/releases/Sanbao-0.3.3-arm64.zip'):
                st, hdr, _ = req(archive)
                assert st == 200 and hdr.get('cache-control') == 'public, max-age=31536000, immutable', f'{archive}: {st} {hdr}'
            for wk in ('/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp/v1'):
                st, hdr, body = req(wk)
                assert st == 200 and b'https://store.sagegogo.com/mcp/v1' in body
                assert hdr.get('cache-control') == 'no-cache'
                assert hdr.get('x-robots-tag') == 'noindex, nofollow, noarchive'
                assert hdr.get('x-frame-options') == 'DENY'
                assert hdr.get('x-content-type-options') == 'nosniff'
                assert hdr.get('referrer-policy') == 'no-referrer'
                assert 'max-age=31536000' in hdr.get('strict-transport-security', '')
            st, hdr, body = req('/api/store/v1/catalog')
            assert st == 200 and b'"ok":true' in body
            assert hdr.get('referrer-policy') == 'no-referrer', f'Expected nginx Referrer-Policy: {hdr}'
            assert hdr.get('x-frame-options') == 'DENY'
            assert hdr.get('x-content-type-options') == 'nosniff'
            assert hdr.get('strict-transport-security') == 'max-age=31536000'
            assert hdr.get('cache-control') == 'no-store'
        finally:
            subprocess.run(['docker', 'rm', '-f', name], capture_output=True)
            mock_server.shutdown()
            mock_server.server_close()
        store_checks = audit_live_store_vhost(image, base_tmp)
    return 27 + store_checks


def main():
    if sys.argv[1:] and not (len(sys.argv) == 3 and sys.argv[1] == '--web-image'):
        print('Usage: store-infra-bridge-audit.py [--web-image <local-sage-web-image>]', file=sys.stderr)
        return 2
    audit_dockerfile_and_ignore()
    store_html_count, internal_html_count = audit_build_release_artifacts()
    cache_cases = audit_docker_nginx()
    web_image, mount_dist = find_store_enabled_web_image()
    live_checks = audit_live_web_container(web_image, mount_dist=mount_dist) if web_image else 0
    print(
        json.dumps(
            {
                'status': 'passed',
                'dockerfile_stages': ['store-build', 'build', 'app', 'web'],
                'runtime_node_footprint': 0,
                'store_public_html_pages': store_html_count,
                'store_internal_html_pages': internal_html_count,
                'sitemap_store_or_internal_urls': 0,
                'nginx_cache_cases_verified': cache_cases,
                'live_container_image': web_image,
                'live_gateway_checks': live_checks,
                'internal_basic_auth_gates': [
                    'location = /api/store/internal',
                    'location ^~ /api/store/internal/',
                    'location ^~ /internal/store-official/',
                    'location = /internal/app-crowdtest',
                    'location ^~ /internal/app-crowdtest/',
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
