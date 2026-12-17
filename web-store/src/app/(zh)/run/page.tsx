import React from 'react';
import type { Metadata } from 'next';
import { WebRunWizardView } from '@/components/trial-remote/WebRunWizardView';

export const metadata: Metadata = {
  title: '网页运行与 72h 验收申诉',
};

export default function ZhRunPage(): React.JSX.Element {
  return <WebRunWizardView locale="zh" initialMode="run" />;
}
