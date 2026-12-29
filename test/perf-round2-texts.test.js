// Round 2 text guards: the ways out of an `invalid` verdict, who runs which test, what a session reads again,
// and where the kit texts send an agent that needs Python.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { cli, read, rm, tmpProject } from "./helpers.js";
import { isKitPath } from "../src/core/manifest.js";
import { KIT_ROOT, loadKit, renderAll } from "../src/core/render.js";
import { validateKit } from "../src/core/validate.js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const flat = (rel) => raw(rel).replace(/\s+/g, " ");
const doc = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8").replace(/\s+/g, " ");

const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]));
/** Every text an agent reads: all the Markdown of the kit but the audits folder itself. */
const kitTexts = () => walk(KIT_ROOT)
  .filter((f) => f.endsWith(".md") && !path.relative(KIT_ROOT, f).split(path.sep).includes("audits"))
  .map((f) => [path.relative(KIT_ROOT, f).split(path.sep).join("/"), fs.readFileSync(f, "utf8").replace(/\s+/g, " ")]);

const LOOPS = "commands/redevkit-test/references/loops.md";
const invalidRule = () => flat(LOOPS).split("## Verdict `invalid`")[1].split("## G5")[0];
/** The texts that used to tell the rule, each in its own words: now they point to the one definition. */
const POINTERS = ["commands/redevkit-debug/SKILL.md", "commands/redevkit-test/SKILL.md", "commands/redevkit-verify/SKILL.md", "commands/redevkit-status/SKILL.md", "commands/redevkit-test/references/classification.md"];

