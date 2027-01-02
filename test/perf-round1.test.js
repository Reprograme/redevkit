// Round 1 performance, compaction-budget, catalog-budget, and pipeline-reuse guards.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT, loadKit } from "../src/core/render.js";
import { validateKit } from "../src/core/validate.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const lfBytes = (rel) => Buffer.byteLength(raw(rel), "utf8");
const flat = (rel) => raw(rel).replace(/\s+/g, " ");

test("hot command skills fit under the post-compaction budget", () => {
  // Claude Code keeps about 5,000 tokens of a skill after a compaction: what every step needs must fit there.
  for (const name of ["test", "verify", "post-quantum"]) {
    const bytes = lfBytes(`commands/redevkit-${name}/SKILL.md`);
    assert.ok(bytes <= 16500, `redevkit-${name}/SKILL.md is ${bytes} B (expected <= 16500)`);
  }
  // A reference that every run reads costs a Read more than the same text inline: only the conditional ones stay apart.
  for (const gone of ["commands/redevkit-post-quantum/references/spec-brief.md", "commands/redevkit-verify/references/report.md"]) {
    assert.equal(fs.existsSync(path.join(KIT_ROOT, gone)), false, gone);
  }
  assert.match(flat("commands/redevkit-test/SKILL.md"), /In that same message read, each once, what every run needs: \[runner\]\(references\/runner\.md\), \[code-state\]\(references\/code-state\.md\) and \[loops\]\(references\/loops\.md\); \[classification\]\(references\/classification\.md\) only when step 4 asks for it/);
  assert.match(flat("commands/redevkit-test/SKILL.md"), /With a failure, a scenario still `MISSING` or something that could not be automated, read `classification\.md` first; a run with none of them never opens it/);
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /In that same message read, each once: \[execution\]\(references\/execution\.md\) and, in `\{\{SKILLDIR:redevkit-test\}\}\/references\/`, `loops\.md` and `code-state\.md`/);
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /Read `\{\{SKILLDIR:redevkit-test\}\}\/SKILL\.md` and its `references\/runner\.md` in one message/);
  // What a green run needs of the conditional reference is in the SKILL.md itself.
  const skipped = flat("commands/redevkit-test/SKILL.md").split("A scenario that cannot be automated at all")[1].split("## Gates that apply")[0];
  assert.match(skipped, /is `SKIPPED \(needs a person\)`: listed under \*\*Not verified\*\*, it does not make the run FAIL and is never `PASS`; the handoff names the manual checks left/);
  assert.match(skipped, /is `SKIPPED \(tool missing: <tool>\)`, under \*\*Not verified\*\* with the install command: never `PASS`, never a failure, and only with evidence of absence \(the command tried and its output\)/);
  assert.match(skipped, /A tool that is installed and errors, or a browser that launches and fails, is a failure \(step 4\)/);
  assert.match(skipped, /The suite itself is not a scenario: when it cannot run or finish it stays an `environment` failure/);
});

test("AGENTS.md block fits in every rendering, says why a handoff names its command and forbids cd to project root", () => {
  const kit = loadKit(KIT_ROOT);
  const { blocks, budgets, issues } = validateKit({ kit, kitRoot: KIT_ROOT });
  assert.deepEqual(issues.filter((i) => i.level === "error"), []);
  assert.equal(Object.keys(blocks).length, 7, "every set of the three targets");
  for (const [k, b] of Object.entries(blocks)) {
    assert.ok(b.bytes <= 8192, `${k} is ${b.bytes}B (expected <= 8192B)`);
  }
  assert.match(flat("context/AGENTS.block.md"), /Every command ends with a handoff: the next command and why\./);
  assert.match(flat("context/AGENTS.block.md"), /no `cd` to project root \(already there\), no `git -C`, no `echo \$\?`/);
  assert.match(raw("context/AGENTS.block.md"), /no `cd` to project root/);
  assert.equal(budgets.claude.withinCombinedSoftLimit, true, `claude combined=${budgets.claude.combined}`);
  assert.equal(budgets.codex.withinCombinedSoftLimit, true, `codex combined=${budgets.codex.combined}`);
});

