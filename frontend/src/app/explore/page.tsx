import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function ExplorePage() {
  const { cookieHeader } = await viewer();
  const trending = await serverApi<{ results: Content[] }>(
    "/api/v1/feed/explore?limit=20",
    cookieHeader,
  );

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <h1 className="font-display text-2xl">Explore</h1>
        <p className="mb-5 text-xs text-inkSoft/70">
          Aaj jo dil ko chhoo raha hai — likes, comments aur saves se.
        </p>
        <div className="space-y-4">
          {trending?.results?.length ? (
            trending.results.map((content) => <PostCard key={content.id} content={content} />)
          ) : (
            <p className="rounded-2xl border border-dashed border-line bg-white/60 p-10 text-center text-sm text-inkSoft">
              Trending abhi khaali hai — thodi der baad dekho.
            </p>
          )}
        </div>
      </main>
    </div>
  );
}
