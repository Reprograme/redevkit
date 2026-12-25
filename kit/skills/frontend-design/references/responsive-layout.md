# Frontend Design: Responsive Layout

> Part of the `frontend-design` skill. Read it when building layouts: modes, container
> queries, fluid type, touch targets, safe areas, reflow.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

**Frameworks.** In React, Next or Vue, wire these APIs as `{{SKILL:frontend-architecture}}` ›
"Platform APIs in frameworks" says (refs for imperative calls, per-instance IDs, typed
attributes, SSR guards, polyfills).

## Page Versus Component

- Page layout: mobile-first media queries (base styles for the smallest screen) at the
  breakpoints of `DESIGN.md` or [foundations](foundations.md) §3.E. Media queries also cover
  what a container cannot know: input (`pointer`, `hover`) and `prefers-*`.
- Components: container queries, so a card adapts wherever it is placed (Tailwind: `@container`
  and `@md:`, per `{{SKILL:tailwind-patterns}}`).
- Native mobile apps follow `{{SKILL:mobile-design}}`.

## Choose the Layout Mode

Per container, first match wins:

| Need | Use |
| --- | --- |
| One row or one column of items | Flexbox |
| Nested element aligns to grandparent tracks | Subgrid |
| Rows and columns (page shell, card grid) | Grid |
| Long prose in balanced columns | Multi-column |
| Items of varied height, packed | Multi-column (`columns: 3 15rem`, items `break-inside: avoid`); grid lanes (Limited, Safari only) only as an enhancement inside `@supports (display: grid-lanes)` |
| Overlay tethered to a trigger | Anchor positioning: `{{SKILLDIR:frontend-architecture}}/references/native-overlays.md` |

- Size with `fit-content`, `fr` and `minmax()` before fixed widths; reserve media space with
  `aspect-ratio`. Space with `gap`, not child margins.
- Never reorder interactive content with `order`, `*-reverse` or `grid-auto-flow: dense`: focus
  follows the DOM, not the picture (WCAG 2.4.3).
- Do not hide layout bugs with `overflow: hidden`; the gap under an image is `display: inline`,
  fixed by `display: block`.

### Flexbox

- `flex-wrap: wrap` whenever items may not fit; for rows of tags, add `flex-wrap: balance` after
  it (Limited, Chromium only; others keep `wrap`).
- Size items with `flex: 1 1 15rem`, never `flex-basis` plus `width`. Items with long unbroken
  text (URLs, code) need `min-inline-size: 0` to shrink.
- `align-items: safe center` keeps overflow reachable; it is Newly available (Safari 17.6), so
  declare `align-items: center` before it. Push an item to the end with
  `margin-inline-start: auto` (`justify-self` does nothing in flex).

### Grid and Subgrid

- Known columns: explicit tracks, `grid-template-areas` for page shells. Unknown count:
  `repeat(auto-fit, minmax(min(15rem, 100%), 1fr))` (`min()` avoids overflow when narrow)
  in a container with a definite width. `auto-fit` stretches items; `auto-fill` keeps empty
  tracks.
- Subgrid (Widely available) lines up titles and actions across cards; one axis only when the
  child count varies.

```css
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(15rem, 100%), 1fr));
  gap: var(--spacing-md);
}
.card {
  display: grid;
  grid-row: span 3;
  grid-template-rows: subgrid; /* title, body, action align across the row */
}
```

## Container Queries

Size queries and `cq*` units are Widely available.

- Declare the container on a wrapper (`container: card / inline-size`), named when containers
  nest. A query styles descendants, never the container itself.
- Containment ignores children: never make a content-sized element (inline-block, unsized flex
  item) an `inline-size` container.
- `container-type: size` only with a definite block size; never query height on an
  `inline-size` container.
- `cqi` with no container falls back to small viewport units.

```css
.product-list { container: products / inline-size; }
.product-card { display: grid; gap: var(--spacing-sm); }
@container products (inline-size > 40rem) {
  .product-card { grid-template-columns: 10rem 1fr; }
}
```

## Fluid Sizes and Viewport Units

- Text: `clamp()` with `rem` bounds, a preferred value that adds `rem` to `vw` or `cqi`, and a
  max of at most 2.5 × the min. `vw` and `cqi` do not grow with zoom; the 2.5 ratio lets zoom
  still reach 200% (WCAG 1.4.4). Never `vw` alone for text; spacing may use it.
