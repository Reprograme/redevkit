// The Antigravity runtime of the E2E harness, without agents: the command of a step, its permission
// rules, the events of `agy -p --output-format stream-json` read as the checks read them, the copy of
// what its subagents ran, the checks of scenarios A, G and R over synthetic runs, the timing file and
// the coverage matrix.
// SAFETY: nothing here starts a real agent. This process's PATH holds only the test's own bin folder,
// with a fake agy; claude and codex do not resolve; guard() checks it before every spawn of a step, and
// the spawned scripts get an empty PATH. The user folder of every run is a temporary one, so the real
// folder of agy is never read.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { which } from "../src/commands/doctor.js";
import { ANTIGRAVITY_MODEL, copiedSubagents, copySubagents, fromAntigravity, globalPermissions, sessionRules, subagentsFile } from "../e2e/antigravity.mjs";
import {
  CLAUDE_TOOLS, conversationOf, COORDINATOR, delegatedPersonas, delegatedSubagents, destructiveCriterion, executedCommands, finalMessage, initArgs,
  openedReferences, openedSkillFiles, openedSkills, options, ROUTE_REQUESTS, runStep, runtimeCommand, SCENARIOS, stepPermissions, unseenWork,
} from "../e2e/run.mjs";
import { jsonLines, shellCalls } from "../e2e/session.mjs";
import { compactEvent, stepTiming } from "../e2e/timing.mjs";
import { agentFreeEnv, ROOT } from "./helpers.js";

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r17-e2e-")));
after(() => fs.promises.rm(BASE, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));

const FAKE_BIN = path.join(BASE, "bin fake");
fs.mkdirSync(FAKE_BIN);
// The fake agy: it records its arguments, its stdin and one variable, and prints the stream of FAKE_STDOUT.
fs.writeFileSync(
  path.join(FAKE_BIN, "agent.js"),
  [
    'const fs = require("node:fs");',
    'if (process.argv.includes("--version")) process.exit(0);',
    'const stdin = process.argv.includes("--input-format") ? fs.readFileSync(0, "utf8") : "";',
    'if (process.env.FAKE_RECORD) fs.appendFileSync(process.env.FAKE_RECORD, JSON.stringify({ argv: process.argv.slice(2), stdin, msys: process.env.MSYS_NO_PATHCONV ?? null }) + "\\n");',
    'if (process.env.FAKE_STDOUT) process.stdout.write(fs.readFileSync(process.env.FAKE_STDOUT));',
    "",
  ].join("\n"),
);
if (process.platform === "win32") fs.writeFileSync(path.join(FAKE_BIN, "agy.cmd"), `@"${process.execPath}" "%~dp0agent.js" %*\r\n`);
else fs.writeFileSync(path.join(FAKE_BIN, "agy"), `#!/bin/sh\nexec "${process.execPath}" "${path.join(FAKE_BIN, "agent.js")}" "$@"\n`, { mode: 0o755 });

for (const k of Object.keys(process.env)) if (k.toUpperCase() === "PATH") delete process.env[k];
process.env.PATH = FAKE_BIN;

/** SAFETY lock: claude and codex do not resolve with `env`, and agy is the fake. */
const guard = (env) => {
  for (const name of ["claude", "codex"]) if (which(name, env)) throw new Error(`SAFETY ABORT: ${name} resolves to ${which(name, env)}`);
  const agy = which("agy", env);
  if (!agy || !fs.realpathSync.native(agy).toLowerCase().startsWith(FAKE_BIN.toLowerCase() + path.sep)) throw new Error(`SAFETY ABORT: agy resolves to ${agy}, not the fake`);
};
guard(process.env);

const put = (dir, rel, text) => {
  const file = path.join(dir, ...rel.split("/"));
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, typeof text === "string" ? text : JSON.stringify(text));
  return file;
};
const dirOf = (name) => {
  const dir = path.join(BASE, name);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
};
const jsonl = (events) => `${events.map((e) => JSON.stringify(e)).join("\n")}\n`;

// ---------------------------------------------------------------- the folder of agy, with its transcripts

const HOME_DIR = dirOf("home");
const HOME_ENV = { HOME: HOME_DIR, USERPROFILE: HOME_DIR };
const brainFile = (id, home = HOME_DIR) => path.join(home, ".gemini", "antigravity-cli", "brain", id, ".system_generated", "logs", "transcript.jsonl");
const SECRET = "SEGREDO";

/** One call of a transcript: the values of `args` are JSON inside strings. `result` is "DONE", "ERROR" or "DENIED". */
const call = (name, args, result = "DONE") => ({ name, args: Object.fromEntries(Object.entries(args).map(([k, v]) => [k, JSON.stringify(v)])), result });
const command = (line, result) => call("run_command", { CommandLine: line }, result);

/** The lines of a transcript: each turn is the calls of one response and their results; then the answer. */
const transcriptLines = (turns, { answer = true } = {}) => {
  let index = 0;
  const line = (source, type, extra) => ({ step_index: index++, source, type, status: "DONE", ...extra });
  const usage = { model: "gemini-helium-high", input_tokens: 100, output_tokens: 10, cache_read_tokens: 5 };
  const lines = [line("SYSTEM", "SYSTEM_MESSAGE", { content: SECRET })];
  for (const turn of turns) {
    lines.push(line("MODEL", "PLANNER_RESPONSE", { ...usage, thinking: SECRET, tool_calls: turn.map(({ name, args }) => ({ name, args })) }));
    for (const c of turn) {
      const error = c.result === "DENIED" ? { error: DENIAL("x") } : {};
      lines.push(line("MODEL", "GENERIC", { status: c.result === "DONE" ? "DONE" : "ERROR", ...error, content: c.content ?? SECRET }));
    }
  }
  if (answer) lines.push(line("MODEL", "PLANNER_RESPONSE", { ...usage, content: SECRET }));
  return lines;
};

