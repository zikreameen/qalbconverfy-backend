import Link from "next/link";

import { Nav } from "@/components/Nav";
import { serverApi, type Notification, type Page } from "@/lib/api";
import { requireViewer } from "@/lib/session";

export const dynamic = "force-dynamic";

const copy: Record<string, string> = {
  like: "ne aapki post pasand ki",
  comment: "ne comment kiya",
  reply: "ne jawab diya",
  save: "ne aapki post save ki",
  repost: "ne repost kiya",
  follow: "ne aapko follow kiya",
  follow_request: "ne follow request bheji",
  mention: "ne aapko mention kiya",
};

const tint: Record<string, string> = {
  like: "bg-magenta-500/10 text-magenta-600",
  comment: "bg-brand-500/10 text-brand-600",
  follow: "bg-violet-500/10 text-violet-700",
  mention: "bg-brand-500/10 text-brand-600",
};

export default async function NotificationsPage() {
  const { cookieHeader } = await requireViewer();
  const [inbox, unread] = await Promise.all([
    serverApi<Page<Notification>>("/api/v1/me/notifications", cookieHeader),
    serverApi<{ unread: number }>("/api/v1/me/notifications/unread-count", cookieHeader),
  ]);
  const items = inbox?.results ?? [];

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <header className="mb-3 flex items-center justify-between px-1">
          <h1 className="text-lg font-extrabold tracking-tight">Notifications</h1>
          <span className="rounded-full bg-white px-2.5 py-1 text-[11px] font-semibold text-muted ring-1 ring-line">
            {unread?.unread ?? 0} unread
          </span>
        </header>

        <ul className="space-y-2">
          {items.map((item) => (
            <li key={item.id} className={`social-card flex items-start gap-3 p-3.5 ${item.read_at ? "opacity-70" : ""}`}>
              <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-full text-xs font-bold ${tint[item.type] ?? "bg-slate-100 text-slate-600"}`}>
                {(item.actor?.name ?? "Q").slice(0, 1).toUpperCase()}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm">
                  <Link href={`/u/${item.actor?.handle ?? ""}`} className="font-semibold hover:underline">
                    {item.actor?.name ?? "Kisi ne"}
                  </Link>{" "}
                  <span className="text-slate-600">{copy[item.type] ?? item.type}</span>
                </p>
                <p className="text-[11px] text-muted">{new Date(item.created_at).toLocaleString("en-IN")}</p>
              </div>
              {item.content_id ? (
                <Link href={`/p/${item.content_id}`} className="btn-ghost rounded-lg px-2.5 py-1 text-[11px] font-medium">
                  Dekho
                </Link>
              ) : null}
            </li>
          ))}
        </ul>

        {!items.length ? (
          <p className="social-card p-10 text-center text-sm text-muted">
            Abhi koi notification nahi. Jab koi like ya comment karega, yahan dikhega.
          </p>
        ) : null}
      </main>
    </div>
  );
}
