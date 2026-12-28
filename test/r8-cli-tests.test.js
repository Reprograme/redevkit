// The rules of the CLI that no test held before the 1.5.3 audit (findings TCL-01 to TCL-18): each test here
// fails when the rule it names is taken out of src/. No test runs claude or codex.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { checkMemory, cmdArg, probe, runDoctor, which } from "../src/commands/doctor.js";
import { runInit } from "../src/commands/init.js";
import { BEGIN, END } from "../src/core/context-files.js";
import { parseFrontmatter, yamlScalar } from "../src/core/frontmatter.js";
import { allOrNothing, removeInside } from "../src/core/fsutil.js";
import { isYes, setLang } from "../src/core/i18n.js";
import { acquireLock, isStaleLock, LOCK_STALE_MS, LockBusyError } from "../src/core/lock.js";
import { checkBackup, createPlan, planRollback } from "../src/core/managed-tree.js";
import { loadManifest, newManifest } from "../src/core/manifest.js";
import { KIT_ROOT, loadKit } from "../src/core/render.js";
import { mergeClaudeSettings, mergeCodexConfig, unmergeClaudeSettings } from "../src/core/runtime-config.js";
import { compare } from "../src/core/semver.js";
import { validateAgentsBlock, validateKit, validateRendered, validateSource } from "../src/core/validate.js";
import { agentFreeEnv, cli, copy, has, inTerminal, read, rm, ROOT, tmpProject, treeState, write } from "./helpers.js";
import { checkPack } from "./pack-check.mjs";

const MANIFEST = ".redevkit/manifest.json";
const SETTINGS = ".claude/settings.json";
const SKILL = ".agents/skills/clean-code/SKILL.md";
const LOCK = ".redevkit/redevkit.lock";
const H = "a".repeat(64);
const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const init = (dir, target = "codex") => ok(["init", "--target", target, "--lang", "en", "--yes"], dir);
const project = (fn) => {
  const dir = tmpProject();
  try {
    return fn(dir);
  } finally {
    rm(dir);
  }
};
/** Same, for an async body. */
const projectAsync = async (fn) => {
  const dir = tmpProject();
  try {
    return await fn(dir);
  } finally {
    rm(dir);
  }
};
/** The findings of doctor, run in this process with the environment of agentFreeEnv: it finds no tool, so it is fast. */
const doctorIssues = async (dir, env = {}) => {
  const saved = { PATH: process.env.PATH, CODEX_HOME: process.env.CODEX_HOME };
  const { PATH, CODEX_HOME } = agentFreeEnv(env);
  try {
    Object.assign(process.env, { PATH, CODEX_HOME });
    return (await runDoctor({ json: true }, { log: () => {}, projectDir: dir })).issues;
  } finally {
    setLang("pt-BR");
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
  }
};
/** The files of the project, without the CLI's backups. */
const state = (dir) => Object.fromEntries(Object.entries(treeState(dir)).filter(([f]) => !f.startsWith(".redevkit/backups/")));

// ---------------------------------------------------------------- TCL-01: confirmations

test("TCL-01: only yes, in either language, is a yes", () => {
  for (const a of ["y", "Y", "yes", "YES", "s", "S", " sim "]) assert.equal(isYes(a), true, JSON.stringify(a));
  for (const a of ["", " ", "n", "N", "no", "nao", "não", "x", "yess", "sy", undefined, null]) assert.equal(isYes(a), false, JSON.stringify(a));
});

test("TCL-01: uninstall removes nothing when the answer is not a yes", () => project((dir) => {
  init(dir);
  const before = treeState(dir);
  for (const answer of ["n\n", "\n"]) {
    const r = inTerminal(["uninstall"], dir, answer);
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(treeState(dir), before, JSON.stringify(answer));
  }
  assert.equal(inTerminal(["uninstall"], dir, "y\n").status, 0);
  assert.equal(has(dir, MANIFEST) || has(dir, SKILL), false);
}));

