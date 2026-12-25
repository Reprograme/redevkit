---
type: design
version: alpha
created: "[DATE]"
updated: "[DATE]"
name: "[PROJECT_NAME]"
# `version` is the version of the DESIGN.md format, not of this document.
# Design tokens (normative; the tables below mirror these values, see design-spec).
# Elevation is not a YAML token: it lives in its table.
colors:
  primary: "[#RRGGBB]"
  on-primary: "[#RRGGBB]"
  secondary: "[#RRGGBB]"
  surface: "[#RRGGBB]"
  on-surface: "[#RRGGBB]"
  muted: "[#RRGGBB]"
  border: "[#RRGGBB]"
  success: "[#RRGGBB]"
  warning: "[#RRGGBB]"
  error: "[#RRGGBB]"
typography:
  display: { fontFamily: "[HEADING_FONT]", fontSize: "[48px]", fontWeight: "[700]", lineHeight: "[1.1]", letterSpacing: "[-0.02em]" }
  headline-lg: { fontFamily: "[HEADING_FONT]", fontSize: "[32px]", fontWeight: "[600]", lineHeight: "[1.2]", letterSpacing: "[-0.01em]" }
  headline-md: { fontFamily: "[HEADING_FONT]", fontSize: "[24px]", fontWeight: "[600]", lineHeight: "[1.3]", letterSpacing: "[0px]" }
  body-lg: { fontFamily: "[BODY_FONT]", fontSize: "[18px]", fontWeight: "[400]", lineHeight: "[1.6]", letterSpacing: "[0px]" }
  body-md: { fontFamily: "[BODY_FONT]", fontSize: "[16px]", fontWeight: "[400]", lineHeight: "[1.6]", letterSpacing: "[0px]" }
  body-sm: { fontFamily: "[BODY_FONT]", fontSize: "[14px]", fontWeight: "[400]", lineHeight: "[1.5]", letterSpacing: "[0px]" }
  label-md: { fontFamily: "[BODY_FONT]", fontSize: "[14px]", fontWeight: "[600]", lineHeight: "[1.2]", letterSpacing: "[0.01em]" }
  label-sm: { fontFamily: "[BODY_FONT]", fontSize: "[12px]", fontWeight: "[600]", lineHeight: "[1.2]", letterSpacing: "[0.02em]" }
rounded:
  none: "[0px]"
  sm: "[4px]"
  md: "[8px]"
  lg: "[16px]"
  full: "[9999px]"
spacing:
  xs: "[4px]"
  sm: "[8px]"
  md: "[16px]"
  lg: "[24px]"
  xl: "[48px]"
motion:
  state-change: { duration: "[120ms]", timingFunction: "[ease-out]" }
  surface-enter: { duration: "[320ms]", timingFunction: "[cubic-bezier(0.2, 0, 0, 1)]" }
  surface-exit: { duration: "[200ms]", timingFunction: "[ease-in]" }
components:
  button-primary: { backgroundColor: "{colors.primary}", textColor: "{colors.on-primary}", typography: "{typography.label-md}", rounded: "{rounded.md}", padding: "{spacing.md}" }
  input: { backgroundColor: "{colors.surface}", textColor: "{colors.on-surface}", rounded: "{rounded.sm}" }
  card: { backgroundColor: "{colors.surface}", rounded: "{rounded.md}", padding: "{spacing.lg}" }
---

# [PROJECT_NAME] Design System

<!--
  DESIGN.md is the single source of truth for the project's visual language, kept at the
  project root (one per project). It must exist before any UI is built; UI code uses the
  token names below, never ad-hoc values. The YAML front matter holds the normative tokens;
  keep each table in step with it, and the prose explains the intent. Each feature's plan records its deltas to this file in "Design Source-of-Truth".
  Sections follow the DESIGN.md order (Overview, Colors, Typography, Layout, Elevation,
  Shapes, Motion, Components, Accessibility, Do's and Don'ts); delete what does not apply.
  Replace every [FIELD]; remove these comments once filled.
-->

## Overview

**Product**: [what it is and for whom]

**Personality**: [three adjectives, e.g. calm, precise, warm]

**Brand notes**: [logo usage, voice, imagery style, references that inspired the direction]

**Platforms**: [web | iOS | Android | desktop | game canvas]

**Color policy (Purple Ban)**: default ON. Purple and violet are neither the primary color nor
the default accent, purple-blue "AI glow" gradients included, unless the brand says otherwise.
`ux_audit.py` fails any strong purple in the code until this file declares one with its hex
color: give an intended purple with another role (a chart series) its own token below.
Brand override: [none | "brand color is purple: ban lifted for colors.primary only"]

## Colors

