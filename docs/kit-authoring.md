# Kit authoring guide

This guide is the contract for everything under `kit/`. The CLI renders `kit/` once per
target (Claude Code, Codex and Antigravity). Nobody edits rendered files by hand. `node bin/redevkit.js
validate-kit` enforces most of the rules below. IDs in parentheses (D29, K12, T10) are the
decisions and findings listed with their evidence in [aceite.md](aceite.md).

## 1. Language

- Everything in `kit/` is written in **English** (skills, personas, phases, commands, the
  `AGENTS.md` block), except `kit/templates/pt-BR/` and `kit/context/CLAUDE.pt-BR.md`, which are
  Brazilian Portuguese. The other Portuguese text in an English file is data the agent has to
  recognize: the words of a request (the routing triggers) and the headings of pt-BR artifacts.
- Artifacts the agent writes (spec, plan, tasks, memory, reports) use the project language
  recorded in `.redevkit/manifest.json` (`lang`). Skills say so with the `{{LANG}}`
  placeholder.
- The agent always answers the user in the user's language.

## 2. Directory layout

| Path | Content | Rendered to (Claude / Codex / Antigravity) |
| --- | --- | --- |
| `kit/commands/redevkit-<cmd>/SKILL.md` | 12 commands | `.claude/skills/…` / `.agents/skills/…` / `.agents/skills/…` |
| `kit/phases/redevkit-<phase>/SKILL.md` | 18 internal phases | same, hidden in Claude, `[internal]` in Codex, `disable-slash-command` in Antigravity |
| `kit/memory/redevkit-memanager/SKILL.md` | memory skill: the daily recall and save, at most 8,000 characters; cold operations in `references/` | same |
| `kit/memory/PROTOCOL.md` | memory read/write protocol | included in the `AGENTS.md` managed block |
| `kit/skills/<name>/SKILL.md` | 39 knowledge skills | same |
| `kit/personas/<name>.md` | 19 personas | `.claude/agents/<name>.md` + thin skill / `.codex/agents/<name>.toml` / `.agents/agents/<name>.md` |
| `kit/context/` | `AGENTS.block.md`, `CLAUDE.<lang>.md` | `AGENTS.md` managed block, `CLAUDE.md` |
| `kit/templates/<lang>/` | artifact templates | `.redevkit/templates/` (chosen language only) |
| `kit/audits/` | Python audits + `README.md` and `interpreter.md` | `.redevkit/audits/` |
| `kit/runtime/` | managed runtime config entries | merged into `.claude/settings.json`, `.codex/config.toml`; Antigravity: rules derived from `claude-allow.json`, only shown |

Codex and Antigravity read the same `.agents/skills/` folder. With both installed, each file there is
rendered once and holds the two forms (`src/core/targets/agents-shared.js`, §4); the personas stay
apart.

A skill directory holds `SKILL.md` and, optionally, `references/*.md` (one level, Markdown
only). Former sub-skills become `references/<name>.md` and the parent `SKILL.md` keeps a
routing table that points at them with relative links, e.g.
`[2d-games](references/2d-games.md)`. No scripts inside skill directories: every Python
script lives in `kit/audits/`.

In `kit/context/AGENTS.block.md` only, a line `<!-- include: <path> -->` is replaced by the
content of that file when the block is rendered. The path is relative to `kit/context/` and must
stay inside `kit/`. The block uses it for `../memory/PROTOCOL.md`: change the protocol there. The
rendered block, with the included text, must stay within 8192 bytes and 150 lines for every set of
targets (`test/kit.test.js`); `validate-kit` prints the size of each one.

## 3. Frontmatter

Frontmatter is a small YAML subset: one `key: value` per line, values on a single line.
Quote a value with double quotes when it contains `:`, `#`, `[`, `{` or starts with a
symbol. Flow lists (`[a, b]`) or comma-separated strings are accepted where a list is
expected. No nested maps, no multi-line values. A comment goes on its own line: `validate-kit`
rejects one after a value. The kit's own parser is tolerant, so `validate-kit`
also rejects a value that a strict YAML parser would refuse or read differently (an unquoted
`a: b`, for example).

### Skills (commands, phases, memanager, knowledge)

