// redevkit update  (§10): three-way merge of managed files; never touches memory, specs or DESIGN.md.
import path from "node:path";
import { applySync, assertMigratable, computeSync } from "../core/install.js";
import { setLang, t } from "../core/i18n.js";
import { assertWritable, exists, readText, USER_FILES, writeInside } from "../core/fsutil.js";
import { withWriteLock } from "../core/lock.js";
import { createRunId } from "../core/managed-tree.js";
import { loadManifest } from "../core/manifest.js";
import { packageVersion } from "../core/render.js";
import { versionRelation } from "../core/semver.js";
import { CliError, refuseEmpty } from "./init.js";
import { printConfigPreview, printMessages, printMissing, printOutcome, printPlan, writeConflictReport } from "./sync-report.js";

export const requireManifest = (projectDir) => {
  const { manifest, error } = loadManifest(projectDir);
  if (error) throw new CliError(t("manifestError", { v: error, recover: t("manifestRecover") }), 1);
  if (!manifest) throw new CliError(t("notInstalled"), 1);
  setLang(manifest.lang);
  return manifest;
};

/**
 * A14: never rewrite an installation made by a newer CLI (that would be a silent downgrade) unless
 * the user asks for it with --allow-downgrade. Used by init, update and target add/remove.
 */
export const assertNoDowngrade = (manifest, opts = {}) => {
  const cli = packageVersion();
  if (!opts.allowDowngrade && versionRelation(manifest.version, cli) === "newer") {
    throw new CliError(t("downgradeRefused", { installed: manifest.version, cli }), 1);
  }
};

/** True for a file written by an earlier --conflict-report (the only existing file one may replace). */
const isConflictReport = (abs) => {
  try {
    const r = JSON.parse(readText(abs));
    return typeof r.runId === "string" && [r.actions, r.conflicts, r.preserved].every(Array.isArray) && typeof r.summary === "object";
  } catch {
    return false;
  }
};

/**
 * Project-relative path of --conflict-report, checked before anything is written and in --dry-run too
 * (M4): outside the project (or on another drive) is a usage error; "..report.json" is a valid name.
 * So is a path of the kit or of the user (CLI-16): .redevkit/, a managed, context or config file, or
 * any existing file that is not an earlier report. Names are compared without case (Windows, macOS).
 */
const conflictReportRel = (projectDir, file, managed) => {
  const abs = path.resolve(projectDir, file);
  const rel = path.relative(path.resolve(projectDir), abs);
  if (!rel || rel === ".." || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel)) throw new CliError(t("conflictReportOutside"), 2);
  const posix = rel.split(path.sep).join("/");
  const reserved = new Set([...managed, ...USER_FILES].map((f) => f.toLowerCase()));
  const name = posix.toLowerCase();
  if (name === ".redevkit" || name.startsWith(".redevkit/") || reserved.has(name)) throw new CliError(t("conflictReportRefused", { v: posix }), 2);
  assertWritable(projectDir, posix);
  if (exists(abs) && !isConflictReport(abs)) throw new CliError(t("conflictReportRefused", { v: posix }), 2);
  return posix;
};

/**
 * Shared by update and target add/remove. `opts.confirmMigrate(sync)`, when given, decides the
 * CLAUDE.md migration after the plan is shown (target add claude in a terminal, M5).
 */
export const runSync = async (projectDir, manifest, targets, opts, log) => {
  assertNoDowngrade(manifest, opts);
  refuseEmpty({ "--conflict-report": opts.conflictReport });
  const sync = computeSync({ projectDir, targets, lang: manifest.lang, restore: Boolean(opts.restore), previousManifest: manifest });
  if (opts.migrateClaude) assertMigratable(sync);
  const reportRel = opts.conflictReport ? conflictReportRel(projectDir, opts.conflictReport, [...Object.keys(manifest.files), ...sync.incoming.keys()]) : null;
  const runId = createRunId();
  printPlan(sync, { verbose: Boolean(opts.verbose), out: log, runId, dryRun: Boolean(opts.dryRun) });
  printConfigPreview(sync, { out: log });
  // Not in the plan's counts, which are of the managed files: a context file that was deleted comes back.
  if (sync.agentsBefore === null) log(t(opts.dryRun ? "contextWouldReturn" : "contextReturns", { file: "AGENTS.md" }));
  if (sync.claude.action === "create" && manifest.targets.includes("claude")) log(t(opts.dryRun ? "contextWouldReturn" : "contextReturns", { file: "CLAUDE.md" }));
  // `update` never migrates CLAUDE.md, and nobody is asked: say that Claude Code does not see the rules, and how to fix it.
  if (opts.migrateClaude === undefined && sync.claude.action === "migrate" && !sync.claude.imports) log(`! ${t("claudeNotImporting")}`);
  const report = reportRel ? writeConflictReport(projectDir, reportRel, sync, runId) : null;
  if (opts.dryRun) {
    if (opts.migrateClaude !== undefined && sync.claude.action === "migrate") log(sync.claude.diff); // M5, as init --dry-run
    if (report) log(t("conflictReportDry", { v: report.path }));
    printMissing(sync, { out: log });
    log(t("dryRun"));
    return { dryRun: true, sync };
  }
  let migrateClaude = Boolean(opts.migrateClaude);
  if (!migrateClaude && opts.confirmMigrate && sync.claude.action === "migrate") migrateClaude = await opts.confirmMigrate(sync);
  // update never migrates CLAUDE.md; init and `target add claude` (--yes, or a yes in a terminal) do (D40).
  const result = applySync(sync, { projectDir, previousManifest: manifest, migrateClaude, backup: opts.backup !== false, runId });
  // Written after the run: an update refused by the preflight leaves no report behind (M4).
  if (report) {
    writeInside(projectDir, reportRel, report.text);
    log(t("conflictReportAt", { v: report.path }));
  }
  const messages = result.messages
    .filter((m) => opts.migrateClaude !== undefined || !["claudeMigrateSkipped", "claudeImportKept"].includes(m.key))
    // Nobody was asked (no terminal, no --yes): say how to migrate instead of "declined" (M5).
    .map((m) => (m.key === "claudeMigrateSkipped" && !opts.confirmMigrate && !opts.migrateClaude ? { ...m, key: "claudeMigrateNeedsYes" } : m));
  printMessages(messages, { out: log });
  if (result.backupDir) log(t("backupAt", { v: path.relative(projectDir, result.backupDir) }));
  return { dryRun: false, sync, result };
};

export const runUpdate = async (opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  const run = async () => {
    // Read after taking the lock (B14): another operation may have just changed the installation.
    const manifest = requireManifest(projectDir);
    const r = await runSync(projectDir, manifest, manifest.targets, opts, log);
    if (!r.dryRun) printOutcome(r.sync, { key: r.result.noop ? "upToDate" : "updated", vars: { version: packageVersion() }, out: log });
    return r;
  };
  return opts.dryRun ? run() : withWriteLock(projectDir, "update", run, { log });
};
