import type { ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
  variant?: "default" | "tinted";
}

export function Card({ children, className = "", variant = "default" }: CardProps) {
  const surfaceClass =
    variant === "tinted"
      ? "bg-surface-tint border-border-subtle"
      : "bg-surface border-border-subtle";
  return (
    <div
      className={`rounded-2xl border p-5 shadow-card transition-all duration-150 ${surfaceClass} ${className}`}
    >
      {children}
    </div>
  );
}
