---
name: redevkit-enhance
description: Change existing code - spec delta and appended tasks, same engine as create; big changes go to plan.
short-description: Change an existing feature
argument-hint: "[--auto] [--max-subagents <n>] <change description>"
---

# redevkit-enhance

**Input:** {{ARGS}}

Flags: `--auto` adopts recommendations and, after the approval at step 4 (G2), continues to
the test command. The rest of the
input describes the change. Write artifacts in {{LANG}}; answer the user in the user's
language.

## Purpose

Change something that already exists (D23): record the change as a dated delta in the
feature's spec, append tasks, then implement them with the same engine as the create command
(orchestrator, personas, TDD). A big change is redirected to the plan.

## Preconditions

- Memory initialized (`.redevkit/memory/constitution.md` exists). If not, suggest
  `{{CMD:redevkit-new}}` and stop.
- There is existing code to change. If the project is empty, suggest `{{CMD:redevkit-plan}}`.
- Templates resolve per T10: `.redevkit/templates/overrides/<name>` if it exists, otherwise
  `.redevkit/templates/<name>`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md`, the invariants in
`system.md`, `tech.md`, `constitution.md`. Print
`📖 Memory loaded. Last entry: YYYY-MM-DD.`

No session subagent limit yet, or a new one in the input: in that same message read
`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md` and settle it before step 1,
also in `--auto`.

## Questions

Ask only what changes scope or architecture, one question at a time, at most 3 options with
the recommended one first and marked "(Recommended)", at most 5 questions in this run. Record
every assumption in the spec delta. Personas never ask the user: they return the question to
you. In `--auto` or non-interactive runs, adopt the recommendation and record it as an
assumption, except at gates.

{{ASK}}

## Steps

### 1. Understand the current state

Analyze the affected area together with the memory (invariants, stack, conventions). Expect
back: affected files, dependencies, risks, and conflicts with the current stack or invariants (for
example "use Firebase" in a PostgreSQL project). Warn about each conflict and ask how to proceed
before going on.

- The area (the files the request names and those a search for its terms finds, with their tests)
  has at most 15 source and test files: analyze it yourself, reading them in one message, by the
  Dependencies and Risk factors lists of `{{PERSONA:code-archaeologist}}` § Analysis report format
  (`{{SKILL:redevkit-route}}` § Small read-only work).
- More: {{DELEGATE:code-archaeologist}}.

### 2. Locate the feature and draft the delta

Search `specs/` for the feature the change belongs to (spec titles, user stories, paths in
`tasks.md`, the active feature in `active.md`). Then read what waits for approval in it
(`{{SKILL:redevkit-specify}}` › Approval). The first line that applies wins:

- **`pending: plan`, or a plan never approved as `{{SKILL:redevkit-specify}}` › Approval defines
  it** (no `pending` field, and it does not read as `pending: enhance`): this command cannot approve that. Hand off to
  `{{CMD:redevkit-plan}}` with the feature folder and this change, and end the run.
- **This change is already written** (`pending: enhance`: an earlier non-interactive run ended at
  step 4): make that feature active when it is not, as below, then go to step 4 with the delta and
  the tasks; never draft them again, except the open tasks that a later clarification of `spec.md`
  made obsolete, which are redrafted first.
- **Feature exists**, and neither line above applies: draft a dated section in its `spec.md` —
  `## Enhancements` › `### YYYY-MM-DD — <title>` with changed or added requirements,
  acceptance scenarios and assumptions. The scenarios of an existing story continue its numbering, so
  that `US1.3` never names two. Draft the tasks for `tasks.md` under
  `## Phase N: Enhancement YYYY-MM-DD`, following the rules of `{{SKILL:redevkit-tasks}}`
  (grammar, TDD first, `@persona` from `{{SKILL:redevkit-route}}`, numbering continues).
  Completed tasks are never rewritten. In `pt-BR` artifacts the headings are
  `## Melhorias` › `### AAAA-MM-DD — <título>` and `## Fase N: Melhoria AAAA-MM-DD`. If that
  feature is not the active one, make it active in `active.md` (`- Feature:`, which also
  starts new loop lines and moves the previous feature to the Unverified list as
  `{{SKILLDIR:redevkit-test}}/references/loops.md` defines, judged on the previous feature's
  `- Plan approved:` line), then set `- Plan approved: no` until step 4: the date on that
  line belonged to the previous feature.
