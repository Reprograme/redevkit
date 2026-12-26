# Next.js Static Site Template (Modern Edition)

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology | Notes |
|-----------|------------|-------|
| Framework | Next.js 16+ | App Router, Turbopack, Static Exports |
| Core | React 19 | Server Components, New Hooks, React Compiler (opt-in, enabled by `--react-compiler`) |
| Language | TypeScript | Strict Mode |
| Styling | Tailwind CSS v4 | CSS-first configuration (No js config), Oxide Engine |
| Animations | Motion (`motion`, import from `motion/react`) or native CSS | Layout animations & gestures |
| Icons | One library, default `@phosphor-icons/react` (from its `/ssr` entry in a Server Component) | Allowed list and rules: `{{SKILLDIR:frontend-design}}/references/foundations.md` (3.C); no `lucide-react` unless asked for or already a dependency. In a Server Component, Phosphor comes from `@phosphor-icons/react/ssr` |
| SEO | Metadata API | Native Next.js API (Replaces next-seo) |

---

## Directory Structure

Streamlined structure thanks to Tailwind v4 (theme configuration lives inside CSS).

```text
project-name/
├── src/
│   ├── app/
│   │   ├── layout.tsx    # Contains root SEO Metadata
│   │   ├── page.tsx      # Landing Page
│   │   ├── globals.css   # Import Tailwind v4 & @theme config
│   │   ├── not-found.tsx # Custom 404 page
│   │   ├── sitemap.ts    # Generated sitemap (Metadata convention)
│   │   ├── robots.ts     # Generated robots.txt (Metadata convention)
│   │   ├── opengraph-image.png # Static OG image, 1200x630
│   │   └── (routes)/     # Route group: about/page.tsx, contact/page.tsx...
│   ├── components/
│   │   ├── layout/       # Header, Footer
│   │   ├── sections/     # Hero, Features, Pricing, CTA
│   │   └── ui/           # Atomic components (Button, Card)
│   └── lib/
│       └── utils.ts      # Helper functions (cn, formatters)
├── content/              # Markdown/MDX content
├── public/               # Static assets (images, fonts)
├── DESIGN.md             # Visual source-of-truth tokens & rationale (MANDATORY before UI)
├── next.config.ts        # Next.js Config (TypeScript)
└── package.json
```

---

## Static Export Config

Using `next.config.ts` instead of `.js` for better type safety. Add these keys to the file the
scaffold wrote and keep the rest: its `turbopack.rules` entry is what loads Tailwind. Do not enable
`cacheComponents` or `partialPrefetching`: a static export does not support them.

```typescript
// next.config.ts
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // ...keys written by create-next-app (`reactCompiler: true`, `turbopack`)
  output: 'export',        // Required for Static Hosting (S3, GitHub Pages)
  images: {
    unoptimized: true      // Required if not using Node.js server image optimization
  },
  trailingSlash: true,     // Recommended for SEO and fixing 404s on some hosts
  reactStrictMode: true,
};

export default nextConfig;
```

---

## SEO Implementation (Metadata API)

Deprecated next-seo. Configure directly in layout.tsx or page.tsx.

```typescript
// src/app/layout.tsx
import type { Metadata } from 'next';

export const metadata: Metadata = {
  metadataBase: new URL('https://mysite.com'), // Without it, og:image can point to http://localhost:3000
  title: {
    template: '%s | Product Name',
    default: 'Home - Product Name',
  },
  description: 'SEO optimized description for the landing page.',
  openGraph: {
    type: 'website',
    locale: 'en_US',
    url: 'https://mysite.com',
    siteName: 'My Brand',
  },
};
```

With `output: 'export'`, the metadata routes run at build time and each one must say so, or the build
fails: put this line in `sitemap.ts` and `robots.ts`.

```typescript
export const dynamic = 'force-static';
```

