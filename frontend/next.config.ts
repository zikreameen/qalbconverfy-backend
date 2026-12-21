import type { NextConfig } from "next";

/**
 * The browser must stay same-origin with this app, otherwise the session cookie
 * is third-party and the CSRF cookie cannot be read by JavaScript. So Next.js
 * proxies the API paths to the Django service and the client always calls
 * relative URLs.
 */
const proxyTarget = (process.env.API_PROXY_TARGET ?? process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Type-checking is the gate; ESLint is not configured for this app yet.
  eslint: { ignoreDuringBuilds: true },
  async rewrites() {
    if (!proxyTarget) return [];
    return [
      { source: "/api/v1/:path*", destination: `${proxyTarget}/api/v1/:path*` },
      { source: "/_allauth/:path*", destination: `${proxyTarget}/_allauth/:path*` },
    ];
  },
};

export default nextConfig;
