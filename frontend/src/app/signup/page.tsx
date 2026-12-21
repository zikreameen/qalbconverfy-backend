"use client";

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
      setError(failure instanceof ApiFailure ? failure.error.message : "Signup nahi hua.");
    } finally {
      setBusy(false);
    }
  }

  async function verify(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/accounts/verify-email", { json: { email: form.email, code } });
      await api("/_allauth/browser/v1/auth/login", { json: { email: form.email, password: form.password } });
      router.push("/home");
      router.refresh();
    } catch (failure) {
      setError(failure instanceof ApiFailure ? "Code galat ya expire ho gaya." : "Verify nahi hua.");
    } finally {
      setBusy(false);
    }
  }

  if (step === "verify") {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-12">
        <h1 className="font-display text-3xl">Email verify karo</h1>
        <p className="mt-2 text-sm text-inkSoft">
          Humne <strong>{form.email}</strong> par 6-digit code bheja hai (10 minute ke liye valid).
        </p>
        <form onSubmit={verify} className="mt-8 space-y-4">
          <input
            inputMode="numeric"
            pattern="[0-9]{6}"
            maxLength={6}
            required
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
            aria-label="Verification code"
            className="w-full rounded-xl border border-line bg-white px-3 py-3 text-center text-2xl tracking-[0.4em]"
          />
          {error ? <p className="text-sm text-rose">{error}</p> : null}
          <button
            type="submit"
            disabled={busy || code.length !== 6}
            className="w-full rounded-full bg-ink py-3 text-sm text-ivory disabled:opacity-50"
          >
            {busy ? "Verifying…" : "Verify aur sign in"}
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-12">
      <Link href="/" className="mb-8 block font-display text-2xl">
        Qalb<span className="italic text-rose">Converfy</span>
      </Link>
      <h1 className="font-display text-3xl">Apna Mehfil banao</h1>
      <p className="mt-2 text-sm text-inkSoft">Email, ek naam aur apni zubaan — bas.</p>

      <form onSubmit={createAccount} className="mt-8 space-y-4">
        <input
          type="email"
          required
          autoComplete="email"
          placeholder="Email"
          value={form.email}
          onChange={(event) => update("email", event.target.value)}
          className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
        />
        <input
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
          placeholder="Password (10+ characters)"
          value={form.password}
          onChange={(event) => update("password", event.target.value)}
          className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
        />
        <input
          type="text"
          required
          maxLength={60}
          placeholder="Naam (jaise Arman Ansari)"
          value={form.display_name}
          onChange={(event) => update("display_name", event.target.value)}
          className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
        />
        <div>
          <label htmlFor="dob" className="mb-1 block text-xs uppercase tracking-wider text-inkSoft/70">
            Date of birth (13+ only)
          </label>
          <input
            id="dob"
            type="date"
            required
            value={form.date_of_birth}
            onChange={(event) => update("date_of_birth", event.target.value)}
            className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm"
          />
        </div>
        <label className="flex items-start gap-2 text-xs text-inkSoft">
          <input
            type="checkbox"
            required
            checked={form.accept_terms}
            onChange={(event) => update("accept_terms", event.target.checked)}
            className="mt-0.5"
          />
          Main Terms of Use accept karta/karti hoon.
        </label>
        <label className="flex items-start gap-2 text-xs text-inkSoft">
          <input
            type="checkbox"
            required
            checked={form.accept_privacy}
            onChange={(event) => update("accept_privacy", event.target.checked)}
            className="mt-0.5"
          />
          Main Privacy Policy accept karta/karti hoon (DPDP Act ke tehat).
        </label>
        {error ? <p className="text-sm text-rose">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-full bg-rose py-3 text-sm text-ivory disabled:opacity-50"
        >
          {busy ? "Bana rahe hain…" : "Account banao"}
        </button>
      </form>

      <p className="mt-6 text-sm text-inkSoft">
        Pehle se account hai?{" "}
        <Link href="/login" className="text-rose hover:underline">
          Sign in
        </Link>
      </p>
    </main>
  );
}
