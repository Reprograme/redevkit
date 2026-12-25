import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { PassThrough } from "node:stream";
import test from "node:test";
import { parse as tomlParse } from "smol-toml";
import { cmdLine, probe } from "../src/commands/doctor.js";
import { ask } from "../src/core/prompt.js";
import { relativeLinks } from "../src/core/validate.js";
import { appendMigratedNotes, isPointer, migratableContent, removeAgentsBlock, upsertAgentsBlock, BEGIN, END } from "../src/core/context-files.js";
import { asList, parseFrontmatter, stringifyFrontmatter } from "../src/core/frontmatter.js";
import { atomicWrite, cleanupPendingTemps, contentHash, crossesLink, hashFileIfExists, isBinary, isSafeRelative, normalizeEol, pendingTempCount, removeInside, sha256, writeInside } from "../src/core/fsutil.js";
import { setLang } from "../src/core/i18n.js";
import { isPipelineCore } from "../src/core/install.js";
import { applyPlan, createBackup, createPlan, listBackups, missingAfterPlan, nextManifestFiles, restoreBackup, RESTORED } from "../src/core/managed-tree.js";
import { loadManifest, newManifest, writeManifest } from "../src/core/manifest.js";
import { mergeClaudeSettings, mergeCodexConfig, unmergeClaudeSettings, unmergeCodexConfig } from "../src/core/runtime-config.js";
import { compare } from "../src/core/semver.js";
import { personaFile } from "../src/core/targets/codex.js";
import { has, read, rm, tmpProject, write } from "./helpers.js";

test("frontmatter: CRLF, BOM, quotes, lists, nested maps (H5)", () => {
  const src = '\uFEFF---\r\nname: x\r\ndescription: "A: b # c"\r\nlist: [a, "b c"]\r\nblock:\r\n  - one\r\n  - two\r\nmetadata:\r\n  short-description: Hi\r\nflag: false # comment\r\n---\r\nBody\r\n';
  const { data, body, errors } = parseFrontmatter(src);
  assert.deepEqual(errors, []);
  assert.equal(data.name, "x");
  assert.equal(data.description, "A: b # c");
  assert.deepEqual(data.list, ["a", "b c"]);
  assert.deepEqual(data.block, ["one", "two"]);
  assert.deepEqual(data.metadata, { "short-description": "Hi" });
  assert.equal(data.flag, false);
  assert.equal(body.trim(), "Body");
  assert.deepEqual(asList("a, b"), ["a", "b"]);
});

test("frontmatter: stringify quotes only when needed and round-trips", () => {
  const text = stringifyFrontmatter([["name", "a"], ["description", "[internal] x: y"], ["flag", false], ["paths", ["**/*.ts"]], ["metadata", { "short-description": "S" }]]);
  const { data } = parseFrontmatter(`${text}\n`);
  assert.equal(data.description, "[internal] x: y");
  assert.equal(data.flag, false);
  assert.deepEqual(data.paths, ["**/*.ts"]);
  assert.equal(data.metadata["short-description"], "S");
  assert.match(text, /^name: a$/m);
});

test("frontmatter: reports duplicate keys and unterminated blocks", () => {
  assert.ok(parseFrontmatter("---\na: 1\na: 2\n---\n").errors.length > 0);
  assert.ok(parseFrontmatter("---\na: 1\n").errors.length > 0);
});

test("safe relative paths reject traversal and absolute paths", () => {
  for (const bad of ["../x", "/etc/passwd", "C:/x", "a//b", "a/./b", ""]) assert.equal(isSafeRelative(bad), false, bad);
  assert.equal(isSafeRelative(".claude/skills/a/SKILL.md"), true);
});

