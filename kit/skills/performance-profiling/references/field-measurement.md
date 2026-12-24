# Performance: Field Measurement

> Part of the `performance-profiling` skill. Read it when you need real-user data: Core Web
> Vitals in the field, INP causes, heavy scripts, SPA route metrics or analytics beacons.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

Section 2 of the skill sets the thresholds and asks for field data on INP; the Lighthouse
navigation run measures neither INP nor SPA route changes. Compare the 75th percentile over
equal periods before and after a change.

## Collecting Core Web Vitals

- Without a RUM product, use `web-vitals` (`onLCP`, `onINP`, `onCLS`); its
  `web-vitals/attribution` build adds the diagnostics below. It is optional: a pinned
  dependency listed in the plan.
- No-library path: `PerformanceObserver` with `buffered: true` on `largest-contentful-paint`,
  `layout-shift` and `event`. INP from raw Event Timing has many edge cases: report the slowest
  interactions and record that the value approximates INP.
- Keep collection and sending in plain modules imported once by the app entry, outside React
  components (`react_performance_checker.py` flags `fetch` inside `useEffect`).
- Event Timing is Newly available; where it is missing, INP cannot be measured.

## Diagnosing INP

Start with the subparts `web-vitals/attribution` reports for the INP interaction:

| High subpart | Means | Next step |
| --- | --- | --- |
| `inputDelay` | Other work was running (long tasks, third parties, hydration) | [Heavy Scripts](#heavy-scripts), then break up or defer that work |
| `processingDuration` | The interaction's own handlers | Show the update, then yield ([responsiveness-rendering](responsiveness-rendering.md)) |
| `presentationDelay` | Rendering the next frame | The style and layout split below; smaller DOM; `contain` |

- Frame entries (`attribution.longAnimationFrameEntries`) carry `styleDuration` and
  `layoutDuration`; the script entry (`longestScript.entry`) carries the `forced*` fields.
  High `styleDuration` or `forcedStyleDuration`: costly selectors or wide style invalidation.
  High `layoutDuration` or `forcedLayoutDuration`: geometry cost or layout thrashing. Where the
  split fields are missing, use `forcedStyleAndLayoutDuration` and
  `totalStyleAndLayoutDuration`.
- These come from Long Animation Frames, Limited (Chromium only): data from those users only,
  but the causes usually hold everywhere. Prefer it to the JS Self-Profiling API, which costs
  more at runtime.

```js
// inp.js
import { onINP } from "web-vitals/attribution";
import { queueMetric } from "./beacon.js";

onINP(({ id, value, navigationType, navigationURL, attribution: a }) => {
  const script = a.longestScript?.entry;
  let styleDuration = 0; // rendering work summed over the interaction's frames
  let layoutDuration = 0;
  for (const frame of a.longAnimationFrameEntries) {
    styleDuration += frame.styleDuration ?? 0;
    layoutDuration += frame.layoutDuration ?? 0;
  }
  queueMetric({
    name: "INP",
    id, // one per page visit: the server's grouping key
    value,
    navigationType,
    navigationURL,
    target: a.interactionTarget,
    inputDelay: a.inputDelay,
    processingDuration: a.processingDuration,
    presentationDelay: a.presentationDelay,
    scriptPhase: a.longestScript?.subpart,
    scriptURL: script?.sourceURL,
    scriptFunction: script?.sourceFunctionName,
    forcedStyle: script?.forcedStyleDuration,
    forcedLayout: script?.forcedLayoutDuration,
    styleDuration,
    layoutDuration,
    forcedStyleAndLayout: script?.forcedStyleAndLayoutDuration, // fallbacks where the split is missing
    styleAndLayout: a.totalStyleAndLayoutDuration,
  });
});
```

`onINP` calls back each time the page hides with a new value, so one visit sends several events.
The server keeps only the last value per `id` and computes the 75th percentile over those.

## Heavy Scripts

Find the scripts that cost most over the whole visit:

```js
const totals = new Map();
if (PerformanceObserver.supportedEntryTypes?.includes("long-animation-frame")) {
  new PerformanceObserver((list) => {
    for (const frame of list.getEntries()) {
      for (const { sourceURL, duration } of frame.scripts) {
        const t = totals.get(sourceURL) ?? { count: 0, duration: 0 };
        totals.set(sourceURL, { count: t.count + 1, duration: t.duration + duration });
      }
    }
  }).observe({ type: "long-animation-frame", buffered: true });
}

export const heavyScripts = () =>
  [...totals].filter(([, t]) => t.duration > 100).sort((a, b) => b[1].duration - a[1].duration);
```

Send the top entries once, in the page's last beacon, not the raw entries.

## SPA Routes

LCP stops at the first interaction and INP ends at the next frame: client-side route changes
and content painted after a `fetch` escape both.

- `web-vitals` with `{ reportSoftNavs: true }`, in a version that supports it, reports LCP, CLS
  and INP per route, each with `navigationType` and `navigationURL`.
- The entries behind it, `soft-navigation` and `interaction-contentful-paint`, are Limited
  (Chromium only). Detect them in `PerformanceObserver.supportedEntryTypes`, observe with
  `buffered: true`, and keep the hard-load observers running for every browser.
- By hand: on each `soft-navigation` entry, finalize the previous route and seed the new
  route's LCP with `entry.getLargestInteractionContentfulPaint()`. Then accept
  `interaction-contentful-paint` entries whose `interactionId` (not `navigationId`) matches.
  Report `entry.duration`: timestamps count from the hard load. Finalize the last route when
  the page is hidden.
- Never poll `performance.getEntriesByType("soft-navigation")`: it keeps only the first 50.

## Background Loads and Foreground Time

A page opened in a background tab paints late without making anyone wait: drop or flag its
load metrics. The `visibility-state` entries are Limited (Chromium only) and empty elsewhere.

```js
export function visibilityInfo() {
  const entries = performance.getEntriesByType("visibility-state");
  if (entries.length === 0) {
    return { exact: false, startedHidden: document.visibilityState === "hidden" };
  }
  const firstHidden = entries.find((e) => e.name === "hidden");
  return {
    exact: true,
    startedHidden: entries[0].name === "hidden",
    firstHiddenAt: firstHidden ? firstHidden.startTime : null,
  };
}

export function foregroundTime() {
  const entries = performance.getEntriesByType("visibility-state");
  if (entries.length === 0) return performance.now(); // upper bound
  let total = 0;
  entries.forEach((e, i) => {
    if (e.name !== "visible") return;
    total += (entries[i + 1]?.startTime ?? performance.now()) - e.startTime;
  });
  return total;
}
```

- The fallback reads `document.visibilityState` when the script runs: a background page
  focused before an async script loads reads `visible`. Send `exact` with the data.
- Without the entries, `foregroundTime()` returns time since navigation: label it an upper
  bound.

## Sending Data

- Never send on `unload` or `beforeunload`: neither fires reliably on mobile, and `unload`
  blocks bfcache ([loading](loading.md) › Next Navigation).
- Queue events with a size cap and send the whole queue when the page becomes hidden, with
  `navigator.sendBeacon()` or `fetch(url, { method: "POST", body, keepalive: true })`. Keep
  payloads small: keepalive bodies share a quota of about 64 KB.
- A send while the page is visible uses `priority: "low"` ([loading](loading.md)).
- `fetchLater()` is an optional enhancement (Limited, Chromium only): the browser sends the
  last scheduled payload when the page goes away, or after `activateAfter` ms (one batch per
  window). Detect `"fetchLater" in globalThis`. On each event, abort the pending call
  (`AbortController`) and schedule the whole queue again; start a new queue once the result's
  `activated` is true. Wrap calls in `try`/`catch` (quota); no `ReadableStream` body.

```js
// beacon.js
const ENDPOINT = "/analytics";
const MAX_EVENTS = 100;
let queue = [];

function flush() {
  if (queue.length === 0) return;
  const body = JSON.stringify(queue); // a string goes as text/plain: the server parses it as JSON
  queue = [];
  if (!navigator.sendBeacon(ENDPOINT, body)) {
    // Best effort: a rejection (network, keepalive quota) is dropped, never thrown into the page.
    fetch(ENDPOINT, { method: "POST", body, keepalive: true }).catch(() => {});
  }
}

export function queueMetric(event) {
  if (queue.length < MAX_EVENTS) queue.push(event);
  // Final values reported while the page hides arrive after this module's listener may have run.
  if (document.visibilityState === "hidden") flush();
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") flush();
});
```
