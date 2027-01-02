"""Unified 48-pack sample registry, SHA-256 anti-forgery seal, and cached guest preview."""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from typing import Any

from django.utils.crypto import constant_time_compare

from .store_v2_workflow_packs import get_workflow_pack_spec, is_workflow_pack_slug
from .store_wf_calculators import compute_input_hash
from .wf_samples_part1 import SAMPLES_PART1
from .wf_samples_part2 import SAMPLES_PART2
from .wf_samples_part3 import SAMPLES_PART3
from .wf_samples_part4 import SAMPLES_PART4

SAMPLE_TRIAL_MARKER = '_sage_sample_trial'
ALL_WORKFLOW_SAMPLES: dict[str, tuple[dict[str, Any], dict[str, tuple[tuple[Any, ...], ...]]]] = {
    **SAMPLES_PART1,
    **SAMPLES_PART2,
    **SAMPLES_PART3,
    **SAMPLES_PART4,
}


def _json_cell(value: Any) -> Any:
    return format(value, 'f') if isinstance(value, Decimal) else value


def _slot_columns(spec: dict[str, Any]) -> dict[str, list[str]]:
    uploads = spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ()
    return {
        str(u['slot']): [str(c) for c in (u.get('required_columns') or ())]
        for u in uploads
        if isinstance(u, dict) and u.get('slot')
    }


def get_slot_typed_rows(slug: str, slot: str) -> tuple[list[str], list[list[Any]]]:
    """Return `(required_columns, typed_rows)` preserving native `int`/`Decimal` for `.xlsx`."""
    spec = get_workflow_pack_spec(slug)
    entry = ALL_WORKFLOW_SAMPLES.get(slug)
    if spec is None or entry is None:
        raise KeyError(f'WORKFLOW_SAMPLE_NOT_FOUND:{slug}')
    cols = _slot_columns(spec).get(slot)
    raw_rows = entry[1].get(slot)
    if cols is None or not raw_rows:
        raise KeyError(f'WORKFLOW_SLOT_SAMPLE_NOT_FOUND:{slug}:{slot}')
    typed_rows: list[list[Any]] = []
    for row in raw_rows:
        if len(row) != len(cols):
            raise ValueError(f'WORKFLOW_SAMPLE_WIDTH_MISMATCH:{slug}:{slot}:{len(row)}!={len(cols)}')
        typed_rows.append(list(row))
    return cols, typed_rows


def get_canonical_sample_inputs(slug: str) -> dict[str, Any]:
    """Return clean, JSON-serializable, schema-valid sample input dict (no marker)."""
    spec = get_workflow_pack_spec(slug)
    entry = ALL_WORKFLOW_SAMPLES.get(slug)
    if spec is None or entry is None:
        raise KeyError(f'WORKFLOW_SAMPLE_NOT_FOUND:{slug}')
    scalars, slot_tables = entry
    col_map = _slot_columns(spec)
    payload: dict[str, Any] = {k: _json_cell(v) for k, v in scalars.items()}
    for slot, cols in col_map.items():
        raw_rows = slot_tables.get(slot)
        if not raw_rows:
            continue
        rows = [
            {col: _json_cell(val) for col, val in zip(cols, row, strict=True)}
            for row in raw_rows
        ]
        payload[slot] = {'columns': list(cols), 'rows': rows}
    return payload


def build_sample_quote_input(slug: str) -> dict[str, Any]:
    """Build server-owned sample input sealed with internal `_sage_sample_trial=True`."""
    return {**get_canonical_sample_inputs(slug), SAMPLE_TRIAL_MARKER: True}


def strip_sample_meta(input_json: Any) -> dict[str, Any]:
    """Return shallow copy without internal sample marker before schema validation/compute."""
    if not isinstance(input_json, dict):
        return {}
    return {k: v for k, v in input_json.items() if k != SAMPLE_TRIAL_MARKER}


@lru_cache(maxsize=64)
def canonical_sample_sha256(slug: str) -> str:
    """Deterministic SHA-256 of the server-owned canonical sample payload for `slug`."""
    return compute_input_hash(get_canonical_sample_inputs(slug))


def is_verified_sample_input(slug: str, input_json: Any, file_ids: Any = ()) -> bool:
    """Triple-sealed check: no uploaded files + internal marker + constant-time SHA-256 match."""
    if not is_workflow_pack_slug(slug) or slug not in ALL_WORKFLOW_SAMPLES:
        return False
    if file_ids:
        return False
    if not isinstance(input_json, dict) or input_json.get(SAMPLE_TRIAL_MARKER) is not True:
        return False
    actual_hash = compute_input_hash(strip_sample_meta(input_json))
    return constant_time_compare(actual_hash, canonical_sample_sha256(slug))


@lru_cache(maxsize=64)
def get_cached_guest_preview(slug: str) -> dict[str, Any]:
    """Execute canonical sample in-memory once per slug and return 8-block `deliverable_view`."""
    from .store_v2_workflow_runner import execute_workflow_pack_payload

    spec = get_workflow_pack_spec(slug)
    if spec is None or slug not in ALL_WORKFLOW_SAMPLES:
        raise KeyError(f'WORKFLOW_SAMPLE_NOT_FOUND:{slug}')
    clean = get_canonical_sample_inputs(slug)
    try:
        out = execute_workflow_pack_payload(spec, clean, sample_trial=True)
    except TypeError:
        out = execute_workflow_pack_payload(spec, clean)
    return out['ui_blocks']
