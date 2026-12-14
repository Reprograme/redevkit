// Runs the Python audit tests (test-audits/) with the first Python 3 found: python, python3, then
// py -3 on Windows. `python` alone is missing on many Linux and macOS systems (B8).
import { spawnSync } from "node:child_process";

const candidates = [["python", []], ["python3", []], ...(process.platform === "win32" ? [["py", ["-3"]]] : [])];
const found = candidates.find(([cmd, pre]) => /^Python 3/.test(spawnSync(cmd, [...pre, "--version"], { encoding: "utf8" }).stdout ?? ""));
if (!found) {
  console.error("No Python 3 interpreter found (tried python, python3, py -3).");
  process.exit(1);
}
const [cmd, pre] = found;
const r = spawnSync(cmd, [...pre, "-m", "unittest", "discover", "-s", "test-audits", "-v", ...process.argv.slice(2)], { stdio: "inherit" });
process.exitCode = r.status ?? 1;