test("TCL-01: init and target add leave CLAUDE.md alone when the answer is not a yes", () => {
  for (const [answer, moved] of [["n\n", false], ["y\n", true]]) {
    for (const add of [false, true]) {
      project((dir) => {
        if (add) init(dir);
        write(dir, "CLAUDE.md", "Use tabs.\n");
        const r = inTerminal(add ? ["target", "add", "claude"] : ["init", "--target", "claude", "--lang", "en"], dir, answer);
        assert.equal(r.status, 0, r.stderr);
        assert.ok(has(dir, ".claude/agents/debugger.md"), "the rest is installed either way");
        assert.equal(read(dir, "CLAUDE.md") === "Use tabs.\n", !moved, `${add ? "target add" : "init"} ${answer}`);
        assert.equal(/Use tabs\./.test(read(dir, "AGENTS.md")), moved);
      });
    }
  }
});

// ---------------------------------------------------------------- TCL-05: doctor, heartbeat, empty folders

test("TCL-05: each defect of a memory file is reported at its level", () => project((dir) => {
  const fm = (over = {}) => {
    const data = { type: "project", created: "2026-01-02", updated: "2026-01-02", ...over };
    return `---\n${Object.entries(data).filter(([, v]) => v !== undefined).map(([k, v]) => `${k}: ${v}`).join("\n")}\n---\n\ntext\n`;
  };
  const issues = (rel, text) => {
    write(dir, `.redevkit/memory/${rel}`, text);
    return checkMemory(dir, "en").filter((i) => i.file === `.redevkit/memory/${rel}`).map((i) => `${i.level}: ${i.message}`);
  };
  const topic = (text) => issues("topics/a.md", text);
  assert.deepEqual(topic(fm()), []);
  assert.deepEqual(topic("text\n"), ["error: missing frontmatter (type, created, updated)"]);
  assert.deepEqual(topic(fm({ created: undefined })), ['error: frontmatter missing "created"']);
  assert.deepEqual(topic(fm({ updated: '""' })), ['error: frontmatter missing "updated"']);
  assert.deepEqual(topic(fm({ created: "02/01/2026" })), ['error: "created" is not an ISO date']);
  assert.deepEqual(topic(fm({ updated: "2026-99-99" })), ['error: "updated" is not an ISO date']);
  assert.deepEqual(topic(fm({ updated: "2026-01-01" })), ["warn: updated is before created"]);
  assert.deepEqual(topic(fm({ type: "note" })), ["error: topic type must be user, feedback, project or reference"]);
  assert.deepEqual(issues("tech.md", fm()), ['error: type must be "tech"']);
  assert.deepEqual(issues("tech.md", fm({ type: "tech" })), []);
  assert.deepEqual(issues("system.md", fm({ type: "system" })), ['error: missing "## Invariants" section']);
}));

test("TCL-05: doctor finds what is wrong with the installation, AGENTS.md, CLAUDE.md and settings.json", () => projectAsync(async (dir) => {
  const none = cli(["doctor", "--json"], dir);
  assert.equal(none.status, 1);
  assert.ok(JSON.parse(none.stdout).issues.some((i) => i.level === "error" && i.file === MANIFEST && /not installed/.test(i.message)));

  init(dir, "claude");
  const found = async (file) => (await doctorIssues(dir)).filter((i) => i.file.startsWith(file)).map((i) => `${i.level}: ${i.message}`);
  const [agents, claude, settings] = ["AGENTS.md", "CLAUDE.md", SETTINGS].map((f) => read(dir, f));
  for (const f of ["AGENTS.md", "CLAUDE.md", SETTINGS]) assert.deepEqual(await found(f), [], f);
  const cases = [
    ["AGENTS.md", null, /^error: missing$/],
    ["AGENTS.md", "# Mine\n", /^error: REDEVKIT block missing/],
    ["AGENTS.md", `${BEGIN}\n# Mine\n`, /^error: .*malformed REDEVKIT block/],
    ["AGENTS.md", `${BEGIN}\n${"x\n".repeat(151)}${END}\n`, /^error: \d+ lines \(max 150\)$/],
    ["AGENTS.md", `${BEGIN}\n${"x".repeat(8193)}\n${END}\n`, /^error: \d+ bytes \(max 8192\)$/],
    ["CLAUDE.md", "Use pnpm.\n", /^error: does not import @AGENTS\.md$/],
    ["CLAUDE.md", `${claude}\nUse pnpm.\n`, /^warn: has content besides the pointer/],
    [SETTINGS, "{ not json", /^error: invalid JSON/],
  ];
  for (const [file, text, message] of cases) {
    if (text === null) fs.rmSync(at(dir, file));
    else write(dir, file, text);
    const list = await found(file);
    assert.equal(list.length, 1, `${file} ${message}: ${list.join(" | ")}`);
    assert.match(list[0], message);
    write(dir, file, { "AGENTS.md": agents, "CLAUDE.md": claude, [SETTINGS]: settings }[file]);
  }
  // A link to nothing (a junction, which Windows creates without a privilege).
  fs.rmSync(at(dir, "CLAUDE.md"));
  fs.symlinkSync(at(dir, "nowhere"), at(dir, "CLAUDE.md"), "junction");
  assert.deepEqual(await found("CLAUDE.md"), ["error: symbolic link to a file that does not exist"]);
}));

