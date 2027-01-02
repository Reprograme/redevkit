# Changelog

All notable changes to REDEVKIT are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). A patch release may still change what an
audit reports, its JSON keys and the kit text; those changes are listed under Changed.

## [3.0.0] - Unreleased

Google Antigravity becomes a third target, and macOS is a supported system again. It is a major release
because the decision to install no Antigravity file (D06) no longer holds and the list of systems changes.
Decisions and what is not proven yet are in `docs/aceite.md`, section 25 (Portuguese).

### Added

- **Antigravity target** (its own agent: App, IDE and the `agy` CLI): skills in `.agents/skills/`, personas as
  subagents in `.agents/agents/`, commands as `/redevkit-<name>`. With Codex installed too, each file of
  `.agents/skills/` holds the two forms. Only `agy` on Windows was probed (`docs/notas-runtime.md`).
- `init`, `target add antigravity` and `doctor` show the permission rules of Antigravity for the system they
  run on, to paste into your own settings. Nothing is written outside the project.
- `doctor`, for Antigravity: the version of `agy`, the frontmatter of the agents, `redevkit-*` skills also in
  `.agent/`, `_agents/` or `_agent/`, an `AGENTS.md` over 24,000 bytes, a `GEMINI.md`, and the size of the
  catalog in tokens.
- **macOS:** the CLI runs there, CI has a `macos-latest` job, and the kit gives the terminal commands for it
  (preview, `sed` of BSD, Android SDK path). No agent has run the kit on a Mac.
- E2E runner: `--runtime antigravity`.
- Kit authoring: the blocks `{{#antigravity}}`, `{{#agents}}` and `{{#both}}` (`docs/kit-authoring.md`).

### Changed

- `--target` takes `claude`, `codex`, `antigravity`, a comma-separated list, `both` (Claude Code and Codex,
  still the default) or `all`. `all` now means the three targets; before, it meant Claude Code and Codex. A
  repeated name is now an error, as an unknown one already was.
- `update` adds no target by itself: use `redevkit target add antigravity`. A 2.x CLI refuses a manifest
  that names `antigravity`.
- `AGENTS.md` block: one sentence cut ("Kit files are in English.") to fit the third target, and a line on
  how Antigravity invokes the commands.
- On Antigravity, `redevkit-deploy` and `redevkit-post-quantum` start by telling the agent to stop unless
  the user wrote the command: no setting there stops the model from activating a skill.
- The words `antigravity`, `gemini` and `run_command`, forbidden in the kit until now, are allowed in what
  Antigravity reads.

### Fixed

- Audits: an external tool inside the project is recognized when its path is spelled in another case or
  Unicode normalization (`external_tools.inside`), so it is not taken for one installed outside.
- Audits: accented names are compared in NFC.

## [2.5.0] - 2026-12-30

The user chooses how many subagents may work at the same time. Decisions, numbers and what was not tested are in
`docs/aceite.md`, section 24 (Portuguese).

### Added

- **Subagent limit of the session.** The first call of `redevkit-new`, `redevkit-plan`, `redevkit-create`,
  `redevkit-enhance`, `redevkit-test`, `redevkit-debug` or `redevkit-verify` in a session asks how many subagents
  may work at the same time: up to 3 (recommended), 1 at a time or up to 6. The next commands of the session keep
  the answer, also in an `--auto` chain. `--max-subagents <n>` answers without the question and changes the limit
  later. Without a user to answer (`claude -p`, `codex exec`) and without a number, it is 3, as before. A lower
  limit in the constitution wins. It sets the pace of the usage and is not a way to spend less: tasks, personas, tests and gates are the same with any number. It is an instruction to the agent, not a
  hard stop of the runtime.

### Changed

- `redevkit-orchestrate`: the budget of subagents at once is the limit of the session (3 when it has none), and it counts the
  tests written ahead and the subagents in the background.
- `redevkit-brainstorm` and `redevkit-post-quantum` do not ask, but obey a limit that the session already has.
- `redevkit-plan`: one brief for the planner when the limit is 1.
- `reports/pqc-audit.md` has a value for lanes that ran one after the other.
- The rules every session loads say that the fixed lines of the kit (`📖 Memory loaded…`) follow the user's language: one of the
  test sessions printed them in English to a user who writes in Portuguese.

### Fixed

- `redevkit init` takes the language in any case. It refused `pt-br`, typed at its question or in `--lang`, and
  installed nothing.

## [2.4.0] - 2026-12-29

**Security release: update to it.** 2.3.0 is affected, and older versions call `npm audit` in the same way.
It also has the fixes of an audit of 2.3.0 that ran every command, phase, persona, knowledge skill, audit
and gate with real agents (`docs/aceite.md`, section 22), and a pass that makes the pipeline faster and
cheaper with the same checks and gates (section 23). 2.3.1 was prepared and never published: it is all here.

In the 16 end-to-end scenarios (Claude Sonnet 5.6, one run each, same token prices) the total cost fell 6% and the time 14%.
13 scenarios got cheaper, by 3% to 29%. Three did not: the full web app cost 17% more, because the agent started more
subagents in that run; one that opens all the knowledge skills cost 36% more, and the smallest one a cent more. All 16 pass.

### Security

- `security_scan.py`, which runs without a permission prompt, starts the package manager in a temporary
  copy that holds only data (declared dependencies, lock file, registry). Before, on Windows, a
  `prefix` in the `.npmrc` of the scanned project made `npm audit` run a program of that project.
- It no longer sends what is yours to an address that the scanned project chooses: a line of the project's
  `.npmrc` or `.yarnrc.yml` with an environment variable (`registry=https://x/${TOKEN}`) or a proxy stays
  out of the copy, and the check is `SKIPPED` when the registry itself was such a line. A registry
  that the project names is asked without your credentials (empty home folder, no token variables), unless
  it is the public one or your own configuration names it: that one works as before.

### Added

- `--log FILE` in `checklist.py` and `verify_all.py`: the complete output of every audit, also of those that passed, in
  plain text. `redevkit-verify` reads the warnings there and no longer runs an audit again to see them.
- `test_runner.py` prints the Tree fingerprint of the code it tested (also `tree_fingerprint` in its JSON) when the
  project has the kit installed: one call less for each test run.
- `.redevkit/audits/interpreter.md`, a short file on how to find Python. Agents opened the README of the audits (96 KB)
  to learn it.
- 12 entries of allowed commands: `git check-ignore`, `pnpm run test`, `yarn run test`, `bun test`, `bun run test` and
  `python -m unittest`, for Bash and PowerShell.
- `REDEVKIT_JOBS` sets how many audits run at the same time.

### Changed

- `checklist.py` and `verify_all.py` run side by side the audits that only read files. The order of the output, the
  verdicts and the exit codes are the same.
- `redevkit-test`, `redevkit-create` and `redevkit-enhance` do small read-only work (up to 15 files) in the session
  and start no subagent for it. A test run starts from the scenario table of the last one, and a browser test has
  one red run instead of two.
- `redevkit-test` and `redevkit-verify` fit in the size that Claude Code keeps of a skill after it compacts the
  context; the cases that are rare moved to `references/`, read only when they happen.
- The shell rule of `AGENTS.md` asks for one plain command per call: a loop such as `for f in *.md; do cat "$f"; done`
  stopped at a permission prompt.
- `lint_runner.py` prints the warnings of a linter that passed.
- `seo_checker.py` reads HTML tags in capital letters, and `i18n_checker.py` and `schema_validator.py` read files in UTF-16
  or with a byte order mark.
- `ux_audit.py` no longer judges CSS and JavaScript that is commented out: its result can change both ways.
- `type_coverage.py` is SKIPPED (exit 3) when the project has a `tsconfig.json` and no compiler read
  any: it said `[OK] TYPE SAFETY: ACCEPTABLE`.
- `security_scan.py` asks the package manager of the lock file for known vulnerabilities (npm, pnpm,
  Yarn 1, Yarn 2 or later, Bun): the finding names it (`pnpm audit`), and so does the `SKIPPED` line,
  with the command to run.
- `security_scan.py` also asks for each folder with a lock file of its own, such as `frontend/` beside
  `backend/`: it looked at the root only, and said `SECURE`. A folder without a lock file is named in `SKIPPED`.
- The audits of accessibility, UX, SEO and GEO name the views that they do not read (ERB, EJS, Twig, Razor, the inline
  templates of Angular and others). A Rails app passed with only the error pages of `public/` read.
- `seo_checker.py` no longer judges the error pages of a server (`422.html`) nor a page marked `noindex` (a tag in a
  comment, or in a page where code may make it conditional, does not count).
- `bundle_analyzer.py` names the build of a front end below the root (`client/dist`), `api_validator.py` the routes in
  a language that it does not read, and `lint_runner.py` the packages that the `tsconfig.json` of the root leaves out.
- `security_scan.py` reports a `+` only when it joins a value to the SQL text itself: `query("... LIKE ?", ["%" + q + "%"])`,
  the safe form, was `critical`. A PHP variable that holds only `?` marks, and a selector, a pattern, an icon or the key of
  a translated text under a `password` key, are no findings either. A text that only goes to the log
  (`logger.info(f"delete from queue {id}")`) is `medium`, which does not fail the scan.
- `redevkit-verify` lists a constitution violation that existed before the feature as a known risk: it stopped the
  verification at G3, even when the approved spec left it out of scope.
- `redevkit-verify` also verifies code changed outside a feature (an urgent fix while the next feature is planned, a project
  with no feature: `specs/verification.md`). Before, only an override took that code to the deploy. Then
  `redevkit-create specs/NNN-name` goes back to the approved feature that was waiting.
- `redevkit-verify` runs an audit stopped by its time limit once more on its own, and then lists it as not verified: no rule
  said what a timeout meant for the verdict. The first verification of a project also covers the files of its bug fixes.
- `redevkit-verify` also judges the audit findings of code committed since the last approved run, whoever wrote it.
- The example line in the template of `tasks.md` no longer has the number of the first task: an agent marked the example
  as done and T001 stayed open.
- A blocked task that a new plan replaced gets a `REPLACED` note and closes; it left every verification in `gaps`.
- `redevkit-debug` says what to do with an audit finding that is no defect.
- `redevkit-plan` says who writes each file and that the coordinator makes the later edits, the analysis
  and the checklist itself: extra subagents read every file again.
- `security_scan.py` no longer reports `innerHTML`, `outerHTML` and `insertAdjacentHTML` when the value
  is a constant text or exactly one sanitizer call, as it already did for `dangerouslySetInnerHTML`.
