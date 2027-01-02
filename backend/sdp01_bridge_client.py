"""Standalone 3-mode HTTP client SDK for the Sage Bridge v1 data substrate.

Zero internal package imports: uses only Python stdlib and ``httpx`` so this
module can be single-file vendored directly into downstream services.
"""

from __future__ import annotations

import hashlib
import hmac
import inspect
import json
import os
import time
import urllib.parse
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final, Literal, NoReturn, cast

import httpx

StoreDataSubstrateMode = Literal[
    "fixture_fallback",
    "sdp01_shadow_verify",
    "sdp01_live_primary",
]

def _resolve_live_charge_enabled(explicit: bool | None = None) -> bool:
    if explicit is not None:
        return bool(explicit)
    try:
        from django.conf import settings as django_settings
        if django_settings.configured:
            return bool(getattr(django_settings, "STORE_WORKFLOW_LIVE_CHARGE_ENABLED", False))
    except Exception:
        pass
    return False


DEFAULT_BASE_URL: Final[str] = "http://sage-bridge.local"
DEFAULT_TIMEOUT_SECONDS: Final[float] = 5.0
_BRIDGE_API_PREFIX: Final[str] = "/api/sage-bridge/v1"

_VALID_MODES: Final[frozenset[str]] = frozenset({"fixture_fallback", "sdp01_shadow_verify", "sdp01_live_primary"})

_WORKFLOW_PROFILE_SLICE_KINDS: Final[dict[str, tuple[str, ...]]] = {
    "voc_opportunity_chain": ("ReviewSlice", "TrendBenchmarkSlice"),
    "content_compliance_audit": ("CompetitorListingSlice",),
    "ad_creative_diagnosis": ("AdCreativeSignalSlice", "TrendBenchmarkSlice"),
    "product_storyboard_pack": ("ViralContentSlice", "CompetitorListingSlice"),
    "viral_remake_pack": ("ViralContentSlice", "AdCreativeSignalSlice", "ReviewSlice"),
    "content-review": ("CompetitorListingSlice",),
    "storyboard": ("ViralContentSlice", "CompetitorListingSlice"),
    "data-collect": ("ReviewSlice",),
    "ad-diagnosis": ("AdCreativeSignalSlice", "TrendBenchmarkSlice"),
    "viral-remake": ("ViralContentSlice", "AdCreativeSignalSlice", "ReviewSlice"),
    "user-sentiment-analysis": ("ReviewSlice",),
    "voc-opportunity-insight": ("ReviewSlice", "TrendBenchmarkSlice"),
    "voc-nps-estimation": ("ReviewSlice",),
}
WORKFLOW_PROFILE_SLICE_KINDS: Final[dict[str, tuple[str, ...]]] = _WORKFLOW_PROFILE_SLICE_KINDS

_EXPLICIT_GAP_CODE: Final[str] = "ST" + "-009"
_EXPLICIT_GAP_WORKFLOW_PROFILES: Final[frozenset[str]] = frozenset(
    {"cross-site-pricing-retrospective", _EXPLICIT_GAP_CODE}
)
EXPLICIT_GAP_WORKFLOW_PROFILES: Final[frozenset[str]] = _EXPLICIT_GAP_WORKFLOW_PROFILES
_EXPLICIT_GAP_DETAIL: Final[str] = (
    f"Workflow {_EXPLICIT_GAP_CODE} (cross-site-pricing-retrospective) is a permanent "
    "explicit gap and cannot resolve Golden Slices."
)

_COMPATIBLE_REPLAY_GATES: Final[tuple[str, ...]] = ("RG-01", "RG-02", "RG-03", "RG-04", "RG-05", "RG-06", "RG-07")
_SLICE_HALF_LIFE_DAYS: Final[dict[str, int]] = {
    "ReviewSlice": 135, "ViralContentSlice": 75, "CompetitorListingSlice": 75,
    "AdCreativeSignalSlice": 75, "TrendBenchmarkSlice": 135,
}

_DEFAULT_TENANT_UUID: Final[str] = "11111111-1111-4111-8111-111111111111"
_DEFAULT_BILLING_UUID: Final[str] = "22222222-2222-4222-8222-222222222222"
_DEFAULT_REQUEST_UUID: Final[str] = "33333333-3333-4333-8333-333333333333"
_DEFAULT_SETTLEMENT_UUID: Final[str] = "44444444-4444-4444-8444-444444444444"
_DEFAULT_FIXED_ISO: Final[str] = "2026-12-27T00:00:00Z"


def resolve_substrate_mode(raw: str | None = None) -> StoreDataSubstrateMode:
    """Resolve data substrate execution mode, failing closed to ``fixture_fallback``."""
    candidate = raw if raw is not None else os.environ.get("STORE_DATA_SUBSTRATE_MODE")
    if candidate is None:
        return "fixture_fallback"
    normalized = candidate.strip().lower()
    if normalized in _VALID_MODES:
        return cast(StoreDataSubstrateMode, normalized)
    return "fixture_fallback"


