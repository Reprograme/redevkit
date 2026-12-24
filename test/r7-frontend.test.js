// Audit of 1.5.2, slice frontend: guards for the SK2 fixes in frontend-design, frontend-architecture,
// nextjs-react-expert, tailwind-patterns, performance-profiling and design-spec.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, "skills", rel), "utf8");
const design = (name) => raw(`frontend-design/references/${name}.md`);
const next = (name) => raw(`nextjs-react-expert/references/${name}.md`);
const blocks = (md, lang) => md.split("```" + lang + "\n").slice(1).map((b) => b.split("\n```")[0]);

test("r7 SK2-01/04/05/06: motion skeletons stack, pan, keep a stable height and type-check", () => {
  const [sticky, pan, reveal] = blocks(design("motion-performance"), "tsx");
  assert.match(sticky, /className="stack-card relative min-h-svh /);
  assert.match(pan, /className="flex h-svh items-center \*:shrink-0"/);
  assert.doesNotMatch(sticky + pan, /dvh/);
  assert.match(reveal, /ease: \[0\.16, 1, 0\.3, 1\] as const/);
});

test("r7 SK2-02: named spacing tokens stay out of the Tailwind @theme", () => {
  const css = blocks(raw("tailwind-patterns/SKILL.md"), "css")[0];
  const theme = css.slice(css.indexOf("@theme {"), css.indexOf("\n}"));
  assert.match(theme, /--color-primary/);
  assert.doesNotMatch(theme, /--spacing-(\d*xs|sm|md|lg|\d*xl)\b/);
  assert.match(css, /:root \{\n {2}--spacing-xs: 0\.25rem;/);
});

test("r7 SK2-03: directives and preflight state the same layout-family limit", () => {
  assert.match(design("directives"), /can appear at most TWICE on the page/);
  assert.match(design("preflight"), /no layout family appears more than twice/);
});

test("r7 SK2-04: heroes use svh in every reference", () => {
  assert.match(design("foundations"), /Use `min-h-svh`/);
  assert.match(design("redesign"), /Replace with `min-height: 100svh`/);
  assert.match(design("preflight"), /`min-h-svh`\), never `h-screen` or `dvh`/);
  assert.match(design("responsive-layout"), /`min-block-size: 100svh` for heroes/);
  for (const file of fs.readdirSync(path.join(KIT_ROOT, "skills/frontend-design/references"))) {
    assert.doesNotMatch(raw(`frontend-design/references/${file}`), /\bmin-h-(?:\[100[dv]vh\]|(?:screen|dvh)\b)/, file);
  }
});

test("r7 SK2-08/09: no sans in the serif pool, no dead or deprecated package recommended", () => {
  const pool = design("directives").split("\n").find((l) => l.includes("If a serif is justified"));
  assert.doesNotMatch(pool, /Grotesque|Söhne|Architekt/);
  const both = design("foundations") + design("design-system-sources");
  assert.doesNotMatch(both, /`uswds`|hugeicons-react|@atlaskit\/card|polaris-react/);
  assert.match(both, /`@uswds\/uswds`/);
});

test("r7 SK2-10: a form library's touched state alone never shows an error", () => {
  const md = raw("frontend-architecture/references/form-validation.md");
  assert.match(md, /Show the error when `left`, or after\s+a submit/);
  assert.match(md, /Never `dirtyFields` or\s+`meta\.dirty`/);
});

test("r7 SK2-12/13/22: the nextjs-react-expert map matches its references", () => {
  const md = raw("nextjs-react-expert/SKILL.md");
  assert.doesNotMatch(md, /virtualization, images|section 6 \(virtualization|Time to Interactive|\bTTI\b/);
  assert.match(md, /next analyze --output/);
  assert.doesNotMatch(next("2-bundle-bundle-size-optimization"), /Time to Interactive/);
});

test("r7 SK2-14/21: bundle rules use public subpaths and explain the build-time guard", () => {
  const md = next("2-bundle-bundle-size-optimization");
  assert.doesNotMatch(md, /lucide-react\/dist/);
  assert.match(md, /from 'lucide-react\/icons\/check'/);
  assert.match(md, /optimizePackageImports: \['@phosphor-icons\/react'\]/);
  assert.doesNotMatch(md, /from running during SSR/);
});

test("r7 SK2-15/16/19/20/25/26: React and Next.js snippets", () => {
  assert.doesNotMatch(next("5-rerender-re-render-optimization"), /results in broken memoization/);
  const cache = next("9-cache-components");
  assert.ok(cache.indexOf("cacheComponents: true") < cache.indexOf("## 1. The `use cache` Directive"));
  assert.doesNotMatch(next("8-advanced-advanced-patterns"), /\(e\) => void|const listener = \(e\) =>/);
  const circles = next("6-rendering-rendering-performance").match(/<circle [^>]*>/g);
  assert.equal(circles.length, 2);
  for (const c of circles) assert.match(c, /fill="none"/);
  assert.match(next("6-rendering-rendering-performance"), /`<Activity>` \(React 19\.2\+\)/);
  assert.match(next("3-server-server-side-performance"), /userId: z\.uuid\(\)/);
});

test("r7 SK2-23/24: passive and localStorage rules state current browser behavior", () => {
  const md = next("4-client-client-side-data-fetching");
  assert.doesNotMatch(md, /document\.addEventListener\('(touchstart|wheel)'/);
  assert.match(md, /On `window`, `document`, `<html>` and `<body>` these listeners are passive by default/);
  assert.doesNotMatch(md, /incognito/);
});

test("r7 SK2-17/18: the spinner never stops and the cn() example uses tokens", () => {
  assert.match(raw("tailwind-patterns/SKILL.md"), /`animate-spin motion-reduce:animate-\[spin_3s_linear_infinite\]`/);
  assert.doesNotMatch(raw("frontend-architecture/SKILL.md"), /bg-blue-500 text-white/);
});

test("r7 SK2-34: every frontend-design reference that cites \"Section N\" says what it refers to", () => {
  const dir = path.join(KIT_ROOT, "skills/frontend-design/references");
  for (const file of fs.readdirSync(dir)) {
    const md = fs.readFileSync(path.join(dir, file), "utf8");
    if (!/Sections? \d/.test(md)) continue;
    assert.match(md.replace(/\n> /g, " "), /"Section N" refers to the section map in the skill's `SKILL\.md`/, file);
  }
});
