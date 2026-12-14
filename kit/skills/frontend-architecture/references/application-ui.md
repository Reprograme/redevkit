# Frontend Architecture: Application UI

> Part of the `frontend-architecture` skill. Read it when building dense application chrome:
> menu bars, toolbars, drill-down navigation or onboarding tours.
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

## Scope

- When `plan.md` or `DESIGN.md` lists a design system or component library (Fluent, Carbon,
  Atlassian, Polaris: `{{SKILL:frontend-design}}` Section 13), its components win and this
  file is the accessibility contract to check them against. With no library, this is the
  native path.
- `role="menubar"` and `role="toolbar"` are for real application chrome (editor, canvas,
  document app). Site navigation stays a list of links ([native-widgets](native-widgets.md) ›
  Site navigation); a few menu buttons in a header are standalone menus.
- Announce through the page's one polite live region ([accessibility](accessibility.md)).

## Roving tabindex

This manual roving tabindex is the default path for one Tab stop per bar; `focusgroup`
(Limited, Chromium only) is the toolbar enhancement: skip `rove()` when
`"focusGroup" in HTMLElement.prototype`, never run both.

```js
// items: toolbar controls or menu bar triggers, in order
function rove(row, items, vertical = false) {
  const set = (on) => items.forEach((it) => (it.tabIndex = it === on ? 0 : -1));
  set(items[0]);
  row.addEventListener("focusin", (e) => items.includes(e.target) && set(e.target));
  row.addEventListener("keydown", (e) => {
    const i = items.indexOf(e.target), n = items.length;
    if (i < 0 || e.altKey || e.ctrlKey || e.metaKey) return;
    const f = !vertical && getComputedStyle(row).direction === "rtl" ? -1 : 1;
    const step = vertical ? { ArrowDown: 1, ArrowUp: -1 } : { ArrowRight: f, ArrowLeft: -f };
    const to = e.key === "Home" ? 0 : e.key === "End" ? n - 1
      : step[e.key] ? (i + step[e.key] + n) % n : -1;
    if (to < 0) return; // other keys keep their default
    e.preventDefault();
    items[to].focus();
  });
}
```

## Menu bar

An application menu bar (File, Edit, View) is one widget: menus as in
[native-overlays](native-overlays.md) › Menus, plus this structure and the APG menubar keys.

- `<div role="menubar" aria-label="Document">` holds the triggers, never a popover. Each
  trigger is the menus reference's trigger plus `role="menuitem"`, a direct child, followed by
  its menu. Triggers always use `rove()`: `focusgroup` cannot carry an open menu along.
- One continuous strip, no gaps between triggers (separate buttons suggest separate Tab
  stops); style the open one from `[aria-expanded="true"]`, not by color alone.

| Key | On a trigger | In an open menu |
| --- | --- | --- |
| Tab, Shift+Tab | Leave; entering lands on the last trigger used | Close all menus, leave the bar |
| Left, Right | Previous or next trigger, wrapping (swapped in RTL), closing any open menu | Close, open the adjacent top menu, focus its first item (a submenu's own Left and Right as in the menus reference) |
| Down, Enter, Space | Open, focus the first item | As in the menus reference |
| Up | Optional: open, focus the last item | Previous item |
| Home, End | First or last trigger | First or last item |
| Escape | Close its menu if open | Close this level; from a top menu, focus its trigger |

- Typeahead is optional. With a menu open, pointing at another trigger switches menus
  instantly (no transition); with none open, hover only highlights.

## Toolbar

Controls that act on something else (editor, canvas, preview) behind one Tab stop (APG
toolbar): `<div role="toolbar" aria-label="Text formatting">`, enhanced with
`focusgroup="toolbar wrap"`.

- `aria-orientation="vertical"` only on a vertical toolbar (Up and Down move;
  `focusgroup="toolbar wrap block"`).
- Controls keep their semantics: toggles `aria-pressed` with a fixed label; an exclusive set
  (align left, center, right) keeps exactly one pressed; actions (copy, undo) none; a menu
  button `aria-haspopup="menu"` plus `aria-expanded`, opened on activation, never on arrow
  focus.
- `role="group"` with a name around related controls; `role="separator"`
  (`aria-orientation="vertical"` in a horizontal toolbar), not focusable; one stranded at a
  wrapped row end gets `opacity: 0`, not `display: none`.
- Disabled: `aria-disabled="true"` keeps a control focusable; block its action.
- A control needing the same arrows (text field, slider, combobox): avoid it; else only one,
  last, outside `rove()` (`focusgroup="none"`), keeping its own Tab stop and arrows; Shift+Tab
  returns to the toolbar.
- Icon-only buttons need `aria-label`; tooltips ([native-overlays](native-overlays.md)) never
  replace it and open across the toolbar's axis (`block-end` under a horizontal one,
  `inline-end` beside a vertical one), or they cover the next control.
- State from `[aria-pressed="true"]` with a non-color cue at 3:1; targets at least 24 by 24
  CSS px; separators drawn with a border (forced colors).
- Actions with no visible result announce "Copied" or "Copy failed", about 500 ms late when a
  closing menu returns focus (or the focus announcement cuts it off).
- Too narrow: wrap (`{{SKILLDIR:frontend-design}}/references/responsive-layout.md`), a last
  "More actions" menu, or a scrolling row with hints on coarse pointers. Editors document a
  shortcut that moves focus to the toolbar.