test("TCL-05: doctor warns that Codex does not trust the project, and says when it cannot tell", () => projectAsync(async (dir) => {
  init(dir);
  const home = at(path.dirname(dir), "codex-home");
  const codex = async () => (await doctorIssues(dir, { CODEX_HOME: home })).filter((i) => i.file === "codex").map((i) => `${i.level}: ${i.message}`);
  assert.match((await codex()).join("|"), /^info: could not read/);
  const config = (level) => write(home, "config.toml", `[projects.${JSON.stringify(fs.realpathSync(dir))}]\ntrust_level = "${level}"\n`);
  config("untrusted");
  assert.match((await codex()).join("|"), /^warn: project is not trusted in Codex/);
  config("trusted");
  assert.deepEqual(await codex(), []);
}));

test("TCL-05: probe takes no version from a program that ends with an error", () => project((dir) => {
  const win = process.platform === "win32";
  const tool = (name, code) => fs.writeFileSync(path.join(dir, win ? `${name}.cmd` : name), win ? `@echo v1\r\n@exit /b ${code}\r\n` : `#!/bin/sh\necho v1\nexit ${code}\n`, { mode: 0o755 });
  tool("works", 0);
  tool("fails", 9);
  const saved = process.env.PATH;
  try {
    process.env.PATH = dir;
    assert.equal(probe("works"), "v1");
    assert.equal(probe("fails"), null);
  } finally {
    process.env.PATH = saved;
  }
}));

test("TCL-05: the heartbeat keeps the lock of a waiting command fresh, and only its own lock", () => projectAsync(async (dir) => {
  const { setInterval: real } = globalThis;
  let beat = null;
  globalThis.setInterval = (fn, ms) => {
    beat = { fn, ms };
    return real(() => {}, 1e6);
  };
  let lock;
  try {
    lock = await acquireLock(dir, { command: "test" });
  } finally {
    globalThis.setInterval = real;
  }
  try {
    const abs = at(dir, LOCK);
    const old = new Date(Date.now() - LOCK_STALE_MS - 1000);
    const age = () => Date.now() - fs.statSync(abs).mtimeMs;
    assert.ok(beat.ms * 2 < LOCK_STALE_MS, "at least two beats before the lock counts as abandoned");
    fs.utimesSync(abs, old, old);
    beat.fn();
    assert.ok(age() < LOCK_STALE_MS / 2, "refreshed");
    const own = read(dir, LOCK);
    write(dir, LOCK, JSON.stringify({ ...JSON.parse(own), token: "another command" }));
    fs.utimesSync(abs, old, old);
    beat.fn();
    assert.ok(age() > LOCK_STALE_MS, "a lock taken over by another command is left alone");
    write(dir, LOCK, own);
  } finally {
    lock.release();
  }
  assert.equal(has(dir, ".redevkit"), false);
}));

test("TCL-05: a write that fails leaves no empty folder behind", () => project((dir) => {
  write(dir, "kept/a.txt", "a");
  const { renameSync, copyFileSync } = fs;
  const busy = () => {
    throw Object.assign(new Error("EBUSY"), { code: "EBUSY" });
  };
  try {
    fs.renameSync = busy;
    fs.copyFileSync = busy;
    assert.throws(() => allOrNothing(dir, ({ write: put }) => put("new/deep/b.txt", "b")), (err) => err.notUndone.length === 0);
  } finally {
    Object.assign(fs, { renameSync, copyFileSync });
  }
  assert.deepEqual(fs.readdirSync(dir), ["kept"]);
}));

