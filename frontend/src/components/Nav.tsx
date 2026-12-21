"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { LanguageToggle } from "@/components/LanguageProvider";
import { api } from "@/lib/api";
import { useT } from "@/lib/i18n";

const items = [
  { href: "/home", key: "feed", glyph: "⌂" },
  { href: "/explore", key: "explore", glyph: "◈" },
  { href: "/search", key: "search", glyph: "⌕" },
  { href: "/notifications", key: "notifications", glyph: "◔" },
  { href: "/settings", key: "settings", glyph: "⚙" },
] as const;

export function Nav() {
  const { t } = useT();
  const pathname = usePathname();
  const router = useRouter();

  async function signOut() {
    try {
      await api("/_allauth/browser/v1/auth/session", { method: "DELETE" });
    } finally {
      router.push("/");
      router.refresh();
    }
  }

  return (
    <>
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col justify-between border-r border-line bg-white/60 px-4 py-6 md:flex">
        <div>
          <Link href="/home" className="flex items-center gap-2.5 px-2">
            <Image
              src="/brand/logo-64.png"
              alt=""
              width={36}
              height={36}
              priority
              className="h-9 w-9"
            />
            <span>
              <span className="block font-display text-[19px] leading-none tracking-tight text-ink">
                Qalb<span className="italic text-rose">Converfy</span>
              </span>
              <span className="mt-1 block text-[10px] uppercase tracking-[0.18em] text-inkSoft/60">
                ZEAIPC
              </span>
            </span>
          </Link>
          <nav className="mt-8 space-y-1">
            {items.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                    active ? "bg-ink text-ivory" : "text-inkSoft hover:bg-parchment"
                  }`}
                >
                  <span aria-hidden className="text-base">{item.glyph}</span>
                  {t[item.key]}
                </Link>
              );
            })}
          </nav>
        </div>
        <div className="space-y-3">
          <LanguageToggle />
          <button
            type="button"
            onClick={signOut}
            className="w-full rounded-xl border border-line px-3 py-2 text-sm text-inkSoft transition hover:bg-parchment"
          >
            {t.logout}
          </button>
        </div>
      </aside>

      <nav className="fixed inset-x-0 bottom-0 z-40 flex items-center justify-around border-t border-line bg-white/90 px-2 py-2 backdrop-blur md:hidden">
        {items.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            aria-label={t[item.key]}
            className={`flex flex-col items-center gap-0.5 rounded-lg px-3 py-1 text-[11px] ${
              pathname === item.href ? "text-rose" : "text-inkSoft"
            }`}
          >
            <span aria-hidden className="text-lg">{item.glyph}</span>
            {t[item.key]}
          </Link>
        ))}
      </nav>
    </>
  );
}
