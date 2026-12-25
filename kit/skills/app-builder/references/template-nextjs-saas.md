# Next.js SaaS Template (Updated 2026)

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology | Version / Notes |
|-----------|------------|-----------------|
| Framework | Next.js | v16+ (App Router, React Compiler) |
| Runtime | Node.js | Active LTS (26 as of 2026-12) |
| Auth | Better Auth | With the `@better-auth/passkey` plugin. Alternative: Clerk |
| Payments | Stripe API | Pin `apiVersion` in the Stripe client |
| Database | PostgreSQL | Prisma 7 with the `pg` driver adapter (major pinned) |
| Email | Resend | React Email (`react-email`; `render()` gives the `html` to send) |
| UI | Tailwind CSS | v4 (Oxide Engine, no config file) |

---

## Directory Structure

```text
project-name/
├── prisma/
│   └── schema.prisma    # Database Schema
├── prisma7.config.ts    # Prisma CLI config, created by `prisma init`
├── src/
│   ├── actions/         # NEW: Server Actions (Replaces API Routes for data mutation)
│   │   ├── auth-actions.ts
│   │   ├── billing-actions.ts
│   │   └── user-actions.ts
│   ├── app/
│   │   ├── (auth)/      # Route Group: Login, register
│   │   ├── (dashboard)/ # Route Group: Protected routes (App Layout), dashboard/page.tsx
│   │   ├── (marketing)/ # Route Group: Landing (the only `/` page), pricing (Marketing Layout)
│   │   ├── api/         # Only the auth handler, webhooks and edge cases
│   │   │   ├── auth/[...all]/route.ts # Better Auth handler
│   │   │   └── webhooks/stripe/route.ts
│   │   ├── layout.tsx
│   │   └── globals.css  # Tailwind v4 imports (@theme in CSS)
│   ├── components/
│   │   ├── emails/      # React Email templates
│   │   ├── forms/       # Client components using useActionState (React 19)
│   │   └── ui/          # Shadcn UI
│   ├── generated/prisma/ # Written by `prisma generate` (git-ignored)
│   ├── lib/
│   │   ├── auth.ts      # Better Auth config (server)
│   │   ├── auth-client.ts # createAuthClient with passkeyClient() (client components)
│   │   ├── db.ts        # Prisma Singleton
│   │   ├── data/        # Data Access Layer (server-only reads, verifies the session)
│   │   └── stripe.ts    # Stripe Singleton
│   └── proxy.ts         # Redirects visitors without a session cookie (same level as app/)
├── DESIGN.md            # Visual source-of-truth tokens & rationale (MANDATORY before UI)
└── package.json
```

---

## SaaS Features

| Feature | Implementation |
|---------|---------------|
| Auth | Better Auth + Passkeys + OAuth. The proxy only checks that a cookie exists: pages, Server Actions and the Data Access Layer verify the session (`auth.api.getSession`) |
| Data Mutation | Server Actions (No API routes) |
| Subscriptions | Stripe Checkout & Customer Portal |
| Webhooks | Asynchronous Stripe event handling |
| Email | Transactional via Resend |
| Validation | Zod (Server-side validation) |

---

## Database Schema

| Model | Fields (Key fields) |
|-------|---------------------|
| User | id, email, name, emailVerified; added by the app: stripeCustomerId, subscriptionId, plan |
| Account | OAuth provider data (Google, GitHub...), password hash |
| Session | User sessions (in the database) |
| Verification | Tokens for email verification and password reset |
| Passkey | publicKey, credentialID, counter, userId (passkey plugin) |

`npx auth@<version> generate` writes these models into `schema.prisma`; do not write them by hand. Add the
app's own fields and models afterwards.

---

## Environment Variables

| Variable | Purpose |
|----------|---------|
| DATABASE_URL | Prisma connection string (Postgres), in `.env` |
| BETTER_AUTH_SECRET | Better Auth secret, at least 32 random characters |
| BETTER_AUTH_URL | Base URL of the app for Better Auth |
| STRIPE_SECRET_KEY | Payments (Server-side) |
| STRIPE_WEBHOOK_SECRET | Webhook verification |
| RESEND_API_KEY | Email sending |
| NEXT_PUBLIC_APP_URL | Application Canonical URL |

---

## Setup Steps

1. Initialize project:

   ```bash
   npx create-next-app@<version> <project-name> --typescript --tailwind --eslint --app --src-dir --import-alias "@/*" --react-compiler --skip-install --disable-git
   # Any flag skips the prompts and takes the defaults for the rest, so every choice is a flag
   ```

   Then move it to the project root and install there (`SKILL.md`, Application Root). Add the script
   `"typecheck": "next typegen && tsc --noEmit"`: before the first build, `tsc` alone fails on the global
   `LayoutProps` that the scaffold uses, and the code is right.

   Move the scaffold's `src/app/page.tsx` to `src/app/(marketing)/page.tsx`: with both, the root
   page wins without a warning and the landing page is never served. The scaffold also enables
   `cacheComponents`: a database query outside `<Suspense>` or a `"use cache"` function fails the
   build.

2. Install core libraries:

   ```bash
   npm install better-auth @better-auth/passkey stripe resend react-email zod @prisma/client@7 @prisma/adapter-pg@7
   npm install -D prisma@7 dotenv
   ```

   Keep the `@7` on the three Prisma packages: an unpinned install brings the Prisma 8 CLI, which
   does not read `schema.prisma` and has no `db push` or `generate`. Better Auth's Prisma adapter
   needs Prisma 7 or older.

3. Tailwind v4 (installed by `--tailwind`; `src/app/globals.css` starts with):

   ```css
   @import "tailwindcss";
   ```

4. Create the Prisma files and configure the environment:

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

6. Write the auth files, then sync the database:

   ```ts
   // src/lib/auth.ts
   import { passkey } from "@better-auth/passkey";
   import { betterAuth } from "better-auth";
   import { prismaAdapter } from "better-auth/adapters/prisma";
   import { nextCookies } from "better-auth/next-js";
   import { db } from "@/lib/db";

   export const auth = betterAuth({
     database: prismaAdapter(db, { provider: "postgresql" }),
     // socialProviders or emailAndPassword: a visitor needs an account before adding a passkey
     plugins: [passkey(), nextCookies()], // nextCookies last: it sets cookies from Server Actions
   });
   ```

   ```ts
   // src/app/api/auth/[...all]/route.ts
   import { toNextJsHandler } from "better-auth/next-js";
   import { auth } from "@/lib/auth";

   export const { GET, POST } = toNextJsHandler(auth);
   ```

   ```bash
   npx --no-install prisma generate   # first: lib/auth.ts imports the generated client
   npx auth@<version> generate --yes  # adds the Better Auth models to schema.prisma
   npx --no-install prisma db push
   npx --no-install prisma generate   # again after every schema change: db push does not run it
   ```

   Add the script `"postinstall": "prisma generate"`: the client is git-ignored, so a fresh clone, CI
   and the deploy build need it (a Dockerfile copies `prisma/` and `prisma7.config.ts` before
   `npm ci`).

7. Run local Webhook:

   ```bash
   stripe listen --forward-to localhost:3000/api/webhooks/stripe   # Stripe CLI
   ```

8. Run project:

   ```bash
   npm run dev
   ```
