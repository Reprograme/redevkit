// Review 5 (slice cli): regression tests for the CLI and E2E-tooling claims of RELATAGY.md (A1-A5,
// M1-M14, B1-B8) and RELATCLA.md appendix H (H13-H16) that were confirmed and fixed.
// No test here runs claude or codex: doctor runs with an empty PATH (helpers.js, agentFreeEnv).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { isIsoDate, which } from "../src/commands/doctor.js";
import { runVersion } from "../src/commands/status.js";
import { findBlock } from "../src/core/context-files.js";
import { assertWritable, crossesLink, hashFileIfExists, resolveInside } from "../src/core/fsutil.js";
import { parseFrontmatter, stringifyFrontmatter, yamlScalar } from "../src/core/frontmatter.js";
import { setLang } from "../src/core/i18n.js";
import { acquireLock, LockBusyError, withWriteLock } from "../src/core/lock.js";
import { BackupError, planRollback } from "../src/core/managed-tree.js";
import { loadManifest } from "../src/core/manifest.js";
import { loadRuntimeEntries, renderAgentsBlock } from "../src/core/render.js";
import { unmergeClaudeSettings } from "../src/core/runtime-config.js";
import { isValid } from "../src/core/semver.js";
import { validateAgentsBlock, validateRendered } from "../src/core/validate.js";
import { cli, copy, FIXTURE_KIT, has, read, ROOT, rm, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const init = (dir, target = "both", lang = "en") => {
  const r = cli(["init", "--target", target, "--lang", lang, "--yes"], dir);
  assert.equal(r.status, 0, r.stderr + r.stdout);
  return r;
};

/** doctor --json, with its report (cli() keeps it away from the real claude and codex). */
const doctor = (dir) => {
  const r = cli(["doctor", "--json"], dir);
  let report = null;
  try {
    report = JSON.parse(r.stdout);
  } catch {
    // stays null: the doctor crashed
  }
  return { ...r, report };
};

const fsError = (code) => Object.assign(new Error(`${code}: simulated`), { code });

// ---------------------------------------------------------------- A1, M14: write lock

test("A1: a stale lock that cannot be deleted times out instead of spinning", async () => {
  const dir = tmpProject();
  const unlink = fs.unlinkSync;
  try {
    write(dir, ".redevkit/redevkit.lock", `${JSON.stringify({ pid: 2 ** 30, host: os.hostname(), command: "x" })}\n`);
    const old = new Date(Date.now() - 10 * 60 * 1000);
    fs.utimesSync(path.join(dir, ".redevkit", "redevkit.lock"), old, old); // stale by age
    fs.unlinkSync = (p) => {
      if (String(p).endsWith("redevkit.lock")) throw fsError("EACCES");
      return unlink(p);
    };
    const started = Date.now();
    await assert.rejects(acquireLock(dir, { command: "test", waitMs: 300 }), LockBusyError);
    assert.ok(Date.now() - started < 5000, "the wait ends at its deadline");
  } finally {
    fs.unlinkSync = unlink;
    rm(dir);
  }
});

test("M14: the lock is re-entrant for a relative and an absolute path of the same project", async () => {
  const dir = tmpProject();
  try {
    const first = await acquireLock(dir, { command: "a", waitMs: 0 });
    const second = await acquireLock(path.relative(process.cwd(), dir) || ".", { command: "b", waitMs: 0 });
    second.release();
    assert.equal(has(dir, ".redevkit/redevkit.lock"), true, "the inner release keeps the outer lock");
    first.release();
    assert.equal(has(dir, ".redevkit/redevkit.lock"), false);
  } finally {
    rm(dir);
  }
});

test("M14: the lock waiting and busy messages use the installation language", async () => {
  const dir = tmpProject();
  const saved = process.env.REDEVKIT_LOCK_WAIT_MS;
  try {
    write(dir, MANIFEST, JSON.stringify({ lang: "en" }));
    write(dir, ".redevkit/redevkit.lock", `${JSON.stringify({ pid: process.pid, host: os.hostname(), command: "other" })}\n`);
    process.env.REDEVKIT_LOCK_WAIT_MS = "300";
    setLang("pt-BR");
    const lines = [];
    await assert.rejects(withWriteLock(dir, "update", () => {}, { log: (l) => lines.push(l) }), /Another REDEVKIT operation is running/);
    assert.match(lines.join("\n"), /^Waiting for another REDEVKIT operation/);
  } finally {
    if (saved === undefined) delete process.env.REDEVKIT_LOCK_WAIT_MS;
    else process.env.REDEVKIT_LOCK_WAIT_MS = saved;
    setLang("pt-BR");
    rm(dir);
  }
});

// ---------------------------------------------------------------- A2: manifest lang and version

test("A2: a manifest without version, or with a lang outside pt-BR/en, is invalid and changes nothing", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const good = manifestOf(dir);
    const templates = treeState(path.join(dir, ".redevkit", "templates"));
    for (const [field, value] of [["lang", "es"], ["lang", "../runtime"], ["lang", undefined], ["version", undefined]]) {
      const m = { ...good };
      if (value === undefined) delete m[field];
      else m[field] = value;
      write(dir, MANIFEST, JSON.stringify(m));
      assert.match(loadManifest(dir).error ?? "", new RegExp(`invalid "${field}" field`), `${field}=${value}`);
      const up = cli(["update"], dir);
      assert.equal(up.status, 1, `${field}=${value}: ${up.stdout}`);
    }
    assert.deepEqual(treeState(path.join(dir, ".redevkit", "templates")), templates, "templates untouched");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- A3: preflight of files in the way

test("A3: assertWritable refuses a file where a directory must be, and a directory where a file must be", () => {
  const dir = tmpProject();
  try {
    write(dir, "blocker", "x");
    fs.mkdirSync(path.join(dir, "adir"));
    setLang("en");
    assert.throws(() => assertWritable(dir, "blocker/child.md"), /A file is in the way of blocker\/child\.md: blocker is not a directory/);
    assert.throws(() => assertWritable(dir, "adir"), /Refusing to overwrite a directory/);
    assert.equal(assertWritable(dir, "new/deep/file.md"), path.join(dir, "new", "deep", "file.md"));
  } finally {
    setLang("pt-BR");
    rm(dir);
  }
});

test("A3: init stops before writing anything when a file blocks a managed directory", () => {
  const dir = tmpProject();
  try {
    write(dir, ".redevkit/templates", "a file, not the templates directory");
    const r = cli(["init", "--target", "claude", "--lang", "en", "--yes"], dir);
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stderr, /A file is in the way/);
    assert.equal(has(dir, ".claude"), false, "no managed file was written before the refusal");
    assert.equal(has(dir, "AGENTS.md"), false);
  } finally {
    rm(dir);
  }
});

test("A3: rollback refuses a directory in place of a file to restore, before removing anything", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# My notes\n");
    init(dir, "claude");
    const managed = Object.keys(manifestOf(dir).files);
    fs.rmSync(path.join(dir, "AGENTS.md"));
    fs.mkdirSync(path.join(dir, "AGENTS.md"));
    const r = cli(["rollback"], dir);
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stderr, /Refusing to overwrite a directory with a file: AGENTS\.md/);
    assert.deepEqual(managed.filter((f) => !has(dir, f)), [], "every managed file is still there");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- A4: unreadable is not absent

test("A4: hashFileIfExists throws on EACCES/EBUSY instead of reporting the file absent", () => {
  const dir = tmpProject();
  const readFileSync = fs.readFileSync;
  try {
    write(dir, "locked.md", "x");
    write(dir, "afile", "x");
    assert.equal(hashFileIfExists(path.join(dir, "absent.md")), undefined);
    assert.equal(hashFileIfExists(path.join(dir, "afile", "below.md")), undefined, "ENOTDIR/ENOENT: absent");
    for (const code of ["EACCES", "EBUSY"]) {
      fs.readFileSync = (p, ...rest) => {
        if (String(p).endsWith("locked.md")) throw fsError(code);
        return readFileSync(p, ...rest);
      };
      assert.throws(() => hashFileIfExists(path.join(dir, "locked.md")), new RegExp(code));
    }
  } finally {
    fs.readFileSync = readFileSync;
    rm(dir);
  }
});

// ---------------------------------------------------------------- A5: E2E coverage credits

test("A5: coverage credits the 17 verify_all checks, never pqc_audit.py, and verify_all.py only by its own check", () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-cov-"));
  try {
    const run = (round, ...checks) => {
      fs.mkdirSync(path.join(base, round, "G-claude-1"), { recursive: true });
      fs.writeFileSync(path.join(base, round, "G-claude-1", "result.json"), JSON.stringify({ passed: true, verdict: "PASS", results: checks.map(([name, detail = ""]) => ({ name, ok: true, detail })) }));
      return spawnSync(process.execPath, [path.join(ROOT, "e2e", "coverage.mjs"), path.join(base, round)], { encoding: "utf8" }).stdout;
    };
    const row = (md, item) => md.split("\n").find((l) => l.startsWith(`| \`${item}\` |`));
    const verifyAll = ["verify_all.py ran all 17 checks (each PASS, FAIL or SKIPPED with a reason, none errored)"];
    const executed = "audit scripts executed (not skipped before running)";
    const full = run("r1", verifyAll, [executed, "ran 17: all"]);
    assert.match(row(full, "security_scan.py"), /G\(harness\)/);
    // E2E-07: the report alone does not prove that a script ran; an old result names the ones that did not.
    assert.match(row(run("r3", verifyAll), "security_scan.py"), /\| — \|/);
    const partial = run("r4", verifyAll, [executed, "ran 16; not run: lighthouse_audit.py"]);
    assert.match(row(partial, "security_scan.py"), /G\(harness\)/);
    assert.match(row(partial, "lighthouse_audit.py"), /\| — \|/);
    assert.match(row(full, "verify_all.py"), /G\(harness\)/);
    assert.match(row(full, "pqc_audit.py"), /\| — \|/, "pqc_audit.py is not run by verify_all.py");
    const list = run("r2", ["checklist.py and code_state.py ran"]);
    assert.match(row(list, "checklist.py"), /G\(harness\)/);
    assert.match(row(list, "verify_all.py"), /\| — \|/, "the checklist check does not prove verify_all.py");
  } finally {
    fs.rmSync(base, { recursive: true, force: true });
  }
});

