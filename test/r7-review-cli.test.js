// Regression tests for the review of the 1.5.3 CLI fixes (review findings F1 to F12). A history written
// by CLI 1.5.2 is a current one without the fields that version did not record (see as152).
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { parse as tomlParse } from "smol-toml";
import { checkMemory } from "../src/commands/doctor.js";
import { hasNotes, upsertAgentsBlock } from "../src/core/context-files.js";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { atomicWrite } from "../src/core/fsutil.js";
import { planRollback, readHistory } from "../src/core/managed-tree.js";
import { loadRuntimeEntries } from "../src/core/render.js";
import { codexRecords, MARK, mergeClaudeSettings, mergeCodexConfig, offeredEntries, unmergeCodexConfig } from "../src/core/runtime-config.js";
import { cli, has, read, rm, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const SETTINGS = ".claude/settings.json";
const CONFIG = ".codex/config.toml";
const SKILL = ".agents/skills/clean-code/SKILL.md";
const json = (v) => `${JSON.stringify(v, null, 2)}\n`;
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const init = (dir, target = "both", ...rest) => ok(["init", "--target", target, "--lang", "en", "--yes", ...rest], dir);
const refused = (args, dir) => {
  fs.rmSync(at(dir, ".redevkit/redevkit.lock"), { force: true }); // left by a killed process
  const before = treeState(dir);
  const r = cli(args, dir);
  assert.equal(r.status, 1, `${args.join(" ")}: ${r.stdout}`);
  assert.deepEqual(treeState(dir), before, "nothing changed");
  return r.stderr;
};
const backupsOf = (dir) => fs.readdirSync(at(dir, ".redevkit/backups")).filter((b) => b !== ".gitignore").sort();
/** The project without the CLI's own backups, lock and conflict copies. */
const projectState = (dir) => Object.fromEntries(Object.entries(treeState(dir)).filter(([f]) => !/^\.redevkit\/(backups\/|conflicts\/|redevkit\.lock)/.test(f)));
const installed = (dir) => has(dir, MANIFEST);
const issuesOf = (dir, file) => JSON.parse(cli(["doctor", "--json"], dir).stdout).issues.filter((i) => i.file === file);

/** Turn the history of a project into the one CLI 1.5.2 would have written. */
const as152 = (dir) => {
  for (const id of has(dir, ".redevkit/backups") ? backupsOf(dir) : []) {
    const rel = `.redevkit/backups/${id}/_backup.json`;
    const { status, restored, ...meta } = JSON.parse(read(dir, rel));
    write(dir, rel, json(meta));
  }
  if (!installed(dir)) return;
  const m = manifestOf(dir);
  delete m.config.claudeOffered;
  delete m.config.codexOffered;
  for (const k of m.config.codexKeys ?? []) delete k.value;
  write(dir, MANIFEST, json(m));
};

const faultDir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-fault-"));
after(() => fs.rmSync(faultDir, { recursive: true, force: true }));
const FAULT = path.join(faultDir, "fault.mjs");
fs.writeFileSync(
  FAULT,
  `import fs from "node:fs";
import path from "node:path";
// REDEVKIT_FAULT: { at, kill, then }: writing or deleting the file "at" kills the process or fails; after
// a failure the files that start with "then" cannot be written or deleted either.
const { at, kill = false, then } = JSON.parse(process.env.REDEVKIT_FAULT);
const cwd = process.cwd();
let failed = false;
const check = (p) => {
  const rel = path.relative(cwd, String(p)).split(path.sep).join("/");
  if (rel !== at && !(failed && then && rel.startsWith(then))) return;
  if (kill) process.reallyExit(137);
  failed = true;
  throw Object.assign(new Error("EBUSY: resource busy or locked, '" + rel + "'"), { code: "EBUSY" });
};
const { renameSync, copyFileSync, unlinkSync } = fs;
fs.renameSync = (a, b) => { check(b); return renameSync(a, b); };
fs.copyFileSync = (a, b, m) => { check(b); return copyFileSync(a, b, m); };
fs.unlinkSync = (p) => { check(p); return unlinkSync(p); };
`,
);
const faulty = (args, dir, fault) => cli(args, dir, { NODE_OPTIONS: `--import=${pathToFileURL(FAULT).href}`, REDEVKIT_FAULT: JSON.stringify(fault) });
const killed = (args, dir, file) => assert.equal(faulty(args, dir, { at: file, kill: true }).status, 137);

// ---------------------------------------------------------------- F1: files with another name

test("F1: CLAUDE.md hard-linked to AGENTS.md becomes a pointer and AGENTS.md keeps the notes, however often init runs", () => {
  const dir = tmpProject();
  try {
    const notes = "# My rules\n\nImportant user content.\n";
    write(dir, "AGENTS.md", notes);
    fs.linkSync(at(dir, "AGENTS.md"), at(dir, "CLAUDE.md"));
    init(dir, "claude");
    for (let i = 0; i < 2; i += 1) {
      assert.match(read(dir, "AGENTS.md"), /REDEVKIT:BEGIN[\s\S]*Important user content\./);
      assert.match(read(dir, "CLAUDE.md"), /^@AGENTS\.md\n/);
      assert.doesNotMatch(read(dir, "CLAUDE.md"), /REDEVKIT:BEGIN/);
      assert.deepEqual(issuesOf(dir, "CLAUDE.md").concat(issuesOf(dir, "AGENTS.md")), []);
      assert.match(init(dir, "claude").stdout, /Nothing to do/);
    }
    ok(["rollback"], dir);
    assert.equal(read(dir, "AGENTS.md"), notes);
    assert.equal(read(dir, "CLAUDE.md"), notes);
  } finally {
    rm(dir);
  }
});

test("F1: a config file hard-linked from another project is replaced, never written through, also when the rename fails", () => {
  const dir = tmpProject();
  try {
    const mine = '{ "model": "x" }\n';
    write(dir, "other/settings.json", mine);
    fs.mkdirSync(at(dir, ".claude"));
    fs.linkSync(at(dir, "other/settings.json"), at(dir, SETTINGS));
    init(dir, "claude");
    assert.ok(JSON.parse(read(dir, SETTINGS)).permissions.allow.length > 3);
    assert.equal(read(dir, "other/settings.json"), mine);

    const { renameSync } = fs;
    try {
      fs.renameSync = () => {
        throw Object.assign(new Error("EPERM: rename"), { code: "EPERM" });
      };
      for (const inPlace of [true, false]) {
        write(dir, "a.md", "old");
        fs.rmSync(at(dir, "b.md"), { force: true });
        fs.linkSync(at(dir, "a.md"), at(dir, "b.md"));
        assert.throws(() => atomicWrite(at(dir, "a.md"), "new", { inPlace }), /EPERM/);
        assert.equal(read(dir, "b.md"), "old");
        write(dir, "single.md", "old");
        atomicWrite(at(dir, "single.md"), "new", { inPlace });
        assert.equal(read(dir, "single.md"), "new", "a file with one name is still copied over");
      }
    } finally {
      fs.renameSync = renameSync;
    }
  } finally {
    rm(dir);
  }
});

test("F1: a junction is never written through: .claude, or a CLAUDE.md that is one", () => {
  for (const rel of [".claude", "CLAUDE.md"]) {
    const dir = tmpProject();
    const outside = tmpProject();
    try {
      fs.symlinkSync(outside, at(dir, rel), "junction");
      const r = cli(["init", "--target", "claude", "--lang", "en", "--yes"], dir);
      assert.equal(r.status, 1, r.stdout);
      assert.match(r.stderr, /symbolic link/);
      assert.deepEqual(fs.readdirSync(outside), []);
      assert.equal(installed(dir) || has(dir, "AGENTS.md"), false, "nothing written");
      fs.unlinkSync(at(dir, rel));
    } finally {
      rm(dir);
      rm(outside);
    }
  }
});

// ---------------------------------------------------------------- F2, F8: histories written by 1.5.2

/** An installation (backup of the user's AGENTS.md), then a second operation, all as 1.5.2 leaves them. */
const twoOperations = (dir) => {
  write(dir, "AGENTS.md", "# Team\n");
  init(dir, "codex");
  ok(["init", "--lang", "pt-BR", "--yes"], dir);
  as152(dir);
};

test("F2: rollback undoes an update that 1.5.2 left half-applied, not the operation before it", () => {
  const dir = tmpProject();
  try {
    twoOperations(dir);
    const before = projectState(dir);
    killed(["init", "--lang", "en", "--yes"], dir, MANIFEST);
    as152(dir);
    assert.notDeepEqual(projectState(dir), before, "half applied");
    const list = ok(["rollback", "--list"], dir).stdout.trim().split("\n");
    assert.deepEqual(list.map((l) => /\(pending\)/.test(l)), [true, false, false]);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);
    ok(["rollback"], dir);
    assert.equal(manifestOf(dir).lang, "en", "now the operation before it");

    // The same in an uninstall that stopped halfway.
    const again = projectState(dir);
    killed(["uninstall", "--yes"], dir, MANIFEST);
    as152(dir);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), again);
  } finally {
    rm(dir);
  }
});

