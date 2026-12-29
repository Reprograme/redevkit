// Three-way managed-file plan, backup and rollback.
// Ported from AG Kit cli/lib/managed-tree.js (MIT, VUDOVN): same decision table, but the
// managed set is an explicit list of project-relative files instead of a whole directory,
// so user files living next to managed ones are never touched.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import {
  allOrNothing,
  assertRemovable,
  assertWritable,
  atomicWrite,
  contentHash,
  crossesLink,
  exists,
  fileMode,
  hashFileIfExists,
  isSafeRelative,
  listFiles,
  readText,
  removeInside,
  removeStaleTemps,
  resolveInside,
  sha256,
  USER_FILES,
  writeInside,
} from "./fsutil.js";
import { t } from "./i18n.js";
import { isCliPath, MANIFEST_REL } from "./manifest.js";

export const BACKUP_ROOT = ".redevkit/backups";
export const CONFLICT_ROOT = ".redevkit/conflicts";
export const BACKUP_META = "_backup.json";
export const PRE_ROLLBACK = "pre-rollback-";

let lastStamp = "";
let stampSeq = 0;

/**
 * Run (and backup) id: the UTC time to the millisecond, then a per-process sequence and a random
 * suffix (N02). Two calls in the same millisecond, in one process or in two, never get the same id,
 * and ids still sort in chronological order (the time comes first; the sequence orders the calls of
 * one process within a millisecond).
 */
export const createRunId = (date = new Date()) => {
  const pad = (v, n = 2) => String(v).padStart(n, "0");
  const stamp = `${date.getUTCFullYear()}${pad(date.getUTCMonth() + 1)}${pad(date.getUTCDate())}-${pad(date.getUTCHours())}${pad(
    date.getUTCMinutes(),
  )}${pad(date.getUTCSeconds())}-${pad(date.getUTCMilliseconds(), 3)}`;
  if (stamp === lastStamp) stampSeq += 1;
  else {
    lastStamp = stamp;
    stampSeq = 0;
  }
  return `${stamp}-${stampSeq.toString(36).padStart(3, "0")}${crypto.randomBytes(3).toString("hex")}`;
};

/** A backup that cannot be restored as it is: `code` is an i18n key, `vars` its values. */
export class BackupError extends Error {
  constructor(code, vars, message) {
    super(message);
    this.code = code;
    this.vars = vars;
  }
}

const act = (type, file, reason) => ({ type, file, reason });

/** Plan reasons other modules look for. */
export const CHANGED_LOCALLY = "changed locally only";
export const DELETED_LOCALLY = "managed file deleted locally";
export const DELETED_AND_CHANGED = "file deleted locally and changed upstream";
export const RESTORED = "restored: managed file deleted locally";

/** Managed files that stay missing after the plan is applied (deleted locally, deletion honoured). */
export const missingAfterPlan = (plan) =>
  [...plan.preserved.filter((p) => p.reason === DELETED_LOCALLY), ...plan.conflicts.filter((c) => c.reason === DELETED_AND_CHANGED)].map((x) => x.file).sort();

/**
 * Build the update plan.
 * @param projectDir project root
 * @param incoming Map<rel, string|Buffer> rendered files
 * @param previous { rel: sha256 } from the manifest (empty object on a fresh install)
 * @param hasManifest whether a previous installation exists
 * @param force overwrite conflicting files (after backup)
 * @param restore re-add managed files that are missing locally (never overwrites a local change)
 * @param offered { rel: { offered, local, runId } } from the manifest: the conflicts already reported,
 *   with the version offered, the local content at that time and the run that saved the copy (CLI-03)
 *
 * A conflict already reported for the same incoming version is settled once the local file changes:
 * the user merged it (or deleted it), so it counts as a local change from then on. While the file is
 * untouched the conflict stays open (`openSince`: nothing new to save or to copy).
 *
 * Hashes are content hashes (fsutil contentHash): a text file hashes the same with LF or CRLF.
 */
