# Verification by execution and audits

Steps 3 and 4 of redevkit-verify. Every run needs this file: read it once, in the same message as
the memory files, never again in the same run. The test suite is not part of this reference: step 1 of
redevkit-verify runs the whole suite through the test procedure in the global scope (or
reuses a `PASS` run on the same code, under the rules of its step 1). The **features in scope** are the active feature and every
feature on the `- Unverified:` line of `active.md`. Principle: code that exists is not code that works. Verify
by running it; never by inspection or assumption.

## Execution (step 3)

### 1. Identify what changed

Files and behavior changed since the last verification run (`git diff`, `git log` since the
previous run, `tasks.md` items of the features in scope marked `[X]` since then, the bug
folders after a debug).

### 2. Choose the method per change

| Change type | Method |
| --- | --- |
| Bug fix | Reproduce the original scenario from `assessment.md` and confirm it no longer occurs |
| New feature | Run the `quickstart.md` scenarios of each feature in scope and confirm the expected outcomes; a lightweight spec has no `quickstart.md`: walk the acceptance scenarios of the stories it changed |
| Refactor | Covered by the step 1 test run; walk the affected flows and confirm nothing broke |
| API change | Call the endpoint and confirm status code and response shape, including error cases |
| UI change | Render the page in a browser (Playwright via `webapp-testing`) and check the console |
| Config change | Load the configuration and confirm the values applied |
| Build or infra | Run the build command and confirm success |

### 3. Execute

1. Build (or type check) with the command from `tech.md`.
2. When the Project Type has a runtime (`web`, `fullstack`, `api`, `mobile` web preview,
   `game` for the web): start the application in the background as the preview command's
   start procedure describes, wait for the HTTP health check, walk the critical flows of
   `quickstart.md` of each feature in scope, or the acceptance scenarios of a lightweight spec
   (happy path and at least one error path), and
   keep it running until the audits of step 4 end: they take its URL.
   Flows and runtime audits run only against a process this run started, after the build. The
   start procedure stops at a preview that is already running; here it does not count, because a
   server without reload (`node server.js`, `next start`, `vite preview`) still serves the old
   code:
   - A preview that is already running is stopped and started again (the preview command's stop
     and start procedures). After the audits it stops like any application this run started, and
     the answer says how to start it again (`{{CMD:redevkit-preview}}` `start`).
   - The port is held by a process the preview command did not start: never stop it: use the next
     free port, and give the flows and the audits that URL.
3. Anything that cannot be automated goes to **Not verified**, with the reason.

### 4. Open bugs

Reproduce the original scenario of every `- Bug <slug>: open` of the features in scope whose
`fix.md` has the status `applied`. A reproduction that is an audit waits for step 4, which runs
that audit once. A verdict of `converged+verified` closes an open bug only when
this verify proved the fix:

- its `fix.md` has the status `applied`, and its original reproduction ran in this verify (here,
  in the step 1 suite when the reproduction is one of its tests, or in the step 4 audits when it
  is one of them: that finding is gone from its output) and no longer fails; or
- it is an audit finding the user approved with `allow-pattern`: it stays in the output as `low`, and that
  is the fix; or
- a later bug that names it under **Related bug**, directly or through another one, was closed
  that way.

Any other open bug (never reproduced, no `fix.md`, status `partial` or `not-applied`, a
reproduction that could not run here) stays `open` and is listed under **Not verified** with the
reason: a green suite says nothing about a bug no test covers. It does not change the verdict. A
reproduction that still fails is a broken flow (`failed`).

### Checklist by Project Type

- **Web / fullstack:** build, lint, dev server starts, changed pages render, no
  console errors.
- **API:** server starts, changed endpoints answer correctly, error cases return the right
  status codes, database queries run.
- **CLI / library:** the command runs, expected output matches, bad input is handled, help
  text is right; for libraries, the public API is exercised by tests.

## Audits (step 4)

1. Detect a Python interpreter as `.redevkit/audits/interpreter.md` describes (`python`, then
   `py -3` on Windows, then `python3`, each validated by running `--version`). An interpreter this
   run already validated (step 1) is used as it is.
2. Choose by Project Type (from `plan.md`, or `tech.md` for a lightweight spec):

   | Project Type | Audit | Runtime flag |
   | --- | --- | --- |
   | `web`, `fullstack`, `mobile`, `game` with the app running (the one step 3 started) | `verify_all.py` with the app URL | none |
   | `web`, `fullstack`, `mobile`, `game` whose app did not start in step 3 | `checklist.py` | `--no-runtime` |
   | `api` | `checklist.py` | `--no-runtime` (its runtime checks audit a web page; step 3 already called the endpoints) |
   | `cli`, `library`, `desktop`, `other` | `checklist.py` | `--no-runtime` |

   Always add `--no-tests`: step 1 already ran or reused the test suite, so the orchestrator
   reports its test check (Test Runner, or Test Suite in `verify_all.py`) as `SKIPPED`
   instead of running the suite again. Always add `--log .redevkit/tmp/audits.log` too (git
   ignores the folder): the orchestrator prints the output of an audit only when it fails, and
   the log keeps the output of every audit, under a `##` line per check. Other arguments are in
   `.redevkit/audits/README.md` › How to run: search that heading and read only that section. An
   orchestrator run can take minutes: give the call a timeout above that, or run it in the background and
   wait for it.
