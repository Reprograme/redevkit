# Performance: Heavy Compute (GPU and WebAssembly)

> Part of the `performance-profiling` skill. Read it when a calculation over large data blocks
> the page (simulations, matrix math, Monte Carlo sampling, image-sized grids), when the app
> runs its own ML model, or when it compiles C or C++ to WebAssembly.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

## Choose Where to Run

| Work | Run it in |
| --- | --- |
| Sliceable within the main-thread budget | The main thread, yielding ([responsiveness-rendering](responsiveness-rendering.md) › Long Tasks) |
| Light work per value, small data, or a result needed after every step | A module Worker, in JavaScript or WebAssembly with SIMD |
| Heavy arithmetic per value over hundreds of thousands of values; results that stay on the GPU between steps | A WebGPU compute shader, inside the Worker, with the CPU path as fallback |
| The project's own model weights | The Worker: [Your Own ML Model](#your-own-ml-model) |
| Existing C or C++ code (codecs, physics, parsers) | WebAssembly in the Worker: [C and C++ via WebAssembly](#c-and-c-via-webassembly) |

Upload and readback have a fixed cost that can exceed the CPU time: measure both paths with
realistic sizes. An app that already renders with an engine (Three.js, Babylon.js) uses its
compute support, so both share one device. Large 3D scenes:
`{{SKILLDIR:game-development}}/references/web-games.md`.

## Worker

- `new Worker(url, { type: "module" })` (Widely available). Transfer input buffers instead of
  copying them: `worker.postMessage({ input }, [input.buffer])`.
- Run one computation at a time: chain requests on a promise whose `catch` reports the error
  and keeps the chain alive.
- Set up the GPU on the first request and keep it. After any GPU failure, destroy the device
  and stay on the CPU path.

## WebGPU Device

WebGPU is Limited: support varies by browser, operating system and GPU. The CPU path is the
default; the GPU is the enhancement.

```js
// Returns null when the GPU path is unavailable: use the CPU path.
export async function createGpuDevice() {
  if (!("gpu" in navigator)) return null;
  try {
    const adapter = await navigator.gpu.requestAdapter(); // null: no suitable GPU
    return adapter ? await adapter.requestDevice() : null; // may reject
  } catch {
    return null;
  }
}
```

- Request a new adapter for every device, also after device loss: one adapter, one device.
- Request only the features and limits the code uses: `shader-f16` only when used and
  `adapter.features.has("shader-f16")`. The default limits (128 MiB per storage binding,
  256 MiB per buffer) fit most work; above them, request no more than `adapter.limits` allows.
- Create the pipeline, buffers and bind group once and reuse them; recreate them only when the
  element count changes.
- Workgroup size 64 for 1D data, 8×8 for 2D; up to 256 invocations need no extra limits. One
  dimension allows 65,535 workgroups: dispatch large counts in 2D, and skip indexes past the
  end in the shader.
- Read results through a staging buffer (`MAP_READ | COPY_DST`), one `mapAsync()` at a time
  per buffer, and copy the data before `unmap()`. Skip readback when the result stays on the
  GPU.

## Errors and Device Loss

Most WebGPU calls do not throw: they return invalid objects and report errors elsewhere. Use
the CPU path instead of the result when:

- `createComputePipelineAsync()` rejects, or an error scope around setup reports an error
  (push `out-of-memory` and `validation`, pop in reverse order);
- data exceeds `device.limits.maxBufferSize` or `maxStorageBufferBindingSize` (check first);
- the `validation` scope around `encoder.finish()` and `submit()` reports an error (an invalid
  submit is dropped and `mapAsync()` may return stale data);
- `uncapturederror` fires, or `device.lost` resolves with a reason other than `"destroyed"`.

`queue.writeBuffer()` throws when the byte count is not a multiple of 4. One failure can raise
several signals: make the switch idempotent.

## Your Own ML Model

Running the project's own weights (a classifier head on embeddings, a small vision or audio
model, a custom layer) keeps user data on the device. This is not the browser's built-in AI
API, which the kit does not cover.

| Model | Run it with |
| --- | --- |
| A few operators you can write as kernels (dense layers, a small MLP, similarity scores) | WebGPU compute in the Worker, with the device, error and loss handling above |
| A standard architecture from a training framework (transformer, CNN, speech) | An ML runtime with WebGPU and WebAssembly backends: a pinned dependency listed in the plan |

- Store weights and inputs as `f16` only when the device has `shader-f16`, else `f32`;
  accumulate long sums in `f32`. Publish both files and fetch the `f16` one (or a quantized
  `q4f16` variant) only with `shader-f16`: it halves the download.
