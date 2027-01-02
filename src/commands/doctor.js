// redevkit doctor [--json]  (§10, §9.9). Exit code != 0 when an error is found.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { parse as tomlParse } from "smol-toml";
import { measureCatalog } from "../core/catalog-budget.js";
import { blockInner, findBlock, hasContentBesidesPointer, importsAgents, isLinkText } from "../core/context-files.js";
import { exists, isSafeRelative, listFiles, readText, readUtf8, resolveInside } from "../core/fsutil.js";
import { parseFrontmatter } from "../core/frontmatter.js";
import { getLang, setLang, t } from "../core/i18n.js";
import { claudeLinksToAgents, CONFIG_FILES, hasCodexOverride, isPipelineCore } from "../core/install.js";
import { loadManifest } from "../core/manifest.js";
import { LANGS, loadRuntimeEntries, packageVersion, renderAgentsBlock, renderClaudePointer } from "../core/render.js";
import { codexEntriesPresent, denyMissesPowerShell, heldByDeny, offeredEntries, removedByUser } from "../core/runtime-config.js";
import { validateAgentsBlock, validateRendered } from "../core/validate.js";
import { managedDrift } from "./status.js";
import { antigravityPermissions, printAntigravityRules } from "./sync-report.js";

const AGENTS_MAX = 32 * 1024;
/** Antigravity cuts each rule file (AGENTS.md, GEMINI.md) here. */
const ANTIGRAVITY_RULE_MAX = 24000;
/** Folders Antigravity reads as it reads .agents/: a skill of the kit there shows up twice. */
const ANTIGRAVITY_OTHER_ROOTS = [".agent", "_agents", "_agent"];
/** The folders of the managed files each target reads (.redevkit/ is read by all). */
const TARGET_FILES = { claude: /^\.claude\//, codex: /^(?:\.agents\/skills|\.codex)\//, antigravity: /^\.agents\// };

/**
 * Locate an executable on PATH without a shell (Y1). On Windows a name that already ends in a PATHEXT
 * extension ("node.exe") is found as it is; on POSIX only a file with an execute bit counts (M2).
 */
export const which = (cmd, env = process.env) => {
  const win = process.platform === "win32";
  const exts = win ? (env.PATHEXT ?? ".COM;.EXE;.BAT;.CMD").split(";").filter(Boolean) : [""];
  const hasExt = win && exts.some((e) => cmd.toLowerCase().endsWith(e.toLowerCase()));
  for (const dir of (env.PATH ?? env.Path ?? "").split(path.delimiter).filter(Boolean)) {
    for (const ext of win ? ["", ...exts] : [""]) {
      if (win && ext === "" && !hasExt) continue; // "git" alone is not runnable on Windows
      const cand = path.join(dir, cmd + ext);
      const lowerCand = path.join(dir, cmd + ext.toLowerCase());
      // Both spellings where they differ (a case-sensitive directory on Windows); one stat where they do not.
      const cands = lowerCand === cand ? [cand] : [cand, lowerCand];
      for (const c of cands) {
        try {
          if (!fs.statSync(c).isFile()) continue;
          if (!win) fs.accessSync(c, fs.constants.X_OK);
          return c;
        } catch {
          // keep looking
        }
      }
    }
  }
  return null;
};

/** cmd.exe metacharacters (the set cross-spawn escapes). */
const CMD_META = /([()\][%!^"`<>&|;, *?])/g;

/**
 * One argument for a .cmd/.bat shim run through `cmd.exe /d /s /c`. Plain arguments pass as they are;
 * anything else is quoted for the program's own argv parser (MSVCRT rules) and every cmd.exe
 * metacharacter is caret-escaped twice: once for the `cmd /c` line and once more because the
 * shim's `%*` is parsed by cmd.exe again. Spaces, quotes, &, |, % reach the program literally.
 * A line break cannot cross cmd.exe at all: callers must send such text another way (stdin).
 */
export const cmdArg = (arg) => {
  const a = String(arg);
  if (/[\r\n]/.test(a)) throw new Error("a line break cannot be passed through cmd.exe");
  if (/^[A-Za-z0-9_\-.:/\\=+@]+$/.test(a)) return a;
  const quoted = `"${a.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\*)$/, "$1$1")}"`;
  return quoted.replace(CMD_META, "^$1").replace(CMD_META, "^$1");
};

export const isCmdShim = (exe) => process.platform === "win32" && /\.(cmd|bat)$/i.test(exe);

/**
 * `cmd.exe /s /c` command line for a .cmd/.bat shim. `/s` strips the first and the last quote of
 * the whole line, so it needs an outer pair; without it a path with spaces (e.g. an npm shim in
 * C:\Users\<First Last>\AppData\Roaming\npm) is cut at the first space and never runs.
 */
export const cmdLine = (exe, args = []) => `""${exe}"${args.map((a) => ` ${cmdArg(a)}`).join("")}"`;

/**
 * [command, args, options] to spawn `exe args`: directly, or through `cmd.exe /d /s /c` for a
 * .cmd/.bat shim (Node refuses to spawn those without a shell: EINVAL). Shared by probe and the E2E.
 */
export const spawnArgs = (exe, args = []) =>
  isCmdShim(exe) ? [process.env.ComSpec ?? "cmd.exe", ["/d", "/s", "/c", cmdLine(exe, args)], { windowsVerbatimArguments: true }] : [exe, args, {}];

/** Run `<cmd> <args>` and return trimmed output, or null when it does not actually run (R2/R3). */
export const probe = (cmd, args = ["--version"], { timeout = 15000 } = {}) => {
  const exe = which(cmd);
  if (!exe) return null;
  const [command, argv, options] = spawnArgs(exe, args);
  const r = spawnSync(command, argv, { ...options, encoding: "utf8", timeout });
  if (r.error || r.status !== 0) return null;
  const out = `${r.stdout ?? ""}${r.stderr ?? ""}`.trim();
  return out ? out.split(/\r?\n/)[0] : null;
};

/** Oldest Python the audits support (kit/audits/README.md). */
export const PYTHON_MIN = [3, 9];

/** True for "Python X.Y..." output with X.Y >= PYTHON_MIN. */
export const pythonCompatible = (versionText) => {
  const m = /^Python (\d+)\.(\d+)/.exec(String(versionText ?? ""));
  if (!m) return false;
  const [major, minor] = [Number(m[1]), Number(m[2])];
  return major > PYTHON_MIN[0] || (major === PYTHON_MIN[0] && minor >= PYTHON_MIN[1]);
};

/**
 * Python detection for the doctor report (the audits themselves are run by the agents, as the kit
 * describes): python, py -3 (Windows), python3, each validated by executing it. An interpreter older
 * than PYTHON_MIN is skipped in favour of the next candidate (A20).
 * Returns { python: {command, version} | null, incompatible: [{command, version}] }.
 */
export const detectPython = ({ probeFn = probe } = {}) => {
  const candidates = [["python", []], ...(process.platform === "win32" ? [["py", ["-3"]]] : []), ["python3", []]];
  const incompatible = [];
  for (const [cmd, pre] of candidates) {
    const v = probeFn(cmd, [...pre, "--version"]);
    if (!v || !/^Python \d/.test(v)) continue;
    const found = { command: [cmd, ...pre].join(" "), version: v };
    if (pythonCompatible(v)) return { python: found, incompatible };
    incompatible.push(found);
  }
  return { python: null, incompatible };
};

const codexHome = () => process.env.CODEX_HOME || path.join(os.homedir(), ".codex");

/**
 * The folders whose [projects] entry decides the trust of `projectDir`, in the order Codex looks them up
 * (codex-rs/config/src/loader/mod.rs): the folder itself, the git checkout it is in and, for a linked
 * worktree, the main checkout. No other parent folder counts.
 */
const trustDirs = (projectDir) => {
  const dirs = [path.resolve(projectDir)];
  for (let d = dirs[0]; ; d = path.dirname(d)) {
    const git = path.join(d, ".git");
    if (exists(git)) {
      dirs.push(d);
      try {
        // A linked worktree has a .git file: "gitdir: <main checkout>/.git/worktrees/<name>".
        const main = /^gitdir:\s*(.+?)[\\/]\.git[\\/]worktrees[\\/]/.exec(readText(git))?.[1];
        if (main) dirs.push(path.resolve(d, main));
      } catch {
        // .git is a folder: a regular checkout
      }
      break;
    }
    if (path.dirname(d) === d) break;
  }
  const real = (d) => {
    try {
      return fs.realpathSync(d);
    } catch {
      return d;
    }
  };
  return [...new Set(dirs.flatMap((d) => [real(d), d]))];
};

/** Is the project trusted in ~/.codex/config.toml? The first folder with a trust level decides. */
export const codexTrust = (projectDir) => {
  const file = path.join(codexHome(), "config.toml");
  if (!exists(file)) return { known: false };
  let cfg;
  try {
    cfg = tomlParse(readText(file));
  } catch {
    return { known: false };
  }
  const projects = cfg.projects ?? {};
  const fold = (p) => (process.platform === "win32" ? p.toLowerCase().replace(/\\/g, "/") : p); // as Codex: only Windows ignores case
  const norm = (p) => fold(path.resolve(p).replace(/[\\/]+$/, ""));
  for (const dir of trustDirs(projectDir)) {
    for (const [key, val] of Object.entries(projects)) {
      if (val?.trust_level && norm(key.replace(/^\\\\\?\\/, "")) === norm(dir)) return { known: true, trusted: val.trust_level === "trusted", path: key };
    }
  }
  return { known: true, trusted: false };
};

/** The name of a secret. It may end a longer one (DB_PASSWORD, client_secret, dbPassword, AWS_SECRET_ACCESS_KEY). */
const SECRET_NAME = "(password|passwd|secret|(?:api|access|account|private|secret)[ _-]?key|token|senha(?:[ _]d[aeo][ _]\\w+|_(?:banco|bd|db|root|admin|api|smtp|email|prod|dev))?|segredo|chave[ _-](?:d[aeo][ _-])?(?:api|acesso|secreta|privada))";
/** Quotes and Markdown marks: "password", `DB_PASSWORD`, **Password**. */
const MARKS = "[\"'`*_]*";
const SECRET_VALUE = "[A-Za-z0-9_\\-+/=]{8,}";
/** Name, sign, value and what is stuck to the value. The value is not consumed: it may be the name of the next one. */
const ASSIGNMENT = new RegExp(`${SECRET_NAME}${MARKS}\\s*[:=](?:\\s*["']?|${MARKS}(?:[ \\t]+${MARKS})?)(?=(${SECRET_VALUE})(\\S*))`, "gi");
/** The same in a table row: the name ends a cell and the value is the whole of the next one. */
const TABLE_ROW = /^[ \t]*\|.*$/gm;
const NAME_CELL = new RegExp(`${SECRET_NAME}$`, "i");
const VALUE_CELL = new RegExp(`^${SECRET_VALUE}$`);
/** `text` without the characters of `chars` at its end. */
const trimEnd = (text, chars) => {
  let n = text.length;
  while (n && chars.includes(text[n - 1])) n -= 1;
  return text.slice(0, n);
};

/** The name of an algorithm as the whole value ("Password: argon2id"): a design note, not a secret. */
const ALGORITHM = new RegExp(
  "^(?:rsa-?\\d{4}|ecdsa-p-?\\d{3}|secp\\d{3}[kr]1|prime256v1|ml-(?:kem|dsa)-\\d{2,4}|hmac-sha-?(?:1|224|256|384|512)|argon2(?:id|i|d)?|bcrypt(?:\\d{2})?|pbkdf2(?:-(?:hmac|sha-?(?:1|224|256|384|512)))*(?:-\\d{4,7})?|(?:n?var)?char\\d{1,4}|sha-?(?:1|224|256|384|512)(?:-[a-z]+)*|aes-?(?:128|192|256)(?:-[a-z]+)*|base64(?:url)?|oauth2(?:-[a-z]+|client)?|uuidv[1-8])(?![A-Za-z0-9_\\-+/=])",
  "i",
);
/** Where the secret is ("private_key: /etc/ssl/..."). Known roots only: a base64 value may start with a slash too. */
const SECRET_PATH = /^\/(?:etc|run|var|home|root|usr|opt|srv|mnt|app|Users)\//;
/** "Token: --color-primary-500": the other meaning of the word. */
const DESIGN_TOKEN = /^(?:--(?=[a-z])|(?:color|spacing|font|radius|shadow|motion)-)(?:[a-z]+|[a-z]*\d{1,4}|\d[a-z]{2})(?:-(?:[a-z]+|[a-z]*\d{1,4}|\d[a-z]{2}))*$/i;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}(?:T[\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?$/;
const DATE = /^\d{1,2}[/-]\d{1,2}[/-]\d{4}$/; // a birthday is a common password
const DURATION = /^\d+(?:ms|sec(?:ond)?s?|segundos?|min(?:ute|uto)?s?|h(?:ou)?rs?|horas?|days?|dias?|weeks?|semanas?|months?|m[eê]s(?:es)?|years?|anos?)$/i;

/** Parts of a name such as double-submit-v2, id_ed25519 or jwt-rs256: words, small numbers, a word with a number. */
const WORD = /^(?:[A-Z]?[a-z]+|[A-Z]+)$/;
const ALGORITHM_PART = /^(?:argon2(?:id|i|d)|base64url|secp\d{3}[kr]1|prime256v1|EdDSA|Ed\d+|X25519)$/i;
const NUMBERED = /^(?:[a-z]+|[A-Z]+)\d+$/;
const SHORT_NUMBER = /^(?:\d{1,4}|\d{1,3}(?:d|h|m|min))$/;
/**
 * What makes a name describe a secret, and not be one ("min-12-chars", "argon2id-v19", "DB_PASSWORD_2"): a weak
 * password is made of words and a number, too ("Summer-2024").
 */
const DESCRIBES = /(?:^|[-_])(?:min|max|\d+(?:d|h|m|min)|\d+[-_](?:c(?:har|haracter|aracter|aractere)s?|digits?|d[ií]gitos?|bytes?|bits?|days?|dias?|hours?|horas?|minut(?:e|o)s?|seconds?|segundos?)|s3|rolling|rotat\w+|scrypt|argon2\w*|bcrypt|pbkdf2|hmac|sha\d*|aes|rsa|eddsa|ed\d+|x25519|(?:es|hs|ps|rs)\d{3})(?=[-_]|$)/i;
const VARIABLE = /^[A-Z]+(?:_[A-Z0-9]+)+$/;
/** Tasks and requirements of a spec ("T001-T004", "FR-001/FR-002") and standards ("RFC7519/JWT", "NIST-800-63B"). */
const REFERENCE = /^(?:(?:T|US|FR|SC|NFR)-?\d{1,3}(?:[-/,](?:T|US|FR|SC|NFR)-?\d{1,3})*$|(?:RFC|NIST|OWASP|FIPS|ISO)-?[\dA-Z])/;
/** The start of a token that a provider issued. */
const ISSUED = /^(?:gl[a-z]{2,4}-|(?:npm|whsec|gh[a-z]|github_pat|hf|dop_v1|dckr_pat|shp[a-z]{2}|[sprx]k)_|(?:sk|xox[a-z]|pypi|hvs|GOCSPX)-|AIza|eyJ)/;
/**
 * True for a path, a list or a combination in words: "src/auth/oauth2.ts", "PKCS8/PEM", "Alt+Shift+F10",
 * "FR-001/FR-002". Base64 has slashes too, but no words between them. `isToken`: "expires_in=3600", "100/min".
 */
const isCombination = (value, isToken) => {
  const parts = value.split(isToken ? /[/+=]/ : /\//.test(value) ? /[/+]/ : /\+/).filter(Boolean);
  const plain = (p) => /^(?:[A-Z]?[a-z]+|[A-Z]+|(?:[a-z]+|[A-Z]+|[A-Z]+[a-z]+|[A-Z][a-z]+)\d{1,3}|\d{1,7}|\d{1,3}(?:d|h|m|min)|base64url|[a-z]+[A-Z][a-z]+)$/.test(p);
  return (
    parts.length > (isToken || value.includes("/") ? 1 : 2) &&
    (isToken || !/^\d+$/.test(parts.at(-1))) && // "admin/1234"
    parts.every((p) => p.split(/[-_.]/).every(plain)) &&
    parts.some((p) => /[A-Za-z]{2}/.test(p))
  );
};
/** True for a value made of two or more of those parts, with few digits: a real secret mixes them. */
const isPlainName = (value) => {
  const parts = value.split(/[-_]/).filter(Boolean);
  const numbered = parts.filter((p) => NUMBERED.test(p) && !ALGORITHM_PART.test(p));
  return (
    parts.length > 1 &&
    numbered.length <= 2 &&
    value.replace(/\D/g, "").length <= 7 &&
    parts.some((p) => /^[A-Za-z]{2}/.test(p)) &&
    parts.every((p) => [WORD, ALGORITHM_PART, NUMBERED, SHORT_NUMBER].some((re) => re.test(p)))
  );
};

const SECRET_PATTERNS = [
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/,
  /\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abeprs]-[A-Za-z0-9-]{10,}|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|[rs]k_live_[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_-]{35})/,
  /\bsk-(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{20,}/, // a digit: "sk-skeleton-loader-animation" is a name
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/,
];
/** The password of a URL with credentials. */
const URL_PASSWORD = /:\/\/[^\s/:@]*:([^\s/@]+)@/g;
/** A variable or a mask in its place ("${DB_PASSWORD}", "$PASS", "<password>", "***"): there is no secret. */
const URL_VARIABLE = /^(?:\$\{[^}]*\}|\$[A-Z_][A-Z0-9_]*|\{\{[^}]*\}\}|\{[^}\d]*\}|<[^>\d]*>|\[[^\]\d]*\]|%[A-Za-z_]+%|\*+|[xX]{3,}|\.{3}|…)$/;
/** The same marks around a text with a digit: a variable ("%DB2_PASS%") or a password that looks like one. */
const URL_MARKED = /^(?:\{[^}]*\}|<[^>]*>|\[[^\]]*\]|%\w+%)$/;
/** The word itself ("user:password@host"): an example, or a very weak password. */
const URL_WORD = /^(?:pass(?:word|wd)?|pwd|senha|secret|your[-_]?password|sua[-_]?senha)$/i;
/** The worst level among the URLs of `text`, or null. */
const urlSecret = (text) => {
  const found = [...text.matchAll(URL_PASSWORD)].map(([, p]) => p).filter((p) => !URL_VARIABLE.test(p));
  return found.some((p) => !URL_WORD.test(p) && !URL_MARKED.test(p)) ? "error" : found.length ? "warn" : null;
};

