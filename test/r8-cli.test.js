// Regression tests for the 1.5.3 audit of the CLI (findings CLI-01 to CLI-19 and the ones linked to them:
// DOC-01, DOC-07, DOC-17, PTE-01, REL-14, REL-19, TCL-02, TCL-19). Killed processes are simulated by a
// module preloaded into the CLI (NODE_OPTIONS --import). No test here runs claude or codex.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { checkMemory, codexTrust } from "../src/commands/doctor.js";
import { appendMigratedNotes, upsertAgentsBlock } from "../src/core/context-files.js";
import { setLang } from "../src/core/i18n.js";
import { createBackup, createPlan, restoreBackup } from "../src/core/managed-tree.js";
import { KIT_ROOT, loadKit, loadRuntimeEntries, renderAll } from "../src/core/render.js";
import { mergeClaudeSettings, mergeCodexConfig, unmergeCodexConfig } from "../src/core/runtime-config.js";
import { validateSource } from "../src/core/validate.js";
import { BIN, cli, has, inTerminal, read, ROOT, rm, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const SETTINGS = ".claude/settings.json";
const CONFIG = ".codex/config.toml";
const CLAUDE_SKILL = ".claude/skills/clean-code/SKILL.md";
const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const json = (v) => `${JSON.stringify(v, null, 2)}\n`;
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const init = (dir, target = "both", lang = "en") => ok(["init", "--target", target, "--lang", lang, "--yes"], dir);
const backupsOf = (dir) => fs.readdirSync(at(dir, ".redevkit/backups")).filter((b) => b !== ".gitignore").sort();
const metaOf = (dir, id) => JSON.parse(read(dir, `.redevkit/backups/${id}/_backup.json`));
const newest = (dir, prefix = "") => backupsOf(dir).filter((b) => b.startsWith("pre-rollback-") === (prefix !== "")).at(-1);
const unlock = (dir) => fs.rmSync(at(dir, ".redevkit/redevkit.lock"), { force: true }); // left by a killed process
const issuesOf = (dir) => JSON.parse(cli(["doctor", "--json"], dir).stdout).issues;

const preloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-preload-"));
after(() => fs.rmSync(preloadDir, { recursive: true, force: true }));
const preload = (name, code) => {
  const file = path.join(preloadDir, name);
  fs.writeFileSync(file, code);
  return { NODE_OPTIONS: `--import=${pathToFileURL(file).href}` };
};
/** Dies, without any cleanup, right before the nth write of a file whose path matches KILL_AT. */
const KILLER = preload(
  "kill.mjs",
  `import fs from "node:fs";
let left = Number(process.env.KILL_NTH);
const re = new RegExp(process.env.KILL_AT);
const { renameSync, copyFileSync } = fs;
const check = (p) => { if (re.test(String(p).replace(/\\\\/g, "/")) && --left === 0) process.reallyExit(137); };
fs.renameSync = (a, b) => { check(b); return renameSync(a, b); };
fs.copyFileSync = (a, b, m) => { check(b); return copyFileSync(a, b, m); };
`,
);
const killed = (args, dir, where, nth) => {
  const r = cli(args, dir, { ...KILLER, KILL_AT: where, KILL_NTH: String(nth) });
  assert.equal(r.status, 137, `${args.join(" ")} was killed: ${r.stderr}${r.stdout}`);
  unlock(dir);
};

// ---------------------------------------------------------------- rollback

test("CLI-01: undoing the rollback of an uninstall or of a target removal keeps the file those had kept", () => {
  const cases = [
    [["uninstall", "--yes"], CLAUDE_SKILL],
    [["target", "remove", "codex"], ".agents/skills/clean-code/SKILL.md"],
  ];
  for (const [op, file] of cases) {
    const dir = tmpProject();
    try {
      init(dir);
      write(dir, file, `${read(dir, file)}\nMY LOCAL RULE\n`);
      ok(op, dir);
      assert.match(read(dir, file), /MY LOCAL RULE/);
      const reached = Object.keys(treeState(dir)).filter((f) => !f.startsWith(".redevkit/backups/"));
      ok(["rollback"], dir);
      ok(["rollback", "--backup", newest(dir, "pre")], dir);
      assert.match(read(dir, file), /MY LOCAL RULE/, op.join(" "));
      assert.deepEqual(Object.keys(treeState(dir)).filter((f) => !f.startsWith(".redevkit/backups/")), reached, "and the rest is as the operation left it");
    } finally {
      rm(dir);
    }
  }
});

test("TCL-19: undoing a rollback leaves the files the user created after it", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Mine\n");
    init(dir, "codex");
    ok(["rollback"], dir);
    write(dir, "CLAUDE.md", "# My own memory\n");
    write(dir, SETTINGS, '{ "model": "x" }\n');
    ok(["rollback", "--backup", newest(dir, "pre")], dir);
    assert.equal(read(dir, "CLAUDE.md"), "# My own memory\n");
    assert.equal(read(dir, SETTINGS), '{ "model": "x" }\n');
    assert.ok(has(dir, MANIFEST), "the redo itself worked");
    assert.match(read(dir, "AGENTS.md"), /REDEVKIT:BEGIN[\s\S]*# Mine/);
  } finally {
    rm(dir);
  }
});

