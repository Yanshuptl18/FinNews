import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "success" | "warning" | "danger" | "info";

interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-border-subtle bg-surface-elevated text-ink-secondary",
  success: "border-border-strong bg-surface-hover text-ink-primary",
  warning: "border-border-strong bg-surface-elevated text-ink-secondary",
  danger: "border-accent-border bg-accent-muted text-accent-soft",
  info: "border-border-subtle bg-surface-tint text-ink-secondary",
};

export function Badge({ children, tone = "neutral", className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
