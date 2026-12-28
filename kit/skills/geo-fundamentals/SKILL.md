---
name: geo-fundamentals
description: Generative Engine Optimization - make public content citable by AI answer engines. Use when optimizing for AI search.
---

# GEO Fundamentals

> Optimization for AI-powered search engines.

---

## 1. What is GEO?

**GEO** = Generative Engine Optimization

| Goal | Platform |
|------|----------|
| Be cited in AI responses | ChatGPT, Claude, Perplexity, Google AI Overviews |

### SEO vs GEO

| Aspect | SEO | GEO |
|--------|-----|-----|
| Goal | #1 ranking | AI citations |
| Platform | Google | AI engines |
| Metrics | Rankings, CTR | Citation rate |
| Focus | Keywords | Entities, data |

---

## 2. AI Engine Landscape

| Engine | Citation Style | Opportunity |
|--------|----------------|-------------|
| **Perplexity** | Numbered `[1][2]` | Highest citation rate |
| **ChatGPT** | Inline/footnotes | Allow `OAI-SearchBot`; clear, current pages |
| **Claude** | Contextual | Long-form content |
| **Google AI Overviews** | Linked sources | SEO crossover |

---

## 3. RAG Retrieval Factors

How AI engines select content to cite (rough heuristic weights, not published by any engine):

| Factor | Weight |
|--------|--------|
| Semantic relevance | ~40% |
| Keyword match | ~20% |
| Authority signals | ~15% |
| Freshness | ~10% |
| Source diversity | ~15% |

---

## 4. Content That Gets Cited

| Element | Why It Works |
|---------|--------------|
| **Original statistics** | Unique, citable data |
| **Expert quotes** | Authority transfer |
| **Clear definitions** | Easy to extract |
| **Step-by-step guides** | Actionable value |
| **Comparison tables** | Structured info |
| **FAQ sections** | Direct answers |

---

## 5. GEO Content Checklist

### Content Elements

- [ ] Question-based titles
- [ ] Summary/TL;DR at top
- [ ] Original data with sources
- [ ] Expert quotes (name, title)
- [ ] FAQ section (3-5 Q&A)
- [ ] Clear definitions
- [ ] "Last updated" timestamp
- [ ] Author with credentials

### Technical Elements

- [ ] Article schema with dates
- [ ] Person schema for author
- [ ] FAQPage schema (optional: valid schema.org type, but Google dropped its rich result in 2026 and asks for no special schema in its AI features)
- [ ] Fast loading (< 2.5s)
- [ ] Clean HTML structure

---

## 6. Entity Building

| Action | Purpose |
|--------|---------|
| Google Knowledge Panel | Entity recognition |
| Wikipedia (if notable) | Authority source |
| Consistent info across web | Entity consolidation |
| Industry mentions | Authority signals |

---

## 7. AI Crawler Access

### Key AI User-Agents

| Crawler | Engine |
|---------|--------|
| GPTBot | OpenAI (model training) |
| OAI-SearchBot | ChatGPT search |
| ClaudeBot | Anthropic (model training) |
| Claude-SearchBot | Claude search |
| PerplexityBot | Perplexity |
| Googlebot | Google Search and Google AI Overviews (shared) |
| Google-Extended | robots.txt token for Google AI model use (does not affect Search) |

Crawler names change; confirm them against each vendor's current documentation before editing
`robots.txt`.

Google's generative AI features have their own switch, apart from `robots.txt`: Search Console, Settings >
Search generative AI. A site is included by default; an excluded one appears in none of them (AI Overviews, AI
Mode, those of Discover), whatever its content. Ask the owner to confirm it
([Google](https://support.google.com/webmasters/answer/16908024)).

### Access Decision

| Strategy | When |
|----------|------|
| Allow all | Want AI citations |
| Block GPTBot | Don't want OpenAI training |
| Selective | Allow some, block others |

---

## 8. Measurement

| Metric | How to Track |
|--------|--------------|
| AI citations | Google: the Generative AI performance report of Search Console (AI Overviews, AI Mode). Other engines: manual monitoring |
| "According to [Brand]" mentions | Search in AI |
| Competitor citations | Compare share |
| AI-referred traffic | Referrer host in analytics (for example `chatgpt.com`, `perplexity.ai`), plus any UTM the engine itself adds (for example `utm_source=chatgpt.com`); you cannot tag the links an engine cites, so expect undercounting |

---

## 9. Anti-Patterns

| ❌ Don't | ✅ Do |
|----------|-------|
| Publish without dates | Add timestamps |
| Vague attributions | Name sources |
| Skip author info | Show credentials |
| Thin content | Comprehensive coverage |

---

> **Remember:** AI cites content that's clear, authoritative, and easy to extract. Be the best answer.

## Related Skills

| Need | Skill |
| --- | --- |
| Classic search ranking, meta, sitemap | `{{SKILL:seo-fundamentals}}` |

## Audit

| Audit | Purpose |
| --- | --- |
| `geo_checker.py` | AI citation readiness of public pages. Required: one `<h1>`; in an article also two `<h2>`, an author and a date. Bonus: structured data, FAQ, lists, tables, data. It fails below an average of 60% |

Do not invent subheadings to raise the score: a login or a contact page needs none. Google sets
[no ideal number of headings](https://developers.google.com/search/docs/fundamentals/seo-starter-guide).

In the verify command's audit step (not during implementation, unless the task's VERIFY names it), when its orchestrator did not already run it, run `.redevkit/audits/geo_checker.py <project_path>` with the Python interpreter detected per
`.redevkit/audits/README.md`. If no Python is available, the audit is `SKIPPED (no Python)`:
say so and fall back to manual checks (validate structured data with the project's tooling,
review the checklist above page by page). Never report a skipped audit as PASS.
