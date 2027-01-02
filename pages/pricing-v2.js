/* Sage Pricing v2 — 12 Frozen SKUs Catalog Binding & Calibrated ROI/ROAS Estimator */
(function () {
  "use strict";

  var isEn = document.documentElement.lang === "en";
  var FX = 7.20;

  /* Frozen 12-SKU offline fallback matching src/pages/billing-catalog.json */
  var FROZEN_CATALOG = {
    version: "2026-12-19.1",
    terms_version: "purchase-2026-12",
    currency: "CNY",
    checkout_enabled: false,
    plans: [
      { code: "trial", audience: "personal", monthly_amount_minor: 0, annual_amount_minor: null, minimum_seats: 1, credits: null, purchasable: false },
      { code: "pro", audience: "personal", monthly_amount_minor: 19900, annual_amount_minor: 199000, minimum_seats: 1, credits: 2000, purchasable: false },
      { code: "pro_plus", audience: "personal", monthly_amount_minor: 49900, annual_amount_minor: 499000, minimum_seats: 1, credits: 6000, purchasable: false },
      { code: "ultra", audience: "personal", monthly_amount_minor: 199000, annual_amount_minor: 1990000, minimum_seats: 1, credits: 26000, purchasable: false },
      { code: "teams", audience: "business", monthly_amount_minor: 69900, annual_amount_minor: 699000, minimum_seats: 1, credits: 8000, purchasable: false },
      { code: "enterprise", audience: "business", monthly_amount_minor: null, annual_amount_minor: null, minimum_seats: 10, credits: null, purchasable: false }
    ],
    credit_packs: [
      { code: "credits_pack_1k", audience: "personal", unit_amount_minor: 11900, credits: 1000, purchasable: false },
      { code: "credits_pack_5k", audience: "personal", unit_amount_minor: 54900, credits: 5000, purchasable: false },
      { code: "credits_pack_10k_biz", audience: "business", unit_amount_minor: 99000, credits: 10000, purchasable: false },
      { code: "credits_pack_50k_biz", audience: "business", unit_amount_minor: 469000, credits: 50000, purchasable: false }
    ]
  };

  var catalog = JSON.parse(JSON.stringify(FROZEN_CATALOG));
  var purchaseCatalog = null;
  var purchaseBlocked = false;

  function findPurchaseMatch(code, planAudience) {
    if (purchaseBlocked || !purchaseCatalog || !Array.isArray(purchaseCatalog.items)) return null;
    for (var i = 0; i < purchaseCatalog.items.length; i++) {
      var item = purchaseCatalog.items[i];
      if (item && item.kind === "subscription" && item.code === code && item.billing_cycle === cycle && item.audience === planAudience && item.quote_available === true) {
        return item;
      }
    }
    return null;
  }

  function findPackPurchaseMatch(code, packAudience) {
    if (!purchaseCatalog || !Array.isArray(purchaseCatalog.items)) return null;
    for (var i = 0; i < purchaseCatalog.items.length; i++) {
      var item = purchaseCatalog.items[i];
      if (item && item.kind === "credits" && item.code === code && item.audience === packAudience && !item.billing_cycle && item.quote_available === true) {
        return item;
      }
    }
    return null;
  }

  function pageHref(slug, suffix) {
    if (window.SageV2Shell && typeof window.SageV2Shell.pageHref === "function") {
      return window.SageV2Shell.pageHref(slug, suffix || "");
    }
    return "/pages/" + slug + (isEn ? "-en" : "") + ".html" + (suffix || "");
  }

  function formatYuan(minor) {
    var yuan = minor / 100;
    if (Math.abs(yuan - Math.round(yuan)) < 0.001) {
      return "¥" + Math.round(yuan).toLocaleString("en-US");
    }
    return "¥" + yuan.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  }

  function formatMonthlyEq(annualMinor) {
    var monthly = (annualMinor / 100) / 12;
    return "¥" + monthly.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  }

  function formatNum(n) {
    return Math.round(n).toLocaleString("en-US");
  }

  function formatUsd(n) {
    var abs = Math.abs(n);
    var str = abs.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return (n < 0 ? "-$" : "$") + str;
  }

  function formatUsdShort(n) {
    var abs = Math.abs(n);
    var str = Math.round(abs).toLocaleString("en-US");
    return (n < 0 ? "-$" : "$") + str;
  }

  function formatRmbScale(n) {
    var sign = n < 0 ? "-" : "";
    var abs = Math.abs(n);
    if (isEn) {
      if (abs >= 1000000) return sign + "¥" + (abs / 1000000).toFixed(2) + "M";
      if (abs >= 1000) return sign + "¥" + (abs / 1000).toFixed(1) + "K";
      return sign + "¥" + Math.round(abs).toLocaleString("en-US");
    }
    return sign + "¥" + (abs / 10000).toFixed(1) + " 万";
  }

  function planByCode(code) {
    var list = Array.isArray(catalog.plans) ? catalog.plans : FROZEN_CATALOG.plans;
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].code === code) return list[i];
    }
    for (var j = 0; j < FROZEN_CATALOG.plans.length; j++) {
      if (FROZEN_CATALOG.plans[j].code === code) return FROZEN_CATALOG.plans[j];
    }
    return null;
  }

  function packByCode(code) {
    var list = Array.isArray(catalog.credit_packs) ? catalog.credit_packs : FROZEN_CATALOG.credit_packs;
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].code === code) return list[i];
    }
    for (var j = 0; j < FROZEN_CATALOG.credit_packs.length; j++) {
      if (FROZEN_CATALOG.credit_packs[j].code === code) return FROZEN_CATALOG.credit_packs[j];
    }
    return null;
  }

  function checkoutOpen() {
    return catalog && catalog.checkout_enabled === true;
  }

  var params = new URLSearchParams(location.search);
  var cycle = params.get("cycle") === "annual" ? "annual" : "monthly";
  var planParam = (params.get("plan") || "").toLowerCase();
  var audParam = (params.get("audience") || "").toLowerCase();
  var audience = (audParam === "business" || audParam === "enterprise")
    ? "business"
    : (audParam === "personal"
      ? "personal"
      : ((planParam === "teams" || planParam === "enterprise") ? "business" : "personal"));
  var teamsSeats = Math.max(1, Math.min(1000, parseInt(params.get("seats") || "1", 10) || 1));

  var PRESETS = {
    solo: { price: 39.9, orders: 1200, cogs: 13.5, fee: 30, ret: 5, acos: 18, headcount: 1 },
    growth: { price: 59.0, orders: 4500, cogs: 18.0, fee: 29, ret: 4.5, acos: 16, headcount: 2 },
    enterprise: { price: 48.0, orders: 15000, cogs: 14.5, fee: 28, ret: 4, acos: 15, headcount: 12 }
  };

  var FIELD_META = [
    { key: "price", param: "rc_p", id: "rc-price", rangeId: "rc-price-range", min: 10, max: 200, step: 0.5, integer: false },
    { key: "orders", param: "rc_o", id: "rc-orders", rangeId: "rc-orders-range", min: 100, max: 30000, step: 100, integer: true },
    { key: "cogs", param: "rc_c", id: "rc-cogs", rangeId: "rc-cogs-range", min: 2, max: 100, step: 0.5, integer: false },
    { key: "fee", param: "rc_f", id: "rc-fee", rangeId: "rc-fee-range", min: 10, max: 45, step: 0.5, integer: false },
    { key: "ret", param: "rc_r", id: "rc-return", rangeId: "rc-return-range", min: 0, max: 15, step: 0.5, integer: false },
    { key: "acos", param: "rc_a", id: "rc-acos", rangeId: "rc-acos-range", min: 5, max: 40, step: 0.5, integer: false },
    { key: "headcount", param: "rc_h", id: "rc-headcount", rangeId: "rc-headcount-range", min: 1, max: 30, step: 1, integer: true }
  ];

  var calcState = {
    price: 39.9,
    orders: 1200,
    cogs: 13.5,
    fee: 30,
    ret: 5,
    acos: 18,
    headcount: 1
  };

  FIELD_META.forEach(function (meta) {
    var raw = params.get(meta.param);
    if (raw === null || raw.trim() === "") return;
    var parsed = parseFloat(raw);
    if (!isFinite(parsed)) return;
    var clamped = Math.max(meta.min, Math.min(meta.max, parsed));
    calcState[meta.key] = meta.integer ? Math.round(clamped) : Math.round(clamped * 10) / 10;
  });

  var UI = isEn ? {
    personalHeading: "Personal Plans",
    businessHeading: "Business Plans",
    annualBadge: "Annual · Save 2 months (pay 10, get 12)",
    bannerPreviewTitle: "Self-serve online checkout is opening soon",
    bannerPreviewDesc: "All 12 confirmed SKU prices and entitlements below are final (CNY, tax-inclusive). Online payment is not yet active; view live availability in Billing, download the desktop app, or book a business demo.",
    bannerOpenTitle: "Self-serve online checkout is open",
    bannerOpenDesc: "All 12 official plans and credit packs are fixed-term one-time purchases in CNY (tax-inclusive) via Alipay and WeChat Pay with no automatic renewal or auto-charge. For after-sales support, manual electronic VAT invoices, or multi-seat Teams orders, email support@sagegogo.com.",
    unitMo: "/ mo",
    unitYr: "/ yr",
    unitSeatMo: "/ seat / mo",
    unitSeatYr: "/ seat / yr",
    creditsMo: "Credits / mo",
    ctaAvailability: "View Plan & Availability",
    ctaPackAvailability: "View Availability",
    ctaSubscribe: "Subscribe to ",
    ctaBuyPack: "Buy Credit Pack",
    ctaTrial: "Start Free Trial",
    ctaPilot: "Book Demo & Scoping",
    seatLabel: function (n) { return n === 1 ? "1 seat" : n + " seats"; },
    save2Tag: "Save 2 mo",
    buy10Get12: "Pay 10, get 12",
    soloAnnualNote: function (eq) { return "Equivalent to " + eq + " / mo"; },
    soloMonthlyNote: function (yr, eq) { return "Annual " + yr + " / yr (" + eq + "/mo · save 2 mo)"; },
    teamsMonthlyNote: function (seats, moTotal, yrTotal, eq) {
      return seats + (seats === 1 ? " seat total " : " seats total ") + moTotal + " / mo · Annual " + yrTotal + " / yr (" + eq + "/seat/mo)";
    },
    teamsAnnualNote: function (seats, yrTotal, eq) {
      return "Eq. " + eq + " / seat / mo · " + seats + (seats === 1 ? " seat total " : " seats total ") + yrTotal + " / yr";
    },
    cycleMonthly: "Monthly",
    cycleAnnual: "Annual (Save 2 mo)",
    breakEvenAcos: "Break-even ACoS ",
    negPreAd: "Negative pre-ad margin",
    noBreakEven: "No break-even margin",
    netMargin: "Net margin ",
    perMoSuffix: " / mo",
    preAdMargin: "Pre-ad margin ",
    acosAbove: function (p) { return "ACoS above break-even (" + p + "%)"; },
    legCogs: "COGS",
    legFee: "Fees",
    legRet: "Returns",
    legAcos: "Ads",
    legNet: "Net",
    legLoss: "Loss",
    entHighlight: "10+ seats: Book Enterprise Pilot →",
    entSubtle: "Need private hosting or custom ERP? Book Pilot →",
    copyDefault: "Copy Estimator Link",
    copyDone: "Link Copied ✓",
    copyLive: "Estimator link copied to clipboard",
    audAria: "Plan audience",
    segAria: "Billing cycle",
    seatGroupAria: "Teams seats",
    seatDecAria: "Decrease seats",
    seatIncAria: "Increase seats",
    presetsAria: "Calculator presets"
  } : {
    personalHeading: "个人方案",
    businessHeading: "企业方案",
    annualBadge: "年付省 2 个月（买 10 送 2）",
    bannerPreviewTitle: "线上自助收银即将开放",
    bannerPreviewDesc: "当前展示 12 档正式确认价目与权益口径（人民币含税），暂不发起线上扣款。可前往账单页查看开放状态、下载客户端体验，或预约企业演示。",
    bannerOpenTitle: "线上自助收银已开放",
    bannerOpenDesc: "全部 12 档正式方案与加油包均为人民币含税固定期限一次性购买，到期不自动扣费，支持支付宝与微信支付；售后咨询、增值税电子普通发票开具及 Teams 多席位采购请联系 support@sagegogo.com。",
    unitMo: "/ 月",
    unitYr: "/ 年",
    unitSeatMo: "/ 席 / 月",
    unitSeatYr: "/ 席 / 年",
    creditsMo: "Credits / 月",
    ctaAvailability: "查看方案与开放状态",
    ctaPackAvailability: "查看开放状态",
    ctaSubscribe: "订阅 ",
    ctaBuyPack: "立即购买加油包",
    ctaTrial: "开始免费体验",
    ctaPilot: "预约演示与评估",
    seatLabel: function (n) { return n + " 席"; },
    save2Tag: "省 2 个月",
    buy10Get12: "买 10 送 2",
    soloAnnualNote: function (eq) { return "折合 " + eq + " / 月"; },
    soloMonthlyNote: function (yr, eq) { return "年付 " + yr + " / 年（折合 " + eq + "/月 · 省 2 个月）"; },
    teamsMonthlyNote: function (seats, moTotal, yrTotal, eq) {
      return seats + " 席合计 " + moTotal + " / 月 · 年付 " + yrTotal + " / 年（折合 " + eq + "/席/月）";
    },
    teamsAnnualNote: function (seats, yrTotal, eq) {
      return "折合 " + eq + " / 席 / 月 · " + seats + " 席合计 " + yrTotal + " / 年";
    },
    cycleMonthly: "按月付",
    cycleAnnual: "按年付 · 省 2 个月",
    breakEvenAcos: "保本 ACoS ",
    negPreAd: "广告前毛利为负",
    noBreakEven: "无保本空间",
    netMargin: "净利率 ",
    perMoSuffix: " / 月",
    preAdMargin: "广告前毛利 ",
    acosAbove: function (p) { return "ACoS 高于保本线 " + p + "%"; },
    legCogs: "采购",
    legFee: "平台",
    legRet: "退货",
    legAcos: "广告",
    legNet: "净利",
    legLoss: "亏损",
    entHighlight: "10 席以上推荐预约企业专项试点 →",
    entSubtle: "需要专属治理或私有化？预约企业演示 →",
    copyDefault: "复制测算配置链接",
    copyDone: "已复制链接 ✓",
    copyLive: "已将测算配置链接复制到剪贴板",
    audAria: "适用对象",
    segAria: "计费周期",
    seatGroupAria: "Teams 席位",
    seatDecAria: "减少席位",
    seatIncAria: "增加席位",
    presetsAria: "测算预设场景"
  };

  function pickCard(code) {
    var el = document.querySelector('[data-plan-code="' + code + '"]');
    if (!el) return null;
    return {
      card: el,
      priceVal: el.querySelector(".pr-price-val"),
      unit: el.querySelector(".pr-price-unit"),
      note: el.querySelector(".pr-price-note"),
      metaStrong: el.querySelector(".pr-meta-slot strong"),
      cta: el.querySelector(".pr-btn-equal")
    };
  }

  var refs = {
    grid: document.getElementById("plans-grid"),
    banner: document.getElementById("pr-checkout-banner"),
    statusTitle: document.getElementById("pr-status-title"),
    statusDesc: document.getElementById("pr-status-desc"),
    audGroup: document.querySelector(".pr-aud-seg"),
    audBtns: Array.prototype.slice.call(document.querySelectorAll("[data-audience]")),
    tierHeading: document.getElementById("pr-tier-heading"),
    annualBadge: document.getElementById("pr-annual-badge"),
    segGroup: document.querySelector(".pr-seg"),
    cycleBtns: Array.prototype.slice.call(document.querySelectorAll("[data-cycle]")),
    seatGroup: document.querySelector(".pr-stepper"),
    seatDec: document.getElementById("pr-seat-dec"),
    seatInc: document.getElementById("pr-seat-inc"),
    seatVal: document.getElementById("pr-seat-val"),
    teamsCredits: document.getElementById("pr-teams-credits"),
    cards: {
      trial: pickCard("trial"),
      pro: pickCard("pro"),
      pro_plus: pickCard("pro_plus"),
      ultra: pickCard("ultra"),
      teams: pickCard("teams"),
      enterprise: pickCard("enterprise")
    }
  };

  function syncBanner() {
    var open = checkoutOpen();
    if (refs.banner) refs.banner.setAttribute("data-checkout-status", open ? "open" : "preview");
    if (refs.statusTitle) refs.statusTitle.textContent = open ? UI.bannerOpenTitle : UI.bannerPreviewTitle;
    if (refs.statusDesc) refs.statusDesc.textContent = open ? UI.bannerOpenDesc : UI.bannerPreviewDesc;
    document.querySelectorAll("[data-status-link]").forEach(function (a) {
      var kind = a.getAttribute("data-status-link");
      if (kind === "billing") a.setAttribute("href", pageHref("billing"));
      else if (kind === "download") a.setAttribute("href", pageHref("download"));
      else if (kind === "pilot") a.setAttribute("href", pageHref("enterprise", "#pilot"));
    });
  }

  function planCtaHref(code, seats) {
    if (code === "trial") return pageHref("trial");
    if (code === "enterprise") return pageHref("enterprise", "#pilot");
    var q = "?plan=" + encodeURIComponent(code) + "&cycle=" + encodeURIComponent(cycle);
    if (code === "teams") q += "&seats=" + String(seats || teamsSeats);
    return checkoutOpen() ? pageHref("checkout", q) : pageHref("billing", q);
  }

  function planCtaLabel(code, displayName) {
    if (code === "trial") return UI.ctaTrial;
    if (code === "enterprise") return UI.ctaPilot;
    return checkoutOpen() ? UI.ctaSubscribe + displayName : UI.ctaAvailability;
  }

  function syncURL() {
    try {
      var q = new URLSearchParams(location.search);
      if (audience === "business") q.set("audience", "business");
      else q.delete("audience");
      if (cycle === "annual") q.set("cycle", "annual");
      else q.delete("cycle");
      if (teamsSeats !== 1) q.set("seats", String(teamsSeats));
      else q.delete("seats");
      var str = q.toString();
      history.replaceState(null, "", location.pathname + (str ? "?" + str : "") + location.hash);
    } catch (_) {}
  }

  function renderPlans() {
    var isBiz = audience === "business";
    if (refs.audGroup) refs.audGroup.setAttribute("aria-label", UI.audAria);
    if (refs.segGroup) refs.segGroup.setAttribute("aria-label", UI.segAria);
    if (refs.seatGroup) refs.seatGroup.setAttribute("aria-label", UI.seatGroupAria);
    if (refs.seatDec) refs.seatDec.setAttribute("aria-label", UI.seatDecAria);
    if (refs.seatInc) refs.seatInc.setAttribute("aria-label", UI.seatIncAria);

    refs.audBtns.forEach(function (btn) {
      btn.setAttribute("aria-pressed", String(btn.dataset.audience === audience));
    });
    refs.cycleBtns.forEach(function (btn) {
      btn.setAttribute("aria-pressed", String(btn.dataset.cycle === cycle));
    });

    if (refs.tierHeading) refs.tierHeading.textContent = isBiz ? UI.businessHeading : UI.personalHeading;
    if (refs.annualBadge) refs.annualBadge.textContent = UI.annualBadge;
    if (refs.grid) refs.grid.classList.toggle("is-business", isBiz);

    ["trial", "pro", "pro_plus", "ultra"].forEach(function (k) {
      if (refs.cards[k]) refs.cards[k].card.hidden = isBiz;
    });
    ["teams", "enterprise"].forEach(function (k) {
      if (refs.cards[k]) refs.cards[k].card.hidden = !isBiz;
    });

    /* Trial & Enterprise CTAs */
    if (refs.cards.trial && refs.cards.trial.cta) {
      refs.cards.trial.cta.setAttribute("href", planCtaHref("trial"));
      refs.cards.trial.cta.textContent = planCtaLabel("trial", "Trial");
    }
    if (refs.cards.enterprise && refs.cards.enterprise.cta) {
      refs.cards.enterprise.cta.setAttribute("href", planCtaHref("enterprise"));
      refs.cards.enterprise.cta.textContent = planCtaLabel("enterprise", "Enterprise");
    }

    /* Personal paid SKUs: pro, pro_plus, ultra */
    [["pro", "Pro"], ["pro_plus", "Pro+"], ["ultra", "Ultra"]].forEach(function (pair) {
      var code = pair[0];
      var label = pair[1];
      var card = refs.cards[code];
      var sku = planByCode(code);
      if (!card || !sku) return;
      var moMinor = sku.monthly_amount_minor;
      var yrMinor = sku.annual_amount_minor;
      var eqStr = formatMonthlyEq(yrMinor);

      if (cycle === "annual") {
        if (card.priceVal) card.priceVal.textContent = formatYuan(yrMinor);
        if (card.unit) card.unit.textContent = UI.unitYr;
        if (card.note) {
          card.note.innerHTML = UI.soloAnnualNote(eqStr) + '<span class="pr-discount-tag">' + UI.save2Tag + "</span>";
        }
      } else {
        if (card.priceVal) card.priceVal.textContent = formatYuan(moMinor);
        if (card.unit) card.unit.textContent = UI.unitMo;
        if (card.note) card.note.textContent = UI.soloMonthlyNote(formatYuan(yrMinor), eqStr);
      }

      if (card.metaStrong && sku.credits != null) {
        card.metaStrong.textContent = formatNum(sku.credits) + " " + UI.creditsMo;
      }
      if (card.cta) {
        var match = findPurchaseMatch(code, "personal");
        if (match) {
          card.cta.dataset.purchaseProduct = match.id;
          card.cta.setAttribute("href", pageHref("checkout", "?product=" + encodeURIComponent(match.id) + "&seats=1"));
          card.cta.textContent = UI.ctaSubscribe + label;
        } else {
          delete card.cta.dataset.purchaseProduct;
          card.cta.setAttribute("href", planCtaHref(code));
          card.cta.textContent = planCtaLabel(code, label);
        }
      }
    });

    /* Teams SKU (1..1000 seats) */
    var teamsSku = planByCode("teams");
    var teamsCard = refs.cards.teams;
    if (teamsCard && teamsSku) {
      var minSeats = Math.max(1, teamsSku.minimum_seats || 1);
      if (teamsSeats < minSeats) teamsSeats = minSeats;
      var tMo = teamsSku.monthly_amount_minor;
      var tYr = teamsSku.annual_amount_minor;
      var tEq = formatMonthlyEq(tYr);
      var moTotal = formatYuan(tMo * teamsSeats);
      var yrTotal = formatYuan(tYr * teamsSeats);

      if (cycle === "annual") {
        if (teamsCard.priceVal) teamsCard.priceVal.textContent = formatYuan(tYr);
        if (teamsCard.unit) teamsCard.unit.textContent = UI.unitSeatYr;
        if (teamsCard.note) {
          teamsCard.note.innerHTML = UI.teamsAnnualNote(teamsSeats, yrTotal, tEq) + '<span class="pr-discount-tag">' + UI.buy10Get12 + "</span>";
        }
      } else {
        if (teamsCard.priceVal) teamsCard.priceVal.textContent = formatYuan(tMo);
        if (teamsCard.unit) teamsCard.unit.textContent = UI.unitSeatMo;
        if (teamsCard.note) teamsCard.note.textContent = UI.teamsMonthlyNote(teamsSeats, moTotal, yrTotal, tEq);
      }

      if (refs.seatVal) refs.seatVal.textContent = UI.seatLabel(teamsSeats);
      if (refs.seatDec) {
        if (teamsSeats <= minSeats && document.activeElement === refs.seatDec && refs.seatInc) refs.seatInc.focus();
        refs.seatDec.disabled = teamsSeats <= minSeats;
      }
      if (refs.seatInc) {
        if (teamsSeats >= 1000 && document.activeElement === refs.seatInc && refs.seatDec) refs.seatDec.focus();
        refs.seatInc.disabled = teamsSeats >= 1000;
      }
      if (refs.teamsCredits && teamsSku.credits != null) {
        refs.teamsCredits.textContent = formatNum(teamsSku.credits * teamsSeats) + " " + UI.creditsMo;
      }
      if (teamsCard.cta) {
        var teamsMatch = findPurchaseMatch("teams", "business");
        if (teamsMatch) {
          teamsCard.cta.dataset.purchaseProduct = teamsMatch.id;
          teamsCard.cta.setAttribute("href", pageHref("checkout", "?product=" + encodeURIComponent(teamsMatch.id) + "&seats=" + String(teamsSeats)));
          teamsCard.cta.textContent = UI.ctaSubscribe + "Teams";
        } else {
          delete teamsCard.cta.dataset.purchaseProduct;
          teamsCard.cta.setAttribute("href", planCtaHref("teams", teamsSeats));
          teamsCard.cta.textContent = planCtaLabel("teams", "Teams");
        }
      }
    }

    syncURL();
  }

  function renderCreditPacks() {
    ["credits_pack_1k", "credits_pack_5k", "credits_pack_10k_biz", "credits_pack_50k_biz"].forEach(function (code) {
      var sku = packByCode(code);
      var card = document.querySelector('.pr-pack-card[data-sku-code="' + code + '"]');
      if (!sku || !card) return;
      var creditsEl = card.querySelector(".pr-pack-credits");
      var priceEl = card.querySelector(".pr-pack-price");
      var ctaEl = card.querySelector(".pr-pack-cta");
      if (creditsEl && sku.credits != null) creditsEl.textContent = formatNum(sku.credits) + " Credits";
      if (priceEl && sku.unit_amount_minor != null) priceEl.textContent = formatYuan(sku.unit_amount_minor);
      if (ctaEl) {
        var packAudience = sku.audience || card.getAttribute("data-pack-audience");
        var packMatch = findPackPurchaseMatch(code, packAudience);
        if (packMatch) {
          ctaEl.dataset.purchaseProduct = packMatch.id;
          ctaEl.setAttribute("href", pageHref("checkout", "?pack=" + encodeURIComponent(code) + "&product=" + encodeURIComponent(packMatch.id) + "&seats=1"));
          ctaEl.textContent = UI.ctaBuyPack;
        } else {
          delete ctaEl.dataset.purchaseProduct;
          if (checkoutOpen()) {
            ctaEl.setAttribute("href", pageHref("checkout", "?pack=" + encodeURIComponent(code)));
            ctaEl.textContent = UI.ctaBuyPack;
          } else {
            ctaEl.setAttribute("href", pageHref("billing", "?pack=" + encodeURIComponent(code) + "#credits"));
            ctaEl.textContent = UI.ctaPackAvailability;
          }
        }
      }
    });
  }

  /* ROI / ROAS Calculator */
  var calcRefs = null;
  var copyTimer = null;

  function clampField(meta, val) {
    if (!isFinite(val)) return calcState[meta.key];
    var next = Math.max(meta.min, Math.min(meta.max, val));
    return meta.integer ? Math.round(next) : Math.round(next * 10) / 10;
  }

  function matchesPreset(preset) {
    return FIELD_META.every(function (m) {
      return Math.abs(calcState[m.key] - preset[m.key]) < 0.001;
    });
  }

  function recommendPlan(headcount, orders) {
    var pro = planByCode("pro");
    var proPlus = planByCode("pro_plus");
    var ultra = planByCode("ultra");
    var teams = planByCode("teams");

    if (headcount <= 1 && orders <= 1500) {
      return {
        code: "pro",
        name: "Pro",
        seats: 1,
        perSeat: false,
        monthlyMinor: pro.monthly_amount_minor,
        annualMinor: pro.annual_amount_minor,
        credits: pro.credits,
        showEntLink: false,
        entHighlight: false
      };
    }
    if (headcount <= 2 && orders <= 3000) {
      return {
        code: "pro_plus",
        name: "Pro+",
        seats: 1,
        perSeat: false,
        monthlyMinor: proPlus.monthly_amount_minor,
        annualMinor: proPlus.annual_amount_minor,
        credits: proPlus.credits,
        showEntLink: false,
        entHighlight: false
      };
    }
    if (headcount <= 2 && orders > 3000) {
      return {
        code: "ultra",
        name: "Ultra",
        seats: 1,
        perSeat: false,
        monthlyMinor: ultra.monthly_amount_minor,
        annualMinor: ultra.annual_amount_minor,
        credits: ultra.credits,
        showEntLink: false,
        entHighlight: false
      };
    }
    var seats = Math.max(1, Math.round(headcount));
    return {
      code: "teams",
      name: "Teams",
      seats: seats,
      perSeat: true,
      monthlyMinor: teams.monthly_amount_minor,
      annualMinor: teams.annual_amount_minor,
      credits: teams.credits * seats,
      showEntLink: true,
      entHighlight: headcount >= 10
    };
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (_) {}
    document.body.removeChild(ta);
  }

  function initCalc() {
    var section = document.getElementById("roi-calc");
    if (!section) return;

    calcRefs = {
      presetsGroup: section.querySelector(".rc-presets"),
      presetBtns: Array.prototype.slice.call(section.querySelectorAll("[data-rc-preset]")),
      roasVal: document.getElementById("rc-roas-val"),
      roasSub: document.getElementById("rc-roas-sub"),
      unitVal: document.getElementById("rc-unit-val"),
      unitSub: document.getElementById("rc-unit-sub"),
      gmvVal: document.getElementById("rc-gmv-val"),
      gmvSub: document.getElementById("rc-gmv-sub"),
      netVal: document.getElementById("rc-net-val"),
      netSub: document.getElementById("rc-net-sub"),
      barStatus: document.getElementById("rc-bar-status"),
      segCogs: document.getElementById("rc-seg-cogs"),
      segFee: document.getElementById("rc-seg-fee"),
      segRet: document.getElementById("rc-seg-ret"),
      segAcos: document.getElementById("rc-seg-acos"),
      segNet: document.getElementById("rc-seg-net"),
      legCogs: document.getElementById("rc-leg-cogs"),
      legFee: document.getElementById("rc-leg-fee"),
      legRet: document.getElementById("rc-leg-ret"),
      legAcos: document.getElementById("rc-leg-acos"),
      legNet: document.getElementById("rc-leg-net"),
      recCycle: document.getElementById("rc-rec-cycle"),
      recPlan: document.getElementById("rc-rec-plan"),
      recPrice: document.getElementById("rc-rec-price"),
      recMeta: document.getElementById("rc-rec-meta"),
      cta: document.getElementById("rc-cta"),
      entLink: document.getElementById("rc-ent-link"),
      copyBtn: document.getElementById("rc-copy-link"),
      copyLive: document.getElementById("rc-copy-live"),
      fields: FIELD_META.map(function (meta) {
        return {
          meta: meta,
          numInput: document.getElementById(meta.id),
          rangeInput: document.getElementById(meta.rangeId)
        };
      })
    };

    if (calcRefs.presetsGroup) calcRefs.presetsGroup.setAttribute("aria-label", UI.presetsAria);

    calcRefs.presetBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var preset = PRESETS[btn.dataset.rcPreset];
        if (!preset) return;
        FIELD_META.forEach(function (meta) { calcState[meta.key] = preset[meta.key]; });
        calcRefs.fields.forEach(function (f) {
          f.numInput.value = String(calcState[f.meta.key]);
          f.rangeInput.value = String(calcState[f.meta.key]);
        });
        renderCalc();
      });
    });

    calcRefs.fields.forEach(function (f) {
      if (!f.numInput || !f.rangeInput) return;
      f.rangeInput.addEventListener("input", function () {
        var next = clampField(f.meta, parseFloat(f.rangeInput.value));
        calcState[f.meta.key] = next;
        f.numInput.value = String(next);
        renderCalc();
      });
      f.numInput.addEventListener("input", function () {
        var parsed = parseFloat(f.numInput.value);
        if (!isFinite(parsed)) return;
        var next = clampField(f.meta, parsed);
        calcState[f.meta.key] = next;
        f.rangeInput.value = String(next);
        renderCalc();
      });
      f.numInput.addEventListener("blur", function () {
        var parsed = parseFloat(f.numInput.value);
        var next = clampField(f.meta, isFinite(parsed) ? parsed : calcState[f.meta.key]);
        calcState[f.meta.key] = next;
        f.numInput.value = String(next);
        f.rangeInput.value = String(next);
        renderCalc();
      });
      f.numInput.value = String(calcState[f.meta.key]);
      f.rangeInput.value = String(calcState[f.meta.key]);
    });

    if (calcRefs.copyBtn) {
      calcRefs.copyBtn.addEventListener("click", function () {
        var q = new URLSearchParams();
        q.set("cycle", cycle);
        FIELD_META.forEach(function (m) { q.set(m.param, String(calcState[m.key])); });
        var url = location.origin + location.pathname + "?" + q.toString() + "#roi-calc";
        var finish = function () {
          calcRefs.copyBtn.textContent = UI.copyDone;
          calcRefs.copyBtn.classList.add("is-copied");
          if (calcRefs.copyLive) calcRefs.copyLive.textContent = UI.copyLive;
          if (copyTimer) clearTimeout(copyTimer);
          copyTimer = setTimeout(function () {
            calcRefs.copyBtn.textContent = UI.copyDefault;
            calcRefs.copyBtn.classList.remove("is-copied");
            copyTimer = null;
          }, 1800);
        };
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          navigator.clipboard.writeText(url).then(finish, function () { fallbackCopy(url); finish(); });
        } else {
          fallbackCopy(url);
          finish();
        }
      });
    }
  }

  function renderCalc() {
    if (!calcRefs) return;

    calcRefs.presetBtns.forEach(function (btn) {
      var preset = PRESETS[btn.dataset.rcPreset];
      if (preset) btn.setAttribute("aria-pressed", String(matchesPreset(preset)));
    });

    var price = calcState.price;
    var orders = calcState.orders;
    var cogs = calcState.cogs;
    var feeRatio = calcState.fee / 100;
    var returnRatio = calcState.ret / 100;
    var acosRatio = calcState.acos / 100;
    var cogsRatio = price > 0 ? cogs / price : 0;
    var preAdMarginRatio = 1 - cogsRatio - feeRatio - returnRatio;
    var netMarginRatio = preAdMarginRatio - acosRatio;
    var unitNetUsd = price * netMarginRatio;
    var monthlyGmvUsd = price * orders;
    var monthlyGmvRmb = monthlyGmvUsd * FX;
    var monthlyNetUsd = unitNetUsd * orders;
    var monthlyNetRmb = monthlyNetUsd * FX;

    if (preAdMarginRatio > 0.0001) {
      calcRefs.roasVal.textContent = (1 / preAdMarginRatio).toFixed(2) + "x";
      calcRefs.roasSub.textContent = UI.breakEvenAcos + (preAdMarginRatio * 100).toFixed(1) + "%";
    } else {
      calcRefs.roasVal.textContent = "—";
      calcRefs.roasSub.textContent = preAdMarginRatio < -0.0001 ? UI.negPreAd : UI.noBreakEven;
    }

    var safeNetRatio = Math.abs(netMarginRatio) < 0.00005 ? 0 : netMarginRatio;
    var safePreAd = Math.abs(preAdMarginRatio) < 0.00005 ? 0 : preAdMarginRatio;
    var safeUnit = Math.abs(unitNetUsd) < 0.005 ? 0 : unitNetUsd;
    var safeNetRmb = Math.abs(monthlyNetRmb) < 50 ? 0 : monthlyNetRmb;
    var safeNetUsd = Math.abs(monthlyNetUsd) < 0.5 ? 0 : monthlyNetUsd;

    calcRefs.unitVal.textContent = formatUsd(safeUnit);
    calcRefs.unitSub.textContent = UI.netMargin + (safeNetRatio * 100).toFixed(1) + "%";
    calcRefs.gmvVal.textContent = formatRmbScale(monthlyGmvRmb);
    calcRefs.gmvSub.textContent = formatUsdShort(monthlyGmvUsd) + UI.perMoSuffix;
    calcRefs.netVal.textContent = formatRmbScale(safeNetRmb);
    calcRefs.netSub.textContent = formatUsdShort(safeNetUsd) + UI.perMoSuffix;

    var cogsPct = Math.max(0, cogsRatio * 100);
    var feePct = Math.max(0, feeRatio * 100);
    var retPct = Math.max(0, returnRatio * 100);
    var acosPct = Math.max(0, acosRatio * 100);
    var netPos = Math.max(0, netMarginRatio * 100);
    var barSum = Math.max(100, cogsPct + feePct + retPct + acosPct + netPos);

    calcRefs.segCogs.style.width = ((cogsPct / barSum) * 100).toFixed(2) + "%";
    calcRefs.segFee.style.width = ((feePct / barSum) * 100).toFixed(2) + "%";
    calcRefs.segRet.style.width = ((retPct / barSum) * 100).toFixed(2) + "%";
    calcRefs.segAcos.style.width = ((acosPct / barSum) * 100).toFixed(2) + "%";
    calcRefs.segNet.style.width = ((netPos / barSum) * 100).toFixed(2) + "%";

    if (safePreAd > 0 && safeNetRatio < 0) {
      calcRefs.barStatus.textContent = UI.acosAbove((safePreAd * 100).toFixed(1));
    } else {
      calcRefs.barStatus.textContent = UI.preAdMargin + (safePreAd * 100).toFixed(1) + "%";
    }

    calcRefs.legCogs.textContent = UI.legCogs + " " + cogsPct.toFixed(1) + "%";
    calcRefs.legFee.textContent = UI.legFee + " " + feePct.toFixed(1) + "%";
    calcRefs.legRet.textContent = UI.legRet + " " + retPct.toFixed(1) + "%";
    calcRefs.legAcos.textContent = UI.legAcos + " " + acosPct.toFixed(1) + "%";
    calcRefs.legNet.textContent = (safeNetRatio < 0 ? UI.legLoss : UI.legNet) + " " + (safeNetRatio * 100).toFixed(1) + "%";

    var rec = recommendPlan(calcState.headcount, calcState.orders);
    var annualTotalMinor = rec.annualMinor * rec.seats;
    var monthlyTotalMinor = rec.monthlyMinor * rec.seats;
    var monthlyEqYuan = cycle === "annual" ? (annualTotalMinor / 100) / 12 : (monthlyTotalMinor / 100);
    var gmvSharePct = monthlyGmvRmb > 0 ? (monthlyEqYuan / monthlyGmvRmb) * 100 : 0;
    var shareText = gmvSharePct < 0.01 ? "<0.01%" : gmvSharePct.toFixed(2) + "%";

    calcRefs.recCycle.textContent = cycle === "annual" ? UI.cycleAnnual : UI.cycleMonthly;
    calcRefs.recPlan.textContent = rec.perSeat ? rec.name + " (" + UI.seatLabel(rec.seats) + ")" : rec.name;

    if (cycle === "annual") {
      calcRefs.recPrice.textContent = formatYuan(annualTotalMinor) + UI.unitYr;
      calcRefs.recMeta.innerHTML = (isEn
        ? UI.seatLabel(rec.seats) + " · " + formatNum(rec.credits) + " Credits / mo · eq. " + formatMonthlyEq(annualTotalMinor) + "/mo · "
        : UI.seatLabel(rec.seats) + " · " + formatNum(rec.credits) + " Credits / 月 · 折合 " + formatMonthlyEq(annualTotalMinor) + "/月 · ") +
        '<span class="rc-rec-share">' + (isEn ? "~" + shareText + " of monthly GMV" : "约占月 GMV " + shareText) + "</span>";
    } else {
      calcRefs.recPrice.textContent = formatYuan(monthlyTotalMinor) + UI.unitMo;
      calcRefs.recMeta.innerHTML = (isEn
        ? UI.seatLabel(rec.seats) + " · " + formatNum(rec.credits) + " Credits / mo · "
        : UI.seatLabel(rec.seats) + " · " + formatNum(rec.credits) + " Credits / 月 · ") +
        '<span class="rc-rec-share">' + (isEn ? "~" + shareText + " of monthly GMV" : "约占月 GMV " + shareText) + "</span>";
    }

    calcRefs.cta.setAttribute("href", planCtaHref(rec.code, rec.seats));
    calcRefs.cta.textContent = checkoutOpen()
      ? (isEn ? "Choose " + rec.name : "订阅 " + rec.name)
      : (isEn ? "View " + rec.name + " Availability" : "查看 " + rec.name + " 开放状态");

    if (calcRefs.entLink) {
      calcRefs.entLink.setAttribute("href", pageHref("enterprise", "#pilot"));
      calcRefs.entLink.hidden = !rec.showEntLink;
      calcRefs.entLink.textContent = rec.entHighlight ? UI.entHighlight : UI.entSubtle;
    }
  }

  function bindEvents() {
    refs.audBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var next = btn.dataset.audience === "business" ? "business" : "personal";
        if (next === audience) return;
        audience = next;
        renderPlans();
      });
    });

    refs.cycleBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var next = btn.dataset.cycle === "annual" ? "annual" : "monthly";
        if (next === cycle) return;
        cycle = next;
        renderPlans();
        renderCalc();
      });
    });

    if (refs.seatDec) {
      refs.seatDec.addEventListener("click", function () {
        var minSeats = Math.max(1, (planByCode("teams") && planByCode("teams").minimum_seats) || 1);
        var next = Math.max(minSeats, teamsSeats - 1);
        if (next === teamsSeats) return;
        teamsSeats = next;
        renderPlans();
      });
    }

    if (refs.seatInc) {
      refs.seatInc.addEventListener("click", function () {
        var next = Math.min(1000, teamsSeats + 1);
        if (next === teamsSeats) return;
        teamsSeats = next;
        renderPlans();
      });
    }
  }

  function loadLiveCatalog() {
    if (!window.fetch) return;
    fetch("/api/billing/catalog", {
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" }
    })
      .then(function (res) {
        if (!res.ok) throw new Error("CATALOG_HTTP_" + res.status);
        return res.json();
      })
      .then(function (data) {
        if (!data || typeof data !== "object" || !Array.isArray(data.plans) || !data.plans.length) return;
        catalog = data;
        syncBanner();
        renderPlans();
        renderCreditPacks();
        renderCalc();
      })
      .catch(function () {
        /* Keep frozen fallback catalog with checkout_enabled: false */
      });
  }

  var loadedPurchaseAccountId = null;

  function loadPurchaseCatalogForSession(session) {
    if (!window.fetch || !session || session.authenticated !== true || !session.active_account_id) return;
    var accountId = session.active_account_id;
    if (loadedPurchaseAccountId === accountId) return;
    loadedPurchaseAccountId = accountId;
    var headers = { Accept: "application/json", "X-Billing-Account": accountId };
    Promise.all([
      fetch("/api/billing/purchase-catalog", { credentials: "same-origin", cache: "no-store", headers: headers })
        .then(function (r) { return r.ok ? r.json() : null; })
        .catch(function () { return null; }),
      fetch("/api/billing/subscriptions", { credentials: "same-origin", cache: "no-store", headers: headers })
        .then(function (r) { return r.ok ? r.json() : null; })
        .catch(function () { return null; })
    ]).then(function (results) {
      var pc = results[0];
      var subs = results[1];
      purchaseCatalog = pc && pc.account_id === accountId && Array.isArray(pc.items) && pc.currency === "CNY" ? pc : null;
      if (!subs || !Array.isArray(subs.items)) {
        purchaseBlocked = true;
      } else {
        var now = Date.now();
        purchaseBlocked = subs.items.some(function (item) {
          var activePaid = item && item.prepaid_through !== null && Date.parse(item.prepaid_through) > now;
          return Boolean(activePaid || (item && item.auto_renew) || (item && item.cancellation_state === "processing"));
        });
      }
      renderPlans();
      renderCreditPacks();
    }).catch(function () {});
  }

  function loadPurchaseCatalog() {
    window.addEventListener("sage:session", function (event) {
      loadPurchaseCatalogForSession(event && event.detail);
    });
    if (window.SageV2Shell && typeof window.SageV2Shell.getSession === "function") {
      var existing = window.SageV2Shell.getSession();
      if (existing) loadPurchaseCatalogForSession(existing);
    }
  }

  function boot() {
    bindEvents();
    initCalc();
    syncBanner();
    renderPlans();
    renderCreditPacks();
    renderCalc();
    loadLiveCatalog();
    loadPurchaseCatalog();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
