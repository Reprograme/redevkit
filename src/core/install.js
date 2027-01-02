// Shared install/update engine used by init, update and target add/remove.
import fs from "node:fs";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";
import { appendMigratedNotes, hasNotes, importsAgents, isLinkText, isPointer, migratableContent, simpleDiff, upsertAgentsBlock } from "./context-files.js";
import { assertRemovable, assertWritable, exists, readText, readUtf8, removeStaleTemps, resolveInside, USER_FILES } from "./fsutil.js";
import { t } from "./i18n.js";
import { assertLockHeld } from "./lock.js";
import { applyPlan, CHANGED_LOCALLY, commitChanges, CONFLICT_ROOT, createBackup, createPlan, createRunId, interruptedConfig, interruptedOperation, nextManifestConflicts, nextManifestFiles } from "./managed-tree.js";
import { MANIFEST_REL, manifestDataError, newManifest, SCHEMA_VERSION, writeManifest } from "./manifest.js";
import { KIT_ROOT, loadRuntimeEntries, packageVersion, renderAgentsBlock, renderAll, renderClaudePointer } from "./render.js";
import { codexRecords, mergeClaudeSettings, mergeCodexConfig, offeredEntries, unmergeClaudeSettings, unmergeCodexConfig, withCutCodex } from "./runtime-config.js";

export const CONTEXT_FILES = ["AGENTS.md", "CLAUDE.md"];
export const CONFIG_FILES = { claude: ".claude/settings.json", codex: ".codex/config.toml" };

const isLink = (projectDir, rel) => {
  const abs = resolveInside(projectDir, rel);
  return exists(abs) && fs.lstatSync(abs).isSymbolicLink();
};

/** Links are never written through (Y3, Y9): say which file it is and what to do about it (CLI-08). */
const linkRefused = (rel) => Object.assign(new Error(t(rel === "CLAUDE.md" ? "claudeLinkRefused" : "linkRefused", { file: rel })), { exitCode: 1 });

const notUtf8Refused = (rel) => Object.assign(new Error(t("notUtf8", { file: rel })), { exitCode: 1 });

/**
 * Text of a context or config file of the user, or null when there is none. One the CLI cannot write back
 * whole (not UTF-8) is refused or, when the caller gives `damaged`, added to it and decoded leniently:
 * that text only tells whether the file would change, and must never be written.
 */
export const readRel = (projectDir, rel, damaged = null) => {
  const abs = resolveInside(projectDir, rel);
  if (!exists(abs)) return null;
  if (!fs.statSync(abs, { throwIfNoEntry: false })?.isFile()) {
    // A link to nothing, or to a directory (a junction): neither readable nor writable.
    if (isLink(projectDir, rel)) throw linkRefused(rel);
    throw Object.assign(new Error(t("notAFile", { file: rel })), { exitCode: 1 });
  }
  const text = readUtf8(abs);
  if (text !== null) return text;
  if (!damaged) throw notUtf8Refused(rel);
  damaged.add(rel);
  return readText(abs);
};

/** The CLAUDE.md migration writes this file, and AGENTS.md when there is content to bring: refused when not UTF-8. */
export const assertMigratable = ({ damaged, claude }) => {
  if (claude.action !== "migrate") return;
  for (const rel of claude.migrated ? ["CLAUDE.md", "AGENTS.md"] : ["CLAUDE.md"]) if (damaged.has(rel)) throw notUtf8Refused(rel);
};

/** `CLAUDE.md` as a symbolic link to the project's AGENTS.md, a setup Claude Code documents (CLI-08). */
export const claudeLinksToAgents = (projectDir) => {
  if (!isLink(projectDir, "CLAUDE.md")) return false;
  const abs = resolveInside(projectDir, "CLAUDE.md");
  const agents = resolveInside(projectDir, "AGENTS.md");
  try {
    return fs.realpathSync(abs) === fs.realpathSync(agents);
  } catch {
    // AGENTS.md does not exist yet: compare the path the link names
    return path.resolve(path.dirname(abs), fs.readlinkSync(abs)) === agents;
  }
};

