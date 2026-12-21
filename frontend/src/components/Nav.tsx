"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { LanguageToggle } from "@/components/LanguageProvider";
import { api } from "@/lib/api";
import { useT } from "@/lib/i18n";

const items = [
  { href: "/home", key: "feed", icon: "home" },
  { href: "/explore", key: "explore", icon: "compass" },
  { href: "/search", key: "search", icon: "search" },
  { href: "/notifications", key: "notifications", icon: "bell" },
  { href: "/settings", key: "settings", icon: "cog" },
] as const;

function Glyph({ name }: { name: string }) {
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" aria-hidden="true" {...common}>
      {name === "home" && <path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z" />}
      {name === "compass" && <><circle cx="12" cy="12" r="8.5" /><path d="m15 9-2.2 5.2L8 16l2.2-5.2z" /></>}
      {name === "search" && <><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></>}
      {name === "bell" && <><path d="M6.5 9a5.5 5.5 0 0 1 11 0c0 4 1.5 5.5 1.5 5.5H5S6.5 13 6.5 9Z" /><path d="M10 18a2 2 0 0 0 4 0" /></>}
      {name === "cog" && <><circle cx="12" cy="12" r="3" /><path d="M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6l1.4 1.4m10 10 1.4 1.4m0-12.8-1.4 1.4m-10 10L5.6 18.4" /></>}
    </svg>
  );
}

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
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col justify-between px-4 py-6 lg:flex">
        <div>
          <Link href="/home" className="mb-6 flex items-center gap-2.5 px-2">
            <Image src="/brand/logo-v2-64.png" alt="" width={40} height={40} priority className="h-10 w-10" />
            <span className="font-sans text-[19px] font-extrabold leading-none tracking-tight text-ink">
              Qalb<span className="bg-brand bg-clip-text text-transparent">Converfy</span>
            </span>
          </Link>

          <nav className="brand-nav p-2">
            <ul className="space-y-1">
              {items.map((item) => {
                const active = pathname === item.href;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={`brand-nav__item flex items-center gap-3 px-3 py-2.5 text-sm font-medium ${
                        active ? "brand-nav__item--active" : ""
                      }`}
                    >
                      <Glyph name={item.icon} />
                      {t[item.key]}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>

        <div className="space-y-3">
          <LanguageToggle />
          <button type="button" onClick={signOut} className="btn-ghost w-full rounded-xl px-3 py-2 text-sm">
            {t.logout}
          </button>
        </div>
      </aside>

      <nav className="fixed inset-x-0 bottom-0 z-40 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:hidden">
        <div className="brand-nav mx-auto flex max-w-md items-center justify-around px-2 py-2">
          {items.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-label={t[item.key]}
                className={`brand-nav__item flex min-w-0 flex-1 flex-col items-center gap-0.5 px-1.5 py-1.5 text-[10px] ${
                  active ? "brand-nav__item--active" : ""
                }`}
              >
                <Glyph name={item.icon} />
                {t[item.key]}
              </Link>
            );
          })}
        </div>
      </nav>
    </>
  );
}
