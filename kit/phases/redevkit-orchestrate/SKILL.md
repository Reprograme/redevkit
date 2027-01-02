---
name: redevkit-orchestrate
description: "Coordinate personas: smallest set, parallel only for disjoint [P] tasks."
---

# Orchestrate task execution

You are the coordinator. You read, decide, brief, delegate, verify and integrate; the personas do
the domain work. The calling command (`{{CMD:redevkit-create}}` and `{{CMD:redevkit-enhance}}`,
usually through `{{SKILL:redevkit-implement}}`; `{{CMD:redevkit-debug}}` when its fix delegates
to a persona; `{{CMD:redevkit-post-quantum}}` for its read-only audit lanes) gives you the work:
the feature folder `specs/NNN-name/` (or the bug folder `.redevkit/bugs/<slug>/`), the phases to
run and whether `--auto` is on. Memory recall, light verification, memory save and the handoff
stay with the caller.

## Principles

1. **Smallest coherent set.** Use as few personas as the work needs. There is no minimum number
   of agents; one owner who can do a task safely is the right answer. This limits how many
   personas take part, not whether tasks are delegated: with delegation available, each task
   still goes to its `@persona`, small or not.
2. **Never delegate understanding.** Read the spec, plan and task before delegating. Every brief
   is self-contained: paths, the decision already taken, what to change, how to verify. Never
   write "based on your findings, fix it".
3. **Parallel only when safe.** Only `[P]` tasks whose files are disjoint, and the tests of the
   next one or two user stories (step 4), run at the same time as other work. Everything else runs in order.
4. **Evidence or it did not happen.** A task is done when its VERIFY criterion is met with a
   command that ran and an observed result. A skipped check is `SKIPPED (reason)`, never `PASS`.
5. **Honest reporting.** Report exactly what ran in parallel, in sequence or inline. Never
   describe agents as running when they are not, and never predict a result you have not seen.
6. **Bounded.** Every run has a budget and stops on no progress.

## 1. Check the delegation mechanism

