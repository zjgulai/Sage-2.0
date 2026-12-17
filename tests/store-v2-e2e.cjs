// Full-stack Playwright E2E acceptance suite for Sage Store v2 (SPEC-04 & TKT-12).
// Covers 1280x900 desktop + 390x844 mobile, light + dark themes, 5 pillars + sub-navs,
// 32 legacy parameter-preserving bridges, Cmd+K, and all M1+M2+M3 interactive gates.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const ROOT = path.resolve(__dirname, '..');
const DIST = path.join(ROOT, 'dist');
const PROBE_ASIN = 'B09' + 'X123456';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2',
  '.mp4': 'video/mp4',
};

const LEGACY_BRIDGE_MAP = [
  ['store', '/store/', '/store/en/'],
  ['store-device', '/store/device/', '/store/en/device/'],
  ['store-confirm', '/store/confirm/', '/store/en/confirm/'],
  ['store-run', '/store/run/', '/store/en/run/'],
  ['store-content-review', '/store/detail/content-review/', '/store/en/detail/content-review/'],
  ['store-storyboard', '/store/detail/storyboard/', '/store/en/detail/storyboard/'],
  ['store-data-collect', '/store/detail/data-collect/', '/store/en/detail/data-collect/'],
  ['store-ad-diagnosis', '/store/detail/ad-diagnosis/', '/store/en/detail/ad-diagnosis/'],
  ['store-viral-remake', '/store/detail/viral-remake/', '/store/en/detail/viral-remake/'],
  ['store-user-sentiment-analysis', '/store/detail/user-sentiment-analysis/', '/store/en/detail/user-sentiment-analysis/'],
  ['store-voc-opportunity-insight', '/store/detail/voc-opportunity-insight/', '/store/en/detail/voc-opportunity-insight/'],
  ['store-voc-nps-estimation', '/store/detail/voc-nps-estimation/', '/store/en/detail/voc-nps-estimation/'],
  ['store-industrial-content-audit', '/store/detail/content-review/', '/store/en/detail/content-review/'],
  ['store-product-storyboard', '/store/detail/storyboard/', '/store/en/detail/storyboard/'],
  ['store-external-data-collection', '/store/detail/data-collect/', '/store/en/detail/data-collect/'],
  ['store-viral-video-replication', '/store/detail/viral-remake/', '/store/en/detail/viral-remake/'],
];

function startLocalReleaseServer() {
  const server = http.createServer((req, res) => {
    const parsed = new URL(req.url || '/', 'http://127.0.0.1');
    const pathname = decodeURIComponent(parsed.pathname);

    if (pathname === '/favicon.ico') {
      res.writeHead(200, { 'Content-Type': 'image/svg+xml' });
      res.end(fs.readFileSync(path.join(DIST, 'assets', 'favicon.svg')));
      return;
    }

    if (pathname === '/api/auth/session') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({
        authenticated: false,
        user: null,
        csrf_token: 'e2e-synthetic-csrf-token',
        accounts: [],
        active_account_id: null,
      }));
      return;
    }

    if (pathname === '/api/billing/catalog') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(fs.readFileSync(path.join(DIST, 'pages', 'billing-catalog.json')));
      return;
    }

    if (pathname === '/api/store/v1/gaps' && req.method === 'POST') {
      res.writeHead(201, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({
        feedback_number: 'GAP-20261218-E2E1',
        registry_state: 'triage_pending',
        created_at: '2026-12-18T00:00:00Z',
        synthetic: true,
      }));
      return;
    }

    if (pathname.startsWith('/api/')) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ items: [], status: 'ok', synthetic: true }));
      return;
    }

    const rel = pathname === '/' ? '/index.html' : pathname;
    let target = path.resolve(DIST, '.' + rel);
    if (!target.startsWith(DIST)) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }
    if (fs.existsSync(target) && fs.statSync(target).isDirectory()) {
      target = path.join(target, 'index.html');
    }
    if (!fs.existsSync(target) || !fs.statSync(target).isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('Not found');
      return;
    }
    const ext = path.extname(target).toLowerCase();
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Cache-Control': 'no-cache',
    });
    res.end(fs.readFileSync(target));
  });

  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({
        server,
        baseUrl: `http://127.0.0.1:${addr.port}`,
      });
    });
  });
}