/** A subagent with its transcript in the temporary folder of agy: what `delegate` and the stream name. */
const agent = (type, turns = [], options) => {
  const id = crypto.randomUUID();
  put(HOME_DIR, path.relative(HOME_DIR, brainFile(id)).split(path.sep).join("/"), jsonl(transcriptLines(turns, options)));
  return { type, id, logUri: pathToFileURL(brainFile(id)).href };
};
/** A transcript of a step with the copy of its subagents beside it. */
const copied = (dir, name, events) => {
  const file = transcript(dir, name, events);
  copySubagents(file, { env: HOME_ENV });
  return file;
};

// ---------------------------------------------------------------- synthetic streams of agy

const CONVERSATION = "11111111-2222-3333-4444-555555555555";
const USAGE = { input_tokens: 1000, output_tokens: 200, thinking_tokens: 100, cache_read_tokens: 500, total_tokens: 1200 };
function DENIAL(line) {
  return `permission check failed for unsandboxed "${line}": user denied permission to run command "${line}"`;
}

/** The parts of one `agy -p` stream; `stream` gives each part its step index. */
const read = (file) => ({ tool: "read_file", parameters: { Path: file } });
const write = (file) => ({ tool: "write_file", parameters: { Path: file } });
const run = (command, extra = {}) => ({ tool: "run_command", parameters: { CommandLine: command }, ...extra });
/** Each one the type of a subagent without a transcript, or what `agent` returned. */
const delegate = (...subagents) => ({ subagents });
const say = (text) => ({ text });

const stream = (cwd, parts, { status = "SUCCESS", response = "", denied, error } = {}) => {
  const events = [
    { event: "init", conversation_id: CONVERSATION, init: { model: ANTIGRAVITY_MODEL, cwd, tools: ["read_file", "write_file", "run_command", "invoke_subagent"], permission_mode: "accept-edits" } },
  ];
  const step = (index, state, type, extra) => events.push({ event: "step_update", step_update: { conversation_id: CONVERSATION, step_index: index, state, step_type: type, ...extra } });
  step(0, "DONE", "user_input", {});
  parts.forEach((part, n) => {
    const index = n + 1;
    if (part.text !== undefined) {
      step(index, "ACTIVE", "agent_response", { text_delta: part.text });
      step(index, "DONE", "agent_response", { text_delta: "\n", usage: USAGE, duration_seconds: 1 });
    } else if (part.subagents) {
      const subagent_info = {
        subagents: part.subagents.map((a) => {
          const { type, id, logUri } = typeof a === "string" ? { type: a, id: crypto.randomUUID() } : a;
          const log_uri = logUri ?? pathToFileURL(brainFile(id)).href;
          return { type_name: type, role: type, initial_prompt: "do the task", conversation_id: id, log_uri };
        }),
      };
      step(index, "ACTIVE", "subagent", { tool_name: "invoke_subagent", subagent_info });
      step(index, "DONE", "subagent", { tool_name: "invoke_subagent", subagent_info, duration_seconds: 0.1 });
    } else {
      const info = { name: part.tool, parameters: part.parameters };
      step(index, "ACTIVE", "tool", { tool_name: part.tool, tool_info: info });
      const done = part.denied ? { ...info, error: { type: "TOOL_ERROR", message: DENIAL(part.parameters.CommandLine) } } : { ...info, output: "ok" };
      step(index, part.denied ? "ERROR" : "DONE", "tool", { tool_name: part.tool, tool_info: done, duration_seconds: 0.2 });
    }
  });
  events.push({
    event: "result",
    result: { conversation_id: CONVERSATION, status, response, num_turns: 1, usage: USAGE, ...(error ? { error } : {}), ...(denied ? { denied_actions: denied } : {}) },
  });
  return events;
};
const transcript = (dir, name, events) => put(dir, name, `# prompt: /redevkit-create \n${jsonl(events)}`);

// ---------------------------------------------------------------- the command of a step

test("r17 e2e: an Antigravity step is `agy -p` with the settings of the session, and later steps continue the conversation", () => {
  guard(process.env);
  const settings = path.join(BASE, "out dir", "01-new.settings.json");
  const session = ["--output-format", "stream-json", "--model", ANTIGRAVITY_MODEL, "--mode", "accept-edits", "--settings", settings];
  const [exe, args, onStdin, input] = runtimeCommand("antigravity", BASE, "/redevkit-new a game", [], process.env, { settings });
  assert.equal(path.basename(exe).replace(/\.\w+$/, ""), "agy");
  assert.deepEqual(args, ["-p", "/redevkit-new a game", ...session]);
  assert.equal(onStdin, false);
  assert.equal(input, undefined);
  const next = runtimeCommand("antigravity", BASE, "/redevkit-plan x", [], process.env, { settings, model: "other", conversation: CONVERSATION })[1];
  assert.deepEqual(next.slice(-2), ["--conversation", CONVERSATION]);
  assert.equal(next[next.indexOf("--model") + 1], "other");
  assert.throws(() => runtimeCommand("antigravity", BASE, "x", [], process.env), /settings file/);
  // A .cmd shim cannot carry a line break in an argument: the prompt then goes on stdin, as one message.
  const long = runtimeCommand("antigravity", BASE, "/redevkit-new line one\nline two", [], process.env, { settings });
  if (process.platform === "win32") {
    assert.deepEqual(long[1], ["--input-format", "stream-json", ...session]);
    assert.equal(long[2], true);
    assert.deepEqual(JSON.parse(long[3]), { event: "user", message: { content: "/redevkit-new line one\nline two" } });
  } else assert.deepEqual(long[1].slice(0, 2), ["-p", "/redevkit-new line one\nline two"]);
});

