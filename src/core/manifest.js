// .redevkit/manifest.json: CLI state (not memory).
import path from "node:path";
import { exists, isSafeRelative, readText, USER_FILES } from "./fsutil.js";
import { LANGS } from "./render.js";

export const SCHEMA_VERSION = 1;
export const MANIFEST_REL = ".redevkit/manifest.json";
export const KNOWN_TARGETS = ["claude", "codex", "antigravity"];

export const manifestPath = (projectDir) => path.join(projectDir, ".redevkit", "manifest.json");

/** A file of the kit, one that `update` may replace or delete (every version installs them only here). */
export const isKitPath = (rel) => isSafeRelative(rel) && /^(?:\.claude\/(?:skills|agents)|\.agents\/(?:skills|agents)|\.codex\/agents|\.redevkit\/(?:audits|templates))\/|^\.redevkit\/\.gitignore$/.test(rel);

/** Any file the CLI writes: a kit file, the manifest, or a context or config file it edits in place. */
export const isCliPath = (rel) => isKitPath(rel) || rel === MANIFEST_REL || USER_FILES.has(rel);

const isPlainObject = (v) => typeof v === "object" && v !== null && !Array.isArray(v);
const isStringList = (v) => Array.isArray(v) && v.every((x) => typeof x === "string");
const isOptional = (v, check) => v === undefined || check(v);
// `value` (the TOML text the CLI wrote) is absent in manifests written up to 1.5.2.
const isCodexKey = (k) => isPlainObject(k) && typeof k.table === "string" && k.table !== "" && typeof k.key === "string" && k.key !== "" && isOptional(k.value, (v) => typeof v === "string");
const isHash = (v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
const isConflictEntry = ([file, c]) =>
  isSafeRelative(file) && isPlainObject(c) && isHash(c.offered) && (c.local === null || isHash(c.local)) && isSafeRelative(c.runId) && !/[\\/]/.test(c.runId);

/**
 * Name of the first field the commands read that has the wrong shape, or null.
 * - `version` (a non-empty string) and `lang` (one of LANGS) are required.
 * - `targets` must be a non-empty list of known targets without duplicates (B01): an empty or
 *   unknown list would make update plan the removal of every agent file.
 * - The nested fields of `config` and `conflicts` are checked too (B19): a hand-edited
 *   `config.codexKeys: 123` must stop every command before it writes, not halfway through an install.
 * - `context`, written up to 1.5.2 and read by nothing, is ignored.
 */
export const manifestFieldError = (data) => {
  // A2: every manifest the CLI writes has both. Without `version` the downgrade guard is off; a
  // `lang` outside LANGS names no kit/templates/<lang>/ (and "../x" would leave kit/templates/).
  if (typeof data.version !== "string" || data.version === "") return "version";
  if (!LANGS.includes(data.lang)) return "lang";
  if (!isOptional(data.lastRunId, (v) => typeof v === "string")) return "lastRunId";
  const tg = data.targets;
  if (!Array.isArray(tg) || tg.length === 0 || !tg.every((x) => KNOWN_TARGETS.includes(x)) || new Set(tg).size !== tg.length) return "targets";
  if (!isOptional(data.conflicts, (v) => isPlainObject(v) && Object.entries(v).every(isConflictEntry))) return "conflicts";
  if (data.config !== undefined && data.config !== null) {
    const c = data.config;
    if (!isPlainObject(c)) return "config";
    if (!isOptional(c.claudeAllow, isStringList)) return "config.claudeAllow";
    // The entries the user has already seen (runtime-config.js offeredEntries); absent up to 1.5.2.
    for (const k of ["claudeOffered", "codexOffered"]) if (!isOptional(c[k], isStringList)) return `config.${k}`;
    if (!isOptional(c.claudeSettingsCreated, (v) => typeof v === "boolean")) return "config.claudeSettingsCreated";
    if (!isOptional(c.codexKeys, (v) => Array.isArray(v) && v.every(isCodexKey))) return "config.codexKeys";
  }
  return null;
};

const FIELD_HINT = {
  targets: " (expected a non-empty list of claude, codex and/or antigravity, without duplicates)",
  "config.codexKeys": " (expected a list of { table, key })",
  "config.claudeAllow": " (expected a list of strings)",
  "config.claudeOffered": " (expected a list of strings)",
  "config.codexOffered": " (expected a list of strings)",
  version: " (expected the version string the CLI wrote)",
  lang: ` (expected ${LANGS.join(" or ")})`,
};

/** Error text for manifest data, or null when every field the commands read is valid. */
export const manifestDataError = (data) => {
  if (!isPlainObject(data) || data.schemaVersion !== SCHEMA_VERSION || !isPlainObject(data.files)) return "manifest has an unsupported schema";
  // Every field the commands read is type-checked here, so a hand-edited manifest becomes an
  // "invalid manifest" error instead of a TypeError thrown later (A19: `files: null`).
  const badField = manifestFieldError(data);
  if (badField) return `manifest has an invalid "${badField}" field${FIELD_HINT[badField] ?? ""}`;
  for (const [file, hash] of Object.entries(data.files)) {
    // The manifest comes with the repository: a path outside the kit would make update delete a file of the project.
    if (!isKitPath(file) || !isHash(hash)) return `manifest has an unsafe entry: ${file}`;
  }
  return null;
};

/** Returns { manifest } | { manifest: null } (absent) | { manifest: null, error } (present but invalid). */
export const loadManifest = (projectDir) => {
  const p = manifestPath(projectDir);
  if (!exists(p)) return { manifest: null };
  let data;
  try {
    data = JSON.parse(readText(p));
  } catch (err) {
    return { manifest: null, error: `manifest is not valid JSON: ${err.message}` };
  }
  const error = manifestDataError(data);
  if (error) return { manifest: null, error };
  data.config = data.config ?? {};
  return { manifest: data };
};

/**
 * Id of the run that produced the current state (the manifest's lastRunId), read leniently: rollback
 * needs it even when the manifest is invalid. { known: true, runId: null } when there is no manifest
 * (never installed, or uninstalled); { known: false } when it cannot be read.
 */
export const readStateId = (projectDir) => {
  const p = manifestPath(projectDir);
  if (!exists(p)) return { known: true, runId: null };
  try {
    const data = JSON.parse(readText(p));
    if (isPlainObject(data) && typeof data.lastRunId === "string") return { known: true, runId: data.lastRunId };
  } catch {
    // unreadable: unknown state
  }
  return { known: false };
};

/** `write(rel, text)` is the writer of the operation (commitChanges): the manifest is one of its changes, all or none. */
export const writeManifest = (manifest, write) => {
  const sortedFiles = Object.fromEntries(Object.entries(manifest.files).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
  const out = { ...manifest, schemaVersion: SCHEMA_VERSION, files: sortedFiles };
  write(MANIFEST_REL, `${JSON.stringify(out, null, 2)}\n`);
  return out;
};

export const newManifest = ({ version, targets, lang, runId }) => {
  const now = new Date().toISOString();
  return {
    schemaVersion: SCHEMA_VERSION,
    tool: "redevkit",
    version,
    targets,
    lang,
    installedAt: now,
    updatedAt: now,
    lastRunId: runId,
    files: {},
    config: {},
  };
};
