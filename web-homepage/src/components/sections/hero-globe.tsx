"use client";

import * as React from "react";
import {
  BUSINESS_SCENARIOS,
  EXPERT_DIRECTORY,
  GLOBE_ORBIT_ROLES,
} from "@/data/sage-data";
import { GLOBE_ORBIT_ROLES_EN } from "@/data/sage-data-en";
import { useLang } from "@/lib/i18n";

const FOCUS_AVATAR_BY_LABEL: Record<string, string> = (() => {
  const map: Record<string, string> = {};
  for (const s of BUSINESS_SCENARIOS) {
    for (const f of s.focusAreas) {
      const avatar = EXPERT_DIRECTORY[f.lead]?.avatar ?? "/assets/people/AGT-001.webp";
      const key =
        f.platform === "通用"
          ? f.title
          : `${f.platform === "TikTok Shop" ? "TikTok" : f.platform} · ${f.title}`;
      map[key] = avatar;
      map[f.title] = avatar;
    }
  }
  return map;
})();

const GLOBE_ANCHOR_ZONES = [
  { id: "nw-high", x: 24, y: 17 },
  { id: "n-crown", x: 48, y: 13 },
  { id: "ne-high", x: 74, y: 19 },
  { id: "w-upper", x: 17, y: 34 },
  { id: "mid-eu", x: 62, y: 33 },
  { id: "e-upper", x: 81, y: 36 },
  { id: "w-equator", x: 18, y: 54 },
  { id: "mid-atl", x: 37, y: 44 },
  { id: "e-equator", x: 79, y: 57 },
  { id: "sw-low", x: 25, y: 74 },
  { id: "s-mid", x: 53, y: 83 },
  { id: "se-low", x: 73, y: 76 },
] as const;

const COOLDOWN_MAX = 4;
const DRIFT_COS = Math.cos((-12 * Math.PI) / 180);
const DRIFT_SIN = Math.sin((-12 * Math.PI) / 180);
const MIN_POLAR_SEP_RAD = (72 * Math.PI) / 180;
const POST_CLAMP_MIN_POLAR_RAD = 1.15;
const DRIFT_WEST_PX = 5;
const DRIFT_EAST_PX = 6;
const DWELL_DRIFT_MS = 9000;

type PillState = {
  slot: number;
  el: HTMLDivElement;
  innerEl: HTMLDivElement;
  roleEl: HTMLSpanElement;
  avatarEl: HTMLImageElement;
  roleIdx: number;
  roleText: string;
  zoneId: string;
  x: number;
  y: number;
  width: number;
  height: number;
  spawnedAt: number;
  hovered: boolean;
  transitioning: boolean;
  initialized: boolean;
};

type BoxPx = {
  left: number;
  right: number;
  top: number;
  bottom: number;
  xPct: number;
  yPct: number;
};

function circularAngleDiff(a: number, b: number): number {
  let diff = Math.abs(a - b);
  if (diff > Math.PI) diff = 2 * Math.PI - diff;
  return diff;
}

function shuffled<T>(items: readonly T[]): T[] {
  const arr = [...items];
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const tmp = arr[i];
    arr[i] = arr[j];
    arr[j] = tmp;
  }
  return arr;
}

