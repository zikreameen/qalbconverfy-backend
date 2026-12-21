"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";
import { useT } from "@/lib/i18n";

export function Composer({ avatarUrl, initial }: { avatarUrl?: string | null; initial?: string }) {
  const { t } = useT();
  const router = useRouter();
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
      router.refresh();
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.error.message : "Post nahi hua, dobara try karo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="social-card p-3 sm:p-4">
      <div className="flex gap-3">
        <span className="brand-ring grid h-11 w-11 shrink-0 place-items-center rounded-full">
          <span className="grid h-[38px] w-[38px] place-items-center overflow-hidden rounded-full bg-white text-sm font-bold">
            {avatarUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={avatarUrl} alt="" className="h-full w-full object-cover" />
            ) : (
              (initial ?? "Q").slice(0, 1).toUpperCase()
            )}
          </span>
        </span>
        <div className="min-w-0 flex-1">
          <label htmlFor="composer" className="sr-only">
            {t.composerPlaceholder}
          </label>
          <textarea
            id="composer"
            value={caption}
            onChange={(event) => setCaption(event.target.value.slice(0, 2200))}
            placeholder={t.composerPlaceholder}
            rows={3}
            className={`w-full resize-none rounded-xl bg-slate-50 p-3 text-[15px] text-ink outline-none ring-1 ring-line placeholder:text-muted/70 focus:ring-brand-300 ${
              language === "ur" ? "urdu text-right" : ""
            }`}
          />
          <div className="mt-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs text-muted">
              <select
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
                aria-label="Post language"
                className="rounded-lg border border-line bg-white px-2 py-1.5 text-xs text-ink"
              >
                <option value="hi">हिन्दी</option>
                <option value="ur">اردو</option>
                <option value="en">English</option>
              </select>
              <span className="tabular-nums">{caption.length}/2200</span>
            </div>
            <button
              type="button"
              onClick={submit}
              disabled={busy || !caption.trim()}
              className="btn-brand rounded-xl px-5 py-2 text-sm font-semibold"
            >
              {busy ? "Posting…" : t.post}
            </button>
          </div>
          {error ? <p className="mt-2 text-xs text-magenta-600">{error}</p> : null}
        </div>
      </div>
    </div>
  );
}