```yaml
---
# must equal the directory name
name: redevkit-plan
description: Plan a feature end to end - spec, routing, plan, DESIGN.md gate, TDD tasks.
# optional, <= 60 chars; Codex metadata
short-description: Plan a feature (spec to tasks)
# optional; commands only (Claude)
argument-hint: "[--auto] <feature description>"
# optional; knowledge only (Claude). Claude Code hides the skill until a matching file is read, so
# never in a skill that a persona preloads or that a command names
paths: "**/*.tsx, **/*.css"
# only redevkit-deploy and redevkit-post-quantum
invocation: user-only
---
```

Any other key is dropped by the renderer (`version`, `priority`, `trigger`, `when_to_use`,
`effort`, `requires_*`, `artifact_outputs`, `allowed-tools`, `context`, ...). Do not write
them. No skill uses `context: fork`.

**Description rules** (catalog budget, D46): one sentence, "what it does + when to use it",
at most 160 characters, no Markdown. The "when" may be the subject itself (`Tailwind CSS v4 - ...`,
`Code/PR review - ...`); when neither the name nor the subject gives it, write it out, in as
few words as it takes (`Four-phase debugging for any bug or failure - ...`). Budget targets (soft):
commands <= 130, phases <= 100 (Codex prepends `[internal]`), knowledge <= 120, personas <= 110. The
sum per target must stay under 12,000 characters, and descriptions plus names under 7,900 (Claude
Code falls back to 8,000 characters for the whole listing, RC1 in `notas-runtime.md`). Antigravity
counts tokens instead: names, paths and descriptions of skills and agents, as characters divided by 4.
Above 20,000 is an error, above 10,000 a warning, because the user's MCP tools share that budget.
`invocation: user-only` has no field there: the skill opens with an `{{#antigravity}}` block that
tells the agent to stop unless the user wrote the command.

### Personas

```yaml
---
name: game-developer
description: Game development for web, mobile, PC and VR - mechanics, engines, game performance.
tools: Read, Write, Edit, Bash, Grep, Glob
# at most 3, knowledge or phase skill names
skills: clean-code, game-development
---
```

`tools` uses Claude tool names (Read, Grep, Glob, Bash, Write, Edit, WebFetch, WebSearch), never
`Agent`: a persona does not delegate. The one exception is `orchestrator`, the role of the main session: without
`Agent`, `claude --agent orchestrator` could not delegate. The renderer adds `PowerShell` after `Bash` and `model: inherit`. The Codex TOML gets `name`, `description`
and `developer_instructions` (the body); Codex agents inherit the session sandbox.

Antigravity gets `name`, `description`, `tools`, `subagent: true` (`false` for `orchestrator`, which is
the role of the main session), `mainAgent: false` and the body; no `model`. The tool names are
translated, without repeats:

| Kit name | Antigravity |
| --- | --- |
| `Read`, `Glob`, `Grep` | `read_file` |
| `Edit` | `edit_file` |
| `Write` | `write_file` |
| `Bash` | `run_command`, `manage_task` |
| `WebSearch`, `WebFetch` | `search_web` |
| `Agent` | `invoke_subagent` |

A persona without `tools` gets all of them but `invoke_subagent`, because an Antigravity agent without
the list can only read. `validate-kit` fails on a tool name with no translation.

## 4. Placeholders

Only these placeholders exist. Any other `{{...}}` that starts with a capital letter, `#` or `/`, or has the
form `{{name:value}}`, fails validation; the braces of a code sample (`{{ user.name }}`) do not.

| Placeholder | Claude | Codex | Antigravity |
| --- | --- | --- | --- |
| `{{CMD:x}}` | `/x` | `$x` | `/x` |
| `{{SKILL:x}}` | `.claude/skills/x/SKILL.md` | `.agents/skills/x/SKILL.md` | `.agents/skills/x/SKILL.md` |
| `{{SKILLDIR:x}}` | `.claude/skills/x` | `.agents/skills/x` | `.agents/skills/x` |
| `{{PERSONA:x}}` | `.claude/agents/x.md` | `.codex/agents/x.toml` | `.agents/agents/x.md` |
| `{{DELEGATE:x}}` | sentence: delegate with the Agent tool, `subagent_type: "x"` | sentence: `spawn_agent` with `agent_type: "x"`, inline fallback from the TOML | sentence: `invoke_subagent` with `TypeName: "x"`, inline fallback from the agent file |
| `{{ASK}}` | paragraph: the AskUserQuestion protocol | paragraph: `request_user_input` or one plain-text question | paragraph: `ask_question` or one plain-text question |
| `{{ARGS}}` | `$ARGUMENTS` | "the request the user wrote alongside this skill invocation" | same as Codex |
| `{{LANG}}` | project language (`pt-BR` or `en`) | same | same |
| `{{VERSION}}` | package version | same | same |
| `{{#claude}}…{{/claude}}` | kept | removed | removed |
| `{{#codex}}…{{/codex}}` | removed | kept | removed |
| `{{#antigravity}}…{{/antigravity}}` | removed | removed | kept |
| `{{#agents}}…{{/agents}}` | removed | kept | kept |
| `{{#both}}…{{/both}}` | removed | removed | removed |

