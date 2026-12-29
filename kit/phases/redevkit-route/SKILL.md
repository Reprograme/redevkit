---
name: redevkit-route
description: Map a request to personas and skills by domain; ask when domains conflict.
---

# Route a request to personas and skills

Choose who does the work and which knowledge they load. The calling command (or the planner,
when it assigns `@persona` to each task) gives you the request, feature or task text; this skill
never reads the user's input on its own.

## Output

1. One announcement line, in the user's language:
   `Routing: @persona (+ @persona) · skills: a, b · references: <paths, or none> · reason: <domain>`.
2. The selection handed back to the caller: personas, skills, the references of those skills
   that the work touches (see § Domain table), and any assumption you made.
3. The caller then delegates per `{{SKILL:redevkit-orchestrate}}`, or applies the persona file
   and reads the skills and those references itself. Persona files and skills live at paths like
   `{{PERSONA:backend-specialist}}` and `{{SKILL:api-patterns}}` (same pattern for every name).

Analyze silently: no "I am analyzing your request" commentary, just the announcement line.

## Rules

1. **Explicit mention wins.** An `@persona` or a skill name written by the user (or fixed in the
   task line) is used as given, even if the table would choose differently.
2. **Classify the request first.**

   | Type | Signals | Routing |
   | --- | --- | --- |
   | Question | "what is", "how does", "explain" | No persona; answer directly |
   | Survey | "analyze", "map", "overview" | `explorer-agent` (read-only) |
   | Simple change | one file, clear fix | The single domain owner |
   | Feature or refactor | "build", "create", "implement", "refactor" | Domain owner(s) inside the pipeline (`{{CMD:redevkit-plan}}` first when no tasks exist) |
   | New app | "from scratch", "build me an app", multi-page | `project-planner` with `app-builder`, then `orchestrator`; never a lone specialist |

3. **Detect domains** with the table below. One domain: its persona and skills. A request
   spanning two or more domains is coordinated per `redevkit-orchestrate`, and each part keeps
   its own domain persona. Coordination is never delegated: wherever this skill names
   `orchestrator`, the main session (the conversation that owns the command) follows
   `{{SKILL:redevkit-orchestrate}}` in that role; the persona file describes the role and is
   not started as a subagent. In `tasks.md`, `@orchestrator` is never a task owner: a task that
   spans several domains is split into one task per owner.
4. **Smallest coherent set.** Pick the fewest personas that cover the work; one owner who can do
   it safely means one persona.
5. **Conflicting domains: ask, do not assume** (see below).
6. **Too vague to route** ("make it better"): do not guess; hand the request back to the caller,
   which asks the user what it means. `{{SKILL:redevkit-clarify}}` fits only when the feature
   already has a `spec.md`: it stops without one.
7. **Precedence** when instructions collide (as in `AGENTS.md`): user request >
   `.redevkit/memory/constitution.md` > `AGENTS.md` > command skill > persona > knowledge
   skill. The user's request wins, but a request that conflicts with the constitution stops
   at gate G3, or becomes an amendment through gate G1; it never silently overrides it.

## Asking about a conflict

When signals point to different domains (for example "mobile" may mean responsive web or a
native app) and neither the spec, the plan nor `.redevkit/memory/` settles it, ask one question
with up to 3 options, the recommended one first and marked "(Recommended)", with the reason:

{{ASK}}

In `--auto` or non-interactive runs, adopt the recommendation and record it as an assumption.
When you run as a subagent, return the question to the orchestrator instead of asking. Then
announce the routing line.

## Domain table

Triggers are examples in English and Portuguese, not an exhaustive list.

