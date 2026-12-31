"use client";

import * as React from "react";
import { motion } from "motion/react";

interface StockTrajectoryChartProps {
  singleLabel: string;
  singleTrajectory: number[];
  singleOutOfStockDays: number;
  sageOptionId: string;
  sageLabel: string;
  sageTrajectory: number[];
  sageOutOfStockDays: number;
  summaryTag: string;
  dayRange: [number, number];
  activeDay: number;
  onChangeDay: (day: number) => void;
  animateOnChange: boolean;
  reducedMotion: boolean;
  isEn: boolean;
}

const VB_W = 1000;
const VB_H = 192;
const X0 = 48;
const X1 = 980;
const Y0 = 32;
const Y1 = 164;
const MAX_UNITS = 900;
const PLOT_W = X1 - X0;
const PLOT_H = Y1 - Y0;
const STEP = PLOT_W / 13;

function ptX(idx: number): number {
  return X0 + idx * STEP;
}

function ptY(val: number): number {
  const clamped = Math.max(0, Math.min(MAX_UNITS, val));
  return Y1 - (clamped / MAX_UNITS) * PLOT_H;
}

function toPolylinePoints(values: number[]): string {
  return values.map((val, i) => `${ptX(i).toFixed(1)},${ptY(val).toFixed(1)}`).join(" ");
}

