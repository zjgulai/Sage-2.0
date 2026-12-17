import React from 'react';
import Link from 'next/link';
import { StoreShell } from '@/components/shell/StoreShell';
import { HairlineCard } from '@/components/ui/Primitives';

export default function NotFoundPage(): React.JSX.Element {
  return (
    <StoreShell locale="zh">
      <HairlineCard className="mx-auto max-w-xl p-8 text-center">
        <div className="font-mono text-sm text-on-surface-muted tabular-nums">
          404
        </div>
        <h1 className="mt-2 text-xl font-semibold text-on-surface">
          未找到请求的页面
        </h1>
        <p className="mt-2 text-sm text-on-surface-muted">
          该路径不存在或已移动，可返回能力发现目录或提交能力缺口反馈。
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link
            href="/"
            className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            返回发现目录
          </Link>
          <Link
            href="/gap/"
            className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-5 text-xs font-medium text-on-surface"
          >
            前往缺口反馈
          </Link>
        </div>
      </HairlineCard>
    </StoreShell>
  );
}
