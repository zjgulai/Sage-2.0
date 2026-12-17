import React from 'react';
import type { Metadata } from 'next';
import { StoreShell } from '@/components/shell/StoreShell';

export const metadata: Metadata = {
  title: {
    default: 'Sage Capability Store',
    template: '%s · Sage',
  },
  description: 'Outcome-billed commerce capability store by Sage',
  robots: {
    index: false,
    follow: false,
  },
};

export default function EnLayout({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  return <StoreShell locale="en">{children}</StoreShell>;
}
