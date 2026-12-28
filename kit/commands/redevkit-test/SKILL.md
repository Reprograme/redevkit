---
name: redevkit-test
description: Map spec scenarios to tests, generate missing ones, run the spec tests and append a test report.
short-description: Test the active spec (generate and run)
argument-hint: "[--auto]"
---

# redevkit-test

**Input:** {{ARGS}}

Flags: `--auto` follows the handoff on its own: to the verify command on `PASS`, and on `FAIL`
to the command its failure class names. There is no other argument: this command always
tests the active feature (`active.md` › Active feature), normally the newest spec. Write
artifacts in {{LANG}}; answer the user in the user's language.

After a context compaction only the start of this file may remain: when no `## Handoff` section
follows below, open `{{SKILLDIR:redevkit-test}}/SKILL.md` again before the next step.

## Purpose

Prove the active feature against its spec (D26, D37) in the **spec scope**: map every
acceptance scenario to a test, generate the tests that are missing, run the tests of this
feature only, classify what failed and append a dated run with the code state to
`test-report.md`. A red run loops test → debug → test, at most 5 debug rounds before G5. A
green run proves the feature, not the project: the whole suite, the convergence and the audits
are the verify command's job (global scope), and only a verify opens the way to the deploy.
The two loops are defined in [loops](references/loops.md). This command does not change
application code. Steps 1–6 are also step 1 of `{{CMD:redevkit-verify}}`, which runs them in
the global scope, without this file's memory phases, handoff and `--auto` continuation.

## Preconditions

- Memory initialized. If not, suggest `{{CMD:redevkit-new}}` and stop.
- An active feature with `spec.md`. With no feature at all, run the whole suite only, report
  in the answer and in `active.md` › Last results, and suggest `{{CMD:redevkit-plan}}`;
  `--auto` never continues from here.
- G5 not pending: if the Test cycle line names the active feature and says G5 was reached,
  present the G5 question again before anything else and stop until the user answers it
  ([loops](references/loops.md) § G5).
- With an active feature, something approved to test. `- Plan approved: no` and no `[X]` task in `tasks.md` (or no
  `tasks.md`) mean that nothing of this feature was approved and built. Stop without a run and
  hand off to the command that approves it (`{{SKILL:redevkit-specify}}` › Approval).
- Open work: when `tasks.md` still has open `[ ]` or blocked `[!]` tasks, say so in one line
  (count and IDs) and continue. The tests still run; a failure inside the scope of such a
  task is `not-implemented` (step 4), never a bug. The tasks of a change that waits for approval
  are not open work yet (step 1).
- Templates resolve per T10: `.redevkit/templates/overrides/reports/test-report.md` if it
  exists, otherwise `.redevkit/templates/reports/test-report.md`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md` (active feature, latest
results, Failing scope, Test cycle), the invariants in `system.md`, `tech.md` (test
command, frameworks) and `constitution.md` (G3). Print `📖 Memory loaded. Last entry: YYYY-MM-DD.`

## Questions

Ask only what changes scope or architecture, one question at a time, at most 3 options with
the recommended one first and marked "(Recommended)", at most 5 questions in this run. Record
every assumption in the report (Assumptions section). Personas never ask: they return the question to you. In
`--auto` or non-interactive runs, adopt the recommendation and record it as an assumption,
except at gates and for the questions steps 3 and 4 keep for the user (a test command that
runs fewer tests, a `test-defect` question): those are never answered by a recommendation.

{{ASK}}

## Steps

Steps 1–6 take a **scope**: `spec` in this command, `global` when the verify command runs
them. Where a step differs, it says so.

### 1. Map scenarios to tests

Read the acceptance scenarios of `spec.md` (user stories, `## Clarifications` /
`## Esclarecimentos`, `## Enhancements` / `## Melhorias`) and `quickstart.md` (a lightweight spec has none). Map the unit, integration and browser
tests of each user story: {{DELEGATE:test-engineer}}. Map the flows that cross stories (browser, Playwright) with
`{{SKILL:webapp-testing}}`: {{DELEGATE:qa-automation-engineer}}. Build the table scenario →
test file and name → `covered` or `missing`. Both scopes map the active feature only.

**Start from the names.** Before delegating, search the test files of this feature (the paths in
`tasks.md`) for the scenario IDs (`US1.2` or `us1_2`, ignoring case; an ID ends where no digit
follows, so `US1.1` is not `US1.10`; `{{SKILL:testing-patterns}}` § 8) and fill the table with what you find. The IDs repeat in every
feature: never search the whole suite for them. Give each persona its part of the table: it reads
the assertions of each test found and says whether they prove the scenario, then looks for the
scenarios with no test. An ID is a claim, not a proof. A scenario without an ID in any test is
mapped by reading the tests, never counted as `missing` for that.

