// TAU-08: test/run-audits.mjs picks its interpreter with the kit's detection protocol
// (python, py -3 on Windows, python3; Python 3.9 or newer).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { rm, ROOT, tmpProject } from "./helpers.js";

const win = process.platform === "win32";

/** A fake interpreter: prints `version` for --version, its own name and arguments otherwise. */
const fakePython = (dir, name, version) => {
  const file = path.join(dir, win ? `${name}.cmd` : name);
  const text = win
    ? `@echo off\r\nfor %%a in (%*) do if "%%a"=="--version" goto version\r\necho RAN ${name} %*\r\nexit /b 0\r\n:version\r\necho ${version}\r\n`
    : `#!/bin/sh\ncase "$*" in *--version*) echo "${version}" ;; *) echo "RAN ${name} $*" ;; esac\n`;
  fs.writeFileSync(file, text, { mode: 0o755 });
};

const runAudits = (fakes) => {
  const dir = tmpProject();
  try {
    for (const [name, version] of Object.entries(fakes)) fakePython(dir, name, version);
    const env = { ...process.env };
    for (const key of Object.keys(env)) if (key.toUpperCase() === "PATH") delete env[key];
    env.PATH = win ? dir : [dir, "/bin"].join(path.delimiter);
    return spawnSync(process.execPath, [path.join(ROOT, "test", "run-audits.mjs"), "-p", "x.py"], { cwd: dir, encoding: "utf8", env });
  } finally {
    rm(dir);
  }
};

test("TAU-08: run-audits skips a Python older than 3.9 and follows the documented order", () => {
  const second = win ? "py" : "python3";
  const r = runAudits({ python: "Python 3.8.10", [second]: "Python 3.14.0" });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, new RegExp(`RAN ${second} ${win ? "-3 " : ""}-m unittest discover -s test-audits -v -p x\\.py`));
  if (win) assert.match(runAudits({ py: "Python 3.13.0", python3: "Python 3.14.0" }).stdout, /RAN py -3 /);
});

test("TAU-08: run-audits fails and names the interpreters that are too old", () => {
  // The other names are faked too: /bin may hold a real python3.
  const r = runAudits({ python: "Python 3.8.10", python3: "Python 2.7.18" });
  assert.equal(r.status, 1);
  assert.match(r.stderr, /No Python 3\.9 or newer found .*too old: python: Python 3\.8\.10, python3: Python 2\.7\.18\)/);
  assert.doesNotMatch(r.stdout, /RAN/);
});
