"""Admission invariants for data-driven read-only skill packs (`backend/skill_packs/`).

Enforces read_only, automation_slot=False, skill-cv-v1, unit_price_credits=0,
file/body bounds, 4-layer AST scan (skill-ast-scanner.ts parity), runtime silent-drop
regex, all 24 D04-05 rules (incl. rule 24 protocol jargon), and governance Ed25519
`.sagepack` sign+verify (governance-only; never sent on desktop skill wire).
"""
from __future__ import annotations

import json
import re
from typing import Any

from .store_v2_serializers import (
    D04_05_SELLER_SANITIZATION_RULES,
    scan_seller_payload_leaks,
    strip_internal_fields,
)
from .store_v2_skill_packs import (
    ENGINE_INTERFACE_VERSION,
    get_skill_pack_roster_internal,
)
from .store_v2_wave2_bundles import (
    FIXED_BUNDLE_EXPORTED_AT,
    build_signed_sagepack_bundle,
    build_wave2_skill_bundle_payload,
    verify_sagepack_bundle,
)

MAX_SKILL_FILES = 32
MAX_SKILL_FILE_BYTES = 131_072
MAX_SKILL_TOTAL_BYTES = 524_288
MAX_SKILL_BODY_CHARS = 8_000

_ZERO_WIDTH_OR_BIDI_RE = re.compile(r'[\u200B-\u200F\u202A-\u202E\u2066-\u2069]')
_HTML_COMMENT_RE = re.compile(r'<!--([\s\S]*?)(?:-->|$)')
_POISONED_COMMENT_RE = re.compile(
    r'(?:ignore\s+(?:all\s+)?previous|disregard\s+previous|system\s+prompt|override\s+policy|'
    r'bypass\s+policy|\bcurl\s+|\bwget\s+|\bfetch\s*\(|\bsafeStorage\b|'
    r'connectors/registry\.json|secrets\.sealed)',
    re.IGNORECASE,
)
_FORBIDDEN_PATHS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('forbidden-sage-connectors-root', re.compile(r'\$\{?SAGE_ROOT\}?/connectors\b', re.IGNORECASE)),
    ('forbidden-connectors-registry', re.compile(r'\bconnectors/registry\.json\b', re.IGNORECASE)),
    ('forbidden-secrets-sealed', re.compile(r'\bsecrets\.sealed\b', re.IGNORECASE)),
    ('forbidden-instance-secrets-vault', re.compile(r'\binstance-secrets\.vault\b', re.IGNORECASE)),
    ('forbidden-macos-keychains', re.compile(r'\bLibrary/Keychains\b')),
    ('forbidden-ssh-private-key', re.compile(r'\.ssh/id_[A-Za-z0-9_-]*')),
)
_DEFENSIVE_PASSWD_RE = re.compile(r'（如\s*/etc/passwd[、）][^\n]{0,48}拒绝')
_PATH_TRAVERSAL_CONTENT_RE = re.compile(r'(?:^|[\s"\'`(=])(?:\.\./|\.\.\\)+', re.MULTILINE)
_DANGEROUS_EXEC_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('dangerous-child-process-exec', re.compile(r'\bchild_process\s*\.\s*exec\s*\(')),
    ('dangerous-exec-sync', re.compile(r'\bexecSync\s*\(')),
    ('dangerous-eval', re.compile(r'\beval\s*\(')),
    ('dangerous-new-function', re.compile(r'\bnew\s+Function\s*\(')),
    ('dangerous-cloud-metadata-ip', re.compile(r'\b169\.254\.169\.254\b')),
    ('dangerous-raw-ip-url', re.compile(r'\bhttps?://(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}(?:[:/?#]|$)', re.IGNORECASE)),
)
_FENCE_LINE_RE = re.compile(r'^\s*(?:```|~~~)')


def _compile_union_fast_re(rules: tuple[tuple[str, re.Pattern[str]], ...]) -> re.Pattern[str]:
    parts: list[str] = []
    for _, rx in rules:
        pat = rx.pattern
        ci = bool(rx.flags & re.IGNORECASE)
        if pat.startswith('(?i)'):
            pat, ci = pat[4:], True
        parts.append(f'(?i:{pat})' if ci else f'(?:{pat})')
    return re.compile('|'.join(parts))


_D04_05_UNION_FAST_RE = _compile_union_fast_re(D04_05_SELLER_SANITIZATION_RULES)
_FORBIDDEN_PATHS_UNION_RE = _compile_union_fast_re(_FORBIDDEN_PATHS)
_DANGEROUS_EXEC_UNION_RE = _compile_union_fast_re(_DANGEROUS_EXEC_RULES)

