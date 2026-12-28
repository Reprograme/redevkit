// redevkit uninstall [--dry-run] [--yes]  (§10)
// Removes managed files and managed config entries. Keeps .redevkit/memory/, specs/, DESIGN.md,
// the AGENTS.md notes and the CLAUDE.md pointer. Locally modified managed files are kept too.
import fs from "node:fs";
import path from "node:path";
import { importsAgents, isEmptyNotes, NOTES_HEADING, removeAgentsBlock } from "../core/context-files.js";
import { assertRemovable, assertWritable, exists, hashFileIfExists, removeStaleTemps, resolveInside, USER_FILES } from "../core/fsutil.js";
import { isYes, t } from "../core/i18n.js";
import { CONFIG_FILES, CONTEXT_FILES, readRel } from "../core/install.js";
import { assertLockHeld, withWriteLock } from "../core/lock.js";
import { commitChanges, createBackup, createRunId } from "../core/managed-tree.js";
import { MANIFEST_REL } from "../core/manifest.js";
import { ask, isInteractive } from "../core/prompt.js";
import { codexRecords, unmergeClaudeSettings, unmergeCodexConfig } from "../core/runtime-config.js";
import { CliError } from "./init.js";
import { requireManifest } from "./update.js";

/**
 * Every change to AGENTS.md, .claude/settings.json and .codex/config.toml, computed before anything
 * is removed (B11). Returns { ops: [{ type: "write"|"remove", rel, data }], warnings }; throws a
 * CliError (nothing touched) when AGENTS.md has a malformed REDEVKIT block.
 */
export const planUninstallContext = (projectDir, manifest) => {
  const ops = [];
  const warnings = [];
  const before = readRel(projectDir, "AGENTS.md");
  if (before !== null) {
    let after;
    try {
      after = removeAgentsBlock(before);
    } catch {
      throw new CliError(t("agentsMalformed"), 1);
    }
    // The empty heading init created goes too, unless a CLAUDE.md (kept, D40) may point to the file.
    // A file left empty stays with that heading while CLAUDE.md imports it: no pointer to a missing file.
    // CLAUDE.md is only read, so one that is not UTF-8 stops nothing.
    const pointer = after.trim() || !fs.statSync(resolveInside(projectDir, "CLAUDE.md"), { throwIfNoEntry: false })?.isFile() ? null : readRel(projectDir, "CLAUDE.md", new Set());
    if (pointer !== null && importsAgents(pointer)) after = `${NOTES_HEADING[manifest.lang] ?? NOTES_HEADING.en}\n`;
    if (!after.trim() || (isEmptyNotes(after) && !exists(resolveInside(projectDir, "CLAUDE.md")))) ops.push({ type: "remove", rel: "AGENTS.md", pruneParents: false });
    else if (after !== before) ops.push({ type: "write", rel: "AGENTS.md", data: after });
  }
  const settings = manifest.config?.claudeAllow?.length ? readRel(projectDir, CONFIG_FILES.claude) : null;
  if (settings !== null) {
    const r = unmergeClaudeSettings(settings, manifest.config.claudeAllow, { deleteIfEmpty: Boolean(manifest.config.claudeSettingsCreated) });
    if (!r.ok) warnings.push(`! ${t("uninstallConfigInvalid", { file: CONFIG_FILES.claude, err: r.error })}`);
    else if (r.text === null) ops.push({ type: "remove", rel: CONFIG_FILES.claude });
    else if (r.text !== undefined) ops.push({ type: "write", rel: CONFIG_FILES.claude, data: r.text });
  }
  // A16: touch .codex/config.toml only when the kit managed entries in it, and never delete a file
  // from which nothing was removed (an empty or user-only config is the user's).
  const codexManaged = manifest.targets.includes("codex") || Boolean(manifest.config?.codexKeys?.length);
  const codex = codexManaged ? readRel(projectDir, CONFIG_FILES.codex) : null;
  if (codex !== null) {
    const r = unmergeCodexConfig(codex, codexRecords(manifest.config?.codexKeys));
    if (r.text === null) ops.push({ type: "remove", rel: CONFIG_FILES.codex });
    else if (r.text !== undefined) ops.push({ type: "write", rel: CONFIG_FILES.codex, data: r.text });
    for (const k of r.kept) warnings.push(`  ${t("configKept", { file: CONFIG_FILES.codex, key: `${k.table}.${k.key}`, val: JSON.stringify(k.userValue) })}`);
  }
  return { ops, warnings };
};

export const runUninstall = async (opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  if (opts.dryRun) return uninstall(opts, log, projectDir);
  return withWriteLock(projectDir, "uninstall", () => uninstall(opts, log, projectDir), { log });
};

const uninstall = async (opts, log, projectDir) => {
  const manifest = requireManifest(projectDir);
  const remove = [];
  const keptModified = [];
  const missing = [];
  for (const [rel, hash] of Object.entries(manifest.files)) {
    const cur = hashFileIfExists(resolveInside(projectDir, rel), hash);
    if (cur === undefined) {
      missing.push(rel);
      continue;
    }
    if (cur === hash || opts.force) remove.push(rel);
    else keptModified.push(rel);
  }
  // B11: compute and validate every transformation before the first removal (and in --dry-run).
  const { ops, warnings } = planUninstallContext(projectDir, manifest);
  for (const rel of remove) assertRemovable(projectDir, rel);
  for (const op of ops) {
    if (op.type === "write") assertWritable(projectDir, op.rel);
    else assertRemovable(projectDir, op.rel);
  }
  assertRemovable(projectDir, MANIFEST_REL);

  log(t("uninstallPlan", { n: remove.length, kept: keptModified.length })); // B1: localized, like init and update
  for (const f of keptModified) log(`  ${t("uninstallKept")}: ${f}`);
  for (const w of warnings) log(w);
  if (opts.dryRun) {
    for (const f of remove) log(`  remove ${f}`);
    for (const op of ops) log(`  ${op.type === "write" ? "update" : "remove"} ${op.rel}`);
    log(t("dryRun"));
    return { dryRun: true, remove, keptModified };
  }
  if (!opts.yes) {
    if (!isInteractive()) throw new CliError(t("noTtyNeedsYesOnly"), 2);
    if (!isYes(await ask(t("uninstallAsk")))) {
      log(t("aborted"));
      return { aborted: true };
    }
  }
  assertLockHeld(projectDir); // CLI-18: the answer may have taken long enough to lose the lock
  const runId = createRunId();
  const backupDir = createBackup({
    projectDir,
    files: [...remove, ...CONTEXT_FILES, ...Object.values(CONFIG_FILES), MANIFEST_REL],
    runId,
    reason: "uninstall",
    version: manifest.version,
    manifestFiles: Object.keys(manifest.files),
    // B02: an uninstall leaves no manifest (state null); its backup returns to the installed state.
    link: { runId, previousRunId: manifest.lastRunId, resultRunId: null },
    missingBefore: missing,
  });
  commitChanges({ projectDir, backupDir }, (change) => {
    for (const rel of remove) change.remove(rel);
    for (const op of ops) {
      if (op.type === "write") change.write(op.rel, op.data);
      else change.remove(op.rel, { pruneParents: op.pruneParents !== false });
    }
    change.remove(MANIFEST_REL, { pruneParents: false });
  });
  removeStaleTemps(projectDir, [...Object.keys(manifest.files), ...USER_FILES, MANIFEST_REL]); // see applySync
  log(t("uninstallDone"));
  if (backupDir) log(t("backupAt", { v: path.relative(projectDir, backupDir) })); // relative, as init and update print it (B1)
  return { removed: remove, keptModified, backupDir };
};
