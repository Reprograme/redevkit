// Regression tests for section 2 of FINAL2.md, CLI: B:CLI-03, NV-CLI-1 to NV-CLI-3, NV-E2E-2, NV-E2E-3 and
// B:CLI-15. Killed processes are simulated by a module preloaded into the CLI. No test runs claude or codex.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { checkMemory } from "../src/commands/doctor.js";
import { cli, copy, has, read, rm, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const SETTINGS = ".claude/settings.json";
const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const ok = (args, dir) => {
  const r = cli(args, dir);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const INIT = ["init", "--target", "codex", "--lang", "en", "--yes"];
const backupsOf = (dir) => fs.readdirSync(at(dir, ".redevkit/backups")).filter((b) => b !== ".gitignore").sort();
/** The project without the backups. */
const project = (dir) => Object.fromEntries(Object.entries(treeState(dir)).filter(([f]) => !f.startsWith(".redevkit/backups/")));
const temps = (dir) => Object.keys(treeState(dir)).filter((f) => f.endsWith(".tmp"));

const preloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r9-"));
after(() => fs.rmSync(preloadDir, { recursive: true, force: true }));
const killer = path.join(preloadDir, "kill.mjs");
// Dies, without any cleanup, right before the nth change of the disk (of the kinds in KILL_ON) at a path that matches.
fs.writeFileSync(
  killer,
  `import fs from "node:fs";
let left = Number(process.env.KILL_NTH);
const re = new RegExp(process.env.KILL_AT);
const kinds = { mkdirSync: 0, writeFileSync: 0, renameSync: 1, copyFileSync: 1 };
for (const kind of process.env.KILL_ON.split(",")) {
  const real = fs[kind];
  fs[kind] = (...a) => {
    if (re.test(String(a[kinds[kind]]).replace(/\\\\/g, "/")) && --left === 0) process.reallyExit(137);
    return real(...a);
  };
}
`,
);
const killed = (args, dir, where, nth, on = "mkdirSync,writeFileSync,renameSync,copyFileSync") => {
  const r = cli(args, dir, { NODE_OPTIONS: `--import=${pathToFileURL(killer).href}`, KILL_AT: where, KILL_NTH: String(nth), KILL_ON: on });
  assert.equal(r.status, 137, `${args.join(" ")} was killed at ${nth}: ${r.stderr}${r.stdout}`);
  fs.rmSync(at(dir, ".redevkit/redevkit.lock"), { force: true });
};
/** Runs `fn` with a copy of the project `from`. */
const withCopy = (from, fn) => {
  const dir = tmpProject();
  try {
    copy(from, dir);
    fn(dir);
  } finally {
    rm(dir);
  }
};

test("B:CLI-03: a command killed at any point of the start of its backup is never taken for the one before it", () => {
  const base = tmpProject();
  try {
    write(base, "AGENTS.md", "# Mine\n");
    ok(INIT, base);
    write(base, "AGENTS.md", `${read(base, "AGENTS.md")}\nA note written after init.\n`);
    const before = project(base);
    const [first] = backupsOf(base);
    // 1: before the backup's own folder exists. 2: right after it. 3: its metadata still in a temp file. Then the rest.
    const cases = [[["uninstall", "--yes"], [1, 2, 3, 4, 5, 6]], [["init", "--lang", "pt-BR", "--yes"], [2, 3]]];
    for (const [args, points] of cases) for (const nth of points) withCopy(base, (dir) => {
      const label = `${args[0]} ${nth}`;
      killed(args, dir, "/backups/[^/]+(?:/|$)", nth);
      assert.deepEqual(project(dir), before, label);
      const cut = backupsOf(dir).find((b) => b !== first);
      if (nth === 1) return assert.equal(cut, undefined, "nothing was started: no trace");
      const list = ok(["rollback", "--list"], dir).stdout.trim().split("\n");
      assert.equal(list.length, 2, label);
      assert.match(list[0], new RegExp(`^${cut}  \\d{4}-\\d\\d-\\d\\dT[\\d:.]+Z  .*\\(preparing\\)$`), label);
      for (const more of [[], ["--dry-run"], ["--backup", cut]]) {
        const r = cli(["rollback", ...more], dir);
        assert.equal(r.status, 1, `${label}: ${r.stdout}`);
        assert.ok(r.stderr.includes(`backup ${cut} was interrupted`), r.stderr);
        if (!more.length) assert.ok(r.stderr.includes(`rollback --backup ${first}`), r.stderr);
      }
      assert.deepEqual(project(dir), before, label);
      if (nth % 2) {
        ok(args, dir); // repeated, then undone
        ok(["rollback"], dir);
        assert.deepEqual(project(dir), before, label);
      } else {
        ok(["rollback", "--backup", first], dir); // the operation before it, asked for by name
        assert.deepEqual(project(dir), { "AGENTS.md": "# Mine\n" }, label);
      }
    });
  } finally {
    rm(base);
  }
});

test("B:CLI-03: a rollback killed right after creating its safety backup finishes when repeated", () => {
  const base = tmpProject();
  try {
    write(base, "AGENTS.md", "# Mine\n");
    ok(INIT, base);
    for (const nth of [2, 3, 4]) withCopy(base, (dir) => {
      killed(["rollback"], dir, "/backups/pre-rollback[^/]+(?:/|$)", nth);
      assert.match(ok(["rollback", "--list"], dir).stdout, /^pre-rollback-\S+  \S+  pre-rollback  \(preparing\)$/m);
      ok(["rollback"], dir);
      assert.deepEqual(project(dir), { "AGENTS.md": "# Mine\n" });
    });
  } finally {
    rm(base);
  }
});

test("B:CLI-03: the first command of a project, and a folder that is no backup", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Mine\n");
    killed(INIT, dir, "/backups/[^/]+(?:/|$)", 2);
    const r = cli(["rollback"], dir);
    assert.equal(r.status, 1);
    assert.match(r.stderr, /interromp|interrupted/);
    assert.equal(read(dir, "AGENTS.md"), "# Mine\n");
    ok(INIT, dir);
    for (const name of ["mine", "20261301", "20261224-101010-123-x"]) fs.mkdirSync(at(dir, `.redevkit/backups/${name}`));
    assert.equal(ok(["rollback", "--list"], dir).stdout.trim().split("\n").length, 2);
    assert.match(cli(["rollback", "--backup", "mine"], dir).stderr, /_backup\.json is missing or unreadable/);
    ok(["rollback"], dir);
    assert.deepEqual(project(dir), { "AGENTS.md": "# Mine\n" });
  } finally {
    rm(dir);
  }
});