- `Float16Array` is Newly available: without it, write half-precision bits into a
  `Uint16Array`. Pad odd-length `f16` arrays by one element (`writeBuffer()` needs a multiple
  of 4 bytes).
- Upload the weights once; each run writes only the input, one run at a time (the Worker
  queue).
- Download on first use when only some users need the feature; for a core feature, start after
  load or when idle, with progress. Cache the files with the Cache API (also in workers), keyed
  by model version, so a reload does not download again.
- A runtime gets the WebGPU backend only after a non-null adapter, else WebAssembly; when a GPU
  session fails, recreate it on WebAssembly. The CPU fallback runs the same layers in the
  Worker, in WebAssembly with SIMD for larger models.
- States to test: no WebGPU; no `shader-f16`; nothing downloads before the feature is used; a
  reload does not download again; input stays responsive while weights load and run.

## C and C++ via WebAssembly

Compile with Emscripten (`emcc`, `em++`) from the project's `build` script, before bundling.
A call longer than a few milliseconds runs in the Worker, never on the main thread.

| Profile | Flags |
| --- | --- |
| Every build | `-sSTRICT -sEXPORT_ES6 -sENVIRONMENT=worker` (`web` or `web,worker` to match where it loads), `-Wall -Werror` |
| Release | `-O3` (speed) or `-Os`/`-Oz` (size) with `-flto` on compile and link; `--closure=1` unless a bundler minifies the glue; no `-g`, no `-sASSERTIONS` |
| Debug | `-g` (link: `-g`, `-gsource-map` or `-gline-tables-only`) and `-sASSERTIONS`; no `-O` level, no `-flto` |

- `-sEXPORT_ES6` implies `-sMODULARIZE`: the ES module's default export is an async factory
  (`const wasm = await createModule()`). Under `-sSTRICT`, a library without `main()` needs
  `--no-entry` or an `-sEXPORTED_FUNCTIONS` list without `_main`.
- Omit defaults (`-sWASM`, `-sMODULARIZE`) and `=1`. Lists are comma-separated
  (`-sEXPORTED_FUNCTIONS=_run,_malloc,_free`, `-sEXPORTED_RUNTIME_METHODS=HEAPU8`), long ones
  in an `@file`. Compile each source to `.o` with `-c`, then link statically (`.a`); no
  `-sMAIN_MODULE`/`-sSIDE_MODULE` unless plugins load at run time. Existing builds:
  `emcmake cmake`, `emmake make`, or
  `emconfigure ./configure --host=wasm32-unknown-emscripten --disable-shared`.
- One call per buffer, never per pixel, sample or vertex: `_malloc`, call, copy the result out
  with `.slice()`, `_free` in `finally`, then transfer the copy.
- `-sALLOW_MEMORY_GROWTH` lets the heap grow, and growth detaches the old buffer: read
  `wasm.HEAPU8` again after every call that may allocate; never keep a view across calls.
- The default `-sSTACK_SIZE` is 64 KB: make deep recursion iterative or link a larger stack
  (`-sSTACK_SIZE=1MB`).
- Threads: `-pthread` (not `-sUSE_PTHREADS`) needs `SharedArrayBuffer`, so the page must be
  cross-origin isolated (COOP `same-origin` plus COEP:
  `{{SKILLDIR:vulnerability-scanner}}/references/browser-hardening.md` › Isolation and
  Companion Headers). When `crossOriginIsolated` is false, load a single-threaded build.
- SIMD: `-msimd128`. Fixed-width SIMD is Widely available; for an older policy, also build
  without it and choose with `WebAssembly.validate()` on a tiny SIMD module.
- Serve `.wasm` as `Content-Type: application/wasm`, compressed, with a hashed name: the glue
  then compiles it while it downloads (`WebAssembly.instantiateStreaming()`); a wrong type
  falls back to a slower full download. Keep it beside the glue, which finds it from
  `import.meta.url`.
- Frame loops use `emscripten_set_main_loop`; synchronous C that must await JavaScript uses
  Asyncify (`-sASYNCIFY`, larger code) or JSPI (`-sJSPI`, Newly available).

## CPU Fallback and Evidence

- The CPU path runs the same calculation in the Worker. Results are comparable, not
  bit-identical.
- States to test: no `navigator.gpu`; `requestAdapter()` resolving to `null`; GPU and CPU
  results equal within tolerance, with a count that is not a multiple of the workgroup size;
  repeated runs reuse the device and buffers; input stays responsive during a run.
- Evidence: time per run on both paths and main-thread long tasks during a run.
  `bundle_analyzer.py` counts the Emscripten JavaScript glue but not `.wasm` files or model
  and texture weights, which still count toward page weight: record their compressed transfer
  size and, for a model, the time to the first result including the download.
