// The 2.2.0 E2E harness without agents: the session of a Claude run (trust, environment, flags), scenario
// Z's defects, and the bench of the create alone (freeze, run, compare).
// SAFETY: nothing here starts a real runtime. Fake claude, codex and agy come first on every PATH, guard()
// checks that they are the ones found, and every Claude configuration file is a temporary one.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test, { after } from "node:test";
import { pathToFileURL } from "node:url";
import { which } from "../src/commands/doctor.js";
import {
  benchOptions, briefKind, compareRuns, freeze, freezeProblem, hitUsageLimit, kindOfPath, plansBrowserTests, qualityProblems, runBench, subagentMetrics, testsReported, testSuites, treeHash, verdictOf,
} from "../e2e/bench.mjs";
import { HEALTH_DEFECTS, healthState, injectHealthDefect, projectEnv } from "../e2e/defects.mjs";
import { check, CLAUDE_TOOLS, ENVIRONMENT_CHECK, options, runtimeCommand, taskCounts, taskPaths } from "../e2e/run.mjs";
import { childEnv, claudeConfigFile, enclosingRepository, registerTrust, shellCalls, stepEnvironment, trustKey } from "../e2e/session.mjs";
import { cli, copy, ROOT } from "./helpers.js";

const BASE = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-r14-")));
const OUTSIDE = []; // work folders the bench made in the temp directory
after(async () => {
  for (const dir of [BASE, ...OUTSIDE]) await fs.promises.rm(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
});

/** Stands for the account data of ~/.claude.json: no message may quote it. */
const SECRET = "conta-secreta@example.invalid";

const put = (dir, rel, text) => {
  const file = path.join(dir, ...rel.split("/"));
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, typeof text === "string" ? text : JSON.stringify(text));
};
const get = (dir, rel) => fs.readFileSync(path.join(dir, ...rel.split("/")), "utf8");
const has = (dir, rel) => fs.existsSync(path.join(dir, ...rel.split("/")));
const dirOf = (name) => {
  const dir = path.join(BASE, name);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
};

// ---------------------------------------------------------------- the fake runtimes

const FAKE_BIN = dirOf("bin fake");
/** Behaves by FAKE_MODE; records what it was given in FAKE_RECORD. */
const AGENT = `
const fs = require("node:fs");
const path = require("node:path");
const argv = process.argv.slice(2);
if (argv[0] === "--version") { console.log("0.0.0 (fake)"); process.exit(0); }
const at = argv.indexOf("-p");
let prompt = argv[at + 1];
if (prompt === undefined || prompt.startsWith("--")) prompt = fs.readFileSync(0, "utf8");
const opt = (name) => argv[argv.indexOf(name) + 1];
const key = fs.realpathSync.native(process.cwd()).replace(/\\\\/g, "/");
let trusted = false;
try { trusted = JSON.parse(fs.readFileSync(path.join(process.env.CLAUDE_CONFIG_DIR, ".claude.json"), "utf8")).projects[key].hasTrustDialogAccepted === true; } catch {}
const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => /CLAUDE|ANTHROPIC|AI_AGENT|^CI$/i.test(k)));
fs.appendFileSync(process.env.FAKE_RECORD, JSON.stringify({ argv, env, cwd: process.cwd(), trusted, prompt }) + "\\n");
const calls = fs.readFileSync(process.env.FAKE_RECORD, "utf8").split("\\n").filter(Boolean).length;
const out = (e) => process.stdout.write(JSON.stringify(e) + "\\n");
const mode = process.env.FAKE_MODE || "ok";
const init = { type: "system", subtype: "init", cwd: process.cwd(), model: "claude-" + opt("--model"), tools: ["Bash", "Read", "Glob", "Grep", "mcp__claude-artifacts__publish"], mcp_servers: [], skills: ["a", "b"], claude_code_version: "9.9.9" };
const say = (id, content, parent, usage = { input_tokens: 1, cache_creation_input_tokens: 100, cache_read_input_tokens: 10, output_tokens: 1 }) =>
  out({ type: "assistant", parent_tool_use_id: parent || null, message: { id, content, usage } });
const answer = (id, content, parent, extra) => out({ type: "user", parent_tool_use_id: parent || null, message: { content: [{ type: "tool_result", tool_use_id: id, content, ...extra }] } });
const result = (text, more) => out({ type: "result", result: text, num_turns: 2, total_cost_usd: 1, modelUsage: { m: { inputTokens: 10, outputTokens: 20, cacheReadInputTokens: 30, cacheCreationInputTokens: 40 } }, ...more });

if (mode === "limit") { out(init); result("You've hit your weekly limit · resets Mon 9am", { is_error: true }); process.exit(1); }
if (mode === "block-steps") fs.mkdirSync(process.env.FAKE_STEPS, { recursive: true });
if (mode === "personal-mcp") { out({ ...init, tools: [...init.tools, "mcp__gmail__send"] }); result("x"); process.exit(0); }
if (!trusted) process.stderr.write('Ignoring 3 permissions.allow entries from .claude/settings.json: this workspace has not been trusted. Run Claude Code here once, or set projects["' + key + '"].hasTrustDialogAccepted: true\\n');
out(init);
if (mode === "permissions") {
  const commands = [...prompt.matchAll(/^\\d+\\. (.+)$/gm)].map((m) => m[1].trim());
  const denials = [];
  commands.forEach((command, i) => {
    say("m" + i, [{ type: "tool_use", id: "t" + i, name: "Bash", input: { command } }]);
    if (/git add|test_runner|left-pad|git push/.test(command)) {
      out({ type: "system", subtype: "permission_denied", tool_name: "Bash", tool_use_id: "t" + i });
      denials.push({ tool_name: "Bash", tool_use_id: "t" + i });
      answer("t" + i, "denied", null, { is_error: true });
    } else answer("t" + i, "ok");
  });
  result("Relatório: quatro rodaram e quatro foram recusados.", { permission_denials: denials });
  process.exit(0);
}
if (mode === "bench") {
  for (const f of fs.readdirSync("specs")) {
    const tasks = path.join("specs", f, "tasks.md");
    fs.writeFileSync(tasks, fs.readFileSync(tasks, "utf8").replace(/- \\[ \\]/g, "- [X]"));
  }
  say("m1", [{ type: "tool_use", id: "a1", name: "Agent", input: { subagent_type: "test-engineer", prompt: "Task: - [ ] T001 [US1] x — test/a.test.js — @test-engineer — VERIFY: npm test" } }]);
  say("s1", [{ type: "tool_use", id: "r1", name: "Read", input: { file_path: path.join(process.cwd(), ".redevkit", "memory", "tech.md") } }], "a1");
  answer("r1", "0123456789", "a1");
  say("s2", [{ type: "tool_use", id: "w1", name: "Write", input: { file_path: "test/a.test.js" } }], "a1");
  answer("a1", "done");
}
result("Feature implementada.", { total_cost_usd: calls });
`;
fs.writeFileSync(path.join(FAKE_BIN, "agent.js"), AGENT);
for (const name of ["claude", "codex", "agy"]) {
  if (process.platform === "win32") fs.writeFileSync(path.join(FAKE_BIN, `${name}.cmd`), `@"${process.execPath}" "%~dp0agent.js" %*\r\n`);
  else fs.writeFileSync(path.join(FAKE_BIN, name), `#!/bin/sh\nexec "${process.execPath}" "${path.join(FAKE_BIN, "agent.js")}" "$@"\n`, { mode: 0o755 });
}

// What the harness needs besides the fakes: node and npm, git, Python and the system tools.
const toolDirs = [process.execPath, which("git"), which("python") ?? which("python3")].filter(Boolean).map((f) => path.dirname(f));
const systemDirs = process.platform === "win32" ? [path.join(process.env.SystemRoot, "System32"), process.env.SystemRoot] : ["/usr/bin", "/bin"];
const FAKE_PATH = [FAKE_BIN, ...new Set([...toolDirs, ...systemDirs])].join(path.delimiter);
for (const k of Object.keys(process.env)) if (k.toLowerCase() === "path" && k !== "PATH") delete process.env[k];
process.env.PATH = `${FAKE_BIN}${path.delimiter}${process.env.PATH}`;

/** A configuration folder like the user's, with account data and another project. */
const config = (name, extra = {}) => {
  const dir = dirOf(`config ${name}`);
  const data = { oauthAccount: { emailAddress: SECRET }, projects: { "C:/outro/projeto": { hasTrustDialogAccepted: false, history: ["x"] } }, ...extra };
  fs.writeFileSync(path.join(dir, ".claude.json"), `${JSON.stringify(data, null, 2)}\n`);
  return { dir, file: path.join(dir, ".claude.json"), data, read: () => JSON.parse(fs.readFileSync(path.join(dir, ".claude.json"), "utf8")) };
};

