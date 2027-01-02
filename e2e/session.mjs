// The Claude Code session of an E2E run: the environment its process gets, the trust the harness
// registers for the project folder, and what the stream says the session loaded.
//
// Claude Code ignores the permissions of .claude/settings.json in a folder nobody trusted, and `claude -p`
// cannot ask. Until 2.2.0 every step log said so ("Ignoring N permissions.allow entries"): the kit's own
// list never applied. The trust is `projects["<folder>"].hasTrustDialogAccepted` of .claude.json, keyed
// by the root of the git repository the folder is in, else by the folder, with forward slashes.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { copiedSubagents, fromAntigravity, isAntigravity } from "./antigravity.mjs";

/** Without the user's settings the user's model and effort are gone too: a run states both. */
export const DEFAULT_MODEL = "opus";
export const DEFAULT_EFFORT = "high";
export const EFFORTS = ["low", "medium", "high", "xhigh", "max"];

/** Variables of a parent Claude Code session, and of its way to the API. */
const SESSION_VAR = /^(?:CLAUDECODE$|CLAUDE_|ANTHROPIC_|AI_AGENT$)/i;
/**
 * What stays: where the configuration is, how a user authenticates (which provider, which endpoint,
 * which credentials) and what Claude Code needs to start. Model choices do not: a run states its own.
 */
const KEPT_VARS = new Set([
  "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH",
  // the Anthropic API, a gateway, a login
  "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS",
  "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_OAUTH_REFRESH_TOKEN",
  "CLAUDE_CODE_CLIENT_CERT", "CLAUDE_CODE_CLIENT_KEY", "CLAUDE_CODE_CLIENT_KEY_PASSPHRASE",
  "ANTHROPIC_PROFILE", "ANTHROPIC_CONFIG_DIR", "ANTHROPIC_ORGANIZATION_ID", "ANTHROPIC_WORKSPACE_ID",
  "ANTHROPIC_FEDERATION_RULE_ID", "ANTHROPIC_IDENTITY_TOKEN", "ANTHROPIC_IDENTITY_TOKEN_FILE",
  // Amazon Bedrock
  "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_SKIP_BEDROCK_AUTH",
  "ANTHROPIC_BEDROCK_BASE_URL", "ANTHROPIC_BEDROCK_MANTLE_BASE_URL", "ANTHROPIC_BEDROCK_REGION_PREFIX",
  // Google Vertex AI
  "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_SKIP_VERTEX_AUTH", "ANTHROPIC_VERTEX_PROJECT_ID", "ANTHROPIC_VERTEX_BASE_URL",
  // Microsoft Foundry and Claude Platform on AWS
  "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_SKIP_FOUNDRY_AUTH",
  "ANTHROPIC_FOUNDRY_API_KEY", "ANTHROPIC_FOUNDRY_AUTH_TOKEN", "ANTHROPIC_FOUNDRY_BASE_URL", "ANTHROPIC_FOUNDRY_RESOURCE",
  "CLAUDE_CODE_USE_ANTHROPIC_AWS", "ANTHROPIC_AWS_API_KEY", "ANTHROPIC_AWS_BASE_URL", "ANTHROPIC_AWS_WORKSPACE_ID",
]);

/** The environment of a `claude` process of the harness: `env` without the variables of a parent session. */
export const childEnv = (env) => Object.fromEntries(Object.entries(env).filter(([k]) => !SESSION_VAR.test(k) || KEPT_VARS.has(k.toUpperCase())));

/** The text of a file, "" when there is none (or a folder has that name). */
export const readIf = (p) => (fs.statSync(p, { throwIfNoEntry: false })?.isFile() ? fs.readFileSync(p, "utf8") : "");

/**
 * The events of a JSON Lines transcript; a line that is not JSON (the prompt, stderr) is left out. Those
 * of Antigravity come as the events of a Claude transcript (antigravity.mjs), so one reader serves both.
 */
export const jsonLines = (file) => {
  const events = readIf(file)
    .split("\n")
    .filter((l) => l.startsWith("{"))
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
  // The calls of the subagents of agy are not in its stream: they were copied beside the log.
  return isAntigravity(events) ? fromAntigravity(events, copiedSubagents(file)) : events;
};

