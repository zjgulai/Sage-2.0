"use client";

import * as React from "react";
import { CosmicAtmosphere } from "@/components/cosmic-atmosphere";
import { InView } from "@/components/motion/in-view";
import { AppIcon } from "@/components/ui/app-icon";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ONBOARDING_PATHS } from "@/data/sage-data";
import { ONBOARDING_PATHS_EN } from "@/data/sage-data-en";
import {
  createConsultationIdempotencyKey,
  normalizeConsultationPhone,
  type ConsultationPayload,
} from "@/lib/consultation";
import { useLang } from "@/lib/i18n";
import { authHref, pageHref, storeHref } from "@/lib/routes";

interface FormErrors {
  company?: string;
  phone?: string;
  email?: string;
  goal?: string;
}

interface ConsultationApiResponse {
  receipt_id?: unknown;
  message?: unknown;
  error?: {
    code?: unknown;
    message?: unknown;
  };
}

export function ClosingContactSection() {
  const { lang } = useLang();
  const isEn = lang === "en";
  const onboardingPaths = isEn ? ONBOARDING_PATHS_EN : ONBOARDING_PATHS;
  const [company, setCompany] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [goal, setGoal] = React.useState("");
  const [errors, setErrors] = React.useState<FormErrors>({});
  const [submitting, setSubmitting] = React.useState(false);
  const [submitError, setSubmitError] = React.useState<string | null>(null);
  const [receiptId, setReceiptId] = React.useState<string | null>(null);

  const lastPayloadRef = React.useRef<string | null>(null);
  const idempotencyKeyRef = React.useRef<string | null>(null);

  const validate = (): { formErrors: FormErrors; normalizedPhone: string | null } => {
    const next: FormErrors = {};
    if (company.trim().length < 2) {
      next.company = isEn
        ? "Please enter at least 2 characters for your company or brand."
        : "请填写至少 2 个字符的公司或品牌名称";
    }
    const normalizedPhone = normalizeConsultationPhone(phone);
    if (!phone.trim()) {
      next.phone = isEn ? "Please enter a phone number." : "请填写手机号";
    } else if (!normalizedPhone) {
      next.phone = isEn
        ? "Please enter a valid international phone number (e.g. +14155550199 or +8613800138000)."
        : "请填写有效手机号（支持国内 11 位或国际格式，如 +8613800138000）";
    }
    if (email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      next.email = isEn ? "Please enter a valid email address." : "请填写有效邮箱格式";
    }
    if (!goal.trim()) {
      next.goal = isEn ? "Please briefly describe your target workflow." : "请简述待解决的业务场景";
    }
    return { formErrors: next, normalizedPhone };
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;

    const { formErrors, normalizedPhone } = validate();
    setErrors(formErrors);
    setSubmitError(null);

    if (Object.keys(formErrors).length > 0 || !normalizedPhone) {
      const firstInvalidId = formErrors.company
        ? "contact-company"
        : formErrors.phone
          ? "contact-phone"
          : formErrors.email
            ? "contact-email"
            : "contact-goal";
      document.getElementById(firstInvalidId)?.focus();
      return;
    }

    const payload: ConsultationPayload = {
      company: company.trim(),
      phone: normalizedPhone,
      email: email.trim(),
      question: goal.trim(),
    };
    const serialized = JSON.stringify(payload);

    if (lastPayloadRef.current !== serialized || !idempotencyKeyRef.current) {
      lastPayloadRef.current = serialized;
      idempotencyKeyRef.current = createConsultationIdempotencyKey();
    }
    const idempotencyKey = idempotencyKeyRef.current;

    setSubmitting(true);
    try {
      const sessionResponse = await fetch("/api/auth/session", {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (!sessionResponse.ok) {
        setSubmitError(
          isEn
            ? "Could not establish a session right now. Please refresh and try again."
            : "会话初始化失败，请刷新页面后重试。",
        );
        return;
      }

      let sessionData: { csrf_token?: unknown } | null = null;
      try {
        sessionData = (await sessionResponse.json()) as { csrf_token?: unknown };
      } catch {
        sessionData = null;
      }

      const csrfToken =
        typeof sessionData?.csrf_token === "string" ? sessionData.csrf_token.trim() : "";
      if (!csrfToken) {
        setSubmitError(
          isEn
            ? "Security token unavailable. Please refresh and try again."
            : "会话校验凭据不可用，请刷新页面后重试。",
        );
        return;
      }

      const response = await fetch("/api/consultations", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
          "Idempotency-Key": idempotencyKey,
        },
        body: serialized,
      });

      let result: ConsultationApiResponse | null = null;
      try {
        result = (await response.json()) as ConsultationApiResponse;
      } catch {
        result = null;
      }

      const confirmedReceipt =
        response.status === 201 && typeof result?.receipt_id === "string"
          ? result.receipt_id.trim()
          : "";

      if (confirmedReceipt) {
        setReceiptId(confirmedReceipt);
        setSubmitError(null);
        lastPayloadRef.current = null;
        idempotencyKeyRef.current = null;
        return;
      }

      if (response.status === 409) {
        lastPayloadRef.current = null;
        idempotencyKeyRef.current = null;
      }

      const serverMessage =
        typeof result?.error?.message === "string" && result.error.message.trim()
          ? result.error.message.trim()
          : null;

      if (serverMessage) {
        setSubmitError(serverMessage);
      } else if (response.status === 429) {
        setSubmitError(
          isEn
            ? "Too many requests. Please wait a moment and try again."
            : "提交较频繁，请稍后重试。",
        );
      } else if (response.status === 400) {
        setSubmitError(
          isEn
            ? "Please check your company, international phone number, email, and question."
            : "请检查公司名称、国际格式手机号、邮箱及问题描述后重试。",
        );
      } else if (response.status === 403) {
        setSubmitError(
          isEn
            ? "Session validation failed. Please refresh the page and submit again."
            : "会话校验失败，请刷新页面后重试。",
        );
      } else if (response.status === 409) {
        setSubmitError(
          isEn
            ? "Request key conflicted. Please submit again."
            : "预约请求状态冲突，请重新提交。",
        );
      } else {
        setSubmitError(
          isEn
            ? "Submission could not be confirmed. Please retry with the same details."
            : "提交未能确认，请重试；相同内容不会重复创建申请。",
        );
      }
    } catch {
      setSubmitError(
        isEn
          ? "Network error while submitting. Please check your connection and try again."
          : "网络异常，提交未能确认，请检查网络后重试。",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    /* Full-bleed midnight cosmos horizon: unboxed spatial layout integrating #contact & <footer> */
    <div className="relative isolate overflow-hidden bg-hero-bg bg-gradient-to-b from-hero-bg via-hero-surface/65 to-closing-bg text-hero-fg">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 z-20 h-px bg-hero-silver/20"
      />
      <CosmicAtmosphere variant="closing" />

      <section
        id="contact"
        aria-labelledby="contact-title"
        className="relative z-10 scroll-mt-24 section-y"
      >
        <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
          <InView>
            <div className="grid items-stretch gap-8 xl:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)] xl:gap-16">
              {/* Left: Editorial CTA & Two-Path Onboarding Cards + Restrained Self-Serve Bar */}
              <div className="flex h-full flex-col justify-between py-1">
                <div>
                  <h2
                    id="contact-title"
                    className="text-xl leading-[1.3] font-semibold tracking-normal text-balance text-hero-fg lg:text-section"
                  >
                    {isEn ? "Bring us your hardest workflow" : "把你想解决的场景交给我们"}
                  </h2>
                  <p className="mt-3 max-w-[44ch] text-base leading-[1.65] text-hero-muted text-pretty lg:text-lg">
                    {isEn
                      ? "Share your stores and goals. We’ll prepare an anonymized sandbox within 1 business day."
                      : "留下你的站点和目标，1 个工作日内帮你搭好脱敏测试环境。"}
                  </p>

                  <div className="mt-8 space-y-3 lg:mt-9">
                    {onboardingPaths.map((path, idx) => (
                      <a
                        key={path.title}
                        href={pageHref("enterprise", isEn, idx === 0 ? "?path=product" : "?path=fde")}
                        className="contact-path-card group"
                      >
                        <div className="flex min-w-0 items-center gap-3.5">
                          <span className="contact-path-icon" aria-hidden="true">
                            <AppIcon
                              name={idx === 0 ? "rocket" : "building-2"}
                              size={16}
                            />
                          </span>
                          <div className="min-w-0">
                            <div className="text-sm font-semibold text-hero-fg group-hover:text-ai-cyan-glow">
                              {path.title}
                            </div>
                            <div className="mt-0.5 text-caption text-hero-muted">
                              {path.summary}
                            </div>
                          </div>
                        </div>
                        <AppIcon
                          name="arrow-right"
                          size={16}
                          className="shrink-0 text-hero-muted transition-[transform,color] duration-150 group-hover:translate-x-0.5 group-hover:text-hero-fg"
                        />
                      </a>
                    ))}
                  </div>
                </div>

                <div className="contact-selfserve-bar mt-6 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-caption font-medium text-hero-silver">
                    {isEn ? "Anonymized data supported" : "支持脱敏数据实测"}
                  </p>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <a href={pageHref("download", isEn)} className="btn-contact-subtle">
                      {isEn ? "Download Sage" : "下载 Sage"}
                    </a>
                    <a href={pageHref("trial", isEn)} className="btn-contact-subtle">
                      {isEn ? "Try Free" : "免费体验"}
                    </a>
                  </div>
                </div>
              </div>

              {/* Right: Flagship Elevated Form Pod */}
              <div className="contact-form-pod flex h-full flex-col">
                <h3 className="text-base font-semibold tracking-normal text-balance text-hero-fg">
                  {isEn ? "Book a demo" : "预约演示"}
                </h3>

                {receiptId ? (
                  <div
                    role="status"
                    aria-live="polite"
                    className="mt-5 flex flex-1 flex-col justify-center rounded-xl border border-[var(--fin-emerald-bright)]/30 bg-hero-surface/80 p-5"
                  >
                    <div className="flex items-start gap-3">
                      <AppIcon
                        name="check-circle"
                        size={20}
                        className="mt-0.5 shrink-0 text-[var(--fin-emerald-bright)]"
                      />
                      <div className="min-w-0">
                        <p className="text-base font-semibold text-hero-fg">
                          {isEn ? "Request received" : "已收到预约信息"}
                        </p>
                        <p className="mt-1 text-sm leading-relaxed text-hero-muted">
                          {isEn
                            ? `We’ll reach out within 1 business day with a tailored walkthrough for “${company.trim()}”.`
                            : `我们将在 1 个工作日内通过预留手机号联系你，并围绕「${company.trim()}」的场景准备演示。`}
                        </p>
                        <p className="mt-2 text-xs text-hero-silver">
                          <span>{isEn ? "Receipt ID: " : "回执编号："}</span>
                          <code
                            data-receipt-id={receiptId}
                            className="break-all font-mono text-xs text-hero-fg tabular-nums"
                          >
                            {receiptId}
                          </code>
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            lastPayloadRef.current = null;
                            idempotencyKeyRef.current = null;
                            setReceiptId(null);
                            setSubmitError(null);
                            setCompany("");
                            setPhone("");
                            setEmail("");
                            setGoal("");
                            setErrors({});
                          }}
                          className="mt-4 inline-flex min-h-11 items-center text-sm font-medium text-ai-cyan-glow hover:underline cursor-pointer"
                        >
                          {isEn ? "Submit another request" : "重新填写预约信息"}
                        </button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <form onSubmit={handleSubmit} noValidate className="mt-4 flex flex-col gap-3.5">
                    <div>
                      <Label htmlFor="contact-company" className="text-hero-silver">
                        {isEn ? "Company" : "公司名称"}
                      </Label>
                      <Input
                        id="contact-company"
                        surface="glass"
                        name="company"
                        required
                        autoComplete="organization"
                        maxLength={100}
                        placeholder={isEn ? "Company or brand name" : "填写公司或品牌"}
                        value={company}
                        onChange={(e) => {
                          setCompany(e.target.value);
                          if (errors.company)
                            setErrors((prev) => ({ ...prev, company: undefined }));
                          if (submitError) setSubmitError(null);
                        }}
                        aria-invalid={Boolean(errors.company)}
                        aria-describedby={errors.company ? "contact-company-error" : undefined}
                        className="contact-input-field mt-1.5"
                      />
                      {errors.company ? (
                        <p id="contact-company-error" role="alert" className="mt-1.5 text-sm text-signal-risk-bright">
                          {errors.company}
                        </p>
                      ) : null}
                    </div>

                    <div className="grid gap-3.5 sm:grid-cols-2">
                      <div>
                        <Label htmlFor="contact-phone" className="text-hero-silver">
                          {isEn ? "Phone" : "手机号"}
                        </Label>
                        <Input
                          id="contact-phone"
                          surface="glass"
                          name="phone"
                          type="tel"
                          required
                          autoComplete="tel"
                          maxLength={30}
                          placeholder={isEn ? "+1 415 555 0199" : "+86 138 0000 0000"}
                          value={phone}
                          onChange={(e) => {
                            setPhone(e.target.value);
                            if (errors.phone)
                              setErrors((prev) => ({ ...prev, phone: undefined }));
                            if (submitError) setSubmitError(null);
                          }}
                          aria-invalid={Boolean(errors.phone)}
                          aria-describedby={errors.phone ? "contact-phone-error" : undefined}
                          className="contact-input-field mt-1.5"
                        />
                        {errors.phone ? (
                          <p id="contact-phone-error" role="alert" className="mt-1.5 text-sm text-signal-risk-bright">
                            {errors.phone}
                          </p>
                        ) : null}
                      </div>

                      <div>
                        <Label htmlFor="contact-email" className="text-hero-silver">
                          {isEn ? "Work email (optional)" : "工作邮箱（选填）"}
                        </Label>
                        <Input
                          id="contact-email"
                          surface="glass"
                          name="email"
                          type="email"
                          autoComplete="email"
                          maxLength={254}
                          placeholder="name@company.com"
                          value={email}
                          onChange={(e) => {
                            setEmail(e.target.value);
                            if (errors.email)
                              setErrors((prev) => ({ ...prev, email: undefined }));
                            if (submitError) setSubmitError(null);
                          }}
                          aria-invalid={Boolean(errors.email)}
                          aria-describedby={errors.email ? "contact-email-error" : undefined}
                          className="contact-input-field mt-1.5"
                        />
                        {errors.email ? (
                          <p id="contact-email-error" role="alert" className="mt-1.5 text-sm text-signal-risk-bright">
                            {errors.email}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <div>
                      <Label htmlFor="contact-goal" className="text-hero-silver">
                        {isEn ? "What to solve" : "想解决的问题"}
                      </Label>
                      <Textarea
                        id="contact-goal"
                        surface="glass"
                        name="goal"
                        rows={2}
                        required
                        maxLength={2000}
                        placeholder={isEn ? "One sentence is enough" : "一句话说说你想解决什么"}
                        value={goal}
                        onChange={(e) => {
                          setGoal(e.target.value);
                          if (errors.goal)
                            setErrors((prev) => ({ ...prev, goal: undefined }));
                          if (submitError) setSubmitError(null);
                        }}
                        aria-invalid={Boolean(errors.goal)}
                        aria-describedby={errors.goal ? "contact-goal-error" : undefined}
                        className="contact-input-field mt-1.5"
                      />
                      {errors.goal ? (
                        <p id="contact-goal-error" role="alert" className="mt-1.5 text-sm text-signal-risk-bright">
                          {errors.goal}
                        </p>
                      ) : null}
                    </div>

                    {submitError ? (
                      <div
                        id="contact-submit-error"
                        role="alert"
                        className="rounded-lg border border-signal-risk-bright/35 bg-hero-surface/90 px-3.5 py-2.5 text-sm text-signal-risk-bright"
                      >
                        {submitError}
                      </div>
                    ) : null}

                    <div className="flex flex-col gap-3 pt-1">
                      <Button
                        type="submit"
                        variant="primary"
                        disabled={submitting}
                        className="btn-contact-submit disabled:cursor-wait disabled:opacity-70"
                      >
                        {submitting
                          ? isEn
                            ? "Submitting…"
                            : "正在提交…"
                          : isEn
                            ? "Request Demo"
                            : "提交预约"}
                      </Button>
                      <p className="inline-flex items-center justify-center gap-1.5 text-caption leading-relaxed text-hero-muted">
                        <AppIcon name="shield-check" size={13} className="shrink-0 text-hero-silver" />
                        <span>
                          {isEn
                            ? "Used only to schedule your demo; deleted within 90 days."
                            : "信息仅用于预约沟通，90 天内清除。"}
                        </span>
                      </p>
                    </div>
                  </form>
                )}
              </div>
            </div>
          </InView>
        </div>
      </section>

      {/* Enterprise 4-Column Dark Footer (Clean Horizontal Legal Compliance Lists) */}
      <footer className="relative z-10 py-6 text-sm text-hero-muted lg:py-7">
        <div className="mx-auto max-w-[1260px] px-5 lg:px-8">
          <div className="hairline-fade-dark mb-5" aria-hidden="true" />
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.1fr)_repeat(4,minmax(0,0.725fr))] lg:gap-5">
            <div className="flex flex-col gap-2">
              <a href="#top" aria-label={isEn ? "Sage Home" : "Sage 首页"} className="inline-flex min-h-8 w-fit items-center">
                <img
                  src="/assets/brand/sage-logo-website.svg"
                  alt="Sage"
                  width={96}
                  height={42}
                  loading="lazy"
                  decoding="async"
                  className="block h-7 w-auto object-contain"
                />
              </a>
              <p className="text-caption leading-relaxed text-hero-muted">
                {isEn
                  ? "Your AI team for cross-border business."
                  : "出海生意，交给 AI 团队。"}
              </p>
            </div>

            <div>
              <div className="footer-col-heading">{isEn ? "Products" : "产品"}</div>
              <ul className="footer-col-list">
                <li><a href={pageHref("download", isEn)}>Sage App</a></li>
                <li><a href={storeHref(isEn)}>Sage Store</a></li>
                <li><span aria-disabled="true" className="footer-static-item">{isEn ? "Workbench" : "工作台"}</span></li>
              </ul>
            </div>

            <div>
              <div className="footer-col-heading">{isEn ? "Explore" : "了解 Sage"}</div>
              <ul className="footer-col-list">
                <li><a href={pageHref("team", isEn)}>{isEn ? "AI Team" : "AI 团队"}</a></li>
                <li><a href="#team">{isEn ? "Scenarios" : "经营场景"}</a></li>
                <li><a href={pageHref("enterprise", isEn)}>{isEn ? "Enterprise" : "企业服务"}</a></li>
                <li><a href={pageHref("pricing", isEn)}>{isEn ? "Pricing" : "价格"}</a></li>
              </ul>
            </div>

            <div>
              <div className="footer-col-heading">{isEn ? "Resources" : "资源"}</div>
              <ul className="footer-col-list">
                <li><a href={pageHref("docs", isEn)}>{isEn ? "Docs" : "文档"}</a></li>
                <li><a href={pageHref("docs", isEn, "?article=sage-store-api")}>{isEn ? "API & MCP" : "API 与 MCP 接入"}</a></li>
                <li><a href={pageHref("download", isEn)}>{isEn ? "Download" : "下载 Sage"}</a></li>
                <li><a href="#contact">{isEn ? "Book Demo" : "预约演示"}</a></li>
              </ul>
            </div>

            <div>
              <div className="footer-col-heading">{isEn ? "Account" : "账户"}</div>
              <ul className="footer-col-list">
                <li><a href={authHref(isEn)}>{isEn ? "Sign In" : "登录"}</a></li>
                <li><a href={pageHref("billing", isEn)}>{isEn ? "Billing" : "订阅与账单"}</a></li>
                <li><a href={pageHref("trial", isEn)}>{isEn ? "Try Free" : "免费体验"}</a></li>
                <li><a href={pageHref("notifications", isEn)}>{isEn ? "Notifications" : "通知"}</a></li>
              </ul>
            </div>
          </div>
          <div className="mt-5 flex flex-col gap-1.5 border-t border-white/10 pt-3.5 text-caption text-hero-muted sm:flex-row sm:items-center sm:justify-between">
            <ul className="footer-legal-list">
              <li>
                <a href={pageHref("privacy", isEn)} className="inline-flex min-h-8 items-center py-0.5 hover:text-hero-fg">
                  {isEn ? "Privacy Policy" : "隐私政策"}
                </a>
              </li>
              <li>
                <a href={pageHref("terms", isEn)} className="inline-flex min-h-8 items-center py-0.5 hover:text-hero-fg">
                  {isEn ? "Terms of Service" : "服务条款"}
                </a>
              </li>
            </ul>
            <ul className="footer-legal-list">
              <li>
                <span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>
              </li>
              <li>
                <a
                  href="https://beian.miit.gov.cn/"
                  target="_blank"
                  rel="noopener noreferrer"
                  lang="zh-CN"
                  className="inline-flex min-h-8 items-center py-0.5 hover:text-hero-fg"
                >
                  粤ICP备2026173751号
                </a>
              </li>
            </ul>
          </div>
        </div>
      </footer>
    </div>
  );
}