test("F2: the interrupted 1.5.2 operation is still found after an update completed it", () => {
  const dir = tmpProject();
  try {
    twoOperations(dir);
    const before = projectState(dir);
    killed(["init", "--lang", "en", "--yes"], dir, MANIFEST);
    as152(dir);
    ok(["init", "--lang", "en", "--yes"], dir);
    assert.match(ok(["rollback"], dir).stdout, /interrupted operation before this point/);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);
  } finally {
    rm(dir);
  }
});

test("F2: when a 1.5.2 history does not tell whether the last operation finished, rollback refuses and names both commands", () => {
  for (const choice of [0, 1]) {
    const dir = tmpProject();
    try {
      twoOperations(dir);
      const before = projectState(dir);
      ok(["init", "--lang", "en", "--yes"], dir);
      // Taken back outside the CLI, as `git checkout` does; then a note of the user.
      for (const [rel, text] of Object.entries(before)) write(dir, rel, text);
      as152(dir);
      write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\n- new note\n`);
      const text = refused(["rollback"], dir);
      const [last, older] = backupsOf(dir).slice(-2).reverse();
      const commands = [...text.matchAll(/redevkit rollback --backup (\S+)/g)].map((m) => m[1]);
      assert.deepEqual(commands, [last, older]);
      ok(["rollback", "--backup", commands[choice]], dir);
      assert.equal(manifestOf(dir).lang, choice ? "en" : "pt-BR");
      if (!choice) assert.deepEqual(projectState(dir), before);
    } finally {
      rm(dir);
    }
  }
});

test("F2: a first init that 1.5.2 left halfway is completed by the command the message names, or undone except for the files it created", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    killed(["init", "--target", "codex", "--lang", "en", "--yes"], dir, SKILL);
    const id = backupsOf(dir)[0];
    const rel = `.redevkit/backups/${id}/_backup.json`;
    write(dir, rel, json({ ...JSON.parse(read(dir, rel)), absent: [] })); // 1.5.2 did not list them
    as152(dir);
    const text = refused(["rollback"], dir);
    assert.match(text, new RegExp(`redevkit init\\. .*redevkit rollback --backup ${id}$`, "m"));
    const r = ok(["rollback", "--backup", id], dir);
    assert.match(r.stdout, /^! .*redevkit init$/m, "says that the files it created stay (no manifest, so in the default language)");
    assert.equal(read(dir, "AGENTS.md"), "# Team\n");
    init(dir, "codex");
    assert.match(ok(["status", "--quiet"], dir).stdout, / 0M 0D/);
  } finally {
    rm(dir);
  }
});

test("F2: a 1.5.2 rollback killed before it restored AGENTS.md is not taken as finished", () => {
  const dir = tmpProject();
  try {
    twoOperations(dir);
    write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\n- a note\n`);
    const before = projectState(dir);
    ok(["rollback"], dir);
    write(dir, "AGENTS.md", before["AGENTS.md"]); // 1.5.2 wrote it last, after the manifest
    as152(dir);
    const id = backupsOf(dir).at(-1);
    assert.match(id, /^pre-rollback-/);
    assert.deepEqual([...refused(["rollback"], dir).matchAll(/--backup (\S+)/g)].map((m) => m[1]), [id]);
    ok(["rollback", "--backup", id], dir);
    assert.deepEqual(projectState(dir), before);
    ok(["rollback"], dir);
    assert.equal(manifestOf(dir).lang, "en");
    assert.doesNotMatch(read(dir, "AGENTS.md"), /a note/);
  } finally {
    rm(dir);
  }
});

