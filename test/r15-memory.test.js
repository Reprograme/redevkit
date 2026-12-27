// Guards for the slim memory protocol: agents opened the whole memory manual in every session and
// read memory files nobody listed. The daily part stays short and self-sufficient, the rare
// operations live in references, and no rule was lost on the way.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT, renderAgentsBlock } from "../src/core/render.js";

const DIR = "memory/redevkit-memanager";
const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\r\n/g, "\n");
const read = (rel) => raw(rel).replace(/\s+/g, " ");
const CORE = read(`${DIR}/SKILL.md`);
const ref = (name) => read(`${DIR}/references/${name}.md`);
const has = (text, ...needles) => {
  for (const needle of needles) assert.ok(text.includes(needle), needle);
};

test("the core stays within 8,000 characters and links every reference", () => {
  const size = raw(`${DIR}/SKILL.md`).length;
  assert.ok(size <= 8000, `SKILL.md has ${size} characters (max 8000)`);
  const files = fs.readdirSync(path.join(KIT_ROOT, DIR, "references"));
  for (const f of ["bootstrap.md", "maintenance.md", "structure.md"]) assert.ok(files.includes(f), f);
  for (const f of files) has(CORE, `](references/${f})`);
  assert.equal(CORE.match(/\{\{ARGS\}\}/g).length, 1);
});

test("a normal recall and save need no reference: the names a save writes are in the core", () => {
  has(CORE, "**Active feature** (`specs/NNN-name`, phase)", "Where we are", "Recent events", "What works", "What's left", "Next steps", "Known issues", "Last results", "Workflow preferences");
  has(CORE, "`Test` with Run by", "`Verify`", "`Debug`", "`Failing scope`", "`Test cycle`", "`Correction cycle`", "`Unverified`", "`Verify pending`");
  for (const file of ["MEMORY.md", "constitution.md", "project.md", "system.md", "tech.md", "active.md", "changelog.md", "user.md"]) has(CORE, `\`${file}\``);
  has(CORE, "`- [type] summary → file.md`", "`user`, `feedback`, `project`, `reference`", "at most 150 characters", "Core line per core file", "set `updated` (`YYYY-MM-DD`)");
  has(CORE, "📖 Memory loaded. Last entry: YYYY-MM-DD.", "💾 Memory updated (files).");
  has(CORE, "never regenerate a file or rename or delete a template section");
  has(CORE, "## Never write", "Secrets and credentials", "## Handoff", "**Anti-recursion:**");
  has(CORE, "**The repository wins**", "Never silently rewrite a contradicted invariant or constitution principle");
});

test("what needs confirmation is in the core, and --auto turns it into proposals", () => {
  has(CORE, "constitution creation or amendment (G1)", "adding or changing an **invariant**", "**any deletion** (G4)", "G7 always stops the chain");
  has(CORE, "In `--auto` or non-interactive runs, record those as proposals in `active.md` › Next steps");
});

test("recall reads only what the command lists, once, and the save reuses it", () => {
  has(CORE, "Read only the memory files the calling command lists, each once and whole, all in one message", "with one Read call per file: a shell loop or a `cat` of several files is often refused, and the edit at the save then needs a new Read");
  // Reading only one section of a file was never followed (r30, and 0 of 12 steps in r34).
  assert.doesNotMatch(CORE, /read only its Invariants section/);
  has(CORE, "Without a command or list, read `MEMORY.md`, `constitution.md` and `active.md`.");
  has(CORE, "Never read the whole folder, nor `changelog.md`, to recall: the save opens the part it edits.", "Open a file outside the list only when an index entry is relevant to the task");
  has(CORE, "Steps, phases and saves that need more still read it.");
  has(CORE, "reopen a file you read only when an edit is refused, after a compaction, or when another agent changed it");
  has(CORE, "opening only that part", "read its first 5 lines before changing it", "read it all only if an edit is refused");
  // The old step 2 read active.md and the invariants even when the command listed neither.
  assert.doesNotMatch(CORE, /`active\.md` and the Invariants section of `system\.md`/);
  assert.match(read("commands/redevkit-preview/SKILL.md"), /Recall per `\{\{SKILL:redevkit-memanager\}\}`: `MEMORY\.md` and `tech\.md`/);
});

