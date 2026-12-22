"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";

export function CommentComposer({ contentId, replyTo }: { contentId: string; replyTo?: string }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/v1/content/${contentId}/comments`, {
        method: "POST",
        json: { text: text.trim(), ...(replyTo ? { parent_id: replyTo } : {}) },
      });
      setText("");
      router.refresh();
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.error.status === 401) {
        router.push("/login");
        return;
      }
      setError(failure instanceof ApiFailure ? failure.error.message : "Comment nahi gaya.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex items-start gap-2">
      <label htmlFor={`comment-${contentId}`} className="sr-only">
        Comment likho
      </label>
      <textarea
        id={`comment-${contentId}`}
        value={text}
        onChange={(event) => setText(event.target.value.slice(0, 2200))}
        rows={2}
        placeholder={replyTo ? "Jawab likho…" : "Apni baat likho…"}
        className="min-h-[44px] w-full resize-none rounded-xl bg-slate-50 p-3 text-sm outline-none ring-1 ring-line focus:ring-brand-300"
      />
      <button
        type="submit"
        disabled={busy || !text.trim()}
        className="btn-brand shrink-0 rounded-xl px-4 py-2.5 text-sm font-semibold"
      >
        {busy ? "…" : "Bhejo"}
      </button>
      {error ? <p className="text-xs text-magenta-600">{error}</p> : null}
    </form>
  );
}