The social image is a static `src/app/opengraph-image.png`, not `opengraph-image.tsx`: with
`output: 'export'` that one is written without an extension, and a host such as GitHub Pages serves it
as a generic binary, not as an image ([vercel/next.js#82177](https://github.com/vercel/next.js/issues/82177)).

---

## Landing Page Sections

| Section | Purpose | Suggested Component |
|---------|---------|---------------------|
| Hero | First impression, H1 & Main CTA | `<HeroSection />` |
| Features | Product benefits (Grid/Bento layout) | `<FeaturesGrid />` |
| Social Proof | Partner logos, User numbers | `<LogoCloud />` |
| Testimonials | Customer reviews | `<TestimonialCarousel />` |
| Pricing | Service plans | `<PricingCards />` |
| FAQ | Questions & Answers (Good for SEO) | `<Accordion />` |
| CTA | Final conversion | `<CallToAction />` |

---

## Animation Patterns (Motion, formerly Framer Motion)

Use `import { motion } from "motion/react"` inside `'use client'` leaf components (rules:
`{{SKILLDIR:frontend-design}}/references/foundations.md` 3.A). Plain CSS covers simple fades.

| Pattern | Usage | Implementation |
|---------|-------|----------------|
| Fade Up | Headlines, paragraphs | `const hidden = { opacity: 0, y: 20 }`, `const shown = { opacity: 1, y: 0 }`, then `initial={hidden} animate={shown}` |
| Stagger | Lists of Features/Cards | Use variants with `staggerChildren` |
| Parallax | Background images or floating elements | `useScroll` & `useTransform` |
| Micro-interactions | Hover buttons, click effects | `const hover = { scale: 1.05 }`, `const tap = { scale: 0.95 }`, then `whileHover={hover} whileTap={tap}` |

Every pattern honors reduced motion: the final state, no offset, no parallax, no scale. The server
renders `initial`, so turn it off in CSS (`motion-reduce:opacity-100! motion-reduce:transform-none!`
on the element); `useReducedMotion()` is only for logic that runs in the browser, such as parallax. In
CSS, gate animations with `motion-safe:`
(`{{SKILLDIR:frontend-design}}/references/motion-performance.md` 6.B).

---

## Setup Steps

1. Initialize Project:

   ```bash
   npx create-next-app@<version> <project-name> --typescript --tailwind --eslint --app --src-dir --import-alias "@/*" --react-compiler --no-cache-components --skip-install --disable-git
   # Any flag skips the prompts and takes the defaults for the rest, so every choice is a flag
   ```

   Then move it to the project root and install there (`SKILL.md`, Application Root). Add the script
   `"typecheck": "next typegen && tsc --noEmit"`: before the first build, `tsc` alone fails on the global
   `LayoutProps` that the scaffold uses, and the code is right.

2. Install Auxiliary Libraries:

   ```bash
   npm install motion @phosphor-icons/react clsx tailwind-merge
   # clsx and tailwind-merge help handle dynamic classes better
   ```

3. Configure Tailwind v4 (in `src/app/globals.css`):

   ```css
   @import "tailwindcss";

   @theme {
     --color-primary: #3b82f6; /* DESIGN.md colors.primary */
     --font-sans: 'Your DESIGN.md font', system-ui, sans-serif; /* load it with next/font */
   }
   ```

4. Development:

   ```bash
   npm run dev
   # Turbopack is the default bundler in Next.js 16
   ```

---

## Deployment

| Platform | Method | Important Notes |
|----------|--------|-----------------|
| Vercel | Git Push | Auto-detects Next.js. Best for performance. |
| GitHub Pages | GitHub Actions | Need to set `basePath` in `next.config.ts` if not using a custom domain. |
| AWS S3 / CloudFront | Upload out folder | Ensure Error Document is configured to `404.html`. |
| Netlify | Git Push | Set build command to `npm run build`. |

---

## Best Practices (Modern)

- **React Server Components (RSC)**: Default all components to Server Components. Only add `'use client'` when you need state (`useState`) or event listeners (`onClick`).
- **Image Optimization**: Use the `<Image />` component but remember `unoptimized: true` for static export or use an external image CDN (Cloudinary/Imgix).
- **Font Optimization**: Use `next/font` (Google Fonts) to automatically host fonts and prevent layout shift.
- **Responsive**: Mobile-first design using Tailwind prefixes like `sm:`, `md:`, `lg:`.
