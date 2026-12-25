# Passkeys (WebAuthn)

> Part of the `api-patterns` skill. Read it when you add passkey registration, sign-in,
> step-up, or credential management to a web app.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

## Ground Rules

- **Scope.** Passkeys from an auth library (the Better Auth plugin of the Next SaaS template in
  `{{SKILLDIR:app-builder}}/references/template-nextjs-saas.md`) stay valid. This file is for
  a hand-written flow: native `navigator.credentials` calls on the client, no client wrapper.
- **Secure context.** HTTPS in production, `http://localhost` in development.
- **RP ID.** A server constant: the host or a registrable parent of it (`example.com` serves
  `login.example.com`), or a domain whose `/.well-known/webauthn` lists this origin (Related
  Origin Requests). The client reads it from the server options (`publicKey.rp.id`,
  `publicKey.rpId`) or API responses, never from `window.location.hostname`, which breaks on
  parent-domain and related-origin RP IDs.
- **Server.** A maintained WebAuthn server library, pinned, builds options and verifies.
- **IDs.** Credential and user IDs are Base64URL without padding everywhere, test data
  included: `[A-Za-z0-9_-]`, no `=`, `length % 4 !== 1`. Browsers throw `TypeError` on others.
- **AAGUID.** UI hint only (provider name and icon, from a vendored community registry), never
  a security decision: platform passkeys do not attest it. All zeros: "Unknown provider".
- **Algorithms.** `pubKeyCredParams` lists COSE `-7` and `-257`. When the server library and its
  runtime verify ML-DSA, put the ML-DSA IDs they verify first (`-49`, `-48`, `-50`) and keep the
  classical ones: few authenticators create ML-DSA passkeys as of 2026-12. Verification accepts the
  same list, and the public key column must fit about 3.6 KB. A post-quantum audit classifies
  passkeys `TRACK_ONLY` while the server library cannot verify ML-DSA
  (`{{SKILLDIR:vulnerability-scanner}}/references/post-quantum.md`).

Store per credential: `id`, user ID, public key, `counter`, `transports`, device type, backup
state, `aaguid`, `name`, `registeredAt`, `lastUsedAt`.

## Server Contract

| Step | Rule |
| --- | --- |
| Every options call | Random challenge from a CSPRNG, stored in the server session, sent as Base64URL; constant `rp.id` or `rpId` |
| Registration options | `excludeCredentials` with the user's credentials and `transports`; `residentKey: "required"`, `requireResidentKey: true`; `authenticatorAttachment: "platform"` only in promotion flows, omitted in settings so security keys work |
| Sign-in options | `allowCredentials: []` (discoverable credentials) |
| Step-up options | `allowCredentials` with every credential of the signed-in user, never empty |
| Verification | Challenge from the session, single use; origin and RP ID; user presence; user verification as the session expects; counter; unknown credential ID returns `404` |

Store the expected user verification in the session at the options call, never from the
client:

| Situation | `userVerification` | Server check |
| --- | --- | --- |
| Registration, sign-in, quick sign-ins (default) | `"preferred"` | Library option `requireUserVerification: false` |
| Step-up before a sensitive action, or a recorded compliance decision demands UV | `"required"` | UV must be set |

User presence is relaxed (`requireUserPresence: false`) only for credentials made by
conditional create, flagged in the session when those options were issued.

## Registration

In a promotion flow, hide "Create passkey" when `PublicKeyCredential.getClientCapabilities()`
reports no `passkeyPlatformAuthenticator`, and offer other MFA. In settings, show it whenever
`PublicKeyCredential` exists: a security key needs no platform authenticator.