// ---------------------------------------------------------------- TCL-09, TCL-10: pack-check

test("TCL-09: pack-check also checks when it is reached through a link", { timeout: 120000 }, () => project((dir) => {
  const link = path.join(dir, "link");
  fs.symlinkSync(ROOT, link, "junction");
  try {
    const r = spawnSync(process.execPath, [path.join(link, "test", "pack-check.mjs")], { encoding: "utf8" });
    assert.match(r.stdout, /^\d+ files in package$/m, r.stderr);
    assert.equal(r.status, 0, r.stdout);
  } finally {
    fs.unlinkSync(link); // the link, before anything deletes the folder
  }
}));

test("TCL-10: pack-check refuses a folder that package.json publishes by mistake", () => {
  const must = ["bin/redevkit.js", "src/cli.js", "kit/context/AGENTS.block.md", "LICENSE", "NOTICE", "README.md"];
  assert.deepEqual(checkPack([...must, "package.json", "README.pt-BR.md", "CHANGELOG.md"]), []);
  const extra = ["test/helpers.js", "e2e/run.mjs", "docs/aceite.md", ".github/workflows/ci.yml", "binary.js"];
  assert.deepEqual(checkPack([...must, ...extra]), extra.map((f) => `not in allowlist: ${f}`));
});

// The list compared with is a constant, so a mistake in package.json cannot widen it.
test("TCL-10: package.json publishes only what pack-check allows", () => {
  const { files } = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
  const inside = files.filter((f) => !f.startsWith("!")).map((f) => (f.endsWith("/") ? `${f}x` : f));
  assert.deepEqual(checkPack(inside).filter((p) => p.startsWith("not in allowlist")), []);
  // PKG-1: bytecode that an audit left in kit/ is git-ignored, and npm packs it unless a pattern takes it out.
  assert.deepEqual(files.filter((f) => f.startsWith("!")), ["!**/__pycache__", "!**/*.pyc"]);
});

// ---------------------------------------------------------------- TCL-13: refusals of the commands

test("TCL-13: init refuses a target or a language it does not know, and installs nothing", () => project((dir) => {
  for (const [args, message] of [[["--target", "claud", "--lang", "en"], /claud/], [["--target", "claude,cursor", "--lang", "en"], /cursor/], [["--target", "codex", "--lang", "es"], /es/]]) {
    const r = cli(["init", "--yes", ...args], dir);
    assert.equal(r.status, 2, `${args.join(" ")}: ${r.stdout}${r.stderr}`);
    assert.match(r.stderr, message);
    assert.deepEqual(fs.readdirSync(dir), []);
  }
}));

test("TCL-13: adding an installed target, or removing an absent one, is nothing to do", () => project((dir) => {
  init(dir);
  const before = treeState(dir);
  assert.match(ok(["target", "add", "codex"], dir).stdout, /codex/);
  assert.match(ok(["target", "remove", "claude"], dir).stdout, /claude/);
  assert.deepEqual(treeState(dir), before);
}));

test("TCL-13: undoing an uninstall accepts the files that were already missing before it", () => project((dir) => {
  init(dir);
  fs.rmSync(at(dir, SKILL));
  const before = state(dir);
  ok(["uninstall", "--yes"], dir);
  ok(["rollback"], dir);
  assert.deepEqual(state(dir), before);
}));

test("TCL-13: init in a new folder stops when another operation installed there in the meantime", () => projectAsync(async (base) => {
  const dir = path.join(base, "new");
  const { mkdirSync } = fs;
  let other = null;
  fs.mkdirSync = (p, ...rest) => {
    const r = mkdirSync(p, ...rest);
    if (p === dir && !other) {
      fs.mkdirSync = mkdirSync;
      init(dir);
      other = treeState(dir);
    }
    return r;
  };
  try {
    await assert.rejects(runInit(dir, { target: "claude", lang: "en", yes: true }, { log: () => {} }), (err) => err.exitCode === 1 && /changed during init/.test(err.message));
  } finally {
    fs.mkdirSync = mkdirSync;
    setLang("pt-BR");
  }
  assert.ok(other[MANIFEST], "the other operation did install");
  assert.deepEqual(treeState(dir), other);
}));

