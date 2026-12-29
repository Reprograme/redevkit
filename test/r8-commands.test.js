// Audit of 2026-12-24, area CMD (CMD-01 to CMD-23): guards for the rules of kit/commands and kit/context.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const flat = (text) => text.replace(/\s+/g, " ");
const cmdRaw = (name) => raw(`commands/redevkit-${name}/SKILL.md`);
const cmd = (name) => flat(cmdRaw(name));
const LOOPS = "commands/redevkit-test/references/loops.md";
const EXECUTION = "commands/redevkit-verify/references/execution.md";

// Text from `start` up to the next `end`, flattened.
const section = (text, start, end) => {
  const i = text.indexOf(start);
  assert.ok(i >= 0, `"${start}" not found`);
  const j = end ? text.indexOf(end, i + start.length) : text.length;
  assert.ok(j > i, `"${end}" not found after "${start}"`);
  return flat(text.slice(i, j));
};
// Cells of the table rows of a text, header and separator left out.
const rows = (text) =>
  text
    .split("\n")
    .filter((l) => l.startsWith("| ") && !/^\| ?-/.test(l))
    .slice(1)
    .map((l) => l.split(/(?<!\\)\|/).slice(1, -1).map((c) => c.trim()));

test("CMD-01: the test procedure does not take unapproved spec text as a requirement, in any scope", () => {
  const map = section(cmdRaw("test"), "### 1. Map scenarios to tests", "### 2.");
  assert.match(map, /`pending`/);
  assert.match(map, /`\{\{SKILL:redevkit-converge\}\}` step 3/);
  assert.match(map, /`SKIPPED \(waiting for approval\)`/);
  assert.match(map, /Generate no test for it, never change an existing test to match it, never count it as `MISSING`/);
  assert.match(map, /never makes the run FAIL, in both scopes/);
  // A failing test is only excused when the pending text it checks can be named.
  assert.match(map, /name the pending text it checks; when you cannot, the failure counts like any other/);
  assert.match(section(cmdRaw("test"), "Verdict: **PASS**", "A scenario that cannot be automated"), /waiting for approval/);
  assert.match(section(cmdRaw("test"), "## Evidence rule", "## Handoff"), /not waiting for approval/);
});

test("CMD-01: with nothing approved there is no PASS to earn: test stops, verify leaves the feature out", () => {
  const pre = section(cmdRaw("test"), "## Preconditions", "## Memory phase 1");
  assert.match(pre, /`- Plan approved: no` and no `\[X\]` task in `tasks\.md` .*? nothing of this feature was approved and built\. Stop without a run/);
  const v = raw("commands/redevkit-verify/references/preconditions.md");
  assert.match(flat(v), /`- Plan approved: no` and no `\[X\]` task/);
  assert.match(flat(v), /With `- Unverified: none`, stop/);
  assert.match(cmd("verify"), /the changes of any feature in scope that wait for approval/);
  // A PASS that skipped a pending scenario does not vouch for it once it is approved.
  assert.match(section(cmdRaw("verify"), "### 1. Whole suite", "### 2."), /`SKIPPED \(waiting for approval\)` is reused only while all of it still waits/);
});

test("CMD-01: the debug does not implement a change nobody approved", () => {
  const pre = section(cmdRaw("debug"), "## Preconditions", "## Memory phase 1");
  assert.match(pre, /only in content that waits for approval .* is not a bug: no assessment, no fix, no `- Debug:` line and no debug round/);
  assert.match(pre, /the command its `pending` field names/);
});

test("CMD-02: flows and runtime audits run on a process this verify started after the build", () => {
  for (const text of [section(cmdRaw("verify"), "### 3. Execute", "### 4."), section(raw(EXECUTION), "### 3. Execute", "### 4.")]) {
    assert.match(text, /only against a process this run started, after the build/);
  }
  const e = section(raw(EXECUTION), "### 3. Execute", "### 4.");
  assert.match(e, /A preview that is already running is stopped and started again/);
  assert.match(e, /never stop it: use the next free port/);
  assert.match(section(cmdRaw("preview"), "#### Port check", "#### Start in the background"), /`\{\{CMD:redevkit-verify\}\}` restarts it instead/);
});

