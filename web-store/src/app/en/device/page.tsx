import React from 'react';
import type { Metadata } from 'next';
import { DeviceAuthView } from '@/components/device/DeviceAuthView';

export const metadata: Metadata = {
  title: 'Device Code Auth & Developer Docs',
};

export default function EnDevicePage(): React.JSX.Element {
  return <DeviceAuthView locale="en" />;
}
