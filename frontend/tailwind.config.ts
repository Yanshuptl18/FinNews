import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--fn-canvas)",
        chrome: {
          DEFAULT: "var(--fn-chrome)",
          surface: "var(--fn-chrome-surface)",
          hover: "var(--fn-chrome-hover)",
          border: "var(--fn-chrome-border)",
          ink: "var(--fn-chrome-ink)",
          muted: "var(--fn-chrome-muted)",
        },
        hero: {
          DEFAULT: "var(--fn-hero-bg)",
          surface: "var(--fn-hero-surface)",
          border: "var(--fn-hero-border)",
          ink: "var(--fn-hero-ink)",
          muted: "var(--fn-hero-muted)",
        },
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
        negative: {
          DEFAULT: "var(--fn-negative)",
          soft: "var(--fn-negative-soft)",
          muted: "var(--fn-negative-muted)",
          border: "var(--fn-negative-border)",
        },
        caution: {
          DEFAULT: "var(--fn-caution)",
          muted: "var(--fn-caution-muted)",
          border: "var(--fn-caution-border)",
        },
      },
      boxShadow: {
        card: "var(--fn-shadow-card)",
        "card-hover": "var(--fn-shadow-hover)",
        modal: "var(--fn-shadow-modal)",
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
      keyframes: {
        "fn-fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        "fn-modal-in": {
          from: { opacity: "0", transform: "translateY(-6px) scale(0.99)" },
          to: { opacity: "1", transform: "translateY(0) scale(1)" },
        },
      },
      animation: {
        "page-in": "fn-fade-in 180ms ease-out",
        "modal-in": "fn-modal-in 150ms ease-out",
      },
    },
  },
  plugins: [],
} satisfies Config;