- `DESIGN.md` records sizes in `px`; convert to `rem` (16px = 1rem) when mapping to CSS.
- Full height, never `100vh`: `min-block-size: 100svh` for heroes and pinned sections (it does
  not change as browser bars move); `100dvh` only for an app shell or panel that must fill the
  visible area at every moment. Never `100vw` for full width (it includes the scrollbar): use `100%`.

```css
.hero-title { font-size: clamp(2rem, 1rem + 4vw, 5rem); } /* 5 / 2 = 2.5 */
.card-title { font-size: clamp(1rem, 0.75rem + 2cqi, 2.5rem); }
```

## Input and Form Factor

### Targets

- Floor: every control at least 24 × 24 CSS px (WCAG 2.5.8, AA); links in sentences are exempt.
- Project target: the touch target `DESIGN.md` records (Accessibility, Layout or Components;
  default 44 × 44 when none) on `pointer: coarse`. 44 × 44 is WCAG 2.5.5 (AAA), not 2.5.8.
- Size the label that wraps a checkbox or radio. Icon buttons that must look small skip the
  minimum size and extend the hit area to the target with a pseudo-element that overlaps no
  other target and stays on screen.
- `min-*-size` does not apply to inline boxes: make links and labels `inline-flex`.
- `ux_audit.py` warns "Small targets (< 24px, WCAG 2.5.8 minimum)" for a button, link or form
  field with a literal `height`, `min-height`, `block-size` or `min-block-size` of 10 to 23px, or
  Tailwind `h-1` to `h-5` (4 to 20px), the floor above whatever the pointer. It does not check the
  project target on coarse pointers.

```css
:root { --target: 24px; }
@media (pointer: coarse) { :root { --target: 44px; } } /* DESIGN.md touch target */

:where(button:not(.icon-button), select, input:not([type="checkbox"], [type="radio"]), nav a,
  label:has(input[type="checkbox"], input[type="radio"])) {
  min-block-size: var(--target);
  min-inline-size: var(--target);
}
:where(nav a, label:has(input[type="checkbox"], input[type="radio"])) {
  display: inline-flex;
  align-items: center;
}
.icon-button { position: relative; } /* stays visually small; the hit area grows instead */
.icon-button::after {
  content: "";
  position: absolute;
  inset: min(0px, (100% - var(--target)) / 2); /* at least --target, centered */
}
```

### Notches and Fixed Bars

- With `viewport-fit=cover` in the viewport meta, pad fixed and edge UI by each inset:
  `padding-block-end: max(var(--spacing-sm), env(safe-area-inset-bottom, 0px))`. Insets are
  physical: pair `safe-area-inset-left`/`-right` with `padding-left`/`-right`, never with
  inline properties, which swap sides in right-to-left text.
- Set `scroll-padding-block-start` (or `-block-end`) on the scroller to at least a fixed bar's
  height plus its inset, so focused elements scroll clear of it (WCAG 2.4.11).

### Reflow and Overflow

- Nothing clipped or overflowing down to 320 CSS px wide (WCAG 1.4.10). Only 2D content (data
  tables, maps, diagrams) scrolls sideways, in its own container with `tabindex="0"`,
  `role="region"` and an accessible name.
- Never `overflow-x: hidden` or `clip` on `html` or `body`: fix the element that is too wide.
- No ellipsis on headings; no `overflow: hidden` parent clipping controls. Let nav bars and
  toolbars wrap.
- Scrollers: `overflow: auto` (not `scroll`), `scrollbar-gutter: stable` (Newly available,
  ignored elsewhere), nested ones contain overscroll on their own axis
  (`overscroll-behavior-x: contain` for a horizontal row: the shorthand traps page scroll).
  Scroll hints: [scroll-and-overflow](scroll-and-overflow.md).

```css
:where(img, video) { max-inline-size: 100%; block-size: auto; } /* reset layer, if any */
body { overflow-wrap: break-word; }
:where(a, code) { overflow-wrap: anywhere; } /* long unbroken strings only */
:where(nav ul, .toolbar) { flex-wrap: wrap; }
```

Line breaking and text boxes without fixed heights (WCAG 1.4.12):
[type-rendering](type-rendering.md). Icon-button names, OS text scale:
`{{SKILLDIR:frontend-architecture}}/references/accessibility.md`.

## States to Test

- 320 CSS px and 400% zoom: no page-level sideways scroll. At 500% zoom, every text is at least
  twice its size at 100% (fluid text grows less than the zoom factor).
- One component in a narrow and a wide container, same viewport.
- Coarse pointer: project target; fine: at least 24px.
- Phone with a notch, landscape: bars clear the insets; focus under a fixed bar scrolls clear.
- Tab order matches visual order.
