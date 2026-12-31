import type { Metadata, Viewport } from "next";
import { MotionProvider } from "@/components/motion/motion-provider";
import { MotionRuntime } from "@/components/motion/motion-runtime";
import { LangProvider } from "@/lib/i18n";
import "../globals.css";
import "../motion.css";

const SITE_TITLE_EN = "Sage · Your AI Team for Cross-Border Business";
const SITE_DESCRIPTION_EN =
  "Sage is the AI team for global commerce brands: 53 open expert seats and a 102-seat expansion blueprint across 10 core business scenarios, research, cross-check and deliver sourced business conclusions, and nothing runs without your approval.";

export const metadata: Metadata = {
  metadataBase: new URL("https://sagegogo.com"),
  robots: {
    index: true,
    follow: true,
  },
  alternates: {
    canonical: "https://sagegogo.com/index-en.html",
    languages: {
      "zh-CN": "https://sagegogo.com/",
      en: "https://sagegogo.com/index-en.html",
      "x-default": "https://sagegogo.com/",
    },
  },
  title: SITE_TITLE_EN,
  description: SITE_DESCRIPTION_EN,
  icons: {
    icon: "/assets/favicon.svg",
  },
  openGraph: {
    type: "website",
    locale: "en_US",
    siteName: "Sage",
    title: SITE_TITLE_EN,
    description: SITE_DESCRIPTION_EN,
    url: "https://sagegogo.com/index-en.html",
    images: [
      {
        url: "https://sagegogo.com/assets/og/sage-share.jpg",
        width: 1200,
        height: 630,
        alt: SITE_TITLE_EN,
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE_EN,
    description: SITE_DESCRIPTION_EN,
    images: ["https://sagegogo.com/assets/og/sage-share.jpg"],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#030408",
};

const structuredDataEn = {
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
      inLanguage: "en",
      url: "https://sagegogo.com/index-en.html",
      image: "https://sagegogo.com/assets/og/sage-share.jpg",
      description: SITE_DESCRIPTION_EN,
      publisher: {
        "@id": "https://sagegogo.com/#organization",
      },
    },
  ],
};

export default function EnRootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body id="top" className="min-h-screen bg-background text-foreground antialiased">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredDataEn) }}
        />
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2.5 focus:text-sm focus:font-medium focus:text-primary-foreground"
        >
          Skip to content
        </a>
        <MotionProvider>
          <LangProvider initialLang="en">{children}</LangProvider>
        </MotionProvider>
        <MotionRuntime />
      </body>
    </html>
  );
}
