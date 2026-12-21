import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0F1B2D",
        inkSoft: "#243247",
        ivory: "#FAF6EF",
        parchment: "#F2EADC",
        marigold: "#E8A33D",
        rose: "#C2455B",
        emerald: "#1F7A5C",
        line: "#E4D9C7",
      },
      fontFamily: {
        display: ["Fraunces", "Georgia", "serif"],
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        urdu: ["'Noto Nastaliq Urdu'", "'Jameel Noori Nastaleeq'", "serif"],
      },
      boxShadow: { card: "0 1px 2px rgba(15,27,45,.06), 0 8px 24px -16px rgba(15,27,45,.35)" },
      borderRadius: { xl2: "1.25rem" },
    },
  },
  plugins: [],
} satisfies Config;
