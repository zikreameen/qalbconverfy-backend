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

export default async function NotificationsPage() {
  const { cookieHeader } = await requireViewer();
  const [inbox, unread] = await Promise.all([
    serverApi<Page<Notification>>("/api/v1/me/notifications", cookieHeader),
    serverApi<{ unread: number }>("/api/v1/me/notifications/unread-count", cookieHeader),
  ]);

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <header className="mb-5 flex items-baseline justify-between">
          <h1 className="font-display text-2xl">Notifications</h1>
          <span className="rounded-full bg-parchment px-2.5 py-1 text-xs text-inkSoft">
            {unread?.unread ?? 0} unread
          </span>
        </header>

        <ul className="space-y-2">
          {(inbox?.results ?? []).map((item) => (
            <li
              key={item.id}
              className={`flex items-start gap-3 rounded-xl border border-line p-3 text-sm ${
                item.read_at ? "bg-white/60" : "bg-white"
              }`}
            >
              <span className="mt-0.5 grid h-8 w-8 place-items-center rounded-full bg-parchment text-xs font-semibold">
                {(item.actor?.name ?? "Q").slice(0, 1).toUpperCase()}
              </span>
              <div className="min-w-0">
                <p>
                  <Link href={`/u/${item.actor?.handle ?? ""}`} className="font-medium hover:underline">
                    {item.actor?.name ?? "Kisi ne"}
                  </Link>{" "}
                  {copy[item.type] ?? item.type}
                </p>
                <p className="text-xs text-inkSoft/60">
                  {new Date(item.created_at).toLocaleString()}
                </p>
              </div>
              {item.content_id ? (
                <Link href={`/p/${item.content_id}`} className="ml-auto text-xs text-rose hover:underline">
                  Dekho
                </Link>
              ) : null}
            </li>
          ))}
        </ul>

        {!(inbox?.results ?? []).length ? (
          <p className="rounded-2xl border border-dashed border-line bg-white/60 p-10 text-center text-sm text-inkSoft">
            Abhi koi notification nahi. Jab koi like ya comment karega, yahan dikhega.
          </p>
        ) : null}
      </main>
    </div>
  );
}
