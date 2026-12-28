# Frontend Design: Scroll State and Overflow

> Part of the `frontend-design` skill. Read it when UI reacts to scroll state or overflow
> (sticky or shrinking header, progress bar, back-to-top, scroll hints, pull to reveal, slide
> effects), a box clips its overflow, or text must stay on one line. "Section N" refers to the
> section map in the skill's `SKILL.md`.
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

Scroll-driven animation rules (detection, declaration order, reduced motion, no `scroll`
listener, what `ux_audit.py` checks): [scroll-effects](scroll-effects.md).

| Feature | Support | Without it |
| --- | --- | --- |
| `scroll-state` queries (`stuck`, `scrollable`, `scrolled`) | Limited (Chromium only) | Default style, or observer class |
| Scroll-driven animations | Newly available | Static, or observer class |
| Container style queries | Newly available | Class set by script |
| `@property` | Newly available | Custom properties jump instead of animating |

## Scroll-State Queries and Sticky Headers

- `container-type: scroll-state`, always named: unnamed nested containers collide. Queries
  style descendants and the container's `::before` and `::after`, never the container.
  Always in `@supports`, over a default that works alone.
- Sticky header: the container is the `position: sticky` element
  (`container: bar / scroll-state`), not the scroller; style its children in
  `@container bar scroll-state(stuck: block-start)`.
- `scroll-padding-block-start` on the scroller (`html` for the page), at least the header
  height, keeps focused controls visible (WCAG 2.4.11).
- Resizing when stuck makes scroll anchoring oscillate: `overflow-anchor: none` on the sticky
  element's parent, never `:root` or `body`. Never resize bottom-stuck ones.
