---
name: frontend-architecture
description: Organize frontend code - UI/logic/data/type layers, state, API services, schemas. Use when structuring UI code.
---

# Frontend Architecture

> How to organize frontend code so it scales. Separation of concerns over file-type folders.
> Applies to React/Next and Vue. For directory layout, follow
> `{{SKILLDIR:app-builder}}/references/scaffolding.md`. For visual design, see
> `{{SKILL:frontend-design}}`. For React/Next performance, see `{{SKILL:nextjs-react-expert}}`.

---

## 1. Separation of Concerns — the core rule

Split code into layers by responsibility. A unit of code does ONE of these, not several:

| Layer | Holds | Lives in |
|-------|-------|----------|
| **UI** | Rendering, markup, presentational state | `components/` |
| **Logic** | State, effects, data transforms, reusable UI logic | `hooks/` (React) · `composables/` (Vue) |
| **Data** | API calls, fetch/axios, cache keys | `lib/` / service files (`*.api.ts`) |
| **Type** | TypeScript types, domain models | `types.ts` / `*.types.ts` |
| **Validation** | Form/data schemas | `*.schema.ts` (zod/yup/valibot) |

> **Directory layout** (top-level folders) follows the existing project, or the project's scaffolding skill in a new one: the folders in the table are typical names, used where that layout has no other place for the layer — do not invent a competing structure here. This skill is about *which layer code belongs to*, not where the folders sit.

---

## 2. File Responsibility & Size

One clear responsibility per file. Size is a **signal, not a hard limit** — a clear 230-line file beats a 90-line file that fetches, validates, renders, and juggles modals + toasts.

| File type | Comfortable range |
|-----------|-------------------|
| UI component | 80–180 lines |
| Page / screen | 100–220 lines |
| Hook / composable | 40–150 lines |
| API service | 50–200 lines |
| Type / schema | flexible |

Split a file when it mixes UI + API + business logic + validation + state. Don't split a coherent file just to hit a number.

---

## 3. Components render UI; logic goes elsewhere

Components should primarily render. Push fetching/state/transforms into a hook or composable.

```tsx
// ❌ Component owns the data layer
function ProductList() {
  const [products, setProducts] = useState([])
  useEffect(() => { fetch('/api/products').then(r => r.json()).then(setProducts) }, [])
  return <div>{/* render */}</div>
}

// ✅ Component renders; logic lives in a hook
function ProductList() {
  const { products, isLoading } = useProducts()
  if (isLoading) return <Loading />
  return <div>{/* render */}</div>
}
```

- Custom hooks must start with `use`.
- A component calling an API directly is acceptable only for the smallest one-off cases.

---

## 4. Next.js — Server Components by default

In the App Router, `page.tsx` and `layout.tsx` are Server Components. Reach for `"use client"` only when you actually need the client.

| Server Component | Client Component |
|------------------|------------------|
| Fetch data, read DB/API | Form, modal, dropdown |
| Handle secret tokens | Event handlers, animation |
| Render static/semi-static layout | `useState`/`useEffect`, browser APIs (`window`, `localStorage`) |

Keep client components small. Don't `"use client"` a whole page for one interactive button — extract the button into its own client component and keep the page a Server Component.

---

## 5. Vue — Composition API + composables

For full production apps, prefer the Composition API with `<script setup>` Single File Components. (Options API is fine for simple cases / progressive enhancement.)

- `components/` → UI
- `composables/` → reusable pure logic (`useX`)
- service files → API calls

Use a composable for reusable pure logic; use a component when reusing both logic and layout.

---

## 6. State — start local, escalate only when needed

| Need | Use |
|------|-----|
| Component-internal state | `useState` / `ref` |
| Reusable state/logic in one feature | custom hook / composable |
| Shared UI state in a subtree | Context (React) / `provide`-`inject` (Vue) |
| Cross-app, complex, persisted | Zustand / Pinia / Redux |
| Server state / API cache | TanStack Query (react-query) / similar |

Don't reach for global state (or Redux) on day one of a small app. Server state belongs in a query library, not a global store.

---

## 7. API in service files

Never scatter raw `fetch`/`axios` across components.

```ts
// user.api.ts
export async function getUsers() {
  const res = await http.get('/users')
  return res.data
}

// useUsers.ts
export function useUsers() {
  return useQuery({ queryKey: ['users'], queryFn: getUsers })
}
```

