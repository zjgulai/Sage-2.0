"use client";

import * as React from "react";
import { motion } from "motion/react";
import type { VocEvidenceCluster, VocOption } from "@/data/sage-data";
import { cn } from "@/lib/utils";

interface VocWorkbenchVisualProps {
  clusters: VocEvidenceCluster[];
  activeCluster: VocEvidenceCluster;
  onSelectCluster: (id: VocEvidenceCluster["id"]) => void;
  activeSage: VocOption;
  singleReturnPct: number;
  singleNetWan: number;
  sourceSplit: {
    publicCount: number;
    privateCount: number;
    publicPct: number;
    privatePct: number;
  };
  isEn: boolean;
  reducedMotion: boolean;
}

const ROOT_COLORS = ["var(--sage-steel-deep)", "var(--sage-steel)", "var(--border-strong)"];
const NOISE_STROKE_COLORS = ["var(--muted-foreground)", "var(--border-strong)", "var(--border)"];
const DONUT_R = 30;
const DONUT_C = 2 * Math.PI * DONUT_R;

function buildSmoothSpline(values: number[], w: number, h: number, padTop: number, padBottom: number) {
  const maxV = Math.max(4, ...values);
  const minV = 0;
  const usableH = h - padTop - padBottom;
  const stepX = values.length > 1 ? w / (values.length - 1) : 0;

  const pts = values.map((v, i) => ({
    x: i * stepX,
    y: padTop + (1 - (v - minV) / (maxV - minV)) * usableH,
    v,
    i,
  }));

  if (pts.length === 0) return { line: "", area: "", peak: { x: 0, y: 0, v: 0, i: 0 } };

  let line = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const cx = ((p0.x + p1.x) / 2).toFixed(1);
    line += ` C${cx},${p0.y.toFixed(1)} ${cx},${p1.y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
  }

  const baseY = h - padBottom;
  const area = `${line} L${pts[pts.length - 1].x.toFixed(1)},${baseY.toFixed(1)} L${pts[0].x.toFixed(1)},${baseY.toFixed(1)} Z`;

  let peak = pts[0];
  for (const p of pts) {
    if (p.v > peak.v) peak = p;
  }

  return { line, area, peak };
}

export function VocWorkbenchVisual({
  clusters,
  activeCluster,
  onSelectCluster,
  activeSage,
  singleReturnPct,
  singleNetWan,
  sourceSplit,
  isEn,
  reducedMotion,
}: VocWorkbenchVisualProps) {
  const [quoteIdx, setQuoteIdx] = React.useState(0);
  const pulseGradId = React.useId().replace(/:/g, "");

  React.useEffect(() => {
    setQuoteIdx(0);
  }, [activeCluster.id]);

  const riskClusters = clusters.filter((c) => c.kind === "risk");
  const noiseClusters = clusters.filter((c) => c.kind === "blindspot");

  const spline = React.useMemo(
    () => buildSmoothSpline(activeCluster.weeklyPulse, 360, 78, 12, 8),
    [activeCluster.weeklyPulse],
  );

  const deltaVsSingleWan = Number((activeSage.netProfitWan - singleNetWan).toFixed(1));
  const activeQuote = activeCluster.quotes[quoteIdx % activeCluster.quotes.length] ?? activeCluster.quote;

  const sageShortLabel = activeSage.shortLabel.replace(/^(推荐 · |备选 · |基准 · |Optimal · |Alt · |Baseline · )/, "");

  const donutSegments = React.useMemo(() => {
    let accPct = 0;
    return activeCluster.rootCauses.map((rc, idx) => {
      const dashLen = Math.max(0, (rc.pct / 100) * DONUT_C - 1.5);
      const dashOffset = -((accPct / 100) * DONUT_C);
      accPct += rc.pct;
      const color =
        activeCluster.kind === "risk"
          ? (ROOT_COLORS[idx] ?? "var(--border-strong)")
          : (NOISE_STROKE_COLORS[idx] ?? "var(--border)");
      return { ...rc, dashLen, dashOffset, color };
    });
  }, [activeCluster.rootCauses, activeCluster.kind]);

  const renderSignalRow = (cluster: VocEvidenceCluster) => {
    const selected = cluster.id === activeCluster.id;
    const isRisk = cluster.kind === "risk";
    return (
      <button
        key={cluster.id}
        data-rhythm-card
        type="button"
        aria-pressed={selected}
        onClick={() => onSelectCluster(cluster.id)}
        onMouseEnter={() => onSelectCluster(cluster.id)}
        onFocus={() => onSelectCluster(cluster.id)}
        className={cn(
          "relative w-full rounded-[9px] border px-3 py-2 text-left transition-colors cursor-pointer",
          selected
            ? "border-[var(--sage-steel)]/35 bg-[var(--sage-steel-soft)]/70"
            : "border-transparent bg-transparent hover:border-border hover:bg-background/80",
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span
              className={cn(
                "h-1.5 w-1.5 shrink-0 rounded-full",
                isRisk ? "bg-primary" : "bg-muted-foreground/60",
              )}
              aria-hidden="true"
            />
            <span className="truncate text-[13px] font-semibold text-foreground">
              {cluster.label}
            </span>
          </div>
          <span
            data-rhythm-metric
            className={cn(
              "shrink-0 text-xs font-semibold tabular-nums whitespace-nowrap",
              isRisk ? "text-[var(--sage-steel-deep)]" : "text-muted-foreground",
            )}
          >
            {cluster.sharePct}%
          </span>
        </div>

        <div className="mt-1 flex items-center justify-between gap-2 pl-3.5 text-xs tabular-nums">
          <span className="whitespace-nowrap text-muted-foreground">
            {cluster.mentionCount}
          </span>
          <span
            className={cn(
              "whitespace-nowrap font-medium",
              isRisk ? "text-[var(--sage-steel)]" : "text-muted-foreground",
            )}
          >
            {cluster.vsCompDelta} {isEn ? "vs med." : "较竞品"}
          </span>
        </div>
      </button>
    );
  };

  return (
    <div className="space-y-3.5 rounded-[12px] border border-border bg-surface-subtle/60 p-4 sm:px-5 sm:py-4">
      {/* Main Workbench Grid: Left Signal Rail + Center Bridge + Right Diagnostic Cockpit */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,0.34fr)_minmax(0,0.66fr)] lg:gap-0 lg:items-stretch">
        {/* LEFT RAIL: Prioritized Signal Stream + Clean Numeric Source Split */}
        <div className="flex flex-col justify-between gap-3 rounded-[10px] border border-border bg-background p-3.5 lg:rounded-r-none lg:border-r-border/70">
          <div className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-border pb-2 text-xs">
              <span className="font-semibold text-foreground">
                {isEn ? "Key Signals" : "核心问题与卖点"}
              </span>
              <span className="tabular-nums text-muted-foreground">
                {isEn ? "vs. 10 rivals" : "对标 10 款竞品"}
              </span>
            </div>

            <div className="space-y-1">
              <div className="px-1 text-xs font-medium text-muted-foreground">
                {isEn ? `Safety & key defects · ${riskClusters.length}` : `安全与核心短板 · ${riskClusters.length}`}
              </div>
              {riskClusters.map(renderSignalRow)}
            </div>

            <div className="space-y-1 border-t border-dashed border-border pt-2">
              <div className="px-1 text-xs font-medium text-muted-foreground">
                {isEn ? `Positive praise · ${noiseClusters.length}` : `正向高评卖点 · ${noiseClusters.length}`}
              </div>
              {noiseClusters.map(renderSignalRow)}
            </div>
          </div>

          {/* Multi-Source Omni-Channel Numeric Readout (no redundant bar) */}
          <div className="space-y-1.5 border-t border-border pt-2.5 text-xs">
            <div className="font-medium text-foreground/85">
              {isEn ? "Reviews vs. tickets" : "评论与工单构成"}
            </div>
            <div className="grid grid-cols-2 divide-x divide-border rounded-[7px] border border-border/80 bg-surface-subtle/60 tabular-nums">
              <div className="px-2.5 py-1.5">
                <div className="text-muted-foreground">{isEn ? "Public" : "公开评论"}</div>
                <div className="mt-0.5 font-semibold text-foreground">
                  {sourceSplit.publicCount.toLocaleString()}
                  <span className="ml-1 font-normal text-muted-foreground">{sourceSplit.publicPct}%</span>
                </div>
              </div>
              <div className="px-2.5 py-1.5">
                <div className="text-muted-foreground">{isEn ? "Tickets" : "售后与私域"}</div>
                <div className="mt-0.5 font-semibold text-foreground">
                  {sourceSplit.privateCount}
                  <span className="ml-1 font-normal text-muted-foreground">{sourceSplit.privatePct}%</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT COCKPIT: 4 KPI Impact Strip + 12W Pulse Curve + Root-Cause Donut + Quote Evidence */}
        <div className="relative flex flex-col justify-between gap-3 rounded-[10px] border border-border bg-background p-4 sm:px-5 sm:py-3.5 lg:rounded-l-none lg:border-l-0">
          {/* Desktop subtle bridge glyph */}
          <span
            aria-hidden="true"
            className="hidden lg:inline-flex items-center justify-center absolute -left-[11px] top-[68px] h-5 w-5 rounded-full border border-[var(--sage-steel)]/30 bg-background shadow-sm"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--sage-steel)]" />
          </span>

          {/* Cockpit Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={cn(
                    "inline-flex items-center rounded-[6px] px-2 py-0.5 text-xs font-semibold whitespace-nowrap",
                    activeCluster.kind === "risk"
                      ? "border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] text-[var(--sage-steel-deep)]"
                      : "border border-border bg-surface-subtle text-muted-foreground",
                  )}
                >
                  {activeCluster.priorityTag}
                </span>
                <h4 className="text-[15px] font-semibold text-foreground">
                  {activeCluster.label}
                </h4>
              </div>
            </div>
            <span className="text-xs font-medium tabular-nums text-[var(--sage-steel-deep)] whitespace-nowrap">
              {isEn
                ? `${activeCluster.vsCompDelta} vs. 10-comp median`
                : `较 10 竞品中位 ${activeCluster.vsCompDelta}`}
            </span>
          </div>

          {/* 4-Column Quantitative KPI Strip (Hairline Separation per DESIGN.md) */}
          <div className="grid grid-cols-2 gap-px overflow-hidden rounded-[8px] border border-border/80 bg-border/70 xl:grid-cols-4">
            <div className="bg-surface-subtle/90 px-3 py-2">
              <div className="text-xs text-muted-foreground">
                {isEn ? "Topic share" : activeCluster.kind === "risk" ? "退货归因占比" : "好评提及占比"}
              </div>
              <div className="mt-0.5 flex items-baseline gap-1.5 tabular-nums">
                <span className="text-base font-bold leading-5 text-foreground">{activeCluster.sharePct}%</span>
                <span className="text-xs text-muted-foreground">{activeCluster.mentionCount}</span>
              </div>
            </div>
            <div className="bg-surface-subtle/90 px-3 py-2">
              <div className="text-xs text-muted-foreground">
                {isEn ? "10-comp median" : "10 竞品基线"}
              </div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 tabular-nums">
                <span className="text-base font-bold leading-5 text-foreground">{activeCluster.compBaseline}</span>
                <span className="text-xs font-medium text-[var(--sage-steel)]">{activeCluster.vsCompDelta}</span>
              </div>
            </div>
            <div className="bg-surface-subtle/90 px-3 py-2">
              <div className="text-xs text-muted-foreground">
                {isEn ? "Peak window" : "爆发时间窗"}
              </div>
              <div className="mt-0.5 text-xs font-semibold leading-5 text-foreground">
                {activeCluster.burstWindow}
              </div>
            </div>
            <div className="bg-surface-subtle/90 px-3 py-2">
              <div className="text-xs text-muted-foreground">
                {isEn ? "Channels" : "来源分布"}
              </div>
              <div className="mt-0.5 text-xs font-medium leading-5 text-foreground/85">
                {activeCluster.channelSource}
              </div>
            </div>
          </div>

          {/* 2-Column Rich Charts: 12-Week Mention Pulse + Root-Cause Donut Ring */}
          <div className="grid gap-3 md:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
            {/* 12-Week Mention Pulse SVG Spline */}
            <div className="flex flex-col justify-between rounded-[9px] border border-border bg-surface-subtle/40 px-3.5 py-2.5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-foreground">
                  {isEn ? "12-week mention pulse" : "12 周提及脉冲"}
                </span>
                <span className="rounded-[5px] border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] px-1.5 py-0.5 text-xs font-semibold tabular-nums text-[var(--sage-steel-deep)]">
                  {activeCluster.peakLabel}
                </span>
              </div>
              <div className="mt-1.5">
                <svg
                  viewBox="0 0 360 78"
                  className="block h-[72px] w-full overflow-visible"
                  role="img"
                  aria-label={
                    isEn
                      ? `12-week mention pulse for ${activeCluster.label}`
                      : `${activeCluster.label} 近 12 周提及脉冲`
                  }
                >
                  <defs>
                    <linearGradient id={pulseGradId} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--sage-steel)" stopOpacity="0.22" />
                      <stop offset="100%" stopColor="var(--sage-steel)" stopOpacity="0.01" />
                    </linearGradient>
                  </defs>
                  <line x1={0} y1={70} x2={360} y2={70} stroke="var(--border-strong)" strokeWidth={1} />
                  <line
                    x1={0}
                    y1={39}
                    x2={360}
                    y2={39}
                    stroke="var(--border)"
                    strokeWidth={1}
                    strokeDasharray="3 3"
                  />
                  <motion.path
                    key={`${activeCluster.id}-area`}
                    initial={reducedMotion ? false : { opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.24 }}
                    d={spline.area}
                    fill={`url(#${pulseGradId})`}
                  />
                  <motion.path
                    key={`${activeCluster.id}-line`}
                    initial={reducedMotion ? false : { opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.24 }}
                    d={spline.line}
                    fill="none"
                    stroke={activeCluster.kind === "risk" ? "var(--sage-steel)" : "var(--muted-foreground)"}
                    strokeWidth={2.25}
                    strokeLinecap="round"
                  />
                  <circle
                    cx={spline.peak.x}
                    cy={spline.peak.y}
                    r={4}
                    fill="var(--background)"
                    stroke={activeCluster.kind === "risk" ? "var(--sage-steel)" : "var(--muted-foreground)"}
                    strokeWidth={2.25}
                  />
                </svg>
                <div className="mt-1 flex items-center justify-between text-xs leading-4 text-muted-foreground">
                  <span>{isEn ? "12w ago" : "12 周前"}</span>
                  <span>{isEn ? "6w ago" : "6 周前"}</span>
                  <span>{isEn ? "Recent" : "近期"}</span>
                </div>
              </div>
            </div>

            {/* Root-Cause SVG Donut Ring + Top-3 Legend */}
            <div className="flex flex-col justify-between rounded-[9px] border border-border bg-surface-subtle/40 px-3.5 py-2.5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-foreground">
                  {isEn ? "Root-cause split" : "根因拆解占比"}
                </span>
                <span className="text-muted-foreground">
                  {isEn ? "Top 3 drivers" : "Top 3 归因"}
                </span>
              </div>

              <div className="mt-2 flex items-center gap-3">
                <svg
                  viewBox="0 0 80 80"
                  className="h-[74px] w-[74px] shrink-0 select-none"
                  role="img"
                  aria-label={
                    isEn
                      ? `Root cause ring chart for ${activeCluster.label}`
                      : `${activeCluster.label} 根因拆解环形图`
                  }
                >
                  <circle
                    cx={40}
                    cy={40}
                    r={DONUT_R}
                    fill="none"
                    stroke="var(--border)"
                    strokeWidth={9}
                  />
                  <g transform="rotate(-90 40 40)">
                    {donutSegments.map((seg) => (
                      <circle
                        key={seg.label}
                        cx={40}
                        cy={40}
                        r={DONUT_R}
                        fill="none"
                        stroke={seg.color}
                        strokeWidth={9}
                        strokeDasharray={`${seg.dashLen.toFixed(2)} ${DONUT_C.toFixed(2)}`}
                        strokeDashoffset={seg.dashOffset.toFixed(2)}
                        className="transition-[stroke-dasharray,stroke-dashoffset] duration-300"
                      />
                    ))}
                  </g>
                  <text
                    x={40}
                    y={39}
                    textAnchor="middle"
                    fontSize={14}
                    fontWeight={700}
                    fill="var(--foreground)"
                  >
                    {activeCluster.rootCauses[0]?.pct ?? 0}%
                  </text>
                  <text
                    x={40}
                    y={53}
                    textAnchor="middle"
                    fontSize={12}
                    fill="var(--muted-foreground)"
                  >
                    {isEn ? "Top" : "主因"}
                  </text>
                </svg>

                <ul className="min-w-0 flex-1 space-y-1.5 text-xs">
                  {donutSegments.map((seg) => (
                    <li key={seg.label} className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2 text-foreground/85">
                        <span
                          className="h-2 w-2 shrink-0 rounded-full"
                          style={{ backgroundColor: seg.color }}
                          aria-hidden="true"
                        />
                        <span className="truncate">{seg.label}</span>
                      </span>
                      <span className="shrink-0 font-semibold tabular-nums text-foreground">
                        {seg.pct}%
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          {/* Highlighted Verbatim Quote + Competitor Insight + Active Strategy Resolution */}
          <div className="space-y-2 rounded-[9px] border border-border bg-surface-subtle/50 px-3.5 py-2.5 text-xs">
            <div className="flex items-start justify-between gap-3">
              <p className="text-[13px] leading-[1.5] font-medium text-foreground">
                {activeQuote}
              </p>
              <div className="flex shrink-0 items-center gap-1 tabular-nums">
                <button
                  type="button"
                  aria-label={isEn ? "Previous quote" : "上一条原话"}
                  onClick={() =>
                    setQuoteIdx((prev) => (prev - 1 + activeCluster.quotes.length) % activeCluster.quotes.length)
                  }
                  className="inline-flex h-6 w-6 items-center justify-center rounded-[6px] border border-border bg-background text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  ‹
                </button>
                <span className="min-w-[28px] text-center text-muted-foreground">
                  {quoteIdx + 1}/{activeCluster.quotes.length}
                </span>
                <button
                  type="button"
                  aria-label={isEn ? "Next quote" : "下一条原话"}
                  onClick={() => setQuoteIdx((prev) => (prev + 1) % activeCluster.quotes.length)}
                  className="inline-flex h-6 w-6 items-center justify-center rounded-[6px] border border-border bg-background text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  ›
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 border-t border-border/80 pt-2">
              <span className="inline-flex shrink-0 items-center rounded-[5px] border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] px-1.5 py-0.5 text-xs font-semibold text-[var(--sage-steel-deep)]">
                {isEn ? "Rival Insight" : "竞品洞察"}
              </span>
              <span className="min-w-0 flex-1 leading-[1.5] text-foreground/90">
                {activeCluster.compInsight}
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2">
              <span className="inline-flex items-center rounded-[5px] border border-border bg-background px-2 py-0.5 text-muted-foreground">
                {activeCluster.evidenceMeta}
              </span>
              <span className="font-semibold leading-[1.5] text-[var(--sage-steel-deep)]">
                {sageShortLabel}
                {isEn ? ": " : "："}
                {activeSage.resolutions[activeCluster.id]}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Single-Row Zero-Axis Net Contribution Bar (matches Case 01, no bar overload) */}
      <div className="grid items-center gap-3 border-t border-border pt-3 text-xs sm:grid-cols-[152px_1fr_auto]">
        <span className="font-semibold text-foreground/85">
          {isEn ? "90-day net vs. ¥0" : "90 天净贡献零轴对比"}
        </span>
        <div className="space-y-1">
          <div className="relative flex h-5 items-center tabular-nums">
            <div className="flex w-1/2 items-center justify-end gap-1.5 pr-1">
              <span className="whitespace-nowrap text-xs font-semibold text-foreground">
                {isEn ? `-¥${Math.round(Math.abs(singleNetWan) * 10)}K` : `-¥${Math.abs(singleNetWan).toFixed(1)} 万`}
              </span>
              <div
                className="h-3.5 shrink-0 rounded-l-[4px] bg-muted-foreground/55"
                style={{ width: `${(Math.abs(singleNetWan) / 10) * 72}%` }}
              />
            </div>
            <div className="h-5 w-[1.5px] shrink-0 bg-foreground/75" />
            <div className="flex w-1/2 items-center justify-start gap-1.5 pl-1">
              <div
                className="h-3.5 shrink-0 rounded-r-[4px] bg-primary transition-[width] duration-300"
                style={{ width: `${(activeSage.netProfitWan / 10) * 72}%` }}
              />
              <span className="whitespace-nowrap text-xs font-semibold text-primary">
                {isEn ? `+¥${Math.round(activeSage.netProfitWan * 10)}K` : `+¥${activeSage.netProfitWan.toFixed(1)} 万`}
              </span>
            </div>
          </div>
          <div className="flex justify-between text-xs leading-4 text-muted-foreground tabular-nums">
            <span>{isEn ? "-¥100K (siloed)" : "-¥10 万（普通 AI 净亏）"}</span>
            <span className="font-medium text-foreground/80">{isEn ? "¥0 break-even" : "¥0 盈亏平衡"}</span>
            <span>{isEn ? "+¥100K (Sage)" : "+¥10 万（Sage 净贡献）"}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-fit rounded-[6px] border border-border bg-background px-2.5 py-1 font-medium tabular-nums text-foreground whitespace-nowrap">
            {isEn
              ? `Returns ${singleReturnPct.toFixed(1)}% → ${activeSage.returnRatePct.toFixed(1)}%`
              : `退货率 ${singleReturnPct.toFixed(1)}% → ${activeSage.returnRatePct.toFixed(1)}%`}
          </span>
          <span className="w-fit rounded-[6px] border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] px-2.5 py-1 font-semibold tabular-nums text-[var(--sage-steel-deep)] whitespace-nowrap">
            {isEn ? `Gap +¥${Math.round(deltaVsSingleWan * 10)}K` : `净差额 +¥${deltaVsSingleWan.toFixed(1)} 万`}
          </span>
        </div>
      </div>
    </div>
  );
}