test("atomic write leaves no temp files, and the cleanup of an interruption removes the in-flight one (C2)", () => {
  const dir = tmpProject();
  const rename = fs.renameSync;
  try {
    const target = path.join(dir, "sub", "file.txt");
    atomicWrite(target, "hello");
    assert.equal(fs.readFileSync(target, "utf8"), "hello");
    assert.deepEqual(fs.readdirSync(path.dirname(target)), ["file.txt"]);
    assert.equal(pendingTempCount(), 0);

    // The interruption comes between the write of the temp file and its rename over the target.
    let inFlight = null;
    fs.renameSync = (from) => {
      inFlight = { before: [pendingTempCount(), fs.existsSync(from)] };
      cleanupPendingTemps();
      inFlight.after = [pendingTempCount(), fs.existsSync(from)];
      throw Object.assign(new Error("interrupted"), { code: "EINTR" });
    };
    assert.throws(() => atomicWrite(target, "half"), /interrupted/);
    assert.deepEqual(inFlight, { before: [1, true], after: [0, false] });
    assert.equal(fs.readFileSync(target, "utf8"), "hello");
  } finally {
    fs.renameSync = rename;
    rm(dir);
  }
});

test("symlinks are never written or deleted through (C3, Y3, Y9)", (t) => {
  const dir = tmpProject();
  const outside = tmpProject("fora");
  try {
    fs.writeFileSync(path.join(outside, "victim.txt"), "keep");
    try {
      fs.symlinkSync(outside, path.join(dir, "link"), "junction");
    } catch (err) {
      t.skip(`cannot create links here (${err.code})`);
      return;
    }
    setLang("en");
    assert.equal(crossesLink(dir, path.join(dir, "link", "victim.txt")), true);
    assert.throws(() => writeInside(dir, "link/victim.txt", "x"), /symbolic link/);
    assert.throws(() => removeInside(dir, "link/victim.txt"), /symbolic link/);
    assert.equal(fs.readFileSync(path.join(outside, "victim.txt"), "utf8"), "keep");
  } finally {
    setLang("pt-BR");
    rm(dir);
    rm(outside);
  }
});

test("manifest is written with its files sorted, and validated on load", () => {
  const dir = tmpProject();
  try {
    const m = newManifest({ version: "1.0.0", targets: ["claude"], lang: "en", runId: "r" });
    m.files = { ".claude/agents/b.md": "a".repeat(64), ".claude/agents/a.md": "b".repeat(64) };
    writeManifest(m, (rel, text) => write(dir, rel, text));
    const { manifest } = loadManifest(dir);
    assert.deepEqual(Object.keys(manifest.files), [".claude/agents/a.md", ".claude/agents/b.md"]);
    write(dir, ".redevkit/manifest.json", JSON.stringify({ ...m, files: { "../x": "a".repeat(64) } }));
    assert.match(loadManifest(dir).error, /unsafe/);
    write(dir, ".redevkit/manifest.json", "{not json");
    assert.match(loadManifest(dir).error, /not valid JSON/);
  } finally {
    rm(dir);
  }
});

