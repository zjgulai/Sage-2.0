const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const os = require('node:os');
const path = require('node:path');

const read = name => fs.readFileSync(new URL('../' + name, 'file://' + __filename), 'utf8');
const repoRoot = path.resolve(__dirname, '..');

// 1. Docs v2 bilingual corpus parity (SAGE_DOCS_V2 vs SAGE_DOCS_EN_V2).
const zhDocsCtx = {window: {}};
vm.runInNewContext(read('src/pages/docs-articles-v2.js'), zhDocsCtx, {filename: 'docs-articles-v2.js'});
const zh = zhDocsCtx.window.SAGE_DOCS_V2;
const enDocsCtx = {window: {}};
vm.runInNewContext(read('src/pages/docs-articles-en-v2.js'), enDocsCtx, {filename: 'docs-articles-en-v2.js'});
const en = enDocsCtx.window.SAGE_DOCS_EN_V2;
assert.ok(Array.isArray(zh) && zh.length >= 38, `Expected at least 38 ZH v2 docs articles, got ${zh && zh.length}`);
assert.equal(en.length, zh.length, 'SAGE_DOCS_EN_V2 and SAGE_DOCS_V2 must have equal article counts');
assert.equal(JSON.stringify(en.map(item => item[0])), JSON.stringify(zh.map(item => item[0])), 'Docs v2 slug arrays must match 1:1');
const chapterCount = new Set(zh.map(item => item[1])).size;
assert.equal(new Set(en.map(item => item[1])).size, chapterCount, 'Docs v2 unique chapter count must match');
for (let i = 0; i < zh.length; i++) {
  const slug = zh[i][0];
  assert.equal(en[i][4].length, zh[i][4].length, `${slug}: section count mismatch`);
  for (let j = 0; j < zh[i][4].length; j++) {
    assert.equal(en[i][4][j].length, zh[i][4][j].length, `${slug} section ${j}: block count mismatch`);
    for (let k = 1; k < zh[i][4][j].length; k++) {
      const zb = zh[i][4][j][k];
      const eb = en[i][4][j][k];
      assert.equal(typeof eb, typeof zb, `${slug} section ${j} block ${k}: type mismatch`);
      if (zb && typeof zb === 'object') {
        assert.equal(Boolean(eb.list), Boolean(zb.list), `${slug} section ${j} block ${k}: list presence mismatch`);
        if (zb.list) assert.equal(eb.list.length, zb.list.length, `${slug} section ${j} block ${k}: list length mismatch`);
        assert.equal(Boolean(eb.table), Boolean(zb.table), `${slug} section ${j} block ${k}: table presence mismatch`);
        if (zb.table) {
          assert.equal(eb.table.headers.length, zb.table.headers.length, `${slug} section ${j} block ${k}: table header count mismatch`);
          assert.equal(eb.table.rows.length, zb.table.rows.length, `${slug} section ${j} block ${k}: table row count mismatch`);
          for (let r = 0; r < zb.table.rows.length; r++) {
            assert.equal(eb.table.rows[r].length, zb.table.rows[r].length, `${slug} section ${j} block ${k} row ${r}: cell count mismatch`);
          }
        }
      }
    }
  }
  assert.ok(!/[\u4e00-\u9fff]/.test(JSON.stringify(en[i])), `${slug}: SAGE_DOCS_EN_V2 must contain no Chinese text`);
}
assert.ok(read('pages/docs-en.html').includes('src="docs-articles-en-v2.js?v='), 'pages/docs-en.html must load versioned docs-articles-en-v2.js');

