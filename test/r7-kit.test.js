// Review 7, slice "pipeline" (PIP-01 to PIP-20): guards for the rules of kit/phases, kit/commands and
// kit/memory, and the strict-YAML check of validate-kit.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { KIT_ROOT, loadKit, loadRuntimeEntries, renderAll } from "../src/core/render.js";
import { unsafeYamlValues, validateKit } from "../src/core/validate.js";
import { copy, rm, tmpProject } from "./helpers.js";

const ROOT = path.join(KIT_ROOT, "..");
const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const read = (rel) => raw(rel).replace(/\s+/g, " ");
const doc = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8").replace(/\s+/g, " ");
const cmd = (name) => read(`commands/redevkit-${name}/SKILL.md`);
const phase = (name) => read(`phases/redevkit-${name}/SKILL.md`);
const LANGS = ["en", "pt-BR"];
const EXECUTION = "commands/redevkit-verify/references/execution.md";
const LOOPS = "commands/redevkit-test/references/loops.md";
const STAGE = "commands/redevkit-plan/references/plan-stage.md";
const URL_POLICY = "phases/redevkit-assess-intake/references/url-trust-policy.md";

test("PIP-01: an accepted violation is defined once, needs the user's date and never covers Test-First", () => {
  const stage = read(STAGE);
  assert.match(stage, /### Accepted violation The single definition; the other commands and phases refer here/);
  assert.match(stage, /Only an explicit answer accepts it, never a recommendation adopted in `--auto` or a non-interactive run/);
  assert.match(stage, /The planner run as a subagent returns the row to its caller, which asks/);
  assert.match(stage, /anything beyond it, or a row without the date, is a violation \(CRITICAL, G3\)/);
  assert.match(stage, /Two things are never an accepted violation: Test-First, which only an amendment waives, and a request to skip a principle/);
  assert.doesNotMatch(stage, /A violation without justification: ERROR/);
  assert.doesNotMatch(cmd("plan"), /unjustified/);
  for (const text of [cmd("plan"), cmd("create"), cmd("enhance"), cmd("verify"), phase("analyze"), phase("converge"), phase("implement")]) {
    assert.match(text, /plan-stage(?:\.md`|\]\(references\/plan-stage\.md\)) § Accepted violation/);
  }
  assert.doesNotMatch(phase("analyze"), /is always CRITICAL/);
  // A brief hands the acceptance to the persona, whose own file stops at a violation.
  assert.match(read("phases/redevkit-orchestrate/references/briefs.md"), /Trusted decisions: <constitution principles, violations the user accepted in plan\.md › Complexity Tracking/);
});

test("PIP-01: templates and docs carry the acceptance date and the Test-First limit", () => {
  assert.match(raw("templates/en/plan.md"), /\| Accepted by the user \(date\) \|/);
  assert.match(raw("templates/pt-BR/plan.md"), /\| Aceita pelo usuário \(data\) \|/);
  assert.match(read("templates/en/constitution.md"), /accepted by the user, with the date\. Test-First never admits that exception: only an amendment \(gate G1\) waives it/);
  assert.match(read("templates/pt-BR/constitution.md"), /aceita pelo usuário, com a data\. O Test-First nunca admite essa exceção: só uma emenda \(gate G1\) o dispensa/);
  assert.doesNotMatch(doc("docs/comandos.md"), /violação da constituição sem justificativa/);
  assert.match(doc("docs/metodo.md"), /aceita por você, com a data, nunca por suposição no `--auto`/);
  assert.match(doc("docs/metodo.md"), /O Test-First nunca admite essa exceção/);
});

test("PIP-02: a clarification that changes an approved plan withdraws the approval", () => {
  const b = cmd("brainstorm");
  assert.match(b, /When that plan was already approved, withdraw the approval now: `- Plan approved: no` in `active\.md` and `status: draft` in the front matter/);
});

test("PIP-03: the verify closes only the bugs it proved fixed", () => {
  const v = cmd("verify");
  assert.doesNotMatch(v, /every `- Bug <slug>: open` of the features in scope becomes/);
  assert.match(v, /each `- Bug <slug>: open` that this verify proved fixed, by the rule of \[execution\]\(references\/execution\.md\) § Open bugs/);
  const e = read(EXECUTION);
  assert.match(e, /closes an open bug only when this verify proved the fix: -/);
  assert.match(e, /its `fix\.md` has the status `applied`, and its original reproduction ran in this verify .* and no longer fails; or/);
  assert.match(e, /a later bug that names it under \*\*Related bug\*\*, directly or through another one, was closed that way/);
  assert.match(e, /Any other open bug \(never reproduced, no `fix\.md`, status `partial` or `not-applied`, a reproduction that could not run here\) stays `open` and is listed under \*\*Not verified\*\*/);
  assert.doesNotMatch(cmd("status"), /they close at the next `converged\+verified` verify/);
  assert.match(cmd("debug"), /references\/execution\.md` § Open bugs/);
});

test("PIP-04: a resumed assessment updates every later stage in place, also in auto", () => {
  assert.match(cmd("brainstorm"), /this is a \*\*resumed assessment\*\*: it updates its existing artifact in place with what the answers change, never from scratch, also in `--auto`/);
  for (const p of ["assess-research", "assess-define", "assess-shape"]) {
    assert.match(phase(p), /Auto: keep it and report\. In a resumed assessment \(`\{\{CMD:redevkit-brainstorm\}\}` step 2a\.1\), edit it in place in both modes, without asking/, p);
  }
  assert.match(phase("assess-decide"), /Then run every stage after the named one, in order/);
  assert.match(phase("assess-decide"), /Do not regenerate a stage from scratch/);
  assert.doesNotMatch(phase("assess-decide"), /from scratch\. Then run this phase again/);
});

test("PIP-05: gaps and failed are told apart by severities the audits emit", () => {
  const e = read(EXECUTION);
  assert.doesNotMatch(e, /error severity|non-critical (?:in-scope )?audit findings/);
  assert.match(e, /a \*\*blocking audit\*\*: an in-scope Security Scan finding of `high` or `critical` severity .*, or a Lint Check `FAIL` \(exit 1\) with errors in in-scope files\. No other audit blocks/);
  // The two first rows of the verdict table do not overlap: both read the same definition.
  assert.match(e, /\| `converged\+verified` \| [^|]*no in-scope audit finding appended or cited a task in this run/);
  assert.match(e, /\| `gaps` \| [^|]*in-scope audit findings, none of them blocking, appended or cited tasks/);
  assert.match(e, /A finding that names no file .* is in scope when a feature in scope created or changed the manifest, lockfile or configuration it is about/);
  // The names and the threshold the rule relies on are the ones of the orchestrators.
  for (const f of ["checklist.py", "verify_all.py"]) {
    assert.match(raw(`audits/${f}`), /"--fail-on", "high"/);
    assert.match(raw(`audits/${f}`), /CheckSpec\("Lint Check"/);
    assert.match(raw(`audits/${f}`), /"Security Scan"/);
  }
});

test("PIP-06/PIP-07: the stop command and the port flag work in the shell and package manager in use", () => {
  assert.match(cmd("preview"), /Windows \(PowerShell\): `taskkill \/PID <pid> \/T \/F`; Windows \(Git Bash[^)]*\): `taskkill \/\/PID <pid> \/\/T \/\/F`/);
  assert.match(cmd("preview"), /macOS and Linux: `pkill -TERM -P <pid>; kill <pid>`/);
  const d = raw("commands/redevkit-preview/references/detection.md");
  assert.doesNotMatch(d, /\| `-- -/);
  // npm drops a flag given without `--`, so no command of the file may show one.
  assert.doesNotMatch(d, /\bnpm run [\w:-]+ --?[a-z<]/);
  assert.match(d.replace(/\s+/g, " "), /With `npm`, put `--` before the flag .* With `pnpm`, `yarn` and `bun`, append the flag alone/);
});

test("PIP-08: the bug assessment records an outcome, and a bug closed there is not pending", () => {
  const outcomes = "code-defect | undetermined | test-defect | not-implemented | environment | invalid";
  for (const lang of LANGS) assert.ok(raw(`templates/${lang}/reports/bug-assessment.md`).includes(`- **Outcome**: [${outcomes}]`), lang);
  const a = phase("bug-assess");
  for (const o of outcomes.split(" | ")) assert.ok(a.includes(`| \`${o}\` |`), o);
  assert.match(a, /With one of the last four the bug is \*\*closed at the assessment\*\*/);
  assert.match(phase("bug-fix"), /leaving out the bugs closed at the assessment/);
  assert.match(cmd("status"), /as interrupted debugs, except the bugs closed at the assessment/);
  const d = cmd("debug");
  assert.match(d, /record it on the \*\*Outcome\*\* line of `assessment\.md` as `test-defect`, `not-implemented` or `environment`, and write no `- Debug:` line and no new `- Bug` line/);
  assert.match(d, /Verdict `invalid` [^.]*: stop\. Write no `- Debug:` line and no new `- Bug` line/);
});

test("PIP-09: brainstorm resumes the same pending assessments the status lists", () => {
  assert.match(cmd("brainstorm"), /a \*\*pending\*\* assessment: a folder without `decision\.md` \(interrupted\), or whose `decision\.md` has the current verdict `needs-clarification`/);
  assert.match(cmd("status"), /without `decision\.md`, or whose current verdict there is `needs-clarification` \(the two cases/);
});

test("PIP-10: a verified feature with an approved open task is still Unverified when it leaves", () => {
  assert.match(read(LOOPS), /appends the previous active feature when the active feature changes, unless it is \*\*verified\*\*:/);
  assert.match(read(LOOPS), /while `active\.md` holds a `- Plan approved:` date for it, its `tasks\.md` has no open `\[ \]` or blocked `\[!\]` task/);
  assert.match(read(LOOPS), /A verified feature left with a change that was never approved .* is not appended either/);
  assert.match(phase("specify"), /appends the previous active feature to `- Unverified:` unless its latest verify is `converged\+verified` on the current code with no approved task left open/);
});

test("PIP-11: a post-quantum feature nobody planned is resumed with the plan", () => {
  const pq = cmd("post-quantum");
  assert.match(pq, /whose plan was never approved \(`status: draft` in `spec\.md` and no `\[X\]` task\) is \*\*unplanned\*\*/);
  assert.match(pq, /An unplanned PQC feature \(step 1\) has nothing built to enhance: with or without new findings it goes to `\{\{CMD:redevkit-plan\}\}`/);
  assert.match(cmd("plan"), /The input names an existing feature folder that is not the active one .*: create no spec\. Make it active again/);
});

test("PIP-12/PIP-14: the spec front matter holds the mode and the approval; the body holds neither", () => {
  for (const lang of LANGS) {
    const { data } = parseFrontmatter(raw(`templates/${lang}/spec.md`));
    assert.equal(data.mode, "full", lang);
    assert.equal(data.status, "draft", lang);
    assert.doesNotMatch(raw(`templates/${lang}/spec.md`), /^(?:- )?\*\*(?:Mode|Modo|Status|Pending|Pendente|Approv(?:ed|al)|Aprova(?:d[oa]|ção))\b[^*\n]*\*\*/im, lang);
    assert.doesNotMatch(raw(`templates/${lang}/plan.md`), /\((?:gate )?G2\)\*\*:/, lang);
  }
  assert.match(phase("specify"), /set `mode: light` in the front matter/);
  assert.match(phase("specify"), /A spec without the field \(written by an older kit\) is lightweight when `spec\.md` and `tasks\.md` exist and `plan\.md` does not/);
  for (const text of [phase("implement"), phase("converge"), phase("tasks"), cmd("create"), cmd("verify"), cmd("status")]) {
    assert.match(text, /`mode: light`,? (?:rule in|per) `\{\{SKILL:redevkit-specify\}\}` › Light mode/);
  }
  assert.match(cmd("plan"), /Writing the first `plan\.md` of a lightweight spec sets `mode: full`/);
});

test("PIP-13: without a plan, the knowledge of a brief comes from the route phase", () => {
  assert.match(phase("orchestrate"), /Without a `plan\.md` \(a lightweight spec\), or when its Domain Routing does not cover the part .*, follow `\{\{SKILL:redevkit-route\}\}` for the task and use the references it returns/);
  assert.match(read("phases/redevkit-orchestrate/references/briefs.md"), /or that the route phase returns when the plan gives none/);
  assert.match(phase("implement"), /without a plan, or when it does not cover the part, the ones the route phase returns: orchestrate step 5\)/);
  assert.match(cmd("create"), /When the plan gives none, they come from `\{\{SKILL:redevkit-route\}\}` \(orchestrate step 5\)/);
  assert.match(cmd("enhance"), /the reference paths of each brief then come from `\{\{SKILL:redevkit-route\}\}` \(orchestrate step 5\)/);
});

test("PIP-15: a constitution without its index is not ratified again", () => {
  const n = cmd("new");
  assert.match(n, /\| Only `constitution\.md`, with its entry in `changelog\.md` › Constitution amendments \(stopped before the index\) \| With step 9\. The user already approved it: never repeat G1/);
  assert.match(n, /\| Only `MEMORY\.md` \| With step 8 \(G1\), then step 9 \|/);
  assert.match(read("memory/redevkit-memanager/references/bootstrap.md"), /without `MEMORY\.md`, without `constitution\.md` or without both/);
});

test("PIP-16: the Claude allowlist has no entry for a command the kit no longer runs", () => {
  assert.ok(!raw("runtime/claude-allow.json").includes("hash-object"));
  // Every git entry, so that a new one is a decision and not a slip.
  assert.deepEqual(loadRuntimeEntries(KIT_ROOT).claudeAllow.filter((e) => /^\w+\(git\b/.test(e)), [
    "Bash(git status *)", "Bash(git rev-parse *)", "Bash(git branch --show-current)", "Bash(git check-ignore *)",
    "PowerShell(git status *)", "PowerShell(git rev-parse *)", "PowerShell(git branch --show-current)", "PowerShell(git check-ignore *)", // since 2.1.1
  ]);
  // Since 2.4.0 `git check-ignore`: read-only (it has no option that writes), and a command the kit gives (implement, step 3).
  assert.match(phase("implement"), /`git check-ignore --no-index \.env \.env\.example` prints only `\.env`/);
});

test("PIP-17: delegation depth one is a policy of the kit, not a claim about the runtime", () => {
  for (const text of [phase("orchestrate"), read("personas/orchestrator.md")]) {
    assert.match(text, /By kit policy, delegation depth is one: a persona running as a subagent never delegates, even when the runtime allows it/);
    assert.doesNotMatch(text, /cannot start further subagents|do not let a subagent start/);
  }
  assert.match(phase("orchestrate"), /\| Delegation depth \| 1 \(personas never delegate\) \|/);
});

test("PIP-18: the generic question block yields to a file that keeps the question for the user", () => {
  const { perTarget } = renderAll({ targets: ["claude", "codex"], lang: "en" });
  for (const text of [perTarget.claude.get(".claude/skills/redevkit-deploy/SKILL.md"), perTarget.codex.get(".agents/skills/redevkit-deploy/SKILL.md")]) {
    assert.match(text.replace(/\s+/g, " "), /unless this file keeps the question for the user or says to stop\. Gates G1-G7 always stop/);
  }
});

test("PIP-19: unsafeYamlValues reports what a strict YAML parser refuses or reads differently, and nothing else", () => {
  const fm = (value) => `---\nname: x\ndescription: ${value}\n---\n\nBody: with a colon.\n`;
  for (const v of ["Do this: users, goals", "ends with a colon:", "a #comment", "[a, b] tail", "{a: b}", "@x", "`x`", "* x", "- x", "? x", "%x", "| ", "| x", "&a b", "!t x", "> x", ", x", "] x", "} x", "[a: b]", "[a, , b]", '"open', '"bad \\q escape"', '"a" b', "'it's'"]) {
    assert.deepEqual(unsafeYamlValues(fm(v)), ['line 3: quote the value of "description" with double quotes (strict YAML)'], v);
  }
  for (const v of ["Plain text, with (parentheses) - and dashes.", "C++ / C# and a:b", "https://example.com/#top", '"Do this: users, #1"', "'it''s: fine'", "[a, b]", '["a: b", c]', "[]", "2026-12-24", "-x", ""]) {
    assert.deepEqual(unsafeYamlValues(fm(v)), [], v);
  }
  assert.deepEqual(unsafeYamlValues(fm("a: b").replace(/\n/g, "\r\n")).length, 1, "CRLF");
  assert.deepEqual(unsafeYamlValues("# No frontmatter\n\nkey: a: b\n"), []);
});

test("PIP-19: validate-kit fails on a source frontmatter the tolerant parser accepts", { timeout: 60000 }, () => {
  const dir = tmpProject();
  try {
    const kitRoot = path.join(dir, "kit");
    copy(KIT_ROOT, kitRoot);
    const strict = () => validateKit({ kit: loadKit(kitRoot), kitRoot, langs: ["en"] }).issues.filter((i) => /strict YAML/.test(i.message)).map((i) => i.file);
    assert.deepEqual(strict(), []);
    const file = path.join(kitRoot, "phases", "redevkit-tasks", "SKILL.md");
    fs.writeFileSync(file, fs.readFileSync(file, "utf8").replace(/^description: "(.*)"$/m, "description: $1"));
    assert.deepEqual(strict(), ["kit/phases/redevkit-tasks/SKILL.md"]);
  } finally {
    rm(dir);
  }
});

// --- Review of the fixes above (F1 to F11): rules that had to agree with them, or that no test held.

test("F1: a finding that does not make its audit fail is a task in the first convergence round only", () => {
  const e = read(EXECUTION);
  assert.match(e, /A finding \*\*counts\*\* when it makes its audit exit `1`: at or above the severity the audit fails on \(`high` in the orchestrators\), or over the script's own limit/);
  // The 1.5.0 round rule for LOW findings, for every finding that does not make its audit fail.
  assert.match(e, /Every other in-scope finding is \*\*advisory\*\*: a warning, any finding of an audit that passed, and one below that severity in an audit that failed for another finding\. Whatever its severity, it follows the round rule of a LOW convergence finding \(`\{\{SKILL:redevkit-converge\}\}` step 6, with the round the verify decided in its step 2\): a task in the first convergence round only; in a later round it is listed under Polish \(not blocking\), gets no task and does not change the verdict/);
  assert.match(e, /The audit may already exit `0`, so the VERIFY is that the finding is gone from its output/);
  assert.match(e, /While an advisory finding of the Security Scan is still reported, list it also under \*\*Not verified\*\*, as a known risk/);
  assert.match(e, /every audit finding that counts and is not under \*\*failed\*\* below and, in the first convergence round, every advisory one that no such note settled: appended as tasks/);
  assert.match(e, /One that counts and is LOW .* follows the same round rule as an advisory one/);
  assert.match(e, /An in-scope finding that an open `\[ \]` or blocked `\[!\]` Convergence task already covers is cited with that task ID, not appended again/);
  const v = cmd("verify");
  assert.match(v, /the rest are advisory and become tasks only in the first convergence round \(same reference, § Fix policy\)/);
  assert.match(v, /no in-scope audit finding appended or cited a task in this run .* from the second round on, an advisory finding is polish/);
  for (const [lang, ...rules] of [
    ["en", /in scope: N findings; advisory: N findings;/, /advisory Security Scan findings; or none/, /An audit finding that is LOW, or advisory whatever its severity \(see Audits\), follows the same round rule as a LOW finding and is listed here in a later round/, /Advisory findings .* become tasks only in the first convergence round; later they are Polish/, /no in-scope audit finding appended or cited a task in this run/],
    ["pt-BR", /no escopo: N achados; consultivos: N achados;/, /achados consultivos do Security Scan; ou nada/, /Um achado de auditoria que é LOW, ou consultivo com qualquer severidade \(veja Auditorias\), segue a mesma regra de rodada de um achado LOW e é listado aqui numa rodada posterior/, /Achados consultivos .* viram tarefas só na primeira rodada de convergência; depois são Polimento/, /nenhum achado de auditoria no escopo anexou ou citou uma tarefa nesta execução/],
  ]) {
    for (const rule of rules) assert.match(read(`templates/${lang}/reports/verification.md`), rule);
  }
  assert.match(doc("docs/comandos.md"), /é consultivo e segue a regra dos achados LOW: vira tarefa só na primeira rodada de convergência/);
  // No file says that a finding of a passing audit is a task in every round, or in none.
  for (const text of [e, v, ...LANGS.map((l) => read(`templates/${l}/reports/verification.md`))]) {
    assert.doesNotMatch(text, /whether its audit passed or failed|also when its audit passed|even when its audit passed|mesmo quando a auditoria passou|of an audit that passed too/);
    assert.doesNotMatch(text, /no task in any round|get no task and never|não ganham tarefa e nunca/);
  }
});

test("F1: the task of an advisory finding the code cannot resolve ends done with a note, never blocked", () => {
  assert.match(read(EXECUTION), /does not block its task: it ends `\[X\]` with a `MANUAL` note and the evidence, never `\[!\]` \(`\{\{SKILLDIR:redevkit-tasks\}\}\/references\/task-format\.md` › Advisory audit findings\)/);
  const format = read("phases/redevkit-tasks/references/task-format.md");
  assert.match(format, /### Advisory audit findings A Convergence task for an advisory audit finding .* is never left `\[!\]` because the finding stays/);
  assert.match(format, /the task becomes `- \[X\]` with a `MANUAL` note that says who resolves or accepts it, and the evidence/);
  assert.match(format, /A change that breaks the build or the tests is undone, not noted/);
  // The two phases that mark tasks know the exception.
  assert.match(phase("orchestrate"), /The exceptions are a Convergence task for an advisory audit finding and the page audits task of the Polish phase: they end `\[X\]` with a `MANUAL` note for a finding that stays, never `\[!\]` for it/);
  assert.match(phase("implement"), /an advisory audit finding the code cannot resolve ends the same way, › Advisory audit findings/);
});

test("F2/F3: an approval is recorded on its feature, and what withdrew it says which command gives it back", () => {
  const s = phase("specify");
  assert.match(s, /## Approval \(G2\) The single rule about what an approval covers; the other commands and phases refer here/);
  assert.match(s, /It belongs to one feature and to the text the user saw/);
  assert.match(s, /\*\*A change the user has not approved withdraws it:\*\* `status: draft`, `- Plan approved: no`, and one more front matter field in `spec\.md`, which names the command that approves it/);
  assert.match(s, /\*\*What waits is not approved intent\.\*\*/);
  assert.match(s, /Make the feature active before recording its approval/);
  assert.match(s, /`pending: enhance` — an enhancement or a lightweight spec, written with its tasks: `\{\{CMD:redevkit-enhance\}\}` step 4/);
  assert.match(s, /`pending: plan` — anything else, .*: only `\{\{CMD:redevkit-plan\}\}` step 8\. It replaces `pending: enhance` when both apply/);
  assert.match(s, /The field stays with the feature when another one becomes active, and only the approval removes it/);
  assert.match(s, /`status: draft` alone proves nothing: kits up to 1\.5\.0 never wrote `approved`/);
  for (const text of [cmd("plan"), cmd("enhance"), cmd("brainstorm"), cmd("create"), cmd("status"), phase("converge")]) {
    assert.match(text, /`\{\{SKILL:redevkit-specify\}\}` › Approval/);
  }
  const e = cmd("enhance");
  assert.match(e, /\*\*`pending: plan`, or a plan never approved as `\{\{SKILL:redevkit-specify\}\}` › Approval defines it\*\* .*: this command cannot approve that\. Hand off to `\{\{CMD:redevkit-plan\}\}`/);
  assert.match(e, /make that feature active when it is not, as below, then go to step 4 .*; never draft them again, except the open tasks that a later clarification of `spec\.md` made obsolete/);
  assert.match(e, /It also writes `status: draft` and `pending: enhance` in the front matter of `spec\.md`/);
  assert.match(e, /On approval, check that `- Feature:` names this feature, .* `status: approved` \(in `plan\.md` too, when it exists\) and remove `pending`/);
  assert.match(cmd("brainstorm"), /also write `pending: plan` in the front matter of `spec\.md`, so that no other command approves the old tasks/);
  assert.match(cmd("brainstorm"), /and `- Plan approved: no` when 2b step 4 withdrew the approval/);
  const p = cmd("plan");
  assert.match(p, /with `pending: plan` in `spec\.md`\) first: the create command must not run on a plan that is being revised/);
  assert.match(p, /removing `pending` when the spec has it/);
  assert.doesNotMatch(p, /only a revision in step 1 sets it back to `no`/);
  assert.match(cmd("create"), /If it says `no`, or the feature's `spec\.md` has a `pending` field in its front matter .*, and stop/);
  assert.match(cmd("status"), /\| Plan not approved \| By what waits, .* `pending: enhance` in `spec\.md` → `\{\{CMD:redevkit-enhance\}\}`, .* `pending: plan`, or a plan never approved → `\{\{CMD:redevkit-plan\}\}`/);
});

test("F2/F3: handoffs and reports follow what waits for approval", () => {
  assert.match(cmd("brainstorm"), /After clarify → `\{\{CMD:redevkit-plan\}\}` .*, or `\{\{CMD:redevkit-enhance\}\}` when the spec is still marked `pending: enhance`/);
  const e = cmd("enhance");
  assert.match(e, /The approval covers every enhancement of this feature that waits, .*: present them all/);
  assert.match(e, /then follow them only on the phases step 4 approved/);
  assert.match(e, /Something only the plan can approve waits \(step 2\) → `\{\{CMD:redevkit-plan\}\}` with the feature folder and the change/);
  assert.match(e, /the chain continues with `\{\{CMD:redevkit-plan\}\}` `--auto`, as after the step 2 handoff/);
  assert.match(cmd("status"), /also list the other features whose `spec\.md` front matter has a `pending:` field/);
  assert.match(read(LOOPS), /make it active again with `redevkit-plan` \(G2 applies\), or with `redevkit-enhance` for a lightweight spec marked `pending: enhance`/);
});

test("F2: a change waiting for approval in an Unverified feature never becomes a task without G2", () => {
  const c = phase("converge");
  assert.match(c, /What waits for approval in the analyzed feature, the active one included \(step 3\), with no effect on the outcome/);
  assert.match(c, /A change of the analyzed feature that waits for approval \(its `spec\.md` has a `pending` field; .*\) is not intent yet, .*: carry none of its tasks and record no finding for it, or G2 would be skipped/);
  assert.match(c, /With `pending: enhance` that change is the Enhancement phases with no `\[X\]` task and their sections of the spec; with `pending: plan`, what the later clarifications or the revision changed/);
  assert.match(c, /When you cannot tell whether a gap belongs to the change, it does/);
  const v = cmd("verify");
  assert.match(v, /except for a change of that feature that still waits for approval: it is reported, never carried/);
  assert.match(v, /the changes of any feature in scope that wait for approval \(steps 1 and 2\)/);
  const l = read(LOOPS);
  assert.match(l, /Before the switch, its `spec\.md` must carry the `pending` field/);
  assert.match(l, /the verify covers what was approved and never turns the change into tasks/);
});

test("F5: a bug nobody reproduced is assessed again, never sent to the fix", () => {
  const d = cmd("debug");
  assert.match(d, /\*\*Outcome\*\* `undetermined` and it has no `fix\.md` \(never reproduced\) → continue it at step 2, never at step 3: .* update that `assessment\.md` in place/);
  assert.match(d, /Cannot reproduce \(Outcome `undetermined`\): record what was tried and ask for more information; do not guess a fix\. In `--auto` or a non-interactive run, stop the chain here with the question pending: no fix, no handoff/);
  assert.match(phase("bug-assess"), /An `undetermined` assessment \(§ Outcome\) with new information is updated in place, in the same directory/);
  assert.match(phase("bug-assess"), /Give it one outcome \(§ Outcome\)/);
  assert.match(phase("bug-assess"), /Next phase: `\{\{SKILL:redevkit-bug-fix\}\}` for `code-defect`; none for `undetermined` and for a bug closed at the assessment/);
  assert.match(phase("bug-fix"), /Closed at the assessment \(Outcome `test-defect`, `not-implemented`, `environment` or `invalid`\): stop; there is no code to fix/);
  assert.match(phase("bug-fix"), /Outcome `undetermined`: stop and send the caller back to `\{\{SKILL:redevkit-bug-assess\}\}`/);
});

test("F6: the step 4 audits prove the fix of a bug that an audit reported", () => {
  const e = read(EXECUTION);
  assert.match(e, /or in the step 4 audits when it is one of them: that finding is gone from its output\) and no longer fails; or/);
  assert.match(e, /A reproduction that is an audit waits for step 4, which runs that audit once/);
});

test("F8: every URL table offers the value for a search result cited without opening it", () => {
  assert.match(read(URL_POLICY), /or `search-snippet` for a search result cited without opening it/);
  for (const lang of LANGS) {
    for (const rel of ["assess/intake.md", "assess/research.md", "reports/bug-assessment.md"]) {
      const row = raw(`templates/${lang}/${rel}`).split("\n").filter((l) => /^\|.*allowlisted \/ confirmed-by-user/.test(l));
      assert.equal(row.length, 1, `${lang}/${rel}`);
      assert.match(row[0], /\/ search-snippet/, `${lang}/${rel}`);
    }
  }
  assert.match(read(URL_POLICY), /Applies to every URL and web search of an assessment or a bug report/);
  assert.match(phase("assess-research"), /url-trust-policy\.md` before any web search or fetch/);
});

test("F9/F11: G3 knows the accepted violation everywhere, and no --auto run answers a gate", () => {
  const beyond = /\| G3 \| [^|]*(?:beyond what the user accepted in the plan|a constitution violation the user has not accepted|never a violation the user accepted in the plan)[^|]*\|/;
  for (const c of ["plan", "create", "enhance", "verify", "debug"]) assert.match(cmd(c), beyond, c);
  for (const text of [cmd("debug"), phase("bug-fix")]) assert.match(text, /plan-stage\.md` § Accepted violation/);
  assert.match(cmd("create"), /A task that would violate the constitution stops the run \(G3\), except for what a violation the user accepted in the plan covers/);
  assert.match(cmd("debug"), /A fix that would violate the constitution stops the run \(G3\), except for what a violation the user accepted in the feature's `plan\.md` covers/);
  assert.match(phase("bug-fix"), /a constitution violation stops for the user \(G3\), except for what one the user already accepted in the `plan\.md` of the bug's feature covers/);
  assert.match(phase("bug-fix"), /delegate it with the assessment, the failing test and any accepted violation the fix stays inside/);
  assert.match(cmd("debug"), /this command never accepts a new one/);
  assert.match(read(STAGE), /every violation is fixed or accepted \(§ Accepted violation\), or the run stopped/);
  assert.match(phase("analyze"), /CRITICAL: violates a constitution MUST .* and is not an accepted violation/);
  assert.match(read("templates/en/plan.md"), /Without the date > the user accepted it, the row is still a violation \(gate G3\)\. Never for Test-First/);
  assert.match(read("templates/pt-BR/plan.md"), /Sem a data em que o usuário a aceitou, a linha ainda é uma violação \(gate G3\)\. Nunca para o Test-First/);
  assert.match(read("templates/en/constitution.md"), /treat a MUST violation the user did not accept as CRITICAL/);
  assert.match(read("templates/pt-BR/constitution.md"), /tratam como CRITICAL a violação de um DEVE \(MUST\) que o usuário não aceitou/);
  for (const c of ["brainstorm", "plan", "create", "enhance", "test", "debug", "verify"]) {
    const text = raw(`commands/redevkit-${c}/SKILL.md`);
    const questions = text.slice(text.indexOf("\n## Questions\n"), text.indexOf("\n## Steps\n")).replace(/\s+/g, " ");
    assert.match(questions, c === "plan" ? /, except at gates \(G2, G3, G4\)\./ : /, except at gates[. ]/, c);
  }
  assert.match(cmd("new"), /In `--auto` or non-interactive runs, adopt the recommendation and record it as an assumption, except at G1 and G7, where the run stops and waits for the user/);
  assert.match(cmd("deploy"), /listed separately and confirmed again \(G4\), in any environment/);
});

test("F11: state lines, routes and stops that no test held", () => {
  assert.match(cmd("brainstorm"), /unless the input answers or continues a pending assessment \(2a step 1\) → assess/);
  assert.match(cmd("enhance"), /the `mode: light` that phase writes in the front matter of `spec\.md` tells every later phase so/);
  assert.match(cmd("new"), /Skip this question when `constitution\.md` already exists/);
  assert.match(cmd("new"), /when it does not exist, create it from its template; otherwise refresh its Core lines in place/);
  assert.match(read("memory/redevkit-memanager/references/bootstrap.md"), /Active feature and Last results: the initial values of `\{\{CMD:redevkit-new\}\}` step 9/);
  assert.match(read("memory/redevkit-memanager/references/bootstrap.md"), /when a `constitution\.md` that exists needs no new G1/);
  assert.match(cmd("debug"), /phase `debug` \(only when a feature is active and this run wrote a fix\)/);
  assert.match(cmd("post-quantum"), /Re-audit of an unplanned feature → `\{\{CMD:redevkit-plan\}\}` with its folder/);
  assert.match(read("commands/redevkit-test/references/runner.md"), /`\{paths\}` inside another word .* run it again with `\{paths\}` alone; a command that needs a shell .* → run it as item 3 says/);
  const l = read(LOOPS);
  assert.match(l, /a broken flow or a blocking audit \(defined in the `execution\.md` reference of `redevkit-verify`, § Fix policy\)/);
  assert.match(l, /A feature left unapproved \(never on the line\) is abandoned with the same entry/);
  const v = cmd("verify");
  assert.match(v, /step 6, which also places a finding that names no file/);
  assert.match(v, /the open bugs this run did not prove fixed/);
  assert.match(v, /a blocking audit as \[execution\]\(references\/execution\.md\) § Fix policy defines it\) → `\{\{CMD:redevkit-debug\}\}`/);
  assert.match(cmd("debug"), /only a `converged\+verified` verify of that feature that proves the fix closes it/);
  assert.match(phase("specify"), /The mode and the approval live only in the front matter .*: write no status line in the body/);
  assert.match(phase("tasks"), /If `spec\.md` is missing, or `plan\.md` is missing and the spec is not lightweight, stop/);
  assert.match(phase("route"), /When no plan covers a task, `\{\{SKILL:redevkit-orchestrate\}\}` step 5 asks this phase for them/);
  assert.match(read(STAGE), /For `npm create X` the package to look up is `create-X`, not `X`/);
  for (const [lang, only, own, blocks] of [
    ["en", /the Test, Verify and Debug lines hold only `none`/, /write `\{paths\}`, as a word of its own/, /failed: the test run is FAIL, or the build, a critical flow or a blocking audit fails \(an in-scope high or critical Security Scan finding, or a Lint Check FAIL in in-scope files\)/],
    ["pt-BR", /as linhas Test, Verify e Debug contêm só `none`/, /escreva `\{paths\}`, como uma palavra separada/, /uma auditoria bloqueante falha \(um achado high ou critical do Security Scan no escopo, ou o Lint Check FAIL em arquivos no escopo\)/],
  ]) {
    assert.match(read(`templates/${lang}/memory/active.md`), only);
    assert.match(read(`templates/${lang}/memory/tech.md`), own);
    assert.match(read(`templates/${lang}/reports/verification.md`), blocks);
  }
});

test("PIP-20: the URL policy says how a web search is allowed", () => {
  const p = read(URL_POLICY);
  assert.match(p, /Searching the web with the runtime's search tool is allowed, also in auto/);
  assert.match(p, /The query carries public terms only: never secrets, personal data, internal names/);
  assert.match(p, /Opening a result is a fetch: classify its URL as below, exactly as if the user had supplied it/);
  assert.match(p, /A result on the public-source list opens without asking; any other host is unrecognized/);
  assert.match(p, /Never search through a shell command/);
  assert.doesNotMatch(p, /Fetch only the URL the user supplied/);
  assert.match(phase("assess-research"), /Search the web when the runtime has a search tool, by the rules of the URL Trust Policy › Web search/);
});
