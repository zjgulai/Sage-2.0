'use client';

import React, { useEffect, useRef } from 'react';
import Link from 'next/link';
import { useShellUiStore } from '@/stores/useShellUiStore';

export interface ThumbZoneActionBarProps {
  readonly summaryLabel: string;
  readonly primaryLabel: string;
  readonly primaryHref: string;
  readonly secondaryLabel?: string;
  readonly secondaryHref?: string;
}

/**
 * 390px mobile fixed Liquid Glass action bar enforcing >=44px touch targets,
 * iOS Safe-Area bottom inset, and dynamic --mobile-action-bar-offset collision avoidance.
 */
export function ThumbZoneActionBar({
  summaryLabel,
  primaryLabel,
  primaryHref,
  secondaryLabel,
  secondaryHref,
}: ThumbZoneActionBarProps): React.JSX.Element {
  const barRef = useRef<HTMLDivElement | null>(null);
  const setHeight = useShellUiStore((s) => s.setMobileActionBarHeight);

  useEffect(() => {
    const node = barRef.current;
    if (!node) {
      return;
    }
    const update = (): void => {
      setHeight(node.getBoundingClientRect().height);
    };
    update();

    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => update());
      observer.observe(node);
    }
    window.addEventListener('resize', update);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', update);
      setHeight(0);
    };
  }, [setHeight]);

  return (
    <div
      ref={barRef}
      data-thumb-zone-bar="true"
      style={{
        paddingBottom: 'max(10px, env(safe-area-inset-bottom))',
      }}
      className="liquid-glass-dock fixed inset-x-0 bottom-0 z-40 px-4 pt-2.5 md:hidden"
    >
      <div className="mx-auto flex max-w-lg items-center justify-between gap-2">
        <div className="min-w-0 flex-1 truncate text-xs text-on-surface-muted tabular-nums">
          {summaryLabel}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {secondaryLabel && secondaryHref && (
            <Link
              href={secondaryHref}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-on-surface active:scale-[0.97]"
            >
              {secondaryLabel}
            </Link>
          )}
          <Link
            href={primaryHref}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover active:scale-[0.97]"
          >
            {primaryLabel}
          </Link>
        </div>
      </div>
    </div>
  );
}
