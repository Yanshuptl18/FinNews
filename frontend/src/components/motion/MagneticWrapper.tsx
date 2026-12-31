import { useRef, useState, type MouseEvent, type ReactNode } from "react";
import { useCanHover, useReducedMotion } from "../../hooks/useMotion";

interface MagneticWrapperProps {
  children: ReactNode;
  strength?: number;
  className?: string;
}

/**
 * Restrained cursor-following wrapper for key primary actions.
 * Disabled automatically on touch devices and when reduced motion is preferred.
 */
export function MagneticWrapper({
  children,
  strength = 4,
  className = "inline-flex",
}: MagneticWrapperProps) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [active, setActive] = useState(false);

  const enabled = !reduced && canHover;

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    if (!enabled || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const relX = (e.clientX - (rect.left + rect.width / 2)) / (rect.width / 2);
    const relY = (e.clientY - (rect.top + rect.height / 2)) / (rect.height / 2);
    setActive(true);
    setOffset({
      x: Math.max(-strength, Math.min(strength, relX * strength)),
      y: Math.max(-strength, Math.min(strength, relY * strength)),
    });
  };

  const handleMouseLeave = () => {
    setActive(false);
    setOffset({ x: 0, y: 0 });
  };

  return (
    <div
      ref={ref}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={className}
      style={{
        transform: enabled ? `translate3d(${offset.x.toFixed(2)}px, ${offset.y.toFixed(2)}px, 0)` : undefined,
        transition: active
          ? "transform 90ms cubic-bezier(0.22, 1, 0.36, 1)"
          : "transform 260ms cubic-bezier(0.34, 1.32, 0.64, 1)",
        willChange: active ? "transform" : "auto",
      }}
    >
      {children}
    </div>
  );
}
