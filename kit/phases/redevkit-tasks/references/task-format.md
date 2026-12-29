# Task format (shared contract)

`redevkit-tasks` writes this format; `redevkit-implement`, `redevkit-converge`,
`redevkit-analyze` and every command that appends tasks read and write the same format.

## Task line grammar

```text
- [ ] T012 [P] [US1] description — path — @persona — VERIFY: criterion
```

| Part | Rule |
| --- | --- |
| `- [ ]` | Checkbox. Done is `- [X]` (uppercase), set only after the VERIFY criterion was observed. Blocked is `- [!]`: the retry budget was spent without meeting the criterion (see Blocked tasks) |
| `T012` | Sequential ID, zero-padded to 3 digits, in execution order; never reused or renumbered |
| `[P]` | Optional. Only when the task's files are disjoint from every other task in the same phase and it does not depend on an unfinished task of that phase |
| `[US1]` | Required in user story phases, absent in Setup, Foundational and Polish; optional in appended phases (Convergence, Enhancement) when the task traces to a story |
| description | Imperative, specific, one outcome, never starting with `[`; small (minutes, not hours); quote data-model constraints verbatim |
| path | Repo-relative file or directory the task touches; several paths separated by a comma and a space |
| `@persona` | Persona chosen with `{{SKILL:redevkit-route}}`, never `@orchestrator` |
| `VERIFY:` | Observable criterion: a command and its expected result, or a concrete check that the agent can run. A check only a person can make (timing a person, a real screen reader, a visual review, a reference device) is not a VERIFY: it stays a manual step of `quickstart.md` (see Manual checks). An audit in a VERIFY is one script of `.redevkit/audits/`, never `checklist.py` or `verify_all.py`; the page audits task names four, each run on its own (see Audits in a VERIFY) |

Separators are ` — ` (space, em dash, space). The tokens `T001`, `[P]`, `[US1]`, `@persona`
and `VERIFY:` are structural: they stay identical in every project language. Only the
description and the criterion are written in the project language.

Valid line pattern (for self-checks):

```text
^- \[( |X|x|!)\] T\d{3,} (\[P\] )?(\[US\d+\] )?[^\[].* — .+ — @[a-z-]+ — VERIFY: .+$
```

A description never starts with `[`, so that a repeated or misplaced `[P]` does not pass as text.
The pattern cannot exclude `@orchestrator`: a line with it as the persona is invalid too.

Examples:

```markdown
- [ ] T001 Create project structure per plan — src/, tests/ — @backend-specialist — VERIFY: directories exist
- [ ] T010 [P] [US1] Write failing contract test for POST /scores — tests/contract/scores.test.ts — @test-engineer — VERIFY: `npx --no-install vitest run tests/contract/scores.test.ts` fails (route missing)
- [ ] T013 [US1] Implement score service — src/services/score.ts — @backend-specialist — VERIFY: `npx --no-install vitest run tests/contract/scores.test.ts` passes
```

Wrong: missing ID, missing path, missing `@persona`, missing `VERIFY:`, `[P]` on two tasks
that edit the same file, `[US1]` in Setup, an audit orchestrator in a VERIFY.

### Audits in a VERIFY

A VERIFY may name a single audit script that judges the files of the task (for example
`<PY> .redevkit/audits/seo_checker.py .`), never an orchestrator: `checklist.py` and `verify_all.py` run
only inside `{{CMD:redevkit-verify}}` (the rule is `{{SKILL:lint-and-validate}}` › When Checks Run).
`<PY>` is the interpreter found as `.redevkit/audits/interpreter.md` describes. In the task, write that
interpreter (`python`, `python3` or `py -3`), never the script path alone: the scripts are installed
without the execute permission.
The page audits task of the Polish phase (a feature with web pages) names several scripts, each run
as a command of its own. Exit `3` (`SKIPPED`) counts as run:

```markdown
- [ ] T031 Run the page audits and fix what they find in this feature's files — src/ — @frontend-specialist — VERIFY: `python .redevkit/audits/seo_checker.py .`, then the same with `accessibility_checker.py`, `ux_audit.py` and `geo_checker.py`: every finding in this feature's files is fixed or has a note with the reason
```

When a task already written names an orchestrator, run in its place the single audits it includes
that judge the task's files, and say so in a note under the task; do not block it for that.

## Blocked tasks