// ---------------------------------------------------------------- trust

const isObject = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const sleep = (ms) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);

/** Claude Code's global configuration. The harness reads and writes it, and never creates it. */
export const claudeConfigFile = (env = process.env) => path.join(env.CLAUDE_CONFIG_DIR ? path.resolve(env.CLAUDE_CONFIG_DIR) : os.homedir(), ".claude.json");

/** The key of a folder in `projects`: the long real path, with forward slashes. */
export const trustKey = (projectDir) => fs.realpathSync.native(projectDir).replace(/\\/g, "/");

/**
 * The repository a folder is inside of, when it is not the root of one itself: Claude Code would look
 * the trust up under that root, and the harness must not trust somebody's repository.
 */
export const enclosingRepository = (projectDir) => {
  const dir = fs.realpathSync.native(projectDir);
  if (fs.existsSync(path.join(dir, ".git"))) return null;
  for (let d = path.dirname(dir); d !== path.dirname(d); d = path.dirname(d)) if (fs.existsSync(path.join(d, ".git"))) return d;
  return null;
};

/** Runs `fn` while holding the folder `<file>.lock`, which is how Claude Code locks the file. */
const withLock = (file, waitMs, fn) => {
  const lock = `${file}.lock`;
  const end = Date.now() + waitMs;
  for (;;) {
    try {
      fs.mkdirSync(lock);
      break;
    } catch (e) {
      if (e.code !== "EEXIST") throw e;
      if (Date.now() >= end) throw new Error(`${file} is locked: ${lock} was still there after ${waitMs} ms (with no Claude Code running, delete that folder)`);
      sleep(100);
    }
  }
  try {
    return fn();
  } finally {
    fs.rmdirSync(lock);
  }
};

/** { data, text } of the configuration. No message ever quotes the file: it holds account data. */
const readConfig = (file) => {
  let text = null;
  try {
    text = fs.readFileSync(file, "utf8");
  } catch (e) {
    throw new Error(e.code === "ENOENT" ? `${file} does not exist: run Claude Code once and log in (the harness never creates it)` : `${file} cannot be read (${e.code})`);
  }
  let data = null;
  try {
    data = JSON.parse(text.replace(/^\uFEFF/, ""));
  } catch {
    // the parser's own message quotes the text
  }
  if (!isObject(data) || (data.projects !== undefined && !isObject(data.projects))) throw new Error(`${file} is not the JSON that Claude Code writes: it was not changed`);
  return { data, text };
};

/** A temporary file beside it, flushed, then a rename: a reader sees the old file or the new one, after a crash too. */
const writeConfig = (file, data, previousText) => {
  const tmp = `${file}.${process.pid}.${Date.now()}.tmp`;
  try {
    fs.writeFileSync(tmp, `${JSON.stringify(data, null, 2)}${previousText.endsWith("\n") ? "\n" : ""}`, { flag: "wx", mode: fs.statSync(file).mode & 0o777, flush: true });
    for (let n = 0; ; n += 1) {
      try {
        fs.renameSync(tmp, file);
        return;
      } catch (e) {
        // Windows refuses a rename onto a file another process is reading.
        if (n >= 30 || !["EPERM", "EACCES", "EBUSY"].includes(e.code)) throw e;
        sleep(100);
      }
    }
  } finally {
    fs.rmSync(tmp, { force: true });
  }
};

/**
 * Marks `projectDir` as trusted in `file`. Returns { key, restore }: restore() puts the entry back as it
 * was (removes it when there was none), also after Claude Code added its own fields to it.
 */