export const today = () => new Date().toISOString().slice(0, 10);

/**
 * Managed files the pipeline cannot run without: the `redevkit-*` skill directories (commands,
 * phases and the memory skill, with their references), the audits and the templates. Knowledge
 * skills and personas are optional: a user may delete one on purpose (catalog budget).
 */
export const isPipelineCore = (rel) =>
  /^\.(claude|agents)\/skills\/redevkit-[^/]+\//.test(rel) || rel.startsWith(".redevkit/audits/") || rel.startsWith(".redevkit/templates/");

/** Codex reads AGENTS.override.md instead of the AGENTS.md of the same folder (developers.openai.com/codex/guides/agents-md). */
export const hasCodexOverride = (projectDir) => Boolean(fs.statSync(path.join(projectDir, "AGENTS.override.md"), { throwIfNoEntry: false })?.isFile());

/** What already exists in the project (init reporting). */
export const detectProject = (projectDir) => {
  const found = [];
  // .agent, _agents and _agent are folders Antigravity reads besides .agents; GEMINI.md is its rule file.
  for (const rel of ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude", ".agents", ".agent", "_agents", "_agent", ".codex", "specs", "DESIGN.md"]) {
    if (exists(path.join(projectDir, rel))) found.push(rel);
  }
  const legacy = [];
  for (const rel of ["memory-bank", ".agents/memory", ".specify/memory"]) {
    if (exists(path.join(projectDir, ...rel.split("/")))) legacy.push(rel);
  }
  return { found, legacy };
};

/**
 * Compute everything an install/update would do, without writing.
 * opts: { projectDir, targets, lang, force, restore, kitRoot, version }
 * `restore` re-adds managed files and config entries that are missing locally; `force` implies it.
 */
