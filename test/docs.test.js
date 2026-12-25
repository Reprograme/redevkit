// Documentation consistency (PLANO §13.4 rows D2–D8, §14 F9).
// - docs/metodo.md may only use spec-driven method terms that exist in kit/templates/.
// - Every relative Markdown link in the READMEs and docs/*.md resolves to an existing file.
// - The redevkit-* skills cited in the docs exist in the kit.
// - Every `redevkit <command> --option` in the docs exists in the CLI. Only in the READMEs is every other
//   option checked too: the other docs also cite options of the audits and of other programs.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { buildProgram } from "../src/cli.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const listFiles = (dir) => {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const abs = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(abs));
    else if (entry.isFile()) out.push(abs);
  }
  return out;
};

const READMES = ["README.md", "README.pt-BR.md"];
const DOCS = [...READMES, ...fs.readdirSync(path.join(ROOT, "docs")).filter((f) => f.endsWith(".md")).map((f) => `docs/${f}`)];

// Terms the old Spec Kit method doc used without any support in its templates (D3, D4, D6).
const METHOD_TERMS = [
  "Phase -1",
  "Fase -1",
  "Article",
  "Artigo",
  "Simplicity Gate",
  "Integration-First",
  "implementation-details",
  "File Creation Order",
];

const templateText = listFiles(path.join(ROOT, "kit", "templates"))
  .filter((f) => f.endsWith(".md"))
  .map((f) => fs.readFileSync(f, "utf8"))
  .join("\n")
  .toLowerCase();

