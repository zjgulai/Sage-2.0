#!/usr/bin/env python3
"""W1-06: Engine Interface Registry Auditor for Sage-2.0.

Verifies 100% of mountable `engine_interface_version` / `engineInterfaceVersion` values
across Django backend and Next.js `web-store` exist in Soul's canonical
`docs/contracts/registries/sage-compatibility-matrix-v1.json#engine_interface_registry`.
Explicit gap placeholders must match `^gap-[a-z0-9-]+-v\\d+$`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACTS_DIR = ROOT.parent / 'Sage-Native-soul' / 'docs' / 'contracts'
CONTRACTS_DIR = Path(os.environ.get('SAGE_CONTRACTS_DIR', DEFAULT_CONTRACTS_DIR))
MATRIX_PATH = CONTRACTS_DIR / 'registries' / 'sage-compatibility-matrix-v1.json'
REQUIRE_CONTRACTS = (
    os.environ.get('CI', '').lower() == 'true'
    or os.environ.get('SAGE_REQUIRE_CONTRACTS') == '1'
)

GAP_IFACE_RE = re.compile(r'^gap-[a-z0-9-]+-v\d+$')
TS_IFACE_RE = re.compile(r"""(?:engine_interface_version|engineInterfaceVersion)\s*:\s*['"]([^'"]+)['"]""")
PY_IFACE_RE = re.compile(r"""'engine_interface_version'\s*:\s*'([^']+)'""")
PY_VERSIONS_TUPLE_RE = re.compile(r"""versions=\('[^']+'\s*,\s*'[^']+'\s*,\s*'([^']+)'\)""")


def main() -> int:
    if not MATRIX_PATH.is_file():
        if REQUIRE_CONTRACTS:
            print(f'SOUL_CONTRACTS_REQUIRED_IN_CI: missing {MATRIX_PATH}', file=sys.stderr)
            return 1
        print(f'SKIP  engine-interface-registry-audit (Soul matrix not found at {MATRIX_PATH})')
        return 0

    matrix = json.loads(MATRIX_PATH.read_text(encoding='utf-8'))
    allowed = {row['interface_id'] for row in matrix.get('engine_interface_registry', [])}
    if not allowed:
        print('FAIL  engine-interface-registry-audit: Soul engine_interface_registry is empty', file=sys.stderr)
        return 1

    errors: list[str] = []
    checked = 0

    # 1. Backend Python files
    py_targets = (
        ROOT / 'backend' / 'store_v2_registry.py',
        ROOT / 'backend' / 'store_v2_governance.py',
    )
    for fp in py_targets:
        text = fp.read_text(encoding='utf-8')
        rel = fp.relative_to(ROOT).as_posix()
        for rx in (PY_IFACE_RE, PY_VERSIONS_TUPLE_RE):
            for m in rx.finditer(text):
                iface = m.group(1)
                checked += 1
                if iface not in allowed and not GAP_IFACE_RE.fullmatch(iface):
                    errors.append(f'{rel}: unregistered engine_interface_version {iface!r}')

    # 1b. Declarative skill pack manifests
    for meta_fp in sorted((ROOT / 'backend' / 'skill_packs').glob('*/meta.json')):
        meta = json.loads(meta_fp.read_text(encoding='utf-8'))
        rel = meta_fp.relative_to(ROOT).as_posix()
        iface = meta.get('engine_interface_version')
        checked += 1
        if not isinstance(iface, str) or (iface not in allowed and not GAP_IFACE_RE.fullmatch(iface)):
            errors.append(f'{rel}: unregistered engine_interface_version {iface!r}')
    # 1c. Declarative workflow pack manifests
    for meta_fp in sorted((ROOT / 'backend' / 'workflow_packs').glob('*/meta.json')):
        rel, iface = meta_fp.relative_to(ROOT).as_posix(), json.loads(meta_fp.read_text(encoding='utf-8')).get('engine_interface_version')
        checked += 1
        if not isinstance(iface, str) or (iface not in allowed and not GAP_IFACE_RE.fullmatch(iface)):
            errors.append(f'{rel}: unregistered engine_interface_version {iface!r}')

    # 2. Frontend web-store TS catalogs
    ts_targets = (
        ROOT / 'web-store' / 'src' / 'lib' / 'catalog-wave1.ts',
        ROOT / 'web-store' / 'src' / 'lib' / 'catalog-wave2.ts',
        ROOT / 'web-store' / 'src' / 'lib' / 'governance-data.ts',
    )
    for fp in ts_targets:
        text = fp.read_text(encoding='utf-8')
        rel = fp.relative_to(ROOT).as_posix()
        for m in TS_IFACE_RE.finditer(text):
            iface = m.group(1)
            checked += 1
            if iface not in allowed and not GAP_IFACE_RE.fullmatch(iface):
                errors.append(f'{rel}: unregistered engine_interface_version {iface!r}')

    if errors:
        print(f'FAIL  engine-interface-registry-audit ({len(errors)} error(s)):', file=sys.stderr)
        for err in errors:
            print(f'      - {err}', file=sys.stderr)
        return 1

    print(
        f'PASS  engine-interface-registry-audit — {checked} backend/web-store interface refs 100% aligned with Soul ({len(allowed)} canonical IDs)'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
