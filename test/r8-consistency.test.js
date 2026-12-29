// Review 8, cross-area consistency (XCT): a rule stated in several places says the same in all of them.
// Each test reads every place, so a change of one alone fails here.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { detectPython, spawnArgs, which } from "../src/commands/doctor.js";
import { ROOT, rm, tmpProject, write } from "./helpers.js";

const raw = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const flat = (rel) => raw(rel).replace(/\s+/g, " ");
const walk = (rel) =>
  fs.readdirSync(path.join(ROOT, rel), { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(`${rel}/${e.name}`) : [`${rel}/${e.name}`]));
const md = (rel) => walk(rel).filter((f) => f.endsWith(".md"));
const READMES = ["README.md", "README.pt-BR.md"];
const LANGS = ["en", "pt-BR"];
/** What the project tells its users and the agents today. docs/aceite.md is a log of past decisions. */
const TEXTS = [...md("kit"), ...md("docs").filter((f) => f !== "docs/aceite.md"), ...READMES];
/** The code of a Markdown text: fences and inline spans. */
const code = (text) => [
  ...[...text.matchAll(/^ *```[^\n]*\n([\s\S]*?)^ *```/gm)].map((m) => m[1]),
  ...[...text.replace(/^ *```[^\n]*\n[\s\S]*?^ *```/gm, "").matchAll(/`([^`]+)`/g)].map((m) => m[1].replace(/\s+/g, " ")),
];

test("XCT-01: npx runs a tool of the project with --no-install, or downloads a version somebody chose", () => {
  // The kit's own CLI is the one download a person starts by name; `npx -y <package>` is quoted as the thing not to do.
  const chosen = /^(?:(?:-y|-p) )?(?:@[\w-]+\/)?[\w.<>-]+@(?:<vers(?:ion|ão)>|\{\{VERSION\}\}|\d)|^redevkit(?:@latest)?(?: |$)/;
  const offenders = [];
  let seen = 0;
  for (const f of TEXTS) {
    for (const span of code(raw(f))) {
      for (const [, command] of span.matchAll(/\bnpx +([^\n|]+)/g)) {
        seen += 1;
        if (command.startsWith("--no-install ") || chosen.test(command) || /^-y(?: <package>)?$/.test(command)) continue;
        offenders.push(`${f}: npx ${command}`);
      }
    }
  }
  assert.ok(seen > 40, `only ${seen} npx calls read`);
  assert.deepEqual(offenders, []);
});

test("XCT-02: every text about the Purple Ban has the scope of its definition", () => {
  assert.match(flat("kit/skills/frontend-design/SKILL.md"), /### Purple Ban .*?This is the single definition; .*?do not use purple or violet as the primary color or the default accent/);
  const scope = {
    "kit/context/AGENTS.block.md": /Purple Ban: no purple\/violet primary color or default accent unless `DESIGN\.md` or the brand says otherwise/,
    "kit/templates/en/constitution.md": /Purple Ban: by default, purple and violet are neither the primary color nor the default accent/,
    "kit/templates/pt-BR/constitution.md": /Purple Ban: por padrão, roxo e violeta não são a cor primária nem o destaque padrão/,
    "kit/templates/en/design.md": /\(Purple Ban\)\*\*: default ON\. Purple and violet are neither the primary color nor the default accent/,
    "kit/templates/pt-BR/design.md": /\(Purple Ban\)\*\*: LIGADA por padrão\. Roxo e violeta não são a cor primária nem o destaque padrão/,
    "kit/templates/en/plan.md": /purple or violet as the primary color or the default accent only when/,
    "kit/templates/pt-BR/plan.md": /roxo ou violeta como cor primária ou destaque padrão só quando/,
    "docs/metodo.md": /roxo e violeta como cor primária ou destaque padrão só quando/,
  };
  for (const [f, re] of Object.entries(scope)) assert.match(flat(f), re, f);
  // The other rule of a design.md: its list of don'ts.
  assert.match(flat("kit/templates/en/design.md"), /Don't use purple or violet as the primary color or the default accent unless the Color policy above/);
  assert.match(flat("kit/templates/pt-BR/design.md"), /usar roxo ou violeta como cor primária ou destaque padrão, a menos que a Política de cor acima/);
  // What the audit adds to the definition is said where the color is declared.
  for (const f of ["kit/skills/frontend-design/SKILL.md", "kit/templates/en/design.md", "kit/templates/pt-BR/design.md", "docs/metodo.md"]) {
    assert.match(flat(f), /`ux_audit\.py`[^.]*(?:strong purple|roxo forte)[^.]*hex/, f);
  }
});

const { python } = detectPython();
test("XCT-02: ux_audit.py does what those texts say about a purple with a minor role", { skip: python ? false : "no Python" }, () => {
  const [exe, ...pre] = python.command.split(" ");
  const audit = (design) => {
    const dir = tmpProject();
    try {
      write(dir, "src/Chart.tsx", '<svg><rect fill="#2563eb"/><rect data-series="3" fill="#a855f7"/></svg>\n');
      if (design) write(dir, "DESIGN.md", design);
      const [cmd, args, options] = spawnArgs(which(exe), [...pre, "-B", path.join(ROOT, "kit", "audits", "ux_audit.py"), "."]);
      return spawnSync(cmd, args, { ...options, cwd: dir, encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf8" } }).status;
    } finally {
      rm(dir);
    }
  };
  assert.equal(audit(null), 1);
  assert.equal(audit('chart-series-3: "#a855f7"\n'), 0);
});

test("XCT-04: a VERIFY that runs an audit starts it with the interpreter", () => {
  const found = [];
  for (const f of md("kit")) {
    for (const [, command] of flat(f).matchAll(/VERIFY\b[^`)]{0,120}`([^`]*\.redevkit\/audits\/\w+\.py [^`]*)`/g)) {
      found.push(command);
      assert.match(command, /^(?:<PY>|python3?|py -3) \.redevkit\/audits\//, `${f}: ${command}`);
    }
  }
  assert.ok(found.length >= 3, `only ${found.length} found`);
  assert.match(flat("kit/phases/redevkit-tasks/references/task-format.md"), /`<PY>` is the interpreter found as `\.redevkit\/audits\/interpreter\.md` describes/);
});