test("TCL-19: so does a managed file that was missing at the rollback and came back since", () => {
  const dir = tmpProject();
  try {
    write(dir, "a.md", "old");
    createBackup({ projectDir: dir, files: ["a.md"], runId: "u1", manifestFiles: ["a.md", "gone.md"], recordAbsent: true });
    write(dir, "a.md", "new");
    restoreBackup({ projectDir: dir, backupId: "u1", currentManaged: ["a.md", "gone.md"], runId: "r1" });
    write(dir, "gone.md", "written again by the user");
    restoreBackup({ projectDir: dir, backupId: "pre-rollback-r1", currentManaged: ["a.md", "gone.md"], runId: "r2" });
    assert.equal(read(dir, "a.md"), "new");
    assert.equal(read(dir, "gone.md"), "written again by the user");
  } finally {
    rm(dir);
  }
});

test("CLI-03: a command killed while its backup is made changed nothing: rollback says so instead of undoing the one before", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Mine\n");
    init(dir);
    const first = newest(dir);
    write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\nA note written after init.\n`);
    const project = () => Object.fromEntries(Object.entries(treeState(dir)).filter(([f]) => !/^\.redevkit\/backups\//.test(f)));
    const before = project();
    killed(["uninstall", "--yes"], dir, "/backups/", 40);
    assert.deepEqual(project(), before);
    const cut = newest(dir);
    assert.notEqual(cut, first);
    assert.match(ok(["rollback", "--list"], dir).stdout, new RegExp(`${cut}.*\\(preparing\\)`));

    for (const args of [["rollback"], ["rollback", "--dry-run"], ["rollback", "--backup", cut]]) {
      const r = cli(args, dir);
      assert.equal(r.status, 1, r.stdout);
      assert.ok(r.stderr.includes(cut) && /before it changed the project/.test(r.stderr), r.stderr);
    }
    assert.ok(cli(["rollback"], dir).stderr.includes(`redevkit rollback --backup ${first}`), "names the backup of the operation before it");
    assert.deepEqual(project(), before);

    // The command repeated, then undone: the state before it, with the note.
    ok(["uninstall", "--yes"], dir);
    ok(["rollback"], dir);
    assert.deepEqual(project(), before);
  } finally {
    rm(dir);
  }
});

test("CLI-03: a rollback killed while it saves the current state finishes when repeated; --backup still reaches the older one", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Mine\n");
    init(dir, "codex");
    const first = newest(dir);
    killed(["uninstall", "--yes"], dir, "/backups/", 20);
    const cut = newest(dir);
    killed(["rollback", "--backup", first], dir, "/backups/pre-rollback", 20);
    const r = cli(["rollback"], dir);
    assert.equal(r.status, 1, "the interrupted uninstall is still the last operation");
    assert.ok(r.stderr.includes(`backup ${cut} was interrupted`), r.stderr);
    ok(["rollback", "--backup", first], dir);
    assert.equal(read(dir, "AGENTS.md"), "# Mine\n");
    assert.equal(has(dir, MANIFEST), false);

    init(dir, "codex");
    killed(["rollback"], dir, "/backups/pre-rollback", 20);
    ok(["rollback"], dir);
    assert.equal(read(dir, "AGENTS.md"), "# Mine\n");
    assert.equal(has(dir, MANIFEST), false);
  } finally {
    rm(dir);
  }
});

test("CLI-14, REL-19: a repeated rollback removes the temp file the killed one left", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    ok(["uninstall", "--yes"], dir);
    const temps = () => Object.keys(treeState(dir)).filter((f) => f.endsWith(".tmp"));
    killed(["rollback"], dir, "/\\.agents/skills/(?!.*backups)", 30);
    assert.equal(temps().filter((f) => f.startsWith(".agents/")).length, 1, "the killed rollback left one");
    ok(["rollback"], dir);
    assert.deepEqual(temps(), []);
  } finally {
    rm(dir);
  }
});

test("CLI-05: rollback refuses a backup that names files the CLI never writes, and one that reads through a link", () => {
  const dir = tmpProject();
  try {
    write(dir, "src/app.js", "app\n");
    write(dir, ".git/config", "[core]\n");
    write(dir, ".env", "MINE=1\n");
    const plant = (meta, files = {}) => {
      fs.rmSync(at(dir, ".redevkit/backups"), { recursive: true, force: true });
      write(dir, ".redevkit/backups/a/_backup.json", json({ reason: "update", status: "done", files: Object.keys(files), previousRunId: null, resultRunId: null, ...meta }));
      for (const [f, text] of Object.entries(files)) write(dir, `.redevkit/backups/a/${f}`, text);
    };
    const refused = (label) => {
      const before = treeState(dir);
      const r = cli(["rollback"], dir);
      assert.equal(r.status, 1, `${label}: ${r.stdout}`);
      assert.match(r.stderr, /incoerente|incoherent/, label);
      assert.deepEqual(treeState(dir), before, label);
    };
    for (const f of [".git/config", "src/app.js", ".redevkit/memory/system.md", ".claude/settings.local.json", "AGENTS.md/x"]) {
      plant({ absent: [f] });
      refused(`absent ${f}`);
    }
    plant({}, { ".env": "THEIRS=1\n" });
    refused("files .env");
    plant({ managedFiles: ["src/app.js"] }, { "AGENTS.md": "x\n" });
    refused("managedFiles");

    write(dir, "outside/SKILL.md", "from elsewhere\n");
    plant({ files: [".claude/skills/x/SKILL.md"] });
    fs.mkdirSync(at(dir, ".redevkit/backups/a/.claude/skills"), { recursive: true });
    fs.symlinkSync(at(dir, "outside"), at(dir, ".redevkit/backups/a/.claude/skills/x"), "junction");
    const r = cli(["rollback"], dir);
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stderr, /symbolic link/);
    assert.equal(has(dir, ".claude/skills/x/SKILL.md"), false);
  } finally {
    rm(dir);
  }
});

test("CLI-05: a manifest that lists a file of the project is invalid, so update does not delete it", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    write(dir, "src/app.js", "app\n");
    const { incomingHashes } = createPlan({ projectDir: dir, incoming: new Map([["x", "app\n"]]) });
    const m = manifestOf(dir);
    m.files["src/app.js"] = incomingHashes.x;
    write(dir, MANIFEST, json(m));
    assert.equal(cli(["update"], dir).status, 1);
    assert.equal(read(dir, "src/app.js"), "app\n");
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- files of the user the CLI cannot write back

const CP1252 = Buffer.from("# Regras de codificação e revisão\n", "latin1");
const UTF16 = Buffer.from("\uFEFF# Regras\r\n", "utf16le");

test("CLI-02: a file of the user that is not UTF-8 stops init, update and uninstall before anything is written", () => {
  const files = [
    ["AGENTS.md", CP1252],
    ["CLAUDE.md", UTF16],
    ["CLAUDE.md", CP1252],
    [SETTINGS, Buffer.from('{ "note": "ação" }\n', "latin1")],
    [CONFIG, Buffer.from("# configuração\n", "latin1")],
  ];
  for (const [rel, bytes] of files) {
    const dir = tmpProject();
    try {
      write(dir, rel, bytes);
      const r = cli(["init", "--yes", "--lang", "en"], dir);
      assert.equal(r.status, 1, `${rel}: ${r.stdout}`);
      assert.ok(r.stderr.includes(rel) && /not UTF-8/.test(r.stderr), r.stderr);
      assert.ok(fs.readFileSync(at(dir, rel)).equals(bytes), rel);
      assert.equal(has(dir, MANIFEST), false);
    } finally {
      rm(dir);
    }
  }
  const dir = tmpProject();
  try {
    init(dir);
    fs.appendFileSync(at(dir, "AGENTS.md"), CP1252);
    const bytes = fs.readFileSync(at(dir, "AGENTS.md"));
    for (const args of [["init", "--lang", "pt-BR", "--yes"], ["target", "remove", "codex"], ["uninstall", "--yes"]]) {
      assert.equal(cli(args, dir).status, 1, args.join(" "));
      assert.ok(fs.readFileSync(at(dir, "AGENTS.md")).equals(bytes), args.join(" "));
      assert.ok(has(dir, MANIFEST) && has(dir, ".codex/agents/debugger.toml"));
    }
    assert.ok(issuesOf(dir).some((i) => i.level === "error" && i.file === "AGENTS.md" && /not UTF-8/.test(i.message)), "doctor");
  } finally {
    rm(dir);
  }
});

test("CLI-02: UTF-8, with or without a BOM, still works", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "\uFEFF# Regras de revisão\n");
    write(dir, SETTINGS, '\uFEFF{ "note": "ação" }\n');
    init(dir);
    assert.match(read(dir, "AGENTS.md"), /# Regras de revisão\n$/);
    assert.equal(JSON.parse(read(dir, SETTINGS)).note, "ação");
  } finally {
    rm(dir);
  }
});

test("CLI-18: a path of the wrong kind is a finding of doctor, and init and uninstall name the file", () => {
  const dir = tmpProject();
  try {
    init(dir);
    const swap = (rel, kind) => {
      fs.rmSync(at(dir, rel), { recursive: true, force: true });
      if (kind === "dir") fs.mkdirSync(at(dir, rel), { recursive: true });
      else write(dir, rel, "x");
    };
    const saved = Object.fromEntries(["AGENTS.md", "CLAUDE.md", CONFIG, SETTINGS].map((f) => [f, read(dir, f)]));
    for (const [f, text] of Object.entries(saved)) {
      swap(f, "dir");
      const found = issuesOf(dir).filter((i) => i.file === f);
      assert.deepEqual(found.map((i) => [i.level, i.message]), [["error", "is not a regular file"]], f);
      for (const args of f === "CLAUDE.md" ? [["update"]] : [["update"], ["uninstall", "--yes"]]) { // uninstall never reads CLAUDE.md
        const r = cli(args, dir);
        assert.equal(r.status, 1);
        assert.ok(r.stderr.includes(`${f} exists but is not a regular file`), `${args.join(" ")} ${f}: ${r.stderr}`);
      }
      fs.rmdirSync(at(dir, f));
      write(dir, f, text);
    }
    swap("specs", "file");
    swap(".redevkit/memory", "file");
    const found = issuesOf(dir).filter((i) => /not a directory/.test(i.message)).map((i) => i.file);
    assert.deepEqual(found.sort(), [".redevkit/memory/", "specs"]);
    swap(".redevkit/memory", "dir");
    swap(".redevkit/memory/system.md", "dir");
    assert.ok(issuesOf(dir).some((i) => i.file === ".redevkit/memory/system.md" && i.message === "is not a regular file"));
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- doctor

const memoryIssues = (dir, text, name = "a.md") => {
  write(dir, `.redevkit/memory/topics/${name}`, text);
  return checkMemory(dir, "en").filter((i) => i.file.endsWith(`topics/${name}`) && /possible secret/.test(i.message)).map((i) => i.level);
};

test("TCL-02: each kind of secret in the memory is an error of doctor", () => {
  const dir = tmpProject();
  const body = "abcdefghij0123456789"; // samples are assembled, so this file holds no literal secret
  const samples = {
    "private key": `-----BEGIN RSA PRIVATE ${"KEY"}-----`,
    "cloud key id": `${"AKIA"}IOSFODNN7EXAMPLE`,
    ghp: `${"ghp"}_${body}`,
    github_pat: `${"github"}_pat_${body}`,
    sk: `${"sk"}-${body}`,
    xoxb: `${"xoxb"}-${body}`,
    xoxp: `${"xoxp"}-${body}`,
    jwt: `${"eyJ"}${body}.${body}.${body}`,
    "url credentials": `postgres://user:${"hunter"}@db.example.com/app`,
  };
  try {
    for (const [name, text] of Object.entries(samples)) assert.deepEqual(memoryIssues(dir, `note ${text} end\n`), ["error"], name);
    for (const text of ["https://user@example.com/x", "sk-short", "the AKIA prefix", "-----BEGIN CERTIFICATE-----", "https://example.com:8080/a"]) assert.deepEqual(memoryIssues(dir, text), [], text);
  } finally {
    rm(dir);
  }
});

