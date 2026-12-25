// Review 7, slice app-builder: guards for the scaffolding templates (SK1-01 to SK1-21).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const DIR = path.join(KIT_ROOT, "skills/app-builder");
const REFS = path.join(DIR, "references");
const ref = (name) => fs.readFileSync(path.join(REFS, name), "utf8");
const skill = fs.readFileSync(path.join(DIR, "SKILL.md"), "utf8");
const templates = fs.readdirSync(REFS).filter((f) => f.startsWith("template-"));

test("r7 SK1-01: no route group of the Next.js tree puts a second page at /", () => {
  const t = ref("scaffolding.md");
  assert.match(t, /\(dashboard\)\/ [^\n]*\n[^\n]*layout\.tsx\n[^\n]*dashboard\/page\.tsx/);
  assert.match(t, /\| New page\/route \| `app\/\(group\)\/<route>\/page\.tsx` \|/);
});

test("r7 SK1-02/SK1-06: every template with Prisma pins major 7, installs dotenv and generates the client", () => {
  const withPrisma = templates.filter((f) => /npm install[^\n]*@prisma\/client/.test(ref(f)));
  assert.equal(withPrisma.length, 4);
  for (const f of withPrisma) {
    const t = ref(f);
    for (const [line] of t.matchAll(/npm install [^\n`]*/g)) {
      assert.doesNotMatch(line, /(?:^| )(?:prisma|@prisma\/client|@prisma\/adapter-pg)(?= |$)/, `${f}: ${line}`);
      for (const [, pkg, version] of line.matchAll(/ (prisma|@prisma\/client|@prisma\/adapter-pg)@(\S+)/g)) {
        assert.match(version, /^7(\.|$)/, `${f}: ${pkg}@${version}`);
      }
    }
    assert.match(t, /npm install [^\n`]*\bdotenv\b/, f);
    assert.match(t, /prisma init [^\n]*--output \S+\/generated\/prisma --no-skills/, f);
    assert.match(t, /from ["']\.\.\/generated\/prisma\/client["']/, f);
    assert.ok(t.lastIndexOf("npx --no-install prisma generate") > t.indexOf("npx --no-install prisma db push"), `${f}: generate after db push`);
  }
});

test("r7 SK1-03: the version rule names the create-X package", () => {
  assert.match(skill, /`npm view create-X version`/);
  assert.match(skill, /`npm view @scope\/create-X version`/);
});

test("r7 SK1-04: create-next-app gets every choice as a flag", () => {
  for (const f of templates.filter((name) => name.startsWith("template-nextjs-"))) {
    const t = ref(f);
    const [call] = t.match(/create-next-app@<version> [^\n]*/) ?? [""];
    for (const flag of ["--typescript", "--tailwind", "--eslint", "--app", "--src-dir", '--import-alias "@/*"']) assert.ok(call.includes(` ${flag} `), `${f}: ${flag}`);
    assert.doesNotMatch(t, /# Select /, f);
  }
  assert.match(ref("template-nextjs-static.md"), /create-next-app@<version> [^\n]*--no-cache-components/);
});

test("r7 SK1-07: the static export template covers the metadata routes", () => {
  const t = ref("template-nextjs-static.md");
  assert.match(t, /export const dynamic = 'force-static'/);
  assert.match(t, /metadataBase: new URL\(/);
});

test("r7 SK1-08: no template scaffolds Auth.js", () => {
  for (const f of templates) assert.doesNotMatch(ref(f), /next-auth|Auth\.js|(?<!BETTER_)AUTH_SECRET/, f);
});

test("r7 SK1-11/SK1-21: every template is in the SKILL.md table and in the keyword matrix", () => {
  const matrix = ref("project-detection.md");
  for (const f of templates) {
    const name = f.slice("template-".length, -".md".length);
    assert.ok(skill.includes(`[${name}](references/${f})`), `SKILL.md: ${name}`);
    assert.ok(matrix.includes(name), `project-detection.md: ${name}`);
  }
  assert.doesNotMatch(matrix, /\| [^|\n]*django[^|\n]* \| Python API/);
});

test("r7 SK1-13: morgan comes before the middleware that can end a request", () => {
  const t = ref("template-express-api.md");
  assert.match(t, /\| 1 \| morgan/);
});
