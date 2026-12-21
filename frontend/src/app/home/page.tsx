import Link from "next/link";

import { Composer } from "@/components/Composer";
import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { RightRail } from "@/components/RightRail";
import { StoryRail } from "@/components/StoryRail";
import { serverApi, type Content, type Page } from "@/lib/api";
import { requireViewer } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const { user, cookieHeader } = await requireViewer();
  const [feed, trending] = await Promise.all([
    serverApi<Page<Content>>("/api/v1/feed/following", cookieHeader),
    serverApi<{ results: Content[] }>("/api/v1/feed/explore?limit=24", cookieHeader),
  ]);

  const posts = feed?.results ?? [];
  const stories = (trending?.results ?? []).filter((item) => item.kind === "story");

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <div className="mb-3 flex items-baseline justify-between px-1">
          <h1 className="text-lg font-extrabold tracking-tight">
            Salaam, {user?.display_name?.split(" ")[0] ?? "dost"}
          </h1>
          <span className="rounded-full bg-white px-2.5 py-1 text-[11px] font-medium text-muted ring-1 ring-line">
            Sukoon Mode
          </span>
        </div>

        <div className="space-y-3">
          <StoryRail stories={stories} />
          <Composer initial={user?.display_name} />
          {posts.length ? (
            posts.map((content) => <PostCard key={content.id} content={content} />)
          ) : (
            <div className="social-card p-10 text-center">
              <p className="text-base font-bold">Feed khaali hai</p>
              <p className="mt-1 text-sm text-muted">Kuch Mehfils follow karo — ya pehla post tumhara ho.</p>
              <Link href="/explore" className="btn-brand mt-4 inline-block rounded-xl px-5 py-2.5 text-sm font-semibold">
                Explore kholo
              </Link>
            </div>
          )}
        </div>
      </main>
      <div className="hidden xl:block">
        <RightRail trending={trending?.results ?? []} />
      </div>
    </div>
  );
}
