import { storeFetchJson, type StoreRequestOptions } from './api-client.ts';
import type { Locale } from './i18n.ts';
import { asRecord, asString } from './store-api-mappers.ts';
import { describeStoreError } from './store-http.ts';
import { mapRunEnvelope, type RemoteRunRecordDto } from './store-run-mappers.ts';
import { parseDeliverableViewV1, type DeliverableViewV1Dto } from './workflow-schema-types.ts';

export type WorkflowTrialRequestOptions = Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'>;

export type WorkflowSampleRunResult =
  | { readonly ok: true; readonly run: RemoteRunRecordDto }
  | { readonly ok: false; readonly errorCode: string; readonly errorText: string; readonly status: number | null };

export type WorkflowGuestPreviewResult =
  | { readonly ok: true; readonly view: DeliverableViewV1Dto; readonly sampleTrialEndpoint: string | null; readonly guestPreviewNotice: string | null }
  | { readonly ok: false; readonly errorCode: string; readonly errorText: string; readonly status: number | null };

export function buildWorkflowXlsxTemplateUrl(slug: string, slot: string, locale: Locale): string {
  const lang = locale === 'en' ? 'en' : 'zh';
  return `/api/store/v1/catalog/${encodeURIComponent(slug)}/templates/${encodeURIComponent(slot)}.xlsx?lang=${lang}`;
}

export function buildSyntheticPreviewUrl(slug: string, locale: Locale): string {
  const lang = locale === 'en' ? 'en' : 'zh';
  return `/api/store/v1/trials/synthetic?slug=${encodeURIComponent(slug)}&include_preview=1&lang=${lang}`;
}

export async function runWorkflowSampleTrial(
  slug: string,
  locale: Locale,
  options: WorkflowTrialRequestOptions = {},
): Promise<WorkflowSampleRunResult> {
  const lang = locale === 'en' ? 'en' : 'zh';
  try {
    const raw = await storeFetchJson<unknown>('/api/store/v1/trials/sample-run', {
      method: 'POST',
      body: { workflow: slug, lang },
      timeoutMs: options.timeoutMs ?? 15_000,
      ...(options.fetchImpl ? { fetchImpl: options.fetchImpl } : {}),
    });
    const run = mapRunEnvelope(raw);
    if (!run) {
      return { ok: false, errorCode: 'INVALID_SAMPLE_RUN_RESPONSE', errorText: 'INVALID_SAMPLE_RUN_RESPONSE', status: null };
    }
    return { ok: true, run };
  } catch (err) {
    const info = describeStoreError(err);
    return { ok: false, errorCode: info.code, errorText: info.text, status: info.status };
  }
}

export async function fetchWorkflowGuestPreview(
  slug: string,
  locale: Locale,
  options: WorkflowTrialRequestOptions = {},
): Promise<WorkflowGuestPreviewResult> {
  try {
    const raw = await storeFetchJson<unknown>(buildSyntheticPreviewUrl(slug, locale), {
      method: 'GET',
      includeAccountHeader: false,
      timeoutMs: options.timeoutMs ?? 8_000,
      ...(options.fetchImpl ? { fetchImpl: options.fetchImpl } : {}),
    });
    const rec = asRecord(raw);
    const view = parseDeliverableViewV1(rec?.deliverable_view);
    if (!view) {
      const msg = locale === 'en' ? 'Sample preview is not available for this workflow yet.' : '当前工作流暂未开放示例预览。';
      return { ok: false, errorCode: 'SAMPLE_PREVIEW_UNAVAILABLE', errorText: msg, status: null };
    }
    return {
      ok: true,
      view,
      sampleTrialEndpoint: asString(rec?.sample_trial_endpoint) || null,
      guestPreviewNotice: asString(rec?.guest_preview_notice) || null,
    };
  } catch (err) {
    const info = describeStoreError(err);
    return { ok: false, errorCode: info.code, errorText: info.text, status: info.status };
  }
}