test("B:CLI-03: a folder without metadata hides neither a later operation nor the outcome of a 1.5.2 one", () => {
  const dir = tmpProject();
  try {
    write(dir, "AGENTS.md", "# Mine\n");
    ok(INIT, dir);
    const [first] = backupsOf(dir);
    // 1.5.2 recorded no outcome: it is read from the state in which the next backup was made.
    const meta = JSON.parse(read(dir, `.redevkit/backups/${first}/_backup.json`));
    delete meta.status;
    write(dir, `.redevkit/backups/${first}/_backup.json`, JSON.stringify(meta));
    killed(["uninstall", "--yes"], dir, "/backups/[^/]+(?:/|$)", 2);
    const cut = backupsOf(dir).at(-1);
    assert.match(ok(["rollback", "--list"], dir).stdout, new RegExp(`^${first}  \\S+  init$`, "m"));
    // An update without a backup came after it: the last operation is that one, and nothing undoes it.
    const m = JSON.parse(read(dir, MANIFEST));
    write(dir, MANIFEST, JSON.stringify({ ...m, version: "1.5.2" }));
    ok(["update", "--no-backup"], dir);
    const r = cli(["rollback"], dir);
    assert.equal(r.status, 1);
    assert.ok(!r.stderr.includes(cut), r.stderr);
  } finally {
    rm(dir);
  }
});

