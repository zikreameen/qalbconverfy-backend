"use client";

import Image from "next/image";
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
      setError(
        failure instanceof ApiFailure
          ? failure.error.status === 401 || failure.error.details
            ? "Email ya password galat hai."
            : failure.error.message
          : "Sign in nahi hua.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page flex items-center justify-center px-4 py-10">
      <div className="social-card grid w-full max-w-4xl overflow-hidden md:grid-cols-2">
        <div className="brand-visual hidden flex-col justify-between p-8 md:flex">
          <Link href="/" className="flex items-center gap-3">
            <Image src="/brand/logo-v2-256.png" alt="" width={48} height={48} className="h-12 w-12" />
            <span className="text-lg font-extrabold text-white">
              Qalb<span className="bg-brand bg-clip-text text-transparent">Converfy</span>
            </span>
          </Link>
          <div className="text-white">
            <p className="text-2xl font-bold leading-snug">Dil ki baat, apni zubaan mein.</p>
            <p className="mt-2 text-sm text-slate-300">
              Hindi, Hinglish aur Urdu pehle. Qalb Circles sirf apno ke liye.
            </p>
          </div>
          <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">ZEAIPC</p>
        </div>

        <div className="p-7 sm:p-10">
          <h1 className="text-2xl font-extrabold tracking-tight">Wapas aa gaye, achha laga.</h1>
          <p className="mt-1 text-sm text-muted">Apne Mehfil mein sign in karo.</p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            <div>
              <label htmlFor="email" className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-muted">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="auth-input w-full rounded-xl px-3 py-2.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-muted">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="auth-input w-full rounded-xl px-3 py-2.5 text-sm"
              />
            </div>
            {error ? <p className="text-sm text-magenta-600">{error}</p> : null}
            <button type="submit" disabled={busy} className="btn-brand w-full rounded-xl py-3 text-sm font-semibold">
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <p className="mt-6 text-sm text-muted">
            Naya hai?{" "}
            <Link href="/signup" className="font-semibold text-brand-600 hover:underline">
              Account banao
            </Link>
            {" · "}
            <Link href="/status" className="text-muted underline">
              Login nahi ho raha?
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}