test("R5-F1: a skill whose name does not say when to use it says so in its description, inside the listing budget", () => {
  const kit = loadKit(KIT_ROOT);
  const when = {
    "clean-code": /for any code you write or edit/,
    "lint-and-validate": /after code changes, before calling work done/,
    "nextjs-react-expert": /for writing React\/Next\.js code/,
    "seo-fundamentals": /when building public web pages/,
    "tdd-workflow": /the default when implementing features or fixes/,
    "systematic-debugging": /for any bug or failure/,
    "frontend-design": /for building web pages or UI/,
    "mobile-design": /before building any mobile screen/,
    "design-spec": /before building or changing any UI/,
    "performance-profiling": /when something is slow/,
    "batch-operations": /renames, bulk edits and migrations/,
    "app-builder": /when planning or scaffolding a new app/,
    "architecture": /System design and comparing approaches/,
    "database-design": /Design or change a data model/,
    "i18n-localization": /Add or audit i18n/,
    // These two run only on request.
    "skillify": /, when asked\.$/,
    "simplify-code": /Use on request\.$/,
  };
  for (const [dir, re] of Object.entries(when)) assert.match(kit.skills.find((s) => s.dir === dir).data.description, re, dir);
  // Descriptions plus names: under the 8,000 characters Claude Code falls back to for the whole listing.
  const { budgets } = validateKit({ kit, kitRoot: KIT_ROOT });
  for (const [target, b] of Object.entries(budgets)) {
    assert.equal(b.combined, b.total + b.names, target);
    // Antigravity has a budget in tokens, much larger (test/r17-render.test.js).
    if (target !== "antigravity") assert.ok(b.combined <= 7900, `${target}: descriptions + names = ${b.combined} (expected <= 7900)`);
  }
});

test("R5: the short Claude pointer of a persona names a subagent that the Agent tool lists with its own description", async () => {
  const { renderAll } = await import("../src/core/render.js");
  const files = renderAll({ targets: ["claude"], lang: "en" }).perTarget.claude;
  const field = (text, key) => new RegExp(`^${key}: (.*)$`, "m").exec(text.split("\n---")[0])?.[1];
  const pointers = [...files].filter(([rel, text]) => /^\.claude\/skills\/[^/]+\/SKILL\.md$/.test(rel) && /^Delegate to /.test(field(text, "description") ?? ""));
  assert.equal(pointers.length, loadKit(KIT_ROOT).personas.length - 1, "every persona but the orchestrator");
  for (const [rel, text] of pointers) {
    const name = field(text, "name");
    assert.equal(field(text, "description"), `Delegate to ${name}.`, rel);
    // What makes the name enough: the same name in the Agent tool, with what the persona does and when to use it.
    const agent = files.get(`.claude/agents/${name}.md`);
    assert.equal(field(agent, "name"), name, rel);
    assert.match(field(agent, "description"), / Use (for|to|only when) /, name);
    // And the body of the pointer says how to delegate and what to do when that is not possible.
    assert.ok(text.includes(`use the Agent tool with \`subagent_type: "${name}"\``), rel);
    assert.ok(text.includes(`.claude/agents/${name}.md\`. If you cannot delegate, read`), rel);
  }
});