export const createPlan = ({ projectDir, incoming, previous = {}, hasManifest = false, force = false, restore = false, offered = {} }) => {
  const incomingHashes = {};
  for (const [rel, content] of incoming) incomingHashes[rel] = contentHash(content);
  const rawIncoming = (rel) => sha256(typeof incoming.get(rel) === "string" ? Buffer.from(incoming.get(rel), "utf8") : incoming.get(rel));
  const all = [...new Set([...Object.keys(previous), ...Object.keys(incomingHashes)])].sort();
  const actions = [];
  const conflicts = [];
  const preserved = [];
  const unchanged = [];

  for (const file of all) {
    if (!isSafeRelative(file)) throw new Error(`Unsafe managed path: ${file}`);
    const abs = resolveInside(projectDir, file);
    const inc = incomingHashes[file];
    let old = previous[file];
    let cur = hashFileIfExists(abs, old);
    // Baseline written by CLI <= 1.0.3 (raw bytes) for the very content being installed now, which
    // has CRLF in it: nothing changed upstream, so compare everything by content hash.
    if (old !== undefined && inc !== undefined && old !== inc && old === rawIncoming(file)) {
      if (cur === old) cur = inc;
      old = inc;
    }
    const seen = Object.hasOwn(offered, file) && inc !== undefined && offered[file].offered === inc ? offered[file] : null;
    const report = (reason, currentHash) => {
      const c = { file, reason, currentHash, incomingHash: inc ?? null, oldHash: old ?? null };
      // Open since an earlier run, and its copy of the new version is still there to compare with.
      if (seen && seen.local === currentHash && exists(resolveInside(projectDir, `${CONFLICT_ROOT}/${seen.runId}/${file}`))) c.openSince = seen.runId;
      conflicts.push(c);
    };
    const conflict = (reason) => {
      if (force && inc !== undefined) actions.push(act("update", file, `forced: ${reason}`));
      else if (seen && seen.local !== (cur ?? null)) preserved.push({ file, reason: cur === undefined ? DELETED_LOCALLY : CHANGED_LOCALLY, settled: true });
      else report(reason, cur ?? null);
    };

    if (cur === "symlink" || cur === "not-a-file") {
      report("path is a symbolic link or not a regular file; never written through", null);
      continue;
    }

    if (old === undefined) {
      // Not managed before (fresh install, or a new file in this version).
      if (cur === undefined) actions.push(act("add", file, hasManifest ? "new managed file" : "fresh install"));
      else if (cur === inc) unchanged.push(file);
      else conflict("existing user file differs from the managed version");
      continue;
    }
    if (cur === undefined) {
      if (inc === undefined) unchanged.push(file);
      else if (restore) actions.push(act("add", file, RESTORED)); // nothing local to overwrite
      else if (inc === old) preserved.push({ file, reason: DELETED_LOCALLY });
      else conflict(DELETED_AND_CHANGED);
      continue;
    }
    if (inc === undefined) {
      if (cur === old) actions.push(act("delete", file, "removed upstream and unchanged locally"));
      else conflict("file changed locally but removed upstream");
      continue;
    }
    if (cur === inc) unchanged.push(file);
    else if (cur === old) actions.push(act("update", file, "changed upstream and unchanged locally"));
    else if (inc === old) preserved.push({ file, reason: CHANGED_LOCALLY });
    else conflict("changed both locally and upstream");
  }
  return { actions, conflicts, preserved, unchanged, incomingHashes };
};

/**
 * Next files map for the manifest after applying a plan. A file deleted locally that the kit changed
 * is reported in that run only: there is no local file to edit, so nothing could settle it later. It
 * takes the new baseline and counts as deleted locally from then on.
 */
export const nextManifestFiles = (plan, previous = {}) => {
  const files = {};
  const conflictFiles = new Set(openConflicts(plan).map((c) => c.file));
  for (const [file, hash] of Object.entries(plan.incomingHashes)) {
    if (conflictFiles.has(file)) {
      if (previous[file]) files[file] = previous[file]; // keep baseline: the conflict is not settled yet
      continue;
    }
    files[file] = hash;
  }
  for (const p of plan.preserved) {
    if (p.reason === DELETED_LOCALLY && !p.settled && previous[p.file]) files[p.file] = previous[p.file];
  }
  return files;
};

const openConflicts = (plan) => plan.conflicts.filter((c) => c.reason !== DELETED_AND_CHANGED);

/**
 * Next `conflicts` map for the manifest: every conflict left open, with the version offered, the
 * local content it was offered against and the run that holds the copy (see createPlan).
 */
export const nextManifestConflicts = (plan, runId) =>
  Object.fromEntries(
    openConflicts(plan).filter((c) => c.incomingHash).map((c) => [c.file, { offered: c.incomingHash, local: c.currentHash, runId: c.openSince ?? runId }]),
  );

/**
 * Copy the given project-relative files (those that exist) into .redevkit/backups/<runId>/.
 * `manifestFiles` is the managed set before the run: a rollback removes only managed files the run
 * added, never the ones it left untouched (which are not in the backup).
 * With `recordAbsent`, the listed files that do not exist yet are recorded as `absent`: the run is
 * about to create them, so a rollback removes them again.
 * `adopted` lists files that already existed with the managed content and become managed in this run:
 * the run did not create them, so a rollback never removes them.
 * `link` ties the backup to the state history (B02): `previousRunId` is the manifest's lastRunId the
 * backup returns to (null: no manifest), `resultRunId` the lastRunId the operation leaves (null: no
 * manifest). A backup is restored directly only while the current state is its `resultRunId`.
 * `missingBefore` lists the managed files already missing before the operation (deleted locally): a
 * rollback to this backup does not bring them back, every other managed file must exist afterwards.
 * A linked backup also records its outcome (CLI-01): `status` is "pending" until the operation ends,
 * then "done", or "undone" when it failed and its changes were put back (see commitChanges). Before
 * that, while the files are copied, any backup is "preparing": the operation has changed nothing yet.
 * `restored` (pre-rollback backups) lists the backups that rollback consumed (CLI-02, liveBackups).
 * With `allowEmpty` a backup is made even when none of the files exists yet.
 * The backup directory is created exclusively: an id already in use is an error, never a merge (N02).
 * Returns the backup directory or null when there was nothing to save.
 */