test("F8: over a 1.5.2 history, repeated rollbacks undo each operation once and never install again", () => {
  const dir = tmpProject();
  try {
    twoOperations(dir);
    ok(["uninstall", "--yes"], dir);
    ok(["rollback"], dir);
    as152(dir);
    ok(["rollback"], dir);
    assert.equal(manifestOf(dir).lang, "en");
    ok(["rollback"], dir);
    assert.equal(installed(dir), false);
    assert.equal(read(dir, "AGENTS.md"), "# Team\n");
    const redo = /redevkit rollback --backup (\S+)/.exec(refused(["rollback"], dir))[1];
    ok(["rollback", "--backup", redo], dir);
    assert.equal(manifestOf(dir).lang, "en", "the redo returns to the last state undone");
  } finally {
    rm(dir);
  }
});

test("F2, F8: outcomes and consumed backups are read from the order of the states", () => {
  const b = (id, previousRunId, resultRunId, extra = {}) => ({ id, path: id, createdAt: "", reason: "x", meta: { previousRunId, resultRunId, ...extra } });
  const status = (backups, runId) => readHistory(".", { known: true, runId }, backups).map((x) => x.status);
  const pick = (backups, runId) => planRollback({ projectDir: ".", state: { known: true, runId }, backups }).chain.map((x) => x.id);
  const i1 = () => b("i1", null, "i1");
  const u2 = () => b("u2", "i1", "u2");
  assert.deepEqual(status([u2(), i1()], "u2"), ["done", "done"]);
  assert.deepEqual(status([b("u3", "i1", "u3"), u2(), i1()], "u3"), ["done", "pending", "done"], "u3 started where u2 had started");
  assert.deepEqual(status([u2(), i1()], "n9"), ["unsure", "done"], "an update --no-backup came next");
  // A chained rollback of 1.5.2 (u2 and i1 at once), then its redo.
  const p1 = () => b("pre-rollback-1", "u2", null);
  const p2 = () => b("pre-rollback-2", null, "u2");
  assert.deepEqual(readHistory(".", { known: true, runId: null }, [p1(), u2(), i1()])[0].restored, ["u2", "i1"]);
  assert.throws(() => pick([p1(), u2(), i1()], null), (e) => e.code === "rollbackNothingToUndo");
  assert.deepEqual(readHistory(".", { known: true, runId: "u2" }, [p2(), p1(), u2(), i1()])[0].restored, ["pre-rollback-1"]);
  assert.deepEqual(pick([p2(), p1(), u2(), i1()], "u2"), ["u2"]);
  // A rollback of 1.5.2 cut short consumed nothing.
  assert.deepEqual(pick([p1(), u2(), i1()], "u2"), ["u2"]);
  // A process killed between the manifest and the record of the outcome: the operation did finish.
  assert.deepEqual(status([b("u4", "i1", null, { status: "pending" }), i1()], null), ["done", "done"]);
});

