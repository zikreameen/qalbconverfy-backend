# QalbConverfy frontend

Next.js 15 (App Router) + React 19 + Tailwind, talking to the Django API in this
same repository. Indian-language-first: English, Hindi and Urdu, with RTL for
Urdu and a Nastaliq font stack.

## Run it

```bash
cd frontend
npm ci
cp .env.example .env.local        # optional, defaults to http://localhost:8000
npm run dev                       # http://localhost:3000
```

The backend must be running (`uv run python manage.py runserver 8000` from the
repository root). The Next.js rewrites forward `/api/v1/*` and `/_allauth/*` to
it, so the browser is always same-origin and the session cookie stays host-only.

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | dev server with hot reload |
| `npm run build` | production build (this is what CI runs) |
| `npm run start` | serve the build |
| `npm run typecheck` | `tsc --noEmit`, strict |

## Design language

- **Palette:** ink `#0F1B2D`, ivory `#FAF6EF`, parchment `#F2EADC`, marigold
  `#E8A33D`, rose `#C2455B`, emerald `#1F7A5C`.
- **Type:** Fraunces (display, with a serif fallback) + Inter (UI) + Noto
  Nastaliq Urdu for Urdu text. No web-font network calls at build time.
- **Motifs:** a jaali dot pattern and an arch radius (`arch-top`) borrowed from
  screen architecture, used sparingly so the feed still reads as a feed.
- **Mood:** warm, quiet, "Sukoon Mode" — chronological, no infinite-scroll
  tricks, no autoplay.

## Screens

| Route | Purpose |
| --- | --- |
| `/` | landing: promise, three pillars, CTA |
| `/login`, `/signup` | session login; signup collects DOB + consent, then email code |
| `/home` | following feed + composer |
| `/explore` | trending (score ordered by the API) |
| `/search` | captions and Mehfils |
| `/u/[handle]` | public Mehfil profile + content + follow button |
| `/p/[id]` | single post and its one-level comment thread |
| `/notifications` | inbox with unread count |
| `/settings` | channels, quiet hours, digest, devices, delete request |
| `/moderation` | staff queue with the 3-hour SLA (403 for everyone else) |

## Auth model

Cookie-based, no tokens in storage: the API sets a host-only session cookie and a
`qalb_csrf` cookie; `src/lib/api.ts` echoes that token in `X-CSRFToken` on every
unsafe request. Server components forward the visitor's cookies to the API, so a
logged-out visitor simply sees the public pages.

## What is not here yet

- Chat (needs a WebSocket layer on the backend; M2-M11 are REST).
- Media upload UI (the API supports signed direct uploads; the composer currently
  posts text/community content only).
- Story rail and video player beyond the basic `<video>` element.
- Automated component tests; CI runs typecheck + build for now.
