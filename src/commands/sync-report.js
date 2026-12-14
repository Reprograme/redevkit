// Shared console reporting for init / update / target.
import path from "node:path";
import { summarize } from "../core/install.js";
import { CONFLICT_ROOT, missingAfterPlan } from "../core/managed-tree.js";
import { t } from "../core/i18n.js";

export const printPlan = (sync, { verbose = false, out = console.log } = {}) => {
  out(t("planSummary", summarize(sync.plan)));
  if (verbose) for (const a of sync.plan.actions) out(`  ${a.type.padEnd(6)} ${a.file}`);
  if (sync.plan.conflicts.length) {
    out(t("conflictsHeader", { dir: `${CONFLICT_ROOT}/<run>/` }));
    for (const c of sync.plan.conflicts) out(`  ! ${c.file} (${c.reason})`);
  }
  const notable = sync.plan.preserved.filter((p) => p.reason !== "user-owned file");
  if (notable.length) {
    out(t("preservedHeader"));
    for (const p of notable) out(`  = ${p.file} (${p.reason})`);
  }
};

/**
 * Messages printConfigPreview already showed before the run: printed once, not again after it.
 * configAdded is the "config <file>: +N" preview line (H13: it was printed twice).
 */
export const PREVIEWED = new Set(["configAdded", "configInvalid", "configKept", "configSkipped"]);

export const printMessages = (messages, { out = console.log } = {}) => {
  for (const m of messages.filter((x) => !PREVIEWED.has(x.key))) out(`${m.level === "warn" ? "! " : ""}${t(m.key, m.vars)}`);
};

/** Managed files that stay missing after this run: how many, and the command that restores them. */
export const printMissing = (sync, { out = console.log } = {}) => {
  const n = missingAfterPlan(sync.plan).length;
  if (n) out(t("missingManaged", { n }));
  return n;
};

/**
 * Final line of init/update. With managed files missing, never "nothing to do / already matches":
 * the installation is incomplete, so say how many files are missing and how to restore them.
 */
export const printOutcome = (sync, { key, vars = {}, out = console.log } = {}) => {
  const n = missingAfterPlan(sync.plan).length;
  if (key === "upToDate" && n) out(t("missingNoop", { ...vars, n }));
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
    else if (c.changed) out(`  config ${file}: +${c.added.length}`);
    for (const k of c.kept ?? []) out(`  ${t("configKept", { file, key: `${k.table}.${k.key}`, val: JSON.stringify(k.userValue) })}`);
    for (const k of c.skipped ?? []) out(`! ${t("configSkipped", { file, key: `${k.table}.${k.key}`, table: k.table, val: k.value })}`);
  }
  // Targets being removed (M6): what leaves their config file.
  for (const [target, c] of Object.entries(sync.unconfig ?? {})) {
    if (!c) continue;
    const file = target === "claude" ? ".claude/settings.json" : ".codex/config.toml";
    const n = Array.isArray(c.removed) ? c.removed.length : c.removed ?? 0;
    if (!c.ok) out(`! ${t("configInvalid", { file, err: c.error })}`);
    else if (c.text === null) out(`  config ${file}: -${n} (file removed)`);
    else if (c.text !== undefined) out(`  config ${file}: -${n}`);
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
