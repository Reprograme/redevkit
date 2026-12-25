# Frontend Architecture: Form Validation

> Part of the `frontend-architecture` skill. Read it when you decide when a form shows, links
> and announces its errors.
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

## The schema decides, this reference times

- The schema (zod, yup, valibot; vee-validate in Vue) decides what is valid and the server
  checks again; this file decides when errors show and how they are announced. Markup:
  [forms](forms.md).
- `:user-invalid` reads native validation only: feed a schema-only rule through
  `setCustomValidity(message)`, cleared with `setCustomValidity("")`.
- A form library's touched state (react-hook-form `mode: "onTouched"` and `touchedFields`,
  vee-validate `meta.touched`) turns true on any blur, so by itself it flags a field that was
  only tabbed through. Keep two flags per field, as the script below does: `edited`, set by the
  change handler, and `left`, set on a blur when `edited`. Show the error when `left`, or after
  a submit (`isSubmitted`, `submitCount > 0`); a form reset clears both. Never `dirtyFields` or
  `meta.dirty`: they compare with the initial value, so a field typed and erased shows nothing.
  Set `aria-invalid` and the error link from the same condition; keep the page's one polite live
  region ([accessibility](accessibility.md)) as below.
- Tailwind v4.1+: `user-invalid:` and `user-valid:` variants (confirm in the installed version).

## Timing

| Event | Do |
| --- | --- |
| Page load, focus, Tab through | Nothing: an untouched field is not an error |
| `input` | Clear the error once the value is valid; never announce while typing |
| `blur` or `change` after an edit | Show and announce the error |
| `submit` | Block, flag failing fields, focus the first (or an error summary on long forms) |

- `:user-invalid` and `:user-valid` (Widely available) follow this table natively: they match
  after the user changed and left the field, or after a submit attempt. Never `:invalid`
  alone: it marks empty required fields on load.
- Native validation focuses the first invalid field. With `novalidate`, call
  `form.checkValidity()` in `submit` (it fires the `invalid` events the script below needs),
  then focus the first invalid field yourself. Submit stays enabled.
- `<select required>` with a first `<option value="" disabled selected>` stays neutral until
  the user changes it (some browsers also count opening and closing it).
- `type="email"` accepts `user@localhost`; stricter checks live in the schema. `pattern`
  matches the whole value and compiles with the `v` flag: inside classes escape `-`, `(`, `)`,
  `[`, `{`, `}`, `/` and `|`, or the browser ignores the whole pattern.

## Error messages

- Visible text that names the field and the fix. One style per form: word each message as an
  error, or start it with a library icon (`aria-hidden="true"`) plus visually hidden "Error:"
  text, which the announcement below reads (`textContent`). Never color alone, never emoji.
- Hint above the input, error after it. The error joins `aria-describedby`, after the hint,
  only while shown.
- Password rules: a list above the input, in `aria-describedby`, visible while typing, plus
  the field's own error text (a red list says nothing to a screen reader). Never hide the list
  with `display: none` on blur: the submit button moves under the pointer and the click is lost.

```html
<div class="field">
  <label for="email">Email</label>
  <p id="email-hint" class="hint">Format: you@example.com</p>
  <input id="email" name="email" type="email" autocomplete="email" required
    aria-describedby="email-hint" aria-invalid="false" data-error="email-error">
  <p id="email-error" class="error">Email is missing or not valid. Use the format you@example.com.</p>
</div>
```

```css
/* Tokens from DESIGN.md. :is() survives an unknown :user-invalid; .is-touched is the fallback;
   [aria-invalid="true"] also shows a server-flagged error. */
.error { display: none; color: var(--error); }
:is(:user-invalid, .is-touched:invalid, [aria-invalid="true"]) ~ .error { display: block; }
:is(:user-invalid, .is-touched:invalid, [aria-invalid="true"]) {
  border-color: var(--error);
  box-shadow: inset 0 0 0 1px var(--error); /* thicker edge, no layout shift */
}
```

## Sync aria-invalid and announce

- `aria-invalid="false"` from the start (Firefox and Safari expose an empty required field as
  invalid on load; Chromium needs `"true"` after interaction), `"true"` only while
  `:user-invalid` matches. A `"true"` set by a server check is left alone until the user edits
  that field.