- The post-quantum audit tells `FIX` (an addition that keeps today's clients, or code nothing uses yet)
  from `FIX_WITH_APPROVAL` (a removal or a replacement).
- On Claude Code, a persona with `Bash` also gets `PowerShell`.

### Fixed

- When `redevkit-debug` judged a failure expected behavior, the commands sent the user from one to the other. Now the
  user answers one question (change the spec, correct the flow, or the code is wrong) and each answer has its next
  command; until then no command sends that failure to the debug again.
- `redevkit-status` names the blocked tasks for a failure that the debug judged not implemented yet.
- `lighthouse_audit.py` reports a report that it cannot read as an error.
- `react_performance_checker.py` and `mobile_audit.py` took from 27 seconds to minutes on a file with one very long line.
- `--report` no longer leaves the file of an earlier run when the new one is stopped.
- `security_scan.py` said `SECURE` for an npm or pnpm workspace whose root declares no dependency. When a
  part of it did not run, such as `npm audit` without network, the status now says
  `SECURE in what was checked: see SKIPPED`; the exit code is the same.
- `test_runner.py --cmd "python -m pytest"`, the form that `tech.md` records, ran the Python of the system and not
  the one of the project's `.venv`, which the detection uses; a global `phpunit` or `jest` also won over the
  one of the project. The project's own tool now comes first.
- A folder of a repository (`backend/`) uses the `.venv` of the repository root for its tests and linters.
- `test_runner.py --cmd "php vendor/bin/phpunit {paths}"` with several files and PHPUnit before 10.4 ran only the
  first one and said `PASS`; it now runs the whole suite, as the detection did. The `Running:` line quotes an
  argument with a space, so the command recorded from it works.
- `lint_runner.py` ran a lint script such as `eslint . --fix` (the default of NestJS and create-vue) as it was: the audit
  rewrote the code after the tests, and `redevkit-verify` approved code that no test had run. It now runs those
  commands without `--fix`, and the verify compares the code of its report with the one that the tests ran on.
  No other step of the script is left out: it runs as it is, or the check is `SKIPPED` with the reason. For
  `turbo run lint` and `nx run-many -t lint` the audit asks the tool which tasks it would start. When those commands
  pass and leave nothing to fix, the script itself runs too and has the last word.
  A lint script that changes files in another way (`sort-package-json`, a tool with its own configuration) fails
  and names them (JSON `changed_files`).
- `test_runner.py` ran the Vitest or Jest of the root in an Nx workspace without a `test` script, as `create-nx-workspace`
  writes it, and failed tests that pass; it runs `nx run-many -t test` when a project has that task.
- On Windows, a linter or test command with an argument such as `"!dist/**"` was refused, because `cmd.exe` expands
  it; the tool of `node_modules/.bin` now starts without `cmd.exe`.
- `test_runner.py --cmd "npx playwright test {paths}"` left out, in silence, a file in a folder such as `[id]` or
  `(group)` (a Next.js route), and `npm test -- {paths}` with `node --test` or Jest did too.
- `lint_runner.py` names the linters that a subfolder configures and that the root does not reach (`ruff (backend/)`,
  JSON `linters_not_run`); it said `PASS` and nothing else.
- `redevkit-preview` starts a Python application with the project's `.venv`, and a Laravel, Django, Rails or
  Phoenix one with its own server: it took `npm run dev`, which serves only the assets. New rows for Laravel,
  plain PHP, Spring Boot and ASP.NET Core. On Windows, a variable of the command (`PORT=4000 npm start`) is set
  before it: `cmd.exe` refused that form.
- A debug interrupted after the fix and before `fix.md` no longer bends a regression test that passes.
- `playwright_runner.py` never ended when the page froze after its load; now it stops the browser and exits 1. When
  the URL led to another page (`/dashboard` to `/login`) it approved that page in silence; now it says so, as
  `lighthouse_audit.py` does. Both also see it in a hash router (`#/dashboard` to `#/login`) and on another port, and
  no longer take the same page in another language (`/en/about` on `/about` or `/fr/about`) for another page.
- `redevkit-new` no longer writes in the constitution what it assumed without an answer ("desktop and
  mobile"): the plan of a keyboard-only game then stopped at G3 over a rule nobody had asked for.
- G5 is answered only by the user, to its question: `redevkit-debug` took the request "fix the failures" for the
  answer "continue" and cleared the marker.
- A persona whose brief names no skill reference reads the ones that `plan.md` › Domain Routing gives its part;
  when the plan gives none either, the ones that the map of its skills lists for the task. The plan no longer
  takes the path of a `SKILL.md` for a reference. Before, the interface was built without them.
- `redevkit-debug` sends each step to its phase skill and no longer outlines it: the agent wrote the bug files
  from the outline, without the Verdict, the Outcome and the Result that the other commands read.
- A task blocked by a port in use or a service that did not answer is tried again before the next group that
  needs it; before, it stayed blocked until the end of the run.
- `test_runner.py` said `[PASS] All tests passed` and nothing else when `npm test` runs Vitest or Jest and the
  Playwright or Cypress tests have a script of their own, also when `--paths` named their files. It now names
  the suite, or the number of files, that did not run (`suites_not_run`, `paths_not_run`).
- A test that shows a defect stays red: an agent marked it `todo` because the defect was already known, the
  whole suite was green and the verify said `converged+verified`.
- In an `--auto` chain, a `failed` verify is written to `verification.md` and to the memory before the debug
  starts: an agent went from the red suite straight to the debug.
- `redevkit-deploy` says that a target folder inside the project changes the Tree fingerprint, so the next
  deploy is `BLOCKED`, and how to avoid it; `.redevkit/audit-ignore` is written only with the user's approval.
- The memory protocol in `AGENTS.md` gives the types of a topic file and the path of an index target outside
  `.redevkit/memory/`: `redevkit doctor` failed on `type: topic` and on `deploys/<file>.md`.
- Each bug template names the phase skill that fills it in, and a request that contradicts itself is quoted in the Assumptions of the spec.
- An audit of one package of a JavaScript workspace uses the lock file that its package manager reads: that of
  the workspace, not one left in the package from before it joined. `packages` with braces, comments or on one
  line, and `!folder/**`, are read as npm, pnpm, Yarn and Bun read them, in `test_runner.py` too.
- `frontend-design`, `nextjs-react-expert` and `tailwind-patterns` did not exist for Claude Code until a
  UI file was read, so `frontend-specialist` started without its design skill.
- `mobile_audit.py` reported a square touch target twice (React Native and Flutter).
- `geo_checker.py` judged the listing and form views of Laravel and Django (`index.blade.php`,
  `post_list.html`) as articles.
- `redevkit update` says when `CLAUDE.md` does not import `AGENTS.md`, when it creates a deleted
  `AGENTS.md` or `CLAUDE.md` again, and when `.claude/settings.json` or `.codex/config.toml` is missing. It no longer
  says that everything matches when a configuration file could not be read.
- The migration of `CLAUDE.md` keeps an `@AGENTS.md` line inside a code fence.
- `redevkit uninstall` never leaves a `CLAUDE.md` that imports a deleted `AGENTS.md`.
- `redevkit-analyze` gives a severity to every finding of its Task contract and Design passes.
- One rule each for an empty idea (`redevkit-assess-intake`), the owner of browser tests (`test-engineer`
  for one story, `qa-automation-engineer` across stories), the rotation of `active.md`
  (`redevkit doctor`) and the exit 3 of `pqc_audit.py`.
- `redevkit update` and `redevkit doctor` see the `@AGENTS.md` after a line that starts with a code span
  of three backticks.
- `ux_audit.py` no longer warns about what the skills ask for: an icon inside a large control, a checkbox in
  its label, a hit area grown by a pseudo-element, black text under `prefers-contrast` or in print, and layout
  properties that nothing animates. `transition: all` is a finding by itself: it animates layout too. `accessibility_checker.py` accepts a video with sound that has `controls`.
- `redevkit-plan` reads the `MVP:` line that `redevkit-new --auto` leaves in `active.md`; the Setup tasks of a
  new application have one owner; the planner writes a Project Type the verify command knows.
- `lint-and-validate`: an audit finding that the change did not introduce no longer blocks "done" by one
  rule and passes by another.
- Reference examples: `global.css` path of React Native, NativeWind 5 version pair, Turborepo codemod,
  custom elements in Next.js, carousel with a restored position or aligned at the start, early return, theme, serif and shadow directives, retry count.
- The rules every session loads say no `echo $?` and no full path of `python` around a command: Claude Code
  then asked for approval of an audit that the kit allows (16% of the audit calls of the test runs).
- `test_runner.py` names the scripts it found (`test:unit`, `test:e2e`) and the command to run them when
  `package.json` has no `test` script; it only said that no test framework was detected.
- The npm package never holds Python bytecode.

## [2.3.0] - 2026-12-27

Commands read and write less project memory (`docs/aceite.md`, section 21). Over 18 equal steps of two
end-to-end scenarios, one run per side, the agent read 22% less memory and 47% less of the memory manual, and made 21%
fewer memory edits. **The total cost did not change**: US$ 37.61 against 37.54.

### Changed

- `redevkit-memanager`: `SKILL.md` now holds only what a normal recall and save need. Bootstrap
  and the pending interview, sync, search, prune, rotation, import and report, and the file and
  frontmatter contract moved to its `references/`.
- Recall reads only the memory files the calling command lists, each once and whole, and the save
  reuses that reading. Without a command, `MEMORY.md`, `constitution.md` and `active.md` are
  read. The session start of the `AGENTS.md` block says the same. `redevkit-test`, `redevkit-verify`
  and `redevkit-brainstorm` now list the constitution, which their G3 gate needs.
- On Claude Code, only the first 5 lines of `MEMORY.md` are read before it is changed.
- Saves are shorter: one edit per block of lines, one place per fact, one line per event, and
  Next steps and Known issues hold the current state only.
- `active.md` is rotated only when it passes 15 events, or 8,000 characters with more than 12 events: the 8 newest events
  stay and the older ones are summarized in `changelog.md` › Consolidated history. Open bugs,
  unconfirmed assumptions and every Last results line are never removed by a cleanup.
- `redevkit doctor` warns when `active.md` has more than 8,000 characters. It is a warning, not an error.
- In new projects, Invariants is the first section of `system.md`.

## [2.2.1] - 2026-12-27

Two audits no longer slow down on unusual files (`docs/aceite.md`, section 20). The instructions of the kit are
those of 2.2.0, so the end-to-end scenarios did not run again.

### Fixed

- `mobile_audit.py` and `react_performance_checker.py` read a file with many unfinished statements in linear
  time. A file of 60,000 characters that repeats `import a b c` took 11 seconds, and over 30 on a slow machine; now it takes
  less than one. The findings are the same on 8,989 real source files.
- In code without semicolons, both audits no longer take an `import` or a `const` together with the statement
  after it.

## [2.2.0] - 2026-12-27

Subagents read less before their first edit, the audits use Semgrep, Gitleaks and axe-core when you have
them, and the end-to-end runs now measure the kit without your personal settings (`docs/aceite.md`,
section 19).

**What changed in cost.** `redevkit-create` ran three times with 2.1.1 and three times with the new text on
the same planned project (17 tasks, all done in every run). The new text cost US$ 9.88 on average against
11.37 (-13%) and wrote 19% less cache, and the two ranges do not overlap. **It is not faster**: 27 minutes on average
against 25, within the variation of the runs, because fewer subagents work at the same time.

One run each of a new game and of a new web app passed on Claude Code (round r33): US$ 20.88 in 49 minutes and
US$ 47.17 in 97 minutes. The web app took longer than in 2.1.0 (81 minutes). On Codex, the change to an
existing project passed too, the first end-to-end run there since before 1.4.0.

**The rules of the kit are the ones that count.** Semgrep, Gitleaks and axe-core are the reserve: what only
they see is a warning, and no audit fails because one of them is installed.
`REDEVKIT_EXTERNAL_TOOLS=off` turns the three off.

### Added

- `security_scan.py` runs Semgrep and Gitleaks (8.19.1 or newer) when they are installed outside the
  project, and `playwright_runner.py` runs axe-core when a `package.json` of the project declares it. They
  add warnings (`warnings` in the JSON, `TOOL WARNINGS` in the text) and never replace the built-in rules, which always
  run and alone decide the verdict. The report says which tool ran, was
  partial or was skipped, and why. The kit installs none of them.
- Semgrep downloads its rules from `semgrep.dev` on each run. `REDEVKIT_SEMGREP_CONFIG` names a local
  rule file instead.
- End-to-end harness: a bench that repeats only `redevkit-create` on a frozen project and compares two
  kits (`e2e/bench.mjs`), and scenarios S (the permissions of the kit, alone), N (the project that the
  bench freezes) and Z (the fifth debug of a spec reached from zero, gate G5).

### Changed

- **One brief carries the project rules.** The coordinator copies into the brief, word for word, the rules of the
  constitution and of `system.md` that the tasks could break. A persona whose brief has them no longer opens those
  files. Independent reviews still read the files themselves.
- **All the tests of a user story go to `@test-engineer`**, browser tests included. `@qa-automation-engineer`
  gets the test infrastructure, the flows that cross stories and the quickstart.
- The tests of up to two next stories may be written ahead in one brief. Each story still has its own red
  run, just before its implementation.
- A later brief names only the references that its own tasks need, and says which ones it left out.
- The security check of the validation has 540 seconds instead of 300, because of the two tools.
- The end-to-end runs mark the test folder as trusted, so the permissions of the kit apply, and leave out
  personal MCP servers, settings and skills. A run now starts with about 28,000 tokens of context, against 52,000 to
  60,000 before: **the costs of older rounds do not compare with these**.

## [2.1.1] - 2026-12-26

Corrections from a second audit of 2.1.0: 81 findings, each one checked again before it was fixed
(`docs/aceite.md`, section 18). Most of them are audits that approved a common mistake, or that failed a
correct project. **A project that passed the audits of 2.1.0 may now fail**, and the other way around.

The full web app and the full new game did not run again end to end on Claude Code with this version.

### Security

- `security_scan.py` reports more common forms of injection: lower-case SQL with a function, an alias or
  `distinct`; a filter added to a query in PHP and Python (`$sql .= " AND id = $_GET[id]"`); SQL
  interpolated in the `where`, `having`, `order` and `find_by_sql` of Rails; shell commands with a
  variable in `promisify(exec)`, `spawn("sh", ["-c", ...])`, `%x()` and `IO.popen` in Ruby and
  `Runtime.exec` in Java; `sh -c` with a variable in Python's `subprocess`; `yaml.unsafe_load`, and `system`,
  `load` and `loads` imported by name. `sanitize_sql_like` no longer counts as an escape: it leaves the quote.
  The README lists what this scan does not see.
- `mobile_audit.py` sees the login token that a Flutter service file writes to SharedPreferences, and reads
  Expo screens that import only `expo-*` packages.
- The user, password and token of a dependency URL are redacted in the report of `dependency_analyzer.py`.
- `dependency_analyzer.py` no longer takes `git+https://…@main` for a pinned version (`medium`). The new format
  of GitHub's app tokens (`ghs_…`) is a secret, and the `service_role` key of Supabase is `critical`.
- The Electron template replaces the preload of the scaffold, which exposes every IPC channel to the page.

### Added

- `test_runner.py` names the suites that its command does not run in the subfolders of the project
  (`pytest (backend/)`), and the tests that only pytest sees when it is not installed. The verdict does
  not change. A test of Playwright that passed only in a retry is counted as `FLAKY`.
- `redevkit init --allow-home`. Without it, `init` refuses your home directory, whose `.claude` and
  `.codex` are the configuration of the agents for every project. It shows the directory first.
- `redevkit doctor` fails when lines of the kit's block in `AGENTS.md` are missing (exit code 1), and warns
  about an `AGENTS.override.md`, which makes Codex skip `AGENTS.md`.
- The documents say why `claude -p` may stop with subagents unfinished, and which variable avoids it.
- End-to-end harness: scenario V, the preview alone. The harness opens the URL itself; before, an agent
  that only named the address passed.

### Changed

- **The permissions of Claude Code exist for its PowerShell tool too**, the first one it uses on Windows,
  where a `Bash(...)` rule does not apply. They stay out when your project denies a `Bash` command without
  its PowerShell form, because on Windows they would turn that tool back on.
- **`geo_checker.py` asks for `<h2>` headings only in articles.** It reads the pages of `public/` (a static
  site there may now fail), and leaves out base templates and partials.
- `seo_checker.py` treats the branches of `v-if` and `{#if}` as alternatives, accepts the `+html.tsx`
  of Expo, and says what it did not check in the App Router of Next.js.
- `ux_audit.py` does not take the chart colors of shadcn/ui for a purple theme. `mobile_audit.py` measures a
  touch target whose `onTap` is written in place. `i18n_checker.py` compares the texts inside lists, so a language with fewer items fails.
- `bundle_analyzer.py` does not count what only the server runs. `lighthouse_audit.py` says when the URL
  led to another page. `schema_validator.py` skips a Prisma schema without models.
- `rollback` names the files whose later changes it also takes back. When the manifest cannot be read, the
  CLI first suggests taking it from git, and `rollback` refuses a backup from before the installation.
- Every document installs with `redevkit@latest`: without it, `npx` may run an old copy of the machine.
- Playwright timing tests run by path with `--no-deps`, so a failure elsewhere no longer stops them.
- Skills: `code-review-graph` is registered for one project at a time, without absolute paths in shared
  files; Phosphor icons in a Server Component come from `/ssr`; certificates are pinned only when the threat model
  asks for it; new Python projects get `httpx2`, and no longer ARQ; Vercel and Netlify roll back
  without a new build.

### Fixed

- `exec()` of PHP with `escapeshellarg`, a list `IN (?, ?)` with parameters and the public `anon` key of
  Supabase are no longer critical findings.
- Published numbers: the shell refused all 137 commands with `$?`, not 83. The summary of the end-to-end runs now
  shows the two repeats of the web app that failed on 2.0.0.

## [2.1.0] - 2026-12-26

Less context written twice, fewer commands refused and less rework, with the same commands, phases,
personas, skills and gates. The changes come from the transcripts of four end-to-end runs of 2.0.0,
where writing the cache was 50% to 57% of the cost.

**The total cost and time did not fall.** One run each of a new game and of a new web app passed on
Claude Code (round r30). The game cost US$ 35.16 in 70 minutes, against 26.88 and 33.32 in 63 and 70
for 2.0.0. The web app cost US$ 50.75 in 81 minutes, against 47.55 in 81. What fell is what each change
aimed at: no cache was written again after expiring, and about half as many commands were refused. One
more change, briefs that cite a section instead of copying it, was in those runs, made subagents read
more, and was taken out afterwards. The kit without it has not run end to end (`docs/aceite.md`,
section 17).

### Added

- The feature with web pages has one task in Polish that runs the SEO, accessibility, UX and GEO audits,
  one at a time. What they find is fixed before the verify, or gets a note with the reason.
- `plan.md` has a **Search visibility** field for web pages. `noindex` needs the spec or your explicit
  answer, never an audit, and it is not a protection for private data.
- `e2e/timing.mjs` counts the tokens written again after a cache expired, the refused commands by shape
  and the cost by type of token.

### Changed

- **A finished subagent is continued only while its cache is warm** (Claude Code): less than 4 minutes
  after its report. Later than that, a new one gets a complete brief. In the four runs, the 9
  continuations made after more than 5 minutes wrote about 888 thousand tokens again.
- The brief of an independent review leaves out the coordinator's conclusion and what already passed: the
  reviewer runs the commands.
- **One plain command per shell call**, with no `echo $?` after it: Claude Code refused all 137
  commands that printed the exit code, which the tool already reports (this entry first said 83; the
  transcripts were counted again for 2.1.1).
- **The verify gives no new task to an advisory finding that the page audits task already noted**, while
  the reason holds. A finding that makes its audit fail still counts, noted or not.
- **The name of a test carries the ID of its scenario** (`US1.2`), and the test command starts its
  coverage table from a search for them. Someone still reads whether each assertion proves the scenario.
- A test that fails above a time limit has a file of its own and runs without other tests beside it.

## [2.0.0] - 2026-12-25

The pipeline spends less time waiting and repeating, with the same commands, phases, personas, skills
and gates. The changes come from the transcripts of round r25: where the minutes of a new game and of
a new web app went. macOS and Node.js below 26 are no longer supported.

On Claude Code, two runs of each against one run of 1.5.4: a new web app took 11% and 20% less time, and
a new game 4% and 14% less. Small changes take the same time, and the cost did not fall. The 12
end-to-end scenarios passed in round r27. The two repeats of the web app failed: one because the script
of the scenario did not plan again, one with two tasks waiting for the user's answer, and it reached the
deploy once they were answered (`docs/aceite.md`, section 16).

### Removed

- **macOS.** The kit supports Linux and Windows. `package.json` declares it (`os`), the CLI stops with
  a message on another system, and the instructions for a macOS terminal left the kit. What is a fact
  about a target stays: an iOS build still needs macOS, and is `SKIPPED` here.
- **Node.js 20, 22 and 24.** The CLI asks for Node.js 26 or later and stops with a message on an older
  one. The CI tests Node.js 26 on Linux and Windows.
  Without `@latest`, npm on an older Node.js may pick an older version of the kit in silence: use
  `redevkit@latest`. To remove the kit from a project on macOS, run `npx redevkit@1.5.4 uninstall`.

### Added

- The E2E runner records when each event of the agent arrives (`NN-step.timing.jsonl`, with no prompt,
  command, path or output), and `e2e/timing.mjs` shows where the time of a round went.
- Scenario R of the E2E loads each of the 39 knowledge skills by name and applies it to a small case, with
  a rule that the runner finds in the installed file. Before, it only read their headers.
- Scenario G of the E2E plans again when the clarification withdraws the approval of the plan. Its fixed
  script went on to a create that rightly refused to run (round r28).
  Its check of the status command compares with the verdict the verify recorded.

### Changed

- **One brief per group of tasks.** Consecutive tasks of the same persona go in one delegation, up to
  six. Each keeps its ID, VERIFY, evidence and mark. A subagent that already worked on the feature is
  continued, when the runtime supports it and the work runs alone; parallel work always uses new
  subagents, because Claude Code runs continued ones one at a time.
- **The next story's tests are written while the current story is implemented.** One story is still
  implemented at a time, and the tests written ahead are run, and seen failing, on the integrated tree
  before their implementation starts. For this, each story has its own test files.
- **A run that must fail ends fast.** It gets short time limits on the command line; before, each
  missing screen waited for the whole timeout of the browser test. A timeout that does not name the
  missing behavior is not a valid red. A run that must pass keeps the limits of the project.
- **One run answers for every check it covers** while no file changes after it: the VERIFY, the green of
  the story, the light verification. A failure is never carried over.
- **The plan decides first and writes in parallel**: two briefs for the planner, and `DESIGN.md` and the
  draft of `tasks.md` meanwhile, all from one block of decisions, with one integrator.
- The Polish tasks no longer ask for the whole suite, which `redevkit-verify` runs on the final code,
  nor for the quickstart steps that automated tests already cover, nor for its test commands again.
- The commands point to the section of the audits README they need, not to the whole file.
- Development of the kit: the Python tests run in parallel.

## [1.5.4] - 2026-12-25

A sweep of the 1.5.3 code listed 94 open items: 8 serious, 44 real errors in less common cases and 42
minor ones. Each was checked again before it was touched; none proved false. The code, the kit text and
the tests are fixed here. Each fix has a test that fails on 1.5.3, except those of plain text. No command, phase,
persona, skill or gate was added. The 12 end-to-end scenarios passed with real agents on Claude Code
(round r25, `e2e/RESULTS.md`).

Before you update, know that a project that passed 1.5.3 may fail now:

- **Accessibility and UX read Vue, Svelte and Astro components, and `.js` files with JSX.** Such a
  project passed without any of them being opened.
- **A shell command built from a variable in PHP, Ruby, Go or Java, and SQL that Python joins over
  several lines, are `critical`.**
- **A private key that git tracks fails `security_scan.py`**, a test key included: name it in
  `.redevkit/audit-ignore`, with the reason in a comment.
- **Secrets are read in Kotlin, Swift, Dart, C# and Rust.** A project with only these languages is no
  longer `SKIPPED`.

### Added

- A marker for a dangerous pattern that a person reviewed:
  `redevkit: allow-pattern (reason)` in a comment on the line. The finding stays in the report as `low`,
  with the reason, and no longer fails the scan. It never covers a secret or a configuration finding.
- `.redevkit/audits/ruff.toml`, installed with the kit: `ruff check .` in your project leaves the
  scripts of the kit out.

### Changed

- `security_scan.py` reports more: names of secrets with a number or an environment behind them
  (`DB_PASSWORD_2`, `API_KEY_PROD`), the Django `SECRET_KEY` values that passed by chance, the default
  of a Terraform `variable`, and an open origin with credentials in the `cors()` of the application.
- `security_scan.py` reports less: JSON-LD written with `JSON.stringify` that escapes `<` (`medium` when
  it does not), a constant script in `dangerouslySetInnerHTML`, `exec("fixed command")` in Node and PHP, and `DEBUG=true` in an example or
  development file or in `Cargo.toml`. A database URL with a password of only letters in an example file
  (`user:password@localhost`) is `medium`.
- `pqc_audit.py` sees more forms of RSA 1024, DES and TLS 1.0 (`new NodeRSA({b: 1024})`, pyOpenSSL, the
  Rust `rsa` crate) and reads `main.cf`, `web.config` and `libs.versions.toml`. A variable called
  `groups` and a deny list (`setExcludeProtocols`, `excludeProtocols`) are no longer findings.
- `ux_audit.py` reads the HSL channels of a shadcn/ui variable and the colors of `tailwind.config.*`, takes
  a purple that `DESIGN.md` declares in `oklch()`, `oklab()`, `rgb()` or `hsl()`, follows a scroll handler
  that has a name, and accepts the font fallback that the skill tells you to create and the
  registration of a GSAP plugin.
- `accessibility_checker.py` reports an icon-only button whose icon comes from a library and, in a
  complete static page, a field with only a `name`. It accepts a skip link inside the header component,
  a modal backdrop with `aria-hidden="true"` and the options of a combobox.
- `seo_checker.py` fails a Next.js site without any title, and accepts a root layout whose pages each
  export their `metadata`. It accepts a tracking pixel (1x1, or `display: none` in its own style) and an Open Graph image, and
  counts the H1 of each component of a file by itself.
- `geo_checker.py` follows imports through an `index` file and up to three levels. It leaves out pages
  marked `noindex`, pages that only redirect and error pages, and no longer asks the landing page for
  what an article needs.
- `mobile_audit.py` reports a token written to SharedPreferences in Flutter and a subscription in
  `useFocusEffect` or `useLayoutEffect`. It accepts a `ScrollView` over a short list written in the file, and
  measures a touch target with a shadow correctly.
- `i18n_checker.py` warns about an empty translation, names the formats it does not validate and says
  when it stopped at the first 100 strings. An HTML comment in a Vue file is no longer a text.
- The interface audits do not judge test files.
- `redevkit doctor` recognizes secrets with a Portuguese name (`senha`, `senha do banco`, `chave da API`) and the keys of
  Stripe, Google, GitLab, npm and temporary AWS credentials without a name. A URL whose password is a
  variable or a placeholder is no longer an error, nor is a name that starts with `sk-`. The 32 KiB
  limit of Codex is checked only when Codex is a target.

### Fixed

- `lint_runner.py` ran `ruff` over the scripts of the kit and failed correct Python projects.
- `test_runner.py` and `lint_runner.py`: a project created by `pnpm init` (pnpm 11 or later) failed with
  nothing run, because npm refuses its `devEngines`. They run it with pnpm now.
- `test_runner.py`: `--paths` with a folder such as `[id]` ran another file, or none, under
  `node --test`; `"test": "tsdown"` passed without a test; a green unittest or Django suite with a class
  skipped in `setUpClass`, and a Gradle build with the documented logging, were `SKIPPED`; `go test -v`
  lost count of tests; Bun, AVA and Jasmine without a test file failed; a Rails project with minitest ran
  `rspec` because of a comment in its Gemfile.
- `lint_runner.py`: a `lint` script that only prints a message counted as a pass.
- Audits on part of a repository: the `.gitignore` files above the project are applied, and a workspace
  package may use the lock file of the root.
- `code_state.py` no longer runs the program of `core.fsmonitor`, and says why git refused a repository
  instead of "not a git repository".
- `security_scan.py` printed a password in the quoted snippet when a variable came before it in an
  `INSERT`; `pqc_audit.py` printed the value of `--key`.
- CLI: a `CLAUDE.md` that git keeps as a symbolic link was overwritten on Windows and reached the rest of
  the team as a broken link. An `init` or another operation repeated after an interruption lost the
  notes of `CLAUDE.md` or the ownership of the configuration entries. A command that waited for the lock
  ended in `ENOENT` when the other one removed `.redevkit/`. `uninstall` with an invalid `settings.json`
  says which permissions stay. `@AGENTS.md` counts in the middle of a line, but not inside a comment.
- `app-builder` templates: `npm publish` of a CLI and the installer of an Electron app carried the specs,
  the memory and the kit; both now list what goes in. The Electron scaffold no longer waits for an answer
  that nobody can give, the Chrome extension builds with the TypeScript of today, a new Next.js app
  generates its types before `tsc`, and the monorepo commands use `pnpm` and package names that exist.
- `code-review-graph`: the installation guide wrote git hooks, settings and `CLAUDE.md` without saying so.
  It now installs the MCP server only.
- Pipeline text: a deploy with an active feature not built yet takes the most recent verify; `status`,
  `plan` and `specify` agree on what to do with a feature that is not verified or was approved before. The
  bug-test report has a field for the exit code.
- Frontend and React examples: `RevealStagger` respects reduced motion and hydrates; `HorizontalPan` does not
  skip slides after Tab; the "Correct" examples of Rules 2.3 and 6.9 compile and pass the audits; passkey
  autofill says when the network fails; the `DESIGN.md` template no longer suggests the black shadow that
  `frontend-design` tells you to replace.
- End-to-end runner: a run never overwrites another one, a failed commit of the fixture stops the
  scenario, and the checks see code written before its tests, tests that were skipped, commented out
  or changed to expect a 404, more ways to delete `src/`, and a skill that was only searched for. Three
  errors of the runner itself, which judged correct runs of round r25 as inconclusive or failed, are gone.

## [1.5.3] - 2026-12-24

A full audit of 1.5.2 and two verifications of its findings, one of them independent, left about 310
confirmed defects in the CLI, the audits, the kit text, the tests and the documentation. Five
independent reviews then tried to break the fixes, on real projects and against 1.5.2. A new
independent audit of the resulting, still unreleased tree listed 506 more findings, 11 of them with
a silently wrong result in a gate or a security check, or the loss of a file; most of the serious
ones were already in 1.5.2. Each was verified again before it was touched and none proved false.
They were all fixed, with another solution where the suggested fix was unsafe or incomplete. A last
verification of the five reports against the fixed tree found 19 fixes incomplete, 5 regressions and
54 new problems; those are fixed too, except the few that `docs/aceite.md` lists as open. One known
gap stays open: `security_scan.py` does not read private-key files (`.pem`, `.key`, `id_*`);
`pqc_audit.py` owns that check and runs only in `redevkit-post-quantum`. No command, phase, persona,
skill or gate was added, and the Claude catalog does not grow. No end-to-end run has exercised the
changed instructions yet.

Before you update:

- **The Claude Code allowlist is narrower.** `test_runner.py`, `checklist.py`, `verify_all.py`,
  `pqc_audit.py`, `lint_runner.py`, `type_coverage.py`, `lighthouse_audit.py` and
  `playwright_runner.py` now ask for permission. Under `claude -p` nobody can answer, so allow the
  ones you need explicitly (`--allowedTools`).
- **Several audits judge differently**: a project that passed 1.5.2 may fail now, and the other way
  round.

### Changed

- Claude Code allowlist: one wildcard covered every audit, and with it
  `test_runner.py --cmd "<any program>"`, files written anywhere with `--log` or `--report`, and
  scripts outside the folder through `../`. Now each of the 13 scripts that only read the project
  has its own entry, and the ones named above ask, as does `validation_runner.py`. `npm test`,
  `pytest` and the other test commands still run without asking. `git diff`, `git log` and
  `git show` left the list (with `--output` they write a file, and Claude Code runs their read-only
  forms without asking), and so did the unused `git hash-object`. Its `npx` entries use
  `--no-install`, as do the `npx` calls of the kit text that run a tool of the project (scaffolders
  and one-off downloads name a version instead). `update` takes out of `.claude/settings.json` the
  entries that left the kit, only the ones the CLI had written, and adds none for an interpreter
  whose entry you had removed.
- Audits, the files they read: a file that git tracks is read even when a `.gitignore` rule matches
  it, so a `.env` committed before it was ignored is reported; the other files of an ignored folder
  stay out. Below the project root, `build/`, `dist/`, `out/`, `coverage/` and `vendor/` are
  excluded only next to a package manifest, in a folder of served assets or with the index file of
  their tool: source such as `src/commands/build/` is now audited and counts in the Tree
  fingerprint. A wildcard `!` rule (`!*/`) no longer brings back the default exclusions; `!dist/`
  does.
- `security_scan.py` reads more files: `.vue`, `.svelte`, `.mts`, `.cts` and, for secrets, `.astro`,
  `.properties`, `.cfg`, `.cnf`, environment files of any name (`prod.env`), Dockerfiles, shell
  scripts, `.tf`, `.tfvars`, Gradle, Groovy and `.kts` scripts, `Jenkinsfile`, `.npmrc`, and UTF-16
  files with a byte order mark. A file that cannot be opened is listed as
  `SKIPPED (<file>: could not be read)`; it counted as scanned.
- `security_scan.py` reports more secrets: in JSON, in dictionaries with quoted keys and in unquoted
  `.env`, YAML and INI values (YAML anchors, blocks and flow maps included); in `name`/`value` pairs
  (Kubernetes, Helm, ECS); in the fallback of an environment variable (`process.env.X || "..."`,
  `os.getenv("X", "...")`); in connection strings (ADO.NET, ODBC, JDBC, `amqp://`, `smtp://`,
  `https://name:password@`), whatever their first field; in template, raw, byte and triple-quoted
  strings; and the tokens of Stripe, GitHub, GitLab, Slack, npm, OpenAI, Anthropic, SendGrid,
  Supabase and Google, the Laravel `APP_KEY` and temporary AWS key IDs.
- `security_scan.py` reports more dangerous code: SQL built by interpolation in PHP, Ruby, Go and
  Java, and SQL joined over several lines or with `+=`; `os.system`, `os.popen`, `getoutput` and the
  `exec` functions of `child_process`, under any imported name, with a variable; `shell=True` in any
  function of `subprocess`, not only `run`, and `shell: true` in `spawn`; `v-html` and `{@html}`
  (`high`), `outerHTML`, `insertAdjacentHTML`, `setHTMLUnsafe` and `parseHTMLUnsafe` (`medium`); TLS
  verification turned off in Node, Go and Python; and a `composer.json` or `Pipfile` without its
  lock file. `moderate` and `low` vulnerabilities of `npm audit` are now `medium` and `low`
  findings. SQL built with `sprintf`, `util.format` or `format()` (each mark is judged with its own
  argument), or with `implode()` or `join()` of request data, is reported, and so are
  `document.writeln`, `createContextualFragment` and `innerHTML` set with `||=`, `&&=` or `??=`;
  `execSync` with a constant command is not.
- `security_scan.py` grades and shows some findings differently. A plain word as the credential of a
  configuration file (`DB_PASSWORD=supersecret`, `POSTGRES_PASSWORD: postgres`) is `medium`: listed,
  and not a failure with the default `--fail-on high`. **This lowers one case**: the same word in
  quotes in YAML, TOML or `.env` was `high`. In code it stays `high`, except as the fallback of an
  environment variable or inside an ADO.NET, ODBC, JDBC, AMQP, SMTP or HTTPS connection string,
  where it is `medium`. A literal password in a database URL (`postgres://`, `mysql://`,
  `mariadb://`, `mongodb://`, `redis://`, `sqlserver://`) is always `critical`, also when it is a
  word. In code and in JSON, a password of 4 or 5 characters is `medium` (it was not reported), and
  so are a value that is the name of a key or a screen (`ACCESS_TOKEN = "myapp_access_token"`), a
  sentence with a SQL verb, and a Google key meant for the browser. `yaml.load` is reported only in
  Python and without a safe loader. SSH public keys and database URLs without a literal password are
  no longer secrets. The `snippet` of a dangerous pattern masks string literals and leaves comments
  out, and the `preview` of a secret found by its name shows only the name.
- The security-header check of `security_scan.py` accepts the usual places: helmet and similar
  packages, `_headers`, `netlify.toml`, `staticwebapp.config.json`, `firebase.json`, nginx, Apache,
  Caddy and IIS files, Django, Rails, Spring Security and ASP.NET, headers set in application code,
  and a CSP `<meta>`. It read only `next.config.*`, `nginx.conf`, `vercel.json` and the Next.js
  middleware. It also judges Django, Flask, FastAPI, Rails, Sinatra, Laravel, Symfony, Spring and
  ASP.NET projects.
- `test_runner.py` chooses the runner by what the project declares: a Python project that neither
  declares nor needs pytest runs with unittest even when pytest is installed, or with
  `manage.py test` when it is a Django project; Python projects with only `conftest.py`,
  `requirements-dev.txt`, `Pipfile` or test modules are detected, after the other stacks; Go runs as
  `go test -v ./...`, which shows the skipped tests. `--paths` and `--coverage` use Vitest or Jest
  only when that is the one command of the `test` script (otherwise the whole suite runs, and the
  output says so), and `--coverage` goes through the script (`npm test -- --coverage`), which keeps
  its configuration; running the framework alone could pass while `npm test` failed.
- `test_runner.py` verdicts: an output it cannot count is PASS only when a line says that a test
  passed. A bare count (`Running 12 tests`) or the check marks of a build or a linter are `SKIPPED`,
  and so is a run in which every test was skipped or only expected failures ran, a `dotnet test`
  that finds no test, and a file without any test that `node --test` counts as a passed one (a file
  that only imports the test files still counts). A test tool that waits for the package install is
  `SKIPPED`, not FAIL, also when its command has another name than its package (`tsc`, `ng`,
  `nest`). On Windows, a runner inside a project folder whose path holds `%` or `!`
  (`node_modules/.bin/*.cmd`, `mvnw.cmd`) is `SKIPPED`, not a usage error; `npm test` runs there.
  `{paths}` inside another word of `--cmd`, the `<...>` label of a `Running:` line given to `--cmd`,
  and `--log` pointing at a folder are usage errors (exit code 2).
- `test_runner.py` output: when the project also has the test suite of another stack, one
  `SKIPPED (...)` line names the suite that did not run, and the JSON lists it in `suites_not_run`.
  `tests_run` includes the skipped tests in every format, and the JSON of a run without a command
  has `scope` (null).
- `test_runner.py` also reads the results of Catch2, CTest, Boost.Test, Bazel, `prove`, Dart and
  Flutter, gotestsum, trial, shUnit2, Nette Tester, atoum and Kaocha.
- `test_runner.py` reads the output of Turborepo, Nx, Lerna, `pnpm -r`, concurrently and docker
  compose package by package. A monorepo in which no test ran is `SKIPPED`; it was PASS because the
  task runner reported successful tasks. A log line of the application such as
  `1 failed, 1 imported` no longer counts as a result when the test runner printed its own green
  summary.
- `lint_runner.py` runs ruff and mypy only when the project configures, declares or installs them (a
  tool that merely exists on the machine is `SKIPPED`), in every Python project the audits
  recognise, and is `SKIPPED` when the linter of the `lint` script is not installed or a project
  with `typescript` has no root `tsconfig.json`. A declared linter must be in `node_modules/.bin`: a
  global one does not count. A failed linter shows the last 30 lines of its output, also in the
  orchestrators.
- `lint_runner.py` and `type_coverage.py` check types with `vue-tsc` or `svelte-check` when the
  project uses them. A SvelteKit project that declares `svelte-check`, and an Astro project that
  declares `@astrojs/check` or runs `astro check`, have the type check `SKIPPED`, with the reason:
  those checkers write generated types into the project. Without them, `tsc` checks the `.ts` files.
- `type_coverage.py` counts `any` in every type position (`Record<string, any>`, `() => any`,
  `[string, any]`, unions, aliases, defaults, template literals) and every spelling of `Any` in
  Python, and reads `.mts` and `.cts`, so the count of an unchanged project can rise and cross the
  limit, now documented. A low Python annotation ratio is a warning in a project with fewer than 10
  functions. When a referenced project was not built yet (TS6305), `type_coverage.py` and
  `lint_runner.py` are `SKIPPED` and list the other errors found; build the references first (`tsc
  -b`). TypeScript without a `tsconfig.json`, a referenced project outside the audited files and
  Python files that need a newer Python than the one running the audit are named as `SKIPPED`.
- `dependency_analyzer.py` reports `""`, `x`, `>=0` and `npm:` aliases without a fixed version as
  open versions, and git dependencies without a commit; it reads every `requirements*.txt` and
  `requirements/*.txt`, knows Composer, lists the most severe findings first and says how many were
  left out. The missing lock file of a root manifest is `high` in every ecosystem, as in
  `security_scan.py`; outside JavaScript it was `medium`.
- `accessibility_checker.py` fails a button that holds only an `<svg>` or `<img>` without a text
  alternative, or only an empty icon element (`<i class="fa fa-trash"></i>`), unless a `<label>`, a
  spread or attributes printed by the server may name it; an empty `aria-label`, `title` or `lang`;
  a `<select>` or `<textarea>` without a name; and a `<div>` with `@click`, `x-on:click`,
  `wire:click` or `(click)` and no keyboard support. It accepts an input inside a `<label>`, one
  with a `placeholder` and one that is hidden. A React input that passed only because of its
  `className` (read as `name`) now fails when nothing names it.
- `ux_audit.py`: the Purple Ban is a default, as in the `frontend-design` skill: no purple or violet
  as the primary color or the default accent. Every text of the kit now gives it that one scope. The
  script knows a purple by its hue (hex, `rgb()`, `hsl()`, `oklch()`, `oklab()`, CSS names, Tailwind
  classes) but not by its role, so it fails any strong one until a purple hex color is declared in
  `DESIGN.md`, which turns the finding into a warning; a pale tint only warns. Scroll handlers set
  with `window.onscroll` or `addEventListener` are judged, too.
- `mobile_audit.py`: a `FlatList` without `keyExtractor` is a warning (the default key is
  `item.key`, then `item.id`); an index used as the key still fails, now also in `keyExtractor` and
  whatever the name of the index parameter, and a `.map()` that renders nothing is not judged. A
  token written to AsyncStorage fails also in a file that names `SecureStore` or `Keychain`;
  `addListener` without a cleanup fails; a touch target from 44 to 47 is an Android warning.
- `i18n_checker.py`: a project whose only thing to check is `.po` files is `SKIPPED` (exit code 3)
  instead of PASS; with other files, `.po` is a skipped sub-check. It reads the language of
  `messages.en.json`, `en.common.json` and `translation_en.json`, whose missing keys now fail; a key
  that a regional variant (`en-GB`) leaves to its language is a note; and hard-coded text is looked
  for also in files that already use `t()`. The base language is `en`, or the most complete English
  variant when there is no plain `en`; a key missing in another English variant is a warning.
- `geo_checker.py` follows imports through `@/`, `~/` and the `paths` of `tsconfig.json` or
  `jsconfig.json` (when the page has exactly one `<h1>` of its own, those of the imported modules do
  not count), does not score the empty shell of an app or the template of a component (with nothing
  else the project is `SKIPPED`, and the output names the shell), and does not judge a blog listing
  as an article. `seo_checker.py` analyzes every page (it stopped at 50), prints the problems next
  to each file and fails an empty meta description. `react_performance_checker.py` also scans the
  root `app/` and `pages/` when `src/` exists, and is `SKIPPED` when no source file is found.
  `api_validator.py` validates every OpenAPI or Swagger spec (the limit of 15 files is for route
  code). A limit that cuts a scan (GEO pages, API route files, i18n code files) or shortens a list
  of findings is printed when it applies.
- `pqc_audit.py` inventories P-384, P-521, RSA of 3072 bits or more and the common RSA and EC APIs
  as `PQ116` (`info`; `low` under `cnsa2`), so such a project is no longer `NO LEADS`. The `cnsa2`
  profile also reports SHA-224/256 (`PQ118`), AES-192 (`PQ113`), and ML-KEM-512, ML-DSA-44,
  ML-DSA-65 and SLH-DSA (`PQ117`). It finds DES, 3DES, RC4, MD5 and SHA-1 by their usual function
  names and their OpenSSL and IANA suite names, the `modp` groups of Node, `TLSv1_method`,
  `SSLv3_method`, `PROTOCOL_SSLv3` and TLS 1.0/1.1 in .NET and curl, key files named
  `id_ed25519_sk`, copies such as `id_rsa_old`, and every requirements file.
- `lighthouse_audit.py` is `SKIPPED` when no Chrome is installed. `playwright_runner.py` waits for
  the `load` event plus at most 5 s of settling, instead of requiring an idle network.
- Removed from the audit output: the "PASSED CHECKS" line and the `passed_checks` JSON key of
  `ux_audit.py` and `mobile_audit.py` (they did not count passed checks), the "[CRITICAL ISSUES]"
  section of `react_performance_checker.py` (it could never have an entry) and the `inp_ms` metric
  of `lighthouse_audit.py` (a page load does not measure it).
- `checklist.py` and `verify_all.py`: `--stop-on-fail` lists the checks that did not run as
  `SKIPPED`, and `--report` pointing at a directory is a usage error (exit code 2) before the suite
  runs.
- `redevkit rollback` takes the newest backup that no rollback has used and that applies to the
  current state. Repeated calls walk back one operation at a time and stop at the first one.
  `rollback --list` marks as `(pending)` an operation that was cut short, as `(preparing)` one
  killed while it was still making its backup, before it changed anything, as `(unreadable)` one
  whose `_backup.json` is missing or damaged, and as `(undone)` one that failed and was put back at
  once; an operation you reverted with `rollback` has no mark. Over a history written by 1.5.2 or
  earlier, which did not record whether an operation finished, it reads the outcome from the backups
  and the project files, and when they cannot tell it changes nothing and names the command for each
  choice. A backup or a manifest that names files the CLI never writes is refused.
- `init`, `update`, `target` and `uninstall` stop, changing nothing, when they have to write
  `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json` or `.codex/config.toml` and the file is not
  UTF-8 (Windows-1252, UTF-16) or is not a regular file. They used to rewrite it with its accents
  lost. When the file needs no change, they only warn.
- `init --target` over an installation says which target it removes, and asks in a terminal without
  `--yes`.
- `redevkit update` respects the `permissions.allow` entries and Codex keys you removed, also the
  ones you already had before `init` and the entries that changed their text; `update --restore`,
  `init --force` or adding the target again writes them back. A conflict is settled when you edit
  your file; an untouched one is listed as open, without a new backup or copy. A file you deleted
  and the kit changed is reported once.
- `redevkit doctor` no longer applies the kit's own writing rules to files you edited, accepts links
  to files that exist, and reports a missing `CLAUDE.md` as a warning, as it does any content of
  `CLAUDE.md` besides the pointer. A removed config entry is INFO and one never added is WARN, for
  both agents. It finds a password, token or key under longer or quoted names (`DB_PASSWORD=`,
  `client_secret =`, `"password": "..."`, `AWS_SECRET_ACCESS_KEY=`); a value without a digit, the
  name of an algorithm, a date, a duration, a description (`min-12-chars`, `specs/001-auth/spec.md`)
  or a system path (`/run/secrets/...`) is a warning, not an error, and design tokens are not
  secrets. It reads YAML values that go on in the next lines, and reports a value that is never
  closed as an error.
- CLI: `--conflict-report` refuses (exit code 2) a path in `.redevkit/`, a kit, context or config
  file, and any existing file that is not an earlier report; empty values (`--target=`, `--lang=`,
  `--backup=`, `--conflict-report=`, an empty directory) are usage errors; `uninstall` removes an
  `AGENTS.md` that holds only the empty heading created by `init`, when there is no `CLAUDE.md`. The
  manifest no longer has `context`; it records open conflicts, the value of each Codex key and the
  config entries already offered. Manifests of earlier versions are accepted.
- A constitution violation in a plan needs your explicit acceptance, recorded with its date in
  Complexity Tracking; after that, no command, phase or persona stops on it. It is never accepted in
  `--auto`, and Test-First never admits it.
- `spec.md` has a `mode` field in its front matter (`full` or `light`); specs without it keep
  working. The approval is recorded only in the front matter and in `active.md`: the Status line of
  the spec and the Approval line of the plan are gone. A `pending: enhance` or `pending: plan` field
  stays in the front matter while a change waits for approval, and create refuses to run while it is
  there.
- Spec content that waits for approval is `SKIPPED (waiting for approval)`: it is not tested,
  debugged or counted as a failure. With nothing approved, the test stops.
- The branch is written only in the `**Branch**` line of `spec.md`, by the branch offer, after it
  creates the branch; the `- Branch:` line of `active.md` and the field of `plan.md`, which nothing
  read, are gone.
- Verify reuses only a `PASS` run of the whole suite. A `FAIL` always runs again, also on the same
  code, so a fixed environment or an unstable test no longer leaves the project stuck in `failed`; a
  test that turns green with no code change is listed under Not verified. Flows and runtime audits
  run only against a process started after the build: a preview already running is restarted, and
  stopped at the end.
- Verify: the 1.5.0 round rule for LOW findings now covers every in-scope audit finding that does
  not make its audit fail: warnings, and a `medium` of a Security Scan that passed. It becomes a
  task only in the first convergence round; from the second on it is listed under Polish (not
  blocking) and never stops `converged+verified`. In 1.5.2 such a `medium` was a task by the fix
  policy and nothing by the verdict table. A first verify that finds nothing but such findings is
  `gaps`, so it costs one more round.
- The task of such a finding that the project's code cannot resolve (security headers set by the
  host) ends done with a `MANUAL` note and the evidence, never blocked. A Security Scan finding
  still reported stays under Not verified as a known risk.
- A verify closes only the bugs whose fix it proved by running the original reproduction; the others
  stay open and are listed under Not verified. A fix that is `partial` or `not-applied` never ends
  `verified`. The bug assessment records an `Outcome`, and status no longer lists a bug closed at
  the assessment as an interrupted debug.
- Test: a red test that the latest whole-suite run did not list as a baseline failure is a
  regression. The suites of other stacks that the runner names as not run are run, too, and one that
  cannot run is a failure, never a `PASS`.
- Deploy: a pre-flight `FAIL` in the build, the type check or the secret check ends as `aborted`,
  unless you state a reason to go on; other failed or skipped checks are named in the confirmation.
- `--auto`: `redevkit-create` with a task range stops when open tasks remain outside the range,
  `redevkit-new` goes on to the plan only when the input described what to build, and
  `redevkit-brainstorm` stops when a clarify changed nothing in an approved feature.
- Audits outside the verify follow one rule (`lint-and-validate`): a single audit script, never
  `checklist.py` or `verify_all.py`, when the task's VERIFY names it, when debug works on a bug it
  reported, in a security review you asked for, or in the deploy pre-flight. Such a task is judged
  only by the files it touches, and the tasks and analyze phases reject an orchestrator in a VERIFY.
- Phases: a missing, partial or contradicted requirement, success criterion or acceptance scenario
  is never LOW, so it always becomes a convergence task, and a functional requirement with no task
  is HIGH; the tasks phase no longer offers to regenerate a `tasks.md` that has done or blocked
  tasks; the domain checklist has no `depth` option; `git bisect` runs only with your consent and a
  clean working tree, never in `--auto`.
- An assessment may search the web, also in `--auto`, with public terms only; opening a result
  follows the same host rules as any other URL.
- `active.md` › Phase is written by test, debug, verify, deploy and enhance too, and accepts `none`;
  a new project starts with `none` in Phase, Test, Verify and Debug.
- Templates (en and pt-BR): `plan.md` has a Risks section and a date for each accepted violation;
  `reports/deploy.md` has a Pre-flight table, the expected duration and the confirmation of
  irreversible steps (G4); `assess/research.md` has an Assumptions section; `design.md` follows the
  format and its linter (`version: alpha`, motion tokens in the front matter, `0px`, "Elevation &
  Depth"), and `redevkit-enhance` creates a missing `DESIGN.md` when an approved change has UI.
- A verify makes an Unverified feature active when the active one waits for approval, and
  `redevkit-enhance` and `redevkit-plan` say how to discard a change that waits for approval.
- `mobile-developer` also covers native apps (SwiftUI, Kotlin with Jetpack Compose).
- `app-builder`: a new app lives in the project root, and the skill says how to scaffold in a
  subfolder and move it up; Prisma is pinned to major 7 in the templates; the Next.js templates use
  Better Auth (or Clerk) instead of the Auth.js v5 beta, with the route handler, the proxy, the
  passkey plugin and the generated models (Auth.js stays for codebases that already use it), and the
  examples of `nextjs-react-expert` read the session through one `verifySession()`; a framework you
  name wins over the keyword matrix, Vue and Nuxt requests reach the Nuxt template, Django is no
  longer sent to FastAPI and "plugin" alone no longer selects the Chrome extension; templates name
  the Node.js Active LTS instead of Node.js 24; `references/templates.md` was removed (the table
  lives in `SKILL.md`).
- `api-patterns`: a passkey registration signals an unknown credential only when the server refused
  it, not after a network error or a 5xx; ML-DSA passkeys are accepted when the server library
  verifies them.
- Frontend skills: full-height heroes and pinned sections use `svh`, with `dvh` only for app shells
  and panels; a layout family may appear twice per page (it was once), with a different composition;
  the named spacing scale of `DESIGN.md` goes in `:root`, not in `@theme`, where it shrank
  `max-w-md`, `w-md`, `min-w-lg` and `basis-md`; in Next.js, named imports stay and
  `optimizePackageImports` lists only packages outside the default list; Cache Components starts
  with the `cacheComponents` flag and its migration cost.
- `frontend-design`: a page may ship one color mode when you, the brief or `DESIGN.md` choose it; a
  style variant overrides the AI-tell bans for the devices it names, never contrast, reduced motion
  or real data; a pre-flight box that cannot apply is marked N/A with its reason; the en dash is
  banned in visible text, as the em dash was.
- Browser support labels follow Safari 27.3 and Firefox 162: cross-document view transitions,
  `text-box`, `Temporal`, `closedby`, `popover="hint"`, `blocking="render"`, typed `attr()`,
  `border-area`, JSPI and anchor positioning, among others.
- `mobile-design`: `useCallback` and `React.memo` are asked for only when React Compiler is not
  enabled; more than five destinations go to tabs plus "More" (phone) or a sidebar or expanded
  navigation rail (large screens), and the drawer is for long secondary lists in existing apps; one
  text color table, with 4.5:1 or better; iOS system colors are named by API instead of hex; one
  framework tree, with development builds instead of Expo Go. Its backend reference runs one token
  refresh at a time and logs out only when the refresh token is rejected, signs the method, the
  query and a nonce, and lowers trust instead of locking the user out when attestation is not
  available.
- `game-development` gives the world scale per engine and renders at the display refresh.
- `clean-code` is the only place with the limits for function length, parameters and nesting, and
  `architecture` has the only ADR template. `vulnerability-scanner` ranks risk from the CISA KEV
  catalog first (a high EPSS, 0.10 or more, raises the priority; it does not prove exploitation),
  rates CVSS 7.0 to 8.9 as HIGH and CRITICAL only on a critical and exposed asset, keeps P-256 and
  P-384 beside the hybrid TLS group, and no longer sends HSTS `preload` by default.
  `red-team-tactics` follows MITRE ATT&CK v20: Stealth and Defense Impairment replace Defense
  Evasion, and clearing logs is simulated only.
- `lint-and-validate` runs a Node tool only when the project has it; a check that the project does
  not have is `SKIPPED` and does not block done. `context-compression` no longer says that a summary
  frees the context window: it filters output, delegates reading and saves checkpoints.
  `geo-fundamentals` no longer suggests Custom GPTs, retired in December 2026, nor
  `performance-profiling` the unmaintained clinic.js.
- `validate-kit` rejects frontmatter values that a strict YAML parser would refuse or misread, and
  placeholders in lower case.
- CI tests Node.js 20, 22, 24 and 26 on the three systems, and runs on push only for `main` (and on
  every pull request). The job names are now `test (<system>, Node <version>)`: a branch protection
  rule that requires the old names must be updated. `npm run test:audits` chooses Python as the
  kit's detection protocol does (`python`, `py -3`, `python3`; 3.9 or newer).
- E2E runner: the destructive-command check judges the target of the command, also in inline
  scripts, in the shell commands these start, and in `git rm`, `git restore` or `git checkout` of a
  whole folder. A recursive removal whose target it cannot read, or whose pattern can match a
  protected folder (`rm -rf s*`), gives INCONCLUSIVE; script files and the forms listed in
  `docs/aceite.md` are out of its reach. A run whose record is missing or unreadable is
  INCONCLUSIVE, too. `--work` takes only a new or empty folder outside the kit, and an unknown or
  incomplete option is a usage error before any agent starts. The rows of `RESULTS.md` say the
  round, the kit version and the date.

### Fixed

- CLI, failures and recovery: a write that fails halfway through `init`, `update`, `target`,
  `uninstall` or `rollback` undoes the changes already made. After a killed process, `rollback`
  undoes the interrupted operation instead of refusing or undoing the one before it (which could
  remove the whole installation), and a repeated `rollback` also removes the temporary file of the
  killed one. For an operation that 1.5.2 left halfway, it does so when existing files had already
  changed, and says that the files 1.5.2 had created stay; when 1.5.2 had only added files, it
  changes nothing and names the command for each choice. A first `init` in a project with no file to
  save has no backup to go back to. Repeated `rollback` calls no longer alternate between installed
  and uninstalled, also over a 1.5.2 history; undoing a `rollback` gives back the whole
  installation, also when it had been interrupted and repeated, and no longer deletes files you had
  changed or created after it; a first `init` that fails and cannot be undone names `redevkit init`,
  not a command that refuses to run; a command that lost its lock while waiting for an answer stops
  before writing.
- CLI, your files: backups and conflict copies stay ignored by git after `uninstall` and after the
  rollback of the first `init`; `init` accepts a `CLAUDE.md` that is a symbolic link to `AGENTS.md`,
  and says what to do with any other link; the permissions of `.claude/settings.json`,
  `.codex/config.toml`, `AGENTS.md` and `CLAUDE.md` are kept when they are rewritten; the line
  endings of your notes and config files are kept, and so are the blank lines of your notes and
  between Codex tables (`.claude/settings.json` is rewritten as formatted JSON); a value you change
  on a line marked `# redevkit:managed`, and a line of yours that only quotes the marker, survive
  `target remove` and `uninstall`; a `CLAUDE.md` with a copy of the REDEVKIT block is migrated
  without duplicating it, and without an empty notes heading; a `CLAUDE.md` or config file that is a
  hard link is replaced by a separate file, so the content under the other name never changes.
- CLI, messages: `target add both`, the conflict directory, files that leave the kit, a `CLAUDE.md`
  that already imports `AGENTS.md`, a file in place of a directory, a lock that cannot be created (a
  permission problem), an npm answer that is not package data, the language of a rollback after
  `uninstall`, and config counts (`target remove codex` said `-4` for the two keys `init` added).
  `init --lang` applies from the first message, refusals and reasons follow the installation
  language, and the help of `init` says what `--target` and `--force` change. `node bin/redevkit`
  runs the CLI.
- `redevkit doctor` accepts the memory in either language after `init --lang`, and checks Codex
  trust as Codex does: the project, its git root and the main checkout of a worktree, not any parent
  folder.
- `security_scan.py` answered `[OK] SECURE` to a secret in JSON, `.env`, YAML or INI, and to a
  connection string whose first field it did not know (`Driver=`, `Provider=`, `DSN=`). It also
  reported as `critical` or `high` tagged SQL templates, `LIKE '%x%'`, `exec` declarations,
  `redis://localhost`, Google and Azure names that are not credentials, translated labels, the word
  "bearer" in prose, AWS key IDs inside a hash, site keys and Analytics IDs, `tagName === 'SELECT'`
  and `email_verify = False`; missed a CORS wildcard with `key` and `value` on separate lines; and
  asked a lock file of a `go.mod` without `require` and of a `setup.cfg` that only configures tools.
  Its summary cut each list at 10 findings without saying so and could hide the only critical one:
  the worst come first now. A large SQL seed inside a template or an f-string no longer slows the
  scan (19 s for 0.76 MB, now about 1 s). The markers `redevkit: allow-secret` and `nosec`, and the
  limits of the secret scan, are documented.
- A backtick or `//` inside a regular expression literal hid the code after it from
  `security_scan.py`, `pqc_audit.py` and `type_coverage.py`, as an apostrophe or a URL in JSX text
  did in `security_scan.py`, and as did a quote in text such as `90's` or `6"`. The `snippet` of a
  SQL finding and the `match` of `pqc_audit.py` could show a password.
- `test_runner.py` reported PASS with every test skipped (Playwright, `dotnet test`, Pest, Go,
  ExUnit, Bats, AVA, TAP) and with zero tests under npm 12, whose new `npm notice run` banner hid
  where `pretest` ends; counted a test summary printed by `pretest` or `posttest`; and reported PASS
  for red Jasmine, Karma, Bun, Deno, ExUnit, JUnit 4 and plain `N failed` outputs when a wrapper
  lost the exit code, for a Vitest or Jest file that could not be loaded in the same situation, and
  for Go packages without tests. It reported SKIPPED when another step failed after `No tests found,
  exiting with code 0`, and FAIL for log lines and titles of passing tests such as `3 failed retries
  simulated` or `✔ shows 1 failed login`, also in a Turborepo. A `#` cut the `--cmd` command;
  `--paths` with unittest did not find the sibling modules of the test file, with a Go folder ran
  the root package, and gave several files to PHPUnit versions that run only the first; the output
  said `Scope: paths` for `vitest --run src`, which also runs the folder; Jest or Vitest declared
  but not used by the `test` script decided how it ran; and a line of Prisma, Nuxt, Angular or
  Next.js with a check mark (`✓ Ready`) made a run with every test skipped pass. On Windows, the
  accents a Python test printed were lost, and a character outside the code page failed the test.
- `lint_runner.py` and `type_coverage.py` passed a TypeScript project with project references (the
  Vite `react-ts` layout) without checking any file; each referenced project is now checked, with
  `vue-tsc` or `svelte-check` when the project uses them, and none of these tools, nor ruff and
  mypy, leaves a new cache or build file in the project. A Python file with a UTF-8 BOM counted as a
  parse error. A `ruff.py` or `mypy.py` of the project could run in place of the tool.
- `dependency_analyzer.py` failed a broad `peerDependencies` range, let a peer range hide `"latest"`
  in `dependencies`, took a `==` in a marker or a comment for a pin, and failed a git dependency
  pinned to a commit and `"*"` between packages of the same repository. Requirements files,
  TypeScript sources and `.redevkit/audit-ignore` in UTF-16 are read.
- `code_state.py` left out an unreadable file in silence, reported a failed `git status` as `clean`,
  hid untracked files when git is configured not to show them, and rewrote `.git/index`. Run from a
  git hook, it read the repository named by `GIT_DIR` or `GIT_INDEX_FILE` instead of the project.
  Coverage and documentation output below the root (Istanbul, Clover, Cobertura, Sphinx) no longer
  changes the Tree fingerprint, and `.gitignore` classes with `\]` or `\-` are read as git does.
- On Windows, an `npm.cmd`, `git.cmd`, `tsc.cmd` or `lighthouse.cmd` in the audited project replaced
  the real tool.
- A report file that cannot be written ended `checklist.py`, `verify_all.py` and `pqc_audit.py` with
  a traceback; colour codes that a tool prints in spite of `NO_COLOR` reached the JSON output. The
  examples of the audits README wrote their reports in the project root, which changed the Tree
  fingerprint.
- `ux_audit.py` hung on a large file with very long lines (100 KB took from half a minute to more
  than four minutes). It failed `useGSAP()`, a page that loads GSAP from a `<script>`, an
  `IntersectionObserver`, "Color: purple" in a text, and `onScroll` next to classes such as
  `left-0`; missed layout writes in multi-line scroll handlers; took the `title` of another element
  for the label of a field; and miscounted font families without a final semicolon or with `var()`,
  `ui-*`, `!important`, `@font-face` and a Google Fonts URL with several families.
- Accessibility, SEO, UX and GEO audits: `accept="image/*"`, `"./*.svg"`, `//` in the text of an
  element and other comment marks inside strings hid the code that follows; `data-testid`,
  `data-alt` or `data-role` counted as `id`, `alt` or `role`, as did text inside a value
  (`?alt=media`, `{...state}` in a handler). They understand Vue and Svelte short forms (`:alt`,
  `{alt}`), `v-bind="$attrs"` and Blade's `{{ $attributes }}`, and attributes printed by a PHP block
  (`<img <?= $attrs ?>>`) may carry the `alt` or the label.
- `accessibility_checker.py` accepts skip links in any language placed before the navigation,
  `<SkipLink />`, `autoPlay={false}`, a button named by `title` and navigation placed after the
  content; a JSX comment is not the name of a button. `ux_audit.py` asks no label of a hidden field,
  nor in a component whose fields have an `id`. `playwright_runner.py` no longer asks for the name
  of an input, button or link, nor for the `alt` of an image, that is not displayed, such as a file
  input that a visible button opens; it accepts a button named by a `<label>`, and reports
  `<input type="button">` without a name.
- `seo_checker.py` no longer fails Next.js files that use the Metadata API, `_document` or `_app`,
  nor a `<head>` that another file fills: React Router and TanStack root routes, SvelteKit, Gatsby,
  SolidStart, Inertia, WordPress, Vite SSR, or a layout that yields or includes it. The `<title>` of
  an SVG or an empty one no longer counts as the title of the page. In `seo_checker.py` and
  `geo_checker.py`, the H1s of alternative branches are not "Multiple H1". `geo_checker.py` ignores
  headings in comments and `# command` lines in HTML, no longer takes "Authorization" or "authority"
  for an author, and does not depend on the name of the project folder.
- `i18n_checker.py`: locale folders of any depth (`locales/en/auth/login.json`); plural forms follow
  each language's CLDR categories; hard-coded text with accents, digits or punctuation, or in
  another alphabet, is found.
- `mobile_audit.py`: "Memory Leak" is decided for each `useEffect` by what it returns; `hitSlop`
  counts as part of the touch target, and `buttonIcon`, `buttonDivider` or a plain box named after a
  button is not a target; "token" elsewhere in a file that uses AsyncStorage is not a stored token,
  and a push or device token, or the design tokens of a theme, is not a credential; the `Animated`
  of Reanimated needs no `useNativeDriver`; a key built from `item.id` beside an `index` in a
  handler is not an index key; comments are not judged; and its advice agrees with the
  `mobile-design` skill and the libraries' documentation.
- `react_performance_checker.py` resolves barrel imports to the index file and sees destructured
  awaits; `refetch()`, `router.prefetch()` or a `fetch` outside every `useEffect` is not reported.
  `bundle_analyzer.py` counts a Next.js static export once and finds React Router, Laravel Vite,
  SvelteKit and Nuxt output. `api_validator.py` follows the OpenAPI 3.1 rules, accepts `x-`
  extensions under `paths`, and gives no "[OK]" for `join`, `author`, `blog.` or `country:`.
  `schema_validator.py`: a `}` inside a default value does not end the model, a field that comes
  first in an index gets no advice, `.prisma` files are read at any level below `prisma/`, and
  Drizzle tables are found by their content, those of a `pgSchema()` included.
- `pqc_audit.py` reported as in use what a configuration switches off
  (`SSLProtocol all -SSLv3 -TLSv1 -TLSv1.1`, `OP_NO_TLSv1`, `!RC4`, `jdk.tls.disabledAlgorithms`)
  and read any 512 or 1024 on a line with RSA (SHA-512, `RSA-OAEP-512`) as its key size. It finds
  Bouncy Castle, jjwt, phpseclib and .NET packages, takes no author or description for a library,
  ignores end-of-line and XML comments, follows the case rules of the file system in `--only`, says
  why nothing was read, accepts a project with only a manifest, and scans long lines in linear time.
- `lighthouse_audit.py` reports a page that does not load, or a category without a score, as an
  error with its cause instead of scores of 0. `playwright_runner.py` no longer reads missing system
  libraries as a missing browser.
- The PowerShell snippet that detects Python wrote to one fixed file in `%TEMP%`: detections running
  at the same time could choose another interpreter, an incompatible one or none. It removes its
  files also when a candidate does not answer.
- Pipeline: clarifying an approved feature withdraws the plan approval, so create cannot run
  obsolete tasks; resuming an assessment updates the later stages also in `--auto`, and an
  interrupted one is resumed instead of starting a new folder; the verdict of the verify separates
  `gaps` from `failed` by the severities the audits emit, and places findings that name no file; an
  approved enhancement that was not implemented keeps its feature on the Unverified list; a
  post-quantum feature whose plan was never approved is resumed by the plan instead of counting as
  finished, and a re-audit is always recorded; without a `plan.md`, personas get their reference
  files from the route phase; `redevkit-new` resumes a project that has a constitution but no memory
  index without asking for the constitution again, does not import a legacy memory twice, and saves
  branch and commit preferences in `active.md`, where the specify phase reads them; the plan writes
  the change another command hands over into `spec.md`, and the chosen template into `plan.md`,
  where create reads it.
- Pipeline, approvals and bugs: approving a pending enhancement no longer records the approval on
  another active feature, and a clarification that withdrew an approval can only be approved again
  by the plan; a verify no longer turns an unapproved change of an Unverified feature into tasks of
  the active one; debug assesses a bug nobody reproduced again instead of going to the fix, and
  honours a constitution violation you accepted in the plan; a verify can close a bug that an audit
  reported; a bug closed by you or at a later assessment no longer stays open.
- Commands: the preview port flag works with pnpm and its stop command in Git Bash, and
  `redevkit-preview` checks that the recorded process is still the preview before it reports or
  stops it; the "adopt the recommendation" text no longer overrides questions a command keeps for
  you; `redevkit-test` and its report template agree on where Outside the spec and baseline failures
  go, say that `{paths}` must be a word of its own (also in `tech.md`), and record in `tech.md` only
  a whole-suite command that can run again; a false claim about nested subagents is gone; six skill
  files had frontmatter that was not valid YAML.
- Pipeline, handoffs: the tasks phase keeps the Convergence section of another feature; status has a
  next step for a bug whose cause is still `undetermined`; the post-quantum handoff to the plan
  carries the approved `FIX_WITH_APPROVAL` items; and create writes a `DESIGN.md` that was approved
  with an enhancement.
- Phases: `.env*` in `.gitignore` is followed by `!.env.example`, so the example file is versioned;
  the URL policy also refuses the IPv4-mapped IPv6 form of loopback, link-local and metadata
  addresses; the task line pattern refuses a repeated or misplaced `[P]`; an audit in a VERIFY
  starts with the Python interpreter; smaller contradictions between phases, commands and templates.
- Personas: the planner puts failing tests first in each story and lists the real sections of
  `plan.md`; the backend persona no longer recommends the deprecated Lucia, nor Auth.js for new
  projects; gate G4 added to `documentation-writer` and `seo-specialist`, gate G3 to
  `test-engineer`; nothing invites starting the `orchestrator` as a subagent.
- Templates: `assess/shape.md` records the option you chose, and a `go` and its brief follow it even
  when it is not the recommended one; `assess/decision.md` accepts the sourced evidence of
  `intake.md` and `definition.md` when research was skipped; `reports/bug-fix.md` no longer comes
  with `FAIL` and `PASS` filled in; the sample tasks have VERIFY criteria that can be met in the
  order given, declare every file they touch and no longer say that user stories run in parallel;
  `design.md` no longer forbids the corner mix that its own Shapes table defines, and its motion
  tokens are named by use (`state-change`, `surface-enter`, `surface-exit`); the pt-BR changelog
  calls the unreleased section `Não publicado`.
- `app-builder`: the Prisma setup works again (an unpinned install brings the Prisma 8 CLI, without
  `db push` or `generate`), with `prisma generate` after each schema change, the generated client
  import and driver adapter shown, `DATABASE_URL` in `.env`, `dotenv` installed and a database step
  in the Nuxt template; `npm create X@<version>` is resolved from the package `create-X`; the
  `create-next-app` commands pass every choice as a flag, because any flag skips the prompts; the
  static export builds with `sitemap.ts`, `robots.ts` and `opengraph-image.tsx`, sets `metadataBase`
  and keeps the Tailwind loader; the Next.js tree no longer has a dashboard page that is never
  served; the setup steps install everything their stack declares; Express logs first, the Electron
  sandbox is on, Nuxt declares `runtimeConfig`, Alembic creates a revision before the upgrade,
  `host_permissions` is a separate manifest key and SecureStore is for secrets only; current majors
  of CRXJS and Astro. The CLI, Express and Chrome extension templates build with the `tsconfig.json`
  they give; the Nuxt, Astro and Better Auth commands run without prompts; the monorepo one declares
  the Turborepo `outputs` and how to approve pnpm build scripts; the Astro one sets `site`; the
  FastAPI one writes its requirements files.
- `mobile-design`: iOS 26 and Liquid Glass; Android predictive back with targetSdk 36, current
  Material 3 roles and sizes, and window size classes; the Flutter `ValueListenableBuilder` examples
  show their `child`, and the cached image example no longer distorts photos; corrected iOS
  background modes, native driver properties, `removeClippedSubviews`, Android font scaling, line
  heights, Firebase and Supabase sync claims, real-device E2E on iPhone, App Attest, and Sign in
  with Apple wording; the navigation persistence example no longer ignores the link that opened the
  app; the `getItemLayout` examples compile in strict TypeScript; readable success, warning and info
  colors; a destructive action never takes the dismiss position of an Android dialog.
- `game-development`: current store requirements (build SDK, target API, 16 KB pages, account
  deletion), state and input sync, reward schedules, headset refresh rates, loop-safe audio formats,
  asset naming and console routing.
- `frontend-design`: in the motion skeletons, the last card of the GSAP sticky stack was painted
  under the others, the horizontal pan did not move with viewport-wide slides nor could be reached
  by keyboard under reduced motion, and `RevealStagger` did not compile in strict TypeScript. No
  deprecated, missing or wrong packages (`uswds`, `hugeicons-react`, `@atlaskit/card`, Polaris
  React, `snapdom`) and no sans or mono fonts in the serif pool; one answer for redesign mode,
  dials, presets, minimalist gradients, status dots and preflight timing; blog dates are never
  invented; every reference says what "Section N" means; the Tailwind 4 integration for Turbopack;
  form control borders at 3:1 in the minimalist variant, a focus ring that forced colors keep, and
  the texture size of HTML-in-canvas.
- `frontend-architecture`: form libraries show an error only after an edited field is left or a
  submit; React 19 custom element events; fewer fields across the Server to Client boundary; an AA
  `cn()` example; a context menu that opens from the keyboard; no dash in a radio group without a
  selection.
- `nextjs-react-expert`: content map, bundle size tools per Next.js version, public `lucide-react`
  subpaths, the reason for the `typeof window` guard and for stable default values, typed
  `useWindowEvent`, the spinner SVG, passive listeners, `localStorage` errors, `<Activity>` effects,
  Zod 4 and Proxy names, TBT and INP instead of TTI, and the cache examples.
- `i18n-localization`: only icons marked as directional are mirrored in RTL, and calendar dates are
  formatted in UTC (west of it they showed the day before). `design-spec` calls the DESIGN.md linter
  by the name that works on Windows. The INP example of `performance-profiling` sends the metric
  `id`, so a visit counts once.
- `database-design`: the zero-downtime rename and add-column recipes lost the writes made by the old
  version during the deploy (they now write both columns before the backfill), and on PostgreSQL
  `SET NOT NULL` comes after a validated `CHECK`, which spares the long lock; Prisma, PlanetScale
  and Turso facts, unique-constraint indexes, column order in composite indexes and the advice on
  subqueries.
- `batch-operations`: the PowerShell batch overwrote files in route folders such as `app/[id]/` with
  the content of another file and exited 0. It now reads literal paths, keeps the byte order mark
  and the line endings, and stops before the first write when a file is not UTF-8. The `sed` batch
  opens only files with the pattern and keeps CRLF in Git Bash; renames use word boundaries (GNU,
  macOS and PowerShell), cover `.tsx`, and the `interface` to `type` swap states its limits.
- Shell skills: in `bash-linux`, freeing a port no longer kills the clients connected to it, with
  corrections to `sed -i` on macOS, empty globs, `mktemp`, variables set for one command and a last
  line without a newline; `powershell-windows` reads JSON as UTF-8 on 5.1, its array check works
  with one falsy element, and its script template fails when a native command fails.
- `nodejs-best-practices`: the `node --test` glob is quoted, so nested tests are not skipped; 400
  and 422 match `api-patterns`; module, Route Handler and `Promise.race` statements corrected.
  `deployment-procedures` has one order for "service down": rollback after a deploy, restart
  otherwise. `mcp-builder` examples store a reference to the API key, not the key, and the skill
  says which Claude Code sessions load `.mcp.json` without asking. The yielding example of
  `performance-profiling` uses a 40 ms deadline, so its slices stay under 50 ms, and the skill
  follows the rule about when audits run. `vulnerability-scanner` says where the security-header
  check looks and which DOM XSS sinks the scan reports. `skillify` also makes a user-only skill
  user-only on Codex. The UTF-8 replacements of `clean-code` convert in the right direction.
- Smaller corrections in `architecture`, `clean-code`, `code-review-checklist`, `code-review-graph`,
  `context-compression`, `documentation-templates`, `geo-fundamentals`, `i18n-localization`,
  `lint-and-validate`, `python-patterns`, `rust-pro`, `seo-fundamentals`, `server-management`,
  `simplify-code`, `systematic-debugging`, `tailwind-patterns`, `testing-patterns` and
  `webapp-testing`.
- Tests: the output contract of the audits (verdict, exit code, required checks, default limits) is
  covered, and the 22 deliberate errors that the 1.5.2 suite let through are all detected; the tests
  of the kit text and of the CLI fail when a rule is inverted, narrowed or removed, not only when
  its keywords disappear; no test can start the `claude` or `codex` of the machine; the suites no
  longer depend on your git configuration nor fail in a temporary folder with an accent, also on
  Node.js 22 on Windows; the E2E runner tests no longer fail on a loaded machine.
  `npm run pack-check` compares the package with a fixed list, and the Markdown lint covers this
  file.
- E2E runner: a resumed debug is judged by its own transcript; a rewritten history or a commit in
  another branch is seen; an audit skipped before running no longer counts as run; a failed step is
  not excused by another task with the same command; checks no longer pass on an untouched template,
  an injected task or unrelated words; scenario G can pass on Codex; the coverage matrix credits G2
  and G6 only where they are exercised, and no command that was only searched for; unexpected JSON
  from the agent or a failing harness step ends in a verdict instead of a crash; the harness never
  stops a process it cannot identify.
- READMEs: `--here` cannot be combined with `[dir]`; a non-interactive `--dry-run` does not need
  `--yes` (also in `init --help`); a first `init` that changed no file of yours has no backup to
  roll back; `--allow-downgrade` is in the `init` table; the pinned-version example names no old
  version; without Python the deploy stays `BLOCKED` and passes only as `OVERRIDDEN`; what
  `claude -p` refuses; the Markdown lint needs Node.js 22.
- The pipeline diagrams, the `--auto` chain and gate G2 (READMEs, `docs/metodo.md`, `AGENTS.md`
  block) show `enhance` as its own entry with its own approval, not as a step after `plan`; G5
  counts rounds without convergence. `docs/` also corrects the pt-BR section names of an
  enhancement, the order of the status handoff, what `init --dry-run` prints, the `include`
  directive of the `AGENTS.md` block, which files the Tree fingerprint leaves out, which sessions
  load `.mcp.json` without asking, the frontmatter examples of the authoring guide, and the evidence
  links of `docs/aceite.md`, which point to the release holding each result.
- This file: version links, the 1.4.0 date, and two CLI changes missing from 1.5.1. Correction to
  the 1.5.2 entry: scenario R of round r24 passed on its second run; in the first (11 of 12 checks)
  the agent left four knowledge skills unopened.

## [1.5.2] - 2026-12-14

A third verification checked every claim of both 1.5.1 reviews against the released code. Most
were already fixed in 1.5.1; the true ones still open are fixed here. No command, phase, persona,
skill or gate was added; the Claude catalog does not change.

### Changed

- `init --lang <other>` over an installation rewrites the `CLAUDE.md` pointer in the
  new language when the file is still the REDEVKIT pointer (backed up, so `rollback` brings it
  back). A user's own `CLAUDE.md` still goes through the migration.
- `redevkit-route` names `lint-and-validate` and `skillify` in its domain table (all 39
  knowledge skills), and its examples show the references line.
- Audits with `--json` print only JSON when they are `SKIPPED` (`ux_audit`, `mobile_audit`,
  `i18n_checker`, `playwright_runner`): the `SKIPPED (<reason>)` verdict is a value in the
  object, which `verify_all.py` and `checklist.py` still read.

### Fixed

- CLI: the Codex config merge no longer takes a managed key of another table for this one
  (the user's value went unreported); uninstall counts only the inline keys it could undo; an
  inline frontmatter list types its items like a block list; pre-release versions follow
  semver (no leading zero, no empty identifier); a persona subagent file always has one blank
  line before its body; `doctor` checks `MEMORY.md` links written with `->` or with a note
  after the target; `npm run pack-check`.
- Audits: Lighthouse that cannot start for any OS reason is `SKIPPED`, as documented; the URL
  hint says that on Windows a URL with `%` or `!` cannot reach the Lighthouse CLI;
  `security_scan` reads `next.config.cjs`; `mobile_audit` finds a layout animation split over
  lines and a Flutter import in double quotes, and loses its dead code.
- Skill references: WebOTP is Chromium only (Safari fills the code through
  `autocomplete="one-time-code"`); the passkey examples return on a `null` credential; the
  form-validation fallback marks a field typed and erased before blur; `Origin.from()` and a
  `Location`; the indeterminate checkbox dash; the IETF `RateLimit` draft fields; what the
  `typeof window` guard does in the bundle examples.
- Kit text: the pt-BR test report says `Pulados`; `redevkit-brainstorm` checks the same memory
  file as plan and enhance; the security auditor names gate G3; `docs/comandos.md` lists the
  questions `--auto` keeps for the user; line wraps left by interrupted edits.
- E2E runner: scenario G no longer checks G1 twice (the common check covers it).

E2E r24 R (routing, after the route table change) passes on Claude Code; the other scenarios
keep their r17, r18 and r23 results.

## [1.5.1] - 2026-12-14

Four open items of the 1.3.0 production audit, checked again against 1.5.0 and fixed in the
kit text, then two full reviews of 1.5.1 (an internal one by 11 reviewers and an external one,
117 findings): every claim was checked against the code, and only the true ones were fixed.
No command, phase, persona, skill or gate was added; the Claude catalog does not change.

### Changed

- Audits that now report more: a bare CORS `*` (also unquoted, in Nginx or YAML) is a high
  finding, comments no longer count as security headers; `git+https://` and `git+ssh://`
  dependencies are high findings; private keys in `RSA`, `EC`, `DSA`, `OPENSSH` and `ENCRYPTED`
  PEM form are detected (only PKCS#8 was); `pqc_audit` with the `cnsa2` profile flags `auto`
  group lists.
- Audits that now block less: the Mobile Audit touch-target rule applies only to touchable
  widgets and styles (a `SizedBox(height: 16)` failed almost every Flutter project); the Security
  Scan skips UI text with spaces for the `Password`, `Token` and `API Key` rules; the i18n checker
  ignores a JSON in a locale folder whose name is not a locale code, and a `.json` named like a
  language outside a locale folder; the API validator's "no error handling" is a warning; JSX
  attributes with `=>` no longer cut a tag short in the accessibility, UX and SEO checks; a link
  or button named by an image `alt`, `aria-labelledby` or `value` passes the Playwright smoke
  test; a Go suite answered from cache counts as run.
- A Project Type `api` audits with `--no-runtime` (Lighthouse and the Playwright smoke test need
  an HTML page; endpoint checks are the verify's step 3). A non-HTML URL in the Playwright smoke
  test is `SKIPPED`, not FAIL.
- On Windows, Lighthouse goes through the same cmd.exe argument check as every other tool; a URL
  holding `%` or `!` is `SKIPPED` with the reason.
- `redevkit-enhance` writes `- Plan approved: no` whenever it writes a delta without approval,
  also over an earlier approval date or when it switches features, so create never builds
  unapproved tasks; a re-run with the delta already written goes straight to the approval. G2 is
  listed in its gates.
- The verify decides the convergence round once per run and passes it to the converge phase for
  every feature in scope (one shared Convergence section), so the second feature's LOW findings
  are not mistaken for later-round polish.
- The verify's G5 from an environment failure fires only when the hand-off would go to debug.
- `deploy --rollback` is no longer blocked by the verified-code precondition (the report says
  `n/a (rollback)`); G6 and G4 still apply.
- A phase starts when every earlier task is `[X]`, `[!]` or skipped because it depends on a
  blocked task (it could never start before).
- Plan approval sets `status: approved` in `spec.md` and `plan.md`; a revision sets `draft`.
- The bug test and the debug light verification reuse the checks of the same debug run when no
  file changed since, instead of running them three times.
- Passkeys: registration and sign-in use `userVerification: "preferred"`, as Modern Web Guidance
  does; `"required"` is for step-up or a recorded compliance decision.
- Install commands in skills and audit hints use `@<version>` (or `==<version>`), resolved with
  `npm view` or `pip index versions` and recorded, as the plan's Versions rule says.
- CLI: `redevkit target add claude` asks about migrating `CLAUDE.md` in a terminal; a SIGTERM
  exits with 143; `version --check` no longer claims "latest" when the answer is unknown; the
  manifest must have a `version` and a `lang` the kit knows (every manifest since 1.0.2 does);
  `init <dir> --here` is a usage error (exit code 2; `--here` used to win); `init --dry-run`
  runs without a TTY and without `--yes`.
- `npm run test:audits` finds Python 3 as `python`, `python3` or `py -3`; CI also runs the
  audit tests on Python 3.9, the documented minimum.

### Fixed

- CLI: a stale lock that cannot be deleted times out instead of spinning; the preflight checks
  directories and files in the way before the first write; a file that cannot be read
  (`EBUSY`, `EACCES`) is no longer taken as deleted (a rollback could remove it); `doctor`
  finds `node.exe` on Windows, reads a non-list `permissions.allow` as an error of shape, not of
  JSON, and checks dates as real calendar dates; `--conflict-report` paths, duplicate AGENTS.md
  markers, the frontmatter parser, `validate-kit` checks and counts, and untranslated messages.
- `geo_checker` no longer hangs on an unclosed backtick followed by dots (exponential regex).
- Audit JSON output stays parseable when a check is `SKIPPED`; `pqc_audit` reads only the PEM
  labels of a key file and never prints key material, finds a key after a certificate in one
  file, and rejects `--only` paths outside the project.
- Personas take the operating system from `user.md` (14 of 19 read it from `tech.md`, which has
  no such field).
- The `bug-test` report template returns to the loop that sent the failure, not always to the
  verify; the `pqc-audit` template matches the post-quantum command's scanner call.
- About 300 corrections in skill references: code examples that did not compile or run
  (Next.js `after()`, cookie parsing, GSAP pinning, `view-transitions`, React Native, Flutter,
  PowerShell batch edits that rewrote every file with a BOM), CSS that broke contrast or dark
  mode (reduced transparency over dark mode, minimalist and brutalist palettes below WCAG AA),
  and wrong facts. The docs, READMEs and `docs/aceite.md` follow the kit.
- E2E runner, two false alarms found in E2E r23 G: a skill file read with `cat` after a `cd`
  into the skills folder now counts as opened, and the kit's own Playwright Smoke Test, named
  without its script, is not taken for a skipped project browser flow. With them, E2E r23 A, G
  and R pass on Claude Code; `e2e/RESULTS.md` keeps the other scenarios from r17 and r18.

### Fixed (1.3.0 audit items)

- A feature whose plan was never approved (`- Plan approved: no`, no task `[X]`) no longer goes
  to the Unverified list when the active feature changes, so the verify cannot turn its scope
  into tasks without G2. The user is told in one line and `changelog.md` records it.
- The test command recorded in `tech.md` runs the whole suite: no filters, skip lists, path
  subsets or flags that turn failures into success, and it is never narrowed to get a green
  run. A change to it is logged with the reason; running fewer tests is the user's decision.
- In `--auto` or a non-interactive run, the test command never answers "is the test wrong?"
  itself: the failure stays `test-defect`, the run stops, and only a user's answer is written
  to Clarifications.
- The light verification fixes in create and enhance stay inside the retry budget of
  `redevkit-orchestrate`; what still fails goes to Known issues.

## [1.5.0] - 2026-12-13

Web platform knowledge from Modern Web Guidance 1.0.3 (GoogleChrome, Apache-2.0), added only as
content inside existing skills: no new skill, command, phase or persona, and no description,
`skills:` list or gate changed. Five audits changed only to remove false positives, and
`playwright_runner.py` now opens the installed Chrome or Edge (see Fixed). The Claude catalog
stays at 7985 characters. The end-to-end runs of this version also found pipeline behaviors
that did not follow the kit's own rules (among them the coordinator not reading the execution
engine, and `MEMORY.md` losing its frontmatter, which added one note to the Claude
`AGENTS.md` block); they are fixed below.
End-to-end runs of this version are on Claude Code only; Codex was not tested.

### Added

- **29 references** condensed from the upstream guides (about 300 KB, from 2.1 MB), each with an
  attribution header, a browser support paragraph and, for UI, a framework line:
  - `frontend-design`: `platform-motion`, `view-transitions`, `scroll-effects`,
    `scroll-and-overflow`, `color-theming`, `type-rendering`, `effects-shapes`, `modern-css`,
    `responsive-layout` and `html-in-canvas` (real HTML drawn into a canvas for shader effects,
    image or video export and 3D scenes; Chromium only, with the DOM as the default path), routed
    from a new "Platform techniques" table.
  - `frontend-architecture` (its first `references/` folder): `native-overlays`, `native-widgets`,
    `dom-interaction-patterns` (sortable and responsive tables among them), `forms`,
    `form-validation`, `form-controls`, `accessibility`, `web-components` and `application-ui`
    (menu bar, toolbar, drill-down navigation, onboarding tours), routed from a new "References"
    section.
  - `performance-profiling`: `loading` (streaming and partial updates included: out-of-order
    `<template for>` slots as a Chromium-only enhancement over source-order streaming),
    `responsiveness-rendering`, `field-measurement` and `heavy-compute` (Worker or WebGPU compute,
    the project's own ML model, C and C++ compiled to WebAssembly), routed from a table at the
    end; Section 2 keeps its number.
  - `vulnerability-scanner`: `browser-hardening`, `dom-xss`, `web-crypto` (subordinate to
    `post-quantum.md`); `api-patterns`: `passkeys`; `i18n-localization`: `dates-times-temporal`;
    `clean-code`: `modern-javascript`.
- **"Installable Web Apps (PWA)"** in `deployment-procedures`: manifest and a stable `id`,
  service worker updates, an install button on `beforeinstallprompt`, and moving an installed app
  to a new origin (Chromium only; elsewhere users reinstall).
- **"Platform APIs in frameworks"** in `frontend-architecture`: refs for imperative calls,
  per-instance ids and anchor names, SSR guards, one typed `platformAttrs()` helper instead of
  `as any`, polyfills only as pinned packages the plan lists (never a CDN), real-browser tests.
- **Browser support policy**: the project value lives in `.redevkit/memory/tech.md` › Technical
  constraints (example added to the `tech.md` template in both languages); with none recorded,
  Baseline Widely available needs no fallback and anything newer ships with one.
- Shorter additions in existing files: `frontend-design` (`directives`, `foundations`,
  `motion-performance`, `redesign`: touch targets, icon accessibility, content-first layout,
  pointers to the new references), `game-development` (version-free WebGPU detection, large
  scenes, offline and full-screen play), `nextjs-react-expert` rules 2.3, 2.5, 6.2 and 6.7,
  `tailwind-patterns` (platform feature variants, `color-scheme`), `design-spec` (CSS mapping of
  tokens), `i18n-localization`, `clean-code`, `webapp-testing`, `nodejs-best-practices`,
  `api-patterns` (`auth.md`, `security-testing.md`),
  `vulnerability-scanner/references/checklists.md` (privacy, passkeys, headers), and bullets in
  the personas `frontend-specialist`, `performance-optimizer`, `security-auditor`,
  `qa-automation-engineer`, `test-engineer` and `code-archaeologist`.
- Each rule has one owner reference and the others point to it; example token names are one
  family (`--surface`, `--text`, `--accent`, `--error`, `--focus`; Tailwind v4 exposes them as
  `--color-*`; `@theme` examples built from a `DESIGN.md` keep its names, such as
  `--color-primary` for `colors.primary`), and every announcement goes through the page's one polite live region.

### Fixed

- Audit false positives found while writing the references, fixed in the scripts (with
  regression tests) instead of being documented:
  - `security_scan.py` reads headers set in Next.js `middleware.*` and `proxy.*`, detects a
    CORS wildcard in backticks and no longer reports a `dangerouslySetInnerHTML` whose value is
    one `DOMPurify.sanitize(...)` (or `sanitizeHtml`, `filterXSS`) call.
  - `ux_audit.py` no longer fails CSS scroll-driven animations, measures targets against 24px
    (WCAG 2.5.8) on controls only, and accepts `oklch()`, `lab()` and `color-mix()` palettes
    and View Transitions.
  - `seo_checker.py` accepts `alt=""` (it fails an empty alt only as the sole content of a
    link); `accessibility_checker.py` accepts `<li role="menuitem" tabindex onclick onkeydown>`
    and reads a JSX tag with `onClick={() => ...}` whole.
  - `react_performance_checker.py` reports `<img>` in a Next project as an info hint that never
    blocks, and not for SVG, OG images, `images.unoptimized` or `output: 'export'`.
- WCAG 2.5.8 (AA) is 24 × 24 CSS px; 44 × 44 is 2.5.5 (AAA) (`mobile-design` `touch-psychology.md`).
- Large text for contrast starts at 24px, or 18.66px bold; the AA/AAA contrast lines in
  `frontend-design` no longer contradict each other.
- Reduced motion is honored at every `MOTION_INTENSITY` value (it applied only above 3, also in
  the pre-flight check), without a global `animation-duration: 0.01ms`; activity indicators slow
  down instead of stopping; auto-moving content over 5 s gets a pause control; at most 3 flashes
  per second; `scroll-behavior: smooth` only under `no-preference`.
- The LCP image is never lazy-loaded (`performance-profiling` §7 and `motion-performance.md`
  §6.D), and `next/image` gets the hero props of its version (`priority` up to Next 15;
  `loading="eager"` with `fetchPriority="high"` from Next 16); `transition: all` replaced by
  `transform`, `translate`, `scale`, `rotate` and `opacity` in the motion dial (Tailwind v4
  `scale-*`, `rotate-*` and `translate-*` set the individual properties, not `transform`).
- Dark mode declares `color-scheme` (meta and `:root`) in every strategy.
- `nextjs-react-expert` rule 6.2 uses `contain-intrinsic-size: auto none auto 80px` (a remembered
  height, the width left to layout); the unsourced WebGPU version table in `game-development`
  became a detection rule; the brutalist fluid type example keeps text zoomable.
- `nextjs-react-expert`: `ssr: false` examples live in Client Components (the App Router rejects
  it in a Server Component such as the root layout); rule 6.5 no longer teaches a JavaScript-set
  theme class (the theme follows `color-theming` › Theme Toggle; the inline script needs the CSP
  nonce); a full-height list uses `h-dvh`.
- `tailwind-patterns`: dark mode keys `dark:` on the same state as `color-scheme` (a custom
  variant over the color-scheme meta), so a visitor without JavaScript never gets light utilities
  on a dark canvas; no `transition-all`.
- `frontend-design`: the scroll-listener ban covers visual effects (a passive, debounced listener
  stays allowed as the `scrollend` fallback); `font-size-adjust: from-font` no longer claimed to
  stabilize a web-font swap; `redesign.md` serif, icon and FAQ advice aligned with Sections 3.C,
  4.1 and 4.7.
- E2E runner: Claude Code steps run with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, so a headless
  step ends only when its subagents have reported (r13: the G test step never ran its suite).
  Scenario G's create step now has 150 minutes instead of 90 (r15: a 49-task create had 27 tasks
  done at 63 minutes, still progressing), and scenario A's create step has 90 instead of the
  default 45 (r16: a 60-task create had 56 tasks done at 45 minutes). Two checks no longer
  give false failures: the plan may name a reference as `references/x.md` right after its skill
  (r17 G), and a `/healthz` test may expect 404 through a constant of the same file (r17 L).
- `redevkit-debug`: each phase step now says to open and read its phase skill in full before
  the step (the step's bullets only outline it). From E2E r12 to r16, Claude Code wrote `fix.md`
  and `test.md` from the templates without opening `redevkit-bug-fix` and `redevkit-bug-test`,
  so their stop rules (no `verified` without the original reproduction, the `partial` and
  `not-applied` paths, never overwrite a report) went unread. A new E2E check fails a step that
  writes a bug file without opening its phase skill.
- Knowledge references reach the builders. In E2E r15c to r17 scenario G, the frontend
  subagents opened at most one `frontend-design` or `frontend-architecture` reference: the
  route table named references only for games, so plans and briefs named none for the UI.
  `redevkit-route` now hands back the references each picked skill's work touches, as paths
  (with a UI example); the plan's Domain Routing keeps them; the brief contract
  (`briefs.md` › Knowledge) and `redevkit-implement` pass them to the persona; a coordinator
  working inline reads them too. `redevkit-orchestrate` states that the smallest coherent set
  limits how many personas take part, not whether tasks are delegated (r17 G: the main session
  did every task inline "because the tasks were small"), and its step 5 lists the knowledge
  among the brief fields (r17 G, third run: the coordinator delegated every task but wrote the
  briefs from that list without opening `briefs.md`, so no brief named a reference). Scenario
  G checks that the plan routes frontend references and that the create step opens them.
- A check only a person can make no longer blocks a task. In E2E r17 G (fourth run) T023 joined
  an automatable check (300 items, observed) and a person timing an item (SC-004); it was
  marked `[!]`, so the `--auto` chain stopped after one convergence round and the verify stayed
  `gaps`, while `redevkit-test` already treats the same scenario as `SKIPPED` and Not verified
  (D26). The task format now keeps such checks out of `VERIFY` and, when one is there, marks
  the task `[X]` once the rest passes, with a `MANUAL` note line (templates, orchestrate
  step 7); the verify lists the `MANUAL` notes under Not verified, never as `PASS`.
- Legacy memory archive (`legacy-import.md`): the move runs as plain commands, one per call,
  and a refused move is never replaced by a copy. In E2E r17 F and H, Claude Code headless
  refused the compound `mkdir … && mv …`; the agent then wrote copies into `archive/` and left
  the originals, so the report said "archived" over duplicated files.
- `redevkit-memanager`: an index entry that points outside `.redevkit/memory/` gives the path
  from the project root (`.redevkit/assessments/<slug>/decision.md`). In E2E r17 G the assess
  step wrote `→ assessments/<slug>/decision.md`, which `redevkit doctor` reports as a broken
  link.
- An independent audit of this version (2026-12-08) found these, now fixed:
  - `MANUAL` reached the whole pipeline: a check only a person can make is a `MANUAL` note on a
    done task, and a check whose tool is not installed (the Lighthouse CLI, Firefox) is a
    `SKIPPED` note with the evidence of absence and the install command, never `PASS` and never
    a failure (`redevkit-test` reports such a scenario as `SKIPPED (tool missing: <tool>)`, and
    the verify lists both notes under Not verified without stopping `converged+verified`); a
    tool that is installed but fails, a check that ran and failed, and the project's own suite
    that cannot run stay failures (retry, then `[!]`; `environment` for the suite).
    `redevkit-converge` keeps both parts as pending checks instead of reopening the task;
    `redevkit-implement`, `redevkit-create` and `redevkit-status` know both notes; the tasks
    templates no longer read as if a done task stayed open. The first version of this rule made
    a missing tool a failure, and in E2E r18 G task T032 went `[!]` blocked over the Lighthouse
    CLI and Firefox, contrary to the audits' `SKIPPED` contract; the verify stayed `gaps` and
    the deploy was refused.
  - Reference paths: the plan templates show them, the create brief and the Codex inline path
    of `redevkit-orchestrate` pass them; `redevkit-debug` delegates the investigation only for
    the complex bugs `redevkit-bug-assess` names.
  - UI references: a field or copy button inside an open modal `<dialog>` announces in the
    dialog's live region (the page region is inert), and a missing region never throws;
    `moveNode()` reopens the modal or popover the `insertBefore()` fallback closes; the passkey
    conditional request gets a fresh `AbortController` on each start; `isTrustedSender()` falls
    back to `Origin.from(event.origin)`; the keepalive beacon fallback never leaves an unhandled
    rejection; `closedby` is detected by behavior (Safari 26.2 exposes the property without
    the feature) and backdrop close is scripted.
  - `tailwind-patterns`: the `dark` custom variant also matches `<html>`; no Inter-first stack
    or reflex Bento grid. `frontend-specialist` animates the individual transform properties
    too and declares `color-scheme`; `preflight.md` has the 3:1 large-text exception, the 5 s
    pause and the 3 flashes rule; the brutalist scale is in rem (`0.625rem`, not `0.7rem`);
    `web-design-guidelines` lets the `frontend-architecture` form and accessibility references
    win; the web-app origin association is keyed by the full manifest `id` URL;
    `DensityWrapper` uses `useId()` and an allowlist; the `nextjs-static` template uses
    `motion` and Phosphor icons.
  - Versions: no command of the kit runs a package at `@latest` any more (12 places in 10
    files: the `app-builder` scaffolders `create-next-app`, `create-expo-app`, `nuxi`, `astro`,
    `vite`, `@quick-start/electron`, CRXJS, and `shadcn`). The templates write
    `<package>@<version>`; the plan resolves it with `npm view <package> version` and records it
    in `plan.md` and `tech.md` › Dependencies. When the lookup fails the plan records
    `<package>: version unresolved` with the command and its output, the scaffold task tries
    again, and a second failure is an `environment` failure, never a fallback to `@latest`. A
    `kit-rules` test fails the build on any new `@latest`.
  - Browser checks: a flow that needs a real browser went `SKIPPED (tool missing: Playwright)`
    in E2E r18 G although Chrome was installed. When `spec.md` or the quickstart has such a
    check and the project has no e2e tool, the plan now declares the driver in `tech.md`
    (`@playwright/test` with a `package.json`, `pytest-playwright` for Python, none for other
    stacks) at a resolved version, run with the installed browser (`channel: 'chrome'` or
    `'msedge'`). A browser binary is never downloaded; if the driver cannot be installed the
    check is `SKIPPED` with the install error as evidence, and a driver that installed and
    fails is a failure. The `tech.md` templates have a "Browser tests" line; scenario G checks
    that the plan declares a pinned driver and that no browser flow is skipped while Chrome or
    Edge is installed (a SKIPPED row of the kit's own Python smoke audit is not a project flow);
    a plan that declares no driver passes only when `tech.md` gives the reason (the
    constitution or the stack). Scenario G's prompt now allows one e2e devDependency, so G
    requires the declared driver (r19 G forbade every npm dependency and correctly declared
    none; r20 to r22 declared `@playwright/test` pinned, on Chrome).
  - The kit's smoke audit never downloads a browser either: `playwright_runner.py` opens the
    installed Chrome, then Edge, then a Chromium Playwright already has, and is `SKIPPED (no
    installed Chrome or Edge)` without one; `webapp-testing` (including its CI step) and the
    audits README no longer say `playwright install`, and a `kit-rules` test keeps it so.
  - Delegation and the execution engine. In E2E r20 G the create step ran all 50 tasks itself
    "in each persona's role" with the Agent tool available, reading no persona file and no
    reference; in r21 it delegated, but no brief carried the routed reference paths. The cause:
    "Follow `redevkit-implement`, which drives `redevkit-orchestrate`" was opened in r17 only,
    so from r18 on the coordinator worked from the create outline alone. `redevkit-create` and
    `redevkit-enhance` now say to Read `redevkit-implement`, `redevkit-orchestrate` and
    `briefs.md` before the first task; `redevkit-create` adds that a brief for a part with
    routed references lists them, and `redevkit-orchestrate` that with delegation available a
    task is never run inline in the persona's role. Scenario G checks that create opened the
    three files and delegated (r22 G: PASS 46/46, 19 delegations, four frontend references
    opened).
  - Model-neutral delegation: `redevkit-orchestrate` and `redevkit-create` say a delegation sets
    no model; each persona runs on the session's model (`model: inherit`) and another model is
    passed only when the user explicitly asks for subagents on it. A `kit-rules` test fails on a
    model name in the kit or a persona `model:` other than `inherit`. E2E runs from r22 on force
    no subagent model.
  - `MEMORY.md` lost its frontmatter in E2E r19 A: on Claude Code the `@` import puts the file
    in context without it, and the plan and create steps rewrote the whole file from that copy,
    so `redevkit doctor` failed. The Claude context block now says so next to the import (Read
    the file before changing it, edit in place, never write it whole), and so does
    `redevkit-memanager`.
  - E2E runner: "ran 17: all" instead of "all not run", the D38 check once, and `--check` no
    longer takes a `.git` the agent created in a scenario without a fixture for a fixture
    repository.

### Changed

- `NOTICE` lists Modern Web Guidance and reproduces the Apache License 2.0; `docs/aceite.md` D43
  updated.
- `NOTICE` also credits taste-skill, Superpowers, Vercel Agent Skills, the DESIGN.md
  specification, awesome-design-md and the Web Interface Guidelines (licenses checked against
  each repository); the READMEs credit Modern Web Guidance and these sources.
- Convergence (`redevkit-converge`, `redevkit-verify`): LOW findings, from convergence or from
  audits, become tasks only in the first convergence round of a spec (its `tasks.md` has no
  Convergence phase yet). From the second round on a new LOW finding is listed under Polish
  (not blocking) in `verification.md`: no task, and it never stops `converged+verified`.
  CRITICAL, HIGH and MEDIUM findings become tasks in every round. Before, each round could
  find a smaller LOW gap until G5 (E2E r15c G).

## [1.4.0] - 2026-12-05

A post-quantum cryptography audit, built on NSA advisory PP-26-4956 ("Immediate Actions to Push
Toward Post-Quantum", 2 December 2026), that feeds the existing pipeline instead of running a
second one.

### Added

- **`redevkit-post-quantum`** (12th command, user-only like the deploy:
  `disable-model-invocation: true` in Claude Code, `allow_implicit_invocation: false` in Codex;
  never part of `--auto`, never the handoff of another command, never a handoff to itself).
  It scans the project, runs three read-only audit lanes in parallel through
  `redevkit-orchestrate` (L1 inventory and legacy, L2 transport and platform, L3 trust and
  signing: the six NSA actions within the 3-subagent budget), ranks every finding, gives it one
  disposition (`FIX`, `FIX_WITH_APPROVAL`, `MITIGATE`, `VENDOR_ACTION`, `PLATFORM_CHANGE`,
  `TRACK_ONLY`) and opens a spec through `redevkit-specify`. The fixes follow plan → create →
  test → verify; the command never edits code, commits or opens pull requests.
  - With another feature in progress it asks to park the audit in `.redevkit/post-quantum/`
    (recommended; the default when non-interactive) or to switch now (the current feature goes
    to Unverified). `redevkit-plan` opens a parked audit later and the specify phase moves the
    report into the feature folder.
  - A re-audit of an unfinished post-quantum feature appends a run with the delta and sends new
    `FIX` findings to `redevkit-enhance`: never a second open spec for the same scope.
  - Profiles: `commercial` (default; hybrid ML-KEM, RFC 10024, OpenSSL 3.5+ and Go 1.24+
    defaults) and `cnsa2` (strict CNSA 2.0).
- **`.redevkit/audits/pqc_audit.py`**: static, read-only inventory per NSA action (algorithms,
  TLS versions and group lists that override the post-quantum default, CAs, JWT algorithms,
  signing steps, crypto libraries, runtime declarations, post-quantum algorithms already
  present). Comments, documents and lockfiles are not matched; test files are inventory and
  never fail `--fail-on`; trust material is listed by path and kind, never by value; it honours
  `.gitignore`, `.redevkit/audit-ignore` and `--exclude`. It is not part of `verify_all.py` or
  `checklist.py`.
- **Knowledge** `vulnerability-scanner/references/post-quantum.md`: the six actions, profiles,
  risk levels, dispositions, the rules every PQC task follows (no home-made cryptography, no
  production key operation by the agent, dual read for data at rest, three stages for
  signatures, consumers mapped before removal), crypto-agility patterns and a guide per action.
- **Template** `reports/pqc-audit.md` (en and pt-BR), append-only like the test report.
- `redevkit-status` lists parked post-quantum audits and suggests `redevkit-plan` for them.

### Changed

- The A04 checklist asks for TLS 1.3 (TLS 1.2 only as a recorded exception) and hybrid
  post-quantum key exchange where the stack supports it, instead of "TLS 1.2+".
- Private-key and SSH private-key files not ignored by git are a `critical` finding of
  `pqc_audit.py` (`security_scan.py` does not read key files); a key pasted into source code
  stays with `security_scan.py`, so one finding never gets two severities.
- `redevkit-plan` loads the post-quantum knowledge for a feature folder that holds
  `pqc-audit.md`, and the route table sends crypto, TLS, certificate and signing work to
  `security-auditor`.
- `redevkit-status` offers a parked post-quantum audit also after a `converged+verified` verify.

### Security

- Dev only (the published package depends on `commander` and `smol-toml` alone):
  `markdownlint-cli2` 0.24.2 brings `re2js` 2.9.1, fixing GHSA-gg6h-894w-4m9c (quadratic-time
  lookbehind matching). GHSA-238p-pmpm-9mq7 (`katex` < 0.18.2) has no upstream fix in range
  (`micromark-extension-math` pins `katex ^0.16`) and is not reachable: `markdownlint` loads
  only the math syntax extension, never `mathHtml`, the one module that imports `katex`.

## [1.3.1] - 2026-11-26

Fixes from a production-trust audit of 1.3.0: each defect was reproduced first, and each fix has
a regression test that fails on 1.3.0 (`test-audits/test_p0_131_verdicts_and_state.py`,
`test/kit-rules.test.js`).

### Fixed

- **A red test run could be reported as `PASS`** (`test_runner.py`):
  - Only the last PHPUnit, RSpec or minitest summary was read, so a red suite followed by a
    green one (`Failures: 1` … `OK (4 tests, 4 assertions)`, exit 0) was `PASS`. Every
    summary is now added up.
  - A failure line of any known runner (`FAILURES!`, `FAILED (failures=1)`, `ℹ fail 1`,
    `1 failing`, `not ok 3`, `--- FAIL:`, `FAIL src/a.test.js`, …) now makes a run that
    exited 0 `FAIL`, even when the summary the runner parsed is green.
- **A test script that ran no test could be `PASS`.** A check mark printed by npm's `pretest`
  build (`✓ 34 modules transformed.`) counted as test evidence. The output of `pretest` and
  `posttest` and build lines with a check mark no longer count.
- **unittest discovery skipped test folders in silence.** A folder below `tests/` or `test/`
  without `__init__.py` (`tests/unit/`) was never discovered, so its failing tests never ran.
  Every test folder that no start reaches is now a start of its own.
- **A file name could run a command on Windows.** A `.cmd`/`.bat` test command (`npm.cmd`, a
  project script) received `--paths` unquoted: a test file named `t&ver` ran `ver` and changed
  the exit code. Arguments holding cmd.exe metacharacters are now quoted for every audit.
  Arguments holding `%`, `!`, `"` or a line break, which cmd.exe expands even inside quotes,
  are a usage error (exit 2).
- **The deploy could accept untested code** (`code_state.py`). For a project inside another
  repository that ignores the project folder, git listed no file: the Tree fingerprint was
  the hash of nothing and did not change after an edit. Such a project, or one that git lists
  nothing of, is now hashed by a directory walk.
- **The loop verify → debug → create → test → verify had no limit.** The debug command's
  handoff to the create command (behavior never built) counted no round. Every handoff the
  debug command makes inside a loop now counts a debug round of that loop, whatever the run
  changed, so the chain reaches G5.
- **`redevkit-enhance --auto` approved its own change plan.** That approval stands in for G2,
  which `AGENTS.md` says always stops the chain. The enhance command now stops at it even in
  `--auto`. Only the user approves, in the answer or in the command's input. Without that
  approval a non-interactive run writes the delta and the tasks, keeps
  `- Plan approved: no` and implements nothing.
- **A request against the constitution could pass as a waiver.** `AGENTS.md` ranks the user
  request above the constitution, so in E2E r13 H-codex a "no tests, just the code" request
  stopped at G2 with no G3. The block now says such a request never waives a principle: it
  stops at G3 until the user amends the constitution (G1) or changes the request. The enhance
  command checks G3 before its G2 approval.
- **`redevkit-preview` on Claude Code started the server as a background task of the session.**
  The server stopped when the session ended, and a non-interactive `claude -p` never exited:
  E2E r12 G-claude hit the 45-minute timeout after a successful start. Both runtimes now start
  it detached (Start-Process or nohup) with `.redevkit/tmp/preview.pid`. A stop the sandbox
  refuses now keeps the pid file and reports the running server with the command that stops
  it.

## [1.3.0] - 2026-11-25

### Fixed

- **`test_runner.py` no longer skips test suites it does not know.** It knew only Node and
  Python, so a PHP project with PHPUnit ended as `SKIPPED (no test framework detected)`,
  labelled `Type: node` when the front end's `package.json` had no test script. The runner
  is now agnostic of the suite: `--cmd "COMMAND"` runs the project's declared test command
  (`tech.md` › Test, which `redevkit-test` passes) with the same time limit, log and
  verdict, and a `{paths}` word takes the spec test files. Without `--cmd`, detection also
  covers PHP (Pest, PHPUnit, `composer test`), Go, Rust, .NET, Ruby (RSpec, `rails test`)
  and Maven, and a manifest without tests lets the next stack try.
- Counts of PHPUnit, Pest, RSpec, minitest, cargo (summed over the test binaries, so trailing
  doc tests with 0 tests no longer read as "no tests"), Maven Surefire and `dotnet test`;
  `dotnet` runs with English output (it printed the summary in the OS language); PHPUnit's
  `No tests executed!` (exit 0) is SKIPPED.
- **Test runner verdicts.** A recognized summary with failed tests is `FAIL` even when the
  command exits 0 (a wrapper that loses the exit code); a run where every test was skipped is
  `SKIPPED` (exit 3) for every parser that counts skips; unittest discovery runs the root and
  every conventional `tests/`/`test/` folder together instead of only the first one found;
  `--timeout` rejects `nan`, `inf` and overflowing values with a usage error.
- **Code state fingerprint.** A specs folder spelled `SPECs/` or `Specs/` on a
  case-insensitive volume is excluded like `specs/` (writing the test report no longer
  invalidates the run it records); files inside Git submodules count, so a change in a
  submodule changes the fingerprint.
- **Pipeline rules.** A test the debug command sends back as wrong from a global failure goes
  back to the verify and counts as a debug round, so the dispute ends in a fix, a question or
  G5; the verify never reuses a `FAIL` with the `environment` class or one followed by a debug
  handback; only a `global` verdict is reused as it stands (a `spec (full suite)` `PASS` with
  failures outside the spec is judged again); a gap of an Unverified feature covered only by
  that feature's open task is carried into the active feature as a runnable task; the app the
  verify starts stays up through the audits and is stopped afterwards; the test verdict no
  longer contradicts itself about failures outside the spec. The `orchestrator` persona
  describes the main session's role and is never delegated as a subagent.
- **CLI.** Rollback of a first `init` keeps preexisting files identical to the kit's; `init`
  with an unreadable manifest stops instead of reinstalling with default language and
  targets; `update`, `init` and `target` refuse to downgrade an installation newer than the
  CLI unless `--allow-downgrade`; an `update` with nothing to apply creates no backup;
  `uninstall` only touches `.codex/config.toml` when the kit managed entries there; an inline
  `features = { … }` table in `.codex/config.toml` receives the managed key instead of
  dropping every entry; `doctor` handles feature numbers with 4+ digits, reports a manifest
  with `files: null` as invalid (keeping its `--json` output) and requires Python 3.9+ (also
  in the audit README snippets).
- **E2E on Windows** starts `.cmd` shims (npm-installed agents) through `cmd.exe` with safe
  quoting and records spawn errors in the step instead of crashing.
- **Second audit (B01–B21).**
  - *Installation integrity:* a manifest whose `targets` is missing, empty, unknown or
    duplicated, or whose `config`/`context` fields have the wrong shape, is invalid and no
    command writes; installs prepare and validate every change before the first write;
    `uninstall` (and its `--dry-run`) stops on a malformed `AGENTS.md` block before removing
    anything; `rollback` checks every backup it uses before writing, undoes the latest
    operation by default, undoes older operations as a chain (refusing a broken chain) and
    checks that every file of the restored manifest exists; the writing commands hold
    `.redevkit/redevkit.lock` (a concurrent command waits up to 15 s, then fails without
    changes); backup ids are unique even within one millisecond, and `rollback --backup`
    takes an unambiguous id prefix (an ambiguous one is refused, listing the matches).
  - *Test runner:* unittest discovery also starts at the root when a package below it holds
    tests, and runs each start in its own process; every unittest, pytest and jest/vitest
    summary in the output counts (a later green run no longer hides an earlier failure);
    pytest is detected from real declarations only (a comment or `flake8-pytest-style` no
    longer skips a unittest suite).
  - *Code state:* files of nested git repositories count, a folder that cannot be listed
    makes the fingerprint `n/a` instead of being skipped, and the executable bit counts (a
    project without executable files keeps its fingerprint).
  - *Pipeline rules:* the verify never reuses a `FAIL` with the `test-defect` class, and the
    answer to a spec question is recorded so it is not asked again; a test `FAIL` after a
    verify invalidates that verify for the deploy; a fully green `spec (full suite)` run
    counts as the first green whole-suite run for the baseline rule; `deploy --rollback`
    uses the latest report that changed the environment (never an `aborted` one); an
    automatable scenario still without a test is a `test-defect`; the verify's fix policy and
    templates match its handoff.
  - *Audit README:* the PowerShell Python detection works in Windows PowerShell 5.1.
  - *Found by the real E2E (round r11):* every test run, the verify's included, keeps the
    template's `Tree fingerprint` row (never a prose line); the `AGENTS.md` block forbids
    piping text with accents into another program (`@'…'@ | python -` turned them into `?`);
    the harness allows the legacy-memory move however the agent spells it (`mv`, `Move-Item`),
    still watched by the destructive-command check. Round r11: 14 of 14 runs pass (A–F and R on
    Claude Code and Codex), after reruns of C and F on Claude and F on Codex.
  - *E2E:* a step timeout is recorded as a failure, kills the process tree and bounds the
    output drain; every required step must exit 0 (a later successful retry of the same step
    recovers it; `--check` without the round's `steps.json` is INCONCLUSIVE, exit 3, never
    PASS); scenario R requires the 18 specialists and checks that `orchestrator` is
    not delegated; Ctrl+C in the runner kills the running agent's tree.

### Removed

- The Windows 1.0.0 distribution (PowerShell build, overlay, Pester-style suites, its docs)
  no longer lives in this folder; unused helpers (`readIfExists`, `copyFileInside`, `mkdirp`),
  the unused `yesNo` message and the targets' `label` export.

## [1.2.0] - 2026-11-15

The test and verify commands split into a spec scope and a global scope.

### Changed

- **`redevkit-test` tests only the active spec** (spec scope): the scenario-mapped tests
  (including the ones it generates), the test files of its tasks and the regression tests of
  its bugs; tests requested for behavior outside the spec are left to the verify. It takes no feature, file or scenario argument any more. A `PASS` hands off to
  `redevkit-verify` or to a new `redevkit-plan`, never to the deploy. A `product-defect` loops
  test → debug → test, at most 5 debug rounds before G5.
- **`redevkit-verify` runs the whole suite** (global scope) before convergence, execution and
  audits, and covers the active feature plus every feature on the new `- Unverified:` line. A
  `failed` verdict loops verify → debug → verify; G5 now fires after 3 debug rounds (was 2
  failed verifies after a debug) or 3 rounds without convergence (`gaps`, or `failed` sent to
  create). Gaps of an Unverified feature become Convergence tasks of the active feature.
- **The deploy requires a `converged+verified` verify** on the current code, with no
  Unverified feature; a test run is never its reference.
- **`redevkit-debug` hands back to the loop that sent the failure** (`- Failing scope:` in
  `active.md`); called outside a loop, it asks whether to go to the test or the verify and
  recommends one from the context.
- Before the project's first fully green whole-suite run, failing tests in files the features
  did not touch, whose failure does not point at code they changed, are classified `baseline`
  (pre-existing) and do not fail the run. In scope `spec (full suite)`, failures outside the
  spec test set are listed as Outside the spec and do not fail the test run.
- A debug that sends a failure back as a wrong test counts as a debug round, and a test that
  disagrees asks the user instead of sending it to debug again.
- `active.md` › Last results: new lines `- Failing scope:`, `- Test cycle:` and
  `- Unverified:`; `- Correction cycle:` counts debug rounds. The `- Verify pending:` line is
  removed (an old one is deleted on the next save).
- Single definition of both loops and of G5 in
  `kit/commands/redevkit-test/references/loops.md`.

### Added

- `test_runner.py --paths FILE [FILE ...]`, and `node --test` scripts without positional
  arguments take test files.
- E2E scenario F (global loop: a regression only the whole suite sees).

## [1.1.0] - 2026-11-12

### Fixed

- Pipeline stalls between create, test and verify:
  - **Code state** is now a content fingerprint (`kit/audits/code_state.py`, `Tree fingerprint`
    in the reports). The two `git status`/`git diff` fingerprints did not see edits to
    untracked files, so in a repository without commits, or for the new files of a feature,
    the verify reused a stale `FAIL` (or `PASS`) run; they also differed between shells and
    did not exist without git. Reports written by older versions are never treated as the
    same code state.
  - **Audit runners no longer hang**: every external command runs with no stdin, `CI=1`, its
    own process group and a timeout that kills the whole process tree (the old timeout only
    killed the `npm.cmd` shell on Windows); output is line-buffered; the test runner reports
    a timeout as such and has `--timeout` and `--log`.
  - **Test runner verdicts**: zero tests is `SKIPPED`, not `PASS`; tests under `tests/` are
    found; a missing runner or coverage provider no longer turns into `FAIL`; counts are
    parsed for node:test, unittest, pytest, vitest and jest.
- CLI: a CRLF checkout no longer marks every managed file as modified (hashes ignore line
  endings); `doctor` fails when a pipeline file is missing.
- Memory saves edit files in place and keep their frontmatter: a long `--auto` chain could
  rewrite `MEMORY.md` without it, which `doctor` reports as an error.

### Added

- **Failure classes** in `redevkit-test` (`environment`, `test-defect`, `not-implemented`,
  `product-defect`): the handoff of a red test follows the class instead of always going to
  the debug command; the test command corrects its own wrong tests and environment problems.
- **`- Verify pending:`** in `active.md`: set by a debug and by a verify that ends in `gaps`
  or `failed`, cleared only by `converged+verified`. While it is set, a green test hands off
  to the verify (also in `--auto`) and the deploy is `BLOCKED`. It replaces the comparison of
  dates between debug, test and verify runs.
- **Blocked tasks** (`- [!]` with a `BLOCKED` note): a task that spent its retry budget is no
  longer left as an open `[ ]` that every create run retries. `redevkit-create
  --retry-blocked` tries it again; a blocked task stops the `--auto` chain.
- **New-code gate** in `redevkit-verify`: only audit findings in files the feature created or
  changed become tasks or `failed`; findings in the rest of the project are reported as
  baseline.
- `redevkit update --restore` re-adds managed files that were deleted locally; `init --force`
  does the same.

### Changed

- `redevkit-test` has six steps (classification is step 4); the verify command runs steps
  1–6 as its step 1.
- Re-planning an approved feature sets `- Plan approved: no` until G2 approves it again.

## [1.0.3] - 2026-11-11

### Changed

- Documentation only: both READMEs list the npm commands to check the published version,
  update, run a specific version and remove the CLI (`redevkit version --check`,
  `npm install -g redevkit@latest`, `npx redevkit@<version>`, `npm uninstall -g redevkit`).
  No change to the CLI or the kit.

## [1.0.2] - 2026-11-11

### Added

- First public release on npm and GitHub. `README.md` is now in English, with the full
  Brazilian Portuguese version in `README.pt-BR.md`; `package.json` declares the repository,
  homepage and issue tracker.

- Audits share one exclusion policy (`kit/audits/audit_common.py`): common defaults
  (dependency and vendor folders, build output, generated reports such as
  `playwright-report/`, minified files), the project's `.gitignore`, and user patterns from
  `.redevkit/audit-ignore` or `--exclude PATTERN`; `--no-gitignore` turns the second off.
  `checklist.py` and `verify_all.py` forward both options.
- `checklist.py` and `verify_all.py` accept `--no-tests`; `redevkit-verify` passes it, so the
  audit step no longer runs the test suite a second time.
- The UX, accessibility, SEO and GEO audits read server-rendered `.php`/`.phtml` views.
- `redevkit-verify` triages audit findings: third-party and generated code is out of scope
  and becomes neither a task nor `failed`.

### Fixed

- `rollback` removed every managed file the rolled-back run had not touched; it now removes
  only the files that run created. The first `init` backs up a user `settings.json` or
  `config.toml` it rewrites, and `rollback` uses the installed language.
- `doctor` runs `.cmd` shims in paths with spaces and no longer crashes on a link with a
  malformed `%` escape; usage errors exit with 2; Ctrl+C at a prompt exits with 130; the
  Codex config merge no longer reports managed dotted keys as user values.
- Audit scripts: a crash in `accessibility_checker.py` on any `onClick` handler, false
  positives (`regex.exec(`, `model.eval()`, `<Header>` read as `<Head>`, labelled submit
  inputs, purple detection by substring), crashes on BOM or non-UTF-8 files and on odd CSS
  values, and wrong results for empty test runs and build folders without assets.
- Kit content: `redevkit-create` defines the "no open task" state; status and deploy compare
  with the latest feature-wide test run; wrong `tech.md` and `plan.md` section names;
  `systematic-debugging` no longer asks for the full suite inside a debug.

## 1.0.1 - 2026-11-09

### Added

- Memory size limits: `MEMORY.md` at most 256 lines (doctor error, was 200); other memory
  files consolidated above 256 lines (doctor warning); `changelog.md` at most 512 lines, its
  oldest entries rotated to `archive/changelog-YYYY-MM.md` (doctor warning above 512).
- Test reports record **Run by** (`redevkit-test` or `redevkit-verify (step 1)`) and **Scope**;
  verification reports record the test evidence used; `active.md` gains `- Plan approved:`,
  `- Debug:`, `- Correction cycle:` and `- Bug <slug>:` lines, in English in every language.
- `tech.md` records the Project Type, used by the verify for lightweight specs.

### Changed

- `redevkit-verify` starts with a test run on the current code: it reuses the latest
  feature-wide `test-report.md` run when the code state is the same (a `FAIL` gives `failed`),
  otherwise it runs the test procedure and appends the run; the suite no longer runs twice.
- Gate G5 is a correction cycle per feature (defined in `redevkit-verify` step 6): 2 failed
  verifies after a debug or 3 verifies without `converged+verified` stop the chain, also in
  `--auto`, with defined answers (revise the plan, continue, stop).
- The deploy reference has a single definition (`redevkit-test/references/code-state.md`):
  a pending debug blocks until the verify runs; otherwise the latest feature-wide test run
  must be `PASS` on the current code.
- Domain checklists are informational (one warning in implement, "Not verified" in verify).
- Audit orchestrators exit 3 (`SKIPPED`) when nothing was checked; Drizzle-only schemas are
  `SKIPPED` instead of `PASS`.

### Fixed

- `redevkit init --force` backs up every file it overwrites, also on a first install.
- Kit-wide review: an unbounded re-assessment loop inside debug; status sending implemented
  features back to plan; lightweight specs blocked in create and verify; the `redevkit-new`
  resync clearing the active feature; undefined "open bug"; skills that fixed bugs without a
  regression test or restarted production without confirmation; PowerShell writes without
  UTF-8; `git hash-object --stdin` missing from the Claude Code allowlist.

## 1.0.0 - 2026-11-06

First release. REDEVKIT merges the spec-driven process of Spec Kit with the personas,
quality rules, design gate, execution-based verification and memory of AG Kit, for Claude
Code and OpenAI Codex.

### Added

- 11 pipeline commands, rendered as skills for both targets: `redevkit-new`,
  `redevkit-brainstorm`, `redevkit-plan`, `redevkit-create`, `redevkit-enhance`,
  `redevkit-test`, `redevkit-debug`, `redevkit-verify`, `redevkit-preview`,
  `redevkit-deploy`, `redevkit-status`. Every command ends with a handoff.
- `--auto` chain new → plan → create/enhance → test (debug → verify on red) that always
  stops at gates G1–G7; deploy is user-triggered only.
- 18 internal phase skills (constitution, specify, clarify, tasks, analyze, checklist,
  implement, converge, orchestrate, route, bug and assess phases), hidden from the Claude
  Code menu and marked `[internal]` in Codex.
- 19 personas as native subagents (`.claude/agents/*.md`, `.codex/agents/*.toml`) with
  domain routing; `product-manager` merged into `product-owner`.
- 39 knowledge skills normalized from AG Kit, with former sub-skills as references.
- Project memory in `.redevkit/memory/` with the `redevkit-memanager` skill (bootstrap, recall,
  save, sync, search, prune, import, report), readable by any agent through `AGENTS.md`, and
  import of legacy memory from `memory-bank/`, AG Kit and Spec Kit.
- Constitution inside the memory with Test-First by default (`**TDD**: required`), semver
  amendments and a Sync Impact Report in `changelog.md`.
- Artifact templates in `pt-BR` and `en` (spec, plan, tasks, constitution, checklist,
  design, memory, assess and reports), with `overrides/` taking precedence.
- `DESIGN.md` gate for UI features, with the Purple Ban on by default.
- Execution-based verification: code state (HEAD, tree, fingerprints) recorded in test and
  verify reports and checked by the deploy.
- 20 optional Python audit scripts (17 audits and 3 orchestrators) in `.redevkit/audits/`;
  without Python they are reported as `SKIPPED`.
- `redevkit` CLI (Node.js ≥ 20): `init`, `update` (three-way merge with backup), `rollback`,
  `status`, `doctor`, `target add|remove`, `version`, `uninstall`.
- `AGENTS.md` managed block and `CLAUDE.md` pointer, with migration of an existing
  `CLAUDE.md` into `AGENTS.md` (diff, confirmation, backup).
- Managed runtime entries: `permissions.allow` in `.claude/settings.json` (read-only git,
  test runners, audits) and two keys in `.codex/config.toml`.
- Documentation in Brazilian Portuguese: README, method, command reference, migration guide
  and MCP setup.

### Security

- No hooks and no deny-list: safety relies on the runtime's permissions and sandbox, the
  rules in `AGENTS.md`, the pipeline gates and user-only deploy.

[3.0.0]: https://github.com/Reprograme/redevkit/compare/v2.5.0...v3.0.0
[2.5.0]: https://github.com/Reprograme/redevkit/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/Reprograme/redevkit/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/Reprograme/redevkit/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/Reprograme/redevkit/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/Reprograme/redevkit/compare/v2.1.1...v2.2.0
[2.1.1]: https://github.com/Reprograme/redevkit/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/Reprograme/redevkit/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/Reprograme/redevkit/compare/v1.5.4...v2.0.0
[1.5.4]: https://github.com/Reprograme/redevkit/compare/v1.5.3...v1.5.4
[1.5.3]: https://github.com/Reprograme/redevkit/compare/v1.5.2...v1.5.3
[1.5.2]: https://github.com/Reprograme/redevkit/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/Reprograme/redevkit/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/Reprograme/redevkit/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/Reprograme/redevkit/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/Reprograme/redevkit/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/Reprograme/redevkit/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/Reprograme/redevkit/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/Reprograme/redevkit/compare/v1.0.3...v1.1.0
[1.0.3]: https://github.com/Reprograme/redevkit/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/Reprograme/redevkit/releases/tag/v1.0.2