test("managed tree: three-way decision table", () => {
  const dir = tmpProject();
  try {
    const h = (s) => createPlan({ projectDir: dir, incoming: new Map([["x", s]]), previous: {} }).incomingHashes.x;
    write(dir, "same.md", "v1");
    write(dir, "localonly.md", "mine");
    write(dir, "both.md", "mine");
    write(dir, "gone.md", "v1");
    write(dir, "userfile.md", "user");
    const previous = { "same.md": h("v1"), "localonly.md": h("v1"), "both.md": h("v1"), "gone.md": h("v1"), "deleted.md": h("v1") };
    const incoming = new Map([
      ["same.md", "v2"],
      ["localonly.md", "v1"],
      ["both.md", "v2"],
      ["deleted.md", "v1"],
      ["new.md", "n"],
      ["userfile.md", "upstream"],
    ]);
    const plan = createPlan({ projectDir: dir, incoming, previous, hasManifest: true });
    const byFile = (list) => list.map((x) => x.file ?? x).sort();
    assert.deepEqual(byFile(plan.actions.filter((a) => a.type === "update")), ["same.md"]);
    assert.deepEqual(byFile(plan.actions.filter((a) => a.type === "add")), ["new.md"]);
    assert.deepEqual(byFile(plan.actions.filter((a) => a.type === "delete")), ["gone.md"]);
    assert.deepEqual(byFile(plan.conflicts), ["both.md", "userfile.md"]);
    assert.deepEqual(byFile(plan.preserved), ["deleted.md", "localonly.md"]);
    applyPlan({ projectDir: dir, plan, incoming, runId: "run1" });
    assert.equal(read(dir, "same.md"), "v2");
    assert.equal(read(dir, "both.md"), "mine");
    assert.equal(read(dir, ".redevkit/conflicts/run1/both.md"), "v2");
    assert.equal(has(dir, "gone.md"), false);
    const files = nextManifestFiles(plan, previous);
    assert.equal(files["both.md"], previous["both.md"], "conflict keeps the old baseline");
    assert.equal(files["userfile.md"], undefined, "user-owned file stays unmanaged");
    const forced = createPlan({ projectDir: dir, incoming, previous, hasManifest: true, force: true });
    assert.ok(forced.actions.some((a) => a.file === "both.md" && a.type === "update"));
  } finally {
    rm(dir);
  }
});

test("backup and restore round-trip, with a safety backup", () => {
  const dir = tmpProject();
  try {
    write(dir, "a.md", "old");
    createBackup({ projectDir: dir, files: ["a.md", "missing.md"], runId: "b1" });
    write(dir, "a.md", "new");
    write(dir, "added.md", "added later");
    const r = restoreBackup({ projectDir: dir, backupId: "b1", currentManaged: ["a.md", "added.md"], runId: "r1" });
    assert.equal(read(dir, "a.md"), "old");
    assert.equal(has(dir, "added.md"), false);
    assert.ok(r.safetyBackupDir);
    assert.equal(read(dir, ".redevkit/backups/pre-rollback-r1/a.md"), "new");
    assert.equal(listBackups(dir).length, 2);
  } finally {
    rm(dir);
  }
});

test("restore removes only files the run created; untouched managed files stay", () => {
  const dir = tmpProject();
  try {
    write(dir, "kept.md", "untouched by the run");
    write(dir, "changed.md", "before");
    // Backup taken by a run that changes changed.md, adds added.md and creates new-config.toml.
    createBackup({ projectDir: dir, files: ["changed.md", "new-config.toml"], runId: "u1", manifestFiles: ["kept.md", "changed.md"], recordAbsent: true });
    write(dir, "changed.md", "after");
    write(dir, "added.md", "added by the run");
    write(dir, "new-config.toml", "x = 1\n");
    const dry = restoreBackup({ projectDir: dir, backupId: "u1", currentManaged: ["kept.md", "changed.md", "added.md"], dryRun: true });
    assert.deepEqual([...dry.remove].sort(), ["added.md", "new-config.toml"]);
    restoreBackup({ projectDir: dir, backupId: "u1", currentManaged: ["kept.md", "changed.md", "added.md"], runId: "r2" });
    assert.equal(read(dir, "kept.md"), "untouched by the run");
    assert.equal(read(dir, "changed.md"), "before");
    assert.equal(has(dir, "added.md"), false);
    assert.equal(has(dir, "new-config.toml"), false);
    // Undoing the rollback brings the post-run state back.
    restoreBackup({ projectDir: dir, backupId: "pre-rollback-r2", currentManaged: ["kept.md", "changed.md"], runId: "r3" });
    assert.equal(read(dir, "changed.md"), "after");
    assert.equal(read(dir, "added.md"), "added by the run");
    assert.equal(read(dir, "new-config.toml"), "x = 1\n");
    assert.equal(read(dir, "kept.md"), "untouched by the run");
  } finally {
    rm(dir);
  }
});

