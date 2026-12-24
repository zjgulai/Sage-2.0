"""Batch 4 red-team drills for the Store MCP gateway.

Covers RFC 9728 OAuth protected-resource discovery, CORS preflight origin
allow-listing, JSON-RPC tools/list hidden-stub exclusion, and query-string
hygiene (403 rejection + no query echo + access-log path-only formats).
"""
import json
import logging
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import resolve
from django.utils import timezone

from . import store_mcp
from .http import OAuthQueryFilter
from .models import BillingAccount, Membership, StoreKeyCall
from .store_keys import _create_key

PUBLIC_TOOLS = [
    'sage_search',
    'sage_describe',
    'sage_upload',
    'sage_quote',
    'sage_run',
    'sage_get_run',
    'sage_accept',
    'sage_appeal',
    'sage_balance',
    'sage_ad_diagnosis',
]
HIDDEN_STUB = 'sage_provide_input'
WELL_KNOWN_PATH = '/.well-known/oauth-protected-resource'
EXPECTED_RESOURCE = 'https://store.sagegogo.com/mcp/v1'
EXPECTED_AUTH_SERVER = 'https://auth.sagegogo.com/oidc'
DEPLOY_DIR = Path(settings.BASE_DIR) / 'drafts' / 'restricted-deploy'
GATEWAY_NGINX_FILES = (
    DEPLOY_DIR / 'docker-nginx.conf',
    DEPLOY_DIR / 'prod-20261107' / 'nginx-sagegogo.conf',
    DEPLOY_DIR / 'store.sagegogo.com.conf',
    DEPLOY_DIR / 'store-nginx.conf',
)
GUNICORN_CONF = DEPLOY_DIR / 'docker-gunicorn.conf.py'


def _extract_oauth_metadata_blocks(text):
    return list(re.finditer(
        r'location\s*=\s*/\.well-known/oauth-protected-resource\s*\{(?P<body>.*?)^\s*\}',
        text,
        re.S | re.M,
    ))


def _nginx_log_formats(text):
    return re.findall(r"log_format\s+(\w+)\s+((?:'[^']*'\s*)+);", text)


class _ListLogHandler(logging.Handler):
    def __init__(self, sink):
        super().__init__()
        self.sink = sink

    def emit(self, record):
        self.sink.append(self.format(record))


class Batch4RedTeamMcpGatewayTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(
            username='mcp-redteam-owner', first_name='MCP RedTeam',
        )
        self.account = BillingAccount.objects.create(
            kind='personal', name='MCP RedTeam · 个人', personal_owner=self.owner,
        )
        Membership.objects.create(account=self.account, user=self.owner, role='owner')
        self.key, self.full_key = _create_key(
            self.owner,
            self.account,
            {
                'name': 'RedTeam Drill',
                'workflows': [],
                'monthly_budget': 500,
                'per_run_cap': 100,
                'validity_days': 90,
            },
            source='manual',
            client_name='RedTeam Drill',
            now=timezone.now(),
        )
        self.client = Client()

    def _rpc(self, method, params=None, id_=1, key=None, path='/mcp/v1', **headers):
        body = {'jsonrpc': '2.0', 'method': method}
        if id_ is not None:
            body['id'] = id_
        if params is not None:
            body['params'] = params
        if key is not None:
            headers['HTTP_AUTHORIZATION'] = 'Bearer ' + key
        return self.client.post(path, json.dumps(body), content_type='application/json', **headers)

    def test_oauth_protected_resource_metadata_discovery(self):
        # RFC 9728 metadata is registered at the nginx edge/gateway (exact match
        # ahead of the dotfile deny rule), not in Django urls.py.
        checked_blocks = 0
        for path in GATEWAY_NGINX_FILES:
            self.assertTrue(path.is_file(), path)
            text = path.read_text(encoding='utf-8')
            blocks = _extract_oauth_metadata_blocks(text)
            self.assertTrue(blocks, f'{path}: missing {WELL_KNOWN_PATH} location')
            dotfile_match = re.search(r'location\s*~\s*/\\\.', text)
            for match in blocks:
                checked_blocks += 1
                body = match.group('body')
                self.assertIn('default_type application/json;', body, str(path))
                status_match = re.search(r"return\s+(\d+)\s+'([^']+)'\s*;", body)
                self.assertIsNotNone(status_match, f'{path}: missing return JSON payload')
                self.assertEqual(status_match.group(1), '200', str(path))
                payload = json.loads(status_match.group(2))
                self.assertEqual(payload['resource'], EXPECTED_RESOURCE)
                self.assertEqual(payload['authorization_servers'], [EXPECTED_AUTH_SERVER])
                self.assertEqual(payload['bearer_methods_supported'], ['header'])
                self.assertEqual(payload.get('resource_name'), 'Sage Store MCP')
                self.assertTrue(
                    {'resource', 'authorization_servers', 'bearer_methods_supported'}.issubset(payload)
                )
                if dotfile_match is not None:
                    self.assertLess(
                        match.start(), dotfile_match.start(),
                        f'{path}: well-known metadata must win over dotfile deny',
                    )
        self.assertGreaterEqual(checked_blocks, 5)

        # Simulated gateway response: 200 + application/json + RFC 9728 fields.
        gateway_text = GATEWAY_NGINX_FILES[0].read_text(encoding='utf-8')
        gateway_body = _extract_oauth_metadata_blocks(gateway_text)[0].group('body')
        status = int(re.search(r'return\s+(\d+)', gateway_body).group(1))
        content_type = re.search(r'default_type\s+([^;\s]+)', gateway_body).group(1)
        payload = json.loads(re.search(r"return\s+\d+\s+'([^']+)'", gateway_body).group(1))
        self.assertEqual(status, 200)
        self.assertEqual(content_type, 'application/json')
        for field in ('resource', 'authorization_servers', 'bearer_methods_supported'):
            self.assertIn(field, payload)

        # Django has no route for the well-known path; public_file rejects dotfiles with 404.
        self.assertEqual(resolve(WELL_KNOWN_PATH).func.__name__, 'public_file')
        django_response = self.client.get(WELL_KNOWN_PATH)
        self.assertEqual(django_response.status_code, 404)
        self.assertEqual(django_response.json()['error']['code'], 'NOT_FOUND')

    def test_mcp_cors_preflight_whitelisted_and_foreign_origin(self):
        for origin in ('https://store.sagegogo.com', 'https://sagegogo.com'):
            preflight = self.client.options(
                '/mcp/v1',
                HTTP_ORIGIN=origin,
                HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
            )
            self.assertEqual(preflight.status_code, 204, origin)
            self.assertEqual(preflight['Access-Control-Allow-Origin'], origin)
            self.assertNotEqual(preflight['Access-Control-Allow-Origin'], '*')
            self.assertEqual(preflight['Vary'], 'Origin')
            self.assertEqual(preflight['Access-Control-Allow-Methods'], 'GET, POST, OPTIONS')
            self.assertEqual(
                preflight['Access-Control-Allow-Headers'],
                'Authorization, Content-Type, Accept, MCP-Protocol-Version, Last-Event-ID',
            )
            self.assertEqual(preflight['Access-Control-Max-Age'], '86400')
            self.assertEqual(preflight['Cache-Control'], 'no-store')
            self.assertEqual(preflight['Allow'], 'GET, POST, OPTIONS')

        # Trailing slash on a whitelisted origin normalizes to the canonical origin.
        normalized = self.client.options(
            '/mcp/v1',
            HTTP_ORIGIN='https://store.sagegogo.com/',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
        )
        self.assertEqual(normalized.status_code, 204)
        self.assertEqual(normalized['Access-Control-Allow-Origin'], 'https://store.sagegogo.com')

        # Foreign origins are rejected without ever emitting ACAO or '*'.
        for foreign in (
            'https://evil.example',
            'http://store.sagegogo.com',
            'https://store.sagegogo.com.evil.example',
            'https://sagegogo.com.evil.example',
            'null',
        ):
            rejected = self.client.options(
                '/mcp/v1',
                HTTP_ORIGIN=foreign,
                HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
            )
            self.assertEqual(rejected.status_code, 403, foreign)
            self.assertFalse(rejected.has_header('Access-Control-Allow-Origin'), foreign)
            self.assertEqual(rejected.headers.get('Access-Control-Allow-Origin', ''), '', foreign)
            self.assertEqual(rejected['Vary'], 'Origin')
            self.assertEqual(rejected['Cache-Control'], 'no-store')
            self.assertEqual(rejected.json(), {
                'error': 'invalid_request',
                'error_description': 'Request rejected.',
            })

        # OPTIONS without Origin stays 204 with no wildcard ACAO.
        no_origin = self.client.options('/mcp/v1')
        self.assertEqual(no_origin.status_code, 204)
        self.assertFalse(no_origin.has_header('Access-Control-Allow-Origin'))
        self.assertIn('POST', no_origin['Allow'])

        # Actual POST keeps the same origin allow-list contract.
        allowed = self._rpc('ping', key=self.full_key, HTTP_ORIGIN='https://store.sagegogo.com')
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed['Access-Control-Allow-Origin'], 'https://store.sagegogo.com')
        self.assertEqual(allowed['Vary'], 'Origin')
        evil = self._rpc('ping', key=self.full_key, HTTP_ORIGIN='https://evil.example')
        self.assertEqual(evil.status_code, 403)
        self.assertFalse(evil.has_header('Access-Control-Allow-Origin'))
        self.assertEqual(evil.json()['error']['code'], -32600)

        # Host nginx CORS map also defaults empty and never uses '*'.
        host_nginx = (DEPLOY_DIR / 'prod-20261107' / 'nginx-sagegogo.conf').read_text(encoding='utf-8')
        map_match = re.search(
            r'map\s+\$http_origin\s+\$sage_edge_cors_origin\s*\{(?P<body>.*?)^\s*\}',
            host_nginx,
            re.S | re.M,
        )
        self.assertIsNotNone(map_match)
        map_body = map_match.group('body')
        self.assertRegex(map_body, r'default\s+""\s*;')
        self.assertNotIn('*', map_body)

    def test_mcp_tools_list_exposes_exactly_ten_tools_without_hidden_stub(self):
        response = self._rpc('tools/list', key=self.full_key, id_=101)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Cache-Control'], 'no-store')
        body = response.json()
        self.assertEqual(body['jsonrpc'], '2.0')
        self.assertEqual(body['id'], 101)
        self.assertNotIn('error', body)
        tools = body['result']['tools']
        self.assertEqual(len(tools), 10)
        names = [tool['name'] for tool in tools]
        self.assertEqual(names, PUBLIC_TOOLS)
        self.assertEqual(len(set(names)), 10)
        self.assertNotIn(HIDDEN_STUB, names)
        self.assertEqual(len(store_mcp.ALL_TOOLS), 11)
        self.assertEqual(len(store_mcp.TOOLS), 10)
        self.assertEqual(store_mcp.HIDDEN_STUB_TOOLS, frozenset({HIDDEN_STUB}))
        self.assertEqual(
            [row[0] for row in store_mcp.ALL_TOOLS if row[0] not in store_mcp.HIDDEN_STUB_TOOLS],
            names,
        )
        self.assertEqual([tool['name'] for tool in store_mcp.tool_list()], PUBLIC_TOOLS)
        for tool in tools:
            self.assertEqual(tool['title'], tool['name'])
            self.assertTrue(isinstance(tool['description'], str) and tool['description'].strip())
            self.assertEqual(tool['inputSchema']['type'], 'object')
            self.assertIs(tool['inputSchema']['additionalProperties'], False)
            self.assertIsInstance(tool['inputSchema']['properties'], dict)
            self.assertIsInstance(tool['inputSchema']['required'], list)
            annotations = tool['annotations']
            self.assertIsInstance(annotations['readOnlyHint'], bool)
            self.assertIs(annotations['openWorldHint'], False)

    def test_mcp_initialize_and_ping_handshake(self):
        init = self._rpc(
            'initialize',
            {
                'protocolVersion': '2025-03-26',
                'capabilities': {},
                'clientInfo': {'name': 'redteam-drill', 'version': '1'},
            },
            key=self.full_key,
            id_=1,
        )
        self.assertEqual(init.status_code, 200, init.content)
        result = init.json()['result']
        self.assertEqual(result['protocolVersion'], '2025-03-26')
        self.assertEqual(result['capabilities'], {'tools': {'listChanged': False}})
        self.assertEqual(
            result['serverInfo'],
            {'name': 'sage-store', 'title': 'Sage Store', 'version': '1.0.0'},
        )
        self.assertTrue(result['instructions'].endswith('https://store.sagegogo.com/install/market.md'))

        fallback = self._rpc('initialize', {'protocolVersion': '1999-01-01'}, key=self.full_key, id_=2)
        self.assertEqual(fallback.json()['result']['protocolVersion'], '2025-06-18')

        ping = self._rpc('ping', key=self.full_key, id_=3)
        self.assertEqual(ping.status_code, 200)
        self.assertEqual(ping.json(), {'jsonrpc': '2.0', 'id': 3, 'result': {}})

        unauthenticated = self._rpc('tools/list', key=None, id_=4)
        self.assertEqual(unauthenticated.status_code, 401)
        self.assertEqual(
            unauthenticated['WWW-Authenticate'],
            'Bearer realm="sage-store", error="invalid_token"',
        )

    def test_mcp_query_string_hygiene_blocks_and_does_not_echo_or_log_secret(self):
        secret = 'secret123'
        captured = []
        handler = _ListLogHandler(captured)
        handler.setFormatter(logging.Formatter('%(name)s %(levelname)s %(message)s'))
        loggers = [
            logging.getLogger(name)
            for name in ('', 'django.server', 'django.request', 'gunicorn.access', 'sage')
        ]
        for logger in loggers:
            logger.addHandler(handler)
        try:
            response = self._rpc(
                'tools/call',
                {'name': 'sage_get_run', 'arguments': {'run_id': 'R-HYGIENE'}},
                key=self.full_key,
                id_=77,
                path=f'/mcp/v1?code={secret}',
            )
            well_known_probe = self.client.get(f'{WELL_KNOWN_PATH}?code={secret}')
        finally:
            for logger in loggers:
                logger.removeHandler(handler)

        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertEqual(body['jsonrpc'], '2.0')
        self.assertIsNone(body['id'])
        self.assertEqual(body['error'], {'code': -32600, 'message': 'Request rejected.'})
        self.assertNotIn(secret, response.content.decode('utf-8'))
        for header_name, header_value in response.headers.items():
            self.assertNotIn(secret, header_value, header_name)

        request = response.wsgi_request
        self.assertEqual(request.method, 'POST')
        self.assertEqual(request.GET.dict(), {'code': secret})
        self.assertEqual(request.path, '/mcp/v1')
        self.assertEqual(request.META['PATH_INFO'], '/mcp/v1')
        self.assertEqual(request.META['QUERY_STRING'], f'code={secret}')
        self.assertEqual(StoreKeyCall.objects.count(), 0)

        # Control request without query string reaches the tool and records a call.
        control = self._rpc(
            'tools/call',
            {'name': 'sage_get_run', 'arguments': {'run_id': 'R-HYGIENE'}},
            key=self.full_key,
            id_=78,
        )
        self.assertEqual(control.status_code, 200)
        self.assertEqual(control.json()['result']['structuredContent']['error']['code'], 'RUN_NOT_FOUND')
        self.assertEqual(StoreKeyCall.objects.count(), 1)

        self.assertEqual(well_known_probe.status_code, 404)
        self.assertNotIn(secret, well_known_probe.content.decode('utf-8'))
        self.assertEqual(well_known_probe.wsgi_request.path, WELL_KNOWN_PATH)

        # No in-process captured log line emitted during the request contains the secret.
        self.assertEqual([line for line in captured if secret in line], [])

        # Nginx access-log formats log only $uri (never $request_uri / $args / $query_string).
        forbidden_nginx = re.compile(r'\$(?:request_uri|args|query_string|request)(?![a-zA-Z0-9_])')
        nginx_formats_checked = 0
        for path in GATEWAY_NGINX_FILES:
            text = path.read_text(encoding='utf-8')
            for name, raw in _nginx_log_formats(text):
                fmt = ''.join(re.findall(r"'([^']*)'", raw))
                nginx_formats_checked += 1
                self.assertIn('$uri', fmt, f'{path}: {name} missing $uri')
                self.assertIsNone(
                    forbidden_nginx.search(fmt),
                    f'{path}: {name} logs raw URI/query string: {fmt}',
                )
                rendered = (
                    fmt
                    .replace('$time_iso8601', '2026-12-24T14:50:00+08:00')
                    .replace('$remote_addr', '127.0.0.1')
                    .replace('$request_method', 'POST')
                    .replace('$uri', '/mcp/v1')
                    .replace('$status', '403')
                    .replace('$body_bytes_sent', '64')
                    .replace('$request_time', '0.001')
                    .replace('$request_id', 'drill-probe')
                    .replace('$host', 'store.sagegogo.com')
                )
                self.assertNotIn(secret, rendered, f'{path}: {name} simulated line leaked secret')
        self.assertGreaterEqual(nginx_formats_checked, 4)

        # Gunicorn access_log_format logs %(U)s (PATH_INFO), never %(q)s/%(r)s.
        gunicorn_text = GUNICORN_CONF.read_text(encoding='utf-8')
        fmt_match = re.search(r"^access_log_format\s*=\s*'([^']+)'", gunicorn_text, re.M)
        self.assertIsNotNone(fmt_match, 'missing gunicorn access_log_format')
        gunicorn_fmt = fmt_match.group(1)
        self.assertIn('%(U)s', gunicorn_fmt)
        self.assertIsNone(re.search(r'%(?:q|r)\)s', gunicorn_fmt), gunicorn_fmt)
        atoms = {
            't': '[24/Dec/2026:14:50:00 +0800]',
            'm': 'POST',
            'U': request.META['PATH_INFO'],
            's': '403',
            'b': '64',
            'L': '0.001000',
            'q': request.META['QUERY_STRING'],
            'r': f'POST /mcp/v1?code={secret} HTTP/1.1',
        }
        gunicorn_line = re.sub(r'%\(([a-zA-Z])\)s', lambda m: atoms.get(m.group(1), ''), gunicorn_fmt)
        self.assertNotIn(secret, gunicorn_line)

        # OAuthQueryFilter is wired on django.server, django.request, and gunicorn.access;
        # its own regex covers OAuth callback paths (in production, nginx/gunicorn access
        # log formats above exclude query strings for /mcp/v1).
        logging_cfg = settings.LOGGING
        self.assertEqual(logging_cfg['filters']['oauth_query']['()'], 'backend.http.OAuthQueryFilter')
        for logger_name in ('django.server', 'django.request', 'gunicorn.access'):
            self.assertIn('oauth_query', logging_cfg['loggers'][logger_name].get('filters', []))
        callback_record = logging.LogRecord(
            'django.server',
            logging.INFO,
            'fixture',
            1,
            '"%s" %s %s',
            ('GET /api/auth/google/callback?code=secret123 HTTP/1.1', '303', '0'),
            None,
        )
        OAuthQueryFilter().filter(callback_record)
        self.assertNotIn(secret, callback_record.getMessage())
