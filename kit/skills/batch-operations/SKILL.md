---
name: batch-operations
description: Safe renames, bulk edits and migrations across files - preview, execute, verify.
---

# Batch Operations

> Apply consistent changes across many files at once. One pattern, many targets.

## When to Use

**Good for:**

- Renaming a function/component across all files that use it
- Adding an import to every file in a directory
- Updating version numbers across package files
- Applying the same code pattern to multiple similar files
- Migrating from one API to another across the codebase
- Adding/removing a field from all similar data structures

**Not for:**

- Single-file edits (edit directly)
- Unique changes per file (handle individually)
- Changes that need per-file judgment (split by domain and delegate, see below)

## Batch Operation Protocol

### Step 1: Define the Pattern

```text
What:     [exact text/pattern to find]
Replace:  [exact replacement text]
Scope:    [file glob pattern, e.g., "src/**/*.tsx"]
Exclude:  [files to skip, e.g., "**/*.generated.*"]
```

### Step 2: Preview Before Executing

```bash
# Find all affected files FIRST (-w: whole words, so getUser does not match getUserName)
grep -rlw "oldPattern" src/ --include="*.ts" --include="*.tsx"

# Count matching lines
grep -rcw "oldPattern" src/ --include="*.ts" --include="*.tsx" | grep -v ":0$"

# Show context for each match
grep -rnw "oldPattern" src/ --include="*.ts" --include="*.tsx"
```

```powershell
# PowerShell, where grep may not exist: the same preview (5.1 and 7)
Get-ChildItem -LiteralPath src -Recurse -File |
  Where-Object { $_.Extension -in '.ts', '.tsx' } |
  Select-String -CaseSensitive -Pattern '\boldPattern\b'
```

Add the `Exclude` files of Step 1 to **every** command below and above, or the batch changes them:
`--exclude="*.generated.*"` on `grep`; `! -name "*.generated.*"` before the first `-exec` of
`find`; `-and $_.Name -notlike '*.generated.*'` inside the PowerShell `Where-Object`.

Use the same globs and the same word boundaries in every step. Drop the boundaries (`-w`, `\b`)
only for a pattern that starts or ends with a symbol, or that must match inside words.

> **NEVER batch-modify without previewing first.** Show the preview to the user, or as a
> subagent return it to the caller (shared question protocol). A batch
> that deletes code or touches many files outside the current feature is a destructive action
> (gate G4): stop and get explicit confirmation.

### Step 3: Execute the Batch

For text replacements:

```bash
# Linux, Git Bash (GNU sed). The grep keeps sed off files without the pattern; -b keeps CRLF,
# which sed in Git Bash otherwise turns into LF in every file it opens
find src \( -name "*.ts" -o -name "*.tsx" \) -exec grep -qw "oldPattern" {} \; -exec sed -i -b 's/\boldPattern\b/newPattern/g' {} +

# macOS (BSD sed: other -i syntax and other word boundaries)
find src \( -name "*.ts" -o -name "*.tsx" \) -exec grep -qw "oldPattern" {} \; -exec sed -i '' 's/[[:<:]]oldPattern[[:>:]]/newPattern/g' {} +
```

```powershell
# Windows (PowerShell 5.1 and 7): rewrite only files that match; -cmatch/-creplace are
# case-sensitive regex like grep/sed (plain -replace ignores case). Reads everything before the
# first write, and stops (exit 1) with no file changed when one is not valid UTF-8
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false, $true
$files = Get-ChildItem -LiteralPath src -Recurse -File |
  Where-Object { $_.Extension -in '.ts', '.tsx' }
$changes = foreach ($file in $files) {
  try { $text = $utf8.GetString([IO.File]::ReadAllBytes($file.FullName)) }
  catch { throw "Not UTF-8, no file was changed: $($file.FullName)" }
  if ($text -cmatch '\boldPattern\b') {
    @{ Path = $file.FullName; Text = $text -creplace '\boldPattern\b', 'newPattern' }
  }
}
foreach ($change in $changes) { [IO.File]::WriteAllText($change.Path, $change.Text, $utf8) }
```

Do not shorten the PowerShell script:

