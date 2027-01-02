// Shared console reporting for init / update / target.
import path from "node:path";
import { CONFIG_FILES, summarize } from "../core/install.js";
import { CONFLICT_ROOT, missingAfterPlan } from "../core/managed-tree.js";
import { reasonText, t } from "../core/i18n.js";
import { loadRuntimeEntries } from "../core/render.js";
import { antigravityRules } from "../core/runtime-config.js";

/** The permission rules of Antigravity for this system. Its settings are global: nothing is written (D51). */
export const antigravityPermissions = (platform) => antigravityRules(loadRuntimeEntries().claudeAllow, { platform });

/** Where the rules go, and the rules as JSON ready to paste. */
export const printAntigravityRules = ({ out = console.log, platform = process.platform } = {}) => {
  out(t("antigravityRules"));
  if (platform !== "win32") out(t("antigravityRulesPosix"));
  out(JSON.stringify({ permissions: { allow: antigravityPermissions(platform) } }, null, 2));
};

/** `runId` is the id the run will use: the conflict copies go to its directory (with `dryRun`, would go). */
export const printPlan = (sync, { verbose = false, out = console.log, runId, dryRun = false } = {}) => {
  out(t("planSummary", summarize(sync.plan)));
  if (verbose) for (const a of sync.plan.actions) out(`  ${a.type.padEnd(6)} ${a.file}`);
  const { conflicts } = sync.plan;
  const list = (header, items) => {
    if (!items.length) return;
    out(header);
    for (const c of items) out(`  ! ${c.file} (${reasonText(c.reason)})`);
  };
  const open = conflicts.filter((c) => c.openSince);
  const dirs = [...new Set(open.map((c) => `${CONFLICT_ROOT}/${c.openSince}/`))].join(", ");
  list(t(dryRun ? "conflictsDryRun" : "conflictsHeader", { dir: `${CONFLICT_ROOT}/${dryRun ? "<id>" : runId}/` }), conflicts.filter((c) => c.incomingHash && !c.openSince));
  list(t("conflictsOpen", { dir: dirs }), open);
  list(t("conflictsUnmanaged"), conflicts.filter((c) => !c.incomingHash)); // no new version to compare with
  const { preserved } = sync.plan;
  if (preserved.length) {
    out(t("preservedHeader"));
    for (const p of preserved) out(`  = ${p.file} (${reasonText(p.reason)})`);
  }
  for (const file of sync.damaged) out(`! ${t("notUtf8Kept", { file })}`);
};

/** Messages printConfigPreview already showed before the run: printed once, not again after it (H13). */
export const PREVIEWED = new Set(["configInvalid", "configKept", "configSkipped"]);

export const printMessages = (messages, { out = console.log } = {}) => {
  for (const m of messages.filter((x) => !PREVIEWED.has(x.key))) out(`${m.level === "warn" ? "! " : ""}${t(m.key, m.vars)}`);
};

/** Managed files that stay missing after this run: how many, and the command that restores them. */
export const printMissing = (sync, { out = console.log } = {}) => {
  const n = missingAfterPlan(sync.plan).length;
  if (n) out(t("missingManaged", { n }));
  return n;
};

/** Configuration files whose step was aborted: what they hold was not compared with this version. */
const failedConfig = (sync) => Object.entries({ ...sync.unconfig, ...sync.config }).filter(([, c]) => c && !c.ok).map(([target]) => CONFIG_FILES[target]);

/**
 * Final line of init/update. With managed files missing, never "nothing to do / already matches":
 * the installation is incomplete, so say how many files are missing and how to restore them.
 */
export const printOutcome = (sync, { key, vars = {}, out = console.log } = {}) => {
  const n = missingAfterPlan(sync.plan).length;
  if (key === "upToDate" && n) out(t("missingNoop", { ...vars, n }));
  else if (key === "upToDate" && failedConfig(sync).length) out(t("upToDateButConfig", { ...vars, files: failedConfig(sync).join(", ") }));
  else {
    out(t(key, vars));
    if (n) out(t("missingManaged", { n }));
  }
  return n;
};

export const printConfigPreview = (sync, { out = console.log } = {}) => {
  for (const [target, c] of Object.entries(sync.config)) {
    if (!c) continue;
    const file = target === "claude" ? ".claude/settings.json" : ".codex/config.toml";
    if (!c.ok) out(`! ${t("configInvalid", { file, err: c.error })}`);
    else {
      const [add, change, del] = [c.added.length, c.updated?.length ?? 0, c.retired?.length ?? 0];
      const counts = [add || (c.created && !del) ? `+${add}` : "", change ? `~${change}` : "", del ? `-${del}` : ""].filter(Boolean);
      if (counts.length) out(`  config ${file}: ${counts.join(" ")}`);
      else if (c.before === null && !c.changed) out(`! ${t("configMissing", { file })}`);
    }
    if (c.held?.length) out(`! ${t("configHeld", { file, n: c.held.length })}`);
    for (const k of c.kept ?? []) out(`  ${t("configKept", { file, key: `${k.table}.${k.key}`, val: JSON.stringify(k.userValue) })}`);
    for (const k of c.skipped ?? []) out(`! ${t("configSkipped", { file, key: `${k.table}.${k.key}`, table: k.table, val: k.value })}`);
  }
  if (sync.codexOverride) out(t("codexOverride"));
  // Targets being removed (M6): what leaves their config file.
  for (const [target, c] of Object.entries(sync.unconfig ?? {})) {
    if (!c) continue;
    const file = target === "claude" ? ".claude/settings.json" : ".codex/config.toml";
    const n = Array.isArray(c.removed) ? c.removed.length : c.removed ?? 0;
    if (!c.ok) out(`! ${t("configInvalid", { file, err: c.error })}`);
    else if (c.text === null) out(`  config ${file}: -${n} (${t("configFileRemoved")})`);
    else if (c.text !== undefined) out(`  config ${file}: -${n}`);
    for (const k of c.kept ?? []) out(`  ${t("configKept", { file, key: `${k.table}.${k.key}`, val: JSON.stringify(k.userValue) })}`);
  }
};

export const writeConflictReport = (projectDir, file, sync, runId) => {
  const report = {
    runId,
    createdAt: new Date().toISOString(),
    summary: summarize(sync.plan),
    actions: sync.plan.actions,
    conflicts: sync.plan.conflicts,
    preserved: sync.plan.preserved,
  };
  return { path: path.resolve(projectDir, file), text: `${JSON.stringify(report, null, 2)}\n` };
};
