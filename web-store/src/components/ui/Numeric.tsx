import React from 'react';
import { formatCreditsText } from '@/lib/formatters';

export { formatCreditsText };

export interface NumericProps extends React.HTMLAttributes<HTMLSpanElement> {
  readonly value: string | number;
  readonly mono?: boolean;
}

export function Numeric({
  value,
  mono = false,
  className = '',
  ...rest
}: NumericProps): React.JSX.Element {
  return (
    <span
      data-numeric="true"
      className={`tabular-nums ${mono ? 'font-mono' : ''} ${className}`.trim()}
      {...rest}
    >
      {value}
    </span>
  );
}

export interface CreditsAmountProps extends React.HTMLAttributes<HTMLSpanElement> {
  readonly amount: number;
  readonly suffix?: string;
}

export function CreditsAmount({
  amount,
  suffix,
  className = '',
  ...rest
}: CreditsAmountProps): React.JSX.Element {
  return (
    <span
      data-numeric="true"
      className={`tabular-nums font-medium ${className}`.trim()}
      {...rest}
    >
      {formatCreditsText(amount)}
      {suffix ? ` ${suffix}` : ''}
    </span>
  );
}
