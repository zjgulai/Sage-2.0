'use client';

import React, { useMemo, useState } from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  MCP_INTEGRATION_ENDPOINTS,
  MCP_STANDARD_ERROR_CODES,
  PUBLIC_MCP_TOOLS_CATALOG,
} from '@/lib/runtime-console-data';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

const TOOLS_PAGE_SIZE = 4;
const ERRORS_PAGE_SIZE = 5;

export function McpDeveloperDocsPanel({
  locale,
  defaultExpanded = true,
}: {
  readonly locale: Locale;
  readonly defaultExpanded?: boolean;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).device.docs;
  const [expanded, setExpanded] = useState<boolean>(defaultExpanded);
  const [copiedPrompt, setCopiedPrompt] = useState<boolean>(false);
  const [toolsPage, setToolsPage] = useState<number>(1);
  const [errorsPage, setErrorsPage] = useState<number>(1);

  const totalToolPages = Math.max(
    1,
    Math.ceil(PUBLIC_MCP_TOOLS_CATALOG.length / TOOLS_PAGE_SIZE),
  );
  const totalErrorPages = Math.max(
    1,
    Math.ceil(MCP_STANDARD_ERROR_CODES.length / ERRORS_PAGE_SIZE),
  );

  const currentTools = useMemo(() => {
    const start = (toolsPage - 1) * TOOLS_PAGE_SIZE;
    return PUBLIC_MCP_TOOLS_CATALOG.slice(start, start + TOOLS_PAGE_SIZE);
  }, [toolsPage]);

  const currentErrors = useMemo(() => {
    const start = (errorsPage - 1) * ERRORS_PAGE_SIZE;
    return MCP_STANDARD_ERROR_CODES.slice(start, start + ERRORS_PAGE_SIZE);
  }, [errorsPage]);

  async function handleCopyPrompt(): Promise<void> {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(dict.promptBody);
      } catch {
        // Ignore clipboard permission denial in restricted sandbox contexts.
      }
    }
    setCopiedPrompt(true);
    setTimeout(() => setCopiedPrompt(false), 2500);
  }

  return (
    <HairlineCard id="mcp-guide" className="p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-on-surface">
            {dict.title}
          </h2>
          <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
            {dict.subtitle}
          </p>
        </div>
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
          className="min-h-[40px] rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint"
        >
          {expanded ? dict.toggleHide : dict.toggleShow}
        </button>
      </div>

      {expanded && (
        <div className="mt-6 space-y-6 border-t border-border pt-5">
          {/* Subdomain Endpoints */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {MCP_INTEGRATION_ENDPOINTS.map((ep) => (
              <div
                key={ep.url}
                className="rounded-md border border-border bg-surface-soft p-3.5"
              >
                <div className="text-xs font-medium text-on-surface-muted">
                  {locale === 'en' ? ep.labelEn : ep.labelZh}
                </div>
                <code className="mt-1 block break-all font-mono text-xs font-semibold text-primary-text">
                  {ep.url}
                </code>
              </div>
            ))}
          </div>

          {/* One-Click Integration Prompt */}
          <div className="rounded-md border border-border bg-surface-tint p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-on-surface sm:text-sm">
                {dict.promptTitle}
              </span>
              <button
                type="button"
                onClick={() => void handleCopyPrompt()}
                className="min-h-[36px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {copiedPrompt ? dict.copiedBtn : dict.copyPromptBtn}
              </button>
            </div>
            <p className="mt-2 font-mono text-xs leading-relaxed text-on-surface">
              {dict.promptBody}
            </p>
          </div>

          {/* MCP Tools Table (4 rows/page) */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-on-surface">
                {dict.toolsTitle}
              </h3>
              <div className="flex items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={toolsPage <= 1}
                  onClick={() => setToolsPage((p) => Math.max(1, p - 1))}
                  className="min-h-[34px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface disabled:opacity-40"
                >
                  {dict.prevPage}
                </button>
                <span className="text-on-surface-muted">
                  {dict.pageIndicatorPrefix}
                  <Numeric value={toolsPage} />
                  {dict.pageIndicatorSep}
                  <Numeric value={totalToolPages} />
                  {dict.pageIndicatorSuffix}
                </span>
                <button
                  type="button"
                  disabled={toolsPage >= totalToolPages}
                  onClick={() =>
                    setToolsPage((p) => Math.min(totalToolPages, p + 1))
                  }
                  className="min-h-[34px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface disabled:opacity-40"
                >
                  {dict.nextPage}
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {currentTools.map((tool) => (
                <div
                  key={tool.toolName}
                  className="flex flex-col justify-between gap-2 rounded-md border border-border bg-surface p-3.5 sm:flex-row sm:items-center"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <code className="font-mono text-xs font-semibold text-on-surface">
                        {tool.toolName}
                      </code>
                      <StatusBadge tone="primary">{tool.actionTier}</StatusBadge>
                    </div>
                    <p className="mt-1 text-xs text-on-surface-muted">
                      {locale === 'en' ? tool.summaryEn : tool.summaryZh}
                    </p>
                  </div>
                  <div className="shrink-0 text-xs font-medium text-on-surface-muted tabular-nums">
                    {locale === 'en' ? tool.billingRuleEn : tool.billingRuleZh}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Standard Error Codes Table (5 rows/page) */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-on-surface">
                {dict.errorsTitle}
              </h3>
              <div className="flex items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={errorsPage <= 1}
                  onClick={() => setErrorsPage((p) => Math.max(1, p - 1))}
                  className="min-h-[34px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface disabled:opacity-40"
                >
                  {dict.prevPage}
                </button>
                <span className="text-on-surface-muted">
                  {dict.pageIndicatorPrefix}
                  <Numeric value={errorsPage} />
                  {dict.pageIndicatorSep}
                  <Numeric value={totalErrorPages} />
                  {dict.pageIndicatorSuffix}
                </span>
                <button
                  type="button"
                  disabled={errorsPage >= totalErrorPages}
                  onClick={() =>
                    setErrorsPage((p) => Math.min(totalErrorPages, p + 1))
                  }
                  className="min-h-[34px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface disabled:opacity-40"
                >
                  {dict.nextPage}
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {currentErrors.map((err) => (
                <div
                  key={err.code}
                  className="flex flex-col justify-between gap-2 rounded-md border border-border bg-surface p-3.5 sm:flex-row sm:items-center"
                >
                  <div className="flex items-center gap-2">
                    <StatusBadge tone="warning">
                      <Numeric value={err.httpStatus} />
                    </StatusBadge>
                    <code className="font-mono text-xs font-semibold text-on-surface">
                      {err.code}
                    </code>
                  </div>
                  <p className="text-xs text-on-surface-muted sm:max-w-xl sm:text-right">
                    {locale === 'en' ? err.recoveryEn : err.recoveryZh}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </HairlineCard>
  );
}