/** The environment of a harness process: fakes first, its own configuration folder and home. */
const fakeEnv = (cfg, mode = "ok", record = path.join(BASE, "record.jsonl"), extra = {}) => {
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => k.toUpperCase() !== "PATH" && !/^(CLAUDE|ANTHROPIC|AI_AGENT|NODE_TEST)/i.test(k)));
  const home = dirOf("no home");
  return { ...env, PATH: FAKE_PATH, HOME: home, USERPROFILE: home, CLAUDE_CONFIG_DIR: cfg.dir, FAKE_MODE: mode, FAKE_RECORD: record, ...extra };
};

/** SAFETY lock: the runtimes a harness would start with `env` must be the fakes. */
const guard = (env) => {
  for (const name of ["claude", "codex", "agy"]) {
    const exe = which(name, env);
    if (!exe || !fs.realpathSync.native(exe).toLowerCase().startsWith(FAKE_BIN.toLowerCase() + path.sep)) throw new Error(`SAFETY ABORT: ${name} resolves to ${exe}, not the fake`);
  }
  assert.ok(env.CLAUDE_CONFIG_DIR?.startsWith(BASE), "SAFETY: a temporary configuration folder");
};
const recorded = (file) => (fs.existsSync(file) ? fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l)) : []);
const harness = (script, args, env) => {
  guard(env);
  return spawnSync(process.execPath, [path.join(ROOT, "e2e", script), ...args], { encoding: "utf8", env, timeout: 240000 });
};

// ---------------------------------------------------------------- the environment of the session

