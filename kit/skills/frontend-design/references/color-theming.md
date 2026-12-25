# Frontend Design: Color and Theming

> Part of the `frontend-design` skill. Read it when you wire color tokens, dark mode, a theme
> toggle, contrast modes or the colors of native UI. "Section N" refers to the section map in
> the skill's `SKILL.md`.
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

Colors come from `DESIGN.md` tokens (examples use `var(--token)`); the Purple Ban and Section
4.2 in [directives](directives.md) apply. `ux_audit.py` warns "Color variables without
hsl()/oklch()/color-mix()" unless the file uses one of `hsl()`, `oklch()`, `oklab()`, `lab()`,
`lch()`, `hwb()`, `color()` or `color-mix()`; a `light-dark()` palette of hex values in
`--color-*`, `primary-*` or `secondary-*` names still gets the warning, a known false positive.

## Contrast and Color Use

| Element | Minimum | WCAG |
| --- | --- | --- |
| Body text | 4.5:1 | 1.4.3 |
| Large text: at least 24px, or 18.66px bold | 3:1 | 1.4.3 |
| Input borders, checkmarks, switch thumbs, icons, focus indicators, scrollbar thumb | 3:1 against adjacent colors | 1.4.11 |

- Never signal state by color alone: add text or a library icon with an accessible name
  (WCAG 1.4.1).
- Text and icons over a gradient, pattern or image meet these minimums against every color they
  cover (every stop of a gradient).
- `@media (prefers-contrast: more)` reinforces low-contrast accents (hairlines, muted text);
  it never fixes a default that fails the minimums.
- Pure `#000`/`#fff` and their exceptions: Section 8.B in
  [motion-performance](motion-performance.md).

## Dark Mode Setup (Every Strategy)

Keep the token strategy of Section 8.A in [motion-performance](motion-performance.md) and add the
steps below. A recorded single-mode design (Section 6.C there) writes only its scheme (`light` or
`dark`) in steps 1 and 2 and skips step 3:

1. `<meta name="color-scheme" content="light dark">` in `<head>`: the right canvas paints
   before CSS arrives (less white flash).
2. `color-scheme: light dark` on `:root`, never only on `body`: the root sets the canvas, root
   scrollbars and native controls.
3. Tokens built with `light-dark()` (Widely available) from raw `-light` and `-dark` custom
   properties:

```css
:root {
  color-scheme: light dark;
  --surface: light-dark(var(--surface-light), var(--surface-dark));
  --text: light-dark(var(--text-light), var(--text-dark));
}
```

Only a recorded policy older than `light-dark()` uses this media-query fallback instead (with a
toggle, also flip those tokens under the meta selectors of Theme Toggle):

```css
:root {
  color-scheme: light dark;
  --surface: var(--surface-light);
  --text: var(--text-light);
}
@media (prefers-color-scheme: dark) {
  :root { --surface: var(--surface-dark); --text: var(--text-dark); }
}
@supports (color: light-dark(red, blue)) {
  :root {
    --surface: light-dark(var(--surface-light), var(--surface-dark));
    --text: light-dark(var(--text-light), var(--text-dark));
  }
}
```

- Tailwind: keep the `dark:` variant strategy of `{{SKILL:tailwind-patterns}}` and still apply
  steps 1 and 2 (the meta and `color-scheme` on `:root`). With a toggle, also apply the Theme
  Toggle rules, so `color-scheme` and the `dark:` variant key on the same state (the meta).
- Images: `light-dark()` with two images is Newly available; both values share one type (a
  color becomes `linear-gradient(var(--c) 0 100%)`). Fallback: one custom property per image,
  switched in `@media (prefers-color-scheme: dark)` and under the toggle's meta selectors, with
  the `light-dark()` value inside `@supports (background-image: light-dark(url("a"), url("b")))`.
  `<source media="(prefers-color-scheme: dark)">` ignores an override: render both images and
  hide the inactive one.