`agents` is text that serves Codex and Antigravity alike: write it once instead of twice. `both` is
kept only when the two are installed, for the words that tell their forms apart. Blocks do not nest:
close one before opening the next (`validate-kit` rejects the rest).

### The file shared by Codex and Antigravity

A skill file in `.agents/skills/` is rendered for both when both are installed, so it keeps the
`codex`, `antigravity`, `agents` and `both` blocks. Two neighbouring blocks are both kept there:
`{{#codex}}A{{/codex}}{{#antigravity}}B{{/antigravity}}` reads as "AB". Label the two forms with
`both`, which disappears when only one of the two is installed:

```text
{{#both}}On Codex, {{/both}}{{#codex}}use spawn_agent.{{/codex}}
{{#both}}On Antigravity, {{/both}}{{#antigravity}}use invoke_subagent.{{/antigravity}}
```

Inside a `codex` or `antigravity` block a placeholder takes the form of that target alone. Anywhere else
in that file the placeholders give both forms:

- `{{CMD:x}}` and `{{PERSONA:x}}`: the two values joined with "or". A code span that holds one of
  them is repeated whole, arguments included: `` `{{CMD:x}} --auto` `` becomes
  `` `$x --auto` or `/x --auto` ``.
- `{{SKILL:x}}`, `{{SKILLDIR:x}}` and `{{ARGS}}`: the same in both, so written once.
- `{{DELEGATE:x}}`: "on Codex, …; on Antigravity, …".
- `{{ASK}}`: two paragraphs, headed "On Codex:" and "On Antigravity:".

The frontmatter there is the Codex one plus `disable-slash-command` on phases.

Usage rules:

- `{{CMD:x}}`, `{{SKILL:x}}`, `{{SKILLDIR:x}}` and `{{PERSONA:x}}` produce paths or
  invocations relative to the project root. Write them inside backticks, never as Markdown
  link targets: ``Follow `{{SKILL:redevkit-specify}}`.``
- `{{DELEGATE:x}}` is a full clause. Write it in a sentence: `Implement each task:
  {{DELEGATE:backend-specialist}}.` Never inside backticks.
- `{{ASK}}` stands alone on its own line, where the skill first needs to ask the user.
- `{{ARGS}}` appears **exactly once**, only in commands and in `redevkit-memanager`, in a
  line `**Input:** {{ARGS}}` near the top (T6). Phases receive their input from the
  calling command, never from `{{ARGS}}`.
- To point at a reference of another skill: `` `{{SKILLDIR:game-development}}/references/2d-games.md` ``.
- To point at a reference of the same skill: a relative Markdown link
  `[name](references/name.md)`.
- `kit/context/AGENTS.block.md` is one file for every installed target: only `{{CMD:x}}`,
  `{{SKILL:x}}`, `{{SKILLDIR:x}}` and `{{PERSONA:x}}` (rendered for each target, equal values once,
  joined with "or"), `{{LANG}}`, `{{VERSION}}` and the target blocks resolve there. A `{{DELEGATE}}`,
  `{{ASK}}` or `{{ARGS}}` stays as written and fails validation.

## 5. Forbidden content

`antigravity`, `gemini` (both case-insensitive) and `run_command` may appear only in what
Antigravity reads: in the sources, inside `{{#antigravity}}` and `{{#both}}` blocks. Anywhere else
they reach Claude Code or Codex, and the validator fails. It always fails on: `ViewCodeItem`, `FindByName`, `.specify/`, any `/memory/` path not preceded by `.redevkit`
(write `.redevkit/memory/...`), `CODEBASE.md`, leftover `{{...}}` after render, and broken
relative links. Also avoid: `.agents/memory`, `/agents`, `/tasks` slash commands,
`behavioral-modes`, `product-manager` (merged into `product-owner`), `allowed-tools`, any
"Gemini Mode", any tool name that does not exist in the runtime that reads the text (Claude Code, Codex or
Antigravity).

