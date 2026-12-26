// R13: what the SEO and GEO skills say about their audits and about Google (UI-01, UI-06 and UI-17).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const read = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\s+/g, " ");

test("UI-01: the pass mark and the headings that geo_checker.py requires are documented", () => {
  const mark = /PASS_MARK = (\d+)/.exec(read("audits/geo_checker.py"))[1];
  const skill = read("skills/geo-fundamentals/SKILL.md");
  assert.match(skill, new RegExp(`one \`<h1>\`; in an article also two \`<h2>\`, an author and a date.*below an average of ${mark}%`));
  assert.match(read("audits/README.md"), new RegExp(`average of the pages is below ${mark}%`));
});

test("UI-06: the SEO skill says that a pass does not cover a head that a framework writes", () => {
  assert.match(read("skills/seo-fundamentals/SKILL.md"), /Next\.js Metadata API.*`SKIPPED \(\.\.\.\)` line says so/);
});

test("UI-17: the GEO skill names the report and the switch of Search Console", () => {
  const skill = read("skills/geo-fundamentals/SKILL.md");
  assert.match(skill, /Generative AI performance report of Search Console/);
  assert.match(skill, /Settings > Search generative AI\. A site is included by default/);
});
