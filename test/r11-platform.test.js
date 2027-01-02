// Linux, macOS (back in 3.0.0) and Windows, Node.js 26 or later. The package says it, the CLI stops
// anywhere else, and the kit gives its shell instructions for macOS too.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { NODE_MIN, SYSTEMS, unsupportedReason } from "../src/platform.js";
import { BIN, ROOT, rm, tmpProject } from "./helpers.js";

const read = (rel) => fs.readFileSync(path.join(ROOT, ...rel.split("/")), "utf8");
const json = (rel) => JSON.parse(read(rel));

// ---------------------------------------------------------------- the check

test("r11: Linux, macOS and Windows with Node.js 26 or later run the CLI", () => {
  for (const platform of ["darwin", "linux", "win32"]) {
    for (const version of ["26.0.0", "26.15.1", "27.0.0", "100.0.0"]) assert.equal(unsupportedReason(platform, version), null, `${platform} ${version}`);
  }
});

test("r11: an older Node.js is refused, by number and not by text", () => {
  // "9" sorts after "26" as text.
  for (const version of ["25.9.0", "24.1.0", "22.0.0", "20.19.5", "9.11.2"]) {
    const reason = unsupportedReason("linux", version);
    assert.match(reason, new RegExp(`Node\\.js 26 or later is required, this is Node\\.js ${version.replaceAll(".", "\\.")}\\.`), version);
    assert.match(reason, /é preciso o Node\.js 26 ou mais novo/, version);
    assert.doesNotMatch(reason, /not supported|não é suportado/, version);
  }
});

test("r11: any other system is refused, and both reasons are given when both apply", () => {
  // Whatever package.json "os" leaves out is refused, under its own name.
  for (const platform of ["freebsd", "android", "sunos"]) {
    const reason = unsupportedReason(platform, "26.0.0");
    assert.match(reason, new RegExp(`redevkit: ${platform} is not supported, only Linux, macOS and Windows\\. Nothing was changed\\.`), platform);
    assert.match(reason, new RegExp(`redevkit: o ${platform} não é suportado, só Linux, macOS e Windows\\. Nada foi alterado\\.`), platform);
    assert.doesNotMatch(reason, /Node\.js/, platform);
  }
  const both = unsupportedReason("freebsd", "24.1.0");
  assert.match(both, /freebsd is not supported/);
  assert.match(both, /Node\.js 26 or later is required/);
});

test("r11: package.json, the lock file and the check agree", () => {
  const pkg = json("package.json");
  assert.equal(pkg.engines.node, `>=${NODE_MIN}`);
  assert.equal(NODE_MIN, 26);
  assert.deepEqual(pkg.os, ["darwin", "linux", "win32"]);
  assert.deepEqual(SYSTEMS, pkg.os);
  const root = json("package-lock.json").packages[""];
  assert.deepEqual(root.engines, pkg.engines);
  assert.deepEqual(root.os, pkg.os);
  assert.equal(root.version, pkg.version);
});

// ---------------------------------------------------------------- the entry point

/** Runs the CLI as on another system or Node.js: both are overridden before any module of it loads. */
const as = (args, cwd, { platform, node }) => {
  const set = [
    platform && `Object.defineProperty(process,'platform',{value:'${platform}'})`,
    node && `Object.defineProperty(process.versions,'node',{value:'${node}'})`,
  ].filter(Boolean).join(";");
  return spawnSync(process.execPath, [BIN, ...args], {
    cwd,
    encoding: "utf8",
    env: { ...process.env, REDEVKIT_NO_TTY: "1", NODE_OPTIONS: `--import=data:text/javascript,${set}` },
    input: "",
  });
};

test("r11: the CLI stops before it does anything, with exit code 1", () => {
  const dir = tmpProject();
  try {
    for (const [system, expected] of [
      [{ platform: "freebsd" }, /freebsd is not supported/],
      [{ node: "24.1.0" }, /Node\.js 26 or later is required, this is Node\.js 24\.1\.0\./],
    ]) {
      for (const args of [["init", "--yes"], ["--version"], ["--help"]]) {
        const r = as(args, dir, system);
        assert.equal(r.status, 1, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
        assert.match(r.stderr, expected, args.join(" "));
        assert.equal(r.stdout, "", args.join(" "));
      }
    }
    assert.deepEqual(fs.readdirSync(dir), []);
  } finally {
    rm(dir);
  }
});

test("r11: on a supported system the same entry point runs the command", () => {
  for (const platform of SYSTEMS) {
    const r = as(["--version"], ROOT, { platform, node: "26.0.0" });
    assert.equal(r.status, 0, `${platform}: ${r.stderr}`);
    assert.equal(r.stdout.trim(), json("package.json").version, platform);
  }
});

test("r11: nothing loads before the check that an old Node.js could not load", () => {
  const code = (rel) => read(rel).replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "");
  const imports = (rel) => [...code(rel).matchAll(/^import\s[^;]*?from\s+"([^"]+)";/gm)].map((m) => m[1]);
  assert.deepEqual(imports("bin/redevkit.js").filter((s) => !s.startsWith("node:")), ["../src/platform.js"]);
  assert.deepEqual(imports("src/platform.js"), []);
  // Top-level await, `?.` and `??` are syntax errors in an old Node.js, before the message.
  for (const rel of ["bin/redevkit.js", "src/platform.js"]) assert.doesNotMatch(code(rel), /\bawait\b|\?\.|\?\?/, rel);
});

