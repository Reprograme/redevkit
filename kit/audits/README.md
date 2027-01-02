# REDEVKIT audits

Optional, dependency-free Python audits installed in `.redevkit/audits/`. Skills and
commands run them to collect evidence for their reports. They never replace the project's
own build, test and lint commands; they add static checks on top of them.

Every script uses only the Python standard library (Playwright is an optional import; Semgrep,
Gitleaks and axe-core are [optional tools](#optional-tools-semgrep-gitleaks-and-axe-core)
that only add warnings and never fail an audit),
runs on Python 3.9 or newer, writes UTF-8 to stdout, never uses `shell=True`, resolves
executables in the absolute folders of `PATH` (for example `npm.cmd` on Windows; never in the
current directory, where Windows looks first: an `npm.cmd` or `git.cmd` of the audited project
does not replace the real one) and starts
its own Python sub-processes with `sys.executable`; the project's tests and linters use its
`.venv` or `venv` when there is one, or that of its repository (`backend/` of a monorepo). Output is line-buffered also when it goes to a
pipe, so every finished step is visible at once, and every external tool runs with a real
time limit and without access to the terminal (see
[External commands and time limits](#external-commands-and-time-limits)).

## Interpreter detection protocol

The protocol an agent follows (candidates, validation, the name to use, no Python) is in
[interpreter.md](interpreter.md), a short file of its own, so that no agent reads this README only
to find Python. The snippets below do the same for a script.

```bash
# POSIX shells (Git Bash included); `timeout` guards against a blocking stub
PY=""
for candidate in python "py -3" python3; do
  version=$(timeout 10 $candidate --version 2>/dev/null </dev/null) || continue
  case "$version" in
    "Python 3."*) minor=${version#Python 3.}; minor=${minor%%[!0-9]*} ;;
    *) continue ;;
  esac
  if [ -n "$minor" ] && [ "$minor" -ge 9 ]; then
    PY="$candidate"; break
  fi
done
```

On macOS without GNU `timeout`, drop the `timeout 10` prefix (there is no Store stub).

```powershell
# PowerShell: redirected output + timeout, so the Store stub cannot block
$PY = $null
foreach ($candidate in @('python', 'py -3', 'python3')) {
  $exe, $rest = $candidate -split ' '
  if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
  $out = [IO.Path]::GetTempFileName()  # a new file each time: sessions may detect at the same moment
  $argList = @(@($rest) + '--version' | Where-Object { $_ })
  $p = Start-Process -FilePath $exe -ArgumentList $argList -NoNewWindow -PassThru `
    -RedirectStandardOutput $out -RedirectStandardError "$out.err"
  $null = $p.Handle  # Windows PowerShell 5.1: without the handle ExitCode stays empty
  $ended = $p.WaitForExit(10000)
  if (-not $ended) { $p.Kill(); $null = $p.WaitForExit(2000) }  # the files are free once it is gone
  $version = Get-Content $out -Raw
  Remove-Item $out, "$out.err" -ErrorAction SilentlyContinue
  if ($ended -and $p.ExitCode -eq 0 -and $version -match '^Python 3\.(\d+)' -and [int]$Matches[1] -ge 9) {
    $PY = $candidate; break
  }
}
```

## How to run

Run from the project root. `<PY>` is the interpreter chosen above.

```bash
<PY> .redevkit/audits/checklist.py . --no-runtime          # fast suite
<PY> .redevkit/audits/verify_all.py . --no-runtime         # full suite, no running app
<PY> .redevkit/audits/verify_all.py . --url http://localhost:3000 --report .redevkit/tmp/verification.json
<PY> .redevkit/audits/verify_all.py . --no-runtime --no-tests --exclude "prototypes/"
<PY> .redevkit/audits/security_scan.py . --output summary  # one audit
<PY> .redevkit/audits/test_runner.py . --timeout 600 --log .redevkit/tmp/test-output.log
<PY> .redevkit/audits/test_runner.py . --cmd "php vendor/bin/phpunit {paths}" --paths tests/Unit/UserTest.php
<PY> .redevkit/audits/code_state.py .                        # code state of a test or verify run
```

Orchestrator options (identical in `checklist.py` and `verify_all.py`):

| Option | Effect |
| --- | --- |
| `project` | Project directory (default `.`) |
| `--url URL` | Running app URL for Lighthouse and Playwright; without it they are SKIPPED. It must be an `http://` or `https://` URL without quotes or white space, otherwise the orchestrator exits `2` |
| `--no-runtime` | Drop every URL-based runtime check (the only runtime flag) |
| `--no-tests` | Do not run the project's test suite: the test check (Test Runner, or Test Suite in `verify_all.py`) is `SKIPPED (test suite not run (--no-tests); ...)`. Use it when the suite already ran for the same code |
| `--exclude PATTERN` | Exclude paths in every audit that scans files (repeatable); see [Excluding paths](#excluding-paths) |
| `--no-gitignore` | Audits that scan files do not read `.gitignore` |
| `--stop-on-fail` | Stop after the first failed check; the checks that did not run are listed as `SKIPPED (not run: --stop-on-fail ...)` |
| `--report FILE` | Write a JSON report with commands, durations, output and status. A directory, or a path inside a file, is a usage error (exit `2`) before anything runs; the file of an earlier run at that path is removed before the suite starts (`[WARN] ... is of an earlier run and could not be removed` when it cannot; a symbolic link is left as it is); a report that cannot be written afterwards prints `[WARN] Report not written: ...` and the exit code stays the verdict of the suite |
| `--log FILE` | Write the complete output of every check to `FILE` as plain UTF-8 text, in the order of the suite: one `##` line per check (its line of the summary: status, category / name, reason), then its stdout and, after a `--- stderr` line, its stderr when there is any. A skipped check has its line only. The console shows the output of a failed check only (its last 1600 characters). Same path errors, same removal of the file of an earlier run and same warning (`[WARN] Log not written: ...`) as `--report`; the same file as `--report` is a usage error |

The orchestrators find the audits next to themselves (`Path(__file__).parent`), so they
work from any working directory. They forward `--exclude` and `--no-gitignore` only to
the audits that scan project files (every audit except `lint_runner.py`,
`test_runner.py`, `lighthouse_audit.py` and `playwright_runner.py`, which run external
tools with their own configuration). Before each check they print
`[RUN]  <check> (time limit Ns)`, so a long step is visible while it runs.

Checks that only read the project run side by side, up to `REDEVKIT_JOBS` at a time (environment
only; default: the CPU count, from 2 to 6; `1` runs them one by one, as `--stop-on-fail` does). The
linters, the test suite and the runtime checks run alone, each after every check listed before it, so
the output, the report and the exit code are those of a one-by-one run; the lines of a check that ran
beside others are printed together, in the order of the suite.

`test_runner.py` options:

| Option | Effect |
| --- | --- |
| `project` | Project directory (default `.`) |
| `--cmd "COMMAND"` | The project's test command (`tech.md` › Dev environment › Test), any test suite, instead of detection; the time limit, log and verdict stay the same. A `{paths}` word marks where `--paths` files go (removed without `--paths`; without the word the whole suite runs, `paths_ignored`). The command runs without a shell: leading `NAME=value` words set environment variables; shell operators (`&&`, `\|`, `;`, redirections) and an empty command are a usage error (exit `2`), so put chained steps in a project script, and so is a `{paths}` inside another word (`--filter={paths}`). `#` is an ordinary character (`mvn -Dtest=Class#method test`). The executable is the one the project installed (`node_modules/.bin`, `vendor/bin`, `.venv` or `venv`), else the one on PATH (package managers, `npx`, `node`, `deno`, `php`, `composer`, `git` and `make`: the one on PATH first): `python -m pytest` runs the Python of the `.venv`, or the one that runs the audit. One that is not found is SKIPPED (`command not found: …`). `--coverage` is then skipped: put the coverage flags in the command |
| `--timeout SECONDS` | Time limit of the test command (default `300`): a finite number greater than 0 (`0`, `nan`, `inf` and values that overflow, such as `1e999`, are a usage error, exit `2`, before anything starts). When it expires the whole process tree is killed and the result is a timeout (see [Exit codes](#exit-codes)) |
| `--log FILE` | Write the full combined output (stdout and stderr, in order) of the test command to `FILE`; the console shows only its last 40 lines. A folder is a usage error (exit `2`) before anything runs |
| `--paths FILE [FILE ...]` | Run only these test files (relative to the project): the spec scope of `redevkit-test`. Vitest, Jest (directly, or through `npm test --` when the script is that one command; see [Test Runner verdict](#test-runner-verdict)), a `node --test` script without positional arguments (not for a path with `[`, `]`, `{`, `}`, `*` or `?`, such as `app/[id]/a.test.js`, which node reads as a glob), pytest, unittest, Django, Pest, PHPUnit (several files from PHPUnit 10.4, one before), RSpec, `rails test`, `go test` (the packages of the files; every package below a folder) and a `--cmd` with `{paths}` take files (the limits of PHPUnit and of `node --test` hold there too; Playwright and Jest read a path as a regular expression, so `app/[id]/a.spec.ts` is given as `app/.id./a.spec.ts`); any other test command runs the whole suite and the output says `Scope: full suite (<reason>)` (JSON `"scope": "full suite"`, `"paths_ignored"`). A missing path or one outside the project is a usage error (exit `2`) |
| `--coverage` | Collect coverage when the tool for it is installed (Vitest with `@vitest/coverage-v8` or `@vitest/coverage-istanbul`, Jest, pytest with `pytest-cov`, `go test -cover`). With a `test` script it runs `npm test -- --coverage`, so the script keeps its configuration and its filters. Otherwise the suite runs without coverage and one line says `SKIPPED (coverage provider not installed)` or `SKIPPED (coverage not supported for this test command)`; with `--cmd` it says `SKIPPED (coverage not supported for a declared command (add the coverage flags to --cmd))` |

## Optional tools: Semgrep, Gitleaks and axe-core

**The built-in rules are what counts: they always run, and only they can fail an audit. Semgrep, Gitleaks
and axe-core are the reserve: what only one of them sees is a warning, which changes no status and no exit
code.** So a project never fails because a tool is installed. The audits need none of the tools and install
none. Without one, the audit does what it does without this feature, and says in one line that the tool can
be installed.

**The built-in rules are frozen**: those of `security_scan.py` (secrets, dangerous code, configuration),
of `accessibility_checker.py` and of `playwright_runner.py`. New kinds of warning come from these tools;
only an error of an existing rule is corrected.

| Tool | Warns of | Used by | Install (its official way) |
| --- | --- | --- | --- |
| Semgrep CE | Dangerous code that the built-in rules do not see (server-side template injection, open redirect, weak hashes, more deserialization and others), in the code files of the dangerous-code scan | `security_scan.py` | `pipx install semgrep` or `uv tool install semgrep` (Python 3.10 or newer; its Windows support is in beta) |
| Gitleaks (8.19.1 or newer) | The key shapes of many providers, in the files of the secret scan | `security_scan.py` | A binary of `github.com/gitleaks/gitleaks/releases` (compare its checksum) in a folder of `PATH`, or a build of its source (`make build`) |
| axe-core | The WCAG and best-practice rules of axe-core, on the page as the browser shows it | `playwright_runner.py` | `npm install --save-dev axe-core` (`@axe-core/playwright` brings it too) |

**Where they are looked for.**

- Semgrep and Gitleaks: in the absolute folders of `PATH` outside the project, or where `REDEVKIT_SEMGREP`
  or `REDEVKIT_GITLEAKS` say (the absolute path of the executable; environment only, there is no option).
  The project is the repository that contains the audited folder (the nearest
  `.git` above it; your home folder and a drive root are not taken for it), or that folder when there is
  none. A copy inside it, in its `.venv` or `node_modules` too, is never run: the report says
  `found only inside the project`.
- axe-core: only when the project **declares** it. A `package.json` of the project (`--project`, default
  the current folder), or of a folder above it up to the repository root (a workspace or monorepo), names
  `axe-core` or `@axe-core/playwright` in `dependencies`, `devDependencies`, `peerDependencies` or
  `optionalDependencies`. A copy that only another package brought into `node_modules` (`eslint-config-next`
  does) is not run, and the report says how to turn it on. The build is `node_modules/axe-core/axe.min.js`
  of those folders, or of their `@axe-core/playwright`. It is JavaScript of the project: it runs only inside
  the page, never in Python or Node.js, and is read only when it is an axe-core build of at most 5 MB.
- Off: `--no-external-tools` (`security_scan.py`, `playwright_runner.py`) or `REDEVKIT_EXTERNAL_TOOLS=off`
  (all of them, the orchestrators too).

**How they run.**

- Semgrep: `semgrep scan --metrics=off --disable-version-check --disable-nosem --no-rewrite-rule-ids
  --json --config <rules> -- <files>`. It gets the files one by one, never the folder, so a
  `.semgrepignore` of the project has no effect and `nosemgrep` comments are not obeyed. Its settings and
  log go to a temporary folder (a `semgrep login` of yours is not used).
- Rules: `p/default`, or `REDEVKIT_SEMGREP_CONFIG`: the absolute path of a rules file outside the project,
  or a registry name. A rules file of the audited project is never used. A rule counts when its metadata
  says `category: security` (yours need it too); Semgrep's rules for secrets are left to the secret scan.
- Gitleaks: `gitleaks dir <project>` with its default rules, the configuration of the kit and no ignore
  file; its report (secrets redacted) goes to a temporary folder. A `.gitleaks.toml` of the project is not
  read and `gitleaks:allow` is not obeyed. Only findings in files of the secret scan are kept. Gitleaks
  also reads a `.gitleaksignore` of the folder it scans, whatever it is told: relative fingerprints there
  match nothing, but an entry with the absolute path of the project hides a finding, so such a file makes
  the scan `partial`. Versions before 8.29 have no time limit of their own: the audit stops them after 60 s
  and keeps nothing of them. An older version may know fewer key shapes.

**What a warning looks like.** It is listed apart from the findings: in `scans.<scan>.warnings` of the
JSON, with `engines` (such as `["semgrep"]`) and `advisory: true`, and in a `Warnings` block of the scan in
the text. It is not in `findings`, in the totals, in the status or in the exit code, at any `--fail-on`.
Its severity is the one the tool gives. Semgrep: `ERROR` is `high`, `WARNING` `medium`, `INFO` `low`.
Gitleaks: a key of a provider is `critical`; `generic-api-key`, JWTs and passwords in `curl`, Kubernetes,
NuGet or Terraform `high`; a Google API key `medium`. A leaked key that only Gitleaks sees still reads
`critical`: act on it.

What a built-in rule and a tool both see is one finding, the built-in one, with its own severity: the tool
never raises or lowers it. It only gains `engines` (`["builtin", "semgrep"]`), `rule_id` and `cwe`. For
code, "both" means the same file, overlapping lines and the same class (the class comes from the CWE); for a
secret, shared characters, so another key on the same line is still shown. There is one warning for each
file, lines and class, and two keys that Gitleaks tells apart on one line stay two.

To silence a warning that a person has reviewed, use what silences a finding: a
[`redevkit:` marker](#secret-scan) or an [exclusion](#excluding-paths). For a secret,
`redevkit: allow-secret` and the public keys (the `anon` key of Supabase, an Analytics ID, a reCAPTCHA site
key) remove it; in code, `redevkit: allow-pattern (reason)` keeps it listed as accepted and out of the
count. The snippet of a warning of Semgrep masks the percent literals of Ruby (`%q{...}`).

**In the report.** The number of warnings has a line of its own, also when the status is `[OK] SECURE`
(`[OK] SECURE in what was checked: see SKIPPED` when a check of the audit itself did not run):
`TOOL WARNINGS (advisory): 2 finding(s) that only a tool saw (1 critical, 1 high); they never fail the
audit`. The orchestrators show that line in the note of the check. In the JSON, `summary.tool_warnings` has
`total` and the count of each severity (absent without warnings; the text shows 10 of each scan).
`summary.engines.<tool>` has `status` (`ran`, `partial`, `skipped`), `version`, `rules`, `files_given`,
`files_scanned` (Semgrep) and `reason`; `summary.note` names the tools that are not installed or were found
only inside the project. A tool that failed or did only a part has a `SKIPPED (<tool>: <reason>)` line: it
changes no verdict and never reads as a clean scan by that tool.

`playwright_runner.py` reports `axe` (`status`, `version`, `warnings`: `rule`, `severity` (the impact of
axe-core: `critical`, `serious`, `moderate`, `minor`), `help`, `elements`, `selectors`) and, when there are
warnings, the same line in `note`. No result of axe-core fails a page. The values of a query string or
fragment in a selector are shown as `...`. axe-core runs after every other check. It has 30 s in the page; a
page that does not stop even then has its browser stopped after 40 s, the other results stand and `axe` is
`skipped`. Without a declared and installed axe-core the report has `axe_note`; an axe-core that could not
run gives `axe_verdict`, `SKIPPED (axe-core: <reason>)`.

**What goes over the network.**

| Tool | When | What |
| --- | --- | --- |
| Semgrep with `p/default` or another registry name | Every run | First a connection to `semgrep.dev:443` to see that it answers (not with a proxy), then Semgrep downloads the rules (no cache): your IP address, the Semgrep version and command, and a scan ID. No code and no project data; metrics and version check off |
| Semgrep with a local rules file, Gitleaks, axe-core | - | Nothing |

Offline, the audit says `SKIPPED (semgrep: no network for the rules)` after at most 3 s and the built-in
rules stand. Behind a proxy that does not reach `semgrep.dev`, Semgrep tries for about 105 s before it fails.

**Licences.** Semgrep CE is LGPL-2.1; the rules that Semgrep maintains in its registry are under the Semgrep
Rules License v1.0, for internal business use only, not to be redistributed or offered as a service (the kit
ships no rules). Gitleaks is MIT, axe-core MPL-2.0.

**Measured** (one Windows machine; a guide, not a promise). Semgrep adds 3 s on one file, 12 to 15 s on 207
files (3 MB) and 61 to 64 s on 2,952 files (32 MB), so a larger project can end `partial` at its 120 s;
Gitleaks takes 2 s on 32 MB. On 54 vulnerable lines of eight deliberately vulnerable apps, the built-in
rules fail 26, and with the warnings of Semgrep 39 instead of 26 are shown. A warning can be wrong: of 364
files of code that the kit's own tests hold as safe, none fails and 51 get a warning, 46 of them a `high`
one. Of 26 pages with one accessibility defect each, the kit's checks fail 11 and axe-core warns of 12
others (10 with a `serious` or `critical` result); of 6 clean pages, none fails and one gets a `serious`
warning.

**Not seen.** Semgrep does not parse UTF-16 and Gitleaks does not read it; Gitleaks passes over a file that
it cannot open without a word (the secret scan names it). For both, only the files listed above count. A
file or folder under a name that is not valid Unicode is not checked by them and makes their scan
`partial`; with such a name for the project folder itself they are `skipped`.

## Excluding paths

Every audit that scans project files uses one policy (`audit_common.py`). A path is
excluded by the **last** matching rule of, in order:

1. **Shared defaults.** Dependencies and vendored code (`node_modules/`, `vendor/`,
   `bower_components/`, `.venv/`, `venv/`, ...), build output (`dist/`, `build/`, `out/`,
   `.next/`, `.nuxt/`, `.svelte-kit/`, ...), tool caches, generated reports
   (`coverage/`, `htmlcov/`, `playwright-report/`, `test-results/`, `blob-report/`),
   agent folders (`.redevkit/`, `.claude/`, `.codex/`, `.agents/`), and minified or
   generated assets (`*.min.js`, `*.min.css`, `*.map`). Some audits add their own
   folders (SEO: tests, docs, examples, `errors/`, e-mail templates; GEO: tests,
   `errors/`, e-mail templates, `components/`, `layouts/`, `partials/`, `includes/` and a
   `public/` without a home page; UX: `ui/`; mobile: `ios/`,
   `android/`; i18n: tests and specs).
   Below the project root, a folder called `build/`, `dist/`, `out/`, `coverage/` or `vendor/`
   may be source code (`src/commands/build/`, `app/vendor/`). It is excluded only next to a
   package manifest (`package.json`, `composer.json`, `go.mod`, `pyproject.toml`, `build.gradle`,
   ...), inside a folder of served assets (`public/`, `static/`, `assets/`, `wwwroot/`) or when it
   holds the index file of its tool (`vendor/autoload.php`, `coverage/lcov.info`,
   `docs/build/html/objects.inv`). At the root the
   name decides: include source code there with `!/build/` in `.redevkit/audit-ignore`.
   Any other output below the root (`tests/out/`) is read, and changes the Tree fingerprint: put it
   in `.gitignore`.
2. **The project's `.gitignore` files**: the root one, nested ones (each relative to
   its own folder) and `.git/info/exclude`. For a project in a subfolder of a repository, also those of the
   folders above it, up to the top, unless they ignore the project itself. Global git excludes are not read.
   As in git, they do not apply to a file that git tracks: a `.env` committed before it was
   ignored is read, and the other files of an ignored folder are not. Without git, or when git
   cannot list the tracked files, they apply to every file (in a repository, the `Excluded:` line
   says so). A `!` rule here includes again a folder of the shared defaults only when it names it
   (`!dist/`, not `!*/`), and never `node_modules/`, `.git/`, `.venv/`, `venv/` or `site-packages/`.
   `--no-gitignore` turns this off.
3. **Your patterns**: the file `.redevkit/audit-ignore` (one pattern per line, `#`
   comments), then every `--exclude PATTERN` on the command line. The file is the user's: an agent
   suggests the pattern and writes it only after the user approves it. It changes what the audits
   read, never the Tree fingerprint, which follows only the defaults and `.gitignore`.

Patterns use `.gitignore` syntax: `prototypes/` (a folder at any depth),
`/prototypes/` (only at the project root), `SPECs/Funil*/` (a slash in the middle
anchors the pattern to the root), `*.generated.html`, `docs/**`, `a/**/b`, and `!vendor/`
to include again something an earlier rule excluded. Matching is by path segment
relative to the project root and ignores case: `build/` never matches `app-builder/`,
and a project that itself lives inside a `build/` folder is still scanned.

```text
# .redevkit/audit-ignore
SPECs/Funil*/
app/Views/errors/
```

```bash
<PY> .redevkit/audits/accessibility_checker.py . --exclude "SPECs/Funil*/" --exclude legacy/
<PY> .redevkit/audits/checklist.py . --no-runtime --exclude "SPECs/Funil*/"
```

Limits: no global gitignore, no `core.ignorecase=false` (matching always ignores case),
a file cannot be included again inside an excluded folder (as in git), and a pattern
with a character class that cannot be compiled (for example the reversed range in
`*.[a-Z]`) is ignored.
`bundle_analyzer.py` measures build output, so it applies only your patterns (plus its own
short list: `node_modules/`, `.git/`, virtual environments, `__pycache__/` and the agent
folders), never the other defaults or `.gitignore`.

## Server-rendered views (PHP)

The accessibility, SEO, GEO and UX audits read a `.js` file only when it has JSX (`app/page.js` of Next.js).
The accessibility, UX, i18n and mobile audits do not judge test files (`*.test.*`, `*.spec.*`, `*.cy.*`,
`*.e2e.*`, `*_test.dart`, `__tests__/`, `__mocks__/`, `cypress/`): a test renders fragments that no user sees.

The accessibility, SEO, GEO and UX audits also read `.php` and `.phtml` views. A PHP file
counts as a view only when markup remains after its PHP blocks are removed, so
controllers, models and config files are ignored. Every `<?php ... ?>` and `<?= ... ?>`
block is replaced by a dynamic-value marker before the checks run: `alt="<?= $alt ?>"`
is a non-empty value, and `<img src="<?= $url ?>">` is one tag. Document-level checks
run only on files that contain the element (`<html lang>`, the skip link on `<body>`,
`<title>` and meta tags on `<head>`), so partial views do not trigger them. Error pages
(`errors/`, `error_404.php`) and e-mail templates are not SEO or GEO pages; GEO counts
a PHP view as a page only when it renders an `<h1>` and is not a layout or partial.

## Code state

`code_state.py` is not an audit: it prints the **code state** that the test and verify
reports record, and compares it with a recorded one. It is read-only: not even `.git/index`,
which `git status` refreshes by default, is written.

```bash
<PY> .redevkit/audits/code_state.py .                                  # Commit, Branch, Working tree, Changed files, Tree fingerprint
<PY> .redevkit/audits/code_state.py . --json                           # the same as one JSON object
<PY> .redevkit/audits/code_state.py . --expect sha256:<fingerprint>    # Compare: SAME (exit 0) or DIFFERENT (exit 1)
```

`test_runner.py` prints the same `Tree fingerprint: sha256:…` line as the last line before its JSON
(`"tree_fingerprint"` there), for the code as the run left it, when the project it is given is the one
the kit is installed in (`<project>/.redevkit/audits/`). The line is left out, and the verdict never
changes, for a subfolder given as the project (`test_runner.py backend`: the reports record the code
state of the whole project), when the code state is unavailable and when it would take more than
0.5 s: run `code_state.py .` then.

The **Tree fingerprint** is a SHA-256 over the sorted list of `<file sha256>  <path>` lines,
so it changes when any file is added, removed, renamed or edited, whether git tracks it or
not. The two fingerprints the kit used before (of `git status` and of `git diff`) did not
change when an untracked file was edited, which made a verify reuse a stale test run.

| | |
| --- | --- |
| Files hashed in a git repository | Every tracked file, plus every untracked file that git does not ignore and that is not dependency, build or report output (the shared defaults of [Excluding paths](#excluding-paths)) |
| Git submodules | A checked-out submodule counts with its own files, by the same rule, under its path: a local edit inside it and a checkout of another revision change the fingerprint. A submodule that is not checked out counts with the commit the index records for it. The recorded commit of a checked-out submodule is not hashed, so staging or committing a submodule bump after the run does not change the fingerprint (the content already did) |
| Nested repositories | An untracked folder with its own `.git` that is not a submodule (a clone never added) counts with its own files (tracked plus untracked, not ignored), under its path, like a checked-out submodule |
| Files hashed without git | Every file that the shared defaults and the project's `.gitignore` files do not exclude. The same walk is used when the project lies inside another repository that ignores the project folder (`Commit (HEAD): n/a (ignored by the enclosing git repository)`), or when git lists no file at all for a project that is not the repository root: hashing nothing would leave the fingerprint unchanged after an edit |
| Executable bit | A file whose git index mode is `100755` (an untracked file, or any file without git: an execute bit on a POSIX file system; Windows has none) is hashed as `<file sha256>+x  <path>`, so `git update-index --chmod=+x` changes the fingerprint, and so does `chmod +x` (of a tracked file: once it is staged). Other files keep the plain line: a project without executable files has the same fingerprint as before this rule |
| A folder or a file that cannot be read | A nested repository git cannot read, a folder the walk cannot open, or a file that exists and cannot be read (locked, no permission) is never left out in silence: `Tree fingerprint: n/a (code state unavailable: cannot list <folder>/ ...)` or `(... cannot read <file> ...)`, and `--expect` prints `Compare: DIFFERENT (code state unavailable: ...)`, exit `1` |
| Never hashed | `.redevkit/`, `specs/`, `.claude/`, `.agents/`, `.codex/` and `.git/` at the project root: reports and memory are written after a run and must not make the code look changed. When the project folder's file system ignores case (Windows, macOS by default; probed on the folder, not assumed from the OS) they match in any case, so `SPECs/` is excluded, and `Changed files` leaves it out too (`:(exclude,icase)`). On a case-sensitive file system `Specs/` is another folder than the `specs/` the kit writes, so it is code and stays hashed |
| Independent of | The shell and the commit history. A commit made after the run does not change it, except one that adds files that were not hashed while untracked: a new file under a folder of the shared defaults, such as `vendor/`, `build/` or `dist/`. Until then an edit of that file is not seen either. Two fingerprints are comparable only when both were computed the same way, which `Files hashed` names (`git ls-files` or `directory walk`): the lists differ, so the same files can give two values, and `--expect` then prints `DIFFERENT` |
| Line endings | Hashed as they are on disk: a CRLF checkout of the same code is a different state |

`HEAD`, `Branch` and `Working tree` are context for the reader; only the fingerprint decides
whether two states are the same. When `git status` fails or exceeds its limit, `Working tree`
is `n/a (git status failed)` and `Changed files` is `n/a`, never `clean`. Exit codes: `0` computed (with `--expect`: same), `1` with
`--expect`: different, `2` usage error. It never prints `SKIPPED`, and it is the only script
here whose exit `1` is not a failure.

## External commands and time limits

Every external tool of the audits (`npm`, `tsc`, `lighthouse`, the project's test command,
and each audit an orchestrator starts) runs through `run_external` in `audit_common.py`
(`code_state.py`, which is not an audit, runs `git` directly with the same guarantees: no
terminal input and a 60 s limit; Playwright is a Python library, not a command):

- **Never interactive.** The command gets no terminal input (its stdin is the null
  device) and the environment `CI=1` (an existing `CI` value is kept), `NO_COLOR=1` and
  `FORCE_COLOR=0`. A test script such as `"test": "vitest"` runs once instead of entering
  watch mode, nothing can wait for an answer, and the output carries no colour codes (the
  ones a tool prints anyway are removed). A configuration may read `CI` too: the one Playwright
  generates retries a failed test twice, and its `webServer` example refuses a server that is already
  running. An empty value turns that off:
  `test_runner.py . --cmd "CI= npx --no-install playwright test"`.
- **A real time limit.** The command runs in its own process group. When the limit
  expires the whole process tree is killed (`taskkill /F /T` on Windows, where `npm.cmd`
  is a `cmd.exe` that starts `node`; the process group and every descendant elsewhere),
  and the output printed until then is kept. No wait on an output pipe is unbounded.
- **Nested limits.** An orchestrator gives each check the worst case of its audit plus
  60 seconds, so the audit reports its own timeout before the orchestrator has to stop it.

| Step | Limit |
| --- | --- |
| `test_runner.py`: the test command | 300 s, or `--timeout SECONDS` |
| `lint_runner.py`: each linter (at most 4) | 120 s |
| `type_coverage.py`: `tsc`, `vue-tsc` or `svelte-check` | 180 s for each `tsconfig.json` or referenced project, 240 s for all of them |
| `security_scan.py`: `npm audit` (or the one of pnpm, Yarn or Bun) | 90 s |
| `security_scan.py`: Semgrep, when installed | 120 s for all its commands |
| `security_scan.py`: Gitleaks, when installed | 60 s |
| `playwright_runner.py`: axe-core, when the project declares it | 30 s in the page; the browser is stopped after 40 s |
| `lighthouse_audit.py`: Lighthouse | 180 s, or `--timeout` |
| Orchestrator check: Test Runner (Test Suite in `verify_all.py`) | 360 s |
| Orchestrator check: Lint | 540 s |
| Orchestrator check: Lighthouse | 240 s |
| Orchestrator check: Playwright | 120 s |
| Orchestrator check: Security Scan | 540 s |
| Orchestrator check: any other audit | 300 s |

A full suite therefore needs more than the default time limit of most agent shell
tools: give the call a limit that fits (the test command alone may use 300 seconds),
or run it in the background and read its output, which arrives line by line. The same
holds for `security_scan.py` alone on a large project with Semgrep installed.

What a timeout looks like:

- `test_runner.py` prints `[TIMEOUT] Test command timed out after Ns ...`, exits `1`,
  and its JSON has `"status": "timeout"`, `"timed_out": true` and a `"reason"`. The last
  lines the command printed are shown, and `--log FILE` keeps all of them.
- `lint_runner.py` prints `[TIMEOUT] <linter> - timeout after 120s ...`, exits `1`, and
  the linter's JSON entry has `"timed_out": true`.
- An `npm audit` that times out is a skipped sub-check (`SKIPPED (...)`), and so is a `tsc`, unless no
  `tsconfig.json` was compiled: then `type_coverage.py` is SKIPPED (exit `3`).
- A check stopped by an orchestrator is an `error` with the reason
  `timed out after Ns`; the report keeps the output the audit printed so far. When the
  audit hit its own limit, the check is `failed` and its reason quotes the audit's
  `[TIMEOUT]` line.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | PASS: the audit ran and found nothing at or above its failure threshold (a warning of an optional tool does not count) |
| `1` | FAIL: blocking findings; also a timeout of the test command or of a linter (it prints a `[TIMEOUT]` line) |
| `2` | Usage error or missing input path |
| `3` | SKIPPED: nothing was checked (the audit could not run or does not apply); it printed `SKIPPED (<reason>)` |

The orchestrators (`checklist.py`, `verify_all.py`) aggregate their checks:

| Code | Meaning |
| --- | --- |
| `0` | At least one check ran (PASS) and none failed; skipped checks are listed as not verified |
| `1` | Any check failed or errored |
| `2` | Usage error (bad option, bad `--url`, missing project directory) |
| `3` | SKIPPED: every check was skipped, nothing was verified; prints `SKIPPED (all N check(s) skipped; nothing was verified)` |

A skipped `required` check (Security Scan, Lint Check, Lighthouse unless `--no-runtime`
drops it; without `--url` it is `SKIPPED (URL not provided)`) is
marked `[SKIPPED] (required)` in the summary and named on a `Required check(s) SKIPPED`
line. It does not fail the suite on its own, but a run where everything skipped is `3`,
never `0`. The JSON report carries `status` (`passed`, `failed`, `skipped`), `exit_code`
and `success` (true only for exit `0`); each entry of `results` has its own `status`
(`passed`, `failed`, `skipped`, or `error` for a check that timed out or could not start),
`reason`, `stdout` and `stderr`. Each output is one string there, so one line of the file: to
read the output of the checks, use `--log FILE`.

## SKIPPED semantics

- A skipped audit is reported as `SKIPPED (<reason>)`, **never** as `PASS`. Examples:
  `SKIPPED (no Python)`, `SKIPPED (npm not found on PATH)`,
  `SKIPPED (no Prisma or Drizzle schema files found)`,
  `SKIPPED (Drizzle schemas found, not validated)`,
  `SKIPPED (Lighthouse CLI not found on PATH)`.
- An audit skips when its external tool is missing, cannot start or times out (where
  noted below), or when the project has nothing for it to check.
- A partial skip (for example `npm audit` inside `security_scan.py`) keeps the overall
  result of the checks that did run and prints one `SKIPPED (<reason>)` line per skipped
  sub-check. The orchestrators copy those lines into the summary and the JSON report, and the
  `FLAKY:` line of `test_runner.py` and the `TOOL WARNINGS` line with them.
- A SKIPPED check does not fail a suite, but the summary counts it and says the suite
  passed with checks "SKIPPED (not verified)". When every check skipped, the suite itself
  is SKIPPED (exit `3`), not PASS. Reports and verify artifacts must list every SKIPPED
  check with its reason.

- `accessibility_checker.py`, `ux_audit.py`, `seo_checker.py` and `geo_checker.py` name the views that they do not read:
  ERB, EJS, Twig, Haml, Slim, Pug, Razor, HEEx, JSP and other templates of a server, and the inline templates of
  Angular components (`SKIPPED (views that this audit does not read: …)`, JSON `not_checked`). A `PASS` beside that
  line covers the other files only.

## What each audit checks

| Script | Checks | Skips when |
| --- | --- | --- |
| `security_scan.py` | Lock files, known vulnerabilities (`npm audit`, `pnpm audit`, `yarn audit`, `yarn npm audit` from Yarn 2 on, or `bun audit`, by the lock file or `packageManager`; a workspace root that declares nothing is audited too, and so is each folder with a lock file of its own, such as `frontend/` beside `backend/`, except samples and tests (a folder named `examples`, `samples`, `demo`, `templates`, `fixtures`, `tests`, `external`, `third_party` or alike: the output names those with a lock file); all of them share the 90 s; the package manager runs in a temporary copy that holds only the data an audit reads (the dependency fields of each `package.json`, the lock file, the registry with its credentials and certificates, the Yarn catalogs and `packageExtensions`, and the advisories that the project tells Yarn (`npmAuditIgnoreAdvisories`) or pnpm (`audit.ignore`, `auditConfig`) to ignore), so no script, plugin, `yarnPath`, `.pnpmfile.cjs` or other program the project names can run; a setting of the project with an environment variable (`${NPM_TOKEN}`) and a proxy are left out, and a registry that the project names is asked without any credential of yours, unless it is the public one or your own configuration names the same address (the `.npmrc`, `.yarnrc.yml` or `.bunfig.toml` of your home folder, or what `npm config set` and `pnpm config set` write): for a private registry, keep it and its token there; a `SKIPPED` sub-check when the lock file has the marks of a merge conflict, when `yarn.lock` is not of the Yarn found here (1, or 2 and later), when that Yarn or Bun has no audit command, when the registry of the project is written with an environment variable, or when `bunfig.toml` names a registry), hard-coded secrets in code, configuration, shell scripts, Dockerfiles, Terraform and Gradle (see [Secret scan](#secret-scan)), dangerous code in JavaScript and TypeScript (Vue and Svelte components included), Python, PHP, Ruby, Go and Java (`eval`/`exec` builtins, `shell=True`, `os.system`, `getoutput` and the `exec` functions of `child_process` with a variable, `spawn` with `shell: true` and a variable, a shell started with `-c` and a variable (`spawn("sh", ["-c", cmd])`, `subprocess.run(["sh", "-c", cmd])`), `pickle.load`, `yaml.load` without a safe loader, `yaml.full_load` and `yaml.unsafe_load`, also imported by name or renamed, TLS verification turned off, XSS sinks (`dangerouslySetInnerHTML`, `v-html` and `{@html}` are `high`; `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `setHTMLUnsafe`, `parseHTMLUnsafe`, `createContextualFragment`, `document.write` and `document.writeln` are `medium`; a constant text or one sanitizer call is accepted, except in the last five), shell commands built from variables (`exec`, `shell_exec`, `system`, backticks in PHP and Ruby, `%x()`, `IO.popen` and `Open3` in Ruby, `exec.Command("sh", "-c", ...)` in Go, `Runtime.exec` in Java; a value inside `escapeshellarg` or `Shellwords` is accepted, but in `exec` of PHP not as the program itself, and never inside `escapeshellcmd`), SQL built from variables, also over several lines, with `sprintf`, `util.format` and `format`, in a clause added later (`$sql .= " AND id = $id"`) or in a piece of SQL given to `where`, `having`, `order`, `find_by_sql` or `count_by_sql` of Rails (`medium` when the variable stands for a column, not a value) (`medium` when the text reads as a sentence: `"Select items from the list: " + total`); a parameterised query, also with a list of marks put into `IN (...)` or `VALUES (...)` (`{",".join("?" * len(ids))}`, `${placeholders}`, a variable that the file fills only with marks), and a tagged template such as `` sql`...` `` or `` $queryRaw`...` `` are not reported), risky config (CORS wildcard, quoted or bare, as in nginx `add_header Access-Control-Allow-Origin *;`, read only in configuration files, `next.config.*` and the Next.js middleware; in application code, only a `cors()` that accepts any origin with credentials; missing security headers in a web project, known by its JavaScript, Django, Flask, FastAPI, Rails, Sinatra, Laravel, Symfony, Spring or ASP.NET dependency or by its pages; comments of configuration files are ignored). String literals and comments are masked in the `snippet` of a finding, except the flag or the SQL text it is about, where the value of a password, secret or token column is masked too. A `dangerouslySetInnerHTML`, `v-html` or `{@html}` whose value is one `DOMPurify.sanitize(...)` call is not reported. Security headers of a web project count when they are set by a host or server file (`next.config.*`, `vercel.json`, `netlify.toml`, `_headers`, `staticwebapp.config.json`, `firebase.json`, nginx `.conf`, `.htaccess`, `Caddyfile`, `web.config`, a YAML of Kubernetes or Traefik), by a package that is imported and used (`helmet`, `@fastify/helmet`, `koa-helmet`, `hono/secure-headers`, `nuxt-security`), by a framework (Next.js `middleware.*` or `proxy.*`, Django `SecurityMiddleware`, Rails, Spring Security, ASP.NET `UseHsts`), by hand in the application code (in Next.js, only in a file that the middleware or `next.config.*` imports) or by a CSP `<meta>` tag. One of them is enough: which headers are set, and their values, are not checked. Semgrep and Gitleaks, when installed, [add warnings](#optional-tools-semgrep-gitleaks-and-axe-core), which never fail it | No source, configuration or dependency file to scan; the audit of the package manager alone is skipped when that manager is missing, fails or times out, and so is Semgrep or Gitleaks when it fails |
| `pqc_audit.py` | Post-quantum inventory per NSA action (PP-26-4956): quantum-vulnerable and broken algorithms, TLS versions and group lists, CAs, JWT algorithms, signing steps, private-key files not ignored by git (`.pem`, `.key`, `id_rsa`, `id_ed25519_sk`, `id_rsa_old`, ...), crypto libraries (Node, Python, PHP, Ruby, Go, Rust, Maven, Gradle and .NET manifests), runtime declarations. P-384, P-521 and RSA of 3072 bits or more are inventory (`PQ116`: `info`, or `low` under `cnsa2`), never a problem by themselves (a call that generates an RSA key is `PQ103` at any size: confirm it); `cnsa2` also reports AES-128, AES-192, SHA-256, ML-KEM-512, ML-KEM-768, ML-DSA-44, ML-DSA-65 and SLH-DSA. Comments are ignored, and so is what a configuration switches off (`!RC4` in a cipher list, `SSLProtocol all -TLSv1 -TLSv1.1`, `OP_NO_TLSv1`, `~SecurityProtocolType.Tls`, `disabledAlgorithms`); `SSLProtocol all` that keeps TLS 1.0 or 1.1 on is reported. `--profile commercial\|cnsa2`, `--only`, `--report` (exit `2` when the file cannot be written), `--fail-on` (test files never fail it). Run only by `redevkit-post-quantum` and the tasks it planned, never by `verify_all.py` or `checklist.py` | No source, configuration, manifest or certificate file to scan, or none that could be read (over 2 MB, binary): the reason names the file |
| `dependency_analyzer.py` | Open versions (`*`, `""`, `x`, `>=0`, `latest`, `next`; not in `peerDependencies`, nor for a package of the same repository), remote versions (a git URL pinned to a commit passes; `owner/repo` or `github:` without a commit is `medium`), missing or duplicate lock files (a workspace package, npm, Cargo or uv, may use a lock file of a parent folder, for npm, Yarn, pnpm and Bun also when only the package is audited, and then an old lock file left in the package does not count; a manifest that declares no dependency needs none: a `pyproject.toml` or `setup.cfg` that only configures tools, a `go.mod` without `require`, a Composer library; `Pipfile`, `Gemfile` and `Cargo.toml` are not parsed and always ask for their lock file), unpinned Python requirements in `requirements*.txt` and `requirements/*.txt` (offline; `medium`, shown without the user and password of a URL; also a `git+https://...` that names no commit, with or without `-e`, and the archive of a branch). The manifests and lock files are one table in `audit_common.py`: npm, Python, Pipenv, Composer, Bundler, Cargo, Go. A missing lock file fails in the project folder, as in `security_scan.py`; for an ecosystem other than npm it is a warning in a subfolder | No dependency manifest |
| `lint_runner.py` | `npm run lint` or project-local `eslint`; project-local `tsc --noEmit` (`node_modules/.bin` of the project or of a parent folder) on the `tsconfig.json` of the root or of a parent folder and on every project it references, or the [checker of a component framework](#type-check-of-vue-svelte-and-astro); `ruff` and `mypy`, each only when the project configures it, declares it (requirement or pre-commit hook) or has it in its `.venv`/`venv` (then: that environment or the one of its repository, else `PATH`, else the current Python). A linter that a subfolder configures and that the root does not reach is named (`SKIPPED (ruff (backend/) is not reached from this folder: …)`, JSON `linters_not_run`), and so is a package whose `tsconfig.json` the one of the root leaves out (`tsc (apps/web/)`): the verdict does not cover it. A linter that exceeds 120 s fails with `[TIMEOUT]`. A lint script that rewrites files (`eslint . --fix`, the default of NestJS and create-vue) is not run as it is: its commands run without that option and its other steps as they are, or the check is SKIPPED when a step is not known (`the lint script rewrites files (…)`, `a part of the lint script cannot be checked apart (…)`). Turborepo and Nx tell their tasks without running them (`turbo --dry=json`, `nx --graph=stdout`), in their order and with those that they depend on (`^build`); a target of a plugin with an executor of its own is not known. These commands run one after the other and share the 120 s: when they do not end in time the check is SKIPPED. When they pass without a warning, and no option such as `--quiet` hides one, so that `--fix` has nothing to change, the script itself runs too, in the time that is left, and its exit code decides; the note says whether it ran. A script that changed files all the same (a formatter without an option, a tool with its own configuration) FAILS and names them (JSON `changed_files`): the tests ran on other code. On Windows, a problem that is only the CRLF that git gives to the checkout is not counted there (the note says so). `tsc`, `ruff` and `mypy` write nothing in the project, and `ruff` does not read the folders of the kit | Each linter that is not installed (a command of the `lint` script that is not found; a declared package is looked up in `node_modules/.bin` only; a step after `cd web` and a script such as `node scripts/lint.mjs` are not judged and run as declared), not used by the project, or without a `tsconfig.json`; a `lint` script that only prints a message or exits (`echo "no lint yet"`); all of them skipped |
| `type_coverage.py` | Explicit `any` in a type position (`Record<string, any>`, `() => any`, `[string, any]`, ... in `.ts`, `.tsx`, `.mts`, `.cts`), `@ts-ignore`, project-local `tsc`, or the [checker of a component framework](#type-check-of-vue-svelte-and-astro), on each `tsconfig.json` and the projects it references (nothing is written in the project), Python annotation ratio; see [the thresholds](#thresholds-and-options-of-single-audits) | No TS or Python files; no `tsconfig.json` was compiled (`tsc` missing or timed out); as a sub-check: no `tsconfig.json`, one of several not compiled, or a project that imports from referenced projects that are not built or that references one outside the audited files; Python files that need a newer Python (`requires-python`) than the one running the audit |
| `schema_validator.py` | Prisma naming, ids, `createdAt`, missing `@@index` (advisory; a field with `@unique`, or first in an `@@index`, `@@id` or `@@unique`, needs none), in `schema.prisma` and every `.prisma` file below `prisma/` or `schema/`; the first 10 schema files, and the output says when there are more. Drizzle files are only listed as "not validated". It reads the blocks it knows and does not check the syntax: `prisma validate` does | No Prisma or Drizzle schema; Drizzle schemas only (nothing validated); Prisma files without a model or enum (empty or not valid) |
| `test_runner.py` | Any test suite: the declared `--cmd`, else a detected command: `npm test`, or project-local vitest or jest (`nx run-many -t test` in an Nx workspace without a `test` script and with projects that have that task); Pest or PHPUnit from `vendor/bin`, `composer test`; pytest, Django's `manage.py test` or unittest with the project's `.venv`/`venv` interpreter when it exists, else `sys.executable`; `go test -v ./...`; `cargo test`; `dotnet test`; RSpec or `rails test`; Maven (see [Test Runner verdict](#test-runner-verdict)) | No test command (the `npm init` placeholder script counts as none), runner or declared framework not installed, no tests found, or exit 0 without any test result in the output |
| `ux_audit.py` | UX laws, typography, color, motion and effect heuristics, also on PHP views. It reads HTML, CSS, SCSS, Sass, Less, JSX, TSX, `.js` with JSX, Vue, Svelte and Astro files and the colors of `tailwind.config.*`. A strong purple fails, the default of the `frontend-design` skill for primary and accent colors: the script knows a purple by its hue (hex, `rgb()`, `hsl()`, `oklch()`, `oklab()`, the bare HSL channels of a shadcn/ui variable (`--primary: 262.1 83.3% 57.8%`), a CSS color name, a Tailwind class or its variable, such as `var(--color-violet-600)`; not in a comment, a `url()` or an id such as `'#cafe'`) but not by its role, so an intended one is declared like a brand color; only the chart series of shadcn/ui (`--chart-1`, `--color-chart-1`) need no declaration, in any notation. It passes when a `DESIGN.md` (in the project or a parent folder, up to the repository root) declares a purple as hex, `rgb()`, `hsl()`, `oklch()` or `oklab()` (not one it forbids: "don't use `#8b5cf6`", or a list of don'ts): then it is a warning, as a pale tint (`bg-purple-100`, `#ede9fe`) always is. GSAP without cleanup fails only in component files that animate (`registerPlugin` alone does not); `useGSAP`, `kill` and `revert` are cleanup. A scroll handler (`onScroll`, `window.onscroll`, `addEventListener('scroll', ...)`) fails when its own code, written in place or as a function of the same file, writes `style.width`, `height`, `top` or `left`. A file with a form field that has no name of its own and no `<label>` at all fails (see [Names of form fields and buttons](#names-of-form-fields-and-buttons)) | No frontend source files or PHP views |
| `accessibility_checker.py` | Names of `<input>`, `<select>`, `<textarea>` and `<button>` (see [Names of form fields and buttons](#names-of-form-fields-and-buttons)), `<html lang>`, skip link (when the page has a `<nav>` or `<header>` before its `<main>` or `<footer>`; any in-page link before it counts, and so does a `<SkipLink>` or `<SkipNav>` component, or a skip link in another file when the navigation of the page is a component), unmuted autoplay, keyboard handlers (a click handler, also `@click`, `x-on:click`, `wire:click` or `(click)`, on a `<div>`, `<span>`, `<li>`, `<section>` or `<article>` needs an interactive role, `tabindex` and a key handler, except with `aria-hidden="true"`, or as an `option`, `treeitem` or `menuitem` in a file with `aria-activedescendant`), positive `tabIndex` (comments ignored), also in Vue, Svelte and Astro files and on PHP views | No HTML, JSX, TSX, Vue, Svelte, Astro or PHP view files, and no `.js` with JSX |
| `seo_checker.py` | `<title>`, meta description (an empty one is missing), Open Graph (files with a `<head>`, except when the framework writes it from elsewhere: a Next.js file that exports `metadata` or `generateMetadata`, `_document` and `_app`, an Inertia page, or a `<head>` with an injection point, such as `<Meta />`, `<HeadContent />`, `%sveltekit.head%`, `{props.headComponents}`, `wp_head()`, `@inertiaHead`, `@yield('meta')`, `{children}` or `<!--app-head-->`; one for styles or scripts only does not count; in the Next.js App Router, a root layout below which no file sets a title fails, and one whose every page exports `metadata` does not). What it does not judge is a `SKIPPED` note in the output, not a failure: the description and Open Graph of the Next.js Metadata API (the note names those that no plain `metadata` object of the site sets) and the tags of any other head that a framework writes. No more than one H1 shown at a time (those of alternative branches, `{a && ...}` and `{!a && ...}`, `v-if`/`v-else`, and `{#if}{:else}` or `{#await}{:then}` of Svelte included, count as one, and so do those of components that the file exports and does not use; two H1 under different conditions count as two; a page without any is not reported), image alt (a missing alt fails, except on a tracking pixel: 1x1, or `display: none` in its own style; `alt=""` is decorative and passes, except as the only content of a link; a hidden image, such as a tracking pixel, and the JSX of an Open Graph image need none), also on PHP views | No page files |
| `geo_checker.py` | AI-citation readiness of public pages: headings, JSON-LD, author, dates, FAQ, read in the page and in the local modules it imports (relative paths, `@/`, `~/` and the `paths` of `tsconfig.json` or `jsconfig.json`; through an `index` file that re-exports them and, while no `<h1>` is found, up to three levels; when the page has exactly one `<h1>` of its own, those of the modules do not count). A page needs exactly one `<h1>`; an article (a page below `blog/`, `articles/`, `posts/` or `news/`, not a listing nor the form that edits it) also two `<h2>`, an author and a date. These are 70% of the score, the other signals add up to 30 points, and the audit fails when the average of the pages is below 60%. The `<h2>` of an article are not judged when its body comes from Markdown, a CMS or a database, as in `blog/[slug]`. Pages of Vue, Svelte, Astro, MDX and the route modules of React Router or TanStack Router are not read: a `SKIPPED` note counts them. A `public/` is read when it holds a home page with content, and always with `!public/` in `.redevkit/audit-ignore`; else it holds the assets of an app. HTML with template code (`{% %}`, `{{ }}`, `<% %>`, `th:`) counts as a PHP view does: only with an `<h1>` of its own, and never as `base`, `layout`, an error page or a name that starts with `_`. A page that is always marked `noindex` (a `<meta>`, or `export const metadata`, also in its layout; not in `generateMetadata`, nor in a page with PHP or template code before the tag or a component with any condition, which are scored), one that only redirects and a 404 page are not scored: the output lists the first two. An HTML file that is the template of a component (`button.component.html`, or `button.html` next to `button.ts`) or the shell of an app (`<div id="root"></div>`, empty or with only a logo or a "Loading...", which the output names; one that a server fills, such as `src/app.html` of SvelteKit, is named as such) is not a page, nor is the file that proves to a search engine who owns the site, and a listing (`blog/page.tsx`, `blog/author/`, `blog/search`) is not an article. It analyzes the first 100 pages and says so when there are more | No public pages, or only the shell of an app |
| `bundle_analyzer.py` | Size of built JS and CSS assets (raw and gzip) in `.next/static`, `out/_next/static`, `dist`, `build/static`, `build/assets`, `build/client` (React Router, Remix), `build/_app` (SvelteKit with `adapter-static`), `public/build` (Laravel Vite) and `.output/public` (Nuxt). A file that a Next.js static export copied from `.next/static` is counted once. Code that only the server runs is not counted, and the output says how many files that is: `server/` next to `client/` or `browser/` (Astro, Angular, Vite SSR), `_worker.js/` (Cloudflare), the `bin` files of `package.json` and the file its `start` scripts give to `node`. Any other server or library code in `dist` counts as an asset: name it in `.redevkit/audit-ignore`. It measures the build of one folder: the output of a front end below it (`client/dist`) is named, to run the audit there | No build output, or no JS/CSS asset for the browser in it; build first |
| `react_performance_checker.py` | In `src/` and the root `app/` and `pages/` (the whole project without `src/`): possible await waterfalls, barrel imports (a local `index` file that re-exports two or more modules), static imports of large components, `useEffect` fetching (in the effect, or in a function of the file that it calls), memoization (advisory warnings), and `<img>` in Next.js projects (an info hint that never blocks, not even with `--fail-on-warnings`; none for SVG or `data:` sources, OG images, `images.unoptimized` or `output: 'export'`) | Not a React project, or no JS/TS source file in those folders |
| `mobile_audit.py` | Touch targets (a size under 44 on a touchable widget or its style: `Pressable`, `Touchable*`, `IconButton`, `InkWell`, `GestureDetector`, Flutter buttons and the `SizedBox` or `Container` around or directly inside them, not `SizedBox.square` nor `minimumSize`; never an icon, a spacer or a plain box named after a button; `hitSlop` counts as part of the target; 44 to 47, below Android's 48dp, is a warning, except in the `ios` part of a `Platform.select`), an index used as a list key (`key={index}`, or a `.map()` or `keyExtractor` whose key is only its index parameter), a `useEffect`, `useLayoutEffect` or `useFocusEffect` that subscribes and returns no cleanup, tokens written to AsyncStorage (also as `expo-sqlite/kv-store`) or, in Flutter, to SharedPreferences (in a file that imports the package or Flutter, or names the instance `prefs`, `preferences` or by its type; behind another name in another file it is not seen; not ciphertext, a push or device token, nor the design tokens of a theme), `ScrollView` with a `.map()` that renders (not one over an array written in the file or `Array(n)`, in a prop such as `data`, in a call such as `Math.max()` or before `.join()`) and animated layout properties (these fail); gestures, haptics, typography, color and platform rules (warnings), for React Native and Flutter | No mobile source files |
| `i18n_checker.py` | Missing or extra locale keys, against `en` or, without it, the English variant with the most keys (nested `locales/en/common.json`, at any depth, flat `locales/pt-BR.json`, and `messages.en.json`, `en.common.json` or `translation_en.json`; a JSON outside the layout, such as `locales/config.json` or `data/id.json`, is not a language). A list of objects (`faq: [{ q, a }]`) is compared by index, so a language with fewer items has missing keys; a list of texts is one key. A plural form (`item_one`) is required only in the languages that have it, and a key that a regional variant (`en-GB`) leaves to its language (`en`) is not missing: a note counts them. Without `en`, the keys that another English variant lacks are a warning, and so is an empty text that the base language has. Hard-coded UI strings, in any alphabet, also in files that already use `t()`: the first 100 strings, in up to 500 code files (`.tsx`, `.jsx`, `.ts`, `.js`, `.vue` and `.py`; `.svelte`, `.astro`, `.html` and `.php` are not read), and the output says when it stopped there | No i18n setup or locale files; `.po`, `.ts`, `.js`, `.yml`, `.php` and `.arb` translations are not validated (sub-check), and the audit skips when they are all there is to check |
| `api_validator.py` | OpenAPI completeness (files named `openapi.*`, `swagger.*`, `*.openapi.*`; a missing version or `paths` fails; from OpenAPI 3.1 on, `components` or `webhooks` is enough). In JSON specs an operation without `responses` also fails (before 3.1, where it is required); in YAML only the presence of the sections is checked. Error handling, status codes and validation in the first 15 route files (warnings; the output says when there are more), in TypeScript, JavaScript and Python: those of another language (`routes/api.php`) are named as not read | No API files |
| `lighthouse_audit.py` | Performance, accessibility, best practices and SEO scores against thresholds (needs the URL as its argument). A page that does not load, or a category Lighthouse could not score, is `"status": "error"` with the cause (exit `1`), never a score of 0. `final_url` is the page that was measured and `warnings` holds the ones of Lighthouse. When the URL led to another page (`/dashboard` to `/login`), the scores are of that page: the verdict stays, and `note` holds a `SKIPPED (<url> was not measured: ...)` that the orchestrators show | Lighthouse CLI missing; no installed Chrome; on Windows, a URL with `%` or `!`, which `lighthouse.cmd` cannot receive (cmd.exe expands them even quoted) |
| `playwright_runner.py` | Smoke test of a URL: status, title, page errors, basic accessibility, and, as warnings, the [axe-core](#optional-tools-semgrep-gitleaks-and-axe-core) of the project when it declares one (needs the URL as its argument). A page that stops answering is `"status": "error"` (exit `1`): its browser is stopped 40 s after `--timeout-ms`. When the URL led to another page (`/dashboard` to `/login`), the results are of that page: the verdict stays, and `redirect_note` holds a `SKIPPED (<url> was not checked: ...)` that the orchestrators show | Playwright missing, or no installed Chrome or Edge and no Chromium that Playwright already has (it never downloads a browser); a URL that answers with something other than HTML (an API's JSON) |
| `checklist.py` | Fast suite: security, lint, types, schema, tests, UX, accessibility, SEO, runtime | - |
| `verify_all.py` | Full suite: the fast suite plus dependencies, GEO, bundle, React, mobile, i18n, API | - |
| `code_state.py` | Content fingerprint of the project's code for the test and verify reports (see [Code state](#code-state)); not an audit, not run by the orchestrators | - |
| `validation_runner.py` | Shared runner imported by the two orchestrators (not run directly) | - |
| `audit_common.py` | Shared path exclusion, PHP view reading, the table of dependency manifests and lock files, the executable lookup (`which`) and the external command runner (`run_external`) imported by the audits (not run directly) | - |

Every audit that scans files accepts `--exclude PATTERN` (repeatable) and
`--no-gitignore` and applies the policy of
[Excluding paths](#excluding-paths): by path segment, never by substring.

### Names of form fields and buttons

`accessibility_checker.py`, `ux_audit.py` and `playwright_runner.py` accept the names that a browser
computes (HTML-AAM 1.0): `aria-labelledby`, `aria-label`, an associated or wrapping `<label>`, `title` and,
for a field, `placeholder` as the last resort. Passing is not good design: a placeholder disappears while
the user types, so keep a visible label.

The first two read one source file at a time and do not fail what the file cannot show:

- The name may come from a spread (`{...props}`), an object binding (`v-bind="$attrs"`), Blade's
  `{{ $attributes }}` or a PHP block among the attributes (`<?= $attrs ?>`). So may the `alt` of an image,
  in `seo_checker.py` and `ux_audit.py`.
- An `id` lets a `<label for>` of another file name the field. `ux_audit.py` still fails it in a whole
  page (a file with `<html>`) that has no label. A `name` attribute is no label, but
  `accessibility_checker.py` accepts it, except in a complete static `.html` page (no template code, no app
  root): there no other file can hold the label, so the `id` needs its `<label for>` in the page.
  `ux_audit.py` accepts it only for a field component (one field and no `<form>` in the file), which the
  `<label>` of its parent may wrap.
- An element that is hidden (`hidden`, `display: none`, the classes `hidden` and `d-none`) needs no name,
  nor does a file input when the code of the file opens it with `.click()`. `md:hidden` and
  `hidden md:block` are shown on some screens and need one.

`playwright_runner.py` reads the page in the browser: an element needs a name when it is displayed at that
moment and is not inside `aria-hidden="true"`.

A button with only an `<svg>` or `<img>` without a text alternative, or only an empty element
(`<i class="fa fa-trash"></i>`), has no name of its own, and an empty `aria-label=""` gives none. Text, an
expression or a component inside it may be one, except a component imported from an icon library (Lucide,
react-icons, Heroicons, Tabler, Radix Icons, Phosphor, Feather). `data-id` is not an `id`.

### Secret scan

`security_scan.py` reads the code of the languages in the table above, `.astro` files, JSON, YAML, TOML,
INI, `.conf`, `.cfg`, `.cnf` and `.properties` files, C#, Kotlin, Swift, Dart and Rust code (secrets only: no rule for
dangerous code reads them, and the output says so when a project has nothing else), environment files (`.env*`, `prod.env`), shell
scripts, Dockerfiles, Terraform (`.tf`, `.tfvars`), Gradle, Groovy and Kotlin scripts (`.gradle`, `.groovy`,
`.kts`, `Jenkinsfile`), `.npmrc` and private-key files (`.pem`, `.key`, `id_rsa` and the other names of `ssh-keygen`,
with a suffix such as `_old` or `.bak` too; only for a private key), in UTF-8 or in UTF-16 with a byte order mark. A file that cannot be
opened is listed as `SKIPPED (<file>: could not be read)`. It finds a secret in two ways:

- **By its own shape**: `AKIA...` and `ASIA...` keys, private-key headers, JWTs, Bearer tokens, Azure account keys
  and shared access signatures, a database URL with a literal password (`redis://localhost:6379` is
  only an address), and the published prefixes of Stripe (live and organization keys and `whsec_`), GitHub, GitLab,
  Slack (tokens and webhooks), npm, OpenAI, Anthropic, SendGrid and Supabase (`sb_secret_`), and the
  `APP_KEY` of Laravel.
- **By the name of its key and the shape of its value**: names that end in `password`, `token`,
  `api_key`, `secret`, `secret_key`, `access_key` and similar, also with a number or an environment behind them
  (`DB_PASSWORD_2`, `API_KEY_PROD`), written as `NAME=value`,
  `name: value`, `name = "value"`, `"name": "value"`, `'name' => 'value'`, or as a pair
  (`- name: DB_PASSWORD` with `value: ...`, as in Kubernetes, Helm and ECS; the `default` of a Terraform
  `variable`). The same test applies to
  the value used when a variable is missing (`process.env.X || "value"`, `os.getenv("X", "value")`,
  `${X:-value}`) and to the password inside a connection string (`Server=db;Password=...`, whatever
  its first field: `Driver=`, `Provider=`, `DSN=`, `sslmode=`; `amqp://user:...@host`, JDBC). The value is not a
  secret when it is empty, has white space (`password: "Enter your password"`), is a placeholder
  (`changeme`, `your-...`), a variable or a call (`${DB_PASSWORD}`, `process.env.X`, `!Ref`), a path
  or URL, a version range (`"generate-password": "^1.7.1"`), the name of the field or its label
  (`password: "Passwort"`), a validation rule, a type or a column (`required|min:8`, `varchar(255)`,
  `hashed`), a string of code with a hole in it (`"token=%s"`), or, in YAML, JSON and Terraform, the
  name of a resource (`existingSecret: postgres-credentials-v2`).

Severity of a secret found by its name:

| Value | Severity |
| --- | --- |
| Shaped like a secret: letters with digits or symbols, letters in random case | `high` (`critical` for AWS, Azure and Google names) |
| A word in code: `DB_PASSWORD = "supersecret"` | `high`; `medium` for a password of 4 or 5 characters (`"admin"`) and for a value that is the name of a key, an error or a screen (`ACCESS_TOKEN = "myapp_access_token"`) |
| A word, or words joined by hyphens, in a configuration file, with or without quotes: `DB_PASSWORD=supersecret`, `POSTGRES_PASSWORD: postgres` | `medium`: the status is no longer `[OK] SECURE`, but a development default does not fail the scan (`--fail-on high`) |
| A word as a fallback or in a connection string, in code too: `process.env.JWT_SECRET \|\| "secret"`, `amqp://guest:guest@localhost` | `medium` |
| Any literal password, also a word, in a database URL (`postgres://`, `mysql://`, `mariadb://`, `mongodb://`, `redis://`, `sqlserver://`): `postgres://postgres:postgres@db` | `critical`: a local test database needs the marker described below. `medium` in an example file (`.env.example`, `.sample`, `.template`, `.dist`) when the password has only letters (`user:password@localhost`) |

A Google API key (`AIza...`) is `medium` under a name that is no secret name, inside a Firebase configuration
and under a name that says it goes to the browser (`GOOGLE_MAPS_KEY`, `NEXT_PUBLIC_...`): that key is public
by design, so check its restrictions. A reCAPTCHA site key and an Analytics ID (`G-...`) are not secrets.
Neither is the `anon` key of Supabase, a JWT whose payload says `"role": "anon"` and `"iss": "supabase"`: the browser
sends it, and the access rules (RLS) protect the data. The `service_role` key skips those rules and is `critical`.

**Limits of the secret scan.** `[OK] SECURE` says nothing about these (they are those of the built-in rules;
Gitleaks, when installed, warns of more key shapes):

- Files it does not read: XML, HTML, Markdown, notebooks, PowerShell, `.netrc`, `.pgpass`, keystores
  (`.p12`, `.jks`). A file the project's
  `.gitignore` ignores is not read either, unless git tracks it: a local `.env` is not a finding and a
  versioned one is (see [Excluding paths](#excluding-paths) for a project without git).
- A word in an example file (`.env.example`, `.sample`, `.template`, `.dist`), in a translation file,
  under a bare `secret:` of YAML, JSON or Terraform (the name of a resource), under an option such as
  `showPassword` or, in code, as the token or secret of a quoted name
  (`{"client_secret": "supersecret"}`; a password there is reported from 8 letters).
- A secret under a name that says nothing (`AUTH`, `SALT`, `db: ...`) with no published prefix, a
  password of up to three characters, a passphrase with spaces, a value of several lines, a connection
  string written over several lines of one literal, a password passed as an argument
  (`connect("host", "user", "...")`), written inside a command (`redis-server --requirepass ...`,
  `run: DB_PASSWORD=... npm test`) or given as a default by a library
  (`z.string().default("...")`), and `https://user:...@host`, which manuals use as an example.
- Lock files are not searched by name.

**Limits of the dangerous-code scan.** `[OK] SECURE` says nothing about these either (the built-in rules;
Semgrep, when installed, warns of part of them):

- It reads one expression at a time and does not follow a variable: `q = "... id = " + id` is reported where it is
  built, but not `system(cmd)` in Ruby, `Runtime.exec(cmd)` in Java (only when the command itself comes from
  `getParameter`, `getHeader` or similar) or a query that another function returns.
- SQL joined inside a value of a text (`` `${await db.execute("DELETE … " + id)} rows` ``, `"{$db->query("… $id")}"`).
- A text that only goes to the log is `medium` when it is the first argument of a logger with a usual name (`logger`, `log`, `console`,
  `$this->logger`, `Log::`), on a line of its own. After an `if` on the same line or
  inside a format function (`log.info(String.format("delete from … %s", id))`), or on `getLogger(…).info(…)`, it stays `critical`: use the comment described below.
- SQL: a value in brackets or a call of your own around the text (`"… id = " + (id + 1)`, `prefix("SELECT …") + id`).
- SQL: a condition with no `WHERE`, `AND`, `OR` or `HAVING` before it (`$conditions[] = "id = $id"`); a clause that starts
  with `and` or `or` in small letters, unless the variable is named like a query (`sql`, `query`, `where`, `q`); a
  value that stands between quotes with no comparison before it (`AND f('$x')`), with the same exception; `select` in small
  letters with a column renamed without `as` (`select id name from`); in Rails, `joins`, `group`, `pluck`, `exists?`,
  `delete_by` and a string written with `%Q()` or as a heredoc.
- Deserialization outside Python (`unserialize` in PHP, `YAML.load` and `Marshal.load` in Ruby, `readObject` in Java), a file
  included from the request (`include $_GET["page"]`), a value printed without escaping (`echo $_GET["name"]`), a path or a URL
  that comes from the user, and `window.eval(...)`.
- `cors()` of Express with credentials: only `origin: true` and a function whose only answer is `callback(null, true)`. A function with
  a condition is not judged.

**Accepted value.** For a value that is no real secret (a fixture, a public key, a local default), write
a marker in a comment **on the line of the finding**, with the reason beside it:

```js
const url = "postgres://app:app@localhost/app_test"; // redevkit: allow-secret (local test database)
```

- `redevkit: allow-secret` works anywhere in the line; `nosec` works when it opens a comment (`# nosec`,
  `// nosec`, `/* nosec */`, `; nosec`).
- A marker on another line has no effect, and `allow-secret` covers only the secret scan: never a dangerous
  pattern, SQL or configuration finding.
- JSON has no comments: move the value to an environment variable, or exclude the file (from every
  audit) in `.redevkit/audit-ignore`.
- Never mark a credential that works anywhere outside the developer's machine: remove it and rotate it.

**Reviewed pattern.** A dangerous pattern or SQL that a person reviewed and found safe in its context has
its own marker, in a comment on the line of the finding, with the reason in parentheses:

```python
cursor.execute(f"DELETE FROM {TABLE}")  # redevkit: allow-pattern (TABLE is a constant of this file)
```

The finding stays in the report as `low`, with the reason (`accepted`) and its `severity_before`, so it no
longer fails the scan. Without a reason, or outside a comment, the marker has no effect; it never covers a secret or
a configuration finding. Fix the code first: only the user decides that a finding is accepted.

### Thresholds and options of single audits

The orchestrators run these audits with their defaults and do not forward the options
below; pass them when you run the script on its own. An invalid value is a usage error
(exit `2`).

| Script | Option | Effect |
| --- | --- | --- |
| `bundle_analyzer.py` | `--file-warn-kib KIB` | An asset of at least this size (raw, KiB) is a `medium` finding (default `250`) |
| `bundle_analyzer.py` | `--file-fail-kib KIB` | An asset of at least this size is a `high` finding (default `750`) |
| `bundle_analyzer.py` | `--total-js-fail-kib KIB` | All JavaScript assets together of at least this size are a `high` finding (default `2048`). The three limits are whole numbers, `0` or more; `--fail-on` (default `high`) decides which severity fails |
| `lighthouse_audit.py` | `--min-performance`, `--min-accessibility`, `--min-best-practices`, `--min-seo SCORE` | Minimum score of each category, an integer from `0` to `100` (defaults `50`, `80`, `80`, `80`); a lower score fails and is listed in `failed_thresholds` |
| `lighthouse_audit.py` | `--timeout SECONDS` | Time limit of Lighthouse, greater than `0` (default `180`) |
| `security_scan.py` | `--no-external-tools` | The built-in rules only, also when Semgrep or Gitleaks is installed |
| `playwright_runner.py` | `--project DIR` | Project whose `package.json` may declare axe-core (default: the current folder) |
| `playwright_runner.py` | `--no-external-tools` | Do not run the axe-core of the project |
| `i18n_checker.py` | `--strict` | Scan hard-coded UI strings even when no i18n framework or locale file is detected; without it such a project is SKIPPED |
| `playwright_runner.py` | `--timeout-ms MS` | Time limit of the page navigation (until the `load` event) in milliseconds, greater than `0` (default `30000`). The page then gets up to 5 s for its network to go quiet; one that never does, such as a page that polls, is checked as it is |

```bash
<PY> .redevkit/audits/bundle_analyzer.py . --file-warn-kib 150 --file-fail-kib 500 --total-js-fail-kib 1024
<PY> .redevkit/audits/lighthouse_audit.py http://localhost:3000 --min-performance 70 --min-seo 90
<PY> .redevkit/audits/i18n_checker.py . --strict
<PY> .redevkit/audits/playwright_runner.py http://localhost:3000 --timeout-ms 60000
```

`type_coverage.py` has fixed limits. A count above the limit fails (`[X]`, exit `1`); below it,
the count is a warning (`[!]`):

| What | Fails when |
| --- | --- |
| Explicit `any` in TypeScript | More than 10 uses, or more than 25% of the number of TS files when that is higher |
| `@ts-ignore`, `@ts-nocheck` | More than 3, or more than 5% of the number of TS files when that is higher |
| Fully annotated Python functions | Under 40% (a warning from 40% to 64%, and always a warning in a project with fewer than 10 functions) |
| `Any` in Python | More than 50 references, or more than 3 for each Python file when that is higher |
| A TypeScript compiler error, a Python file that does not parse | Always |

### Type check of Vue, Svelte and Astro

Plain `tsc` cannot read `.vue`, `.svelte` and `.astro` files. `type_coverage.py` and
`lint_runner.py` therefore use the checker that the nearest `package.json` names in a script or
a dependency, from `node_modules/.bin`, and still write nothing in the project:

| The project names | Check |
| --- | --- |
| `vue-tsc` | `vue-tsc --noEmit -p` on each `tsconfig.json` and the projects it references |
| `svelte-check` | `svelte-check --tsconfig` on the configurations that include components, `tsc` on the others |
| `svelte-check` with `@sveltejs/kit`, or `astro check` | SKIPPED: these write generated types; run the project's own type check |
| None of them | `tsc`. When its only errors are imports of component files: `vue-tsc` if it is installed, else SKIPPED |

A configuration that imports from referenced projects that are not built is not checked. The
`SKIPPED` line names the errors that may be real, and neither audit passes the type check: build
the references first (`tsc -b`).

A checker that is not installed is SKIPPED, and so is a configuration that extends a generated
file that is missing (`.svelte-kit/tsconfig.json`).

### Test Runner verdict

`test_runner.py` decides from the exit code of the test command and from its output:

| Result | When |
| --- | --- |
| PASS (`0`) | Exit 0 and the output shows that tests ran: a summary of unittest, pytest, Jest, Vitest, `node --test`, Mocha, PHPUnit, Pest, RSpec, Jasmine, Bun, minitest, cargo, Maven Surefire, `dotnet test`, Playwright, `go test -v`, ExUnit, Bats, Catch2, CTest, Bazel, `prove`, Dart and Flutter, gotestsum, Twisted trial, shUnit2, Nette Tester, atoum, kaocha or a generic `N passed` with at least one passed test and no failed one, or, for a format it cannot count, a line that says a test passed (`ok 1`, a check mark, `PASS file`, `*** No errors detected` of Boost.Test) and none of a failed one. A bare count (`Running 12 tests`, `Total tests: 12`, `12 tests skipped`) says nothing about the result and is no sign. The summary or the sign must be printed by the test script itself: what npm's `pretest` and `posttest` scripts print does not count, nor the command line npm echoes, nor the lines of a build, a server or a linter such as `✓ 34 modules transformed`, `✓ Ready in 1200ms`, `✔ Generated Prisma Client` or `✔ No circular dependency found!`. For a format it cannot count, the JSON has `"counts_parsed": false` and zero counts |
| SKIPPED (`3`) | No test command; the `--cmd` executable, the stack's tool (`npm`, `php`, `go`, …) or the declared framework is not installed (`vitest is not installed in node_modules/.bin (run the package install first)`, `phpunit is not installed in vendor/bin (run composer install first)`), or another tool of the `test` script or its hooks waits for the package install; on Windows, a runner inside a project folder whose path holds `%` or `!`; the summary says zero tests ran (`node --test` without test files, or with files that test nothing, `Ran 0 tests`, `[no tests to run]` of `go test`, `No test is available in` of `dotnet test`), that only expected failures (xfail) ran (`no test passed (N expected failure(s), …)`), or that every test was skipped (0 passed, 0 failed and at least one skipped, pending, ignored, incomplete or todo test: `all tests were skipped (N skipped, 0 passed)`); Vitest or Jest found no test file (when the command exits non-zero, only if the message names that exit code: `No tests found, exiting with code 0` followed by another step that fails is a FAIL); pytest or unittest exited 5; or the command exited 0 and printed no test result at all (`"test": "echo ok"`). Run the project's own test command and judge its output |
| FAIL (`1`) | Any other non-zero exit code (exit 5 of a command that is not pytest or unittest included); a recognised summary with failed tests or errors even when the command exited 0 (a wrapper script that loses the exit code: the observed failures take precedence; every summary of the output is added up, so a red suite followed by a green one is still red); a failure line of any known runner in an output that exited 0 (`FAILURES!`, `FAILED (failures=1)`, `ℹ fail 1`, `1 failing`, `not ok 3`, `--- FAIL:`, `FAIL src/a.test.js`, `5 specs, 2 failures`, `Executed 5 of 5 (2 FAILED)`, …), even when the summary the runner parsed is green, or when `pretest` or `posttest` printed it; and a timeout |

Details:

- Detection (no `--cmd`) tries the stacks in order: Node, PHP, Python when it has a manifest
  (`pyproject.toml`, `requirements.txt`, `setup.py`, `setup.cfg`, `pytest.ini`, `tox.ini`,
  `Pipfile`) and test modules, a pytest declaration or Django's `manage.py`, Go, Rust, .NET,
  Ruby, Java (Maven), then any other Python project: one with only a manifest, or without one
  but with test modules, a pytest declaration (`conftest.py`, `requirements-dev.txt`) or
  Django's `manage.py`. A manifest without
  tests lets the next stack try: a Laravel `package.json` without a test script does not hide
  PHPUnit, a helper `requirements.txt` does not hide `go.mod`. Gradle is recognised but SKIPPED: it prints no test result by
  default, so declare a command whose output shows them. Several `.sln` (or several
  project files without a solution) at the root are SKIPPED: declare the command.
- Detection runs one stack. When the project also has the tests of another one that the detected
  command does not name (a Laravel or Django project whose `package.json` has a `test` script), the
  run prints `SKIPPED (phpunit suite found, but the detected test command does not name it: ...)`,
  the JSON lists it in `suites_not_run`, and the verdict covers only the command that ran. Declare
  one command that runs every suite (`--cmd`, `tech.md`).
- The same notice names `playwright` or `cypress` when the project has its configuration and tests and the
  command does not start it: `npm test` runs Vitest, and the browser tests are in `test:e2e`. It looks for the
  configuration in the root, in each package up to two folders deep (`playwright (apps/web/)`) and up to two
  folders below them, and this notice also comes with a declared command. To run that suite, give its command:
  `test_runner.py apps/web --cmd "npm run test:e2e"`. Only the scripts of `package.json` and `composer.json` are read: when a
  Makefile, a shell script or a container starts the suite, the output of the run shows it (`Running 9 tests
  using 4 workers`, `(Run Starting)`) and there is no notice. Limits: a reporter that prints no such line
  (`json`, `junit`) leaves the notice, which never changes the verdict.
- With `--paths`, Vitest and Jest say nothing about a file they do not collect. When fewer files ran than were
  asked for, the run prints `SKIPPED (N of the M files of --paths did not run: ...)` and the JSON has
  `paths_not_run`: the PASS covers only the files that ran.
- The same notice names the suite of a subfolder that the command does not reach, with its folder:
  `pytest (backend/)`, `npm test (apps/web/)`. To run it alone, give the runner that folder as the
  project: `test_runner.py backend`. It looks in the folders right below the root and in those below
  `apps`, `packages`, `services`, `libs`, `modules`, `projects`, `crates` and `src`, never in samples
  (`examples`, `demo`, `templates`, ...), dependencies or build output. There is no notice when the
  command names the folder or its package, itself or in a script it starts (`cd backend && ...`,
  `--prefix backend`, `make test`); when it goes through the packages and this is one (`npm test
  --workspaces`, `pnpm -r`, `yarn workspaces`, Turborepo, Nx, Lerna); or when the runner of the root
  collects the folder (pytest, Vitest, Jest, `bun test` and `node --test` without a path or a
  configuration that leaves it out). Limits: the configurations are read as text, so there may be a
  notice too many (a script that loops over `packages/*`, `nx affected:test`, `deno test`, a Mocha pattern): it
  never changes the verdict. A suite deeper than
  that, and a root without a test command of its own, get no notice; a declared command (`--cmd`)
  gets one only for a browser suite.
- unittest and Django do not run test functions, plain `Test` classes, `*_test.py` modules or, for
  unittest, folders its discovery does not reach. When the project has some and pytest is not installed, `suites_not_run`
  names `pytest`.
- A test that failed and passed in a retry of Playwright (`flaky`) keeps the verdict: it counts as
  passed, the run prints `FLAKY: N test(s) ...` and the JSON has the number in `tests_flaky`. It is not
  a green test: report it. The retries of other runners are not counted.
- Go is detected as `go test -v`: without `-v`, `go test` prints `ok <package>` also when every test
  called `t.Skip`. A declared `go test ./...` therefore passes such a package; put `-v` in it.
- `node --test` reports a file that registers no test as one passed test with the name of the file.
  The runner leaves it out of the counts when the file has no code that checks something
  (`assert`, `expect`, a `throw` in a test file), by itself or through a file of the project that it
  loads (`import "./suite.js"`) or calls (`check()`).
- `prove` without `-v` and Bazel without `--test_summary=detailed` do not say which tests were skipped
  inside a file or a target: it counts as passed.
- `dotnet` prints its summary in the OS language; the runner sets
  `DOTNET_CLI_UI_LANGUAGE=en` and `VSLANG=1033` (a `NAME=value` word of `--cmd` overrides
  them) so the counts stay readable. It also sets `npm_config_loglevel=notice`: npm 12 hides
  the line that separates `pretest` from `test` when an `.npmrc` asks for less. With
  `npm test --silent` that line is missing, and the output of the hooks counts. And it sets
  `NX_DEFAULT_OUTPUT_STYLE=static`: otherwise Nx may show only how many tasks succeeded.
  `PYTHONIOENCODING=utf-8` keeps the accents that Python tests print on Windows.
- Task runners (Turborepo, Nx, Lerna, `pnpm -r`, concurrently, docker compose) put a name before
  each line they relay (`web:test:`, `packages/web test:`, `[0]`, `web-1  |`). The names,
  and time stamps, are removed and each script is read on its own; the counts are added up. Only
  the test tasks show that tests ran: not the `build` that Turborepo runs before them, nor the
  number of tasks (`Tasks: 2 successful`). When no package has a test, the run is SKIPPED.
- PHPUnit exits 0 with `No tests executed!`: SKIPPED (`no tests found`). So are Vitest, Jest, Mocha, Bun, AVA and
  Jasmine without a test file. The `Error: No tests found` of Playwright is a failure: a spec that cannot be
  loaded prints it too.
- The scripts run with npm, or with the only manager that `devEngines.packageManager` accepts (`pnpm init` writes
  it): npm refuses them there. That manager missing is SKIPPED.
- Python: unittest discovery starts in every supported location that holds a `test*.py`:
  the root when it holds one or a package below it does (`tests/` with `__init__.py`,
  `mypkg/tests/`: from the root unittest enters packages only, at any depth), and each of
  `tests/` and `test/` that is not a package (from the root unittest would not see them,
  and failing tests would look like "no tests found"). One location runs `discover -v`
  (`-s tests` for a folder); several run one after the other, each `discover -v -s <start>
  -t <start>` in its own process (`Running: … -c "<unittest discover -s START, one process
  per start>" . tests test`; the `<...>` label stands for a script of the runner, and `--cmd`
  refuses it with exit `2`), so a start never imports the modules of another
  (`tests/helpers.py` and `test/helpers.py`). Each start prints its own summary and the
  counts are added up; the exit code is 1 when a start failed, 5 when no start ran a test.
  A folder below `tests/` or `test/` that holds a `test*.py` and that no start reaches (a
  `tests/unit/` without `__init__.py`) is a start of its own, so its tests are never skipped
  in silence (hidden folders, `__pycache__`, `node_modules` and `fixtures` are not entered).
  With `--paths`, each file is imported as discovery imports it, from the closest folder above
  it that is not a package (`import helpers` finds `tests/helpers.py`), one process per folder.
- Windows: a `.cmd` or `.bat` command (`npm.cmd`, a project script) runs through cmd.exe, so
  every argument that holds `& | < > ^ ( )` is passed quoted (a test file named `t&ver` no
  longer runs `ver`), and an argument that holds `%`, `!`, `"` or a line break, which cmd.exe
  expands even inside quotes, is a usage error (exit `2`) before anything runs. When the
  command itself lies in a folder with such a character, the run is SKIPPED: no argument can
  be corrected, the project folder has to be renamed.
- pytest is the Python runner when the project declares it: `pytest.ini`, `conftest.py`,
  a pytest section (`[tool.pytest.ini_options]`, `[tool:pytest]` in `setup.cfg`, `[pytest]`
  in `tox.ini`), or `pytest` (or a `pytest-*` plugin) as a requirement in
  `requirements*.txt`, the `pyproject.toml` dependency lists (`project.dependencies`,
  `optional-dependencies`, `dependency-groups`, Poetry, PDM, Hatch, uv), `setup.cfg`
  options, `tox.ini` `deps` or the `Pipfile` packages. The word in a comment or in another
  tool's name (`flake8-pytest-style`) does not count. A test module that imports pytest
  declares it too. Without a declaration the runner is unittest, whether pytest is installed or
  not, with one exception: when some tests are invisible to unittest (test functions, `Test`
  classes without a base, `*_test.py`, folders its discovery does not reach) and pytest is
  installed, pytest runs them, with `python_files` widened to `test*.py *_test.py` so that it
  leaves out nothing unittest would run.
- Django: a root `manage.py` that names `DJANGO_SETTINGS_MODULE` (or imports `django`) in a
  project that does not declare pytest runs `manage.py test --noinput`, which loads the settings
  and creates the test database. It is SKIPPED when the project's interpreter has no Django.
  `--paths polls/tests.py` becomes the label `polls.tests`.
- Node: the `test` script decides which framework runs, not the dependency list (Jest may be
  declared while the script is `node --test`, or Vitest only in the root of the workspace).
  `npm run other` is followed. `--paths` and
  `--coverage` use Vitest or Jest only when that is the one command of the script: in
  `vitest run && node last.js` the files would go to `last.js`, so the whole suite runs. For
  `--paths` the same holds for `vitest run src` and `vitest --run src`, which add the files to
  the folder. A script that reaches the framework through `npm run other` without `--`, or that
  turns coverage off, runs without coverage.
- Numbers in the title of a passing test (`✔ shows 1 failed login`) or in a log line that goes
  on as a sentence (`3 failed retries simulated`) are not results. A line such as `1 failed,
  1 imported` may be either. It is a log line when a known runner printed its own summary in the
  same script, with passed tests and no failed one: then only a line in the shape of a runner's
  report is a failure (`2 failed, 1 passed`, `ℹ fail 1`, Playwright's `1 failed` above the list of
  tests), and only of that runner when the command runs nothing else (`node --test`, `pytest`).
  In every other case it is a failure.
- An output with several summaries of the same runner (several unittest starts, a script
  that runs one suite after another) counts all of them: unittest, pytest, Jest/Vitest,
  `node --test`, mocha, Bun, PHPUnit, Pest, RSpec, Jasmine, minitest, cargo, Maven Surefire, `dotnet`,
  Playwright, `go test -v`, ExUnit, Bats and generic (`N passed`, `N failed`) summaries are added up, so a failure printed before a
  later green summary still makes the run FAIL.
- Node: `node_modules/.bin` is also looked up in the parent folders (workspaces).
- The console shows the last 40 lines of the output (failures and the summary are at the
  end); `--log FILE` keeps all of it.
- The JSON at the end of the output has `status` (`passed`, `failed`, `skipped`,
  `timeout`), `timed_out`, `exit_code`, `duration_seconds`, `tests_run`, `tests_passed`,
  `tests_failed`, `tests_skipped`, `tests_flaky`, `counts_parsed`, `coverage`, `scope`, `reason` (unless
  passed), `suites_not_run` and `paths_not_run` (each only when there are any) and `log` (with `--log`). `tests_run` is the
  total: passed, failed, skipped and expected failures, in every format. A run skipped before any command started (no test command)
  has the same keys, with `exit_code` and `scope` null and zero counts. The `Tests:` line adds
  `, N skipped` when the runner reported skipped tests; `tests_skipped` counts
  the skipped, pending, ignored, incomplete and todo tests, which are never counted as passed.

## Tests

The regression tests live in `test-audits/` of the
[REDEVKIT repository](https://github.com/Reprograme/redevkit): one module per fixed bug or review
round (`test_<id>_*.py`), with fixtures, when needed, in `test-audits/fixtures/<id>/`:

```bash
python -m unittest discover -s test-audits -v
```
