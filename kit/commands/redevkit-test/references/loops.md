# Test loops

The single definition of the two test ↔ debug loops, of the lines they keep in `active.md` ›
Last results and of gate G5. The test, verify, debug, deploy and status commands and the
specify phase refer here.

## Two scopes

| Scope | Command | What runs | Loop on a code defect | Limit |
| --- | --- | --- | --- | --- |
| `spec` | `redevkit-test` | The tests of the active feature only (its spec test set) | test → debug → test | 5 debug rounds → G5 |
| `global` | `redevkit-verify` | The whole suite, then convergence, execution and audits | verify → debug → verify | 3 debug rounds, or 3 rounds without convergence → G5 |

A `PASS` in the spec scope proves the feature; it never proves the rest of the project, so
only a verify (global scope) opens the way to the deploy. Only code defects enter a loop: a
`product-defect` test failure and, in the verify, a build failure, an application that does
not start, a broken flow or a blocking audit (defined in the `execution.md` reference of
`redevkit-verify`, § Fix policy). The other failure classes leave the loop
(`redevkit-test` step 4).

## The lines

```text
- Failing scope: specs/NNN-name — spec | global | none
- Test cycle: specs/NNN-name — debug rounds N/5 [· G5 reached YYYY-MM-DD HH:MM, waiting for the user]
- Correction cycle: specs/NNN-name — debug rounds N/3 · rounds without convergence N/3 [· G5 reached YYYY-MM-DD HH:MM, waiting for the user]
- Unverified: none | specs/NNN-name, specs/NNN-name
```

Labels and values stay in English in every language. Date and time come from the system
clock, never guessed. Each command writes its report and its lines before the next one starts, also
in an `--auto` chain: they are the only state that a chain keeps.

Failing scope, Test cycle and Correction cycle belong to the feature they name. A line that
names another feature (or none) reads as `none` and zero counters with no G5 marker; the
command that writes it rewrites it for the active feature. A `- Verify pending:` line written
by kit 1.1 or older is obsolete: delete it when writing Last results; it never blocks
anything.

### Failing scope

Tells the debug command where to hand back.

- `redevkit-test` writes `spec` when its run is `FAIL` by a `product-defect` (the failure
  belongs to the debug command, also when G5 holds the handoff back), and `none` after any
  other run.
- `redevkit-verify` writes `global` when its verdict is `failed` by a code defect (also when G5
  holds the handoff back), and `none` after any other verdict.
- The debug command reads it: `spec` → back to `redevkit-test`; `global` → back to
  `redevkit-verify`; `none`, another feature or no line → it asks (`redevkit-debug` §
  Handoff). It never changes the line: after a debug that handed off to nobody (`invalid`, not
  reproduced) the loop is still the one that sent the failure.

### Test cycle (spec scope)

- **Debug rounds:** the debug command adds 1 on every handoff it makes in this loop (Failing
  scope `spec`), whatever the run changed: back to `redevkit-test` after a fix or with a wrong
  test (so a test ↔ debug disagreement is bounded too), and to `redevkit-create` for behavior
  never built (so test → debug → create → test is bounded too). A debug run that ends `invalid`
  inside the loop adds what § Verdict `invalid` says. Reset to 0 by a test `PASS` and when the
  user chooses continue at G5.
- **G5:** a test run that would hand off to the debug command while debug rounds is 5 or more
  (five fixes did not make the spec tests pass) reaches G5 instead.

### Correction cycle (global scope)

- **Debug rounds:** the debug command adds 1 on every handoff it makes in this loop (Failing
  scope `global`), whatever the run changed: back to `redevkit-verify` after a fix or with a
  wrong test (a wrong test of a `global` failure always goes back to `redevkit-verify`, never
  to `redevkit-test`, so the whole suite judges it again), and to `redevkit-create` for
  behavior never built, so verify → debug → create → test → verify is bounded too. A test
  `PASS` never resets this counter. A debug run that ends `invalid` inside the loop adds what
  § Verdict `invalid` says. Reset to 0 by a verify that ends in `converged+verified` or `gaps`. A verify never reuses a `FAIL` test run (`redevkit-verify` step 1), so every round is
  judged on a new run, also after a debug that changed nothing.
