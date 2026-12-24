# Express.js API Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Runtime | Node.js Active LTS (26 as of 2026-12) |
| Framework | Express 5 (stable, default on npm) |
| Language | TypeScript |
| Database | PostgreSQL + Prisma 7 with the `pg` driver adapter (major pinned) |
| Validation | Zod |
| Auth | JWT + bcrypt |

---

## Directory Structure

```text
project-name/
├── prisma/
│   └── schema.prisma
├── prisma7.config.ts    # Prisma CLI config, created by `prisma init`
├── src/
│   ├── app.ts           # Express app + middleware wiring (no listen)
│   ├── server.ts        # Bootstrap: import "dotenv/config", then listen() — split for testability
│   ├── config/          # Environment
│   ├── lib/db.ts        # Prisma client with the driver adapter
│   ├── generated/prisma/ # Written by `prisma generate` (git-ignored)
│   ├── routes/          # Route definitions only
│   ├── controllers/     # HTTP layer (req/res, calls services)
│   ├── services/        # Business logic
│   ├── middlewares/
│   │   ├── auth.ts      # JWT verify
│   │   ├── error.ts     # Error handler
│   │   └── validate.ts  # Zod validation
│   ├── schemas/         # Zod schemas
│   └── utils/
├── tests/
├── tsconfig.json
└── package.json
```

---

## Middleware Stack

| Order | Middleware |
|-------|------------|
| 1 | morgan (logging; first, so it also logs CORS preflights and rejected bodies) |
| 2 | helmet (security) |
| 3 | cors |
| 4 | compression |
| 5 | body parsing |
| 6 | routes |
| 7 | error handler (last, 4-arg signature) |

---

## API Response Format

| Type | Structure |
|------|-----------|
| Success | `{ success: true, data: {...} }` |
| Error | `{ success: false, error: { code: "...", message: "..." }, details: [...] }` |

---

## Setup Steps

1. Create project directory
2. `npm init -y`
3. Install deps: `npm install express helmet cors compression morgan dotenv @prisma/client@7 @prisma/adapter-pg@7 zod bcrypt jsonwebtoken` (Prisma 7 needs the driver adapter)
4. Install devDeps: `npm install -D prisma@7 tsx typescript @types/node @types/express @types/cors @types/compression @types/morgan @types/bcrypt @types/jsonwebtoken`

   Keep the `@7` on the three Prisma packages: an unpinned install brings the Prisma 8 CLI, which
   does not read `schema.prisma` and has no `db push` or `generate`.
5. Create `tsconfig.json`. `include` keeps `tests/` and `prisma7.config.ts`, which are outside
   `rootDir`, out of the build. With `"type": "module"`, relative imports end in `.js`

   ```json
   {
     "compilerOptions": {
       "module": "nodenext",
       "rootDir": "src",
       "outDir": "dist",
       "types": ["node"],
       "strict": true
     },
     "include": ["src"]
   }
   ```

6. Create the Prisma files: `npx --no-install prisma init --datasource-provider postgresql --output ../src/generated/prisma --no-skills`.
   It writes `prisma/schema.prisma`, `prisma7.config.ts` (`prisma.config.ts` before 7.10) and `.env`.
   Set `DATABASE_URL` in `.env`, then write the models
7. `npx --no-install prisma db push`, then `npx --no-install prisma generate` (after every schema change: `db push` does not run
   it). Add the script `"postinstall": "prisma generate"`: the client is git-ignored, so a fresh clone,
   CI and the deploy build need it (a Dockerfile copies `prisma/` and `prisma7.config.ts` before `npm ci`)
8. Write `src/lib/db.ts`:

   ```ts
   import { PrismaPg } from "@prisma/adapter-pg";
   import { PrismaClient } from "../generated/prisma/client"; // "client.js" when the package is ESM

   export const db = new PrismaClient({
     adapter: new PrismaPg({ connectionString: process.env.DATABASE_URL }),
   });
   ```

9. Put `import "dotenv/config"` on the first line of `src/server.ts`: `tsx` and `node` load no `.env`
   by themselves
10. Add the scripts `"dev": "tsx watch src/server.ts"`, `"typecheck": "tsc --noEmit"`,
    `"build": "tsc"` and `"start": "node dist/server.js"` (`tsx` runs the code without checking
    types), then `npm run typecheck` and `npm run dev`

---

## Best Practices

- Split `app.ts` (wiring) from `server.ts` (`listen`) so the app imports cleanly into tests
- Layer architecture (routes → controllers → services)
- Validate all inputs with Zod at the route boundary
- Centralized error handler last (Express 5 auto-forwards rejected promises — no manual catch wrapper needed)
- Environment-based config
- Use Prisma for type-safe DB access
