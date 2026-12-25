# Performance: Loading

> Part of the `performance-profiling` skill. Read it when a page is slow to show content: LCP,
> render-blocking resources, images, media, fonts, scripts or the next navigation.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

Thresholds are in Section 2 of the skill. Prove each change with the measurement in
[Evidence](#evidence).

## Critical Rendering Path

- Inline the CSS the above-the-fold content needs; load the rest without blocking. Never a
  runtime `@import` in CSS: it chains requests (an import the build inlines is fine:
  `{{SKILLDIR:frontend-design}}/references/modern-css.md` › Cascade Architecture).
- Put `media` on stylesheets that apply only sometimes (`print`, wide screens): they still
  download, but do not block rendering.
- Scripts: `defer` when they need the DOM or a fixed order, `async` when independent;
  `type="module"` is deferred by default. No large non-critical script in `<head>` without one.
- Never render the LCP element from client-side JavaScript: the chain HTML, JS, data, image
  defeats the preload scanner.
- Split code with `import()` per route and per heavy feature (React and Next: rules 2.2 and 2.4
  of `{{SKILL:nextjs-react-expert}}`). Self-host critical third-party files.
- Hints: `preconnect` for a few critical third-party origins, `dns-prefetch` for the others,
  `preload` for a resource needed now that the parser cannot discover, `prefetch` for the next
  navigation.

## Streaming and Partial Updates

A server that streams HTML can mark a slot early and fill it later in the same response (a slot
without loading content is an empty `<?marker name="x">`):

```html
<?start name="reviews"><p>Loading reviews</p><?end>
<!-- later in the same response -->
<template for="reviews"><section class="reviews">...</section></template>
```

Limited (Chromium only): elsewhere the markers are comments and the template stays inert, so
the slot keeps its loading content.

- An enhancement for server-rendered pages. The default path streams in source order; use
  slots only when the browser policy is Chromium only or the plan lists a pinned
  `template-for-polyfill` (npm; it reads the same markers: never rewrite them).
- Stream the header, navigation and above-the-fold content first; slot only slow blocks
  (comments, recommendations). Reserve each slot's size (`min-height`, `aspect-ratio`).
- A filled slot is gone; a template may carry a new marker for a later update. Scripts in a
  template run when it is applied, in no fixed order.
- Long waits: progress goes through the page's one polite live region
  (`{{SKILLDIR:frontend-architecture}}/references/accessibility.md`), outside the container
  being filled; never the whole content and never `role="alert"`. `aria-busy="true"` on that
  container (back to `false` once filled) only when it is a named region or landmark, never a
  generic `<div>`. Focus stays where it is.
- Next.js and React: Suspense streaming already delivers out of order
  (`{{SKILL:nextjs-react-expert}}`).

## The LCP Element

- Put the LCP image in the server HTML as `<img>` or `<picture>`, so the preload scanner finds
  it. Give it `fetchpriority="high"`, `width` and `height`.
- Never `loading="lazy"` on it. Omit `loading` (`eager` is the default; do not write it).
- Preload only an LCP resource the parser cannot discover (CSS background, video poster, image
  inserted by script): `<link rel="preload" as="image" fetchpriority="high">` with the right
  `type`, plus `imagesrcset` and `imagesizes` for a responsive image.
- Next.js: `next/image` replaces `<img>` and lazy-loads by default. Up to Next 15, give the LCP
  image `priority`; from Next 16 (`priority` deprecated), `loading="eager"` and
  `fetchPriority="high"`. Its `preload` prop only adds a preload hint, with no priority of its
  own (`fetchPriority` applies to both): use it only when the image is not discoverable.
  `react_performance_checker.py` reports a plain `<img>` in a Next project as an info hint that
  never blocks, and says nothing for an SVG or `data:` source, an OG image (`ImageResponse`),
  `images.unoptimized` or `output: 'export'`; when another one is deliberate (art direction),
  note why. React JSX writes `fetchPriority`.

```html
<picture>
  <source type="image/avif" srcset="hero-800.avif 800w, hero-1600.avif 1600w"
          sizes="(max-width: 600px) 100vw, 50vw">
  <img src="hero-800.jpg" alt="Desk with the product" width="800" height="600"
       fetchpriority="high">
</picture>
```

## Fetch Priority

`fetchpriority` and the `fetch()` option `priority` are Newly available and ignored where
unsupported: no detection needed. Priority is zero-sum: raise only what a trace shows is late.

| Where | `high` | `low` | Never |
| --- | --- | --- | --- |
| `<img>` | The LCP image, 1 or 2 per page at most | Hidden at load though above the fold: inactive slides, mega menu | `high` with `loading="lazy"`; `low` on below-the-fold images (lazy alone) |
| `<link rel="preload">` | An LCP image the parser cannot discover | Secondary fonts, non-critical preloads | Over 2 image and 2 or 3 font preloads; `high` on a font (already high) |
| `<script>` | 1 or 2 `async` scripts the first interaction needs | Analytics, ads, widgets (with `async`, `defer` or `type="module"`); parser-blocking scripts at the end of `<body>` | A value on every script |
| `fetch(url, { priority })` | Default | Analytics, telemetry, speculative data prefetch | `low` on data the current view waits for |

Omit `fetchpriority="auto"`. The deprecated `importance` attribute and `loading="auto"` do
nothing in any browser.

## Images and Media

- `<picture>` from lightest to most compatible format: AVIF, WebP, then JPEG or PNG in `<img>`.
- `srcset` with `w` descriptors always with `sizes`: without it the browser assumes `100vw` and
  picks a file sized for the full viewport width.
- `width` and `height` (or CSS `aspect-ratio`) on every image, lazy ones included.
- `loading="lazy"` on images and `<iframe>` elements below the fold, never above it (video and
  audio: below).
- `image-set()` in CSS is for decorative images only, never an LCP candidate (the preload
  scanner does not read CSS). List candidates from the lightest format, with `type()` and
  `1x`/`2x`. It works in `::before`/`::after` `content` too, for decorative raster art; icons
  stay library glyphs (`{{SKILL:frontend-design}}`). Widely available (a plain `url()` line
  first only for an older policy).

```css
.promo {
  background-image: image-set(
    url("promo.avif") type("image/avif") 1x,
    url("promo-2x.avif") type("image/avif") 2x,
    url("promo.jpg") type("image/jpeg") 1x,
    url("promo-2x.jpg") type("image/jpeg") 2x
  );
}
```

Video and audio:

- Above the fold or LCP: no `loading="lazy"`. If the poster is the LCP, preload it with
  `fetchpriority="high"`.
- Below the fold: `loading="lazy"`, `preload="none"` (`metadata` when duration and first frame
  should show), a `poster`, WebM and MP4 sources, a captions `<track>`.
- Integer `width` and `height` on every `<video>`: an unloaded video is 300×150 and a lazy one
  may never reach the viewport. `<audio loading="lazy">` needs `controls`, or it has no box and
  never loads.
- `loading="lazy"` on media is Limited (Chromium only). Elsewhere it is ignored, `preload` still
  applies and the poster loads at once. If the policy requires strict deferral, serve `poster`
  and `src` (also on `<source>`) as `data-` attributes (a script that removes them after parsing
  is too late) and restore them at once when
  `Object.hasOwn(HTMLMediaElement.prototype, "loading")` is true, otherwise from an
  `IntersectionObserver`; call `load()` after restoring `<source>` URLs.
- Lazy media waits only with JavaScript on; the `window` `load` event does not wait for it.
- Autoplay only `muted` with `playsinline`, never a large file, and off under
  `prefers-reduced-motion: reduce` (remove `autoplay`, pause). Audio that autoplays over 3 s
  needs a pause, stop or volume control (WCAG 1.4.2).

## Fonts

- Preload only fonts used above the fold, 2 or 3 at most, always with `crossorigin` (even on the
  same origin): `<link rel="preload" as="font" type="font/woff2" crossorigin>`. Subset fonts.
- Loading strategy (`next/font`, self-hosting, `font-display`):
  `{{SKILLDIR:frontend-design}}/references/foundations.md` and
  `{{SKILLDIR:frontend-design}}/references/type-rendering.md` › Stable Fonts.

## Conditional Dependencies

Load code only when needed: `import()` in the action or route that uses it. For a polyfill,
keep detection and loading in one module with top-level `await`, so its importer waits:

```js
// polyfills.js: the only module that knows about the polyfill
if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
  await import("<pinned-polyfill-package>");
}
```

```js
// main.js (entry): chain the imports
await import("./polyfills.js");
await import("./app.js");
```

- Detect on the prototype, not on `window` or `document`.
- Top-level `await` pauses only the importing module. Sibling static imports in an entry
  (`import "./polyfills.js"; import "./app.js";`) run `app.js` before the polyfill: run the
  dependent code in the importing module, or chain dynamic imports as above.
- Import the top-level `await` module from one place only: older Safari releases fail when
  several modules import it at once. Without top-level `await`, use an `async` function.
- Polyfills are dependencies: pinned, listed in `plan.md` or `tasks.md`, never a CDN URL
  (`{{SKILL:frontend-architecture}}` › "Platform APIs in frameworks").
- `bundle_analyzer.py` counts the polyfill chunk in the total JavaScript even if few users
  load it: report it, do not hide it.

## Client-Side A/B Tests

Prefer server-side experiments (no flicker, nothing blocks). For a visual one in the browser:

- One small stub in `<head>` with `blocking="render"` plus `async` (external) or
  `type="module"` (inline), under 100 ms of execution. It only sets a variant attribute on
  `<html>` that CSS keys on. Self-host it: if its host fails, rendering waits with no timeout
  you control.
- Load tracking and heavy logic separately with `async` or `defer`. Never `blocking="render"`
  on analytics or non-visual scripts, or outside `<head>`.
- `blocking="render"` is Newly available. Only when
  `Object.hasOwn(HTMLScriptElement.prototype, "blocking")` is false: hide the page with a class
  (`opacity: 0`) removed when the stub finishes or after a short timeout. Never both at once.
- If Lighthouse lists the stub as render-blocking, that is expected: compare FCP and LCP with
  and without it.

## Next Navigation

Back/forward cache (bfcache):

- Never listen to `unload`: it blocks bfcache and is unreliable on mobile. Use `pagehide` or
  `visibilitychange`.
- `Cache-Control: no-store` only on pages with private data (it can keep a page out of
  bfcache); pages that must be fresh use `no-cache` or `max-age=0`.
- On `pageshow` with `event.persisted`, refresh data that may be stale.

Speculation Rules prefetch or prerender the next page. Limited (no Firefox; Safari only
prefetches), ignored elsewhere: a partial gain on a page that works without them. Multi-page
sites only; an SPA does not navigate documents (Next: `<Link>` prefetch; React: rule 2.5 of
`{{SKILL:nextjs-react-expert}}`).

```html
<script type="speculationrules">
  {
    "prefetch": [{
      "where": { "and": [
        { "href_matches": "/*" },
        { "not": { "href_matches": "/logout" } },
        { "not": { "href_matches": "/logout/*" } },
        { "not": { "selector_matches": ".no-speculate" } }
      ] },
      "eagerness": "moderate"
    }]
  }
</script>
```

- Default: document rules (`where`), `prefetch`, `eagerness: "moderate"` (an assumption to
  record). `prerender` only when the plan asks: it runs the page's scripts early, so
  analytics wait for activation (`document.prerendering`, `prerenderingchange`).
- Exclude every state-changing URL (logout, add to cart, admin) in both forms, `/x` and
  `/x/*`: a trailing wildcard does not match the bare path.
- `immediate` or `eager` only for a few very likely links; browsers keep only 2 `moderate` or
  `conservative` speculations at a time. A `tag` reaches the server in the
  `Sec-Speculation-Tags` header. Speculate less on pages that change often or are costly to
  build.

## Service Worker Caching

Workbox is optional (a pinned dependency listed in the plan); without it, the same strategies
are a `fetch` handler over the Cache API.

| Resource | Strategy |
| --- | --- |
| HTML navigations | `NetworkFirst`; the cache is only the offline fallback |
| Versioned static assets (hashed names) | `CacheFirst`, with entry and age limits |
| Non-critical API data | `StaleWhileRevalidate` |
| Opaque responses (cross-origin, no CORS, status 0) | Never `CacheFirst`: `NetworkFirst`, `StaleWhileRevalidate` or no cache |
| `POST` and other non-`GET` requests | Not cached; queue offline submissions |

Cap cache size and age, and rename assets when their content changes.

## Evidence

The Lighthouse navigation run (`lighthouse_audit.py`) reports LCP, CLS and TBT (FCP and
render-blocking resources are in Lighthouse's own report), not Speculation Rules, bfcache
restores or below-the-fold media.

| Change | Proof |
| --- | --- |
| LCP priority, preload, lazy loading | Lab: LCP, the request's start and priority in the waterfall. Field: LCP ([field-measurement](field-measurement.md)) |
| Render-blocking CSS and scripts, A/B stub; script and `fetch` priority | Lab: FCP and LCP; priority and start order in a network trace |
| Images, media, fonts | Bytes and requests in the network log (`bundle_analyzer.py` counts only JS and CSS) |
| Speculation Rules, bfcache | Field: share and LCP of navigations with `navigationType` `prerender` or `back-forward-cache` (`web-vitals`) |
| Service worker | Repeat-visit LCP; an offline navigation |
