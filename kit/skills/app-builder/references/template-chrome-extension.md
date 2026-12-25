# Chrome Extension Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Manifest | V3 |
| UI | React 19 |
| Language | TypeScript |
| Styling | Tailwind CSS v4 |
| Bundler | Vite + CRXJS (`@crxjs/vite-plugin`, major 3 as of 2026-12, ESM only) |
| Storage | Chrome Storage API |

---

## Directory Structure

> CRXJS + Vite: `manifest.config.ts` is the source of truth, Vite resolves entries.

```text
project-name/
├── src/
│   ├── popup/           # { index.html, main.tsx, Popup.tsx }
│   ├── options/         # { index.html, main.tsx, Options.tsx }
│   ├── background/      # service-worker.ts (MV3 service worker)
│   ├── content/         # { content-script.ts, content.css }
│   ├── components/      # Shared React
│   └── lib/
│       ├── storage.ts   # Chrome storage helpers
│       └── messaging.ts # Message passing
├── public/              # Static assets (icons)
├── manifest.config.ts   # defineManifest() — typed manifest
├── vite.config.ts       # crx({ manifest }) + react + tailwind
└── package.json
```

---

## Manifest V3 Concepts

| Component | Purpose |
|-----------|---------|
| Service Worker | Background processing |
| Content Scripts | Page injection |
| Popup | User interface |
| Options Page | Settings |

---

## Permissions

| Permission | Use |
|------------|-----|
| storage | Save user data |
| activeTab | Current tab access |
| scripting | Inject scripts |

Site access is not a permission of this list: it goes in `host_permissions`, a separate manifest key
whose values are URL match patterns (`"https://*.example.com/*"`). Ask for the fewest hosts;
`activeTab` avoids it when the user starts the action.

---

## Setup Steps

1. `npm create vite@<version> <project-name> -- --template react-ts`, then move it to the project
   root (`SKILL.md`, Application Root)
2. Install CRXJS: `npm install -D @crxjs/vite-plugin@<version>`
3. Add Chrome types: `npm install -D @types/chrome`, then add `"chrome"` to `compilerOptions.types`
   in `tsconfig.app.json` (`["vite/client", "chrome"]`): with an explicit `types` list, the package
   alone leaves `chrome` undefined and `npm run build` fails
4. Add Tailwind v4: `npm install tailwindcss @tailwindcss/vite`, add `tailwindcss()` to `plugins` in
   `vite.config.ts`, and start the CSS of each page with `@import "tailwindcss";`
5. Create `manifest.config.ts` with `defineManifest`, wire `crx({ manifest })` in `vite.config.ts`:

   ```ts
   // manifest.config.ts: <string> lets TypeScript 7 accept the file paths
   export default defineManifest<string>({ /* manifest_version, name, version, ... */ })
   ```

   ```ts
   // vite.config.ts: the .ts extension is required (tsconfig.node.json resolves as nodenext)
   import manifest from './manifest.config.ts'
   ```

6. `npm run dev` (HMR for popup/options/content)
7. Load in Chrome: `chrome://extensions` → Load unpacked → select `dist/`

---

## Development Tips

| Task | Method |
|------|--------|
| Debug Popup | Right-click icon → Inspect |
| Debug Background | Extensions page → Service worker |
| Debug Content | DevTools console on page |
| Hot Reload | `npm run dev` (CRXJS HMR) |

---

## Best Practices

- Use type-safe messaging
- Use the promise form of Chrome APIs (MV3 returns promises; no callback wrappers)
- MV3 background is an ephemeral service worker — persist state in `chrome.storage`, not module globals; use event listeners + alarms, not long-lived timers
- Minimize permissions
- Scope content-script styles to avoid host-page bleed