// ---------------------------------------------------------------- TCL-14: the write lock

test("TCL-14: the lock of another machine, or of a process of another user, is not an orphan", () => {
  const mtimeMs = Date.now();
  const gone = 2 ** 30; // above every pid
  assert.equal(isStaleLock({ info: { pid: gone, host: os.hostname() }, mtimeMs }), true);
  assert.equal(isStaleLock({ info: { pid: gone, host: "another-host" }, mtimeMs }), false, "its pid says nothing here");
  assert.equal(isStaleLock({ info: { pid: gone, host: "another-host" }, mtimeMs: mtimeMs - LOCK_STALE_MS - 1000 }), true, "only its age does");
  const { kill } = process;
  try {
    process.kill = () => {
      throw Object.assign(new Error("EPERM"), { code: "EPERM" });
    };
    assert.equal(isStaleLock({ info: { pid: gone, host: os.hostname() }, mtimeMs }), false);
  } finally {
    process.kill = kill;
  }
});

test("TCL-14: the lock is never written through a .redevkit that is a link", () => projectAsync(async (dir) => {
  const outside = at(path.dirname(dir), "outside");
  fs.mkdirSync(outside);
  fs.symlinkSync(outside, at(dir, ".redevkit"), "junction");
  setLang("en");
  try {
    await assert.rejects(async () => (await acquireLock(dir, { waitMs: 0 })).release(), /symbolic link/);
  } finally {
    setLang("pt-BR");
  }
  assert.deepEqual(fs.readdirSync(outside), []);
}));

test("TCL-14: an orphan lock that another command took over in the meantime is not removed", () => projectAsync(async (dir) => {
  const lock = (pid, token) => `${JSON.stringify({ pid, host: os.hostname(), command: "update", token })}\n`;
  write(dir, LOCK, lock(2 ** 30, "orphan"));
  const { readFileSync } = fs;
  // The other command replaces the orphan right after this one has read it.
  fs.readFileSync = (p, ...rest) => {
    const text = readFileSync(p, ...rest);
    if (p === at(dir, LOCK)) {
      fs.readFileSync = readFileSync;
      write(dir, LOCK, lock(process.pid, "live"));
    }
    return text;
  };
  try {
    await assert.rejects(async () => (await acquireLock(dir, { waitMs: 50 })).release(), LockBusyError);
  } finally {
    fs.readFileSync = readFileSync;
  }
  assert.equal(read(dir, LOCK), lock(process.pid, "live"));
}));

// ---------------------------------------------------------------- TCL-15: manifest and backups

test("TCL-15: a manifest of another schema, or with a hash that is not one, is invalid", () => project((dir) => {
  const m = { ...newManifest({ version: "1.0.0", targets: ["codex"], lang: "en", runId: "r" }), files: { [SKILL]: H } };
  const error = (over) => {
    write(dir, MANIFEST, JSON.stringify({ ...m, ...over }));
    return loadManifest(dir).error;
  };
  assert.equal(error({}), undefined);
  assert.match(error({ schemaVersion: 2 }), /unsupported schema/);
  assert.match(error({ files: { [SKILL]: "nope" } }), /unsafe entry/);
}));

test("TCL-15: update never plans a write over a folder or a link at a managed path, not even with --force", () => project((dir) => {
  fs.mkdirSync(at(dir, "a.md"));
  fs.symlinkSync(at(dir, "a.md"), at(dir, "b.md"), "junction");
  for (const force of [false, true]) {
    for (const previous of [{}, { "a.md": H, "b.md": H }]) {
      const plan = createPlan({ projectDir: dir, incoming: new Map([["a.md", "x"], ["b.md", "x"]]), previous, hasManifest: true, force, restore: force });
      assert.deepEqual(plan.actions, []);
      assert.deepEqual(plan.conflicts.map((c) => c.file), ["a.md", "b.md"]);
    }
  }
}));

