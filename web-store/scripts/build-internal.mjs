#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_STORE_ROOT = path.resolve(__dirname, '..');
const SRC_DIR = path.join(WEB_STORE_ROOT, 'src');
const SRC_INTERNAL_DIR = path.join(WEB_STORE_ROOT, 'src-internal');
const OUT_PUBLIC_DIR = path.join(WEB_STORE_ROOT, 'out');
const OUT_INTERNAL_DIR = path.join(WEB_STORE_ROOT, 'out-internal');
const TMP_ROOT = path.join(WEB_STORE_ROOT, '.internal-build-tmp');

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
  const out = [];
  if (!fs.existsSync(dir)) {
    return out;
  }
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...walkFiles(full));
    } else if (entry.isFile()) {
      out.push(full);
    }
  }
  return out;
}

function main() {
  fs.rmSync(TMP_ROOT, { recursive: true, force: true });
  fs.mkdirSync(path.join(TMP_ROOT, 'src', 'components'), { recursive: true });
  fs.mkdirSync(path.join(TMP_ROOT, 'src', 'stores'), { recursive: true });
  fs.mkdirSync(path.join(TMP_ROOT, 'src-internal'), { recursive: true });

  try {
    // 1. Link node_modules & copy base configs
    fs.symlinkSync(
      path.join(WEB_STORE_ROOT, 'node_modules'),
      path.join(TMP_ROOT, 'node_modules'),
      'dir',
    );
    fs.copyFileSync(
      path.join(WEB_STORE_ROOT, 'postcss.config.mjs'),
      path.join(TMP_ROOT, 'postcss.config.mjs'),
    );
    fs.copyFileSync(
      path.join(WEB_STORE_ROOT, 'next-env.d.ts'),
      path.join(TMP_ROOT, 'next-env.d.ts'),
    );

    const rawTailwind = fs.readFileSync(
      path.join(WEB_STORE_ROOT, 'tailwind.config.ts'),
      'utf8',
    );
    const internalTailwind = rawTailwind.replace(
      /content:\s*\[[\s\S]*?\],/,
      "content: ['./src/**/*.{ts,tsx}', './src-internal/**/*.{ts,tsx}'],",
    );
    fs.writeFileSync(
      path.join(TMP_ROOT, 'tailwind.config.ts'),
      internalTailwind,
      'utf8',
    );

    fs.writeFileSync(
      path.join(TMP_ROOT, 'tsconfig.json'),
      JSON.stringify(
        {
          compilerOptions: {
            target: 'ES2022',
            lib: ['dom', 'dom.iterable', 'esnext'],
            allowJs: false,
            skipLibCheck: true,
            strict: true,
            noUncheckedIndexedAccess: true,
            noImplicitOverride: true,
            allowImportingTsExtensions: true,
            noEmit: true,
            esModuleInterop: true,
            module: 'esnext',
            moduleResolution: 'bundler',
            resolveJsonModule: true,
            isolatedModules: true,
            jsx: 'preserve',
            incremental: false,
            plugins: [{ name: 'next' }],
            paths: {
              '@/*': ['./src/*'],
              '@internal/*': ['./src-internal/*'],
            },
          },
          include: [
            'next-env.d.ts',
            'src/**/*.ts',
            'src/**/*.tsx',
            'src-internal/**/*.ts',
            'src-internal/**/*.tsx',
            '.next/types/**/*.ts',
          ],
          exclude: ['node_modules', 'out-internal'],
        },
        null,
        2,
      ),
      'utf8',
    );

    fs.writeFileSync(
      path.join(TMP_ROOT, 'next.config.ts'),
      `import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  output: 'export',
  basePath: '/internal/store-official',
  distDir: 'out-internal',
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
  reactStrictMode: true,
};

export default nextConfig;
`,
      'utf8',
    );

    // 2. Copy shared read-only UI primitives + isolated internal app & components
    fs.cpSync(
      path.join(SRC_DIR, 'components', 'ui'),
      path.join(TMP_ROOT, 'src', 'components', 'ui'),
      { recursive: true },
    );
    fs.cpSync(
      path.join(SRC_DIR, 'lib'),
      path.join(TMP_ROOT, 'src', 'lib'),
      { recursive: true },
    );
    fs.copyFileSync(
      path.join(SRC_DIR, 'stores', 'useSessionAccountStore.ts'),
      path.join(TMP_ROOT, 'src', 'stores', 'useSessionAccountStore.ts'),
    );
    fs.cpSync(
      path.join(SRC_DIR, 'styles'),
      path.join(TMP_ROOT, 'src', 'styles'),
      { recursive: true },
    );

    fs.cpSync(
      path.join(SRC_INTERNAL_DIR, 'app'),
      path.join(TMP_ROOT, 'src', 'app'),
      { recursive: true },
    );
    fs.cpSync(
      path.join(SRC_INTERNAL_DIR, 'components'),
      path.join(TMP_ROOT, 'src-internal', 'components'),
      { recursive: true },
    );
    fs.cpSync(
      path.join(SRC_INTERNAL_DIR, 'lib'),
      path.join(TMP_ROOT, 'src-internal', 'lib'),
      { recursive: true },
    );

    // 3. Execute isolated Next.js static export
    const nextBin = path.join(WEB_STORE_ROOT, 'node_modules', '.bin', 'next');
    const res = spawnSync(nextBin, ['build'], {
      cwd: TMP_ROOT,
      stdio: 'inherit',
      env: {
        ...process.env,
        NODE_ENV: 'production',
      },
    });

    if (res.status !== 0) {
      console.error('[FAIL] Isolated internal store-official build failed.');
      process.exit(res.status ?? 1);
    }

    const builtOut = path.join(TMP_ROOT, 'out-internal');
    if (!fs.existsSync(path.join(builtOut, 'index.html'))) {
      console.error('[FAIL] Missing out-internal/index.html after internal build.');
      process.exit(1);
    }

    fs.rmSync(OUT_INTERNAL_DIR, { recursive: true, force: true });
    fs.cpSync(builtOut, OUT_INTERNAL_DIR, { recursive: true });
  } finally {
    fs.rmSync(TMP_ROOT, { recursive: true, force: true });
  }

  // 4. Post-build verification gates on out-internal/ and public out/
  const indexHtml = fs.readFileSync(
    path.join(OUT_INTERNAL_DIR, 'index.html'),
    'utf8',
  );
  const hasNoindex =
    /<meta[^>]+name="robots"[^>]+content="noindex,\s*nofollow"/i.test(indexHtml) ||
    /<meta[^>]+content="noindex,\s*nofollow"[^>]+name="robots"/i.test(indexHtml);
  if (!hasNoindex) {
    console.error('[FAIL] out-internal/index.html is missing noindex,nofollow meta tag.');
    process.exit(1);
  }

  const nextStaticRefs = indexHtml.match(/(?:href|src)="([^"]*\/_next\/static\/[^"]*)"/g) ?? [];
  if (nextStaticRefs.length === 0) {
    console.error('[FAIL] No _next/static asset references found in out-internal/index.html.');
    process.exit(1);
  }
  for (const ref of nextStaticRefs) {
    if (!ref.includes('"/internal/store-official/_next/static/')) {
      console.error('[FAIL] Asset reference outside /internal/store-official/_next/static/:', ref);
      process.exit(1);
    }
  }

  const gradientTokens = [
    'linear-gradient',
    'radial-gradient',
    'conic-gradient',
    '<linearGradient',
    '<radialGradient',
  ];
  for (const file of walkFiles(OUT_INTERNAL_DIR).filter((f) => TEXT_EXTENSIONS.has(path.extname(f)))) {
    const content = fs.readFileSync(file, 'utf8');
    for (const token of gradientTokens) {
      if (content.includes(token)) {
        console.error(`[FAIL] Forbidden gradient "${token}" found in ${path.relative(WEB_STORE_ROOT, file)}`);
        process.exit(1);
      }
    }
  }

  // If public out/ exists, enforce zero leakage circuit-breaker
  if (fs.existsSync(OUT_PUBLIC_DIR)) {
    const leakTokens = [
      'store-official',
      'StoreOfficial',
      '/internal/store-official',
      '/api/store/internal/official',
      'BlueprintInspector',
    ];
    for (const file of walkFiles(OUT_PUBLIC_DIR).filter((f) => TEXT_EXTENSIONS.has(path.extname(f)))) {
      const content = fs.readFileSync(file, 'utf8');
      for (const token of leakTokens) {
        if (content.includes(token)) {
          console.error(`[FAIL] Internal token "${token}" leaked into public artifact ${path.relative(WEB_STORE_ROOT, file)}`);
          process.exit(1);
        }
      }
    }
  }

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        target: 'out-internal',
        basePath: '/internal/store-official',
        staticAssetRefsVerified: nextStaticRefs.length,
        robotsNoIndexNoFollow: true,
        zeroGradients: true,
      },
      null,
      2,
    ),
  );
}

main();
