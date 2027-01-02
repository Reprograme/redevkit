// The subagent limit of the session: one definition, asked by seven commands, obeyed by every one that delegates.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { parseFrontmatter } from "../src/core/frontmatter.js";
import { KIT_ROOT, LANGS, renderAgentsBlock, renderAll } from "../src/core/render.js";
import { NAMES, unsafeYamlValues } from "../src/core/validate.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const flatten = (text) => text.replace(/\s+/g, " ");
const flat = (rel) => flatten(raw(rel));
const command = (name) => `commands/${name}/SKILL.md`;

const ASKING = ["new", "plan", "create", "enhance", "test", "debug", "verify"].map((n) => `redevkit-${n}`);
const RULE = "phases/redevkit-orchestrate/references/session-limit.md";
const POINTER = "`{{SKILLDIR:redevkit-orchestrate}}/references/session-limit.md`";

test("the seven commands that ask, and only they, take --max-subagents and settle the limit before step 1", () => {
  for (const name of NAMES.command) {
    const text = raw(command(name));
    const hint = parseFrontmatter(text).data["argument-hint"] ?? "";
    assert.equal(hint.includes("[--max-subagents <n>]"), ASKING.includes(name), `${name}: ${hint}`);
    assert.deepEqual(unsafeYamlValues(text), [], name);
    if (!ASKING.includes(name)) {
      assert.ok(!text.includes("--max-subagents") && !text.includes("references/session-limit.md"), name);
      continue;
    }
    const recall = text.split("## Memory phase 1")[1].split("## Questions")[0];
    assert.equal(text.split(POINTER).length, 2, `${name}: one pointer to the rule`);
    assert.ok(recall.includes(POINTER), `${name}: the pointer is between the recall and the questions`);
    const hook = flatten(recall.slice(recall.indexOf("No session subagent limit yet")));
    assert.match(hook, /^No session subagent limit yet, or a new one in the input: /, name);
    assert.match(hook, /and settle it before step 1, also in `--auto`\./, name);
    // The first run of `new` has no recall message to join.
    assert.equal(hook.includes("in that same message"), name !== "redevkit-new", name);
    assert.ok(text.indexOf("## Preconditions") < text.indexOf(POINTER) && text.indexOf(POINTER) < text.indexOf("## Steps"), name);
  }
});

test("session-limit.md: who decides, in order; the question; how the limit applies", () => {
  const text = raw(RULE);
  const rendered = (targets) => renderAll({ targets, lang: "en" }).perTarget[targets.at(-1)].get(`${targets[0] === "claude" ? ".claude" : ".agents"}/skills/redevkit-orchestrate/references/session-limit.md`);
  for (const targets of [["claude"], ["codex"], ["antigravity"], ["codex", "antigravity"]]) {
    const { length } = [...rendered(targets)];
    assert.ok(length <= 3000, `${targets}: session-limit.md has ${length} characters: every session reads it (max 3000)`);
  }
  const settle = text.split("## Settle it")[1].split("## The question")[0];
  const order = [...settle.matchAll(/^(\d)\. \*\*(.+?)\*\*/gm)].map((m) => `${m[1]} ${m[2]}`);
  assert.deepEqual(order, ["1 The input sets it", "2 This session already has a limit:", "3 The user can answer", "4 Nobody can answer"]);
  assert.match(settle, /The first line that applies wins/);
  assert.match(rendered(["claude"]), /4\. \*\*Nobody can answer\*\* \(`claude -p`, `codex exec`\): use 3\./);
  assert.match(rendered(["antigravity"]), /4\. \*\*Nobody can answer\*\* \(`agy -p`\): use 3\./);
  const rules = flatten(settle);
  assert.match(rules, /as `--max-subagents <n>` or in words about subagents: use it, ask nothing\./);
  assert.match(rules, /\*\*This session already has a limit:\*\* keep it, ask nothing\./);
  assert.match(rules, /\*\*The user can answer\*\*, also in `--auto`: ask the question below\. No recommendation answers it for them\./);
  assert.match(rules, /Only a whole number from 1 is valid; say so in one line when it is not\. A wrong flag counts as no flag; a wrong answer is asked once more, and then it is 3\./);
  assert.match(rules, /A lower limit in the constitution wins: it replaces the options above it, and when it is 1 ask nothing\./);

  const question = text.split("## The question")[1].split("## Apply it")[0];
  assert.deepEqual([...question.matchAll(/^- \*\*(.+?):\*\*/gm)].map((m) => m[1]), ["Up to 3 (Recommended)", "1 at a time", "Up to 6"]);
  // "More at once" came out as "Mais de uma vez" ("more than one time") in three of five sessions.
  assert.match(question, /^> How many subagents may work at the same time in this session\? More subagents are faster and use your$/m);
  assert.doesNotMatch(question, /more at once/i);
  assert.match(flatten(question), /it does not count toward the 5 questions of the command/);
  assert.match(flatten(question), /Never promise a cost, a time or that the usage limit will be enough: you cannot read it\./);
  assert.match(question, /`🤖 Subagents: up to N at once in this session\.`/);

  const apply = flatten(text.split("## Apply it")[1]);
  assert.match(apply, /It caps subagents, over every "in parallel" and "in one message" of the kit\. Other tool calls still go together\./);
  assert.match(apply, /Count each subagent that started and has not returned, in the background and continued ones too\./);
  assert.match(apply, /same tasks, personas, tests and gates, and no task moves inline because of it/);
  assert.match(apply, /With 1: no parallel batch, no tests of the next story ahead, one brief for the planner\./);
  assert.match(apply, /In an `--auto` chain, pass `--max-subagents N` to the next command\./);
  assert.match(apply, /Start another only while the count is below N; the rest waits\./);
  assert.match(apply, /Never start one to fill N\./);
  assert.match(apply, /When the runtime refuses one while others run, wait for one to return\./);
  assert.match(apply, /When the user asks to stop, start nothing new, let the running ones return/);
  assert.match(apply, /If it was lost, this comes before "Settle it": in an `--auto` chain, or with nobody to answer, use 1; otherwise ask again\./);
  assert.match(apply, /Never write them to memory or to an artifact/);
});