// ---------------------------------------------------------------- F3, F4, F9, F11: config entries

const allowOf = (dir) => JSON.parse(read(dir, SETTINGS)).permissions.allow;
const setAllow = (dir, allow) => write(dir, SETTINGS, json({ ...JSON.parse(read(dir, SETTINGS)), permissions: { allow } }));

test("F3: an allow entry the user had before init and removed later stays out, also in a 1.5.2 installation", () => {
  for (const old of [false, true]) {
    const dir = tmpProject();
    try {
      write(dir, SETTINGS, json({ permissions: { allow: ["Bash(npm test *)", "Bash(ls)"] } }));
      init(dir, "claude");
      assert.ok(!manifestOf(dir).config.claudeAllow.includes("Bash(npm test *)"), "not the CLI's: uninstall leaves it");
      if (old) as152(dir);
      const kept = allowOf(dir).filter((e) => !["Bash(npm test *)", "Bash(go test *)"].includes(e));
      setAllow(dir, kept);
      ok(["update"], dir);
      assert.deepEqual(allowOf(dir), kept);
      assert.match(ok(["update"], dir).stdout, /Nothing to do/);
      assert.deepEqual(issuesOf(dir, SETTINGS).map((i) => [i.level, /^2 managed.*removed by you/.test(i.message)]), [["info", true]]);
      ok(["update", "--restore"], dir);
      assert.ok(["Bash(npm test *)", "Bash(go test *)"].every((e) => allowOf(dir).includes(e)));
    } finally {
      rm(dir);
    }
  }
});

