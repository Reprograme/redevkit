// redevkit rollback [--backup <id>] [--dry-run]  (§10)
import fs from "node:fs";
import path from "node:path";
import { parse as tomlParse } from "smol-toml";
import { removeAgentsBlock } from "../core/context-files.js";
import { exists, readUtf8, resolveInside, USER_FILES } from "../core/fsutil.js";
import { t, getLang, setLang } from "../core/i18n.js";
import { CONFIG_FILES } from "../core/install.js";
import { withWriteLock } from "../core/lock.js";
import { BACKUP_ROOT, BackupError, backupLang, interruptedOperation, listBackups, readHistory, restoreBackup } from "../core/managed-tree.js";
import { loadManifest, readStateId } from "../core/manifest.js";
import { LANGS, loadRuntimeEntries, renderClaudePointer } from "../core/render.js";
import { codexRecords } from "../core/runtime-config.js";
import { CliError, refuseEmpty } from "./init.js";
import { managedDrift } from "./status.js";

export const runRollback = async (opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  refuseEmpty({ "--backup": opts.backup }); // never "the last operation" instead of a named backup
  if (opts.list || opts.dryRun) return rollback(opts, log, projectDir);
  return withWriteLock(projectDir, "rollback", () => rollback(opts, log, projectDir), { log });
};

const linesOf = (s) => s.split(/\r\n?|\n/).map((l) => l.trim()).filter(Boolean);
/** The headings the CLI writes in AGENTS.md for the notes. */
const notesHeadingRe = /^## (?:Notas do projeto|Project notes)(?: \((?:migrado de|migrated from) CLAUDE\.md [^)]*\))?$/;

/** "key.key=value" of every value of a parsed config file; the position in a list is left out. */
const leaves = (v, at = "") =>
  v !== null && typeof v === "object" && !(v instanceof Date)
    ? Object.entries(v).flatMap(([k, x]) => leaves(x, Array.isArray(v) ? `${at}[]` : `${at}.${k}`))
    : [`${at}=${JSON.stringify(typeof v === "bigint" ? String(v) : v)}`];

/**
 * What the user wrote in a context or config file, as a list to compare: its lines or values, without
 * what the CLI writes there. A file that cannot be parsed counts line by line.
 */
const userParts = (rel, text, own) => {
  if (text === null) return [];
  let parts;
  try {
    if (rel === CONFIG_FILES.claude) parts = leaves(JSON.parse(text));
    else if (rel === CONFIG_FILES.codex) parts = leaves(tomlParse(text));
    else parts = linesOf(removeAgentsBlock(text)).filter((l) => !notesHeadingRe.test(l));
  } catch {
    parts = linesOf(text);
  }
  return parts.filter((p) => !own.has(p));
};

/** The same parts for what the CLI writes: the pointer of CLAUDE.md and the config entries (`config` is the manifest's). */
const ownParts = (config) => {
  const { claudeAllow, codexEntries } = loadRuntimeEntries();
  return new Set([
    ...LANGS.flatMap((lang) => linesOf(renderClaudePointer({ lang }))),
    ...[...claudeAllow, ...(config?.claudeAllow ?? [])].map((e) => `.permissions.allow[]=${JSON.stringify(e)}`),
    ...[...codexEntries, ...codexRecords(config?.codexKeys)].map((k) => `.${k.table}.${k.key}=${k.value}`),
  ]);
};

/** The text of a file, only to compare: one that is not UTF-8 is read byte by byte, never taken for empty. */
const textToCompare = (abs) => readUtf8(abs) ?? fs.readFileSync(abs, "latin1");

/**
 * Files the rollback replaces or removes and that hold changes made after the operation it undoes
 * (CLI-02). AGENTS.md and CLAUDE.md count together, since the migration moves text between them.
 * `modified` are the managed files changed locally, read before the rollback.
 */
const editsLost = (projectDir, r, { before, modified, own }) => {
  const touched = new Set([...r.restore, ...r.remove]);
  // The file as the last step that touches it leaves it.
  const after = (rel) => {
    const step = r.steps.findLast((s) => s.restore.includes(rel) || s.remove.includes(rel));
    if (!step) return before.get(rel) ?? null;
    return step.restore.includes(rel) ? textToCompare(path.join(projectDir, ...BACKUP_ROOT.split("/"), step.id, ...rel.split("/"))) : null;
  };
  const lost = [];
  for (const group of [["AGENTS.md", "CLAUDE.md"], [CONFIG_FILES.claude], [CONFIG_FILES.codex]]) {
    const stays = new Set(group.flatMap((rel) => userParts(rel, after(rel), own)));
    for (const rel of group) if (touched.has(rel) && userParts(rel, before.get(rel) ?? null, own).some((x) => !stays.has(x))) lost.push(rel);
  }
  return [...lost, ...modified.filter((rel) => touched.has(rel))];
};

const sample = (list) => list.slice(0, 3).join(", ") + (list.length > 3 ? ", ..." : "");

const readIfFile = (abs) => (fs.statSync(abs, { throwIfNoEntry: false })?.isFile() ? textToCompare(abs) : null);