/**
 * What an assignment to the name of a secret is: "error" for a value with a digit in it; "warn" (worth a
 * look) for one that is prose ("password: required field", CLI-20), an algorithm, a path, a date, a
 * duration or a name that describes; null for a design token. `sign`: what stands between name and value.
 */
const assignmentLevel = (name, value, rest, sign = ":") => {
  const word = trimEnd(value + rest, "\"'`*_)]}>|.,;:!?");
  if (/token$/i.test(name) && DESIGN_TOKEN.test(word)) return null;
  if (/acesso$/i.test(name) && /^\d{44}$/.test(word)) return null; // the access key of a Brazilian invoice (NF-e) is public
  const isToken = /token$/i.test(name) && !sign.includes("="); // in "API_TOKEN=prod-api-1234" it is a value, not a description
  const isPassword = /^(?:password|passwd|secret|senha(?:[ _].*)?|segredo)$/i.test(name);
  const describes =
    ALGORITHM.test(value + rest) || REFERENCE.test(word) || SECRET_PATH.test(value) || ISO_DATE.test(word) || DURATION.test(word) || (!isPassword && DATE.test(word)) ||
    (!ISSUED.test(word) && ((isPlainName(word) && (isToken || DESCRIBES.test(word) || VARIABLE.test(word))) || isCombination(word, isToken)));
  return !/\d/.test(value) || describes ? "warn" : "error";
};