- Delegation to a persona:
  {{#claude}}the Agent tool with `subagent_type` set to the persona name; several Agent calls in
  one message run in parallel.{{/claude}}{{#both}}on Codex, {{/both}}{{#codex}}`spawn_agent` with `agent_type` set to the persona name; spawn
  several before waiting to run them in parallel. Custom agents require a trusted project. When
  they are unavailable, read `.codex/agents/<persona>.toml`, apply its
  `developer_instructions` and read the reference paths the plan's Domain Routing gives the
  task's part, inline, one task at a time.{{/codex}}{{#both}}
  On Antigravity, {{/both}}{{#antigravity}}`invoke_subagent` with `TypeName` set to the persona name;
  subagents run in the background, and several calls in one message run in parallel. When a persona
  is unavailable, read `.agents/agents/<persona>.md`, apply it and read the reference paths the plan's
  Domain Routing gives the task's part, inline, one task at a time.{{/antigravity}}
- With delegation available, every task with an `@persona` is delegated. Doing it yourself "in
  the persona's role" is not delegation: it skips the persona file and the references its brief
  carries. Speed, keeping red and green under one hand, or a small task are no reason to stay
  inline. The one exception has no task line: read-only discovery or mapping of at most 15 files
  (`{{SKILL:redevkit-route}}` § Small read-only work).
- If no delegation is available at all, execute each task inline yourself after reading the
  persona file and the reference paths the plan's Domain Routing gives the task's part,
  strictly in order, and label every task "inline" in the report.
- When the plan gives a part no reference paths, or there is no `plan.md`, they come from the
  route phase, as step 5 says, also for a task run inline.
- By kit policy, delegation depth is one: a persona running as a subagent never delegates, even
  when the runtime allows it.
- Set no model on a delegation: each persona runs on the session's model. Pass another model
  only when the user explicitly asks for subagents on it.

## 2. Understand before delegating

Read what is missing of the list below in one message. A file that the caller or the implement
phase already read in this run is not read again, unless it changed since:

1. `.redevkit/memory/constitution.md` and the invariants in `.redevkit/memory/system.md`.
2. `.redevkit/memory/tech.md`: build, test and lint commands; the OS in
   `.redevkit/memory/user.md`.
3. `spec.md` (user stories, acceptance scenarios), `plan.md` (decisions, structure, Design
   Source-of-Truth), and what the tasks in scope need of `data-model.md`, `contracts/`,
   `research.md` and `quickstart.md` (`{{SKILL:redevkit-implement}}` › Prerequisites).
4. `DESIGN.md` at the root when any task touches UI.
5. `tasks.md`: phases, remaining `[ ]` tasks, their `@persona`, paths and VERIFY criteria.

For each task you must be able to say why it exists, which files it touches, which decision it
implements and how its VERIFY will be checked. If you cannot, resolve that first (read more, or
ask per step 6). A task without `@persona` is routed per `{{SKILL:redevkit-route}}`.

## 3. Set the budget

| Limit | Default |
| --- | --- |
| Subagents running at once | The limit of this session ([session-limit](references/session-limit.md)); 3 when it has none |
| Attempts per task | 2 (the first try plus one corrected brief) |
| Delegation depth | 1 (personas never delegate) |
| No progress | Stop a task when an attempt produces no new change and no new evidence, or repeats the same failure |
| Blocked tasks | Mark `[!]` with a `BLOCKED` note, skip its dependents in any phase, continue independent work (step 7) |

The constitution or the caller may set other limits; theirs win, but never above the session's
number of subagents at once. A session limit you no longer know after a compaction is not "none":
read that file again. Never allow open-ended retry or self-delegation loops.

## 4. Build the batches for each phase

Process phases in order: Setup, Foundational, US1..n, Polish (and any appended Enhancement or
Convergence phases). Inside a phase, keep the listed task order and:

- **One brief per group.** Consecutive open tasks of the same persona in the same phase go in one
  brief, up to six, in order. In every phase, not only a user story, the tests and the implementation
  are separate groups, with the red run between them. Every task of a group keeps its own ID, VERIFY, evidence and mark.
  `[P]` tasks of different personas are groups that run in parallel; split the `[P]` tasks of one
  persona between subagents only when each part is long by itself. Every subagent reads the spec, the
  contracts and the tests again before its first edit: two tasks that need the same files cost less
  in one brief than in two.
- **Test first.** In each user story, the test tasks run before the implementation tasks. After a
  test task, confirm the new tests fail for the expected reason before implementation starts
  (unless the constitution waives TDD).
- **Parallel batch.** Consecutive `[P]` tasks form one batch only if their paths do not overlap
  each other or any running task. Check the paths yourself: `[P]` is a claim, not a guarantee.
  Overlap or a hidden dependency (schema before types, API before client) means sequential, and
  you note why.
- **Next stories' tests ahead.** While the implementation of a user story runs, delegate the test
  tasks of the next one in the same message, when all of this holds (otherwise they wait until the
  current story is green):
  - they are in the scope the caller asked for (a task range ends there), and nothing they need is
    blocked;
  - their paths are disjoint from every running task and from the test files and helpers of the
    current story;
  - a new test file cannot stop the tests of the current story from running: where all tests compile
    together (Java, C#, Go, Rust), one that uses code that does not exist yet does. Where only a
    separate type check sees it (TypeScript, Python), go ahead: errors that are only in the files
    written ahead, about names that do not exist yet, are not the current story's. Say so in both
    briefs, and in every implementation brief while such files are in the tree.

  The test tasks of the story after it go in the same brief when they belong to the same persona, the
  brief stays within six tasks and all of the above holds for them too; never further than two stories
  ahead.

  Where a message waits for the slowest of its calls (subagents in the foreground), and the story has several implementation groups,
  launch the tests beside the longest one, so that a short group does not wait for them.

  Only tests go ahead: one story is implemented at a time, in priority order. The writer runs no
  test, because the tree is moving and a dev server port, a browser or a database may be in use. The
  red still comes first: when the current story is green, run the new tests yourself on the
  integrated tree and see them fail for the expected reason. Only then are their tasks `[X]` and does
  the implementation of that story start. With tests of two stories written, each story has its own
  red run, just before its own implementation. When a story changed a contract or a text that the
  waiting tests use, have their persona correct those tests first. A current story that ends with blocked tasks counts as
  finished here: run them then.
- **Read-only work** (discovery, review) writes nothing and may run alongside other read-only
  work.
- At most the budgeted number of subagents at once, the tests written ahead included; split larger batches.

## 5. Brief and delegate

Write each brief with the delegation contract in [briefs](references/briefs.md): goal and why,
the exact task line, the project rules that bind it, the knowledge to read, allowed paths,
out-of-scope areas owned by others, trusted decisions, untrusted inputs, expected artifact, VERIFY command and criterion, stop
conditions and the return format. The knowledge is the list of reference paths that `plan.md` ›
Domain Routing gives the task's part, copied into the brief with the instruction to read them
before changing code; a part with references and a brief that
neither lists them nor says which were left out, and why, is an incomplete brief.
Without a `plan.md` (a lightweight spec), or when its Domain Routing does not cover the part (an
appended Enhancement or Convergence task), follow `{{SKILL:redevkit-route}}` for the task and use
the references it returns; "none" is a valid answer. When an earlier group of this feature already
applied some of the part's references and the code shows the result, a later brief names only the ones
its own tasks need (a new dialog: the one about overlays) and says which were left out.
Personas never edit `tasks.md`; you do.

**You read the memory once, for everyone.** The field `Project rules` copies, word for word, each rule
of the constitution, each invariant and code convention of `system.md` and each technical constraint of
`tech.md` that the tasks of the brief could break, plus the commands and the OS they need. A persona
whose brief has that field does not open `constitution.md` or `system.md`. Copy a rule when in doubt: a
missing one is a violation nobody sees. The brief of an independent review has no such field: the
reviewer reads the files itself.

Delegate each task to the persona in its line. Example for a test task: {{DELEGATE:test-engineer}}.
Use the same mechanism for every persona (step 1). Launch every group of a parallel batch together,
then wait for all of them before integrating. Do not read a subagent's partial output while it
runs.

**Continue only work that runs alone.** When the runtime can continue a subagent that finished, send
the next group of a persona to the one that already worked on this feature: it has the persona, the
references and the code in context. Work that runs in parallel (a `[P]` batch, the next story's
tests beside an implementation) always uses new delegations, all in one message:
{{#claude}}with subagents in the foreground, SendMessage calls run one at a time and hold back the
calls beside them, so a continued subagent would undo the parallelism.{{/claude}}{{#agents}}a continued subagent may have to wait for its
turn.{{/agents}} The follow-up message still carries what changes: task lines,
context, allowed paths, VERIFY, the project rules that the new tasks could break and no earlier brief
copied, and the reference paths of its part (say which ones it already read). Start a new one
for an independent check, or when a failure needs a different approach
([patterns](references/patterns.md) › Continue or start fresh).

{{#claude}}
**Only while its cache is warm.** Five minutes after its last request a subagent's cache expires,
and continuing it writes its whole context again. The report ends with the time it was written
(`date`); run `date` yourself after your last check, in the same message. Continue the
subagent only when less than 4 minutes passed between the two. Otherwise, or when the report has no
time, start a new one with a complete brief.
{{/claude}}

**No turn only for bookkeeping.** Marking `tasks.md`, the progress line and the next delegation go in
the same message, as several tool calls.

## 6. Answer subagent questions

Subagents never ask the user; they return questions to you. Answer each one from the spec, plan,
`DESIGN.md`, `.redevkit/memory/` or the code when they settle it, and re-brief the subagent.

Only a question that changes scope or architecture and that the artifacts do not settle goes to
the user: one at a time, up to 3 options with the recommended one first and marked
"(Recommended)" (the caller's limit of 5 questions per command applies):

{{ASK}}

In `--auto` or non-interactive runs, adopt the recommendation and record it as an assumption (the
spec's Assumptions section, or the report), except at gates. If you yourself run as a subagent,
return the question to your caller instead.

Gates always stop the run for the user, even with `--auto`: a constitution conflict the user has
not accepted in the plan (G3; `{{SKILLDIR:redevkit-plan}}/references/plan-stage.md` § Accepted
violation) and any destructive or irreversible action (G4).

## 7. Review, verify, mark

For each returned result:

1. **Check the evidence.** Changed paths stay inside the allowed paths; commands and their output
   are present; the VERIFY criterion is addressed. Missing evidence means not done.
2. **Verify independently.** Re-run the VERIFY command yourself when it is cheap (tests, lint, build
   of the touched part). Do not trust the implementer's claim alone. A measurement that lasts a
   minute or more is not cheap: check its output in the report, the test command runs it again. One run of yours answers for
   everything it covers while no file changes after it: the VERIFY of each task of the group, the red
   or green of the story, the run after a parallel batch, the light verification. Cite it instead of
   repeating it. Any later edit, by anyone, ends its validity, and a failure is never carried over.
3. **Pass:** mark the task `[X]` in `tasks.md` right away. A part of the VERIFY that only a
   person can make (timing a person, a real screen reader, a visual review), or that needs a
   tool that is not installed (the Lighthouse CLI, a browser), never blocks the task: check the
   rest, then add one `MANUAL` or `SKIPPED` note line per such check
   (`{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Manual checks, which also says
   what `SKIPPED` needs) and report it as a check left, never as `PASS`. A tool that is
   installed but fails, or a check that ran and failed, is a failure (retry, then `[!]`). The
   exceptions are a Convergence task for an advisory audit finding and the page audits task of the
   Polish phase: they end `[X]` with a `MANUAL` note for a finding that stays, never `[!]` for it
   (same file › Advisory audit findings, which says the reasons a note may give).
4. **Fail:** write a corrected, more specific brief (what failed, the output, what to change) and
   try again within the budget, continuing the same subagent when the runtime supports it{{#claude}}
   and its cache is warm (step 5){{/claude}}.
5. **No progress or budget spent:** mark the task `[!]` in `tasks.md` and add its note line
   (`- BLOCKED YYYY-MM-DD: reason; needs: what unblocks it`, indented under the task), keep the
   evidence for the report, skip tasks that depend on it, and continue with independent work
   only. A blocked task is retried only when the caller asks for it, except one that the
   environment blocked (a port in use, a service that did not answer): that can clear by itself, so
   run its command again before each later group that needs it and before the report. On success a
   task becomes `[X]` and the note stays as history.

**The red run is bounded, and yours.** The writer of a browser test only lists it (briefs › Test
first): your red run is the only one. A browser or asynchronous test waits its whole timeout before it fails,
so a story of missing screens can take minutes to turn red. Give a run that is expected to fail short
limits on the command line, never in the configuration file (Playwright: `--timeout=5000`, plus
`--workers=4` when the tests share no state). It is a valid red only when each failure names the
missing behavior this story adds (the element it waited for, the value it expected), on a page that
loaded. A timeout that names nothing, a failure on navigation or on something an earlier story built
is run again alone with the normal limits. A run that must pass always uses the project's own limits.

**Plain commands.** The shell rule of the briefs (`Rules`) is yours too: a command the runtime cannot
analyze stops at a permission prompt, and a run without a user loses the turn.

After each parallel batch, run the affected tests once on the integrated tree, by path when tests
of the next story are already there: separate green results do not prove the combination works. A conflict between outputs is resolved with the order
in [patterns](references/patterns.md), never silently.

## 8. Report to the caller

```markdown
## Orchestration result

| Task | Persona | Execution | Evidence | Status |
| --- | --- | --- | --- | --- |
| T012 | test-engineer | parallel (batch 2) | `npm test -- collision` → 1 failing as expected | [X] |

- Ran in parallel: [batches and task IDs, or "none"]
- Ran inline: [task IDs and why, or "none"]
- Blocked: [task, reason, evidence, what is needed]
- Checks left: [`MANUAL` and `SKIPPED` notes per task, or "none"]
- Assumptions: [adopted recommendations]
- Open questions: [with recommendation]
```

The caller runs its light verification, saves memory and writes the handoff.

## Anti-patterns

| Anti-pattern | Instead |
| --- | --- |
| "Look at the code and do what's needed" | File paths, the decision, the exact change, the VERIFY |
| Adding personas to look thorough | Smallest coherent set |
| One delegation per small task of the same persona | One brief for the group, each task with its own evidence |
| Parallel writers on overlapping files | Sequential, or split the files |
| Marking `[X]` from a claim | Mark only after observed evidence |
| Retrying the same brief | Correct the brief or stop and report |
| Reporting "agents running" from memory | Report only what the runtime confirmed |
| Coordinator rewriting a persona's work silently | Re-brief the owner, or record why you intervened |
