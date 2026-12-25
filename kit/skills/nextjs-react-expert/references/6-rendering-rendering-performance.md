# 6. Rendering Performance

> **Impact:** MEDIUM
> **Focus:** Optimizing the rendering process reduces the work the browser needs to do.

---

## Overview

This section contains **9 rules** focused on rendering performance.

---

## Rule 6.1: Animate SVG Wrapper Instead of SVG Element

**Impact:** LOW  
**Tags:** rendering, svg, css, animation, performance  

## Animate SVG Wrapper Instead of SVG Element

Many browsers don't have hardware acceleration for CSS3 animations on SVG elements. Wrap SVG in a `<div>` and animate the wrapper instead.

**Incorrect (animating SVG directly - no hardware acceleration):**

```tsx
function LoadingSpinner() {
  return (
    <svg 
      className="animate-spin motion-reduce:animate-[spin_3s_linear_infinite]"
      width="24" 
      height="24" 
      viewBox="0 0 24 24"
    >
      <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="47 16" />
    </svg>
  )
}
```

**Correct (animating wrapper div - hardware accelerated):**

```tsx
function LoadingSpinner() {
  return (
    <div className="flex size-6 animate-spin motion-reduce:animate-[spin_3s_linear_infinite]">
      <svg 
        width="24" 
        height="24" 
        viewBox="0 0 24 24"
      >
        <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="47 16" />
      </svg>
    </div>
  )
}
```

This applies to all CSS transforms and transitions (`transform`, `opacity`, `translate`, `scale`, `rotate`). The wrapper div allows browsers to use GPU acceleration for smoother animations.

Give the wrapper the size of the icon (`flex size-6` for 24 px). A plain block `<div>` takes the whole
line and turns around its own middle, so the icon travels in a circle as wide as the container.

A spinner is an activity indicator: under reduced motion it spins slower, never stops; decorative
loops (`animate-pulse`) take `motion-safe:` (`{{SKILL:tailwind-patterns}}`, Reduced motion).

---

## Rule 6.2: CSS content-visibility for Long Lists

**Impact:** HIGH  
**Tags:** rendering, css, content-visibility, long-lists  

## CSS content-visibility for Long Lists

Apply `content-visibility: auto` to list items that start off-screen to defer their rendering.

**CSS:**

```css
.message-item {
  content-visibility: auto;
  contain-intrinsic-size: auto none auto 80px;
}
```

**Example:**

```tsx
function MessageList({ messages }: { messages: Message[] }) {
  return (
    <div className="overflow-y-auto h-dvh">
      {messages.map(msg => (
        <div key={msg.id} className="message-item">
          <Avatar user={msg.author} />
          <div>{msg.content}</div>
        </div>
      ))}
    </div>
  )
}
```

For 1000 messages, the browser skips layout/paint for ~990 off-screen items, cutting initial render work substantially.

- Never on items in the initial viewport: they render anyway and only pay the containment
  check. Where the first screen is known (top of a feed), leave those items without the class.

Details: `{{SKILLDIR:performance-profiling}}/references/responsiveness-rendering.md` › Deferring
Rendering.

---

## Rule 6.3: Hoist Static JSX Elements

**Impact:** LOW  
**Tags:** rendering, jsx, static, optimization  

## Hoist Static JSX Elements

Extract static JSX outside components to avoid re-creation.

**Incorrect (recreates element every render):**

```tsx
function LoadingSkeleton() {
  return <div className="motion-safe:animate-pulse h-20 bg-gray-200" />
}

function Container() {
  return (
    <div>
      {loading && <LoadingSkeleton />}
    </div>
  )
}
```

**Correct (reuses same element):**

```tsx
const loadingSkeleton = (
  <div className="motion-safe:animate-pulse h-20 bg-gray-200" />
)

function Container() {
  return (
    <div>
      {loading && loadingSkeleton}
    </div>
  )
}
```

This is especially helpful for large and static SVG nodes, which can be expensive to recreate on every render.