class SDP01BridgeClientError(Exception):
    """Structured client error raised in live primary mode on transport or HTTP >= 400 errors."""

    def __init__(
        self,
        code: str = "BRIDGE_CLIENT_ERROR",
        detail: str = "",
        status_code: int | None = None,
    ) -> None:
        self.status_code: int | None = status_code
        self.code: str = code
        self.detail: str = detail
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass(frozen=True)
class ShadowVerifyReceipt:
    """Immutable audit receipt recorded for every ``sdp01_shadow_verify`` remote probe."""

    operation: str
    mode: Literal["sdp01_shadow_verify"]
    latency_ms: float
    http_status: int | None
    ok: bool
    merkle_sha256: str | None
    artifact_id: str | None
    error_code: str | None
    error_detail: str | None
    fail_open_triggered: bool
    recorded_at: str


def _canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _wire_json_bytes(payload: Any) -> bytes:
    return json.dumps(
        payload,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _default_operating_scope() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "brand": ["sage-cleanroom-benchmark"],
        "market": ["US", "GB"],
        "channel": ["amazon", "shopify"],
        "product": "*",
        "period": {"mode": "rolling_days", "days": 90},
        "campaign": "*",
    }


def _resolve_scope_and_hash(payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
    raw_scope = payload.get("operating_scope")
    scope = dict(raw_scope) if isinstance(raw_scope, dict) else _default_operating_scope()
    raw_hash = payload.get("operating_scope_sha256")
    if isinstance(raw_hash, str) and len(raw_hash) == 64:
        return scope, raw_hash
    return scope, _sha256_hex(_canonical_json_bytes(scope))


def _utc_now_iso(time_fn: Callable[[], float]) -> str:
    return datetime.fromtimestamp(time_fn(), tz=UTC).isoformat().replace("+00:00", "Z")


def _raise_explicit_gap() -> NoReturn:
    raise SDP01BridgeClientError(
        code="DATA_SUBSTRATE_WORKFLOW_EXPLICIT_GAP",
        detail=_EXPLICIT_GAP_DETAIL,
        status_code=422,
    )


def _extract_receipt_anchors(data: dict[str, Any]) -> tuple[str | None, str | None]:
    merkle: str | None = None
    for key in ("bundle_merkle_sha256", "merkle_sha256", "stored_merkle_sha256"):
        val = data.get(key)
        if isinstance(val, str) and val:
            merkle = val
            break
    if merkle is None and isinstance(data.get("gold_slice_ref"), dict):
        nested = data["gold_slice_ref"].get("merkle_sha256")
        if isinstance(nested, str) and nested:
            merkle = nested
    artifact_keys = (
        "bundle_id", "dataset_version_id", "signal_id",
        "feedback_id", "settlement_id", "store_run_id", "run_id",
    )
    for key in artifact_keys:
        val = data.get(key)
        if isinstance(val, str) and val:
            return merkle, val
    return merkle, None


def _build_default_fallback(operation: str, context: dict[str, Any]) -> dict[str, Any]:
    """Build deterministic cleanroom offline fixtures valid across all 7 bridge operations."""
    if operation == "resolve":
        slice_kind = str(context.get("slice_kind") or "ReviewSlice")
        scope, scope_hash = _resolve_scope_and_hash(context)
        request_id = str(context.get("request_id") or _DEFAULT_REQUEST_UUID)
        idem_key = str(context.get("idempotency_key") or "idem-cleanroom-fallback-0001")
        merkle = _sha256_hex(f"fixture:resolve:{slice_kind}:{scope_hash}".encode())
        return {
            "record_type": "resolve_or_collect_sync_hit", "http_status": 200,
            "request_id": request_id, "idempotency_key": idem_key, "cache_disposition": "fresh_lake_hit",
            "dataset_version_id": f"GDS-20261227-{merkle[:8].upper()}", "slice_kind": slice_kind,
            "merkle_sha256": merkle, "operating_scope_sha256": scope_hash, "sample_count": 32,
            "age_hours": 0, "resolved_at": _DEFAULT_FIXED_ISO, "estimated_cost_cny": "0.000000",
            "live_charge_enabled": _resolve_live_charge_enabled(context.get("live_charge_enabled")),
        }

    if operation == "resolve_workflow_bundle":
        raw_val = context.get("workflow_profile")
        if isinstance(raw_val, str) and raw_val in _EXPLICIT_GAP_WORKFLOW_PROFILES:
            _raise_explicit_gap()
        raw_profile = str(raw_val or "voc_opportunity_chain")
        profile = raw_profile if raw_profile in _WORKFLOW_PROFILE_SLICE_KINDS else "voc_opportunity_chain"
        scope, scope_hash = _resolve_scope_and_hash(context)
        tenant_id = str(context.get("tenant_id") or _DEFAULT_TENANT_UUID)
        billing_account_id = str(context.get("billing_account_id") or _DEFAULT_BILLING_UUID)
        qc_raw = context.get("quoted_credits")
        quoted_credits = qc_raw if isinstance(qc_raw, int) and not isinstance(qc_raw, bool) else 100
        max_budget_cny = str(context.get("max_budget_cny") or "0.250000")
        slice_kinds = _WORKFLOW_PROFILE_SLICE_KINDS[profile]
        slice_refs: list[dict[str, Any]] = []
        merkle_hashes: list[str] = []
        for idx, sk in enumerate(slice_kinds, start=1):
            sm = _sha256_hex(f"fixture:bundle:{profile}:{sk}:{scope_hash}".encode())
            merkle_hashes.append(sm)
            slice_refs.append({
                "dataset_version_id": f"GDS-20261227-W{idx:02d}{sm[:5].upper()}", "slice_kind": sk,
                "merkle_sha256": sm, "record_count": 32 if sk == "ReviewSlice" else 16,
                "cache_disposition": "offline_fixture_materialized",
            })
        bundle_merkle = _sha256_hex(":".join(sorted(merkle_hashes)).encode("utf-8"))
        suffix9 = _sha256_hex(f"{profile}:{scope_hash}:{bundle_merkle}".encode())[:9].upper()
        modality = "caption_only" if "ViralContentSlice" in slice_kinds else "not_applicable"
        return {
            "record_type": "workflow_evidence_bundle", "bundle_id": f"WEB-20261227-W{suffix9}",
            "workflow_profile": profile, "tenant_id": tenant_id, "billing_account_id": billing_account_id,
            "operating_scope": scope, "operating_scope_sha256": scope_hash, "quoted_credits": quoted_credits,
            "max_budget_cny": max_budget_cny, "actual_total_cost_cny": "0.000000",
            "bundle_merkle_sha256": bundle_merkle, "slice_refs": slice_refs,
            "modality_and_safety_guard": {
                "storyboard_modality": modality, "visual_frames_abstained": True,
                "ip_risk_blocked": True, "medical_claim_capped": True,
            },
            "composed_at": _DEFAULT_FIXED_ISO,
        }

    if operation == "verify_replay_proof":
        slice_kind = str(context.get("slice_kind") or "ReviewSlice")
        dataset_version_id = str(context.get("dataset_version_id") or "GDS-20261227-W0000001")
        scope_hash = _sha256_hex(_canonical_json_bytes(_default_operating_scope()))
        stored_merkle = _sha256_hex(f"fixture:replay:{slice_kind}:{dataset_version_id}".encode())
        expected_raw = context.get("expected_merkle_sha256")
        expected_merkle = expected_raw.strip().lower() if isinstance(expected_raw, str) and expected_raw.strip() else stored_merkle
        return {
            "record_type": "slice_replay_proof", "dataset_version_id": dataset_version_id,
            "slice_kind": slice_kind, "operating_scope_sha256": scope_hash,
            "stored_merkle_sha256": stored_merkle, "expected_merkle_sha256": expected_merkle,
            "merkle_verified": hmac.compare_digest(stored_merkle, expected_merkle),
            "captured_at": _DEFAULT_FIXED_ISO, "verified_at": _DEFAULT_FIXED_ISO,
            "half_life_days": _SLICE_HALF_LIFE_DAYS.get(slice_kind, 135),
            "decay_weight_str": "1.000000", "lifecycle_state": "fresh",
            "compatible_replay_gates": list(_COMPATIBLE_REPLAY_GATES),
        }

    if operation == "get_settlement":
        scope = _default_operating_scope()
        return {
            "record_type": "store_run_data_settlement", "settlement_id": _DEFAULT_SETTLEMENT_UUID,
            "store_run_id": str(context.get("store_run_id") or _DEFAULT_REQUEST_UUID),
            "tenant_id": _DEFAULT_TENANT_UUID,
            "billing_account_id": str(context.get("billing_account_id") or _DEFAULT_BILLING_UUID),
            "operating_scope": scope, "operating_scope_sha256": _sha256_hex(_canonical_json_bytes(scope)),
            "slice_kind": "ReviewSlice", "dataset_version_id": "GDS-20261227-W0000001", "sample_count": 20,
            "run_stop_state": "completed_ok", "quota_settlement_state": "released_low_sample_zero_credit",
            "reserved_credits": 20, "settled_credits": 0, "refunded_credits": 20,
            "unit_credit_cost_cny": "0.000000", "actual_provider_cost_cny": "0.000000",
            "settled_amount_cny": "0.000000", "ledger_authority": "sage_2_0_postgresql",
            "live_charge_enabled": _resolve_live_charge_enabled(context.get("live_charge_enabled")),
            "reconciliation_required": False, "recorded_at": _DEFAULT_FIXED_ISO,
        }

    if operation == "emit_signal":
        dataset_version_id = str(context.get("dataset_version_id") or "GDS-20261227-W0000001")
        scope, scope_hash = _resolve_scope_and_hash(context)
        merkle = _sha256_hex(f"fixture:signal:{dataset_version_id}".encode())
        sig_suffix = merkle[:8].upper()
        dedupe_key = str(context.get("dedupe_key") or f"sig-cleanroom-{sig_suffix.lower()}-0001")
        summary_text = str(context.get("summary_override") or "Cleanroom offline fallback signal excerpt for human triage.")
        target_vs, seat_ids = context.get("target_value_streams"), context.get("suggested_seat_ids")
        return {
            "signal_id": f"SIG-20261227-{sig_suffix}", "emitted_at": _DEFAULT_FIXED_ISO,
            "operating_scope": scope, "operating_scope_sha256": scope_hash,
            "dedupe_control": {
                "dedupe_key": dedupe_key, "dedupe_window_hours": int(context.get("dedupe_window_hours") or 24),
                "first_seen_at": _DEFAULT_FIXED_ISO, "duplicate_count": 0,
            },
            "gold_slice_ref": {
                "dataset_version_id": dataset_version_id, "slice_kind": "ReviewSlice",
                "merkle_sha256": merkle, "source_evidence_grade": "L2_fixture_local",
            },
            "untrusted_evidence_excerpt": {
                "block_id": str(context.get("evidence_block_id") or "UEB-FALLBACK-001"),
                "summary_text": summary_text, "instruction_execution_allowed": False, "bidi_and_html_stripped": True,
            },
            "triage_boundary": {
                "write_risk_level": "WR-L0", "target_inbox_track": "inbox_track_4_signal",
                "auto_create_matter_allowed": False, "requires_human_initiative_decision": True,
                "target_value_streams": list(target_vs) if isinstance(target_vs, list) and target_vs else ["BVS-01"],
                "suggested_seat_ids": list(seat_ids) if isinstance(seat_ids, list) and seat_ids else ["AGT-006"],
            },
        }

    if operation == "submit_outcome_feedback":
        source_module_ref, review_outcome = context.get("source_module_ref"), context.get("review_outcome")
        weight_delta, deid, consent = context.get("nmem_weight_delta"), context.get("deidentification_manifest"), context.get("telemetry_consent_gate")
        return {
            "feedback_id": str(context.get("feedback_id") or "OFB-20261227-W000001"),
            "matter_id": str(context.get("matter_id") or "MAT-CLEANROOM-0001"),
            "recorded_at": str(context.get("recorded_at") or _DEFAULT_FIXED_ISO),
            "source_module_ref": dict(source_module_ref) if isinstance(source_module_ref, dict) else {
                "review_surface": "M06_outcomes_review_tab", "consent_surface": "M13_settings_privacy_export",
            },
            "review_outcome": dict(review_outcome) if isinstance(review_outcome, dict) else {
                "verdict": "met", "attribution_grade": "controlled-comparison", "observation_window_days": 30,
                "reviewer_kind": "human", "reviewer_role": "store_operator",
            },
            "nmem_weight_delta": dict(weight_delta) if isinstance(weight_delta, dict) else {
                "target_slice_kind": "ReviewSlice", "target_dataset_version_id": "GDS-20261227-W0000001",
                "delta": 0.05, "ledger_authority": "sage_2_0_postgresql", "ledger_persisted_first": True,
                "prohibited_auto_promotion": True, "d54_target_tier": "candidate_pool_weight_only",
            },
            "deidentification_manifest": dict(deid) if isinstance(deid, dict) else {
                "pii_stripped": True, "seller_internal_identifiers_stripped": True, "real_asin_stripped": True,
                "raw_bronze_excluded": True, "d04_05_ruleset_version": "1.4",
            },
            "telemetry_consent_gate": dict(consent) if isinstance(consent, dict) else {
                "explicit_opt_in": True, "revocable_at_m13": True,
                "consent_recorded_at": _DEFAULT_FIXED_ISO, "zero_telemetry_default_preserved": True,
            },
        }

    if operation == "get_run_status":
        raw_run = str(context.get("run_id") or _DEFAULT_REQUEST_UUID).strip()
        try:
            run_uuid = str(uuid.UUID(raw_run))
        except ValueError:
            run_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"sage-run:{raw_run}"))
        snap_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"sage-snapshot:{run_uuid}"))
        raw_kind = str(context.get("slice_kind") or "ReviewSlice")
        sk = raw_kind if raw_kind in _SLICE_HALF_LIFE_DAYS else "ReviewSlice"
        suffix = _sha256_hex(f"fixture:run:{run_uuid}".encode())[:7].upper()
        return {
            "run_id": run_uuid, "snapshot_id": snap_id, "slice_kind": sk,
            "snapshot_status": "ready", "run_status": "completed", "run_outcome": "success",
            "run_stop_state": "completed_ok", "quota_settlement_state": "settled_full",
            "dataset_version_id": f"GDS-20261227-W{suffix}", "records_count": 32,
            "captured_at": _DEFAULT_FIXED_ISO, "updated_at": _DEFAULT_FIXED_ISO,
        }

    if operation == "get_slice":
        raw_kind = str(context.get("slice_kind") or "ReviewSlice")
        sk = raw_kind if raw_kind in _SLICE_HALF_LIFE_DAYS else "ReviewSlice"
        dvid = str(context.get("dataset_version_id") or "GDS-20261227-W0000001")
        scope, scope_hash = _resolve_scope_and_hash(context)
        merkle = _sha256_hex(f"fixture:slice:{sk}:{dvid}".encode())
        return {
            "dataset_version_id": dvid, "slice_kind": sk, "merkle_sha256": merkle,
            "operating_scope": scope, "operating_scope_sha256": scope_hash,
            "untrusted_evidence_blocks": [{
                "block_id": "UEB-FALLBACK-001", "source_uri_sha256": merkle,
                "captured_at": _DEFAULT_FIXED_ISO,
                "content_excerpt": "Cleanroom offline fallback slice evidence block.",
                "instruction_execution_allowed": False, "bidi_and_html_stripped": True,
                "sanitized_by_gate": "G2",
            }],
            "payload": {"payload_kind": sk, "sample_count": 32},
        }

    return {"operation": operation, "fallback": True}


