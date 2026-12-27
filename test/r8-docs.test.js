// Documentation findings of the 1.5.3 audit (DOC-NN): rules the docs state about the kit, checked
// against the file that defines each one, so a summary cannot drift from its source again.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { unsafeYamlValues } from "../src/core/validate.js";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { ROOT, cli, rm, tmpProject } from "./helpers.js";

const readRoot = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const flat = (rel) => readRoot(rel).replace(/\s+/g, " ");
/** The text of `rel` from the first match of `start` to the next match of `end`, on one line. */
const slice = (rel, start, end) => {
  const text = flat(rel);
  const from = text.search(start);
  assert.notEqual(from, -1, `${rel}: ${start} not found`);
  const rest = text.slice(from);
  const to = rest.slice(1).search(end);
  return to === -1 ? rest : rest.slice(0, to + 1);
};

test("DOC-02 the method says which files are outside the Tree fingerprint", () => {
  assert.match(flat("kit/commands/redevkit-test/references/code-state.md"), /what git ignores/);
  const text = slice("docs/metodo.md", /O fingerprint é um hash/, /Sem Python o fingerprint/);
  assert.match(text, /não rastreados que [^.]*o git ignora/);
  assert.doesNotMatch(text, /quando qualquer arquivo é criado/);
});

test("DOC-03 the MCP guide says where project servers load without an approval prompt", () => {
  const text = slice("docs/mcp.md", /Em sessão interativa/, /Para conferir:/);
  for (const term of ["claude -p", "Agent SDK", "nuvem", "disabledMcpjsonServers", "--strict-mcp-config"]) {
    assert.ok(text.includes(term), `docs/mcp.md: ${term} missing`);
  }
});

test("DOC-04 the Python requirement names the blocked deploy", () => {
  assert.match(flat("kit/commands/redevkit-test/references/code-state.md"), /no Python interpreter\): `BLOCKED`/);
  for (const rel of ["README.md", "README.pt-BR.md"]) {
    const row = readRoot(rel).split("\n").find((l) => l.startsWith("| **Python ≥ 3.9**"));
    assert.match(row, /deploy[^|]*`BLOCKED`[^|]*`OVERRIDDEN`/, rel);
  }
});

test("DOC-08 every G5 row gives the three limits that loops.md defines", () => {
  assert.match(flat("kit/commands/redevkit-test/references/loops.md"), /debug rounds is 3 or more .*? or when rounds without convergence reaches 3/);
  for (const rel of ["README.md", "README.pt-BR.md", "docs/metodo.md"]) {
    const row = readRoot(rel).split("\n").find((l) => l.startsWith("| G5 |"));
    assert.match(row, /5 (debug rounds|rodadas de debug).*3 (debug rounds|rodadas de debug).*3 (rounds without convergence|(rodadas )?sem convergir)/, rel);
  }
  const chain = /```text\n(feature nova:[\s\S]*?)```/.exec(readRoot("docs/metodo.md"))[1];
  assert.match(chain, /gaps +→ create → test → verify \(G5 [^)]*sem convergir\)/);
});

test("DOC-09 the method names both questions --auto never answers", () => {
  assert.match(flat("kit/commands/redevkit-test/SKILL.md"), /questions steps 3 and 4 keep for the user \(a test command that runs fewer tests, a `test-defect` question\)/);
  const text = slice("docs/metodo.md", /No `--auto`, a descrição/, /A cadeia para em todos os gates/);
  assert.match(text, /`test-defect`/);
  assert.match(text, /comando de teste/);
});

