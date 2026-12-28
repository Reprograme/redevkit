---
name: redevkit-specify
description: Create specs/NNN-name/spec.md, run its quality loop and set it active.
---

# redevkit-specify

Internal phase. Writes WHAT the feature must do and WHY, never HOW. Called by
`{{CMD:redevkit-plan}}` (step specify), by `{{CMD:redevkit-enhance}}` (light spec when no
feature matches) and by `{{CMD:redevkit-post-quantum}}` (the fix spec of an audit).

Write the spec in the project language ({{LANG}}). Answer the user in their language.

## Input (from the calling command)

- The feature description the user gave to the command. If it is empty, stop and ask the
  caller for it; never invent a feature.
- Mode: `full` (default) or `light` (enhance: only the stories and requirements the change
  touches).
- `--auto` flag, if the command runs in auto mode.
- Optional: an assessment brief from `.redevkit/assessments/<slug>/decision.md` (after a
  `go` in `{{CMD:redevkit-brainstorm}}`).
- Optional: a post-quantum audit brief, either from `{{CMD:redevkit-post-quantum}}` directly
  or from a parked report `.redevkit/post-quantum/<file>.md` (its "Brief for redevkit-plan"
  section, "Brief para o redevkit-plan" in Portuguese artifacts, given to
  `{{CMD:redevkit-plan}}`). After step 4, a parked report is MOVED (never copied) to
  `specs/NNN-short-name/pqc-audit.md`: set its Feature line to the new folder and remove that
  brief section. The report keeps one home. A post-quantum brief never updates a finished
  post-quantum feature (rule in `{{SKILL:redevkit-post-quantum}}` step 1), even when it is
  still the active one: it opens a new feature.

One invocation creates at most one feature. If `.redevkit/memory/active.md` already points to
a feature with the same intent, update that spec instead of creating a new one.

## Steps

1. **Short name.** Derive 2-4 meaningful words from the description, in action-noun form
   (`user-auth`, `fix-payment-timeout`, `analytics-dashboard`). Lowercase ASCII kebab-case:
   transliterate accents (`autenticação` → `autenticacao`), keep acronyms (`oauth2-api`),
   at most 40 characters.
2. **Next number (D53).** List the directories in `specs/` whose names start with three or
   more digits and a hyphen. `NNN` = highest number + 1, zero-padded to 3 digits (`001` when
   `specs/` is empty or missing; after `999`, continue with `1000`). Use the highest number,
   not the count, so gaps are never reused.
3. **Collision check.** Re-list `specs/` right before creating the directory. If any
   `specs/NNN-*` already exists, take the next free number. If duplicates already exist
   (for example two `specs/004-*` after merging branches), report them and offer to
   renumber the most recently created one to the next free number: rename the directory and
   search `specs/` and `.redevkit/` (a hidden folder: include it) for the old
   `NNN-short-name`. Update the live references: the front matter, headers and paths of its
   artifacts and checklists, the header of its reports, open tasks of other features that carry
   one of its tasks, the Feature and Test report lines of the bug assessments, `active.md` and
   the index lines of `MEMORY.md`. Leave history as written: past runs of a report,
   `changelog.md`, deploy records (`.redevkit/deploys/`) and `.redevkit/memory/archive/`. The
   branch keeps its name, and so does the `**Branch**` line. Renaming needs the user's
   confirmation.
4. **Create** `specs/NNN-short-name/`.
5. **Resolve the template.** Use `.redevkit/templates/overrides/spec.md` if it exists,
   otherwise `.redevkit/templates/spec.md`. Use it as the structure of
   `specs/NNN-short-name/spec.md`.
6. **Load constraints.** Read `.redevkit/memory/constitution.md`, `project.md` (scope, out of
   scope, audience) and `system.md` (invariants). The spec must not contradict them; a
   conflict with a MUST principle is gate G3: stop and report it to the caller.