test("F3: an entry the kit renamed follows the user's decision about the old text; a new one is offered", () => {
  const entries = loadRuntimeEntries().claudeAllow;
  // 1.5.2 offered only the Bash form; the PowerShell twins came in 2.1.1 (audit of 2.1.0, CLI-01).
  const old152 = [...entries.filter((e) => e.startsWith("Bash(")).map((e) => e.replace("npx --no-install ", "npx ")), "Bash(git diff *)"];
  const merge = (allow, managed) => {
    const r = mergeClaudeSettings(json({ permissions: { allow } }), entries, { managed, offered: offeredEntries({ claudeAllow: managed }).claude });
    return { ...r, allow: JSON.parse(r.text).permissions.allow };
  };
  // Nothing removed: the renamed entries take the place of the old ones.
  assert.deepEqual(merge(old152, old152).allow.sort(), [...entries].sort());
  // One old entry removed: its new text stays out, the other two come.
  const one = merge(old152.filter((e) => e !== "Bash(npx jest *)"), old152);
  assert.deepEqual(one.added.filter((e) => e.startsWith("Bash(")), ["Bash(npx --no-install vitest run *)", "Bash(npx --no-install playwright test *)"]);
  assert.deepEqual(entries.filter((e) => !one.allow.includes(e)), ["Bash(npx --no-install jest *)", "PowerShell(npx --no-install jest *)"]);
  assert.deepEqual(merge([], old152).added, [], "the whole list emptied");
  // The user's own old entry stays, and the new ones are offered.
  const own = merge(["Bash(npx jest *)"], old152.filter((e) => e !== "Bash(npx jest *)"));
  const jest = ["Bash(npx --no-install jest *)", "PowerShell(npx --no-install jest *)"];
  assert.deepEqual([own.allow, own.added], [["Bash(npx jest *)", ...jest], jest]);
  // Remembered under the new text too, and an entry of a later kit is new to everybody.
  const later = mergeClaudeSettings(one.text, [...entries, "Bash(deno test *)"], { managed: one.owned, offered: one.offered });
  assert.deepEqual(later.added, ["Bash(deno test *)"]);
});

test("F4: a Codex key the user changed and later deleted stays out until update --restore", () => {
  for (const old of [false, true]) {
    const dir = tmpProject();
    try {
      init(dir, "codex");
      if (old) as152(dir);
      write(dir, CONFIG, read(dir, CONFIG).replace("10000", "5000"));
      ok(["update"], dir);
      const without = read(dir, CONFIG).split("\n").filter((l) => !l.startsWith("max_context_tokens")).join("\n");
      write(dir, CONFIG, without);
      assert.match(ok(["update"], dir).stdout, /Nothing to do/);
      assert.equal(read(dir, CONFIG), without);
      assert.deepEqual(issuesOf(dir, CONFIG).map((i) => i.level), ["info"]);
      ok(["update", "--restore"], dir);
      assert.equal(tomlParse(read(dir, CONFIG)).skills.max_context_tokens, 10000);
    } finally {
      rm(dir);
    }
  }
});

test("F3, F4: a key that could not be written does not count as offered; the manifest fields are checked", () => {
  const entries = [{ table: "skills", key: "max", value: "10" }];
  const r =mergeCodexConfig("[[skills]]\na = 1\n", entries);
  assert.deepEqual([r.skipped.length, r.offered], [1, []]);
  assert.deepEqual(mergeCodexConfig("a = 1\n", entries, { offered: r.offered }).added.length, 1);
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const m = manifestOf(dir);
    m.config.codexOffered = "x";
    write(dir, MANIFEST, json(m));
    assert.match(refused(["update"], dir), /config\.codexOffered/);
  } finally {
    rm(dir);
  }
});

test("F9: doctor says that a deleted settings.json was removed by the user and how to bring it back", () => {
  const dir = tmpProject();
  try {
    init(dir, "claude");
    fs.rmSync(at(dir, SETTINGS));
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
    const [issue, ...more] = issuesOf(dir, SETTINGS);
    assert.deepEqual([issue.level, more], ["info", []]);
    assert.match(issue.message, /removed by you.*redevkit update --restore/);
    ok(["update", "--restore"], dir);
    assert.deepEqual(issuesOf(dir, SETTINGS), []);
    // Never written: a warning with the command.
    fs.rmSync(at(dir, SETTINGS));
    const m = manifestOf(dir);
    delete m.config.claudeAllow;
    delete m.config.claudeOffered;
    write(dir, MANIFEST, json(m));
    assert.deepEqual(issuesOf(dir, SETTINGS).map((i) => [i.level, /run redevkit update/.test(i.message)]), [["warn", true]]);
    ok(["update"], dir);
    assert.deepEqual(issuesOf(dir, SETTINGS), []);
  } finally {
    rm(dir);
  }
});

