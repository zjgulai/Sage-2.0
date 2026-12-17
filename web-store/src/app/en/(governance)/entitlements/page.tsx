import React from 'react';
import type { Metadata } from 'next';
import { EntitlementsView } from '@/components/governance/EntitlementsView';

export const metadata: Metadata = {
  title: 'My Capabilities · Entitlements & License',
};

export default function EnEntitlementsPage(): React.JSX.Element {
  return <EntitlementsView locale="en" />;
}