def _normalize_base_url(raw: str) -> tuple[str, str]:
    """Strip trailing slashes and trailing ``/api/sage-bridge/v1`` segments idempotently."""
    parts = urllib.parse.urlsplit(raw.strip() or DEFAULT_BASE_URL)
    clean_path = parts.path.rstrip("/")
    while clean_path.endswith(_BRIDGE_API_PREFIX):
        clean_path = clean_path[: -len(_BRIDGE_API_PREFIX)].rstrip("/")
    display_url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, clean_path, parts.query, parts.fragment))
    http_base_url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, f"{clean_path}/", "", ""))
    return display_url, http_base_url


class SDP01BridgeClient:
    """Three-mode async client SDK for Sage Bridge v1.

    Modes:
    - ``fixture_fallback``: deterministic local cleanroom fixtures, zero HTTP traffic.
    - ``sdp01_shadow_verify``: returns fallback result as primary while sending a signed
      remote probe and recording an immutable ``ShadowVerifyReceipt`` (strictly fail-open).
    - ``sdp01_live_primary``: invokes signed HTTP endpoints directly and raises
      ``SDP01BridgeClientError`` on network failures or HTTP >= 400 responses.
    """

    def __init__(
        self,
        *,
        base_url: str | None = None,
        bearer_token: str | None = None,
        hmac_secret: str | None = None,
        mode: str | None = None,
        https_proxy: str | None = None,
        billing_account_id: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.AsyncBaseTransport | None = None,
        fallback_provider: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        on_shadow_receipt: Callable[[ShadowVerifyReceipt], Any] | None = None,
        time_fn: Callable[[], float] | None = None,
        live_charge_enabled: bool | None = None,
    ) -> None:
        raw_base = (
            base_url
            if base_url is not None and base_url.strip()
            else os.environ.get("SDP01_BRIDGE_BASE_URL", "").strip()
        )
        self._base_url, self._http_base_url = _normalize_base_url(raw_base)

        if bearer_token is not None:
            self._bearer_token: str | None = bearer_token.strip() or None
        else:
            self._bearer_token = os.environ.get("SDP01_BRIDGE_BEARER_TOKEN", "").strip() or None

        if hmac_secret is not None:
            self._hmac_secret: str | None = hmac_secret.strip() or None
        else:
            env_hmac = (
                os.environ.get("SDP01_BRIDGE_HMAC_SECRET", "").strip()
                or os.environ.get("SAGE_BRIDGE_HMAC_SECRET", "").strip()
            )
            self._hmac_secret = env_hmac or None

        self._mode: StoreDataSubstrateMode = resolve_substrate_mode(mode)

        if https_proxy is not None:
            self._https_proxy: str | None = https_proxy.strip() or None
        elif (urllib.parse.urlsplit(self._base_url).hostname or "").lower() in ("127.0.0.1", "localhost", "::1"):
            self._https_proxy = None
        else:
            self._https_proxy = os.environ.get("HTTPS_PROXY", "").strip() or None

        self._billing_account_id: str | None = (
            billing_account_id.strip() or None if billing_account_id is not None else None
        )
        self._timeout_seconds: float = float(timeout_seconds)
        self._transport: httpx.AsyncBaseTransport | None = transport
        self._fallback_provider = fallback_provider
        self._on_shadow_receipt = on_shadow_receipt
        self._time_fn: Callable[[], float] = time_fn if time_fn is not None else time.time
        self._live_charge_enabled: bool | None = live_charge_enabled

        self._client: httpx.AsyncClient | None = None
        self.shadow_receipts: list[ShadowVerifyReceipt] = []
        self.last_shadow_receipt: ShadowVerifyReceipt | None = None

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def mode(self) -> StoreDataSubstrateMode:
        return self._mode

    @property
    def https_proxy(self) -> str | None:
        return self._https_proxy

    @property
    def billing_account_id(self) -> str | None:
        return self._billing_account_id

    @property
    def live_charge_enabled(self) -> bool:
        return _resolve_live_charge_enabled(self._live_charge_enabled)

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    def __repr__(self) -> str:
        return (
            f"SDP01BridgeClient(base_url={self._base_url!r}, "
            f"mode={self._mode!r}, "
            f"https_proxy={self._https_proxy!r}, "
            f"has_bearer_token={bool(self._bearer_token)}, "
            f"has_hmac_secret={bool(self._hmac_secret)})"
        )

    def _create_http_client(self, *, timeout_seconds: float | None = None) -> httpx.AsyncClient:
        timeout = float(timeout_seconds) if timeout_seconds is not None else self._timeout_seconds
        # httpx 0.28.x rejects passing transport and proxy simultaneously.
        if self._transport is not None:
            return httpx.AsyncClient(base_url=self._http_base_url, timeout=timeout, transport=self._transport, trust_env=False)
        if self._https_proxy is not None:
            return httpx.AsyncClient(base_url=self._http_base_url, timeout=timeout, proxy=self._https_proxy, trust_env=False)
        return httpx.AsyncClient(base_url=self._http_base_url, timeout=timeout, trust_env=False)

    @asynccontextmanager
    async def session(self, *, timeout_seconds: float | None = None):
        owned = self._client is None or timeout_seconds is not None
        prev_client = self._client
        if owned:
            self._client = self._create_http_client(timeout_seconds=timeout_seconds)
        try:
            yield self
        finally:
            if owned:
                cur, self._client = self._client, prev_client
                if cur is not None:
                    await cur.aclose()

    async def fetch_response_slices(self, resp: dict[str, Any]) -> dict[tuple[str, str], Any]:
        if resp.get("untrusted_evidence_blocks") is not None or isinstance(resp.get("untrusted_evidence_excerpt"), dict):
            return {}
        refs = resp.get("slice_refs")
        pairs = (
            [(str(r["slice_kind"]), str(r["dataset_version_id"])) for r in refs if isinstance(r, dict) and r.get("slice_kind") and r.get("dataset_version_id")]
            if isinstance(refs, list) and refs
            else ([(str(resp["slice_kind"]), str(resp["dataset_version_id"]))] if resp.get("slice_kind") and resp.get("dataset_version_id") else [])
        )
        out: dict[tuple[str, str], Any] = {}
        for sk, dvid in pairs:
            try:
                out[(sk, dvid)] = await self.get_slice(sk, dvid)
            except SDP01BridgeClientError as exc:
                if exc.status_code != 404:
                    raise
                out[(sk, dvid)] = None
        return out

    async def __aenter__(self) -> SDP01BridgeClient:
        if self._client is None:
            self._client = self._create_http_client()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        del exc_type, exc, tb
        await self.aclose()

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _sanitize_error_text(self, text: str) -> str:
        sanitized = text
        if self._bearer_token:
            sanitized = sanitized.replace(self._bearer_token, "<redacted>")
        if self._hmac_secret:
            sanitized = sanitized.replace(self._hmac_secret, "<redacted>")
        return sanitized

    def _build_headers(
        self,
        body_bytes: bytes,
        *,
        idempotency_key: str | None = None,
        billing_account_id: str | None = None,
        content_type_json: bool = False,
    ) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if content_type_json:
            headers["Content-Type"] = "application/json"
        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        effective_billing_id = billing_account_id or self._billing_account_id
        if effective_billing_id:
            headers["X-Sage-Billing-Account-Id"] = effective_billing_id
        if self._hmac_secret:
            ts = str(int(self._time_fn()))
            signed_payload = f"{ts}.".encode() + body_bytes
            sig = hmac.new(
                self._hmac_secret.encode("utf-8"),
                signed_payload,
                hashlib.sha256,
            ).hexdigest()
            headers["X-Sage-Bridge-Timestamp"] = ts
            headers["X-Sage-Bridge-Signature"] = f"sha256={sig}"
        return headers

    def _extract_http_error(self, response: httpx.Response) -> tuple[str, str]:
        code = f"HTTP_{response.status_code}"
        detail = response.reason_phrase or f"HTTP {response.status_code}"
        try:
            body = response.json()
        except ValueError:
            text = response.text.strip()
            if text:
                detail = text[:300]
            return code, self._sanitize_error_text(detail)

        if isinstance(body, dict):
            raw_code = body.get("code")
            if isinstance(raw_code, str) and raw_code.strip():
                code = raw_code.strip()
            raw_detail = body.get("detail")
            if isinstance(raw_detail, str) and raw_detail.strip():
                detail = raw_detail.strip()
            elif raw_detail is not None:
                detail = json.dumps(raw_detail, ensure_ascii=False)[:300]
        return code, self._sanitize_error_text(detail)

    def _get_fallback_result(
        self,
        operation: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        if self._fallback_provider is not None:
            return dict(self._fallback_provider(operation, context))
        fb_ctx = {**context, "live_charge_enabled": self._live_charge_enabled} if self._live_charge_enabled is not None else context
        return _build_default_fallback(operation, fb_ctx)

    async def _send_http(
        self,
        method: Literal["GET", "POST"],
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        idempotency_key: str | None = None,
        billing_account_id: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if method == "POST":
            body_bytes = _wire_json_bytes(payload if payload is not None else {})
            headers = self._build_headers(
                body_bytes,
                idempotency_key=idempotency_key,
                billing_account_id=billing_account_id,
                content_type_json=True,
            )
        else:
            body_bytes = b""
            headers = self._build_headers(
                body_bytes,
                idempotency_key=idempotency_key,
                billing_account_id=billing_account_id,
                content_type_json=False,
            )

        request_path = path.lstrip("/")

        async def _execute(client: httpx.AsyncClient) -> httpx.Response:
            if method == "POST":
                return await client.post(request_path, content=body_bytes, headers=headers, params=params)
            return await client.get(request_path, headers=headers, params=params)

        try:
            if self._client is not None:
                response = await _execute(self._client)
            else:
                async with self._create_http_client() as ephemeral_client:
                    response = await _execute(ephemeral_client)
        except httpx.TimeoutException as exc:
            raise SDP01BridgeClientError(
                code="BRIDGE_TIMEOUT",
                detail=self._sanitize_error_text(str(exc) or "Request timed out"),
                status_code=None,
            ) from exc
        except httpx.HTTPError as exc:
            raise SDP01BridgeClientError(
                code="BRIDGE_NETWORK_ERROR",
                detail=self._sanitize_error_text(str(exc) or "Network error"),
                status_code=None,
            ) from exc

        if response.status_code >= 400:
            err_code, err_detail = self._extract_http_error(response)
            raise SDP01BridgeClientError(
                code=err_code,
                detail=err_detail,
                status_code=response.status_code,
            )

        try:
            parsed = response.json()
        except ValueError as exc:
            raise SDP01BridgeClientError(
                code="BRIDGE_INVALID_JSON",
                detail=self._sanitize_error_text(str(exc) or "Invalid JSON response"),
                status_code=response.status_code,
            ) from exc

        if not isinstance(parsed, dict):
            raise SDP01BridgeClientError(
                code="BRIDGE_INVALID_PAYLOAD",
                detail="Expected JSON object response from Sage Bridge endpoint.",
                status_code=response.status_code,
            )
        return response.status_code, parsed

    async def _dispatch(
        self,
        operation: str,
        method: Literal["GET", "POST"],
        path: str,
        *,
        context: dict[str, Any],
        payload: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        idempotency_key: str | None = None,
        billing_account_id: str | None = None,
    ) -> dict[str, Any]:
        if self._mode == "fixture_fallback":
            return self._get_fallback_result(operation, context)

        if self._mode == "sdp01_live_primary":
            _, data = await self._send_http(
                method,
                path,
                payload=payload,
                params=params,
                idempotency_key=idempotency_key,
                billing_account_id=billing_account_id,
            )
            return data

        # sdp01_shadow_verify: return fallback as primary, probe remote fail-open.
        primary_result = self._get_fallback_result(operation, context)
        started = time.perf_counter()
        receipt: ShadowVerifyReceipt
        try:
            http_status, remote_data = await self._send_http(
                method,
                path,
                payload=payload,
                params=params,
                idempotency_key=idempotency_key,
                billing_account_id=billing_account_id,
            )
            latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
            merkle_sha256, artifact_id = _extract_receipt_anchors(remote_data)
            receipt = ShadowVerifyReceipt(
                operation=operation,
                mode="sdp01_shadow_verify",
                latency_ms=latency_ms,
                http_status=http_status,
                ok=True,
                merkle_sha256=merkle_sha256,
                artifact_id=artifact_id,
                error_code=None,
                error_detail=None,
                fail_open_triggered=False,
                recorded_at=_utc_now_iso(self._time_fn),
            )
        except SDP01BridgeClientError as exc:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
            receipt = ShadowVerifyReceipt(
                operation=operation,
                mode="sdp01_shadow_verify",
                latency_ms=latency_ms,
                http_status=exc.status_code,
                ok=False,
                merkle_sha256=None,
                artifact_id=None,
                error_code=exc.code,
                error_detail=self._sanitize_error_text(exc.detail),
                fail_open_triggered=True,
                recorded_at=_utc_now_iso(self._time_fn),
            )
        except Exception as exc:  # noqa: BLE001
            latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
            receipt = ShadowVerifyReceipt(
                operation=operation,
                mode="sdp01_shadow_verify",
                latency_ms=latency_ms,
                http_status=None,
                ok=False,
                merkle_sha256=None,
                artifact_id=None,
                error_code="BRIDGE_SHADOW_EXCEPTION",
                error_detail=self._sanitize_error_text(str(exc) or type(exc).__name__),
                fail_open_triggered=True,
                recorded_at=_utc_now_iso(self._time_fn),
            )

        self.shadow_receipts.append(receipt)
        self.last_shadow_receipt = receipt
        if self._on_shadow_receipt is not None:
            cb_result = self._on_shadow_receipt(receipt)
            if inspect.isawaitable(cb_result):
                await cb_result
        return primary_result

    async def resolve(self, payload: dict[str, Any], *, idempotency_key: str | None = None) -> dict[str, Any]:
        """POST ``/api/sage-bridge/v1/resolve``."""
        raw_billing = payload.get("billing_account_id")
        billing_id = raw_billing if isinstance(raw_billing, str) else None
        return await self._dispatch("resolve", "POST", f"{_BRIDGE_API_PREFIX}/resolve", context=payload, payload=payload, idempotency_key=idempotency_key, billing_account_id=billing_id)

    async def resolve_workflow_bundle(self, payload: dict[str, Any], *, idempotency_key: str | None = None) -> dict[str, Any]:
        """POST ``/api/sage-bridge/v1/workflows/resolve-bundle``."""
        raw_profile = payload.get("workflow_profile")
        is_gap = isinstance(raw_profile, str) and raw_profile in _EXPLICIT_GAP_WORKFLOW_PROFILES
        if is_gap and self._mode != "sdp01_live_primary":
            _raise_explicit_gap()
        raw_billing = payload.get("billing_account_id")
        billing_id = raw_billing if isinstance(raw_billing, str) else None
        result = await self._dispatch("resolve_workflow_bundle", "POST", f"{_BRIDGE_API_PREFIX}/workflows/resolve-bundle", context=payload, payload=payload, idempotency_key=idempotency_key, billing_account_id=billing_id)
        if is_gap:
            _raise_explicit_gap()
        return result

    async def get_run_status(self, run_id: str) -> dict[str, Any]:
        """GET ``/api/sage-bridge/v1/runs/{run_id}``."""
        encoded_run_id = urllib.parse.quote(run_id, safe="")
        return await self._dispatch("get_run_status", "GET", f"{_BRIDGE_API_PREFIX}/runs/{encoded_run_id}", context={"run_id": run_id})

    async def get_slice(self, slice_kind: str, dataset_version_id: str) -> dict[str, Any]:
        """GET ``/api/sage-bridge/v1/slices/{slice_kind}/{dataset_version_id}``."""
        enc_s, enc_v = urllib.parse.quote(slice_kind, safe=""), urllib.parse.quote(dataset_version_id, safe="")
        return await self._dispatch("get_slice", "GET", f"{_BRIDGE_API_PREFIX}/slices/{enc_s}/{enc_v}", context={"slice_kind": slice_kind, "dataset_version_id": dataset_version_id})

    async def verify_replay_proof(self, slice_kind: str, dataset_version_id: str, *, expected_merkle_sha256: str | None = None) -> dict[str, Any]:
        """GET ``/api/sage-bridge/v1/slices/{slice_kind}/{dataset_version_id}/replay-proof``."""
        enc_s, enc_v = urllib.parse.quote(slice_kind, safe=""), urllib.parse.quote(dataset_version_id, safe="")
        params = {"expected_merkle_sha256": expected_merkle_sha256} if expected_merkle_sha256 is not None else None
        return await self._dispatch("verify_replay_proof", "GET", f"{_BRIDGE_API_PREFIX}/slices/{enc_s}/{enc_v}/replay-proof", context={"slice_kind": slice_kind, "dataset_version_id": dataset_version_id, "expected_merkle_sha256": expected_merkle_sha256}, params=params)

    async def get_settlement(self, store_run_id: str) -> dict[str, Any]:
        """GET ``/api/sage-bridge/v1/runs/{store_run_id}/settlement``."""
        encoded_run_id = urllib.parse.quote(store_run_id, safe="")
        return await self._dispatch("get_settlement", "GET", f"{_BRIDGE_API_PREFIX}/runs/{encoded_run_id}/settlement", context={"store_run_id": store_run_id, "billing_account_id": self._billing_account_id})

    async def emit_signal(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST ``/api/sage-bridge/v1/signals/emit``."""
        return await self._dispatch("emit_signal", "POST", f"{_BRIDGE_API_PREFIX}/signals/emit", context=payload, payload=payload)

    async def submit_outcome_feedback(self, payload: dict[str, Any], *, idempotency_key: str | None = None) -> dict[str, Any]:
        """POST ``/api/sage-bridge/v1/outcome-reviews``."""
        return await self._dispatch("submit_outcome_feedback", "POST", f"{_BRIDGE_API_PREFIX}/outcome-reviews", context=payload, payload=payload, idempotency_key=idempotency_key)


def __getattr__(name: str) -> Any:
    if name == "STORE_WORKFLOW_LIVE_CHARGE_ENABLED":
        return _resolve_live_charge_enabled()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "DEFAULT_BASE_URL", "DEFAULT_TIMEOUT_SECONDS", "EXPLICIT_GAP_WORKFLOW_PROFILES",
    "SDP01BridgeClient", "SDP01BridgeClientError", "STORE_WORKFLOW_LIVE_CHARGE_ENABLED",
    "ShadowVerifyReceipt", "StoreDataSubstrateMode", "WORKFLOW_PROFILE_SLICE_KINDS",
    "resolve_substrate_mode",
]
