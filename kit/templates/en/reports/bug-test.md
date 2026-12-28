---
type: bug-test
---

# Bug verification: [SHORT TITLE]

- **Slug**: [SLUG]
- **Tested**: [YYYY-MM-DD]
- **Assessment**: `assessment.md` (same directory)
- **Fix**: `fix.md` (same directory)
- **Result**: [verified | partial | failed]

<!--
Filled in by the skill `redevkit-bug-test`: read it before you write this file.
Keep these tokens in English: verified, partial, failed, PASS, FAIL, SKIPPED, clean, dirty.
verified: `fix.md` has the status applied, the original reproduction was exercised and no longer
fails, the regression test passes and the relevant suite is green.
partial: the symptom is gone but a check is inconclusive or skipped (including a reproduction
that could not be exercised), or an unrelated regression appeared.
failed: the symptom still reproduces, or the fix breaks the suite.
A `fix.md` with the status partial or not-applied never ends verified: failed when the symptom
reproduces or the fix breaks the suite, otherwise partial.
-->

## Summary

[One or two sentences: does the bug still reproduce, did the fix hold, any regressions.]

## Checks

| Check | Command or action | Exit code | Result | Notes |
| --- | --- | --- | --- | --- |
| Original reproduction (after the fix) | `[COMMAND OR STEPS]` | [EXIT CODE] | PASS / FAIL / SKIPPED ([REASON]) | [PASS = the symptom no longer occurs] |
| Regression test | `[COMMAND]` | [EXIT CODE] | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |
| Relevant suite | `[COMMAND]` | [EXIT CODE] | PASS / FAIL / SKIPPED ([REASON]) | [N passed, N failed, N skipped] |
| Lint / type-check | `[COMMAND]` | [EXIT CODE] | PASS / FAIL / SKIPPED ([REASON]) | [NOTE] |

## Output excerpts

```text
[FINAL SUMMARY LINES OR THE FAILING ASSERTION]
```

## Code state

- **Commit (HEAD)**: `[SHA]` or `n/a (not a git repository)`
- **Working tree**: [clean / dirty — changed files]

## Residual risks

- [Environment not covered, intermittent behavior, or none]

## Recommendation

[Every result hands back to the loop that sent the failure: redevkit-test (spec scope) or
redevkit-verify (global scope).
verified: the bug closes when the verify confirms the fix /
partial: name what remains unproven /
failed: the next debug opens a new bug linked to this one.]
