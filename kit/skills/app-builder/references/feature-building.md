# Feature Building

> How to analyze and implement new features. The pipeline is `{{CMD:redevkit-enhance}}`
> (small and medium changes) or `{{CMD:redevkit-plan}}` (large changes).

## Feature Analysis

```text
Request: "add payment system"

Analysis:
├── Required Changes:
│   ├── Database: orders, payments tables
│   ├── Backend: /api/checkout, /api/webhooks/stripe
│   ├── Frontend: CheckoutForm, PaymentSuccess
│   └── Config: Stripe API keys
│
├── Dependencies:
│   ├── stripe package
│   └── Existing user authentication
│
└── Scope: DB + 2 API routes + 2 components + config
```

## Iterative Enhancement Process

The steps are owned by `{{CMD:redevkit-enhance}}`; in short:

```text
1. Analyze the existing project and architecture (code-archaeologist + memory)
2. Locate the feature in specs/. Existing feature: draft the spec delta and the tasks, written
   on approval. No feature: create the lightweight spec now, the tasks on approval
3. Big change (new story, data model, architecture, breaking contract, ~10+ tasks)? → redevkit-plan
4. Present the change plan to the user and get approval (constitution check first, G3)
5. Apply the changes with the specialist personas, failing tests first; UI work follows DESIGN.md
6. Light verification (build or type check, touched tests, lint) with evidence
7. Hand off to redevkit-test
```

## Error Handling

| Error Type | Solution Strategy |
|------------|-------------------|
| TypeScript Error | Fix type, add missing import |
| Missing Dependency | Run npm install |
| Port Conflict | Suggest alternative port |
| Database Error | Check migration, validate connection |

## Recovery Strategy

```text
1. Detect error
2. Try automatic fix
3. If failed, report to user
4. Suggest alternative
5. Rollback if necessary (irreversible: confirm first, G4)
```
