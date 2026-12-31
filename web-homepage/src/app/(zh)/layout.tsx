import type { Metadata, Viewport } from "next";
import { MotionProvider } from "@/components/motion/motion-provider";
import { MotionRuntime } from "@/components/motion/motion-runtime";
import { LangProvider } from "@/lib/i18n";
import "../globals.css";
import "../motion.css";

const SITE_TITLE = "Sage · 出海生意，交给 AI 团队";
const SITE_DESCRIPTION =
  "Sage 是面向出海品牌的 AI 团队：当前开放 53 席岗位专家 / 102 席扩编蓝图，覆盖 10 大经营场景，分头研究、交叉复核，交付有出处的经营结论，执行经你批准。";

export const metadata: Metadata = {
  metadataBase: new URL("https://sagegogo.com"),
  robots: {
    index: true,
    follow: true,
  },
  alternates: {
    canonical: "https://sagegogo.com/",
    languages: {
      "zh-CN": "https://sagegogo.com/",
      en: "https://sagegogo.com/index-en.html",
      "x-default": "https://sagegogo.com/",
    },
  },
  title: SITE_TITLE,
  description: SITE_DESCRIPTION,
  icons: {
    icon: "/assets/favicon.svg",
  },
  openGraph: {
    type: "website",
    locale: "zh_CN",
    siteName: "Sage",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    url: "https://sagegogo.com/",
    images: [
      {
        url: "https://sagegogo.com/assets/og/sage-share.jpg",
        width: 1200,
        height: 630,
        alt: SITE_TITLE,
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: ["https://sagegogo.com/assets/og/sage-share.jpg"],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#030408",
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "https://sagegogo.com/#organization",
      name: "Sage",
      legalName: "深圳市众妙之门科技有限公司",
      url: "https://sagegogo.com/",
      logo: "https://sagegogo.com/assets/brand/sage-logo-product.svg",
    },
    {
      "@type": "SoftwareApplication",
      "@id": "https://sagegogo.com/#software",
      name: "Sage",
      applicationCategory: "BusinessApplication",
      operatingSystem: "macOS, Web",
      inLanguage: "zh-CN",
      url: "https://sagegogo.com/",
      image: "https://sagegogo.com/assets/og/sage-share.jpg",
      description: SITE_DESCRIPTION,
      publisher: {
        "@id": "https://sagegogo.com/#organization",
      },
    },
  ],
};

export default function ZhRootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body id="top" className="min-h-screen bg-background text-foreground antialiased">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }}
        />
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2.5 focus:text-sm focus:font-medium focus:text-primary-foreground"
        >
          跳转到正文
        </a>
        <MotionProvider>
          <LangProvider initialLang="zh">{children}</LangProvider>
        </MotionProvider>
        <MotionRuntime />
      </body>
    </html>
  );
}
