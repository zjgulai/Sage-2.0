import React from 'react';
import type { Metadata } from 'next';
import { TrialSandboxView } from '@/components/trial-remote/TrialSandboxView';

export const metadata: Metadata = {
  title: 'Sample Trial & Benchmarks',
};

export default function EnTrialPage(): React.JSX.Element {
  return <TrialSandboxView locale="en" />;
}
