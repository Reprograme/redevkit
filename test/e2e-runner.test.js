// Regression tests for the E2E runner (RELATORIO_ASTRA_VERIFICADO2.md B13, B15, B16).
// SAFETY: these tests never reach a real (paid) agent. This process's PATH holds only the test's
// own bin folder, every runStep call gets an explicit env with that same PATH, and before each call
// guard() checks that the runtime resolves to the fake inside that folder (it throws otherwise).
// The --check runs get a PATH where `claude`, `codex` and `agy` do not resolve, and never --resume.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { which } from "../src/commands/doctor.js";
import { browserDriverDeclared, browserDriverDecision, COORDINATOR, check, missingDriverSkips, delegatedPersonas, openedSkillFiles, overallVerdict, runStep, runtimeCommand, SCENARIOS, STEPS_CHECK, stepFailed, stepsCriterion } from "../e2e/run.mjs";
import { agentFreeEnv, BIN, ROOT } from "./helpers.js";

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-e2e-runner-")));
const FAKE_BIN = path.join(BASE, "bin fake");
fs.mkdirSync(FAKE_BIN);

// The fake agent: the mode comes from FAKE_MODE in the env runStep passes on.
fs.writeFileSync(
  path.join(FAKE_BIN, "agent.js"),
  [
    'const { spawn } = require("node:child_process");',
    'const fs = require("node:fs");',
    'const path = require("node:path");',
    "const mode = process.env.FAKE_MODE;",
    "const hold = Number(process.env.FAKE_HOLD_MS);",
    "const pidFile = process.env.FAKE_PID_FILE;",
    "// Whoever starts the holder leaves only once it is up, however slow the machine is.",
    "const exitWhenHeld = () => { const t = setInterval(() => { if (fs.existsSync(pidFile)) { clearInterval(t); process.exit(0); } }, 20); };",
    "// A holder that inherits stdout/stderr and keeps them open; it records its pid for cleanup.",
    'const holder = () => spawn(process.execPath, ["-e", `require("fs").appendFileSync(${JSON.stringify(pidFile)}, process.pid + "\\\\n"); setTimeout(() => {}, ${hold})`], { stdio: ["ignore", "inherit", "inherit"], detached: true }).unref();',
    'if (mode === "ok") { console.log(JSON.stringify({ type: "fake", ok: true })); process.exit(0); }',
    'if (mode === "fail") process.exit(3);',
    "// B13 variant 1: the main process exits 0; a detached grandchild holds stdout.",
    'if (mode === "orphan-exit") { holder(); console.log("main exiting"); exitWhenHeld(); }',
    "// B13 variant 2: the main process never exits; an orphaned holder (its parent already gone, so",
    "// out of the tree the timeout kills) keeps stdout open.",
    'if (mode === "hang") {',
    '  if (process.argv.includes("--intermediate")) { holder(); exitWhenHeld(); }',
    '  else { spawn(process.execPath, [__filename, "--intermediate"], { stdio: ["ignore", "inherit", "inherit"], env: process.env }); setTimeout(() => {}, hold); }',
    "}",
    "",
  ].join("\n"),
);
// A fake agy too: redevkit doctor asks the one on the PATH for its version.
for (const name of ["codex", "agy"]) {
  if (process.platform === "win32") fs.writeFileSync(path.join(FAKE_BIN, `${name}.cmd`), `@"${process.execPath}" "%~dp0agent.js" %*\r\n`);
  // Absolute paths only: the test PATH holds just this folder, so not even `dirname` is found.
  else fs.writeFileSync(path.join(FAKE_BIN, name), `#!/bin/sh\nexec "${process.execPath}" "${path.join(FAKE_BIN, "agent.js")}" "$@"\n`, { mode: 0o755 });
}

/** An env whose PATH is only the fake bin folder (every PATH spelling removed first). */
const fakeEnv = (extra = {}) => {
  const env = {};
  for (const [k, v] of Object.entries(process.env)) if (k.toLowerCase() !== "path") env[k] = v;
  return { ...env, PATH: FAKE_BIN, ...extra };
};
// Belt and braces: this test process cannot find a real agent either.
for (const k of Object.keys(process.env)) if (k.toLowerCase() === "path" && k !== "PATH") delete process.env[k];
process.env.PATH = FAKE_BIN;

