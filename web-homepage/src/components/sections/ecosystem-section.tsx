"use client";

import * as React from "react";
import { InView } from "@/components/motion/in-view";
import { AppIcon } from "@/components/ui/app-icon";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  NAV_WORKBENCH_PRODUCTS,
  PRODUCT_VIDEO_CHAPTERS,
  type ArchNodeId,
} from "@/data/sage-data";
import {
  NAV_WORKBENCH_PRODUCTS_EN,
  PRODUCT_VIDEO_CHAPTERS_EN,
} from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";
import { pageHref, storeHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

export function EcosystemSection() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const chapters = isEn ? PRODUCT_VIDEO_CHAPTERS_EN : PRODUCT_VIDEO_CHAPTERS;
  const workbenchProducts = isEn ? NAV_WORKBENCH_PRODUCTS_EN : NAV_WORKBENCH_PRODUCTS;
  const storeHighlights = isEn
    ? ["Buy by workflow", "Plug into Sage App", "API for external AI"]
    : ["按工作流单买", "直连 Sage App", "API 接入外部 AI"];
  const videoRef = React.useRef<HTMLVideoElement>(null);
  const [isPlaying, setIsPlaying] = React.useState(false);
  const [activeIndex, setActiveIndex] = React.useState(0);
  const [chapterProgress, setChapterProgress] = React.useState(0);
  const [focusedNode, setFocusedNode] = React.useState<ArchNodeId>("sage-app");
  const userPausedRef = React.useRef(false);

  React.useEffect(() => {
    const onSelectArch = (event: Event) => {
      const detail = (event as CustomEvent<ArchNodeId>).detail;
      if (detail === "sage-app") {
        setFocusedNode("sage-app");
      }
    };
    window.addEventListener("sage:select-ecosystem-layer", onSelectArch);
    return () => {
      window.removeEventListener("sage:select-ecosystem-layer", onSelectArch);
    };
  }, []);

  React.useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    const syncChapter = () => {
      const t = video.currentTime;
      const total = video.duration || 45;
      let idx = 0;
      for (let i = 0; i < PRODUCT_VIDEO_CHAPTERS.length; i++) {
        if (t >= PRODUCT_VIDEO_CHAPTERS[i].startSeconds) {
          idx = i;
        }
      }
      const from = PRODUCT_VIDEO_CHAPTERS[idx].startSeconds;
      const to =
        idx + 1 < PRODUCT_VIDEO_CHAPTERS.length
          ? PRODUCT_VIDEO_CHAPTERS[idx + 1].startSeconds
          : total;
      const ratio = to > from ? Math.min(1, Math.max(0, (t - from) / (to - from))) : 0;
      setActiveIndex(idx);
      setChapterProgress(ratio);
    };

    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);

    video.addEventListener("timeupdate", syncChapter);
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onPause);

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) return;
        if (entry.isIntersecting) {
          if (!userPausedRef.current && !reducedMotion.matches && video.paused) {
            video.preload = "auto";
            const attempt = video.play();
            if (attempt) attempt.catch(() => {});
          }
        } else if (!video.paused) {
          video.pause();
        }
      },
      { threshold: 0.45 },
    );

    observer.observe(video);

    return () => {
      observer.disconnect();
      video.removeEventListener("timeupdate", syncChapter);
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onPause);
    };
  }, []);

  const handleTogglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      userPausedRef.current = false;
      video.preload = "auto";
      const attempt = video.play();
      if (attempt) attempt.catch(() => {});
    } else {
      userPausedRef.current = true;
      video.pause();
    }
  };

  const handleSeekChapter = (index: number) => {
    const video = videoRef.current;
    const target = PRODUCT_VIDEO_CHAPTERS[index];
    if (!video || !target) return;

    setActiveIndex(index);
    setChapterProgress(0);
    userPausedRef.current = false;
    video.preload = "auto";

    const performSeek = () => {
      try {
        video.currentTime = target.startSeconds;
      } catch {
        // Ignore seek before metadata settles
      }
      const attempt = video.play();
      if (attempt) attempt.catch(() => {});
    };

    if (video.readyState >= 1) {
      performSeek();
    } else {
      video.addEventListener("loadedmetadata", performSeek, { once: true });
      video.load();
    }
  };

  const isAppActive = focusedNode === "sage-app";

  return (
    <section
      id="ecosystem"
      aria-labelledby="ecosystem-title"
      className="relative scroll-mt-[76px] bg-background section-y"
    >
      <span id="product" className="sr-only scroll-mt-24" aria-hidden="true" />

      <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
        <InView>
          <div className="max-w-none">
            <h2
              id="ecosystem-title"
              className="text-xl leading-[1.3] font-semibold tracking-normal text-balance text-foreground lg:text-section"
            >
              {isEn ? "Multi-surface collaboration on one live ledger" : "多端协同，基于同一套实时经营数据"}
            </h2>
            <p className="mt-3 text-base leading-[1.65] text-muted-foreground text-pretty lg:whitespace-nowrap lg:text-lg">
              {isEn
                ? "Sage App orchestrates, Workbench brings deep vertical MCP tools to the App, and Sage Store connects other AIs."
                : "Sage App 协同推进，工作台深耕垂直场景并向 App 开放 MCP，Sage Store 按需接入其他 AI。"}
            </p>
          </div>

          <div className="mt-8 grid items-stretch gap-5 lg:mt-9 lg:grid-cols-[minmax(0,1.18fr)_minmax(428px,0.82fr)] lg:gap-6">
            {/* LEFT: Dark OS Client Frame + 4 Orbital Chapter Cards + Tactile Play/Pause */}
            <div className="flex min-w-0 flex-col justify-between gap-3">
              <div className="eco-os-window">
                <div className="eco-os-titlebar">
                  <span aria-hidden="true" className="eco-window-dots">
                    <i />
                    <i />
                    <i />
                  </span>
                  <span className="truncate text-center text-micro font-medium tracking-normal text-hero-muted">
                    {isEn ? "Sage App Desktop Walkthrough" : "Sage App 桌面端操作实录"}
                  </span>
                  <span className="flex justify-end">
                    <button
                      type="button"
                      onClick={handleTogglePlay}
                      aria-pressed={isPlaying}
                      className="inline-flex h-6 shrink-0 items-center gap-1 whitespace-nowrap rounded-sm border border-[var(--glass-ocean-border)] bg-[var(--hero-glass)] px-2 text-micro font-medium text-hero-fg transition-colors duration-150 hover:bg-hero-glow-mid cursor-pointer"
                    >
                      <AppIcon name={isPlaying ? "pause" : "play"} size={12} className="shrink-0 text-hero-silver" />
                      <span>{isPlaying ? (isEn ? "Pause" : "暂停") : isEn ? "Play" : "播放"}</span>
                    </button>
                  </span>
                </div>

                <div className="eco-os-screen aspect-[16/10] w-full">
                  <video
                    ref={videoRef}
                    muted
                    playsInline
                    loop
                    preload="none"
                    poster="/assets/video/sage-home-demo-poster.jpg"
                    aria-label={isEn ? "Sage App desktop demo video" : "Sage App 桌面端操作实录视频"}
                    className="block h-full w-full origin-[45%_52%] scale-125 object-cover object-[45%_52%] sm:origin-center sm:scale-100 sm:object-center"
                  >
                    <source src="/assets/video/sage-home-demo.mp4" type="video/mp4" />
                  </video>
                </div>
              </div>

              {/* Full-width 4-chapter row */}
              <div className="min-w-0">
                <Tabs
                  value={chapters[activeIndex]?.id ?? "clarify"}
                  onValueChange={(value) => {
                    const idx = chapters.findIndex((c) => c.id === value);
                    if (idx >= 0) handleSeekChapter(idx);
                  }}
                  className="min-w-0 w-full"
                >
                  <TabsList
                    variant="underline"
                    aria-label={isEn ? "Demo video chapters" : "演示视频阶段章节"}
                    className="grid w-full grid-cols-2 gap-2 border-b-0 sm:grid-cols-4 sm:gap-2"
                  >
                    {chapters.map((chapter, index) => {
                      const isActive = index === activeIndex;
                      const fillRatio =
                        index < activeIndex
                          ? 1
                          : index > activeIndex
                            ? 0
                            : Math.max(0.08, chapterProgress);

                      return (
                        <TabsTrigger
                          key={chapter.id}
                          value={chapter.id}
                          variant="underline"
                          className="eco-chapter-card h-auto min-h-0 min-w-0 w-full flex-col items-start justify-start text-left whitespace-normal after:hidden"
                        >
                          <span className="flex w-full min-w-0 flex-wrap items-center justify-between gap-x-1 gap-y-0.5 xl:flex-nowrap">
                            <span
                              className={cn(
                                "min-w-0 text-caption leading-snug whitespace-nowrap transition-colors",
                                isActive
                                  ? "font-semibold text-foreground"
                                  : "font-medium text-muted-foreground",
                              )}
                            >
                              {chapter.title}
                            </span>
                            <span className="eco-chapter-time-pill shrink-0">
                              {chapter.timeLabel}
                            </span>
                          </span>

                          <span
                            className={cn(
                              "mt-1 block text-micro font-normal leading-snug transition-colors",
                              isActive ? "text-foreground" : "text-muted-foreground",
                            )}
                          >
                            {chapter.summary}
                          </span>

                          <span
                            aria-hidden="true"
                            className="pointer-events-none absolute inset-x-0 bottom-0 h-[2px] w-full overflow-hidden bg-surface-elevated"
                          >
                            <span
                              className={cn(
                                "block h-full w-full origin-left transition-transform duration-200 ease-out",
                                isActive
                                  ? "bg-primary"
                                  : index < activeIndex
                                    ? "bg-border-strong"
                                    : "bg-transparent",
                              )}
                              style={{ transform: `scaleX(${fillRatio})` }}
                            />
                          </span>
                        </TabsTrigger>
                      );
                    })}
                  </TabsList>
                </Tabs>
              </div>
            </div>

            {/* RIGHT: Symmetric "Three-Ends-One-Base" Topology */}
            <aside
              id="ecosystem-stage"
              aria-label={isEn ? "Sage three-surface architecture" : "Sage 三端一底座关系"}
              className="flex min-w-0 scroll-mt-24 flex-col"
            >
              <div className="mb-2.5 flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold text-foreground">
                  {isEn ? "Three doors, one ledger" : "三个入口，同一本账"}
                </span>
                <span className="rounded-sm bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary">
                  {isEn ? "One subscription, every surface" : "一次订阅，全端通用"}
                </span>
              </div>

              <div className="eco-topology-frame flex flex-1 flex-col justify-between">
                {/* Tier 1: Core Hub Card — Sage App */}
                <a
                  id="product-app"
                  href={pageHref("download", isEn)}
                  aria-current={isAppActive ? "true" : undefined}
                  className={cn(
                    "eco-node-hub group block scroll-mt-28 text-left transition-[border-color,box-shadow] duration-150",
                    isAppActive && "is-focused",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2">
                      <span className="eco-node-icon" aria-hidden="true">
                        <AppIcon name="layers" size={14} />
                      </span>
                      <span className="text-sm font-semibold text-foreground transition-colors group-hover:text-primary">
                        Sage App
                      </span>
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-sm bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary">
                      {isPlaying ? (
                        <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
                      ) : null}
                      <span>
                        {isPlaying
                          ? isEn
                            ? "Playing"
                            : "正在播放"
                          : isEn
                            ? "Desktop Hub"
                            : "桌面协同中枢"}
                      </span>
                      <AppIcon name="arrow-right" size={12} className="transition-transform duration-150 group-hover:translate-x-0.5" />
                    </span>
                  </div>
                  <p className="mt-1.5 pl-8 text-caption font-normal leading-snug text-muted-foreground">
                    {isEn
                      ? "Dispatch work across surfaces and track outcomes in one view"
                      : "跨端任务统一派发，进展与成果一屏汇总"}
                  </p>
                </a>

                {/* Y-shaped SVG Bus split into 3 clean vertical tiers (zero line-to-pill collision) */}
                <div className="eco-y-bus" aria-hidden="true">
                  {/* Top fork SVG (8px clearance above pills) */}
                  <div className="eco-y-top hidden sm:block">
                    <svg className="eco-y-svg" viewBox="0 0 400 20" preserveAspectRatio="none">
                      <path d="M200 2 V7 Q200 11 194 11 H118 Q112 11 112 15 V19" className="eco-bus-stroke" />
                      <path d="M200 2 V7 Q200 11 206 11 H312 Q318 11 318 15 V19" className="eco-bus-stroke" />
                      <path d="M200 2 V7 Q200 11 194 11 H118 Q112 11 112 15 V19" className="eco-bus-pulse-fwd" />
                      <path d="M200 2 V7 Q200 11 206 11 H312 Q318 11 318 15 V19" className="eco-bus-pulse-fwd" />
                      <path d="M200 2 V7 Q200 11 194 11 H118 Q112 11 112 15 V19" className="eco-bus-pulse-rev" />
                      <path d="M200 2 V7 Q200 11 206 11 H312 Q318 11 318 15 V19" className="eco-bus-pulse-rev" />
                    </svg>
                  </div>
                  {/* Middle clean pill row */}
                  <div className="grid grid-cols-1 items-center gap-1.5 sm:grid-cols-[minmax(0,1.34fr)_minmax(0,0.92fr)] sm:gap-2.5">
                    <div className="flex justify-center">
                      <span className="eco-bus-pill">
                        <AppIcon name="arrow-up-down" size={12} className="shrink-0 text-primary" />
                        <span>{isEn ? "Deep vertical · App tools" : "垂直深度 · App 调用能力"}</span>
                      </span>
                    </div>
                    <div className="hidden justify-center sm:flex">
                      <span className="eco-bus-pill">
                        <AppIcon name="arrow-up-down" size={12} className="shrink-0 text-primary" />
                        <span>{isEn ? "On demand · Shared" : "按需装配 · 权益互通"}</span>
                      </span>
                    </div>
                  </div>
                  {/* Bottom dual short arrows (8px clearance below pills, 6px above cards) */}
                  <div className="eco-y-bottom hidden sm:block">
                    <svg className="eco-y-svg" viewBox="0 0 400 14" preserveAspectRatio="none">
                      <line x1="112" y1="0" x2="112" y2="11" className="eco-bus-stroke" />
                      <line x1="318" y1="0" x2="318" y2="11" className="eco-bus-stroke" />
                      <path d="M108 7 L112 11 L116 7" className="eco-bus-arrow" />
                      <path d="M314 7 L318 11 L322 7" className="eco-bus-arrow" />
                    </svg>
                  </div>
                </div>

                {/* Tier 2: Dual Wings — Workbench (6 products) | Sage Store (clickable) */}
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-[minmax(0,1.34fr)_minmax(0,0.92fr)]">
                  <div
                    id="product-workbench"
                    aria-disabled="true"
                    className="eco-node-card eco-node-static flex scroll-mt-28 flex-col text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
                        <span className="eco-node-icon" aria-hidden="true">
                          <AppIcon name="wrench" size={14} />
                        </span>
                        <span className="text-sm font-semibold text-foreground">
                          {isEn ? "Workbench" : "工作台"}
                        </span>
                      </span>
                      <span className="eco-web-tag">{isEn ? "Web" : "网页端"}</span>
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-1.5">
                      {workbenchProducts.map((wp) => (
                        <span
                          key={wp.name}
                          className="eco-wb-chip whitespace-nowrap"
                        >
                          {wp.name}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="eco-bus-lane eco-mobile-only" aria-hidden="true">
                    <svg className="pointer-events-none absolute inset-0 h-full w-full" preserveAspectRatio="none" viewBox="0 0 200 24">
                      <line x1="100" y1="0" x2="100" y2="24" className="eco-bus-stroke" />
                    </svg>
                    <span className="eco-bus-pill">
                      <AppIcon name="arrow-up-down" size={12} className="shrink-0 text-primary" />
                      <span>{isEn ? "On demand · Shared" : "按需装配 · 权益互通"}</span>
                    </span>
                  </div>

                  <a
                    id="product-store"
                    href={storeHref(isEn)}
                    className="eco-node-card group flex scroll-mt-28 flex-col text-left"
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
                        <span className="eco-node-icon" aria-hidden="true">
                          <AppIcon name="store" size={14} />
                        </span>
                        <span className="text-sm font-semibold text-foreground whitespace-nowrap transition-colors group-hover:text-primary">
                          Sage Store
                        </span>
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="eco-web-tag">{isEn ? "Web" : "网页端"}</span>
                        <AppIcon
                          name="arrow-right"
                          size={12}
                          className="shrink-0 text-primary transition-transform duration-150 group-hover:translate-x-0.5"
                        />
                      </span>
                    </div>
                    <div className="mt-2 grid grid-cols-1 gap-1.5">
                      {storeHighlights.map((item) => (
                        <span key={item} className="eco-wb-chip whitespace-nowrap">
                          {item}
                        </span>
                      ))}
                    </div>
                  </a>
                </div>

                {/* Symmetric bottom bus lane with clean 8px clearance and non-redundant pill */}
                <div className="eco-bus-lane eco-bus-lane-bottom" aria-hidden="true">
                  <svg className="pointer-events-none absolute inset-0 hidden h-full w-full sm:block" preserveAspectRatio="none" viewBox="0 0 400 44">
                    <line x1="72" y1="6" x2="72" y2="35" className="eco-bus-stroke" />
                    <line x1="328" y1="6" x2="328" y2="35" className="eco-bus-stroke" />
                    <line x1="72" y1="6" x2="72" y2="35" className="eco-bus-pulse-fwd" />
                    <line x1="328" y1="6" x2="328" y2="35" className="eco-bus-pulse-rev" />
                    <path d="M68 31 L72 35 L76 31" className="eco-bus-arrow" />
                    <path d="M324 31 L328 35 L332 31" className="eco-bus-arrow" />
                  </svg>
                  <svg className="pointer-events-none absolute inset-0 h-full w-full sm:hidden" preserveAspectRatio="none" viewBox="0 0 200 44">
                    <line x1="100" y1="6" x2="100" y2="35" className="eco-bus-stroke" />
                    <path d="M96 31 L100 35 L104 31" className="eco-bus-arrow" />
                  </svg>
                  <span className="eco-bus-pill">
                    <AppIcon name="arrow-up-down" size={12} className="shrink-0 text-primary" />
                    <span>{isEn ? "Consistent metrics · Shared auth" : "口径一致 · 授权互通"}</span>
                  </span>
                </div>

                {/* Tier 3: Dark Architectural Pedestal (Centered) */}
                <div className="eco-pedestal-dark text-center">
                  <div className="text-sm font-semibold text-hero-fg">
                    {isEn ? "Unified Data & Permission Foundation" : "统一经营数据与权限底座"}
                  </div>
                  <p className="mt-1 text-caption font-normal leading-snug text-hero-muted">
                    {isEn
                      ? "Single data source · Live sync · Shared plan access"
                      : "数据同源 · 进度实时同步 · 权益跨端通用"}
                  </p>
                </div>
              </div>
            </aside>
          </div>
        </InView>
      </div>
    </section>
  );
}
