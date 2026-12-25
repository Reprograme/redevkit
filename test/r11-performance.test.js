// Guards for the 2.0.0 speed changes: what got faster must keep the rules it could have broken.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const read = (rel) => raw(rel).replace(/\s+/g, " ");
const ORCHESTRATE = read("phases/redevkit-orchestrate/SKILL.md");
const BRIEFS = read("phases/redevkit-orchestrate/references/briefs.md");
const STAGE = read("commands/redevkit-plan/references/plan-stage.md");

test("S1: a group of tasks shares one brief, but never its evidence, nor tests with implementation", () => {
  assert.match(ORCHESTRATE, /Consecutive open tasks of the same persona in the same phase go in one brief, up to six, in order/);
  assert.match(ORCHESTRATE, /In every phase, not only a user story, the tests and the implementation are separate groups, with the red run between them/);
  assert.match(ORCHESTRATE, /Every task of a group keeps its own ID, VERIFY, evidence and mark/);
  assert.match(BRIEFS, /VERIFY result of each task/);
  // The r21 defect: a brief without the routed references. A continued subagent is no exception.
  assert.match(ORCHESTRATE, /The follow-up message still carries what changes: .*? and the reference paths of its part/);
  assert.match(ORCHESTRATE, /Start a new one for an independent check/);
  // Measured on Claude Code (r25 and earlier): concurrent SendMessage calls never overlapped.
  assert.match(ORCHESTRATE, /Work that runs in parallel .*? always uses new delegations, all in one message/);
});

test("S2: only the next story's tests go ahead, and their red is still seen before the implementation", () => {
  assert.match(ORCHESTRATE, /Only tests go ahead: one story is implemented at a time, in priority order/);
  assert.match(ORCHESTRATE, /when the current story is green, run the new tests yourself on the integrated tree and see them fail for the expected reason\. Only then are their tasks `\[X\]` and does the implementation of that story start/);
  assert.match(read("phases/redevkit-implement/SKILL.md"), /Tests written ahead are confirmed here too, once the previous story is green, or its remaining tasks are blocked or skipped/);
  assert.match(BRIEFS, /Tests of the next story \(written ahead\).*?run no test, server or browser/);
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /Give each story its own test files \(one file per story and kind of test\)/);
});

test("S2: tests written ahead respect the range, the current story and the light verification", () => {
  assert.match(ORCHESTRATE, /they are in the scope the caller asked for \(a task range ends there\)/);
  assert.match(ORCHESTRATE, /disjoint from every running task and from the test files and helpers of the current story/);
  assert.match(ORCHESTRATE, /where all tests compile together \(Java, C#, Go, Rust\)/);
  assert.match(ORCHESTRATE, /A current story that ends with blocked tasks counts as finished here/);
  assert.match(ORCHESTRATE, /launch the tests beside the longest one, so that a short group does not wait for them/);
  assert.match(BRIEFS, /never create or stub it/);
  for (const f of ["phases/redevkit-implement/SKILL.md", "commands/redevkit-create/SKILL.md"]) {
    assert.match(read(f), /Tests written ahead for a story whose implementation did not start are left out/, f);
  }
  assert.match(read("commands/redevkit-create/SKILL.md"), /cite the implement phase's run only when no file changed after it/);
  assert.match(read("personas/test-engineer.md"), /written ahead are the exception: check that they parse, run none/);
});

test("S3: one run may answer for several checks, only on an unchanged tree and never a failure", () => {
  assert.match(ORCHESTRATE, /One run of yours answers for everything it covers while no file changes after it/);
  assert.match(ORCHESTRATE, /Any later edit, by anyone, ends its validity, and a failure is never carried over/);
  assert.match(ORCHESTRATE, /Do not trust the implementer's claim alone/);
});

test("S3: the short limits are for the red run only, on the command line, and a mute timeout is no red", () => {
  assert.match(ORCHESTRATE, /short limits on the command line, never in the configuration file/);
  assert.match(ORCHESTRATE, /valid red only when each failure names the missing behavior this story adds .*?, on a page that loaded/);
  assert.match(ORCHESTRATE, /a failure on navigation or on something an earlier story built is run again alone with the normal limits/);
  assert.match(ORCHESTRATE, /A run that must pass always uses the project's own limits/);
});

test("S3: Polish leaves the whole suite to the verify command, which still runs it", () => {
  for (const lang of ["en", "pt-BR"]) {
    const polish = raw(`templates/${lang}/tasks.md`).split(/^## (?:Phase|Fase) N: /m)[1].split("\n---")[0];
    assert.doesNotMatch(polish, /full test suite|suíte completa/, lang);
    assert.match(polish, /lint/, lang);
    assert.match(polish, /quickstart\.md/, lang);
    // r26: the quickstart task ran the whole browser suite again, with a measurement of 90 s inside.
    assert.match(polish, /test commands left out|sem repetir os de teste/, lang);
  }
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /it never repeats the test commands, which `\{\{CMD:redevkit-test\}\}` and the verify run/);
  assert.match(ORCHESTRATE, /check its output in the report, the test command runs it again/);
  assert.match(read("commands/redevkit-verify/SKILL.md"), /whole suite/);
  assert.match(read("commands/redevkit-test/SKILL.md"), /Scope `global`: the whole suite, end-to-end tests included/);
});

test("S5: the plan decides once, writes in parallel, and one writer integrates", () => {
  assert.match(STAGE, /Decide first, once\..*?a violation stops at G3 there/);
  assert.match(STAGE, /Both briefs carry the same block of decisions/);
  assert.match(STAGE, /A writer never changes a decision: it returns the conflict/);
  assert.match(STAGE, /runs the second Constitution Check \(§ 6\) and is the only one that edits them from then on/);
  assert.match(STAGE, /the files, the draft of `tasks\.md` included, agree on that block, completes the draft from them/);
  assert.match(STAGE, /or when no delegation is available/);
  assert.match(STAGE, /the routing of step 2 with its reference paths/);
  assert.match(read("commands/redevkit-plan/SKILL.md"), /Item 3 and the no-UI status are written in `plan\.md` only after those files are back/);
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /is completed from `plan\.md` before step 10/);
  assert.match(read("personas/project-planner.md"), /When your brief names some of these files, write only those/);
});

test("the speed rules name no model, vendor or effort level", () => {
  for (const text of [ORCHESTRATE, BRIEFS, STAGE]) assert.doesNotMatch(text, /\b(opus|sonnet|haiku|gpt-|xhigh)\b/i);
});