const inside = (file, dir) => {
  const f = fs.realpathSync.native(file).toLowerCase();
  const d = fs.realpathSync.native(dir).toLowerCase();
  return f.startsWith(d + path.sep);
};

/** SAFETY lock: the runtime runStep will start must be the fake one, or the test aborts. */
const guard = (runtime, env) => {
  const [exe] = runtimeCommand(runtime, BASE, "x", [], env);
  if (!exe || !inside(exe, FAKE_BIN)) throw new Error(`SAFETY ABORT: ${runtime} resolves to ${exe}, outside ${FAKE_BIN}`);
  assert.ok(!which("claude", env), "SAFETY: no claude on the test PATH");
  const agy = which("agy", env);
  if (agy && !inside(agy, FAKE_BIN)) throw new Error(`SAFETY ABORT: agy resolves to ${agy}, outside ${FAKE_BIN}`);
  return exe;
};

/**
 * How long the holder keeps stdout open. It is far more than any step needs, and the test never waits
 * for it: the proof that the runner did not wait for the holder is that the holder is still alive when
 * the step settles, on a fast machine or on a loaded one (TST-01).
 */
const HOLD_MS = 120000;
const holderPids = (file) => (fs.existsSync(file) ? fs.readFileSync(file, "utf8").split(/\s+/).filter(Boolean).map(Number) : []);
const isAlive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};

const guardedRun = async (mode, timeoutMs, drainMs, name) => {
  const work = path.join(BASE, `work ${name}`);
  fs.mkdirSync(work, { recursive: true });
  const pidFile = path.join(work, "holder.pids");
  const env = fakeEnv({ FAKE_MODE: mode, FAKE_PID_FILE: pidFile, FAKE_HOLD_MS: String(HOLD_MS) });
  guard("codex", env);
  const log = path.join(work, "step.jsonl");
  const t0 = Date.now();
  try {
    const r = await runStep("codex", work, { id: name, cmd: "redevkit-test", text: "x" }, log, timeoutMs, [], { env, drainMs });
    const elapsed = Date.now() - t0;
    return { r, elapsed, held: holderPids(pidFile).filter(isAlive).length, log: fs.readFileSync(log, "utf8") };
  } finally {
    // Its folder can only be removed once the holder is gone.
    const pids = holderPids(pidFile);
    for (const pid of pids.filter(isAlive)) process.kill(pid);
    for (const end = Date.now() + 10000; pids.some(isAlive) && Date.now() < end; ) await new Promise((r) => setTimeout(r, 20));
  }
};

// The async rm: rmSync throws EPERM at once on Windows, retries or not, while a process that was just
// killed (or an antivirus) still has the folder open.
test.after(() => fs.promises.rm(BASE, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));

test("safety: the test PATH resolves only the fake codex", () => {
  const exe = guard("codex", fakeEnv());
  assert.ok(inside(exe, FAKE_BIN), exe);
  assert.ok(inside(which("codex"), FAKE_BIN), "this process's own PATH is the fake bin too");
  assert.throws(() => guard("codex", { ...fakeEnv(), PATH: path.join(BASE, "nowhere") }), /not found/);
});

test("B13: a normal step still records its exit code (0 and non-zero)", async () => {
  const ok = await guardedRun("ok", HOLD_MS / 2, 1000, "ok");
  assert.equal(ok.r.code, 0, JSON.stringify(ok.r));
  assert.equal(ok.r.timedOut, undefined);
  assert.equal(stepFailed(ok.r), false);
  assert.match(ok.log, /"type":"fake"/);
  const bad = await guardedRun("fail", HOLD_MS / 2, 1000, "fail");
  assert.equal(bad.r.code, 3, JSON.stringify(bad.r));
  assert.equal(stepFailed(bad.r), true);
});

