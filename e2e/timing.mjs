#!/usr/bin/env node
// Time and token breakdown of E2E runs. The stream of `claude -p` and `codex exec --json` is only
// useful for this while it arrives, so run.mjs records each stdout line in NN-<step>.timing.jsonl beside
// the transcript. Those files hold arrival times, event types, tool names, ids and numbers, never a
// prompt, a command, a path, the text of a file or the output of a tool.
// Usage: node e2e/timing.mjs <run-folder> [--json]   (one scenario folder, or a round with several)
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

export const NOT_MEASURED = "not measured";

/** The timing file of a transcript (never the transcript itself, whatever its name). */
export const timingFile = (logFile) => `${logFile.replace(/\.jsonl$/, "")}.timing.jsonl`;

/** A transcript among the files of a run folder: the timing files end in .jsonl too. */
export const isTranscript = (name) => name.endsWith(".jsonl") && !name.endsWith(".timing.jsonl");

// ---------------------------------------------------------------- recording

/** An event type, tool name or id: one short word. Anything else could carry text of the run. */
const word = (s) => (typeof s === "string" && /^[\p{L}\p{N}_.:-]{1,128}$/u.test(s) ? s : undefined);
const numbers = (from, keys) => {
  const found = keys.filter((k) => Number.isFinite(from?.[k]));
  return found.length ? Object.fromEntries(found.map((k) => [k, from[k]])) : undefined;
};
const CLAUDE_USAGE = ["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"];
const CODEX_USAGE = ["input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "reasoning_output_tokens"];

/**
 * The totals of a Claude session, subagents included, from `modelUsage` of its result event. The
 * `usage` of an assistant event is taken while the message streams: its input and cache numbers are
 * final, its output count is not (round r25: 1,441 summed against 53,169 in the result).
 */
const sessionUsage = (modelUsage) => {
  const models = Object.values(modelUsage ?? {});
  if (!models.length) return undefined;
  const sum = (k) => models.reduce((total, m) => total + m?.[k], 0);
  const totals = {
    input_tokens: sum("inputTokens"),
    cache_read_input_tokens: sum("cacheReadInputTokens"),
    cache_creation_input_tokens: sum("cacheCreationInputTokens"),
    output_tokens: sum("outputTokens"),
  };
  return Object.values(totals).every(Number.isFinite) ? totals : undefined;
};

/** What one stdout line leaves in the timing file, `t` ms after the step started. Only listed fields. */
export const compactEvent = (line, t) => {
  let e = null;
  try {
    e = JSON.parse(line);
  } catch {
    // not JSON: only its arrival counts
  }
  const type = word(e?.type);
  if (!type) return { t, type: "text" };
  const content = Array.isArray(e.message?.content) ? e.message.content : [];
  const uses = content
    .filter((c) => c?.type === "tool_use")
    .map((c) => ({ id: word(c.id), name: word(c.name), subagent_type: c.name === "Agent" || c.name === "Task" ? word(c.input?.subagent_type) : undefined }));
  const results = content.filter((c) => c?.type === "tool_result").map((c) => ({ id: word(c.tool_use_id), is_error: c.is_error === true }));
  // JSON.stringify leaves the undefined fields out.
  return {
    t,
    type,
    parent: word(e.parent_tool_use_id),
    tool_use: uses.length ? uses : undefined,
    tool_result: results.length ? results : undefined,
    ...(type === "assistant" ? { message_id: word(e.message?.id), usage: numbers(e.message?.usage, CLAUDE_USAGE) } : {}),
    ...(type === "result" ? { ...numbers(e, ["num_turns", "total_cost_usd", "duration_ms"]), session_usage: sessionUsage(e.modelUsage) } : {}),
    ...(e.item && typeof e.item === "object" ? { item: { id: word(e.item.id), type: word(e.item.type) } } : {}),
    ...(type === "turn.completed" ? { usage: numbers(e.usage, CODEX_USAGE) } : {}),
  };
};

/**
 * Calls `onLine` with each line of a byte stream. It splits on the 0x0A byte, which is never part of a
 * longer UTF-8 character, so a chunk that ends inside one waits for the rest.
 */
export const lineSplitter = (onLine) => {
  let pending = [];
  const emit = () => {
    const line = Buffer.concat(pending).toString("utf8");
    pending = [];
    onLine(line);
  };
  return {
    push(chunk) {
      let start = 0;
      for (let end = chunk.indexOf(10); end >= 0; end = chunk.indexOf(10, start)) {
        pending.push(chunk.subarray(start, end));
        emit();
        start = end + 1;
      }
      if (start < chunk.length) pending.push(chunk.subarray(start));
    },
    end() {
      if (pending.length) emit();
    },
  };
};

/**
 * Records the stdout of one step: `push` each chunk as it arrives, `close` at the end. It never
 * throws: a file that cannot be written only leaves the step without timing. Each line is written at
 * once, so a run that is interrupted keeps what had arrived.
 */
export const timingRecorder = (file, started) => {
  let fd = null;
  try {
    fd = fs.openSync(file, "w");
  } catch {
    // no timing for this step
  }
  const lines = lineSplitter((line) => {
    try {
      fs.writeSync(fd, `${JSON.stringify(compactEvent(line, Date.now() - started))}\n`);
    } catch {
      // the step matters, not its timing
    }
  });
  return {
    push: (chunk) => {
      if (fd !== null) lines.push(chunk);
    },
    close: () => {
      if (fd === null) return;
      lines.end();
      try {
        fs.closeSync(fd);
      } catch {
        // already closed
      }
      fd = null;
    },
  };
};

// ---------------------------------------------------------------- analysis

/** The time covered by intervals [start, end], each moment counted once. */
const union = (intervals) => {
  let total = 0;
  let reached = 0;
  for (const [start, end] of [...intervals].sort((a, b) => a[0] - b[0])) {
    if (end <= reached) continue;
    total += end - Math.max(start, reached);
    reached = end;
  }
  return total;
};

/** The most intervals open at the same moment (one that ends when another starts does not overlap it). */
const mostOpen = (intervals) => {
  let open = 0;
  let most = 0;
  for (const [, change] of intervals.flatMap(([start, end]) => [[start, 1], [end, -1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    open += change;
    most = Math.max(most, open);
  }
  return most;
};

const DELEGATION = new Set(["Agent", "Task", "SendMessage"]);
/** The Codex items that are work of the session's own tools. */
const CODEX_TOOLS = new Set(["command_execution", "file_change", "web_search", "mcp_tool_call"]);

/**
 * The split of the wall time: waiting for delegations, own tools (without the former) and the rest,
 * which is the model (and the start of the session). Calls of a subagent happen inside its delegation.
 */
const split = (wall, waits, tools) => {
  const waiting = union(waits);
  const busy = union([...waits, ...tools]);
  return { waiting_s: waiting / 1000, tool_s: (busy - waiting) / 1000, model_s: Math.max(wall - busy, 0) / 1000 };
};

const claudeStep = (events, wall) => {
  const calls = new Map();
  const usage = new Map();
  for (const e of events) {
    // A call without a result (a step that was killed) stays open until the step ends.
    for (const c of e.tool_use ?? []) if (!calls.has(c.id)) calls.set(c.id, { name: c.name, main: !e.parent, start: e.t, end: wall });
    for (const r of e.tool_result ?? []) if (calls.has(r.id)) calls.get(r.id).end = e.t;
    if (e.message_id && e.usage) usage.set(e.message_id, e.usage);
  }
  const all = [...calls.values()];
  const span = (c) => [c.start, c.end];
  const delegations = all.filter((c) => DELEGATION.has(c.name));
  const results = events.filter((e) => e.type === "result");
  // The totals of the session when the result arrived; without it, one count per message id (its last
  // usage), and no output: the stream does not expose it (see sessionUsage).
  const session = results.findLast((r) => r.session_usage)?.session_usage;
  const perMessage = (k) => (usage.size ? [...usage.values()].reduce((total, u) => total + (u[k] ?? 0), 0) : NOT_MEASURED);
  const tokens = (k) => (session ? session[k] : perMessage(k));
  return {
    ...split(wall, delegations.filter((c) => c.main).map(span), all.filter((c) => c.main && !DELEGATION.has(c.name)).map(span)),
    delegations: delegations.filter((c) => c.name !== "SendMessage").length,
    send_messages: delegations.filter((c) => c.name === "SendMessage").length,
    max_parallel: mostOpen(delegations.map(span)),
    turns: results.length && results.every((r) => r.num_turns !== undefined) ? results.reduce((total, r) => total + r.num_turns, 0) : NOT_MEASURED,
    input_tokens: tokens("input_tokens"),
    cache_read_tokens: tokens("cache_read_input_tokens"),
    cache_write_tokens: tokens("cache_creation_input_tokens"),
    output_tokens: session ? session.output_tokens : NOT_MEASURED,
    // Cumulative over the session.
    cost_usd: results.findLast((r) => r.total_cost_usd !== undefined)?.total_cost_usd ?? NOT_MEASURED,
  };
};

/**
 * Codex: `codex exec --json` shows the calls that wait for subagents (collab_tool_call), not the ones
 * that start or message them, and no cost.
 */
const codexStep = (events, wall) => {
  const items = new Map();
  for (const e of events) {
    if (!e.item?.id) continue;
    if (e.type === "item.started") items.set(e.item.id, { type: e.item.type, start: e.t, end: wall });
    if (e.type === "item.completed" && items.has(e.item.id)) items.get(e.item.id).end = e.t;
  }
  const spans = (wanted) => [...items.values()].filter((i) => wanted(i.type)).map((i) => [i.start, i.end]);
  const turns = events.filter((e) => e.type === "turn.completed");
  const total = (value) => {
    const values = turns.map((e) => value(e.usage ?? {}));
    return values.length && values.every(Number.isFinite) ? values.reduce((a, b) => a + b, 0) : NOT_MEASURED;
  };
  return {
    ...split(wall, spans((type) => type === "collab_tool_call"), spans((type) => CODEX_TOOLS.has(type))),
    delegations: NOT_MEASURED,
    send_messages: NOT_MEASURED,
    max_parallel: NOT_MEASURED,
    turns: turns.length || NOT_MEASURED,
    // Codex counts the cached tokens inside input_tokens: here "input" is what was not cached, as in Claude.
    input_tokens: total((u) => u.input_tokens - u.cached_input_tokens),
    cache_read_tokens: total((u) => u.cached_input_tokens),
    cache_write_tokens: total((u) => u.cache_write_input_tokens),
    output_tokens: total((u) => u.output_tokens),
    cost_usd: NOT_MEASURED,
  };
};

const METRICS = [
  ["wall_s", "wall s"], ["waiting_s", "waiting s"], ["tool_s", "own tools s"], ["model_s", "own model s"],
  ["delegations", "delegations"], ["send_messages", "SendMessage"], ["max_parallel", "max parallel"], ["turns", "turns"],
  ["input_tokens", "input"], ["cache_read_tokens", "cache read"], ["cache_write_tokens", "cache write"], ["output_tokens", "output"],
  ["cost_usd", "cost US$"],
];

/**
 * One step from the events of its timing file (empty without one) and the seconds of steps.json
 * (undefined for a step still running). Every metric not known is NOT_MEASURED.
 */
export const stepTiming = (events, seconds) => {
  const last = events.at(-1)?.t;
  // steps.json rounds to whole seconds and also counts the time after the last line.
  const wall = Number.isFinite(seconds) ? Math.max(seconds * 1000, last ?? 0) : last;
  const unknown = Object.fromEntries(METRICS.map(([key]) => [key, NOT_MEASURED]));
  const codex = events.some((e) => /^(thread|turn|item)\./.test(e.type));
  const claude = events.some((e) => ["system", "assistant", "user", "result"].includes(e.type));
  return {
    ...unknown,
    ...(codex ? codexStep(events, wall) : claude ? claudeStep(events, wall) : {}),
    wall_s: wall === undefined ? NOT_MEASURED : wall / 1000,
  };
};

/** The total of the steps: a metric missing in any of them is not measured, never a partial sum. */
const totalOf = (steps) =>
  Object.fromEntries(
    METRICS.map(([key]) => {
      const values = steps.map((s) => s[key]);
      const known = values.length > 0 && values.every((v) => v !== NOT_MEASURED);
      return [key, !known ? NOT_MEASURED : key === "max_parallel" ? Math.max(...values) : values.reduce((a, b) => a + b, 0)];
    }),
  );

const readEvents = (file) =>
  (fs.existsSync(file) ? fs.readFileSync(file, "utf8").split("\n") : []).flatMap((line) => {
    try {
      const event = JSON.parse(line);
      return Number.isFinite(event?.t) ? [event] : [];
    } catch {
      return []; // empty, or the last line of an interrupted run
    }
  });

const timingNames = (dir) => fs.readdirSync(dir).filter((f) => f.endsWith(".timing.jsonl")).sort();
const isRunFolder = (dir) => fs.existsSync(path.join(dir, "steps.json")) || timingNames(dir).length > 0;

/** The agent steps of one scenario folder and their total. Harness steps run no agent and are left out. */
export const scenarioTiming = (dir) => {
  let recorded = [];
  try {
    recorded = JSON.parse(fs.readFileSync(path.join(dir, "steps.json"), "utf8")).steps.filter((s) => !s.harness);
  } catch {
    // no record yet (the first step is running) or unreadable: the timing files still count
  }
  const seconds = new Map(recorded.map((s) => [s.log ? s.log.replace(/\.jsonl$/, "") : s.id, s.seconds]));
  for (const f of timingNames(dir)) {
    const name = f.replace(/\.timing\.jsonl$/, "");
    if (!seconds.has(name)) seconds.set(name, undefined);
  }
  const steps = [...seconds].map(([step, s]) => ({ step, ...stepTiming(readEvents(path.join(dir, `${step}.timing.jsonl`)), s) }));
  return { name: path.basename(path.resolve(dir)), steps, total: totalOf(steps) };
};

/** The scenarios of a folder: itself, or else the scenario folders inside it. */
export const runTiming = (dir) => {
  if (isRunFolder(dir)) return [scenarioTiming(dir)];
  return fs
    .readdirSync(dir, { withFileTypes: true })
    .filter((e) => e.isDirectory() && isRunFolder(path.join(dir, e.name)))
    .map((e) => e.name)
    .sort()
    .map((name) => scenarioTiming(path.join(dir, name)));
};

const table = (scenario) => {
  const cell = (key, v) => (v === NOT_MEASURED ? v : key.endsWith("_s") ? v.toFixed(1) : key === "cost_usd" ? v.toFixed(2) : String(v));
  const rows = [
    ["step", ...METRICS.map(([, title]) => title)],
    ...[...scenario.steps, { ...scenario.total, step: "total" }].map((s) => [s.step, ...METRICS.map(([key]) => cell(key, s[key]))]),
  ];
  const widths = rows[0].map((_, i) => Math.max(...rows.map((r) => r[i].length)));
  const line = (r) => `| ${r.map((c, i) => (i ? c.padStart(widths[i]) : c.padEnd(widths[i]))).join(" | ")} |`;
  return [`## ${scenario.name}`, "", line(rows[0]), line(widths.map((w) => "-".repeat(w))), ...rows.slice(1).map(line)].join("\n");
};

const main = () => {
  const usage = "usage: node e2e/timing.mjs <run-folder> [--json]";
  let given = null;
  try {
    given = parseArgs({ args: process.argv.slice(2), allowPositionals: true, options: { json: { type: "boolean" } } });
  } catch (e) {
    console.error(e.message);
  }
  const [dir, ...extra] = given?.positionals ?? [];
  if (!dir || extra.length || !fs.statSync(dir, { throwIfNoEntry: false })?.isDirectory()) {
    console.error(usage);
    process.exitCode = 2;
    return;
  }
  const scenarios = runTiming(dir);
  if (given.values.json) console.log(JSON.stringify({ scenarios }, null, 2));
  else console.log(scenarios.length ? scenarios.map(table).join("\n\n") : `${dir}: ${NOT_MEASURED} (no steps.json and no timing file)`);
};

// Real paths on both sides, as in run.mjs (M11).
const invokedDirectly = () => {
  try {
    return Boolean(process.argv[1]) && fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
};
if (invokedDirectly()) main();
