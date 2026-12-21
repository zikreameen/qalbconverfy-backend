import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Brand ramp taken from the logo: azure -> violet -> magenta.
        brand: { 50: "#eef6ff", 100: "#d9ecff", 200: "#b6dcff", 300: "#7cc4ff", 400: "#43a4ff", 500: "#1688ff", 600: "#246cf2", 700: "#1f52c9" },
        violet: { 500: "#6447f5", 600: "#5a3ee0", 700: "#4a2fb8" },
        magenta: { 500: "#d52bbb", 600: "#bd23a6" },
        ink: "#0f172a",
        slateink: "#151a2e",
        page: "#f8fafc",
        line: "#e2e8f0",
        muted: "#64748b",
        night: { 900: "#090d1b", 800: "#0e1933", 700: "#21133e", 600: "#301133" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"] },
      borderRadius: { xl2: "18px" },
      boxShadow: {
        card: "0 12px 32px rgb(15 23 42 / 6%)",
        lift: "0 18px 44px rgb(15 23 42 / 10%)",
        brand: "0 12px 26px rgb(91 73 232 / 25%)",
      },
      backgroundImage: {
        brand: "linear-gradient(105deg, #1688ff 0%, #6447f5 54%, #d52bbb 100%)",
        "brand-soft": "linear-gradient(135deg, rgb(22 136 255 / 10%), rgb(213 43 187 / 10%))",
        night: "linear-gradient(150deg, #0e1933 0%, #21133e 56%, #301133 100%)",
      },
      keyframes: {
        pop: { "0%": { transform: "scale(.5)", opacity: ".4" }, "50%": { transform: "scale(1.3)", opacity: "1" }, "100%": { transform: "scale(1)", opacity: "0" } },
      },
      animation: { pop: "pop 1.2s ease-out forwards" },
    },
  },
  plugins: [],
} satisfies Config;