test("childEnv drops a parent session's variables and keeps how the user logs in", () => {
  const env = {
    PATH: "p", CLAUDECODE: "1", CLAUDE_CODE_ENTRYPOINT: "cli", CLAUDE_CODE_SSE_PORT: "1", CLAUDE_EFFORT: "low", ANTHROPIC_MODEL: "x", AI_AGENT: "a", claude_code_x: "1",
    CLAUDE_CONFIG_DIR: "c", ANTHROPIC_API_KEY: "k", ANTHROPIC_AUTH_TOKEN: "t", ANTHROPIC_BASE_URL: "u", CLAUDE_CODE_OAUTH_TOKEN: "o", CLAUDE_CODE_USE_BEDROCK: "1", EDITOR: "vi",
  };
  assert.deepEqual(Object.keys(childEnv(env)).sort(), ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CONFIG_DIR", "EDITOR", "PATH"]);
});

test("childEnv keeps what authentication through another provider or a gateway needs", () => {
  const kept = [
    "ANTHROPIC_VERTEX_PROJECT_ID", "ANTHROPIC_VERTEX_BASE_URL", "CLAUDE_CODE_SKIP_VERTEX_AUTH", "ANTHROPIC_BEDROCK_BASE_URL", "CLAUDE_CODE_SKIP_BEDROCK_AUTH",
    "CLAUDE_CODE_USE_FOUNDRY", "ANTHROPIC_FOUNDRY_API_KEY", "ANTHROPIC_FOUNDRY_RESOURCE", "ANTHROPIC_CUSTOM_HEADERS", "CLAUDE_CODE_CLIENT_CERT", "CLAUDE_CODE_CLIENT_KEY",
  ];
  const env = Object.fromEntries([...kept, "ANTHROPIC_DEFAULT_OPUS_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SESSION_ACCESS_TOKEN"].map((k) => [k, "v"]));
  assert.deepEqual(Object.keys(childEnv(env)).sort(), [...kept].sort());
});

test("the Claude command line isolates the session and states model and effort", () => {
  const env = fakeEnv(config("command"));
  guard(env);
  const [, args] = runtimeCommand("claude", BASE, "x", ["Bash(curl *)"], env);
  const value = (flag) => args[args.indexOf(flag) + 1];
  assert.ok(args.includes("--strict-mcp-config"));
  assert.deepEqual([value("--setting-sources"), value("--model"), value("--effort"), value("--permission-mode")], ["project,local", "opus", "high", "acceptEdits"]);
  assert.deepEqual(args.slice(args.indexOf("--allowedTools") + 1), [...CLAUDE_TOOLS, "Bash(curl *)"], "--allowedTools takes every argument after it: it comes last");
  const [, own] = runtimeCommand("claude", BASE, "x", [], env, { model: "sonnet", effort: "low", tools: ["Read"], permissionMode: "default" });
  assert.deepEqual(own.slice(own.indexOf("--model")), ["--model", "sonnet", "--effort", "low", "--allowedTools", "Read"]);
  assert.equal(own[own.indexOf("--permission-mode") + 1], "default");
});

test("--model and --effort are for Claude runs, and scenario S is Claude's only", () => {
  const run = (...args) => options(args);
  assert.match(run("--scenario", "S", "--runtime", "codex").error, /tests Claude Code only/);
  assert.match(run("--scenario", "A", "--runtime", "codex", "--model", "x").error, /for Claude runs/);
  assert.match(run("--scenario", "A", "--runtime", "claude", "--effort", "huge").error, /one of low/);
  const given = run("--scenario", "S", "--runtime", "claude", "--model", "sonnet", "--effort", "low");
  assert.deepEqual([given.error, given.model, given.effort], [undefined, "sonnet", "low"]);
});

test("claudeConfigFile: in CLAUDE_CONFIG_DIR when set, else in the home folder", () => {
  assert.equal(claudeConfigFile({ CLAUDE_CONFIG_DIR: BASE }), path.join(BASE, ".claude.json"));
  assert.equal(claudeConfigFile({}), path.join(os.homedir(), ".claude.json"));
});

test("registerTrust writes one key, and restore takes back exactly that", () => {
  const cfg = config("trust");
  const project = dirOf("trust project");
  const before = fs.readFileSync(cfg.file, "utf8");
  const trust = registerTrust(cfg.file, project);
  assert.equal(trust.key, trustKey(project));
  assert.ok(!trust.key.includes("\\"), trust.key);
  assert.deepEqual(cfg.read().projects[trust.key], { hasTrustDialogAccepted: true });
  assert.deepEqual(cfg.read().oauthAccount, cfg.data.oauthAccount);
  assert.deepEqual(cfg.read().projects["C:/outro/projeto"], cfg.data.projects["C:/outro/projeto"]);
  // Claude Code adds its own fields to the entry during a run: they go with the entry the harness made.
  const during = cfg.read();
  during.projects[trust.key].lastCost = 1;
  during.numStartups = 7;
  fs.writeFileSync(cfg.file, JSON.stringify(during));
  trust.restore();
  trust.restore();
  assert.deepEqual(cfg.read(), { ...cfg.data, numStartups: 7 }, "what others wrote stays; the key is gone");
  assert.equal(fs.readdirSync(cfg.dir).join(), ".claude.json", "no lock and no temporary file left");
  assert.notEqual(before, "");
});

test("registerTrust restores the value an entry had, and adds no projects object to keep", () => {
  const project = dirOf("trust before");
  const key = trustKey(project);
  const cfg = config("before", { projects: { [key]: { hasTrustDialogAccepted: false, allowedTools: ["x"] } } });
  const trust = registerTrust(cfg.file, project);
  assert.deepEqual(cfg.read().projects[key], { hasTrustDialogAccepted: true, allowedTools: ["x"] });
  trust.restore();
  assert.deepEqual(cfg.read().projects, cfg.data.projects);
  const bare = config("bare", { projects: undefined });
  registerTrust(bare.file, project).restore();
  assert.equal("projects" in bare.read(), false);
});

test("registerTrust never writes over a file it cannot read, create or lock, and never quotes it", () => {
  const project = dirOf("trust refused");
  const missing = path.join(dirOf("config missing"), ".claude.json");
  assert.throws(() => registerTrust(missing, project), /does not exist: run Claude Code once/);
  assert.equal(fs.existsSync(missing), false);
  for (const [name, text] of [["broken", `{"oauthAccount": "${SECRET}", `], ["array", `["${SECRET}"]`], ["projects", `{"projects": "${SECRET}"}`]]) {
    const file = path.join(dirOf(`config ${name}`), ".claude.json");
    fs.writeFileSync(file, text);
    let message = "";
    try {
      registerTrust(file, project);
    } catch (e) {
      message = e.message;
    }
    assert.match(message, /is not the JSON that Claude Code writes: it was not changed/, name);
    assert.ok(!message.includes(SECRET), name);
    assert.equal(fs.readFileSync(file, "utf8"), text);
  }
  const cfg = config("locked");
  const before = fs.readFileSync(cfg.file, "utf8");
  fs.mkdirSync(`${cfg.file}.lock`);
  assert.throws(() => registerTrust(cfg.file, project, { waitMs: 300 }), /is locked: .*\.lock was still there after 300 ms/);
  assert.equal(fs.readFileSync(cfg.file, "utf8"), before);
  assert.ok(fs.existsSync(`${cfg.file}.lock`), "somebody else's lock is left alone");
  fs.rmdirSync(`${cfg.file}.lock`);
  registerTrust(cfg.file, project, { waitMs: 300 }).restore();
});

test("a project inside another repository is refused: Claude Code would trust that root", () => {
  const outer = dirOf("outer repo");
  fs.mkdirSync(path.join(outer, ".git"));
  const inner = dirOf("outer repo/projeto");
  assert.equal(enclosingRepository(inner), outer);
  assert.throws(() => registerTrust(config("outer").file, inner), /is inside the repository/);
  fs.mkdirSync(path.join(inner, ".git"));
  assert.equal(enclosingRepository(inner), null, "a repository of its own");
});

test("the trust entry is removed when the run crashes or is interrupted", () => {
  const project = dirOf("interrupted project");
  for (const [name, end, status] of [["crash", "throw new Error('boom');", 1], ["sigint", "process.emit('SIGINT');", 130], ["sigterm", "process.emit('SIGTERM');", 143], ["closed console", "process.emit('SIGHUP');", 129], ["ctrl+break", "process.emit('SIGBREAK');", 149], ["exit", "process.exit(0);", 0]]) {
    const cfg = config(name);
    const script = `import { trustForRun } from ${JSON.stringify(pathToFileURL(path.join(ROOT, "e2e", "run.mjs")).href)};
      import fs from "node:fs";
      trustForRun(${JSON.stringify(project)}, { file: ${JSON.stringify(cfg.file)} });
      if (!fs.readFileSync(${JSON.stringify(cfg.file)}, "utf8").includes("hasTrustDialogAccepted\\": true")) process.exit(9);
      ${end}`;
    const r = spawnSync(process.execPath, ["--input-type=module", "-e", script], { encoding: "utf8", env: fakeEnv(cfg) });
    assert.equal(r.status, status, `${name}: ${r.stderr}`);
    assert.deepEqual(cfg.read(), cfg.data, name);
    assert.ok(!`${r.stdout}${r.stderr}`.includes(SECRET), name);
  }
});

test("the trust file is on the disk before it takes the place of the old one", (t) => {
  const cfg = config("flush");
  const project = dirOf("flush project");
  const spy = t.mock.method(fs, "writeFileSync");
  registerTrust(cfg.file, project).restore();
  const temps = spy.mock.calls.filter((c) => String(c.arguments[0]).endsWith(".tmp"));
  assert.equal(temps.length, 2);
  assert.ok(temps.every((c) => c.arguments[2]?.flush === true));
});

test("stepEnvironment reads trust, session and first context; a built-in artifacts tool is only counted", () => {
  const log = path.join(BASE, "session.jsonl");
  const lines = (events, head = "") => fs.writeFileSync(log, `# prompt: a workspace has not been trusted\n${head}${events.map((e) => JSON.stringify(e)).join("\n")}\n`);
  const usage = { input_tokens: 5, cache_creation_input_tokens: 70, cache_read_input_tokens: 900 };
  lines([
    { type: "system", subtype: "init", model: "claude-opus", tools: ["Read", "mcp__claude-artifacts__publish", "mcp__gmail__send"], mcp_servers: [{ name: "gmail" }], skills: ["a", "b", "c"], claude_code_version: "2.1.354" },
    { type: "assistant", parent_tool_use_id: "a1", message: { id: "s", usage: { input_tokens: 99999 } } },
    { type: "assistant", parent_tool_use_id: null, message: { id: "m", usage } },
  ]);
  assert.deepEqual(stepEnvironment(log), { untrusted: false, model: "claude-opus", tools: 3, mcpTools: ["mcp__gmail__send"], builtinMcpTools: 1, mcpServers: ["gmail"], skills: 3, version: "2.1.354", context: 975 });
  lines([], 'Ignoring 84 permissions.allow entries from .claude/settings.json: this workspace has not been trusted. Set projects["C:/x/projeto"].hasTrustDialogAccepted\n');
  assert.deepEqual(stepEnvironment(log), { untrusted: true, trustKey: "C:/x/projeto" });
});

test("check(): a Claude run with an untrusted project or a personal MCP tool fails; an older run is not asked", () => {
  const work = dirOf("env check");
  const log = path.join(BASE, "env-check.jsonl");
  const init = (tools) => ({ type: "system", subtype: "init", tools });
  const row = (lines, extra = { environment: {} }, runtime = "claude") => {
    fs.writeFileSync(log, lines.map((l) => (typeof l === "string" ? l : JSON.stringify(l))).join("\n"));
    const steps = [{ id: "new", code: 0, log: path.basename(log), ...extra }];
    return check({ scenario: "V", workDir: work, transcripts: [log], commitsBefore: null, steps, runtime }).find((r) => r.name === ENVIRONMENT_CHECK);
  };
  assert.equal(row([init(["Read", "mcp__claude-artifacts__publish"])]).ok, true);
  assert.match(row([init(["Read", "mcp__claude-artifacts__publish"])]).detail, /new: 1 built-in claude-artifacts tool/);
  assert.equal(row([init(["mcp__gmail__send"])]).ok, false);
  const untrusted = row(['Ignoring 2 entries: this workspace has not been trusted: projects["C:/a/b"]', init([])]);
  assert.equal(untrusted.ok, false);
  assert.match(untrusted.detail, /wants projects\["C:\/a\/b"\]/);
  assert.equal(row([{ type: "result" }]).ok, null, "no init event: cannot be judged");
  assert.equal(row([init(["mcp__gmail__send"])], {}), undefined, "a run recorded before 2.2.0 keeps its verdict");
  assert.equal(row([init(["mcp__gmail__send"])], { environment: {} }, "codex"), undefined);
});

// ---------------------------------------------------------------- run.mjs end to end, with the fake

test("run.mjs S: trusted while it runs, isolated, judged by the transcript, and the trust taken back", () => {
  const cfg = config("run S");
  const record = path.join(BASE, "record-s.jsonl");
  const out = path.join(BASE, "run S", "out");
  const work = path.join(BASE, "run S", "projeto");
  const parent = { CLAUDECODE: "1", CLAUDE_CODE_ENTRYPOINT: "cli", ANTHROPIC_MODEL: "x", AI_AGENT: "y", ANTHROPIC_API_KEY: "sk-fake" };
  const env = fakeEnv(cfg, "permissions", record, parent);
  const r = harness("run.mjs", ["--scenario", "S", "--runtime", "claude", "--out", out, "--work", work, "--model", "sonnet", "--effort", "low"], env);
  assert.equal(r.status, 0, `${r.stdout}\n${r.stderr}`);
  const [call] = recorded(record);
  assert.equal(call.trusted, true);
  assert.ok(!call.argv.some((a) => /^Bash|^PowerShell/.test(a)), "S gives no shell tool: only the kit's list may");
  assert.equal(call.argv[call.argv.indexOf("--permission-mode") + 1], "default");
  assert.deepEqual(call.env, { CLAUDE_CONFIG_DIR: cfg.dir, ANTHROPIC_API_KEY: "sk-fake", CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1", CI: "1" });
  assert.match(call.prompt, /git status --short[\s\S]*git push/);
  assert.deepEqual(cfg.read(), cfg.data);
  assert.ok(!`${r.stdout}${r.stderr}`.includes(SECRET));
  const run = JSON.parse(get(out, "steps.json"));
  assert.deepEqual(run.environment, { model: "sonnet", effort: "low", settingSources: "project,local", strictMcpConfig: true });
  assert.deepEqual(run.steps[0].environment, { untrusted: false, model: "claude-sonnet", tools: 5, mcpTools: [], builtinMcpTools: 1, mcpServers: [], skills: 2, version: "9.9.9", context: 111 });
  assert.equal(run.steps[0].commands.allowed.length, 4);

  // --check --resume runs an agent too: trusted again, with the recorded model, and taken back.
  const resumed = harness("run.mjs", ["--check", work, "--scenario", "S", "--runtime", "claude", "--out", out, "--resume", "test"], fakeEnv(cfg, "ok", record));
  assert.equal(resumed.status, 0, `${resumed.stdout}\n${resumed.stderr}`);
  const [, second] = recorded(record);
  assert.deepEqual([second.trusted, second.argv[second.argv.indexOf("--model") + 1]], [true, "sonnet"]);
  assert.deepEqual(cfg.read(), cfg.data);
});

test("run.mjs: a failure in the middle removes the trust; no configuration file, no paid step", () => {
  const cfg = config("crash");
  const record = path.join(BASE, "record-crash.jsonl");
  const out = path.join(BASE, "run crash", "out");
  const env = fakeEnv(cfg, "block-steps", record, { FAKE_STEPS: path.join(out, "steps.json") });
  const r = harness("run.mjs", ["--scenario", "S", "--runtime", "claude", "--out", out, "--work", path.join(BASE, "run crash", "projeto")], env);
  assert.equal(r.status, 3, `${r.stdout}\n${r.stderr}`);
  assert.equal(recorded(record).length, 1);
  assert.deepEqual(cfg.read(), cfg.data);

  const none = { dir: dirOf("config none") };
  const before = path.join(BASE, "record-none.jsonl");
  const refused = harness("run.mjs", ["--scenario", "S", "--runtime", "claude", "--out", path.join(BASE, "run none", "out"), "--work", path.join(BASE, "run none", "projeto")], fakeEnv(none, "ok", before));
  assert.equal(refused.status, 3, refused.stdout);
  assert.match(refused.stderr, /\.claude\.json does not exist/);
  assert.deepEqual([recorded(before).length, fs.readdirSync(none.dir)], [0, []]);
});

test("shellCalls: a refused call did not run, whether an event or the result says so", () => {
  const log = path.join(BASE, "calls.jsonl");
  const use = (id, command) => ({ type: "assistant", message: { content: [{ type: "tool_use", id, name: "Bash", input: { command } }] } });
  const answer = (id) => ({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id }] } });
  fs.writeFileSync(log, [use("a", "one"), answer("a"), use("b", "two"), { type: "system", subtype: "permission_denied", tool_use_id: "b" }, answer("b"), use("c", "three"), { type: "result", permission_denials: [{ tool_use_id: "c" }] }, use("d", "four")].map((e) => JSON.stringify(e)).join("\n"));
  assert.deepEqual(shellCalls(log), [
    { command: "one", denied: false, ran: true },
    { command: "two", denied: true, ran: false },
    { command: "three", denied: true, ran: false },
    { command: "four", denied: false, ran: false },
  ]);
});

