"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Nav } from "@/components/Nav";
import { api, ApiFailure } from "@/lib/api";

type Availability = {
  handle: string;
  handle_key: string | null;
  available: boolean;
  reason: string | null;
  detail: string;
};

const RULES = [
  "3 se 30 characters",
  "Sirf letters, digits, dot (.), underscore (_) aur hyphen (-)",
  "Shuru aur aakhir letter ya digit se",
  "Do special characters ek saath nahi (jaise a__b)",
];

function reasonCopy(reason: string | null): string {
  switch (reason) {
    case "taken":
      return "Ye handle kisi ne le liya hai — koi doosra try karo.";
    case "reserved":
      return "Ye handle QalbConverfy ke liye reserved hai.";
    case "blocked":
      return "Ye handle available nahi hai.";
    case "invalid_format":
      return "Format theek nahi hai — neeche rules dekho.";
    case "recently_released":
      return "Ye handle abhi release hua hai, thodi der mein available hoga.";
    default:
      return "Ye handle available nahi hai.";
  }
}

export default function ClaimHandlePage() {
  const router = useRouter();
  const [handle, setHandle] = useState("");
  const [status, setStatus] = useState<Availability | null>(null);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<{ handle: string; available: boolean }[]>([]);
  const [displayName, setDisplayName] = useState("Qalb Member");
  const [hasMehfil, setHasMehfil] = useState<boolean | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const check = useCallback(async (value: string) => {
    if (value.trim().length < 3) {
      setStatus(null);
      return;
    }
    setChecking(true);
    try {
      const result = await api<Availability>(
        `/api/v1/mehfils/handle-availability?handle=${encodeURIComponent(value.trim())}`,
      );
      setStatus(result);
    } catch {
      setStatus(null);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void check(handle), 350);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [handle, check]);

  useEffect(() => {
    (async () => {
      try {
        const body = await api<{ data?: { user?: { display_name?: string } } }>(
          "/_allauth/browser/v1/auth/session",
        );
        const name = body.data?.user?.display_name ?? "qalb";
        setDisplayName(name);
        const base = name.toLowerCase().replace(/[^a-z0-9]+/g, "").slice(0, 18) || "qalb";
        const candidates = [base, `${base}${new Date().getFullYear() % 100}`, `${base}.dil`, `${base}_zaat`];
        const results = await Promise.all(
          candidates.map(async (candidate) => {
            try {
              const result = await api<Availability>(
                `/api/v1/mehfils/handle-availability?handle=${encodeURIComponent(candidate)}`,
              );
              return { handle: candidate, available: result.available };
            } catch {
              return { handle: candidate, available: false };
            }
          }),
        );
        setSuggestions(results.filter((item) => item.available).slice(0, 3));
      } catch {
        /* the page still works without suggestions */
      }

      // A brand-new account has no Mehfil yet: claiming then means creating it.
      try {
        const me = await api<{ handle?: string }>("/api/v1/mehfils/me");
        setHasMehfil(Boolean(me?.handle));
      } catch (failure) {
        setHasMehfil(!(failure instanceof ApiFailure && failure.error.status === 404));
      }
    })();
  }, []);

  async function claim() {
    if (!status?.available || saving) return;
    setSaving(true);
    setError(null);
    try {
      const chosen = status.handle_key ?? handle.trim();
      if (hasMehfil) {
        // Existing Mehfil: the endpoint accepts POST only (see docs/API.md).
        await api("/api/v1/mehfils/me/handle", { method: "POST", json: { handle: chosen } });
      } else {
        // First handle: this creates the Mehfil itself.
        await api("/api/v1/mehfils", {
          method: "POST",
          json: { handle: chosen, name: displayName.slice(0, 60) },
        });
      }
      router.push(`/u/${status.handle_key ?? handle.trim()}`);
      router.refresh();
    } catch (failure) {
      if (failure instanceof ApiFailure) {
        if (failure.error.status === 401) {
          router.push("/login");
          return;
        }
        // Surface the service's own sentence ("Verify your email address first.")
        // instead of the generic "Some fields are invalid.".
        const details = failure.error.details as { detail?: string[] } | undefined;
        setError(details?.detail?.[0] ?? failure.error.message);
      } else {
        setError("Handle save nahi hua, dobara try karo.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[560px] px-3 pb-28 pt-6 lg:pb-10">
        <h1 className="text-2xl font-extrabold tracking-tight">
          {hasMehfil === false ? "Apna Mehfil banao" : "Apna handle chuno"}
        </h1>
        <p className="mt-1 text-sm text-muted">
          Jaise YouTube par — ek unique naam jo sirf tumhara hoga. Tumhara profile
          <span className="font-medium text-ink"> qalbconverfy.com/@handle </span>
          par khulega.
        </p>

        <section className="social-card mt-4 p-4">
          <label htmlFor="handle" className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-muted">
            Handle
          </label>
          <div className="flex items-center gap-2 rounded-xl border border-line bg-slate-50 px-3 py-2 focus-within:border-brand-400">
            <span className="text-sm font-semibold text-muted">@</span>
            <input
              id="handle"
              value={handle}
              onChange={(event) => setHandle(event.target.value.replace(/\s+/g, "").slice(0, 30))}
              placeholder="arman.ansari"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              aria-describedby="handle-status"
              className="w-full bg-transparent text-sm font-medium outline-none"
            />
            {checking ? <span className="text-[11px] text-muted">checking…</span> : null}
          </div>

          <div id="handle-status" aria-live="polite" className="mt-2 min-h-[20px] text-xs">
            {status?.available ? (
              <span className="font-medium text-brand-600">@{status.handle} available hai</span>
            ) : status ? (
              <span className="text-magenta-600">{status.detail || reasonCopy(status.reason)}</span>
            ) : (
              <span className="text-muted">3 characters se shuru karo.</span>
            )}
          </div>

          <button
            type="button"
            onClick={claim}
            disabled={!status?.available || saving}
            className="btn-brand mt-3 w-full rounded-xl py-2.5 text-sm font-semibold"
          >
            {saving
              ? "Save ho raha hai…"
              : hasMehfil === false
                ? "Mehfil banao aur ye handle le lo"
                : "Ye handle le lo"}
          </button>
          {error ? <p className="mt-2 text-xs text-magenta-600">{error}</p> : null}
        </section>

        {suggestions.length ? (
          <section className="social-card mt-3 p-4">
            <h2 className="text-sm font-bold">Suggestions</h2>
            <ul className="mt-2 flex flex-wrap gap-2">
              {suggestions.map((item) => (
                <li key={item.handle}>
                  <button
                    type="button"
                    onClick={() => setHandle(item.handle)}
                    className="btn-ghost rounded-lg px-3 py-1.5 text-xs font-medium"
                  >
                    @{item.handle}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="social-card mt-3 p-4">
          <h2 className="text-sm font-bold">Rules</h2>
          <ul className="mt-2 space-y-1.5 text-xs text-muted">
            {RULES.map((rule) => (
              <li key={rule} className="flex gap-2">
                <span aria-hidden className="text-brand-500">•</span>
                {rule}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[11px] text-muted">
            Handle badalne par purana naam 30 din reserved rehta hai — koi doosra use nahi kar sakta.
            <Link href="/settings" className="ml-1 font-medium text-brand-600 hover:underline">
              Settings mein kabhi bhi badal sakte ho.
            </Link>
          </p>
        </section>
      </main>
    </div>
  );
}
