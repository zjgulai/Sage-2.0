'use client';

import React, { useState } from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { useSourcingFunnelStore } from '@/stores/useSourcingFunnelStore';

export function SourcingContextBanner({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element | null {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).funnel;
  const matterContextRef = useSourcingFunnelStore((s) => s.matterContextRef);
  const stashedMatterContext = useSourcingFunnelStore((s) => s.stashedMatterContext);
  const matchTags = useSourcingFunnelStore((s) => s.matchTags);
  const updateLocalMatchTags = useSourcingFunnelStore((s) => s.updateLocalMatchTags);
  const switchToStandaloneMode = useSourcingFunnelStore((s) => s.switchToStandaloneMode);
  const restoreStashedMatterContext = useSourcingFunnelStore(
    (s) => s.restoreStashedMatterContext,
  );

  const [editing, setEditing] = useState(false);
  const [draftInput, setDraftInput] = useState('');

  if (!matterContextRef && stashedMatterContext) {
    return (
      <div
        data-sourcing-restore="true"
        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface-soft px-3.5 py-2 text-xs text-on-surface-muted"
      >
        <span>
          {dict.matterRestorePrefix}{' '}
          <code className="rounded bg-surface px-1.5 py-0.5 font-mono font-semibold text-on-surface tabular-nums">
            #{stashedMatterContext.matterRef}
          </code>
        </span>
        <button
          type="button"
          onClick={restoreStashedMatterContext}
          className="inline-flex min-h-[32px] items-center rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-primary-text hover:bg-surface-tint"
        >
          {dict.matterRestoreBtn}
        </button>
      </div>
    );
  }

  if (!matterContextRef) {
    return null;
  }

  const handleAddTag = (): void => {
    if (!draftInput.trim()) {
      setEditing(false);
      return;
    }
    const split = draftInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    updateLocalMatchTags([...matchTags, ...split].slice(0, 3));
    setDraftInput('');
    setEditing(false);
  };

  return (
    <section
      aria-label={dict.matterPrefix}
      data-sourcing-banner="true"
      className="rounded-md border border-border bg-surface-tint px-4 py-2.5 text-xs shadow-apple-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-on-surface">{dict.matterPrefix}:</span>
          <code className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-xs font-semibold text-primary-text tabular-nums">
            #{matterContextRef}
          </code>
          <span className="text-on-surface-muted">{dict.matterLocalHint}</span>

          {matchTags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs text-on-surface"
            >
              <span>{tag}</span>
              <button
                type="button"
                aria-label={`Remove ${tag}`}
                onClick={() =>
                  updateLocalMatchTags(matchTags.filter((existing) => existing !== tag))
                }
                className="ml-0.5 text-on-surface-muted hover:text-on-surface"
              >
                ×
              </button>
            </span>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {matchTags.length < 3 && (
            <button
              type="button"
              onClick={() => setEditing((prev) => !prev)}
              className="inline-flex min-h-[32px] items-center rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-on-surface hover:bg-surface-soft"
            >
              {dict.matterEditTagsBtn}
            </button>
          )}
          <button
            type="button"
            onClick={switchToStandaloneMode}
            className="inline-flex min-h-[32px] items-center rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-on-surface-muted hover:text-on-surface"
          >
            {dict.matterStandaloneBtn}
          </button>
        </div>
      </div>

      {editing && (
        <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-border pt-2">
          <input
            type="text"
            value={draftInput}
            onChange={(e) => setDraftInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleAddTag();
              }
            }}
            placeholder={dict.matterTagPlaceholder}
            className="min-h-[34px] flex-1 rounded border border-border bg-surface px-3 py-1 text-xs text-on-surface focus:outline-none"
          />
          <button
            type="button"
            onClick={handleAddTag}
            className="inline-flex min-h-[34px] items-center rounded-full bg-primary px-3.5 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {dict.matterSaveTagsBtn}
          </button>
        </div>
      )}

      <div className="mt-1.5 flex items-center gap-1.5 text-[11px] text-on-surface-muted">
        <span
          aria-hidden="true"
          className="inline-block h-1.5 w-1.5 rounded-full bg-primary"
        />
        <span>{dict.securityLockNotice}</span>
      </div>
    </section>
  );
}
