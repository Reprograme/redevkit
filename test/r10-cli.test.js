// Regression tests of the sweep of 1.5.3, CLI. Killed processes are simulated by a preloaded module.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { checkMemory } from "../src/commands/doctor.js";
import { acquireLock } from "../src/core/lock.js";
import { cli, has, read, rm, tmpProject, write } from "./helpers.js";

const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const preloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r10-"));
after(() => fs.rmSync(preloadDir, { recursive: true, force: true }));
const killer = path.join(preloadDir, "kill.mjs");
// Dies right before the first rename or copy to a path that matches KILL_AT.
fs.writeFileSync(killer, `import fs from "node:fs";
for (const k of ["renameSync", "copyFileSync"]) { const real = fs[k]; fs[k] = (...a) => { if (new RegExp(process.env.KILL_AT).test(String(a[1]).replace(/\\\\/g, "/"))) process.reallyExit(137); return real(...a); }; }
`);
const killed = (args, dir, where) => {
  const r = cli(args, dir, { NODE_OPTIONS: `--import=${pathToFileURL(killer).href}`, KILL_AT: where });
  assert.equal(r.status, 137, r.stderr + r.stdout);
  fs.rmSync(at(dir, ".redevkit/redevkit.lock"), { force: true });
};
const run = (args, dir) => { const r = cli(args, dir); assert.equal(r.status, 0, r.stderr + r.stdout); return r; };
const inProject = (fn) => async () => { const dir = tmpProject(); try { await fn(dir); } finally { rm(dir); } };
const INIT = ["init", "--target", "claude", "--lang", "en", "--yes"];

for (const file of ["AGENTS.md", "CLAUDE.md"]) {
  test(`init killed before it writes ${file} and repeated keeps the notes of CLAUDE.md`, inProject((dir) => {
    write(dir, "AGENTS.md", "# Mine\n");
    write(dir, "CLAUDE.md", "# Claude\n\nuse tabs\n");
    killed(INIT, dir, `[^/]*(?<!backups/.*)/${file}$`);
    run(INIT, dir);
    assert.match(read(dir, "AGENTS.md"), /use tabs/);
    assert.equal(read(dir, "AGENTS.md").match(/use tabs/g).length, 1);
  }));
}

for (const [own, notes] of [[true, false], [false, false], [true, true], [false, true]]) {
  test(`init killed before the manifest and repeated still owns its allow entries (settings.json of the user: ${own}, AGENTS.md: ${notes})`, inProject((dir) => {
    const mine = '{\n  "permissions": {\n    "allow": [\n      "Bash(ls *)"\n    ]\n  }\n}\n';
    if (own) write(dir, ".claude/settings.json", mine);
    if (notes) write(dir, "AGENTS.md", "# Project\n\nuse tabs\n"); // something to save: this init has a backup
    killed(INIT, dir, "\\.redevkit/manifest\\.json$");
    run(INIT, dir);
    run(["uninstall", "--yes"], dir);
    if (own) assert.equal(read(dir, ".claude/settings.json"), mine);
    else assert.equal(has(dir, ".claude/settings.json"), false);
  }));
}

test("a command that waited for a lock whose folder was removed goes on", inProject(async (dir) => {
  const first = await acquireLock(dir, { command: "a" });
  const { spawn } = await import("node:child_process");
  const code = `const { acquireLock } = await import(${JSON.stringify(new URL("../src/core/lock.js", import.meta.url).href)}); (await acquireLock(process.argv[1], { command: "b", onWait: () => console.log("waiting") })).release(); console.log("done");`;
  const p = spawn(process.execPath, ["--input-type=module", "-e", code, dir]);
  let out = "";
  p.stderr.on("data", (d) => (out += d));
  p.stdout.on("data", (d) => { out += d; if (/waiting/.test(String(d))) first.release(); });
  assert.equal(await new Promise((r) => p.on("close", r)), 0, out);
  assert.match(out, /done/);
}));

test("CLAUDE.md as a link checked out as text is left alone and reported", inProject((dir) => {
  write(dir, "AGENTS.md", "# Mine\n");
  write(dir, "CLAUDE.md", "AGENTS.md");
  const r = run(INIT, dir);
  assert.match(r.stdout + r.stderr, /core\.symlinks=false/);
  assert.equal(read(dir, "CLAUDE.md"), "AGENTS.md");
  assert.doesNotMatch(read(dir, "AGENTS.md"), /migrated from/);
  assert.equal(cli(["doctor"], dir).status, 1);
  fs.rmSync(at(dir, "CLAUDE.md"));
  run(["update"], dir);
  assert.equal(cli(["doctor"], dir).status, 0);
}));

