// Review 8, slice "phases and memory" (FAS): guards for the rules of kit/phases and kit/memory. Where a
// rule can run (the ignore patterns, the task line pattern, the doctor contract) the test runs it.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { checkMemory } from "../src/commands/doctor.js";
import { KIT_ROOT } from "../src/core/render.js";
import { rm, tmpProject, write } from "./helpers.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const flat = (text) => text.replace(/\s+/g, " ");
const phase = (name) => flat(raw(`phases/redevkit-${name}/SKILL.md`));
/** The text from `start` up to `end` (exclusive), both literal. */
const between = (text, start, end) => {
  const from = text.indexOf(start);
  assert.notEqual(from, -1, `not found: ${start}`);
  const to = text.indexOf(end, from + start.length);
  assert.notEqual(to, -1, `not found after "${start}": ${end}`);
  return text.slice(from, to);
};
const TASK_FORMAT = "phases/redevkit-tasks/references/task-format.md";

test("FAS-01: the ignore patterns the implement phase appends keep secrets out of git and .env.example in", () => {
  const step = between(phase("implement"), "### 3. Ignore files", "### 4.");
  const patterns = [...between(step, "Append missing", "the last matching line").matchAll(/`(!?\.env[^` ]*)`/g)].map((m) => m[1]);
  const dir = tmpProject();
  try {
    assert.equal(spawnSync("git", ["init", "-q"], { cwd: dir }).status, 0);
    // The user's file already had the exception: the lines go after it.
    write(dir, ".gitignore", [".env", "!.env.example", ...patterns, ""].join("\n"));
    const names = [".env", ".env.local", ".envrc", "sub/.env", ".env.example"];
    const out = spawnSync("git", ["check-ignore", "--no-index", ...names], { cwd: dir, encoding: "utf8" });
    assert.deepEqual(out.stdout.trim().split(/\r?\n/), names.slice(0, -1));
  } finally {
    rm(dir);
  }
  assert.match(step, /the last matching line wins/);
  assert.match(step, /`git check-ignore --no-index \.env \.env\.example` prints only `\.env`/);
});

test("FAS-02: a UI change through enhance does not leave DESIGN.md without an owner", () => {
  const need = raw("phases/redevkit-tasks/SKILL.md").split("\n").find((l) => l.startsWith("| `DESIGN.md`"));
  assert.match(need, /the plan creates it at its DESIGN\.md gate, `\{\{CMD:redevkit-enhance\}\}` after the change is approved/);
  assert.match(need, /missing there, write the tasks and report it/);
});

test("FAS-03: an advisory finding that stays is a pending check for converge, not a gap", () => {
  const note = between(phase("converge"), "A `[X]` task with an indented", "A gap already covered");
  assert.match(note, /not a gap \([^)]*an advisory audit finding the code cannot resolve\)/);
  assert.match(note, /an audit that still reports that advisory finding is the expected state/);
});

test("FAS-03, PTE-02: the orchestrate gate has the exception of the accepted violation", () => {
  assert.match(phase("orchestrate"), /Gates always stop the run for the user, even with `--auto`: a constitution conflict the user has not accepted in the plan \(G3; `\{\{SKILLDIR:redevkit-plan\}\}\/references\/plan-stage\.md` § Accepted violation\)/);
});

test("FAS-04: the severity scales give a level to every gap", () => {
  const scale = between(phase("converge"), "4. **Assign severity.**", "5. **Show the findings**");
  const level = (name, next) => between(`${scale} END`, `${name}:`, next);
  assert.match(level("HIGH", "MEDIUM:"), /`missing` or `partial` on a core requirement, or any other `contradicts` on a requirement, a success criterion or an acceptance scenario/);
  assert.match(level("MEDIUM", "LOW:"), /`missing` or `partial` on a secondary requirement/);
  assert.match(level("LOW", "END"), /A missing, partial or contradicted FR, SC or acceptance scenario is never LOW/);
  assert.match(between(phase("analyze"), "- HIGH:", "- MEDIUM:"), /any other functional requirement with no task/);
});

test("FAS-05: only an applied fix can end verified", () => {
  const t = phase("bug-test");
  assert.match(between(t, "- `verified`:", "- `partial`:"), /`fix\.md` has the status `applied`/);
  assert.match(t, /A `fix\.md` with the status `partial` or `not-applied` never ends `verified`, even with every check green: the result is `failed` when the symptom still reproduces or the fix breaks the suite, otherwise `partial`/);
  assert.match(between(t, "## Preconditions", "## Steps"), /the status, the changes and the regression test from the fix/);
});

test("FAS-06: the open spec checklist recommends first and says what a run without the user does", () => {
  const step = between(phase("implement"), "### 1. Checklists", "### 2.");
  assert.match(step, /stop and fix the spec \(Recommended\), or proceed/);
  assert.match(step, /In `--auto` or non-interactive runs, proceed .*exception to adopting the recommendation/);
});

test("FAS-07: the doctor contract describes how the doctor finds the active feature", () => {
  const dir = tmpProject();
  const errors = (body) => {
    write(dir, ".redevkit/memory/active.md", `---\ntype: active\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\n${body}\n`);
    return checkMemory(dir, "en").filter((i) => /active feature path/.test(i.message)).length;
  };
  try {
    assert.equal(errors("## Active feature\n\n- Current work: specs/999-missing"), 0);
    assert.equal(errors("## Active feature\n\n- Feature: none\n\n## Next steps\n\n- Feature: specs/998-removed"), 1);
  } finally {
    rm(dir);
  }
  const c = flat(raw("memory/redevkit-memanager/references/doctor-contract.md"));
  assert.match(c, /The doctor takes the first `- Feature: specs\/NNN-\.\.\.` line of the whole file/);
  assert.match(c, /a path without that label is not checked/);
});

test("FAS-08: the task line pattern refuses a misplaced or repeated [P]", () => {
  const source = /Valid line pattern[^]*?```text\n(.+)\n```/.exec(raw(TASK_FORMAT).replace(/\r/g, ""))[1];
  assert.doesNotMatch(source, /\(\?[!=<]/, "ripgrep has no lookaround");
  const re = new RegExp(source);
  const rest = "do it — src/a.ts — @backend-specialist — VERIFY: it runs";
  for (const head of ["[ ] T001", "[X] T1000 [P]", "[!] T012 [US1]", "[ ] T012 [P] [US12]"]) assert.match(`- ${head} ${rest}`, re);
  for (const head of ["[ ] T001 [US1] [P]", "[ ] T001 [P] [P]", "[ ] T01"]) assert.doesNotMatch(`- ${head} ${rest}`, re);
  assert.match(flat(raw(TASK_FORMAT)), /The pattern cannot exclude `@orchestrator`: a line with it as the persona is invalid too/);
  // Every task line the kit ships still matches.
  let seen = 0;
  for (const rel of [TASK_FORMAT, "phases/redevkit-converge/SKILL.md", "templates/en/tasks.md", "templates/pt-BR/tasks.md"]) {
    for (const line of raw(rel).split(/\r?\n/).map((l) => l.trim()).filter((l) => /^- \[.\] T\d{3} .* — @[a-z-]+ — VERIFY: /.test(l))) {
      assert.match(line, re);
      seen++;
    }
  }
  assert.ok(seen > 20, `${seen} lines`);
});

test("FAS-09: the Branch line of the spec is written only after the branch exists", () => {
  const s = phase("specify");
  assert.match(between(s, "7. **Write the spec.**", "8. **Quality loop.**"), /Remove the `\*\*Branch\*\*` line: only the branch offer \(step 11\) writes it/);
  assert.match(between(s, "## Branch offer", "## Light mode"), /After creating it, add the `\*\*Branch\*\*:` line to `spec\.md`.* without a new branch the spec has no such line/);
});

test("FAS-10: regenerating tasks.md never drops done or blocked tasks, their IDs or the round counter", () => {
  const t = phase("tasks");
  assert.doesNotMatch(t, /regenerate everything/);
  const s = between(t, "## Existing tasks.md", "## Append mode");
  assert.match(s, /new tasks continue from the highest `T` number/);
  assert.match(s, /`## Phase N: Convergence` heading .*always stays/);
});

