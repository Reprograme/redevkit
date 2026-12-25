// redevkit rollback [--backup <id>] [--dry-run]  (§10)
import path from "node:path";
import { exists, resolveInside } from "../core/fsutil.js";
import { t, getLang, setLang } from "../core/i18n.js";
import { withWriteLock } from "../core/lock.js";
import { BackupError, backupLang, interruptedOperation, listBackups, readHistory, restoreBackup } from "../core/managed-tree.js";
import { loadManifest, readStateId } from "../core/manifest.js";
import { CliError, refuseEmpty } from "./init.js";

export const runRollback = async (opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  refuseEmpty({ "--backup": opts.backup }); // never "the last operation" instead of a named backup
  if (opts.list || opts.dryRun) return rollback(opts, log, projectDir);
  return withWriteLock(projectDir, "rollback", () => rollback(opts, log, projectDir), { log });
};

const sample = (list) => list.slice(0, 3).join(", ") + (list.length > 3 ? ", ..." : "");

const rollback = async (opts, log, projectDir) => {
  const { manifest, error } = loadManifest(projectDir);
  // Messages in the manifest language, like the other commands. With none (after an uninstall), in the
  // language of the newest backup that has one (CLI-26).
  const lang = manifest?.lang ?? backupLang(listBackups(projectDir));
  if (lang) setLang(lang);
  // An invalid manifest must not block the recovery path (rollback restores the previous manifest),
  // but without it the files the reverted run added cannot be told apart: say so (A13).
  if (error && !opts.list) log(t("rollbackManifestInvalid", { v: error }));
  if (opts.list) {
    const backups = readHistory(projectDir, readStateId(projectDir));
    if (!backups.length) log(t("noBackups"));
    // The outcome only when it is not the usual one: "preparing" (cut short before it changed anything),
    // "pending" (cut short), "undone" (failed) or "unreadable" (its metadata is missing or damaged).
    for (const b of backups) log(`${b.id}  ${b.createdAt}  ${b.reason}${["preparing", "pending", "undone"].includes(b.status) ? `  (${b.meta.damaged ? "unreadable" : b.status})` : ""}`);
    return { backups };
  }
  if (!opts.backup && !listBackups(projectDir).length) throw new CliError(t("noBackups"), 1);
  const currentManaged = manifest ? Object.keys(manifest.files) : [];
  let r;
  try {
    // B02/B10: the backup (or the chain of backups down to it) is chosen from the current state and
    // every backup is checked before anything is written; --dry-run reports the same errors.
    r = restoreBackup({ projectDir, backupId: opts.backup ?? null, currentManaged, dryRun: Boolean(opts.dryRun), state: readStateId(projectDir), onlyCliPaths: true });
  } catch (err) {
    if (!(err instanceof BackupError)) throw err;
    let text = t(err.code, err.vars);
    if (err.code === "rollbackNothingToUndo" && err.vars.redo) text += ` ${t("rollbackRedoHint", { v: err.vars.redo })}`;
    if (["rollbackPreparing", "rollbackDamaged"].includes(err.code) && err.vars.older) text += ` ${t("rollbackPreparingOlder", { v: err.vars.older })}`;
    if (err.code === "rollbackUnsure" && err.vars.older) text += ` ${t("rollbackUnsureOlder", { v: err.vars.older })}`;
    throw new CliError(text, 1);
  }
  if (r.steps.length > 1) log(t("rollbackChain", { v: r.selected.id, chain: r.steps.map((s) => s.id).join(" -> ") }));
  if (opts.dryRun) {
    log(`${getLang() === "pt-BR" ? "Restauraria" : "Would restore"} ${r.selected.id}: ${r.restore.length} ${getLang() === "pt-BR" ? "arquivo(s)" : "file(s)"}`);
    for (const f of r.restore) log(`  restore ${f}`);
    for (const f of r.remove) log(`  remove  ${f}`);
    log(t("dryRun"));
    return r;
  }
  const safety = r.safetyBackupDir ? path.relative(projectDir, r.safetyBackupDir) : "-";
  log(t("rollbackDone", { v: r.selected.id, safety }));
  if (r.addedStay) log(t("rollbackAddedStay", { next: readStateId(projectDir).runId === null ? "init" : "update" }));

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
  const interrupted = interruptedOperation(projectDir, readStateId(projectDir));
  if (interrupted) log(t("rollbackInterrupted", { v: interrupted }));
  return r;
};