// 2. All 13 redesigned English v2 pages share the unified v2 shell (Layer B adds homepage-v2-account.css).
const v2Pages = ['team', 'enterprise', 'docs', 'pricing', 'download', 'privacy', 'terms', 'auth', 'billing', 'checkout', 'profile', 'notifications', 'trial'];
const layerBPages = new Set(['auth', 'privacy', 'terms', 'billing', 'checkout', 'profile', 'notifications', 'trial']);
for (const name of v2Pages) {
  const page = read('pages/' + name + '-en.html');
  assert.ok(page.includes('lang="en"'), `${name}-en.html must set lang="en"`);
  assert.ok(page.includes('data-sage-v2-page='), `${name}-en.html must declare data-sage-v2-page`);
  assert.ok(page.includes('homepage-v2-pages.css'), `${name}-en.html must load homepage-v2-pages.css`);
  assert.ok(page.includes('homepage-v2-shell.js'), `${name}-en.html must load homepage-v2-shell.js`);
  assert.ok(!page.includes('class="r-nav"'), `${name}-en.html must not keep legacy r-nav`);
  assert.ok(!page.includes('class="cp-nav"'), `${name}-en.html must not keep legacy cp-nav`);
  if (layerBPages.has(name)) {
    assert.ok(page.includes('homepage-v2-account.css'), `${name}-en.html must load homepage-v2-account.css`);
  }
}

