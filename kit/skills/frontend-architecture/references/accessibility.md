# Frontend Architecture: Accessibility

> Part of the `frontend-architecture` skill. Read it when writing or reviewing markup, names,
> focus, live regions or text scaling.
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

## WCAG 2.2 AA floor

| Criterion | Rule |
| --- | --- |
| 1.1.1 Non-text Content | `alt` on every `<img>`, `alt=""` when decorative; name the function ("Search"), never "Image of" |
| 1.2.1, 1.2.2, 1.2.5 Media | Transcript, captions (`<track kind="captions">`), audio description |
| 1.3.1 Info and Relationships | Real headings, lists, labels, data tables (`<caption>`, `<th scope>`); no fake headings or layout tables |
| 1.3.2, 2.4.3 Order | DOM order matches visual order: no `order`, `row-reverse` or `tabindex` > 0 to reorder |
| 1.4.1 Use of Color | Never color alone: add text, a named icon or a pattern |
| 1.4.3, 1.4.11 Contrast | 4.5:1 text; 3:1 large text (from 24px, or 18.66px bold), UI boundaries, states, focus indicators |
| 1.4.4, 1.4.10 Resize, Reflow | 200% text without loss; 320 CSS px wide without 2-D scrolling; zoom never disabled; never disable iframe scrolling (`scrolling="no"`, `overflow: hidden`) |
| 1.4.12, 1.4.13 Spacing, Hover | Text survives user spacing overrides; hover or focus content is dismissible (`Escape`), hoverable, persistent |
| 2.1.1, 2.1.2 Keyboard | Everything operable, focus never trapped |
| 2.2.2 Pause, Stop, Hide | Motion that starts by itself, lasts over 5 s and runs beside other content gets a visible pause control |
| 2.4.1, 2.4.2 Bypass, Title | Skip link; unique `<title>` (`Topic \| Site`), updated on SPA navigation |
| 2.4.7, 2.4.11 Focus | Visible indicator, never entirely hidden by sticky UI (`scroll-padding-block-start`; aim for no overlap) |
| 2.5.1, 2.5.7 Pointer | Every multipoint or path gesture (pinch, swipe) or drag also works with a single tap or click: a visible button |
| 2.5.3 Label in Name | Accessible name contains the visible text verbatim |
| 2.5.8 Target Size | 24×24 CSS px (44×44 is 2.5.5, AAA) |
| 3.1.1, 3.1.2 Language | `lang` on `<html>` and on passages in another language |
| 3.2.1, 3.2.2 Focus, Input | No submit or navigation on focus or input alone |
| 1.3.5, 3.3.1, 3.3.2, 3.3.3, 3.3.7, 3.3.8 Forms | Labels, `autocomplete` tokens, errors in text that name the fix, no re-entering known data, sign-in allows paste and password managers: [forms](forms.md), [form-validation](form-validation.md) |
| 4.1.2 Name, Role, Value | Every interactive element exposes name, role and state |
| 4.1.3 Status Messages | Status reaches screen readers without moving focus |

The table lists the criteria code breaks most often; every other WCAG 2.2 A and AA criterion
still applies (for example 2.4.4 Link Purpose, 2.5.2 Pointer Cancellation, 3.3.4 Error
Prevention).

`forced-colors: active` replaces colors and drops shadows: show state and focus with
`outline` or `border`, never only `box-shadow` or background. Tokens and contrast:
`{{SKILLDIR:frontend-design}}/references/color-theming.md`.

## Semantics and landmarks

- `<!DOCTYPE html>`, `lang`, viewport `width=device-width, initial-scale=1.0`; never
  `user-scalable=no` or `maximum-scale=1`.
- `<header>`, `<nav>`, `<main>`, `<aside>`, `<footer>`: one `<main>` and one page-level
  `<header>` and `<footer>` (banner, contentinfo). Several `<nav>` get distinct `aria-label`s
  without the role word ("Primary", not "Primary navigation"). Name a `<section>` only when it
  must be a `region` landmark.
