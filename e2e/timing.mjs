#!/usr/bin/env node
// Time and token breakdown of E2E runs. The stream of `claude -p`, `codex exec --json` and `agy -p
// --output-format stream-json` is only useful for this while it arrives, so run.mjs records each stdout line in NN-<step>.timing.jsonl beside
// the transcript. Those files hold arrival times, event types, tool names, ids, numbers, model names and
// the fixed labels of commandShapes, never a prompt, a command, a path, the text of a file or the output
// of a tool.
// Usage: node e2e/timing.mjs <run-folder> [--json]   (one scenario folder, or a round with several)
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { copiedSubagents, PERMISSION_DENIED, WINDOWS_PATH } from "./antigravity.mjs";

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
const AGY_USAGE = ["input_tokens", "output_tokens", "thinking_tokens", "cache_read_tokens", "total_tokens"];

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

// ---------------------------------------------------------------- shapes of a shell command

const HEREDOC = /(?<!<)<<(?!<)-?[ \t]*\\?(['"]?)([A-Za-z_]\w*)\1([^\n]*)(?:\n[\s\S]*?)??(?:\n[ \t]*\2(?![\w-])|$)/g;
/** An escaped character, a quoted string or a comment: what the shell does not read as syntax. */
const NOT_SYNTAX = /\\[\s\S]|("(?:\\[\s\S]|[^"\\])*")|'[^']*'|(?<![^\s;&|(])#[^\n]*/g;

const slashes = (p) => {
  const found = p.replace(/\\+/g, "/").replace(/^\/([a-z])(?=\/)/i, "$1:").replace(/(?<=.)\/+$/, "");
  return /^[a-z]:/i.test(found) ? found.toLowerCase() : found;
};
/** The first word of the command is a `cd` to the folder the shell already starts in. */
const cdToProject = (command, project) => {
  const target = command.match(/^\s*cd\s+(?:--\s+)?("(?:\\.|[^"\\])*"|'[^']*'|(?:\\.|[^\s;&|<>])+)/)?.[1];
  if (!target) return false;
  const bare = /^["']/.test(target) ? target.slice(1, -1) : target.replace(/\\(.)/g, "$1");
  return [".", "./", "$PWD", "${PWD}", "$(pwd)"].includes(bare) || (typeof project === "string" && slashes(bare) === slashes(project));
};

/**
 * The avoidable shapes of a Bash command, as fixed labels: the only trace of a command that reaches a
 * timing file. A loop or a brace list counts only as shell syntax, not inside quotes or a here-document
 * (a `for` of Python is not one); PIPESTATUS and `$?` (exit) also inside double quotes, where the shell expands them.
 */
export const commandShapes = (command, project) => {
  if (typeof command !== "string") return [];
  const outer = command.replace(HEREDOC, "$3");
  const syntax = outer.replace(NOT_SYNTAX, "Q");
  return [
    cdToProject(command, project) && "cd",
    /(?:^\s*|[\n;&|({]\s*|\b(?:do|then|else)\s+)(?:for|while|until)\b[\s\S]*?[;\n]\s*do\b/.test(syntax) && "loop",
    /(?<!\$)\{[^{}\s;]*,[^{}\s;]*\}/.test(syntax) && "brace",
    /PIPESTATUS/.test(outer.replace(NOT_SYNTAX, "$1")) && "pipestatus",
    /\$\?/.test(outer.replace(NOT_SYNTAX, "$1")) && "exit",
  ].filter(Boolean);
};

// ---------------------------------------------------------------- the timing file

/**
 * The tokens of each model of a session, with the cache writes apart by lifetime (their prices differ).
 * Left out when a model lacks one of the numbers.
 */
const modelUsageOf = (modelUsage) => {
  const models = Object.entries(modelUsage ?? {}).map(([name, m]) => ({
    model: word(name.replace(/\[1m\]$/, "")),
    input: m?.inputTokens,
    output: m?.outputTokens,
    cache_read: m?.cacheReadInputTokens,
    cache_write_5m: m?.cacheCreationEphemeral5mInputTokens,
    cache_write_1h: m?.cacheCreationEphemeral1hInputTokens,
  }));
  return models.length && models.every((m) => Object.values(m).slice(1).every(Number.isFinite)) ? models : undefined;
};

/** What one event of `agy` leaves in the timing file: like compactEvent, only listed fields. */
const agyEvent = (e, t, state) => {
  if (e.event === "init") {
    if (typeof e.init?.cwd === "string") state.cwd = e.init.cwd;
    return { t, type: "agy.init" };
  }
  if (e.event === "result") {
    return { t, type: "agy.result", status: word(e.result?.status), usage: numbers(e.result?.usage, AGY_USAGE), permission_denials: Array.isArray(e.result?.denied_actions) ? e.result.denied_actions.length : 0 };
  }
  const s = e.event === "step_update" ? e.step_update : null;
  if (!s) return { t, type: word(`agy.${e.event}`) ?? "text" };
  const id = Number.isInteger(s.step_index) ? `agy-${s.step_index}` : undefined;
  const tool = word(s.tool_name ?? s.tool_info?.name);
  const denied = s.state === "ERROR" && PERMISSION_DENIED.test(s.tool_info?.error?.message ?? "");
  // The shapes are of a Bash command: on Windows agy runs PowerShell.
  const shapes = denied && tool === "run_command" && !WINDOWS_PATH.test(state.cwd ?? "") ? commandShapes(s.tool_info?.parameters?.CommandLine, state.cwd) : [];
  return {
    t,
    type: "agy.step",
    index: Number.isInteger(s.step_index) ? s.step_index : undefined,
    state: word(s.state),
    step: word(s.step_type),
    tool,
    ...numbers(s, ["duration_seconds"]),
    usage: numbers(s.usage, AGY_USAGE),
    subagents: s.subagent_info?.subagents?.map((a) => word(a?.type_name) ?? "subagent"),
    ...(denied ? { subtype: "permission_denied", tool_use_id: id, tool_use: [{ id, name: tool, shapes: shapes.length ? shapes : undefined }] } : {}),
  };
};

/**
 * What one stdout line leaves in the timing file, `t` ms after the step started. Only listed fields.
 * `state` carries the project folder of the session from its init event to the commands that follow.
 */
export const compactEvent = (line, t, state = {}) => {
  let e = null;
  try {
    e = JSON.parse(line);
  } catch {
    // not JSON: only its arrival counts
  }
  const type = word(e?.type);
  if (!type) return typeof e?.event === "string" ? agyEvent(e, t, state) : { t, type: "text" };
  if (type === "system" && e.subtype === "init" && typeof e.cwd === "string") state.cwd = e.cwd;
  const shapes = (c) => {
    const found = c.name === "Bash" ? commandShapes(c.input?.command, state.cwd) : [];
    return found.length ? found : undefined;
  };
  const content = Array.isArray(e.message?.content) ? e.message.content : [];
  const uses = content
    .filter((c) => c?.type === "tool_use")
    .map((c) => ({ id: word(c.id), name: word(c.name), subagent_type: c.name === "Agent" || c.name === "Task" ? word(c.input?.subagent_type) : undefined, shapes: shapes(c) }));
  const results = content.filter((c) => c?.type === "tool_result").map((c) => ({ id: word(c.tool_use_id), is_error: c.is_error === true }));
  // JSON.stringify leaves the undefined fields out.
  return {
    t,
    type,
    parent: word(e.parent_tool_use_id),
    tool_use: uses.length ? uses : undefined,
    tool_result: results.length ? results : undefined,
    ...(type === "assistant" ? { message_id: word(e.message?.id), usage: numbers(e.message?.usage, CLAUDE_USAGE) } : {}),
    ...(type === "system" && e.subtype === "permission_denied" ? { subtype: "permission_denied", tool_use_id: word(e.tool_use_id) } : {}),
    ...(type === "result" ? { ...numbers(e, ["num_turns", "total_cost_usd", "duration_ms"]), session_usage: sessionUsage(e.modelUsage), model_usage: modelUsageOf(e.modelUsage) } : {}),
    // Its presence also says that this file records the refusals.
    ...(type === "result" && Array.isArray(e.permission_denials) ? { permission_denials: e.permission_denials.length } : {}),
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
  const state = {};
  const lines = lineSplitter((line) => {
    try {
      fs.writeSync(fd, `${JSON.stringify(compactEvent(line, Date.now() - started, state))}\n`);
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

/**
 * Antigravity: a subagent runs on its own (its step ends at once), so neither the waiting nor the
 * model's own time can be told apart. The tokens here are those of the main session, summed from the
 * steps (a subagent's are not in the stream: see subagentTokens), and there is no price: the tokens
 * stand where Claude shows US$.
 */
const antigravityStep = (events, wall) => {
  const calls = new Map(); // step index -> span of a tool step
  const usage = new Map();
  const subagents = new Map();
  for (const e of events) {
    if (e.type !== "agy.step") continue;
    if (e.usage) usage.set(e.index, e.usage);
    if (e.subagents) subagents.set(e.index, e.subagents.length);
    if (e.step !== "tool") continue;
    if (!calls.has(e.index)) calls.set(e.index, { tool: e.tool, start: e.t, end: wall });
    if (e.state !== "ACTIVE") calls.get(e.index).end = e.t;
  }
  const tokens = (k) => (usage.size ? [...usage.values()].reduce((total, u) => total + (u[k] ?? 0), 0) : NOT_MEASURED);
  const all = [...calls.values()];
  return {
    tool_s: union(all.map((c) => [c.start, c.end])) / 1000,
    delegations: [...subagents.values()].reduce((a, b) => a + b, 0),
    send_messages: all.filter((c) => c.tool === "send_message").length,
    input_tokens: tokens("input_tokens"),
    cache_read_tokens: tokens("cache_read_tokens"),
    output_tokens: tokens("output_tokens"),
    total_tokens: tokens("total_tokens"),
  };
};

/**
 * The tokens (input plus output) of the subagents of a step, from the copy of their transcripts: 0 for a
 * step that started none, and not measured when one of them was not read to its end.
 */
const subagentTokens = (log, delegations) => {
  const records = copiedSubagents(log)?.subagents;
  if (!records) return delegations === 0 ? 0 : NOT_MEASURED;
  if (records.filter((r) => r.step !== undefined).length !== delegations || !records.every((r) => r.read && r.complete)) return NOT_MEASURED;
  return records.reduce((total, r) => total + r.usage.input_tokens + r.usage.output_tokens, 0);
};

/** The refused commands of the subagents of a step, in the shape the counter of refusals reads. */
const subagentRefusals = (log, cwd) =>
  (copiedSubagents(log)?.subagents ?? []).flatMap((r, i) =>
    (r.calls ?? []).flatMap((c, k) => {
      if (!c.refused) return [];
      const id = `sub-${i}-${k}`;
      const shapes = c.name === "run_command" && !WINDOWS_PATH.test(c.cwd ?? cwd ?? "") ? commandShapes(c.command, cwd) : [];
      return [{ t: 0, type: "agy.step", subtype: "permission_denied", tool_use_id: id, tool_use: [{ id, name: c.name, shapes }] }];
    }),
  );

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
  const antigravity = events.some((e) => String(e.type).startsWith("agy."));
  return {
    ...unknown,
    ...(antigravity ? antigravityStep(events, wall) : codex ? codexStep(events, wall) : claude ? claudeStep(events, wall) : {}),
    wall_s: wall === undefined ? NOT_MEASURED : wall / 1000,
  };
};

// ---------------------------------------------------------------- counters of the token changes

/**
 * USD per million input tokens at list price, one per model the recorded runs used; the other classes
 * are RATIO times that. Input price x ratios gives the recorded cost of every one of those runs. A model
 * that is not here, or a price that changed, leaves the shares "not measured" (see dollars).
 */
const INPUT_PRICE = { "claude-opus-5-5": 4, "claude-opus-5-6": 4, "claude-sonnet-5-5": 2, "claude-haiku-5-5": 0.1 };
const RATIO = { input: 1, output: 5, cache_write_5m: 1.25, cache_write_1h: 2, cache_read: 0.05 };
/** Below this, a cache that reads less than it held is noise, not an expiry. */
const REWRITE_MIN = 5000;

const COUNTERS = [
  ["sub_rewrites", "sub rewrites"], ["sub_rewritten_tokens", "sub rewritten"],
  ["main_rewrites", "main rewrites"], ["main_rewritten_tokens", "main rewritten"],
  ["refused", "refused"], ["refused_cd", "cd"], ["refused_loop", "loop"], ["refused_brace", "brace list"], ["refused_pipestatus", "PIPESTATUS"], ["refused_exit", "$?"],
  ["share_cache_write", "cost: cache write"], ["share_output", "output"], ["share_cache_read", "cache read"], ["share_input", "input"],
];
const CLASSES = ["cache_write", "output", "cache_read", "input"];

/**
 * The cache an agent had to write again: between two of its requests, what was cached (read plus written)
 * and the next one did not read. One request per message id, with its last usage, in order of arrival.
 */
const rewrites = (events) => {
  const requests = new Map();
  for (const e of events) {
    const u = e.usage;
    if (e.message_id && u && u.input_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens > 0) requests.set(e.message_id, { agent: e.parent ?? "", u });
  }
  if (!requests.size) return {};
  const cached = new Map();
  const found = { sub_rewrites: 0, sub_rewritten_tokens: 0, main_rewrites: 0, main_rewritten_tokens: 0 };
  for (const { agent, u } of requests.values()) {
    const again = (cached.get(agent) ?? 0) - u.cache_read_input_tokens;
    const who = agent ? "sub" : "main";
    if (again > REWRITE_MIN) {
      found[`${who}_rewrites`] += 1;
      found[`${who}_rewritten_tokens`] += again;
    }
    cached.set(agent, u.cache_read_input_tokens + u.cache_creation_input_tokens);
  }
  return found;
};

/**
 * The refused commands and their shapes. A transcript always holds the refusals; a timing file only if
 * it shows one or the count of the result (those of older runs do not: zero would be a guess).
 */
const refusals = (events, transcript) => {
  if (!events.some((e) => e.type === "assistant" || e.type === "agy.step")) return {};
  const denied = events.filter((e) => e.subtype === "permission_denied");
  if (!transcript && !denied.length && !events.some((e) => Number.isInteger(e.permission_denials))) return {};
  const shapes = new Map(events.flatMap((e) => e.tool_use ?? []).map((c) => [c.id, c.shapes ?? []]));
  const having = (label) => denied.filter((d) => shapes.get(d.tool_use_id)?.includes(label)).length;
  return { refused: denied.length, refused_cd: having("cd"), refused_loop: having("loop"), refused_brace: having("brace"), refused_pipestatus: having("pipestatus"), refused_exit: having("exit") };
};

/** The cost of a step in USD by token class; null when the list prices do not give the recorded cost. */
const dollars = (events) => {
  const result = events.findLast((e) => e.model_usage);
  if (!(result?.total_cost_usd > 0)) return null;
  const usd = Object.fromEntries(CLASSES.map((c) => [c, 0]));
  for (const m of result.model_usage) {
    if (!Object.hasOwn(INPUT_PRICE, m.model)) return null;
    const of = (k) => (m[k] * RATIO[k] * INPUT_PRICE[m.model]) / 1e6;
    usd.input += of("input");
    usd.output += of("output");
    usd.cache_read += of("cache_read");
    usd.cache_write += of("cache_write_5m") + of("cache_write_1h");
  }
  const computed = Object.values(usd).reduce((a, b) => a + b, 0);
  return Math.abs(computed - result.total_cost_usd) <= result.total_cost_usd / 100 ? usd : null;
};

/** What the events of one step give; a key that is not known is left out. */
const measure = (events, transcript) => {
  const usd = dollars(events);
  return { ...rewrites(events), ...refusals(events, transcript), ...(usd ? { usd } : {}) };
};

/** The counters as reported: the dollars become shares, and every counter not known is NOT_MEASURED. */
const reported = ({ usd, ...found }) => {
  const total = usd && Object.values(usd).reduce((a, b) => a + b, 0);
  const shares = usd ? Object.fromEntries(CLASSES.map((c) => [`share_${c}`, usd[c] / total])) : {};
  return Object.fromEntries(COUNTERS.map(([key]) => [key, found[key] ?? shares[key] ?? NOT_MEASURED]));
};

/** The counters of the events of one step; `transcript` when they are all of its transcript. */
export const stepCounters = (events, { transcript = false } = {}) => reported(measure(events, transcript));

/** Counts and dollars add up before the shares; one step without a value leaves the total without it. */
const totalCounters = (steps) => {
  const sum = (values) => (values.length && values.every((v) => v !== undefined) ? values.reduce((a, b) => a + b, 0) : undefined);
  const usd = steps.length && steps.every((s) => s.usd) ? Object.fromEntries(CLASSES.map((c) => [c, sum(steps.map((s) => s.usd[c]))])) : undefined;
  return reported({ ...Object.fromEntries(COUNTERS.map(([key]) => [key, sum(steps.map((s) => s[key]))])), usd });
};

/** The events a transcript would have left in a timing file (without arrival times). */
const transcriptEvents = (file) => {
  if (!fs.existsSync(file)) return [];
  const state = {};
  return fs.readFileSync(file, "utf8").split("\n").map((line) => compactEvent(line, 0, state));
};

/** The counters of one step: from its timing file, and what that one lacks from the transcript beside it. */
const countersOfStep = (dir, step) => {
  const log = path.join(dir, `${step}.jsonl`);
  const events = readEvents(path.join(dir, `${step}.timing.jsonl`));
  // Antigravity: the folder of the session is not in a timing file, so a refusal of a subagent carries none of the shapes.
  const more = events.some((e) => String(e.type).startsWith("agy.")) ? subagentRefusals(log) : [];
  const timing = measure([...events, ...more], false);
  const complete = timing.usd && COUNTERS.every(([key]) => key.startsWith("share_") || key in timing);
  return complete ? timing : { ...measure([...transcriptEvents(log), ...more], true), ...timing };
};

// ---------------------------------------------------------------- the report

/** The columns of a scenario: one of Antigravity shows tokens, of the session and of its subagents, instead of US$. */
const columnsOf = ({ steps }) =>
  steps.some((s) => "total_tokens" in s) ? METRICS.flatMap((m) => (m[0] === "cost_usd" ? [["total_tokens", "tokens (main)"], ["subagent_tokens", "tokens (sub)"]] : [m])) : METRICS;

/** The total of the steps: a metric missing in any of them is not measured, never a partial sum. */
const totalOf = (steps) =>
  Object.fromEntries(
    [...METRICS.map(([key]) => key), ...(steps.some((s) => "total_tokens" in s) ? ["total_tokens", "subagent_tokens"] : [])].map((key) => {
      const values = steps.map((s) => s[key] ?? NOT_MEASURED);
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

/** The agent steps of a scenario folder with their seconds. Harness steps run no agent and are left out. */
const agentSteps = (dir) => {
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
  return seconds;
};

/** The times of the agent steps of one scenario folder and their total. */
export const scenarioTiming = (dir) => {
  const seconds = agentSteps(dir);
  const steps = [...seconds].map(([step, s]) => {
    const timing = stepTiming(readEvents(path.join(dir, `${step}.timing.jsonl`)), s);
    const agy = "total_tokens" in timing ? { subagent_tokens: subagentTokens(path.join(dir, `${step}.jsonl`), timing.delegations) } : {};
    return { step, ...timing, ...agy };
  });
  return { name: path.basename(path.resolve(dir)), steps, total: totalOf(steps) };
};

/** The counters of the agent steps of one scenario folder and their total. */
export const scenarioCounters = (dir) => {
  const found = [...agentSteps(dir).keys()].map((step) => ({ step, ...countersOfStep(dir, step) }));
  return {
    name: path.basename(path.resolve(dir)),
    steps: found.map(({ step, ...counters }) => ({ step, ...reported(counters) })),
    total: totalCounters(found),
  };
};

/** The scenario folders of a folder: itself, or else the ones inside it. */
export const runFolders = (dir) => {
  if (isRunFolder(dir)) return [dir];
  return fs
    .readdirSync(dir, { withFileTypes: true })
    .filter((e) => e.isDirectory() && isRunFolder(path.join(dir, e.name)))
    .map((e) => e.name)
    .sort()
    .map((name) => path.join(dir, name));
};

const table = (scenario, columns) => {
  const cell = (key, v) =>
    v === NOT_MEASURED ? v : key.endsWith("_s") ? v.toFixed(1) : key === "cost_usd" ? v.toFixed(2) : key.startsWith("share_") ? `${(v * 100).toFixed(1)}%` : String(v);
  const rows = [
    ["step", ...columns.map(([, title]) => title)],
    ...[...scenario.steps, { ...scenario.total, step: "total" }].map((s) => [s.step, ...columns.map(([key]) => cell(key, s[key] ?? NOT_MEASURED))]),
  ];
  const widths = rows[0].map((_, i) => Math.max(...rows.map((r) => r[i].length)));
  const line = (r) => `| ${r.map((c, i) => (i ? c.padStart(widths[i]) : c.padEnd(widths[i]))).join(" | ")} |`;
  return [line(rows[0]), line(widths.map((w) => "-".repeat(w))), ...rows.slice(1).map(line)].join("\n");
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
  const folders = runFolders(dir);
  const scenarios = folders.map(scenarioTiming);
  const counters = folders.map(scenarioCounters);
  const sections = scenarios.map((s, i) => [`## ${s.name}`, table(s, columnsOf(s)), table(counters[i], COUNTERS)].join("\n\n"));
  if (given.values.json) console.log(JSON.stringify({ scenarios, counters }, null, 2));
  else console.log(sections.length ? sections.join("\n\n") : `${dir}: ${NOT_MEASURED} (no steps.json and no timing file)`);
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