/** The worst level among the assignments of `text`, or null. In a table only an error counts: its headers and cells describe. */
const secretAssignment = (text) => {
  const levels = [...text.matchAll(ASSIGNMENT)].map(([all, name, value, rest]) => assignmentLevel(name, value, rest, all.slice(name.length)));
  for (const [row] of text.matchAll(TABLE_ROW)) {
    const cells = row.split("|").map((c) => trimEnd(c, " \t\r\"'`*_").replace(/^[ \t"'`*_]+/, ""));
    for (const [i, value] of cells.entries()) {
      const name = i > 0 && VALUE_CELL.test(value) && NAME_CELL.exec(cells[i - 1])?.[1];
      if (name) levels.push(assignmentLevel(name, value, "") === "error" ? "error" : null);
    }
  }
  return levels.includes("error") ? "error" : levels.includes("warn") ? "warn" : null;
};

const CORE = { "MEMORY.md": "index", "constitution.md": "constitution", "project.md": "project", "system.md": "system", "tech.md": "tech", "active.md": "active", "changelog.md": "changelog", "user.md": "user" };
const TOPIC_TYPES = new Set(["user", "feedback", "project", "reference"]);
/**
 * A real calendar date YYYY-MM-DD, optionally followed by a time ("2026-12-13T10:00:00Z" stays
 * valid); "2026-99-99" and "2026-12-13xyz" are not (B5, doctor-contract "valid YYYY-MM-DD dates").
 */
export const isIsoDate = (value) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ][0-9:.]+(?:Z|[+-]\d{2}:?\d{2})?)?$/.exec(String(value));
  if (!m) return false;
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  return d.getUTCFullYear() === Number(m[1]) && d.getUTCMonth() === Number(m[2]) - 1 && d.getUTCDate() === Number(m[3]);
};

