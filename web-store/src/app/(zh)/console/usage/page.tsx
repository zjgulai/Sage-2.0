import React from 'react';
import type { Metadata } from 'next';
import { ConsoleUsageAndKeysView } from '@/components/console/ConsoleUsageAndKeysView';

export const metadata: Metadata = {
  title: '控制台 · 用量明细',
};

export default function ZhConsoleUsagePage(): React.JSX.Element {
  return <ConsoleUsageAndKeysView locale="zh" mode="usage" />;
}
