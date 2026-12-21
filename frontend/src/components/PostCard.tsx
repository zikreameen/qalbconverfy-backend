import Link from "next/link";

import { PostActions } from "@/components/PostActions";
import type { Content } from "@/lib/api";

function timeAgo(iso: string | null): string {
  if (!iso) return "abhi";
  const seconds = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`;
  if (seconds < 604800) return `${Math.floor(seconds / 86400)}d`;
  return new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
}

/** Captions keep their hashtags and mentions clickable, like the reference. */
function Caption({ text }: { text: string }) {
  const parts = text.split(/(\s+)/);
  return (
    <>
      {parts.map((part, index) => {
        if (part.startsWith("#") && part.length > 1) {
          return (
            <Link key={index} href={`/hashtag/${part.slice(1).toLowerCase()}`} className="font-medium text-violet-700 hover:underline">
              {part}
            </Link>
          );
        }
        if (part.startsWith("@") && part.length > 1) {
          return (
            <Link key={index} href={`/u/${part.slice(1).toLowerCase()}`} className="font-medium text-brand-600 hover:underline">
              {part}
            </Link>
          );
        }
        return <span key={index}>{part}</span>;
      })}
    </>
  );
}

export function PostCard({ content }: { content: Content }) {
  const isUrdu = content.language === "ur";
  const media = content.media ?? [];
  const [first, ...rest] = media;

  return (
    <article className="social-card w-full overflow-hidden">
      <header className="flex items-center gap-3 px-3 py-3 sm:px-4">
        <Link href={`/u/${content.mehfil.handle}`} className="flex min-w-0 flex-1 items-center gap-3">
          <span className="brand-ring grid h-11 w-11 shrink-0 place-items-center rounded-full">
            <span className="grid h-[38px] w-[38px] place-items-center overflow-hidden rounded-full bg-white text-sm font-bold text-ink">
              {content.mehfil.avatar_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={content.mehfil.avatar_url} alt="" className="h-full w-full object-cover" />
              ) : (
                content.mehfil.name.slice(0, 1).toUpperCase()
              )}
            </span>
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold text-ink">@{content.mehfil.handle}</span>
            <span className="block truncate text-xs text-muted">
              {content.mehfil.name} · {timeAgo(content.published_at)}
            </span>
          </span>
        </Link>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
          {content.kind}
        </span>
      </header>

      {content.caption ? (
        <p className={`whitespace-pre-line px-3 pb-3 text-[15px] sm:px-4 leading-relaxed text-ink ${isUrdu ? "urdu text-right" : ""}`}>
          <Caption text={content.caption} />
        </p>
      ) : null}

      {first ? (
        <div className="px-3">
          <div className="overflow-hidden rounded-2xl bg-slate-950">
            {first.type === "video" ? (
              <video
                className="max-h-[70vh] w-full object-contain sm:max-h-[560px]"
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
                className="max-h-[70vh] w-full object-cover sm:max-h-[600px]"
                loading="lazy"
              />
            )}
          </div>
          {rest.length ? (
            <div className="mt-1.5 grid grid-cols-2 gap-1.5">
              {rest.slice(0, 2).map((item) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={item.url} src={item.url} alt="" className="h-28 w-full rounded-xl object-cover sm:h-40" loading="lazy" />
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      <PostActions
        contentId={content.id}
        likeCount={content.like_count}
        commentCount={content.comment_count}
        saveCount={content.save_count}
      />

      <div className="border-t border-line px-4 py-2">
        <Link href={`/p/${content.id}`} className="text-xs font-medium text-brand-600 hover:underline">
          Baatein dekho ({content.comment_count})
        </Link>
      </div>
    </article>
  );
}

export function PostSkeleton() {
  return (
    <div className="social-card p-4">
      <div className="flex items-center gap-3">
        <div className="skeleton h-11 w-11 rounded-full" />
        <div className="flex-1 space-y-2">
          <div className="skeleton h-3 w-32 rounded" />
          <div className="skeleton h-2.5 w-20 rounded" />
        </div>
      </div>
      <div className="skeleton mt-4 h-3 w-full rounded" />
      <div className="skeleton mt-2 h-3 w-4/5 rounded" />
      <div className="skeleton mt-4 h-56 w-full rounded-2xl" />
    </div>
  );
}