```js
async function registerPasskey(promotion = false) {
  const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(
    await fetchCreationOptions({ promotion }));
  let credential;
  try {
    credential = await navigator.credentials.create({ publicKey });
  } catch (err) {
    // Cancelled, timed out or aborted: the user chose this, no error UI.
    if (err.name === "NotAllowedError" || err.name === "AbortError") return;
    if (err.name === "InvalidStateError") return showMessage("A passkey already exists for this account.");
    throw err; // SecurityError (RP ID or insecure context) and anything else are bugs
  }
  if (!credential) return; // the API may resolve null: nothing was created
  const encoded = credential.toJSON();
  const response = await postRegistration(encoded).catch(reportError); // network error: logged
  if (response?.ok) return showMessage("Passkey saved.");
  // No answer or a 5xx: the server may have stored the key, so do not signal it as unknown.
  if (!response || response.status >= 500) {
    return showMessage("We could not confirm the passkey. Check your passkey list before trying again.");
  }
  if ("signalUnknownCredential" in PublicKeyCredential) {
    try {
      await PublicKeyCredential.signalUnknownCredential({ rpId: publicKey.rp.id, credentialId: encoded.id });
    } catch (err) {
      console.warn(err); // a signal failure is not a user error
    }
  }
  showMessage("We could not save the passkey. Try again.");
}
```

A failed registration is never silent: tell the user and log it. Signal the credential only when the
server refused it (4xx). After a lost answer or a 5xx, a credential the server did not store is
signaled by the `404` of its first sign-in.

## Sign-In

```html
<p id="signin-help">Use your email and password, or a passkey.</p>
<label for="username">Email</label>
<input id="username" name="username" autocomplete="username webauthn" autofocus
       aria-describedby="signin-help">
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password">
<button type="button" id="passkey-button">Sign in with a passkey</button>
```

- `autofocus` only on a dedicated sign-in page or dialog with a descriptive title or name,
  never on a form inside a larger page; add `aria-describedby` pointing at the instructions.
  Visible `<label>` on every input. Form markup:
  `{{SKILLDIR:frontend-architecture}}/references/forms.md`.
- **Conditional UI.** On load, when `capabilities.conditionalGet` is true, call
  `navigator.credentials.get({ publicKey, mediation: "conditional", signal })`: passkeys appear
  in autofill, no dialog. Otherwise the password form is the path.
- **Button.** Abort the conditional request first (`autofill?.abort()`), then call
  `get({ publicKey, signal })` with a new controller; after a cancel, start conditional UI
  again (`startConditionalUI()` creates its own controller).
- On a `404`, call `signalUnknownCredential()` (signed-out only) with `encoded.id`, never
  `rawId`, and tell the user to sign in another way.

```js
let autofill; // controller of the pending conditional request

async function startConditionalUI() {
  const caps = await globalThis.PublicKeyCredential?.getClientCapabilities?.();
  if (!caps?.conditionalGet) return; // no WebAuthn or no detection: the password form stays
  autofill?.abort(); // a used controller never works again: one fresh controller per request
  autofill = new AbortController();
  const { signal } = autofill;
  const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(await fetchRequestOptions());
  try {
    const credential = await navigator.credentials.get({ publicKey, mediation: "conditional", signal });
    await finishSignIn(publicKey, credential);
  } catch (err) {
    // Dismissed, or aborted by the button flow: expected, nothing to show.
    if (err.name === "NotAllowedError" || err.name === "AbortError") return;
    reportError(err);
  }
}

async function finishSignIn(publicKey, credential) {
  if (!credential) return; // get() may resolve null: no passkey was chosen
  const encoded = credential.toJSON();
  let response;
  try {
    response = await postAssertion(encoded);
  } catch (err) { // network failure after the user chose a passkey: never silent
    reportError(err);
    return showSignInError(0);
  }
  if (response.ok) return completeSignIn(await response.json());
  if (response.status === 404 && "signalUnknownCredential" in PublicKeyCredential) {
    try {
      await PublicKeyCredential.signalUnknownCredential({ rpId: publicKey.rpId, credentialId: encoded.id });
    } catch (err) {
      console.warn(err); // a signal failure is not a user error
    }
  }
  showSignInError(response.status);
}
```

## Conditional Create

- Only right after a full sign-in that used a password, every MFA factor passed. Never after a
  magic link, SMS code or federated sign-in.
- Abort the pending conditional `get()`; require `capabilities.conditionalCreate`. Options
  include `rp.id`, `excludeCredentials` and `userVerification: "preferred"` (`"required"` can
  throw `ConstraintError`); call `create({ publicKey, mediation: "conditional" })`.