export function HeroGlobe() {
  const { lang } = useLang();
  const langRef = React.useRef(lang);
  langRef.current = lang;
  const syncLangLabelsRef = React.useRef<(() => void) | null>(null);
  const stageRef = React.useRef<HTMLDivElement>(null);
  const orbitRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    syncLangLabelsRef.current?.();
  }, [lang]);

  React.useEffect(() => {
    const stage = stageRef.current;
    const orbitContainer = orbitRef.current;
    if (!stage || !orbitContainer) return;
    const stageEl = stage;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let globeTime = 3;
    let rafId = 0;
    let globeInView = true;
    let lastNow = 0;
    let lastDraw = 0;
    let lastTextureTime = -1;
    let lastWidth = 0;
    let ready = false;
    let disposed = false;
    let roleCursor = 0;
    const cooldownQueue: string[] = [];
    const activeTimeouts = new Set<number>();
    const activeRafs = new Set<number>();

    const trackTimeout = (fn: () => void, ms: number) => {
      const id = window.setTimeout(() => {
        activeTimeouts.delete(id);
        if (!disposed) fn();
      }, ms);
      activeTimeouts.add(id);
      return id;
    };

    const trackRaf = (fn: FrameRequestCallback) => {
      const id = window.requestAnimationFrame((ts) => {
        activeRafs.delete(id);
        if (!disposed) fn(ts);
      });
      activeRafs.add(id);
      return id;
    };

    const formatRole = (canonicalRole: string) =>
      langRef.current === "en" ? (GLOBE_ORBIT_ROLES_EN[canonicalRole] ?? canonicalRole) : canonicalRole;

    const getCanvasLabel = () =>
      langRef.current === "en"
        ? "Rotating globe showing global cross-border brand collaboration"
        : "持续转动的地球，展示全球出海品牌经营协同";

    const mountCanvas = () => {
      const prev = stage.querySelector("canvas[role='img']");
      if (prev) prev.remove();
      const canvas = document.createElement("canvas");
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", getCanvasLabel());
      canvas.className = "hero-globe-canvas relative z-[2] block h-full w-full";
      const optics = stage.querySelector(".hero-globe-optics");
      if (optics) {
        stage.insertBefore(canvas, optics);
      } else {
        stage.insertBefore(canvas, stage.firstChild);
      }
      return canvas;
    };

    const applyInnerDrift = (pill: PillState, nowMs: number) => {
      const distPct = Math.hypot(pill.x - 50, pill.y - 50);
      const depthScale = distPct > 38 ? 0.96 : 1;
      if (reducedMotion.matches) {
        pill.innerEl.style.transform = depthScale < 1 ? "scale(0.96)" : "none";
        return;
      }
      const progress = Math.max(0, Math.min(1, (nowMs - pill.spawnedAt) / DWELL_DRIFT_MS));
      const offset = -DRIFT_WEST_PX + (DRIFT_WEST_PX + DRIFT_EAST_PX) * progress;
      const dx = offset * DRIFT_COS;
      const dy = offset * DRIFT_SIN;
      pill.innerEl.style.transform = `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0) scale(${depthScale})`;
    };

    const clampPoint = (
      rawXPct: number,
      rawYPct: number,
      pillW: number,
      pillH: number,
    ): BoxPx => {
      const stageRect = stage.getBoundingClientRect();
      const stageW = stage.clientWidth || stageRect.width || 520;
      const stageH = stage.clientHeight || stageRect.height || 520;

      let cx = (rawXPct / 100) * stageW;
      let cy = (rawYPct / 100) * stageH;

      if (window.innerWidth <= 768) {
        const minBand = 0.22 * stageW;
        const maxBand = 0.78 * stageW;
        const minVp = 12 - stageRect.left + pillW / 2 + DRIFT_WEST_PX;
        const maxVp =
          window.innerWidth - 12 - stageRect.left - pillW / 2 - DRIFT_EAST_PX;
        const minCx = Math.max(minBand, minVp);
        const maxCx = Math.min(maxBand, maxVp);
        if (minCx <= maxCx) {
          cx = Math.max(minCx, Math.min(maxCx, cx));
        } else {
          const fallbackMin = Math.min(minVp, maxVp);
          const fallbackMax = Math.max(minVp, maxVp);
          cx = Math.max(fallbackMin, Math.min(fallbackMax, stageW * 0.5));
        }
      } else {
        let minCx = -16 + pillW / 2 + DRIFT_WEST_PX;
        if (window.innerWidth > 900) {
          const fgCol = stage
            .closest("#hero")
            ?.querySelector<HTMLElement>(".hero-foreground-col");
          if (fgCol) {
            const fgRight = fgCol.getBoundingClientRect().right;
            const fgMinCx = fgRight + 36 - stageRect.left + pillW / 2 + DRIFT_WEST_PX;
            if (fgMinCx > minCx) minCx = fgMinCx;
          }
        }
        const maxCx = stageW - pillW / 2 - DRIFT_EAST_PX;
        if (minCx <= maxCx) {
          cx = Math.max(minCx, Math.min(maxCx, cx));
        } else {
          cx = maxCx;
        }
      }

      const minCy = pillH / 2 + 4;
      const maxCy = Math.max(minCy, stageH - pillH / 2 - 4);
      cy = Math.max(minCy, Math.min(maxCy, cy));

      return {
        left: cx - pillW / 2,
        right: cx + pillW / 2,
        top: cy - pillH / 2,
        bottom: cy + pillH / 2,
        xPct: (cx / stageW) * 100,
        yPct: (cy / stageH) * 100,
      };
    };

    const pillBox = (pill: PillState): BoxPx => {
      const stageRect = stage.getBoundingClientRect();
      const stageW = stage.clientWidth || stageRect.width || 520;
      const stageH = stage.clientHeight || stageRect.height || 520;
      const cx = (pill.x / 100) * stageW;
      const cy = (pill.y / 100) * stageH;
      return {
        left: cx - pill.width / 2,
        right: cx + pill.width / 2,
        top: cy - pill.height / 2,
        bottom: cy + pill.height / 2,
        xPct: pill.x,
        yPct: pill.y,
      };
    };

    const isNonOverlapping = (
      box: BoxPx,
      others: PillState[],
      driftMargin: number,
    ): boolean => {
      for (const other of others) {
        const ob = pillBox(other);
        const hGap = Math.max(box.left - ob.right, ob.left - box.right);
        const vGap = Math.max(box.top - ob.bottom, ob.top - box.bottom);
        if (hGap < 28 + driftMargin && vGap < 22 + driftMargin) {
          return false;
        }
      }
      return true;
    };

    const minPolarSeparation = (xPct: number, yPct: number, others: PillState[]): number => {
      if (!others.length) return Math.PI;
      const angle = Math.atan2(yPct - 50, xPct - 50);
      let minDiff = Math.PI;
      for (const other of others) {
        const otherAngle = Math.atan2(other.y - 50, other.x - 50);
        const diff = circularAngleDiff(angle, otherAngle);
        if (diff < minDiff) minDiff = diff;
      }
      return minDiff;
    };

    const solveNextPlacement = (
      slotIdx: number,
      pillW: number,
      pillH: number,
      allowCooldownRelax = false,
    ): { zoneId: string; xPct: number; yPct: number } => {
      const others = pillStates.filter((p) => p.slot !== slotIdx && p.initialized);
      const activeZones = new Set(
        pillStates.filter((p) => p.initialized).map((p) => p.zoneId),
      );
      const cooldownSet = new Set(cooldownQueue);

      const candidates = GLOBE_ANCHOR_ZONES.filter((z) => {
        if (activeZones.has(z.id)) return false;
        if (!allowCooldownRelax && cooldownSet.has(z.id)) return false;
        return true;
      });

      const preferred = shuffled(
        candidates.filter((z) => minPolarSeparation(z.x, z.y, others) >= MIN_POLAR_SEP_RAD),
      );
      const fallback = candidates
        .filter((z) => minPolarSeparation(z.x, z.y, others) < MIN_POLAR_SEP_RAD)
        .sort(
          (a, b) =>
            minPolarSeparation(b.x, b.y, others) - minPolarSeparation(a.x, a.y, others),
        );

      const tryList = (
        list: Array<(typeof GLOBE_ANCHOR_ZONES)[number]>,
        driftMargin: number,
        minPostPolar: number,
      ) => {
        for (const zone of list) {
          const offsets: Array<[number, number]> = [
            [(Math.random() * 2 - 1) * 2.2, (Math.random() * 2 - 1) * 2.2],
            [(Math.random() * 2 - 1) * 2.2, (Math.random() * 2 - 1) * 2.2],
            [(Math.random() * 2 - 1) * 2.2, (Math.random() * 2 - 1) * 2.2],
            [0, 0],
          ];
          for (const [jx, jy] of offsets) {
            const box = clampPoint(zone.x + jx, zone.y + jy, pillW, pillH);
            if (!isNonOverlapping(box, others, driftMargin)) continue;
            if (
              minPostPolar > 0 &&
              minPolarSeparation(box.xPct, box.yPct, others) < minPostPolar
            ) {
              continue;
            }
            return { zoneId: zone.id, xPct: box.xPct, yPct: box.yPct };
          }
        }
        return null;
      };

      const pass1 = tryList(preferred, 6, POST_CLAMP_MIN_POLAR_RAD);
      if (pass1) return pass1;

      const pass2 = tryList(preferred, 0, 0);
      if (pass2) return pass2;

      const pass3 = tryList(fallback, 6, 0);
      if (pass3) return pass3;

      const pass4 = tryList(fallback, 0, 0);
      if (pass4) return pass4;

      if (!allowCooldownRelax) {
        return solveNextPlacement(slotIdx, pillW, pillH, true);
      }

      const bestZone =
        candidates[0] ??
        GLOBE_ANCHOR_ZONES.reduce((best, z) =>
          minPolarSeparation(z.x, z.y, others) > minPolarSeparation(best.x, best.y, others)
            ? z
            : best,
        );
      const box = clampPoint(bestZone.x, bestZone.y, pillW, pillH);
      return { zoneId: bestZone.id, xPct: box.xPct, yPct: box.yPct };
    };

    const pickNextRoleIdx = (excludeSlot: number): number => {
      const len = GLOBE_ORBIT_ROLES.length;
      const inUse = new Set(
        pillStates
          .filter((p) => p.slot !== excludeSlot && p.initialized)
          .map((p) => p.roleText),
      );
      for (let i = 0; i < len; i++) {
        const idx = (roleCursor + i) % len;
        if (!inUse.has(GLOBE_ORBIT_ROLES[idx])) {
          roleCursor = (idx + 1) % len;
          return idx;
        }
      }
      const fallbackIdx = roleCursor % len;
      roleCursor = (fallbackIdx + 1) % len;
      return fallbackIdx;
    };

    orbitContainer.replaceChildren();
    const initNow = performance.now();
    const pillStates: PillState[] = [0, 1, 2].map((slot) => {
      const initIdx = (slot * 3) % GLOBE_ORBIT_ROLES.length;
      const initRole = GLOBE_ORBIT_ROLES[initIdx];
      const initAvatar = FOCUS_AVATAR_BY_LABEL[initRole] ?? "/assets/people/AGT-024.webp";

      const outer = document.createElement("div");
      outer.className = "globe-callout-pill is-active";

      const inner = document.createElement("div");
      inner.className = "orbit-goal glass-top-rim";

      const avatarFrame = document.createElement("span");
      avatarFrame.className = "hero-avatar-frame";

      const avatarImg = document.createElement("img");
      avatarImg.className = "orbit-avatar";
      avatarImg.alt = "";
      avatarImg.width = 24;
      avatarImg.height = 24;
      avatarImg.decoding = "async";
      avatarImg.src = initAvatar;
      avatarFrame.appendChild(avatarImg);

      const roleSpan = document.createElement("span");
      roleSpan.className = "orbit-role";
      roleSpan.textContent = formatRole(initRole);

      inner.append(avatarFrame, roleSpan);
      outer.appendChild(inner);
      orbitContainer.appendChild(outer);

      const state: PillState = {
        slot,
        el: outer,
        innerEl: inner,
        roleEl: roleSpan,
        avatarEl: avatarImg,
        roleIdx: initIdx,
        roleText: initRole,
        zoneId: "",
        x: 50,
        y: 50,
        width: 140,
        height: 38,
        spawnedAt: initNow - (2 - slot) * 3000,
        hovered: false,
        transitioning: false,
        initialized: false,
      };

      outer.addEventListener("mouseenter", () => {
        state.hovered = true;
      });
      outer.addEventListener("mouseleave", () => {
        state.hovered = false;
      });

      return state;
    });
    roleCursor = 9 % GLOBE_ORBIT_ROLES.length;

    const placeInitialPills = () => {
      for (const pill of pillStates) {
        pill.el.classList.add("is-swapping");
        const measuredW = pill.innerEl.offsetWidth || 140;
        const measuredH = pill.innerEl.offsetHeight || 38;
        pill.width = measuredW;
        pill.height = measuredH;
        const placement = solveNextPlacement(pill.slot, measuredW, measuredH);
        pill.zoneId = placement.zoneId;
        pill.x = placement.xPct;
        pill.y = placement.yPct;
        pill.initialized = true;
        pill.el.style.setProperty("--pill-x", `${pill.x.toFixed(2)}%`);
        pill.el.style.setProperty("--pill-y", `${pill.y.toFixed(2)}%`);
        applyInnerDrift(pill, performance.now());
      }
      void orbitContainer.offsetHeight;
      for (const pill of pillStates) {
        pill.el.classList.remove("is-swapping");
      }
    };

    const reclampActivePills = () => {
      const nowMs = performance.now();
      for (const pill of pillStates) {
        if (!pill.initialized || pill.transitioning) continue;
        const measuredW = pill.innerEl.offsetWidth || pill.width;
        const measuredH = pill.innerEl.offsetHeight || pill.height;
        pill.width = measuredW;
        pill.height = measuredH;
        const box = clampPoint(pill.x, pill.y, measuredW, measuredH);
        const others = pillStates.filter((p) => p.slot !== pill.slot && p.initialized);
        pill.el.classList.add("is-swapping");
        if (isNonOverlapping(box, others, 0)) {
          pill.x = box.xPct;
          pill.y = box.yPct;
        } else {
          const replacement = solveNextPlacement(pill.slot, measuredW, measuredH);
          pill.zoneId = replacement.zoneId;
          pill.x = replacement.xPct;
          pill.y = replacement.yPct;
        }
        pill.el.style.setProperty("--pill-x", `${pill.x.toFixed(2)}%`);
        pill.el.style.setProperty("--pill-y", `${pill.y.toFixed(2)}%`);
        applyInnerDrift(pill, nowMs);
      }
      void orbitContainer.offsetHeight;
      for (const pill of pillStates) {
        if (!pill.transitioning) {
          pill.el.classList.remove("is-swapping");
        }
      }
    };

    const rotateOnePill = () => {
      if (disposed || document.hidden || !globeInView) return;
      const eligible = pillStates
        .filter((p) => p.initialized && !p.hovered && !p.transitioning)
        .sort((a, b) => a.spawnedAt - b.spawnedAt);
      const pill = eligible[0];
      if (!pill) return;

      pill.transitioning = true;
      pill.el.classList.remove("is-active", "is-pre-enter", "is-swapping");
      pill.el.classList.add("is-exiting");

      trackTimeout(() => {
        if (pill.zoneId) {
          cooldownQueue.push(pill.zoneId);
          while (cooldownQueue.length > COOLDOWN_MAX) {
            cooldownQueue.shift();
          }
        }

        const nextIdx = pickNextRoleIdx(pill.slot);
        const nextRole = GLOBE_ORBIT_ROLES[nextIdx];
        const nextAvatar = FOCUS_AVATAR_BY_LABEL[nextRole] ?? "/assets/people/AGT-024.webp";

        pill.el.classList.add("is-swapping");
        pill.el.classList.remove("is-exiting");
        pill.el.classList.add("is-pre-enter");

        pill.roleIdx = nextIdx;
        pill.roleText = nextRole;
        pill.roleEl.textContent = formatRole(nextRole);
        pill.avatarEl.src = nextAvatar;

        const measuredW = pill.innerEl.offsetWidth || pill.width;
        const measuredH = pill.innerEl.offsetHeight || pill.height;
        pill.width = measuredW;
        pill.height = measuredH;

        const placement = solveNextPlacement(pill.slot, measuredW, measuredH);
        pill.zoneId = placement.zoneId;
        pill.x = placement.xPct;
        pill.y = placement.yPct;
        pill.spawnedAt = performance.now();

        pill.el.style.setProperty("--pill-x", `${pill.x.toFixed(2)}%`);
        pill.el.style.setProperty("--pill-y", `${pill.y.toFixed(2)}%`);
        applyInnerDrift(pill, pill.spawnedAt);

        void pill.el.offsetHeight;

        trackRaf(() => {
          trackRaf(() => {
            pill.el.classList.remove("is-swapping", "is-pre-enter");
            pill.el.classList.add("is-active");
            trackTimeout(() => {
              pill.transitioning = false;
            }, 540);
          });
        });
      }, 440);
    };

    const scheduleNextRotation = () => {
      const delay = 2800 + Math.random() * 400;
      trackTimeout(() => {
        rotateOnePill();
        scheduleNextRotation();
      }, delay);
    };

    syncLangLabelsRef.current = () => {
      if (disposed) return;
      for (const pill of pillStates) {
        pill.roleEl.textContent = formatRole(pill.roleText);
      }
      const c = stage.querySelector("canvas[role='img']");
      if (c) c.setAttribute("aria-label", getCanvasLabel());
      reclampActivePills();
    };

    placeInitialPills();
    scheduleNextRotation();

    const textureImage = new Image();
    textureImage.decoding = "async";
    textureImage.src = "/assets/earth-texture.webp";

    let renderFrame: (t: number) => void = () => {};
    let activeCanvas = mountCanvas();

    function draw(now: number) {
      rafId = 0;
      if (disposed || document.hidden || !globeInView) {
        lastNow = 0;
        return;
      }

      const moving = !reducedMotion.matches;
      const delta = lastNow ? Math.min((now - lastNow) / 1000, 0.08) : 0;
      lastNow = now;
      if (moving) globeTime += delta;

      if (moving && now - lastDraw < 48) {
        rafId = window.requestAnimationFrame(draw);
        return;
      }
      lastDraw = now;

      const w = stageEl.clientWidth;
      const h = stageEl.clientHeight;
      if (!w || !h) {
        rafId = window.requestAnimationFrame(draw);
        return;
      }

      if (ready && (globeTime !== lastTextureTime || w !== lastWidth)) {
        renderFrame(globeTime);
        lastTextureTime = globeTime;
        lastWidth = w;
      }

      const nowMs = performance.now();
      for (const pill of pillStates) {
        if (!pill.initialized) continue;
        applyInnerDrift(pill, nowMs);
      }

      if (moving) {
        rafId = window.requestAnimationFrame(draw);
      }
    }

    function wake() {
      if (!disposed && !document.hidden && globeInView && !rafId) {
        lastNow = 0;
        rafId = window.requestAnimationFrame(draw);
      }
    }

    function suspend() {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
      lastNow = 0;
    }

    const startCpuRenderer = () => {
      if (disposed) return;
      ready = false;
      const cpuCanvas = mountCanvas();
      activeCanvas = cpuCanvas;
      const ctx = cpuCanvas.getContext("2d");
      if (!ctx) return;

      const res = window.innerWidth < 768 ? 320 : 480;
      cpuCanvas.width = res;
      cpuCanvas.height = res;

      let cpuLoaded = false;
      const loadCpu = () => {
        if (disposed || cpuLoaded || !textureImage.naturalWidth) return;
        cpuLoaded = true;
        const src = document.createElement("canvas");
        src.width = textureImage.naturalWidth;
        src.height = textureImage.naturalHeight;
        const sctx = src.getContext("2d", { willReadFrequently: true });
        if (!sctx) return;
        sctx.drawImage(textureImage, 0, 0);
        const pixels = sctx.getImageData(0, 0, src.width, src.height).data;
        const frame = ctx.createImageData(res, res);
        const pts: Array<[number, number, number, number, number]> = [];
        for (let y = 0; y < res; y++) {
          for (let x = 0; x < res; x++) {
            const nx = (x + 0.5 - res / 2) / (res * 0.455);
            const ny = (res / 2 - y - 0.5) / (res * 0.455);
            const r2 = nx * nx + ny * ny;
            const at = (y * res + x) * 4;
            if (r2 > 1.112) continue;
            if (r2 > 1) {
              const glow = Math.pow(Math.max(0, 1 - (Math.sqrt(r2) - 1) / 0.055), 3);
              frame.data[at] = 76;
              frame.data[at + 1] = 117;
              frame.data[at + 2] = 156;
              frame.data[at + 3] = Math.round(glow * 42);
              continue;
            }
            const z = Math.sqrt(1 - r2);
            const u = (Math.atan2(nx, z) / (2 * Math.PI) + 0.5) * src.width;
            const v = Math.min(
              src.height - 1,
              Math.floor((0.5 - Math.asin(ny) / Math.PI) * src.height),
            );
            const diffuse = Math.max(0, (-nx * 0.5 + ny * 0.4 + z) / 1.1874);
            const edge = Math.pow(1 - z, 3);
            pts.push([at, u, v * src.width, 0.48 + 0.8 * diffuse, edge * 0.48]);
            frame.data[at + 3] = Math.round(
              255 * Math.min(1, (1 - Math.sqrt(r2)) / 0.003),
            );
          }
        }
        renderFrame = (t: number) => {
          const shift = ((t * 0.065 - 0.24) / (2 * Math.PI)) * src.width;
          for (let j = 0; j < pts.length; j++) {
            const p = pts[j];
            const sx = ((Math.floor(p[1] + shift) % src.width) + src.width) % src.width;
            const from = (p[2] + sx) * 4;
            frame.data[p[0]] = pixels[from] * p[3] + 31 * p[4];
            frame.data[p[0] + 1] = pixels[from + 1] * p[3] + 94 * p[4];
            frame.data[p[0] + 2] = pixels[from + 2] * p[3] + 153 * p[4];
          }
          ctx.putImageData(frame, 0, 0);
        };
        ready = true;
        lastTextureTime = -1;
        wake();
      };

      textureImage.addEventListener("load", loadCpu, { once: true });
      if (textureImage.complete && textureImage.naturalWidth) {
        loadCpu();
      }
    };

    const gl = activeCanvas.getContext("webgl", {
      alpha: true,
      antialias: true,
      premultipliedAlpha: false,
      preserveDrawingBuffer: true,
    });

    let useCpuFallback = !gl || gl.isContextLost();

    if (gl && !useCpuFallback) {
      try {
        const compile = (type: number, source: string) => {
          const shader = gl.createShader(type);
          if (!shader) throw new Error("Shader creation failed");
          gl.shaderSource(shader, source);
          gl.compileShader(shader);
          if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
            throw new Error(gl.getShaderInfoLog(shader) || "Shader compile error");
          }
          return shader;
        };

        const program = gl.createProgram();
        if (!program) throw new Error("Program creation failed");
        gl.attachShader(
          program,
          compile(
            gl.VERTEX_SHADER,
            "attribute vec2 a;void main(){gl_Position=vec4(a,0.0,1.0);}",
          ),
        );
        gl.attachShader(
          program,
          compile(
            gl.FRAGMENT_SHADER,
            `precision mediump float;
uniform vec2 size;
uniform float angle;
uniform sampler2D earth;
void main(){
 vec2 p=(gl_FragCoord.xy-size*.5)/(min(size.x,size.y)*.455);
 float r=length(p);
 if(r>1.055){gl_FragColor=vec4(0.0);return;}
 if(r>1.0){
  float glow=pow(max(0.0,1.0-(r-1.0)/.055),3.0);
  gl_FragColor=vec4(.30,.46,.61,glow*.16);
  return;
 }
 vec3 n=vec3(p,sqrt(max(0.0,1.0-dot(p,p))));
 vec2 uv=vec2(fract(atan(n.x,n.z)/6.2831853+.5+angle/6.2831853),.5-asin(n.y)/3.1415927);
 vec3 tex=texture2D(earth,uv).rgb;
 float diffuse=max(0.0,dot(n,normalize(vec3(-.5,.4,1.0))));
 float city=smoothstep(.02,.25,tex.r-tex.b);
 float luminance=dot(tex,vec3(.2126,.7152,.0722));
 tex=mix(tex,vec3(.87,.95,1.0)*luminance*1.12,city);
 float light=.48+.8*diffuse;
 vec3 rim=vec3(.12,.37,.6)*pow(1.0-n.z,3.0)*.48;
 vec3 color=tex*light+rim;
 gl_FragColor=vec4(color,1.0-smoothstep(.997,1.0,r));
}`,
          ),
        );
        gl.linkProgram(program);
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
          throw new Error(gl.getProgramInfoLog(program) || "Program link error");
        }
        gl.useProgram(program);

        const buffer = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(
          gl.ARRAY_BUFFER,
          new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
          gl.STATIC_DRAW,
        );
        const posAttrib = gl.getAttribLocation(program, "a");
        gl.enableVertexAttribArray(posAttrib);
        gl.vertexAttribPointer(posAttrib, 2, gl.FLOAT, false, 0, 0);

        const tex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

        const sizeLoc = gl.getUniformLocation(program, "size");
        const angleLoc = gl.getUniformLocation(program, "angle");

        const uploadTexture = () => {
          if (disposed || !textureImage.naturalWidth) return;
          if (gl.isContextLost()) {
            startCpuRenderer();
            return;
          }
          gl.bindTexture(gl.TEXTURE_2D, tex);
          gl.texImage2D(
            gl.TEXTURE_2D,
            0,
            gl.RGBA,
            gl.RGBA,
            gl.UNSIGNED_BYTE,
            textureImage,
          );
          ready = true;
          lastTextureTime = -1;
          wake();
        };

        textureImage.addEventListener("load", uploadTexture, { once: true });
        if (textureImage.complete && textureImage.naturalWidth) {
          uploadTexture();
        }

        activeCanvas.addEventListener("webglcontextlost", (e) => {
          e.preventDefault();
          startCpuRenderer();
        });

        renderFrame = (t: number) => {
          if (gl.isContextLost()) {
            startCpuRenderer();
            return;
          }
          if (!stage.clientWidth || !stage.clientHeight) return;
          const width = Math.max(
            1,
            Math.min(
              1200,
              Math.round(stage.clientWidth * Math.min(window.devicePixelRatio || 1, 1.25)),
            ),
          );
          const height = Math.max(
            1,
            Math.round((width * stage.clientHeight) / Math.max(1, stage.clientWidth)),
          );
          if (activeCanvas.width !== width || activeCanvas.height !== height) {
            activeCanvas.width = width;
            activeCanvas.height = height;
            gl.viewport(0, 0, width, height);
          }
          gl.useProgram(program);
          gl.uniform2f(sizeLoc, width, height);
          gl.uniform1f(angleLoc, t * 0.065 - 0.24);
          gl.drawArrays(gl.TRIANGLES, 0, 6);
        };
      } catch {
        useCpuFallback = true;
      }
    }

    if (useCpuFallback) {
      startCpuRenderer();
    }

    const observer = new IntersectionObserver(
      (entries) => {
        globeInView = entries[0]?.isIntersecting ?? true;
        if (globeInView) wake();
        else suspend();
      },
      { rootMargin: "100px" },
    );
    observer.observe(stage);

    const resizeObserver = new ResizeObserver(() => {
      lastTextureTime = -1;
      reclampActivePills();
      wake();
    });
    resizeObserver.observe(stage);

    const onVisibility = () => {
      if (document.hidden) suspend();
      else wake();
    };
    const onResize = () => {
      lastTextureTime = -1;
      reclampActivePills();
      wake();
    };
    const onMotionChange = () => {
      const nowMs = performance.now();
      for (const pill of pillStates) {
        if (pill.initialized) applyInnerDrift(pill, nowMs);
      }
      if (reducedMotion.matches) {
        suspend();
        lastTextureTime = -1;
        wake();
      } else {
        wake();
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("resize", onResize);
    reducedMotion.addEventListener("change", onMotionChange);
    wake();

    return () => {
      disposed = true;
      syncLangLabelsRef.current = null;
      suspend();
      for (const id of activeTimeouts) window.clearTimeout(id);
      activeTimeouts.clear();
      for (const id of activeRafs) window.cancelAnimationFrame(id);
      activeRafs.clear();
      observer.disconnect();
      resizeObserver.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("resize", onResize);
      reducedMotion.removeEventListener("change", onMotionChange);
      if (gl && !gl.isContextLost()) {
        gl.getExtension("WEBGL_lose_context")?.loseContext();
      }
    };
  }, []);

  return (
    <div ref={stageRef} className="hero-globe-stage">
      <svg
        className="globe-orbit-svg globe-orbit-back"
        viewBox="0 0 900 900"
        aria-hidden="true"
      >
        <ellipse
          cx="450"
          cy="450"
          rx="472"
          ry="134"
          fill="none"
          stroke="rgba(125, 211, 252, 0.16)"
          strokeWidth="1.1"
          strokeDasharray="3 6"
          transform="rotate(-16 450 450)"
        />
      </svg>
      <div aria-hidden="true" className="hero-globe-occluder" />
      <div aria-hidden="true" className="hero-globe-optics" />
      <div ref={orbitRef} aria-hidden="true" className="pointer-events-none absolute inset-0 z-[5]" />
    </div>
  );
}