- JS reading `matchMedia("(prefers-color-scheme: dark)")` also handles `change`.
- Iframes: Safari does not pass the embedder's `color-scheme` to the frame. Pass the theme
  (URL parameter or `postMessage`) and set `color-scheme` on the frame's root; an embed you
  ship alone offers a theme parameter.

## Theme Toggle

**Should it exist?** Default: follow the system with no toggle (record it as an assumption).
Add one only when Section 8.C in [motion-performance](motion-performance.md) allows it (the brief
asks, or a mode would lose key brand expression), preferably in a settings surface; a header
toggle only where users switch often (developer tools).

- Three states: System (nothing stored, meta `light dark`), Light, Dark. Always offer a way
  back to System.
- The toggle writes the meta, which author CSS overrides, so map it back. The base stays
  `light dark`; with no JS the page follows the system:

```css
:root { color-scheme: light dark; }
:root:has(> head > meta[name="color-scheme"][content="light"]) { color-scheme: light; }
:root:has(> head > meta[name="color-scheme"][content="dark"]) { color-scheme: dark; }
```

- Persist in `localStorage`, delete the entry on return to System, sync tabs with the `storage`
  event. Keep a stored value even when the OS later matches it (schedules switch daily).
- Apply it before first paint with a classic inline script right after the meta (no `defer`, no
  module); under a CSP it needs the nonce, or its hash in static HTML
  (`{{SKILLDIR:vulnerability-scanner}}/references/browser-hardening.md`).

```html
<meta name="color-scheme" content="light dark">
<script>
  try {
    const stored = localStorage.getItem("color-scheme");
    document.querySelector('meta[name="color-scheme"]').content =
      stored === "light" || stored === "dark" ? stored : "light dark";
  } catch { /* storage blocked: follow the system */ }
</script>
```

- Two-state toggle (site chrome): the target is the opposite of the scheme on screen; if it
  equals the OS preference, delete the stored value, else store it; then set the meta.
