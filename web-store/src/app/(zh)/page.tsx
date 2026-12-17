import React from 'react';
import type { Metadata } from 'next';
import { DiscoverPageView } from '@/components/views/StoreRouteViews';

export const metadata: Metadata = {
  title: '发现目录',
};

export default function ZhDiscoverPage(): React.JSX.Element {
  return <DiscoverPageView locale="zh" />;
}
