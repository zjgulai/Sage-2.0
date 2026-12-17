import React from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import { SHELL_MESSAGES } from '@/locales/shell.messages';

export function LegalIcpFooter({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(SHELL_MESSAGES, locale);

  return (
    <footer className="mt-auto border-t border-border bg-surface-soft">
      <div className="mx-auto flex max-w-[1360px] flex-col gap-3 px-4 py-6 text-xs text-on-surface-muted sm:flex-row sm:items-center sm:justify-between sm:px-10 lg:px-14">
        <div className="flex flex-wrap items-center gap-4">
          <span className="font-medium text-on-surface">Sage</span>
          <span>{dict.footer.tagline}</span>
        </div>

        <p className="sage-legal flex flex-wrap items-center gap-4 text-xs text-on-surface-muted">
          <a href={dict.footer.mainSiteHref} className="hover:text-on-surface">
            {dict.footer.mainSite}
          </a>
          <a href={dict.footer.privacyHref} className="hover:text-on-surface">
            {dict.footer.privacy}
          </a>
          <a href={dict.footer.termsHref} className="hover:text-on-surface">
            {dict.footer.terms}
          </a>
          <span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>
          <a
            href="https://beian.miit.gov.cn/"
            target="_blank"
            rel="noopener noreferrer"
            lang="zh-CN"
            className="tabular-nums hover:text-on-surface"
          >
            粤ICP备2026173751号
          </a>
        </p>
      </div>
    </footer>
  );
}