- **No feature (D55):** create a lightweight spec with the light mode of
  `{{SKILL:redevkit-specify}}` (next `NNN`, template, only what the change needs: summary, the
  change's user story, acceptance scenarios, requirements delta, assumptions). Tasks follow `{{SKILL:redevkit-tasks}}` for the change only.
  No `plan.md` is written: the technical context comes from `tech.md` and `system.md`, and
  the `mode: light` that phase writes in the front matter of `spec.md` tells every later phase
  so.
  Record it as the active feature in `active.md` (`- Feature: specs/NNN-short-name`,
  `- Plan approved: no` until step 4); the specify phase handles the loop lines and the
  Unverified list.

### 3. Big-change check

The change is big when any of these holds: a new user story with its own flows or actors, a
data model change, an architecture change, a breaking public contract change (changing or
removing API, CLI, schema or event behavior that consumers already rely on), or about 10
tasks or more. Then ask: run the full plan (Recommended) or continue as an enhancement.
Choosing the plan hands the feature folder and the drafted delta to `{{CMD:redevkit-plan}}` as its
input, which revises that feature and opens no new one, and ends this run.

A small, backward-compatible addition on an existing surface (a new endpoint, an optional
field, a new flag) with fewer than about 10 tasks is **not** big: continue as an enhancement
without asking. When the size is borderline and the user invoked this command, recommend
continuing as an enhancement.

### 4. Approve the change plan

Check the delta against the constitution first: a delta that breaks a principle stops at G3,
also when the user asked for it (skipping the Test-First tests, for example: only an amendment,
G1, waives a principle), and the G3 stop is reported apart from the approval below. A delta that
stays inside a violation the user already accepted in the feature's `plan.md`
(`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Accepted violation) breaks nothing; this
command never records a new one: that is a plan revision. Present: affected and new files,
the tasks to append, risks and scope. If the change has UI and `DESIGN.md` is missing, say so and
include its creation (`{{SKILL:design-spec}}`) in what is approved; after the approval, write it
before step 5. Ask for approval (approve (Recommended), request changes or discard,
`{{SKILL:redevkit-specify}}` › Approval). This approval stands in for G2 (for an existing feature and for a lightweight spec),
so it is never adopted as an assumption: the run stops here even in `--auto`. Only the user
approves: in the answer, or in this command's input when the user wrote it there ("I approve
the change plan"). A delta written without that approval always leaves `- Plan approved: no`
in `active.md`: when the line holds a date (an existing feature approved earlier), set it to
`no` before writing, as the plan command does for a revision, so the create command never
runs tasks nobody approved. It also writes `status: draft` and `pending: enhance` in the front
matter of `spec.md`, the mark that stays when another feature becomes active. In a non-interactive run without that approval, write the delta
and the tasks, keep `- Plan approved: no`, implement nothing and end the run reporting that
approval is pending. The approval covers every enhancement of this feature that waits, since the
create command runs all its open tasks: present them all. On approval, check that `- Feature:`
names this feature, write the delta and the tasks to the files, set
`active.md` › `- Plan approved: YYYY-MM-DD` and, in the front matter of `spec.md`, set
`status: approved` (in `plan.md` too, when it exists) and remove `pending`.

### 5. Implement

Same engine as the create command: before the first task, Read `{{SKILL:redevkit-implement}}`,
`{{SKILL:redevkit-orchestrate}}` and `{{SKILLDIR:redevkit-orchestrate}}/references/briefs.md`,
then follow them only on the phases step 4 approved (read them in one message, together with the
files of the feature that the tasks need and you have not read yet; those phases never read again
what this command read) — persona per task, `[P]` in
parallel when files are disjoint, failing tests first (D37), `[X]` only after the `VERIFY:`
criterion was observed. The plan rarely covers this phase, and a lightweight spec has none: the
reference paths of each brief then come from `{{SKILL:redevkit-route}}` (orchestrate step 5).
Destructive or irreversible actions need confirmation (G4).

### 6. Light verification (D25)

On the changed files, with evidence: build or type check, the touched and new tests, lint.
When `redevkit-implement` step 8 already ran a check on this code and no file changed after it,
cite its result instead of running it again, and run only what it did not run.
Fix failures caused by this change, within the retry budget of
`{{SKILL:redevkit-orchestrate}}`; record the rest, and any still failing after it, in
`active.md` › Known issues.

## Gates that apply

| Gate | Where |
| --- | --- |
| G2 | Step 4, the approval of the change plan stands in for it |
| G3 | Step 4 or 5, the change violates the constitution beyond what the user accepted in the plan |
| G4 | Step 5, deleting files or data, migrations that drop data, any irreversible action |

## Artifacts

- `specs/NNN-short-name/spec.md` (`## Enhancements` section) and `tasks.md` (appended phase).
- Lightweight `specs/NNN-short-name/spec.md` + `tasks.md` when no feature existed.
- `DESIGN.md` at the project root, when the change has UI and it did not exist.
- Changed code and tests.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `active.md` (active feature, phase
`implementation`, or `specify` while the approval is pending, progress, Known issues, next steps), `changelog.md` (Unreleased › Changed or Added), `tech.md` and
`system.md` when dependencies or patterns changed (invariants only after confirmation),
`project.md` when the visible scope changed, `MEMORY.md`. Print `💾 Memory updated (files).`

## Evidence rule

Every completed task and every light-verification line shows the command and its observed
result. Conflicts and risks cite the file where they were found.

## Handoff

- Done → `{{CMD:redevkit-test}}` to run the spec's tests against the spec.
- Blocked tasks (`[!]`) → as in `{{CMD:redevkit-create}}`: resolve what they need, revise
  with `{{CMD:redevkit-plan}}` or go on to the test; never repeat this command unchanged.
- Something only the plan can approve waits (step 2) → `{{CMD:redevkit-plan}}` with the feature
  folder and the change.
- Redirected at step 3 → `{{CMD:redevkit-plan}}` with the feature folder and the drafted delta.
- Approval pending (step 4) → no handoff until the user approves; then this command again:
  with the pending delta and tasks already written, it goes to step 4 and records the
  approval (`{{CMD:redevkit-create}}` refuses while `- Plan approved:` says `no`).
- `--auto`: after the approval, continue with `{{CMD:redevkit-test}}` `--auto` (a blocked task stops the chain
  with the blocked list); at step 3 the recommendation
  (plan) is adopted and the chain continues with `{{CMD:redevkit-plan}}` `--auto`, as after the
  step 2 handoff.