- **Rounds without convergence:** the verify command adds 1 for a `gaps` verdict and for a
  `failed` verdict that hands off to the create command (`not-implemented`), and resets it to 0
  on `converged+verified`. A `failed` verdict that hands off to the debug command is counted by
  the debug rounds instead, so the limit of 3 debug rounds is the one that applies to a code
  defect. Test runs never change it, so a gaps → create → test → verify loop still reaches
  G5. A `failed` verdict whose only failure classes are `environment` or `test-defect` (no handoff
  to `create` or `debug`) changes neither counter: the code was not judged.
- **G5:** a verify reaches G5 when its verdict is `failed` while debug rounds is 3 or more
  and that verdict would hand off to the debug command, or when rounds without convergence
  reaches 3. A `failed` verdict by `environment` or `test-defect` names its fix or question
  instead, as in the spec loop.

Both cycles reset when the user chooses continue at G5 (only the cycle that reached it), and
a new active feature starts new lines.

### Unverified

Features that left the active slot without a verify, so that no feature skips the
convergence and the audits.

- The specify phase (and any command that makes another feature active) appends
  the previous active feature when the active feature changes, unless it is **verified**: the
  latest run of its `verification.md` is `converged+verified`, its Tree fingerprint is the
  current one ([code-state](code-state.md) § Compare) and, while `active.md` holds a
  `- Plan approved:` date for it, its `tasks.md` has no open `[ ]` or blocked `[!]` task (one with a `REPLACED` note is closed). The
  fingerprint does not cover `specs/`, so an approved enhancement nobody implemented shows only
  in the tasks.
- A verified feature left with a change that was never approved (`- Plan approved: no` and open
  tasks) is not appended either: tell the user in one line, and record the pending change in
  `changelog.md`. Before the switch, its `spec.md` must carry the `pending` field
  (`redevkit-specify` › Approval; add it when an older kit wrote the change): it says which
  command approves the change later, `redevkit-enhance` or `redevkit-plan`, and that command makes
  the feature active again first.
- A feature that is appended with such a change carries the `pending` field too: the verify covers
  what was approved and never turns the change into tasks (`redevkit-converge` step 3).
- A feature that was approved and not started (no `[X]` and no `[!]` task) is not appended either:
  nothing of it was built, so there is nothing to converge. Its `spec.md` keeps `status: approved`, and
  `redevkit-create specs/NNN-name` makes it active again and builds it. Tell the user that command in one
  line, and record it in `changelog.md`.
- A feature whose plan was never approved is not appended: `active.md` says
  `- Plan approved: no` at the change and no task of its `tasks.md` is `[X]` or `[!]` (G2 never passed
  and nothing was built for it). The verify must not turn its scope into tasks without G2.
  Tell the user in one line and record it in `changelog.md` as left unapproved; to build it
  later, make it active again with `redevkit-plan` (G2 applies), or with `redevkit-enhance` for a
  lightweight spec marked `pending: enhance`.
- The verify command converges and audits the active feature and every listed feature, and
  writes `none` when it ends in `converged+verified`. A gap found in a listed feature becomes a
  Convergence task of the **active** feature's `tasks.md` (citing the listed feature's spec),
  because the create and test commands work on the active feature only. An active feature that
  waits for approval receives none, since the create refuses it: the verify makes a listed feature
  active first (`redevkit-verify` › Preconditions). An open or blocked
  task in the listed feature's own `tasks.md` does not cover the gap: it is carried into the
  active feature's `tasks.md` once (`redevkit-converge` step 3), so each round has work the
  create command can run.
- The deploy is `BLOCKED` while the line lists any feature. To drop a feature that was
  abandoned, the user asks `redevkit-memanager` to remove it from the line; the reason goes to
  `changelog.md`, as `abandoned: specs/NNN-name — reason`. A feature left unapproved (never on
  the line) is abandoned with the same entry.

