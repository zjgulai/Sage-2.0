"use client";

import * as React from "react";

declare global {
  interface Window {
    __SAGE_MOTION_VIS__?: Record<string, boolean>;
  }
}

const REVEAL_SELECTORS = [
  ".deploy-spec-card, .deploy-cta-card",
  ".team-stage-card",
];

const SPOT_SELECTOR = [
  ".sm-spot",
  ".sm-spot-dark",
  ".eco-node-hub",
  ".eco-node-card",
  ".eco-pedestal-dark",
  ".team-stage-card",
  ".team-expert-card",
  ".decision-card-optimal",
  ".decision-card-blindspot",
  ".deploy-spec-card",
  ".deploy-cta-card",
  ".trust-lock-pod",
  ".contact-path-card",
  ".contact-form-pod",
].join(",");

const OFFSCREEN_IDS = ["ecosystem"];

function formatCountNumber(val: number, decimals: number, useComma: boolean): string {
  const fixed = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
  if (!useComma) return fixed;
  const parts = fixed.split(".");
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return parts.join(".");
}

export function MotionRuntime() {
  React.useEffect(() => {
    const cleanups: Array<() => void> = [];
    const reducedMotion = Boolean(
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    );
    const finePointer = Boolean(
      window.matchMedia &&
        window.matchMedia("(hover: hover) and (pointer: fine)").matches,
    );

    const visMap = (window.__SAGE_MOTION_VIS__ = window.__SAGE_MOTION_VIS__ || {});

    // 1. Offscreen pause manager (60fps GPU hygiene)
    const initOffscreenManager = () => {
      const targets = OFFSCREEN_IDS.map((id) => document.getElementById(id)).filter(
        (el): el is HTMLElement => Boolean(el),
      );
      if (!targets.length || !("IntersectionObserver" in window)) return;

      const io = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const visible = entry.isIntersecting;
            const el = entry.target as HTMLElement;
            el.classList.toggle("sm-offscreen", !visible);
            if (el.id) visMap[el.id] = visible;
          }
        },
        { threshold: 0.01, rootMargin: "0px" },
      );

      for (const el of targets) {
        const rect = el.getBoundingClientRect();
        const initialVis = rect.bottom > 0 && rect.top < window.innerHeight - 1;
        el.classList.toggle("sm-offscreen", !initialVis);
        if (el.id) visMap[el.id] = initialVis;
        io.observe(el);
      }

      cleanups.push(() => {
        io.disconnect();
        for (const el of targets) {
          el.classList.remove("sm-offscreen");
        }
      });
    };

    // 2. Viewport staggered reveals (anti-blank safe)
    const initReveals = () => {
      if (reducedMotion) return;

      document.documentElement.classList.add("sm-ready");

      const thresholdY = window.innerHeight * 0.92;
      const revealEls: HTMLElement[] = [];

      for (const sel of REVEAL_SELECTORS) {
        const list = document.querySelectorAll<HTMLElement>(sel);
        let idxInGroup = 0;
        list.forEach((el) => {
          if (el.closest("#hero")) return;
          if (el.classList.contains("sm-reveal")) return;
          const rect = el.getBoundingClientRect();
          if (rect.width === 0 && rect.height === 0) return;
          if (rect.top <= thresholdY) return;
          el.classList.add("sm-reveal");
          const delay = Math.min(idxInGroup, 5) * 45;
          el.style.setProperty("--sm-delay", `${delay}ms`);
          idxInGroup += 1;
          revealEls.push(el);
        });
      }

      const markVisible = (el: Element) => {
        if (!el.classList.contains("is-in")) {
          el.classList.add("is-in");
        }
      };

      const sweepPassed = () => {
        const vh = window.innerHeight;
        for (const el of revealEls) {
          if (el.classList.contains("is-in")) continue;
          const r = el.getBoundingClientRect();
          if (r.top <= vh + 40) {
            markVisible(el);
          }
        }
      };

      let io: IntersectionObserver | null = null;
      if ("IntersectionObserver" in window && revealEls.length) {
        io = new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (entry.isIntersecting) {
                markVisible(entry.target);
                io?.unobserve(entry.target);
              }
            }
          },
          { threshold: 0.03, rootMargin: "0px 0px 60px 0px" },
        );
        for (const el of revealEls) {
          io.observe(el);
        }
      } else {
        for (const el of revealEls) {
          markVisible(el);
        }
      }

      let scrollRaf = 0;
      const onScroll = () => {
        if (scrollRaf) return;
        scrollRaf = window.requestAnimationFrame(() => {
          scrollRaf = 0;
          sweepPassed();
        });
      };

      window.addEventListener("scroll", onScroll, { passive: true });
      const timer1 = window.setTimeout(sweepPassed, 120);
      const timer2 = window.setTimeout(sweepPassed, 900);

      cleanups.push(() => {
        io?.disconnect();
        window.removeEventListener("scroll", onScroll);
        if (scrollRaf) window.cancelAnimationFrame(scrollRaf);
        window.clearTimeout(timer1);
        window.clearTimeout(timer2);
        for (const el of revealEls) {
          markVisible(el);
        }
      });
    };

    // 3. Delegated 1px spotlight border tracking (rAF-throttled)
    const initSpotlight = () => {
      if (!finePointer || reducedMotion) return;
      let lastX = 0;
      let lastY = 0;
      let activeTarget: HTMLElement | null = null;
      let raf = 0;

      const flush = () => {
        raf = 0;
        if (!activeTarget) return;
        const rect = activeTarget.getBoundingClientRect();
        activeTarget.style.setProperty("--sm-mx", `${(lastX - rect.left).toFixed(1)}px`);
        activeTarget.style.setProperty("--sm-my", `${(lastY - rect.top).toFixed(1)}px`);
      };

      const onPointerMove = (e: PointerEvent) => {
        const target = e.target as Element | null;
        const el =
          target && typeof target.closest === "function"
            ? (target.closest(SPOT_SELECTOR) as HTMLElement | null)
            : null;
        if (!el) {
          activeTarget = null;
          return;
        }
        activeTarget = el;
        lastX = e.clientX;
        lastY = e.clientY;
        if (!raf) raf = window.requestAnimationFrame(flush);
      };

      document.addEventListener("pointermove", onPointerMove, { passive: true });

      cleanups.push(() => {
        document.removeEventListener("pointermove", onPointerMove);
        if (raf) window.cancelAnimationFrame(raf);
      });
    };

    // 4. Viewport count-up metrics
    const initCountUps = () => {
      const nodes = document.querySelectorAll<HTMLElement>("[data-sm-count]");
      if (!nodes.length) return;

      const activeRafs = new Set<number>();

      const run = (el: HTMLElement) => {
        if (el.dataset.smCounted === "true") return;
        el.dataset.smCounted = "true";

        const raw = el.getAttribute("data-sm-count") || "";
        const target = Number(raw.replace(/,/g, ""));
        if (!Number.isFinite(target)) return;
        const decimals = (raw.split(".")[1] || "").length;
        const useComma = (el.textContent || "").includes(",") || target >= 1000;
        const finalStr = formatCountNumber(target, decimals, useComma);
        el.setAttribute("aria-label", finalStr);

        if (reducedMotion) {
          el.textContent = finalStr;
          return;
        }

        const start = target * 0.72;
        const dur = 620;
        const t0 = performance.now();

        const tick = (now: number) => {
          const p = Math.min(1, (now - t0) / dur);
          const eased = 1 - Math.pow(1 - p, 3);
          const cur = start + (target - start) * eased;
          el.textContent = formatCountNumber(cur, decimals, useComma);
          if (p < 1) {
            const id = window.requestAnimationFrame((nextNow) => {
              activeRafs.delete(id);
              tick(nextNow);
            });
            activeRafs.add(id);
          } else {
            el.textContent = finalStr;
          }
        };

        const id = window.requestAnimationFrame((now) => {
          activeRafs.delete(id);
          tick(now);
        });
        activeRafs.add(id);
      };

      let io: IntersectionObserver | null = null;
      if ("IntersectionObserver" in window) {
        io = new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (entry.isIntersecting) {
                run(entry.target as HTMLElement);
                io?.unobserve(entry.target);
              }
            }
          },
          { threshold: 0.2 },
        );
        nodes.forEach((n) => io?.observe(n));
      } else {
        nodes.forEach(run);
      }

      cleanups.push(() => {
        io?.disconnect();
        activeRafs.forEach((id) => window.cancelAnimationFrame(id));
        activeRafs.clear();
      });
    };

    initOffscreenManager();
    initReveals();
    initSpotlight();
    initCountUps();

    return () => {
      for (const cleanup of cleanups) {
        cleanup();
      }
    };
  }, []);

  return null;
}
