---
name: redevkit-memanager
description: Recall, save, sync, search and prune .redevkit/memory. Use for 'remember this', 'update memory' or memory questions.
short-description: Project memory - recall, save, sync, search
---

# REDEVKIT memory manager

**Input:** {{ARGS}}

Paths are relative to `.redevkit/memory/`. Write memory in `{{LANG}}`; answer in the user's
language.

## Route the input

| Input or caller | Operation |
| --- | --- |
| Command start; end of a modifying one | **recall**; **save** (state) |
| "remember this", "lembre disso", "anote isso", "save to memory" | **save** (one fact) |
| "update memory", "atualize a memória", "UMB" | [sync](references/maintenance.md) |
| "what do we know about X?", "o que sabemos sobre X?", "search memory" | [search](references/maintenance.md) |
| `{{CMD:redevkit-status}}`, "memory report", empty input (then offer sync) | [report](references/maintenance.md) |
| `{{CMD:redevkit-new}}` without `.redevkit/memory/` | [bootstrap](references/bootstrap.md), then [import](references/legacy-import.md) if any |

Also: [structure](references/structure.md),
[doctor-contract](references/doctor-contract.md).

## Recall

1. No `MEMORY.md`: say so in one line, recommend `{{CMD:redevkit-new}}` and create nothing.
2. Read only the memory files the calling command lists, each once and whole, all in one
   message{{#claude}}, with one Read call per file: a shell loop or a `cat` of several files is often
   refused, and the edit at the save then needs a new Read{{/claude}}. Without a command or list,
   read `MEMORY.md`, `constitution.md` and `active.md`.{{#claude}} When the import already shows
   `MEMORY.md`, do not read it to recall, even if listed.{{/claude}}
3. Never read the whole folder, nor `changelog.md`, to recall: the save opens the part it edits.
   Open a file outside the list only when an index entry is relevant to the task (`tech.md`:
   stack, setup, commands). Steps, phases and saves that need more still read it.
4. Apply silently (recite only when asked); check pending markers and inconsistencies.
5. Emit the 📖 line.

This recall also serves the save: reopen a file you read only when an edit is refused, after a
compaction, or when another agent changed it.

**The repository wins** for facts it shows: report a contradiction at once, reconcile at save.
Never silently rewrite a contradicted invariant or constitution principle: report it (G3), ask.

**Pending interview** markers (`<PENDING INTERVIEW — reason>`,
`<PENDENTE DE ENTREVISTA — motivo>`): the session's first modifying command that
finds them asks one short round first ([bootstrap](references/bootstrap.md)); in `--auto` or
non-interactive runs they stay.

## Save

**State**, only what the command changed:

- `active.md`: **Active feature** (`specs/NNN-name`, phase), Where we are, Recent events (newest
  on top), What works, What's left, Next steps, Known issues, Last results, Workflow
  preferences. In Last results rewrite the command's own line, in the format of the template
  `memory/active.md` (`Test` with Run by,
  `Verify`, `Debug`, `Failing scope`, `Test cycle`, `Correction cycle`, `Unverified`); delete an
  obsolete `Verify pending` line.
- `changelog.md`: deliveries under Unreleased, opening only that part; on a project version
  bump, move them under the new version.
- `system.md`, `tech.md`, `project.md`, `user.md`: only for a revealed pattern, dependency,
  command, scope change or preference. Review `project.md` when visible capabilities change.
- `MEMORY.md`: refresh changed Core lines; index new facts.

**Writing:**

- Edit in place; never regenerate a file or rename or delete a template section. One edit per
  block of neighbouring lines (Last results at once); send a save's independent edits in one
  message.
- Keep the frontmatter (line 1 stays `---`); set `updated` (`YYYY-MM-DD`), never
  `created`, in each file written. A new topic starts from the template `memory/topic.md`,
  resolved as in step 1 of [bootstrap](references/bootstrap.md).
- On Claude Code the `@` import puts `MEMORY.md` in context without its frontmatter: read its
  first 5 lines before changing it, edit it in place, never write it whole; read it all only if
  an edit is refused.
- A fact lives in one place; others point to it.
- An event is one line, at most about 200 characters: `- YYYY-MM-DD — what — why`, plus the
  report path if any.
- Next steps and Known issues hold the current state only. A resolved item leaves only if an
  event or `changelog.md` still records it; else it is a deletion (G4).
- Check the prune triggers, then emit the 💾 line.

**One fact:**

1. Destination: `project.md` (product scope), `system.md` (architecture, conventions,
   invariants), `tech.md` (stack, commands), `user.md` (environment, style, feedback),
   `active.md` (state, workflow preferences). A principle for every feature, a release, a link,
   a topic or unclear: [classification](references/classification.md).
2. On the never-write list: refuse and say why.
3. Read only the destination; update an equivalent entry instead of duplicating it.
4. Write it and its index line; emit the 💾 line.

With no memory folder, write nothing: recommend `{{CMD:redevkit-new}}` and repeat the fact
for later.

**Index entry:** `- [type] summary → file.md`, in the section of its type (`user`, `feedback`,
`project`, `reference`), summary at most 150 characters; an outside target is written
from the project root (`.redevkit/…`, `specs/…`). One fixed Core line per core file, never added or removed. At
most 256 lines; every target exists.

## Write policy

- Confirm these (the rest is automatic): constitution creation or
  amendment (G1), adding or changing an **invariant**, and **any deletion** (G4).
- An explicit request about a specific fact confirms it (restate an invariant's exact rule
  first). Constitution changes go through `{{SKILL:redevkit-constitution}}`, an internal phase:
  suggest `{{CMD:redevkit-new}}` ("Amend the constitution"), never the phase.
- In `--auto` or non-interactive runs, record those as proposals in `active.md` › Next steps and
  in the report, unapplied. G7 always stops the chain.

Ask only for those, pending markers and G7, within the command's 5 questions.

{{ASK}}

## Lines and lifecycle

In the user's language:

- After recall: `📖 Memory loaded. Last entry: YYYY-MM-DD.` (newest `active.md` › Recent events,
  else its `updated`; `n/a` if unknown).
- After a write: `💾 Memory updated (files).` naming exactly the files written.

Recall precedes any change; keep track of what changed and why. **Anti-recursion:** memory
writes start no new recall or save (each runs once per command); a one-fact save and bootstrap
skip recall.

## Prune

On files written ([maintenance](references/maintenance.md) has the steps): over 100 lines with
3+ sections, a section index under the title; `active.md` over 15 events, or over 8,000
characters with more than 12, rotate events (only then, not on each save); over 8,000 with fewer,
tighten its state sections; over 256 lines (not `MEMORY.md`, `changelog.md`,
`archive/`), consolidate; `MEMORY.md` near 256, merge entries; `changelog.md` over 512, rotate
into `archive/`.

No cleanup removes: invariants; current negative decisions (`system.md` › Design decisions or
`project.md` › Out of scope, not only the changelog); `- Bug <slug>: open`; assumptions the user
has not confirmed; any Last results line, loop counters included.

## Never write

Secrets and credentials (tokens, passwords, keys, connection strings), ephemeral logs, code
snippets, API surface, absolute local paths, what the code shows, transcripts.
Memory is versioned: no private data, and never in `.gitignore` (report it if ignored).

## Handoff

Called by a command: return. By the user: end with `## Handoff`, the command continuing
`active.md`'s work, and why.
