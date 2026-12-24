# ORM Selection

> Choose ORM based on deployment and DX needs.

## Decision Tree

```text
What's the context?
│
├── Edge deployment / Bundle size matters
│   └── Drizzle (smallest, SQL-like)
│
├── Best DX / Schema-first
│   └── Prisma (migrations, studio)
│
├── Maximum control
│   └── Raw SQL with query builder
│
└── Python ecosystem
    └── SQLAlchemy 2.0 (async support)
```

## Comparison

| ORM | Best For | Trade-offs |
|-----|----------|------------|
| **Drizzle** | Edge, TypeScript | Newer, less examples |
| **Prisma** | DX, schema management | Heavier. Prisma 7 needs a driver adapter for every database, not only on edge runtimes, and `prisma generate` after each schema change. Prisma 8 is a different workflow with no generated `PrismaClient`: pin the major (`@7`) on `prisma`, `@prisma/client` and the adapter |
| **Kysely** | Type-safe SQL builder | Manual migrations |
| **Raw SQL** | Complex queries, control | Manual type safety |
