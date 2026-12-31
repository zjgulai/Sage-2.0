/* Enterprise v2 — OAuth topology wires, governance console, sizing, and live POST /api/consultations */
(function () {
  "use strict";

  var isEn = document.documentElement.lang === "en";
  var reduceMotion = Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /* ----------------------------------------------------------------
     S1: Precision Hub Bezier Rails
     ---------------------------------------------------------------- */
  var hub = document.getElementById("en-hub");
  var hubSvg = document.getElementById("en-hub-wires");
  var coreRing = document.getElementById("en-vault-ring");

  function drawHubWires() {
    if (!hub || !hubSvg || !coreRing || window.innerWidth < 960) return;
    var hb = hub.getBoundingClientRect();
    var cr = coreRing.getBoundingClientRect();
    if (!hb.width || !hb.height) return;
    hubSvg.setAttribute("viewBox", "0 0 " + hb.width + " " + hb.height);
    var gap = 8;
    var cy = cr.top + cr.height / 2 - hb.top;
    var leftTargetX = cr.left - hb.left - gap;
    var rightStartX = cr.right - hb.left + gap;
    var html = "";

    ["l0", "l1", "l2", "l3"].forEach(function (id, idx) {
      var card = hub.querySelector('[data-node="' + id + '"]');
      if (!card) return;
      var r = card.getBoundingClientRect();
      var x1 = r.right - hb.left + gap;
      var y1 = r.top + r.height / 2 - hb.top;
      var mx = (x1 + leftTargetX) / 2;
      var d = "M " + x1.toFixed(1) + " " + y1.toFixed(1) +
        " C " + mx.toFixed(1) + " " + y1.toFixed(1) + ", " +
        mx.toFixed(1) + " " + cy.toFixed(1) + ", " +
        leftTargetX.toFixed(1) + " " + cy.toFixed(1);
      html += '<path class="en-wire-base" d="' + d + '" /><path class="en-wire-pulse" style="animation-delay:-' + (idx * 0.6).toFixed(1) + 's" d="' + d + '" />';
    });

    ["r0", "r1", "r2", "r3"].forEach(function (id, idx) {
      var card = hub.querySelector('[data-node="' + id + '"]');
      if (!card) return;
      var r = card.getBoundingClientRect();
      var y2 = r.top + r.height / 2 - hb.top;
      var x2 = r.left - hb.left - gap;
      var mx = (rightStartX + x2) / 2;
      var d = "M " + rightStartX.toFixed(1) + " " + cy.toFixed(1) +
        " C " + mx.toFixed(1) + " " + cy.toFixed(1) + ", " +
        mx.toFixed(1) + " " + y2.toFixed(1) + ", " +
        x2.toFixed(1) + " " + y2.toFixed(1);
      html += '<path class="en-wire-base" d="' + d + '" /><path class="en-wire-pulse" style="animation-delay:-' + (idx * 0.7).toFixed(1) + 's" d="' + d + '" />';
    });

    hubSvg.innerHTML = html;
  }

  requestAnimationFrame(drawHubWires);
  setTimeout(drawHubWires, 200);
  window.addEventListener("resize", drawHubWires);

  /* ----------------------------------------------------------------
     S2: Interactive Governance Console
     ---------------------------------------------------------------- */
  var CON_VIEWS = isEn
    ? [
        {
          id: "conn", title: "Connections", tag: "Read-Only API",
          cols: ["System", "Category", "Auth Mode", "Status"],
          rows: [
            ["Amazon Stores & Ads", "Marketplace", "Official OAuth Read-Only (No PII)", "Synced"],
            ["Shopify / Plus", "DTC Store", "Official OAuth Read-Only", "Synced"],
            ["Lingxing / Saihe ERP", "Supply Chain", "Read-Only API", "Synced"],
            ["Kingdee Ledger", "Finance", "Settlement Read-Only", "Ready"]
          ],
          toast: "Amazon & Lingxing ERP OAuth read-only healthy · Zero production writes"
        },
        {
          id: "rules", title: "Rules & KPIs", tag: "Enterprise",
          cols: ["Rule", "Scope", "Version", "Status"],
          rows: [
            ["Settlement Net & Dim-Weight Allocation", "All Market SKUs", "v1.4", "Active"],
            ["EU GPSR & EPR Compliance Rules", "EU Sites", "v2.0", "Active"],
            ["Senior Ops SOP & Return Haircuts", "All Market SKUs", "v1.2", "Active"],
            ["Cross-Channel FX Baseline", "Finance Recon", "v1.1", "Active"]
          ],
          toast: "Loaded enterprise net-margin & EU compliance rule library"
        },
        {
          id: "perm", title: "Access Scopes", tag: "Isolated",
          cols: ["Space / Role", "Visibility", "Write Access", "Status"],
          rows: [
            ["Brand Unit 1", "Own brand stores only", "Approval Required", "Isolated"],
            ["Ads Operator", "Ads & catalog metrics", "Approval Required", "Restricted"],
            ["Finance Controller", "Settlement & cost detail", "Read-only export", "Restricted"],
            ["Executive View", "Rolled-up snapshots", "Approver", "Ready"]
          ],
          toast: "Multi-brand data isolation policy enforced"
        },
        {
          id: "flow", title: "Approvals", tag: "Pre-Write Gate",
          cols: ["Action Type", "Trigger", "Channel", "Status"],
          rows: [
            ["Price Change", "Below floor margin", "Feishu Card", "Held"],
            ["Ad Budget Change", "Above threshold", "WeCom", "Held"],
            ["Compliance Listing", "Unverified fields", "DingTalk", "Blocked"],
            ["Recon Archive", "Month-end close", "Sage App", "Dual Sign-Off"]
          ],
          toast: "Critical actions routed via Feishu / WeCom approval gates"
        }
      ]
    : [
        {
          id: "conn", title: "数据连接", tag: "只读接口",
          cols: ["系统", "类别", "授权模式", "状态"],
          rows: [
            ["Amazon 店铺与广告", "电商平台", "官方 OAuth 只读（零密码/零买家 PII）", "已同步"],
            ["Shopify / Plus", "独立站", "官方 OAuth 只读", "已同步"],
            ["领星 / 赛盒 ERP", "供应链", "只读接口", "已同步"],
            ["金蝶财务账套", "财务", "Settlement 结算只读", "已就绪"]
          ],
          toast: "Amazon 与领星 ERP 官方 OAuth 只读正常 · 零生产写入"
        },
        {
          id: "rules", title: "口径规则", tag: "企业专属",
          cols: ["规则名称", "适用范围", "版本", "状态"],
          rows: [
            ["Settlement 结算实收与头程材积重分摊", "全站点 SKU", "v1.4", "生效中"],
            ["欧盟 GPSR 欧代标签与 EPR 环保合规规则", "欧盟站点", "v2.0", "生效中"],
            ["资深运营 SOP 与退货折损", "全站点 SKU", "v1.2", "生效中"],
            ["跨平台汇损折算基准", "财务对账", "v1.1", "生效中"]
          ],
          toast: "已加载企业专属净利与欧盟合规规则库"
        },
        {
          id: "perm", title: "权限空间", tag: "分权隔离",
          cols: ["空间 / 角色", "数据可见范围", "写入权限", "状态"],
          rows: [
            ["品牌一部空间", "仅本品牌店铺", "需审批放行", "隔离中"],
            ["投放运营角色", "广告与商品读数", "需审批放行", "已限制"],
            ["财务对账角色", "结算与成本明细", "仅只读导出", "已限制"],
            ["管理统筹视图", "汇总经营快照", "审批决策权", "已就绪"]
          ],
          toast: "多品牌数据隔离策略已生效"
        },
        {
          id: "flow", title: "审批流", tag: "写前确认",
          cols: ["事项类型", "触发条件", "流转渠道", "状态"],
          rows: [
            ["商品调价申请", "低于设定底线", "飞书审批卡", "待批拦截"],
            ["广告预算调整", "单次超设定阈值", "企业微信", "待批拦截"],
            ["新品合规上架", "含未核验项", "钉钉审批", "强制阻断"],
            ["历史对账归档", "月度结账确认", "Sage App", "双人确认"]
          ],
          toast: "关键动作已接入飞书 / 企微审批链路"
        }
      ];

  var conNav = document.querySelector(".en-con-nav");
  var conIndicator = conNav ? conNav.querySelector(".en-con-indicator") : null;
  var conBtns = document.querySelectorAll(".en-con-btn[data-view]");
  var conPanel = document.getElementById("en-con-panel");
  var conTitle = document.getElementById("en-con-title");
  var conTag = document.getElementById("en-con-tag");
  var conThead = document.getElementById("en-con-thead");
  var conTbody = document.getElementById("en-con-tbody");
  var conToastTxt = document.getElementById("en-con-toast-txt");
  var conIdx = 0;

  function moveConIndicator(instant) {
    if (!conNav || !conIndicator) return;
    var activeBtn = conBtns[conIdx];
    if (!activeBtn || !activeBtn.offsetWidth || !activeBtn.offsetHeight) return;
    if (instant || reduceMotion) conIndicator.style.transition = "none";
    conIndicator.style.width = activeBtn.offsetWidth + "px";
    conIndicator.style.height = activeBtn.offsetHeight + "px";
    conIndicator.style.transform = "translate3d(" + activeBtn.offsetLeft + "px, " + activeBtn.offsetTop + "px, 0)";
    if (instant || reduceMotion) {
      void conIndicator.offsetHeight;
      conIndicator.style.transition = "";
    }
    conNav.classList.add("has-indicator");
  }

  function renderConsole(idx, animate) {
    conIdx = idx;
    var v = CON_VIEWS[idx];
    if (!v) return;
    conBtns.forEach(function (b, i) {
      var active = i === idx;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
      b.setAttribute("tabindex", active ? "0" : "-1");
    });
    if (conPanel && conBtns[idx]) conPanel.setAttribute("aria-labelledby", conBtns[idx].id);
    if (conTitle) conTitle.textContent = v.title;
    if (conTag) conTag.textContent = v.tag;
    if (conThead) {
      conThead.innerHTML = "<tr>" + v.cols.map(function (c) { return "<th>" + esc(c) + "</th>"; }).join("") + "</tr>";
    }
    if (conTbody) {
      conTbody.innerHTML = v.rows.map(function (row) {
        return "<tr>" + row.map(function (cell, ci) {
          return ci === 3
            ? '<td><span class="en-con-state"><i></i>' + esc(cell) + "</span></td>"
            : "<td>" + esc(cell) + "</td>";
        }).join("") + "</tr>";
      }).join("");
    }
    if (conToastTxt) conToastTxt.textContent = v.toast;
    moveConIndicator(!animate);
  }

  conBtns.forEach(function (btn, idx) {
    btn.addEventListener("click", function () { renderConsole(idx, true); });
    btn.addEventListener("keydown", function (e) {
      var next = -1;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (idx + 1) % conBtns.length;
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (idx - 1 + conBtns.length) % conBtns.length;
      if (next !== -1) {
        e.preventDefault();
        renderConsole(next, true);
        conBtns[next].focus();
      }
    });
  });

  renderConsole(0, false);
  requestAnimationFrame(function () { moveConIndicator(true); });
  window.addEventListener("resize", function () { moveConIndicator(true); });

  /* ----------------------------------------------------------------
     S3: Four-Week Implementation Phases
     ---------------------------------------------------------------- */
  var PHASES = isEn
    ? {
        deliverableLbl: "Verifiable Deliverable",
        items: [
          { badge: "Phase 01", week: "Week 1", title: "Masked Historical Backtest", desc: "Run a 30-day masked P&L backtest in an isolated sandbox to verify accuracy.", deliverable: "30-day backtest & variance report" },
          { badge: "Phase 02", week: "Week 2", title: "Integrations & KPI Charter", desc: "Connect read-only ERP/store APIs and lock margin and compliance rules.", deliverable: "Unified KPI dictionary & rule library" },
          { badge: "Phase 03", week: "Week 3", title: "Workflows & Approvals", desc: "Roll out top workflows wired into Feishu, WeCom, or DingTalk approvals.", deliverable: "Custom workflow pack & approval flow" },
          { badge: "Phase 04", week: "Week 4", title: "Role Training & Pilot Sign-Off", desc: "Train ops, ads, supply, and finance teams through a 14-day reconciled pilot.", deliverable: "Role playbooks & pilot acceptance sheet" }
        ]
      }
    : {
        deliverableLbl: "可验收交付物",
        items: [
          { badge: "阶段 01", week: "第 1 周", title: "历史脱敏数据实测", desc: "取主力类目近 30 天脱敏账单，在隔离区跑通回测核验准确度。", deliverable: "30 天历史数据回测与损益对比报告" },
          { badge: "阶段 02", week: "第 2 周", title: "系统打通与口径建档", desc: "工程师协助接入在用 ERP 与店铺只读接口，固化利润与合规规则。", deliverable: "企业统一经营数据字典与净利规则库" },
          { badge: "阶段 03", week: "第 3 周", title: "核心流程与审批接入", desc: "围绕高频痛点跑通流程，并将确认卡接入飞书、企微或钉钉审批。", deliverable: "定制业务流程包与审批联动链路" },
          { badge: "阶段 04", week: "第 4 周", title: "分岗带教与试运行验收", desc: "面向运营、投放、供应链与财务分岗带教，14 天试运行对账移交。", deliverable: "分岗位上手指南与试运行验收单" }
        ]
      };

  var phasesEl = document.getElementById("en-phases");
  var phaseIdx = 0;

  function renderPhases() {
    if (!phasesEl) return;
    phasesEl.innerHTML = PHASES.items.map(function (p, i) {
      return '<button type="button" class="en-phase" role="tab" aria-selected="' + String(i === phaseIdx) + '" data-phase="' + i + '">' +
        '<div>' +
          '<div class="en-ph-top"><span class="en-ph-badge">' + esc(p.badge) + '</span><span class="en-ph-week">' + esc(p.week) + "</span></div>" +
          '<h3 class="en-ph-title">' + esc(p.title) + "</h3>" +
          '<p class="en-ph-desc">' + esc(p.desc) + "</p>" +
        "</div>" +
        '<div class="en-deliverable"><b>' + esc(PHASES.deliverableLbl) + "</b>" + esc(p.deliverable) + "</div>" +
      "</button>";
    }).join("");
    phasesEl.querySelectorAll("[data-phase]").forEach(function (btn) {
      var pick = function () {
        phaseIdx = Number(btn.getAttribute("data-phase"));
        phasesEl.querySelectorAll(".en-phase").forEach(function (b, i) {
          b.setAttribute("aria-selected", String(i === phaseIdx));
        });
      };
      btn.addEventListener("click", pick);
      btn.addEventListener("mouseenter", pick);
    });
  }
  renderPhases();

  /* ----------------------------------------------------------------
     S6: Sizing Workbench + Live POST /api/consultations (No local mock)
     ---------------------------------------------------------------- */
  var COPY = isEn
    ? {
        seats: { s10: "10–25 seats", s26: "26–80 seats", s80: "80+ seats" },
        stores: { st5: "5–15 stores", st16: "16–50 stores", st50: "50+ stores" },
        modes: {
          "标准产品启用": { title: "Standard Product Rollout", cadence: "1–2 weeks setup" },
          "企业专项试点": { title: "Enterprise Pilot", cadence: "4-week rollout" },
          "私有化部署评估": { title: "Private Deployment Assessment", cadence: "Custom intranet schedule" }
        },
        copyBtn: "Copy Config Link",
        copyDone: "Copied ✓",
        fromRoi: "Pre-filled from ROI Calculator",
        submitting: "Submitting…",
        submitIdle: "Submit Consultation",
        doneDesc: function (company, modeTitle) {
          return 'Confirmed booking for "' + company + '" (' + modeTitle + "). Our enterprise engineering team will reach out within 1 business day.";
        },
        errSession: "Could not initialize a secure session. Please refresh the page and try again.",
        errCsrf: "Security token unavailable. Please refresh the page and try again.",
        err400: "Please check your company, international phone number, email, and requirements.",
        err403: "Session validation failed. Please refresh the page and submit again.",
        err409: "Request key conflicted. Please submit again.",
        err429: "Too many submissions. Please wait a moment and try again.",
        errServer: "Submission could not be confirmed right now. Please retry with the same details.",
        errNetwork: "Network error while submitting. Please check your connection and try again."
      }
    : {
        seats: { s10: "10–25 席", s26: "26–80 席", s80: "80 席以上" },
        stores: { st5: "5–15 店", st16: "16–50 店", st50: "50 店以上" },
        modes: {
          "标准产品启用": { title: "标准产品启用", cadence: "1–2 周标准建区" },
          "企业专项试点": { title: "企业专项试点", cadence: "4 周四阶段联调" },
          "私有化部署评估": { title: "私有化部署评估", cadence: "按内网环境排期" }
        },
        copyBtn: "复制配置链接",
        copyDone: "已复制 ✓",
        fromRoi: "已从 ROI 测算器带入规模口径",
        submitting: "正在提交…",
        submitIdle: "提交预约申请",
        doneDesc: function (company, modeTitle) {
          return "已登记「" + company + "」（" + modeTitle + "），企业工程师将在 1 个工作日内与你联系。";
        },
        errSession: "会话初始化失败，请刷新页面后重试。",
        errCsrf: "会话校验凭据不可用，请刷新页面后重试。",
        err400: "请检查公司名称、国际格式手机号、邮箱及需求说明后重试。",
        err403: "会话校验失败，请刷新页面后重试。",
        err409: "预约请求状态冲突，请重新提交。",
        err429: "提交较频繁，请稍后重试。",
        errServer: "提交未能确认，请重试；相同内容不会重复创建申请。",
        errNetwork: "网络异常，提交未能确认，请检查网络后重试。"
      };

  var sizingEl = document.getElementById("en-sizing");
  var szRecTitle = document.getElementById("en-sz-rec-title");
  var szCadence = document.getElementById("en-sz-cadence");
  var szCopyBtn = document.getElementById("en-sz-copy-link");
  var szFromRoi = document.getElementById("en-sz-from-roi");
  var szFromRoiText = document.getElementById("en-sz-from-roi-text");
  var szFromRoiClose = document.getElementById("en-sz-from-roi-close");
  var form = document.getElementById("ent-form");
  var doneEl = document.getElementById("ent-done");
  var doneDescEl = document.getElementById("ent-done-desc");
  var receiptIdEl = document.getElementById("ent-receipt-id");
  var submitBtn = document.getElementById("ent-submit-btn");
  var submitAlert = document.getElementById("ent-submit-error");
  var resetBtn = document.getElementById("ent-reset");

  var STACK_TO_TOK = { "Amazon": "amz", "Shopify": "shp", "领星 / 赛盒": "lx", "金蝶 / 自研库": "kd", "飞书 / 企微 / 钉钉": "im" };
  var TOK_TO_STACK = { amz: "Amazon", shp: "Shopify", lx: "领星 / 赛盒", kd: "金蝶 / 自研库", im: "飞书 / 企微 / 钉钉" };

  function setMode(val) {
    if (!form) return;
    var r = form.querySelector('input[name="mode"][value="' + val + '"]');
    if (r) r.checked = true;
  }

  function getSizingState() {
    var seatsEl = sizingEl ? sizingEl.querySelector('input[name="sz-seats"]:checked') : null;
    var storesEl = sizingEl ? sizingEl.querySelector('input[name="sz-stores"]:checked') : null;
    var stacks = sizingEl ? Array.prototype.map.call(sizingEl.querySelectorAll('input[name="sz-stack"]:checked'), function (el) { return el.value; }) : [];
    var secs = sizingEl ? Array.prototype.map.call(sizingEl.querySelectorAll('input[name="sz-sec"]:checked'), function (el) { return el.value; }) : [];
    var seats = seatsEl ? seatsEl.value : "s10";
    var stores = storesEl ? storesEl.value : "st5";
    var has = function (arr, v) { return arr.indexOf(v) !== -1; };
    var mode;
    if (has(secs, "vpc") || seats === "s80") {
      mode = "私有化部署评估";
    } else if (has(stacks, "金蝶 / 自研库") || stores === "st50" || seats === "s26" || stacks.length >= 2) {
      mode = "企业专项试点";
    } else {
      mode = "标准产品启用";
    }
    return { seats: seats, stores: stores, stacks: stacks, secs: secs, mode: mode };
  }

  function renderSizing(syncForm) {
    var st = getSizingState();
    var info = COPY.modes[st.mode] || COPY.modes["企业专项试点"];
    if (szRecTitle) szRecTitle.textContent = info.title;
    if (szCadence) szCadence.textContent = info.cadence;
    if (syncForm) setMode(st.mode);
  }

  function hydrateFromUrl() {
    var q = new URLSearchParams(location.search);
    if (sizingEl) {
      var sp = q.get("sz_seats");
      if (sp) {
        var sr = sizingEl.querySelector('input[name="sz-seats"][value="' + sp + '"]');
        if (sr) sr.checked = true;
      }
      var stp = q.get("sz_stores");
      if (stp) {
        var tr = sizingEl.querySelector('input[name="sz-stores"][value="' + stp + '"]');
        if (tr) tr.checked = true;
      }
      if (q.has("sz_stack")) {
        var wanted = {};
        (q.get("sz_stack") || "").split(",").forEach(function (tok) {
          var v = TOK_TO_STACK[tok.trim().toLowerCase()];
          if (v) wanted[v] = 1;
        });
        sizingEl.querySelectorAll('input[name="sz-stack"]').forEach(function (cb) { cb.checked = Boolean(wanted[cb.value]); });
      }
      if (q.has("sz_sec")) {
        var wsec = {};
        (q.get("sz_sec") || "").split(",").forEach(function (tok) { wsec[tok.trim().toLowerCase()] = 1; });
        sizingEl.querySelectorAll('input[name="sz-sec"]').forEach(function (cb) { cb.checked = Boolean(wsec[cb.value]); });
      }
    }
    if (q.get("from") === "roi" && szFromRoi && szFromRoiText) {
      var gmv = parseFloat(q.get("gmv") || "");
      var text = COPY.fromRoi;
      if (isFinite(gmv) && gmv > 0) {
        text += isEn ? " · Est. Monthly GMV ¥" + gmv.toFixed(1) + "0k" : " · 预估月 GMV ¥" + gmv.toFixed(1) + " 万";
      }
      szFromRoiText.textContent = text;
      szFromRoi.hidden = false;
    }
    var pathParam = q.get("path");
    var hash = location.hash;
    if (pathParam === "private" || hash === "#private") setMode("私有化部署评估");
    else if (pathParam === "product" || hash === "#standard") setMode("标准产品启用");
    else if (pathParam === "fde" || hash === "#pilot") setMode("企业专项试点");
  }

  hydrateFromUrl();
  renderSizing(false);
  if (sizingEl) {
    sizingEl.addEventListener("change", function () { renderSizing(true); });
  }
  if (szFromRoiClose && szFromRoi) {
    szFromRoiClose.addEventListener("click", function () { szFromRoi.hidden = true; });
  }
  if (szCopyBtn) {
    szCopyBtn.addEventListener("click", function () {
      var st = getSizingState();
      var q = new URLSearchParams();
      q.set("sz_seats", st.seats);
      q.set("sz_stores", st.stores);
      q.set("sz_stack", st.stacks.map(function (v) { return STACK_TO_TOK[v]; }).filter(Boolean).join(","));
      q.set("sz_sec", st.secs.join(","));
      var url = location.origin + location.pathname + "?" + q.toString() + "#pilot";
      var done = function () {
        szCopyBtn.textContent = COPY.copyDone;
        szCopyBtn.classList.add("is-copied");
        setTimeout(function () {
          szCopyBtn.textContent = COPY.copyBtn;
          szCopyBtn.classList.remove("is-copied");
        }, 2000);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done, done);
      } else {
        done();
      }
    });
  }

  document.querySelectorAll("[data-pick-track]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      setMode(btn.getAttribute("data-pick-track"));
      var target = document.getElementById("pilot") || document.getElementById("contact");
      if (target) target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
      setTimeout(function () {
        var c = document.getElementById("ent-company");
        if (c) c.focus({ preventScroll: true });
      }, 300);
    });
  });

  /* Phone E.164 normalization & consultation submission helper (uses SageV2Shell with identical fallback) */
  function normalizePhoneFallback(raw) {
    var cleaned = String(raw || "").trim().replace(/[\s()\u3000-]+/g, "");
    if (!cleaned) return null;
    var candidate = cleaned;
    if (/^1[3-9]\d{9}$/.test(cleaned)) candidate = "+86" + cleaned;
    else if (/^861[3-9]\d{9}$/.test(cleaned)) candidate = "+" + cleaned;
    return /^\+[1-9][0-9]{7,14}$/.test(candidate) ? candidate : null;
  }

  function normalizePhone(raw) {
    if (window.SageV2Shell && typeof window.SageV2Shell.normalizePhoneToE164 === "function") {
      return window.SageV2Shell.normalizePhoneToE164(raw);
    }
    return normalizePhoneFallback(raw);
  }

  function createIdempotencyKey() {
    var ts = Date.now();
    var hex = "";
    if (window.crypto && typeof window.crypto.getRandomValues === "function") {
      var bytes = new Uint8Array(8);
      window.crypto.getRandomValues(bytes);
      for (var i = 0; i < bytes.length; i += 1) {
        hex += bytes[i].toString(16).padStart(2, "0");
      }
    } else {
      for (var j = 0; j < 16; j += 1) {
        hex += Math.floor(Math.random() * 16).toString(16);
      }
    }
    return "consult_" + ts + "_" + hex;
  }

  var lastSerialized = null;
  var activeIdempotencyKey = null;

  function submitViaFallback(payloadObj) {
    var serialized = JSON.stringify(payloadObj);
    if (lastSerialized !== serialized || !activeIdempotencyKey) {
      lastSerialized = serialized;
      activeIdempotencyKey = createIdempotencyKey();
    }
    var idemKey = activeIdempotencyKey;

    return fetch("/api/auth/session", {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" }
    }).then(function (sessRes) {
      if (!sessRes.ok) {
        return Promise.reject({ ok: false, status: sessRes.status, message: COPY.errSession });
      }
      return sessRes.json().catch(function () { return null; });
    }).then(function (sessData) {
      var csrf = sessData && typeof sessData.csrf_token === "string" ? sessData.csrf_token.trim() : "";
      if (!csrf) {
        return Promise.reject({ ok: false, status: 403, message: COPY.errCsrf });
      }
      return fetch("/api/consultations", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrf,
          "Idempotency-Key": idemKey
        },
        body: serialized
      });
    }).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        var rid = res.status === 201 && data && typeof data.receipt_id === "string" ? data.receipt_id.trim() : "";
        if (rid) {
          lastSerialized = null;
          activeIdempotencyKey = null;
          return { ok: true, status: 201, receipt_id: rid, message: (data && data.message) || "" };
        }
        if (res.status === 409) {
          lastSerialized = null;
          activeIdempotencyKey = null;
        }
        var serverMsg = data && data.error && typeof data.error.message === "string" ? data.error.message.trim() : "";
        var fallbackMsg = res.status === 400 ? COPY.err400
          : res.status === 403 ? COPY.err403
          : res.status === 409 ? COPY.err409
          : res.status === 429 ? COPY.err429
          : COPY.errServer;
        return Promise.reject({ ok: false, status: res.status, message: serverMsg || fallbackMsg });
      });
    }, function (err) {
      if (err && typeof err === "object" && "ok" in err) return Promise.reject(err);
      return Promise.reject({ ok: false, status: 0, message: COPY.errNetwork });
    });
  }

  function dispatchConsultation(payloadObj) {
    if (window.SageV2Shell && typeof window.SageV2Shell.submitConsultation === "function") {
      return window.SageV2Shell.submitConsultation(payloadObj);
    }
    return submitViaFallback(payloadObj);
  }

  var isSubmitting = false;

  if (form) {
    if (isEn) {
      var cp = document.getElementById("ent-company");
      var pp = document.getElementById("ent-phone");
      var qp = document.getElementById("ent-question");
      if (cp) cp.placeholder = "Company or brand name";
      if (pp) pp.placeholder = "11-digit CN mobile or E.164 (e.g. +8613800138000)";
      if (qp) qp.placeholder = "Describe target stores, ERP/finance systems, or approval workflows (sizing synced automatically)";
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (isSubmitting) return;

      var compEl = document.getElementById("ent-company");
      var phoneEl = document.getElementById("ent-phone");
      var emailEl = document.getElementById("ent-email");
      var sceneEl = document.getElementById("ent-scene");
      var questionEl = document.getElementById("ent-question");
      var modeRadio = form.querySelector('input[name="mode"]:checked');

      var company = compEl ? compEl.value.trim() : "";
      var rawPhone = phoneEl ? phoneEl.value.trim() : "";
      var email = emailEl ? emailEl.value.trim() : "";
      var scene = sceneEl ? sceneEl.value.trim() : "";
      var userNeed = questionEl ? questionEl.value.trim() : "";
      var mode = modeRadio ? modeRadio.value : "企业专项试点";

      var e164Phone = normalizePhone(rawPhone);
      var okCompany = company.length >= 2 && company.length <= 160;
      var okPhone = Boolean(e164Phone);
      var okEmail = !email || (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) && email.length <= 254);

      var errComp = document.getElementById("err-company");
      var errPhone = document.getElementById("err-phone");
      var errEmail = document.getElementById("err-email");
      if (errComp) errComp.hidden = okCompany;
      if (errPhone) errPhone.hidden = okPhone;
      if (errEmail) errEmail.hidden = okEmail;
      if (compEl) compEl.toggleAttribute("aria-invalid", !okCompany);
      if (phoneEl) phoneEl.toggleAttribute("aria-invalid", !okPhone);
      if (emailEl) emailEl.toggleAttribute("aria-invalid", !okEmail);
      if (submitAlert) {
        submitAlert.hidden = true;
        submitAlert.textContent = "";
      }

      if (!okCompany || !okPhone || !okEmail) {
        if (!okCompany && compEl) compEl.focus();
        else if (!okPhone && phoneEl) phoneEl.focus();
        else if (emailEl) emailEl.focus();
        return;
      }

      var st = getSizingState();
      var sizingSummary = [
        COPY.seats[st.seats] || st.seats,
        COPY.stores[st.stores] || st.stores
      ].concat(st.stacks.length ? [st.stacks.join(", ")] : []).join(" · ");
      var modeTitle = (COPY.modes[mode] && COPY.modes[mode].title) || mode;
      var headerTag = "[" + modeTitle + " | " + sizingSummary + (scene ? " | " + scene : "") + "]";
      var fullQuestion = (userNeed ? headerTag + " " + userNeed : headerTag).slice(0, 2000);

      var payloadObj = {
        company: company,
        phone: e164Phone,
        email: email,
        question: fullQuestion
      };

      isSubmitting = true;
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = COPY.submitting;
      }

      dispatchConsultation(payloadObj).then(function (res) {
        var rid = res && res.ok && res.status === 201 && typeof res.receipt_id === "string"
          ? res.receipt_id.trim()
          : "";
        if (!rid) {
          throw { ok: false, status: (res && res.status) || 500, message: (res && res.message) || COPY.errServer };
        }
        if (doneEl) {
          doneEl.setAttribute("data-receipt-id", rid);
          doneEl.hidden = false;
        }
        if (receiptIdEl) {
          receiptIdEl.setAttribute("data-receipt-id", rid);
          receiptIdEl.textContent = rid;
        }
        if (doneDescEl) {
          doneDescEl.textContent = COPY.doneDesc(company, modeTitle);
        }
        form.hidden = true;
      }).catch(function (err) {
        var msg = (err && typeof err.message === "string" && err.message.trim())
          ? err.message.trim()
          : COPY.errServer;
        if (submitAlert) {
          submitAlert.textContent = msg;
          submitAlert.hidden = false;
        }
      }).finally(function () {
        isSubmitting = false;
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = COPY.submitIdle;
        }
      });
    });
  }

  if (resetBtn && form && doneEl) {
    resetBtn.addEventListener("click", function () {
      form.reset();
      ["err-company", "err-phone", "err-email"].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.hidden = true;
      });
      ["ent-company", "ent-phone", "ent-email"].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.removeAttribute("aria-invalid");
      });
      if (submitAlert) {
        submitAlert.hidden = true;
        submitAlert.textContent = "";
      }
      doneEl.setAttribute("data-receipt-id", "");
      if (receiptIdEl) {
        receiptIdEl.setAttribute("data-receipt-id", "");
        receiptIdEl.textContent = "";
      }
      doneEl.hidden = true;
      form.hidden = false;
      renderSizing(false);
    });
  }
})();
