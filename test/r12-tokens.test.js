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

test("M5: every subagent and the coordinator run plain commands, and never print the exit code", () => {
  // 83 of 137 commands with `$?` were refused in r27-r29, against 82 of 731 that start with `cd`.
  const rule = /One plain command per shell call: no `echo \$\?` \(the tool reports a command that fails\), loops, `\{a,b\}` lists, `\$\{\.\.\.\}` or `VAR=x` prefixes/;
  assert.match(read(BRIEFS), rule);
  assert.match(read(BRIEFS), /A command that `tech\.md` or a skill gives runs as written/);
  assert.match(read(ORCHESTRATE), /The shell rule of the briefs \(`Rules`\) is yours too/);
  assert.match(read("skills/lint-and-validate/SKILL.md"), /Run each check as a command of its own/);
});

test("M5: the kit's own instructions for agents do not teach what the rule forbids", () => {
  // Scripts for a person or a file (bash-linux, mobile builds, the detection snippet) are not agent calls.
  for (const f of [BRIEFS, ORCHESTRATE, "skills/lint-and-validate/SKILL.md", "commands/redevkit-test/SKILL.md", "phases/redevkit-implement/SKILL.md"]) {
    const text = raw(f).replace(/One plain command per shell call:[\s\S]*?prefixes|with no `echo \$\?` after it/, "");
    assert.doesNotMatch(text, /`[^`\n]*(\$\?|PIPESTATUS|for \w+ in )[^`\n]*`|`(CI|NODE_ENV|FORCE_COLOR)=[^`\s]+ [^`\n]*`|`npm run lint &&/, f);
  }
  assert.match(read("audits/README.md"), /An agent runs each candidate as a command of its own/);
});
