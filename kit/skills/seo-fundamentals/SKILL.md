---
name: seo-fundamentals
description: Technical and content SEO - E-E-A-T, Core Web Vitals, meta tags, schema markup; use when building public web pages.
---

# SEO Fundamentals

> Principles for search engine visibility.

---

## 1. E-E-A-T Framework

| Principle | Signals |
|-----------|---------|
| **Experience** | First-hand knowledge, real examples |
| **Expertise** | Credentials, depth of knowledge |
| **Authoritativeness** | Backlinks, mentions, industry recognition |
| **Trustworthiness** | HTTPS, transparency, accurate info |

---

## 2. Core Web Vitals

Targets and tools: `{{SKILL:performance-profiling}}` §2 (the single copy). For SEO they are a
page-experience ranking signal; measure field data where available.

---

## 3. Technical SEO Principles

### Site Structure

| Element | Purpose |
|---------|---------|
| XML sitemap | Help crawling |
| robots.txt | Control access |
| Canonical tags | Prevent duplicates |
| HTTPS | Security signal |

### Performance

| Factor | Impact |
|--------|--------|
| Page speed | Core Web Vital |
| Mobile-friendly | Ranking factor |
| Clean URLs | Crawlability |

---

## 4. Content SEO Principles

### Page Elements

| Element | Best Practice |
|---------|---------------|
| Title tag | 50-60 chars, keyword front |
| Meta description | 150-160 chars, compelling |
| H1 | One per page, main keyword |
| H2-H6 | Logical hierarchy |
| Alt text | Descriptive, not stuffed; decorative images take `alt=""` (required, not an SEO defect) |

### Content Quality

| Factor | Importance |
|--------|------------|
| Depth | Comprehensive coverage |
| Freshness | Regular updates |
| Uniqueness | Original value |
| Readability | Clear writing |

---

## 5. Schema Markup Types

| Type | Use |
|------|-----|
| Article | Blog posts, news |
| Organization | Company info |
| Person | Author profiles |
| FAQPage | Q&A content (valid schema.org type; no Google rich result since May 2026) |
| Product | E-commerce |
| Review | Ratings |
| BreadcrumbList | Navigation |

---

## 6. AI Content Guidelines

### What Google Looks For

| ✅ Do | ❌ Don't |
|-------|----------|
| AI draft + human edit | Publish raw AI content |
| Add original insights | Copy without value |
| Expert review | Skip fact-checking |
| Follow E-E-A-T | Keyword stuffing |

---

## 7. Ranking Factors (Prioritized)

| Priority | Factor |
|----------|--------|
| 1 | Quality, relevant content |
| 2 | Backlinks from authority sites |
| 3 | Page experience (Core Web Vitals) |
| 4 | Mobile optimization |
| 5 | Technical SEO fundamentals |

---

## 8. Measurement

| Metric | Tool |
|--------|------|
| Rankings | Search Console, Ahrefs |
| Traffic | Analytics |
| Core Web Vitals | PageSpeed Insights |
| Indexing | Search Console |
| Backlinks | Ahrefs, Semrush |

---

## 9. Automated Audit

In the verify command's audit step (not during implementation, unless the task's VERIFY names it), when its orchestrator did not already run it, run `.redevkit/audits/seo_checker.py <project_path>` with the Python interpreter detected per
`.redevkit/audits/README.md`. It checks public pages (HTML, JSX/TSX page components) for
titles, meta descriptions, Open Graph tags, no more than one H1 shown at a time and image `alt`
attributes. It does not report a page without an H1: check that yourself.

- The checker fails an `<img>` without `alt` and accepts `alt=""` on decorative images. It
  fails an empty `alt` only when the image is the sole content of a link (the link then has no
  name): give the link text or an `aria-label`.
- Where a framework writes the head (the Next.js Metadata API, SvelteKit, React Router, WordPress), it does not
  judge the description and Open Graph: a `SKIPPED (...)` line says so. Check them in the rendered HTML of each
  public page; a pass does not cover them.
- No Python: report the audit as `SKIPPED (no Python)` and review the same items by reading
  the page files, or run Lighthouse's SEO category if the project already has it.
- Report the command and its observed output; never mark a skipped audit as passing.

For visibility in AI answers (Google AI Overviews and chat assistants), also follow
`{{SKILL:geo-fundamentals}}`.

---

> **Remember:** SEO is a long-term game. Quality content + technical excellence + patience = results.
