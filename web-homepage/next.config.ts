import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  generateBuildId: async () => "sage-web-v2",
  images: {
    unoptimized: true,
  },
  trailingSlash: false,
  poweredByHeader: false,
  productionBrowserSourceMaps: false,
  experimental: {
    globalNotFound: true,
  },
  webpack: (config, { isServer, webpack }) => {
    if (!isServer) {
      config.plugins.push({
        apply(compiler: {
          hooks: {
            compilation: {
              tap: (
                name: string,
                fn: (compilation: {
                  entrypoints: Map<string, unknown>;
                  hooks: {
                    processAssets: {
                      tap: (opts: { name: string; stage: number }, cb: () => void) => void;
                    };
                  };
                }) => void,
              ) => void;
            };
          };
        }) {
          compiler.hooks.compilation.tap("DeterministicEntrypointsPlugin", (compilation) => {
            compilation.hooks.processAssets.tap(
              {
                name: "DeterministicEntrypointsPlugin",
                stage: webpack.Compilation.PROCESS_ASSETS_STAGE_ANALYSE - 1,
              },
              () => {
                const sorted = [...compilation.entrypoints.entries()].sort(([a], [b]) =>
                  a < b ? -1 : a > b ? 1 : 0,
                );
                compilation.entrypoints.clear();
                for (const [key, value] of sorted) {
                  compilation.entrypoints.set(key, value);
                }
              },
            );
          });
        },
      });
    }
    return config;
  },
};

export default nextConfig;
