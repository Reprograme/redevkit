// Runs the Python audit tests (test-audits/) with the interpreter the kit's own detection finds
// (kit/audits/README.md, "Interpreter detection protocol"): python, py -3 on Windows, then python3,
// the first one that runs and is new enough. `python` alone is missing on many systems (B8).
import { spawnSync } from "node:child_process";
import { detectPython, PYTHON_MIN, spawnArgs, which } from "../src/commands/doctor.js";

const { python, incompatible } = detectPython();
if (!python) {
  const old = incompatible.map((p) => `${p.command}: ${p.version}`).join(", ");
  console.error(`No Python ${PYTHON_MIN.join(".")} or newer found (tried python, py -3, python3${old ? `; too old: ${old}` : ""}).`);
  process.exit(1);
}
const [name, ...pre] = python.command.split(" ");
const [cmd, args, options] = spawnArgs(which(name), [...pre, "-m", "unittest", "discover", "-s", "test-audits", "-v", ...process.argv.slice(2)]);
const r = spawnSync(cmd, args, { ...options, stdio: "inherit" });
process.exitCode = r.status ?? 1;
