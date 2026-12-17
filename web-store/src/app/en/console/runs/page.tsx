import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: 'Console · Run History',
};

export default function EnConsoleRunsPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="en" mode="runs" />;
}
