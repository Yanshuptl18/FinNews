import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useReducedMotion } from "../../hooks/useMotion";

export interface SlidingTabItem {
  id: string;
  label: string;
  href?: string;
}

interface SlidingTabsProps {
  items: SlidingTabItem[];
  activeId: string;
  onChange: (id: string) => void;
  ariaLabel: string;
  variant?: "surface" | "chrome";
  className?: string;
}

/**
 * Horizontal segmented tab group with a smoothly gliding active indicator pill.
 */
export function SlidingTabs({
  items,
  activeId,
  onChange,
  ariaLabel,
  variant = "surface",
  className = "",
}: SlidingTabsProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const itemRefs = useRef<Record<string, HTMLElement | null>>({});
  const reduced = useReducedMotion();
  const [pill, setPill] = useState<{ left: number; width: number; ready: boolean }>({
    left: 0,
    width: 0,
    ready: false,
  });

  const measure = useCallback(() => {
    const activeEl = itemRefs.current[activeId];
    if (!activeEl) {
      setPill((prev) => ({ ...prev, ready: false }));
      return;
    }
    setPill({
      left: activeEl.offsetLeft,
      width: activeEl.offsetWidth,
      ready: true,
    });
  }, [activeId]);

  useLayoutEffect(() => {
    measure();
  }, [measure, items.length]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);

  const wrapperClass =
    variant === "chrome"
      ? "bg-chrome-surface border-chrome-border"
      : "bg-surface-tint border-border-subtle";

  const pillClass =
    variant === "chrome"
      ? "bg-chrome border border-accent-border"
      : "bg-surface border border-accent-border shadow-card";

  return (
    <div
      ref={containerRef}
      role="tablist"
      aria-label={ariaLabel}
      className={`relative inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border p-1 ${wrapperClass} ${className}`}
    >
      {pill.ready ? (
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute bottom-1 top-1 rounded-md ${pillClass}`}
          style={{
            width: `${pill.width}px`,
            transform: `translate3d(${pill.left}px, 0, 0)`,
            transition: reduced
              ? "none"
              : "transform 240ms cubic-bezier(0.22, 1, 0.36, 1), width 240ms cubic-bezier(0.22, 1, 0.36, 1)",
          }}
        />
      ) : null}

      {items.map((item) => {
        const active = item.id === activeId;
        const baseClasses = `relative z-10 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors duration-150 ${
          variant === "chrome"
            ? active
              ? "text-chrome-ink"
              : "text-chrome-muted hover:text-chrome-ink"
            : active
              ? "text-ink-primary"
              : "text-ink-muted hover:text-ink-primary"
        }`;

        if (item.href) {
          return (
            <a
              key={item.id}
              ref={(node) => {
                itemRefs.current[item.id] = node;
              }}
              href={item.href}
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.id)}
              className={baseClasses}
            >
              {item.label}
            </a>
          );
        }

        return (
          <button
            key={item.id}
            ref={(node) => {
              itemRefs.current[item.id] = node;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={baseClasses}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