export const createBackup = ({
  projectDir,
  files,
  runId = createRunId(),
  reason = "update",
  version = "unknown",
  manifestFiles = null,
  recordAbsent = false,
  adopted = null,
  link = null,
  missingBefore = null,
  restored = null,
  allowEmpty = false,
  config = null,
}) => {
  const safe = [...new Set(files)].filter((rel) => isSafeRelative(rel));
  // Every file is read here, before the folder exists: one that cannot be read stops the backup
  // with nothing made (hashFileIfExists also throws on any stat error but "not there", A4).
  const state = new Map(safe.map((rel) => [rel, hashFileIfExists(resolveInside(projectDir, rel))]));
  const existing = safe.filter((rel) => state.get(rel) && state.get(rel) !== "symlink" && state.get(rel) !== "not-a-file");
  if (existing.length === 0 && !allowEmpty) return null;
  const backupRel = `${BACKUP_ROOT}/${runId}`;
  const backupAbs = resolveInside(projectDir, backupRel);
  if (crossesLink(projectDir, backupAbs)) throw new Error(t("writeThroughLink", { file: backupRel }));
  fs.mkdirSync(path.dirname(backupAbs), { recursive: true });
  try {
    fs.mkdirSync(backupAbs);
  } catch (err) {
    if (err.code === "EEXIST") throw new Error(`Backup id already in use: ${runId}`);
    throw err;
  }
  const meta = { schemaVersion: 1, createdAt: new Date().toISOString(), reason, version, files: existing.sort(), managedFiles: manifestFiles };
  if (recordAbsent) meta.absent = safe.filter((rel) => state.get(rel) === undefined).sort();
  if (Array.isArray(adopted) && adopted.length) meta.adopted = [...new Set(adopted)].filter((rel) => isSafeRelative(rel)).sort();
  if (link) {
    meta.status = "pending";
    meta.runId = link.runId ?? runId;
    if (link.previousRunId !== undefined) meta.previousRunId = link.previousRunId;
    if (link.resultRunId !== undefined) meta.resultRunId = link.resultRunId;
  }
  if (Array.isArray(missingBefore)) meta.missingBefore = [...new Set(missingBefore)].sort();
  if (Array.isArray(restored)) meta.restored = restored;
  if (config) meta.config = { claudeAllow: config.claudeAllow ?? [], codexKeys: config.codexKeys ?? [], ...(config.claudeSettingsCreated ? { claudeSettingsCreated: true } : {}) }; // see interruptedConfig
  const writeMeta = (data) => writeInside(projectDir, `${backupRel}/${BACKUP_META}`, `${JSON.stringify(data, null, 2)}\n`);
  writeMeta({ ...meta, status: "preparing" }); // first of all: see cutBeforeMeta for a process that dies before it
  for (const root of [BACKUP_ROOT, CONFLICT_ROOT]) ignoreDir(projectDir, root);
  for (const rel of existing) {
    // The copy keeps the original's mode (POSIX). Node cannot copy a Windows access list: there the
    // copy gets the one inherited from the backups directory.
    const abs = resolveInside(projectDir, rel);
    writeInside(projectDir, `${backupRel}/${rel}`, fs.readFileSync(abs), { mode: fileMode(abs) });
  }
  writeMeta(meta);
  return path.join(projectDir, ...backupRel.split("/"));
};

/**
 * Backups and conflict copies ignore themselves: `uninstall` and the rollback of the first init
 * remove `.redevkit/.gitignore`, and a copy of settings.json may hold secrets (CLI-07).
 */
const ignoreDir = (projectDir, rel) => {
  const dir = resolveInside(projectDir, rel);
  if (exists(dir) && !crossesLink(projectDir, dir) && !exists(path.join(dir, ".gitignore"))) writeInside(projectDir, `${rel}/.gitignore`, "*\n");
};

const setBackupStatus = (backupDir, status) => {
  if (!backupDir) return;
  try {
    const file = path.join(backupDir, BACKUP_META);
    atomicWrite(file, `${JSON.stringify({ ...JSON.parse(readText(file)), status }, null, 2)}\n`);
  } catch {
    // best effort: the project itself is already in its final state, and a backup left "pending"
    // is still read correctly (see readHistory)
  }
};

/**
 * Make the changes of one operation, all or none (CLI-01), and record the outcome in its backup.
 * `apply` receives { write, remove } and must change the manifest last: the state id then says
 * whether an operation cut short (process killed) had finished. When a change fails, the ones already
 * made are undone; the error says so, or names what could not be put back and how to recover.
 */
export const commitChanges = ({ projectDir, backupDir }, apply) => {
  let result;
  try {
    result = allOrNothing(projectDir, apply);
  } catch (err) {
    if (!err.notUndone) throw err;
    const n = err.notUndone.length;
    if (!n) setBackupStatus(backupDir, "undone");
    // Without a manifest (a first init) update refuses to run: init is what completes the files.
    const again = exists(resolveInside(projectDir, MANIFEST_REL)) ? "operationRecoverRestore" : "operationRecoverInit";
    const how = backupDir ? t("operationRecoverBackup", { id: path.basename(backupDir) }) : t(again);
    const text = n ? `${t("operationHalfDone", { err: err.message, n, ex: err.notUndone.slice(0, 3).join(", ") })} ${how}` : t("operationUndone", { err: err.message });
    throw Object.assign(new Error(text, { cause: err.cause }), { exitCode: 1 });
  }
  setBackupStatus(backupDir, "done");
  return result;
};

/** Apply file actions; conflicting incoming versions are saved under .redevkit/conflicts/<runId>/. */
export const applyPlan = ({ projectDir, plan, incoming, runId, write = (rel, data) => writeInside(projectDir, rel, data), remove = (rel) => removeInside(projectDir, rel) }) => {
  for (const a of plan.actions) {
    if (a.type === "delete") remove(a.file);
    else write(a.file, incoming.get(a.file));
  }
  const written = [];
  for (const c of plan.conflicts) {
    if (c.incomingHash && !c.openSince && incoming.has(c.file)) {
      const rel = `${CONFLICT_ROOT}/${runId}/${c.file}`;
      write(rel, incoming.get(c.file));
      written.push(rel);
    }
  }
  if (written.length && !exists(resolveInside(projectDir, `${CONFLICT_ROOT}/.gitignore`))) write(`${CONFLICT_ROOT}/.gitignore`, "*\n");
  return { conflictCopies: written };
};

