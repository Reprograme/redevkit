# Frontend Architecture: Forms

> Part of the `frontend-architecture` skill. Read it when you write a form: markup, autofill,
> one-time codes, Enter to submit.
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

## Schema first, native attributes second

- The schema (zod, yup, valibot; vee-validate in Vue) holds the rules and the server validates
  again: client checks are UX, never integrity. Native attributes (`required`, `type`,
  `minlength`, `pattern`, `autocomplete`) mirror it for the browser's UI, autofill and
  keyboards. Error timing: [form-validation](form-validation.md). Controls:
  [form-controls](form-controls.md).
- Where the list `{{SKILL:web-design-guidelines}}` fetches differs (`type="number"`,
  `autocomplete="off"`, live regions), this reference prevails. JSX uses camelCase
  (`htmlFor`, `autoComplete`, `inputMode`, `enterKeyHint`, `spellCheck`, `autoCorrect`,
  `minLength`).

## Structure

- A real `<form>` with `action`, `method` and `<button type="submit">`: it works without
  JavaScript, submits on Enter and lets password managers save credentials.
  `post` for mutations and sensitive data, `get` for search. Search forms go in `<search>`.
- Every control has a stable, meaningful `name` (`email`): autofill and password managers key
  on `name` and `autocomplete`, so a per-instance `id` is fine.
- Helper buttons get `type="button"`. Never nest forms. Group with `<fieldset>` and a first
  child `<legend>`. Several forms: each gets `aria-labelledby` to its heading.
- Submit labels name the action: "Create account", "Pay $42.00".
- One column; DOM order is the visual and Tab order. Never auto-submit on a select, radio or
  checkbox change. No inline handlers (`onclick="..."`): they break a strict CSP.
- Script submission: `preventDefault()` in `submit`, send `new FormData(form)`, keep the
  server path working without JavaScript. From code, `form.requestSubmit()`; never
  `form.submit()`, which skips the `submit` event and validation.
- Submit stays enabled. While a valid submission is in flight, ignore repeat submits and mark
  the button `aria-disabled="true"` (`disabled` would drop its focus). Announce the result
  through the page's one polite live region ([accessibility](accessibility.md)).
- Mutations carry a CSRF token. A honeypot sits in a `hidden` wrapper; never `aria-hidden` on
  a focusable input.
- Multi-step: a step list with `aria-current="step"`; data survives back and forth; on a step
  change focus the step heading (`tabindex="-1"`); inactive steps get `hidden` or `inert`.

## Labels and hints

- Every control has a visible `<label for>` (or a wrapping label): above text inputs,
  `<select>` and `<textarea>`; inline after a checkbox or radio.
- A placeholder is never a label nor the only hint: it vanishes while typing.
  `accessibility_checker.py`, `ux_audit.py` and `playwright_runner.py` accept a `title` or, as the
  last resort, a placeholder as the name of a field, as browsers do, and the first also an `id` or a
  `name`; passing them is not proof of a label.
- Format hints and rules ("MM/YY", password rules) sit visibly above the input, linked with
  `aria-describedby`: the virtual keyboard and autofill popover cover what is below.
- Required: the `required` attribute plus `<span aria-hidden="true">*</span>` in the label,
  explained once before the form.
- No `aria-label` over a visible label; the accessible name contains the visible text (WCAG
  2.5.3). Set `lang` on `<html>`.

## Choosing the control

| Options | Choice | Element |
| --- | --- | --- |
| 1 | On or off | Checkbox (switch: [form-controls](form-controls.md)) |
| 2 to 5 | One | Radio group in a `<fieldset>` |
| 6 or more | One | `<select>` |
| Long or dynamic (countries) | One | `<input list>` with `<datalist>` |
| 2 or more | Several | Checkboxes |

## Types, keyboards and autofill

- `type="email"`, `tel`, `url`, `search`, `password` bring the right keyboard and checks.
- Never `type="number"` for identifiers (card, postal code, phone, code): it drops leading
  zeros, adds spinners and changes on scroll. Use `type="text" inputmode="numeric"` for card
  numbers and codes, `type="tel"` for phones, and plain `type="text"` for postal codes (many
  contain letters).
- One input per value; never auto-advancing boxes for a card, phone or code (autofill, paste
  and screen readers break). Fake segments on one input with `letter-spacing`.
- Every field gets its `autocomplete` token (table below). Avoid `autocomplete="off"`; never
  on sign-in, code, address or payment fields. Never block paste.
- Identifiers (usernames, codes, URLs): `spellcheck="false"`, `autocorrect="off"` (Newly
  available), `autocapitalize="none"`; `type="email"` already disables the last two.
- `enterkeyhint` (`next`, `done`, `search`, `send`) labels the virtual Enter key of editable
  fields; on a button it does nothing.
- `font: inherit; font-size: max(1rem, 1em)` on controls (under 16px iOS zooms the page).
- Touch targets (24×24 CSS px floor, the `DESIGN.md` target on coarse pointers):
  `{{SKILLDIR:frontend-design}}/references/responsive-layout.md` › Targets.

## Autocomplete tokens per case