A task whose retry budget was spent (`redevkit-orchestrate` step 7) is marked `- [!]` and
gets one indented note line right below it:

```markdown
- [!] T013 [US1] Implement score service — src/services/score.ts — @backend-specialist — VERIFY: `npx --no-install vitest run tests/contract/scores.test.ts` passes
  - BLOCKED 2026-11-12: database container does not start; needs: Docker running, or a test database URL in `.env.test`
```

- `BLOCKED` and `needs:` are structural tokens and stay in English; the reason and the need
  are written in the project language. The date is the day it was blocked.
- A blocked task is open work that no command retries on its own: it runs again only when
  the user asks (`redevkit-create --retry-blocked`, or naming the task). On success it
  becomes `- [X]` and the note stays as history.
- Tasks that depend on a blocked task stay `- [ ]` and are skipped until it is done.
- A blocked task is never deleted or renumbered. When the plan changes and other tasks do its work, or
  nothing needs it any more, the tasks phase adds a second note under it and the box stays `[!]`:
  `- REPLACED 2026-11-20: by T031, T032` (or `- REPLACED 2026-11-20: not needed, <reason>`).
  A replaced task is closed: wherever a command counts, retries or waits for blocked tasks it is not one
  of them, and what depended on it waits for the tasks that replace it. `REPLACED` stays in English.

## Manual checks

A check only a person can make belongs in `quickstart.md`, not in a VERIFY (see the VERIFY row).
When one still ended up in a VERIFY (an older plan or a hand-written task), the task is not
blocked for that part. The agent checks everything it can run; when that passes, the task
becomes `- [X]` with one indented note line that keeps the manual part open:

```markdown
- [X] T023 Validate the 300-item list and the time to add an item — specs/001-list/quickstart.md — @qa-automation-engineer — VERIFY: Q6.1 totals and each action within 100 ms; Q5.8 in about 15 s
  - MANUAL 2026-12-08: Q5.8 needs a person timing the flow; Q6.1 observed (median 18 ms)
```

The manual part is never reported as `PASS`: the test and verify reports list it under Not
verified (`SKIPPED (needs a person)`), as for any scenario that cannot be automated. A task
whose agent-runnable part fails follows the retry budget and Blocked tasks as usual. `MANUAL`
is a structural token and stays in English.

`MANUAL` is only for checks that need a person: a person timing a flow, a real screen reader,
a visual judgment, a reference device; and for the findings of the next section.

### Advisory audit findings

A Convergence task for an advisory audit finding (one that does not make its audit fail,
`redevkit-verify` › `execution.md` § Fix policy) is never left `[!]` because the finding stays. When
the project's code cannot resolve it (a header that only the host sets, a heuristic that does not
apply to this product), or the retry budget is spent and only the finding remains, the task
becomes `- [X]` with a `MANUAL` note that says who resolves or accepts it, and the evidence:

```markdown
- [X] T041 Set the security headers — public/ — @frontend-specialist — VERIFY: `python .redevkit/audits/security_scan.py .` no longer reports "No obvious security-header configuration found"
  - MANUAL 2026-12-24: the static host sets the headers at the deploy (no server in the project: `public/` only); still reported by the scan
```

First resolve what the code can. A change that breaks the build or the tests is undone, not noted.

The page audits task of the Polish phase ends the same way, with one `MANUAL` note per finding that
stays in this feature's files. The reasons are: the code cannot resolve it; the heuristic does not
apply to this product; or the fix would change the spec, a contract or `DESIGN.md`, which an audit
never decides. The note settles an advisory finding only: one that makes its audit fail is still a
gap for the verify.

### Checks that need a missing tool

A check the agent could run but whose tool is not installed (the Lighthouse CLI, a browser
such as Firefox) is neither a failure nor manual. As for a missing audit tool
(`.redevkit/audits/README.md` › SKIPPED semantics: search that heading and read only that
section), it is `SKIPPED`, never `PASS`. When the agent-runnable rest
passes, the task becomes `- [X]` with one indented note line per kind, `MANUAL` for a check
that needs a person and `SKIPPED` for one that needs a missing tool (with several checks of a
kind, one line per check, so each keeps its own evidence and install command):