3. One orchestrator run is the audit suite. `checklist.py` runs security, lint, types,
   schema, UX, accessibility, SEO and (with `--url`) the runtime checks;
   `verify_all.py` adds dependencies, GEO, bundle, React, mobile, i18n and API. Never run an
   audit again on its own when the orchestrator already ran it: the warnings and advisory
   findings of an audit that passed are read in `.redevkit/tmp/audits.log`, never by running
   that audit again. Run a single audit (the
   knowledge skills give its command) only when the chosen orchestrator does not include it
   and the feature touches its domain, or to re-check one finding.
4. No Python: every audit is `SKIPPED (no Python)`. Fall back to the project's
   own lint, type check and dependency audit commands from `tech.md`, and report them as
   such.
5. Report each audit as `PASS`, `FAIL` or `SKIPPED (reason)`. A tool that is missing is
   `SKIPPED`, never `PASS` and never `FAIL`. A `SKIPPED (…)` line inside an audit that passes
   (`ruff (backend/) is not reached from this folder`) goes to **Not verified**.
   A Lint Check that fails only because the lint script changed files (it names them) is no finding:
   run `lint_runner.py` once more, on the code as it is now (an exception to step 3), and that result is the
   one that counts. The code state of the report then shows the change, and the tests run again. Changed again:
   its row is `SKIPPED (the lint script changes files in every run)`, also under **Not verified**, with the
   suggestion of a script that only checks.
   An audit that failed only because its time ran out (an `error` with `timed out after Ns`, or a linter with
   `[TIMEOUT]` and no other failure) judged nothing: run it once more on its own, before the application stops (also
   an exception to step 3). Out of time again: its row is `SKIPPED (timed out)`, also under **Not verified**.
   An audit that also reported findings keeps its `FAIL`.
6. Triage every finding by its file before the fix policy below. The verification judges
   the code the features in scope wrote, not the debt the project already had:

   | Bucket | Files | Effect |
   | --- | --- | --- |
   | In scope | Files the features in scope created or changed: the paths of their `tasks.md` tasks, the files changed by their bug fixes (`fix.md` of their bugs), the tests listed as generated or corrected in their `test-report.md` and, in a git repository, the files `git status` shows as changed and those that `git diff --name-only <Commit>` names, from the Commit (HEAD) of the most recent `converged+verified` run of the project (no such run, or a commit git does not know: only `git status` and the files of every `fix.md` in `.redevkit/bugs/`): code changed outside a feature is judged too | The fix policy below applies |
   | Baseline | Any other file the project owns | Never a task, never `failed`. Notes: `baseline (pre-existing): N findings in M files` |
   | Out of scope | Code the project does not own: installed dependencies, vendored or third-party libraries, framework core files kept in the repository, generated, minified or build output, and files that the project's `.gitignore` ignores and git does not track | Never a task, never `failed`. Notes: `out of scope (third-party/generated): <paths>` |

   A finding that names no file (`npm audit`, a missing configuration such as the security
   headers) is in scope when a feature in scope created or changed the manifest, lockfile or
   configuration it is about, or created the application that lacks it; otherwise it is baseline.

   A secret finding on a value that is no credential (a fixture, a public key, a local default)
   is still in scope: its fix is a placeholder or an environment variable, or the marker
   `redevkit: allow-secret` with the reason in a comment on that same line
   (`.redevkit/audits/README.md` › Secret scan: search that heading and read only that section).
   The marker covers only the secret scan. Never
   mark a real credential: it is removed and rotated.

   A dangerous-pattern finding is fixed in the code. Only when the user reviewed that line and
   explicitly approved it, write `redevkit: allow-pattern (reason)` in a comment on it: the
   finding stays in the report as `low`. Never add this marker on your own to make a check pass.

   Keep the audit's real result (`PASS`, `FAIL`) in the table. An audit whose findings are
   all baseline or out of scope does not count as an audit `FAIL` for the verdict. A baseline
   finding of high or critical severity from the Security Scan is also listed under **Not
   verified** as a pre-existing risk, with the suggestion to treat it in its own feature
   (`redevkit-enhance`); it still does not block this verification. An in-scope finding that an open
   `[ ]` or blocked `[!]` Convergence task already covers is cited with that task ID, not
   appended again. The audits already skip
   dependency folders, build output, generated reports, minified files and what `.gitignore`
   ignores and git does not track; for any other out-of-scope path (prototypes, framework stock pages), suggest
   that the user add a gitignore-style pattern to `.redevkit/audit-ignore` (one per line),
   which every audit reads, or pass `--exclude PATTERN` for a single run. Never create or
   edit that file without the user's approval.
