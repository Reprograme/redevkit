---
name: redevkit-converge
description: Compare code with spec, plan and tasks; append gaps as Convergence tasks.
---

# redevkit-converge

Internal phase. Closes the gap between what the feature's artifacts ask for and what the
code does. Called by `{{CMD:redevkit-verify}}` as its step 2. It assesses the current
code only: no git history (one exception in step 3), no branch comparison.

## Input (from the calling command)

- Feature directory (default: the active feature in `.redevkit/memory/active.md`).
- The `tasks.md` that receives appended tasks: the feature's own by default; the active
  feature's when `{{CMD:redevkit-verify}}` converges an Unverified feature.
- The convergence round (`first` or `later`), when `{{CMD:redevkit-verify}}` passes it: it
  decides the round once per run, before its first call (step 6).

## Prerequisites

`spec.md`, `plan.md` and `tasks.md` are required, except that a lightweight spec from the
enhance command (D55; `mode: light`, rule in `{{SKILL:redevkit-specify}}` › Light mode) has no
`plan.md`: then compare against `spec.md`, `tasks.md` and
`.redevkit/memory/tech.md`/`system.md`. If a required file is missing, stop and name the step
of `{{CMD:redevkit-plan}}` that produces it; produce no partial output. Read
`.redevkit/memory/constitution.md` as governing constraints; if it is still an unfilled
template, skip the constitution checks and say so.

## Append-only contract

The only write this phase may make is appending one new
`## Phase N: Convergence` (`## Fase N: Convergência` in pt-BR) section at the end of the
receiving `tasks.md` (Input), or, when an earlier call of the same verify run already appended
that run's section, adding tasks at its end, which is still the end of the file (step 6). It
must not:

- modify `spec.md` or `plan.md`;
- rewrite, renumber, reorder or delete any existing task, including earlier Convergence
  phases;
- create, modify or delete application code (the appended tasks are for
  `redevkit-implement`).

When nothing remains, `tasks.md` stays byte-for-byte unchanged (no empty header).

## Steps

1. **Load intent** (progressive): from the spec, FR-/SC- items that need buildable work,
   user stories and acceptance scenarios (`US1.2`), edge cases; from the plan, decisions,
   data model, contracts and named files; from `tasks.md`, IDs, phases and paths; from the
   constitution, MUST and SHOULD statements and the `**TDD**` line.
2. **Bound the scope.** The files named in the plan and tasks, plus a keyword search for each
   requirement's concepts. Do not assess beyond what the artifacts define.
3. **Assess the code.** Every existing task is part of the intent, checked or not: a `[X]`
   is a claim, not evidence. Judge a task by the outcome it describes, not by the literal
   wording of a test-first `VERIFY:` ("the test fails before the implementation" was true
   when it was observed; a test that passes now is the expected end state, not a gap). Check current behavior against the intent, reading the code
   and running the relevant tests when they exist. Record a finding only for a gap:
   - `missing`: the work is absent;
   - `partial`: it exists but does not fully satisfy the requirement;
   - `contradicts`: it conflicts with the intent or a constitution MUST;
   - `unrequested`: code not called for by the artifacts (surfaced for review in the report
     only: it never becomes a task and never blocks `converged`; converge never deletes
     code).

   With little or no code yet, the whole specified scope is `missing`.

   A `[X]` task with an indented `MANUAL` or `SKIPPED` note (format in
   `{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Manual checks) has a part that is
   a pending check, not a gap (a human check, a check whose tool is not installed, or an advisory
   audit finding the code cannot resolve): do not reopen the task and do not append a Convergence
   task for it; it stays under Not verified. Revalidate only its agent-runnable part, as for any
   `[X]`; an audit that still reports that advisory finding is the expected state (same file ›
   Advisory audit findings).

   A blocked task with a `REPLACED` note (same file › Blocked tasks) is no intent and covers no gap: the
   tasks it names are judged in its place.

   **What the feature did not touch.** A constitution violation in behavior that no feature in scope built
   or changed (an older route in a file where the feature added another one), or that the approved spec leaves out of scope as a known
   problem, existed before: it is no finding, gets no task and does not
   stop at G3. List it as **pre-existing** in the report, with its evidence. When the project has a `converged+verified` run and git
   knows its Commit, the violation must not be new since then (`git diff <Commit>` on that file, the one
   exception to "no git history"; an untracked file is new): code written outside any feature is judged. What
   an earlier verification or plan of any feature already lists or accepted is not new, whatever the diff
   shows. With no such run or no git, the tasks and the bug fixes of the features decide alone. What the feature built or
   changed is always judged, and so is a requirement of its spec that the old behavior breaks.

   A gap already covered by an open `[ ]` or blocked `[!]` task (in an existing Convergence
   phase or anywhere else in `tasks.md`) is not a new finding: list it in the report with
   that task ID (for example "covered by T042", or "covered by blocked T042") and do not
   append it again.

   When the receiving `tasks.md` is another feature's (an Unverified feature analyzed by the
   verify), only an open or blocked task of the **receiving** file covers a gap, since the
   create command runs the active feature's tasks only. A gap covered only by a task of the
   analyzed feature's own `tasks.md` is a new finding: append one task that carries it (same
   description, paths, persona and VERIFY, citing `specs/<feature>/tasks.md` and the original
   ID, for example "carries 004-cart T010"; a blocked original is carried as `- [!]` with its
   `BLOCKED` note). A carried task that is still open or blocked covers the gap afterwards: it
   is never carried twice.

   A change of the analyzed feature that waits for approval (its `spec.md` has a `pending` field;
   `{{SKILL:redevkit-specify}}` › Approval) is not intent yet, and the receiving file's approval
   does not cover it: carry none of its tasks and record no finding for it, or G2 would be skipped.
   With `pending: enhance` that change is the Enhancement phases with no `[X]` task and their
   sections of the spec; with `pending: plan`, what the later clarifications or the revision
   changed. When you cannot tell whether a gap belongs to the change, it does. List all of it as
   **waiting for approval**, with the command that approves it.
4. **Assign severity.** CRITICAL: violates a constitution MUST (not a pre-existing one, step 3), or a `missing`/`contradicts`
   gap that blocks a P1 story. A violation the user accepted in the plan's Complexity Tracking
   (`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Accepted violation) is not a
   finding, for what its row covers. HIGH: `missing` or `partial` on a core requirement, or any
   other `contradicts` on a requirement, a success criterion or an acceptance scenario. MEDIUM:
   `missing` or `partial` on a secondary requirement, a gap against a plan decision that changes
   behavior or architecture, or `unrequested` with unclear justification. LOW: polish, that is any
   other gap, and low-risk `unrequested`. A missing, partial or contradicted FR, SC or acceptance
   scenario is never LOW.
