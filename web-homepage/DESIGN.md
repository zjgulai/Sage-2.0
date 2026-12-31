# Design System: SageOS Official Website Homepage

## Overview

SageOS Official Website Homepage embodies an authentic, restrained **AI-Native Operating System** aesthetic, anchored strictly on the four-step Sage Ribbon Logo steel-blue spectrum (`#AEC8E2`, `#7396BC`, `#396397`, `#14243A`) paired with ultra-clean monochrome porcelain surfaces (`#FFFFFF` <-> `#F8F9FB`) and a faithful live `Sage-2.0` midnight starfield Hero (`#030408` abyss, spacious editorial typography, 3D Earth orbiting all 52 cross-border focus areas).

- **Unified Brand Steel-Blue & Monochrome Discipline**: Retires purple (`#5A46A3`), neon bright cyan, pink washes (`#9A345B`), and traffic-light hues completely. Positive/verified states render in Logo Brand Steel-Blue (`#396397` / `#7396BC` / `#EDF3F9`), lock gates render in deep obsidian ink (`#14243A`), and restrained brick ink (`#9E3333`) is reserved strictly for negative financial loss figures without colored card backgrounds.
- **Voice & Terminology**: Natural, direct commercial Chinese aimed at cross-border brand operators (`管理驾驶舱` / `Sage App` / `单项业务工具` / `Sage Store` + `统一经营数据与权限底座`), grounded in the 10-category × 52-focus-area × 117-task external taxonomy, free of em-dashes, engineering IDs, ledger idioms, or synonym stacking.

## Colors

Brand primary steel-blue `#396397` anchors primary CTAs (`6.15:1` WCAG AA contrast on `#FFFFFF`) alongside `#FFFFFF` secondary trial CTAs linking directly to `pages/trial.html`, supported strictly by `#7396BC` mid-steel, `#AEC8E2` glacier-ice accents on dark cosmos, and `#14243A` obsidian slate ink.

```yaml
colors:
  primary: "#396397"
  primary-hover: "#2F5585"
  primary-active: "#284A74"
  on-primary: "#FFFFFF"
  primary-soft: "#EDF3F9"
  error: "#9E3333"
  on-error: "#FFFFFF"
  error-soft: "#F7F8FA"
  success: "#31598A"
  on-success: "#FFFFFF"
  success-soft: "#EDF3F9"
  warning: "#14243A"
  on-warning: "#FFFFFF"
  warning-soft: "#F4F6F9"
  light:
    surface: "#FFFFFF"
    surface-subtle: "#F8F9FB"
    surface-elevated: "#EEF2F6"
    on-surface: "#202B38"
    on-surface-muted: "#505F70"
    border: "#E4E9EF"
    border-strong: "#B9C7D6"
  dark:
    surface: "#030408"
    surface-subtle: "#070D17"
    surface-elevated: "#0B1521"
    glass-surface: "#0D1827"
    on-surface: "#F4F7FB"
    on-surface-silver: "#C8D3DF"
    on-surface-muted: "#B2C3D3"
    border: "#2D465E"
```

## Typography

One unified CJK + Latin sans-serif family (`Inter`, `PingFang SC`, `Noto Sans SC`, `Hiragino Sans GB`, sans-serif) anchors clarity. All business figures, day counts, and profit differentials enforce `font-variant-numeric: tabular-nums`. No text below `13px` appears above the fold on Hero viewports.

- **Hero Display**: Single horizontal line (`white-space: nowrap`) on both mobile (`>= 26px`) and desktop (`clamp(38px, 4.2vw, 58px)`), tracking `-0.01em`.
- **Body Scale Discipline**: Finite typographic scale (`38px` section / `24px` card-title / `20px` card-heading / `18px–14px` body / `13px–12px` caption & micro metadata).

```yaml
typography:
  hero-display:
    fontFamily: Inter
    fontSize: 58px
    fontWeight: "700"
    lineHeight: 64px
    letterSpacing: -0.01em
  section-heading:
    fontFamily: Inter
    fontSize: 38px
    fontWeight: "600"
    lineHeight: 46px
    letterSpacing: 0em
  card-title:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: "600"
    lineHeight: 32px
    letterSpacing: -0.02em
  card-heading:
    fontFamily: Inter
    fontSize: 20px
    fontWeight: "600"
    lineHeight: 28px
    letterSpacing: -0.015em
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: "400"
    lineHeight: 30px
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: "400"
    lineHeight: 26px
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: "500"
    lineHeight: 21px
  caption:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: "500"
    lineHeight: 20px
  micro:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: "500"
    lineHeight: 18px
```