test("pipeline reuse and loop-safety rules are in place", () => {
  assert.match(flat("commands/redevkit-enhance/SKILL.md"), /redevkit-implement` step 8 already ran a check/);
  assert.match(flat("commands/redevkit-debug/SKILL.md"), /when only blocked `\[!\]` tasks cover it, name them and what each needs, and stop/);
  assert.match(flat("commands/redevkit-test/references/loops.md"), /only failure classes are `environment` or `test-defect`/);
});

test("R1-F4, R6-F3, R6-F5: a scenario table is reused by a rule that can be checked, in the verify and inside the spec loop", () => {
  const state = flat("commands/redevkit-test/references/code-state.md").split("## Scenario table of an earlier run")[1].split("## Deploy reference run")[0];
  // The scenarios: IDs against rows, and dated text against the day of the run.
  assert.match(state, /\*\*Same scenario\.\*\* Its ID is still in `spec\.md` or `quickstart\.md`, and its text is not newer than the run: no `### Session` under Clarifications, no subsection under Enhancements and no `Enhancement` phase of `tasks\.md` dated after the day of the run touches it/);
  assert.match(state, /With one dated on that same day \(the date has no time\), or a text with no date at all, compare the wording of the row with the scenario as it reads now/);
  assert.match(state, /The table \*\*still describes the spec\*\* when every scenario ID of `spec\.md` and `quickstart\.md` has a row and every row is the same scenario/);
  // The tests: the fingerprint when it is the same, otherwise what the records and the file itself say.
  assert.match(state, /\*\*Same test\.\*\* The row is `PASS`, or `FAIL` by a `product-defect`; the test file and the test name still exist; and the file did not change since the run/);
  // R21-F5: a fix older than the run does not make the row unkeepable for ever.
  assert.match(state, /no `fix\.md` of a bug of this feature written after the run \(\*\*Fixed\*\*, or \*\*Corrigido em\*\* in pt-BR, on the day of the run or later\) and no later run .* names it as changed, and its modification time is earlier than the date and time of the run/);
  assert.match(state, /a row you cannot prove is mapped again/);
  assert.match(state, /The assertions of a new or changed test are always judged: a kept row saves the reading, never the run/);
  assert.match(state, /`SKIPPED \(waiting for approval\)` is kept only while all of it still waits/);
  // The test command starts from the last table, and maps only what is left.
  const map = flat("commands/redevkit-test/SKILL.md").split("### 1. Map scenarios to tests")[1].split("### 2.")[0];
  assert.match(map, /\*\*Start from the last table\.\*\* When `test-report\.md` has a run of this feature, keep the rows that `code-state\.md` § Scenario table of an earlier run lets you keep .* and map only the rest\. Nothing left: no delegation\./);
  // The verify: one condition for the whole run, no second rule beside the reuse table, and the step of the right command.
  const step1 = flat("commands/redevkit-verify/SKILL.md").split("### 1. Whole suite")[1].split("### 2. Converge")[0];
  assert.match(step1, /\| Latest whole-suite run \| Same code state and scenarios as now \| Action \|/);
  assert.match(step1, /A `PASS` counts as the same scenarios only while its coverage table still describes the spec \(`code-state\.md` § Scenario table of an earlier run: every scenario ID of `spec\.md` and `quickstart\.md` has a row, none with a newer text\)/);
  assert.match(step1, /Its step 1 starts from the table of the latest run: after a test `PASS` on this code and the same scenarios it maps nothing, delegates to nobody and goes on at step 3 of redevkit-test\./);
  assert.doesNotMatch(step1, /Scenario-table reuse|jump to step 3 \(|new or changed scenarios/);
});

test("R6-F1: an in-scope finding that makes its audit FAIL becomes a task or failed, as before the performance pass", () => {
  const step4 = flat("commands/redevkit-verify/SKILL.md").split("### 4. Audit")[1].split("### 5. Report")[0];
  assert.match(step4, /Triage the findings by file \(same reference, step 6, which also places a finding that names no file\)/);
  assert.match(step4, /Baseline and out-of-scope findings never become tasks or `failed`\. In scope, the findings that make their audit `FAIL` do; the rest are advisory and become tasks only in the first convergence round \(same reference, § Fix policy\)/);
  assert.doesNotMatch(step4, /Blocking failures fail the run/);
});

test("R6-F2: a bug judged invalid inside a loop has a way out that is not the debug command", () => {
  const debug = flat("commands/redevkit-debug/SKILL.md");
  assert.match(debug, /Outside a loop \(Failing scope `none`, another feature or no line\) suggest `\{\{CMD:redevkit-status\}\}`\. Inside one \(Failing scope `spec` or `global`\) the failure that sent this run is still red, and this command is not its way out/);
  // Since round 3 the rule is told once, in loops.md, and the commands point to it.
  assert.match(debug, /this command is not its way out: read `loops\.md` § Verdict `invalid` and follow the row of the reason \(debug rounds, next command, the question for expected behavior\)/);
  assert.match(debug, /and when it ends `invalid` inside it \(Test cycle for `spec`, Correction cycle for `global`/);
  const loops = flat("commands/redevkit-test/references/loops.md");
  const rule = loops.split("## Verdict `invalid`")[1].split("## G5")[0];
  // It counts a debug round, so a failure that is judged expected again and again is bounded as well.
  assert.match(rule, /\| Expected behavior: the code does what was meant, and the test or the flow follows the spec \| \+1 \| The question \|/);
  assert.match(rule, /\*\*The question:\*\* the text of `spec\.md` or `quickstart\.md` is wrong, or that judgment is; which\? Only the user answers it, never an adopted recommendation: in `--auto` or a non-interactive run it stays pending\./);
  assert.match(rule, /\| 1\. The spec must change \| Nothing \| `redevkit-enhance` \(Recommended\) \|/);
  assert.match(rule, /\| 2\. Only the flow of `quickstart\.md` is wrong \| Correct that file as the user says; record the answer \| The scope's command: its test procedure corrects the test \|/);
  assert.equal(loops.split("A debug run that ends `invalid` inside the loop adds what § Verdict `invalid` says.").length, 3, "once for each cycle");
  // The test procedure never sends that failure to the debug again, and the status names the exit before the rows that send to debug.
  assert.match(flat("commands/redevkit-test/references/classification.md"), /The same holds for a failure whose question is open \(`loops\.md` § Verdict `invalid`: the newest `\.redevkit\/bugs\/\*\/assessment\.md` that names it says `invalid \(expected behavior\)`\): it stays `test-defect`, you ask that question, and the answer is applied as that section says\./);
  const table = raw("commands/redevkit-status/SKILL.md").split("| Fact | Next |")[1];
  const row = table.split("\n").find((l) => l.includes("**Outcome**"));
  assert.match(row, /\*\*Outcome\*\* `test-defect` or `environment`, or `invalid`, or `undetermined` \(it did not reproduce\)/);
  assert.match(row, /`invalid` → the next command of its reason in `loops\.md` § Verdict `invalid`; for expected behavior, the question while it is open \(its answer names the next command\), never the debug command without that answer\./);
  assert.ok(table.indexOf(row) < table.indexOf("| Latest verify is `failed`"));
  assert.ok(table.indexOf(row) < table.indexOf("`product-defect` → `{{CMD:redevkit-debug}}`"));
});

test("R6-F6: a product defect does not wait for tasks that are blocked", () => {
  const test_ = flat("commands/redevkit-test/SKILL.md").split("## Handoff").at(-1);
  assert.match(test_, /When only blocked `\[!\]` tasks cover it, name them and what each needs; .* A `product-defect` left beside them does not wait: the next line applies to it\./);
  assert.match(test_, /\(only blocked tasks → stop, unless a `product-defect` is left\); `product-defect` → continue with `\{\{CMD:redevkit-debug\}\}` `--auto`/);
  const verify = flat("commands/redevkit-verify/SKILL.md").split("## Handoff").at(-1);
  assert.match(verify, /only blocked `\[!\]` tasks → name them and what each needs; a `product-defect` left beside them follows the next line/);
  assert.match(verify, /stop on `environment`, on `test-defect` and when only blocked tasks remain with no `product-defect` beside them/);
  const blocked = raw("commands/redevkit-status/SKILL.md").split("\n").find((l) => l.startsWith("| Only blocked `[!]` tasks"));
  assert.match(blocked, /A `product-defect` of the latest test run on the current code does not wait for them: `\{\{CMD:redevkit-debug\}\}` for it/);
});

test("R1: the status asks the script whether the code changed, and an n/a is never the same code", () => {
  const row = raw("commands/redevkit-status/SKILL.md").split("\n").find((l) => l.startsWith("| Code changed since last test"));
  assert.match(row, /the `--expect` option of the read-only script gives the answer \(`SAME` or `DIFFERENT`\), one call for each recorded fingerprint, both in one message/);
  assert.match(row, /Never compare the strings yourself: a fingerprint that is `n\/a`, or a run without one, is `unknown \(reason\)`, never the same code/);
  assert.doesNotMatch(row, /compare its `Tree fingerprint` against both/);
});

test("R1-F6: the brainstorm researches the code only when the idea touches existing code", () => {
  const personas = flat("commands/redevkit-brainstorm/SKILL.md").split("3. **Personas.**")[1].split("4. **URL trust policy.**")[0];
  assert.match(personas, /Product framing \([^)]*\): \{\{DELEGATE:product-owner\}\}\. Only when the idea touches existing code, research it read-only, in the same message as the product framing \(in parallel\): \{\{DELEGATE:explorer-agent\}\}\./);
});

test("R7-1: small read-only work stays in the main session, by one definition with one number", () => {
  const route = flat("phases/redevkit-route/SKILL.md").split("## Small read-only work")[1].split("## Assigning a persona to each task")[0];
  assert.match(route, /count the source and test files it has to look at \(vendored, generated and dependency files are not counted\)/);
  assert.match(route, /\*\*At most 15:\*\* the main session does the work itself, with no subagent/);
  assert.match(route, /Read the files in one message and deliver exactly what the step expects back from the persona, by the knowledge skill or the persona checklist the step names/);
  assert.match(route, /\*\*More than 15, or a count you cannot get:\*\* delegate as the step says/);
  assert.match(route, /Writing tests and code is never small read-only work: every task with an `@persona` is delegated/);
  // Each step that refers to it gives the same number, says what it follows and still delegates above it.
  const sites = {
    "commands/redevkit-new/SKILL.md": [/At most 15 source and test files in the project/, /by the Discovery flow and the Facts only rule of `\{\{PERSONA:explorer-agent\}\}`/, /\{\{DELEGATE:explorer-agent\}\}; part \(b\), \{\{DELEGATE:code-archaeologist\}\}/],
    "commands/redevkit-enhance/SKILL.md": [/has at most 15 source and test files/, /by the Dependencies and Risk factors lists of `\{\{PERSONA:code-archaeologist\}\}` § Analysis report format/, /More: \{\{DELEGATE:code-archaeologist\}\}/],
    "commands/redevkit-test/SKILL.md": [/At most 15 source and test files to read: you, in one message, by this step's rules/, /`\{\{SKILL:testing-patterns\}\}` § 8/, /\(\{\{DELEGATE:test-engineer\}\}\), and flows that cross stories \(browser, Playwright\) with `\{\{SKILL:webapp-testing\}\}` \(\{\{DELEGATE:qa-automation-engineer\}\}\)/],
  };
  for (const [file, rules] of Object.entries(sites)) {
    const text = flat(file);
    assert.match(text, /`\{\{SKILL:redevkit-route\}\}` § Small read-only work/, file);
    for (const re of rules) assert.match(text, re, file);
    for (const [, n] of text.matchAll(/[Aa]t most (\d+) source and test files/g)) assert.equal(n, "15", file);
  }
  // The names the steps cite exist in the persona files.
  assert.match(raw("personas/explorer-agent.md"), /^## Discovery flow$/m);
  assert.match(raw("personas/explorer-agent.md"), /^- \*\*Facts only\.\*\*/m);
  assert.match(raw("personas/code-archaeologist.md"), /^## Analysis report format$/m);
  assert.match(raw("personas/code-archaeologist.md"), /^## Dependencies$[^]*^## Risk factors$/m);
  // Tests and code are still written by the personas, whatever the size.
  assert.match(flat("commands/redevkit-test/SKILL.md"), /You mapped: delegate the writing as in step 1, `test-engineer` for the tests of a user story, `qa-automation-engineer` for flows that cross stories\./);
  assert.match(flat("phases/redevkit-orchestrate/SKILL.md"), /The one exception has no task line: read-only discovery or mapping of at most 15 files \(`\{\{SKILL:redevkit-route\}\}` § Small read-only work\)/);
});

test("R7-2, R7-3: the writer of a browser test only lists it, and no brief sends a subagent out of the project", () => {
  const briefs = raw("phases/redevkit-orchestrate/references/briefs.md");
  const red = flat("phases/redevkit-orchestrate/references/briefs.md").split("**Test first (red):**")[1].split("**Tests of the next story")[0];
  assert.match(red, /Run it red once and report the failing output: the coordinator confirms it\./);
  assert.match(red, /Browser tests \(Playwright, Cypress, any test that opens a browser\): do not run them\. Verify: <the listing of the tool, e\.g\. `npx --no-install playwright test --list <files>`> → every new test is listed\./);
  assert.match(red, /the coordinator makes their one red run, with short limits/);
  assert.match(flat("phases/redevkit-orchestrate/SKILL.md"), /\*\*The red run is bounded, and yours\.\*\* The writer of a browser test only lists it \(briefs › Test first\): your red run is the only one\./);
  assert.match(flat("phases/redevkit-implement/SKILL.md"), /For browser tests this is the only red run: their writer only lists them\./);
  assert.match(flat("commands/redevkit-test/SKILL.md"), /The writer of a browser test only lists it \(`playwright test --list`, or the tool's equivalent\): step 3 is its one run\./);
  // The listing is a command the allowlist already covers.
  const { allow } = JSON.parse(raw("runtime/claude-allow.json"));
  assert.ok(allow.includes("Bash(npx --no-install playwright test *)"));
  const rules = flat("phases/redevkit-orchestrate/references/briefs.md").split("Rules: ")[1].split("```")[0];
  assert.match(rules, /The shell already starts in the project: no `cd` to it and no `git -C <path>`\./);
  assert.match(rules, /no `echo \$\?` \(the tool reports a command that fails\), loops,/);
  assert.match(briefs, /^Rules: /m);
  // The one git command a phase gives that the runtime asked about: read-only, so it is allowed in both shells.
  assert.match(flat("phases/redevkit-implement/SKILL.md"), /`git check-ignore --no-index \.env \.env\.example` prints only `\.env`/);
  for (const tool of ["Bash", "PowerShell"]) assert.ok(allow.includes(`${tool}(git check-ignore *)`), tool);
});

test("R7-7: the audits write their log, and the warnings of an audit that passed are read there", () => {
  const audits = flat("commands/redevkit-verify/references/execution.md").split("## Audits (step 4)")[1].split("## Fix policy")[0];
  assert.match(audits, /Always add `--log \.redevkit\/tmp\/audits\.log` too/);
  assert.match(audits, /the log keeps the output of every audit, under a `##` line per check/);
  assert.match(audits, /the warnings and advisory findings of an audit that passed are read in `\.redevkit\/tmp\/audits\.log`, never by running that audit again/);
  assert.match(flat("commands/redevkit-verify/SKILL.md"), /always `--no-tests` and `--log \.redevkit\/tmp\/audits\.log`/);
  // Not the JSON report: an output is one string there, one line of the file, which a file tool cuts (R21-S1).
  for (const text of [audits, flat("commands/redevkit-verify/SKILL.md")]) assert.doesNotMatch(text, /audits\.json|--report/);
  // The log really keeps the output of an audit that passed (test-audits/test_perf_round2_review.py checks its content).
  const runner = raw("audits/validation_runner.py");
  assert.match(runner, /parser\.add_argument\("--log", type=Path/);
  assert.match(runner, /^        parts\.append\(f"\{LOG_HEADING\}\{summary_line\(result\)\}\\n"\)/m);
  // The JSON report is the one of before the performance pass.
  assert.match(runner, /"results": \[asdict\(result\) for result in results\]/);
  assert.match(runner, /^    stdout: str/m);
});

test("R7-9, R6-F4: the feature files are loaded once, in one wave, when there are tasks to run", () => {
  const create = flat("commands/redevkit-create/SKILL.md");
  assert.match(create, /and in that same message `spec\.md`, `tasks\.md` and `plan\.md` when present/);
  assert.match(create, /The other files of the feature wait for step 3: they are loaded once, in one wave, when step 1 has shown that there are tasks to run/);
  assert.match(create, /Read them in one message, together with what the tasks in scope need of `research\.md`, `data-model\.md`, `contracts\/`, `quickstart\.md` and, for UI tasks, `DESIGN\.md`/);
  assert.match(create, /Those phases never read again what this command read/);
  const implement = flat("phases/redevkit-implement/SKILL.md").split("## Prerequisites")[1].split("## Steps")[0];
  assert.match(implement, /What the caller already read in this run \(the memory files, `spec\.md`, `tasks\.md`, `plan\.md`\) is not read again/);
  assert.match(implement, /read in one message what is still missing .* and what the tasks in scope need: `DESIGN\.md` for UI tasks, `data-model\.md` for entities and storage, `contracts\/` for an interface a task implements or calls, `quickstart\.md` for flow tests and the page audits, `research\.md` for a decision the plan cites/);
  assert.doesNotMatch(implement, /`research\.md`, `quickstart\.md` when present/);
  const orchestrate = flat("phases/redevkit-orchestrate/SKILL.md").split("## 2. Understand before delegating")[1].split("## 3. Set the budget")[0];
  assert.match(orchestrate, /Read what is missing of the list below in one message\. A file that the caller or the implement phase already read in this run is not read again, unless it changed since/);
  assert.match(orchestrate, /what the tasks in scope need of `data-model\.md`, `contracts\/`, `research\.md` and `quickstart\.md`/);
});

test("R7-10: the debug run has the slug rule where it needs it, the same as the one definition", () => {
  const rule = flat("phases/redevkit-assess-intake/SKILL.md").split("**Slug rule**")[1].split("## Steps")[0];
  for (const re of [/at most 40 characters/, /whitespace and `_` become `-`/, /keep only `a-z`, `0-9` and `-`/, /An empty result .* is rejected/, /must be real directories \(not symlinks\) that resolve inside the project root/, /Never overwrite an existing folder: append the shortest suffix that makes it unique \(`-2`, `-3`, …\)/]) assert.match(rule, re);
  for (const file of ["commands/redevkit-debug/SKILL.md", "phases/redevkit-bug-assess/SKILL.md"]) {
    const text = flat(file);
    assert.match(text, /by the slug rule \(the same as `\{\{SKILL:redevkit-assess-intake\}\}` › Slug, which you need not open\): lowercase ASCII \(accents transliterated\), words joined by `-`, at most 40 characters, only `a-z`, `0-9` and `-` \(whitespace and `_` become `-`, repeated `-` collapse, outer `-` are trimmed; an empty result is rejected\); `\.redevkit\/`, `\.redevkit\/bugs\/` and the slug folder, where they exist, must be real directories \(not symlinks\) inside the project root, or you refuse and report; never overwrite an existing folder, append the shortest suffix that makes the slug unique \(`-2`, `-3`, …\)\./, file);
  }
  for (const file of ["phases/redevkit-bug-fix/SKILL.md", "phases/redevkit-bug-test/SKILL.md"]) {
    assert.match(flat(file), /which you need not open\): lowercase ASCII, words joined by `-`, only `a-z`, `0-9` and `-`, at most 40 characters; `\.redevkit\/`, `\.redevkit\/bugs\/` and the slug folder must be real directories \(not symlinks\) inside the project root/, file);
  }
});

test("R7-5: the fingerprint the test runner printed is the one of the run, when nothing changed after it", () => {
  const record = flat("commands/redevkit-test/references/code-state.md").split("## Record (test and verify)")[1].split("## Compare")[0];
  assert.match(record, /After the suite, `test_runner\.py` prints a `Tree fingerprint: sha256:…` line \(the last one before its JSON\), the same that `code_state\.py \.` gives for the code as the run left it/);
  // What the text says the runner does is what the runner says it does.
  assert.match(raw("audits/test_runner.py"), /the last line before the JSON is ``Tree fingerprint: sha256:\.\.\.``/);
  assert.match(record, /and no file changed since \(no test generated or corrected after it, no command that writes\), that is the fingerprint of this run: do not run `code_state\.py` for it/);
  assert.match(record, /Fill the other rows from `git rev-parse HEAD`, `git branch --show-current` and `git status --porcelain --untracked-files=normal`, sent in one message/);
  assert.match(record, /Without that line \(a run without the runner, a subfolder given as the project, a tree that takes too long to hash in passing, a code state that is unavailable\), and whenever a file may have changed, run the script as above/);
  assert.match(flat("commands/redevkit-test/SKILL.md"), /the Tree fingerprint, or the one `test_runner\.py` printed after the suite\)/);
});

test("createBackup rethrows non-ENOENT/ENOTDIR stat errors (invariant A4)", async () => {
  const { createBackup } = await import("../src/core/managed-tree.js");
  const os = await import("node:os");
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-a4-"));
  const origLstat = fs.lstatSync;
  fs.lstatSync = (p, opts) => {
    if (String(p).endsWith("locked.txt")) {
      const err = new Error("busy");
      err.code = "EBUSY";
      throw err;
    }
    return origLstat(p, opts);
  };
  try {
    assert.throws(
      () => createBackup({ projectDir: tmp, runId: "r1", files: ["locked.txt"] }),
      (err) => err.code === "EBUSY",
    );
  } finally {
    fs.lstatSync = origLstat;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("R5-F3: createBackup reads every file before it creates the folder, so a read error leaves none", async () => {
  const { createBackup, BACKUP_ROOT } = await import("../src/core/managed-tree.js");
  const os = await import("node:os");
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r5f3-"));
  fs.writeFileSync(path.join(tmp, "ok.txt"), "ok\n");
  fs.writeFileSync(path.join(tmp, "locked.txt"), "data\n");
  const files = ["ok.txt", "locked.txt"];
  const origRead = fs.readFileSync;
  fs.readFileSync = (p, ...rest) => {
    if (String(p).endsWith("locked.txt")) throw Object.assign(new Error("busy"), { code: "EBUSY" });
    return origRead(p, ...rest);
  };
  try {
    assert.throws(() => createBackup({ projectDir: tmp, runId: "r1", files }), (err) => err.code === "EBUSY");
    assert.equal(fs.existsSync(path.join(tmp, ...BACKUP_ROOT.split("/"))), false, "no backup folder was made");
    // Once the file can be read, the same run id makes a complete backup.
    fs.readFileSync = origRead;
    const dir = createBackup({ projectDir: tmp, runId: "r1", files });
    for (const [rel, text] of [["ok.txt", "ok\n"], ["locked.txt", "data\n"]]) assert.equal(fs.readFileSync(path.join(dir, rel), "utf8"), text);
  } finally {
    fs.readFileSync = origRead;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("R5: which() stats each candidate once, and on Windows still tries the lower-case extension", async () => {
  const { which } = await import("../src/commands/doctor.js");
  const dirs = [path.resolve("no-such-dir-a"), path.resolve("no-such-dir-b")];
  const origStat = fs.statSync;
  const seen = [];
  let present = null;
  fs.statSync = (p, ...rest) => {
    if (!dirs.some((d) => String(p).startsWith(d))) return origStat(p, ...rest);
    seen.push(String(p));
    if (String(p) === present) return { isFile: () => true };
    throw Object.assign(new Error("not found"), { code: "ENOENT" });
  };
  try {
    // One spelling of each candidate: one stat for each directory of PATH.
    assert.equal(which("tool", { PATH: dirs.join(path.delimiter), PATHEXT: ".exe" }), null);
    assert.equal(seen.length, dirs.length, seen.join(", "));
    if (process.platform === "win32") {
      // A case-sensitive directory holds tool.exe while PATHEXT says .EXE: both spellings are tried.
      present = path.join(dirs[1], "tool.exe");
      assert.equal(which("tool", { PATH: dirs.join(path.delimiter), PATHEXT: ".EXE" }), present);
    }
  } finally {
    fs.statSync = origStat;
  }
});