const rollback = async (opts, log, projectDir) => {
  const { manifest, error } = loadManifest(projectDir);
  // Read once: nothing below changes the manifest before the restore.
  const state = readStateId(projectDir);
  // Messages in the manifest language, like the other commands. With none (after an uninstall), in the
  // language of the newest backup that has one (CLI-26).
  const lang = manifest?.lang ?? backupLang(listBackups(projectDir));
  if (lang) setLang(lang);
  // An invalid manifest must not block the recovery path (rollback restores the previous manifest),
  // but without it the files the reverted run added cannot be told apart: say so (A13).
  if (error && !opts.list) log(t("rollbackManifestInvalid", { v: error }));
  if (opts.list) {
    const backups = readHistory(projectDir, state);
    if (!backups.length) log(t("noBackups"));
    // The outcome only when it is not the usual one: "preparing" (cut short before it changed anything),
    // "pending" (cut short), "undone" (failed) or "unreadable" (its metadata is missing or damaged).
    for (const b of backups) log(`${b.id}  ${b.createdAt}  ${b.reason}${["preparing", "pending", "undone"].includes(b.status) ? `  (${b.meta.damaged ? "unreadable" : b.status})` : ""}`);
    return { backups };
  }
  if (!opts.backup && !listBackups(projectDir).length) throw new CliError(t("noBackups"), 1);
  const currentManaged = manifest ? Object.keys(manifest.files) : [];
  const edits = {
    before: new Map([...USER_FILES].map((rel) => [rel, readIfFile(resolveInside(projectDir, rel))])),
    // After an operation cut short, the files it had written look the same as edits of the user.
    modified: manifest && !interruptedOperation(projectDir, state) ? managedDrift(projectDir, manifest).modified : [],
    own: ownParts(manifest?.config),
  };
  let r;
  try {
    // B02/B10: the backup (or the chain of backups down to it) is chosen from the current state and
    // every backup is checked before anything is written; --dry-run reports the same errors.
    r = restoreBackup({ projectDir, backupId: opts.backup ?? null, currentManaged, dryRun: Boolean(opts.dryRun), state, onlyCliPaths: true });
  } catch (err) {
    if (!(err instanceof BackupError)) throw err;
    let text = t(err.code, { ...err.vars, recover: t("manifestRecover") });
    if (err.code === "rollbackNothingToUndo" && err.vars.redo) text += ` ${t("rollbackRedoHint", { v: err.vars.redo })}`;
    if (["rollbackPreparing", "rollbackDamaged"].includes(err.code) && err.vars.older) text += ` ${t("rollbackPreparingOlder", { v: err.vars.older })}`;
    if (err.code === "rollbackUnsure" && err.vars.older) text += ` ${t("rollbackUnsureOlder", { v: err.vars.older })}`;
    throw new CliError(text, 1);
  }
  if (r.steps.length > 1) log(t("rollbackChain", { v: r.selected.id, chain: r.steps.map((s) => s.id).join(" -> ") }));
  const lost = editsLost(projectDir, r, edits);
  if (opts.dryRun) {
    log(`${getLang() === "pt-BR" ? "Restauraria" : "Would restore"} ${r.selected.id}: ${r.restore.length} ${getLang() === "pt-BR" ? "arquivo(s)" : "file(s)"}`);
    for (const f of r.restore) log(`  restore ${f}`);
    for (const f of r.remove) log(`  remove  ${f}`);
    if (lost.length) log(t("rollbackEditsAtRisk", { files: sample(lost) }));
    log(t("dryRun"));
    return r;
  }
  const safety = r.safetyBackupDir ? path.relative(projectDir, r.safetyBackupDir) : "-";
  log(t("rollbackDone", { v: r.selected.id, safety }));
  if (lost.length) log(t("rollbackEditsLost", { files: sample(lost), v: safety }));
  const afterState = readStateId(projectDir);
  if (r.addedStay) log(t("rollbackAddedStay", { next: afterState.runId === null ? "init" : "update" }));

  // B02: every file of the restored manifest must exist, except the ones that were already missing
  // (deleted locally) before the operation that was undone.
  const restored = loadManifest(projectDir).manifest;
  if (restored) {
    const missing = Object.keys(restored.files).filter((f) => !exists(resolveInside(projectDir, f)));
    if (missing.length) {
      if (!r.expectedMissing) log(t("rollbackMissingUnverified", { n: missing.length, ex: sample(missing) }));
      else {
        const expected = new Set(r.expectedMissing);
        const unexpected = missing.filter((f) => !expected.has(f));
        if (unexpected.length) {
          throw new CliError(t("rollbackMissing", { n: unexpected.length, ex: sample(unexpected), safety: r.safetyBackupDir ? path.basename(r.safetyBackupDir) : "-" }), 1);
        }
        log(t("missingManaged", { n: missing.length }));
      }
    }
  }
  const interrupted = interruptedOperation(projectDir, afterState);
  if (interrupted) log(t("rollbackInterrupted", { v: interrupted }));
  return r;
};
