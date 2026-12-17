import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: '控制台 · 运行记录',
};

export default function ZhConsoleRunsPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="zh" mode="runs" />;
}