test("content hash: LF and CRLF copies of a text file hash the same; binary content is hashed raw", () => {
  const dir = tmpProject();
  try {
    const lf = "# Title\n\nação\nlast line\n";
    const crlf = lf.replace(/\n/g, "\r\n");
    assert.equal(contentHash(crlf), contentHash(lf));
    assert.equal(contentHash(Buffer.from(crlf, "utf8")), contentHash(lf), "strings and buffers agree");
    assert.equal(contentHash(lf), sha256(Buffer.from(lf, "utf8")), "an LF file hashes as its raw bytes: manifests written by 1.0.3 stay valid");
    assert.notEqual(contentHash("a\rb\n"), contentHash("a\nb\n"), "a lone CR is content, not a line ending");
    // Binary sniff: a NUL byte. CRLF bytes inside binary content are left alone.
    const bin = Buffer.from([0x89, 0x50, 0x00, 0x0d, 0x0a, 0x1a]);
    assert.equal(isBinary(bin), true);
    assert.equal(isBinary(crlf), false);
    assert.deepEqual(normalizeEol(bin), bin);
    assert.equal(contentHash(bin), sha256(bin));
    assert.equal(normalizeEol(crlf).toString("utf8"), lf);
    // On disk.
    write(dir, "lf.md", lf);
    write(dir, "crlf.md", crlf);
    assert.equal(hashFileIfExists(path.join(dir, "crlf.md")), hashFileIfExists(path.join(dir, "lf.md")));
    assert.equal(hashFileIfExists(path.join(dir, "absent.md")), undefined);
    // A manifest written by CLI <= 1.0.3 from content that had CRLF holds a raw-byte hash:
    // while the bytes on disk still match it, the file is unchanged.
    const legacy = sha256(Buffer.from(crlf, "utf8"));
    assert.notEqual(legacy, contentHash(crlf));
    assert.equal(hashFileIfExists(path.join(dir, "crlf.md"), legacy), legacy);
    assert.equal(hashFileIfExists(path.join(dir, "lf.md"), legacy), contentHash(lf), "other bytes: the content hash");
  } finally {
    rm(dir);
  }
});

test("managed tree: a CRLF checkout is not a local change, and an update still applies", () => {
  const dir = tmpProject();
  try {
    const h = (s) => sha256(Buffer.from(s, "utf8")); // what 1.0.3 recorded for LF content
    write(dir, "same.md", "v1 line\r\nmore\r\n");
    write(dir, "upstream.md", "v1 line\r\nmore\r\n");
    write(dir, "both.md", "v1 line\r\nedited by the user\r\n");
    const previous = { "same.md": h("v1 line\nmore\n"), "upstream.md": h("v1 line\nmore\n"), "both.md": h("v1 line\nmore\n") };
    const incoming = new Map([
      ["same.md", "v1 line\nmore\n"],
      ["upstream.md", "v2 line\nmore\n"],
      ["both.md", "v2 line\nmore\n"],
    ]);
    const plan = createPlan({ projectDir: dir, incoming, previous, hasManifest: true });
    assert.deepEqual(plan.unchanged, ["same.md"]);
    assert.deepEqual(plan.actions.map((a) => `${a.type} ${a.file}`), ["update upstream.md"]);
    assert.deepEqual(plan.conflicts.map((c) => c.file), ["both.md"], "a real edit is still a conflict");
    assert.deepEqual(plan.preserved, []);
  } finally {
    rm(dir);
  }
});

