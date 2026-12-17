import React from 'react';
import type { Metadata } from 'next';
import { ConsoleUsageAndKeysView } from '@/components/console/ConsoleUsageAndKeysView';

export const metadata: Metadata = {
  title: '控制台 · API Key 管理',
};

export default function ZhConsoleKeysPage(): React.JSX.Element {
  return <ConsoleUsageAndKeysView locale="zh" mode="keys" />;
}
