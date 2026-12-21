import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";

import { LanguageProvider } from "@/components/LanguageProvider";
import type { Lang } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "QalbConverfy — dil ki baat, apni zubaan mein", template: "%s · QalbConverfy" },
  description:
    "QalbConverfy by ZEAIPC: an Indian-language-first social platform. Hindi, Hinglish and Urdu, with Qalb Circles for the people closest to you.",
  applicationName: "QalbConverfy",
};

export const viewport: Viewport = { themeColor: "#FAF6EF", width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const store = await cookies();
  const cookieLang = store.get("qalb_lang")?.value;
  const lang: Lang = cookieLang === "hi" || cookieLang === "ur" ? cookieLang : "en";

  return (
    <html lang={lang} dir={lang === "ur" ? "rtl" : "ltr"}>
      <body className="font-sans antialiased">
        <LanguageProvider initialLang={lang}>{children}</LanguageProvider>
      </body>
    </html>
  );
}
