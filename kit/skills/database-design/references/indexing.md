# Indexing Principles

> When and how to create indexes effectively.

## When to Create Indexes

```text
Index these:
├── Columns in WHERE clauses
├── Columns in JOIN conditions
├── Columns in ORDER BY
└── Foreign key columns

Already indexed (do not add a second index):
└── Primary key and unique constraints

Don't over-index:
├── Write-heavy tables (slower inserts)
├── Low-cardinality columns
├── Columns rarely queried
```

## Index Type Selection

| Type | Use For |
|------|---------|
| **B-tree** | General purpose, equality & range |
| **Hash** | Equality only, faster |
| **GIN** | JSONB, arrays, full-text |
| **GiST** | Geometric, range types |
| **HNSW/IVFFlat** | Vector similarity (pgvector) |

## Composite Index Principles

```text
Order matters for composite indexes:
├── Equality columns first (among them, most selective first)
├── Range columns last
└── Match query pattern
```
