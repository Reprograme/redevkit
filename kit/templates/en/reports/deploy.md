---
type: deploy
---

# Deploy: [ENVIRONMENT] — [YYYY-MM-DD]

- **Environment**: [ENVIRONMENT]
- **Production**: yes / no
- **Started**: [YYYY-MM-DD HH:MM]
- **Triggered by**: [USER] (deploys run only when the user invokes them)
- **Features**: `specs/[NNN-short-name]/`
- **Outcome**: [succeeded | failed | rolled-back | aborted]
- **Rollback of**: [the report this `--rollback` run rolled back, or none]

<!--
Never write secrets (tokens, passwords, keys, connection strings) in this file.
Keep these tokens in English: PASS, FAIL, SKIPPED, OK, BLOCKED, OVERRIDDEN, n/a, succeeded,
failed, rolled-back, aborted, clean, dirty.
-->

## Preconditions

| Check | Reference (from report) | Current | Result |
| --- | --- | --- | --- |
| Reference run | [verification.md, run YYYY-MM-DD HH:MM] | — | — |
| Reference verdict | [converged+verified] | — | OK / BLOCKED |
| Test runs after the reference | [test-report.md, run YYYY-MM-DD HH:MM it used] | [none / all PASS / FAIL run YYYY-MM-DD HH:MM] | OK / BLOCKED |
| Unverified features | — | [none / specs/NNN-name, …] | OK / BLOCKED |
| Tree fingerprint | `sha256:[HASH]` | `sha256:[HASH]` | OK / BLOCKED |
| Commit (HEAD) | `[SHA]` | `[SHA]` | — |
| Working tree | [clean / dirty] | [clean / dirty] | — |

- **Precondition status**: OK / BLOCKED / OVERRIDDEN / n/a (rollback)
- **Override reason**: [required when OVERRIDDEN, written in the user's words; otherwise none]

<!--
Reference run and comparison: redevkit-test/references/code-state.md (the single
definition). The reference is the latest verify of the active feature (or of the feature that section names), never a test run.
BLOCKED when there is no verify run, when it is not converged+verified, when a test run after
the one it used is FAIL (even on the same code), when a feature is still Unverified, when the Tree fingerprint differs (the code changed after it) or when the
code state cannot be computed. Commit and working tree are context only.
A `--rollback` run restores an earlier artifact, not the current code: it skips this check,
writes `n/a (rollback)` as the status and leaves the rows above as `—`; G6 and G4 still apply.
-->

## Pre-flight

| Check | Command | Result | Notes |
| --- | --- | --- | --- |
| Build | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| Type check | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| Lint | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| No hard-coded secrets | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| Environment variables documented | `[COMMAND OR FILE]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| Dependency audit | `[COMMAND]` | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |

<!-- A `--rollback` run has no pre-flight: replace the table with `n/a (rollback)`. -->

## Deploy plan

| # | Step | Command or action | Expected result |
| --- | --- | --- | --- |
| 1 | [STEP] | `[COMMAND]` | [EXPECTED RESULT] |

- **Version or artifact**: [TAG, IMAGE, BUILD ID]
- **Migrations**: [none, or list with reversibility]
- **Configuration and secrets**: [where they come from, never their values]
- **Expected duration**: [estimate]
- **Expected downtime**: [none, or estimate]

## Rollback plan

- **Trigger**: [conditions that start a rollback, e.g. smoke test FAIL, error rate above N%]
- **Data considerations**: [backups taken, irreversible migrations, or none]

| # | Step | Command or action | Expected result |
| --- | --- | --- | --- |
| 1 | [STEP] | `[COMMAND]` | [EXPECTED RESULT] |

## Production confirmation

- **Required**: yes / no
- **Confirmation**: [the user's explicit confirmation, quoted, with time] / not applicable
- **Irreversible steps (gate G4, any environment)**: [each step, with the user's second confirmation, quoted, with time] / none
- **Rollback plan reviewed by the user**: yes / no / not applicable

## Execution log

| Time | Step | Command | Exit code | Observed result |
| --- | --- | --- | --- | --- |
| [HH:MM] | [STEP] | `[COMMAND]` | [EXIT CODE] | [RESULT] |

```text
[SHORT OUTPUT EXCERPTS]
```

## Post-deploy smoke test

| Check | Command or URL | Expected | Observed | Result |
| --- | --- | --- | --- | --- |
| [CHECK] | `[COMMAND OR URL]` | [EXPECTED] | [OBSERVED] | PASS / FAIL / SKIPPED ([REASON]) |

## Outcome

[One or two sentences: what was deployed, where, and the evidence that it works. If rolled
back, what triggered it and the state after the rollback.]

- **Follow-ups**: [monitoring, cleanup, tickets, or none]
