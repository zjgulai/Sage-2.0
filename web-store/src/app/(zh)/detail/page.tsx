import React from 'react';
import type { Metadata } from 'next';
import { QueryDetailPageView } from '@/components/views/StoreRouteViews';

export const metadata: Metadata = {
  title: '能力方案详情',
};

export default function ZhDetailQueryPage(): React.JSX.Element {
  return <QueryDetailPageView locale="zh" />;
}
