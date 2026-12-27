# Memory maintenance

How **sync**, **search**, **prune**, **import** and **report** work. Part of
[redevkit-memanager](../SKILL.md). All paths are relative to `.redevkit/memory/`.

## Sync

1. Read the index and every core file.
2. Check them against the repository: active feature path and its task progress, commands in
   `tech.md` against the project manifests, the latest version in `changelog.md` against the
   declared version, index targets, Core status lines, pending markers.
3. Reconcile what the write policy allows automatically; ask about the rest.
4. Run **prune** on every file and the self-check in [doctor-contract](doctor-contract.md).
5. Emit the 💾 line, then list what was reconciled and what still needs the user.

## Search

1. Search `.redevkit/memory/` case-insensitively for the term and its obvious synonyms in both
   languages. Skip `archive/` unless nothing else matches or the user asks.
2. Answer with the matches as `file › section: line`, newest first, and offer to open a file.
3. Read-only: no 💾 line.

## Prune

Runs on every write (files written) and on every sync (all files). Moving content elsewhere
without losing it is automatic; dropping content is a deletion and needs confirmation.

| Condition | Action |
| --- | --- |
| File over 100 lines with 3 or more sections | Add a section index (its `##` headings) right under the title; update it with the sections; remove it when the file drops below 100 lines |
| `active.md` over 15 events, or over 8,000 characters with more than 12 events | Rotate its events, as below |
| `active.md` over 8,000 characters with 12 events or fewer | The events are not the cause: rotate none, tighten its state sections (step 3 below) |
| File over 256 lines (except `MEMORY.md`, `changelog.md` and `archive/`) | Consolidate, as below |
| `MEMORY.md` near 256 lines | Merge related entries and move detail into topic files |
| `changelog.md` over 512 lines | Rotate, as below. It is never consolidated |

Consolidation per file (automatic, nothing is lost):

- `active.md`: rotate its events, as below, when it has more than 8.
- `system.md`, `tech.md`: patterns and dependencies that no longer bind the code move to
  `changelog.md` › Architecture decisions.
- `project.md`, `user.md`, topics: rewrite more concisely and merge duplicates.

Rotation of `active.md` events (automatic, nothing is lost):

1. Only at the limits of the table; never on each save.
2. First copy to Next steps any assumption the user has not confirmed that only an old event
   records. Keep the 8 newest events in Recent events; summarize the older ones by theme, with their
   dates, into `changelog.md` › Consolidated history.
3. If the file is still over 8,000 characters, tighten its state sections under the same rules:
   current state only (What works: one line per capability), a fact in one place, and a resolved item leaves only if an event or
   `changelog.md` still records it.
4. If nothing more can move, stop and say so; the doctor keeps warning.

Rotation of `changelog.md` (automatic, nothing is lost):

1. Target: `archive/changelog-YYYY-MM.md`, with the year and month of the rotation. If that
   file exists, append to it; never rewrite what it already holds. Archive files have no
   frontmatter.
2. Move whole entries, oldest first by date, until `changelog.md` has at most 512 lines:
   released versions (`## [X.Y.Z] - date` with their subsections), Consolidated history
   items, Architecture decisions and Constitution amendments. Never split an entry. Never
   move Unreleased, the most recent version or the most recent constitution amendment.
3. In the archive file, start a block `## Rotated on YYYY-MM-DD from changelog.md` and keep
   each entry under the same section heading it had.
4. Under the title of `changelog.md`, keep one line per archive file:
   `Archived: archive/changelog-YYYY-MM.md — <what moved: versions, dates>`.
5. If nothing movable is left and the file is still over 512 lines, stop and report it; the
   doctor keeps warning.

Never pruned, by consolidation or rotation: invariants; current negative decisions (for
example "pagination dropped: lists are small by design"); `- Bug <slug>: open`; assumptions
the user has not confirmed; every Last results line, loop counters included. Negative
decisions live in `system.md` › Design decisions (technical) or `project.md` › Out of scope
(product), never only in the changelog, which recall does not read. Any deletion needs
confirmation.

## Import

`{{CMD:redevkit-new}}` runs it after [bootstrap](bootstrap.md) when it finds memory from
another system. The user chooses at gate G7: import and archive (Recommended), import and keep
the originals, or do not import. Nothing is deleted. Mapping, archive path and steps:
[legacy-import](legacy-import.md).

## Report

Called by `{{CMD:redevkit-status}}`. Read-only, facts only, from `MEMORY.md`, `active.md` and
the version line of `constitution.md`; count markers and lines with a search, without reading the
other files whole:

- Last entry date (as in the 📖 line) and constitution version.
- Active feature, its phase, and whether its path exists.
- From `active.md` › Last results, as written: Test (with Run by), Verify and Debug with
  their dates, Failing scope, the Test cycle and Correction cycle counters, the Unverified
  features, and a pending G5 when one is recorded.
- Pending markers, counted per file.
- Index size (lines out of 256), files over 100 or 256 lines, `changelog.md` over 512,
  `active.md` over 15 events or 8,000 characters, and any
  [doctor-contract](doctor-contract.md) problem seen.

Write "unknown" for anything memory does not say. Never invent state.