// ---------------------------------------------------------------- macOS instructions

// "macOS and Linux" or the same two in the other order, as a label before a command.
const UNIX = "(?:macOS and Linux|Linux and macOS|macOS/Linux|Linux/macOS)";

/** Each file that tells a machine what to run, and what it must say for macOS: [file, patterns]. */
const MACOS_INSTRUCTIONS = [
  ["kit/commands/redevkit-preview/SKILL.md", [
    new RegExp(`${UNIX}: compare \`ps -o lstart= -p <pid>\``),
    /`stat -f %Sm \.redevkit\/tmp\/preview\.pid`\s+on macOS/,
    new RegExp(`${UNIX}: \`lsof -nP -iTCP:<port> -sTCP:LISTEN\``),
    new RegExp(`${UNIX}: \`pkill -TERM -P <pid>; kill <pid>\``),
  ]],
  // The folder that ignores case.
  ["kit/commands/redevkit-test/references/code-state.md", [/ignores case\s*\([^)]*\bmacOS\b/]],
  ["kit/personas/mobile-developer.md", [/macOS\s+`~\/Library\/Android\/sdk`/, /`SKIPPED \(requires macOS\)`/]],
  ["kit/skills/bash-linux/SKILL.md", [/macOS: `sed -i '' 's\/old\/new\/g' file\.txt`/]],
  ["kit/skills/batch-operations/SKILL.md", [/# macOS \(BSD sed/, /sed -i '' 's\/\[\[:<:\]\]oldPattern\[\[:>:\]\]\/newPattern\/g'/, /sed -i '' -E \$'s\/foo\(\\r\?\)\$\/bar\\\\1\/'/]],
  ["kit/commands/redevkit-preview/references/detection.md", [new RegExp(`http\\.server <port>\` \\(${UNIX}: \`python3\``)]],
  ["kit/skills/app-builder/references/template-python-fastapi.md", [new RegExp(`${UNIX}: \`python3 -m venv venv\``)]],
  ["kit/skills/code-review-graph/SKILL.md", [new RegExp(`\`command -v code-review-graph\` \\(${UNIX}\\)`)]],
  ["e2e/run.mjs", [/"\/Applications\/Google Chrome\.app\/Contents\/MacOS\/Google Chrome",/]],
];

test("r11: the kit and the E2E runner give a macOS instruction wherever the system matters", () => {
  const missing = MACOS_INSTRUCTIONS.flatMap(([rel, patterns]) => {
    const text = read(rel).replace(/\s+/g, " "); // a rewrapped line says the same
    return patterns.filter((pattern) => !pattern.test(text)).map((pattern) => `${rel}: ${pattern.source}`);
  });
  assert.deepEqual(missing, []);
});

test("r11: the CI runs Linux, Windows and macOS with the Node.js floor, and no other", () => {
  const ci = read(".github/workflows/ci.yml");
  assert.match(ci, /^\s+os: \[ubuntu-latest, windows-latest, macos-latest\]$/m);
  assert.match(ci, new RegExp(`^\\s+node: \\[${NODE_MIN}\\]$`, "m"));
  for (const [, version] of ci.matchAll(/node-version: (\S+)/g)) assert.ok(version === String(NODE_MIN) || version === "${{", version);
  for (const script of ["test", "run validate", "run pack-check", "run test:audits", "run lint:md"]) assert.ok(ci.includes(`npm ${script}`), script);
});

test("r11: the READMEs ask for the same Node.js and name the same systems", () => {
  for (const rel of ["README.md", "README.pt-BR.md"]) {
    const text = read(rel);
    assert.ok(text.includes(`[![Node.js >= ${NODE_MIN}](https://img.shields.io/badge/node-%3E%3D${NODE_MIN}-339933)](package.json)`), `${rel}: badge`);
    assert.ok(text.includes(`| **Node.js ≥ ${NODE_MIN}** |`), `${rel}: requirements`);
    for (const system of ["**Linux**", "**macOS**", "**Windows**"]) assert.ok(text.includes(system), `${rel}: ${system}`);
  }
});

test("r11: a command that never settles does not exit 0", () => {
  // The dynamic import of the entry point is answered by a module whose main() never resolves.
  const loader = "import{registerHooks}from'node:module';registerHooks({load(u,c,n){return u.endsWith('/src/cli.js')?{format:'module',shortCircuit:true,source:'export const main=()=>new Promise(()=>{})'}:n(u,c)}})";
  const r = spawnSync(process.execPath, [BIN, "--version"], {
    encoding: "utf8",
    env: { ...process.env, NODE_OPTIONS: `--import=data:text/javascript,${encodeURIComponent(loader)}` },
    input: "",
  });
  assert.equal(r.status, 13, r.stderr);
});