test("REL-14: the name of a secret counts inside a longer name and between quotes", () => {
  const dir = tmpProject();
  const v = "abc1234567890";
  try {
    for (const s of [`DB_PASSWORD=${v}`, `API_TOKEN=${v}`, `MY_API_KEY: ${v}`, `client_secret = ${v}`, `"password": "${v}"`, `JWT_SECRET='${v}'`, `dbPassword: ${v}`, `password=${v}`]) assert.deepEqual(memoryIssues(dir, s), ["error"], s);
    assert.deepEqual(memoryIssues(dir, `DB_PASSWORD=${"supersecret"}`), ["warn"]);
    for (const s of ["max_tokens: 100000000", "password_hash_rounds: 12", "The token expires in 3600 seconds", "secretary: 12345678"]) assert.deepEqual(memoryIssues(dir, s), [], s);
  } finally {
    rm(dir);
  }
});

test("CLI-15: the name of an algorithm is not an error; a value that only starts like one is", () => {
  const dir = tmpProject();
  try {
    for (const s of ["Password: argon2id (server side)", "password: bcrypt12", "token: base64url", "secret: AES-256-GCM", "api_key: OAuth2Client", "token: sha256-digest", 'password: "pbkdf2-sha256"']) assert.deepEqual(memoryIssues(dir, s), ["warn"], s);
    for (const s of ["password: Sup3rSecret", 'password: "argon2id-Xy7"', "secret: pbkdf2-Xy7Kq9ZzQ1", "token: base64url9", "password: bcrypt12345"]) assert.deepEqual(memoryIssues(dir, s), ["error"], s);
  } finally {
    rm(dir);
  }
});