5. **Show the findings** before writing anything:

   ```markdown
   ## Convergence Findings

   | ID | Gap type | Severity | Source | Evidence | Remaining work |
   | --- | --- | --- | --- | --- | --- |
   | F1 | missing | HIGH | FR-008 | no score persistence in src/services/score.ts | Persist scores |
   ```

   Add the counts: requirements and acceptance criteria checked, plan decisions checked,
   constitution principles checked (or "skipped - template"), findings by gap type and by
   severity. In a later round (step 6) write `polish, no task` in Remaining work of each LOW
   finding.
6. **Append or report converged.** First tell which round this is. It is the **first**
   convergence round when the receiving `tasks.md` has no `## Phase N: Convergence` section
   yet (only the verification writes that section, through this phase or the audit fix policy
   of the verify, so it is the round counter), and a **later** round when it has one, whatever
   that section holds (in pt-BR artifacts the heading is `## Fase N: Convergência`). When the caller passes the round (the verify decides
   it once per run, before its first call, and passes the same value for every feature in
   scope), use that value: a section an earlier call of the same run appended does not make
   the round later, and this call adds its new tasks at the end of that section (still at the
   end of the file) instead of appending another one. CRITICAL, HIGH and MEDIUM
   findings become tasks in every round. LOW findings become tasks in the first round only: in
   a later round a new LOW finding is **polish**, not a gap. It gets no task, it is listed in
   the report under Polish (not blocking), and it never changes the outcome. Without this
   limit each round could find a smaller LOW gap and the loop would run until G5.
   - **New findings** (`tasks_appended`): next ID = highest `T` number + 1; next phase number =
     highest phase number + 1, unless an earlier call of the same verify run already appended
     this run's section: then add the tasks at its end, with no new heading. Write one task per finding except `unrequested` and, in a
     later round, LOW (polish); CRITICAL and constitution findings first, following
     the grammar in `{{SKILLDIR:redevkit-tasks}}/references/task-format.md`. Choose the
     persona with `{{SKILL:redevkit-route}}`. Put the trace and gap type in the description:

     ```markdown
     - [ ] T042 [US1] Persist scores per FR-008 (missing) — src/services/score.ts — @backend-specialist — VERIFY: `npx --no-install vitest run tests/integration/score.test.ts` passes
     ```

     When a gap has no test yet and TDD is required, add the failing-test task before its
     fix task.
   - **Only gaps already covered** (`tasks_open`): do not touch `tasks.md`; report the
     covering task IDs. This still counts as gaps for the caller.
   - **No gaps at all** (`converged`): do not touch `tasks.md`; report "Converged: the
     implementation satisfies the spec, plan and tasks", with the counts. Polish findings do
     not count as gaps: with only polish left (a later round) the outcome is `converged`, and
     the report lists the polish.

## Report to the caller

- Outcome: `converged`, `tasks_appended` (with the phase number and task IDs appended) or
  `tasks_open`.
- The findings table and counts.
- The convergence round (`first` or `later`) and, in a later round, the Polish (not blocking)
  list: the LOW findings that got no task, each with its evidence. The caller records it in
  its report.
- Gaps skipped because an open `[ ]` or blocked `[!]` task already covers them, with the task IDs.
- What waits for approval in the analyzed feature, the active one included (step 3), with no effect
  on the outcome: the caller lists it under Not verified.
- CRITICAL constitution findings: gate G3, the calling command stops for the user.
- The pre-existing violations (step 3), with no effect on the outcome: the caller lists them under
  Not verified, each as a known risk to treat in a feature of its own.
- Next step: `tasks_appended` or `tasks_open` → the calling command hands off to the create
  command, which implements the open Convergence tasks; `converged` → continue the
  verification.
