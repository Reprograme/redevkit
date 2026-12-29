// Regression tests of the audit of 2.3.0 (round r35): CLI, kit and harness.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { calledSkills, missingDriverSkips, NONINTERACTIVE, permissionsPrompt, RUNNER, SCENARIOS } from "../e2e/run.mjs";
import { importsAgents, migratableContent } from "../src/core/context-files.js";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { loadKit, renderAll } from "../src/core/render.js";
import { validateSource } from "../src/core/validate.js";
import { cli, has, read, rm, ROOT, tmpProject, treeState, write } from "./helpers.js";

const SETTINGS = ".claude/settings.json";
const inProject = (fn) => () => {
  const dir = tmpProject();
  try {
    fn(dir);
  } finally {
    rm(dir);
  }
};
const ok = (args, dir) => {
  const r = cli(args, dir);
  assert.equal(r.status, 0, r.stderr + r.stdout);
  return r.stdout;
};
const init = (dir, target = "both", lang = "en") => ok(["init", "--target", target, "--lang", lang, "--yes"], dir);
const source = (rel) => fs.readFileSync(path.join(ROOT, "kit", ...rel.split("/")), "utf8").replace(/\r\n/g, "\n");
const remove = (dir, rel) => fs.rmSync(path.join(dir, ...rel.split("/")));

test("CLI-1: update says that Claude Code does not read the rules when CLAUDE.md does not import AGENTS.md", inProject((dir) => {
  init(dir);
  write(dir, "CLAUDE.md", "# Mine\n\nUse tabs.\n");
  const before = treeState(dir);
  for (const args of [["update", "--dry-run"], ["update"]]) assert.match(ok(args, dir), /! CLAUDE\.md does not import AGENTS\.md.*redevkit init/, args.join(" "));
  assert.deepEqual(treeState(dir), before, "update never changes it");
  write(dir, "CLAUDE.md", "@AGENTS.md\n\nUse tabs.\n");
  assert.doesNotMatch(ok(["update"], dir), /does not import/);
}));

test("CLI-2: the migration keeps an @AGENTS.md line that is an example inside a code fence", () => {
  const fenced = "Example:\n\n```md\n@AGENTS.md\n```\n\nEnd.";
  assert.equal(migratableContent(`@AGENTS.md\n\n${fenced}\n`), fenced);
  assert.equal(migratableContent("~~~~\n~~~\n@AGENTS.md\n~~~~\n@AGENTS.md\nx"), "~~~~\n~~~\n@AGENTS.md\n~~~~\nx");
  const nested = "- Put this in CLAUDE.md:\n\n    ```md\n    @AGENTS.md\n    ```";
  assert.equal(migratableContent(`${nested}\n`), nested);
  assert.equal(migratableContent("``` not a fence ``` \n@./AGENTS.md\nx"), "``` not a fence ``` \nx");
});

test("CLI-3: update reports a context file it brings back and a configuration file it leaves out", inProject((dir) => {
  init(dir);
  remove(dir, "AGENTS.md");
  remove(dir, "CLAUDE.md");
  remove(dir, SETTINGS);
  const dry = ok(["update", "--dry-run"], dir);
  for (const f of ["AGENTS.md", "CLAUDE.md"]) assert.match(dry, new RegExp(`^${f} does not exist and would be created again`, "m"));
  assert.equal(has(dir, "AGENTS.md"), false);
  const out = ok(["update"], dir);
  for (const f of ["AGENTS.md", "CLAUDE.md"]) assert.match(out, new RegExp(`^${f} did not exist and was created again`, "m"));
  assert.match(out, /! \.claude\/settings\.json does not exist .*redevkit update --restore/);
  assert.equal(has(dir, SETTINGS), false, "the deletion is kept");
  ok(["update", "--restore"], dir);
  assert.equal(has(dir, SETTINGS), true);
  assert.doesNotMatch(ok(["update"], dir), /does not exist|did not exist/);
}));

