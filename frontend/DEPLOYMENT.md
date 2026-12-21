# Deploying the frontend on Vercel

The app lives in `frontend/` inside this monorepo. Vercel builds it from that
subdirectory; nothing else in the repository is uploaded.

## 1. Import the project (one time)

1. Go to **vercel.com/new** → **Import Git Repository** → `zikreameen/qalbconverfy-backend`.
2. On the configure screen set:
   - **Root Directory:** `frontend` ← the important one
   - **Framework Preset:** Next.js (auto-detected from `frontend/vercel.json`)
   - **Build Command:** `npm run build` (default)
   - **Output:** `.next` (default)
   - **Install Command:** `npm ci`
3. **Environment Variables:**

   | Name | Value | When |
   | --- | --- | --- |
   | `API_PROXY_TARGET` | `https://<api-host>` (Render URL) | after the API is deployed — **read at build time**, so redeploy after changing it |
   | `NEXT_PUBLIC_SITE_URL` | your Vercel URL | for absolute OpenGraph links |

   The proxy is `src/middleware.ts`, not a rewrite: it forwards the request and
   sets `x-forwarded-proto: https`, which a rewrite cannot do. Without that header
   Django answers with a 301 to the public host, the browser asks this app again
   and you get `ERR_TOO_MANY_REDIRECTS`. Because middleware reads the target at
   runtime, changing this variable only needs a redeploy, not a rebuild.

   Do **not** set `NEXT_PUBLIC_API_BASE` any more. The browser must stay
   same-origin with this app: Next.js rewrites `/api/v1/*` and `/_allauth/*` to
   `API_PROXY_TARGET`, so the session cookie is first-party and `qalb_csrf` is
   readable by JavaScript. Calling the API host directly makes both of those
   impossible and login fails with a 403/CORS error.

   Leave `NEXT_PUBLIC_API_BASE` empty for the first deploy: the landing page,
   login form and the design system all render, and the data pages fall back to
   their empty states instead of erroring.
4. **Deploy.** First build takes about a minute; later pushes to `main` deploy
   automatically and pull requests get preview URLs.

## 2. What works without the API

| Route | Without `NEXT_PUBLIC_API_BASE` |
| --- | --- |
| `/` | fully (static) |
| `/login`, `/signup` | form renders; submit shows a friendly error |
| `/explore`, `/search` | page shell + empty state |
| `/home`, `/notifications`, `/settings` | redirect to `/login` (no session) |
| `/u/[handle]`, `/p/[id]` | 404 page (nothing to fetch) |

## 3. Connecting the Django API

The browser must stay same-origin, otherwise the session cookie and CSRF token
need cross-site settings. Two supported layouts:

**A. Same origin (recommended).** Point `qalbconverfy.zeaipc.in` at Vercel and
`api.qalbconverfy.zeaipc.in` at the backend, then leave `NEXT_PUBLIC_API_BASE`
empty and add a rewrite in `next.config.ts` to the API host. Cookies stay
host-only.

**B. Different origins (not recommended).** Only if you must call the API host
directly: set `NEXT_PUBLIC_API_BASE` **and** `API_PROXY_TARGET`, add
`django-cors-headers` with the frontend origin, and set
`SESSION_COOKIE_SAMESITE=None`, `CSRF_COOKIE_SAMESITE=None`,
`SESSION_COOKIE_SECURE=True` plus `DJANGO_CSRF_TRUSTED_ORIGINS`. Third-party
cookies are blocked in Safari and increasingly in Chrome, so this path breaks
for real users; prefer A.

## 3b. What the browser calls

Every request goes to the same origin as the page:

| Path | Handled by |
| --- | --- |
| `/api/v1/*` | proxied to `API_PROXY_TARGET` (Django) |
| `/_allauth/*` | proxied to `API_PROXY_TARGET` (allauth headless) |
| `/api/v1/csrf` | Django view that sets the `qalb_csrf` cookie before the first POST |

The client never hardcodes the API host; `src/lib/api.ts` uses relative paths in
the browser and `API_PROXY_TARGET` only on the server.

## 4. Vercel project settings that are already in the repo

`frontend/vercel.json` pins:

- `framework: nextjs`
- `regions: ["bom1"]` (Mumbai — closest to Indian users)
- security headers (`nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`)
- immutable caching for `/brand/*` (logo, icons, social card)

## 5. After the first deploy

- Set `NEXT_PUBLIC_SITE_URL` to the deployment URL so OpenGraph/Twitter cards use
  absolute links (the logo card is `public/brand/og.png`).
- Add the domain in **Settings → Domains** if you want `qalbconverfy.zeaipc.in`.
- Check **Deployments → Build Logs** if the build fails; CI runs the same
  `npm ci → tsc --noEmit → next build` so a green CI almost always means a green
  Vercel build.
