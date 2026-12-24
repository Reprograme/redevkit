# Frontend Design: Platform Motion

> Part of the `frontend-design` skill. Read it when you animate UI with native CSS instead of a
> motion library. "Section N" refers to the section map in the skill's `SKILL.md`.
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

## Library or Platform, and How Much

- Motion or GSAP listed in `DESIGN.md` or `plan.md`: use it
  ([motion-performance](motion-performance.md)); otherwise prefer this dependency-free path.
  Between documents (MPA, Astro) only [view-transitions](view-transitions.md) animate.
  Scroll-driven effects: [scroll-effects](scroll-effects.md).
- `MOTION_INTENSITY` sets how much moves and Section 5 requires a motive for each animation.
  Add no motion beyond what the dial and the brief call for; at 1-3 (Section 7), only hover,
  press and focus states animate.

## Rules for Every Animation

- Reduced motion, pause control, flashes, final state: Section 6.B in
  [motion-performance](motion-performance.md). In native CSS, motion that `reduce` removes is
  opted in under `no-preference`; a `reduce` block only adjusts parameters (a slower spinner).
  Color, background and short opacity fades stay. A Pause/Play label switch takes no
  `aria-pressed`.
- **Compositor first**: transforms and `opacity`. Exceptions: Collapse and Expand, Tab
  Underline, and the others recorded in Section 6.A.
- `clip-path` and `mask-image` clip a focusable element's own focus ring: draw it on a parent.
- `transitionend` and `animationend` never fire for an animation that does not run: go on when
  `el.getAnimations()` is empty.

## Entry and Exit

- `@starting-style` holds the values to transition **from** on first render or when `display`
  leaves `none`. Write it at the top level of the stylesheet (inside `@media` is fine), after
  the rule it overrides: same specificity, so source order decides. The exit is the transition
  to the hidden state.
- Exit to `display: none`: list `display` and write `transition-behavior: allow-discrete` as
  its own declaration after the shorthand (inside it, older browsers drop the `transition`).
- Removing a node: set `hidden`, await every `finished` of `el.getAnimations()` with
  `Promise.allSettled` (a cancelled animation rejects it) and a 2 s timeout, then `remove()`.
- `@starting-style` and `transition-behavior` are Newly available; animating `display` is
  Limited (Firefox parses `allow-discrete` but hides at once, so `CSS.supports()` misleads).
  Default path: entry animates, exit is instant. To animate it everywhere, give
  `[data-closing]` the exit styles, set it, await its animations, then swap it for `hidden`
  unless a reopen removed it.

```css
.toast {
  opacity: 1;
  translate: 0;
  transition: opacity 0.2s, translate 0.2s, display 0.2s;
  transition-behavior: allow-discrete;
}
.toast[hidden] { display: none; opacity: 0; }
@starting-style {
  .toast { opacity: 0; }
}
@media (prefers-reduced-motion: no-preference) {
  .toast[hidden] { translate: 0 1rem; }
  @starting-style {
    .toast { translate: 0 1rem; }
  }
}
```

## Dialogs and Popovers

Behavior (open, close, dismiss, focus) lives in
`{{SKILLDIR:frontend-architecture}}/references/native-overlays.md`; this section owns motion.

- Transition `display` and `overlay` on the element and its `::backdrop` so it stays in the top
  layer while leaving. Scale only under `no-preference`. Popovers: `[popover]:popover-open`.
- Open from the trigger: `transform-origin` at the corner touching it, updated on flip.
- `overlay` is Limited (Chromium only). Without it, closing drops the element from the top layer
  at once, and a `display` transition would fade it outside the top layer, without its
  backdrop: list `display` and `overlay` only inside `@supports (overlay: auto)`. Elsewhere exit
  is instant, the default path. To animate it there, end open selectors in
  `:where(:not([data-closing]))`, set `data-closing`, await `getAnimations({ subtree: true })`
  with a timeout, then remove it and close, unless a reopen removed it; route the dialog's
  `cancel` (Esc) through it. Popover light dismiss stays instant.

```css
dialog, dialog::backdrop {
  opacity: 0;
  transition: opacity 0.2s, scale 0.2s;
}
@supports (overlay: auto) {
  dialog, dialog::backdrop {
    transition-property: opacity, scale, display, overlay;
    transition-behavior: allow-discrete;
  }
}
dialog[open], dialog[open]::backdrop { opacity: 1; }
@starting-style {
  dialog[open], dialog[open]::backdrop { opacity: 0; }
}
@media (prefers-reduced-motion: no-preference) {
  dialog { scale: 0.96; }
  dialog[open] { scale: 1; }
  @starting-style {
    dialog[open] { scale: 0.96; }
  }
}
```

## Transforms and Springs

- `translate`, `rotate`, `scale` (Widely available) change one transform alone, so a hover
  `scale` leaves a `translate` animation running. Fixed order: translate, rotate, scale, then
  `transform`, which they compose with (`scale: 2` plus `scale(3)` is 6x).
- Base state gets the identity (`translate: 0; scale: 1`) for every property a state changes:
  a transform makes a stacking context and containing block, so adding it on hover shifts layers.
- The `linear()` **function** with many stops is a CSS spring (Widely available). Section 5
  bans the `linear` **keyword** for movement that starts and stops; constant spins and
  scroll-driven timelines keep it. Generate stops with a tool, set the duration yourself, never
  overshoot `opacity` (it flickers). For `tech.md` targets without `linear()`: a keyword easing
  first, then `linear()` inline. Held in a `var()`, it fails only at computed time, after the
  keyword declaration lost the cascade, so the property resets to its initial value.

