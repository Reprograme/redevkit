# Frontend Architecture: Native Widgets

> Part of the `frontend-architecture` skill. Read it when building an accordion, tabs, site
> navigation, breadcrumbs, a card, a carousel, a copy button or a scrollspy.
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

## Scope and shared rules

- `{{SKILL:frontend-design}}` decides whether a pattern (carousel, accordion, tabs) fits the
  page; this reference says how to build it accessibly.
- Style state from the attribute that holds it (`[open]`, `[aria-selected="true"]`,
  `[aria-current]`). Never color alone (WCAG 1.4.1); indicators 3:1 (1.4.11); targets at
  least 24×24 CSS px (2.5.8).
- No `aria-controls` on these widgets: put the controlled element right after its trigger and
  expose state with `aria-expanded` or `aria-selected`. Screen readers gain little from it.
- Announce through the page's one polite live region, or the one inside an open modal
  `<dialog>` ([accessibility](accessibility.md)), present from load, once per user action;
  never `aria-live` on the widget.

## Accordion

- Adjacent `<details>`, named by a heading when it is a page section; no landmark per accordion.
- No heading inside `<summary>`: JAWS and TalkBack drop it. Items that need headings use
  `<h3><button type="button" aria-expanded>` with the content right after, hidden with
  `hidden="until-found"` (on `beforematch`, set `aria-expanded="true"`).
- No arrow keys or roving tabindex: arrows scroll long content.
- Exclusive: the same `name` on each `<details>` (Newly available; unsupported, several stay
  open). Avoid by default: users compare items, magnifier users lose content.
- "Expand all" is `aria-expanded="true"` only when every item is open; recompute on `toggle`
  (it does not bubble: listen in capture).
- Marker: `list-style: none` and `::-webkit-details-marker { display: none }` on `summary`,
  then the icon library's chevron (`aria-hidden="true"`) before the label, rotated on
  `details[open]`.
- Content is `details::details-content` (Newly available), animated per
  `{{SKILLDIR:frontend-design}}/references/platform-motion.md`. Closed content stays
  findable; `display: none` on `details:not([open])::details-content` excludes it (still in
  the DOM: nothing sensitive).
- In React or Vue the browser owns `open`: read it from `toggle`.

## Tabs

Tabs switch views inside one page; never use them for page navigation.

```html
<div role="tablist" aria-label="Plan">
  <button type="button" role="tab" id="t1" aria-selected="true">Specs</button>
  <button type="button" role="tab" id="t2" aria-selected="false" tabindex="-1">Price</button>
</div>
<div role="tabpanel" aria-labelledby="t1" tabindex="0">…</div>
<div role="tabpanel" aria-labelledby="t2" hidden="until-found">…</div>
```

- Render the initial state in HTML. Panel `tabindex="0"` only when it has nothing focusable.
- Default keyboard path, roving tabindex: Left and Right (swapped in RTL) move and wrap, Home
  and End jump, Tab goes to the panel. Selection follows focus unless showing a panel costs
  (fetch, URL or analytics side effects, big layout shift): then Enter or Space selects, and
  `tabindex="0"` returns to the selected tab when focus leaves.
- `focusgroup="tablist nomemory"` is Limited (Chromium only): an enhancement that replaces the
  roving script where supported (move `focusgroupstart` to the selected tab); its polyfill is a
  dependency.
- `hidden="until-found"` is Limited (no Safari; degrades to `hidden`); select the tab on
  `beforematch`. Those panels keep layout: no padding, border or background on them (use a
  wrapper); share one grid cell instead of `gap`.
- Selected tab: underline as a `border` on a pseudo-element (forced colors drop `box-shadow`
  and backgrounds); never resize the tab. Sliding underline:
  `{{SKILLDIR:frontend-design}}/references/platform-motion.md`.
- One row, never wrapped: the tablist scrolls, and selection calls
  `tab.scrollIntoView({ block: "nearest", inline: "nearest", container: "nearest" })` (the
  last option, ignored where unsupported, keeps the page still); edge fades in
  `{{SKILLDIR:frontend-design}}/references/scroll-and-overflow.md`. A "More" menu sits
  outside the tablist ([native-overlays](native-overlays.md)); it never holds the selected tab.

## Site navigation

- One `<nav aria-label="Primary">` at every width; links stay in Tab order: no `menu` roles,
  `aria-haspopup` or arrow keys. Current page: `aria-current="page"` plus a non-color cue.
- Collapsed is the default and no-script layout: `<button popovertarget="site-menu">` right
  before `<ul id="site-menu" popover="auto">` ([native-overlays](native-overlays.md)).
- Go inline when the row fits, not at a fixed breakpoint: a `ResizeObserver` compares
  `scrollWidth` with `clientWidth` in the inline layout; collapsed, remeasure only when the
  header grew. Inline, call `removeAttribute("popover")`, not the property.
- Submenu: `<button aria-expanded>` then the nested list, not `<details>` (announced
  inconsistently). Collapsed, a click toggles `hidden`; inline, the list is `popover="auto"`
  and its `toggle` syncs `aria-expanded`.

## Breadcrumbs

- `<nav aria-label="Breadcrumbs">` with an `<ol>`; the last item stays a link with
  `aria-current="page"`.
- Dividers in CSS: `li + li::before { content: "/"; content: "/" / ""; }`. The empty alt
  (Newly available) keeps them out of the accessibility tree; the first line is the fallback.
- Keep a separator in every style (pills without one read as filters). Underline links at
  least on hover and focus; mark the current page by weight.
