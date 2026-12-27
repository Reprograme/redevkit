---
type: active
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
---

# Active context

## Active feature

- Feature: [specs/NNN-name or none]
- Phase: [none | specify | plan approved | implementation | test | debug | verify | deploy]
- Plan approved: [YYYY-MM-DD | no]

## Where we are

[One to three sentences on the current state of the work.]

## Recent events

<!-- Newest first, one line each (about 200 characters at most): - YYYY-MM-DD — what happened — why.
     Past 15 events (or 8,000 characters with more than 12), the 8 newest stay; older ones are
     summarized, with their dates, into changelog.md › Consolidated history. -->

- [YYYY-MM-DD] — [what happened] — [why]

## What works

- [Feature or part of the system that works and was verified.]

## What's left

- [What still needs to be built, in priority order.]

## Next steps

- [What comes next. This is a plan, not a fact.]

## Known issues

- Bug [slug]: [open | closed (verify YYYY-MM-DD) | closed (user YYYY-MM-DD) | closed (assessment: <outcome>)] — [.redevkit/bugs/slug/]
- [Limitation or technical debt not yet resolved.]

## Last results

<!-- Before the first run, the Test, Verify and Debug lines hold only `none`. -->

- Test: [PASS | FAIL (failure classes)] — [YYYY-MM-DD HH:MM] — [scope spec | spec (full suite) | global] — [run by redevkit-test | redevkit-verify (step 1)] — [command] — [report path]
- Verify: [converged+verified | gaps | failed] — [YYYY-MM-DD HH:MM] — [report path] [· invalidated by test FAIL YYYY-MM-DD HH:MM]
- Debug: [specs/NNN-name] — [bug slug] — [YYYY-MM-DD HH:MM] — [verified | partial | failed] — [.redevkit/bugs/slug/]
- Failing scope: [specs/NNN-name] — [spec | global | none]
- Test cycle: [specs/NNN-name] — debug rounds [N]/5 [· G5 reached YYYY-MM-DD HH:MM, waiting for the user]
- Correction cycle: [specs/NNN-name] — debug rounds [N]/3 · rounds without convergence [N]/3 [· G5 reached YYYY-MM-DD HH:MM, waiting for the user]
- Unverified: [none | specs/NNN-name, specs/NNN-name]

## Workflow preferences

- Branch per feature: [always | never | ask]
- [Other workflow preference, for example commit only when asked.]
