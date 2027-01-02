---
name: redevkit-deploy
description: Deploy only after a full verify of the current code, with rollback plan, confirmation and smoke test.
short-description: Deploy with gates, rollback plan and smoke test
argument-hint: "[staging|production|<environment>] [--check | --rollback]"
invocation: user-only
---

# redevkit-deploy

{{#antigravity}}
**On Antigravity, before anything else:** no setting stops the model from activating this skill.
Unless the message you are answering is the user starting `/redevkit-deploy`, stop now: run nothing,
change nothing and tell the user that only they can start it. A mention, a quote, a pasted log or an
earlier message does not start it.

{{/antigravity}}
**Input:** {{ARGS}}

Arguments: the environment (asked when missing); `--check` runs the preconditions and the
pre-flight only; `--rollback` executes the rollback plan of the latest deploy report for that
environment that changed it (§ Rollback mode). Write artifacts in {{LANG}}; answer the user in the user's language.

## Purpose

Put the verified code into an environment (D27) with a written deploy plan, a rollback plan,
explicit confirmation and a smoke test, leaving a report in `.redevkit/deploys/`. Only the
user starts this command (D28): it is never invoked by the model, never part of an `--auto`
chain and never triggered by another command's handoff.

## Preconditions

1. **Invoked by the user** in this turn. If you reached this file any other way, stop.
2. Memory initialized. If not, suggest `{{CMD:redevkit-new}}` and stop.
3. **Verified evidence on the current code.** Choose the reference run and compare it with
   the current code exactly as `{{SKILLDIR:redevkit-test}}/references/code-state.md` § Deploy
   reference run describes: the latest run of the active feature's `verification.md` must be
   `converged+verified`, have the Tree fingerprint of the current code, no run of the active
   feature's `test-report.md` after the test run it used may be `FAIL` (a later red test
   invalidates it, even on the same code), and no feature may be listed on `active.md` ›
   `- Unverified:`. A test run is never enough: it covers the active spec only. With no active
   feature, or one nothing was built for, that section names the feature to look at.
   - All true → precondition status `OK`.
   - Anything else → `BLOCKED`: refuse and require `{{CMD:redevkit-verify}}`; when the code
     state cannot be computed, say so instead of asking for another verify. The only way past
     is `OVERRIDDEN`: the user states a reason, recorded in their words in the report; the
     run still stops at G6.
   - `--rollback` skips this precondition: it restores an earlier artifact, not the current
     code, so an unverified working tree never blocks it. The report's precondition status is
     `n/a (rollback)`; G6 and G4 still apply (§ Rollback mode).
4. Templates resolve per T10: `.redevkit/templates/overrides/reports/deploy.md` if it exists,
   otherwise `.redevkit/templates/reports/deploy.md`.

## Memory phase 1

Recall per `{{SKILL:redevkit-memanager}}`: `MEMORY.md`, `active.md` (Last results), the
invariants in `system.md`, `tech.md` (deploy platform, environments, build command),
`constitution.md`. Print `📖 Memory loaded. Last entry: YYYY-MM-DD.`

## Questions

Ask one question at a time, at most 3 options with the recommended one first and marked
"(Recommended)", at most 5 questions in this run besides the confirmations. Deploy decisions
are never assumed: in a non-interactive run, stop at the first confirmation and report what
is pending. Personas never ask: they return the question to you.

{{ASK}}

## Steps

### 1. Environment and platform

- Environment from the input; otherwise ask: staging (Recommended when one exists),
  production, or another named environment.
- Platform from `tech.md` (the deploy platform and environments recorded there by an
  earlier deploy), else from files: `vercel.json`, `netlify.toml`,
  `fly.toml`, `railway.json`/`railway.toml`, `render.yaml`, `Procfile`, `Dockerfile`,
  `docker-compose.yml`, Kubernetes manifests, a deploy workflow in CI.
- **A target folder inside the project** that git does not ignore: the published copies count as code
  of the project, so the Tree fingerprint changes and the next deploy is `BLOCKED` until a new verify.
  Say it in the deploy plan and in the confirmation question, with the way out: a folder outside the
  project, or its line in `.gitignore`, which the user adds before that verify. Never create
  `.redevkit/audit-ignore` for it: the fingerprint does not read that file.

### 2. Plan the deploy and the rollback

Prepare the plan with the devops persona using `{{SKILL:deployment-procedures}}` and
`{{SKILL:server-management}}`: {{DELEGATE:devops-engineer}}. It returns, without executing:

- **Pre-flight:** build, type check, lint, no hard-coded secrets, environment variables
  documented, dependency audit. Run the read-only checks now and record the results; step 4
  says what a `FAIL` does.
- **Deploy plan:** ordered commands, version or commit, migrations, expected duration,
  health and smoke checks.
- **Rollback plan:** previous version or artifact id, the exact rollback commands, data and
  migration rollback, how to confirm the rollback worked.

`--check` ends here: show the Preconditions table, the pre-flight results and both plans in
the answer and stop. No report is written, because nothing was deployed.

### 3. Write the report draft

Write `.redevkit/deploys/YYYY-MM-DD-<environment>.md` from the template (if that file already
exists, add `-2`, `-3`, … before `.md`; never overwrite a report): Preconditions table
(reference verify run, test runs after it, Unverified features, Tree fingerprint, HEAD,
working tree, `OK`/`BLOCKED`/`OVERRIDDEN`, override reason), Pre-flight table
(the results of step 2), deploy plan, rollback plan. Never write secrets.

### 4. Confirm (G6)

Show the pre-flight results, the plan and the rollback plan and ask for confirmation: deploy now,
or cancel.

- **Failed pre-flight.** A `FAIL` in the build, the type check or the secret check → outcome
  `aborted`; stop, without asking for the confirmation, unless the user states a reason to go on.
  Quote that reason in the Notes of the check, in the user's words, as for `OVERRIDDEN`; it is not
  the confirmation, which still follows. Any other `FAIL`, and every `SKIPPED` check, is named in
  the confirmation question.
- **Production** needs an explicit confirmation that names the environment ("deploy to
  production"); a generic "yes" is not enough. Quote it, with the time, in the report's
  Production confirmation section.
- Irreversible steps inside the plan (data migrations that drop or rewrite data) are listed
  separately and confirmed again (G4), in any environment; quote that confirmation, with the
  time, in the same section.
- Cancelled, or no confirmation possible (non-interactive run) → outcome `aborted`; stop.

### 5. Execute

Run the deploy commands in order, capturing each exit code and the relevant output. A failed
step stops the sequence: report it and offer the rollback plan; run the rollback only after
confirmation (G4).

### 6. Smoke test

After the deploy: HTTP check of the public URL (or the platform's health command) and the
critical flows from `quickstart.md` that are safe to run against that environment. A failed
smoke test → offer the rollback (confirmation required).

### 7. Finalize the report

Execution log, smoke-test table, URLs and the outcome: `succeeded`, `failed`, `rolled-back`
or `aborted`. Tokens stay in English in every language.

### Rollback mode

`--rollback`: read the latest report (the greatest **Started** value in the report headers, never
the order of the file names: `-10` sorts before `-2`) for the environment whose outcome shows that the
environment was changed and still is: `succeeded`, or `failed` when its execution log shows
that the publication step completed (a later step or the smoke test failed and no rollback
ran). Skip `aborted` reports and `failed` reports that stopped before any step changed the
environment. When a newer rollback report (outcome `rolled-back`) names that report as the
one it rolled back, the publication was already undone: say so and roll back further only
from a report the user names. Show the chosen report and its rollback plan, confirm (G6, and
G4 for data), execute, smoke test, and write a new report for today that names the report it
rolled back and whose outcome is `rolled-back` (or `failed`).

## Gates that apply

| Gate | Where |
| --- | --- |
| G6 | The whole command (user-triggered only) and step 4 confirmation |
| G4 | Irreversible steps, executing a rollback, data migrations |
| G3 | The plan would violate the constitution: stop |

## Artifacts

`.redevkit/deploys/YYYY-MM-DD-<environment>.md`.

## Memory phase 3

Save per `{{SKILL:redevkit-memanager}}`: `changelog.md` (deployed version, environment,
date, verdict), `active.md` (phase `deploy`, unless the outcome is `aborted`; Recent events: the
deploy and its outcome; Next steps),
`tech.md` (platform and
environments when learned), `MEMORY.md` (an index line for the deploy ends in
`→ .redevkit/deploys/<file>.md`). Never write secrets, tokens or credentials. Print
`💾 Memory updated (files).`

## Evidence rule

`succeeded` is claimed only after the deploy commands exited successfully and the smoke test
observed a healthy response; quote the status codes. The Preconditions table shows reference
and current values side by side. A skipped check is `SKIPPED (reason)`, never `PASS`.

## Handoff

- `succeeded` → `{{CMD:redevkit-status}}` to review, or `{{CMD:redevkit-plan}}` for the next
  feature.
- `failed` or `rolled-back` → `{{CMD:redevkit-debug}}` with the failing step and its output.
- `BLOCKED` → `{{CMD:redevkit-verify}}`; with the code state unavailable, the fix named in
  the code-state reference.
- `aborted` → nothing changed; run `{{CMD:redevkit-deploy}}` again when ready. After a failed
  pre-flight, `{{CMD:redevkit-debug}}` with the failing check and its output comes first.
- Never chained by `--auto`.
