import Link from "next/link";

import type { Content } from "@/lib/api";

function topHashtags(items: Content[]): { key: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const item of items) {
    for (const tag of item.hashtags ?? []) {
      counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([key, count]) => ({ key, count }));
}

export function RightRail({ trending }: { trending: Content[] }) {
  const tags = topHashtags(trending);
  return (
    <aside className="sticky top-6 hidden w-[300px] shrink-0 space-y-4 xl:block">
      <section className="social-card p-4">
        <h2 className="mb-3 text-sm font-bold">Aaj ke hashtags</h2>
        {tags.length ? (
          <ul className="space-y-2">
            {tags.map((tag) => (
              <li key={tag.key}>
                <Link href={`/hashtag/${tag.key}`} className="flex items-center justify-between gap-2 text-sm">
                  <span className="font-medium text-violet-700">#{tag.key}</span>
                  <span className="text-xs text-muted">{tag.count} posts</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">Abhi koi hashtag trend nahi kar raha.</p>
        )}
      </section>

      <section className="social-card p-4">
        <h2 className="mb-2 text-sm font-bold">QalbConverfy ke baare mein</h2>
        <p className="text-xs leading-relaxed text-muted">
          Indian-language-first platform. Hindi, Hinglish aur Urdu pehle. Sukoon Mode
          mein feed chronological rehta hai — koi engagement trap nahi.
        </p>
        <p className="mt-3 text-[11px] text-muted">
          Grievance officer aur 3-ghante ka SLA: <Link href="/settings" className="text-brand-600">settings</Link>
        </p>
      </section>

      <footer className="px-2 text-[11px] leading-relaxed text-muted">
        © 2026 ZEAIPC · Terms · Privacy · DPDP
      </footer>
    </aside>
  );
}
