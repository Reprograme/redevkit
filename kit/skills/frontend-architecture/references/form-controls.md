# Frontend Architecture: Form Controls

> Part of the `frontend-architecture` skill. Read it when you style a checkbox, switch, slider,
> select, auto-sizing field, autofilled field, progress bar or spinner.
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

## Style the native control

- Style the native element: a `<div>` rebuild loses keyboard, form and screen reader support.
  Markup: [forms](forms.md); errors: [form-validation](form-validation.md).
- A checkbox or radio label is its hit area
  (`{{SKILLDIR:frontend-design}}/references/responsive-layout.md` › Targets).
- `:focus-visible` outline at 3:1. Checked, selected and indeterminate states reach 3:1 and
  differ by more than color (WCAG 1.4.1, 1.4.11).
- Tailwind: `accent-*`, `appearance-none`, `field-sizing-content`, `autofill:` (confirm in
  your version).

## accent-color

- Tints checkbox, radio, range and progress only; pair it with the page's `color-scheme`
  (one scheme on a single-mode page).
- Limited, progressive enhancement: unsupported browsers keep default colors. A full custom
  fallback (`@supports not (accent-color: red)`) only when the brand requires it, covering
  checkbox and radio.
- Accent at 3:1 against the background; Safari and Android Chrome may not flip the mark color:
  test light and dark.

## Checkbox and radio

`indeterminate` is a property, not an attribute (`box.indeterminate = true`). For a custom
look, `appearance: none` on the input itself; a mark drawn with borders survives forced colors.
`:indeterminate` also matches every radio of a group with none checked, so the dash names the
checkbox:

```css
.check { appearance: none; display: inline-grid; place-content: center; inline-size: 1.25em;
  aspect-ratio: 1; margin: 0; border: 2px solid currentColor; }
.check::before { content: ""; inline-size: 0.3em; block-size: 0.6em; border: solid currentColor;
  border-width: 0 0.15em 0.15em 0; rotate: 45deg; scale: 0; }
.check:checked::before { scale: 1; }
.check[type="checkbox"]:indeterminate::before { scale: 1; rotate: 0deg; inline-size: 0.6em;
  block-size: 0; border-width: 0 0 0.15em; }
.check[type="radio"] { border-radius: 50%; }
.check[type="radio"]::before { inline-size: 0; block-size: 0; border: 0.3em solid currentColor;
  border-radius: 50%; } /* the dot, still scale: 0 until checked */
```

## Switch

- A checkbox whose label names the setting ("Email notifications"); read `.checked` on
  `change`. The `switch` attribute is Limited (Safari only); elsewhere the checkbox is the
  fallback. React: `platformAttrs({ switch: "" })`.
- Switch look everywhere: `role="switch"` and an `appearance: none` track and thumb, or
  `input-switch-polyfill` if `plan.md` lists it, loaded when
  `"switch" in HTMLInputElement.prototype` is false.

## Slider

- `<input type="range">` with a label, `min`, `max`, `step`, `value`; the value shown in the
  DOM (`<output>`) and in `aria-valuetext` ("70 percent") when the number alone is unclear. No
  `::before`/`::after` on slider parts. Tooltip on the thumb: [native-overlays](native-overlays.md).
- For full control, vendor pseudo-elements in separate rules: one unknown pseudo-element
  drops the whole selector list. Track color (`--track`, a `DESIGN.md` token) at 3:1.
- WebKit and Blink lack a fill pseudo-element: on load and on `input`, script sets `--fill` to
  `(value - min) / (max - min)` as a percentage (Firefox: `::-moz-range-progress`).

```css
input[type="range"] { appearance: none; background: none; inline-size: 100%; block-size: 2.75rem; margin: 0; }
input[type="range"]:dir(rtl) { --dir: to left; }
input[type="range"]::-webkit-slider-runnable-track { block-size: 0.5rem;
  background: linear-gradient(var(--dir, to right), var(--accent) var(--fill, 0%), var(--track) 0); }
input[type="range"]::-webkit-slider-thumb { appearance: none; inline-size: 1.25rem; block-size: 1.25rem;
  border-radius: 50%; background: var(--accent);
  margin-block-start: calc((0.5rem - 1.25rem) / 2); } /* Firefox centers itself */
input[type="range"]::-moz-range-track { block-size: 0.5rem; background: var(--track); }
input[type="range"]::-moz-range-progress { block-size: 0.5rem; background: var(--accent); }
input[type="range"]::-moz-range-thumb { inline-size: 1.25rem; block-size: 1.25rem; border: 0;
  border-radius: 50%; background: var(--accent); }
```

## Customizable select

`appearance: base-select` on a `<select>` and its `::picker(select)` makes the button,
`::picker-icon`, `option::checkmark` and rich options styleable; behavior stays native.

**Fallback.** Limited (no Firefox): the native select is the fallback and must stay usable:

- Old engines drop option markup and join the text, so each option reads well as plain text
  ("Frontend Developer<span class="visually-hidden">. Skills:</span> React, Vue").
- Old parsers ignore `<button>` and `<selectedcontent>`. No polyfill.
- Picker-only styles that would hurt the native select go in
  `@supports (appearance: base-select)`; scripts test `CSS.supports("appearance", "base-select")`.
- React: confirm the installed version renders `<button>` and `<selectedcontent>` inside
  `<select>`; if not, ship the native select and return the gap.

```html
<label for="ship">Shipping</label>
<select id="ship" name="ship" class="picker">
  <button><selectedcontent></selectedcontent></button>
  <option value="standard">Standard</option>
  <option value="express" selected>Express</option>
</select>
```

