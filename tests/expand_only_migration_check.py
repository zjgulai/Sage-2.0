#!/usr/bin/env python3
"""W1-06: Expand-Only Zero-Downtime Django Migration AST Auditor for Sage-2.0.

Enforces INV-11 (Expand-Only schema evolution) on all new migrations above the
shipped Wave 0/1 baseline cutoffs. Blocks destructive operations (`RemoveField`,
`DeleteModel`, `RenameField`, `RenameModel`, `RemoveConstraint`, or non-nullable
`AddField` without `default`) unless explicitly approved with:
  # CONTRACT-MIGRATION-APPROVED: D-NN
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

# Shipped historical migration cutoffs (frozen baseline as of R-Wave-1).
BASELINE_MAX_NUM: dict[str, int] = {
    'backend/migrations': 25,
    'backend/commerce/migrations': 35,
    'backend/desktop_governance/migrations': 2,
}

DESTRUCTIVE_OPS = frozenset({
    'RemoveField',
    'DeleteModel',
    'RenameField',
    'RenameModel',
    'RemoveConstraint',
})
APPROVAL_RE = re.compile(r'#\s*CONTRACT-MIGRATION-APPROVED:\s*D-\d+')
MIG_NUM_RE = re.compile(r'^(\d{4})_')


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return ''


def _is_non_nullable_addfield_without_default(node: ast.Call) -> bool:
    """Detect migrations.AddField(..., field=models.X(null=False)) without default."""
    field_call = None
    for kw in node.keywords:
        if kw.arg == 'field' and isinstance(kw.value, ast.Call):
            field_call = kw.value
            break
    if field_call is None:
        return False
    has_null_true = False
    has_default = False
    for kw in field_call.keywords:
        if kw.arg == 'null' and isinstance(kw.value, ast.Constant) and kw.value.value is True:
            has_null_true = True
        if kw.arg in ('default', 'auto_now', 'auto_now_add'):
            has_default = True
    return (not has_null_true) and (not has_default)


def inspect_migration_file(fp: Path) -> list[str]:
    source = fp.read_text(encoding='utf-8')
    if APPROVAL_RE.search(source):
        return []
    tree = ast.parse(source, filename=str(fp))
    violations: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        if name in DESTRUCTIVE_OPS:
            violations.append(f'{fp.name}:{node.lineno}: forbidden destructive migration op {name}')
        elif name == 'AddField' and _is_non_nullable_addfield_without_default(node):
            violations.append(
                f'{fp.name}:{node.lineno}: non-nullable AddField without default violates Expand-Only zero-downtime rule'
            )
    return violations


def run_audit(root: Path) -> tuple[list[str], int, int]:
    errors: list[str] = []
    scanned = 0
    gated_new = 0
    for rel_dir, max_baseline in BASELINE_MAX_NUM.items():
        mig_dir = root / rel_dir
        if not mig_dir.is_dir():
            continue
        for fp in sorted(mig_dir.glob('*.py')):
            m = MIG_NUM_RE.match(fp.name)
            if not m:
                continue
            scanned += 1
            num = int(m.group(1))
            if num <= max_baseline:
                continue
            gated_new += 1
            for err in inspect_migration_file(fp):
                errors.append(f'{rel_dir}/{err}')
    return errors, scanned, gated_new


def run_self_test() -> None:
    with tempfile.TemporaryDirectory(prefix='expand_only_probe_') as td:
        bad = Path(td) / '0026_drop_column_probe.py'
        bad.write_text(
            'from django.db import migrations\n'
            'class Migration(migrations.Migration):\n'
            '    operations = [migrations.RemoveField(model_name="x", name="y")]\n',
            encoding='utf-8',
        )
        hits = inspect_migration_file(bad)
        if not hits:
            raise AssertionError('self-test failed: RemoveField was NOT blocked!')
    print('PASS  [SELF-TEST] destructive RemoveField migration intercepted fail-closed')


def main() -> int:
    parser = argparse.ArgumentParser(description='Expand-Only Django Migration AST Auditor')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()

    errors, scanned, gated_new = run_audit(ROOT)
    if errors:
        print(f'FAIL  expand-only-migration-check ({len(errors)} error(s)):', file=sys.stderr)
        for err in errors:
            print(f'      - {err}', file=sys.stderr)
        return 1
    if args.self_test:
        run_self_test()
    print(f'PASS  expand-only-migration-check — {scanned} migrations indexed ({gated_new} post-baseline gated, 0 destructive ops)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
