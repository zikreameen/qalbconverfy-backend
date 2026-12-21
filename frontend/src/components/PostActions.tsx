"use client";

import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";
import { useT } from "@/lib/i18n";

type Props = {
  contentId: string;
  likeCount: number;
  commentCount: number;
  saveCount: number;
  initialLiked?: boolean;
  initialSaved?: boolean;
};

function Icon({ name, active }: { name: "heart" | "comment" | "send" | "bookmark"; active?: boolean }) {
  const stroke = active ? "#d52bbb" : "currentColor";
  return (
    <svg viewBox="0 0 24 24" className="h-[21px] w-[21px]" fill={active ? stroke : "none"} stroke={stroke} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {name === "heart" && <path d="M12 20s-7-4.4-7-9.3A4.2 4.2 0 0 1 12 7.5 4.2 4.2 0 0 1 19 10.7C19 15.6 12 20 12 20Z" />}
      {name === "comment" && <path d="M20 12a7.5 7.5 0 0 1-7.5 7.5H8l-4 3v-6.2A7.5 7.5 0 0 1 11.5 4.5 7.5 7.5 0 0 1 20 12Z" />}
      {name === "send" && <path d="m4 12 16-7-6.5 16-2.5-6.5z" />}
      {name === "bookmark" && <path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1Z" />}
    </svg>
  );
}

export function PostActions({ contentId, likeCount, commentCount, saveCount, initialLiked = false, initialSaved = false }: Props) {
  const { t } = useT();
  const [liked, setLiked] = useState(initialLiked);
  const [saved, setSaved] = useState(initialSaved);
  const [likes, setLikes] = useState(likeCount);
  const [saves, setSaves] = useState(saveCount);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  async function toggle(kind: "like" | "save") {
    if (busy) return;
    setBusy(true);
    const isLike = kind === "like";
    const active = isLike ? liked : saved;
    try {
      await api(`/api/v1/content/${contentId}/${kind}`, { method: active ? "DELETE" : "POST" });
      if (isLike) {
        setLiked(!active);
        setLikes((count) => count + (active ? -1 : 1));
      } else {
        setSaved(!active);
        setSaves((count) => count + (active ? -1 : 1));
        setToast(active ? null : "Saved");
      }
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.error.status === 401) {
        window.location.href = "/login";
      }
    } finally {
      setBusy(false);
      window.setTimeout(() => setToast(null), 1600);
    }
  }

  async function share() {
    const url = `${window.location.origin}/p/${contentId}`;
    try {
      if (navigator.share) await navigator.share({ url });
      else {
        await navigator.clipboard.writeText(url);
        setToast("Link copy ho gaya");
        window.setTimeout(() => setToast(null), 1600);
      }
    } catch {
      /* the user dismissed the sheet */
    }
  }

  return (
    <div className="relative flex items-center gap-4 px-3 pb-3 pt-2 text-slate-600 sm:gap-5 sm:px-4">
      <button type="button" onClick={() => toggle("like")} aria-pressed={liked} aria-label={t.like} className="flex items-center gap-1.5 text-sm transition hover:text-magenta-500">
        <Icon name="heart" active={liked} />
        <span className="tabular-nums">{likes}</span>
      </button>
      <span className="flex items-center gap-1.5 text-sm">
        <Icon name="comment" />
        <span className="tabular-nums">{commentCount}</span>
      </span>
      <button type="button" onClick={share} aria-label={t.share} className="transition hover:text-brand-600">
        <Icon name="send" />
      </button>
      <button type="button" onClick={() => toggle("save")} aria-pressed={saved} aria-label={t.save} className="ml-auto flex items-center gap-1.5 text-sm transition hover:text-brand-600">
        <Icon name="bookmark" active={saved} />
        <span className="tabular-nums">{saves}</span>
      </button>
      {toast ? (
        <span role="status" className="absolute -top-8 right-3 rounded-lg bg-ink px-2.5 py-1 text-[11px] text-white">
          {toast}
        </span>
      ) : null}
    </div>
  );
}