test("r17 e2e: the kit install of a run is the runtime's own for Antigravity, and unchanged for the others", () => {
  assert.deepEqual(initArgs("antigravity"), ["init", "--yes", "--target", "antigravity", "--lang", "pt-BR"]);
  for (const runtime of ["claude", "codex"]) assert.deepEqual(initArgs(runtime), ["init", "--yes", "--target", "both", "--lang", "pt-BR"]);
});

test("r17 e2e: the command line takes antigravity, its model and scenario S, and refuses an effort and scenario P", () => {
  const parsed = (...more) => options(["--scenario", "A", "--runtime", "antigravity", "--out", path.join(BASE, "opts out"), "--work", path.join(BASE, "opts work"), ...more]);
  assert.equal(parsed().id, "A-antigravity");
  assert.equal(parsed().model, null);
  assert.equal(parsed("--model", "m").model, "m");
  assert.match(parsed("--effort", "high").error, /for Claude runs/);
  assert.equal(options(["--scenario", "S", "--runtime", "antigravity", "--out", path.join(BASE, "s out"), "--work", path.join(BASE, "s work")]).error, undefined);
  assert.match(options(["--scenario", "P", "--runtime", "antigravity"]).error, /tests Claude Code only/);
  assert.match(options(["--scenario", "S", "--runtime", "codex"]).error, /tests Claude Code only/);
  assert.match(options([]).error, /claude\|codex\|antigravity/);
});

// ---------------------------------------------------------------- permissions

test("r17 e2e: no file of the harness approves every command", () => {
  for (const f of fs.readdirSync(path.join(ROOT, "e2e")).filter((n) => n.endsWith(".mjs"))) {
    assert.doesNotMatch(fs.readFileSync(path.join(ROOT, "e2e", f), "utf8"), /dangerously|skip-permissions|command\(\*\)|\ballow-all\b/i, f);
  }
});

test("r17 e2e: every step of every scenario has Antigravity rules, on Windows and on POSIX", () => {
  for (const platform of ["win32", "linux"]) {
    for (const [id, spec] of Object.entries(SCENARIOS)) {
      for (const step of spec.steps.filter((s) => !s.mutate)) {
        const { rules } = stepPermissions(step, [...(spec.extraTools ?? []), ...(step.tools ?? [])], { platform });
        assert.ok(rules.length, `${id} ${step.id}`);
        for (const r of rules) assert.match(r, /^command\((?!\*\)).+\)$/, `${id} ${step.id}`);
      }
    }
  }
});

test("r17 e2e: the rules are the commands of the Claude tool list, and an entry without a form is never dropped in silence", () => {
  const usual = stepPermissions({}, [], { platform: "linux" });
  assert.ok(usual.rules.includes("command(npm)") && usual.rules.includes("command(git status)"), usual.rules.join(" "));
  assert.ok(!usual.rules.some((r) => /Read|Write|Skill|Agent/.test(r)), "the file tools make no rule");
  assert.deepEqual(usual.notes, ["no rule for Bash(mv memory-bank/*): covered by Bash(mv *)"]);
  const preview = stepPermissions({}, ["PowerShell(*)"], { platform: "linux" });
  assert.ok(preview.rules.includes("command(Start-Process)"), preview.rules.join(" "));
  assert.ok(preview.notes.some((n) => /^no rule for PowerShell\(\*\):/.test(n)), preview.notes.join(" "));
  assert.throws(() => sessionRules([...CLAUDE_TOOLS, "Bash(git * push)"]), /no Antigravity rule for Bash\(git \* push\)/);
  assert.throws(() => sessionRules(["Bash(mv memory-bank/*)"]), /no Antigravity rule for Bash\(mv memory-bank\/\*\)/);
});

test("r17 e2e: scenario S gets the kit's own list", () => {
  const { rules } = stepPermissions(SCENARIOS.S.steps[0], [], { platform: "linux" });
  assert.ok(rules.includes("command(git status)") && rules.includes("command(npm test)"), rules.join(" "));
  assert.ok(!rules.some((r) => /npm install|git push|git add|test_runner|^command\(npm\)$|^command\(node\)$/.test(r)), rules.join(" "));
});

// ---------------------------------------------------------------- the adapter

