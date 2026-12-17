import React from 'react';
import type { Metadata } from 'next';
import { VersionUpdateView } from '@/components/governance/VersionUpdateView';

export const metadata: Metadata = {
  title: '我的能力 · 版本与更新',
};

export default function ZhVersionPage(): React.JSX.Element {
  return <VersionUpdateView locale="zh" />;
}
