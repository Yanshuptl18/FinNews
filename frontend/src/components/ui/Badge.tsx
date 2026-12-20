import type { ReactNode } from "react";

type BadgeVariant = "emerald" | "amber" | "slate" | "rose";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  emerald: "bg-emerald-500/10 text-emerald-300 ring-1 ring-inset ring-emerald-500/25",
  amber: "bg-amber-500/10 text-amber-300 ring-1 ring-inset ring-amber-500/25",
  slate: "bg-slate-500/10 text-slate-300 ring-1 ring-inset ring-slate-500/25",
  rose: "bg-rose-500/10 text-rose-300 ring-1 ring-inset ring-rose-500/25",
};

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
}

export function Badge({ children, variant = "slate", className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