export const listBackups = (projectDir) => {
  const root = path.join(projectDir, ...BACKUP_ROOT.split("/"));
  if (!exists(root)) return [];
  const out = [];
  for (const e of fs.readdirSync(root, { withFileTypes: true })) {
    if (!e.isDirectory()) continue;
    const metaPath = path.join(root, e.name, BACKUP_META);
    let meta = null;
    try {
      meta = JSON.parse(readText(metaPath));
    } catch {
      // missing or damaged: see cutBeforeMeta
    }
    if (!isPlainObject(meta)) meta = cutBeforeMeta(e.name, exists(metaPath) || fs.readdirSync(path.join(root, e.name)).some((f) => !(f.startsWith(`.${BACKUP_META}.`) && f.endsWith(".tmp"))));
    if (!meta) continue; // not a REDEVKIT backup
    out.push({ id: e.name, path: path.join(root, e.name), createdAt: meta.createdAt ?? "", reason: meta.reason ?? "", meta });
  }
  return out.sort((a, b) => b.createdAt.localeCompare(a.createdAt) || b.id.localeCompare(a.id));
};

/**
 * What is known of a backup directory without metadata, or null when its name is not a run id: its
 * process died right after creating it (or, up to 1.5.2, while copying the files), so, like any backup
 * cut short ("preparing"), its operation had changed nothing. The state it started from is unknown.
 * `damaged`: it holds something, so its metadata may have been lost later, and its operation may have finished.
 */
const cutBeforeMeta = (name, damaged) => {
  const m = /^(pre-rollback-)?(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)-(\d{3})(?:-[0-9a-z]{9,})?$/.exec(name);
  return m && { createdAt: `${m[2]}-${m[3]}-${m[4]}T${m[5]}:${m[6]}:${m[7]}.${m[8]}Z`, reason: m[1] ? "pre-rollback" : "?", status: "preparing", noMeta: true, damaged };
};

const isPreRollback = (b) => b.id.startsWith(PRE_ROLLBACK);
const isPlainObject = (v) => typeof v === "object" && v !== null && !Array.isArray(v);
const listOf = (v) => (Array.isArray(v) ? v : []);

/** The manifest saved in a backup: null when the backup has none, undefined when it cannot be read. */
const savedManifest = (b) => {
  const p = path.join(b.path, ...MANIFEST_REL.split("/"));
  if (!exists(p)) return null;
  try {
    const data = JSON.parse(readText(p));
    return isPlainObject(data) ? data : undefined;
  } catch {
    return undefined;
  }
};

/** Language of the newest backup that saved a manifest, or null. */
export const backupLang = (backups) => {
  for (const b of backups) {
    const lang = savedManifest(b)?.lang;
    if (typeof lang === "string") return lang;
  }
  return null;
};

/**
 * Where a backup sits in the state history (B02): `result` is the state (manifest lastRunId) the
 * operation left, `previous` the state the backup returns to; null = no manifest, undefined = unknown.
 * Backups written before these fields existed are read from what they hold: the id of an update/init
 * backup is its run id, an uninstall leaves no manifest, and the saved manifest has the previous id.
 */
export const backupLink = (b) => {
  if (b.link) return b.link;
  const m = b.meta;
  const has = (k) => Object.prototype.hasOwnProperty.call(m, k);
  let result;
  if (has("resultRunId")) result = m.resultRunId;
  else if (!isPreRollback(b)) result = m.reason === "uninstall" ? null : b.id;
  let previous;
  if (has("previousRunId")) previous = m.previousRunId;
  else {
    const saved = savedManifest(b);
    previous = saved === null ? null : typeof saved?.lastRunId === "string" ? saved.lastRunId : undefined;
  }
  b.link = { result, previous };
  return b.link;
};

/**
 * True when restoring `b` directly is right in the state `id` (`status` comes from readHistory):
 * - the operation finished and left that state (B02), or
 * - it was cut short (CLI-01): the manifest changes last, so the project still has the state id it
 *   had before. An operation that failed and was undone ("undone") never left its result state.
 */
const appliesAt = (b, id) => leaves(b, id) || (!["done", "preparing"].includes(b.status) && backupLink(b).previous !== undefined && backupLink(b).previous === id);

/** True when the operation of `b` left the state `id`. */
const leaves = (b, id) => ["done", "unsure"].includes(b.status) && backupLink(b).result !== undefined && backupLink(b).result === id;

/**
 * Give each backup its outcome (`status`) and, for a rollback, the backups it consumed (`restored`).
 * CLIs up to 1.5.2 recorded neither, and a process may die before it records "done", so the history
 * fills the gaps: the state in which the next backup was made (for the newest one, the current state)
 * is the state the operation left. Its declared result means it finished; the state it started from,
 * that it was cut short. When an unrecorded operation came next (one with --no-backup) neither shows:
 * "unsure", and planRollback does not guess.
 */
