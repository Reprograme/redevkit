// redevkit target add|remove <claude|codex>  (§10). AGENTS.md always stays.
import { isYes, t } from "../core/i18n.js";
import { withWriteLock } from "../core/lock.js";
import { packageVersion } from "../core/render.js";
import { ask, isInteractive } from "../core/prompt.js";
import { CliError } from "./init.js";
import { printOutcome } from "./sync-report.js";
import { requireManifest, runSync } from "./update.js";

export const runTarget = async (action, target, opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  if (opts.dryRun) return planTarget(action, target, opts, log, projectDir);
  return withWriteLock(projectDir, `target ${action} ${target}`, () => planTarget(action, target, opts, log, projectDir), { log });
};

/** The last-target rule is checked against the manifest read under the lock (B14). */
const planTarget = async (action, target, opts, log, projectDir) => {
  const manifest = requireManifest(projectDir);
  if (!["claude", "codex"].includes(target)) throw new CliError(t("invalidSingleTarget", { v: target }), 2);
  let targets;
  if (action === "add") {
    if (manifest.targets.includes(target)) {
      log(t("alreadyTarget", { v: target }));
      return { noop: true };
    }
    targets = [...manifest.targets, target].sort();
  } else if (action === "remove") {
    if (!manifest.targets.includes(target)) {
      log(t("notTarget", { v: target }));
      return { noop: true };
    }
    targets = manifest.targets.filter((x) => x !== target);
    if (targets.length === 0) throw new CliError(t("lastTarget"), 2);
  } else {
    throw new CliError(`Unknown action: ${action} (use add or remove)`, 2);
  }
  const addClaude = action === "add" && target === "claude";
  // M5: without --yes, a terminal is asked (with the diff), as init does; without one, nothing is migrated.
  const confirmMigrate = addClaude && !opts.yes && isInteractive()
    ? async (sync) => {
        log(sync.claude.diff);
        return isYes(await ask(t("claudeMigrateAsk")));
      }
    : undefined;
  const r = await runSync(projectDir, manifest, targets, { ...opts, migrateClaude: addClaude ? Boolean(opts.yes) : undefined, confirmMigrate }, log);
  // M5: the same closing lines as update (outcome, managed files still missing).
  if (!r.dryRun) printOutcome(r.sync, { key: r.result.noop ? "upToDate" : "updated", vars: { version: packageVersion() }, out: log });
  return r;
};