- `<search>` wraps search and filter forms (Widely available; replaces `role="search"`).
- One `<h1>` per page or view (a modal dialog may hold its own); levels never skip.
- Lists use `<ul>`, `<ol>`, `<dl>`; checkbox and radio groups use `<fieldset>` + `<legend>`.
  Safari drops list semantics outside `<nav>` under `list-style: none` or flex/grid: add
  `role="list"` there.
- Code: `<code>` inline, `<pre><code>` for blocks; a scrollable block gets `tabindex="0"`,
  `role="region"` and a name. `<blockquote cite>` only for quotations, never for indent;
  `<figure>` + `<figcaption>` only for a captioned or referenced unit; `<cite>` names a work.
- Native before ARIA (`<button>`, not `<div role="button">`); no redundant roles
  (`<nav role="navigation">`, `required` plus `aria-required`); a `<button>` inside the `<li>`,
  never `<li role="button">`.
- Never `aria-hidden="true"` on focusable elements or their ancestors, nor `role="none"` on a
  focusable element itself (a wrapper such as `<li role="none">` is fine). In
  plain HTML, `addEventListener()`, never `onclick` (CSP).
- Custom elements may get roles from `ElementInternals`, invisible in markup: check the
  accessibility tree ([web-components](web-components.md)).

## Actions, overlays and disclosure

- `<button>` acts in the current view (`type="button"` unless it submits); `<a href>`
  navigates.
- `<dialog>` + `showModal()` for interruptions that need an answer; `popover` for transient
  non-modal UI (menus, tooltips, toasts); `<details>`/`<summary>` for inline expansion.
  Behavior, focus and the close button: [native-overlays](native-overlays.md) and
  [native-widgets](native-widgets.md).
- Custom overlay only when `<dialog>` cannot work: `inert` on the outside content (not an
  ancestor of the overlay), `role="dialog"` with a name, focus moved in and back on close.
- `inert` (Widely available) removes a subtree from focus and the accessibility tree; dim the
  container once, not `[inert] *`.
- `<summary>` comes first in `<details>`, with no heading or control inside (some browsers
  expose it as a button); a state icon in it is `aria-hidden` (the summary exposes the state).
  Items that need headings: [native-widgets](native-widgets.md) › Accordion.

## Names and descriptions

- `<label for>` (explicit `for`/`id` even around a nested input: voice control needs it),
  `<caption>`, `<legend>`, `<figcaption>`; with visible text, `aria-labelledby` over
  `aria-label`.
- Never `title` as a name or tooltip (keyboard and touch cannot reach it; `<iframe title>`
  excepted) nor `placeholder` as the name. `aria-label` only on roles that take a name
  (widgets, landmarks, dialogs, groups, images, iframes), never on a bare `div` or `span`.
- Repeated text with different effects ("Edit" three times): add visually hidden context, an
  `aria-label` containing the visible text, or `aria-labelledby="edit-btn field-label"`. One
  name per destination and one destination per name; no role or state words in names.
- `aria-describedby` points at visible hints (above the field, clear of autofill popups) and
  errors; `aria-description` only for text sighted users should not see. No repeated
  attributes (`required`), no links inside; `aria-invalid="true"` only while its message exists.
- Screen-reader-only text (`.visually-hidden`) is a last resort; visual-only content gets
  `aria-hidden="true"`, never on anything focusable.

```css
.visually-hidden:where(:not(:focus-within, :active)) {
  position: absolute;
  clip-path: inset(50%);
  overflow: hidden;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  border: 0;
  white-space: nowrap;
}
```

## Keyboard and focus

- `tabindex="0"` only on custom controls with an interactive role, `-1` on programmatic
  targets, never on native controls or static content, except scrollable regions and tab
  panels without focusable content (with a role and name).
- Custom widgets: Enter acts on `keydown`, Space on `keyup` (prevent scrolling on its
  `keydown`), like `<button>`. No activation key handlers on native buttons and links.
- `disabled` leaves the tab order; `aria-disabled="true"` stays focusable and needs activation
  blocked in script.
- Move focus only when the user's action moves the workflow (dialog, new view); when the
  focused element leaves, focus its neighbor or trigger. `focus({ preventScroll: true })` only
  when the target is already in view (a snapped view), or it can land off-screen.
