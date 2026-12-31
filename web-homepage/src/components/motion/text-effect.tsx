"use client";

import * as React from "react";
import { motion } from "motion/react";

interface TextEffectProps {
  children: React.ReactNode;
  className?: string;
  id?: string;
}

/**
 * Keeps opacity: 1 at rest (zero invisible paint flash) while delivering crisp entrance glide.
 * MotionConfig reducedMotion="user" in RootLayout handles OS reduced-motion without SSR hydration drift.
 */
export function TextEffect({ children, className, id }: TextEffectProps) {
  return (
    <motion.h1
      id={id}
      className={className}
      initial={{ opacity: 1, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: 0.34,
        ease: [0.16, 1, 0.3, 1],
      }}
    >
      {children}
    </motion.h1>
  );
}
