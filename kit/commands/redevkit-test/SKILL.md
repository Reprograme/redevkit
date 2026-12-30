---
name: redevkit-test
description: Map spec scenarios to tests, generate missing ones, run the spec tests and append a test report.
short-description: Test the active spec (generate and run)
argument-hint: "[--auto] [--max-subagents <n>]"
---

# redevkit-test

**Input:** {{ARGS}}

Flags: `--auto` follows the handoff on its own: to the verify command on `PASS`, and on `FAIL`
to the command its failure class names. It always tests the active feature
(`active.md`). Write artifacts in {{LANG}}; answer the user in the user's language.

After a context compaction only the start of this file may remain: when no `## Handoff` section
follows below, open `{{SKILLDIR:redevkit-test}}/SKILL.md` again before the next step.

## Purpose

Prove the active feature against its spec (D26, D37) in the **spec scope**: map every
acceptance scenario to a test, generate the missing tests, run the tests of this feature only,
classify what failed and append a dated run with the code state to `test-report.md`. A red run
loops test → debug → test, at most 5 debug rounds before G5 ([loops](references/loops.md)). A
green run proves the feature, not the project: only a verify (whole suite, convergence, audits)
opens the way to the deploy. This command does not change application code.

## Preconditions

- Memory initialized. If not, suggest `{{CMD:redevkit-new}}` and stop.
- An active feature with `spec.md`. With no feature at all, run the whole suite only, report
  in the answer and in `active.md` › Last results, and suggest `{{CMD:redevkit-plan}}`;
  `--auto` never continues from here.
- G5 not pending: if the Test cycle line names the active feature and says G5 was reached,
  present the G5 question again before anything else and stop until the user answers it
  (`loops.md` § G5).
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
command, frameworks) and `constitution.md` (G3). In that same message read, each once, what every
run needs: [runner](references/runner.md), [code-state](references/code-state.md)
and [loops](references/loops.md); [classification](references/classification.md) only when step 4
asks for it. Skip one this session already read, unless compacted since. Print
`📖 Memory loaded. Last entry: YYYY-MM-DD.`

No session subagent limit yet, or a new one in the input: in that same message read
`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md` and settle it before step 1,
also in `--auto`.

## Questions

Ask only what changes scope or architecture, one question at a time, at most 3 options with
the recommended one first and marked "(Recommended)", at most 5 questions in this run. Record
every assumption in the report (Assumptions section). Personas never ask: they return the question to you. In
`--auto` or non-interactive runs, adopt the recommendation and record it as an assumption,
except at gates and for the questions steps 3 and 4 keep for the user (a test command that
runs fewer tests, a `test-defect` question): those are never answered by a recommendation.

{{ASK}}

## Steps

Steps 1–6 take a **scope**: `spec` here, `global` in the verify command; a step that differs says so.

### 1. Map scenarios to tests

Read the acceptance scenarios of `spec.md` (user stories, `## Clarifications` /
`## Esclarecimentos`, `## Enhancements` / `## Melhorias`) and `quickstart.md` (a lightweight spec has none).
Build the table scenario → test file and name → `covered` or `missing`. Both scopes map the active
feature only.

**Start from the last table.** When `test-report.md` has a run of this feature, keep the rows that
`code-state.md` § Scenario table of an earlier run lets you keep (same scenario, same test) and
map only the rest. Nothing left: no delegation.

**Start from the names.** Before delegating, search the test files of this feature (the paths in
`tasks.md`) for the scenario IDs (`US1.2` or `us1_2`, ignoring case; an ID ends where no digit
follows, so `US1.1` is not `US1.10`; `{{SKILL:testing-patterns}}` § 8) and fill the table with what you find. The IDs repeat in every
feature: never search the whole suite for them. An ID is a claim, not a proof: whoever maps reads
the assertions of each test found and says whether they prove the scenario, then looks for the
scenarios with no test. A scenario without an ID in any test is
mapped by reading the tests, never counted as `missing` for that.

**Who maps.** At most 15 source and test files to read: you, in one message, by this step's rules
(`{{SKILL:redevkit-route}}` § Small read-only work). More: both parts **in parallel in one
message** when both apply, each persona with its part of the table: unit, integration and browser
tests of each user story ({{DELEGATE:test-engineer}}), and flows that cross stories (browser,
Playwright) with `{{SKILL:webapp-testing}}` ({{DELEGATE:qa-automation-engineer}}).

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
the persona so in its brief: a green suite would hide it from the verify and the deploy.
Only the user may decide to hide it that way; quote the decision in the report. A `baseline` failure
(step 4) is not hidden: it stays red and listed, and needs no question.

A persona that mapped writes its missing tests in that same brief, never in a second subagent. You
mapped: delegate the writing as in step 1, `test-engineer` for the tests of a user story,
`qa-automation-engineer` for flows that cross stories. The writer of a browser test only
lists it (`playwright test --list`, or the tool's equivalent): step 3 is its one run.

### 3. Run the tests

**What runs.** Scope `spec`: the **spec test set**, the union of the test files of the step 1
table (the ones step 2 generated or corrected included), the test files among the paths of
`tasks.md` tasks, and the regression tests named in the `fix.md` of this feature's bugs (bug
folders whose `assessment.md` links this feature). Tests the user asks for that cover behavior
outside this spec are generated and listed under **Outside the spec**: they are not in the set and
never decide this run's verdict (the verify runs them).
An empty set runs the whole suite: the report's Scope stays `spec` (Spec test set: empty, the
whole suite ran) and every failure counts for this run. Scope `global`: the whole suite,
end-to-end tests included.