// ---------------------------------------------------------------- M1, M3, B5: doctor

test("M1: doctor reports a shared .redevkit/ problem once and survives a directory at a managed path", () => {
  const dir = tmpProject();
  try {
    init(dir, "both");
    const m = manifestOf(dir);
    const tpl = Object.keys(m.files).find((f) => /^\.redevkit\/templates\/.+\.md$/.test(f));
    write(dir, tpl, `${read(dir, tpl)}\n[x](missing-r5.md)\n`);
    const agent = Object.keys(m.files).find((f) => /^\.claude\/agents\/.+\.md$/.test(f));
    fs.rmSync(path.join(dir, ...agent.split("/")));
    fs.mkdirSync(path.join(dir, ...agent.split("/")));
    const r = doctor(dir);
    assert.ok(r.report, `doctor printed a report: ${r.stderr}`);
    assert.equal(r.report.issues.filter((i) => i.file === tpl && /broken link: missing-r5\.md/.test(i.message)).length, 1);
  } finally {
    rm(dir);
  }
});

test("M3, B5: doctor on a non-list permissions.allow, an invalid config.toml and bad dates", () => {
  const dir = tmpProject();
  try {
    init(dir, "both");
    write(dir, ".claude/settings.json", JSON.stringify({ permissions: { allow: { a: 1 } } }));
    write(dir, ".codex/config.toml", "[features\nbroken = ");
    const r = doctor(dir);
    const of = (file) => r.report.issues.filter((i) => i.file === file).map((i) => i.message);
    assert.deepEqual(of(".claude/settings.json"), ["permissions.allow is not an array"]);
    assert.deepEqual(of(".codex/config.toml"), ["file is invalid TOML"], "one error, not one per key");
  } finally {
    rm(dir);
  }
  for (const ok of ["2026-12-13", "2024-02-29", "2026-12-13T10:00:00Z", "2026-12-13 10:00"]) assert.equal(isIsoDate(ok), true, ok);
  for (const bad of ["2026-99-99", "2026-12-13xyz", "2025-02-29", "13/12/2026", ""]) assert.equal(isIsoDate(bad), false, bad);
});