test("R21-F1, R3: the `invalid` verdict is defined once, with a next command for every reason and every answer", () => {
  const rule = invalidRule();
  assert.match(rule, /The single definition; the debug, test, verify and status commands refer here\./);
  assert.match(rule, /The scope's command is `redevkit-test` for `spec` and `redevkit-verify` for `global`\./);
  // Every reason of the verdict: its debug rounds and where it goes. No row ends without a command.
  const reasons = raw(LOOPS).split("| Reason | Debug rounds | Next |")[1].split("\n\n")[0].split("\n").slice(2).map((l) => l.split("|").slice(1, 4).map((c) => c.trim()));
  assert.deepEqual(reasons.map(([reason, rounds]) => [reason.split(":")[0], rounds]), [["Content that waits for approval", "none"], ["Duplicate", "+1"], ["Misuse", "+1"], ["Expected behavior", "+1"]]);
  const next = Object.fromEntries(reasons.map(([reason, , to]) => [reason.split(":")[0], to]));
  assert.match(next["Content that waits for approval"], /^The command its `pending` field names \(`redevkit-specify` › Approval\): only the user approves$/);
  // R4-T1: the branch is the `test.md` of the repeated bug. A fixed bug stays "open" until a verify closes it.
  assert.equal(next.Duplicate, "By the bug it repeats (**Related bug**): without a `test.md`, `redevkit-debug`, which continues it; with one, the scope's command, which runs the tests on its fix");
  assert.doesNotMatch(next.Duplicate, /while that bug is open/);
  for (const lang of ["en", "pt-BR"]) assert.match(raw(`templates/${lang}/reports/bug-assessment.md`), /^- \*\*(Related bug|Bug relacionado)\*\*: `\.redevkit\/bugs\//m, lang);
  assert.match(flat("commands/redevkit-debug/SKILL.md"), /its `test\.md` exists \(any result\) → open a new bug linked to it/);
  assert.equal(next["Expected behavior"], "The question");
  assert.match(rule, /`--auto` stops at every row\./);
  // The three answers. The one that was missing in round 1: the user says that the code is wrong.
  const answers = raw(LOOPS).split("| Answer | Apply | Next |")[1].split("\n\n")[0].split("\n").slice(2).map((l) => l.split("|").slice(1, 4).map((c) => c.trim()));
  assert.deepEqual(answers, [
    ["1. The spec must change", "Nothing", "`redevkit-enhance` (Recommended)"],
    ["2. Only the flow of `quickstart.md` is wrong", "Correct that file as the user says; record the answer", "The scope's command: its test procedure corrects the test"],
    ["3. The code is wrong, and the user says what it must do", "Record the answer", "`redevkit-debug` with the answer as evidence: it fixes, and never judges that failure expected again"],
  ]);
  assert.match(rule, /The command that hears the answer applies it: the debug command, at its question or as its input, or the test procedure, at its step 4\./);
  // R4-T5: the answer that changes the spec is recorded by the command that changes it.
  assert.match(rule, /Answers 2 and 3 are recorded in `spec\.md` › Clarifications, as `redevkit-clarify` step 6 does; answer 1 by `redevkit-enhance`, under Enhancements\./);
  // The commands say only what is their own, and none tells the answers again.
  for (const file of POINTERS) {
    const text = flat(file);
    assert.match(text, /`loops\.md` § Verdict `invalid`/, file);
    assert.doesNotMatch(text, /the spec must change|only the flow of `quickstart\.md` is wrong|the code is wrong|judged expected again/i, file);
  }
  const debug = flat("commands/redevkit-debug/SKILL.md");
  assert.match(debug, /Answer 3 given in this run makes this assessment Verdict `valid`, Outcome `code-defect`, with the answer as evidence, and the run goes on at step 3; given to a later run, it opens a new bug linked to this one \(\*\*Related bug\*\*\)\./);
  const handoff = debug.split("## Handoff").at(-1);
  assert.match(handoff, /- Cannot reproduce \(step 2\) → no handoff; the run ends with the question\./);
  assert.match(handoff, /- `invalid` \(step 2\) → `\{\{CMD:redevkit-status\}\}` outside a loop; inside one, the next command of its row in `loops\.md` § Verdict `invalid`\. `--auto` stops\./);
  // The Portuguese command reference tells the user about the question.
  assert.match(doc("docs/comandos.md"), /pergunta a você se a spec muda \(`redevkit-enhance`\), se só o fluxo do `quickstart\.md` está errado \(ele corrige o arquivo e devolve ao comando do laço\) ou se o código está errado \(você diz o que ele deve fazer, e o debug segue para a correção\)/);
});

test("R31-1: the question stays open until it is answered, however many runs show the failure again", () => {
  const rule = invalidRule();
  // R4-T2: where the question lives, for a session that never saw the debug run: the file, and what closes it.
  assert.match(rule, /The question of a failure is \*\*open\*\* when the newest `\.redevkit\/bugs\/\*\/assessment\.md` that names it \(the test, flow, build or audit\) says `invalid \(expected behavior\)`, and nothing closed it since that file: no entry of `spec\.md` › Clarifications or Enhancements settles the behavior \(the answer\), and every run showed the failure again \(none where the test passed, or failed another way\)\./);
  // The reason is in the file because the debug command writes it there.
  assert.match(rule, /The debug command writes the reason on the Verdict line \(\*\*Veredito\*\*\) of `assessment\.md`, as in `invalid \(duplicate\)`\. By that reason:/);
  for (const [lang, label] of [["en", "Verdict"], ["pt-BR", "Veredito"]]) assert.match(raw(`templates/${lang}/reports/bug-assessment.md`), new RegExp(`^- \\*\\*${label}\\*\\*: \\[valid \\| likely-valid \\| invalid \\(expected behavior\\) \\| invalid \\(duplicate\\) \\| invalid \\(misuse\\)\\]$`, "m"), lang);
  // A run that shows it again is not what ends it (round 2: "a newer run ends the question").
  assert.doesNotMatch(flat(LOOPS) + flat("commands/redevkit-test/references/classification.md"), /a newer run ends|names the run before this one/);
  // Nothing sends it to the debug command meanwhile: not the test procedure, not the verify, not the debug command itself.
  assert.match(rule, /While it is open, a run that shows the failure again leaves it with the user and never with the debug command: the test procedure keeps the test `test-defect` and asks again, the verify command names the question instead of a handoff for a flow, a build or an audit \(no counter changes\), and the debug command, called with no answer, asks again and stops, with no assessment and no round\./);
  const pre = flat("commands/redevkit-debug/SKILL.md").split("## Preconditions")[1].split("## Memory phase 1")[0];
  assert.match(pre, /- No open question: when a `\.redevkit\/bugs\/\*\/assessment\.md` that names the failure says `invalid`, read `loops\.md` § Verdict `invalid`\. A failure whose question is open is taken only with the user's answer, applied as that section says\. Without it, ask the question again and stop: no assessment, no debug round\./);
  const classification = flat("commands/redevkit-test/references/classification.md");
  assert.match(classification, /whose question is open \(`loops\.md` § Verdict `invalid`: the newest `\.redevkit\/bugs\/\*\/assessment\.md` that names it says `invalid \(expected behavior\)`\): it stays `test-defect`, you ask that question, and the answer is applied as that section says\./);
  assert.match(classification, /Any other `invalid` assessment asks nothing here: the table decides\./);
  // The verify finds it the same way: its handoff and its --auto stops name the open question (R4-T4).
  const verify = flat("commands/redevkit-verify/SKILL.md").split("## Handoff").at(-1);
  assert.match(verify, /stop on `environment`, on `test-defect` and when only blocked tasks remain with no `product-defect` beside them, and on an open question\./);
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /In that same message read, each once: \[execution\]\(references\/execution\.md\) and, in `\{\{SKILLDIR:redevkit-test\}\}\/references\/`, `loops\.md`/);
  // In --auto nobody answers it for the user, in the test procedure either.
  assert.match(flat("commands/redevkit-test/references/classification.md"), /In `--auto` or a non-interactive run you never answer this question yourself[^.]*: the failure stays `test-defect`, nothing is written to Clarifications, and the run stops as the handoff says\. The same holds for a failure whose question is open/);
});

test("R31-2: after the answer, the next command is the one the answer names, in the three handoffs", () => {
  const test_ = flat("commands/redevkit-test/SKILL.md").split("## Handoff").at(-1);
  assert.match(test_, /once answered, run `\{\{CMD:redevkit-test\}\}` again\. For the question of `loops\.md` § Verdict `invalid`, the answer names the next command\./);
  const verify = flat("commands/redevkit-verify/SKILL.md").split("## Handoff").at(-1);
  const open = "- a failure whose question is open (`loops.md` § Verdict `invalid`) → no command: its answer names the next one;";
  assert.ok(verify.includes(open));
  // First match wins: the open question comes before the plain test-defect line and before the debug command.
  assert.ok(verify.indexOf("class is `environment` → no command") < verify.indexOf(open));
  assert.ok(verify.indexOf(open) < verify.indexOf("`test-defect` left → no command"));
  assert.ok(verify.indexOf(open) < verify.indexOf("→ `{{CMD:redevkit-debug}}` with the failing evidence"));
  const row = raw("commands/redevkit-status/SKILL.md").split("\n").find((l) => l.startsWith("| Latest test on the current code is `FAIL` with `test-defect` left"));
  assert.match(row, /Answer the question it names \(a spec decision, or how to test a scenario still `MISSING`; for the one of `loops\.md` § Verdict `invalid`, the answer names the next command\), then the command that runs that test again/);
});

test("R31-4: no reason of the verdict sends the status back to the debug command for the same red run", () => {
  const table = raw("commands/redevkit-status/SKILL.md").split("| Fact | Next |")[1];
  const row = table.split("\n").find((l) => l.includes("**Outcome**"));
  // Every `invalid`, not only "expected behavior": a misuse and a duplicate have a row too.
  assert.match(row, /\*\*Outcome\*\* `test-defect` or `environment`, or `invalid`, or `undetermined` \(it did not reproduce\)/);
  assert.doesNotMatch(row, /the behavior was judged expected/);
  assert.match(row, /`invalid` → the next command of its reason in `loops\.md` § Verdict `invalid`; for expected behavior, the question while it is open \(its answer names the next command\), never the debug command without that answer\. Then, and for the other outcomes, the command that runs that test again/);
  const failed = table.split("\n").find((l) => l.startsWith("| Latest verify is `failed`"));
  assert.match(failed, /when it ended `invalid`, as the row above says\) \|$/);
  assert.ok(table.indexOf(row) < table.indexOf(failed));
  // And the row of a misuse leads to the command that runs the suite, never to the status or the debug command.
  const misuse = raw(LOOPS).split("\n").find((l) => l.startsWith("| Misuse |"));
  assert.match(misuse, /^\| Misuse \| \+1 \| Explain the right use, then the scope's command\. A test that misuses the product is not this row but a wrong test \(Outcome `test-defect`\), and a flow of `quickstart\.md` that does is the next row \|$/);
  assert.doesNotMatch(misuse, /redevkit-status|redevkit-debug/);
  assert.doesNotMatch(flat("commands/redevkit-debug/SKILL.md"), /\*\*Misuse\*\*: explain the right use and suggest/);
});

test("R31-5, R31-6: one debug round for one judged failure, and none for content that waits for approval", () => {
  const rule = invalidRule();
  assert.match(rule, /A debug run that takes the answer as its input, with no test or verify run since that `invalid` run, adds no debug round: the red run was counted\./);
  // R4-T3: the answer "the code is wrong", heard by the test procedure, makes a red run of its own, which the debug command counts.
  assert.match(flat("commands/redevkit-test/references/classification.md"), /Answer 3 makes it a `product-defect`; with answers 1 and 2 it stays `test-defect` \(2: you correct the test\)\./);
  assert.match(flat(LOOPS), /`redevkit-test` writes `spec` when its run is `FAIL` by a `product-defect`/);
  assert.match(flat("commands/redevkit-test/references/classification.md"), /code that contradicts it is a `product-defect` that goes to the debug command with the answer as evidence/);
  assert.match(rule, /\| Content that waits for approval \| none \|/);
  // The two cycles and the memory phase of the debug command take the numbers from there.
  assert.equal(flat(LOOPS).split("A debug run that ends `invalid` inside the loop adds what § Verdict `invalid` says.").length, 3);
  const memory = flat("commands/redevkit-debug/SKILL.md").split("## Memory phase 3")[1].split("## Evidence rule")[0];
  assert.match(memory, /and when it ends `invalid` inside it \(Test cycle for `spec`, Correction cycle for `global`; never 2 for one run; rules in `loops\.md`, with the runs that add none in its § Verdict `invalid`;/);
  assert.match(flat("commands/redevkit-debug/SKILL.md"), /is not a bug: no assessment, no fix, no `- Debug:` line and no debug round\./);
});

test("R21-S4: the status does not send to the debug a failure that the debug judged not built, behind blocked tasks", () => {
  const blocked = raw("commands/redevkit-status/SKILL.md").split("\n").find((l) => l.startsWith("| Only blocked `[!]` tasks"));
  assert.match(blocked, /`\{\{CMD:redevkit-debug\}\}` for it, unless the debug command already judged it `not-implemented` \(the `assessment\.md` of its bug says so and names that run: it waits for those tasks too\) or a row below names another way \|$/);
  // What the debug command leaves in that case is what the status reads.
  assert.match(flat("commands/redevkit-debug/SKILL.md"), /record it on the \*\*Outcome\*\* line of `assessment\.md` as `test-defect`, `not-implemented` or `environment`/);
  assert.match(flat("commands/redevkit-debug/SKILL.md"), /when only blocked `\[!\]` tasks cover it, name them and what each needs, and stop \(do not hand off to `redevkit-create`, even in `--auto`\)/);
});

test("R21-F2, R23-1: the writer runs only its own tests, never a browser test; the coordinator runs the set", () => {
  const engineer = flat("personas/test-engineer.md");
  assert.match(engineer, /starting from the table your brief gives \(a complete table: map nothing again\), and write the missing ones\. Run only the tests you wrote or changed \(the `test_runner\.py` audit when Python is found, otherwise the test command of `Project rules` or `tech\.md`\), and never a browser test: list those, as in Red above\. The coordinator runs the spec test set \(that command's step 3\), and the verify command the whole suite\./);
  assert.doesNotMatch(engineer, /then run the spec test set/);
  assert.match(engineer, /So are browser tests: list them \(`playwright test --list`\), do not run them; the coordinator makes their one red run\./);
  const qa = flat("personas/qa-automation-engineer.md");
  assert.match(qa, /\*\*Browser tests you write or correct\*\* for a test-first task or for `\{\{CMD:redevkit-test\}\}`: list them \(`playwright test --list`, or the tool's equivalent\) and do not run them; the coordinator makes their one run\. Run a browser suite only when your brief asks for the run \(a flow walk of the verify command, an unstable test to hunt\)\./);
  // The verify still delegates the flow walk, which is a run the brief asks for.
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /Delegate browser flows when needed: \{\{DELEGATE:qa-automation-engineer\}\}\./);
});

test("R21-F3: the reuse rule of the verify reads as before the performance pass", () => {
  const step1 = flat("commands/redevkit-verify/SKILL.md").split("### 1. Whole suite")[1].split("### 2. Converge")[0];
  assert.match(step1, /Only a `global` verdict is reused as it stands\. A `spec \(full suite\)` run never judged the failures outside the spec, so when its \*\*Outside the spec\*\* lists a failure the test procedure runs and classifies them by the global rules\./);
  assert.doesNotMatch(step1, /as it stands: in a `spec \(full suite\)` run, when/);
});

test("R21-F4: the missing tests are written by the two personas, named, also after an inline mapping", () => {
  const step2 = flat("commands/redevkit-test/SKILL.md").split("### 2. Generate the missing tests")[1].split("### 3. Run the tests")[0];
  assert.match(step2, /You mapped: delegate the writing as in step 1, `test-engineer` for the tests of a user story, `qa-automation-engineer` for flows that cross stories\./);
  // R31-7: a persona that mapped is not started a second time for the writing.
  assert.match(step2, /A persona that mapped writes its missing tests in that same brief, never in a second subagent\./);
  assert.doesNotMatch(step2, /The personas of step 1|also when you mapped/);
  // Step 1 is where the delegation form of each persona is.
  const step1 = flat("commands/redevkit-test/SKILL.md").split("### 1. Map scenarios to tests")[1].split("### 2.")[0];
  for (const persona of ["test-engineer", "qa-automation-engineer"]) assert.ok(step1.includes(`{{DELEGATE:${persona}}}`), persona);
});

test("R21-F6: a reference this session already read is not read again, unless a compaction dropped it", () => {
  const phase1 = (name) => flat(`commands/redevkit-${name}/SKILL.md`).split("## Memory phase 1")[1].split("## Questions")[0];
  assert.match(phase1("test"), /only when step 4 asks for it\. Skip one this session already read, unless compacted since\. Print/);
  assert.match(phase1("verify"), /`loops\.md` and `code-state\.md` \(skip one this session already read, unless compacted since\)\. Print/);
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /Read `\{\{SKILLDIR:redevkit-test\}\}\/SKILL\.md` and its `references\/runner\.md` in one message \(same skip\) and execute its steps 1–6 in the \*\*global scope\*\* \(not its memory phases, handoff or `--auto` continuation;/);
  // The runner stays a file of its own (the size the SKILL.md keeps after a compaction).
  assert.ok(fs.existsSync(path.join(KIT_ROOT, "commands/redevkit-test/references/runner.md")));
});

test("R21-F7, E2: the AGENTS block stops only when no task can run, and gives the main session the shell rule", () => {
  const block = flat("context/AGENTS.block.md");
  assert.match(block, /\(bug → debug; unbuilt → create; environment, user test-defect question or only blocked tasks left → stop\)/);
  assert.doesNotMatch(block, /or blocked task → stop/);
  assert.match(block, /- Shell: one plain command per call: no loops or `\$variables` \(they stop at a permission prompt\), no `cd` to project root \(already there\), no `git -C`, no `echo \$\?` \(failures show exit code\), no full path of `python` \(an allowed command then needs approval\)\. A command that a skill or `tech\.md` gives runs as written\. Read several files in one message, with the file tool when there is one\./);
  // R31-3: the rule does not forbid what the kit itself tells to run (the preview start, a test command with a pipe).
  assert.match(flat("phases/redevkit-orchestrate/references/briefs.md"), /A command that `tech\.md` or a skill gives runs as written/);
  // A runtime without a file tool reads by shell: the rule must not forbid that.
  assert.doesNotMatch(block, /never read files (with|by|through) the shell|only with the file tool/i);
  const { blocks } = validateKit({ kit: loadKit(KIT_ROOT), kitRoot: KIT_ROOT });
  for (const [k, b] of Object.entries(blocks)) assert.ok(b.bytes <= 8192, `${k} is ${b.bytes} B`);
  // The same rule the subagents get in their brief.
  assert.match(flat("phases/redevkit-orchestrate/references/briefs.md"), /One plain command per shell call: .* loops, .* read files with the file tool, several in one message/);
});

test("R23-2: the Portuguese docs describe the inline work, the reuse of the table and the same scenarios", () => {
  const comandos = doc("docs/comandos.md");
  assert.match(comandos, /Com até 15 arquivos de código e de teste \(sem contar os de terceiros e os gerados\), a sessão principal faz a descoberta ela mesma, lendo os arquivos numa só mensagem e pelas mesmas regras; acima disso, delega em paralelo a `explorer-agent` e `code-archaeologist`/);
  assert.match(comandos, /Com até 15 arquivos de código e de teste na área, a sessão principal faz a análise ela mesma, pelas listas de dependências e de riscos do `code-archaeologist`; acima disso, delega a ele/);
  assert.match(comandos, /Com até 15 arquivos de código e de teste para ler, a sessão principal faz o mapeamento ela mesma; escrever testes é sempre das personas\. Quem escreve um teste de navegador só o lista/);
  assert.match(comandos, /que parte da tabela da última execução desta feature \(ficam as linhas do mesmo cenário e do mesmo teste; só o resto é mapeado de novo, e sem nada a mapear ninguém é delegado\)/);
  assert.match(comandos, /Sobre o mesmo código e os mesmos cenários \(a tabela de cobertura daquela execução ainda descreve a spec: todo ID de cenário de `spec\.md` e `quickstart\.md` tem linha, nenhuma com texto mais novo\)/);
  assert.match(comandos, /Depois de um `PASS` do test sobre este código e os mesmos cenários, o procedimento não mapeia nem delega nada: vai direto à suíte inteira/);
  assert.match(doc("docs/metodo.md"), /\(o mesmo Tree fingerprint\) e os mesmos cenários \(a tabela de cobertura dela ainda descreve a spec: todo ID de cenário tem linha, nenhuma com texto mais novo\), ela é reaproveitada/);
  // The number is the one of the kit.
  for (const [, n] of comandos.matchAll(/Com até (\d+) arquivos de código e de teste/g)) assert.equal(n, "15");
  assert.match(flat("phases/redevkit-route/SKILL.md"), /\*\*At most 15:\*\* the main session does the work itself/);
  // The git entries of the allowlist, with the one added in 2.4.0.
  const aceite = doc("docs/aceite.md").split("O teste PIP-16 fixa a lista exata de entradas git da allowlist")[1].split("#### Decisões da terceira rodada")[0];
  const { allow } = JSON.parse(raw("runtime/claude-allow.json"));
  const git = [...new Set(allow.filter((e) => /^\w+\(git\b/.test(e)).map((e) => e.replace(/^\w+\((.*?)(?: \*)?\)$/, "$1")))];
  assert.deepEqual(git, ["git status", "git rev-parse", "git branch --show-current", "git check-ignore"]);
  for (const command of git) assert.ok(aceite.includes(`\`${command}\``), command);
  assert.match(aceite, /Desde a 2\.4\.0 a lista tem quatro comandos, cada um para o Bash e para o PowerShell/);
});

