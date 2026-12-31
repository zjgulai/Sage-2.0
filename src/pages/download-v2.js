/* Sage Download v2 — Single-Source Release Sync & Accessible Copy Feedback */
(function () {
  "use strict";

  var isEn = document.documentElement.lang === "en";
  var fallbackTable = (window.SAGE_DOWNLOAD_FALLBACK && window.SAGE_DOWNLOAD_FALLBACK[isEn ? "en" : "zh"]) || {
    sizePending: isEn ? "Size pending sync" : "大小待同步",
    checksumPending: isEn ? "SHA-256: Checksum pending sync" : "SHA-256：校验值待同步",
    checkError: isEn ? "Unable to check the latest release. Refresh to retry." : "暂时无法检查最新版本，请刷新重试。"
  };

  var COPY_UI = isEn ? {
    shaDefault: "Copy SHA-256",
    cmdDefault: "Copy Command",
    copied: "Copied ✓",
    pending: "Checksum pending sync",
    manual: "Select to copy",
    liveSha: "SHA-256 digest copied to clipboard",
    liveCmd: "Verification command copied to clipboard"
  } : {
    shaDefault: "复制摘要",
    cmdDefault: "复制命令",
    copied: "已复制 ✓",
    pending: "校验值待同步",
    manual: "请手动选中复制",
    liveSha: "已复制 SHA-256 摘要到剪贴板",
    liveCmd: "已复制校验命令到剪贴板"
  };

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function bindCopyButtons(root) {
    var live = document.getElementById("dl-copy-live");
    root.querySelectorAll("[data-copy]").forEach(function (btn) {
      var timer = null;
      var kind = btn.getAttribute("data-copy-kind") || "sha256";
      var defaultLabel = kind === "cmd" ? COPY_UI.cmdDefault : COPY_UI.shaDefault;
      btn.setAttribute("data-copy-label", defaultLabel);
      btn.textContent = defaultLabel;

      btn.addEventListener("click", function () {
        var val = (btn.getAttribute("data-copy") || "").trim();
        if (!val) {
          if (live) live.textContent = COPY_UI.pending;
          return;
        }
        var resetLabel = btn.getAttribute("data-copy-label") || defaultLabel;
        var markCopied = function () {
          btn.textContent = COPY_UI.copied;
          btn.classList.add("is-copied");
          if (live) live.textContent = kind === "cmd" ? COPY_UI.liveCmd : COPY_UI.liveSha;
          if (timer) clearTimeout(timer);
          timer = setTimeout(function () {
            btn.textContent = resetLabel;
            btn.classList.remove("is-copied");
            timer = null;
          }, 1500);
        };
        var markManual = function () {
          btn.textContent = COPY_UI.manual;
          if (live) live.textContent = COPY_UI.manual;
        };

        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          navigator.clipboard.writeText(val).then(markCopied, function () {
            if (fallbackCopy(val)) markCopied();
            else markManual();
          });
        } else if (fallbackCopy(val)) {
          markCopied();
        } else {
          markManual();
        }
      });
    });
  }

  function parseVersion(value) {
    var match = /^v?(\d+(?:\.\d+){1,3})$/.exec(String(value || "").trim());
    return match ? match[1] : null;
  }

  function newer(candidate, current) {
    var a = candidate.split(".").map(Number);
    var b = current.split(".").map(Number);
    var len = Math.max(a.length, b.length);
    for (var i = 0; i < len; i++) {
      var x = a[i] || 0;
      var y = b[i] || 0;
      if (x !== y) return x > y;
    }
    return false;
  }

  function replaceAll(text, from, to) {
    return from ? String(text).split(from).join(to) : text;
  }

  function normalizeDmgUrl(raw, version) {
    var fallback = "/releases/Sage-" + version + "-arm64.dmg";
    if (!raw) return fallback;
    try {
      var url = new URL(raw, location.origin);
      if (url.origin === location.origin && /^\/releases\/[\w.-]+\.dmg$/.test(url.pathname)) {
        return url.pathname;
      }
    } catch (_) {}
    return fallback;
  }

  function syncLatestRelease(root) {
    if (!window.fetch) return;
    var staticVersion = root.getAttribute("data-desktop-version") || "";
    var staticDmg = root.getAttribute("data-desktop-dmg") || "";
    var staticSize = root.getAttribute("data-desktop-size") || "";
    var staticSizeLabel = root.getAttribute("data-desktop-size-label") || (staticSize ? staticSize + " MB" : "");
    var statusNode = root.querySelector("[data-desktop-release-status]");

    function showError() {
      if (!statusNode) return;
      statusNode.textContent = fallbackTable.checkError;
      statusNode.hidden = false;
    }

    function applyManifest(data) {
      var nestedVer = data.releases && data.releases[0] && data.releases[0].updateTo && data.releases[0].updateTo.version;
      var latest = parseVersion(data.currentRelease || data.version || nestedVer);
      if (!latest || latest === staticVersion || !newer(latest, staticVersion)) {
        if (statusNode) statusNode.hidden = true;
        return Promise.resolve();
      }
      var explicitDmg = data.dmg_url || data.dmgUrl || (data.dmg && data.dmg.url);
      var derivedFromZip = typeof data.url === "string" && /\/Sage-[\d.]+-mac\.zip$/.test(data.url)
        ? "/releases/Sage-" + latest + "-arm64.dmg"
        : null;
      var dmgUrl = normalizeDmgUrl(explicitDmg || derivedFromZip, latest);
      var dmgName = dmgUrl.split("/").pop();

      return fetch(dmgUrl, { method: "HEAD", cache: "no-store" })
        .then(function (response) {
          if (!response.ok) {
            showError();
            return;
          }
          if (statusNode) statusNode.hidden = true;

          root.setAttribute("data-desktop-version", latest);
          root.setAttribute("data-desktop-dmg", dmgName);
          root.setAttribute("data-desktop-dmg-url", dmgUrl);

          root.querySelectorAll("[data-desktop-version-line], [data-desktop-status], [data-desktop-notes-badge]").forEach(function (node) {
            node.textContent = replaceAll(node.textContent, staticVersion, latest);
          });

          var dmgBadge = root.querySelector("[data-desktop-dmg-badge]");
          if (dmgBadge) dmgBadge.textContent = dmgName;

          var rawSize = data.dmg_size_mb || data.dmgSizeMb || data.size_mb || (data.dmg && data.dmg.size_mb);
          var sizeLabel = rawSize ? String(rawSize) + " MB" : fallbackTable.sizePending;
          root.setAttribute("data-desktop-size-label", sizeLabel);

          var sizeBadge = root.querySelector("[data-desktop-size-badge]");
          if (sizeBadge) sizeBadge.textContent = sizeLabel;

          var fileLine = root.querySelector("[data-desktop-file]");
          if (fileLine) {
            var updatedFile = replaceAll(fileLine.textContent, staticDmg, dmgName);
            if (staticSizeLabel) updatedFile = replaceAll(updatedFile, staticSizeLabel, sizeLabel);
            fileLine.textContent = updatedFile;
          }

          var link = root.querySelector("[data-desktop-download]");
          if (link) link.setAttribute("href", dmgUrl);
          var linkLabel = root.querySelector("[data-desktop-download-label]");
          if (linkLabel) linkLabel.textContent = replaceAll(linkLabel.textContent, staticDmg, dmgName);

          var shasumCmd = "shasum -a 256 ~/Downloads/" + dmgName;
          var cmdNode = root.querySelector("[data-desktop-shasum-cmd]");
          if (cmdNode) cmdNode.textContent = shasumCmd;
          var cmdCopyBtn = document.getElementById("dl-copy-cmd");
          if (cmdCopyBtn) cmdCopyBtn.setAttribute("data-copy", shasumCmd);

          var checksum = root.querySelector("[data-desktop-checksum]");
          var shaCopyBtn = document.getElementById("dl-copy-sha");
          var candidateSha = String(data.dmg_sha256 || data.dmgSha256 || (data.dmg && data.dmg.sha256) || "").trim();
          if (checksum) {
            if (/^[a-f0-9]{64}$/i.test(candidateSha)) {
              var lowerSha = candidateSha.toLowerCase();
              checksum.textContent = (isEn ? "SHA-256: " : "SHA-256：") + lowerSha;
              checksum.dataset.state = "ready";
              root.setAttribute("data-desktop-sha256", lowerSha);
              if (shaCopyBtn) shaCopyBtn.setAttribute("data-copy", lowerSha);
            } else {
              checksum.textContent = fallbackTable.checksumPending;
              checksum.dataset.state = "pending";
              root.setAttribute("data-desktop-sha256", "");
              if (shaCopyBtn) shaCopyBtn.setAttribute("data-copy", "");
            }
          }
        })
        .catch(function () {
          showError();
        });
    }

    fetch("/releases/latest-mac.json", { cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error("MANIFEST_UNAVAILABLE");
        return response.json();
      })
      .then(function (data) {
        if (!data || typeof data !== "object") throw new Error("MANIFEST_INVALID");
        return applyManifest(data);
      })
      .catch(function () {
        showError();
      });
  }

  function boot() {
    var root = document.querySelector("[data-desktop-release]");
    if (!root) return;
    bindCopyButtons(root);
    syncLatestRelease(root);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
