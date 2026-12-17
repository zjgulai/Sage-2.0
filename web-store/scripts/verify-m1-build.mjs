#!/usr/bin/env node
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_STORE_ROOT = path.resolve(__dirname, '..');
const SRC_DIR = path.join(WEB_STORE_ROOT, 'src');
const OUT_DIR = path.join(WEB_STORE_ROOT, 'out');

const WORKFLOW_SLUGS = [
  'content-review',
  'storyboard',
  'data-collect',
  'ad-diagnosis',
  'viral-remake',
  'user-sentiment-analysis',
  'voc-opportunity-insight',
  'voc-nps-estimation',
];

const FIXED_SUBROUTES = [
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

const ZH_ROUTES = [
  ...FIXED_SUBROUTES,
  ...WORKFLOW_SLUGS.map((slug) => `detail/${slug}`),
];

const EN_ROUTES = ZH_ROUTES.map((sub) => (sub ? `en/${sub}` : 'en'));
const ALL_52_PUBLIC_ROUTES = [...ZH_ROUTES, ...EN_ROUTES];

assert.equal(ZH_ROUTES.length, 26, 'Expected 26 Chinese public routes');
assert.equal(EN_ROUTES.length, 26, 'Expected 26 English public routes');
assert.equal(ALL_52_PUBLIC_ROUTES.length, 52, 'Expected 52 total public routes');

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

function walkFiles(dir) {
  const results = [];
  if (!fs.existsSync(dir)) {
    return results;
  }
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...walkFiles(fullPath));
    } else if (entry.isFile()) {
      results.push(fullPath);
    }
  }
  return results;
}

function countLiteralOccurrences(haystack, needle) {
  let count = 0;
  let pos = 0;
  while (true) {
    const idx = haystack.indexOf(needle, pos);
    if (idx === -1) {
      break;
    }
    count += 1;
    pos = idx + needle.length;
  }
  return count;
}

const FORBIDDEN_SUBSTRINGS = [
  'linear-gradient',
  'radial-gradient',
  'conic-gradient',
  '<linearGradient',
  '<radialGradient',
  'store-official',
  'StoreOfficial',
  'BlueprintInspector',
  'SV-Agent',
  'AD Agent',
];

const SELLER_FORBIDDEN_CODE_PATTERNS = [
  { name: 'ST-*', regex: /\bST-[A-Z0-9-]+\b/g },
  { name: 'D01-D10', regex: /\bD(?:0[1-9]|10)(?:-[A-Z0-9]+)?\b/g },
  { name: 'SCN-*', regex: /\bSCN-[A-Z0-9-]+\b/g },
  { name: 'BVS-*', regex: /\bBVS-[A-Z0-9-]+\b/g },
  { name: 'K0-K8', regex: /\bK[0-8](?:-[A-Z0-9]+)?\b/g },
  { name: 'OperatingScope', regex: /\bOperatingScope\b/g },
];