/**
 * Feature directory grammar shared by every specs/ check: a number of three or more digits (001-999,
 * then 1000 and up), a dash and a slug (A18).
 */
export const FEATURE_NUMBER = "\\d{3,}";
const FEATURE_DIR_RE = new RegExp(`^(${FEATURE_NUMBER})-`);
const ACTIVE_FEATURE_RE = new RegExp(`^\\s*-\\s*(?:Feature|Feature ativa|Funcionalidade)\\s*:\\s*\`?(specs/${FEATURE_NUMBER}-[^\\s\`]*[^\\s\`.,;:)])`, "im");

/**
 * Memory size limits, in lines, and in characters for active.md, which every command reads
 * (kit/memory/redevkit-memanager/references/maintenance.md › Prune).
 */
export const MEMORY_LIMITS = { index: 256, file: 256, changelog: 512, activeChars: 8000 };

/** Lines of a text file; a final newline does not count as an extra line. */
export const lineCount = (text) => (text === "" ? 0 : text.replace(/\r?\n$/, "").split(/\r?\n/).length);

/** True when `p` is absent or what the reader expects; otherwise reports it: reading it would throw. */
const rightKind = (add, label, p, kind = "file") => {
  if (!exists(p)) return true;
  const st = fs.statSync(p, { throwIfNoEntry: false });
  if (kind === "file" ? st?.isFile() : st?.isDirectory()) return true;
  add("error", label, st ? `is not a ${kind === "file" ? "regular file" : "directory"}` : "symbolic link to a file that does not exist");
  return false;
};

