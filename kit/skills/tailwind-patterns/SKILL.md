---
name: tailwind-patterns
description: Tailwind CSS v4 patterns - theme tokens, container queries, dark mode, layout. Use when styling with Tailwind.
paths: "**/*.css, **/*.html, **/*.jsx, **/*.tsx, **/*.vue, **/*.svelte"
---

# Tailwind CSS Patterns (v4)

> Modern utility-first CSS with CSS-native configuration.
> Design tokens come from `DESIGN.md` at the project root (the design source of truth): map
> its colors and type into `@theme` and its named spacing into `:root` (Section 2) instead of
> inventing values.

---

## 1. Tailwind v4 Architecture

### What Changed from v3

| v3 (Legacy) | v4 (Current) |
|-------------|--------------|
| `tailwind.config.js` | CSS-based `@theme` directive |
| `tailwindcss` as the PostCSS plugin | `@tailwindcss/vite`, `@tailwindcss/turbopack` (Next.js with Turbopack) or `@tailwindcss/postcss`, on the Oxide engine (full builds ~5x, incremental >100x) |
| JIT mode | Native, always-on |
| Plugin system | CSS-native features |
| `@apply` directive | Still works, discouraged; CSS Modules and Vue, Svelte or Astro `<style>` blocks need `@reference "<path to the main CSS file>";` first |

### v4 Core Concepts

| Concept | Description |
|---------|-------------|
| **CSS-first** | Configuration in CSS, not JavaScript |
| **Oxide Engine** | Rust-based compiler, much faster |
| **Native Nesting** | CSS nesting without PostCSS |
| **CSS Variables** | All tokens exposed as `--*` vars |

---

## 2. CSS-Based Configuration

### Theme Definition

```css
@theme {
  /* Colors - use semantic names */
  --color-primary: oklch(0.7 0.15 250); /* DESIGN.md colors.primary */
  --color-surface: oklch(0.98 0 0);
  --color-surface-dark: oklch(0.15 0 0);
  
  /* Typography */
  --font-sans: 'Geist', system-ui, sans-serif; /* the DESIGN.md font */
  --font-mono: 'JetBrains Mono', monospace;
}

/* DESIGN.md spacing: outside @theme, used as p-(--spacing-md), gap-(--spacing-sm) */
:root {
  --spacing-xs: 0.25rem;
  --spacing-sm: 0.5rem;
  --spacing-md: 1rem;
  --spacing-lg: 2rem;
}
```

Never put `--spacing-xs` to `--spacing-xl` in `@theme`: width utilities read `--spacing-*` before
`--container-*`, so `max-w-md` would drop from 28rem to 1rem (`w-md`, `min-w-lg` and `basis-md`
too). A named spacing token inside `@theme` needs a name the container scale does not use
(`--spacing-gutter` gives `p-gutter`).

### When to Extend vs Override

| Action | Use When |
|--------|----------|
| **Extend** | Adding new values alongside defaults |
| **Override** | Replacing default scale entirely |
| **Semantic tokens** | Project-specific naming (primary, surface) |

---

## 3. Container Queries (v4 Native)

### Breakpoint vs Container

| Type | Responds To |
|------|-------------|
| **Breakpoint** (`md:`) | Viewport width |
| **Container** (`@container`) | Parent element width |

### Container Query Usage

| Pattern | Classes |
|---------|---------|
| Define container | `@container` on parent |
| Container breakpoint | `@sm:`, `@md:`, `@lg:` on children |
| Named containers | `@container/card` for specificity |

### When to Use

| Scenario | Use |
|----------|-----|
| Page-level layouts | Viewport breakpoints |
| Component-level responsive | Container queries |
| Reusable components | Container queries (context-independent) |

---

## 4. Responsive Design

### Breakpoint System

| Prefix | Min Width | Target |
|--------|-----------|--------|
| (none) | 0px | Mobile-first base |
| `sm:` | 640px | Large phone / small tablet |
| `md:` | 768px | Tablet |
| `lg:` | 1024px | Laptop |
| `xl:` | 1280px | Desktop |
| `2xl:` | 1536px | Large desktop |

### Mobile-First Principle

1. Write mobile styles first (no prefix)
2. Add larger screen overrides with prefixes
3. Example: `w-full md:w-1/2 lg:w-1/3`

