import Link from "next/link";

import { Composer } from "@/components/Composer";
import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content, type Page } from "@/lib/api";
import { requireViewer } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const { user, cookieHeader } = await requireViewer();
  const feed = await serverApi<Page<Content>>("/api/v1/feed/following", cookieHeader);

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <header className="mb-5 flex items-baseline justify-between">
          <div>
            <h1 className="font-display text-2xl">Salaam, {user?.display_name?.split(" ")[0]}</h1>
            <p className="text-xs text-inkSoft/70">Sukoon Mode: newest first, koi algorithm nahi.</p>
          </div>
          <Link href="/explore" className="text-xs text-rose hover:underline">
            Explore →
          </Link>
        </header>

        <Composer />

        <section className="mt-6 space-y-4" aria-live="polite">
          {feed?.results?.length ? (
            feed.results.map((content) => <PostCard key={content.id} content={content} />)
          ) : (
            <div className="rounded-2xl border border-dashed border-line bg-white/60 p-10 text-center">
              <p className="font-display text-xl">Abhi feed khaali hai</p>
              <p className="mt-2 text-sm text-inkSoft">
                Kuch Mehfils follow karo — ya pehla post tumhara ho.
              </p>
              <Link
                href="/explore"
                className="mt-4 inline-block rounded-full bg-ink px-5 py-2 text-sm text-ivory"
              >
                Explore kholo
              </Link>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
