# Memory doctor contract

What `redevkit doctor` checks in `.redevkit/memory/`, so the agent keeps memory valid. Part of
[redevkit-memanager](../SKILL.md). Run these checks yourself during **sync**
([maintenance](maintenance.md)) and fix what fails in phase 3, following the write policy in
[SKILL.md](../SKILL.md) (deletions need confirmation).

## Checks

| Check | Rule | Fix |
| --- | --- | --- |
| Core files | `MEMORY.md`, `constitution.md`, `project.md`, `system.md`, `tech.md`, `active.md`, `changelog.md` and `user.md` exist | Recreate the missing file from its template with pending markers; a missing constitution goes through `{{SKILL:redevkit-constitution}}` (G1) |
| Frontmatter | Every `.md` under `.redevkit/memory/` except `archive/` starts with `---`, has `type`, `created` and `updated`, and closes with `---` | Add the missing keys. Unknown `created`: the earliest date known (git history), else today |
| Dates | `created` and `updated` are valid `YYYY-MM-DD` dates and `updated` is not before `created` | Correct the dates |
| Type values | Core files: `MEMORY.md` → `index`, `constitution.md` → `constitution`, `project.md` → `project`, `system.md` → `system`, `tech.md` → `tech`, `active.md` → `active`, `changelog.md` → `changelog`, `user.md` → `user`. `topics/*.md`: `user`, `feedback`, `project` or `reference` | Set the right value |
| Index size (error) | `MEMORY.md` has at most 256 lines | Merge entries, move detail into topics (**prune**) |
| File size (warning) | Every other `.md` outside `archive/` has at most 256 lines; `changelog.md` at most 512; `active.md` also at most 8,000 characters, CRLF counted as one (a single warning when it is over both) | Consolidate the file; rotate `changelog.md` into `archive/changelog-YYYY-MM.md`; in `active.md`, rotate the events past the limits of prune, or tighten the state sections when it has 12 events or fewer (**prune**, in [maintenance](maintenance.md)) |
| Index links | Every entry target (`→ file.md`) exists, relative to `.redevkit/memory/` or, for a target outside it, from the project root (`specs/NNN-name/spec.md`) | Correct the path; if the target is gone, ask before removing the line |
| Invariants | `system.md` has the heading `## Invariants` or `## Invariantes`; either one is valid in any project language, because `redevkit init --lang` does not change the memory | Restore the heading, in the language of the file, only when neither exists; an empty section is valid |
| Active feature | When `active.md` › Active feature names `specs/NNN-name`, that directory exists | Point to the real feature, or set none, and report it |
| Secrets | No basic secret pattern in any `.md` file, `archive/` included | Report at once, propose the redaction (a deletion, so ask) and recommend rotating the secret: git history keeps it |

Basic secret patterns, each an error: private key blocks (`-----BEGIN ... PRIVATE KEY-----`), cloud
access key IDs (`AKIA` or `ASIA` + 16 characters), provider tokens (`ghp_` and the other `gh?_`,
`github_pat_`, `glpat-`, `npm_`, `sk_live_`, `rk_live_`, `AIza`, `xoxb-` and the other `xox?-`, and `sk-`
with a digit in it), long JWT-like strings (`eyJ...`), credentials in URLs (`://user:<password>@host`; not a variable or a mask such as `${DB_PASSWORD}` or
`***`, and only a warning for the word itself, `password` or `senha`, or for a text with a digit
between marks, `[S3cret]`) and assignments.

Assignments: `password`, `passwd`, `secret`, `token`, `api_key`, `access_key`, `account_key`,
`private_key` or `secret_key` (also with `-` or nothing for the `_`), and in Portuguese `senha`, `segredo`
and `chave de API`, `chave de acesso`, `chave secreta` or `chave privada`, in any case, then `=` or `:` and a
value of 8 characters or more (letters, digits, `_-+/=`); name and value may be quoted. The name may
end a longer one: `DB_PASSWORD`, `client_secret` and `AWS_SECRET_ACCESS_KEY` count,
`private_key_path` does not. After `senha` may come whose it is (`senha do banco`, `SENHA_BANCO`). The
44 digits of an invoice access key (`chave de acesso` of an NF-e) are not a secret. A value with a digit in it is an error; without a digit, or when the
value is only the name of an algorithm (`argon2id`, `aes-256-gcm`) or a system path
(`/etc/ssl/server1/key`), a warning: check that it is only text. The list is a minimum: a secret it
does not cover is still never written.

Quotes and Markdown marks (`**`, backticks) around the name or the value do not hide it, a space may
replace the `_`, and a table cell counts when the next one is only the value. A date, a duration or a
plain name (`id_ed25519`, `s3-prod-key1`) is a warning too; a design token (`--color-primary-500`) is
not reported.

## Formats the doctor parses

- Index entry: `- [type] summary → target.md`, where `type` is `user`, `feedback`, `project`
  or `reference` and the target is the last token after `→`.
- Active feature, in `active.md` › Active feature: a line `- Feature: specs/NNN-name`. No
  active feature: `- Feature: none` (`en`) or `- Feature: nenhuma` (`pt-BR`). The doctor takes
  the first `- Feature: specs/NNN-...` line of the whole file (it also reads the labels `Feature
  ativa` and `Funcionalidade`); a path without that label is not checked, so check it yourself.
- Frontmatter: one `key: value` per line; dates may be quoted.

## Not checked by the doctor

This skill enforces these, and `{{CMD:redevkit-status}}` reports some of them:

- Pending interview markers (counted by **report**, in [maintenance](maintenance.md)).
- The 15-event limit of `active.md` › Recent events.
- The 100-line threshold for section indexes.
- Index summaries over 150 characters.
- Never-write items other than secrets (logs, code, absolute paths, transcripts).
- Section names other than the Invariants heading.
