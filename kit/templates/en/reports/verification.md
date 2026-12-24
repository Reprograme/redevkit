---
type: verification
---

# Verification: [FEATURE NAME]

- **Feature**: `specs/[NNN-short-name]/`
- **Inputs**: `spec.md`, `plan.md` (when present), `tasks.md`, `test-report.md` (same directory)

<!--
Append-only. Add one "Run" section at the end of this file for each verify execution.
Never edit or delete a past run. Keep these tokens in English: converged+verified, gaps,
failed, PASS, FAIL, SKIPPED, clean, dirty.
-->

## Run [YYYY-MM-DD HH:MM] — [converged+verified | gaps | failed]

### Code state

| Field | Value |
| --- | --- |
| Commit (HEAD) | `[SHA]` or `n/a (not a git repository)` |
| Branch | `[BRANCH]` |
| Working tree | clean / dirty |
| Changed files | [none, or the `git status --porcelain --untracked-files=normal` list] |
| Tree fingerprint | `sha256:[HASH]` or `n/a (no Python interpreter)` |

<!--
Same script as the test report: redevkit-test/references/code-state.md.
-->

### Test evidence

| Field | Value |
| --- | --- |
| Test run | `test-report.md`, run [YYYY-MM-DD HH:MM] — [PASS \| FAIL] — scope [global \| spec (full suite)] |
| Source | [ran in step 1 \| reused: same code state as the current code] |
| Failure class (FAIL run) | [product-defect \| not-implemented \| test-defect \| environment \| none] |
| Baseline failures | [N pre-existing failing tests (listed under Not verified) \| none] |
| Features in scope | [specs/NNN-name (active), plus each Unverified feature covered, or none] |

<!--
A FAIL test run ends the verification here: verdict failed, and the Convergence, Execution
and Audits sections are SKIPPED (test run FAIL).
-->

### Convergence

- **Result** (per feature in scope): [specs/NNN-name: converged / gaps found]
- **Convergence round**: [first (no `Phase N: Convergence` in the active feature's `tasks.md` yet) | later]
- **Tasks appended**: `Phase [N]: Convergence` in the active feature's `tasks.md`, [T0NN–T0NN] (with the feature each one comes from), or none

| Gap | Source (spec, plan or task) | Task appended |
| --- | --- | --- |
| [WHAT IS MISSING OR DIFFERENT] | [FR-00N, US1 scenario 2, plan section, T0NN] | [T0NN] |

**Polish (not blocking)**: [LOW findings of a later round, each with its evidence and source, or none]

<!--
LOW findings become tasks only in the first convergence round. From the second round on a new
LOW finding is listed here and gets no task: it is not a gap and never changes the verdict.
CRITICAL, HIGH and MEDIUM findings become tasks in every round. An audit finding that is LOW, or
advisory whatever its severity (see Audits), follows the same round rule as a LOW finding and is listed here in a later round.
-->

### Execution evidence

| Step | Command | Exit code | Observed result |
| --- | --- | --- | --- |
| Build | `[COMMAND]` | [EXIT CODE] | [compiled without errors, or the error] |
| App start | `[COMMAND]` | [EXIT CODE] | [listening on URL, or the error], or SKIPPED ([REASON]) |
| App stop (after the audits) | `[COMMAND]` | [EXIT CODE] | [port free], or SKIPPED ([REASON]) |

#### Critical flows

| Flow | Steps | Expected | Observed | Result |
| --- | --- | --- | --- | --- |
| [FLOW NAME] | [request, click path or command] | [EXPECTED] | [OBSERVED] | PASS / FAIL / SKIPPED ([REASON]) |

```text
[SHORT OUTPUT EXCERPTS THAT PROVE THE RESULTS ABOVE]
```

### Audits

- **Runner**: `verify_all.py` / `checklist.py` / project commands (no Python available)
- **Project type**: [PROJECT TYPE]

| Audit | Command | Result | Notes |
| --- | --- | --- | --- |
| [AUDIT NAME] | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [in scope: N findings; advisory: N findings; baseline (pre-existing): N findings in N files; out of scope (third-party/generated): paths] |

<!--
Only in-scope findings (files the features in scope created or changed) become tasks or failed. One
that makes its audit FAIL counts in every round. Advisory findings (warnings, and findings below the
severity the audit fails on) become tasks only in the first convergence round; later they are Polish.
Baseline and out-of-scope findings are listed in Notes and never change the verdict.
-->

### Not verified

- [What could not be exercised and why; what waits for approval, as SKIPPED (waiting for approval) with the command that approves it; advisory Security Scan findings; or none]

### Assumptions

- [Assumption taken in this run and why, or none]

### Verdict

**[converged+verified | gaps | failed]** — [one or two sentences with the decisive evidence].

<!--
converged+verified: whole-suite test run PASS (baseline failures aside); no convergence gaps in any feature in scope (the Polish list is not a gap); build and critical flows pass; no
in-scope audit finding appended or cited a task in this run (baseline and out-of-scope findings never
do, nor do the advisory and LOW ones a later round lists as Polish).
gaps: test run PASS and execution passes, but convergence or in-scope audit findings that do not
block appended tasks, or open tasks already cover a gap (`tasks_open`).
failed: the test run is FAIL, or the build, a critical flow or a blocking audit fails (an in-scope
high or critical Security Scan finding, or a Lint Check FAIL in in-scope files). An application that does not start is failed too.
-->

- **Correction cycle** (after this run): debug rounds [N]/3 · rounds without convergence [N]/3
- **Unverified** (after this run): [none | specs/NNN-name, …]
- **Next step**: [redevkit-deploy (user-triggered) or redevkit-plan | redevkit-create or redevkit-enhance (gaps) | redevkit-debug (failed) | redevkit-create (failed: not-implemented) | fix the environment and run redevkit-verify again (failed: environment) | answer the question the test run names, then run redevkit-verify again (failed: test-defect) | G5 reached: waiting for the user]