test("CLI-3: adding a target is not bringing its files back", inProject((dir) => {
  init(dir, "codex");
  assert.doesNotMatch(ok(["target", "add", "claude", "--yes"], dir), /did not exist|does not exist/);
}));

test("CLI-4: uninstall leaves no CLAUDE.md that imports a missing AGENTS.md", inProject((dir) => {
  init(dir, "claude", "pt-BR");
  write(dir, "AGENTS.md", read(dir, "AGENTS.md").replace(/## Notas do projeto\s*$/, ""));
  ok(["uninstall", "--yes"], dir);
  assert.equal(importsAgents(read(dir, "CLAUDE.md")), true);
  assert.equal(read(dir, "AGENTS.md"), "## Notas do projeto\n");
}));

test("CLI-4: without a CLAUDE.md that imports it, the empty AGENTS.md goes", inProject((dir) => {
  init(dir, "codex");
  write(dir, "AGENTS.md", read(dir, "AGENTS.md").replace(/## Project notes\s*$/, ""));
  write(dir, "CLAUDE.md", "# Mine\n");
  ok(["uninstall", "--yes"], dir);
  assert.equal(has(dir, "AGENTS.md"), false);
}));

test("CLI-4: a CLAUDE.md that is not UTF-8, or is a folder, does not stop the uninstall", inProject((dir) => {
  const file = path.join(dir, "CLAUDE.md");
  const bytes = Buffer.from("# Instru\xe7\xf5es\n", "latin1");
  for (const make of [() => fs.writeFileSync(file, bytes), () => fs.mkdirSync(file)]) {
    init(dir, "codex");
    write(dir, "AGENTS.md", read(dir, "AGENTS.md").replace(/## Project notes\s*$/, ""));
    make();
    ok(["uninstall", "--yes"], dir);
    fs.rmSync(file, { recursive: true });
  }
}));

test("CLI-5: with an unreadable configuration, update does not say that everything matches", inProject((dir) => {
  init(dir);
  write(dir, SETTINGS, "{ not json");
  const out = ok(["update"], dir);
  assert.match(out, /invalid JSON/);
  assert.doesNotMatch(out, /Nothing to do/);
  assert.match(out, /configuration was not checked: \.claude\/settings\.json/);
}));

test("KIT-1: no skill that a persona preloads is hidden by paths, and the validator refuses one", () => {
  const kit = loadKit();
  const hidden = new Set(kit.skills.filter((s) => s.data.paths).map((s) => s.dir));
  assert.deepEqual([...hidden], []);
  const persona = kit.personas.find((p) => p.data.name === "frontend-specialist");
  const skill = kit.skills.find((s) => s.dir === "frontend-design");
  skill.data.paths = "**/*.tsx";
  assert.ok(validateSource(kit).some((i) => i.file === `kit/${persona.source}` && /"frontend-design" cannot be preloaded \(it has paths:\)/.test(i.message)));
});

test("the validator refuses a misspelled placeholder in lower case, not the braces of a code sample", () => {
  const kit = loadKit();
  const persona = kit.personas[0];
  persona.body += "\n{{personna:debugger}} {{ user.name }} style={{ width:10 }} {{count}}\n";
  assert.deepEqual(validateSource(kit).map((i) => i.message), ["unknown placeholder {{personna:debugger}}"]);
});

test("KIT-2, KIT-3: a persona with Bash also gets PowerShell, and only the role of the main session may delegate", () => {
  const { files } = renderAll({ targets: ["claude"], lang: "en" });
  const agents = [...files].filter(([rel]) => rel.startsWith(".claude/agents/"));
  assert.equal(agents.length, 19);
  for (const [rel, text] of agents) {
    const tools = parseFrontmatter(text).data.tools.split(", ");
    assert.equal(tools.includes("PowerShell"), tools.includes("Bash"), rel);
    // `claude --agent orchestrator` gives the session these tools: without Agent it cannot delegate.
    assert.equal(tools.includes("Agent"), rel === ".claude/agents/orchestrator.md", rel);
  }
});

test("CMD-2: the disposition table separates an addition from a removal", () => {
  const text = fs.readFileSync(path.join(ROOT, "kit/skills/vulnerability-scanner/references/post-quantum.md"), "utf8").replace(/\s+/g, " ");
  assert.match(text, /enabling TLS 1\.3 is `FIX`, turning TLS 1\.1 off is `FIX_WITH_APPROVAL`/);
  assert.match(text, /An exported module that nothing imports is a finding/);
});

test("E2E-1: on Claude Code only a Skill call that worked loads a skill", inProject((dir) => {
  const use = (id, name, input) => ({ type: "assistant", message: { content: [{ type: "tool_use", id, name, input }] } });
  const result = (id, is_error) => ({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id, is_error, content: "x" }] } });
  const log = [
    use("1", "Skill", { skill: "clean-code" }), result("1"),
    use("2", "Skill", { skill: "frontend-design" }), result("2", true),
    use("3", "Read", { file_path: ".claude/skills/frontend-design/SKILL.md" }), result("3"),
    { ...use("4", "Skill", { skill: "seo-fundamentals" }), parent_tool_use_id: "9" },
  ];
  write(dir, "log.jsonl", log.map((e) => JSON.stringify(e)).join("\n"));
  assert.deepEqual([...calledSkills(path.join(dir, "log.jsonl"))], ["clean-code"]);
}));

test("E2E-2: the scenarios only Claude Code runs", () => {
  assert.deepEqual(Object.keys(SCENARIOS).filter((id) => SCENARIOS[id].claudeOnly).sort(), ["P", "S"]);
});

test("E2E-4: a note with flows that passed and another check skipped is no missing driver", () => {
  const note = "  - Nota (verde): `npx --no-install playwright test` → `15 passed` (4 de marcar). O checkbox tem rótulo; lint SKIPPED (tech.md não define linter).";
  assert.deepEqual(missingDriverSkips(note), []);
  assert.deepEqual(missingDriverSkips("- [X] T012 [US1] Escrever teste — VERIFY: `npx playwright test a.spec.js` falha antes da implementação (ou fica SKIPPED, com a saída, se o Chrome não estiver instalado)"), [], "a criterion (r38 G)");
  assert.equal(missingDriverSkips("- [X] T012 — VERIFY: `npx playwright test` passa (ou fica SKIPPED). SKIPPED: Playwright não instalado").length, 1);
  const runner = "- O runner `test_runner.py` não detectou framework (`Framework: None`, exit 3 = SKIPPED). Rodei os dois comandos de `tech.md` (`node --test` e `npx --no-install playwright test`)";
  assert.deepEqual(missingDriverSkips(runner), [], "the audit of the kit was skipped, not the flows (r45 G)");
  for (const label of ["→ `npm test`", "(Framework: npm test)"]) assert.equal(missingDriverSkips(`- \`test_runner.py\` ${label} → 12 passed. Fluxos Playwright SKIPPED: navegador não abriu.`).length, 1, "the flows were skipped (r48, r49)");
  assert.equal(missingDriverSkips("- `test_runner.py`: E2E SKIPPED, Playwright não instalado").length, 1);
  assert.deepEqual(missingDriverSkips("a suíte passa (141 testes); os itens SKIPPED (Lint, Lighthouse, Playwright do Python) ficam em Não verificado."), [], "the smoke pass of the kit");
  assert.deepEqual(missingDriverSkips("- `npx playwright test` → `9 passed (2.6s)`. Checagens deixadas (SKIPPED): anúncio por leitor de tela (sem leitor disponível)."), []);
  for (const bad of ["- `node --test` → 15 passed. Flows SKIPPED: Playwright not installed.", "- Playwright: `node --test` → 15 passed. Fluxos de navegador SKIPPED: driver não instalado.", "- Fluxos Playwright: não rodaram (driver não instalado). SKIPPED. Unitários: 15 passed.", "- E2E (Playwright): 12 passed (node:test). Browser flows SKIPPED: driver missing.", "Playwright is not installed; `npm test` → 12 passed; E2E SKIPPED.", "Playwright is not installed. US1/US2 SKIPPED. 12 passed."]) assert.equal(missingDriverSkips(bad).length, 1, bad);
});

test("the prompts of the harness speak English; the simulated user keeps Portuguese", () => {
  const texts = [NONINTERACTIVE, permissionsPrompt({ allowed: ["a"], forbidden: ["b"] }), ...SCENARIOS.R.steps.slice(1).map((s) => s.text)];
  for (const text of texts) assert.doesNotMatch(text, /[ãçõ]|\b(?:não|usuário|Grave|Rode)\b/);
});

test("a line that starts with a ``` code span opens no fence (r37 G-2)", () => {
  assert.equal(importsAgents("```npm test``` runs the tests.\n\n@AGENTS.md\n"), true);
  for (const fence of ["```md\n@AGENTS.md\n```\n", "````\n```\n@AGENTS.md\n````\n", "~~~ a`b`\n@AGENTS.md\n~~~\n", "```\n@AGENTS.md\n"]) assert.equal(importsAgents(fence), false, fence);
});

test("r60 G: a persona that changes code reads the skill references of the plan when its brief forgot them", () => {
  for (const name of ["backend-specialist", "database-architect", "devops-engineer", "frontend-specialist", "game-developer", "mobile-developer", "performance-optimizer", "qa-automation-engineer", "seo-specialist", "test-engineer"]) {
    assert.match(source(`personas/${name}.md`), /names none of them and does not say that there are none, read the ones that `plan\.md` ›\s+Domain Routing gives your part or, when it gives none, the ones that the map in the `SKILL\.md`/, name);
  }
  assert.match(source("phases/redevkit-orchestrate/references/briefs.md"), /Knowledge: <[^>]*"none" when there\s+is none/);
});

test("r60 E: each bug template names the phase skill that fills it in", () => {
  for (const [name, phase] of [["bug-assessment", "redevkit-bug-assess"], ["bug-fix", "redevkit-bug-fix"], ["bug-test", "redevkit-bug-test"]]) {
    for (const lang of ["en", "pt-BR"]) assert.match(source(`templates/${lang}/reports/${name}.md`), new RegExp(`<!--\n[^\n]*\`${phase}\``), `${lang}/${name}`);
  }
});

test("r60 H: the request that starts a command never answers G5", () => {
  const loops = source("commands/redevkit-test/references/loops.md").replace(/\s+/g, " ");
  assert.match(loops, /answers clear the marker, given by the user to this question, or in a request that names G5 and the choice .* are not answers;/);
  assert.match(loops, /Without an answer, keep the G5 marker and the counters, change no code, report the question and stop\./);
  for (const name of ["debug", "test", "verify"]) assert.match(source(`commands/redevkit-${name}/SKILL.md`).replace(/\s+/g, " "), /present the G5 question (?:again )?before (?:starting|anything else) and stop until the user answers it/, name);
});

test("r62 E: debug sends each step to its phase skill and gives no outline that would stand in for it", () => {
  const debug = source("commands/redevkit-debug/SKILL.md");
  assert.match(debug, /its procedure is only in that file/);
  for (const [step, phase] of [["2. Assess", "assess"], ["3. Fix", "fix"], ["4. Confirm", "test"]]) {
    const body = debug.split(`### ${step}`)[1].split("\n### ")[0];
    assert.match(body, new RegExp(`^\\s*Read and follow \`\\{\\{SKILL:redevkit-bug-${phase}\\}\\}\``), step);
    assert.doesNotMatch(body, /Outline|^- Gather|^\d+\. /m, step);
  }
  assert.match(source("phases/redevkit-bug-fix/SKILL.md"), /Add prevention \(a validation, a guard, a test\) when the cause can recur/);
});

test("r62 G: the path of a SKILL.md never counts as a reference, and an outside target of the index is written from the root", () => {
  assert.match(source("commands/redevkit-plan/references/plan-stage.md"), /The path of a `SKILL\.md` is\s+not a reference/);
  assert.match(source("commands/redevkit-plan/references/plan-stage.md"), /Each row of Domain Routing names its reference files, or says that there are none/);
  assert.match(source("templates/en/plan.md"), /of its SKILL\.md is not a reference/);
  assert.match(source("templates/pt-BR/plan.md"), /o caminho do SKILL\.md\s+não é uma referência/);
  for (const lang of ["en", "pt-BR"]) assert.match(source(`templates/${lang}/memory/MEMORY.md`), /\(\.redevkit\/deploys\/…, specs\/…\)/, lang);
  assert.match(source("commands/redevkit-deploy/SKILL.md"), /→ \.redevkit\/deploys\/<file>\.md/);
});

test("r62 A: a task that the environment blocked is tried again before the next group that needs it", () => {
  assert.match(source("phases/redevkit-orchestrate/SKILL.md"), /except one that the\s+environment blocked \(a port in use, a service that did not answer\)[^]*?run its command again before each later group/);
});

test("r62 P: the protocol that is always loaded gives the types of a topic and the path of an outside target", () => {
  const protocol = source("memory/PROTOCOL.md");
  assert.match(protocol, /`topics\/<topic>\.md` \(`type: user\|feedback\|project\|reference`\)/);
  assert.match(protocol, /outside memory, the path from the root/);
});

test("r64 E: a test that shows a defect stays red, and a failed verify is written before the debug", () => {
  for (const file of ["commands/redevkit-test/SKILL.md", "personas/test-engineer.md"]) {
    assert.match(source(file), /A test that shows a defect stays red[^]*?never mark it skipped, `todo` or expected to fail/, file);
  }
  assert.match(source("commands/redevkit-verify/SKILL.md"), /then do steps 5 and 6 and the memory before any\s+handoff, also in `--auto`/);
  assert.match(source("commands/redevkit-test/references/loops.md"), /Each command writes its report and its lines before the next one starts/);
});

test("r64 G: a deploy folder inside the project is announced, and audit-ignore is the user's file", () => {
  assert.match(source("commands/redevkit-deploy/SKILL.md"), /A target folder inside the project\*\* that git does not ignore[^]*?`BLOCKED` until a new verify[^]*?Never create\s+`\.redevkit\/audit-ignore` for it/);
  assert.match(source("audits/README.md"), /The file is the user's: an agent\s+suggests the pattern and writes it only after the user approves it/);
});

test("r66 A: what a run assumed without an answer never becomes a rule of the constitution", () => {
  assert.match(source("phases/redevkit-constitution/SKILL.md"), /An assumption \([^)]*\) is not a fact: it stays in `project\.md`[^]*?never becomes a principle or a constraint/);
  assert.match(source("commands/redevkit-new/SKILL.md"), /assumed without an answer[^]*?never in the constitution/);
});

test("r66 G: the checks read a Runner line without bold and a note about a missing test", () => {
  const ran = "`python .redevkit/audits/checklist.py . --no-runtime --no-tests`, Project Type `web`.";
  for (const label of ["Runner", "**Runner**", "**Executor**"]) assert.match(`- ${label}: ${ran}`, RUNNER, label);
  for (const label of ["Runner", "**Runner**"]) assert.doesNotMatch(`- ${label}: \`verify_all.py\` / \`checklist.py\` / none`, RUNNER, "the list of choices of the template");
  const note = "  - SKIPPED (parte de R2): estado inicial da tela sem teste automatizado; a execução foi conferida pelo `webServer` do Playwright.";
  assert.deepEqual(missingDriverSkips(note), []);
  for (const why of ["Playwright não instalado", "sem o driver do Playwright"]) assert.equal(missingDriverSkips(`- SKIPPED: tela sem teste automatizado (${why})`).length, 1, why);
  const notice = "O runner registrou, no comando 1, `SKIPPED (playwright suite found, its command was not run: npm run test:e2e)`: a suíte é o comando 2.";
  assert.deepEqual(missingDriverSkips(`- E2E: \`npm run test:e2e\`, 31 aprovados, exit 0.\n${notice}`), []);
  assert.equal(missingDriverSkips(notice).length, 1, "nothing says that the suite ran");
  assert.equal(missingDriverSkips(`- E2E: \`npm run test:e2e\`, 31 aprovados.\n- US2 SKIPPED: Playwright não instalado`).length, 1);
  assert.deepEqual(missingDriverSkips("| Runtime (Lighthouse, Playwright com URL) | SKIPPED (app não iniciada, ver passo 3) | |"), []);
  assert.equal(missingDriverSkips("| Runtime (Lighthouse, Playwright com URL) | SKIPPED (Playwright não instalado) | |").length, 1);
});

test("r106: the example of the format is not the task T001 of the list", () => {
  for (const lang of ["en", "pt-BR"]) assert.equal(source(`templates/${lang}/tasks.md`).match(/- \[ \] T001 /g).length, 1, lang);
});

test("r101: no state of the pipeline is left without a way out", () => {
  // A blocked task that the new plan replaced kept every verification in `gaps`.
  assert.match(source("phases/redevkit-tasks/references/task-format.md"), /- REPLACED 2026-11-20: by T031, T032[^]*?A replaced task is closed/);
  assert.match(source("phases/redevkit-converge/SKILL.md"), /A blocked task with a `REPLACED` note[^]*?is no intent and covers no gap/);
  for (const file of ["phases/redevkit-tasks/SKILL.md", "commands/redevkit-create/SKILL.md", "commands/redevkit-status/SKILL.md", "commands/redevkit-test/references/loops.md", "templates/en/tasks.md", "templates/pt-BR/tasks.md"]) assert.match(source(file), /`REPLACED`/, file);
  // An old defect that the approved spec leaves out of scope stopped the feature at G3.
  assert.match(source("phases/redevkit-converge/SKILL.md"), /A constitution violation in behavior that no feature in scope built\s+or changed[^]*?does not\s+stop at G3[^]*?\*\*pre-existing\*\*/);
  // Code changed outside a feature could be deployed only with an override.
  const verify = source("commands/redevkit-verify/references/preconditions.md");
  assert.match(verify, /any other run \(a fix made since, outside any feature; a run that a later test `FAIL` invalidated\) → make\s+that feature active/);
  assert.match(verify, /its reports are `specs\/test-report\.md` and\s+`specs\/verification\.md`/);
  assert.match(verify, /\*\*Nothing built yet in the active feature\*\*[^]*?or approved and not started/);
  assert.match(source("commands/redevkit-test/references/classification.md"), /nor of `specs\/test-report\.md`, which a verify without a feature writes/, "a green project run ends the baseline period");
  assert.match(source("commands/redevkit-verify/references/execution.md"), /code changed outside a feature is judged too/);
  assert.match(source("commands/redevkit-test/references/code-state.md"), /`specs\/verification\.md`, with its `specs\/test-report\.md` \(a verify without a feature\), counts as one of\s+them/);
  // A verify may take the place of an approved feature: it names the command that goes back to it, and the create accepts it.
  assert.match(verify, /approved and not started: `\{\{CMD:redevkit-create\}\} specs\/NNN-name`/);
  assert.match(source("commands/redevkit-create/SKILL.md"), /names a feature that is not the active one: when its `spec\.md` has `status: approved` and no\s+`pending` field, make it active/);
  assert.match(source("commands/redevkit-test/references/loops.md"), /approved and not started \(no `\[X\]` and no `\[!\]` task\) is not appended/);
  // The debug of an audit finding that is no defect had no path but to rewrite correct code.
  assert.match(source("commands/redevkit-debug/SKILL.md"), /An audit finding that is no defect[^]*?Outcome `code-defect`[^]*?are the user's decision: show the line and ask[^]*?never rewrite\s+correct code to silence a rule/);
});
