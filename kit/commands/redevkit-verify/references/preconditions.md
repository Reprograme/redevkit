# Verification Edge Preconditions

Loaded by `redevkit-verify` when the active feature waits for approval, is missing, or has
nothing built yet.

- **The active feature waits for approval** (`- Plan approved: no`, or a `pending` field in its
  `spec.md`), or there is none, or it was not started (no `[X]` and no `[!]` task), and
  `- Unverified:` lists a feature with no `pending` (any listed one, when nothing of the active
  feature was approved yet): the create command would refuse the gaps of this run, or all of a
  feature nobody started would count as gaps, so first make a listed feature active, one with
  no `pending` if possible, as step 10 and › Approval of `{{SKILL:redevkit-specify}}` say. Tell
  the user which feature left and the command that resumes it (approved and not started: `{{CMD:redevkit-create}} specs/NNN-name`),
  here and in the answer at the end.
- **No active feature:** when some `specs/*/verification.md` has a run, make the feature with
  the most recent one (never one that `changelog.md` records as `abandoned:`) active (step 10
  of `{{SKILL:redevkit-specify}}`) and verify it. When none has, or with `project`, this is a
  run **without a feature**: its reports are `specs/test-report.md` and `specs/verification.md`,
  from the same templates, with Feature `none (project)`; steps 1, 3, 4 and 5 use them as those
  of a feature, and the deploy reads them there. Convergence is `SKIPPED (no feature spec)` and
  no gap; in scope are the changed files ([execution](execution.md) § Audits step 6). A finding
  that would become a task is listed under Not verified, since no command would run the task.
  Of `active.md` update only `- Test:` and `- Verify:`: step 6 does not apply. `--auto` never
  continues: § Handoff by the verdict, with no create (nothing is planned).
- **Nothing built yet in the active feature** (`- Plan approved: no` and no `[X]` task in its
  `tasks.md`, nor any `[!]`; or approved and not started, also with no `[X]` and no `[!]` task;
  or no `tasks.md`): it has nothing to verify. With `- Unverified: none`, stop, unless the code
  changed since the last verify. Take the feature, not abandoned, whose `verification.md` has
  the most recent run of all:
  - `converged+verified` on this code, and nothing after it that would block the deploy
    (`{{SKILLDIR:redevkit-test}}/references/code-state.md` § Deploy reference run) → stop and hand off to the command that approves
    the active feature (`{{SKILL:redevkit-specify}}` › Approval), or to
    `{{CMD:redevkit-create}}` when it is approved; the verified one can still go out.
  - any other run (a fix made since, outside any feature; a run that a later test `FAIL` invalidated) → make
    that feature active, as **No active feature** says, and verify it:
    otherwise nothing could ever verify this code before the new feature is built.
  - no feature has a run → stop with that same handoff, and say that `project` verifies the
    code as it is now.
