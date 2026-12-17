import React from 'react';
import type { Metadata } from 'next';
import { DeviceAuthView } from '@/components/device/DeviceAuthView';

export const metadata: Metadata = {
  title: '设备码授权与开发者接入',
};

export default function ZhDevicePage(): React.JSX.Element {
  return <DeviceAuthView locale="zh" />;
}
