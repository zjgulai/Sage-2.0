import path from 'node:path';
import type { NextConfig } from 'next';

const isDev = process.env.NODE_ENV === 'development';
const enableInspector =
  process.env.NEXT_PUBLIC_ENABLE_INSPECTOR === 'true' ||
  process.env.NEXT_PUBLIC_ENABLE_BLUEPRINT_INSPECTOR === 'true';

const nextConfig: NextConfig = {
  ...(isDev ? {} : { output: 'export' }),
  basePath: '/store',
  trailingSlash: true,
  images: {
    unoptimized: true,
  },
  poweredByHeader: false,
  productionBrowserSourceMaps: false,
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_ENABLE_INSPECTOR: enableInspector ? 'true' : 'false',
  },
  webpack(config) {
    config.resolve = config.resolve ?? {};
    config.resolve.alias = {
      ...(config.resolve.alias ?? {}),
      '@sage/inspector-slot': enableInspector
        ? path.resolve(__dirname, 'inspector/InspectorCapsuleBar.tsx')
        : path.resolve(__dirname, 'src/components/shell/EmptyInspectorSlot.tsx'),
    };
    return config;
  },
  ...(isDev
    ? {
        async rewrites() {
          const backend = process.env.SAGE_BACKEND_ORIGIN ?? 'http://127.0.0.1:8000';
          return [
            { source: '/api/:path*', destination: `${backend}/api/:path*`, basePath: false },
            { source: '/oauth/:path*', destination: `${backend}/oauth/:path*`, basePath: false },
            { source: '/mcp/:path*', destination: `${backend}/mcp/:path*`, basePath: false },
            { source: '/pages/:path*', destination: `${backend}/pages/:path*`, basePath: false },
            { source: '/assets/:path*', destination: `${backend}/assets/:path*`, basePath: false },
            { source: '/install/:path*', destination: `${backend}/install/:path*`, basePath: false },
          ];
        },
      }
    : {}),
};

export default nextConfig;
