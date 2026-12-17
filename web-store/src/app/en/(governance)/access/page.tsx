import React from 'react';
import type { Metadata } from 'next';
import { AccessPlanView } from '@/components/governance/AccessPlanView';

export const metadata: Metadata = {
  title: 'My Capabilities · Access Plan',
};

export default function EnAccessPage(): React.JSX.Element {
  return <AccessPlanView locale="en" />;
}