| Domain | Triggers | Persona(s) | Skills (and references) |
| --- | --- | --- | --- |
| Games | game, jogo, Phaser, Godot, Unity, Three.js, multiplayer | `game-developer` | `game-development` (+ `{{SKILLDIR:game-development}}/references/2d-games.md`, `{{SKILLDIR:game-development}}/references/3d-games.md`, `{{SKILLDIR:game-development}}/references/web-games.md`, `{{SKILLDIR:game-development}}/references/mobile-games.md`, `{{SKILLDIR:game-development}}/references/pc-games.md`, `{{SKILLDIR:game-development}}/references/vr-ar.md`, `{{SKILLDIR:game-development}}/references/multiplayer.md`, `{{SKILLDIR:game-development}}/references/game-design.md`, `{{SKILLDIR:game-development}}/references/game-art.md`, `{{SKILLDIR:game-development}}/references/game-audio.md`) |
| New app | app from scratch, scaffolding, "create an app", app do zero, "crie um app" | `project-planner` (+ `orchestrator`) | `app-builder` (+ its template references), `architecture` |
| Frontend/UI | component, page, React, Vue, CSS, Tailwind, dashboard, componente, página | `frontend-specialist` | `frontend-design`, `design-spec`, `nextjs-react-expert`, `tailwind-patterns`, `web-design-guidelines`, `frontend-architecture` |
| Mobile | React Native, Flutter, iOS, Android, Expo | `mobile-developer` | `mobile-design` |
| Backend/API | API, endpoint, server, Express, FastAPI, servidor | `backend-specialist` | `api-patterns`, `nodejs-best-practices`, `python-patterns` |
| Database | schema, migration, SQL, Prisma, query, migração | `database-architect` | `database-design` |
| Security | auth, login, JWT, password, vulnerability, crypto, TLS, certificate, signing, post-quantum, senha, vulnerabilidade, criptografia, certificado, assinatura | `security-auditor` | `vulnerability-scanner`, `api-patterns` |
| Offensive security | pentest, exploit, red team | `penetration-tester` | `red-team-tactics`, `vulnerability-scanner` |
| Testing | test, coverage, e2e, Playwright, teste, cobertura | `test-engineer`, `qa-automation-engineer` | `testing-patterns`, `tdd-workflow`, `webapp-testing` |
| Bugs | bug, error, crash, failure, erro, falha | `debugger` | `systematic-debugging` |
| DevOps/Deploy | Docker, CI/CD, deploy, nginx, server | `devops-engineer` | `deployment-procedures`, `server-management`, `bash-linux`, `powershell-windows` |
| Performance | slow, optimize, cache, bundle, lento, otimizar | `performance-optimizer` | `performance-profiling` |
| SEO/GEO | SEO, meta, sitemap, AI search, busca por IA | `seo-specialist` | `seo-fundamentals`, `geo-fundamentals` |
| i18n | translation, locale, i18n, tradução | `frontend-specialist` | `i18n-localization` |
| Legacy code | refactor, legacy, understand the code, refatorar, legado, entender o código | `code-archaeologist`, `explorer-agent` | `simplify-code`, `clean-code`, `code-review-checklist`, `code-review-graph` |
| Product | requirements, user story, MVP, backlog, requisitos | `product-owner` | (brainstorm/clarify: `redevkit-clarify`) |
| Documentation | docs, README, guide, guia | `documentation-writer` | `documentation-templates` |
| Rust | Rust, cargo | `backend-specialist` | `rust-pro` |
| MCP | MCP server, MCP tool, servidor MCP | `backend-specialist` | `mcp-builder` |
| Lint and static analysis | lint, linter, type check, static analysis, análise estática | the owner of the code checked | `lint-and-validate` |
| Reusable workflow | "make it a skill", skillify, "transforme em skill" | none (the main session) | `skillify` |
| Multi-domain | 2 or more domains in the same request | `orchestrator` (the main session coordinates per rule 3; never a subagent, never a task owner) | `redevkit-orchestrate`, `context-compression`, `batch-operations` |

Load only the skills the work needs: the table lists candidates, not a mandatory bundle. Pick
shell skills by the OS in `.redevkit/memory/user.md` › Environment and tools (`bash-linux` or
`powershell-windows`).
`code-review-graph` is optional and only applies when a `.code-review-graph/` map exists.

