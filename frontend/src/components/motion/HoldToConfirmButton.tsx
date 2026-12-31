import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useReducedMotion } from "../../hooks/useMotion";

interface HoldToConfirmButtonProps {
  onConfirm: () => void;
  ariaLabel: string;
  children: ReactNode;
  holdLabel?: string;
  durationMs?: number;
  className?: string;
}

/**
 * Prevents accidental destructive actions by requiring a sustained hold
 * (pointer or Space/Enter) with a live linear progress fill.
 */
export function HoldToConfirmButton({
  onConfirm,
  ariaLabel,
  children,
  holdLabel = "Keep holding",
  durationMs = 750,
  className = "",
}: HoldToConfirmButtonProps) {
  const reduced = useReducedMotion();
  const [holding, setHolding] = useState(false);
  const [progress, setProgress] = useState(0);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number>(0);
  const completedRef = useRef<boolean>(false);

  const stop = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setHolding(false);
    setProgress(0);
    completedRef.current = false;
  }, []);

  const start = useCallback(() => {
    if (rafRef.current !== null) return;
    completedRef.current = false;
    setHolding(true);
    const effectiveDuration = reduced ? 320 : durationMs;
    startRef.current = performance.now();

    const tick = (now: number) => {
      const elapsed = now - startRef.current;
      const pct = Math.min(1, elapsed / effectiveDuration);
      setProgress(pct);
      if (pct >= 1) {
        rafRef.current = null;
        completedRef.current = true;
        setHolding(false);
        setProgress(0);
        onConfirm();
        return;
      }
      rafRef.current = window.requestAnimationFrame(tick);
    };

    rafRef.current = window.requestAnimationFrame(tick);
  }, [durationMs, onConfirm, reduced]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  return (
    <button
      type="button"
      aria-label={ariaLabel}
      title="Hold to confirm removal"
      onPointerDown={(e) => {
        if (e.button !== 0 && e.pointerType === "mouse") return;
        start();
      }}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onKeyDown={(e) => {
        if ((e.key === " " || e.key === "Enter") && !e.repeat) {
          e.preventDefault();
          start();
        }
      }}
      onKeyUp={(e) => {
        if (e.key === " " || e.key === "Enter") {
          e.preventDefault();
          stop();
        }
      }}
      onBlur={stop}
      className={`relative inline-flex h-7 select-none items-center gap-1 overflow-hidden rounded-md border border-border-subtle bg-surface px-2.5 text-[11px] font-medium text-ink-muted transition-colors hover:border-negative-border hover:text-negative-soft ${className}`}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 left-0 bg-negative-muted"
        style={{
          width: `${(progress * 100).toFixed(1)}%`,
          transition: holding ? "none" : "width 140ms ease-out",
        }}
      />
      <span className="relative z-10 inline-flex items-center gap-1">
        {holding ? holdLabel : children}
      </span>
    </button>
  );
}
