import type {
  ApiActionResult,
  ConsoleRequestOptions,
  RuntimeConsoleStoreState,
} from './runtimeConsoleStoreTypes.ts';
import { asRecord, asString } from '../lib/store-api-mappers.ts';
import type { MatterBindingRecord } from '../lib/runtime-console-engine.ts';

export type RuntimeConsoleSet = (
  partial:
    | Partial<RuntimeConsoleStoreState>
    | ((state: RuntimeConsoleStoreState) => Partial<RuntimeConsoleStoreState>),
) => void;
export type RuntimeConsoleGet = () => RuntimeConsoleStoreState;

export function requestOptions(options?: ConsoleRequestOptions): {
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
} {
  return {
    ...(typeof options?.timeoutMs === 'number'
      ? { timeoutMs: options.timeoutMs }
      : {}),
    ...(options?.fetchImpl ? { fetchImpl: options.fetchImpl } : {}),
  };
}

export function failResult(
  errorCode: string | null,
  errorText: string | null,
): ApiActionResult {
  return { ok: false, errorCode, errorText: errorText ?? errorCode };
}

export function normalizeUnitPosition(unitId?: string): string | null {
  if (!unitId) return null;
  const trimmed = unitId.trim();
  const match = /^UNIT-0*(\d+)$/i.exec(trimmed);
  if (match?.[1]) return match[1];
  return /^\d+$/.test(trimmed) ? trimmed : null;
}

export function mapMatterBindingRecord(
  raw: unknown,
  runId: string,
  fallbackStarter: string,
): MatterBindingRecord | null {
  const binding = asRecord(raw);
  if (!binding) return null;
  const displayRef = asString(binding.display_matter_ref);
  const rawRef = asString(binding.matter_ref).replace(/^#/, '');
  const matterRef = displayRef || (rawRef ? `#${rawRef}` : '');
  if (!matterRef) return null;
  const acceptance = asString(binding.recipient_acceptance_state);
  const recipientState: MatterBindingRecord['recipient_acceptance_state'] =
    acceptance === 'accepted_by_recipient' || acceptance === 'rejected_by_recipient'
      ? acceptance
      : 'pending_independent_recipient';
  return {
    run_id: runId,
    matter_ref: matterRef,
    execution_context: 'matter_linked',
    re_executed: false,
    additional_credits_charged: 0,
    requires_independent_recipient_acceptance: true,
    recipient_acceptance_state: recipientState,
    started_by_user_id: asString(binding.bound_by_id) || fallbackStarter,
    bound_at: asString(binding.created_at) || new Date().toISOString(),
  };
}

export function upsertRun(
  runs: RuntimeConsoleStoreState['runs'],
  nextRun: RuntimeConsoleStoreState['runs'][number],
): RuntimeConsoleStoreState['runs'] {
  const exists = runs.some((r) => r.runNumber === nextRun.runNumber);
  if (!exists) return [nextRun, ...runs];
  return runs.map((r) => (r.runNumber === nextRun.runNumber ? nextRun : r));
}