A skill's `SKILL.md` maps its `references/` files to topics, and the detail lives in those
files. For each skill you pick, name the references whose topic the work touches, as paths: a
page with a form and a dialog takes `{{SKILLDIR:frontend-architecture}}/references/forms.md`,
`{{SKILLDIR:frontend-architecture}}/references/form-validation.md`,
`{{SKILLDIR:frontend-architecture}}/references/native-overlays.md` and
`{{SKILLDIR:frontend-architecture}}/references/accessibility.md`. The plan's Domain Routing
keeps them, and every brief for that part names them for the persona to read, less
those orchestrate step 5 leaves out. When no plan
covers a task, `{{SKILL:redevkit-orchestrate}}` step 5 asks this phase for them.

## Small read-only work

The single definition; step 6 of `{{CMD:redevkit-new}}`, step 1 of `{{CMD:redevkit-enhance}}` and
step 1 of `{{CMD:redevkit-test}}` refer here, and it applies only there: the routing of a request
and its announcement line do not change. The discovery of a project, the analysis of an area and
the mapping of scenarios to tests change no file. Before delegating one of them, count the source and
test files it has to look at (vendored, generated and dependency files are not counted):

- **At most 15:** the main session does the work itself, with no subagent: at that size a subagent
  costs more than it saves, since it reads the persona, the memory and those same files again. Read
  the files in one message and deliver exactly what the step expects back from the persona, by the
  knowledge skill or the persona checklist the step names, with the persona's evidence rule: every
  finding cites its file and line, or the command and its output. Report it as done inline.
- **More than 15, or a count you cannot get:** delegate as the step says.

This is the only work the main session takes from a persona. Writing tests and code is never small
read-only work: every task with an `@persona` is delegated (`{{SKILL:redevkit-orchestrate}}` step 1).

## Assigning a persona to each task

When the planner writes `tasks.md`, each line gets exactly one `@persona`, never
`@orchestrator`; split a task that needs several owners into one task per owner:

| Files or work | Owner |
| --- | --- |
| Tests (`**/*.test.*`, `**/__tests__/**`, `tests/`) | `test-engineer`, browser tests of a user story included (`qa-automation-engineer`: runner configuration, browser helpers, CI test pipelines, flows that cross stories, quickstart validation) |
| Web UI (`**/components/**`, pages, styles) | `frontend-specialist` |
| Mobile app code | `mobile-developer` (full stack inside a mobile project) |
| API and server (`**/api/**`, `**/server/**`) | `backend-specialist` |
| Schema and migrations | `database-architect` |
| CI, deploy and infrastructure config | `devops-engineer` |
| Game code | `game-developer` |
| Docs requested by the spec | `documentation-writer` |

Project type decides between web and mobile: a mobile project never routes app screens to
`frontend-specialist`, and a web project never routes to `mobile-developer`.

`security-auditor` and `explorer-agent` are read-only. Assign them review and discovery tasks;
the implementation of authentication or authorization goes to `backend-specialist`, with a
`security-auditor` review task after it.

## Examples

| Request | Routing |
| --- | --- |
| "Create a dark mode toggle button" | `@frontend-specialist` · `frontend-design`, `design-spec` · references: `{{SKILLDIR:frontend-design}}/references/color-theming.md` |
| "Review the auth flow for vulnerabilities" | `@security-auditor` · `vulnerability-scanner`, `api-patterns` · references: `{{SKILLDIR:api-patterns}}/references/auth.md` |
| "Login returns 401" | `@debugger` · `systematic-debugging` |
| "Chat app with real-time notifications" | `@orchestrator` (backend, frontend, tests) · `redevkit-orchestrate` |
| "Add mobile support to the web app" | Conflict: ask responsive web (recommended when a web app exists) or native app |
| "How does React work?" | Question: no persona |
