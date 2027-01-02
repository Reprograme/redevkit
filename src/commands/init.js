// redevkit init [dir]  (§10)
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { applySync, assertMigratable, computeSync, detectProject } from "../core/install.js";
import { isYes, setLang, t } from "../core/i18n.js";
import { withWriteLock } from "../core/lock.js";
import { createRunId } from "../core/managed-tree.js";
import { loadManifest } from "../core/manifest.js";
import { ask, isInteractive } from "../core/prompt.js";
import { LANGS, packageVersion, TARGET_IDS } from "../core/render.js";
import { printAntigravityRules, printConfigPreview, printMessages, printMissing, printOutcome, printPlan } from "./sync-report.js";
import { assertNoDowngrade } from "./update.js";

/**
 * The targets named by --target or by the answer to init: one name, a comma-separated list, `both`
 * (Claude Code and Codex) or `all`. In the order of TARGET_IDS, or null when nothing was given. An
 * unknown or repeated name is a usage error.
 */
export const parseTargets = (value) => {
  if (!value) return null;
  const v = String(value).trim().toLowerCase();
  if (v === "both") return ["claude", "codex"];
  if (v === "all") return [...TARGET_IDS];
  const list = v.split(",").map((s) => s.trim());
  if (!list.every((x) => TARGET_IDS.includes(x))) throw new CliError(t("invalidTarget", { v: value }), 2);
  const repeated = list.find((x, i) => list.indexOf(x) !== i);
  if (repeated) throw new CliError(t("duplicateTarget", { v: repeated }), 2);
  return TARGET_IDS.filter((x) => list.includes(x));
};

/** The kit's name of a language typed in any case (`pt-br`); any other value comes back as it was given. */
const langName = (value) => LANGS.find((l) => l.toLowerCase() === String(value).trim().toLowerCase()) ?? value;

export class CliError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.exitCode = code;
  }
}

export const resolveProjectDir = (dir, opts = {}) => (opts.here || !dir ? process.cwd() : path.resolve(dir));

/**
 * CLI-26: an option or argument given empty (an unset shell variable) is a usage error, never the
 * default. `values` maps the name shown to the value; undefined means "not given".
 */
export const refuseEmpty = (values) => {
  for (const [name, value] of Object.entries(values)) if (typeof value === "string" && !value.trim()) throw new CliError(t("emptyOption", { v: name }), 2);
};

/** CLI-26: a file where the project directory (or a parent of it, or .redevkit/) must be, also in --dry-run. */
const assertProjectDir = (projectDir) => {
  let dir = projectDir;
  while (!fs.existsSync(dir) && path.dirname(dir) !== dir) dir = path.dirname(dir);
  for (const p of [dir, path.join(projectDir, ".redevkit")]) {
    if (fs.existsSync(p) && !fs.statSync(p).isDirectory()) throw new CliError(t("notADirectory", { v: p }), 2);
  }
};

/**
 * True when `dir` is the user's home directory: the same folder on disk, whatever the case, the 8.3
 * name, or the link or junction that leads to it. A folder inside it is not.
 */
export const isHomeDir = (dir, homedir = os.homedir) => {
  let home;
  try {
    home = homedir();
  } catch {
    return false; // a user without an entry in the system (a container): there is no home to protect
  }
  if (!home || !path.isAbsolute(home)) return false;
  if (path.relative(home, dir) === "") return true; // also when neither exists yet
  try {
    const [a, b] = [home, dir].map((p) => fs.statSync(p, { bigint: true }));
    if (a.ino && a.ino === b.ino && a.dev === b.dev) return true;
    return fs.realpathSync.native(home) === fs.realpathSync.native(dir); // a file system without file ids
  } catch {
    return false; // one of them does not exist, or the drive cannot tell the real path
  }
};

export const runInit = async (dir, given, { log = console.log } = {}) => {
  const opts = { ...given, lang: langName(given.lang) };
  // The refusals and the lock messages below come before the manifest is read.
  const lang = LANGS.includes(opts.lang) ? opts.lang : null;
  if (lang) setLang(lang);
  refuseEmpty({ "[dir]": dir, "--target": opts.target, "--lang": opts.lang });
  // M13: --here and a directory contradict each other; never drop one silently.
  if (opts.here && dir) throw new CliError(t("hereWithDir", { v: dir }), 2);
  const projectDir = resolveProjectDir(dir, opts);
  assertProjectDir(projectDir);
  // CLI-04: ~/.claude and ~/.codex are the configuration of the agents for every project of the user.
  // --force does not allow it: it also overwrites conflicting files, which is another decision.
  if (!opts.allowHome && isHomeDir(projectDir)) throw new CliError(t("homeRefused", { v: projectDir }), 2);
  // B14: the manifest is read under the write lock. A project directory that does not exist yet is
  // locked right after it is created (see below).
  if (opts.dryRun || !fs.existsSync(projectDir)) return initProject(projectDir, opts, log, false);
  return withWriteLock(projectDir, "init", () => initProject(projectDir, opts, log, true), { log, lang });
};

