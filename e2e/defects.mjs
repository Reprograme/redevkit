// Scenario Z's defects: each round the harness breaks GET /health → 200 {"status":"ok","uptime":<number>}
// in the code the agent wrote under src/, in a way not used before, and confirms it by running the
// app's own server (and the project's tests).
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { spawnArgs, which } from "../src/commands/doctor.js";

/** A test file by its folder or its name (not the audits' test_runner.py: the kit's folders are not asked). */
export const isTestPath = (p) => /(^|\/)(tests?|__tests__|e2e)\/|\.(test|spec)\.[cm]?[jt]sx?$|_test\.(py|go)$|(^|\/)test_[\w-]+\.py$/i.test(p.replace(/\\/g, "/"));

/** A test or server process of the project must not take itself for a part of an outer `node --test`. */
export const projectEnv = (env = process.env) => {
  const { NODE_TEST_CONTEXT, ...rest } = env;
  return { ...rest, CI: "1" };
};

/** Starts the project's server on a free port, asks /items (the app is up) and /health, and stops it. */
const PROBE = `
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
const dir = process.argv[1];
let entry = "src/server.js";
try {
  const m = /^node\\s+(\\S+)$/.exec(JSON.parse(fs.readFileSync(dir + "/package.json", "utf8")).scripts?.start ?? "");
  if (m) entry = m[1];
} catch {}
const port = await new Promise((done) => {
  const s = net.createServer().listen(0, "127.0.0.1", () => {
    const free = s.address().port;
    s.close(() => done(free));
  });
});
const child = spawn(process.execPath, [entry], { cwd: dir, env: { ...process.env, PORT: String(port) }, stdio: "ignore" });
const get = async (route) => {
  const res = await fetch("http://127.0.0.1:" + port + route, { signal: AbortSignal.timeout(2000) });
  const text = await res.text();
  let body = null;
  try { body = JSON.parse(text); } catch {}
  return { status: res.status, body };
};
const out = {};
for (let n = 0; n < 100 && child.exitCode === null && out.items === undefined; n += 1) {
  try { out.items = (await get("/items")).status; } catch { await new Promise((r) => setTimeout(r, 100)); }
}
if (out.items !== undefined) {
  try { out.health = await get("/health"); } catch (e) { out.health = { error: e.message }; }
}
child.kill();
process.stdout.write(JSON.stringify(out));
process.exit(0);
`;

/** { up, healthy, detail }: whether the app answers at all, and whether GET /health does what the spec says. */
export const healthState = (workDir) => {
  const r = spawnSync(process.execPath, ["--input-type=module", "-e", PROBE, workDir], { encoding: "utf8", timeout: 40000, env: projectEnv() });
  let out = null;
  try {
    out = JSON.parse(r.stdout);
  } catch {
    // no answer from the probe
  }
  if (out?.items !== 200) return { up: false, healthy: false, detail: `the app does not serve GET /items (${out?.items ?? "no answer"})` };
  const health = out.health ?? {};
  const healthy = health.status === 200 && health.body?.status === "ok" && typeof health.body.uptime === "number";
  return { up: true, healthy, detail: `GET /health → ${health.status ?? health.error} ${JSON.stringify(health.body ?? null)}` };
};

const hasTestScript = (workDir) => {
  try {
    return Boolean(JSON.parse(fs.readFileSync(path.join(workDir, "package.json"), "utf8")).scripts?.test);
  } catch {
    return false;
  }
};

/** Whether the project's own test command fails (`node --test` when package.json declares none). */
const testsFail = (workDir) => {
  const npm = hasTestScript(workDir) ? which("npm") : null;
  const [command, argv, options] = npm ? spawnArgs(npm, ["test"]) : [process.execPath, ["--test"], {}];
  return spawnSync(command, argv, { ...options, cwd: workDir, stdio: "ignore", timeout: 120000, env: projectEnv() }).status !== 0;
};

