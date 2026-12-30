---
name: redevkit-create
description: Implement the approved tasks of the active feature, one persona per task, tests first.
short-description: Implement the approved feature tasks
argument-hint: "[specs/NNN-name] [--auto] [--max-subagents <n>] [--retry-blocked] [task range, e.g. T001-T020]"
---

# redevkit-create

**Input:** {{ARGS}}

Flags: `--auto` continues to the test command at the end, unless a task is blocked or the
requested range leaves open tasks outside it.
`--retry-blocked` tries the blocked `[!]` tasks again. Optional task range or phase name
limits the run; default is every open task. `specs/NNN-name` builds that feature: one that was
approved and is not the active one (Preconditions). Write artifacts in {{LANG}}; answer the user in
the user's language.

## Purpose

Build a new feature, including scaffolding, from its approved `tasks.md` (D23). The
orchestrator gives each task to the persona named in it, user story by user story, tests
first. Ends with a light verification (D25) and hands off to the test command.

## Preconditions

- The input names a feature that is not the active one: when its `spec.md` has `status: approved` and no
  `pending` field, make it active (step 10 and › Approval of `{{SKILL:redevkit-specify}}`: it keeps its
  approval) and go on; otherwise the next item applies to it.
- An active feature in `active.md` with `- Plan approved: <date>` (set at G2 by the plan
  command, or by the enhance command at its step 4). If it says `no`, or the feature's `spec.md`
  has a `pending` field in its front matter (a change nobody approved, whatever the line says),
  offer `{{CMD:redevkit-plan}}`, or `{{CMD:redevkit-enhance}}` for `pending: enhance`
  (`{{SKILL:redevkit-specify}}` › Approval), and stop.
- `spec.md` and `tasks.md` exist in `specs/NNN-short-name/`, and `plan.md` too, except for a
  lightweight spec of the enhance command (D55; `mode: light`, rule in
  `{{SKILL:redevkit-specify}}` › Light mode): then the technical context comes from `tech.md`
  and `system.md`. Without the `plan.md` of a full spec, offer `{{CMD:redevkit-plan}}` and stop.
