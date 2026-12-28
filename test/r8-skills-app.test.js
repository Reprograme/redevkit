// Review 8, slice skills-app: application and backend skills (SKA-01 to SKA-27).
// The snippets a project copies are run here, not only read.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";
import { rm, tmpProject, write } from "./helpers.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, "skills", rel), "utf8");
const flat = (rel) => raw(rel).replace(/\s+/g, " ");
const APP = "app-builder/references/";
const NEXT = "nextjs-react-expert/references/";
const templates = fs.readdirSync(path.join(KIT_ROOT, "skills", APP)).filter((f) => f.startsWith("template-"));
/** The text from `from` up to the next `to` (or the end). */
const part = (text, from, to) => {
  const start = text.indexOf(from);
  assert.notEqual(start, -1, from);
  const end = to ? text.indexOf(to, start + from.length) : -1;
  return text.slice(start, end === -1 ? undefined : end);
};
/** The JSON of the tsconfig.json block of a template. */
const tsconfig = (name) => {
  const m = raw(APP + name).match(/```json\n\s*(\{\s*"compilerOptions"[\s\S]*?)```/);
  assert.ok(m, `${name}: a tsconfig.json block`);
  return JSON.parse(m[1]);
};

test("r8 SKA-01/SKA-08: the Node templates give a tsconfig that TypeScript 6 and 7 build into dist/", () => {
  for (const name of ["template-cli-tool.md", "template-express-api.md"]) {
    const { compilerOptions: o, include } = tsconfig(name);
    assert.deepEqual(o.types, ["node"], name); // the default is [] since TypeScript 6
    assert.equal(o.rootDir, "src", name); // else the output is dist/src/
    assert.equal(o.outDir, "dist", name);
    assert.equal(o.module, "nodenext", name); // else an import without .js compiles and fails in Node
    assert.equal(o.strict, true, name);
    assert.deepEqual(include, ["src"], name); // tests/ and prisma7.config.ts are outside rootDir
  }
  const express = raw(APP + "template-express-api.md");
  for (const script of ['"typecheck": "tsc --noEmit"', '"build": "tsc"', '"start": "node dist/server.js"']) {
    assert.ok(express.includes(script), script);
  }
});

