# Code state

The code state ties a test or verify run to the exact code it ran on. The test and verify
commands record it in the **Code state** table of their report run; the verify command (step
1, to reuse a test run), the status command and the deploy command recompute it and compare.

Two code states are the **same** when their **Tree fingerprint** is equal. The fingerprint is
a hash of the contents of the project's files, so it changes whenever a file is added,
removed, renamed or edited, tracked by git or not, and it does not depend on the shell or on the
commit history. A commit made after a run does not change it, except one that adds files that did not
count while untracked: a new file under `vendor/`, `build/` or `dist/`. Two fingerprints are comparable only
when both were computed the same way: the `Files hashed:` line of the script names it
(`git ls-files …`, or `directory walk …` without git). After a `git init` the same files may give
another fingerprint, which reads as different code.

## Scope

The fingerprint covers the project's code. It never covers `.redevkit/`, `specs/` or the agent
folders (`.claude/`, `.agents/`, `.codex/`) at the project root: reports and memory are written
after a run and must not make the code look changed. Dependencies, build output and generated
reports are left out too (what git ignores, plus the shared defaults of
`.redevkit/audits/README.md` › Excluding paths: search that heading and read only that section),
unless git tracks them. In a git repository a tracked file always
counts, even when `.gitignore` matches it; an ignored file that is not tracked (`.env`) never does.

- **Case of the reserved folders.** When the file system of the project folder ignores case
  (Windows, macOS by default; the script probes the folder instead of assuming it from the
  OS), the reserved names match in any case: `SPECs/` is the `specs/` folder the kit writes
  to, so a report written there never changes the code state. On a case-sensitive file
  system `Specs/` is a different folder from `specs/` and may hold code, so it stays in.
- **Git submodules.** A checked-out submodule counts with its own files (tracked plus
  untracked, not ignored), under its path: an uncommitted edit inside it and a checkout of
  another revision both change the fingerprint. A submodule that is not checked out counts
  with the commit the index records for it. The recorded commit of a checked-out submodule
  is not hashed: like any commit made after a run, staging or committing a submodule bump
  does not change the code state (its content already did).
- **Nested git repositories.** An untracked folder with its own `.git` that is not a
  submodule (a clone that was never added) counts like a checked-out submodule: with its own
  files (tracked plus untracked, not ignored), under its path, so an edit inside it changes
  the fingerprint. A folder whose files cannot be listed (a nested repository git cannot
  read, a folder the script cannot open) or a file that cannot be read (locked, no permission) is
  never left out in silence: the Tree fingerprint
  is `n/a (code state unavailable: cannot list <folder>/ …)`, or `cannot read <file> …`, and `--expect` prints
  `Compare: DIFFERENT (code state unavailable: …)` (exit 1). Free the file, repair the folder, or add it to
  `.gitignore` when it is not code, and run the script again.
- **Executable bit.** A file whose git index mode is `100755` counts as executable (an
  untracked file, or any file without git: its execute bit, on a POSIX file system only;
  Windows has none), so `chmod +x` followed by `git add`, or `git update-index --chmod=+x`,
  changes the fingerprint. A file that is not executable is hashed as before: the
  fingerprint of a project without executable files is the one older kit versions recorded.

## Record (test and verify)

Run from the project root, right after the suite (the verify command: when it writes its
report, with `--expect <Tree fingerprint of the test run it used>`). `<PY>` is the interpreter found as
`.redevkit/audits/interpreter.md` describes. The script is read-only.

```bash
<PY> .redevkit/audits/code_state.py .
```

**The runner already hashed the tree.** After the suite, `test_runner.py` prints a
`Tree fingerprint: sha256:…` line (the last one before its JSON), the same that `code_state.py .`
gives for the code as the run left it. When the last test run of this command printed it and no file
changed since (no test generated or corrected after it, no command that writes), that is the
fingerprint of this run: do not run `code_state.py` for it. Fill the other rows from
`git rev-parse HEAD`, `git branch --show-current` and
`git status --porcelain --untracked-files=normal`, sent in one message. Without that line (a run
without the runner, a subfolder given as the project, a tree that takes too long to hash in passing,
a code state that is unavailable), and whenever a file may have changed, run the script as above.

The verify command edits no code after step 1, but a build or a lint script may. When both
fingerprints are `sha256:…` and they are `DIFFERENT`, the tests ran on other code: say which files changed
(`git status`, `git diff`), run the suite of step 1 once more on the code as it is now, and record that run
with the new fingerprint: it is the test evidence, and nothing else runs again. With an `n/a` on either side there is
nothing to compare: record it with its reason and go on.

Copy its lines into the Code state table of the run: Commit (HEAD), Branch, Working tree,
Changed files and Tree fingerprint (`sha256:…`).

