# Performance: Responsiveness and Rendering

> Part of the `performance-profiling` skill. Read it when interactions feel slow (INP), long
> tasks block the main thread, or a large page renders or scrolls slowly.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

Thresholds are in Section 2 of the skill. Prove each change as [Evidence](#evidence) says.

## Long Tasks

| Work in one task | Action |
| --- | --- |
| Under 50 ms | Run it synchronously |
| 50 to 250 ms | Slice it and yield to the main thread |
| Over 250 ms | Move it to a Web Worker ([heavy-compute](heavy-compute.md)) |

- Update the UI first (visible feedback), then run the heavy part in a later task.
- Yield by time, never every N items: item cost varies. The check runs after each item, so use a
  deadline of about 40 ms to stay under 50; split an item that takes more than the 10 ms left.
- `scheduler.yield()` resumes at the front of the queue; a `setTimeout(0)` continuation waits
  behind every queued task. The Scheduler API is Limited (no Safari): keep the fallback.
- Read layout before writing styles (rule 7.1 of `{{SKILL:nextjs-react-expert}}`); no heavy
  `setInterval` polling.

```js
const yieldToMain = () =>
  globalThis.scheduler?.yield
    ? scheduler.yield()
    : new Promise((resolve) => setTimeout(resolve, 0));

export async function processAll(items, processItem) {
  let deadline = performance.now() + 40;
  for (const item of items) {
    processItem(item);
    if (performance.now() >= deadline) {
      await yieldToMain();
      deadline = performance.now() + 40;
    }
  }
}
```

## Task Priorities

`scheduler.yield()` splits one running task; it does not order separate streams of work.
`scheduler.postTask(callback, { priority })` does:

| Priority | For |
| --- | --- |
| `user-blocking` | Input handling, critical rendering |
| `user-visible` (default) | Visible, non-blocking work |
| `background` | Analytics, indexing, prefetching |

- To cancel or re-prioritize queued work, pass `signal` from a `TaskController` (`abort()`,
  `setPriority()`). Never pass `priority` with `signal`: it fixes the priority, so
  `setPriority()` stops applying (`abort()` still works).
- A `postTask()` callback over 50 ms still blocks: `await scheduler.yield()` inside it; the
  continuation keeps the task's priority and signal.
- Fallback (no Safari): to only push work out of the current task, `setTimeout(callback, 0)`,
  checking `signal?.aborted` first. Code that relies on priority order or `setPriority()` needs
  the `scheduler-polyfill` package: a pinned dependency listed in the plan, loaded after
  detection fails ([loading](loading.md) › Conditional Dependencies).

## Work After Scroll

- Run non-visual work that depends on the scroll position (load more items, analytics,
  measurements) on `scrollend`, never in `scroll`. It fires once scrolling has settled and the
  finger is up.
- Visual scroll effects: `{{SKILLDIR:frontend-design}}/references/motion-performance.md`
  Section 5.D (no `scroll` listeners) and
  `{{SKILLDIR:frontend-design}}/references/scroll-effects.md` (scroll-driven animation,
  `scrollsnapchange` and `scrollsnapchanging`).
- `scrollend` is Newly available. Fallback: a passive `scroll` listener with a 100 ms debounce.

```js
// Returns a cleanup function; the handler gets the event (the last `scroll` in the fallback)
export function onScrollEnd(target, handler) {
  if ("onscrollend" in window) {
    target.addEventListener("scrollend", handler);
    return () => target.removeEventListener("scrollend", handler);
  }
  let timer;
  const onScroll = (event) => {
    clearTimeout(timer);
    timer = setTimeout(() => handler(event), 100);
  };
  target.addEventListener("scroll", onScroll, { passive: true });
  return () => {
    clearTimeout(timer);
    target.removeEventListener("scroll", onScroll);
  };
}
```

## Deferring Rendering

| Goal | Use | Rule |
| --- | --- | --- |
| Skip rendering heavy blocks below the fold (feeds, comments, long sections) | `content-visibility: auto` with `contain-intrinsic-size: auto <size>` | Never in the initial viewport; only on large, complex pages |
| Isolate reflow in visible regions (board columns, grid rows, widgets) | `contain: layout style paint` | Changes inside reflow only the box, unless they change its size; `paint` clips overflow (menus, drag previews, focus rings) and both make it the containing block for `position: fixed`: drop `paint` when content must overflow |
| Keep inactive views ready | `content-visibility: hidden` | [Cached SPA Views](#cached-spa-views) |
| Collapsed text that find-in-page reaches | `hidden="until-found"` | `{{SKILLDIR:frontend-architecture}}/references/native-overlays.md` › Searchable hidden content |

```css
.feed-item {
  content-visibility: auto;
  contain-intrinsic-size: auto none auto 30rem;
}
```

- `contain-intrinsic-size` is required: without it a skipped element collapses to 0 and the
  scrollbar jumps. `auto` remembers the real size after the first render. Estimate from the
  content in `rem` or `lh`, an average when items vary. A single value sets the width too;
  `auto none` before the height (or `contain-intrinsic-block-size`) leaves the width to layout.
- Some assistive technology setups drop off-screen `auto` content from the accessibility tree
  or sequential navigation: test Tab order across the boundary. `hidden` removes content from
  the accessibility tree and find-in-page.
- `content-visibility` is Newly available. `auto` needs no fallback (ignored); `hidden` does
  (below).

## Pausing Off-Screen Work

- An element with `content-visibility: auto` fires `contentvisibilityautostatechange` when the
  browser starts or stops rendering it. `event.skipped` true: pause canvas or WebGL loops,
  animations and polling. False: resume (rendering starts just before it is visible).
- Listen on the element, or on an ancestor with `{ capture: true }`: it does not bubble in
  every engine. Without `content-visibility`, use an `IntersectionObserver` with a
  `rootMargin`.
- Use `IntersectionObserver` for application logic (infinite scroll, lazy data). Also pause
  when the whole page is hidden (`visibilitychange`).

```js
canvasSection.addEventListener("contentvisibilityautostatechange", (event) => {
  if (event.skipped) stopLoop();
  else startLoop();
});
```

## Cached SPA Views

Outside React, keep a few inactive views rendered but skipped, so switching back is instant.
In React, `<Activity mode="hidden">` keeps a view's state and DOM, hidden with `display: none`
(rule 6.7 of `{{SKILL:nextjs-react-expert}}`). Animating the
change is a separate topic: `{{SKILLDIR:frontend-design}}/references/view-transitions.md`.

```css
.cached-view[inert] {
  content-visibility: hidden;
}

@supports not (content-visibility: hidden) {
  .cached-view[inert] {
    display: none;
  }
}
```

- Mark inactive views `inert` (out of the tab order and the accessibility tree) and move focus
  to the new view, for example its heading with `tabindex="-1"`.
- The view's own box (padding, border, background) still paints; keep view containers bare.
- Memory is the cost: each cached view keeps its DOM, listeners and state. Cache a small fixed
  set (3 to 5 tabs); with dynamic routes, evict the least recently used views.

## Evidence

The Lighthouse navigation run shows TBT, the lab proxy, not INP.

| Change | Proof |
| --- | --- |
| Yielding, priorities, `scrollend` | Lab: a Performance panel trace of the interaction, no task over 50 ms. Field: INP and its subparts ([field-measurement](field-measurement.md)) |
| `content-visibility`, `contain` | Lab: rendering and layout time in traces of the load and the interaction; no layout shift while scrolling |
| Paused off-screen work, cached views | Lab: CPU while the element is off-screen; view switch time; heap size with every view cached |
