# Next.js Full-Stack Template (2026 Edition)

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology | Version / Notes |
|-----------|------------|-----------------|
| Framework | Next.js | v16+ (App Router, Turbopack) |
| Runtime | Node.js | Active LTS (26 as of 2026-12) |
| Language | TypeScript | v5+ (Strict Mode) |
| Database | PostgreSQL | Prisma 7 with the `pg` driver adapter (major pinned) |
| Styling | Tailwind CSS | v4.0 (Zero-config, CSS-first) |
| Auth | Better Auth / Clerk | `proxy.ts` redirects on a missing cookie; the DAL and each Server Action verify the session |
| UI Logic | React 19 | Server Actions, useActionState |
| Validation | Zod | Schema validation (API & Forms) |

---

## Directory Structure

```text
project-name/
├── prisma/
│   └── schema.prisma       # Database schema
├── prisma7.config.ts       # Prisma CLI config, created by `prisma init`
├── src/
│   ├── app/
│   │   ├── (auth)/         # Route group: login/page.tsx, register/page.tsx
│   │   ├── (dashboard)/    # Protected routes: layout.tsx, dashboard/page.tsx
│   │   ├── api/            # Route Handlers (auth handler, webhooks, external integration)
│   │   │   └── auth/[...all]/route.ts # Better Auth handler
│   │   ├── layout.tsx      # Root Layout (Metadata, Providers)
│   │   ├── page.tsx        # Landing Page
│   │   └── globals.css     # Tailwind v4 config (@theme) lives here
│   ├── components/
│   │   ├── ui/             # Reusable UI (Button, Input)
│   │   └── forms/          # Client forms using useActionState
│   ├── lib/
│   │   ├── auth.ts         # Better Auth config
│   │   ├── db.ts           # Prisma singleton client
│   │   ├── utils.ts        # Helper functions
│   │   └── dal.ts          # Data Access Layer (Server-only)
│   ├── generated/prisma/   # Written by `prisma generate` (git-ignored)
│   ├── actions/            # Server Actions (Mutations)
│   ├── types/              # Global TS Types
│   └── proxy.ts            # Auth and redirects (same level as app/)
├── public/
├── DESIGN.md               # Visual source-of-truth tokens & rationale (MANDATORY before UI)
├── next.config.ts          # TypeScript Config
└── package.json
```

---

## Key Concepts (Updated)

| Concept | Description |
|---------|-------------|
| Server Components | Render on server (default). Direct DB access (Prisma) without APIs. |
| Server Actions | Handle Form mutations. Replaces traditional API Routes. Use in action={}. |
| React 19 Hooks | Form state management: useActionState, useFormStatus, useOptimistic. |
| Data Access Layer | Data security. Separation of DB logic (DTOs) for safe reuse. |
| Tailwind v4 | Styling engine. No tailwind.config.js. Config directly in CSS. |

---

## Environment Variables

| Variable | Purpose |
|----------|---------|
| DATABASE_URL | PostgreSQL connection string (Prisma), in `.env` |
| NEXT_PUBLIC_APP_URL | Public application URL |
| BETTER_AUTH_SECRET | Better Auth secret (default auth), at least 32 random characters |
| BETTER_AUTH_URL | Base URL of the app for Better Auth |
| NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY | Auth (if using Clerk instead) |
| CLERK_SECRET_KEY | Clerk secret (server only, if using Clerk) |

---

## Setup Steps

1. Initialize Project:

   ```bash
   npx create-next-app@<version> <project-name> --typescript --tailwind --eslint --app --src-dir --import-alias "@/*" --skip-install --disable-git
   # Any flag skips the prompts and takes the defaults for the rest, so every choice is a flag
   ```

   Then move it to the project root and install there (`SKILL.md`, Application Root). Add the script
   `"typecheck": "next typegen && tsc --noEmit"`: before the first build, `tsc` alone fails on the global
   `LayoutProps` that the scaffold uses, and the code is right.

2. Install DB, Auth & Validation:

   ```bash
   npm install @prisma/client@7 @prisma/adapter-pg@7 better-auth zod
   npm install -D prisma@7 dotenv
   ```

   Keep the `@7` on the three Prisma packages: an unpinned install brings the Prisma 8 CLI, which
   does not read `schema.prisma` and has no `db push` or `generate`. Better Auth's Prisma adapter
   needs Prisma 7 or older. With Clerk, install its SDK instead of `better-auth`.

3. Configure Tailwind v4 (If missing):
   Ensure `src/app/globals.css` uses the new import syntax instead of a config file:

   ```css
   @import "tailwindcss";

   @theme {
     --color-primary: oklch(0.5 0.2 240); /* DESIGN.md colors.primary */
     --font-sans: "Your DESIGN.md font", system-ui, sans-serif; /* load it with next/font */
   }
   ```

4. Create the Prisma files:

   ```bash
   npx --no-install prisma init --datasource-provider postgresql --output ../src/generated/prisma --no-skills
   ```

   It writes `prisma/schema.prisma`, `prisma7.config.ts` (`prisma.config.ts` before 7.10) and
   `.env`. Set `DATABASE_URL` in `.env`, which the Prisma CLI and Next.js both read: the CLI never
   reads `.env.local`. The other secrets go in `.env.local`.

5. Write `src/lib/db.ts` with the generated client and the driver adapter:

   ```ts
   import { PrismaPg } from "@prisma/adapter-pg";
   import { PrismaClient } from "../generated/prisma/client";

   const globalForPrisma = globalThis as unknown as { db?: PrismaClient };
   export const db =
     globalForPrisma.db ??
     new PrismaClient({ adapter: new PrismaPg({ connectionString: process.env.DATABASE_URL }) });
   if (process.env.NODE_ENV !== "production") globalForPrisma.db = db;
   ```

6. Write `src/lib/auth.ts` (`prismaAdapter(db, { provider: "postgresql" })`, `nextCookies()` as the
   last plugin) and `src/app/api/auth/[...all]/route.ts` (`toNextJsHandler(auth)`), then sync the
   database:

   ```bash
   npx --no-install prisma generate   # first: lib/auth.ts imports the generated client
   npx auth@<version> generate --yes  # adds the Better Auth models to schema.prisma
   # Add the app models to schema.prisma
   npx --no-install prisma db push
   npx --no-install prisma generate   # again after every schema change: db push does not run it
   ```

   Add the script `"postinstall": "prisma generate"`: the client is git-ignored, so a fresh clone, CI
   and the deploy build need it (a Dockerfile copies `prisma/` and `prisma7.config.ts` before
   `npm ci`).

7. Run Developer Server:

   ```bash
   npm run dev
   # Turbopack is the default bundler in Next.js 16
   ```

---

## Best Practices (2026 Standards)

- **Fetch Data**: Call Prisma directly in Server Components (async/await). Do not use useEffect for initial data fetching. The scaffold enables `cacheComponents`: a query outside `<Suspense>` or a `"use cache"` function fails the build.
- **Mutations**: Use Server Actions combined with React 19's `useActionState` to handle loading and error states instead of manual useState.
- **Type Safety**: Share Zod schemas between Server Actions (input validation) and Client Forms.
- **Security**: Always validate input data with Zod before passing it to Prisma.
- **Styling**: Use native CSS variables in Tailwind v4 for easier dynamic theming.
