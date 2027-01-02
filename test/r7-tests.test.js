// Tests the 1.5.2 audit found missing (RELATORIO3.md section 11): what the CLI does on Ctrl+C and
// SIGTERM (TST-03), documented commands that no test ran (TST-04), and proof that no test can start the
// agents of the machine (TST-02, TST-09).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { which } from "../src/commands/doctor.js";
import { fetchLatest, runVersion } from "../src/commands/status.js";
import { setLang } from "../src/core/i18n.js";
import { packageVersion } from "../src/core/render.js";
import { agentFreeEnv, BIN, cli, has, read, rm, ROOT, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const init = (dir, ...rest) => ok(["init", "--yes", "--target", "codex", "--lang", "en", ...rest], dir);

// ---------------------------------------------------------------- TST-03: Ctrl+C and SIGTERM

for (const [signal, code] of [["SIGINT", 130], ["SIGTERM", 143]]) {
  test(`TST-03: ${signal} in the middle of a write exits with ${code}, removes the temp file and frees the lock`, () => {
    const dir = tmpProject();
    try {
      write(dir, "file.txt", "before");
      const url = (rel) => JSON.stringify(pathToFileURL(path.join(ROOT, "src", rel)).href);
      const child = `
        import fs from "node:fs";
        import path from "node:path";
        import { installSigint } from ${url("cli.js")};
        import { atomicWrite, pendingTempCount } from ${url("core/fsutil.js")};
        import { acquireLock } from ${url("core/lock.js")};
        installSigint();
        await acquireLock(process.cwd(), { command: "test" });
        // The signal arrives between the temp file and its rename. Windows cannot deliver one to
        // another process, so the child raises the event itself.
        fs.renameSync = (from) => {
          console.log(JSON.stringify({ pending: pendingTempCount(), temp: fs.existsSync(from) }));
          process.emit(${JSON.stringify(signal)});
        };
        atomicWrite(path.join(process.cwd(), "file.txt"), "after");
        console.log("NOT REACHED");
      `;
      const r = spawnSync(process.execPath, ["--input-type=module", "-e", child], { cwd: dir, encoding: "utf8" });
      assert.equal(r.status, code, r.stderr + r.stdout);
      assert.deepEqual(JSON.parse(r.stdout), { pending: 1, temp: true }, "there was a temp file to remove, and nothing ran after the signal");
      assert.deepEqual(treeState(dir), { "file.txt": "before" }, "no temp file and no lock left");
    } finally {
      rm(dir);
    }
  });
}

test("TST-03: the CLI itself installs the handling of both signals", () => {
  const dir = tmpProject();
  try {
    const cliUrl = JSON.stringify(pathToFileURL(path.join(ROOT, "src", "cli.js")).href);
    const child = `
      const { main } = await import(${cliUrl});
      await main(["node", "redevkit", "--version"]);
      console.log(["SIGINT", "SIGTERM"].map((s) => process.listenerCount(s)).join(" "));
    `;
    const r = spawnSync(process.execPath, ["--input-type=module", "-e", child], { cwd: dir, encoding: "utf8" });
    assert.match(r.stdout, /^1 1$/m, r.stderr);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- TST-04: documented and untested

test("TST-04: init <dir> creates a directory that does not exist, parents included; --dry-run does not", () => {
  const dir = tmpProject();
  try {
    const target = "novo projeto/app";
    const dry = ok(["init", target, "--dry-run", "--target", "codex", "--lang", "en"], dir);
    assert.match(dry.stdout, /--dry-run\) .*novo projeto.app/);
    assert.deepEqual(fs.readdirSync(dir), []);
    ok(["init", target, "--yes", "--target", "codex", "--lang", "en"], dir);
    assert.ok(has(dir, `${target}/${MANIFEST}`) && has(dir, `${target}/AGENTS.md`));
    assert.deepEqual(fs.readdirSync(dir), ["novo projeto"], "nothing is written outside the new directory");
  } finally {
    rm(dir);
  }
});

const CHANGED = ".agents/skills/clean-code/SKILL.md";
const INTACT = ".agents/skills/api-patterns/SKILL.md";

test("TST-04: uninstall keeps a managed file the user changed and names it; --force removes it, after a backup", () => {
  const dir = tmpProject();
  try {
    init(dir);
    const mine = `${read(dir, CHANGED)}\nmy own note\n`;
    write(dir, CHANGED, mine);
    const r = ok(["uninstall", "--yes"], dir);
    assert.equal(read(dir, CHANGED), mine);
    assert.ok(r.stdout.includes(`kept (modified): ${CHANGED}`), r.stdout);
    assert.equal(has(dir, INTACT), false);
    assert.equal(has(dir, MANIFEST), false);

    ok(["rollback"], dir);
    assert.ok(has(dir, INTACT) && has(dir, MANIFEST), "installed again");
    ok(["uninstall", "--yes", "--force"], dir);
    assert.equal(has(dir, CHANGED), false);
    ok(["rollback"], dir);
    assert.equal(read(dir, CHANGED), mine, "the backup of --force has the user's version");
  } finally {
    rm(dir);
  }
});

test("TST-04: uninstall --dry-run lists what it would remove and keep, without --yes, and changes nothing", () => {
  const dir = tmpProject();
  try {
    init(dir);
    write(dir, CHANGED, "mine\n");
    const before = treeState(dir);
    const r = ok(["uninstall", "--dry-run"], dir);
    const listed = r.stdout.split(/\r?\n/).filter((l) => /^ {2}remove /.test(l)).map((l) => l.trim().slice("remove ".length));
    assert.ok(listed.includes(INTACT), r.stdout.slice(0, 500));
    assert.equal(listed.includes(CHANGED), false);
    assert.ok(r.stdout.includes(`kept (modified): ${CHANGED}`), r.stdout);
    assert.deepEqual(treeState(dir), before);
  } finally {
    rm(dir);
  }
});

test("TST-04: rollback --list shows every backup, newest first, and restores nothing", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir);
    ok(["uninstall", "--yes"], dir);
    const ids = fs.readdirSync(path.join(dir, ".redevkit", "backups"), { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort().reverse();
    const before = treeState(dir);
    const lines = ok(["rollback", "--list"], dir).stdout.trim().split(/\r?\n/);
    assert.equal(ids.length, 2);
    assert.deepEqual(lines.map((l) => l.split(/ {2}/)[0]), ids);
    assert.deepEqual(lines.map((l) => l.split(/ {2}/)[2]), ["uninstall", "init"]);
    assert.deepEqual(treeState(dir), before);
  } finally {
    rm(dir);
  }
});

test("TST-04: status --quiet prints one line: version, relation, changed and missing files", () => {
  const dir = tmpProject();
  try {
    init(dir);
    const line = () => ok(["status", "--quiet"], dir).stdout.trim();
    assert.equal(line(), `${packageVersion()} same 0M 0D`);
    write(dir, CHANGED, "mine\n");
    fs.rmSync(path.join(dir, ...INTACT.split("/")));
    assert.equal(line(), `${packageVersion()} same 1M 1D`);
    const manifest = JSON.parse(read(dir, MANIFEST));
    for (const [version, relation] of [["0.0.1", "older"], ["999.0.0", "newer"]]) {
      write(dir, MANIFEST, JSON.stringify({ ...manifest, version }, null, 2));
      assert.equal(line(), `${version} ${relation} 1M 1D`);
    }
  } finally {
    rm(dir);
  }
});

test("TST-04: version --check without an answer from npm says so, and never that the version is the latest", async () => {
  const dir = tmpProject();
  setLang("en");
  try {
    const failing = (err) => async () => {
      throw err;
    };
    const status = (code) => async () => ({ status: code, ok: false, json: async () => ({}) });
    for (const [fetchImpl, reason, message] of [
      [failing(new TypeError("fetch failed")), "offline", /Could not reach npm \(offline\)\. The latest version is unknown\./],
      [failing(Object.assign(new Error("aborted"), { name: "AbortError" })), "timeout", /did not answer in time\. The latest version is unknown\./],
      [status(404), "not-published", /not published on npm yet/],
      [status(503), "http-503", /npm query failed \(http-503\)/],
    ]) {
      const lines = [];
      const r = await runVersion({ check: true }, { log: (l) => lines.push(l), fetchImpl, projectDir: dir });
      assert.deepEqual(r, { version: packageVersion(), latest: null, reason });
      assert.equal(lines[0], packageVersion(), "the installed version is still printed");
      assert.match(lines[1], message);
      assert.doesNotMatch(lines.join("\n"), /You are on the latest version|New version available/);
    }
  } finally {
    setLang("pt-BR");
    rm(dir);
  }
});

test("TST-04: version --check gives up when npm never answers", async () => {
  const hang = (_url, { signal }) => new Promise((_, reject) => signal.addEventListener("abort", () => reject(signal.reason)));
  let guard;
  const noAnswer = new Promise((resolve) => (guard = setTimeout(resolve, 5000, "still waiting")));
  try {
    assert.deepEqual(await Promise.race([fetchLatest({ fetchImpl: hang, timeoutMs: 20 }), noAnswer]), { ok: false, reason: "timeout" });
  } finally {
    clearTimeout(guard);
  }
});

// ---------------------------------------------------------------- TST-02, TST-09: no real agent

test("TST-02, TST-09: the doctor of the tests reaches no agent, even with one next to node on the PATH", () => {
  const dir = tmpProject();
  const bin = path.join(path.dirname(dir), "bin");
  const calls = path.join(path.dirname(dir), "calls.log");
  const saved = process.env.PATH;
  try {
    init(dir);
    fs.mkdirSync(bin);
    for (const agent of ["claude", "codex", "agy"]) {
      // %~dp0, not the path: cmd reads the file in the console code page and would break an accent in it.
      if (process.platform === "win32") fs.writeFileSync(path.join(bin, `${agent}.cmd`), `@echo ${agent}>>"%~dp0..\\calls.log"\r\n@echo 1.0.0\r\n`);
      else fs.writeFileSync(path.join(bin, agent), `#!/bin/sh\necho ${agent} >> "${calls}"\necho 1.0.0\n`, { mode: 0o755 });
    }
    process.env.PATH = `${bin}${path.delimiter}${saved}`;
    assert.ok(["claude", "codex", "agy"].every((agent) => which(agent).startsWith(bin)), "the fakes are the agents of this machine");
    const tools = () => JSON.parse(cli(["doctor", "--json"], dir).stdout).tools;
    assert.deepEqual([tools().claude, tools().codex, tools().agy], [null, null, null]);
    assert.equal(fs.existsSync(calls), false, "no agent was started");
    for (const agent of ["claude", "codex", "agy"]) assert.equal(which(agent, agentFreeEnv()), null);
    // The proof is worth something: with that PATH the doctor does start them.
    const r = spawnSync(process.execPath, [BIN, "doctor", "--json"], { cwd: dir, encoding: "utf8", env: agentFreeEnv({ PATH: bin }) });
    assert.equal(JSON.parse(r.stdout).tools.codex, "1.0.0");
    assert.equal(JSON.parse(r.stdout).tools.agy, "1.0.0");
    assert.match(fs.readFileSync(calls, "utf8"), /claude\s+codex\s+agy/);
  } finally {
    process.env.PATH = saved;
    rm(dir);
  }
});
