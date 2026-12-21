/**
 * One API client for the whole app.
 *
 * Auth is cookie based: the browser holds the session cookie and we echo the
 * CSRF token from the `qalb_csrf` cookie on every unsafe request. Nothing here
 * ever touches a token in localStorage.
 */

/**
 * Browser calls are always same-origin: Next.js rewrites proxy them to Django.
 * Server components cannot use a relative URL, so they call the API host
 * directly (API_PROXY_TARGET, falling back to NEXT_PUBLIC_API_BASE).
 */
const BROWSER_BASE = "";
const SERVER_BASE = (
  process.env.API_PROXY_TARGET ??
  process.env.NEXT_PUBLIC_API_BASE ??
  ""
).replace(/\/$/, "");

export const API_BASE = BROWSER_BASE;

export type ApiError = { code: string; message: string; details?: unknown; status: number };

export class ApiFailure extends Error {
  readonly error: ApiError;
  constructor(error: ApiError) {
    super(error.message);
    this.error = error;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

/**
 * Django only sets the CSRF cookie on a rendered view, so ask for it once before
 * the first unsafe request instead of failing the login with a 403.
 */
let csrfPromise: Promise<void> | null = null;

async function ensureCsrf(): Promise<void> {
  if (typeof document === "undefined" || readCookie("qalb_csrf")) return;
  if (!csrfPromise) {
    csrfPromise = fetch(`${BROWSER_BASE}/api/v1/csrf`, {
      credentials: "include",
      headers: { Accept: "application/json" },
    })
      .then(() => undefined)
      .catch(() => undefined);
  }
  await csrfPromise;
}

export async function api<T>(
  path: string,
  init: RequestInit & { json?: unknown } = {},
): Promise<T> {
  const { json, headers, ...rest } = init;
  const method = (rest.method ?? (json ? "POST" : "GET")).toUpperCase();
  if (method !== "GET" && method !== "HEAD") await ensureCsrf();
  const csrf = readCookie("qalb_csrf");

  const response = await fetch(`${BROWSER_BASE}${path}`, {
    ...rest,
    method,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...(json ? { "Content-Type": "application/json" } : {}),
      ...(csrf && method !== "GET" ? { "X-CSRFToken": csrf } : {}),
      ...(headers ?? {}),
    },
    body: json ? JSON.stringify(json) : rest.body,
    cache: "no-store",
  });

  const text = await response.text();
  const payload = text ? (JSON.parse(text) as unknown) : null;

  if (!response.ok) {
    const envelope = payload as { error?: { code?: string; message?: string; details?: unknown } } | null;
    throw new ApiFailure({
      status: response.status,
      code: envelope?.error?.code ?? "request_failed",
      message: envelope?.error?.message ?? `Request failed (${response.status})`,
      details: envelope?.error?.details,
    });
  }
  return payload as T;
}

/** Server components read the same endpoints, forwarding the visitor's cookies. */
export async function serverApi<T>(path: string, cookieHeader: string): Promise<T | null> {
  try {
    const response = await fetch(`${BROWSER_BASE}${path}`, {
      headers: { Accept: "application/json", ...(cookieHeader ? { cookie: cookieHeader } : {}) },
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as T;
  } catch {
    return null; // the API being down must not break the page shell
  }
}

// ---------------------------------------------------------------------------
// Shapes (only what the UI reads)
// ---------------------------------------------------------------------------
export type MehfilRef = { mehfil_id: string; handle: string; name: string; avatar_url: string | null };

export type Media = {
  type: "image" | "video" | "audio";
  url: string;
  width: number | null;
  height: number | null;
  thumbnail_url: string | null;
};

export type Content = {
  id: string;
  mehfil: MehfilRef;
  kind: "post" | "loop" | "video" | "story" | "community";
  caption: string;
  language: string;
  media: Media[];
  hashtags: string[];
  mentions: string[];
  like_count: number;
  comment_count: number;
  save_count: number;
  repost_count: number;
  view_count: number;
  published_at: string | null;
  expires_at: string | null;
};

export type Page<T> = { results: T[]; next: string | null; previous: string | null };

export type Notification = {
  id: string;
  type: string;
  actor: MehfilRef | null;
  content_id: string | null;
  read_at: string | null;
  created_at: string;
};

export type SessionUser = {
  id: string;
  display: string;
  email: string;
  display_name: string;
  status: string;
  is_minor: boolean;
};

export type SessionState = { authenticated: boolean; user: SessionUser | null };

export async function currentSession(): Promise<SessionState> {
  try {
    const body = await api<{ meta?: { is_authenticated?: boolean }; data?: { user?: SessionUser } }>(
      "/_allauth/browser/v1/auth/session",
    );
    return { authenticated: Boolean(body.meta?.is_authenticated), user: body.data?.user ?? null };
  } catch {
    return { authenticated: false, user: null };
  }
}
