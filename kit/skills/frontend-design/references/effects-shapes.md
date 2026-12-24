# Frontend Design: Effects and Shapes

> Part of the `frontend-design` skill. Read it when you add gradients, patterns, blends, masks,
> cutouts, shaped borders, textures, teaser fades or overflow clipping. "Section N" refers to
> the section map in the skill's `SKILL.md`.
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

## Depth, Blends and Gradients

- Soft depth: layered shadows tinted to the background hue (Section 4.4 in
  [directives](directives.md)); `filter: drop-shadow()` for non-rectangular shapes.
- Contain `mix-blend-mode` with `isolation: isolate` on the parent; `background-blend-mode`
  only blends the element's own background layers and needs none.
- Name the interpolation space: `in oklab` by default; `in oklch` only between two distinct
  saturated hues (it can leave the gamut); never for neutrals or alpha fades; `in srgb` only with
  a reason. Mixing rules: [color-theming](color-theming.md).
- Gradient interpolation spaces are Widely available: write them inline. Only when `tech.md`
  targets older browsers, declare the gradient without the space and repeat it with the space
  inside `@supports (background: linear-gradient(in oklab, red, blue))`.

```css
.hero { background: linear-gradient(to bottom in oklab, var(--accent), var(--surface)); }
```

- Patterns: gradients with hard stops beat images (they read tokens); a stop at `0` snaps to the
  previous one: `repeating-linear-gradient(-45deg, var(--stripe) 0 1em, var(--surface) 0 2em)`.
- A gradient chart (a `conic-gradient` pie) is invisible to assistive tech: show the value as
  text or add a `<table>`.
- Text and icons over a gradient or pattern: contrast against every stop
  ([color-theming](color-theming.md)).
- Grain lives on a fixed `pointer-events: none` pseudo-element (Section 6.E in
  [motion-performance](motion-performance.md)).

## Masks

Masks are Widely available: write unprefixed `mask-*`, adding `-webkit-` copies only when
`tech.md` targets older browsers. Content must read without the mask (unsupported: a plain
rectangle).

| Source | Default mode | Effect |
| --- | --- | --- |
| Inline SVG `<mask>` | luminance | White shows, black hides, gray is partial |
| Image file or CSS gradient | alpha | Opaque shows, transparent hides |

`mask-mode` on the masked element, or `mask-type="alpha"` on the `<mask>`, overrides the mode.

- Organic shapes (brush strokes, soft edges): `mask-image: url(shape.svg)` with `mask-size:
  cover; mask-repeat: no-repeat`, or an inline `<mask maskContentUnits="objectBoundingBox">`
  whose 0 to 1 coordinates scale with the element. Hard geometric edges need only `clip-path`.
- A geometric mask is not an icon: icons stay library glyphs (Section 3.C in
  [foundations](foundations.md)); never build icons from masks.
- Cutouts: never mask the element that holds text. Mask an empty sibling with the same
  background and put `filter: drop-shadow()` on the parent to shadow the union.
- Textures (grunge, paper): a repeating image as `mask-image` with `mask-repeat: repeat` wears
  the content itself; keep text legible through it.

```css
.ticket { display: flex; filter: drop-shadow(0 0.5rem 1rem var(--shadow-tint)); }
.ticket-body, .ticket-notch { background: var(--surface-elevated); }
.ticket-notch {
  inline-size: 3rem;
  mask-image: radial-gradient(circle at 100% 50%, transparent 1rem, black calc(1rem + 1px));
}
```

## Border Shapes and Outlines

Shaped decorations around text, beyond the native `text-decoration` of
[type-rendering](type-rendering.md) › Decorations:

- A squiggle needs a pseudo-element with `border-shape` (Limited, Chromium only) inside
  `@supports (border-shape: circle(50%))`, a straight `border-block-end` as fallback. Draw it on
  with a `clip-path` transition on the pseudo-element, only under `no-preference` (otherwise
  fully drawn).
- Outlines around text: `corner-shape` (Limited) with `border-radius` for beveled or notched
  corners (falls back to round; the Shape Consistency Lock of Section 4.4 holds). A gradient
  ring with `background-clip: border-area` (Newly available) goes inside `@supports`, over a
  fallback with a transparent border and two layers: `linear-gradient(var(--surface) 0 100%)` on
  `padding-box` on top of the gradient on `border-box`.
- A meaningful `border-shape` (tag, arrow) needs a `clip-path` polygon fallback: an `evenodd`
  ring on a pseudo-element, or the polygon on the element for a filled shape. A `clip-path` on
  the focusable element also clips its focus ring and `box-shadow`: draw the ring on an unclipped
  parent (`.wrap:has(> :focus-visible) { outline: 2px solid var(--focus); }`) or inside the shape
  (a negative `outline-offset`). A color change alone disappears in forced colors.

## Teaser Fade

For content cut at the source (an excerpt before a paywall), fade the end with a mask, not an
overlay, sized in `lh` (Widely available) rather than `%`, which grows with the content. Scroll
hints: [scroll-and-overflow](scroll-and-overflow.md); a few lines with an ellipsis:
`-webkit-line-clamp`.

```css
.teaser { mask-image: linear-gradient(to top, transparent, black 3lh); }
```

- Faded content stays in the DOM, accessibility tree and find-in-page: no links or controls in
  the faded part; the call to action follows the masked element.
- Cut by CSS: `max-block-size` with `overflow: clip`. Vertical writing: set the gradient
  direction through a custom property.
- Paywall blur (optional): `backdrop-filter` (Newly available; without it the text only fades)
  on a parent's `::after`, never inside the masked element. Small radius (about 0.1em), bleed at
  least twice the radius past the text sides and end, blur a shorter span than the fade (5lh
  against 9lh) and ramp it in with a mask on the `::after` too. No SVG filter in
  `backdrop-filter`: Safari and Firefox ignore it.

## Overflow Clipping

`overflow: clip` and `overflow-clip-margin`: [scroll-and-overflow](scroll-and-overflow.md) ›
Overflow Clipping.

## States to Test

- Masks, blends and `backdrop-filter` unsupported: content still reads.
- Forced colors: gradients and shadows vanish, borders keep the shape.
- Keyboard focus inside clipped or masked boxes stays visible.