export const registerTrust = (file, projectDir, { waitMs = 10000 } = {}) => {
  const outer = enclosingRepository(projectDir);
  if (outer) throw new Error(`${projectDir} is inside the repository ${outer}: Claude Code would look the trust up under that root; use a project folder outside every repository`);
  readConfig(file); // fails here, with its own message, before anything is locked or paid
  const target = fs.realpathSync(file);
  const key = trustKey(projectDir);
  /** Rewrites the file with `change(projects)` applied, from a copy read under the lock. */
  const rewrite = (change) =>
    withLock(target, waitMs, () => {
      const { data, text } = readConfig(target);
      const projects = { ...data.projects };
      change(projects, data);
      writeConfig(target, { ...data, projects }, text);
    });
  let previous;
  let hadProjects = true;
  rewrite((projects, data) => {
    hadProjects = data.projects !== undefined;
    previous = Object.hasOwn(projects, key) ? projects[key] : undefined;
    projects[key] = { ...(isObject(previous) ? previous : {}), hasTrustDialogAccepted: true };
  });
  let restored = false;
  return {
    key,
    restore: () => {
      if (restored) return;
      withLock(target, waitMs, () => {
        const { data, text } = readConfig(target);
        const projects = { ...data.projects };
        if (previous === undefined) delete projects[key];
        else projects[key] = previous;
        const next = { ...data, projects };
        if (!hadProjects && !Object.keys(projects).length) delete next.projects;
        writeConfig(target, next, text);
      });
      restored = true;
    },
  };
};

// ---------------------------------------------------------------- what the session loaded

/** The line `claude -p` writes on stderr when it ignores the project's permissions. */
const UNTRUSTED = /^[^{#\r\n][^\r\n]*workspace has not been trusted[^\r\n]*/m;
/** A server that ships with Claude Code and may load under --strict-mcp-config: reported, not a failure. */
const BUILTIN_MCP = /^mcp__claude-artifacts__/;

/**
 * What a Claude step log says about its session: whether the project was trusted (with the key Claude
 * Code wanted), and from the system/init event the model, the number of tools, the MCP tools and
 * servers, the number of skills, the version, and the context of the first request of the main session.
 */
export const stepEnvironment = (file) => {
  const warning = UNTRUSTED.exec(readIf(file))?.[0];
  const events = jsonLines(file);
  const init = events.find((e) => e.type === "system" && e.subtype === "init");
  const usage = events.find((e) => e.type === "assistant" && !e.parent_tool_use_id && e.message?.usage)?.message.usage;
  const mcp = (init?.tools ?? []).filter((t) => String(t).startsWith("mcp__"));
  const personal = mcp.filter((t) => !BUILTIN_MCP.test(t));
  return {
    untrusted: warning !== undefined,
    ...(warning ? { trustKey: /projects\["((?:[^"\\]|\\.)*)"\]/.exec(warning)?.[1] ?? null } : {}),
    ...(init
      ? {
          model: init.model ?? null,
          tools: (init.tools ?? []).length,
          mcpTools: personal,
          builtinMcpTools: mcp.length - personal.length,
          mcpServers: (init.mcp_servers ?? []).map((s) => s?.name ?? String(s)),
          skills: (init.skills ?? []).length,
          version: init.claude_code_version ?? null,
        }
      : {}),
    ...(usage ? { context: (usage.input_tokens ?? 0) + (usage.cache_creation_input_tokens ?? 0) + (usage.cache_read_input_tokens ?? 0) } : {}),
  };
};

/** The ids of the tool calls a transcript shows as refused by the permission system. */
export const refusedIds = (events) =>
  new Set([
    ...events.filter((e) => e.type === "system" && e.subtype === "permission_denied").map((e) => e.tool_use_id),
    ...events.flatMap((e) => (e.type === "result" && Array.isArray(e.permission_denials) ? e.permission_denials.map((d) => d.tool_use_id) : [])),
  ]);

/** The shell calls of a Claude transcript: { command, denied, ran } (`ran`: it has a result and was not refused). */
export const shellCalls = (file) => {
  const events = jsonLines(file);
  const refused = refusedIds(events);
  const blocks = (type) => events.filter((e) => e.type === type && Array.isArray(e.message?.content)).flatMap((e) => e.message.content);
  const answered = new Set(blocks("user").filter((c) => c.type === "tool_result").map((c) => c.tool_use_id));
  return blocks("assistant")
    .filter((c) => c.type === "tool_use" && (c.name === "Bash" || c.name === "PowerShell"))
    .map((c) => ({ command: String(c.input?.command ?? ""), denied: refused.has(c.id), ran: answered.has(c.id) && !refused.has(c.id) }));
};
