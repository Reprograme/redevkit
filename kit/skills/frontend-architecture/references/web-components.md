# Frontend Architecture: Web Components

> Part of the `frontend-architecture` skill. Read it when deciding on or building a custom
> element.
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

## Decide first

A custom element earns its place with encapsulated state, a scriptable API or behavior a
native element cannot express, not a different look: a favorite toggle (latched state,
styling hook, own `change` event) qualifies; a color-changing button does not.

| Codebase | Default |
| --- | --- |
| React, Vue, Svelte | The framework's component; a custom element only for what must escape it (design-system primitives shared across apps, widgets in markup the app does not own, plain-HTML output) |
| Static pages or islands | HTML + CSS or a server partial; a small custom element enhances only the interactive part |
| A native element almost fits | Push it further (CSS, a few listeners) while that stays maintainable |

Presentational-only parts stay a class (`@layer`, `@scope`). Never rebuild native semantics:
`<my-button>` wraps a real `<button>`. In doubt, take the lighter option.

## Rules for every component

- Kebab-case tag with a hyphen; `lowerCamelCase` properties; lowercase attributes in sync;
  private state in `#` fields.
- `super()` first; the constructor adds no attributes, children or `tabIndex`
  (`document.createElement` throws).
- `mode: "open"`: `closed` hides the tree from tests, scripts and accessibility checkers.
- No customized built-ins (`extends HTMLButtonElement` + `is=""`): Safari will not ship them.
- Semantic elements in templates; slots do not change what they project.
- Never shadow global attributes (`id`, `class`, `style`, `slot`, `part`, `title`, `lang`,
  `dir`, nor `role` or `ariaLabel` as fields). `disabled` is native only on form controls:
  implement it and set `internals.ariaDisabled`. With `display` on `:host`, add
  `:host([hidden]) { display: none; }`.

## Lifecycle and state

- `connectedCallback` runs on every insertion: idempotent setup. Tear down listeners, timers
  and observers in `disconnectedCallback`; the element may return. `connectedMoveCallback`
  (Limited) replaces both on `moveBefore()`.
- Elements may exist before `define()`: read existing attributes in `connectedCallback`;
  children may still be parsing, so watch `slotchange` and `attributeChangedCallback`.
- `define()` snapshots hooks and `observedAttributes`; observe only attributes that change
  output and guard with `oldValue !== newValue` against reflection loops.
- Attributes are strings: coerce; booleans by presence (`toggleAttribute()`), never `"false"`.
  Rich components keep state in JS fields and reflect only what CSS or consumers need.
- Update only changed nodes: re-rendering with `innerHTML` drops focus to `<body>` (2.4.3).
  Accessible state follows the visible state on every path (4.1.2).
- Style-only runtime state: custom states (`this.#internals.states.add("busy")`, styled with
  `:state(busy)`), not synthetic attributes; state set in markup or persisted stays an
  attribute. Assistive technology does not see custom states: also set ARIA (`ariaBusy`), text
  and a status message (4.1.2, 1.4.1, 4.1.3). `:state()` is Widely available only since late
  2026: under an older recorded policy, reflect a host attribute.
- Hide undefined elements (never pre-rendered ones) failing open, scoped to the element, with `visibility` (`opacity: 0`
  alone leaves invisible focusable content):

```css
my-toggle:not(:defined) {
  visibility: hidden;
  animation: reveal-undefined 0s 2s forwards; /* discrete switch, no motion */
}
@keyframes reveal-undefined { to { visibility: visible; } }
```

## Shadow DOM and styling

- Define the `<template>` once at module scope and deep-clone it per instance; keep trees flat.
- Slots: whitespace fills the default slot; projected nodes keep Light DOM order;
  `slotchange` + `assignedElements()` signal arrivals.
- A shared `CSSStyleSheet` in `adoptedStyleSheets` scales best (no `@import`); `<style>` in
  the template is simplest.
- Only inherited properties cross the boundary: page CSS, Tailwind utilities included, does not
  reach inside. Theme through custom properties read via a private alias (never seed the public
  one on `:host`); `::part()` for a few high-level parts (`exportparts` forwards nested ones);
  `::slotted()` only for light touches (top-level slotted nodes only; page rules beat it).
- Wrapped native controls need `font: inherit; color: inherit` (UA styles do not inherit).
  Background, border and padding on `:host` style the host box, not the control: forward them
  through `::part()` or custom properties. `display: contents` on the host breaks
  `getBoundingClientRect()` and anchor positioning.
