"use client";

import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import { motion, useReducedMotion } from "motion/react";
import { cn } from "@/lib/utils";

const Tabs = TabsPrimitive.Root;

type TabsVariant = "segmented" | "underline";

interface TabsListContextValue {
  indicatorId: string;
  activeKey?: string;
}

const TabsListContext = React.createContext<TabsListContextValue | null>(null);

interface TabsListProps
  extends React.ComponentPropsWithoutRef<typeof TabsPrimitive.List> {
  variant?: TabsVariant;
  mobileScroll?: boolean;
  desktopScroll?: boolean;
  activeKey?: string;
}

function getEdgeMask(canLeft: boolean, canRight: boolean): string | undefined {
  if (!canLeft && !canRight) return undefined;
  if (canLeft && canRight) {
    return "linear-gradient(to right, transparent 0, #000 24px, #000 calc(100% - 24px), transparent 100%)";
  }
  if (canRight) {
    return "linear-gradient(to right, #000 0, #000 calc(100% - 24px), transparent 100%)";
  }
  return "linear-gradient(to right, transparent 0, #000 24px, #000 100%)";
}

const TabsList = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.List>,
  TabsListProps
>(
  (
    {
      className,
      variant = "segmented",
      mobileScroll = false,
      desktopScroll = false,
      activeKey,
      style,
      ...props
    },
    forwardedRef,
  ) => {
    const innerRef = React.useRef<HTMLDivElement | null>(null);
    const [fadeEdges, setFadeEdges] = React.useState<{ left: boolean; right: boolean }>({
      left: false,
      right: false,
    });

    const assignRef = React.useCallback(
      (node: HTMLDivElement | null) => {
        innerRef.current = node;
        if (typeof forwardedRef === "function") {
          forwardedRef(node);
        } else if (forwardedRef) {
          forwardedRef.current = node;
        }
      },
      [forwardedRef],
    );

    const updateFade = React.useCallback(() => {
      const el = innerRef.current;
      if (!el) return;
      const overflowing = el.scrollWidth > el.clientWidth + 2;
      if (!overflowing) {
        setFadeEdges((prev) =>
          prev.left || prev.right ? { left: false, right: false } : prev,
        );
        return;
      }
      const left = el.scrollLeft > 2;
      const right = el.scrollWidth - el.clientWidth - el.scrollLeft > 2;
      setFadeEdges((prev) =>
        prev.left === left && prev.right === right ? prev : { left, right },
      );
    }, []);

    React.useEffect(() => {
      if (!mobileScroll && !desktopScroll) return;
      const el = innerRef.current;
      if (!el) return;

      updateFade();
      const onScroll = () => updateFade();
      el.addEventListener("scroll", onScroll, { passive: true });
      const ro = new ResizeObserver(updateFade);
      ro.observe(el);

      return () => {
        el.removeEventListener("scroll", onScroll);
        ro.disconnect();
      };
    }, [mobileScroll, desktopScroll, updateFade]);

    React.useEffect(() => {
      if (!mobileScroll && !desktopScroll) return;
      const el = innerRef.current;
      if (!el) return;

      if (el.scrollWidth <= el.clientWidth + 2) {
        updateFade();
        return;
      }

      const activeEl = el.querySelector<HTMLElement>('[data-state="active"]');
      if (!activeEl) return;

      // Scroll horizontally into view only when visible or focused so offscreen timers never jump page
      const rect = el.getBoundingClientRect();
      const isVisibleOrFocused =
        (rect.bottom > 0 && rect.top < window.innerHeight) ||
        el.contains(document.activeElement);

      if (isVisibleOrFocused) {
        const reduced =
          typeof window !== "undefined" &&
          window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        activeEl.scrollIntoView({
          inline: "nearest",
          block: "nearest",
          behavior: reduced ? "auto" : "smooth",
        });
      }

      const timer = window.setTimeout(updateFade, 220);
      return () => window.clearTimeout(timer);
    }, [activeKey, mobileScroll, desktopScroll, updateFade]);

    const handleFocusCapture = React.useCallback(
      (e: React.FocusEvent<HTMLDivElement>) => {
        if (!mobileScroll && !desktopScroll) return;
        const el = innerRef.current;
        const target = e.target as HTMLElement | null;
        if (!el || !target || target === el) return;
        if (el.scrollWidth <= el.clientWidth + 2) return;
        target.scrollIntoView({
          inline: "nearest",
          block: "nearest",
          behavior: "auto",
        });
        updateFade();
      },
      [mobileScroll, desktopScroll, updateFade],
    );

    const baseClasses =
      variant === "segmented"
        ? "inline-flex items-center gap-0.5 rounded-lg border border-border/80 bg-surface-elevated p-1"
        : "inline-flex items-center gap-4 border-b border-border";

    const scrollClasses = desktopScroll
      ? "flex-nowrap overflow-x-auto no-scrollbar max-w-full"
      : mobileScroll
        ? "flex-nowrap overflow-x-auto no-scrollbar max-w-full sm:flex-wrap sm:overflow-visible"
        : "flex-wrap";

    const edgeMask =
      mobileScroll || desktopScroll
        ? getEdgeMask(fadeEdges.left, fadeEdges.right)
        : undefined;

    const mergedStyle: React.CSSProperties | undefined =
      mobileScroll || desktopScroll
        ? {
            scrollPaddingInline: "28px",
            ...(edgeMask
              ? { maskImage: edgeMask, WebkitMaskImage: edgeMask }
              : {}),
            ...style,
          }
        : style;

    const indicatorId = React.useId();
    const listCtxValue = React.useMemo(
      () => ({ indicatorId, activeKey }),
      [indicatorId, activeKey],
    );

    return (
      <TabsListContext.Provider value={listCtxValue}>
        <TabsPrimitive.List
          ref={assignRef}
          onFocusCapture={handleFocusCapture}
          style={mergedStyle}
          className={cn(baseClasses, scrollClasses, className)}
          {...props}
        />
      </TabsListContext.Provider>
    );
  },
);
TabsList.displayName = TabsPrimitive.List.displayName;