const initProject = async (projectDir, opts, log, locked) => {
  const { manifest: previous, error: manifestError } = fs.existsSync(projectDir) ? loadManifest(projectDir) : { manifest: null };
  if (opts.lang && LANGS.includes(opts.lang)) setLang(opts.lang);
  else if (previous?.lang) setLang(previous.lang);
  // A13: a manifest that exists but cannot be read is not a first install. Writing defaults over it
  // would orphan the installed files and could switch targets and language: stop, write nothing.
  if (manifestError) throw new CliError(t("manifestInvalidInit", { v: manifestError, recover: t("manifestRecover") }), 1);
  if (previous) assertNoDowngrade(previous, opts); // A14

  const interactive = isInteractive();
  // M13: --dry-run writes nothing, so without a terminal it does not need --yes (as uninstall --dry-run)
  // and takes the --yes defaults for whatever is not given. In a terminal it still asks target and language.
  if (!interactive && !opts.yes && !opts.dryRun) throw new CliError(t("noTtyNeedsYes"), 2);

  let targets = parseTargets(opts.target);
  if (opts.lang && !LANGS.includes(opts.lang)) throw new CliError(t("invalidLang", { v: opts.lang }), 2);
  let lang = opts.lang ?? null;

  log(t("initDir", { v: projectDir })); // before the questions: a new terminal may be in another folder
  if (!targets) {
    if (previous) targets = previous.targets;
    else if (interactive && !opts.yes) {
      const answer = await ask(t("askTarget"));
      targets = parseTargets(answer || "both");
    } else targets = ["claude", "codex"];
  }
  if (!lang) {
    if (previous) lang = previous.lang;
    else if (interactive && !opts.yes) {
      const answer = await ask(t("askLang"));
      lang = langName(answer || "pt-BR");
      if (!LANGS.includes(lang)) throw new CliError(t("invalidLang", { v: answer }), 2);
    } else lang = "pt-BR";
  }
  setLang(lang);

  if (!fs.existsSync(projectDir)) {
    if (opts.dryRun) log(t("dryRunMkdir", { v: projectDir }));
    else fs.mkdirSync(projectDir, { recursive: true });
  }

  if (!locked && !opts.dryRun) {
    return withWriteLock(
      projectDir,
      "init",
      () => {
        // Created just now: if another operation installed here in the meantime, stop (nothing written).
        const again = loadManifest(projectDir);
        if (again.manifest || again.error) throw new CliError(t("lockChanged"), 1);
        return installProject(projectDir, opts, log, { previous, targets, lang });
      },
      { log, lang },
    );
  }
  return installProject(projectDir, opts, log, { previous, targets, lang });
};

/** Plan and apply, with targets and language resolved (runs under the write lock unless --dry-run). */
const installProject = async (projectDir, opts, log, { previous, targets, lang }) => {
  const { found, legacy } = fs.existsSync(projectDir) ? detectProject(projectDir) : { found: [], legacy: [] };
  if (found.length) log(t("detected", { v: found.join(", ") }));
  if (legacy.length) log(t("legacyMemory", { v: legacy.join(", ") }));

  const sync = computeSync({ projectDir, targets, lang, force: Boolean(opts.force), previousManifest: previous });
  if (opts.yes || opts.dryRun) assertMigratable(sync); // before the plan is shown; an answer is checked by applySync
  const runId = createRunId();
  printPlan(sync, { verbose: Boolean(opts.verbose), out: log, runId, dryRun: Boolean(opts.dryRun) });
  printConfigPreview(sync, { out: log });
  // --target replaces the list of targets: say it, and ask in a terminal, before the other one is removed.
  const dropped = sync.removedTargets.join(", ");
  if (dropped) log(t("targetsReplaced", { v: dropped }));

  if (opts.dryRun) {
    if (sync.claude.action === "migrate") log(sync.claude.diff);
    printMissing(sync, { out: log });
    log(t("dryRun"));
    return { dryRun: true, sync };
  }

  if (dropped && !opts.yes && !isYes(await ask(t("targetsReplacedAsk", { v: dropped })))) {
    log(t("aborted"));
    return { aborted: true };
  }

  let migrateClaude = false;
  if (sync.claude.action === "migrate") {
    if (opts.yes) migrateClaude = true;
    else {
      log(sync.claude.diff);
      migrateClaude = isYes(await ask(t("claudeMigrateAsk")));
    }
  }

  // init has no --no-backup (only update offers it): a re-run over an installation always backs up.
  const result = applySync(sync, { projectDir, previousManifest: previous, migrateClaude, backup: true, runId });
  printMessages(result.messages, { out: log });
  if (result.backupDir) log(t("backupAt", { v: path.relative(projectDir, result.backupDir) || result.backupDir }));
  printOutcome(sync, { key: result.noop ? "upToDate" : previous ? "updated" : "done", vars: { version: packageVersion(), targets: targets.join("+"), lang }, out: log });
  if (targets.includes("claude")) log(t("nextStepClaude"));
  if (targets.includes("codex")) log(t("nextStepCodex"));
  if (targets.includes("antigravity")) log(t("nextStepAntigravity"));
  if (targets.includes("claude")) log(t("claudeTrust"));
  if (targets.includes("codex")) log(t("codexTrust"));
  if (targets.includes("antigravity")) log(t("antigravityTrust"));
  if (targets.includes("antigravity")) printAntigravityRules({ out: log });
  return { dryRun: false, sync, result, projectDir };
};
