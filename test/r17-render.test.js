// Release 3.0.0: the Antigravity target, and the one file per skill it shares with Codex.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { ANTIGRAVITY_LIMIT, measureCatalog } from "../src/core/catalog-budget.js";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { isKitPath, KNOWN_TARGETS, manifestFieldError } from "../src/core/manifest.js";
import { applyConditionals, applyPlaceholders, blockNames, loadKit, renderAgentsBlock, renderAll, renderTarget, TARGET_IDS, TARGETS } from "../src/core/render.js";
import { combine } from "../src/core/targets/agents-shared.js";
import * as antigravity from "../src/core/targets/antigravity.js";
import * as codex from "../src/core/targets/codex.js";
import { TARGET_SETS, validateAgentsBlock, validateRendered, validateSource } from "../src/core/validate.js";
import { FIXTURE_KIT, ROOT } from "./helpers.js";

const ctx = { lang: "en", version: "1.2.3" };
const fixture = () => loadKit(FIXTURE_KIT);
const render = (targets, kit = fixture()) => renderAll({ targets, lang: "en", version: "1.2.3", kitRoot: FIXTURE_KIT, kit });
const errors = (issues) => issues.filter((i) => i.level === "error").map((i) => `${i.file}: ${i.message}`);
const snapshot = (name, text) => {
  const file = path.join(ROOT, "test", "__snapshots__", `${name}.snap`);
  if (process.env.UPDATE_SNAPSHOTS === "1") fs.writeFileSync(file, text);
  assert.ok(fs.existsSync(file), `snapshot ${name} does not exist: create it with UPDATE_SNAPSHOTS=1 and review it`);
  assert.equal(text, fs.readFileSync(file, "utf8"), `snapshot ${name} changed (UPDATE_SNAPSHOTS=1 to accept)`);
};
const dump = (files, keys) => keys.map((k) => `=== ${k}\n${files.get(k)}`).join("\n");
const SKILL = ".agents/skills/redevkit-demo/SKILL.md";
const PHASE = ".agents/skills/redevkit-step/SKILL.md";
const AGENT = ".agents/agents/helper.md";

test("r17: a command, a phase and a persona for Antigravity, alone and with Codex", () => {
  snapshot("fixture-antigravity", dump(renderTarget(fixture(), "antigravity", ctx), [SKILL, PHASE, AGENT]));
  snapshot("fixture-codex-antigravity", dump(render(["codex", "antigravity"]).files, [SKILL, PHASE, AGENT]));
});

test("r17: Antigravity alone has its skills and agents, and nothing of the other targets", () => {
  const files = renderTarget(fixture(), "antigravity", ctx);
  for (const rel of files.keys()) assert.match(rel, /^\.agents\/(?:skills\/[^/]+\/(?:SKILL\.md|references\/[^/]+\.md)|agents\/[^/]+\.md)$/);
  const cmd = parseFrontmatter(files.get(SKILL));
  assert.deepEqual(Object.keys(cmd.data), ["name", "description"]);
  assert.match(cmd.body, /`\/redevkit-deploy`/);
  assert.match(cmd.body, /`invoke_subagent` \(`TypeName: "helper"`\)/);
  assert.match(cmd.body, /`ask_question`/);
  assert.doesNotMatch(cmd.body, /Codex|spawn_agent|request_user_input|Claude/);
  const phase = parseFrontmatter(files.get(PHASE)).data;
  assert.equal(phase["disable-slash-command"], true);
  assert.doesNotMatch(phase.description, /\[internal\]/);
  assert.deepEqual(errors(validateRendered(files, "antigravity").issues), []);
});

