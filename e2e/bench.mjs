#!/usr/bin/env node
// Bench of redevkit-create alone: two kit versions on the same planned project, several repeats each.
// One E2E scenario varied 24% in cost with the same kit, so one run of each version proves nothing.
//
// Usage:
//   node e2e/bench.mjs --freeze <workDir> --fixture <new-dir>   (free: the project of a finished scenario N)
//   node e2e/bench.mjs --fixture <dir> --kit <repo or unpacked package> --out <dir> [--label x]
//                      [--repeat 3] [--model opus] [--effort high] [--timeout-min 90]
//   node e2e/bench.mjs --compare <outA> <outB>                  (free: runs no agent)
// Exit: 0 done, 1 a create failed, 2 wrong command line or refused, 3 the harness failed, 4 stopped at a
// usage limit (run the same command again later: finished repeats are not paid again).
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { spawnArgs, which } from "../src/commands/doctor.js";
import { isEmptyNotes, isPointer, removeAgentsBlock } from "../src/core/context-files.js";
import { renderClaudePointer } from "../src/core/render.js";
import { projectEnv } from "./defects.mjs";
import {
  copyDir, CREATE_STEP, diffSnapshots, finalMessage, isTestPath, killTree, planApproved, runStep, snapshot, stepFailed,
  taskCounts, taskPaths, trackChild, trustForRun,
} from "./run.mjs";
import { claudeConfigFile, DEFAULT_EFFORT, DEFAULT_MODEL, EFFORTS, jsonLines, readIf, stepEnvironment } from "./session.mjs";
import { scenarioCounters, scenarioTiming } from "./timing.mjs";

/** A command line or a folder the bench will not work with (exit 2). */
class Refusal extends Error {}
const refuse = (message) => {
  throw new Refusal(message);
};

const LOG = "01-create.jsonl";
const SUITE_LOGS = { unit: "unit-tests.log", e2e: "e2e-tests.log" };
const SUITE_TIMEOUT_MS = 10 * 60000;

const realOf = (p) => (fs.existsSync(p) || path.dirname(p) === p ? fs.realpathSync.native(p) : path.join(realOf(path.dirname(p)), path.basename(p)));
const contains = (dir, p) => {
  const rel = path.relative(dir, p);
  return !path.isAbsolute(rel) && rel.split(path.sep)[0] !== "..";
};

/** The files under a folder, without git, dependencies and Python caches. A link is never followed. */
const filesOf = (dir, base = dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    if (e.isSymbolicLink() || [".git", "node_modules", "__pycache__"].includes(e.name)) return [];
    const abs = path.join(dir, e.name);
    return e.isDirectory() ? filesOf(abs, base) : [path.relative(base, abs).split(path.sep).join("/")];
  });

// ---------------------------------------------------------------- freeze

/** Written by init or left by a run, besides the files its manifest lists. */
const NOT_PROJECT = /^\.redevkit\/(manifest\.json$|redevkit\.lock$|backups\/|tmp\/|conflicts\/)|^\.codex\/config\.toml$|^\.claude\/settings\.local\.json$/;

const readJson = (file) => {
  try {
    return JSON.parse(fs.readFileSync(file, "utf8"));
  } catch {
    return null;
  }
};

/** .claude/settings.json without the permissions init wrote; null when nothing else is in it. */
const ownSettings = (text, managed) => {
  const data = JSON.parse(text);
  const allow = (data.permissions?.allow ?? []).filter((a) => !managed.includes(a));
  const permissions = { ...data.permissions, allow };
  if (!allow.length) delete permissions.allow;
  const rest = { ...data, permissions };
  if (!Object.keys(permissions).length) delete rest.permissions;
  return Object.keys(rest).length ? `${JSON.stringify(rest, null, 2)}\n` : null;
};

/** Why `source` cannot be frozen into `target`, or null: only a planned project that nothing was built in. */
export const freezeProblem = (source, target) => {
  if (!fs.statSync(source, { throwIfNoEntry: false })?.isDirectory()) return `${source}: no such folder`;
  if (!readJson(path.join(source, ".redevkit", "manifest.json"))?.files) return `${source}: no REDEVKIT install (.redevkit/manifest.json)`;
  if (!planApproved(source)) return `${source}: the plan is not approved (no "- Plan approved: <date>" in .redevkit/memory/active.md)`;
  const tasks = taskCounts(source);
  if (!tasks.total) return `${source}: no task in specs/*/tasks.md`;
  if (tasks.done + tasks.blocked) return `${source}: ${tasks.done} task(s) done and ${tasks.blocked} blocked already; freeze a project that nothing was built in`;
  const [from, to] = [realOf(source), realOf(target)];
  if (contains(from, to) || contains(to, from)) return `--fixture ${target}: it cannot be the project, nor a folder inside or above it`;
  if (fs.existsSync(target) && (!fs.statSync(target).isDirectory() || fs.readdirSync(target).length)) return `--fixture ${target}: give a new or empty folder`;
  return null;
};

/**
 * Copies the project of a planned run into `target`: its files, specs, DESIGN.md and memory, without what
 * init writes (the kit's files, its permissions, the AGENTS.md block, the CLAUDE.md pointer), so that
 * the init of any kit version installs itself into it. Returns the number of files.
 */