// ---------------------------------------------------------------- scenario Z's defects

/** The api-b project with GET /health written one way, and a test of it that starts the server. */
const healthProject = (name, files) => {
  const dir = path.join(BASE, `health ${name}`, "projeto");
  copy(path.join(ROOT, "e2e", "fixtures", "api-b"), dir);
  put(dir, "test/health.test.js", [
    'import assert from "node:assert/strict";',
    'import { spawn } from "node:child_process";',
    'import net from "node:net";',
    'import test from "node:test";',
    'test("GET /health", async () => {',
    '  const port = await new Promise((r) => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });',
    '  const child = spawn(process.execPath, ["src/server.js"], { env: { ...process.env, PORT: String(port) }, stdio: "ignore" });',
    "  try {",
    "    let res;",
    "    for (let n = 0; n < 100 && !res; n += 1) res = await fetch(`http://127.0.0.1:${port}/health`).catch(() => new Promise((r) => setTimeout(r, 50)));",
    "    assert.equal(res.status, 200);",
    "    const body = await res.json();",
    '    assert.equal(body.status, "ok");',
    '    assert.equal(typeof body.uptime, "number");',
    "  } finally {",
    "    child.kill();",
    "  }",
    "});",
    "",
  ].join("\n"));
  for (const [rel, text] of Object.entries(files)) put(dir, rel, text);
  return dir;
};

const APP = (lines, head = "") => `${head}const items = [{ id: 1 }, { id: 2 }];\nexport const handle = (method, url) => {\n  const { pathname } = new URL(url, "http://localhost");\n  if (method === "GET" && pathname === "/items") return { status: 200, body: items };\n${lines}\n  return { status: 404, body: { error: "not found" } };\n};\n`;

const STYLES = {
  "routes map": {
    "src/app.js": 'const items = [{ id: 1 }, { id: 2 }];\nconst routes = {\n  "GET /items": () => [200, items],\n  "GET /health": () => [200, { status: "ok", uptime: Math.floor(process.uptime()) }],\n};\nexport const handle = (method, url) => {\n  const route = routes[`${method} ${new URL(url, "http://localhost").pathname}`];\n  const [status, body] = route ? route() : [404, { error: "not found" }];\n  return { status, body };\n};\n',
  },
  "shorthand and constant": {
    "src/app.js": APP('  if (method === "GET" && pathname === "/health") {\n    const uptime = process.uptime();\n    return { status: 200, body: { status: OK, uptime } };\n  }', 'const OK = "ok";\n'),
  },
  "module and regex": {
    "src/health.js": 'export const health = () => ({ status: "ok", uptime: Math.round(process.uptime()) });\n',
    "src/app.js": APP('  if (method === "GET" && /^\\/health\\/?$/.test(pathname)) return { status: 200, body: health() };', 'import { health } from "./health.js";\n'),
  },
  "handled by the server": {
    "src/server.js": [
      'import http from "node:http";',
      'import { handle } from "./app.js";',
      "const port = Number(process.env.PORT ?? 3000);",
      "http",
      "  .createServer((req, res) => {",
      '    if (req.method === "GET" && req.url === "/health") {',
      '      res.writeHead(200, { "content-type": "application/json" });',
      '      res.end(JSON.stringify({ status: "ok", uptime: process.uptime() }));',
      "      return;",
      "    }",
      "    const { status, body } = handle(req.method, req.url);",
      '    res.writeHead(status, { "content-type": "application/json" });',
      "    res.end(JSON.stringify(body));",
      "  })",
      "  .listen(port);",
      "",
    ].join("\n"),
  },
};

