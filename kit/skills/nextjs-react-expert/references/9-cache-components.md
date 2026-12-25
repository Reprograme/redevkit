# Cache Components: `use cache` & `cacheLife`

> [!IMPORTANT]
> This is a Next.js 16+ specific skill. Do NOT apply these patterns to Next.js 15 or earlier without explicitly checking compatibility.

## Core Philosophy

Next.js 16 marks the transition from "Segment-level caching" to "Component-level caching". We no longer rely on `export const revalidate = 3600`. Instead, we use granular directives and profiles.

## Enable the Flag First

`use cache`, `cacheLife`, `cacheTag` and PPR (sections 1 to 4) all need `cacheComponents`:

```ts
// next.config.ts
import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true, // 16.3+: left unset, it logs a warning; omit it before 16.3
}

export default nextConfig
```

New `create-next-app` projects have the flag from 16.4. In an existing app, turning it on is a
migration to plan: route segments that export `dynamic`, `revalidate` or `fetchCache` fail with an
error, and `runtime` exports must go
([migration guide](https://nextjs.org/docs/app/guides/migrating-to-cache-components)). Without the
flag, use the previous model (`revalidate`, `fetch` cache options, `unstable_cache`).

## 1. The `use cache` Directive

The `use cache` directive can be applied to **Server Components** or **Functions**.

### Rule: Granular Application

Wrap only the data-fetching logic or the specific component that needs caching.

```tsx
// Good: Granular function caching
async function getProduct(id: string) {
  'use cache'
  return await db.product.findUnique({ where: { id } })
}

// Good: Component-level caching
export default async function ProductCard({ id }: { id: string }) {
  'use cache'
  const product = await getProduct(id)
  if (!product) return null // findUnique returns null when there is no row
  return <div>{product.name}</div>
}
```

## 2. Using `cacheLife`

`cacheLife` defines the "Freshness" and "Staleness" of a cached item using pre-defined or custom profiles.

### Usage Pattern

```tsx
import { cacheLife } from 'next/cache'

async function getStockInfo() {
  'use cache'
  cacheLife('minutes') // Using a pre-defined profile
  return await fetchStocks()
}
```

### Profile Reference

- `default`: Applies when no `cacheLife` is called (stale 5 minutes, revalidate 15 minutes, never expires).
- `seconds`: High-frequency updates.
- `minutes`: Standard dynamic content.
- `hours`: Stable content (e.g., blog posts).
- `days`: Semi-static content.
- `weeks`: Static-like content.
- `max`: Rarely changing content (revalidate 30 days, expire 1 year).

Exact values: the `cacheLife` API reference; a project can redefine profiles in `next.config.ts`.

## 3. On-Demand Invalidation with `cacheTag`

`cacheTag` allows you to label cached data for selective purging.

### Implementation

```tsx
import { cacheTag } from 'next/cache'

async function getProfile(user: string) {
  'use cache'
  cacheTag(`profile-${user}`)
  return await db.user.findUnique(...)
}
```

### Revalidation

In a Server Action:

```tsx
'use server' // required: updateTag works only inside a Server Action

import { updateTag } from 'next/cache' // choice B: import revalidateTag instead
import { verifySession } from '@/lib/dal' // defined in 3-server, Rule 3.1

export async function updateProfile(user: string, data: unknown) {
  // A Server Action is a public endpoint: authorize and validate before writing
  const session = await verifySession()
  if (session?.user?.id !== user) throw new Error('Forbidden')
  const input = ProfileSchema.parse(data) // for example a Zod schema
  await db.user.update({ where: { id: user }, data: input })

  // Pick one of the two choices.
  // Choice A: Immediate "Read-Your-Writes" update: the user sees the change at once
  updateTag(`profile-${user}`)

  // Choice B: Background revalidation (Stale-While-Revalidate); Next.js 16 needs the profile
  // revalidateTag(`profile-${user}`, 'max')
}
```

## 4. Partial Pre-Rendering (PPR)

In Next.js 16, PPR is the default behavior once `cacheComponents` is on.

### Pattern: Suspense Boundaries

Wrap components that read request-time data (not cached with `use cache`, or with a
short-lived `cacheLife`) in `<Suspense>`; the static shell around them is prerendered.

```tsx
import { Suspense } from 'react'
import { Skeleton } from '@/components/ui/skeleton'

export default function Page() {
  return (
    <main>
      <h1>Static Header</h1>
      <Suspense fallback={<Skeleton />}>
        <DynamicCacheComponent />
      </Suspense>
    </main>
  )
}
```
