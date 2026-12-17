import React from 'react';
import type { Metadata } from 'next';
import { DiscoverPageView } from '@/components/views/StoreRouteViews';

export const metadata: Metadata = {
  title: 'Discover',
};

export default function EnDiscoverPage(): React.JSX.Element {
  return <DiscoverPageView locale="en" />;
}
