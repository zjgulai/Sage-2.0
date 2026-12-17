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

const WAVE1_WORKFLOW_SLUGS = [
  'content-review',
  'storyboard',
  'data-collect',
  'ad-diagnosis',
  'viral-remake',
  'user-sentiment-analysis',
  'voc-opportunity-insight',
  'voc-nps-estimation',
];

const LEGACY_WORKFLOW_ALIASES = [
  'industrial-content-audit',
  'product-storyboard',
  'external-data-collection',
  'viral-video-replication',
];

const WAVE2_REPRESENTATIVE_SLUGS = [
  'creative-compliance-workbench',
  'review-topic-clustering',
  'platform-general-compliance-pack',
  'multi-market-locale-glossary',
  'store-remote-mcp-gateway',
];

const EXPECTED_DETAIL_SLUGS = [
  ...WAVE1_WORKFLOW_SLUGS,
  ...LEGACY_WORKFLOW_ALIASES,
  ...WAVE2_REPRESENTATIVE_SLUGS,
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
];

const PUBLIC_FORBIDDEN_SUBSTRINGS = [
  ...GRADIENT_SUBSTRINGS,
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
    console.error(`[FAIL] Missing public build directory: ${OUT_DIR}. Run "npm run build" first.`);
    process.exit(1);
  }
  if (!fs.existsSync(OUT_INTERNAL_DIR)) {
    console.error(`[FAIL] Missing internal build directory: ${OUT_INTERNAL_DIR}. Run "npm run build:internal" first.`);
    process.exit(1);
  }

  // 1. Verify Wave 1 + Wave 2 + Legacy Alias pre-rendered detail routes (ZH + EN) and Discover/Gap routes
  const requiredM2Routes = [
    '',
    'en',
    'detail',
    'en/detail',
    'gap',
    'en/gap',
    ...EXPECTED_DETAIL_SLUGS.map((s) => `detail/${s}`),
    ...EXPECTED_DETAIL_SLUGS.map((s) => `en/detail/${s}`),
  ];

  const missingPublicRoutes = [];
  for (const rel of requiredM2Routes) {
    const htmlPath = rel
      ? path.join(OUT_DIR, rel, 'index.html')
      : path.join(OUT_DIR, 'index.html');
    if (!fs.existsSync(htmlPath) || fs.statSync(htmlPath).size === 0) {
      missingPublicRoutes.push(rel || '/');
    }
  }
  if (missingPublicRoutes.length > 0) {
    console.error('[FAIL] Missing pre-rendered M2 public HTML routes:', missingPublicRoutes);
    process.exit(1);
  }

  // 2. Scan public web-store/src and web-store/out for zero forbidden tokens
  const publicFiles = [
    ...walkFiles(SRC_DIR),
    ...walkFiles(OUT_DIR),
  ].filter((f) => TEXT_EXTENSIONS.has(path.extname(f)));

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
    console.error('[FAIL] Forbidden token(s) found in public src/ or out/:', publicViolations);
    process.exit(1);
  }

  // 3. Scan every exported public HTML in out/ for noindex,nofollow, ICP footer, and zero R&D jargon
  const publicHtmlFiles = walkFiles(OUT_DIR).filter((f) => f.endsWith('.html'));
  assert.ok(publicHtmlFiles.length >= 52, 'Expected at least 52 exported public HTML files');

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
        htmlViolations.push({ file: rel, issue: `LEAKED_${pat.name}`, matches: m });
      }
    }
  }
  if (htmlViolations.length > 0) {
    console.error('[FAIL] Public HTML compliance violations:', htmlViolations);
    process.exit(1);
  }

  // 4. Verify isolated internal build out-internal/
  const internalIndexPath = path.join(OUT_INTERNAL_DIR, 'index.html');
  if (!fs.existsSync(internalIndexPath) || fs.statSync(internalIndexPath).size === 0) {
    console.error('[FAIL] Missing out-internal/index.html');
    process.exit(1);
  }

  const internalHtmlFiles = walkFiles(OUT_INTERNAL_DIR).filter((f) =>
    f.endsWith('.html'),
  );
  let totalInternalStaticRefs = 0;
  for (const htmlFile of internalHtmlFiles) {
    const html = fs.readFileSync(htmlFile, 'utf8');
    const rel = path.relative(WEB_STORE_ROOT, htmlFile);
    const hasNoindex =
      /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(html) ||
      /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(html);
    if (!hasNoindex) {
      console.error(`[FAIL] Missing noindex,nofollow in internal HTML: ${rel}`);
      process.exit(1);
    }

    const refs =
      html.match(/(?:href|src)="([^"]*\/_next\/static\/[^"]*)"/g) ?? [];
    totalInternalStaticRefs += refs.length;
    for (const ref of refs) {
      if (!ref.includes('"/internal/store-official/_next/static/')) {
        console.error(
          `[FAIL] Internal HTML ${rel} has asset reference outside /internal/store-official/_next/static/:`,
          ref,
        );
        process.exit(1);
      }
    }
  }

  const internalIndexContent = fs.readFileSync(internalIndexPath, 'utf8');
  if (
    !internalIndexContent.includes(
      'Sage Store · 内部供给评审台（非公开路由 · 仅限制作/独验/发布角色访问）',
    )
  ) {
    console.error('[FAIL] Dedicated internal header text missing from out-internal/index.html');
    process.exit(1);
  }

  // Zero gradients across src-internal/ and out-internal/
  const internalScannedFiles = [
    ...walkFiles(SRC_INTERNAL_DIR),
    ...walkFiles(OUT_INTERNAL_DIR),
  ].filter((f) => TEXT_EXTENSIONS.has(path.extname(f)));
  for (const filePath of internalScannedFiles) {
    const content = fs.readFileSync(filePath, 'utf8');
    for (const grad of GRADIENT_SUBSTRINGS) {
      if (content.includes(grad)) {
        console.error(
          `[FAIL] Forbidden gradient "${grad}" found in internal file ${path.relative(WEB_STORE_ROOT, filePath)}`,
        );
        process.exit(1);
      }
    }
  }

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        m2PublicVerification: {
          exportedPublicHtmlCount: publicHtmlFiles.length,
          preRenderedDetailSlugsPerLocale: EXPECTED_DETAIL_SLUGS.length,
          publicFilesScanned: publicFiles.length,
          forbiddenTokenHits: 0,
          internalCodeLeaks: 0,
        },
        m2InternalIsolationVerification: {
          outInternalIndexExists: true,
          basePathPrefix: '/internal/store-official/_next/static/',
          verifiedStaticAssetRefs: totalInternalStaticRefs,
          robotsNoIndexNoFollow: true,
          gradientHits: 0,
        },
      },
      null,
      2,
    ),
  );
}

main();
