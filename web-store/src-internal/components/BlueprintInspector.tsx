'use client';

import React, { useState } from 'react';
import { Numeric } from '@/components/ui/Numeric';

export function BlueprintInspector({
  standardVersion,
  pureSellerPreview,
  onTogglePureSellerPreview,
}: {
  readonly standardVersion: string;
  readonly pureSellerPreview: boolean;
  readonly onTogglePureSellerPreview: () => void;
}): React.JSX.Element {
  const [expanded, setExpanded] = useState(false);

  return (
    <aside
      aria-label="Internal Blueprint Inspector"
      className="w-full border-b border-border bg-surface-soft text-xs text-on-surface"
    >
      <div className="mx-auto flex h-8 max-w-[1360px] items-center justify-between px-4 sm:px-10 lg:px-14">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center rounded-full bg-surface-tint px-2 py-0.5 font-mono text-[11px] text-primary-text tabular-nums">
            Blueprint · std <Numeric value={standardVersion} mono />
          </span>
          {!pureSellerPreview && (
            <span className="hidden text-[11px] text-on-surface-muted md:inline">
              Isolated BasePath: /internal/store-official · Clean-Room &amp; Redaction Verified
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-pressed={pureSellerPreview}
            onClick={onTogglePureSellerPreview}
            className="rounded-full border border-border bg-surface px-2.5 py-0.5 text-[11px] font-medium text-on-surface hover:bg-surface-tint"
          >
            {pureSellerPreview ? '退出纯净卖家终态预览' : '纯净卖家终态预览'}
          </button>
          <button
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((prev) => !prev)}
            className="rounded-full px-2 py-0.5 text-[11px] text-on-surface-muted hover:text-on-surface"
          >
            {expanded ? '收起' : '展开'}
          </button>
        </div>
      </div>

      {expanded && !pureSellerPreview && (
        <div className="mx-auto max-w-[1360px] border-t border-border px-4 py-2 font-mono text-[11px] text-on-surface-muted sm:px-10 lg:px-14">
          Auth Gate 1: Nginx Basic Auth (/run/secrets/preview_htpasswd) · Auth Gate 2: Django is_staff + CSRF + 3-Role SoD
        </div>
      )}
    </aside>
  );
}
