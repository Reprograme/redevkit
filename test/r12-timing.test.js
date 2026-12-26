// The counters of e2e/timing.mjs that judge the token changes: cache written again, refused commands and
// the cost by token class. Everything here is synthetic: no agent is started, the report is only read.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { commandShapes, compactEvent, stepCounters, timingRecorder } from "../e2e/timing.mjs";
import { agentFreeEnv, ROOT } from "./helpers.js";

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r12-timing-")));
test.after(() => fs.promises.rm(BASE, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));

/** Stands for text of the run that a timing file must never hold. */
const SECRET = "sk-test-PLANTED-0123456789";
const PROJECT = "C:\\Users\\Some One\\Temp\\A-claude-1\\projeto";

const usage = (read, write, input = 1) => ({ input_tokens: input, cache_read_input_tokens: read, cache_creation_input_tokens: write, output_tokens: 1 });
const message = (id, parent, use, content = []) => ({ type: "assistant", parent_tool_use_id: parent, message: { id, content, usage: use } });
const bash = (id, command) => ({ type: "tool_use", id, name: "Bash", input: { command, description: SECRET } });
const denied = (id, name = "Bash") => ({ type: "system", subtype: "permission_denied", tool_name: name, tool_use_id: id, message: `${SECRET} requires approval` });
const init = { type: "system", subtype: "init", cwd: PROJECT };
const compacted = (events) => {
  const state = {};
  return events.map((e, i) => JSON.parse(JSON.stringify(compactEvent(JSON.stringify(e), i, state))));
};

const CACHE = [
  init,
  message("m1", null, usage(0, 50000)),
  message("a1", "agent_a", usage(0, 30000)),
  // The same request again, with the usage that counts: 0 read, 40,000 written.
  message("a1", "agent_a", usage(0, 40000)),
  message("b1", "agent_b", usage(0, 20000)),
  // Warm continuation of b: all of it read.
  message("b2", "agent_b", usage(20000, 1000)),
  // Expired continuation of a: 40,000 - 15,000 = 25,000 written again.
  message("a2", "agent_a", usage(15000, 26000)),
  // Duplicate of a2: still one event.
  message("a2", "agent_a", usage(15000, 26000)),
  // Exactly 5,000 short is not an event (41,000 cached, 36,000 read).
  message("a3", "agent_a", usage(36000, 100)),
  // A request without any token (a synthetic message) is no request.
  message("zero", "agent_a", usage(0, 0, 0)),
  message("a4", "agent_a", usage(36100, 100)),
  // The main session expired: 50,000 - 10,000.
  message("m2", null, usage(10000, 45000)),
];

test("cache written again: per agent, one request per message id, above 5,000, main apart", () => {
  const found = stepCounters(compacted(CACHE));
  assert.deepEqual(
    [found.sub_rewrites, found.sub_rewritten_tokens, found.main_rewrites, found.main_rewritten_tokens],
    [1, 25000, 1, 40000],
  );
});

test("shapes of a command: the fixed labels, and what only looks like them", () => {
  const shapes = (command) => commandShapes(command, PROJECT);
  const forward = PROJECT.replaceAll("\\", "/");
  for (const cd of [`cd "${forward}" && ls`, `cd "${PROJECT}" && ls`, `cd '${forward}/'; ls`, `  cd "/c${forward.slice(2)}"\nls`, `cd ${forward.replaceAll(" ", "\\ ")} && ls`, 'cd "$(pwd)" && ls']) {
    assert.deepEqual(shapes(cd), ["cd"], cd);
  }
  for (const loop of ['for f in *.md; do cat "$f"; done', 'ls | while read f\ndo echo "$f"; done', "echo a; until test -f x; do sleep 1; done", '  for i in 1 2; do echo $i; done']) {
    assert.deepEqual(shapes(loop), ["loop"], loop);
  }
  for (const brace of ["cat docs/{a,b}.md", "wc -l .redevkit/memory/{MEMORY,tech}.md; ls"]) assert.deepEqual(shapes(brace), ["brace"], brace);
  for (const pipe of ["npm test | tail; echo ${PIPESTATUS[0]}", 'npm test | tail; echo "exit=${PIPESTATUS[0]}"']) assert.deepEqual(shapes(pipe), ["pipestatus"], pipe);
  assert.deepEqual(shapes('npm run lint; echo "exit=$?"'), ["exit"]);
  assert.deepEqual(shapes("echo 'a $? b'"), []);
  assert.deepEqual(shapes(`cd "${forward}" && for f in a/{b,c}; do x | y; echo $PIPESTATUS; done`), ["cd", "loop", "brace", "pipestatus"]);
  for (const none of [
    "npm test",
    `cd "${forward}/specs" && ls`,
    "cd .redevkit && ls",
    `ls && cd "${forward}"`,
    "echo ${HOME} ${A:-b,c}",
    'echo "{a,b} for x; do it"',
    "grep -E 'x{1,3}' file # for PIPESTATUS; do",
    "node -e \"for (const a of [1]) { do {} while (0) }\"",
    "python - <<'EOF'\nfor line in lines:\n    print({a,b}); do = 'PIPESTATUS'\nEOF",
  ]) {
    assert.deepEqual(shapes(none), [], none);
  }
});

