import React from 'react';
import type { Metadata } from 'next';
import { WebRunWizardView } from '@/components/trial-remote/WebRunWizardView';

export const metadata: Metadata = {
  title: 'Quote Reservation Confirmation',
};

export default function EnConfirmPage(): React.JSX.Element {
  return <WebRunWizardView locale="en" initialMode="confirm" />;
}
