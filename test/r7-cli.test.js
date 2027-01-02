// Regression tests for the CLI findings of the 1.5.2 audit (RELATORIO3.md section 1, CLI-01 to CLI-26,
// and NOVO-02). Write failures and killed processes are produced by a module preloaded into the CLI
// process, so the tests run the same way on every system.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { parse as tomlParse } from "smol-toml";
import { fetchLatest } from "../src/commands/status.js";
import { checkMemory } from "../src/commands/doctor.js";
import { runUninstall } from "../src/commands/uninstall.js";
import { removeAgentsBlock, upsertAgentsBlock } from "../src/core/context-files.js";
import { atomicWrite, USER_FILES, writeInside } from "../src/core/fsutil.js";
import { setLang } from "../src/core/i18n.js";
import { applySync, computeSync, CONFIG_FILES, CONTEXT_FILES } from "../src/core/install.js";
import { acquireLock } from "../src/core/lock.js";
import { planRollback } from "../src/core/managed-tree.js";
import { loadRuntimeEntries } from "../src/core/render.js";
import { codexRecords, MARK, mergeClaudeSettings, mergeCodexConfig, unmergeCodexConfig } from "../src/core/runtime-config.js";
import { validateRendered } from "../src/core/validate.js";
import { cli, has, read, rm, ROOT, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const SETTINGS = ".claude/settings.json";
const CONFIG = ".codex/config.toml";
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const setManifest = (dir, m) => write(dir, MANIFEST, `${JSON.stringify(m, null, 2)}\n`);
const sha = (s) => createHash("sha256").update(s).digest("hex");
const init = (dir, target = "both", lang = "en", ...rest) => {
  const r = cli(["init", "--target", target, "--lang", lang, "--yes", ...rest], dir);
  assert.equal(r.status, 0, r.stderr + r.stdout);
  return r;
};
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const backupsOf = (dir) => (has(dir, ".redevkit/backups") ? fs.readdirSync(path.join(dir, ".redevkit", "backups")).filter((b) => b !== ".gitignore").sort() : []);
const metaOf = (dir, id) => JSON.parse(read(dir, `.redevkit/backups/${id}/_backup.json`));
/** The project without the CLI's own backups. */
const projectState = (dir) => Object.fromEntries(Object.entries(treeState(dir)).filter(([f]) => !f.startsWith(".redevkit/backups/")));
const installed = (dir) => has(dir, MANIFEST);

// ---------------------------------------------------------------- fault injection

const faultDir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-fault-"));
after(() => fs.rmSync(faultDir, { recursive: true, force: true }));
const FAULT = path.join(faultDir, "fault.mjs");
fs.writeFileSync(
  FAULT,
  `import fs from "node:fs";
import path from "node:path";
// REDEVKIT_FAULT: { at, kill, then }: writing or deleting the file "at" fails with EBUSY, or kills the
// process; after that failure the files in "then" cannot be written or deleted either.
const { at, kill = false, then = [] } = JSON.parse(process.env.REDEVKIT_FAULT);
const cwd = process.cwd();
let failed = false;
const check = (p) => {
  const rel = path.relative(cwd, String(p)).split(path.sep).join("/");
  if (rel === at || (failed && then.includes(rel))) {
    if (kill) process.reallyExit(137);
    failed = true;
    throw Object.assign(new Error("EBUSY: resource busy or locked, '" + rel + "'"), { code: "EBUSY" });
  }
};
const { renameSync, copyFileSync, unlinkSync } = fs;
fs.renameSync = (a, b) => { check(b); return renameSync(a, b); };
fs.copyFileSync = (a, b, m) => { check(b); return copyFileSync(a, b, m); };
fs.unlinkSync = (p) => { check(p); return unlinkSync(p); };
`,
);
const faulty = (args, dir, fault) => cli(args, dir, { NODE_OPTIONS: `--import=${pathToFileURL(FAULT).href}`, REDEVKIT_FAULT: JSON.stringify(fault) });

const A = ".agents/skills/api-patterns/SKILL.md"; // written first
const B = ".agents/skills/clean-code/SKILL.md";
const mine = (name) => `---\nname: ${name}\ndescription: mine\n---\n\nmy own text\n`;

// ---------------------------------------------------------------- CLI-01: a write that fails

test("CLI-01: a first init --force whose write fails leaves every user file as it was; the next one can be rolled back", () => {
  const dir = tmpProject();
  try {
    write(dir, A, mine("api-patterns"));
    write(dir, B, mine("clean-code"));
    const before = treeState(dir);
    const r = faulty(["init", "--target", "codex", "--lang", "en", "--yes", "--force"], dir, { at: B });
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stderr, /The operation failed: EBUSY.*Every change was undone\./);
    assert.deepEqual(projectState(dir), before, "no file changed, none left behind");
    assert.equal(metaOf(dir, backupsOf(dir)[0]).status, "undone");
    // Nothing to undo, and nothing undone by mistake.
    const rb = cli(["rollback"], dir);
    assert.equal(rb.status, 1);
    assert.deepEqual(projectState(dir), before);

    init(dir, "codex", "en", "--force");
    assert.notEqual(read(dir, A), before[A]);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before, "the user's files are back");
  } finally {
    rm(dir);
  }
});

