#!/usr/bin/env node
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_STORE_ROOT = path.resolve(__dirname, '..');
const SRC_DIR = path.join(WEB_STORE_ROOT, 'src');
const SRC_INTERNAL_DIR = path.join(WEB_STORE_ROOT, 'src-internal');
const OUT_DIR = path.join(WEB_STORE_ROOT, 'out');
const OUT_INTERNAL_DIR = path.join(WEB_STORE_ROOT, 'out-internal');

const MAX_LINES_PER_SOURCE_FILE = 850;
const FORBIDDEN_ENTERPRISE_TYPO = '众' + '智之门';

const M3_REQUIRED_SUBROUTES = [
  '',
  'detail',
  'trial',
  'remote',
  'run',
  'confirm',
  'owned',
  'access',
  'entitlements',
  'version',
  'exit',
  'gap',
  'device',
  'console',
  'console/runs',
  'console/review',
  'console/usage',
  'console/keys',
];

const TEXT_EXTENSIONS = new Set([
  '.ts',
  '.tsx',
  '.js',
  '.mjs',
  '.cjs',
  '.css',
  '.html',
  '.txt',
  '.json',
  '.svg',
]);

const GRADIENT_SUBSTRINGS = [
  'linear-gradient',
  'radial-gradient',
  'conic-gradient',
  'repeating-linear-gradient',
  '<linearGradient',
  '<radialGradient',
  'bg-gradient-to-',
];

const PUBLIC_FORBIDDEN_SUBSTRINGS = [
  ...GRADIENT_SUBSTRINGS,
  FORBIDDEN_ENTERPRISE_TYPO,
  'store-official',
  'StoreOfficial',
  '/internal/store-official',
  '/api/store/internal/official',
  'BlueprintInspector',
  'SV-Agent',
  'AD Agent',
  'AD-Growth',
  'paper_to_skills',
];

const SELLER_FORBIDDEN_CODE_PATTERNS = [
  { name: 'ST-*', regex: /\bST-[A-Z0-9-]+\b/g },
  { name: 'D01-D10', regex: /\bD(?:0[1-9]|10)(?:-[A-Z0-9]+)?\b/g },
  { name: 'SCN-*', regex: /\bSCN-[A-Z0-9-]+\b/g },
  { name: 'BVS-*', regex: /\bBVS-[A-Z0-9-]+\b/g },
  { name: 'K0-K8', regex: /\bK[0-8](?:-[A-Z0-9]+)?\b/g },
  { name: 'OperatingScope', regex: /\bOperatingScope\b/g },
];

function walkFiles(dir) {
  const results = [];
  if (!fs.existsSync(dir)) {
    return results;
  }
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...walkFiles(full));
    } else if (entry.isFile()) {
      results.push(full);
    }
  }
  return results;
}

