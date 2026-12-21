import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { serverApi, type SessionUser } from "@/lib/api";

export type Viewer = { user: SessionUser | null; cookieHeader: string };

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
  return { user: body?.meta?.is_authenticated ? (body.data?.user ?? null) : null, cookieHeader };
}

export async function requireViewer(): Promise<Viewer> {
  const current = await viewer();
  if (!current.user) redirect("/login");
  return current;
}