## Verdict `invalid`

The single definition; the debug, test, verify and status commands refer here. The debug command
judged that the failure a loop sent (Failing scope `spec` or `global`) is no bug: the failure is
still red, and the debug command is not its way out. The scope's command is `redevkit-test` for
`spec` and `redevkit-verify` for `global`. The debug command writes the reason on the Verdict line
(**Veredito**) of `assessment.md`, as in `invalid (duplicate)`. By that reason:

| Reason | Debug rounds | Next |
| --- | --- | --- |
| Content that waits for approval | none | The command its `pending` field names (`redevkit-specify` › Approval): only the user approves |
| Duplicate | +1 | By the bug it repeats (**Related bug**): without a `test.md`, `redevkit-debug`, which continues it; with one, the scope's command, which runs the tests on its fix |
| Misuse | +1 | Explain the right use, then the scope's command. A test that misuses the product is not this row but a wrong test (Outcome `test-defect`), and a flow of `quickstart.md` that does is the next row |
| Expected behavior: the code does what was meant, and the test or the flow follows the spec | +1 | The question |

`--auto` stops at every row.

**The question:** the text of `spec.md` or `quickstart.md` is wrong, or that judgment is; which?
Only the user answers it, never an adopted recommendation: in `--auto` or a non-interactive run it
stays pending. The command that hears the answer applies it: the debug command, at its question or
as its input, or the test procedure, at its step 4.

| Answer | Apply | Next |
| --- | --- | --- |
| 1. The spec must change | Nothing | `redevkit-enhance` (Recommended) |
| 2. Only the flow of `quickstart.md` is wrong | Correct that file as the user says; record the answer | The scope's command: its test procedure corrects the test |
| 3. The code is wrong, and the user says what it must do | Record the answer | `redevkit-debug` with the answer as evidence: it fixes, and never judges that failure expected again |

Answers 2 and 3 are recorded in `spec.md` › Clarifications, as `redevkit-clarify` step 6 does;
answer 1 by `redevkit-enhance`, under Enhancements. A debug run that takes the answer as its input,
with no test or verify run since that `invalid` run, adds no debug round: the red run was counted.

The question of a failure is **open** when the newest `.redevkit/bugs/*/assessment.md` that names
it (the test, flow, build or audit) says `invalid (expected behavior)`, and nothing closed it since
that file: no entry of `spec.md` › Clarifications or Enhancements settles the behavior (the
answer), and every run showed the failure again (none where the test passed, or failed another
way). While it is open, a run that shows the failure again leaves it with the user and never with
the debug command: the test procedure keeps the test `test-defect` and asks again, the verify
command names the question instead of a handoff for a flow, a build or an audit (no counter
changes), and the debug command, called with no answer, asks again and stops, with no assessment
and no round.

## G5

Write `G5 reached` with the date and time to the line of the cycle that reached it, present
the evidence of the runs that counted (test runs, bug folders, verify runs) and ask:

1. Revise the plan with `redevkit-plan` (Recommended): clear the G5 marker, reset that cycle's
   counters and hand off to the plan.
2. Continue: clear the G5 marker, reset that cycle's counters and follow the handoff of that
   run's verdict (the debug command for a code defect, the create command for gaps).
3. Stop: keep the G5 marker; the chain ends. The next run of a command of that loop asks
   again.

The chain stops here even in `--auto`; no handoff runs until the user answers. Only these
answers clear the marker, given by the user to this question, or in a request that names G5 and the
choice ("G5: continue"). A request that only starts the command ("fix the failures"), an instruction
to adopt the recommendations and a run with nobody to answer are not answers; a counter that the
history does not explain is evidence to show in the question, never a reason to clear it. Without an
answer, keep the G5 marker and the counters, change no code, report the question and stop. When the question is asked again at a precondition (test: Test
cycle; verify: Correction cycle; debug: either), there is no verdict yet: continue means
proceed with that run, revise hands off to the plan, stop ends the run.