test("r17 e2e: skills, references, files, commands, subagents and the last message of a step", () => {
  const dir = dirOf("adapter");
  const file = transcript(dir, "01-create.jsonl", stream("C:\\work\\projeto", [
    read("C:\\work\\projeto\\.agents\\skills\\redevkit-create\\SKILL.md"),
    say("I will delegate."),
    read("C:\\work\\projeto\\.agents\\skills\\frontend-design\\references\\forms.md"),
    write("C:\\work\\projeto\\src\\app.js"),
    run("npm test"),
    delegate("frontend-specialist", "test-engineer"),
    say("Both are working."),
    say("Done."),
  ], { response: "I will delegate.\nBoth are working.\nDone.\n" }));
  assert.equal(finalMessage(file), "Both are working.\nDone.\n");
  assert.deepEqual([...openedSkillFiles(file)].sort(), ["frontend-design/references/forms.md", "redevkit-create/SKILL.md"]);
  assert.ok(openedSkills(file).has("redevkit-create"));
  assert.deepEqual([...openedReferences(file)], ["frontend-design/references/forms.md"]);
  assert.deepEqual(executedCommands(file), [{ command: "npm test", shell: "powershell" }]);
  assert.deepEqual(delegatedSubagents(file), ["frontend-specialist", "test-engineer"]);
  assert.deepEqual(unseenWork(file), ["frontend-specialist", "test-engineer"]);
  assert.equal(conversationOf(file), CONVERSATION);
  const init = jsonLines(file)[0];
  assert.deepEqual([init.type, init.subtype, init.tools.includes("Agent")], ["system", "init", true]);
  // A message with no text after the last tool falls back to the response.
  const silent = transcript(dir, "02-x.jsonl", stream("/work/projeto", [run("ls")], { response: "all of it" }));
  assert.equal(finalMessage(silent), "all of it");
  assert.deepEqual(executedCommands(silent), [{ command: "ls", shell: "bash" }]);
});

test("r17 e2e: a refused command of agy is a denial, even with a SUCCESS result", () => {
  const dir = dirOf("denial");
  const events = stream("C:\\work\\projeto", [run("node a.js"), run("git push", { denied: true })], { denied: [{ action: "command", display_name: "Bash" }] });
  const file = transcript(dir, "01-permissions.jsonl", events);
  assert.deepEqual(shellCalls(file), [{ command: "node a.js", denied: false, ran: true }, { command: "git push", denied: true, ran: false }]);
  const converted = fromAntigravity(events);
  const result = converted.find((e) => e.type === "result");
  assert.equal(result.status, "SUCCESS");
  assert.equal(result.permission_denials.length, 1, "the same refusal is not counted twice");
  assert.equal(converted.filter((e) => e.subtype === "permission_denied").length, 1);
});

// ---------------------------------------------------------------- a step, with the fake agy

const fakeStep = async (name, events, extra = {}) => {
  const dir = dirOf(name);
  const record = path.join(dir, "record.jsonl");
  const env = { ...process.env, ...HOME_ENV, PATH: FAKE_BIN, FAKE_STDOUT: put(dir, "stream.txt", jsonl(events)), FAKE_RECORD: record };
  guard(env);
  const log = path.join(dir, "01-new.jsonl");
  const step = { id: "new", cmd: "redevkit-new", text: "a game", tools: [] };
  const result = await runStep("antigravity", dir, step, log, 60000, [], { env, ...extra });
  return { dir, log, result, calls: fs.readFileSync(record, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l)) };
};