## Stack drill-down

A link pushes a full-size view over the current one (settings, folder, thread); a back button,
a swipe or the browser's Back returns.

```css
.stack {
  block-size: 100dvh; /* if it is the viewport */
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 100%;
  grid-template-rows: 100%; /* tall content scrolls inside its view, not the stack */
  overflow-x: auto;
  overscroll-behavior-x: none; /* no browser back swipe */
  scroll-snap-type: x mandatory;
  scrollbar-width: none; /* the back button is visible */
}
.stack > .view { scroll-snap-align: start; scroll-snap-stop: always; }
.view > .view-body { /* effects here, never on .view */
  block-size: 100%;
  overflow-y: auto;
  background: var(--surface); /* opaque: views overlap during the effect */
}
@media (prefers-reduced-motion: no-preference) { .stack { scroll-behavior: smooth; } }
```

- History: in React, Next or Vue the router owns it (one view per route level; a settled
  swipe back calls the router's back). Plain HTML only: `pushState({ depth })` per drill-down,
  scroll on `popstate` (never push there), `history.go(delta)` when a swipe settles shallower.
- Triggers are `<a href>`; intercept unmodified primary clicks only. A deep link renders its
  view alone; its Back pushes the parent, never `history.back()` (that leaves the app).
- Each pushed view has a visible back button named for its destination ("Back to Inbox"): the
  swipe is neither discoverable nor available to all (WCAG 2.5.1). No view has its own `<main>`.
- Active view: by default an `IntersectionObserver` on the stack (`threshold: 1`; act on
  `intersectionRatio === 1`, the settled view). Where
  `"onscrollsnapchange" in HTMLElement.prototype` (Limited, Chromium only), `scrollsnapchange`
  (`snapTargetInline`) may replace it after the initial sync. One handler then:
  - notes whether focus is in the stack, before anything changes;
  - sets `inert` on every view but the active one and removes views past it (rebuilt from
    the URL);
  - names the view in `document.title` ("Message | Mail", WCAG 2.4.2);
  - only if focus was in the stack (never at load), looks up focus now: the new view's heading
    (`tabindex="-1"`) after a drill-down; on back, the link that opened the view (kept in a
    `WeakMap`), else the heading. Always `focus({ preventScroll: true })`, or focus scrolling
    fights the snap.
- Scroll with `behavior: "auto"` so the CSS decides; multi-step and forward history jumps use
  `"instant"`. RTL: the grid runs right to left and `scrollLeft` is negative.
- Parallax and dim on the outgoing view are decorative, opt-in: under `no-preference` and
  `@supports ((animation-timeline: view()) and (animation-range: entry))`, `.view-body` gets
  `animation-timeline: view(inline)`, `animation-range: exit`, on `translate` (flipped in RTL)
  and a dim layer's `opacity` (`{{SKILLDIR:frontend-design}}/references/scroll-effects.md`).
  No scroll-listener fallback: the plain snap stack works alone.

## Onboarding tours

A step points at a feature and stays open while the user works. Default: non-modal.

- Each step is `<dialog popover="manual" aria-labelledby>` right after its target in the DOM
  (outside clicks keep it). No `inert`, focus trap or focus move when a step appears on its
  own. It opens with a heading and stands alone ("New chat: review items with your team",
  never "Click here").
- When a step appears on its own, announce "Tip 1 of 3: Start a review" through the page's one
  polite live region ([accessibility](accessibility.md)); Tab from the target reaches it.
- Every step has a visible close ("End tour"), plus Back and Next when sequential; Back and
  Next focus the heading (`tabindex="-1"`) of the step they show. `Escape` ends the tour
  (`keydown` on `document`) unless an open menu, popover or modal dialog owns it. Ending the
  tour from a step that holds focus focuses its target first.
- Tether it: per-instance `anchor-name` on the target, `position-anchor` on the step, logical
  `position-area`, in `@supports (position-area: block-end)` ([native-overlays](native-overlays.md)
  › Anchored position); else a fixed panel at the viewport's block end.
- Never hide the focused element (2.4.11): reposition or end the tour. Content survives 200%
  text (1.4.4), text spacing (1.4.12) and 320 by 256 CSS px (1.4.10): `max-block-size` with
  `overflow: auto`. No timed advance.
- Skip a step whose target is missing or hidden (`!target?.checkVisibility()`); none left
  ends the tour.
- Persist per user, on the server or in `localStorage` under a versioned key (`tour:editor-v2`)
  holding `{ step, status }`, no personal data. Resume at the saved step; never show it again
  once `done` or `dismissed`; storage that throws means no tour.
- Modal only when the brief asks: a `<dialog>` with `showModal()`
  ([native-overlays](native-overlays.md) › Modal dialog), never a popover plus manual `inert`.

## States to test

- Keyboard: one Tab stop per bar, arrows wrap and flip in RTL, Escape returns to the trigger,
  focus never on `<body>` or in an inert view. Screen reader: names, states, announcements.
- Drill-down: swipe, back button, browser Back and Forward, deep link, reload. Tour: done or
  dismissed never returns; missing target skipped. Reduced motion, 200% text, 320 px.
- Native and fallback paths in a real browser.
