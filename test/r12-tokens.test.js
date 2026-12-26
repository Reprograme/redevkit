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
  assert.match(forTarget(BRIEFS, "claude"), /the time \(`date`, called after your last command, in the same message\)/);
  assert.match(forTarget(PATTERNS, "claude"), /Any "continue" above, 4 minutes or more after the subagent's report: a new subagent with a complete brief/);
  // Not measured on Codex, whose cache lasts longer: no clock there.
  for (const f of [ORCHESTRATE, BRIEFS, PATTERNS]) assert.doesNotMatch(forTarget(f, "codex"), /`date`|4 minutes|cache is warm/, f);
});

test("M4: a brief cites the section to read instead of copying it, and the whole file stays within reach", () => {
  const briefs = read(BRIEFS);
  assert.match(briefs, /Read: <file › section heading \(lines n-m\) of each spec, plan, contract, data model or DESIGN\.md part the task needs/);
  assert.match(briefs, /The heading decides; the lines are a shortcut/);
  assert.match(briefs, /When a section does not answer, read the whole file and say what you had to look for/);
  assert.match(briefs, /Context already known: <what no file says/);
  // Whoever looks for what is missing cannot be told where to look.
  assert.match(briefs, /Cite the whole file, with no section, for an independent review, a security audit, the coverage mapping of `\{\{CMD:redevkit-test\}\}` and the planner/);
  // The coordinator still needs the evidence: less log, never no result.
  assert.match(briefs, /commands run with results \(the summary line and the failing assertions, never a whole log/);
  assert.match(read(ORCHESTRATE), /the sections to read \(cited, not copied\)/);
  assert.match(briefs, /The brief of an independent review gives neither your conclusion nor what already ran green/);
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

const EXECUTION = "commands/redevkit-verify/references/execution.md";
const FORMAT = "phases/redevkit-tasks/references/task-format.md";
const PAGE_AUDITS = ["seo_checker.py", "accessibility_checker.py", "ux_audit.py", "geo_checker.py"];

test("R1: a feature with web pages runs the page audits in Polish, one script at a time", () => {
  const tasks = read("phases/redevkit-tasks/SKILL.md");
  assert.match(tasks, /When the feature writes web pages \(`web`, `fullstack` or a web `game`\), Polish has one page audits task/);
  for (const audit of PAGE_AUDITS) {
    assert.ok(tasks.includes(audit), `tasks phase: ${audit}`);
    for (const lang of ["en", "pt-BR"]) {
      const polish = raw(`templates/${lang}/tasks.md`).split(/^## (?:Phase|Fase) N: /m)[1].split("\n---")[0];
      assert.ok(polish.includes(audit), `${lang}: ${audit}`);
      assert.doesNotMatch(polish, /checklist\.py|verify_all\.py/, lang);
    }
  }
  assert.match(read("skills/lint-and-validate/SKILL.md"), /or the page audits task of the Polish phase/);
  assert.match(read(ORCHESTRATE), /the exceptions are a Convergence task for an advisory audit finding and the page audits task/i);
});

test("R1: a note settles an advisory finding only, and never by changing the spec or the design", () => {
  const format = read(FORMAT);
  assert.match(format, /the fix would change the spec, a contract or `DESIGN\.md`, which an audit never decides/);
  assert.match(format, /The note settles an advisory finding only: one that makes its audit fail is still a gap for the verify/);
  const execution = read(EXECUTION);
  assert.match(execution, /already has its `MANUAL` note under a done page audits task of a feature in scope, with a reason that still holds, was judged: no task and no citation/);
  assert.match(execution, /A note never settles a finding that counts/);
  assert.match(execution, /every advisory one that no such note settled/);
});

test("R1: every file that marks or reads a task knows the page audits task", () => {
  assert.match(read("commands/redevkit-create/SKILL.md"), /› Advisory audit findings\), and so does the page audits task of the Polish phase/);
  assert.match(read("phases/redevkit-implement/SKILL.md"), /and so does the page audits task/);
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /an enhancement that creates a page ends its own phase with it/);
  for (const f of [FORMAT, "personas/project-planner.md"]) assert.match(read(f), /the page audits task names four, each run on its own/, f);
});

test("R1: noindex needs the spec or the user, and is never sold as protection", () => {
  const stage = read("commands/redevkit-plan/references/plan-stage.md");
  assert.match(stage, /`not listed` needs the spec or an explicit answer: in `--auto`, or with no answer, it is `public`/);
  assert.match(stage, /It never protects data/);
  assert.match(stage, /never add it to silence an audit/);
  // Recorded and then read: by the parallel writers and by the tasks phase.
  assert.match(stage, /the same block of decisions: Project Type, Search visibility,/);
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /Search visibility \(`not listed` needs a task that puts `noindex` on the pages\)/);
  assert.match(raw("templates/en/plan.md"), /^\*\*Search visibility\*\*: /m);
  assert.match(raw("templates/pt-BR/plan.md"), /^\*\*Visibilidade na busca\*\*: /m);
});

test("R2: the test name carries the scenario ID, and an ID is a claim that someone still checks", () => {
  const patterns = read("skills/testing-patterns/SKILL.md");
  assert.match(patterns, /`US1\.2` is acceptance scenario 2 of user story 1/);
  // A function name of Python, Go or Java cannot hold a dot.
  assert.match(patterns, /`us1_2` where a name takes no dot/);
  assert.match(patterns, /Edge cases and bug regressions have no ID in the spec: name the behavior/);
  assert.equal(read(BRIEFS).match(/scenario ID in each test name/g)?.length, 2, "both test-writing templates ask for it");
  const command = read("commands/redevkit-test/SKILL.md");
  assert.match(command, /search the test files of this feature \(the paths in `tasks\.md`\) for the scenario IDs/);
  // `\b` and `grep -w` find no `us1_1` in `test_us1_1_add`: the underscore is a word character.
  assert.match(command, /ignoring case; an ID ends where no digit follows, so `US1\.1` is not `US1\.10`/);
  assert.match(read("commands/redevkit-enhance/SKILL.md"), /The scenarios of an existing story continue its numbering/);
  assert.match(command, /The IDs repeat in every feature: never search the whole suite/);
  assert.match(command, /An ID is a claim, not a proof/);
  assert.match(command, /A scenario without an ID in any test is mapped by reading the tests, never counted as `missing` for that/);
  for (const p of ["qa-automation-engineer", "test-engineer"]) assert.match(read(`personas/${p}.md`), /scenario ID/, p);
});

test("R2: a test that measures time does not share the CPU with the others", () => {
  const tasks = read("phases/redevkit-tasks/SKILL.md");
  assert.match(tasks, /A test that fails above a time limit also gets a file of its own, run without other tests beside it/);
  assert.match(tasks, /A file of its own is not enough: runners execute files in parallel/);
  // Two commands joined by `&&` would break `test_runner.py --paths`. The Vitest form was run for real.
  assert.match(tasks, /so that the test command stays one command that still runs everything/);
});
