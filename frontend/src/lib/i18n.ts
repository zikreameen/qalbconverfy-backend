"use client";

import { createContext, useContext } from "react";

export type Lang = "en" | "hi" | "ur";

export const dictionaries = {
  en: {
    appName: "QalbConverfy",
    tagline: "Dil ki baat, apni zubaan mein",
    feed: "Feed",
    explore: "Explore",
    search: "Search",
    notifications: "Notifications",
    settings: "Settings",
    profile: "Profile",
    follow: "Follow",
    following: "Following",
    requested: "Requested",
    like: "Like",
    comment: "Comment",
    save: "Save",
    share: "Share",
    composerPlaceholder: "Kya dil mein hai? Hindi, Hinglish ya Urdu — apni zubaan mein likho…",
    post: "Post",
    empty: "Abhi kuch nahi hai. Pehla post tumhara ho sakta hai.",
    login: "Sign in",
    signup: "Create account",
    email: "Email",
    password: "Password",
    logout: "Sign out",
  },
  hi: {
    appName: "क़ल्बConverfy",
    tagline: "दिल की बात, अपनी ज़ुबान में",
    feed: "फ़ीड",
    explore: "खोजें",
    search: "खोज",
    notifications: "सूचनाएँ",
    settings: "सेटिंग्स",
    profile: "प्रोफ़ाइल",
    follow: "फ़ॉलो",
    following: "फ़ॉलोइंग",
    requested: "अनुरोध भेजा",
    like: "पसंद",
    comment: "टिप्पणी",
    save: "सहेजें",
    share: "साझा",
    composerPlaceholder: "क्या दिल में है? हिन्दी, हिंग्लिश या उर्दू में लिखो…",
    post: "पोस्ट",
    empty: "अभी कुछ नहीं है। पहला पोस्ट तुम्हारा हो सकता है।",
    login: "साइन इन",
    signup: "खाता बनाएँ",
    email: "ईमेल",
    password: "पासवर्ड",
    logout: "साइन आउट",
  },
  ur: {
    appName: "قلب Converfy",
    tagline: "دل کی بات، اپنی زبان میں",
    feed: "فیڈ",
    explore: "دریافت",
    search: "تلاش",
    notifications: "اطلاعات",
    settings: "ترتیبات",
    profile: "پروفائل",
    follow: "فالو",
    following: "فالو کر رہے ہیں",
    requested: "درخواست بھیجی",
    like: "پسند",
    comment: "تبصرہ",
    save: "محفوظ",
    share: "شیئر",
    composerPlaceholder: "دل میں کیا ہے؟ ہندی، ہنگلش یا اردو میں لکھیں…",
    post: "پوسٹ",
    empty: "ابھی کچھ نہیں ہے۔ پہلی پوسٹ آپ کی ہو سکتی ہے۔",
    login: "سائن اِن",
    signup: "اکاؤنٹ بنائیں",
    email: "ای میل",
    password: "پاس ورڈ",
    logout: "سائن آؤٹ",
  },
} as const;

export type Dictionary = { readonly [K in keyof (typeof dictionaries)["en"]]: string };
export const LanguageContext = createContext<{ lang: Lang; t: Dictionary; setLang: (l: Lang) => void }>({
  lang: "en",
  t: dictionaries.en,
  setLang: () => undefined,
});

export function useT() {
  return useContext(LanguageContext);
}
