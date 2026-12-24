# Astro Static Site Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | Astro (major 7 as of 2026-12) |
| Content | MDX + Content Collections (Content Layer API) |
| Styling | Tailwind CSS v4 (@tailwindcss/vite) |
| Integrations | Sitemap, RSS, SEO |
| Output | Static/SSG |

---

## Directory Structure

```text
project-name/
├── src/
│   ├── components/      # .astro components
│   ├── content/         # Collection entries (blog/, docs/ .md/.mdx)
│   ├── layouts/         # Page layouts
│   ├── pages/           # File-based routing (only reserved dir)
│   ├── styles/
│   │   └── global.css   # @import "tailwindcss";
│   └── content.config.ts # Collection definitions (Content Layer, in src/ root)
├── public/              # Static assets
├── astro.config.mjs
└── package.json
```

---

## Key Concepts

| Concept | Description |
|---------|-------------|
| Content Layer API | Collections defined in `src/content.config.ts` with `loader`s (glob/file) + Zod schemas |
| Islands Architecture | Partial hydration for interactivity |
| Zero JS by default | Static HTML unless needed |
| MDX Support | Markdown with components |

---

## Setup Steps

1. `npm create astro@<version> <project-name> -- --template minimal --no-install --no-git`, then move
   it to the project root and install there (`SKILL.md`, Application Root)
2. Add integrations: `npx --no-install astro add mdx sitemap --yes`; RSS: `npm install @astrojs/rss` (feed in `src/pages/rss.xml.js`).
   Set `site: "https://<domain>"` in `astro.config.mjs`: without it the sitemap is skipped with only a
   warning, and the feed (`site: context.site`) fails the build
3. Add Tailwind v4: `npx --no-install astro add tailwind --yes` (installs @tailwindcss/vite, not the legacy @astrojs/tailwind)
4. Define collections in `src/content.config.ts` using `loader`s + Zod schemas (`z` from `astro/zod`; the one from `astro:content` is deprecated)
5. `npm run dev`

---

## Deployment

| Platform | Method |
|----------|--------|
| Vercel | Auto-detected |
| Netlify | Auto-detected |
| Cloudflare Pages | Auto-detected |
| GitHub Pages | Build + deploy action |

---

## Best Practices

- Use Content Collections for type safety
- Leverage static generation
- Add islands only where needed
- Optimize images with Astro Image
