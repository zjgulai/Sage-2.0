import React from 'react';
import type { Metadata } from 'next';
import { EntitlementsView } from '@/components/governance/EntitlementsView';

export const metadata: Metadata = {
  title: '我的能力 · 权益与许可',
};

export default function ZhEntitlementsPage(): React.JSX.Element {
  return <EntitlementsView locale="zh" />;
}
