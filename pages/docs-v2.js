/* Documentation Center v2 — Search, Deep Linking, Anchor Copy, Related Docs & TOC */
(function () {
  "use strict";

  var isEn = document.documentElement.lang === "en";

  var UI_COPY = isEn
    ? {
        dirLabel: "Documentation",
        searchLabel: "Search documentation",
        searchPlaceholder: "Search docs…",
        clearSearch: "Clear search",
        resultsLabel: "Search results",
        tocLabel: "On this page",
        tocNavLabel: "Page outline",
        docsCrumb: "Docs",
        prevDir: "← Previous",
        nextDir: "Next →",
        pagerLabel: "Article navigation",
        relatedHeading: "Related Docs",
        copySectionLabel: function (title) { return 'Copy link to "' + title + '"'; },
        copiedPill: "Copied ✓",
        tableHint: "Scroll sideways to view full table →",
        noSubsections: "No subsections in this article",
        note: "This documentation describes product mechanics and confirmed policies. Actual availability, final pricing, and active entitlements follow live product status and applicable agreements.",
        emptySearch: 'No matching articles. Try "MCP", "approval", or "Credits".',
        zeroMatches: "0 matching articles",
        matchCount: function (n) { return n + " matching " + (n === 1 ? "article" : "articles"); },
        titleSuffix: "Sage Docs",
        notFoundDocTitle: "Article Not Found · Sage Docs",
        notFoundH1: "Article Not Found",
        notFoundLead: "That path could not be found. Please choose an article from the directory.",
        notFoundBack: "Back to Docs Home"
      }
    : {
        dirLabel: "文档目录",
        searchLabel: "搜索文档",
        searchPlaceholder: "搜索文档…",
        clearSearch: "清空搜索",
        resultsLabel: "搜索结果",
        tocLabel: "本页内容",
        tocNavLabel: "本页目录",
        docsCrumb: "文档",
        prevDir: "← 上一篇",
        nextDir: "下一篇 →",
        pagerLabel: "上下篇导航",
        relatedHeading: "相关阅读",
        copySectionLabel: function (title) { return "复制「" + title + "」链接"; },
        copiedPill: "已复制 ✓",
        tableHint: "左右滑动查看完整表格 →",
        noSubsections: "本篇无二级小节",
        note: "本文说明产品机制与已确认规则；实际开放范围、最终价格及正式权益以产品状态与生效协议为准。",
        emptySearch: "未找到匹配文档，试试“MCP”“连接器”“授权”或“Credits”。",
        zeroMatches: "0 篇匹配结果",
        matchCount: function (n) { return "找到 " + n + " 篇相关文档"; },
        titleSuffix: "Sage 文档",
        notFoundDocTitle: "文档未找到 · Sage 文档",
        notFoundH1: "文档未找到",
        notFoundLead: "未找到对应路径，请从左侧目录选择文档。",
        notFoundBack: "返回文档首页"
      };

  var SEARCH_ALIASES = isEn
    ? {
        "退款": ["refund"],
        "定价": ["plan", "pricing", "credits"],
        "套餐": ["plan", "pricing", "credits"],
        "补货": ["restock", "inventory", "supply"],
        "授权": ["approval", "confirmation"],
        "只读": ["read-only", "connector", "oauth"],
        "mcp": ["mcp", "store", "market.md", "api"]
      }
    : {
        roas: ["roi", "毛利", "投放"],
        refund: ["退款"],
        price: ["套餐", "计费", "credits"],
        pricing: ["套餐", "计费", "credits"],
        plan: ["套餐", "计费", "credits"],
        oauth: ["只读", "连接器"],
        privacy: ["隐私", "零训练", "数据"],
        nda: ["隐私", "零训练", "数据"],
        restock: ["补货", "库存"],
        approval: ["确认卡", "授权"],
        mcp: ["mcp", "store", "market.md", "api"]
      };

  var EN_STOPWORDS = new Set([
    "the", "and", "for", "with", "from", "that", "this", "your", "are", "not",
    "how", "what", "into", "over", "when", "all", "can", "our", "who", "has",
    "have", "per", "one", "via", "its", "you", "more", "why", "will", "any"
  ]);

  var ZH_STOP_BIGRAMS = new Set([
    "什么", "如何", "怎么", "了解", "是否", "可以", "不会", "以及", "通过", "进行",
    "包括", "用于", "避免", "之间", "说明", "我们", "你的", "需要", "支持", "确保"
  ]);

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* Safe inline linkification for canonical Sage URLs & root-absolute paths */
  var LINK_RE = /(https:\/\/store\.sagegogo\.com\/mcp\/v1|\/install\/market\.md|\/store\/(?:en\/)?|\/pages\/(?:download|pricing|privacy|terms|team|enterprise|docs)(?:-en)?\.html)/g;

  function linkifyEscaped(rawText) {
    var str = String(rawText == null ? "" : rawText);
    var out = "";
    var last = 0;
    LINK_RE.lastIndex = 0;
    var match;
    while ((match = LINK_RE.exec(str)) !== null) {
      if (match.index > last) out += esc(str.slice(last, match.index));
      var href = match[1];
      var external = href.indexOf("https://") === 0;
      out += '<a class="docs-inline-link" href="' + esc(href) + '"' +
        (external ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + esc(href) + "</a>";
      last = match.index + href.length;
    }
    if (last < str.length) out += esc(str.slice(last));
    return out;
  }

  function getArticles() {
    if (isEn && Array.isArray(window.SAGE_DOCS_EN_V2) && window.SAGE_DOCS_EN_V2.length) {
      return window.SAGE_DOCS_EN_V2;
    }
    if (Array.isArray(window.SAGE_DOCS_V2) && window.SAGE_DOCS_V2.length) {
      return window.SAGE_DOCS_V2;
    }
    return Array.isArray(window.SAGE_DOCS_EN_V2) ? window.SAGE_DOCS_EN_V2 : [];
  }

  function init() {
    var articles = getArticles();
    if (!articles.length) return;

    var dirEl = document.getElementById("sd-directory");
    var chaptersEl = document.getElementById("sd-chapters");
    var articleEl = document.getElementById("sd-article");
    var tocEl = document.getElementById("sd-toc-links");
    var tocAside = document.getElementById("sd-toc-aside");
    var tocLabelEl = document.getElementById("sd-toc-label");
    var searchInput = document.getElementById("sd-search");
    var searchLabel = document.getElementById("sd-search-label");
    var searchClear = document.getElementById("sd-search-clear");
    var statusEl = document.getElementById("sd-search-status");
    var resultsEl = document.getElementById("sd-search-results");
    var mobileBtn = document.getElementById("sd-directory-toggle");
    var mobileToggleLabel = document.getElementById("sd-mobile-toggle-label");
    var mobileCurrent = document.getElementById("sd-mobile-current");
    var searchForm = document.getElementById("sd-search-form");

    if (!dirEl || !chaptersEl || !articleEl || !tocEl || !searchInput) return;

    var activeSlug = articles[0][0];
    var query = "";
    var searchMatches = [];
    var activeResultIdx = -1;
    var tocObserver = null;
    var prefersReducedMotion = window.matchMedia
      ? window.matchMedia("(prefers-reduced-motion: reduce)")
      : { matches: false };

    function applyChromeCopy() {
      dirEl.setAttribute("aria-label", UI_COPY.dirLabel);
      if (mobileToggleLabel) mobileToggleLabel.textContent = UI_COPY.dirLabel;
      if (searchLabel) searchLabel.textContent = UI_COPY.searchLabel;
      searchInput.setAttribute("placeholder", UI_COPY.searchPlaceholder);
      if (searchClear) searchClear.setAttribute("aria-label", UI_COPY.clearSearch);
      if (resultsEl) resultsEl.setAttribute("aria-label", UI_COPY.resultsLabel);
      if (tocAside) tocAside.setAttribute("aria-label", UI_COPY.tocLabel);
      if (tocLabelEl) tocLabelEl.textContent = UI_COPY.tocLabel;
      tocEl.setAttribute("aria-label", UI_COPY.tocNavLabel);
    }

    function isEditableTarget(el) {
      if (!el) return false;
      var tag = el.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(el.isContentEditable);
    }

    function flattenBlockText(item) {
      if (typeof item === "string") return item;
      if (item && Array.isArray(item.list)) return item.list.join(" ");
      if (item && item.table) {
        return [item.table.headers.join(" ")].concat(item.table.rows.map(function (r) { return r.join(" "); })).join(" ");
      }
      return "";
    }

    function isFuzzySubsequence(textLower, token) {
      if (!token || token.length < 2) return false;
      var ti = 0;
      for (var i = 0; i < textLower.length && ti < token.length; i += 1) {
        if (textLower.charCodeAt(i) === token.charCodeAt(ti)) ti += 1;
      }
      return ti === token.length;
    }

    function tokenize(q) {
      return q.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    }

    function extractDocTokens(text) {
      var out = new Set();
      var lower = String(text || "").toLocaleLowerCase();
      var latin = lower.match(/[a-z0-9][a-z0-9._-]{1,}/g) || [];
      latin.forEach(function (w) { if (w.length >= 2 && !EN_STOPWORDS.has(w)) out.add(w); });
      var cjkRuns = lower.match(/[\u4e00-\u9fff]{2,}/g) || [];
      cjkRuns.forEach(function (run) {
        for (var i = 0; i <= run.length - 2; i += 1) {
          var bg = run.slice(i, i + 2);
          if (!ZH_STOP_BIGRAMS.has(bg)) out.add(bg);
        }
      });
      return out;
    }

    function getRelatedArticles(currentIdx, prevSlug, nextSlug) {
      var current = articles[currentIdx];
      if (!current) return [];
      var exclude = new Set([current[0], prevSlug, nextSlug].filter(Boolean));
      var curChapter = current[1];
      var curTitleToks = extractDocTokens(current[2]);
      var curAll = new Set(Array.from(curTitleToks).concat(
        Array.from(extractDocTokens(current[3])),
        Array.from(extractDocTokens(current[4].map(function (s) { return s[0] || ""; }).join(" ")))
      ));

      var candidates = [];
      articles.forEach(function (art, i) {
        if (exclude.has(art[0])) return;
        var score = art[1] === curChapter ? 40 : 0;
        var tToks = extractDocTokens(art[2]);
        var candAll = new Set(Array.from(tToks).concat(
          Array.from(extractDocTokens(art[3])),
          Array.from(extractDocTokens(art[4].map(function (s) { return s[0] || ""; }).join(" ")))
        ));
        candAll.forEach(function (tok) {
          if (!curAll.has(tok)) return;
          score += (curTitleToks.has(tok) && tToks.has(tok)) ? 6 : 3;
        });
        candidates.push({ article: art, score: score, dist: Math.abs(i - currentIdx) });
      });

      candidates.sort(function (a, b) { return b.score - a.score || a.dist - b.dist; });
      return candidates.slice(0, 3).map(function (c) { return c.article; });
    }

    function copySectionAnchor(btn) {
      var secId = btn.getAttribute("data-copy-anchor");
      if (!secId || !activeSlug) return;
      var relUrl = location.pathname + "?article=" + encodeURIComponent(activeSlug) + "#" + secId;
      var fullUrl = (location.origin && location.origin !== "null" ? location.origin : "") + relUrl;
      history.replaceState(null, "", relUrl);
      var showCopied = function () {
        var pill = btn.querySelector(".docs-h2-copied");
        btn.classList.add("is-copied");
        if (pill) pill.textContent = UI_COPY.copiedPill;
        if (btn._copyTimer) clearTimeout(btn._copyTimer);
        btn._copyTimer = setTimeout(function () {
          btn.classList.remove("is-copied");
          if (pill) pill.textContent = "";
        }, 1800);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(fullUrl).then(showCopied, showCopied);
      } else {
        showCopied();
      }
    }

    function highlightText(rawText, tokens) {
      var text = String(rawText || "");
      if (!text || !tokens.length) return esc(text);
      var lower = text.toLocaleLowerCase();
      var ranges = [];
      tokens.forEach(function (tok) {
        if (!tok) return;
        var pos = 0;
        while (pos < lower.length) {
          var found = lower.indexOf(tok, pos);
          if (found === -1) break;
          ranges.push([found, found + tok.length]);
          pos = found + tok.length;
        }
      });
      if (!ranges.length) return esc(text);
      ranges.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
      var merged = [ranges[0].slice()];
      for (var i = 1; i < ranges.length; i += 1) {
        var prev = merged[merged.length - 1];
        if (ranges[i][0] <= prev[1]) {
          if (ranges[i][1] > prev[1]) prev[1] = ranges[i][1];
        } else {
          merged.push(ranges[i].slice());
        }
      }
      var out = "";
      var cursor = 0;
      merged.forEach(function (r) {
        if (r[0] > cursor) out += esc(text.slice(cursor, r[0]));
        out += '<mark class="docs-mark">' + esc(text.slice(r[0], r[1])) + "</mark>";
        cursor = r[1];
      });
      if (cursor < text.length) out += esc(text.slice(cursor));
      return out;
    }

    function makeSnippet(rawText, tokens) {
      var clean = String(rawText || "").replace(/\s+/g, " ").trim();
      if (clean.length <= 84) return clean;
      var lower = clean.toLocaleLowerCase();
      var firstIdx = -1;
      tokens.forEach(function (tok) {
        var idx = lower.indexOf(tok);
        if (idx !== -1 && (firstIdx === -1 || idx < firstIdx)) firstIdx = idx;
      });
      var start = firstIdx === -1 ? 0 : Math.max(0, firstIdx - 28);
      var end = Math.min(clean.length, start + 84);
      return (start > 0 ? "…" : "") + clean.slice(start, end).trim() + (end < clean.length ? "…" : "");
    }

    function scoreArticle(article, tokens) {
      var slug = article[0], chapter = article[1], title = article[2], lead = article[3], sections = article[4];
      var titleL = title.toLocaleLowerCase();
      var chapterL = chapter.toLocaleLowerCase();
      var leadL = lead.toLocaleLowerCase();
      var secTexts = sections.map(function (sec, i) {
        var body = sec.slice(1).map(flattenBlockText).join(" ").replace(/\s+/g, " ").trim();
        return {
          id: sec[0] ? "sec-" + i : "",
          headingL: (sec[0] || "").toLocaleLowerCase(),
          body: body,
          bodyL: body.toLocaleLowerCase()
        };
      });

      function scoreTerm(term, allowFuzzy) {
        var score = 0, bestSec = "", snippet = "";
        if (titleL.includes(term)) score += 100;
        if (leadL.includes(term)) { score += 35; snippet = lead; }
        if (chapterL.includes(term)) score += 15;
        secTexts.forEach(function (s) {
          if (s.headingL && s.headingL.includes(term)) {
            score += 50;
            if (!bestSec && s.id) bestSec = s.id;
            if (!snippet && s.body) snippet = s.body;
          }
          if (s.bodyL && s.bodyL.includes(term)) {
            score += 20;
            if (!bestSec && s.id) bestSec = s.id;
            if (!snippet) snippet = s.body;
          }
        });
        if (score === 0 && allowFuzzy && isFuzzySubsequence(titleL, term)) score += 12;
        return { score: score, secId: bestSec, snippet: snippet };
      }

      var total = 0, matched = 0, bestSecId = "", snippetSource = lead;
      var matchedAliases = [];

      tokens.forEach(function (tok) {
        var hit = scoreTerm(tok, true);
        var tokScore = hit.score;
        if (hit.secId && !bestSecId) bestSecId = hit.secId;
        if (hit.snippet) snippetSource = hit.snippet;
        var aliases = SEARCH_ALIASES[tok] || [];
        aliases.forEach(function (aTok) {
          if (aTok === tok) return;
          var ah = scoreTerm(aTok, false);
          if (ah.score > 0) {
            tokScore += ah.score * 0.6;
            if (matchedAliases.indexOf(aTok) === -1) matchedAliases.push(aTok);
            if (!bestSecId && ah.secId) bestSecId = ah.secId;
          }
        });
        if (tokScore > 0) { matched += 1; total += tokScore; }
      });

      if (total <= 0) return null;
      if (tokens.length > 1 && matched === tokens.length) total += 40;
      var highlightTokens = Array.from(new Set(tokens.concat(matchedAliases)));
      return {
        slug: slug,
        chapter: chapter,
        title: title,
        score: total,
        matched: matched,
        highlightTokens: highlightTokens,
        secId: bestSecId,
        snippet: makeSnippet(snippetSource || lead, highlightTokens)
      };
    }

    function setActiveSearchResult(idx, shouldScroll) {
      if (!searchMatches.length) {
        activeResultIdx = -1;
        searchInput.removeAttribute("aria-activedescendant");
        return;
      }
      activeResultIdx = ((idx % searchMatches.length) + searchMatches.length) % searchMatches.length;
      resultsEl.querySelectorAll(".docs-sr-item").forEach(function (el, i) {
        var active = i === activeResultIdx;
        el.classList.toggle("is-active", active);
        el.setAttribute("aria-selected", String(active));
        if (active) {
          searchInput.setAttribute("aria-activedescendant", el.id);
          if (shouldScroll) el.scrollIntoView({ block: "nearest" });
        }
      });
    }

    function navigateToArticle(slug, secId) {
      var nextUrl = location.pathname + "?article=" + encodeURIComponent(slug) + (secId ? "#" + secId : "");
      history.pushState(null, "", nextUrl);
      renderArticle(!secId);
      if (secId) {
        var target = articleEl.querySelector('[id="' + CSS.escape(secId) + '"]');
        if (target) target.scrollIntoView({ behavior: prefersReducedMotion.matches ? "auto" : "smooth" });
      }
    }

    function renderBlock(item) {
      if (typeof item === "string") return "<p>" + linkifyEscaped(item) + "</p>";
      if (item && item.list) {
        var tag = item.ordered ? "ol" : "ul";
        return "<" + tag + ">" + item.list.map(function (txt) { return "<li>" + linkifyEscaped(txt) + "</li>"; }).join("") + "</" + tag + ">";
      }
      if (item && item.table) {
        var isCompact = item.table.headers.length <= 2;
        var tableHtml = "<table><thead><tr>" +
          item.table.headers.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join("") +
          "</tr></thead><tbody>" +
          item.table.rows.map(function (r) {
            return "<tr>" + r.map(function (cell) { return "<td>" + linkifyEscaped(cell) + "</td>"; }).join("") + "</tr>";
          }).join("") + "</tbody></table>";
        return '<div class="docs-table-shell"><div class="docs-table-stage"><div class="docs-article-table-wrap ' +
          (isCompact ? "is-compact-2col" : "is-wide-table") + '">' + tableHtml + "</div>" +
          (isCompact ? "" : '<span class="docs-table-fade" aria-hidden="true"></span>') + "</div>" +
          (isCompact ? "" : '<p class="docs-table-hint" hidden>' + esc(UI_COPY.tableHint) + "</p>") + "</div>";
      }
      return "";
    }

    function syncTableHints() {
      articleEl.querySelectorAll(".docs-table-shell").forEach(function (shell) {
        var wrap = shell.querySelector(".docs-article-table-wrap.is-wide-table");
        if (!wrap) return;
        var hint = shell.querySelector(".docs-table-hint");
        var overflow = wrap.scrollWidth - wrap.clientWidth;
        shell.classList.toggle("has-scroll-right", overflow - wrap.scrollLeft > 4);
        if (hint) hint.hidden = !(overflow > 4);
      });
    }

    function renderSearchResults() {
      var tokens = tokenize(query);
      if (!tokens.length) {
        searchMatches = [];
        activeResultIdx = -1;
        resultsEl.hidden = true;
        resultsEl.innerHTML = "";
        searchInput.setAttribute("aria-expanded", "false");
        statusEl.textContent = "";
        return false;
      }
      searchMatches = articles
        .map(function (a) { return scoreArticle(a, tokens); })
        .filter(Boolean)
        .sort(function (a, b) { return b.matched - a.matched || b.score - a.score; });

      if (!searchMatches.length) {
        activeResultIdx = -1;
        resultsEl.hidden = false;
        resultsEl.innerHTML = '<p class="docs-sr-empty">' + esc(UI_COPY.emptySearch) + "</p>";
        searchInput.setAttribute("aria-expanded", "true");
        statusEl.textContent = UI_COPY.zeroMatches;
        return true;
      }

      statusEl.textContent = UI_COPY.matchCount(searchMatches.length);
      resultsEl.hidden = false;
      searchInput.setAttribute("aria-expanded", "true");
      resultsEl.innerHTML = searchMatches.map(function (m, i) {
        return '<a id="sd-sr-' + i + '" class="docs-sr-item' + (i === 0 ? " is-active" : "") + '" role="option" aria-selected="' + String(i === 0) +
          '" href="?article=' + encodeURIComponent(m.slug) + (m.secId ? "#" + encodeURIComponent(m.secId) : "") +
          '" data-sr-slug="' + esc(m.slug) + '" data-sr-sec="' + esc(m.secId) + '">' +
          '<span class="docs-sr-chapter">' + esc(m.chapter) + "</span>" +
          '<span class="docs-sr-title">' + highlightText(m.title, m.highlightTokens) + "</span>" +
          '<span class="docs-sr-excerpt">' + highlightText(m.snippet, m.highlightTokens) + "</span>" +
        "</a>";
      }).join("");
      setActiveSearchResult(0, false);
      return true;
    }

    function renderDirectory() {
      var hasQuery = renderSearchResults();
      chaptersEl.hidden = hasQuery;
      if (hasQuery) return;
      var groups = Array.from(new Set(articles.map(function (a) { return a[1]; })));
      var defaultOpen = new Set([groups[0], groups[1], groups[4], groups[6]].filter(Boolean));
      chaptersEl.innerHTML = groups.map(function (group) {
        var items = articles.filter(function (a) { return a[1] === group; });
        var hasActive = items.some(function (a) { return a[0] === activeSlug; });
        var open = hasActive || defaultOpen.has(group);
        return "<details" + (open ? " open" : "") + "><summary>" + esc(group) + "</summary>" +
          '<nav aria-label="' + esc(group) + '">' +
          items.map(function (a) {
            return '<a class="docs-dir-link" href="?article=' + encodeURIComponent(a[0]) + '"' +
              (a[0] === activeSlug ? ' aria-current="page"' : "") + ">" + esc(a[2]) + "</a>";
          }).join("") + "</nav></details>";
      }).join("");
    }

    function closeMobileDir() {
      dirEl.classList.remove("is-open");
      if (mobileBtn) mobileBtn.setAttribute("aria-expanded", "false");
    }

    var SLUG_ALIASES = {
      voc: "scenes",
      shopify: "scenes",
      refunds: "renewal",
      upgrade: "renewal",
      "payment-methods": "plans",
      "orders-invoices": "plans",
      "integration-delivery": "deploy-rollout"
    };

    function renderArticle(scrollTop) {
      applyChromeCopy();
      var params = new URLSearchParams(location.search);
      var rawReq = params.get("article") || params.get("doc");
      var req = rawReq ? (SLUG_ALIASES[rawReq] || rawReq) : "";
      var idx = req ? articles.findIndex(function (a) { return a[0] === req; }) : 0;
      if (idx === -1) {
        activeSlug = "";
        document.title = UI_COPY.notFoundDocTitle;
        if (mobileCurrent) mobileCurrent.textContent = UI_COPY.notFoundH1;
        articleEl.innerHTML = "<h1>" + esc(UI_COPY.notFoundH1) + '</h1><p class="docs-article-lead">' + esc(UI_COPY.notFoundLead) +
          '</p><a class="ds-btn ds-btn-secondary" href="' + esc(location.pathname) + '">' + esc(UI_COPY.notFoundBack) + "</a>";
        tocEl.innerHTML = "";
        renderDirectory();
        return;
      }

      var article = articles[idx];
      activeSlug = article[0];
      document.title = article[2] + " · " + UI_COPY.titleSuffix;
      if (mobileCurrent) mobileCurrent.textContent = article[2];

      var prev = idx > 0 ? articles[idx - 1] : null;
      var next = idx < articles.length - 1 ? articles[idx + 1] : null;
      var related = getRelatedArticles(idx, prev ? prev[0] : "", next ? next[0] : "");

      articleEl.innerHTML =
        '<div class="docs-crumb"><a href="' + esc(location.pathname) + '">' + esc(UI_COPY.docsCrumb) + "</a><span>/</span><span>" + esc(article[1]) + "</span></div>" +
        "<h1>" + esc(article[2]) + "</h1>" +
        '<p class="docs-article-lead">' + linkifyEscaped(article[3]) + "</p>" +
        article[4].map(function (sec, i) {
          var h2 = sec[0]
            ? '<h2 id="sec-' + i + '" class="docs-h2"><span class="docs-h2-text">' + esc(sec[0]) +
              '</span><button type="button" class="docs-h2-anchor" data-copy-anchor="sec-' + i + '" aria-label="' + esc(UI_COPY.copySectionLabel(sec[0])) +
              '"><svg class="docs-h2-anchor-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="4" y1="9" x2="20" y2="9"/><line x1="4" y1="15" x2="20" y2="15"/><line x1="10" y1="3" x2="8" y2="21"/><line x1="16" y1="3" x2="14" y2="21"/></svg><span class="docs-h2-copied" role="status" aria-live="polite"></span></button></h2>'
            : "";
          return "<section>" + h2 + sec.slice(1).map(renderBlock).join("") + "</section>";
        }).join("") +
        '<p class="docs-note">' + esc(UI_COPY.note) + "</p>" +
        (related.length
          ? '<section class="docs-related" aria-labelledby="sd-related-heading"><h3 id="sd-related-heading" class="docs-related-heading">' + esc(UI_COPY.relatedHeading) + '</h3><div class="docs-related-grid">' +
            related.map(function (r) {
              return '<a class="docs-related-card" href="?article=' + encodeURIComponent(r[0]) + '" data-related-slug="' + esc(r[0]) + '">' +
                '<span class="docs-related-chapter">' + esc(r[1]) + "</span>" +
                '<span class="docs-related-title">' + esc(r[2]) + "</span>" +
                '<span class="docs-related-lead">' + esc(r[3]) + "</span>" +
              "</a>";
            }).join("") + "</div></section>"
          : "") +
        '<div class="docs-pager" aria-label="' + esc(UI_COPY.pagerLabel) + '">' +
          (prev ? '<a class="docs-pager-card" href="?article=' + encodeURIComponent(prev[0]) + '"><span class="docs-pager-dir">' + esc(UI_COPY.prevDir) + '</span><span class="docs-pager-title">' + esc(prev[2]) + "</span></a>" : "<span></span>") +
          (next ? '<a class="docs-pager-card is-next" href="?article=' + encodeURIComponent(next[0]) + '"><span class="docs-pager-dir">' + esc(UI_COPY.nextDir) + '</span><span class="docs-pager-title">' + esc(next[2]) + "</span></a>" : "<span></span>") +
        "</div>";

      var headings = Array.from(articleEl.querySelectorAll("section:not(.docs-related) > h2[id]"));
      tocEl.innerHTML = headings.length
        ? headings.map(function (h, i) {
            var label = (h.querySelector(".docs-h2-text") || h).textContent;
            return '<a href="#' + h.id + '"' + (i === 0 ? ' class="is-active"' : "") + ">" + esc(label) + "</a>";
          }).join("")
        : '<span style="font-size:12px;color:var(--ink-subtle);">' + esc(UI_COPY.noSubsections) + "</span>";

      if (tocObserver) tocObserver.disconnect();
      if (headings.length && "IntersectionObserver" in window) {
        tocObserver = new IntersectionObserver(function (entries) {
          var vis = entries.find(function (e) { return e.isIntersecting; });
          if (!vis) return;
          tocEl.querySelectorAll("a").forEach(function (a) {
            a.classList.toggle("is-active", a.getAttribute("href") === "#" + vis.target.id);
          });
        }, { rootMargin: "-90px 0px -65% 0px", threshold: 0.1 });
        headings.forEach(function (h) { tocObserver.observe(h); });
      }

      articleEl.querySelectorAll(".docs-article-table-wrap.is-wide-table").forEach(function (w) {
        w.addEventListener("scroll", syncTableHints, { passive: true });
      });

      renderDirectory();
      closeMobileDir();
      if (scrollTop) window.scrollTo({ top: 0, behavior: "instant" });
      if (location.hash) {
        var target = articleEl.querySelector('[id="' + CSS.escape(location.hash.slice(1)) + '"]');
        if (target) target.scrollIntoView();
      }
      syncTableHints();
    }

    function clearSearch() {
      searchInput.value = "";
      query = "";
      if (searchClear) searchClear.hidden = true;
      renderDirectory();
    }

    function openAndFocusSearch() {
      if (window.innerWidth < 960) {
        dirEl.classList.add("is-open");
        if (mobileBtn) mobileBtn.setAttribute("aria-expanded", "true");
      }
      searchInput.focus();
      searchInput.select();
    }

    if (searchForm) {
      searchForm.addEventListener("submit", function (e) { e.preventDefault(); });
    }

    document.addEventListener("click", function (e) {
      var copyBtn = e.target && e.target.closest ? e.target.closest("[data-copy-anchor]") : null;
      if (copyBtn) { e.preventDefault(); copySectionAnchor(copyBtn); return; }

      var relatedCard = e.target && e.target.closest ? e.target.closest(".docs-related-card") : null;
      if (relatedCard && e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        e.preventDefault();
        navigateToArticle(relatedCard.getAttribute("data-related-slug"), "");
        return;
      }

      var srItem = e.target && e.target.closest ? e.target.closest(".docs-sr-item") : null;
      if (srItem && e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        e.preventDefault();
        navigateToArticle(srItem.getAttribute("data-sr-slug"), srItem.getAttribute("data-sr-sec") || "");
        return;
      }

      var tocLink = e.target && e.target.closest ? e.target.closest("#sd-toc-links a") : null;
      if (tocLink && e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        var hash = tocLink.getAttribute("href") || "";
        if (hash.indexOf("#") === 0 && hash.length > 1) {
          var target = articleEl.querySelector('[id="' + CSS.escape(hash.slice(1)) + '"]');
          if (target) {
            e.preventDefault();
            history.pushState(null, "", location.pathname + location.search + hash);
            tocEl.querySelectorAll("a").forEach(function (a) { a.classList.toggle("is-active", a === tocLink); });
            target.scrollIntoView({ behavior: prefersReducedMotion.matches ? "auto" : "smooth" });
            return;
          }
        }
      }

      var link = e.target && e.target.closest ? e.target.closest("a") : null;
      if (!link || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var url = new URL(link.href, location.href);
      if (url.pathname === location.pathname && (url.searchParams.has("article") || url.searchParams.has("doc"))) {
        e.preventDefault();
        history.pushState(null, "", url.pathname + url.search + url.hash);
        renderArticle(true);
      }
    });

    searchInput.addEventListener("input", function () {
      query = searchInput.value;
      if (searchClear) searchClear.hidden = !query.length;
      renderDirectory();
    });

    searchInput.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" && searchMatches.length) { e.preventDefault(); setActiveSearchResult(activeResultIdx + 1, true); }
      else if (e.key === "ArrowUp" && searchMatches.length) { e.preventDefault(); setActiveSearchResult(activeResultIdx - 1, true); }
      else if (e.key === "Enter" && query.trim().length && searchMatches.length) {
        e.preventDefault();
        var chosen = searchMatches[activeResultIdx >= 0 ? activeResultIdx : 0];
        if (chosen) navigateToArticle(chosen.slug, chosen.secId);
      } else if (e.key === "Escape") {
        if (query.length) { e.preventDefault(); clearSearch(); }
        else if (dirEl.classList.contains("is-open")) { e.preventDefault(); closeMobileDir(); if (mobileBtn) mobileBtn.focus(); }
      }
    });

    if (searchClear) {
      searchClear.addEventListener("click", function () { clearSearch(); searchInput.focus(); });
    }

    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openAndFocusSearch(); }
      else if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditableTarget(document.activeElement)) { e.preventDefault(); openAndFocusSearch(); }
      else if (e.key === "Escape" && dirEl.classList.contains("is-open")) { closeMobileDir(); if (mobileBtn) mobileBtn.focus(); }
    });

    if (mobileBtn) {
      mobileBtn.addEventListener("click", function () {
        var open = !dirEl.classList.contains("is-open");
        dirEl.classList.toggle("is-open", open);
        mobileBtn.setAttribute("aria-expanded", String(open));
      });
    }

    window.addEventListener("resize", syncTableHints, { passive: true });
    window.addEventListener("popstate", function () { renderArticle(true); });
    renderArticle(false);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
