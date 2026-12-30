---
name: redevkit-verify
description: Full verification - whole suite, convergence with spec, build and flows, audits, verdict.
short-description: Verify code against spec with real execution
argument-hint: "[project] [--auto] [--max-subagents <n>]"
---

# redevkit-verify

**Input:** {{ARGS}}

Flags: `--auto` follows the handoff on its own: to the create command on `gaps` and, on
`failed`, to the command the failure names. The verification covers the active feature and every
feature of the Unverified list; `project` verifies the code as it is, without a feature
(Preconditions), only while no feature was built or verified: otherwise say so and verify the
feature. Write artifacts in
{{LANG}}; answer the user in the user's language.

After a context compaction only the start of this file may remain: when no `## Handoff` section
follows below, open `{{SKILLDIR:redevkit-verify}}/SKILL.md` again before the next step.

## Purpose

Full verification (D25) in **global scope**: whole test suite, spec convergence, real execution,
audits. A `failed` verdict loops verify → debug → verify (G5-bounded); only
`converged+verified` opens deploy.

## Preconditions

- Memory initialized. If not, suggest `{{CMD:redevkit-new}}` and stop.
- G5 not pending: if the Correction cycle line names the active feature and says G5 was
  reached, present the G5 question again before anything else and stop until the user answers it
  (`loops.md` § G5).
- **Edge preconditions:** when the active feature waits for approval (`- Plan approved: no` or
  `pending` in `spec.md`), is absent (`project` run / no active feature), or has nothing built
  yet (no `[X]` and no `[!]` task, or no `tasks.md`), read
  [preconditions](references/preconditions.md) and follow the matching case first.
- An active feature with `spec.md`, `tasks.md` and `plan.md` (a lightweight spec, `mode: light`,
  per `{{SKILL:redevkit-specify}}` › Light mode, has no `plan.md`: take Project Type and
  technical context from `tech.md`).
- **Features in scope:** the active feature plus every feature listed on `active.md` › Last
  results › `- Unverified:`. Steps 2–4 cover all of them; their in-scope files are the union
  of each feature's files.
- Templates resolve per T10: `.redevkit/templates/overrides/reports/verification.md` if it
  exists, otherwise `.redevkit/templates/reports/verification.md`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md` (Last results: test,
verify, debug, Failing scope, Correction cycle, Unverified; Known issues), the invariants in
`system.md`, `tech.md` (build, test and dev commands, port) and `constitution.md` (G3). In that
same message read, each once: [execution](references/execution.md) and, in
`{{SKILLDIR:redevkit-test}}/references/`, `loops.md` and `code-state.md` (skip one this session
already read, unless compacted since). Print `📖 Memory loaded. Last entry: YYYY-MM-DD.`

No session subagent limit yet, or a new one in the input: in that same message read
`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md` and settle it before step 1,
also in `--auto`.

## Questions

Ask only what changes the verification scope, one question at a time, at most 3 options with
the recommended one first and marked "(Recommended)", at most 5 questions in this run (the
test procedure in step 1 shares this budget). Record every assumption in `verification.md`.
Personas never ask: they return the question to you. In `--auto` or non-interactive runs,
adopt the recommendation and record it as an assumption, except at gates and for the
questions the test procedure keeps for the user (`{{SKILLDIR:redevkit-test}}/SKILL.md` steps 3
and 4: a test command that runs fewer tests, a `test-defect` question).

{{ASK}}

## Steps

### 1. Whole suite on the current code

Take the latest run of the active feature's `test-report.md` that ran the whole suite (Scope
`global`, or `spec (full suite)`) and compare its Tree fingerprint with the current code, as
`code-state.md` § Compare describes (`code_state.py --expect` prints `SAME` or `DIFFERENT`). A
fingerprint that is `n/a`, or a run recorded without one, never counts as the same code state:

| Latest whole-suite run | Same code state and scenarios as now | Action |
| --- | --- | --- |
| `PASS` with Scope `global` | yes | Reuse it; do not run the tests again |
| `PASS` with Scope `spec (full suite)` whose **Outside the spec** lists no failure | yes | Reuse it too |
| Any other, `FAIL` included, or none | any | Run the test procedure below |

Only a `global` verdict is reused as it stands. A `spec (full suite)` run never judged the failures
outside the spec, so when its **Outside the spec** lists a failure the test procedure runs and
classifies them by the global rules. A `FAIL` is never reused, whatever its class, also on the same
code: only the test procedure corrects a test or follows the answer recorded in `spec.md`, so
running this command again always judges a red run anew. A `PASS` followed in `test-report.md` by a
`FAIL` run is never reused: the suite runs again. A `PASS` counts as the same scenarios only while its coverage table still
describes the spec (`code-state.md` § Scenario table of an earlier run: every scenario ID of
`spec.md` and `quickstart.md` has a row, none with a newer text), and a run whose **Not verified**
lists something as `SKIPPED (waiting for approval)` is reused only while all of it still waits; a
reused `spec (full suite)` `PASS` with no failure under **Outside the spec** is a fully green
whole-suite run for the `baseline` class.

**Test procedure.** Read `{{SKILLDIR:redevkit-test}}/SKILL.md` and its `references/runner.md` in one
message (same skip) and execute its steps 1–6 in the **global scope** (not its memory phases,
handoff or `--auto` continuation; append the run to `test-report.md` with **Run by**
`redevkit-verify (step 1)`, Scope `global`, and the full run section of the template: its Code state
table keeps the `Tree fingerprint` row, never a prose summary). Its step 1 starts from the table of
the latest run: after a test `PASS` on this code and the same scenarios it maps nothing, delegates
to nobody and goes on at step 3 of redevkit-test.

- `FAIL` → the verdict is `failed`, with the failure classes of that run. Skip steps 2–4
  (record them as `SKIPPED (test run FAIL)`), then do steps 5 and 6 and the memory before any
  handoff, also in `--auto`: a `failed` run that is not in `verification.md` never happened for
  the debug and the G5 counters.
- `PASS` → continue. The run's **Not verified** scenarios and **Baseline failures** carry over
  to this report. A test that was red in the previous whole-suite run and passes now on the same
  Tree fingerprint is listed under **Not verified** too, as unstable or dependent on the
  environment.

### 2. Converge

For each feature in scope, follow `{{SKILL:redevkit-converge}}` against `spec.md`, `plan.md`
(if present), and `tasks.md`. Append new gaps under `## Phase N: Convergence`
(`## Fase N: Convergência` in pt-BR) in the **active** feature's `tasks.md` (append-only,
`@persona` from `{{SKILL:redevkit-route}}`); a gap already covered by an open or blocked task of
the **active** feature's `tasks.md` is cited, not appended. A task that covers a gap only in an
Unverified feature's own `tasks.md` is carried into the active one, except for a change of that
feature that still waits for approval: it is reported, never carried. `tasks_appended` or
`tasks_open` means gaps remain (`gaps` at best); `converged` for all means none. Decide the
convergence round once, before the first converge call (`first` or `later`, by the rule below),
and pass it to every call so all features share one section. LOW findings become tasks only in
the first convergence round of a spec (the active `tasks.md` has no `Phase N: Convergence` yet);
from the second round on they are polish
(`{{SKILL:redevkit-converge}}` step 6): not gaps, never tasks, and they do not stop
`converged+verified`.

