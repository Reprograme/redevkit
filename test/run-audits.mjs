// Runs the Python audit tests (test-audits/) with the interpreter the kit's own detection finds
// (kit/audits/README.md, "Interpreter detection protocol"): python, py -3 on Windows, then python3,
// the first one that runs and is new enough. `python` alone is missing on many systems (B8).
// One unittest process per test module, several at a time: each module's output is printed whole, in
// the order of the module names, then one total. With arguments (-k, -p, -f…) it is one unittest
// process over everything, which takes them.
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { detectPython, PYTHON_MIN, spawnArgs, which } from "../src/commands/doctor.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
/** Modules that run alone, after all the others. */
const LAST = new Set([
  // Its test_no_bytecode_left_in_kit looks at what the tests left in kit/audits: it must see what the
  // other modules did, as in one process, where it is the last module by name.
  "test_skipped_contract.py",
]);
// The tests start processes of their own and some have time limits: one CPU stays free, and no more
// than 8 at once, however many there are.
const AT_ONCE = Math.max(1, Math.min(8, os.availableParallelism() - 1));
/** How long the output of a module that exited is still read: a process it left behind may hold it. */
const DRAIN_MS = 5000;

const { python, incompatible } = detectPython();
if (!python) {
  const old = incompatible.map((p) => `${p.command}: ${p.version}`).join(", ");
  console.error(`No Python ${PYTHON_MIN.join(".")} or newer found (tried python, py -3, python3${old ? `; too old: ${old}` : ""}).`);
  process.exit(1);
}
const [name, ...pre] = python.command.split(" ");
const exe = which(name);
const unittest = (...extra) => spawnArgs(exe, [...pre, "-m", "unittest", "discover", "-s", "test-audits", "-v", ...extra]);

/** The output of a module as text: UTF-8, or else the ANSI code page Python writes to a pipe on Windows. */
const decode = (bytes) => {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("windows-1252").decode(bytes);
  }
};

/** The counts of the summary unittest writes last to stderr, or null when it never got there. */
const summaryOf = (text) => {
  const last = [...text.matchAll(/^Ran (\d+) tests? in [\d.]+s\r?\n\r?\n(OK|FAILED|NO TESTS RAN)(?: \(([^)\r\n]*)\))?/gm)].at(-1);
  if (!last) return null;
  const count = (key) => Number(new RegExp(`(?:^|, )${key}=(\\d+)`).exec(last[3] ?? "")?.[1] ?? 0);
  return { ran: Number(last[1]), failures: count("failures"), errors: count("errors"), skipped: count("skipped") };
};

const runModule = (file) =>
  new Promise((resolve) => {
    const [command, args, options] = unittest("-p", file);
    const child = spawn(command, args, { ...options, cwd: ROOT, stdio: ["ignore", "pipe", "pipe"] });
    const output = [];
    const errors = [];
    let drain = null;
    const done = (code, why) => {
      clearTimeout(drain);
      child.stdout.destroy();
      child.stderr.destroy();
      const summary = summaryOf(Buffer.concat(errors).toString("latin1"));
      let problem = why ?? (code !== 0 ? `exit ${code}` : "");
      if (!summary) problem ||= "no unittest summary";
      // A module may skip everything here; one that ran and skipped nothing lost its tests.
      else if (summary.ran === 0 && summary.skipped === 0) problem ||= "ran no test";
      resolve({ file, problem, summary, output: decode(Buffer.concat(output)) });
    };
    child.stdout.on("data", (chunk) => output.push(chunk));
    child.stderr.on("data", (chunk) => {
      output.push(chunk);
      errors.push(chunk);
    });
    child.on("error", (err) => done(null, err.message));
    child.on("exit", (code, signal) => {
      drain = setTimeout(() => done(code, signal ? `killed by ${signal}` : undefined), DRAIN_MS);
    });
    child.on("close", (code, signal) => done(code, signal ? `killed by ${signal}` : undefined));
  });

const runAll = async () => {
  const started = Date.now();
  const files = fs.readdirSync(path.join(ROOT, "test-audits")).filter((f) => /^test.*\.py$/.test(f)).sort();
  const results = new Array(files.length);
  let printed = 0;
  const runSome = async (indexes, atOnce) => {
    const queue = [...indexes];
    const worker = async () => {
      for (let i = queue.shift(); i !== undefined; i = queue.shift()) {
        results[i] = await runModule(files[i]);
        // In the order of the names: a module waits for the ones before it.
        for (; results[printed]; printed += 1) process.stderr.write(`\n===== ${files[printed]} =====\n${results[printed].output}`);
      }
    };
    await Promise.all(Array.from({ length: atOnce }, worker));
  };
  // The largest files start first: a long module started last would be waited for alone.
  const size = (i) => fs.statSync(path.join(ROOT, "test-audits", files[i])).size;
  await runSome([...files.keys()].filter((i) => !LAST.has(files[i])).sort((a, b) => size(b) - size(a)), AT_ONCE);
  await runSome([...files.keys()].filter((i) => LAST.has(files[i])), 1);

  const total = (key) => results.reduce((sum, r) => sum + (r.summary?.[key] ?? 0), 0);
  const failed = results.filter((r) => r.problem);
  console.error(
    [
      "",
      "=".repeat(70),
      `Ran ${total("ran")} tests in ${((Date.now() - started) / 1000).toFixed(1)}s (${files.length} modules, up to ${AT_ONCE} at a time)`,
      `failures=${total("failures")} errors=${total("errors")} skipped=${total("skipped")}`,
      "",
      failed.length || !files.length ? `FAILED: ${failed.map((r) => `${r.file} (${r.problem})`).join(", ") || "no test module found"}` : "OK",
    ].join("\n"),
  );
  return failed.length || !files.length ? 1 : 0;
};

if (process.argv.length > 2) {
  const [command, args, options] = unittest(...process.argv.slice(2));
  const r = spawnSync(command, args, { ...options, stdio: "inherit" });
  process.exitCode = r.status ?? 1;
} else {
  process.exitCode = await runAll();
}