test("CLI-01: over an installation, a failed init --force, update --no-backup, uninstall or rollback changes nothing", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    write(dir, A, mine("api-patterns"));
    const m = manifestOf(dir); // both files changed upstream since the installed version
    m.files[A] = sha("old a\n");
    m.files[B] = sha("old b\n");
    write(dir, B, "old b\n");
    setManifest(dir, m);
    const before = projectState(dir);
    for (const [args, at] of [
      [["init", "--yes", "--force"], B],
      [["init", "--yes", "--force"], MANIFEST],
      [["update"], MANIFEST],
      [["update", "--no-backup"], MANIFEST],
      [["target", "add", "claude", "--yes"], "CLAUDE.md"],
      [["uninstall", "--yes", "--force"], ".codex/config.toml"],
      [["uninstall", "--yes", "--force"], MANIFEST],
      [["rollback"], "AGENTS.md"],
      [["rollback"], MANIFEST],
    ]) {
      const r = faulty(args, dir, { at });
      assert.equal(r.status, 1, `${args.join(" ")} at ${at}: ${r.stdout}`);
      assert.match(r.stderr, /Every change was undone/, args.join(" "));
      assert.deepEqual(projectState(dir), before, `${args.join(" ")} at ${at}`);
    }
    // The history is intact: rollback still undoes the first init, not one of the failed operations.
    ok(["rollback"], dir);
    assert.equal(installed(dir), false);
    assert.equal(read(dir, "AGENTS.md"), "# Team\n");
  } finally {
    rm(dir);
  }
});

test("CLI-01: when a change cannot be undone the error names the file and the command, and that command recovers", () => {
  const dir = tmpProject();
  try {
    write(dir, A, mine("api-patterns"));
    write(dir, B, mine("clean-code"));
    const before = treeState(dir);
    const r = faulty(["init", "--target", "codex", "--lang", "en", "--yes", "--force"], dir, { at: B, then: [A] });
    assert.equal(r.status, 1);
    assert.match(r.stderr, /1 file\(s\) could not be put back \(e\.g\. \.agents\/skills\/api-patterns\/SKILL\.md\)/);
    const id = /redevkit rollback --backup (\S+)/.exec(r.stderr)[1];
    assert.notEqual(read(dir, A), before[A]);
    ok(["rollback", "--backup", id], dir);
    assert.deepEqual(projectState(dir), before);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-01: a killed process

test("CLI-01: rollback undoes a first init that was killed halfway, also after the init is repeated", () => {
  const dir = tmpProject();
  try {
    const setup = () => {
      write(dir, A, mine("api-patterns"));
      write(dir, B, mine("clean-code"));
    };
    setup();
    const before = treeState(dir);
    const kill = () => {
      const r = faulty(["init", "--target", "codex", "--lang", "en", "--yes", "--force"], dir, { at: B, kill: true });
      assert.equal(r.status, 137);
      assert.notEqual(read(dir, A), before[A], "half applied");
      assert.equal(installed(dir), false);
    };
    kill();
    assert.match(ok(["rollback", "--list"], dir).stdout, /init {2}\(pending\)/);
    ok(["rollback"], dir);
    const clean = projectState(dir);
    delete clean[".redevkit/redevkit.lock"];
    assert.deepEqual(clean, before, "the files the killed run added are gone too");
    const again = cli(["rollback"], dir);
    assert.equal(again.status, 1, "consumed: not offered twice");

    // Killed, then repeated: the second run finds the first file already overwritten.
    kill();
    init(dir, "codex", "en", "--force");
    const first = ok(["rollback"], dir);
    assert.match(first.stdout, /interrupted operation/, "says that there is one more to undo");
    assert.equal(read(dir, B), before[B]);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);
  } finally {
    rm(dir);
  }
});

test("CLI-01: over an installation, rollback undoes the killed operation and not the one before it", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    write(dir, A, mine("api-patterns")); // a local edit: init --force keeps it, uninstall --force removes it
    const before = projectState(dir);
    assert.equal(faulty(["uninstall", "--yes", "--force"], dir, { at: B, kill: true }).status, 137);
    assert.equal(has(dir, A), false);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);

    // The same, with the kit files put back by hand first: the edit is only in the interrupted backup.
    assert.equal(faulty(["uninstall", "--yes", "--force"], dir, { at: B, kill: true }).status, 137);
    ok(["update", "--restore"], dir);
    assert.notEqual(read(dir, A), before[A]);
    ok(["rollback"], dir);
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);

    // Now the last operation is the first init again: the interrupted ones do not come back.
    ok(["rollback"], dir);
    assert.equal(installed(dir), false);
    assert.equal(read(dir, "AGENTS.md"), "# Team\n");
    assert.equal(cli(["rollback"], dir).status, 1);
  } finally {
    rm(dir);
  }
});

test("CLI-01: a killed rollback finishes when it is repeated", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    const before = treeState(dir);
    init(dir, "codex");
    assert.equal(faulty(["rollback"], dir, { at: MANIFEST, kill: true }).status, 137);
    assert.equal(read(dir, "AGENTS.md"), "# Team\n", "half applied");
    ok(["rollback"], dir);
    assert.deepEqual(projectState(dir), before);
  } finally {
    rm(dir);
  }
});

test("CLI-01: an old interrupted operation is never offered instead of a newer one, nor once restored", () => {
  const b = (id, status, previousRunId, resultRunId, extra = {}) => ({ id, path: id, createdAt: "", reason: "x", meta: { status, previousRunId, resultRunId, ...extra } });
  const pick = (backups, runId, backupId = null) => planRollback({ projectDir: ".", backupId, state: { known: true, runId }, backups }).chain.map((x) => x.id);
  // Newest first. A first init killed in "no manifest" (p1), then init (b2) and uninstall (b3).
  const p1 = b("p1", "pending", null, "p1");
  const b2 = b("b2", "done", null, "b2");
  const b3 = b("b3", "done", "b2", null);
  assert.deepEqual(pick([b3, b2, p1], null), ["b3"], "the state is the same, the uninstall is newer");
  assert.deepEqual(pick([b2, p1], "b2"), ["b2"], "not the current state");
  const r3 = b("pre-rollback-3", "done", null, "b2", { restored: ["b3"] });
  const r2 = b("pre-rollback-2", "done", "b2", null, { restored: ["b2"] });
  assert.deepEqual(pick([r2, r3, b3, b2, p1], null), ["p1"], "every newer operation was undone: the half-applied files are back");
  const r1 = b("pre-rollback-1", "done", null, null, { restored: ["p1"] });
  assert.throws(() => pick([r1, r2, r3, b3, b2, p1], null), (e) => e.code === "rollbackNothingToUndo");
  // An older backup goes through the interrupted operation that came after it.
  const p4 = b("p4", "pending", "b2", "p4");
  assert.deepEqual(pick([p4, b2], "b2", "b2"), ["p4", "b2"]);
  // A failed operation that was undone is not an operation to undo.
  assert.deepEqual(pick([b("u5", "undone", "b2", "u5"), b2], "b2"), ["b2"]);
  assert.deepEqual(pick([b("u6", "undone", "b2", null), b3, b2], null), ["b3"]);
});

