// Round 9, kit texts: guards for the pipeline exits, the templates and the skill references.
// Each test locks the rule (which command, which option, which order), not the whole sentence.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { ROOT } from "./helpers.js";

const LANGS = ["en", "pt-BR"];
const raw = (...rel) => fs.readFileSync(path.join(ROOT, "kit", ...rel), "utf8");
const flat = (text) => text.replace(/\s+/g, " ");
const cmd = (name) => raw("commands", `redevkit-${name}`, "SKILL.md");
const phase = (name) => raw("phases", `redevkit-${name}`, "SKILL.md");
const skill = (...rel) => raw("skills", ...rel);
/** The text from `start` up to `end` (exclusive; the end of the file without it), on one line. */
const between = (text, start, end) => {
  const from = text.indexOf(start);
  assert.notEqual(from, -1, `not found: ${start}`);
  const to = end ? text.indexOf(end, from + start.length) : text.length;
  assert.notEqual(to, -1, `not found after "${start}": ${end}`);
  return flat(text.slice(from, to));
};
/** The bullet of a Markdown list that starts with `start`, up to the next bullet of the same level. */
const bullet = (text, start) => {
  const from = text.indexOf(`\n${start}`);
  assert.notEqual(from, -1, `not found: ${start}`);
  const rest = text.slice(from + 1);
  const end = rest.slice(1).search(/\n(- |\n)/);
  return flat(end < 0 ? rest : rest.slice(0, end + 1));
};
const LOOPS = raw("commands", "redevkit-test", "references", "loops.md");

test("NV-PIP-1: a verify never sends its gaps to a feature that waits for approval while a listed one can take them", () => {
  const pre = between(cmd("verify"), "## Preconditions", "## Memory phase 1");
  const preRef = raw("commands", "redevkit-verify", "references", "preconditions.md");
  const rule = between(preRef, "- **The active feature waits for approval", "- **No active feature");
  assert.match(rule, /`- Plan approved: no`.*`pending`/);
  assert.match(rule, /`- Unverified:` lists a feature/);
  assert.match(rule, /make a listed feature active/);
  assert.match(rule, /`\{\{SKILL:redevkit-specify\}\}`/);
  // The G5 question of the feature that leaves comes first; the scope is read after the switch.
  assert.ok(pre.indexOf("G5 not pending") < pre.indexOf("waits for approval"), "G5 first");
  assert.ok(pre.indexOf("waits for approval") < pre.indexOf("Features in scope"), "then the scope");
  // The other side: nothing listed and nothing approved still stops.
  assert.match(flat(preRef), /With `- Unverified: none`, stop/);
  // The definition of the list says the same.
  assert.match(between(LOOPS, "### Unverified", "## G5"), /waits for approval receives none.*makes a listed feature active first/);
});

test("NV-PIP-1: a feature made active again keeps the approval it had, or the create would refuse it too", () => {
  const rule = between(phase("specify"), "- **It belongs to one feature", "- **A change the user has not approved");
  assert.match(rule, /made active again with nothing waiting/);
  assert.match(rule, /`- Plan approved:`.*date/);
  assert.match(between(cmd("create"), "## Preconditions", "## Memory phase 1"), /`- Plan approved: <date>`/);
});

test("NV-PIP-1: with no other feature to take the gaps, the handoff goes to the approval, not to a create that refuses", () => {
  const handoff = between(cmd("verify"), "## Handoff");
  assert.match(handoff, /still waits for approval.*first.*approves or discards.*`--auto` stops there/);
});

test("NV-PIP-1: regenerating tasks.md never drops what a verify appended for another feature", () => {
  const rule = between(phase("tasks"), "## Existing tasks.md", "{{ASK}}");
  assert.match(rule, /`## Phase N: Convergence` heading .*always stays/);
  assert.match(rule, /tasks under it that (cite|carry)[^.]*another feature/);
});

test("NV-PIP-2: the user can discard a pending change, and what was approved before comes back", () => {
  const rule = between(phase("specify"), "- **Discarding what waits", "- **What waits is not approved intent.**");
  assert.match(rule, /only the user/i);
  assert.match(rule, /`pending: enhance`.*no `\[X\]` task/);
  assert.match(rule, /`pending: plan`.*git/);
  assert.match(rule, /`status: approved`.*`pending`.*`- Plan approved:`/);
  assert.match(rule, /`changelog\.md`/);
  // A feature that never had an approval has nothing to go back to.
  assert.match(rule, /never approved before.*abandoned/);
  // Work done after the approval survives the restore.
  assert.match(rule, /keep[^.]*`\[X\]`/);
  assert.match(between(cmd("enhance"), "### 4. Approve", "### 5."), /approve \(Recommended\), request changes or discard/);
  assert.match(between(cmd("plan"), "### 8. Plan approval", "## Gates"), /discard/);
  // The task contract knows the one case in which tasks leave the file.
  assert.match(between(raw("phases", "redevkit-tasks", "references", "task-format.md"), "## Parsing rules"), /delete existing tasks.*discard/);
});

