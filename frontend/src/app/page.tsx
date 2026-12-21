import Image from "next/image";
import Link from "next/link";

export const dynamic = "force-dynamic";

const features = [
  {
    title: "Qalb Circles",
    body: "Sirf apno ke liye ek private feed. Jo aapke dil ke qareeb hain, unke liye alag jagah.",
    accent: "text-rose",
  },
  {
    title: "Zubaan Bridge",
    body: "Hindi, Hinglish aur Urdu — apni zubaan mein likho, doosri zubaan mein padho.",
    accent: "text-emerald",
  },
  {
    title: "Sukoon Mode",
    body: "Chronological feed, koi endless scroll nahi. Aaram se, apne waqt par.",
    accent: "text-marigold",
  },
];

export default function Landing() {
  return (
    <main className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-6">
        <Link href="/" className="flex items-center gap-2.5">
          <Image src="/brand/logo-64.png" alt="" width={40} height={40} priority className="h-10 w-10" />
          <span className="font-display text-2xl leading-none">
            Qalb<span className="italic text-rose">Converfy</span>
          </span>
        </Link>
        <nav className="flex items-center gap-2">
          <Link href="/login" className="rounded-full px-4 py-2 text-sm text-inkSoft hover:bg-parchment">
            Sign in
          </Link>
          <Link href="/signup" className="rounded-full bg-ink px-4 py-2 text-sm text-ivory hover:bg-inkSoft">
            Create account
          </Link>
        </nav>
      </header>

      <section className="mx-auto grid max-w-6xl gap-10 px-5 pb-16 pt-6 md:grid-cols-[1.15fr_0.85fr] md:items-center">
        <div>
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-line bg-white/70 px-3 py-1 text-[11px] uppercase tracking-[0.2em] text-inkSoft">
            ZEAIPC · Made in India
          </p>
          <h1 className="font-display text-4xl leading-[1.1] text-ink md:text-6xl">
            Dil ki baat,
            <br />
            <span className="italic text-rose">apni zubaan</span> mein.
          </h1>
          <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-inkSoft">
            QalbConverfy ek Indian-language-first social platform hai — photos, short loops,
            stories aur lambi baatein. Hindi, Hinglish aur Urdu pehle, translation baad mein.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link
              href="/signup"
              className="rounded-full bg-rose px-6 py-3 text-sm font-medium text-ivory shadow-card transition hover:brightness-95"
            >
              Apna Mehfil banao
            </Link>
            <Link
              href="/explore"
              className="rounded-full border border-line bg-white px-6 py-3 text-sm text-ink transition hover:bg-parchment"
            >
              Explore dekho
            </Link>
          </div>
          <dl className="mt-10 grid grid-cols-3 gap-4 border-t border-line pt-6 text-sm">
            {[
              ["11", "milestones shipped"],
              ["621", "backend tests"],
              ["3", "zubaanein"],
            ].map(([value, label]) => (
              <div key={label}>
                <dt className="font-display text-2xl text-ink">{value}</dt>
                <dd className="text-xs uppercase tracking-wider text-inkSoft/70">{label}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="relative">
          <div className="arch-top jaali rounded-2xl border border-line bg-white/70 p-6 shadow-card">
            <div className="rounded-xl bg-ivory p-4">
              <div className="mb-4 flex items-center justify-between">
                <Image src="/brand/logo-256.png" alt="QalbConverfy" width={64} height={64} className="h-14 w-14" />
                <span className="rounded-full bg-parchment px-2.5 py-1 text-[10px] uppercase tracking-[0.16em] text-inkSoft">
                  Qalb Circles
                </span>
              </div>
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-full bg-parchment font-semibold">A</div>
                <div>
                  <p className="text-sm font-semibold">Arman Ansari</p>
                  <p className="text-xs text-inkSoft/70">@arman · 2m</p>
                </div>
              </div>
              <p className="urdu mt-4 text-right text-lg leading-loose">
                دل سے لکھا ہے، دل سے پڑھیں۔
              </p>
              <p className="mt-3 text-xs text-inkSoft/80">
                Zubaan Bridge: اردو → हिन्दी · “Dil se likha hai, dil se padhein.”
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="border-y border-line bg-white/50">
        <div className="mx-auto grid max-w-6xl gap-6 px-5 py-12 md:grid-cols-3">
          {features.map((feature) => (
            <div key={feature.title} className="rounded-2xl border border-line bg-ivory p-6">
              <h2 className={`font-display text-xl ${feature.accent}`}>{feature.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-inkSoft">{feature.body}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-5 py-10 text-xs text-inkSoft/70">
        <p>© 2026 Zikr-e-Ameen Innovations &amp; Programming Corporation (ZEAIPC).</p>
        <p className="mt-1">Grievance officer details: /api/v1/grievance · IT Rules ke tehat 3 ghante ka SLA.</p>
      </footer>
    </main>
  );
}