test("the budget of the orchestrator is the limit of the session, and whoever delegates obeys it", () => {
  const orchestrate = raw("phases/redevkit-orchestrate/SKILL.md");
  assert.match(orchestrate, /^\| Subagents running at once \| The limit of this session \(\[session-limit\]\(references\/session-limit\.md\)\); 3 when it has none \|$/m);
  assert.doesNotMatch(orchestrate, /^\| Subagents running at once \| 3 \|$/m);
  assert.match(flatten(orchestrate), /theirs win, but never above the session's number of subagents at once\. A session limit you no longer know after a compaction is not "none": read that file again\./);
  assert.match(flatten(orchestrate), /At most the budgeted number of subagents at once, the tests written ahead included; split larger batches\./);
  assert.match(flat("commands/redevkit-plan/references/plan-stage.md"), /when the subagent limit of the session is 1/);
  // These two never ask: a limit that the session already has holds for them too.
  assert.match(flat(command("redevkit-post-quantum")), /at most 3 subagents at once, depth 1, or the lower limit of the session/);
  assert.match(flat(command("redevkit-brainstorm")), /one after the other when the subagent limit of the session is 1/);
});

test("both targets render the rule whole, and only Claude Code names its usage command", () => {
  const { perTarget } = renderAll({ targets: ["claude", "codex"], lang: "en" });
  for (const [target, dir] of [["claude", ".claude/skills"], ["codex", ".agents/skills"]]) {
    const text = perTarget[target].get(`${dir}/redevkit-orchestrate/references/session-limit.md`);
    assert.ok(text, `${target}: not rendered`);
    assert.doesNotMatch(text, /\{\{/, target);
    assert.equal(text.includes("`/usage`"), target === "claude", target);
    for (const name of ASKING) {
      assert.ok(perTarget[target].get(`${dir}/${name}/SKILL.md`).includes(`\`${dir}/redevkit-orchestrate/references/session-limit.md\``), `${target}: ${name}`);
    }
  }
});

test("the block that every session loads says that the fixed lines of the kit follow the user's language", () => {
  for (const lang of LANGS) for (const targets of [["claude"], ["codex"], ["claude", "codex"]]) {
    assert.match(flatten(renderAgentsBlock({ targets, lang })), /Answer the user, fixed lines \(`📖 …`\) included, in their language\./);
  }
});
