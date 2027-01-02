#!/usr/bin/env bash
# Store gate runner (D-79). Enumerates backend *_tests.py modules because Django's
# default discovery (test*.py) does not match this repository's naming.
# Usage: scripts/gate.sh [quick|full]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE="${1:-}"
if [[ -n "$MODE" ]]; then
  case "$MODE" in
    quick|full) ;;
    *) echo "Usage: $0 [quick|full]" >&2; exit 2 ;;
  esac
fi

RESULT_PATH="${GATE_RESULT_PATH:-$ROOT/tmp/gate-result.json}"
PYTHON_BIN="${PYTHON_BIN:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi
if [[ -z "${PYTHON_BIN:-}" ]]; then
  echo "python3 not found" >&2
  exit 2
fi
export SAGE_ENV=test

if [[ -z "${PLAYWRIGHT_MODULE:-}" ]]; then
  if [[ -d "$ROOT/tmp/playwright/node_modules/playwright" ]]; then
    export PLAYWRIGHT_MODULE="$ROOT/tmp/playwright/node_modules/playwright"
  elif [[ -d "$ROOT/node_modules/playwright" ]]; then
    export PLAYWRIGHT_MODULE="$ROOT/node_modules/playwright"
  fi
fi

REQUIRE_NO_SKIP="${REQUIRE_NO_SKIP:-0}"
if [[ "${CI:-}" == "true" || "${SAGE_REQUIRE_CONTRACTS:-}" == "1" || "$REQUIRE_NO_SKIP" == "1" ]]; then
  REQUIRE_NO_SKIP=1
  export SAGE_REQUIRE_CONTRACTS=1
fi
if [[ -z "$MODE" ]]; then
  if [[ "$REQUIRE_NO_SKIP" == "1" ]]; then
    MODE="full"
  else
    MODE="quick"
  fi
fi

mkdir -p "$ROOT/tmp" "$(dirname "$RESULT_PATH")"

# 47 top-level backend/*_tests.py + 4 backend/commerce/*_tests.py = 51 as of 2026-12-24.
BACKEND_MODULES=()
while IFS= read -r mod; do
  [[ -n "$mod" ]] && BACKEND_MODULES+=("$mod")
done < <(find backend -name '*_tests.py' -type f | LC_ALL=C sort | sed -E 's#\.py$##; s#/#.#g')
if [[ -f backend/test_sdp01_transfusion.py ]]; then
  BACKEND_MODULES+=("backend.test_sdp01_transfusion")
fi
if [[ -f backend/test_sdp01_stage3_live.py ]]; then
  BACKEND_MODULES+=("backend.test_sdp01_stage3_live")
fi
if [[ -f backend/test_sdp01_supply_activation.py ]]; then
  BACKEND_MODULES+=("backend.test_sdp01_supply_activation")
fi

if [[ "${#BACKEND_MODULES[@]}" -eq 0 ]]; then
  echo "no backend *_tests.py modules found" >&2
  exit 1
fi

TMP_STEPS="$(mktemp)"
trap 'rm -f "$TMP_STEPS"' EXIT
OVERALL_OK=1

run_step() {
  local name="$1"
  shift
  local t0 t1 rc status
  t0="$(date +%s)"
  "$@"
  rc=$?
  t1="$(date +%s)"
  if [[ $rc -eq 0 ]]; then
    status="pass"
  else
    status="fail"
    OVERALL_OK=0
  fi
  printf '%s\t%s\t%s\t%s\n' "$name" "$status" "$rc" "$((t1 - t0))" >> "$TMP_STEPS"
  return 0
}

if [[ "$REQUIRE_NO_SKIP" == "1" ]]; then
  SOUL_CONTRACTS="${SAGE_CONTRACTS_DIR:-$ROOT/../Sage-Native-soul/docs/contracts}"
  SOUL_ROOT="$(cd "$(dirname "$SOUL_CONTRACTS")/.." 2>/dev/null && pwd || true)"
  if [[ -z "$SOUL_ROOT" || ! -f "$SOUL_ROOT/scripts/dev/verify-pin.mjs" ]]; then
    echo "SOUL_CONTRACTS_REQUIRED_IN_CI: verify-pin.mjs not found for SAGE_CONTRACTS_DIR=$SOUL_CONTRACTS" >&2
    OVERALL_OK=0
    printf '%s\t%s\t%s\t%s\n' "verify_soul_contracts_pin" "fail" "1" "0" >> "$TMP_STEPS"
  else
    run_step "verify_soul_contracts_pin" node "$SOUL_ROOT/scripts/dev/verify-pin.mjs" "$ROOT/contracts-pin.json" "$SOUL_ROOT"
  fi
fi

run_step "web_store_typecheck" npm --prefix web-store run typecheck
run_step "web_store_test" npm --prefix web-store test
run_step "web_store_build" npm --prefix web-store run build
run_step "web_store_build_internal" npm --prefix web-store run build:internal
run_step "web_store_verify_all" bash -c 'npm --prefix web-store run verify:m1 && npm --prefix web-store run verify:m2 && npm --prefix web-store run verify:m3'
run_step "build_release" "$PYTHON_BIN" build.py --release

