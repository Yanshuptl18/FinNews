import { useEffect, useState, type RefObject } from "react";
import { useReducedMotion } from "./useMotion";

/**
 * Lightweight rAF-throttled scroll progress (0..1) relative to an element
 * passing through the viewport. Returns static 0.5 when reduced motion is enabled.
 */
export function useSectionScrollProgress(ref: RefObject<HTMLElement | null>): number {
  const reduced = useReducedMotion();
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (reduced) {
      setProgress(0.5);
      return;
    }

    let rafId: number | null = null;
    const update = () => {
      rafId = null;
      const el = ref.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const vh = window.innerHeight || 1;
      const total = rect.height + vh;
      const raw = (vh - rect.top) / Math.max(total, 1);
      setProgress(Math.max(0, Math.min(1, raw)));
    };

    const onScroll = () => {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [ref, reduced]);

  return progress;
}

/**
 * Tracks overall window scroll depth in pixels (clamped at maxPx for hero parallax).
 */
export function useWindowScrollY(maxPx = 900): number {
  const reduced = useReducedMotion();
  const [scrollY, setScrollY] = useState(0);

  useEffect(() => {
    if (reduced) {
      setScrollY(0);
      return;
    }

    let rafId: number | null = null;
    const update = () => {
      rafId = null;
      setScrollY(Math.min(maxPx, Math.max(0, window.scrollY || 0)));
    };

    const onScroll = () => {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [maxPx, reduced]);

  return scrollY;
}
