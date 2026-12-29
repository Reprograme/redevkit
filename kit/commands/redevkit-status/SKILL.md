---
name: redevkit-status
description: Show project facts only - memory, active feature, task progress, last test and verify, bugs, git.
short-description: Show project status (facts only)
argument-hint: "[feature]"
---

# redevkit-status

**Input:** {{ARGS}}

Optional: a feature (`specs/NNN-short-name`) to report instead of the active one. Answer the
user in the user's language.

## Purpose

Report where the project is, using facts read from files and read-only commands (D55, K12).
Read-only: it writes nothing, runs nothing that changes state and never invents running
agents, progress percentages or results it did not read.

## Preconditions

None. Without `.redevkit/memory/`, report "memory not initialized" and hand off to
`{{CMD:redevkit-new}}`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}` and use its `report` operation
(`{{SKILLDIR:redevkit-memanager}}/references/maintenance.md`) for the factual memory summary
(core files, last entry date, pending markers). Print
`📖 Memory loaded. Last entry: YYYY-MM-DD.`

## Questions

None. The status never asks; when a fact cannot be read it reports `unknown (reason)`.

## Steps

Collect each fact from its source; show the source when it is not obvious.

| Fact | Source |
| --- | --- |
| Last memory entry | The date of the 📖 line, as `{{SKILL:redevkit-memanager}}` defines it (the newest event in `active.md` › Recent events, else its `updated` value, else `n/a`) |
| Active feature and phase | `.redevkit/memory/active.md` line `- Feature: specs/NNN-short-name` (or `none` / `nenhuma`); check that the path exists |
| Task progress per phase | `tasks.md`: per `## Phase N:` heading (`## Fase N:` in pt-BR artifacts), count `- [X]`/`- [x]` over all task lines; list blocked `- [!]` tasks with their `BLOCKED` note (one with a `REPLACED` note is closed: not blocked, not open); count and list the `- MANUAL` and `- SKIPPED` notes under `[X]` tasks as pending checks (a person's, or a missing tool with its install command; the task stays counted as done) |
| Plan approval | `active.md` › Active feature › `- Plan approved:` (date, or `no`); also list the other features whose `spec.md` front matter has a `pending:` field (a change waiting for approval), and those approved and not started (`status: approved`, no `[X]` and no `[!]` task, not `abandoned:` in `changelog.md`), each with `{{CMD:redevkit-create}} specs/NNN-name` |
| Last test | Latest dated run in `test-report.md`: date, verdict, failure classes on `FAIL`, failing count, run by, scope (`spec`, `spec (full suite)` or `global`) |
| Last verify | Latest dated run in `verification.md` (with no feature, of `specs/verification.md`): date, verdict; `invalidated` when a `test-report.md` run after the test run it used is `FAIL` (`active.md` › `- Verify:` carries the marker; rule in `{{SKILLDIR:redevkit-test}}/references/code-state.md` § Deploy reference run) |
| Last debug and loops | `active.md` › Last results › Debug, Failing scope, Test cycle and Correction cycle (counters, G5 reached), as `{{SKILLDIR:redevkit-test}}/references/loops.md` defines them |
| Unverified features | `active.md` › Last results › `- Unverified:` (they block the deploy until a verify covers them) |
| Code changed since last test and since last verify | Compare the Tree fingerprint of the latest test run and of the latest verify run with the current code per `{{SKILLDIR:redevkit-test}}/references/code-state.md` § Compare: the `--expect` option of the read-only script gives the answer (`SAME` or `DIFFERENT`), one call for each recorded fingerprint, both in one message, and a single call when the two runs recorded the same one. Never compare the strings yourself: a fingerprint that is `n/a`, or a run without one, is `unknown (reason)`, never the same code; `unknown (reason)` too when it cannot be computed |
| Open bugs | `active.md` › Known issues lines `- Bug <slug>: open` (a fact; a `converged+verified` verify closes only the ones whose fix it proved); also list `.redevkit/bugs/<slug>/` folders without `test.md` as interrupted debugs, except the bugs closed at the assessment (`{{SKILL:redevkit-bug-assess}}` › Outcome) |
| Pending assessments | `.redevkit/assessments/<slug>/` without `decision.md`, or whose current verdict there is `needs-clarification` (the two cases `{{CMD:redevkit-brainstorm}}` resumes) |
| Parked post-quantum audits | `.redevkit/post-quantum/*.md` whose Feature line is `parked` and that have no `- **Superseded by**:` line (a planned one was moved into its feature folder; `none` means nothing to fix) |
| Pending interview markers | Count of `<PENDING INTERVIEW` / `<PENDENTE DE ENTREVISTA` per file in `.redevkit/memory/` |
| Latest deploy | The report in `.redevkit/deploys/` with the greatest **Started** value in its header (not the last file name): date, environment, outcome |
| Branch | `git branch --show-current` |
| Uncommitted changes | `git status --porcelain --untracked-files=normal` (count of paths) |

Not a git repository → Branch and Uncommitted changes are `unknown (not a git repository)`.
Preview state is not checked here; `{{CMD:redevkit-preview}}` `status` does that.

