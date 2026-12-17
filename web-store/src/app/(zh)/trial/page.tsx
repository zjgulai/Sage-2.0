import React from 'react';
import type { Metadata } from 'next';
import { TrialSandboxView } from '@/components/trial-remote/TrialSandboxView';

export const metadata: Metadata = {
  title: '样例与试用',
};

export default function ZhTrialPage(): React.JSX.Element {
  return <TrialSandboxView locale="zh" />;
}
