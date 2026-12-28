# Frontend Design: Scroll Effects

> Part of the `frontend-design` skill. Read it when an effect follows the scroll position, a
> scroll snap or a programmatic scroll. "Section N" refers to the section map in the skill's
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

## Ground Rules

- **Engine.** Motion or GSAP when `DESIGN.md` or `plan.md` lists them
  ([motion-performance](motion-performance.md) Section 5); otherwise native CSS.
- **No `scroll` listener for a visual effect** (Section 5.D). Decorative without support:
  static, no fallback. Functional: `IntersectionObserver`. Non-visual work after scrolling
  (save the position, load more): `scrollend` (Newly available), with a passive, debounced
  `scroll` listener only as its fallback.
- **Reduced motion.** Every scroll-driven animation that moves, scales or reveals content, and
  smooth scroll, sits inside `@media (prefers-reduced-motion: no-preference)`. Styles outside it
  are the final, legible state. Timelines that only flip state (scroll hints, truncation flags)
  stay on: [scroll-and-overflow](scroll-and-overflow.md).
- Animate `transform` and `opacity`; never use `scroll-timeline-polyfill` (incomplete).

| Feature | Support | Without it |
| --- | --- | --- |
| Scroll-driven animations (`animation-timeline`, `view()`, `scroll()`) | Newly available | Static, or observer class |
| `scrollsnapchange`, `scrollsnapchanging` | Limited (Chromium only) | `IntersectionObserver` |
| `scroll-state(snapped)` query | Limited (Chromium only) | No highlight, or observer class |
| `scroll-initial-target` | Limited (Chromium only) | `scrollIntoView()` at load |
| Promise from `scrollIntoView()` | Limited (Chromium only) | `scrollend` wrapper |
| `scroll-axis-lock` | Limited (Chromium only) | Native axis locking |

## CSS Scroll-Driven Animations

- Detect with `@supports ((animation-timeline: view()) and (animation-range: entry))` (the
  range test filters partial support); same condition in `CSS.supports()`. Effects that use
  only `scroll()` timelines test `(animation-timeline: scroll()) and (animation-range: 0% 100%)`.
- Declare `animation-timeline` and `animation-range` after the `animation` shorthand, which
  resets them. Use the `auto` duration.
- `view()` tracks the element in its nearest scroller (`view(inline)` when horizontal);
  `scroll()` tracks a scroller's progress (`scroll(root)`, `scroll(self inline)`).
- A named timeline (`view-timeline: --x`, `scroll-timeline: --x`) when several elements share
  one driver or the driver is elsewhere; when it is neither the animated element nor its
  ancestor, add `timeline-scope: --x` on a shared ancestor.
- Ranges: `entry`, `exit`, `cover`, `contain`. Entry keyframes fill `backwards`, exit ones
  `forwards`. One `@keyframes` can hold both with range selectors (`entry 0%`;
  `entry 100%, exit 0%` as the resting state; `exit 100%`) and fill `both`.
- **Audit.** `ux_audit.py` ignores CSS timelines (`animation-timeline`, `view-timeline`,
  `scroll-timeline`): they run off the main thread and need no throttling. It fails only
  JavaScript scroll code (a scroll listener next to `scroll…progress`) without
  `requestAnimationFrame`, `throttle` or `debounce` ("Scroll-driven animation without
  throttling"). Never add a scroll listener or `requestAnimationFrame` to a CSS timeline.

```css
@media (prefers-reduced-motion: no-preference) {
  @supports ((animation-timeline: view()) and (animation-range: entry)) {
    @keyframes rise { from { opacity: 0; translate: 0 2rem; } }
    @keyframes recede { to { opacity: 0; scale: 0.9; } }
    .reveal {
      animation: rise auto linear backwards, recede auto linear forwards;
      animation-timeline: view();
      animation-range: entry, exit;
    }
  }
}
```

## Entry, Exit, Parallax and Scrollytelling

- Usually decorative: no fallback. When one carries meaning (a chart matching the step in
  view), a script that runs only when the `CSS.supports()` test fails and the `no-preference`
  query matches (`matchMedia`) sets the hidden starting class itself and toggles it from an
  `IntersectionObserver`.
- Parallax: a wrapper with `overflow: clip` declares `view-timeline: --scene`; each layer runs
  the same `translate` keyframes on `--scene` with its own distance (a custom property), or
  the same range start (`entry 25%`) with staggered ends. For `sibling-index()`, see
  [platform-motion](platform-motion.md).
- Scrollytelling: a named view timeline per tracked section, `timeline-scope` on the story
  wrapper, each panel bound to its section's timeline, one range per animation
  (`entry 25% cover 50%, exit 50% exit 75%`).

## Scroll Snap Highlights and Sync

Whether a carousel fits is this skill's call ([redesign](redesign.md) discourages the generic
ones). Structure, controls and auto-advance (WCAG 2.2.2):
`{{SKILLDIR:frontend-architecture}}/references/native-widgets.md`.

- A scroller with no focusable content takes `tabindex="0"` and a name (`role="region"` plus
  `aria-label`, or a labelled `<ul>`); a carousel track inside its named `<section>` takes
  `role="group"` instead (native-widgets › Carousel), never a region inside a region.
- `mandatory` snapping can strand content between snap points that is taller than the
  scrollport: use `proximity` for articles.
