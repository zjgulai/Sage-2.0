/* AI Team v2 — 100% window.SAGE_CATALOG driven 53-seat directory + orchestration wires */
(function () {
  "use strict";

  var isEn = document.documentElement.lang === "en";
  var CLEARANCE = 7;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function normalizeAvatar(raw) {
    var m = String(raw || "").match(/([A-Za-z0-9_-]+\.webp)/i);
    return m ? "/assets/people/" + m[1] : "/assets/people/AGT-001.webp";
  }

  var COPY = isEn
    ? {
        allLabel: "All 53 Seats",
        allSummary: "3 executive management seats and 50 specialist seats across 8 domains (102-seat expansion blueprint)",
        mgmtLabel: "Executive Management",
        mgmtSummary: "Business direction, growth strategy, and cross-org governance boundaries",
        seatUnit: function (n) { return n + (n === 1 ? " seat" : " seats"); },
        searchMatchTitle: function (q) { return 'Search: "' + q + '"'; },
        searchMatchSummary: function (n, total) { return "Showing " + n + " of " + total + " open expert seats"; },
        deliverableLabel: "Key Output",
        reviewBadge: "Independent Review",
        mgmtBadge: "Management",
        planeLabel: "Plane",
        domainLabel: "Domain",
        scenesLabel: "Participating Scenarios",
        allScenesFallback: "Cross-scenario governance & resource orchestration",
        emptyText: "No matching seats found. Try a name, role, deliverable, or domain.",
        resetFilter: "Clear filters",
        closeDetail: "Close details",
        searchPlaceholder: "Search 53 seats by name, role, deliverable, or domain…",
        approveOn: "✓ Atomically Written Back",
        approveOff: "Approve & Atomic Write-Back",
        gateStateOn: "Approved",
        gateStateOff: "Awaiting You",
        lockOn: "Source updated · Version history logged",
        lockOff: "Zero source edits before confirmation",
        statusOn: "Atomically Written Back",
        statusOff: "Draft Diff Awaiting Approval",
        step3On: "Diff Approved",
        step3Off: "Awaiting Diff Approval",
        step4On: "Written & Synced to KB",
        step4Off: "Write-Back & KB Sync",
        orchIdle: "Hover or focus any node to inspect Role Scope → Evidence → Cross-Review lineage.",
        arcLabel: "Contract-Compatible Fallback"
      }
    : {
        allLabel: "全部 53 席",
        allSummary: "3 席管理统筹与 8 大专业域 50 席专业岗位完整目录（隶属 102 席扩编蓝图）",
        mgmtLabel: "管理统筹",
        mgmtSummary: "统筹经营方向、增长策略与组织治理边界",
        seatUnit: function (n) { return n + " 席"; },
        searchMatchTitle: function (q) { return "检索结果：「" + q + "」"; },
        searchMatchSummary: function (n, total) { return "共匹配 " + n + " / " + total + " 席岗位专家"; },
        deliverableLabel: "标准交付",
        reviewBadge: "独立复核",
        mgmtBadge: "管理统筹",
        planeLabel: "职责平面",
        domainLabel: "所属专业域",
        scenesLabel: "参与经营场景",
        allScenesFallback: "跨场景经营目标与组织治理统筹",
        emptyText: "未找到匹配的岗位专家，试试姓名、职责、标准交付或专业域关键词。",
        resetFilter: "清空筛选",
        closeDetail: "关闭详情",
        searchPlaceholder: "搜索姓名、岗位职责、标准交付或专业域…",
        approveOn: "✓ 已原子回写源文件",
        approveOff: "确认并原子回写源文件",
        gateStateOn: "已确认回写",
        gateStateOff: "待你确认",
        lockOn: "源文件已更新 · 变更版本已留痕",
        lockOff: "确认前零源文件改动",
        statusOn: "已原子回写源文件",
        statusOff: "待确认文件修改稿",
        step3On: "修改稿已确认",
        step3Off: "等待修改稿确认",
        step4On: "已回写与沉淀",
        step4Off: "回写与沉淀知识中心",
        orchIdle: "悬停任意专家或审查节点，查看「职责分工 → 交付依据 → 复核把关」链路",
        arcLabel: "同契约替代路径"
      };

  var MGMT_SEATS = isEn
    ? [
        {
          id: "mgmt-ceo",
          name: "Tianshi",
          role: "Chief Executive Officer / CEO",
          plane: "Executive Management",
          output: "Business direction & global resource decisions",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CEO.webp",
          isMgmt: true,
          isReview: false
        },
        {
          id: "mgmt-cgo",
          name: "Dili",
          role: "Chief Growth Officer / CGO",
          plane: "Executive Management",
          output: "Market sizing & growth strategy",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CGO.webp",
          isMgmt: true,
          isReview: false
        },
        {
          id: "mgmt-cgov",
          name: "Renhe",
          role: "Chief Governance Officer / CGOV",
          plane: "Executive Management",
          output: "Org coordination & accountability boundaries",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CGOV.webp",
          isMgmt: true,
          isReview: true
        }
      ]
    : [
        {
          id: "mgmt-ceo",
          name: "天时",
          role: "首席执行官 / CEO",
          plane: "管理统筹",
          output: "经营目标与全局资源决策",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CEO.webp",
          isMgmt: true,
          isReview: false
        },
        {
          id: "mgmt-cgo",
          name: "地利",
          role: "首席增长官 / CGO",
          plane: "管理统筹",
          output: "市场判断与增长策略规划",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CGO.webp",
          isMgmt: true,
          isReview: false
        },
        {
          id: "mgmt-cgov",
          name: "人和",
          role: "首席治理官 / CGOV",
          plane: "管理统筹",
          output: "组织协同与责任边界治理",
          domain: COPY.mgmtLabel,
          avatar: "/assets/people/MGMT-CGOV.webp",
          isMgmt: true,
          isReview: true
        }
      ];

  var DOMAIN_SUMMARIES = {
    "经营与组织": "负责目标拆解、场景编排、经营分析与内控审计",
    "产品与创新": "覆盖 VOC 洞察、竞品反证、新品立项与研发验证",
    "供应与履约": "打通采购比价、需求补货、库存周期与跨境物流",
    "渠道经营": "精耕 Amazon、独立站、多平台拓展、定价与账号健康",
    "品牌与增长": "驱动品牌定位、内容素材、效果广告、达人与留存复购",
    "服务与体验": "覆盖售前指导、售后补救、质量根因反馈与会员社区",
    "财务与合规": "守护结算对账、资金预算、税务实体、知产与产品合规",
    "数据与 AI 运行": "保障指标口径统一、数据质量、系统集成与权限安全",
    "Business and organization": "Goal orchestration, workflow design, business analysis, and internal audit",
    "Product and innovation": "VOC research, competitive analysis, product definition, and R&D validation",
    "Supply and fulfillment": "Sourcing, demand planning, inventory lifecycle, and cross-border logistics",
    "Channel operations": "Amazon, DTC stores, new-market expansion, pricing, and account health",
    "Brand and growth": "Brand positioning, content, paid media, creators, and retention",
    "Service and experience": "Pre-sales, after-sales remediation, quality feedback, and community",
    "Finance and compliance": "GMV reconciliation, treasury, cross-border tax, IP, and compliance",
    "Data and AI operations": "Master data definitions, data quality, integrations, and security"
  };

  /* ----------------------------------------------------------------
     SVG Fiber-Optic Wires & Hover Lineage Highlight
     ---------------------------------------------------------------- */
  function buildWireMarkup(cb, nodes, edges) {
    var html = "";
    edges.forEach(function (edge, idx) {
      var from = edge[0], to = edge[1], kind = edge[2] || "h";
      var a = nodes[from], b = nodes[to];
      if (!a || !b) return;
      var d = "", x1, y1, x2, y2;
      if (kind === "arc-bottom") {
        x1 = a.left + a.width / 2 - cb.left;
        y1 = a.bottom - cb.top + CLEARANCE;
        x2 = b.left + b.width / 2 - cb.left;
        y2 = b.bottom - cb.top + CLEARANCE;
        var dropY = Math.max(y1, y2) + 20;
        d = "M " + x1.toFixed(1) + " " + y1.toFixed(1) +
          " C " + x1.toFixed(1) + " " + dropY.toFixed(1) + ", " +
          x2.toFixed(1) + " " + dropY.toFixed(1) + ", " +
          x2.toFixed(1) + " " + y2.toFixed(1);
        html += '<text class="tm-fg-svg-label" x="' + ((x1 + x2) / 2).toFixed(1) + '" y="' + (dropY + 12).toFixed(1) + '" text-anchor="middle">' + esc(edge[3] || "") + "</text>";
      } else if (kind === "v") {
        x1 = a.left + a.width / 2 - cb.left;
        y1 = a.bottom - cb.top + CLEARANCE;
        x2 = b.left + b.width / 2 - cb.left;
        y2 = b.top - cb.top - CLEARANCE;
        var my = (y1 + y2) / 2;
        d = "M " + x1.toFixed(1) + " " + y1.toFixed(1) +
          " C " + x1.toFixed(1) + " " + my.toFixed(1) + ", " +
          x2.toFixed(1) + " " + my.toFixed(1) + ", " +
          x2.toFixed(1) + " " + y2.toFixed(1);
      } else {
        x1 = a.right - cb.left + CLEARANCE;
        y1 = a.top + a.height / 2 - cb.top;
        x2 = b.left - cb.left - CLEARANCE;
        y2 = b.top + b.height / 2 - cb.top;
        if (x2 <= x1 + 4) return;
        var mx = (x1 + x2) / 2;
        d = "M " + x1.toFixed(1) + " " + y1.toFixed(1) +
          " C " + mx.toFixed(1) + " " + y1.toFixed(1) + ", " +
          mx.toFixed(1) + " " + y2.toFixed(1) + ", " +
          x2.toFixed(1) + " " + y2.toFixed(1);
      }
      var dashed = kind === "arc-bottom" ? " is-dashed" : "";
      var delayCls = " is-d" + ((idx % 3) + 1);
      html += '<path class="tm-wire-base' + dashed + '" data-from="' + from + '" data-to="' + to + '" d="' + d + '" />';
      html += '<path class="tm-wire-pulse is-on' + delayCls + '" data-from="' + from + '" data-to="' + to + '" d="' + d + '" />';
      html += '<circle class="tm-wire-dot" data-from="' + from + '" data-to="' + to + '" cx="' + x1.toFixed(1) + '" cy="' + y1.toFixed(1) + '" r="2.4" />';
      html += '<circle class="tm-wire-dot is-end" data-from="' + from + '" data-to="' + to + '" cx="' + x2.toFixed(1) + '" cy="' + y2.toFixed(1) + '" r="2.4" />';
    });
    return html;
  }

  function bindLineageHover(container, svg, selector, attr, edges, onHit, onClear) {
    if (!container || !svg) return;
    var nodes = container.querySelectorAll(selector);
    function clear() {
      nodes.forEach(function (n) { n.classList.remove("is-hi", "is-dim"); });
      svg.querySelectorAll("[data-from]").forEach(function (el) { el.classList.remove("is-hi", "is-dim"); });
      if (onClear) onClear();
    }
    function activate(node) {
      var id = node.getAttribute(attr);
      if (!id) return;
      var related = new Set([id]);
      edges.forEach(function (e) {
        if (e[0] === id || e[1] === id) { related.add(e[0]); related.add(e[1]); }
      });
      nodes.forEach(function (n) {
        var nid = n.getAttribute(attr);
        n.classList.toggle("is-hi", nid === id);
        n.classList.toggle("is-dim", !related.has(nid));
      });
      svg.querySelectorAll("[data-from]").forEach(function (el) {
        var hit = el.getAttribute("data-from") === id || el.getAttribute("data-to") === id;
        el.classList.toggle("is-hi", hit);
        el.classList.toggle("is-dim", !hit);
      });
      if (onHit) onHit(id);
    }
    nodes.forEach(function (node) {
      node.addEventListener("pointerenter", function () { activate(node); });
      node.addEventListener("pointerleave", clear);
      node.addEventListener("focus", function () { activate(node); });
      node.addEventListener("blur", clear);
    });
  }

  /* ----------------------------------------------------------------
     S1 Orchestration Diff Gate Toggle & Wires
     ---------------------------------------------------------------- */
  var canvas = document.getElementById("tm-canvas");
  var wiresSvg = document.getElementById("tm-wires");
  var statusPill = document.getElementById("tm-status-pill");
  var statusTxt = document.getElementById("tm-status-txt");
  var gateEl = document.getElementById("tm-gate");
  var gateStateEl = document.getElementById("tm-gate-state");
  var gateBtn = document.getElementById("tm-gate-approve");
  var gateLockTxt = document.getElementById("tm-gate-lock-txt");
  var rStep3 = document.querySelector('#tm-report [data-rstep="3"]');
  var rStep4 = document.querySelector('#tm-report [data-rstep="4"]');
  var rStep3Txt = document.getElementById("tm-rstep3-txt");
  var rStep3Mark = document.getElementById("tm-rstep3-mark");
  var rStep4Txt = document.getElementById("tm-rstep4-txt");
  var rStep4Mark = document.getElementById("tm-rstep4-mark");
  var orchTraceEl = document.getElementById("tm-orch-trace");
  var orchTraceTxt = document.getElementById("tm-orch-trace-txt");

  var heroEdges = [
    ["lead", "c1", "h"], ["lead", "c2", "h"], ["lead", "c3", "h"],
    ["c1", "r1", "h"], ["c2", "r1", "h"], ["c2", "r2", "h"], ["c3", "r1", "h"],
    ["r1", "gate", "h"], ["r2", "gate", "h"]
  ];

  var ORCH_TRACE = isEn
    ? {
        lead: ["Amazon Operations", "Scopes goal & 18% net margin floor → dispatches 3 parallel seats"],
        c1: ["Procurement & Contracts", "Models tiered supplier quotes & dim-weight freight → sends to finance review"],
        c2: ["Pricing & Promos", "Calculates 19.4% net margin & break-even ROAS → sends to finance & compliance"],
        c3: ["Demand & Restock", "Verifies 35-day safety stock & carton specs → sends to finance review"],
        r1: ["GMV Reconciliation", "Independently verifies fee, return, and storage rules → clears to diff gate"],
        r2: ["Compliance & Privacy", "Independently checks listing claims & banned terms → clears to diff gate"],
        gate: ["Draft Diff Review Card", "Zero source edits until you approve → atomic .xlsx write-back with audit trail"]
      }
    : {
        lead: ["Amazon 业务经营", "拆解经营目标与 18% 净利基线 → 并行派发采购、定价、补货三岗"],
        c1: ["采购与合同履约", "核算 1688 阶梯价与头程材积重 → 提交财务口径独立复核"],
        c2: ["定价促销管理", "实测毛利与保本 ROAS 19.4% → 同步提交财务与合规交叉复核"],
        c3: ["需求预测与补货计划", "核对 35 天安全库存与装箱表 → 提交财务交叉复核"],
        r1: ["GMV 结算与对账", "独立核验费率、退货与仓储口径 → 放行至文件修改稿审查卡"],
        r2: ["产品合规与隐私", "独立排查 Listing 合规与禁词风险 → 放行至文件修改稿审查卡"],
        gate: ["文件修改稿审查卡", "确认前零源文件改动 → 点击确认后原子回写 .xlsx 并留痕"]
      };

  var approved = false;
  function setApproved(next) {
    approved = Boolean(next);
    if (gateEl) {
      gateEl.classList.toggle("is-await", !approved);
      gateEl.classList.toggle("is-approved", approved);
    }
    if (gateStateEl) gateStateEl.textContent = approved ? COPY.gateStateOn : COPY.gateStateOff;
    if (gateBtn) gateBtn.textContent = approved ? COPY.approveOn : COPY.approveOff;
    if (gateLockTxt) gateLockTxt.textContent = approved ? COPY.lockOn : COPY.lockOff;
    if (statusPill) statusPill.classList.toggle("is-done", approved);
    if (statusTxt) statusTxt.textContent = approved ? COPY.statusOn : COPY.statusOff;
    if (rStep3 && rStep4) {
      rStep3.classList.toggle("is-wait", !approved);
      rStep3.classList.toggle("is-done", approved);
      if (rStep3Txt) rStep3Txt.textContent = approved ? COPY.step3On : COPY.step3Off;
      if (rStep3Mark) rStep3Mark.textContent = approved ? "✓" : "●";
      rStep4.classList.toggle("is-done", approved);
      if (rStep4Txt) rStep4Txt.textContent = approved ? COPY.step4On : COPY.step4Off;
      if (rStep4Mark) rStep4Mark.textContent = approved ? "✓" : "○";
    }
  }

  if (gateBtn) gateBtn.addEventListener("click", function () { setApproved(!approved); });
  if (statusPill) statusPill.addEventListener("click", function () { setApproved(!approved); });

  bindLineageHover(
    canvas,
    wiresSvg,
    "[data-nid]",
    "data-nid",
    heroEdges,
    function (id) {
      var e = ORCH_TRACE[id];
      if (!e || !orchTraceEl || !orchTraceTxt) return;
      orchTraceEl.classList.add("is-active");
      orchTraceTxt.innerHTML = "<strong>" + esc(e[0]) + "</strong> · " + esc(e[1]);
    },
    function () {
      if (!orchTraceEl || !orchTraceTxt) return;
      orchTraceEl.classList.remove("is-active");
      orchTraceTxt.textContent = COPY.orchIdle;
    }
  );

  /* ----------------------------------------------------------------
     S3 Architecture Graphs Wires & Readouts
     ---------------------------------------------------------------- */
  var FG_EDGES = {
    expert: [
      ["e_req", "e_seat", "h"], ["e_opt", "e_seat", "h"], ["e_eval", "e_seat", "h"],
      ["e_seat", "e_lead", "h"],
      ["e_lead", "e_p1", "h"], ["e_lead", "e_p2", "h"], ["e_lead", "e_p3", "h"],
      ["e_p1", "e_r1", "h"], ["e_p2", "e_r1", "h"], ["e_p2", "e_r2", "h"], ["e_p3", "e_r2", "h"],
      ["e_r1", "e_out", "h"], ["e_r2", "e_out", "h"]
    ],
    skill: [
      ["s_bind", "s_gate", "h"], ["s_auth", "s_gate", "h"],
      ["s_gate", "s_pre", "h"],
      ["s_pre", "s_io", "h"], ["s_io", "s_post", "h"],
      ["s_pre", "s_post", "arc-bottom", COPY.arcLabel],
      ["s_post", "s_c1", "h"], ["s_post", "s_c3", "h"]
    ],
    knowledge: [
      ["k_dir", "k_idx", "h"], ["k_xls", "k_idx", "h"], ["k_sop", "k_idx", "h"],
      ["k_idx", "kt1", "h"],
      ["kt6", "k_diff", "h"],
      ["k_sem", "k_fb", "h"],
      ["k_diff", "k_fb", "v"]
    ]
  };

  function drawAllWires() {
    if (window.innerWidth < 920) return;
    if (canvas && wiresSvg) {
      var cb = canvas.getBoundingClientRect();
      if (cb.width && cb.height) {
        wiresSvg.setAttribute("viewBox", "0 0 " + cb.width + " " + cb.height);
        var hNodes = {};
        canvas.querySelectorAll("[data-nid]").forEach(function (el) {
          hNodes[el.getAttribute("data-nid")] = el.getBoundingClientRect();
        });
        wiresSvg.innerHTML = buildWireMarkup(cb, hNodes, heroEdges);
      }
    }
    Object.keys(FG_EDGES).forEach(function (key) {
      var stage = document.querySelector('[data-fg-stage="' + key + '"]');
      if (!stage) return;
      var svg = stage.querySelector(".tm-fg-svg");
      if (!svg) return;
      var rect = stage.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      svg.setAttribute("viewBox", "0 0 " + rect.width + " " + rect.height);
      var gNodes = {};
      stage.querySelectorAll("[data-gnid]").forEach(function (el) {
        gNodes[el.getAttribute("data-gnid")] = el.getBoundingClientRect();
      });
      svg.innerHTML = buildWireMarkup(rect, gNodes, FG_EDGES[key]);
    });
  }

  Object.keys(FG_EDGES).forEach(function (key) {
    var stage = document.querySelector('[data-fg-stage="' + key + '"]');
    if (!stage) return;
    var readoutEl = document.querySelector('[data-fg-readout="' + key + '"]');
    var readoutTxt = readoutEl ? readoutEl.querySelector(".tm-fg-readout-txt") : null;
    var idleText = readoutTxt ? readoutTxt.textContent : "";
    bindLineageHover(
      stage,
      stage.querySelector(".tm-fg-svg"),
      "[data-gnid]",
      "data-gnid",
      FG_EDGES[key],
      function (id) {
        var node = stage.querySelector('[data-gnid="' + id + '"]');
        if (!node || !readoutEl || !readoutTxt) return;
        var title = (node.querySelector(".tm-fn-title") || node).textContent.trim();
        readoutEl.classList.add("is-active");
        readoutTxt.innerHTML = "<strong>" + esc(title) + "</strong> · " + esc(idleText);
      },
      function () {
        if (!readoutEl || !readoutTxt) return;
        readoutEl.classList.remove("is-active");
        readoutTxt.textContent = idleText;
      }
    );
  });

  if ("IntersectionObserver" in window) {
    ["tm-orch", "tm-graphs"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      new IntersectionObserver(function (entries) {
        el.classList.toggle("sm-offscreen", !entries[0].isIntersecting);
      }, { threshold: 0.02 }).observe(el);
    });
  }

  if ("ResizeObserver" in window) {
    var ro = new ResizeObserver(function () { requestAnimationFrame(drawAllWires); });
    if (canvas) ro.observe(canvas);
    document.querySelectorAll("[data-fg-stage]").forEach(function (s) { ro.observe(s); });
  }
  window.addEventListener("resize", drawAllWires);
  requestAnimationFrame(drawAllWires);
  setTimeout(drawAllWires, 250);

  /* ----------------------------------------------------------------
     S2: 53-Seat Directory (100% from window.SAGE_CATALOG + 3 MGMT)
     ---------------------------------------------------------------- */
  function initRoster() {
    var catalog = window.SAGE_CATALOG;
    var tabsEl = document.getElementById("tm-roster-tabs");
    var panelEl = document.getElementById("tm-roster-panel");
    var detailEl = document.getElementById("tm-role-detail");
    var domNameEl = document.getElementById("tm-domain-name");
    var domCountEl = document.getElementById("tm-domain-count");
    var domSummaryEl = document.getElementById("tm-domain-summary");
    var searchInput = document.getElementById("tm-roster-search");
    var clearBtn = document.getElementById("tm-roster-clear");
    var quickChips = document.querySelectorAll(".tm-prob-chip[data-quick-id]");

    if (!catalog || !Array.isArray(catalog.people) || !tabsEl || !panelEl) return;
    if (searchInput) searchInput.setAttribute("placeholder", COPY.searchPlaceholder);

    var scenes = Array.isArray(catalog.scenes) ? catalog.scenes : [];
    var assuranceIds = new Set();
    var personScenes = {};
    scenes.forEach(function (sc) {
      var involved = new Set([sc.owner]);
      (sc.team || []).forEach(function (step) {
        if (step.lead) involved.add(step.lead);
        (step.contributors || []).forEach(function (c) { involved.add(c); });
        (step.assurance || []).forEach(function (a) {
          involved.add(a);
          assuranceIds.add(a);
        });
      });
      involved.forEach(function (pid) {
        if (!personScenes[pid]) personScenes[pid] = [];
        personScenes[pid].push(sc.title);
      });
    });

    var specialistSeats = catalog.people.map(function (p) {
      var review = p.plane === "独立控制" || p.plane === "Independent controls" || assuranceIds.has(p.id);
      return {
        id: p.id,
        name: p.name,
        role: p.role,
        plane: p.plane,
        output: p.output,
        domain: p.domain,
        avatar: normalizeAvatar(p.avatar),
        isMgmt: false,
        isReview: review,
        scenes: personScenes[p.id] || []
      };
    });

    var allSeats = MGMT_SEATS.concat(specialistSeats); // Exact 3 + 50 = 53 seats
    var domains = Array.isArray(catalog.domains) ? catalog.domains.slice() : [];
    var tabs = [
      { id: "all", label: COPY.allLabel, count: allSeats.length, summary: COPY.allSummary },
      { id: "mgmt", label: COPY.mgmtLabel, count: MGMT_SEATS.length, summary: COPY.mgmtSummary }
    ].concat(domains.map(function (domName) {
      var list = specialistSeats.filter(function (s) { return s.domain === domName; });
      return {
        id: domName,
        label: domName,
        count: list.length,
        summary: DOMAIN_SUMMARIES[domName] || domName
      };
    }));

    var activeTab = "all";
    var query = "";
    var selectedId = "";

    function renderCard(seat) {
      var pressed = seat.id === selectedId ? "true" : "false";
      var badge = seat.isMgmt
        ? '<span class="tm-rev-pill">' + esc(COPY.mgmtBadge) + "</span>"
        : (seat.isReview ? '<span class="tm-rev-pill">' + esc(COPY.reviewBadge) + "</span>" : "");
      return '<button type="button" class="tm-role-card" data-seat-id="' + esc(seat.id) + '" aria-pressed="' + pressed + '">' +
        '<div class="tm-role-main">' +
          '<img class="tm-av is-md' + (seat.isReview ? " is-rev" : "") + '" src="' + esc(seat.avatar) + '" alt="' + esc(seat.name + " · " + seat.role) + '" width="42" height="42" loading="eager" decoding="async" />' +
          '<div class="tm-role-meta">' +
            '<div class="tm-role-top"><span class="tm-role-name">' + esc(seat.name) + "</span>" + badge + "</div>" +
            '<div class="tm-role-title">' + esc(seat.role) + "</div>" +
          "</div>" +
        "</div>" +
        '<div class="tm-role-deliv"><span>' + esc(COPY.deliverableLabel) + "</span><strong>" + esc(seat.output) + "</strong></div>" +
      "</button>";
    }

    function renderDetail() {
      if (!detailEl) return;
      var seat = allSeats.find(function (s) { return s.id === selectedId; });
      if (!seat) {
        detailEl.hidden = true;
        detailEl.innerHTML = "";
        return;
      }
      var scText = seat.scenes && seat.scenes.length ? seat.scenes.join(isEn ? " · " : "、") : COPY.allScenesFallback;
      var badge = seat.isMgmt
        ? '<span class="tm-rev-pill">' + esc(COPY.mgmtBadge) + "</span>"
        : (seat.isReview ? '<span class="tm-rev-pill">' + esc(COPY.reviewBadge) + "</span>" : "");
      detailEl.hidden = false;
      detailEl.innerHTML =
        '<div class="tm-detail-top">' +
          '<img class="tm-av is-lg' + (seat.isReview ? " is-rev" : "") + '" src="' + esc(seat.avatar) + '" alt="' + esc(seat.name) + '" width="58" height="58" />' +
          '<div class="tm-detail-meta">' +
            '<div class="tm-detail-head"><h3 class="tm-detail-name">' + esc(seat.name) + "</h3>" + badge + "</div>" +
            '<div class="tm-detail-role">' + esc(seat.role) + "</div>" +
          "</div>" +
          '<button type="button" class="tm-detail-close" id="tm-detail-close" aria-label="' + esc(COPY.closeDetail) + '">×</button>' +
        "</div>" +
        '<div class="tm-detail-grid">' +
          '<div class="tm-detail-item"><strong>' + esc(COPY.domainLabel) + "</strong><span>" + esc(seat.domain) + "</span></div>" +
          '<div class="tm-detail-item"><strong>' + esc(COPY.planeLabel) + "</strong><span>" + esc(seat.plane) + "</span></div>" +
          '<div class="tm-detail-item"><strong>' + esc(COPY.deliverableLabel) + "</strong><span>" + esc(seat.output) + "</span></div>" +
          '<div class="tm-detail-item"><strong>' + esc(COPY.scenesLabel) + "</strong><span>" + esc(scText) + "</span></div>" +
        "</div>";
      var closeBtn = document.getElementById("tm-detail-close");
      if (closeBtn) {
        closeBtn.addEventListener("click", function () {
          selectedId = "";
          renderDetail();
          syncPressed();
        });
      }
    }

    function syncPressed() {
      panelEl.querySelectorAll(".tm-role-card").forEach(function (card) {
        card.setAttribute("aria-pressed", String(card.getAttribute("data-seat-id") === selectedId));
      });
    }

    function renderTabs() {
      tabsEl.innerHTML = tabs.map(function (t) {
        var sel = t.id === activeTab && !query ? "true" : "false";
        return '<button type="button" class="tm-rtab" role="tab" aria-selected="' + sel + '" data-tab-id="' + esc(t.id) + '">' +
          '<span class="tm-rtab-name">' + esc(t.label) + "</span>" +
          '<span class="tm-rtab-cnt tabular-nums">' + t.count + "</span>" +
        "</button>";
      }).join("");
    }

    function renderRoster() {
      var q = query.trim().toLowerCase();
      renderTabs();

      if (q) {
        var matches = allSeats.filter(function (s) {
          return [s.name, s.role, s.output, s.domain, s.plane, s.id].join(" ").toLowerCase().indexOf(q) !== -1;
        });
        if (domNameEl) domNameEl.textContent = COPY.searchMatchTitle(query.trim());
        if (domCountEl) domCountEl.textContent = COPY.seatUnit(matches.length);
        if (domSummaryEl) domSummaryEl.textContent = COPY.searchMatchSummary(matches.length, allSeats.length);
        if (!matches.length) {
          panelEl.innerHTML = '<div class="tm-empty"><p>' + esc(COPY.emptyText) + '</p><button type="button" class="ds-btn ds-btn-secondary" id="tm-empty-reset">' + esc(COPY.resetFilter) + "</button></div>";
          var resetBtn = document.getElementById("tm-empty-reset");
          if (resetBtn) {
            resetBtn.addEventListener("click", function () {
              query = "";
              if (searchInput) searchInput.value = "";
              if (clearBtn) clearBtn.hidden = true;
              renderRoster();
            });
          }
          return;
        }
        panelEl.innerHTML = '<div class="tm-role-grid is-cols-2 is-cols-3">' + matches.map(renderCard).join("") + "</div>";
        return;
      }

      var curTab = tabs.find(function (t) { return t.id === activeTab; }) || tabs[0];
      if (domNameEl) domNameEl.textContent = curTab.label;
      if (domCountEl) domCountEl.textContent = COPY.seatUnit(curTab.count);
      if (domSummaryEl) domSummaryEl.textContent = curTab.summary;

      if (activeTab === "all") {
        var groups = [{ title: COPY.mgmtLabel, items: MGMT_SEATS }].concat(
          domains.map(function (domName) {
            return {
              title: domName,
              items: specialistSeats.filter(function (s) { return s.domain === domName; })
            };
          })
        );
        panelEl.innerHTML = groups.map(function (g) {
          return '<div class="tm-group-block">' +
            '<div class="tm-group-head"><h3 class="tm-group-title">' + esc(g.title) + '</h3><span class="tm-group-cnt tabular-nums">' + esc(COPY.seatUnit(g.items.length)) + "</span></div>" +
            '<div class="tm-role-grid is-cols-2 is-cols-3">' + g.items.map(renderCard).join("") + "</div>" +
          "</div>";
        }).join("");
        return;
      }

      var list = activeTab === "mgmt"
        ? MGMT_SEATS
        : specialistSeats.filter(function (s) { return s.domain === activeTab; });
      panelEl.innerHTML = '<div class="tm-role-grid is-cols-2">' + list.map(renderCard).join("") + "</div>";
    }

    tabsEl.addEventListener("click", function (e) {
      var btn = e.target && e.target.closest ? e.target.closest(".tm-rtab") : null;
      if (!btn) return;
      activeTab = btn.getAttribute("data-tab-id") || "all";
      query = "";
      if (searchInput) searchInput.value = "";
      if (clearBtn) clearBtn.hidden = true;
      quickChips.forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
      renderRoster();
    });

    panelEl.addEventListener("click", function (e) {
      var card = e.target && e.target.closest ? e.target.closest(".tm-role-card") : null;
      if (!card) return;
      var sid = card.getAttribute("data-seat-id") || "";
      selectedId = selectedId === sid ? "" : sid;
      renderDetail();
      syncPressed();
      if (selectedId && detailEl) detailEl.focus({ preventScroll: true });
    });

    if (searchInput) {
      searchInput.addEventListener("input", function () {
        query = searchInput.value;
        if (clearBtn) clearBtn.hidden = !query.length;
        quickChips.forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
        renderRoster();
      });
    }

    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        query = "";
        if (searchInput) {
          searchInput.value = "";
          searchInput.focus();
        }
        clearBtn.hidden = true;
        renderRoster();
      });
    }

    quickChips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        var targetId = chip.getAttribute("data-quick-id") || "";
        var seat = allSeats.find(function (s) { return s.id === targetId; });
        activeTab = seat ? seat.domain : "all";
        query = "";
        if (searchInput) searchInput.value = "";
        if (clearBtn) clearBtn.hidden = true;
        selectedId = seat ? seat.id : "";
        quickChips.forEach(function (c) { c.setAttribute("aria-pressed", String(c === chip)); });
        renderRoster();
        renderDetail();
      });
    });

    var urlRole = new URLSearchParams(location.search).get("role");
    if (urlRole) {
      var found = allSeats.find(function (s) { return s.id === urlRole; });
      if (found) selectedId = found.id;
    }

    renderRoster();
    renderDetail();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initRoster);
  } else {
    initRoster();
  }
})();
