/* Static build/catalog contract audit. Browser evidence is recorded separately. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {createHash} = require('node:crypto');

const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, name), 'utf8');
const BAD_ENTITY = '众' + '智之门';
const LEGAL_ENTITY = '深圳市众妙之门科技有限公司';
const ICP_LICENSE = '粤ICP备2026173751号';

// 1. Homepage (Next.js static export: index.html & index-en.html) contracts.
for (const home of ['index.html', 'index-en.html']) {
  const size = fs.statSync(path.join(root, home)).size;
  assert.ok(size < 600 * 1024, `${home}: must stay under 600KB, got ${size} bytes`);
  const html = read(home);
  assert.ok(html.includes('/_next/static/'), `${home}: must reference Next.js static export assets`);
  assert.ok(html.includes(LEGAL_ENTITY), `${home}: missing legal entity`);
  assert.ok(html.includes(ICP_LICENSE), `${home}: missing ICP license`);
  assert.ok(html.includes('/assets/brand/sage-logo-website.svg'), `${home}: missing brand website logo`);
  assert.ok(!html.includes(BAD_ENTITY), `${home}: forbidden wrong entity name`);
  assert.ok(!html.includes('lillian-maker.github.io'), `${home}: forbidden GitHub Pages reference`);
  assert.ok(
    !/(?:fonts\.googleapis\.com|fonts\.gstatic\.com|next\/font\/google)/i.test(html),
    `${home}: must not depend on Google Fonts`,
  );
  for (const [anchor] of html.matchAll(/<a\b[^>]*href="\/store\/[^"]*"[^>]*>/gi)) {
    assert.ok(!/\baria-disabled\s*=/i.test(anchor), `${home}: Sage Store link must not carry aria-disabled`);
  }
}

// 2. Shared v2 subpage shell (homepage-v2-shell.js) and site-shell.js security/switcher helpers.
const v2Shell = read('src/pages/homepage-v2-shell.js');
for (const token of ['/api/consultations', 'Idempotency-Key', 'receipt_id', '/api/auth/session', '/api/auth/logout']) {
  assert.ok(v2Shell.includes(token), `src/pages/homepage-v2-shell.js: missing ${token}`);
}
assert.ok(
  v2Shell.includes('function storeHref()') && v2Shell.includes('"/store/en/"') && v2Shell.includes('"/store/"'),
  'src/pages/homepage-v2-shell.js: storeHref() must route to /store/ and /store/en/',
);
const v2StoreAnchors = [...v2Shell.matchAll(/<a\b[^>]*storeUrl[^>]*>/g)].map(m => m[0]);
assert.ok(v2StoreAnchors.length >= 1, 'src/pages/homepage-v2-shell.js: must render Sage Store link');
for (const anchor of v2StoreAnchors) {
  assert.ok(!anchor.includes('aria-disabled'), 'src/pages/homepage-v2-shell.js: Sage Store link must not carry aria-disabled');
}

const shell = read('src/pages/site-shell.js');
for (const token of [
  'window.sagePasswordError',
  'window.sageConfirmSensitive',
  'window.sageRegisterPasskey',
  'window.sageConfirmPasskey',
  'productSwitchers()',
]) {
  assert.ok(shell.includes(token), `src/pages/site-shell.js: missing ${token}`);
}
assert.ok(shell.includes("window.addEventListener('sage:session'"));
assert.ok(shell.includes('function productSwitchers()') && shell.includes('aria-current="true"'), 'Product switcher contract');
assert.ok(shell.includes("pageURL('store')") && shell.includes("document.body.classList.contains('store')"), 'Sage Store switcher contract');
assert.ok(!shell.includes('即将上线') || !shell.includes('Sage Store'), 'No launch badge on the Sage Store switcher item');

// 3. Catalog & 50 unique WebP portraits (AGT-*.webp) across 8 domains and 10 scenes x 5 stages.
const catalogCtx = {window: {}};
vm.runInNewContext(read('src/pages/catalog-data.js'), catalogCtx, {filename: 'catalog-data.js'});
const catalog = catalogCtx.window.SAGE_CATALOG;
assert.equal(catalog.people.length, 50);
assert.equal(new Set(catalog.people.map(p => p.id)).size, 50);
assert.equal(catalog.domains.length, 8);
assert.equal(catalog.scenes.length, 10);
const ids = new Set(catalog.people.map(p => p.id));
const portraitFiles = new Set();
let stages = 0;
for (const person of catalog.people) {
  assert.ok(catalog.domains.includes(person.domain), `Unknown domain for ${person.id}`);
  const cleanAvatar = person.avatar.split(/[?#]/)[0];
  assert.match(cleanAvatar, /assets\/people\/AGT-\d+\.webp$/, `${person.id}: portrait must use assets/people/AGT-*.webp`);
  const filename = path.resolve(root, 'pages', cleanAvatar);
  portraitFiles.add(filename);
  const image = fs.readFileSync(filename);
  assert.equal(image.toString('ascii', 0, 4), 'RIFF', person.id);
  assert.equal(image.toString('ascii', 8, 12), 'WEBP', person.id);
  assert.ok(person.name && person.role && person.output, `${person.id}: missing metadata`);
}
assert.equal(portraitFiles.size, 50, 'All 50 catalog portraits must be unique files');
for (const scene of catalog.scenes) {
  assert.equal(scene.team.length, 5, scene.id);
  assert.ok(ids.has(scene.owner), `${scene.id}: unknown owner ${scene.owner}`);
  for (const stage of scene.team) {
    stages++;
    assert.ok(stage.label && stage.accept, `${scene.id}: missing stage label/accept`);
    for (const id of [stage.lead, ...stage.contributors, ...stage.assurance]) {
      assert.ok(ids.has(id), `${scene.id}: unknown role ${id}`);
    }
  }
}

// 4. STORE-38: canonical 53-seat / 102-blueprint copy on team.html.
for (const teamFile of ['src/pages/team.html', 'pages/team.html']) {
  const teamHtml = read(teamFile);
  assert.ok(teamHtml.includes('当前开放 53 席岗位专家，覆盖出海经营全链路'), `${teamFile}: STORE-38 canonical 53-seat copy required`);
  assert.ok(teamHtml.includes('102 席扩编蓝图'), `${teamFile}: canonical 102-seat blueprint copy required`);
}

// 5. Docs v2 corpus & static noscript documentation catalog.
const docsCtx = {window: {}};
vm.runInNewContext(read('src/pages/docs-articles-v2.js'), docsCtx, {filename: 'docs-articles-v2.js'});
const docsV2 = docsCtx.window.SAGE_DOCS_V2;
const slugs = docsV2.map(item => item[0]);
assert.ok(slugs.length >= 38, `Expected at least 38 v2 docs articles, got ${slugs.length}`);
assert.equal(slugs.length, new Set(slugs).size, 'Docs v2 slugs must be unique');
for (const slug of [
  'what-is-sage', 'desktop-install', 'employees', 'approval',
  'gmv-growth', 'new-product', 'supply-delivery', 'market-entry',
  'customer-journey', 'brand-social', 'data-tools', 'major-events',
  'business-review', 'sage-store-api',
]) {
  assert.ok(slugs.includes(slug), `Missing canonical v2 docs slug: ${slug}`);
}
for (const docsFile of ['pages/docs.html', 'pages/docs-en.html']) {
  assert.ok(read(docsFile).includes('docs-noscript-catalog'), `${docsFile}: missing static <noscript> documentation catalog`);
}

// 6. All 13 v2 subpage pairs (26 routes): shell, legal/ICP, clean assets, SHA-256 versioning, unique IDs, valid links.
const v2Routes = ['team', 'enterprise', 'docs', 'pricing', 'download', 'privacy', 'terms', 'auth', 'billing', 'checkout', 'profile', 'notifications', 'trial'];
const layerBRoutes = new Set(['auth', 'privacy', 'terms', 'billing', 'checkout', 'profile', 'notifications', 'trial']);
const sharedRoutes = v2Routes.flatMap(name => [name, name + '-en']);
for (const route of sharedRoutes) {
  const name = route.replace(/-en$/, '');
  const built = read(`pages/${route}.html`);
  assert.ok(built.includes('data-sage-v2-page='), `${route}: missing data-sage-v2-page`);
  assert.ok(built.includes('homepage-v2-pages.css?v='), `${route}: missing versioned homepage-v2-pages.css`);
  assert.ok(built.includes('homepage-v2-shell.js?v='), `${route}: missing versioned homepage-v2-shell.js`);
  assert.ok(built.includes(LEGAL_ENTITY), `${route}: missing legal entity`);
  assert.ok(built.includes(ICP_LICENSE), `${route}: missing ICP license`);
  assert.ok(!/(?:fonts\.googleapis\.com|fonts\.gstatic\.com)/i.test(built), `${route}: must not load Google Fonts`);
  assert.ok(!built.includes(BAD_ENTITY), `${route}: forbidden wrong entity name`);
  assert.ok(!built.includes('lillian-maker.github.io'), `${route}: forbidden GitHub Pages reference`);
  assert.ok(!built.includes('src="sage-mark.svg"'), `${route}: must use shared brand logo`);
  if (layerBRoutes.has(name)) {
    assert.ok(built.includes('homepage-v2-account.css?v='), `${route}: Layer B page missing versioned homepage-v2-account.css`);
  }
  for (const [, asset, version] of built.matchAll(/(?:src|href)="([\w.-]+\.(?:css|js))\?v=([a-f0-9]{12})"/g)) {
    const expected = createHash('sha256').update(fs.readFileSync(path.join(root, 'pages', asset))).digest('hex').slice(0, 12);
    assert.equal(version, expected, `${route}: stale content hash for ${asset}`);
  }
  assert.ok(!/(?:src|href)="[\w.-]+\.(?:css|js)"/.test(built), `${route}: unversioned local CSS/JS asset`);
  const domWithoutScripts = built.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '');
  const elementIds = [...domWithoutScripts.matchAll(/\bid="([^"]+)"/g)].map(m => m[1]);
  assert.equal(elementIds.length, new Set(elementIds).size, `${route}: duplicate IDs`);
  for (const match of domWithoutScripts.matchAll(/(?:src|href)="([^"]+)"/g)) {
    const url = match[1];
    if (/^(?:https?:|mailto:|data:|#|\?|\/store\/|\/install\/|\/releases\/|\/api\/)/.test(url)) continue;
    const clean = url.split(/[?#]/)[0];
    const filename = clean === '/'
      ? path.join(root, 'index.html')
      : clean.startsWith('/')
        ? path.join(root, clean.slice(1))
        : path.resolve(root, 'pages', clean);
    assert.ok(fs.existsSync(filename), `${route}: missing target ${url}`);
    const article = url.match(/\?article=([a-z0-9-]+)/)?.[1];
    if (article) assert.ok(slugs.includes(article), `${route}: unknown article ${article}`);
  }
}

// 7. Profile source, retired product redirect, and Store static pages.
const profileSrc = read('src/pages/profile.html');
assert.ok(!profileSrc.includes('src="experience.js"'), 'Personal settings must not redirect to billing');
assert.ok(profileSrc.includes('id="sage-profile-data"'), 'src/pages/profile.html must keep #sage-profile-data');
assert.ok(profileSrc.includes('id="organization"'), 'src/pages/profile.html must keep #organization');

const retired = read('pages/product.html');
assert.ok(
  retired.includes('<meta http-equiv="refresh" content="0;url=../index.html">')
    && retired.includes("location.replace('../index.html')")
    && retired.includes('noindex'),
  'Retired product route redirects home',
);
assert.ok(!fs.existsSync(path.join(root, 'pages/product-en.html')), 'No English retired product route');
const storeHtmls = fs.readdirSync(path.join(root, 'pages')).filter(n => n.startsWith('store') && n.endsWith('.html'));
assert.equal(storeHtmls.length, 32, `Expected 32 pages/store*.html files, got ${storeHtmls.length}`);

// 8. SEO / canonical / hreflang / OG / robots / sitemap contracts across 28 routes (index + 13 pairs).
const publicNames = new Set(['index', 'team', 'enterprise', 'docs', 'pricing', 'download', 'privacy', 'terms']);
const indexedNames = new Set(['index', 'team', 'enterprise', 'docs', 'privacy', 'terms']);
const publicURL = filename => 'https://sagegogo.com/' + (filename === 'index.html' ? '' : filename);
const normalizeUrl = url => (url === 'https://sagegogo.com' ? 'https://sagegogo.com/' : url);
const getAttr = (tag, attr) => {
  const m = tag.match(new RegExp(`\\b${attr}="([^"]*)"`, 'i'));
  return m ? m[1] : null;
};
const metaTagsByName = (head, name) =>
  [...head.matchAll(/<meta\b[^>]*>/gi)].map(m => m[0]).filter(tag => getAttr(tag, 'name')?.toLowerCase() === name.toLowerCase());
const metaTagsByProperty = (head, prop) =>
  [...head.matchAll(/<meta\b[^>]*>/gi)].map(m => m[0]).filter(tag => getAttr(tag, 'property')?.toLowerCase() === prop.toLowerCase());
const linkTagsByRel = (head, rel) =>
  [...head.matchAll(/<link\b[^>]*>/gi)].map(m => m[0]).filter(tag => getAttr(tag, 'rel')?.toLowerCase() === rel.toLowerCase());

for (const filename of ['index.html', 'index-en.html', ...sharedRoutes.map(name => 'pages/' + name + '.html')]) {
  const html = read(filename);
  const head = html.split('</head>')[0];
  const english = filename.endsWith('-en.html');
  const name = path.basename(filename, '.html').replace(/-en$/, '');
  assert.equal((head.match(/<title(?:\s[^>]*)?>/gi) || []).length, 1, `${filename}: unique title`);

  const descTags = metaTagsByName(head, 'description');
  assert.equal(descTags.length, 1, `${filename}: unique description`);
  const description = getAttr(descTags[0], 'content') || '';
  assert.ok(description.length > 20, `${filename}: meaningful description`);
  if (english) assert.ok(!/[\u4e00-\u9fff]/.test(description), `${filename}: localized description`);

  const canonicalTags = linkTagsByRel(head, 'canonical');
  assert.equal(canonicalTags.length, 1, `${filename}: unique canonical`);
  assert.equal(normalizeUrl(getAttr(canonicalTags[0], 'href')), publicURL(filename), `${filename}: query-free canonical`);

  const robotsTags = metaTagsByName(head, 'robots');
  assert.equal(robotsTags.length, 1, `${filename}: unique indexing policy`);
  const expectedRobots = indexedNames.has(name) ? 'index,follow' : `noindex,${publicNames.has(name) ? 'follow' : 'nofollow'}`;
  assert.equal((getAttr(robotsTags[0], 'content') || '').replace(/\s+/g, '').toLowerCase(), expectedRobots, `${filename}: launch indexing policy`);

  const stem = filename.replace(/-en\.html$/, '.html').replace(/\.html$/, '');
  const altTags = linkTagsByRel(head, 'alternate').filter(tag => Boolean(getAttr(tag, 'hreflang')));
  assert.equal(altTags.length, 3, `${filename}: bilingual head links with x-default`);
  for (const [lang, suffix] of [['zh-CN', ''], ['en', '-en'], ['x-default', '']]) {
    const target = stem + suffix + '.html';
    assert.ok(fs.existsSync(path.join(root, target)), `${filename}: alternate ${target} exists`);
    const matched = altTags.find(tag =>
      getAttr(tag, 'hreflang') === lang && normalizeUrl(getAttr(tag, 'href')) === publicURL(target));
    assert.ok(matched, `${filename}: alternate language link for ${lang} -> ${publicURL(target)}`);
  }

  if (publicNames.has(name)) {
    for (const property of ['og:title', 'og:description', 'og:url', 'og:image', 'og:image:alt']) {
      assert.equal(metaTagsByProperty(head, property).length, 1, `${filename}: ${property}`);
    }
    const imageTag = metaTagsByProperty(head, 'og:image')[0];
    const image = new URL(getAttr(imageTag, 'content'));
    assert.equal(image.origin, 'https://sagegogo.com');
    assert.ok(fs.existsSync(path.join(root, image.pathname.replace(/^\/+/, ''))), `${filename}: actual share image`);
    const twitterCard = metaTagsByName(head, 'twitter:card');
    assert.equal(twitterCard.length, 1, `${filename}: twitter:card`);
    assert.equal(getAttr(twitterCard[0], 'content'), 'summary_large_image', `${filename}: twitter:card summary_large_image`);
  } else {
    assert.ok(!head.includes('property="og:'), `${filename}: no private-page share data`);
  }
}

for (const file of ['robots.txt', 'sitemap.xml']) {
  assert.equal(read('dist/' + file), read(file), `${file}: published with the release`);
}
assert.ok(
  read('robots.txt').includes('Disallow: /api/') && read('robots.txt').includes('Sitemap: https://sagegogo.com/sitemap.xml'),
  'robots.txt must disallow /api/ and advertise sitemap.xml',
);
const sitemap = read('sitemap.xml');
const sitemapUrls = [...sitemap.matchAll(/<url><loc>([^<]+)<\/loc><\/url>/g)].map(m => m[1]);
const expectedSitemapUrls = [...indexedNames].flatMap(name =>
  (name === 'index' ? ['index.html', 'index-en.html'] : [`pages/${name}.html`, `pages/${name}-en.html`]).map(publicURL));
assert.equal(sitemapUrls.length, 12, `sitemap.xml must have exactly 12 <url> entries, got ${sitemapUrls.length}`);
assert.deepEqual(new Set(sitemapUrls), new Set(expectedSitemapUrls), 'sitemap.xml URLs must match indexedNames ZH+EN');
for (const excluded of ['pricing', 'download', 'auth', 'billing', 'checkout', 'profile', 'notifications', 'trial', 'store', 'internal']) {
  assert.ok(!sitemap.toLowerCase().includes(excluded), `Unindexed route ${excluded} must stay out of sitemap.xml`);
}

// 9. Account contracts, STORE-21 neutral noscript copy, and STORE-09 release integrity.
require('./website-account-contract.cjs');
assert.ok(!read('src/pages/auth.js').includes('class="back-link auth-back"'));

// STORE-21: neutral noscript copy on pricing, checkout and trial.
for (const source of [read('src/pages/pricing.html'), read('src/pages/checkout.html'), read('src/pages/trial.html')]) {
  assert.ok(!source.includes('当前未开放收款') && !source.includes('真实任务尚未开放'), 'Stale noscript availability claims must stay removed');
}
assert.ok(read('src/pages/pricing.html').includes('请启用 JavaScript 查看方案与当前可用状态。'));
assert.ok(read('src/pages/checkout.html').includes('请启用 JavaScript 查看方案、价格与当前可用状态。'));
assert.ok(read('src/pages/trial.html').includes('请启用 JavaScript 查看体验说明与实际开放状态。'));
assert.ok(read('src/pages/trial.html').includes('Enable JavaScript to view trial details and availability.'));

// STORE-09: accurate signing description, notarized Gatekeeper guidance and explicit pending checksum/size states.
const releaseMeta = JSON.parse(read('src/desktop-release.json'));
assert.ok(releaseMeta.notes.zh.includes('AccessPlan HMAC-SHA256') && releaseMeta.notes.zh.includes('.sagepack Ed25519'));
assert.ok(releaseMeta.notes.en.includes('AccessPlan HMAC-SHA256') && releaseMeta.notes.en.includes('.sagepack Ed25519'));
assert.ok(!releaseMeta.notes.zh.includes('AccessPlan Ed25519') && !releaseMeta.notes.en.includes('Ed25519-verified Store AccessPlan'));
const downloadSource = read('src/pages/download.html');
const downloadScript = read('src/pages/download-v2.js');
assert.ok(downloadSource.includes('校验值待同步') && downloadSource.includes('Checksum pending sync'));
assert.ok(downloadSource.includes('大小待同步') && downloadSource.includes('Size pending sync'));
assert.ok(downloadSource.includes('Unable to check the latest release. Refresh to retry.'));
assert.ok(downloadSource.includes('暂时无法检查最新版本，请刷新重试。'));
assert.ok(downloadScript.includes('校验值待同步') && downloadScript.includes('Checksum pending sync'));
assert.ok(downloadScript.includes('大小待同步') && downloadScript.includes('Size pending sync'));
assert.ok(!downloadSource.includes('item.hidden = true') && !downloadScript.includes('item.hidden = true'), 'Missing checksum must not be silently hidden');
assert.ok(downloadSource.includes('data-desktop-release-status') && downloadScript.includes('data-desktop-release-status'));
assert.ok(!downloadSource.includes('选择仍要打开') && !downloadSource.includes('Open Anyway'), 'Notarized guidance must not tell users to blindly choose Open Anyway');
assert.ok(read('pages/download.html').includes('AccessPlan HMAC-SHA256') && read('pages/download.html').includes('.sagepack Ed25519'));
const downloadEn = read('pages/download-en.html');
assert.ok(downloadEn.includes('AccessPlan HMAC-SHA256') && downloadEn.includes('.sagepack Ed25519'));
assert.ok(!downloadEn.includes('Ed25519-verified Store AccessPlan'));
assert.ok(downloadEn.includes('notarized by Apple and opens normally with a double-click'));

console.log(JSON.stringify({
  scope: 'static source/build contracts; not browser or production',
  v2Pairs: v2Routes.length,
  sharedRoutes: sharedRoutes.length,
  indexedSitemapUrls: sitemapUrls.length,
  portraits: 50,
  domains: 8,
  scenes: 10,
  stages,
  articles: slugs.length,
  result: 'passed',
}, null, 2));
