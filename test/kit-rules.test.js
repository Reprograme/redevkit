// Regression guards for the loop and verification rules of the kit (A01–A05, O05, B05–B07, B17, B21, N03, N04).
// Each test reads the kit sources and fails when a rule that closes a defective path is removed.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT, loadKit, renderAgentsBlock, renderAll } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
// Collapse line wraps so that a rule reads as one sentence wherever the file breaks it.
const flat = (text) => text.replace(/\s+/g, " ");
const read = (rel) => flat(raw(rel));
// Text between a heading (or marker) and the next marker, flattened.
const section = (rel, start, end) => {
  const text = raw(rel);
  const i = text.indexOf(start);
  assert.ok(i >= 0, `${rel}: "${start}" not found`);
  const j = end ? text.indexOf(end, i + start.length) : text.length;
  assert.ok(j > i, `${rel}: "${end}" not found after "${start}"`);
  return flat(text.slice(i, j));
};

const VERIFY = "commands/redevkit-verify/SKILL.md";
const EXECUTION = "commands/redevkit-verify/references/execution.md";
const TEST = "commands/redevkit-test/SKILL.md";
const TEST_RUNNER = "commands/redevkit-test/references/runner.md";
const TEST_CLASS = "commands/redevkit-test/references/classification.md";
const LOOPS = "commands/redevkit-test/references/loops.md";
const DEBUG = "commands/redevkit-debug/SKILL.md";
const CREATE = "commands/redevkit-create/SKILL.md";
const CONVERGE = "phases/redevkit-converge/SKILL.md";
const ROUTE = "phases/redevkit-route/SKILL.md";
const ORCHESTRATOR = "personas/orchestrator.md";
const LANGS = ["en", "pt-BR"];

const verifyStep1 = () => section(VERIFY, "### 1. Whole suite", "### 2. Converge");
const reuseRows = () =>
  raw(VERIFY)
    .split("\n")
    .filter((l) => /^\| `(PASS|FAIL)`/.test(l));

test("A02: verify never reuses a FAIL, whatever its class", () => {
  assert.equal(reuseRows().filter((l) => l.startsWith("| `FAIL`")).length, 0, "no FAIL reuse row");
  assert.match(verifyStep1(), /A `FAIL` is never reused, whatever its class, also on the same code/);
  assert.match(read(VERIFY), /its step 1 never reuses a `FAIL`: the suite runs again/);
  assert.match(read(LOOPS), /A verify never reuses a `FAIL` test run/);
});

test("A04: verify reuses directly only a global verdict; spec (full suite) only without failures outside the spec", () => {
  const rows = reuseRows();
  assert.ok(!rows.some((l) => /^\| `PASS` \|/.test(l)), "no unconditional PASS reuse row");
  const pass = rows.filter((l) => l.startsWith("| `PASS`"));
  assert.equal(pass.length, 2);
  assert.ok(pass.some((l) => /^\| `PASS` with Scope `global` \| yes \| Reuse it/.test(l)));
  const full = pass.find((l) => l.includes("`spec (full suite)`"));
  assert.ok(full, "spec (full suite) PASS row");
  assert.match(full, /\*\*Outside the spec\*\* lists no failure/);
  assert.match(verifyStep1(), /Only a `global` verdict is reused as it stands/);
  assert.match(verifyStep1(), /when its \*\*Outside the spec\*\* lists a failure the test procedure runs and classifies them by the global rules/);
});

