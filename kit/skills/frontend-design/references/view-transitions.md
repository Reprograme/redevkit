# Frontend Design: View Transitions

> Part of the `frontend-design` skill. Read it when a state change or a page navigation should
> animate from one view to the next. "Section N" refers to the section map in the skill's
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

## When to Use

- A SPA that lists Motion in `DESIGN.md` or `plan.md` uses its `layout` and `layoutId`
  ([motion-performance](motion-performance.md) Section 5.D). View Transitions are the
  dependency-free path and the only one between documents (MPA, Astro).
- `MOTION_INTENSITY` and Section 5's motive rule decide how much. Name only what the user
  tracks (hero image, title). Other motion: [platform-motion](platform-motion.md).

## Reduced Motion

- Between documents, declare `@view-transition` only inside
  `@media (prefers-reduced-motion: no-preference)`: under `reduce`, navigation is instant.
- In one document, keep every custom animation inside `no-preference` and disable the default
  morph and cross-fade under `reduce`. A custom animation declared outside `no-preference`
  outranks this override and keeps sliding.

```css
@media (prefers-reduced-motion: reduce) {
  ::view-transition-group(*),
  ::view-transition-old(*),
  ::view-transition-new(*) {
    animation: none;
  }
}
```

## Same-Document Transitions

- `document.startViewTransition(update)` (Newly available) snapshots, runs `update`, snapshots
  again and animates in the top layer. Without the API, run `update` directly.
- The new snapshot waits only for `update` and the promise it returns: in React, wrap the state
  change in `flushSync`; in Vue, make `update` `async` and await `nextTick()`.
- Starting another transition skips the running one and rejects its `ready`: catch it.
- Same `view-transition-name` before and after: the elements morph. A duplicate name in one
  state skips the whole transition (the DOM still updates).
- List to detail: only the clicked item gets the detail's name (a class added before the
  transition), removed when the way back has `finished`; stale names break the next one.
- Morphing text: `width: fit-content` in both states. Changing aspect ratio: `height: 100%` on
  `::view-transition-old(x)` and `::view-transition-new(x)`, then `object-fit`.
- Never name an element mid-animation: snapshots freeze it.
- Focus does not move: when `finished` settles (or after the fallback update), focus the new
  view's heading (`tabindex="-1"`). Await `finished` so the helper resolves after the
  transition and a failed `update` rejects to the caller, as in the fallback path.

```js
async function swapView(update, getHeading, types = []) {
  if (!document.startViewTransition) {
    await update();
    getHeading()?.focus();
    return;
  }
  const typed = types.length > 0 && "types" in ViewTransition.prototype;
  const vt = document.startViewTransition(typed ? { update, types } : update);
  vt.ready.catch(() => {});
  vt.updateCallbackDone.catch(() => {}); // the caller gets the same error from `finished`
  await vt.finished.finally(() => getHeading()?.focus());
}
```

## Directional Transitions

- Pass `types` (`["forward"]`, `["backward"]`) and match them with
  `:active-view-transition-type()`; back plays the opposite slide. Types are Newly available:
  without them the helper above starts an untyped cross-fade.
- Slide with `translate` keyframes on an eased curve, never the `linear` keyword.
- Between documents, set types per page in `@view-transition { types: ...; }` or in a
  `pagereveal` listener from `navigation.activation` (Navigation API, Newly available; without
  it, the default cross-fade).

```css
@media (prefers-reduced-motion: no-preference) {
  html:active-view-transition-type(forward, backward) {
    --dir: 1;
    &::view-transition-old(root) { animation: slide-out 0.3s ease-in-out both; }
    &::view-transition-new(root) { animation: slide-in 0.3s ease-in-out both; }
  }
  html:active-view-transition-type(backward) { --dir: -1; }
}
@keyframes slide-out { to { translate: calc(var(--dir) * -100%) 0; } }
@keyframes slide-in { from { translate: calc(var(--dir) * 100%) 0; } }
```

## Cross-Document Transitions

- Both pages opt in, inside `no-preference`: `@view-transition { navigation: auto; }`.
  Same-origin only. Newly available: in older browsers navigation is instant, the default path.
  Detect with `"onpagereveal" in window`.
- Name shared elements in CSS. A name that depends on the previous page is set in a
  `pagereveal` listener registered before first render (an inline script, or
  `async blocking="render"`) and cleared after `finished`: stale names break later transitions
  and the back/forward cache. `event.viewTransition` is `null` when none runs (reduced motion
  included): return early.
- Stabilize the new page before its snapshot:
  - Head CSS already blocks rendering; an injected stylesheet, or a tiny `async` or module
    script that sets layout, needs `blocking="render"` (the theme script of
    [color-theming](color-theming.md) › Theme Toggle is classic inline and already blocks).
    Never analytics or ads.
  - `<link rel="expect" href="#main" blocking="render">` waits until that `id` is parsed.
    Above-the-fold elements only; `media` picks them per viewport.
  - Pixels are not awaited: a morphing image needs `width`/`height`, a placeholder background
    and a preload (`{{SKILLDIR:performance-profiling}}/references/loading.md`).
  - After about 4 s of blocking the transition is skipped (`ready` rejects; catch it).
    Blocking also delays assistive technology: keep it minimal.

## Lists and Card Groups

- Each tracked item gets a unique `view-transition-name` and a shared `view-transition-class`
  (Newly available), styled once with `::view-transition-group(.card)`. Keep framework keys
  stable so nodes survive.
- `::view-transition-new(.card):only-child` is an added item (ease out);
  `::view-transition-old(.card):only-child` a removed one (ease in).
- When only items move, `:root { view-transition-name: none; }` and
  `::view-transition { pointer-events: none; }` keep the page interactive.

```css
.card { view-transition-class: card; }
@media (prefers-reduced-motion: no-preference) {
  ::view-transition-new(.card):only-child { animation: fade-in 0.3s ease-out both; }
  ::view-transition-old(.card):only-child { animation: fade-out 0.2s ease-in both; }
}
@keyframes fade-in { from { opacity: 0; } }
@keyframes fade-out { to { opacity: 0; } }
```

## Scoped Component Transitions

- `element.startViewTransition(update)` confines snapshot and overlay to that subtree: the page
  stays interactive, fixed headers and popovers stay on top, components run concurrently.
- Limited (Chromium only): detect `"startViewTransition" in Element.prototype`. Fallback: update
  without animation; `document.startViewTransition()` only when a full-page transition is
  acceptable there (it blocks the page, covers fixed and top-layer elements, runs one at a time).
- Names are unique per scope. `view-transition-name: match-element` follows node identity:
  move nodes, never rebuild them with `innerHTML`.
- The scope animates its own box and clips children when it clips overflow: never set its
  `view-transition-name: none`. A clipped container inside needs
  `view-transition-group: contain` and `overflow: clip` on `::view-transition-group-children()`.
- `view-transition-scope: all` on repeated components hides their names from outer
  transitions. Re-triggering a scope skips its running transition (catch `ready`). Removing a
  focused item: focus a neighbor inside the update callback.

## States to Test

- Reduced motion on and off; browsers without each API; focus after each transition; rapid
  triggers; back and forward; a slow page. jsdom-like emulations lack View Transitions: use a
  real browser.
- `ux_audit.py` "Routing detected without page transitions" accepts View Transitions
  (`@view-transition`, `startViewTransition`, `view-transition-name`, a `viewTransition` prop,
  `<ViewTransition>`).