7. When the orchestrator run ends (pass, fail, timeout or error), stop the application step 3
   started, after any second run of step 5, as the preview command's stop procedure describes, and confirm its port is free.
   The same applies whenever the verification leaves steps 3–4 early (a failure, a gate, an
   interruption): an application the verify started never outlives the run. Record the stop
   in the execution evidence.

Priority when reading failures: Security → Lint → Schema → Tests → UX → SEO →
Lighthouse/E2E.

## Fix policy

The verify command does not edit application code.

**Which audit findings count** (the single rule; the verdict and the report follow it). Baseline
and out-of-scope findings never do (Audits step 6). In scope:

- A finding **counts** when it makes its audit exit `1`: at or above the severity the audit
  fails on (`high` in the orchestrators), or over the script's own limit. It blocks, or it gets
  or cites a task, as listed below.
- Every other in-scope finding is **advisory**: a warning, any finding of an audit that passed,
  and one below that severity in an audit that failed for another finding. Whatever its severity,
  it follows the round rule of a LOW convergence finding (`{{SKILL:redevkit-converge}}` step 6,
  with the round the verify decided in its step 2): a task in the first convergence round only; in
  a later round it is listed under Polish (not blocking), gets no task and does not change the
  verdict. So a finding that comes back in every run never keeps the loop going.
  - One that already has its `MANUAL` note under a done page audits task of a feature in scope, with a
    reason that still holds, was judged: no task and no citation. List it in the audit's Notes, with the task ID.
    A note never settles a finding that counts.
  - Its task may group the advisory findings of one audit. The audit may already exit `0`, so the
    VERIFY is that the finding is gone from its output.
  - A finding the project's code cannot resolve (security headers that the host sets) does not
    block its task: it ends `[X]` with a `MANUAL` note and the evidence, never `[!]`
    (`{{SKILLDIR:redevkit-tasks}}/references/task-format.md` › Advisory audit findings).
  - Report it in the audit's Notes too (`advisory: N findings`, with what they say). While an
    advisory finding of the Security Scan is still reported, list it also under **Not verified**, as
    a known risk.

Failures become either:

- **gaps** — missing behavior, every audit finding that counts and is not under **failed**
  below and, in the first convergence round, every advisory one that no such note settled: appended as tasks to this
  run's `## Phase N: Convergence` in the active feature's `tasks.md` (the one step 2
  appended, otherwise a new one; a finding in an Unverified feature's file cites that
  feature), same grammar as the other tasks; the VERIFY of such a task may re-run the one
  audit that reported the finding, never an orchestrator
  (`{{SKILL:lint-and-validate}}` › When Checks Run). One that counts and is LOW (when the audit
  gives no severity, rate it by the scale of `{{SKILL:redevkit-converge}}` step 4)
  follows the same round rule as an advisory one; or
- **failed** — a `FAIL` test run (step 1), build failure, application that does not start,
  broken critical flow, or a **blocking audit**: an in-scope Security Scan finding of `high` or
  `critical` severity (the ones that make the scan exit 1), or a Lint Check `FAIL` (exit 1)
  with errors in in-scope files. No other audit blocks. The handoff follows
  the cause, as the verify command's Handoff lists it (the first that applies wins): a test
  run that failed by `environment` → no command, fixed outside the code, then the verify
  again; by `test-defect` → no command, the question for the user is pending, then the verify
  again (its test procedure corrects the test or follows the answer); by `not-implemented` →
  the create command; everything else (a `product-defect`, build, start, flow or blocking
  audit) → the debug command, which hands back to the verify (global loop, G5 after 3 debug
  rounds).
  Test failures classified `baseline` (pre-existing, before the project's first fully green
  whole-suite run) never count as failed.

## Verdict

| Verdict | When |
| --- | --- |
| `converged+verified` | Test run `PASS`, no convergence gaps (a Polish list is not a gap), every executed step passed, no in-scope audit finding appended or cited a task in this run (baseline and out-of-scope findings never do, nor do the advisory and LOW ones that a later round lists as Polish) |
| `gaps` | Test run `PASS` and execution passed, but convergence left gaps (`tasks_appended`, or `tasks_open`: gaps already covered by open tasks) or in-scope audit findings, none of them blocking, appended or cited tasks |
| `failed` | Any condition listed under **failed** above |

`SKIPPED` items never upgrade a verdict; they are listed so the user sees what was not
checked.

## Anti-patterns

| Anti-pattern | Instead |
| --- | --- |
| "It should work" | Run it and show the output |
| Only the happy path | Run at least one error path per critical flow |
| Compiling counts as working | Exercise runtime behavior |
| Skipping "trivial" changes | Verify everything that changed |
