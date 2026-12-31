import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "success" | "warning" | "danger" | "info";

interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-border-subtle bg-surface-elevated text-ink-secondary",
  success: "border-accent-border bg-accent-muted text-accent-soft",
  warning: "border-caution-border bg-caution-muted text-caution",
  danger: "border-negative-border bg-negative-muted text-negative-soft",
  info: "border-border-strong bg-surface-tint text-ink-primary",
};

export function Badge({ children, tone = "neutral", className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-medium leading-4 ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
