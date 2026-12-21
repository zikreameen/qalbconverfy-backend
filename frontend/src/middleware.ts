import { NextResponse, type NextRequest } from "next/server";

/**
 * Same-origin API proxy.
 *
 * Rewrites alone are not enough here: a rewrite forwards the request without
 * `X-Forwarded-Proto`, so Django (SECURE_SSL_REDIRECT) answers with a 301 to the
 * public host, the browser asks this app again, and the two bounce forever
 * (ERR_TOO_MANY_REDIRECTS). This middleware proxies the request itself and sets
 * the headers Django needs, so the browser always stays on this origin.
 */
const PREFIXES = ["/api/v1", "/_allauth"];

export const config = {
  matcher: ["/api/v1/:path*", "/_allauth/:path*"],
};

export async function middleware(request: NextRequest) {
  const target = (process.env.API_PROXY_TARGET ?? process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");
  const { pathname, search } = request.nextUrl;

  if (!target) {
    return NextResponse.json(
      { error: { code: "api_not_configured", message: "API_PROXY_TARGET is not set on this deployment." } },
      { status: 503 },
    );
  }
  if (!PREFIXES.some((prefix) => pathname.startsWith(prefix))) {
    return NextResponse.next();
  }

  const upstreamUrl = new URL(`${pathname}${search}`, target);
  const headers = new Headers(request.headers);
  headers.set("host", upstreamUrl.host);
  headers.set("x-forwarded-host", request.headers.get("host") ?? upstreamUrl.host);
  headers.set("x-forwarded-proto", "https");
  headers.set("x-forwarded-for", request.headers.get("x-forwarded-for") ?? "");
  headers.delete("content-length");

  const hasBody = !["GET", "HEAD"].includes(request.method);

  const upstream = await fetch(upstreamUrl, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    redirect: "manual",
    cache: "no-store",
  });

  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.delete("content-encoding");
  responseHeaders.delete("content-length");
  responseHeaders.delete("transfer-encoding");

  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}