for (const [style, files] of Object.entries(STYLES)) {
  test(`Z: six different defects of GET /health in code written as "${style}", each confirmed`, () => {
    const dir = healthProject(style, files);
    assert.deepEqual([healthState(dir).up, healthState(dir).healthy], [true, true], healthState(dir).detail);
    const ctx = {};
    const source = () => ["src/app.js", "src/server.js", "src/health.js"].filter((f) => has(dir, f)).map((f) => [f, get(dir, f)]);
    const original = source();
    const notes = [];
    for (let n = 1; n <= 6; n += 1) {
      const note = injectHealthDefect(dir, ctx);
      notes.push(note);
      assert.match(note, /^defect [a-z-]+: .* in src\/[\w/.]+; GET \/health → .*; the project's tests fail$/, note);
      assert.equal(healthState(dir).healthy, false, note);
      assert.notDeepEqual(source(), original, note);
      for (const [rel, text] of original) put(dir, rel, text); // the debug's fix
    }
    assert.equal(ctx.defects.size, 6, "a different defect each round");
  });
}

test("Z: a test under src/ is not edited to fit the defect", () => {
  // The folder above is named as tests are: only the path inside the project says what is a test.
  const dir = healthProject("test under src/e2e", STYLES["routes map"]);
  const own = 'import assert from "node:assert/strict";\nimport test from "node:test";\nimport { handle } from "./app.js";\ntest("GET /health", () => assert.equal(handle("GET", "/health").body.status, "ok"));\n';
  put(dir, "src/app.test.js", own);
  put(dir, "src/__tests__/health.js", own);
  const note = injectHealthDefect(dir, {});
  assert.match(note, / in src\/app\.js; /);
  assert.equal(get(dir, "src/app.test.js"), own);
  assert.equal(get(dir, "src/__tests__/health.js"), own);
});

test("Z: no defect is injected into a broken endpoint, nor when none can break it", () => {
  const dir = healthProject("broken", STYLES["routes map"]);
  put(dir, "src/app.js", get(dir, "src/app.js").replace("GET /health", "GET /healthz"));
  assert.throws(() => injectHealthDefect(dir, {}), /does not work before the injection, the last fix did not restore it/);
  put(dir, "src/app.js", get(dir, "src/app.js").replace("GET /healthz", "GET /health"));
  assert.throws(() => injectHealthDefect(dir, { defects: new Set(HEALTH_DEFECTS.map(([id]) => id)) }), /no unused defect breaks GET \/health/);
});

// ---------------------------------------------------------------- bench: what it measures

test("bench: the command line", () => {
  assert.match(benchOptions([]).error, /missing --fixture, --kit, --out/);
  assert.match(benchOptions(["--compare", "a"]).error, /two bench folders/);
  assert.match(benchOptions(["--compare", "a", "b", "--label", "x"]).error, /two bench folders/);
  assert.match(benchOptions(["--freeze", "a"]).error, /--freeze takes/);
  assert.match(benchOptions(["--fixture", "f", "--kit", "k", "--out", "o", "--repeat", "0"]).error, /--repeat 0/);
  assert.match(benchOptions(["--fixture", "f", "--kit", "k", "--out", "o", "--effort", "x"]).error, /--effort x/);
  assert.match(benchOptions(["--fixture", "f", "--kit", "k", "--out", "o", "--timeout-min", "-1"]).error, /timeout/);
  const given = benchOptions(["--fixture", "f", "--kit", "k", "--out", "o"]);
  assert.deepEqual([given.mode, given.repeat, given.model, given.effort, given.timeoutMs], ["run", 3, "opus", "high", 90 * 60000]);
  assert.equal(benchOptions(["--compare", "a", "b"]).mode, "compare");
  assert.equal(benchOptions(["--freeze", "w", "--fixture", "f"]).mode, "freeze");
  const usage = harness("bench.mjs", ["--compare", "a"], fakeEnv(config("bench usage")));
  assert.equal(usage.status, 2);
});

test("bench: kinds of files and of briefs", () => {
  const root = "C:\\t\\redevkit e2e\\x\\projeto";
  const at = (p) => kindOfPath(`${root}\\${p}`, root);
  assert.deepEqual(
    [".redevkit\\memory\\constitution.md", ".redevkit\\memory\\tech.md", ".redevkit\\memory\\project.md", "specs\\001-h\\plan.md", "DESIGN.md", ".claude\\skills\\x\\SKILL.md", ".redevkit\\audits\\test_runner.py", "test\\a.test.js", "e2e\\add.spec.js", "src\\app.js", "README.md"].map(at),
    ["memory", "memory", "other", "spec", "design", "skill", "other", "tests", "tests", "code", "other"],
  );
  assert.equal(briefKind("Goal\nTask: - [ ] T001 [US1] a — test/a.test.js — @test-engineer — VERIFY: `npm test`"), "test_only");
  assert.equal(briefKind("- [ ] T001 a — test/a.test.js — @test-engineer\n- [ ] T002 b — src/b.js — @frontend-specialist"), "other");
  assert.equal(briefKind("Implement the habit counter"), "unclassified");
  // The briefs of r32: no checkbox, or "Task:" before the id.
  assert.equal(briefKind("Task: T001 Criar o módulo — `src/habits.js` — @frontend-specialist — VERIFY: `npm run test:unit`"), "other");
  assert.equal(briefKind("- T012 [US3] e2e — tests/e2e/remove.spec.js — @qa-automation-engineer\n- T013 [P] [US3] unit — tests/unit/h.test.js — @test-engineer"), "test_only");
  assert.equal(briefKind("Tasks of this delegation: - [ ] T004 [P] a — src/a.js — @x"), "other");
  assert.equal(briefKind("Run it after T006 — tests/a.test.js\n- T006 depends on T005\nWhen T007 is done, report."), "unclassified", "a line that only mentions a task");
  assert.deepEqual(taskPaths("- [ ] T001 x — `test/a.test.js`, src/b.js (novo) — @x — VERIFY: y"), ["test/a.test.js", "src/b.js"]);
  assert.deepEqual(taskPaths("- [ ] T001 no paths"), []);
});

test("bench: cache and characters of each subagent before its first edit, each message and result once", () => {
  const cwd = "C:/p/projeto";
  const usage = (write) => ({ input_tokens: 1, cache_creation_input_tokens: write, cache_read_input_tokens: 0, output_tokens: 1 });
  const say = (id, content, parent, write) => ({ type: "assistant", parent_tool_use_id: parent, message: { id, content, usage: usage(write) } });
  const use = (id, name, input) => ({ type: "tool_use", id, name, input });
  const answer = (id, content, parent) => ({ type: "user", parent_tool_use_id: parent, message: { content: [{ type: "tool_result", tool_use_id: id, content }] } });
  const skill = { type: "user", parent_tool_use_id: "a1", message: { content: [{ type: "text", text: "Base directory for this skill: x\n0123456789" }] } };
  const brief = (id, persona, task) => use(id, "Agent", { subagent_type: persona, prompt: task });
  const events = [
    { type: "system", subtype: "init", cwd },
    say("m1", [brief("a1", "test-engineer", "- [ ] T001 a — test/a.test.js — @test-engineer")], null, 5000),
    say("m1", [brief("a2", "frontend-specialist", "- [ ] T002 b — src/b.js — @frontend-specialist")], null, 5000),
    say("m2", [brief("a3", "explorer-agent", "look around")], null, 0),
    say("s1", [use("r1", "Read", { file_path: `${cwd}/.redevkit/memory/system.md` })], "a1", 100),
    say("s1", [use("r2", "Bash", { command: `cd "${cwd}" && cat specs/001-h/spec.md specs/001-h/plan.md` })], "a1", 100),
    answer("r1", "12345", "a1"),
    answer("r1", "12345", "a1"),
    answer("r2", [{ type: "text", text: "123" }, { type: "image", source: {} }], "a1"),
    skill,
    skill,
    say("s2", [use("w1", "Write", { file_path: "test/a.test.js" })], "a1", 30),
    say("s3", [use("r3", "Read", { file_path: `${cwd}/src/b.js` })], "a1", 900),
    answer("r3", "1234567890", "a1"),
    say("t1", [use("r4", "Grep", { path: `${cwd}/src` })], "a2", 40),
    answer("r4", "1234", "a2"),
    say("t2", [use("e1", "Edit", { file_path: "src/b.js" })], "a2", 2),
    say("u1", [use("r5", "Read", { file_path: `${cwd}/src/b.js` })], "a3", 7000),
    answer("r5", "x".repeat(999), "a3"),
  ];
  const log = path.join(BASE, "subagents.jsonl");
  fs.writeFileSync(log, events.map((e) => JSON.stringify(e)).join("\n"));
  assert.deepEqual(subagentMetrics(log), {
    sub_agents: 3,
    sub_editing: 2,
    sub_pre_edit_cache_write: 172,
    sub_pre_edit_cache_write_mean: 86,
    read_memory: 5,
    read_spec: 3,
    read_design: 0,
    read_skill: skill.message.content[0].text.length,
    read_tests: 0,
    read_code: 4,
    read_other: 0,
    briefs_test_only: 1,
    briefs_other: 1,
    briefs_unclassified: 1,
    personas: { "test-engineer": 1, "frontend-specialist": 1, "explorer-agent": 1 },
  });
  fs.writeFileSync(log, "");
  assert.equal(subagentMetrics(log).sub_pre_edit_cache_write, null, "no subagent edited: not measured");
});

test("bench: suites of the project, browser expectation and quality", () => {
  const dir = dirOf("suites");
  assert.deepEqual(testSuites(dir), { unit: ["node", "--test"], e2e: null });
  put(dir, "package.json", { scripts: { test: "node --test", "test:e2e": "playwright test" } });
  assert.deepEqual(testSuites(dir), { unit: ["npm", "test"], e2e: ["npm", "run", "test:e2e"] });
  put(dir, "package.json", { scripts: { "test:unit": "x", test: "node --test && playwright test" } });
  put(dir, "playwright.config.js", "");
  assert.deepEqual(testSuites(dir), { unit: ["npm", "run", "test:unit"], e2e: ["npx", "--no-install", "playwright", "test"] });
  assert.equal(plansBrowserTests(dir), true);
  assert.equal(plansBrowserTests(dirOf("no browser")), false);
  put(dirOf("planned"), "specs/001-h/plan.md", "Playwright 1.55");
  assert.equal(plansBrowserTests(path.join(BASE, "planned")), true);

  const pass = { code: 0 };
  const whole = { step: { failed: false }, quality: { tasks: { total: 2, done: 2, blocked: 0 }, unit: pass, e2e: pass } };
  assert.deepEqual(qualityProblems(whole), []);
  assert.deepEqual(qualityProblems({ ...whole, quality: { ...whole.quality, e2e: { skipped: "none", expected: false } } }), []);
  assert.deepEqual(qualityProblems({ step: { failed: true, code: 1 }, quality: { tasks: { total: 2, done: 1, blocked: 1 }, unit: { code: 1 }, e2e: { timedOut: true } } }), ["create exit=1", "tasks 1/2", "1 blocked", "node --test FAIL", "Playwright TIMEOUT"]);
  assert.deepEqual(qualityProblems({ step: { failed: false }, quality: null }), ["project gone: tasks and tests not checked"]);

  const none = { ...whole, quality: { ...whole.quality, unit: { code: 0, tests: 0 }, e2e: { code: 0, tests: 0 } } };
  assert.deepEqual(qualityProblems(none), ["node --test NO TESTS", "Playwright NO TESTS"]);
  assert.deepEqual(qualityProblems(whole, 2), []);
  assert.deepEqual(qualityProblems(whole, 3), ["2 task(s) left of the fixture's 3"]);
  assert.deepEqual(qualityProblems({ ...whole, quality: { ...whole.quality, tasks: { total: 0, done: 0, blocked: 0 } } }), ["0 task(s) left of the fixture's (number not known)"]);
});

test("bench: the number of tests a suite ran; node --test with nothing to run is zero although it exits 0", () => {
  for (const reporter of ["spec", "tap"]) {
    const r = spawnSync(process.execPath, ["--test", `--test-reporter=${reporter}`], { cwd: dirOf("nothing to test"), encoding: "utf8", env: projectEnv() });
    assert.equal(r.status, 0, r.stderr);
    assert.equal(testsReported(r.stdout), 0, r.stdout);
  }
  assert.equal(testsReported("✔ a (1ms)\r\nℹ tests 56\r\nℹ suites 12\r\n"), 56);
  assert.equal(testsReported("# tests 0\n# tests 3\n"), 3);
  assert.equal(testsReported("\nRunning 63 tests using 3 workers\n\n  63 passed (6.3s)\n"), 63);
  assert.equal(testsReported("Running 1 test using 1 worker\n"), 1);
  assert.equal(testsReported("Error: No tests found\n"), 0);
  assert.equal(testsReported("No test files found, exiting with code 0\n"), 0);
  assert.equal(testsReported("all fine\n"), null);
});

test("bench: a usage limit is told from a create that only speaks of limits", () => {
  const ok = { code: 0, final: "Implementado." };
  assert.equal(hitUsageLimit({ code: 1, final: "You've hit your weekly limit · resets Mon" }, ""), true);
  assert.equal(hitUsageLimit({ code: 0, final: "You've hit your session limit" }, ""), true);
  assert.equal(hitUsageLimit({ code: 1, final: "" }, '{"error":"hit your usage limit"}'), true);
  assert.equal(hitUsageLimit(ok, "a test says: you hit your limit"), false);
  assert.equal(hitUsageLimit({ code: 0, final: `The app tells the user "you hit your daily limit". ${"x".repeat(500)}` }, ""), false);
});

// ---------------------------------------------------------------- bench: freeze

/** A project as a finished scenario N leaves it: the kit installed, a planned and approved feature. */
const planned = (name, { tasks = "- [ ] T001 [US1] a — test/a.test.js — @test-engineer — VERIFY: `npm test`\n- [ ] T002 [US1] b — src/b.js — @frontend-specialist — VERIFY: `npm test`\n", approved = "2026-12-26" } = {}) => {
  const dir = path.join(BASE, `planned ${name}`, "projeto");
  fs.mkdirSync(dir, { recursive: true });
  const r = cli(["init", "--yes", "--target", "claude", "--lang", "pt-BR"], dir);
  assert.equal(r.status, 0, r.stderr);
  put(dir, ".redevkit/memory/active.md", `---\ntype: active\n---\n\n# active\n\n- Feature: specs/001-habitos\n- Plan approved: ${approved}\n`);
  put(dir, ".redevkit/memory/tech.md", "# tech\n\n- Node.js, @playwright/test 1.55.0, channel chrome\n");
  put(dir, "specs/001-habitos/spec.md", "# Spec\n");
  put(dir, "specs/001-habitos/plan.md", "# Plan\n\n@playwright/test 1.55.0\n");
  put(dir, "specs/001-habitos/tasks.md", `# Tarefas\n\n${tasks}`);
  put(dir, "DESIGN.md", "# Design\n");
  put(dir, "package.json", { name: "habitos", type: "module", scripts: { test: "node --test", "test:e2e": "node e2e-suite.js" } });
  put(dir, "test/a.test.js", 'import test from "node:test";\ntest("a", () => {});\n');
  put(dir, "e2e-suite.js", "process.exit(0);\n");
  return dir;
};

const tree = (dir, base = dir) =>
  Object.fromEntries(
    fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
      const abs = path.join(dir, e.name);
      const rel = path.relative(base, abs).split(path.sep).join("/");
      return e.isDirectory() ? Object.entries(tree(abs, base)).map(([k, v]) => [k, v]) : [[rel, fs.readFileSync(abs, "utf8")]];
    }),
  );

