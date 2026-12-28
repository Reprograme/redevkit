# Frontend Design: Motion, Performance and Dark Mode

> Part of the `frontend-design` skill. "Section N" refers to the section map in the skill's
> `SKILL.md`, which says which reference holds each section.

## 5. CONTEXT-AWARE PROACTIVITY

These are tools, not defaults. Use them when the design read calls for them. **None of these fire automatically.**

**Library or platform.** The Motion and GSAP patterns in this section apply when `DESIGN.md` or `plan.md` lists the library. With nothing listed, use the dependency-free native path: [platform-motion](platform-motion.md) (entry and exit, dialogs and popovers, springs, stagger, collapse), [scroll-effects](scroll-effects.md) and [view-transitions](view-transitions.md). Between documents (MPA, Astro) only View Transitions animate a navigation.

- **Liquid Glass / Glassmorphism:** Appropriate for premium consumer, Apple-adjacent, luxury brand, or media-overlay vibes. Inappropriate for dashboards, public-sector, or "boring B2B." When used, go beyond `backdrop-blur`: add a 1px inner border (`border-white/10`) and a subtle inner shadow (`shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]`) for physical edge refraction. Provide a solid-fill fallback under `prefers-reduced-transparency`.
- **Magnetic Micro-physics:** Use when `MOTION_INTENSITY > 5` AND the brief reads premium / playful / agency. With Motion in the plan, use its `useMotionValue` / `useTransform`; without it, custom properties written from the handler. Both stay outside the React render cycle: never `useState`. See Section 3.B.
- **Perpetual Micro-Interactions** (Pulse, Typewriter, Float, Shimmer, Carousel): Use when `MOTION_INTENSITY > 5` AND the section actively benefits from motion (status indicators, live feeds, AI-feel). **Not every card needs an infinite loop.** If a section is informational, leave it still. Apply Spring Physics (`type: "spring", stiffness: 100, damping: 20`, or the CSS `linear()` function with stops in [platform-motion](platform-motion.md)) - never the `linear` keyword for movement that starts and stops (constant spins and scroll-driven timelines keep it). A loop that runs more than 5 seconds next to other content gets a visible pause control (Section 6.B).
- **"Motion claimed, motion shown."** If `MOTION_INTENSITY > 4`, the page must actually move: entry transitions on hero, scroll-reveal on key sections, hover physics on CTAs, at minimum. A static page that claims `MOTION_INTENSITY: 7` is broken. Conversely, if you cannot ship working motion in the available scope, drop the dial to 3 and ship a clean static page. Never half-build motion that breaks (cut-off ScrollTriggers, jumpy enters, missing cleanups).
- **MOTION MUST BE MOTIVATED (mandatory).** Before adding any animation, ask: "what does this animation communicate?" Valid answers: hierarchy (drawing attention to the right thing), storytelling (revealing content in sequence that matches a narrative), feedback (acknowledging a user action), state transition (showing something changed). Invalid answer: "it looked cool". GSAP everywhere because GSAP is available is amateur. Each ScrollTrigger, each marquee, each pinned section needs a reason. If you cannot articulate the reason in one sentence, drop the animation.
- **MARQUEE MAX-ONE-PER-PAGE (mandatory).** Horizontal scrolling text marquees ("logos endlessly scrolling", "manifesto scrolling sideways", "kinetic word strip") are appropriate at most ONCE per page. Two or more marquees on the same page reads as lazy filler. Pick the one section where the marquee actually serves the content; the others get a different layout. A marquee moves on its own: pause control and reduced motion as Section 6.B requires.
- **GSAP Sticky-Stack Pattern (when scroll-stack is used).** A "card stack on scroll" must be a REAL sticky-stack, not a sequential reveal list. See Section 5.A below for the canonical code skeleton. Common failure: trigger fires halfway through scroll instead of pinning at viewport top. Fix: `start: "top top"` not `start: "top center"` or `"top 80%"`.
- **GSAP Horizontal-Pan Pattern (when horizontal scroll-hijack is used).** See Section 5.B below for the canonical skeleton. Common failure: animation starts before the section is pinned, so the user sees half a slide. Same fix: `start: "top top"`, pin the wrapper, scrub the inner track.

### 5.A Sticky-Stack - Canonical Skeleton

