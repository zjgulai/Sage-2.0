'use client';

import React, { useEffect, useState } from 'react';

export function BlueprintInspector(): React.JSX.Element | null {
  const [expanded, setExpanded] = useState(false);
  const [pureSellerPreview, setPureSellerPreview] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.pureSellerPreview = pureSellerPreview ? 'true' : 'false';
  }, [pureSellerPreview]);

  if (process.env.NEXT_PUBLIC_ENABLE_INSPECTOR !== 'true') {
    return null;
  }

  return (
    <aside
      aria-label="Blueprint Inspector"
      className="w-full border-b border-border bg-surface-soft text-xs text-on-surface"
    >
      <div className="mx-auto flex h-8 max-w-[1360px] items-center justify-between px-4 sm:px-10 lg:px-14">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center rounded-full bg-surface-tint px-2 py-0.5 font-mono text-[11px] text-primary-text tabular-nums">
            Inspector · v2.0
          </span>
          {!pureSellerPreview && (
            <span className="hidden text-on-surface-muted sm:inline">
              HIG Tokens Verified · Clean-Room Scope Active
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPureSellerPreview((prev) => !prev)}
            aria-pressed={pureSellerPreview}
            className="rounded-full border border-border bg-surface px-2.5 py-0.5 text-[11px] font-medium text-on-surface hover:bg-surface-tint"
          >
            {pureSellerPreview ? '退出纯净卖家终态预览' : '纯净卖家终态预览'}
          </button>
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            aria-expanded={expanded}
            className="rounded-full px-2 py-0.5 text-[11px] text-on-surface-muted hover:text-on-surface"
          >
            {expanded ? '收起' : '展开'}
          </button>
        </div>
      </div>
      {expanded && !pureSellerPreview && (
        <div className="mx-auto max-w-[1360px] border-t border-border px-4 py-2 font-mono text-[11px] text-on-surface-muted sm:px-10 lg:px-14">
          basePath=/store · output=export · zero-gradient=enforced · synthetic-fixture=enabled
        </div>
      )}
    </aside>
  );
}

export function InspectorSlot(): React.JSX.Element | null {
  return <BlueprintInspector />;
}