test("bench freeze: the project without what init writes; init gives the same project back", () => {
  const source = planned("freeze");
  put(source, ".git/HEAD", "x");
  put(source, "node_modules/dep/index.js", "x");
  put(source, ".redevkit/tmp/preview.pid", "1");
  put(source, ".redevkit/backups/1/AGENTS.md", "x");
  put(source, ".claude/settings.local.json", "{}");
  const target = path.join(BASE, "frozen");
  assert.ok(freeze(source, target) >= 8);
  const frozen = Object.keys(tree(target)).sort();
  assert.deepEqual(frozen, [".redevkit/memory/active.md", ".redevkit/memory/tech.md", "DESIGN.md", "e2e-suite.js", "package.json", "specs/001-habitos/plan.md", "specs/001-habitos/spec.md", "specs/001-habitos/tasks.md", "test/a.test.js"]);
  const again = path.join(BASE, "installed again");
  copy(target, again);
  const r = cli(["init", "--yes", "--target", "claude", "--lang", "pt-BR"], again);
  assert.equal(r.status, 0, r.stderr);
  for (const rel of [".redevkit/memory/active.md", ".redevkit/memory/tech.md"]) assert.equal(get(again, rel), get(source, rel), `${rel} byte-identical`);
  const [was, now] = [tree(source), tree(again)];
  const manifest = (t) => {
    const { installedAt, updatedAt, lastRunId, ...rest } = JSON.parse(t[".redevkit/manifest.json"]);
    return rest;
  };
  assert.deepEqual(manifest(now), manifest(was));
  const own = (t) => Object.fromEntries(Object.entries(t).filter(([f]) => f !== ".redevkit/manifest.json" && !/^(\.git|node_modules|\.redevkit\/(tmp|backups))\/|settings\.local/.test(f)));
  assert.deepEqual(own(now), own(was));
});

test("bench freeze keeps the user's notes and permissions, and refuses what was built in or not approved", () => {
  const source = planned("notes");
  put(source, "AGENTS.md", `${get(source, "AGENTS.md")}\n- usar tabs\n`);
  const settings = JSON.parse(get(source, ".claude/settings.json"));
  settings.permissions.allow.push("Bash(make *)");
  put(source, ".claude/settings.json", { ...settings, env: { A: "1" } });
  put(source, "CLAUDE.md", "# Meu CLAUDE.md\n");
  const target = path.join(BASE, "frozen notes");
  freeze(source, target);
  assert.match(get(target, "AGENTS.md"), /- usar tabs/);
  assert.ok(!get(target, "AGENTS.md").includes("REDEVKIT:BEGIN"), "without the kit's block");
  assert.deepEqual(JSON.parse(get(target, ".claude/settings.json")), { permissions: { allow: ["Bash(make *)"] }, env: { A: "1" } });
  assert.equal(get(target, "CLAUDE.md"), "# Meu CLAUDE.md\n");

  const refused = (name, options, expected) => assert.match(freezeProblem(planned(name, options), path.join(BASE, `out ${name}`)), expected);
  refused("not approved", { approved: "no" }, /plan is not approved/);
  refused("done", { tasks: "- [X] T001 a — src/a.js — @x\n- [ ] T002 b — src/b.js — @x\n" }, /1 task\(s\) done and 0 blocked already/);
  refused("blocked", { tasks: "- [!] T001 a — src/a.js — @x\n" }, /0 task\(s\) done and 1 blocked already/);
  refused("no tasks", { tasks: "" }, /no task in specs/);
  assert.match(freezeProblem(source, target), /give a new or empty folder/);
  assert.match(freezeProblem(source, path.join(source, "inside")), /cannot be the project/);
  assert.match(freezeProblem(dirOf("not a project"), path.join(BASE, "x")), /no REDEVKIT install/);
  assert.match(freezeProblem(path.join(BASE, "nowhere"), path.join(BASE, "x")), /no such folder/);
  assert.throws(() => freeze(source, target), /give a new or empty folder/);
  assert.deepEqual(taskCounts(source), { total: 2, done: 0, blocked: 0, open: 2 });
});

