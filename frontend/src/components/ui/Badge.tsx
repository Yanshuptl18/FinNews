import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "success" | "warning" | "danger" | "info";

interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral:
    "border-border-subtle bg-surface-tint text-ink-secondary",
  success:
    "border-accent-border bg-accent-muted text-accent dark:text-accent-strong",
  warning:
    "border-amber-600/25 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/12 dark:text-amber-300",
  danger:
    "border-rose-600/25 bg-rose-50 text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/12 dark:text-rose-300",
  info:
    "border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600/40 dark:bg-slate-700/30 dark:text-slate-200",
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
