---
name: redevkit-tasks
description: "Generate tasks.md by user story: failing tests first, persona and VERIFY per task."
---

# redevkit-tasks

Internal phase. Turns the active feature's `spec.md` and `plan.md` into an executable,
dependency-ordered `tasks.md`. Called by `{{CMD:redevkit-plan}}` (after the plan and the
`DESIGN.md` gate) and by `{{CMD:redevkit-enhance}}`.

Write the artifact in the project language ({{LANG}}). The line grammar, phase headings and
TDD rule are in [task-format](references/task-format.md): follow it exactly.

## Input (from the calling command)

- Feature directory `specs/NNN-short-name/` (default: the active feature in
  `.redevkit/memory/active.md`).
- Mode: `generate` (default) or `append` (enhance: add a dated phase to an existing file).
- `--auto` flag, if the command runs in auto mode.

## Prerequisites

| File | Need |
| --- | --- |
| `spec.md` | Required: user stories with priorities, acceptance scenarios, FR/SC IDs |
| `plan.md` | Required (stack, structure, Project Type, Domain Routing), except for a lightweight spec from the enhance command (D55; `mode: light`, rule in `{{SKILL:redevkit-specify}}` › Light mode): use `.redevkit/memory/tech.md` and `system.md` |
| `.redevkit/memory/constitution.md` | Required: principles and the `**TDD**` line |
| `data-model.md`, `contracts/`, `research.md`, `quickstart.md` | Optional |
| `DESIGN.md` (project root) | Required when the feature has UI: the plan creates it at its DESIGN.md gate, `{{CMD:redevkit-enhance}}` after the change is approved. The enhance command drafts the tasks before that: when it is missing there, write the tasks and report it |

