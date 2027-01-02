import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const BIN = path.join(ROOT, "bin", "redevkit.js");
export const FIXTURE_KIT = path.join(ROOT, "test", "fixtures", "kit");

/** Temp project dir whose path has a space and an accent (Windows lesson). */
export const tmpProject = (label = "projeto ação") => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "redevkit-test-"));
  const dir = path.join(base, label);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
};

export const rm = (dir) => fs.rmSync(path.dirname(dir), { recursive: true, force: true });

/**
 * An environment that cannot reach the agents of this machine: an empty PATH (not even the folder of
 * node, where npm may have installed `claude` or `codex`; `agy` has a folder of its own) and a Codex
 * home that does not exist. Tests start node by its absolute path, so they need no PATH. `extra` may
 * add a PATH of fakes.
 */
export const agentFreeEnv = (extra = {}) => ({
  ...Object.fromEntries(Object.entries(process.env).filter(([k]) => k.toUpperCase() !== "PATH")),
  PATH: "",
  CODEX_HOME: path.join(os.tmpdir(), "redevkit-test-no-codex-home"),
  ...extra,
});

/** Runs the CLI. `doctor` probes the tools on the PATH, agents included, so it gets agentFreeEnv. */
export const cli = (args, cwd, env = {}) =>
  spawnSync(process.execPath, [BIN, ...args], {
    cwd,
    encoding: "utf8",
    env: { ...(args[0] === "doctor" ? agentFreeEnv() : process.env), REDEVKIT_NO_TTY: "1", ...env },
    input: "",
  });

/** Runs the CLI as in a terminal, with `input` as what the user types: it takes both ends for a TTY and asks. */
export const inTerminal = (args, cwd, input) =>
  spawnSync(process.execPath, [BIN, ...args], {
    cwd,
    encoding: "utf8",
    env: { ...process.env, NODE_OPTIONS: "--import=data:text/javascript,process.stdin.isTTY=true;process.stdout.isTTY=true", REDEVKIT_NO_TTY: "" },
    input,
  });

export const read = (dir, rel) => fs.readFileSync(path.join(dir, ...rel.split("/")), "utf8");
export const write = (dir, rel, text) => {
  const p = path.join(dir, ...rel.split("/"));
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, text);
};
/** Copies a file or a folder. Not fs.cpSync: on Windows, Node.js 22 writes a non-ASCII path wrong. */
export const copy = (src, dst) => {
  if (!fs.statSync(src).isDirectory()) return fs.copyFileSync(src, dst);
  fs.mkdirSync(dst, { recursive: true });
  for (const name of fs.readdirSync(src)) copy(path.join(src, name), path.join(dst, name));
};
export const has = (dir, rel) => fs.existsSync(path.join(dir, ...rel.split("/")));

/** Snapshot of every file under dir (relative path -> sha-ish content) for "no change" checks. */
export const treeState = (dir) => {
  const out = {};
  const visit = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const abs = path.join(d, e.name);
      if (e.isDirectory()) visit(abs);
      else out[path.relative(dir, abs).split(path.sep).join("/")] = fs.readFileSync(abs, "utf8");
    }
  };
  visit(dir);
  return out;
};
