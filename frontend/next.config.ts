import type { NextConfig } from "next";

/**
 * The browser must stay same-origin with this app, otherwise the session cookie
 * is third-party and the CSRF cookie cannot be read by JavaScript. The proxy that
 * makes that work lives in src/middleware.ts (see the note on rewrites below).
 */
const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Type-checking is the gate; ESLint is not configured for this app yet.
  eslint: { ignoreDuringBuilds: true },
  // The API proxy lives in src/middleware.ts: it forwards the request itself so
  // it can set `x-forwarded-proto: https` (a rewrite cannot) and so the target is
  // read at runtime instead of being baked into the build.
};

export default nextConfig;
