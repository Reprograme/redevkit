# Frontend Design: Design Systems, Defaults and Dial Definitions

> Part of the `frontend-design` skill. "Section N" refers to the section map in the skill's
> `SKILL.md`, which says which reference holds each section.

## 2. BRIEF → DESIGN SYSTEM MAP

Once you have the design read (Section 0) and dials (Section 1), pick the right foundation. Do not invent CSS for things that have an official package. Do not pretend an aesthetic trend is an official system.

### 2.A When to reach for a real design system (use official packages)

| Brief reads as… | Reach for | Why |
|---|---|---|
| Microsoft / enterprise SaaS / dashboards | `@fluentui/react-components` or `@fluentui/web-components` | Official Fluent UI, Microsoft tokens, accessibility done |
| Google-ish UI, Material-flavored product | `@material/web` + Material 3 tokens | Official, theme-able via Material Theming; maintenance mode (no new components planned) |
| IBM-style B2B / enterprise analytics | `@carbon/react` + `@carbon/styles` | Official Carbon, mature data-density patterns |
| Shopify app surfaces | Polaris web components (`polaris.js`) | Required for Shopify admin UI; Polaris React is deprecated |
| Atlassian / Jira-style product | `@atlaskit/*` + `@atlaskit/tokens` | Official Atlassian DS |
| GitHub-style devtool / community page | `@primer/react-brand` (marketing) or `@primer/css` | Official Primer; `@primer/css` is in maintenance mode (existing utility classes only) |
| Public-sector UK service | `govuk-frontend` | Legally / regulatorily expected |
| US public-sector / trust-first | `@uswds/uswds` | Same |
| Fast local-business / agency MVP | Bootstrap 5.3 | Boring, fast, works |
| Modern accessible React foundation | `@radix-ui/themes` | Primitives + polished theme |
| Modern SaaS where you own the components | shadcn/ui (`npx shadcn@<version> add ...`) | You own the code, easy to customise; never ship default state |
| Tailwind-based modern SaaS / AI marketing | Tailwind v4 utilities + `dark:` variant | Default for indie + small team builds |

**Honesty rule:** if the brief reads as one of the systems above, the **official** package is the right choice: record it in `DESIGN.md` and the plan, and install it only when `plan.md` or `tasks.md` lists it (otherwise return it to the caller as a recommendation). Do not recreate its CSS by hand. Do not import a system's tokens but then override 90% of them.

**One system per project.** Do not mix Fluent React with Carbon in the same tree. Do not import shadcn/ui components into a Material 3 app.

### 2.B When the brief is an aesthetic, not a system

For these directions, there is **no single official package**. Build with native CSS + Tailwind + a maintained component library. Be honest in code comments about what is borrowed inspiration vs. official material.

| Aesthetic | Honest implementation |
|---|---|
| Glassmorphism / "frosted glass" | `backdrop-filter`, layered borders, highlight overlays. Provide solid-fill fallback for `prefers-reduced-transparency`. |
| Bento (Apple-style tile grids) | CSS Grid with mixed cell sizes. No single library owns this. |
| Brutalism | Native CSS, monospace, raw borders. No library. |
| Editorial / magazine | Serif type, asymmetric grid, generous whitespace. No library. |
| Dark tech / hacker | Mono + accent neon, terminal motifs. No library. |
| Aurora / mesh gradients | SVG or layered radial gradients. No library. |
| Kinetic typography | Native CSS animations, scroll-driven animations, GSAP for hijacks. No library. |
| **Apple Liquid Glass** | Apple documents this for Apple platforms only. **There is no official `liquid-glass.css`.** Web implementations are approximations using `backdrop-filter` + layered borders + highlights. Label clearly as approximation. |

## 3. DEFAULT ARCHITECTURE & CONVENTIONS

Unless the design read picks a real design system (Section 2.A), these are the defaults:

### 3.A Stack

- **Framework:** React or Next.js. Default to Server Components (RSC).
  - **RSC SAFETY:** Global state works ONLY in Client Components. In Next.js, wrap providers in a `"use client"` component.
  - **INTERACTIVITY ISOLATION:** Any component using Motion, scroll listeners, or pointer physics MUST be an isolated leaf with `'use client'` at the top. Server Components render static layouts only.
- **Styling:** **Tailwind v4** (default). Tailwind v3 only if the existing project demands it.
  - For v4: do NOT use `tailwindcss` plugin in `postcss.config.js`. Use the integration of the bundler: `@tailwindcss/turbopack` in `turbopack.rules` for Next.js with Turbopack (what `create-next-app` sets up), `@tailwindcss/vite` for Vite, `@tailwindcss/postcss` for webpack, Rspack and other PostCSS builds. Keep the one an existing project already has.
- **Animation:** **Motion** when `DESIGN.md` or `plan.md` lists it (Section 5); otherwise the native platform path. Motion is the library formerly known as Framer Motion. Import from `motion/react` (`import { motion } from "motion/react"`). The `framer-motion` package still works as a legacy alias - prefer `motion/react` in new code.
- **Fonts:** Always use `next/font` (Next.js) or self-host with `@font-face` + `font-display: swap`. Never link Google Fonts via `<link>` in production. The swap jump shrinks with a fallback `@font-face` tuned with `size-adjust`, or a numeric `font-size-adjust` ([type-rendering](type-rendering.md)).

### 3.B State

