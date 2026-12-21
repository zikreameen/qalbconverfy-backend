import type { NextConfig } from "next";

const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Type-checking is the gate; ESLint is not configured for this app yet.
  eslint: { ignoreDuringBuilds: true },
  async rewrites() {
    // Same-origin in production: the browser never talks cross-site, so the
    // session cookie stays host-only and CSRF stays simple. With no API base
    // configured (a preview deployment before the API exists) we skip the proxy
    // and the pages fall back to their empty states.
    if (!apiBase) return [];
    return [
      { source: "/api/v1/:path*", destination: `${apiBase}/api/v1/:path*` },
      { source: "/_allauth/:path*", destination: `${apiBase}/_allauth/:path*` },
    ];
  },
};

export default nextConfig;