// ---------------------------------------------------------------- CLI-02

test("CLI-02: repeated rollbacks undo init and uninstall once each, then stop; a redo can be undone again", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    ok(["uninstall", "--yes"], dir);
    ok(["rollback"], dir);
    assert.equal(installed(dir), true, "undoes the uninstall");
    ok(["rollback"], dir);
    assert.equal(installed(dir), false, "undoes the init");
    const stop = cli(["rollback"], dir);
    assert.equal(stop.status, 1, stop.stdout);
    assert.equal(installed(dir), false, "never installs again");
    const redo = /redevkit rollback --backup (\S+)/.exec(stop.stderr)[1];
    ok(["rollback", "--backup", redo], dir);
    assert.equal(installed(dir), true, "the redo brings the installation back");
    ok(["rollback"], dir);
    assert.equal(installed(dir), false, "and the init is the last operation again");
    assert.equal(cli(["rollback"], dir).status, 1);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-03, CLI-13

/** An installation whose clean-code skill was changed by the user and by a newer kit. */
const conflicted = (dir, target = "codex") => {
  init(dir, target);
  const kit = read(dir, B);
  const m = manifestOf(dir);
  m.files[B] = sha("previous version\n");
  setManifest(dir, m);
  write(dir, B, "previous version\nmy line\n");
  return kit;
};
const runDir = (stdout) => /\.redevkit\/conflicts\/([\w-]+)\//.exec(stdout)?.[1];

test("CLI-03, CLI-13: a conflict is saved once, stays open while the file is untouched and is settled by the merge", () => {
  const dir = tmpProject();
  try {
    const kit = conflicted(dir);
    const dry = ok(["update", "--dry-run"], dir);
    assert.match(dry.stdout, /the new version would go to \.redevkit\/conflicts\/<id>\//);
    const first = ok(["update"], dir);
    const id = runDir(first.stdout);
    assert.equal(read(dir, `.redevkit/conflicts/${id}/${B}`), kit, "the message names the real directory");

    const before = treeState(dir);
    const second = ok(["update"], dir);
    assert.match(second.stdout, /already reported and still open/);
    assert.equal(runDir(second.stdout), id);
    assert.match(second.stdout, /Nothing to do/);
    assert.deepEqual(treeState(dir), before, "no new backup, no new copy");

    // Merged by hand: a local change from now on, silent on the next updates.
    write(dir, B, `${kit}\nmy line\n`);
    const merged = ok(["update"], dir);
    assert.doesNotMatch(merged.stdout, /[Cc]onflicts (already|\()/);
    assert.equal(manifestOf(dir).conflicts, undefined);
    assert.equal(manifestOf(dir).files[B], sha(kit), "the baseline is the version that was merged");
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
    assert.equal(read(dir, B), `${kit}\nmy line\n`);

    // A newer kit version conflicts again.
    const m = manifestOf(dir);
    m.files[B] = sha("yet another base\n");
    setManifest(dir, m);
    assert.match(ok(["update"], dir).stdout, /Conflicts \(your file is kept/);
  } finally {
    rm(dir);
  }
});

test("CLI-03: a lost conflict copy is offered again; deleting the file settles the conflict too", () => {
  const dir = tmpProject();
  try {
    conflicted(dir);
    ok(["update"], dir);
    fs.rmSync(path.join(dir, ".redevkit", "conflicts"), { recursive: true });
    const id = runDir(ok(["update"], dir).stdout);
    assert.ok(has(dir, `.redevkit/conflicts/${id}/${B}`));
    fs.rmSync(path.join(dir, ...B.split("/")));
    const r = ok(["update"], dir);
    assert.match(r.stdout, /0 conflicts/);
    assert.match(r.stdout, /1 managed file\(s\) are still missing/);
    assert.equal(has(dir, B), false);
  } finally {
    rm(dir);
  }
});

test("CLI-03: a user file from before the init is settled by a merge, and rollback and uninstall leave it in place", () => {
  const dir = tmpProject();
  try {
    write(dir, B, mine("clean-code"));
    init(dir, "codex");
    const merged = `${mine("clean-code")}\nmerged\n`;
    write(dir, B, merged);
    ok(["update"], dir);
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
    ok(["rollback"], dir);
    assert.equal(read(dir, B), merged, "the rollback of the update that settled it");
    ok(["update"], dir);
    ok(["uninstall", "--yes"], dir);
    assert.equal(read(dir, B), merged);
  } finally {
    rm(dir);
  }
});

test("CLI-13: target remove says that a changed file leaves the kit, and names no conflict directory", () => {
  const dir = tmpProject();
  try {
    init(dir);
    write(dir, ".claude/skills/clean-code/SKILL.md", mine("clean-code"));
    const r = ok(["target", "remove", "claude"], dir);
    assert.match(r.stdout, /no longer managed\):\n {2}! \.claude\/skills\/clean-code\/SKILL\.md/);
    assert.doesNotMatch(r.stdout, /conflicts\//);
    assert.equal(has(dir, ".redevkit/conflicts"), false);
    assert.equal(read(dir, ".claude/skills/clean-code/SKILL.md"), mine("clean-code"));
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-04, CLI-05

const allowOf = (dir) => JSON.parse(read(dir, SETTINGS)).permissions.allow;

test("CLI-04: update leaves out the entries the user removed; --restore and target add write them again", () => {
  const dir = tmpProject();
  try {
    init(dir);
    const all = allowOf(dir);
    const kept = all.filter((e) => !e.includes("npm test"));
    assert.ok(kept.length < all.length);
    write(dir, SETTINGS, `${JSON.stringify({ permissions: { allow: kept } }, null, 2)}\n`);
    const toml = read(dir, CONFIG).split("\n").filter((l) => !l.startsWith("default_mode_request_user_input")).join("\n");
    write(dir, CONFIG, toml);
    const before = treeState(dir);
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
    ok(["init", "--yes"], dir);
    assert.deepEqual(treeState(dir), before);
    const issues = JSON.parse(cli(["doctor", "--json"], dir).stdout).issues.filter((i) => [SETTINGS, CONFIG].includes(i.file));
    assert.deepEqual(issues.map((i) => i.level), ["info", "info"], "the same level for both agents");
    assert.ok(issues.every((i) => /removed by you/.test(i.message)));

    ok(["update", "--restore"], dir);
    assert.deepEqual([...allowOf(dir)].sort(), [...all].sort());
    assert.equal(tomlParse(read(dir, CONFIG)).features.default_mode_request_user_input, true);

    // The whole settings file removed: the same decision for every entry.
    fs.rmSync(path.join(dir, ".claude", "settings.json"));
    ok(["update"], dir);
    assert.equal(has(dir, SETTINGS), false);
    // A target added again starts over.
    ok(["target", "remove", "claude"], dir);
    ok(["target", "add", "claude", "--yes"], dir);
    assert.deepEqual(allowOf(dir), all);
  } finally {
    rm(dir);
  }
});

test("CLI-05: no allow entry covers a command that writes a file with --output or lets npx install a package", () => {
  const { claudeAllow } = loadRuntimeEntries();
  for (const e of claudeAllow) {
    assert.doesNotMatch(e, /^\w+\(git (diff|log|show)\b/, "git diff/log/show accept --output=<file>");
    if (/\bnpx\b/.test(e)) assert.match(e, /^(?:Bash|PowerShell)\(npx --no-install /); // 2.1.1 writes both forms (CLI-01)
  }
  for (const runner of ["vitest run", "jest", "playwright test"]) assert.ok(claudeAllow.includes(`Bash(npx --no-install ${runner} *)`));
});

test("CLI-05: update takes out the entries that left the kit, and only the ones the CLI had written", () => {
  const dir = tmpProject();
  try {
    write(dir, SETTINGS, `${JSON.stringify({ model: "x", permissions: { allow: ["Bash(git log *)"] } }, null, 2)}\n`);
    init(dir, "claude");
    // An installation made by 1.5.2: it had written these two.
    const old = ["Bash(git diff *)", "Bash(npx jest *)"];
    const s = JSON.parse(read(dir, SETTINGS));
    s.permissions.allow.push(...old, "Bash(ls)");
    write(dir, SETTINGS, `${JSON.stringify(s, null, 2)}\n`);
    const m = manifestOf(dir);
    m.config.claudeAllow.push(...old);
    setManifest(dir, m);
    const r = ok(["update"], dir);
    assert.match(r.stdout, /config \.claude\/settings\.json: -2/);
    for (const e of old) assert.ok(!allowOf(dir).includes(e) && !manifestOf(dir).config.claudeAllow.includes(e), e);
    assert.ok(allowOf(dir).includes("Bash(git log *)") && allowOf(dir).includes("Bash(ls)"), "the user's own entries stay");
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-06, CLI-08, NOVO-02: doctor

test("CLI-06: doctor accepts the user's vocabulary, frontmatter keys and existing links in an edited file, not a dead link", () => {
  const dir = tmpProject();
  try {
    init(dir, "claude");
    const skill = ".claude/skills/clean-code/SKILL.md";
    const extra = "\nWorks with Gemini too, see [mine](references/mine.md), [dir](references/) and [src](../../../src/app.js). {{ Name }}\n";
    write(dir, skill, read(dir, skill).replace("---\n", "---\nallowed-tools: Read\n") + extra);
    write(dir, ".claude/skills/clean-code/references/mine.md", "# Mine\n");
    write(dir, "src/app.js", "\n");
    const errors = () => JSON.parse(cli(["doctor", "--json"], dir).stdout).issues.filter((i) => i.level === "error" && i.file === skill);
    assert.deepEqual(errors(), []);
    fs.rmSync(path.join(dir, "src", "app.js"));
    assert.deepEqual(errors().map((i) => i.message), ["broken link: ../../../src/app.js"]);
  } finally {
    rm(dir);
  }
  // The kit itself is still held to its own rules.
  const files = new Map([[".claude/skills/x/SKILL.md", "---\nname: x\ndescription: d\nallowed-tools: Read\n---\n\nGemini [a](b.md) {{ Name }}\n"]]);
  const messages = validateRendered(files, "claude").issues.map((i) => i.message).join("\n");
  for (const re of [/forbidden term "gemini"/, /broken link: b\.md/, /leftover placeholder/, /"allowed-tools" not allowed/]) assert.match(messages, re);
});

test("NOVO-02: doctor warns about a missing CLAUDE.md and still exits with 0", () => {
  const dir = tmpProject();
  try {
    init(dir, "claude");
    fs.rmSync(path.join(dir, "CLAUDE.md"));
    const r = cli(["doctor", "--json"], dir);
    assert.deepEqual(JSON.parse(r.stdout).issues.filter((i) => i.file === "CLAUDE.md").map((i) => i.level), ["warn"]);
    assert.equal(r.status, 0, r.stdout);
    write(dir, "CLAUDE.md", "# No import\n");
    assert.equal(cli(["doctor"], dir).status, 1, "a CLAUDE.md that hides AGENTS.md is an error");
  } finally {
    rm(dir);
  }
});

/** Report `rel` as a symbolic link to `target`, for systems that refuse to create one. */
const withFakeLink = (dir, rel, target, fn) => {
  const abs = path.join(dir, rel);
  const real = { lstatSync: fs.lstatSync, readlinkSync: fs.readlinkSync, realpathSync: fs.realpathSync };
  const is = (p) => path.resolve(String(p)) === abs;
  fs.lstatSync = (p, ...rest) => (is(p) ? Object.assign(real.lstatSync(p, ...rest), { isSymbolicLink: () => true, isFile: () => false }) : real.lstatSync(p, ...rest));
  fs.readlinkSync = (p, ...rest) => (is(p) ? target : real.readlinkSync(p, ...rest));
  fs.realpathSync = (p, ...rest) => real.realpathSync(is(p) ? path.resolve(dir, target) : p, ...rest);
  try {
    return fn();
  } finally {
    Object.assign(fs, real);
  }
};

test("CLI-08: a CLAUDE.md linked to AGENTS.md is a valid pointer; any other link is refused with what to do", (t) => {
  setLang("en");
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Team\n");
    write(dir, "CLAUDE.md", "# Team\n"); // what reading through the link returns
    write(dir, "OTHER.md", "# Team\n");
    withFakeLink(dir, "CLAUDE.md", "OTHER.md", () => {
      const sync = computeSync({ projectDir: dir, targets: ["claude"], lang: "en" });
      assert.throws(() => applySync(sync, { projectDir: dir, migrateClaude: true }), /CLAUDE\.md is a symbolic link that does not point to this project's AGENTS\.md/);
      assert.equal(has(dir, ".redevkit"), false, "nothing written");
    });
    withFakeLink(dir, "CLAUDE.md", "AGENTS.md", () => {
      const sync = computeSync({ projectDir: dir, targets: ["claude"], lang: "en" });
      assert.equal(sync.claude.action, "none");
      applySync(sync, { projectDir: dir });
    });
    assert.match(read(dir, "AGENTS.md"), /REDEVKIT:BEGIN/);
    assert.equal(read(dir, "CLAUDE.md"), "# Team\n", "the link is left alone");
  } finally {
    setLang("pt-BR");
    rm(dir);
  }
  const real = tmpProject();
  try {
    try {
      fs.symlinkSync("AGENTS.md", path.join(real, "CLAUDE.md"));
    } catch {
      t.diagnostic("no permission to create symbolic links: only the simulated case ran");
      return;
    }
    init(real, "claude"); // AGENTS.md does not exist yet: the link dangles
    assert.ok(fs.lstatSync(path.join(real, "CLAUDE.md")).isSymbolicLink());
    assert.equal(cli(["doctor"], real).status, 0);
    ok(["update"], real);
    ok(["uninstall", "--yes"], real);
  } finally {
    rm(real);
  }
});

// ---------------------------------------------------------------- CLI-07

test("CLI-07: after uninstall, and after the rollback of the first init, git sees no backup and no conflict copy", (t) => {
  const dir = tmpProject();
  try {
    if (spawnSync("git", ["init", "-q"], { cwd: dir }).status !== 0) return t.skip("git not available");
    const shown = () => spawnSync("git", ["status", "--porcelain", "-uall"], { cwd: dir, encoding: "utf8" }).stdout.split("\n").filter((l) => /\.redevkit\/(backups|conflicts)/.test(l));
    write(dir, "AGENTS.md", "# Team\n");
    write(dir, SETTINGS, '{"env":{"KEY":"secret"}}\n');
    write(dir, B, mine("clean-code")); // a conflict, so there is a copy
    init(dir);
    assert.ok(has(dir, ".redevkit/conflicts"));
    ok(["rollback"], dir);
    assert.equal(has(dir, ".redevkit/.gitignore"), false);
    assert.deepEqual(shown(), []);
    init(dir);
    // Directories created by an older version have no .gitignore of their own.
    for (const d of ["backups", "conflicts"]) fs.rmSync(path.join(dir, ".redevkit", d, ".gitignore"));
    ok(["uninstall", "--yes"], dir);
    assert.deepEqual(shown(), []);
    return undefined;
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-09

test("CLI-09: the user's files are listed once; on Windows only they are written in place", (t) => {
  assert.deepEqual([...USER_FILES].sort(), [...CONTEXT_FILES, ...Object.values(CONFIG_FILES)].sort());
  if (process.platform !== "win32") return t.skip("in-place writes are Windows-only");
  const dir = tmpProject();
  const { renameSync } = fs;
  try {
    const renamed = [];
    fs.renameSync = (a, b) => {
      renamed.push(path.relative(dir, b).split(path.sep).join("/"));
      return renameSync(a, b);
    };
    for (const rel of [SETTINGS, MANIFEST]) {
      writeInside(dir, rel, "1");
      writeInside(dir, rel, "2");
      assert.equal(read(dir, rel), "2");
    }
    assert.deepEqual(renamed, [SETTINGS, MANIFEST, MANIFEST], "the manifest stays atomic (Y18)");
  } finally {
    fs.renameSync = renameSync;
    rm(dir);
  }
  return undefined;
});

test("CLI-09: a restricted settings.json keeps its access list through init (Windows)", { skip: process.platform !== "win32" && "Windows access lists" }, () => {
  const dir = tmpProject();
  try {
    write(dir, SETTINGS, '{"env":{"KEY":"secret"}}\n');
    const file = path.join(dir, ".claude", "settings.json");
    const acl = (f) => spawnSync("icacls", [f], { encoding: "utf8" }).stdout.replace(f, "").match(/\S.*:\(.*/g);
    assert.equal(spawnSync("icacls", [file, "/inheritance:r", "/grant:r", `${os.userInfo().username}:M`]).status, 0);
    const restricted = acl(file);
    // what a new file gets in the same folder: how many entries it has depends on the machine
    write(dir, ".claude/new.json", "{}\n");
    assert.notDeepEqual(acl(path.join(dir, ".claude", "new.json")), restricted);
    init(dir, "claude");
    assert.ok(allowOf(dir).length > 3, "written");
    assert.deepEqual(acl(file), restricted, "the same access list");
  } finally {
    rm(dir);
  }
});

test("CLI-09: file modes survive a write, a backup and a restore (POSIX)", { skip: process.platform === "win32" && "POSIX modes" }, () => {
  const dir = tmpProject();
  try {
    const mode = (rel) => fs.statSync(path.join(dir, ...rel.split("/"))).mode & 0o777;
    write(dir, SETTINGS, "{}\n");
    fs.chmodSync(path.join(dir, ".claude", "settings.json"), 0o600);
    init(dir, "claude");
    assert.equal(mode(SETTINGS), 0o600);
    assert.equal(mode(`.redevkit/backups/${backupsOf(dir)[0]}/${SETTINGS}`), 0o600);
    fs.rmSync(path.join(dir, ".claude", "settings.json"));
    ok(["rollback"], dir);
    assert.equal(mode(SETTINGS), 0o600, "a restored file gets the mode of its copy");
    atomicWrite(path.join(dir, "new.md"), "x");
    assert.equal(mode("new.md"), 0o666 & ~process.umask());
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-12, CLI-14, CLI-15

test("CLI-12: target add/remove both is refused without recommending both", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    for (const action of ["add", "remove"]) {
      const r = cli(["target", action, "both"], dir);
      assert.equal(r.status, 2);
      assert.match(r.stderr, /Invalid target: both\. Use claude, codex or antigravity\./);
    }
  } finally {
    rm(dir);
  }
});

test("CLI-14: a CLAUDE.md that already imports AGENTS.md is not said to hide it", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    write(dir, "CLAUDE.md", "@AGENTS.md\n\n# Mine\n");
    const r = ok(["target", "add", "claude"], dir);
    assert.match(r.stdout, /already imports AGENTS\.md/);
    assert.doesNotMatch(r.stdout, /will not read/);
    assert.equal(read(dir, "CLAUDE.md"), "@AGENTS.md\n\n# Mine\n");
    assert.doesNotMatch(ok(["update"], dir).stdout, /already imports/, "update never migrates, so it says nothing");
  } finally {
    rm(dir);
  }
});

test("CLI-15: a CLAUDE.md that copies AGENTS.md is migrated without a second block; bad markers are blamed on CLAUDE.md", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex", "pt-BR");
    const before = `${read(dir, "AGENTS.md")}\nUse tabs.\n`;
    write(dir, "AGENTS.md", before);
    write(dir, "CLAUDE.md", `${before}\nAnd only here.\n`);
    ok(["target", "add", "claude", "--yes"], dir);
    const agents = read(dir, "AGENTS.md");
    assert.equal(agents.match(/REDEVKIT:BEGIN/g).length, 1);
    assert.match(agents, /And only here\./);
    ok(["target", "remove", "claude"], dir);

    write(dir, "CLAUDE.md", agents); // an exact copy: nothing to add
    ok(["target", "add", "claude", "--yes"], dir);
    assert.equal(read(dir, "AGENTS.md").match(/And only here\./g).length, 1);
    ok(["target", "remove", "claude"], dir);

    write(dir, "CLAUDE.md", "<!-- REDEVKIT:END -->\n# Mine\n");
    const state = treeState(dir);
    const r = cli(["target", "add", "claude", "--yes"], dir);
    assert.equal(r.status, 1);
    assert.match(r.stderr, /^O CLAUDE\.md tem um bloco REDEVKIT malformado/);
    assert.deepEqual(treeState(dir), state);
    ok(["target", "add", "claude"], dir); // without the migration the file does not matter
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-16

test("CLI-16: --conflict-report never overwrites a file of the kit or of the user, also in --dry-run", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    write(dir, "src/app.js", "code\n");
    write(dir, "data.json", '{"runId":"x"}\n');
    const before = treeState(dir);
    for (const file of [MANIFEST, ".redevkit/new.json", "AGENTS.md", "CLAUDE.md", SETTINGS, CONFIG, B, B.toUpperCase(), "src/app.js", "data.json"]) {
      for (const extra of [[], ["--dry-run"]]) {
        const r = cli(["update", "--conflict-report", file, ...extra], dir);
        assert.equal(r.status, 2, `${file} ${extra}: ${r.stdout}`);
        assert.match(r.stderr, /--conflict-report does not write to/);
        assert.deepEqual(treeState(dir), before);
      }
    }
    ok(["update", "--conflict-report", "out/report.json"], dir);
    ok(["update", "--conflict-report", "out/report.json"], dir); // an earlier report is replaced
    assert.ok(JSON.parse(read(dir, "out/report.json")).runId);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-17, CLI-18

test("CLI-17: a lock that cannot be created is a permission problem, not another operation", async () => {
  const dir = tmpProject();
  const { openSync } = fs;
  setLang("en");
  try {
    fs.mkdirSync(path.join(dir, ".redevkit"));
    fs.openSync = (p, ...rest) => {
      if (String(p).endsWith("redevkit.lock")) throw Object.assign(new Error("EPERM: operation not permitted"), { code: "EPERM" });
      return openSync(p, ...rest);
    };
    await assert.rejects(acquireLock(dir, { waitMs: 50 }), /Could not create the lock \.redevkit\/redevkit\.lock: EPERM/);
  } finally {
    fs.openSync = openSync;
    setLang("pt-BR");
    rm(dir);
  }
});

test("CLI-18: a command that lost its lock while waiting stops before the first write", async () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const lock = await acquireLock(dir, { command: "uninstall" });
    try {
      write(dir, ".redevkit/redevkit.lock", `${JSON.stringify({ pid: 1, host: "other", command: "update", token: "theirs" })}\n`);
      const before = treeState(dir);
      await assert.rejects(runUninstall({ yes: true }, { log: () => {}, projectDir: dir }), /another REDEVKIT operation took over the project lock/);
      const previousManifest = manifestOf(dir);
      const sync = computeSync({ projectDir: dir, targets: ["claude", "codex"], lang: "en", previousManifest });
      assert.throws(() => applySync(sync, { projectDir: dir, previousManifest }), /took over the project lock/);
      assert.deepEqual(treeState(dir), before, "nothing written, not even a backup");
    } finally {
      lock.release();
    }
    assert.ok(has(dir, ".redevkit/redevkit.lock"), "the lock of the other command stays");
  } finally {
    setLang("pt-BR");
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-19

test("CLI-19: init and uninstall give the user's AGENTS.md back byte for byte", () => {
  const dir = tmpProject();
  try {
    for (const text of ["# Team\n\n```\na\n\n\n\nb\n```\n\n\n\nend\n", "# Team\r\n\r\n```\r\na\r\n\r\n\r\n\r\nb\r\n```\r\n"]) {
      write(dir, "AGENTS.md", text);
      init(dir);
      assert.ok(read(dir, "AGENTS.md").endsWith(text));
      assert.equal(/[^\r]\n/.test(read(dir, "AGENTS.md")), !text.includes("\r"), "one kind of line ending");
      assert.match(ok(["update"], dir).stdout, /Nothing to do/);
      ok(["uninstall", "--yes"], dir);
      assert.equal(read(dir, "AGENTS.md"), text);
      fs.rmSync(path.join(dir, "CLAUDE.md"));
    }
  } finally {
    rm(dir);
  }
  // A block in the middle: only the blank lines next to it change.
  const moved = `top\n\n\n\nx\n\n${upsertAgentsBlock(null, "Block", "en").split("\n\n## ")[0]}\n\n\nbottom\n\n\n\ny\n`;
  assert.equal(removeAgentsBlock(moved), "top\n\n\n\nx\n\nbottom\n\n\n\ny\n");
});

test("CLI-19: an AGENTS.md with only the heading init created goes with the uninstall, unless CLAUDE.md points to it", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    ok(["uninstall", "--yes"], dir);
    assert.equal(has(dir, "AGENTS.md"), false);
    init(dir, "both");
    ok(["uninstall", "--yes"], dir);
    assert.equal(read(dir, "AGENTS.md").trim(), "## Project notes");
    assert.match(read(dir, "CLAUDE.md"), /^@AGENTS\.md/);
  } finally {
    rm(dir);
  }
});

test("CLI-19: the config files keep their CRLF line endings", () => {
  const dir = tmpProject();
  try {
    write(dir, SETTINGS, '{\r\n  "model": "x"\r\n}\r\n');
    write(dir, CONFIG, '# mine\r\nmodel = "x"\r\n');
    init(dir);
    for (const f of [SETTINGS, CONFIG]) assert.doesNotMatch(read(dir, f), /[^\r]\n/, f);
    ok(["uninstall", "--yes"], dir);
    assert.equal(read(dir, CONFIG), '# mine\r\nmodel = "x"\r\n');
    assert.equal(read(dir, SETTINGS), '{\r\n  "model": "x"\r\n}\r\n');
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-20

test("CLI-20: prose about passwords and tokens is a warning, a value with a digit is an error", () => {
  const dir = tmpProject();
  const level = (text) => {
    write(dir, ".redevkit/memory/topics/a.md", text);
    return checkMemory(dir, "en").filter((i) => i.file.endsWith("topics/a.md") && /secret/.test(i.message)).map((i) => i.level);
  };
  try {
    for (const s of ["password: required field", "token: obrigatorio no header", "secret = configured via env"]) assert.deepEqual(level(s), ["warn"], s);
    for (const s of ["api_key = abcdefgh12345678", "password: 'hunter2hunter'", "TOKEN=1234567890"]) assert.deepEqual(level(s), ["error"], s);
    assert.deepEqual(level("the token expires"), []);
    assert.deepEqual(level("password: required field\napi_key = abcdefgh12345678"), ["error"], "one finding");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-21, CLI-22

test("CLI-21: a value the user changed on a marked line is the user's: update keeps it, target remove and uninstall leave it", () => {
  const dir = tmpProject();
  try {
    for (const remove of [["target", "remove", "codex"], ["uninstall", "--yes"]]) {
      init(dir);
      write(dir, CONFIG, read(dir, CONFIG).replace("10000", "50000"));
      if (remove[0] === "uninstall") {
        // An installation made by 1.5.2 did not record the value it wrote.
        const m = manifestOf(dir);
        for (const k of m.config.codexKeys) delete k.value;
        setManifest(dir, m);
      }
      const r = ok(remove, dir);
      assert.match(r.stdout, /skills\.max_context_tokens already has your value \(50000\)/);
      assert.deepEqual(JSON.parse(JSON.stringify(tomlParse(read(dir, CONFIG)))), { skills: { max_context_tokens: 50000 } });
      assert.doesNotMatch(read(dir, CONFIG), /redevkit:managed/);
      fs.rmSync(path.join(dir, ".codex"), { recursive: true });
      if (remove[0] === "target") ok(["uninstall", "--yes"], dir);
    }
    init(dir);
    write(dir, CONFIG, read(dir, CONFIG).replace("10000", "50000"));
    ok(["update"], dir);
    assert.equal(tomlParse(read(dir, CONFIG)).skills.max_context_tokens, 50000);
    assert.ok(!manifestOf(dir).config.codexKeys.some((k) => k.table === "skills"), "no longer ours");
    assert.match(ok(["update"], dir).stdout, /Nothing to do/);
  } finally {
    rm(dir);
  }
});

test("CLI-21: a new kit value replaces the old one only where the user did not change it", () => {
  const v1 = [{ table: "skills", key: "max", value: "10" }, { table: "features", key: "ask", value: "true" }];
  const v2 = [{ table: "skills", key: "max", value: "20" }, v1[1]];
  for (const start of [null, "skills = { custom = 1 }\n", "skills.custom = 1\n", "[skills]\ncustom = 1\n"]) {
    const first = mergeCodexConfig(start, v1);
    const managed = codexRecords(first.owned, v2);
    const next = mergeCodexConfig(first.text, v2, { managed });
    assert.equal(tomlParse(next.text).skills.max, 20, String(start));
    assert.deepEqual(next.updated.map((k) => k.key), ["max"]);
    assert.equal(next.owned.find((k) => k.key === "max").value, "20");
    const back = unmergeCodexConfig(next.text, next.owned);
    assert.equal(back.text, start, "undone cleanly");
    const edited = mergeCodexConfig(first.text.replace(/max = 10/, "max = 15"), v2, { managed });
    assert.equal(tomlParse(edited.text).skills.max, 15, String(start));
    assert.deepEqual(edited.kept.map((k) => k.userValue), [15]);
  }
});

test("CLI-22: the config counts are keys, the same when adding and when removing", () => {
  const dir = tmpProject();
  try {
    const added = /config \.codex\/config\.toml: \+(\d+)/.exec(init(dir).stdout)[1];
    const removed = /config \.codex\/config\.toml: -(\d+) \(file removed\)/.exec(ok(["target", "remove", "codex"], dir).stdout)[1];
    assert.equal(added, removed);
    // Only a header of ours is left: still removed on uninstall.
    init(dir, "codex");
    write(dir, CONFIG, `[skills]   ${MARK}\n`);
    ok(["uninstall", "--yes"], dir);
    assert.equal(has(dir, CONFIG), false);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- CLI-25, CLI-26

test("CLI-25: a manifest with the old context fields is accepted, and the next write drops them", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    assert.equal(manifestOf(dir).context, undefined);
    setManifest(dir, { ...manifestOf(dir), version: "1.5.2-rc.1", context: { agentsBlockHash: "x", claudePointer: false } });
    ok(["status"], dir);
    ok(["update"], dir);
    assert.equal(manifestOf(dir).context, undefined);
  } finally {
    rm(dir);
  }
});

test("CLI-26: empty values are usage errors, never the defaults", () => {
  const dir = tmpProject();
  try {
    for (const args of [["init", "--yes", "--target="], ["init", "--yes", "--lang="], ["init", "", "--yes"], ["init", "--dry-run", "--target", ""]]) {
      const r = cli(args, dir);
      assert.equal(r.status, 2, args.join(" "));
      assert.deepEqual(fs.readdirSync(dir), []);
    }
    write(dir, "AGENTS.md", "# Team\n");
    init(dir, "codex");
    for (const args of [["rollback", "--backup="], ["update", "--conflict-report="]]) assert.equal(cli(args, dir).status, 2, args.join(" "));
    assert.equal(installed(dir), true, "rollback did not fall back to the last operation");
  } finally {
    rm(dir);
  }
});

test("CLI-26: a file where a directory must be is reported as such, also in --dry-run", () => {
  const dir = tmpProject();
  try {
    write(dir, "afile", "x");
    for (const target of ["afile", "afile/sub"]) {
      for (const extra of [["--yes"], ["--dry-run"]]) {
        const r = cli(["init", target, ...extra], dir);
        assert.equal(r.status, 2, `${target} ${extra}`);
        assert.match(r.stderr, /afile existe, mas não é um diretório/);
      }
    }
    write(dir, ".redevkit", "x");
    for (const args of [["init", "--yes"], ["init", "--dry-run"], ["update"]]) {
      const r = cli(args, dir);
      assert.notEqual(r.status, 0);
      assert.match(r.stderr, /\.redevkit existe, mas não é um diretório/, args.join(" "));
    }
    assert.equal(read(dir, ".redevkit"), "x");
    ok(["init", "new/sub", "--yes", "--target", "codex"], (fs.rmSync(path.join(dir, ".redevkit")), dir));
  } finally {
    rm(dir);
  }
});

test("CLI-26: an npm answer that is not package data is not called offline", async () => {
  const answer = (json) => fetchLatest({ fetchImpl: async () => ({ ok: true, status: 200, json }) });
  assert.equal((await answer(async () => JSON.parse("<html>"))).reason, "invalid-response");
  assert.equal((await answer(async () => null)).reason, "invalid-response");
  assert.equal((await answer(async () => ({}))).reason, "invalid-response");
  assert.equal((await answer(async () => ({ version: "9.9.9" }))).version, "9.9.9");
  const offline = await fetchLatest({ fetchImpl: async () => { throw new TypeError("fetch failed"); } });
  assert.equal(offline.reason, "offline");
});

test("CLI-26: the rollback of an uninstall answers in the language of the installation", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex", "en");
    ok(["uninstall", "--yes"], dir);
    assert.match(ok(["rollback", "--dry-run"], dir).stdout, /Would restore/);
    assert.match(ok(["rollback"], dir).stdout, /Backup \S+ restored/);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- messages

test("the two languages have the same messages with the same variables", () => {
  const src = fs.readFileSync(path.join(ROOT, "src", "core", "i18n.js"), "utf8");
  const parse = (block) => Object.fromEntries([...block.matchAll(/^ {4}(\w+): (".*"),$/gm)].map(([, k, v]) => [k, (JSON.parse(v).match(/\{\w+\}/g) ?? []).sort().join()]));
  const [pt, en] = src.split(/^ {2}en: \{$/m).map(parse);
  assert.ok(Object.keys(pt).length > 60);
  assert.deepEqual(pt, en);
});

test("mergeClaudeSettings: a removed entry is remembered as managed", () => {
  const r = mergeClaudeSettings('{"permissions":{"allow":["a"]}}', ["a", "b", "c"], { managed: ["a", "b"] });
  assert.deepEqual(r.added, ["c"]);
  assert.deepEqual(r.owned, ["a", "b", "c"]);
});