## Layout & Spacing

- **Container**: `max-width: 1260px` (`padding-inline: 20px` mobile, `32px` desktop).
- **Editorial Vertical Rhythm**: Below-Hero sections use unified vertical spacing (`section-y`: `56px` mobile, `88px` desktop), `12px` heading-to-subtitle gap, and `40px–48px` header-to-content spacing, keeping full document height within `4,900px–5,170px` on `1440px` desktop (`<= 7,700px` on `390px` mobile).
- **6-Screen Architecture Sequence**:
  1. Hero (`#030408` midnight animated starfield + spacious headline, ecosystem 2-line subtitle, CTAs, and large titanium Earth orbiting all 52 focus areas; bottom relay removed)
  2. Ecosystem (`#FFFFFF`, matte-bezel `Sage App` video frame with `preload="none"`, clickable tactile 4-chapter tabs aligned flush below + Complete Full-Stack Blueprint covering `入口层`, `Sage App`, `独立产品` Cockpit / Agents / Cross-Layer Planes, `Sage Store`, protocol bus, and unnested unified data/permission foundation)
  3. Dynamic 10-Scenario × 52-Focus-Area AI Team Orchestration Carousel (`#F8F9FB`, interactive/auto-advancing 10-category selector rail, platform filter, authentic 52 focus areas & task scope, animated workflow stages, large portrait expert relay cards, and equal-height deliverable artifacts)
  4. Causal Blindspot vs Global Optimal Decision Comparison (`#FFFFFF`, explicitly framing Single-AI causal failure chain on left vs Highlighted Sage Optimal Decision + alternative tradeoff toggles on right, backed by overlaid dual-trajectory 14-day stock bars + German compliance diff)
  5. Interactive Trust & Boundary Vault (`#F8F9FB`, interactive Pre-Write Authorization Gate Simulator + Source/Counter-Risk Inspector + 14-day Profit Receipt gauge + lightweight runtime strip)
  6. Unboxed Night Closing & Footer (`#030408 → #08101C` full-bleed cosmic horizon `#contact` with equal-height onboarding links & borderless glass inputs, flowing seamlessly into 2-row dark `footer`)

```yaml
spacing:
  unit: 8px
  container-padding: 32px
  section-padding-desktop: 88px
  section-padding-mobile: 56px
  heading-to-subtitle: 12px
  header-to-content-desktop: 48px
  header-to-content-mobile: 40px
  card-gap: 24px
  control-gap: 14px
```

## Elevation & Depth

- **Optical Directional Surfaces (Notion / Linear Materiality)**: Light cards (`.surface-sheet-optical`) combine whisper-fine overhead inner top-edge highlights (`inset 0 1px 0 oklch(1 0 0 / 0.96)`) with delicate perimeter shadows; dark interactive consoles (`.surface-instrument-dark`) catch crisp low-opacity white specular light (`inset 0 1px 0 oklch(1 0 0 / 0.12)`) against obsidian frames.
- **Atmospheric Glass (Nav Dropdown)**: `rgba(11, 22, 36, 0.96)` (`backdrop-filter: blur(24px) saturate(140%)`) with `1px` cool-steel inner specular rim.
- **Hairline Separation Over Card Cages**: Case readouts, telemetry charts, deployment baselines (`divide-x`), and closing forms separate panes cleanly via `1px` hairlines and negative space rather than nested box wrappers.

## Shapes

```yaml
rounded:
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
  full: 9999px
```

## Motion & Micro-interaction

- **Compositor-Only Transitions**: Animate solely `transform` (`scaleX` / `scaleY`), `opacity`, and explicit color/border properties; zero `transition: all` or layout width/height animations.
- **Live Starfield & Orchestration Physics**: Dual CSS tiled starlayers breathe at staggered 6s/8s cycles, 8 four-point diffraction sparkles pulse quietly, Hero Earth cycles smoothly through all 52 focus areas, and Screen 3 advances smoothly across all 10 scenarios with hover/focus pause.
- **Reduced Motion**: Pause star breathing, meteors, sparkles, carousel timers, and WebGL motion seamlessly under `@media (prefers-reduced-motion: reduce)`.

