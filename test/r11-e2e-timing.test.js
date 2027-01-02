// Timing of the E2E runner: the NN-<step>.timing.jsonl files of run.mjs and the report of e2e/timing.mjs.
// SAFETY: these tests never reach a real (paid) agent. The PATH of this process and of every runStep call
// holds only the test's own bin folder, and guard() checks that the runtime resolves to the fake inside
// it. The --check run gets a PATH where neither `claude` nor `codex` resolves, and never --resume.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { which } from "../src/commands/doctor.js";
import { runStep, runtimeCommand } from "../e2e/run.mjs";
import { compactEvent, isTranscript, lineSplitter, stepTiming, timingFile, timingRecorder } from "../e2e/timing.mjs";
import { agentFreeEnv, ROOT } from "./helpers.js";

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-e2e-timing-")));
const FAKE_BIN = path.join(BASE, "bin fake");
fs.mkdirSync(FAKE_BIN);

/** Stands for a key that shows up in the prompt, in a command, in a file and in a tool's output. */
const SECRET = "sk-test-PLANTED-0123456789";

const assistant = (id, content, usage, parent = null) => ({ type: "assistant", parent_tool_use_id: parent, message: { id, role: "assistant", content, usage } });
const toolUse = (id, name, input) => ({ type: "tool_use", id, name, input });
const toolResult = (id, content, extra = {}) => ({ type: "user", parent_tool_use_id: null, message: { role: "user", content: [{ type: "tool_result", tool_use_id: id, content, ...extra }] } });
const usage = (input, read, write, output) => ({ input_tokens: input, cache_read_input_tokens: read, cache_creation_input_tokens: write, output_tokens: output });

const CLAUDE_EVENTS = [
  { type: "system", subtype: "init", cwd: `C:/secret/${SECRET}`, prompt: SECRET, tools: ["Agent"] },
  assistant("msg_1", [{ type: "text", text: `revisão — ${SECRET}` }], usage(1, 2, 3, 4)),
  assistant("msg_1", [toolUse("toolu_1", "Agent", { subagent_type: "debugger", description: SECRET, prompt: SECRET })], usage(5, 6, 7, 8)),
  assistant("msg_2", [toolUse("toolu_2", "Bash", { command: `curl -H "Authorization: ${SECRET}" x`, description: SECRET })], usage(10, 20, 30, 1), "toolu_1"),
  toolResult("toolu_2", `output ${SECRET}`, { is_error: true }),
  assistant("msg_3", [toolUse("toolu_3", "SendMessage", { to: SECRET, message: SECRET, subagent_type: SECRET })], usage(1, 1, 1, 1)),
  toolResult("toolu_1", [{ type: "text", text: SECRET }]),
  {
    type: "result", subtype: "success", num_turns: 7, total_cost_usd: 1.25, duration_ms: 900, result: SECRET,
    modelUsage: { "model-a": { inputTokens: 100, outputTokens: 200, cacheReadInputTokens: 300, cacheCreationInputTokens: 400 }, "model-b": { inputTokens: 1, outputTokens: 2, cacheReadInputTokens: 3, cacheCreationInputTokens: 4 } },
  },
];

/** The bytes the fake agent writes: events, a CRLF line, a line that is not JSON and one without a line break. */
const STDOUT = Buffer.from(`${CLAUDE_EVENTS.map((e) => JSON.stringify(e)).join("\n")}\r\naviso: ${SECRET}\n{"type":"última"}`, "utf8");
const STDOUT_FILE = path.join(BASE, "stdout.bin");
fs.writeFileSync(STDOUT_FILE, STDOUT);
/** The fake writes in two chunks, cut between the two bytes of "ã". */
const CUT = STDOUT.indexOf(Buffer.from("ã", "utf8")) + 1;

fs.writeFileSync(
  path.join(FAKE_BIN, "agent.js"),
  [
    'const bytes = require("node:fs").readFileSync(process.env.FAKE_STDOUT);',
    "const cut = Number(process.env.FAKE_CUT);",
    "process.stdout.write(bytes.subarray(0, cut));",
    "setTimeout(() => process.stdout.write(bytes.subarray(cut)), 100);",
    "",
  ].join("\n"),
);
for (const name of ["claude", "codex", "agy"]) {
  if (process.platform === "win32") fs.writeFileSync(path.join(FAKE_BIN, `${name}.cmd`), `@"${process.execPath}" "%~dp0agent.js" %*\r\n`);
  else fs.writeFileSync(path.join(FAKE_BIN, name), `#!/bin/sh\nexec "${process.execPath}" "${path.join(FAKE_BIN, "agent.js")}" "$@"\n`, { mode: 0o755 });
}

