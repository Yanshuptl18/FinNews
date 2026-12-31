import type { ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
  variant?: "default" | "tinted" | "dark";
  flush?: boolean;
}

export function Card({
  children,
  className = "",
  variant = "default",
  flush = false,
}: CardProps) {
  const variantClass =
    variant === "tinted"
      ? "border-border-subtle bg-surface-tint"
      : variant === "dark"
        ? "border-chrome-border bg-chrome text-chrome-ink"
        : "border-border-subtle bg-surface";
  const paddingClass = flush ? "p-0" : "p-5";
  return (
    <div
      className={`rounded-xl border shadow-card transition-colors duration-150 ${variantClass} ${paddingClass} ${className}`}
    >
      {children}
    </div>
  );
}
