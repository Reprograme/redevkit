# Frontend Design: HTML in Canvas

> Part of the `frontend-design` skill. Read it when real HTML must be drawn into a `<canvas>`
> (shader effects, image or video export, 3D scenes). "Section N" refers to the section map in
> the skill's `SKILL.md`.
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

- CSS first ([effects-shapes](effects-shapes.md), [platform-motion](platform-motion.md)); this
  API only for what CSS cannot do. Limited (Chromium only): the fallback is the default path,
  and the page works and stays accessible without it.
- Never a canvas-only UI. Without support, children of `<canvas>` are fallback content, not
  painted when scripting is enabled. Render the content outside the canvas, visible over or
  beside it (server HTML too), and move it in after detection passes. React or Vue: never move
  a node the framework owns; render it inside or outside from a `supported` state set on the
  client.
- Polyfill (`three-html-render`, `installHtmlInCanvasPolyfill()`): a pinned dependency loaded
  with `import()` after detection fails, only when `plan.md` or `tasks.md` lists it; otherwise
  ship the fallback and return the polyfill as a recommendation.

```html
<div class="stage">
  <canvas id="stage-canvas" content="drawable"></canvas>
  <div id="panel" drawable><h2>Plan</h2><button type="button">Choose</button></div>
</div>
```

```js
const canvas = document.getElementById("stage-canvas");
const panel = document.getElementById("panel");
if ("content" in HTMLCanvasElement.prototype) {
  canvas.append(panel);
  const ctx = canvas.getContext("2d");
  canvas.addEventListener("paint", () => {
    ctx.reset();
    ctx.drawElementImage(panel, 0, 0);
  });
  // Then size the grid and request a paint: see Grid size.
}
```

## The Shared API

| Piece | Rule |
| --- | --- |
| Opt-in | `content="drawable"` on the canvas; `drawable` on every direct child and every element you draw. A `drawable` element captures its subtree except nested `drawable` descendants. No cross-origin content |
| Grid size | Give the canvas a CSS size (else it grows on every callback when `devicePixelRatio` > 1). One `ResizeObserver` on `box: "device-pixel-content-box"` sets `canvas.width`/`height` from `devicePixelContentBoxSize[0]` (box unsupported: `contentRect` × `devicePixelRatio`, rounded), then `requestPaint()`. Never create it in the paint handler (leak) |
| Paint | Draw only in the `paint` event, once the canvas has painted the element (`canvas.requestPaint()` asks for one). In a `requestAnimationFrame` loop, request one per frame; re-upload textures only when `event.changedElements` is non-empty |
| 2D | `ctx.reset()`, then `ctx.drawElementImage(el, x, y)`: last snapshot from the border box, before CSS transforms; hit testing and focus rings follow. Manual placement (for example, the same element drawn more than once): pass `{ preserveElementGeometry: true }` to `drawElementImage()`, then `updateElementGeometry()` |
| Texture size | `canvas.getElementImageDefaultSize(el)`: `{ width, height }` in canvas grid pixels, fractional: `Math.ceil()`. Throws `InvalidStateError` while the element has no paint record: `requestPaint()`, retry on the next `paint`. An `ElementImage` from `captureElementImage()` (a snapshot to transfer to a worker) has no size of its own, only `close()` |
| WebGL 2 | `texImage2D(..., null)` (`RGBA8`) only on first upload or size change (reallocating clears it), never immutable `texStorage2D()`; `TEXTURE_MIN_FILTER` `LINEAR`. Upload: `gl.texElementSubImage2D(gl.TEXTURE_2D, 0, 0, 0, el, { width, height })` in `try`/`catch` |
| WebGPU | `device.queue.drawElementImageToTexture({ source: el }, { texture, size })` in `try`/`catch`. Texture `rgba8unorm`, usage `COPY_DST`, `RENDER_ATTACHMENT`, plus `TEXTURE_BINDING` to sample (wrong usage: validation error, no exception). Without `size` a larger element is clipped. Size change: new texture and bind groups |

## Geometry, Hit Testing and the DOM

- The canvas hit tests only elements drawn with 2D `drawElementImage()` or registered with
  `canvas.updateElementGeometry(el, { canvasTransform })` (WebGL, WebGPU: after every move or
  resize).
- `canvasTransform`: a `DOMMatrix` from the element's border box to the canvas, both in CSS
  pixels: Viewport × MVP × Normalization. The browser does the perspective divide.

