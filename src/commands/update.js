// redevkit update  (§10): three-way merge of managed files; never touches memory, specs or DESIGN.md.
import path from "node:path";
import { applySync, computeSync } from "../core/install.js";
import { setLang, t } from "../core/i18n.js";
import { assertWritable, writeInside } from "../core/fsutil.js";
import { withWriteLock } from "../core/lock.js";
import { createRunId } from "../core/managed-tree.js";
import { loadManifest } from "../core/manifest.js";
import { packageVersion } from "../core/render.js";
import { versionRelation } from "../core/semver.js";
import { CliError } from "./init.js";
import { printConfigPreview, printMessages, printMissing, printOutcome, printPlan, writeConflictReport } from "./sync-report.js";

export const requireManifest = (projectDir) => {
  const { manifest, error } = loadManifest(projectDir);
  if (error) throw new CliError(t("manifestError", { v: error }), 1);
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

/**
 * Project-relative path of --conflict-report, checked before anything is written and in --dry-run too
 * (M4): outside the project (or on another drive) is a usage error; "..report.json" is a valid name.
 */
const conflictReportRel = (projectDir, file) => {
  const abs = path.resolve(projectDir, file);
  const rel = path.relative(path.resolve(projectDir), abs);
  if (!rel || rel === ".." || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel)) throw new CliError("--conflict-report must be inside the project", 2);
  const posix = rel.split(path.sep).join("/");
  assertWritable(projectDir, posix);
  return posix;
};

/**
 * Shared by update and target add/remove. `opts.confirmMigrate(sync)`, when given, decides the
 * CLAUDE.md migration after the plan is shown (target add claude in a terminal, M5).
 */
export const runSync = async (projectDir, manifest, targets, opts, log) => {
  assertNoDowngrade(manifest, opts);
  const reportRel = opts.conflictReport ? conflictReportRel(projectDir, opts.conflictReport) : null;
  const sync = computeSync({ projectDir, targets, lang: manifest.lang, restore: Boolean(opts.restore), previousManifest: manifest });
  printPlan(sync, { verbose: Boolean(opts.verbose), out: log });
  printConfigPreview(sync, { out: log });
  const runId = createRunId();
  const report = reportRel ? writeConflictReport(projectDir, reportRel, sync, runId) : null;
  if (opts.dryRun) {
    if (opts.migrateClaude !== undefined && sync.claude.action === "migrate") log(sync.claude.diff); // M5, as init --dry-run
    if (report) log(`conflict report (not written, --dry-run): ${report.path}`);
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
    log(`conflict report: ${report.path}`);
  }
  const messages = result.messages
    .filter((m) => opts.migrateClaude !== undefined || m.key !== "claudeMigrateSkipped")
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
