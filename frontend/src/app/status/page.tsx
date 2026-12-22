"use client";

import { useEffect, useState } from "react";

type Check = {
  label: string;
  url: string;
  status: number | null;
  ok: boolean;
  detail: string;
};

async function probe(label: string, url: string, init?: RequestInit): Promise<Check> {
  try {
    const response = await fetch(url, { credentials: "include", cache: "no-store", ...init });
    const text = await response.text();
    return {
      label,
      url,
      status: response.status,
      ok: response.ok,
      detail: text.slice(0, 180) || "(empty body)",
    };
  } catch (error) {
    return {
      label,
      url,
      status: null,
      ok: false,
      detail: error instanceof Error ? error.message : "network error",
    };
  }
}

export default function StatusPage() {
  const [checks, setChecks] = useState<Check[]>([]);
  const [cookies, setCookies] = useState<string>("");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    (async () => {
      const results = await Promise.all([
        probe("CSRF bootstrap", "/api/v1/csrf"),
        probe("Public feed", "/api/v1/feed/explore?limit=1"),
        probe("Session", "/_allauth/browser/v1/auth/session"),
        probe("Handle availability", "/api/v1/mehfils/handle-availability?handle=arman"),
      ]);
      setChecks(results);
      setCookies(document.cookie || "(no cookies visible)");
      setBusy(false);
    })();
  }, []);

  const allOk = checks.length > 0 && checks.every((check) => check.ok || check.status === 401);

  return (
    <main className="social-page mx-auto min-h-screen w-full max-w-2xl px-4 py-8">
      <h1 className="text-2xl font-extrabold tracking-tight">Deployment status</h1>
      <p className="mt-1 text-sm text-muted">
        Ye page batata hai ki browser se API tak raasta theek hai ya nahi. Sab green ho to login/signup
        chalna chahiye.
      </p>

      <p
        className={`mt-4 rounded-xl px-4 py-3 text-sm font-semibold ${
          busy ? "bg-slate-100 text-slate-600" : allOk ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
        }`}
      >
        {busy ? "Checking…" : allOk ? "API reachable — proxy theek chal raha hai" : "API tak nahi pahunch raha — neeche dekho"}
      </p>

      <ul className="mt-4 space-y-2">
        {checks.map((check) => (
          <li key={check.url} className="social-card p-3.5 text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="font-semibold">{check.label}</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                  check.ok || check.status === 401 ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
                }`}
              >
                {check.status ?? "ERR"}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-muted">{check.url}</p>
            <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-600">
              {check.detail}
            </pre>
          </li>
        ))}
      </ul>

      <section className="social-card mt-3 p-4 text-sm">
        <h2 className="text-sm font-bold">Cookies visible to JavaScript</h2>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px] text-slate-600">{cookies}</pre>
        <p className="mt-2 text-[11px] text-muted">
          <code>qalb_csrf</code> yahan dikhna chahiye. Nahi dikh raha to proxy ya domain galat hai.
        </p>
      </section>

      <section className="social-card mt-3 p-4 text-sm">
        <h2 className="text-sm font-bold">Kya check karein</h2>
        <ul className="mt-2 space-y-1.5 text-[12px] text-muted">
          <li><strong>503 api_not_configured</strong> → Vercel par <code>API_PROXY_TARGET</code> set nahi hai.</li>
          <li><strong>ERR / network error</strong> → Render service so gayi hai (free plan) ya URL galat hai.</li>
          <li><strong>301 / loop</strong> → Render par <code>SECURE_SSL_REDIRECT=false</code> kar do.</li>
          <li><strong>403 CSRF</strong> → Render par <code>DJANGO_CSRF_TRUSTED_ORIGINS</code> mein ye domain daalo.</li>
        </ul>
      </section>
    </main>
  );
}
