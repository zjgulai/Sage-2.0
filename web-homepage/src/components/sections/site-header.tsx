"use client";

import * as React from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { SiteHeaderMobileNav } from "@/components/sections/site-header-mobile-nav";
import { AppIcon } from "@/components/ui/app-icon";
import { Button } from "@/components/ui/button";
import {
  NAV_PRODUCT_ITEMS,
  NAV_STORE,
  NAV_WORKBENCH_PRODUCTS,
  type NavProductItem,
} from "@/data/sage-data";
import {
  NAV_PRODUCT_ITEMS_EN,
  NAV_STORE_EN,
  NAV_WORKBENCH_PRODUCTS_EN,
} from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";
import { authHref, pageHref, storeHref } from "@/lib/routes";
import {
  fetchAuthSession,
  logoutAuthSession,
  type AuthSessionState,
} from "@/lib/session";
import { cn } from "@/lib/utils";

function GlobeGlyph() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle cx="12" cy="12" r="10" />
      <path d="M2 12h20" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  );
}

export function SiteHeader() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const [isLightNav, setIsLightNav] = React.useState(false);
  const [productOpen, setProductOpen] = React.useState(false);
  const [accountOpen, setAccountOpen] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [session, setSession] = React.useState<AuthSessionState | null>(null);
  const [loggingOut, setLoggingOut] = React.useState(false);
  const [logoutError, setLogoutError] = React.useState<string | null>(null);

  const headerRef = React.useRef<HTMLElement>(null);
  const navRef = React.useRef<HTMLElement>(null);
  const accountRef = React.useRef<HTMLDivElement>(null);
  const productTriggerRef = React.useRef<HTMLButtonElement>(null);
  const accountTriggerRef = React.useRef<HTMLButtonElement>(null);
  const prefersReducedMotion = useReducedMotion();

  React.useEffect(() => {
    const controller = new AbortController();
    void fetchAuthSession(controller.signal).then((next) => {
      if (!controller.signal.aborted && next) {
        setSession(next);
      }
    });
    return () => controller.abort();
  }, []);

  React.useEffect(() => {
    const heroEl = document.getElementById("hero");
    if (!heroEl) return;

    let frame = 0;
    const updateNavTone = () => {
      frame = 0;
      const rect = heroEl.getBoundingClientRect();
      const navBottom = headerRef.current?.offsetHeight ?? 76;
      setIsLightNav(rect.bottom <= navBottom + 24);
    };

    const onScroll = () => {
      if (!frame) {
        frame = window.requestAnimationFrame(updateNavTone);
      }
    };

    updateNavTone();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (productOpen) {
          setProductOpen(false);
          productTriggerRef.current?.focus();
        }
        if (accountOpen) {
          setAccountOpen(false);
          accountTriggerRef.current?.focus();
        }
        setMobileOpen(false);
      }
    };

    const onPointerDown = (event: MouseEvent) => {
      const target = event.target as Node;
      if (navRef.current && !navRef.current.contains(target)) {
        setProductOpen(false);
      }
      if (accountRef.current && !accountRef.current.contains(target)) {
        setAccountOpen(false);
      }
    };

    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [productOpen, accountOpen]);

  const handleSelectProduct = (item: NavProductItem) => {
    setProductOpen(false);
    if (item.archFocus === "sage-app") {
      window.dispatchEvent(
        new CustomEvent("sage:select-ecosystem-layer", {
          detail: item.archFocus,
        }),
      );
    }
  };

  const handleLogout = async () => {
    if (loggingOut) return;
    setLoggingOut(true);
    setLogoutError(null);
    try {
      const { logoutUrl } = await logoutAuthSession(session?.csrf_token);
      if (logoutUrl) {
        window.location.assign(logoutUrl);
      } else {
        window.location.reload();
      }
    } catch {
      setLogoutError(
        isEn
          ? "Sign-out could not be confirmed. Please try again."
          : "退出登录未能确认，请重试。",
      );
      setLoggingOut(false);
    }
  };

  const isAuthenticated = Boolean(session?.authenticated && session.user?.id);
  const userLabel =
    session?.user?.display_name?.trim() ||
    session?.user?.masked_identifier?.trim() ||
    (isEn ? "My Account" : "我的账户");

  const productItems = isEn ? NAV_PRODUCT_ITEMS_EN : NAV_PRODUCT_ITEMS;
  const storeInfo = isEn ? NAV_STORE_EN : NAV_STORE;
  const workbenchProducts = isEn ? NAV_WORKBENCH_PRODUCTS_EN : NAV_WORKBENCH_PRODUCTS;
  const appItem = productItems[0];
  const webTag = isEn ? "Web" : "网页端";
  const langToggleHref = isEn ? "/" : "/index-en.html";
  const langToggleAria = isEn ? "切换为中文" : "Switch to English";
  const profileUrl = pageHref("profile", isEn);
  const storeUrl = storeHref(isEn);
  const billingUrl = pageHref("billing", isEn);
  const downloadUrl = pageHref("download", isEn);
  const authUrl = authHref(isEn);

  const navLinkClass = cn(
    "inline-flex min-h-11 items-center rounded-md px-2.5 text-sm font-medium whitespace-nowrap transition-[background-color,color] duration-150 xl:px-3.5",
    isLightNav
      ? "text-foreground hover:bg-surface-subtle hover:text-primary"
      : "text-hero-fg/90 hover:bg-[var(--hero-glass)] hover:text-hero-fg",
  );

  const toolLinkClass = cn(
    "inline-flex min-h-10 shrink-0 items-center gap-1.5 rounded-md border-0 bg-transparent px-2.5 text-sm font-medium whitespace-nowrap transition-[background-color,color] duration-150",
    isLightNav
      ? "text-foreground hover:bg-surface-subtle hover:text-primary"
      : "text-hero-fg/90 hover:bg-[var(--hero-glass)] hover:text-hero-fg",
  );

  return (
    /* Backdrop blur lives on an isolated sibling layer below so Chromium never creates
       a parent Backdrop Root that disables backdrop-filter inside #nav-product-menu. */
    <header
      ref={headerRef}
      data-dark-nav={!isLightNav ? "true" : undefined}
      className={cn(
        "fixed inset-x-0 top-0 z-40 transition-colors duration-200 ease-out",
        isLightNav ? "text-foreground" : "text-hero-fg",
      )}
    >
      <div
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute inset-0 -z-10 transition-[background-color,border-color] duration-200 ease-out backdrop-blur-xl",
          isLightNav
            ? "border-b border-border/80 bg-[var(--light-nav-bg)]"
            : "site-topbar-dark",
        )}
      />

      <div className="mx-auto grid h-16 max-w-[1260px] grid-cols-[1fr_auto] items-center gap-4 px-5 lg:h-[76px] lg:grid-cols-[1fr_auto_1fr] lg:px-8">
        <a
          href="#top"
          aria-label={isEn ? "Sage Home" : "Sage 首页"}
          className="inline-flex min-h-11 items-center justify-self-start rounded-md"
        >
          <img
            src={
              isLightNav
                ? "/assets/brand/sage-logo-product.svg"
                : "/assets/brand/sage-logo-website.svg"
            }
            alt="Sage"
            width={102}
            height={44}
            className="block h-10 w-auto object-contain"
          />
        </a>

        <nav
          ref={navRef}
          aria-label={isEn ? "Primary navigation" : "主导航"}
          onBlur={(event) => {
            if (
              productOpen &&
              navRef.current &&
              !navRef.current.contains(event.relatedTarget as Node)
            ) {
              setProductOpen(false);
            }
          }}
          className="relative hidden items-center gap-0.5 xl:gap-1 lg:flex"
        >
          <button
            ref={productTriggerRef}
            type="button"
            aria-expanded={productOpen}
            aria-controls={productOpen ? "nav-product-menu" : undefined}
            onClick={() => setProductOpen((prev) => !prev)}
            className={cn(
              "inline-flex min-h-11 items-center gap-1 rounded-md px-2.5 text-sm font-medium whitespace-nowrap transition-[background-color,color] duration-150 cursor-pointer xl:gap-1.5 xl:px-3.5",
              isLightNav
                ? productOpen
                  ? "bg-surface-subtle text-primary"
                  : "text-foreground hover:bg-surface-subtle hover:text-primary"
                : productOpen
                  ? "bg-[var(--hero-glass)] text-hero-fg"
                  : "text-hero-fg/90 hover:bg-[var(--hero-glass)] hover:text-hero-fg",
            )}
          >
            <span>{isEn ? "Products" : "产品"}</span>
            <AppIcon
              name="chevron-down"
              size={16}
              className={cn(
                "transition-transform duration-200",
                productOpen && "rotate-180",
              )}
            />
          </button>

          <AnimatePresence>
            {productOpen ? (
              <motion.div
                id="nav-product-menu"
                role="region"
                aria-label={isEn ? "Sage Products" : "Sage 产品"}
                initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReducedMotion ? undefined : { opacity: 0, y: 6 }}
                transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
                className={cn(
                  "absolute left-1/2 top-[calc(100%+14px)] z-50 w-[720px] -translate-x-1/2 rounded-xl p-4 backdrop-blur-2xl backdrop-saturate-150",
                  isLightNav
                    ? "surface-sheet-optical bg-background/95 text-foreground shadow-xl"
                    : "atmospheric-glass-ocean text-hero-fg",
                )}
              >
                <div className="grid grid-cols-[minmax(0,0.9fr)_minmax(0,1.35fr)] gap-4">
                  {/* Left: Core Platforms */}
                  <div className="min-w-0">
                    <div
                      className={cn(
                        "mb-2 px-2.5 text-micro font-semibold tracking-wide",
                        isLightNav ? "text-muted-foreground" : "text-hero-silver/80",
                      )}
                    >
                      {isEn ? "Platforms & Store" : "平台与商店"}
                    </div>
                    <div className="flex flex-col gap-1.5">
                      {appItem ? (
                        <a
                          href={downloadUrl}
                          onClick={() => handleSelectProduct(appItem)}
                          className={cn(
                            "group flex items-center gap-3 rounded-lg px-2.5 py-2.5 transition-[background-color,color] duration-150",
                            isLightNav
                              ? "text-foreground hover:bg-primary-soft hover:text-primary"
                              : "text-hero-fg hover:bg-[var(--glass-ocean-hover)]",
                          )}
                        >
                          <span
                            className={cn(
                              "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border transition-colors",
                              isLightNav
                                ? "border-primary/25 bg-primary-soft text-primary"
                                : "border-hero-silver/25 bg-primary/25 text-hero-fg",
                            )}
                          >
                            <AppIcon name={appItem.icon} size={16} />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="flex items-center gap-2 whitespace-nowrap">
                              <span
                                className={cn(
                                  "text-sm font-semibold transition-colors",
                                  isLightNav
                                    ? "text-foreground group-hover:text-primary"
                                    : "text-hero-fg",
                                )}
                              >
                                {appItem.name}
                              </span>
                            </span>
                            <span
                              className={cn(
                                "mt-0.5 block text-micro font-medium",
                                isLightNav ? "text-muted-foreground" : "text-hero-silver/80",
                              )}
                            >
                              {appItem.role}
                            </span>
                          </span>
                          <AppIcon
                            name="arrow-right"
                            size={14}
                            className={cn(
                              "shrink-0 transition-transform duration-150 group-hover:translate-x-0.5",
                              isLightNav ? "text-primary" : "text-hero-silver",
                            )}
                          />
                        </a>
                      ) : null}

                      <a
                        href={storeUrl}
                        onClick={() => setProductOpen(false)}
                        className={cn(
                          "group flex items-center gap-3 rounded-lg px-2.5 py-2.5 transition-[background-color,color] duration-150",
                          isLightNav
                            ? "text-foreground hover:bg-primary-soft hover:text-primary"
                            : "text-hero-fg hover:bg-[var(--glass-ocean-hover)]",
                        )}
                      >
                        <span
                          className={cn(
                            "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border transition-colors",
                            isLightNav
                              ? "border-primary/25 bg-primary-soft text-primary"
                              : "border-hero-silver/25 bg-primary/25 text-hero-fg",
                          )}
                        >
                          <AppIcon name="store" size={16} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-2 whitespace-nowrap">
                            <span
                              className={cn(
                                "text-sm font-semibold transition-colors",
                                isLightNav
                                  ? "text-foreground group-hover:text-primary"
                                  : "text-hero-fg",
                              )}
                            >
                              {storeInfo.name}
                            </span>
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
                          </span>
                          <span
                            className={cn(
                              "mt-0.5 block text-micro font-medium",
                              isLightNav ? "text-muted-foreground" : "text-hero-silver/80",
                            )}
                          >
                            {storeInfo.role}
                          </span>
                        </span>
                        <AppIcon
                          name="arrow-right"
                          size={14}
                          className={cn(
                            "shrink-0 transition-transform duration-150 group-hover:translate-x-0.5",
                            isLightNav ? "text-primary" : "text-hero-silver",
                          )}
                        />
                      </a>
                    </div>
                  </div>

                  {/* Right: 6 Workbench Products (non-clickable) */}
                  <div
                    className={cn(
                      "min-w-0 border-l pl-4",
                      isLightNav ? "border-border" : "border-hero-silver/15",
                    )}
                  >
                    <div className="mb-2 flex items-center gap-2 px-2">
                      <span
                        className={cn(
                          "text-micro font-semibold tracking-wide",
                          isLightNav ? "text-muted-foreground" : "text-hero-silver/80",
                        )}
                      >
                        {isEn ? "Workbench" : "工作台"}
                      </span>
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
                    </div>
                    <div className="grid grid-cols-2 gap-1">
                      {workbenchProducts.map((wp) => (
                        <div
                          key={wp.name}
                          aria-disabled="true"
                          className="flex cursor-default select-none items-center gap-2.5 rounded-lg px-2 py-2"
                        >
                          <span
                            className={cn(
                              "flex h-7 w-7 shrink-0 items-center justify-center rounded-md border",
                              isLightNav
                                ? "border-primary/15 bg-primary-soft text-primary"
                                : "border-hero-silver/20 bg-hero-surface/90 text-hero-silver",
                            )}
                          >
                            <AppIcon name={wp.icon} size={14} />
                          </span>
                          <span
                            className={cn(
                              "truncate text-sm font-medium",
                              isLightNav ? "text-foreground" : "text-hero-fg",
                            )}
                          >
                            {wp.name}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                <div
                  className={cn(
                    "my-3 h-px w-full",
                    isLightNav ? "bg-border" : "bg-hero-silver/20",
                  )}
                  aria-hidden="true"
                />

                <div
                  className={cn(
                    "rounded-lg px-3 py-2 text-caption",
                    isLightNav
                      ? "bg-surface-subtle text-muted-foreground"
                      : "bg-hero-surface/70 text-hero-muted",
                  )}
                >
                  {isEn
                    ? "Web workbench and Sage Store unlock with your plan—one account, data layer, and permission set."
                    : "工作台和商店随订阅开通，账号、数据、权限三端通用。"}
                </div>
              </motion.div>
            ) : null}
          </AnimatePresence>

          <a href={pageHref("team", isEn)} className={navLinkClass}>
            {isEn ? "AI Team" : "AI 团队"}
          </a>
          <a href={pageHref("enterprise", isEn)} className={navLinkClass}>
            {isEn ? "Enterprise" : "企业服务"}
          </a>
          <a href={pageHref("pricing", isEn)} className={navLinkClass}>
            {isEn ? "Pricing" : "价格"}
          </a>
          <a href={pageHref("docs", isEn)} className={navLinkClass}>
            {isEn ? "Docs" : "文档"}
          </a>
        </nav>

        <div className="flex items-center justify-self-end gap-2">
          <a
            href={langToggleHref}
            data-lang-toggle="true"
            aria-label={langToggleAria}
            className={toolLinkClass}
          >
            <GlobeGlyph />
            <span data-lang-label>{isEn ? "EN" : "中文"}</span>
          </a>

          {isAuthenticated ? (
            <div
              ref={accountRef}
              onBlur={(event) => {
                if (
                  accountOpen &&
                  accountRef.current &&
                  !accountRef.current.contains(event.relatedTarget as Node)
                ) {
                  setAccountOpen(false);
                }
              }}
              className="relative hidden items-center sm:inline-flex"
            >
              <div
                className={cn(
                  "inline-flex items-center rounded-md border",
                  isLightNav
                    ? "border-border bg-surface-subtle/60"
                    : "border-[var(--glass-ocean-border)] bg-[var(--hero-glass)]",
                )}
              >
                <a
                  href={profileUrl}
                  data-auth-user="true"
                  title={userLabel}
                  className={cn(
                    "inline-flex min-h-10 max-w-[148px] items-center gap-1.5 rounded-l-md px-2.5 text-sm font-medium transition-colors",
                    isLightNav
                      ? "text-foreground hover:text-primary"
                      : "text-hero-fg hover:text-ai-cyan-glow",
                  )}
                >
                  <AppIcon name="user" size={14} className="shrink-0 opacity-80" />
                  <span className="truncate">{userLabel}</span>
                </a>
                <button
                  ref={accountTriggerRef}
                  type="button"
                  aria-haspopup="menu"
                  aria-expanded={accountOpen}
                  aria-controls={accountOpen ? "nav-account-menu" : undefined}
                  aria-label={isEn ? "Account menu" : "账户菜单"}
                  onClick={() => setAccountOpen((prev) => !prev)}
                  className={cn(
                    "inline-flex h-10 w-8 items-center justify-center rounded-r-md border-l transition-colors cursor-pointer",
                    isLightNav
                      ? "border-border text-muted-foreground hover:bg-surface-subtle hover:text-primary"
                      : "border-hero-silver/20 text-hero-silver hover:bg-[var(--glass-ocean-hover)] hover:text-hero-fg",
                  )}
                >
                  <AppIcon
                    name="chevron-down"
                    size={14}
                    className={cn(
                      "transition-transform duration-150",
                      accountOpen && "rotate-180",
                    )}
                  />
                </button>
              </div>

              {accountOpen ? (
                <div
                  id="nav-account-menu"
                  role="menu"
                  aria-label={isEn ? "Account menu" : "账户菜单"}
                  className={cn(
                    "absolute right-0 top-[calc(100%+10px)] z-50 w-56 rounded-xl p-1.5 backdrop-blur-2xl",
                    isLightNav
                      ? "surface-sheet-optical bg-background/95 text-foreground shadow-xl"
                      : "atmospheric-glass-ocean text-hero-fg",
                  )}
                >
                  <a
                    role="menuitem"
                    href={profileUrl}
                    onClick={() => setAccountOpen(false)}
                    className={cn(
                      "flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-medium transition-colors",
                      isLightNav
                        ? "text-foreground hover:bg-primary-soft hover:text-primary"
                        : "text-hero-fg hover:bg-[var(--glass-ocean-hover)]",
                    )}
                  >
                    <AppIcon name="user" size={14} className="shrink-0 opacity-80" />
                    <span>{isEn ? "Personal Settings" : "个人设置"}</span>
                  </a>
                  <a
                    role="menuitem"
                    href={storeUrl}
                    onClick={() => setAccountOpen(false)}
                    className={cn(
                      "flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-medium transition-colors",
                      isLightNav
                        ? "text-foreground hover:bg-primary-soft hover:text-primary"
                        : "text-hero-fg hover:bg-[var(--glass-ocean-hover)]",
                    )}
                  >
                    <AppIcon name="store" size={14} className="shrink-0 opacity-80" />
                    <span>Sage Store</span>
                  </a>
                  <a
                    role="menuitem"
                    href={billingUrl}
                    onClick={() => setAccountOpen(false)}
                    className={cn(
                      "flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-medium transition-colors",
                      isLightNav
                        ? "text-foreground hover:bg-primary-soft hover:text-primary"
                        : "text-hero-fg hover:bg-[var(--glass-ocean-hover)]",
                    )}
                  >
                    <AppIcon name="credit-card" size={14} className="shrink-0 opacity-80" />
                    <span>{isEn ? "Billing" : "订阅与账单"}</span>
                  </a>
                  <div
                    aria-hidden="true"
                    className={cn(
                      "my-1 h-px w-full",
                      isLightNav ? "bg-border" : "bg-hero-silver/20",
                    )}
                  />
                  <button
                    type="button"
                    role="menuitem"
                    disabled={loggingOut}
                    onClick={handleLogout}
                    className={cn(
                      "flex min-h-10 w-full items-center gap-2.5 rounded-lg px-3 text-left text-sm font-medium transition-colors cursor-pointer disabled:cursor-wait disabled:opacity-60",
                      isLightNav
                        ? "text-foreground hover:bg-surface-subtle hover:text-signal-risk"
                        : "text-hero-fg hover:bg-[var(--glass-ocean-hover)] hover:text-signal-risk-bright",
                    )}
                  >
                    <AppIcon name="log-out" size={14} className="shrink-0 opacity-80" />
                    <span>
                      {loggingOut
                        ? isEn
                          ? "Signing out…"
                          : "正在退出…"
                        : isEn
                          ? "Sign Out"
                          : "退出登录"}
                    </span>
                  </button>
                  {logoutError ? (
                    <p
                      role="alert"
                      className={cn(
                        "mt-1 rounded-md px-3 py-1.5 text-xs",
                        isLightNav ? "text-signal-risk" : "text-signal-risk-bright",
                      )}
                    >
                      {logoutError}
                    </p>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : (
            <a
              href={authUrl}
              className={cn(
                "hidden min-h-10 items-center rounded-md px-2.5 text-sm font-medium whitespace-nowrap transition-[background-color,color] duration-150 sm:inline-flex",
                isLightNav
                  ? "text-foreground hover:bg-surface-subtle hover:text-primary"
                  : "text-hero-fg/90 hover:bg-[var(--hero-glass)] hover:text-hero-fg",
              )}
            >
              {isEn ? "Sign In" : "登录"}
            </a>
          )}

          <Button asChild variant="primary" size="nav" className="hidden h-10 whitespace-nowrap sm:inline-flex">
            <a href={downloadUrl}>{isEn ? "Download" : "下载 Sage"}</a>
          </Button>

          <button
            type="button"
            aria-label={
              mobileOpen
                ? isEn
                  ? "Close navigation menu"
                  : "关闭导航菜单"
                : isEn
                  ? "Open navigation menu"
                  : "打开导航菜单"
            }
            aria-expanded={mobileOpen}
            aria-controls={mobileOpen ? "mobile-nav" : undefined}
            onClick={() => setMobileOpen((prev) => !prev)}
            className={cn(
              "inline-flex h-11 w-11 items-center justify-center rounded-md border transition-[background-color,border-color] duration-150 lg:hidden cursor-pointer",
              isLightNav
                ? "border-border text-foreground hover:bg-surface-subtle"
                : "border-[var(--glass-ocean-border)] text-hero-fg hover:bg-[var(--hero-glass)]",
            )}
          >
            <AppIcon name={mobileOpen ? "x" : "menu"} size={20} />
          </button>
        </div>
      </div>

      {mobileOpen ? (
        <SiteHeaderMobileNav
          isEn={isEn}
          isLightNav={isLightNav}
          appItem={appItem}
          storeInfo={storeInfo}
          workbenchProducts={workbenchProducts}
          webTag={webTag}
          langToggleHref={langToggleHref}
          langToggleAria={langToggleAria}
          toolLinkClass={toolLinkClass}
          globeGlyph={<GlobeGlyph />}
          isAuthenticated={isAuthenticated}
          userLabel={userLabel}
          profileUrl={profileUrl}
          storeUrl={storeUrl}
          billingUrl={billingUrl}
          downloadUrl={downloadUrl}
          authUrl={authUrl}
          loggingOut={loggingOut}
          logoutError={logoutError}
          onClose={() => setMobileOpen(false)}
          onLogout={handleLogout}
        />
      ) : null}
    </header>
  );
}