test("managed tree: a legacy raw-byte baseline of CRLF content is still recognized", () => {
  const dir = tmpProject();
  try {
    // CLI <= 1.0.3 run from a kit whose files had CRLF: the manifest holds the raw-byte hash.
    const v1 = "v1 line\r\nmore\r\n";
    const legacy = sha256(Buffer.from(v1, "utf8"));
    write(dir, "kept.md", v1); // bytes as installed
    write(dir, "relf.md", "v1 line\nmore\n"); // same content, checked out with LF
    write(dir, "next.md", v1);
    const previous = { "kept.md": legacy, "relf.md": legacy, "next.md": legacy };
    const incoming = new Map([
      ["kept.md", v1],
      ["relf.md", v1],
      ["next.md", "v2 line\r\nmore\r\n"],
    ]);
    const plan = createPlan({ projectDir: dir, incoming, previous, hasManifest: true });
    assert.deepEqual(plan.unchanged, ["kept.md", "relf.md"], "same version: nothing to do");
    assert.deepEqual(plan.actions.map((a) => `${a.type} ${a.file}`), ["update next.md"], "unchanged locally, changed upstream: updated");
    assert.deepEqual(plan.conflicts, []);
    const files = nextManifestFiles(plan, previous);
    assert.equal(files["kept.md"], contentHash(v1), "the manifest moves to content hashes");
    assert.equal(files["next.md"], contentHash("v2 line\nmore\n"));
  } finally {
    rm(dir);
  }
});

test("managed tree: restore re-adds only the missing managed files", () => {
  const dir = tmpProject();
  try {
    const h = (s) => contentHash(s);
    write(dir, "edited.md", "mine");
    write(dir, "both.md", "mine");
    const previous = { "deleted.md": h("v1"), "deleted-changed.md": h("v1"), "edited.md": h("v1"), "both.md": h("v1") };
    const incoming = new Map([
      ["deleted.md", "v1"],
      ["deleted-changed.md", "v2"],
      ["edited.md", "v1"],
      ["both.md", "v2"],
    ]);
    // Plain update: a deletion is honoured.
    const plain = createPlan({ projectDir: dir, incoming, previous, hasManifest: true });
    assert.deepEqual(plain.actions, []);
    assert.deepEqual(missingAfterPlan(plain), ["deleted-changed.md", "deleted.md"]);
    assert.equal(nextManifestFiles(plain, previous)["deleted.md"], previous["deleted.md"], "a deleted file stays managed");
    // --restore: both missing files come back; local edits and conflicts are left alone.
    const plan = createPlan({ projectDir: dir, incoming, previous, hasManifest: true, restore: true });
    assert.deepEqual(plan.actions.map((a) => `${a.type} ${a.file} ${a.reason}`), [`add deleted-changed.md ${RESTORED}`, `add deleted.md ${RESTORED}`]);
    assert.deepEqual(plan.preserved.map((p) => p.file), ["edited.md"]);
    assert.deepEqual(plan.conflicts.map((c) => c.file), ["both.md"]);
    assert.deepEqual(missingAfterPlan(plan), []);
    applyPlan({ projectDir: dir, plan, incoming, runId: "r1" });
    assert.equal(read(dir, "deleted.md"), "v1");
    assert.equal(read(dir, "deleted-changed.md"), "v2", "restored at the new version");
    assert.equal(read(dir, "edited.md"), "mine");
    assert.equal(read(dir, "both.md"), "mine");
    assert.equal(nextManifestFiles(plan, previous)["deleted-changed.md"], h("v2"));
  } finally {
    rm(dir);
  }
});

test("pipeline core files: redevkit-* skills, audits and templates; knowledge skills and personas are optional", () => {
  for (const rel of [
    ".claude/skills/redevkit-plan/SKILL.md",
    ".claude/skills/redevkit-plan/references/plan-stage.md",
    ".agents/skills/redevkit-memanager/SKILL.md",
    ".agents/skills/redevkit-deploy/agents/openai.yaml",
    ".redevkit/audits/checklist.py",
    ".redevkit/templates/memory/active.md",
  ]) assert.equal(isPipelineCore(rel), true, rel);
  for (const rel of [
    ".claude/skills/clean-code/SKILL.md",
    ".agents/skills/api-patterns/references/rest.md",
    ".claude/skills/debugger/SKILL.md",
    ".claude/agents/debugger.md",
    ".codex/agents/debugger.toml",
    ".redevkit/.gitignore",
  ]) assert.equal(isPipelineCore(rel), false, rel);
});

