import { useEffect, useState } from "react";
import { useReducedMotion } from "../../hooks/useMotion";

interface ToggleSquashProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  id?: string;
  name?: string;
}

/**
 * Tactile switch control with a subtle squash-and-release thumb animation.
 */
export function ToggleSquash({ checked, onChange, label, id, name }: ToggleSquashProps) {
  const reduced = useReducedMotion();
  const [pulseKey, setPulseKey] = useState(0);

  useEffect(() => {
    if (reduced) return;
    setPulseKey((k) => k + 1);
  }, [checked, reduced]);

  return (
    <label
      htmlFor={id}
      className="inline-flex cursor-pointer select-none items-center gap-2.5 text-xs text-ink-secondary"
    >
      <span className="relative inline-flex shrink-0 items-center">
        <input
          id={id}
          name={name}
          type="checkbox"
          role="switch"
          aria-checked={checked}
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          className="peer sr-only"
        />
        <span
          className={`flex h-5 w-9 items-center rounded-full border p-0.5 transition-colors duration-200 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent-soft ${
            checked
              ? "border-accent bg-accent"
              : "border-border-strong bg-surface-tint"
          }`}
        >
          <span
            key={pulseKey}
            className={`h-3.5 w-3.5 rounded-full bg-white shadow-sm transition-transform duration-200 ease-out ${
              checked ? "translate-x-4" : "translate-x-0"
            } ${!reduced && pulseKey > 1 ? "fn-toggle-squash" : ""}`}
          />
        </span>
      </span>
      <span>{label}</span>
    </label>
  );
}