export const computeSync = ({ projectDir, targets, lang, force = false, restore = false, kitRoot = KIT_ROOT, version = packageVersion(), previousManifest = null }) => {
  const { files: incoming } = renderAll({ targets, lang, version, kitRoot });
  const previous = previousManifest?.files ?? {};
  const offered = previousManifest?.conflicts ?? {};
  const plan = createPlan({ projectDir, incoming, previous, hasManifest: Boolean(previousManifest), force, restore: restore || force, offered });
  const damaged = new Set(); // files of the user that are not UTF-8: refused below when they would be written

  // AGENTS.md block
  const block = renderAgentsBlock({ targets, lang, version, kitRoot });
  const agentsBefore = readRel(projectDir, "AGENTS.md", damaged);
  let agentsAfter;
  try {
    agentsAfter = upsertAgentsBlock(agentsBefore, block, lang);
  } catch {
    // M8: same localized message as uninstall; nothing has been written yet.
    throw Object.assign(new Error(t("agentsMalformed")), { exitCode: 1 });
  }
  // Same content with other line endings (autocrlf checkout, mixed file): leave the file as it is.
  if (agentsBefore !== null && agentsAfter.replace(/\r\n/g, "\n") === agentsBefore.replace(/\r\n/g, "\n")) agentsAfter = agentsBefore;

  // CLAUDE.md pointer and migration (D40)
  let claude = { action: "none" };
  if (targets.includes("claude") && !claudeLinksToAgents(projectDir)) {
    const pointer = renderClaudePointer({ lang, kitRoot });
    const pointers = ["pt-BR", "en"].map((l) => renderClaudePointer({ lang: l, kitRoot }));
    const before = readRel(projectDir, "CLAUDE.md", damaged);
    if (before === null) claude = { action: "create", after: pointer };
    else if (isPointer(before, [pointer])) claude = { action: "none" };
    // Writing it would commit a link whose target is the text of the pointer.
    else if (isLinkText(before)) claude = { action: "linkText" };
    // Our pointer in the other language (init --lang): rewritten in the new one (review 6, B3).
    else if (isPointer(before, pointers)) claude = { action: "relang", before, after: pointer };
    else {
      claude = { action: "migrate", before, after: pointer, migrated: "", diff: simpleDiff(before, pointer), imports: importsAgents(before) };
      try {
        claude.migrated = migratableContent(before);
      } catch {
        claude.malformed = true; // stops the migration only: update never migrates (A15)
      }
    }
  }

  // Runtime config (D51)
  const entries = loadRuntimeEntries(kitRoot);
  const config = {};
  // An entry the user removed stays out (CLI-04), except in a target that is being added (again).
  const restoreEntries = (target) => restore || force || !previousManifest?.targets?.includes(target);
  const codexKeys = codexRecords(previousManifest?.config?.codexKeys);
  const seen = offeredEntries(previousManifest?.config);
  // An operation cut short may have written its entries without recording them in the manifest.
  const cut = interruptedConfig(projectDir, { known: true, runId: previousManifest ? previousManifest.lastRunId : null });
  if (targets.includes("claude")) {
    const before = readRel(projectDir, CONFIG_FILES.claude, damaged);
    const managed = [...new Set([...(previousManifest?.config?.claudeAllow ?? []), ...(cut?.claudeAllow ?? [])])];
    config.claude = { before, ...mergeClaudeSettings(before, entries.claudeAllow, { managed, offered: seen.claude, restore: restoreEntries("claude") }) };
    if (before !== null && cut?.claudeSettingsCreated === true) config.claude.createdByCut = true;
  }
  if (targets.includes("codex")) {
    const before = readRel(projectDir, CONFIG_FILES.codex, damaged);
    config.codex = { before, ...mergeCodexConfig(before, entries.codexEntries, { managed: withCutCodex(before, codexKeys, codexRecords(cut?.codexKeys)), offered: seen.codex, restore: restoreEntries("codex") }) };
  }
  // Targets being removed: unmerge their config.
  const removedTargets = (previousManifest?.targets ?? []).filter((t) => !targets.includes(t));
  const unconfig = {};
  if (removedTargets.includes("claude")) {
    const before = readRel(projectDir, CONFIG_FILES.claude, damaged);
    unconfig.claude = { before, ...unmergeClaudeSettings(before, previousManifest.config?.claudeAllow ?? [], { deleteIfEmpty: Boolean(previousManifest.config?.claudeSettingsCreated) }) };
  }
  if (removedTargets.includes("codex")) {
    const before = readRel(projectDir, CONFIG_FILES.codex, damaged);
    unconfig.codex = { before, ...unmergeCodexConfig(before, codexKeys) };
  }

  // One whose entries cannot be read is refused too: the reason is the encoding, not "invalid JSON".
  if (damaged.has("AGENTS.md") && agentsAfter !== agentsBefore) throw notUtf8Refused("AGENTS.md");
  for (const [target, rel] of Object.entries(CONFIG_FILES)) {
    const [c, u] = [config[target], unconfig[target]];
    if (damaged.has(rel) && ((c && (!c.ok || c.changed)) || (u && (!u.ok || u.text !== undefined)))) throw notUtf8Refused(rel);
  }

  return { incoming, plan, block, agentsBefore, agentsAfter, claude, config, unconfig, removedTargets, version, targets, lang, damaged, cut: Boolean(cut), codexOverride: targets.includes("codex") && hasCodexOverride(projectDir) };
};

/** Summary counts for messages. */
export const summarize = (plan) => ({
  add: plan.actions.filter((a) => a.type === "add").length,
  update: plan.actions.filter((a) => a.type === "update").length,
  del: plan.actions.filter((a) => a.type === "delete").length,
  same: plan.unchanged.length,
  conf: plan.conflicts.length,
  keep: plan.preserved.length,
});

/**
 * True when applying would not change any file (idempotent re-runs write nothing). Only what this
 * call applies counts: a CLAUDE.md migration that is not going to run (update never migrates, A15)
 * is not a change.
 */
