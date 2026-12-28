# Style: Minimalist / Editorial

> Variant of the `frontend-design` skill. Use when the brief calls for clean, monochrome, editorial minimalism. "Section N" refers to the section map in the skill's `SKILL.md`; the numbered parts below are "part N of this file".
>
> **Precedence:** Choosing this variant is the explicit brief for the visual devices this file names: for those it overrides the matching Section 9 bans and pre-flight boxes. It never overrides the contrast minimums (Section 8.B), reduced motion and pause controls (Section 6.B), the em-dash ban (Section 9.G) or the rule that labels and figures carry real data (Sections 4.9 and 9.F).

## 1. Protocol Overview

Name: Premium Utilitarian Minimalism & Editorial UI
Description: An advanced frontend engineering directive for generating highly refined, ultra-minimalist, "document-style" web interfaces analogous to top-tier workspace platforms. This protocol strictly enforces a high-contrast warm monochrome palette, bespoke typographic hierarchies, meticulous structural macro-whitespace, bento-grid layouts where the content suits them, and an ultra-flat component architecture with deliberate muted pastel accents. It actively rejects standard generic SaaS design trends.

## 2. Absolute Negative Constraints (Banned Elements)

The AI must strictly avoid the following generic web development defaults:

- DO NOT use the "Inter", "Roboto", or "Open Sans" typefaces.
- DO NOT use generic, thin-line icon libraries like "Lucide", "Feather", or standard "Heroicons".
- DO NOT use Tailwind's default heavy drop shadows (e.g., `shadow-md`, `shadow-lg`, `shadow-xl`). Shadows must be practically non-existent or heavily customized to be ultra-diffuse and low opacity (< 0.05).
- DO NOT use primary colored backgrounds for large elements or sections (e.g., no bright blue, green, or red hero sections).
- DO NOT use visible gradients (fills, buttons, text), neon colors, or 3D glassmorphism (beyond subtle navbar blurs). The only gradient allowed is ambient radial light at opacity 0.04 or less (parts 6 and 7 of this file).
- DO NOT use `rounded-full` (pill shapes) for large containers, cards, or primary buttons.
- DO NOT use emojis anywhere in code, markup, text content, headings, or alt text. Replace with icons from the project's icon library (never hand-rolled SVG icons, Section 3.C).
- DO NOT use generic placeholder names like "John Doe", "Acme Corp", or "Lorem Ipsum". Use realistic, contextual content.
- DO NOT use AI copywriting clichés: "Elevate", "Seamless", "Unleash", "Next-Gen", "Game-changer", "Delve". Write plain, specific language.

## 3. Typographic Architecture

The interface must rely on extreme typographic contrast and premium font selection to establish an editorial feel.

- Primary Sans-Serif (Body, UI, Buttons): Use clean, geometric, or system-native fonts with character. Target: `font-family: 'SF Pro Display', 'Geist Sans', 'Helvetica Neue', 'Switzer', sans-serif`.
- Editorial Serif (Hero Headings & Quotes): Target: `font-family: 'Lyon Text', 'Newsreader', 'Playfair Display', serif` (never `Instrument Serif` or `Fraunces` as a default, Section 4.1). Apply tight tracking (`letter-spacing: -0.02em` to `-0.04em`) and tight line-height (`1.1`).
- Monospace (Code, Keystrokes, Meta-data): Target: `font-family: 'Geist Mono', 'SF Mono', 'JetBrains Mono', monospace`.
- Text Colors: Body text must never be absolute black (`#000000`). Use off-black/charcoal (`#111111` or `#2F3437`) with a generous `line-height` of `1.6` for legibility. Secondary text should be muted gray (`#6B6A66`: 5.0:1 on `#F7F6F3`, AA for body text, Section 8.B).

## 4. Color Palette (Warm Monochrome + Spot Pastels)

Color is a scarce resource, utilized only for semantic meaning or subtle accents.

- Canvas / Background: Warm Bone/Off-White `#F7F6F3` / `#FBFBFA` (no pure `#FFFFFF`, Section 8.B).
- Primary Surface (Cards): `#FDFDFC` or `#F9F9F8`.
- Structural Borders / Dividers: Ultra-light gray `#EAEAEA` or `rgba(0,0,0,0.06)`.
- Form Control Borders: `#8A8984`, at least 3:1 on the surfaces above (WCAG 1.4.11); focus indicators meet the same minimum.
- Accent Colors: Exclusively use highly desaturated, washed-out pastels for tags, inline code backgrounds, or subtle icon backgrounds.
  - Pale Red: `#FDEBEC` (Text: `#9F2F2D`)
  - Pale Blue: `#E1F3FE` (Text: `#1F6C9F`)
  - Pale Green: `#EDF3EC` (Text: `#346538`)
  - Pale Yellow: `#FBF3DB` (Text: `#956400`)

- Color mode (Section 6.C): this palette is light only, which is part of the variant. The brief or `DESIGN.md` choosing it is the explicit instruction Section 6.C asks for; record the mode in `DESIGN.md` and declare only `color-scheme: light` (Section 8.A). When the user wants both modes, build a warm off-black counterpart with the same roles, the same restraint and the contrast floor of Section 8.B, switched for the whole page (Section 4.11).

