---
name: redevkit-implement
description: Execute tasks.md phase by phase with TDD, delegating tasks to personas.
---

# redevkit-implement

Internal phase. Executes the active feature's `tasks.md`. Called by
`{{CMD:redevkit-create}}` and `{{CMD:redevkit-enhance}}` (and for appended Convergence tasks
after `{{CMD:redevkit-verify}}` reports gaps).

The task format, phase headings and TDD rule are defined in
`{{SKILLDIR:redevkit-tasks}}/references/task-format.md`; the phases here are exactly the
phases of that format (T4).

## Input (from the calling command)

- Feature directory (default: the active feature in `.redevkit/memory/active.md`).
- Scope: all unchecked tasks (default), one phase, or a list of task IDs. Blocked `[!]`
  tasks are in scope only when the caller says to retry them.
- `--auto` flag, if the command runs in auto mode.

## Prerequisites

`tasks.md` and `spec.md` are required. `plan.md` is required too, except for a lightweight spec
created by the enhance command (D55; `mode: light`, rule in `{{SKILL:redevkit-specify}}` › Light
mode): then continue and take the technical context from `.redevkit/memory/tech.md` and
`.redevkit/memory/system.md`. If a required file is missing, stop and point the caller to
`{{CMD:redevkit-plan}}`.

**One wave, what the scope needs.** What the caller already read in this run (the memory files,
`spec.md`, `tasks.md`, `plan.md`) is not read again. Once step 2 shows there are tasks to run, read
in one message what is still missing of `spec.md`, `.redevkit/memory/constitution.md` and
`.redevkit/memory/tech.md` (build, test and lint commands) and what the tasks in scope need:
`DESIGN.md` for UI tasks, `data-model.md` for entities and storage, `contracts/` for an interface a
task implements or calls, `quickstart.md` for flow tests and the page audits, `research.md` for a
decision the plan cites. In doubt, read it: a brief that misses a decision costs a retry.

## Steps

### 1. Checklists (read-only)

Never change checklist markers.

- **`checklists/requirements.md`** (spec quality): count `[ ]` and `[x]`. If any item is
  unchecked, ask: stop and fix the spec (Recommended), or proceed. In `--auto` or
  non-interactive runs, proceed and record the open items as an assumption: this checklist is
  not a gate, so it is the exception to adopting the recommendation.
- **Domain checklists** (`checklists/<domain>.md`) are informational. If any has open
  items, show ONE warning at the start listing them per file (checklist, open count, item
  IDs), then continue: do not stop and do not ask. The verify command lists them under Not
  verified.

{{ASK}}

### 2. Parse `tasks.md`

Phases in file order: Setup, Foundational, US1..n, Polish, then any appended phase
(Enhancement, Convergence). For each task: ID, `[P]`, `[USn]`, paths, persona, VERIFY and
state: open `[ ]`, done `[X]` or blocked `[!]` (with its `BLOCKED` note). Read whether TDD is required (`**TDD**` line in the constitution).

### 3. Ignore files

Before the first Setup task, make sure ignore files match the stack in the plan:
`.gitignore` when `git rev-parse --git-dir` succeeds, `.dockerignore` when Docker is used,
and the linter or formatter ignore settings that exist. Append missing essential patterns
(dependencies, build output, logs, `.env*` followed by `!.env.example`); never remove user
entries. In `.gitignore` the last matching line wins: when you add `.env*`, repeat below it
`!.env.example` and every other `!.env…` exception the file already had. The example file is
versioned, the secrets are not: `git check-ignore --no-index .env .env.example` prints only `.env`.

### 4. Execute phase by phase

A phase starts when every task of the previous one is `[X]`, blocked `[!]`, or skipped because
it depends on a blocked task (a skipped task stays `[ ]`, step 7). The one exception is the test
sub-section of the next one or two user stories, written while the current one is implemented
(`{{SKILL:redevkit-orchestrate}}` step 4). Within a phase:

- Delegate each task to its `@persona` through `{{SKILL:redevkit-orchestrate}}`, which puts
  consecutive tasks of one persona in one brief. Pass the
  task line, the project rules that bind it (the persona does not open the constitution again), the
  spec and plan excerpts it needs, the reference files the plan's Domain
  Routing gives its part (without a plan, or when it does not cover the part, the ones the route
  phase returns: orchestrate step 5), the files it touches and its VERIFY criterion. Never delegate the
  understanding of the task: the coordinator reads the context first and writes a
  self-contained brief.
- Run `[P]` tasks in parallel only when their paths are disjoint; tasks that touch the
  same file run in order.

### 5. TDD in each user story phase

When TDD is required:

1. Run the tests sub-section tasks: the persona writes the tests.
2. Run the story's tests, with the short limits of a red run (orchestrate step 7), and confirm they
   **fail** for the expected reason (missing behavior, not a syntax or import error). For browser
   tests this is the only red run: their writer only lists them. Tests written
   ahead are confirmed here too, once the previous story is green, or its remaining tasks are
   blocked or skipped. Keep the command and the failure summary as
   evidence. A test that already passes does not test the new behavior: fix the test
   before continuing.
3. Run the implementation tasks.
4. Run the story's tests and confirm they **pass**. Keep the command and the result. A
   failure follows the retry and blocked-task rules in step 7.

### 6. Mark progress

Change `- [ ]` to `- [X]` for a task only after its VERIFY criterion was observed. The one
exception is a part of the VERIFY that only a person can make, or that needs a tool that is
not installed: the task becomes `[X]` once the rest is observed, with a `MANUAL` or `SKIPPED`
note (`{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Manual checks; an advisory audit
finding the code cannot resolve ends the same way, › Advisory audit findings, and so does the page
audits task). Save
`tasks.md` as each task or group returns, and report progress then.

### 7. Failures

Retries and blocked tasks follow `{{SKILL:redevkit-orchestrate}}`: at most 2 attempts per
task (the first try plus one corrected brief); then the task is marked `[!]` in `tasks.md`
with its `BLOCKED` note (format in `{{SKILLDIR:redevkit-tasks}}/references/task-format.md`),
the tasks that depend on it are skipped, and independent work continues. Report every
blocked task with the error, context and what it needs. A run that completes no task and
leaves only blocked tasks and their dependents ends with that report: the caller never hands
off to itself. A detected violation of a constitution MUST principle is gate G3: stop and
report, unless the user accepted it in the plan
(`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Accepted violation). Destructive or
irreversible actions (deleting data, rewriting history, dropping tables) are gate G4: ask
the user first. Never commit.

### 8. Light verification (D25)

After the last task in scope, check with evidence:

- build (the build command in `tech.md` or the plan);
- the tests touched by this run, by path. Tests written ahead for a story whose implementation did
  not start are left out: report those files as waiting for their story, never as a failure of this
  run;
- lint on the changed files.

This is the caller's light verification, done once: a check that already ran on these same files,
with nothing changed after it, is cited, not repeated. Each item is `PASS` with the command and its observed result, `FAIL` with the output
summary, or `SKIPPED (reason)`; never `PASS` without a command that ran. A failure caused by
this run's work is fixed now (same task, same persona), within the retry budget of step 7; one
still failing after it, and anything else, goes to the report for the caller to record in
`active.md` › Known issues.

## Report to the caller

- Tasks completed per phase (`[X]`/total), the tasks left, the blocked tasks (`[!]`) and the
  checks left (`MANUAL` and `SKIPPED` notes).
- TDD evidence per story: failing run, then passing run (commands and summaries).
- Light verification table with evidence.
- Files changed, personas used, blockers and gates hit.
- Progress for the command's memory save (`active.md`: phase and progress).