test("doctor: an import of AGENTS.md inside a line counts, one in code does not", inProject((dir) => {
  run(INIT, dir);
  for (const [text, status] of [["Read @AGENTS.md first.\n", 0], ["- @./AGENTS.md\n", 0], ["Do not use `@AGENTS.md`\n", 1], ["```\n@AGENTS.md\n```\n", 1], ["me@AGENTS.md\n", 1], ["@AGENTS.md.bak\n", 1],
    ["@AGENTS.md#rules\n", 0], ["Follow @AGENTS.md, always.\n", 1], ["See @AGENTS.md.\n", 1], ["<!-- @AGENTS.md -->\n", 1], ["````\n```\n```\n@AGENTS.md\n````\n", 1], ["```\nx\n```\n@AGENTS.md\n", 0]]) {
    write(dir, "CLAUDE.md", text);
    assert.equal(cli(["doctor"], dir).status, status, text);
  }
}));

test("doctor: the 32 KiB limit of AGENTS.md is Codex's", inProject((dir) => {
  write(dir, "AGENTS.md", `# n\n${"a line of notes\n".repeat(3000)}`);
  run(INIT, dir);
  assert.equal(cli(["doctor"], dir).status, 0);
  run(["target", "add", "codex"], dir);
  assert.equal(cli(["doctor"], dir).status, 1);
}));

test("doctor: secrets in Portuguese, tokens of providers, URLs", inProject((dir) => {
  const level = (line) => {
    write(dir, ".redevkit/memory/topics/a.md", `${line}\n`);
    const l = checkMemory(dir, "en").filter((i) => i.file.endsWith("topics/a.md") && /possible secret/.test(i.message)).map((i) => i.level);
    return l.includes("error") ? "error" : l[0] ?? null;
  };
  const cases = {
    error: ["- **Senha**: abc1234567890", "senha=abc1234567890", "Chave da API: abc1234567890", "| Senha | abc1234567890 |", `${"sk_li"}ve_51HabcdefGHIJKLmnopqr`, `glp${"at"}-abcdefghij1234567890`, `gh${"o"}_abcdefghijABCDEFGHIJ1234567890`, "redis://:s3nhaReal@localhost", "mongodb://root:Xy7Kq9ZzQ1@db.prod.com",
      "postgres://app:$ecretPa55word@db.internal/prod", "postgres://app:$2024abc@db/prod", "SENHA_BANCO=abc12345xyz", "senha do banco: abc12345xyz"],
    warn: ["postgres://user:password@localhost", "- Senha: argon2id-v19", "Segredo: rotaciona-90-dias", "Reset de senha: expira_em_30_minutos",
      "postgres://app:[S3cret]@db/prod", "postgres://app:{abc123}@db/prod", "postgres://app:%ABC123%@db/prod"],
    null: ["postgres://${DB_USER}:${DB_PASSWORD}@${DB_HOST}/app", "https://<user>:<password>@<host>", "postgres://app:$DB_PASS2@db/prod", "postgres://app:{{ vault.db1 }}@db/prod",
      `Chave de acesso: ${"35261212".repeat(6).slice(0, 44)}`, "redis://user:***@host", "- Senha: mínimo de 12 caracteres", "sk-something-very-long-kebab-name-here", "git@github.com:org/repo.git"],
  };
  for (const [want, lines] of Object.entries(cases)) for (const line of lines) assert.equal(String(level(line)), want, line);
}));

test("uninstall over an invalid settings.json says that the entries stay and how to take them out", inProject((dir) => {
  run(INIT, dir);
  const good = read(dir, ".claude/settings.json");
  write(dir, ".claude/settings.json", "{ bad");
  assert.match(run(["uninstall", "--yes"], dir).stdout, /entries stay in it/);
  run(["rollback"], dir);
  write(dir, ".claude/settings.json", good);
  run(["uninstall", "--yes"], dir);
  assert.equal(has(dir, ".claude/settings.json"), false);
}));

test("doctor: punctuation after the path of the active feature is not part of it", inProject((dir) => {
  write(dir, "specs/001-foo/spec.md", "# x\n");
  for (const [line, bad] of [["- Feature: specs/001-foo.", false], ["- Feature: specs/001-foo, em andamento", false], ["- Feature: `specs/001-foo`", false], ["- Feature: specs/001-foo", false], ["- Feature: specs/002-bar.", true]]) {
    write(dir, ".redevkit/memory/active.md", `${line}\n`);
    assert.equal(checkMemory(dir, "en").some((i) => /active feature/.test(i.message)), bad, line);
  }
}));

test("an operation cut short before the manifest keeps the ownership of the Codex keys", inProject((dir) => {
  const args = ["init", "--target", "codex", "--lang", "en", "--yes"];
  run(args, dir);
  // As if the kit of the installed version had another value.
  const [man, toml] = [".redevkit/manifest.json", ".codex/config.toml"];
  write(dir, toml, read(dir, toml).replace("10000", "9000"));
  write(dir, man, read(dir, man).replace('"10000"', '"9000"'));
  killed(["update"], dir, "[^/]*(?<!backups/.*)/\\.redevkit/manifest\\.json$");
  assert.match(read(dir, toml), /10000/);
  assert.doesNotMatch(run(["update"], dir).stdout, /has your value/);
  run(["uninstall", "--yes"], dir);
  assert.equal(has(dir, toml), false);
}));