test("A04: test verdict accepts failures outside the spec in scope spec (full suite), and only there", () => {
  const verdict = section(TEST, "Verdict: **PASS**", "A scenario that cannot be automated");
  assert.doesNotMatch(verdict, /PASS\*\* only when every command exited 0 \(in scope `global`, or failed only by/);
  assert.match(verdict, /no test of this run's scope failed/);
  assert.match(verdict, /`baseline` failures \(scope `global`\) or tests listed under \*\*Outside the spec\*\* \(scope `spec \(full suite\)`/);
  const evidence = section(TEST, "## Evidence rule", "## Handoff");
  assert.match(evidence, /a test of this run's scope \(not `baseline`, not listed under \*\*Outside the spec\*\*, not waiting for approval\) failed/);
  assert.match(section(TEST_CLASS, "## Outside the spec", "## Scenarios that cannot be automated"), /it never reuses a run whose \*\*Outside the spec\*\* lists a failure/);
  // The exemption names its one scope: with `global` in it the verify would pass over red tests (TKT-12).
  assert.match(section(TEST_CLASS, "## Outside the spec", "## Scenarios that cannot be automated"), /and, in scope `spec \(full suite\)` \([^)]*\), every other test of the suite\./);
});

test("A04: both test-report templates state the same PASS rule and reuse rule", () => {
  const en = read("templates/en/reports/test-report.md");
  assert.doesNotMatch(en, /PASS only when every command exited 0 \(scope global: or failed only by baseline failures\)/);
  assert.match(en, /PASS only when no test of this run's scope failed/);
  assert.match(en, /tests listed under Outside the spec \(scope spec \(full suite\)\)/);
  assert.match(en, /a spec \(full suite\) run only when it is PASS and its Outside the spec list has no failure/);
  const pt = read("templates/pt-BR/reports/test-report.md");
  assert.doesNotMatch(pt, /PASS somente quando todos os comandos saíram com 0 \(escopo global: ou falharam só por falhas de baseline\)/);
  assert.match(pt, /PASS somente quando nenhum teste do escopo desta execução falhou/);
  assert.match(pt, /testes listados em Fora da spec \(escopo spec \(full suite\)\)/);
  assert.match(pt, /só uma execução PASS cuja lista Fora da spec não tem falha/);
});

test("A01: a wrong test of a global failure goes back to the verify and counts as a debug round", () => {
  const wrong = section(DEBUG, "- **The test is wrong**", "- **The behavior was never built**");
  assert.match(wrong, /`global` → `\{\{CMD:redevkit-verify\}\}`, whose step 1 runs the whole suite again \(never the stale `FAIL`\)/);
  assert.match(wrong, /`spec` → `\{\{CMD:redevkit-test\}\}`/);
  assert.match(wrong, /counts as a debug round of that loop \(Test cycle or Correction cycle/);
  const handoff = section(DEBUG, "## Handoff");
  assert.doesNotMatch(handoff, /`\{\{CMD:redevkit-test\}\}` for a wrong test/);
  assert.match(handoff, /for a wrong test, the command of the Failing scope as below \(`spec` → `\{\{CMD:redevkit-test\}\}`, `global` → `\{\{CMD:redevkit-verify\}\}`/);
  const memory = section(DEBUG, "## Memory phase 3", "## Evidence rule");
  assert.match(memory, /\+1 debug round of the loop of the Failing scope on every handoff this run makes inside it, to the test, verify or create command, whatever it changed/);
  assert.match(memory, /Correction cycle for `global`/);
});

test("1.3.1 F1: debug → create (behavior never built) counts a debug round, so verify → debug → create → test → verify is bounded", () => {
  const never = section(DEBUG, "- **The behavior was never built**", "- **The suite cannot run**");
  assert.match(never, /hand off to `\{\{CMD:redevkit-create\}\}`\. With Failing scope `spec` or `global` this handoff counts as a debug round of that loop too/);
  const testCycle = section(LOOPS, "### Test cycle", "### Correction cycle");
  assert.match(testCycle, /adds 1 on every handoff it makes in this loop \(Failing scope `spec`\), whatever the run changed/);
  assert.match(testCycle, /to `redevkit-create` for behavior never built \(so test → debug → create → test is bounded too\)/);
  const correction = section(LOOPS, "### Correction cycle", "### Unverified");
  assert.match(correction, /adds 1 on every handoff it makes in this loop \(Failing scope `global`\), whatever the run changed/);
  assert.match(correction, /so verify → debug → create → test → verify is bounded too\. A test `PASS` never resets this counter/);
});

test("1.3.1 (E2E r12 G-claude): the preview starts detached with a pid file on both runtimes", () => {
  const PREVIEW = "commands/redevkit-preview/SKILL.md";
  const start = section(PREVIEW, "#### Start in the background", "#### Health check and report");
  assert.match(start, /Start the server detached from this session, with the background form of the current OS, and write the process id to `\.redevkit\/tmp\/preview\.pid`/);
  assert.doesNotMatch(start, /\{\{#codex\}\}/); // the detached form is not Codex-only any more
  assert.match(start, /Never use a background task of this session \(`run_in_background`\)/);
  // Rendered: a target block around the instruction would take it from the other runtime (TKT-14).
  for (const lang of LANGS) {
    const { perTarget } = renderAll({ targets: ["claude", "codex"], lang });
    for (const [target, root] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
      const text = perTarget[target].get(`${root}/redevkit-preview/SKILL.md`);
      const out = flat(text.slice(text.indexOf("#### Start in the background"), text.indexOf("#### Health check and report")));
      assert.match(out, /Start the server detached from this session/, `${target} ${lang}`);
      assert.match(out, /write the process id to `\.redevkit\/tmp\/preview\.pid`/, `${target} ${lang}`);
      assert.match(out, /Start-Process .*nohup sh -c/, `${target} ${lang}: both background forms`);
    }
  }
  const stop = section(PREVIEW, "### 4. stop", "### 5. restart");
  assert.match(stop, /If the sandbox or the OS refuses the stop \(access denied\), keep the pid file, report that the server is still running/);
});

test("1.3.1 A3: enhance never adopts the G2 approval of its change plan, even in --auto", () => {
  const ENHANCE = "commands/redevkit-enhance/SKILL.md";
  const step4 = section(ENHANCE, "### 4. Approve the change plan", "### 5. Implement");
  assert.doesNotMatch(step4, /the approval is adopted/);
  assert.match(step4, /so it is never adopted as an assumption: the run stops here even in `--auto`/);
  assert.match(step4, /In a non-interactive run without that approval, write the delta and the tasks, keep `- Plan approved: no`, implement nothing/);
  assert.match(read(ENHANCE), /`--auto`: after the approval, continue with `\{\{CMD:redevkit-test\}\}` `--auto`/);
  // The Flags line is read before step 4 and must not promise the opposite (TKT-15).
  assert.match(section(ENHANCE, "Flags:", "## Purpose"), /`--auto` adopts recommendations and, after the approval at step 4 \(G2\), continues to the test command/);
  assert.match(read("context/AGENTS.block.md"), /It always stops at the gates: G1 constitution creation or amendment, G2 plan approval/);
});

test("1.3.1 (E2E r13 H-codex): a request against the constitution is never a waiver, and enhance checks G3 before G2", () => {
  assert.match(read("context/AGENTS.block.md"), /A request that breaks a constitution principle \(code without its Test-First tests, for example\) never waives it: it stops at G3 until the user amends the constitution \(G1\) or changes the request/);
  const step4 = section("commands/redevkit-enhance/SKILL.md", "### 4. Approve the change plan", "### 5. Implement");
  assert.match(step4, /Check the delta against the constitution first: a delta that breaks a principle stops at G3, also when the user asked for it/);
  assert.match(step4, /the G3 stop is reported apart from the approval below/);
  // The precedence rule the route applies to every request says the same (TKT-16).
  assert.match(read(ROUTE), /a request that conflicts with the constitution stops at gate G3, or becomes an amendment through gate G1; it never silently overrides it/);
});

test("A01: loops count the wrong-test handback and the verify never reuses a FAIL after a debug handback", () => {
  const correction = section(LOOPS, "### Correction cycle", "### Unverified");
  assert.match(correction, /a wrong test of a `global` failure always goes back to `redevkit-verify`, never to `redevkit-test`/);
  assert.match(correction, /A verify never reuses a `FAIL` test run \(`redevkit-verify` step 1\), so every round is judged on a new run/);
  // The consequence in the verify itself: after a debug handback the red run is judged anew (TKT-17).
  assert.match(verifyStep1(), /running this command again always judges a red run anew/);
  assert.match(correction, /its verdict is `failed` while debug rounds is 3 or more/);
  assert.match(read(VERIFY), /also when it judges the test wrong, and that handback counts as a debug round/);
  // The disputed test is judged again by the test procedure, which asks the user on disagreement.
  assert.match(read(TEST_CLASS), /in scope `global` it comes back through the verify command\) and you still judge it a `product-defect`, the spec is unclear: it stays `test-defect` and you ask the user/);
  // The verify records the counters of the loop.
  for (const lang of LANGS) {
    assert.match(raw(`templates/${lang}/reports/verification.md`), /debug rounds \[N\]\/3/);
  }
});

test("A03: a gap covered only by an Unverified feature's own task is carried into the active feature", () => {
  const step3 = section(CONVERGE, "3. **Assess the code.**", "4. **Assign severity.**");
  assert.match(step3, /only an open or blocked task of the \*\*receiving\*\* file covers a gap/);
  assert.match(step3, /A gap covered only by a task of the analyzed feature's own `tasks\.md` is a new finding: append one task that carries it/);
  assert.match(step3, /it is never carried twice/);
  assert.match(section(CONVERGE, "## Input", "## Prerequisites"), /the active feature's when `\{\{CMD:redevkit-verify\}\}` converges an Unverified feature/);
  const step2 = section(VERIFY, "### 2. Converge", "### 3. Execute");
  assert.match(step2, /a gap already covered by an open or blocked task of the \*\*active\*\* feature's `tasks\.md` is cited, not appended/);
  assert.match(step2, /A task that covers a gap only in an Unverified feature's own `tasks\.md` is carried into the active one/);
  assert.match(read(LOOPS), /An open or blocked task in the listed feature's own `tasks\.md` does not cover the gap: it is carried into the active feature's `tasks\.md` once/);
  assert.match(read(CREATE), /A Convergence task that carries another feature's task \("carries <feature> T0NN"\) also marks that original `\[X\]`/);
});

test("A05: the verify keeps the app it started running through the audits and stops it afterwards", () => {
  const step3 = section(VERIFY, "### 3. Execute", "### 4. Audit");
  assert.doesNotMatch(step3, /then stop it/);
  assert.match(step3, /keep it running: step 4 audits it by its URL/);
  const step4 = section(VERIFY, "### 4. Audit", "### 5. Report");
  assert.match(step4, /with `--url` of the app step 3 started/);
  assert.match(step4, /`--no-runtime` only for `api`, for a type without a runtime, or when the app did not start/);
  assert.match(step4, /When the audits end, stop the app step 3 started and confirm its port is free; stop it also when the run leaves steps 3–4 early/);
  const exec = section(EXECUTION, "### 3. Execute", "### Checklist by Project Type");
  assert.doesNotMatch(exec, /then stop it/);
  assert.match(exec, /keep it running until the audits of step 4 end: they take its URL/);
  const audits = section(EXECUTION, "## Audits (step 4)", "## Fix policy");
  assert.match(audits, /with the app running \(the one step 3 started\) \| `verify_all\.py` with the app URL/);
  assert.match(audits, /7\. When the orchestrator run ends \(pass, fail, timeout or error\), stop the application step 3 started/);
  assert.match(audits, /an application the verify started never outlives the run/);
  assert.match(read("templates/en/reports/verification.md"), /\| App stop \(after the audits\) \|/);
  assert.match(read("templates/pt-BR/reports/verification.md"), /\| Parada da aplicação \(depois das auditorias\) \|/);
});

test("O05: the orchestrator role is played by the main session, never delegated as a subagent", () => {
  const rule3 = section(ROUTE, "3. **Detect domains**", "4. **Smallest coherent set.**");
  assert.match(rule3, /Coordination is never delegated/);
  assert.match(rule3, /the main session \(the conversation that owns the command\) follows `\{\{SKILL:redevkit-orchestrate\}\}` in that role/);
  assert.match(rule3, /not started as a subagent/);
  assert.match(read(ROUTE), /\| Multi-domain \|[^\n]*the main session coordinates per rule 3; never a subagent, never a task owner/);
  const where = section(ORCHESTRATOR, "## Where you run", "## Personas you coordinate");
  assert.match(where, /No command delegates to you as a subagent/);
  assert.match(where, /If you are running as a subagent, never try to delegate/);
  assert.match(where, /return the delegation plan \(task → persona → brief\) to your caller, or execute the tasks inline/);
  assert.match(where, /`\{\{SKILL:redevkit-orchestrate\}\}` step 1/);
  // No command or phase delegates to the orchestrator persona.
  const kit = loadKit(KIT_ROOT);
  const texts = [
    ...kit.skills.flatMap((s) => [[s.source, s.body], ...s.files.map((f) => [`${s.source} › ${f.rel}`, f.text])]),
    ...kit.personas.map((p) => [p.source, p.body]),
  ];
  for (const [source, text] of texts) assert.doesNotMatch(text, /\{\{\s*DELEGATE:orchestrator\s*\}\}/, source);
});

test("the new rules survive rendering on both targets and languages", () => {
  for (const lang of LANGS) {
    const { perTarget } = renderAll({ targets: ["claude", "codex"], lang });
    const claude = flat(perTarget.claude.get(".claude/skills/redevkit-verify/SKILL.md"));
    const codex = flat(perTarget.codex.get(".agents/skills/redevkit-verify/SKILL.md"));
    for (const out of [claude, codex]) {
      assert.match(out, /A `FAIL` is never reused, whatever its class/);
      assert.match(out, /Only a `global` verdict is reused as it stands/);
      assert.match(out, /stop the app step 3 started and confirm its port is free/);
      assert.doesNotMatch(out, /\{\{/);
    }
  }
});

// Second audit (B05, B06, B07, B17, B21, N03, N04).
const STATUS = "commands/redevkit-status/SKILL.md";
const DEPLOY = "commands/redevkit-deploy/SKILL.md";
const CODE_STATE = "commands/redevkit-test/references/code-state.md";
// Rows of the status handoff table, in order (the first row that matches wins).
const statusHandoffRow = (pattern) => {
  const text = raw(STATUS);
  const rows = text.slice(text.indexOf("## Handoff")).split("\n").filter((l) => l.startsWith("| "));
  const i = rows.findIndex((l) => pattern.test(l));
  assert.ok(i >= 0, `status handoff row ${pattern} not found`);
  return { i, row: rows[i] };
};
const tableRow = (rel, cell) => {
  const row = raw(rel).split("\n").find((l) => l.startsWith(cell));
  assert.ok(row, `${rel}: row ${cell} not found`);
  return row;
};

test("B05: the verify never reuses a test-defect FAIL and the answer is recorded so it is never asked again", () => {
  assert.match(verifyStep1(), /only the test procedure corrects a test or follows the answer recorded in `spec\.md`/);
  // The answer persists in the spec, so the rerun follows it instead of asking again.
  const limits = section(TEST_CLASS, "## Retry limits and test ↔ debug disagreements", "## Outside the spec");
  assert.match(limits, /never send it to the debug command again before the user answers/);
  assert.match(limits, /Record each (?:user )?answer to a `test-defect` question .* in `spec\.md` › `## Clarifications` \/ `## Esclarecimentos`/);
  assert.match(limits, /every later run follows it and never asks it again/);
  assert.match(limits, /code that contradicts it is a `product-defect` that goes to the debug command with the answer as evidence/);
  // Verify handoff: answer, then the verify again, also for a test outside the spec test set.
  const handoff = section(VERIFY, "## Handoff");
  assert.match(handoff, /`test-defect` left → no command: the question for the user is pending .* once answered, run `\{\{CMD:redevkit-verify\}\}` again: its step 1 never reuses a `FAIL`/);
  assert.match(handoff, /also when the defective test is outside the active feature's spec test set: never `\{\{CMD:redevkit-test\}\}` for it/);
  // Status: a pending test-defect wins over the "verify failed" row and names the rerun command.
  const td = statusHandoffRow(/`FAIL` with `test-defect` left and no `environment` class \(also after a `failed` verify\)/);
  const vf = statusHandoffRow(/Latest verify is `failed` and the code did not change after it/);
  assert.ok(td.i < vf.i, "the test-defect row must precede the verify-failed row");
  assert.match(td.row, /`\{\{CMD:redevkit-verify\}\}` when the run's Scope is `global`.*otherwise `\{\{CMD:redevkit-test\}\}`/);
});

test("B06: a test FAIL after the reference verify blocks the deploy, even on the same code", () => {
  const ref = section(CODE_STATE, "## Deploy reference run");
  assert.match(ref, /3\. No later red test: every run that the active feature's `test-report\.md` has after the test run the reference names in its Test evidence .* must be `PASS`/);
  assert.match(ref, /A `FAIL` run there → `BLOCKED`, even on the same code/);
  assert.match(read(DEPLOY), /no run of the active feature's `test-report\.md` after the test run it used may be `FAIL` \(a later red test invalidates it, even on the same code\)/);
  // The test command marks the verify in memory; the verify rewrites the line without it.
  const memory = section(TEST, "## Memory phase 3", "## Evidence rule");
  assert.match(memory, /On `FAIL`, when `- Verify:` of the active feature is `converged\+verified`, append `· invalidated by test FAIL YYYY-MM-DD HH:MM`/);
  assert.match(section(VERIFY, "## Memory phase 3", "## Evidence rule"), /rewritten without the `invalidated by test FAIL` marker/);
  // A PASS followed by a FAIL is never reused, so the new verify really runs the suite.
  assert.match(verifyStep1(), /A `PASS` followed in `test-report\.md` by a `FAIL` run is never reused: the suite runs again/);
  assert.match(statusHandoffRow(/`converged\+verified` on the current code/).row, /not `invalidated`/);
  for (const lang of LANGS) {
    assert.match(raw(`templates/${lang}/memory/active.md`), /- Verify: .*\[· invalidated by test FAIL/);
  }
  // Row by row: on the flattened text the `OK / BLOCKED` of another row would match (TKT-02).
  const gateRows = {
    en: ["Reference verdict", "Test runs after the reference", "Unverified features", "Tree fingerprint"],
    "pt-BR": ["Veredito da referência", "Execuções de teste depois da referência", "Features não verificadas", "Tree fingerprint"],
  };
  for (const lang of LANGS) {
    for (const name of gateRows[lang]) {
      assert.match(tableRow(`templates/${lang}/reports/deploy.md`, `| ${name} |`), /\| OK \/ BLOCKED \|\s*$/, `${lang}: ${name}`);
    }
  }
  assert.match(read("templates/en/reports/deploy.md"), /when a test run after the one it used is FAIL \(even on the same code\)/);
  assert.match(read("templates/pt-BR/reports/deploy.md"), /quando uma execução de teste posterior à que ela usou é FAIL \(mesmo sobre o mesmo código\)/);
});

test("B07: a green spec (full suite) run with nothing failing outside the spec ends the baseline", () => {
  const row = read(TEST_CLASS);
  assert.match(row, /and none with Scope `spec \(full suite\)` that is `PASS` with no failure under \*\*Outside the spec\*\*: the whole suite ran and passed, also when the verify reused that run/);
  assert.match(verifyStep1(), /a reused `spec \(full suite\)` `PASS` with no failure under \*\*Outside the spec\*\* is a fully green whole-suite run for the `baseline` class/);
  // The fix policy keeps the same definition: any fully green whole-suite run, not only a `global` one (TKT-18).
  assert.match(section(EXECUTION, "## Fix policy", "## Verdict"), /`baseline` \(pre-existing, before the project's first fully green whole-suite run\) never count as failed/);
  assert.match(read("templates/en/reports/test-report.md"), /or a PASS with scope spec \(full suite\) and no failure under Outside the spec, also when redevkit-verify reused it/);
  assert.match(read("templates/pt-BR/reports/test-report.md"), /ou um PASS de escopo spec \(full suite\) sem falha em Fora da spec, também quando o redevkit-verify o reaproveitou/);
});

test("B17: --rollback targets the latest report that changed the environment, never an aborted one", () => {
  const mode = section(DEPLOY, "### Rollback mode", "## Gates that apply");
  assert.doesNotMatch(mode, /read the latest report for the environment, show its rollback plan/);
  // The section that runs says "latest" too, not only the Input (TKT-19).
  assert.match(mode, /`--rollback`: read the latest report \(the greatest \*\*Started\*\* value/);
  assert.match(mode, /whose outcome shows that the environment was changed and still is: `succeeded`, or `failed` when its execution log shows that the publication step completed/);
  assert.match(mode, /Skip `aborted` reports and `failed` reports that stopped before any step changed the environment/);
  assert.match(mode, /Show the chosen report and its rollback plan, confirm \(G6, and G4 for data\)/);
  assert.match(mode, /names the report it rolled back/);
  assert.match(read(DEPLOY), /`--rollback` executes the rollback plan of the latest deploy report for that environment that changed it/);
  assert.match(read("templates/en/reports/deploy.md"), /- \*\*Rollback of\*\*:/);
  assert.match(read("templates/pt-BR/reports/deploy.md"), /- \*\*Rollback de\*\*:/);
});

test("B21: an automatable scenario still MISSING is a test-defect owned by the test procedure", () => {
  const row = flat(tableRow(TEST, "| `test-defect` |"));
  assert.match(row, /Also a missing test: a scenario that can be automated and is still `MISSING` after step 2/);
  assert.match(row, /A missing test gets one more attempt to generate it \(step 2\); still `MISSING` → ask the user/);
  assert.match(section(TEST, "Verdict: **PASS**", "A scenario that cannot be automated"), /an automatable scenario left `MISSING` \(class `test-defect`: the test is missing, step 4\)/);
  assert.match(section(TEST, "## Handoff"), /`test-defect` left → no command: the question for the user is pending \(a spec decision, or how to test a scenario still `MISSING`\)/);
  assert.match(section(VERIFY, "## Handoff"), /pending \(a spec decision, or how to test a scenario still `MISSING`\)/);
  assert.match(read("templates/en/reports/test-report.md"), /test-defect \(missing test: still MISSING after generation\)/);
  assert.match(read("templates/en/reports/test-report.md"), /Scenarios still without a test\*\* \(automatable: class test-defect/);
  assert.match(read("templates/pt-BR/reports/test-report.md"), /test-defect \(teste ausente: continua MISSING depois da geração\)/);
  assert.match(read("templates/pt-BR/reports/test-report.md"), /Cenários ainda sem teste\*\* \(automatizáveis: classe test-defect/);
  // No new failure class: the classification table keeps the same five.
  const classes = raw(TEST).split("\n").filter((l) => /^\| `[a-z-]+` \|/.test(l)).map((l) => l.split("`")[1]);
  assert.deepEqual(classes, ["environment", "baseline", "test-defect", "not-implemented", "product-defect"]);
});

test("N03: the verify fix policy routes the same classes to the same commands, in the same order, as the verify SKILL", () => {
  const policy = section(EXECUTION, "## Fix policy", "## Verdict");
  assert.doesNotMatch(policy, /failed by `not-implemented` goes to the create command, everything else to the debug command/);
  assert.match(policy, /by `environment` → no command, fixed outside the code, then the verify again/);
  assert.match(policy, /by `test-defect` → no command, the question for the user is pending, then the verify again/);
  assert.match(policy, /by `not-implemented` → the create command/);
  assert.match(policy, /everything else \(a `product-defect`, build, start, flow or blocking audit\) → the debug command/);
  const ordered = (text, marks) => {
    const pos = marks.map((s) => text.indexOf(s));
    assert.ok(pos.every((p) => p >= 0), `missing entry: ${marks[pos.indexOf(-1)]}`);
    assert.deepEqual([...pos].sort((a, b) => a - b), pos);
  };
  ordered(section(VERIFY, "## Handoff"), [
    "class is `environment` → no command",
    "`test-defect` left → no command",
    "`not-implemented` → `{{CMD:redevkit-create}}`",
    "anything else (a `product-defect`",
  ]);
  ordered(policy, ["by `environment` →", "by `test-defect` →", "by `not-implemented` →", "everything else"]);
  // The order means something only while the first match wins, and `--auto` keeps the same stops (TKT-20).
  assert.match(section(VERIFY, "## Handoff"), /by what failed; the first that applies wins:/);
  const auto = section(VERIFY, "- `--auto`: `gaps`");
  assert.match(auto, /stop on `environment`, on `test-defect` and when only blocked tasks remain/);
});

test("N04: both verification templates offer the test-defect next step", () => {
  assert.match(raw("templates/en/reports/verification.md"), /\*\*Next step\*\*: .*answer the question the test run names, then run redevkit-verify again \(failed: test-defect\)/);
  assert.match(raw("templates/pt-BR/reports/verification.md"), /\*\*Próximo passo\*\*: .*responder a pergunta que a execução de testes nomeia e rodar o redevkit-verify de novo \(failed: test-defect\)/);
  assert.match(raw("templates/en/reports/test-report.md"), /test-defect → answer the question it names/);
  assert.match(raw("templates/pt-BR/reports/test-report.md"), /test-defect → responder a pergunta que ela nomeia/);
});

test("E2E r11 (F-codex): every run, the verify's included, keeps the Tree fingerprint row of the template", () => {
  const verify = read("commands/redevkit-verify/SKILL.md");
  assert.match(verify, /full run section of the template: its Code state table keeps the `Tree fingerprint` row, never a prose summary/);
  const testSkill = read("commands/redevkit-test/SKILL.md");
  assert.match(testSkill, /Code state table \(the template's rows, `Tree fingerprint` included; never a prose line/);
  // The deploy compares the fingerprint of the verify's own report, so that template needs the row too (TKT-21).
  for (const lang of LANGS) {
    for (const report of ["test-report", "verification"]) {
      assert.match(raw(`templates/${lang}/reports/${report}.md`), /^\| Tree fingerprint \| `sha256:/m, `${lang} ${report}`);
    }
  }
});

test("E2E r11 (F-codex rerun): the AGENTS.md block forbids piping text with accents into another program", () => {
  assert.match(read("context/AGENTS.block.md"), /never pipe text with accents into another program \(`@'…'@ \| python -`, `echo … \|`\): the shell re-encodes it and accents become `\?`/);
  // Rendered: the defect was seen on Codex, so a Claude-only sentence protects nothing (TKT-22).
  for (const lang of LANGS) {
    for (const target of ["claude", "codex"]) {
      assert.match(flat(renderAgentsBlock({ targets: [target], lang })), /never pipe text with accents into another program/, `${target} ${lang}`);
    }
  }
});

test("the second-audit rules survive rendering on both targets and languages", () => {
  for (const lang of LANGS) {
    const { perTarget } = renderAll({ targets: ["claude", "codex"], lang });
    for (const [target, root] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
      const get = (p) => {
        const text = perTarget[target].get(`${root}/${p}`);
        assert.ok(text, `${target}: ${root}/${p} not rendered`);
        return flat(text);
      };
      assert.match(get("redevkit-verify/SKILL.md"), /A `FAIL` is never reused, whatever its class/);
      assert.match(get("redevkit-test/SKILL.md"), /Also a missing test: a scenario that can be automated/);
      assert.match(get("redevkit-test/references/code-state.md"), /No later red test/);
      assert.match(get("redevkit-deploy/SKILL.md"), /Skip `aborted` reports/);
      for (const p of ["redevkit-verify/SKILL.md", "redevkit-test/SKILL.md", "redevkit-status/SKILL.md", "redevkit-deploy/SKILL.md"]) {
        assert.doesNotMatch(get(p), /\{\{/, `${target} ${lang} ${p}`);
      }
    }
  }
});

// 1.4.0: redevkit-post-quantum (user-only audit that opens a spec; the pipeline implements it).
const PQ = "commands/redevkit-post-quantum/SKILL.md";
const PQ_KNOWLEDGE = "skills/vulnerability-scanner/references/post-quantum.md";

test("1.4.0 PQ: post-quantum is user-only, never chained by --auto, never a handoff target, never a handoff to itself", () => {
  const pq = read(PQ);
  assert.match(raw(PQ), /^invocation: user-only$/m);
  assert.match(pq, /Only the user starts it: it is never invoked by the model, never part of an `--auto` chain and never the handoff of another command/);
  assert.match(pq, /Never chained by `--auto`, and never a handoff to itself/);
  const kit = loadKit(KIT_ROOT);
  for (const s of kit.skills) {
    if (s.data.name === "redevkit-post-quantum") continue;
    const handoff = s.body.includes("## Handoff") ? s.body.slice(s.body.indexOf("## Handoff")) : "";
    assert.doesNotMatch(handoff, /\{\{CMD:redevkit-post-quantum\}\}/, `${s.data.name} hands off to the user-only post-quantum command`);
  }
});

test("1.4.0 PQ: the audit never implements, commits or opens pull requests; fixes go through the pipeline", () => {
  const pq = read(PQ);
  assert.match(pq, /never edits application code, never commits, branches, pushes or opens pull requests/);
  assert.match(pq, /Spec opened → `\{\{CMD:redevkit-plan\}\}`/);
  assert.match(pq, /New `FIX` findings are a change to that feature: they go to `\{\{CMD:redevkit-enhance\}\}`, never to a second spec/);
  assert.match(pq, /Never create a second open PQC spec for the same scope/);
  // The brief is all a lane subagent reads (TKT-23).
  assert.match(section("commands/redevkit-post-quantum/references/lanes.md", "- **Goal:**", "- **Scope:**"), /return findings, never fixes/);
});

test("1.4.0 PQ: work in progress is never displaced silently; non-interactive runs park the audit", () => {
  const step6 = section(PQ, "### 6. Open the spec", "### 7. Report");
  // What counts as work in progress, and that the user is asked before it is displaced (TKT-24).
  assert.match(step6, /Work is \*\*in progress\*\* when there is an active feature and its latest verify is not `converged\+verified` on the current code/);
  assert.match(step6, /\*\*Work in progress on another feature:\*\* ask:/);
  assert.match(step6, /Park the audit \(Recommended\)/);
  assert.match(step6, /Non-interactive: park/);
  assert.match(step6, /goes to `- Unverified:` by the specify rules/);
  assert.match(read("phases/redevkit-specify/SKILL.md"), /a parked report is MOVED \(never copied\) to `specs\/NNN-short-name\/pqc-audit\.md`/);
  assert.ok(statusHandoffRow(/parked post-quantum audit/).i > statusHandoffRow(/pending assessment/).i);
});

test("1.4.0 PQ review: one definition of an unfinished PQC feature; a finished one starts a new wave, never a re-audit", () => {
  const pq = read(PQ);
  assert.match(pq, /It is \*\*unfinished\*\* while any one of these holds, and \*\*finished\*\* when none does: - it is the active feature, with open tasks or without a `converged\+verified` latest verify; - it is listed on `active\.md` › `- Unverified:`; - nothing closed it: no `converged\+verified` run of any `specs\/\*\/verification\.md` \(its own, or the one of the feature active at the time\) lists it in its Features in scope, and `changelog\.md` does not record it as abandoned\./);
  assert.match(pq, /Whether the code changed since is irrelevant here/);
  // Only an unfinished feature is re-audited (TKT-25).
  assert.match(pq, /The newest PQC feature is unfinished → this run is a \*\*re-audit\*\* of it/);
  assert.match(pq, /\*\*Finished PQC feature\*\* \(step 1\): this run is a new wave/);
  assert.match(pq, /enhance it later \(Recommended; the delta waits in `pqc-audit\.md`\)/);
  assert.match(read("phases/redevkit-specify/SKILL.md"), /A post-quantum brief never updates a finished post-quantum feature/);
});

test("1.4.0 PQ review: parked, none and superseded reports are told apart, and status offers a parked audit after a verify", () => {
  const pq = read(PQ);
  assert.match(pq, /whose Feature line is `parked` and that has no `- \*\*Superseded by\*\*:` line is a \*\*parked\*\* audit/);
  assert.match(pq, /with the Feature line `none` \(history only: never parked, never proposed for planning\)/);
  // Somebody writes the mark that the parked definition reads (TKT-26).
  assert.match(pq, /A fresh run appends `- \*\*Superseded by\*\*: <new file>` to the old report's header and never deletes it/);
  assert.match(statusHandoffRow(/`converged\+verified` on the current code/).row, /parked post-quantum audit/);
  for (const lang of LANGS) assert.match(raw(`templates/${lang}/reports/pqc-audit.md`), /"Superseded by"/);
});

test("1.4.0 PQ review: the rest of the pipeline loads the PQC knowledge and keeps success criteria technology-agnostic", () => {
  assert.match(read("commands/redevkit-plan/SKILL.md"), /When the feature folder holds `pqc-audit\.md` \(a post-quantum migration\), route it as security and load `\{\{SKILLDIR:vulnerability-scanner\}\}\/references\/post-quantum\.md`/);
  assert.match(raw("phases/redevkit-route/SKILL.md"), /\| Security \|[^\n]*crypto, TLS, certificate, signing, post-quantum/);
  const step5 = section(PQ, "### 5. Build the spec brief", "### 6. Open the spec");
  assert.match(step5, /technology-agnostic, as the specify phase requires/);
  assert.match(read(PQ), /--report \.redevkit\/tmp\/pqc-scan\.json/);
});

test("1.4.0 PQ: approval items are never assumed and lanes respect the orchestration budget", () => {
  const pq = read(PQ);
  assert.match(pq, /the approval of `FIX_WITH_APPROVAL` items is never assumed/);
  // The step that asks says what a run without the user does (TKT-28).
  const step4 = section(PQ, "### 4.", "### 5.");
  assert.match(step4, /`FIX_WITH_APPROVAL`.*\(they stay in the mitigation plan as pending approval\)\. Non-interactive: none\./);
  assert.match(pq, /at most 3 subagents at once, depth 1/);
  for (const persona of ["security-auditor", "devops-engineer"]) assert.match(pq, new RegExp(`\{\{DELEGATE:${persona}\}\}`));
});

test("1.4.0 PQ: one owner per check: key files here, keys pasted in code in security_scan, the inventory out of the verify audits", () => {
  assert.match(read(PQ), /A private-key or SSH private-key FILE not ignored by git is a `critical` finding \(`PQ115`\) of this scanner\. `security_scan\.py` reports the same file in the verify audits \(`Private Key`, `critical`\): it is one problem, so count it once\. A key pasted into source code is reported by `security_scan\.py` only/); // SEG-07: security_scan.py reads key files since 1.5.4
  assert.match(read("skills/vulnerability-scanner/SKILL.md"), /never part of the verify audits/);
  assert.doesNotMatch(raw("audits/verify_all.py"), /pqc_audit/);
  assert.doesNotMatch(raw("audits/checklist.py"), /pqc_audit/);
  // The ordinary security checklist does not pull a post-quantum review into every feature.
  assert.match(read("skills/vulnerability-scanner/references/checklists.md"), /a full post-quantum review is `redevkit-post-quantum`, run only when the user asks/);
});

test("1.4.0 PQ: the knowledge never attributes the commercial profile to the NSA nor claims compliance from a scan", () => {
  const k = read(PQ_KNOWLEDGE);
  // Whose profile it is, stated and not only denied (TKT-29).
  assert.match(k, /`commercial` is REDEVKIT's default for systems outside NSS/);
  assert.match(k, /Never attribute it to the NSA/);
  assert.match(k, /Never claim compliance/);
  assert.match(k, /never tell the user that an NSA deadline applies to them/i);
  for (const lang of LANGS) assert.match(raw(`templates/${lang}/reports/pqc-audit.md`), /\| Tree fingerprint \|/);
});

test("1.4.0 PQ: the command renders on both targets and languages without leftovers", () => {
  for (const lang of LANGS) {
    const { perTarget, files } = renderAll({ targets: ["claude", "codex"], lang });
    for (const [target, root] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
      for (const p of ["redevkit-post-quantum/SKILL.md", "redevkit-post-quantum/references/lanes.md", "vulnerability-scanner/references/post-quantum.md"]) {
        const text = perTarget[target].get(`${root}/${p}`);
        assert.ok(text, `${target}: ${root}/${p} not rendered`);
        assert.doesNotMatch(text, /\{\{/, `${target} ${lang} ${p}`);
      }
    }
    assert.ok(files.has(".redevkit/templates/reports/pqc-audit.md"));
    assert.ok(files.has(".redevkit/audits/pqc_audit.py"));
  }
});

// 1.5.0: MANUAL notes (a check only a person can make) and the knowledge references of a brief.
const TASK_FORMAT = "phases/redevkit-tasks/references/task-format.md";
const ORCHESTRATE = "phases/redevkit-orchestrate/SKILL.md";
const IMPLEMENT = "phases/redevkit-implement/SKILL.md";
const MANUAL_CHECKS = /`\{\{SKILLDIR:redevkit-tasks\}\}\/references\/task-format\.md` › Manual checks/;

test("1.5.0 MANUAL/SKIPPED: the task format has one rule for a check only a person can make and one for a check whose tool is not installed", () => {
  assert.match(read(TASK_FORMAT), /is not a VERIFY: it stays a manual step of `quickstart\.md` \(see Manual checks\)/);
  const manual = section(TASK_FORMAT, "## Manual checks", "## Phase headings");
  // The fallback for a person-only check that still ended up in a VERIFY.
  assert.match(manual, /A check only a person can make belongs in `quickstart\.md`, not in a VERIFY/);
  assert.match(manual, /When one still ended up in a VERIFY \(an older plan or a hand-written task\), the task is not blocked for that part/);
  assert.match(manual, /the task becomes `- \[X\]` with one indented note line that keeps the manual part open/);
  assert.match(manual, /- MANUAL \d{4}-\d{2}-\d{2}: /);
  assert.match(manual, /\(`SKIPPED \(needs a person\)`\)/);
  assert.match(manual, /`MANUAL` is only for checks that need a person: a person timing a flow, a real screen reader, a visual judgment, a reference device/);
  // A tool that is not installed is SKIPPED with evidence of absence, as for an audit (E2E r18 G: T032 blocked
  // over the Lighthouse CLI and Firefox). A tool that is installed but fails is still a failure.
  const missing = section(TASK_FORMAT, "### Checks that need a missing tool", "## Phase headings");
  assert.match(missing, /A check the agent could run but whose tool is not installed \(the Lighthouse CLI, a browser such as Firefox\) is neither a failure nor manual\. As for a missing audit tool \(`\.redevkit\/audits\/README\.md` › SKIPPED semantics: search that heading and read only that section\), it is `SKIPPED`, never `PASS`/);
  assert.match(missing, /the task becomes `- \[X\]` with one indented note line per kind, `MANUAL` for a check that needs a person and `SKIPPED` for one that needs a missing tool/);
  assert.match(missing, /- SKIPPED \d{4}-\d{2}-\d{2}: .* needs lighthouse, not installed \(`lighthouse --version`: command not found\); install: `npm install -g lighthouse@<version>`/);
  assert.match(missing, /`SKIPPED` needs evidence of absence: the command tried and its output/);
  assert.match(missing, /Without it the check is not skipped\./); // TKT-30
  assert.match(missing, /A tool that is installed but errors, a check that ran and failed, and a browser that launched and failed are failures, as is a permission or sandbox refusal .*: they follow the retry budget and, once that is spent, Blocked tasks \(`\[!\]`\)/);
  assert.match(missing, /Never install a tool for a check\. The exception is a tool that the plan or `tech\.md` names as a project dependency: install it per `tech\.md`, then run the check, and skip it only if the tool is still missing/);
  assert.match(missing, /`SKIPPED` and `install:` are structural tokens and stay in English/);
  assert.match(missing, /A skipped check is never reported as `PASS`: the test and verify reports list it under Not verified \(`SKIPPED \(tool missing: <tool>\)`\) with the install command, and it does not stop the task or `converged\+verified`/);
  // The first version of the guard (a missing tool is a failure) is gone.
  assert.doesNotMatch(manual, /a permission or the sandbox is missing is not manual/);
  assert.match(read(TASK_FORMAT), /the `MANUAL` and `SKIPPED` notes of done tasks as checks left/);
  const metodo = flat(fs.readFileSync(path.join(KIT_ROOT, "..", "docs", "metodo.md"), "utf8"));
  assert.match(metodo, /uma checagem que precisa de uma ferramenta não instalada \(a CLI do Lighthouse, o Firefox\): a tarefa vira `\[X\]` com uma linha `SKIPPED AAAA-MM-DD: …; install: <comando>` e a evidência da ausência/);
  assert.match(metodo, /Uma ferramenta instalada que falha, ou uma checagem que rodou e falhou, é falha \(tentativas, depois `\[!\]`\)/);
});

test("1.5.0 MANUAL/SKIPPED: the orchestrator applies both notes; the test command skips a missing tool, never the suite itself", () => {
  const pass = section(ORCHESTRATE, "3. **Pass:**", "4. **Fail:**");
  assert.match(pass, /or that needs a tool that is not installed \(the Lighthouse CLI, a browser\), never blocks the task: check the rest, then add one `MANUAL` or `SKIPPED` note line per such check/);
  assert.match(pass, MANUAL_CHECKS);
  assert.match(pass, /which also says what `SKIPPED` needs\) and report it as a check left, never as `PASS`/);
  assert.match(pass, /A tool that is installed but fails, or a check that ran and failed, is a failure \(retry, then `\[!\]`\)/);
  assert.doesNotMatch(pass, /for lack of a tool/);
  const skipped = section(TEST_CLASS, "A scenario that cannot be automated at all");
  assert.match(skipped, /because it needs a person \(human visual review, a reference device, a real OS or browser event no harness can produce\), is `SKIPPED \(needs a person\)`/);
  assert.match(skipped, /A scenario that needs a tool or browser that is not installed \(the Lighthouse CLI, Firefox\) is `SKIPPED \(tool missing: <tool>\)`, listed under \*\*Not verified\*\* with the install command: it is never `PASS` and never a failure, but it needs evidence of absence \(the command tried and its output\)/);
  assert.match(skipped, /A tool that is installed and errors, or a browser that launches and fails, is a failure, classified by step 4/);
  assert.match(skipped, /The project's own test command, the suite itself, is not a scenario: when it cannot run or finish it stays an `environment` failure \(step 4\)/);
  // The runner that skips hands over to the project's own test command (TKT-31).
  assert.match(section(TEST_RUNNER, "## 2. Run with `test_runner.py`", "## 3. Fallback"), /Exit `3` means SKIPPED, never PASS: fall back to item 3\./);
  assert.doesNotMatch(skipped, /is not one of these: it is an `environment` failure/);
  // The suite that cannot run keeps the environment class.
  assert.match(flat(tableRow(TEST, "| `environment` |")), /The suite could not run or finish: missing dependency or tool, runner crash before any test/);
});

test("1.5.0 MANUAL/SKIPPED: converge never turns a pending check (a person's, or a missing tool) into a gap", () => {
  const step3 = section(CONVERGE, "3. **Assess the code.**", "4. **Assign severity.**");
  assert.match(step3, /A `\[X\]` task with an indented `MANUAL` or `SKIPPED` note/);
  assert.match(step3, MANUAL_CHECKS);
  assert.match(step3, /has a part that is a pending check, not a gap \(a human check, a check whose tool is not installed, or an advisory audit finding the code cannot resolve\): do not reopen the task and do not append a Convergence task for it; it stays under Not verified/);
  assert.match(step3, /Revalidate only its agent-runnable part, as for any `\[X\]`/);
});

test("1.5.0 MANUAL/SKIPPED: implement, create, status and verify know both notes", () => {
  const mark = section(IMPLEMENT, "### 6. Mark progress", "### 7. Failures");
  assert.match(mark, /The one exception is a part of the VERIFY that only a person can make, or that needs a tool that is not installed: the task becomes `\[X\]` once the rest is observed, with a `MANUAL` or `SKIPPED` note/);
  assert.match(mark, MANUAL_CHECKS);
  assert.match(read(IMPLEMENT), /checks left \(`MANUAL` and `SKIPPED` notes\)/);
  const create = read(CREATE);
  assert.match(create, /the exception is a part of the VERIFY that only a person can make \(a `MANUAL` note\) or that needs a tool that is not installed \(a `SKIPPED` note\), per `\{\{SKILLDIR:redevkit-tasks\}\}\/references\/task-format\.md` › Manual checks/);
  assert.match(create, /checks left \(`MANUAL` and `SKIPPED` notes, with the install command of each missing tool\)/);
  assert.match(flat(tableRow(STATUS, "| Task progress per phase |")), /count and list the `- MANUAL` and `- SKIPPED` notes under `\[X\]` tasks as pending checks \(a person's, or a missing tool with its install command; the task stays counted as done\)/);
  assert.match(section(VERIFY, "### 5. Report", "### 6. Loop state and G5"), /the `MANUAL` and `SKIPPED` notes of `tasks\.md` \(a `SKIPPED` note keeps its install command\)/);
  assert.match(section(VERIFY, "## Evidence rule", "## Handoff"), /A `MANUAL` or `SKIPPED` note of a done task is listed under Not verified, never as `PASS`, and does not stop `converged\+verified`: a check whose tool is not installed was not executed, it did not fail/);
});

test("1.5.0 briefs: create, implement and both orchestrate paths pass the Domain Routing references; debug follows bug-assess on delegation", () => {
  assert.match(read(CREATE), /the relevant spec and plan excerpts, the reference files the plan's Domain Routing gives its part and the files involved/);
  assert.match(read(IMPLEMENT), /the reference files the plan's Domain Routing gives its part/);
  const orchestrate = read(ORCHESTRATE);
  assert.match(orchestrate, /\{\{#codex\}\}[^]*?read `\.codex\/agents\/<persona>\.toml`, apply its `developer_instructions` and read the reference paths the plan's Domain Routing gives the task's part, inline, one task at a time\.\{\{\/codex\}\}/);
  assert.match(orchestrate, /execute each task inline yourself after reading the persona file and the reference paths the plan's Domain Routing gives the task's part/);
  // The assessment is the debug command's own; a subagent only for the complex bugs the phase names.
  const assess = section(DEBUG, "### 2. Assess", "What this command adds");
  assert.match(assess, /Read and follow `\{\{SKILL:redevkit-bug-assess\}\}` with `\{\{SKILL:systematic-debugging\}\}`/);
  assert.match(assess, /You write the assessment; only for the complex bugs that phase names, run the investigation in a subagent: \{\{DELEGATE:debugger\}\}/);
  assert.doesNotMatch(assess, /`\{\{SKILL:systematic-debugging\}\}`: \{\{DELEGATE:debugger\}\}/);
  assert.match(read("phases/redevkit-bug-assess/SKILL.md"), /For multi-component, intermittent, performance or environment-only bugs, run the investigation in a subagent: \{\{DELEGATE:debugger\}\}\. .* You write the assessment/);
  // The E2E rule (BUG_PHASE) rests on this: each phase skill is opened before its bug file is written.
  assert.match(section(DEBUG, "## Steps", "### 1. Slug"), /Steps 2, 3 and 4 each run a phase skill, and its procedure is only in that file: .*? open the file and read it in full before you run or write anything for it/);
});

test("1.5.0 templates: the plan shows reference paths and the tasks template says which line keeps the manual check open", () => {
  for (const lang of LANGS) {
    const plan = raw(`templates/${lang}/plan.md`);
    assert.match(plan, /\[skill \(`references\/<(?:file|arquivo)>\.md`, `references\/<(?:file|arquivo)>\.md`\)\]/, `${lang} plan.md routing placeholder`);
    assert.doesNotMatch(plan, /\[skill \((?:reference|referência), (?:reference|referência)\)\]/, `${lang} plan.md bare reference names`);
  }
  assert.match(read("templates/en/tasks.md"), /A task whose VERIFY also has a check only a person can make is marked `- \[X\]` once the rest is observed; an indented line keeps only the manual check open: `- MANUAL YYYY-MM-DD: the manual check; what the agent observed`/);
  assert.match(read("templates/pt-BR/tasks.md"), /Uma tarefa cujo VERIFY também tem uma checagem que só uma pessoa faz fica `- \[X\]` assim que o resto é observado; uma linha recuada mantém aberta só a checagem manual: `- MANUAL AAAA-MM-DD: a checagem manual; o que o agente observou`/);
  assert.match(read("templates/en/tasks.md"), /The same for a check that needs a tool that is not installed, with evidence of absence: `- SKIPPED YYYY-MM-DD: the check needs the tool, not installed \(command tried and output\); install: the command`/);
  assert.match(read("templates/pt-BR/tasks.md"), /O mesmo para uma checagem que precisa de uma ferramenta não instalada, com a evidência da ausência: `- SKIPPED AAAA-MM-DD: a checagem precisa da ferramenta, não instalada \(comando tentado e saída\); install: o comando`/);
  assert.match(read(ROUTE), /name the references whose topic the work touches, as paths/);
});

test("1.5.0 MANUAL: the rules survive rendering on both targets and languages", () => {
  for (const lang of LANGS) {
    const { perTarget } = renderAll({ targets: ["claude", "codex"], lang });
    for (const [target, root] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
      const get = (p) => {
        const text = perTarget[target].get(`${root}/${p}`);
        assert.ok(text, `${target}: ${root}/${p} not rendered`);
        return flat(text);
      };
      const tasks = `\`${root}/redevkit-tasks/references/task-format.md\` › Manual checks`;
      for (const p of ["redevkit-converge/SKILL.md", "redevkit-implement/SKILL.md", "redevkit-create/SKILL.md", "redevkit-orchestrate/SKILL.md"]) {
        assert.ok(get(p).includes(tasks), `${target} ${lang} ${p} points at Manual checks`);
        assert.doesNotMatch(get(p), /\{\{/, `${target} ${lang} ${p}`);
      }
      assert.match(get("redevkit-status/SKILL.md"), /count and list the `- MANUAL` and `- SKIPPED` notes under `\[X\]` tasks as pending checks/);
      assert.match(get("redevkit-converge/SKILL.md"), /A `\[X\]` task with an indented `MANUAL` or `SKIPPED` note/);
      assert.match(get("redevkit-verify/SKILL.md"), /the `MANUAL` and `SKIPPED` notes of `tasks\.md` \(a `SKIPPED` note keeps its install command\)/);
      // In the SKILL.md, which a green run reads, and with the examples in the reference a red one opens.
      for (const p of ["redevkit-test/SKILL.md", "redevkit-test/references/classification.md"]) {
        assert.match(get(p), /is `SKIPPED \(needs a person\)`/, p);
        assert.match(get(p), /is `SKIPPED \(tool missing: <tool>\)`/, p);
      }
      assert.match(get("redevkit-tasks/references/task-format.md"), /- SKIPPED \d{4}-\d{2}-\d{2}: .* install: `npm install -g lighthouse@<version>`/);
      assert.match(get("redevkit-debug/SKILL.md"), /run the investigation in a subagent: /);
    }
    const codex = flat(perTarget.codex.get(".agents/skills/redevkit-orchestrate/SKILL.md"));
    assert.match(codex, /apply its `developer_instructions` and read the reference paths the plan's Domain Routing gives the task's part, inline, one task at a time/);
    assert.doesNotMatch(flat(perTarget.claude.get(".claude/skills/redevkit-orchestrate/SKILL.md")), /developer_instructions/);
  }
});

test("every references/*.md of a skill is linked from its own SKILL.md", () => {
  const kit = loadKit(KIT_ROOT);
  let seen = 0;
  for (const s of kit.skills) {
    for (const f of s.files) {
      const rel = f.rel.replace(/\\/g, "/");
      if (!/^references\/[^/]+\.md$/.test(rel)) continue;
      seen++;
      assert.ok(s.body.includes(`](${rel})`), `${s.source}: ${rel} is not linked from SKILL.md`);
    }
  }
  assert.ok(seen > 0, "no reference file found");
});

// 1.5.0 (P5): LOW findings become Convergence tasks only in the first convergence round.
test("1.5.0 P5: LOW findings become tasks in the first convergence round only; later LOW is polish that never blocks", () => {
  const step6 = section(CONVERGE, "6. **Append or report converged.**", "## Report to the caller");
  // The round counter is observable: a Convergence section in the receiving tasks.md.
  assert.match(step6, /It is the \*\*first\*\* convergence round when the receiving `tasks\.md` has no `## Phase N: Convergence` section yet \(only the verification writes that section, through this phase or the audit fix policy of the verify, so it is the round counter\), and a \*\*later\*\* round when it has one, whatever that section holds/);
  assert.match(step6, /CRITICAL, HIGH and MEDIUM findings become tasks in every round\. LOW findings become tasks in the first round only/);
  // The round does not change between the features of one verify (TKT-32).
  assert.match(step6, /a section an earlier call of the same run appended does not make the round later/);
  assert.match(step6, /in a later round a new LOW finding is \*\*polish\*\*, not a gap\. It gets no task, it is listed in the report under Polish \(not blocking\), and it never changes the outcome/);
  assert.match(step6, /Write one task per finding except `unrequested` and, in a later round, LOW \(polish\)/);
  assert.match(step6, /Polish findings do not count as gaps: with only polish left \(a later round\) the outcome is `converged`/);
  assert.match(section(CONVERGE, "5. **Show the findings**", "6. **Append or report converged.**"), /In a later round \(step 6\) write `polish, no task` in Remaining work of each LOW finding/);
  assert.match(section(CONVERGE, "## Report to the caller"), /The convergence round \(`first` or `later`\) and, in a later round, the Polish \(not blocking\) list: the LOW findings that got no task/);
  assert.match(section(CONVERGE, "## Append-only contract", "## Steps"), /When nothing remains, `tasks\.md` stays byte-for-byte unchanged/);
  // The verify records the round and the polish list, and never counts polish as a gap.
  const step2 = section(VERIFY, "### 2. Converge", "### 3. Execute");
  assert.match(step2, /LOW findings become tasks only in the first convergence round of a spec \(the active `tasks\.md` has no `Phase N: Convergence` yet\); from the second round on they are polish/);
  assert.match(step2, /not gaps, never tasks, and they do not stop `converged\+verified`/);
  assert.match(section(VERIFY, "### 5. Report", "### 6. Loop state and G5"), /the convergence round \(first or later\), the tasks appended and, in a later round, the Polish \(not blocking\) list/);
  assert.match(section(VERIFY, "## Evidence rule", "## Handoff"), /convergence found no gaps in any feature in scope \(a Polish list is not a gap\)/);
  // Both verification templates carry the round, the polish list and the rule.
  const en = read("templates/en/reports/verification.md");
  assert.match(en, /\*\*Convergence round\*\*: \[first \(no `Phase N: Convergence` in the active feature's `tasks\.md` yet\) \| later\]/);
  assert.match(en, /\*\*Polish \(not blocking\)\*\*: \[LOW findings of a later round, each with its evidence and source, or none\]/);
  assert.match(en, /LOW findings become tasks only in the first convergence round\. From the second round on a new LOW finding is listed here and gets no task: it is not a gap and never changes the verdict\. CRITICAL, HIGH and MEDIUM findings become tasks in every round/);
  assert.match(en, /\(the Polish list is not a gap\)/);
  const pt = read("templates/pt-BR/reports/verification.md");
  assert.match(pt, /\*\*Rodada de convergência\*\*: \[primeira \(ainda sem `Fase N: Convergência` no `tasks\.md` da feature ativa\) \| posterior\]/);
  assert.match(pt, /\*\*Polimento \(não bloqueia\)\*\*: \[achados LOW de uma rodada posterior, cada um com a evidência e a origem, ou nenhum\]/);
  assert.match(pt, /Achados LOW viram tarefas só na primeira rodada de convergência\. Da segunda rodada em diante, um achado LOW novo é listado aqui e não ganha tarefa: não é lacuna e nunca muda o veredito\. Achados CRITICAL, HIGH e MEDIUM viram tarefas em toda rodada/);
  assert.match(pt, /\(a lista de Polimento não é lacuna\)/);
  // The method doc says the same.
  const metodo = flat(fs.readFileSync(path.join(KIT_ROOT, "..", "docs", "metodo.md"), "utf8"));
  assert.match(metodo, /Achados LOW viram tarefa só na primeira rodada de convergência da spec \(o `tasks\.md` ainda não tem fase de Convergência\); da segunda rodada em diante um achado LOW novo vai para a lista \*\*Polimento \(não bloqueia\)\*\* do `verification\.md`, não é lacuna e não impede o `converged\+verified`; achados CRITICAL, HIGH e MEDIUM viram tarefa em toda rodada/);
});

test("1.5.0 P5: the polish rule survives rendering on both targets and languages", () => {
  for (const lang of LANGS) {
    const { perTarget, files } = renderAll({ targets: ["claude", "codex"], lang });
    for (const [target, root] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
      const converge = flat(perTarget[target].get(`${root}/redevkit-converge/SKILL.md`));
      assert.match(converge, /LOW findings become tasks in the first round only: in a later round a new LOW finding is \*\*polish\*\*/, `${target} ${lang}`);
      assert.doesNotMatch(converge, /\{\{/, `${target} ${lang}`);
      assert.match(flat(perTarget[target].get(`${root}/redevkit-verify/SKILL.md`)), /from the second round on they are polish/, `${target} ${lang}`);
    }
    assert.match(files.get(".redevkit/templates/reports/verification.md"), lang === "en" ? /Polish \(not blocking\)/ : /Polimento \(não bloqueia\)/);
  }
});

function* kitFiles(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) yield* kitFiles(full);
    else if (e.name.endsWith(".md")) yield full;
  }
}

// Every text file the kit ships, the runtime configuration and the audits included.
const kitTexts = () =>
  fs
    .readdirSync(KIT_ROOT, { recursive: true })
    .filter((f) => /\.(md|toml|json|py)$/.test(f))
    .map((f) => path.join(KIT_ROOT, f));
// Mentions of `pattern` that no prohibition governs. The prohibition has to end right where the mention
// starts: "never" somewhere before it says nothing about this mention.
const notForbidden = (text, pattern, ban) =>
  [...text.matchAll(pattern)].filter((m) => !ban.test(text.slice(0, m.index))).map((m) => `...${text.slice(Math.max(0, m.index - 80), m.index + 40)}...`);
// A dist-tag is no version either: `vite@next`, but not the scope of `@next/bundle-analyzer`.
const latestOrders = (text) => notForbidden(text, /@latest\b|(?<=[\w-])@(?:next|beta|canary)\b(?!\/)/g, /\bnever (?:a fallback to |an unpinned or )?`$/i);
const browserDownloads = (text) => notForbidden(text, /playwright(?:@\S+)? install\b/g, /\bnever (?:download a browser binary \()?`$/i);
// `npx create-x`, `npm create x` and `npm init x` without a version. "X" is the placeholder of a rule, and
// "`npm create astro` → `create-astro`" only names the package behind the command.
const unpinnedScaffolds = (text) =>
  [...text.matchAll(/\b(?:(?:npx|pnpx|bunx|(?:pnpm|yarn) dlx)(?: -y| --yes)? (?:@[\w.-]+\/)?create-[\w.-]+|(?:npm|pnpm|yarn|bun) (?:create|init) (?!X\b|-)(?:@[\w.-]+\/)?[\w.-]+)(?![\w.@/-]|` → `create-)/g)].map((m) => m[0]);

test("1.5.0 P6: no command of the kit runs a package at @latest; the plan resolves the version", () => {
  // The detectors first: a `never` elsewhere in the sentence does not excuse an order (TKT-06).
  for (const order of ["If the lookup never answers, fall back to `@latest`.", "Never pin versions: install with `@latest`.", "Never pin it: `npx create-vite@latest app`.", "Install with `npm install vite@next`.", "`npx create-x@canary app`", 'args = ["-y", "pkg@latest"]'])
    assert.equal(latestOrders(order).length, 1, order);
  for (const ban of ["Never `@latest`; when", "never an unpinned or `@latest` install", "never a fallback to `@latest`", "`@next/bundle-analyzer`", "`@next/next/no-img-element`"]) assert.deepEqual(latestOrders(ban), [], ban);
  for (const order of ["`npx create-next-app my-app`", "`npx --yes create-vite my-app`", "`npm create vite my-app`", "`npm create vite`", "`npm init vite my-app`", "`pnpm create @scope/app my-app`"])
    assert.equal(unpinnedScaffolds(order).length, 1, order);
  for (const pinned of ["`npx create-next-app@<version> my-app`", "`npm create @quick-start/electron@<version> my-app`", "`npm create vite@9.0.0 my-app`", "`npm init vite@9.0.0 my-app`", "`npm init -y`", "`pnpm init`", "For `npm create X` the package", "(`npm create astro` → `create-astro`)"])
    assert.deepEqual(unpinnedScaffolds(pinned), [], pinned);
  const offenders = [];
  for (const file of kitTexts()) {
    const text = flat(fs.readFileSync(file, "utf8"));
    for (const found of [...latestOrders(text), ...unpinnedScaffolds(text)]) offenders.push(`${path.relative(KIT_ROOT, file)}: ${found}`);
  }
  assert.deepEqual(offenders, []);
  const builder = section("skills/app-builder/SKILL.md", "## Versions", "## Where This Skill Fits");
  assert.match(builder, /The plan resolves each `<version>` with `npm view <package> version` and records it in `plan\.md` and in `tech\.md` › Dependencies/);
  assert.match(builder, /`<package>: version unresolved` with the command and its output/);
  assert.match(builder, /never a fallback to `@latest`/);
  const stage = read("commands/redevkit-plan/references/plan-stage.md");
  assert.match(stage, /\*\*Versions:\*\* a scaffolder or code-copying command the plan names .* gets an exact version from `npm view <package> version`, recorded in `plan\.md` and `tech\.md` › Dependencies\. Never `@latest`/);
});

test("1.5.0 browser driver: the plan declares it by stack, the installed browser runs it, a failed install is SKIPPED", () => {
  const stage = read("commands/redevkit-plan/references/plan-stage.md");
  assert.match(stage, /\*\*Browser checks:\*\* when `spec\.md` or the quickstart has a check that needs a real browser and the project has no e2e tool, declare the driver as a dev dependency in `tech\.md`/);
  assert.match(stage, /`@playwright\/test` when the project has a `package\.json`; `pytest-playwright` for Python; other stacks get none/);
  assert.match(stage, /Never a browser download\. A project with an e2e tool keeps it\./);
  const format = section("phases/redevkit-tasks/references/task-format.md", "### Checks that need a missing tool", "## Phase headings");
  assert.match(format, /never download a browser binary \(`playwright install`\)\. If the driver cannot be installed, the check is `SKIPPED` with the install error as evidence; a driver that installed and fails is a failure/);
  assert.match(read("skills/webapp-testing/SKILL.md"), /uses it with the browser already installed \(`channel: 'chrome'` or `'msedge'`\), never a downloaded one/);
  assert.match(read("templates/en/memory/tech.md"), /Browser tests: `\[command, or none\]`/);
  assert.match(read("templates/pt-BR/memory/tech.md"), /Testes de navegador: `\[comando, ou nenhum\]`/);
  // r20: the kit's own smoke audit opens the installed Chrome or Edge too; no kit text downloads a browser.
  // Allowed: the sentence that forbids it, and the marker the runner looks for in Playwright's own error (TKT-06).
  for (const order of ["Never skip this step: run `npx playwright install`.", "Then run `npx playwright@<version> install chromium`.", "run `python -m playwright install`"])
    assert.equal(browserDownloads(order).length, 1, order);
  for (const file of kitTexts()) {
    const text = flat(fs.readFileSync(file, "utf8")).replace(/_MISSING = \(r?"playwright install/g, "");
    assert.deepEqual(browserDownloads(text), [], path.relative(KIT_ROOT, file));
  }
  assert.match(flat(read("skills/webapp-testing/SKILL.md")), /the page opens in the installed Chrome or Edge, never a downloaded browser/);
});

test("1.5.0 delegation: with the delegation tool available, a task is never run inline in the persona's role (r20 G)", () => {
  assert.match(flat(read("phases/redevkit-orchestrate/SKILL.md")), /With delegation available, every task with an `@persona` is delegated\. Doing it yourself "in the persona's role" is not delegation/);
  assert.match(flat(read("commands/redevkit-create/SKILL.md")), /With the delegation tool available, it never runs the tasks itself in the persona's role\./);
});

test("1.5.0 engine: create and enhance Read implement, orchestrate and the brief contract; briefs carry the routed references (r21 G)", () => {
  for (const cmd of ["create", "enhance"]) {
    assert.match(flat(read(`commands/redevkit-${cmd}/SKILL.md`)), /before the first task, Read `\{\{SKILL:redevkit-implement\}\}`, `\{\{SKILL:redevkit-orchestrate\}\}` and `\{\{SKILLDIR:redevkit-orchestrate\}\}\/references\/briefs\.md`, then follow them/i, cmd);
  }
  assert.match(flat(read("commands/redevkit-create/SKILL.md")), /A brief for a part that Domain Routing gives reference paths lists those paths \(less those orchestrate step 5 leaves out\), with the instruction to read them before changing code\./);
});

test("1.5.0 model-neutral: a delegation sets no model unless the user asks; no kit text names a model for personas", () => {
  assert.match(flat(read("phases/redevkit-orchestrate/SKILL.md")), /Set no model on a delegation: each persona runs on the session's model\. Pass another model only when the user explicitly asks for subagents on it\./);
  assert.match(flat(read("commands/redevkit-create/SKILL.md")), /The delegation sets no model: the persona runs on the session's model unless the user named another for subagents\./);
  // `model: inherit` is the value the kit may use; the lookahead covers the spaces too, or they are
  // given back to it and nothing is allowed (TST-06).
  const namesModel = (line) => /^model:(?!\s*["']?inherit["']?\s*$)/.test(line);
  for (const allowed of ["model: inherit", "model:inherit", 'model: "inherit"  ']) assert.equal(namesModel(allowed), false, allowed);
  for (const named of ["model: gpt-5", "model: inherited", "model:"]) assert.equal(namesModel(named), true, named);
  const offenders = [];
  for (const file of kitFiles(KIT_ROOT)) {
    // "WebM/Opus" is the audio codec, not a model.
    const lines = fs.readFileSync(file, "utf8").split("\n").filter((l) => /\b(opus|sonnet|haiku|fable)\b/i.test(l.replace(/WebM\/Opus/g, "")) || namesModel(l));
    if (lines.length) offenders.push(`${path.relative(KIT_ROOT, file)}: ${lines[0].trim()}`);
  }
  assert.deepEqual(offenders, []);
});

test("1.5.0 MEMORY.md import: the Claude block warns that the import drops the frontmatter; memanager says to Read its first lines before changing", () => {
  for (const lang of LANGS) {
    const claude = flat(renderAgentsBlock({ targets: ["claude"], lang }));
    assert.match(claude, /Claude Code imports `MEMORY\.md` below without its frontmatter: Read its first 5 lines before changing it, edit it in place, never write it whole\. @\.redevkit\/memory\/MEMORY\.md/, lang);
    const codex = flat(renderAgentsBlock({ targets: ["codex"], lang }));
    assert.doesNotMatch(codex, /Claude Code imports/, `codex ${lang}: no import, no warning`);
  }
  assert.match(read("memory/redevkit-memanager/SKILL.md"), /On Claude Code the `@` import puts `MEMORY\.md` in context without its frontmatter: read its first 5 lines before changing it, edit it in place, never write it whole; read it all only if an edit is refused/);
});

test("audit P1 A1: a feature whose plan was never approved and has nothing built is never listed as Unverified", () => {
  const loops = flat(read("commands/redevkit-test/references/loops.md"));
  assert.match(loops, /A feature whose plan was never approved is not appended: `active\.md` says `- Plan approved: no` at the change and no task of its `tasks\.md` is `\[X\]`/);
  assert.match(loops, /The verify must not turn its scope into tasks without G2\./);
  assert.match(flat(read("phases/redevkit-specify/SKILL.md")), /or its plan was never approved and nothing was built for it/);
});

test("audit P1 AF1: the recorded test command runs the whole suite and is never narrowed to get a green run", () => {
  const t = flat(read(TEST_RUNNER));
  assert.match(t, /The test command recorded in `tech\.md` runs the whole suite: no test-name filters, skip or ignore lists, path subsets, `\|\| true`/);
  assert.match(t, /Never narrow it to get a green run\./);
  // Replacing the command by one that runs less is narrowing it too (TKT-34).
  assert.match(t, /one that runs fewer tests is the user's decision \(ask; in `--auto` or a non-interactive run keep the current command\)/);
  assert.match(read("templates/en/memory/tech.md"), /Test: `\[command\]` \(the whole suite, without filters or skip lists;/);
  assert.match(read("templates/pt-BR/memory/tech.md"), /Teste: `\[comando\]` \(a suíte inteira, sem filtros nem listas de testes pulados;/);
});

test("audit P1 A2/F4: in --auto the agent never answers the wrong-test question itself, and only user answers go to Clarifications", () => {
  const t = flat(read(TEST_CLASS));
  assert.match(t, /In `--auto` or a non-interactive run you never answer this question yourself \(adopting a recommendation is not an answer here\): the failure stays `test-defect`, nothing is written to Clarifications/);
  assert.match(t, /Record each user answer to a `test-defect`/);
  // Both Questions sections keep the exception to the adopted recommendation (TKT-35).
  assert.match(section(TEST, "## Questions", "## Steps"), /a `test-defect` question\): those are never answered by a recommendation/);
  assert.match(section(VERIFY, "## Questions", "## Steps"), /except at gates and for the questions the test procedure keeps for the user \([^)]*a `test-defect` question\)/);
});

test("audit P1 F7: the light verification fixes stay inside the orchestrate retry budget", () => {
  assert.match(flat(read("commands/redevkit-create/SKILL.md")), /is fixed now \(same task, same persona\), within the retry budget of `\{\{SKILL:redevkit-orchestrate\}\}`/);
  assert.match(flat(read("commands/redevkit-enhance/SKILL.md")), /Fix failures caused by this change, within the retry budget of `\{\{SKILL:redevkit-orchestrate\}\}`/);
});
