"use client";

import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { InView } from "@/components/motion/in-view";
import { AppIcon } from "@/components/ui/app-icon";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  BUSINESS_SCENARIOS,
  getExpertsForFocus,
  type BusinessScenarioNode,
  type PlatformTag,
} from "@/data/sage-data";
import {
  BUSINESS_SCENARIOS_EN,
  DUTY_LABEL_EN,
  EXPERT_NAME_EN,
  PLATFORM_LABEL_EN,
  localizeExpertsToEn,
} from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";
import { pageHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

type PlatformFilter = "全部" | PlatformTag;

const PLATFORM_FILTERS: PlatformFilter[] = [
  "全部",
  "通用",
  "Shopify",
  "Amazon",
  "TikTok Shop",
  "多平台",
];

const FOCUS_INTERVAL_MS = 2800;

function getFilteredFocusAreas(scenario: BusinessScenarioNode, pf: PlatformFilter) {
  if (pf === "全部") return scenario.focusAreas;
  const matched = scenario.focusAreas.filter((f) => f.platform === pf);
  return matched.length > 0 ? matched : scenario.focusAreas;
}

export function TeamSection() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const [selection, setSelection] = React.useState(() => ({
    scenarioIndex: 0,
    focusId: BUSINESS_SCENARIOS[0].focusAreas[0].id,
    cycleSeq: 0,
  }));
  const [platformFilter, setPlatformFilter] = React.useState<PlatformFilter>("全部");
  const [interacting, setInteracting] = React.useState(false);
  const [hasUserInteracted, setHasUserInteracted] = React.useState(false);
  const [inView, setInView] = React.useState(false);
  const [reducedMotion, setReducedMotion] = React.useState(false);

  const sectionRef = React.useRef<HTMLElement>(null);

  const baseScenario = BUSINESS_SCENARIOS[selection.scenarioIndex];
  const activeScenario = isEn ? BUSINESS_SCENARIOS_EN[selection.scenarioIndex] : baseScenario;
  const visibleFocusAreas = React.useMemo(
    () => getFilteredFocusAreas(activeScenario, platformFilter),
    [activeScenario, platformFilter],
  );
  const currentFocusIndex = Math.max(
    0,
    visibleFocusAreas.findIndex((f) => f.id === selection.focusId),
  );
  const activeFocus = visibleFocusAreas[currentFocusIndex] ?? visibleFocusAreas[0];
  const baseFocus =
    baseScenario.focusAreas.find((f) => f.id === activeFocus.id) ?? baseScenario.focusAreas[0];
  const activeExperts = React.useMemo(() => {
    const raw = getExpertsForFocus(baseScenario, baseFocus);
    return isEn ? localizeExpertsToEn(raw) : raw;
  }, [baseScenario, baseFocus, isEn]);
  const leadNameDisplay = isEn ? (EXPERT_NAME_EN[baseFocus.lead] ?? activeFocus.lead) : activeFocus.lead;

  React.useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  React.useEffect(() => {
    const el = sectionRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      (entries) => setInView(Boolean(entries[0]?.isIntersecting)),
      { threshold: 0.45 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const isRunning = !hasUserInteracted && !interacting && inView && !reducedMotion;

  React.useEffect(() => {
    if (!isRunning) return;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      setSelection((prev) => {
        const currentScenario = BUSINESS_SCENARIOS[prev.scenarioIndex];
        const currentList = getFilteredFocusAreas(currentScenario, platformFilter);
        const fIdx = Math.max(
          0,
          currentList.findIndex((f) => f.id === prev.focusId),
        );
        if (fIdx < currentList.length - 1) {
          return {
            scenarioIndex: prev.scenarioIndex,
            focusId: currentList[fIdx + 1].id,
            cycleSeq: prev.cycleSeq + 1,
          };
        }

        let nextScenarioIdx = (prev.scenarioIndex + 1) % BUSINESS_SCENARIOS.length;
        if (platformFilter !== "全部") {
          for (let step = 1; step <= BUSINESS_SCENARIOS.length; step++) {
            const candidateIdx = (prev.scenarioIndex + step) % BUSINESS_SCENARIOS.length;
            if (BUSINESS_SCENARIOS[candidateIdx].focusAreas.some((f) => f.platform === platformFilter)) {
              nextScenarioIdx = candidateIdx;
              break;
            }
          }
        }
        const nextScenario = BUSINESS_SCENARIOS[nextScenarioIdx];
        const nextList = getFilteredFocusAreas(nextScenario, platformFilter);
        return {
          scenarioIndex: nextScenarioIdx,
          focusId: nextList[0].id,
          cycleSeq: prev.cycleSeq + 1,
        };
      });
    }, FOCUS_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [isRunning, platformFilter]);

  const selectScenarioByIndex = (idx: number) => {
    setHasUserInteracted(true);
    const safeIdx = (idx + BUSINESS_SCENARIOS.length) % BUSINESS_SCENARIOS.length;
    const nextScenario = BUSINESS_SCENARIOS[safeIdx];
    const nextList = getFilteredFocusAreas(nextScenario, platformFilter);
    setSelection((prev) => ({
      scenarioIndex: safeIdx,
      focusId: nextList[0].id,
      cycleSeq: prev.cycleSeq + 1,
    }));
  };

  const selectFocusById = (nextFocusId: string) => {
    setHasUserInteracted(true);
    setSelection((prev) => ({
      scenarioIndex: prev.scenarioIndex,
      focusId: nextFocusId,
      cycleSeq: prev.cycleSeq + 1,
    }));
  };

  const handleSelectPlatform = (pf: PlatformFilter) => {
    setHasUserInteracted(true);
    setPlatformFilter(pf);
    if (pf === "全部") return;
    const currentHas = activeScenario.focusAreas.some((f) => f.platform === pf);
    if (currentHas) {
      const first = activeScenario.focusAreas.find((f) => f.platform === pf);
      if (first) {
        setSelection((prev) => ({
          scenarioIndex: prev.scenarioIndex,
          focusId: first.id,
          cycleSeq: prev.cycleSeq + 1,
        }));
      }
      return;
    }
    const targetIdx = BUSINESS_SCENARIOS.findIndex((s) =>
      s.focusAreas.some((f) => f.platform === pf),
    );
    if (targetIdx >= 0) {
      const next = BUSINESS_SCENARIOS[targetIdx];
      const first = next.focusAreas.find((f) => f.platform === pf) ?? next.focusAreas[0];
      setSelection((prev) => ({
        scenarioIndex: targetIdx,
        focusId: first.id,
        cycleSeq: prev.cycleSeq + 1,
      }));
    }
  };

  const platformIconMap: Partial<Record<PlatformFilter, Parameters<typeof AppIcon>[0]["name"]>> = {
    Shopify: "shopping-bag",
    Amazon: "package",
    "TikTok Shop": "video",
    多平台: "globe",
  };

  return (
    <section
      ref={sectionRef}
      id="team"
      aria-labelledby="team-title"
      className="scroll-mt-24 section-y"
    >
      <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
        <InView>
          <div className="min-w-0">
            <h2
              id="team-title"
              className="text-xl leading-[1.3] font-semibold tracking-normal text-balance text-foreground lg:text-section"
            >
              {isEn ? (
                <>
                  10 business scenarios across{" "}
                  <span data-sm-count="52" className="tabular-nums">52</span> daily workflows
                </>
              ) : (
                <>
                  十大经营场景，覆盖 <span data-sm-count="52" className="tabular-nums">52</span> 项跨境日常业务
                </>
              )}
            </h2>
            <p className="mt-3 text-base leading-[1.65] text-muted-foreground text-pretty xl:whitespace-nowrap lg:text-lg">
              {isEn ? (
                <>
                  Across Amazon, Shopify, and TikTok Shop—<span data-sm-count="117" className="tabular-nums">117</span>{" "}
                  workflows delivered as ready plans and sheets.
                </>
              ) : (
                <>
                  横跨 Amazon、Shopify 与 TikTok Shop，<span data-sm-count="117" className="tabular-nums">117</span> 项实务直接交付可用方案与表格。
                </>
              )}
            </p>
          </div>

          {/* C1 Merged Controls Row Below Subtitle */}
          <div
            onMouseEnter={() => setInteracting(true)}
            onMouseLeave={() => setInteracting(false)}
            className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between"
          >
            <div className="shrink-0 self-start lg:self-auto">
              <div
                role="group"
                aria-label={isEn ? "Switch business scenario" : "切换十大经营场景"}
                className="inline-flex items-center gap-2.5"
              >
                <button
                  type="button"
                  onClick={() => selectScenarioByIndex(selection.scenarioIndex - 1)}
                  aria-label={isEn ? "Previous business scenario" : "上一经营场景"}
                  className="team-nav-btn cursor-pointer"
                >
                  <AppIcon name="chevron-left" size={16} />
                </button>

                <div
                  data-scenario-badge
                  className="inline-flex items-center gap-2 text-sm font-semibold text-foreground"
                >
                  <span className="text-sm tabular-nums">
                    <span className="font-bold text-primary">{activeScenario.indexLabel}</span>
                    <span className="font-medium text-muted-foreground/75"> / 10</span>
                  </span>
                  <h3 className="max-w-[190px] truncate sm:max-w-none">
                    {activeScenario.title}
                  </h3>
                </div>

                <button
                  type="button"
                  onClick={() => selectScenarioByIndex(selection.scenarioIndex + 1)}
                  aria-label={isEn ? "Next business scenario" : "下一经营场景"}
                  className="team-nav-btn cursor-pointer"
                >
                  <AppIcon name="chevron-right" size={16} />
                </button>
              </div>
            </div>

            <Tabs
              value={platformFilter}
              onValueChange={(value) => handleSelectPlatform(value as PlatformFilter)}
              className="min-w-0 max-w-full shrink-0"
            >
              <TabsList
                variant="segmented"
                mobileScroll
                activeKey={platformFilter}
                aria-label={isEn ? "Filter focus areas by platform" : "按适用平台筛选细分场景"}
                className="team-platform-tray"
              >
                {PLATFORM_FILTERS.map((pf) => {
                  const iconName = platformIconMap[pf];
                  return (
                    <TabsTrigger
                      key={pf}
                      value={pf}
                      variant="segmented"
                      className="team-platform-trigger"
                    >
                      {iconName ? <AppIcon name={iconName} size={14} className="shrink-0 opacity-80" /> : null}
                      <span>{isEn ? PLATFORM_LABEL_EN[pf] : pf}</span>
                    </TabsTrigger>
                  );
                })}
              </TabsList>
            </Tabs>
          </div>

          {/* Dynamic Orchestration & Multi-Expert Relay Stage */}
          <div
            id="team-carousel-stage"
            onMouseEnter={() => setInteracting(true)}
            onMouseLeave={() => setInteracting(false)}
            onPointerDownCapture={() => setHasUserInteracted(true)}
            onKeyDownCapture={() => setHasUserInteracted(true)}
            onFocusCapture={() => setInteracting(true)}
            onBlurCapture={() => setInteracting(false)}
            className="team-stage-card mt-5 p-5 sm:p-6 lg:mt-6 lg:p-6"
          >
            {/* Stage Summary Line */}
            <p className="text-sm text-muted-foreground">
              <span>{activeScenario.summary}</span>
              <span className="ml-2 text-caption font-medium text-primary tabular-nums">
                {isEn
                  ? `· ${visibleFocusAreas.length} focus areas`
                  : `· ${visibleFocusAreas.length} 项细分`}
              </span>
            </p>

            {/* Recessed Multi-Chip Command Tray (Zero Right-Edge Clipping) */}
            <div className="mt-3.5">
              <Tabs
                value={activeFocus.id}
                onValueChange={selectFocusById}
                className="min-w-0 max-w-full"
              >
                <TabsList
                  variant="underline"
                  mobileScroll={false}
                  desktopScroll={false}
                  activeKey={activeFocus.id}
                  aria-label={isEn ? "Focus areas in active scenario" : "当前场景细分业务"}
                  className="sub-scenario-tray"
                >
                  {visibleFocusAreas.map((focus) => {
                    const isFocus = focus.id === activeFocus.id;
                    return (
                      <TabsTrigger
                        key={focus.id}
                        id={`focus-tab-${focus.id}`}
                        value={focus.id}
                        variant="underline"
                        aria-controls="team-focus-panel"
                        className="sub-scenario-chip after:hidden"
                      >
                        {isFocus ? <span className="team-chip-dot" aria-hidden="true" /> : null}
                        <span>{focus.title}</span>
                        {isFocus ? (
                          <motion.span
                            key={`focus-progress-${focus.id}-${selection.cycleSeq}-${isRunning ? "run" : "hold"}`}
                            aria-hidden="true"
                            initial={{ scaleX: 0 }}
                            animate={{ scaleX: isRunning ? 1 : 0.35 }}
                            transition={{
                              duration: isRunning ? FOCUS_INTERVAL_MS / 1000 : 0.2,
                              ease: "linear",
                            }}
                            className="pointer-events-none absolute inset-x-0 bottom-0 h-[2px] origin-left bg-primary"
                          />
                        ) : null}
                      </TabsTrigger>
                    );
                  })}
                </TabsList>

                <TabsContent
                  forceMount
                  value={activeFocus.id}
                  id="team-focus-panel"
                  aria-labelledby={`focus-tab-${activeFocus.id}`}
                  className="mt-3"
                >
                  <AnimatePresence mode="wait">
                    <motion.div
                      key={`${activeScenario.id}-${activeFocus.id}`}
                      initial={reducedMotion ? false : { opacity: 0, y: 4 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={reducedMotion ? undefined : { opacity: 0, y: -4 }}
                      transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
                      className="team-scope-meta-bar text-sm"
                    >
                      <span className="min-w-0 text-foreground">
                        <strong className="font-semibold text-primary">
                          {isEn
                            ? `Led by ${leadNameDisplay} · Scope: `
                            : `${activeFocus.lead}牵头 · 负责：`}
                        </strong>
                        <span className="text-muted-foreground">{activeFocus.tasks}</span>
                      </span>
                      <span className="team-scope-count-pill shrink-0">
                        {currentFocusIndex + 1} / {visibleFocusAreas.length} ·{" "}
                        {isEn ? PLATFORM_LABEL_EN[activeFocus.platform] : activeFocus.platform}
                      </span>
                    </motion.div>
                  </AnimatePresence>
                </TabsContent>
              </Tabs>
            </div>

            {/* Collaboration Pipeline Stepper + Compact Horizontal Expert Badges | Deliverable Well + Guardrail */}
            <div className="mt-4 border-t border-border pt-4">
              <div className="grid items-stretch gap-5 lg:grid-cols-[minmax(0,1.28fr)_minmax(0,0.72fr)] lg:gap-6">
                <div className="flex h-full min-w-0 flex-col">
                  <div>
                    <div className="text-base font-semibold leading-snug text-foreground">
                      {activeScenario.question}
                    </div>
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-caption text-muted-foreground">
                      <span className="shrink-0 font-medium text-muted-foreground">
                        {isEn ? "How it runs:" : "怎么干："}
                      </span>
                      {activeScenario.workflowStages.map((stage, idx) => (
                        <React.Fragment key={stage}>
                          {idx > 0 ? (
                            <AppIcon
                              name="chevron-right"
                              size={12}
                              className="shrink-0 text-border-strong"
                            />
                          ) : null}
                          <span className="team-pipeline-node">
                            {`${idx + 1}. ${stage}`}
                          </span>
                        </React.Fragment>
                      ))}
                    </div>
                  </div>

                  <div className="mt-5 grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2 sm:auto-rows-fr">
                    {activeExperts.map((expert) => {
                      const isLead = expert.duty === "牵头";
                      return (
                        <div
                          key={`${activeFocus.id}-${expert.name}-${expert.duty}`}
                          className={cn(
                            "team-expert-card h-full",
                            isLead && "duty-lead-card",
                          )}
                        >
                          <img
                            src={expert.avatar}
                            alt={`${expert.role} ${expert.name}`}
                            width={40}
                            height={40}
                            loading="lazy"
                            decoding="async"
                            className={cn(
                              "h-10 w-10 shrink-0 rounded-full object-cover",
                              isLead ? "team-avatar-lead" : "team-avatar-collab",
                            )}
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-semibold leading-tight text-foreground">
                                {expert.name}
                              </span>
                              {isLead ? (
                                <span className="duty-badge-lead inline-flex items-center rounded-sm px-1.5 py-0.5 text-micro font-medium leading-none">
                                  {isEn ? DUTY_LABEL_EN[expert.duty] : expert.duty}
                                </span>
                              ) : null}
                            </div>
                            <span className="mt-1 block truncate text-caption leading-snug text-muted-foreground">
                              {expert.role}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Right: Recessed Deliverable Well + Asset Cards + Amber Guardrail */}
                <div className="team-deliverable-well flex h-full min-w-0 flex-col justify-between gap-2.5">
                  <div>
                    <div className="text-caption font-semibold text-foreground">
                      {isEn ? "Deliverables" : "交付成果"}
                    </div>

                    <div className="mt-1.5 space-y-1.5">
                      {activeScenario.outputs.map((output) => (
                        <div key={output} className="team-asset-card">
                          <span className="team-asset-icon" aria-hidden="true">
                            <AppIcon name="file-text" size={14} />
                          </span>
                          <span className="text-sm font-medium text-foreground">
                            {output}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="team-guardrail-box">
                    <div className="inline-flex items-center gap-1.5 text-caption font-semibold text-foreground">
                      <AppIcon name="shield-alert" size={14} className="shrink-0 text-[var(--gate-amber-deep)]" />
                      <span>{isEn ? "Operating Guardrails" : "经营红线"}</span>
                    </div>
                    <p className="mt-1 text-caption leading-relaxed text-muted-foreground">
                      {activeFocus.guardNote}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-4 flex items-center justify-end border-t border-border/70 pt-3">
              <a
                href={pageHref("team", isEn, "#roster")}
                className="group inline-flex items-center gap-1.5 text-sm font-medium text-primary transition-colors hover:text-primary-hover"
              >
                <span>
                  {isEn ? "Explore all 53 AI specialists" : "查看全部 53 位岗位专家与分工"}
                </span>
                <AppIcon
                  name="arrow-right"
                  size={14}
                  className="shrink-0 transition-transform duration-150 group-hover:translate-x-0.5"
                />
              </a>
            </div>
          </div>
        </InView>
      </div>
    </section>
  );
}
