import React from 'react';
import type { Metadata } from 'next';
import { ExitImpactView } from '@/components/governance/ExitImpactView';

export const metadata: Metadata = {
  title: '我的能力 · 退出与卸载',
};

export default function ZhExitPage(): React.JSX.Element {
  return <ExitImpactView locale="zh" />;
}