function main() {
  if (!fs.existsSync(OUT_DIR)) {
    console.error(`[FAIL] Missing public export directory: ${OUT_DIR}. Run "npm run build" first.`);
    process.exit(1);
  }
  if (!fs.existsSync(OUT_INTERNAL_DIR)) {
    console.error(`[FAIL] Missing internal export directory: ${OUT_INTERNAL_DIR}. Run "npm run build:internal" first.`);
    process.exit(1);
  }

  // 1. Verify all M3 ZH & EN static routes exist and are non-empty
  const allM3Routes = [
    ...M3_REQUIRED_SUBROUTES,
    ...M3_REQUIRED_SUBROUTES.map((r) => (r ? `en/${r}` : 'en')),
  ];
  const missingRoutes = [];
  for (const rel of allM3Routes) {
    const htmlPath = rel
      ? path.join(OUT_DIR, rel, 'index.html')
      : path.join(OUT_DIR, 'index.html');
    if (!fs.existsSync(htmlPath) || fs.statSync(htmlPath).size === 0) {
      missingRoutes.push(rel || '/');
    }
  }
  if (missingRoutes.length > 0) {
    console.error('[FAIL] Missing M3 static route HTML(s):', missingRoutes);
    process.exit(1);
  }

  // 2. Verify physical line-count ceiling (< 850 lines) across all src/ and src-internal/ code files
  const allSourceCodeFiles = [
    ...walkFiles(SRC_DIR),
    ...walkFiles(SRC_INTERNAL_DIR),
  ].filter((f) => /\.(ts|tsx|css|mjs)$/.test(f));

  const oversizedFiles = [];
  let maxSourceLinesObserved = 0;
  for (const filePath of allSourceCodeFiles) {
    const lineCount = fs.readFileSync(filePath, 'utf8').split('\n').length;
    if (lineCount > maxSourceLinesObserved) {
      maxSourceLinesObserved = lineCount;
    }
    if (lineCount >= MAX_LINES_PER_SOURCE_FILE) {
      oversizedFiles.push({
        file: path.relative(WEB_STORE_ROOT, filePath),
        lines: lineCount,
      });
    }
  }
  if (oversizedFiles.length > 0) {
    console.error(
      `[FAIL] File(s) exceeded strict < ${MAX_LINES_PER_SOURCE_FILE} line limit:`,
      oversizedFiles,
    );
    process.exit(1);
  }

  // 3. Scan all public src/ and out/ files for forbidden tokens, gradients, store-official, and 众智之门 typo
  const publicFiles = [...walkFiles(SRC_DIR), ...walkFiles(OUT_DIR)].filter(
    (f) => TEXT_EXTENSIONS.has(path.extname(f)),
  );
  const publicViolations = [];
  for (const filePath of publicFiles) {
    const content = fs.readFileSync(filePath, 'utf8');
    for (const token of PUBLIC_FORBIDDEN_SUBSTRINGS) {
      if (content.includes(token)) {
        publicViolations.push({
          file: path.relative(WEB_STORE_ROOT, filePath),
          token,
        });
      }
    }
  }
  if (publicViolations.length > 0) {
    console.error('[FAIL] Public M3 forbidden token violations:', publicViolations);
    process.exit(1);
  }

  // 4. Scan internal src-internal/ and out-internal/ for 0 gradients, 0 众智之门 typo, and 100% noindex,nofollow
  const internalFiles = [
    ...walkFiles(SRC_INTERNAL_DIR),
    ...walkFiles(OUT_INTERNAL_DIR),
  ].filter((f) => TEXT_EXTENSIONS.has(path.extname(f)));
  const internalViolations = [];
  for (const filePath of internalFiles) {
    const content = fs.readFileSync(filePath, 'utf8');
    for (const token of [...GRADIENT_SUBSTRINGS, FORBIDDEN_ENTERPRISE_TYPO]) {
      if (content.includes(token)) {
        internalViolations.push({
          file: path.relative(WEB_STORE_ROOT, filePath),
          token,
        });
      }
    }
  }
  if (internalViolations.length > 0) {
    console.error('[FAIL] Internal M3 build violations:', internalViolations);
    process.exit(1);
  }

  // 5. Verify 100% noindex,nofollow, ICP legal footer, and 0 R&D code leaks across all exported HTMLs
  const publicHtmlFiles = walkFiles(OUT_DIR).filter((f) => f.endsWith('.html'));
  const internalHtmlFiles = walkFiles(OUT_INTERNAL_DIR).filter((f) =>
    f.endsWith('.html'),
  );
  assert.ok(publicHtmlFiles.length >= 52, 'Expected >= 52 public HTML files');
  assert.ok(internalHtmlFiles.length >= 1, 'Expected >= 1 internal HTML file');

  const htmlViolations = [];
  for (const htmlFile of publicHtmlFiles) {
    const html = fs.readFileSync(htmlFile, 'utf8');
    const rel = path.relative(WEB_STORE_ROOT, htmlFile);
    const hasNoindex =
      /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(html) ||
      /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(html);
    if (!hasNoindex) {
      htmlViolations.push({ file: rel, issue: 'MISSING_NOINDEX_NOFOLLOW' });
    }
    if (
      !html.includes('深圳市众妙之门科技有限公司') ||
      !html.includes('粤ICP备2026173751号')
    ) {
      htmlViolations.push({ file: rel, issue: 'MISSING_LEGAL_ICP_FOOTER' });
    }
    if (/\bOperatingScope\b/.test(html)) {
      htmlViolations.push({ file: rel, issue: 'LEAKED_OperatingScope' });
    }
    const visibleText = html
      .replace(/<script[\s\S]*?<\/script>/gi, ' ')
      .replace(/<style[\s\S]*?<\/style>/gi, ' ')
      .replace(/<[^>]+>/g, ' ');
    for (const pat of SELLER_FORBIDDEN_CODE_PATTERNS) {
      const m = visibleText.match(pat.regex);
      if (m && m.length > 0) {
        htmlViolations.push({
          file: rel,
          issue: `LEAKED_${pat.name}`,
          matches: m,
        });
      }
    }
  }

  for (const htmlFile of internalHtmlFiles) {
    const html = fs.readFileSync(htmlFile, 'utf8');
    const rel = path.relative(WEB_STORE_ROOT, htmlFile);
    const hasNoindex =
      /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(html) ||
      /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(html);
    if (!hasNoindex) {
      htmlViolations.push({
        file: rel,
        issue: 'INTERNAL_MISSING_NOINDEX_NOFOLLOW',
      });
    }
  }

  if (htmlViolations.length > 0) {
    console.error('[FAIL] HTML compliance violations:', htmlViolations);
    process.exit(1);
  }

  // 6. Spot-check key M3 delivered anchors in exported HTML
  const consoleIndexHtml = fs.readFileSync(
    path.join(OUT_DIR, 'console', 'index.html'),
    'utf8',
  );
  const deviceIndexHtml = fs.readFileSync(
    path.join(OUT_DIR, 'device', 'index.html'),
    'utf8',
  );
  const remoteIndexHtml = fs.readFileSync(
    path.join(OUT_DIR, 'remote', 'index.html'),
    'utf8',
  );
  assert.ok(
    consoleIndexHtml.includes('众妙之门 · 企业'),
    'Expected canonical enterprise subject 众妙之门 · 企业 in out/console/index.html',
  );
  assert.ok(
    deviceIndexHtml.includes('https://store.sagegogo.com/install/market.md'),
    'Expected developer integration endpoint in out/device/index.html',
  );
  assert.ok(
    remoteIndexHtml.includes('standalone'),
    'Expected standalone retention badge in out/remote/index.html',
  );

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        m3RoutesVerified: allM3Routes.length,
        exportedPublicHtmlFiles: publicHtmlFiles.length,
        exportedInternalHtmlFiles: internalHtmlFiles.length,
        sourceFilesCheckedForLineLimit: allSourceCodeFiles.length,
        maxSourceFileLines: maxSourceLinesObserved,
        lineLimitCeiling: MAX_LINES_PER_SOURCE_FILE,
        complianceGates: {
          zeroCssAndSvgGradients: true,
          zeroPublicStoreOfficialLeaks: true,
          zeroSellerInternalCodeLeaks: true,
          zeroEnterpriseNameTypos: true,
          robotsNoIndexNoFollowCoverage: '100%',
          legalEntityAndIcpFooterCoverage: '100%',
        },
      },
      null,
      2,
    ),
  );
}

main();
