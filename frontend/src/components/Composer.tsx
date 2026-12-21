"use client";

import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";
import { useT } from "@/lib/i18n";

export function Composer({ onPosted }: { onPosted?: () => void }) {
  const { t } = useT();
  const [caption, setCaption] = useState("");
  const [language, setLanguage] = useState("hi");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!caption.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api<{ id: string }>("/api/v1/content", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        json: { kind: "community", caption: caption.trim(), language },
      });
      await api(`/api/v1/content/${created.id}/publish`, { method: "POST" });
      setCaption("");
      onPosted?.();
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.error.message : "Post nahi hua, dobara try karo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
      <label htmlFor="composer" className="sr-only">
        {t.composerPlaceholder}
      </label>
      <textarea
        id="composer"
        value={caption}
        onChange={(event) => setCaption(event.target.value.slice(0, 2200))}
        placeholder={t.composerPlaceholder}
        rows={3}
        className={`w-full resize-none rounded-xl bg-ivory p-3 text-[15px] outline-none ring-line placeholder:text-inkSoft/50 focus:ring-1 ${
          language === "ur" ? "urdu text-right" : ""
        }`}
      />
      <div className="mt-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs">
          <select
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            aria-label="Post language"
            className="rounded-lg border border-line bg-white px-2 py-1.5 text-xs"
          >
            <option value="hi">हिन्दी</option>
            <option value="ur">اردو</option>
            <option value="en">English</option>
          </select>
          <span className="text-inkSoft/60">{caption.length}/2200</span>
        </div>
        <button
          type="button"
          onClick={submit}
          disabled={busy || !caption.trim()}
          className="rounded-full bg-ink px-5 py-2 text-sm text-ivory transition disabled:opacity-40"
        >
          {busy ? "…" : t.post}
        </button>
      </div>
      {error ? <p className="mt-2 text-xs text-rose">{error}</p> : null}
    </div>
  );
}
