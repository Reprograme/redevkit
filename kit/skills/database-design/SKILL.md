---
name: database-design
description: Database decisions - DB and ORM, schema, indexes, queries, migrations. Use when designing or changing a data model.
---

# Database Design

> **Learn to THINK, not copy SQL patterns.**

## Selective Reading Rule

Read ONLY the references relevant to the request. Check the content map and open what you need.

| Reference | Description | When to read |
| --- | --- | --- |
| [database-selection](references/database-selection.md) | PostgreSQL vs Neon vs Turso vs SQLite | Choosing a database |
| [orm-selection](references/orm-selection.md) | Drizzle vs Prisma vs Kysely | Choosing an ORM |
| [schema-design](references/schema-design.md) | Normalization, PKs, relationships | Designing a schema |
| [indexing](references/indexing.md) | Index types, composite indexes | Performance tuning |
| [optimization](references/optimization.md) | N+1, EXPLAIN ANALYZE | Query optimization |
| [migrations](references/migrations.md) | Safe migrations, serverless DBs | Schema changes |

## Core Principle

- When the database preference is unclear and the choice changes the architecture, follow the
  shared question protocol; as a subagent, return the question to the caller
- Choose database/ORM based on CONTEXT (check `.redevkit/memory/tech.md` first)
- Don't default to PostgreSQL for everything

## Decision Checklist

Before designing a schema:

- [ ] Database preference found in memory or the plan, or resolved via the question protocol?
- [ ] Chosen the database for THIS context?
- [ ] Considered the deployment environment?
- [ ] Planned the index strategy?
- [ ] Defined relationship types?
- [ ] Recorded the model in `specs/NNN-short-name/data-model.md`?

## Anti-Patterns

- ❌ Default to PostgreSQL for simple apps (SQLite may suffice)
- ❌ Skip indexing
- ❌ Use `SELECT *` in production
- ❌ Store JSON when structured data is better
- ❌ Ignore N+1 queries
- ❌ Run a destructive migration (drop, truncate, lossy change) without explicit confirmation
  (gate G4)

## Audit

| Audit | Purpose |
| --- | --- |
| `schema_validator.py` | Prisma schema checks (advisory): naming, missing `@id`, `createdAt`, missing `@@index`; Drizzle files are only listed as "not validated" |

In the verify command's audit step (not during implementation, unless the task's VERIFY names it), when its orchestrator did not already run it, run `.redevkit/audits/schema_validator.py <project_path>` with the Python interpreter detected
per `.redevkit/audits/README.md`. If no Python is available, the audit is
`SKIPPED (no Python)`: say so and fall back to the project's own commands (for example
`npx --no-install prisma validate`, `npx --no-install drizzle-kit check`, the migration dry run, the
test suite). Run a Node tool only if the project has it: declared but missing, install the project's
dependencies first; not declared, report it as skipped. Never report a skipped audit as PASS.
