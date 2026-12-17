import React from 'react';
import type { Metadata } from 'next';
import { ConsoleUsageAndKeysView } from '@/components/console/ConsoleUsageAndKeysView';

export const metadata: Metadata = {
  title: 'Console · Usage Ledger',
};

export default function EnConsoleUsagePage(): React.JSX.Element {
  return <ConsoleUsageAndKeysView locale="en" mode="usage" />;
}
