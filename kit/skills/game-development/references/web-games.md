# Web Browser Game Development

> Framework selection and browser-specific principles.

---

## 1. Framework Selection

### Decision Tree

```text
What type of game?
│
├── 2D Game
│   ├── Full game engine features? → Phaser
│   └── Raw rendering power? → PixiJS
│
├── 3D Game
│   ├── Full engine (physics, XR)? → Babylon.js
│   └── Rendering focused? → Three.js
│
└── Hybrid / Canvas
    └── Custom → Raw Canvas/WebGL
```

### Comparison

| Framework | Type | Best For |
|-----------|------|----------|
| **Phaser 4** | 2D | Full game features |
| **PixiJS 8** | 2D | Rendering, UI |
| **Three.js** | 3D | Visualizations, lightweight |
| **Babylon.js 9** | 3D | Full engine, XR |

---

## 2. WebGPU Adoption

### Support and Detection

WebGPU support varies by browser, operating system and GPU, and changes often: no version table
or market share here. The project's browser policy is in `.redevkit/memory/tech.md`.

| Check | Rule |
|-------|------|
| Detection | `navigator.gpu` exists **and** `requestAdapter()` returns an adapter (it can be `null`); `requestDevice()` can still reject |
| Fallback | Always ship a WebGL 2 renderer; 2D canvas with cached layers as the last resort |
| Canvas | Get the `webgpu` context only after setup succeeds: a canvas with a WebGPU context returns `null` for `webgl2` and `2d`, so switching needs a new `<canvas>` |
| Device loss | `device.lost`: fall back, or create a new device from a new adapter and rebuild pipelines, buffers and render bundles |
| Errors | Most calls do not throw: use error scopes and `uncapturederror` (`{{SKILLDIR:performance-profiling}}/references/heavy-compute.md`) |

### Decision

- **New projects**: WebGPU with a WebGL 2 fallback
- **Legacy support**: Start with WebGL 2
- **Feature detection**: `navigator.gpu` plus a non-null adapter

---

## 3. Performance Principles

### Browser Constraints

| Constraint | Strategy |
|------------|----------|
| No local file access | Asset bundling, CDN |
| Tab throttling | Pause on `visibilitychange` (hidden) |
| Canvas scrolled off-screen | Pause the loop: `content-visibility: auto` + `contentvisibilityautostatechange` (`event.skipped`); `IntersectionObserver` fallback (`{{SKILLDIR:performance-profiling}}/references/responsiveness-rendering.md` › Pausing Off-Screen Work) |
| Mobile data limits | Compress assets |
| Audio autoplay | Require user interaction |

### Optimization Priority

1. **Asset compression** - KTX2, Draco, WebP
2. **Lazy loading** - Load on demand
3. **Object pooling** - Avoid GC
4. **Draw call batching** - Reduce state changes
5. **Web Workers** - Offload heavy computation

### Large Scenes

Measure JavaScript time per frame before and after: gains depend on scene, browser and device.

| Scene | WebGPU | WebGL 2 fallback |
|-------|--------|------------------|
| Many copies of one mesh | One instanced draw, per-instance data via `instance_index` (no gain over WebGL 2) | `drawElementsInstanced()` |
| Thousands of different, mostly static objects | Render bundles: record once, replay with `executeBundles()` each frame; re-record only when objects, resources or pass formats change | Sort by material, merge static meshes, `WEBGL_multi_draw` where available |
| Visibility changing every frame (cities, terrain, point clouds) | Frustum culling in a compute shader + `drawIndexedIndirect()` | CPU culling against a BVH; render from a worker with `OffscreenCanvas` |
| Instances updated every frame (particles, crowds) | A compute shader writes the storage buffer the draw reads | Update in JS + `bufferSubData()`, or transform feedback |
| Distant detail | LOD by distance ([3d-games](3d-games.md)) | Same |

---

## 4. Asset Strategy

### Compression Formats

| Type | Format |
|------|--------|
| Textures | KTX2 + Basis Universal |
| Audio | WebM/Opus (fallback: MP3; for loops, WAV: see [game-audio](game-audio.md)) |
| 3D Models | glTF + Draco/Meshopt |

### Loading Strategy

| Phase | Load |
|-------|------|
| Startup | Core assets, <2MB |
| Gameplay | Stream on demand |
| Background | Prefetch next level |

---

## 5. PWA for Games

### Benefits

- Offline play
- Install to home screen
- Full screen mode
- Push notifications

### Requirements

- HTTPS and a service worker for offline play (caching strategies:
  `{{SKILLDIR:performance-profiling}}/references/loading.md` › Service Worker Caching)
- Full screen: `"display": "fullscreen"` in the manifest (browsers without it fall back to
  `standalone`); the game works fully without installing
- Manifest, app identity and install button: `{{SKILL:deployment-procedures}}` › Installable
  Web Apps (PWA)

---

## 6. Audio Handling

### Browser Requirements

- Audio context requires user interaction
- Create AudioContext on first click/tap
- Resume context if suspended

### Best Practices

- Use Web Audio API
- Pool audio sources
- Preload common sounds
- Compress with WebM/Opus

---

## 7. Anti-Patterns

| ❌ Don't | ✅ Do |
|----------|-------|
| Load all assets upfront | Progressive loading |
| Ignore tab visibility | Pause when hidden |
| Block on audio load | Lazy load audio |
| Skip compression | Compress everything |
| Assume fast connection | Handle slow networks |
| Hard-code WebGPU support by version | Detect, keep a WebGL 2 fallback |

---

> **Remember:** Browser is the most accessible platform. Respect its constraints.