test("status opens the report it recalls with, and new opens bootstrap and sync", () => {
  assert.match(read("commands/redevkit-status/SKILL.md"), /`\{\{SKILLDIR:redevkit-memanager\}\}\/references\/maintenance\.md`/);
  const n = read("commands/redevkit-new/SKILL.md");
  has(n, "`{{SKILLDIR:redevkit-memanager}}/references/bootstrap.md`", "`{{SKILLDIR:redevkit-memanager}}/references/maintenance.md`");
});

test("a save edits little: one edit per block, one place per fact, one line per event", () => {
  has(CORE, "One edit per block of neighbouring lines (Last results at once)", "send a save's independent edits in one message");
  has(CORE, "A fact lives in one place; others point to it.");
  has(CORE, "An event is one line, at most about 200 characters: `- YYYY-MM-DD — what — why`, plus the report path if any.");
  has(CORE, "Next steps and Known issues hold the current state only.", "A resolved item leaves only if an event or `changelog.md` still records it; else it is a deletion (G4).");
});

test("active.md rotates with hysteresis, never on each save", () => {
  has(CORE, "`active.md` over 15 events, or over 8,000 characters with more than 12, rotate events (only then, not on each save); over 8,000 with fewer, tighten its state sections");
  const m = ref("maintenance");
  has(m, "`active.md` over 15 events, or over 8,000 characters with more than 12 events", "rotate none, tighten its state sections", "Only at the limits of the table; never on each save");
  has(m, "Keep the 8 newest events in Recent events; summarize the older ones by theme, with their dates, into `changelog.md` › Consolidated history.");
  has(m, "If the file is still over 8,000 characters, tighten its state sections under the same rules", "If nothing more can move, stop and say so; the doctor keeps warning.");
});

test("a command with a G3 gate lists the constitution, since the session start no longer reads it for every command", () => {
  for (const c of fs.readdirSync(path.join(KIT_ROOT, "commands"))) {
    const text = read(`commands/${c}/SKILL.md`);
    if (!/\| G3 \|/.test(text)) continue;
    const phase1 = text.split("## Memory phase 1")[1]?.split(" ## ")[0] ?? "";
    assert.match(phase1, /constitution\.md/, c);
  }
  assert.match(read("commands/redevkit-test/SKILL.md"), /\| G3 \|/);
});

test("rules that only a reference held stay in the core: git, private data, outside targets, workflow preferences", () => {
  has(CORE, "Memory is versioned: no private data, and never in `.gitignore`", "(`.redevkit/…`, `specs/…`)", "never `created`");
  has(CORE, "`active.md` (state, workflow preferences)", "A principle for every feature, a release, a link, a topic or unclear: [classification]");
  has(ref("maintenance"), "First copy to Next steps any assumption the user has not confirmed");
});

test("no cleanup removes open bugs, unconfirmed assumptions, Last results or the old never-pruned", () => {
  for (const text of [CORE, ref("maintenance")]) {
    has(text, "invariants", "current negative decisions", "`- Bug <slug>: open`", "assumptions the user has not confirmed", "Last results line, loop counters included");
  }
});

test("the other prune thresholds are kept, in the core and in maintenance", () => {
  has(CORE, "over 100 lines with 3+ sections", "over 256 lines (not `MEMORY.md`, `changelog.md`, `archive/`), consolidate", "`MEMORY.md` near 256", "`changelog.md` over 512");
  const m = ref("maintenance");
  has(m, "File over 100 lines with 3 or more sections", "File over 256 lines", "`MEMORY.md` near 256 lines", "`changelog.md` over 512 lines", "It is never consolidated", "remove it when the file drops below 100 lines");
  has(m, "Never split an entry", "`Archived: archive/changelog-YYYY-MM.md");
});

test("the session start of the AGENTS.md block reads what the command lists, else three files", () => {
  for (const lang of ["en", "pt-BR"]) {
    for (const target of ["claude", "codex"]) {
      const block = renderAgentsBlock({ targets: [target], lang }).replace(/\s+/g, " ");
      has(block, "In a REDEVKIT command, recall only the memory files it lists, each once; steps may read more. Otherwise read `MEMORY.md`, `constitution.md` and `active.md` in `.redevkit/memory/`");
    }
  }
});