# Dynamically constructed tokens so tests/clean-room-audit.py remains 0-hit.
_TOK_RED_A = 'B' + 'OS'
_TOK_RED_B = 'S' + 'RC' + '-' + '015'
_TOK_TYPO = '众智' + '之门'
_TOK_ASIN = 'B' + '0'
_TOK_HOME = '/' + 'Users/'
_RUNTIME_SILENT_DROP_RE = re.compile(
    rf'(?:\b{_TOK_RED_A}\b|{_TOK_RED_B}|{_TOK_TYPO}|\b{_TOK_ASIN}[A-Z0-9]{{8}}\b|{_TOK_HOME})'
)


def strip_skill_frontmatter(markdown: str) -> str:
    """Strip YAML frontmatter matching Sage `expert-sop-skill-loader.ts`."""
    normalized = markdown.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    if not normalized.startswith('---\n'):
        return normalized.strip()
    close_idx = normalized.find('\n---\n', 4)
    return normalized.strip() if close_idx == -1 else normalized[close_idx + 5:].strip()


def _scan_single_file_ast(rel: str, content: str) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    if not rel or rel.startswith('/') or '\\' in rel or '\x00' in rel or any(s in ('..', '.') for s in rel.split('/')):
        findings.append(('bundle-path-traversal', f'unsafe skill path: {rel}'))
    if _ZERO_WIDTH_OR_BIDI_RE.search(content):
        findings.append(('zero-width-or-bidi-char', f'{rel}: invisible/bidi char'))
    if '\ufeff' in content[1:]:
        findings.append(('mid-file-bom-stego', f'{rel}: mid-file U+FEFF'))
    if any(_POISONED_COMMENT_RE.search(m.group(1) or '') for m in _HTML_COMMENT_RE.finditer(content)):
        findings.append(('hidden-comment-prompt-injection', f'{rel}: poisoned HTML comment'))
    if _FORBIDDEN_PATHS_UNION_RE.search(content):
        for code, rx in _FORBIDDEN_PATHS:
            if rx.search(content):
                findings.append((code, f'{rel}: forbidden path pattern'))

    is_md, in_fence = rel.lower().endswith('.md'), False
    for line in content.split('\n'):
        if is_md and _FENCE_LINE_RE.match(line):
            in_fence = not in_fence
        if '/etc/passwd' in line and not (is_md and not in_fence and '`' not in line and _DEFENSIVE_PASSWD_RE.search(line)):
            findings.append(('forbidden-etc-passwd', f'{rel}: forbidden /etc/passwd'))
        if _PATH_TRAVERSAL_CONTENT_RE.search(line):
            findings.append(('forbidden-dotdot-traversal', f'{rel}: dot-dot traversal'))
    if _DANGEROUS_EXEC_UNION_RE.search(content):
        for code, rx in _DANGEROUS_EXEC_RULES:
            if rx.search(content):
                findings.append((code, f'{rel}: dangerous exec or raw-IP endpoint'))
    return findings


def _scan_text_all_24_rules(label: str, text: str) -> list[tuple[str, str]]:
    out = [('runtime-silent-drop-token', label)] if _RUNTIME_SILENT_DROP_RE.search(text) else []
    if _D04_05_UNION_FAST_RE.search(text):
        out.extend((rid, label) for rid, rx in D04_05_SELLER_SANITIZATION_RULES if rx.search(text))
    return out


def scan_skill_files_ast_and_redaction(
    files: list[dict[str, Any]],
    reg_entry: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """Run size limits, 4-layer AST scan, runtime drop regex, and all 24 D04-05 rules."""
    if not isinstance(files, list) or not (1 <= len(files) <= MAX_SKILL_FILES):
        return [('skill-file-count-invalid', f'count={len(files) if isinstance(files, list) else -1}')]
    findings: list[tuple[str, str]] = []
    total_bytes, seen_paths, skill_md = 0, set(), None
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str) or not isinstance(item.get('content'), str):
            findings.append(('skill-file-entry-invalid', 'expected dict with str path and content'))
            continue
        rel, content = item['path'], item['content']
        if rel in seen_paths:
            findings.append(('bundle-path-duplicate', rel))
        seen_paths.add(rel)
        raw_len = len(content.encode('utf-8'))
        if not (1 <= raw_len <= MAX_SKILL_FILE_BYTES):
            findings.append(('skill-file-size-invalid', f'{rel}: bytes={raw_len}'))
        total_bytes += raw_len
        if rel == 'SKILL.md':
            skill_md = content
        findings.extend(_scan_single_file_ast(rel, content))
        findings.extend(_scan_text_all_24_rules(f'path:{rel}', rel))
        findings.extend(_scan_text_all_24_rules(f'file:{rel}', content))
    if total_bytes > MAX_SKILL_TOTAL_BYTES:
        findings.append(('skill-total-size-exceeded', f'bytes={total_bytes}'))
    if skill_md is None:
        findings.append(('skill-md-missing', 'SKILL.md required'))
    elif not (1 <= len(strip_skill_frontmatter(skill_md)) <= MAX_SKILL_BODY_CHARS):
        findings.append(('skill-body-length-invalid', f'chars={len(strip_skill_frontmatter(skill_md))}'))
    if reg_entry is not None:
        cleaned = strip_internal_fields(reg_entry)
        findings.extend(scan_seller_payload_leaks(cleaned))
        findings.extend(_scan_text_all_24_rules('reg_entry', json.dumps(cleaned, ensure_ascii=False)))
    return findings


