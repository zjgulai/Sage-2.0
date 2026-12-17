import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: 'Console · 72h Review & Appeals',
};

export default function EnConsoleReviewPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="en" mode="review" />;
}