### 3. Execute

Prove behavior per `execution.md`: build, start the app in the background
per `{{SKILL:redevkit-preview}}` `start` when it has a runtime, walk critical flows of each
feature's `quickstart.md` (or acceptance scenarios in `mode: light`), and keep it running:
step 4 audits it by its URL. Flows and runtime audits run only against a process this run
started, after the build (a preview left running is restarted). For bugs, reproduce
`.redevkit/bugs/<slug>/assessment.md`. The test suite does not run again (step 1). Delegate
browser flows when needed: {{DELEGATE:qa-automation-engineer}}.

### 4. Audit

Run the audits per `execution.md` § Audits (`verify_all.py` or `checklist.py` by Project Type, with
`--url` of the app step 3 started, `--no-runtime` only for `api`, for a type without a runtime, or
when the app did not start, always `--no-tests` and `--log .redevkit/tmp/audits.log`). When the
audits end, stop the app step 3 started and confirm its port is free; stop it also when the run
leaves steps 3–4 early. No Python → `SKIPPED (no Python)` plus project
lint/type-check. Exit codes: `0` PASS, `1` FAIL, `2` usage error, `3` SKIPPED (never a pass).
Triage the findings by file (same reference, step 6, which also places a finding that names no
file): only findings in files the features in scope created or changed are **in scope**; the rest
of the project is the **baseline**, and third-party or generated code is out of scope. Baseline and
out-of-scope findings never become tasks or `failed`. In scope, the findings that make their audit
`FAIL` do; the rest are advisory and become tasks only in the first
convergence round (same reference, § Fix policy).

### 5. Report

Append a `## Run YYYY-MM-DD HH:MM — <verdict>` section (`## Execução …` in pt-BR) to
`specs/NNN-short-name/verification.md` of the active feature (from the template when missing;
append-only; date and time from the system clock; tokens in English in every language):

- Code state table (`code-state.md` § Record: it compares this code with the one the tests ran on).
- Features in scope: the active feature and the Unverified ones covered.
- Test evidence: the `test-report.md` run used, ran in step 1 or reused, its failure classes when it
  is `FAIL`, and its baseline failures.
- Convergence result per feature, the convergence round (first or later), the tasks appended and,
  in a later round, the Polish (not blocking) list.
- Execution evidence: commands with exit codes and observed results; critical flows walked; the app
  stop after the audits (port free).
- Audit table (`PASS`, `FAIL`, `SKIPPED (reason)`), runner and Project Type; in Notes, the findings
  counted as in scope (advisory ones apart), baseline and out of scope.
- **Not verified**, with reasons: the open items of domain checklists (`checklists/<domain>.md`),
  the `MANUAL` and `SKIPPED` notes of `tasks.md` (a `SKIPPED` note keeps its install command), the
  open bugs this run did not prove fixed (`execution.md` § Open bugs), the advisory findings of the
  Security Scan, the changes of any feature in scope that wait for approval (steps 1 and 2), the
  test run's Not verified scenarios and its baseline failures.
