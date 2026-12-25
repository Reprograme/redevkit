# Frontend Design: Modern CSS

> Part of the `frontend-design` skill. Read it when writing CSS by hand: layers, `:has()`,
> `@scope`, style queries, new functions, `@supports`. "Section N" refers to the section map in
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

## Where This Applies

- In Tailwind projects, `{{SKILL:tailwind-patterns}}` decides layers and utilities. The cascade
  architecture below is for hand-written CSS and component CSS outside Tailwind (CSS Modules,
  Web Components). Selectors, queries and detection apply everywhere.

## Cascade Architecture

- Declare the layer order once, at the top of the entry stylesheet. Tailwind v4 declares its
  own order: do not add a competing one.
- Unlayered rules beat every layer. Load third-party CSS into a named layer with
  `@import url("vendor.css") layer(vendor);` only where the build inlines imports; never a
  runtime `@import` (it chains requests:
  `{{SKILLDIR:performance-profiling}}/references/loading.md`).
- Manage specificity with layers and `:where()` (zero specificity), not BEM naming or
  `!important`. Wrap incidental parts of a selector (remote ancestors, overridable defaults) in
  `:where()`.
- No universal reset beyond `box-sizing`: page rules on `*` beat a Web Component's own `:host`
  styles and, unlayered, every layer. Reset specific elements instead.
- Prefer built-ins to new variables: `currentColor`, `inherit` (`transition: inherit`), `em`,
  `cqi`. State intent with `initial`, `unset`, `revert`, `revert-layer`.
- Use logical properties (`margin-inline`, `padding-block`, `inset-inline-start`) for layout and
  spacing that follow the text; physical ones only for what must not flip in right-to-left
  text, such as safe-area insets.
- No ad-hoc colors, sizes or spacing (`padding: 0` is fine, `padding: .3em` is not): use tokens,
  structured primitive → semantic → component, with only the levels the project needs.
  Examples use short token names (`--surface`, `--text`, `--accent`, `--error`, `--focus`); real
  names come from `DESIGN.md`, and in Tailwind v4 the theme exposes them as `--color-*`.

```css
@layer reset, base, components, utilities;

@layer reset {
  *, *::before, *::after { box-sizing: border-box; }
  :where(img, video) { display: block; max-inline-size: 100%; block-size: auto; }
}

@layer components {
  .card :where(a) { color: inherit; }
}
```

## Selectors Instead of Script State

`:has()` is Widely available. Use it instead of modifier classes set by scripts or templates.

- Child state: `.settings:has(.compact-toggle:checked)`. Content: `.card:has(> img)` and
  `.card:not(:has(> img))`.
- Anchor `:has()` to the nearest component, never `body:has()` for a local change (broad
  `:has()` costs style recalculation). No nested `:has()`, no pseudo-elements inside it.
- Exclude instead of undoing: `li:not(:last-child)`, not a reset on `li:last-child`;
  `button:hover:not(:disabled)`, so rule order cannot leak hover onto disabled buttons.
  Overrides are fine for specialization (`button.primary`).
- `:nth-child(1 of [open])` matches the first open item wherever it sits; `[open]:first-child`
  matches only a first child that is open.
