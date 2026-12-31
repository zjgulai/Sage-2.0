"use client";

import * as React from "react";
import { motion } from "motion/react";

interface InViewProps {
  children: React.ReactNode;
  className?: string;
  delay?: number;
}

/**
 * Scroll reveal that preserves opacity: 1 from initial render so all headings and copy
 * remain readable and accessible in the DOM even before scrolling.
 */
export function InView({ children, className, delay = 0 }: InViewProps) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 1, y: 10 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: "some" }}
      transition={{
        duration: 0.3,
        delay,
        ease: [0.16, 1, 0.3, 1],
      }}
    >
      {children}
    </motion.div>
  );
}
