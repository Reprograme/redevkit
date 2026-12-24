// Documentation findings of the 1.5.2 audit (DOC-01, DOC-02, DOC-04, DOC-10, DOC-17, DOC-18): what
// the READMEs, the kit's AGENTS.md block and the changelog say, checked against the CLI and the kit.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { buildProgram } from "../src/cli.js";
import { ROOT, cli, has, rm, tmpProject } from "./helpers.js";

const readRoot = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8");
const READMES = ["README.md", "README.pt-BR.md"];

/** Rows of the first table after a header that starts with `| <header>`. */
const tableRows = (text, header) => {
  const lines = text.split(/\r?\n/);
  const start = lines.findIndex((l) => l.startsWith(`| ${header}`));
  assert.notEqual(start, -1, `table "${header}" not found`);
  const rows = [];
  for (let i = start + 2; lines[i]?.startsWith("|"); i++) rows.push(lines[i]);
  return rows;
};
const initRows = { "README.md": "`init` option", "README.pt-BR.md": "Opção do `init`" };
const rowOf = (rel, option) => tableRows(readRoot(rel), initRows[rel]).find((r) => r.includes(option)) ?? "";

test("DOC-17 the init table of both READMEs lists every init option, and no other", () => {
  const init = buildProgram().commands.find((c) => c.name() === "init");
  const expected = init.options.map((o) => o.long).sort();
  for (const rel of READMES) {
    const listed = tableRows(readRoot(rel), initRows[rel]).flatMap((r) => r.split("|")[1].match(/--[a-z-]+/g) ?? []);
    assert.deepEqual([...listed].sort(), expected, rel);
  }
});

test("DOC-01 --here with a directory is a usage error, and the READMEs say so", () => {
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "foo", "--here", "--yes"], dir).status, 2);
    assert.deepEqual(fs.readdirSync(dir), []);
  } finally {
    rm(dir);
  }
  assert.match(rowOf("README.md", "--here"), /cannot be combined with `\[dir\]`/);
  assert.match(rowOf("README.pt-BR.md", "--here"), /não pode ser combinado com `\[dir\]`/);
});

test("DOC-02 without a TTY, init needs --yes except with --dry-run; --help and the READMEs agree", () => {
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "--dry-run"], dir).status, 0);
    assert.equal(cli(["init"], dir).status, 2);
    assert.deepEqual(fs.readdirSync(dir), []);
    assert.match(cli(["init", "--help"], dir).stdout.replace(/\s+/g, " "), /required without a TTY, except with --dry-run/);
  } finally {
    rm(dir);
  }
  assert.match(rowOf("README.md", "--yes"), /except with `--dry-run`/);
  assert.match(rowOf("README.pt-BR.md", "--yes"), /exceto com `--dry-run`/);
  assert.doesNotMatch(readRoot("README.md"), /also applies to `--dry-run`/);
  assert.doesNotMatch(readRoot("README.pt-BR.md"), /inclusive com `--dry-run`/);
});

test("DOC-10 a first init over an empty folder makes no backup; uninstall is the way back", () => {
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "--yes", "--target", "codex"], dir).status, 0);
    assert.equal(cli(["rollback"], dir).status, 1); // no backup to restore
    assert.equal(cli(["uninstall", "--yes"], dir).status, 0);
    assert.equal(has(dir, "AGENTS.md"), false); // only init's empty heading, and no CLAUDE.md points to it (CLI-19)
    assert.equal(has(dir, ".agents/skills/redevkit-plan/SKILL.md"), false);
  } finally {
    rm(dir);
  }
  assert.match(readRoot("README.md").replace(/\s+/g, " "), /A first `init` that changed no file of yours creates no backup/);
  assert.match(readRoot("README.pt-BR.md").replace(/\s+/g, " "), /Um primeiro `init` que não alterou nenhum arquivo seu não cria backup/);
});

test("DOC-04 no diagram or chain sends an approved plan to the enhance command", () => {
  // The kit is the source of truth: the plan command hands off to create only.
  assert.doesNotMatch(readRoot("kit/commands/redevkit-plan/SKILL.md").split("## Handoff")[1], /redevkit-enhance/);
  const wrong = /\bplan`?\s*(?:→|->)\s*`?[/$]?(?:redevkit-)?(?:create`?(?:\s*[/|]\s*|\s+(?:or|ou)\s+)`?[/$]?(?:redevkit-)?)?enhance/;
  for (const chain of ["plan → enhance", "`/redevkit-plan` -> `/redevkit-enhance`", "plan → create | enhance", "plan → create ou enhance"]) assert.match(chain, wrong);
  assert.doesNotMatch("plan → create → test, or enhance → test", wrong);
  for (const rel of [...READMES, "docs/metodo.md", "docs/comandos.md", "kit/context/AGENTS.block.md"]) assert.doesNotMatch(readRoot(rel), wrong, rel);
  for (const rel of READMES) {
    const diagram = /```mermaid\n(flowchart TD[\s\S]*?)```/.exec(readRoot(rel).replace(/\r\n/g, "\n"))[1];
    const edges = [...diagram.matchAll(/^\s*(\w+)(?:[[({].*?[\])}])?\s+-\.?-?>(?:\|[^|]*\|)?\s*(\w+)/gm)].map((m) => `${m[1]}>${m[2]}`);
    for (const e of ["PLAN>CR", "CR>TS", "EN>TS", "EN>PLAN", "VF>CR", "VF>EN"]) assert.ok(edges.includes(e), `${rel}: ${e} missing (${edges.join(" ")})`);
    const reach = (from, to) => edges.includes(`${from}>${to}`);
    assert.equal(reach("PLAN", "EN"), false, rel);
    assert.equal(edges.some((e) => e.includes("KIND")), false, rel);
  }
});

test("DOC-18 every bracketed version of the changelog has its link definition, and only those", () => {
  const text = readRoot("CHANGELOG.md");
  const headings = [...text.matchAll(/^## \[([^\]]+)\]/gm)].map((m) => m[1]);
  const definitions = [...text.matchAll(/^\[([^\]]+)\]: (\S+)$/gm)].map((m) => ({ name: m[1], url: m[2] }));
  assert.ok(headings.length >= 10);
  assert.deepEqual(definitions.map((d) => d.name).sort(), [...headings].sort());
  // Each released version compares with the version right below it; the first tag has its own page.
  const released = headings.filter((h) => /^\d/.test(h));
  released.forEach((v, i) => {
    const { url } = definitions.find((d) => d.name === v);
    const older = released[i + 1];
    assert.ok(url.endsWith(older ? `/compare/v${older}...v${v}` : `/releases/tag/v${v}`), `${v}: ${url}`);
  });
});
