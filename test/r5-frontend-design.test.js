// Review 5, slice frontend-design: guards for frontend-design and tailwind-patterns fixes
// (RELATAGY C5/C6/C7/A19/A20/M28/M29/M30/M40/B14/B19/B22, RELATCLA J29/J31-J35).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const ref = (name) => raw(`skills/frontend-design/references/${name}.md`);

test("r5 C7/J29: GSAP skeletons use gsap.matchMedia, no Motion import, no stale distance", () => {
  const md = ref("motion-performance");
  const gsapBlocks = md.split("```tsx").slice(1, 3).map((b) => b.split("```")[0]);
  assert.equal(gsapBlocks.length, 2);
  for (const b of gsapBlocks) {
    assert.doesNotMatch(b, /motion\/react/);
    assert.match(b, /mm\.add\("\(prefers-reduced-motion: no-preference\)"/);
    assert.match(b, /return \(\) => mm\.revert\(\);/);
  }
  assert.doesNotMatch(gsapBlocks[0], /stack-card sticky/);
  assert.match(gsapBlocks[0], /gsap\.to\(card\.firstElementChild/);
  assert.match(gsapBlocks[1], /x: \(\) => -distance\(\)/);
  assert.match(gsapBlocks[1], /end: \(\) => `\+=\$\{distance\(\)\}`/);
  assert.match(gsapBlocks[1], /Math\.max\(0,/);
});

test("r5 C6: reduced-transparency fallback has a dark variant", () => {
  const md = ref("design-system-sources");
  assert.match(md, /@media \(prefers-reduced-transparency: reduce\) and \(prefers-color-scheme: dark\)/);
});

test("r5 C5: the truncation reveal's margin transition is a recorded 6.A exception", () => {
  assert.match(ref("motion-performance"), /truncated-label reveal may transition its span's `margin-inline-start`/);
  assert.match(ref("scroll-and-overflow"), /a recorded layout exception \(Section 6\.A/);
});

test("r5 A20/B19/B22: swapView awaits finished, toggle script allowlists, zero-size guard", () => {
  assert.match(ref("view-transitions"), /await vt\.finished\.finally\(/);
  assert.match(ref("color-theming"), /stored === "light" \|\| stored === "dark" \? stored : "light dark"/);
  assert.match(ref("html-in-canvas"), /if \(!w \|\| !h\) return null;/);
});

test("r5 A19/M28/M30/B14: no pure white backgrounds, AA secondary text, push moves down", () => {
  const minimalist = ref("style-minimalist");
  assert.doesNotMatch(minimalist, /#787774/);
  assert.doesNotMatch(minimalist, /Pure White/);
  assert.match(minimalist, /Color mode \(Section 6\.C\)/);
  const brutalist = ref("style-brutalist");
  assert.match(brutalist, /Color mode \(Section 6\.C\)/);
  assert.match(brutalist, /`#C41010`/);
  assert.doesNotMatch(ref("motion-performance"), /`bg-white dark:/);
  assert.doesNotMatch(raw("skills/tailwind-patterns/SKILL.md"), /\| `bg-white` \|/);
  assert.doesNotMatch(ref("directives"), /-translate-y-\[1px\]/);
});

test("r5 M29/M40: tailwind-patterns gates motion and uses v4 dark-mode syntax", () => {
  const md = raw("skills/tailwind-patterns/SKILL.md");
  assert.match(md, /`motion-safe:hover:scale-105 motion-safe:transition-transform`/);
  assert.doesNotMatch(md, /\| `selector` \|/);
  assert.match(md, /@custom-variant dark \(&:where\(\.dark, \.dark \*\)\);/);
});
