// Regression guards for the persona and template findings of the 1.5.3 audit (PTE-02..PTE-20).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const LANGS = ["en", "pt-BR"];
const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
// Collapse line wraps so that a rule reads as one sentence wherever the file breaks it.
const read = (rel) => raw(rel).replace(/\s+/g, " ");
const personas = () => fs.readdirSync(path.join(KIT_ROOT, "personas")).filter((f) => f.endsWith(".md"));
const template = (lang, rel) => raw(`templates/${lang}/${rel}`);
const headings = (text) => [...text.matchAll(/^## (.+)$/gm)].map((m) => m[1]);
/** Sample tasks of a tasks.md template, each with its phase, [P] mark, paths and VERIFY. */
const sampleTasks = (lang) => {
  const tasks = [];
  let phase = "";
  for (const line of template(lang, "tasks.md").split("\n")) {
    if (line.startsWith("## ")) phase = line;
    if (!line.startsWith("- [ ] T")) continue;
    const parts = line.split(" — ");
    tasks.push({ line, phase, parallel: line.includes(" [P] "), paths: parts[1].split(", "), verify: line.split("VERIFY: ")[1] });
  }
  assert.ok(tasks.length >= 14, lang);
  return tasks;
};

test("PTE-02: a persona that stops at a violation (G3) knows the one the user accepted in the plan", () => {
  const stopping = personas().filter((f) => /stop and report the conflict \(gate G3\)/.test(read(`personas/${f}`)));
  assert.equal(stopping.length, 15, stopping.join(", "));
  for (const f of stopping) {
    const after = read(`personas/${f}`).split("stop and report the conflict (gate G3).")[1].slice(0, 330);
    assert.match(after, /^ Not a conflict: what a violation the user accepted covers/, f);
    assert.match(after, /dated row in `plan\.md` › Complexity Tracking/, f);
    assert.match(after, /Trusted decisions/, f);
  }
  const orchestrator = read("personas/orchestrator.md");
  assert.match(orchestrator, /A constitution violation the user has not accepted in the plan stops the run \(gate G3\)/);
  assert.match(orchestrator, /constitution conflicts \(G3, beyond what the user accepted in the plan\) always stop/);
  assert.match(raw("phases/redevkit-orchestrate/references/briefs.md"), /^Trusted decisions:/m);
});

test("PTE-03: the tasks template implements one story phase at a time, as the create and implement steps do", () => {
  assert.match(read("commands/redevkit-create/SKILL.md"), /A phase starts when every task of the previous one is/);
  assert.match(template("en", "tasks.md"), /^- \*\*User stories\*\*: .*one story phase at a time, in priority order/m);
  assert.match(template("pt-BR", "tasks.md"), /^- \*\*Histórias de usuário\*\*: .*uma fase de história por vez, em ordem de prioridade/m);
  // Since 2.0.0 only tests may go ahead (S2, owner's decision); since 2.2.0, those of the next two stories.
  assert.match(read("commands/redevkit-create/SKILL.md"), /Only the tests of the next one or two user stories may be written before that, .*?; stories are implemented one at a time\./);
  assert.match(template("en", "tasks.md"), /^- Story phases do not run in parallel, with one exception: the tests of the next story,/m);
  assert.match(template("pt-BR", "tasks.md"), /^- Fases de história não rodam em paralelo, com uma exceção: os testes da próxima história,/m);
  assert.doesNotMatch(template("en", "tasks.md"), /stories can run in parallel|in parallel or in priority|US2 \(P2\)\*\*: starts after Foundational/);
  assert.doesNotMatch(template("pt-BR", "tasks.md"), /histórias diferentes podem|em paralelo ou em ordem|US2 \(P2\)\*\*: começa depois da Fundação/);
});

test("PTE-04: no result cell of a report template offers PASS / FAIL without SKIPPED", () => {
  for (const lang of LANGS) {
    const dir = path.join(KIT_ROOT, "templates", lang, "reports");
    for (const f of fs.readdirSync(dir)) {
      const cells = template(lang, `reports/${f}`).split("\n").filter((l) => /\| PASS \/ FAIL /.test(l));
      if (f === "bug-test.md") assert.equal(cells.length, 4, lang);
      for (const l of cells) assert.match(l, /\| PASS \/ FAIL \/ SKIPPED \(\[[A-Z]+\]\)( \/ MISSING)? \|/, `${lang}/${f}`);
    }
  }
});

test("PTE-05, PTE-06: a sample task is parallel only with disjoint files, and declares the files its VERIFY needs", () => {
  for (const lang of LANGS) {
    const tasks = sampleTasks(lang);
    for (const t of tasks.filter((x) => x.parallel)) {
      for (const other of tasks.filter((x) => x !== t && x.phase === t.phase)) {
        assert.ok(!t.paths.some((p) => other.paths.includes(p)), `${lang}: "${t.line}" shares a file with "${other.line}"`);
      }
    }
    const lint = tasks.find((t) => t.paths.includes("eslint.config.js"));
    assert.equal(lint.parallel, false, `${lang}: linting needs the project that T002 creates`);
    assert.ok(lint.paths.includes("package.json"), lang);
    const readme = tasks.filter((t) => t.verify.includes("README"));
    assert.ok(readme.length > 0, lang);
    for (const t of readme) assert.ok(t.paths.includes("README.md"), `${lang}: "${t.line}"`);
  }
});

test("PTE-07: the tasks template says where [US1] goes as the task format does", () => {
  assert.match(read("phases/redevkit-tasks/references/task-format.md"), /Required in user story phases, absent in Setup, Foundational and Polish; optional in appended phases/);
  assert.match(read("templates/en/tasks.md"), /\*\*\[US1\]\*\*: [^-]*\(required in user story phases, optional in appended phases, absent in Setup, Foundational and Polish\)/);
  assert.match(read("templates/pt-BR/tasks.md"), /\*\*\[US1\]\*\*: [^-]*\(obrigatório nas fases de história, opcional nas fases acrescentadas depois, ausente em Setup, Fundação e Polimento\)/);
});

test("PTE-08, PTE-09: every persona that names an audit script says when it runs, with no unconditional run", () => {
  for (const p of ["performance-optimizer", "database-architect"]) {
    assert.match(read(`personas/${p}.md`), /verify command's audit step; here, only .{0,40}your task's VERIFY names.{0,20}\(see `\{\{SKILL:/, p);
  }
  const auditor = read("personas/security-auditor.md");
  assert.doesNotMatch(auditor, /\*\*Verify:\*\* run the scanners/);
  assert.match(auditor, /\*\*Verify:\*\* [^*]*run the scanners only in the cases listed under Validation/);
  assert.match(raw("personas/security-auditor.md"), /^## Validation$/m);
});

test("PTE-10: no persona command lets npx download a missing package", () => {
  let seen = 0;
  for (const f of personas()) {
    for (const [command] of raw(`personas/${f}`).matchAll(/\bnpx [^`\n]+/g)) {
      seen += 1;
      assert.match(command, /^npx --no-install /, `${f}: ${command}`);
    }
  }
  assert.ok(seen >= 5, `${seen} npx commands`);
});

test("PTE-11: the pt-BR changelog names the unreleased section as Keep a Changelog does", () => {
  assert.match(template("pt-BR", "memory/changelog.md"), /^## \[Não publicado\]$/m);
  assert.match(template("pt-BR", "memory/MEMORY.md"), /\[X\.Y\.Z ou Não publicado\]/);
  assert.match(template("en", "memory/changelog.md"), /^## \[Unreleased\]$/m);
});

test("PTE-12: the version field of DESIGN.md is the format version, in the template and in the skill", () => {
  const version = (text) => /^version: (\S+)/m.exec(text)[1];
  const skill = version(raw("skills/design-spec/SKILL.md"));
  for (const lang of LANGS) assert.equal(version(template(lang, "design.md")), skill, lang);
});

test("PTE-13: the memory keeps no copy of the current branch, which git answers", () => {
  for (const lang of LANGS) {
    assert.doesNotMatch(template(lang, "memory/active.md"), /^- Branch:/m, lang);
    assert.match(template(lang, "spec.md"), /^\*\*Branch\*\*: `/m, lang);
  }
  assert.match(raw("commands/redevkit-status/SKILL.md"), /^\| Branch \| `git branch --show-current` \|$/m);
  assert.match(template("en", "spec.md"), /^\*\*Branch\*\*: .*only the branch offer writes this line, after it creates the branch/m);
  assert.match(template("pt-BR", "spec.md"), /^\*\*Branch\*\*: .*só a oferta de branch escreve esta linha, depois de criar a branch/m);
});

test("PTE-14: the sample checklist items follow the dimension and reference rule they illustrate", () => {
  const dimension = /\[(Completeness|Clarity|Consistency|Coverage)\b/;
  const reference = /(Spec §\w+-\d+|\bGap|Ambiguity|Conflict|Assumption)[^\]]*\]$/;
  for (const lang of LANGS) {
    const items = template(lang, "checklist.md").split("\n").filter((l) => l.startsWith("- [ ] CHK"));
    assert.ok(items.length >= 6, lang);
    for (const l of items) assert.match(l, dimension, lang);
    assert.ok(items.filter((l) => reference.test(l)).length / items.length >= 0.8, lang);
  }
  assert.match(read("templates/en/checklist.md"), /carries its dimension, and at least 80% also carry a reference/);
  assert.match(read("templates/pt-BR/checklist.md"), /traz a dimensão, e ao menos 80% trazem também uma referência/);
});

test("PTE-15: a bug closed by the user has its own format in active.md", () => {
  assert.match(template("en", "memory/active.md"), /^- Bug \[slug\]: \[open \| closed \(verify YYYY-MM-DD\) \| closed \(user YYYY-MM-DD\)/m);
  assert.match(template("pt-BR", "memory/active.md"), /^- Bug \[slug\]: \[open \| closed \(verify AAAA-MM-DD\) \| closed \(user AAAA-MM-DD\)/m);
});

test("PTE-16: the mobile persona covers the native apps its decision tree and the coordinator send to it", () => {
  assert.match(read("skills/mobile-design/references/decision-trees.md"), /iOS only → SwiftUI/);
  const text = raw("personas/mobile-developer.md");
  assert.match(text, /^description: .*\bnative\b.*$/m);
  assert.match(text.split("## Operating rules")[0], /native \(SwiftUI, Kotlin/);
  assert.match(text, /^\| Native \([^|]*\| `[^`|]*gradlew assembleDebug` \| `xcodebuild [^`|]+` \|$/m);
  assert.match(text.split("## When to use")[1], /native/);
});

test("PTE-17: the product owner records exclusions in a section the spec template has", () => {
  const owner = read("personas/product-owner.md");
  assert.doesNotMatch(owner, /Record under out of scope/);
  assert.match(owner, /\| Won't \|[^|]*\| Record as an exclusion under the spec's Assumptions \|/);
  assert.match(owner, /\*\*Out of scope:\*\* explicit exclusions, written under Assumptions in the spec/);
  assert.ok(headings(template("en", "spec.md")).includes("Assumptions"));
});

test("PTE-18: the verdict comment of the verify report counts an application that does not start as failed", () => {
  assert.match(read("commands/redevkit-verify/references/execution.md"), /\*\*failed\*\* — [^;]*application that does not start/);
  assert.match(read("templates/en/reports/verification.md"), /failed: [^>]*An application that does not start is failed too\./);
  assert.match(read("templates/pt-BR/reports/verification.md"), /failed: [^>]*A aplicação que não sobe também dá failed\./);
});

test("PTE-19: the test report states the reuse rule of the verify: same code, and never a FAIL", () => {
  const verify = read("commands/redevkit-verify/SKILL.md");
  assert.match(verify, /A `FAIL` is never reused, whatever its class/);
  assert.match(verify, /`PASS` followed in `test-report\.md` by a `FAIL` run is never reused/);
  const en = read("templates/en/reports/test-report.md");
  assert.match(en, /reuses, only on the same code state, a global run that is PASS/);
  assert.match(en, /It never reuses a FAIL, whatever its class, nor a PASS followed by a FAIL run/);
  const pt = read("templates/pt-BR/reports/test-report.md");
  assert.match(pt, /reaproveita, só com o mesmo estado do código, uma execução global PASS/);
  assert.match(pt, /Nunca reaproveita um FAIL, qualquer que seja a classe, nem um PASS seguido de uma execução FAIL/);
});

test("PTE-20: the order that resolves conflicts between personas has one definition", () => {
  assert.match(raw("phases/redevkit-orchestrate/references/patterns.md"), /^## Conflict resolution$/m);
  const conflict = raw("personas/orchestrator.md").split("## Conflict resolution")[1].split("\n## ")[0];
  assert.match(conflict, /`\{\{SKILLDIR:redevkit-orchestrate\}\}\/references\/patterns\.md` › Conflict\s+resolution/);
  assert.doesNotMatch(conflict, /^\d\. /m);
});

test("FAS-05: the bug-test template never lets a fix that was not applied end verified", () => {
  assert.match(read("phases/redevkit-bug-test/SKILL.md"), /A `fix\.md` with the status `partial` or `not-applied` never ends `verified`/);
  const en = read("templates/en/reports/bug-test.md");
  assert.match(en, /verified: `fix\.md` has the status applied, the original reproduction was exercised and no longer fails/);
  assert.match(en, /A `fix\.md` with the status partial or not-applied never ends verified: failed when .*, otherwise partial\. -->/);
  const pt = read("templates/pt-BR/reports/bug-test.md");
  assert.match(pt, /verified: o `fix\.md` tem o status applied, a reprodução original foi exercitada e não falha mais/);
  assert.match(pt, /Um `fix\.md` com status partial ou not-applied nunca termina verified: failed quando .*; senão, partial\. -->/);
});

test("FAS-13: the debugger runs git bisect only with consent and a clean tree, and never in --auto", () => {
  const tools = read("personas/debugger.md").split("## Tools by layer")[1].split("## Report")[0];
  assert.match(tools, /`git bisect` changes the checkout: only with the user's consent and a clean working tree, ended with `git bisect reset`; never in `--auto`/);
});

test("SKW-08, SKW-17: the DESIGN.md templates use dimensions with a unit and the motion tokens of the format", () => {
  for (const lang of LANGS) {
    const md = template(lang, "design.md");
    const yaml = md.split("\n---\n")[0];
    const groups = (name) => yaml.split(`\n${name}:\n`)[1].split(/\n(?! )/)[0].split("\n");
    // The linter of the format refuses a dimension without a unit, zero included.
    const dimensions = [...yaml.matchAll(/(?:fontSize|letterSpacing): "\[([^\]]+)\]"/g)].map((m) => m[1]);
    for (const name of ["rounded", "spacing"]) dimensions.push(...groups(name).map((l) => /"\[([^\]]+)\]"/.exec(l)[1]));
    assert.ok(dimensions.length >= 20, `${lang}: ${dimensions.length} dimensions`);
    for (const d of dimensions) assert.match(d, /^-?\d*\.?\d+(px|em|rem)$/, `${lang}: ${d}`);
    assert.doesNotMatch(md, /\| \[0\] \|/, lang);
    // Each motion token has the same values in the front matter and in its table.
    assert.ok(yaml.includes("\nmotion:\n"), `${lang}: no motion group`);
    const motion = groups("motion").map((l) => /^ {2}([\w-]+): \{ duration: "\[(\d+ms)\]", timingFunction: "\[(.+)\]" \}$/.exec(l));
    assert.equal(motion.length, 3, lang);
    for (const [, name, duration, easing] of motion) assert.ok(md.includes(`| \`motion.${name}\` | [${duration}] | [${easing}] |`), `${lang}: motion.${name}`);
  }
  assert.match(template("en", "design.md"), /^## Elevation & Depth$/m);
  const persona = read("personas/frontend-specialist.md");
  assert.match(persona, /radius and motion from the YAML front matter/);
  assert.doesNotMatch(persona, /motion values from its Elevation and Motion sections/);
});

test("CMD-01, CMD-11: the test report states the verdict and baseline rules of the test command", () => {
  const command = read("commands/redevkit-test/SKILL.md");
  assert.match(command, /or tests that check only content waiting for approval \(step 1\), every suite of the scope ran \(step 3\), and every approved acceptance scenario/);
  assert.match(command, /the latest such run lists it under \*\*Baseline failures\*\*/);
  const en = read("templates/en/reports/test-report.md");
  assert.match(en, /PASS only when .*Outside the spec \(scope spec \(full suite\)\), or tests that check only content waiting for approval; every suite of the scope ran; and every approved acceptance scenario that can be automated maps to a passing test/);
  assert.match(en, /\*\*Not verified\*\*[^*]*SKIPPED \(waiting for approval\) with the command that approves it, and any red test that checks only that content, with the pending text it checks/);
  assert.match(en, /\*\*Baseline failures\*\*[^*]*no baseline failure and no failure waiting for approval[^*]*only tests that the latest such run listed here/);
  assert.match(en, /nor a run whose content waiting for approval was approved since/);
  const pt = read("templates/pt-BR/reports/test-report.md");
  assert.match(pt, /PASS somente quando .*Fora da spec \(escopo spec \(full suite\)\), ou testes que só conferem conteúdo à espera de aprovação; todas as suítes do escopo rodaram; e todo cenário de aceite aprovado que pode ser automatizado tem um teste que passa/);
  assert.match(pt, /\*\*Não verificado\*\*[^*]*SKIPPED \(waiting for approval\) com o comando que aprova, e todo teste vermelho que só confere esse conteúdo, com o texto pendente que ele confere/);
  assert.match(pt, /\*\*Falhas de baseline\*\*[^*]*sem falha de baseline nem falha à espera de aprovação[^*]*só testes que a mais recente dessas execuções listou aqui/);
  assert.match(pt, /nem uma execução cujo conteúdo à espera de aprovação foi aprovado depois/);
});

test("CMD-17: every closed form of a bug line that a command writes is in the active.md templates", () => {
  const written = new Set();
  for (const command of ["debug", "verify"]) {
    for (const [, form] of read(`commands/redevkit-${command}/SKILL.md`).matchAll(/`- Bug <slug>: (closed \([^`]+\))`/g)) written.add(form);
  }
  assert.equal(written.size, 3, [...written].join(", "));
  for (const lang of LANGS) {
    const line = template(lang, "memory/active.md").split("\n").find((l) => l.startsWith("- Bug [slug]:")).replaceAll("AAAA-MM-DD", "YYYY-MM-DD");
    for (const form of written) assert.ok(line.includes(form), `${lang}: ${form}`);
  }
});

test("CMD-21: the post-quantum report shows --only once per path, as the command does", () => {
  assert.match(raw("commands/redevkit-post-quantum/SKILL.md"), /\[--only <path>\]\.\.\. --output/);
  assert.match(template("en", "reports/pqc-audit.md"), /\[--only PATH\]\.\.\. --output/);
  assert.match(template("pt-BR", "reports/pqc-audit.md"), /\[--only CAMINHO\]\.\.\. --output/);
});