```js
// `mvp`: the column-major 4x4 the quad (-0.5 to 0.5 in model space) is drawn with.
function computeCanvasTransform(canvas, el, mvp) {
  const [w, h] = [el.offsetWidth, el.offsetHeight];
  if (!w || !h) return null; // zero-size (hidden): clearElementGeometry(el) instead
  const [cw, ch] = [canvas.clientWidth, canvas.clientHeight];
  // DOMMatrix methods multiply on the right: the last call applies to the point first.
  const normalize = new DOMMatrix().scale(1 / w, -1 / h, 1 / h).translate(-w / 2, -h / 2);
  const viewport = new DOMMatrix().translate(cw / 2, ch / 2).scale(cw / 2, -ch / 2, ch / 2);
  return viewport.multiply(new DOMMatrix(Array.from(mvp))).multiply(normalize);
}
```

- Each `updateElementGeometry()` call raises the element to the top of the hit-test order
  unless `{ preserveHitTestOrder: true }`. `{ canvasClip }` (a `DOMRectInit` in
  `canvasTransform` space) limits the hit area to the drawn part.
  `canvas.clearElementGeometry(el)` removes the element from hit testing.
- Elements stay real DOM (focus, selection, input, screen readers, find-in-page). Without
  geometry an element stays in the accessibility tree without bounds: clicks and screen
  reader focus rings miss it.
- Not drawn any more (hidden, culled, turned away): `clearElementGeometry()` plus `inert`, so
  Tab never lands on invisible UI. DOM order is the Tab order: match the layout.

## Shader Effects on HTML

- Ripples, lighting, color grading, vertex deformation over live UI; text keeps 4.5:1 contrast
  (3:1 when large, WCAG 1.4.3) in every frame.
- Animate only under `prefers-reduced-motion: no-preference` (`matchMedia`, `change` event);
  otherwise draw the element undistorted, on `paint` only (no loop). Motion that runs on its
  own for more than 5 s beside other content gets a visible pause control
  (Section 6.B in [motion-performance](motion-performance.md), WCAG 2.2.2).
- A vertex effect that moves the quad updates `canvasTransform`; a fragment distortion leaves
  the hit area in place, so keep it small or brief.
- Default to WebGL 2 for UI effects. WebGPU detection, WebGL 2 fallback, pausing off-screen:
  `{{SKILLDIR:game-development}}/references/web-games.md`; GPU errors and device loss:
  `{{SKILLDIR:performance-profiling}}/references/heavy-compute.md`. Stop the loop when idle.
- Fallback: the plain DOM element.

## Export HTML as Image or Video

- 2D `drawElementImage()`, then `canvas.toBlob()` (or `toDataURL()`) for an image and
  `canvas.captureStream()` for video: the output includes the drawn HTML.
- Fallback: `html2canvas`, `dom-to-image`, `@zumer/snapdom` (image) or `rrweb` (DOM mutations,
  frame by frame) only when `plan.md` or `tasks.md` lists one, pinned and loaded with `import()`.
  Otherwise show the export control only after detection passes, or say in text that this
  browser cannot export, and recommend a library.

## Expose Canvas Content

- Pixels from `fillText()` or images are invisible to screen readers, find-in-page,
  translation and indexing. Keep the text as `drawable` DOM and redraw on `paint`, so
  translation, text zoom and input reach the canvas.
- Fallback: the same DOM text beside or over the canvas, or a static image plus the DOM text.
  A canvas that only paints (chart, board) holds equivalent text or a table as fallback content
  inside `<canvas>`: assistive technology reads it, find-in-page and print do not.

## Interactive HTML in 3D Scenes

- WebGL or WebGPU: the shared API plus `updateElementGeometry()` whenever mesh, camera or
  canvas size changes. Input hits the real element: no raycasting for HTML.
- three.js: `material.map = new THREE.HTMLTexture(element)` (the renderer adds it to its canvas
  and sets the attributes); register the mesh with `InteractionManager`
  (`three/addons/interaction/InteractionManager.js`): `connect(renderer, camera)`, `add(mesh)`,
  `interactions.update()` every frame before `renderer.render()`. Confirm the pinned version
  ships them.
- Fallback: the HTML as a DOM overlay over the canvas, or a panel beside the scene.
- Fly-throughs and auto-rotation follow the motion rules of Shader Effects on HTML; user
  camera control stays.
- Scene performance: `{{SKILLDIR:game-development}}/references/web-games.md`.

## States to Test

- No support (Firefox, Safari): content visible, operable and readable.
- Supported: Tab reaches every drawn control in order, focus ring visible on its pixels;
  clicks and selection hit the drawn spot after resize and zoom.
- Reduced motion; screen reader, find-in-page, translation, print preview.
- jsdom lacks the API: test both paths in a real browser, the native one in Chromium.