Always handle loading, error, and empty states explicitly.

---

## 8. Forms validate against a schema

Don't inline long validation inside a component.

- React/Next: react-hook-form + zod (or yup)
- Vue: vee-validate + zod/yup

Keep schemas in `*.schema.ts` next to the form they validate.

The schema stays the source of the rules and the server validates again. Native attributes
(`required`, `type`, `minlength`, `pattern`, `autocomplete`) mirror it so the browser's own UI,
autofill and keyboards work: markup in [forms](references/forms.md), error timing and
announcement in [form-validation](references/form-validation.md).

---

## 9. Naming

Descriptive, not cryptic. Context from the folder is allowed, but lean explicit.

| Prefer | Avoid |
|--------|-------|
| `UserProfileCard.tsx` | `Card.tsx` |
| `useCreateBooking.ts` | `handle.ts` |
| `booking.api.ts` | `api.ts` (bare) |
| `booking.schema.ts` | `data.ts` |

---

## 10. Props

Type props explicitly. When a component takes many related fields, pass the object, not a scatter of primitives.

```tsx
// ✅
type ProductCardProps = { product: Product; onSelect?: (p: Product) => void }

// ❌ seven loose props
<ProductCard id={id} name={name} price={price} image={image} discount={discount} stock={stock} />
```

Exception: from a Server Component to a Client Component, every field of the object is serialized
into the page. Pass only the fields the client uses (for example
`Pick<Product, 'id' | 'name' | 'price'>`): Rule 3.4 of
`{{SKILLDIR:nextjs-react-expert}}/references/3-server-server-side-performance.md`.

---

## 11. Anti "god component"

Split a component when it shows these tells:

- longer than ~200 lines
- more than ~3 `useEffect`/`watch`
- many `useState`/`ref`
- renders UI **and** fetches API
- many `if/else` business branches
- multiple modals/tables/forms in one file

Decompose along the page seams:

```text
Page
 ├─ Header
 ├─ Filter
 ├─ Table / List
 ├─ Pagination
 └─ Modal / Form
```

---

## 12. Tailwind class hygiene

- If a `className` runs past ~5–8 logical groups, extract a component.
- Repeated patterns → a reusable component or variant helper.
- No complex conditional logic inline in `className` — use `cn()`.

```tsx
// ✅
const cardClassName = cn(
  'rounded-xl border p-4',
  isActive && 'bg-primary text-on-primary', // DESIGN.md tokens, a pair checked for 4.5:1
  isError && 'border-error',
)
```

---

## 13. TypeScript

- Enable `strict: true`.
- Avoid `any`.
- Type props, API responses, and domain models explicitly.
- Prefer union types over enums when a union suffices.
- Validate external data with schemas (zod) — types alone don't guard runtime input.

---

## 14. Minimum testing

Don't test everything up front; do cover:

- utilities → unit tests
- important hooks/composables → unit tests
- main forms → validation tests
- critical flows → e2e

Colocate (`useBooking.test.ts` next to `useBooking.ts`) or keep `tests/unit` + `tests/e2e` — pick one and stay consistent.

---

## 15. Accessibility floor

- Use `<button>` for actions, not `<div onClick>`.
- Every input has a label; every image has `alt`.
- Modals support keyboard escape + focus trap. A `<dialog>` opened with `showModal()` already
  does both: do not add a manual focus trap ([native-overlays](references/native-overlays.md)).
- Forms surface errors clearly.
- Prefer the native element or declarative API (`<dialog>`, `popover`, `<details name>`) before
  a JavaScript widget. The floor (the WCAG 2.2 AA criteria most often broken, focus, live
  regions, forced colors, text scale) is in [accessibility](references/accessibility.md).

---

## Platform APIs in frameworks

The references below are written in plain HTML, CSS and JavaScript. In React, Next or Vue:

- **Imperative calls** (`showModal()`, `showPopover()`, `startViewTransition()`) go through a
  ref, in an effect or an event handler, never during render. Never move nodes the framework
  renders (`moveBefore()` included): change the keyed data
  ([dom-interaction-patterns](references/dom-interaction-patterns.md)).
- **IDs and anchor names are per instance**: `useId()` in React or a generated id in Vue for
  `id`, `commandfor`, `popovertarget`, `aria-*` pairs and `anchor-name`. Never hard-code an id
  in a reusable component. `anchor-name` needs a dashed ident, so strip other characters:
  `` `--a${useId().replace(/[^\w-]/g, "")}` ``.