if [[ "$MODE" == "quick" ]]; then
  QUICK_BACKEND=(
    backend.store_tests
    backend.store_v2_m1_tests
    backend.store_v2_m2_tests
    backend.store_v2_m3_tests
    backend.store_v2_wave2_admission_tests
    backend.store_wave2_five_preparing_tests
    backend.store_v2_skill_packs_tests
    backend.store_v2_workflow_packs_tests
    backend.store_wf_ops_batch2_tests
    backend.store_wf_ops_batch3_tests
    backend.store_wf_ops_batch4_tests
    backend.store_wf_ops_batch5_tests
    backend.store_wf_ops_batch6_tests
    backend.store_wf_ops_batch7_tests
    backend.store_growth_flywheel_tests
    backend.store_skill_commercial_tier_tests
    backend.store_v2_kilo_catalog_tests
    backend.test_sdp01_transfusion
    backend.test_sdp01_stage3_live
    backend.test_sdp01_supply_activation
    backend.store_sdp01_multislice_unlock_tests
    backend.commerce.subscription_tests
    backend.reconcile_manual_refund_tests
    backend.reconcile_daily_billing_tests
    backend.security_tests
    backend.desktop_auth_tests
    backend.desktop_billing_tests
    backend.desktop_store_tests
    backend.desktop_governance_tests
    backend.desktop_contract_tests
  )
  run_step "backend_tests_quick" "$PYTHON_BIN" manage.py test "${QUICK_BACKEND[@]}"
  [[ -f tests/store-v2-contract-audit.py ]] && run_step "audit_store_v2_contract" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/store-v2-contract-audit.py
  [[ -f tests/store-infra-bridge-audit.py ]] && run_step "audit_store_infra_bridge" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/store-infra-bridge-audit.py
  [[ -f tests/deployment-artifact-audit.py ]] && run_step "audit_deployment_artifact" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/deployment-artifact-audit.py
  [[ -f tests/clean-room-audit.py ]] && run_step "audit_clean_room" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/clean-room-audit.py
  [[ -f tests/engine-interface-registry-audit.py ]] && run_step "audit_engine_interface_registry" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/engine-interface-registry-audit.py
  [[ -f tests/expand_only_migration_check.py ]] && run_step "audit_expand_only_migrations" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/expand_only_migration_check.py --self-test
else
  run_step "backend_tests_full" "$PYTHON_BIN" manage.py test "${BACKEND_MODULES[@]}"

  # Docker/image/browser/server-dependent audits (auth-config, docker, gateway-redirect,
  # billing/credit/order-review/organization-history, postgres, release) stay outside CI:
  # they need local images, Playwright or a running server and remain manual acceptance.
  for script in \
    tests/clean-room-audit.py \
    tests/deployment-artifact-audit.py \
    tests/egress-config-audit.py \
    tests/egress-proxy-test.py \
    tests/engine-interface-registry-audit.py \
    tests/expand_only_migration_check.py \
    tests/store-infra-bridge-audit.py \
    tests/store-v2-contract-audit.py \
    tests/test_billing.py \
    tests/test_billing_rules.py; do
    [[ -f "$script" ]] && run_step "audit_$(basename "$script" .py)" env -u SAGE_DB_NAME "$PYTHON_BIN" "$script"
  done

  for cjs in \
    tests/bilingual-content-audit.cjs \
    tests/content-pages-audit.cjs \
    tests/website-account-contract.cjs; do
    [[ -f "$cjs" ]] && run_step "audit_$(basename "$cjs" .cjs)" node "$cjs"
  done

  run_step "sage_env_settings_alignment_and_django_smoke" env -u SAGE_DB_NAME "$PYTHON_BIN" tests/sage-env-settings-smoke.py
fi

"$PYTHON_BIN" - "$RESULT_PATH" "$MODE" "$OVERALL_OK" "$TMP_STEPS" "${#BACKEND_MODULES[@]}" "$REQUIRE_NO_SKIP" <<'PY'
import datetime, json, subprocess, sys
out_path, mode, overall_ok, steps_file, backend_count, require_no_skip = sys.argv[1:]
steps = []
with open(steps_file, encoding="utf-8") as f:
    for line in f:
        name, status, rc, dur = line.rstrip("\n").split("\t")
        steps.append({"name": name, "status": status, "exit_code": int(rc), "duration_s": int(dur)})
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# Wave H4.5: provenance binding — the gate report must be traceable to the exact commit
# it certifies. headCommit is the 40-char HEAD SHA at report time; worktreeClean is
# `git status --porcelain` emptiness (gitignored tmp/ never appears there).
def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""

head_commit = _git("rev-parse", "HEAD")
worktree_clean = _git("status", "--porcelain", "-uall") == ""

payload = {
    "schemaVersion": 1,
    "kind": "gate-report",
    "scope": "store",
    "mode": mode,
    "requireNoSkip": require_no_skip == "1",
    "finishedAt": now,
    "headCommit": head_commit,
    "worktreeClean": worktree_clean,
    "backendModuleCount": int(backend_count),
    "summary": {
        "total": len(steps),
        "passed": sum(1 for s in steps if s["status"] == "pass"),
        "failed": sum(1 for s in steps if s["status"] == "fail"),
    },
    "results": steps,
    "ok": overall_ok == "1",
}
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)
print(json.dumps(payload, ensure_ascii=False, indent=2))
PY

[[ "$OVERALL_OK" == "1" ]]