test("E1: an agent that needs Python reads a small file, and every citation of it resolves to a shipped file", () => {
  const file = raw("audits/interpreter.md");
  assert.ok(Buffer.byteLength(file, "utf8") < 2048, `interpreter.md is ${Buffer.byteLength(file, "utf8")} B`);
  // The protocol moved whole: the four steps and how an agent runs the candidates.
  const text = file.replace(/\s+/g, " ");
  for (const re of [
    /1\. Try the candidates in this order: `python`, then `py -3` \(Windows only\), then `python3`\./,
    /2\. Validate each candidate by \*\*executing\*\* `<candidate> --version` with its output captured and a timeout of about 10 seconds\./,
    /prints `Python 3\.<minor>` with a minor version of 9 or more/,
    /the Microsoft Store stub .* so a timeout counts as a failure\./,
    /3\. Use the first candidate that succeeds for every audit in the session, by that name and never by its full path: the permissions of the kit name `python` and `python3`\./,
    /4\. If no candidate succeeds, every audit is `SKIPPED \(no Python\)`\. Say so in the report and fall back to the project's own build, test and lint commands recorded in `\.redevkit\/memory\/tech\.md`\./,
    /An agent runs each candidate as a command of its own \(`python --version`, then the next one\): a loop stops at a permission prompt\./,
  ]) assert.match(text, re);
  // The README keeps the heading, a link and the two snippets for a script, and says the protocol once only.
  const section = raw("audits/README.md").split("## Interpreter detection protocol")[1].split("\n## ")[0];
  assert.match(section, /\[interpreter\.md\]\(interpreter\.md\)/);
  assert.match(section, /```bash\n[^]*?for candidate in python "py -3" python3; do[^]*?```/);
  assert.match(section, /```powershell\n[^]*?foreach \(\$candidate in @\('python', 'py -3', 'python3'\)\)[^]*?```/);
  assert.doesNotMatch(raw("audits/README.md"), /Try the candidates in this order/);
  // It is installed with the audits, for each target and language, as a file the CLI manages.
  for (const target of ["claude", "codex"]) {
    for (const lang of ["en", "pt-BR"]) {
      const { files } = renderAll({ targets: [target], lang });
      assert.equal(String(files.get(".redevkit/audits/interpreter.md")).replace(/\r\n/g, "\n"), file, `${target} ${lang}`);
    }
  }
  assert.equal(isKitPath(".redevkit/audits/interpreter.md"), true);
  // A real install writes it, lists it in the manifest, and every skill it installs cites a file that is there.
  const dir = tmpProject();
  try {
    assert.equal(cli(["init", "--yes", "--target", "both", "--lang", "en"], dir).status, 0);
    assert.equal(read(dir, ".redevkit/audits/interpreter.md").replace(/\r\n/g, "\n"), file);
    assert.ok(".redevkit/audits/interpreter.md" in JSON.parse(read(dir, ".redevkit/manifest.json")).files);
    for (const skill of [".claude/skills/redevkit-post-quantum/SKILL.md", ".agents/skills/redevkit-post-quantum/SKILL.md"]) {
      assert.match(read(dir, skill), /A Python interpreter per `\.redevkit\/audits\/interpreter\.md`\./, skill);
    }
    const doctor = cli(["doctor", "--json"], dir);
    assert.deepEqual(JSON.parse(doctor.stdout).issues.filter((i) => i.level === "error"), [], doctor.stdout);
  } finally {
    rm(dir);
  }

  const texts = kitTexts();
  assert.ok(texts.length > 150, `only ${texts.length} texts read`);
  const shipped = new Set(fs.readdirSync(path.join(KIT_ROOT, "audits")));
  let interpreter = 0;
  for (const [rel, body] of texts) {
    // Every file of the audits folder that a text names is in the package.
    for (const [, name] of body.matchAll(/\.redevkit\/audits\/([\w-]+\.(?:md|py|toml))\b/g)) assert.ok(shipped.has(name), `${rel}: .redevkit/audits/${name}`);
    // Whoever says how the interpreter is found says where: the small file.
    for (const [sentence, target] of body.matchAll(/interpreter (?:detected per|found as|per|as) `([^`]+)`/g)) {
      assert.equal(target, ".redevkit/audits/interpreter.md", `${rel}: ${sentence}`);
      interpreter += 1;
    }
    assert.doesNotMatch(body, /README\.md` › Interpreter|Interpreter detection protocol/, rel);
    // The README is long (about 96 KB): a text that sends there names what to look for and says to read only that.
    for (const m of body.matchAll(/`\.redevkit\/audits\/README\.md`(.{0,120})/g)) {
      assert.match(m[1], /^ › [A-Z][^:]*: search that heading and read only that section[).]|^ search "[^"]+" and read only that paragraph/, `${rel}: …README.md\`${m[1]}`);
    }
    assert.doesNotMatch(body, /(?:follow|per|see|in) the (?:audits )?README\b/i, rel);
  }
  assert.ok(interpreter >= 15, `only ${interpreter} citations of the interpreter file found`);
  // The sections the citations name exist in the README.
  const readme = raw("audits/README.md");
  for (const [rel, body] of texts) {
    for (const [, heading] of body.matchAll(/`\.redevkit\/audits\/README\.md` › ([^:]+):/g)) assert.match(readme, new RegExp(`^#{2,3} ${heading.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`, "m"), `${rel}: ${heading}`);
    for (const [, title] of body.matchAll(/`\.redevkit\/audits\/README\.md` search "([^"]+)"/g)) assert.ok(readme.includes(`**${title}.**`), `${rel}: ${title}`);
  }
});