## Stagger

- Section 5.D's `--index` delay is the fallback; `sibling-index()` (Newly available) overrides
  it, 1-based, so `calc((sibling-index() - 1) * var(--step))` matches a 0-based `--index`.
- Gate the override in `@supports (animation-delay: calc(sibling-index() * 1ms))`, a literal
  time (`var()` there always passes). Ungated, the `var()` declaration parses everywhere, then
  fails at computed time and resets the delay to `0s`.
- `--index` comes from the framework's map index, a script run only when `CSS.supports()`
  fails, or `:nth-child()` delays in `@supports not (...)` for a short static list.

## Collapse and Expand

Recorded exception: a collapse or expansion that must move surrounding content (accordion,
dismissed alert, removed row) may animate its block size, about 250 ms, under `no-preference`.

- `interpolate-size: allow-keywords` on `:root` lets `0` reach `auto`; one end must be a
  length or percentage. `calc-size(auto, size + 2rem)` only when the size needs math, after a
  plain declaration.
- Both are Limited (Chromium only): elsewhere the size jumps (default path); no JS measuring.
- Size 0 hides nothing from screen readers or Tab: add `visibility: hidden` and transition it.
  Sync `aria-expanded`. A `<details>` accordion
  (`{{SKILLDIR:frontend-architecture}}/references/native-widgets.md`) animates
  `details::details-content` (Newly available) and transitions `content-visibility` (with
  `allow-discrete`) instead.
- `ux_audit.py` "Animating expensive properties" (it matches words such as `height` or
  `padding` anywhere in a file with transitions) is a known false positive here.

```css
:root { interpolate-size: allow-keywords; }
.panel { block-size: 0; overflow: hidden; visibility: hidden; }
.panel.is-open { block-size: auto; visibility: visible; }
@media (prefers-reduced-motion: no-preference) {
  .panel { transition: block-size 0.25s ease-out, visibility 0.25s; }
}
```

## Tab Underline

- A `::before` of the tab list anchored to the active tab, placed with logical insets and
  `anchor(self-start)` / `anchor(self-end)`; `position-area` cannot transition. Draw a border:
  forced colors removes backgrounds and shadows. Keep `aria-current` or `aria-selected`.
- Transitioning `inset` is the second exception: the indicator is out of flow.
- `position: relative` on the list makes it the containing block: only anchors inside it
  qualify, so one constant `--tab` serves every tab list on the page.
- `anchor()` is Newly available: inside `@supports (anchor-name: --a)`. Fallback: a static
  border on a pseudo-element of the active tab, which never resizes the tab. `anchor()`
  transitions are Limited (no Firefox): the indicator jumps there.

```css
@supports not (anchor-name: --a) {
  .tabs :is([aria-selected="true"], [aria-current="page"]) { position: relative; }
  .tabs :is([aria-selected="true"], [aria-current="page"])::after {
    content: "";
    position: absolute;
    inset-block-start: calc(100% + 0.1lh);
    inset-inline: 0;
    border-block-end: 0.25lh solid var(--accent);
  }
}
@supports (anchor-name: --a) {
  .tabs { position: relative; }
  .tabs :is([aria-selected="true"], [aria-current="page"]) { anchor-name: --tab; }
  .tabs::before {
    content: "";
    position: absolute;
    position-anchor: --tab;
    inset-block-start: calc(anchor(self-end) + 0.1lh);
    inset-inline: anchor(self-start) anchor(self-end);
    border-block-end: 0.25lh solid var(--accent);
  }
  @media (prefers-reduced-motion: no-preference) {
    .tabs::before { transition: inset 0.2s; }
  }
}
```

## Pointer Spotlight

- A decorative layer revealed by `mask-image: radial-gradient(circle at var(--x) var(--y), ...)`
  with `pointer-events: none`. Register with `@property` (Newly available) only the sizes that
  transition; every `var()` gets a fallback. Masks need no `-webkit-` prefix.
- Script sets only `--x`/`--y` on `pointermove`, from `getBoundingClientRect()` read in the
  handler (a cached rect goes stale when the page scrolls).
- All content stays readable and keyboard-reachable without it, at 200% zoom and in reflow.

## Interaction Feedback

- Hover, press and focus look different, also combined. Focus: `:focus-visible`, 3:1 against
  the background; full floor in `{{SKILLDIR:frontend-architecture}}/references/accessibility.md`.
- Menus may open on hover, never only on hover (click, keyboard, Esc: WCAG 2.1.1, 1.4.13).
  Hover-revealed actions also show on `:focus-within` and under `@media (hover: none)`.
- A horizontal scroller (gallery, chips) scrolls natively with scroll snap, no touch listeners.
  Carousel: `{{SKILLDIR:frontend-architecture}}/references/native-widgets.md`; swipe actions:
  `{{SKILLDIR:frontend-architecture}}/references/dom-interaction-patterns.md`.
- `MOTION_INTENSITY` 8-10 only: a brief `filter: blur()` keyframe on a large, fast move (a
  sheet); `filter` is not compositor-only.

## States to Test

Reduced motion on and off, every exit path, rapid toggling and each fallback, in a real
browser: jsdom-like emulations have no layout, transitions or anchor positioning.