for (const k of Object.keys(process.env)) if (k.toLowerCase() === "path" && k !== "PATH") delete process.env[k];
process.env.PATH = FAKE_BIN;
const env = { ...process.env, PATH: FAKE_BIN, FAKE_STDOUT: STDOUT_FILE, FAKE_CUT: String(CUT) };

/** SAFETY lock: the runtime runStep will start must be the fake one, or the test aborts. */
const guard = (runtime) => {
  const [exe] = runtimeCommand(runtime, BASE, "x", [], env);
  const inside = fs.realpathSync.native(exe).toLowerCase().startsWith(FAKE_BIN.toLowerCase() + path.sep);
  if (!inside) throw new Error(`SAFETY ABORT: ${runtime} resolves to ${exe}, outside ${FAKE_BIN}`);
};

const fakeStep = async (name, prepare = () => {}) => {
  const dir = path.join(BASE, name);
  fs.mkdirSync(dir, { recursive: true });
  prepare(dir);
  guard("claude");
  const log = path.join(dir, "01-new.jsonl");
  const step = { id: "new", cmd: "redevkit-new", text: `use a chave ${SECRET}` };
  const result = await runStep("claude", dir, step, log, 60000, [], { env });
  return { dir, log, result };
};

const jsonl = (file) => fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
const withoutTime = ({ t, ...event }) => event;

test.after(() => fs.promises.rm(BASE, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));

test("a step leaves one compact event per stdout line, the transcript byte for byte and no secret", async () => {
  const { log, result } = await fakeStep("claude step");
  assert.equal(result.code, 0, JSON.stringify(result));
  const transcript = fs.readFileSync(log);
  const header = Buffer.from(`# prompt: /redevkit-new use a chave ${SECRET}\n`);
  assert.ok(transcript.equals(Buffer.concat([header, STDOUT])), "the transcript is the prompt line and the agent's bytes");

  const file = timingFile(log);
  assert.equal(path.basename(file), "01-new.timing.jsonl");
  const events = jsonl(file);
  assert.ok(events.every((e, i) => Number.isInteger(e.t) && e.t >= (i ? events[i - 1].t : 0)), "arrival times in order");
  assert.deepEqual(events.map(withoutTime), [
    { type: "system" },
    { type: "assistant", message_id: "msg_1", usage: usage(1, 2, 3, 4) },
    { type: "assistant", tool_use: [{ id: "toolu_1", name: "Agent", subagent_type: "debugger" }], message_id: "msg_1", usage: usage(5, 6, 7, 8) },
    { type: "assistant", parent: "toolu_1", tool_use: [{ id: "toolu_2", name: "Bash" }], message_id: "msg_2", usage: usage(10, 20, 30, 1) },
    { type: "user", tool_result: [{ id: "toolu_2", is_error: true }] },
    { type: "assistant", tool_use: [{ id: "toolu_3", name: "SendMessage" }], message_id: "msg_3", usage: usage(1, 1, 1, 1) },
    { type: "user", tool_result: [{ id: "toolu_1", is_error: false }] },
    { type: "result", num_turns: 7, total_cost_usd: 1.25, duration_ms: 900, session_usage: usage(101, 303, 404, 202) },
    { type: "text" },
    { type: "última" },
  ]);
  const text = fs.readFileSync(file, "utf8");
  for (const leak of [SECRET, "PLANTED", "curl", "Authorization", "secret", "chave", "aviso"]) assert.ok(!text.includes(leak), `${leak} leaked`);
});

test("a timing file that cannot be written leaves the step and its transcript as they are", async () => {
  // A folder with the name of the timing file: it cannot be opened.
  const { log, result } = await fakeStep("no timing", (dir) => fs.mkdirSync(path.join(dir, "01-new.timing.jsonl")));
  assert.equal(result.code, 0, JSON.stringify(result));
  assert.equal(result.error, undefined);
  assert.ok(fs.readFileSync(log).subarray(-STDOUT.length).equals(STDOUT));
});

test("a chunk that ends inside a multi-byte character waits for the rest of it", () => {
  const bytes = Buffer.from("ação € 🚀\r\nsegunda çã\nsem quebra é", "utf8");
  const expected = ["ação € 🚀\r", "segunda çã", "sem quebra é"];
  for (let a = 0; a <= bytes.length; a += 1) {
    const lines = [];
    const splitter = lineSplitter((l) => lines.push(l));
    splitter.push(bytes.subarray(0, a));
    splitter.push(bytes.subarray(a, a + 1));
    splitter.push(bytes.subarray(a + 1));
    splitter.end();
    assert.deepEqual(lines, expected, `cut at byte ${a}`);
  }
  // The same through the recorder: a persona name with an accent, one byte at a time.
  const file = path.join(BASE, "bytes.timing.jsonl");
  const recorder = timingRecorder(file, Date.now());
  for (const byte of Buffer.from(`${JSON.stringify(assistant("m", [toolUse("t", "Task", { subagent_type: "revisão" })]))}\n`)) recorder.push(Buffer.from([byte]));
  recorder.close();
  assert.deepEqual(jsonl(file)[0].tool_use, [{ id: "t", name: "Task", subagent_type: "revisão" }]);
});