- Three-state control (settings): Light, Dark, "System (currently light)".
- Non-color branches (images, the toggle's label): dark = meta `dark`, or OS dark while the
  meta is `light dark`; combine `@media` with `:has()` ([modern-css](modern-css.md)), never a
  JS-only `.dark` class. The control holds both labels (library icon plus visually hidden
  "Switch to dark theme") and hides the inactive one with `display: none`.

## Per-Component Color Scheme

An exception to the Page Theme Lock (Section 4.11 in [directives](directives.md)): only code
blocks, media players and embeds set their own `color-scheme`, never page sections.

- Only on an element that paints its own background. A light-on-dark button is a color change,
  not a scheme.
- `light-dark()` resolves at computed-value time: inherited `color`, `accent-color`, `fill`,
  `stroke` pass down one resolved color. Re-declare them on the overridden element and never
  `inherit` colors there. Never register tokens as `<color>` with `@property` (it freezes them).
- `color-scheme: only dark` forces that scheme where a browser would otherwise adapt the
  element on its own.

```css
pre, .media-player {
  color-scheme: dark;
  background: var(--surface);
  color: var(--text);
  accent-color: var(--accent);
}
```

## Forced Colors

- `forced-colors: active` swaps in system colors, drops `box-shadow`, `text-shadow` and
  gradient backgrounds, and may drop `border-image`; `url()` images may vanish or keep colors
  that clash. Borders, focus and state need a real `border` or `outline` (a `transparent` one in
  the default theme shows here).
- Map tokens to `Canvas`, `CanvasText`, `LinkText`, `ButtonText`, `ButtonBorder`,
  `Highlight`, `GrayText` inside `@media (forced-colors: active)`.
- `forced-color-adjust: none` only where color is the information (syntax highlighting, a
  swatch); then set a text and background pair that meets the minimums.

## Tints and Mixing

- Prefer a `DESIGN.md` token to a generated tint. Build palettes in `oklch()`.
- Mix with `color-mix(in oklab, ...)`. Never `in oklch` with neutrals (chroma below 0.02): a
  neutral written in `oklch()` keeps its hue (0deg in `oklch(0.98 0 0)`), which mixes as a real
  hue and pulls the result toward an unrelated color.
- Do not only shift lightness (`oklch(from var(--accent) 0.9 c h)`): browsers do not gamut-map
  yet, so the result is unpredictable. Mixing with a neutral (the lightest for tints, the darkest
  for shades) stays in gamut but washes colors out; to balance both, mix the shifted color with
  part of that neutral, at most 30%:
  `color-mix(in oklab, oklch(from var(--accent) 0.9 c h), var(--neutral-50) 30%)`.

```css
.chip { background: color-mix(in oklab, var(--accent) 20%, var(--surface)); }
```

## contrast-color()

`contrast-color(var(--bg))` (Newly available) returns black or white, whichever contrasts more
(at least 4.5:1 against an opaque color): text on dynamic or user-chosen backgrounds, never
`background-color`. Fallback: a fixed token when the background is known (drop the middle
block); when it is not, relative color syntax (Newly available) in `xyz-d65`, where luminance
`y` below 0.17913 takes white. Each path sits in its own `@supports`: a declaration with `var()`
never falls back to an earlier one.

```css
.badge { background: var(--badge-bg); color: var(--badge-text); }
@supports (color: color(from red xyz-d65 calc(sign(0.5 - y)) y z)) {
  .badge {
    --y: max(0, sign(0.17913 - y)); /* 1: white text, 0: black */
    color: color(from var(--badge-bg) xyz-d65
      calc(var(--y) * 0.9505) var(--y) calc(var(--y) * 1.089));
  }
}
@supports (color: contrast-color(red)) {
  .badge { color: contrast-color(var(--badge-bg)); }
}
```

## Native UI and Scrollbars

- Exhaust the hooks before rebuilding a control (rebuilds lose semantics, keyboard, IME):
  `accent-color`, `::selection`, `::placeholder`, `::file-selector-button`. Form controls:
  `{{SKILLDIR:frontend-architecture}}/references/form-controls.md`.
- `accent-color` (Limited; unsupported keeps the OS accent); limits:
  `{{SKILLDIR:frontend-architecture}}/references/form-controls.md` › accent-color.
- `user-select: none` only on UI chrome (drag handles, toolbars), never on content.
- `scrollbar-color` and `scrollbar-width` (Newly available) go on the scroller. The thumb needs
  3:1 against the track and the background (overlay scrollbars hide the track). Never
  transition `scrollbar-color` (WebKit flickers).
- `scrollbar-width: thin` or `none` only with another accessible way to scroll: a thin thumb is
  too small for some users to grab.
- Non-`auto` values (an inherited `scrollbar-color` included) disable `::-webkit-scrollbar`. When
  the styling matters, the default policy ships the legacy fallback (`scrollbar-color` is Newly
  available): inside `@supports not (scrollbar-color: auto)`, reset `scrollbar-width: auto`, give
  `::-webkit-scrollbar` a size (for example 12px) and its `-thumb` and `-track` the same tokens.

```css
.scroller {
  --scrollbar-thumb: light-dark(var(--neutral-600), var(--neutral-400));
  --scrollbar-track: var(--surface);
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
}
@media (prefers-contrast: more) {
  .scroller { --scrollbar-thumb: CanvasText; --scrollbar-track: Canvas; }
}
```

Overflow and scroll hints: [scroll-and-overflow](scroll-and-overflow.md).

## States to Test

- Light, dark, an OS switch mid-session, a JS-off load on a dark OS.
- Toggle: override, OS change (kept), back to System, two tabs in sync.
- Forced colors and `prefers-contrast: more`; native controls and scrollbars in both modes.
