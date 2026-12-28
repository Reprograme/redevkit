# Modern JavaScript

> Part of the `clean-code` skill. Read it when writing JavaScript or TypeScript, or when
> modernizing legacy code.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

**Runtimes.** Every replacement below except `Temporal` is Widely available in browsers. The
copying array methods are Baseline 2023; `Object.groupBy`, `Map.groupBy`,
`Promise.withResolvers`, `AbortSignal.any` and `AbortSignal.timeout` are Baseline 2024: an older
recorded policy keeps the legacy pattern. Node follows `engines` in `package.json`; first
version per replacement: `structuredClone` 17, `AbortSignal.timeout` 17.3, `findLast` 18, copying
array methods 20, `AbortSignal.any` 20.3, `Object.groupBy` 21, `Promise.withResolvers` 22.

## Legacy pattern, modern replacement, when to keep the old one

Modernize one pattern at a time, under tests: the last column lists where behavior changes.

| Legacy pattern | Modern replacement | Keep the legacy pattern when |
| --- | --- | --- |
| `JSON.parse(JSON.stringify(x))`, `_.cloneDeep(x)` | `structuredClone(x)`: keeps cycles, shared references, `Date`, `RegExp`, `Map`, `Set`, typed arrays, `BigInt`, `undefined`, `NaN`, `-0`; `{ transfer: [buffer] }` moves bytes | Callers rely on JSON normalization (dates to strings, `toJSON`, replacer or reviver, dropping `undefined`, functions and symbols, `NaN` to `null`, unshared references); the value holds functions, symbols, DOM nodes, promises, `WeakMap`, live objects (`FormData`, `Headers`) or a `Proxy` (Vue `reactive()`, MobX): `DataCloneError`; class prototypes, `#private` fields or getters must survive |
| `[...a].sort(fn)`, `a.slice().sort(fn)` | `a.toSorted(fn)` | The receiver is a string, `Set`, `Map.keys()`, generator, `NodeList`, `HTMLCollection` or `arguments` (throws): convert once and sort that copy; sparse holes must survive; `[...typed].sort()` relied on string order |
| `[...a].reverse()`, copy then `splice()` or `copy[i] = v` | `a.toReversed()`, `a.toSpliced()`, `a.with(i, v)` (negative `i` works) | Same receivers as above; typed arrays have no `toSpliced()`; the index may be past the end (`with()` throws `RangeError`, the assignment grew the array) |
| `[...a].reverse().find(fn)` | `a.findLast(fn)`, `a.findLastIndex(fn)` | Audit first: callbacks get original indexes and a miss is `-1`, so drop `length - 1 - i` math |
| `reduce()` that pushes items into buckets | `Object.groupBy(items, fn)`; `Map.groupBy()` for object or non-string keys | The reducer transforms items, aggregates (sum, count, min, max) or pre-creates empty keys |
| `let resolve; new Promise((r) => { resolve = r; })` | `const { promise, resolve, reject } = Promise.withResolvers()` | The work fits inside the executor; sync code moved out of it needs `try`/`catch` calling `reject` |
| `AbortController` + `setTimeout(() => c.abort(), ms)` | `AbortSignal.timeout(ms)`; `AbortSignal.any([userSignal, AbortSignal.timeout(ms)])` | The timer slides (idle, debounce) or needs a custom abort reason |
| `new Error("Failed: " + e.message)`, `err.cause = e` | `new Error(message, { cause: e })` | Never; keep `${e.message}` in the text when tests assert on it |
| `split("&")`, `split("=")`, `decodeURIComponent` | `new URLSearchParams(query)`, `new URL(url, base).searchParams` | Semicolon lists (`document.cookie`), strict rejection of malformed escapes, or a literal `+` that must not become a space |
| `String.fromCharCode(...bytes)` on UTF-8 text | `new TextDecoder().decode(bytes)` | The bytes are not UTF-8 text (binary, Latin-1, a string for `btoa()`): chunked `fromCharCode`, or `Buffer` in Node; `TextDecoder("latin1")` is windows-1252, not a substitute |
| `decodeURIComponent(escape(s))` (`s` holds UTF-8 bytes, one per character) | `new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(Uint8Array.from(s, (c) => c.charCodeAt(0)))` | `s` may hold characters above `\xFF` (`escape` made them fail, `Uint8Array` cuts them) |
| `unescape(encodeURIComponent(s))` | `new TextEncoder().encode(s)`: bytes, not a string | The consumer needs a binary string (`btoa()`), or relies on the `URIError` for a lone surrogate |
| `el.innerHTML = ""`, `removeChild` loops | `el.replaceChildren(...nodes)` | Text or comment nodes must stay, chained assignment, `<object>`, `<embed>` |
| `document.createEvent()`, `initEvent()`, `initCustomEvent()` | `new Event(type, init)`, `new CustomEvent(type, { detail })`, `new KeyboardEvent()` | Never |
| `Date` arithmetic, ISO strings built by hand | `Temporal`: `{{SKILLDIR:i18n-localization}}/references/dates-times-temporal.md` | The browser policy does not allow `Temporal` and no polyfill is listed |

## Rules the table does not show

- `structuredClone` is a host global, not part of ECMAScript: `vm.createContext({})`
  sandboxes and custom test setups may lack it.
- Copying array methods return dense arrays (holes become `undefined`). Array `toSorted()`
  without a comparator compares strings; typed arrays sort numerically.
- `Object.groupBy()` returns a null-prototype object with only the keys that occur: read with
  `Object.hasOwn(groups, k)` or `groups[k] ?? []`, never `groups.hasOwnProperty(k)`.
- `AbortSignal.timeout()` aborts with `TimeoutError`, not `AbortError`: check both names. It
  needs a non-negative `ms` and, in Node, does not keep the event loop alive.
- Error subclasses forward `(message, options)` to `super()`. Log the whole `cause` chain on the
  server and send clients a sanitized error, never the chain.
- `URLSearchParams`: `+` decodes as a space (send `%2B`); `?flag` and `?flag=` both give `""`;
  `get()` returns the first duplicate, `Object.fromEntries()` the last, `getAll()` all; `%ZZ`
  stays literal; `ids[]` keys stay flat; one leading `?` is stripped, `#` is not (hash routes:
  parse after the `?`); full URLs go through `new URL()`.
- `TextDecoder`: reuse one instance with `decode(chunk, { stream: true })` and a final
  `decode()`; `{ fatal: true }` throws `TypeError` on bad UTF-8; `"latin1"` means
  windows-1252.
- `replaceChildren("")` leaves an empty text node; strings are never parsed as HTML (untrusted
  HTML: `{{SKILLDIR:vulnerability-scanner}}/references/dom-xss.md`); spread a
  `NodeList` (`...list`), since passed whole it becomes the text `[object NodeList]`; a `<template>` uses `template.content.replaceChildren()`. It works
  under Trusted Types, where `innerHTML = ""` fails.
- Events: `bubbles` and `cancelable` default to `false`; `composed: true` crosses shadow roots;
  wrong init types throw (`relatedTarget: 0`).

```js
export async function fetchJson(url, userSignal, ms = 5_000) {
  const timeout = AbortSignal.timeout(ms);
  const signal = userSignal ? AbortSignal.any([userSignal, timeout]) : timeout;
  try {
    const res = await fetch(url, { signal });
    if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
    return await res.json();
  } catch (err) {
    if (err.name === "TimeoutError") {
      throw new Error(`${url} timed out after ${ms} ms`, { cause: err });
    }
    throw err; // AbortError (user cancel) or network failure
  }
}
```
