import React from 'react';
import type { Metadata } from 'next';
import { OwnedView } from '@/components/governance/OwnedView';

export const metadata: Metadata = {
  title: '我的能力 · 已采用总览',
};

export default function ZhOwnedPage(): React.JSX.Element {
  return <OwnedView locale="zh" />;
}