test("REL-14: a cloud key counts under the name its provider gives it; a path or an algorithm under it is no error", () => {
  const dir = tmpProject();
  const v = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY".slice(0, 36);
  try {
    for (const s of [`AWS_SECRET_ACCESS_KEY=${v}`, `aws_secret_access_key = ${v}`, `"SecretAccessKey": "${v}"`, `R2_ACCESS_KEY: ${v}`, `JWT_PRIVATE_KEY=${v}`, `private-key: ${v}`, `STRIPE_SECRET_KEY=${v}`, `SECRET_KEY = '${v}'`, `DefaultEndpointsProtocol=https;AccountKey=${v}==`]) assert.deepEqual(memoryIssues(dir, s), ["error"], s);
    for (const s of ["AWS_SECRET_ACCESS_KEY: required", "private_key: /etc/ssl/server1/key", "DB_PASSWORD=/run/secrets/db_password1", "private_key: rsa-4096", "private_key: ecdsa-p256", "signing private_key: secp256k1", "private_key: ML-DSA-65", "secret_key: HMAC-SHA256"]) assert.deepEqual(memoryIssues(dir, s), ["warn"], s);
    for (const s of ["primary_key: customer_id_2", "foreign_key = customer_id_2", "public_key: abc1234567890", "AWS_ACCESS_KEY_ID: see the vault 12345678", "The private key: kept in vault-12345678", "Rotate the access key every 90 days", "access_key: $" + "{{ secrets.KEY1 }}", "AWS_SECRET_ACCESS_KEY=<your-key-1234>", "private_key_path: certs-2026-server1"]) assert.deepEqual(memoryIssues(dir, s), [], s);
    // Only a known folder at the start makes a path; base64 may hold slashes, also as its first character.
    for (const s of [`secret_access_key=/${v}`, "private_key: rsa-4096-Xy7Kq9", "secret_key: hmac-Xy7Kq9ZzQ1"]) assert.deepEqual(memoryIssues(dir, s), ["error"], s);
  } finally {
    rm(dir);
  }
});