`validate-kit` renders each target alone and the shared Codex and Antigravity form, and checks the
`AGENTS.md` block for the seven sets of targets, in both languages.

Exception: legacy memory paths (`memory-bank/`, `.agents/memory/`, `.specify/memory/`) may
appear only in `kit/commands/redevkit-new/SKILL.md` and
`kit/memory/redevkit-memanager/references/legacy-import.md`, which detect and import them.

When an AI search engine must be named (GEO), say "Google AI Overviews" instead of the
forbidden product name.

## 6. Shared paths and names (fixed, use literally)

| Thing | Path |
| --- | --- |
| Project memory | `.redevkit/memory/` (`MEMORY.md`, `constitution.md`, `project.md`, `system.md`, `tech.md`, `active.md`, `changelog.md`, `user.md`, `topics/<topic>.md`, `archive/`) |
| Templates | `.redevkit/templates/<name>`, overridden by `.redevkit/templates/overrides/<name>` |
| Audits | `.redevkit/audits/<script>.py`; interpreter detection in `.redevkit/audits/interpreter.md`; any other citation of `.redevkit/audits/README.md` names the section to read |
| Feature artifacts | `specs/NNN-short-name/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `quickstart.md`, `tasks.md`, `contracts/`, `checklists/requirements.md`, `checklists/<domain>.md`, `test-report.md`, `verification.md`) |
| Bugs | `.redevkit/bugs/<slug>/{assessment,fix,test}.md` |
| Assessments | `.redevkit/assessments/<slug>/{intake,research,definition,shape,decision}.md` |
| Deploys | `.redevkit/deploys/YYYY-MM-DD-<environment>.md` |
| Post-quantum audits | `specs/NNN-short-name/pqc-audit.md`; `.redevkit/post-quantum/YYYY-MM-DD-audit.md` when parked |
| Design source of truth | `DESIGN.md` at the project root |
| Preview state | `.redevkit/tmp/preview.{log,pid,json}` |

Template names (both languages ship the same set):

```text
spec.md  plan.md  tasks.md  constitution.md  checklist.md  design.md
reports/test-report.md  reports/verification.md  reports/deploy.md
reports/bug-assessment.md  reports/bug-fix.md  reports/bug-test.md  reports/pqc-audit.md
assess/intake.md  assess/research.md  assess/definition.md  assess/shape.md  assess/decision.md
memory/MEMORY.md  memory/project.md  memory/system.md  memory/tech.md
memory/active.md  memory/changelog.md  memory/user.md  memory/topic.md
```

Template resolution (T10), to be stated wherever a template is used: use
`.redevkit/templates/overrides/<name>` if it exists, otherwise `.redevkit/templates/<name>`.
Templates use `[FIELD]` or `<FIELD>` for fill-in fields, never `{{...}}`.

## 7. Skill names (closed set)

Commands (12): `redevkit-new`, `redevkit-brainstorm`, `redevkit-plan`, `redevkit-create`,
`redevkit-enhance`, `redevkit-test`, `redevkit-debug`, `redevkit-verify`,
`redevkit-preview`, `redevkit-deploy`, `redevkit-status`, `redevkit-post-quantum`.

Memory (1): `redevkit-memanager`.

Phases (18): `redevkit-constitution`, `redevkit-specify`, `redevkit-clarify`,
`redevkit-tasks`, `redevkit-analyze`, `redevkit-checklist`, `redevkit-implement`,
`redevkit-converge`, `redevkit-orchestrate`, `redevkit-route`, `redevkit-bug-assess`,
`redevkit-bug-fix`, `redevkit-bug-test`, `redevkit-assess-intake`,
`redevkit-assess-research`, `redevkit-assess-define`, `redevkit-assess-shape`,
`redevkit-assess-decide`.

Personas (19): `backend-specialist`, `code-archaeologist`, `database-architect`,
`debugger`, `devops-engineer`, `documentation-writer`, `explorer-agent`,
`frontend-specialist`, `game-developer`, `mobile-developer`, `orchestrator`,
`penetration-tester`, `performance-optimizer`, `product-owner`, `project-planner`,
`qa-automation-engineer`, `security-auditor`, `seo-specialist`, `test-engineer`.

Knowledge (39): `api-patterns`, `app-builder`, `architecture`, `bash-linux`,
`batch-operations`, `clean-code`, `code-review-checklist`, `code-review-graph`,
`context-compression`, `database-design`, `deployment-procedures`, `design-spec`,
`documentation-templates`, `frontend-architecture`, `frontend-design`,
`game-development`, `geo-fundamentals`, `i18n-localization`, `lint-and-validate`,
`mcp-builder`, `mobile-design`, `nextjs-react-expert`, `nodejs-best-practices`,
`performance-profiling`, `powershell-windows`, `python-patterns`, `red-team-tactics`,
`rust-pro`, `seo-fundamentals`, `server-management`, `simplify-code`, `skillify`,
`systematic-debugging`, `tailwind-patterns`, `tdd-workflow`, `testing-patterns`,
`vulnerability-scanner`, `web-design-guidelines`, `webapp-testing`.

## 8. Shared protocols (refer to them, do not re-invent)

- **Questions** (D36, D49): ask only what changes scope or architecture; one question at a
  time; at most 3 options with the recommended one first, marked "(Recommended)"; at most 5
  questions per command; record every assumption. Subagents never ask: they return the
  question to the orchestrator. In `--auto` or non-interactive runs, adopt the
  recommendation and record it as an assumption, except at gates G1-G7 and for the questions
  a command keeps for the user (the test procedure's "is the test wrong?" `test-defect`
  question and a change that narrows the recorded test command; `redevkit-test` and
  `redevkit-verify` list them in their `## Questions`); those are never answered by a recommendation, and the skill says
  what the run does instead. Put `{{ASK}}` where the skill first asks.
