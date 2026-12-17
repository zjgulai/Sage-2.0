import React from 'react';
import type { Metadata } from 'next';
import { WebRunWizardView } from '@/components/trial-remote/WebRunWizardView';

export const metadata: Metadata = {
  title: 'Web Run & 72h Appeal Wizard',
};

export default function EnRunPage(): React.JSX.Element {
  return <WebRunWizardView locale="en" initialMode="run" />;
}
