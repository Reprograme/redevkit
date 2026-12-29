# Failure Classification and Scenario Edge Cases

Read by `redevkit-test` at step 4 only when a test failed, a scenario is still `MISSING` or
something could not be automated. A run with none of them never opens this file: what a green run
needs is in the `SKILL.md`.

## `baseline` class (global scope only)

Applies only in scope `global`, while the project has never had a fully green whole-suite run
(no run of any `specs/*/test-report.md`, nor of `specs/test-report.md`, which a verify without a feature writes,
with Scope `global`, or kit 1.1's `feature`, that is `PASS` with no baseline
failure and no failure waiting for approval, and none with Scope `spec (full suite)` that is
`PASS` with no failure under **Outside the spec**: the whole suite ran and passed, also when
the verify reused that run).

A test qualifies as `baseline` when:

- it is in a file that neither the active feature nor an Unverified feature created or changed
  (the in-scope files of `{{SKILLDIR:redevkit-verify}}/references/execution.md` § Audits step 6),
- its failure does not point at code those features changed (the stack trace or the module
  under test is outside their in-scope files), and
- when a `global` run of any of those reports that executed the suite (no `environment`
  failure) exists, the test was red there too: the latest such run lists it under **Baseline
  failures**.

Pre-existing, not this feature's. Listed under **Baseline failures** and, in the verify report,
also under Not verified; never a task, never debugged, never makes the run FAIL. A red test
that run did not list is a regression, whoever broke it: classify it by the other rows. After
the first fully green whole-suite run every red test is a regression and this class no longer
applies.

## Retry limits and test ↔ debug disagreements

Limits: one extra run for environment fixes and one for test corrections; what is still red
after that keeps its class.

When the debug command sent a failure back as a wrong test (its handoff, or the `assessment.md`
of its bug folder, names the test and the evidence; in scope `global` it comes back through the
verify command) and you still judge it a `product-defect`, the spec is unclear: it stays
`test-defect` and you ask the user; never send it to the debug command again before the user
answers. In `--auto` or a non-interactive run you never answer this question yourself (adopting
a recommendation is not an answer here): the failure stays `test-defect`, nothing is written to
Clarifications, and the run stops as the handoff says.

The same holds for a failure whose question is open (`loops.md` § Verdict `invalid`: the newest
`.redevkit/bugs/*/assessment.md` that names it says `invalid (expected behavior)`): it stays
`test-defect`, you ask that question, and the answer is applied as that section says. Answer 3
makes it a `product-defect`; with answers 1 and 2 it stays `test-defect` (2: you correct the test).
Any other `invalid` assessment asks nothing here: the table decides.

Record each user answer to a `test-defect` question (a spec decision, how to test a `MISSING`
scenario) in `spec.md` › `## Clarifications` / `## Esclarecimentos` as
`{{SKILL:redevkit-clarify}}` step 6 does; every later run follows it and never asks it again:
a test that contradicts the answer is corrected (`test-defect`), code that contradicts it is a
`product-defect` that goes to the debug command with the answer as evidence, and a scenario the
answer says cannot be automated here is `SKIPPED (reason)`.

## Outside the spec

A test outside the spec test set is not this run's: the tests generated on request for behavior
outside the spec, and, in scope `spec (full suite)` (the whole suite ran only because the test
command cannot select files), every other test of the suite. A failure there is not this run's.
List it under **Outside the spec** (in Results) without a class; it never makes the run FAIL.
The verify command judges the whole suite: it never reuses a run whose **Outside the spec**
lists a failure. A test whose correction needs a spec decision (spec and test disagree and the
spec is unclear) stays `test-defect`: stop and ask the user. Record the class of each failure
and the classes that remain in the report (**Failure class**).

## Scenarios that cannot be automated

A scenario that cannot be automated at all, because it needs a person (human visual review, a
reference device, a real OS or browser event no harness can produce), is
`SKIPPED (needs a person)` and is listed under **Not verified** in the report. It does not
make the run FAIL (D26: red means a failing test, and debug cannot fix a missing human check),
but it is never counted as `PASS`: the handoff names the manual checks left.

A scenario that needs a tool or browser that is not installed (the Lighthouse CLI, Firefox) is
`SKIPPED (tool missing: <tool>)`, listed under **Not verified** with the install command: it
is never `PASS` and never a failure, but it needs evidence of absence (the command tried and
its output). A tool that is installed and errors, or a browser that launches and fails, is a
failure, classified by step 4. The project's own test command, the suite itself, is not a
scenario: when it cannot run or finish it stays an `environment` failure (step 4).