```tsx
"use client";
import { useRef, useEffect } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function StickyStack({ cards }: { cards: React.ReactNode[] }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const mm = gsap.matchMedia(ref);                     // scopes ".stack-card" to this component
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const cardEls = gsap.utils.toArray<HTMLElement>(".stack-card");
      cardEls.forEach((card, i) => {
        if (i === cardEls.length - 1) return;
        ScrollTrigger.create({
          trigger: card,
          start: "top top",                              // pin at viewport top
          endTrigger: cardEls[cardEls.length - 1],
          end: "top top",
          pin: true,
          pinSpacing: false,
        });
        gsap.to(card.firstElementChild, {                // never animate the pinned element itself
          scale: 0.92,
          opacity: 0.55,
          ease: "none",
          scrollTrigger: {
            trigger: cardEls[i + 1],
            start: "top bottom",
            end: "top top",
            scrub: true,
          },
        });
      });
    });
    return () => mm.revert();
  }, []);

  return (
    <div ref={ref} className="relative">
      {cards.map((card, i) => (
        <div key={i} className="stack-card relative min-h-svh flex items-center justify-center">
          <div>{card}</div>
        </div>
      ))}
    </div>
  );
}
```

Critical points: `start: "top top"`, `pin: true`, every card except the last is pinned, the scale/opacity transform is driven by the NEXT card's scroll trigger (so previous card shrinks as next one arrives). GSAP pins (no CSS `sticky` on the same element) and the tween moves the card's inner wrapper, because animating the pinned element throws off ScrollTrigger's measurements. Every card is `relative`: the pinned ones are positioned, and a static last card would be painted under them. Each `card` brings an opaque background, or the ones below show through. The height is `svh`, not `dvh`: a height that changes while the browser bars move shifts a pinned layout. Reduced motion: `gsap.matchMedia()` creates nothing, so the cards stay a plain static list, and `revert()` cleans up when the preference changes or the component unmounts. No Motion import in a GSAP tree (Section 10, Animation Library Choice).

### 5.B Horizontal-Pan - Canonical Skeleton

```tsx
"use client";
import { useRef, useEffect } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function HorizontalPan({ children, label }: { children: React.ReactNode; label: string }) {
  const wrap = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const section = wrap.current;
    const row = track.current;
    if (!section || !row) return;
    // Measured again on every refresh (resize): never a value captured once.
    const distance = () => Math.max(0, row.scrollWidth - section.clientWidth);
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const tween = gsap.to(row, {
        x: () => -distance(),
        ease: "none",
        scrollTrigger: {
          trigger: section,
          start: "top top",                              // pin starts when section top hits viewport top
          end: () => `+=${distance()}`,                  // scroll distance = track width minus visible width
          pin: true,
          scrub: 1,
          invalidateOnRefresh: true,                     // re-runs the x function on refresh
        },
      });
      // The clipped section never scrolls by itself: focus on a hidden slide moves the page instead.
      const onFocus = (event: FocusEvent) => {
        const box = (event.target as HTMLElement).getBoundingClientRect();
        if (box.left >= 0 && box.right <= section.clientWidth) return;
        const left = box.left - row.getBoundingClientRect().left;
        const offset = Math.min(distance(), Math.max(0, left - section.clientWidth / 4));
        window.scrollTo({ top: (tween.scrollTrigger?.start ?? 0) + offset });
      };
      section.addEventListener("focusin", onFocus);
      return () => section.removeEventListener("focusin", onFocus);
    });
    mm.add("(prefers-reduced-motion: reduce)", () => {   // scrolls natively: the keyboard needs a stop
      section.tabIndex = 0;
      return () => section.removeAttribute("tabindex");
    });
    return () => mm.revert();
  }, []);

  return (
    <section ref={wrap} aria-label={label} className="relative overflow-x-auto motion-safe:overflow-clip">
      <div ref={track} className="flex h-svh items-center *:shrink-0">
        {children}
      </div>
    </section>
  );
}
```

Critical points: `start: "top top"`, `pin: true`, `end: "+=${distance}"` (scroll length = horizontal travel needed), `scrub: 1`. The wrapper is pinned, the inner track slides horizontally as the user scrolls vertically. `x` and `end` are functions, so `invalidateOnRefresh` measures the track again after a resize; `Math.max(0, ...)` keeps a track narrower than the section still. `*:shrink-0` is required: flex items shrink by default, so slides sized in `vw` would squeeze into the section and leave a distance of 0. `h-svh`, not `dvh`, for the reason in 5.A. Under reduced motion no tween is created and the section scrolls sideways natively (`overflow-x-auto`), so no item is cut off; it takes `tabindex="0"` only then (Safari does not focus a scroller on its own), and `label` names the region ([responsive-layout](responsive-layout.md) › Reflow and Overflow).

### 5.C Scroll-Reveal Stagger - Canonical Skeleton (lighter alternative)

For simple "items appear as they enter viewport" (no pinning), prefer Motion's `whileInView` over GSAP - lighter, no ScrollTrigger needed:

