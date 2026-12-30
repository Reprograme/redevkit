---
name: redevkit-debug
description: Fix a failure - reproduce, root cause, regression test first, fix, bug record; then retest.
short-description: Fix a bug with a regression test
argument-hint: "[--auto] [--max-subagents <n>] <symptom, error or failing test>"
---

# redevkit-debug

**Input:** {{ARGS}}

Flags: `--auto` continues to the command this run hands back to. The rest of the input describes the symptom
(error message, failing test, unexpected behavior). With no input, take the failing tests of
the latest `FAIL` run of the active feature (`test-report.md`, or `verification.md` when the
Failing scope is `global`). Write artifacts in {{LANG}};
answer the user in the user's language.

## Purpose

Investigate and fix one problem with evidence (D26): reproduce it, find the root cause, write
a regression test that fails, fix, confirm. Every step leaves a file in
`.redevkit/bugs/<slug>/`. The run hands back to the loop that sent the failure (`active.md` ›
Last results › `- Failing scope:`): `spec` → the test command, `global` → the verify command;
outside a loop it asks. The loops and their limits are defined in
`{{SKILLDIR:redevkit-test}}/references/loops.md`.

## Preconditions

- Memory initialized. If not, suggest `{{CMD:redevkit-new}}` and stop.
- A symptom: the input, or a `FAIL` run in `test-report.md` or `verification.md`. If neither exists, ask for the
  error, the steps to reproduce and the expected vs actual behavior.
- The behavior was approved. What exists only in content that waits for approval (`spec.md` has a
  `pending` field, or reads as pending; `{{SKILL:redevkit-specify}}` › Approval and
  `{{SKILL:redevkit-converge}}` step 3 say what it covers) is not a bug: no assessment, no fix, no
  `- Debug:` line and no debug round. Name it, hand off to the command its `pending` field names
  and stop, also in `--auto`: only the user approves it. Other failures of the same run go on.
  When it shows only in step 2, the Verdict is `invalid`, with this reason and this handoff.
- No open question: when a `.redevkit/bugs/*/assessment.md` that names the failure says `invalid`,
  read `loops.md` § Verdict `invalid`. A failure whose question is open is taken only with the
  user's answer, applied as that section says. Without it, ask the question again and stop: no
  assessment, no debug round.
- G5 check: if the Test cycle or the Correction cycle line names the active feature and says
  G5 was reached, present the G5 question before starting and stop until the user answers it: the
  request to fix the failures is not the answer "continue" (`loops.md` § G5).
