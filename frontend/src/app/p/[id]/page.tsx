import { notFound } from "next/navigation";

import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content, type Page } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

type Comment = {
  id: string;
  author: { handle: string; name: string };
  text: string;
  created_at: string;
  replies: Comment[];
};

export default async function PostPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { cookieHeader } = await viewer();

  const content = await serverApi<Content>(`/api/v1/content/${id}`, cookieHeader);
  if (!content) notFound();

  const comments = await serverApi<Page<Comment>>(
    `/api/v1/content/${id}/comments/list`,
    cookieHeader,
  );

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <PostCard content={content} />

        <section className="mt-6">
          <h2 className="mb-3 font-display text-lg">
            Baatein <span className="text-sm text-inkSoft/60">({content.comment_count})</span>
          </h2>
          <ul className="space-y-3">
            {(comments?.results ?? []).map((comment) => (
              <li key={comment.id} className="rounded-xl border border-line bg-white p-3">
                <p className="text-xs text-inkSoft/70">
                  <span className="font-medium text-ink">{comment.author.name}</span> @{comment.author.handle}
                </p>
                <p className="mt-1 whitespace-pre-line text-sm">{comment.text}</p>
                {comment.replies?.length ? (
                  <ul className="mt-2 space-y-2 border-l-2 border-line pl-3">
                    {comment.replies.map((reply) => (
                      <li key={reply.id} className="text-sm">
                        <span className="text-xs text-inkSoft/70">{reply.author.name}: </span>
                        {reply.text}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
          {!(comments?.results ?? []).length ? (
            <p className="rounded-2xl border border-dashed border-line bg-white/60 p-8 text-center text-sm text-inkSoft">
              Pehli baat aapki ho sakti hai.
            </p>
          ) : null}
        </section>
      </main>
    </div>
  );
}