- Assumptions of this run.
- Verdict `converged+verified`, `gaps` or `failed` (`execution.md` § Verdict), the Correction cycle
  counters and the Unverified line after step 6, and the next step.

The verify command never edits application code; it writes test files and `test-report.md` only
through the test procedure of step 1.

### 6. Loop state and G5

Update `active.md` › Last results per `loops.md`
(Failing scope, Correction cycle, Unverified; delete obsolete `- Verify pending:`). If G5 is
reached, stop even in `--auto` (`loops.md` § G5).

## Gates that apply

| Gate | Where |
| --- | --- |
| G5 | Preconditions and step 6, the Correction cycle reached its limit |
| G4 | Steps 1 and 3, tests or flows that write to real external systems or delete data need confirmation |
| G3 | Step 1, a requirement can only be tested by violating the constitution; step 2, a CRITICAL constitution finding (in both, never a violation the user accepted in the plan): stop, report and offer the choices of `{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Accepted violation |

## Artifacts

- The active feature's `verification.md` and, with gaps, `tasks.md` (appended Convergence phase).
- `test-report.md` and new test files, when step 1 ran the test procedure.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `changelog.md` (verification event and verdict),
`active.md` › phase `verify`, Last results (Test when step 1 ran the test procedure; Verify: date, verdict,
link, rewritten without the `invalidated by test FAIL` marker; Failing scope; Correction cycle; Unverified) and Known issues (failing tests or checks on
`failed`; on `converged+verified`, each `- Bug <slug>: open` that this verify proved fixed, by
the rule of [execution](references/execution.md) § Open bugs, becomes
`- Bug <slug>: closed (verify YYYY-MM-DD)`; the others stay `open`), `tech.md` when the test command was detected
or changed, `MEMORY.md`. Print `💾 Memory updated (files).`

## Evidence rule

Every line of the report comes from a command that ran and its observed output, or from the
reused `test-report.md` run it names. `converged+verified` is allowed only when the test run is `PASS`, convergence found no
gaps in any feature in scope (a Polish list is not a gap), every executed step passed and no
in-scope audit finding appended or cited a task in this run (`execution.md`
§ Fix policy: from the second round on, an advisory finding is polish). A
`MANUAL` or `SKIPPED` note of a done task is listed under Not verified, never as `PASS`, and
does not stop
`converged+verified`: a check whose tool is not installed was not executed, it did not fail.

## Handoff

- G5 reached → no handoff; wait for the user's answer.
- `converged+verified` → `{{CMD:redevkit-deploy}}` (user-triggered; this run stops), or
  `{{CMD:redevkit-plan}}` for the next feature.
- `gaps` → `{{CMD:redevkit-create}}` for the Convergence tasks, or
  `{{CMD:redevkit-enhance}}` when a gap needs a spec change; then `{{CMD:redevkit-test}}` and
  back to this command.
- A handoff to the create command while the active feature still waits for approval goes first to
  the command that approves or discards what waits (`{{SKILL:redevkit-specify}}` › Approval), since
  the create would refuse; `--auto` stops there.
- `failed` → by what failed; the first that applies wins:
  - a `FAIL` test run whose failure class is `environment` → no command: name what must be
    fixed, then run `{{CMD:redevkit-verify}}` again (its step 1 never reuses a `FAIL`: the suite
    runs again);
  - a failure whose question is open (`loops.md` § Verdict `invalid`) → no command: its answer
    names the next one;
  - a `FAIL` test run with `test-defect` left → no command: the question for the user is
    pending (a spec decision, or how to test a scenario still `MISSING`); once answered, run
    `{{CMD:redevkit-verify}}` again: its step 1 never reuses a `FAIL`. This holds also when the
    defective test is outside the active feature's spec test set: never `{{CMD:redevkit-test}}`
    for it;
  - a `FAIL` test run with `not-implemented` → `{{CMD:redevkit-create}}` for the open tasks
    (only blocked `[!]` tasks → name them and what each needs; a `product-defect` left beside
    them follows the next line);
  - anything else (a `product-defect`, a build failure, an application that does not start, a
    broken flow, a blocking audit as [execution](references/execution.md) § Fix policy defines
    it) → `{{CMD:redevkit-debug}}` with the failing evidence
    (Failing scope `global`); the debug command hands back to this command, also when it
    judges the test wrong, and that handback counts as a debug round.
- `--auto`: `gaps` → continue with `{{CMD:redevkit-create}}` `--auto`; its chain runs the test
  command, whose `PASS` comes back here, and the Correction cycle bounds the loop. `failed` →
  continue with `{{CMD:redevkit-debug}}` `--auto`, or with `{{CMD:redevkit-create}}` `--auto`
  for `not-implemented` with open `[ ]` tasks; stop on `environment`, on `test-defect` and
  when only blocked tasks remain with no `product-defect` beside them, and on an open question.
  `converged+verified` → stop before the deploy.
