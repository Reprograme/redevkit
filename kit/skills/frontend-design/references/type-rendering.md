# Frontend Design: Type Rendering

> Part of the `frontend-design` skill. Read it when you set text sizes, wrapping, optical
> alignment, underlines or font loading. "Section N" refers to the section map in the skill's
> `SKILL.md`.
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

Families, scale and weights come from `DESIGN.md` and Section 4.1 in [directives](directives.md).
This file covers how that type renders, never which type to pick.

## Size, Spacing and Reflow

- `font-size` in `rem` (it honors the user's base size), `em` or `%` for contextual sizes.
- Fluid sizes (`clamp()`, maximum at most 2.5× the minimum, WCAG 1.4.4) and the `px` to `rem`
  mapping: [responsive-layout](responsive-layout.md) › Fluid Sizes and Viewport Units.
- Unitless `line-height` (about 1.5 for body); lines up to 80 characters (the `65ch` cap of
  Section 4.1 fits).
- No fixed `height` or `block-size` on elements that hold text (buttons, badges, tabs, cards):
  use `min-block-size`. Text survives line height 1.5, paragraph spacing 2em, letter spacing
  0.12em and word spacing 0.16em (WCAG 1.4.12).
- Running text gets no `white-space: nowrap` and no fixed width, so it reflows at 320 CSS px
  (WCAG 1.4.10; page reflow rules in [responsive-layout](responsive-layout.md)).
- `text-align: start`. Avoid `justify`; if used, add `hyphens: auto`, which needs `lang`.
- No cursive faces for reading text, no all-caps for emphasis; `<em>`/`<strong>` when it is
  semantic, and sparingly.

## Line Wrapping

| Value | Use on | Limits |
| --- | --- | --- |
| `text-wrap: balance` | Headings, `<th>`, pull quotes | About 6 lines in Chromium, 10 in Firefox, then normal wrap; costly |
| `text-wrap: pretty` | `p`, `blockquote`, `li` | Avoids a lone last word; costs more than `wrap` |
| `wrap` (default) | Very large text volumes | Fastest |

- Never on `*`. No `balance` on an element with a visible box (background, border, shadow): it
  evens the lines, not the box, leaving a gap.
- `balance` is Widely available, `pretty` Limited (no Firefox); both fall back to normal
  wrapping without detection. Tailwind: `text-balance`, `text-pretty`.

## Optical Alignment with text-box

`text-box: trim-both cap alphabetic` trims the space above the cap height and below the
baseline, so padding equals the visible gap and flex centering uses the letters. Use it on
badges, tags and button labels beside an icon instead of magic negative margins.

- The trim (`text-box-trim`) does not inherit: set it on the element that holds the text (the
  label span).
- Name both edges, even with `trim-start` (a heading flush with an image top). `ex` instead of
  `cap` aligns on lowercase. Only the first and last lines are trimmed: not for body text.
- Newly available: older browsers ignore it (default leading); no fallback code.

```css
.badge { padding: 0.5em 0.75em; text-box: trim-both cap alphabetic; }
```

## Poster Lockups

`text-fit` scales each line of a lockup to the container width. Limited (Chromium only): the
default path is a balanced heading with a fluid size such as `clamp(2rem, 1rem + 5cqi, 5rem)`
(container units: [responsive-layout](responsive-layout.md)); `text-fit` is the enhancement.

- `text-fit: grow per-line-all 300%` on the heading. Not `per-line`: it skips the last line and
  lines ending in a forced break. `grow` and `shrink` do not combine: prefer `grow` with the base
  `font-size` at the minimum. Always cap with a percentage; the container needs a definite
  inline size.
- Keep `line-height` at 1 or less. Forced lines: one `display: block; white-space: nowrap` span
  each, `text-box: trim-both cap alphabetic` per line and a flex or grid `gap`. With wrapping
  lines, skip `text-box` and add `text-wrap: balance`.
- Computed `font-size` does not change, so `em` spacing does not scale; grown lines also look
  heavier. Design for strong size contrast between lines; uppercase suits Western scripts.
- A JS fit for forced lines is optional, only when
  `CSS.supports("text-fit", "grow per-line-all")` fails (its CSS in
  `@supports not (text-fit: grow per-line-all)`: lines `width: fit-content`, the scale capped
  like the percentage): all reads, then all writes, refit on resize and font load (a fitting
  library only when the plan lists it).

## Decorations

Native `text-decoration` beats `border-bottom` and gradients: it follows wrapped lines, skips
descenders and tracks the font. A link is a real `<a href>`; underlined text that is not a link
must not look like one.

```css
:where(.prose a) {
  text-decoration: underline color-mix(in oklab, currentColor, transparent) max(1px, 0.08em);
  text-underline-offset: 0.2em;
}
:where(.prose a:is(:hover, :focus-visible)) { text-decoration-color: currentColor; }
```

- `:where()` keeps zero specificity, so overrides win. Thickness 0.06 to 0.1em on body, up to
  0.15em on headings; offset 0.15 to 0.25em, more for `dotted` and `wavy`. `solid` for links,
  `dotted` for terms, `wavy` for annotations (never the only error signal).
- `text-decoration-skip-ink`: keep the default `auto`; `all` (Newly available) for CJK or mixed
  scripts; `none` for thick decorative lines. `text-decoration-skip-spaces` (Limited) only for
  `none` (also underline preserved leading and trailing spaces) or `all` (one line per word).
- Hover reveal: `text-decoration-inset` (Newly available) at `0 100%`, transitioned to `0 0` on
  `:hover, :focus-visible`, set only inside `@media (prefers-reduced-motion: no-preference)`;
  outside it the underline stays.
- Squiggles, shaped outlines and gradient rings around text: [effects-shapes](effects-shapes.md) ›
  Border Shapes and Outlines.

## Stable Fonts

With `font-display: swap` (Section 3.A in [foundations](foundations.md)), text jumps when the
web font replaces the fallback.

- The swap: a fallback `@font-face` with `size-adjust` tuned to the web font (`next/font`
  generates it in Next), or `font-size-adjust` (Newly available) set to the web font's aspect
  value as a number (for example `0.51`), which scales the fallback to that x-height. Not
  `from-font` here: until the web font loads, it reads the fallback itself and scales nothing.
- Mixed families (inline code in prose, sans with mono): `font-size-adjust: from-font` on the
  text container computes the primary font's aspect value, which nested families inherit as a
  number, so their x-heights match. `cap-height from-font` suits all-caps headings,
  `ch-width from-font` monospace. Another subtree (a theme swap) takes that value as a number.
- Without `font-size-adjust` (`@supports not (font-size-adjust: from-font)`): per-family
  `font-size` and `line-height` tweaks.

```css
.prose { font-family: var(--font-body); font-size-adjust: from-font; }
```

## States to Test

- Web font blocked or slow: no visible size jump.
- 200% zoom, a 320px viewport and the WCAG 1.4.12 spacing values: nothing clipped.
- Firefox (no `pretty`) and a browser without `text-fit`.
