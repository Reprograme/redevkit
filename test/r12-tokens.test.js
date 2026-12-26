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

test("M4: a brief cites the section to read instead of copying it, and the whole file stays within reach", () => {
  const briefs = read(BRIEFS);
  assert.match(briefs, /Read: <file › section heading \(lines n-m\) of each spec, contract, data model or DESIGN\.md part the task needs/);
  assert.match(briefs, /The heading decides; the lines are a shortcut/);
  assert.match(briefs, /When a section does not answer, read the whole file and say what you had to look for/);
  assert.match(briefs, /Context already known: <what no file says/);
  // Whoever looks for what is missing cannot be told where to look.
  assert.match(briefs, /Cite the whole file, with no section, for an independent review, a security audit, the coverage mapping of `\{\{CMD:redevkit-test\}\}` and the planner/);
  // The coordinator still needs the evidence: less log, never no result.
  assert.match(briefs, /commands run with results \(the summary line and the failing assertions, never a whole log/);
  assert.match(read(ORCHESTRATE), /the sections to read \(cited, not copied\)/);
  for (const f of ["commands/redevkit-create/SKILL.md", "phases/redevkit-implement/SKILL.md"]) {
    assert.match(read(f), /the sections of the spec, plan and contracts it needs \(file and heading, not a copy\), the reference files the plan's Domain Routing gives its part/, f);
    assert.doesNotMatch(read(f), /excerpts/, f);
  }
});