export const isNoop = (sync, previousManifest, { migrateClaude = false } = {}) => {
  if (!previousManifest) return false;
  if (sync.plan.actions.length || sync.plan.conflicts.some((c) => !c.openSince)) return false; // an open conflict brings nothing new
  if (!isDeepStrictEqual(nextManifestConflicts(sync.plan), previousManifest.conflicts ?? {})) return false;
  if (sync.agentsAfter !== sync.agentsBefore) return false;
  if (sync.claude.action === "create" || sync.claude.action === "relang" || (sync.claude.action === "migrate" && migrateClaude)) return false;
  if (Object.values(sync.config).some((c) => c && c.ok && c.changed)) return false;
  // The entries offered are recorded even when none had to be written: removed later, they stay out.
  if (Object.entries(sync.config).some(([target, c]) => c.ok && !isDeepStrictEqual(c.offered, previousManifest.config?.[`${target}Offered`]))) return false;
  // An operation cut short wrote entries that the manifest does not list yet.
  if (sync.cut && Object.entries(sync.config).some(([target, c]) => c.ok && !isDeepStrictEqual(c.owned, previousManifest.config?.[target === "claude" ? "claudeAllow" : "codexKeys"]))) return false;
  if (Object.keys(sync.unconfig).length) return false;
  if (previousManifest.version !== sync.version || previousManifest.lang !== sync.lang) return false;
  if ([...previousManifest.targets].sort().join() !== [...sync.targets].sort().join()) return false;
  const next = nextManifestFiles(sync.plan, previousManifest.files);
  const prev = previousManifest.files;
  return Object.keys(next).length === Object.keys(prev).length && Object.entries(next).every(([k, v]) => prev[k] === v);
};

/**
 * Apply a computed sync.
 * opts.migrateClaude: boolean decision for the CLAUDE.md migration.
 * Returns a report with backupDir, messages and the new manifest.
 *
 * Validate before writing (B19): every content (AGENTS.md, CLAUDE.md, config merges), the next
 * manifest and every target path are prepared and checked first; only then the backup is taken and
 * the files are written. A write that still fails (a file in use, a full disk) undoes the ones already
 * made; when the process is killed halfway, `rollback` restores the backup (CLI-01, commitChanges).
 */
