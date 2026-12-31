import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-[background-color,border-color,color,box-shadow,transform] duration-150 ease-[cubic-bezier(0.2,0,0,1)] focus-visible:outline-2 focus-visible:outline-offset-3 focus-visible:outline-[var(--focus-ring)] disabled:pointer-events-none disabled:opacity-50 active:translate-y-px cursor-pointer",
  {
    variants: {
      variant: {
        primary:
          "bg-primary text-primary-foreground border border-[var(--glass-ocean-rim)] shadow-[inset_0_1px_0_oklch(1_0_0/0.24),var(--shadow-button)] hover:bg-primary-hover active:bg-primary-active active:shadow-[inset_0_1px_2px_oklch(0.1_0.02_255/0.35)]",
        secondary:
          "bg-background text-foreground border border-border-strong shadow-[inset_0_1px_0_oklch(1_0_0/0.85)] hover:bg-primary-soft hover:border-primary hover:text-primary active:shadow-[inset_0_1px_2px_oklch(0.18_0.02_255/0.08)]",
        heroSecondary:
          "bg-background text-foreground border border-border-strong shadow-[inset_0_1px_0_oklch(1_0_0/0.92)] hover:bg-primary-soft hover:border-primary hover:text-primary active:shadow-[inset_0_1px_2px_oklch(0.18_0.02_255/0.12)]",
        ghost:
          "bg-transparent text-foreground border border-transparent hover:bg-surface-subtle hover:text-primary",
      },
      size: {
        default: "min-h-12 px-5 py-3",
        hero: "min-h-12 px-5 py-3 text-base font-semibold sm:px-6 lg:min-h-[54px] lg:px-7 lg:py-3.5",
        nav: "min-h-11 h-11 px-4 py-2.5",
        sm: "min-h-11 px-4 py-2",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  },
);
Button.displayName = "Button";

export { Button, buttonVariants };
