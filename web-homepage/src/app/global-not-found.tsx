import type { Metadata } from "next";
import NotFound from "./(zh)/not-found";
import "./globals.css";

export const metadata: Metadata = {
  title: "404 · Sage",
  robots: { index: false, follow: false },
};

export default function GlobalNotFound() {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen bg-hero-bg text-hero-fg antialiased">
        <NotFound />
      </body>
    </html>
  );
}
