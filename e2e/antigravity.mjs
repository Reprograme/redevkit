// The Antigravity side of an E2E run: its default model, the permission rules of the session, the copy
// of what its subagents ran, and the events of `agy -p --output-format stream-json`, read as the events
// the checks already read.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { antigravityRules } from "../src/core/runtime-config.js";

/** The owner's choice for the E2E: Neon plans, Helium executes. */
export const ANTIGRAVITY_MODEL = "gemini-pro-orchestrator-neon";

// ---------------------------------------------------------------- permissions

/**
 * The entries of the harness's tool list that antigravityRules has no form for, and what stands for
 * each one. Any other entry it refuses stops the run: nothing is left out in silence.
 */
export const UNCONVERTED = {
  "Bash(mv memory-bank/*)": { coveredBy: "Bash(mv *)", why: "covered by Bash(mv *)" },
  // The preview steps. A rule for any command would approve everything, so only the commands that
  // redevkit-preview names for Windows are listed. With a pipe, a variable or a redirection they are
  // still denied there: the rules of Windows leave those characters out.
  "PowerShell(*)": {
    entries: [
      "PowerShell(Start-Process *)", "PowerShell(Set-Content *)", "PowerShell(New-Item *)", "PowerShell(Get-Process *)",
      "PowerShell(Get-NetTCPConnection *)", "PowerShell(Get-Content *)", "PowerShell(Get-Item *)", "PowerShell(Test-Path *)",
      "Bash(curl.exe *)", "Bash(curl *)", "Bash(taskkill *)",
    ],
    why: "any command is not granted: only the commands redevkit-preview names for Windows",
  },
};

/**
 * The rules of a session from a tool list of the harness: { rules, notes }. Only the command entries
 * make rules (`--mode accept-edits` covers the file tools); `notes` says what stands for an entry
 * without a rule of its own.
 */
