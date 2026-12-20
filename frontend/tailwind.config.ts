import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0a0d12",
        surface: {
          DEFAULT: "#11161e",
          elevated: "#171e29",
          hover: "#1d2633",
        },
        border: {
          subtle: "#222c3a",
          strong: "#313f52",
        },
        accent: {
          DEFAULT: "#10b981",
          muted: "rgba(16, 185, 129, 0.14)",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
} satisfies Config;
