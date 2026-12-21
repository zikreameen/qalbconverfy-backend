"use client";

import { useEffect, useMemo, useState } from "react";

import { LanguageContext, dictionaries, useT, type Lang } from "@/lib/i18n";

const COOKIE = "qalb_lang";

export function LanguageProvider({
  initialLang,
  children,
}: {
  initialLang: Lang;
  children: React.ReactNode;
}) {
  const [lang, setLangState] = useState<Lang>(initialLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ur" ? "rtl" : "ltr";
  }, [lang]);

  const value = useMemo(
    () => ({
      lang,
      t: dictionaries[lang],
      setLang: (next: Lang) => {
        document.cookie = `${COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`;
        setLangState(next);
      },
    }),
    [lang],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function LanguageToggle() {
  const { lang, setLang } = useT();
  const options: { key: Lang; label: string }[] = [
    { key: "en", label: "EN" },
    { key: "hi", label: "हि" },
    { key: "ur", label: "اردو" },
  ];
  return (
    <div className="flex items-center gap-1 rounded-full border border-line bg-white/70 p-1" role="group" aria-label="Language">
      {options.map((option) => (
        <button
          key={option.key}
          type="button"
          onClick={() => setLang(option.key)}
          aria-pressed={lang === option.key}
          className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
            lang === option.key ? "bg-ink text-ivory" : "text-inkSoft hover:bg-parchment"
          } ${option.key === "ur" ? "urdu" : ""}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