### Platform Feature Variants

Native CSS behind these: `{{SKILLDIR:frontend-design}}/references/modern-css.md` and
`{{SKILLDIR:frontend-design}}/references/responsive-layout.md`. Confirm each variant in the
installed Tailwind version.

| Platform feature | Tailwind v4 |
| --- | --- |
| Container size queries | `@container` or `@container/name` on the parent; `@sm:`, `@max-md:`, `@md/name:` on descendants. The variant never styles the `@container` element itself |
| `@supports` | `supports-[display:grid]:`; negation `not-supports-[display:grid]:` (confirm in the installed version) |
| Reduced motion | `motion-safe:` on every decorative `animate-*` and moving transition; `motion-reduce:` for the reduced alternative. Activity indicators (`animate-spin`) never stop: under `motion-reduce:` they spin slower |
| Forced colors | `forced-colors:` with system colors only (`{{SKILLDIR:frontend-design}}/references/color-theming.md`) |
| More contrast | `contrast-more:` (and `contrast-less:`) |
| `:user-invalid` / `:user-valid` | `user-invalid:`, `user-valid:` (v4.1+, confirm in the installed version; otherwise `[&:user-invalid]:`) |

---

## 5. Dark Mode

### Configuration Strategies

Tailwind v4 has no `darkMode` config key: `dark:` follows `prefers-color-scheme` by default,
and `@custom-variant dark (...)` in the CSS replaces it.

| Method | Behavior | Use When |
|--------|----------|----------|
| Default (no config) | Follows system preference (media query) | No user control |
| `@custom-variant dark (&:where(.dark, .dark *));` | `.dark` class toggles | Only when the server renders the class; a client toggle uses the meta variant below |
| `@custom-variant dark (&:where([data-theme=dark], [data-theme=dark] *));` | Custom selector or attribute | Complex theming, set on the server |

### Dark Mode Pattern

| Element | Light | Dark |
|---------|-------|------|
| Background | `bg-zinc-50` | `dark:bg-zinc-900` |
| Text | `text-zinc-900` | `dark:text-zinc-100` |
| Borders | `border-zinc-200` | `dark:border-zinc-700` |

A recorded single-mode design (Section 6.C of `{{SKILL:frontend-design}}`) declares only its scheme
and needs no `dark:` variant. Otherwise, whatever the strategy, add `<meta name="color-scheme" content="light dark">` and keep
`color-scheme` in step with the `dark:` colors, so native controls and scrollbars match:

- **No toggle:** the default (media query) strategy and `color-scheme: light dark` on the root. The page
  follows the system, with or without JavaScript.
- **With a toggle:** follow the meta model of
  `{{SKILLDIR:frontend-design}}/references/color-theming.md` › Theme Toggle (the toggle writes
  the meta, CSS maps it back) and key `dark:` on the same state with a custom variant. A `.dark`
  class set only by script leaves a visitor without JavaScript on a dark OS with light utilities
  on a dark canvas. The block form of `@custom-variant` takes one `@slot` per branch (checked on
  Tailwind 4.3, which emits both selectors). Each selector lists `:root` itself and its
  descendants, so `dark:` also applies on `<html>` (a bare `:root:has(...) *` skips it):

```css
@custom-variant dark {
  &:where(
    :root:has(> head > meta[name="color-scheme"][content="dark"]),
    :root:has(> head > meta[name="color-scheme"][content="dark"]) *
  ) {
    @slot;
  }
  @media (prefers-color-scheme: dark) {
    &:where(
      :root:not(:has(> head > meta[name="color-scheme"][content="light"])),
      :root:not(:has(> head > meta[name="color-scheme"][content="light"])) *
    ) {
      @slot;
    }
  }
}
```

---

## 6. Modern Layout Patterns

### Flexbox Patterns

| Pattern | Classes |
|---------|---------|
| Center (both axes) | `flex items-center justify-center` |
| Vertical stack | `flex flex-col gap-4` |
| Horizontal row | `flex gap-4` |
| Space between | `flex justify-between items-center` |
| Wrap grid | `flex flex-wrap gap-4` |

### Grid Patterns

