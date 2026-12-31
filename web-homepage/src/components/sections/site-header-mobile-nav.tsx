"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import type { NavProductItem, NavWorkbenchProduct } from "@/data/sage-data";
import { pageHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

interface SiteHeaderMobileNavProps {
  isEn: boolean;
  isLightNav: boolean;
  appItem?: NavProductItem;
  storeInfo: { name: string; role: string };
  workbenchProducts: NavWorkbenchProduct[];
  webTag: string;
  langToggleHref: string;
  langToggleAria: string;
  toolLinkClass: string;
  globeGlyph: React.ReactNode;
  isAuthenticated: boolean;
  userLabel: string;
  profileUrl: string;
  storeUrl: string;
  billingUrl: string;
  downloadUrl: string;
  authUrl: string;
  loggingOut: boolean;
  logoutError: string | null;
  onClose: () => void;
  onLogout: () => void;
}

export function SiteHeaderMobileNav({
  isEn,
  isLightNav,
  appItem,
  storeInfo,
  workbenchProducts,
  webTag,
  langToggleHref,
  langToggleAria,
  toolLinkClass,
  globeGlyph,
  isAuthenticated,
  userLabel,
  profileUrl,
  storeUrl,
  billingUrl,
  downloadUrl,
  authUrl,
  loggingOut,
  logoutError,
  onClose,
  onLogout,
}: SiteHeaderMobileNavProps) {
  return (
    <nav
      id="mobile-nav"
      aria-label={isEn ? "Mobile navigation" : "移动端导航"}
      className={cn(
        "max-h-[calc(100svh-64px)] overflow-y-auto px-5 py-4 lg:hidden",
        isLightNav
          ? "border-t border-border bg-background/95 text-foreground backdrop-blur-xl"
          : "atmospheric-glass-ocean-scrolled border-x-0 border-b-0 text-hero-fg",
      )}
    >
      <div className="flex flex-col gap-1">
        <div className="px-3 pb-1 pt-1 text-micro font-semibold opacity-80">
          {isEn ? "Products" : "产品"}
        </div>
        {appItem ? (
          <a
            href={downloadUrl}
            onClick={onClose}
            className="flex min-h-11 items-center justify-between rounded-md px-3 text-base font-medium"
          >
            <span>{appItem.name}</span>
            <span className="text-micro opacity-80">{appItem.role}</span>
          </a>
        ) : null}
        <a
          href={storeUrl}
          onClick={onClose}
          className="flex min-h-11 items-center justify-between rounded-md px-3 text-base font-medium"
        >
          <span>{storeInfo.name}</span>
          <span
            className={cn(
              "rounded-sm px-1.5 py-0.5 text-micro font-medium",
              isLightNav
                ? "bg-surface-elevated text-muted-foreground"
                : "bg-hero-surface text-hero-silver",
            )}
          >
            {webTag}
          </span>
        </a>
        <div className="mt-1 px-3 pb-1 pt-2 text-micro font-semibold opacity-80">
          {isEn ? "Workbench" : "工作台"}
        </div>
        <div className="flex flex-wrap gap-1.5 px-3 pb-2">
          {workbenchProducts.map((wp) => (
            <span
              key={wp.name}
              aria-disabled="true"
              className={cn(
                "cursor-default select-none rounded-md border px-2.5 py-1 text-caption font-medium",
                isLightNav
                  ? "border-border bg-surface-subtle text-foreground"
                  : "border-hero-silver/20 bg-hero-surface text-hero-fg",
              )}
            >
              {wp.name}
            </span>
          ))}
        </div>
        <div className="mt-1 border-t border-current/10 px-3 pb-1 pt-3 text-micro font-semibold opacity-80">
          {isEn ? "Explore Sage" : "了解 Sage"}
        </div>
        <a
          href={pageHref("team", isEn)}
          onClick={onClose}
          className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
        >
          {isEn ? "AI Team" : "AI 团队"}
        </a>
        <a
          href={pageHref("enterprise", isEn)}
          onClick={onClose}
          className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
        >
          {isEn ? "Enterprise" : "企业服务"}
        </a>
        <a
          href={pageHref("pricing", isEn)}
          onClick={onClose}
          className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
        >
          {isEn ? "Pricing" : "价格"}
        </a>
        <a
          href={pageHref("docs", isEn)}
          onClick={onClose}
          className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
        >
          {isEn ? "Docs" : "文档"}
        </a>
        <div className="flex min-h-11 items-center justify-between rounded-md px-3">
          <span className="text-base font-medium opacity-90">
            {isEn ? "Language" : "语言"}
          </span>
          <a
            href={langToggleHref}
            data-lang-toggle="true"
            aria-label={langToggleAria}
            className={toolLinkClass}
          >
            {globeGlyph}
            <span data-lang-label>{isEn ? "EN" : "中文"}</span>
          </a>
        </div>
        {isAuthenticated ? (
          <>
            <div className="mt-1 border-t border-current/10 px-3 pb-1 pt-3 text-micro font-semibold opacity-80">
              {isEn ? "Account" : "账户"}
            </div>
            <a
              href={profileUrl}
              data-auth-user="true"
              onClick={onClose}
              className="flex min-h-11 items-center justify-between rounded-md px-3 text-base font-semibold"
            >
              <span className="truncate">{userLabel}</span>
              <span className="text-micro font-normal opacity-80">
                {isEn ? "Personal Settings" : "个人设置"}
              </span>
            </a>
            <a
              href={storeUrl}
              onClick={onClose}
              className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
            >
              Sage Store
            </a>
            <a
              href={billingUrl}
              onClick={onClose}
              className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
            >
              {isEn ? "Billing" : "订阅与账单"}
            </a>
            <button
              type="button"
              disabled={loggingOut}
              onClick={onLogout}
              className="flex min-h-11 items-center rounded-md px-3 text-left text-base font-medium cursor-pointer disabled:opacity-60"
            >
              {loggingOut
                ? isEn
                  ? "Signing out…"
                  : "正在退出…"
                : isEn
                  ? "Sign Out"
                  : "退出登录"}
            </button>
            {logoutError ? (
              <p
                role="alert"
                className={cn(
                  "px-3 py-1 text-sm",
                  isLightNav ? "text-signal-risk" : "text-signal-risk-bright",
                )}
              >
                {logoutError}
              </p>
            ) : null}
          </>
        ) : (
          <a
            href={authUrl}
            onClick={onClose}
            className="flex min-h-11 items-center rounded-md px-3 text-base font-medium"
          >
            {isEn ? "Sign In" : "登录"}
          </a>
        )}
        <div className="pt-2">
          <Button asChild variant="primary" className="w-full">
            <a href={downloadUrl}>{isEn ? "Download" : "下载 Sage"}</a>
          </Button>
        </div>
      </div>
    </nav>
  );
}