- Skip links (at most two) target the first meaningful element with `tabindex="-1"`, such as
  the `<h1>`, so magnifiers follow.
- Prefer the native ring; a custom one uses `:focus-visible`, `outline`, `outline-offset`, 3:1
  contrast. Never `outline: none` without a replacement.
- Targets: 24×24 floor (2.5.8), or spacing so a 24px circle on each small target touches no
  other; project target and technique:
  `{{SKILLDIR:frontend-design}}/references/responsive-layout.md` › Targets. Native apps follow
  `{{SKILL:mobile-design}}`.
- Gestures: `touch-action: pan-y` or `pan-x`; `none` only on drawing surfaces and drag handles.

```css
:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.chip:focus-visible { /* forced colors paint the transparent outline */
  outline: 2px solid transparent;
  box-shadow: 0 0 0 3px var(--focus);
}
```

## Images, media and generated content

- Inline SVG: informative gets `role="img"` + `<title>` or `aria-label`; decorative gets
  `aria-hidden="true"`. An icon-only button takes the name (`aria-label`), its icon
  `aria-hidden`. Charts add `<figcaption>` or `aria-describedby` and a data table.
- `<canvas>` pixels are invisible to assistive technology: keep the content in the DOM too, as
  fallback content inside `<canvas>`, or as HTML-in-Canvas where supported (Limited:
  `{{SKILLDIR:frontend-design}}/references/html-in-canvas.md`).
- Video: native `controls`, `width`, `height`, `poster`. Background video: `muted`, no
  `controls`, `aria-hidden="true"`, plus a visible pause button. Sound never autoplays without
  a pause or volume control (1.4.2).
- CSS `content` never carries meaning (F87). Its alt syntax (`url(save.svg) / "Save"`) is for
  text the DOM lacks (beside `<button>Save</button>` it reads "Save save"); decorative text
  takes `/ ""`, images never (they are already silent); emoji get alt only when the meaning
  differs from their name. Newly available: precede it with a single-value declaration.

```css
.more-link::after {
  content: " →";
  content: " →" / "";
}
```

## Live regions

- `role="alert"` only for critical news (session timeout, lost connection); `polite` for status
  ("Saved", result counts); `off` for character counters.
- One polite region per page, present from first render
  (`<div id="status" class="visually-hidden" aria-live="polite"></div>`): set its
  `textContent`, or use the framework's announcer. Never make each error a live region.
- While a modal `<dialog>` is open, the rest of the page is inert and its region is silent:
  announcements from inside the dialog go to a polite region inside the dialog, empty from the
  dialog's first render.
- Debounce fast updates; never announce into `inert` DOM; "Loading" is a `<progress>`.

## Text scale

- Font sizes in `rem`/`em`, unitless `line-height`; no `font-size` rule on `:root` or `html`.
- Fluid type: `{{SKILLDIR:frontend-design}}/references/responsive-layout.md` › Fluid Sizes and
  Viewport Units.
- Text containers grow: `min-block-size`, not fixed `height` or `max-height`; no
  `white-space: nowrap` on sentences; page breakpoints per
  `{{SKILLDIR:frontend-design}}/references/responsive-layout.md`, in `rem`/`em`; components by
  container queries.
- `<meta name="text-scale" content="scale">` (Limited, Chromium only) applies the OS text size
  on mobile; elsewhere zoom still works. Add it once the rules above hold, never with
  `env(preferred-text-scale)` (double scaling).

## States to test

- Keyboard only: Tab, Shift+Tab, arrows, Enter, Space, Esc operate everything; focus stays
  visible and unobscured.
- 200% text, OS text scale, 320 CSS px width, `forced-colors`, reduced motion.
- Screen readers: NVDA + Firefox, VoiceOver + Safari, TalkBack + Chrome.
- Run an accessibility audit (axe, Lighthouse): a perfect score, like a passing
  `accessibility_checker.py`, is a floor, not WCAG conformance.
- `seo_checker.py` accepts `alt=""` on a decorative image and fails an `<img>` without `alt`,
  or an empty `alt` that is the only content of a link.
