import Link from "next/link";

import type { Content } from "@/lib/api";

function timeAgo(iso: string | null): string {
  if (!iso) return "just now";
  const seconds = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  const units: [number, string][] = [
    [60, "s"],
    [3600, "m"],
    [86400, "h"],
    [604800, "d"],
  ];
  if (seconds < 60) return `${seconds}s`;
  for (let i = 0; i < units.length; i += 1) {
    const [limit, suffix] = units[i];
    if (seconds < limit) {
      const divisor = i === 0 ? 1 : units[i - 1][0];
      return `${Math.floor(seconds / divisor)}${suffix}`;
    }
  }
  return new Date(iso).toLocaleDateString();
}

export function PostCard({ content }: { content: Content }) {
  const isUrdu = content.language === "ur";
  const first = content.media?.[0];

  return (
    <article className="overflow-hidden rounded-2xl border border-line bg-white shadow-card">
      <header className="flex items-center gap-3 px-4 pt-4">
        <Link
          href={`/u/${content.mehfil.handle}`}
          className="grid h-10 w-10 place-items-center rounded-full bg-parchment text-sm font-semibold text-ink"
        >
          {content.mehfil.name.slice(0, 1).toUpperCase()}
        </Link>
        <div className="min-w-0">
          <Link href={`/u/${content.mehfil.handle}`} className="block truncate text-sm font-semibold">
            {content.mehfil.name}
          </Link>
          <p className="text-xs text-inkSoft/70">
            @{content.mehfil.handle} · {timeAgo(content.published_at)}
          </p>
        </div>
        <span className="ml-auto rounded-full bg-parchment px-2 py-0.5 text-[10px] uppercase tracking-wider text-inkSoft">
          {content.kind}
        </span>
      </header>

      {content.caption ? (
        <p className={`whitespace-pre-line px-4 py-3 text-[15px] leading-relaxed ${isUrdu ? "urdu text-right" : ""}`}>
          {content.caption}
        </p>
      ) : null}

      {first ? (
        <div className="border-y border-line bg-parchment/40">
          {first.type === "video" ? (
            <video
              className="max-h-[520px] w-full bg-black object-contain"
              src={first.url}
              poster={first.thumbnail_url ?? undefined}
              controls
              playsInline
              preload="metadata"
            />
          ) : (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={first.url}
              alt={content.caption.slice(0, 80) || "QalbConverfy post"}
              className="max-h-[560px] w-full object-cover"
              loading="lazy"
            />
          )}
        </div>
      ) : null}

      <footer className="flex items-center gap-5 px-4 py-3 text-sm text-inkSoft">
        <span aria-label="likes">♡ {content.like_count}</span>
        <span aria-label="comments">◌ {content.comment_count}</span>
        <span aria-label="saves">⌑ {content.save_count}</span>
        <Link href={`/p/${content.id}`} className="ml-auto text-xs text-rose hover:underline">
          Open
        </Link>
      </footer>
    </article>
  );
}

export function PostSkeleton() {
  return (
    <div className="rounded-2xl border border-line bg-white p-4">
      <div className="flex items-center gap-3">
        <div className="skeleton h-10 w-10 rounded-full" />
        <div className="flex-1 space-y-2">
          <div className="skeleton h-3 w-32 rounded" />
          <div className="skeleton h-2.5 w-20 rounded" />
        </div>
      </div>
      <div className="skeleton mt-4 h-3 w-full rounded" />
      <div className="skeleton mt-2 h-3 w-4/5 rounded" />
      <div className="skeleton mt-4 h-40 w-full rounded-xl" />
    </div>
  );
}
