"use client";

import * as React from "react";
import { MeshGradient } from "@paper-design/shaders-react";

interface CosmicAtmosphereProps {
  variant: "hero" | "closing";
}

class ShaderErrorBoundary extends React.Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: React.ReactNode; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function canCreateWebGLContext(): boolean {
  if (typeof document === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    const ctx =
      canvas.getContext("webgl2") ||
      canvas.getContext("webgl") ||
      canvas.getContext("experimental-webgl");
    return Boolean(ctx);
  } catch {
    return false;
  }
}

function resolveCssVarToRgb(varName: string): string {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
  const canvas = document.createElement("canvas");
  canvas.width = 1;
  canvas.height = 1;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx || !raw) return "rgb(3, 4, 8)";
  ctx.fillStyle = raw;
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  return `rgb(${r}, ${g}, ${b})`;
}

const TWINKLE_STARS: Array<{ x: string; y: string; duration: string; delay: string }> = [
  { x: "6%", y: "12%", duration: "7s", delay: "-2s" },
  { x: "46%", y: "8%", duration: "9s", delay: "-6s" },
  { x: "94%", y: "23%", duration: "8s", delay: "-1s" },
  { x: "55%", y: "44%", duration: "11s", delay: "-4s" },
  { x: "8%", y: "57%", duration: "10s", delay: "-7s" },
  { x: "92%", y: "68%", duration: "8s", delay: "-5s" },
  { x: "42%", y: "66%", duration: "9s", delay: "-2s" },
  { x: "70%", y: "88%", duration: "12s", delay: "-8s" },
];

export function CosmicAtmosphere({ variant }: CosmicAtmosphereProps) {
  const [shaderReady, setShaderReady] = React.useState(false);
  const [colors, setColors] = React.useState<string[] | null>(null);

  React.useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const abyss = resolveCssVarToRgb("--hero-bg");
    const horizon = resolveCssVarToRgb("--hero-horizon");
    const rim = resolveCssVarToRgb("--hero-glow-rim");
    const cyan = resolveCssVarToRgb("--ai-cyan-glow");

    setColors(variant === "hero" ? [abyss, horizon, rim, cyan] : [horizon, abyss, rim, cyan]);

    const evaluate = () => {
      // Reserve Chrome WebGL context quota primarily for the 3D Hero Earth; keep closing nebula lightweight CSS
      setShaderReady(variant === "hero" && !reduced.matches && canCreateWebGLContext());
    };
    evaluate();

    reduced.addEventListener("change", evaluate);
    return () => reduced.removeEventListener("change", evaluate);
  }, [variant]);

  if (variant === "hero") {
    return (
      <div aria-hidden="true" className="hero-nebula pointer-events-none absolute inset-0 overflow-hidden">
        {/* Dual breathing live Sage-2.0 star layers */}
        <div className="hero-star-layer-a pointer-events-none absolute inset-0" />
        <div className="hero-star-layer-b pointer-events-none absolute inset-0" />

        {/* Subtle astronomical deep-space depth shader (5% opacity so midnight sky stays black & crisp) */}
        {shaderReady && colors ? (
          <ShaderErrorBoundary fallback={null}>
            <MeshGradient
              colors={colors}
              speed={0.07}
              distortion={0.28}
              swirl={0.16}
              grainMixer={0.015}
              grainOverlay={0.01}
              className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.05]"
            />
          </ShaderErrorBoundary>
        ) : null}

        {/* 8 diffraction cross-hair twinkling stars */}
        <div className="cosmic-twinkles">
          {TWINKLE_STARS.map((star, idx) => (
            <i
              key={idx}
              style={
                {
                  "--x": star.x,
                  "--y": star.y,
                  "--duration": star.duration,
                  "--delay": star.delay,
                } as React.CSSProperties
              }
            />
          ))}
        </div>

        {/* 2 slow-drifting meteors matching live Sage-2.0 */}
        <div className="hero-meteors pointer-events-none absolute inset-0" />
      </div>
    );
  }

  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="hero-star-layer-b closing-star-mask pointer-events-none absolute inset-0" />
      <div className="closing-nebula pointer-events-none absolute inset-0" />
      {shaderReady && colors ? (
        <ShaderErrorBoundary fallback={null}>
          <MeshGradient
            colors={colors}
            speed={0.06}
            distortion={0.26}
            swirl={0.18}
            grainMixer={0.02}
            grainOverlay={0.01}
            className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.06]"
          />
        </ShaderErrorBoundary>
      ) : null}
    </div>
  );
}