function main() {
  if (!fs.existsSync(OUT_DIR)) {
    console.error(`[FAIL] Static export directory missing: ${OUT_DIR}. Run "npm run build" first.`);
    process.exit(1);
  }

  // 1. Verify all 52 public route index.html files exist and are non-empty.
  const missingRoutes = [];
  const verifiedRouteHtmlPaths = [];
  for (const routeRel of ALL_52_PUBLIC_ROUTES) {
    const htmlPath = routeRel
      ? path.join(OUT_DIR, routeRel, 'index.html')
      : path.join(OUT_DIR, 'index.html');
    if (!fs.existsSync(htmlPath) || fs.statSync(htmlPath).size === 0) {
      missingRoutes.push(routeRel || '/');
    } else {
      verifiedRouteHtmlPaths.push(htmlPath);
    }
  }

  if (missingRoutes.length > 0) {
    console.error(`[FAIL] Missing exported index.html for ${missingRoutes.length} route(s):`, missingRoutes);
    process.exit(1);
  }

  // 2. Scan all files in web-store/src and web-store/out for forbidden substrings.
  const srcFiles = walkFiles(SRC_DIR).filter((f) => TEXT_EXTENSIONS.has(path.extname(f)));
  const outFiles = walkFiles(OUT_DIR).filter((f) => TEXT_EXTENSIONS.has(path.extname(f)));
  const allScannedFiles = [...srcFiles, ...outFiles];

  const hitTotals = Object.fromEntries(FORBIDDEN_SUBSTRINGS.map((k) => [k, 0]));
  const hitLocations = [];

  for (const filePath of allScannedFiles) {
    const content = fs.readFileSync(filePath, 'utf8');
    for (const token of FORBIDDEN_SUBSTRINGS) {
      const hits = countLiteralOccurrences(content, token);
      if (hits > 0) {
        hitTotals[token] += hits;
        hitLocations.push({
          file: path.relative(WEB_STORE_ROOT, filePath),
          token,
          hits,
        });
      }
    }
  }

  if (hitLocations.length > 0) {
    console.error('[FAIL] Forbidden token(s) detected in web-store/src or web-store/out:', hitLocations);
    process.exit(1);
  }

  // 3. Scan all 52 public route HTMLs (plus all exported .html files) for robots noindex,nofollow,
  //    legal entity & ICP filing, and seller-facing zero internal code exposure.
  const allHtmlFiles = outFiles.filter((f) => f.endsWith('.html'));
  const robotsViolations = [];
  const icpViolations = [];
  const internalCodeViolations = [];

  for (const htmlPath of verifiedRouteHtmlPaths) {
    const html = fs.readFileSync(htmlPath, 'utf8');
    const rel = path.relative(WEB_STORE_ROOT, htmlPath);
    const hasNoindex =
      /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(html) ||
      /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(html);
    if (!hasNoindex) {
      robotsViolations.push(rel);
    }
    if (
      !html.includes('深圳市众妙之门科技有限公司') ||
      !html.includes('粤ICP备2026173751号')
    ) {
      icpViolations.push(rel);
    }

    // Strip script tags when checking visible seller DOM text for short uppercase tokens like K0/D01,
    // while checking OperatingScope across the entire HTML document.
    if (/\bOperatingScope\b/.test(html)) {
      internalCodeViolations.push({ file: rel, rule: 'OperatingScope' });
    }
    const visibleText = html
      .replace(/<script[\s\S]*?<\/script>/gi, ' ')
      .replace(/<style[\s\S]*?<\/style>/gi, ' ')
      .replace(/<[^>]+>/g, ' ');
    for (const pat of SELLER_FORBIDDEN_CODE_PATTERNS) {
      const m = visibleText.match(pat.regex);
      if (m && m.length > 0) {
        internalCodeViolations.push({ file: rel, rule: pat.name, matches: m });
      }
    }
  }

  // Also check any auxiliary HTML (e.g. 404.html) for noindex & ICP footer.
  for (const htmlPath of allHtmlFiles) {
    const html = fs.readFileSync(htmlPath, 'utf8');
    const rel = path.relative(WEB_STORE_ROOT, htmlPath);
    const hasNoindex =
      /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(html) ||
      /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(html);
    if (!hasNoindex && !robotsViolations.includes(rel)) {
      robotsViolations.push(rel);
    }
    if (
      (!html.includes('深圳市众妙之门科技有限公司') ||
        !html.includes('粤ICP备2026173751号')) &&
      !icpViolations.includes(rel)
    ) {
      icpViolations.push(rel);
    }
  }

  if (robotsViolations.length > 0) {
    console.error('[FAIL] Missing robots noindex,nofollow meta tag in:', robotsViolations);
    process.exit(1);
  }
  if (icpViolations.length > 0) {
    console.error('[FAIL] Missing legal entity or ICP filing 粤ICP备2026173751号 in:', icpViolations);
    process.exit(1);
  }
  if (internalCodeViolations.length > 0) {
    console.error('[FAIL] Internal R&D jargon leaked into seller-facing HTML:', internalCodeViolations);
    process.exit(1);
  }

  const report = {
    status: 'PASSED',
    publicRoutesVerified: {
      zh: ZH_ROUTES.length,
      en: EN_ROUTES.length,
      total: verifiedRouteHtmlPaths.length,
    },
    allExportedHtmlFilesChecked: allHtmlFiles.length,
    filesScanned: {
      src: srcFiles.length,
      out: outFiles.length,
      total: allScannedFiles.length,
    },
    forbiddenTokenHits: hitTotals,
    complianceChecks: {
      robotsNoindexNofollowCoverage: '100%',
      legalEntityAndIcpCoverage: '100%',
      sellerZeroInternalJargon: '100%',
    },
  };

  console.log(JSON.stringify(report, null, 2));
}

main();
