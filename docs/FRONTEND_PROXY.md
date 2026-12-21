# Frontend proxy (Next.js on Vercel) → this backend

The SPA and this API share one origin: `https://qalbconverfy.zeaipc.in`. Next.js
forwards `/api/v1/*` and `/_allauth/*` to the backend, so the browser never makes
a cross-site request. That keeps the session cookie **host-only** and keeps CSRF
simple.

```
browser ──https──▶ Vercel (Next.js) ──https──▶ Django (gunicorn/uvicorn)
                    adds X-Forwarded-For
```

## 1. Next.js rewrites

`next.config.js` (or `next.config.mjs`):

```js
const BACKEND_URL = process.env.BACKEND_URL; // e.g. https://api.qalbconverfy.zeaipc.in

/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    if (!BACKEND_URL) {
      throw new Error('BACKEND_URL is not set');
    }
    return [
      { source: '/api/v1/:path*', destination: `${BACKEND_URL}/api/v1/:path*` },
      { source: '/_allauth/:path*', destination: `${BACKEND_URL}/_allauth/:path*` },
      // The admin is staff-only; keep it on the backend host, not the public one.
    ];
  },
};

module.exports = nextConfig;
```

Set `BACKEND_URL` in the Vercel project (Production + Preview). Never expose it
to the client: it is read at build/run time on the server only.

Because Next.js proxies, the browser sees only `qalbconverfy.zeaipc.in`:

- `Set-Cookie: qalb_session=…; Path=/; HttpOnly; Secure; SameSite=Lax` — no
  `Domain` attribute, so it is host-only and cannot be replayed to another
  subdomain.
- `qalb_csrf` is the only cookie JavaScript may read.

## 2. Required backend environment

```bash
# The backend host the proxy connects to, plus the public host for the admin.
DJANGO_ALLOWED_HOSTS=api.qalbconverfy.zeaipc.in,qalbconverfy.zeaipc.in

# The origin the browser actually uses. Required for every unsafe request.
DJANGO_CSRF_TRUSTED_ORIGINS=https://qalbconverfy.zeaipc.in

# The proxy appends the client address to X-Forwarded-For.
TRUST_X_FORWARDED_FOR=true

# How many of the right-most X-Forwarded-For hops are ours.
# 1 = a single Vercel/Next hop. Use 2 only if you add another proxy in front.
TRUSTED_PROXY_COUNT=1

PUBLIC_HOST=qalbconverfy.zeaipc.in
PUBLIC_BASE_URL=https://qalbconverfy.zeaipc.in
```

**Do not** set `TRUSTED_PROXY_COUNT` higher than the real number of proxies:
with a larger count the resolver falls back to `REMOTE_ADDR` (the proxy), which
weakens per-IP rate limiting. With a smaller count it would trust an entry the
attacker can write — that is why the code counts from the right and never uses
the left-most value.

If the backend is reachable directly (not only through the proxy), set
`TRUST_X_FORWARDED_FOR=false`; otherwise a client could spoof its own address.

## 3. CSRF flow for the SPA

```ts
// 1. Read the CSRF cookie (it is not HttpOnly, by design).
function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)qalb_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

// 2. Send it on every unsafe request, and always send cookies.
await fetch('/api/v1/mehfils', {
  method: 'POST',
  credentials: 'include',
  headers: {
    'Content-Type': 'application/json',
    'X-CSRFToken': csrfToken(),
  },
  body: JSON.stringify({ handle: 'arman', name: 'Arman' }),
});
```

- `GET /api/v1/me` on app start is a cheap way to make sure the cookie exists
  (Django sets `qalb_csrf` on the first response that needs it).
- On `403` with `error.code === "csrf_failed"`: re-fetch a page or `GET /api/v1/me`,
  read the cookie again and retry once.
- Sign-in, sign-up and logout live under `/_allauth/browser/v1/…` and follow the
  same rule: `credentials: 'include'` and `X-CSRFToken` on `POST`/`DELETE`.

## 4. Rate limiting behind the proxy

Every limit (login, signup, OTP, password reset, public reads) keys on the IP
resolved by `apps.accounts.utils.client_ip`, i.e. the entry
`TRUSTED_PROXY_COUNT` from the right of `X-Forwarded-For`. Two consequences:

- Vercel adds one hop, so the resolved value is the real browser address.
- A client that sends its own `X-Forwarded-For` cannot escape a limit: the value
  it controls stays to the left of the proxy's entry and is never read.

## 5. Cookies at a glance

| Cookie | HttpOnly | Secure | SameSite | Domain | Purpose |
| --- | --- | --- | --- | --- | --- |
| `qalb_session` | yes | yes | Lax | host-only | Django session (8 h idle window) |
| `qalb_csrf` | no | yes | Lax | host-only | CSRF token for `X-CSRFToken` |

Both are `Path=/`. Logout (`DELETE /_allauth/browser/v1/auth/session`) destroys
the server-side session; the device list under `/api/v1/me/sessions` shows what
is still signed in.
