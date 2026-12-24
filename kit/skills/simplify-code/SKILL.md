---
name: simplify-code
description: Simplify over-engineered code (dead code, needless abstractions, deep nesting) keeping behavior; use on request.
---

# Simplify Code — Reduce Unnecessary Complexity

> The best code is the code you don't have to write. The second best is the code anyone can read.

## Core Principle

```text
Complexity is a cost. Every abstraction, every indirection, every clever pattern
adds cognitive load. Simplify ruthlessly unless complexity serves a clear purpose.
```

---

## Simplification Checklist

### 1. Unnecessary Abstractions

| Smell | Simplification |
|---|---|
| Wrapper class that just delegates | Remove wrapper, use the inner class directly |
| Factory that creates only one type | Replace with direct constructor |
| Strategy pattern with one strategy | Replace with simple function |
| Interface with one implementation | Remove interface, use the class |
| Abstract class with one child | Merge into the child class |
| Config object for 2 values | Use function parameters |

### 2. Dead Code

| Smell | Action |
|---|---|
| Unused imports | Remove |
| Unreachable branches | Remove (check tests first) |
| Commented-out code | Remove (it's in git history) |
| Unused variables/functions | Remove |
| TODO comments older than 6 months | Remove or create issue |
| Feature flags for launched features | Remove flag, keep the code |

### 3. Deep Nesting

```javascript
// ❌ Before: 4 levels deep
function process(data) {
  if (data) {
    if (data.items) {
      for (const item of data.items) {
        if (item.active) {
          doSomething(item)
        }
      }
    }
  }
}

// ✅ After: early return + guard clause (same calls, same order, any iterable)
function process(data) {
  if (!data?.items) return

  for (const item of data.items) {
    if (!item.active) continue
    doSomething(item)
  }
}
```

`data.items.filter(...).forEach(...)` is shorter but not the same code: a `Set` or `NodeList` has no
`filter`, every `active` is read before the first call, and `.forEach(doSomething)` also passes the
index and the array.

### 4. Over-Parameterized Functions

```typescript
// ❌ Before: 8 parameters
function createUser(name, email, age, role, dept, active, verified, avatar) { }

// ✅ After: Object parameter
function createUser(opts: CreateUserOpts) { }
```

### 5. Premature Optimization

| Smell | Simplification |
|---|---|
| Custom cache for <100 items | Remove cache, measure first |
| Memoization on cheap functions | Remove memo |
| Lazy loading for small modules | Use direct import |
| Complex state machine for 3 states | Use simple if/else or switch |

---

## Simplification Protocol

### Step 1: Identify Complexity

```text
- Count nesting levels, function parameters and lines per function
- Count abstractions per feature (target: ≤2)
- Check for dead code (target: 0)
```

The limits for nesting, parameters and lines are in `{{SKILL:clean-code}}` (Function Rules, Code
Structure). They are targets: a function slightly over one is not worth a change on its own.

### Step 2: Verify Understanding

Before simplifying, ensure you understand:

- What the code does (not what it looks like it does)
- Why it was written this way (maybe there's a reason)
- What tests cover it (simplification must not break tests)

If nothing covers the code, add characterization tests that pin the current behavior before
changing it (see `{{SKILL:testing-patterns}}`).

### Step 3: Simplify Incrementally

```text
1. Remove dead code first (safest)
2. Flatten nesting with early returns
3. Inline trivial abstractions
4. Merge related functions
5. Simplify data structures
```

### Step 4: Verify Behavior Preserved

Run the project's own test and build commands (recorded in `.redevkit/memory/tech.md` when
it exists), for example:

```bash
npm run test    # All existing tests still pass
npm run build   # Still compiles
```

Report the commands and their observed results; never claim behavior is preserved without
them.

---

## When NOT to Simplify

| Situation | Why Keep Complexity |
|---|---|
| Performance-critical hot path | Optimization may look complex but is necessary |
| Required by framework/library | External constraints |
| Explicitly requested pattern | User chose this architecture |
| Will need extension soon | Abstraction prepares for known growth |

> **Ask first:** "This pattern seems over-engineered. Should I simplify it, or is there a reason for the abstraction?"
> Follow the shared question protocol; as a subagent, return the question to the caller.
