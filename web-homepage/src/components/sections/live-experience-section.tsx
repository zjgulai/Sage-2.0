"use client";

import * as React from "react";
import { motion } from "motion/react";
import { InView } from "@/components/motion/in-view";
import { SlidingNumber } from "@/components/motion/sliding-number";
import { StockTrajectoryChart } from "@/components/sections/stock-trajectory-chart";
import { VocWorkbenchVisual } from "@/components/sections/voc-workbench-visual";
import { AppIcon } from "@/components/ui/app-icon";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CASE_STOCK_CONFLICT, CASE_VOC_INSIGHT } from "@/data/sage-data";
import { CASE_STOCK_CONFLICT_EN, CASE_VOC_INSIGHT_EN } from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

function CaseContextBar({
  facts,
  experts,
  isEn,
}: {
  facts: Array<{ label: string; value: string; alert?: boolean }>;
  experts: Array<{ name: string; role: string; avatar: string }>;
  isEn: boolean;
}) {
  return (
    <div className="flex flex-col gap-2 pb-3.5 xl:flex-row xl:items-center xl:justify-between xl:gap-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        {facts.map((fact) => (
          <div key={fact.label} className="flex items-baseline gap-1 whitespace-nowrap">
            <span className="text-muted-foreground">{fact.label}</span>
            <strong className="font-semibold tabular-nums text-foreground">
              {fact.value}
            </strong>
          </div>
        ))}
      </div>

      {/* Compact single-row avatar stack on mobile (< 640px) */}
      <div
        className="flex items-center gap-2 sm:hidden"
        aria-label={isEn ? `${experts.length} collaborating AI specialists` : `参与协同的 ${experts.length} 位 AI 专家`}
      >
        <div className="flex -space-x-2">
          {experts.slice(0, 5).map((expert) => (
            <img
              key={expert.name}
              src={expert.avatar}
              alt={`${expert.role || expert.name}`}
              width={24}
              height={24}
              loading="lazy"
              decoding="async"
              className="h-6 w-6 shrink-0 rounded-full object-cover"
            />
          ))}
        </div>
        <span className="whitespace-nowrap text-xs font-medium tabular-nums text-muted-foreground">
          {isEn
            ? `${experts[0]?.name} + ${experts.length - 1} specialists`
            : `${experts[0]?.name}等 ${experts.length} 位专家`}
        </span>
      </div>

      {/* Expanded named legend on tablet/desktop (>= 640px) */}
      <div
        className="hidden shrink-0 flex-wrap items-center gap-x-3 gap-y-1.5 sm:flex xl:flex-nowrap"
        aria-label={isEn ? "Collaborating AI specialists" : "参与协同的 AI 专家"}
      >
        {experts.map((expert) => (
          <div key={expert.name} className="inline-flex shrink-0 items-center gap-1.5">
            <img
              src={expert.avatar}
              alt={`${expert.role || expert.name}`}
              width={22}
              height={22}
              loading="lazy"
              decoding="async"
              className="h-5 w-5 shrink-0 rounded-full object-cover"
            />
            <span className="whitespace-nowrap text-xs font-medium text-foreground">
              {expert.name}
              {expert.role && expert.role !== expert.name ? (
                <span className="ml-1 font-normal text-muted-foreground">· {expert.role}</span>
              ) : null}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function OptimalHeaderWithStrategyTabs({
  recommended,
  options,
  activeId,
  onChange,
  ariaLabel,
  isEn,
}: {
  recommended?: boolean;
  options: ReadonlyArray<{ id: string; shortLabel: string }>;
  activeId: string;
  onChange: (id: string) => void;
  ariaLabel: string;
  isEn: boolean;
}) {
  return (
    <div
      data-optimal-header
      className="flex flex-col gap-2 border-b border-border pb-2 sm:h-9 sm:flex-row sm:items-center sm:justify-between sm:gap-3 sm:pb-0"
    >
      <span
        data-optimal-status
        className="inline-flex w-fit shrink-0 items-center gap-1.5 text-xs font-semibold text-primary"
      >
        <AppIcon name="check" size={14} className="h-3.5 w-3.5 shrink-0" />
        <span>
          {recommended
            ? isEn
              ? "Optimal Plan"
              : "Sage 的方案"
            : isEn
              ? "Alternative"
              : "备选方案"}
        </span>
      </span>

      <Tabs value={activeId} onValueChange={onChange} className="min-w-0 max-w-full">
        <TabsList
          variant="underline"
          mobileScroll
          desktopScroll
          activeKey={activeId}
          aria-label={ariaLabel}
          className="-mb-px w-auto max-w-full gap-3 border-b-0 sm:gap-4"
        >
          {options.map((opt) => (
            <TabsTrigger
              key={opt.id}
              value={opt.id}
              variant="underline"
              className="px-0.5 py-1.5"
            >
              {opt.shortLabel}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
    </div>
  );
}

function CompactBlindspotCard({
  label,
  headline,
  summary,
  impactLabel,
  impactValue,
  lossLabel,
  lossValue,
  isEn,
}: {
  label: string;
  headline: string;
  summary: string;
  impactLabel: string;
  impactValue: string;
  lossLabel: string;
  lossValue: string;
  isEn: boolean;
}) {
  return (
    <div
      data-blindspot-card
      className="sm-spot flex h-full min-w-0 flex-col justify-between rounded-[12px] border border-border bg-surface-subtle p-4 sm:px-5 sm:py-4"
    >
      <div>
        <div
          data-blindspot-header
          className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2 sm:h-9 sm:pb-0"
        >
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
            <AppIcon name="x" size={14} className="h-3.5 w-3.5 shrink-0" />
            <span>{isEn ? "Siloed AI" : "普通 AI 的判断"}</span>
          </span>
          <span className="text-xs font-medium text-foreground">{label}</span>
        </div>

        <h3 className="mt-2.5 text-[15px] font-semibold leading-snug text-balance text-foreground">
          {headline}
        </h3>
        <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{summary}</p>
      </div>

      <div data-blindspot-footer className="mt-4 border-t border-border pt-3">
        <div className="flex flex-wrap items-end justify-between gap-4 tabular-nums">
          <div>
            <div className="text-micro font-medium text-muted-foreground">{lossLabel}</div>
            <div className="mt-1 whitespace-nowrap text-3xl font-bold leading-none tracking-[-0.025em] text-foreground/75 sm:text-[36px]">
              {lossValue}
            </div>
          </div>
          <div className="text-right">
            <div className="text-micro font-medium text-muted-foreground">{impactLabel}</div>
            <div className="mt-1 whitespace-nowrap text-lg font-semibold leading-tight text-foreground/80">
              {impactValue}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function StockConflictSandbox({
  switcher,
  isEn,
  reducedMotion,
}: {
  switcher: React.ReactNode;
  isEn: boolean;
  reducedMotion: boolean;
}) {
  const data = isEn ? CASE_STOCK_CONFLICT_EN : CASE_STOCK_CONFLICT;
  const [selectedSageId, setSelectedSageId] = React.useState<string>(
    CASE_STOCK_CONFLICT.sageOptions[0].id,
  );
  const [activeDay, setActiveDay] = React.useState<number>(7);

  const singleMode = data.singleAiMode;
  const activeSage =
    data.sageOptions.find((o) => o.id === selectedSageId) ?? data.sageOptions[0];
  const activeMilestone =
    activeSage.milestones.find(
      (m) => activeDay >= m.dayRange[0] && activeDay <= m.dayRange[1],
    ) ?? activeSage.milestones[2];

  const handleSelectMilestone = (milestone: (typeof activeSage.milestones)[number]) => {
    if (milestone.dayRange[0] === milestone.dayRange[1]) {
      setActiveDay(milestone.dayRange[0]);
    } else if (milestone.id === "d1-3") {
      setActiveDay(3);
    } else if (milestone.id === "d5-11") {
      setActiveDay(7);
    } else {
      setActiveDay(12);
    }
  };

  const deltaVsSingleWan = Number((activeSage.netProfitWan - singleMode.netProfitWan).toFixed(1));
  const singleAbsWan = Math.abs(singleMode.netProfitWan);

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-background p-4 sm:p-6">
      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3.5">
        {switcher}
        <span className="text-xs tabular-nums text-muted-foreground">
          {isEn ? "14-day live simulation" : "14 天动态推演 · 实时联动"}
        </span>
      </div>

      <CaseContextBar facts={data.facts} experts={data.experts} isEn={isEn} />

      <div className="space-y-4">
        {/* Compact Top Decision Cards */}
        <div className="grid items-stretch gap-3.5 lg:grid-cols-[minmax(0,0.88fr)_minmax(0,1.12fr)] lg:gap-4">
          <CompactBlindspotCard
            label={singleMode.label}
            headline={singleMode.headline}
            summary={singleMode.rationale}
            impactLabel={isEn ? "Stockout" : "断货时长"}
            impactValue={isEn ? "7 days" : "7 天"}
            lossLabel={isEn ? "14-day net loss" : "14 天净亏损"}
            lossValue={isEn ? "-¥68K" : "-¥6.8 万"}
            isEn={isEn}
          />

          <div
            data-optimal-card
            className="surface-optical-ring sm-spot flex h-full min-w-0 flex-col justify-between rounded-[12px] border-t-2 border-t-primary bg-background p-4 sm:px-5 sm:py-4"
          >
            <div>
              <OptimalHeaderWithStrategyTabs
                recommended={activeSage.recommended}
                options={data.sageOptions}
                activeId={activeSage.id}
                onChange={setSelectedSageId}
                ariaLabel={isEn ? "Switch inventory simulation strategy" : "切换全局推演策略"}
                isEn={isEn}
              />
              <h3 className="mt-2.5 text-[15px] font-semibold leading-snug text-balance text-foreground">
                {activeSage.headline}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                {activeSage.optimalReason}
              </p>
            </div>

            <div data-optimal-footer className="mt-4 border-t border-border pt-3">
              <div className="flex flex-wrap items-end justify-between gap-4 tabular-nums">
                <div>
                  <div className="text-micro font-medium text-muted-foreground">
                    {isEn ? "14-day net" : "14 天净贡献"}
                  </div>
                  <div className="mt-1 whitespace-nowrap text-3xl font-bold leading-none tracking-[-0.025em] text-primary sm:text-[36px]">
                    <SlidingNumber
                      value={isEn ? Math.round(activeSage.netProfitWan * 10) : activeSage.netProfitWan}
                      decimals={isEn ? 0 : 1}
                      prefix="+¥"
                      suffix={isEn ? "K" : " 万"}
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-end gap-4">
                  <div>
                    <div className="text-micro font-medium text-muted-foreground">
                      {isEn ? "Stockout" : "断货天数"}
                    </div>
                    <div
                      className={cn(
                        "mt-1 whitespace-nowrap text-lg font-semibold leading-tight",
                        activeSage.dayOutOfStock > 0 ? "text-muted-foreground" : "text-foreground",
                      )}
                    >
                      <SlidingNumber
                        value={activeSage.dayOutOfStock}
                        suffix={isEn ? "d" : " 天"}
                      />
                    </div>
                  </div>
                  <div className="rounded-lg bg-primary-soft px-3 py-1.5 text-right ring-1 ring-primary/15">
                    <div className="text-micro font-medium text-primary">
                      {isEn ? "vs. siloed AI" : "比普通 AI 多赚"}
                    </div>
                    <div className="mt-0.5 whitespace-nowrap text-lg font-bold leading-tight text-primary">
                      <SlidingNumber
                        value={isEn ? Math.round(deltaVsSingleWan * 10) : deltaVsSingleWan}
                        decimals={isEn ? 0 : 1}
                        prefix="+¥"
                        suffix={isEn ? "K" : " 万"}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Center Hero Chart: 14-Day Stock Curve + Zero-Axis Net Contribution Bar */}
        <div className="space-y-3 rounded-[12px] border border-border bg-surface-subtle/60 p-4 sm:px-5 sm:py-4">
          <StockTrajectoryChart
            singleLabel={singleMode.label}
            singleTrajectory={singleMode.dailyTrajectory}
            singleOutOfStockDays={singleMode.dayOutOfStock}
            sageOptionId={activeSage.id}
            sageLabel={activeSage.shortLabel}
            sageTrajectory={activeSage.dailyTrajectory}
            sageOutOfStockDays={activeSage.dayOutOfStock}
            summaryTag={activeSage.summaryTag}
            dayRange={activeMilestone.dayRange}
            activeDay={activeDay}
            onChangeDay={setActiveDay}
            animateOnChange={!reducedMotion}
            reducedMotion={reducedMotion}
            isEn={isEn}
          />

          <div className="grid items-center gap-3 border-t border-border pt-3 text-xs sm:grid-cols-[152px_1fr_auto]">
            <span className="font-semibold text-foreground/85">
              {isEn ? "14-day net vs. ¥0" : "14 天净贡献零轴对比"}
            </span>
            <div className="space-y-1">
              <div className="relative flex h-5 items-center tabular-nums">
                <div className="flex w-1/2 items-center justify-end gap-1.5 pr-1">
                  <span className="whitespace-nowrap text-xs font-semibold text-foreground">
                    {isEn ? `-¥${Math.round(singleAbsWan * 10)}K` : `-¥${singleAbsWan.toFixed(1)} 万`}
                  </span>
                  <div
                    className="h-3.5 shrink-0 rounded-l-[4px] bg-muted-foreground/55"
                    style={{ width: `${(singleAbsWan / 8) * 72}%` }}
                  />
                </div>
                <div className="h-5 w-[1.5px] shrink-0 bg-foreground/75" />
                <div className="flex w-1/2 items-center justify-start gap-1.5 pl-1">
                  <div
                    className="h-3.5 shrink-0 rounded-r-[4px] bg-primary transition-[width] duration-300"
                    style={{ width: `${(activeSage.netProfitWan / 8) * 72}%` }}
                  />
                  <span className="whitespace-nowrap text-xs font-semibold text-primary">
                    {isEn
                      ? `+¥${Math.round(activeSage.netProfitWan * 10)}K`
                      : `+¥${activeSage.netProfitWan.toFixed(1)} 万`}
                  </span>
                </div>
              </div>
              <div className="flex justify-between text-xs leading-4 tabular-nums text-muted-foreground">
                <span>{isEn ? "-¥80K (siloed loss)" : "-¥8 万（普通 AI 净亏）"}</span>
                <span className="font-medium text-foreground/80">{isEn ? "¥0 break-even" : "¥0 盈亏平衡"}</span>
                <span>{isEn ? "+¥80K (Sage net)" : "+¥8 万（Sage 净贡献）"}</span>
              </div>
            </div>
            <span className="w-fit rounded-[6px] border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] px-2.5 py-1 font-semibold tabular-nums text-[var(--sage-steel-deep)] whitespace-nowrap">
              {isEn
                ? `Gap +¥${Math.round(deltaVsSingleWan * 10)}K`
                : `净差额 +¥${deltaVsSingleWan.toFixed(1)} 万`}
            </span>
          </div>
        </div>

        {/* Bottom 4 Interactive Stage Cards */}
        <div className="space-y-2">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {activeSage.milestones.map((milestone) => {
              const selected = milestone.id === activeMilestone.id;
              return (
                <button
                  key={milestone.id}
                  data-rhythm-card
                  type="button"
                  aria-pressed={selected}
                  onMouseEnter={() => handleSelectMilestone(milestone)}
                  onFocus={() => handleSelectMilestone(milestone)}
                  onClick={() => handleSelectMilestone(milestone)}
                  className={cn(
                    "rounded-[9px] border px-3 py-2.5 text-left transition-colors cursor-pointer",
                    selected
                      ? "border-[var(--sage-steel)]/40 bg-[var(--sage-steel-soft)]/70"
                      : "border-border bg-background hover:bg-surface-subtle",
                  )}
                >
                  <div className="flex items-baseline justify-between gap-2 text-xs tabular-nums">
                    <span className="whitespace-nowrap text-muted-foreground">
                      {milestone.dayWindow}
                    </span>
                    <span
                      data-rhythm-metric
                      className={cn(
                        "whitespace-nowrap font-semibold",
                        milestone.tone === "warn" ? "text-muted-foreground" : "text-primary",
                      )}
                    >
                      {milestone.statusLabel}
                    </span>
                  </div>
                  <div className="mt-1 truncate text-[13px] font-semibold text-foreground">
                    {milestone.title}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 pt-0.5 text-xs">
            <span className="text-foreground">
              <strong className="font-semibold text-primary">
                {activeMilestone.dayWindow} · {activeSage.shortLabel}
                {isEn ? ": " : "："}
              </strong>
              <span className="text-foreground/90">{activeMilestone.sageOutcome}</span>
            </span>
            <span className="font-medium text-muted-foreground">
              {isEn ? "vs.: " : "对比："}
              {activeMilestone.singleOutcome}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

function VocInsightSandbox({
  switcher,
  isEn,
  reducedMotion,
}: {
  switcher: React.ReactNode;
  isEn: boolean;
  reducedMotion: boolean;
}) {
  const data = isEn ? CASE_VOC_INSIGHT_EN : CASE_VOC_INSIGHT;
  const [selectedSageId, setSelectedSageId] = React.useState<string>(
    CASE_VOC_INSIGHT.sageOptions[0].id,
  );
  const [activeClusterId, setActiveClusterId] = React.useState<string>(
    CASE_VOC_INSIGHT.clusters[0].id,
  );

  const singleMode = data.singleAiMode;
  const activeSage =
    data.sageOptions.find((o) => o.id === selectedSageId) ?? data.sageOptions[0];
  const activeCluster =
    data.clusters.find((c) => c.id === activeClusterId) ?? data.clusters[0];

  const deltaVsSingleWan = Number((activeSage.netProfitWan - singleMode.netProfitWan).toFixed(1));

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-background p-4 sm:p-6">
      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3.5">
        {switcher}
        <span className="text-xs tabular-nums text-muted-foreground">
          {isEn
            ? "Kovra S4 Sterilizer · 90d vs. 10 Rivals"
            : "Kovra S4 台面洗消烘一体机 · 90 天对标 10 款竞品"}
        </span>
      </div>

      <CaseContextBar facts={data.facts} experts={data.experts} isEn={isEn} />

      <div className="space-y-4">
        {/* Compact Top Decision Cards */}
        <div className="grid items-stretch gap-3.5 lg:grid-cols-[minmax(0,0.88fr)_minmax(0,1.12fr)] lg:gap-4">
          <CompactBlindspotCard
            label={singleMode.label}
            headline={singleMode.headline}
            summary={
              isEn
                ? "Scanned own review keywords only—saw 22.5% value praise and pushed new colors, missing a +2.2pp fault gap vs. 10 rivals and 0.7% overheat flags risking takedown."
                : "只扫自家评论词频，看见 22.5% 夸性价比就建议出新色加投；没对比 10 款竞品发现供水故障高出 2.2pp，也漏掉仅占 0.7% 却会触发下架的过热原话。"
            }
            impactLabel={isEn ? "Return rate" : "退货结果"}
            impactValue="13.6%"
            lossLabel={isEn ? "90-day net loss" : "90 天净亏损"}
            lossValue={isEn ? "-¥84K" : "-¥8.4 万"}
            isEn={isEn}
          />

          <div
            data-optimal-card
            className="surface-optical-ring sm-spot flex h-full min-w-0 flex-col justify-between rounded-[12px] border-t-2 border-t-primary bg-background p-4 sm:px-5 sm:py-4"
          >
            <div>
              <OptimalHeaderWithStrategyTabs
                recommended={activeSage.recommended}
                options={data.sageOptions}
                activeId={activeSage.id}
                onChange={setSelectedSageId}
                ariaLabel={isEn ? "Switch VOC retooling strategy" : "切换 VOC 改款决策方案"}
                isEn={isEn}
              />
              <h3 className="mt-2.5 text-[15px] font-semibold leading-snug text-balance text-foreground">
                {activeSage.headline}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                {activeSage.optimalReason}
              </p>
            </div>

            <div data-optimal-footer className="mt-4 border-t border-border pt-3">
              <div className="flex flex-wrap items-end justify-between gap-4 tabular-nums">
                <div>
                  <div className="text-micro font-medium text-muted-foreground">
                    {isEn ? "90-day net" : "90 天净贡献"}
                  </div>
                  <div className="mt-1 whitespace-nowrap text-3xl font-bold leading-none tracking-[-0.025em] text-primary sm:text-[36px]">
                    <SlidingNumber
                      value={isEn ? Math.round(activeSage.netProfitWan * 10) : activeSage.netProfitWan}
                      decimals={isEn ? 0 : 1}
                      prefix="+¥"
                      suffix={isEn ? "K" : " 万"}
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-end gap-4">
                  <div>
                    <div className="text-micro font-medium text-muted-foreground">
                      {isEn ? "Est. return" : "预期退货率"}
                    </div>
                    <div className="mt-1 whitespace-nowrap text-lg font-semibold leading-tight text-foreground">
                      <SlidingNumber value={activeSage.returnRatePct} decimals={1} suffix="%" />
                    </div>
                  </div>
                  <div className="rounded-lg bg-primary-soft px-3 py-1.5 text-right ring-1 ring-primary/15">
                    <div className="text-micro font-medium text-primary">
                      {isEn ? "vs. siloed AI" : "比普通 AI 多赚"}
                    </div>
                    <div className="mt-0.5 whitespace-nowrap text-lg font-bold leading-tight text-primary">
                      <SlidingNumber
                        value={isEn ? Math.round(deltaVsSingleWan * 10) : deltaVsSingleWan}
                        decimals={isEn ? 0 : 1}
                        prefix="+¥"
                        suffix={isEn ? "K" : " 万"}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Rich VOC Workbench Cockpit (Inspired by voc-workbench/#/workbench) */}
        <VocWorkbenchVisual
          clusters={data.clusters}
          activeCluster={activeCluster}
          onSelectCluster={setActiveClusterId}
          activeSage={activeSage}
          singleReturnPct={singleMode.returnRatePct}
          singleNetWan={singleMode.netProfitWan}
          sourceSplit={data.sourceSplit}
          isEn={isEn}
          reducedMotion={reducedMotion}
        />
      </div>
    </div>
  );
}

export function LiveExperienceSection() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const [activeCase, setActiveCase] = React.useState<"inventory" | "voc">("inventory");
  const [hasSwitched, setHasSwitched] = React.useState(false);
  const [reducedMotion, setReducedMotion] = React.useState(false);

  React.useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const caseTabs = [
    {
      id: "inventory" as const,
      code: isEn ? "Case 01" : "案例 01",
      label: isEn ? "Stockout vs. Ad Scale" : "断货边缘，广告还加吗",
    },
    {
      id: "voc" as const,
      code: isEn ? "Case 02" : "案例 02",
      label: isEn ? "Stuck at 4.2★: Push Volume or Fix First?" : "评分卡在 4.2★，继续冲量还是先改品",
    },
  ];

  const caseSwitcherNode = (
    <TabsList
      variant="segmented"
      mobileScroll
      activeKey={activeCase}
      aria-label={isEn ? "Select live case study" : "选择实景案例演示"}
      className="case-dossier-list"
    >
      {caseTabs.map((item) => (
        <TabsTrigger
          key={item.id}
          id={`case-tab-${item.id}`}
          value={item.id}
          variant="segmented"
          className="case-dossier-trigger gap-1.5"
        >
          <span className="text-xs opacity-70 tabular-nums">{item.code}</span>
          <span>{item.label}</span>
        </TabsTrigger>
      ))}
    </TabsList>
  );

  return (
    <section
      id="live-experience"
      aria-labelledby="experience-title"
      className="scroll-mt-24 section-y"
    >
      <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
        <InView>
          <Tabs
            value={activeCase}
            onValueChange={(value) => {
              setHasSwitched(true);
              setActiveCase(value as "inventory" | "voc");
            }}
          >
            <div className="min-w-0">
              <h2
                id="experience-title"
                className="text-xl leading-[1.3] font-semibold tracking-normal text-balance text-foreground lg:text-section"
              >
                {isEn
                  ? "Generic AI answers one question; Sage teams find the optimum"
                  : "普通 AI 只答一个问题，Sage 多岗联合找出最优解"}
              </h2>
              <p className="mt-3 text-base leading-[1.65] text-muted-foreground text-pretty lg:whitespace-nowrap lg:text-lg">
                {isEn
                  ? "Compare siloed AI blindspots against cross-functional simulations across two live cases."
                  : "以两组实景案例，直观对比单点 AI 盲区误判与多专家联合推演后的全局最优决策。"}
              </p>
            </div>

            <TabsContent value="inventory" id="case-panel-inventory" className="mt-6 lg:mt-8">
              <motion.div
                key="inventory"
                initial={hasSwitched && !reducedMotion ? { opacity: 0, y: 4 } : false}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
              >
                <StockConflictSandbox
                  switcher={caseSwitcherNode}
                  isEn={isEn}
                  reducedMotion={reducedMotion}
                />
              </motion.div>
            </TabsContent>
            <TabsContent value="voc" id="case-panel-voc" className="mt-6 lg:mt-8">
              <motion.div
                key="voc"
                initial={hasSwitched && !reducedMotion ? { opacity: 0, y: 4 } : false}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
              >
                <VocInsightSandbox
                  switcher={caseSwitcherNode}
                  isEn={isEn}
                  reducedMotion={reducedMotion}
                />
              </motion.div>
            </TabsContent>
          </Tabs>
        </InView>
      </div>
    </section>
  );
}
