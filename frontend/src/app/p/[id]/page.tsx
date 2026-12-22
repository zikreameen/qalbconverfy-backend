import { notFound } from "next/navigation";

import { CommentComposer } from "@/components/CommentComposer";
import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { serverApi, type Content, type Page } from "@/lib/api";
import { viewer } from "@/lib/session";

export const dynamic = "force-dynamic";

type Comment = { id: string; author: { handle: string; name: string }; text: string; created_at: string; replies: Comment[] };

export default async function PostPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { cookieHeader } = await viewer();

  const content = await serverApi<Content>(`/api/v1/content/${id}`, cookieHeader);
  if (!content) notFound();

  const comments = await serverApi<Page<Comment>>(`/api/v1/content/${id}/comments/list`, cookieHeader);

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <PostCard content={content} />

        <section className="mt-3 social-card p-4">
          <h2 className="mb-3 text-sm font-bold">
            Baatein <span className="text-muted">({content.comment_count})</span>
          </h2>
          <div className="mb-4">
            <CommentComposer contentId={content.id} />
          </div>
          <ul className="space-y-3">
            {(comments?.results ?? []).map((comment) => (
              <li key={comment.id} className="rounded-xl bg-slate-50 p-3">
                <p className="text-[11px] text-muted">
                  <span className="font-semibold text-ink">{comment.author.name}</span> @{comment.author.handle}
                </p>
                <p className="mt-1 whitespace-pre-line text-sm">{comment.text}</p>
                {comment.replies?.length ? (
                  <ul className="mt-2 space-y-2 border-l-2 border-line pl-3">
                    {comment.replies.map((reply) => (
                      <li key={reply.id} className="text-sm">
                        <span className="text-[11px] text-muted">{reply.author.name}: </span>
                        {reply.text}
                      </li>
                    ))}
                  </ul>
                ) : null}
                <div className="mt-2">
                  <CommentComposer contentId={content.id} replyTo={comment.id} />
                </div>
              </li>
            ))}
          </ul>
          {!(comments?.results ?? []).length ? (
            <p className="py-6 text-center text-sm text-muted">Pehli baat aapki ho sakti hai.</p>
          ) : null}
        </section>
      </main>
    </div>
  );
}