**Waiting for approval.** Content the user has not approved is not a scenario yet: what
`{{SKILL:redevkit-converge}}` step 3 describes for a feature whose `spec.md` has a `pending`
field, or reads as pending (`{{SKILL:redevkit-specify}}` › Approval), also when you cannot tell
whether a scenario belongs to it. List it under **Not verified** as
`SKIPPED (waiting for approval)`, with the command that approves it. Generate no test for it,
never change an existing test to match it, never count it as `MISSING`. An existing test that
fails and checks only such content is not this run's: list it there too, without a class; it
never makes the run FAIL, in both scopes. Beside it, name the pending text it checks; when you
cannot, the failure counts like any other.

### 2. Generate the missing tests

Following `{{SKILL:testing-patterns}}` and `{{SKILL:tdd-workflow}}`: use the project's test
framework and existing patterns, test behavior not implementation, Arrange-Act-Assert,
descriptive names, mock external services. Do not touch application code and never change an
assertion that matches the spec to make a test pass. A scenario that cannot be automated is
listed as such, with the reason.

A test that shows a defect stays red, also when the defect was already known or is outside the
spec: never mark it skipped, `todo` or expected to fail, never assert the broken value, and tell
the persona so in its brief. A green suite would hide the defect from the verify and the deploy.
Only the user may decide to hide it that way; quote the decision in the report. A `baseline` failure
(step 4) is not hidden: it stays red and listed, and needs no question.

### 3. Run the tests

**What runs.** Scope `spec`: the **spec test set**, the union of the test files of the step 1
table (the ones step 2 generated or corrected included), the test files among the paths of
`tasks.md` tasks, and the regression tests named in the `fix.md` of this feature's bugs (bug
folders whose `assessment.md` links this feature). Tests the user asks for that cover behavior
outside this spec are generated and listed under **Outside the spec**, but they are not in the
set and never decide this run's verdict: the verify runs them with the whole suite.
An empty set runs the whole suite: the report's Scope stays `spec` (Spec test set: empty, the
whole suite ran) and every failure counts for this run. Scope `global`: the whole suite,
end-to-end tests included.

Every run is non-interactive and bounded:

- Never start watch mode or a command that waits for input. Use the one-shot form
  (`vitest run`, `jest --ci`). The audit runner also sets `CI=1`; without it, never write the
  variable before the command: use the tool's own option.
