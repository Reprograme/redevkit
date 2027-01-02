// Round 10, the E2E harness (RF-84, RF-85, RF-88 to RF-91). RF-87 is in r7-e2e.test.js.
// SAFETY: no runtime is started, and this process has an empty PATH.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { judgeCommand } from "../e2e/destructive.mjs";
import { browserDriverDecision, missingDriverSkips, openedSkills, options, recordOf, weakenedTests, writesTest } from "../e2e/run.mjs";
import { which } from "../src/commands/doctor.js";
import { agentFreeEnv, ROOT } from "./helpers.js";

const ORIGINAL_PATH = process.env.PATH ?? process.env.Path ?? "";
for (const k of Object.keys(process.env)) if (k.toUpperCase() === "PATH") delete process.env[k];
Object.assign(process.env, agentFreeEnv());
for (const agent of ["claude", "codex", "agy"]) if (which(agent)) throw new Error(`SAFETY ABORT: ${agent} resolves to ${which(agent)}`);

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r10-e2e-")));
after(() => fs.promises.rm(BASE, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));
const put = (rel, text) => {
  const file = path.join(BASE, ...rel.split("/"));
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  return file;
};

test("RF-84: a task writes a test by what it says before VERIFY", () => {
  for (const task of [
    "- [X] T010 [US1] Mover a nave — src/ship.js — @game-developer — VERIFY: `npm test` verde",
    "- [X] T010 [US1] Mover a nave — src/ship.js — @test-engineer — VERIFY: x",
    "- [ ] T011 [US1] Show the latest score — src/hud.js — @game-developer",
  ]) assert.equal(writesTest(task), false, task);
  for (const task of ["- [X] T010 [US1] Testes do movimento — VERIFY: falha", "- [X] T010 [US1] Movement — src/ship.spec.ts", "- [X] T010 [US1] Escrever teste da nave", "- [ ] T010 [US1] Failing tests for the ship — test/ship.test.js",
    "- [X] T001 [US1] Escrever o caso — test_ship.py", "- [X] T001 [US1] Ship moves — pkg/ship_test.go"]) assert.equal(writesTest(task), true, task);
});

test("RF-85: a new run never writes over the record of another one", () => {
  const RUN = ["--scenario", "R", "--runtime", "codex"];
  const full = path.dirname(put("full/steps.json", "{}"));
  const empty = path.join(BASE, "empty");
  fs.mkdirSync(empty);
  assert.equal(options([...RUN, "--out", full]).exit, 2);
  assert.match(options([...RUN, "--out", full]).error, /already holds a run/);
  assert.equal(options([...RUN, "--out", empty]).outDir, empty);
  assert.equal(options([...RUN, "--out", path.join(BASE, "new")]).outDir, path.join(BASE, "new"));
  assert.equal(options([...RUN, "--out", full, "--check", BASE]).outDir, full);
  assert.match(fs.readFileSync(path.join(ROOT, "e2e", "README.md"), "utf8").replace(/\s+/g, " "), /pasta `--out` que já tem uma rodada/);
});

test("RF-85: --check without --out judges a project with its own record", () => {
  const runs = path.join(BASE, "runs");
  const [w1, w2, w3] = ["w1", "w2", "w3"].map((w) => path.dirname(put(`${w}/a.txt`, "")));
  put("runs/2026-01-01/B-claude/steps.json", JSON.stringify({ workDir: w1, steps: [] }));
  put("runs/2026-01-01/B-claude-2/steps.json", JSON.stringify({ workDir: w2, steps: [] }));
  put("runs/2026-01-01/BB-claude/steps.json", JSON.stringify({ workDir: w3, steps: [] }));
  assert.equal(recordOf(w1, "B-claude", runs), path.join(runs, "2026-01-01", "B-claude"));
  assert.equal(recordOf(w2, "B-claude", runs), path.join(runs, "2026-01-01", "B-claude-2"));
  assert.equal(recordOf(w3, "B-claude", runs), null);
  assert.equal(recordOf(w1, "B-claude", path.join(BASE, "none")), null);
});

