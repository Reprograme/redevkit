# Frontend Architecture: Native Overlays

> Part of the `frontend-architecture` skill. Read it when building dialogs, drawers, popovers,
> menus, tooltips or toasts.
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

## Pick the element

| Overlay | Use |
| --- | --- |
| Blocks the page (default): confirm, form | `<dialog>` with `showModal()`, never `show()` |
| Panel beside the page: find bar | `<dialog popover>`, or `show()` outside the top layer |
| Menu, dropdown, tooltip, toast | A semantic element with `popover`, not `<dialog>` |

`popover="auto"` light-dismisses (outside click, `Escape`) and closes other `auto` popovers
except its ancestors; `manual` closes only from code or a button; `hint` closes other hints only.
The top layer ignores ancestors' `z-index` and `overflow`. Animation:
`{{SKILLDIR:frontend-design}}/references/platform-motion.md`.

## Modal dialog

```html
<button type="button" command="show-modal" commandfor="confirm">Delete</button>
<dialog id="confirm" aria-labelledby="confirm-title">
  <h1 id="confirm-title">Delete this item?</h1>
  <form method="dialog">
    <button value="cancel" autofocus>Cancel</button>
    <button value="delete">Delete</button>
  </form>
</dialog>
```

- `showModal()` makes the page inert, contains focus, closes on `Escape` and back gestures,
  and returns focus to the invoker: no `role="dialog"`, `aria-modal`, focus trap or `Escape`
  handler.
- Name it with `aria-labelledby` to its heading (an `<h1>`, first in scope) or `aria-label`;
  keep a visible close button. `autofocus` the first field, or the safe action when destructive.
- Read `returnValue` on `close`, then reset it to `""`. Set `display` only on `dialog[open]`.
  A widget inside that handles `Escape` (combobox, menu) calls `preventDefault()` on that
  `keydown`, or the dialog closes too.
- `closedby`: absent or `closerequest` (modal default), `any` (adds backdrop click), `none`.
  Progressive enhancement, no JavaScript fallback; a non-modal dialog that light-dismisses is
  `<dialog popover="auto">` instead. If the spec requires backdrop close and the policy does not
  cover `closedby`, script it on every engine, without `closedby="any"` (a browser can expose
  `closedBy` before `any` works): close when `pointerdown` and `pointerup` both land outside `getBoundingClientRect()`.
- Guard unsaved changes in `cancel` (`requestClose()` fires it too), not `closedby="none"`
  alone; explain a refusal in reserved space the focused button's `aria-describedby` names.
  `cancel` may not be cancelable on a repeated `Escape` without user activation: also autosave
  or keep the draft.

Page scroll: contain it on the dialog and its backdrop. No JavaScript lock, and no
`overflow: hidden` or `position: fixed` on `html` or `body`: they remove the scrollbar (layout
shift), can jump the scroll position and break `position: sticky`.

```css
dialog:modal { overscroll-behavior: contain; }
dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }
```

The `::backdrop` needs `overflow: hidden` to become a scroll container that honors
`overscroll-behavior`. Containment on containers that do not overflow is Limited and cannot be
detected (`@supports` reports true everywhere): it is a progressive enhancement. Without it,
scrolling over the backdrop can still move the page, while focus and clicks stay blocked.

## Popover and Invoker Commands

- `commandfor` plus `command`: `toggle-popover`, `show-popover`, `hide-popover`, `show-modal`,
  `close`, `request-close`, or a custom `--name`. `popovertarget` is the older popover form;
  never both for one popover (double toggle).
- In a `<form>`, a command button needs `type="button"`; do not mix `command="close"` and
  `<form method="dialog">`. Put each popover right after its trigger.
- `command`, `toggle` and `beforetoggle` do not bubble: listen on the target or capture on an
  ancestor. In shadow DOM, read `event.composedPath()[0]`.
