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
    <div className="social-page flex">
      <Nav />
      <main className="mx-auto w-full max-w-[720px] px-3 pb-28 pt-4 lg:pb-8">
        <h1 className="px-1 text-lg font-extrabold tracking-tight">Moderation queue</h1>
        <p className="mb-5 text-xs text-inkSoft/70">
          IT Rules: har report ka 3-ghante ka SLA. Overdue sabse upar.
        </p>

        {denied ? (
          <p className="social-card p-8 text-center text-sm text-muted">
            Ye page sirf staff ke liye hai.
          </p>
        ) : null}

        <ul className="space-y-2">
          {reports.map((report) => (
            <li
              key={report.id}
              className={`social-card p-4 text-sm ${
                report.is_overdue ? "ring-1 ring-magenta-500/40" : ""
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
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
                  className="btn-brand rounded-lg px-4 py-1.5 text-xs font-semibold"
                >
                  Remove content
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => resolve(report.id, "none")}
                  className="btn-ghost rounded-lg px-4 py-1.5 text-xs font-medium"
                >
                  Dismiss
                </button>
              </div>
            </li>
          ))}
        </ul>

        {!denied && !reports.length ? (
          <p className="social-card p-10 text-center text-sm text-muted">
            Queue khaali hai. Achhi khabar.
          </p>
        ) : null}
      </main>
    </div>
  );
}