- **Subagent limit of the session**: how many subagents may run at once is the user's choice, made once
  per session and defined only in `redevkit-orchestrate/references/session-limit.md`. The commands `new`,
  `plan`, `create`, `enhance`, `test`, `debug` and `verify` point to it at the end of `## Memory phase 1`
  and take `--max-subagents <n>`; any other command that delegates only obeys a limit the session
  already has. The question is about the session, so it does not count toward the 5 of the command,
  and it is asked in `--auto` too, by the first of those seven commands in the chain. The number never goes to memory or to
  an artifact (`test/session-limit.test.js`).
- **Gates** (D29): G1 constitution creation or amendment; G2 plan approval; G3
  constitution violation; G4 destructive or irreversible action; G5 loop limit (5 debug rounds in
  the spec loop of `redevkit-test`, 3 debug rounds or 3 rounds without convergence in the
  global loop of `redevkit-verify`; defined only in `redevkit-test/references/loops.md`); G6 deploy (user-triggered only); G7 legacy memory choice. The chain
  always stops at a gate, even with `--auto`.
- **Memory** (D31–D33): every command starts with memory phase 1 (recall) and every
  modifying command ends with phase 3 (save) per `{{SKILL:redevkit-memanager}}`. Recall reads
  only the files the command's `## Memory phase 1` lists, so list every file the command needs
  there. Keep the skill's `SKILL.md` self-sufficient for a normal recall and save; what a rare
  operation needs goes to its `references/` (`test/r15-memory.test.js`). Canonical
  lines: `📖 Memory loaded. Last entry: YYYY-MM-DD.` and `💾 Memory updated (files).`
  (rendered in the user's language by the agent).
- **Evidence** (D05, K12): never claim success without a command that ran and its observed
  result. A skipped audit is `SKIPPED (reason)`, never `PASS`.
- **Handoff** (D29): every command ends with a `## Handoff` section naming the next
  command (`{{CMD:...}}`) and why.
- **Routing**: whoever must choose a persona or skill follows `{{SKILL:redevkit-route}}`.
- **Task line grammar** (`tasks.md`):
  `- [ ] T012 [P] [US1] description — path — @persona — VERIFY: criterion`.
  `[P]` only when files are disjoint from other tasks in the same phase. Phases: Setup,
  Foundational, US1..n, Polish. In each user story, failing tests come first (D37).

## 9. Style

- Markdown that passes markdownlint (the repo config): ATX headings, one H1 per file,
  fenced code blocks with a language, blank lines around lists, headings and fences.
- Lines up to ~100 characters where practical (not enforced for tables).
- Imperative voice, short sections, tables for routing. Keep `SKILL.md` lean and move long
  material to `references/` (progressive disclosure).
- No counts written by hand ("39 skills") in prose that can drift, except in the closed
  lists above (the directory layout of §2 and the skill names of §7).
