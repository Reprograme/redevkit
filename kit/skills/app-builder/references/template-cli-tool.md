# CLI Tool Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Runtime | Node.js Active LTS (26 as of 2026-12) |
| Language | TypeScript (ESM) |
| CLI Framework | Commander.js (v15, needs Node ≥22.12) |
| Prompts | @inquirer/prompts (modular) |
| Output | chalk + ora |
| Config | cosmiconfig |

---

## Directory Structure

```text
project-name/
├── src/
│   ├── index.ts         # Entry: #!/usr/bin/env node shebang, wires Commander
│   ├── commands/        # One file per command (factory functions)
│   ├── lib/             # Core logic (framework-agnostic, testable)
│   ├── utils/           # logger (chalk/ora), prompt wrappers
│   └── config.ts        # cosmiconfig loader
├── dist/                # Build output (tsc/tsdown)
└── package.json         # "type":"module", "bin":{...}
```

---

## CLI Design Principles

| Principle | Description |
|-----------|-------------|
| Subcommands | Group related actions |
| Options | Flags with defaults |
| Interactive | Prompts when needed |
| Non-interactive | Support --yes flags |

---

## Key Components

| Component | Purpose |
|-----------|---------|
| Commander | Command parsing (use a local `new Command()` for testability) |
| @inquirer/prompts | Modular interactive prompts (`input`, `select`, `confirm`) |
| Chalk | Colored output |
| Ora | Spinners/loading |
| Cosmiconfig | Config file discovery |

---

## Setup Steps

1. Create project directory
2. `npm init -y` then set `"type": "module"`
3. Install deps: `npm install commander @inquirer/prompts chalk ora cosmiconfig zod`, then
   `npm install -D typescript @types/node`
4. Add the script `"build": "tsc"` and this `tsconfig.json`. Relative imports end in `.js`. Since
   TypeScript 6, `types` is empty and `rootDir` is the project folder unless they are set: `process`
   would not type-check and the output would go to `dist/src/`

   ```json
   {
     "compilerOptions": {
       "module": "nodenext",
       "rootDir": "src",
       "outDir": "dist",
       "types": ["node"],
       "strict": true
     },
     "include": ["src"]
   }
   ```

5. Point `bin` at compiled `./dist/index.js`, keep `#!/usr/bin/env node` shebang; run `npm run build` first.
   Set `"files": ["dist"]`: the package is the project root, and without this list npm publishes the kit's
   folders, `specs/` and the project memory too
6. `npm link` for local testing

---

## Publishing

```bash
npm pack --dry-run   # read the list: only dist/, package.json, README and LICENSE
npm login
npm publish
```

---

## Best Practices

- Keep `src/index.ts` thin; attach commands via `.addCommand()` factories in `src/commands/`
- Put business logic in `lib/`/`utils/` so commands stay testable wrappers
- ESM by default; build with `tsc` or a bundler (tsdown, esbuild); tsup is no longer maintained
- Support both interactive and non-interactive (`--yes`) modes
- Validate inputs with Zod; exit with proper codes (0 success, 1 error)
- Alternatives worth knowing: @clack/prompts (polished prompts), citty (lightweight ESM command framework)