- **Global CSS**: rules for the whole document (`:root`, `html`, `::view-transition-*`,
  `@view-transition`, `@property`) go at the top level of a global stylesheet: CSS Modules
  reject selectors without a local class (Next.js reports "Selector is not pure"), and `@scope`
  limits rules to a subtree. `@starting-style` on a component's own classes works in a module
  too; placement: `{{SKILLDIR:frontend-design}}/references/platform-motion.md`.
- **SSR**: guard `window`, `document`, `HTMLElement` and feature detection (`CSS.supports()`)
  so they run only on the client.
- **Attributes the installed React types do not declare** (often `command`, `commandfor`,
  `interestfor`, `closedby`, `switch`): never `as any`. Check the installed types first: newer
  versions declare some of them, sometimes in camelCase, and the declared form wins (for
  example, `@types/react` 19.3 declares `closedby` on `<dialog>` and `popoverTarget`). For the
  rest, spread one typed helper, the only cast in the project, and delete a key once the types
  declare it:

  ```tsx
  // lib/platform-attrs.ts
  import type { HTMLAttributes } from "react";

  export type PlatformAttrs = {
    command?: string;
    commandfor?: string;
    interestfor?: string;
    closedby?: "any" | "closerequest" | "none";
    switch?: "";
  };

  export const platformAttrs = (attrs: PlatformAttrs) =>
    attrs as unknown as HTMLAttributes<HTMLElement>;

  // <button {...platformAttrs({ command: "show-modal", commandfor: dialogId })}>Delete</button>
  ```

  Vue templates pass unknown attributes through; Angular binds them with `[attr.commandfor]`.
- **Polyfills are dependencies**: install one with the project's package manager at a pinned
  version only when `plan.md` or `tasks.md` lists it, and load it with `import("<package>")` in
  client code after feature detection fails. Otherwise ship the degraded behavior the reference
  describes and return the polyfill as a recommendation. Never a CDN URL, never `@latest`.
- **Tests**: jsdom and similar DOM emulations lack `showModal()`, popover, anchor positioning
  and View Transitions. Test these components in a real browser (component or E2E tests), on
  the native path and, for features outside Baseline Widely available, on the fallback path.

---

## References

Read the reference that matches the task, after `DESIGN.md` and the browser support policy in
`.redevkit/memory/tech.md` › Technical constraints. They are knowledge, not gates: the user's
request, `DESIGN.md` and `tech.md` win.

| Reference | When to read |
| --- | --- |
| [native-overlays](references/native-overlays.md) | Dialogs, popovers, menus, dropdowns, tooltips, hovercards, drawers, toasts |
| [native-widgets](references/native-widgets.md) | Accordion, tabs, navbar, breadcrumbs, card, carousel, copy button, scrollspy |
| [dom-interaction-patterns](references/dom-interaction-patterns.md) | Moving an element without losing state, drag and drop, reorder and sort, sortable and responsive tables, swipe actions, arrow-key spatial navigation, text highlights |
| [forms](references/forms.md) | Form markup, autofill (sign-in, sign-up, address, payment), one-time codes, Enter to submit |
| [form-validation](references/form-validation.md) | When to show errors, required fields, error announcement |
| [form-controls](references/form-controls.md) | Checkbox, switch, slider, custom select, auto-sizing fields, autofill highlight, progress, spinner |
| [accessibility](references/accessibility.md) | Semantic HTML, WCAG 2.2 AA floor, focus, live regions, text scale |
| [web-components](references/web-components.md) | Custom elements, shadow DOM, styling, form-associated elements, pre-rendering |
| [application-ui](references/application-ui.md) | Application chrome: menu bar, toolbar, drill-down navigation, onboarding tours |

Client-side security lives elsewhere: untrusted HTML in
`{{SKILLDIR:vulnerability-scanner}}/references/dom-xss.md`; CSP, headers and origin checks in
`{{SKILLDIR:vulnerability-scanner}}/references/browser-hardening.md`; passkeys in
`{{SKILLDIR:api-patterns}}/references/passkeys.md`.

---

> **Remember:** one file = one responsibility · UI doesn't own logic · logic → hook/composable · API → service · validation → schema · types separate · Next is server-first · Vue is composable-first. Directory structure comes from the scaffolding skill, not from here.
