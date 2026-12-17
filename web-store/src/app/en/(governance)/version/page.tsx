import React from 'react';
import type { Metadata } from 'next';
import { VersionUpdateView } from '@/components/governance/VersionUpdateView';

export const metadata: Metadata = {
  title: 'My Capabilities · Version & Updates',
};

export default function EnVersionPage(): React.JSX.Element {
  return <VersionUpdateView locale="en" />;
}
