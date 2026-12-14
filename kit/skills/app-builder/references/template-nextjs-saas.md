# Next.js SaaS Template (Updated 2026)

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology | Version / Notes |
|-----------|------------|-----------------|
| Framework | Next.js | v16+ (App Router, React Compiler) |
| Runtime | Node.js | v24 (Krypton LTS) |
| Auth | Auth.js | v5 (`next-auth`, still on the `beta` dist-tag; formerly NextAuth). Alternative: Clerk |
| Payments | Stripe API | Pin `apiVersion` in the Stripe client |
| Database | PostgreSQL | Prisma v7+ (Serverless Driver) |
| Email | Resend | React Email |
| UI | Tailwind CSS | v4 (Oxide Engine, no config file) |

---

## Directory Structure

```text
project-name/
├── prisma/
│   └── schema.prisma    # Database Schema
├── src/
│   ├── actions/         # NEW: Server Actions (Replaces API Routes for data mutation)
│   │   ├── auth-actions.ts
│   │   ├── billing-actions.ts
│   │   └── user-actions.ts
│   ├── app/
│   │   ├── (auth)/      # Route Group: Login, register
│   │   ├── (dashboard)/ # Route Group: Protected routes (App Layout)
│   │   ├── (marketing)/ # Route Group: Landing, pricing (Marketing Layout)
│   │   ├── api/         # Only used for Webhooks or Edge cases
│   │   │   └── webhooks/stripe/
│   │   └── globals.css  # Tailwind v4 imports (@theme in CSS)
│   ├── components/
│   │   ├── emails/      # React Email templates
│   │   ├── forms/       # Client components using useActionState (React 19)
│   │   └── ui/          # Shadcn UI
│   └── lib/
│       ├── auth.ts      # Auth.js v5 config
│       ├── db.ts        # Prisma Singleton
│       ├── data/        # Data Access Layer (server-only reads)
│       └── stripe.ts    # Stripe Singleton
├── DESIGN.md            # Visual source-of-truth tokens & rationale (MANDATORY before UI)
└── package.json
```

---

## SaaS Features

| Feature | Implementation |
|---------|---------------|
| Auth | Auth.js v5 + Passkeys + OAuth |
| Data Mutation | Server Actions (No API routes) |
| Subscriptions | Stripe Checkout & Customer Portal |
| Webhooks | Asynchronous Stripe event handling |
| Email | Transactional via Resend |
| Validation | Zod (Server-side validation) |

---

## Database Schema

| Model | Fields (Key fields) |
|-------|---------------------|
| User | id, email, stripeCustomerId, subscriptionId, plan |
| Account | OAuth provider data (Google, GitHub...) |
| Session | User sessions (Database strategy) |

---

## Environment Variables

| Variable | Purpose |
|----------|---------|
| DATABASE_URL | Prisma connection string (Postgres) |
| AUTH_SECRET | Replaces NEXTAUTH_SECRET (Auth.js v5) |
| STRIPE_SECRET_KEY | Payments (Server-side) |
| STRIPE_WEBHOOK_SECRET | Webhook verification |
| RESEND_API_KEY | Email sending |
| NEXT_PUBLIC_APP_URL | Application Canonical URL |

---

## Setup Steps

1. Initialize project (Node 24):

   ```bash
   npx create-next-app@<version> <project-name> --typescript --tailwind --eslint
   ```

2. Install core libraries:

   ```bash
   npm install next-auth@<version> stripe resend @prisma/client @prisma/adapter-pg
   # next-auth v5 is on the beta dist-tag: resolve with npm view next-auth@beta version
   npm install -D prisma
   ```

3. Tailwind v4 (installed by `--tailwind`; `src/app/globals.css` starts with):

   ```css
   @import "tailwindcss";
   ```

4. Configure environment (.env.local)

5. Sync Database:

   ```bash
   npx prisma init   # once; then write schema.prisma
   npx prisma db push
   ```

   Prisma 7: `lib/db.ts` passes a driver adapter
   (`new PrismaClient({ adapter: new PrismaPg({ connectionString: process.env.DATABASE_URL }) })`),
   and the CLI reads `DATABASE_URL` through `prisma.config.ts`, which loads no env file by itself:
   `import "dotenv/config"` there reads `.env` (not `.env.local`; `dotenv` is a dev dependency).

6. Run local Webhook:

   ```bash
   stripe listen --forward-to localhost:3000/api/webhooks/stripe   # Stripe CLI
   ```

7. Run project:

   ```bash
   npm run dev
   ```