/** Remove fenced code blocks and inline code spans, keeping line count. */
const stripCode = (text) =>
  text
    .replace(/^(```|~~~)[^\n]*\n[\s\S]*?^\1[^\n]*$/gm, (m) => m.replace(/[^\n]/g, ""))
    .replace(/`[^`\n]*`/g, "");

test("docs/metodo.md uses only method terms that exist in kit/templates", () => {
  const metodo = read("docs/metodo.md").toLowerCase();
  for (const term of METHOD_TERMS) {
    const t = term.toLowerCase();
    if (metodo.includes(t)) {
      assert.ok(templateText.includes(t), `docs/metodo.md mentions "${term}", which no file under kit/templates/ contains`);
    }
  }
});

test("docs/metodo.md covers the gates, the TDD line and the task grammar", () => {
  const metodo = read("docs/metodo.md");
  for (const g of ["G1", "G2", "G3", "G4", "G5", "G6", "G7"]) assert.ok(metodo.includes(g), `gate ${g} missing`);
  for (const line of ["**TDD**: required", "**TDD**: waived"]) {
    assert.ok(metodo.includes(line), `"${line}" missing from docs/metodo.md`);
    assert.ok(templateText.includes(line.toLowerCase()), `"${line}" missing from kit/templates`);
  }
  assert.ok(metodo.includes("- [ ] T012 [P] [US1] descrição — caminho — @persona — VERIFY: critério"), "task line grammar missing");
});

test("every relative Markdown link in the READMEs and docs/*.md resolves", () => {
  const broken = [];
  for (const rel of DOCS) {
    const text = stripCode(read(rel));
    const targets = [
      ...[...text.matchAll(/!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/g)].map((m) => m[1]),
      ...[...text.matchAll(/^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s|$)/gm)].map((m) => m[1]),
    ];
    for (const target of targets) {
      if (/^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith("#")) continue; // URL, mailto, same-file anchor
      const file = decodeURIComponent(target.split("#")[0].split("?")[0]);
      const abs = path.resolve(ROOT, path.dirname(rel), file);
      if (!fs.existsSync(abs)) broken.push(`${rel} -> ${target}`);
    }
  }
  assert.deepEqual(broken, [], `broken links:\n${broken.join("\n")}`);
});

/** A redevkit-* name: lowercase words and digits joined by dashes (never cut at a digit). */
const NAME = "redevkit-[a-z0-9]+(?:-[a-z0-9]+)*";
const SKILL_CONTEXT = /\b(skills?|comandos?|commands?|fases?|phases?)\b/i;
const NOT_A_SKILL = /\b(MCP|server|servidor)\b/i;

/**
 * Skill/command references in a doc, with the line they are on (A22). Only these count:
 * - invocations: `/redevkit-x` (Claude Code) and `$redevkit-x` (Codex);
 * - kit or installed skill paths: kit/commands|phases|memory/redevkit-x, .claude|.agents/skills/redevkit-x;
 * - placeholders: {{SKILL:redevkit-x}}, {{CMD:redevkit-x}}, {{SKILLDIR:redevkit-x}};
 * - a code span holding only the name, as a table row's first cell or on a line that talks about
 *   skills, commands or phases, unless the name is called an MCP server there.
 * Plain mentions (an MCP server called redevkit-memory, a ZIP called redevkit-win-x64-1.0.0.zip) are
 * not skill references.
 */
const citedSkills = (text) => {
  const out = [];
  text.split(/\r?\n/).forEach((line, i) => {
    const add = (name) => out.push({ line: i + 1, name });
    for (const m of line.matchAll(new RegExp(`(?<![\\w.\\/-])[/$](${NAME})(?![\\w.-]*[\\w/])`, "g"))) add(m[1]);
    for (const m of line.matchAll(new RegExp(`(?:kit/(?:commands|phases|memory)|\\.(?:claude|agents)/skills)/(${NAME})(?![\\w.-])`, "g"))) add(m[1]);
    for (const m of line.matchAll(new RegExp(`\\{\\{(?:SKILL|CMD|SKILLDIR):(${NAME})\\}\\}`, "g"))) add(m[1]);
    for (const m of line.matchAll(new RegExp(`\`(${NAME})\``, "g"))) {
      const after = line.slice(m.index + m[0].length, m.index + m[0].length + 24);
      const before = line.slice(Math.max(0, m.index - 24), m.index);
      if (NOT_A_SKILL.test(after) || NOT_A_SKILL.test(before)) continue;
      const firstCell = new RegExp(`^\\s*\\|\\s*\`${m[1]}\`\\s*\\|`).test(line);
      if (firstCell || SKILL_CONTEXT.test(line)) add(m[1]);
    }
  });
  return out;
};

const knownSkills = () =>
  new Set(
    ["commands", "phases", "memory"].flatMap((d) =>
      fs
        .readdirSync(path.join(ROOT, "kit", d), { withFileTypes: true })
        .filter((e) => e.isDirectory())
        .map((e) => e.name),
    ),
  );

test("skill-reference detector: real invocations only, full names (A22)", () => {
  const names = (text) => citedSkills(text).map((c) => c.name);
  // Not skills: the MCP server name and a ZIP file name.
  assert.deepEqual(names("approve the `redevkit-memory` MCP server"), []);
  assert.deepEqual(names("- [ ] `/mcp` lists `redevkit-memory` with tools."), []);
  assert.deepEqual(names("- Build: `redevkit-win-x64-1.0.0.zip` (sha256 in `dist/*.sha256`)"), []);
  assert.deepEqual(names("the skill list names the `redevkit-memory` server"), []);
  // Skills, with digits kept in the name.
  assert.deepEqual(names("Claude Code: `/redevkit-new`; Codex: `$redevkit-new`"), ["redevkit-new", "redevkit-new"]);
  assert.deepEqual(names("| `redevkit-plan` | Spec, roteamento |"), ["redevkit-plan"]);
  assert.deepEqual(names("see kit/phases/redevkit-assess-intake/SKILL.md"), ["redevkit-assess-intake"]);
  assert.deepEqual(names("run /redevkit-x64-tool now"), ["redevkit-x64-tool"]);
  assert.deepEqual(names("o comando `redevkit-test`"), ["redevkit-test"]);
  // Negative case: an invocation of a skill that does not exist must be caught.
  const known = knownSkills();
  const unknown = citedSkills("Rode `/redevkit-nonexistent` depois do plano.").filter((c) => !known.has(c.name));
  assert.deepEqual(unknown.map((c) => c.name), ["redevkit-nonexistent"]);
});

test("redevkit-* skills cited in the docs exist in the kit", () => {
  const known = knownSkills();
  const unknown = [];
  for (const rel of DOCS) {
    for (const c of citedSkills(read(rel))) {
      if (!known.has(c.name)) unknown.push(`${rel}:${c.line}: ${c.name}`);
    }
  }
  assert.deepEqual(unknown, [], `unknown skill names:\n${unknown.join("\n")}`);
});

test("options in the READMEs exist in the CLI or in a command skill", () => {
  const options = new Set();
  const walk = (cmd) => {
    for (const o of cmd.options) if (o.long) options.add(o.long);
    for (const sub of cmd.commands) walk(sub);
  };
  walk(buildProgram());
  // Command-skill flags come from the argument-hint of each command.
  for (const dir of fs.readdirSync(path.join(ROOT, "kit", "commands"))) {
    const skill = read(`kit/commands/${dir}/SKILL.md`);
    const hint = /^argument-hint:\s*(.*)$/m.exec(skill)?.[1] ?? "";
    for (const m of hint.matchAll(/--[a-z][a-z-]*/g)) options.add(m[0]);
  }
  const readme = READMES.map(read).join("\n");
  const unknownOptions = [...new Set([...readme.matchAll(/(?<![\w-])--[a-z][a-z-]*/g)].map((m) => m[0]))].filter((o) => !options.has(o));
  assert.deepEqual(unknownOptions, [], `the READMEs cite options the CLI and the commands do not have: ${unknownOptions.join(", ")}`);
});

/**
 * CLI calls in the code of a doc (fenced blocks and code spans), as { line, command, options }. The
 * package may be called through npx, with a version, or by its file in the repository.
 */
const citedCalls = (text) => {
  const out = [];
  let fenced = false;
  text.split(/\r?\n/).forEach((line, i) => {
    if (/^\s*(?:```|~~~)/.test(line)) {
      fenced = !fenced;
      return;
    }
    const codes = fenced ? [line.replace(/(^|\s)#.*$/, "")] : [...line.matchAll(/`([^`]+)`/g)].map((m) => m[1]);
    for (const code of codes) {
      for (const m of code.matchAll(/(?:^|\s)(?:redevkit(?:@\S+)?|\S*bin\/redevkit\.js)\s+([a-z][a-z-]*)([^;&|]*)/g)) {
        out.push({ line: i + 1, command: m[1], options: m[2].match(/(?<![\w-])--[a-z][a-z-]*/g) ?? [] });
      }
    }
  });
  return out;
};

test("every CLI call in the docs uses a command that exists, with options of that command (TST-08)", () => {
  const program = buildProgram();
  const longs = (cmd) => [...cmd.options.map((o) => o.long), ...cmd.commands.flatMap(longs)];
  const known = new Map(program.commands.map((c) => [c.name(), new Set(["--help", ...program.options.map((o) => o.long), ...longs(c)])]));
  const problems = (text, rel) =>
    citedCalls(text).flatMap((c) => (known.has(c.command) ? c.options.filter((o) => !known.get(c.command).has(o)).map((o) => `${rel}:${c.line}: redevkit ${c.command} has no ${o}`) : [`${rel}:${c.line}: no command ${c.command}`]));
  // The detector itself: another command's option, an unknown command, and text that is not a call.
  assert.deepEqual(problems("`redevkit status --yes`\n```bash\nnpx redevkit@1.5.0 instal --here # comment\n```", "x"), ["x:1: redevkit status has no --yes", "x:3: no command instal"]);
  assert.deepEqual(problems("redevkit is a kit; `npx redevkit init app --yes && npm run x --y`, `redevkit-plan --auto`, `redevkit/`", "x"), []);
  const calls = DOCS.map((rel) => citedCalls(read(rel)).length).reduce((a, b) => a + b, 0);
  assert.ok(calls > 50, `${calls} calls found`);
  assert.deepEqual(DOCS.flatMap((rel) => problems(read(rel), rel)), []);
});