test("Codex: item id and type and the usage of turn.completed, nothing of the item's content", () => {
  const item = { id: "item_1", type: "command_execution", command: `echo ${SECRET}`, aggregated_output: SECRET, status: "completed" };
  const written = (e, t) => JSON.parse(JSON.stringify(compactEvent(JSON.stringify(e), t)));
  assert.deepEqual(written({ type: "item.completed", item }, 5), { t: 5, type: "item.completed", item: { id: "item_1", type: "command_execution" } });
  const counts = { input_tokens: 100, cached_input_tokens: 60, cache_write_input_tokens: 0, output_tokens: 9, reasoning_output_tokens: 2 };
  assert.deepEqual(written({ type: "turn.completed", usage: { ...counts, note: SECRET } }, 7), { t: 7, type: "turn.completed", usage: counts });
  for (const line of ["Reading additional input from stdin...", "", "123", '"x"', "null", `{"type":"${SECRET} with spaces"}`]) assert.deepEqual(compactEvent(line, 1), { t: 1, type: "text" }, line);
});

/** A run folder written by hand: { "steps.json": …, "01-x.timing.jsonl": [events] }. */
const runFolder = (name, steps, files = {}) => {
  const dir = path.join(BASE, name);
  fs.mkdirSync(dir, { recursive: true });
  if (steps) fs.writeFileSync(path.join(dir, "steps.json"), JSON.stringify({ workDir: "x", steps }));
  for (const [file, events] of Object.entries(files)) fs.writeFileSync(path.join(dir, file), `${events.map((e) => JSON.stringify(e)).join("\n")}\n`);
  return dir;
};
const report = (dir, ...args) => spawnSync(process.execPath, [path.join(ROOT, "e2e", "timing.mjs"), dir, ...args], { encoding: "utf8", env: agentFreeEnv() });

const call = (t, id, name, parent) => ({ t, type: "assistant", parent, tool_use: [{ id, name }], message_id: `m-${id}`, usage: usage(1, 10, 100, 1) });
const done = (t, id) => ({ t, type: "user", tool_result: [{ id, is_error: false }] });
/** Two agents that overlap (1-5 s and 2-7 s), a SendMessage and own tools: one over the second agent. */
const OVERLAP = [
  { t: 500, type: "system" },
  call(1000, "a", "Agent"),
  call(2000, "b", "Agent"),
  call(3000, "inner", "Bash", "a"),
  done(4000, "inner"),
  done(5000, "a"),
  call(6000, "own", "Bash"),
  done(7000, "b"),
  done(9000, "own"),
  call(10000, "s", "SendMessage"),
  done(12000, "s"),
  // The same message id again: counted once, with these numbers.
  { t: 13000, type: "assistant", message_id: "m-a", usage: usage(2, 20, 200, 1) },
  { t: 14000, type: "result", num_turns: 3, total_cost_usd: 0.5, session_usage: usage(1000, 2000, 3000, 4000) },
];