test("CLI-07: after init --lang the memory in the other language stays valid", () => {
  const dir = tmpProject();
  try {
    const missing = () => checkMemory(dir, "en").concat(checkMemory(dir, "pt-BR")).filter((i) => /section/.test(i.message));
    for (const h of ["## Invariants", "## Invariantes"]) {
      write(dir, ".redevkit/memory/system.md", `# S\n\n${h}\n`);
      assert.deepEqual(missing(), [], h);
    }
    write(dir, ".redevkit/memory/system.md", "# S\n\n## Invariant list\n");
    assert.deepEqual(missing().map((i) => i.message), ['missing "## Invariants" section', 'missing "## Invariantes" section']);
  } finally {
    rm(dir);
  }
});

test("CLI-08: only the project, its git root and the main checkout of a worktree decide the Codex trust", () => {
  const base = tmpProject();
  const home = process.env.CODEX_HOME;
  try {
    const project = path.join(base, "repo", "pkg");
    fs.mkdirSync(project, { recursive: true });
    fs.mkdirSync(path.join(base, "repo", ".git"));
    fs.mkdirSync(path.join(base, "wt"));
    fs.writeFileSync(path.join(base, "wt", ".git"), `gitdir: ${path.join(base, "repo", ".git", "worktrees", "wt")}\n`);
    process.env.CODEX_HOME = path.join(base, "home");
    const trusted = (dir, entries) => {
      write(base, "home/config.toml", Object.entries(entries).map(([p, level]) => `[projects.${JSON.stringify(p)}]\n${level ? `trust_level = "${level}"\n` : ""}`).join("\n"));
      return codexTrust(dir).trusted;
    };
    const repo = path.join(base, "repo");
    assert.equal(trusted(project, { [base]: "trusted" }), false, "a parent folder outside the repository");
    assert.equal(trusted(project, { [repo]: "trusted" }), true, "the git root");
    assert.equal(trusted(project, { [project]: "trusted" }), true);
    assert.equal(trusted(project, { [repo]: "trusted", [project]: "untrusted" }), false, "the closest one decides");
    assert.equal(trusted(project, { [repo]: "trusted", [project]: null }), true, "an entry without a trust level does not");
    assert.equal(trusted(path.join(base, "wt"), { [repo]: "trusted" }), true, "a linked worktree");
    assert.equal(trusted(project, { [project.toUpperCase()]: "trusted" }), process.platform === "win32", "case counts except on Windows");
    fs.rmSync(path.join(repo, ".git"), { recursive: true });
    assert.equal(trusted(project, { [repo]: "trusted" }), false, "without git, no parent counts");
  } finally {
    if (home === undefined) delete process.env.CODEX_HOME;
    else process.env.CODEX_HOME = home;
    rm(base);
  }
});

