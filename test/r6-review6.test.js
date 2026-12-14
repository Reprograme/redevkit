// Review 6: regression tests for the CLI and kit findings of the third verification report
// (B3, B4, B5, B8, M10, A22, A24, B17, M49/E15, F2-18, D-15, F2-15). No test runs claude or codex.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { mergeCodexConfig, unmergeCodexConfig, MARK } from "../src/core/runtime-config.js";
import { compare, isValid } from "../src/core/semver.js";
import { personaFile } from "../src/core/targets/claude.js";
import { BIN, cli, read, ROOT, rm, tmpProject, write } from "./helpers.js";

const kit = (rel) => fs.readFileSync(path.join(ROOT, "kit", ...rel.split("/")), "utf8");

test("B4: a managed key of another table does not hide the user's value of this one", () => {
  const entries = [{ table: "skills", key: "max_context_tokens", value: "10000" }];
  const text = `[features]\nmax_context_tokens = 1 ${MARK}\n\n[skills]\nmax_context_tokens = 4000\n`;
  const merged = mergeCodexConfig(text, entries);
  assert.equal(merged.ok, true);
  assert.deepEqual(merged.kept.map((k) => `${k.table}.${k.key}`), ["skills.max_context_tokens"]);
  // Our own line under the right table is still recognized as ours.
  const ours = mergeCodexConfig(`[skills]\nmax_context_tokens = 10000 ${MARK}\n`, entries);
  assert.deepEqual(ours.kept, []);
  // A dotted managed line under a parent header is ours too.
  const nested = mergeCodexConfig(`[mcp]\nservers.x = 1 ${MARK}\n`, [{ table: "mcp.servers", key: "x", value: "1" }]);
  assert.deepEqual(nested.kept, []);
});

test("B4: unmerge counts only the inline keys it could undo, and still writes the cleaned line", () => {
  const line = `features = { web_search = true } ${MARK} inline=features.absent_key`;
  const un = unmergeCodexConfig(`${line}\n`);
  assert.equal(un.ok, true);
  assert.equal(un.removed, 0);
  assert.equal(un.text, "features = { web_search = true }\n");
});

test("M10: inline list items are typed like block list items", () => {
  const { data } = parseFrontmatter('---\na: [1, true, "x, y", b]\nc:\n  - 1\n  - true\n---\n');
  assert.deepEqual(data.a, [1, true, "x, y", "b"]);
  assert.deepEqual(data.c, [1, true]);
});

test("B8: pre-release identifiers follow semver (no leading zero, none empty)", () => {
  assert.equal(isValid("1.0.0-01"), false);
  assert.equal(isValid("1.0.0-a..b"), false);
  assert.equal(isValid("1.0.0-0.rc.1"), true);
  assert.equal(compare("1.0.0-rc.2", "1.0.0-rc.10"), -1);
});

test("B8: a persona subagent file has one blank line before its body, whatever the body starts with", () => {
  for (const body of ["# Title\n", "\n# Title\n", "\n\n\n# Title\n"]) {
    assert.match(personaFile({ name: "x", description: "d" }, body), /^---\n[\s\S]*\n---\n\n# Title\n$/);
  }
});

test("B3: init --lang <other> --yes rewrites the CLAUDE.md pointer in the new language", () => {
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "--yes", "--target", "claude", "--lang", "pt-BR"], dir).status, 0);
    const pt = read(dir, "CLAUDE.md");
    const r = cli(["init", "--yes", "--target", "claude", "--lang", "en"], dir);
    assert.equal(r.status, 0, r.stderr);
    const en = read(dir, "CLAUDE.md");
    assert.notEqual(en, pt);
    assert.match(en, /^@AGENTS\.md\s*$/m);
    // Same language again: nothing to rewrite.
    assert.equal(cli(["init", "--yes", "--target", "claude", "--lang", "en"], dir).status, 0);
    assert.equal(read(dir, "CLAUDE.md"), en);
    // The rewrite is backed up: a rollback brings the pt-BR pointer back.
    assert.equal(cli(["rollback"], dir).status, 0);
    assert.equal(read(dir, "CLAUDE.md"), pt);
  } finally {
    rm(dir);
  }
});

test("B5: doctor checks MEMORY.md links written with -> or with a note after the target", () => {
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "--yes", "--target", "claude", "--lang", "en"], dir).status, 0);
    write(dir, ".redevkit/memory/MEMORY.md", "- [project] Old note -> missing-a.md (kept for history)\n- [project] Other → `missing-b.md` — moved\n");
    const r = spawnSync(process.execPath, [BIN, "doctor", "--json"], { cwd: dir, encoding: "utf8", env: { ...process.env, PATH: path.dirname(process.execPath) } });
    const messages = JSON.parse(r.stdout).issues.map((i) => i.message);
    assert.ok(messages.includes("index link does not resolve: missing-a.md"), messages.join("; "));
    assert.ok(messages.includes("index link does not resolve: missing-b.md"), messages.join("; "));
  } finally {
    rm(dir);
  }
});

test("M49/E15: the route table names every knowledge skill, and its examples carry references", () => {
  const route = kit("phases/redevkit-route/SKILL.md");
  const skills = fs.readdirSync(path.join(ROOT, "kit", "skills")).filter((s) => fs.existsSync(path.join(ROOT, "kit", "skills", s, "SKILL.md")));
  assert.deepEqual(skills.filter((s) => !route.includes(`\`${s}\``)), []);
  const examples = route.slice(route.indexOf("## Examples"));
  assert.match(examples, /references: `\{\{SKILLDIR:[a-z-]+\}\}\/references\/[a-z-]+\.md`/);
});

test("A24, A22, B17: WebOTP support, the null credential guard and the touched fallback", () => {
  const forms = kit("skills/frontend-architecture/references/forms.md");
  assert.doesNotMatch(forms, /Safari only in its newest release/);
  assert.match(forms, /Chromium only: Firefox and Safari have no `OTPCredential`/);
  const passkeys = kit("skills/api-patterns/references/passkeys.md");
  assert.equal((passkeys.match(/if \(!credential\) return;/g) ?? []).length, 2);
  const validation = kit("skills/frontend-architecture/references/form-validation.md");
  assert.match(validation, /addEventListener\("blur", \(e\) => \{ if \(edited\.has\(e\.target\)\) touch\(e\); \}, true\)/);
});

test("F2-18, D-15, F2-15: skipped label, memory precondition, G3 in the security auditor", () => {
  assert.doesNotMatch(kit("templates/pt-BR/reports/test-report.md"), /Ignorados/);
  for (const c of ["brainstorm", "plan", "enhance"]) assert.match(kit(`commands/redevkit-${c}/SKILL.md`), /Memory initialized \(`\.redevkit\/memory\/constitution\.md` exists\)/);
  assert.match(kit("personas/security-auditor.md"), /\(gate G3\)/);
});
