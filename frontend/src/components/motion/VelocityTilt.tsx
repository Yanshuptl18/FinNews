import { useRef, useState, type MouseEvent, type ReactNode } from "react";
import { useCanHover, useReducedMotion } from "../../hooks/useMotion";

interface VelocityTiltProps {
  children: ReactNode;
  maxTilt?: number;
  className?: string;
}

/**
 * Ultra-subtle 3D perspective tilt modulated lightly by pointer velocity.
 * Disabled automatically on touch devices and when reduced motion is enabled.
 */
export function VelocityTilt({
  children,
  maxTilt = 2.6,
  className = "",
}: VelocityTiltProps) {
  const ref = useRef<HTMLDivElement>(null);
  const lastRef = useRef<{ x: number; y: number; t: number } | null>(null);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const [tilt, setTilt] = useState({ rx: 0, ry: 0, active: false });

  const enabled = !reduced && canHover;

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    if (!enabled || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const now = performance.now();
    let velocityFactor = 1;
    if (lastRef.current) {
      const dt = Math.max(now - lastRef.current.t, 8);
      const speed = Math.hypot(e.clientX - lastRef.current.x, e.clientY - lastRef.current.y) / dt;
      velocityFactor = Math.min(1.25, 0.85 + speed * 0.25);
    }
    lastRef.current = { x: e.clientX, y: e.clientY, t: now };

    const normX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    const normY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    const bound = maxTilt * velocityFactor;

    setTilt({
      rx: Math.max(-maxTilt * 1.25, Math.min(maxTilt * 1.25, -normY * bound)),
      ry: Math.max(-maxTilt * 1.25, Math.min(maxTilt * 1.25, normX * bound)),
      active: true,
    });
  };

  const handleMouseLeave = () => {
    lastRef.current = null;
    setTilt({ rx: 0, ry: 0, active: false });
  };

  return (
    <div
      ref={ref}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={className}
      style={{
        transform: enabled
          ? `perspective(960px) rotateX(${tilt.rx.toFixed(2)}deg) rotateY(${tilt.ry.toFixed(2)}deg)`
          : undefined,
        transition: tilt.active
          ? "transform 110ms cubic-bezier(0.22, 1, 0.36, 1)"
          : "transform 320ms cubic-bezier(0.22, 1, 0.36, 1)",
        willChange: tilt.active ? "transform" : "auto",
      }}
    >
      {children}
    </div>
  );
}
