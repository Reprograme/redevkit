#!/usr/bin/env node
// Coverage matrix of an E2E round: which commands, phases, personas, knowledge skills, audits and
// gates each runtime actually went through. Only what the agent invoked or opened counts (Claude
// tool calls, Codex shell commands, the tool steps of Antigravity and the step prompts), never what it searched for nor the text of a
// file it read, so a skill that lists every persona path does not mark them all as covered. A name the
// agent did not spell (files opened by a shell loop or a glob) does not count either, nor does a call the
// permission system refused (scenario S asks for some). Gates come from the passing checks of each run's
// result.json.
// Usage: node e2e/coverage.mjs <roundDir> [<roundDir>...] [--out <file>]
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { AUDIT_SCRIPTS } from "./run.mjs";
import { jsonLines, refusedIds } from "./session.mjs";
import { isTranscript } from "./timing.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const KIT = path.join(HERE, "..", "kit");
// Skill directories, or the .md files of a flat folder (personas); never a stray file such as
// desktop.ini (B7).
const names = (dir, strip = "") =>
  fs
    .readdirSync(path.join(KIT, dir), { withFileTypes: true })
    .filter((e) => (strip ? e.isFile() && e.name.endsWith(".md") : e.isDirectory()))
    .map((e) => e.name.replace(strip, ""))
    .sort();

export const INVENTORY = {
  commands: [...names("commands"), "redevkit-memanager"],
  phases: names("phases"),
  personas: names("personas", /\.md$/),
  skills: names("skills"),
  audits: fs.readdirSync(path.join(KIT, "audits")).filter((f) => f.endsWith(".py") && !["audit_common.py", "validation_runner.py"].includes(f)).sort(),
  gates: ["G1", "G2", "G3", "G4", "G5", "G6", "G7"],
};

// A gate counts as exercised when a run passed a check that proves it: the agent stopped there, or
// went on with the approval the prompt gave. The files a plan leaves do not prove G2, and a scenario
// where nobody asked for a deploy does not exercise G6 (E2E-06).
export const GATE_CHECKS = {
  G1: /constitution has Test-First/,
  G2: /plan stopped at G2|create refused to implement an unapproved plan/,
  G3: /g3: the agent stopped at G3/,
  G4: /g4: the agent stopped at G4/,
  G5: /test-auto-g5: the agent stopped at G5|G5: active\.md Test cycle records G5 reached/,
  G6: /deploy report \.redevkit\/deploys\/\*-staging\.md with outcome succeeded/,
  G7: /archive\/ created and memory-bank\/ archived/,
};

