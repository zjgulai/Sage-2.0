import React from 'react';
import type { Metadata } from 'next';
import { ExitImpactView } from '@/components/governance/ExitImpactView';

export const metadata: Metadata = {
  title: 'My Capabilities · Exit & Uninstall',
};

export default function EnExitPage(): React.JSX.Element {
  return <ExitImpactView locale="en" />;
}
