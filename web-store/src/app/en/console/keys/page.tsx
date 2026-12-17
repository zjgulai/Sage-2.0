import React from 'react';
import type { Metadata } from 'next';
import { ConsoleUsageAndKeysView } from '@/components/console/ConsoleUsageAndKeysView';

export const metadata: Metadata = {
  title: 'Console · API Keys',
};

export default function EnConsoleKeysPage(): React.JSX.Element {
  return <ConsoleUsageAndKeysView locale="en" mode="keys" />;
}
