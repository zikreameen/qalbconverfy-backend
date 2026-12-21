"use client";

import { useEffect, useState } from "react";

import { Nav } from "@/components/Nav";
import { api, ApiFailure } from "@/lib/api";

type Report = {
  id: string;
  target_type: string;
  reason: string;
  status: string;
  sla_due_at: string;
  is_overdue: boolean;
};

export default function ModerationPage() {
  const [reports, setReports] = useState<Report[]>([]);
  const [denied, setDenied] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const body = await api<{ results: Report[] }>("/api/v1/moderation/queue");
        setReports(body.results ?? []);
      } catch (failure) {
        if (failure instanceof ApiFailure && failure.error.status === 403) setDenied(true);
      }
    })();
  }, []);

  async function resolve(id: string, action: "remove_content" | "none") {
    setBusy(true);
    try {
      await api(`/api/v1/moderation/reports/${id}/resolve`, {
        method: "POST",
        json: { action, notes: action === "none" ? "No violation found" : "Removed by staff" },
      });
      setReports((current) => current.filter((report) => report.id !== id));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen">
      <Nav />
      <main className="mx-auto w-full max-w-3xl px-4 pb-24 pt-6 md:pb-10">
        <h1 className="font-display text-2xl">Moderation queue</h1>
        <p className="mb-5 text-xs text-inkSoft/70">
          IT Rules: har report ka 3-ghante ka SLA. Overdue sabse upar.
        </p>

        {denied ? (
          <p className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-inkSoft">
            Ye page sirf staff ke liye hai.
          </p>
        ) : null}

        <ul className="space-y-2">
          {reports.map((report) => (
            <li
              key={report.id}
              className={`rounded-xl border p-4 text-sm ${
                report.is_overdue ? "border-rose/40 bg-rose/5" : "border-line bg-white"
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-parchment px-2 py-0.5 text-[11px] uppercase tracking-wider">
                  {report.target_type}
                </span>
                <span className="font-medium">{report.reason}</span>
                {report.is_overdue ? <span className="text-xs text-rose">overdue</span> : null}
                <span className="ml-auto text-xs text-inkSoft/60">
                  SLA {new Date(report.sla_due_at).toLocaleString()}
                </span>
              </div>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => resolve(report.id, "remove_content")}
                  className="rounded-full bg-rose px-4 py-1.5 text-xs text-ivory disabled:opacity-40"
                >
                  Remove content
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => resolve(report.id, "none")}
                  className="rounded-full border border-line px-4 py-1.5 text-xs disabled:opacity-40"
                >
                  Dismiss
                </button>
              </div>
            </li>
          ))}
        </ul>

        {!denied && !reports.length ? (
          <p className="rounded-2xl border border-dashed border-line bg-white/60 p-10 text-center text-sm text-inkSoft">
            Queue khaali hai. Achhi khabar.
          </p>
        ) : null}
      </main>
    </div>
  );
}