test("TCL-15: a backup that contradicts itself is refused", () => project((dir) => {
  const root = path.join(dir, "b");
  const saved = (over = {}) => write(root, MANIFEST, JSON.stringify({ lastRunId: "r1", files: { [SKILL]: H }, ...over }));
  const check = (meta) => () => checkBackup({ id: "b", path: root, meta });
  const refused = (meta, code, message) => assert.throws(check(meta), (err) => err.code === code && message.test(err.message), String(message));
  write(root, "AGENTS.md", "x");
  saved();
  const good = { files: ["AGENTS.md", MANIFEST], absent: ["CLAUDE.md"], managedFiles: [SKILL], previousRunId: "r1" };
  assert.deepEqual(check(good)(), good.files);
  refused({ ...good, absent: ["AGENTS.md"] }, "backupIncoherent", /both as saved and as absent/);
  refused({ ...good, previousRunId: "r0" }, "backupIncoherent", /is not the state/);
  fs.mkdirSync(at(root, "CLAUDE.md"));
  refused({ files: ["CLAUDE.md"] }, "backupIncomplete", /CLAUDE\.md is missing/);
  for (const break_ of [() => write(root, MANIFEST, "{ not json"), () => saved({ files: [] })]) {
    break_();
    refused({ files: [MANIFEST] }, "backupIncoherent", /not a readable manifest/);
  }
}));

test("TCL-15: with an unreadable manifest only the most recent backup is restored", () => {
  const b = (id, previousRunId, createdAt) => ({ id, path: id, createdAt, reason: "update", meta: { previousRunId, resultRunId: id, status: "done" } });
  const plan = (backupId) => planRollback({ projectDir: ".", backupId, state: { known: false }, backups: [b("r2", "r1", "2"), b("r1", "r0", "1")] });
  assert.equal(plan("r2").selected.id, "r2");
  assert.throws(() => plan("r1"), (err) => err.code === "rollbackUnknownState");
});

// ---------------------------------------------------------------- TCL-16: the user's settings.json and config.toml

test("TCL-16: a settings.json of another shape is refused, never rebuilt", () => {
  for (const [text, error] of [["[1]", /root is not an object/], ["null", /root is not an object/], ['{ "permissions": [] }', /permissions is not an object/], ['{ "permissions": { "allow": "x" } }', /allow is not an array/]]) {
    const r = mergeClaudeSettings(text, ["Read"]);
    assert.equal(r.ok, false, text);
    assert.match(r.error, error);
    assert.equal(r.text, undefined);
  }
});

test("TCL-16: a settings.json that was there before the CLI is not deleted with its entries", () => {
  const { text } = mergeClaudeSettings("{}", ["Read"]);
  assert.equal(unmergeClaudeSettings(text, ["Read"]).text, "{}\n");
  assert.equal(unmergeClaudeSettings(text, ["Read"], { deleteIfEmpty: true }).text, null);
  for (const [target, args] of [["claude", ["uninstall", "--yes"]], ["both", ["target", "remove", "claude"]]]) {
    project((dir) => {
      write(dir, SETTINGS, "{}\n");
      init(dir, target);
      assert.notEqual(read(dir, SETTINGS), "{}\n");
      ok(args, dir);
      assert.equal(has(dir, SETTINGS) && read(dir, SETTINGS), "{}\n", args.join(" "));
    });
  }
});

test("TCL-16: an edit of config.toml that would change anything besides the managed key is not made", () => {
  const entry = { table: "features", key: "x", value: "true" };
  const quoted = 'note = """\n[features]\n"""\n';
  const add = mergeCodexConfig(quoted, [entry]);
  assert.deepEqual([add.added, add.skipped, add.text], [[], [entry], quoted]);
  // The same for a new value: the first line that looks like ours is inside a text.
  const line = "[limits]\nn = 1   # redevkit:managed\n";
  const text = `note = """\n${line}"""\n${line}`;
  const written = { table: "limits", key: "n", value: "1" };
  const change = mergeCodexConfig(text, [{ ...written, value: "2" }], { managed: [written] });
  assert.deepEqual([change.updated, change.owned, change.text], [[], [written], text]);
});

// ---------------------------------------------------------------- TCL-17: validate-kit

