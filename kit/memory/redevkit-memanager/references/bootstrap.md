# Bootstrapping the memory

How **bootstrap** creates the memory, and how the pending interview fills what it left open.
Part of [redevkit-memanager](../SKILL.md). Paths are relative to the project root.

## Bootstrap

Called by `{{CMD:redevkit-new}}` when `.redevkit/memory/` does not exist, or exists without
`MEMORY.md`, without `constitution.md` or without both (an earlier run stopped midway): then keep
the files it holds and create only the missing ones; step 4 of that command says where it goes
on, and when a `constitution.md` that exists needs no new G1. When both exist, do nothing here:
the new command offers amend, resync or exit. Bootstrap skips recall.

1. Resolve each template (T10): `.redevkit/templates/overrides/<name>` if it exists, otherwise
   `.redevkit/templates/<name>`, where `<name>` is `memory/project.md`, `memory/system.md` and
   so on. The installed templates are already in `{{LANG}}` and hold the frontmatter, sections
   and line formats: no other reference is needed for them.
2. Create `.redevkit/memory/` with `project.md`, `system.md`, `tech.md`, `active.md`,
   `changelog.md` and `user.md`; set `created` and `updated` to today. Create `topics/` only
   with its first topic. Do not create `constitution.md`: `{{SKILL:redevkit-constitution}}`
   creates it (G1).
3. Fill only what is explicit in the repository or in the user's answers; every other field
   gets the pending marker (below). Never fill by guessing.
4. `changelog.md` baseline: the version the project already declares (package manifest, git
   tag); use `0.1.0` only when there is none.
5. `active.md` › Active feature and Last results: the initial values of `{{CMD:redevkit-new}}`
   step 9.
6. Once the constitution exists, write `MEMORY.md` from `memory/MEMORY.md` with every Core line
   filled.
7. Emit the 💾 line.

## Pending interview

A field that depends on the user and has no answer gets a marker in the project language:
`<PENDING INTERVIEW — reason>` (`en`) or `<PENDENTE DE ENTREVISTA — motivo>` (`pt-BR`). Never
leave a template fill-in (`[FIELD]`) and never delete the section.

The first modifying command of each session that finds markers runs one short round before its
own work: one question at a time, each with a recommendation, starting with the markers that
change scope or architecture. These questions share the calling command's budget of 5
questions; leave room for the command's own questions. Unanswered markers stay and are not
asked again in the same session. In `--auto`, the markers stay.
