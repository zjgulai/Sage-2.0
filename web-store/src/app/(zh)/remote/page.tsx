import React from 'react';
import type { Metadata } from 'next';
import { RemoteDispatchView } from '@/components/trial-remote/RemoteDispatchView';

export const metadata: Metadata = {
  title: '远程使用',
};

export default function ZhRemotePage(): React.JSX.Element {
  return <RemoteDispatchView locale="zh" />;
}
