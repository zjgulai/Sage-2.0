'use client';

import React from 'react';
import Link from 'next/link';

export interface HairlineCardProps extends React.HTMLAttributes<HTMLDivElement> {
  readonly elevated?: boolean;
  readonly tinted?: boolean;
}

export function HairlineCard({
  elevated = false,
  tinted = false,
  className = '',
  children,
  ...rest
}: HairlineCardProps): React.JSX.Element {
  const bg = tinted ? 'bg-surface-tint' : 'bg-surface';
  const shadow = elevated ? 'shadow-apple-md' : 'shadow-apple-sm';
  return (
    <div
      className={`rounded-md border border-border ${bg} ${shadow} ${className}`.trim()}
      {...rest}
    >
      {children}
    </div>
  );
}

export type BadgeTone = 'neutral' | 'primary' | 'success' | 'warning' | 'error';

export function StatusBadge({
  tone = 'neutral',
  children,
  className = '',
}: {
  readonly tone?: BadgeTone;
  readonly children: React.ReactNode;
  readonly className?: string;
}): React.JSX.Element {
  const toneClasses: Record<BadgeTone, string> = {
    neutral: 'bg-surface-soft text-on-surface-muted border-border',
    primary: 'bg-surface-tint text-primary-text border-border',
    success: 'bg-success-soft text-success border-border',
    warning: 'bg-warning-soft text-warning border-border',
    error: 'bg-error-soft text-error border-border',
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tabular-nums ${toneClasses[tone]} ${className}`.trim()}
    >
      {children}
    </span>
  );
}

export interface SegmentedOption {
  readonly key: string;
  readonly label: string;
  readonly href?: string;
}

export function SegmentedControl({
  ariaLabel,
  options,
  activeKey,
  onSelect,
}: {
  readonly ariaLabel: string;
  readonly options: readonly SegmentedOption[];
  readonly activeKey: string;
  readonly onSelect?: (key: string) => void;
}): React.JSX.Element {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className="inline-flex flex-wrap items-center gap-1 rounded-full border border-border bg-surface-soft p-1"
    >
      {options.map((opt) => {
        const isActive = opt.key === activeKey;
        const baseCls = `inline-flex min-h-[36px] items-center justify-center rounded-full px-4 py-1.5 text-sm font-medium spring-transition ${
          isActive
            ? 'bg-surface text-on-surface shadow-apple-sm'
            : 'text-on-surface-muted hover:text-on-surface'
        }`;
        if (opt.href) {
          return (
            <Link
              key={opt.key}
              href={opt.href}
              role="tab"
              aria-selected={isActive}
              className={baseCls}
            >
              {opt.label}
            </Link>
          );
        }
        return (
          <button
            key={opt.key}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onSelect?.(opt.key)}
            className={baseCls}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

export function AppleSwitch({
  checked,
  onChange,
  label,
}: {
  readonly checked: boolean;
  readonly onChange: (next: boolean) => void;
  readonly label: string;
}): React.JSX.Element {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full border border-border p-0.5 spring-transition ${
        checked ? 'bg-primary' : 'bg-surface-soft'
      }`}
    >
      <span
        className={`inline-block h-5 w-5 rounded-full bg-on-primary shadow-apple-sm spring-transition ${
          checked ? 'translate-x-5' : 'translate-x-0'
        }`}
      />
    </button>
  );
}