test("ask(): Ctrl+C exits 130, end of input cancels, an answer is trimmed", async () => {
  const tty = () => {
    const input = new PassThrough();
    input.isTTY = true;
    input.setRawMode = () => {};
    const output = new PassThrough();
    output.isTTY = true;
    output.columns = 80;
    return { input, output };
  };
  const run = async (feed) => {
    const s = tty();
    setTimeout(() => feed(s.input), 10);
    try {
      return { answer: await ask("q? ", s) };
    } catch (err) {
      return { exitCode: err.exitCode };
    }
  };
  assert.deepEqual(await run((i) => i.write("\x03")), { exitCode: 130 });
  assert.deepEqual(await run((i) => i.end()), { exitCode: 1 });
  assert.deepEqual(await run((i) => i.write(" both \r")), { answer: "both" });
});

test("doctor probe runs .cmd shims whose path has spaces (Windows)", (t) => {
  assert.equal(cmdLine("C:\\Program Files\\nodejs\\npm.cmd", ["--version"]), '""C:\\Program Files\\nodejs\\npm.cmd" --version"');
  if (process.platform !== "win32") {
    t.skip("cmd.exe shims are Windows-only");
    return;
  }
  const dir = tmpProject("bin com espaço");
  const savedPath = process.env.PATH;
  try {
    fs.writeFileSync(path.join(dir, "redevkit-fake-tool.cmd"), "@echo fake-tool 1.2.3\r\n");
    process.env.PATH = `${dir}${path.delimiter}${savedPath}`;
    assert.equal(probe("redevkit-fake-tool"), "fake-tool 1.2.3");
  } finally {
    process.env.PATH = savedPath;
    rm(dir);
  }
});

test("validator does not crash on a link with a malformed %-escape", () => {
  assert.deepEqual(relativeLinks("See [a](100%.md) and [b](x%20y.md)."), ["100%.md", "x y.md"]);
});

