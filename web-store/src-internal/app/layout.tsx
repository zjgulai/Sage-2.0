import React from 'react';
import type { Metadata } from 'next';
import '@/styles/tokens.css';

export const metadata: Metadata = {
  title: 'Sage Store · 内部供给评审台',
  description: '非公开内部三权分离与五道硬门供给准入评审工作台',
  robots: {
    index: false,
    follow: false,
  },
};

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('sage-store-theme')||'system';var d=t==='dark'||(t==='system'&&window.matchMedia('(prefers-color-scheme: dark)').matches);if(d){document.documentElement.classList.add('dark');}}catch(e){}})();`;

export default function InternalRootLayout({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
