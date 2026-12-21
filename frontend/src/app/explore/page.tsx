import Link from "next/link";

import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { RightRail } from "@/components/RightRail";
import { serverApi, type Content } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

const tabs = [
  { key: "all", label: "Sab" },
  { key: "video", label: "Videos" },
  { key: "loop", label: "Loops" },
  { key: "post", label: "Posts" },
] as const;

export default async function ExplorePage({
  searchParams,
}: {
  searchParams: Promise<{ kind?: string }>;
}) {
  const { kind = "all" } = await searchParams;
  const { cookieHeader } = await viewer();
  const trending = await serverApi<{ results: Content[] }>("/api/v1/feed/explore?limit=30", cookieHeader);
  const items = (trending?.results ?? []).filter((item) => kind === "all" || item.kind === kind);

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <h1 className="px-1 text-lg font-extrabold tracking-tight">Explore</h1>
        <p className="mb-3 px-1 text-xs text-muted">Aaj jo dil ko chhoo raha hai.</p>

        <div className="mb-3 flex gap-1.5 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {tabs.map((tab) => (
            <Link
              key={tab.key}
              href={tab.key === "all" ? "/explore" : `/explore?kind=${tab.key}`}
              className={`shrink-0 rounded-xl px-3.5 py-2 text-sm font-medium transition sm:py-1.5 ${
                kind === tab.key ? "btn-brand" : "btn-ghost"
              }`}
            >
              {tab.label}
            </Link>
          ))}
        </div>

        <div className="space-y-3">
          {items.length ? (
            items.map((content) => <PostCard key={content.id} content={content} />)
          ) : (
            <p className="social-card p-10 text-center text-sm text-muted">
              Is section mein abhi kuch nahi hai.
            </p>
          )}
        </div>
      </main>
      <div className="hidden xl:block">
        <RightRail trending={trending?.results ?? []} />
      </div>
    </div>
  );
}