- `Get-Content $file.FullName` and `Get-ChildItem -Path` read `[id]` or `[locale]` (route folders)
  as a wildcard: they miss the file or return **another** one, whose content then overwrites the
  route file. Use `-LiteralPath` or .NET calls.
- `Set-Content -Encoding utf8` would add a BOM on Windows PowerShell 5.1 to every file it
  writes, including files with no match. The script keeps the BOM of a file that has one.

All three keep CRLF, so in a CRLF file a pattern anchored at the end of the line must allow for the
CR: `foo\(\r\?\)$` → `bar\1` in GNU sed, `(?m)foo(?=\r?$)` in PowerShell. The sed of macOS does not read
`\r` or `\?`: there, let the shell write the CR, `sed -i '' -E $'s/foo(\r?)$/bar\\1/'`.

Prefer the file-editing tool when the file count allows it. Encoding rules for shell writes:
`{{SKILL:powershell-windows}}` (section 2, "Encoding").

For structural changes (adding imports, wrapping code):

- Use the editor tool on each file instead of regex
- Process files in a consistent order (alphabetical or by dependency)

### Step 4: Verify the Batch

```bash
# Confirm no missed instances (should return nothing)
grep -rlw "oldPattern" src/ --include="*.ts" --include="*.tsx"

# Confirm replacements are correct
grep -rnw "newPattern" src/ --include="*.ts" --include="*.tsx" | head -5

# Run tests and build to catch breakage
npm run test
npm run build
```

In PowerShell, run the Step 2 preview again, once with each name.

Report the commands you ran and their observed results. Never claim the batch is done without
that evidence.

## Splitting a Large Batch Across Subagents

Delegate only when the files split into **disjoint groups** (no file in two groups) and each
group needs judgment that a regex cannot provide. Otherwise run the batch yourself: one
mechanical pass is faster and easier to verify.

1. Run Step 1 and Step 2 yourself and list every affected file.
2. Partition the files into disjoint groups (by directory or domain). Never let two workers
   edit the same file.
3. Give each worker the exact pattern, its file list, the exclusions and the verify command.
4. Wait for every worker, then run Step 4 yourself over the whole scope. You own the synthesis
   and the final evidence.

{{#claude}}
Each group goes to a subagent through the Agent tool, one call per group, sent in the same
message so they run concurrently. Pick the persona that owns the domain, for example:
{{DELEGATE:frontend-specialist}}.
{{/claude}}
{{#both}}
On Codex:
{{/both}}
{{#codex}}
Each group goes to a subagent with `spawn_agent`, one per group, then wait for all of them
before verifying. Pick the persona that owns the domain, for example:
{{DELEGATE:frontend-specialist}}.
{{/codex}}
{{#both}}

On Antigravity:
{{/both}}
{{#antigravity}}
Each group goes to a subagent with `invoke_subagent`, one call per group, all in one message so
they run in parallel; then wait for all of them before verifying. Pass the persona that owns the
domain as `TypeName`, for example `frontend-specialist` (`.agents/agents/frontend-specialist.md`).
{{/antigravity}}

Subagents never ask the user: they return open questions to you, and you decide or ask.

## Common Batch Patterns

| Operation | Command pattern |
| --- | --- |
| **Rename import** | Find all `import { X }` → replace with `import { Y }` |
| **Update version** | Find `"version": "1.0"` → replace across all package.json |
| **Add export** | Append `export { X }` to all index files |
| **Remove deprecated** | Find `deprecatedFn()` → replace with `newFn()` |
| **Add header** | Prepend license header to all source files |
| **Type migration** | Find `interface X {` → replace with `type X = {`, only for interfaces without `extends`, generics or repeated (merged) declarations; edit the others file by file |

## Safety Rules

1. **Preview first** — always show affected files before modifying
2. **Git safety** — ensure a clean working tree (commit or stash first, with the user's consent)
3. **Review tests separately** — a rename must include the tests that use the name; assertions
   that need a different change are edited one by one
4. **Verify after** — run build + tests after every batch operation
5. **Report changes** — list every file modified with a change summary

## Related Skills

| Need | Skill |
| --- | --- |
| Which files a change really affects (large repos, optional tool) | `{{SKILL:code-review-graph}}` |
| Multi-domain coordination | `{{SKILL:redevkit-orchestrate}}` |
