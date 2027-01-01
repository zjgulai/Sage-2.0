/* ==========================================================================
   Sage Official Website — Shared V2 Subpage Shell, Auth Session, Consultation
   API Helper, and Lightweight Motion Runtime (Native ZH/EN Bilingual)
   ========================================================================== */
(function () {
  "use strict";

  const isEn = document.documentElement.lang === "en";
  const text = (zh, en) => (isEn ? en : zh);

  const ICONS = {
    chevronDown: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>',
    arrowRight: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>',
    menu: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h16"/></svg>',
    x: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>',
    layers: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/></svg>',
    store: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m2 7 4.41-4.41A2 2 0 0 1 7.83 2h8.34a2 2 0 0 1 1.42.59L22 7"/><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><path d="M15 22v-4a2 2 0 0 0-2-2h-2a2 2 0 0 0-2 2v4"/><path d="M2 7h20"/></svg>',
    globe: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    user: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    creditCard: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/></svg>',
    logOut: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/></svg>',
    voc: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M13 8H7"/><path d="M17 12H7"/></svg>',
    ad: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m22 7-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/></svg>',
    shopify: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>',
    audit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/></svg>',
    social: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
    video: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.2 6 3 11l-.9-2.4c-.3-1.1.3-2.2 1.3-2.5l13.5-4c1.1-.3 2.2.3 2.5 1.3Z"/><path d="m6.2 5.3 3.1 3.9"/><path d="m12.4 3.4 3.1 4"/><path d="M3 11h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/></svg>',
  };

  const WORKBENCH_ITEMS = [
    { name: text("VOC洞察", "VOC Insights"), icon: ICONS.voc },
    { name: text("广告增长", "Ad Growth"), icon: ICONS.ad },
    { name: text("Shopify运营", "Shopify Ops"), icon: ICONS.shopify },
    { name: text("内容审核", "Content Review"), icon: ICONS.audit },
    { name: text("社媒与达人运营", "Social & Creators"), icon: ICONS.social },
    { name: text("AIGC 视频生产", "AIGC Video"), icon: ICONS.video },
  ];

  const E164_PHONE_RE = /^\+[1-9][0-9]{7,14}$/;
  const CN_MOBILE_RE = /^1[3-9]\d{9}$/;
  const CN_PREFIXED_MOBILE_RE = /^861[3-9]\d{9}$/;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  /* --- Route & Sanitization Helpers --- */
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function resolvePageSlug() {
    const attr = document.body ? document.body.getAttribute("data-sage-v2-page") : "";
    const cleaned = (attr || "").trim().replace(/[^a-z0-9-]/gi, "");
    if (cleaned) return cleaned.toLowerCase();
    const match = window.location.pathname.match(/\/pages\/([a-z0-9-]+?)(?:-en)?\.html$/i);
    return match ? match[1].toLowerCase() : "";
  }

  function homeHref() {
    return isEn ? "/index-en.html" : "/";
  }

  function pageHref(slug, suffix) {
    const cleanSlug = String(slug || "").trim().replace(/[^a-z0-9-]/gi, "");
    return "/pages/" + cleanSlug + (isEn ? "-en" : "") + ".html" + (suffix || "");
  }

  function storeHref() {
    return isEn ? "/store/en/" : "/store/";
  }

  function authHref(returnTo) {
    const target = typeof returnTo === "string" && returnTo.trim()
      ? returnTo.trim()
      : window.location.pathname + window.location.search + (window.location.hash || "");
    return pageHref("auth", "?return=" + encodeURIComponent(target));
  }

  function counterpartLangBasePath() {
    const slug = resolvePageSlug();
    if (slug) return isEn ? "/pages/" + slug + ".html" : "/pages/" + slug + "-en.html";
    return isEn ? "/" : "/index-en.html";
  }

  function buildLangToggleHref() {
    return counterpartLangBasePath() + window.location.search + window.location.hash;
  }

  function fetchTimeoutSignal(ms) {
    return typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
      ? AbortSignal.timeout(ms)
      : undefined;
  }

  /* --- Phone E.164 Normalization & Live Consultation Submission --- */
  function normalizePhoneToE164(raw) {
    if (typeof raw !== "string") return null;
    const cleaned = raw.trim().replace(/[\s()\u3000-]+/g, "");
    if (!cleaned) return null;
    let candidate = cleaned;
    if (CN_MOBILE_RE.test(cleaned)) candidate = "+86" + cleaned;
    else if (CN_PREFIXED_MOBILE_RE.test(cleaned)) candidate = "+" + cleaned;
    return E164_PHONE_RE.test(candidate) ? candidate : null;
  }

  function createConsultationIdempotencyKey() {
    const ts = Date.now();
    let hex = "";
    if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
      const bytes = new Uint8Array(8);
      crypto.getRandomValues(bytes);
      hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    } else {
      for (let i = 0; i < 16; i += 1) hex += Math.floor(Math.random() * 16).toString(16);
    }
    return "consult_" + ts + "_" + hex;
  }

  function hasInvalidControlChar(val) {
    for (let i = 0; i < val.length; i += 1) {
      const code = val.charCodeAt(i);
      if (code < 32 && code !== 9 && code !== 10 && code !== 13) return true;
    }
    return false;
  }

  function rejectConsult(status, code, message) {
    return Promise.reject({ ok: false, status: status, code: code, message: message });
  }

  let cachedConsultPayload = null;
  let cachedConsultKey = null;

  async function submitConsultation(input) {
    const raw = input && typeof input === "object" ? input : {};
    const company = typeof raw.company === "string" ? raw.company.trim() : "";
    const email = typeof raw.email === "string" ? raw.email.trim() : "";
    const question = typeof raw.question === "string" ? raw.question.trim() : "";
    const e164 = normalizePhoneToE164(typeof raw.phone === "string" ? raw.phone : "");

    if (company.length < 2 || company.length > 160 || hasInvalidControlChar(company)) {
      return rejectConsult(0, "INVALID_COMPANY", text("请填写至少 2 个字符的公司或品牌名称。", "Please enter at least 2 characters for your company or brand."));
    }
    if (!e164) {
      return rejectConsult(0, "INVALID_PHONE", text("请填写有效手机号（支持国内 11 位或国际格式，如 +8613800138000）。", "Please enter a valid international phone number (e.g. +14155550199 or +8613800138000)."));
    }
    if (email && (email.length > 254 || !EMAIL_RE.test(email) || hasInvalidControlChar(email))) {
      return rejectConsult(0, "INVALID_EMAIL", text("请填写有效工作邮箱。", "Please enter a valid email address."));
    }
    if (!question || question.length > 2000 || hasInvalidControlChar(question)) {
      return rejectConsult(0, "INVALID_QUESTION", text("请简述待解决的业务场景（不超过 2000 字）。", "Please briefly describe your target workflow (up to 2000 characters)."));
    }

    const serialized = JSON.stringify({ company: company, phone: e164, email: email, question: question });
    if (cachedConsultPayload !== serialized || !cachedConsultKey) {
      cachedConsultPayload = serialized;
      cachedConsultKey = createConsultationIdempotencyKey();
    }
    const idempotencyKey = cachedConsultKey;

    let sessionRes;
    try {
      sessionRes = await fetch("/api/auth/session", {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal: fetchTimeoutSignal(10000),
      });
    } catch (_) {
      return rejectConsult(0, "NETWORK_ERROR", text("网络异常，无法建立安全会话，请检查网络后重试。", "Network error while establishing a session. Please check your connection and try again."));
    }

    if (!sessionRes.ok) {
      return rejectConsult(sessionRes.status, "SESSION_UNAVAILABLE", text("会话初始化失败，请刷新页面后重试。", "Could not establish a session right now. Please refresh and try again."));
    }

    const sessionData = await sessionRes.json().catch(() => null);
    const csrfToken = sessionData && typeof sessionData.csrf_token === "string" ? sessionData.csrf_token.trim() : "";
    if (!csrfToken) {
      return rejectConsult(sessionRes.status, "CSRF_UNAVAILABLE", text("会话校验凭据不可用，请刷新页面后重试。", "Security token unavailable. Please refresh and try again."));
    }

    let response;
    try {
      response = await fetch("/api/consultations", {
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
        signal: fetchTimeoutSignal(12000),
      });
    } catch (_) {
      return rejectConsult(0, "NETWORK_ERROR", text("网络异常，提交未能确认，请检查网络后重试。", "Network error while submitting. Please check your connection and try again."));
    }

    const result = await response.json().catch(() => null);
    const receiptId = response.status === 201 && result && typeof result.receipt_id === "string"
      ? result.receipt_id.trim()
      : "";

    if (receiptId) {
      cachedConsultPayload = null;
      cachedConsultKey = null;
      const okMsg = typeof result.message === "string" && result.message.trim()
        ? result.message.trim()
        : text("预约申请已提交", "Request received");
      return { ok: true, status: 201, receipt_id: receiptId, message: okMsg };
    }

    if (response.status === 409) {
      cachedConsultPayload = null;
      cachedConsultKey = null;
    }

    const errCode = result && result.error && typeof result.error.code === "string" && result.error.code.trim()
      ? result.error.code.trim()
      : (response.status === 201 ? "INVALID_RECEIPT" : "HTTP_" + response.status);
    const serverMsg = result && result.error && typeof result.error.message === "string" ? result.error.message.trim() : "";

    let fallbackMsg = text("提交未能确认，请重试；相同内容不会重复创建申请。", "Submission could not be confirmed. Please retry with the same details.");
    if (response.status === 429) fallbackMsg = text("提交较频繁，请稍后重试。", "Too many requests. Please wait a moment and try again.");
    else if (response.status === 400) fallbackMsg = text("请检查公司名称、国际格式手机号、邮箱及问题描述后重试。", "Please check your company, international phone number, email, and question.");
    else if (response.status === 403) fallbackMsg = text("会话校验失败，请刷新页面后重试。", "Session validation failed. Please refresh the page and submit again.");
    else if (response.status === 409) fallbackMsg = text("预约请求状态冲突，请重新提交。", "Request key conflicted. Please submit again.");

    return rejectConsult(response.status, errCode, serverMsg || fallbackMsg);
  }

  /* --- Real Auth Session & Verified Logout --- */
  let currentSession = null;
  let loggingOut = false;

  async function fetchSession() {
    try {
      const response = await fetch("/api/auth/session", {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal: fetchTimeoutSignal(8000),
      });
      if (!response.ok) return null;
      if (!(response.headers.get("content-type") || "").includes("application/json")) return null;
      const data = await response.json();
      if (!data || typeof data.authenticated !== "boolean") return null;
      if (data.authenticated && (!data.user || !data.user.id)) return null;
      return data;
    } catch (_) {
      return null;
    }
  }

  function showLogoutError(msg) {
    document.querySelectorAll("[data-auth-logout-error]").forEach((el) => {
      el.textContent = msg;
      el.hidden = !msg;
    });
  }

  function setLogoutBusy(busy) {
    const label = busy ? text("正在退出…", "Signing out…") : text("退出登录", "Sign Out");
    document.querySelectorAll("[data-auth-logout]").forEach((btn) => {
      btn.disabled = busy;
      const span = btn.querySelector("[data-auth-logout-label]");
      if (span) span.textContent = label;
      else btn.textContent = label;
    });
  }

  async function performLogout() {
    if (loggingOut) return;
    loggingOut = true;
    setLogoutBusy(true);
    showLogoutError("");
    try {
      let csrfToken = currentSession && typeof currentSession.csrf_token === "string"
        ? currentSession.csrf_token.trim()
        : "";
      if (!csrfToken) {
        const latest = await fetchSession();
        csrfToken = latest && typeof latest.csrf_token === "string" ? latest.csrf_token.trim() : "";
      }
      if (!csrfToken) throw new Error("CSRF_UNAVAILABLE");

      const response = await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: "{}",
        signal: fetchTimeoutSignal(10000),
      });
      const payload = response.ok ? await response.json().catch(() => null) : null;
      if (!payload || payload.ok !== true) throw new Error("LOGOUT_UNCONFIRMED");

      const verify = await fetchSession();
      if (!verify || verify.authenticated !== false) throw new Error("LOGOUT_UNCONFIRMED");

      try {
        for (const key of Object.keys(sessionStorage)) {
          if (key.startsWith("sage.order.intent:")) sessionStorage.removeItem(key);
        }
      } catch (_) {}

      let logoutUrl = null;
      if (typeof payload.logout_url === "string" && payload.logout_url.trim()) {
        try {
          const parsed = new URL(payload.logout_url.trim());
          if (parsed.protocol === "https:") logoutUrl = parsed.href;
        } catch (_) {
          logoutUrl = null;
        }
      }
      if (logoutUrl) window.location.assign(logoutUrl);
      else window.location.reload();
    } catch (_) {
      showLogoutError(text("退出登录未能确认，请重试。", "Sign-out could not be confirmed. Please try again."));
      loggingOut = false;
      setLogoutBusy(false);
    }
  }

  let accountMenuCloser = null;

  function mountAuthenticatedUI(session) {
    if (!session || session.authenticated !== true || !session.user || !session.user.id) return;
    if (accountMenuCloser) {
      accountMenuCloser();
      accountMenuCloser = null;
    }
    const rawName = (typeof session.user.display_name === "string" && session.user.display_name.trim())
      || (typeof session.user.masked_identifier === "string" && session.user.masked_identifier.trim())
      || text("我的账户", "My Account");
    const safeName = escapeHtml(rawName);
    const profileUrl = pageHref("profile");
    const storeUrl = storeHref();
    const billingUrl = pageHref("billing");

    const desktopSlot = document.getElementById("sage-auth-slot");
    if (desktopSlot) {
      desktopSlot.innerHTML =
        '<div class="sage-account-menu" id="sage-account-menu" data-hover-ready="true">' +
          '<div class="sage-account-pill">' +
            '<a class="sage-account-user" href="' + profileUrl + '" data-auth-user="true" title="' + safeName + '">' +
              ICONS.user + '<span class="sage-account-name">' + safeName + "</span>" +
            "</a>" +
            '<button type="button" class="sage-account-toggle" id="sage-account-toggle" aria-haspopup="menu" aria-expanded="false" aria-controls="sage-account-dropdown" aria-label="' + text("账户菜单", "Account menu") + '">' +
              ICONS.chevronDown +
            "</button>" +
          "</div>" +
          '<div class="sage-account-dropdown" id="sage-account-dropdown" role="menu" aria-label="' + text("账户菜单", "Account menu") + '" hidden>' +
            '<a class="sage-account-item" role="menuitem" href="' + profileUrl + '">' + ICONS.user + "<span>" + text("个人设置", "Personal Settings") + "</span></a>" +
            '<a class="sage-account-item" role="menuitem" href="' + storeUrl + '">' + ICONS.store + "<span>Sage Store</span></a>" +
            '<a class="sage-account-item" role="menuitem" href="' + billingUrl + '">' + ICONS.creditCard + "<span>" + text("订阅与账单", "Billing") + "</span></a>" +
            '<div class="sage-account-divider" aria-hidden="true"></div>' +
            '<button type="button" class="sage-account-item is-logout" role="menuitem" data-auth-logout="true">' + ICONS.logOut + '<span data-auth-logout-label>' + text("退出登录", "Sign Out") + "</span></button>" +
            '<p class="sage-account-error" role="alert" data-auth-logout-error hidden></p>' +
          "</div>" +
        "</div>";

      const menuWrap = document.getElementById("sage-account-menu");
      const toggleBtn = document.getElementById("sage-account-toggle");
      const dropdown = document.getElementById("sage-account-dropdown");
      const setOpen = (open) => {
        if (!toggleBtn || !dropdown) return;
        toggleBtn.setAttribute("aria-expanded", String(open));
        dropdown.hidden = !open;
      };
      if (toggleBtn && dropdown) {
        const onDocMouseDown = (e) => {
          if (menuWrap && !menuWrap.contains(e.target)) setOpen(false);
        };
        const onDocKeyDown = (e) => {
          if (e.key === "Escape" && !dropdown.hidden) {
            setOpen(false);
            toggleBtn.focus();
          }
        };
        toggleBtn.addEventListener("click", () => setOpen(dropdown.hidden));
        document.addEventListener("mousedown", onDocMouseDown);
        document.addEventListener("keydown", onDocKeyDown);
        accountMenuCloser = () => {
          document.removeEventListener("mousedown", onDocMouseDown);
          document.removeEventListener("keydown", onDocKeyDown);
        };
        if (menuWrap) {
          menuWrap.addEventListener("focusout", (e) => {
            if (e.relatedTarget && !menuWrap.contains(e.relatedTarget)) setOpen(false);
          });
        }
      }
    }

    const mobileSlot = document.getElementById("sage-mobile-auth-slot");
    if (mobileSlot) {
      mobileSlot.innerHTML =
        '<div class="sage-mobile-sep" aria-hidden="true"></div>' +
        '<div class="sage-mobile-group-title">' + text("账户", "Account") + "</div>" +
        '<a href="' + profileUrl + '" data-auth-user="true">' +
          '<span class="sage-account-name">' + safeName + "</span>" +
          '<span class="sage-mobile-role">' + text("个人设置", "Personal Settings") + "</span>" +
        "</a>" +
        '<a href="' + storeUrl + '"><span>Sage Store</span></a>' +
        '<a href="' + billingUrl + '"><span>' + text("订阅与账单", "Billing") + "</span></a>" +
        '<button type="button" class="sage-mobile-logout-btn" data-auth-logout="true"><span data-auth-logout-label>' + text("退出登录", "Sign Out") + "</span></button>" +
        '<p class="sage-account-error" role="alert" data-auth-logout-error hidden></p>';
    }

    document.querySelectorAll("[data-auth-logout]").forEach((btn) => btn.addEventListener("click", performLogout));
  }

  /* --- Header & Footer Rendering --- */
  function syncLangLinks(root) {
    const href = buildLangToggleHref();
    (root || document).querySelectorAll('a[data-lang-toggle="true"]').forEach((link) => link.setAttribute("href", href));
  }

  function syncAuthLinks(root) {
    const href = authHref();
    const scope = root || document;
    scope.querySelectorAll("a.sage-action-login").forEach((link) => link.setAttribute("href", href));
    const mobileAuth = document.getElementById("sage-mobile-auth-slot");
    if (mobileAuth && (!currentSession || currentSession.authenticated !== true)) {
      mobileAuth.querySelectorAll("a").forEach((link) => link.setAttribute("href", href));
    }
    const footer = document.getElementById("sage-shell-footer");
    if (footer) {
      footer.querySelectorAll('a[data-auth-login-link="true"]').forEach((link) => link.setAttribute("href", href));
    }
  }

  function renderHeader() {
    const header = document.getElementById("sage-shell-header");
    if (!header) return;

    const activeKey = (document.body.getAttribute("data-nav-active") || resolvePageSlug()).trim();
    const cur = (k) => (activeKey === k ? ' aria-current="page"' : "");
    const home = homeHref();
    const storeUrl = storeHref();
    const downloadUrl = pageHref("download");
    const loginUrl = escapeHtml(authHref());
    const langHref = escapeHtml(buildLangToggleHref());
    const langAria = isEn ? "切换为中文" : "Switch to English";
    const langLabel = isEn ? "EN" : "中文";
    const webTag = text("网页端", "Web");

    if (!document.querySelector(".sage-skip-link")) {
      const skip = document.createElement("a");
      skip.className = "sage-skip-link";
      skip.href = "#main";
      skip.textContent = text("跳至正文内容", "Skip to main content");
      document.body.prepend(skip);
    }

    const workbenchGrid = WORKBENCH_ITEMS.map((it) =>
      '<div class="sage-mega-wb-item" aria-disabled="true">' +
        '<span class="sage-mega-wb-icon">' + it.icon + "</span>" +
        '<span class="sage-mega-wb-name">' + escapeHtml(it.name) + "</span>" +
      "</div>"
    ).join("");

    const mobileWbChips = WORKBENCH_ITEMS.map((it) =>
      '<span class="sage-mobile-wb-chip" aria-disabled="true">' + escapeHtml(it.name) + "</span>"
    ).join("");

    header.className = "sage-topbar";
    header.setAttribute("data-polarity", "light");
    header.innerHTML =
      '<div class="sage-topbar-bg" aria-hidden="true"></div>' +
      '<div class="sage-ruler sage-topbar-inner">' +
        '<a href="' + home + '" aria-label="' + text("Sage 首页", "Sage Home") + '" class="sage-brand-link">' +
          '<img id="sage-shell-logo" src="/assets/brand/sage-logo-product.svg" alt="Sage" width="102" height="44" />' +
        "</a>" +
        '<nav class="sage-nav" aria-label="' + text("主导航", "Primary navigation") + '" id="sage-shell-nav">' +
          '<button type="button" class="sage-nav-trigger" id="sage-product-btn" aria-expanded="false" aria-controls="sage-product-mega">' +
            "<span>" + text("产品", "Products") + "</span>" + ICONS.chevronDown +
          "</button>" +
          '<div class="sage-mega" id="sage-product-mega" role="region" aria-label="' + text("Sage 产品", "Sage Products") + '" hidden>' +
            '<div class="sage-mega-grid">' +
              "<div>" +
                '<div class="sage-mega-col-title">' + text("平台与商店", "Platforms & Store") + "</div>" +
                '<div class="sage-mega-stack">' +
                  '<a class="sage-mega-item sage-mega-item-link" href="' + downloadUrl + '">' +
                    '<span class="sage-mega-icon is-app">' + ICONS.layers + "</span>" +
                    '<span class="sage-mega-text"><span class="sage-mega-title">Sage App</span><span class="sage-mega-role">' + text("桌面协同中枢", "Desktop Command Hub") + "</span></span>" +
                    '<span class="sage-mega-arrow">' + ICONS.arrowRight + "</span>" +
                  "</a>" +
                  '<a class="sage-mega-item sage-mega-item-link" href="' + storeUrl + '">' +
                    '<span class="sage-mega-icon is-app">' + ICONS.store + "</span>" +
                    '<span class="sage-mega-text">' +
                      '<span class="sage-mega-title-row"><span class="sage-mega-title">Sage Store</span><span class="sage-mega-web">' + webTag + "</span></span>" +
                      '<span class="sage-mega-role">' + text("工作流与能力商店", "Workflow & Skill Store") + "</span>" +
                    "</span>" +
                    '<span class="sage-mega-arrow">' + ICONS.arrowRight + "</span>" +
                  "</a>" +
                "</div>" +
              "</div>" +
              '<div class="sage-mega-right">' +
                '<div class="sage-mega-wb-head"><span class="sage-mega-col-title">' + text("工作台", "Workbench") + '</span><span class="sage-mega-web">' + webTag + "</span></div>" +
                '<div class="sage-mega-wb-grid">' + workbenchGrid + "</div>" +
              "</div>" +
            "</div>" +
            '<div class="sage-mega-divider" aria-hidden="true"></div>' +
            '<div class="sage-mega-pedestal"><span>' + text("工作台和商店随订阅开通，账号、数据、权限三端通用。", "Web workbench and Sage Store unlock with your plan, sharing one account, data layer, and permission set.") + "</span></div>" +
          "</div>" +
          '<a class="sage-nav-link" href="' + pageHref("team") + '"' + cur("team") + ">" + text("AI 团队", "AI Team") + "</a>" +
          '<a class="sage-nav-link" href="' + pageHref("enterprise") + '"' + cur("enterprise") + ">" + text("企业服务", "Enterprise") + "</a>" +
          '<a class="sage-nav-link" href="' + pageHref("pricing") + '"' + cur("pricing") + ">" + text("价格", "Pricing") + "</a>" +
          '<a class="sage-nav-link" href="' + pageHref("docs") + '"' + cur("docs") + ">" + text("文档", "Docs") + "</a>" +
        "</nav>" +
        '<div class="sage-actions">' +
          '<a class="sage-lang-btn" id="sage-lang-toggle" href="' + langHref + '" data-lang-toggle="true" aria-label="' + langAria + '">' + ICONS.globe + "<span data-lang-label>" + langLabel + "</span></a>" +
          '<span class="sage-auth-slot" id="sage-auth-slot"><a class="sage-action-login" href="' + loginUrl + '">' + text("登录", "Sign In") + "</a></span>" +
          '<a class="sage-action-download" href="' + downloadUrl + '">' + text("下载 Sage", "Download") + "</a>" +
          '<button type="button" class="sage-mobile-btn" id="sage-mobile-toggle" aria-label="' + text("打开导航菜单", "Open navigation menu") + '" aria-expanded="false" aria-controls="sage-mobile-menu">' + ICONS.menu + "</button>" +
        "</div>" +
      "</div>" +
      '<nav class="sage-mobile-drawer" id="sage-mobile-menu" aria-label="' + text("移动端导航", "Mobile navigation") + '" hidden>' +
        '<div class="sage-mobile-group-title">' + text("产品", "Products") + "</div>" +
        '<a href="' + downloadUrl + '"' + cur("download") + '><span>Sage App</span><span class="sage-mobile-role">' + text("桌面协同中枢", "Desktop Command Hub") + "</span></a>" +
        '<a href="' + storeUrl + '"><span>Sage Store</span><span class="sage-mega-web">' + webTag + "</span></a>" +
        '<div class="sage-mobile-group-title">' + text("工作台", "Workbench") + "</div>" +
        '<div class="sage-mobile-wb-wrap">' + mobileWbChips + "</div>" +
        '<div class="sage-mobile-sep" aria-hidden="true"></div>' +
        '<div class="sage-mobile-group-title">' + text("了解 Sage", "Explore Sage") + "</div>" +
        '<a href="' + pageHref("team") + '"' + cur("team") + ">" + text("AI 团队", "AI Team") + "</a>" +
        '<a href="' + pageHref("enterprise") + '"' + cur("enterprise") + ">" + text("企业服务", "Enterprise") + "</a>" +
        '<a href="' + pageHref("pricing") + '"' + cur("pricing") + ">" + text("价格", "Pricing") + "</a>" +
        '<a href="' + pageHref("docs") + '"' + cur("docs") + ">" + text("文档", "Docs") + "</a>" +
        '<div class="sage-mobile-lang-row"><span class="sage-mobile-lang-label">' + text("语言", "Language") + '</span><a class="sage-lang-btn" id="sage-mobile-lang-toggle" href="' + langHref + '" data-lang-toggle="true" aria-label="' + langAria + '">' + ICONS.globe + "<span data-lang-label>" + langLabel + "</span></a></div>" +
        '<div id="sage-mobile-auth-slot"><a href="' + loginUrl + '">' + text("登录", "Sign In") + "</a></div>" +
        '<div class="sage-mobile-cta-row"><a href="' + downloadUrl + '" class="ds-btn ds-btn-primary ds-btn-block">' + text("下载 Sage", "Download") + "</a></div>" +
      "</nav>";

    const productBtn = document.getElementById("sage-product-btn");
    const mega = document.getElementById("sage-product-mega");
    const nav = document.getElementById("sage-shell-nav");
    const mobileBtn = document.getElementById("sage-mobile-toggle");
    const mobileMenu = document.getElementById("sage-mobile-menu");

    const setMegaOpen = (open) => {
      if (!productBtn || !mega) return;
      productBtn.setAttribute("aria-expanded", String(open));
      mega.hidden = !open;
    };
    const setMobileOpen = (open) => {
      if (!mobileBtn || !mobileMenu) return;
      mobileBtn.setAttribute("aria-expanded", String(open));
      mobileBtn.setAttribute("aria-label", open ? text("关闭导航菜单", "Close navigation menu") : text("打开导航菜单", "Open navigation menu"));
      mobileBtn.innerHTML = open ? ICONS.x : ICONS.menu;
      mobileMenu.hidden = !open;
    };

    if (productBtn && mega) productBtn.addEventListener("click", () => setMegaOpen(mega.hidden));
    if (mobileBtn && mobileMenu) {
      mobileBtn.addEventListener("click", () => setMobileOpen(mobileMenu.hidden));
      mobileMenu.addEventListener("click", (e) => {
        if (e.target && e.target.closest && e.target.closest("a[href]")) setMobileOpen(false);
      });
    }

    header.querySelectorAll('a[data-lang-toggle="true"]').forEach((link) => {
      const refresh = () => link.setAttribute("href", buildLangToggleHref());
      link.addEventListener("pointerenter", refresh, { passive: true });
      link.addEventListener("focus", refresh, { passive: true });
      link.addEventListener("pointerdown", refresh, { passive: true });
      link.addEventListener("click", refresh);
    });
    window.addEventListener("hashchange", () => { syncLangLinks(header); syncAuthLinks(header); });
    window.addEventListener("popstate", () => { syncLangLinks(header); syncAuthLinks(header); });

    document.addEventListener("mousedown", (e) => {
      if (nav && !nav.contains(e.target)) setMegaOpen(false);
    });
    if (nav) {
      nav.addEventListener("focusout", (e) => {
        if (mega && !mega.hidden && e.relatedTarget && !nav.contains(e.relatedTarget)) setMegaOpen(false);
      });
    }
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (mega && !mega.hidden) { setMegaOpen(false); if (productBtn) productBtn.focus(); }
      if (mobileMenu && !mobileMenu.hidden) { setMobileOpen(false); if (mobileBtn) mobileBtn.focus(); }
    });

    const onScroll = () => header.toggleAttribute("data-scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  function renderFooter() {
    const footer = document.getElementById("sage-shell-footer");
    if (!footer) return;
    const home = homeHref();
    const storeUrl = storeHref();
    const loginUrl = escapeHtml(authHref());

    footer.className = "sage-footer";
    footer.innerHTML =
      '<div class="sage-ruler">' +
        '<div class="sage-footer-grid">' +
          "<div>" +
            '<a href="' + home + '" aria-label="' + text("Sage 首页", "Sage Home") + '" class="sage-footer-logo">' +
              '<img src="/assets/brand/sage-logo-website.svg" alt="Sage" width="96" height="42" loading="lazy" decoding="async" />' +
            "</a>" +
            '<p class="sage-footer-slogan">' + text("出海生意，交给 AI 团队。", "Your AI team for cross-border business.") + "</p>" +
          "</div>" +
          "<div>" +
            '<div class="sage-footer-heading">' + text("产品", "Products") + "</div>" +
            '<ul class="sage-footer-links">' +
              '<li><a href="' + pageHref("download") + '">Sage App</a></li>' +
              '<li><a href="' + storeUrl + '">Sage Store</a></li>' +
              '<li><span aria-disabled="true" class="sage-footer-static">' + text("工作台", "Workbench") + "</span></li>" +
            "</ul>" +
          "</div>" +
          "<div>" +
            '<div class="sage-footer-heading">' + text("了解 Sage", "Explore") + "</div>" +
            '<ul class="sage-footer-links">' +
              '<li><a href="' + pageHref("team") + '">' + text("AI 团队", "AI Team") + "</a></li>" +
              '<li><a href="' + home + '#team">' + text("经营场景", "Scenarios") + "</a></li>" +
              '<li><a href="' + pageHref("enterprise") + '">' + text("企业服务", "Enterprise") + "</a></li>" +
              '<li><a href="' + pageHref("pricing") + '">' + text("价格", "Pricing") + "</a></li>" +
            "</ul>" +
          "</div>" +
          "<div>" +
            '<div class="sage-footer-heading">' + text("资源", "Resources") + "</div>" +
            '<ul class="sage-footer-links">' +
              '<li><a href="' + pageHref("docs") + '">' + text("文档", "Docs") + "</a></li>" +
              '<li><a href="' + pageHref("docs", "?article=sage-store-api") + '">' + text("API 与 MCP 接入", "API & MCP") + "</a></li>" +
              '<li><a href="' + pageHref("download") + '">' + text("下载 Sage", "Download") + "</a></li>" +
              '<li><a href="' + home + '#contact">' + text("预约演示", "Book Demo") + "</a></li>" +
            "</ul>" +
          "</div>" +
          "<div>" +
            '<div class="sage-footer-heading">' + text("账户", "Account") + "</div>" +
            '<ul class="sage-footer-links">' +
              '<li><a data-auth-login-link="true" href="' + loginUrl + '">' + text("登录", "Sign In") + "</a></li>" +
              '<li><a href="' + pageHref("billing") + '">' + text("订阅与账单", "Billing") + "</a></li>" +
              '<li><a href="' + pageHref("trial") + '">' + text("免费体验", "Try Free") + "</a></li>" +
              '<li><a href="' + pageHref("notifications") + '">' + text("通知", "Notifications") + "</a></li>" +
            "</ul>" +
          "</div>" +
        "</div>" +
        '<div class="sage-footer-legal">' +
          '<ul class="sage-footer-legal-list">' +
            '<li><a href="' + pageHref("privacy") + '">' + text("隐私政策", "Privacy Policy") + "</a></li>" +
            '<li><a href="' + pageHref("terms") + '">' + text("服务条款", "Terms of Service") + "</a></li>" +
          "</ul>" +
          '<ul class="sage-footer-legal-list">' +
            '<li><span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span></li>' +
            '<li><a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer" lang="zh-CN">粤ICP备2026173751号</a></li>' +
          "</ul>" +
        "</div>" +
      "</div>";
  }

  /* --- Lightweight Motion Init (Spotlight, Count-Up, Offscreen Pause, Glides) --- */
  const REDUCED_MOTION = Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const FINE_POINTER = Boolean(window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches);

  function replayClass(el, cls) {
    if (!el || REDUCED_MOTION) return;
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
  }

  function attachGlide(container, options) {
    if (!container || container.hasAttribute("data-sm-glide")) return;
    container.setAttribute("data-sm-glide", "true");
    const bar = document.createElement("span");
    bar.className = "sm-glide-bar";
    bar.setAttribute("aria-hidden", "true");
    container.appendChild(bar);
    const isVerticalFn = options && typeof options.isVertical === "function" ? options.isVertical : () => false;

    const position = () => {
      const active = container.querySelector('[aria-pressed="true"],[aria-selected="true"],[data-state="active"],.is-active');
      if (!active) { bar.classList.remove("is-ready"); return; }
      const vertical = Boolean(isVerticalFn());
      bar.classList.toggle("is-vertical", vertical);
      if (vertical) {
        bar.style.width = "2px";
        bar.style.height = active.offsetHeight + "px";
        bar.style.transform = "translate3d(0, " + active.offsetTop + "px, 0)";
      } else {
        bar.style.height = "2px";
        bar.style.width = Math.max(16, active.offsetWidth - 12) + "px";
        bar.style.transform = "translate3d(" + (active.offsetLeft + 6) + "px, 0, 0)";
      }
      bar.classList.add("is-ready");
    };

    let raf = 0;
    const schedule = () => {
      if (raf) return;
      raf = requestAnimationFrame(() => { raf = 0; position(); });
    };
    if ("ResizeObserver" in window) new ResizeObserver(schedule).observe(container);
    window.addEventListener("resize", schedule, { passive: true });
    new MutationObserver(schedule).observe(container, {
      attributes: true,
      subtree: true,
      attributeFilter: ["aria-pressed", "aria-selected", "data-state", "class"],
    });
    container.addEventListener("click", () => { schedule(); setTimeout(schedule, 30); });
    schedule();
  }

  function initSpotlight() {
    if (!FINE_POINTER || REDUCED_MOTION) return;
    const selector = ".sm-spot,.sm-spot-dark,.tm-node,.tm-contract-card,.tm-role-card,.tm-gcard,.tm-dk-card,.tm-dk-step,.en-hub-card,.en-vault-card,.en-phase,.en-scard,.en-tier-col,.en-assure-card,.en-form-chamber,.pr-card,.dl-pkg-card,.dl-preview-card";
    let lastX = 0;
    let lastY = 0;
    let activeTarget = null;
    let raf = 0;

    const flush = () => {
      raf = 0;
      if (!activeTarget) return;
      const rect = activeTarget.getBoundingClientRect();
      activeTarget.style.setProperty("--sm-mx", (lastX - rect.left).toFixed(1) + "px");
      activeTarget.style.setProperty("--sm-my", (lastY - rect.top).toFixed(1) + "px");
    };

    document.addEventListener("pointermove", (e) => {
      const el = e.target && e.target.closest ? e.target.closest(selector) : null;
      if (!el) { activeTarget = null; return; }
      activeTarget = el;
      lastX = e.clientX;
      lastY = e.clientY;
      if (!raf) raf = requestAnimationFrame(flush);
    }, { passive: true });
  }

  function initCountUps() {
    const nodes = document.querySelectorAll("[data-sm-count]");
    if (!nodes.length) return;
    const formatNum = (val, decimals, useComma) => {
      const fixed = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
      if (!useComma) return fixed;
      const parts = fixed.split(".");
      parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
      return parts.join(".");
    };
    const run = (el) => {
      if (el.dataset.smCounted === "true") return;
      el.dataset.smCounted = "true";
      const raw = el.getAttribute("data-sm-count") || "";
      const target = Number(raw.replace(/,/g, ""));
      if (!Number.isFinite(target)) return;
      const decimals = (raw.split(".")[1] || "").length;
      const useComma = el.textContent.indexOf(",") !== -1 || target >= 1000;
      const finalStr = formatNum(target, decimals, useComma);
      el.setAttribute("aria-label", finalStr);
      if (REDUCED_MOTION) { el.textContent = finalStr; return; }
      const start = target * 0.72;
      const t0 = performance.now();
      const tick = (now) => {
        const p = Math.min(1, (now - t0) / 620);
        el.textContent = formatNum(start + (target - start) * (1 - Math.pow(1 - p, 3)), decimals, useComma);
        if (p < 1) requestAnimationFrame(tick);
        else el.textContent = finalStr;
      };
      requestAnimationFrame(tick);
    };

    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) { run(entry.target); io.unobserve(entry.target); }
        });
      }, { threshold: 0.2 });
      nodes.forEach((n) => io.observe(n));
    } else {
      nodes.forEach(run);
    }
  }

  function initOffscreenPause() {
    const ids = ["tm-orch", "tm-graphs", "roster", "en-hub", "en-console", "roadmap"];
    const targets = ids.map((id) => document.getElementById(id)).filter(Boolean);
    document.querySelectorAll("[data-sm-offscreen]").forEach((el) => {
      if (targets.indexOf(el) === -1) targets.push(el);
    });
    if (!targets.length || !("IntersectionObserver" in window)) return;
    const vis = (window.__SAGE_MOTION_VIS__ = window.__SAGE_MOTION_VIS__ || {});
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        const visible = entry.isIntersecting;
        entry.target.classList.toggle("sm-offscreen", !visible);
        if (entry.target.id) vis[entry.target.id] = visible;
      });
    }, { threshold: 0.01 });
    targets.forEach((el) => {
      const rect = el.getBoundingClientRect();
      const visible = rect.bottom > 0 && rect.top < window.innerHeight - 1;
      el.classList.toggle("sm-offscreen", !visible);
      if (el.id) vis[el.id] = visible;
      io.observe(el);
    });
  }

  function initMotion() {
    if (window.__SAGE_V2_MOTION_INIT__) return;
    window.__SAGE_V2_MOTION_INIT__ = true;
    initOffscreenPause();
    initSpotlight();
    initCountUps();
    document.querySelectorAll(".ent-mode-group").forEach((el) => attachGlide(el));
    document.querySelectorAll(".en-con-nav").forEach((el) => {
      attachGlide(el, { isVertical: () => window.innerWidth >= 780 });
    });
  }

  /* --- Public API & Boot --- */
  window.SageV2Shell = {
    isEn: isEn,
    homeHref: homeHref,
    pageHref: pageHref,
    storeHref: storeHref,
    authHref: authHref,
    normalizePhoneToE164: normalizePhoneToE164,
    submitConsultation: submitConsultation,
    getSession: () => currentSession,
    replayClass: replayClass,
    attachGlide: attachGlide,
  };

  function applySession(session) {
    if (!session || typeof session.authenticated !== "boolean") return;
    currentSession = session;
    if (session.authenticated === true && session.user && session.user.id) {
      mountAuthenticatedUI(session);
    }
  }

  function hydrateSession() {
    const slug = resolvePageSlug();
    if (document.body && document.body.hasAttribute("data-auth-page")) {
      const waitAuthSession = () => {
        const shared = window.sageInitialSession;
        if (shared && typeof shared.then === "function") {
          shared.then((session) => applySession(session)).catch(() => {});
        } else {
          fetchSession().then((session) => { if (session) applySession(session); });
        }
      };
      if (window.sageInitialSession || document.readyState === "complete") waitAuthSession();
      else document.addEventListener("DOMContentLoaded", waitAuthSession, { once: true });
      return;
    }
    if (slug === "billing" || slug === "checkout" || slug === "profile" || slug === "notifications") {
      return;
    }
    fetchSession().then((session) => {
      if (!session) return;
      applySession(session);
      window.dispatchEvent(new CustomEvent("sage:session", { detail: session }));
    });
  }

  function boot() {
    renderHeader();
    renderFooter();
    initMotion();
    window.addEventListener("sage:session", (event) => applySession(event.detail));
    hydrateSession();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
