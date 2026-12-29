// Regression guards for the persona and template findings of the 1.5.2 audit (TPL-02..TPL-12, PER-01..PER-06).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
// Collapse line wraps so that a rule reads as one sentence wherever the file breaks it.
const flat = (text) => text.replace(/\s+/g, " ");
const read = (rel) => flat(raw(rel));
const section = (rel, start, end) => {
  const text = raw(rel);
  const i = text.indexOf(start);
  assert.ok(i >= 0, `${rel}: "${start}" not found`);
  const j = end ? text.indexOf(end, i + start.length) : text.length;
  assert.ok(j > i, `${rel}: "${end}" not found after "${start}"`);
  return flat(text.slice(i, j));
};
const both = (rel, en, pt) => {
  assert.match(raw(`templates/en/${rel}`), en);
  assert.match(raw(`templates/pt-BR/${rel}`), pt);
};
const neither = (rel, en, pt) => {
  assert.doesNotMatch(raw(`templates/en/${rel}`), en);
  assert.doesNotMatch(raw(`templates/pt-BR/${rel}`), pt);
};
const templates = (lang) =>
  fs
    .readdirSync(path.join(KIT_ROOT, "templates", lang), { recursive: true })
    .map((f) => String(f).split(path.sep).join("/"))
    .filter((f) => f.endsWith(".md"))
    .sort();