test("NV-PIP-3: the status sends a bug that did not reproduce to the command that runs the suite again", () => {
  const rows = cmd("status").split("\n").filter((l) => /^\| .*\*\*Outcome\*\*/.test(l));
  assert.equal(rows.length, 1);
  assert.match(rows[0], /`undetermined`/);
  assert.match(rows[0], /`\{\{CMD:redevkit-verify\}\}` when the run's Scope is `global`, otherwise `\{\{CMD:redevkit-test\}\}`/);
  // It must win over the rows that would send the same run back to the debug.
  const table = cmd("status").slice(cmd("status").indexOf("| Fact | Next |"));
  assert.ok(table.indexOf("**Outcome**") < table.indexOf("| Latest verify is `failed`"));
  assert.ok(table.indexOf("**Outcome**") < table.indexOf("`product-defect` → `{{CMD:redevkit-debug}}`"));
});

test("NV-PIP-4: the re-audit handoff covers the approved FIX_WITH_APPROVAL findings, as its step does", () => {
  const line = bullet(cmd("post-quantum").slice(cmd("post-quantum").indexOf("## Handoff")), "- Re-audit with");
  assert.match(line, /new `FIX`[^→]*approved `FIX_WITH_APPROVAL`[^→]*→ `\{\{CMD:redevkit-enhance\}\}`/);
});

test("NV-PIP-5: every text that says who creates DESIGN.md names the plan and the enhance", () => {
  const texts = {
    persona: between(raw("personas", "frontend-specialist.md"), "3. If DESIGN.md is missing", "4. Precedence"),
    create: between(cmd("create"), "- UI tasks: `DESIGN.md`", "## Memory phase 1"),
    "design-spec": between(skill("design-spec", "SKILL.md"), "## When to produce", "## 1."),
    "frontend-design": between(skill("frontend-design", "SKILL.md"), "## DESIGN.md First", "- Build strictly"),
    tasks: flat(phase("tasks").split("\n").find((l) => l.startsWith("| `DESIGN.md`"))),
  };
  for (const [name, text] of Object.entries(texts)) {
    assert.match(text, /plan/, name);
    assert.match(text, /enhance/i, name);
  }
});

test("NV-PT-1: the motion tokens of the template are the ones the design-spec skill recommends", () => {
  const names = skill("design-spec", "SKILL.md").match(/\*\*Motion:\*\* `([^`]+)`/)[1].split(" ");
  for (const lang of LANGS) {
    const md = raw("templates", lang, "design.md");
    const yaml = md.match(/^motion:\n((?: {2}.+\n)+)/m)[1];
    const tokens = [...yaml.matchAll(/^ {2}([\w-]+): \{ duration: "\[(\w+)\]", timingFunction: "\[(.+)\]" \}$/gm)];
    assert.deepEqual(tokens.map((t) => t[1]), names, lang);
    // The table repeats the YAML, value by value.
    const table = [...md.matchAll(/^\| `motion\.([\w-]+)` \| \[(\w+)\] \| \[(.+?)\] \|/gm)];
    assert.deepEqual(table.map((t) => t.slice(1, 4)), tokens.map((t) => t.slice(1, 4)), lang);
  }
});

test("NV-APP-1/2/3: the scaffolding commands ask nothing, so they run without a terminal", () => {
  const ref = (name) => skill("app-builder", "references", `template-${name}.md`);
  const nuxt = ref("nuxt-app").match(/npm create nuxt@.*/)[0];
  // create-nuxt 4.2.0 exits with 2 without any of these in a shell with no TTY.
  for (const flag of [/ -- /, /--template minimal\b/, /--packageManager npm\b/, /--no-gitInit\b/, /--no-install\b/]) assert.match(nuxt, flag);
  for (const name of ["nextjs-saas", "nextjs-fullstack"]) {
    // Only the commands of the code blocks, not the prose that names the command.
    const runs = ref(name).split("\n").filter((l) => /^\s*npx auth@<version> generate/.test(l));
    assert.equal(runs.length, 1, name);
    assert.match(runs[0], /generate --yes\b/, name);
  }
  const astro = ref("astro-static");
  assert.match(astro.match(/npm create astro@[^`]*/)[0], / -- .*--template minimal\b.*--no-install --no-git\b/);
  const adds = [...astro.matchAll(/astro add [^`]*/g)];
  assert.equal(adds.length, 2);
  for (const [add] of adds) assert.match(add, /--yes\b/);
});

test("NV-APP-5: no template says that the Better Auth CLI ignores the @/ alias", () => {
  for (const name of ["nextjs-saas", "nextjs-fullstack"]) {
    const line = skill("app-builder", "references", `template-${name}.md`).split("\n").find((l) => l.includes("generated/prisma/client\""));
    assert.ok(line, name);
    assert.doesNotMatch(line, /@\//, name);
  }
});

test("NV-MOB-1: the Flutter integration_test counts as an E2E option on a physical iPhone", () => {
  const md = skill("mobile-design", "references", "mobile-testing.md");
  const lines = md.split("\n");
  assert.match(lines.find((l) => l.includes("├── integration_test (Flutter)")), /physical iPhone/);
  assert.match(lines.find((l) => l.startsWith("| **integration_test**")), /physical iPhone/);
  const smoke = lines.filter((l) => /smoke test on a real iPhone/.test(l));
  assert.equal(smoke.length, 2);
  for (const l of smoke) assert.match(l, /integration_test.*Appium/);
  // The tools that do not run there keep saying so.
  for (const tool of ["Detox", "Maestro"]) assert.match(lines.find((l) => l.startsWith(`| **${tool}**`)), /no physical iPhone/);
});

test("NV-WEB-3: accent-color follows the scheme of the page, which may be a single one", () => {
  const line = between(skill("frontend-architecture", "references", "form-controls.md"), "## accent-color", "- Limited");
  assert.match(line, /`color-scheme`/);
  assert.doesNotMatch(line, /`color-scheme: light dark`/);
});

test("NV-WEB-4: tailwind-patterns lists the same bundler integrations as frontend-design", () => {
  const row = skill("tailwind-patterns", "SKILL.md").split("\n").find((l) => l.startsWith("| `tailwindcss` as the PostCSS plugin"));
  const foundations = skill("frontend-design", "references", "foundations.md");
  for (const pkg of new Set(foundations.match(/@tailwindcss\/(?:turbopack|vite|postcss)/g))) assert.ok(row.includes(pkg), pkg);
  assert.ok(row.includes("@tailwindcss/turbopack"));
});

/**
 * Runs the deep link config and the loadState() of the navigation example the way the app does: the
 * effect reads first, then the container mounts and reads again. `notification` is handed over once,
 * as Firebase does. Returns the restored state and the URL each reader got.
 */
const coldStart = async ({ systemUrl = null, notification = null, saved = null }) => {
  const md = skill("mobile-design", "references", "mobile-navigation.md");
  const code = md.slice(md.indexOf("// React Navigation - State Persistence"));
  const config = code.match(/^const readInitialURL[\s\S]*?^const linking = \{[\s\S]*?^\};/m);
  const load = code.match(/const loadState = (async \(\) => \{[\s\S]*?\n {2}\});/);
  assert.ok(config && load, "the example has the config and loadState");
  let pending = notification;
  let reads = 0;
  const once = async () => {
    reads++;
    const message = pending;
    pending = null;
    return message;
  };
  const seen = { state: undefined };
  const body = `const prefixes = [], config = {}, screens = {};\n${config[0]}\nreturn { linking, loadState: ${load[1]} };`;
  const app = new Function("AsyncStorage", "Linking", "getMessaging", "getInitialNotification", "onNotificationOpenedApp", "setInitialState", "setIsReady", body)(
    { getItem: async () => saved },
    { getInitialURL: async () => systemUrl, addEventListener: () => ({ remove() {} }) },
    () => ({}), once, () => () => {},
    (s) => { seen.state = s; }, () => {});
  await app.loadState();
  return { ...seen, container: await app.linking.getInitialURL(), reads };
};

test("B:SKM-01: a notification handed over once still opens its route, and the saved state stays out", async () => {
  const saved = JSON.stringify({ routes: [{ name: "Old" }] });
  const notification = { data: { url: "myapp://chat/7" } };
  assert.deepEqual(await coldStart({ notification, saved }), { state: undefined, container: "myapp://chat/7", reads: 1 });
  // The neighbors: a system link, and a plain start that restores the state.
  const link = await coldStart({ systemUrl: "myapp://product/1", saved });
  assert.deepEqual([link.state, link.container], [undefined, "myapp://product/1"]);
  const plain = await coldStart({ saved });
  assert.deepEqual(plain.state, JSON.parse(saved));
  assert.equal(plain.container ?? null, null);
  // A notification without a URL opens nothing special.
  assert.deepEqual((await coldStart({ notification: { data: {} }, saved })).state, JSON.parse(saved));
});

test("A:SK1-39: the native driver limit on layout properties names the React Native version that lifted it", () => {
  const rule = between(skill("mobile-design", "references", "mobile-performance.md"), "// Native driver supports non-layout", "```");
  assert.match(rule, /width, height/);
  assert.match(rule, /0\.89\+?[^/]*(supported|on by default)/);
  assert.match(rule, /(older|before)[^/]*`useNativeDriver: false`/i);
  assert.match(rule, /recalculate layout/);
  assert.doesNotMatch(rule, /Does NOT support layout properties/);
});
