# 2. Bundle Size Optimization

> **Impact:** CRITICAL
> **Focus:** Reducing initial bundle size improves Largest Contentful Paint, Total Blocking Time (lab) and Interaction to Next Paint (field).

---

## Overview

This section contains **5 rules** focused on bundle size optimization.

---

## Rule 2.1: Avoid Barrel File Imports

**Impact:** CRITICAL  
**Tags:** bundle, imports, tree-shaking, barrel-files, performance  

## Avoid Barrel File Imports

Import directly from source files instead of barrel files to avoid loading thousands of unused modules. **Barrel files** are entry points that re-export multiple modules (e.g., `index.js` that does `export * from './module'`).

Popular icon and component libraries can have **up to 10,000 re-exports** in their entry file. For many React packages, **it takes 200-800ms just to import them**, affecting both development speed and production cold starts.

**Why tree-shaking doesn't help:** When a library is marked as external (not bundled), the bundler can't optimize it. If you bundle it to enable tree-shaking, builds become substantially slower analyzing the entire module graph.

**In Next.js, keep the named imports.** Next.js rewrites them to direct imports for the packages it
optimizes by default (`lucide-react`, `@mui/material`, `date-fns`, `lodash-es`, `react-icons/*` and
others: the list is in the `optimizePackageImports` API reference). Add only packages outside that
list:

```js
// next.config.js (the option is still experimental)
module.exports = {
  experimental: {
    optimizePackageImports: ['@phosphor-icons/react']
  }
}
```

**Outside Next.js, incorrect (imports entire library):**

```tsx
import { Check, X, Menu } from 'lucide-react'
// Loads 1,583 modules, takes ~2.8s extra in dev
// Runtime cost: 200-800ms on every cold start

import { Button, TextField } from '@mui/material'
// Loads 2,225 modules, takes ~4.2s extra in dev
```

**Outside Next.js, correct (public, typed subpaths):**

```tsx
import Check from 'lucide-react/icons/check'
import X from 'lucide-react/icons/x'
import Menu from 'lucide-react/icons/menu'
// Loads only 3 modules (~2KB vs ~1MB)

import Button from '@mui/material/Button'
import TextField from '@mui/material/TextField'
// Loads only what you use
```

Use only subpaths the installed version declares in the `exports` of its `package.json`: a deep path
into `dist/` breaks between versions or has no types.

The numbers above are for unoptimized imports; Vercel's writeup below has benchmarks on real apps.

Libraries commonly affected: `lucide-react`, `@mui/material`, `@mui/icons-material`, `@tabler/icons-react`, `react-icons`, `@headlessui/react`, `@radix-ui/react-*`, `lodash`, `ramda`, `date-fns`, `rxjs`, `react-use`.

Reference: [How we optimized package imports in Next.js](https://vercel.com/blog/how-we-optimized-package-imports-in-next-js)

---

## Rule 2.2: Conditional Module Loading

**Impact:** HIGH  
**Tags:** bundle, conditional-loading, lazy-loading  

## Conditional Module Loading

Load large data or modules only when a feature is activated.

**Example (lazy-load animation frames):**

```tsx
function AnimationPlayer({ enabled, setEnabled }: { enabled: boolean; setEnabled: React.Dispatch<React.SetStateAction<boolean>> }) {
  const [frames, setFrames] = useState<Frame[] | null>(null)

  useEffect(() => {
    if (enabled && !frames && typeof window !== 'undefined') {
      import('./animation-frames.js')
        .then(mod => setFrames(mod.frames))
        .catch(() => setEnabled(false))
    }
  }, [enabled, frames, setEnabled])

  if (!frames) return <Skeleton />
  return <Canvas frames={frames} />
}
```

Effects never run on the server, so the `typeof window !== 'undefined'` check is for the build: Next.js resolves it to `false` in the server build, and the bundler leaves the module out of the server bundle. In the client build the module is its own chunk, loaded only when the code runs.

---

## Rule 2.3: Defer Non-Critical Third-Party Libraries

**Impact:** MEDIUM  
**Tags:** bundle, third-party, analytics, defer  

## Defer Non-Critical Third-Party Libraries

Analytics, logging, and error tracking don't block user interaction. Load them after hydration.

**Incorrect (blocks initial bundle):**

```tsx
import { Analytics } from '@vercel/analytics/react'

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <Analytics />
      </body>
    </html>
  )
}
```

**Correct (loads after hydration):**

`ssr: false` is only allowed in a Client Component (in the App Router a Server Component such as
the root layout rejects it), so wrap the dynamic import in one:

```tsx
// app/deferred-analytics.tsx
'use client'

import dynamic from 'next/dynamic'

const Analytics = dynamic(
  () => import('@vercel/analytics/react').then(m => m.Analytics),
  { ssr: false }
)

export function DeferredAnalytics() {
  return <Analytics />
}
```

```tsx
// app/layout.tsx (Server Component)
import { DeferredAnalytics } from './deferred-analytics'

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <DeferredAnalytics />
      </body>
    </html>
  )
}
```

Network priority is a separate lever from deferring the bundle: third-party scripts that stay
on the page (analytics, ads, widgets) load with `async` or `defer` and low fetch priority.
Platform rules: `{{SKILLDIR:performance-profiling}}/references/loading.md` › Fetch Priority.

---

## Rule 2.4: Dynamic Imports for Heavy Components

**Impact:** CRITICAL  
**Tags:** bundle, dynamic-import, code-splitting, next-dynamic  

## Dynamic Imports for Heavy Components

Use `next/dynamic` to lazy-load large components not needed on initial render.

**Incorrect (Monaco bundles with main chunk ~300KB):**

```tsx
import { MonacoEditor } from './monaco-editor'

function CodePanel({ code }: { code: string }) {
  return <MonacoEditor value={code} />
}
```

**Correct (Monaco loads on demand):**

```tsx
'use client' // `ssr: false` is only allowed in a Client Component

import dynamic from 'next/dynamic'

const MonacoEditor = dynamic(
  () => import('./monaco-editor').then(m => m.MonacoEditor),
  { ssr: false }
)

function CodePanel({ code }: { code: string }) {
  return <MonacoEditor value={code} />
}
```

---

## Rule 2.5: Preload Based on User Intent

**Impact:** MEDIUM  
**Tags:** bundle, preload, user-intent, hover  

## Preload Based on User Intent

Preload heavy bundles before they're needed to reduce perceived latency.

**Example (preload on hover/focus):**

```tsx
function EditorButton({ onClick }: { onClick: () => void }) {
  const preload = () => {
    if (typeof window !== 'undefined') {
      void import('./monaco-editor')
    }
  }

  return (
    <button
      onMouseEnter={preload}
      onFocus={preload}
      onClick={onClick}
    >
      Open Editor
    </button>
  )
}
```

**Example (preload when feature flag is enabled):**

```tsx
function FlagsProvider({ children, flags }: Props) {
  useEffect(() => {
    if (flags.editorEnabled && typeof window !== 'undefined') {
      void import('./monaco-editor').then(mod => mod.init())
    }
  }, [flags.editorEnabled])

  return <FlagsContext.Provider value={flags}>
    {children}
  </FlagsContext.Provider>
}
```

Handlers and effects never run on the server; the `typeof window !== 'undefined'` check keeps the module out of the server bundle (Rule 2.2).

Intent preloading is for chunks inside a React app; in the App Router, `<Link>` already
prefetches routes. Document-to-document navigation in a multi-page site uses Speculation Rules
instead (never in an SPA): `{{SKILLDIR:performance-profiling}}/references/loading.md` › Next
Navigation.