test("AGENTS.md block: insert, update and remove are idempotent", () => {
  const created = upsertAgentsBlock(null, "Block v1", "pt-BR");
  assert.ok(created.startsWith(BEGIN));
  assert.match(created, /## Notas do projeto/);
  assert.equal(upsertAgentsBlock(created, "Block v1", "pt-BR"), created);
  const user = "# Mine\n\nKeep me.\n";
  const inserted = upsertAgentsBlock(user, "Block v1", "en");
  assert.ok(inserted.includes("Keep me."));
  const updated = upsertAgentsBlock(inserted, "Block v2", "en");
  assert.ok(updated.includes("Block v2") && !updated.includes("Block v1"));
  assert.equal(updated.split(END).length, 2);
  const removed = removeAgentsBlock(updated);
  assert.equal(removed.trim(), user.trim());
  assert.throws(() => upsertAgentsBlock(`${END}\n${BEGIN}`, "x", "en"), /malformed/);
});

test("CLAUDE.md migration helpers", () => {
  const pointers = ["@AGENTS.md\n\nLeia o AGENTS.md.\n", "@AGENTS.md\n\nRead AGENTS.md.\n"];
  assert.equal(isPointer("@AGENTS.md\r\n\r\nLeia o AGENTS.md.", pointers), true);
  assert.equal(isPointer("# Rules\nUse tabs", pointers), false);
  assert.equal(migratableContent("@AGENTS.md\n# Rules\n@docs/x.md\n"), "# Rules\n@docs/x.md");
  const out = appendMigratedNotes("block\n", "# Rules", "pt-BR", "2026-11-06");
  assert.match(out, /## Notas do projeto \(migrado de CLAUDE.md em 2026-11-06\)\n\n# Rules/);
});

test("settings.json merge: absent, existing, invalid, user entries (D51)", () => {
  const entries = ["Bash(git status *)", "Bash(npm test *)"];
  const created = mergeClaudeSettings(null, entries);
  assert.equal(created.ok && created.created, true);
  assert.deepEqual(JSON.parse(created.text).permissions.allow, entries);
  const existing = JSON.stringify({ model: "x", permissions: { allow: ["Bash(npm test *)", "Read"], deny: ["Bash(rm *)"] } });
  const merged = mergeClaudeSettings(existing, entries);
  const data = JSON.parse(merged.text);
  assert.deepEqual(merged.added, ["Bash(git status *)"]);
  assert.equal(data.model, "x");
  assert.deepEqual(data.permissions.deny, ["Bash(rm *)"]);
  assert.equal(mergeClaudeSettings("{ invalid", entries).ok, false);
  assert.equal(mergeClaudeSettings('{"permissions": []}', entries).ok, false);
  const un = unmergeClaudeSettings(merged.text, merged.added);
  assert.deepEqual(JSON.parse(un.text).permissions.allow, ["Bash(npm test *)", "Read"]);
  assert.equal(unmergeClaudeSettings(created.text, entries, { deleteIfEmpty: true }).text, null);
});

test("config.toml merge: absent, existing with comments, user value, invalid (D51)", () => {
  const entries = [
    { table: "features", key: "default_mode_request_user_input", value: "true" },
    { table: "skills", key: "max_context_tokens", value: "10000" },
  ];
  const fresh = mergeCodexConfig(null, entries);
  assert.equal(fresh.ok, true);
  assert.deepEqual(JSON.parse(JSON.stringify(tomlParse(fresh.text))), { features: { default_mode_request_user_input: true }, skills: { max_context_tokens: 10000 } });
  const user = '# my config\nmodel = "gpt"\n\n[features]\n# keep this comment\nweb_search = true\n\n[skills]\nmax_context_tokens = 4000\n';
  const merged = mergeCodexConfig(user, entries);
  assert.equal(merged.ok, true);
  assert.match(merged.text, /# keep this comment/);
  assert.equal(tomlParse(merged.text).skills.max_context_tokens, 4000, "user value wins");
  assert.equal(merged.kept[0].key, "max_context_tokens");
  assert.equal(tomlParse(merged.text).features.default_mode_request_user_input, true);
  assert.equal(mergeCodexConfig(merged.text, entries).changed, false, "idempotent");
  const un = unmergeCodexConfig(merged.text);
  assert.equal(un.text, user.replace(/\n$/, "") + "\n");
  assert.equal(unmergeCodexConfig(fresh.text).text, null);
  assert.equal(mergeCodexConfig("[broken", entries).ok, false);
  // Tables defined through dotted keys get dotted managed lines; a re-run must recognize them as
  // ours, not report them as the user's values.
  const dotted = mergeCodexConfig('model = "x"\nskills.enabled = true\n\n[features.sub]\nq = 1\n', entries);
  assert.equal(dotted.ok, true, dotted.error);
  assert.equal(dotted.added.length, 2);
  const again = mergeCodexConfig(dotted.text, entries);
  assert.equal(again.changed, false);
  assert.deepEqual(again.kept, [], "our own dotted keys are not the user's values");
  assert.equal(unmergeCodexConfig(dotted.text).text, 'model = "x"\nskills.enabled = true\n\n[features.sub]\nq = 1\n');
});

test("persona TOML round-trips bodies with ''' and quotes (H6)", () => {
  const body = "Line with ''' and \"\"\" and \\ backslash\nSecond line\n";
  const text = personaFile({ name: "p", description: 'Says "hi"' }, body);
  const parsed = tomlParse(text);
  assert.equal(parsed.name, "p");
  assert.equal(parsed.description, 'Says "hi"');
  assert.equal(parsed.developer_instructions, body);
});

test("semver compare (C1)", () => {
  assert.equal(compare("1.10.0", "1.9.0"), 1);
  assert.equal(compare("1.0.0-rc.1", "1.0.0"), -1);
  assert.equal(compare("1.0.0-rc.2", "1.0.0-rc.10"), -1);
  assert.equal(compare("v2.0.0", "2.0.0"), 0);
  assert.throws(() => compare("x", "1.0.0"));
});