- Never put the error's id in `aria-describedby` in markup (except on a server-flagged field,
  whose error shows): referenced text is read even while hidden. The script adds the
  `data-error` id while the field is invalid.
- The page's one polite live region, present from load ([accessibility](accessibility.md);
  Tailwind `sr-only`), reads the message 500 ms after the field is left, so it does not talk
  over the next field. A field inside an open modal `<dialog>` uses the polite region inside
  that dialog instead (the page is inert; see Live regions in
  [accessibility](accessibility.md)). Never make each error a live region: one that is shown
  rather than changed is not announced reliably. After a failed submit, focus reads the first
  error: do not announce those.

```js
// One polite region per page: <div id="status" class="visually-hidden" aria-live="polite">,
// plus one inside each modal dialog that holds fields.
const INVALID = ":is(:user-invalid, .is-touched:invalid)";
const FIELDS = "input, select, textarea";
const regionFor = (el) =>
  el.closest("dialog:modal")?.querySelector('[aria-live="polite"]') ?? document.getElementById("status");
const flagged = new WeakSet();
const announced = new WeakSet();
let timer, lastField;

function linkError(el, show) {
  const id = el.dataset.error;
  if (!id) return;
  const ids = (el.getAttribute("aria-describedby") ?? "").split(/\s+/).filter((x) => x && x !== id);
  if (show) ids.push(id);
  if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
  else el.removeAttribute("aria-describedby");
}

function announce(el) {
  const error = document.getElementById(el.dataset.error ?? "");
  const live = regionFor(el);
  if (!error || !live) return;
  clearTimeout(timer);
  live.textContent = "";
  lastField = el;
  timer = setTimeout(() => { live.textContent = error.textContent.trim(); }, 500);
}

function sync(el, speak = false) {
  if (!el.matches?.(FIELDS)) return;
  if (el.matches(INVALID)) {
    if (speak && !announced.has(el)) { announce(el); announced.add(el); }
    el.setAttribute("aria-invalid", "true");
    linkError(el, true);
    flagged.add(el);
  } else if (flagged.has(el) || el.getAttribute("aria-invalid") !== "true") {
    el.setAttribute("aria-invalid", "false");
    linkError(el, false);
    flagged.delete(el);
    announced.delete(el);
    if (lastField === el) {
      clearTimeout(timer);
      const live = regionFor(el);
      if (live) live.textContent = "";
    }
  }
}

if (!CSS.supports("selector(:user-invalid)")) {
  // Old-engine fallback (tech.md); registered first so sync() sees the class.
  const touch = (e) => e.target.classList?.add("is-touched");
  const edited = new WeakSet(); // typed and erased before blur fires no change event
  document.addEventListener("input", (e) => edited.add(e.target), true);
  document.addEventListener("blur", (e) => { if (edited.has(e.target)) touch(e); }, true);
  document.addEventListener("change", touch, true);
  document.addEventListener("invalid", touch, true);
  document.addEventListener("reset", (e) =>
    [...e.target.elements].forEach((el) => { el.classList.remove("is-touched"); edited.delete(el); }), true);
}
document.querySelectorAll(FIELDS).forEach((el) => sync(el));
document.addEventListener("blur", (e) => sync(e.target, true), true);
document.addEventListener("change", (e) => sync(e.target, true), true);
document.addEventListener("input", (e) => {
  // An edit voids a server-flagged "true": sync() may clear it now.
  if (e.target.getAttribute?.("aria-invalid") === "true") flagged.add(e.target);
  sync(e.target);
});
document.addEventListener("invalid", (e) => { announced.add(e.target); sync(e.target); }, true);
// :user-invalid clears only after the reset event.
document.addEventListener("reset", (e) => setTimeout(() => [...e.target.elements].forEach((el) => sync(el))), true);
```

In a component, attach the listeners to the form in a client effect; remove them on unmount.

## States to test

- Load and Tab through: nothing shown or announced; `aria-invalid="false"` everywhere.
- Edit to invalid and leave: error shown, `aria-invalid="true"`, error described, announced
  once. Fixing it while typing clears all of it.
- Submit empty: every required field flagged, focus on the first, no extra announcement.
- A required `<select>` on a phone: OS pickers blur differently, so check the timing there.
- Reset clears every state. Use a real browser; with the fallback, test both paths.