test("DOC-07: doctor warns about any rule left in CLAUDE.md, also a single line", () => {
  const dir = tmpProject();
  try {
    init(dir, "claude");
    const pointer = read(dir, "CLAUDE.md");
    const warned = (text) => {
      write(dir, "CLAUDE.md", text);
      return issuesOf(dir).some((i) => i.file === "CLAUDE.md" && i.level === "warn" && /content besides the pointer/.test(i.message));
    };
    for (const text of [pointer, pointer.replace(/\n/g, "\r\n"), "@AGENTS.md\n", "# Project\n\n<!-- a\nnote -->\n@AGENTS.md\n"]) assert.equal(warned(text), false, text);
    for (const text of ["@AGENTS.md\nUse pnpm.\n", `${pointer}\nUse pnpm.\n`, "@AGENTS.md\n@docs/rules.md\n"]) assert.equal(warned(text), true, text);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- the Claude allowlist

const OLD_AUDITS = ["python", "python3", "py -3"].map((py) => `Bash(${py} .redevkit/audits/*)`);

test("DOC-01, CLI-04: an audit entry names one script in full, and only one that runs no program and writes no file", () => {
  const audits = loadRuntimeEntries().claudeAllow.filter((e) => e.includes("audits"));
  assert.ok(audits.length);
  // Each rule in the two forms (audit of 2.1.0, CLI-01): the PowerShell ones are checked as their Bash twins.
  assert.deepEqual(audits.filter((e) => e.startsWith("PowerShell(")).map((e) => e.replace("PowerShell(", "Bash(")), audits.filter((e) => e.startsWith("Bash(")));
  const byInterpreter = {};
  for (const e of audits.filter((x) => !x.startsWith("PowerShell("))) {
    // The text before the first * is all that limits the rule; * matches "../" too.
    const m = /^Bash\((python|python3|py -3) \.redevkit\/audits\/(\w+)\.py \*\)$/.exec(e);
    assert.ok(m, e);
    (byInterpreter[m[1]] ??= []).push(m[2]);
  }
  const scripts = byInterpreter.python;
  assert.deepEqual(byInterpreter, { python: scripts, python3: scripts, "py -3": scripts });
  for (const name of scripts) {
    const code = fs.readFileSync(path.join(KIT_ROOT, "audits", `${name}.py`), "utf8");
    assert.doesNotMatch(code, /add_argument\(\s*"(?:--(?:cmd|log|report|url)|url)"/, `${name}: takes a command, a file to write or a URL`);
    // security_scan.py writes only in the temporary folder it makes and deletes (the copy the package manager runs in).
    const own = name === "security_scan" ? code.replace(/\(work \/ "[\w.-]+"\)\.write_text\(|\btarget\.(?:parent\.mkdir|write_text)\(/g, "") : code;
    assert.doesNotMatch(own, /\.write_(?:text|bytes)\(|\.mkdir\(|\bopen\([^)\n]*["'][wax]/, `${name}: writes files`);
    if (name === "security_scan") {
      assert.deepEqual(code.match(/\btarget = .*/g), ["target = work / manifest.relative_to(root)"], "a manifest is copied inside the temporary folder");
      assert.deepEqual(code.match(/\bwork = .*/g), ["work = None", 'work = Path(tempfile.mkdtemp(prefix="redevkit-dependencies-")).resolve()']);
      assert.deepEqual(code.match(/shutil\.\w+\(.*/g), ["shutil.copyfile(root / name, work / name)", "shutil.rmtree(work, ignore_errors=True)"]);
    } else assert.doesNotMatch(code, /\bshutil\.(?:copy|move|rmtree)|\btempfile\b/, `${name}: writes files`);
    assert.doesNotMatch(code, /\blocal_bin\b|\btest_runner\b|\bvalidation_runner\b/, `${name}: runs programs of the folder it is given`);
    // security_scan.py runs npm audit and code_state.py read-only git: fixed programs, no argument from the command line.
    if (!["security_scan", "code_state"].includes(name)) assert.doesNotMatch(code, /\brun_external\b|\bsubprocess\.(?:run|Popen)\(/, `${name}: runs a program`);
  }
  const runs = ["test_runner", "checklist", "verify_all", "validation_runner", "lint_runner", "type_coverage", "pqc_audit", "lighthouse_audit", "playwright_runner"];
  for (const name of runs) {
    assert.ok(!scripts.includes(name), name);
    for (const rel of ["README.md", "README.pt-BR.md"]) assert.ok(fs.readFileSync(path.join(ROOT, rel), "utf8").includes(`\`${name}.py\``), `${rel} names ${name}.py among the ones that ask`);
  }
});

test("DOC-01: update replaces the old wildcard, and respects a user who had removed it", () => {
  const { claudeAllow } = loadRuntimeEntries();
  // An installation from before the PowerShell twins (2.1.1): each one follows the decision about its Bash entry.
  const others = claudeAllow.filter((e) => e.startsWith("Bash(") && !e.includes("audits"));
  const twins = (list) => list.map((e) => e.replace(/^Bash\(/, "PowerShell("));
  const all = [...others, ...OLD_AUDITS];
  const merge = (allow) => {
    const r = mergeClaudeSettings(json({ permissions: { allow } }), claudeAllow, { managed: all, offered: all });
    return JSON.parse(r.text).permissions.allow;
  };
  assert.deepEqual(merge(all), claudeAllow, "replaced");
  assert.deepEqual(merge(others), [...others, ...twins(others)], "removed by the user: no audit entry, in any form");
  const onlyPython = merge([...others, OLD_AUDITS[0]]);
  assert.ok(onlyPython.some((e) => e.startsWith("Bash(python .redevkit/audits/")));
  assert.ok(onlyPython.some((e) => e.startsWith("PowerShell(python .redevkit/audits/")));
  assert.ok(!onlyPython.some((e) => /python3|py -3/.test(e)), "decided per interpreter");
  // The user's own wildcard, not written by the CLI, stays.
  const own = mergeClaudeSettings(json({ permissions: { allow: [OLD_AUDITS[0]] } }), claudeAllow, { managed: [], offered: [] });
  assert.ok(JSON.parse(own.text).permissions.allow.includes(OLD_AUDITS[0]));
});

test("DOC-01: the same through the CLI, over an installation of 1.5.2, with doctor and uninstall", () => {
  const dir = tmpProject();
  try {
    init(dir, "claude");
    const others = loadRuntimeEntries().claudeAllow.filter((e) => e.startsWith("Bash(") && !e.includes("audits"));
    const as152 = (allow) => {
      write(dir, SETTINGS, json({ permissions: { allow } }));
      const m = manifestOf(dir);
      m.config.claudeAllow = [...others, ...OLD_AUDITS];
      delete m.config.claudeOffered;
      write(dir, MANIFEST, json(m));
    };
    const allowNow = () => JSON.parse(read(dir, SETTINGS)).permissions.allow;
    as152(others);
    // The removed audits (info), and the PowerShell twins of the others, which no version had offered (warn).
    assert.deepEqual(issuesOf(dir).filter((i) => i.file === SETTINGS).map((i) => i.level), ["info", "warn"], "removed by you");
    ok(["update"], dir);
    assert.deepEqual(allowNow(), [...others, ...others.map((e) => e.replace(/^Bash\(/, "PowerShell("))]);
    as152([...others, ...OLD_AUDITS]);
    ok(["update"], dir);
    assert.deepEqual(allowNow(), loadRuntimeEntries().claudeAllow);
    assert.deepEqual(issuesOf(dir).filter((i) => i.file === SETTINGS), []);
    ok(["uninstall", "--yes"], dir);
    assert.equal(has(dir, SETTINGS), false);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- init, uninstall, messages

test("CLI-06: init --target over both targets says that the other one leaves, and asks in a terminal", () => {
  const dir = tmpProject();
  try {
    init(dir);
    const before = treeState(dir);
    assert.match(ok(["init", "--target", "claude", "--dry-run"], dir).stdout, /the files of codex will be removed.*redevkit target add/);
    const no = inTerminal(["init", "--target", "claude"], dir, "n\n");
    assert.equal(no.status, 0, no.stderr);
    assert.match(no.stdout, /Remove the files of codex\?/);
    assert.deepEqual(treeState(dir), before, "declined: nothing changed");
    assert.equal(inTerminal(["init", "--target", "claude"], dir, "y\n").status, 0);
    assert.deepEqual(manifestOf(dir).targets, ["claude"]);
    assert.doesNotMatch(ok(["init", "--target", "both", "--yes"], dir).stdout, /will be removed/);
    assert.match(ok(["init", "--target", "codex", "--yes"], dir).stdout, /the files of claude will be removed/);
  } finally {
    rm(dir);
  }
});

test("CLI-06, CLI-16: init --help says what --target and --force change", () => {
  const help = ok(["init", "--help"], ROOT).stdout.replace(/\s+/g, " ");
  assert.match(help, /--target <target> .*replaces the targets and removes the files of each one left out/);
  assert.match(help, /--force .*re-add removed config entries/);
});

test("CLI-09: node bin/redevkit, without the extension, runs the CLI; an import does not", () => {
  const version = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8")).version;
  const run = (args) => spawnSync(process.execPath, args, { cwd: ROOT, encoding: "utf8" });
  assert.equal(run([BIN, "--version"]).stdout.trim(), version);
  assert.equal(run([BIN.replace(/\.js$/, ""), "--version"]).stdout.trim(), version);
  assert.equal(run([path.join("bin", "redevkit"), "--version"]).stdout.trim(), version, "a relative path");
  assert.equal(run(["--input-type=module", "-e", `await import(${JSON.stringify(pathToFileURL(BIN).href)})`]).stdout, "");
});

test("CLI-10: validate-kit reports a placeholder written in lower case; JSX and template braces are not one", () => {
  const kit = loadKit();
  const issuesFor = (text) => {
    const skill = kit.skills.find((s) => s.dir === "clean-code");
    const changed = { ...kit, skills: kit.skills.map((s) => (s === skill ? { ...s, body: `${s.body}\n${text}\n` } : s)) };
    return validateSource(changed).filter((i) => i.level === "error").map((i) => i.message);
  };
  for (const p of ["{{cmd:redevkit-plan}}", "{{ skill:clean-code }}", "{{ask}}", "{{lANG}}"]) assert.deepEqual(issuesFor(p), [`unknown placeholder ${p}`], p);
  assert.deepEqual(issuesFor("style={{ lang: 1 }} {{ inertia_head }} {{ user.lang }}"), []);
});

test("CLI-11: uninstall removes only the lines the CLI wrote, not the ones that quote its marker", () => {
  const { codexEntries } = loadRuntimeEntries();
  const mine = [
    '# Lines with "# redevkit:managed" belong to the CLI.',
    'developer_instructions = "keep every line # redevkit:managed"',
    'notify = ["a"] # redevkit:managed (copied by me)',
    "",
  ].join("\n");
  const merged = mergeCodexConfig(mine, codexEntries);
  assert.equal(merged.added.length, codexEntries.length);
  assert.equal(unmergeCodexConfig(merged.text, merged.owned).text, mine);
  // A key like that under a table the CLI created keeps its header.
  const under = merged.text.replace(/(max_context_tokens.*\n)/, '$1note = "x # redevkit:managed"\n');
  assert.match(unmergeCodexConfig(under, merged.owned).text, /\n\[skills\]\nnote = "x # redevkit:managed"\n$/);
});

test("CLI-12: the reasons and refusals that ask for an action follow the installation language", () => {
  const dir = tmpProject();
  try {
    init(dir, "both", "pt-BR");
    const other = ".claude/skills/clean-code/references/modern-javascript.md";
    write(dir, CLAUDE_SKILL, "mine\n");
    fs.rmSync(at(dir, other));
    const m = manifestOf(dir);
    m.files[CLAUDE_SKILL] = "a".repeat(64); // the kit changed it too
    write(dir, MANIFEST, json(m));
    const plan = ok(["update", "--dry-run", "--conflict-report", "r.json"], dir).stdout;
    assert.ok(plan.includes(`! ${CLAUDE_SKILL} (alterado localmente e na versão nova)`), plan);
    assert.ok(plan.includes(`= ${other} (arquivo gerenciado apagado localmente)`), plan);
    assert.match(plan, /Relatório de conflitos \(não gravado/);
    assert.match(cli(["update", "--conflict-report", "../r.json"], dir).stderr, /precisa ficar dentro do projeto/);
    ok(["update", "--conflict-report", "r.json"], dir);
    assert.equal(JSON.parse(read(dir, "r.json")).conflicts[0].reason, "changed both locally and upstream", "a code in the report");
    assert.match(ok(["target", "remove", "codex", "--dry-run"], dir).stdout, /\(arquivo removido\)/);
    write(dir, "blocked/x", "");
    fs.rmSync(at(dir, ".redevkit/templates"), { recursive: true });
    write(dir, ".redevkit/templates", "a file");
    assert.match(cli(["update", "--restore"], dir).stderr, /Há um arquivo no caminho de \.redevkit\/templates\//);
  } finally {
    rm(dir);
  }
});

test("CLI-17: init --lang en answers in English from its first message on", () => {
  const dir = tmpProject();
  try {
    assert.match(cli(["init", "--lang", "en", "--here", "other"], dir).stderr, /not both/);
    write(dir, ".redevkit/redevkit.lock", `${JSON.stringify({ pid: process.pid, host: os.hostname(), command: "update", token: "t" })}\n`);
    const r = cli(["init", "--yes", "--lang", "en"], dir, { REDEVKIT_LOCK_WAIT_MS: "200" });
    assert.match(r.stdout, /Waiting for another REDEVKIT operation/);
    assert.match(r.stderr, /Another REDEVKIT operation is running/);
  } finally {
    rm(dir);
  }
});

test("CLI-19: uninstall without a terminal asks only for the option it has", () => {
  const dir = tmpProject();
  try {
    init(dir, "codex");
    const r = cli(["uninstall"], dir);
    assert.equal(r.status, 2);
    assert.match(r.stderr, /--yes/);
    assert.doesNotMatch(r.stderr, /--target|--lang/);
  } finally {
    rm(dir);
  }
});

test("DOC-17: the migrated notes take the place of the empty heading; notes under it stay", () => {
  const headings = (text) => text.split(/\r?\n/).filter((l) => /^## (?:Notas do projeto|Project notes)/.test(l));
  const fresh = upsertAgentsBlock(null, "BLOCK", "pt-BR");
  for (const base of [fresh, fresh.replace(/\n/g, "\r\n"), upsertAgentsBlock(null, "BLOCK", "en")]) {
    const text = appendMigratedNotes(base, "Use pnpm.", "pt-BR", "2026-12-24");
    assert.deepEqual(headings(text), ["## Notas do projeto (migrado de CLAUDE.md em 2026-12-24)"]);
    assert.match(text, /REDEVKIT:END -->(\r?\n){2}## Notas[^\r\n]*(\r?\n){2}Use pnpm\.\r?\n$/);
  }
  const withNotes = appendMigratedNotes(`${fresh}\nMine.\n`, "Use pnpm.", "pt-BR", "2026-12-24");
  assert.equal(headings(withNotes).length, 2);
  assert.match(withNotes, /## Notas do projeto\n\nMine\.\n\n## Notas/);
});

test("PTE-01: nothing rendered for Claude Code invites to start the orchestrator as a subagent", () => {
  const { perTarget } = renderAll({ targets: ["claude"], lang: "en" });
  const pointer = perTarget.claude.get(".claude/skills/orchestrator/SKILL.md");
  assert.doesNotMatch(pointer, /subagent_type|delegate/i);
  assert.match(pointer, /Do not start `orchestrator` as a subagent/);
  assert.ok(perTarget.claude.has(/follow `([^`]+)`/.exec(pointer)[1]), "the skill it names exists");
  const description = /^description: (.*)$/m.exec(perTarget.claude.get(".claude/agents/orchestrator.md"))[1];
  assert.match(description, /not start it as a subagent/);
  assert.match(perTarget.claude.get(".claude/skills/debugger/SKILL.md"), /subagent_type: "debugger"/);
});

test("CLI-12, CLI-13: every reason a plan can print has a pt-BR text", async () => {
  const { reasonText } = await import("../src/core/i18n.js");
  const source = fs.readFileSync(path.join(ROOT, "src", "core", "managed-tree.js"), "utf8");
  const constants = [...source.matchAll(/^export const (?:CHANGED_LOCALLY|DELETED_LOCALLY|DELETED_AND_CHANGED) = "([^"]+)"/gm)].map((m) => m[1]);
  const reasons = [...constants, ...[...source.matchAll(/\b(?:conflict|report)\("([^"]+)"/g)].map((m) => m[1])];
  assert.equal(reasons.length, 7);
  setLang("pt-BR");
  for (const r of reasons) assert.notEqual(reasonText(r), r, r);
});