| Pattern | Classes |
|---------|---------|
| Auto-fit responsive | `grid grid-cols-[repeat(auto-fit,minmax(min(15rem,100%),1fr))]` |
| Asymmetric (Bento) | `grid grid-cols-3 grid-rows-2` with spans |
| Sidebar layout | `grid grid-cols-[auto_1fr]` |

> **Note:** Use a Bento grid only when the content is a set of unequal items (one cell per
> item, no empty cells); otherwise the layout comes from `DESIGN.md`. Bento as the reflex
> layout for landing pages is a cliché (rules: Section 4.7 of `{{SKILL:frontend-design}}`).

---

## 7. Modern Color System

### OKLCH vs RGB/HSL

| Format | Advantage |
|--------|-----------|
| **OKLCH** | Perceptually uniform, better for design |
| **HSL** | Intuitive hue/saturation |
| **RGB** | Legacy compatibility |

### Color Token Architecture

| Layer | Example | Purpose |
|-------|---------|---------|
| **Primitive** | `--blue-500` | Raw color values |
| **Semantic** | `--color-primary` | Purpose-based naming |
| **Component** | `--button-bg` | Component-specific |

---

## 8. Typography System

### Font Stack Pattern

The families come from `DESIGN.md`. `Inter` is discouraged as the default sans (the exceptions
are in Section 4.1 of `{{SKILL:frontend-design}}`). Examples, each with a fallback:

| Type | Example |
|------|---------|
| Sans | `'Geist', system-ui, sans-serif` |
| Mono | `'JetBrains Mono', 'Fira Code', monospace` |
| Display | `'Cabinet Grotesk', 'Outfit', sans-serif` |

### Type Scale

| Class | Size | Use |
|-------|------|-----|
| `text-xs` | 0.75rem | Labels, captions |
| `text-sm` | 0.875rem | Secondary text |
| `text-base` | 1rem | Body text |
| `text-lg` | 1.125rem | Lead text |
| `text-xl`+ | 1.25rem+ | Headings |

---

## 9. Animation & Transitions

### Built-in Animations

| Class | Effect |
|-------|--------|
| `animate-spin` | Continuous rotation |
| `animate-ping` | Attention pulse |
| `animate-pulse` | Subtle opacity pulse |
| `animate-bounce` | Bouncing effect |

Write each as `motion-safe:animate-*`, except `animate-spin` on an activity indicator, which slows
down instead of stopping: `animate-spin motion-reduce:animate-[spin_3s_linear_infinite]` (row
Reduced motion in Section 4). A loop that runs more
than 5 seconds beside other content needs a pause control (Section 6.B of
`{{SKILL:frontend-design}}`).

### Transition Patterns

| Pattern | Classes |
|---------|---------|
| Transform and opacity | `motion-safe:transition-[transform,translate,scale,rotate,opacity] duration-200` (v4 `scale-*`, `rotate-*`, `translate-*` set the individual properties) |
| Specific | `transition-colors duration-150` |
| With easing | `ease-out` or `ease-in-out` |
| Hover effect | `motion-safe:hover:scale-105 motion-safe:transition-transform` |

---

## 10. Component Extraction

### When to Extract

| Signal | Action |
|--------|--------|
| Same class combo 3+ times | Extract component |
| Complex state variants | Extract component |
| Design system element | Extract + document |

### Extraction Methods

| Method | Use When |
|--------|----------|
| **React/Vue component** | Dynamic, JS needed |
| **@apply in CSS** | Sparingly — only when a component layer isn't available |
| **Design tokens** | Reusable values |

---

## 11. Anti-Patterns

| Don't | Do |
|-------|-----|
| Arbitrary values everywhere | Use design system scale |
| `!important` | Fix specificity properly |
| Inline `style=` | Use utilities |
| Duplicate long class lists | Extract component |
| Mix v3 config with v4 | Migrate fully to CSS-first |
| Use `@apply` heavily | Prefer components |

---

## 12. Performance Principles

| Principle | Implementation |
|-----------|----------------|
| **Purge unused** | Automatic in v4 |
| **Avoid dynamism** | No template string classes |
| **Use Oxide** | Default in v4 (full builds ~5x, incremental >100x) |
| **Cache builds** | CI/CD caching |

---

> **Remember:** Tailwind v4 is CSS-first. Embrace CSS variables, container queries, and native features. The config file is now optional.
