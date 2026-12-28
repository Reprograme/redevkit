# Turborepo Monorepo Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Build System | Turborepo 2.x |
| Package Manager | pnpm |
| Apps | Next.js, Express |
| Packages | Shared UI, Config, Types, Utils |
| Language | TypeScript |

---

## Directory Structure

```text
project-name/
├── apps/
│   ├── web/             # Next.js app
│   ├── api/             # Express API
│   └── docs/            # Documentation
├── packages/
│   ├── ui/              # Shared components (@repo/ui)
│   ├── config/          # ESLint, TS, Tailwind presets (@repo/config)
│   ├── types/           # Shared types (@repo/types)
│   └── utils/           # Shared utilities (@repo/utils)
├── turbo.json           # "tasks" key (renamed from "pipeline" in v2)
├── pnpm-workspace.yaml
└── package.json         # requires "packageManager" field
```

---

## Key Concepts

| Concept | Description |
|---------|-------------|
| Workspaces | Globs declared in `pnpm-workspace.yaml` |
| Pipeline | `turbo.json` `tasks` graph (NOT `pipeline` — renamed in v2) |
| Caching | Remote/local task caching |
| Dependencies | `workspace:*` protocol, `@repo/*` namespace |
| Env mode | v2 is strict — declare task `env`/`globalEnv` or caching breaks |

---

## Turbo Tasks (turbo.json)

> `tasks` is the v2 key. The `pipeline` key was renamed — migrate with `npx @turbo/codemod@<version> rename-pipeline .` (without the path it asks, and fails in a run without a terminal).

| Task | Depends On | Outputs |
|------|------------|---------|
| build | ^build (dependencies first) | `[".next/**", "!.next/cache/**", "!.next/dev/**", "dist/**"]` |
| dev | cache: false, persistent | none |
| lint | ^build | none |
| test | ^build | none, or the report folder (`coverage/**`) |

Without `outputs`, Turborepo caches only the log: a cache hit reports `build` as done and restores no
file. List the build folder of every app and package.

---

## Setup Steps

1. Create root directory
2. `pnpm init`
3. Create pnpm-workspace.yaml
4. `pnpm add -Dw turbo`, then add the root scripts: `"dev": "turbo run dev"`,
   `"build": "turbo run build"`, `"lint": "turbo run lint"`, `"test": "turbo run test"`
5. Create turbo.json
6. Add apps and packages. `pnpm init` (11 or newer) records pnpm in `devEngines`, so npm and its
   runner refuse the root (`EBADDEVENGINES`): create the `apps/` folder (`create-next-app` fails without it), run the
   generators with `pnpm dlx create-next-app@<version> apps/web ...` and the tools with `pnpm exec`. Delete the
   `pnpm-workspace.yaml` that a generator leaves in `apps/<name>`: pnpm ignores its settings there, or takes
   the app for a workspace of its own
7. `pnpm install`. If it stops with `ERR_PNPM_IGNORED_BUILDS` (`esbuild`, which `tsx` brings, has an
   install script), show the user the packages it lists and approve only those they accept:
   `pnpm approve-builds <name>...`, recorded under `allowBuilds` in `pnpm-workspace.yaml`; never
   `dangerouslyAllowAllBuilds` or `--all`
8. `pnpm dev`

---

## Common Commands

| Command | Description |
|---------|-------------|
| `pnpm dev` | Run all apps |
| `pnpm build` | Build all |
| `pnpm --filter web dev` | Run specific app |
| `pnpm --filter web add axios` | Add dep to app |

The filter is the `name` in the app's `package.json` (`create-next-app apps/web` writes `web`). A name that
matches nothing exits 0 without doing anything.

---

## Best Practices

- Split `apps/` (deployable) from `packages/` (libraries, shared config)
- Namespace internal packages with `@repo/*`; reference via `workspace:*`
- Define entrypoints with the `exports` field (better tree-shaking than barrel files)
- Share tsconfig/eslint from `packages/config`
- Declare task `env`/`globalEnv` explicitly (v2 strict env mode)
- Use Turbo remote caching for CI
