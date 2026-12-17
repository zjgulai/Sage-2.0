import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: '控制台总览',
};

export default function ZhConsoleOverviewPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="zh" mode="overview" />;
}