- `:host` needs `display: block` before `container-type` (custom elements are inline);
  `@layer` inside a shadow root is scoped to it. Never `:host-context()` (Limited, Chromium
  only).

```js
const template = document.createElement("template");
template.innerHTML = `<button type="button" part="control"><slot></slot></button>`;
const sheet = new CSSStyleSheet();
sheet.replaceSync(`
  :host { display: block; --_bg: var(--fav-bg, var(--surface)); }
  :host([hidden]) { display: none; }
  button { font: inherit; color: inherit; background: var(--_bg); }
`);

class FavToggle extends HTMLElement {
  constructor() {
    super();
    // reuse a declarative (server) root, never render twice
    const root = this.shadowRoot ?? this.attachShadow({ mode: "open", delegatesFocus: true });
    if (!root.firstChild) { // a server root carries its own <style>
      root.append(template.content.cloneNode(true));
      root.adoptedStyleSheets = [sheet];
    }
  }
}
customElements.define("fav-toggle", FavToggle);
```

## Accessibility

- Semantic markup first; gaps through `ElementInternals` (`internals.role = "switch"`,
  `internals.ariaChecked = "false"`), defaults the consumer can override. Fallback:
  attributes on the host.
- Host is the control: `tabIndex = 0` in `connectedCallback` when no `tabindex` exists, plus the
  role's full keyboard contract. Wrapping a focusable control: `delegatesFocus: true`, never
  together with a role or state on the host.
- `id` references never cross a shadow boundary. `ariaLabelledByElements` and
  `ariaDescribedByElements` (Newly available) point outward only (shadow to Light DOM).
  Fallback, and for inward references: one tree, or `aria-label`.
- Events leaving a shadow root need `composed: true` (plus `bubbles: true` to reach the
  host's ancestors).

## Form-associated custom elements

- `static formAssociated = true` unlocks the form APIs of `attachInternals()` (Widely
  available); `setFormValue()` submits (a `FormData` for several values), no hidden input.
- Validate in `connectedCallback` and the value setter with `setValidity(flags, message,
  anchor)`, an inner focusable as anchor; `setValidity({})` clears. Do not rely on
  `:user-invalid` here.
- `formDisabledCallback` disables inner controls, never the host's `disabled` (it sticks after a
  `<fieldset>` re-enables). Implement `formResetCallback` and `formStateRestoreCallback`.
- Dispatch bubbling events, as native controls do: `input` (`InputEvent`) on each user change
  and `change` (`Event`) on commit.
- A grouping element gets `internals.role = "group"`; no name through `ElementInternals`
  unless it has its own visible label (it would override `<label for>`).

## Server rendering

- Declarative Shadow DOM (Widely available): `<template shadowrootmode="open">` first in the
  host, styles inside it, `shadowrootdelegatesfocus` when the class uses `delegatesFocus` (the
  reused root keeps the server's options). Hydrate in place: reuse the root as `FavToggle`
  does, never re-render, attach internal listeners once (in the constructor, or guarded in
  `connectedCallback`, which runs again on every insertion).
- Never hide a pre-rendered element with the `:not(:defined)` rule above; page-level
  `:not(:defined)` rules only for JS-dependent styling.
- `getHTML({ serializableShadowRoots: true })` serializes roots attached with
  `serializable: true` (Newly available).
- Older targets: when `Object.hasOwn(HTMLTemplateElement.prototype, "shadowRootMode")` is
  false, the template stays an inert child: on upgrade, attach the root, append a clone of that
  template's `content` and remove the template.

## In frameworks

- React 19 sets matching properties on custom elements; React 18 passes strings, so set
  objects and functions through a ref. Custom events: in React 19 a prop named `on` plus the
  exact, case-sensitive event name adds the listener (`onspeak`, `onsay-hi`); in React 18,
  `addEventListener` on a ref.
- TypeScript: declare the tag, with its properties and `on…` event props, in
  `JSX.IntrinsicElements` by module augmentation, never `as any`.
- Vue: `compilerOptions.isCustomElement`; `.prop` forces a property binding.
- Next: client components also render on the server, where `document`, `HTMLElement` and
  `customElements` do not exist, so a static import of the module above throws there. Load it with
  `import()` inside a `useEffect`; a guard on `define()` alone comes too late.
- Test in a real browser: DOM emulations lack form association, ARIA reflection and `:state()`.