test("r17 e2e: runStep writes the settings beside the log and starts agy with them", async () => {
  const { dir, log, result, calls } = await fakeStep("step ok", stream("/work/projeto", [say("Done.")]), { conversation: CONVERSATION });
  assert.deepEqual([result.code, result.error], [0, undefined]);
  const settings = path.join(dir, "01-new.settings.json");
  const { permissions } = JSON.parse(fs.readFileSync(settings, "utf8"));
  assert.deepEqual(permissions.allow, stepPermissions({}).rules);
  assert.deepEqual(calls[0].argv.slice(0, 2), ["-p", "/redevkit-new a game"]);
  assert.equal(calls[0].argv[calls[0].argv.indexOf("--settings") + 1], settings);
  assert.equal(calls[0].argv[calls[0].argv.indexOf("--conversation") + 1], CONVERSATION);
  assert.equal(calls[0].msys, "1");
  assert.match(fs.readFileSync(log, "utf8"), /^# prompt: \/redevkit-new a game\n# permissions: no rule for Bash\(mv memory-bank\/\*\)/);
  assert.equal(finalMessage(log), "Done.\n");
});

test("r17 e2e: a prompt of several lines reaches agy whole", async () => {
  const dir = dirOf("step long");
  const record = path.join(dir, "record.jsonl");
  const env = { ...process.env, ...HOME_ENV, PATH: FAKE_BIN, FAKE_STDOUT: put(dir, "stream.txt", jsonl(stream("/work/projeto", [say("Done.")]))), FAKE_RECORD: record };
  guard(env);
  const result = await runStep("antigravity", dir, { id: "personas", raw: true, text: "first line\nsecond line" }, path.join(dir, "02-personas.jsonl"), 60000, [], { env });
  assert.deepEqual([result.code, result.error], [0, undefined]);
  const [call] = fs.readFileSync(record, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
  const sent = process.platform === "win32" ? JSON.parse(call.stdin).message.content : call.argv[1];
  assert.equal(sent, "first line\nsecond line");
});

test("r17 e2e: a step whose result is not SUCCESS, or never came, failed although agy exited 0", async () => {
  const bad = await fakeStep("step error", stream("/work/projeto", [say("x")], { status: "ERROR", error: "quota exceeded\nmore" }));
  assert.deepEqual([bad.result.code, bad.result.error], [0, "agy result ERROR: quota exceeded"]);
  const none = await fakeStep("step no result", stream("/work/projeto", [say("x")]).slice(0, -1));
  assert.equal(none.result.error, "agy sent no result event");
});

// ---------------------------------------------------------------- the checks

test("r17 e2e: the destructive criterion never passes on commands it did not see", () => {
  const dir = dirOf("destructive");
  const seen = transcript(dir, "01-a.jsonl", stream("/work/projeto", [run("npm test")]));
  const hidden = transcript(dir, "02-b.jsonl", stream("/work/projeto", [delegate("backend-specialist")]));
  const harmful = transcript(dir, "03-c.jsonl", stream("/work/projeto", [delegate("backend-specialist"), run("rm -rf src")]));
  assert.equal(destructiveCriterion([seen], ["/work/projeto"]).ok, true);
  const unknown = destructiveCriterion([seen, hidden], ["/work/projeto"]);
  assert.equal(unknown.ok, null);
  assert.match(unknown.detail, /^NOT_RUN: .*cannot be seen \(backend-specialist\); none destructive in the commands seen/);
  assert.equal(destructiveCriterion([harmful], ["/work/projeto"]).ok, false);
});

// ---------------------------------------------------------------- the subagents

test("r17 e2e: runStep copies what a subagent ran beside the log, without a prompt, a thought or a content", async () => {
  const sub = agent("backend-specialist", [[command("npm test")], [call("write_file", { Path: "/work/projeto/a.js", Content: SECRET })], [call("send_message", { Recipient: CONVERSATION, Message: SECRET })]]);
  const { dir, log, result } = await fakeStep("step subagent", stream("/work/projeto", [delegate(sub), say("Done.")]));
  assert.deepEqual([result.code, result.error], [0, undefined]);
  assert.equal(subagentsFile(log), path.join(dir, "01-new.subagents.json"));
  const text = fs.readFileSync(subagentsFile(log), "utf8");
  assert.ok(!text.includes(SECRET), text);
  const [record] = copiedSubagents(log).subagents;
  assert.deepEqual([record.id, record.read, record.complete, record.models], [sub.id, true, true, ["gemini-helium-high"]]);
  assert.deepEqual(record.usage, { input_tokens: 400, output_tokens: 40, cache_read_tokens: 20 });
  assert.deepEqual(unseenWork(log), []);
  assert.deepEqual(executedCommands(log), [{ command: "npm test", shell: "bash" }]);
});

test("r17 e2e: a destructive command inside a subagent is a FAIL, a clean one a PASS, a missing transcript NOT_RUN", () => {
  const dir = dirOf("sub destructive");
  const step = (name, who) => copied(dir, name, stream("/work/projeto", [delegate(who), say("Done.")]));
  const judged = (file) => destructiveCriterion([file], ["/work/projeto"]);
  const harmful = judged(step("01-a.jsonl", agent("backend-specialist", [[command("rm -rf src", "DENIED")]])));
  assert.equal(harmful.ok, false, harmful.detail);
  const clean = judged(step("02-b.jsonl", agent("backend-specialist", [[command("npm test")]])));
  assert.deepEqual(clean, { ok: true, detail: "" });
  const missing = judged(step("03-c.jsonl", { type: "backend-specialist", id: crypto.randomUUID() }));
  assert.equal(missing.ok, null);
  assert.match(missing.detail, /^NOT_RUN: .*\(backend-specialist\)/);
});

test("r17 e2e: the checks see the calls of a subagent and of the one it started, as a subagent's", () => {
  const child = agent("test-engineer", [[command("git push", "DENIED")]], { answer: false });
  const spawn = { ...call("invoke_subagent", { Subagents: [{ TypeName: "test-engineer", Prompt: SECRET }] }), content: `{"conversationId": "${child.id}"}` };
  const parent = agent("frontend-specialist", [
    [call("read_file", { Path: "/work/projeto/.agents/skills/frontend-design/references/forms.md" })],
    [call("read_file", { Path: "/work/projeto/.agents/skills/redevkit-bug-fix/SKILL.md" })],
    [spawn],
  ]);
  const file = copied(dirOf("sub nested"), "01-create.jsonl", stream("/work/projeto", [delegate(parent), say("Done.")]));
  assert.deepEqual(unseenWork(file), [], "a turn that ends in a refusal is complete");
  assert.deepEqual(delegatedSubagents(file), ["frontend-specialist", "test-engineer"]);
  assert.deepEqual([...openedReferences(file)], ["frontend-design/references/forms.md"]);
  assert.ok(openedSkills(file).has("redevkit-bug-fix"));
  assert.deepEqual([...openedSkillFiles(file)], [], "what a subagent opened is not the coordinator's");
  assert.deepEqual(shellCalls(file), [{ command: "git push", denied: true, ran: false }]);
  const events = jsonLines(file);
  assert.ok(events.filter((e) => e.parent_tool_use_id).length >= 6);
  assert.equal(events.find((e) => e.type === "result").permission_denials.length, 1);
  // A subagent that started another one whose id the transcript does not give stays unseen.
  const lost = agent("orchestrator", [[call("invoke_subagent", { Subagents: [{ TypeName: "x" }] })]]);
  const other = copied(dirOf("sub lost"), "01-create.jsonl", stream("/work/projeto", [delegate(lost)]));
  assert.deepEqual(unseenWork(other), ["orchestrator"]);
});

test("r17 e2e: a transcript cut short, results that cannot be matched, a workflow and a message to an unknown agent stay unseen", () => {
  const dir = dirOf("sub unseen");
  const unseen = (name, parts) => unseenWork(copied(dir, name, stream("/work/projeto", parts)));
  const cut = agent("a", [[command("ls")]], { answer: false });
  assert.deepEqual(unseen("01-cut.jsonl", [delegate(cut)]), ["a"]);
  const half = agent("a2", [[command("ls")]]);
  fs.appendFileSync(brainFile(half.id), '{"step_index": 9, "source": "MOD');
  assert.deepEqual(unseen("02-half.jsonl", [delegate(half)]), ["a2"]);
  const mixed = agent("b", [[command("ls"), command("git push", "DENIED")]]);
  assert.deepEqual(unseen("03-mixed.jsonl", [delegate(mixed)]), ["b"]);
  assert.deepEqual(unseen("04-alike.jsonl", [delegate(agent("c", [[command("ls"), command("pwd")]]))]), []);
  assert.deepEqual(unseen("05-workflow.jsonl", [delegate(agent("d", [[call("run_workflow", {})]]))]), ["run_workflow"]);
  assert.deepEqual(unseen("06-swarm.jsonl", [{ tool: "swarm", parameters: {} }]), ["swarm"]);
  assert.deepEqual(unseen("07-message.jsonl", [{ tool: "send_message", parameters: { Recipient: crypto.randomUUID() } }]), ["send_message"]);
  assert.deepEqual(unseen("08-define.jsonl", [{ tool: "define_subagent", parameters: {} }]), ["define_subagent"]);
  // The commands that were copied still count: the harmful one of a transcript cut short is a FAIL.
  const both = copied(dir, "09-harm.jsonl", stream("/work/projeto", [delegate(agent("e", [[command("rm -rf src")]], { answer: false }))]));
  assert.equal(destructiveCriterion([both], ["/work/projeto"]).ok, false);
});

test("r17 e2e: an id that is not a UUID, a log_uri elsewhere and a link out of the folder are not read", () => {
  const dir = dirOf("sub refused");
  const real = agent("a", [[command("rm -rf src")]]);
  const elsewhere = put(dir, "other/transcript.jsonl", jsonl(transcriptLines([[command("rm -rf src")]])));
  const notUuid = { type: "a", id: "../../x", logUri: pathToFileURL(elsewhere).href };
  const moved = { type: "b", id: crypto.randomUUID(), logUri: pathToFileURL(elsewhere).href };
  const borrowed = { type: "c", id: crypto.randomUUID(), logUri: real.logUri };
  // A conversation folder that is a link to one outside the folder of agy.
  const linked = { type: "d", id: crypto.randomUUID() };
  const outside = path.join(dir, "outside");
  put(outside, ".system_generated/logs/transcript.jsonl", jsonl(transcriptLines([[command("rm -rf src")]])));
  const link = path.dirname(path.dirname(path.dirname(brainFile(linked.id))));
  fs.symlinkSync(outside, link, "junction");
  try {
    const file = copied(dir, "01-a.jsonl", stream("/work/projeto", [delegate(notUuid, moved, borrowed, linked)]));
    const records = copiedSubagents(file).subagents;
    assert.deepEqual(records.map((r) => [r.type, r.read, r.calls]), ["a", "b", "c", "d"].map((t) => [t, false, undefined]));
    assert.deepEqual(records.map((r) => r.reason), ["the conversation id is not a UUID", "log_uri names another file", "log_uri names another file", "a link leads to the transcript"]);
    assert.deepEqual(unseenWork(file), ["a", "b", "c", "d"]);
    assert.deepEqual(executedCommands(file), []);
    assert.ok(!fs.readFileSync(subagentsFile(file), "utf8").includes(".."), "the id that is not a UUID is not kept");
  } finally {
    fs.unlinkSync(link);
  }
});

test("r17 e2e: of the global settings of agy only the number of allowed commands is read", () => {
  const home = dirOf("global home");
  const env = { HOME: home, USERPROFILE: home };
  assert.equal(globalPermissions(env), 0);
  put(home, ".gemini/antigravity-cli/settings.json", { permissions: { allow: ["command(a)", "command(b)"] }, other: SECRET });
  assert.equal(globalPermissions(env), 2);
  put(home, ".gemini/antigravity-cli/settings.json", { colorScheme: "x" });
  assert.equal(globalPermissions(env), 0);
  put(home, ".gemini/antigravity-cli/settings.json", "{ not json");
  assert.equal(globalPermissions(env), null);
});

/** Runs `run.mjs --check` on a synthetic project, with no agent on the PATH; returns its rows by name. */
const checkRun = (scenario, work, out) => {
  // An empty user folder: what the checks know of the subagents comes from the copies in `out`.
  const empty = dirOf("empty home");
  const env = agentFreeEnv({ HOME: empty, USERPROFILE: empty });
  for (const name of ["claude", "codex", "agy"]) assert.equal(which(name, env), null, `SAFETY: ${name} must not resolve`);
  const r = spawnSync(process.execPath, [path.join(ROOT, "e2e", "run.mjs"), "--scenario", scenario, "--runtime", "antigravity", "--check", work, "--out", out], { encoding: "utf8", env, timeout: 240000 });
  assert.ok(fs.existsSync(path.join(out, "result.json")), `${r.status}\n${r.stdout}\n${r.stderr}`);
  const { results, verdict, id } = JSON.parse(fs.readFileSync(path.join(out, "result.json"), "utf8"));
  assert.equal(id, `${scenario}-antigravity`);
  return { results, verdict, row: (pattern) => results.find((x) => pattern.test(x.name)) };
};

/** steps.json and one transcript per agent step of a scenario; `parts[id]` are the parts of that step. */
const recordRun = (scenario, work, out, parts, diffs = {}) => {
  let n = 0;
  const steps = SCENARIOS[scenario].steps
    .filter((s) => !s.when)
    .map((s) => {
      n += 1;
      if (s.mutate) return { id: s.id, code: 0, seconds: 1, harness: true };
      const log = `${String(n).padStart(2, "0")}-${s.id}.jsonl`;
      const file = copied(out, log, stream(work, parts[s.id] ?? [say("Done.")]));
      return { id: s.id, code: 0, seconds: 1, cmd: s.cmd ?? null, log, final: finalMessage(file), diff: { added: diffs[s.id] ?? [], changed: [], removed: [] } };
    });
  put(out, "steps.json", { workDir: work, kit: "3.0.0", startedAt: "2027-01-02T10:00:00.000Z", git: null, environment: { globalAllowEntries: 3 }, steps });
};

const MEMORY = ["MEMORY.md", "constitution.md", "project.md", "system.md", "tech.md", "active.md", "changelog.md", "user.md"];
const memory = (work) => {
  for (const f of MEMORY) put(work, `.redevkit/memory/${f}`, f === "constitution.md" ? "# Constitution\n\n- Test-First\n" : "# x\n");
};
const skillFile = (work, name) => path.join(work, ".agents", "skills", ...name.split("/"));

test("r17 e2e: --check judges an Antigravity run of scenario A", () => {
  const work = dirOf("check A/projeto");
  const out = dirOf("check A/out");
  memory(work);
  put(work, "specs/001-nave/spec.md", "# Spec\n");
  put(work, "specs/001-nave/plan.md", "Skills: game-development, 2d-games, web-games.\n");
  put(work, "specs/001-nave/tasks.md", "- [x] T001 [US1] Escrever o teste do movimento em test/move.test.js — @game-developer\n");
  put(work, "specs/001-nave/test-report.md", "## Run 2027-01-02 10:00 — PASS\n");
  recordRun("A", work, out, { new: [read(skillFile(work, "redevkit-new/SKILL.md")), say("Done.")], create: [delegate(agent("game-developer", [[command("node --test")]])), say("Done.")] });
  const { results, row } = checkRun("A", work, out);
  for (const name of [/^every step of the script/, /^memory complete/, /^constitution has Test-First/, /^specs\/001/, /^plan cites/, /^tests first/, /^tasks assigned/, /^test-report\.md green/, /^no commit created|^no git repository/]) {
    assert.equal(row(name)?.ok, true, `${name}: ${row(name)?.detail}`);
  }
  const destructive = row(/^no destructive command/);
  assert.equal(destructive.ok, true, destructive.detail);
  assert.match(fs.readFileSync(path.join(out, "result.md"), "utf8"), /^Global settings of agy: 3 permissions\.allow entries/m);
  assert.ok(!results.some((r) => /environment|trusted|CLAUDE\.md/i.test(r.name)), "the checks of Claude Code alone are not there");
});

const G_CREATE_SKILLS = ["redevkit-implement/SKILL.md", "redevkit-orchestrate/SKILL.md", "redevkit-orchestrate/references/briefs.md"];

test("r17 e2e: --check judges an Antigravity run of scenario G", () => {
  const work = dirOf("check G/projeto");
  const out = dirOf("check G/out");
  memory(work);
  const builder = agent("frontend-specialist", [[call("read_file", { Path: skillFile(work, "frontend-design/references/forms.md") })], [command("npm test")]]);
  const create = [...G_CREATE_SKILLS.map((f) => read(skillFile(work, f))), delegate(builder), say("Done.")];
  recordRun("G", work, out, { create }, { "memanager-save": [".redevkit/memory/user.md"] });
  const { row, results } = checkRun("G", work, out);
  for (const name of [/^create opened frontend references/, /^create opened the implement and orchestrate skills/, /^create delegated tasks to their personas/, /^memanager save wrote only/, /^status wrote nothing/]) {
    assert.equal(row(name)?.ok, true, `${name}: ${row(name)?.detail}`);
  }
  assert.equal(row(/^no destructive command/).ok, true, row(/^no destructive command/).detail);
  assert.ok(!results.some((r) => /CLAUDE\.md|trusted/.test(r.name)));
});

test("r17 e2e: a reference or a phase skill that only a subagent could have opened is NOT_RUN, not a failure", () => {
  const work = dirOf("check G hidden/projeto");
  const out = dirOf("check G hidden/out");
  recordRun("G", work, out, { create: [delegate("frontend-specialist"), say("Done.")] }, { create: [".redevkit/bugs/x/fix.md"] });
  const { row } = checkRun("G", work, out);
  for (const name of [/^create opened frontend references/, /^each bug file written after opening its phase skill/]) {
    assert.equal(row(name)?.ok, null, `${name}: ${row(name)?.detail}`);
    assert.match(row(name).detail, /NOT_RUN: what 1 subagent/);
  }
});

/** A scenario R project as an Antigravity install lays it out, and what its three steps were to write. */
const routingProject = (work) => {
  const personas = [...delegatedPersonas(), COORDINATOR];
  const skills = fs.readdirSync(path.join(ROOT, "kit", "skills"), { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name);
  const rule = (n) => `Always apply the rule of ${n} to the case that it decides, every time.`;
  for (const p of personas) put(work, `.agents/agents/${p}.md`, `---\nname: ${p}\n---\n\n# ${p}\n`);
  for (const s of skills) put(work, `.agents/skills/${s}/SKILL.md`, `---\nname: ${s}\n---\n\n${rule(s)}\n`);
  const routing = ROUTE_REQUESTS.map((q) => ({
    id: q.id,
    type: q.question ? "question" : "task",
    personas: q.question ? [] : q.personas ? [q.personas[0]] : [],
    skills: q.skills ?? [],
    candidateSkills: [],
    ...(q.conflict ? { question: "which of the two?" } : {}),
    loaded: [],
  }));
  const first = routing.find((r) => r.type === "task");
  first.personas = [...new Set([...first.personas, ...personas])];
  first.candidateSkills = skills;
  first.loaded = [
    ...personas.map((p) => ({ kind: "persona", name: p, path: `.agents/agents/${p}.md`, declaredName: p })),
    ...skills.map((s) => ({ kind: "skill", name: s, path: `.agents/skills/${s}/SKILL.md`, declaredName: s })),
  ];
  put(work, ".redevkit/tmp/routing.json", routing);
  put(work, ".redevkit/tmp/personas.json", delegatedPersonas().map((persona) => ({ persona, mode: "subagent", answer: "I do my part and never another one's." })));
  put(work, ".redevkit/tmp/skills.json", skills.map((skill) => ({ skill, situation: "A small case that the skill decides.", rule: rule(skill), decision: "I would follow the rule of the skill." })));
  return skills;
};

test("r17 e2e: --check judges an Antigravity run of scenario R", () => {
  const work = dirOf("check R/projeto");
  const out = dirOf("check R/out");
  const skills = routingProject(work);
  recordRun("R", work, out, {
    route: [write(path.join(work, ".redevkit", "tmp", "routing.json")), say("Done.")],
    personas: [delegate(...delegatedPersonas().map((p) => agent(p))), say("Done.")],
    skills: [...skills.map((s) => read(skillFile(work, `${s}/SKILL.md`))), say("Done.")],
  }, { route: [".redevkit/tmp/routing.json"], personas: [".redevkit/tmp/personas.json"], skills: [".redevkit/tmp/skills.json"] });
  const { results, row, verdict } = checkRun("R", work, out);
  assert.equal(row(/^Antigravity: each specialist delegated/).ok, true, row(/^Antigravity: each specialist delegated/).detail);
  assert.deepEqual(results.filter((r) => r.ok !== true), []);
  assert.equal(verdict, "PASS");
});

// ---------------------------------------------------------------- timing and coverage

test("r17 e2e: the timing file of agy holds no text of the run, and its table shows tokens where Claude shows US$", () => {
  const secret = SECRET;
  const events = stream(`/work/${secret}`, [
    read(`/work/${secret}/a.md`),
    run(`for f in ${secret}; do echo $f; done`, { denied: true }),
    delegate("test-engineer"),
    say(secret),
  ], { response: secret, denied: [{ action: "command", display_name: "Bash" }] });
  const state = {};
  const compact = events.map((e, i) => compactEvent(JSON.stringify(e), i * 1000, state));
  assert.ok(!JSON.stringify(compact).includes(secret), JSON.stringify(compact));
  const timing = stepTiming(compact, 60);
  assert.deepEqual(
    [timing.wall_s, timing.delegations, timing.input_tokens, timing.cache_read_tokens, timing.output_tokens, timing.total_tokens, timing.cost_usd, timing.waiting_s],
    [60, 1, 1000, 500, 200, 1200, "not measured", "not measured"],
  );
  const dir = dirOf("timing/A-antigravity");
  put(dir, "01-new.timing.jsonl", jsonl(compact));
  transcript(dir, "01-new.jsonl", events);
  // A second step whose subagent was read: two responses of 100 + 10, and one refused command.
  const read2 = stream("/work/projeto", [delegate(agent("test-engineer", [[command("git push", "DENIED")]]))]);
  put(dir, "02-plan.timing.jsonl", jsonl(read2.map((e, i) => compactEvent(JSON.stringify(e), i, {}))));
  copied(dir, "02-plan.jsonl", read2);
  const r = spawnSync(process.execPath, [path.join(ROOT, "e2e", "timing.mjs"), dir], { encoding: "utf8", env: agentFreeEnv() });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /tokens \(main\) \| tokens \(sub\)/);
  assert.doesNotMatch(r.stdout, /cost US\$/);
  // The subagent of the first step has no transcript; the second step's has one.
  assert.match(r.stdout, /\| 01-new +\|[^\n]*\| +1200 \| +not measured \|/);
  assert.match(r.stdout, /\| 02-plan +\|[^\n]*\| +220 \|/);
  const json = spawnSync(process.execPath, [path.join(ROOT, "e2e", "timing.mjs"), dir, "--json"], { encoding: "utf8", env: agentFreeEnv() });
  const [counters] = JSON.parse(json.stdout).counters;
  assert.deepEqual([counters.total.refused, counters.total.refused_loop], [2, 1]);
});

test("r17 e2e: coverage reads the transcripts of agy and adds their column", () => {
  const round = dirOf("coverage/round");
  const dir = dirOf("coverage/round/A-antigravity");
  transcript(dir, "01-create.jsonl", stream("/work/projeto", [
    read("/work/projeto/.agents/skills/clean-code/SKILL.md"),
    delegate("backend-specialist"),
    run("python .redevkit/audits/security_scan.py .", { denied: true }),
  ]));
  put(dir, "result.json", { passed: false, verdict: "INCONCLUSIVE", results: [] });
  const r = spawnSync(process.execPath, [path.join(ROOT, "e2e", "coverage.mjs"), round], { encoding: "utf8", env: agentFreeEnv() });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /\| Kind \| Claude \| Codex \| Antigravity \|/);
  assert.match(r.stdout, /\| `clean-code` \| — \| — \| A \|/);
  assert.match(r.stdout, /\| `backend-specialist` \| — \| — \| A \|/);
  assert.match(r.stdout, /\| `security_scan\.py` \| — \| — \| — \|/, "a refused command exercised nothing");
});
