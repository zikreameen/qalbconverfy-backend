import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content, type Page } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function HashtagPage({ params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  const { cookieHeader } = await viewer();
  const content = await serverApi<Page<Content>>(
    `/api/v1/hashtags/${encodeURIComponent(key)}/content`,
    cookieHeader,
  );

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <h1 className="px-1 text-lg font-extrabold tracking-tight">
          <span className="bg-brand bg-clip-text text-transparent">#{key}</span>
        </h1>
        <p className="mb-3 px-1 text-xs text-muted">{content?.results?.length ?? 0} posts</p>
        <div className="space-y-3">
          {content?.results?.length ? (
            content.results.map((item) => <PostCard key={item.id} content={item} />)
          ) : (
            <p className="social-card p-10 text-center text-sm text-muted">
              Is hashtag par abhi kuch nahi hai.
            </p>
          )}
        </div>
      </main>
    </div>
  );
}