- Templates resolve per T10: `.redevkit/templates/overrides/reports/<name>` if it exists,
  otherwise `.redevkit/templates/reports/<name>` (`bug-assessment.md`, `bug-fix.md`,
  `bug-test.md`).

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md` (Known issues, Last
results: Failing scope, Test cycle, Correction cycle), the invariants in `system.md`, `tech.md`
(build and test commands), `constitution.md`. Print `📖 Memory loaded. Last entry: YYYY-MM-DD.`

No session subagent limit yet, or a new one in the input: in that same message read
`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md` and settle it before step 1,
also in `--auto`.

## Questions

Ask before assuming, but only what changes the investigation: one question at a time, at most
3 options with the recommended one first and marked "(Recommended)", at most 5 questions in
this run. Record every assumption in `assessment.md`. Personas never ask the user: they return
the question to you. In `--auto` or non-interactive runs, adopt the recommendation and record
it as an assumption, except at gates.

{{ASK}}

## Steps

Steps 2, 3 and 4 each run a phase skill, and its procedure is only in that file: the order, the
stop rules and the values of each report field (Verdict, Outcome, Status, Result). When you
reach the step, open the file and read it in full before you run or write anything for it, also
when the cause is already known, found on the way or a single line. Whoever runs the step reads
it (a subagent gets the path); the headings of the template do not replace it.

### 1. Slug

Short name of the symptom, by the slug rule (the same as `{{SKILL:redevkit-assess-intake}}` › Slug,
which you need not open): lowercase ASCII (accents transliterated), words joined by `-`, at most 40
characters, only `a-z`, `0-9` and `-` (whitespace and `_` become `-`, repeated `-` collapse, outer
`-` are trimmed; an empty result is rejected); `.redevkit/`, `.redevkit/bugs/` and the slug folder,
where they exist, must be real directories (not symlinks) inside the project root, or you refuse and
report; never overwrite an existing folder, append the shortest suffix that makes the slug unique
(`-2`, `-3`, …).

An **open bug** is one listed as `- Bug <slug>: open` in `active.md` › Known issues. When an open
bug matches the symptom:

- its `assessment.md` says **Outcome** `undetermined` and it has no `fix.md` (never reproduced) →
  continue it at step 2, never at step 3: reproduce again with what the input adds and update that
  `assessment.md` in place, keeping what was already tried;
- its folder lacks `fix.md` or `test.md` for another reason (an interrupted debug) → ask to continue it
  (Recommended) or open a new one; continuing resumes at the first missing file
  (`assessment.md` → step 2, `fix.md` → step 3, `test.md` → step 4) and never rewrites an
  existing one;
- its `test.md` exists (any result) → open a new bug linked to it (**Related bug** in
  `assessment.md`); the old folder is never rewritten.

### 2. Assess

Read and follow `{{SKILL:redevkit-bug-assess}}` with `{{SKILL:systematic-debugging}}`. You
write the assessment; only for the complex bugs that phase names, run the investigation in a
subagent: {{DELEGATE:debugger}}.

What this command adds to the phase is where each outcome leads:

Cannot reproduce (Outcome `undetermined`): record what was tried and ask for more information; do
not guess a fix. In
`--auto` or a non-interactive run, stop the chain here with the question pending: no fix, no
handoff. Memory: only `- Bug <slug>: open` in Known issues, no `- Debug:` line and no
counter change (nothing was changed). Tell the user the way out when no more information comes:
the test and the verify commands always run a red suite again, so the one of the Failing scope
shows whether the failure still happens.

Verdict `invalid` (expected behavior, misuse, duplicate): stop. Write no `- Debug:` line and no
new `- Bug` line and report the reason; `--auto` stops here. Outside a loop (Failing scope `none`,
another feature or no line) suggest `{{CMD:redevkit-status}}`. Inside one (Failing scope `spec` or
`global`) the failure that sent this run is still red, and this command is not its way out: read
`loops.md` § Verdict `invalid` and follow the row of the reason (debug rounds, next command, the
question for expected behavior). Answer 3 given in this run makes this assessment Verdict `valid`,
Outcome `code-defect`, with the answer as evidence, and the run goes on at step 3; given to a
later run, it opens a new bug linked to this one (**Related bug**).

An audit finding that is no defect (a value that is no credential, a line the rule misreads, a file the
project does not own) is a bug to fix all the same, Outcome `code-defect`: choose the way out in
`{{SKILLDIR:redevkit-verify}}/references/execution.md` § Audits step 6. `allow-secret` with its reason, or
a placeholder, is the fix: go on with steps 3 and 4, with the audit as the reproduction. `allow-pattern`
and a line of `.redevkit/audit-ignore` are the user's decision: show the line and ask; approved, they
are the fix too. In `--auto` or a non-interactive run stop with that question pending, and never rewrite
correct code to silence a rule.

Not a bug in the code (decide it here, before any fix, record it on the **Outcome** line of
`assessment.md` as `test-defect`, `not-implemented` or `environment`, and write no `- Debug:` line
and no new `- Bug` line):

- **The test is wrong** (it contradicts the spec, or fails by its own error): stop and hand
  the test back, with the evidence (test name, spec scenario or error, also written to
  `assessment.md`), to the loop that sent it, as § Handoff does after a fix: Failing scope
  `spec` → `{{CMD:redevkit-test}}`; `global` → `{{CMD:redevkit-verify}}`, whose step 1 runs
  the whole suite again (never the stale `FAIL`), so the disputed test is judged again. The
  test procedure corrects test defects, and asks the user when it disagrees. This handback
  counts as a debug round of that loop (Test cycle or Correction cycle, `loops.md`), so a
  repeated disagreement reaches the question or G5.
- **The behavior was never built** (it belongs to an open `[ ]` or blocked `[!]` task of
  `tasks.md`): when open `[ ]` tasks cover it, stop and hand off to `{{CMD:redevkit-create}}`.
  With Failing scope `spec` or `global` this handoff counts as a debug round of that loop too,
  so a failure that keeps coming back through the create command still reaches G5; when only
  blocked `[!]` tasks cover it, name them and what each needs, and stop (do not hand off to
  `redevkit-create`, even in `--auto`).
- **The suite cannot run** (missing dependency or tool, timeout, port in use), or the failure
  comes from the environment (an ignored `.env`, an external service): stop and name what must be
  fixed there; then run the command of the Failing scope again, which runs the suite anew.

A bug closed here, `invalid` included, may already have a `- Bug <slug>: open` line from an
earlier run that did not reproduce it: change it to `- Bug <slug>: closed (assessment: <outcome>)`
in the memory save, or no later step would ever close it.

### 3. Fix

Read and follow `{{SKILL:redevkit-bug-fix}}`, which writes `fix.md`.

A fix that would violate the constitution stops the run (G3), except for what a violation the
user accepted in the feature's `plan.md` covers (`{{SKILLDIR:redevkit-plan}}/references/plan-stage.md`
§ Accepted violation); this command never accepts a new one. A destructive or irreversible
step (data migration, deleting data or files) needs explicit confirmation (G4).

### 4. Confirm

Read and follow `{{SKILL:redevkit-bug-test}}`, which writes `test.md`.

### 5. Light verification (D25)

On the changed files, with evidence: build or type check, touched tests, lint. The fix and
confirm phases (steps 3 and 4) already ran the tests of the changed modules and the lint or
type-check on this code: when no file changed after the bug test, cite them from `test.md`
(and `fix.md` › Light verification) instead of running them again, and run here only what
they did not run (the build, a check they skipped). A file changed after step 4 → run the
three checks on it. This is not the test run: the command this run hands back to runs the
tests next (the spec tests, or the whole suite and the full verification).

## Gates that apply

| Gate | Where |
| --- | --- |
| G3 | Step 3, the fix would violate the constitution beyond what the user accepted in the plan |
| G4 | Step 3, destructive or irreversible actions |
| G5 | Preconditions, G5 reached and not answered yet |

## Artifacts

- `.redevkit/bugs/<slug>/assessment.md`, `fix.md`, `test.md`.
- The regression test and the fix in the code.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `active.md` › phase `debug` (only when a feature is
active and this run wrote a fix), Last results › Debug (active feature, bug
slug, date and time read from the system clock, `test.md` result, link to the bug folder),
+1 debug round of the loop of the Failing scope on every handoff this run makes inside it, to
the test, verify or create command, whatever it changed, and when it ends `invalid` inside it
(Test cycle for `spec`, Correction cycle for `global`; never 2 for one run; rules in `loops.md`,
with the runs that add none in its § Verdict `invalid`; delete an obsolete `- Verify pending:`
line) and Known issues (`- Bug <slug>: open — .redevkit/bugs/<slug>/`; besides the
assessment that closes a bug in step 2, only a `converged+verified`
verify of that feature that proves the fix closes it, by the rule of
`{{SKILLDIR:redevkit-verify}}/references/execution.md` § Open bugs; a bug no verify can prove
fixed (never reproduced, or debugged with no active feature) is closed by the user
through `{{SKILL:redevkit-memanager}}`, as `- Bug <slug>: closed (user YYYY-MM-DD)`), `changelog.md`
(Unreleased › Fixed, only when `test.md` says `verified`), `system.md` when the root cause
reveals a pattern (a new invariant only after confirmation), `MEMORY.md`. Print
`💾 Memory updated (files).`

## Evidence rule

The reproduction, the failing regression test, the passing test after the fix and the light
verification each show the command and its observed output. No hypothesis is called the root
cause without a test that confirms it.

## Handoff

- Cannot reproduce (step 2) → no handoff; the run ends with the question.
- `invalid` (step 2) → `{{CMD:redevkit-status}}` outside a loop; inside one, the next command of
  its row in `loops.md` § Verdict `invalid`. `--auto` stops.
- Not a bug in the code (step 2) → for a wrong test, the command of the Failing scope as
  below (`spec` → `{{CMD:redevkit-test}}`, `global` → `{{CMD:redevkit-verify}}`, otherwise
  ask); `{{CMD:redevkit-create}}` for behavior never built with open `[ ]` tasks (only blocked `[!]`
  tasks → stop and name what each needs); no command for an environment problem. `--auto`
  continues to those commands and stops on the environment problem or blocked-only tasks.
- Otherwise, by the Failing scope of the active feature (whatever `test.md` says):
  - `spec` → `{{CMD:redevkit-test}}`: it runs the spec tests on the fixed code; its `PASS`
    leads to the verify.
  - `global` → `{{CMD:redevkit-verify}}`: it runs the whole suite on the fixed code, then the
    full verification.
  - `none`, another feature or no line (a debug outside a loop) → ask where to go, with the
    recommendation taken from the context: `{{CMD:redevkit-verify}}` (Recommended) when the
    symptom came from a verify run, a build, a flow, an audit, a test of another feature or
    production; `{{CMD:redevkit-test}}` (Recommended) when it came from a test of the active
    spec or from the user's description of its behavior. In `--auto` or a non-interactive run,
    adopt the recommendation and record it in `fix.md`.
- The deploy is never next: only a verify that ends in `converged+verified` opens it.
- `--auto`: continue with the chosen command `--auto`.