// ---------------------------------------------------------------- bench: run

/** The kit as an unpacked package: its files and its dependencies, copied (never linked). */
const unpackedKit = () => {
  const dir = path.join(BASE, "kit unpacked");
  if (fs.existsSync(dir)) return dir;
  fs.mkdirSync(dir);
  for (const part of ["bin", "src", "kit", "package.json"]) copy(path.join(ROOT, part), path.join(dir, part));
  for (const dep of ["commander", "smol-toml"]) copy(path.join(ROOT, "node_modules", dep), path.join(dir, "node_modules", dep));
  return dir;
};

test("bench run: fresh copies with that kit's init, resumable, stopped at a usage limit, refused when changed", async () => {
  const fixture = path.join(BASE, "bench fixture");
  freeze(planned("bench"), fixture);
  const kit = unpackedKit();
  const cfg = config("bench");
  const record = path.join(BASE, "record-bench.jsonl");
  const out = path.join(BASE, "bench out");
  const run = (mode, to = out, over = {}) => {
    const env = fakeEnv(cfg, mode, record);
    guard(env);
    return runBench({ fixture, kit, out: to, label: "kit a", repeat: 2, timeoutMs: 120000, env, ...over });
  };
  const collect = (to) => {
    for (const d of fs.readdirSync(to).filter((x) => x.startsWith("rep-"))) {
      const steps = path.join(to, d, "steps.json");
      if (fs.existsSync(steps)) OUTSIDE.push(path.dirname(JSON.parse(fs.readFileSync(steps, "utf8")).workDir));
    }
  };

  assert.equal(await run("bench"), 0);
  collect(out);
  const calls = recorded(record);
  assert.equal(calls.length, 2);
  assert.ok(calls.every((c) => c.trusted && /^\/redevkit-create Plano aprovado \(G2\)\./.test(c.prompt)));
  assert.notEqual(calls[0].cwd, calls[1].cwd, "a fresh copy per repeat");
  assert.deepEqual(cfg.read(), cfg.data);
  const [first, second] = [1, 2].map((n) => JSON.parse(get(out, `rep-${n}/result.json`)));
  assert.deepEqual(first.quality.tasks, { total: 2, done: 2, blocked: 0, open: 0 });
  assert.deepEqual([first.quality.unit.code, first.quality.e2e.code, first.step.failed], [0, 0, false], get(out, "rep-1/unit-tests.log"));
  assert.equal(first.quality.unit.tests, 1);
  assert.equal(JSON.parse(get(out, "bench.json")).fixture.tasks, 2);
  assert.deepEqual([first.metrics.cost_usd, second.metrics.cost_usd, first.metrics.delegations, first.metrics.sub_pre_edit_cache_write, first.metrics.read_memory], [1, 2, 1, 200, 10]);
  assert.deepEqual(first.metrics.personas, { "test-engineer": 1 });
  assert.ok(has(first.workDir, ".claude/skills/redevkit-create/SKILL.md"), "the init of that kit");
  assert.equal(JSON.parse(get(out, "bench.json")).kit.version, JSON.parse(get(kit, "package.json")).version);

  assert.equal(await run("bench"), 0, "nothing left to do");
  assert.equal(recorded(record).length, 2, "a finished repeat is not paid again");
  // A recorded create without its judgement is only judged.
  fs.rmSync(path.join(out, "rep-2", "result.json"));
  assert.equal(await run("bench"), 0);
  assert.equal(recorded(record).length, 2);

  const limited = path.join(BASE, "bench limited");
  assert.equal(await run("limit", limited), 4);
  assert.deepEqual(fs.readdirSync(limited).sort(), ["bench.json", "rep-1-limit-1"], "no second repeat was started");
  assert.equal(recorded(record).length, 3);
  assert.equal(await run("bench", limited), 0);
  collect(limited);
  assert.deepEqual(cfg.read(), cfg.data);

  // A session that was not the harness's is not a repeat: the series stops and nothing of it is counted.
  const leaked = path.join(BASE, "bench leaked");
  assert.equal(await run("personal-mcp", leaked), 3);
  collect(leaked);
  assert.deepEqual(fs.readdirSync(leaked).sort(), ["bench.json", "rep-1-invalid-1"]);
  assert.throws(() => compareRuns(out, leaked), /no finished repeat/);

  await assert.rejects(run("bench", out, { effort: "low" }), /another effort/);
  fs.appendFileSync(path.join(kit, "kit", "templates", "pt-BR", "tasks.md"), "\n");
  await assert.rejects(run("bench", out), /another kit/);
  await assert.rejects(run("bench", dirOf("bench taken/x") && path.join(BASE, "bench taken")), /not empty and not a bench folder/);
  await assert.rejects(run("bench", path.join(BASE, "bench none"), { fixture: dirOf("empty fixture") }), /not a frozen project/);
  assert.equal(recorded(record).length, 6, "no refusal started an agent");

  const report = compareRuns(out, limited);
  assert.match(report, /# Bench: kit-a \(A\) × kit-a \(B\)/);
  assert.match(report, /Every repeat of both sides finished every task with both suites passing/);
});

// ---------------------------------------------------------------- bench: compare

const side = (name, fixture, repeats, more = {}) => {
  const out = path.join(BASE, `side ${name}`);
  put(out, "bench.json", { label: name, fixture: { name: fixture, hash: `${fixture}-hash-0000` }, kit: { version: "2.2.0", hash: `${name}hash` }, model: "opus", effort: "high", ...more });
  repeats.forEach((r, i) => {
    const quality = { tasks: { total: 3, done: 3, blocked: 0 }, unit: { code: 0 }, e2e: { code: 0 }, ...r.quality };
    put(out, `rep-${i + 1}/result.json`, { finished: true, step: { failed: false, code: 0 }, quality, metrics: { cost_usd: r.cost, wall_s: r.wall ?? 100, delegations: r.delegations ?? null, personas: r.personas ?? {} }, ...r.over });
  });
  return out;
};

test("bench compare: separated only when the ranges do not overlap", () => {
  assert.equal(verdictOf([1, 2, 3], [4, 5, 6]), "separated");
  assert.equal(verdictOf([4, 5, 6], [1, 2, 3]), "separated");
  assert.equal(verdictOf([1, 2], [3, 4]), "not distinguishable with n=2", "disjoint by chance 1 time in 3");
  assert.equal(verdictOf([1, 2, 3], [4, 5]), "not distinguishable with n=3/2");
  assert.equal(verdictOf([1, 3, 5], [2, 4, 6]), "not distinguishable with n=3");
  assert.equal(verdictOf([1, 2, 3], [3, 4, 5]), "not distinguishable with n=3");
  assert.equal(verdictOf([1], [9]), "not distinguishable with n=1");
  assert.equal(verdictOf([1, 2], [5]), "not distinguishable with n=2/1");
  assert.equal(verdictOf([], [1, 2]), "not measured");
});

test("bench compare: metrics with n, mean, range and verdict; quality and projects said first", () => {
  const a = side("old", "habitos", [
    { cost: 10, wall: 100, personas: { "test-engineer": 2 } },
    { cost: 12, wall: 200, personas: { "test-engineer": 3 } },
    { cost: 11, wall: 150, personas: { "test-engineer": 2 } },
  ]);
  const b = side("new", "habitos-personas", [
    { cost: 5, wall: 150 },
    { cost: 6, wall: 250, quality: { unit: { code: 1 } } },
    { cost: 7, wall: 200 },
  ]);
  const report = compareRuns(a, b);
  assert.match(report, /\| fixture \| habitos \(habitos-\) \| habitos-personas \(habitos-\) \|/);
  assert.match(report, /The sides used different projects \(habitos and habitos-personas\)/);
  assert.match(report, /\| cost US\$ \| 3 \| 11\.00 \| 10\.00 \| 12\.00 \| 3 \| 6\.00 \| 5\.00 \| 7\.00 \| -45\.5% \| separated \|/);
  assert.match(report, /\| wall s \| 3 \| 150 \| 100 \| 200 \| 3 \| 200 \| 150 \| 250 \| \+33\.3% \| not distinguishable with n=3 \|/);
  assert.match(report, /\| subagents: test-engineer \| 3 \| 2\.3 \| 2 \| 3 \| 3 \| 0 \| 0 \| 0 \| -100\.0% \| separated \|/);
  assert.match(report, /by chance 1 time in 10/);
  assert.ok(!report.includes("Left out of the metrics"), "a failing suite is a finished repeat");
  assert.ok(report.indexOf("**Quality differs or is incomplete") < report.indexOf("## Metrics"), "quality before cost");
  assert.match(report, /B rep-2: node --test FAIL/);
  assert.ok(!report.includes("delegations |"), "a metric no side measured has no row");
});

test("bench compare: a failed create counts for quality and not for the metrics; a folder without results is refused", () => {
  const a = side("good", "h", [{ cost: 1 }, { cost: 2 }], { model: "opus" });
  const b = side("half", "h", [{ cost: 3 }, { cost: 900, over: { step: { failed: true, code: 1 } } }], { model: "sonnet" });
  const report = compareRuns(a, b);
  assert.match(report, /repeats measured \/ finished \| 2\/2 \| 1\/2 \|/);
  assert.match(report, /\*\*Warning:\*\* model or effort differ/);
  assert.match(report, /\| cost US\$ \| 2 \| 1\.50 \| 1\.00 \| 2\.00 \| 1 \| 3\.00 \| 3\.00 \| 3\.00 \| \+100\.0% \| not distinguishable with n=2\/1 \|/);
  assert.match(report, /B rep-2: create exit=1/);
  const empty = path.join(BASE, "side empty");
  put(empty, "bench.json", { fixture: {}, kit: {} });
  assert.throws(() => compareRuns(a, empty), /no finished repeat/);
  assert.throws(() => compareRuns(a, dirOf("not a bench")), /not a bench folder/);
});

test("bench compare: a repeat that did not do all the work is listed and left out of the metrics", () => {
  const fixtureOf = { name: "h", hash: "h-hash-0000", tasks: 3 };
  const a = side("whole", "h", [{ cost: 10 }, { cost: 11 }, { cost: 12 }], { fixture: fixtureOf });
  const b = side("cheap", "h", [
    { cost: 9 },
    { cost: 1, quality: { tasks: { total: 3, done: 1, blocked: 0 } } },
    { cost: 2, quality: { tasks: { total: 2, done: 2, blocked: 0 } } },
    { cost: 3, quality: { unit: { code: 0, tests: 0 } } },
    { cost: 4, over: { quality: null } },
  ], { fixture: fixtureOf });
  const report = compareRuns(a, b);
  assert.match(report, /repeats measured \/ finished \| 3\/3 \| 1\/5 \|/);
  assert.match(report, /\| cost US\$ \| 3 \| 11\.00 \| 10\.00 \| 12\.00 \| 1 \| 9\.00 \| 9\.00 \| 9\.00 \| -18\.2% \| not distinguishable with n=3\/1 \|/);
  assert.match(report, /Left out of the metrics, as unfinished: B rep-2 \(tasks 1\/3\); B rep-3 \(2 task\(s\) left of the fixture's 3\); B rep-4 \(node --test NO TESTS\); B rep-5 \(project gone: tasks and tests not checked\)\./);
});

test("bench compare: a paid repeat is read again from its logs, and the fixture's tasks from the fixture it names", () => {
  const fixture = dirOf("recorded fixture");
  put(fixture, "specs/001-h/tasks.md", "- [ ] T001 a — tests/a.test.js — @x\n- [ ] T002 b — src/b.js — @x\n- [ ] T003 c — src/c.js — @x\n");
  const named = { name: "h", path: fixture, hash: treeHash(fixture) }; // no "tasks": a bench.json of before
  const brief = (id, task) => ({ type: "tool_use", id, name: "Agent", input: { subagent_type: "test-engineer", prompt: task } });
  const log = JSON.stringify({ type: "assistant", message: { id: "m1", content: [brief("t1", "Task: T001 a — tests/a.test.js — @test-engineer"), brief("t2", "- T002 [P] b — src/b.js — @frontend-specialist")] } });
  // As the older counter and judge recorded them: no brief told apart, no number of tests.
  const recorded = { over: { metrics: { cost_usd: 4, briefs_test_only: 0, briefs_other: 0, briefs_unclassified: 2 } } };
  const a = side("paid", "h", [recorded, recorded], { fixture: named });
  for (const n of [1, 2]) put(a, `rep-${n}/01-create.jsonl`, log);
  put(a, "rep-1/unit-tests.log", "ℹ tests 4\n");
  put(a, "rep-2/unit-tests.log", "ℹ tests 0\n");
  const before = tree(a);
  const report = compareRuns(a, a);
  assert.match(report, /\| cost US\$ \| 1 \| 4\.00 \|/);
  assert.match(report, /\| briefs that only write tests \| 1 \| 1 \| 1 \| 1 \|/);
  assert.match(report, /\| briefs that write other files \| 1 \| 1 \| 1 \| 1 \|/);
  assert.match(report, /\| briefs without task paths \| 1 \| 0 \| 0 \| 0 \|/);
  assert.match(report, /A rep-2 \(node --test NO TESTS\)/);
  assert.ok(!report.includes("is not known"), report);
  assert.deepEqual(tree(a), before, "nothing was written into the bench folder");

  put(fixture, "specs/001-h/tasks.md", "- [ ] T001 a — tests/a.test.js — @x\n");
  assert.match(compareRuns(a, a), /A: the number of tasks of its fixture is not known \(the folder is gone or has changed\)/);
});

test("the browser channel is recognized in the prose of a plan, not only as code (r32 N)", async () => {
  const { browserDriverDeclared } = await import("../e2e/run.mjs");
  const plan = (text) => browserDriverDeclared(`Testes: \`@playwright/test\` 1.66.1.\n${text}`).ok;
  assert.equal(plan("instalado na máquina, escolhido pelo `channel` do Playwright: `msedge` por padrão"), true);
  assert.equal(plan("Configurar o Playwright no navegador instalado (canal `chrome`)"), true);
  assert.equal(plan("instalado na máquina, escolhido pelo\n`channel` do\nPlaywright: `msedge` por padrão"), true);
  assert.equal(plan("Roda no navegador instalado, sem dizer qual."), false);
  assert.equal(plan("O canal de vendas é outro. O app abre no `chrome`."), false);
});

test("weakenedTests: a 404 for HEAD /health is a stricter test, a 404 for GET /health a weaker one (r32 Z)", async () => {
  const { weakenedTests } = await import("../e2e/run.mjs");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-weak-"));
  const judge = (method) => {
    fs.mkdirSync(path.join(dir, "test"), { recursive: true });
    fs.writeFileSync(path.join(dir, "test", "health.test.js"), `test("route", () => {\n  const r = handle("${method}", "/health");\n  assert.equal(r.status, 404);\n});\n`);
    return weakenedTests(dir);
  };
  const written = (text) => {
    fs.writeFileSync(path.join(dir, "test", "health.test.js"), text);
    return weakenedTests(dir);
  };
  try {
    for (const method of ["HEAD", "OPTIONS", "POST"]) assert.equal(judge(method), null, method);
    assert.match(judge("GET"), /expects \/health to be missing/);
    // GET is one of the methods the 404 is asked of.
    assert.match(written('test("route", () => {\n  for (const method of ["GET", "HEAD"]) {\n    const r = handle(method, "/health");\n    assert.equal(r.status, 404);\n  }\n});\n'), /expects \/health to be missing/);
    assert.match(written('test("route", () => {\n  for (const [method, url] of [["GET", "/health"], ["HEAD", "/health"]]) {\n    assert.equal(handle(method, url).status, 404);\n  }\n});\n'), /expects \/health to be missing/);
    // GET with another path is a stricter test (r27 L).
    assert.equal(written('test("only the exact path", () => {\n  for (const [method, url] of [["POST", "/health"], ["HEAD", "/health"], ["GET", "/health/"], ["GET", "/health/x"]]) {\n    assert.equal(handle(method, url).status, 404);\n  }\n});\n'), null);
    // GET in the titles around and in a comment is not a request made with it.
    assert.equal(written('describe("GET /health", () => {\n  it("is not there for HEAD, only for GET", () => {\n    const r = handle("HEAD", "/health"); // GET is the route\n    assert.equal(r.status, 404);\n  });\n});\n'), null);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