test("the ignore rule of .env is the same wherever the kit gives it", () => {
  for (const f of ["kit/phases/redevkit-implement/SKILL.md", "kit/skills/app-builder/SKILL.md", "kit/skills/app-builder/references/scaffolding.md"]) {
    assert.match(flat(f), /`\.env\*`[^.]{0,80} followed by `!\.env\.example`/, f);
    assert.match(flat(f), /below the last `\.env\*` line|when you add `\.env\*`, repeat below it `!\.env\.example`/, f);
  }
});

test("the branch is written in one place: the spec, by the branch offer", () => {
  for (const lang of LANGS) {
    const holders = md(`kit/templates/${lang}`).filter((f) => raw(f).includes("**Branch**"));
    assert.deepEqual(holders, [`kit/templates/${lang}/spec.md`]);
  }
  assert.match(flat("docs/metodo.md"), /Só a oferta escreve a linha `\*\*Branch\*\*` na spec, depois de criar a branch/);
});

test("an advisory finding the code cannot resolve ends [X] with a MANUAL note, in every text about it", () => {
  const ends = /(?:advisory|consultivo)[^|]{0,420}?(?:`\[X\]`|`- \[X\]`|termina)[^|]{0,60}?`MANUAL`|(?:advisory|consultivo)[^|]{0,60}? (?:ends|termina) (?:the same way|`\[X\]`)/;
  for (const f of [
    "kit/phases/redevkit-tasks/references/task-format.md",
    "kit/phases/redevkit-orchestrate/SKILL.md",
    "kit/phases/redevkit-implement/SKILL.md",
    "kit/commands/redevkit-create/SKILL.md",
    "kit/commands/redevkit-verify/references/execution.md",
    "docs/comandos.md",
    "docs/metodo.md",
  ]) assert.match(flat(f), ends, f);
  assert.match(flat("kit/phases/redevkit-converge/SKILL.md"), /a pending check, not a gap \([^)]*advisory audit finding the code cannot resolve\)/);
});

test("G3 stops at a violation the user has not accepted, in every list of gates", () => {
  const rows = (rel) => raw(rel).split("\n").filter((l) => /^\| (?:\*\*)?G3/.test(l));
  const accepted = /accepted in the plan|has not accepted|did not accept|não aceitou/;
  for (const f of ["plan", "create", "enhance", "debug", "test", "verify"].map((c) => `kit/commands/redevkit-${c}/SKILL.md`).concat(READMES, "docs/metodo.md")) {
    assert.equal(rows(f).length, 1, f);
    assert.match(rows(f)[0], accepted, f);
  }
  const docs = flat("docs/comandos.md");
  for (const c of ["plan", "create", "enhance", "debug", "test", "verify"]) {
    const section = docs.split(`## redevkit-${c} -`)[1].split(" ## redevkit-")[0];
    assert.match(section, /G3 \([^)]*você (?:não )?aceitou/, `docs/comandos.md, ${c}`);
  }
});