test("CMD-03: a re-audit is recorded in the feature's pqc-audit.md, also when nothing is left to fix", () => {
  const step5 = section(cmdRaw("post-quantum"), "### 5. Build the spec brief", "### 6.");
  assert.match(step5, /Nothing to fix, in a run that is not a re-audit/);
  assert.match(step5, /no `FIX` finding and no approved `FIX_WITH_APPROVAL` one/);
  assert.match(section(cmdRaw("post-quantum"), "- **Re-audit** (step 1)", "- **Finished PQC feature**"), /always, also when nothing is left to fix/);
});

test("CMD-04/CMD-19: a change handed to the plan revises the feature it names, starting with its spec", () => {
  const step1 = section(cmdRaw("plan"), "### 1. Specify", "### 2.");
  assert.match(step1, /An input that names an existing feature folder settles it: continue that feature, never open a second spec for its change/);
  assert.match(step1, /write it into `spec\.md` before step 2/);
  assert.match(step1, /requirements and acceptance scenarios/);
  const big = section(cmdRaw("enhance"), "### 3. Big-change check", "### 4.");
  assert.match(big, /hands the feature folder and the drafted delta to `\{\{CMD:redevkit-plan\}\}`/);
  assert.match(section(cmdRaw("enhance"), "## Handoff"), /Redirected at step 3 → `\{\{CMD:redevkit-plan\}\}` with the feature folder and the drafted delta/);
});

test("CMD-05: only a whole-suite command the runner printed in full is recorded in tech.md", () => {
  const runner = raw("commands/redevkit-test/references/runner.md");
  assert.match(runner, /printed by a run without `--paths`/);
  assert.match(runner, /shows no `<…>` label/);
  // The recording rule belongs to the branch where the runner ran, the only one with a `Running:` line.
  const noRunner = runner.slice(runner.indexOf("## 3. Fallback without Python or runner"));
  assert.doesNotMatch(noRunner, /`Running:`/);
});

test("CMD-06/CMD-14: the verify reuses only a PASS, and its reuse table covers every other run", () => {
  const table = rows(cmdRaw("verify").slice(cmdRaw("verify").indexOf("| Latest whole-suite run |"), cmdRaw("verify").indexOf("**Test procedure.**")));
  assert.equal(table.length, 3);
  const reuse = table.filter((r) => /^Reuse/.test(r[2]));
  assert.equal(reuse.length, 2);
  for (const r of reuse) {
    assert.match(r[0], /^`PASS`/);
    assert.equal(r[1], "yes");
  }
  const last = table.at(-1);
  assert.match(last[0], /^Any other, .*or none$/);
  assert.equal(last[1], "any");
  assert.match(last[2], /^Run the test procedure/);
  assert.match(cmd("verify"), /A `FAIL` is never reused, whatever its class/);
  // No other text of the kit commands still describes a reused FAIL.
  assert.doesNotMatch(flat(raw(LOOPS)), /reused a `FAIL`/);
  assert.match(flat(raw(LOOPS)), /A verify never reuses a `FAIL` test run/);
});

test("CMD-06: a failure the debug could not fix still has a way out", () => {
  const step2 = section(cmdRaw("debug"), "### 2. Assess", "### 3. Fix");
  assert.match(step2, /always run a red suite again/);
  assert.match(step2, /then run the command of the Failing scope again/);
});

test("CMD-07: a recorded process id is the preview only when that process is not younger than the pid file", () => {
  const p = cmdRaw("preview");
  const rule = section(p, "**Is it still the preview?**", "### 2. start");
  assert.match(rule, /started no later than the pid file was written/);
  assert.match(rule, /LastWriteTime/);
  // `$null -le <date>` is True in PowerShell: a start time that cannot be read must not pass.
  assert.match(rule, /\$p\.StartTime -and \$p\.StartTime -le/);
  assert.match(rule, /ps -o lstart= -p <pid>/);
  assert.match(rule, /a process this command did not start/);
  for (const [start, end] of [["#### Port check", "#### Start in the background"], ["### 3. status", "### 4. stop"], ["### 4. stop", "### 5. restart"]]) {
    assert.match(section(p, start, end), /still the preview/, start);
  }
});