/** Memory checks (§9.9). Returns issues. */
export const checkMemory = (projectDir, lang) => {
  const issues = [];
  const memDir = path.join(projectDir, ".redevkit", "memory");
  const add = (level, file, message) => issues.push({ level, file: `.redevkit/memory/${file}`, message });
  if (!exists(memDir)) {
    issues.push({ level: "info", file: ".redevkit/memory", message: "not initialized yet (run redevkit-new)" });
    return issues;
  }
  if (!rightKind(add, "", memDir, "directory")) return issues;
  for (const f of Object.keys(CORE)) {
    if (!exists(path.join(memDir, f))) add("error", f, "missing core memory file");
    else rightKind(add, f, path.join(memDir, f));
  }
  const readable = (p) => fs.statSync(p, { throwIfNoEntry: false })?.isFile();
  for (const rel of listFiles(memDir)) {
    if (!rel.endsWith(".md")) continue;
    const text = readText(path.join(memDir, ...rel.split("/")));
    const secrets = SECRET_PATTERNS.filter((re) => re.test(text));
    for (const re of secrets) add("error", rel, `possible secret (${re.source.slice(0, 24)}…)`);
    const url = urlSecret(text);
    if (url) add(url, rel, `possible secret (a URL with a password)${url === "warn" ? ": check that it is only an example" : ""}`);
    const assigned = secretAssignment(text);
    if (assigned === "error") add("error", rel, "possible secret (a password, token or key followed by a value with a digit)");
    else if (assigned && !secrets.length) add("warn", rel, "possible secret (a password, token or key followed by a value): check that it is only text");
    if (rel.startsWith("archive/")) continue;
    // Size: archive/ grows by design; MEMORY.md has its own (error) limit below.
    const n = lineCount(text);
    // Code points, with CRLF as one: a Windows checkout counts the same.
    const chars = rel === "active.md" ? [...text.replace(/\r\n/g, "\n")].length : 0;
    if (chars > MEMORY_LIMITS.activeChars) {
      // One size warning for the file: rotating the events also shortens it in lines.
      add("warn", rel, `${chars} characters (over ${MEMORY_LIMITS.activeChars}): with more than 12 events, keep the 8 newest and summarize the older ones into changelog.md › Consolidated history; with 12 or fewer, leave the events and keep only the current state in the other sections (prune)`);
    } else if (rel === "changelog.md") {
      if (n > MEMORY_LIMITS.changelog) add("warn", rel, `${n} lines (over ${MEMORY_LIMITS.changelog}): rotate the oldest entries to archive/changelog-YYYY-MM.md (prune)`);
    } else if (rel !== "MEMORY.md" && n > MEMORY_LIMITS.file) {
      add("warn", rel, `${n} lines (over ${MEMORY_LIMITS.file}): consolidate it (prune)`);
    }
    const { data, hasFrontmatter, errors } = parseFrontmatter(text);
    if (!hasFrontmatter) {
      add("error", rel, "missing frontmatter (type, created, updated)");
      continue;
    }
    for (const e of errors) add("error", rel, `frontmatter: ${e}`);
    for (const k of ["type", "created", "updated"]) if (data[k] === undefined || data[k] === null || data[k] === "") add("error", rel, `frontmatter missing "${k}"`);
    for (const k of ["created", "updated"]) if (data[k] && !isIsoDate(data[k])) add("error", rel, `"${k}" is not an ISO date`);
    if (data.created && data.updated && isIsoDate(data.created) && isIsoDate(data.updated) && String(data.updated).slice(0, 10) < String(data.created).slice(0, 10)) add("warn", rel, "updated is before created");
    const expected = CORE[rel];
    if (expected && data.type !== expected) add("error", rel, `type must be "${expected}"`);
    if (rel.startsWith("topics/") && !TOPIC_TYPES.has(String(data.type))) add("error", rel, "topic type must be user, feedback, project or reference");
  }
  const indexPath = path.join(memDir, "MEMORY.md");
  if (readable(indexPath)) {
    const raw = readText(indexPath);
    const indexLines = lineCount(raw);
    if (indexLines > MEMORY_LIMITS.index) add("error", "MEMORY.md", `index has ${indexLines} lines (max ${MEMORY_LIMITS.index})`);
    // Only real entries ("- [type] … → target"), never the format example inside HTML comments.
    for (const line of raw.replace(/<!--[\s\S]*?-->/g, "").split(/\r?\n/)) {
      if (!/^\s*-\s*\[[a-z]+\]/.test(line)) continue;
      // "→ file.md" (or "-> file.md"), also with a note after the target (review 6, B5).
      const m = /(?:→|->)\s*`?([^\s`]+\.md)`?(?=[\s,;.)—-]|$)/.exec(line);
      if (!m) continue;
      const target = m[1].split("/");
      // Targets are relative to .redevkit/memory/; project-root paths (.redevkit/…, specs/…) also count.
      if (!exists(path.join(memDir, ...target)) && !exists(path.join(projectDir, ...target))) add("error", "MEMORY.md", `index link does not resolve: ${m[1]}`);
    }
  }
  const systemPath = path.join(memDir, "system.md");
  if (readable(systemPath)) {
    // In either language: init --lang changes the installation, never the memory.
    if (!/^##\s+(?:Invariants|Invariantes)\s*$/m.test(readText(systemPath))) add("error", "system.md", `missing "## ${lang === "en" ? "Invariants" : "Invariantes"}" section`);
  }
  const activePath = path.join(memDir, "active.md");
  if (readable(activePath)) {
    const m = ACTIVE_FEATURE_RE.exec(readText(activePath));
    if (m && !exists(path.join(projectDir, ...m[1].replace(/\/$/, "").split("/")))) add("error", "active.md", `active feature path does not exist: ${m[1]}`);
  }
  return issues;
};

/** Duplicate NNN in specs/ (D53, risk 6). */
export const duplicateFeatureNumbers = (projectDir) => {
  const dir = path.join(projectDir, "specs");
  if (!fs.statSync(dir, { throwIfNoEntry: false })?.isDirectory()) return [];
  const seen = new Map();
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const m = FEATURE_DIR_RE.exec(e.name);
    if (!e.isDirectory() || !m) continue;
    const n = String(Number(m[1])).padStart(3, "0"); // 0999 and 999 are the same feature number
    seen.set(n, [...(seen.get(n) ?? []), e.name]);
  }
  return [...seen.entries()].filter(([, v]) => v.length > 1).map(([n, v]) => ({ number: n, dirs: v }));
};

/** What only Antigravity reads or cuts: other customization roots, the size of AGENTS.md, GEMINI.md. */
const checkAntigravity = (projectDir, add) => {
  const isFile = (...parts) => Boolean(fs.statSync(path.join(projectDir, ...parts), { throwIfNoEntry: false })?.isFile());
  for (const root of ANTIGRAVITY_OTHER_ROOTS) {
    const dir = path.join(projectDir, root, "skills");
    if (!fs.statSync(dir, { throwIfNoEntry: false })?.isDirectory()) continue;
    const names = fs.readdirSync(dir).filter((n) => n.startsWith("redevkit-") && isFile(root, "skills", n, "SKILL.md")).sort();
    if (names.length) add("warn", `${root}/skills/`, t("antigravityOtherRoot", { v: names.join(", ") }));
  }
  const size = isFile("AGENTS.md") ? fs.statSync(path.join(projectDir, "AGENTS.md")).size : 0;
  if (size > ANTIGRAVITY_RULE_MAX) add("warn", "AGENTS.md", t("antigravityAgentsCut", { size, max: ANTIGRAVITY_RULE_MAX }));
  if (isFile("GEMINI.md")) add("info", "GEMINI.md", t("antigravityGemini"));
};

export const runDoctor = async (opts, { log = console.log, projectDir = process.cwd() } = {}) => {
  const issues = [];
  const add = (level, file, message) => issues.push({ level, file, message });
  const tools = {
    node: process.version,
    git: probe("git"),
    python: null,
    claude: probe("claude"),
    codex: probe("codex"),
    agy: probe("agy"), // the CLI of Antigravity; its version is just a number
  };
  const py = detectPython();
  tools.python = py.python;
  if (!tools.git) add("warn", "tools", "git not found");
  if (!tools.python && py.incompatible.length) {
    const found = py.incompatible.map((x) => `${x.command}: ${x.version}`).join("; ");
    add("warn", "tools", `only incompatible Python found (${found}); the audits need Python ${PYTHON_MIN.join(".")}+ (audits will be SKIPPED; project commands are used instead)`);
  } else if (!tools.python) add("warn", "tools", "Python not found (audits will be SKIPPED; project commands are used instead)");

  const { manifest, error } = loadManifest(projectDir);
  if (error) add("error", ".redevkit/manifest.json", `${error} (with a valid version in git: git checkout HEAD -- .redevkit/manifest.json, then redevkit update; redevkit init tells the other ways)`);
  if (!manifest && !error) add("error", ".redevkit/manifest.json", "REDEVKIT is not installed here (run redevkit init)");
  let budgets = {};
  if (manifest) {
    setLang(manifest.lang);
    const drift = managedDrift(projectDir, manifest);
    // A missing pipeline file breaks the commands; a knowledge skill or persona may be deleted on purpose.
    for (const f of drift.missing) add(isPipelineCore(f) ? "error" : "warn", f, "managed file missing (run redevkit update --restore)");
    for (const f of drift.modified) add("info", f, "managed file modified locally (kept by update)");

    // Installed files per target: frontmatter, placeholders, links, catalog budget.
    // M1: only regular files are read (a directory or a broken link at a managed path is already
    // reported by the drift check above), and the .redevkit/ files both targets share are reported once.
    const seen = new Set();
    const sharedText = new Map();
    const onDiskCache = new Map();
    const onDisk = (rel) => {
      if (!isSafeRelative(rel)) return false;
      if (!onDiskCache.has(rel)) onDiskCache.set(rel, fs.existsSync(resolveInside(projectDir, rel)));
      return onDiskCache.get(rel);
    };
    // With Codex and Antigravity, .agents/skills holds the form of the two.
    const sharedSkills = manifest.targets.includes("codex") && manifest.targets.includes("antigravity");
    for (const target of manifest.targets) {
      const files = new Map();
      for (const rel of Object.keys(manifest.files)) {
        const isShared = rel.startsWith(".redevkit/");
        if (!TARGET_FILES[target].test(rel) && !isShared) continue;
        if (isShared && sharedText.has(rel)) {
          files.set(rel, sharedText.get(rel));
          continue;
        }
        const abs = resolveInside(projectDir, rel);
        let st = null;
        try {
          st = fs.lstatSync(abs);
        } catch {
          // missing: reported by the drift check
        }
        if (!st?.isFile()) continue;
        const text = /\.(md|toml|yaml|json)$/.test(rel) ? readText(abs) : "";
        if (isShared) sharedText.set(rel, text);
        files.set(rel, text);
      }
      // CLI-06: these files are the project's now; the maintainers' rules for the kit text do not apply.
      const r = validateRendered(files, target, { kitRules: false, onDisk, shared: sharedSkills && target !== "claude" });
      for (const i of r.issues) {
        const key = `${i.level}|${i.file}|${i.message}`;
        if (seen.has(key)) continue;
        seen.add(key);
        issues.push(i);
      }
      budgets[target] = measureCatalog(files, target);
    }

    // The user's files the CLI edits: what init, update and uninstall refuse to write back is an error here.
    const userFile = (rel) => {
      const abs = path.join(projectDir, ...rel.split("/"));
      if (!rightKind(add, rel, abs)) return false;
      if (exists(abs) && readUtf8(abs) === null) {
        add("error", rel, "is not UTF-8 text (Windows-1252 or UTF-16?): convert it; init, update and uninstall do not change it as it is");
        return false;
      }
      return true;
    };

    if (manifest.targets.includes("codex") && hasCodexOverride(projectDir)) add("warn", "AGENTS.override.md", "Codex reads this file instead of AGENTS.md, so it does not see the REDEVKIT rules: move its content to AGENTS.md");

    // AGENTS.md
    const agentsAbs = path.join(projectDir, "AGENTS.md");
    if (!exists(agentsAbs)) add("error", "AGENTS.md", "missing");
    else if (userFile("AGENTS.md")) {
      const text = readText(agentsAbs);
      const size = Buffer.byteLength(text, "utf8");
      if (size > AGENTS_MAX && manifest.targets.includes("codex")) add("error", "AGENTS.md", `${size} bytes: above the 32 KiB Codex default, it will be truncated`);
      try {
        if (!findBlock(text)) add("error", "AGENTS.md", "REDEVKIT block missing (run redevkit update)");
        else {
          const inner = blockInner(text);
          const found = validateAgentsBlock(inner, { kitRules: false, targets: manifest.targets }).issues;
          issues.push(...found);
          // Only the CLI version that installed the block can render it again: another one does not compare.
          if (!found.length && manifest.version === packageVersion()) {
            const lines = (s) => s.split("\n").map((l) => l.trim()).filter(Boolean);
            const [wanted, now] = [lines(renderAgentsBlock({ targets: manifest.targets, lang: manifest.lang })), lines(inner)];
            const lost = wanted.filter((l) => !now.includes(l)).length;
            if (lost) add("error", "AGENTS.md", `${lost} line(s) of the REDEVKIT block are missing or changed: run redevkit update, which writes the block again`);
            else if (wanted.join("\n") !== now.join("\n")) add("warn", "AGENTS.md", "the REDEVKIT block was edited, and redevkit update writes it again: move your text out of the block");
          }
        }
      } catch (err) {
        add("error", "AGENTS.md", err.message);
      }
    }
    if (manifest.targets.includes("claude")) {
      const claudeAbs = path.join(projectDir, "CLAUDE.md");
      // Without a CLAUDE.md, recent Claude Code versions read AGENTS.md directly; the pointer serves the
      // others (code.claude.com/docs/en/memory). A link to AGENTS.md is a pointer too (CLI-08).
      if (!exists(claudeAbs)) add("warn", "CLAUDE.md", "missing pointer to AGENTS.md (older Claude Code versions and some sessions do not read AGENTS.md without it; run redevkit update)");
      else if (claudeLinksToAgents(projectDir)) {
        // nothing to check: CLAUDE.md is AGENTS.md
      } else if (!userFile("CLAUDE.md")) {
        // reported by userFile
      } else if (isLinkText(readText(claudeAbs))) add("error", "CLAUDE.md", "symbolic link to AGENTS.md checked out as text (git core.symlinks=false): Claude Code does not read AGENTS.md through it; run git rm --cached CLAUDE.md, delete it and run redevkit update");
      else if (!importsAgents(readText(claudeAbs))) add("error", "CLAUDE.md", "does not import @AGENTS.md");
      else if (hasContentBesidesPointer(readText(claudeAbs), LANGS.map((lang) => renderClaudePointer({ lang })))) add("warn", "CLAUDE.md", "has content besides the pointer; move it to AGENTS.md");
    }

    // Managed config entries (D51).
    const entries = loadRuntimeEntries();
    // CLI-04: offered by an earlier run and gone = removed by the user, which update respects.
    const offered = offeredEntries(manifest.config);
    if (manifest.targets.includes("claude")) {
      const abs = path.join(projectDir, ...CONFIG_FILES.claude.split("/"));
      if (!exists(abs)) {
        if (offered.claude.length) add("info", CONFIG_FILES.claude, "missing: removed by you, with the managed allow entries (kept out by update; redevkit update --restore adds them back)");
        else add("warn", CONFIG_FILES.claude, "missing: managed allow entries never added (run redevkit update)");
      } else if (userFile(CONFIG_FILES.claude)) {
        try {
          const parsed = JSON.parse(readText(abs)) ?? {};
          const permissions = parsed?.permissions;
          const allow = permissions?.allow ?? [];
          // M3: a non-list would throw (reported as invalid JSON) or, as a string, match substrings.
          if (!Array.isArray(allow)) add("error", CONFIG_FILES.claude, "permissions.allow is not an array");
          else {
            const held = heldByDeny(entries.claudeAllow, permissions);
            const missing = entries.claudeAllow.filter((e) => !allow.includes(e) && !held.includes(e));
            const removed = missing.filter((e) => removedByUser(e, allow, offered.claude)).length;
            if (removed) add("info", CONFIG_FILES.claude, `${removed} managed allow entr(ies) absent: removed by you (kept out by update; redevkit update --restore adds them back)`);
            if (missing.length > removed) add("warn", CONFIG_FILES.claude, `${missing.length - removed} managed allow entr(ies) never added (run redevkit update)`);
            if (held.length) add("info", CONFIG_FILES.claude, `${held.length} PowerShell allow entries left out: permissions.deny has a Bash rule with no PowerShell form, and they would keep the PowerShell tool on beside it`);
            if (denyMissesPowerShell(permissions)) add("warn", CONFIG_FILES.claude, "permissions.deny has Bash rules, which do not cover the PowerShell tool, and the PowerShell allow entries keep that tool on (Windows): add the PowerShell form of the deny rules");
          }
        } catch (err) {
          add("error", CONFIG_FILES.claude, `invalid JSON: ${err.message}`);
        }
      }
    }
    if (manifest.targets.includes("codex")) {
      const abs = path.join(projectDir, ...CONFIG_FILES.codex.split("/"));
      const present = userFile(CONFIG_FILES.codex) ? codexEntriesPresent(exists(abs) ? readText(abs) : null, entries.codexEntries) : [];
      // B5: an invalid file is one error, not one per managed key.
      if (present.some((e) => e.invalid)) add("error", CONFIG_FILES.codex, "file is invalid TOML");
      else for (const e of present.filter((x) => !x.present)) {
        if (offered.codex.includes(`${e.table}.${e.key}`)) add("info", CONFIG_FILES.codex, `${e.table}.${e.key} not set: removed by you (kept out by update; redevkit update --restore adds it back)`);
        else add("warn", CONFIG_FILES.codex, `${e.table}.${e.key} not set (run redevkit update)`);
      }
      const trust = codexTrust(projectDir);
      if (!trust.known) add("info", "codex", "could not read ~/.codex/config.toml to check project trust");
      else if (!trust.trusted) add("warn", "codex", "project is not trusted in Codex: .codex/agents and .codex/config.toml are ignored (personas run inline)");
    }

    if (manifest.targets.includes("antigravity")) checkAntigravity(projectDir, add);

    for (const i of checkMemory(projectDir, manifest.lang)) issues.push(i);
  }
  rightKind(add, "specs", path.join(projectDir, "specs"), "directory");
  for (const d of duplicateFeatureNumbers(projectDir)) add("error", "specs/", `duplicate feature number ${d.number}: ${d.dirs.join(", ")} (renumber one)`);

  const errors = issues.filter((i) => i.level === "error");
  const report = { ok: errors.length === 0, tools, budgets, issues };
  if (manifest?.targets.includes("antigravity")) report.antigravityRules = antigravityPermissions();
  if (opts.json) log(JSON.stringify(report, null, 2));
  else {
    const pt = getLang() === "pt-BR";
    log(`node ${tools.node} · git ${tools.git ? "ok" : "-"} · python ${tools.python ? tools.python.command : "-"} · claude ${tools.claude ? "ok" : "-"} · codex ${tools.codex ? "ok" : "-"} · agy ${tools.agy ?? "-"}`);
    // The budget of Antigravity is in tokens and counts the agents too.
    for (const [target, b] of Object.entries(budgets)) log(b.tokens !== undefined ? t("antigravityBudget", b) : `${pt ? "catálogo" : "catalog"} ${target}: ${b.count} skills, ${b.total}/${b.limit} ${pt ? "caracteres" : "chars"}`);
    for (const i of issues) log(`${i.level.toUpperCase().padEnd(5)} ${i.file}: ${i.message}`);
    if (report.antigravityRules) printAntigravityRules({ out: log });
    log(errors.length ? `${errors.length} ${pt ? "erro(s)" : "error(s)"}` : pt ? "Nenhum erro." : "No errors.");
  }
  return report;
};