test("M2: which finds a name that already has a PATHEXT extension (Windows) and skips non-executables (POSIX)", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-which-"));
  try {
    if (process.platform === "win32") {
      fs.writeFileSync(path.join(dir, "tool.exe"), "");
      assert.equal(which("tool.exe", { PATH: dir, PATHEXT: ".EXE" }), path.join(dir, "tool.exe"));
      assert.equal(which("tool", { PATH: dir, PATHEXT: ".EXE" }), path.join(dir, "tool.EXE"));
    } else {
      fs.writeFileSync(path.join(dir, "tool"), "");
      fs.chmodSync(path.join(dir, "tool"), 0o644);
      assert.equal(which("tool", { PATH: dir }), null, "not executable");
      fs.chmodSync(path.join(dir, "tool"), 0o755);
      assert.equal(which("tool", { PATH: dir }), path.join(dir, "tool"));
    }
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

// ---------------------------------------------------------------- M4, H15: --conflict-report

test("M4: --conflict-report outside the project is a usage error even in --dry-run; ..name.json is valid", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const out = cli(["update", "--dry-run", "--conflict-report", "../outside.json"], dir);
    assert.equal(out.status, 2, out.stdout);
    assert.match(out.stderr, /must be inside the project/);
    const dry = cli(["update", "--dry-run", "--conflict-report", "report.json"], dir);
    assert.equal(dry.status, 0, dry.stderr);
    assert.match(dry.stdout, /not written, --dry-run/);
    assert.equal(has(dir, "report.json"), false);
    const dots = cli(["update", "--conflict-report", "..report.json"], dir);
    assert.equal(dots.status, 0, dots.stderr);
    assert.ok(JSON.parse(read(dir, "..report.json")).summary);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- M5: target add claude

test("M5: target add claude without --yes and without a terminal says how to migrate; --dry-run shows the diff", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    write(dir, "CLAUDE.md", "# Team rules\n\nUse tabs.\n");
    const dry = cli(["target", "add", "claude", "--dry-run"], dir);
    assert.equal(dry.status, 0, dry.stderr);
    assert.match(dry.stdout, /--- CLAUDE\.md \(current\)/);
    const add = cli(["target", "add", "claude"], dir);
    assert.equal(add.status, 0, add.stderr);
    assert.match(add.stdout, /without an interactive terminal the migration needs --yes/);
    assert.doesNotMatch(add.stdout, /\(declined\)/);
    assert.match(add.stdout, /REDEVKIT updated to/, "closing line, as update prints");
    assert.match(read(dir, "CLAUDE.md"), /Use tabs/, "not migrated");
    const again = cli(["init", "--yes"], dir); // the command the message names
    assert.equal(again.status, 0, again.stderr);
    assert.match(read(dir, "AGENTS.md"), /Use tabs/);
    assert.match(read(dir, "CLAUDE.md"), /^@AGENTS\.md/);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- M6, H13: target remove claude config

test("M6: target remove claude cleans the manifest without a settings file, warns on invalid JSON, leaves a file without our entries alone", () => {
  const dir = tmpProject();
  try {
    init(dir, "both");
    fs.rmSync(path.join(dir, ".claude", "settings.json"));
    const r1 = cli(["target", "remove", "claude"], dir);
    assert.equal(r1.status, 0, r1.stderr);
    assert.equal(manifestOf(dir).config.claudeAllow, undefined, "no Claude keys left in the manifest");

    assert.equal(cli(["target", "add", "claude", "--yes"], dir).status, 0);
    write(dir, ".claude/settings.json", "{ not json");
    const r2 = cli(["target", "remove", "claude"], dir);
    assert.equal(r2.status, 0, r2.stderr);
    assert.match(r2.stdout, /\.claude\/settings\.json: invalid JSON/);
    assert.ok(manifestOf(dir).config.claudeAllow?.length, "entries kept in the manifest: still in the file");

    fs.rmSync(path.join(dir, ".claude", "settings.json"));
    assert.equal(cli(["target", "add", "claude", "--yes"], dir).status, 0);
    const own = '{"permissions":{"allow":["Bash(ls)"]},"model":"x"}\n';
    write(dir, ".claude/settings.json", own);
    const dry = cli(["target", "remove", "claude", "--dry-run"], dir);
    assert.doesNotMatch(dry.stdout, /config \.claude\/settings\.json: -/);
    assert.equal(cli(["target", "remove", "claude"], dir).status, 0);
    assert.equal(read(dir, ".claude/settings.json"), own, "byte-identical: none of our entries was in it");
  } finally {
    rm(dir);
  }
  assert.equal(unmergeClaudeSettings('{"permissions":{"allow":[]}}', ["a"], { deleteIfEmpty: true }).text, undefined, "never deleted when nothing was removed");
});

test("M6, H13: the preview shows what target remove takes out of the config, and init prints the config line once", () => {
  const dir = tmpProject();
  try {
    const r = init(dir, "both");
    assert.equal((r.stdout.match(/settings\.json: (\+\d+|\d+ managed entr)/g) ?? []).length, 1, r.stdout);
    const dry = cli(["target", "remove", "claude", "--dry-run"], dir);
    assert.match(dry.stdout, /config \.claude\/settings\.json: -\d+ \(file removed\)/);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- M7: validator

test("M7: validator counts block lines like doctor, checks subagent frontmatter, catches crossed tags", () => {
  assert.equal(validateAgentsBlock("a\nb\n").lines, 2);
  assert.equal(validateAgentsBlock("a\nb").lines, 2);
  const files = new Map([[".claude/agents/x.md", "---\nname: x\n---\nbody\n"]]);
  assert.ok(validateRendered(files, "claude").issues.some((i) => /name and description are required/.test(i.message)));
  // Claim M7 "crossed {{#claude}}…{{/codex}} not detected": the rendered check reports the leftover.
  const crossed = new Map([[".claude/skills/a/SKILL.md", "---\nname: a\ndescription: d\n---\n{{#claude}}x{{/codex}}\n"]]);
  assert.ok(validateRendered(crossed, "claude").issues.some((i) => /leftover placeholder/.test(i.message)));
});

// ---------------------------------------------------------------- M8: duplicated AGENTS.md markers

test("M8: a second REDEVKIT block in AGENTS.md is malformed; update says so in the install language", () => {
  const block = "<!-- REDEVKIT:BEGIN (x) -->\nA\n<!-- REDEVKIT:END -->";
  assert.throws(() => findBlock(`${block}\n\n${block}\n`), /malformed/);
  const dir = tmpProject();
  try {
    init(dir, "codex", "pt-BR");
    write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\n${block}\n`);
    const before = treeState(dir);
    const r = cli(["update"], dir);
    assert.equal(r.status, 1);
    assert.match(r.stderr, /O AGENTS\.md tem um bloco REDEVKIT malformado/);
    assert.deepEqual(treeState(dir), before);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- M9, H16, B8: paths and parsing

test("M9: a drive or file-system root is a valid project root; ..name is not a parent; includes stay in the kit", () => {
  const root = path.parse(process.cwd()).root;
  assert.equal(resolveInside(root, "a/b.md"), path.join(root, "a", "b.md"));
  const dir = tmpProject();
  try {
    assert.equal(crossesLink(dir, path.join(dir, "..foo.md")), false);
    const base = path.dirname(dir);
    copy(FIXTURE_KIT, path.join(base, "kit"));
    write(base, "kit2/x.md", "outside\n");
    write(base, "kit/context/AGENTS.block.md", "<!-- include: ../../kit2/x.md -->\n");
    assert.throws(() => renderAgentsBlock({ targets: ["codex"], lang: "en", version: "1.0.0", kitRoot: path.join(base, "kit") }), /include escapes kit/);
    write(base, "kit/runtime/codex-config.toml", '[t]\nname = "a#b"   # comment\n');
    assert.deepEqual(loadRuntimeEntries(path.join(base, "kit")).codexEntries, [{ table: "t", key: "name", value: '"a#b"' }]);
  } finally {
    rm(dir);
  }
  assert.equal(isValid("01.2.3"), false);
  assert.equal(isValid("1.02.3"), false);
  assert.equal(isValid("0.10.0"), true);
});

test("M10: frontmatter flow lists, escaped backslashes, chomping indicators, comments, CR and empty values", () => {
  const p = (body) => parseFrontmatter(`---\n${body}\n---\n`);
  assert.deepEqual(p('k: ["a, b", c]').data.k, ["a, b", "c"]);
  assert.equal(p('k: "C:\\\\" # note').data.k, "C:\\");
  const fold = p("k: >-\n  one\n  two\nn: 1");
  assert.deepEqual([fold.data.k, fold.data.n, fold.errors], ["one two", 1, []]);
  assert.equal(p("k: |+\n  a\n  b").data.k, "a\nb");
  const map = p("m:   # comment\n  a: 1");
  assert.deepEqual([map.data.m, map.errors], [{ a: 1 }, []]);
  assert.equal(yamlScalar("a\rb"), '"a\\rb"');
  const round = parseFrontmatter(`${stringifyFrontmatter([["l", []], ["o", {}]])}\n`).data;
  assert.deepEqual(round, { l: [], o: {} });
});

// ---------------------------------------------------------------- M12: version --check

test("M12: version --check never says up to date for a non-semver answer, and uses the project language", async () => {
  const dir = tmpProject();
  try {
    write(dir, MANIFEST, JSON.stringify({ schemaVersion: 1, version: "1.5.1", lang: "en", targets: ["codex"], files: {} }));
    const lines = [];
    const fetchImpl = async () => ({ status: 200, ok: true, json: async () => ({ version: "garbage" }) });
    const r = await runVersion({ check: true }, { log: (l) => lines.push(l), fetchImpl, projectDir: dir });
    assert.equal(r.relation, "unknown");
    assert.match(lines.join("\n"), /not semver \(garbage\)\. The latest version is unknown/);
    assert.doesNotMatch(lines.join("\n"), /latest version\.$/m);
  } finally {
    setLang("pt-BR");
    rm(dir);
  }
});

// ---------------------------------------------------------------- M13: init --here and --dry-run

test("M13: init --here with a directory is a usage error; init --dry-run runs without a terminal", () => {
  const dir = tmpProject();
  try {
    const both = cli(["init", "other", "--here", "--yes"], dir);
    assert.equal(both.status, 2);
    assert.equal(has(dir, "other"), false);
    assert.equal(has(dir, ".redevkit"), false);
    const dry = cli(["init", "--dry-run", "--target", "codex", "--lang", "en"], dir);
    assert.equal(dry.status, 0, dry.stderr);
    assert.match(dry.stdout, /Dry run/);
    assert.deepEqual(fs.readdirSync(dir), [], "nothing written");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- B1, B2: uninstall and rollback messages

test("B1, B2: uninstall and rollback messages follow the install language; the backup path is relative", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex", "pt-BR");
    const nf = cli(["rollback", "--backup", "nosuch"], dir);
    assert.equal(nf.status, 1);
    assert.match(nf.stderr, /Backup não encontrado: nosuch/);
    const un = cli(["uninstall", "--yes"], dir);
    assert.equal(un.status, 0, un.stderr);
    assert.match(un.stdout, /arquivo\(s\) gerenciado\(s\) a remover/);
    const at = /Backup em (.+)/.exec(un.stdout)?.[1];
    assert.ok(at && !path.isAbsolute(at), `relative backup path: ${at}`);
  } finally {
    rm(dir);
  }
});

test("B2: a chain that only exists through a redo is found (the greedy walk misses it)", () => {
  const b = (id, previousRunId, resultRunId, createdAt) => ({ id, path: id, createdAt, reason: "update", meta: { previousRunId, resultRunId } });
  // A -> B (bB) -> D (bD); undo D (prD), undo B (prB); A -> C (bC); undo C (prC). Now at A.
  const backups = [
    b("pre-rollback-c", "C", "A", "7"),
    b("bC", "A", "C", "6"),
    b("pre-rollback-b", "B", "A", "5"),
    b("pre-rollback-d", "D", "B", "4"),
    b("bD", "B", "D", "3"),
    b("bB", "A", "B", "2"),
  ];
  const r = planRollback({ projectDir: ".", backupId: "bD", state: { known: true, runId: "A" }, backups });
  assert.deepEqual(r.chain.map((x) => x.id), ["pre-rollback-b", "pre-rollback-d", "bD"]);
  assert.throws(() => planRollback({ projectDir: ".", backupId: "bX", state: { known: true, runId: "A" }, backups }), (err) => err instanceof BackupError && err.code === "backupNotFound");
  assert.throws(
    () => planRollback({ projectDir: ".", backupId: "bD", state: { known: true, runId: "Z" }, backups }),
    (err) => err instanceof BackupError && err.code === "rollbackChainBroken",
    "no chain at all: the original error",
  );
});

// ---------------------------------------------------------------- B6, B7: E2E summary

test("B6, B7: summarize refuses to run without run directories; cells drop CR and keep ** out of URLs", () => {
  // Always a copy of the script: it writes its RESULTS.md next to itself, never over e2e/RESULTS.md.
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-sum-"));
  try {
    fs.copyFileSync(path.join(ROOT, "e2e", "summarize.mjs"), path.join(base, "summarize.mjs"));
    const r = spawnSync(process.execPath, [path.join(base, "summarize.mjs")], { encoding: "utf8" });
    assert.equal(r.status, 2, r.stdout);
    assert.match(r.stderr, /Usage/);
    assert.equal(fs.existsSync(path.join(base, "RESULTS.md")), false);
    fs.mkdirSync(path.join(base, "run"));
    const results = [{ name: "preview", ok: true, detail: "served at http://localhost:4173**.\r\nnext\rline" }];
    fs.writeFileSync(path.join(base, "run", "result.json"), JSON.stringify({ id: "G-claude", passed: true, verdict: "PASS", results }));
    const s = spawnSync(process.execPath, [path.join(base, "summarize.mjs"), path.join(base, "run")], { encoding: "utf8" });
    assert.equal(s.status, 0, s.stderr);
    const row = fs.readFileSync(path.join(base, "RESULTS.md"), "utf8").split("\n").find((l) => l.startsWith("| preview |"));
    assert.equal(row, "| preview | PASS | served at `http://localhost:4173`**. next line |");
  } finally {
    fs.rmSync(base, { recursive: true, force: true });
  }
});

// ---------------------------------------------------------------- B8: SIGTERM, non-Error throws

// What the handler does is tested in r7-tests.test.js (TST-03).
test("B8: a handler is installed for SIGTERM too", async () => {
  const { installSigint } = await import("../src/cli.js");
  const before = process.listenerCount("SIGTERM");
  installSigint();
  assert.equal(process.listenerCount("SIGTERM"), before + 1);
  for (const l of process.listeners("SIGTERM").slice(before)) process.off("SIGTERM", l);
  for (const l of process.listeners("SIGINT").slice(-1)) process.off("SIGINT", l);
});