```tsx
"use client";
import { motion } from "motion/react";

const hidden = { opacity: 0, y: 24 };
const shown = { opacity: 1, y: 0 };
const viewportOnce = { once: true, amount: 0.3 };
const revealAt = (i: number) => ({
  duration: 0.6,
  delay: i * 0.06,
  ease: [0.16, 1, 0.3, 1] as const, // Motion types a bezier as a 4-number tuple, not number[]
});

export function RevealStagger({ items }: { items: string[] }) {
  return (
    <ul className="grid gap-6">
      {items.map((item, i) => (
        <motion.li
          key={item}
          className="motion-reduce:opacity-100! motion-reduce:transform-none!"
          initial={hidden}
          whileInView={shown}
          viewport={viewportOnce}
          transition={revealAt(i)}
        >
          {item}
        </motion.li>
      ))}
    </ul>
  );
}
```

Use this for: feature lists, testimonial grids, logo walls, anything that just needs "enter on scroll." Save GSAP for actual pin/scrub work.

### 5.D Forbidden Animation Patterns

- **`window.addEventListener("scroll", ...)`** is banned (one exception, next item). It runs on every scroll frame, jank-prone, no batching. Use Motion's `useScroll()`, GSAP's `ScrollTrigger`, IntersectionObserver, or CSS `scroll-driven animations` (`animation-timeline: view()`).
- **No-dependency scroll effects.** When `DESIGN.md` and `plan.md` list no motion library, build
  scroll-linked effects with CSS scroll-driven animations and scroll-state queries; the only
  `scroll` listener allowed is a passive, debounced one as the `scrollend` fallback for non-visual
  work after scrolling: [scroll-effects](scroll-effects.md) › Ground Rules.
- **Custom scroll progress calculations using `window.scrollY`** in React state. Same reason. Re-renders on every frame.
- **`requestAnimationFrame` loops that touch React state.** Use motion values (`useMotionValue` + `useTransform`) instead.
- **Layout Transitions:** Use Motion's `layout` and `layoutId` props for visible state changes (re-ordering lists, expanding modals, shared elements between routes). Do not wrap static content in `layout` props "for safety" - it costs measurement work. Without Motion, or between documents (MPA, Astro), use View Transitions: [view-transitions](view-transitions.md).
- **Staggered Orchestration:** Use `staggerChildren` (Motion) or CSS cascade (`animation-delay: calc(var(--index) * 100ms)`) for reveal moments where sequence matters. For `staggerChildren`, parent (`variants`) and children MUST share the same Client Component tree. `sibling-index()` (1-based) can replace the 0-based `--index` inside `@supports`: [platform-motion](platform-motion.md).

## 6. PERFORMANCE & ACCESSIBILITY GUARDRAILS

### 6.A Hardware Acceleration

- Animate `transform` (or the individual `translate`, `rotate`, `scale` properties) and `opacity`. Do not animate `top`, `left`, `width`, `height`. Recorded exceptions, only inside `prefers-reduced-motion: no-preference` and short (the truncation reveal excepted: it scrolls at reading speed): a collapse or expansion that must move surrounding content (accordion, removed row) may animate its block size, an out-of-flow anchored indicator may transition `inset` ([platform-motion](platform-motion.md)), the truncated-label reveal may transition its span's `margin-inline-start` (the text scrolls inside its clipped box and nothing around it shifts: [scroll-and-overflow](scroll-and-overflow.md)), a large, fast move at `MOTION_INTENSITY` 8-10 may blur briefly ([platform-motion](platform-motion.md)), and a short display heading may change a variable-font weight or width axis on hover, in a box sized for its widest state (never tied to scroll).
- Give the base state the identity (`translate: 0`, `scale: 1`) of any transform a state or animation changes: a transform creates a stacking context, and creating it only on hover shifts layering.
- Use `will-change: transform` sparingly - only on elements that will actually animate.

### 6.B Reduced Motion (mandatory)

- **Every motion, at every `MOTION_INTENSITY` value, honors `prefers-reduced-motion`.** This is non-negotiable.
- In Motion: degrade to static in CSS (`motion-reduce:` utilities with `!`, as in 5.C) wherever the server renders the start state: `useReducedMotion()` in `initial` differs between server and client, and the client keeps the server's style. Use the hook for logic that runs only in the browser.
- In CSS: opt in by gating animations behind `@media (prefers-reduced-motion: no-preference)`. Never a global `animation-duration: 0.01ms` override under `reduce`: it turns some animations into abrupt jumps. Handle reduced motion where each animation is defined, and keep non-motion transitions (color, background) enabled.
- Activity indicators (spinners, indeterminate progress) are essential motion: under reduced motion they slow down instead of stopping.
- Content that moves, blinks or scrolls on its own for more than 5 seconds beside other content (loops, marquees, auto-advancing carousels) needs a visible, keyboard-operable pause or stop control (WCAG 2.2.2). Reduced motion does not replace it.
- Nothing flashes more than 3 times per second, at any motion preference (WCAG 2.3.1).
- Decorative infinite loops, parallax, scroll-hijack, and magnetic physics MUST collapse to static / instant under reduced motion (activity indicators excepted, above). With motion off, every element still ends in its final state (never stuck at `opacity: 0`).