const REFUSALS = [
  init,
  message("r1", null, usage(55000, 100), [
    bash("t_cd", `cd "${PROJECT}" && echo ${SECRET}`),
    bash("t_loop", `for f in ${SECRET}; do cat "$f"; done`),
    bash("t_brace", `cat ${SECRET}/{a,b}`),
    bash("t_pipe", `${SECRET} | tail; echo \${PIPESTATUS[0]}`),
    bash("t_plain", `curl ${SECRET}`),
    // Has a shape and was not refused: not counted.
    bash("t_ran", `cat ${SECRET}/{c,d}`),
    { type: "tool_use", id: "t_web", name: "WebFetch", input: { url: SECRET } },
  ]),
  ...["t_cd", "t_loop", "t_brace", "t_pipe", "t_plain"].map((id) => denied(id)),
  denied("t_web", "WebFetch"),
];

test("refused commands: all tools counted, the shapes of the refused ones, no text of the run", () => {
  const events = compacted(REFUSALS);
  const found = stepCounters(events);
  assert.deepEqual([found.refused, found.refused_cd, found.refused_loop, found.refused_brace, found.refused_pipestatus], [6, 1, 1, 1, 1]);
  const text = JSON.stringify(events);
  for (const leak of [SECRET, "PLANTED", "curl", "approval", "projeto", "cat "]) assert.ok(!text.includes(leak), `${leak} leaked`);
  // A transcript without a refusal measures zero; an older timing file of the same run does not know.
  const clean = compacted([init, message("m1", null, usage(0, 100))]);
  assert.equal(stepCounters(clean, { transcript: true }).refused, 0);
  assert.equal(stepCounters(clean).refused, "not measured");
});

const model = (input, output, read, w5, w1, cost) => ({
  inputTokens: input, outputTokens: output, cacheReadInputTokens: read, cacheCreationInputTokens: w5 + w1,
  cacheCreationEphemeral5mInputTokens: w5, cacheCreationEphemeral1hInputTokens: w1, costUSD: cost,
});
/** At US$ 4 per million input tokens: input 4, output 10, cache read 2, cache write 5 + 8 = US$ 29. */
const OPUS = model(1e6, 5e5, 1e7, 1e6, 1e6, 29);
const result = (modelUsage, cost, denials = []) => ({ type: "result", num_turns: 1, total_cost_usd: cost, modelUsage, permission_denials: denials });
const shares = (c) => [c.share_cache_write, c.share_output, c.share_cache_read, c.share_input];

test("cost by token class: shares from the result, 'not measured' when the ratios do not give the cost", () => {
  const of = (modelUsage, cost) => stepCounters(compacted([message("m", null, usage(0, 1)), result(modelUsage, cost)]));
  assert.deepEqual(shares(of({ "claude-opus-5-6": OPUS }, 29)), [13 / 29, 10 / 29, 2 / 29, 4 / 29]);
  assert.deepEqual(shares(of({ "claude-opus-5-6[1m]": OPUS }, 29.2)), [13 / 29, 10 / 29, 2 / 29, 4 / 29], "within 1%");
  const unknown = Array(4).fill("not measured");
  assert.deepEqual(shares(of({ "claude-opus-5-6": OPUS }, 30)), unknown, "more than 1% off");
  assert.deepEqual(shares(of({ "claude-opus-5-6": OPUS, "model-x": OPUS }, 58)), unknown, "a model without a price");
});

