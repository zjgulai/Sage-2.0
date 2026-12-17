import React from 'react';
import type { Metadata } from 'next';
import { GapFeedbackPageView } from '@/components/gap/GapFeedbackPageView';

export const metadata: Metadata = {
  title: '缺口反馈与评估台账',
};

export default function ZhGapPage(): React.JSX.Element {
  return <GapFeedbackPageView locale="zh" />;
}