| Token | Value | Role | Use for | Contrast pair |
| --- | --- | --- | --- | --- |
| `colors.primary` | [#RRGGBB] | Brand and main action | Primary buttons, key links | `colors.on-primary` |
| `colors.on-primary` | [#RRGGBB] | Text on primary | Button labels | - |
| `colors.secondary` | [#RRGGBB] | Supporting accent | Secondary actions, highlights | `colors.on-primary` |
| `colors.surface` | [#RRGGBB] | Base background | Pages, cards | `colors.on-surface` |
| `colors.on-surface` | [#RRGGBB] | Main text | Body text, icons | - |
| `colors.muted` | [#RRGGBB] | Secondary text | Captions, placeholders | `colors.surface` |
| `colors.border` | [#RRGGBB] | Dividers | Borders, separators | - |
| `colors.success` | [#RRGGBB] | Positive state | Confirmations | `colors.on-surface` |
| `colors.warning` | [#RRGGBB] | Caution state | Warnings | `colors.on-surface` |
| `colors.error` | [#RRGGBB] | Error state | Errors, destructive actions | `colors.on-primary` |

**Dark mode**: [not supported | token overrides listed below]

## Typography

**Font families**: [heading font], [body font], [mono font]; fallback: [system stack]

| Token | Size | Weight | Line height | Letter spacing | Use for |
| --- | --- | --- | --- | --- | --- |
| `typography.display` | [48px] | [700] | [1.1] | [-0.02em] | Hero titles |
| `typography.headline-lg` | [32px] | [600] | [1.2] | [-0.01em] | Page titles |
| `typography.headline-md` | [24px] | [600] | [1.3] | [0px] | Section titles |
| `typography.body-lg` | [18px] | [400] | [1.6] | [0px] | Lead paragraphs |
| `typography.body-md` | [16px] | [400] | [1.6] | [0px] | Body text |
| `typography.body-sm` | [14px] | [400] | [1.5] | [0px] | Secondary text |
| `typography.label-md` | [14px] | [600] | [1.2] | [0.01em] | Buttons, labels |
| `typography.label-sm` | [12px] | [600] | [1.2] | [0.02em] | Tags, captions |

## Layout

| Token | Value | Use for |
| --- | --- | --- |
| `spacing.xs` | [4px] | Icon gaps |
| `spacing.sm` | [8px] | Tight groups |
| `spacing.md` | [16px] | Default padding |
| `spacing.lg` | [24px] | Card padding, section gaps |
| `spacing.xl` | [48px] | Page sections |

**Grid**: [e.g. 12 columns, 24px gutter, max content width 1200px]

**Breakpoints**: [e.g. sm 640px, md 768px, lg 1024px, xl 1280px]

## Elevation & Depth

| Token | Value | Use for |
| --- | --- | --- |
| `elevation.none` | [none] | Flat surfaces |
| `elevation.sm` | [0 1px 2px rgba(24,28,36,0.08)] | Cards at rest |
| `elevation.md` | [0 4px 12px rgba(24,28,36,0.12)] | Dropdowns, hover |
| `elevation.lg` | [0 12px 32px rgba(24,28,36,0.16)] | Modals, dialogs |

**Flat alternative**: [borders, tonal layers or contrast used instead of shadows, if any]

## Shapes

| Token | Value | Use for |
| --- | --- | --- |
| `rounded.none` | [0px] | Tables, full-bleed media |
| `rounded.sm` | [4px] | Inputs, tags |
| `rounded.md` | [8px] | Buttons, cards |
| `rounded.lg` | [16px] | Modals, large panels |
| `rounded.full` | [9999px] | Avatars, pills |

## Motion

| Token | Duration | Easing | Use for |
| --- | --- | --- | --- |
| `motion.state-change` | [120ms] | [ease-out] | Hover, press and toggle feedback |
| `motion.surface-enter` | [320ms] | [cubic-bezier(0.2, 0, 0, 1)] | Modals, menus, pages and expanded content coming in |
| `motion.surface-exit` | [200ms] | [ease-in] | The same surfaces going out |

**Reduced motion**: when the user prefers reduced motion, [disable non-essential animation;
keep opacity changes under 120ms].

## Components

| Component | Tokens | Variants and states | Status |
| --- | --- | --- | --- |
| Button | `colors.primary`, `typography.label-md`, `rounded.md`, `spacing.md` | primary, secondary, ghost; hover, focus, disabled, loading | [planned / built] |
| Input | `colors.surface`, `colors.border`, `rounded.sm` | default, focus, error, disabled | [planned / built] |
| Card | `colors.surface`, `elevation.sm`, `rounded.md`, `spacing.lg` | default, interactive | [planned / built] |
| [Component] | [tokens] | [variants and states] | [planned / built] |

## Accessibility

- **Contrast**: [WCAG 2.2 AA: 4.5:1 for body text, 3:1 for large text and UI parts]
- **Focus**: [visible focus ring using `colors.primary`, at least 2px]
- **Touch targets**: [at least 44 × 44 px]
- **Keyboard**: [every action reachable and operable by keyboard]
- **Motion**: [respects reduced-motion preference]
- **Content**: [alt text for images, labels for every input, language set on the page]

## Do's and Don'ts

- Do use only the tokens in this file; add a token here before using a new value.
- Do keep one primary action per screen.
- Don't use purple or violet as the primary color or the default accent unless the Color policy above lifts the Purple Ban.
- Don't deviate from the Shapes table: each kind of component uses one radius on every screen.
- [Project-specific rule]

## Change Log

| Date | Feature | Change |
| --- | --- | --- |
| [DATE] | [###-feature-name] | [Created / tokens or components added or changed] |