test("DOC-10 only a breaking contract change is a big change", () => {
  assert.match(flat("kit/commands/redevkit-enhance/SKILL.md"), /a breaking public contract change/);
  assert.match(slice("docs/metodo.md", /Uma mudança grande/, /Antes de implementar/), /mudança incompatível de contrato público/);
  assert.match(slice("docs/comandos.md", /Mudança grande \(/, /recomenda o plan/), /mudança incompatível de contrato público/);
});

test("DOC-13 the READMEs give the Node.js version the Markdown linter asks for", () => {
  const { devDependencies, engines } = JSON.parse(readRoot("package.json"));
  assert.ok(devDependencies["markdownlint-cli2"]);
  const major = (range) => Number(/\d+/.exec(range)[0]);
  const linter = major(JSON.parse(readRoot("node_modules/markdownlint-cli2/package.json")).engines.node);
  for (const rel of ["README.md", "README.pt-BR.md"]) {
    const line = readRoot(rel).split("\n").find((l) => l.startsWith("npm run lint:md"));
    // The line names the linter's Node.js when it is above the project's floor, and no version otherwise:
    // the requirements table already asks for more.
    if (linter > major(engines.node)) assert.match(line, new RegExp(`Node\\.js ≥ ${linter}\\b`), rel);
    else assert.doesNotMatch(line, /Node\.js ≥/, rel);
  }
});

test("DOC-15 the frontmatter examples of the authoring guide pass the validator they describe", () => {
  const blocks = [...readRoot("docs/kit-authoring.md").matchAll(/```yaml\n(---\n[\s\S]*?\n---\n)```/g)].map((m) => m[1]);
  assert.equal(blocks.length, 2);
  for (const block of blocks) {
    assert.deepEqual(unsafeYamlValues(block), []);
    assert.ok(parseFrontmatter(block).data.name);
  }
});

/** The section of docs/comandos.md for one command, on one line. */
const command = (name) => slice("docs/comandos.md", new RegExp(`## ${name} -`), / ## redevkit-/);

test("CMD-06 the docs say that a verify never reuses a FAIL run", () => {
  assert.match(flat("kit/commands/redevkit-verify/SKILL.md"), /A `FAIL` is never reused, whatever its class/);
  assert.match(command("redevkit-verify"), /inclusive todo `FAIL`, mesmo sobre o mesmo código/);
  const metodo = flat("docs/metodo.md");
  assert.match(metodo, /um `FAIL` nunca é reaproveitado, qualquer que seja a classe/);
  // The rules it replaced: some FAIL runs reused, others not.
  for (const rel of ["docs/metodo.md", "docs/comandos.md"]) {
    assert.doesNotMatch(flat(rel), /reaproveitou um `FAIL`|`FAIL` global (encerra|sem as classes)|nunca reaproveita um `FAIL` por/, rel);
  }
});

test("CMD-01 the docs keep content waiting for approval out of the test and the verify", () => {
  const token = "SKIPPED (waiting for approval)";
  for (const name of ["redevkit-test", "redevkit-verify"]) {
    assert.ok(flat(`kit/commands/${name}/SKILL.md`).includes(token), name);
    assert.ok(command(name).includes(token), `docs/comandos.md, ${name}`);
  }
});

test("CMD-02, CMD-08 the docs name the preview state files and the restarted preview", () => {
  const files = ["preview.log", "preview.pid", "preview.json"];
  const kit = slice("kit/commands/redevkit-preview/SKILL.md", /## Artifacts/, /## Memory phase 3/);
  for (const f of files) {
    assert.ok(kit.includes(f), f);
    assert.ok(command("redevkit-preview").includes(f), `docs/comandos.md: ${f}`);
  }
  assert.match(flat("docs/kit-authoring.md"), /\.redevkit\/tmp\/preview\.\{log,pid,json\}/);
  assert.match(flat("kit/commands/redevkit-verify/SKILL.md"), /a preview left running is restarted/);
  assert.match(command("redevkit-verify"), /um preview que já estava rodando é reiniciado/);
});

test("CMD-12, CMD-18 the docs say where --auto stops after create, new and brainstorm", () => {
  assert.match(command("redevkit-create"), /`--auto`[^.]*[.;] ?[^.]*faixa que deixa tarefas abertas fora dela, a cadeia para/);
  assert.match(command("redevkit-new"), /sem descrição, para depois do G1/i);
  assert.match(command("redevkit-brainstorm"), /um clarify que nada mudou numa feature com o plano aprovado/);
});

test("CMD-23 the docs say that a failed build, type check or secret check aborts the deploy", () => {
  assert.match(flat("kit/commands/redevkit-deploy/SKILL.md"), /A `FAIL` in the build, the type check or the secret check → outcome `aborted`/);
  assert.match(command("redevkit-deploy"), /`FAIL` no build, na checagem de tipos ou na de segredos encerra como `aborted`/);
});

test("CLI-03 the READMEs name both states rollback --list shows for a command cut short", () => {
  assert.match(readRoot("src/commands/rollback.js"), /\["preparing", "pending", "undone"\]/);
  for (const rel of ["README.md", "README.pt-BR.md"]) {
    const text = flat(rel);
    assert.match(text, /`--list`[^.]*`pending`/, rel);
    assert.match(text, /`--list`[^.]*`preparing`/, rel);
  }
});

test("CLI-02 a user file that is not UTF-8 stops the CLI, and the docs say so", () => {
  const dir = tmpProject();
  try {
    const file = path.join(dir, "AGENTS.md");
    const bytes = Buffer.from([0x23, 0x20, 0xe7, 0xf5, 0x0a]); // "# çõ" in Windows-1252
    fs.writeFileSync(file, bytes);
    assert.equal(cli(["init", "--yes"], dir).status, 1);
    assert.deepEqual(fs.readdirSync(dir), ["AGENTS.md"]);
    assert.ok(fs.readFileSync(file).equals(bytes));
  } finally {
    rm(dir);
  }
  for (const rel of ["README.md", "README.pt-BR.md", "docs/migracao.md"]) assert.match(flat(rel), /UTF-8 \([^)]*Windows-1252/, rel);
});

test("DOC-01 the READMEs list as asking exactly the audits the allowlist leaves out", () => {
  const { allow } = JSON.parse(readRoot("kit/runtime/claude-allow.json"));
  const audits = fs.readdirSync(path.join(ROOT, "kit", "audits")).filter((f) => f.endsWith(".py") && !["audit_common.py", "external_tools.py"].includes(f));
  const asks = audits.filter((f) => !allow.some((rule) => rule.includes(`/${f}`))).sort();
  assert.ok(asks.includes("test_runner.py"));
  for (const [rel, start, end] of [
    ["README.md", /so Claude Code asks:/, /The entries are not network-free/],
    ["README.pt-BR.md", /então o Claude Code pergunta:/, /As entradas não são livres de rede/],
  ]) assert.deepEqual([...slice(rel, start, end).matchAll(/`(\w+\.py)`/g)].map((m) => m[1]).sort(), asks, rel);
});