test("CMD-08: the preview records its port and command, and the later sub-commands read them", () => {
  const p = cmdRaw("preview");
  assert.match(section(p, "#### Start in the background", "#### Health check"), /write `\.redevkit\/tmp\/preview\.json`/);
  assert.match(section(p, "### 1. Detect", "### 2. start"), /`status`, `stop` and `restart` .* take its port and command from `\.redevkit\/tmp\/preview\.json`/);
  assert.match(section(p, "### 5. restart", "## Gates"), /Read `\.redevkit\/tmp\/preview\.json` first/);
  assert.match(section(p, "## Artifacts", "## Memory phase 3"), /preview\.json/);
});

test("CMD-09: an enhancement that only waits for its approval is not sent to the plan", () => {
  const step2 = section(cmdRaw("enhance"), "### 2. Locate the feature", "### 3.");
  assert.doesNotMatch(step2, /`pending: plan`, or a plan never approved:\*\*/);
  assert.match(step2, /a plan never approved as `\{\{SKILL:redevkit-specify\}\}` › Approval defines it\*\* \(no `pending` field, and it does not read as `pending: enhance`\)/);
});

test("CMD-10: the block limits the adopted recommendation to --auto and non-interactive runs", () => {
  assert.match(flat(raw("context/AGENTS.block.md")), /In `--auto` or non-interactive runs, adopt the recommendation and record it as an assumption, except at gates and for questions a command keeps for the user/);
});

test("CMD-11: a red test an earlier whole-suite run did not list as baseline is a regression", () => {
  const cls = flat(raw("commands/redevkit-test/references/classification.md"));
  assert.match(cls, /latest such run lists it under \*\*Baseline failures\*\*/);
  assert.match(cls, /`global` run .* that executed the suite \(no `environment` failure\)/);
  assert.match(cls, /A red test that run did not list is a regression/);
});

test("CMD-12: --auto never goes past the task range the user gave", () => {
  const c = cmdRaw("create");
  assert.match(section(c, "### 1. Check readiness", "### 2."), /open tasks outside it stop the chain/);
  const handoff = section(c, "## Handoff");
  assert.match(handoff, /`--auto`: no blocked task and no open `\[ \]` task left → continue with `\{\{CMD:redevkit-test\}\}` `--auto`/);
  assert.match(handoff, /a range or phase name that leaves open tasks outside it → the chain stops/);
});

test("CMD-13: status follows the class precedence of the test and knows a debug handback", () => {
  const table = rows(cmdRaw("status").slice(cmdRaw("status").indexOf("| Fact | Next |")));
  const at = (re) => {
    const i = table.findIndex((r) => re.test(r[0]));
    assert.ok(i >= 0, String(re));
    return i;
  };
  const defect = at(/`FAIL` with `test-defect` left/);
  assert.match(table[defect][0], /no `environment` class/);
  const handback = at(/`assessment\.md` .*\*\*Outcome\*\* `test-defect` or `environment`.*\*\*Test report\*\* line names/);
  assert.ok(handback < at(/^Latest verify is `failed`/));
  assert.ok(handback < at(/^Latest test on the current code is `FAIL`$/));
  assert.match(table[handback][1], /`\{\{CMD:redevkit-verify\}\}` .*Scope is `global`, otherwise `\{\{CMD:redevkit-test\}\}`/);
});

test("CMD-15: --no-runtime is allowed for an api project", () => {
  const step4 = section(cmdRaw("verify"), "### 4. Audit", "### 5.");
  assert.match(step4, /`--no-runtime` only for `api`, for a type without a runtime, or when the app did not start/);
});

