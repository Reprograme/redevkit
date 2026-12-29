---
name: redevkit-bug-test
description: Re-run a fixed bug's reproduction and suite; record verified, partial or failed.
---

# Bug: test

Third step of `{{CMD:redevkit-debug}}`. Prove by execution that the fix removes the bug and
breaks nothing, then write `.redevkit/bugs/<slug>/test.md` with the result `verified`,
`partial` or `failed`. Never change source code here.

## Input

The calling command passes the slug (usually reported by `{{SKILL:redevkit-bug-fix}}` in
the same session) and the mode.

## Rules

- **Evidence**: every check records the command, its exit code and an output excerpt. A
  check that did not run is `SKIPPED (reason)`, never `PASS`.
- **No over-claiming**: never mark `verified` when the original reproduction was not
  actually exercised, or when `fix.md` does not have the status `applied` (step 3);
  downgrade to `partial` and say why.
- **Writes** go only to `.redevkit/bugs/<slug>/`.
- **Language**: write the artifact in {{LANG}}. Keep result tokens (`verified`, `partial`,
  `failed`, `PASS`, `FAIL`, `SKIPPED`) in English.

## Slug

1. Resolve in order: slug given by the caller → slug reported earlier in this session
   (confirmed by `.redevkit/bugs/<slug>/fix.md`) → the only bug with `fix.md` and without
   `test.md` → ask (interactive) or stop listing the candidates (auto). Never guess.
2. Normalize it and check path safety by the slug rule (the same as
   `{{SKILL:redevkit-assess-intake}}` › Slug, which you need not open): lowercase ASCII, words joined
   by `-`, only `a-z`, `0-9` and `-`, at most 40 characters; `.redevkit/`, `.redevkit/bugs/` and the
   slug folder must be real directories (not symlinks) inside the project root: refuse and report
   otherwise.

## Questions

Ask only for consent to run a destructive, network-dependent or expensive check. Without
consent (or in auto mode), skip it and record `SKIPPED (reason)`. Questions count toward
the calling command's limit of 5. If you run as a subagent, return the question to the
orchestrator instead of asking.

{{ASK}}

## Preconditions

- `assessment.md` and `fix.md` must exist; otherwise stop and send the caller back to the
  missing phase. Read both: the symptom and reproduction come from the assessment, the
  status, the changes and the regression test from the fix.
- If `test.md` exists, never overwrite it: interactive, ask; auto, stop and report.

## Steps

1. **Plan the checks.** To prove the bug is gone: the original reproduction and the
   regression test. To prove nothing broke: the relevant suite (tests of the changed
   modules and of the feature; the full suite when the project has no narrower command) and
   lint or type-check when configured. Take commands from `.redevkit/memory/tech.md` (a
   `{paths}` word gives way to the test files, or is left out for the whole suite) or the project scripts.
2. **Run each check.** Record command, exit code and a short excerpt (final summary lines
   or the failing assertion). A check that `fix.md` › Light verification ran in this same debug
   run, with no file changed after it, is cited from there instead of run again; when that run is
   the identical reproduction command, cite it for the original reproduction too.
3. **Judge the result**:
   - `verified`: `fix.md` has the status `applied`, the original reproduction no longer fails,
     the regression test passes and the relevant suite is green;
   - `partial`: the symptom is gone but a check is inconclusive or skipped, or an unrelated
     regression appeared (a failure outside the code and behavior the fix changed);
   - `failed`: the symptom still reproduces, or the fix breaks the suite (a new failure in the
     code or behavior the fix changed).

   A `fix.md` with the status `partial` or `not-applied` never ends `verified`, even with every
   check green: the result is `failed` when the symptom still reproduces or the fix breaks the
   suite, otherwise `partial`, naming what was not fixed.
4. **Record the code state**: `git rev-parse HEAD` and `git status --porcelain --untracked-files=normal`.
5. **Write** `.redevkit/bugs/<slug>/test.md`. Template: use
   `.redevkit/templates/overrides/reports/bug-test.md` if it exists, otherwise
   `.redevkit/templates/reports/bug-test.md`.

## Return

Report to the calling command: `Slug: <slug>` on its own line, the path of `test.md` and the
result. By result:

- `verified` → the bug can be closed once the verify confirms it.
- `partial` → name what remains unproven or was not fixed.
- `failed` → name the evidence in `test.md`; the next debug opens a new bug directory linked
  to this one.

Whatever the result, the calling command finishes and hands back to the loop that sent the
failure: `{{CMD:redevkit-test}}` (spec scope) or `{{CMD:redevkit-verify}}` (global scope).
Never start a new assessment inside the same debug run: each loop is bounded by G5 (rules in
`{{SKILLDIR:redevkit-test}}/references/loops.md`).

The calling command records open or closed bugs in `.redevkit/memory/active.md`.