test("F11: a Codex value written by 1.5.2 is compared with what 1.5.2 wrote, not with the current kit", () => {
  const next = [{ table: "skills", key: "max_context_tokens", value: "12000" }];
  const managed = codexRecords([{ table: "skills", key: "max_context_tokens" }]);
  const toml = (n) => `[skills]   ${MARK}\nmax_context_tokens = ${n}   ${MARK}\n`;
  const r = mergeCodexConfig(toml(10000), next, { managed });
  assert.deepEqual([r.kept, r.updated.length, tomlParse(r.text).skills.max_context_tokens], [[], 1, 12000]);
  assert.deepEqual(mergeCodexConfig(toml(5000), next, { managed }).kept.map((k) => k.userValue), [5000]);
  assert.equal(unmergeCodexConfig(toml(10000), managed).text, null);
});

// ---------------------------------------------------------------- F5, F6, F7, F10

test("F5: a deleted file that the kit changed is reported once, then it is only a file deleted locally", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const kit = read(dir, SKILL);
    const m = manifestOf(dir);
    m.files[SKILL] = "0".repeat(64); // the version installed before
    write(dir, MANIFEST, json(m));
    fs.rmSync(at(dir, SKILL));
    const first = ok(["update"], dir).stdout;
    assert.match(first, /1 conflicts/);
    assert.match(first, /file deleted locally and changed upstream/);
    assert.match(first, /redevkit update --restore/);
    const second = ok(["update"], dir).stdout;
    assert.match(second, /0 conflicts/);
    assert.doesNotMatch(second, /still open/);
    assert.match(second, /Nothing was changed.*redevkit update --restore/);
    assert.equal(manifestOf(dir).conflicts, undefined);
    assert.equal(has(dir, SKILL), false);
    ok(["update", "--restore"], dir);
    assert.equal(read(dir, SKILL), kit);
  } finally {
    rm(dir);
  }
});

test("F6: a first init that could not be undone names a command that works", () => {
  const dir = tmpProject();
  try {
    const args = ["init", "--target", "codex", "--lang", "en", "--yes"];
    const r = faulty(args, dir, { at: "AGENTS.md", then: ".agents/skills/clean-code/" });
    assert.equal(r.status, 1);
    assert.match(r.stderr, /could not be put back/);
    assert.match(r.stderr, /running again: redevkit init$/m);
    assert.doesNotMatch(r.stderr, /update --restore/);
    ok(args, dir);
    assert.match(ok(["status", "--quiet"], dir).stdout, / 0M 0D/);
    // Over an installation the command is still update --restore.
    const u = faulty(["update", "--no-backup", "--restore"], (fs.rmSync(at(dir, ".agents/skills"), { recursive: true }), dir), { at: MANIFEST, then: ".agents/skills/clean-code/" });
    assert.match(u.stderr, /redevkit update --restore/);
    ok(["update", "--restore"], dir);
  } finally {
    rm(dir);
  }
});

test("F7: only whole lines of the user's notes count as already migrated", () => {
  for (const [claude, agents, migrated] of [
    ["Never use tabs", "Never use tabs in Makefiles is a myth.\n", true],
    ["# Project Foo\n", "# Project Foo rules\n", true],
    ["This project uses REDEVKIT", "# Team\n", true],
    ["Never use tabs\r\n", "# Team\r\n\r\nNever use tabs\r\nBe kind\r\n", false],
    ["# Team\n\nBe kind\n", "# Team\n\nBe kind\n", false],
  ]) {
    const dir = tmpProject();
    try {
      write(dir, "CLAUDE.md", claude);
      write(dir, "AGENTS.md", agents);
      init(dir, "claude");
      const text = read(dir, "AGENTS.md").replace(/\r\n/g, "\n");
      assert.equal(/migrated from CLAUDE\.md/.test(text), migrated, claude);
      assert.ok(`\n${text}`.includes(`\n${claude.replace(/\r\n/g, "\n").trim()}\n`), "the rule is there as whole lines");
    } finally {
      rm(dir);
    }
  }
  const text = upsertAgentsBlock("# Team\n", "Only the block says this.", "en");
  assert.equal(hasNotes(text, "Only the block says this."), false, "the block is replaced by every update");
  assert.equal(hasNotes(text, "# Team"), true);
});

