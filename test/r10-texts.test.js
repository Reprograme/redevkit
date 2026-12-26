// Round 10, kit texts (RF-64 to RF-83): each test locks the rule, or runs the snippet, that the finding was about.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { ROOT } from "./helpers.js";

const raw = (...rel) => fs.readFileSync(path.join(ROOT, "kit", ...rel), "utf8");
const flat = (text) => text.replace(/\s+/g, " ");
const app = (name) => raw("skills", "app-builder", "references", `template-${name}.md`);
const LANGS = ["en", "pt-BR"];
/** The code blocks of a language. */
const blocks = (text, lang) => [...text.matchAll(new RegExp(`^[ \\t]*\`\`\`${lang}[^\\n]*\\n([\\s\\S]*?)^[ \\t]*\`\`\``, "gm"))].map((m) => m[1]);

test("RF-64: without an active feature, or with one not built yet, the deploy looks at the most recent verify", () => {
  const rule = flat(raw("commands", "redevkit-test", "references", "code-state.md")).split("## Deploy reference run")[1];
  assert.match(rule, /When there is none, or no task of its `tasks\.md` is `\[X\]`.*most recent run of all/);
  assert.match(rule, /`FAIL` on `active\.md` › `- Test:` later than that run also blocks/);
  assert.doesNotMatch(rule, /No active feature, no verify run/);
  assert.match(rule, /No verify run, another verdict or a feature still listed as Unverified → `BLOCKED`/);
  assert.match(flat(raw("commands", "redevkit-deploy", "SKILL.md")), /With no active feature, or one nothing was built for, that section names the feature/);
});

test("RF-65: status sends an unverified feature to the verify when none is active", () => {
  const rows = raw("commands", "redevkit-status", "SKILL.md").split("\n").filter((l) => l.startsWith("| No active feature"));
  assert.match(rows[0], /`- Unverified:` lists one \| `\{\{CMD:redevkit-verify\}\}`/);
  assert.match(rows.at(-1), /^\| No active feature \| `\{\{CMD:redevkit-plan\}\}`/);
});

test("RF-66: plan keeps the approval of an approved feature that it makes active again", () => {
  assert.match(flat(raw("commands", "redevkit-plan", "SKILL.md")), /`- Plan approved: no`, or its date back when it was approved and nothing waits/);
  assert.match(flat(raw("phases", "redevkit-specify", "SKILL.md")), /keeps its approval: `- Plan approved:` gets its date back/);
});

test("RF-67: code-review-graph registers only its MCP server unless the user agrees to the rest", () => {
  const text = raw("skills", "code-review-graph", "references", "installation.md");
  // PER-01, PER-02: its own installer mixes projects in Codex and writes absolute paths in Claude Code.
  assert.doesNotMatch(text, /code-review-graph install --platform/);
  assert.match(flat(text), /Do not use `code-review-graph install` for this/);
  assert.match(text, /^claude mcp add code-review-graph -- code-review-graph serve$/m);
  assert.match(text, /^\[mcp_servers\.code-review-graph\]$/m);
  for (const option of ["--no-hooks", "--no-skills", "--no-instructions"]) assert.ok(text.includes(option), option);
  for (const what of ["git hooks", "agent hooks", "`CLAUDE.md`", "`~/.codex/config.toml`", "explicit consent"]) assert.ok(flat(text).includes(what), what);
  assert.match(flat(raw("skills", "code-review-graph", "SKILL.md")), /MCP registration changes a configuration/);
});

test("RF-68: the bug-test report has a column for the exit code", () => {
  for (const [lang, name] of [["en", "Exit code"], ["pt-BR", "Código de saída"]]) {
    const lines = raw("templates", lang, "reports", "bug-test.md").split("\n");
    const head = lines.findIndex((l) => l.startsWith("|") && l.includes(` ${name} |`));
    assert.notEqual(head, -1, lang);
    const cells = (l) => l.split("|").length;
    assert.equal(cells(lines[head + 1]), cells(lines[head]), lang);
    assert.equal(cells(lines[head + 2]), cells(lines[head]), lang);
  }
});

test("RF-69: a passkey sign-in that loses the network says so", async () => {
  const code = blocks(raw("skills", "api-patterns", "references", "passkeys.md"), "js").find((b) => b.includes("async function finishSignIn"));
  const run = async (post) => {
    const calls = [];
    const make = new Function("postAssertion", "reportError", "showSignInError", "completeSignIn", "PublicKeyCredential", "navigator", "document",
      `${code.slice(code.indexOf("async function finishSignIn"))}\nreturn finishSignIn;`);
    const finish = make(post, (e) => calls.push(`report ${e.message}`), (s) => calls.push(`error ${s}`), () => calls.push("done"), {}, {}, {});
    await finish({}, { toJSON: () => ({}) });
    return calls;
  };
  assert.deepEqual(await run(async () => { throw new TypeError("Failed to fetch"); }), ["report Failed to fetch", "error 0"]);
  assert.deepEqual(await run(async () => ({ ok: true, json: async () => ({}) })), ["done"]);
  assert.ok((await run(async () => ({ ok: false, status: 404 }))).includes("error 404"));
});

