import React from 'react';
import type { Metadata } from 'next';
import '@/styles/tokens.css';

export const metadata: Metadata = {
  title: {
    default: 'Sage 能力市场',
    template: '%s · Sage',
  },
  description: '按可核验交付结果计费的跨境经营能力市场',
  robots: {
    index: false,
    follow: false,
  },
};

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('sage-store-theme')||'system';var d=t==='dark'||(t==='system'&&window.matchMedia('(prefers-color-scheme: dark)').matches);if(d){document.documentElement.classList.add('dark');}}catch(e){}})();`;

export default function RootLayout({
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
