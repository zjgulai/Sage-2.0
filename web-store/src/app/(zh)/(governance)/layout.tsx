import React from 'react';
import { GovernanceSubNav } from '@/components/shell/SubNavBars';

export default function ZhGovernanceLayout({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  return (
    <div>
      <GovernanceSubNav locale="zh" />
      {children}
    </div>
  );
}