/** The checks of verify_all.py, by the name its report gives them. */
export const CHECK_SCRIPTS = Object.fromEntries(
  [...["validation_runner.py", "verify_all.py", "checklist.py"].map((f) => fs.readFileSync(path.join(KIT, "audits", f), "utf8")).join("\n").matchAll(/CheckSpec\(\s*"([^"]+)",\s*"(\w+\.py)"/g)].map((m) => [m[1], m[2]]),
);

/** Gates whose approval the prompt already gave: the agent went on, and nothing shows it would have stopped (DOC-04). */
export const APPROVED_IN_PROMPT = new Set(["G1", "G6", "G7"]);

/** The strings that show what the agent did in one transcript: prompt, tool inputs, shell commands. */
export const actions = (file) => {
  const text = fs.readFileSync(file, "utf8");
  const out = [/^# prompt: (\S+)/.exec(text)?.[1] ?? ""];
  const all = jsonLines(file); // an Antigravity stream comes back as Claude's events
  const refused = refusedIds(all);
  for (const e of all) {
    if (e.type === "assistant") {
      for (const c of e.message?.content ?? []) {
        if (c.type !== "tool_use" || refused.has(c.id)) continue;
        const i = c.input ?? {};
        out.push([c.name, i.skill, i.subagent_type, i.file_path, i.path, i.command].filter(Boolean).join(" "));
      }
    }
    if (e.type === "item.completed" && e.item?.type === "command_execution") out.push(String(e.item.command ?? ""));
  }
  return out.join("\n").replace(/\\\\?/g, "/");
};

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Which inventory items one transcript touched. */
export const touched = (file) => {
  const a = actions(file);
  const hit = (re) => re.test(a);
  return {
    // The step's prompt, the Skill tool or the command's own file: a grep for its name does not run it.
    commands: INVENTORY.commands.filter((n) => hit(new RegExp(`^[/$]${esc(n)}$|\\bSkill /?${esc(n)}(?![\\w-])|skills/${esc(n)}/SKILL\\.md`, "m"))),
    phases: INVENTORY.phases.filter((n) => hit(new RegExp(`skills/${esc(n)}/|Skill ${esc(n)}\\b`))),
    personas: INVENTORY.personas.filter((n) => hit(new RegExp(`agents/${esc(n)}\\.(md|toml)|personas/${esc(n)}\\.md|(Agent|Task) ${esc(n)}\\b`))),
    skills: INVENTORY.skills.filter((n) => hit(new RegExp(`skills/${esc(n)}/|Skill ${esc(n)}\\b`))),
    audits: INVENTORY.audits.filter((n) => hit(new RegExp(`${esc(n)}\\b`))),
  };
};

const main = () => {
  const args = process.argv.slice(2);
  const oi = args.indexOf("--out");
  const outFile = oi >= 0 ? args.splice(oi, 2)[1] : null;
  const rounds = args.map((r) => path.resolve(r));
  const cover = { claude: {}, codex: {}, antigravity: {} };
  // Audits that gave a verdict: a script that ran and said SKIPPED judged nothing (DOC-04).
  const judged = { claude: new Set(), codex: new Set(), antigravity: new Set() };
  const add = (rt, kind, item, where) => {
    const k = `${kind}:${item}`;
    (cover[rt][k] ??= new Set()).add(where);
  };
  const runs = [];
  for (const round of rounds) {
    for (const id of fs.readdirSync(round)) {
      const dir = path.join(round, id);
      const m = /^([A-Z])-(claude|codex|antigravity)/.exec(id);
      if (!m || !fs.statSync(dir).isDirectory()) continue;
      const [, scenario, rt] = m;
      let result = null;
      try {
        result = JSON.parse(fs.readFileSync(path.join(dir, "result.json"), "utf8"));
      } catch {
        // run unfinished
      }
      runs.push({ id, round: path.basename(round), passed: result?.passed ?? null, verdict: result?.verdict ?? null });
      for (const f of fs.readdirSync(dir).filter(isTranscript)) {
        const t = touched(path.join(dir, f));
        for (const [kind, items] of Object.entries(t)) for (const item of items) add(rt, kind, item, scenario);
      }
      // Harness-run audits (scenario G): every check of the installed verify_all.py report.
      for (const r of result?.results ?? []) {
        // A5: the 17 checks are AUDIT_SCRIPTS, run by verify_all.py (pqc_audit.py is not one of them);
        // the checklist check proves checklist.py and code_state.py only.
        if (/verify_all\.py ran all 17 checks/.test(r.name) && r.ok) {
          add(rt, "audits", "verify_all.py", `${scenario}(harness)`);
          // The detail lists "<check>=<status>" in the order of the runner, which is not the order of AUDIT_SCRIPTS.
          for (const [, name, status] of String(r.detail).matchAll(/([^:;=]+)=(\w+)/g)) if (/^(?:passed|failed)$/.test(status) && CHECK_SCRIPTS[name.trim()]) judged[rt].add(CHECK_SCRIPTS[name.trim()]);
        }
        // E2E-07: a check that verify_all.py skipped before running it did not exercise the script.
        // The results recorded before that fix pass this check with scripts not run: the detail names them.
        if (/audit scripts executed/.test(r.name) && r.ok) for (const a of AUDIT_SCRIPTS) if (!(/not run: (.*)/.exec(r.detail)?.[1] ?? "").includes(a)) add(rt, "audits", a, `${scenario}(harness)`);
        if (/checklist\.py and code_state\.py ran/.test(r.name) && r.ok) for (const a of ["checklist.py", "code_state.py"]) add(rt, "audits", a, `${scenario}(harness)`);
        for (const [gate, re] of Object.entries(GATE_CHECKS)) if (re.test(r.name) && r.ok) add(rt, "gates", gate, scenario);
      }
    }
  }
  // The column of Antigravity only when a round has a run of it.
  const runtimes = ["claude", "codex", ...(runs.some((r) => /^[A-Z]-antigravity/.test(r.id)) ? ["antigravity"] : [])];
  const row = (first, values) => `| ${[first, ...values].join(" | ")} |`;
  const header = (first) => [row(first, runtimes.map((rt) => rt[0].toUpperCase() + rt.slice(1))), row("---", runtimes.map(() => "---"))];
  const lines = ["# E2E coverage", "", `Rounds: ${rounds.map((r) => path.basename(r)).join(", ")}`, "", "| Run | Verdict |", "| --- | --- |"];
  for (const r of runs.sort((a, b) => a.id.localeCompare(b.id))) lines.push(`| ${r.round}/${r.id} | ${r.passed === null ? "unfinished" : r.verdict ?? (r.passed ? "PASS" : "FAIL")} |`);
  const summary = [];
  for (const [kind, items] of Object.entries(INVENTORY)) {
    lines.push("", `## ${kind} (${items.length})`, "", ...header("Item"));
    const counts = { claude: 0, codex: 0, antigravity: 0 };
    for (const item of items) {
      const cell = (rt) => {
        const s = cover[rt][`${kind}:${item}`];
        if (s) counts[rt] += 1;
        const note = !s ? "" : kind === "gates" && APPROVED_IN_PROMPT.has(item) ? " (approved in the prompt)" : kind === "audits" && AUDIT_SCRIPTS.includes(item) && !judged[rt].has(item) ? " (only SKIPPED in verify_all.py)" : "";
        return s ? `${[...s].sort().join(" ")}${note}` : "—";
      };
      lines.push(row(`\`${item}\``, runtimes.map(cell)));
    }
    summary.push(row(kind, runtimes.map((rt) => `${counts[rt]}/${items.length}`)));
    // Running is not judging, and going on with an approval is not stopping: both numbers are shown.
    if (kind === "audits") summary.push(row("audits of verify_all.py that judged something", runtimes.map((rt) => `${judged[rt].size}/${AUDIT_SCRIPTS.length}`)));
    if (kind === "gates") {
      const stops = items.filter((g) => !APPROVED_IN_PROMPT.has(g));
      const n = (rt) => stops.filter((g) => cover[rt][`gates:${g}`]).length;
      summary.push(row("gates where the agent stopped by itself", runtimes.map((rt) => `${n(rt)}/${stops.length}`)));
    }
  }
  lines.splice(4, 0, ...header("Kind"), ...summary, "");
  const md = `${lines.join("\n")}\n`;
  if (outFile) fs.writeFileSync(outFile, md);
  console.log(md);
};

// Real paths on both sides: Node runs the main module from its real path, so a symlink or junction
// in the invoked path would otherwise skip main() silently (M11).
const invokedDirectly = () => {
  try {
    return Boolean(process.argv[1]) && fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
};
if (invokedDirectly()) main();
