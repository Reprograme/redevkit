# Nuxt 4 Full-Stack Template (2026 Edition)

> Modern full-stack template for Nuxt 4. Versions reflect the latest stable line verified 2026-05; pin to current stable when scaffolding.

## Tech Stack

| Component | Technology | Version / Notes |
|-----------|------------|-----------------|
| Framework | Nuxt | v4+ (app/ srcDir structure) |
| UI Engine | Vue | v3 (stable) |
| Language | TypeScript | v5+ (Strict Mode) |
| State | Pinia | v3+ (setup store syntax) |
| Database | PostgreSQL | Prisma 7 with the `pg` driver adapter (major pinned) |
| Styling | Tailwind CSS | v4 (@tailwindcss/vite plugin) |
| UI Lib | Nuxt UI | v4, optional: install only if the plan lists it (its module sets up Tailwind v4 itself) |
| Validation | Zod | Schema validation |

---

## Directory Structure (Nuxt 4 Standard)

Nuxt 4 defaults `srcDir` to `app/`, keeping client code separate from `server/` and root config.

```text
project-name/
├── app/                  # Application source (Nuxt 4 srcDir)
│   ├── assets/css/
│   │   └── main.css      # Tailwind v4 import
│   ├── components/       # Auto-imported components
│   ├── composables/      # Auto-imported logic
│   ├── layouts/
│   ├── middleware/
│   ├── pages/            # File-based routing
│   ├── plugins/
│   ├── stores/           # Pinia stores
│   ├── app.vue           # Root component
│   └── app.config.ts     # Reactive runtime config
├── server/               # Nitro server engine
│   ├── api/              # API routes (e.g. /api/users)
│   ├── routes/           # Server routes
│   ├── generated/prisma/ # Written by `prisma generate` (git-ignored)
│   └── utils/            # Server-only helpers (db.ts: Prisma client)
├── shared/               # Isomorphic code (types, Zod schemas)
├── prisma/
│   └── schema.prisma
├── prisma7.config.ts     # Prisma CLI config, created by `prisma init`
├── public/
├── nuxt.config.ts
└── package.json
```

---

## Key Concepts (2026)

| Concept | Description |
|---------|-------------|
| **app/ srcDir** | Client code lives under `app/`, cleanly separated from `server/` and config |
| **shared/** | Isomorphic code (types, Zod validators) usable in both Vue app and Nitro server |
| **Server Engine** | Nitro-based; API routes in `server/api/`, Prisma client in `server/utils/` |
| **Tailwind v4** | CSS-first config; theme lives in CSS via `@theme`, no `tailwind.config.js` |
| **Vapor Mode** | Experimental no-VDOM renderer (not GA in 2026). Opt-in per component via `<script setup vapor>` when shipped |

---

## Environment Variables

| Variable | Purpose |
|----------|---------|
| DATABASE_URL | Prisma connection string (PostgreSQL) |
| NUXT_PUBLIC_APP_URL | Canonical URL; overrides `runtimeConfig.public.appUrl`, which must exist in `nuxt.config.ts` |
| NUXT_SESSION_PASSWORD | Session encryption key (`nuxt-auth-utils`, if used) |

---

## Setup Steps

1. Initialize project:

   ```bash
   npm create nuxt@<version> <project-name> -- --template minimal --packageManager npm --no-modules --no-install --no-gitInit
   ```

   Then move it to the project root and install there (`SKILL.md`, Application Root).

2. Install core deps:

   ```bash
   npm install @pinia/nuxt @prisma/client@7 @prisma/adapter-pg@7 zod   # Prisma 7 needs the driver adapter
   npm install -D prisma@7 dotenv
   ```

   Keep the `@7` on the three Prisma packages: an unpinned install brings the Prisma 8 CLI, which
   does not read `schema.prisma` and has no `db push` or `generate`.

3. Setup Tailwind v4 (first-party Vite plugin, NOT @nuxtjs/tailwindcss):

   ```bash
   npm install tailwindcss @tailwindcss/vite
   ```

   Add to `nuxt.config.ts`:

   ```ts
   import tailwindcss from '@tailwindcss/vite'
   export default defineNuxtConfig({
     modules: ['@pinia/nuxt'],
     runtimeConfig: { public: { appUrl: '' } }, // filled by NUXT_PUBLIC_APP_URL
     vite: { plugins: [tailwindcss()] },
     css: ['~/assets/css/main.css']
   })
   ```

4. Configure CSS in `app/assets/css/main.css`:

   ```css
   @import "tailwindcss";
   @theme {
     --color-primary: oklch(0.6 0.15 150); /* DESIGN.md colors.primary */
   }
   ```

5. Set up the database:

   ```bash
   npx --no-install prisma init --datasource-provider postgresql --output ../server/generated/prisma --no-skills
   # Set DATABASE_URL in .env, then write prisma/schema.prisma
   npx --no-install prisma db push
   npx --no-install prisma generate   # after every schema change: db push does not run it
   ```

   `prisma init` writes `prisma7.config.ts` (`prisma.config.ts` before 7.10), which loads `.env` with
   `dotenv`. Create the client in `server/utils/db.ts`:

   ```ts
   import { PrismaPg } from '@prisma/adapter-pg'
   import { PrismaClient } from '../generated/prisma/client'

   export const db = new PrismaClient({
     adapter: new PrismaPg({ connectionString: process.env.DATABASE_URL })
   })
   ```

   Change the scaffold's script to `"postinstall": "prisma generate && nuxt prepare"`: the client is
   git-ignored, so a fresh clone, CI and the deploy build need it (a Dockerfile copies `prisma/` and
   `prisma7.config.ts` before `npm ci`).

6. Run development:

   ```bash
   npm run dev
   ```

---

## Best Practices

- **Data Fetching**: Use `useFetch`/`useAsyncData` for SSR-friendly data; reserve `server: false` for client-only work.
- **State**: Use Pinia (`defineStore`) for global state, Nuxt's `useState` for simple shared SSR state.
- **Validation**: Define Zod schemas in `shared/` and reuse on client forms and Nitro API routes.
- **Type Safety**: API route types are inferred automatically with `$fetch`.
- **Server-only**: Instantiate the Prisma client in `server/utils/` so it never leaks to the client bundle.