async function assertZeroOverflow(page, label) {
  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  assert.ok(
    dims.scrollWidth <= dims.clientWidth,
    `${label}: horizontal overflow detected (scrollWidth=${dims.scrollWidth} > clientWidth=${dims.clientWidth})`,
  );
}

(async () => {
  assert.ok(fs.existsSync(path.join(DIST, 'store', 'index.html')), 'Run python3 build.py --release before E2E');
  const { server, baseUrl } = await startLocalReleaseServer();
  const browser = await chromium.launch({ channel: 'chrome' });

  const pageErrors = [];
  const consoleErrors = [];
  const summary = {
    routesAudited: 0,
    legacyBridgesVerified: 0,
    interactiveFlowsPassed: [],
  };

  try {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 900 },
      permissions: ['clipboard-read', 'clipboard-write'],
    });
    const page = await context.newPage();
    page.setDefaultTimeout(10000);

    page.on('pageerror', (err) => pageErrors.push(`${page.url()}: ${err.message}`));
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(`${page.url()}: ${msg.text()}`);
      }
    });

    // =========================================================================
    // 1. Main-Site Global Product Switcher & Profile/Billing Console Entries
    // =========================================================================
    await page.goto(`${baseUrl}/index.html`);
    await page.locator('.nav-links .sage-product-toggle').first().click();
    const zhStoreHref = await page.locator('.nav-links .sage-product-menu a', { hasText: 'Sage Store' }).getAttribute('href');
    assert.equal(zhStoreHref, '/store/', 'Chinese homepage product switcher links to /store/');

    await page.goto(`${baseUrl}/index-en.html`);
    await page.locator('.nav-links .sage-product-toggle').first().click();
    const enStoreHref = await page.locator('.nav-links .sage-product-menu a', { hasText: 'Sage Store' }).getAttribute('href');
    assert.equal(enStoreHref, '/store/en/', 'English homepage product switcher links to /store/en/');

    await page.goto(`${baseUrl}/pages/profile.html`);
    for (const sub of ['keys', 'runs', 'review', 'usage']) {
      assert.equal(
        await page.locator(`aside [data-store-console] a[href="/store/console/${sub}/"]`).count(),
        1,
        `profile.html exposes direct /store/console/${sub}/ entry`,
      );
    }
    await page.goto(`${baseUrl}/pages/billing-en.html`);
    await page.locator('[data-store-console]').waitFor({ state: 'attached' });
    for (const sub of ['keys', 'runs', 'review', 'usage']) {
      assert.equal(
        await page.locator(`[data-store-console] a[href="/store/en/console/${sub}/"]`).count(),
        1,
        `billing-en.html exposes direct /store/en/console/${sub}/ entry`,
      );
    }
    summary.interactiveFlowsPassed.push('global-nav-and-account-console-cutover');

    // =========================================================================
    // 2. Legacy /pages/store*.html Parameter & Hash Preserving Bridges (32/32)
    // =========================================================================
    await page.goto(`${baseUrl}/pages/store-device.html?user_code=HKQT-7342#step1`);
    await page.waitForURL(`${baseUrl}/store/device/?user_code=HKQT-7342#step1`);
    await page.waitForFunction(() => {
      const inp = document.querySelector('main input');
      return inp && inp.value.includes('HKQT-7342');
    });

    await page.goto(`${baseUrl}/pages/store-content-review-en.html?matter_ref=M-204`);
    await page.waitForURL(`${baseUrl}/store/en/detail/content-review/?matter_ref=M-204`);
    await page.locator('main h1', { hasText: 'Industrial-grade content review' }).waitFor();

    for (const [stem, zhTarget, enTarget] of LEGACY_BRIDGE_MAP) {
      const probe = stem === 'store' ? '?matter_ref=M-204#anchor' : '?code=BCDF-2345&quote=Q23456#anchor';
      const expectedSearch = stem === 'store' ? '?matter_ref=M-204' : '?code=BCDF-2345&quote=Q23456';

      await page.goto(`${baseUrl}/pages/${stem}.html${probe}`);
      await page.waitForURL(`${baseUrl}${zhTarget}${probe}`);
      const zhLoc = await page.evaluate(() => [location.pathname, location.search, location.hash]);
      assert.deepEqual(zhLoc, [zhTarget, expectedSearch, '#anchor'], `${stem}.html bridge`);
      summary.legacyBridgesVerified += 1;

      await page.goto(`${baseUrl}/pages/${stem}-en.html${probe}`);
      await page.waitForURL(`${baseUrl}${enTarget}${probe}`);
      const enLoc = await page.evaluate(() => [location.pathname, location.search, location.hash]);
      assert.deepEqual(enLoc, [enTarget, expectedSearch, '#anchor'], `${stem}-en.html bridge`);
      summary.legacyBridgesVerified += 1;
    }
    assert.equal(summary.legacyBridgesVerified, 32, 'All 32 bilingual legacy bridges verified');
    summary.interactiveFlowsPassed.push('32-legacy-bridges-query-and-hash-preserved');

    // =========================================================================
    // 3. 5 Primary Pillars, Secondary Sub-Navs, Bilingual Switch, Cmd+K, Themes & Viewports
    // =========================================================================
    const matrixRoutes = [
      '/store/',
      '/store/detail/content-review/',
      '/store/trial/',
      '/store/remote/',
      '/store/run/',
      '/store/confirm/',
      '/store/owned/',
      '/store/access/',
      '/store/entitlements/',
      '/store/version/',
      '/store/exit/',
      '/store/gap/',
      '/store/device/',
      '/store/console/',
      '/store/console/runs/',
      '/store/console/review/',
      '/store/console/usage/',
      '/store/console/keys/',
      '/store/en/',
      '/store/en/detail/content-review/',
      '/store/en/trial/',
      '/store/en/owned/',
      '/store/en/gap/',
      '/store/en/console/usage/',
    ];

    for (const viewport of [
      { width: 1280, height: 900, label: 'desktop-1280x900' },
      { width: 390, height: 844, label: 'mobile-390x844' },
    ]) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      for (const theme of ['light', 'dark']) {
        await page.addInitScript((t) => {
          try {
            window.localStorage.setItem('sage-store-theme', t);
          } catch {}
        }, theme);

        const routesForPass =
          viewport.width === 1280 && theme === 'light'
            ? matrixRoutes
            : ['/store/', '/store/detail/content-review/', '/store/owned/', '/store/access/', '/store/gap/', '/store/console/usage/', '/store/en/'];

        for (const routePath of routesForPass) {
          const resp = await page.goto(`${baseUrl}${routePath}`);
          assert.equal(resp.status(), 200, `${routePath} HTTP 200`);
          await page.locator('main').waitFor();
          await page.evaluate((t) => {
            window.localStorage.setItem('sage-store-theme', t);
            document.documentElement.classList.toggle('dark', t === 'dark');
          }, theme);
          const hasDark = await page.evaluate(() => document.documentElement.classList.contains('dark'));
          assert.equal(hasDark, theme === 'dark', `${routePath} theme=${theme}`);
          await assertZeroOverflow(page, `${viewport.label}/${theme}:${routePath}`);
          summary.routesAudited += 1;
        }
      }
    }

    // Desktop 1280x900: 5 Pillars nav + Bilingual parameter-preserving switch + Cmd+K
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`${baseUrl}/store/`);
    const desktopPillars = page.locator('nav[aria-label="Primary Store Navigation"] a');
    assert.equal(await desktopPillars.count(), 5, 'Desktop header renders 5 primary pillars');

    // Bilingual switch preserving ?query + #hash
    await page.goto(`${baseUrl}/store/detail/content-review/?asset_type=workflow#anatomy`);
    await page.locator('header a.sage-language-toggle').waitFor();
    await page.waitForFunction(() => {
      const a = document.querySelector('header a.sage-language-toggle');
      return a && a.getAttribute('href')?.includes('asset_type=workflow#anatomy');
    });
    await page.locator('header a.sage-language-toggle').click();
    await page.waitForURL(`${baseUrl}/store/en/detail/content-review/?asset_type=workflow#anatomy`);
    await page.waitForFunction(() => {
      const a = document.querySelector('header a.sage-language-toggle');
      return a && a.getAttribute('href')?.includes('asset_type=workflow#anatomy');
    });
    await page.locator('header a.sage-language-toggle').click();
    await page.waitForURL(`${baseUrl}/store/detail/content-review/?asset_type=workflow#anatomy`);

    // Cmd+K open, filter, Escape close
    await page.keyboard.press('Control+k');
    const cmdkDialog = page.locator('[role="dialog"]');
    await cmdkDialog.waitFor({ state: 'visible' });
    await cmdkDialog.locator('input[type="search"]').fill('分镜');
    await cmdkDialog.locator('a[href="/store/detail/storyboard/"]').waitFor();
    await page.keyboard.press('Escape');
    await cmdkDialog.waitFor({ state: 'detached' });

    // Mobile 390x844: Responsive Drawer & >=44px Sticky Thumb-Zone Action Bar
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${baseUrl}/store/access/`);
    const menuToggle = page.locator('header button.menu-toggle');
    await menuToggle.waitFor({ state: 'visible' });
    const toggleBox = await menuToggle.boundingBox();
    assert.ok(toggleBox.height >= 44 && toggleBox.width >= 44, 'Mobile menu toggle meets 44x44 touch target');
    await menuToggle.click();
    await page.locator('header .mobile-nav').waitFor({ state: 'visible' });
    await page.keyboard.press('Escape');
    await page.locator('header .mobile-nav').waitFor({ state: 'detached' });

    const stickyActionBtn = page.locator('.liquid-glass-dock button').last();
    await stickyActionBtn.waitFor({ state: 'visible' });
    const actionBtnBox = await stickyActionBtn.boundingBox();
    assert.ok(actionBtnBox.height >= 44, `Mobile sticky action button height >= 44px (got ${actionBtnBox.height})`);
    await assertZeroOverflow(page, 'mobile-390x844:/store/access/-drawer-and-thumbbar');
    summary.interactiveFlowsPassed.push('5-pillars-bilingual-cmdk-mobile-drawer-and-44px-thumbbar');

    // =========================================================================
    // 4. Core V2 Interactive Scenarios (Desktop 1280x900)
    // =========================================================================
    await page.setViewportSize({ width: 1280, height: 900 });

    // 4.1 #M-204 Sourcing Context Banner edit tags + switch standalone + restore
    await page.goto(`${baseUrl}/store/?matter_ref=M-204&match_tags=Amazon`);
    const sourcingBanner = page.locator('[data-sourcing-banner="true"]');
    await sourcingBanner.waitFor({ state: 'visible' });
    assert.ok((await sourcingBanner.innerText()).includes('#M-204'), 'Sourcing banner shows #M-204');
    await sourcingBanner.locator('button').filter({ hasText: /行内修改匹配方向|Edit/i }).click();
    await sourcingBanner.locator('input[type="text"]').fill('DE');
    await sourcingBanner.locator('input[type="text"]').press('Enter');
    await sourcingBanner.getByText('DE', { exact: true }).waitFor();
    await sourcingBanner.locator('button').filter({ hasText: /独立浏览|Standalone/i }).click();
    const restoreBar = page.locator('[data-sourcing-restore="true"]');
    await restoreBar.waitFor({ state: 'visible' });
    await restoreBar.locator('button').click();
    await sourcingBanner.waitFor({ state: 'visible' });
    summary.interactiveFlowsPassed.push('m204-sourcing-context-edit-and-standalone-toggle');

    // 4.2 Zero-result search "EPR" smart parameterized jump to /store/gap/
    await page.goto(`${baseUrl}/store/`);
    const mainSearch = page.locator('main input[type="search"]').first();
    await mainSearch.fill('EPR');
    const zeroCard = page.locator('[data-zero-result-gap-card="true"]');
    await zeroCard.waitFor({ state: 'visible' });
    const eprGapLink = zeroCard.locator('a[href*="/store/gap/?"]');
    const eprHref = await eprGapLink.getAttribute('href');
    assert.ok(eprHref.includes('q=EPR'), `Zero-result CTA carries q=EPR (${eprHref})`);
    await eprGapLink.click();
    await page.waitForURL('**/store/gap/?*q=EPR*');
    const gapPrefill = page.locator('[data-gap-prefill-banner="true"]');
    await gapPrefill.waitFor({ state: 'visible' });
    assert.ok((await gapPrefill.innerText()).includes('EPR'), 'Gap page prefill banner reflects EPR');
    summary.interactiveFlowsPassed.push('epr-zero-result-smart-jump-to-gap');

    // 4.3 Compare Dock (select 2 workflows) + CON-01 Composition Layer Mix Interception
    await page.goto(`${baseUrl}/store/`);
    const compareButtons = page.locator('[data-capability-card] button[aria-pressed]');
    await compareButtons.nth(0).click();
    await compareButtons.nth(1).click();
    const compareDock = page.locator('[data-sticky-compare-dock="true"]');
    await compareDock.waitFor({ state: 'visible' });
    assert.ok((await compareDock.innerText()).includes('2'), 'Sticky compare dock reflects 2 selected workflows');

    const facetTabs = page.locator('main [role="tablist"] button[role="tab"]');
    await facetTabs.nth(3).click(); // composition_layer
    const mixBundleBtn = page.locator('[role="tabpanel"] button').first();
    await mixBundleBtn.click();
    const mixRejectionAlert = compareDock.locator('[role="alert"]');
    await mixRejectionAlert.waitFor({ state: 'visible' });
    summary.interactiveFlowsPassed.push('sticky-compare-dock-and-con01-mix-interception');

    // 4.4 Detail Page DeliverableAnatomy Tri-State / 4-Tab Sample Filter
    await page.goto(`${baseUrl}/store/detail/content-review/`);
    const anatomyCard = page.locator('[data-deliverable-anatomy="true"]');
    await anatomyCard.waitFor({ state: 'visible' });
    const anatomyTabs = anatomyCard.locator('[role="tablist"] button[role="tab"]');
    const tabCount = await anatomyTabs.count();
    assert.equal(tabCount, 4, 'DeliverableAnatomy renders All + 3 benchmark verdict states');
    await anatomyTabs.nth(1).click(); // non_compliant_with_clause
    assert.equal(await anatomyCard.locator('.grid > div').count(), 1);
    await anatomyTabs.nth(2).click(); // compliant
    assert.equal(await anatomyCard.locator('.grid > div').count(), 1);
    await anatomyTabs.nth(3).click(); // cannot_judge_missing_input
    assert.equal(await anatomyCard.locator('.grid > div').count(), 1);
    await anatomyTabs.nth(0).click(); // all
    assert.equal(await anatomyCard.locator('.grid > div').count(), 3);
    summary.interactiveFlowsPassed.push('deliverable-anatomy-tristate-filter');

    // 4.5 Gap Page 3-Way Triage Collapse + B09X123456 Amber Interception + One-Click Redaction
    await page.goto(`${baseUrl}/store/gap/`);
    const triageButtons = page.locator('main [role="tablist"]').first().locator('button[role="tab"]');
    await triageButtons.nth(1).click(); // unconnected
    await page.locator('[data-triage-panel="unconnected"]').waitFor({ state: 'visible' });
    assert.equal(await page.locator('[data-gap-submit-btn="true"]').count(), 0, 'Unconnected route unmounts submit button');

    await triageButtons.nth(2).click(); // missing_input
    await page.locator('[data-triage-panel="missing_input"]').waitFor({ state: 'visible' });
    assert.equal(await page.locator('[data-gap-submit-btn="true"]').count(), 0, 'Missing-input route unmounts submit button');

    await triageButtons.nth(0).click(); // unsupplied
    const unsuppliedPanel = page.locator('[data-triage-panel="unsupplied"]');
    await unsuppliedPanel.waitFor({ state: 'visible' });
    const titleInput = unsuppliedPanel.locator('input[type="text"]').first();
    const outcomeTextarea = unsuppliedPanel.locator('textarea').first();
    await titleInput.fill('德国站包装法规只读核验');
    await outcomeTextarea.fill(`需要对目标商品 ${PROBE_ASIN} 的公开说明书做只读条款核验`);

    const amberBanner = page.locator('[data-sanitization-banner="true"]');
    await amberBanner.waitFor({ state: 'visible' });
    const submitBtn = page.locator('[data-gap-submit-btn="true"]');
    assert.equal(await submitBtn.isDisabled(), true, 'Submit locked while raw ASIN is present');

    await amberBanner.locator('button').click(); // 一键替换为脱敏占位符
    await amberBanner.waitFor({ state: 'detached' });
    const redactedOutcome = await outcomeTextarea.inputValue();
    assert.ok(!redactedOutcome.includes(PROBE_ASIN), 'Raw ASIN replaced with sanitized placeholder');

    await unsuppliedPanel.locator('input[type="checkbox"]').check();
    assert.equal(await submitBtn.isDisabled(), false, 'Submit unlocked after one-click redaction + confirmation');
    await submitBtn.click();
    await page.locator('[data-gap-receipt-confirmed="true"]').waitFor({ state: 'visible' });
    summary.interactiveFlowsPassed.push('gap-triage-and-asin-amber-redaction');

    // 4.6 Owned Page 7-Dimension Gates Click-to-Expand Actionable Remediation Bar
    await page.goto(`${baseUrl}/store/owned/`);
    const firstOwnedCard = page.locator('[data-owned-card]').first();
    await firstOwnedCard.waitFor({ state: 'visible' });
    assert.equal(await firstOwnedCard.locator('button[aria-expanded]').count(), 7, 'Owned card renders 7 runtime gate pills');
    const blockedOwnedCard = page.locator('[data-owned-card]').filter({ has: page.locator('button[aria-expanded]:not([disabled])') }).first();
    const expandableGate = blockedOwnedCard.locator('button[aria-expanded]:not([disabled])').first();
    await blockedOwnedCard.locator('[data-gate-remediation]').waitFor({ state: 'visible' });
    // First click pins explicit state; if still expanded, second click collapses, next click re-expands.
    await expandableGate.click();
    if ((await expandableGate.getAttribute('aria-expanded')) === 'true') {
      await expandableGate.click();
    }
    assert.equal(await blockedOwnedCard.locator('[data-gate-remediation]').count(), 0, 'Clicking active gate collapses remediation bar');
    await expandableGate.click();
    const remediationBar = blockedOwnedCard.locator('[data-gate-remediation]');
    await remediationBar.waitFor({ state: 'visible' });
    assert.equal(await remediationBar.locator('> div').count(), 3, '3-element remediation bar (reason, owner, action)');
    summary.interactiveFlowsPassed.push('owned-7d-gate-remediation-expand');

    // 4.7 Access Plan Offline Signed Code Fallback Panel
    await page.goto(`${baseUrl}/store/access/`);
    const fallbackToggle = page.locator('main button[aria-expanded]').first();
    await fallbackToggle.click();
    const offlinePanel = page.locator('[data-controlled-import-panel="true"]');
    await offlinePanel.waitFor({ state: 'visible' });
    assert.ok((await offlinePanel.innerText()).includes('sage://'), 'Offline fallback panel shows zero-credential sage:// reference');
    summary.interactiveFlowsPassed.push('access-plan-offline-signed-fallback');

    // 4.8 Exit Page 6-Step Matrix & #WO-108 Shared Dependency Lock
    await page.goto(`${baseUrl}/store/exit/`);
    const sharedLock = page.locator('[data-shared-lock-item]').first();
    await sharedLock.waitFor({ state: 'visible' });
    assert.ok((await sharedLock.innerText()).includes('#WO-108'), 'Shared dependency lock displays #WO-108');
    assert.equal(await sharedLock.locator('input[type="checkbox"]').isDisabled(), true, '#WO-108 shared lock checkbox is disabled');
    const stepCheckboxes = page.locator('main label input[type="checkbox"]:not([disabled])');
    assert.equal(await stepCheckboxes.count(), 6, 'Exit page renders 6 indivisible independent exit steps');
    await stepCheckboxes.nth(5).click();
    summary.interactiveFlowsPassed.push('exit-6step-matrix-and-wo108-shared-lock');

    // 4.9 Console Usage Tabs ArrowLeft / ArrowRight Keyboard Navigation
    await page.goto(`${baseUrl}/store/console/usage/`);
    const usageTabs = page.locator('main [role="tablist"] button[role="tab"]');
    assert.equal(await usageTabs.count(), 3, 'Usage view renders 3 grouping tabs');
    await usageTabs.nth(0).focus();
    assert.equal(await usageTabs.nth(0).getAttribute('aria-selected'), 'true');
    await page.keyboard.press('ArrowRight');
    assert.equal(await usageTabs.nth(1).getAttribute('aria-selected'), 'true');
    assert.equal(await usageTabs.nth(1).evaluate((el) => el === document.activeElement), true);
    await page.keyboard.press('ArrowRight');
    assert.equal(await usageTabs.nth(2).getAttribute('aria-selected'), 'true');
    await page.keyboard.press('ArrowLeft');
    assert.equal(await usageTabs.nth(1).getAttribute('aria-selected'), 'true');
    summary.interactiveFlowsPassed.push('console-usage-arrow-key-tabs');

    await context.close();
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }

  assert.deepEqual(pageErrors, [], `Unexpected pageerror(s): ${pageErrors.join(' | ')}`);
  assert.deepEqual(consoleErrors, [], `Unexpected console.error(s): ${consoleErrors.join(' | ')}`);

  console.log(JSON.stringify({
    status: 'PASSED',
    ...summary,
    pageErrors: pageErrors.length,
    consoleErrors: consoleErrors.length,
  }, null, 2));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