export const readHistory = (projectDir, state, all = listBackups(projectDir)) => {
  const current = state?.known ? state.runId : undefined;
  for (const b of all) if (b.meta.noMeta) b.status = "preparing";
  const backups = all.filter((b) => !b.meta.noMeta); // the others say nothing about the state between two operations
  for (let i = backups.length - 1; i >= 0; i -= 1) {
    const b = backups[i];
    const { previous, result } = backupLink(b);
    const after = i === 0 ? current : backupLink(backups[i - 1]).previous;
    const finished = after !== undefined && after === result && result !== previous;
    if (["done", "undone", "preparing"].includes(b.meta.status)) b.status = b.meta.status;
    else if (finished) b.status = "done";
    else if (b.meta.status === "pending" || (after !== undefined && after === previous)) b.status = "pending";
    else b.status = isPreRollback(b) ? "done" : "unsure";
    if (isPreRollback(b)) b.restored = Array.isArray(b.meta.restored) ? b.meta.restored : consumedBy(b, result === undefined ? after : result, backups.slice(i + 1));
  }
  // Without a recorded outcome, "still in the state it started from" also describes an operation that
  // finished and was taken back outside the CLI (a git checkout). The files on disk must confirm it.
  for (const b of liveBackups(backups)) {
    if (!b.meta.status && b.status === "pending" && !isPreRollback(b) && backupLink(b).previous === current && !changedSince(projectDir, b)) b.status = "unsure";
  }
  const last = backups.find((b) => b.status !== "preparing");
  if (last && isPreRollback(last) && !last.meta.status && last.status === "done" && leftUnrestored(projectDir, last, backups)) last.status = "unsure";
  return all;
};

/** The backups that a rollback made up to 1.5.2 restored, from the state it left and the one it reached. */
const consumedBy = (b, reached, older) => {
  const { previous } = backupLink(b);
  if (previous === undefined || reached === undefined || previous === reached) return [];
  return (shortestChain(liveBackups(older), previous, (id) => id === reached) ?? []).map((x) => x.id);
};

/**
 * True when the operation of `b` had begun to change the project. It writes the managed files first
 * and AGENTS.md, CLAUDE.md and the config files after them, so a change only in these is the user's.
 */
const changedSince = (projectDir, b) => {
  const files = [...listOf(b.meta.files), ...listOf(b.meta.absent)].filter((rel) => isSafeRelative(rel) && rel !== MANIFEST_REL);
  const managed = files.filter((rel) => !USER_FILES.has(rel));
  return (managed.length ? managed : files).some((rel) => hashFileIfExists(resolveInside(projectDir, rel)) !== hashFileIfExists(resolveInside(b.path, rel)));
};

/**
 * True when a file still has the content from before the rollback `b`, and not the one it had to
 * restore. Up to 1.5.2 a rollback wrote AGENTS.md and CLAUDE.md after the manifest: killed there, it
 * left the new state id with the old notes.
 */
const leftUnrestored = (projectDir, b, backups) => {
  const source = backups.find((x) => x.id === b.restored.at(-1));
  return listOf(source?.meta.files).some((rel) => {
    if (!USER_FILES.has(rel) || rel < MANIFEST_REL) return false; // backups list their files in the order they are written
    const [now, saved, wanted] = [projectDir, b.path, source.path].map((root) => hashFileIfExists(resolveInside(root, rel)));
    return now === saved && now !== wanted;
  });
};

/**
 * The backups no rollback has consumed, newest first (CLI-02). A finished rollback consumes the
 * backups it restored, unless a later rollback restored its own pre-rollback backup (a redo). State
 * ids alone cannot tell: "no manifest" is the same state after every uninstall.
 */
const liveBackups = (backups) => {
  const consumed = new Set();
  for (const b of backups) {
    if (!isPreRollback(b) || consumed.has(b.id) || b.status !== "done") continue;
    for (const id of b.restored) consumed.add(id);
  }
  return backups.filter((b) => !consumed.has(b.id));
};

/**
 * Operations cut short in the state `id` and still not rolled back, newest first: their backup holds
 * files the project no longer has. One stops counting as soon as a rollback restores it.
 */
const openOperations = (backups, id) => liveBackups(backups).filter((b) => !isPreRollback(b) && b.status === "pending" && backupLink(b).previous === id);

/** Id of the newest operation cut short in the current state (see openOperations), or null. */
export const interruptedOperation = (projectDir, state) => (state?.known && state.runId !== undefined ? (openOperations(readHistory(projectDir, state), state.runId)[0]?.id ?? null) : null);

/**
 * B10: a backup is restorable only when its metadata is coherent and every file it lists is in it.
 * Returns the list of files to restore; throws BackupError otherwise (nothing has been touched yet).
 * A backup comes with the repository when someone commits it: with `onlyCliPaths` it may name only files
 * the CLI writes (never .git/config or a source file), and its copies are never read through a link.
 */