```yaml
motion:
  fast: 150ms
  standard: 240ms
  reveal: 360ms
  easing-standard: "cubic-bezier(0.2, 0, 0, 1)"
  easing-enter: "cubic-bezier(0.16, 1, 0.3, 1)"
```

## Voice & Content Strategy

- Crisp, youthful, seller-grounded AI-Native Chinese covering all 10 scenarios (including branding, growth, supply, compliance, and financial review), hiding all internal engineering IDs (`BVS-*`, `SCN-*`, `S1-01`, `AGT-*`, `MGT-*`, `ERP-*`, `S1–S10`), zero lecturing (`不是…而是…`, `而非…`), zero executive hierarchies, and unified `AI 专家` terminology throughout.
- All `免费体验` CTAs across Hero and Closing route directly to `pages/trial.html`.

## Components

```yaml
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    height: 48px
    padding: 0 22px
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-primary-active:
    backgroundColor: "{colors.primary-active}"
  button-secondary:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    height: 48px
    padding: 0 22px
  button-secondary-hover:
    backgroundColor: "{colors.primary-soft}"
    textColor: "{colors.primary}"
  hero-canvas:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.on-surface}"
  hero-atmosphere-mid:
    backgroundColor: "{colors.dark.surface-subtle}"
    textColor: "{colors.dark.on-surface-silver}"
  hero-atmosphere-elevated:
    backgroundColor: "{colors.dark.surface-elevated}"
    textColor: "{colors.dark.on-surface-muted}"
  glass-nav-popover:
    backgroundColor: "{colors.dark.glass-surface}"
    textColor: "{colors.dark.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.xl}"
    padding: 20px
  editorial-plaster-surface:
    backgroundColor: "{colors.light.surface-subtle}"
    textColor: "{colors.light.on-surface-muted}"
  hairline-light:
    backgroundColor: "{colors.light.border}"
    height: 1px
  hairline-strong:
    backgroundColor: "{colors.light.border-strong}"
    height: 1px
  hairline-dark:
    backgroundColor: "{colors.dark.border}"
    height: 1px
  tab-track:
    backgroundColor: "{colors.light.surface-elevated}"
    textColor: "{colors.light.on-surface-muted}"
    rounded: "{rounded.lg}"
  tab-active:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    height: 44px
  status-risk:
    backgroundColor: "{colors.error-soft}"
    textColor: "{colors.error}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: 8px
  status-risk-solid:
    backgroundColor: "{colors.error}"
    textColor: "{colors.on-error}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
  status-verified:
    backgroundColor: "{colors.success-soft}"
    textColor: "{colors.success}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: 8px
  status-verified-solid:
    backgroundColor: "{colors.success}"
    textColor: "{colors.on-success}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
  status-pending:
    backgroundColor: "{colors.warning-soft}"
    textColor: "{colors.warning}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: 8px
  status-pending-solid:
    backgroundColor: "{colors.warning}"
    textColor: "{colors.on-warning}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
  input-field:
    backgroundColor: "{colors.dark.glass-surface}"
    textColor: "{colors.dark.on-surface}"
    typography: "{typography.body-md}"
    rounded: "{rounded.md}"
    padding: 12px
    height: 44px
```

## Do's and Don'ts

- Do replicate live `Sage-2.0` Hero midnight `#030408` with dual breathing starfields, 8 four-point diffraction sparkles, 2 slow meteors, generous vertical/horizontal breathing room, and high-contrast titanium Earth orbiting all 52 canonical focus areas.
- Do style the `产品` dropdown as deep Atmospheric Glass (`rgba(...)` + `blur(24px)`) with crisp cool-steel inner specular rim.
- Do place the merged 10-scenario × 52-focus-area Dynamic AI Team Carousel directly BEFORE the Causal Optimal Decision Comparison screen, adhering strictly to Logo Steel-Blue (`#396397` / `#7396BC` / `#AEC8E2` / `#14243A`) + monochrome porcelain/slate.
- Do contrast Single-AI causal failures cleanly against Highlighted Optimal Choices and dual-trajectory stock curves so brand operators understand the optimal decision in under 2 seconds.
- Do keep every `免费体验` CTA linked directly to `pages/trial.html`, keep dark surface-filled inputs in Screen 6 without excessive divider lines, and preserve `<section id="contact">` anchors cleanly.
- Don't reintroduce purple, pink washes, bright neon cyan, Hero bottom 5-scene strip, `BVS-*` internal flows, em-dashes, ledger idioms, `"全买"` wording, or raw hardcoded hex codes in TSX components.