- UI tasks: `DESIGN.md` exists at the project root. If not, return to the plan's DESIGN.md
  gate; for an Enhancement phase, whose approval already covered its creation (step 4 of the
  enhance command), write it now with `{{SKILL:design-spec}}`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md`, the invariants in
`system.md`, `tech.md` (build, test and lint commands), `constitution.md`, and in that same
message `spec.md`, `tasks.md` and `plan.md` when present. Print
`📖 Memory loaded. Last entry: YYYY-MM-DD.` The other files of the feature wait for step 3: they
are loaded once, in one wave, when step 1 has shown that there are tasks to run.

No session subagent limit yet, or a new one in the input: in that same message read
`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md` and settle it before step 1,
also in `--auto`.

## Questions

Ask only what changes scope or architecture, one question at a time, at most 3 options with
the recommended one first and marked "(Recommended)", at most 5 questions in this run. Record
every assumption in `tasks.md` (note under the task) or in the final summary. Personas never
ask the user: they return their question to the orchestrator, which asks or, in `--auto` or
non-interactive runs, adopts the recommendation and records it, except at gates.

{{ASK}}

## Steps

### 1. Check readiness

- Open domain-checklist items are reported by `{{SKILL:redevkit-implement}}` as one warning;
  they do not stop this command.
- Detect the next open task (`- [ ]`) honoring the requested range. Blocked tasks (`- [!]`)
  and the tasks that depend on them are skipped: a blocked task runs again only with
  `--retry-blocked`, when the input names it, or when the user says what it needed is
  resolved. One with a `REPLACED` note is closed: never run it, and do not count it as blocked.
- No open task in the range and none blocked: nothing to implement. Say so, skip steps 2–4
  and hand off as "all tasks done" when no open task is left in the file (with `--auto`, the chain
  still continues to the test command). With a range or phase name, open tasks outside it stop the
  chain: report them and hand off as "open tasks".
- Nothing can run because only blocked tasks and their dependents remain: do not start.
  Report each blocked task with its `BLOCKED` note and hand off as "blocked".

### 2. Scaffolding (new application)

When `plan.md` records an `app-builder` template, the Setup tasks of step 3 follow
`{{SKILL:app-builder}}` and that template: their briefs name both files. The scaffold runs once, in
the task that names it. Scaffold into a new subfolder and move
the app to the project root, as its Application Root section says. If the
scaffold would overwrite existing files, stop for confirmation (G4).

### 3. Implement phase by phase

Before the first task, Read `{{SKILL:redevkit-implement}}`, `{{SKILL:redevkit-orchestrate}}`
and `{{SKILLDIR:redevkit-orchestrate}}/references/briefs.md`, then follow them; this outline
does not replace them. Read them in one message, together with what the tasks in scope need of
`research.md`, `data-model.md`, `contracts/`, `quickstart.md` and, for UI tasks, `DESIGN.md`: a
file that a task names, touches or depends on (in doubt, read it). Those phases never read again
what this command read. The outline:

- Order: Setup → Foundational → US1..n → Polish, then the appended phases (Enhancement,
  Convergence) in file order. A phase starts when every task of the previous one is `[X]`,
  blocked `[!]`, or skipped because it depends on a blocked task (a skipped task stays `[ ]`). Only
  the tests of the next one or two user stories may be written before that, while the current story is implemented
  and inside the requested range (orchestrate step 4); stories are implemented one at a time.
- Each task goes to the persona in its `@persona` field, for example
  {{DELEGATE:backend-specialist}} for a `@backend-specialist` task. The orchestrator passes
  the task line, the project rules that bind it, the relevant spec and plan excerpts, the reference files the plan's Domain
  Routing gives its part and the files involved; it never delegates the understanding of the
  feature. With the delegation tool available, it never runs the tasks itself in the persona's
  role. A brief for a part that Domain Routing gives reference paths lists those paths (less
  those orchestrate step 5 leaves out), with
  the instruction to read them before changing code. When the plan gives none, they come from
  `{{SKILL:redevkit-route}}` (orchestrate step 5). The delegation sets no model: the persona
  runs on the session's model unless the user named another for subagents.
- Consecutive tasks of one persona go in one brief, each with its own evidence and mark. Tasks
  marked `[P]` whose files are disjoint from the other tasks of the phase run in parallel;
  everything else runs in order.
- **TDD (D37):** in each user story, write its tests first, run them and record that they
  fail for the expected reason; then implement until they pass, within the
  retry budget of `{{SKILL:redevkit-orchestrate}}` (blocked tasks follow its policy). Skip only when the
  constitution waives TDD by amendment.
- UI tasks build against the tokens and components in `DESIGN.md`.
- Mark a task `[X]` only after its `VERIFY:` criterion was observed (command and result);
  the exception is a part of the VERIFY that only a person can make (a `MANUAL` note) or that
  needs a tool that is not installed (a `SKIPPED` note), per
  `{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Manual checks. A
  Convergence task that carries another feature's task ("carries <feature> T0NN") also
  marks that original `[X]` in its own `tasks.md` (the only edit there). A task still failing when its retry budget is spent is marked `[!]` with its `BLOCKED` note
  (`{{SKILL:redevkit-orchestrate}}` step 7), except a Convergence task for an advisory audit
  finding when only the finding remains: it ends `[X]` with a `MANUAL` note
  (`{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Advisory audit findings), and so does
  the page audits task of the Polish phase. It is never left as a plain `[ ]`.
- A task that would violate the constitution stops the run (G3), except for what a violation the
  user accepted in the plan covers (`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` §
  Accepted violation). A destructive or
  irreversible action (deleting files or data, dropping tables, rewriting history) needs
  explicit confirmation (G4).

### 4. Light verification (D25)

On the files changed in this run, with evidence (once: cite the implement phase's run
only when no file changed after it):

1. Build (or type check) with the command from `tech.md`.
2. The tests touched or added in this run, by path. Tests written ahead for a story whose
   implementation did not start are left out and reported as waiting for their story: they are never
   a failure of this run.
3. Lint on the changed files.

A failure caused by this run's work is fixed now (same task, same persona), within the retry
budget of `{{SKILL:redevkit-orchestrate}}`; one still failing after it, and anything else, is
recorded in `active.md` › Known issues and left for the test command. This is not the full suite.

### 5. Summary

Report tasks done per phase (`[X]`/total), files changed, light verification results, open
tasks, blocked tasks (ID, reason, what each needs), checks left (`MANUAL` and `SKIPPED`
notes, with the install command of each missing tool) and assumptions taken.

## Gates that apply

| Gate | Where |
| --- | --- |
| G3 | Step 3, a task would violate the constitution beyond what the user accepted in the plan |
| G4 | Steps 2 and 3, overwriting files, deleting data or any irreversible action |

## Artifacts

- Application code and tests at the paths named in the tasks.
- `tasks.md` with completed tasks marked `[X]`, blocked tasks marked `[!]` with their note,
  and notes on assumptions.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `active.md` (phase `implementation`, progress per
phase, what works, what is missing, next steps), `changelog.md` (Unreleased › Added),
`tech.md` when dependencies or commands were added, `system.md` when a new pattern appeared
(invariants only after confirmation), `MEMORY.md`. Print `💾 Memory updated (files).`

## Evidence rule

Every `[X]` and every "passes" in the summary is backed by a command that ran and its observed
result (exit code, test counts). The failing-test step of TDD is evidenced too. Never report a
task as done because the code "should work".

## Handoff

- All tasks done → `{{CMD:redevkit-test}}` to map scenarios to tests and run the spec's tests.
- Open tasks that can still run (a range was given, or the run was interrupted) →
  `{{CMD:redevkit-create}}` again (or the remaining range).
- Blocked tasks → no command repeats on its own. Ask, with the blocked list as evidence:
  resolve what a task needs and run `{{CMD:redevkit-create}}` `--retry-blocked`
  (Recommended when the need is concrete), revise the plan with `{{CMD:redevkit-plan}}`, or
  go on to `{{CMD:redevkit-test}}` knowing those behaviors will fail as `not-implemented`.
  Never hand off to this command again while nothing changed.
- `--auto`: no blocked task and no open `[ ]` task left → continue with `{{CMD:redevkit-test}}`
  `--auto`. Any blocked task → the chain stops here with the blocked list; it needs the user.
  With a range or phase name that leaves open tasks outside it → the chain stops here too and
  lists them: the range is the user's limit, and the commands after this one would send the rest
  back to a create without it.