export const sessionRules = (tools, { platform = process.platform } = {}) => {
  const notes = [];
  const commands = tools
    .filter((t) => /^(?:Bash|PowerShell)\(/.test(t))
    .flatMap((entry) => {
      const other = UNCONVERTED[entry];
      if (!other) return [entry];
      if (other.coveredBy && !tools.includes(other.coveredBy)) throw new Error(`no Antigravity rule for ${entry}: ${other.coveredBy} is not in the list`);
      notes.push(`no rule for ${entry}: ${other.why}`);
      return other.entries ?? [];
    });
  return { rules: [...new Set(antigravityRules(commands, { platform }))], notes: [...new Set(notes)] };
};

// ---------------------------------------------------------------- the folder of agy

/** The user folder agy keeps its data in, from the environment the agent ran with. */
const agyDir = (env) => path.join((process.platform === "win32" ? env.USERPROFILE : env.HOME) || os.homedir(), ".gemini", "antigravity-cli");

/**
 * How many `permissions.allow` entries the user's global settings of agy hold: they apply to a run
 * too. 0 without the file or the list, null when it cannot be read. Nothing else of the file is kept.
 */
export const globalPermissions = (env = process.env) => {
  try {
    const allow = JSON.parse(fs.readFileSync(path.join(agyDir(env), "settings.json"), "utf8").replace(/^\uFEFF/, ""))?.permissions?.allow;
    return Array.isArray(allow) ? allow.length : 0;
  } catch (e) {
    return e.code === "ENOENT" ? 0 : null;
  }
};

// ---------------------------------------------------------------- the transcripts of the subagents

const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
/** The id of a conversation, where the result of a spawn call names one. */
const CHILD_ID = /(?:brain[\\/]+|conversation[ _]?id["']?\s*[:=]\s*["']?)([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/gi;

const sameFile = (a, b) => {
  const plain = (p) => (process.platform === "win32" ? path.resolve(p).toLowerCase() : path.resolve(p));
  return plain(a) === plain(b);
};

/**
 * The transcript of the conversation `id`, the only file of the folder of agy that is opened for it:
 * the path is made from the id, `logUri` (when the stream gave one) must name that same file, and no
 * link below `brain` may lead to it. Throws with the reason.
 */
const readTranscript = (id, env, logUri) => {
  if (!UUID.test(id)) throw new Error("the conversation id is not a UUID");
  const brain = path.join(agyDir(env), "brain");
  const of = (root) => path.join(root, id, ".system_generated", "logs", "transcript.jsonl");
  const file = of(brain);
  if (logUri !== undefined && !sameFile(fileURLToPath(logUri), file)) throw new Error("log_uri names another file");
  if (!fs.lstatSync(file).isFile() || !sameFile(fs.realpathSync.native(file), of(fs.realpathSync.native(brain)))) throw new Error("a link leads to the transcript");
  return fs.readFileSync(file, "utf8");
};

/** A value of `args` in a transcript is JSON inside a string. */
const decoded = (value) => {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value);
  } catch {
    return value;
  }
};

const pathOf = (given) => given.Path ?? given.AbsolutePath ?? given.TargetFile ?? given.SearchPath;

/** What is kept of one tool call of a transcript. */
const keptCall = (c) => {
  const given = Object.fromEntries(Object.entries(c?.args ?? {}).map(([k, v]) => [k, decoded(v)]));
  const name = String(c?.name ?? "tool");
  if (name === "run_command") return { name, command: given.CommandLine, cwd: given.Cwd };
  if (name === "send_command_input") return { name, command: given.Input };
  if (name === "send_message") return { name, recipient: UUID.test(String(given.Recipient)) ? given.Recipient : "other" };
  if (name === "invoke_subagent") {
    const asked = Array.isArray(given.Subagents) ? given.Subagents : [];
    return { name, types: asked.map((a) => String(a?.TypeName ?? a?.type_name ?? a?.Name ?? "subagent")) };
  }
  return { name, path: pathOf(given) };
};

/**
 * What the checks need of one transcript: each tool call (name, command, folder, path, whether it ran
 * or was refused), the models and the tokens. Never a prompt, a message, a thought, the content of a
 * file or the output of a tool. The result of a call is the next GENERIC line. `complete` is false when
 * the transcript does not end in an answer (or in a refusal, which ends a headless turn), when a line
 * cannot be read, when a result cannot be matched to its call, or when a subagent it started cannot be
 * named; `children` are the ones it names, other than the conversations `opened` already.
 */
export const parseTranscript = (text, opened = new Set()) => {
  const calls = [];
  const children = [];
  const models = new Set();
  const usage = { input_tokens: 0, output_tokens: 0, cache_read_tokens: 0 };
  let complete = true;
  let last = null;
  let pending = []; // the calls of the last response
  let results = [];
  const refusedResult = (e) => e.status === "ERROR" && PERMISSION_DENIED.test(String(e.error ?? ""));
  const flush = () => {
    // Several calls of one response: their results carry no id, so they match only when all are alike.
    const alike = new Set(results.map((r) => `${r.status} ${refusedResult(r)}`)).size < 2;
    if (results.length !== pending.length || !alike) complete = false;
    else {
      pending.forEach((call, i) => {
        Object.assign(call, { answered: true, error: results[i].status === "ERROR", refused: refusedResult(results[i]) });
      });
    }
    // The ids a spawn call named, in its result.
    const spawns = pending.filter((c) => c.name === "invoke_subagent" || c.name === "define_subagent");
    if (spawns.length) {
      const ids = [...new Set(results.flatMap((r) => [...String(r.content ?? "").matchAll(CHILD_ID)].map((m) => m[1])))].filter((id) => !opened.has(id));
      const types = spawns.flatMap((c) => c.types ?? []);
      ids.forEach((id, i) => children.push({ id, type: types[i] ?? "subagent" }));
      // define_subagent only defines: it is accounted for by the invoke_subagent that runs it.
      const asked = spawns.filter((c) => c.name === "invoke_subagent").reduce((n, c) => n + Math.max(1, c.types.length), 0);
      if (ids.length < asked) complete = false;
    }
    pending = [];
    results = [];
  };
  for (const line of String(text).split("\n")) {
    if (!line.trim()) continue;
    let e = null;
    try {
      e = JSON.parse(line);
    } catch {
      complete = false;
      last = null;
      continue;
    }
    last = e;
    if (e?.source !== "MODEL") continue;
    if (e.type === "GENERIC") results.push(e);
    if (e.type !== "PLANNER_RESPONSE") continue;
    flush();
    if (typeof e.model === "string") models.add(e.model);
    for (const k of Object.keys(usage)) if (Number.isFinite(e[k])) usage[k] += e[k];
    for (const c of e.tool_calls ?? []) {
      const call = keptCall(c);
      if (call.name === "run_command" && typeof call.command !== "string") complete = false;
      calls.push(call);
      pending.push(call);
    }
  }
  flush();
  const ended = last?.source === "MODEL" && (last.type === "GENERIC" ? refusedResult(last) : last.type === "PLANNER_RESPONSE" && last.status === "DONE" && !last.tool_calls?.length);
  // A definition that no call ran, and that named no id, leaves what it did unknown.
  const defined = calls.some((c) => c.name === "define_subagent") && !calls.some((c) => c.name === "invoke_subagent") && !children.length;
  return { complete: complete && ended && !defined, models: [...models], usage, calls, children };
};

/** The file that holds, beside the log of a step, what was copied of its subagents' transcripts. */
export const subagentsFile = (logFile) => `${logFile.replace(/\.jsonl$/, "")}.subagents.json`;

/** What was copied for the step of a log, or null. */
export const copiedSubagents = (logFile) => {
  try {
    const value = JSON.parse(fs.readFileSync(subagentsFile(logFile), "utf8"));
    return Array.isArray(value?.subagents) ? value : null;
  } catch {
    return null;
  }
};

/**
 * Copies beside the log of a step what the checks need of the transcript of each subagent its stream
 * started, and of the ones those started. A transcript that cannot be read is recorded as such.
 */
export const copySubagents = (logFile, { env = process.env } = {}) => {
  const file = subagentsFile(logFile);
  fs.rmSync(file, { force: true });
  const events = fs
    .readFileSync(logFile, "utf8")
    .split("\n")
    .flatMap((l) => {
      try {
        return l.startsWith("{") ? [JSON.parse(l)] : [];
      } catch {
        return [];
      }
    });
  const steps = new Map(); // step_index -> the subagents of its last state
  for (const e of events) {
    const s = e?.event === "step_update" ? e.step_update : null;
    if (s?.step_type === "subagent") steps.set(s.step_index, s.subagent_info?.subagents ?? []);
  }
  const records = [];
  const opened = new Set(events.map((e) => e?.conversation_id).filter(Boolean)); // never a conversation twice, nor the main one
  const follow = (where, id, type, logUri) => {
    const record = { ...where, id: UUID.test(String(id)) ? id : null, type: String(type ?? "subagent") };
    records.push(record);
    let parsed;
    try {
      const text = readTranscript(String(id), env, logUri);
      opened.add(id);
      parsed = parseTranscript(text, opened);
    } catch (e) {
      // The code or our own reason: the message of a system error holds the path.
      Object.assign(record, { read: false, reason: e.code ?? e.message });
      return;
    }
    const { children, ...kept } = parsed;
    Object.assign(record, { read: true, ...kept });
    for (const child of children) if (!opened.has(child.id)) follow({ parent: id }, child.id, child.type);
  };
  for (const [step, agents] of steps) {
    agents.forEach((a, n) => {
      // Without its log_uri the stream does not say which file is its transcript.
      if (a?.conversation_id !== undefined && typeof a.log_uri === "string") follow({ step, n }, a.conversation_id, a.type_name, a.log_uri);
    });
  }
  if (records.length) fs.writeFileSync(file, `${JSON.stringify({ subagents: records }, null, 2)}\n`);
};

// ---------------------------------------------------------------- events

/** The error of a tool call that the permission system refused. */
export const PERMISSION_DENIED = /permission check failed/i;
/** A working folder of Windows, where agy runs commands in PowerShell. */
export const WINDOWS_PATH = /^(?:[a-z]:|\\\\)/i;

/** The names of the file tools, as the checks know them. */
const FILE_TOOLS = { read_file: "Read", write_file: "Write", edit_file: "Edit", multi_replace_file_content: "Edit", replace_file_content: "Edit", sed_file: "Edit", notebook_edit: "Edit" };
/** Tools that start agents of their own, whose work neither the stream nor a transcript shows. */
const UNSEEN_TOOLS = new Set(["run_workflow", "swarm"]);

/** True for the events of `agy`, which name themselves with `event` where the others use `type`. */
export const isAntigravity = (events) => events.some((e) => typeof e?.event === "string" && e.type === undefined);

/**
 * The stream of one `agy -p` call as the events of a Claude transcript: the init, one tool_use and its
 * tool_result for each tool step, an Agent call for each subagent followed by the calls of `copied`
 * (what copySubagents took from its transcript, under `parent_tool_use_id`), and the result, whose text
 * is the last message (`response` joins every message). A `system/unseen` event stands for what cannot
 * be seen: a subagent whose transcript is missing or not complete, a workflow.
 */
export const fromAntigravity = (events, copied = null) => {
  const init = events.find((e) => e.event === "init");
  const result = events.findLast((e) => e.event === "result")?.result;
  const out = [];
  if (init) {
    const { cwd, model, tools = [], permission_mode: permissionMode } = init.init ?? {};
    // The checks know the delegation tool by Claude's name.
    out.push({ type: "system", subtype: "init", conversation_id: init.conversation_id, cwd, model, permissionMode, tools: tools.map((t) => (t === "invoke_subagent" ? "Agent" : t)) });
  }
  const shell = WINDOWS_PATH.test(init?.init?.cwd ?? "") ? "PowerShell" : "Bash";
  const calls = new Map(); // step_index -> the last state of a tool or subagent step
  const texts = new Map(); // step_index -> the text of an agent message
  for (const e of events) {
    const s = e.event === "step_update" ? e.step_update : null;
    if (!s) continue;
    if (s.step_type === "tool" || s.step_type === "subagent") calls.set(s.step_index, s);
    else if (s.step_type === "agent_response" && s.text_delta) texts.set(s.step_index, (texts.get(s.step_index) ?? "") + s.text_delta);
  }
  const refused = [];
  const records = copied?.subagents ?? [];
  // The conversations whose work is here: a message to another one may have set it to work again.
  const known = new Set([init?.conversation_id, ...records.filter((r) => r.read).map((r) => r.id)]);
  const unseen = (...names) => out.push({ type: "system", subtype: "unseen", names });
  const of = (parent) => (parent ? { parent_tool_use_id: parent } : {});
  const use = (id, name, input, parent) => out.push({ type: "assistant", ...of(parent), message: { content: [{ type: "tool_use", id, name, input }] } });
  const answer = (id, content, isError, parent) => out.push({ type: "user", ...of(parent), message: { content: [{ type: "tool_result", tool_use_id: id, is_error: isError, content }] } });
  const deny = (id, toolName, parent) => {
    out.push({ type: "system", subtype: "permission_denied", ...of(parent), tool_name: toolName, tool_use_id: id });
    refused.push({ tool_name: toolName, tool_use_id: id });
  };
  const call = (id, name, { command, input, cwd, path: file }, parent) => {
    const isShell = name === "run_command" || name === "send_command_input";
    const toolName = isShell ? shell : (FILE_TOOLS[name] ?? name);
    use(id, toolName, isShell ? { command: command ?? input, ...(cwd ? { cwd } : {}) } : FILE_TOOLS[name] ? { file_path: file } : { path: file }, parent);
    return toolName;
  };
  /** The calls of one subagent, under the Agent call `parent`, and those of the subagents it started. */
  const inside = (record, parent, type) => {
    if (!record?.read || !record.complete) unseen(type);
    if (!record?.read) return;
    record.calls.forEach((c, k) => {
      if (c.name === "invoke_subagent") return; // shown by its children, below
      if (c.name === "send_message" && !known.has(c.recipient)) unseen("send_message");
      if (UNSEEN_TOOLS.has(c.name)) unseen(c.name);
      const id = `${parent}-c${k}`;
      const toolName = call(id, c.name, c, parent);
      if (c.answered) answer(id, "", c.error === true, parent);
      if (c.refused) deny(id, toolName, parent);
    });
    records.filter((r) => r.parent !== undefined && r.parent === record.id).forEach((child, m) => {
      use(`${parent}-s${m}`, "Agent", { subagent_type: child.type }, parent);
      inside(child, `${parent}-s${m}`, child.type);
    });
  };
  const subagentSteps = [...calls.values()].filter((s) => s.step_type === "subagent").length;
  for (const [index, s] of calls) {
    const id = `agy-${index}`;
    const done = s.state !== "ACTIVE";
    const error = s.tool_info?.error?.message;
    const failed = s.state === "ERROR" || error !== undefined;
    if (s.step_type === "subagent") {
      const agents = s.subagent_info?.subagents ?? [];
      if (!agents.length) unseen("subagent");
      agents.forEach((a, n) => {
        use(`${id}-${n}`, "Agent", { subagent_type: a.type_name, prompt: a.initial_prompt });
        if (done) answer(`${id}-${n}`, error ?? "", failed);
        inside(records.find((r) => r.step === index && r.n === n), `${id}-${n}`, a.type_name ?? "subagent");
      });
      continue;
    }
    const name = s.tool_name ?? s.tool_info?.name ?? "tool";
    const given = s.tool_info?.parameters ?? {};
    if (UNSEEN_TOOLS.has(name) || (name === "define_subagent" && !subagentSteps)) unseen(name);
    if (name === "send_message" && !known.has(given.Recipient)) unseen(name);
    const toolName = call(id, name, { command: given.CommandLine, input: given.Input, cwd: given.Cwd, path: pathOf(given) });
    if (!done) continue;
    answer(id, error ?? s.tool_info?.output ?? "", failed);
    if (failed && PERMISSION_DENIED.test(error ?? "")) deny(id, toolName);
  }
  if (result) {
    const lastCall = Math.max(-1, ...calls.keys());
    const last = [...texts].filter(([i]) => i > lastCall).sort((a, b) => a[0] - b[0]).map(([, t]) => t).join("");
    // `denied_actions` may name a refusal that no tool step of this stream shows.
    const others = (result.denied_actions ?? []).slice(refused.length).map((d) => ({ tool_name: d.display_name ?? d.action }));
    out.push({
      type: "result",
      result: last.trim() ? last : (result.response ?? ""),
      status: result.status ?? null,
      ...(result.error ? { error: result.error } : {}),
      conversation_id: result.conversation_id,
      usage: result.usage,
      permission_denials: [...refused, ...others],
    });
  }
  return out;
};
