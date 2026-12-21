"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Nav } from "@/components/Nav";
import { api, ApiFailure } from "@/lib/api";

type Preference = {
  inapp: boolean;
  email: boolean;
  push: boolean;
  digest: "immediate" | "daily" | "weekly";
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
};

type Session = { id: string; device_name: string; created_at: string; last_seen: string; is_current: boolean };

export default function SettingsPage() {
  const [preference, setPreference] = useState<Preference | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [prefs, sessionList] = await Promise.all([
          api<Preference>("/api/v1/me/notification-preferences"),
          api<{ results: Session[] }>("/api/v1/me/sessions"),
        ]);
        setPreference(prefs);
        setSessions(sessionList.results ?? []);
      } catch (failure) {
        setError(
          failure instanceof ApiFailure && failure.error.status === 404
            ? "Pehle apna Mehfil banao, phir settings aayengi."
            : "Settings load nahi hui.",
        );
      }
    })();
  }, []);

  async function save(patch: Partial<Preference>) {
    setStatus(null);
    try {
      const updated = await api<Preference>("/api/v1/me/notification-preferences", {
        method: "PATCH",
        json: patch,
      });
      setPreference(updated);
      setStatus("Save ho gaya.");
    } catch {
      setStatus("Save nahi hua.");
    }
  }

  async function revoke(id: string) {
    await api(`/api/v1/me/sessions/${id}`, { method: "DELETE" });
    setSessions((current) => current.filter((session) => session.id !== id));
  }

  async function requestDeletion() {
    if (!window.confirm("Account delete request bhejein? 30 din ka grace period milega.")) return;
    await api("/api/v1/me/delete-request", { method: "POST" });
    setStatus("Delete request bhej di. 30 din tak cancel kar sakte ho.");
  }

  return (
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[640px] px-3 pb-28 pt-4 lg:pb-8">
        <h1 className="px-1 text-lg font-extrabold tracking-tight">Settings</h1>
        {error ? <p className="mt-3 text-sm text-magenta-600">{error}</p> : null}

        {preference ? (
          <section className="social-card mt-3 p-5">
            <h2 className="text-sm font-bold">Notifications</h2>
            <p className="mb-4 text-xs text-inkSoft/70">Aapko kab aur kaise batayein.</p>
            <div className="space-y-3 text-sm">
              {(
                [
                  ["inapp", "In-app"],
                  ["email", "Email"],
                  ["push", "Push"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex items-center justify-between gap-3">
                  <span>{label}</span>
                  <input
                    type="checkbox"
                    checked={preference[key]}
                    onChange={(event) => save({ [key]: event.target.checked })}
                    className="h-4 w-8 appearance-none h-4 w-8 rounded-full bg-slate-200 transition checked:bg-violet-500"
                  />
                </label>
              ))}
              <label className="flex items-center justify-between gap-3">
                <span>Digest</span>
                <select
                  value={preference.digest}
                  onChange={(event) => save({ digest: event.target.value as Preference["digest"] })}
                  className="rounded-lg border border-line bg-white px-2 py-1.5 text-xs"
                >
                  <option value="immediate">Turant</option>
                  <option value="daily">Roz</option>
                  <option value="weekly">Hafte mein</option>
                </select>
              </label>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>Quiet hours</span>
                <div className="flex items-center gap-1.5 text-xs">
                  <input
                    type="time"
                    value={preference.quiet_hours_start ?? ""}
                    onChange={(event) => save({ quiet_hours_start: event.target.value || null })}
                    className="rounded-lg border border-line px-2 py-1"
                  />
                  <span>→</span>
                  <input
                    type="time"
                    value={preference.quiet_hours_end ?? ""}
                    onChange={(event) => save({ quiet_hours_end: event.target.value || null })}
                    className="rounded-lg border border-line px-2 py-1"
                  />
                </div>
              </div>
            </div>
          </section>
        ) : null}

        <section className="social-card mt-3 p-5">
          <h2 className="text-sm font-bold">Handle</h2>
          <p className="mt-1 text-xs text-muted">
            Tumhara unique @handle profile ka pata hai. YouTube ki tarah — pehle aao, pehle pao.
          </p>
          <Link href="/claim-handle" className="btn-brand mt-3 inline-block rounded-xl px-4 py-2 text-sm font-semibold">
            Handle chuno ya badlo
          </Link>
        </section>

        <section className="social-card mt-3 p-5">
          <h2 className="text-sm font-bold">Devices</h2>
          <p className="mb-3 text-xs text-inkSoft/70">Jahan aap sign in ho.</p>
          <ul className="space-y-2 text-sm">
            {sessions.map((session) => (
              <li key={session.id} className="flex items-center justify-between gap-3 rounded-lg bg-ivory px-3 py-2">
                <span>
                  {session.device_name || "Unknown device"}
                  {session.is_current ? <span className="ml-2 text-xs text-emerald">is device</span> : null}
                </span>
                {!session.is_current ? (
                  <button type="button" onClick={() => revoke(session.id)} className="text-xs text-rose">
                    Revoke
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </section>

        <section className="mt-6 rounded-2xl border border-rose/30 bg-white p-5">
          <h2 className="text-sm font-bold text-magenta-600">Account</h2>
          <p className="mt-1 text-xs text-inkSoft/70">
            Delete request ke baad 30 din ka grace period milta hai; us dauran cancel kar sakte ho.
          </p>
          <button
            type="button"
            onClick={requestDeletion}
            className="mt-3 rounded-xl border border-magenta-500/40 px-4 py-2 text-sm font-medium text-magenta-600"
          >
            Delete request bhejo
          </button>
        </section>

        {status ? <p className="mt-3 text-sm font-medium text-brand-600">{status}</p> : null}
      </main>
    </div>
  );
}
