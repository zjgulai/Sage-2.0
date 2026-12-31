import * as React from "react";
import { cn } from "@/lib/utils";

const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement> & { surface?: "light" | "glass" }
>(({ className, type, surface = "light", ...props }, ref) => {
  return (
    <input
      type={type}
      className={cn(
        surface === "glass"
          ? "surface-glass-field flex h-11 w-full rounded-md border backdrop-blur-sm px-3.5 py-2.5 text-sm text-hero-fg placeholder:text-hero-silver/80 transition-[border-color,background-color,box-shadow] duration-150 focus:border-ai-cyan-glow focus:bg-hero-surface/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-cyan-glow aria-[invalid=true]:border-signal-risk-bright disabled:cursor-not-allowed disabled:opacity-50"
          : "flex h-11 w-full rounded-md border border-border-strong bg-background px-3.5 py-2.5 text-sm text-foreground placeholder:text-muted-foreground transition-[border-color,box-shadow] duration-150 focus-visible:border-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary aria-[invalid=true]:border-error disabled:cursor-not-allowed disabled:opacity-50",
        className,
      )}
      ref={ref}
      {...props}
    />
  );
});
Input.displayName = "Input";

export { Input };
