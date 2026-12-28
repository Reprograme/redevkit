---
name: lint-and-validate
description: Run linters, type checks and static analysis per ecosystem. Use after code changes, before calling work done.
---

# Lint and Validate

> Before reporting a task done, run the project's own lint and type-check for the code you
> changed and show the commands with their observed results.

## When Checks Run

One rule for tests and audits:

- **During implementation (light verification):** the project's own build, type-check, lint
  and the tests you touched, with the commands from `.redevkit/memory/tech.md`. Not the audit
  scripts, except one that the task's VERIFY names (below).
- **Test scope:** the spec's tests in `{{CMD:redevkit-test}}` step 3, the whole suite in
  `{{CMD:redevkit-verify}}` step 1.
- **Test execution, in both:** Python found → `.redevkit/audits/test_runner.py` per
  `.redevkit/audits/README.md` (exit `3` → the `tech.md` test command); no Python → the
  `tech.md` test command.
- **Audits** (`.redevkit/audits/*.py`): inside `{{CMD:redevkit-verify}}` step 4, as one
  orchestrator run (`checklist.py` or `verify_all.py`); the test command runs only
  `test_runner.py`. Anywhere else, run a single audit script, never an orchestrator, and only
  when:
  - the VERIFY of the task at hand names it (a Convergence task that fixes a finding of that audit,
    or the page audits task of the Polish phase): judge only the files the task touches, which for
    the page audits task are the files of its feature. A finding in another file is
    reported; it neither blocks the task nor gets fixed in it, the verify triages it;
  - `{{CMD:redevkit-debug}}` reproduces or confirms a bug that this audit reported;
  - it is a scan of `{{SKILL:vulnerability-scanner}}` › Automated Scans in a case that section
    allows (a security review the user asked for, the post-quantum inventory);
  - it is a read-only check of the `{{CMD:redevkit-deploy}}` pre-flight (step 2).

## Procedures by Ecosystem

Prefer the project's own scripts (`package.json`, `pyproject.toml`, `Makefile`) and the
commands recorded in `.redevkit/memory/tech.md`. The commands below are the usual defaults.

### Node.js / TypeScript

1. **Lint/Fix:** `npm run lint` or `npx --no-install eslint "path" --fix`
2. **Types:** `npx --no-install tsc --noEmit`. Next.js App Router without a build yet: run
   `npx --no-install next typegen` first, or `LayoutProps` and `PageProps` are unknown names
3. **Security:** `npm audit --audit-level=high`; in a pnpm project `pnpm audit --audit-level high`
   (without a `package-lock.json`, npm stops with `ENOLOCK`: no result, not a finding)

In a pnpm project, run the tools with `pnpm exec <tool>`: npm and its runner refuse a project whose
`devEngines` asks for pnpm (`EBADDEVENGINES`).

Run a Node tool only when the project has it (`node_modules/.bin/<tool>`, its own or a parent
folder's), and always with `--no-install`: without a terminal, plain `npx` downloads a missing
package without asking (`tsc` on npm is not the TypeScript compiler), and `--no-install` still runs
a stray copy from the npx cache. A tool that the project declares but has not installed: install the
project's dependencies per `tech.md` first. A tool that it does not declare is
`SKIPPED (<tool> not installed)`: never install one for a check.

### Python

1. **Linter (Ruff):** `ruff check "path" --fix`
2. **Security (Bandit):** `bandit -r "path" -ll`
3. **Types (MyPy):** `mypy "path"`

## The Quality Loop

1. **Write/Edit code**
2. **Run the checks:** for example `npm run lint`, then `npx --no-install tsc --noEmit`. Run each
   check as a command of its own, with no `echo $?` after it and no pipe into `tail`: the tool
   already reports a command that fails, and a pipe hides the failure
3. **Analyze the report:** errors first, then warnings
4. **Fix and repeat:** code with failing checks is not done

## Error Handling

- If `lint` fails: fix the style or syntax issues immediately.
- If `tsc` fails: correct type mismatches before proceeding.
- If no tool is configured: check the project root for `.eslintrc`/`eslint.config.*`,
  `tsconfig.json`, `pyproject.toml` and suggest adding one. That check is
  `SKIPPED (not configured)`, named in the report, and does not block done. Do not report "lint
  passed" when no linter ran.
- If the dependency audit (`npm audit`, `pnpm audit`, ...) or `bandit` reports a problem that the change did not introduce: report it; it
  neither blocks done nor gets fixed here.

**Strict rule:** no code is reported as "done" while a check that the project has fails or was not
run (except the dependency and `bandit` findings that § Error Handling lets pass), and every check
that ran is reported with evidence.

## Audits

When they run: § When Checks Run.

| Audit | Purpose |
| --- | --- |
| `lint_runner.py` | Unified lint and type check (detects Node.js or Python and runs the matching tools) |
| `type_coverage.py` | Type-safety check: compiler output when available, otherwise escape hatches such as `any` and `@ts-ignore` |

Both orchestrators already run these two. To re-check one finding alone, run
`.redevkit/audits/lint_runner.py <project_path>` and
`.redevkit/audits/type_coverage.py <project_path>` with the Python interpreter detected per
`.redevkit/audits/README.md`. If no Python is available, both audits are
`SKIPPED (no Python)`: say so and fall back to the project's own commands listed above. Never
report a skipped audit as PASS.
