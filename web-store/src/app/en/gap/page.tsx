import React from 'react';
import type { Metadata } from 'next';
import { GapFeedbackPageView } from '@/components/gap/GapFeedbackPageView';

export const metadata: Metadata = {
  title: 'Gap Feedback & Public Ledger',
};

export default function EnGapPage(): React.JSX.Element {
  return <GapFeedbackPageView locale="en" />;
}
