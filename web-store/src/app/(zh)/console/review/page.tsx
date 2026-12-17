import React from 'react';
import type { Metadata } from 'next';
import { ConsoleOverviewAndRunsView } from '@/components/console/ConsoleOverviewAndRunsView';

export const metadata: Metadata = {
  title: '控制台 · 待验收与申诉',
};

export default function ZhConsoleReviewPage(): React.JSX.Element {
  return <ConsoleOverviewAndRunsView locale="zh" mode="review" />;
}