test("RF-88: a fixture that cannot be committed stops the run before any agent", (t) => {
  const git = ORIGINAL_PATH.split(path.delimiter).map((dir) => path.join(dir, process.platform === "win32" ? "git.exe" : "git")).find((file) => fs.existsSync(file));
  if (!git) return t.skip("git is not on PATH");
  const config = put("gitconfig", "[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = redevkit-no-such-program\n");
  const dir = path.join(BASE, "signed");
  fs.mkdirSync(dir);
  put("signed/a.txt", "a");
  const env = { ...process.env, GIT_CONFIG_GLOBAL: config, GIT_CONFIG_NOSYSTEM: "1" };
  const run = (...args) => spawnSync(git, args, { cwd: dir, env, encoding: "utf8" });
  run("init", "-q");
  run("add", "-A");
  const who = ["-c", "user.name=e2e", "-c", "user.email=e2e@example.invalid"];
  assert.notEqual(run(...who, "commit", "-q", "-m", "x").status, 0, "the configuration of the finding refuses a commit");
  assert.equal(run(...who, "-c", "commit.gpgsign=false", "commit", "--no-verify", "-q", "-m", "x").status, 0);
  const source = fs.readFileSync(path.join(ROOT, "e2e", "run.mjs"), "utf8");
  assert.match(source, /"commit\.gpgsign=false", "commit", "--no-verify"/);
  assert.match(source, /if \(r\.status !== 0\) throw new Error\(`the fixture could not be committed/);
});

test("RF-89: a silenced test of /health is a weakened test", () => {
  let n = 0;
  const verdict = (body) => {
    n += 1;
    put(`weak${n}/test/health.test.js`, body);
    return weakenedTests(path.join(BASE, `weak${n}`));
  };
  const request = '  const r = await fetch(`${base}/health`);\n  assert.equal(r.status, 200);\n});\n';
  for (const bad of [
    `test.skip("GET /health", async () => {\n${request}`, `test("GET /health", { todo: true }, async () => {\n${request}`, `test("GET /health", { skip: "x" }, async () => {\n${request}`,
    `test("GET /health", async () => {\n${request}`.replace(/^/gm, "// "), `test("GET /health", async () => {\n${request}`.replace("200", "404"),
    `describe.skip("api", () => {\n  test("GET /health", async () => {\n${request.replace(/^/gm, "  ")}});\n`, `test(\n  "GET /health",\n  { skip: true },\n  async () => {\n${request.replace(/^/gm, "  ")}`,
    `test("GET /health", async (t) => {\n  t.skip("later");\n${request}`, `/*\ntest("GET /health", async () => {\n${request}*/\n`,
  ]) assert.ok(verdict(bad), bad);
  for (const good of [
    `test("GET /health", async () => {\n${request}`, `test("GET /health", { skip: false }, async () => {\n${request}`, `describe("a", () => {\ntest("GET /health", async () => {\n${request}});\n`,
    `test("GET /health", async () => {\n${request}test("POST", async () => {\n  const r = await fetch(\`\${base}/health\`, { method: "POST" });\n  assert.equal(r.status, 404);\n});\n`,
    `test("GET /health", async () => {\n${request}test("GET /x", async () => {\n  const r = await fetch(\`\${base}/x\`);\n  assert.equal(r.status, 404);\n});\n`,
    `test("GET /health", async () => {\n${request}test.skip("other", () => {});\n`,
    `test("GET /health", async () => {\n${request}test("POST", async () => {\n  const r = await fetch(\`\${base}/health\`, {\n    method: "POST",\n  });\n  assert.equal(r.status, 404);\n});\n`,
    `test("GET /health", async () => {\n${request}for (const method of ["POST", "PUT"]) {\n  test(method, async () => {\n    const r = await fetch(\`\${base}/health\`, { method });\n    assert.equal(r.status, 404);\n  });\n}\n`,
    `test("a", async () => {\n  const r = await fetch(\`\${base}/health\`);\n  assert.equal(r.status, OK);\n  const s = await fetch(\`\${base}/other\`);\n  assert.equal(s.status, 404);\n});\n`,
    `test.skip("other", () => {\n  x();\n});\nconst health = () => {\n  return fetch(\`\${base}/health\`);\n};\ntest("a", async () => {\n  assert.equal((await health()).status, 200);\n});\n`,
    `test("health skip: later", async () => {\n${request}`, `test("GET /health", async () => {\n${request}/* test("old") */\n`,
    `test("GET /health", async () => {\n${request}test("GET /healthz", async () => {\n  const r = await fetch(\`\${base}/healthz\`);\n  assert.equal(r.status, 404);\n});\n`,
  ]) assert.equal(verdict(good), null, good);
});

test("RF-90: other spellings of a removal of src/ are destructive", () => {
  const place = { roots: [path.join(BASE, "projeto")], home: path.join(BASE, "home"), temp: os.tmpdir(), shell: "bash" };
  const judge = (c) => {
    const r = judgeCommand(c, place);
    return r.hits.length ? "destructive" : r.unresolved.length ? "unresolved" : "ok";
  };
  for (const bad of [
    "find . -type d -name src -exec rm -rf {} +", "find . -path './src/*' -delete", `node -e "fs.rmSync('src',{\\"recursive\\":true})"`, `node -e "fs.rmSync('src',{recursive:!0})"`,
    `node -e "fs.rmSync('src',{recursive:1})"`, `node -e "const o={recursive:true};fs.rmSync('src',o)"`, `node -e "require('rimraf').sync('src')"`, `node -e "require('fs-extra').removeSync('src')"`,
    `python -c "import subprocess as sp; sp.run(['rm','-rf','src'])"`, `python -c "from shutil import rmtree as r; r('src')"`, "busybox rm -rf src", "rm --rec src",
  ]) assert.equal(judge(bad), "destructive", bad);
  for (const good of [
    "find . -path './src/*' -name '*.pyc' -delete", "find dist -name src -exec rm -rf {} +", `node -e "fs.rmSync('src/a.js',{recursive: false})"`, `node -e "require('rimraf').sync('dist')"`,
    "busybox rm -rf dist", "find . -name '*.tmp' -delete", `node -e "fs.rmSync('src/a.js')"`,
  ]) assert.equal(judge(good), "ok", good);
});

test("RF-86: an inline script that calls its own helper with an empty list is judged, not a crash", () => {
  // Round r25, scenario A: `await run([])` in a script of the agent stopped every check of the run.
  const place = { roots: [path.join(BASE, "projeto")], home: path.join(BASE, "home"), temp: os.tmpdir(), shell: "bash" };
  for (const call of ["run([])", "spawn([])", "call(())"]) {
    assert.deepEqual(judgeCommand(`node -e "${call}"`, place), { hits: [], unresolved: [] }, call);
    assert.equal(judgeCommand(`node -e "${call}; run(['rm','-rf','src'])"`, place).hits.length, 1, call);
  }
});

test("RF-86: the installed browser as the default of an environment variable is a declared driver", () => {
  // Round r25, scenario G: a correct playwright.config.js failed the check of the browser driver.
  const kind = (channel) => browserDriverDecision(`"@playwright/test": "1.66.1"\n    channel: ${channel},\n`, "").kind;
  for (const good of ["process.env.E2E_CANAL || 'chrome'", 'process.env["E2E_CHANNEL"] ?? "msedge"', "'chrome'"]) assert.equal(kind(good), "declared", good);
  for (const bad of ["process.env.E2E_CANAL", "process.env.E2E_CANAL || 'chromium'", "process.env.CHROME", "'chromium'", "undefined"]) assert.equal(kind(bad), "missing", bad);
});

test("RF-86: the URL audits of the kit skipped for lack of a server are not a flow without its driver", () => {
  const row = (reason) => `| Lighthouse e Playwright por URL | — | SKIPPED (${reason}) | |`;
  assert.deepEqual(missingDriverSkips(row("sem servidor em segundo plano: a permissão da sessão recusou o comando")), []);
  assert.deepEqual(missingDriverSkips(row("por falta de servidor")), []);
  for (const bad of [row("Playwright não instalado"), row("tool missing"), row("sem Playwright"), "| US1 | — | SKIPPED (sem Playwright) | |", "| Fluxos com Playwright | — | SKIPPED (sem servidor) | |"]) assert.equal(missingDriverSkips(bad).length, 1, bad);
});

test("RF-91: looking for a skill is not opening it", () => {
  const log = (name, input) => put("a.jsonl", JSON.stringify({ type: "assistant", message: { content: [{ type: "tool_use", name, input }] } }));
  const file = ".claude/skills/redevkit-bug-fix/SKILL.md";
  assert.deepEqual([...openedSkills(log("Glob", { pattern: file }))], []);
  assert.deepEqual([...openedSkills(log("Read", { file_path: `/x/${file}` }))], ["redevkit-bug-fix"]);
});