- Not a git repository: Commit (HEAD) is `n/a (not a git repository)`, Branch and Working tree
  are `n/a`; the Tree fingerprint is still computed.
- No commit yet: Commit (HEAD) is `none`.
- No Python interpreter: the Tree fingerprint is `n/a (no Python interpreter)`. Fill Commit
  (HEAD), Branch and Working tree from `git rev-parse HEAD`, `git branch --show-current` and
  `git status --porcelain --untracked-files=normal` when git exists.

## Compare (verify step 1, status, deploy and the Unverified list)

Give the recorded fingerprint to the script; it prints `Compare: SAME` (exit 0) or
`Compare: DIFFERENT` (exit 1):

```bash
<PY> .redevkit/audits/code_state.py . --expect sha256:<recorded fingerprint>
```

- A fingerprint that starts with `n/a` is never the same as anything, and neither is a run
  recorded without a Tree fingerprint (reports written by an older kit version).
- Commit (HEAD), Branch and Working tree are context for the reader: they never decide the
  comparison.

## Scenario table of an earlier run

The single definition; step 1 of `redevkit-test` (both scopes) and step 1 of `redevkit-verify` refer
here. The fingerprint does not cover `specs/`, and a test that still exists may no longer be the one
that was judged. A row of the **Acceptance-scenario coverage** table of the latest run of this
feature's `test-report.md` is **kept** only when both hold; a row you cannot prove is mapped again:

- **Same scenario.** Its ID is still in `spec.md` or `quickstart.md`, and its text is not newer than
  the run: no `### Session` under Clarifications, no subsection under Enhancements and no
  `Enhancement` phase of `tasks.md` dated after the day of the run touches it. With one dated on that
  same day (the date has no time), or a text with no date at all, compare the wording of the row with
  the scenario as it reads now. Content that waited for approval and was approved since is new.
- **Same test.** The row is `PASS`, or `FAIL` by a `product-defect`; the test file and the test name
  still exist; and the file did not change since the run. It did not when the Tree fingerprint of the
  run is the current one (§ Compare prints `SAME`: no file changed at all). Otherwise it did not when
  no `fix.md` of a bug of this feature written after the run (**Fixed**, or **Corrigido em** in
  pt-BR, on the day of the run or later) and no later run (`test-report.md`, or the tasks a
  `verification.md` run appended) names it as changed, and its modification time is earlier than the
  date and time of the run (`ls -l`, or `Get-ChildItem` in PowerShell: one call for all the files; a
  time you cannot read counts as changed). A file that also holds the test of a row to map again is
  read whole: all its rows are judged again.

A `SKIPPED (needs a person)` row is kept while its scenario is the same; `SKIPPED (tool missing: …)`
needs its evidence of absence again; `SKIPPED (waiting for approval)` is kept only while all of it
still waits. `MISSING`, the other failure classes and every scenario ID with no row are mapped. The
assertions of a new or changed test are always judged: a kept row saves the reading, never the run.

The table **still describes the spec** when every scenario ID of `spec.md` and `quickstart.md` has a
row and every row is the same scenario. The verify command reuses a whole run only then.

## Deploy reference run

The single definition; the deploy command and its template refer here. Look only at the active
feature. When there is none, or no task of its `tasks.md` is `[X]` or `[!]` (nothing was built for it, so
the code is still the one an earlier feature's verify judged), "the active feature" in this section
means the feature whose `verification.md` has the most recent run of all (never one that
`changelog.md` records as `abandoned:`); name it in the report. The project's own
`specs/verification.md`, with its `specs/test-report.md` (a verify without a feature), counts as one of
them here. In
that case a `FAIL` on `active.md` › `- Test:` later than that run also blocks, as item 3 says.

1. **Reference:** the latest run of the active feature's `verification.md`. A test run never
   is the reference: the test command runs the spec scope only, and only the verify runs the
   whole suite with the convergence and the audits.
2. It must be `converged+verified`, and `active.md` › Last results › `- Unverified:` must be
   `none` (rules in [loops](loops.md)). No verify run, another verdict or
   a feature still listed as Unverified → `BLOCKED`: require `redevkit-verify`.
3. No later red test: every run that the active feature's `test-report.md` has after the test
   run the reference names in its Test evidence (the file is append-only, so they came later)
   must be `PASS`. A `FAIL` run there → `BLOCKED`, even on the same code: that verify no longer
   holds (the test command also marks `- Verify:` in `active.md` as `invalidated by test
   FAIL`); require a new `redevkit-verify`.
4. Same code state as the reference → every row of the Preconditions table is `OK`. A
   different code state → `BLOCKED`: the current code was not verified; require
   `redevkit-verify`.
5. The code state cannot be computed (no Python interpreter): `BLOCKED` with the reason
   `code state unavailable`. Running the verify again does not change that: ask the user to
   install Python 3.9 or newer, or to override stating that the code did not change since the
   reference run.
