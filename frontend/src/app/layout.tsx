import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";

import { LanguageProvider } from "@/components/LanguageProvider";
import type { Lang } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://qalbconverfy.vercel.app"),
  title: { default: "QalbConverfy — dil ki baat, apni zubaan mein", template: "%s · QalbConverfy" },
  description:
    "QalbConverfy by ZEAIPC: an Indian-language-first social platform. Hindi, Hinglish and Urdu, with Qalb Circles for the people closest to you.",
  applicationName: "QalbConverfy",
  icons: {
    icon: [{ url: "/brand/logo-v2-64.png", sizes: "64x64", type: "image/png" }],
    apple: [{ url: "/apple-icon.png", sizes: "180x180" }],
    shortcut: ["/brand/logo-v2-64.png"],
  },
  openGraph: {
    title: "QalbConverfy — dil ki baat, apni zubaan mein",
    description: "Hindi, Hinglish aur Urdu pehle. Qalb Circles sirf apno ke liye.",
    images: [{ url: "/brand/og-v2.png", width: 1200, height: 630, alt: "QalbConverfy" }],
    type: "website",
  },
  twitter: { card: "summary_large_image", images: ["/brand/og-v2.png"] },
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