test("templates: en and pt-BR have the same files, headings, tables and field lines", () => {
  // Structure of a template: heading levels, table widths, list items with a label, fences.
  const shape = (rel) =>
    raw(rel)
      .replace(/<!--[\s\S]*?-->/g, "")
      .split("\n")
      .map((l) => {
        if (/^#+ /.test(l)) return l.match(/^#+/)[0];
        if (/^\|/.test(l)) return `|${l.replace(/\\\|/g, "").split("|").length - 2}`;
        if (/^```/.test(l)) return "```";
        if (/^- \[ \] /.test(l)) return `task ${l.match(/^- \[ \] (T\w+)?/)[1] ?? ""}`;
        if (/^- \*\*/.test(l)) return "- **";
        return "";
      })
      .filter(Boolean);
  assert.deepEqual(templates("en"), templates("pt-BR"));
  for (const rel of templates("en")) assert.deepEqual(shape(`templates/pt-BR/${rel}`), shape(`templates/en/${rel}`), rel);
});

test("TPL-02: the option the user chose is recorded and a go depends on it, recommended or not", () => {
  both("assess/shape.md", /^- \*\*Recommended option\*\*: .*\n- \*\*Chosen option\*\*: \[OPTION NAME \| none\]$/m, /^- \*\*Opção recomendada\*\*: .*\n- \*\*Opção escolhida\*\*: \[NOME DA OPÇÃO \| nenhuma\]$/m);
  both("assess/shape.md", /^## Out of scope for the chosen option$/m, /^## Fora do escopo da opção escolhida$/m);
  both("assess/decision.md", /^Approach: \[CHOSEN OPTION/m, /^Abordagem: \[OPÇÃO ESCOLHIDA/m);
  assert.match(read("templates/en/assess/decision.md"), /and a chosen option in shape\.md, recommended or not/);
  assert.match(read("templates/pt-BR/assess/decision.md"), /e uma opção escolhida no shape\.md, recomendada ou não/);
  assert.match(read("phases/redevkit-assess-decide/SKILL.md"), /and a chosen option in `shape\.md`, recommended or not/);
  assert.match(read("commands/redevkit-brainstorm/SKILL.md"), /and a chosen option in `shape\.md`, recommended or not/);
  assert.match(read("phases/redevkit-assess-shape/SKILL.md"), /Record the answer as the Chosen option, also when it differs from the recommended one/);
});

test("TPL-03: the deploy report has a place for the pre-flight, the duration and the G4 confirmation", () => {
  const order = (lang, heads) => {
    const at = heads.map((h) => raw(`templates/${lang}/reports/deploy.md`).indexOf(`\n## ${h}\n`));
    assert.ok(at.every((i, k) => i > 0 && (k === 0 || i > at[k - 1])), `${lang}: ${heads.join(" < ")} (${at})`);
  };
  order("en", ["Preconditions", "Pre-flight", "Deploy plan"]);
  order("pt-BR", ["Pré-condições", "Pré-voo", "Plano de deploy"]);
  both("reports/deploy.md", /^- \*\*Expected duration\*\*:/m, /^- \*\*Duração prevista\*\*:/m);
  both("reports/deploy.md", /^- \*\*Irreversible steps \(gate G4/m, /^- \*\*Etapas irreversíveis \(gate G4/m);
  assert.match(section("commands/redevkit-deploy/SKILL.md", "### 3. Write", "### 4. Confirm"), /Pre-flight table \(the results of step 2\)/);
});

test("TPL-04: no template line comes with a verdict already filled in", () => {
  for (const lang of ["en", "pt-BR"]) {
    for (const rel of templates(lang)) {
      const filled = raw(`templates/${lang}/${rel}`)
        .split("\n")
        .filter((l) => /^- \*\*[^*]+\*\*: (PASS|FAIL|SKIPPED|OK|BLOCKED|OVERRIDDEN)\s*$/.test(l) || /^\|.*\|\s*(PASS|FAIL|SKIPPED|OK|BLOCKED|OVERRIDDEN)\s*\|/.test(l));
      assert.deepEqual(filled, [], `${lang}/${rel}`);
    }
  }
  both("reports/bug-fix.md", /^- \*\*Before the fix\*\*: \[FAIL \| PASS \(.+\) \| SKIPPED/m, /^- \*\*Antes da correção\*\*: \[FAIL \| PASS \(.+\) \| SKIPPED/m);
  both("reports/bug-fix.md", /^- \*\*After the fix\*\*: \[PASS \| FAIL \| SKIPPED/m, /^- \*\*Depois da correção\*\*: \[PASS \| FAIL \| SKIPPED/m);
});

test("TPL-05: evidence strength accepts sourced evidence when research was skipped", () => {
  both(
    "assess/decision.md",
    /^\| Evidence strength \|.*when research was skipped.*intake\.md and definition\.md/m,
    /^\| Força das evidências \|.*quando a pesquisa foi pulada.*intake\.md e do definition\.md/m,
  );
});

test("TPL-06: every assess artifact written before the decision has a section for assumptions", () => {
  for (const f of ["intake", "research", "definition", "shape"]) both(`assess/${f}.md`, /^## Assumptions/m, /^## Suposições/m);
  assert.match(read("phases/redevkit-assess-research/SKILL.md"), /record them under Assumptions/);
});

test("TPL-07: the sample tasks follow the grammar and no VERIFY needs something a later task creates", () => {
  // The pattern of the tasks phase, plus the two placeholders of a template: TXXX and @[persona].
  const pattern = /Valid line pattern[^]*?```text\n(.+)\n```/.exec(raw("phases/redevkit-tasks/references/task-format.md"))[1];
  const source = pattern.replace("T\\d{3,}", "T(?:\\d{3,}|XXX)").replace("@[a-z-]+", "@(?:\\[persona\\]|[a-z-]+)");
  assert.ok(source.includes("XXX") && source.includes("persona"), `the pattern changed its shape: ${pattern}`);
  const grammar = new RegExp(source);
  for (const lang of ["en", "pt-BR"]) {
    const tasks = raw(`templates/${lang}/tasks.md`)
      .split("\n")
      .filter((l) => /^- \[ \] T/.test(l));
    assert.ok(tasks.length >= 14, lang);
    for (const l of tasks) assert.match(l, grammar);
    const verify = (id) => tasks.find((l) => l.includes(` ${id} `)).split("VERIFY: ")[1];
    assert.doesNotMatch(verify("T001"), /test|teste/i, `${lang} T001: package.json only exists after T002`);
    // A VERIFY that runs a test file names a file some task up to that one writes.
    tasks.forEach((l, i) => {
      for (const [file] of l.split("VERIFY: ")[1].matchAll(/tests\/\S+\.test\.ts/g)) {
        assert.ok(tasks.slice(0, i + 1).some((t) => t.split("VERIFY: ")[0].includes(file)), `${lang}: ${file} is written by no task up to "${l}"`);
      }
    });
    assert.doesNotMatch(verify("T010"), /unit|unitári/, `${lang} T010: no task writes unit tests for the service`);
  }
  assert.doesNotMatch(raw("phases/redevkit-tasks/references/task-format.md"), /runs with 0 tests/);
});

test("TPL-09: every value of Phase has a command that writes it, and the initial state has values", () => {
  const phases = (lang) => /^- Phase: \[(.+)\]$/m.exec(raw(`templates/${lang}/memory/active.md`))[1].split(" | ");
  assert.deepEqual(phases("en"), phases("pt-BR"));
  const memory = (cmd) => section(`commands/${cmd}/SKILL.md`, "## Memory phase 3", "\n## ");
  const writer = {
    none: section("commands/redevkit-new/SKILL.md", "### 9.", "\n## "),
    specify: read("phases/redevkit-specify/SKILL.md"),
    "plan approved": read("commands/redevkit-plan/SKILL.md"),
    implementation: memory("redevkit-create"),
    test: memory("redevkit-test"),
    debug: memory("redevkit-debug"),
    verify: memory("redevkit-verify"),
    deploy: memory("redevkit-deploy"),
  };
  assert.deepEqual(phases("en"), Object.keys(writer));
  for (const [phase, text] of Object.entries(writer)) {
    assert.ok(text.includes(phase === "none" ? "`- Phase: none`" : `phase \`${phase}\``), `no command writes the phase "${phase}"`);
  }
  assert.match(memory("redevkit-enhance"), /phase `implementation`/);
  for (const line of ["Test", "Verify", "Debug"]) assert.ok(writer.none.includes(`\`- ${line}: none\``), line);
});

test("TPL-10: the new command saves workflow preferences where the specify phase reads them", () => {
  const memory = section("commands/redevkit-new/SKILL.md", "## Memory phase 3", "## Evidence rule");
  assert.match(memory, /`active\.md` \([^)]*under Workflow preferences, those the user stated/);
  assert.match(memory, /`user\.md` \(language and communication style stated\)/);
});

test("TPL-11: Outside the spec and the baseline have the same place in the test command and the template", () => {
  const rule = section("commands/redevkit-test/references/classification.md", "## Outside the spec", "## Scenarios");
  assert.doesNotMatch(rule, /in Not verified/);
  assert.match(rule, /List it under \*\*Outside the spec\*\* \(in Results\)/);
  assert.match(section("templates/en/reports/test-report.md", "### Results", "### Acceptance"), /\*\*Outside the spec\*\*/);
  assert.match(read("commands/redevkit-test/references/classification.md"), /Listed under \*\*Baseline failures\*\* and, in the verify report, also under Not verified/);
});

test("TPL-12: DESIGN.md does not forbid the radius mix its own Shapes table defines", () => {
  neither("design.md", /mix rounded and sharp/i, /misturar cantos/i);
  both("design.md", /^- Don't deviate from the Shapes table/m, /^- Não faça: fugir da tabela de Formas/m);
});

test("PER-01: one rule says when an audit runs outside the verify, and nobody contradicts it", () => {
  const rule = section("skills/lint-and-validate/SKILL.md", "- **Audits**", "\n## ");
  assert.match(rule, /the VERIFY of the task at hand names it/);
  assert.match(rule, /never an orchestrator/);
  assert.match(rule, /judge only the files the task touches/);
  assert.match(rule, /`\{\{CMD:redevkit-debug\}\}` reproduces or confirms a bug that this audit reported/);
  assert.match(rule, /pre-flight/);
  assert.match(read("commands/redevkit-verify/references/execution.md"), /the VERIFY of such a task may re-run the one audit that reported the finding/);
  const files = fs
    .readdirSync(KIT_ROOT, { recursive: true })
    .map((f) => String(f).split(path.sep).join("/"))
    .filter((f) => /^(personas|skills|phases|commands)\/.*\.md$/.test(f));
  for (const f of files) {
    const text = read(f);
    assert.doesNotMatch(text, /audit step, not here/, f);
    assert.doesNotMatch(text, /audit step \(not during implementation\)/, f);
  }
  for (const p of ["seo-specialist", "qa-automation-engineer", "frontend-specialist", "mobile-developer"]) {
    assert.match(read(`personas/${p}.md`), /verify command's audit step; here, only .{0,40}your task's VERIFY names.{0,20}\(see `\{\{SKILL:lint-and-validate\}\}`\)/, p);
  }
  for (const p of ["penetration-tester", "security-auditor"]) assert.match(read(`personas/${p}.md`), /`\{\{SKILL:vulnerability-scanner\}\}` › Automated Scans says/, p);
});

test("F4/F7/F11: every file that names an audit script follows the one rule about where audits run", () => {
  // The files that define the rule or own an audit run; the others may only point to them.
  const owners = /^(commands\/redevkit-(verify|post-quantum|test)\/|skills\/lint-and-validate\/)/;
  const script = /\.redevkit\/audits\/(?!test_runner|code_state)\w+\.py/;
  const files = fs
    .readdirSync(KIT_ROOT, { recursive: true })
    .map((f) => String(f).split(path.sep).join("/"))
    .filter((f) => /^(personas|phases|commands|skills\/[^/]+\/SKILL)\b.*\.md$/.test(f) && !owners.test(f));
  const naming = files.filter((f) => script.test(raw(f)) || /`\w+_(audit|checker|scan|analyzer|validator)\.py`/.test(raw(f)));
  assert.ok(naming.length >= 15, `${naming.length} files name an audit`);
  for (const f of naming) {
    const text = read(f);
    assert.match(text, /audit step|inside the verify command|run only inside|VERIFY names|a VERIFY such as|› Automated Scans says/, `${f}: no word on when the audit runs`);
    for (const m of text.matchAll(/during implementation/g)) {
      const around = text.slice(Math.max(0, m.index - 12), m.index + 80);
      assert.match(around, /not during implementation,? unless the task's VERIFY names (it|one)|during implementation use the framework/, `${f}: "${around}"`);
    }
    assert.doesNotMatch(text, /(audits?|scripts?|these|them) (after every change|at any time)/i, f);
  }
  // No file, references included, orders a script on every change; a prohibition ("Never run ...") is fine.
  const when = "\\b(?:(?:after|on|before|at) (?:every|each)|at any time|whenever|(?:every|each) time)\\b";
  const run = "(?<!\\b(?:never|not) )\\b(?:run|execute)\\b[^`.]{0,40}`[^`]*\\.py\\b[^`]*`";
  const ordered = new RegExp(`${run}[^.]{0,40}${when}|${when}[^.]{0,60}?${run}`, "i");
  for (const bad of ["Run `checklist.py` after every task", "On each commit, execute `<PY> .redevkit/audits/ux_audit.py .`", "Run `checklist.py` whenever you change a file", "Every time a file changes, run `checklist.py`"]) assert.match(bad, ordered);
  assert.doesNotMatch("Never run `checklist.py` after every change", ordered);
  const all = fs.readdirSync(KIT_ROOT, { recursive: true }).map((f) => String(f).split(path.sep).join("/"));
  for (const f of all.filter((f) => /^(personas|phases|commands|skills)\/.*\.md$/.test(f))) assert.doesNotMatch(read(f), ordered, f);
  // An orchestrator is named outside the verify only to say that it runs there.
  for (const f of files) {
    for (const m of read(f).matchAll(/`(?:checklist|verify_all)\.py`/g)) {
      const around = read(f).slice(Math.max(0, m.index - 170), m.index + 120);
      assert.match(around, /never|no VERIFY names|run only inside|already runs it in the verify|a VERIFY that names an audit orchestrator/, `${f}: "${around}"`);
    }
  }
  // Who writes or checks a task knows it.
  const format = read("phases/redevkit-tasks/references/task-format.md");
  assert.match(format, /\| `VERIFY:` \| [^|]*An audit in a VERIFY is one script of `\.redevkit\/audits\/`, never `checklist\.py` or `verify_all\.py`/);
  assert.match(format, /When a task already written names an orchestrator, run in its place the single audits it includes that judge the task's files/);
  assert.match(read("phases/redevkit-tasks/SKILL.md"), /no VERIFY names an audit orchestrator/);
  assert.match(read("phases/redevkit-analyze/SKILL.md"), /\*\*G\. Task contract\*\*: .* a VERIFY that names an audit orchestrator .* instead of a single audit/);
  assert.match(read("phases/redevkit-analyze/SKILL.md"), /HIGH: [^:]*`VERIFY:`, or with an audit orchestrator in its VERIFY/);
  assert.match(read("personas/project-planner.md"), /\| Verifiable \| [^|]*never `checklist\.py` or `verify_all\.py`/);
  assert.match(read("skills/lint-and-validate/SKILL.md"), /the tests you touched, with the commands from `\.redevkit\/memory\/tech\.md`\. Not the audit scripts, except one that the task's VERIFY names/);
  assert.match(read("skills/clean-code/SKILL.md"), /the tests you touched, not the audit scripts/);
  assert.match(read("skills/webapp-testing/SKILL.md"), /`verify_all\.py` already runs it in the verify command's audit step, and `\{\{SKILL:lint-and-validate\}\}` › When Checks Run says when it may run alone/);
  assert.match(read("personas/security-auditor.md"), /inside the verify command, in a security review the user asked for, or when your task's VERIFY names one/);
});

test("F11: rules of the scanning and browser skills that no test held", () => {
  assert.match(read("skills/vulnerability-scanner/SKILL.md"), /a low score never lowers the priority of a flaw already exploited/);
  assert.match(read("skills/vulnerability-scanner/SKILL.md"), /Is it in the CISA KEV catalog, or is its exploitation confirmed\? ├── YES → CRITICAL: Immediate action └── NO → Check CVSS and EPSS \(high: 0\.10 or more\)/);
  // what a high EPSS changes is said in each branch that it changes (audit of 2.3.0)
  assert.match(read("skills/vulnerability-scanner/SKILL.md"), /HIGH \(CRITICAL when the asset is critical and internet-facing\) └── CVSS <7\.0 → Schedule for later \(HIGH when EPSS is high\)/);
  assert.match(read("skills/webapp-testing/SKILL.md"), /Firefox and WebKit only when the CI image already ships Playwright's own builds, otherwise `SKIPPED`/);
  assert.doesNotMatch(read("skills/webapp-testing/SKILL.md"), /npx playwright test/);
});

test("X1: the backend persona and the app templates agree on the auth library", () => {
  assert.match(read("personas/backend-specialist.md"), /Better Auth \(Auth\.js only where the codebase already uses it\)/);
  assert.match(read("skills/app-builder/references/tech-stack.md"), /Better Auth \/ Clerk \(Auth\.js only where the codebase already uses it\)/);
});

test("PER-02 and PER-03: the planner puts tests first and describes the sections plan.md really has", () => {
  const planner = read("personas/project-planner.md");
  assert.match(planner, /per user story: failing tests \(`test-engineer`\) → core/);
  assert.doesNotMatch(planner, /polish \([^)]*`test-engineer`/);
  both("plan.md", /^## Risks$/m, /^## Riscos$/m);
  const content = section("personas/project-planner.md", "## Plan content", "## Missing information").toLowerCase();
  let last = -1;
  for (const [, title] of raw("templates/en/plan.md").matchAll(/^## (.+)$/gm)) {
    const name = title.toLowerCase().replace(/-/g, " ");
    const i = content.replace(/-/g, " ").indexOf(name);
    assert.ok(i > last, `"${title}" is missing or out of order in the persona`);
    last = i;
  }
});

test("PER-04: no persona recommends the deprecated Lucia library", () => {
  for (const f of fs.readdirSync(path.join(KIT_ROOT, "personas"))) assert.doesNotMatch(raw(`personas/${f}`), /\blucia\b/i, f);
});

test("1.5.0 model-neutral: no kit text names a GPT model", () => {
  for (const f of fs.readdirSync(KIT_ROOT, { recursive: true }).map(String).filter((f) => f.endsWith(".md"))) {
    assert.doesNotMatch(raw(f), /\bgpt-?\d/i, f);
  }
});

test("PER-06: every persona that writes files states the G3 and G4 rules", () => {
  // Explicit list: product-owner and project-planner write planning artifacts only (their scope
  // rule replaces G4); security-auditor and explorer-agent are read-only.
  const writers = [
    "backend-specialist", "code-archaeologist", "database-architect", "debugger", "devops-engineer",
    "documentation-writer", "frontend-specialist", "game-developer", "mobile-developer", "orchestrator",
    "penetration-tester", "performance-optimizer", "qa-automation-engineer", "seo-specialist", "test-engineer",
  ];
  for (const p of writers) {
    const text = read(`personas/${p}.md`);
    assert.match(text, /\((gate )?G3\)/, `${p}: G3`);
    assert.match(text, /[Dd]estructive[^.]*\((gate )?G4\)/, `${p}: G4`);
  }
});