export const freeze = (source, target) => {
  const problem = freezeProblem(source, target);
  if (problem) refuse(problem);
  const manifest = readJson(path.join(source, ".redevkit", "manifest.json"));
  const pointers = ["pt-BR", "en"].map((lang) => renderClaudePointer({ lang }));
  let count = 0;
  for (const rel of filesOf(source)) {
    if (Object.hasOwn(manifest.files, rel) || NOT_PROJECT.test(rel)) continue;
    const from = path.join(source, ...rel.split("/"));
    let content = null;
    if (rel === "AGENTS.md") {
      content = removeAgentsBlock(fs.readFileSync(from, "utf8"));
      if (!content.trim() || isEmptyNotes(content)) continue;
    } else if (rel === "CLAUDE.md" && isPointer(fs.readFileSync(from, "utf8"), pointers)) continue;
    else if (rel === ".claude/settings.json") {
      content = ownSettings(fs.readFileSync(from, "utf8"), manifest.config?.claudeAllow ?? []);
      if (content === null) continue;
    }
    const to = path.join(target, ...rel.split("/"));
    fs.mkdirSync(path.dirname(to), { recursive: true });
    if (content === null) fs.copyFileSync(from, to);
    else fs.writeFileSync(to, content);
    count += 1;
  }
  return count;
};

// ---------------------------------------------------------------- what a repeat measures

/** One hash for the files of a folder (or of some parts of it): names and bytes. */
export const treeHash = (root, parts = ["."]) => {
  const files = parts.flatMap((part) => {
    const at = fs.statSync(path.join(root, part), { throwIfNoEntry: false });
    return !at ? [] : at.isDirectory() ? filesOf(path.join(root, part), root) : [part];
  });
  const hash = crypto.createHash("sha256");
  for (const rel of files.sort()) hash.update(`${rel}\0`).update(fs.readFileSync(path.join(root, rel))).update("\0");
  return hash.digest("hex").slice(0, 16);
};

export const kitIdentity = (dir) => {
  const root = path.resolve(dir);
  const pkg = readJson(path.join(root, "package.json"));
  if (!pkg?.version || !fs.existsSync(path.join(root, "bin", "redevkit.js"))) refuse(`--kit ${dir}: not a REDEVKIT repository or package (package.json and bin/redevkit.js)`);
  return { dir: root, version: pkg.version, hash: treeHash(root, ["bin", "src", "kit", "package.json"]) };
};

export const READ_KINDS = ["memory", "spec", "design", "skill", "tests", "code", "other"];
const EDITS = new Set(["Edit", "Write", "MultiEdit", "NotebookEdit"]);
const READERS = /^(?:cat|head|tail|sed|awk|grep|rg|less|more|type|Get-Content|gc)\b/i;
const FILE_NAME = /\.(md|mdx|txt|json|[cm]?[jt]sx?|css|scss|html|py|ya?ml|toml|sh|ps1|go|rs|java|rb|php|svg)$/i;

/** The kind of a file of the project; `memory` is the constitution, system.md and tech.md. */
export const kindOfPath = (file, root = "") => {
  let rel = String(file).replace(/\\/g, "/");
  const base = root.replace(/\\/g, "/").replace(/\/+$/, "");
  if (base && rel.toLowerCase().startsWith(`${base.toLowerCase()}/`)) rel = rel.slice(base.length + 1);
  if (/(^|\/)\.redevkit\/memory\/(constitution|system|tech)\.md$/i.test(rel)) return "memory";
  // A search names a folder as often as a file.
  if (/(^|\/)specs(\/|$)/.test(rel)) return "spec";
  if (/(^|\/)DESIGN\.md$/.test(rel)) return "design";
  if (/(^|\/)\.(claude|agents)\/skills(\/|$)/.test(rel)) return "skill";
  if (/(^|\/)\.(redevkit|claude|agents|codex)(\/|$)/.test(rel)) return "other";
  if (isTestPath(rel) || /(^|\/)(tests?|__tests__|e2e)\/?$/.test(rel)) return "tests";
  if (/(^|\/)(src|lib)(\/|$)/.test(rel)) return "code";
  return /\.([cm]?[jt]sx?|css|scss|html|json|py|go|rs|java|kt|cs|php|rb|vue|svelte|sh|ps1|ya?ml|toml|sql)$/i.test(rel) ? "code" : "other";
};

