// Guards for the 2.1.1 corrections of the kit text and of the documents.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";
import { ROOT } from "./helpers.js";

const flat = (file) => fs.readFileSync(file, "utf8").replace(/\s+/g, " ");
const kit = (rel) => flat(path.join(KIT_ROOT, rel));
const doc = (rel) => flat(path.join(ROOT, rel));

test("DOC-02: the documents never install the kit without a version", () => {
  for (const f of ["README.md", "README.pt-BR.md", "docs/migracao.md", "docs/comandos.md", "docs/metodo.md"]) {
    assert.doesNotMatch(doc(f), /\b(?:npx|npm (?:install|i) -g) (?:--yes |-y )?redevkit(?![@\w-])/, f);
  }
  assert.match(doc("README.md"), /Keep the `@latest`/);
  assert.match(doc("README.pt-BR.md"), /Mantenha o `@latest`/);
});

test("PIPE-01: a Playwright timing file by path runs with --no-deps, and the option is never recorded", () => {
  assert.match(kit("phases/redevkit-tasks/SKILL.md"), /npx --no-install playwright test --no-deps <file>/);
  assert.match(kit("commands/redevkit-test/references/runner.md"), /`--no-deps` in the `--cmd` of that run only \(`npx --no-install playwright test --no-deps \{paths\}`\), never in `tech\.md`/);
});

test("RUN-01, RUN-02: the test command runs a suite in a subfolder and names the flaky tests", () => {
  const text = kit("commands/redevkit-test/references/runner.md");
  assert.match(text, /`pytest \(backend\/\)`, give the runner that folder instead of `\.`, without `--cmd`/);
  assert.match(text, /`FLAKY: N test\(s\)` line \(JSON `tests_flaky`\)/);
});

test("PIPE-02, PIPE-03: the ten minutes of claude -p are documented, and subagents run in the foreground", () => {
  for (const f of ["README.md", "README.pt-BR.md"]) assert.match(doc(f), /CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1.*CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS/, f);
  assert.match(kit("phases/redevkit-orchestrate/SKILL.md"), /subagents in the foreground/);
});

test("PER-06, PER-07: new Python projects are not sent to packages in maintenance", () => {
  const frameworks = kit("skills/python-patterns/references/frameworks.md");
  assert.match(frameworks, /ARQ\*\* \| [^|]*maintenance only/);
  assert.match(kit("skills/python-patterns/SKILL.md"), /HTTP client \| httpx2/);
  assert.doesNotMatch(kit("personas/backend-specialist.md"), /\bARQ\b/);
});

test("WEB-01: Phosphor icons in a Server Component come from the /ssr entry", () => {
  assert.match(kit("skills/frontend-design/references/foundations.md"), /import from `@phosphor-icons\/react\/ssr`/);
});

test("WEB-02, WEB-03: a login state is not cached in the browser, and module state outlives a request", () => {
  assert.doesNotMatch(kit("skills/nextjs-react-expert/references/7-js-javascript-performance.md"), /document\.cookie\.includes\('auth='\)/);
  assert.match(kit("skills/nextjs-react-expert/references/3-server-server-side-performance.md"), /Never keep the data of one user in a module variable without a key per user/);
});
