import { useEffect, useId, useState } from "react";
import { useReducedMotion } from "../../hooks/useMotion";

interface LiquidHeartButtonProps {
  saved: boolean;
  onToggle: () => void;
  ariaLabel: string;
  label?: string;
  savedLabel?: string;
  variant?: "surface" | "chrome";
  className?: string;
}

/**
 * Watchlist favourite toggle featuring a muted-emerald liquid fill transition.
 */
export function LiquidHeartButton({
  saved,
  onToggle,
  ariaLabel,
  label = "Save",
  savedLabel = "Saved",
  variant = "surface",
  className = "",
}: LiquidHeartButtonProps) {
  const clipId = useId();
  const reduced = useReducedMotion();
  const [popKey, setPopKey] = useState(0);

  useEffect(() => {
    if (reduced) return;
    setPopKey((k) => k + 1);
  }, [saved, reduced]);

  const baseClass =
    variant === "chrome"
      ? saved
        ? "border-accent-border bg-accent-muted text-[#3FF3F5]"
        : "border-chrome-border bg-chrome-surface text-chrome-ink hover:border-border-strong"
      : saved
        ? "border-accent-border bg-accent-muted text-accent-soft"
        : "border-border-subtle bg-surface text-ink-secondary hover:border-border-strong hover:text-ink-primary";

  const heartPath =
    "M12 20.5s-7-4.55-9.2-8.4C1.2 9.2 2.9 5.5 6.8 5.5c2.1 0 3.7 1.1 5.2 2.9 1.5-1.8 3.1-2.9 5.2-2.9 3.9 0 5.6 3.7 4 6.6-2.2 3.85-9.2 8.4-9.2 8.4Z";

  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={ariaLabel}
      aria-pressed={saved}
      className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-[11px] font-medium transition-colors duration-150 ${baseClass} ${className}`}
    >
      <svg
        key={popKey}
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
        className={`shrink-0 ${!reduced && popKey > 1 && saved ? "fn-heart-pop" : ""}`}
      >
        <defs>
          <clipPath id={clipId}>
            <path d={heartPath} />
          </clipPath>
        </defs>
        <g clipPath={`url(#${clipId})`}>
          <rect
            x="0"
            y={saved ? "0" : "24"}
            width="24"
            height="24"
            fill={variant === "chrome" ? "#3FF3F5" : "var(--fn-accent)"}
            style={{
              transition: reduced ? "none" : "y 340ms cubic-bezier(0.22, 1, 0.36, 1)",
            }}
          />
        </g>
        <path
          d={heartPath}
          stroke={
            saved
              ? variant === "chrome"
                ? "#3FF3F5"
                : "var(--fn-accent)"
              : "currentColor"
          }
          strokeWidth="1.75"
          strokeLinejoin="round"
        />
      </svg>
      <span>{saved ? savedLabel : label}</span>
    </button>
  );
}