If `spec.md` is missing, or `plan.md` is missing and the spec is not lightweight, stop and tell
the caller which step is missing. The exception is the draft that the plan command writes beside the
planner (`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Writing in parallel): it starts from
that block of decisions, and is completed from `plan.md` before step 10.

## Steps

1. **Resolve the template.** Use `.redevkit/templates/overrides/tasks.md` if it exists,
   otherwise `.redevkit/templates/tasks.md`. Keep its frontmatter valid: the first line is
   `---`, one `key: value` per line, closing `---`, no blank line inside.
2. **Existing file.** If `tasks.md` exists and mode is `generate`, see Existing tasks.md
   below before continuing.
3. **Load context.** From the plan: stack, Project Type, Search visibility (`not listed` needs a
   task that puts `noindex` on the pages), source structure, Domain Routing
   table, Design Source-of-Truth deltas. From the spec: user stories in priority order,
   acceptance scenarios, FR-/SC- IDs, edge cases. From data-model and contracts: entities,
   constraints, interfaces. From the constitution: MUST principles and whether TDD is
   required or waived. Without a `plan.md` (a lightweight spec), Project Type comes from `tech.md`
   and Search visibility from the spec; when the spec does not say, a page behind a login is
   `not listed`.
4. **Map work to phases.**
   - Phase 1 Setup: project initialization and shared tooling (scaffolding from the
     `app-builder` template when the plan says new app).
   - Phase 2 Foundational: blocking prerequisites for every story (schema, auth framework,
     routing, base config). Nothing story-specific.
   - One phase per user story, in priority order (P1 first). Map each entity, contract,
     screen and service to the earliest story that needs it.
   - Final phase Polish: docs, cleanup, performance, security hardening, `quickstart.md`
     validation. The whole suite belongs to `{{CMD:redevkit-verify}}`, on the final code: a Polish
     VERIFY asks for the affected tests. The quickstart task covers what no automated test covers,
     its setup and run commands included; it never repeats the test commands, which
     `{{CMD:redevkit-test}}` and the verify run. A measurement that lasts a minute or more gets a task
     and a test file of its own, so that running the other tests does not run it.
     A test that fails above a time limit also gets a file of its own, run without other tests
     beside it: a busy CPU makes it fail for nothing. A file of its own is not enough: runners
     execute files in parallel. Set that in the configuration of the runner, so that the test
     command stays one command that still runs everything: in Playwright, a project with
     `workers: 1` and `dependencies` on the others; in Vitest, a project with
     `fileParallelism: false` and a later `sequence.groupOrder`. By path, that Playwright project
     first runs every test of its `dependencies` and does not run when one fails: the VERIFY of the
     timing file is `npx --no-install playwright test --no-deps <file>`, with nothing else running.
     In a runner without that, the test
     compares two sizes of input instead of asserting milliseconds, when that proves the requirement.
     When the feature writes web pages (`web`, `fullstack` or a web `game`), Polish has one page
     audits task, after the cleanup; an enhancement that creates a page ends its own phase with it. Its VERIFY names `seo_checker.py`, `accessibility_checker.py`,
     `ux_audit.py` and `geo_checker.py`, each run on its own
     ([task-format](references/task-format.md) › Audits in a VERIFY): what they find is fixed while
     the code is being written, not in a second round of the verify.
5. **Write the tasks of each story phase** (TDD, D37):
   - Tests first: tasks that write failing tests for the story's acceptance scenarios and
     contracts; VERIFY says the test fails before the implementation.
   - Then implementation in dependency order: models → services → endpoints or UI →
     integration. The last task's VERIFY says the story's tests pass.
   - Give each story its own test files (one file per story and kind of test), never one file for
     all stories: the next stories' tests are then written while this one is implemented. Helpers
     that several stories share are a Foundational task.
   - If the constitution waived TDD (`**TDD**: waived`), test tasks are optional; still give
     every task a VERIFY.
6. **Assign a persona to every task.** Follow `{{SKILL:redevkit-route}}` with the task's
   domain and the plan's Domain Routing table. Respect project-type rules (a mobile app's
   UI goes to `@mobile-developer`, a web UI to `@frontend-specialist`). All the test tasks of a
   user story go to one persona, `@test-engineer`, browser tests included: unit and browser tests
   of a story come from the same spec, contracts and helpers, and two personas would read them
   twice. `@qa-automation-engineer` gets the test infrastructure (runner configuration, browser
   helpers, CI), the flows that cross stories and the quickstart task. Never `@orchestrator`: split a task that spans several domains
   into one task per owner. Do not ask the user about personas; when the route is
   ambiguous, pick the plan's primary persona and note it in the report.
   Consecutive steps on the same file by the same persona with one outcome are one task, not
   several.
7. **Mark parallelism.** Add `[P]` only when the task's paths are disjoint from all other
   tasks in the same phase and it has no dependency on an unfinished task of that phase.
8. **Write the dependency sections**: phase dependencies, story dependencies (implemented one at a
   time in priority order; the tests of the next one or two may be written ahead), order within a story, and parallel opportunities.
   Include one parallel example per story with `[P]` tasks.
9. **Write the implementation strategy**: MVP first (Setup + Foundational + US1, then stop
   and validate), then incremental delivery story by story.
10. **Validate before saving.**
    - Every task line matches the grammar in [task-format](references/task-format.md), and no
      VERIFY names an audit orchestrator (`checklist.py`, `verify_all.py`).
    - Every user story from the spec has a phase; every FR has at least one task.
    - With TDD, every story phase starts with failing-test tasks.
    - No sample task from the template remains; no fill-in token remains.
11. **Save** `specs/NNN-short-name/tasks.md`.

## Existing tasks.md

If no task is `[X]` or blocked `[!]`, regenerate the file. If some task is `[X]` or `[!]`, ask
with these options: keep done and blocked tasks with their IDs and notes and regenerate only
unchecked ones (Recommended); keep the file as is. Never offer to regenerate the done and blocked
tasks: they are the record of the work. A kept blocked task is never renumbered; when the new plan does its work another way, or no
longer needs it, give it the `REPLACED` note of [task-format](references/task-format.md) › Blocked
tasks: without that note it would count as a gap in every verification. What is kept stays
under its phase heading, and new tasks continue from the highest `T` number the file had. A
`## Phase N: Convergence` heading (`## Fase N: Convergência` in pt-BR) always stays, even with no
task left under it: `{{SKILL:redevkit-converge}}` counts the rounds by it. The tasks under it that
cite or carry work of another feature always stay too: this plan does not replace them.

{{ASK}}

## Append mode

In `append` mode, keep the file intact and add one new phase at the end, continuing IDs and
phase numbers as the reference describes.

## Report to the caller

- Path of `tasks.md`; total tasks; tasks per phase and per story.
- `[P]` opportunities; personas used and how many tasks each.
- Independent test criterion per story; suggested MVP scope (usually US1).
- Format validation result (all lines valid, or the invalid lines).
- Questions asked (they count toward the command's limit of 5) and assumptions made.
