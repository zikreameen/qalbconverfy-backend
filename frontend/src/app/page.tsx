import Image from "next/image";
import Link from "next/link";

export const dynamic = "force-dynamic";

const features = [
  { title: "Qalb Circles", body: "Sirf apno ke liye ek private feed. Jo dil ke qareeb hain, unke liye alag jagah.", tone: "from-brand-500 to-violet-500" },
  { title: "Zubaan Bridge", body: "Hindi, Hinglish aur Urdu — apni zubaan mein likho, doosri zubaan mein padho.", tone: "from-violet-500 to-magenta-500" },
  { title: "Sukoon Mode", body: "Chronological feed, koi endless scroll nahi. Aaram se, apne waqt par.", tone: "from-brand-600 to-brand-400" },
];

export default function Landing() {
  return (
    <main className="social-page min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-5 sm:py-5">
        <Link href="/" className="flex items-center gap-2.5">
          <Image src="/brand/logo-v2-64.png" alt="" width={40} height={40} priority className="h-10 w-10" />
          <span className="text-xl font-extrabold tracking-tight">
            Qalb<span className="bg-brand bg-clip-text text-transparent">Converfy</span>
          </span>
        </Link>
        <nav className="flex items-center gap-2">
          <Link href="/login" className="btn-ghost rounded-xl px-4 py-2 text-sm font-medium">
            Sign in
          </Link>
          <Link href="/signup" className="btn-brand rounded-xl px-4 py-2 text-sm font-semibold">
            Create account
          </Link>
        </nav>
      </header>

      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-14 pt-4 md:grid-cols-[1.1fr_0.9fr]">
        <div>
          <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted ring-1 ring-line">
            ZEAIPC · Made in India
          </p>
          <h1 className="text-[32px] font-extrabold leading-[1.08] tracking-tight sm:text-4xl md:text-[56px]">
            Dil ki baat,
            <br />
            <span className="bg-brand bg-clip-text text-transparent">apni zubaan</span> mein.
          </h1>
          <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-slate-600">
            QalbConverfy ek Indian-language-first social platform hai — photos, short loops,
            stories aur lambi baatein. Hindi, Hinglish aur Urdu pehle, translation baad mein.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link href="/signup" className="btn-brand rounded-xl px-6 py-3 text-sm font-semibold">
              Apna Mehfil banao
            </Link>
            <Link href="/explore" className="btn-ghost rounded-xl px-6 py-3 text-sm font-medium">
              Explore dekho
            </Link>
          </div>
          <dl className="mt-10 grid grid-cols-3 gap-4 border-t border-line pt-6">
            {[["11", "milestones shipped"], ["621", "backend tests"], ["3", "zubaanein"]].map(([value, label]) => (
              <div key={label}>
                <dt className="text-2xl font-extrabold tracking-tight">{value}</dt>
                <dd className="text-[11px] uppercase tracking-wider text-muted">{label}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="relative">
          <div className="social-card overflow-hidden">
            <div className="brand-visual px-5 py-6">
              <div className="flex items-center gap-3">
                <Image src="/brand/logo-v2-256.png" alt="QalbConverfy" width={56} height={56} className="h-14 w-14" />
                <div className="text-white">
                  <p className="text-sm font-semibold">QalbConverfy</p>
                  <p className="text-[11px] text-slate-300">Dil se judo</p>
                </div>
              </div>
            </div>
            <div className="p-4">
              <div className="flex items-center gap-3">
                <span className="brand-ring grid h-10 w-10 place-items-center rounded-full">
                  <span className="grid h-[34px] w-[34px] place-items-center rounded-full bg-white text-xs font-bold">A</span>
                </span>
                <div>
                  <p className="text-sm font-semibold">@arman</p>
                  <p className="text-[11px] text-muted">2m · post</p>
                </div>
              </div>
              <p className="urdu mt-3 text-right text-lg leading-loose">دل سے لکھا ہے، دل سے پڑھیں۔</p>
              <p className="mt-2 rounded-lg bg-slate-50 px-2.5 py-2 text-[11px] text-muted">
                Zubaan Bridge: اردو → हिन्दी · “Dil se likha hai, dil se padhein.”
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="border-y border-line bg-white/70">
        <div className="mx-auto grid max-w-6xl gap-4 px-5 py-12 md:grid-cols-3">
          {features.map((feature) => (
            <div key={feature.title} className="social-card p-6">
              <span className={`mb-3 block h-1.5 w-10 rounded-full bg-gradient-to-r ${feature.tone}`} />
              <h2 className="text-lg font-bold">{feature.title}</h2>
              <p className="mt-1.5 text-sm leading-relaxed text-muted">{feature.body}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-5 py-10 text-[11px] leading-relaxed text-muted">
        <p>© 2026 Zikr-e-Ameen Innovations &amp; Programming Corporation (ZEAIPC).</p>
        <p className="mt-1">Grievance officer: /api/v1/grievance · IT Rules ke tehat 3 ghante ka SLA.</p>
      </footer>
    </main>
  );
}