export const checkBackup = (b, { onlyCliPaths = false } = {}) => {
  const m = b.meta;
  const fail = (code, vars) => {
    throw new BackupError(code, { id: b.id, ...vars }, code === "backupIncomplete" ? `Backup ${b.id} is incomplete: ${vars.file} is missing` : `Backup ${b.id} is incoherent: ${vars.detail}`);
  };
  const safeList = (v) => Array.isArray(v) && v.every((rel) => isSafeRelative(rel));
  for (const k of ["files", "absent", "adopted", "missingBefore"]) {
    if (m[k] !== undefined && !safeList(m[k])) fail("backupIncoherent", { detail: `"${k}" in ${BACKUP_META} is not a list of project paths` });
  }
  if (m.managedFiles !== undefined && m.managedFiles !== null && !safeList(m.managedFiles)) {
    fail("backupIncoherent", { detail: `"managedFiles" in ${BACKUP_META} is not a list of project paths` });
  }
  const files = m.files ?? listFiles(b.path).filter((f) => f !== BACKUP_META);
  const foreign = onlyCliPaths && [files, m.absent, m.adopted, m.managedFiles].flatMap(listOf).find((rel) => !isCliPath(rel));
  if (foreign) fail("backupIncoherent", { detail: `${foreign} is not a file REDEVKIT writes` });
  const absent = new Set(listOf(m.absent));
  for (const rel of files) {
    if (absent.has(rel)) fail("backupIncoherent", { detail: `${rel} is listed both as saved and as absent` });
    let st = null;
    try {
      st = fs.lstatSync(path.join(b.path, ...rel.split("/")));
    } catch {
      // missing: reported below
    }
    if (!st?.isFile()) fail("backupIncomplete", { file: rel });
    if (crossesLink(b.path, path.join(b.path, ...rel.split("/")))) fail("backupIncoherent", { detail: `${rel} is behind a symbolic link` });
  }
  if (files.includes(MANIFEST_REL)) {
    const saved = savedManifest(b);
    if (saved === undefined || !isPlainObject(saved.files)) fail("backupIncoherent", { detail: `the saved ${MANIFEST_REL} is not a readable manifest` });
    if (Array.isArray(m.managedFiles)) {
      const savedFiles = Object.keys(saved.files);
      const listed = new Set(m.managedFiles);
      if (savedFiles.length !== listed.size || !savedFiles.every((f) => listed.has(f))) {
        fail("backupIncoherent", { detail: `"managedFiles" in ${BACKUP_META} does not match the saved ${MANIFEST_REL}` });
      }
    }
    if (typeof m.previousRunId === "string" && saved.lastRunId !== m.previousRunId) {
      fail("backupIncoherent", { detail: `the saved ${MANIFEST_REL} (lastRunId ${saved.lastRunId}) is not the state ${BACKUP_META} records (${m.previousRunId})` });
    }
  }
  return files;
};

/**
 * Decide which backups a rollback restores, newest first (B02).
 * `state` is the current state ({ known, runId }, see manifest.readStateId); without it (library use)
 * the chosen backup is restored as it is.
 * - A backup is restored directly only when it undid the last operation: its `result` is the current
 *   state, or the operation was cut short in it (appliesAt). With no --backup, the newest one that no
 *   rollback has consumed yet is restored ("undo the last operation").
 * - An older backup is reached through the chain: the backup of the last operation, then the backup of
 *   the operation before it, and so on, each one returning to the state the next one left. A missing
 *   link (an operation run with --no-backup) stops the rollback before anything is written. Operations
 *   cut short on the way are undone too.
 * - With no --backup, an operation of an older CLI whose outcome cannot be told (readHistory, "unsure")
 *   stops the rollback: undoing it, or the one before it, is the user's choice.
 * - With an unreadable manifest the chain cannot be checked: only the most recent backup is allowed.
 * - A backup cut short while it was made ("preparing") undoes nothing: its command had changed nothing.
 *   With no --backup it stops the rollback, which would otherwise undo the operation before that one.
 *   One without readable metadata counts as the last operation unless the current state has a later run id.
 */
export const planRollback = ({ projectDir, backupId = null, state = undefined, backups: all = listBackups(projectDir) }) => {
  readHistory(projectDir, state, all);
  const backups = all.filter((b) => b.status !== "preparing");
  const preparing = (b, older = null) =>
    b.meta.damaged
      ? new BackupError("rollbackDamaged", { id: b.id, older }, `The metadata of backup ${b.id} is missing or unreadable`)
      : new BackupError("rollbackPreparing", { id: b.id, older }, `Backup ${b.id} was cut short before its operation changed anything`);
  let target = null;
  if (backupId) {
    target = all.find((b) => b.id === backupId);
    if (!target) {
      // Like a short git SHA: an unambiguous prefix names a backup (ids carry a unique suffix).
      const matches = all.filter((b) => b.id.startsWith(backupId));
      if (matches.length > 1) {
        throw new BackupError("backupAmbiguous", { id: backupId, list: matches.map((b) => b.id).join(", ") }, `Backup id ${backupId} is ambiguous`);
      }
      target = matches[0] ?? null;
    }
    if (!target) {
      // One path segment only, with either separator (B2).
      const dir = isSafeRelative(backupId) && !/[\\/]/.test(backupId) ? path.join(projectDir, ...BACKUP_ROOT.split("/"), backupId) : null;
      if (dir && exists(dir)) throw new BackupError("backupIncoherent", { id: backupId, detail: `${BACKUP_META} is missing or unreadable` }, `Backup ${backupId} is incoherent`);
      throw new BackupError("backupNotFound", { id: backupId }, `Backup not found: ${backupId}`); // localized by rollback (B2)
    }
  }
  if (target?.status === "preparing") throw preparing(target);
  if (!all.length) throw new BackupError("noBackups", {}, "No backups found");
  const cut = all.find((b) => b.status !== "preparing" || !isPreRollback(b));
  if (!backups.length) throw preparing(cut ?? all[0]);
  const newestUpdate = backups.find((b) => !isPreRollback(b)) ?? backups[0];
  if (state === undefined) return { selected: target ?? newestUpdate, chain: [target ?? newestUpdate] };
  if (!state.known) {
    const selected = target ?? newestUpdate;
    if (selected !== newestUpdate && selected !== backups[0]) {
      throw new BackupError("rollbackUnknownState", { v: newestUpdate.id, id: selected.id }, `The current manifest is unreadable: only ${newestUpdate.id} can be restored`);
    }
    // The backup of a first init holds no manifest: restoring it takes the whole installation away, which
    // is not a recovery from a damaged manifest. Only on request.
    if (!target && savedManifest(selected) === null) throw new BackupError("rollbackWouldUninstall", { id: selected.id }, `Backup ${selected.id} is from before the installation`);
    return { selected, chain: [selected] };
  }
  const start = state.runId;
  if (!target) {
    const live = liveBackups(backups);
    const undoes = (b) => !isPreRollback(b) && ["done", "pending"].includes(b.status) && appliesAt(b, start);
    const direct = live.find(undoes);
    const isLast = cut.meta.noMeta ? start === null || start < cut.id : backupLink(cut).previous === start;
    if (cut.status === "preparing" && isLast) throw preparing(cut, direct?.id);
    const unsure = live.find((b) => b.status === "unsure" && appliesAt(b, start));
    if (unsure && (!direct || live.indexOf(unsure) < live.indexOf(direct))) {
      throw new BackupError("rollbackUnsure", { id: unsure.id, next: start === null ? "init" : "update", older: isPreRollback(unsure) ? null : (direct?.id ?? null) }, `Backup ${unsure.id} does not record whether its operation finished`);
    }
    if (!direct) {
      const redo = live.find((b) => isPreRollback(b) && leaves(b, start));
      throw new BackupError("rollbackNothingToUndo", { state: start ?? "-", redo: redo?.id ?? null }, `No backup undoes the last operation (${start ?? "-"})`);
    }
    return { selected: direct, chain: [direct] };
  }
  // A pre-rollback backup written before the state fields existed: only as the newest backup.
  if (backupLink(target).result === undefined && target === backups[0]) return { selected: target, chain: [target] };
  try {
    return { selected: target, chain: withOpenOperations(backups, greedyChain(backups, target, start), start) };
  } catch (err) {
    // B2: the greedy walk takes the first undo at each state and never backtracks, so in a branched
    // history (redo a rollback, then undo again) it can miss a chain that exists. Search them all
    // (breadth-first, shortest chain); with none, the greedy walk's error stands.
    if (!(err instanceof BackupError)) throw err;
    const found = searchChain(backups, target, start);
    if (!found) throw err;
    return { selected: target, chain: withOpenOperations(backups, found, start) };
  }
};