- A suite can take minutes: give the shell call a timeout above the expected duration{{#claude}}
  (the Bash tool accepts up to 600000 ms){{/claude}}, or run it in the background and wait for
  it to finish. Never leave a suite running while you go on.
- Keep the full output in `.redevkit/tmp/test-output.log` (create the folder when missing; git
  ignores it) and read the failing tests from the end of it.

1. Detect a Python interpreter as `.redevkit/audits/README.md` › Interpreter detection protocol
   describes; read that section only, the file is long (try `python`, then
   `py -3` on Windows, then `python3`; each validated by running `--version`).
2. Python found → run
   `<PY> .redevkit/audits/test_runner.py . --log .redevkit/tmp/test-output.log` from the
   project root. The runner drives any test suite: when `tech.md` › Dev environment records
   the test command, pass it as `--cmd "<command>"` (a `{paths}` word in it marks where test
   files go); otherwise the runner detects it. In scope `spec` add `--paths` followed by the
   spec test set (no `--paths` when the set is empty). Add `--coverage` to collect coverage, `--timeout SECONDS` when the suite
   needs more than 300 seconds. Exit `3` means SKIPPED, never PASS: fall back to item 3. Exit
   `2` with `invalid --cmd` says why the runner refused the command: a `<…>` label copied from a
   `Running:` line → run without `--cmd`, since the runner detects that command itself, and remove
   it from `tech.md`; `{paths}` inside another
   word (`--filter={paths}`; it must be a word of its own) → when the test tool also takes the
   files as separate words, run it again with `{paths}` alone; a command that needs a shell
   (`&&`, a pipe), or any other reason → run it as item 3 says. A `[TIMEOUT]` line is an
   `environment` failure (step 4): do not run the same command again unchanged. The runner
   prints `Scope: paths (N)`, or `Scope: full suite (reason)` when the test command cannot take
   files: then the report's Scope is `spec (full suite)`.
   A line `SKIPPED (<suite> suite found, but the detected test command does not name it: …)` (JSON
   `suites_not_run`) names a suite that did not run (also `the declared test command`, for browser
   tests), and `SKIPPED (N of the M files of --paths did not run: …)` (JSON `paths_not_run`) says that
   the command left files out: that `PASS` says nothing about them. Run each suite
   with its own command (`--cmd`) and its own `--log` file, and judge all the runs as one; for one
   with a folder, `pytest (backend/)`, give the runner that folder instead of `.`, without `--cmd`
   (`--paths` are then relative to it); a browser suite always needs its `--cmd`, also with a folder
   (`playwright (apps/web/)`: that folder with `--cmd "npm run <its e2e script>"`); one that cannot run is an `environment` failure (step 4). Only when the spec test set
   selects files may a suite that holds none of them stay out (each command gets only its own files):
   name it under **Not verified**, the verify runs it.
   A `FLAKY: N test(s)` line (JSON `tests_flaky`) does not change the verdict: name those tests in the
   report, never as plain green.
   A Playwright project with `dependencies` (a timing test that runs after the others) does not run
   when one of them fails. In scope `spec`, give its files a run of their own, after the others, with
   `--no-deps` in the `--cmd` of that run only (`npx --no-install playwright test --no-deps {paths}`), never in `tech.md`,
   and judge the two runs as one. In scope `global` one command runs everything: a test that did not
   run because its dependency failed is under **Not verified**, not a failure of its own.
   When `tech.md` has no test command, the runner detects it in every run and that is enough.
   Record the command it printed (`Running:`, with the bare executable name: `--cmd` takes a tool from the
   project's `node_modules/.bin`, `vendor/bin` or `.venv` first; a run without the runner must do the same) only when all of
   this holds; otherwise leave `tech.md` without one:
   - it was printed by a run without `--paths` (a run with it names this run's files or
     packages, not the suite);
   - it shows no `<…>` label, which stands for code the runner did not print: `--cmd` refuses it;
   - the run did not print that a suite was left out: with a recorded command the runner stops
     looking for the others and says nothing. A browser suite does not count here: `tech.md` has a
     line of its own for it, and its notice comes also with a recorded command. For a project with several suites, suggest to the user
     one project script that runs them all;
   - the tool takes test files as words of their own, and `{paths}` marks the place
     (`pytest {paths}`). Declared without it (`go test -v ./...`, `python -m unittest discover`),
     the command always runs the whole suite, while the detection can still select files.
3. No Python, or the runner cannot drive this project → run the project test command from
   `tech.md` › Dev environment, with the spec test set as file arguments when the command
   takes them (otherwise the whole suite, Scope `spec (full suite)`). If `tech.md` has none,
   detect it (`package.json` `scripts.test`, `pytest`, `vendor/bin/phpunit`, `go test -v ./...`,
   `cargo test`, `dotnet test`, …; with several stacks, one command for each suite) and record it,
   with `{paths}` where the tool takes test files; with several suites, record none.
   A `go test` command without `-v` gets it, here and in `--cmd`: without it, a package whose tests
   were all skipped prints `ok`.
   The test command recorded in `tech.md` runs the whole suite: no test-name filters, skip
   or ignore lists, path subsets, `|| true` or flags that turn failures into success (the
   spec scope comes from `--paths` or `{paths}`, never from the recorded command). Never
   narrow it to get a green run. A change to it is recorded in `changelog.md` with the
   reason; one that runs fewer tests is the user's decision (ask; in `--auto` or a
   non-interactive run keep the current command).
4. Collect coverage when the tool provides it. Capture for each command: the command line,
   exit code, duration, passed/failed/skipped counts and the message of each failing test.

### 4. Classify the failures

A red run has more than one cause, and each cause has its own owner. Give every failure
exactly one class; the first row that fits wins:

| Class | When | What happens |
| --- | --- | --- |
| `environment` | The suite could not run or finish: missing dependency or tool, runner crash before any test, `[TIMEOUT]`, port in use, no test framework | Not a bug. Fix it now when that needs no application code (install per `tech.md`, a one-shot flag, a longer `--timeout`, freeing a port this run took) and run once more; otherwise report what is needed |
| `baseline` | Scope `global` only, while the project has never had a fully green whole-suite run (no run of any `specs/*/test-report.md`, nor of `specs/test-report.md`, which a verify without a feature writes, with Scope `global`, or kit 1.1's `feature`, that is `PASS` with no baseline failure and no failure waiting for approval, and none with Scope `spec (full suite)` that is `PASS` with no failure under **Outside the spec**: the whole suite ran and passed, also when the verify reused that run): a test in a file that neither the active feature nor an Unverified feature created or changed (the in-scope files of `{{SKILLDIR:redevkit-verify}}/references/execution.md` § Audits step 6), whose failure does not point at code those features changed (the stack trace or the module under test is outside their in-scope files). When a `global` run of any of those reports that executed the suite (no `environment` failure) exists, the test was red there too: the latest such run lists it under **Baseline failures** | Pre-existing, not this feature's. Listed under **Baseline failures** and, in the verify report, also under Not verified; never a task, never debugged, never makes the run FAIL. A red test that run did not list is a regression, whoever broke it: classify it by the rows below. After the first fully green whole-suite run every red test is a regression and this class no longer applies |
| `test-defect` | The test is wrong: it contradicts the spec, or fails by its own error (syntax, test helper import, fixture, selector) while the behavior it targets is right. Also a missing test: a scenario that can be automated and is still `MISSING` after step 2 | Correct the test code only: {{DELEGATE:test-engineer}} (`qa-automation-engineer` for a flow that crosses stories). Cite the spec scenario or the error as evidence, list it under Tests corrected and run once more. A missing test gets one more attempt to generate it (step 2); still `MISSING` → ask the user how to test it, or whether it cannot be automated here (`SKIPPED (reason)`) |
| `not-implemented` | The behavior belongs to an open `[ ]` or blocked `[!]` task of `tasks.md` | Not a bug: it goes to the create command |
| `product-defect` | The test matches the spec and the code behaves differently | It goes to the debug command (the loop) |

Limits: one extra run for environment fixes and one for test corrections; what is still red
after that keeps its class. When the debug command sent a failure back as a wrong test (its
handoff, or the `assessment.md` of its bug folder, names the test and the evidence; in scope
`global` it comes back through the verify command) and you still judge it a
`product-defect`, the spec is unclear: it stays `test-defect` and you ask the user; never send
it to the debug command again before the user answers. In `--auto` or a non-interactive run
you never answer this question yourself (adopting a recommendation is not an answer here): the
failure stays `test-defect`, nothing is written to Clarifications, and the run stops as the
handoff says. Record each user answer to a `test-defect`
question (a spec decision, how to test a `MISSING` scenario) in `spec.md` ›
`## Clarifications` / `## Esclarecimentos` as `{{SKILL:redevkit-clarify}}` step 6 does; every
later run follows it and never asks it again: a test that contradicts the answer is corrected
(`test-defect`), code that contradicts it is a `product-defect` that goes to the debug command
with the answer as evidence, and a scenario the answer says cannot be automated here is
`SKIPPED (reason)`.

**Outside the spec.** A test outside the spec test set is not this run's: the tests generated
on request for behavior outside the spec, and, in scope `spec (full suite)` (the whole suite
ran only because the test command cannot select files), every other test of the suite. A
failure there is not this run's.
List it under **Outside the spec** (in Results) without a class; it never makes the run
FAIL. The verify command judges the whole suite: it never reuses a run whose **Outside the
spec** lists a failure. A test whose correction needs a spec decision (spec and test
disagree and the spec is unclear) stays `test-defect`: stop and ask the user. Record the class
of each failure and the classes that remain in the report (**Failure class**).

### 5. Record the code state

Right after the last run, record the code state exactly as
[code-state](references/code-state.md) describes (`code_state.py`: HEAD, branch, working tree,
changed files and the Tree fingerprint).

### 6. Append the report

Append a `## Run YYYY-MM-DD HH:MM — PASS|FAIL` section (`## Execução AAAA-MM-DD HH:MM — PASS|FAIL`
in pt-BR; date and time read from the system clock, never guessed) to
`specs/NNN-short-name/test-report.md` (create the file from the template when
missing; the file is append-only, never edit a past run): **Run by** (`redevkit-test`, or
`redevkit-verify (step 1)` inside the verify command; literal values, in English in every
language), **Scope** (`spec`, `spec (full suite)` or `global`), the spec test set in scope
`spec`, Code state table (the template's rows, `Tree fingerprint` included; never a prose
line: the verify and the deploy read the fingerprint from that row), commands executed, results with the class of each failure,
baseline failures (scope `global`), acceptance-scenario coverage (`PASS`, `FAIL`,
`SKIPPED (reason)`, `MISSING`), tests generated and corrected, verdict and next step. Tokens
stay in English in every language.

Verdict: **PASS** only when no test of this run's scope failed: every command exited 0, or its
only failures are `baseline` failures (scope `global`) or tests listed under **Outside the
spec** (scope `spec (full suite)`; the verify judges them), or tests that check only content
waiting for approval (step 1), every suite of the scope ran (step 3), and every approved acceptance scenario that
can be automated maps to a passing test. Anything else is **FAIL**, including a suite that
could not run or an automatable scenario left `MISSING` (class `test-defect`: the test is
missing, step 4); a `FAIL` run always names its failure classes, and the handoff follows them.

A scenario that cannot be automated at all, because it needs a person (human visual review, a
reference device, a real OS or browser event no harness can produce), is
`SKIPPED (needs a person)` and is listed under **Not verified** in the report. It does not
make the run FAIL (D26: red means a failing test, and debug cannot fix a missing human
check), but it is never counted as `PASS`: the handoff names the manual checks left. A
scenario that needs a tool or browser that is not installed (the Lighthouse CLI, Firefox) is
`SKIPPED (tool missing: <tool>)`, listed under **Not verified** with the install command: it
is never `PASS` and never a failure, but it needs evidence of absence (the command tried and
its output). A tool that is installed and errors, or a browser that launches and fails, is a
failure, classified by step 4. The project's own test command, the suite itself, is not a scenario: when
it cannot run or finish it stays an `environment` failure (step 4).

## Gates that apply

| Gate | Where |
| --- | --- |
| G5 | Preconditions and Handoff: the Test cycle reached 5 debug rounds ([loops](references/loops.md)) |
| G4 | Tests that hit real external services, real databases or delete data need confirmation |
| G3 | A requirement can only be tested by violating the constitution beyond what the user accepted in the plan: stop and report |

## Artifacts

- New and corrected test files.
- `specs/NNN-short-name/test-report.md` (appended dated run with the scope and the code state).

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `active.md` › phase `test`, Last results › Test (date, verdict,
scope, failure classes on `FAIL`, run by, command, link to the run), Failing scope and Test
cycle as [loops](references/loops.md) defines (`PASS` resets the debug rounds), and Known
issues (failing tests on `FAIL`). On `FAIL`, when `- Verify:` of the active feature is
`converged+verified`, append `· invalidated by test FAIL YYYY-MM-DD HH:MM` to that line: the
deploy no longer accepts that verify, even on the same code, until a new verify runs
([code-state](references/code-state.md) § Deploy reference run). `tech.md` when the test command was detected or changed;
`MEMORY.md`. Print `💾 Memory updated (files).`

## Evidence rule

The verdict comes only from commands that ran and their exit codes and counts, copied into the
report. A step that did not run is `SKIPPED (reason)`, never `PASS`. Never write `PASS` when
a test of this run's scope (not `baseline`, not listed under **Outside the spec**, not waiting for approval) failed,
errored or was not executed because the runner crashed, or when a suite of the scope did not run.

## Handoff

- `PASS` → `{{CMD:redevkit-verify}}` (Recommended): it runs the whole suite, the convergence
  and the audits, and it is the only way to the deploy. Or `{{CMD:redevkit-plan}}` for the
  next feature: this one then goes to the Unverified list and the next verify covers it.
  Name the manual checks left, if any, and what waits for approval, with the command that
  approves it. Never the deploy.
- `FAIL`, by failure class; the first that applies wins:
  - `environment` → no command: name what must be fixed, then run `{{CMD:redevkit-test}}`
    again. Never send an environment failure to the debug command.
  - `test-defect` left → no command: the question for the user is pending (a spec decision, or
    how to test a scenario still `MISSING`); once answered, run `{{CMD:redevkit-test}}` again.
  - `not-implemented` → `{{CMD:redevkit-create}}` for the open tasks. When only blocked `[!]`
    tasks cover it, name them and what each needs; the user resolves that or revises the
    plan with `{{CMD:redevkit-plan}}`.
  - `product-defect` → `{{CMD:redevkit-debug}}` with the failing tests and the report run
    (Failing scope `spec`), unless the Test cycle has 5 debug rounds: then G5
    ([loops](references/loops.md) § G5) and no handoff until the user answers.
- `--auto`: `PASS` → continue with `{{CMD:redevkit-verify}}` `--auto`. `FAIL`: `environment` or
  `test-defect` left → stop; `not-implemented` with open `[ ]` tasks → continue with
  `{{CMD:redevkit-create}}` `--auto` (only blocked tasks → stop); `product-defect` → continue
  with `{{CMD:redevkit-debug}}` `--auto`; G5 → stop.