export const applySync = (sync, { projectDir, previousManifest = null, migrateClaude = false, backup = true, runId = createRunId() }) => {
  const { plan, incoming } = sync;
  const messages = [];

  // A manifest object that did not come through loadManifest is checked too.
  if (previousManifest) {
    const error = manifestDataError(previousManifest);
    if (error) throw new Error(`Invalid manifest: ${error}`);
  }
  if (isNoop(sync, previousManifest, { migrateClaude })) return { backupDir: null, conflictCopies: [], messages, manifest: previousManifest, noop: true };

  // 1. Prepare. `ops` are the writes and removals after the managed files, in order.
  const ops = [];
  const write = (rel, data) => ops.push({ type: "write", rel, data });
  const remove = (rel) => ops.push({ type: "remove", rel });

  // AGENTS.md block (+ CLAUDE.md migration).
  let agentsText = sync.agentsAfter;
  let migratedMessage = null;
  if (sync.claude.action === "migrate") {
    if (migrateClaude) {
      assertMigratable(sync);
      if (sync.claude.malformed) throw Object.assign(new Error(t("claudeMalformed")), { exitCode: 1 });
      // Content AGENTS.md already has (CLAUDE.md was a copy of it) is not appended twice.
      const { migrated } = sync.claude;
      if (migrated && !hasNotes(agentsText, migrated)) agentsText = appendMigratedNotes(agentsText, migrated, sync.lang, today());
      migratedMessage = { key: "claudeMigrated", vars: { v: "-" } };
      messages.push(migratedMessage);
    } else {
      messages.push({ key: sync.claude.imports ? "claudeImportKept" : "claudeMigrateSkipped" });
    }
  } else if (sync.claude.action === "linkText") messages.push({ key: "claudeLinkText", level: "warn" });
  // AGENTS.md first: cut between the two, a repeat still finds in CLAUDE.md the notes to migrate.
  if (agentsText !== sync.agentsBefore) write("AGENTS.md", agentsText);
  if (["create", "relang"].includes(sync.claude.action) || (sync.claude.action === "migrate" && migrateClaude)) write("CLAUDE.md", sync.claude.after);

  // Runtime config.
  const config = { ...(previousManifest?.config ?? {}) };
  if (sync.config.claude) {
    const c = sync.config.claude;
    if (!c.ok) messages.push({ key: "configInvalid", vars: { file: CONFIG_FILES.claude, err: c.error }, level: "warn" });
    else {
      if (c.changed) write(CONFIG_FILES.claude, c.text);
      config.claudeAllow = c.owned;
      config.claudeOffered = c.offered;
      if (c.created || c.createdByCut) config.claudeSettingsCreated = true;
    }
  }
  if (sync.config.codex) {
    const c = sync.config.codex;
    if (!c.ok) messages.push({ key: "configInvalid", vars: { file: CONFIG_FILES.codex, err: c.error }, level: "warn" });
    else {
      if (c.changed) write(CONFIG_FILES.codex, c.text);
      config.codexKeys = c.owned;
      config.codexOffered = c.offered;
      for (const k of c.kept) messages.push({ key: "configKept", vars: { file: CONFIG_FILES.codex, key: `${k.table}.${k.key}`, val: JSON.stringify(k.userValue) } });
      for (const k of c.skipped ?? []) messages.push({ key: "configSkipped", vars: { file: CONFIG_FILES.codex, key: `${k.table}.${k.key}`, table: k.table, val: k.value }, level: "warn" });
    }
  }
  if (sync.unconfig.claude && !sync.unconfig.claude.ok) {
    // M6: the entries stay in the file, and in the manifest, so uninstall can still remove them.
    messages.push({ key: "configInvalid", vars: { file: CONFIG_FILES.claude, err: sync.unconfig.claude.error }, level: "warn" });
  } else if (sync.unconfig.claude) {
    // text is undefined when nothing of ours is in the file (or there is no file): leave it alone,
    // but the target is gone, so its entries leave the manifest either way (M6).
    if (sync.unconfig.claude.text === null) remove(CONFIG_FILES.claude);
    else if (sync.unconfig.claude.text !== undefined) write(CONFIG_FILES.claude, sync.unconfig.claude.text);
    delete config.claudeAllow;
    delete config.claudeOffered;
    delete config.claudeSettingsCreated;
  }
  if (sync.unconfig.codex?.ok) {
    // text is undefined when nothing of ours is in the file (or there is no file): leave it alone (A16).
    if (sync.unconfig.codex.text === null) remove(CONFIG_FILES.codex);
    else if (sync.unconfig.codex.text !== undefined) write(CONFIG_FILES.codex, sync.unconfig.codex.text);
    delete config.codexKeys;
    delete config.codexOffered;
  }

  // Next manifest.
  const base = { ...(previousManifest ?? newManifest({ version: sync.version, targets: sync.targets, lang: sync.lang, runId })) };
  delete base.context; // written up to 1.5.2, read by nothing
  delete base.conflicts;
  const conflicts = nextManifestConflicts(plan, runId);
  const manifest = {
    ...base,
    version: sync.version,
    targets: sync.targets,
    lang: sync.lang,
    updatedAt: new Date().toISOString(),
    lastRunId: runId,
    files: nextManifestFiles(plan, previousManifest?.files ?? {}),
    ...(Object.keys(conflicts).length ? { conflicts } : {}),
    config,
  };
  const manifestError = manifestDataError({ ...manifest, schemaVersion: SCHEMA_VERSION });
  if (manifestError) throw new Error(`Refusing to write an invalid manifest: ${manifestError}`);

  // Every path is checked before the first write (links, directories in the way).
  for (const a of plan.actions) {
    if (a.type === "delete") assertRemovable(projectDir, a.file);
    else assertWritable(projectDir, a.file);
  }
  for (const c of plan.conflicts) if (c.incomingHash && incoming.has(c.file)) assertWritable(projectDir, `${CONFLICT_ROOT}/${runId}/${c.file}`);
  for (const op of ops) {
    if (op.type === "write" && isLink(projectDir, op.rel)) throw linkRefused(op.rel);
    if (op.type === "write") assertWritable(projectDir, op.rel);
    else assertRemovable(projectDir, op.rel);
  }
  assertWritable(projectDir, MANIFEST_REL);
  assertLockHeld(projectDir); // CLI-18: an answer may have taken long enough to lose the lock

  // 2. Backup everything we may modify or delete.
  // A file the run adds is listed although it does not exist yet: it is recorded as absent, so a
  // rollback removes it, even when the run is cut short and never lists it in the manifest.
  const touched = [...plan.actions.map((a) => a.file), "AGENTS.md", MANIFEST_REL];
  if (sync.claude.action === "migrate" && migrateClaude) touched.push("CLAUDE.md");
  if (sync.claude.action === "create") touched.push("CLAUDE.md"); // recorded as absent: a rollback removes it
  if (sync.claude.action === "relang") touched.push("CLAUDE.md");
  if (sync.config.claude?.ok && sync.config.claude.changed) touched.push(CONFIG_FILES.claude);
  if (sync.config.codex?.ok && sync.config.codex.changed) touched.push(CONFIG_FILES.codex);
  if (sync.unconfig.claude) touched.push(CONFIG_FILES.claude);
  if (sync.unconfig.codex) touched.push(CONFIG_FILES.codex);
  // A forced overwrite of a user's file is always backed up, even on a first init (no manifest, no AGENTS.md).
  const forcedOverwrite = plan.actions.some((a) => String(a.reason ?? "").startsWith("forced"));
  // So is a user's own settings.json / config.toml that the config merge rewrites.
  const userConfigChanged = Object.values(sync.config).some((c) => c?.ok && c.changed && c.before !== null && c.before !== undefined);
  // After an operation cut short, this run needs a backup too: without it, `rollback` could not go
  // back to that point and then undo the interrupted operation.
  const previousRunId = previousManifest ? previousManifest.lastRunId : null;
  const interrupted = Boolean(interruptedOperation(projectDir, { known: true, runId: previousRunId }));
  const needsBackup =
    interrupted ||
    (touched.some((rel) => exists(resolveInside(projectDir, rel))) &&
      (previousManifest || sync.claude.action === "migrate" || sync.agentsBefore !== null || forcedOverwrite || userConfigChanged));
  const previousFiles = previousManifest ? Object.keys(previousManifest.files) : [];
  const backupDir = backup && needsBackup
    ? createBackup({
        projectDir,
        files: touched,
        runId,
        reason: previousManifest ? "update" : "init",
        version: sync.version,
        manifestFiles: previousFiles,
        recordAbsent: true,
        // A12: files that already existed with the managed content and become managed now. The run
        // did not create them, so a rollback must leave them in place. The same goes for a file of
        // the user whose conflict was settled by a merge.
        adopted: [...plan.unchanged, ...plan.preserved.filter((p) => p.reason === CHANGED_LOCALLY).map((p) => p.file)].filter((f) => !previousManifest?.files?.[f]),
        // B02: the state this backup returns to and the state the run leaves.
        link: { runId, previousRunId, resultRunId: runId },
        missingBefore: previousFiles.filter((f) => !exists(resolveInside(projectDir, f))),
        allowEmpty: interrupted,
        config,
      })
    : null;
  if (migratedMessage) migratedMessage.vars.v = backupDir ? path.relative(projectDir, backupDir) : "-";

  // 3. Write: managed files, then context and config files, then the manifest.
  const conflictCopies = commitChanges({ projectDir, backupDir }, (change) => {
    const copies = applyPlan({ projectDir, plan, incoming, runId, ...change }).conflictCopies;
    for (const op of ops) {
      if (op.type === "write") change.write(op.rel, op.data);
      else change.remove(op.rel);
    }
    writeManifest(manifest, change.write);
    return copies;
  });
  // Of an operation killed before, which may have left no backup for `rollback` to clean from.
  removeStaleTemps(projectDir, [...incoming.keys(), ...previousFiles, ...USER_FILES, MANIFEST_REL]);
  return { backupDir, conflictCopies, messages, manifest };
};