### 6.C Dark Mode (mandatory for any consumer-facing page)

- Design for **both modes from the start**. Ship light-only or dark-only only when the user, the brief or `DESIGN.md` explicitly chooses it (choosing a single-mode style variant counts), and record the mode in `DESIGN.md`.
- Use Tailwind `dark:` variant OR CSS variables for tokens. Pick one strategy per project. Either way, declare `color-scheme` (Section 8.A).
- **Do not prescribe specific dark-mode colors here.** The brief decides. Maintain visual hierarchy, brand identity, and the contrast floor of Section 8.B across both modes.
- Respect `prefers-color-scheme: dark`. Default to system preference, except for a recorded single mode.

### 6.D Core Web Vitals Targets

Targets: `{{SKILL:performance-profiling}}` §2. For landing pages:

- **LCP:** hero in the server HTML, high fetch priority, never lazy (`next/image` included):
  `{{SKILLDIR:performance-profiling}}/references/loading.md` › The LCP Element.
- **INP:** heavy work off the main thread.
- **CLS:** reserve space for images, fonts, embeds.
- Run Lighthouse before declaring a page done.

### 6.E DOM Cost

- Apply grain / noise filters EXCLUSIVELY to fixed, `pointer-events-none` pseudo-elements (e.g., `fixed inset-0 z-[60] pointer-events-none`). NEVER on scrolling containers - continuous GPU repaints destroy mobile FPS.
- Be aware of bundle size. Motion is not tiny. Three.js is large. Lazy-load anything that's not above-the-fold.

### 6.F Z-Index Restraint

NEVER spam arbitrary `z-50` or `z-10`. Use z-index strictly for systemic layer contexts (sticky navbars, modals, overlays, grain). Document the z-index scale in a project constants file.

## 8. DARK MODE PROTOCOL

Dual-mode by default. A single mode only when Section 6.C allows it.

### 8.A Token Strategy (pick one, stick to it)

- **Tailwind `dark:` variant** (default for utility-first projects): every color utility paired with its dark variant (`bg-zinc-50 dark:bg-zinc-950`, `text-gray-900 dark:text-gray-100`).
- **CSS variables** (for shadcn/ui, Radix Themes, or component libraries with theming): define semantic tokens (`--surface`, `--surface-elevated`, `--text`, `--accent`) and build them with `light-dark()`, so they follow `color-scheme` (system preference by default, which also works without JavaScript). A toggle writes the color-scheme meta, which CSS maps back ([color-theming](color-theming.md) › Theme Toggle).
- **Both strategies, always:** `<meta name="color-scheme" content="light dark">` in `<head>` and `color-scheme: light dark` on `:root` (never only on `body`), so native controls, scrollbars and the page canvas follow the theme. A recorded single-mode design (Section 6.C) declares only its scheme in both places (`light` or `dark`), or a visitor whose system uses the other one gets mismatched native controls. Fallback, toggle and per-component overrides: [color-theming](color-theming.md).

### 8.B Do Not Prescribe Specific Colors Here

The brief and brand decide. This skill enforces only:

- **Contrast** - WCAG AA minimum: 4.5:1 for body text; 3:1 for large text (at least 24px, or 18.66px bold), UI components and focus indicators. AAA is a target for hero copy (4.5:1 at large sizes).
- **Hierarchy parity** - visual hierarchy that works in light must work in dark. If a CTA pops in light, it pops in dark.
- **Brand fidelity** - primary brand color stays recognisable. Don't desaturate the brand into a dark mode.
- **No pure `#000000` and no pure `#ffffff`** - use off-black (zinc-950, near-black warm gray) and off-white. Pure values kill depth. Exceptions: `prefers-contrast: more`, `forced-colors: active` (system colors) and the result of `contrast-color()` ([color-theming](color-theming.md)).

### 8.C Default Mode

Respect `prefers-color-scheme`, except for a recorded single mode (Section 6.C). Default: no toggle. Add one only when the brief asks, or when either mode would lose key brand expression; it has three states (System, Light, Dark) and always a way back to System ([color-theming](color-theming.md) › Theme Toggle).

### 8.D Test in Both Modes Before Finishing

Open the page in both modes during development (a single-mode design: with the OS set to light and to dark, it must look the same). Do not ship a page you've only seen under one OS setting.