interface TabsTriggerProps
  extends React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger> {
  variant?: TabsVariant;
}

const TabsTrigger = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Trigger>,
  TabsTriggerProps
>(({ className, variant = "segmented", children, value, ...props }, ref) => {
  const listCtx = React.useContext(TabsListContext);
  const prefersReducedMotion = useReducedMotion();
  const isSlidingActive =
    variant === "segmented" &&
    Boolean(listCtx?.activeKey) &&
    listCtx?.activeKey === value;

  return (
    <TabsPrimitive.Trigger
      ref={ref}
      value={value}
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center whitespace-nowrap font-medium transition-colors duration-150 ease-out disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
        variant === "segmented"
          ? cn(
              "h-8 min-h-8 rounded-md px-3 text-caption text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/30 focus-visible:ring-offset-0 data-[state=active]:font-semibold data-[state=active]:text-primary",
              !listCtx?.activeKey &&
                "data-[state=active]:border data-[state=active]:border-border/80 data-[state=active]:bg-background",
            )
          : "min-h-11 gap-1.5 rounded-sm px-1.5 py-2.5 text-sm text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary after:pointer-events-none after:absolute after:inset-x-0 after:bottom-0 after:h-[2px] after:bg-primary after:opacity-0 after:transition-opacity data-[state=active]:font-semibold data-[state=active]:text-foreground data-[state=active]:after:opacity-100",
        className,
      )}
      {...props}
    >
      {isSlidingActive ? (
        <motion.span
          layoutId={`tabs-pill-${listCtx!.indicatorId}`}
          aria-hidden="true"
          transition={
            prefersReducedMotion
              ? { duration: 0 }
              : { duration: 0.28, ease: [0.22, 1, 0.36, 1] }
          }
          className="pointer-events-none absolute inset-0 rounded-[inherit] border border-border/80 bg-background shadow-[0_1px_3px_oklch(0.18_0.025_254/0.09),inset_0_1px_0_oklch(1_0_0/0.96)]"
        />
      ) : null}
      {variant === "segmented" ? (
        <span className="relative z-10 inline-flex items-center justify-center gap-[inherit]">
          {children}
        </span>
      ) : (
        children
      )}
    </TabsPrimitive.Trigger>
  );
});
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName;

const TabsContent = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      "mt-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
      className,
    )}
    {...props}
  />
));
TabsContent.displayName = TabsPrimitive.Content.displayName;

export { Tabs, TabsList, TabsTrigger, TabsContent };
