import React from 'react';
import type { Metadata } from 'next';
import { AccessPlanView } from '@/components/governance/AccessPlanView';

export const metadata: Metadata = {
  title: '我的能力 · 接入计划',
};

export default function ZhAccessPage(): React.JSX.Element {
  return <AccessPlanView locale="zh" />;
}