test("RF-70, RF-71: what the templates publish is a list of what goes in", () => {
  const cli = app("cli-tool");
  assert.match(cli, /`"files": \["dist"\]`/);
  assert.match(cli, /npm pack --dry-run[\s\S]*npm publish/);
  const electron = blocks(app("electron-desktop"), "yaml").find((b) => /files:/.test(b));
  assert.deepEqual(electron.match(/- \S+/g), ["- out/**", "- resources/**"]);
});

test("RF-72, RF-73: the Electron and Chrome scaffolds need no terminal and build", () => {
  assert.match(app("electron-desktop"), /npm create @quick-start\/electron@<version> <project-name> -- --template react-ts --skip`/);
  assert.match(app("chrome-extension"), /defineManifest<string>\(/);
  assert.match(app("chrome-extension"), /from '\.\/manifest\.config\.ts'/);
});

test("RF-74, RF-76: a pnpm workspace is driven by pnpm, with names that exist", () => {
  const mono = app("monorepo-turborepo");
  assert.match(mono, /EBADDEVENGINES/);
  assert.match(flat(mono), /pnpm dlx create-next-app@<version> apps\/web/);
  assert.match(flat(mono), /create the `apps\/` folder/);
  assert.match(mono, /pnpm --filter web dev/);
  assert.doesNotMatch(mono, /--filter @repo\/web/);
  assert.match(flat(raw("skills", "lint-and-validate", "SKILL.md")), /In a pnpm project, run the tools with `pnpm exec <tool>`/);
});

test("RF-75: the Next.js templates generate the types before tsc", () => {
  for (const name of ["nextjs-saas", "nextjs-fullstack", "nextjs-static"]) assert.match(app(name), /"typecheck": "next typegen && tsc --noEmit"/, name);
  assert.match(raw("skills", "lint-and-validate", "SKILL.md"), /next typegen/);
});

test("RF-78, RF-80: the motion skeletons honor reduced motion on the server and follow the focus", () => {
  const text = raw("skills", "frontend-design", "references", "motion-performance.md");
  const reveal = blocks(text, "tsx").find((b) => b.includes("function RevealStagger"));
  assert.match(reveal, /initial=\{hidden\}/);
  assert.doesNotMatch(reveal, /useReducedMotion|reduce \?/);
  assert.match(reveal, /motion-reduce:opacity-100! motion-reduce:transform-none!/);
  const pan = blocks(text, "tsx").find((b) => b.includes("function HorizontalPan"));
  assert.match(pan, /motion-safe:overflow-clip/);
  assert.doesNotMatch(pan, /overflow-hidden/);
  assert.match(pan, /addEventListener\("focusin", onFocus\)[\s\S]*removeEventListener\("focusin", onFocus\)/);
  assert.doesNotMatch(flat(app("nextjs-static")), /with `useReducedMotion\(\)` true, render the final state/);
});

test("RF-81: the search example has a name and drops a stale response", () => {
  const text = raw("skills", "nextjs-react-expert", "references", "6-rendering-rendering-performance.md");
  const examples = blocks(text, "tsx").filter((b) => b.includes("function SearchResults"));
  assert.equal(examples.length, 2);
  for (const b of examples) for (const input of b.match(/<input[^>]*/g)) assert.match(input, /aria-label="Search"/);
  assert.match(examples[1], /const id = \+\+latest\.current[\s\S]*await[\s\S]*if \(id === latest\.current\) startTransition/);
});

test("RF-82: every <html> of a TSX example has a lang, and a root layout has a type", () => {
  for (const rel of fs.readdirSync(path.join(ROOT, "kit", "skills"), { recursive: true }).filter((f) => f.endsWith(".md"))) {
    for (const b of blocks(raw("skills", rel), "tsx")) {
      for (const tag of b.match(/<html(?![\w-])[^>]*>/g) ?? []) assert.match(tag, /lang=/, `${rel}: ${tag}`);
      assert.doesNotMatch(b, /function RootLayout\(\{ children \}\)/, rel);
    }
  }
});

test("RF-83: the elevation tokens of DESIGN.md are not pure black", () => {
  for (const lang of LANGS) {
    const rows = raw("templates", lang, "design.md").split("\n").filter((l) => /^\| `elevation\.(?:sm|md|lg)`/.test(l));
    assert.equal(rows.length, 3, lang);
    for (const row of rows) assert.doesNotMatch(row, /rgba\(\s*0\s*,\s*0\s*,\s*0/, row);
  }
});
