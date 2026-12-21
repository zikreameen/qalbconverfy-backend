"use client";

import { useState } from "react";

import { Nav } from "@/components/Nav";
import { PostCard } from "@/components/PostCard";
import { api, type Content, type MehfilRef } from "@/lib/api";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<{ content: Content[]; mehfils: MehfilRef[] } | null>(null);
  const [busy, setBusy] = useState(false);

  async function search(event: React.FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    try {
      setResults(
        await api<{ content: Content[]; mehfils: MehfilRef[] }>(
          `/api/v1/search?q=${encodeURIComponent(query.trim())}&type=all`,
        ),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-2xl px-4 pb-24 pt-6 md:pb-10">
        <h1 className="font-display text-2xl">Search</h1>
        <form onSubmit={search} className="mt-4 flex gap-2">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Naam, handle ya caption…"
            className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
          />
          <button
            type="submit"
            disabled={busy || query.trim().length < 2}
            className="rounded-xl bg-ink px-4 text-sm text-ivory disabled:opacity-40"
          >
            {busy ? "…" : "Search"}
          </button>
        </form>

        {results?.mehfils?.length ? (
          <section className="mt-6">
            <h2 className="mb-2 text-xs uppercase tracking-wider text-inkSoft/70">Mehfils</h2>
            <ul className="space-y-2">
              {results.mehfils.map((mehfil) => (
                <li key={mehfil.mehfil_id}>
                  <a
                    href={`/u/${mehfil.handle}`}
                    className="flex items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
                  >
                    <span className="grid h-9 w-9 place-items-center rounded-full bg-parchment font-semibold">
                      {mehfil.name.slice(0, 1).toUpperCase()}
                    </span>
                    <span>
                      <span className="block font-medium">{mehfil.name}</span>
                      <span className="text-xs text-inkSoft/70">@{mehfil.handle}</span>
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="mt-6 space-y-4">
          {results?.content?.map((content) => <PostCard key={content.id} content={content} />)}
          {results && !results.content.length && !results.mehfils.length ? (
            <p className="rounded-2xl border border-dashed border-line bg-white/60 p-8 text-center text-sm text-inkSoft">
              Kuch nahi mila. Doosre lafz try karo.
            </p>
          ) : null}
        </section>
      </main>
    </div>
  );
}