/** A run folder written by hand: { "steps.json": …, "01-x.jsonl": [events] }. */
const runFolder = (name, steps, files) => {
  const dir = path.join(BASE, name);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "steps.json"), JSON.stringify({ steps }));
  for (const [file, events] of Object.entries(files)) fs.writeFileSync(path.join(dir, file), `# prompt: x\n${events.map((e) => JSON.stringify(e)).join("\n")}\n`);
  return dir;
};
const report = (dir, ...args) => spawnSync(process.execPath, [path.join(ROOT, "e2e", "timing.mjs"), dir, ...args], { encoding: "utf8", env: agentFreeEnv() });
const step = (id, log) => ({ id, code: 0, seconds: 1, log });
/** A timing file as the runner of 2.0.0 wrote it: no refusal subtype, no shapes, no usage per model. */
const older = (events) => compacted(events).map(({ subtype, tool_use_id, permission_denials, model_usage, tool_use, ...e }) => ({ ...e, tool_use: tool_use?.map(({ shapes: s, ...c }) => c) }));

const WHOLE = [...CACHE, ...REFUSALS.slice(1), result({ "claude-opus-5-6": OPUS }, 29)];

test("an older timing file: the transcript beside it gives the new counters, else 'not measured'", () => {
  const dir = runFolder("older", [step("new", "01-new.jsonl"), step("plan", "02-plan.jsonl")], {
    "01-new.jsonl": WHOLE,
    "01-new.timing.jsonl": older(WHOLE),
    "02-plan.timing.jsonl": older(WHOLE),
  });
  const r = report(dir, "--json");
  assert.equal(r.status, 0, r.stderr);
  const [{ steps, total }] = JSON.parse(r.stdout).counters;
  assert.deepEqual([steps[0].refused, steps[0].refused_cd, steps[0].share_output], [6, 1, 10 / 29]);
  // The cache numbers were always in the timing file.
  assert.equal(steps[1].sub_rewritten_tokens, 25000);
  assert.deepEqual([steps[1].refused, steps[1].refused_loop, steps[1].share_output], Array(3).fill("not measured"));
  assert.equal(total.sub_rewritten_tokens, 50000);
  assert.equal(total.refused, "not measured", "never a partial sum");
  assert.equal(total.share_output, "not measured");
});

test("the recorder writes what the counters need, without the transcript", () => {
  const dir = path.join(BASE, "recorded");
  fs.mkdirSync(dir);
  const file = path.join(dir, "01-new.timing.jsonl");
  const recorder = timingRecorder(file, Date.now());
  recorder.push(Buffer.from(`${WHOLE.map((e) => JSON.stringify(e)).join("\n")}\n`));
  recorder.close();
  const text = fs.readFileSync(file, "utf8");
  for (const leak of [SECRET, "curl", "projeto", "Some One"]) assert.ok(!text.includes(leak), `${leak} leaked`);
  const [{ total }] = JSON.parse(report(dir, "--json").stdout).counters;
  assert.deepEqual(total, {
    sub_rewrites: 1, sub_rewritten_tokens: 25000, main_rewrites: 1, main_rewritten_tokens: 40000,
    refused: 6, refused_cd: 1, refused_loop: 1, refused_brace: 1, refused_pipestatus: 1, refused_exit: 0,
    share_cache_write: 13 / 29, share_output: 10 / 29, share_cache_read: 2 / 29, share_input: 4 / 29,
  });
});

test("totals add dollars before the shares, and the report prints them", () => {
  const small = [message("m", null, usage(0, 1)), result({ "claude-opus-5-6": model(0, 5e5, 0, 0, 0, 10) }, 10)];
  const dir = runFolder("totals", [step("new", "01-new.jsonl"), step("plan", "02-plan.jsonl")], { "01-new.jsonl": WHOLE, "02-plan.jsonl": small });
  const [{ total }] = JSON.parse(report(dir, "--json").stdout).counters;
  assert.equal(total.share_output, 20 / 39);
  assert.equal(total.refused, 6);
  const text = report(dir).stdout;
  assert.match(text, /^\| step +\| sub rewrites \| sub rewritten \|/m);
  assert.match(text, /^\| 01-new +\| +1 \| +25000 \| +1 \| +40000 \| +6 \| +1 \| +1 \| +1 \| +1 \| +0 \| +44\.8% \| +34\.5% \| +6\.9% \| +13\.8% \|$/m);
  assert.match(text, /^\| total +\| +1 \|/m);
});

test("Codex and a step without events: 'not measured'", () => {
  for (const events of [[], [{ t: 1, type: "thread.started" }, { t: 2, type: "turn.completed", usage: {} }]]) {
    const found = stepCounters(events);
    for (const [key, value] of Object.entries(found)) assert.equal(value, "not measured", key);
  }
});
