#!/usr/bin/env python3
"""Six CI static & dynamic contract circuit breakers for Sage Store v2 (SPEC-04 §4.2 & TKT-12).

Usage:
  SAGE_ENV=test .venv/bin/python tests/store-v2-contract-audit.py
  SAGE_ENV=test .venv/bin/python tests/store-v2-contract-audit.py --self-test
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

LEGAL_ENTITY = '深圳市众妙之门科技有限公司'
ICP_LICENSE = '粤ICP备2026173751号'
ENTERPRISE_TYPO = '众' + '智之门'

# Constructed via concatenation so Gate 2 / Gate 4 / Gate 5 self-scans remain 0-hit clean.
CLEAN_ROOM_TOKEN_A = 'B' + 'OS'
CLEAN_ROOM_TOKEN_B = 'S' + 'RC'
ASIN_PREFIX = 'B' + '0'
AWS_KEY_PREFIX = 'AK' + 'IA'
PRIV_KEY_HEADER = 'BEGIN ' + 'PRIVATE KEY'
PRIV_KEY_Typed_RE = re.compile(r'BEGIN (?:RSA |EC |OPENSSH )?' + 'PRIVATE KEY')
ORIGIN_SV = 'SV' + '-Agent'
ORIGIN_AD_SPACE = 'AD' + r'\s+Agent'
ORIGIN_AD_FLEX = 'AD' + r'[\s_-]?Agent'
ORIGIN_AD_GROWTH = 'AD' + '-Growth'
ORIGIN_PAPER_1 = 'paper' + '_to_skills'
ORIGIN_PAPER_2 = 'paper2' + 'skills'

GRADIENT_RE = re.compile(
    r'(?i)(?:\b(?:linear-gradient|radial-gradient|conic-gradient|'
    r'repeating-linear-gradient|repeating-radial-gradient)\s*\('
    r'|\bbg-(?:gradient-to|linear|radial)-[a-z0-9-]+\b'
    r'|<(?:linearGradient|radialGradient)\b)'
)
CLEAN_ROOM_RE = re.compile(
    rf'(?i)(?:\b{CLEAN_ROOM_TOKEN_A}\b|{CLEAN_ROOM_TOKEN_A}_|_{CLEAN_ROOM_TOKEN_A}\b|{CLEAN_ROOM_TOKEN_B}[-_]?015\b)'
)
INTERNAL_SURFACE_RE = re.compile(
    r'(?i)(?:store-official|StoreOfficial|/internal/store-official|'
    r'/internal/app-crowdtest|app-crowdtest|'
    r'/api/store/internal/official|BlueprintInspector|data-blueprint-inspector)'
)
ROBOTS_NOINDEX_RE = re.compile(
    r'<meta\b[^>]*\bname=["\']robots["\'][^>]*\bcontent=["\'][^"\']*noindex\s*,\s*nofollow[^"\']*["\']'
    r'|<meta\b[^>]*\bcontent=["\'][^"\']*noindex\s*,\s*nofollow[^"\']*["\'][^>]*\bname=["\']robots["\']',
    re.I,
)
INTERNAL_NEXT_ASSET_RE = re.compile(r'(?:href|src)="([^"]*/_next/static/[^"]*)"')

# Exact 24 machine rules from sage-d04-05-seller-sanitization-v1.json (Epoch v1.2).
D04_05_UI_WARNING_RULE_IDS: frozenset[str] = frozenset({'RULE-INTERNAL-PROTOCOL-JARGON'})
D04_05_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('RULE-STORE-ROUTE-CODE', re.compile(r'\b' + r'ST-0[1-6]\b')),
    ('RULE-DOMAIN-CODE', re.compile(r'\bD(?:0[1-9]|10)(?:-\d{2})?\b')),
    ('RULE-SCENARIO-CODE', re.compile(r'\b' + r'SCN-[A-Z0-9-]+\b')),
    ('RULE-BVS-CODE', re.compile(r'\b' + r'BVS-\d{2}\b')),
    ('RULE-CVS-CODE', re.compile(r'\b' + r'CVS-\d{2}\b')),
    ('RULE-KNOWLEDGE-TIER', re.compile(r'\bK[0-8](?:[–-]K[0-8])?\b')),
    ('RULE-WORK-PACKAGE', re.compile(r'\b' + r'WP-[A-Z0-9-]+\b')),
    ('RULE-OPERATING-SCOPE-IDENT', re.compile(r'\b' + 'Operating' + r'Scope\b')),
    ('RULE-SPECIALIST-SEAT-ID', re.compile(r'\b(?:' + r'AGT-\d+|specialist-seat-\d+)\b')),
    ('RULE-MANAGEMENT-SEAT-ID', re.compile(r'\b' + r'MGT-\d+\b')),
    ('RULE-DUTY-SLOT-ID', re.compile(r'\b(?:' + r'DUTY-|SKILL-AGT-\d+-)[A-Z0-9-]*\b')),
    ('RULE-PLATFORM-PKG-ID', re.compile(r'\b' + r'P-\d+\b')),
    ('RULE-UNIFIED-DECISION-ID', re.compile(r'\b' + r'UD-\d+\b')),
    ('RULE-ARCHITECTURE-GAP-ID', re.compile(r'\b' + r'GAP-\d+\b')),
    (
        'RULE-LEGACY-AGENT-BRAND',
        re.compile(rf'\b(?:{ORIGIN_SV}|{ORIGIN_AD_SPACE}|{ORIGIN_AD_GROWTH})\b'),
    ),
    (
        'RULE-INTERNAL-SOURCE-REPO',
        re.compile(rf'\b(?:{ORIGIN_PAPER_1}|{ORIGIN_PAPER_2})\b', re.IGNORECASE),
    ),
    (
        'RULE-CLEANROOM-RED-SOURCE',
        re.compile(rf'(?:\b{CLEAN_ROOM_TOKEN_A}\b|\b{CLEAN_ROOM_TOKEN_B}-015\b|{ENTERPRISE_TYPO})'),
    ),
    ('RULE-REAL-ASIN-LITERAL', re.compile(rf'\b{ASIN_PREFIX}[A-Z0-9]{{8}}\b')),
    ('RULE-OFFICIAL-REVIEW-ID', re.compile(r'\b' + r'ORV-\d{8}-[A-Z0-9-]+\b')),
    ('RULE-INTERNAL-FLOW-ID', re.compile(r'\b' + r'FLOW-[A-Z0-9-]+\b')),
    ('RULE-MGT-SKILL-SLOT-ID', re.compile(r'\b' + r'SKILL-MGT-\d+-[A-Z0-9-]+\b')),
    ('RULE-SOURCE-CATALOG-ID', re.compile(rf'\b{CLEAN_ROOM_TOKEN_B}-\d{{3,4}}\b')),
    ('RULE-INTERNAL-COST-MICROS', re.compile(r'\b' + r'cost_micros\b')),
    ('RULE-INTERNAL-PROTOCOL-JARGON', re.compile(r'\b(?:MCP|JSON-RPC|Cordis)\b')),
)

SELLER_FULL_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    *(
        (rid, rx)
        for rid, rx in D04_05_RULES
        if rid not in D04_05_UI_WARNING_RULE_IDS
    ),
    ('ST-*', re.compile(r'\b' + r'ST-(?:0[1-6]|[A-Z0-9-]+)\b')),
    ('BVS-*', re.compile(r'\b' + r'BVS-[A-Z0-9-]+\b')),
    ('CVS-*', re.compile(r'\b' + r'CVS-[A-Z0-9-]+\b')),
    (
        'internal_agent_or_cost',
        re.compile(
            rf'(?i)\b(?:{ORIGIN_SV}|{ORIGIN_AD_FLEX}|{ORIGIN_AD_GROWTH}|{ORIGIN_PAPER_1}|{ORIGIN_PAPER_2}|cost_micros|execution_ledger)\b'
        ),
    ),
    ('trace_meta', re.compile(r'"trace' + '_meta"')),
)
SELLER_VISIBLE_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('D01-D10', re.compile(r'\bD(?:0[1-9]|10)-[A-Z0-9-]+\b')),
    ('K0-K8', re.compile(r'\bK[0-8](?:-[A-Z0-9-]+)?\b')),
)

ASIN_RE = re.compile(rf'\b{ASIN_PREFIX}[A-Z0-9]{{8}}\b')
AWS_AKIA_RE = re.compile(rf'\b{AWS_KEY_PREFIX}[0-9A-Z]{{16}}\b')

SKIP_DIRS = {'__pycache__', 'node_modules', '.next', '.git', '.venv'}
CODE_TEXT_EXTS = {
    '.py', '.ts', '.tsx', '.mts', '.js', '.mjs', '.cjs',
    '.css', '.html', '.svg', '.json', '.txt',
}
KANDER_MAX_LINES = 1000


class CircuitBreakerFailure(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f'[{code}] {message}')
        self.code = code
        self.detail = message


def iter_files(base: Path, suffixes: set[str] | None = None) -> list[Path]:
    if not base.exists():
        return []
    if base.is_file():
        return [base] if (suffixes is None or base.suffix.lower() in suffixes) else []
    collected: list[Path] = []
    for path in sorted(base.rglob('*')):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        if suffixes is not None and path.suffix.lower() not in suffixes:
            continue
        collected.append(path)
    return collected


def strip_html_scripts_and_styles(html: str) -> str:
    text = re.sub(r'<script[\s\S]*?</script>', ' ', html, flags=re.I)
    text = re.sub(r'<style[\s\S]*?</style>', ' ', text, flags=re.I)
    return re.sub(r'<[^>]+>', ' ', text)


def gate_1_zero_gradients(root: Path) -> dict[str, int]:
    targets = (
        root / 'web-store' / 'src',
        root / 'web-store' / 'src-internal',
        root / 'dist' / 'store',
        root / 'dist' / 'internal',
    )
    exts = {'.ts', '.tsx', '.js', '.mjs', '.cjs', '.css', '.html', '.svg'}
    scanned = 0
    violations: list[str] = []
    for target in targets:
        for file_path in iter_files(target, exts):
            scanned += 1
            content = file_path.read_text(encoding='utf-8', errors='replace')
            match = GRADIENT_RE.search(content)
            if match:
                rel = file_path.relative_to(root)
                violations.append(f'{rel}: matched {match.group(0)!r}')
    if scanned == 0:
        raise CircuitBreakerFailure(
            'GATE_1_GRADIENT_FORBIDDEN',
            'Zero files scanned for Gate 1; run release build first.',
        )
    if violations:
        raise CircuitBreakerFailure(
            'GATE_1_GRADIENT_FORBIDDEN',
            f'Gradient tokens detected ({len(violations)}): ' + '; '.join(violations[:10]),
        )
    return {'files_scanned': scanned, 'gradient_hits': 0}


def gate_2_clean_room(root: Path) -> dict[str, int]:
    targets = (
        root / 'backend',
        root / 'web-store' / 'src',
        root / 'web-store' / 'src-internal',
        root / 'web-store' / 'scripts',
        root / 'web-store' / 'tests',
        root / 'src',
        root / 'tests',
    )
    scanned = 0
    violations: list[str] = []
    for target in targets:
        for file_path in iter_files(target, CODE_TEXT_EXTS):
            scanned += 1
            content = file_path.read_text(encoding='utf-8', errors='replace')
            match = CLEAN_ROOM_RE.search(content)
            if match:
                rel = file_path.relative_to(root)
                violations.append(f'{rel}: matched {match.group(0)!r}')
    if violations:
        raise CircuitBreakerFailure(
            'GATE_2_CLEAN_ROOM_VIOLATION',
            f'Clean-room forbidden identifiers detected ({len(violations)}): '
            + '; '.join(violations[:10]),
        )
    return {'files_scanned': scanned, 'clean_room_hits': 0}


def gate_3_public_internal_isolation(root: Path) -> dict[str, int | bool]:
    public_targets = (
        root / 'dist' / 'store',
        root / 'pages',
        root / 'dist' / 'pages',
        root / 'sitemap.xml',
        root / 'dist' / 'sitemap.xml',
        root / 'web-store' / 'src',
    )
    scanned = 0
    violations: list[str] = []
    for target in public_targets:
        for file_path in iter_files(target, CODE_TEXT_EXTS | {'.xml'}):
            scanned += 1
            content = file_path.read_text(encoding='utf-8', errors='replace')
            match = INTERNAL_SURFACE_RE.search(content)
            if match:
                rel = file_path.relative_to(root)
                violations.append(f'{rel}: leaked {match.group(0)!r}')
    if violations:
        raise CircuitBreakerFailure(
            'GATE_3_INTERNAL_SURFACE_LEAK',
            f'Internal surface token leaked into public tree ({len(violations)}): '
            + '; '.join(violations[:10]),
        )

    internal_dir = root / 'dist' / 'internal' / 'store-official'
    internal_index = internal_dir / 'index.html'
    if not internal_index.is_file() or internal_index.stat().st_size == 0:
        raise CircuitBreakerFailure(
            'GATE_3_INTERNAL_SURFACE_LEAK',
            'Missing or empty dist/internal/store-official/index.html',
        )

    internal_refs = 0
    for html_file in iter_files(internal_dir, {'.html'}):
        html = html_file.read_text(encoding='utf-8', errors='replace')
        for ref in INTERNAL_NEXT_ASSET_RE.findall(html):
            internal_refs += 1
            if not ref.startswith('/internal/store-official/_next/static/'):
                raise CircuitBreakerFailure(
                    'GATE_3_INTERNAL_SURFACE_LEAK',
                    f'{html_file.relative_to(root)} references non-isolated asset {ref!r}',
                )
    if internal_refs == 0:
        raise CircuitBreakerFailure(
            'GATE_3_INTERNAL_SURFACE_LEAK',
            'No /internal/store-official/_next/static/ asset references found in internal HTML',
        )

    return {
        'public_files_scanned': scanned,
        'public_internal_leaks': 0,
        'internal_index_exists': True,
        'internal_static_asset_refs_verified': internal_refs,
    }


def _scan_seller_payload(label: str, text: str, *, is_html: bool) -> list[str]:
    issues: list[str] = []
    for rule_name, pattern in SELLER_FULL_FORBIDDEN_PATTERNS:
        match = pattern.search(text)
        if match:
            issues.append(f'{label} [{rule_name}]: {match.group(0)!r}')
    visible_target = strip_html_scripts_and_styles(text) if is_html else text
    for rule_name, pattern in SELLER_VISIBLE_FORBIDDEN_PATTERNS:
        match = pattern.search(visible_target)
        if match:
            issues.append(f'{label} [{rule_name}]: {match.group(0)!r}')
    return issues


def _audit_live_seller_apis() -> int:
    os.environ.setdefault('SAGE_ENV', 'test')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    with tempfile.TemporaryDirectory(prefix='store-v2-audit-db-') as tmp_dir:
        db_file = Path(tmp_dir) / 'audit.sqlite3'
        import django
        from django.conf import settings
        from django.core.management import call_command
        from django.test import Client

        if not django.apps.apps.ready:
            django.setup()
        orig_name = settings.DATABASES['default']['NAME']
        settings.DATABASES['default']['NAME'] = str(db_file)
        from django.db import connections
        connections['default'].close()
        try:
            call_command('migrate', verbosity=0, interactive=False)
            from backend.store_v2_m1_tests import SYNTHETIC_FIXTURE_PATH, seed_synthetic_store_v1
            fixture_payload = json.loads(Path(SYNTHETIC_FIXTURE_PATH).read_text(encoding='utf-8'))
            seeded = seed_synthetic_store_v1(fixture_payload)

            anon_client = Client()
            checked = 0
            violations: list[str] = []
            catalog_slugs: list[str] = []
            item_kinds: dict[str, str] = {}
            expected_total, page, total_pages = -1, 1, 1
            while page <= total_pages:
                ep = f'/api/store/v1/catalog?page_size=300&page={page}'
                resp = anon_client.get(ep, HTTP_HOST='127.0.0.1')
                if resp.status_code != 200:
                    raise CircuitBreakerFailure(
                        'GATE_4_D04_05_SELLER_CODE_LEAK',
                        f'Anonymous GET {ep} returned HTTP {resp.status_code}',
                    )
                violations.extend(_scan_seller_payload(f'anon:{ep}', resp.content.decode('utf-8', errors='replace'), is_html=False))
                checked += 1
                data = resp.json()
                if page == 1:
                    expected_total = int(data.get('summary_counts', {}).get('total', -1))
                    total_pages = max(1, int(data.get('pagination', {}).get('total_pages', 1)))
                for row in data.get('items', []):
                    slug = row['slug']
                    catalog_slugs.append(slug)
                    item_kinds[slug] = str(row.get('asset_kind') or '')
                page += 1
            if len(catalog_slugs) != expected_total or expected_total < 33:
                raise CircuitBreakerFailure(
                    'GATE_4_D04_05_SELLER_CODE_LEAK',
                    f'Catalog count mismatch: items={len(catalog_slugs)} total={expected_total}',
                )

            pinned_non_pack = {'review-topic-clustering', 'safety-distance-measure', 'proxy-nps-confidence'}
            non_skill_slugs = [s for s in catalog_slugs if item_kinds.get(s) != 'skill' or s in pinned_non_pack]
            skill_slugs = sorted(s for s in catalog_slugs if item_kinds.get(s) == 'skill' and s not in pinned_non_pack)
            mid_skills = skill_slugs[4:-4]
            mid_step = max(1, len(mid_skills) // 8)
            canary_set = set(skill_slugs[:4] + skill_slugs[-4:] + mid_skills[::mid_step][:8])
            if 'customer-review-evidence-audit' in item_kinds:
                canary_set.add('customer-review-evidence-audit')
            detail_slugs = list(dict.fromkeys(non_skill_slugs + sorted(canary_set)))

            endpoints = [
                '/api/store/v1/catalog?view=compact&page_size=24',
                '/api/store/v1/catalog/starter-packs',
                '/api/store/v1/catalog/starter-packs?lang=en',
                '/api/store/v1/catalog?lang=en&page_size=24',
                '/api/store/v1/catalog?perspective=architecture&page_size=24',
                '/api/store/v1/gaps/registry',
                '/api/store/v1/gaps/registry?lang=en',
                '/api/store/workflows',
                *[f'/api/store/v1/catalog/{slug}' for slug in detail_slugs],
            ]
            for endpoint in endpoints:
                resp = anon_client.get(endpoint, HTTP_HOST='127.0.0.1')
                if resp.status_code != 200:
                    raise CircuitBreakerFailure(
                        'GATE_4_D04_05_SELLER_CODE_LEAK',
                        f'Anonymous GET {endpoint} returned HTTP {resp.status_code}',
                    )
                raw = resp.content.decode('utf-8', errors='replace')
                violations.extend(_scan_seller_payload(f'anon:{endpoint}', raw, is_html=False))
                checked += 1

            # Ordinary authenticated non-staff seller user check (including forged ?perspective=architecture)
            seller = seeded['users']['syn_aurora_owner']
            authed_client = Client()
            authed_client.force_login(seller)
            for endpoint in (
                '/api/store/v1/catalog?page_size=24',
                '/api/store/v1/catalog?view=compact&page_size=24',
                '/api/store/v1/catalog?perspective=architecture&page_size=24',
                '/api/store/v1/catalog/starter-packs',
                '/api/store/v1/catalog/content-review',
                '/api/store/v1/gaps/registry',
            ):
                resp = authed_client.get(endpoint, HTTP_HOST='127.0.0.1')
                if resp.status_code != 200:
                    raise CircuitBreakerFailure(
                        'GATE_4_D04_05_SELLER_CODE_LEAK',
                        f'Ordinary seller GET {endpoint} returned HTTP {resp.status_code}',
                    )
                raw = resp.content.decode('utf-8', errors='replace')
                violations.extend(_scan_seller_payload(f'seller:{endpoint}', raw, is_html=False))
                checked += 1

            if violations:
                raise CircuitBreakerFailure(
                    'GATE_4_D04_05_SELLER_CODE_LEAK',
                    'Seller API response leaked internal R&D codes: ' + '; '.join(violations[:10]),
                )
            return checked
        finally:
            connections['default'].close()
            settings.DATABASES['default']['NAME'] = orig_name


def gate_4_seller_zero_jargon_and_typos(root: Path, *, run_live_api: bool = True) -> dict[str, int]:
    store_dir = root / 'dist' / 'store'
    artifacts = iter_files(store_dir, {'.html', '.txt', '.json'})
    if not artifacts:
        raise CircuitBreakerFailure(
            'GATE_4_D04_05_SELLER_CODE_LEAK',
            'No dist/store public artifacts found for Gate 4 scan.',
        )
    violations: list[str] = []
    for file_path in artifacts:
        content = file_path.read_text(encoding='utf-8', errors='replace')
        rel = str(file_path.relative_to(root))
        is_html = file_path.suffix.lower() in {'.html', '.txt'}
        violations.extend(_scan_seller_payload(rel, content, is_html=is_html))
    if violations:
        raise CircuitBreakerFailure(
            'GATE_4_D04_05_SELLER_CODE_LEAK',
            f'Public dist/store leaked R&D jargon or enterprise typo ({len(violations)}): '
            + '; '.join(violations[:10]),
        )
    api_endpoints_checked = _audit_live_seller_apis() if run_live_api else 0
    return {
        'd04_05_rules_enforced': len(D04_05_RULES),
        'public_artifacts_scanned': len(artifacts),
        'live_api_responses_checked': api_endpoints_checked,
        'jargon_or_typo_hits': 0,
    }


def _collect_emails_and_synthetic_flags(node: object, emails: list[str]) -> None:
    if isinstance(node, dict):
        email = node.get('email')
        if isinstance(email, str):
            emails.append(email)
        for val in node.values():
            _collect_emails_and_synthetic_flags(val, emails)
    elif isinstance(node, list):
        for item in node:
            _collect_emails_and_synthetic_flags(item, emails)


def gate_5_synthetic_fixtures_and_secrets(root: Path) -> dict[str, int | bool]:
    fixture_file = root / 'backend' / 'fixtures' / 'store_synthetic_v1.json'
    if not fixture_file.is_file():
        raise CircuitBreakerFailure(
            'GATE_5_SYNTHETIC_FIXTURE_TAINTED',
            'Missing backend/fixtures/store_synthetic_v1.json',
        )
    data = json.loads(fixture_file.read_text(encoding='utf-8'))
    tenants = data.get('tenants')
    instances = data.get('instances')
    if (
        data.get('synthetic') is not True
        or not isinstance(tenants, list)
        or len(tenants) != 2
        or not isinstance(instances, list)
        or len(instances) != 3
        or not all(isinstance(t, dict) and t.get('synthetic') is True for t in tenants)
        or not all(isinstance(i, dict) and i.get('synthetic') is True for i in instances)
    ):
        raise CircuitBreakerFailure(
            'GATE_5_SYNTHETIC_FIXTURE_TAINTED',
            'store_synthetic_v1.json failed synthetic=true / 2-tenants / 3-instances contract',
        )

    emails: list[str] = []
    _collect_emails_and_synthetic_flags(data, emails)
    bad_emails = [e for e in emails if not (e.endswith('.invalid') or e.endswith('.test'))]
    if bad_emails:
        raise CircuitBreakerFailure(
            'GATE_5_SYNTHETIC_FIXTURE_TAINTED',
            f'Non-synthetic email domains in fixture: {bad_emails}',
        )

    scan_targets = (
        root / 'backend' / 'fixtures',
        root / 'web-store' / 'src',
        root / 'web-store' / 'src-internal',
    )
    scanned = 0
    violations: list[str] = []
    for target in scan_targets:
        for file_path in iter_files(target, CODE_TEXT_EXTS):
            scanned += 1
            content = file_path.read_text(encoding='utf-8', errors='replace')
            rel = file_path.relative_to(root)
            for label, pattern in (
                ('REAL_ASIN', ASIN_RE),
                ('AWS_ACCESS_KEY', AWS_AKIA_RE),
                ('PRIVATE_KEY_HEADER', PRIV_KEY_Typed_RE),
            ):
                match = pattern.search(content)
                if match:
                    violations.append(f'{rel} [{label}]: {match.group(0)!r}')
            if PRIV_KEY_HEADER in content and not any('PRIVATE_KEY_HEADER' in v for v in violations):
                violations.append(f'{rel} [PRIVATE_KEY_HEADER]: {PRIV_KEY_HEADER!r}')

    if violations:
        raise CircuitBreakerFailure(
            'GATE_5_SYNTHETIC_FIXTURE_TAINTED',
            f'Tainted ASIN or credential material detected ({len(violations)}): '
            + '; '.join(violations[:10]),
        )
    return {
        'fixture_verified': True,
        'synthetic_tenants': len(tenants),
        'synthetic_instances': len(instances),
        'files_scanned': scanned,
        'real_asin_or_secret_hits': 0,
    }


def gate_6_seo_icp_and_kander_hygiene(root: Path, *, check_git: bool = True) -> dict[str, int | str]:
    store_htmls = iter_files(root / 'dist' / 'store', {'.html'})
    internal_htmls = iter_files(root / 'dist' / 'internal', {'.html'})
    legacy_bridge_htmls = sorted((root / 'pages').glob('store*.html'))
    dist_bridge_htmls = sorted((root / 'dist' / 'pages').glob('store*.html'))

    if len(store_htmls) < 52:
        raise CircuitBreakerFailure(
            'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
            f'Expected >= 52 dist/store HTML files, got {len(store_htmls)}',
        )
    if len(internal_htmls) < 1:
        raise CircuitBreakerFailure(
            'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
            'Expected >= 1 dist/internal HTML file',
        )
    if len(legacy_bridge_htmls) < 32 or len(dist_bridge_htmls) < 32:
        raise CircuitBreakerFailure(
            'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
            f'Expected 32 bilingual store*.html bridges in pages/ and dist/pages/, '
            f'got {len(legacy_bridge_htmls)} and {len(dist_bridge_htmls)}',
        )

    noindex_targets = store_htmls + internal_htmls + legacy_bridge_htmls + dist_bridge_htmls
    for html_path in noindex_targets:
        html = html_path.read_text(encoding='utf-8', errors='replace')
        if not ROBOTS_NOINDEX_RE.search(html):
            raise CircuitBreakerFailure(
                'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
                f'Missing noindex,nofollow meta tag in {html_path.relative_to(root)}',
            )

    public_icp_targets = store_htmls + legacy_bridge_htmls + dist_bridge_htmls
    for home_name in ('index.html', 'index-en.html'):
        if (root / 'dist' / home_name).is_file():
            public_icp_targets.append(root / 'dist' / home_name)

    for html_path in public_icp_targets:
        html = html_path.read_text(encoding='utf-8', errors='replace')
        if LEGAL_ENTITY not in html or ICP_LICENSE not in html:
            raise CircuitBreakerFailure(
                'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
                f'Missing legal entity or ICP filing in {html_path.relative_to(root)}',
            )

    for sitemap_rel in ('sitemap.xml', 'dist/sitemap.xml'):
        sitemap_path = root / sitemap_rel
        if not sitemap_path.is_file():
            raise CircuitBreakerFailure(
                'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
                f'Missing {sitemap_rel}',
            )
        sitemap_text = sitemap_path.read_text(encoding='utf-8', errors='replace').lower()
        if 'store' in sitemap_text or 'internal' in sitemap_text:
            raise CircuitBreakerFailure(
                'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
                f'{sitemap_rel} must contain zero /store or /internal entries',
            )

    # Kander <= 1000 physical line ceiling across refactor source files
    kander_candidates: list[Path] = []
    kander_candidates.extend(sorted((root / 'backend').glob('store_v2_*.py')))
    for extra_py in (
        root / 'backend' / 'store_internal_official.py',
        root / 'backend' / 'store_operating_scope.py',
        root / 'build.py',
        root / 'tests' / 'store-v2-contract-audit.py',
        root / 'tests' / 'store-infra-bridge-audit.py',
    ):
        if extra_py.is_file():
            kander_candidates.append(extra_py)
    if (root / 'tests' / 'store-v2-e2e.cjs').is_file():
        kander_candidates.append(root / 'tests' / 'store-v2-e2e.cjs')
    kander_candidates.extend(
        iter_files(root / 'web-store' / 'src', {'.ts', '.tsx', '.css', '.mjs'})
    )
    kander_candidates.extend(
        iter_files(root / 'web-store' / 'src-internal', {'.ts', '.tsx', '.css', '.mjs'})
    )
    kander_candidates.extend(
        iter_files(root / 'web-store' / 'scripts', {'.mjs', '.js'})
    )
    kander_candidates.extend(sorted((root / 'src' / 'pages').glob('store*.html')))

    max_lines = 0
    oversized: list[str] = []
    for candidate in kander_candidates:
        line_count = len(candidate.read_text(encoding='utf-8', errors='replace').splitlines())
        if line_count > max_lines:
            max_lines = line_count
        if line_count > KANDER_MAX_LINES:
            oversized.append(f'{candidate.relative_to(root)} ({line_count} lines)')
    if oversized:
        raise CircuitBreakerFailure(
            'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
            f'Files exceeded Kander {KANDER_MAX_LINES}-line limit: ' + ', '.join(oversized),
        )

    if check_git:
        diff_check = subprocess.run(
            ['git', 'diff', '--check'],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if diff_check.returncode != 0 or diff_check.stdout.strip():
            raise CircuitBreakerFailure(
                'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
                f'git diff --check failed: {diff_check.stdout.strip() or diff_check.stderr.strip()}',
            )

    return {
        'noindex_html_verified': len(noindex_targets),
        'public_icp_html_verified': len(public_icp_targets),
        'noindex_and_icp_coverage': '100%',
        'sitemap_store_hits': 0,
        'kander_files_checked': len(kander_candidates),
        'kander_max_lines_observed': max_lines,
    }


def _seed_minimal_tree(tmp_root: Path) -> None:
    (tmp_root / 'web-store' / 'src').mkdir(parents=True)
    (tmp_root / 'web-store' / 'src' / 'ok.css').write_text('.card{background:#ffffff}\n', encoding='utf-8')
    (tmp_root / 'backend' / 'fixtures').mkdir(parents=True)
    (tmp_root / 'backend' / 'fixtures' / 'store_synthetic_v1.json').write_text(
        (ROOT / 'backend' / 'fixtures' / 'store_synthetic_v1.json').read_text(encoding='utf-8'),
        encoding='utf-8',
    )
    (tmp_root / 'dist' / 'internal' / 'store-official').mkdir(parents=True)
    (tmp_root / 'dist' / 'internal' / 'store-official' / 'index.html').write_text(
        f'<!doctype html><html><head><meta name="robots" content="noindex, nofollow">'
        f'<script src="/internal/store-official/_next/static/chunks/app.js"></script></head>'
        f'<body><footer>{LEGAL_ENTITY} {ICP_LICENSE}</footer></body></html>',
        encoding='utf-8',
    )
    for idx in range(52):
        page_dir = tmp_root / 'dist' / 'store' / f'p{idx}'
        page_dir.mkdir(parents=True)
        (page_dir / 'index.html').write_text(
            f'<!doctype html><html><head><meta name="robots" content="noindex, nofollow"></head>'
            f'<body><main>Clean Seller View {idx}</main><footer>{LEGAL_ENTITY} {ICP_LICENSE}</footer></body></html>',
            encoding='utf-8',
        )
    for folder in (tmp_root / 'pages', tmp_root / 'dist' / 'pages'):
        folder.mkdir(parents=True)
        for idx in range(32):
            (folder / f'store-b{idx}.html').write_text(
                f'<!doctype html><html><head><meta name="robots" content="noindex,nofollow"></head>'
                f'<body><footer>{LEGAL_ENTITY} {ICP_LICENSE}</footer></body></html>',
                encoding='utf-8',
            )
    for sm in (tmp_root / 'sitemap.xml', tmp_root / 'dist' / 'sitemap.xml'):
        sm.write_text('<urlset><url><loc>https://sagegogo.com/</loc></url></urlset>', encoding='utf-8')


def run_self_test() -> int:
    cases: list[tuple[str, object]] = []

    def expect_code(expected_code: str, mutator) -> None:
        with tempfile.TemporaryDirectory(prefix='store-v2-breaker-selftest-') as raw:
            tmp = Path(raw)
            _seed_minimal_tree(tmp)
            runner = mutator(tmp)
            try:
                runner(tmp)
            except CircuitBreakerFailure as exc:
                if exc.code != expected_code:
                    raise AssertionError(f'Expected {expected_code}, got {exc.code}: {exc}') from exc
                cases.append((expected_code, 'caught'))
                return
            raise AssertionError(f'Self-test failed: {expected_code} was NOT raised')

    expect_code(
        'GATE_1_GRADIENT_FORBIDDEN',
        lambda t: (
            (t / 'web-store' / 'src' / 'bad.css').write_text('.x{background:linear-gradient(#fff,#000)}', encoding='utf-8'),
            gate_1_zero_gradients,
        )[1],
    )
    expect_code(
        'GATE_2_CLEAN_ROOM_VIOLATION',
        lambda t: (
            (t / 'backend' / 'bad.py').write_text(f'{CLEAN_ROOM_TOKEN_A}_LOADER = 1\n', encoding='utf-8'),
            gate_2_clean_room,
        )[1],
    )
    expect_code(
        'GATE_3_INTERNAL_SURFACE_LEAK',
        lambda t: (
            (t / 'dist' / 'store' / 'p0' / 'index.html').write_text('<div>BlueprintInspector</div>', encoding='utf-8'),
            gate_3_public_internal_isolation,
        )[1],
    )
    for leak_rel in ('dist/store/p0/index.html', 'pages/store-b0.html', 'sitemap.xml'):
        expect_code(
            'GATE_3_INTERNAL_SURFACE_LEAK',
            lambda t, rel=leak_rel: (
                (t / rel).write_text('<a href="/internal/app-crowdtest/">crowdtest</a>', encoding='utf-8'),
                gate_3_public_internal_isolation,
            )[1],
        )
    for probe_token in (
        'ST' + '-01',
        'D04' + '-05',
        'SCN' + '-NEW-02',
        'BVS' + '-02',
        'CVS' + '-04',
        'K0' + '-K8',
        'WP' + '-D08-10',
        'Operating' + 'Scope',
        'AGT' + '-006',
        'specialist' + '-seat-06',
        'MGT' + '-001',
        'DUTY' + '-AGT-004-01',
        'SKILL-AGT' + '-006-02',
        'P' + '-10',
        'UD' + '-29',
        'GAP' + '-07',
        ORIGIN_SV,
        ORIGIN_PAPER_1,
        f'{CLEAN_ROOM_TOKEN_B}-015 {ENTERPRISE_TYPO}',
        f'{ASIN_PREFIX}SYNTH009',
    ):
        expect_code(
            'GATE_4_D04_05_SELLER_CODE_LEAK',
            lambda t, tok=probe_token: (
                (t / 'dist' / 'store' / 'p0' / 'index.html').write_text(
                    f'<html><body>{tok}</body></html>',
                    encoding='utf-8',
                ),
                lambda r: gate_4_seller_zero_jargon_and_typos(r, run_live_api=False),
            )[1],
        )
    expect_code(
        'GATE_5_SYNTHETIC_FIXTURE_TAINTED',
        lambda t: (
            (t / 'web-store' / 'src' / 'tainted.ts').write_text(
                f'export const bad = "{ASIN_PREFIX}9X123456";\n',
                encoding='utf-8',
            ),
            gate_5_synthetic_fixtures_and_secrets,
        )[1],
    )
    expect_code(
        'GATE_6_SEO_OR_ICP_NONCOMPLIANT',
        lambda t: (
            (t / 'dist' / 'store' / 'p0' / 'index.html').write_text(
                '<!doctype html><html><head><meta name="robots" content="noindex, nofollow"></head><body>No ICP</body></html>',
                encoding='utf-8',
            ),
            lambda r: gate_6_seo_icp_and_kander_hygiene(r, check_git=False),
        )[1],
    )

    print(json.dumps({'self_test': 'PASSED', 'negative_cases_caught': len(cases), 'cases': dict(cases)}, indent=2))
    return 0


def main() -> int:
    if '--self-test' in sys.argv[1:]:
        return run_self_test()
    if sys.argv[1:]:
        print('Usage: store-v2-contract-audit.py [--self-test]', file=sys.stderr)
        return 2

    try:
        report = {
            'status': 'PASSED',
            'gate_1_zero_gradients': gate_1_zero_gradients(ROOT),
            'gate_2_clean_room': gate_2_clean_room(ROOT),
            'gate_3_public_internal_isolation': gate_3_public_internal_isolation(ROOT),
            'gate_4_d04_05_seller_zero_jargon': gate_4_seller_zero_jargon_and_typos(ROOT, run_live_api=True),
            'gate_5_d64_synthetic_fixtures': gate_5_synthetic_fixtures_and_secrets(ROOT),
            'gate_6_seo_icp_and_kander_lines': gate_6_seo_icp_and_kander_hygiene(ROOT, check_git=True),
        }
    except CircuitBreakerFailure as exc:
        print(json.dumps({'status': 'FAILED', 'error_code': exc.code, 'message': exc.detail}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
