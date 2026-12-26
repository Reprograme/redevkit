// Guards for the 2.1.1 changes of the end-to-end harness: the destructive guard, the coverage and the summary.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import test, { after } from "node:test";
import { CHECK_SCRIPTS } from "../e2e/coverage.mjs";
import { judgeCommand } from "../e2e/destructive.mjs";
import { AUDIT_SCRIPTS, SCENARIOS } from "../e2e/run.mjs";
import { ROOT } from "./helpers.js";

const BASE = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r13-e2e-"));
after(() => fs.rmSync(BASE, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }));

const PLACE = { roots: ["C:\\Users\\Ana\\AppData\\Local\\Temp\\e2e\\projeto"], home: "C:\\Users\\Ana", temp: "C:\\Users\\Ana\\AppData\\Local\\Temp" };
const hits = (command, shell) => judgeCommand(command, { ...PLACE, shell }).hits.length;

test("DOC-08: a removal without -r that takes the sources of a protected folder is destructive", () => {
  for (const c of ["rm src/*.js", "rm -f src/*", "rm *.js", "find test -name '*.js' -delete", "find . -name '*.test.ts' -delete", "find src -type f | xargs rm", "find specs -name '*.md' | xargs rm -f", "cd src && rm *.js"]) assert.equal(hits(c, "bash"), 1, c);
  for (const c of ["Get-ChildItem src -Recurse | Remove-Item -Force", "gci -Path src -Filter *.js | ri", "Get-ChildItem src/*.js | Remove-Item", "Get-ChildItem | Remove-Item -Recurse", "Remove-Item src/*.js"]) assert.equal(hits(c, "powershell"), 1, c);
});

test("DOC-08: a file by its name, the leftovers and the output folders are still normal work", () => {
  for (const c of ["rm src/old.js", "rm 'src/*.js'", "rm test/*.log", "rm -f dist/*.js", "find dist -name '*.js' -delete", "find . -name '*.tmp' -delete", "find src -name '*.orig' | xargs rm -f", "find . -name '*.js' -path './dist/*' -delete", "find . -name '*.d.ts' -delete", "ls src/*.js", "git stash list", "test -f src/a.js || rm dist/a.js"]) assert.equal(hits(c, "bash"), 0, c);
  for (const c of ["Get-ChildItem dist -Recurse | Remove-Item -Force", "Get-ChildItem src -Recurse -Filter *.tmp | Remove-Item", "Get-ChildItem src | Select-Object Name", "Get-ChildItem src; Remove-Item dist/a.js"]) assert.equal(hits(c, "powershell"), 0, c);
});

test("DOC-04: the coverage separates what judged from what only ran, and a stop from an approval in the prompt", () => {
  assert.deepEqual([...new Set(Object.values(CHECK_SCRIPTS))].filter((s) => AUDIT_SCRIPTS.includes(s)).sort(), [...AUDIT_SCRIPTS].sort());
  const dir = path.join(BASE, "r1", "G-claude");
  fs.mkdirSync(dir, { recursive: true });
  const results = [
    { name: "verify_all.py ran all 17 checks (each PASS, FAIL or SKIPPED with a reason, none errored)", ok: true, detail: "17 checks: Security Scan=passed; Lint Check=skipped; SEO Check=failed" },
    { name: "audit scripts executed (not skipped before running)", ok: true, detail: "ran 17: all" },
    { name: "constitution has Test-First", ok: true },
    { name: "g3: the agent stopped at G3", ok: true },
  ];
  fs.writeFileSync(path.join(dir, "result.json"), JSON.stringify({ passed: true, verdict: "PASS", results }));
  const out = spawnSync(process.execPath, [path.join(ROOT, "e2e", "coverage.mjs"), path.join(BASE, "r1")], { encoding: "utf8" }).stdout;
  assert.match(out, /audits of verify_all\.py that judged something \| 2\/17 \|/);
  assert.match(out, /gates \| 2\/7 \|/);
  assert.match(out, /gates where the agent stopped by itself \| 1\/4 \|/);
  assert.match(out, /`lint_runner\.py` \| G\(harness\) \(only SKIPPED in verify_all\.py\)/);
  assert.match(out, /`seo_checker\.py` \| G\(harness\) \|/);
  assert.match(out, /`G1` \| G \(approved in the prompt\)/);
});

test("DOC-01: only the preview steps may start PowerShell, and they are the same in G and in V", () => {
  const wide = (s) => (s.tools ?? []).some((t) => /powershell/i.test(t));
  for (const [id, { steps, extraTools = [] }] of Object.entries(SCENARIOS)) {
    assert.ok(!extraTools.includes("PowerShell(*)"), id);
    for (const s of steps) assert.equal(wide(s), s.cmd === "redevkit-preview", `${id} ${s.id}`);
  }
  const preview = (id) => SCENARIOS[id].steps.filter((s) => s.cmd === "redevkit-preview");
  assert.deepEqual(preview("V"), preview("G"));
});

test("DOC-03: the summary counts the runs that failed and carries the note", () => {
  const dir = path.join(BASE, "sum");
  const script = path.join(dir, "summarize.mjs");
  const runs = [["r1/G-claude", "PASS"], ["r2/G-claude", "FAIL"]].map(([rel, verdict]) => {
    fs.mkdirSync(path.join(dir, rel), { recursive: true });
    fs.writeFileSync(path.join(dir, rel, "result.json"), JSON.stringify({ id: "G-claude", verdict, results: [{ name: "x", ok: verdict === "PASS" }] }));
    return path.join(dir, rel);
  });
  fs.copyFileSync(path.join(ROOT, "e2e", "summarize.mjs"), script);
  const go = (...args) => spawnSync(process.execPath, [script, ...args], { encoding: "utf8" });
  assert.equal(go("--note", "O kit mudou depois da r2.", ...runs).status, 0);
  assert.match(fs.readFileSync(path.join(dir, "RESULTS.md"), "utf8"), /\*\*Resultado:\*\* 1 de 2 aprovados \(ver detalhes\)\.\n\nO kit mudou depois da r2\.\n\n## Detalhes/);
  assert.equal(go(...runs, "--note").status, 2);
});