- **Snapped highlight**: `container: slide / scroll-state` on each snap target (in
  `@supports`), descendants styled in `@container slide scroll-state(snapped: x)` (or `y`,
  `inline`, `block`, `both`); scale and its transition under `no-preference`, a subtle
  color-only change may stay on. Not in the accessibility tree: never selection, never
  focus-like; focus ring (3:1) distinct, off-snap items at full contrast, avoid interactive
  content in snap items.
- **Snap events**: `scrollsnapchanging` gives the pending target mid-gesture
  (`snapTargetInline` or `snapTargetBlock`): a light class only. `scrollsnapchange` fires
  once settled: move `aria-current` there (`"true"` on gallery controls, `"location"` on
  table-of-contents links in a labelled `<nav>`).
- Neither is reliable for the initial or a restored position (Chromium may fire one while the page
  loads and none for the final place), and the default path is an `IntersectionObserver` rooted on
  the scroller. Carousel: a thin slice at the snap line (the center, or the
  start edge with `scroll-snap-align: start`), below. Article: `rootMargin: "-1px 0px 0px 0px"`, thresholds
  `[0, 0.9]`, and on each callback the heading whose bottom is nearest below the scrollport top
  (several headings intersect at once).

```js
// scroller: snap container; controls: its buttons, in slide order
const native = "onscrollsnapchange" in HTMLElement.prototype;
const items = [...scroller.children];

const mark = (target, settled) => {
  const index = items.indexOf(target);
  if (index < 0) return; // null target: keep the last state
  controls.forEach((control, i) => {
    control.classList.toggle("pending", i === index && !settled);
    if (!settled) return;
    if (i === index) control.setAttribute("aria-current", "true");
    else control.removeAttribute("aria-current");
  });
};

// The slice where a slide rests: just inside the start edge (the slide before touches the edge
// itself) or the center, as scroll-snap-align says
const startEdge = getComputedStyle(scroller).direction === "rtl" ? "0px -1% 0px -98%" : "0px -98% 0px -1%";
const slice = items[0] && getComputedStyle(items[0]).scrollSnapAlign.includes("start") ? startEdge : "0px -49%";
let seen = false;
const observer = new IntersectionObserver((entries) => {
  seen = true;
  for (const entry of entries) if (entry.isIntersecting) mark(entry.target, true);
}, { root: scroller, rootMargin: slice });
items.forEach((item) => observer.observe(item));

if (native) {
  // The observer covers initial and restored positions, then hands over to snap events
  const on = (type, settled) => scroller.addEventListener(type, (e) => {
    if (seen) observer.disconnect(); // an event may come before the first report
    mark(e.snapTargetInline, settled);
  });
  on("scrollsnapchanging", false);
  on("scrollsnapchange", true);
}
```

## Programmatic Scrolling

- Smooth only under `no-preference`: `html { scroll-behavior: smooth; }` inside the media
  query; in script, `behavior: "smooth"` only when it matches, else `"instant"`.
- `await target.scrollIntoView({ behavior })` (or `scroller.scrollTo()`), then the follow-up;
  never `setTimeout`. Without promise support `await` continues at once: fine for a decorative
  flash. When the follow-up must wait, test `result instanceof Promise`, else wait for
  `scrollend` on the scroller or 100 ms without a passive `scroll` event, whichever comes first
  (a target already in view fires neither). Interrupted scrolls resolve: keep a
  counter (`const id = ++latest`) and return after `await` when `id !== latest`. Chrome
  resolves early when the root scroller moves; never add a wrapper scroller to dodge it.
- Then `heading.focus({ preventScroll: true })` (heading with `tabindex="-1"`). Jumps are
  `<a href="#id">`; important text shown after the scroll is also set in the page's one polite
  live region (`{{SKILLDIR:frontend-architecture}}/references/accessibility.md`).

### Initial Scroll Target

- `scroll-initial-target: nearest` on one descendant renders its scroller already scrolled to
  it. First in DOM order wins; a URL fragment wins over it; it is instant. Reserve media
  sizes (`aspect-ratio`) so the target stays put.
- It moves the view, not focus: no `focus()` on load when content precedes it; offer a skip
  link or jump control. In a composite widget the target is the roving-tabindex start. A target
  that is not the expected start (an older pinned message) says why in text ("Pinned").
- Fallback (default path), end of `<body>`: if `!CSS.supports("scroll-initial-target",
  "nearest")`, `target.scrollIntoView({ behavior: "instant", block: "center" })`. In a nested
  scroller, where that call also scrolls the page, use `scroller.scrollBy()` by the gap between
  the centers of the target's and the scroller's `getBoundingClientRect()` instead.

## Two-Dimensional Panning

- Pan maps, zoomed images and canvases in a native scroller (`overflow: auto`), never with
  `transform`: it breaks scrollbars, clamping, arrow keys, observers and scroll timelines.
- `scroll-axis-lock: none` on the container itself (not inherited) stops axis locking;
  engines without it ignore it. Add `overscroll-behavior: contain`, `tabindex="0"`,
  `role="region"`, `aria-label` and a visible `:focus-visible` ring.
- Only if unrestricted panning is required: in `@supports not (scroll-axis-lock: none)`,
  `touch-action: pinch-zoom` (never `none`: WCAG 1.4.4) and `scrollLeft`/`scrollTop` moved
  from `wheel` (`passive: false`, skip `ctrlKey`) and pointer drags.

## States to Test

- Reduced motion: no scroll-linked motion, instant jumps, all content legible.
- No scroll-driven animations or snap events: content visible; `aria-current` follows the
  settled item, initial and restored positions too. Two quick jumps run one follow-up.
- Real browser: jsdom lacks layout, scroll timelines and real observers.
