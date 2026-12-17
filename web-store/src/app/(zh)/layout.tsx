import React from 'react';
import { StoreShell } from '@/components/shell/StoreShell';

export default function ZhLayout({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  return <StoreShell locale="zh">{children}</StoreShell>;
}