test("r17: a persona is a subagent with the Antigravity names of its tools; the orchestrator is not one", () => {
  const agent = (data) => parseFrontmatter(antigravity.personaFile({ name: "x", description: "d", ...data }, "\n\nBody")).data;
  assert.deepEqual(agent({ tools: "Read, Glob, Grep, Bash, WebFetch, WebSearch" }).tools, ["read_file", "run_command", "manage_task", "search_web"]);
  assert.deepEqual(agent({}).tools, ["read_file", "edit_file", "write_file", "run_command", "manage_task", "search_web"]);
  assert.equal(agent({}).subagent, true);
  assert.equal(agent({}).mainAgent, false);
  assert.equal(agent({ name: "orchestrator" }).subagent, false);
  for (const p of loadKit().personas) assert.ok(agent(p.data).tools.length > 0, p.file);
  const kit = fixture();
  kit.personas[0].data.tools = "Read, Telepathy";
  assert.ok(errors(validateSource(kit)).some((e) => e.includes('tool "Telepathy" has no Antigravity name')));
});

test("r17: with Codex and Antigravity a skill is one file with both forms, and the personas stay apart", () => {
  const { files, perTarget } = render(["codex", "antigravity"]);
  const cmd = parseFrontmatter(files.get(SKILL));
  assert.deepEqual(Object.keys(cmd.data), ["name", "description", "metadata"]);
  assert.match(cmd.body, /`\$redevkit-deploy` or `\/redevkit-deploy`/);
  assert.match(cmd.body, /on Codex, spawn the `helper` agent .*; on Antigravity, delegate to the `helper` subagent/);
  assert.match(cmd.body, /\*\*On Codex:\*\* to ask the user, if the `request_user_input`/);
  assert.match(cmd.body, /\*\*On Antigravity:\*\* to ask the user, if the `ask_question`/);
  assert.equal(cmd.body.match(/the request the user wrote alongside this skill invocation/g).length, 1);
  assert.equal(cmd.body.match(/Follow `[^`]+`(?: or)?/)[0], "Follow `.agents/skills/redevkit-step/SKILL.md`");
  const phase = parseFrontmatter(files.get(PHASE)).data;
  assert.match(phase.description, /^\[internal\] /);
  assert.equal(phase["disable-slash-command"], true);
  assert.ok(files.has(".agents/skills/redevkit-deploy/agents/openai.yaml"));
  assert.ok(files.has(".codex/agents/helper.toml") && files.has(AGENT));
  assert.match(files.get(AGENT), /\/redevkit-demo/);
  assert.doesNotMatch(files.get(AGENT), /\$redevkit/);
  assert.match(files.get(".codex/agents/helper.toml"), /\$redevkit-demo/);
  assert.ok(!perTarget.codex.has(AGENT) && !perTarget.antigravity.has(".codex/agents/helper.toml"));
  for (const t of ["codex", "antigravity"]) assert.deepEqual(errors(validateRendered(perTarget[t], t, { shared: true }).issues), [], t);
});

test("r17: the shared form repeats a whole code span, arguments included", () => {
  const shared = combine(codex, antigravity);
  const out = (text) => applyPlaceholders(text, shared, ctx);
  assert.equal(out("run `{{CMD:redevkit-create}} specs/NNN` now"), "run `$redevkit-create specs/NNN` or `/redevkit-create specs/NNN` now");
  assert.equal(out("`{{SKILLDIR:x}}/references/a.md`"), "`.agents/skills/x/references/a.md`");
  assert.equal(out("`{{PERSONA:x}}`"), "`.codex/agents/x.toml` or `.agents/agents/x.md`");
  // Inside the block of one target, only its own form.
  assert.equal(out("{{#codex}}`{{CMD:x}}`{{/codex}} {{#antigravity}}`{{CMD:x}}`{{/antigravity}} {{#agents}}`{{CMD:x}}`{{/agents}}"), "`$x` `/x` `$x` or `/x`");
  assert.doesNotMatch(out("{{#codex}}{{DELEGATE:x}}{{/codex}}"), /Antigravity|invoke_subagent/);
});

test("r17: blocks: each target, `agents` for either of the two, `both` only for the shared file", () => {
  const text = "{{#claude}}C{{/claude}}{{#codex}}X{{/codex}}{{#antigravity}}G{{/antigravity}}{{#agents}}a{{/agents}}{{#both}}b{{/both}}";
  const kept = (...ids) => applyConditionals(text, blockNames(ids));
  assert.equal(kept("claude"), "C");
  assert.equal(kept("codex"), "Xa");
  assert.equal(kept("antigravity"), "Ga");
  assert.equal(kept("codex", "antigravity"), "XGab");
  assert.equal(kept("claude", "codex", "antigravity"), "CXGab");
  for (const bad of ["{{#codex}}x", "x{{/codex}}", "{{#codex}}{{#both}}x{{/both}}{{/codex}}", "{{#codex}}x{{/claude}}", "{{#gpt}}x{{/gpt}}"]) {
    const kit = fixture();
    kit.skills[0].body += bad;
    assert.ok(errors(validateSource(kit)).some((e) => /unbalanced|unknown placeholder/.test(e)), bad);
  }
});

test("r17: the seven sets of targets leave no placeholder, in the files and in the AGENTS.md block", () => {
  assert.equal(TARGET_SETS.length, 7);
  assert.equal(new Set(TARGET_SETS.map(String)).size, 7);
  const kit = loadKit();
  for (const targets of TARGET_SETS) {
    const { files } = renderAll({ targets, lang: "en", kit });
    const names = { claude: ".claude/agents/debugger.md", codex: ".codex/agents/debugger.toml", antigravity: ".agents/agents/debugger.md" };
    for (const t of TARGET_IDS) assert.equal(files.has(names[t]), targets.includes(t), `${targets}: ${t}`);
    for (const [rel, content] of files) {
      if (!/\.(?:md|toml)$/.test(rel) || rel.startsWith(".redevkit/")) continue;
      assert.doesNotMatch(String(content), /\{\{\s*[A-Z#/]/, `${targets}: ${rel}`);
      assert.ok(isKitPath(rel), rel);
    }
    const block = renderAgentsBlock({ targets, lang: "en" });
    assert.deepEqual(errors(validateAgentsBlock(block, { targets }).issues), [], String(targets));
  }
});

test("r17: a change of targets changes the shared skills, and back gives the same bytes", () => {
  const alone = render(["codex"]).files.get(SKILL);
  const both = render(["codex", "antigravity"]).files.get(SKILL);
  assert.notEqual(alone, both);
  assert.notEqual(render(["antigravity"]).files.get(SKILL), both);
  assert.equal(render(["claude", "codex"]).files.get(SKILL), alone);
  assert.equal(render(["claude", "codex", "antigravity"]).files.get(SKILL), both);
});

test("r17: in a shared file a command or a persona is always inside a code span, which is repeated whole", () => {
  const kit = loadKit();
  const shared = renderAll({ targets: ["codex", "antigravity"], lang: "en", kit }).files;
  // Outside a span, or in a fence, the two forms would come out as $redevkit-x` or `/redevkit-x.
  const isBroken = (text) => {
    let fenced = false;
    const plain = text.replace(/^ *```[\s\S]*?^ *```.*$/gm, (fence) => {
      fenced ||= /\$redevkit-[^`\n]*` or `\//.test(fence);
      return "";
    });
    const closes = (part) => [...part.matchAll(/` or `/g)].every((m) => (part.slice(0, m.index).match(/`/g) ?? []).length % 2 === 1);
    return fenced || !plain.split(/\n\s*\n/).every(closes);
  };
  for (const bad of ["Run $redevkit-x` or `/redevkit-x now", "```text\n$redevkit-x` or `/redevkit-x\n```"]) assert.ok(isBroken(bad), bad);
  assert.ok(!isBroken("Run `$redevkit-x` or `/redevkit-x` now, `a` or `b`"));
  const broken = [...shared].filter(([rel, content]) => /^\.agents\/skills\/.*\.md$/.test(rel) && isBroken(String(content))).map(([rel]) => rel);
  assert.deepEqual(broken, []);
});

test("r17: the Antigravity terms are forbidden in what the other targets read, and only there", () => {
  const files = (rel, text) => new Map([[rel, `---\nname: a\ndescription: x\n---\n${text}\n`]]);
  const found = (rel, target, options) => validateRendered(files(rel, "Antigravity, GEMINI, run_command"), target, options).issues.filter((i) => i.message.startsWith("forbidden term")).length;
  assert.equal(found(".claude/skills/a/SKILL.md", "claude"), 3);
  assert.equal(found(".agents/skills/a/SKILL.md", "codex"), 3);
  assert.equal(found(".agents/skills/a/SKILL.md", "antigravity"), 0);
  assert.equal(found(".agents/skills/a/SKILL.md", "codex", { shared: true }), 0);
  assert.equal(found(".redevkit/templates/a.md", "antigravity"), 3, "a file every target reads");
  assert.ok(errors(validateRendered(files(".agents/skills/a/SKILL.md", "ViewCodeItem"), "antigravity").issues).some((e) => e.includes("ViewCodeItem")));
  assert.equal(validateAgentsBlock("Antigravity", { targets: ["claude", "codex"] }).issues.length, 1);
  assert.equal(validateAgentsBlock("Antigravity", { targets: ["antigravity"] }).issues.length, 0);
});

test("r17: the Antigravity catalog counts names, paths and descriptions of skills and agents in tokens", () => {
  const b = measureCatalog(renderTarget(loadKit(), "antigravity", ctx), "antigravity");
  assert.equal(b.count, 70 + 19);
  assert.ok(b.tokens > 1000 && b.withinSoftLimit, `${b.tokens} tokens`);
  // A name and a path weigh as much as a description: each one adds its size to the sum.
  const tokens = (rel, name, description) => measureCatalog(new Map([[rel, `---\nname: ${name}\ndescription: ${description}\n---\n`]]), "antigravity").tokens;
  const base = tokens(".agents/agents/a.md", "a", "b");
  assert.equal(tokens(".agents/agents/a.md", `a${"n".repeat(400)}`, "b"), base + 100);
  assert.equal(tokens(`.agents/agents/a${"p".repeat(400)}.md`, "a", "b"), base + 100);
  assert.equal(tokens(".agents/agents/a.md", "a", `b${"d".repeat(400)}`), base + 100);
  const big = new Map([[".agents/agents/a.md", `---\nname: a\ndescription: ${"x".repeat(ANTIGRAVITY_LIMIT * 4)}\n---\n`]]);
  assert.ok(errors(validateRendered(big, "antigravity", { kitRules: false }).issues).some((e) => /^catalog:antigravity: .*limit 20000/.test(e)));
  const half = new Map([[".agents/agents/a.md", `---\nname: a\ndescription: ${"x".repeat(ANTIGRAVITY_LIMIT * 2)}\n---\n`]]);
  assert.ok(validateRendered(half, "antigravity", { kitRules: false }).issues.some((i) => i.level === "warn" && i.file === "catalog:antigravity"));
});

test("r17: an agent file that Antigravity would not load is an error", () => {
  const check = (text) => errors(validateRendered(new Map([[".agents/agents/a.md", text]]), "antigravity", { kitRules: false }).issues).join("\n");
  assert.equal(check("---\nname: a\ndescription: b\nsubagent: true\n---\nx\n"), "");
  assert.match(check("no frontmatter\n"), /missing frontmatter/);
  assert.match(check("---\nname: a\n---\nx\n"), /name and description are required/);
  assert.match(check("---\nname: a\ndescription: b\nsubagent: maybe\n---\nx\n"), /subagent must be true or false/);
});

test("r17: the manifest knows the target and its files", () => {
  assert.deepEqual(KNOWN_TARGETS, TARGET_IDS);
  assert.deepEqual(Object.keys(TARGETS), TARGET_IDS);
  const data = (targets) => ({ version: "3.0.0", lang: "en", targets });
  assert.equal(manifestFieldError(data(["claude", "codex", "antigravity"])), null);
  assert.equal(manifestFieldError(data(["gemini"])), "targets");
  assert.ok(isKitPath(".agents/agents/debugger.md"));
  assert.ok(!isKitPath(".agents/rules/x.md"));
});