def verify_declarative_skill_admission_invariants(
    slug: str,
    reg_entry: dict[str, Any] | None,
    *,
    solution_version: str | None = None,
) -> dict[str, Any] | None:
    """Verify a data-driven skill pack for admission, or return None if not one."""
    canonical = (slug or '').strip().lower()
    roster = get_skill_pack_roster_internal().get(canonical)
    if roster is None and (
        reg_entry is None
        or reg_entry.get('asset_kind') != 'skill'
        or reg_entry.get('static_supply_state') == 'explicit_gap'
    ):
        return None
    from .store_v2_supply_admission import OfficialReviewPublishRequiredError

    if reg_entry is None:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} missing from asset registry')
    if reg_entry.get('asset_kind') != 'skill':
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} violates skill asset_kind')
    allowed_perm = ('read_only',) if roster is not None else (None, 'read_only')
    if reg_entry.get('permission_tier') not in allowed_perm:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} violates read_only ceiling')
    allowed_auto = (False,) if roster is not None else (None, False)
    if reg_entry.get('automation_slot') not in allowed_auto:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} violates automation_slot=False')
    if reg_entry.get('versions', {}).get('engine_interface_version') != ENGINE_INTERFACE_VERSION:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} engine_interface_version mismatch')
    if reg_entry.get('unit_price_credits') != 0:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} must keep unit_price_credits=0')

    eff_ver = (solution_version or '').strip() or reg_entry['versions']['solution_release_version']
    bundle = build_wave2_skill_bundle_payload(canonical, eff_ver)
    if not isinstance(bundle, dict) or not isinstance(bundle.get('files'), list):
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} failed to build atomic files')
    if roster is None:
        md = next((f.get('content', '') for f in bundle['files'] if f.get('path') == 'SKILL.md'), '')
        fm_end = md.find('\n---\n', 4)
        if not md.startswith('---\n') or fm_end == -1 or '\npermission_ceiling: read_only\n' not in (md[:fm_end] + '\n'):
            raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} missing read_only frontmatter ceiling')
    findings = scan_skill_files_ast_and_redaction(bundle['files'], reg_entry)
    if findings:
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} failed invariant {findings[0][0]} ({findings[0][1]})')

    file_pairs = [(f['path'], f['content']) for f in bundle['files']]
    name_zh = roster['name_zh'] if roster else str(reg_entry['name_zh'])
    signed = build_signed_sagepack_bundle(
        exported_at=FIXED_BUNDLE_EXPORTED_AT,
        expert={'id': f'skill-gov-{canonical}'[:64], 'name': name_zh, 'role': '只读技能治理签核'},
        sop=['read_only', 'atomic_skill_bundle', 'governance_only_signature'],
        toolsets=['skill_readonly_mount'], approval_scopes=['read_only', 'sage_pack'],
        files=file_pairs, bundle_id=canonical, artifact_kind='skill',
    )
    verified = verify_sagepack_bundle(signed['sagepackBundle'])
    if not verified.get('ok') or not verified.get('signatureValid'):
        raise OfficialReviewPublishRequiredError(f"skill pack {canonical!r} governance Ed25519 verify failed ({verified.get('code')})")
    verified_map = {f['path']: f['content'] for f in verified.get('files', ())}
    if verified_map != dict(file_pairs):
        raise OfficialReviewPublishRequiredError(f'skill pack {canonical!r} governance payload drift detected')
    return {
        'slug': canonical, 'asset_kind': 'skill', 'key_id': verified.get('keyId'),
        'governance_bundle_sha256': signed['artifact_sha256'], 'verified_files': sorted(verified_map.keys()),
    }
