import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface OriginMenuOption<T extends string> {
  value: T;
  label: string;
}

interface OriginMenuProps<T extends string> {
  value: T;
  options: OriginMenuOption<T>[];
  onChange: (value: T) => void;
  ariaLabel: string;
  variant?: "surface" | "chrome";
  align?: "left" | "right";
  className?: string;
}

/**
 * Viewport-aware popover menu that animates outward from its triggering corner.
 */
export function OriginMenu<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
  variant = "surface",
  align = "right",
  className = "",
}: OriginMenuProps<T>) {
  const [open, setOpen] = useState(false);
  const [origin, setOrigin] = useState<string>(align === "right" ? "top right" : "top left");
  const [openUp, setOpenUp] = useState(false);
  const [shiftRight, setShiftRight] = useState(align === "right");
  const rootRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const computePlacement = useCallback(() => {
    if (!rootRef.current) return;
    const rect = rootRef.current.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    const estimatedHeight = Math.min(options.length * 36 + 16, 260);
    const shouldOpenUp = spaceBelow < estimatedHeight && rect.top > estimatedHeight;
    const shouldAlignRight =
      align === "right" ? rect.right > 200 : window.innerWidth - rect.left < 200;

    setOpenUp(shouldOpenUp);
    setShiftRight(shouldAlignRight);
    setOrigin(`${shouldOpenUp ? "bottom" : "top"} ${shouldAlignRight ? "right" : "left"}`);
  }, [align, options.length]);

  useLayoutEffect(() => {
    if (open) computePlacement();
  }, [computePlacement, open]);

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("mousedown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const currentLabel = options.find((opt) => opt.value === value)?.label ?? value;
  const triggerClass =
    variant === "chrome"
      ? "border-chrome-border bg-chrome-surface text-chrome-ink hover:border-[#415048]"
      : "border-border-subtle bg-surface text-ink-primary hover:border-border-strong";

  return (
    <div ref={rootRef} className={`relative inline-block ${className}`}>
      <button
        type="button"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className={`inline-flex h-9 min-w-[140px] items-center justify-between gap-2 rounded-lg border px-3 text-xs font-medium transition-colors ${triggerClass}`}
      >
        <span className="truncate">{currentLabel}</span>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 opacity-70 transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        />
      </button>

      {open ? (
        <div
          ref={menuRef}
          role="listbox"
          aria-label={ariaLabel}
          style={{ transformOrigin: origin }}
          className={`fn-menu-open absolute z-40 max-h-64 min-w-[180px] overflow-auto rounded-xl border border-border-strong bg-surface p-1 shadow-modal ${
            openUp ? "bottom-full mb-1.5" : "top-full mt-1.5"
          } ${shiftRight ? "right-0" : "left-0"}`}
        >
          {options.map((opt) => {
            const selected = opt.value === value;
            return (
              <button
                key={opt.value}
                type="button"
                role="option"
                aria-selected={selected}
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                }}
                className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                  selected
                    ? "bg-accent-muted font-semibold text-accent-soft"
                    : "text-ink-secondary hover:bg-surface-tint hover:text-ink-primary"
                }`}
              >
                <span className="truncate">{opt.label}</span>
                {selected ? <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" /> : null}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