```markdown
- [X] T032 Validate every quickstart scenario — specs/001-list/quickstart.md — @qa-automation-engineer — VERIFY: Q4.2 Lighthouse score 90 or more; Q5.3 renders in Firefox; Q6.1 totals correct
  - SKIPPED 2026-12-08: Q4.2 needs lighthouse, not installed (`lighthouse --version`: command not found); install: `npm install -g lighthouse@<version>`
```

- `SKIPPED` needs evidence of absence: the command tried and its output (`lighthouse: command
  not found`, a `--version` that fails, no browser binary at its path). Without it the check
  is not skipped.
- The install command names a version: the one `npm view <tool> version` (or the tool's own
  registry) returns, written in place of `<version>`; never an unpinned or `@latest` install.
- A tool that is installed but errors, a check that ran and failed, and a browser that
  launched and failed are failures, as is a permission or sandbox refusal (nothing proves the
  tool is absent): they follow the retry budget and, once that is spent, Blocked tasks (`[!]`).
- Never install a tool for a check. The exception is a tool that the plan or `tech.md` names
  as a project dependency: install it per `tech.md`, then run the check, and skip it only if
  the tool is still missing. A browser check whose driver `tech.md` declares (Playwright) runs
  with the installed browser (`channel: 'chrome'` or `'msedge'`); never download a browser
  binary (`playwright install`). If the driver cannot be installed, the check is `SKIPPED`
  with the install error as evidence; a driver that installed and fails is a failure.
- `SKIPPED` and `install:` are structural tokens and stay in English; the check and the
  evidence are written in the project language. A skipped check is never reported as `PASS`:
  the test and verify reports list it under Not verified (`SKIPPED (tool missing: <tool>)`)
  with the install command, and it does not stop the task or `converged+verified`.

## Phase headings

Every phase is an H2 heading `## Phase N: <name>` (English artifacts) or `## Fase N: <nome>`
(pt-BR artifacts). Readers treat any heading matching either pattern as a phase, in file order.

| Phase | en | pt-BR |
| --- | --- | --- |
| Setup | `## Phase 1: Setup` | `## Fase 1: Setup` |
| Foundational | `## Phase 2: Foundational` | `## Fase 2: Fundação` |
| User story n | `## Phase 3: US1 - <title> (Priority: P1)` | `## Fase 3: US1 - <título> (Prioridade: P1)` |
| Polish | `## Phase N: Polish` | `## Fase N: Polimento` |
| Convergence (appended) | `## Phase N: Convergence` | `## Fase N: Convergência` |
| Enhancement (appended) | `## Phase N: Enhancement YYYY-MM-DD` | `## Fase N: Melhoria AAAA-MM-DD` |

Other appended phases (for example the Enhancement phase of `redevkit-enhance`) follow the
same `Phase N:` / `Fase N:` pattern. The order is always Setup, Foundational, US1..n
(priority order), Polish, then appended phases.

Inside a user story phase:

| Sub-section | en | pt-BR |
| --- | --- | --- |
| Tests first | `### Tests (write first, must fail)` | `### Testes (escrever primeiro, devem falhar)` |
| Implementation | `### Implementation` | `### Implementação` |

## TDD rule (D37)

TDD is the default. It is waived only when `.redevkit/memory/constitution.md` contains the
line `**TDD**: waived`, set by a recorded amendment (listed in
`.redevkit/memory/changelog.md`).

When TDD applies, in every user story phase:

1. The tests sub-section comes first and has at least one task that writes tests for the
   story's acceptance scenarios (and contracts, when present).
2. Each test task's VERIFY states that the test **fails** before the implementation, with
   the command that shows it.
3. Implementation tasks follow; the last one's VERIFY states that the story's tests
   **pass**.
4. The test files belong to one story only, so that the next stories' tests can be written while
   this one is implemented. They are still run, and seen failing, before that story's
   implementation starts.

When TDD is waived, the tests sub-section is optional, but every task still has a VERIFY.

## Parsing rules for readers

- A task is any line matching the grammar. Lines inside fenced code blocks and HTML
  comments are not tasks.
- Next free ID = highest existing `T` number + 1. Next phase number = highest existing phase
  number + 1.
- Progress per phase = `[X]` count / task count in that phase; report `[!]` tasks apart, as
  blocked, and the `MANUAL` and `SKIPPED` notes of done tasks as checks left.
- Never reorder, renumber or delete existing tasks; append instead. The one exception is a change
  the user discards before approving it (`{{SKILL:redevkit-specify}}` › Approval).
