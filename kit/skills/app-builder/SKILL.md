---
name: app-builder
description: Choose project type, stack, template and structure for a new app. Use when planning or scaffolding an app from scratch.
---

# App Builder

> Analyzes the request, detects the project type, chooses the stack and template, and plans
> the structure. Execution follows the REDEVKIT pipeline: `{{CMD:redevkit-plan}}` decides,
> `{{CMD:redevkit-create}}` scaffolds and builds.

## Selective Reading Rule

Read ONLY the references relevant to the request. Check the content map and open what you need.

| Reference | Description | When to read |
| --- | --- | --- |
| [project-detection](references/project-detection.md) | Keyword matrix, project type detection | Starting a new project |
| [tech-stack](references/tech-stack.md) | Default stack and alternatives | Choosing technologies |
| [agent-coordination](references/agent-coordination.md) | Persona pipeline and execution order | Coordinating multi-persona work |
| [scaffolding](references/scaffolding.md) | Directory structure, core files | Creating the project structure |
| [feature-building](references/feature-building.md) | Feature analysis, error handling | Adding features to an existing project |

## Templates

Quick-start scaffolding for new projects. Match the request to one template, **read the matching
template only**, and follow its stack and structure in the Setup tasks of `tasks.md`.

| Template | Tech stack | When to use |
| --- | --- | --- |
| [nextjs-fullstack](references/template-nextjs-fullstack.md) | Next.js + Prisma | Full-stack web app |
| [nextjs-saas](references/template-nextjs-saas.md) | Next.js + Stripe | SaaS product |
| [nextjs-static](references/template-nextjs-static.md) | Next.js + Motion | Landing page |
| [nuxt-app](references/template-nuxt-app.md) | Nuxt 4 + Pinia | Vue full-stack app |
| [express-api](references/template-express-api.md) | Express + JWT | REST API |
| [python-fastapi](references/template-python-fastapi.md) | FastAPI | Python API |
| [react-native-app](references/template-react-native-app.md) | Expo + Zustand | Mobile app |
| [flutter-app](references/template-flutter-app.md) | Flutter + Riverpod | Cross-platform mobile |
| [electron-desktop](references/template-electron-desktop.md) | Electron + React | Desktop app |
| [chrome-extension](references/template-chrome-extension.md) | Chrome MV3 | Browser extension |
| [cli-tool](references/template-cli-tool.md) | Node.js + Commander | CLI app |
| [monorepo-turborepo](references/template-monorepo-turborepo.md) | Turborepo + pnpm | Monorepo |
| [astro-static](references/template-astro-static.md) | Astro + MDX | Blog / documentation |

## Versions

Templates write `<package>@<version>` where a command generates or copies code (scaffolders,
`shadcn`, plugins), never `@latest`: that run could not be repeated.

- The plan resolves each `<version>` with `npm view <package> version` and records it in
  `plan.md` and in `tech.md` › Dependencies; the scaffold task runs the command with that
  version.
- `npm create X@<version>` runs the package `create-X`, with its own version line: resolve it
  with `npm view create-X version` (`npm create astro` → `create-astro`), and `@scope/X` with
  `npm view @scope/create-X version`.
- A major written in a template (`prisma@7`) is not a placeholder: the template's code depends on
  that major. Keep it when a newer major is out.
- If the lookup fails (offline, proxy, registry down), the plan records
  `<package>: version unresolved` with the command and its output. The scaffold task tries
  again before it runs; if that fails too, it is an `environment` failure (retry, then `[!]`),
  never a fallback to `@latest`.

## Where This Skill Fits

| Step | Owner | What app-builder contributes |
| --- | --- | --- |
| Questions | `{{CMD:redevkit-new}}` / `{{CMD:redevkit-plan}}` | Only what changes stack or architecture (shared question protocol) |
| Plan | `{{CMD:redevkit-plan}}` | Project Type (one of the values of the plan stage, never a label of project-detection), stack, template, structure in `specs/NNN-short-name/plan.md` |
| Design gate | `{{SKILL:design-spec}}` | Projects with UI need `DESIGN.md` at the root before UI tasks |
| Scaffold | `{{CMD:redevkit-create}}` (Setup tasks) | The chosen template's setup steps |
| Build | `redevkit-orchestrate` | Tasks delegated to the personas below |
| Preview | `{{CMD:redevkit-preview}}` | Dev command and port come from `tech.md`, the `package.json` scripts and the framework conventions |

The name of the chosen template goes in `plan.md` (Project Structure): `{{CMD:redevkit-create}}`
reads it there. The alternatives considered go in `research.md`.

## Application Root

The application root is the project root, the folder with `.redevkit/`, `specs/` and `DESIGN.md`:
the audits and the commands run there and do not see an app left in a subfolder.

- A step that creates the project directory means the project root, which already exists.
- A scaffolder refuses the root because it is not empty; never force it. Run it from the root into
  a new `<project-name>` subfolder, with its no-install and no-git options when it has them
  (`create-next-app`: `--skip-install --disable-git`). Then move everything up, dotfiles included
  but never its `.git` or `node_modules`, delete the subfolder this step created, and install in
  the root.
- `.gitignore`: keep the lines of both files, with `.env*` followed by `!.env.example`, always below
  the last `.env*` line (the last match wins): the example is versioned, the secrets are not.
- `AGENTS.md` and `CLAUDE.md`: keep the text of the root, with the kit's managed block, and append
  the scaffold's below it. Any other file that exists in both places stops for confirmation (G4).
- In a monorepo the workspace is the root, and each app is scaffolded straight into its new
  `apps/<name>` folder.

## Related Personas

| Persona | Role |
| --- | --- |
| `project-planner` | Task breakdown, dependency order |
| `frontend-specialist` | UI components, pages |
| `backend-specialist` | API, business logic |
| `database-architect` | Schema, migrations |
| `devops-engineer` | Environment, deployment |

## Usage Example

```text
User: "Make an Instagram clone with photo sharing and likes"

App Builder process:
1. Project type: social media app
2. Stack: Next.js + Prisma + Cloudinary + Clerk
3. Plan (specs/NNN-photo-sharing/plan.md):
   ├─ Database schema (users, posts, likes, follows)
   ├─ Server Actions (posts, likes, follows); Route Handlers only for webhooks
   ├─ Pages (feed, profile, upload)
   └─ Components (PostCard, Feed, LikeButton)
4. DESIGN.md gate (UI project)
5. Tasks per persona, approved at the plan gate
6. Build with redevkit-create, then preview with redevkit-preview
```
