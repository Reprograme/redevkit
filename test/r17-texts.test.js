// Release 3.0.0: what the kit says to Antigravity, alone and in the file it shares with Codex.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { listFiles } from "../src/core/fsutil.js";
import { KIT_ROOT, LANGS, renderAgentsBlock, renderAll } from "../src/core/render.js";
import { TARGET_SETS, validateAgentsBlock } from "../src/core/validate.js";

const flat = (text) => text.replace(/\s+/g, " ");
/** What `reader` reads of the skills and personas with these targets installed. */
const files = (targets, reader = targets[0]) => renderAll({ targets, lang: "en" }).perTarget[reader];
const LIMIT = ".agents/skills/redevkit-orchestrate/references/session-limit.md";

test("r17: deploy and post-quantum open with the stop instruction on Antigravity, and only there", () => {
  for (const name of ["redevkit-deploy", "redevkit-post-quantum"]) {
    const rel = `.agents/skills/${name}/SKILL.md`;
    const opening = (text) => flat(text.split(`\n# ${name}\n`)[1].trim().split("\n\n")[0]);
    for (const targets of [["antigravity"], ["codex", "antigravity"]]) {
      const first = opening(files(targets, "antigravity").get(rel));
      assert.match(first, /^\*\*On Antigravity, before anything else:\*\* no setting stops the model from activating this skill\./, `${targets}: ${name}`);
      assert.ok(first.includes(`Unless the message you are answering is the user starting \`/${name}\`, stop now: run nothing, change nothing`), `${targets}: ${name}`);
    }
    for (const [target, dir] of [["claude", ".claude"], ["codex", ".agents"]]) {
      const text = files([target]).get(`${dir}/skills/${name}/SKILL.md`);
      assert.doesNotMatch(text, /Antigravity/, `${target}: ${name}`);
      assert.match(opening(text), /^\*\*Input:\*\*/, `${target}: ${name}`);
    }
    assert.doesNotMatch(files(["claude", "codex", "antigravity"]).get(`.claude/skills/${name}/SKILL.md`), /Antigravity/, name);
  }
});

test("r17: in a shared file every Antigravity block says which runtime it is for", () => {
  // Codex reads the same text: the block, or the `both` block right before it, has to name Antigravity.
  const NAMED = /Antigravity|\bagy\b|invoke_subagent/;
  const BLOCK = /(\{\{#both\}\}(?:(?!\{\{\/both\}\})[\s\S])*\{\{\/both\}\}\s*)?\{\{#antigravity\}\}([\s\S]*?)\{\{\/antigravity\}\}/g;
  let blocks = 0;
  for (const rel of listFiles(KIT_ROOT)) {
    if (!rel.endsWith(".md")) continue;
    for (const [, before = "", inner] of fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").matchAll(BLOCK)) {
      blocks += 1;
      assert.ok(NAMED.test(inner) || NAMED.test(before), `${rel}: ${flat(inner)}`);
    }
  }
  assert.ok(blocks > 10, `${blocks} blocks found`);
});

test("r17: a shared file labels the Codex form and the Antigravity form", () => {
  const shared = files(["codex", "antigravity"]);
  const text = (rel) => flat(shared.get(`.agents/skills/${rel}`));
  assert.match(text("redevkit-orchestrate/SKILL.md"), /Delegation to a persona: on Codex, `spawn_agent` with .* one task at a time\. On Antigravity, `invoke_subagent` with `TypeName`/);
  assert.match(text("batch-operations/SKILL.md"), /On Codex: Each group goes to a subagent with `spawn_agent`.* On Antigravity: Each group goes to a subagent with `invoke_subagent`/);
  // `/compact` and `/new` exist in both, so that text has no label.
  assert.match(text("context-compression/SKILL.md"), /`\/compact` summarizes the conversation so far\. For unrelated work, `\/new`\./);

  const alone = files(["antigravity"]);
  for (const rel of ["redevkit-orchestrate/SKILL.md", "batch-operations/SKILL.md", "context-compression/SKILL.md"]) {
    assert.doesNotMatch(alone.get(`.agents/skills/${rel}`), /On Codex/, rel);
  }
});

test("r17: Antigravity alone reads no Codex tool, and Codex alone no Antigravity one", () => {
  // These describe another runtime's configuration or list the agent folders of a project.
  const CODEX_FOLDER = /(?:code-state|configure-mcp|installation)\.md$|(?:code-review-graph|skillify)\/SKILL\.md$/;
  const both = renderAll({ targets: ["antigravity"], lang: "en" }).perTarget.antigravity;
  for (const [rel, content] of both) {
    const text = String(content);
    assert.doesNotMatch(text, /spawn_agent|request_user_input|codex exec/, rel);
    if (!CODEX_FOLDER.test(rel)) assert.doesNotMatch(text, /\.codex\//, rel);
  }
  assert.doesNotMatch(renderAgentsBlock({ targets: ["antigravity"], lang: "en" }), /spawn_agent|request_user_input|codex exec|\.codex\//);

  const ONLY_ANTIGRAVITY = /antigravity|gemini|\bagy\b|run_command|invoke_subagent|ask_question|manage_task|search_web|TypeName|disable-slash-command|\.agents\/agents\//i;
  for (const [rel, content] of files(["codex"])) assert.doesNotMatch(String(content), ONLY_ANTIGRAVITY, rel);
  assert.doesNotMatch(renderAgentsBlock({ targets: ["codex"], lang: "en" }), ONLY_ANTIGRAVITY);
});

test("r17: the AGENTS.md block says how each installed target invokes the commands, within its limits", () => {
  const INVOKE = {
    claude: "In Claude Code invoke them as `/redevkit-<name>`.",
    codex: "In Codex invoke them as `$redevkit-<name>`.",
    antigravity: "In Antigravity: `/redevkit-<name>`.",
  };
  for (const lang of LANGS) {
    for (const targets of TARGET_SETS) {
      const block = renderAgentsBlock({ targets, lang });
      const section = block.split("\n## Commands\n")[1].split("| Command |")[0];
      assert.deepEqual(section.trim().split("\n"), targets.map((t) => INVOKE[t]), `${lang} ${targets}`);
      assert.deepEqual(validateAgentsBlock(block, { targets }).issues, [], `${lang} ${targets}`);
    }
  }
});

test("r17: the subagent limit of the session on Antigravity", () => {
  const nobody = (text) => /\*\*Nobody can answer\*\* \((.*?)\): use 3\./.exec(text)[1];
  assert.equal(nobody(files(["antigravity"]).get(LIMIT)), "`agy -p`");
  assert.equal(nobody(files(["codex", "antigravity"], "antigravity").get(LIMIT)), "`claude -p`, `codex exec`, `agy -p`");
  assert.equal(nobody(files(["codex"]).get(LIMIT)), "`claude -p`, `codex exec`");
  assert.equal(nobody(files(["claude"]).get(LIMIT.replace(".agents", ".claude"))), "`claude -p`, `codex exec`");

  const count = /Start another only while the count is below N; the rest waits\. - On Antigravity only this count caps them\./;
  for (const targets of [["antigravity"], ["codex", "antigravity"]]) {
    const text = flat(files(targets, "antigravity").get(LIMIT));
    assert.match(text, count, String(targets));
    assert.match(text, /Count each subagent that started and has not returned/, String(targets));
    // Every session reads it: the same ceiling as for the other targets.
    const { length } = [...files(targets, "antigravity").get(LIMIT)];
    assert.ok(length <= 3000, `${targets}: ${length} characters`);
  }
  assert.doesNotMatch(files(["codex"]).get(LIMIT), /Antigravity/);
});