test("TCL-17: each rule about the source of the kit reports the defect it is for", () => {
  const kit = loadKit();
  const found = (change) => {
    const k = structuredClone(kit);
    change({ skill: (dir) => k.skills.find((s) => s.dir === dir), persona: (name) => k.personas.find((p) => p.file === `${name}.md`) });
    return validateSource(k).filter((i) => i.level === "error").map((i) => i.message);
  };
  assert.deepEqual(found(() => {}), []);
  const cases = [
    [(k) => (k.skill("clean-code").data.context = "fork"), /^context: fork is not allowed$/],
    [(k) => (k.skill("redevkit-plan").body += "\n{{ARGS}}\n"), /^\{\{ARGS\}\} must appear exactly once \(found 2\)/],
    [(k) => (k.skill("redevkit-plan").body = "x"), /^\{\{ARGS\}\} must appear exactly once \(found 0\)/],
    [(k) => (k.skill("clean-code").body += "\n{{#claude}}\nx\n"), /^unbalanced \{\{#target\}\} blocks$/],
    [(k) => (k.persona("debugger").data.skills = "clean-code, architecture, api-patterns, rust-pro"), /^persona preloads 4 skills \(max 3\)$/],
  ];
  for (const [change, message] of cases) {
    const list = found(change);
    assert.equal(list.length, 1, `${message}: ${list.join(" | ")}`);
    assert.match(list[0], message);
  }
});

test("TCL-17: each rule about the rendered files reports the defect it is for", () => {
  const skill = (body = "", description = "x") => `---\nname: a\ndescription: ${description}\n---\n${body}\n`;
  const errors = (target, entries, opts) => validateRendered(new Map(entries), target, opts).issues.filter((i) => i.level === "error").map((i) => i.message);
  const at_ = ".claude/skills/a/SKILL.md";
  assert.deepEqual(errors("claude", [[at_, skill()]]), []);
  for (const opts of [{}, { kitRules: false, onDisk: () => true }]) { // the kit, and the project doctor reads
    assert.deepEqual(errors("claude", [[at_, skill("[x](../../../../out.md)")]], opts), ["link leaves the project: ../../../../out.md"]);
    assert.deepEqual(errors("claude", [[at_, skill("caf\uFFFD")]], opts), ["invalid UTF-8 (replacement character found)"]);
    const agent = ".codex/agents/a.toml";
    assert.deepEqual(errors("codex", [[agent, 'name = "a"\ndescription = "x"\ndeveloper_instructions = "y"\n']], opts), []);
    assert.deepEqual(errors("codex", [[agent, 'name = "a"\ndescription = ""\n']], opts), ["missing description", "missing developer_instructions"]);
    assert.match(errors("codex", [[agent, 'name = "a']], opts).join("|"), /^invalid TOML: [^|]*$/);
  }
  assert.deepEqual(errors("claude", [[".claude/agents/a.md", "---\nname: a\ndescription: x\nskills: a, b, c, d\n---\n"]]), ["more than 3 preloaded skills"]);
  const many = (n) => Array.from({ length: n }, (_, i) => [`.claude/skills/s${i}/SKILL.md`, skill("", "d".repeat(150))]);
  assert.deepEqual(errors("claude", many(80)), []);
  assert.deepEqual(errors("claude", many(81)), ["catalog descriptions total 12150 chars (limit 12000)"]);
});

test("TCL-17: the AGENTS.md block is limited in lines and in bytes", () => {
  const errors = (block) => validateAgentsBlock(block).issues.map((i) => i.message);
  assert.deepEqual(errors("x\n".repeat(150)), []);
  assert.deepEqual(errors("x\n".repeat(151)), ["151 lines (max 150)"]);
  assert.deepEqual(errors("x".repeat(8192)), []);
  assert.deepEqual(errors("é".repeat(4097)), ["8194 bytes (max 8192)"]);
});

test("TCL-17: validate-kit exits with 1 for an invalid kit, and a template keeps no placeholder", () => project((dir) => {
  const kitRoot = path.join(dir, "kit");
  copy(KIT_ROOT, kitRoot);
  const spec = "templates/en/spec.md";
  write(kitRoot, spec, `${read(kitRoot, spec)}\n{{NOPE}}\n`);
  const errors = validateKit({ kit: loadKit(kitRoot), kitRoot }).issues.filter((i) => i.level === "error");
  assert.deepEqual(errors.map((i) => `${i.file}: ${i.message}`), [".redevkit/templates/spec.md: leftover placeholder {{NOPE}}", ".redevkit/templates/spec.md: templates must not contain {{...}}"]);
  // The command reads the kit of its own package: the same file is changed as it is read.
  const spoil = `import fs from "node:fs"; const { readFileSync } = fs; fs.readFileSync = (p, ...a) => { const r = readFileSync(p, ...a); return /kit[\\\\/]templates[\\\\/]en[\\\\/]spec\\.md$/.test(String(p)) ? r + "{{NOPE}}" : r; };`;
  const run = (env) => cli(["validate-kit"], dir, env);
  assert.equal(run({}).status, 0);
  const r = run({ NODE_OPTIONS: `--import=data:text/javascript,${encodeURIComponent(spoil)}` });
  assert.match(r.stdout, /^ERROR \.redevkit\/templates\/spec\.md/m, r.stderr);
  assert.equal(r.status, 1);
}));

// ---------------------------------------------------------------- TCL-18: utilities

test("TCL-18: pre-releases follow the order of semver 2.0.0 §11", () => {
  const order = ["1.0.0-1", "1.0.0-2", "1.0.0-10", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc", "1.0.0-rc.1", "1.0.0", "1.0.1-0"];
  for (const [i, a] of order.entries()) for (const [j, b] of order.entries()) assert.equal(compare(a, b), Math.sign(i - j), `${a} ${b}`);
});

test("TCL-18: which skips the shell script npm puts next to the .cmd", { skip: process.platform !== "win32" && "Windows only" }, () => project((dir) => {
  for (const name of ["tool", "tool.cmd"]) write(dir, name, "x");
  const env = { PATH: dir, PATHEXT: ".COM;.EXE;.BAT;.CMD" };
  assert.equal(which("tool", env)?.toLowerCase(), path.join(dir, "tool.cmd").toLowerCase());
  assert.equal(which("tool.cmd", env)?.toLowerCase(), path.join(dir, "tool.cmd").toLowerCase());
  fs.rmSync(path.join(dir, "tool.cmd"));
  assert.equal(which("tool", env), null);
}));

test("TCL-18: a line break in an argument for cmd.exe is refused", () => {
  for (const a of ["a\nb", "a\rb", "a\r\nb", "\n"]) assert.throws(() => cmdArg(a), /line break/, JSON.stringify(a));
  assert.equal(cmdArg("a-b"), "a-b");
});

test("TCL-18: frontmatter: '' is a quote, # needs a space before it, and a text that looks typed is quoted", () => {
  const { data, errors } = parseFrontmatter("---\na: C# guide\nb: 'it''s'\nc: text # note\nd: '# kept'\n---\n");
  assert.deepEqual([data, errors], [{ a: "C# guide", b: "it's", c: "text", d: "# kept" }, []]);
  for (const s of ["no", "Yes", "on", "off", "true", "False", "null", "12", "-1.5"]) {
    assert.equal(yamlScalar(s), JSON.stringify(s), s);
    assert.equal(parseFrontmatter(`---\na: ${yamlScalar(s)}\n---\n`).data.a, s);
  }
  assert.deepEqual([yamlScalar(true), yamlScalar(12), yamlScalar("none"), yamlScalar("12px")], ["true", "12", "none", "12px"]);
});

test("TCL-18: a file the system drops in a folder does not keep it from being removed; one of the user does", () => project((dir) => {
  for (const name of ["desktop.ini", "Thumbs.db", ".DS_Store"]) {
    write(dir, "a/b/x.md", "x");
    write(dir, `a/b/${name}`, "");
    removeInside(dir, "a/b/x.md");
    assert.equal(has(dir, "a"), false, name);
  }
  write(dir, "a/b/x.md", "x");
  write(dir, "a/mine.txt", "");
  removeInside(dir, "a/b/x.md");
  assert.deepEqual(fs.readdirSync(at(dir, "a")), ["mine.txt"]);
}));
