import React from 'react';
import type { Metadata } from 'next';
import { WebRunWizardView } from '@/components/trial-remote/WebRunWizardView';

export const metadata: Metadata = {
  title: '报价预留确认',
};

export default function ZhConfirmPage(): React.JSX.Element {
  return <WebRunWizardView locale="zh" initialMode="confirm" />;
}