test("CMD-16: an empty spec test set keeps Scope spec, so a red suite is a FAIL", () => {
  assert.match(section(cmdRaw("test"), "### 3. Run the tests", "### 4."), /An empty set runs the whole suite: the report's Scope stays `spec` .* and every failure counts for this run/);
});

test("CMD-17: a bug closed at a later assessment does not stay open", () => {
  const d = cmd("debug");
  assert.match(d, /change it to `- Bug <slug>: closed \(assessment: <outcome>\)`/);
  assert.match(section(cmdRaw("debug"), "Verdict `invalid`", "- **The test is wrong**"), /no new `- Bug` line/);
});

test("CMD-18: a clarify that changed nothing keeps the approved plan; new --auto needs a description", () => {
  const b = section(cmdRaw("brainstorm"), "## Handoff");
  assert.match(b, /A clarify that changed nothing in a feature whose plan is approved → neither: .*`\{\{CMD:redevkit-status\}\}`/);
  const n = section(cmdRaw("new"), "## Handoff");
  assert.match(n, /`--auto`: .* only when the input gave a description .* Without one, stop after G1 and suggest `\{\{CMD:redevkit-brainstorm\}\}`/);
});

test("CMD-20: the latest deploy report is the one that started last, in deploy and in status", () => {
  assert.match(section(cmdRaw("deploy"), "### Rollback mode", "## Gates"), /greatest \*\*Started\*\* value/);
  const row = rows(cmdRaw("status")).find((r) => r[0] === "Latest deploy");
  assert.match(row[1], /greatest \*\*Started\*\* value/);
  assert.match(row[1], /outcome/);
  assert.doesNotMatch(row[1], /verdict|Newest file/);
});

test("CMD-21: the documented --only syntax is the one the scanner accepts", () => {
  // One value per flag: argparse appends, it does not take a list.
  assert.match(raw("audits/pqc_audit.py"), /"--only",[^\n]*action="append"/);
  const scan = section(cmdRaw("post-quantum"), "### 2. Scan", "### 3.");
  assert.doesNotMatch(scan, /--only <path> \.\.\./);
  assert.match(scan, /\[--only <path>\]\.\.\./);
  assert.match(scan, /repeat `--only` for each path/);
});

test("CMD-22: a legacy import that kept the originals is recorded and not asked again", () => {
  const step5 = section(cmdRaw("new"), "### 5. Legacy memory (G7)", "### 6.");
  assert.match(step5, /already records that source as not imported, or as imported with the originals kept/);
  assert.match(step5, /`- Legacy memory at <path> imported, originals kept \(YYYY-MM-DD\)`/);
  assert.match(step5, /not ratified yet still goes to step 8/);
});

test("CMD-23: a failed pre-flight stops the deploy unless the user gives a reason", () => {
  const step4 = section(cmdRaw("deploy"), "### 4. Confirm (G6)", "### 5.");
  assert.match(step4, /Show the pre-flight results, the plan and the rollback plan/);
  assert.match(step4, /`FAIL` in the build, the type check or the secret check → outcome `aborted`/);
  assert.match(step4, /unless the user states a reason to go on/);
  assert.match(step4, /Any other `FAIL`, and every `SKIPPED` check, is named in the confirmation question/);
  assert.match(section(cmdRaw("deploy"), "## Handoff"), /failed pre-flight/);
});

// Handoffs of the other areas of the same audit, for text of kit/commands.
test("PTE-15: a bug the user closes has its own format", () => {
  assert.match(cmd("debug"), /closed by the user through `\{\{SKILL:redevkit-memanager\}\}`, as `- Bug <slug>: closed \(user YYYY-MM-DD\)`/);
});

test("FAS-02: an enhancement with UI creates the missing DESIGN.md, after the approval", () => {
  const step4 = section(cmdRaw("enhance"), "### 4. Approve the change plan", "### 5. Implement");
  assert.match(step4, /has UI and `DESIGN\.md` is missing, say so and include its creation \(`\{\{SKILL:design-spec\}\}`\) in what is approved/);
  assert.match(step4, /after the approval, write it before step 5/);
  assert.match(section(cmdRaw("enhance"), "## Artifacts", "## Memory phase 3"), /`DESIGN\.md` at the project root/);
});

test("FAS-18: revisiting a skipped assessment stage runs it", () => {
  assert.match(cmd("brainstorm"), /named in `decision\.md` \(when that stage was skipped and has no artifact, run it now with the answers as its input\)/);
});

test("FAS-21: the plan leaves the numbering of features to the specify phase", () => {
  assert.doesNotMatch(cmd("plan"), /3-digit prefix/);
});

test("FAS-22: create does not block a task over an advisory finding the code cannot resolve", () => {
  const step3 = section(cmdRaw("create"), "### 3. Implement phase by phase", "### 4.");
  assert.match(step3, /except a Convergence task for an advisory audit finding when only the finding remains: it ends `\[X\]` with a `MANUAL` note/);
  assert.match(step3, /task-format\.md` › Advisory audit findings/);
});

test("SKA-27: the plan writes the template name where create reads it", () => {
  assert.match(cmd("create"), /When `plan\.md` records an `app-builder` template/);
  for (const text of [section(cmdRaw("plan"), "- New application:", "- Phase 0"), section(raw("commands/redevkit-plan/references/plan-stage.md"), "- **New application:**", "- **Versions:**")]) {
    assert.match(text, /name of the template .*`plan\.md` \(Project Structure\)/);
    assert.match(text, /alternatives considered .*`research\.md`/);
  }
});

test("SKA-09: create puts a scaffolded app in the project root", () => {
  assert.match(section(cmdRaw("create"), "### 2. Scaffolding", "### 3."), /new subfolder and move the app to the project root, as its Application Root section says/);
  assert.match(raw("skills/app-builder/SKILL.md"), /^## Application Root$/m);
});

test("SKO-07: the TLS group list of the lanes keeps the NIST curves, as the knowledge file does", () => {
  const groups = (text) => text.match(/ssl_ecdh_curve ([A-Za-z0-9:]+)/)[1];
  const lanes = groups(raw("commands/redevkit-post-quantum/references/lanes.md"));
  assert.match(lanes, /:secp256r1:secp384r1$/);
  assert.equal(lanes, groups(raw("skills/vulnerability-scanner/references/post-quantum.md")));
});

test("AUT handoff 1 (CMD-05): a copied <…> label is dropped, not run by hand", () => {
  assert.match(raw("audits/test_runner.py"), /it holds a <\.\.\.> label/);
  const runner = flat(raw("commands/redevkit-test/references/runner.md"));
  assert.match(runner, /a `<…>` label copied from a `Running:` line → run without `--cmd`/);
  assert.match(runner, /and remove it from `tech\.md`/);
  assert.ok(runner.indexOf("`<…>` label copied") < runner.indexOf("any other reason → run it as item 3 says"));
});

test("AUT handoff 2 (AUT-05): a suite of another stack that did not run never counts as passed", () => {
  // The line and the key are the ones the runner prints.
  const runner = raw("audits/test_runner.py");
  assert.match(runner, /suite found, but the \{'declared' if declared else 'detected'\} test command does not name it/);
  assert.match(runner, /"suites_not_run"/);
  const step3 = flat(raw("commands/redevkit-test/references/runner.md"));
  assert.match(step3, /`SKIPPED \(<suite> suite found, but the detected test command does not name it: …\)` \(JSON `suites_not_run`\)/);
  assert.match(step3, /\(JSON `paths_not_run`\) says that\s+the command left files out: that `PASS` says nothing about them/);
  assert.match(step3, /Run each suite\s+with its own command \(`--cmd`\)/);
  assert.match(step3, /one that cannot run is an `environment` failure/);
  assert.match(step3, /the run did not print that a suite was left out/);
  assert.match(section(cmdRaw("test"), "Verdict: **PASS**", "A scenario that cannot be automated"), /every suite of the scope ran/);
  assert.match(section(cmdRaw("test"), "## Evidence rule", "## Handoff"), /a suite of the scope did not run/);
});

test("AUT handoff 3 (AUT-07): go test is always run with -v", () => {
  const t = flat(raw("commands/redevkit-test/references/runner.md"));
  assert.doesNotMatch(t, /`go test \.\/\.\.\.`/);
  assert.match(t, /`go test -v \.\/\.\.\.`/);
  assert.match(t, /A `go test` command without `-v` gets it/);
});

test("AUC-14: code-state says what the fingerprint covers as code_state.py does", () => {
  const text = flat(raw("commands/redevkit-test/references/code-state.md"));
  assert.doesNotMatch(text, /or on git being present/);
  assert.match(text, /comparable only when both were computed the same way/);
  assert.match(text, /In a git repository a tracked file always counts, even when `\.gitignore` matches it/);
  // The two labels are the ones the script prints.
  for (const label of ["git ls-files", "directory walk"]) {
    assert.ok(text.includes(label), label);
    assert.ok(raw("audits/code_state.py").includes(label), label);
  }
});

test("AUC-01: a tracked file is never out of scope because .gitignore matches it", () => {
  const audits = section(raw(EXECUTION), "## Audits (step 4)", "## Fix policy");
  const ignored = audits.match(/`\.gitignore` ignores(?: and git does not track)?/g);
  assert.equal(ignored.length, 2);
  for (const m of ignored) assert.match(m, /and git does not track$/);
});