- One rule for native and polyfilled states with a forgiving `:is()` list (`:where()` would drop
  the state's specificity), never for pseudo-elements. The popover form:
  `{{SKILLDIR:frontend-architecture}}/references/native-overlays.md` › Feature detection and
  fallback.
- `.field-group:has(:user-invalid)` adds emphasis only: each field still shows its own error
  text, never color alone, and status icons come from the icon library with an accessible name,
  never emoji in `content`. Error timing, `aria-invalid` and announcements:
  `{{SKILLDIR:frontend-architecture}}/references/form-validation.md`.
- Fallback only when `tech.md` targets engines without `:has()` and the state is critical: a
  class rule in `@supports not selector(:has(*))`, the class set by the template (content) or by
  a listener on the state's event (`change`, `focusin`) added only when
  `CSS.supports("selector(:has(*))")` is false.

```css
.card { display: grid; gap: var(--spacing-sm); }
.card:has(> img) { grid-template-columns: 10rem 1fr; }
.field-group:has(:user-invalid) { border-inline-start-color: var(--error); }
```

## Scoping and Nesting

- Native nesting (Widely available) groups related rules; stop when it hides what matches.
- `@scope` (Newly available) limits rules to a subtree with an optional lower boundary. With
  equal specificity, the nearest scope root wins over source order, so nested contexts resolve.

```css
@scope (.card) to (.card-content) {
  img { border-radius: var(--radius-md); } /* skips images inside .card-content */
}
@scope (.compact) { .row { padding-block: var(--spacing-xs); } }
@scope (.comfortable) { .row { padding-block: var(--spacing-md); } }
```

- Browsers without `@scope` drop the whole block: keep critical component styles in plain class
  selectors and use `@scope` for boundaries and proximity. `@property`, `@starting-style` and
  `@view-transition` never go inside it.

## Context Variants With Style Queries

Container style queries on custom properties are Newly available. An ancestor sets a flag, a
component reacts, and neither names the other.

- Set the flag as a custom property on an ancestor (`--variant: featured`, `--density:
  compact`); do not set `container-type` for it. The query matches descendants, never the element
  that sets the flag. Custom properties inherit into shadow DOM, so the flag crosses it.
- Pick the simplest tool: a descendant selector for a fixed one-off relationship, a size query
  for space, a style query when producers and consumers of a context change independently.
- Combined conditions (a media query plus a selector, such as `prefers-color-scheme` plus the
  color-scheme meta of [color-theming](color-theming.md)): resolve them once into one custom
  property on `:root`, then key rules on it with style queries instead of duplicating rule sets
  (second example below). Base styles stay outside `@container`; a branch with no acceptable
  default keeps duplicated rules.
- Fallback: selector rules with `:where()` on the context, then the style query, with the same
  specificity, later in source order. Selectors resolve nested opposite contexts by source
  order; the style query uses the nearest value, so give every value its own query.
- Detect support with an always-true query, `@container style(--x: 1) or (not style(--x: 1))`.
  `@supports (container-type: style)` is not a test.

```css
[data-density="compact"] { --density: compact; }
[data-density="spacious"] { --density: spacious; }

:where([data-density="compact"]) .card { padding: var(--spacing-sm); }  /* fallback */
:where([data-density="spacious"]) .card { padding: var(--spacing-lg); }

@container style(--density: compact) { .card { padding: var(--spacing-sm); } }
@container style(--density: spacious) { .card { padding: var(--spacing-lg); } }
```

```css
:root {
  --scheme: light;
  @media (prefers-color-scheme: dark) { --scheme: dark; }
  &:has(> head > meta[name="color-scheme"][content="dark"]) { --scheme: dark; }
  &:has(> head > meta[name="color-scheme"][content="light"]) { --scheme: light; }
}
.logo-dark { display: none; } /* base, outside @container */
@container style(--scheme: dark) { .logo { display: none; } .logo-dark { display: inline; } }
```

## Index-Aware Styling

`sibling-index()` and `sibling-count()` (Newly available, 1-based) give each item its position
without `:nth-child()` chains. Staggered animation: [platform-motion](platform-motion.md).

- Base the rule on `--index` (0-based, as in Section 5.D) and `--count`, set inline by the
  template; inside `@supports`, the native functions replace the derived `--i` and `--n`.
- Never put `var()` in a `@supports` test: it always parses, so it proves nothing.

```css
.fan > * {
  --i: calc(var(--index, 0) + 1);
  --n: var(--count, 1);
  rotate: calc((var(--i) - (var(--n) + 1) / 2) * 6deg);
}
@supports (animation-delay: calc(sibling-index() * 1ms)) {
  .fan > * { --i: sibling-index(); --n: sibling-count(); }
}
```

## Custom Functions and `if()`

- `@function` (Limited, no Firefox) names a reusable value: dashed name and parameters,
  optional types and defaults, the value in `result`. Inside conditional blocks the last
  matching `result` wins, so write the default first.
- `if()` (Limited) picks a value inline from `style()`, `media()` or `supports()` tests. End
  with an `else:` branch: where `if()` is supported, a value that fails at computed time
  becomes `unset`, not the earlier declaration.
- Both are enhancements, never the only path: declare the plain value first, the function value
  second. Browsers without support drop the second declaration, unless it holds `var()`.
- Tokens and the build (Tailwind `@theme`, a preprocessor) already remove most repetition: use
  `@function` only for values that depend on runtime conditions.

```css
@function --columns(--count <integer>: 2) {
  result: 1fr;
  @media (width >= 50rem) { result: repeat(var(--count), 1fr); }
}
.gallery {
  grid-template-columns: 1fr;
  grid-template-columns: --columns(3);
}
```

## Feature Detection

| Feature | Test | Fallback shape |
| --- | --- | --- |
| New value of a known property | None: old value first, new value second | Older engines drop the second; with `var()` it always parses, so use `@supports` |
| Property or value in a block | `@supports (prop: value)` | Base rule outside, enhancement inside |
| Selector | `@supports selector(:has(*))` | `@supports not selector(...)` for the fallback |
| Container query type | `@supports (container-type: scroll-state)` or `(container-type: anchored)` | Static default outside |
| At-rule by name | `@supports at-rule(@name)` (Newly available) | Name only, no preludes or descriptors |
| Anything else | JS: an interface (`"CSSFunctionRule" in globalThis`) | Set a class on `<html>`, branch in CSS |

- `at-rule()` is false wherever `at-rule()` itself is missing: use it only for at-rules newer
  than it, never around the at-rule alone (unknown at-rules are dropped anyway). For older ones,
  test a property, value or selector the feature brings.
- From JS, set a class and let CSS branch; never apply styles directly. Do not detect
  `@property` with `CSS.registerProperty` (its support differs).
- Scroll-state queries: [scroll-and-overflow](scroll-and-overflow.md). Anchored queries:
  `{{SKILLDIR:frontend-architecture}}/references/native-overlays.md`.

## States to Test

- Every feature outside Widely available on both paths, native and fallback.
- Nested opposite contexts (compact inside spacious) for style queries and `@scope`.
- `:has()` states changed by keyboard as well as pointer; right-to-left text.