- Ignore only `InvalidStateError`, `NotAllowedError` and `AbortError`, with a comment, and show
  no error UI: the user did not ask. Log other errors and failed server verifications, and
  signal the credential the server refused (4xx).

## Step-Up Reauthentication

- `allowCredentials` holds every credential of the signed-in user; empty would let another
  account's passkey through. Verification rejects a valid passkey of another user.
- `userVerification: "required"` before sensitive changes (password, payment, new passkey).
- Client: the button flow above, aborting pending conditional requests.

## Management

Endpoints (list, rename, delete, update account `name` and `displayName`) require a session and
check ownership (credential user = session user, or `404`). List and account update return the
server `rpId` and the user's Base64URL `userId`; a rename changes a server label only.

Each row shows provider icon and name, registration and last-use dates, and rename and delete
buttons with accessible names; an empty list shows a message. Call
`signalAllAcceptedCredentials()` on page load and after a delete, and
`signalCurrentUserDetails()` after an account rename. The Signal API is Limited (no Firefox):
detect it, validate IDs first, and treat a failure as a warning, since background sync is not
a user error.

```js
const isBase64Url = (s) => typeof s === "string" && s.length % 4 !== 1 && /^[A-Za-z0-9_-]+$/.test(s);

async function syncAcceptedCredentials({ rpId, userId, credentials }) {
  if (!globalThis.PublicKeyCredential?.signalAllAcceptedCredentials) return; // no WebAuthn or no Signal API
  const ids = credentials.map((c) => c.id);
  if (!rpId || !isBase64Url(userId) || !ids.every(isBase64Url)) return console.warn("passkey sync skipped: bad IDs");
  try {
    await PublicKeyCredential.signalAllAcceptedCredentials({ rpId, userId, allAcceptedCredentialIds: ids });
  } catch (err) {
    console.warn("passkey sync failed", err);
  }
}
```

## Support and Fallbacks

| Feature | Support | Without it |
| --- | --- | --- |
| `getClientCapabilities()`, `parseCreationOptionsFromJSON()`, `parseRequestOptionsFromJSON()`, `toJSON()` | Newly available | Hide passkey UI, or a JSON helper polyfill (below) |
| Signal API | Limited (no Firefox) | Skip the call; server state still works |
| `uiMode: "immediate"` | Limited | Standard sign-in |

A helper polyfill is a dependency: installed with the project's package manager at a pinned
version only when `plan.md` or `tasks.md` lists it, loaded with `import()` after the detection
fails. Never a CDN URL. Otherwise return it as a recommendation (canonical rule:
`{{SKILL:frontend-architecture}}` › "Platform APIs in frameworks").

## Quick Sign-Ins

`navigator.credentials.get({ password: true, publicKey, uiMode: "immediate" })` (Limited)
shows local passkeys and saved passwords and fails fast with `NotAllowedError` if none exist.

- Use it at moments of intent: header "Sign in", checkout, a favorite button, a paywall. Never
  on the sign-in page (it hides QR and security-key options: a dead end), never for step-up.
- Require `capabilities.immediateGet`: other browsers ignore `uiMode` and open a modal. Treat
  "unsupported" like `NotAllowedError`.
- Call it in a click handler, never on load, with `allowCredentials` empty or absent (a
  non-empty list rejects) and no `signal` (abort pending conditional requests first). Server
  options as for sign-in.
- The result is a passkey or, where `password: true` is supported (Chromium only), a
  `PasswordCredential`: branch on `cred.type` and verify each at its own endpoint.
- `NotAllowedError`: continue to the normal sign-in with a return URL, or reveal an inline form
  and move focus to its first field, announced through the page's one polite live region
  (`{{SKILLDIR:frontend-architecture}}/references/accessibility.md`). On success, complete the
  action, return focus to the control that started it and announce the state.

## States to Test

- Registration: duplicate, cancel (no error UI), server rejection (signal and message),
  network error and 5xx (message, no signal).
- A reused or foreign challenge is rejected; an unknown credential gives `404` and a signal.
- Step-up with another account's valid passkey is rejected.
- User presence is relaxed only for conditional create; another user's credential ID gives
  `404` on rename or delete.

jsdom has no WebAuthn: use a real browser with a virtual authenticator.
