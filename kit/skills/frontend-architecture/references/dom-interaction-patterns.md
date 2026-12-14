# Frontend Architecture: DOM Interaction Patterns

> Part of the `frontend-architecture` skill. Read it when moving, sorting, dragging or swiping
> elements, adding 2D arrow-key navigation, highlighting text ranges, or making a wide table
> scroll.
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

## Who owns the DOM

- React and Vue own their nodes: change the data, keyed by stable ids (never the array index),
  and let the framework move them. A new key or parent remounts (iframes reload, focus drops);
  never move framework nodes by hand.
- `moveBefore()` and the node moves below are for plain HTML and Web Components.
- A drag-and-drop or gesture library only when `plan.md` lists it.
- Announce through the page's one polite live region ([accessibility](accessibility.md)),
  once per user action, only on a real change; never `aria-live` on a list or table.

## Move an element without losing state

```js
function moveNode(parent, node, before = null) {
  // moveBefore() throws HierarchyRequestError unless both share a root (a new node is not connected)
  const sameRoot = parent.getRootNode({ composed: true }) === node.getRootNode({ composed: true });
  if ("moveBefore" in Element.prototype && sameRoot) return parent.moveBefore(node, before);
  // insertBefore() resets iframes, animations and focus, and closes open overlays inside the node
  const open = [node, ...node.querySelectorAll("dialog, [popover]")]
    .filter((el) => el.matches(":is(dialog:modal, :popover-open)"))
    .map((el) => [el, el.matches("dialog:modal")]); // a fullscreen element also matches :modal
  parent.insertBefore(node, before);
  for (const [el, modal] of open) {
    if (modal) { el.close(); el.showModal(); } // still [open] but no longer modal
    else el.showPopover();
  }
}
```

- `moveBefore()` (Limited, no Safari) keeps iframes loaded, animations running, focus and
  pointer capture. The fallback reopens the overlays it closes, as
  [native-overlays](native-overlays.md) says (a reopened dialog fires its `close` event once,
  so a `close` handler must not treat that as the user closing it); restore focus yourself. A
  reopened popover loses its invoker as implicit anchor: give an anchored popover an explicit
  `position-anchor`.
- Custom elements: `connectedMoveCallback()` runs on a move instead of disconnect and connect
  ([web-components](web-components.md)).
- Moves are user-triggered, never drop focus to `<body>`, never break content read in sequence.

## Reorder after a sort

- Move the existing nodes into the new order (`moveNode(list, node)` each), with no layout
  reads. Never rebuild with `innerHTML`: state is lost and `match-element` View Transitions
  follow node identity.
- Never fake order with CSS `order` or `*-reverse`. In a table, move `<tr>`s inside `<tbody>`.
- Focus stays on the control, which shows the current order (`<select>`, radios, `aria-pressed`
  buttons). Announce "Sorted by price, low to high, 24 items".
- Animation: `{{SKILLDIR:frontend-design}}/references/view-transitions.md`. Scoped
  `list.startViewTransition(update)` is Limited (Chromium only): without it, update without
  animation. Skip it above a few hundred items; virtualize above about a thousand.

## Sortable table

Dense product tables (paging, filters, editing) use the library in `plan.md`
(TanStack Table or AG Grid, `{{SKILL:frontend-design}}` Section 13). A plain `<table>` with a
`<caption>` is for small tables when the plan lists none.

- A `<button type="button">` inside each sortable `<th scope="col">` (not a clickable `<th>`,
  `<a>` or `role="button"`); its label stays the column name.
- `aria-sort="ascending"` or `"descending"` only on the sorted `<th>`: never `none`, never on
  the button. Draw the decorative arrow from `th[aria-sort]`.
- First press ascending, repeat toggles, a new column restarts. Focus stays on the button;
  announce "Sorted by Moons, descending, 8 rows".
- Compare text with `new Intl.Collator(undefined, { numeric: true, sensitivity: "base" })`;
  numbers and dates as numbers from `data-value` or `<time datetime>`, typed per column
  (`data-type`), read once per row.
- With Invoker Commands (`command="--sort"`), add the click path only when unsupported, or it
  sorts twice.

## Responsive table

- A wide table scrolls in `<div tabindex="0" role="region" aria-labelledby="cap">` with
  `overflow-x: auto` (2-D content may scroll sideways, WCAG 1.4.10); `<caption id="cap">`
  names both. The wrapper shows a focus ring.
- Sticky headers: `thead th` at `inset-block-start: 0` (`z-index: 1`) and the first column's
  `th scope="row"` at `inset-inline-start: 0`, each with a token background;
  `border-collapse: separate` keeps their borders. The wrapper is now their scroller: the
  header row sticks only if it also scrolls vertically (`max-block-size`).
- Keep table semantics: never `display: block`, `flex` or `grid` on `<table>`, rows or cells
  (some engines drop the roles), nor `display: none` on `<thead>`. Cards on narrow screens are a
  list built from the same data, or restore `role="table"`, `row`, `columnheader`, `rowheader`
  and `cell` on every element.
- Long cell text: `{{SKILLDIR:frontend-design}}/references/scroll-and-overflow.md` ›
  Single-Line Overflow.

## Drag a floating element

- A `<button type="button">` handle named with its keys ("Move notes panel, arrow keys"), with
  `touch-action: none` and `-webkit-user-select` plus `user-select: none` on the handle only.
  The element is `position: fixed`; a `<dialog>` or popover also needs `margin: 0`.
- `pointerdown` with the primary button records the offset and calls `setPointerCapture()`;
  clean up on `lostpointercapture`; drag after about 4 px. One clamp helper serves pointer and
  keyboard, again on resize. Arrow keys on the handle move about 15 px.