| Case | Field | Attributes |
| --- | --- | --- |
| Sign-in | Email or username | `type="email"` (or `text`) `autocomplete="username"` |
| Sign-in | Password | `type="password" autocomplete="current-password"` |
| Sign-up | Email | `type="email" autocomplete="username"` |
| Sign-up | Password | `type="password" autocomplete="new-password"`, rules above |
| Any | Name, email, phone | `autocomplete="name"` (one field); `type="email" autocomplete="email"`; `type="tel" autocomplete="tel"` |
| Address | Street | `<textarea autocomplete="street-address">`, or `address-line1`, `address-line2`, `address-line3` (only line 1 required) |
| Address | City, region, postal code, country | `address-level2`, `address-level1`, `postal-code` (`type="text"`), `country` or `country-name` |
| Two addresses | Each field | Prefix: `"shipping street-address"`, `"billing postal-code"` |
| Payment | Card number | `type="text" inputmode="numeric" autocomplete="cc-number"` |
| Payment | Name, expiry | `cc-name`; `cc-exp` with "MM/YY" above (or `cc-exp-month`, `cc-exp-year`) |
| Payment | Security code | `type="text" inputmode="numeric" autocomplete="cc-csc" pattern="\d{3,4}"` |
| Verification | One-time code | `type="text" inputmode="numeric" autocomplete="one-time-code"`, `pattern`, `maxlength` |

## Sign-in and sign-up

- Sign-in has its own `<form>`, placed high so the virtual keyboard cannot hide the button.
- "Show password": `<button type="button" aria-pressed="false">` with a fixed label, switching
  the input `type` between `password` and `text`. Sign-in links "Forgot password".
- No "confirm email" or "confirm password" field: verify the email, make reset easy.
- Ask for a username only if the product needs one; let users change it; the backend keys
  accounts on its own ID. Federated sign-in when the spec lists it. Passkeys:
  `{{SKILLDIR:api-patterns}}/references/passkeys.md`.
- Names: one field, never Latin-only: do not restrict characters (if a check is required:
  `/^[\p{L}\p{M}\s'’.\-]+$/u`, `-` escaped so it also compiles as a `pattern`; never
  `[A-Za-z]`); the backend handles Unicode safely.

## Addresses and payment

- No "normal" address format exists: prefer one `<textarea>`; postal code required only where
  the country has one. Two addresses: billing defaults to shipping via a "Same as shipping
  address" checkbox; tokens scoped per `<fieldset>`.
- Card number: one field; allow spaces, strip them before use. Lengths vary: the schema
  counts the digits; no `maxlength` on the formatted value.
- Security code: visible `type="text"` (masking only hides typos).
- Card data follows the payment provider's integration (hosted fields or tokenization) on
  client and server; never log it.

## One-time codes

- One input (table), hint above, `method="post"`, a submit button; never `type="tel"`.
- The SMS's last line binds the code to the origin, so it is suggested only there:

  ```text
  Your verification code is 123456.

  @example.com #123456
  ```

  Readable text first; `@host #code` alone on the last line; host only (no scheme, port,
  path); one space between tokens. A cross-origin iframe adds its host after the code and
  needs `otp-credentials` delegation (Limited: Chromium only).
- WebOTP is optional and Limited (Chromium only: Firefox and Safari have no `OTPCredential`;
  Safari fills the code through `autocomplete="one-time-code"`). Without it, keyboard
  suggestions and manual entry remain; no polyfill can read SMS.

```js
let otpAbort;
async function listenForOtp(form, input) {
  if (!("OTPCredential" in window)) return;
  otpAbort?.abort(); // a resend replaces the previous request
  otpAbort = new AbortController();
  try {
    const otp = await navigator.credentials.get({ otp: { transport: ["sms"] }, signal: otpAbort.signal });
    if (!otp) return;
    input.value = otp.code;
    form.requestSubmit(); // runs submit handlers and validation
  } catch (err) {
    if (err.name !== "AbortError") console.error(err);
  }
}
```

Call it when the code step renders and on "Resend code"; `otpAbort?.abort()` on submit and
unmount. SMS codes are exposed to SIM swap; phishing-resistant sign-in uses passkeys.

## Enter to submit with an IME

Native implicit submission needs nothing. A custom Enter handler (chat `<textarea>`, inline
rename, command palette) ignores the Enter that confirms an IME candidate (Japanese, Chinese,
Korean):

```js
messageBox.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey) return; // Shift+Enter: newline
  // keyCode 229 also catches an engine (Safari) that ends the composition
  // before this keydown, so isComposing already reads false.
  if (event.isComposing || event.keyCode === 229) return;
  event.preventDefault(); // no newline, no second implicit submit
  form.requestSubmit();
});
```

- The `keyCode` test checks the event, not the browser. Where `keyCode` is banned, ignore an
  Enter within 50 ms (`event.timeStamp`) of the last `compositionend`.
- React: the synthetic event lacks `isComposing`; read `event.nativeEvent.isComposing`.
- Single-line input: drop the `shiftKey` test. Keep a submit button.

## States to test

- Keyboard only (Tab, Shift+Tab, Space, Enter, arrows), focus always visible.
- Autofill fills the right fields; the password manager offers to save after sign-up; paste
  works in password and code fields; leading zeros survive.
- IME composition plus Enter never submits. Analytics labels carry no personal data.