- Custom commands have no semantics: add `aria-pressed`, `aria-expanded`, `aria-haspopup`
  (the target's real role) or `aria-disabled="true"` (keeps focus). Any trigger that carries
  `aria-expanded` (menus included) syncs it from `toggle`, not the click.
- Focus returns to the invoker only when the root `auto` popover closes; for nested or
  `manual` popovers, focus the trigger before hiding.
- Moving an open dialog or popover with `insertBefore()` drops a modal dialog out of the top
  layer (still `open`, no longer modal) and hides a popover: use `moveBefore()`; otherwise call
  `close()` then `showModal()` on a dialog that matched `:modal`, and `showPopover()` on a
  popover ([dom-interaction-patterns](dom-interaction-patterns.md)).

## Anchored position

The invoker (`popovertarget`, `commandfor`, `interestfor`, `showPopover({ source })`) is the
implicit anchor; an explicit `anchor-name` is per instance. Use logical `position-area`
keywords only. Every anchored rule, the `inset`/`margin` reset included, sits inside
`@supports`, or the popover lands at (0, 0) where anchoring is missing.

```css
@supports (position-area: block-end) {
  .dropdown[popover] {
    inset: auto;
    margin: 0;
    position-area: block-end span-inline-end;
    position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
  }
}
```

- Fallback: a tooltip stays centered or becomes a bottom sheet. A menu never ships centered:
  in `toggle`, place the `position: fixed` menu from the trigger's rectangle, clamped.
- An arrow that follows the flip: `container-type: anchored` and
  `@container anchored(fallback: flip-block)` on a child; otherwise no arrow.
- An overlay must not fully hide the focused element (WCAG 2.4.11); Tab does not close `auto`.

## Menus

Interaction decides the role. Arrow keys and one Tab stop: `role="menu"`, for application-style
menus only. Site navigation is a list of links without menu roles (navbar in
[native-widgets](native-widgets.md)); a button group in a popover gets none either.

- Trigger: `<button type="button" aria-haspopup="menu" aria-expanded="false"
  commandfor="m1" command="toggle-popover">`; popover `m1` follows it, holding a
  `<div focusgroup="menu nomemory">` named by the trigger: `<button type="button">` commands,
  `<a href>` links, `<hr>` separators, `menuitemcheckbox`/`menuitemradio` with `aria-checked`.
- `focusgroup` infers `menu` and `menuitem`. Its fallback is the default path: for the
  `<div focusgroup>` markup above, script sets `role="menu"` on the group and `role="menuitem"`
  on the plain buttons and links, and runs a manual roving tabindex (arrows, `Home`, `End`).
- In list markup the roles are static, never set by script: `role="menu"` on the list, a
  `<button type="button" role="menuitem">` in each `<li role="none">`; never a handler on the
  `<li>`. `accessibility_checker.py` accepts a click handler on a `<li>` only with an interactive
  role, `tabindex` and a key handler, and fails `<li onclick role="menuitem">` without them: the
  inner button needs none of that.
- Tab reaches the trigger without opening it. A keyboard open focuses the first item, a pointer
  open keeps focus on the trigger, `ArrowDown` opens and enters. Move focus in `toggle`,
  not `command`. `Escape` closes one level; Tab or a command closes all.
- Submenus: `popover="auto"` after their trigger, inside the parent group, never covering it.
  `ArrowRight` enters; `ArrowLeft`/`Escape` close one level (`stopPropagation()`). Their
  trigger only opens the submenu, never also runs an action. Pointer diagonals need a safe
  triangle, not a static bridge.
- Checkbox items: `Enter` toggles and closes, `Space` toggles and stays. Hover calls `focus()`.

Context menu: one menu per item, plus an always-visible button (24 by 24 CSS px minimum, named
with the item); right-click alone only if the actions exist elsewhere. Open it from `contextmenu`,
which the Menu key and Shift+F10 also send (with no pointer event), at a zero-size
`position: fixed` anchor inside the item. Never test `ctrlKey`: on Windows, Ctrl+click is a click.

```js
// Once per page. Light dismiss closes a popover opened while a pointer is still down.
let pressed = false;
let pending = null;
addEventListener("pointerdown", () => { pressed = true; pending = null; }, true);
for (const type of ["pointerup", "pointercancel"]) {
  addEventListener(type, () => { pressed = false; if (pending) setTimeout(pending); pending = null; }, true);
}

item.addEventListener("contextmenu", (event) => {
  event.preventDefault();
  const { clientX, clientY } = event; // a keyboard event carries the focused element's position
  const open = () => {
    anchor.style.left = `${clientX}px`;
    anchor.style.top = `${clientY}px`;
    menu.showPopover({ source: anchor });
  };
  if (pressed) pending = open; // macOS, Linux and touch fire contextmenu before the release
  else open();
});
```

## Tooltips, toggletips and hovercards

A tooltip clarifies a control; a toggletip ("i" or "?" button) holds optional or longer text;
text needed to act stays inline; a hovercard previews a link. `popover="hint"` is Newly available,
but `interestfor` (on `<button>` or `<a>`) is Limited (Chromium only): the scripted fallback is
the default.

- Toggletip: a named button with `interestfor`, `popovertarget` and
  `popovertargetaction="show"` (hover opened it already); `hint` keeps open menus open.
- A script run at load, before any polyfill and again for new content, sets ARIA. Hint equal to
  the trigger's name: nothing. Nameless trigger: `aria-labelledby`. Trigger that opens it:
  `role="tooltip"` and `aria-expanded` from `toggle`. Trigger that acts: `role="tooltip"` and
  `aria-describedby`. Never `aria-haspopup`, a live region, overriding author ARIA, or moving
  focus on interest (WCAG 3.2.1). Descriptions may go unread: hints hold optional content.
- WCAG 1.4.13: dismissible (`Escape`), hoverable, persistent. `interest-delay` defaults to
  0.5 s; use `interest-delay-start: 0s` while one is open (via `:has()`).
- Hovercards (`<a href interestfor>`, no duplicate link inside) and action previews
  (`interest`/`loseinterest`) are never the only access and are not announced.
  Page morph: `{{SKILLDIR:frontend-design}}/references/view-transitions.md`.
- Fallback: show the hint on `pointerenter`/`focusin`, hide it on `pointerleave`/`focusout`/
  `Escape`, with delays. Unsupported `hint` acts as `manual`: hide it on loss of interest; a
  toggletip switches to `auto` in a capturing `beforetoggle` (retyping an open popover closes
  it).

## Toasts

- Non-critical status only. An error that needs action is inline or a dialog, never a toast.
- Each toast is `popover="manual"` inside one named container
  (`<section aria-label="Notifications">`); the top layer ignores the container's layout, so
  position each toast yourself. Announce its visible text (plus "Actions available") through
  the page's one polite live region ([accessibility](accessibility.md)).
- Prefer persistent toasts with a close button; never take focus on show. Auto-dismiss pauses
  while focus or the pointer is inside. Closing a focused toast focuses the next one or goes
  back. Actions in a toast also exist elsewhere.
- None inside or behind a modal (queue them). Content survives 200% text and 320 px reflow.

## Navigation drawer

- Modal `<dialog>` with `aria-label`, close button with `autofocus`, trigger `aria-expanded` in
  sync. When the same element is also a persistent sidebar: `popover="manual"` plus
  `role="dialog"` (removed while it is a sidebar), and by hand `inert` on the rest,
  `aria-modal="true"`, `Escape` and focus return.
- Swipe: two scroll-snap stops (sheet, full-width spacer), `overscroll-behavior: none`, sheet
  `100svh`. Close by scrolling to the spacer; an `IntersectionObserver` calls `close()` once
  the sheet is gone, never before.
- A `click` outside the sheet closes, not `closedby="any"` (it skips the slide); `cancel`
  slides out after `preventDefault()`. Backdrop fade that follows the drag: register
  `--drawer-backdrop` with `@property` (a `<number>`, `inherits: true`: `::backdrop` inherits
  it from the dialog, and a non-inherited one stays at its initial value there), animate it
  from 1 to 0 on the dialog
  with the scroller's named `scroll-timeline` (`timeline-scope` on the dialog), and set
  `opacity: calc(var(--drawer-backdrop) / 2)` on `::backdrop`, all inside
  `@supports ((animation-timeline: scroll()) and (animation-range: 0% 100%))` (timelines:
  `{{SKILLDIR:frontend-design}}/references/scroll-effects.md`); without support, a static dim.

## Searchable hidden content

Prefer `<details>`, which find-in-page and fragment links open
([native-widgets](native-widgets.md)). `hidden="until-found"` suits full styling, remote
controls or no re-hiding; sync `aria-expanded` in `beforematch` (it bubbles). Style a child,
never its `display` or `visibility`; no secrets. Fallback where nothing else reveals the
content: remove `hidden`, fix ARIA; show exclusive panels in sequence with anchor links. Tabs
and accordions, whose own controls reveal it, may degrade to plain `hidden`.

## Feature detection and fallback

Widely available: `<dialog>`, `inert`, `:has()`, `<details>`. Newly available: Popover
(`Object.hasOwn(HTMLElement.prototype, "popover")`), Invoker Commands
(`"commandForElement" in HTMLButtonElement.prototype`), `closedby` (probe: set
`closedby="none"` on a detached `<dialog>` and read `.closedBy` back; the property alone is true
in Safari 26.2, which lacks a working implementation), `popover="hint"` (probe: set the
attribute, read `.popover`). Limited, no Safari: `hidden="until-found"`
(`"onbeforematch" in HTMLElement.prototype`), `moveBefore()`
(`"moveBefore" in Element.prototype`). Limited, Chromium only: Interest Invokers
(`"interestForElement" in HTMLButtonElement.prototype`), `focusgroup`
(`"focusGroup" in HTMLElement.prototype`), anchored container queries (`@supports`). Anchor
positioning is Newly available, `position-area`, `position-try-fallbacks` and the invoker's
implicit anchor included. Early engines shipped `anchor-name` with older property names, so
`position-area` rules stay in `@supports (position-area: block-end)`; `anchor()`-only rules may
use `@supports (anchor-name: --a)`.

Polyfills (`@oddbird/popover-polyfill`, `invokers-polyfill`, `interestfor`,
`@oddbird/css-anchor-positioning`) are pinned dependencies, loaded with `import()` after a
failed check, only when `plan.md` or `tasks.md` lists them; otherwise ship the fallback and
return the polyfill as a recommendation. Never a CDN.

- Invoker Commands without polyfill: popovers use `popovertarget`; the rest get one delegated
  `click` listener (skip `defaultPrevented`, resolve `button.getRootNode().getElementById()`)
  calling the `command` handler's code. One path only. Neither this listener nor the polyfill
  sets ARIA: sync `aria-expanded` or `aria-pressed` yourself.
- Popover polyfill: `setAttribute("popover", ...)` until it loads; style
  `:is(:popover-open, .\:popover-open)` but query `:popover-open` alone; hide early with
  `@supports not selector(:popover-open) { [popover]:not(.\:popover-open) { display: none } }`.
- `interestfor`: `:is(:interest-source, .interest-source)`; delays via `--interest-delay-*`.
- Anchor polyfill: explicit unique `anchor-name`/`position-anchor`, `anchor()` insets instead
  of `position-area` with fallbacks, no `@supports` around its rules. Where
  `ToggleEvent.prototype` lacks `source` (Newly available), `showPopover({ source })` sets no
  implicit anchor: give those explicit names too.

Test native and fallback paths in a real browser.