Run as `runner.md` says: bounded, non-interactive, `test_runner.py` first (its
exit `3` is `SKIPPED`, never `PASS`; a suite or file it says did not run still has to run). Never
narrow the `tech.md` command; a change that runs fewer tests is the user's decision.

### 4. Classify the failures

Give every failure exactly one class, each with its own owner; the first row that fits wins:

| Class | When | What happens |
| --- | --- | --- |
| `environment` | The suite could not run or finish: missing dependency or tool, runner crash before any test, `[TIMEOUT]`, port in use, no test framework | Not a bug. Fix it now when that needs no application code (install per `tech.md`, a one-shot flag, a longer `--timeout`, freeing a port this run took) and run once more; otherwise report what is needed |
| `baseline` | Scope `global` only, before the project's first fully green whole-suite run (criteria: `classification.md` § `baseline` class) | Pre-existing, not this feature's: listed under **Baseline failures**; never a task, never debugged, never makes the run FAIL |
| `test-defect` | The test is wrong: it contradicts the spec, or fails by its own error (syntax, test helper import, fixture, selector) while the behavior it targets is right. Also a missing test: a scenario that can be automated and is still `MISSING` after step 2 | Correct the test code only: {{DELEGATE:test-engineer}} (`qa-automation-engineer` for a flow that crosses stories). Cite the spec scenario or the error as evidence, list it under Tests corrected and run once more. A missing test gets one more attempt to generate it (step 2); still `MISSING` → ask the user how to test it, or whether it cannot be automated here (`SKIPPED (reason)`) |
| `not-implemented` | The behavior belongs to an open `[ ]` or blocked `[!]` task of `tasks.md` | Not a bug: it goes to the create command |
| `product-defect` | The test matches the spec and the code behaves differently | It goes to the debug command (the loop) |

With a failure, a scenario still `MISSING` or something that could not be automated, read
`classification.md` first; a run with none of them never opens it.

### 5. Record the code state

Right after the last run, record the code state exactly as
`code-state.md` § Record describes (`code_state.py`: the Tree fingerprint, or the one
`test_runner.py` printed after the suite).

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

A scenario that cannot be automated at all, because it needs a person, is
`SKIPPED (needs a person)`: listed under **Not verified**, it does not make the run FAIL and is never
`PASS`; the handoff names the manual checks left. A scenario that needs a tool or browser that is not
installed is `SKIPPED (tool missing: <tool>)`, under **Not verified** with the install command: never
`PASS`, never a failure, and only with evidence of absence (the command tried and its output). A tool
that is installed and errors, or a browser that launches and fails, is a failure (step 4). The suite
itself is not a scenario: when it cannot run or finish it stays an `environment`
failure.

## Gates that apply

| Gate | Where |
| --- | --- |
| G5 | Preconditions and Handoff: the Test cycle reached 5 debug rounds (`loops.md`) |
| G4 | Tests that hit real external services, real databases or delete data need confirmation |
| G3 | A requirement can only be tested by violating the constitution beyond what the user accepted in the plan: stop and report |

## Artifacts

- New and corrected test files; `test-report.md`.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `active.md` › phase `test`, Last results › Test (date, verdict,
scope, failure classes on `FAIL`, run by, command, link to the run), Failing scope and Test
cycle as `loops.md` defines (`PASS` resets the debug rounds), and Known
issues (failing tests on `FAIL`). On `FAIL`, when `- Verify:` of the active feature is
`converged+verified`, append `· invalidated by test FAIL YYYY-MM-DD HH:MM` to that line: the
deploy no longer accepts that verify, even on the same code, until a new verify runs
(`code-state.md` § Deploy reference run). `tech.md` when the test command was detected or changed;
`MEMORY.md`. Print `💾 Memory updated (files).`

## Evidence rule

The verdict comes only from commands that ran and their exit codes and counts, copied into the
report. Never write `PASS` when
a test of this run's scope (not `baseline`, not listed under **Outside the spec**, not waiting for approval) failed,
errored or was not executed because the runner crashed, or when a suite of the scope did not run.

## Handoff

- `PASS` → `{{CMD:redevkit-verify}}` (Recommended): the only way to the deploy. Or
  `{{CMD:redevkit-plan}}` for the next feature: this one then goes to the Unverified list and
  the next verify covers it.
  Name the manual checks left, if any, and what waits for approval, with the command that
  approves it. Never the deploy.
- `FAIL`, by failure class; the first that applies wins:
  - `environment` → no command: name what must be fixed, then run `{{CMD:redevkit-test}}`
    again. Never send an environment failure to the debug command.
  - `test-defect` left → no command: the question for the user is pending (a spec decision, or
    how to test a scenario still `MISSING`); once answered, run `{{CMD:redevkit-test}}` again.
    For the question of `loops.md` § Verdict `invalid`, the answer names the next command.
  - `not-implemented` → `{{CMD:redevkit-create}}` for the open tasks. When only blocked `[!]`
    tasks cover it, name them and what each needs; the user resolves that or revises the
    plan with `{{CMD:redevkit-plan}}`. A `product-defect` left beside them does not wait: the
    next line applies to it.
  - `product-defect` → `{{CMD:redevkit-debug}}` with the failing tests and the report run
    (Failing scope `spec`), unless the Test cycle has 5 debug rounds: then G5
    (`loops.md` § G5) and no handoff until the user answers.
- `--auto`: `PASS` → continue with `{{CMD:redevkit-verify}}` `--auto`. `FAIL`: `environment` or
  `test-defect` left → stop; `not-implemented` with open `[ ]` tasks → continue with
  `{{CMD:redevkit-create}}` `--auto` (only blocked tasks → stop, unless a `product-defect` is left);
  `product-defect` → continue with `{{CMD:redevkit-debug}}` `--auto`; G5 → stop.
