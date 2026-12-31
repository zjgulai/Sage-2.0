"use client";

import * as React from "react";
import { useMotionValue, useSpring, useReducedMotion } from "motion/react";

interface SlidingNumberProps {
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  className?: string;
}

function formatNumber(n: number, decimals: number): string {
  if (decimals > 0) {
    return n.toFixed(decimals);
  }
  return Math.round(n).toLocaleString("zh-CN");
}

export function SlidingNumber({
  value,
  decimals = 0,
  prefix = "",
  suffix = "",
  className,
}: SlidingNumberProps) {
  const prefersReducedMotion = useReducedMotion();
  const motionValue = useMotionValue(value);
  const springValue = useSpring(motionValue, {
    stiffness: 240,
    damping: 28,
    mass: 0.7,
  });
  const [display, setDisplay] = React.useState(() => formatNumber(value, decimals));

  React.useEffect(() => {
    if (prefersReducedMotion) {
      setDisplay(formatNumber(value, decimals));
      return;
    }
    motionValue.set(value);
  }, [value, decimals, prefersReducedMotion, motionValue]);

  React.useEffect(() => {
    if (prefersReducedMotion) return;
    const unsubscribe = springValue.on("change", (latest) => {
      setDisplay(formatNumber(latest, decimals));
    });
    return () => unsubscribe();
  }, [springValue, decimals, prefersReducedMotion]);

  const finalFormatted = formatNumber(value, decimals);

  return (
    <span
      className={className}
      aria-label={`${prefix}${finalFormatted}${suffix}`}
    >
      {prefix}
      {display}
      {suffix}
    </span>
  );
}