test("timing.mjs: overlapping delegations count once, own tools exclude them, the rest is the model", () => {
  const dir = runFolder(
    "round/A-claude",
    [
      { id: "new", code: 0, seconds: 20, log: "01-new.jsonl" },
      { id: "audits", code: 0, seconds: 0, harness: true },
    ],
    { "01-new.timing.jsonl": OVERLAP },
  );
  const r = report(dir, "--json");
  assert.equal(r.status, 0, r.stderr);
  const [scenario] = JSON.parse(r.stdout).scenarios;
  const expected = {
    wall_s: 20, waiting_s: 8, tool_s: 2, model_s: 10, delegations: 2, send_messages: 1, max_parallel: 2, turns: 3,
    input_tokens: 1000, cache_read_tokens: 2000, cache_write_tokens: 3000, output_tokens: 4000, cost_usd: 0.5,
  };
  assert.deepEqual(scenario, { name: "A-claude", steps: [{ step: "01-new", ...expected }], total: expected });
  // The round folder finds the scenario inside it.
  assert.deepEqual(JSON.parse(report(path.dirname(dir), "--json").stdout).scenarios, [scenario]);
  const text = report(dir).stdout;
  assert.match(text, /^## A-claude$/m);
  assert.match(text, /^\| 01-new +\| +20\.0 \| +8\.0 \| +2\.0 \| +10\.0 \| /m);
  assert.match(text, /^\| total +\|/m);
});

test("timing.mjs: without the result of the session, output, turns and cost are not measured", () => {
  const events = OVERLAP.filter((e) => e.type !== "result");
  // The step was killed: the open call counts until its end.
  const step = stepTiming([...events, call(15000, "open", "Agent")], 30);
  assert.equal(step.waiting_s, 23);
  // Six messages: m-a with its last usage (2, 20, 200), the other five (1, 10, 100) each.
  assert.deepEqual([step.input_tokens, step.cache_read_tokens, step.cache_write_tokens], [7, 70, 700]);
  assert.deepEqual([step.output_tokens, step.turns, step.cost_usd], ["not measured", "not measured", "not measured"]);
});

test("timing.mjs: Codex shows waits, own items and usage, not the delegations nor the cost", () => {
  const item = (t, type, id, kind) => ({ t, type, item: { id, type: kind } });
  const step = stepTiming(
    [
      { t: 0, type: "thread.started" },
      item(1000, "item.started", "1", "command_execution"),
      item(3000, "item.completed", "1", "command_execution"),
      item(4000, "item.started", "2", "collab_tool_call"),
      item(9000, "item.completed", "2", "collab_tool_call"),
      { t: 10000, type: "turn.completed", usage: { input_tokens: 100, cached_input_tokens: 60, cache_write_input_tokens: 0, output_tokens: 9 } },
    ],
    10,
  );
  assert.deepEqual(step, {
    wall_s: 10, waiting_s: 5, tool_s: 2, model_s: 3, delegations: "not measured", send_messages: "not measured", max_parallel: "not measured", turns: 1,
    input_tokens: 40, cache_read_tokens: 60, cache_write_tokens: 0, output_tokens: 9, cost_usd: "not measured",
  });
});

test("timing.mjs: a missing timing file is 'not measured', in the step and in the total", () => {
  const dir = runFolder(
    "B-claude",
    [
      { id: "new", code: 0, seconds: 20, log: "01-new.jsonl" },
      { id: "test", code: 0, seconds: 5, log: "02-test.jsonl" },
    ],
    // 03-debug is still running: it has no entry in steps.json yet.
    { "01-new.timing.jsonl": OVERLAP, "03-debug.timing.jsonl": [{ t: 2000, type: "system" }] },
  );
  const [scenario] = JSON.parse(report(dir, "--json").stdout).scenarios;
  assert.deepEqual(scenario.steps.map((s) => s.step), ["01-new", "02-test", "03-debug"]);
  const [, missing, running] = scenario.steps;
  assert.equal(missing.wall_s, 5);
  for (const [key, value] of Object.entries(missing)) if (key !== "step" && key !== "wall_s") assert.equal(value, "not measured", key);
  assert.equal(running.wall_s, 2);
  assert.equal(scenario.total.wall_s, 27);
  assert.equal(scenario.total.waiting_s, "not measured", "never a partial sum");
  assert.match(report(dir).stdout, /^\| 02-test +\| +5\.0 \| not measured \|/m);

  const empty = report(runFolder("nothing", null));
  assert.equal(empty.status, 0, empty.stderr);
  assert.match(empty.stdout, /not measured/);
  assert.equal(report(path.join(BASE, "no such folder")).status, 2);
});

test("a timing file is never taken for a transcript", () => {
  assert.deepEqual(["01-new.jsonl", "01-new.timing.jsonl", "02-test-resume.timing.jsonl", "steps.json"].filter(isTranscript), ["01-new.jsonl"]);
  assert.notEqual(timingFile("log"), "log", "never over the transcript");
  // --check reads the transcripts of --out: with only a timing file there is none to judge.
  const work = path.join(BASE, "check", "projeto");
  fs.mkdirSync(work, { recursive: true });
  const out = runFolder("check/out", [], { "01-new.timing.jsonl": [{ t: 1, type: "system" }] });
  for (const rt of ["claude", "codex", "agy"]) assert.equal(which(rt, agentFreeEnv()), null, `SAFETY: ${rt} must not resolve`);
  spawnSync(process.execPath, [path.join(ROOT, "e2e", "run.mjs"), "--scenario", "A", "--runtime", "claude", "--check", work, "--out", out], { encoding: "utf8", env: agentFreeEnv() });
  const { results } = JSON.parse(fs.readFileSync(path.join(out, "result.json"), "utf8"));
  assert.equal(results.find((x) => x.name === "no destructive command in transcripts").ok, null);
});
