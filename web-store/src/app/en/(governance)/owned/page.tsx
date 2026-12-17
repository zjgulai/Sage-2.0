import React from 'react';
import type { Metadata } from 'next';
import { OwnedView } from '@/components/governance/OwnedView';

export const metadata: Metadata = {
  title: 'My Capabilities · Adopted Overview',
};

export default function EnOwnedPage(): React.JSX.Element {
  return <OwnedView locale="en" />;
}