- Slants and arrows: `corner-shape: bevel` (Limited, Chromium only) inside `@supports`, over
  plain rectangles with separators. Lift the focused segment; restore borders in forced colors.
- Long trails on narrow screens: keep the first and last two, the rest behind a named "…"
  button. Never truncate the current page.

## Card

`<article>` root; regions are direct children in source order: media, heading, content (one
element, or one `div`), `<footer>` actions. No body wrappers, no CSS `order`.

| The card is | Build |
| --- | --- |
| Content with actions | `<article>` with separate native links and buttons |
| One destination, no other controls | One `<a>` around the `<article>`; short text (it is the name) |
| Destination plus actions | Heading link `.card-link` stretched over the card (below) |
| An action / a choice | `<button>` / `<label class="card">` with a radio or checkbox child |

- Stretched link: `.card-link::after { content: ""; position: absolute; inset: 0 }` in a
  positioned card; other controls get `position: relative; z-index: 1`. One `.card-link` per
  card; draw focus on `.card:has(.card-link:focus-visible)`.
- A "Read more" name starts with its visible text: `Read more<span class="visually-hidden">
  about eggs</span>` (2.5.3).
- Selection (`:has(:checked)`) changes color, never border width, padding or weight; a hidden
  input stays focusable and the card gets a non-color mark.
- Size from the card (container query); media column only in `.card:has(> img)`; `subgrid`
  aligns a row (`{{SKILLDIR:frontend-design}}/references/responsive-layout.md`).

## Carousel

- `<section aria-roledescription="carousel" aria-label="…">`; slides `role="group"
  aria-roledescription="slide" aria-label="2 of 4"` (localized) in a focusable, named track
  (`tabindex="0" role="group" aria-label="Slides"`) with `overflow-x: auto`,
  `scroll-snap-type: x mandatory` and `overscroll-behavior-x: contain` (the shorthand traps
  page scroll). Smooth scrolling only in `no-preference`.
- Real `<button>`s for Previous and Next before the track; one marker button per slide, the
  active one `aria-current="true"` with a non-color cue (no `::scroll-marker` yet).
- Track the settled slide as `{{SKILLDIR:frontend-design}}/references/scroll-effects.md` ›
  Scroll Snap Highlights and Sync does, and scroll the track itself (a bare `scrollIntoView()`
  also scrolls the page). On each settled change update Previous/Next and announce
  "Slide 2 of 3" through the page's one polite live region ([accessibility](accessibility.md)),
  never on load.
- Finite by default (a REDEVKIT choice: looping needs slide parking that is easy to break;
  loop only when the brief asks): at an end, disable the button; if it had focus
  (`document.activeElement`), move focus to the other one first, so a swipe or a marker click
  never steals focus. Never clone slides to loop.
- Auto-advance is off by default. If required (WCAG 2.2.2, motion over 5 s): a visible Pause
  button first, stop on hover and focus, none under reduced motion, no announcements for
  automatic changes.
- Snap highlights and events: `{{SKILLDIR:frontend-design}}/references/scroll-effects.md`;
  slide effects: `{{SKILLDIR:frontend-design}}/references/scroll-and-overflow.md`.

## Copy button

```js
// The page's one polite live region, or the one inside the open modal dialog that holds the button
const regionFor = (el) =>
  el.closest("dialog:modal")?.querySelector('[aria-live="polite"]') ?? document.getElementById("status");
let lastMessage = "";
async function copyFrom(button, source) {
  const text = source.matches("input, textarea") ? source.value : source.innerText.trim();
  if (!text) return;
  const ok = await navigator.clipboard?.writeText(text).then(() => true, () => false);
  let message = ok ? "Copied" : "Copy failed";
  if (message === lastMessage) message += "\u00A0"; // VoiceOver skips identical repeats
  lastMessage = message;
  button.dataset.state = ok ? "copied" : "failed";
  const live = regionFor(button);
  if (live) live.textContent = message;
}
```

- `<button type="button">`; icon-only gets an `aria-label` naming what it copies; size with
  `min-inline-size` and `min-block-size`.
- The Clipboard API needs a secure context and can reject: show the failure too.
- Feedback: glyph swap (copy to check) and short text, no emoji, cleared after about 2 s.
  Never disable the button meanwhile; a repeat click restarts the timer.
- Wire with a click handler. With Invoker Commands (`command="--copy"`, Newly available), add
  the click path only where they are unsupported.
- Repeated blocks: `opacity: 0` only under `(hover: hover)`, shown on `:hover`,
  `:focus-within` and `[data-state]`; never `display`, `visibility`, `aria-hidden`, `inert`.

## Scrollspy

- Default path: an `IntersectionObserver` on the sections with `rootMargin: "-50% 0px -50%
  0px"` (a line at mid-viewport) sets `aria-current="location"` on the matching `href="#id"`
  link and removes it from the others. Style `nav a[aria-current]` with weight or underline.
- Targets: unique ids and `tabindex="-1"`. A scroll container other than the page is
  focusable, named and has a role. Sticky offset:
  `{{SKILLDIR:frontend-design}}/references/scroll-and-overflow.md`.
- `scroll-target-group: auto` with `:target-current` is Limited (Chromium only) and visual:
  where `CSS.supports("scroll-target-group: auto")`, set `aria-current` from
  `nav a:target-current` on load and `scrollend` instead of the observer (one source, or two
  links can light up); style `a:is(:target-current, [aria-current])` (forgiving `:is()`; a
  plain list drops the whole rule).

## States to test

- Keyboard only (focus never lost), screen reader, find-in-page, no script, forced colors,
  RTL; native and fallback paths in a real browser.
