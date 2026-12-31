import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--fn-canvas)",
        surface: {
          DEFAULT: "var(--fn-surface)",
          tint: "var(--fn-surface-tint)",
          elevated: "var(--fn-surface-elevated)",
          hover: "var(--fn-surface-hover)",
        },
        border: {
          subtle: "var(--fn-border-subtle)",
          strong: "var(--fn-border-strong)",
        },
        ink: {
          primary: "var(--fn-ink-primary)",
          secondary: "var(--fn-ink-secondary)",
          muted: "var(--fn-ink-muted)",
        },
        accent: {
          DEFAULT: "var(--fn-accent)",
          strong: "var(--fn-accent-strong)",
          soft: "var(--fn-accent-soft)",
          muted: "var(--fn-accent-muted)",
          border: "var(--fn-accent-border)",
        },
      },
      boxShadow: {
        card: "var(--fn-shadow-card)",
        "card-hover": "var(--fn-shadow-hover)",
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