7. **Write the spec.**
   1. Extract actors, actions, data and constraints from the description.
   2. Write prioritized user stories (P1 first), each independently testable, with
      Given/When/Then acceptance scenarios. If no user flow can be determined, stop and
      tell the caller what is missing.
   3. Write testable functional requirements `FR-001...`; key entities when data is
      involved; edge cases.
   4. Write measurable, technology-agnostic success criteria `SC-001...` (time, rate,
      count, satisfaction; no frameworks, databases or APIs).
   5. For unclear aspects, make informed guesses from context and common practice and
      record each one under Assumptions. When the description contradicts itself, quote both sides
      there with the reading you adopted, also when a story already applies it. Insert `[NEEDS CLARIFICATION: specific question]`
      only when the choice changes scope, security or UX, has several reasonable readings
      and no reasonable default. **At most 3 markers**, prioritized scope > security and
      privacy > UX > technical detail.
   6. Fill the Input line with the user's description, quoted. Leave the Clarifications
      and Enhancements sections empty (keep them; enhance appends to the latter).
   7. Remove optional sections that do not apply (do not leave "N/A"); keep section order
      and headings; replace every fill-in field (`[FIELD]`, `<FIELD>`). Remove the `**Branch**`
      line: only the branch offer (step 11) writes it. The mode and the approval
      live only in the front matter (`mode`, `status`; tokens in English): write no status line
      in the body.
8. **Quality loop.** Create `specs/NNN-short-name/checklists/requirements.md` and run the loop
   in [requirements-checklist](references/requirements-checklist.md): up to 3 iterations,
   fixing the spec after each one (`light` mode: one iteration, see below).
9. **Resolve markers now.** If `[NEEDS CLARIFICATION]` markers remain, follow
   `{{SKILL:redevkit-clarify}}` in `markers` mode (only those markers, one question at a
   time). Then re-run the quality loop once. Questions asked here count toward the calling
   command's limit of 5.
10. **Set the active feature.** Update the Active feature section of
    `.redevkit/memory/active.md` with the path `specs/NNN-short-name`, the phase `specify` and
    `- Plan approved: no`, following `{{SKILL:redevkit-memanager}}`. A new active feature also
    starts new Failing scope, Test cycle and Correction cycle lines, and appends the previous
    active feature to `- Unverified:` unless its latest verify is `converged+verified` on the
    current code with no approved task left open, or its plan was never approved and nothing was
    built for it, or it was approved and not started, with no `[X]` and no `[!]` task (rules in `{{SKILLDIR:redevkit-test}}/references/loops.md`). Tell the user in one line when a
    feature was added to the list, or left out as unapproved or not built (also recorded in `changelog.md`,
    as loops.md says).
11. **Offer the branch** as described below.

## Branch offer (D38)

Only inside a git repository (`git rev-parse --is-inside-work-tree` succeeds); otherwise skip
it and never run `git init`. Read the branch-per-feature line (`Branch per feature` /
`Branch por feature`) in the Workflow preferences section of `.redevkit/memory/active.md`.
Its value is one of three English tokens, written the same in every project language: `always` creates `NNN-short-name` without asking, `never` skips,
`ask` (or no value yet) asks with these options: create the branch and remember `always`
(Recommended); not for this feature (save `ask`); `never` for this project.

{{ASK}}

Save the chosen token. Create the branch with `git switch -c NNN-short-name`; if it already
exists, report it and do not switch. After creating it, add the `**Branch**:` line to `spec.md`,
below the Feature directory line, with the branch name; without a new branch the spec has no such
line. `active.md` does not record the branch: git knows the current one. Never commit.

## Light mode

`light` (D55, used by `{{CMD:redevkit-enhance}}`) changes these steps:

- Step 7: set `mode: light` in the front matter of `spec.md` (the template says `full`); fill
  only the stories, requirements, success criteria and assumptions the change touches; drop the
  other optional sections, but keep Clarifications and Enhancements (step 7.6).
- Step 8: exactly one quality iteration of `checklists/requirements.md` (check every item,
  fix the spec once, record what stays open); no loop.
- Step 9: resolve markers as usual, but do not re-run the quality iteration afterwards.
- Step 11: skip the branch offer unless the caller asks for it.

