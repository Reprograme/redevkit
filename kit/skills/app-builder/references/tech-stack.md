# Tech Stack Selection (2026)

> Default and alternative technology choices for web applications.

## Default Stack (Web App - 2026)

```yaml
Frontend:
  framework: Next.js 16 (Stable)
  language: TypeScript 5.7+
  styling: Tailwind CSS v4
  state: React 19 Actions / Server Components
  caching: Next.js 16 Cache Components (Stable)
  bundler: Turbopack (Stable for Dev & Build)

Backend:
  runtime: Node.js Active LTS (26 as of 2026-12)
  framework: Next.js Route Handlers / Hono (for Edge)
  validation: Zod / TypeBox

Database:
  primary: PostgreSQL
  orm: Prisma 7 (pinned; Prisma 8 is a different workflow) / Drizzle
  hosting: Supabase / Neon

Auth:
  provider: Better Auth / Clerk (Auth.js only where the codebase already uses it)

Monorepo:
  tool: Turborepo 2.x
```

## Alternative Options

| Need | Default | Alternative |
|------|---------|-------------|
| Real-time | Supabase Realtime | Socket.io, Ably |
| File storage | Supabase Storage | Cloudinary, AWS S3 |
| Payment | Stripe | LemonSqueezy, Paddle |
| Email | Resend | SendGrid, Postmark |
| Search | Algolia | Typesense, Orama |
| AI / LLM SDK | Vercel AI SDK (`ai` + `@ai-sdk/*`) | LangChain.js, direct REST API |
| Vector Database | PostgreSQL (pgvector via Supabase / Neon) | Pinecone, Qdrant |
| ORM | Prisma ORM | Drizzle ORM, SQL-first (`drizzle-orm` + `drizzle-kit`) |

---

## AI Application Pattern (2026 Standard)

When building an AI or LLM-powered application:

- **Streaming**: Use Vercel AI SDK `streamText` in Route Handlers or Server Actions (`streamUI` belongs to the experimental AI SDK RSC, whose development is paused).
- **UI State**: Leverage `useChat` / `useCompletion` with React 19 optimistic updates.
- **Embeddings & Vector**: Store vectors in PostgreSQL using `pgvector` extension; query via cosine similarity.
- **Safety & Rate Limits**: Protect AI endpoints with rate limiting (`{{SKILLDIR:api-patterns}}/references/rate-limiting.md`) and Zod schema parsing.
