import React from 'react';
import type { Metadata } from 'next';
import { QueryDetailPageView } from '@/components/views/StoreRouteViews';

export const metadata: Metadata = {
  title: 'Capability Specification',
};

export default function EnDetailQueryPage(): React.JSX.Element {
  return <QueryDetailPageView locale="en" />;
}
