#!/usr/bin/env python3
"""W1-06: Clean-Room, Workforce Seat Namespace & Trace-Meta Isolation Auditor for Sage-2.0.

Enforces:
  1. Zero clean-room red-source provenance leaks or real 10-char Amazon ASIN literals
     across production `backend/` and `web-store/src/` runtime code.
  2. `digital-employees/workforce.json` conforms strictly to Soul 3+50 seat constitution:
     3 management seats (`MGT-001..003`), 50 specialist seats (`AGT-001..050`),
     zero out-of-range `AGT-051+`, and `AGT-048` role aligned with `知识技能与工作流治理`.
  3. `backend/store_v2_registry.py` carries zero colliding `WP-D05-*` or `CVS-*` codes.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]

# Dynamically constructed tokens so this auditor itself triggers 0 false-positive hits.
_TOK_RED_A = 'B' + 'OS'
_TOK_RED_B = 'S' + 'RC'
_TOK_ASIN = 'B' + '0'

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('CLEANROOM_RED_SOURCE_A', re.compile(rf'(?i)(?:\b{_TOK_RED_A}\b|{_TOK_RED_A}_|_{_TOK_RED_A}\b)')),
    ('CLEANROOM_RED_SOURCE_B', re.compile(rf'(?i)\b{_TOK_RED_B}[-_]?(?:015|017)\b')),
    ('REAL_AMAZON_ASIN', re.compile(rf'\b{_TOK_ASIN}[A-Z0-9]{{8}}\b')),
)

SKIP_DIRS = {'__pycache__', 'node_modules', '.next', '.git', '.venv', 'migrations'}
SCAN_EXTS = {'.py', '.ts', '.tsx', '.js', '.mjs', '.cjs', '.json'}


def scan_production_sources(root: Path) -> list[str]:
    errors: list[str] = []
    scan_roots = (root / 'backend', root / 'web-store' / 'src')
    for base in scan_roots:
        if not base.is_dir():
            continue
        for fp in sorted(base.rglob('*')):
            if not fp.is_file() or fp.suffix.lower() not in SCAN_EXTS:
                continue
            if any(part in SKIP_DIRS for part in fp.parts):
                continue
            if fp.name.endswith('_tests.py') or fp.name.endswith('.test.ts') or fp.name.endswith('.spec.ts'):
                continue
            text = fp.read_text(encoding='utf-8', errors='ignore')
            rel = fp.relative_to(root).as_posix()
            for rule_name, rx in FORBIDDEN_PATTERNS:
                m = rx.search(text)
                if m:
                    errors.append(f'{rel}: forbidden clean-room token [{rule_name}] -> {m.group(0)!r}')
    return errors


def audit_workforce_json(root: Path) -> list[str]:
    errors: list[str] = []
    wf_path = root / 'digital-employees' / 'workforce.json'
    if not wf_path.is_file():
        return ['missing digital-employees/workforce.json']
    rows = json.loads(wf_path.read_text(encoding='utf-8'))
    ids = [str(r.get('id', '')) for r in rows]
    mgt_ids = sorted(i for i in ids if i.startswith('MGT-'))
    agt_ids = sorted(i for i in ids if i.startswith('AGT-'))

    expected_mgt = ['MGT-001', 'MGT-002', 'MGT-003']
    expected_agt = [f'AGT-{n:03d}' for n in range(1, 51)]
    if mgt_ids != expected_mgt:
        errors.append(f'workforce.json MGT seats drift: got {mgt_ids}, expected {expected_mgt}')
    if agt_ids != expected_agt:
        out_of_range = [i for i in agt_ids if i not in set(expected_agt)]
        missing = [i for i in expected_agt if i not in set(agt_ids)]
        errors.append(f'workforce.json AGT seats drift: out_of_range={out_of_range[:5]} missing={missing[:5]}')

    agt048 = next((r for r in rows if r.get('id') == 'AGT-048'), None)
    if not agt048 or agt048.get('job') != '知识技能与工作流治理':
        errors.append(f"workforce.json AGT-048 job mismatch: {agt048.get('job') if agt048 else None!r}")
    return errors


def audit_registry_namespace(root: Path) -> list[str]:
    errors: list[str] = []
    reg_path = root / 'backend' / 'store_v2_registry.py'
    text = reg_path.read_text(encoding='utf-8')
    if re.search(r"'(?:WP-D05-\d+|CVS-\d{2})'", text):
        errors.append('backend/store_v2_registry.py still contains colliding WP-D05-* or CVS-* codes')
    return errors


def main() -> int:
    errors = [
        *scan_production_sources(ROOT),
        *audit_workforce_json(ROOT),
        *audit_registry_namespace(ROOT),
    ]
    if errors:
        print(f'FAIL  clean-room-audit ({len(errors)} error(s)):', file=sys.stderr)
        for err in errors:
            print(f'      - {err}', file=sys.stderr)
        return 1
    print('PASS  clean-room-audit — 0 clean-room leaks · workforce 3 MGT + 50 AGT clean · registry WP-ST/SSL clean')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
