// Review 5, slice web-platform: guards for MWG reference fixes (RELATAGY A22/A23/M31/M32/M38/M40/B15/B17,
// RELATCLA B-02/C-05/C-07/C-09).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");

test("r5 A22/C-05: passkey Signal API detection survives a missing PublicKeyCredential; UV levels follow MWG", () => {
  const md = raw("skills/api-patterns/references/passkeys.md");
  assert.match(md, /if \(!globalThis\.PublicKeyCredential\?\.signalAllAcceptedCredentials\) return;/);
  assert.match(md, /\| Registration, sign-in, quick sign-ins \(default\) \| `"preferred"` \|/);
  assert.match(md, /\| Step-up before a sensitive action, or a recorded compliance decision demands UV \| `"required"` \|/);
});

test("r5 A23/B-02: moveNode() uses moveBefore() only within one root and reopens only modal dialogs", () => {
  const md = raw("skills/frontend-architecture/references/dom-interaction-patterns.md");
  assert.match(md, /getRootNode\(\{ composed: true \}\) === node\.getRootNode\(\{ composed: true \}\)/);
  assert.match(md, /"moveBefore" in Element\.prototype && sameRoot/);
  assert.match(md, /el\.matches\("dialog:modal"\)/);
  assert.doesNotMatch(md, /el\.matches\(":modal"\)/);
});

test("r5 M31: a failed DOMPurify load is not cached", () => {
  const md = raw("skills/vulnerability-scanner/references/dom-xss.md");
  assert.match(md, /purify = undefined;/);
});

test("r5 M32: the drawer backdrop custom property inherits into ::backdrop", () => {
  assert.match(raw("skills/frontend-architecture/references/native-overlays.md"), /`inherits: true`/);
});

test("r5 M38: the Temporal polyfill path formats with the package's Intl", () => {
  const md = raw("skills/i18n-localization/references/dates-times-temporal.md");
  assert.match(md, /TemporalIntl = polyfill\.Intl;/);
  assert.match(md, /temporal-polyfill\/full/);
});

test("r5 M40: frontend-architecture writes no layer count", () => {
  assert.doesNotMatch(raw("skills/frontend-architecture/SKILL.md"), /four layers/);
});

test("r5 B15: onScrollEnd() returns a cleanup and passes the event in the fallback", () => {
  const md = raw("skills/performance-profiling/references/responsiveness-rendering.md");
  assert.match(md, /setTimeout\(\(\) => handler\(event\), 100\)/);
  assert.match(md, /return \(\) => target\.removeEventListener\("scrollend", handler\);/);
});

test("r5 B17: an edit clears a server-flagged aria-invalid", () => {
  const md = raw("skills/frontend-architecture/references/form-validation.md");
  assert.match(md, /if \(e\.target\.getAttribute\?\.\("aria-invalid"\) === "true"\) flagged\.add\(e\.target\);/);
});

test("r5 C-07/C-09: INP beacon sends the split fields; Lighthouse installs are pinned", () => {
  const field = raw("skills/performance-profiling/references/field-measurement.md");
  assert.match(field, /forcedStyle: script\?\.forcedStyleDuration/);
  assert.match(field, /forcedLayout: script\?\.forcedLayoutDuration/);
  const skill = raw("skills/performance-profiling/SKILL.md");
  assert.match(skill, /npm install -g lighthouse@<version>/);
  assert.match(skill, /npx lighthouse@<version> <url>/);
  assert.doesNotMatch(skill, /(npx|-g) lighthouse(?!@)/);
});
