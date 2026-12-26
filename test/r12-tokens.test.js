// Guards for the 2.1.0 changes: less context written again, fewer refused commands, less rework.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT, applyConditionals } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const flat = (text) => text.replace(/\s+/g, " ");
const read = (rel) => flat(raw(rel));
const forTarget = (rel, target) => flat(applyConditionals(raw(rel), new Set([target])));
const ORCHESTRATE = "phases/redevkit-orchestrate/SKILL.md";
const BRIEFS = "phases/redevkit-orchestrate/references/briefs.md";
const PATTERNS = "phases/redevkit-orchestrate/references/patterns.md";

test("M2: on Claude Code a subagent is continued only while its cache is warm, by the clock", () => {
  const claude = forTarget(ORCHESTRATE, "claude");
  assert.match(claude, /Five minutes after its last request a subagent's cache expires, and continuing it writes its whole context again/);
  // The report time comes from the subagent: the calls of a parallel batch all return together.
  assert.match(claude, /The report ends with the time it was written \(`date`\)/);
  assert.match(claude, /Continue the subagent only when less than 4 minutes passed between the two/);
  assert.match(claude, /when the report has no time, start a new one with a complete brief/);
  assert.match(claude, /continuing the same subagent when the runtime supports it and its cache is warm \(step 5\)/);
  assert.match(forTarget(BRIEFS, "claude"), /the time \(`date`, run beside your last command\)/);
  assert.match(forTarget(PATTERNS, "claude"), /Any "continue" above, 4 minutes or more after the subagent's report: a new subagent with a complete brief/);
  // Not measured on Codex, whose cache lasts longer: no clock there.
  for (const f of [ORCHESTRATE, BRIEFS, PATTERNS]) assert.doesNotMatch(forTarget(f, "codex"), /`date`|4 minutes|cache is warm/, f);
});
