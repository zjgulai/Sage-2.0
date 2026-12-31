"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface SpotlightCardProps {
  children: React.ReactNode;
  tone?: "dark" | "light";
  className?: string;
}

/**
 * Restrained react-bits SpotlightCard:
 * Renders a subtle cold-silver pointer-following rim/surface sheen strictly on core product stages.
 * Automatically disabled on touch devices and under prefers-reduced-motion.
 */
export function SpotlightCard({
  children,
  tone = "light",
  className,
}: SpotlightCardProps) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const [coords, setCoords] = React.useState({ x: 50, y: 50, active: false });
  const [enabled, setEnabled] = React.useState(false);

  React.useEffect(() => {
    const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    const update = () => setEnabled(finePointer.matches && !reducedMotion.matches);
    update();

    finePointer.addEventListener("change", update);
    reducedMotion.addEventListener("change", update);
    return () => {
      finePointer.removeEventListener("change", update);
      reducedMotion.removeEventListener("change", update);
    };
  }, []);

  const handleMouseMove = (event: React.MouseEvent<HTMLDivElement>) => {
    if (!enabled || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / Math.max(1, rect.width)) * 100;
    const y = ((event.clientY - rect.top) / Math.max(1, rect.height)) * 100;
    setCoords({ x, y, active: true });
  };

  const handleMouseLeave = () => {
    if (!enabled) return;
    setCoords((prev) => ({ ...prev, active: false }));
  };

  const spotlightColor =
    tone === "dark"
      ? "var(--spotlight-silver-dark)"
      : "var(--spotlight-silver-light)";

  return (
    <div
      ref={containerRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={cn("relative overflow-hidden", className)}
    >
      {enabled ? (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-10 transition-opacity duration-300 ease-out"
          style={{
            opacity: coords.active ? 1 : 0,
            background: `radial-gradient(520px circle at ${coords.x.toFixed(1)}% ${coords.y.toFixed(1)}%, ${spotlightColor}, transparent 62%)`,
          }}
        />
      ) : null}
      <div className="relative z-0">{children}</div>
    </div>
  );
}