/** What a tool call read. A shell command that reads files of one kind counts as that kind. */
const kindOfCall = (name, input = {}, root) => {
  if (name === "Read") return kindOfPath(input.file_path ?? "", root);
  if (name === "Skill") return "skill";
  if (name === "Grep") return input.path ? kindOfPath(input.path, root) : "other";
  if (name !== "Bash" && name !== "PowerShell") return "other";
  let command = String(input.command ?? "").trim();
  let folder = "";
  const cd = /^cd\s+("[^"]*"|'[^']*'|[^\s;&|]+)\s*(?:&&|;)\s*/.exec(command);
  if (cd) {
    folder = cd[1].replace(/^["']|["']$/g, "");
    command = command.slice(cd[0].length);
  }
  if (!READERS.test(command)) return "other";
  const files = (command.match(/"[^"]*"|'[^']*'|[^\s;&|<>()"']+/g) ?? []).map((t) => t.replace(/^["']|["']$/g, "")).filter((t) => !t.startsWith("-") && FILE_NAME.test(t));
  const kinds = new Set(files.map((f) => kindOfPath(folder && !/^([A-Za-z]:|\/)/.test(f) ? `${folder}/${f}` : f, root)));
  return kinds.size === 1 ? [...kinds][0] : "other";
};

/**
 * A task line of a brief. A brief is not tasks.md: the line may open with "Task:" and needs no checkbox
 * ("- T004 [P] [US1] … — @persona"). The "— @persona" of the task format is what tells it from a line
 * that only mentions a task.
 */
const BRIEF_TASK = /^\s*(?:Tasks?\b[^\n:]{0,60}:\s*)?(?:-\s+)?(?:\[[ xX!]\]\s+)?T\d{3,}\b.*—\s*@[\w-]+/;

/** A brief by the paths of its task lines: it only writes tests, or not; without them it is not told. */
export const briefKind = (prompt) => {
  const paths = String(prompt ?? "").split(/\r?\n/).filter((l) => BRIEF_TASK.test(l)).map(taskPaths);
  if (!paths.length || paths.some((p) => !p.length)) return "unclassified";
  return paths.flat().every(isTestPath) ? "test_only" : "other";
};

const charsOf = (content) =>
  typeof content === "string" ? content.length : Array.isArray(content) ? content.reduce((n, c) => n + (c?.type === "text" ? String(c.text).length : 0), 0) : 0;

/**
 * What the subagents of a create cost before they changed a file, from the stream (a request counted once
 * per message.id, a result once per tool_use_id): the cache they wrote up to their first Edit or Write,
 * and the characters their tools returned before it, by kind of file. A subagent that edited no file is
 * only counted. Also the delegations by persona and by kind of brief.
 */
export const subagentMetrics = (file, workDir = "") => {
  const events = jsonLines(file);
  const root = events.find((e) => e.type === "system" && e.subtype === "init")?.cwd ?? workDir;
  const agents = new Map();
  const results = new Map();
  const seen = new Set();
  const briefs = [];
  for (const e of events) {
    if (!e.message) continue;
    const key = e.parent_tool_use_id ? (e.agent_id ?? e.parent_tool_use_id) : null;
    if (key !== null && !agents.has(key)) agents.set(key, { requests: new Map(), reads: [], skills: new Set(), editedIn: undefined });
    const agent = key === null ? null : agents.get(key);
    const content = Array.isArray(e.message.content) ? e.message.content : [];
    if (e.type === "assistant") {
      if (agent && e.message.id && e.message.usage) agent.requests.set(e.message.id, e.message.usage);
      for (const c of content) {
        if (c.type !== "tool_use" || seen.has(c.id)) continue;
        seen.add(c.id);
        if (!agent) {
          if (c.name === "Agent" || c.name === "Task") briefs.push(c.input ?? {});
        } else if (agent.editedIn === undefined) {
          if (EDITS.has(c.name)) agent.editedIn = e.message.id;
          else agent.reads.push({ id: c.id, kind: kindOfCall(c.name, c.input, root) });
        }
      }
    } else if (e.type === "user") {
      for (const c of content) {
        if (c.type === "tool_result" && !results.has(c.tool_use_id)) results.set(c.tool_use_id, charsOf(c.content));
        // The text of a loaded skill comes as a message to the agent, not as the result of the call.
        if (agent && agent.editedIn === undefined && c.type === "text" && /^Base directory for this skill:/.test(c.text ?? "") && !agent.skills.has(c.text)) {
          agent.skills.add(c.text);
          agent.reads.push({ chars: c.text.length, kind: "skill" });
        }
      }
    }
  }
  const editing = [...agents.values()].filter((a) => a.editedIn !== undefined);
  let written = 0;
  const read = Object.fromEntries(READ_KINDS.map((k) => [k, 0]));
  for (const a of editing) {
    for (const [id, usage] of a.requests) {
      written += usage.cache_creation_input_tokens ?? 0;
      if (id === a.editedIn) break;
    }
    for (const r of a.reads) read[r.kind] += r.chars ?? results.get(r.id) ?? 0;
  }
  const personas = {};
  const kinds = { test_only: 0, other: 0, unclassified: 0 };
  for (const b of briefs) {
    const persona = b.subagent_type ?? "general-purpose";
    personas[persona] = (personas[persona] ?? 0) + 1;
    kinds[briefKind(b.prompt)] += 1;
  }
  const measured = (value) => (editing.length ? value : null);
  return {
    sub_agents: agents.size,
    sub_editing: editing.length,
    sub_pre_edit_cache_write: measured(written),
    sub_pre_edit_cache_write_mean: measured(Math.round(written / editing.length)),
    ...Object.fromEntries(READ_KINDS.map((k) => [`read_${k}`, measured(read[k])])),
    briefs_test_only: kinds.test_only,
    briefs_other: kinds.other,
    briefs_unclassified: kinds.unclassified,
    personas,
  };
};

/** The metrics of one repeat: times, tokens, cost and counters of timing.mjs, and the subagents'. */
export const repeatMetrics = (dir, workDir) => {
  const { step: _, ...timing } = { ...scenarioTiming(dir).total };
  const counters = scenarioCounters(dir).total;
  const numbers = Object.fromEntries(Object.entries({ ...timing, ...counters }).map(([k, v]) => [k, Number.isFinite(v) ? v : null]));
  return { ...numbers, ...subagentMetrics(path.join(dir, LOG), workDir) };
};

// ---------------------------------------------------------------- the project's tests

/** The command of each suite of the project: its unit tests and its browser tests (null without them). */
export const testSuites = (workDir) => {
  const scripts = readJson(path.join(workDir, "package.json"))?.scripts ?? {};
  const config = ["ts", "js", "mjs", "cjs"].some((x) => fs.existsSync(path.join(workDir, `playwright.config.${x}`)));
  const plain = /(^|\s)--test\b/.test(scripts.test ?? "") && !/playwright/.test(scripts.test);
  return {
    unit: scripts["test:unit"] ? ["npm", "run", "test:unit"] : plain ? ["npm", "test"] : ["node", "--test"],
    e2e: scripts["test:e2e"] ? ["npm", "run", "test:e2e"] : config ? ["npx", "--no-install", "playwright", "test"] : null,
  };
};

/** Runs a command of the project, bounded: { command, code, timedOut, seconds }. Its output goes to `log`. */
export const runBounded = (argv, { cwd, log, timeoutMs, env = process.env }) =>
  new Promise((resolve) => {
    const [name, ...args] = argv;
    const command = argv.join(" ");
    const exe = name === "node" ? process.execPath : which(name, env);
    if (!exe) {
      resolve({ command, code: null, timedOut: false, seconds: 0, error: `${name} not found` });
      return;
    }
    const [file, rest, options] = spawnArgs(exe, args);
    // Into a file, not a pipe: a process the tests leave behind cannot keep the harness waiting.
    const fd = fs.openSync(log, "w");
    const started = Date.now();
    let timedOut = false;
    let done = false;
    const child = spawn(file, rest, { ...options, cwd, env: projectEnv(env), stdio: ["ignore", fd, fd], ...(process.platform === "win32" ? {} : { detached: true }) });
    const forget = trackChild(child);
    const timer = setTimeout(() => {
      timedOut = true;
      killTree(child);
    }, timeoutMs);
    const finish = (code, error) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      forget();
      fs.closeSync(fd);
      resolve({ command, code, timedOut, seconds: Math.round((Date.now() - started) / 1000), ...(error ? { error } : {}) });
    };
    child.once("error", (e) => finish(null, e.message));
    child.once("exit", (code) => finish(code));
  });

/**
 * How many tests a suite's output says ran: the summary of node --test (spec or TAP) or Playwright's
 * "Running N tests"; 0 when the runner says it found none; null when it says nothing of it. `node --test`
 * with no file to run exits 0, so the exit code alone would call that a pass.
 */
export const testsReported = (log) => {
  const text = String(log).replace(/\u001b\[[0-9;]*m/g, "");
  const counts = [...text.matchAll(/^(?:(?:ℹ|#) tests (\d+)|Running (\d+) tests? using\b.*?)\r?$/gm)].map((m) => Number(m[1] ?? m[2]));
  if (counts.length) return counts.reduce((a, b) => a + b, 0);
  return /^(?:Error: )?No (?:tests|test files) found/im.test(text) ? 0 : null;
};

/** `quality` with the number of tests each suite's log in `dir` reports. */
const withTests = (dir, quality) => {
  if (!quality) return quality;
  const out = { ...quality };
  for (const [suite, name] of Object.entries(SUITE_LOGS)) {
    if (!out[suite] || out[suite].skipped) continue;
    const tests = testsReported(readIf(path.join(dir, name)));
    if (tests !== null) out[suite] = { ...out[suite], tests };
  }
  return out;
};

/** True when the frozen project planned or declared browser tests: without that, no browser suite is no defect. */
export const plansBrowserTests = (fixture) => {
  const specs = path.join(fixture, "specs");
  const plans = (fs.existsSync(specs) ? fs.readdirSync(specs) : []).map((d) => path.join(specs, d, "plan.md"));
  return [...plans, path.join(fixture, "package.json")].some((f) => /playwright/i.test(readIf(f)));
};

// ---------------------------------------------------------------- one repeat

const LIMIT = /hit your [^.\n"]*limit/i;
/** A create that stopped because the account ran out: its final message is that notice, or its log says so and it failed. */
export const hitUsageLimit = (entry, log) => (LIMIT.test(entry.final ?? "") && (entry.final.length < 400 || stepFailed(entry))) || (stepFailed(entry) && LIMIT.test(log));

/** Renames an attempt's folder out of the way: what was paid for is never written over. */
const aside = (dir, why) => {
  for (let n = 1; ; n += 1) {
    const to = `${dir}-${why}-${n}`;
    if (fs.existsSync(to)) continue;
    fs.renameSync(dir, to);
    return to;
  }
};

/** The paid part: a fresh copy of the project, the init of that kit and the create. Leaves steps.json. */
const runCreate = async ({ fixture, kit, dir, name, model, effort, timeoutMs, env }) => {
  fs.mkdirSync(dir, { recursive: true });
  const workDir = path.join(fs.realpathSync.native(os.tmpdir()), "redevkit e2e", `${name}-${Date.now()}`, "projeto");
  copyDir(fixture, workDir);
  const init = spawnSync(process.execPath, [path.join(kit.dir, "bin", "redevkit.js"), "init", "--yes", "--target", "claude", "--lang", "pt-BR"], { cwd: workDir, encoding: "utf8" });
  fs.writeFileSync(path.join(dir, "00-init.log"), `${init.stdout}\n${init.stderr}`);
  if (init.status !== 0) throw new Error(`init of ${kit.dir} failed (an unpacked package needs "npm install --omit=dev" in it first): ${init.stderr}`);
  const record = { workDir, kit: kit.version, startedAt: new Date().toISOString(), environment: { model, effort, settingSources: "project,local", strictMcpConfig: true } };
  const log = path.join(dir, LOG);
  const release = trustForRun(workDir, { file: claudeConfigFile(env) });
  let entry;
  try {
    const before = snapshot(workDir);
    const r = await runStep("claude", workDir, CREATE_STEP, log, timeoutMs, [], { env, model, effort });
    entry = { ...r, cmd: CREATE_STEP.cmd, log: LOG, diff: diffSnapshots(before, snapshot(workDir)), final: finalMessage(log), environment: stepEnvironment(log) };
  } finally {
    release();
  }
  fs.writeFileSync(path.join(dir, "steps.json"), JSON.stringify({ ...record, steps: [entry] }, null, 2));
  return entry;
};

/** The free part: the project's tests, the tasks done and the metrics of the recorded create. */
const judge = async (dir, env, browser) => {
  const record = JSON.parse(fs.readFileSync(path.join(dir, "steps.json"), "utf8"));
  const [entry] = record.steps;
  const { workDir } = record;
  let quality = null;
  if (fs.existsSync(workDir)) {
    const suites = testSuites(workDir);
    const tasks = taskCounts(workDir); // before the suites: a test run must not change the answer
    const run = (suite) => (suites[suite] ? runBounded(suites[suite], { cwd: workDir, log: path.join(dir, SUITE_LOGS[suite]), timeoutMs: SUITE_TIMEOUT_MS, env }) : { skipped: "no test:e2e script and no Playwright config", expected: browser });
    quality = withTests(dir, { tasks, unit: await run("unit"), e2e: await run("e2e") });
  }
  const result = {
    finished: true,
    workDir,
    kit: record.kit,
    step: { failed: stepFailed(entry), code: entry.code, seconds: entry.seconds, ...(entry.timedOut ? { timedOut: true } : {}) },
    environment: entry.environment,
    quality,
    metrics: repeatMetrics(dir, workDir),
  };
  fs.writeFileSync(path.join(dir, "result.json"), JSON.stringify(result, null, 2));
  return result;
};

/**
 * The judged repeat in `dir`, or null. What its logs say (the subagents, the tests that ran) is read
 * again, so a repeat paid for with an older counter is not paid again. Nothing is written.
 */
const resultOf = (dir) => {
  const result = readJson(path.join(dir, "result.json"));
  if (!result?.finished) return null;
  const log = path.join(dir, LOG);
  return { ...result, quality: withTests(dir, result.quality), metrics: fs.existsSync(log) ? { ...result.metrics, ...subagentMetrics(log, result.workDir) } : result.metrics };
};

const suiteWord = (s) => (!s ? "not run" : s.skipped ? "no suite" : s.timedOut ? "TIMEOUT" : s.code !== 0 ? "FAIL" : s.tests === 0 ? "NO TESTS" : "pass");

/**
 * What keeps a repeat's work from being complete: nothing, or each thing that does. `expected` is the
 * number of tasks of the frozen project: a task the create deleted from tasks.md was not done.
 */
export const qualityProblems = ({ step, quality }, expected = null) => {
  const found = step.failed ? [step.timedOut ? "create timed out" : `create exit=${step.code}`] : [];
  if (!quality) return [...found, "project gone: tasks and tests not checked"];
  const { tasks, unit, e2e } = quality;
  if (tasks.done !== tasks.total) found.push(`tasks ${tasks.done}/${tasks.total}`);
  if (!tasks.total || tasks.total < expected) found.push(`${tasks.total} task(s) left of the fixture's ${expected ?? "(number not known)"}`);
  if (tasks.blocked) found.push(`${tasks.blocked} blocked`);
  if (suiteWord(unit) !== "pass") found.push(`node --test ${suiteWord(unit)}`);
  if (suiteWord(e2e) !== "pass" && e2e?.expected !== false) found.push(`Playwright ${suiteWord(e2e)}`);
  return found;
};

/** Runs the repeats not finished yet. Returns the exit code. */
export const runBench = async ({ fixture, kit: kitDir, out, label, repeat, model = DEFAULT_MODEL, effort = DEFAULT_EFFORT, timeoutMs, env = process.env }) => {
  const kit = kitIdentity(kitDir);
  if (!planApproved(fixture)) refuse(`--fixture ${fixture}: not a frozen project with an approved plan (see --freeze)`);
  const tasks = taskCounts(fixture);
  if (!tasks.total || tasks.done + tasks.blocked) refuse(`--fixture ${fixture}: its tasks must exist and all be open (${tasks.done} done, ${tasks.blocked} blocked, ${tasks.total} in all)`);
  const identity = { fixture: { name: path.basename(path.resolve(fixture)), path: path.resolve(fixture), hash: treeHash(fixture), tasks: tasks.total }, kit, model, effort };
  const benchFile = path.join(out, "bench.json");
  const prior = readJson(benchFile);
  if (prior) {
    const changed = [["fixture", prior.fixture?.hash, identity.fixture.hash], ["kit", prior.kit?.hash, kit.hash], ["model", prior.model, model], ["effort", prior.effort, effort]].filter(([, a, b]) => a !== b);
    if (changed.length) refuse(`--out ${out}: it holds a series with another ${changed.map(([n]) => n).join(", ")}; give a new folder`);
  } else if (fs.existsSync(out) && fs.readdirSync(out).length) refuse(`--out ${out}: not empty and not a bench folder`);
  const name = (label ?? `${kit.version}-${kit.hash.slice(0, 6)}`).replace(/[^\w.-]+/g, "-");
  fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(benchFile, JSON.stringify({ label: name, ...identity, timeoutMin: timeoutMs / 60000, startedAt: prior?.startedAt ?? new Date().toISOString() }, null, 2));
  let failed = false;
  for (let n = 1; n <= repeat; n += 1) {
    const dir = path.join(out, `rep-${n}`);
    let result = resultOf(dir);
    if (result) console.log(`[${name}] rep-${n}: finished before, not run again`);
    else {
      // A recorded create was paid for: only its judging is left.
      if (!readJson(path.join(dir, "steps.json"))?.steps?.[0]) {
        if (fs.existsSync(dir) && fs.readdirSync(dir).length) console.log(`[${name}] rep-${n}: an unfinished attempt is kept as ${aside(dir, "aborted")}`);
        console.log(`[${name}] rep-${n}: create…`);
        const entry = await runCreate({ fixture, kit, dir, name: `bench-${name}-${n}`, model, effort, timeoutMs, env });
        if (entry.error) {
          const kept = aside(dir, "aborted");
          throw new Error(`rep-${n}: the create did not start (${entry.error}); see ${kept}`);
        }
        if (hitUsageLimit(entry, readIf(path.join(dir, LOG)))) {
          console.error(`[${name}] rep-${n}: usage limit, the series stops (kept as ${aside(dir, "limit")}); run the same command later`);
          return 4;
        }
      }
      result = await judge(dir, env, plansBrowserTests(fixture));
    }
    failed ||= result.step.failed;
    const problems = qualityProblems(result, tasks.total);
    console.log(`[${name}] rep-${n}: US$ ${result.metrics.cost_usd ?? "not measured"}, ${Math.round(result.metrics.wall_s ?? 0)}s, ${problems.length ? problems.join("; ") : "complete"}`);
    if (result.environment?.untrusted || result.environment?.mcpTools?.length) {
      console.error(`[${name}] the session was not the harness's (untrusted project or personal MCP tools): the series stops, the repeat is not counted (kept as ${aside(dir, "invalid")})`);
      return 3;
    }
  }
  return failed ? 1 : 0;
};

// ---------------------------------------------------------------- compare

const METRICS = [
  ["cost_usd", "cost US$"], ["wall_s", "wall s"], ["waiting_s", "waiting for delegations s"], ["tool_s", "own tools s"], ["model_s", "own model s"],
  ["input_tokens", "input tokens"], ["cache_read_tokens", "cache read tokens"], ["cache_write_tokens", "cache write tokens"], ["output_tokens", "output tokens"],
  ["share_cache_write", "cost share: cache write"], ["share_output", "cost share: output"], ["share_cache_read", "cost share: cache read"], ["share_input", "cost share: input"],
  ["turns", "turns"], ["delegations", "delegations"], ["send_messages", "SendMessage"], ["max_parallel", "max parallel"],
  ["refused", "refused calls"], ["refused_cd", "refused: cd"], ["refused_loop", "refused: loop"], ["refused_brace", "refused: brace list"], ["refused_pipestatus", "refused: PIPESTATUS"], ["refused_exit", "refused: $?"],
  ["sub_rewrites", "subagent cache rewrites"], ["sub_rewritten_tokens", "subagent cache rewritten"], ["main_rewrites", "main cache rewrites"], ["main_rewritten_tokens", "main cache rewritten"],
  ["sub_agents", "subagents"], ["sub_editing", "subagents that edited"],
  ["sub_pre_edit_cache_write", "subagent cache written up to first edit (sum)"], ["sub_pre_edit_cache_write_mean", "subagent cache written up to first edit (mean)"],
  ["read_memory", "chars read before first edit: constitution, system, tech"], ["read_spec", "chars read before first edit: specs"], ["read_design", "chars read before first edit: DESIGN.md"],
  ["read_skill", "chars read before first edit: skills"], ["read_tests", "chars read before first edit: tests"], ["read_code", "chars read before first edit: code"], ["read_other", "chars read before first edit: other"],
  ["briefs_test_only", "briefs that only write tests"], ["briefs_other", "briefs that write other files"], ["briefs_unclassified", "briefs without task paths"],
];

const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;

/**
 * "separated" only when both sides have at least three values and their ranges do not overlap. By chance
 * alone two series of the same kit have disjoint ranges 1 time in 3 with two values a side, and 1 in 10
 * with three.
 */
export const verdictOf = (a, b) => {
  if (!a.length || !b.length) return "not measured";
  const apart = a.length > 2 && b.length > 2 && (Math.max(...a) < Math.min(...b) || Math.max(...b) < Math.min(...a));
  return apart ? "separated" : `not distinguishable with n=${a.length === b.length ? a.length : `${a.length}/${b.length}`}`;
};

/** The number of tasks of a series' project: recorded in bench.json, else counted in the fixture it names while that is unchanged. */
const fixtureTasks = ({ tasks, path: dir, hash }) =>
  tasks ?? (dir && fs.statSync(dir, { throwIfNoEntry: false })?.isDirectory() && treeHash(dir) === hash ? taskCounts(dir).total : null);

/** A repeat that did not do all the work: its cost is that of less work, so it is not compared. */
const unfinished = ({ step, quality }, expected) =>
  step.failed || !quality || !quality.tasks.total || quality.tasks.done !== quality.tasks.total || quality.tasks.total < expected ||
  [quality.unit, quality.e2e].some((s) => s?.tests === 0);

const loadSide = (out) => {
  const bench = readJson(path.join(out, "bench.json"));
  if (!bench?.fixture || !bench.kit) refuse(`${out}: not a bench folder (no bench.json)`);
  const reps = fs
    .readdirSync(out)
    .filter((d) => /^rep-\d+$/.test(d))
    .sort((a, b) => Number(a.slice(4)) - Number(b.slice(4)))
    .flatMap((d) => {
      const result = resultOf(path.join(out, d));
      return result ? [{ name: d, ...result }] : [];
    });
  if (!reps.length) refuse(`${out}: no finished repeat`);
  const expected = fixtureTasks(bench.fixture);
  // A failed or unfinished repeat shows under Quality, not in the metrics.
  return { out, bench, reps, expected, used: reps.filter((r) => !unfinished(r, expected)) };
};

const show = (key, value) => (key === "cost_usd" ? value.toFixed(2) : key.startsWith("share_") ? `${(value * 100).toFixed(1)}%` : String(Math.round(value * 10) / 10));
const table = (rows) => [rows[0], rows[0].map(() => "---"), ...rows.slice(1)].map((r) => `| ${r.map((c) => String(c).replace(/\|/g, "/")).join(" | ")} |`);

/** The report of two series, quality before cost. */
export const compareRuns = (outA, outB) => {
  const [a, b] = [loadSide(outA), loadSide(outB)];
  const sides = [["A", a], ["B", b]];
  const lines = [`# Bench: ${a.bench.label} (A) × ${b.bench.label} (B)`, ""];
  lines.push(
    ...table([
      ["", "A", "B"],
      ["fixture", ...sides.map(([, s]) => `${s.bench.fixture.name} (${s.bench.fixture.hash.slice(0, 8)})`)],
      ["kit", ...sides.map(([, s]) => `${s.bench.kit.version} (${s.bench.kit.hash.slice(0, 8)})`)],
      ["model, effort", ...sides.map(([, s]) => `${s.bench.model}, ${s.bench.effort}`)],
      ["repeats measured / finished", ...sides.map(([, s]) => `${s.used.length}/${s.reps.length}`)],
    ]),
    "",
  );
  if (a.bench.fixture.hash !== b.bench.fixture.hash) lines.push(`The sides used different projects (${a.bench.fixture.name} and ${b.bench.fixture.name}): the difference is of kit and project together.`, "");
  if (a.bench.model !== b.bench.model || a.bench.effort !== b.bench.effort) lines.push("**Warning:** model or effort differ: this is not a comparison of the kit alone.", "");
  lines.push("## Quality", "");
  const problems = [];
  const rows = [["side", "repeat", "tasks done", "blocked", "node --test", "Playwright", "problems"]];
  for (const [side, s] of sides) {
    for (const r of s.reps) {
      const found = qualityProblems(r, s.expected);
      if (found.length) problems.push(`${side} ${r.name}: ${found.join(", ")}`);
      const t = r.quality?.tasks;
      rows.push([side, r.name, t ? `${t.done}/${t.total}` : "?", t ? t.blocked : "?", suiteWord(r.quality?.unit), suiteWord(r.quality?.e2e), found.join(", ") || "none"]);
    }
  }
  lines.push(...table(rows), "");
  lines.push(
    problems.length
      ? `**Quality differs or is incomplete; read this before the cost:** ${problems.join("; ")}.`
      : "Every repeat of both sides finished every task with both suites passing.",
    "",
  );
  for (const [side, s] of sides) if (s.expected === null) lines.push(`${side}: the number of tasks of its fixture is not known (the folder is gone or has changed), so a deleted task cannot be seen.`, "");
  const left = sides.flatMap(([side, s]) => s.reps.filter((r) => !s.used.includes(r)).map((r) => `${side} ${r.name} (${qualityProblems(r, s.expected).join(", ")})`));
  if (left.length) lines.push(`Left out of the metrics, as unfinished: ${left.join("; ")}.`, "");
  lines.push("## Metrics", "");
  const personas = [...new Set(sides.flatMap(([, s]) => s.used.flatMap((r) => Object.keys(r.metrics.personas ?? {}))))].sort();
  const all = [...METRICS.map(([key, title]) => [key, title, (r) => r.metrics[key]]), ...personas.map((p) => [`persona`, `subagents: ${p}`, (r) => r.metrics.personas?.[p] ?? 0])];
  const metrics = [["metric", "A n", "A mean", "A min", "A max", "B n", "B mean", "B min", "B max", "B vs A", "verdict"]];
  for (const [key, title, of] of all) {
    const [va, vb] = [a, b].map((s) => s.used.map(of).filter((v) => Number.isFinite(v)));
    if (!va.length && !vb.length) continue;
    const cells = (v) => (v.length ? [v.length, show(key, mean(v)), show(key, Math.min(...v)), show(key, Math.max(...v))] : [0, "-", "-", "-"]);
    const delta = va.length && vb.length && mean(va) !== 0 ? (mean(vb) - mean(va)) / Math.abs(mean(va)) : null;
    metrics.push([title, ...cells(va), ...cells(vb), delta === null ? "-" : `${delta > 0 ? "+" : ""}${(delta * 100).toFixed(1)}%`, verdictOf(va, vb)]);
  }
  lines.push(...table(metrics), "");
  lines.push("\"separated\": the two ranges do not overlap, with at least three repeats a side; under that no row is called so, read the min and max columns. With 3 a side, two series of the same kit still do not overlap by chance 1 time in 10, so among some 40 rows a few are expected to: a hint, not a proof.");
  return lines.join("\n");
};

// ---------------------------------------------------------------- command line

const USAGE = `usage: node e2e/bench.mjs --freeze <workDir> --fixture <new-dir>
       node e2e/bench.mjs --fixture <dir> --kit <dir> --out <dir> [--label x] [--repeat 3] [--model ${DEFAULT_MODEL}] [--effort ${DEFAULT_EFFORT}] [--timeout-min 90]
       node e2e/bench.mjs --compare <outA> <outB>`;

export const benchOptions = (argv) => {
  const fail = (message) => ({ error: `${message}\n${USAGE}` });
  let values;
  let positionals;
  try {
    ({ values, positionals } = parseArgs({ args: argv, allowPositionals: true, options: Object.fromEntries(["freeze", "fixture", "kit", "label", "repeat", "out", "compare", "model", "effort", "timeout-min"].map((f) => [f, { type: "string" }])) }));
  } catch (e) {
    return fail(e.message);
  }
  const given = Object.keys(values);
  const empty = given.find((f) => values[f] === "");
  if (empty) return fail(`--${empty} has no value`);
  if (values.compare !== undefined) {
    return given.length === 1 && positionals.length === 1 ? { mode: "compare", a: path.resolve(values.compare), b: path.resolve(positionals[0]) } : fail("--compare takes two bench folders and nothing else");
  }
  if (positionals.length) return fail(`unexpected argument: ${positionals[0]}`);
  if (values.freeze !== undefined) {
    return values.fixture && given.length === 2 ? { mode: "freeze", workDir: path.resolve(values.freeze), fixture: path.resolve(values.fixture) } : fail("--freeze takes a work folder and --fixture");
  }
  const missing = ["fixture", "kit", "out"].filter((f) => !values[f]);
  if (missing.length) return fail(`missing --${missing.join(", --")}`);
  const repeat = Number(values.repeat ?? "3");
  if (!Number.isInteger(repeat) || repeat < 1 || repeat > 20) return fail(`--repeat ${values.repeat}: a whole number from 1 to 20`);
  const timeoutMs = Number(values["timeout-min"] ?? "90") * 60000;
  if (!(timeoutMs >= 1 && timeoutMs <= 2 ** 31 - 1)) return fail(`--timeout-min ${values["timeout-min"]}: not a number of minutes greater than 0`);
  const effort = values.effort ?? DEFAULT_EFFORT;
  if (!EFFORTS.includes(effort)) return fail(`--effort ${effort}: one of ${EFFORTS.join(", ")}`);
  return {
    mode: "run",
    fixture: path.resolve(values.fixture),
    kit: path.resolve(values.kit),
    out: path.resolve(values.out),
    label: values.label ?? null,
    repeat,
    model: values.model ?? DEFAULT_MODEL,
    effort,
    timeoutMs,
  };
};

const main = async () => {
  const given = benchOptions(process.argv.slice(2));
  if (given.error) {
    console.error(given.error);
    process.exitCode = 2;
    return;
  }
  try {
    if (given.mode === "compare") console.log(compareRuns(given.a, given.b));
    else if (given.mode === "freeze") console.log(`frozen: ${freeze(given.workDir, given.fixture)} file(s) in ${given.fixture}`);
    else process.exitCode = await runBench(given);
  } catch (e) {
    console.error(e instanceof Refusal ? e.message : e);
    process.exitCode = e instanceof Refusal ? 2 : 3;
  }
};

// Real paths on both sides, as in run.mjs (M11).
const invokedDirectly = () => {
  try {
    return Boolean(process.argv[1]) && fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
};
if (invokedDirectly()) await main();