export function StockTrajectoryChart({
  singleLabel,
  singleTrajectory,
  singleOutOfStockDays,
  sageOptionId,
  sageLabel,
  sageTrajectory,
  sageOutOfStockDays,
  summaryTag,
  dayRange,
  activeDay,
  onChangeDay,
  animateOnChange,
  reducedMotion,
  isEn,
}: StockTrajectoryChartProps) {
  const svgRef = React.useRef<SVGSVGElement>(null);
  const draggingRef = React.useRef(false);

  const safeDay = Math.max(1, Math.min(14, activeDay));
  const dayIdx = safeDay - 1;
  const cursorX = ptX(dayIdx);
  const singleVal = singleTrajectory[dayIdx] ?? 0;
  const sageVal = sageTrajectory[dayIdx] ?? 0;

  const [startDay, endDay] = dayRange;
  const bandRawX = startDay === endDay ? ptX(startDay - 1) - STEP * 0.45 : ptX(startDay - 1);
  const bandRawEnd = startDay === endDay ? ptX(endDay - 1) + STEP * 0.45 : ptX(endDay - 1);
  const bandX = Math.max(X0, bandRawX);
  const bandWidth = Math.max(STEP * 0.7, Math.min(X1, bandRawEnd) - bandX);

  const singlePoints = React.useMemo(() => toPolylinePoints(singleTrajectory), [singleTrajectory]);
  const sagePoints = React.useMemo(() => toPolylinePoints(sageTrajectory), [sageTrajectory]);
  const sageAreaPath = React.useMemo(() => {
    if (!sageTrajectory.length) return "";
    const coords = sageTrajectory.map((v, i) => `${ptX(i).toFixed(1)},${ptY(v).toFixed(1)}`);
    return `M${X0},${Y1} L${coords.join(" L")} L${X1},${Y1} Z`;
  }, [sageTrajectory]);

  const zeroStartIdx = singleTrajectory.findIndex((v) => v <= 0);
  const zeroEndIdx = (() => {
    let last = -1;
    for (let i = 0; i < singleTrajectory.length; i++) {
      if (singleTrajectory[i] <= 0) last = i;
    }
    return last;
  })();

  const day4X = ptX(3);
  const day12X = ptX(11);
  const gradientId = React.useId().replace(/:/g, "");

  const milestoneIndices =
    sageOptionId === "hold" ? [0, 5, 11, 13] : [0, 3, 11, sageTrajectory.length - 1];

  const callout1Text =
    sageOptionId === "expedite"
      ? isEn
        ? "Day 4 · Air +600"
        : "第 4 天 空运 +600"
      : sageOptionId === "control"
        ? isEn
          ? "Day 4 · Pace Stock"
          : "第 4 天 控投保安全线"
        : isEn
          ? "Day 6 · 6d Stockout"
          : "第 6 天起 断货 6 天";

  const callout2Text = isEn ? "Day 12 · Sea Arrival" : "第 12 天 海运入仓";
  const callout1W = isEn ? 136 : sageOptionId === "expedite" ? 134 : 148;
  const callout2W = isEn ? 142 : 126;

  const pickDayFromClientX = (clientX: number) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const vbX = ((clientX - rect.left) / rect.width) * VB_W;
    const rawIdx = Math.round((vbX - X0) / STEP);
    const clampedDay = Math.max(1, Math.min(14, rawIdx + 1));
    onChangeDay(clampedDay);
  };

  return (
    <div className="space-y-2.5">
      {/* Legend Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
          <span className="font-semibold text-foreground">
            {isEn ? "14-day available inventory (units)" : "14 天可售库存走势对比（件）"}
          </span>
          <span className="inline-flex items-center gap-1.5 text-muted-foreground whitespace-nowrap">
            <span
              className="h-0 w-4 shrink-0 border-t-2 border-dashed border-muted-foreground"
              aria-hidden="true"
            />
            <span>{singleLabel}</span>
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-foreground/85 whitespace-nowrap">
            <span
              className="h-[2.5px] w-4 shrink-0 rounded-full bg-[var(--sage-steel)]"
              aria-hidden="true"
            />
            <span>{sageLabel}</span>
          </span>
        </div>
        <span className="inline-flex items-center rounded-[6px] border border-[var(--sage-steel)]/20 bg-[var(--sage-steel-soft)] px-2 py-0.5 text-xs font-semibold tabular-nums text-[var(--sage-steel-deep)] whitespace-nowrap">
          {summaryTag}
        </span>
      </div>

      {/* Live Day-Scrubber HUD Strip */}
      <div
        role="status"
        aria-live="polite"
        className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 rounded-lg bg-background px-3 py-2 text-caption ring-1 ring-foreground/6 tabular-nums"
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="rounded-sm bg-primary px-2 py-0.5 font-mono text-micro font-semibold text-primary-foreground">
            {isEn ? `Day ${safeDay}` : `第 ${safeDay} 天`}
          </span>
          <span className="text-muted-foreground">
            {isEn ? "Siloed AI:" : "普通 AI："}{" "}
            <strong className="font-semibold text-foreground">
              {isEn ? `${singleVal} units` : `${singleVal} 件`}
              {singleVal <= 0
                ? isEn
                  ? " (Stockout)"
                  : "（断货失位）"
                : ""}
            </strong>
          </span>
          <span aria-hidden="true" className="text-border-strong">
            |
          </span>
          <span className="text-muted-foreground">
            {isEn ? "Sage:" : "Sage："}{" "}
            <strong className="font-semibold text-primary">
              {isEn ? `${sageVal} units` : `${sageVal} 件`}
              {sageVal <= 0
                ? isEn
                  ? " (Stockout)"
                  : "（断货）"
                : isEn
                  ? " (In stock)"
                  : "（正常在售）"}
            </strong>
          </span>
        </div>
        <span className="text-micro font-medium text-muted-foreground whitespace-nowrap">
          {isEn
            ? `Spread: ${sageVal - singleVal >= 0 ? "+" : ""}${sageVal - singleVal} units`
            : `库存差：${sageVal - singleVal >= 0 ? "+" : ""}${sageVal - singleVal} 件`}
        </span>
      </div>

      {/* Interactive Scrubbable SVG Plot */}
      <div className="w-full overflow-x-auto">
        <svg
          ref={svgRef}
          role="img"
          aria-label={
            isEn
              ? `14-day stock curve: ${sageLabel} (${sageOutOfStockDays}d stockout) vs ${singleLabel} (${singleOutOfStockDays}d stockout)`
              : `未来 14 天可售库存对比：${sageLabel}（断货 ${sageOutOfStockDays} 天）对比${singleLabel}（断货 ${singleOutOfStockDays} 天）`
          }
          viewBox={`0 0 ${VB_W} ${VB_H}`}
          onPointerDown={(e) => {
            draggingRef.current = true;
            e.currentTarget.setPointerCapture(e.pointerId);
            pickDayFromClientX(e.clientX);
          }}
          onPointerMove={(e) => {
            if (draggingRef.current) {
              pickDayFromClientX(e.clientX);
            }
          }}
          onPointerUp={() => {
            draggingRef.current = false;
          }}
          onPointerCancel={() => {
            draggingRef.current = false;
          }}
          className="block h-[188px] w-full min-w-[600px] cursor-ew-resize select-none touch-none"
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--sage-steel)" stopOpacity="0.18" />
              <stop offset="100%" stopColor="var(--sage-steel)" stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {/* Horizontal dashed gridlines */}
          {[900, 600, 300].map((tick) => {
            const y = ptY(tick);
            return (
              <g key={tick}>
                <line
                  x1={X0}
                  y1={y}
                  x2={X1}
                  y2={y}
                  stroke="var(--border)"
                  strokeWidth={1}
                  strokeDasharray="4 4"
                />
                <text
                  x={X0 - 8}
                  y={y + 4}
                  textAnchor="end"
                  fill="var(--muted-foreground)"
                  fontSize={12}
                >
                  {tick}
                </text>
              </g>
            );
          })}
          <line x1={X0} y1={Y1} x2={X1} y2={Y1} stroke="var(--border-strong)" strokeWidth={1} />
          <text x={X0 - 8} y={Y1 + 4} textAnchor="end" fill="var(--muted-foreground)" fontSize={12}>
            0
          </text>

          {/* Active stage highlight band */}
          <rect
            data-day-range={`${startDay}-${endDay}`}
            x={bandX}
            y={Y0}
            width={bandWidth}
            height={PLOT_H}
            rx={4}
            fill="var(--sage-steel-soft)"
          />

          {/* Ordinary AI zero-stock shaded window */}
          {singleOutOfStockDays > 0 && zeroStartIdx >= 0 && zeroEndIdx >= zeroStartIdx ? (
            <g>
              <rect
                x={ptX(zeroStartIdx)}
                y={Y0}
                width={(zeroEndIdx - zeroStartIdx) * STEP}
                height={PLOT_H}
                fill="var(--muted-foreground)"
                fillOpacity={0.07}
              />
              <text
                x={(ptX(zeroStartIdx) + ptX(zeroEndIdx)) / 2 + 54}
                y={Y1 - 12}
                textAnchor="middle"
                fill="var(--muted-foreground)"
                fontSize={12}
                fontWeight={600}
              >
                {isEn
                  ? `Siloed AI ${singleOutOfStockDays}d stockout`
                  : `普通 AI 断货 ${singleOutOfStockDays} 天`}
              </text>
            </g>
          ) : null}

          {/* Vertical milestone guides (Day 4 & Day 12) */}
          <line
            x1={day4X}
            y1={26}
            x2={day4X}
            y2={Y1}
            stroke="var(--sage-steel)"
            strokeOpacity={0.28}
            strokeWidth={1}
            strokeDasharray="3 3"
          />
          <line
            x1={day12X}
            y1={26}
            x2={day12X}
            y2={Y1}
            stroke="var(--sage-steel)"
            strokeOpacity={0.28}
            strokeWidth={1}
            strokeDasharray="3 3"
          />

          {/* Area fill & curves */}
          <motion.path
            key={`${sageOptionId}-area`}
            initial={animateOnChange && !reducedMotion ? { opacity: 0 } : false}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            d={sageAreaPath}
            fill={`url(#${gradientId})`}
          />

          <polyline
            points={singlePoints}
            fill="none"
            stroke="var(--muted-foreground)"
            strokeWidth={2}
            strokeDasharray="6 4"
            strokeLinejoin="round"
          />

          <motion.polyline
            key={sageOptionId}
            initial={animateOnChange && !reducedMotion ? { opacity: 0 } : false}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            points={sagePoints}
            fill="none"
            stroke="var(--sage-steel)"
            strokeWidth={2.75}
            strokeLinejoin="round"
          />

          {/* Hollow inflection rings */}
          {milestoneIndices
            .filter((idx) => idx >= 0 && idx < sageTrajectory.length)
            .map((idx) => (
              <circle
                key={`${sageOptionId}-dot-${idx}`}
                cx={ptX(idx)}
                cy={ptY(sageTrajectory[idx])}
                r={4}
                fill="var(--background)"
                stroke="var(--sage-steel)"
                strokeWidth={2}
              />
            ))}

          {/* Interactive vertical scrubber hairline + dual active marker rings */}
          <g data-scrubber-day={safeDay}>
            <line
              x1={cursorX}
              y1={Y0 - 4}
              x2={cursorX}
              y2={Y1}
              stroke="var(--sage-steel)"
              strokeWidth={1.75}
              strokeOpacity={0.85}
            />
            <circle
              cx={cursorX}
              cy={ptY(singleVal)}
              r={5.5}
              fill="var(--background)"
              stroke="var(--muted-foreground)"
              strokeWidth={2.25}
            />
            <circle
              cx={cursorX}
              cy={ptY(sageVal)}
              r={6.5}
              fill="var(--sage-steel)"
              stroke="var(--background)"
              strokeWidth={2.5}
            />
          </g>

          {/* Top milestone badges cleanly above y=32 plot line */}
          <g>
            <rect
              x={day4X - callout1W / 2}
              y={3}
              width={callout1W}
              height={21}
              rx={6}
              fill="var(--primary-soft)"
              stroke="var(--sage-steel-rim)"
            />
            <text
              x={day4X}
              y={17}
              textAnchor="middle"
              fill="var(--sage-steel-deep)"
              fontSize={12}
              fontWeight={600}
            >
              {callout1Text}
            </text>
            <rect
              x={day12X - callout2W / 2}
              y={3}
              width={callout2W}
              height={21}
              rx={6}
              fill="var(--background)"
              stroke="var(--border-strong)"
            />
            <text
              x={day12X}
              y={17}
              textAnchor="middle"
              fill="var(--foreground)"
              fontSize={12}
              fontWeight={500}
            >
              {callout2Text}
            </text>
          </g>

          {/* X-axis day ticks */}
          {sageTrajectory.map((_, i) => {
            const isCurrent = i + 1 === safeDay;
            return (
              <text
                key={i}
                x={ptX(i)}
                y={182}
                textAnchor="middle"
                fill={isCurrent ? "var(--sage-steel-deep)" : "var(--muted-foreground)"}
                fontWeight={isCurrent ? 700 : 400}
                fontSize={12}
              >
                D{i + 1}
              </text>
            );
          })}
        </svg>
      </div>

      {/* Native Accessible Precision Range Scrubber */}
      <div className="flex items-center gap-3 px-0.5 pt-0.5">
        <span className="shrink-0 text-micro font-medium text-muted-foreground whitespace-nowrap">
          {isEn ? "Scrub Day 1–14" : "拖动查看 D1–D14"}
        </span>
        <input
          type="range"
          min={1}
          max={14}
          step={1}
          value={safeDay}
          aria-label={isEn ? "Select simulation day 1 to 14" : "拖动选择第 1 至 14 天模拟日期"}
          onChange={(e) => onChangeDay(Number(e.target.value))}
          className="chart-day-scrubber h-1.5 flex-1 cursor-pointer appearance-none rounded-full bg-surface-elevated accent-primary"
        />
        <span className="w-10 shrink-0 text-right font-mono text-micro font-semibold text-primary tabular-nums">
          D{safeDay}
        </span>
      </div>
    </div>
  );
}