Present the result as one short table, then a list of inconsistencies found (for example the
memory names a feature path that does not exist, or `active.md` says tests pass while
the latest run is `FAIL`). Do not fix them: suggest the `sync` operation of
`{{SKILL:redevkit-memanager}}`.

## Gates that apply

None. The status changes nothing.

## Artifacts

None.

## Memory phase 3

None: read-only command, nothing is saved.

## Evidence rule

Every line comes from a file that was read or a read-only command that ran. Unknown values are
shown as `unknown (reason)`. Never report agents as running or tasks as in progress unless a
file says so; never estimate percentages that were not counted.

## Handoff

Suggest one next command from the facts, with the reason. The first row that matches wins:

| Fact | Next |
| --- | --- |
| No memory | `{{CMD:redevkit-new}}` |
| G5 reached, not answered | Answer the G5 question (`{{CMD:redevkit-test}}` presents it again for the Test cycle, `{{CMD:redevkit-verify}}` for the Correction cycle) |
| No active feature, and `- Unverified:` lists one | `{{CMD:redevkit-verify}}` (it makes a listed feature active) |
| No active feature, pending assessment | `{{CMD:redevkit-brainstorm}}` |
| No active feature, parked post-quantum audit | `{{CMD:redevkit-plan}}` with the parked report's path |
| No active feature | `{{CMD:redevkit-plan}}`. To deploy a project that has no feature: the latest run of `specs/verification.md` approved the current code → `{{CMD:redevkit-deploy}}` (user-triggered); it failed on this code → the next step it recorded; anything else → `{{CMD:redevkit-verify}}` |
| Plan not approved | By what waits, per `{{SKILL:redevkit-specify}}` › Approval: `pending: enhance` in `spec.md` → `{{CMD:redevkit-enhance}}`, whose step 4 asks for it; `pending: plan`, or a plan never approved → `{{CMD:redevkit-plan}}`. Without the field, enhance only when the newest phase of `tasks.md` is an Enhancement phase with no `[X]` task, or for a lightweight spec (`mode: light` per `{{SKILL:redevkit-specify}}` › Light mode) whose `tasks.md` has no `[X]` task |
| Open `[ ]` tasks that can run (any phase, including Enhancement and Convergence) | `{{CMD:redevkit-create}}` |
| Only blocked `[!]` tasks and their dependents remain | Resolve what each blocked task needs, then `{{CMD:redevkit-create}}` `--retry-blocked`; or `{{CMD:redevkit-plan}}`. A `product-defect` of the latest test run on the current code does not wait for them: `{{CMD:redevkit-debug}}` for it, unless the debug command already judged it `not-implemented` (the `assessment.md` of its bug says so and names that run: it waits for those tasks too) or a row below names another way |
| Latest test on the current code is `FAIL` with `test-defect` left and no `environment` class (also after a `failed` verify) | Answer the question it names (a spec decision, or how to test a scenario still `MISSING`; for the one of `loops.md` § Verdict `invalid`, the answer names the next command), then the command that runs that test again: `{{CMD:redevkit-verify}}` when the run's Scope is `global` (its step 1 never reuses a `FAIL`), otherwise `{{CMD:redevkit-test}}` |
| The `assessment.md` of a bug has **Outcome** `test-defect` or `environment`, or `invalid`, or `undetermined` (it did not reproduce), and its **Test report** line names the latest test run, a `FAIL` (the debug handed it back without changing code) | `environment` → fix what it names first. `invalid` → the next command of its reason in `loops.md` § Verdict `invalid`; for expected behavior, the question while it is open (its answer names the next command), never the debug command without that answer. Then, and for the other outcomes, the command that runs that test again: `{{CMD:redevkit-verify}}` when the run's Scope is `global`, otherwise `{{CMD:redevkit-test}}` |
| Latest verify is `failed` and the code did not change after it | The next step that run recorded (usually `{{CMD:redevkit-debug}}`; `{{CMD:redevkit-verify}}` when its debug ended `undetermined`; when it ended `invalid`, as the row above says) |
| Latest test on the current code is `FAIL` | By its failure class: `environment` → fix it, then `{{CMD:redevkit-verify}}` when the run's Scope is `global`, otherwise `{{CMD:redevkit-test}}`; `not-implemented` → `{{CMD:redevkit-create}}`; `product-defect` → `{{CMD:redevkit-debug}}` |
| Failing scope `spec` or `global` and the code changed after that run (a debug ran) | `{{CMD:redevkit-test}}` for `spec`, `{{CMD:redevkit-verify}}` for `global` |
| No test on the current code | `{{CMD:redevkit-test}}` |
| `converged+verified` on the current code, not `invalidated`, and no Unverified feature | `{{CMD:redevkit-deploy}}` (user-triggered), or `{{CMD:redevkit-plan}}` for the next feature (with the parked post-quantum audit's path when one exists) |
| Test `PASS` on the current code | `{{CMD:redevkit-verify}}` (the only way to the deploy), or `{{CMD:redevkit-plan}}` for the next feature |