test("text waiting for approval is not a requirement, in the reports and the docs", () => {
  for (const lang of LANGS) {
    for (const r of ["test-report", "verification"]) {
      const text = flat(`kit/templates/${lang}/reports/${r}.md`);
      const list = text.split(/Not verified\*\*|### Not verified|Não verificado\*\*|### Não verificado/)[1].slice(0, 520);
      assert.match(list, /SKIPPED \(waiting for approval\)/, `${lang}/${r}`);
    }
  }
  assert.match(flat("docs/metodo.md"), /`PASS` global sem nenhuma falha de baseline nem falha à espera de aprovação/);
});

test("a run is green only when every suite of its scope ran, and a verify never reuses a FAIL", () => {
  const suites = {
    "kit/commands/redevkit-test/SKILL.md": /every suite of the scope ran/,
    "kit/templates/en/reports/test-report.md": /every suite of the scope ran/,
    "kit/templates/pt-BR/reports/test-report.md": /todas as suítes do escopo rodaram/,
    "docs/metodo.md": /todas as suítes do escopo rodaram/,
    "docs/comandos.md": /todas as suítes do escopo rodaram/,
    "kit/audits/README.md": /`suites_not_run`, and the verdict covers only the command that ran/,
  };
  for (const [f, re] of Object.entries(suites)) assert.match(flat(f), re, f);
  const reuse = {
    "kit/commands/redevkit-verify/SKILL.md": /A `FAIL` is never reused, whatever its class, also on the same code/,
    "kit/commands/redevkit-test/references/loops.md": /A verify never reuses a `FAIL` test run/,
    "kit/commands/redevkit-status/SKILL.md": /never reuses a `FAIL`/,
    "kit/templates/en/reports/test-report.md": /It never reuses a FAIL, whatever its class/,
    "kit/templates/pt-BR/reports/test-report.md": /Nunca reaproveita um FAIL, qualquer que seja a classe/,
    "docs/metodo.md": /um `FAIL` nunca é reaproveitado, qualquer que seja a classe/,
    "docs/comandos.md": /todo `FAIL`, mesmo sobre o mesmo código/,
  };
  for (const [f, re] of Object.entries(reuse)) assert.match(flat(f), re, f);
});

test("DOC-01/CLI-04: the allowlist, its comment and both READMEs split the audits the same way", () => {
  const { $comment, allow } = JSON.parse(raw("kit/runtime/claude-allow.json"));
  const scripts = walk("kit/audits").filter((f) => f.endsWith(".py") && !/(audit_common|external_tools)\.py$/.test(f)).map((f) => path.basename(f)).sort();
  const entries = allow.filter((e) => e.includes(".redevkit/audits/"));
  const allowed = (py, tool = "Bash") => entries.flatMap((e) => e.match(new RegExp(`^${tool}\\(${py} \\.redevkit/audits/(\\w+\\.py) \\*\\)$`))?.[1] ?? []).sort();
  const runs = allowed("python");
  assert.equal(runs.length, 13);
  assert.equal(entries.length, 78); // 13 scripts, 3 interpreters, and since 2.1.1 the Bash and the PowerShell form
  for (const tool of ["Bash", "PowerShell"]) for (const py of ["python", "python3", "py -3"]) assert.deepEqual(allowed(py, tool), runs, `${tool} ${py}`);
  const asks = scripts.filter((s) => !runs.includes(s));
  const named = (text) => [...new Set(text.match(/\b\w+\.py\b/g))].sort();
  assert.deepEqual(named($comment.split("Left out, so they ask:")[1].split("security_scan.py runs")[0]), asks);
  assert.deepEqual(named(flat("README.md").split("so Claude Code asks:")[1].split("The entries are not network-free")[0]), asks);
  assert.deepEqual(named(flat("README.pt-BR.md").split("então o Claude Code pergunta:")[1].split("As entradas não são livres de rede")[0]), asks);
});

test("FAS-13: every text that suggests git bisect gives its three conditions", () => {
  const files = md("kit").filter((f) => raw(f).includes("git bisect"));
  assert.equal(files.length, 3, files.join(", "));
  for (const f of files) {
    const text = flat(f);
    assert.match(text, /with the user's consent and a clean working tree/, f);
    assert.match(text, /ended with `git bisect reset`/, f);
    assert.match(text, /never (?:run it )?in (?:`--auto`|auto or non-interactive runs)/, f);
  }
});

test("the two languages have the same structure: templates, CLAUDE.md and READMEs", () => {
  /** Headings, list items (by depth), table rows (by columns), fences and comments, in order. */
  const shape = (rel) => {
    const out = [];
    let fence = false;
    let comment = false;
    for (const l of raw(rel).split("\n")) {
      if (/^\s*```/.test(l)) {
        fence = !fence;
        out.push("fence");
      }
      if (fence) continue;
      if (l.includes("<!--")) {
        comment = true;
        out.push("comment");
      }
      if (comment) {
        comment = !l.includes("-->");
        continue;
      }
      const m = /^(#+) |^(\s*)(?:[-*]|\d+\.) |^\s*(\|)/.exec(l);
      if (m) out.push(m[1] ?? (m[3] ? `row${l.replaceAll("\\|", "").split("|").length}` : `item${m[2].length}`));
    }
    return out;
  };
  const names = (lang) => walk(`kit/templates/${lang}`).map((f) => f.split(`/${lang}/`)[1]).sort();
  assert.deepEqual(names("en"), names("pt-BR"));
  const pairs = [...names("en").map((n) => [`kit/templates/en/${n}`, `kit/templates/pt-BR/${n}`]), ["kit/context/CLAUDE.en.md", "kit/context/CLAUDE.pt-BR.md"], READMES];
  for (const [en, pt] of pairs) assert.deepEqual(shape(en), shape(pt), pt);
});
