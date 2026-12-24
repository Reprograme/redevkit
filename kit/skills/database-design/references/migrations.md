# Migration Principles

> Safe migration strategy for zero-downtime changes.

## Safe Migration Strategy

```text
For zero-downtime changes:
│
├── Adding column
│   └── Add as nullable → deploy code that fills it → backfill the nulls → add NOT NULL
│
├── Removing column
│   └── Stop using → deploy → remove column (destructive: gate G4)
│
├── Adding index
│   └── CREATE INDEX CONCURRENTLY (non-blocking; PostgreSQL, outside a transaction block)
│
└── Renaming column (expand and contract)
    ├── Expand: add new as nullable → deploy code that writes both, still reading old
    ├── Backfill: copy old to new in every row where they differ, not only where new is null
    └── Contract: deploy code that reads new → deploy code that stops writing old
        → drop old (destructive: gate G4)
```

- Large PostgreSQL table: a direct `SET NOT NULL` scans the whole table under a lock that blocks reads
  and writes. Run these, each in its own transaction, because one transaction keeps the first lock
  during the scan: `ADD CONSTRAINT c CHECK (col IS NOT NULL) NOT VALID` → `VALIDATE CONSTRAINT c`
  (scans, but reads and writes go on) → `SET NOT NULL` (skips the scan) → `DROP CONSTRAINT c`. From
  PostgreSQL 18: `ADD CONSTRAINT c NOT NULL col NOT VALID` → `VALIDATE CONSTRAINT c`, nothing to drop.
- Start a backfill only when no instance of the previous code is running: until then it keeps
  writing rows that miss the new column, or change only the old one.
- Before deploying code that stops writing a `NOT NULL` column without a default, make that
  column nullable: its inserts would fail.

## Migration Philosophy

- Never make breaking changes in one step
- Test migrations on data copy first
- Have rollback plan
- Run in transaction when possible

## Serverless Databases

### Neon (Serverless PostgreSQL)

| Feature | Benefit |
|---------|---------|
| Scale to zero | Cost savings |
| Instant branching | Dev/preview |
| Full PostgreSQL | Compatibility |
| Autoscaling | Traffic handling |

### Turso (Hosted SQLite)

| Feature | Benefit |
|---------|---------|
| Local copy synced with the cloud (Turso Sync, embedded replicas) | Reads at local-file speed |
| Access over HTTP | Works from serverless and edge runtimes |
| SQLite compatible | Simple |
| Generous free tier | Cost |

Hosted edge replicas are closed to new users: do not plan on them for global latency.