```css
.picker, .picker::picker(select) { appearance: base-select; }
.picker { inline-size: 16rem; } /* no longer sized by its longest option */
.picker::picker(select) { background: var(--surface); color: var(--text); }
.picker option:checked { font-weight: 600; } /* plus ::checkmark: not color alone */
```

- It replaces the OS picker (the iOS wheel too): where that matters, keep the plain select and
  record it as an assumption.
- `<selectedcontent>` works only inside the `<button>`.
- The picker is in the top layer: no `z-index`, no scroll lock, never `overflow: hidden`
  (options must scroll at high zoom). Set its background and text color together.
- Rich options (images, library icons with `aria-hidden="true"`): visible text in each; no
  interactive elements or roles inside `<option>`; no `aria-label` on it (it hides the text).
- Grid layout: `display: grid` only on `.picker:open::picker(select)` (else the closed picker
  shows). No `role="grid"`: Up and Down follow DOM order, so order by column or use
  `<optgroup>`; script Left and Right from `getBoundingClientRect()`. True grid semantics
  need a popover widget ([native-overlays](native-overlays.md)).
- Animate `:open::picker(select)` (`opacity`, `translate`, `@starting-style`, a separate
  `transition-behavior: allow-discrete`) as
  `{{SKILLDIR:frontend-design}}/references/platform-motion.md` › Entry and Exit says, and rotate
  `:open::picker-icon` with a plain `rotate` transition.

## Auto-sizing fields

`field-sizing: content` (Newly available) fits a field to its value; always bound it:

```css
input.fit { field-sizing: content; inline-size: auto; min-inline-size: 15ch; max-inline-size: 50ch; }
textarea.fit { field-sizing: content; inline-size: 100%; block-size: auto; min-block-size: 3lh; max-block-size: 10lh; }
```

An explicit `width` or `height` beats it: reset inherited ones. Grid and flex stretch it: add
`justify-self: start` in a grid, `align-self: start` in a flex column. Give a textarea a fixed
width (sideways growth jumps). Fallback: the default fixed size with scrolling.

## Autofill highlight

- `:autofill` (Limited: Firefox matches only username and password) matches browser-filled
  fields until edited. Prefer the browser's highlight. No JavaScript fallback.
- If restyled: a non-color cue (`box-shadow: inset 0 0 0 2px var(--autofill-ring)`), no
  `border-width` or `padding` change, focus outline kept distinct. A new background joins that
  `box-shadow` (`inset 0 0 0 100vmax`, opaque: the browser's is `!important`); text color via
  `-webkit-text-fill-color` and `caret-color`.

## Progress, ring and spinner

- The loading pattern comes from `{{SKILL:frontend-design}}` (skeletons first). A progress bar,
  ring or spinner is a `<progress>` (`value` and `max`, or no `value` when indeterminate) with
  a name (`<label for>`, `aria-labelledby`, `aria-label`). No text inside; never focused;
  completion announced through the page's one polite live region
  ([accessibility](accessibility.md)); no `aria-busy` on a generic `<div>`.
- Light styling: `accent-color`, `inline-size`, `writing-mode: vertical-lr`. `border-radius`,
  `background` or `border` silently drop the native look; then style it all: `appearance:
  none; border: 0; overflow: clip`, fill in `::-webkit-progress-value` and
  `::-moz-progress-bar` (separate rules), transparent `::-webkit-progress-bar`.
- Indeterminate bar: move the fill with `translate` in `cqi` (`container-type: inline-size` on
  `progress`), size it with `inline-size` in the keyframes, never move it with margins (RTL
  breaks). Keep `margin-right: auto` in the keyframes: it pins the fill to the physical left,
  where Chromium would lay it out at the inline start; reverse the animation under
  `:dir(rtl)`. Never `animation: none` there: Chromium shows an empty bar.
- Ring and spinner (`class="round ring"` or `"round spinner"`): a `conic-gradient` hollowed by
  a mask (`background-clip: border-area` is Newly available); `--accent` over `--track`, as on the
  slider.

```css
progress.round { appearance: none; border: 0; border-radius: 50%; inline-size: 2.5rem;
  block-size: 2.5rem; mask: radial-gradient(farthest-side, transparent calc(100% - 0.25rem), black 0); } /* alpha */
progress.round::-webkit-progress-bar { display: none; }
progress.round::-moz-progress-bar { display: none; }
progress.ring { background: conic-gradient(var(--accent) calc(var(--value, 0) * 1%), var(--track) 0); }
progress.spinner { background: conic-gradient(var(--accent) 0.3turn, var(--track) 0);
  animation: spin 6s linear infinite; } /* reduced motion: slower, never stopped */
@media (prefers-reduced-motion: no-preference) { progress.spinner { animation-duration: 1s; } }
@media (forced-colors: active) { progress.round { forced-color-adjust: none;
  --accent: CanvasText; --track: Canvas; } }
@keyframes spin { to { rotate: 1turn; } }
```

- Ring: script sets `--value` (0 to 100) with `value` (typed `attr()` is Newly available);
  register `@property --value` to transition it under `no-preference`. Center text is
  `aria-hidden="true"`; text beyond the value ("3 of 5 files") goes to `aria-valuetext`.
- Spinner: an activity indicator; reduced motion slows it down, never stops it.

## States to test

- Keyboard (Space, arrows), visible focus, forced colors, reduced motion, RTL fills.
- Customizable select where supported and the plain select in Firefox submit the same value.
