# Memory structure

The files of the memory, their frontmatter and index, and how the memory relates to native
memory and git. Part of [redevkit-memanager](../SKILL.md). All paths are relative to
`.redevkit/memory/`.

## Files

| File | `type` | Sections |
| --- | --- | --- |
| `MEMORY.md` | `index` | Index, at most 256 lines: Core (fixed list, one status line per core file), User, Feedback, Project, Reference |
| `constitution.md` | `constitution` | MUST and SHOULD principles (Test-First by default), governance, semver version line, ratification, amendments. Owned by `{{SKILL:redevkit-constitution}}` |
| `project.md` | `project` | Scope · Core objective · Success criteria · Out of scope (current negative decisions) · Problem · Audience · What "working well" looks like · Expected experience · Domain |
| `system.md` | `system` | **Invariants** (never pruned) · Overall architecture · Design decisions · Patterns in use · Code conventions · Component relationships |
| `tech.md` | `tech` | Stack · Dependencies · Dev environment (build, test and dev commands, preview port) · Technical constraints |
| `active.md` | `active` | **Active feature** (`specs/NNN-name`, phase) · Where we are · Recent events · What works · What's left · Next steps · Known issues · Last results (test, verify, debug, failing scope, test cycle, correction cycle, unverified) · Workflow preferences (branch per feature: `always`, `never` or `ask`) |
| `changelog.md` | `changelog` | Keep a Changelog (Unreleased + versions) · Consolidated history · Architecture decisions (short ADR) · Constitution amendments (Sync Impact Report). At most 512 lines: older entries rotate to `archive/` |
| `user.md` | `user` | Environment and tools · Communication style · Recorded feedback |
| `topics/<topic>.md` | `user`, `feedback`, `project` or `reference` | Free topics |
| `archive/<origin>-<YYYY-MM-DD>/` | none | Legacy originals, kept verbatim |
| `archive/changelog-<YYYY-MM>.md` | none | Entries rotated out of `changelog.md` (see [maintenance](maintenance.md)) |

Section headings come from the templates in the project language (for example `## Invariants`
in `en`, `## Invariantes` in `pt-BR`). Never rename or delete a template section.

## Frontmatter contract

Every file outside `archive/` starts with exactly these keys:

```yaml
---
type: project
created: 2026-11-06
updated: 2026-11-06
---
```

- `type`: core files use the value in the table above; topics use `user`, `feedback`,
  `project` or `reference`.
- `created`: ISO date (`YYYY-MM-DD`) of creation; never changes.
- `updated`: ISO date of the last write; set it on every write.
- The constitution also keeps its own version line in the body.

## Index format

- One entry per line: `- [type] summary → file.md`, summary at most 150 characters, target
  relative to `.redevkit/memory/` (`project.md`, `topics/payments.md`). A target outside the
  memory folder is written from the project root, in full:
  `.redevkit/assessments/<slug>/decision.md`, `specs/NNN-name/spec.md`, never
  `assessments/<slug>/decision.md`.
- **Core:** one fixed line per core file. Rewrite it in place to keep its status current;
  never add or remove Core lines.
- **User, Feedback, Project, Reference:** one line per fact or group of facts, in the section
  of its type. Entries are pointers; details live in the target file.
- At most 256 lines. Every target must exist.

## Native memory

- The kit never disables or edits native memory (Claude auto memory; Codex memories when the
  user turns them on{{#antigravity}}; whatever Antigravity keeps{{/antigravity}}). It stays a personal recall layer.
- Facts about this project (decisions, conventions, state, feedback on the project) MUST be
  written to `.redevkit/memory`, even when native memory also captured them.
- On conflict, `.redevkit/memory` wins: it is the only memory every agent can read (Claude,
  Codex, DeepSeek{{#antigravity}}, Antigravity{{/antigravity}} or another).

## Git

Everything in `.redevkit/memory/` is versioned, `user.md` included, so keep private data out
of it. Never add memory to `.gitignore`; if it is ignored, report it. Commit only when the
user asks.
