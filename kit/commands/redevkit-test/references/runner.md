# Test Runner Mechanics

Step 3 of `redevkit-test` (Run the tests), in both `spec` and `global` scopes. Every run needs it:
read it once, in the same message as the memory files (inside `redevkit-verify`, together with the
`SKILL.md` of the test command), never again in the same run.

Every run is non-interactive and bounded:

- Never start watch mode or a command that waits for input. Use the one-shot form
  (`vitest run`, `jest --ci`). The audit runner also sets `CI=1`; without it, never write the
  variable before the command: use the tool's own option.
- A suite can take minutes: give the shell call a timeout above the expected duration{{#claude}}
  (the Bash tool accepts up to 600000 ms){{/claude}}, or run it in the background and wait for
  it to finish. Never leave a suite running while you go on.
- Keep the full output in `.redevkit/tmp/test-output.log` (create the folder when missing; git
  ignores it) and read the failing tests from the end of it.

## 1. Detect Python

Detect a Python interpreter as `.redevkit/audits/interpreter.md` describes (try `python`, then
`py -3` on Windows, then `python3`; each validated by running `--version`). Reuse an
already-validated `<PY>` from earlier in the same session.

## 2. Run with `test_runner.py`

Python found → run `<PY> .redevkit/audits/test_runner.py . --log .redevkit/tmp/test-output.log`
from the project root. The runner drives any test suite: when `tech.md` › Dev environment
records the test command, pass it as `--cmd "<command>"` (a `{paths}` word in it marks where
test files go); otherwise the runner detects it. In scope `spec` add `--paths` followed by the
spec test set (no `--paths` when the set is empty). Add `--coverage` to collect coverage,
`--timeout SECONDS` when the suite needs more than 300 seconds.

- Exit `3` means SKIPPED, never PASS: fall back to item 3.
- Exit `2` with `invalid --cmd` says why the runner refused the command: a `<…>` label copied
  from a `Running:` line → run without `--cmd`, since the runner detects that command itself,
  and remove it from `tech.md`; `{paths}` inside another word (`--filter={paths}`; it must be a
  word of its own) → when the test tool also takes the files as separate words, run it again
  with `{paths}` alone; a command that needs a shell (`&&`, a pipe), or any other reason → run
  it as item 3 says.
- A `[TIMEOUT]` line is an `environment` failure (step 4): do not run the same command again
  unchanged.
- The runner prints `Scope: paths (N)`, or `Scope: full suite (reason)` when the test command
  cannot take files: then the report's Scope is `spec (full suite)`.
- A line `SKIPPED (<suite> suite found, but the detected test command does not name it: …)`
  (JSON `suites_not_run`) names a suite that did not run (also `the declared test command`, for
  browser tests), and `SKIPPED (N of the M files of --paths did not run: …)` (JSON
  `paths_not_run`) says that the command left files out: that `PASS` says nothing about them.
  Run each suite with its own command (`--cmd`) and its own `--log` file, and judge all the
  runs as one; for one with a folder, `pytest (backend/)`, give the runner that folder instead
  of `.`, without `--cmd` (`--paths` are then relative to it); a browser suite always needs its
  `--cmd`, also with a folder (`playwright (apps/web/)`: that folder with
  `--cmd "npm run <its e2e script>"`); one that cannot run is an `environment` failure (step 4).
  Only when the spec test set selects files may a suite that holds none of them stay out (each
  command gets only its own files): name it under **Not verified**, the verify runs it.
- A `FLAKY: N test(s)` line (JSON `tests_flaky`) does not change the verdict: name those tests
  in the report, never as plain green.
- A Playwright project with `dependencies` (a timing test that runs after the others) does not
  run when one of them fails. In scope `spec`, give its files a run of their own, after the
  others, with `--no-deps` in the `--cmd` of that run only
  (`npx --no-install playwright test --no-deps {paths}`), never in `tech.md`, and judge the two
  runs as one. In scope `global` one command runs everything: a test that did not run because
  its dependency failed is under **Not verified**, not a failure of its own.
- When `tech.md` has no test command, the runner detects it in every run and that is enough.
  Record the command it printed (`Running:`, with the bare executable name: `--cmd` takes a tool
  from the project's `node_modules/.bin`, `vendor/bin` or `.venv` first; a run without the runner
  must do the same) only when all of this holds; otherwise leave `tech.md` without one:
  - it was printed by a run without `--paths` (a run with it names this run's files or
    packages, not the suite);
  - it shows no `<…>` label, which stands for code the runner did not print: `--cmd` refuses it;
  - the run did not print that a suite was left out: with a recorded command the runner stops
    looking for the others and says nothing. A browser suite does not count here: `tech.md` has a
    line of its own for it, and its notice comes also with a recorded command. For a project
    with several suites, suggest to the user one project script that runs them all;
  - the tool takes test files as words of their own, and `{paths}` marks the place
    (`pytest {paths}`). Declared without it (`go test -v ./...`, `python -m unittest discover`),
    the command always runs the whole suite, while the detection can still select files.

## 3. Fallback without Python or runner

No Python, or the runner cannot drive this project → run the project test command from
`tech.md` › Dev environment, with the spec test set as file arguments when the command takes
them (otherwise the whole suite, Scope `spec (full suite)`). If `tech.md` has none, detect it
(`package.json` `scripts.test`, `pytest`, `vendor/bin/phpunit`, `go test -v ./...`,
`cargo test`, `dotnet test`, …; with several stacks, one command for each suite) and record it,
with `{paths}` where the tool takes test files; with several suites, record none. A `go test`
command without `-v` gets it, here and in `--cmd`: without it, a package whose tests were all
skipped prints `ok`.

The test command recorded in `tech.md` runs the whole suite: no test-name filters, skip or
ignore lists, path subsets, `|| true` or flags that turn failures into success (the spec scope
comes from `--paths` or `{paths}`, never from the recorded command). Never narrow it to get a
green run. A change to it is recorded in `changelog.md` with the reason; one that runs fewer
tests is the user's decision (ask; in `--auto` or a non-interactive run keep the current
command).

## 4. Capture evidence

Collect coverage when the tool provides it. Capture for each command: the command line, exit
code, duration, passed/failed/skipped counts and the message of each failing test.
