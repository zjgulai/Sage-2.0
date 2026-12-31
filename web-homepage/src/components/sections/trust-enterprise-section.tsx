"use client";

import * as React from "react";
import { motion } from "motion/react";
import { InView } from "@/components/motion/in-view";
import { AppIcon } from "@/components/ui/app-icon";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DEPLOYMENT_OPTIONS, TRUST_INSPECTOR_DATA } from "@/data/sage-data";
import { DEPLOYMENT_OPTIONS_EN, TRUST_INSPECTOR_DATA_EN } from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";
import { pageHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

type TrustTabId = "evidence" | "gate" | "receipt";

export function TrustEnterpriseSection() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const inspector = isEn ? TRUST_INSPECTOR_DATA_EN : TRUST_INSPECTOR_DATA;
  const deployOptions = isEn ? DEPLOYMENT_OPTIONS_EN : DEPLOYMENT_OPTIONS;
  const [activeTab, setActiveTab] = React.useState<TrustTabId>("gate");
  const [hasSwitched, setHasSwitched] = React.useState(false);
  const [reducedMotion, setReducedMotion] = React.useState(false);
  const [gateApproved, setGateApproved] = React.useState(false);

  React.useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const trustTabs = [
    { id: "gate" as const, label: isEn ? "Approve First" : "改动先问你" },
    { id: "evidence" as const, label: isEn ? "Evidence Included" : "结论有出处" },
    { id: "receipt" as const, label: isEn ? "14-Day Reconcile" : "14 天后对账" },
  ];

  const deployIcons: Array<Parameters<typeof AppIcon>[0]["name"]> = [
    "cloud",
    "laptop",
    "server",
  ];

  return (
    <section
      id="trust"
      aria-labelledby="trust-title"
      className="scroll-mt-24 section-y"
    >
      <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
        <InView>
          <Tabs
            value={activeTab}
            onValueChange={(value) => {
              setHasSwitched(true);
              setActiveTab(value as TrustTabId);
            }}
          >
            <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
              <div className="min-w-0">
                <h2
                  id="trust-title"
                  className="text-xl leading-[1.3] font-semibold tracking-normal text-balance text-foreground lg:text-section"
                >
                  {isEn ? "Built for live operations you can trust" : "为什么敢把真实执行交给 Sage"}
                </h2>
                <p className="mt-3 text-base leading-[1.65] text-muted-foreground text-pretty xl:whitespace-nowrap lg:text-lg">
                  {isEn
                    ? "AI drafts plans; humans own approvals, proof checks, and final P&L verification."
                    : "分析与方案由 AI 产出，关键授权、依据复核与盈亏核验归人掌控。"}
                </p>
              </div>

              <div className="min-w-0 max-w-full shrink-0">
                <TabsList
                  variant="segmented"
                  mobileScroll
                  activeKey={activeTab}
                  aria-label={isEn ? "Interactive trust verification" : "交互式信任机制验真"}
                  className="trust-console-tabs"
                >
                  {trustTabs.map((tab) => (
                    <TabsTrigger
                      key={tab.id}
                      id={`trust-tab-${tab.id}`}
                      value={tab.id}
                      variant="segmented"
                      className="trust-console-trigger"
                    >
                      <span>{tab.label}</span>
                    </TabsTrigger>
                  ))}
                </TabsList>
              </div>
            </div>

            <div className="trust-governance-window mt-7 lg:mt-8">
              <div className="trust-window-bar" aria-hidden="true">
                <span className="trust-window-dots">
                  <i />
                  <i />
                  <i />
                </span>
                <span
                  className={cn(
                    "h-2 w-2 rounded-full transition-colors",
                    activeTab === "gate" && !gateApproved
                      ? "bg-muted-foreground"
                      : "bg-primary",
                  )}
                />
              </div>

              <div className="p-5 lg:p-6">
                <TabsContent value="gate" id="trust-panel-gate">
                  <motion.div
                    key="gate"
                    initial={hasSwitched && !reducedMotion ? { opacity: 0, y: 4 } : false}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.24, ease: [0.2, 0, 0, 1] }}
                    className="grid items-stretch gap-5 lg:grid-cols-[minmax(0,1.06fr)_minmax(0,0.94fr)] lg:gap-7"
                  >
                    <div className="flex min-w-0 flex-col justify-between py-0.5">
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-foreground">
                            {isEn ? "Live changes wait for your go" : "改线上店铺，先等你点头"}
                          </span>
                          <span
                            data-status-badge
                            className={gateApproved ? "badge-steel-ok" : "badge-slate-gate"}
                          >
                            <span
                              aria-hidden="true"
                              className={cn(
                                "h-1.5 w-1.5 rounded-full",
                                gateApproved
                                  ? "bg-primary"
                                  : "bg-muted-foreground",
                              )}
                            />
                            <span>
                              {gateApproved
                                ? isEn
                                  ? "Approved"
                                  : "已确认"
                                : isEn
                                  ? "Pending"
                                  : "待确认"}
                            </span>
                          </span>
                        </div>

                        <h3 className="mt-3 text-base font-semibold leading-snug tracking-normal text-balance text-foreground">
                          {inspector.gateSimulator.targetAction}
                        </h3>
                        <p className="mt-1.5 text-sm text-muted-foreground">
                          {inspector.gateSimulator.scopeSummary}
                        </p>
                      </div>

                      <div className="mt-4 rounded-xl border border-border bg-surface-subtle px-4">
                        <div className="flex flex-col gap-1 border-b border-border py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                          <span className="shrink-0 text-sm font-semibold text-foreground">
                            {isEn ? "Pending diff" : "待审内容"}
                          </span>
                          <span className="trust-diff-value tabular-nums">
                            {isEn ? "6 images · bullets · +15% budget" : "主图 6 张 · 五点 · 预算 +15%"}
                          </span>
                        </div>

                        <div className="flex flex-col gap-1 border-b border-border py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4">
                          <span className="shrink-0 text-sm font-semibold text-foreground">
                            {isEn ? "AI scope" : "AI 权限"}
                          </span>
                          <span className="text-sm text-muted-foreground">
                            {isEn
                              ? "Drafts and proof only—never pushes live."
                              : "只出草稿和依据，不会直接写入。"}
                          </span>
                        </div>

                        <div className="flex flex-col gap-1 py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4">
                          <span
                            className={cn(
                              "shrink-0 text-sm font-semibold",
                              gateApproved ? "text-primary" : "text-foreground",
                            )}
                          >
                            {gateApproved
                              ? isEn
                                ? "Audit log"
                                : "变更存档"
                              : isEn
                                ? "Boundary"
                                : "执行边界"}
                          </span>
                          <span className="text-sm text-muted-foreground">
                            {gateApproved
                              ? isEn
                                ? "Before/after snapshot archived for audit."
                                : "已存改前改后记录，随时可查。"
                              : isEn
                                ? "Executes only after you approve."
                                : "你点放行，它才动手。"}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div
                      className={cn(
                        "trust-lock-pod flex min-w-0 flex-col justify-between p-5 lg:p-6",
                        gateApproved && "is-released",
                      )}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <div className="inline-flex items-center gap-2 text-base font-semibold text-hero-fg">
                            <span
                              className={cn(
                                "inline-flex h-7 w-7 items-center justify-center rounded-md border",
                                gateApproved
                                  ? "border-primary/45 bg-primary/20 text-hero-silver"
                                  : "border-hero-silver/30 bg-hero-surface/90 text-hero-silver",
                              )}
                              aria-hidden="true"
                            >
                              <AppIcon
                                name={gateApproved ? "unlock" : "lock"}
                                size={14}
                              />
                            </span>
                            <span>{isEn ? "Write Guard" : "线上改动拦截"}</span>
                          </div>
                          <span
                            data-status-badge
                            className={gateApproved ? "badge-dark-released" : "badge-dark-hold"}
                          >
                            <span>
                              {gateApproved
                                ? isEn
                                  ? "Released"
                                  : "已放行"
                                : isEn
                                  ? "Held"
                                  : "已拦下"}
                            </span>
                          </span>
                        </div>

                        <p className="mt-2.5 text-sm leading-relaxed text-hero-muted">
                          {isEn
                            ? "Price, budget, and launch writes never execute before approval."
                            : "调价、改预算、上新，你确认前都不会发出去。"}
                        </p>

                        <div className="trust-lock-telemetry mt-4 space-y-2 text-caption text-hero-fg tabular-nums">
                          <div className="flex items-center justify-between gap-2 text-hero-muted">
                            <span>{isEn ? "Scope" : "影响范围"}</span>
                            <span className="text-hero-silver">
                              {isEn ? "DE Store · 1 SKU" : "德国站单品"}
                            </span>
                          </div>
                          <div className="flex items-center justify-between gap-2 border-t border-white/10 pt-2">
                            <span className="text-hero-muted">{isEn ? "Status" : "当前状态"}</span>
                            <strong
                              className={cn(
                                "font-semibold",
                                gateApproved
                                  ? "text-ai-cyan-glow"
                                  : "text-hero-silver",
                              )}
                            >
                              {gateApproved
                                ? isEn
                                  ? "Approved · Write allowed"
                                  : "你已确认 · 允许写入"
                                : isEn
                                  ? "Awaiting approval · Blocked"
                                  : "等你确认 · 暂不写入"}
                            </strong>
                          </div>
                        </div>
                      </div>

                      <div className="mt-5 flex flex-wrap items-center gap-3.5">
                        {!gateApproved ? (
                          <button
                            type="button"
                            onClick={() => setGateApproved(true)}
                            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.22)] transition-colors hover:bg-primary-hover cursor-pointer"
                          >
                            <AppIcon name="check" size={16} />
                            <span>{isEn ? "Simulate Approval" : "点我模拟确认"}</span>
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setGateApproved(false)}
                            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-hero-silver/35 bg-primary/20 px-4 py-2 text-sm font-medium text-hero-fg transition-colors hover:bg-primary/30 cursor-pointer"
                          >
                            <AppIcon name="rotate-ccw" size={16} />
                            <span>{isEn ? "Reset" : "重置"}</span>
                          </button>
                        )}
                        <span
                          className={cn(
                            "text-caption tabular-nums",
                            gateApproved ? "text-ai-cyan-glow" : "text-hero-muted",
                          )}
                        >
                          {gateApproved
                            ? isEn
                              ? "Snapshot saved"
                              : "记录已存档"
                            : isEn
                              ? "0 unapproved writes"
                              : "未经确认 0 写入"}
                        </span>
                      </div>
                    </div>
                  </motion.div>
                </TabsContent>

                <TabsContent value="evidence" id="trust-panel-evidence">
                  <motion.div
                    key="evidence"
                    initial={hasSwitched && !reducedMotion ? { opacity: 0, y: 4 } : false}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.24, ease: [0.2, 0, 0, 1] }}
                  >
                    <h3 className="text-base font-semibold tracking-normal text-balance text-foreground">
                      {inspector.traceSample.decisionLine}
                    </h3>

                    <div className="mt-5 grid gap-4 sm:grid-cols-2">
                      <div className="trust-evidence-card-pro flex h-full flex-col justify-between">
                        <div className="inline-flex items-center gap-2 text-sm font-semibold text-primary">
                          <AppIcon name="file-search" size={16} className="shrink-0" />
                          <span>{inspector.traceSample.evidenceItems[0].label}</span>
                        </div>
                        <p className="mt-3 text-sm font-normal leading-relaxed text-foreground tabular-nums">
                          {inspector.traceSample.evidenceItems[0].value}
                        </p>
                      </div>

                      <div className="trust-evidence-card-warn flex h-full flex-col justify-between">
                        <div className="inline-flex items-center gap-2 text-sm font-semibold text-foreground">
                          <AppIcon name="alert-triangle" size={16} className="shrink-0 text-muted-foreground" />
                          <span>{inspector.traceSample.evidenceItems[1].label}</span>
                        </div>
                        <p className="mt-3 text-sm font-normal leading-relaxed text-foreground tabular-nums">
                          {inspector.traceSample.evidenceItems[1].value}
                        </p>
                      </div>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface-subtle px-4 py-2.5 text-caption text-muted-foreground tabular-nums">
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-primary">
                          <AppIcon name="shield-check" size={14} className="shrink-0" />
                          <span>
                            {isEn ? "Audit passed · Immutable log" : "复核通过 · 记录不可改"}
                          </span>
                        </span>
                        <span>
                          {isEn
                            ? "Reviewers: Compliance & Privacy · Internal Audit"
                            : "独立复核：产品合规与隐私 · 内控审计与独立复核"}
                        </span>
                      </div>
                      <span className="font-medium text-foreground">
                        {inspector.traceSample.snapshotTag}
                      </span>
                    </div>
                  </motion.div>
                </TabsContent>

                <TabsContent value="receipt" id="trust-panel-receipt">
                  <motion.div
                    key="receipt"
                    initial={hasSwitched && !reducedMotion ? { opacity: 0, y: 4 } : false}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.24, ease: [0.2, 0, 0, 1] }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h3 className="text-base font-semibold tracking-normal text-balance text-foreground">
                        {isEn
                          ? "14-day actual profit vs. projection"
                          : "14 天后，用真实回款对账"}
                      </h3>
                      <span data-status-badge className="badge-steel-ok tabular-nums">
                        <AppIcon name="check-circle" size={13} className="shrink-0" />
                        <span>{isEn ? "14d payouts reconciled" : "已核对 14 天回款"}</span>
                      </span>
                    </div>

                    <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,0.94fr)_minmax(0,1.06fr)] lg:gap-6">
                      {/* Left: Settlement Plaque + Dashed Accounting Rows */}
                      <div className="space-y-3">
                        <div className="trust-receipt-plaque flex items-center justify-between gap-4 tabular-nums">
                          <div>
                            <div className="text-caption text-muted-foreground">
                              {isEn ? "Projected" : "预估基准"}
                            </div>
                            <div className="mt-0.5 text-xl font-bold text-foreground">
                              {isEn
                                ? `+¥${Math.round(inspector.receiptTelemetry.projectedWan * 10)}K`
                                : `+¥${inspector.receiptTelemetry.projectedWan.toFixed(1)} 万`}
                            </div>
                          </div>
                          <AppIcon name="arrow-right" size={18} className="text-primary" />
                          <div>
                            <div className="text-caption font-medium text-primary">
                              {isEn ? "14d actual net" : "14 天实际净赚"}
                            </div>
                            <div className="mt-0.5 text-2xl font-bold text-primary">
                              {isEn
                                ? `+¥${Math.round(inspector.receiptTelemetry.actualWan * 10)}K`
                                : `+¥${inspector.receiptTelemetry.actualWan.toFixed(1)} 万`}
                            </div>
                          </div>
                        </div>

                        <div className="rounded-xl border border-border bg-surface-subtle px-4 py-1 text-sm tabular-nums">
                          <div className="trust-ledger-row flex items-center justify-between py-2.5">
                            <span className="text-muted-foreground">
                              {isEn ? "Net upside" : "净贡献增量"}
                            </span>
                            <strong className="font-bold text-primary">
                              {isEn ? "+¥5K" : "+¥0.5 万"}
                            </strong>
                          </div>
                          <div className="trust-ledger-row flex items-center justify-between py-2.5">
                            <span className="text-muted-foreground">
                              {isEn ? "Policy loss" : "违规损耗"}
                            </span>
                            <strong className="font-bold text-foreground">¥0</strong>
                          </div>
                          <div className="flex items-center justify-between py-2.5">
                            <span className="text-muted-foreground">
                              {isEn ? "Saved playbooks" : "沉淀规则"}
                            </span>
                            <strong className="font-bold text-primary">
                              {isEn ? "2 saved" : "2 条"}
                            </strong>
                          </div>
                        </div>
                      </div>

                      {/* Right: Precision Gauge + Audit Note */}
                      <div className="flex flex-col justify-center gap-5 rounded-xl border border-border bg-surface-subtle p-4 lg:p-5">
                        <div className="flex flex-col justify-center">
                          <div className="mb-2 flex justify-end text-caption font-medium text-muted-foreground tabular-nums">
                            <span>{isEn ? "Baseline +¥36K" : "预估基准 +¥3.6 万"}</span>
                          </div>
                          <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-surface-elevated">
                            <div className="h-full w-full rounded-full bg-primary" />
                            <span
                              aria-hidden="true"
                              className="absolute inset-y-0 left-[88%] w-0.5 bg-background"
                            />
                          </div>
                          <div className="mt-2 flex justify-between text-micro text-muted-foreground tabular-nums">
                            <span>{isEn ? "Start ¥0" : "起点 ¥0"}</span>
                            <span className="font-semibold text-primary">
                              {isEn ? "14d actual: +¥41K" : "14 天实收：+¥4.1 万"}
                            </span>
                          </div>
                        </div>

                        <p className="mt-4 border-t border-dashed border-border pt-3.5 text-sm leading-relaxed text-muted-foreground">
                          {inspector.receiptTelemetry.note}
                        </p>
                      </div>
                    </div>
                  </motion.div>
                </TabsContent>
              </div>
            </div>
          </Tabs>

          {/* Enterprise Deployment Spec Matrix */}
          <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {deployOptions.map((opt, idx) => (
              <div key={opt.name} className="deploy-spec-card flex flex-col justify-between">
                <div className="flex items-center gap-2.5">
                  <span className="deploy-icon-box" aria-hidden="true">
                    <AppIcon name={deployIcons[idx] ?? "server"} size={16} />
                  </span>
                  <div className="text-sm font-semibold text-foreground">{opt.name}</div>
                </div>
                <p className="mt-2.5 text-caption leading-snug text-muted-foreground">
                  {opt.detail}
                </p>
              </div>
            ))}

            <a href={pageHref("enterprise", isEn)} className="deploy-cta-card group">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-primary">
                  {isEn ? "Deployment Options" : "部署方式"}
                </span>
                <AppIcon
                  name="arrow-right"
                  size={16}
                  className="shrink-0 text-primary transition-transform duration-150 group-hover:translate-x-0.5"
                />
              </div>
              <span className="mt-2.5 block h-1 w-10 rounded-full bg-primary/35" aria-hidden="true" />
            </a>
          </div>
        </InView>
      </div>
    </section>
  );
}