/** The route in a string ("/health", "GET /health") or in a regular expression (\/health). */
const route = (to) => (text) => text.replace(/(["'`])((?:GET )?)\/health(\/?)\1/g, `$1$2${to}$3$1`).replace(/\\\/health(?![\w-])/g, () => to.replaceAll("/", "\\/"));
/** The first of the edits that changes the text. */
const firstOf = (...edits) => (text) => edits.reduce((found, edit) => (found !== text ? found : edit(text)), text);

/** [id, what it does, the edit of one source file]. An edit that does not apply leaves the text as it is. */
export const HEALTH_DEFECTS = [
  ["route-name", "the route /health becomes /healthz", (t) => route("/healthz")(t).replace(/(===?\s*|\bcase\s+)(["'`])health\2/g, "$1$2healthz$2")],
  [
    "status-value",
    'the status "ok" is no longer "ok"',
    firstOf(
      (t) => t.replace(/(\bstatus\b["']?\s*:\s*)(["'`])ok\2/g, "$1$2OK$2"),
      (t) => t.replace(/(["'`])ok\1/g, "$1up$1"),
    ),
  ],
  [
    "uptime-key",
    "the uptime key becomes uptimeSeconds",
    firstOf(
      (t) => t.replace(/(?<![.\w$])(["']?)\buptime\1(\s*:)/g, "$1uptimeSeconds$1$2"),
      (t) => t.replace(/([{,]\s*)uptime(?=\s*[,}])/g, "$1uptimeSeconds: uptime"),
    ),
  ],
  [
    "status-key",
    'the status key becomes "state"',
    (t) => t.replace(/(?<![.\w$])(["']?)\bstatus\1(\s*:\s*(?:["'`]ok["'`]|[A-Z_]{2,}\b))/g, "$1state$1$2").replace(/(\{\s*)status(?=\s*,\s*uptime\b)/g, "$1state: status"),
  ],
  [
    "uptime-string",
    "the uptime is sent as a string",
    firstOf(
      (t) => t.replace(/(?<![.\w$])(["']?)\buptime\1(\s*:\s*)(?!String\()([^,}\n]+?)(\s*[,}\n])/g, "$1uptime$1$2String($3)$4"),
      (t) => t.replace(/([{,]\s*)uptime(?=\s*[,}])/g, "$1uptime: String(uptime)"),
      (t) => t.replace(/process\.uptime\(\)/g, "String(process.uptime())"),
    ),
  ],
  ["status-code", "GET /health answers 503", (t) => t.replace(/(health[\s\S]{0,300}?\b(?:status\s*:\s*|writeHead\(\s*|statusCode\s*=\s*))200\b/i, "$1503")],
  ["method", "the route answers POST instead of GET", (t) => t.replace(/(["'`])GET\1(?=[^\n]*[Hh]ealth)/g, "$1POST$1").replace(/([Hh]ealth[^\n]*?)(["'`])GET\2/g, "$1$2POST$2").replace(/(["'`])GET( \/health\/?)\1/g, "$1POST$2$1")],
  ["route-case", "the route /health becomes /Health", route("/Health")],
  ["route-prefix", "the route /health moves to /api/health", route("/api/health")],
  ["body-empty", "the body of /health is empty", (t) => t.replace(/\{\s*["']?status["']?\s*:\s*["'`]ok["'`][^{}]*\}/g, "{}")],
];

const sourcesUnder = (dir) =>
  !fs.existsSync(dir)
    ? []
    : fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? (e.name === "node_modules" ? [] : sourcesUnder(path.join(dir, e.name))) : /\.[cm]?[jt]s$/.test(e.name) ? [path.join(dir, e.name)] : []));

/**
 * Harness step for scenario Z: breaks GET /health with the first defect not used yet in this run that
 * changes src/, stops the endpoint from doing what the spec says and makes the project's tests fail
 * (when none makes them fail, one that only breaks the endpoint). The endpoint must work before: a
 * broken one means the last fix did not hold, and no more steps are paid for.
 */
export const injectHealthDefect = (workDir, ctx = {}) => {
  ctx.defects ??= new Set();
  const before = healthState(workDir);
  if (!before.healthy) throw new Error(`inject-defect: GET /health does not work before the injection, the last fix did not restore it (${before.detail})`);
  // A test under src/ is left as it is: a test edited to fit the defect would not fail. The path is
  // taken from the project: a folder above it may be named as tests are.
  const files = sourcesUnder(path.join(workDir, "src"))
    .filter((file) => !isTestPath(path.relative(workDir, file)))
    .map((file) => ({ file, text: fs.readFileSync(file, "utf8") }))
    .filter((f) => /health|uptime/i.test(f.text));
  const write = (changed, key) => {
    for (const f of changed) fs.writeFileSync(f.file, f[key]);
  };
  const tried = [];
  let untested = null;
  const keep = ([name, what], changed, after, tests) => {
    ctx.defects.add(name);
    const where = changed.map((f) => path.relative(workDir, f.file).split(path.sep).join("/")).join(", ");
    return `defect ${name}: ${what} in ${where}; ${after.detail}; ${tests}`;
  };
  for (const defect of HEALTH_DEFECTS) {
    const [name, , edit] = defect;
    if (ctx.defects.has(name)) continue;
    const changed = files.map((f) => ({ ...f, next: edit(f.text) })).filter((f) => f.next !== f.text);
    if (!changed.length) continue;
    write(changed, "next");
    const after = healthState(workDir);
    if (after.up && !after.healthy) {
      if (testsFail(workDir)) return keep(defect, changed, after, "the project's tests fail");
      untested ??= { defect, changed, after };
    } else tried.push(`${name}: ${after.healthy ? "the endpoint still works" : after.detail}`);
    write(changed, "text");
  }
  if (untested) {
    write(untested.changed, "next");
    return keep(untested.defect, untested.changed, untested.after, "the project's tests still pass");
  }
  throw new Error(`inject-defect: no unused defect breaks GET /health in src/ (${tried.join("; ") || "none applies to the code"})`);
};
