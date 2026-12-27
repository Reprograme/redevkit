// Guards for the 2.2.0 change: fewer subagents reading the same files before their first edit, and
// the rules that reading protected (gates, red runs, independent reviews) still in place.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const read = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\s+/g, " ");
const ORCHESTRATE = read("phases/redevkit-orchestrate/SKILL.md");
const BRIEFS = read("phases/redevkit-orchestrate/references/briefs.md");
const TASKS = read("phases/redevkit-tasks/SKILL.md");

test("the brief carries the project rules word for word, and a persona that got them does not open the files", () => {
  assert.match(BRIEFS, /Project rules: <word for word: the rules of the constitution, the invariants and code conventions of system\.md and the technical constraints of tech\.md these tasks could break; the commands and the OS;/);
  assert.match(ORCHESTRATE, /copies, word for word, each rule of the constitution, each invariant and code convention of `system\.md` and each technical constraint of `tech\.md` that the tasks of the brief could break/);
  assert.match(ORCHESTRATE, /Copy a rule when in doubt/);
  for (const f of ["phases/redevkit-implement/SKILL.md", "commands/redevkit-create/SKILL.md"]) assert.match(read(f), /the project rules that bind it/, f);
  // The shared block reaches subagents through CLAUDE.md: it sent every one of them to the constitution.
  assert.match(read("context/AGENTS.block.md"), /\(a subagent running a kit persona follows that persona and its brief instead\)/);
});

test("every persona that writes knows the field, and still reads the files when a brief lacks it", () => {
  // Discovery and planning read the memory as their work; the security reviews are independent.
  const own = new Set(["explorer-agent", "orchestrator", "product-owner", "project-planner", "security-auditor", "penetration-tester"]);
  const personas = fs.readdirSync(path.join(KIT_ROOT, "personas")).map((f) => f.replace(/\.md$/, ""));
  assert.equal(personas.length, 19);
  for (const p of personas) {
    const text = read(`personas/${p}.md`);
    if (own.has(p)) {
      assert.doesNotMatch(text, /do not open `constitution\.md`/, p);
      continue;
    }
    assert.match(text, /When your brief has a `Project rules` field, it carries what binds this task, with the commands and the OS: do not open `constitution\.md` or `system\.md`/, p);
    assert.match(text, /Without that field, read them, and take the stack and/, p);
    assert.match(text, /stop and report the conflict \(gate G3\)/, p);
  }
  assert.match(ORCHESTRATE, /The brief of an independent review has no such field: the reviewer reads the files itself/);
});

test("the tests of up to two next stories go in one brief, and each story keeps its own red run", () => {
  assert.match(ORCHESTRATE, /The test tasks of the story after it go in the same brief when they belong to the same persona, the brief stays within six tasks and all of the above holds for them too; never further than two stories ahead/);
  assert.match(ORCHESTRATE, /each story has its own red run, just before its own implementation/);
  assert.match(ORCHESTRATE, /When a story changed a contract or a text that the waiting tests use, have their persona correct those tests first/);
  assert.match(ORCHESTRATE, /one story is implemented at a time, in priority order/);
});

test("the test tasks of a story have one owner; test infrastructure and cross-story flows have the other", () => {
  assert.match(TASKS, /All the test tasks of a user story go to one persona, `@test-engineer`, browser tests included/);
  assert.match(TASKS, /`@qa-automation-engineer` gets the test infrastructure \(runner configuration, browser helpers, CI\), the flows that cross stories and the quickstart task/);
  assert.match(read("phases/redevkit-route/SKILL.md"), /`test-engineer`, browser tests of a user story included \(`qa-automation-engineer`: runner configuration/);
});

test("a test brief names one model file, and a later brief leaves out the references already applied", () => {
  assert.match(BRIEFS, /<one existing test file: the model; the others need no reading>/);
  assert.match(BRIEFS, /Helpers and conventions: <helper path>, <one existing test file as the model>/);
  assert.match(ORCHESTRATE, /a later brief names only the ones its own tasks need .*? and says which were left out/);
  // Citing sections of the spec instead of copying them was measured in r30 and taken back.
  assert.match(BRIEFS, /Context already known: <decisions from plan\.md/);
});