/**
 * The chain plus, before each step, the operations cut short in that state after the step's own; and,
 * after a pre-rollback backup, those of the tries of the same rollback that were cut short right
 * before it: its own copy is of a project they had half restored, theirs is complete.
 */
const withOpenOperations = (backups, chain, start) => {
  const out = [];
  const add = (b) => !chain.includes(b) && !out.includes(b) && out.push(b);
  let cur = start;
  for (const b of chain) {
    const at = backups.indexOf(b);
    for (const o of openOperations(backups, cur)) if (backups.indexOf(o) < at) add(o);
    out.push(b);
    const { previous, result } = backupLink(b);
    cur = previous;
    const cutShort = (x) => x && isPreRollback(x) && x.status === "pending" && backupLink(x).previous === previous && backupLink(x).result === result;
    if (isPreRollback(b)) for (let i = at + 1; cutShort(backups[i]); i += 1) add(backups[i]);
  }
  return out;
};

/** Shortest chain of backups from state `start` to one `target` restores directly, or null. */
const searchChain = (backups, target, start) => {
  const steps = shortestChain(backups.filter((b) => b !== target), start, (id) => appliesAt(target, id));
  return steps && [...steps, target];
};

/** Shortest chain of backups that leads from the state `start` to one where `reached(state)`, or null. */
const shortestChain = (backups, start, reached) => {
  const queue = [{ state: start, path: [] }];
  const seen = new Set([start]);
  while (queue.length) {
    const { state, path: steps } = queue.shift();
    if (reached(state)) return steps;
    const edges = backups.filter((b) => leaves(b, state) && backupLink(b).previous !== undefined);
    // Undo before redo at each state, as the greedy walk prefers.
    for (const b of [...edges.filter((x) => !isPreRollback(x)), ...edges.filter(isPreRollback)]) {
      const next = backupLink(b).previous;
      if (seen.has(next)) continue;
      seen.add(next);
      queue.push({ state: next, path: [...steps, b] });
    }
  }
  return null;
};

/** The chain the greedy walk finds (the behaviour before B2); throws rollbackChainBroken. */
const greedyChain = (backups, target, start) => {
  const chain = [];
  const used = new Set();
  let cur = start;
  for (;;) {
    if (appliesAt(target, cur)) {
      chain.push(target);
      break;
    }
    const at = cur;
    // The rollback of an operation cut short returns to the state it started from: not a step.
    const candidates = backups.filter((b) => b !== target && !used.has(b.id) && leaves(b, at) && backupLink(b).previous !== at);
    // Prefer undoing an operation over redoing a reverted one (pre-rollback backups).
    const next = candidates.find((b) => !isPreRollback(b)) ?? candidates[0];
    const broken = (link) => new BackupError("rollbackChainBroken", { target: target.id, state: start ?? "-", at: link }, `Backup ${target.id} cannot be reached from the current state`);
    if (!next) throw broken(cur ?? "-");
    if (backupLink(next).previous === undefined) throw broken(next.id);
    chain.push(next);
    used.add(next.id);
    cur = backupLink(next).previous;
  }
  return chain;
};