**Note:** If your project has [React Compiler](https://react.dev/learn/react-compiler) enabled, the compiler automatically hoists static JSX elements and optimizes component re-renders, making manual hoisting unnecessary.

---

## Rule 6.4: Optimize SVG Precision

**Impact:** LOW  
**Tags:** rendering, svg, optimization, svgo  

## Optimize SVG Precision

Reduce SVG coordinate precision to decrease file size. The optimal precision depends on the viewBox size, but in general reducing precision should be considered.

**Incorrect (excessive precision):**

```svg
<path d="M 10.293847 20.847362 L 30.938472 40.192837" />
```

**Correct (1 decimal place):**

```svg
<path d="M 10.3 20.8 L 30.9 40.2" />
```

**Automate with SVGO:**

```bash
npx svgo@<version> --precision=1 --multipass icon.svg   # version resolved by the plan
```

---

## Rule 6.5: Prevent Hydration Mismatch Without Flickering

**Impact:** MEDIUM  
**Tags:** rendering, ssr, hydration, localStorage, flicker  

## Prevent Hydration Mismatch Without Flickering

When rendering content that depends on client-side storage (localStorage, cookies), avoid both SSR breakage and post-hydration flickering by injecting a synchronous script that updates the DOM before React hydrates.

**Incorrect (breaks SSR):**

```tsx
function DensityWrapper({ children }: { children: ReactNode }) {
  // localStorage is not available on server - throws error
  const density = localStorage.getItem('density') || 'comfortable'
  
  return (
    <div className={density}>
      {children}
    </div>
  )
}
```

Server-side rendering will fail because `localStorage` is undefined.

**Incorrect (visual flickering):**

```tsx
function DensityWrapper({ children }: { children: ReactNode }) {
  const [density, setDensity] = useState('comfortable')
  
  useEffect(() => {
    // Runs after hydration - causes visible flash
    const stored = localStorage.getItem('density')
    if (stored) {
      setDensity(stored)
    }
  }, [])
  
  return (
    <div className={density}>
      {children}
    </div>
  )
}
```

Component first renders with default value (`comfortable`), then updates after hydration, causing a visible flash of incorrect content.

**Correct (no flicker, expected mismatch silenced on one element):**

```tsx
const DENSITIES = ['comfortable', 'compact']

function DensityWrapper({ children }: { children: ReactNode }) {
  const id = useId() // unique per instance: never a fixed id in a reusable component
  return (
    <>
      {/* the script sets className before hydration: expected attribute mismatch */}
      <div id={id} suppressHydrationWarning>
        {children}
      </div>
      <script
        dangerouslySetInnerHTML={{
          __html: `
            (function() {
              try {
                var allowed = ${JSON.stringify(DENSITIES)};
                var stored = localStorage.getItem('density');
                var density = allowed.indexOf(stored) > -1 ? stored : allowed[0];
                var el = document.getElementById(${JSON.stringify(id)});
                if (el) el.className = density;
              } catch (e) {}
            })();
          `,
        }}
      />
    </>
  )
}
```

The inline script executes synchronously before showing the element, ensuring the DOM already has the correct value. No flickering; the class the script adds is an expected attribute mismatch, silenced by `suppressHydrationWarning` on that one element (Rule 6.6). Stored values are untrusted input: the script applies only a value from the allowlist, never the raw string.

The script runs only from the server HTML. React never executes a `<script>` it inserts on the
client, so a wrapper first mounted by a client-side navigation gets no class: render it in the
root layout (part of the first response, kept across navigations). `security_scan` reports this
`dangerouslySetInnerHTML` as high, as any string with a `${...}`; here it holds only constants and
`JSON.stringify` of them. Show the line to the user and, once they accept it, record that as
`{{SKILLDIR:vulnerability-scanner}}/references/dom-xss.md` › Known Scanner Findings says.

Use it for user preferences and client-only data, not the color theme: that follows
`{{SKILLDIR:frontend-design}}/references/color-theming.md` › Theme Toggle. Under a CSP the
inline script needs the request nonce
(`{{SKILLDIR:vulnerability-scanner}}/references/browser-hardening.md`).

---

## Rule 6.6: Suppress Expected Hydration Mismatches

**Impact:** LOW-MEDIUM  
**Tags:** rendering, hydration, ssr, nextjs  

## Suppress Expected Hydration Mismatches

In SSR frameworks (e.g., Next.js), some values are intentionally different on server vs client (random IDs, dates, locale/timezone formatting). For these *expected* mismatches, wrap the dynamic text in an element with `suppressHydrationWarning` to prevent noisy warnings. Do not use this to hide real bugs. Don’t overuse it.

**Incorrect (known mismatch warnings):**

```tsx
function Timestamp() {
  return <span>{new Date().toLocaleString()}</span>
}
```

**Correct (suppress expected mismatch only):**

```tsx
function Timestamp() {
  return (
    <span suppressHydrationWarning>
      {new Date().toLocaleString()}
    </span>
  )
}
```

---

## Rule 6.7: Use Activity Component for Show/Hide

**Impact:** MEDIUM  
**Tags:** rendering, activity, visibility, state-preservation  

## Use Activity Component for Show/Hide

Use React's `<Activity>` (React 19.2+) to preserve state/DOM for expensive components that frequently toggle visibility.

**Usage:**

```tsx
import { Activity } from 'react'

function Dropdown({ isOpen }: Props) {
  return (
    <Activity mode={isOpen ? 'visible' : 'hidden'}>
      <ExpensiveMenu />
    </Activity>
  )
}
```

Avoids expensive re-renders and state loss. While `hidden`, state and DOM stay (`display: none`),
but effects are cleaned up, and they run again when the content is `visible`: subscriptions, timers
and playback stop only if their effect has a cleanup.

Outside React, or for DOM that React does not own, the platform equivalent is
`content-visibility: hidden` plus `inert` on the inactive view:
`{{SKILLDIR:performance-profiling}}/references/responsiveness-rendering.md` › Cached SPA Views.

---

## Rule 6.8: Use Explicit Conditional Rendering

**Impact:** LOW  
**Tags:** rendering, conditional, jsx, falsy-values  

## Use Explicit Conditional Rendering

Use explicit ternary operators (`? :`) instead of `&&` for conditional rendering when the condition can be `0`, `NaN`, or other falsy values that render.

**Incorrect (renders "0" when count is 0):**

```tsx
function Badge({ count }: { count: number }) {
  return (
    <div>
      {count && <span className="badge">{count}</span>}
    </div>
  )
}

// When count = 0, renders: <div>0</div>
// When count = 5, renders: <div><span class="badge">5</span></div>
```

**Correct (renders nothing when count is 0):**

```tsx
function Badge({ count }: { count: number }) {
  return (
    <div>
      {count > 0 ? <span className="badge">{count}</span> : null}
    </div>
  )
}

// When count = 0, renders: <div></div>
// When count = 5, renders: <div><span class="badge">5</span></div>
```

---

## Rule 6.9: Use useTransition Over Manual Loading States

**Impact:** LOW  
**Tags:** rendering, transitions, useTransition, loading, state  

## Use useTransition Over Manual Loading States

Use `useTransition` instead of manual `useState` for loading states. This provides built-in `isPending` state and automatically manages transitions.

**Incorrect (manual loading state):**

```tsx
function SearchResults() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Result[]>([]) // typed: a bare [] is never[] under strict
  const [isLoading, setIsLoading] = useState(false)

  const handleSearch = async (value: string) => {
    setIsLoading(true)
    setQuery(value)
    const data = await fetchResults(value)
    setResults(data)
    setIsLoading(false)
  }

  return (
    <>
      <input aria-label="Search" value={query} onChange={(e) => handleSearch(e.target.value)} />
      {isLoading && <Spinner />}
      <ResultsList results={results} />
    </>
  )
}
```

**Correct (useTransition with built-in pending state):**

```tsx
import { useRef, useTransition, useState } from 'react'

function SearchResults() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Result[]>([])
  const [isPending, startTransition] = useTransition()
  const latest = useRef(0)

  const handleSearch = (value: string) => {
    setQuery(value) // Update input immediately
    
    startTransition(async () => {
      // Fetch and update results
      const id = ++latest.current
      const data = await fetchResults(value)
      // State updates after an await need their own startTransition; a stale response is dropped
      if (id === latest.current) startTransition(() => setResults(data))
    })
  }

  return (
    <>
      <input aria-label="Search" value={query} onChange={(e) => handleSearch(e.target.value)} />
      {isPending && <Spinner />}
      <ResultsList results={results} />
    </>
  )
}
```

**Benefits:**

- **Automatic pending state**: No need to manually manage `setIsLoading(true/false)`
- **Error resilience**: Pending state correctly resets even if the transition throws
- **Better responsiveness**: Keeps the UI responsive during updates
- **Interrupt handling**: Urgent updates (typing) interrupt a pending transition render; React does not cancel the async work, so responses can still arrive out of order (ignore stale ones)

Reference: [useTransition](https://react.dev/reference/react/useTransition)