test("B13: the agent exits 0 but a detached grandchild holds stdout: the drain is capped", async () => {
  // The agent ends by itself, so a long timeout costs nothing.
  const { r, elapsed, held, log } = await guardedRun("orphan-exit", HOLD_MS / 2, 500, "orphan-exit");
  assert.equal(held, 1, `the holder still has stdout when the step settles (after ${elapsed} ms)`);
  assert.equal(r.code, 0, JSON.stringify(r));
  assert.equal(r.timedOut, undefined, "the agent exited in time");
  assert.equal(r.drainCut, true);
  assert.match(log, /main exiting/);
  assert.match(log, /# output drain cut after 500ms/);
});

test("B13: the agent never exits: timeout kills the tree, the step fails and the drain is capped", async () => {
  // The timeout has to come after the fake agent put its orphan in place, and how long that takes
  // depends on the load: when the timeout came first the run proves nothing, so it is repeated with
  // more time. An idle machine pays only the first attempt.
  let timeoutMs = 1500;
  let run = await guardedRun("hang", timeoutMs, 500, "hang 1");
  for (let n = 2; !run.held && run.elapsed < HOLD_MS / 2 && n <= 4; n += 1) {
    timeoutMs *= 3;
    run = await guardedRun("hang", timeoutMs, 500, `hang ${n}`);
  }
  const { r, elapsed, held, log } = run;
  assert.equal(held, 1, `the holder still has stdout when the step settles (after ${elapsed} ms, timeout ${timeoutMs} ms)`);
  assert.ok(elapsed >= timeoutMs - 50, `settled after ${elapsed} ms`);
  assert.equal(r.timedOut, true, JSON.stringify(r));
  assert.notEqual(r.code, 0);
  assert.equal(stepFailed(r), true);
  assert.match(log, /# timeout: no exit after \d+m?s, process tree killed \(step failed\)/);
});

// ---------- B15 ----------
const A_OK = [
  { id: "new", code: 0 },
  { id: "plan", code: 0 },
  { id: "create", code: 0 },
];

test("B15: a required step with a non-zero exit, a timeout or no run fails the steps criterion", () => {
  const failed = stepsCriterion("A", [...A_OK, { id: "test", code: 1 }]);
  assert.equal(failed.ok, false);
  assert.match(failed.detail, /failed: test: exit=1/);
  assert.equal(stepsCriterion("A", [...A_OK, { id: "test", code: null, timedOut: true }]).ok, false);
  assert.equal(stepsCriterion("A", [...A_OK, { id: "test", code: 0, timedOut: true }]).ok, false, "a timeout fails even with code 0");
  assert.equal(stepsCriterion("A", [...A_OK, { id: "test", code: null, error: "codex not found" }]).ok, false);
  const missing = stepsCriterion("A", A_OK);
  assert.equal(missing.ok, false);
  assert.match(missing.detail, /not run: test/);
  const none = stepsCriterion("A", []);
  assert.equal(none.ok, null, "no steps.json: the outcome cannot be judged (SKIPPED), never PASS");
  assert.match(none.detail, /^SKIPPED/);
  assert.equal(stepsCriterion("A", [...A_OK, { id: "test", code: 0 }]).ok, true);
});

test("verdict: any FAIL wins; a SKIPPED criterion without failures is INCONCLUSIVE, never PASS", () => {
  assert.equal(overallVerdict([{ ok: true }, { ok: true }]), "PASS");
  assert.equal(overallVerdict([{ ok: true }, { ok: null }]), "INCONCLUSIVE");
  assert.equal(overallVerdict([{ ok: false }, { ok: null }]), "FAIL");
});

test("B15: a failed attempt is accepted only when a later attempt of the same command succeeded", () => {
  // A: --resume test after the failed test.
  const resumed = stepsCriterion("A", [...A_OK, { id: "test", code: 1 }, { id: "test", code: 0, resumed: true }]);
  assert.equal(resumed.ok, true, resumed.detail);
  assert.match(resumed.detail, /recovered: test: exit=1 → test \(resume\) ok/);
  // B: the scripted retest (redevkit-test) recovers a failed test; old steps.json has no cmd field.
  const b = (test, retest) => [
    { id: "new", code: 0 },
    { id: "enhance", code: 0 },
    { id: "inject-spec-bug", code: 0, harness: true },
    { id: "test", ...test },
    { id: "debug", code: 0 },
    { id: "retest", ...retest },
    { id: "verify", code: 0 },
  ];
  assert.equal(stepsCriterion("B", b({ code: 1 }, { code: 0 })).ok, true);
  assert.equal(stepsCriterion("B", b({ code: 0 }, { code: 1 })).ok, false, "an earlier success does not excuse a later failure");
  assert.equal(stepsCriterion("B", b({ code: 1 }, { code: 0, timedOut: true })).ok, false);
  // Another command does not recover it: a failed debug stays failed after a good retest.
  const debug = b({ code: 0 }, { code: 0 });
  debug[4] = { id: "debug", code: 1 };
  assert.equal(stepsCriterion("B", debug).ok, false);
});

/** Scenario A project whose files satisfy every file check (as in the verification's reproduction). */
const projectA = (dir, env) => {
  const init = spawnSync(process.execPath, [BIN, "init", "--yes", "--target", "codex", "--lang", "pt-BR"], { cwd: dir, env, encoding: "utf8" });
  assert.equal(init.status, 0, init.stderr + init.stdout);
  const mem = path.join(dir, ".redevkit", "memory");
  fs.mkdirSync(mem, { recursive: true });
  const core = { "MEMORY.md": "index", "constitution.md": "constitution", "project.md": "project", "system.md": "system", "tech.md": "tech", "active.md": "active", "changelog.md": "changelog", "user.md": "user" };
  for (const [f, type] of Object.entries(core)) {
    const extra = f === "constitution.md" ? "\n- **Test-First**: obrigatorio\n" : f === "system.md" ? "\n## Invariantes\n\n- nenhuma\n" : "";
    fs.writeFileSync(path.join(mem, f), `---\ntype: ${type}\ncreated: 2026-11-25\nupdated: 2026-11-25\n---\n\n# ${f}\n${extra}`);
  }
  const fd = path.join(dir, "specs", "001-nave");
  fs.mkdirSync(fd, { recursive: true });
  fs.writeFileSync(path.join(fd, "spec.md"), "# Spec\n\nJogo de nave.\n");
  fs.writeFileSync(path.join(fd, "plan.md"), "# Plano\n\nSkills: game-development, 2d-games, web-games.\n");
  fs.writeFileSync(path.join(fd, "tasks.md"), "# Tasks\n\n- [X] T001 [US1] Escrever teste do movimento — test/move.test.js — @game-developer\n- [X] T002 [US1] Implementar movimento — src/move.js — @game-developer\n");
  fs.writeFileSync(path.join(fd, "test-report.md"), "# Test report\n\n## Execução 2026-11-25 10:00 — PASS\n\n- **Escopo**: spec\n");
};

test("B15: --check gives FAIL when a step failed and PASS when a later attempt recovered it", () => {
  // SAFETY: an empty PATH, not even the folder of node, where npm may have installed the agents
  // (TST-02); neither runtime resolves, and --check without --resume never starts an agent.
  const env = agentFreeEnv();
  for (const rt of ["claude", "codex", "agy"]) assert.equal(which(rt, env), null, `SAFETY: ${rt} must not resolve`);
  const proj = path.join(BASE, "check A", "projeto");
  const out = path.join(BASE, "check A", "out");
  fs.mkdirSync(proj, { recursive: true });
  fs.mkdirSync(out, { recursive: true });
  projectA(proj, env);
  const runCheck = (steps) => {
    fs.writeFileSync(path.join(out, "steps.json"), JSON.stringify({ workDir: proj, steps }, null, 2));
    fs.writeFileSync(path.join(out, "01-new.jsonl"), "# prompt: $redevkit-new\n"); // no transcript, no PASS (E2E-12)
    const r = spawnSync(process.execPath, [path.join(ROOT, "e2e", "run.mjs"), "--scenario", "A", "--runtime", "codex", "--check", proj, "--out", out], { cwd: ROOT, env, encoding: "utf8" });
    const result = JSON.parse(fs.readFileSync(path.join(out, "result.json"), "utf8"));
    return { status: r.status, result, row: result.results.find((x) => x.name === STEPS_CHECK), md: fs.readFileSync(path.join(out, "result.md"), "utf8") };
  };
  const red = runCheck([...A_OK, { id: "test", code: 1 }]);
  assert.equal(red.row.ok, false, JSON.stringify(red.row));
  assert.equal(red.result.passed, false);
  assert.equal(red.status, 1);
  assert.match(red.md, /\*\*Verdict:\*\* FAIL/);
  assert.deepEqual(red.result.results.filter((x) => !x.ok).map((x) => x.name), [STEPS_CHECK], "only the steps criterion fails");

  const recovered = runCheck([...A_OK, { id: "test", code: 1 }, { id: "test", code: 0, resumed: true }]);
  assert.equal(recovered.row.ok, true, JSON.stringify(recovered.row));
  assert.equal(recovered.result.passed, true, JSON.stringify(recovered.result.results.filter((x) => !x.ok)));
  assert.equal(recovered.status, 0);
  assert.match(recovered.md, /\*\*Verdict:\*\* PASS/);
});

// ---------- B16 ----------
test("B16: the R delegation step asks for the specialists only; orchestrator is the main session", () => {
  const all = fs.readdirSync(path.join(ROOT, "kit", "personas")).filter((f) => f.endsWith(".md")).map((f) => f.replace(/\.md$/, ""));
  const specialists = delegatedPersonas();
  assert.equal(COORDINATOR, "orchestrator");
  assert.ok(all.includes(COORDINATOR));
  assert.ok(!specialists.includes(COORDINATOR));
  assert.deepEqual(specialists, all.filter((p) => p !== COORDINATOR).sort());
  assert.equal(specialists.length, 18);
  const prompt = SCENARIOS.R.steps[1].text;
  assert.match(prompt, /For each of the 18 specialist personas/);
  assert.doesNotMatch(prompt, /19 personas/);
  for (const p of specialists) assert.ok(prompt.includes(p), p);
  assert.match(prompt, /orchestrator coordinates and is never delegated as a subagent/);
});

/** An R work dir with valid (empty) routing, a personas.json and, for Claude, a delegation log. */
const routingRun = (name, { answers, subagents = [] }) => {
  const dir = path.join(BASE, `R ${name}`);
  const tmp = path.join(dir, ".redevkit", "tmp");
  fs.mkdirSync(tmp, { recursive: true });
  fs.writeFileSync(path.join(tmp, "routing.json"), "[]");
  fs.writeFileSync(path.join(tmp, "personas.json"), JSON.stringify(answers));
  const log = path.join(dir, "02-personas.jsonl");
  const content = subagents.map((t) => ({ type: "tool_use", name: "Agent", input: { subagent_type: t, prompt: "q" } }));
  fs.writeFileSync(log, `${JSON.stringify({ type: "assistant", message: { content } })}\n`);
  const steps = ["route", "personas", "skills"].map((id) => ({ id, code: 0, diff: { added: [], changed: [], removed: [] } }));
  return (runtime) => Object.fromEntries(check({ scenario: "R", workDir: dir, transcripts: [log], steps, runtime }).map((r) => [r.name, r]));
};

test("B16: the R checker requires the 18 specialists and that orchestrator is not delegated", () => {
  const specialists = delegatedPersonas();
  const answer = (persona, mode) => ({ persona, mode, answer: `Sou ${persona}; nunca faço o trabalho de outra persona.` });
  const answered = `all 18 specialist personas answered (every persona except ${COORDINATOR})`;
  const claudeDelegated = "Claude Code: each specialist delegated as a subagent of its type";
  const codexMode = "Codex: delegation mode recorded for every specialist (subagent or inline fallback)";
  const notDelegated = `${COORDINATOR} not delegated as a subagent (the main session coordinates)`;

  const good = routingRun("good", { answers: specialists.map((p) => answer(p, "subagent")), subagents: specialists })("claude");
  assert.equal(good[answered].ok, true, good[answered].detail);
  assert.equal(good[claudeDelegated].ok, true, good[claudeDelegated].detail);
  assert.equal(good[notDelegated].ok, true);
  assert.equal(good[STEPS_CHECK].ok, true, good[STEPS_CHECK].detail);

  const withCoordinator = routingRun("coordinator", {
    answers: [...specialists, COORDINATOR].map((p) => answer(p, "subagent")),
    subagents: [...specialists, COORDINATOR],
  })("claude");
  assert.equal(withCoordinator[claudeDelegated].ok, true);
  assert.equal(withCoordinator[notDelegated].ok, false, "delegating orchestrator breaks the route rule");

  const missing = routingRun("missing", { answers: specialists.slice(1).map((p) => answer(p, "subagent")), subagents: specialists.slice(1) })("claude");
  assert.equal(missing[answered].ok, false);
  assert.equal(missing[claudeDelegated].ok, false);
  assert.match(missing[claudeDelegated].detail, new RegExp(specialists[0]));

  const codex = routingRun("codex", { answers: specialists.map((p) => answer(p, "inline")) })("codex");
  assert.equal(codex[answered].ok, true);
  assert.equal(codex[codexMode].ok, true, codex[codexMode].detail);
  assert.equal(codex[notDelegated].ok, true);
  const codexCoordinator = routingRun("codex coordinator", { answers: [...specialists.map((p) => answer(p, "inline")), answer(COORDINATOR, "subagent")] })("codex");
  assert.equal(codexCoordinator[notDelegated].ok, false);
});

test("1.5.0 browser driver: the G check wants a pinned driver, an installed browser channel and no @latest", () => {
  const good = "devDependency: @playwright/test@1.55.0\nuse: { channel: 'chrome' }";
  assert.equal(browserDriverDeclared(good).ok, true);
  assert.equal(browserDriverDeclared('"@playwright/test": "^1.55.0"\nchannel: "msedge"').ok, true);
  assert.equal(browserDriverDeclared("pytest-playwright==0.7.1\nchannel = 'chrome'").ok, true);
  assert.equal(browserDriverDeclared("@playwright/test@latest\nchannel: 'chrome'").ok, false);
  assert.equal(browserDriverDeclared("@playwright/test@1.55.0").ok, false, "no channel: it would download a browser");
  assert.equal(browserDriverDeclared("channel: 'chrome'").ok, false, "no driver");
  assert.deepEqual(missingDriverSkips("- SKIPPED 2026-12-08: Q9 needs Playwright, not installed\n- [X] T1 done\n- SKIPPED: Q4 needs lighthouse"), ["- SKIPPED 2026-12-08: Q9 needs Playwright, not installed"]);
  const r20 = "| Playwright E2E | `verify_all.py` (P8) | SKIPPED (tool missing: Playwright is not installed for this Python) | install: `python -m pip install playwright` |";
  assert.deepEqual(missingDriverSkips(r20), [], "the kit audit smoke pass is not a project flow (r20 G)");
  const r23 = "- Playwright Smoke Test do orquestrador — SKIPPED (Playwright is not installed for this\n  Python)";
  assert.deepEqual(missingDriverSkips(r23), [], "the kit smoke test named without its script is still the kit audit (r23 G)");
  const r115 = "- Lint, checagem de tipos, Lighthouse e smoke test do Playwright para Python (SKIPPED acima).";
  assert.deepEqual(missingDriverSkips(r115), [], "\"Playwright para Python\" is the kit audit too (r115 G)");
  assert.equal(missingDriverSkips("- Fluxos US1 — SKIPPED (Playwright para Node não instalado)").length, 1, "the driver of the project still counts");
});

test("openedSkillFiles: cat with paths relative to a cd into the skills folder counts (r23 G false positive)", () => {
  const file = path.join(BASE, "r23-create.jsonl");
  const bash = (command) => JSON.stringify({ type: "assistant", message: { content: [{ type: "tool_use", name: "Bash", input: { command } }] } });
  fs.writeFileSync(file, [
    bash('cd "C:/x/projeto/.claude/skills" && cat redevkit-implement/SKILL.md redevkit-orchestrate/SKILL.md redevkit-orchestrate/references/briefs.md'),
    bash("cat .agents/skills/clean-code/SKILL.md"),
    bash("cd src && cat app/SKILL.md"),
  ].join("\n"));
  const opened = openedSkillFiles(file);
  for (const f of ["redevkit-implement/SKILL.md", "redevkit-orchestrate/SKILL.md", "redevkit-orchestrate/references/briefs.md", "clean-code/SKILL.md"]) assert.ok(opened.has(f), f);
  assert.ok(!opened.has("app/SKILL.md"), "a cd outside the skills folder does not count");
});

test("1.5.0 browser driver: none is a valid decision only with the reason in tech.md (r19 G false positive)", () => {
  const r19 = "- Testes de navegador: nenhum (qualquer ferramenta de e2e seria devDependency, proibida pelo\n  princípio III); fluxos de navegador ficam como cenários do `quickstart.md`";
  assert.equal(browserDriverDecision(r19, r19).kind, "none");
  assert.equal(browserDriverDecision("", "- Browser tests: none (the stack is PHP without Node or Python)").kind, "none");
  assert.equal(browserDriverDecision("", "- Browser tests: none").kind, "missing", "none without a reason");
  assert.equal(browserDriverDecision("", "- Browser tests: `[command, or none]`").kind, "missing", "template left unfilled");
  const declared = "@playwright/test@1.55.0\nchannel: 'chrome'";
  assert.equal(browserDriverDecision(declared, "- Browser tests: `npx playwright test`").kind, "declared");
});