- Without support the header sticks unstyled: keep that legible. If an unstyled sticky header
  is worse than none, gate `position: sticky` itself in `@supports`. If the stuck style is
  essential, repeat it on `.is-stuck`, set by an `IntersectionObserver` (root: the scroller,
  `null` for the page; top `rootMargin` of minus the header's `top`) on a 1px sentinel right
  before the header: stuck when `!isIntersecting` and
  `boundingClientRect.top < rootBounds.top`. The header itself would read as stuck at scroll 0.

## Shrinking Header

Never animate `height` (Section 6.A).

- **Discrete**: a sticky header at the top of the page is `stuck` once the page scrolls, so
  `scroll-state(stuck: block-start)` can switch its children to a compact style. Its parent is
  `body` (no anchoring fix there): keep its layout size, change only `translate`, `scale`,
  colors and shadow.
- **Scroll-linked**: on `scroll(block root)` with a length range, `translate` the bar partly
  off-screen and `scale` the logo; links keep their size. The header is `sticky`, or `fixed`
  with content padded by its full height; `scroll-padding-block-start` matches that height.

```css
@keyframes tuck { to { translate: 0 -1rem; } }
@keyframes shrink { to { scale: 0.75; } }
@media (prefers-reduced-motion: no-preference) {
  @supports ((animation-timeline: scroll()) and (animation-range: 0% 100%)) {
    .site-header { animation: tuck auto linear both; }
    .site-header .logo {
      animation: shrink auto linear both;
      transform-origin: 0 50%; /* RTL: 100% 50% */
    }
    .site-header, .site-header .logo {
      animation-timeline: scroll(block root);
      animation-range: 0 6rem;
    }
  }
}
```

## Progress Bar and Slide Effects

- Progress: an empty `position: fixed` bar animates `scale: 0 1` to `1 1` on
  `scroll(root block)`, `transform-origin: 0 50%` (`100% 50%` in RTL). All its styles sit in
  the detection and `no-preference` blocks: no support, no bar. Decorative: no fallback; add
  `aria-hidden="true"` only if you put text or images in it.
- Carousel slides: one animation per slide on `view(inline)`, fill `both`, keyframes `0%`,
  `50%` (centered), `100%`; snapping, if used, takes `scroll-snap-align: center` so slides
  rest at `50%`. Decorative: no fallback. Scale, do not fade: text keeps full contrast. Focus,
  snapped highlight, carousel fit: [scroll-effects](scroll-effects.md).

## Back-to-Top and Scroll-Aware Controls

- The scroller is a `scroll-state` container; the control inside is `position: sticky` at the
  bottom and shows under `@container scroller scroll-state(scrollable: top)`. Pad the
  content's end so it never covers the last items. Without support it is always visible.
- A control that hides on scroll stays visible while it holds focus: Home on a focused
  back-to-top link never strands focus.
- **Hide-on-scroll header**: a top bar may hide while the user scrolls down and return on scroll
  up. A `scroll-state((scrolled: bottom) and (scrollable: top))` container query (Limited,
  Chromium only) on the root moves it with `translate`; without support the bar simply stays
  visible, never a scroll listener. The same focus rule applies: `:focus-within` keeps it
  visible while it holds keyboard focus.

```css
.scroller { container: scroller / scroll-state; }
@supports (container-type: scroll-state) {
  .back-to-top { visibility: hidden; opacity: 0; transition: visibility 0.2s, opacity 0.2s; }
  @container scroller scroll-state(scrollable: top) {
    .back-to-top { visibility: visible; opacity: 1; }
  }
  .back-to-top:focus-within { visibility: visible; opacity: 1; }
}
```

## Scrollability Hints

The first that applies: shadow when content must stay legible to the edge (running text, tables,
forms) or fixed chrome bounds the scroller; fade (mask) for rows of tabs or chips, non-solid
backgrounds or no visible edge; otherwise shadow when vertical, fade when horizontal.

- Visible scrollbar: hints optional, no contrast floor. Hidden scrollbar (only when another
  way to scroll exists, [color-theming](color-theming.md)): the only cue, so 3:1
  contrast (WCAG 1.4.11) and the whole fallback chain.
- **Shadows**, no extra markup, for block or single-column layouts: the scroller's
  `::before`/`::after` (`position: sticky` at each block edge, a small block size cancelled by
  an equal negative margin, `pointer-events: none`, `opacity: 0`) show under the scroller's
  `scroll-state(scrollable: block-start)` and `block-end` queries.
- **Fades**: mask the scroller with an opaque layer
  (`linear-gradient(black, black) no-clip subtract`) minus two gradient bands sized by
  `@property` lengths (unregistered, they jump) that animations on `scroll(self inline)`
  resize over the first and last `--fade-size` of scrolling. A single-gradient mask hides the
  focus outline. Match `scroll-padding-inline` to the fade; under `:dir(rtl)` flip gradient
  directions and band positions.
- **Fallbacks**: without `scroll-state`, shadows fade in on `animation-timeline: scroll()`
  (ranges `0 2rem`, and `calc(100% - 2rem) 100%` reversed). Without timelines: on a solid
  background, `local` cover gradients over `scroll` shadows; else an `IntersectionObserver`
  on the first and last child (root: scroller, `threshold: 1`, `rootMargin: "1px"`) toggles
  edge classes; when one child can outgrow the scroller, observe two added 1px sentinels
  instead (`<li aria-hidden="true">` in a list).
- These timelines change opacity, mask size or a flag, not position: they are state, not
  motion, and stay on under reduced motion. Still gate them in `@supports`: without timelines
  a `both` animation with no duration ends at once, its end state (shadows, start fade)
  sticks and overrides the fallback classes.

## Pull to Reveal

- The hidden bar (search, filters) comes first in the scroller, then the content with
  `scroll-initial-target: nearest` (Limited, Chromium only). `scroll-snap-type: y mandatory`
  on the scroller and `scroll-snap-align: start` on both children keep the bar from resting
  half shown.
- A visible button does the same with one click (WCAG 2.5.1), at least 24 by 24 CSS px
  (2.5.8), named after what it reveals, and moves focus into the bar.
- Fallback (default path) and other initial-target rules: [scroll-effects](scroll-effects.md),
  with `block: "start"` on the content.

## Overflow Clipping

- `overflow: clip` (Widely available) only cuts: unlike `hidden` it makes no scroll container,
  so script cannot scroll it and sticky descendants keep the outer scroller. It can clip one
  axis while the other stays `visible`. Never on a box that must scroll.
- `overflow-clip-margin` (Limited) works only with `overflow: clip`: a length lets child shadows
  and focus rings paint past the edge. Detect the exact value form you use; without it the
  shadows are cut, so reserve padding where they matter.

```css
.card-row { overflow: clip; }
@supports (overflow-clip-margin: 0.75rem) {
  .card-row { overflow-clip-margin: 0.75rem; }
}
```

## Single-Line Overflow

- Truncate visually only: the full string stays in the DOM (accessible name, find in page,
  copy). `overflow: hidden`, not `clip`: only `hidden` makes the scroll container that fade,
  reveal and detection need (Overflow Clipping, above).
- Flex or grid: `min-inline-size: 0` on the item when a descendant truncates. Tables:
  `table-layout: fixed` and a table inline size. Items in a clipping row: `outline-offset: -2px`.
- Keep the end: `<span class="file"><span>report-v2</span>.pdf</span>`,
  `display: flex; white-space: nowrap` outside, the ellipsis inside, no whitespace before the
  extension.
- Short variant: both strings, switched by a container query on a wrapper (not a `<td>`); the
  short one `aria-hidden="true"` and `user-select: none`, the long one visually hidden, not
  `display: none`. Fade variant: the hints' mask, its band sized by the flag below; the reveal
  shrinks its registered `--fade-size` to 0 in step, or the end stays faded.
- Reveal on `:hover` and `:focus-visible`, never hover alone; touch needs another route (the
  selected item never truncates). Grids, tables, tabs: scroll the text in its box (below).
  Chips: grow to `max-content` with `interpolate-size: allow-keywords` (Limited), else to a
  length just above the longest text. Extra information, or text too long to scroll: a tooltip
  (`{{SKILLDIR:frontend-architecture}}/references/native-overlays.md`), `aria-hidden="true"`
  if it only repeats the label. Never `title` alone.
- Detect truncation with the flag, not `scroll-state(scrollable)` (the spec excludes
  `overflow: hidden`). Another animation on `.label` joins its `animation` list, never
  replaces it. Script, or no scroll timelines or style queries: a `ResizeObserver`, run
  without a support check, toggles `.truncated` (`--truncated: 1` for the fade) when
  `scrollWidth > clientWidth` (re-run it when the text changes); repeat the reveal rule for
  `.label.truncated`, since style queries are Newly available.
- Reduced motion keeps the reveal and drops only its transition: the end shows at once.
- The reveal transitions `margin-inline-start` because `translate` percentages measure the text,
  not the box: a recorded layout exception (Section 6.A in
  [motion-performance](motion-performance.md)). The transition sits only on the revealed
  state, so leaving hover or focus snaps the text back behind the ellipsis at once.

```css
@property --truncated { syntax: "<integer>"; inherits: false; initial-value: 0; }
@keyframes truncated { from, to { --truncated: 1; } }
.label { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

@supports ((animation-timeline: scroll()) and (animation-range: 0% 100%)) {
  .label { animation: truncated auto linear both; animation-timeline: scroll(self inline); }
}

.label:is(:hover, :focus-visible) { text-overflow: clip; }
@container style(--truncated: 1) {
  .label:is(:hover, :focus-visible) > span {
    display: inline-block;
    margin-inline-start: 100%;
    translate: calc(1px - 100%); /* RTL: calc(100% - 1px) */
  }
}
@media (prefers-reduced-motion: no-preference) {
  .label:is(:hover, :focus-visible) > span {
    transition: margin-inline-start 2s ease-in, translate 2s ease-in;
  }
}
```

## States to Test

- No `scroll-state`: header sticks legibly, back-to-top visible, hints fall back. No scroll
  timelines: no hint stuck on, truncation still flagged.
- Keyboard: focus never under the sticky header; truncated text reveals on focus. RTL flips
  fades, progress and reveal. Use a real browser.
