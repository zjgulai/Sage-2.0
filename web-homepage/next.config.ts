import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  images: {
    unoptimized: true,
  },
  trailingSlash: false,
  poweredByHeader: false,
  productionBrowserSourceMaps: false,
  experimental: {
    globalNotFound: true,
  },
};

export default nextConfig;