## 5. Component Specifications

- Bento Box Feature Grids (only for a set of unequal items, one cell each, Section 4.7):
  - Utilize asymmetrical CSS Grid layouts.
  - Cards must have exactly `border: 1px solid #EAEAEA`.
  - Border-radius must be crisp: `8px` or `12px` maximum.
  - Internal padding must be generous (e.g., `24px` to `40px`).
- Primary Call-To-Action (Buttons):
  - Solid background `#111111`, text `#FBFBFA`.
  - Slight border-radius (`4px` to `6px`). No box-shadow.
  - Hover state should be a subtle color shift to `#333333`; keep `scale(0.98)` for `:active`, so hover and press look different.
- Tags & Status Badges:
  - Pill-shaped (`border-radius: 9999px`), very small typography (`text-xs`), uppercase with wide tracking (`letter-spacing: 0.05em`).
  - Background must use the defined Muted Pastels.
- Accordions (FAQ):
  - Strip all container boxes. Separate items only with a `border-bottom: 1px solid #EAEAEA`.
  - Use a clean, sharp `+` and `-` icon for the toggle state.
- Keystroke Micro-UIs:
  - Render shortcuts as physical keys using `<kbd>` tags: `border: 1px solid #EAEAEA`, `border-radius: 4px`, `background: #F7F6F3`, using the Monospace font.
- Faux-OS Window Chrome:
  - When showing a real screenshot of the software (never a `<div>`-built mock, Section 9.E), wrap it in a minimalist container with an off-white top bar containing three small, light gray circles (replicating macOS window controls).

## 6. Iconography & Imagery Directives

- System Icons: Use "Phosphor Icons (Bold or Fill weights)" or "Radix UI Icons" for a technical, slightly thicker-stroke aesthetic. Standardize stroke width across all icons.
- Illustrations: Monochromatic, rough continuous-line ink sketches on a white background, featuring a single offset geometric shape filled with a muted pastel color.
- Photography: Use high-quality, desaturated images with a warm tone. To blend photos into the monochrome palette, use one page-wide warm grain at `opacity: 0.04` on a fixed, `pointer-events-none` pseudo-element (Section 6.E), never a layer per photo. Never use oversaturated stock photos. Use reliable placeholders like `https://picsum.photos/seed/{context}/1200/800` when real assets are unavailable.
- Hero & Section Backgrounds: Sections should not feel empty and flat. Use subtle full-width background imagery at very low opacity, soft radial light spots (`radial-gradient` with warm tones at `opacity: 0.03`), or minimal geometric line patterns to add depth without breaking the clean aesthetic.

## 7. Subtle Motion & Micro-Animations

Motion should feel invisible — present but never distracting. The goal is quiet sophistication, not spectacle.

- Scroll Entry: Elements fade in gently as they enter the viewport. Use `translateY(12px)` + `opacity: 0` resolving over `600ms` with `cubic-bezier(0.16, 1, 0.3, 1)`. Use `IntersectionObserver`, never `window.addEventListener('scroll')`.
- Hover States: Cards lift with an ultra-subtle shadow: a pseudo-element carrying `0 2px 8px` in the ink colour at 4% opacity (tinted, never pure black: `directives.md`, Section 4.4) fades its `opacity` from 0 to 1 over `200ms` (the shadow itself never animates). Buttons respond with `scale(0.98)` on `:active`.
- Staggered Reveals: Lists and grid items enter with a cascade delay (`animation-delay: calc(var(--index) * 80ms)`). Never mount everything at once.
- Background Ambient Motion: Optional. A single, very slow-moving radial gradient blob (`animation-duration: 20s+`, `opacity: 0.02-0.04`) drifting behind hero sections. Must be applied to a `position: fixed; pointer-events: none` layer. Never on scrolling containers. It moves on its own for more than 5 seconds, so it needs the visible pause control of Section 6.B, or stays static.
- Reduced motion: every animation above runs only under `prefers-reduced-motion: no-preference`; with motion off, elements show in their final state (Section 6.B).
- Performance: Animate exclusively via `transform` and `opacity`. No layout-triggering properties (`top`, `left`, `width`, `height`). Use `will-change: transform` sparingly and only on actively animating elements.

## 8. Execution Protocol

When tasked with writing frontend code (HTML, React, Tailwind, Vue) or designing a layout:

1. Establish the macro-whitespace first. Use massive vertical padding between sections (e.g., `py-24` or `py-32` in Tailwind).
2. Constrain the main typography content width to `max-w-4xl` or `max-w-5xl`.
3. Apply the custom typographic hierarchy and monochromatic color variables immediately.
4. Ensure every card and divider adheres strictly to the `1px solid #EAEAEA` rule. Inputs, selects, checkboxes and focus rings never do: they use the form control border of part 4.
5. Add scroll-entry animations to the major content blocks, as far as `MOTION_INTENSITY` allows (Section 7) and only under `prefers-reduced-motion: no-preference`.
6. Ensure sections have visual depth through imagery, ambient gradients, or subtle textures — no empty flat backgrounds.
7. Provide code that reflects this high-end, uncluttered, editorial aesthetic natively without requiring manual adjustments.