/**
 * Restore a backup (or a chain of backups, newest first, see planRollback): every backup is checked
 * (B10) and every step is planned before anything is written; then the current state is saved
 * (safety backup) and each step removes the files its run created (managed files that were neither
 * in the backup, nor managed before the run, nor adopted by it, and files recorded as absent) and
 * copies the backup files back. A pre-rollback backup records as absent every file its rollback created:
 * nothing else is removed, or a file that the rollback had left alone (kept by uninstall, or made by
 * the user since) would go too. `onlyCliPaths`: see checkBackup.
 */
export const restoreBackup = ({ projectDir, backupId = null, currentManaged = [], dryRun = false, runId = createRunId(), state = undefined, onlyCliPaths = false }) => {
  const { selected, chain } = planRollback({ projectDir, backupId, state });
  const filesOf = new Map(chain.map((b) => [b.id, checkBackup(b, { onlyCliPaths })]));

  // Simulate the steps: which files exist after each one, and which manifest is in place.
  const overlay = new Map();
  const present = (rel) => (overlay.has(rel) ? overlay.get(rel) : exists(resolveInside(projectDir, rel)));
  const touched = new Set([...currentManaged, MANIFEST_REL]);
  const steps = [];
  let managed = currentManaged;
  for (const b of chain) {
    const backupFiles = filesOf.get(b.id);
    const backupSet = new Set(backupFiles);
    // Managed before the run but not in the backup = left untouched by the run: keep it.
    const managedBefore = new Set(listOf(b.meta.managedFiles));
    const absent = listOf(b.meta.absent);
    // Pre-existing files the run adopted unchanged (A12): not created by the run, never removed.
    const adopted = new Set(listOf(b.meta.adopted));
    const created = isPreRollback(b) ? [] : managed.filter((f) => !managedBefore.has(f) && !adopted.has(f));
    const remove = [...new Set([...created, ...absent])].filter(
      (f) => !backupSet.has(f) && isSafeRelative(f) && present(f),
    );
    steps.push({ id: b.id, restore: backupFiles, remove });
    for (const f of [...managed, ...backupFiles, ...absent]) touched.add(f);
    for (const f of remove) overlay.set(f, false);
    for (const f of backupFiles) overlay.set(f, true);
    if (backupSet.has(MANIFEST_REL)) managed = Object.keys(savedManifest(b).files).filter((f) => isSafeRelative(f));
    else if (!present(MANIFEST_REL)) managed = [];
  }
  for (const s of steps) {
    for (const f of s.remove) assertRemovable(projectDir, f);
    for (const f of s.restore) assertWritable(projectDir, f);
  }
  const restore = [...new Set(steps.flatMap((s) => s.restore))];
  const remove = [...new Set(steps.flatMap((s) => s.remove))].filter((f) => overlay.get(f) === false);
  // Missing after the restore is expected for files deleted locally before the undone operation, or
  // already missing now (the restore does not create or remove them); anything else is a defect.
  const missingNow = currentManaged.filter((f) => isSafeRelative(f) && !exists(resolveInside(projectDir, f)));
  const last = chain.at(-1);
  const expectedMissing = Array.isArray(last.meta.missingBefore) ? [...new Set([...chain.flatMap((b) => listOf(b.meta.missingBefore)), ...missingNow])] : null;
  if (dryRun) return { selected, steps, restore, remove, safetyBackupDir: null, expectedMissing };

  const safetyId = `${PRE_ROLLBACK}${runId}`;
  const willWrite = new Set(restore);
  const safetyBackupDir = createBackup({
    projectDir,
    // One that does not exist is recorded as absent only when this rollback is about to create it.
    files: [...touched].filter((f) => willWrite.has(f) || (isSafeRelative(f) && exists(resolveInside(projectDir, f)))),
    runId: safetyId,
    reason: "pre-rollback",
    recordAbsent: true,
    link: { runId: safetyId, previousRunId: state?.known ? state.runId : undefined, resultRunId: backupLink(last).previous },
    missingBefore: missingNow,
    restored: chain.map((b) => b.id),
    allowEmpty: true,
  });
  commitChanges({ projectDir, backupDir: safetyBackupDir }, ({ write, remove: removeFile }) => {
    let manifestChange = null; // the manifest of the last step that has one, written after every file
    const later = (rel, change) => (rel === MANIFEST_REL ? (manifestChange = change) : change());
    for (const s of steps) {
      const b = chain.find((x) => x.id === s.id);
      for (const rel of s.remove) later(rel, () => removeFile(rel));
      for (const rel of s.restore) {
        const saved = path.join(b.path, ...rel.split("/"));
        later(rel, () => write(rel, fs.readFileSync(saved), { mode: fileMode(saved) }));
      }
    }
    manifestChange?.();
  });
  // Of any operation killed before, a rollback included: the lock leaves no other write in flight.
  removeStaleTemps(projectDir, listBackups(projectDir).flatMap((b) => [...listOf(b.meta.files), ...listOf(b.meta.absent)]).filter(isSafeRelative));
  // Up to 1.5.2 the backup did not list the files the operation was about to create (see createBackup).
  const addedStay = chain.some((b) => !b.meta.status && !isPreRollback(b) && b.status !== "done");
  return { selected, steps, restore, remove, safetyBackupDir, expectedMissing, addedStay };
};

/** The config record that operation was going to write in the manifest, or null: which entries are ours. */
export const interruptedConfig = (projectDir, state) => {
  const id = interruptedOperation(projectDir, state);
  const saved = id ? listBackups(projectDir).find((b) => b.id === id)?.meta.config : null;
  return Array.isArray(saved?.claudeAllow) && saved.claudeAllow.every((e) => typeof e === "string") ? saved : null;
};