test("FAS-11: light mode keeps the sections enhance and clarify append to", () => {
  assert.match(between(phase("specify"), "## Light mode", "## Approval"), /drop the other optional sections, but keep Clarifications and Enhancements \(step 7\.6\)/);
});

test("FAS-12: a vague request with no spec is not sent to clarify", () => {
  assert.match(between(phase("route"), "6. **Too vague", "7. **Precedence**"), /hand the request back to the caller, which asks the user what it means\. `\{\{SKILL:redevkit-clarify\}\}` fits only when the feature already has a `spec\.md`/);
});

test("FAS-13: git bisect is the one exception to the checkout rule, and never runs in auto", () => {
  const rules = between(phase("bug-assess"), "## Rules", "## Delegation");
  assert.match(rules, /changing the checkout is not\. The one exception is `git bisect`, with the user's consent and a clean working tree, always ended with `git bisect reset`/);
  assert.match(rules, /never run it in auto or non-interactive/);
});

test("FAS-14: the URL policy refuses the mapped form of every refused address", () => {
  const refuse = between(flat(raw("phases/redevkit-assess-intake/references/url-trust-policy.md")), "1. **Refuse outright**", "2. **Fetch without asking**");
  assert.match(refuse, /The IPv4-mapped IPv6 form of any address above, in either notation \(`::ffff:127\.0\.0\.1`, `::ffff:7f00:1`, `::ffff:169\.254\.169\.254`/);
  assert.doesNotMatch(refuse, /form of these/);
});

test("FAS-15: renumbering a feature finds its live references by search and leaves history alone", () => {
  const step = between(phase("specify"), "3. **Collision check.**", "4. **Create**");
  assert.match(step, /search `specs\/` and `\.redevkit\/` \(a hidden folder: include it\) for the old `NNN-short-name`/);
  assert.match(step, /bug assessments/);
  assert.match(step, /Leave history as written: .*deploy records.*`\.redevkit\/memory\/archive\/`/);
});

test("FAS-17: the checklist phase offers no depth it does not define", () => {
  assert.doesNotMatch(phase("checklist"), /release-gate|depth/);
});

test("FAS-18: a needs-clarification stage that was skipped is run, not edited", () => {
  assert.match(between(phase("assess-decide"), "## Resolving needs-clarification", "## Return"), /When the named stage was skipped and has no artifact, run that stage now with the answers as its input/);
});

test("FAS-19: a dated approval of the active feature means nothing waits", () => {
  const rule = between(phase("specify"), "- **Without the field**", "## Writing rules");
  assert.match(rule, /For the active one, `- Plan approved:` decides: with a date, nothing waits; with `no`, an Enhancement phase/);
});

test("FAS-20: analyze loads only sections the spec template has", () => {
  assert.doesNotMatch(phase("analyze"), /spec: overview/);
  assert.match(phase("analyze"), /spec: the Input line/);
  assert.match(raw("templates/en/spec.md"), /^\*\*Input\*\*:/m);
});

test("PTE-14: every right example of the checklist phase carries its dimension", () => {
  const rows = [...between(raw("phases/redevkit-checklist/SKILL.md"), "## Item examples", "Domain starters").matchAll(/\[([^\]]+)\] \|$/gm)];
  assert.ok(rows.length >= 4);
  for (const [, tags] of rows) assert.match(tags, /^(Completeness|Clarity|Consistency), (Spec §|Gap)/);
});

test("CMD-22: an import that keeps the originals is recorded where a resumed run looks for it", () => {
  const step = between(flat(raw("memory/redevkit-memanager/references/legacy-import.md")), "8. Apply the chosen option", "9. Set `updated`");
  const line = "- Legacy memory at <path> imported, originals kept (YYYY-MM-DD)";
  const keep = between(step, "**Import and keep the originals:**", "**Do not import:**");
  assert.ok(keep.includes(`\`active.md\` › Workflow preferences (\`${line}\`)`));
  assert.ok(flat(raw("commands/redevkit-new/SKILL.md")).includes(`\`${line}\``), "the new command names the same line");
  assert.match(between(step, "**Import and archive:**", "**Import and keep the originals:**"), /If the move is refused, .* the originals stay in place, recorded as in "keep the originals"/);
});

test("CMD-01: converge reports what waits for approval in any feature it analyzes, the active one included", () => {
  assert.match(between(phase("converge"), "## Report to the caller", "Next step:"), /What waits for approval in the analyzed feature, the active one included \(step 3\), with no effect on the outcome/);
});

test("CLI-07, REL-14, CLI-15: the doctor contract lists the headings and the secret patterns the doctor checks", () => {
  const contract = raw("memory/redevkit-memanager/references/doctor-contract.md");
  const dir = tmpProject();
  const issues = (file, body, lang = "en") => {
    write(dir, `.redevkit/memory/${file}`, `---\ntype: ${file.replace(".md", "")}\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\n${body}\n`);
    return checkMemory(dir, lang).filter((i) => i.file.endsWith(file));
  };
  const secret = (body) => issues("tech.md", body).filter((i) => /possible secret/.test(i.message)).map((i) => i.level);
  const tokens = (text) => [...text.matchAll(/`([^`]+)`/g)].map((m) => m[1]);
  try {
    const row = contract.split("\n").find((l) => l.startsWith("| Invariants |")).split("|")[2];
    const headings = tokens(row).filter((t) => t.startsWith("## "));
    assert.deepEqual(headings, ["## Invariants", "## Invariantes"]);
    for (const lang of ["en", "pt-BR"]) for (const h of headings) assert.deepEqual(issues("system.md", h, lang), [], `${lang} ${h}`);
    assert.doesNotMatch(row, /when `lang`/);

    // Every token the contract names is one the doctor reports.
    const value = "Zx9".repeat(14);
    const list = flat(between(contract, "Basic secret patterns", "## Formats the doctor parses"));
    const prefixes = tokens(between(list, "provider tokens (", ")"));
    assert.deepEqual(prefixes, ["ghp_", "gh?_", "github_pat_", "glpat-", "npm_", "sk_live_", "rk_live_", "AIza", "xoxb-", "xox?-", "sk-"]);
    for (const p of [...prefixes.filter((x) => !x.includes("?")), "gho_", "xoxp-"]) assert.deepEqual(secret(`${p}${value}`), ["error"], p);
    const names = tokens(between(list, "Assignments:", "and in Portuguese"));
    const portuguese = tokens(between(list, "and in Portuguese", "in any case"));
    assert.deepEqual(portuguese, ["senha", "segredo", "chave de API", "chave de acesso", "chave secreta", "chave privada"]);
    for (const n of [...portuguese, "senha do banco", "SENHA_BANCO"]) assert.deepEqual(secret(`${n}: ${value}`), ["error"], n);
    assert.match(list, /44 digits of an invoice access key/);
    assert.deepEqual(secret(`chave de acesso: ${"1234".repeat(11)}`), []);
    assert.deepEqual(names, ["password", "passwd", "secret", "token", "api_key", "access_key", "account_key", "private_key", "secret_key", "-", "_"]);
    assert.match(list, /also with `-` or nothing for the `_`/);
    for (const n of names.slice(0, -2).flatMap((x) => [x, x.replace("_", "-"), x.replace("_", "")])) {
      for (const line of [`${n}=${value}`, `DB_${n}: ${value}`, `"${n}": "${value}"`]) assert.deepEqual(secret(line), ["error"], line);
      assert.deepEqual(secret(`${n}: required`), ["warn"], n);
    }
    assert.match(list, /with a digit in it is an error; without a digit, or when the value is only the name of an algorithm \(`argon2id`, `aes-256-gcm`\) or a system path \(`\/etc\/ssl\/server1\/key`\), a warning/);
    for (const a of ["argon2id", "aes-256-gcm", "/etc/ssl/server1/key"]) assert.deepEqual(secret(`Password: ${a}`), ["warn"], a);
    // Shorter than the length it states, or a longer name that only contains one: not reported, and the text says so.
    assert.match(list, /8 characters or more/);
    assert.deepEqual(secret("token: abc1234"), []);
    assert.match(list, /`AWS_SECRET_ACCESS_KEY` count, `private_key_path` does not/);
    assert.deepEqual(secret(`AWS_SECRET_ACCESS_KEY=${value}`), ["error"]);
    assert.deepEqual(secret(`private_key_path=${value}`), []);
  } finally {
    rm(dir);
  }
});
