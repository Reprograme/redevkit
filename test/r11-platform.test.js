// Release 2.0.0: Linux and Windows only, Node.js 26 or later. The package says it, the CLI stops
// anywhere else, and no document or kit text claims macOS support.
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

test("r11: Linux and Windows with Node.js 26 or later run the CLI", () => {
  for (const platform of ["linux", "win32"]) {
    for (const version of ["26.0.0", "26.15.1", "27.0.0", "100.0.0"]) assert.equal(unsupportedReason(platform, version), null, `${platform} ${version}`);
  }
});

test("r11: an older Node.js is refused, by number and not by text", () => {
  // "9" sorts after "26" as text.
  for (const version of ["25.9.0", "24.1.0", "22.0.0", "20.19.5", "9.11.2"]) {
    const reason = unsupportedReason("linux", version);
    assert.match(reason, new RegExp(`Node\\.js 26 or later is required, this is Node\\.js ${version.replaceAll(".", "\\.")}\\.`), version);
    assert.match(reason, /é preciso o Node\.js 26 ou mais novo/, version);
    assert.doesNotMatch(reason, /macOS/, version);
  }
});

test("r11: macOS is refused, and both reasons are given when both apply", () => {
  const mac = unsupportedReason("darwin", "26.15.1");
  assert.match(mac, /macOS is not supported, only Linux and Windows/);
  assert.match(mac, /o macOS não é suportado, só Linux e Windows/);
  assert.doesNotMatch(mac, /Node\.js/);
  const both = unsupportedReason("darwin", "24.1.0");
  assert.match(both, /macOS is not supported/);
  assert.match(both, /Node\.js 26 or later is required/);
  // Whatever package.json "os" leaves out is refused too, under its own name.
  for (const platform of ["freebsd", "android", "sunos"]) {
    assert.match(unsupportedReason(platform, "26.0.0"), new RegExp(`${platform} is not supported, only Linux and Windows`), platform);
  }
});

test("r11: package.json, the lock file and the check agree", () => {
  const pkg = json("package.json");
  assert.equal(pkg.engines.node, `>=${NODE_MIN}`);
  assert.equal(NODE_MIN, 26);
  assert.deepEqual(pkg.os, ["linux", "win32"]);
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
      [{ platform: "darwin" }, /macOS is not supported/],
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
  const r = as(["--version"], ROOT, { platform: "linux", node: "26.0.0" });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), json("package.json").version);
});

test("r11: nothing loads before the check that an old Node.js could not load", () => {
  const code = (rel) => read(rel).replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "");
  const imports = (rel) => [...code(rel).matchAll(/^import\s[^;]*?from\s+"([^"]+)";/gm)].map((m) => m[1]);
  assert.deepEqual(imports("bin/redevkit.js").filter((s) => !s.startsWith("node:")), ["../src/platform.js"]);
  assert.deepEqual(imports("src/platform.js"), []);
  // Top-level await, `?.` and `??` are syntax errors in an old Node.js, before the message.
  for (const rel of ["bin/redevkit.js", "src/platform.js"]) assert.doesNotMatch(code(rel), /\bawait\b|\?\.|\?\?/, rel);
});

// ---------------------------------------------------------------- no macOS support claim

const textFiles = (rel) => {
  const abs = path.join(ROOT, ...rel.split("/"));
  if (!fs.statSync(abs).isDirectory()) return [rel];
  return fs.readdirSync(abs).filter((name) => name !== "__pycache__").flatMap((name) => textFiles(`${rel}/${name}`));
};

/** macOS, its BSD tools and its own paths. "MAC" in capitals is the cryptographic one. */
const MACOS = /mac ?os|\bos ?x\b|darwin|\bBSD\b|\.dmg\b|\bDMG\b|stat -f\b|sed -i ''|~\/Library\b|\/Applications\/|\bHomebrew\b|\bbrew install\b/i;
const MAC = /\bMacs?\b/;

/** Facts about a target platform or a domain, not about the machine the kit runs on: [file, text]. */
const FACTS = [
  ["README.md", "macOS is not supported: the CLI stops there."],
  ["README.pt-BR.md", "O macOS não é suportado: a CLI para nele."],
  ["kit/skills/app-builder/references/template-electron-desktop.md", "| macOS | DMG, ZIP |"],
  ["kit/personas/mobile-developer.md", "iOS (needs macOS)"],
  ["kit/personas/mobile-developer.md", "`SKIPPED (requires macOS)`"],
  ["kit/skills/frontend-architecture/references/native-overlays.md", "// macOS, Linux and touch fire contextmenu before the release"],
  ["kit/skills/frontend-design/references/style-minimalist.md", "replicating macOS window controls"],
  ["kit/skills/frontend-design/references/vocabulary-blocks.md", "**Mac OS Dock Magnification**"],
];

test("r11: no macOS support claim is left in the READMEs, the CI and the kit", () => {
  const files = ["README.md", "README.pt-BR.md", ".github", "kit"].flatMap(textFiles);
  assert.ok(files.includes(".github/workflows/ci.yml"));
  const found = [];
  const used = new Set();
  for (const rel of files) {
    read(rel).split("\n").forEach((line, i) => {
      let rest = line;
      FACTS.forEach(([file, text], fact) => {
        if (file !== rel || !rest.includes(text)) return;
        used.add(fact);
        rest = rest.replace(text, "");
      });
      if (MACOS.test(rest) || MAC.test(rest)) found.push(`${rel}:${i + 1}: ${line.trim()}`);
    });
  }
  assert.deepEqual(found, []);
  // A fact that is gone leaves the list with it, so that the list cannot excuse a new claim.
  assert.deepEqual(FACTS.filter((_, i) => !used.has(i)), []);
});

test("r11: the CI runs Linux and Windows with the Node.js floor, and no other", () => {
  const ci = read(".github/workflows/ci.yml");
  assert.match(ci, /^\s+os: \[ubuntu-latest, windows-latest\]$/m);
  assert.match(ci, new RegExp(`^\\s+node: \\[${NODE_MIN}\\]$`, "m"));
  for (const [, version] of ci.matchAll(/node-version: (\S+)/g)) assert.ok(version === String(NODE_MIN) || version === "${{", version);
  for (const script of ["test", "run validate", "run pack-check", "run test:audits", "run lint:md"]) assert.ok(ci.includes(`npm ${script}`), script);
});

test("r11: the READMEs ask for the same Node.js and name the same systems", () => {
  for (const [rel, systems] of [["README.md", /\*\*Linux\*\* or \*\*Windows\*\*/], ["README.pt-BR.md", /\*\*Linux\*\* ou \*\*Windows\*\*/]]) {
    const text = read(rel);
    assert.ok(text.includes(`[![Node.js >= ${NODE_MIN}](https://img.shields.io/badge/node-%3E%3D${NODE_MIN}-339933)](package.json)`), `${rel}: badge`);
    assert.ok(text.includes(`| **Node.js ≥ ${NODE_MIN}** |`), `${rel}: requirements`);
    assert.match(text, systems, rel);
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
