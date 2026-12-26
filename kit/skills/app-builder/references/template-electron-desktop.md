# Electron Desktop App Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | Electron 42+ |
| UI | React 19 |
| Language | TypeScript |
| Styling | Tailwind CSS v4 |
| Bundler | electron-vite + electron-builder |
| IPC | Type-safe communication (contextBridge) |

---

## Directory Structure

> electron-vite layout: main / preload / renderer separation is the 2026 standard.

```text
project-name/
├── src/
│   ├── main/            # Main process (lifecycle, windows, IPC handlers)
│   │   └── index.ts
│   ├── preload/         # contextBridge — type-safe IPC surface
│   │   ├── index.ts
│   │   └── index.d.ts   # Ambient types shared with renderer
│   └── renderer/        # React app
│       ├── index.html
│       └── src/
│           ├── main.tsx
│           ├── App.tsx
│           └── components/
├── resources/           # App icons / static (build-time)
├── build/               # Builder assets (entitlements, icons)
├── electron.vite.config.ts
├── electron-builder.yml
└── package.json         # scripts: electron-vite dev | build | preview
```

---

## Process Model

| Process | Role |
|---------|------|
| Main | Node.js, system access |
| Renderer | Chromium, React UI |
| Preload | Bridge, context isolation |

---

## Key Concepts

| Concept | Purpose |
|---------|---------|
| contextBridge | Safe API exposure |
| ipcMain/ipcRenderer | Process communication |
| nodeIntegration: false | Security |
| contextIsolation: true | Security |

---

## Setup Steps

1. `npm create @quick-start/electron@<version> <project-name> -- --template react-ts --skip`
   (without a terminal and without `--skip`, it asks about plugins, exits 0 and creates nothing)
2. Move it to the project root (`SKILL.md`, Application Root), then `npm install`
3. Add Tailwind v4: `npm install -D tailwindcss @tailwindcss/vite` (a production dependency would go into the installer), add `tailwindcss()` to `renderer.plugins`
   in `electron.vite.config.ts`, and start the renderer CSS with `@import "tailwindcss";`
4. Turn the sandbox on (the scaffold writes `sandbox: false`): set `sandbox: true` in
   `src/main/index.ts` and `preload: { build: { externalizeDeps: false } }` in
   `electron.vite.config.ts`. A sandboxed preload cannot load npm modules at run time, so they are
   bundled into it
5. Replace the preload of the scaffold. Its `electronAPI` gives the page every IPC channel and a copy of
   `process.env`, secrets included. In `src/preload/index.ts` and `index.d.ts`, remove `electronAPI` and
   `window.electron`, and expose only named functions:

   ```typescript
   contextBridge.exposeInMainWorld('api', { ping: () => ipcRenderer.invoke('app:ping') })
   ```

   Declare them in `index.d.ts` (`interface Window { api: … }`) and change the demo files that use
   `window.electron` (`App.tsx`, `components/Versions.tsx`). In `src/main/index.ts`, call
   `shell.openExternal(details.url)` only when `new URL(details.url).protocol === 'https:'`
6. In `electron-builder.yml`, replace the `files` list of the scaffold with what the app needs. It only has
   exclusions, so everything else in the project root, the kit's folders, `specs/` and the project memory
   included, would go into the installer:

   ```yaml
   files:
     - out/**
     - resources/**
   ```

7. `npm run dev`

---

## Build Targets

| Platform | Output |
|----------|--------|
| Windows | NSIS, Portable |
| macOS | DMG, ZIP |
| Linux | AppImage, DEB |

---

## Best Practices

- `contextIsolation: true` (default v12+), `sandbox: true` (default v20+, but the scaffold turns it off: Setup step 4), `nodeIntegration: false` (default v5+) — never enable Node for remote content
- Expose a narrow API via `contextBridge.exposeInMainWorld`, never raw `ipcRenderer`
- Validate IPC `sender` against an allowlist; set a restrictive CSP (`script-src 'self'`)
- Type-safe IPC: share types from `preload/index.d.ts` into the renderer
- Auto-updates with electron-updater
