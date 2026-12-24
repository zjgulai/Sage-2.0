import type { Locale } from './i18n.ts';

export function formatCreditsText(amount: number): string {
  const safe = Number.isFinite(amount) ? amount : 0;
  const formatted = safe.toLocaleString('en-US');
  return safe === 0 ? '0 credit' : `${formatted} credits`;
}

export function formatExecutionContextLabel(
  context: string,
  locale: Locale,
): string {
  if (context === 'matter_linked') {
    return locale === 'en' ? 'Matter-linked' : '已关联事项';
  }
  if (context === 'standalone') {
    return locale === 'en' ? 'Independent retention' : '独立留存';
  }
  return context || (locale === 'en' ? 'Independent retention' : '独立留存');
}

export function formatRunStateLabel(state: string, locale: Locale): string {
  if (locale === 'en') {
    return state.replaceAll('_', ' ');
  }
  const labels: Readonly<Record<string, string>> = {
    queued: '排队中',
    running: '运行中',
    stopping: '停止中',
    stopped: '已停止',
    delivered: '已交付',
    accepted: '已验收',
    cancelled: '已取消',
    failed: '失败',
    done: '已完成',
    completed: '已完成',
    ok: '已完成',
    pending: '待处理',
    processing: '处理中',
  };
  return labels[state] ?? '进行中';
}