test("F10: undoing a rollback that had been cut short and repeated gives back the whole installation", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    const full = projectState(dir);
    killed(["rollback"], dir, SKILL);
    assert.equal(has(dir, ".agents/skills/api-patterns/SKILL.md"), false, "half restored");
    killed(["rollback"], dir, MANIFEST);
    const repeated = ok(["rollback"], dir).stdout;
    assert.equal(installed(dir), false);
    const id = /pre-rollback-[\w-]+/.exec(repeated)[0];
    ok(["rollback", "--backup", id], dir);
    assert.deepEqual(projectState(dir), full);
    ok(["rollback"], dir); // the redo made the init the last operation again
    assert.equal(installed(dir), false);
    const stop = refused(["rollback"], dir);
    ok(["rollback", "--backup", /--backup (\S+)/.exec(stop)[1]], dir);
    assert.deepEqual(projectState(dir), full);
  } finally {
    rm(dir);
  }
});

test("F10: the first try of a repeated rollback can be named too", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    const full = projectState(dir);
    killed(["rollback"], dir, SKILL);
    ok(["rollback"], dir);
    const first = backupsOf(dir).find((id) => id.startsWith("pre-rollback-"));
    ok(["rollback", "--backup", first], dir);
    assert.deepEqual(projectState(dir), full);
    ok(["rollback"], dir);
    assert.equal(installed(dir), false, "the init is the last operation again");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- F12

test("F12: a value that goes on in the next lines, and other valid YAML, is read; broken YAML is still an error", () => {
  const p = (body) => parseFrontmatter(`---\n${body}\n---\n`);
  for (const [body, data] of [
    ["a: a plain text\n  continued here\nb: 1", { a: "a plain text continued here", b: 1 }],
    ["a:\n  starts below\n  and goes on\nb: 1", { a: "starts below and goes on", b: 1 }],
    ['a: "quoted: text\n  # more"\nb: 1', { a: "quoted: text # more", b: 1 }],
    ["a: [x,\n  y]\nb: 1", { a: ["x", "y"], b: 1 }],
    ["a:\n- x\n- y z\n  w\nb: 1", { a: ["x", "y z w"], b: 1 }],
    ["m:\n  k: one\n    two\n  l: |\n    text: here\n    more\nb: 1", { m: { k: "one two", l: "  text: here\n  more" }, b: 1 }],
    ['"a": 1\nmy key: 2', { a: 1, "my key": 2 }],
  ]) {
    assert.deepEqual([p(body).data, p(body).errors], [data, []], body);
  }
  for (const body of ["a: text\n  b: nested", "a: 1\nno colon here", 'a: "open\nb: 1', "a: [x\nb: 1", "a: 1\na: 2", 'a: "x"\n  more', "a: x # note\n  more", "m:\n  k: 1\n  stray"]) {
    assert.ok(p(body).errors.length > 0, body);
  }

  const dir = tmpProject();
  try {
    init(dir, "claude");
    const skill = ".claude/skills/clean-code/SKILL.md";
    const errors = (fm) => {
      write(dir, skill, `---\n${fm}\n---\n\n# x\n`);
      return issuesOf(dir, skill).filter((i) => i.level === "error").length;
    };
    assert.equal(errors("name: clean-code\ndescription: a plain text\n  continued here"), 0);
    assert.equal(errors("name: clean-code\ndescription: text\nallowed-tools:\n- Read\n- Grep"), 0);
    assert.ok(errors("name clean-code\ndescription: text") > 0);
    assert.ok(errors("name: clean-code") > 0);
    write(dir, ".redevkit/memory/topics/a.md", "---\ntype: project\ndescription: a long text\n  over two lines\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\ntext\n");
    assert.deepEqual(checkMemory(dir, "en").filter((i) => i.file.endsWith("topics/a.md")), []);
  } finally {
    rm(dir);
  }
});