test("NV-CLI-1: the temp file of a killed first init, or update without a backup, goes with the next command", () => {
  const base = tmpProject();
  const SKILL = "/\\.agents/skills/[^/]+/SKILL\\.md$";
  try {
    killed(INIT, base, SKILL, 5, "renameSync");
    assert.equal(temps(base).length, 1);
    write(base, ".agents/skills/mine/.SKILL.md.redevkit-1-0123abcd.tmp", "not next to a file of the kit");
    const kept = [".agents/skills/mine/.SKILL.md.redevkit-1-0123abcd.tmp"];
    withCopy(base, (dir) => {
      ok(INIT, dir);
      assert.deepEqual(temps(dir), kept);
      const file = Object.keys(treeState(dir)).find((f) => new RegExp(SKILL).test(`/${f}`));
      fs.rmSync(at(dir, file));
      killed(["update", "--restore", "--no-backup"], dir, SKILL, 1, "renameSync");
      assert.equal(temps(dir).length, 2);
      withCopy(dir, (other) => {
        ok(["update", "--restore"], other);
        assert.deepEqual(temps(other), kept);
      });
      ok(["uninstall", "--yes"], dir);
      assert.deepEqual(temps(dir), kept);
      assert.equal(has(dir, path.posix.dirname(file)), false, "and its folder");
    });
  } finally {
    rm(base);
  }
});

const CP1252 = Buffer.from("\n# Regras de codificação e revisão\n", "latin1");

test("NV-CLI-2: a file that is not UTF-8 stops only the command that would write it", () => {
  const base = tmpProject();
  try {
    ok(["init", "--lang", "en", "--yes"], base);
    const cases = {
      "CLAUDE.md": CP1252,
      "AGENTS.md": CP1252,
      ".codex/config.toml": Buffer.from("\n# configuração\n", "latin1"),
    };
    for (const [rel, more] of Object.entries(cases)) withCopy(base, (dir) => {
      fs.appendFileSync(at(dir, rel), more);
      const bytes = fs.readFileSync(at(dir, rel));
      const same = (label) => assert.ok(fs.readFileSync(at(dir, rel)).equals(bytes), `${rel}: ${label}`);
      for (const args of [["update"], ["update", "--dry-run"]]) {
        const r = ok(args, dir);
        assert.ok(r.stdout.includes(`! ${rel} is not UTF-8`), r.stdout);
      }
      same("update with nothing to do");
      // Another file changes: this one still does not.
      write(dir, MANIFEST, JSON.stringify({ ...JSON.parse(read(dir, MANIFEST)), version: "1.0.0" }));
      const skill = ".claude/skills/clean-code/SKILL.md";
      fs.rmSync(at(dir, skill));
      const r = cli(["update", "--restore"], dir);
      same("update --restore");
      assert.equal(r.status, 0, r.stderr);
      assert.ok(has(dir, skill));
    });
    // Would be written: refused, before anything else changes, in --dry-run too.
    const refused = [
      ["CLAUDE.md", ["init", "--yes"]],
      ["CLAUDE.md", ["init", "--yes", "--dry-run"]],
      ["AGENTS.md", ["init", "--lang", "pt-BR", "--yes"]],
      ["AGENTS.md", ["init", "--lang", "pt-BR", "--dry-run"]],
      [".codex/config.toml", ["target", "remove", "codex"]],
    ];
    for (const [rel, args] of refused) withCopy(base, (dir) => {
      fs.appendFileSync(at(dir, rel), cases[rel]);
      const before = treeState(dir);
      const r = cli(args, dir);
      assert.equal(r.status, 1, `${rel} ${args.join(" ")}: ${r.stdout}`);
      assert.ok(r.stderr.includes(rel) && /UTF-8/.test(r.stderr), r.stderr);
      assert.deepEqual(treeState(dir), before);
    });
    withCopy(base, (dir) => {
      fs.writeFileSync(at(dir, SETTINGS), Buffer.from(`\uFEFF${read(dir, SETTINGS)}`, "utf16le"));
      const r = cli(["update"], dir);
      assert.equal(r.status, 1, r.stdout);
      assert.match(r.stderr, /settings\.json is not UTF-8/, "unreadable entries: the reason is the encoding");
    });
  } finally {
    rm(base);
  }
});

