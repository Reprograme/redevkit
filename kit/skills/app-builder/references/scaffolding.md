# Project Scaffolding

> Directory structure and core files for new projects.

---

## Next.js Full-Stack Structure (Next.js 16 Optimized)

```text
project-name/
├── src/
│   ├── app/                        # Routes only (thin layer)
│   │   ├── layout.tsx
│   │   ├── page.tsx
│   │   ├── globals.css             # Tailwind v4 config (@theme) lives here
│   │   ├── (auth)/                 # Route group - auth pages
│   │   │   ├── login/page.tsx
│   │   │   └── register/page.tsx
│   │   ├── (dashboard)/            # Route group - dashboard layout
│   │   │   ├── layout.tsx
│   │   │   └── dashboard/page.tsx  # URL /dashboard
│   │   └── api/                    # Route Handlers (auth handler, webhooks, external clients)
│   │       └── [resource]/route.ts
│   │
│   ├── components/                 # UI components
│   │   ├── ui/                     # Reusable primitives (Button, Input)
│   │   └── forms/                  # Client forms (useActionState)
│   │
│   ├── lib/                        # Shared utilities & server-only logic
│   │   ├── db.ts                   # Prisma singleton client
│   │   ├── dal.ts                  # Data Access Layer (server-only, DTOs)
│   │   └── utils.ts                # Helper functions
│   │
│   ├── actions/                    # Server Actions (mutations)
│   │
│   ├── types/                      # Global TypeScript types
│   │
│   ├── generated/prisma/           # Written by `prisma generate` (git-ignored)
│   │
│   └── proxy.ts                    # Network boundary (auth, redirects), next to app/
│
├── prisma/
│   ├── schema.prisma
│   ├── migrations/
│   └── seed.ts                     # Optional: `npx --no-install prisma db seed` runs it (see below)
├── prisma7.config.ts               # Prisma 7 CLI config (prisma.config.ts before 7.10)
│
├── public/
├── DESIGN.md                       # Design source-of-truth tokens & rationale (MANDATORY for UI)
├── .env.example                    # Versioned: needs `!.env.example` in .gitignore
├── .env                            # DATABASE_URL (read by the Prisma CLI and Next.js; git-ignored)
├── .env.local                      # Other secrets (git-ignored)
├── package.json
├── next.config.ts
├── tsconfig.json
└── README.md
```

---

## Structure Principles

| Principle | Implementation |
|-----------|----------------|
| **Thin routes** | `app/` only for routing + layouts, logic lives in `actions/` and `lib/` |
| **Server/Client separation** | Server-only logic in `lib/dal.ts`, prevents accidental client imports |
| **Data Access Layer** | `lib/dal.ts` centralizes DB access and returns DTOs for safe reuse |
| **Mutations via Server Actions** | `actions/` holds Server Actions, called from forms with `useActionState` |
| **Route groups** | `(groupName)/` for layout sharing without URL impact. `(dashboard)/page.tsx` is the route `/`, like `app/page.tsx`: the root page wins without a warning and the other is never served, so each group's pages go in a route folder |
| **Reusable UI** | `components/ui/` for primitives, `components/forms/` for client forms |

---

| File | Purpose |
|------|---------|
| `src/proxy.ts` | Next.js 16 network boundary logic (auth, redirects). Renamed from `middleware.ts`, runs on Node.js runtime. Same level as `app/`: with a `src/` directory, a root `proxy.ts` is ignored |
| `DESIGN.md` | Single source of truth for visual tokens (YAML frontmatter) & rationale (MANDATORY before UI) |
| `package.json` | Dependencies |
| `next.config.ts` | Next.js config (TypeScript) |
| `tsconfig.json` | TypeScript + path aliases (`@/*`) |
| `.env.example` | Environment template, versioned: in `.gitignore`, `.env*` (`create-next-app` writes it, and it hides this file) followed by `!.env.example`, always below the last `.env*` line |
| `README.md` | Project documentation |
| `.gitignore` | Git ignore rules |
| `prisma/schema.prisma` | Database schema |
| `prisma/seed.ts` | Only when the plan asks for seed data: install `tsx` as a dev dependency and set `seed: "tsx prisma/seed.ts"` under `migrations` in the Prisma config; no other Prisma command runs it |
| `src/app/globals.css` | Tailwind v4 config via `@theme` (no `tailwind.config.js`) |

---

## Path Aliases (tsconfig.json)

```json
{
  "compilerOptions": {
    "paths": {
      "@/*": ["./src/*"],
      "@/components/*": ["./src/components/*"],
      "@/lib/*": ["./src/lib/*"],
      "@/actions/*": ["./src/actions/*"]
    }
  }
}
```

---

## When to Use What

| Need | Location |
|------|----------|
| New page/route | `app/(group)/<route>/page.tsx` |
| Reusable button/input | `components/ui/` |
| Client form | `components/forms/` |
| Server action (mutation) | `actions/` |
| Data fetching / DB query | `lib/dal.ts` |
| Prisma client | `lib/db.ts` |
| Helper function | `lib/utils.ts` |
| Auth / redirect logic | `proxy.ts` |
