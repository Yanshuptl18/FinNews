import type { ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className = "" }: CardProps) {
  return (
    <div
      className={`rounded-xl border border-border-subtle bg-surface p-5 shadow-sm transition-colors ${className}`}
    >
      {children}
    </div>
  );
}
