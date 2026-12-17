import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: 'Console Overview',
};

export default function EnConsoleOverviewPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="en" mode="overview" />;
}