// 3. Full syntax & visible-DOM audit across index-en.html and every built pages/*-en.html.
const englishPages = [
  'index-en.html',
  ...fs.readdirSync(path.join(repoRoot, 'pages')).filter(n => n.endsWith('-en.html')).sort().map(n => 'pages/' + n),
];
const tmpScript = path.join(os.tmpdir(), `sage-inline-audit-${process.pid}.js`);
let inlineChecked = 0;
try {
  for (const file of englishPages) {
    const abs = path.join(repoRoot, file);
    assert.ok(fs.existsSync(abs), `Missing English build page: ${file}`);
    const html = fs.readFileSync(abs, 'utf8');
    for (const [, attrs, body] of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
      if (/\bsrc\s*=/i.test(attrs) || !body.trim()) continue;
      const typeMatch = attrs.match(/\btype\s*=\s*["']?([^"'\s>]+)/i);
      const scriptType = typeMatch ? typeMatch[1].toLowerCase() : '';
      if (scriptType === 'application/ld+json' || scriptType === 'application/json') {
        try { JSON.parse(body); }
        catch (error) { assert.fail(`${file}: inline <script type="${scriptType}"> failed JSON.parse: ${error.message}`); }
        continue;
      }
      if (scriptType && !['text/javascript', 'application/javascript', 'module'].includes(scriptType)) continue;
      fs.writeFileSync(tmpScript, body, 'utf8');
      try { execFileSync(process.execPath, ['--check', tmpScript], {stdio: 'pipe'}); }
      catch (error) {
        assert.fail(`${file}: inline <script> failed node --check: ${String(error.stderr || error.message).split('\n').slice(0, 2).join(' ')}`);
      }
      inlineChecked++;
    }
    const visible = html
      .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, ' ')
      .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, ' ')
      .replace(/<!--[\s\S]*?-->/g, ' ')
      .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\bdata-fallback-lang\s*=\s*["']zh["'][^>]*>[\s\S]*?<\/\1>/gi, ' ')
      .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/\1>/gi, ' ')
      .replace(/<[^>]+>/g, ' ')
      .replace(/&[a-z#0-9]+;/gi, ' ');
    const mixed = visible.match(/[A-Za-z][\u4e00-\u9fff]|[\u4e00-\u9fff][A-Za-z]/);
    assert.equal(mixed, null, `${file}: visible DOM contains mixed Chinese-English gibberish: ${mixed && mixed[0]}`);
    const hanzi = visible.match(/[\u4e00-\u9fff]+/);
    assert.equal(hanzi, null, `${file}: visible DOM contains residual Chinese text: ${hanzi && hanzi[0]}`);
    for (const bad of ['You的出海', '按Results付费']) {
      assert.ok(!html.includes(bad), `${file}: residual corrupted localization ${bad}`);
    }
    const collapsed = [...html.matchAll(/\ben\s*\?\s*(['"])(.*?)\1\s*:\s*\1\2\1/g)].map(m => m[0]);
    assert.equal(collapsed.length, 0, `${file}: collapsed bilingual ternary: ${collapsed.slice(0, 3).join(', ')}`);
  }
} finally {
  fs.rmSync(tmpScript, {force: true});
}

const indexEnSize = fs.statSync(path.join(repoRoot, 'index-en.html')).size;
assert.ok(indexEnSize < 600 * 1024, `index-en.html must stay under 600KB, got ${indexEnSize} bytes`);

// 4. Return URLs & neutral noscript checks on English account/commerce pages.
const trialEn = read('pages/trial-en.html');
assert.ok(/href="(?:\/pages\/)?auth-en\.html\?return=%2Fpages%2Ftrial-en\.html"/.test(trialEn), 'trial-en.html must return to English trial page');
assert.ok(!trialEn.includes('return=%2Fpages%2Ftrial.html'), 'trial-en.html must not return to Chinese trial page');
assert.ok(trialEn.includes('Enable JavaScript to view trial details and availability.'), 'trial-en.html noscript must use neutral English copy');
assert.ok(!trialEn.includes('查看体验说明.') && !trialEn.includes('真实任务尚未开放'), 'trial-en.html must not keep corrupted or stale fallback copy');
for (const name of ['profile', 'notifications']) {
  const page = read(`pages/${name}-en.html`);
  assert.ok(page.includes('return=%2Fpages%2Fprofile-en.html'), `${name}-en.html must return to English profile page`);
  assert.ok(!page.includes('return=%2Fpages%2Fprofile.html'), `${name}-en.html must not return to Chinese profile page`);
}
for (const [name, bad, good] of [
  ['pricing', 'Payments are not available', 'Enable JavaScript to view plans and current availability.'],
  ['checkout', 'Payments are not available', 'Enable JavaScript to view plans, prices and current availability.'],
  ['trial', 'Live tasks are not available', 'Enable JavaScript to view trial details and availability.'],
]) {
  const page = read(`pages/${name}-en.html`);
  assert.ok(page.includes(good), `${name}-en.html noscript must use neutral availability copy`);
  assert.ok(!page.includes(bad), `${name}-en.html must not keep stale noscript copy`);
}

// 5. STORE-08: Next.js English homepage inline scripts, English catalog, and v2 shell EN runtime must be clean.
const collectStrings = (value, out = []) => {
  if (typeof value === 'string') out.push(value);
  else if (Array.isArray(value)) value.forEach(item => collectStrings(item, out));
  else if (value && typeof value === 'object') Object.values(value).forEach(item => collectStrings(item, out));
  return out;
};
const assertNoHanzi = (strings, label) => {
  for (const text of strings) {
    assert.ok(!/[\u4e00-\u9fff]/.test(text), `${label} contains Chinese: ${String(text).slice(0, 80)}`);
  }
};
const indexHtml = read('index-en.html');
assert.ok(indexHtml.includes('/_next/static/'), 'index-en.html must use Next.js static export assets');
const inlineScriptBodies = [...indexHtml.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)]
  .filter(([, attrs, body]) => !/\bsrc\s*=/i.test(attrs) && body.trim())
  .map(match => match[2]);
assert.ok(inlineScriptBodies.length > 0, 'index-en.html must contain Next.js inline flight scripts');
const indexInlineWithoutLegal = inlineScriptBodies
  .join('\n')
  .replace(/深圳市众妙之门科技有限公司|粤ICP备2026173751号/g, '');
assert.ok(!/[\u4e00-\u9fff]/.test(indexInlineWithoutLegal), 'index-en.html inline catalog must contain no Chinese text');

const externalCatalogContext = {window: {}};
vm.runInNewContext(read('pages/catalog-data-en.js'), externalCatalogContext, {filename: 'catalog-data-en.js'});
const externalCatalog = externalCatalogContext.window.SAGE_CATALOG;
assert.equal(externalCatalog.people.length, 50);
assert.equal(externalCatalog.scenes.length, 10);
const catalogStrings = collectStrings(externalCatalog);
assertNoHanzi(catalogStrings, 'pages/catalog-data-en.js');

class AuditElement {
  constructor(selector = '') {
    this.selector = selector;
    this.children = [];
    this.style = {setProperty() {}};
    this.dataset = {};
    this.attrs = {};
    this.classList = {add() {}, remove() {}, contains() { return false; }, toggle() {}};
    this.listeners = {};
    this._text = '';
    this._html = '';
    this.hidden = false;
  }
  set textContent(value) { this._text = String(value); }
  get textContent() { return this._text; }
  set innerHTML(value) { this._html = String(value); }
  get innerHTML() { return this._html; }
  set className(value) { this._className = value; }
  get className() { return this._className || ''; }
  append(...nodes) { this.children.push(...nodes); }
  appendChild(node) { this.children.push(node); return node; }
  prepend(...nodes) { this.children.unshift(...nodes); }
  addEventListener(type, handler) { this.listeners[type] = handler; }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  hasAttribute(name) { return name in this.attrs; }
  toggleAttribute(name, force) { if (force === false) delete this.attrs[name]; else this.attrs[name] = ''; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  closest() { return null; }
  contains() { return false; }
  getBoundingClientRect() { return {left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0}; }
  focus() {}
  remove() {}
}

// Execute homepage-v2-shell.js in a minimal DOM shim with lang="en" and verify rendered header & footer.
const shellHeader = new AuditElement('#sage-shell-header');
const shellFooter = new AuditElement('#sage-shell-footer');
const shellBody = new AuditElement('body');
shellBody.setAttribute('data-sage-v2-page', 'team');
shellBody.setAttribute('data-nav-active', 'team');
const shellElements = {
  'sage-shell-header': shellHeader,
  'sage-shell-footer': shellFooter,
};
const shellDocument = {
  readyState: 'complete',
  documentElement: {lang: 'en'},
  body: shellBody,
  getElementById(id) { return shellElements[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement(tag) { return new AuditElement(tag); },
  addEventListener() {},
  removeEventListener() {},
};
const shellWindow = {
  location: {pathname: '/pages/team-en.html', search: '', hash: ''},
  scrollY: 0,
  innerWidth: 1280,
  innerHeight: 800,
  matchMedia: () => ({matches: false, addEventListener() {}, removeEventListener() {}}),
  addEventListener() {},
  removeEventListener() {},
  dispatchEvent() {},
};
vm.runInNewContext(read('src/pages/homepage-v2-shell.js'), {
  window: shellWindow,
  document: shellDocument,
  location: shellWindow.location,
  fetch: () => Promise.resolve({ok: false, headers: {get: () => ''}}),
  CustomEvent: class { constructor(type, opts) { this.type = type; this.detail = opts && opts.detail; } },
  AbortSignal: {timeout: () => undefined},
  requestAnimationFrame: () => 1,
  cancelAnimationFrame: () => {},
  setTimeout: () => 1,
  clearTimeout: () => {},
  console, Math, Date, Number, String, Array, Object, Boolean, Error, JSON, RegExp, encodeURIComponent, URL, Promise,
}, {filename: 'homepage-v2-shell.js'});

assert.ok(shellHeader.innerHTML.length > 0, 'homepage-v2-shell.js must render #sage-shell-header in EN');
assert.ok(shellFooter.innerHTML.length > 0, 'homepage-v2-shell.js must render #sage-shell-footer in EN');
const stripZhLegalAndSwitch = html => html
  .replace(/<span\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/span>/gi, ' ')
  .replace(/<a\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/a>/gi, ' ')
  .replace(/aria-label="切换为中文"/g, ' ');
const shellRendered = stripZhLegalAndSwitch(shellHeader.innerHTML + '\n' + shellFooter.innerHTML);
assert.ok(!/[\u4e00-\u9fff]/.test(shellRendered), 'homepage-v2-shell.js EN header/footer must contain no Chinese text');
const shellVisible = shellRendered.replace(/<[^>]+>/g, ' ').replace(/&[a-z#0-9]+;/gi, ' ');
assert.equal(shellVisible.match(/[A-Za-z][\u4e00-\u9fff]|[\u4e00-\u9fff][A-Za-z]/), null, 'homepage-v2-shell.js EN header/footer must contain no mixed CJK-Latin');
const skipLink = shellBody.children[0];
assert.ok(skipLink && skipLink.textContent === 'Skip to main content', 'homepage-v2-shell.js EN skip link must be English');

// STORE-08: ai-team-en.js fallback must be English when the English catalog is unavailable.
const staffDirectory = new AuditElement('#at-staff-directory');
vm.runInNewContext(read('pages/ai-team-en.js'), {
  window: {SAGE_CATALOG: null},
  document: {
    documentElement: {lang: 'en'},
    querySelector: selector => (selector === '#at-staff-directory' ? staffDirectory : null),
    querySelectorAll: () => [],
    createElement: () => new AuditElement(),
  },
  matchMedia: () => ({matches: false, addEventListener() {}}),
}, {filename: 'ai-team-en.js'});
assert.equal(staffDirectory.textContent, 'Digital employee directory failed to load. Refresh to retry.');
assertNoHanzi([staffDirectory.textContent], 'pages/ai-team-en.js fallback');

// Auth-2b: Privacy policy sources must disclose first-time desktop sign-in provisioning with no Chinese leakage in EN.
const privacyZhSrc = read('src/legal/privacy.zh.html');
const privacyEnSrc = read('src/legal/privacy.en.html');
const privacyZhSignIn = privacyZhSrc.match(/<h3>3\. 注册与登录<\/h3>\s*<ul>([\s\S]*?)<\/ul>/);
assert.ok(privacyZhSignIn, 'src/legal/privacy.zh.html must keep section 3. 注册与登录 list');
assert.ok(
  privacyZhSignIn[1].includes('桌面端首次登录自动建档')
    && privacyZhSignIn[1].includes('Sage.app')
    && privacyZhSignIn[1].includes('官网浏览器完成验证激活'),
  'src/legal/privacy.zh.html must include first-time desktop sign-in provisioning disclosure',
);
const privacyEnSignIn = privacyEnSrc.match(/<h3>2\.3 Registration and sign-in<\/h3>\s*<ul>([\s\S]*?)<\/ul>/);
assert.ok(privacyEnSignIn, 'src/legal/privacy.en.html must keep section 2.3 Registration and sign-in list');
assert.ok(
  privacyEnSignIn[1].includes('First-time desktop sign-in provisioning')
    && privacyEnSignIn[1].includes('Sage.app')
    && privacyEnSignIn[1].includes('complete verification in your web browser'),
  'src/legal/privacy.en.html must include first-time desktop sign-in provisioning disclosure',
);
assert.ok(!/[\u4e00-\u9fff]/.test(privacyEnSignIn[1]), 'src/legal/privacy.en.html section 2.3 must contain no Chinese text');
const privacyEnVisible = privacyEnSrc
  .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/\1>/gi, ' ')
  .replace(/<[^>]+>/g, ' ');
const privacyEnHanzi = privacyEnVisible.match(/[\u4e00-\u9fff]+/);
assert.equal(privacyEnHanzi, null, `src/legal/privacy.en.html contains unexpected Chinese text: ${privacyEnHanzi && privacyEnHanzi[0]}`);

console.log(`Bilingual content contracts passed: ${zh.length} matching v2 articles, section/block/list/table parity, ${chapterCount} chapters, ${v2Pages.length} v2 EN pages, ${englishPages.length} English pages, ${inlineChecked} inline scripts node --check OK, index-en.html ${indexEnSize} bytes, return URLs and neutral noscripts verified, catalog JSON ${catalogStrings.length} strings and v2 shell EN DOM verified, privacy source disclosures verified`);
