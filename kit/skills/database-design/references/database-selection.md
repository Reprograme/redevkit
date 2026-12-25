# Database Selection

> Choose database based on context, not default.

## Decision Tree

```text
What are your requirements?
│
├── Full relational features needed
│   ├── Self-hosted → PostgreSQL
│   └── Serverless → Neon, Supabase
│
├── SQLite from an edge runtime, or reads from a local synced copy
│   └── Turso (hosted SQLite)
│
├── AI / Vector search
│   └── PostgreSQL + pgvector
│
├── Simple / Embedded / Local
│   └── SQLite
│
└── Global distribution
    └── CockroachDB, PlanetScale (MySQL with read-only regions)
```

## Comparison

| Database | Best For | Trade-offs |
|----------|----------|------------|
| **PostgreSQL** | Full features, complex queries | Needs hosting |
| **Neon** | Serverless PG, branching | PG complexity |
| **Turso** | SQLite over HTTP, local synced copies | SQLite limitations |
| **SQLite** | Simple, embedded, local | Single-writer |
| **PlanetScale** | Managed MySQL (Vitess) or PostgreSQL at scale | On MySQL, foreign keys are enabled per database |

## Questions to Ask

1. What's the deployment environment?
2. How complex are the queries?
3. Is edge/serverless important?
4. Vector search needed?
5. Global distribution required?
