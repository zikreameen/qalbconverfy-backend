"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/_allauth/browser/v1/auth/login", { json: { email, password } });
      router.push("/home");
      router.refresh();
    } catch (failure) {
      const message =
        failure instanceof ApiFailure
          ? failure.error.details
            ? "Email ya password galat hai."
            : failure.error.message
          : "Sign in nahi hua.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-12">
      <Link href="/" className="mb-8 block font-display text-2xl">
        Qalb<span className="italic text-rose">Converfy</span>
      </Link>
      <h1 className="font-display text-3xl">Wapas aa gaye, achha laga.</h1>
      <p className="mt-2 text-sm text-inkSoft">Apne Mehfil mein sign in karo.</p>

      <form onSubmit={submit} className="mt-8 space-y-4">
        <div>
          <label htmlFor="email" className="mb-1 block text-xs uppercase tracking-wider text-inkSoft/70">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
          />
        </div>
        <div>
          <label htmlFor="password" className="mb-1 block text-xs uppercase tracking-wider text-inkSoft/70">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
          />
        </div>
        {error ? <p className="text-sm text-rose">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-full bg-ink py-3 text-sm text-ivory transition disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>

      <p className="mt-6 text-sm text-inkSoft">
        Naya hai?{" "}
        <Link href="/signup" className="text-rose hover:underline">
          Account banao
        </Link>
      </p>
    </main>
  );
}
