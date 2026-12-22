import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { serverApi, type SessionUser } from "@/lib/api";

export type Viewer = { user: SessionUser | null; cookieHeader: string; hasMehfil: boolean };

export async function viewer(): Promise<Viewer> {
  const store = await cookies();
  const cookieHeader = store
    .getAll()
    .map((cookie) => `${cookie.name}=${cookie.value}`)
    .join("; ");
  const body = await serverApi<{ meta?: { is_authenticated?: boolean }; data?: { user?: SessionUser } }>(
    "/_allauth/browser/v1/auth/session",
    cookieHeader,
  );
  const user = body?.meta?.is_authenticated ? (body.data?.user ?? null) : null;
  let hasMehfil = false;
  if (user) {
    const mehfil = await serverApi<{ handle?: string }>("/api/v1/mehfils/me", cookieHeader);
    hasMehfil = Boolean(mehfil?.handle);
  }
  return { user, cookieHeader, hasMehfil };
}

/**
 * Signed in *and* has a Mehfil. A verified account without a handle goes to the
 * claim screen instead of an empty feed — that is the missing step that made the
 * post-signup flow feel broken.
 */
export async function requireViewer(): Promise<Viewer> {
  const current = await viewer();
  if (!current.user) redirect("/login");
  if (!current.hasMehfil) redirect("/claim-handle");
  return current;
}