test("r8 SKA-02: the extension template makes the chrome global visible to the type check", () => {
  assert.match(flat(APP + "template-chrome-extension.md"), /npm install -D @types\/chrome`, then add `"chrome"` to `compilerOptions\.types` in `tsconfig\.app\.json`/);
});

test("r8 SKA-03: the spinner wrapper has the size of its icon", () => {
  const good = part(raw(NEXT + "6-rendering-rendering-performance.md"), "**Correct (animating wrapper div", "This applies to");
  const cls = good.match(/<div className="([^"]*animate-spin[^"]*)"/)[1].split(" ");
  assert.ok(cls.includes("flex") && cls.includes("size-6"), cls.join(" "));
  assert.match(good, /width="24"/);
});

test("r8 SKA-04: the session examples use the kit's helper, not the Auth.js auth()", () => {
  for (const f of fs.readdirSync(path.join(KIT_ROOT, "skills", NEXT))) {
    assert.doesNotMatch(raw(NEXT + f), /=\s*(?:await\s+)?auth\(\)/, f);
    assert.doesNotMatch(raw(NEXT + f), /import \{ verifySession \} from '@\/lib\/auth'/, f);
  }
  assert.match(raw(NEXT + "3-server-server-side-performance.md"), /auth\.api\.getSession\(\{ headers: await headers\(\) \}\)/);
});

test("r8 SKA-05: registration signals a credential only when the server refused it", async () => {
  const code = part(raw("api-patterns/references/passkeys.md"), "async function registerPasskey", "```");
  const run = async (post) => {
    const signals = [];
    const messages = [];
    const PublicKeyCredential = {
      parseCreationOptionsFromJSON: (o) => o,
      signalUnknownCredential: async (s) => void signals.push(s.credentialId),
    };
    const navigator = { credentials: { create: async () => ({ toJSON: () => ({ id: "cred-1" }) }) } };
    const register = new Function("PublicKeyCredential", "navigator", "fetchCreationOptions", "postRegistration", "showMessage", "reportError",
      `${code}; return registerPasskey;`)(PublicKeyCredential, navigator, async () => ({ rp: { id: "example.com" } }), post, (m) => messages.push(m), () => {});
    await register();
    assert.equal(messages.length, 1, "one message for the user");
    return { signals, message: messages[0] };
  };
  const status = (s) => async () => ({ ok: s < 300, status: s });
  assert.deepEqual((await run(status(201))).signals, []);
  assert.deepEqual((await run(status(400))).signals, ["cred-1"]);
  // The server may have stored the key before the answer was lost.
  for (const post of [status(503), async () => { throw new TypeError("network"); }]) {
    const { signals, message } = await run(post);
    assert.deepEqual(signals, []);
    assert.match(message, /could not confirm/);
  }
});

test("r8 SKA-06: NOT NULL on a large PostgreSQL table is validated before it is set", () => {
  const md = flat("database-design/references/migrations.md");
  assert.match(md, /CHECK \(col IS NOT NULL\) NOT VALID.*VALIDATE CONSTRAINT.*SET NOT NULL.*DROP CONSTRAINT/);
  assert.match(md, /each in its own transaction/i); // in one transaction the first lock is held during the scan
});

test("r8 SKA-07/SKA-10: the monorepo caches the build output and approves build scripts by name", () => {
  const md = raw(APP + "template-monorepo-turborepo.md");
  const build = md.split("\n").find((l) => l.startsWith("| build |"));
  for (const glob of ['".next/**"', '"!.next/cache/**"', '"!.next/dev/**"', '"dist/**"']) assert.ok(build.includes(glob), glob);
  const install = md.replace(/\s+/g, " ");
  assert.match(install, /ERR_PNPM_IGNORED_BUILDS/);
  assert.match(install, /pnpm approve-builds <name>/);
  assert.match(install, /never `dangerouslyAllowAllBuilds`/);
});

test("r8 SKA-09: the app lands in the project root, and every scaffolder step says so", () => {
  const root = part(raw("app-builder/SKILL.md"), "## Application Root", "\n## ").replace(/\s+/g, " ");
  assert.match(root, /application root is the project root/i);
  assert.match(root, /never its `\.git` or `node_modules`/);
  assert.match(root, /`AGENTS\.md` and `CLAUDE\.md`: keep the text of the root, with the kit's managed block/);
  assert.match(root, /\(G4\)/);
  let scaffolders = 0;
  for (const f of templates) {
    const setup = part(raw(APP + f), "## Setup Steps", "\n---");
    assert.doesNotMatch(setup, /\bmy-(?:app|site)\b/, f);
    if (/npx create-|npm create |flutter create /.test(setup)) {
      scaffolders += 1;
      assert.match(setup, /Application Root/, f);
    }
  }
  assert.ok(scaffolders >= 9, `${scaffolders} scaffolder templates`);
});

test("r8 SKA-23: the documented .gitignore order keeps .env.example in git and the secrets out", () => {
  const root = part(raw("app-builder/SKILL.md"), "## Application Root", "\n## ").replace(/\s+/g, " ");
  assert.match(root, /`\.env\*` followed by `!\.env\.example`, always below the last `\.env\*` line/);
  assert.match(raw(APP + "scaffolding.md"), /\| `\.env\.example` \|[^\n]*followed by `!\.env\.example`, always below the last `\.env\*` line/);
  const dir = tmpProject();
  try {
    write(dir, ".gitignore", ".env*\n!.env.example\n");
    spawnSync("git", ["init", "-q"], { cwd: dir });
    const r = spawnSync("git", ["check-ignore", "--no-index", ".env", ".env.local", ".envrc", ".env.example"], { cwd: dir, encoding: "utf8" });
    assert.deepEqual(r.stdout.trim().split(/\r?\n/), [".env", ".env.local", ".envrc"]);
  } finally {
    rm(dir);
  }
});

test("r8 SKA-11/SKA-12: the cache examples run one invalidation and handle a missing row", () => {
  const md = raw(NEXT + "9-cache-components.md");
  const action = part(md, "'use server'", "```");
  const calls = action.split("\n").filter((l) => /^\s*(?:revalidateTag|updateTag)\(/.test(l));
  assert.deepEqual(calls.map((l) => l.trim()), ["updateTag(`profile-${user}`)"]);
  assert.match(part(md, "async function ProductCard", "```"), /if \(!product\) return null/);
});

test("r8 SKA-13: the hoisting example defines the escape function it calls", () => {
  const good = part(part(raw(NEXT + "7-js-javascript-performance.md"), "## Rule 7.9"), "**Correct", "**Warning");
  const m = good.match(/const escapeRegex = \(s: string\) => (.*)/);
  assert.ok(m, "escapeRegex is defined");
  // one RegExp object for every call: a literal inside the function would be a new one each time
  const special = good.match(/^const SPECIAL = (\/.*\/g)$/m);
  assert.ok(special, "the literal is hoisted");
  const escapeRegex = new Function("s", `const SPECIAL = ${special[1]}; return ${m[1]}`);
  for (const q of ["c++", "(", ")", "a.b", "[x]", "\\", "|", "$1", "{2}", "-", "/", "^"]) {
    assert.deepEqual(`x${q}y`.split(new RegExp(`(${escapeRegex(q)})`, "gi")), ["x", q, "y"], q);
  }
  assert.doesNotMatch(good, /EMAIL_REGEX/);
});

test("r8 SKA-14: localStorage.clear() in another tab empties the cache", () => {
  const code = part(raw(NEXT + "7-js-javascript-performance.md"), "window.addEventListener('storage'", "document.addEventListener");
  const run = (key) => {
    const cache = new Map([["a", "1"], ["b", "2"]]);
    let listener;
    new Function("window", "storageCache", code)({ addEventListener: (_type, fn) => { listener = fn; } }, cache);
    listener({ key });
    return [...cache.keys()];
  };
  assert.deepEqual(run(null), []);
  assert.deepEqual(run("a"), ["b"]);
});

test("r8 SKA-16: the FastAPI template installs what its tests import", () => {
  const setup = part(raw(APP + "template-python-fastapi.md"), "## Setup Steps", "\n---");
  assert.match(setup, /requirements\/base\.txt/);
  assert.match(setup, /requirements\/dev\.txt/);
  for (const p of ["pytest", "pytest-asyncio", "httpx2"]) assert.ok(setup.includes(`\`${p}\``), p);
  assert.match(setup, /pip install -r requirements\/dev\.txt/);
  assert.match(raw("python-patterns/SKILL.md"), /from httpx2 import ASGITransport, AsyncClient/);
});

test("r8 SKA-17: heavy CPU work is not sent to the FastAPI request threads", () => {
  const md = part(raw("python-patterns/references/frameworks.md"), "### async def vs def in FastAPI", "\n### ");
  assert.doesNotMatch(part(md, "Use def when:", "FastAPI runs"), /CPU-bound/);
  assert.match(md, /[Pp]rocess pool or (?:a )?task queue/);
});

test("r8 SKA-18: passkeys can be post-quantum when the server library verifies ML-DSA", () => {
  const passkeys = flat("api-patterns/references/passkeys.md");
  const crypto = flat("vulnerability-scanner/references/web-crypto.md");
  for (const md of [passkeys, crypto]) assert.doesNotMatch(md, /no (?:post-quantum|PQC) option/);
  assert.match(passkeys, /`-49`, `-48`, `-50`/);
  assert.match(passkeys, /TRACK_ONLY` while the server library cannot verify ML-DSA/);
  assert.match(crypto, /`TRACK_ONLY` while the server library cannot verify ML-DSA/);
});

test("r8 SKA-19: only a browser extension leads to the Chrome template", () => {
  const md = raw(APP + "project-detection.md");
  const row = md.split("\n").find((l) => l.endsWith("| chrome-extension |"));
  const keywords = row.split("|")[1].split(",").map((k) => k.trim());
  for (const k of ["extension", "plugin"]) assert.ok(!keywords.includes(k), k);
  assert.ok(keywords.includes("browser extension"));
  assert.match(md, /VS Code[^|\n]*no template/);
});

test("r8 SKA-20/SKA-21/SKA-27: the app-builder overview agrees with its templates and with the commands", () => {
  const md = raw("app-builder/SKILL.md");
  assert.doesNotMatch(part(md, "## Usage Example"), /API routes/);
  assert.doesNotMatch(md, /Dev command and port from the template/);
  assert.match(md.replace(/\s+/g, " "), /name of the chosen template goes in `plan\.md`/);
});

test("r8 SKA-24: tsx is installed only together with the seed it runs", () => {
  const md = raw(APP + "template-nextjs-fullstack.md");
  assert.equal(/npm install -D [^\n]*\btsx\b/.test(md), /prisma db seed/.test(md));
  assert.match(raw(APP + "scaffolding.md"), /seed\.ts[^\n]*`npx --no-install prisma db seed/);
});

test("r8 SKA-25: the Astro template sets the site the sitemap and the feed need", () => {
  assert.match(raw(APP + "template-astro-static.md"), /`site: "https:\/\/<domain>"`[^\n]*`astro\.config\.mjs`/);
});

test("r8 SKA-26: the MCP migration covers the client authorization changes", () => {
  const md = raw("mcp-builder/references/spec-migration.md");
  for (const block of [part(md, "## Minor Changes", "\n## "), part(md, "## Migration Checklist")]) {
    for (const s of ["`iss`", "issuer", "`application_type`"]) assert.ok(block.includes(s), s);
  }
});

test("r8 XCT-01: a skill runs a tool of the project with npx --no-install; a package it downloads has a version", () => {
  const offenders = [];
  const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]));
  const mine = ["app-builder", "api-patterns", "architecture", "database-design", "nextjs-react-expert", "python-patterns"];
  for (const file of mine.flatMap((s) => walk(path.join(KIT_ROOT, "skills", s)))) {
    for (const [, command] of fs.readFileSync(file, "utf8").matchAll(/\bnpx ([^`\n]+)/g)) {
      if (!/^--no-install /.test(command) && !/^(?:@[\w-]+\/)?[\w-]+@<version>/.test(command)) offenders.push(`${path.basename(file)}: npx ${command}`);
    }
  }
  assert.deepEqual(offenders, []);
  const audit = flat("database-design/SKILL.md");
  assert.match(audit, /declared but missing, install the project's dependencies first; not declared, report it as skipped/);
});