- Local `useState` / `useReducer` for isolated UI.
- Global state ONLY for deep prop-drilling avoidance - Zustand, Jotai, or React context.
- **NEVER** use `useState` to track continuous values driven by user input (mouse position, scroll progress, pointer physics, magnetic hover). With Motion in the plan, use its `useMotionValue` / `useTransform` / `useScroll`; without it, CSS scroll-driven animations or custom properties written from the handler ([platform-motion](platform-motion.md) › Pointer Spotlight). `useState` re-renders the React tree on every change and collapses on mobile.

### 3.C Icons

- **Allowed libraries (priority order):** `@phosphor-icons/react`, `@hugeicons/react` with `@hugeicons/core-free-icons`, `@radix-ui/react-icons`, `@tabler/icons-react`.
- **Phosphor in a Server Component:** import from `@phosphor-icons/react/ssr` (`import { TrashIcon } from "@phosphor-icons/react/ssr"`). The main entry calls `createContext`, and `next build` fails with `createContext is not a function`: do not answer that with `'use client'` on the page. The `/ssr` icons do not read `IconContext`: pass `weight` and `size` on each icon.
- **Discouraged:** `lucide-react`. Acceptable only when the user explicitly asks for it or the project already depends on it.
- **NEVER hand-roll SVG icons.** If a glyph is missing, compose from primitives of the installed library or return the gap (a second library is installed only when `plan.md` or `tasks.md` lists it) - do not draw icon paths from scratch.
- **One family per project.** Do not mix Phosphor with Lucide in the same component tree.
- **Standardize the stroke globally:** one `weight` in Phosphor (e.g. `regular`), one `strokeWidth` (e.g. `1.5` or `2`) where the library has that prop.
- **Icon accessibility.** A decorative icon next to a text label is hidden from assistive
  technology (`aria-hidden="true"`; check whether the library already sets it). An icon-only
  control gets its accessible name on the control (`aria-label="Delete item"` on the
  `<button>`), never from the icon alone. A standalone informative icon gets `role="img"` and a
  label. Icons keep at least 3:1 contrast against their background in both color schemes (WCAG
  1.4.11), follow `currentColor` so they survive `forced-colors: active`, and keep their size
  inside flex layouts (`flex: none`) so a long label cannot squeeze them away.

### 3.D Emoji Policy

Discouraged by default in code, markup, and visible text. Replace symbols with icon-library glyphs. **Override:** allow emojis only when the user explicitly asks for a playful / chat-style / social-native vibe - and even then use them sparingly with intent.

### 3.E Responsiveness & Layout Mechanics

- Standardize breakpoints (`sm 640`, `md 768`, `lg 1024`, `xl 1280`, `2xl 1536`).
- Contain page layouts using `max-w-[1400px] mx-auto` or `max-w-7xl`.
- **Viewport Stability:** NEVER use `h-screen` for full-height Hero sections (`100vh` runs under the mobile browser bars). Use `min-h-svh`, which stays the same while the bars move. `dvh` resizes with them: keep it for an app shell or panel that must fill the visible area, never for a hero or a pinned section.
- **Grid over Flex-Math:** NEVER use complex flexbox percentage math (`w-[calc(33%-1rem)]`). ALWAYS use CSS Grid (`grid grid-cols-1 md:grid-cols-[2fr_1fr] gap-6`).

### 3.F Dependency Verification (mandatory)

Before importing ANY 3rd-party library, check `package.json`. If the package is missing, install it only when `plan.md` or `tasks.md` lists it; otherwise return the gap with the install command as a recommendation. **Never** assume a library exists.

## 7. DIAL DEFINITIONS (Technical Reference)

### DESIGN_VARIANCE (Level 1-10)

- **1-3 (Predictable):** Symmetrical CSS Grid (12-col, equal fr-units), equal paddings, centered alignment.
- **4-7 (Offset):** `margin-top: -2rem` overlaps, varied image aspect ratios (4:3 next to 16:9), left-aligned headers over center-aligned data.
- **8-10 (Asymmetric):** Masonry layouts, CSS Grid with fractional units (`grid-template-columns: 2fr 1fr 1fr`), massive empty zones (`padding-left: 20vw`).
- **MOBILE OVERRIDE:** For levels 4-10, asymmetric layouts above `md:` MUST collapse to strict single-column (`w-full`, `px-4`, `py-8`) on viewports `< 768px`.

### MOTION_INTENSITY (Level 1-10)

- **1-3 (Static):** No automatic animations. CSS `:hover`, `:active` and `:focus-visible` states only. Reduced motion is honored at every level, this one included (Section 6.B).
- **4-7 (Fluid CSS):** `transition-property: transform, translate, scale, rotate, opacity` with `transition-duration: 0.3s` and `transition-timing-function: cubic-bezier(0.16, 1, 0.3, 1)` (the individual properties are what Tailwind v4 `translate-*`, `scale-*` and `rotate-*` set; never `transition: all`, which also animates layout properties). `animation-delay` cascades for load-ins. Focus on `transform` and `opacity`.
- **8-10 (Advanced Choreography):** Complex scroll-triggered reveals, parallax, scroll-driven animation (CSS `animation-timeline` or GSAP ScrollTrigger). Use Motion hooks. **Never a `scroll` listener for a visual effect** - a hard ban (the only listener allowed is the passive `scrollend` fallback of Section 5.D). See Section 5.D for the allowed alternatives.

### VISUAL_DENSITY (Level 1-10)

- **1-3 (Art Gallery):** Lots of white space. Huge section gaps (`py-32` to `py-48`; the top of the hero keeps its `pt-24` cap, Section 4.7). Expensive, clean.
- **4-7 (Daily App):** Standard web app spacing (`py-16` to `py-24`).
- **8-10 (Cockpit):** Tight paddings. No card boxes; 1px lines separate data. Mandatory: `font-mono` for all numbers.