test("review: a backup whose record is damaged is never skipped for the one before it", () => {
  const dir = tmpProject();
  try {
    ok(INIT, dir);
    ok(["uninstall", "--yes"], dir);
    ok(INIT, dir);
    write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\nmy later note\n`);
    ok(["uninstall", "--yes"], dir);
    const last = backupsOf(dir).filter((b) => !b.startsWith("pre-")).at(-1);
    const record = `.redevkit/backups/${last}/_backup.json`;
    const good = read(dir, record);
    const before = project(dir);
    for (const bad of ["{bad", "", "null", null]) {
      if (bad === null) fs.rmSync(at(dir, record));
      else write(dir, record, bad);
      for (const args of [["rollback"], ["rollback", "--backup", last], ["rollback", "--dry-run"]]) {
        const r = cli(args, dir);
        assert.equal(r.status, 1, `${bad} ${args}`);
        assert.match(r.stderr + r.stdout, /_backup\.json is missing or unreadable/, `${bad} ${args}`);
      }
      assert.match(ok(["rollback", "--list"], dir).stdout, new RegExp(`^${last}  .*\\(unreadable\\)$`, "m"));
      assert.deepEqual(project(dir), before);
    }
    write(dir, record, good);
    ok(["rollback"], dir);
    assert.match(read(dir, "AGENTS.md"), /my later note/);
  } finally {
    rm(dir);
  }
});

test("review: a chain of rollbacks expects the files that any of its steps found missing", () => {
  const dir = tmpProject();
  try {
    ok(INIT, dir);
    ok(["init", "--lang", "pt-BR", "--yes"], dir);
    const second = backupsOf(dir).at(-1);
    fs.rmSync(at(dir, ".agents/skills/clean-code"), { recursive: true });
    ok(["update", "--restore"], dir);
    ok(["rollback", "--backup", second], dir);
  } finally {
    rm(dir);
  }
});

test("review: the temp file of a command that still runs is left alone", () => {
  const dir = tmpProject();
  try {
    ok(INIT, dir);
    write(dir, `.AGENTS.md.redevkit-${process.pid}-0123abcd.tmp`, "being written");
    ok(["init", "--lang", "pt-BR", "--yes"], dir);
    assert.deepEqual(temps(dir), [`.AGENTS.md.redevkit-${process.pid}-0123abcd.tmp`]);
  } finally {
    rm(dir);
  }
});

// ---------------------------------------------------------------- doctor: one table for the secret rule

test("NV-CLI-3, NV-E2E-2, NV-E2E-3, B:CLI-15: what the doctor takes for a secret in the memory", () => {
  const dir = tmpProject();
  const v = "abc1234567890"; // assembled into the samples below: no literal secret in this file
  const level = (text) => {
    write(dir, ".redevkit/memory/topics/a.md", `${text}\n`);
    return checkMemory(dir, "en").filter((i) => i.file.endsWith("topics/a.md") && /possible secret/.test(i.message)).map((i) => i.level).join() || "none";
  };
  const TABLE = {
    error: [
      // Markdown around the name, the sign or the value (NV-E2E-2)
      `- **Password**: ${v}`, `- **Password:** ${v}`, `- \`DB_PASSWORD\`: ${v}`, `- \`DB_PASSWORD\`: \`${v}\``, `__Token__: ${v}`, `**\`API_KEY\`** = "${v}"`, `- **API key**: ${v}`, `*secret* : *${v}*`,
      `| DB_PASSWORD | ${v} |`, `|\`DB_PASSWORD\`|\`${v}\`|`, `| prod | **API_TOKEN** | ${v} | rotate |`, `| Password | ${v}`,
      // values with no words in them
      `DB_PASSWORD=${v}`, "password: Sup3rSecret", "password: argon2id-Xy7", "secret_key: hmac-Xy7Kq9ZzQ1", "private_key: rsa-4096-Xy7Kq9", "password: bcrypt12345", "password: 12345678",
      `token: prod-${v}`, "access_key: 550e8400-e29b-41d4-a716-446655440000", "token: xkqz12-wvbn34-ploq56", "token: a1-b2-c3-d4", "token: k3y-p4ss-w0rd", "password: mail-server1!Xy9$k", "secret: s3-prod-key1/Xy7Kq9Zz", "token: 9f8e7d6c-prod", `token: password: ${v}`,
      "token: --Xy7Kq9ZzQ1-a+b/c==", "Password: `--color-9f8e7d6c5b`",
      // a weak password or key is made of words and a number, too, and a provider's token of words
      "password: Summer-2024", "password: Senha_123", "db_password: postgres_1234", "DB_PASSWORD=redevkit-prod-2024", "API_KEY=live-key-8842", "api_key: prod-api-key-1", "JWT_SECRET=super-secret-key-123",
      "token: glpat-Abcd-Efgh-1234", "token: npm_abcdefgh1234", "token: whsec_abcdefgh12", "API_TOKEN=prod-api-1234", "password: 01-01-1990", "password: admin/1234", "password: Summer+2024",
      "token: color-a9f8e7d6c5b4a3f2e1d0", "API_TOKEN=font-3f9a8b7c6d5e4f3a",
      // one real value next to harmless ones
      `access token: 30-minutes\npassword: ${v}`,
    ],
    warn: [
      // dates, durations and names (NV-CLI-3)
      "private_key: id_ed25519", "csrf_token: double-submit-v2", "access_key: s3-prod-key1", "access token: 30-minutes", "access token: 15minutes", "refresh token: 2026-12-24", "refresh token: 2026-12-24T10:00:00Z.", "refresh token: 24/12/2026", "password: min-12-chars", "- **Refresh token**: `30-day-rolling`,", "secret: DB_PASSWORD_2",
      // algorithms, one per family (B:CLI-15)
      "password: scrypt-N16384", "reset token: sha3-256", "token: ES256-signed", "token: jwt-rs256", "token: HS512-signed", "token: PS384-signed", "private_key: EdDSA-Ed25519", "private_key: Ed25519-raw", "password: argon2id-v19", "Password: argon2id (server side)", "secret: AES-256-GCM",
      "**Password**: required field", "DB_PASSWORD=/run/secrets/db_password1", "- **Password**: PBKDF2-SHA256-600000", "- **Token**: SHA-256/base64url",
      // paths, combinations and references
      "- **Token**: `src/auth/oauth2.ts`", "- **Password**: specs/001-auth/spec.md", "- **Token**: /api/v1/refresh", "- **Token**: JWT/RS256", "- **Private key**: PKCS8/PEM", "- **Token**: OAuth2/OIDC", "- **Access key**: Alt+Shift+F10",
      "- **Password**: T001-T004", "- **Token**: FR-001/FR-002", "- **Token**: RFC7519/JWT", "- **Refresh token**: 7d-rotation", "- **Access token**: 15min-JWT", "- **Access token**: expires_in=3600", "- **Token**: bg-blue-500/80", "- **Password**: minimo-12-caracteres",
    ],
    none: [
      // design tokens (NV-E2E-3)
      "- Primary design token: color-primary-500", "- Token: --color-primary-500", "- **Token**: `--radius-2xl`", "token: spacing-4", "token: font-size-300", "token: shadow-elevation-2", "token: motion-duration-200", "| Token | --color-primary-500 |",
      // tables: a header, and cells that only describe
      "| Password | Description |\n|---|---|", "| Token | required |", "| refresh token | 2026-12-24 |", "| csrf_token | double-submit-v2 |", "| password | argon2id |", `| password | see ticket ${v} |`, `| password_hash_rounds | ${v} |`, "cat token | sha256sum",
      "| Token | src/auth/oauth2 |", "| Access token | 15min/JWT |", "| password | varchar255 |",
      // the value is not on the next line of an empty one
      'password: ""\ndatabase_v2_1234567: x', "**Token:**\n\n**Phase2Done**",
      "max_tokens: 100000000", "secretary: 12345678", "token: abc1234", "AWS_SECRET_ACCESS_KEY=<your-key-1234>", "The private key: kept in vault-12345678",
    ],
  };
  try {
    for (const [expected, lines] of Object.entries(TABLE)) for (const line of lines) assert.equal(level(line), expected, line);
  } finally {
    rm(dir);
  }
});
