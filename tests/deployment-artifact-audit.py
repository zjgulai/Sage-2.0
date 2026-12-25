#!/usr/bin/env python3
"""Static regression checks for the offline deployment artifacts."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / 'drafts' / 'restricted-deploy'
PROD = DEPLOY / 'prod-20261107'


def contents(path):
    return path.read_text(encoding='utf-8')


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
    import re
    for loc_header in (r'location\s*=\s*/\s*\{', r'location\s*/\s*\{'):
        matches = list(re.finditer(loc_header + r'([^}]*)\}', store_vhost))
        assert matches, f'store.sagegogo.com.conf missing {loc_header}'
        for match in matches:
            assert 'add_header' not in match.group(1), (
                f'store.sagegogo.com.conf {loc_header} must inherit server-level add_header'
            )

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