The other steps run as in `full`. No `plan.md` is written; later phases take the technical
context from `.redevkit/memory/tech.md` and `system.md`.

**Which spec is lightweight** (the single rule; the other commands and phases refer here): the
one whose front matter says `mode: light`. With `mode: full`, a missing `plan.md` is a missing
artifact: `{{CMD:redevkit-plan}}` writes it. A spec without the field (written by an older kit)
is lightweight when `spec.md` and `tasks.md` exist and `plan.md` does not. When the plan command
writes a `plan.md` for a lightweight spec, it sets `mode: full`.

## Approval (G2)

The single rule about what an approval covers; the other commands and phases refer here.

- **It belongs to one feature and to the text the user saw.** It is recorded as
  `status: approved` in the front matter of that feature's `spec.md` (and of its `plan.md`, when it
  exists) and as the date on `- Plan approved:` in `active.md`, a line that speaks only for the
  feature on `- Feature:`. Make the feature active before recording its approval. An approved
  feature made active again with nothing waiting keeps its approval: `- Plan approved:` gets its
  date back (from `changelog.md` or Recent events, else the `updated` value of its `spec.md`).
- **A change the user has not approved withdraws it:** `status: draft`, `- Plan approved: no`, and
  one more front matter field in `spec.md`, which names the command that approves it:
  - `pending: enhance` — an enhancement or a lightweight spec, written with its tasks:
    `{{CMD:redevkit-enhance}}` step 4, or the plan when the user chooses it;
  - `pending: plan` — anything else, a plan revision or a clarification that changes the plan or
    tasks outside such an enhancement: only `{{CMD:redevkit-plan}}` step 8. It replaces
    `pending: enhance` when both apply.

  The field stays with the feature when another one becomes active, and only the approval removes
  it, after that command showed the user everything that waits, or the discard below.
- **Discarding what waits** is another answer to the approval question. Only the user gives it, never
  a recommendation, and the command that approves the change does it, also when its input asks for it:
  - `pending: enhance`: delete the change's sections of `spec.md` and its Enhancement phases with no
    `[X]` task from `tasks.md`;
  - `pending: plan`: restore each file the change touched as it was in git at the last commit whose
    `spec.md` was approved, show the difference before writing, and keep the `[X]` and `[!]` marks,
    notes and Convergence tasks added since. When git does not have that version, say so: the
    change is undone as a plan revision, which needs its own approval.

  Then set `status: approved`, remove `pending`, give `- Plan approved:` its date back as above and
  record `discarded: specs/NNN-name — change — reason` in `changelog.md`; the next step is the one
  `{{CMD:redevkit-status}}` gives. A feature never approved before (a first plan, a lightweight
  spec with no `[X]` task) has nothing to go back to: it is abandoned
  (`{{SKILLDIR:redevkit-test}}/references/loops.md` § Unverified) and `- Feature:` becomes `none`.
- **What waits is not approved intent.** While the feature is not the active one, its change never
  becomes a task of another feature (`{{SKILL:redevkit-converge}}` step 3).
- **Without the field**, a feature with no `[X]` task and no approval was never approved: the plan
  approves it. For the active one, `- Plan approved:` decides: with a date, nothing waits; with
  `no`, an Enhancement phase with no `[X]` task that is the newest of its `tasks.md`, or a
  lightweight spec with no `[X]` task, reads as `pending: enhance`. `status: draft` alone proves nothing: kits up to 1.5.0 never wrote `approved`.

## Writing rules

- Focus on users and value; no tech stack, APIs or code structure in the spec.
- Every requirement must pass "testable and unambiguous".
- Reasonable defaults need no question: data retention, standard performance expectations,
  user-friendly error handling, the project's usual integration patterns.

## Report to the caller

- Feature directory and spec path; number and short name.
- Quality checklist result (`n/16` passing, open items).
- Clarifications resolved, assumptions recorded, markers left (should be 0).
- Branch: created, skipped (reason) or not a git repository.
