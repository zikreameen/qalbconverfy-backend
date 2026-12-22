"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, ApiFailure } from "@/lib/api";

export default function SignupPage() {
  const router = useRouter();
  const [step, setStep] = useState<"form" | "verify">("form");
  const [form, setForm] = useState({
    email: "",
    password: "",
    display_name: "",
    date_of_birth: "",
    accept_terms: false,
    accept_privacy: false,
  });
  const [code, setCode] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function update<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function createAccount(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/accounts/signup", { json: { ...form, locale: "hi" } });
      setStep("verify");
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.error.status === 409) {
        router.replace("/home");
        return;
      }
      setError(failure instanceof ApiFailure ? failure.error.message : "Signup nahi hua.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setNotice(null);
    try {
      await api("/api/v1/accounts/verify-email/resend", { json: { email: form.email } });
      setNotice("Naya code bhej diya — 10 minute tak valid hai.");
    } catch {
      setNotice("Code abhi nahi bhej paye, thodi der baad try karo.");
    }
  }

  async function verify(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/accounts/verify-email", { json: { email: form.email, code } });
      await api("/_allauth/browser/v1/auth/login", { json: { email: form.email, password: form.password } });
      router.push("/claim-handle");
      router.refresh();
    } catch {
      setError("Code galat ya expire ho gaya.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page flex items-center justify-center px-4 py-10">
      <div className="social-card grid w-full max-w-4xl overflow-hidden md:grid-cols-[0.85fr_1.15fr]">
        <div className="brand-visual hidden flex-col justify-between p-8 md:flex">
          <Link href="/" className="flex items-center gap-3">
            <Image src="/brand/logo-v2-256.png" alt="" width={48} height={48} className="h-12 w-12" />
            <span className="text-lg font-extrabold text-white">
              Qalb<span className="bg-brand bg-clip-text text-transparent">Converfy</span>
            </span>
          </Link>
          <ul className="space-y-3 text-sm text-slate-200">
            <li>Qalb Circles — sirf apno ke liye feed</li>
            <li>Zubaan Bridge — apni zubaan mein likho</li>
            <li>Sukoon Mode — koi algorithm nahi</li>
          </ul>
          <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400">ZEAIPC</p>
        </div>

        <div className="p-7 sm:p-9">
          {step === "form" ? (
            <>
              <h1 className="text-2xl font-extrabold tracking-tight">Apna Mehfil banao</h1>
              <p className="mt-1 text-sm text-muted">Email, ek naam aur apni zubaan — bas.</p>
              <form onSubmit={createAccount} className="mt-6 space-y-3">
                <input type="email" required autoComplete="email" placeholder="Email" value={form.email} onChange={(event) => update("email", event.target.value)} className="auth-input w-full rounded-xl px-3 py-2.5 text-sm" />
                <input type="password" required minLength={10} autoComplete="new-password" placeholder="Password (10+ characters)" value={form.password} onChange={(event) => update("password", event.target.value)} className="auth-input w-full rounded-xl px-3 py-2.5 text-sm" />
                <input type="text" required maxLength={60} placeholder="Naam (jaise Arman Ansari)" value={form.display_name} onChange={(event) => update("display_name", event.target.value)} className="auth-input w-full rounded-xl px-3 py-2.5 text-sm" />
                <div>
                  <label htmlFor="dob" className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-muted">Date of birth (13+ only)</label>
                  <input id="dob" type="date" required value={form.date_of_birth} onChange={(event) => update("date_of_birth", event.target.value)} className="auth-input w-full rounded-xl px-3 py-2.5 text-sm" />
                </div>
                <label className="flex items-start gap-2 text-xs text-muted">
                  <input type="checkbox" required checked={form.accept_terms} onChange={(event) => update("accept_terms", event.target.checked)} className="mt-0.5 accent-violet-500" />
                  Main Terms of Use accept karta/karti hoon.
                </label>
                <label className="flex items-start gap-2 text-xs text-muted">
                  <input type="checkbox" required checked={form.accept_privacy} onChange={(event) => update("accept_privacy", event.target.checked)} className="mt-0.5 accent-violet-500" />
                  Main Privacy Policy accept karta/karti hoon (DPDP Act ke tehat).
                </label>
                {error ? <p className="text-sm text-magenta-600">{error}</p> : null}
                <button type="submit" disabled={busy} className="btn-brand w-full rounded-xl py-3 text-sm font-semibold">
                  {busy ? "Bana rahe hain…" : "Account banao"}
                </button>
              </form>
              <p className="mt-5 text-sm text-muted">
                Pehle se account hai?{" "}
                <Link href="/login" className="font-semibold text-brand-600 hover:underline">Sign in</Link>
              </p>
            </>
          ) : (
            <>
              <h1 className="text-2xl font-extrabold tracking-tight">Email verify karo</h1>
              <p className="mt-1 text-sm text-muted">
                Humne <strong>{form.email}</strong> par 6-digit code bheja hai (10 minute valid).
              </p>
              <form onSubmit={verify} className="mt-6 space-y-3">
                <input
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={code}
                  onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
                  aria-label="Verification code"
                  className="auth-input w-full rounded-xl px-3 py-3 text-center text-2xl font-semibold tracking-[0.4em]"
                />
                {error ? <p className="text-sm text-magenta-600">{error}</p> : null}
                {notice ? <p className="text-sm text-brand-600">{notice}</p> : null}
                <button type="submit" disabled={busy || code.length !== 6} className="btn-brand w-full rounded-xl py-3 text-sm font-semibold">
                  {busy ? "Verifying…" : "Verify aur sign in"}
                </button>
                <button type="button" onClick={resend} className="btn-ghost w-full rounded-xl py-2.5 text-sm font-medium">
                  Code dobara bhejo
                </button>
                <p className="text-center text-[11px] text-muted">
                  Email na aaye to spam folder dekho. Staging par code service logs mein milta hai.
                </p>
              </form>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
