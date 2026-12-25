# Project Type Detection

> Analyze user requests to determine project type and template.

## Keyword Matrix

| Keywords | Project Type | Template |
|----------|--------------|----------|
| blog, post, article | Blog | astro-static |
| e-commerce, product, cart, payment | E-commerce | nextjs-saas |
| dashboard, panel, management | Admin Dashboard | nextjs-fullstack |
| ai, chat, bot, llm, rag, agent app | AI / Chatbot App | nextjs-fullstack (AI SDK / Streaming) |
| game, 2d, 3d, canvas, phaser, godot | Game Application | `game-development` skill (via `game-developer`) |
| api, backend, service, rest | API Service | express-api |
| vue, nuxt | Vue Web App | nuxt-app |
| python, fastapi | Python API | python-fastapi |
| mobile, android, ios, react native | Mobile App (RN) | react-native-app |
| flutter, dart | Mobile App (Flutter) | flutter-app |
| portfolio, personal, cv | Portfolio | nextjs-static |
| crm, customer, sales | CRM | nextjs-fullstack |
| saas, subscription, stripe | SaaS | nextjs-saas |
| landing, promotional, marketing | Landing Page | nextjs-static |
| docs, documentation | Documentation | astro-static |
| browser extension, web extension, chrome extension | Browser Extension | chrome-extension |
| desktop, electron | Desktop App | electron-desktop |
| cli, command line, terminal | CLI Tool | cli-tool |
| monorepo, workspace | Monorepo | monorepo-turborepo |

An extension or plugin for another host (VS Code, Figma, WordPress, ...) has no template: plan it from
the documentation of that host. When the request does not name the host, ask.

## Detection Process

```text
1. Tokenize user request
2. Extract keywords
3. Determine project type
4. Detect missing information → ask (question protocol) or hand to project-planner
5. Suggest tech stack
```

## Conflict Resolution

When a request matches multiple keywords (e.g. "a CLI to manage my e-commerce products" matches both `cli` and `e-commerce`), resolve in this order:

| Priority | Rule | Example |
|----------|------|---------|
| 1 | **A framework the user names wins.** Use its template; without one, use no template: plan the structure from the framework's official scaffolder and documentation. Never swap it for another framework. | "a dashboard in Nuxt" → **nuxt-app**; "an API in Django" → no template, plan it with Django |
| 2 | **Platform wins over domain.** A concrete platform (mobile / desktop / cli / browser extension) outranks a web/business domain (e-commerce, crm, blog). | "CLI to manage e-commerce" → **cli-tool** (e-commerce is the data domain, not the deliverable) |
| 3 | **Head noun wins.** The keyword describing what is being built (grammatical subject) outranks modifiers. | "a **dashboard** for my Shopify store" → **nextjs-fullstack** (dashboard is the thing; Shopify is context) |
| 4 | **Still ambiguous → ask.** If no rule breaks the tie, do NOT guess. Follow the shared question protocol (one question, recommended option first); as a subagent, return the question to the caller. | "an app for my shop" → ask: web, mobile, or desktop? |
