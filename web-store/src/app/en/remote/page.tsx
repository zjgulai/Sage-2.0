import React from 'react';
import type { Metadata } from 'next';
import { RemoteDispatchView } from '@/components/trial-remote/RemoteDispatchView';

export const metadata: Metadata = {
  title: 'Remote Execution Pod',
};

export default function EnRemotePage(): React.JSX.Element {
  return <RemoteDispatchView locale="en" />;
}