- WCAG 2.5.7: a path without dragging, such as a handle menu ("Dock left", "Move up").
  Announce in words ("Notes panel docked left"), not coordinates.

## Reorder by drag and drop

- `touch-action: none` only on the handle (on the list it traps scroll). Follow the one
  `pointerId` that started, captured.
- Compare the pointer in list coordinates (`clientY - top - clientTop + scrollTop`, the list
  `position: relative` so it is the `offsetParent`) with layout midpoints
  (`offsetTop + offsetHeight / 2`; mirrored in RTL rows), not `event.target` (capture
  retargets it).
- Lift the real item with `translate`, never a clone (duplicate ids, lost state); a drop
  marker in the gap, not shifting siblings, and none on its own slot.
- On release, move once if the spot changed; on the fallback path, re-capture the pointer and
  re-focus the handle. FLIP-animate `translate`, not under reduced motion. `Escape` cancels.
- Near a scroll edge, autoscroll each animation frame and recompute the spot.
- Keyboard path (WCAG 2.5.7): visible "Move up" and "Move down" buttons or an actions menu by
  default (they work in screen-reader browse mode); or a grab mode: Space picks up
  (`aria-pressed="true"`), arrows move in the visual direction, Space drops, Escape restores.
- After a move, focus stays on the handle (or the other button at an end), the item scrolls
  into view (`block: "nearest"`), and "Task 3, position 1 of 5" is announced, about 500 ms
  late when the move refocused.

## Swipe actions

- Every swipe has a visible button doing the same, named after the item ("Remove Item One",
  WCAG 2.5.1).
- Build swipes on native scroll snap (`pointermove` translation loses momentum and keyboard
  scrolling). With pointer events (a planned library): `touch-action: pan-y` on the row,
  commit past a distance threshold, snap back below it, `pointercancel` cancels.

### Swipe to remove

- `<ul role="list">` (Safari drops list semantics under `list-style: none`). Each row holds a
  track: three `100%` grid columns (spacer `::before`, content, spacer `::after`), all
  `scroll-snap-align: start`, with `overflow: scroll clip`, `scroll-snap-type: x mandatory`,
  `overscroll-behavior-x: none` (no back-swipe) and `scrollbar-width: none` (Newly available).
- Script adds an `is-ready` class that turns this CSS on, scrolls the track to the content
  (`scrollLeft = clientWidth`, negative in RTL) before observing, and redoes it on resize;
  `scroll-initial-target: nearest` (Limited, Chromium only) is the enhancement.
- An `IntersectionObserver` rooted at the track watches the content, thresholds `[0.2, 0.8]`:
  under 0.8 reveal the action, under 0.2 commit; above it the snap returns the row (cancel).
- Swipe and button share one guarded commit: move focus (next row's button, else the previous,
  else the list heading with `tabindex="-1"`), announce "Item One removed", collapse briefly
  (the recorded layout exception, only under `no-preference`, per
  `{{SKILLDIR:frontend-design}}/references/platform-motion.md` › Collapse and Expand; instant
  under reduced motion), remove. Offer Undo. In Safari, removing the row while the swipe's
  momentum runs passes the scroll to the next row: make the row `inert` and remove it a few
  seconds later.
- No `tabindex` on the track: arrow keys would commit with no confirmation.

### Swipe to reveal

- A wrapper with `grid-template-columns: 100% max-content` and the same snap: content first
  (`start`, at rest without script), then the panel (`end`) with real buttons.
- A visible "Actions for Notes" button with `aria-expanded` scrolls the panel in or out;
  Escape closes and refocuses it. Focus back in the content scrolls it back.
- Derive state from scroll so swipe and button agree: an `IntersectionObserver` (root: the
  wrapper) on the panel sets `aria-expanded` and makes the closed panel `inert`.

## Spatial navigation

- Only inside a composite widget with a matching role (`grid`, `listbox`, `tablist`, `tree`,
  `treegrid`), never on document flow. One Tab stop, roving tabindex.
- Per keypress, read the rects of the focused item and of candidates (focusable descendants
  passing `checkVisibility()`); never cache them.
- In direction only if its near edge is past the current far edge (`c.left >= cur.right - 1`
  for Right), not by centers. Prefer overlap on the other axis (smallest gap, then center
  offset); else minimize `gap + w * centerOffset`, w ≥ 2.
- No candidate: no `preventDefault()`, so the page scrolls. Found: prevent, move
  `tabindex="0"`, `focus()`, `scrollIntoView({ block: "nearest", inline: "nearest" })`.
- Skip modifier keys, `defaultPrevented`, and a `composedPath()[0]` matching `:read-write,
  select, input[type="range"], [role="slider"]`. No single-key shortcuts (WCAG 2.1.4).

## Highlight text ranges

- Detect `"highlights" in CSS`; put `Range`s on text nodes (a `TreeWalker` with `SHOW_TEXT`)
  in `CSS.highlights.set("search", new Highlight(...ranges))`. `::highlight(search)` takes
  text paint only (`color`, `background-color`, `text-decoration`, `text-shadow`; layout and
  `background-image` are ignored), from tokens.
- `set()` replaces that name; remove it with `delete()`, not `clear()`, which drops other
  components' highlights. `priority` orders overlaps.
- Assistive tech never sees highlights: meaningful ones use `<mark>`. Text 4.5:1 on it; it is
  3:1 against the page or underlined; errors add a wavy underline and text.
- Newly available: without it, plain text; if essential, wrap matches in `<mark>` built from
  text nodes with `textContent`, never `innerHTML`.

## States to test

- Each gesture by keyboard and single click; focus never on `<body>`; reduced motion; RTL;
  native and fallback paths in a real browser.
