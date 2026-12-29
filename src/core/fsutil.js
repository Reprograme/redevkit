// File-system helpers: atomic writes, symlink-safe removal, hashing, path normalization.
import { isUtf8 } from "node:buffer";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { t } from "./i18n.js";

/** Temp files created by atomic writes that are still in flight (cleaned on SIGINT, C2). */
const pendingTemps = new Set();

export const toPosix = (value) => value.split(path.sep).join("/").replace(/\\/g, "/");

export const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

const toBuffer = (data) => (Buffer.isBuffer(data) ? data : Buffer.from(String(data), "utf8"));

/** Binary sniff: a NUL byte anywhere means the content is not text (same idea as git). */
export const isBinary = (data) => toBuffer(data).includes(0);

/** Text content with CRLF turned into LF; binary content is returned untouched. */
export const normalizeEol = (data) => {
  const buf = toBuffer(data);
  if (!buf.includes(13) || isBinary(buf)) return buf;
  return Buffer.from(buf.toString("latin1").replace(/\r\n/g, "\n"), "latin1"); // latin1 keeps every byte
};

/**
 * Hash of a managed file's content, the same for LF and CRLF copies of a text file. A checkout
 * with `core.autocrlf=true` (the Git for Windows default) rewrites every text file with CRLF;
 * that must not count as a local modification.
 */
export const contentHash = (data) => sha256(normalizeEol(data));

/** Files that must never break or be counted by any command (Y12). */
export const JUNK_FILES = new Set(["desktop.ini", "thumbs.db", ".ds_store"]);
export const isJunk = (name) => JUNK_FILES.has(name.toLowerCase());

/** A relative POSIX path that stays inside its root. */
export const isSafeRelative = (rel) => {
  if (typeof rel !== "string" || !rel || rel.includes("\0")) return false;
  const norm = toPosix(rel);
  if (path.posix.isAbsolute(norm) || path.win32.isAbsolute(rel) || /^[a-zA-Z]:/.test(norm)) return false;
  return !norm.split("/").some((seg) => seg === ".." || seg === "" || seg === ".");
};

/** `dir` with exactly one trailing separator: a drive or file-system root (C:\, /) already has one (M9). */
const withSep = (dir) => (dir.endsWith(path.sep) ? dir : dir + path.sep);

/** True when the relative path `rel` (from path.relative) leaves its base: "..", "../x", not "..x" (M9). */
const leavesBase = (rel) => rel === ".." || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel);

export const resolveInside = (root, rel) => {
  if (!isSafeRelative(rel)) throw new Error(`Unsafe relative path: ${rel}`);
  const abs = path.resolve(root, ...toPosix(rel).split("/"));
  const rootAbs = path.resolve(root);
  if (abs !== rootAbs && !abs.startsWith(withSep(rootAbs))) throw new Error(`Path escapes root: ${rel}`);
  return abs;
};

export const exists = (p) => {
  try {
    fs.lstatSync(p);
    return true;
  } catch {
    return false;
  }
};

const stripBom = (s) => (s.charCodeAt(0) === 0xfeff ? s.slice(1) : s);

export const readText = (p) => stripBom(fs.readFileSync(p, "utf8"));

/**
 * Text of a file the CLI may write back, or null when it is not UTF-8 text (Windows-1252 or UTF-16, as
 * Windows PowerShell 5.1 writes): decoded leniently, it would lose bytes for good.
 */
export const readUtf8 = (p) => {
  const raw = fs.readFileSync(p);
  return isUtf8(raw) && !raw.includes(0) ? stripBom(raw.toString("utf8")) : null;
};

/**
 * True when `abs` or any directory between `root` and `abs` is a symbolic link or junction.
 * Used before writing or deleting so we never follow a link out of the project (Y3, Y9).
 */
export const crossesLink = (root, abs) => {
  const rootAbs = path.resolve(root);
  const rel = path.relative(rootAbs, path.resolve(abs));
  if (leavesBase(rel)) return true;
  let current = rootAbs;
  for (const seg of rel.split(path.sep).filter(Boolean)) {
    current = path.join(current, seg);
    let st;
    try {
      st = fs.lstatSync(current);
    } catch {
      return false; // does not exist yet: nothing below can be a link
    }
    if (st.isSymbolicLink()) return true;
  }
  return false;
};

/**
 * Files that belong to the user and that the CLI edits in place (the context and config files). On
 * Windows their access list lives in the file itself, so they are written without replacing it.
 */
export const USER_FILES = new Set(["AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".codex/config.toml"]);

/** Permission bits of a file (POSIX), or undefined when it does not exist or on Windows. */
export const fileMode = (abs) => {
  if (process.platform === "win32") return undefined;
  try {
    return fs.statSync(abs).mode & 0o777;
  } catch {
    return undefined;
  }
};

/**
 * Write a file atomically: temp file in the same directory + rename (Y18, C2).
 * The permissions of an existing file are kept: on POSIX the temp file gets its mode (or `mode`, for
 * a file that does not exist yet); on Windows a rename would swap the file's access list for the one
 * inherited from the directory, so with `inPlace` an existing file gets the content copied over it.
 * A file with another name (a hard link, such as CLAUDE.md made from AGENTS.md with `mklink /H`) is
 * always replaced, never copied over: the copy would change the content under the other name too.
 */
export const atomicWrite = (abs, data, { mode = undefined, inPlace = false } = {}) => {
  const dir = path.dirname(abs);
  fs.mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.${path.basename(abs)}.redevkit-${process.pid}-${crypto.randomBytes(4).toString("hex")}.tmp`);
  const bits = fileMode(abs) ?? mode;
  const old = fs.statSync(abs, { throwIfNoEntry: false });
  const steps = [() => fs.renameSync(tmp, abs)];
  if (!(old?.nlink > 1)) steps.push(() => fs.copyFileSync(tmp, abs));
  if (inPlace && process.platform === "win32" && old) steps.reverse();
  pendingTemps.add(tmp);
  try {
    if (bits === undefined) fs.writeFileSync(tmp, data);
    else {
      fs.writeFileSync(tmp, data, { mode: bits & 0o700 }); // never readable by others while it is a temp file
      fs.chmodSync(tmp, bits); // exact bits, whatever the umask
    }
    try {
      steps[0]();
    } catch (err) {
      // Windows can refuse a rename over a file held open by another process; try the other way.
      if (steps.length < 2 || !["EPERM", "EACCES", "EBUSY"].includes(err.code)) throw err;
      steps[1]();
    }
  } finally {
    pendingTemps.delete(tmp);
    if (fs.existsSync(tmp)) fs.rmSync(tmp, { force: true });
  }
};

/** Write a project-relative file, refusing to write through links. */
export const writeInside = (root, rel, data, { mode = undefined } = {}) => {
  const abs = resolveInside(root, rel);
  if (crossesLink(root, abs)) throw new Error(t("writeThroughLink", { file: rel }));
  atomicWrite(abs, data, { mode, inPlace: USER_FILES.has(toPosix(rel)) });
};

/**
 * Preflight of writeInside/removeInside: throws the same error they would, without touching the
 * disk. Commands check every path first so a refusal never leaves a half-applied operation.
 */
export const assertWritable = (root, rel) => {
  const abs = resolveInside(root, rel);
  // One walk for both checks. A link on the way is refused as crossesLink does (resolveInside already
  // keeps the path inside the root). A3: a file where a parent directory must be, or a directory
  // where the file must be, would make the write fail halfway through the operation (ENOTDIR,
  // EISDIR): refuse it here instead.
  const rootAbs = path.resolve(root);
  let current = rootAbs;
  const segs = path.relative(rootAbs, abs).split(path.sep).filter(Boolean);
  for (const [i, seg] of segs.entries()) {
    current = path.join(current, seg);
    let st;
    try {
      st = fs.lstatSync(current);
    } catch {
      break; // does not exist yet: nothing below it can be in the way
    }
    if (st.isSymbolicLink()) throw new Error(t("writeThroughLink", { file: rel }));
    const last = i === segs.length - 1;
    if (!last && !st.isDirectory()) throw new Error(t("fileInTheWay", { file: rel, dir: toPosix(path.relative(rootAbs, current)) }));
    if (last && st.isDirectory()) throw new Error(t("overwriteDirectory", { file: rel }));
  }
  return abs;
};

export const assertRemovable = (root, rel) => {
  const abs = resolveInside(root, rel);
  if (crossesLink(root, path.dirname(abs))) throw new Error(t("deleteThroughLink", { file: rel }));
  let st = null;
  try {
    st = fs.lstatSync(abs);
  } catch {
    // absent: nothing to delete
  }
  if (st?.isDirectory()) throw new Error(t("deleteDirectory", { file: rel }));
  return abs;
};

/** Delete one project-relative file, never following links; prune empty parents up to root. */
export const removeInside = (root, rel, { pruneParents = true } = {}) => {
  const abs = resolveInside(root, rel);
  const parent = path.dirname(abs);
  if (crossesLink(root, parent)) throw new Error(t("deleteThroughLink", { file: rel }));
  let st;
  try {
    st = fs.lstatSync(abs);
  } catch {
    return false;
  }
  if (st.isDirectory()) throw new Error(t("deleteDirectory", { file: rel }));
  fs.unlinkSync(abs); // for a link this removes the link itself, never its target
  if (pruneParents) pruneEmptyParents(root, parent);
  return true;
};

export const pruneEmptyParents = (root, startDir) => {
  const rootAbs = path.resolve(root);
  let current = path.resolve(startDir);
  while (current !== rootAbs && current.startsWith(withSep(rootAbs))) {
    let entries;
    try {
      entries = fs.readdirSync(current);
    } catch {
      break;
    }
    const meaningful = entries.filter((e) => !isJunk(e));
    if (meaningful.length > 0) break;
    for (const junk of entries) fs.rmSync(path.join(current, junk), { force: true });
    try {
      fs.rmdirSync(current);
    } catch {
      break;
    }
    current = path.dirname(current);
  }
};

/** What is at a project-relative path now: null (nothing), { data, mode } or { link }. */
const snapshot = (root, rel) => {
  const abs = resolveInside(root, rel);
  if (!exists(abs)) return null;
  if (fs.lstatSync(abs).isSymbolicLink()) return { link: fs.readlinkSync(abs) };
  return { data: fs.readFileSync(abs), mode: fileMode(abs) };
};

const sameSnapshot = (a, b) => (a === null || b === null ? a === b : a.link === b.link && (a.link !== undefined || a.data.equals(b.data)));

/**
 * Run `apply({ write, remove })`, a group of changes that all happen or none does. When one of them
 * fails, the ones already made are undone, newest first; a file that still has its old content is
 * left alone, because whatever blocked the write may still hold it. Throws { cause, notUndone }: the
 * original error and the paths that could not be put back (normally none).
 */
export const allOrNothing = (root, apply) => {
  const journal = [];
  const record = (rel) => {
    const before = snapshot(root, rel);
    journal.push({ rel, before });
    return before;
  };
  try {
    return apply({
      write: (rel, data, opts) => {
        if (record(rel)?.data?.equals(toBuffer(data))) return; // already there: another program may hold it open
        writeInside(root, rel, data, opts);
      },
      remove: (rel, opts) => {
        record(rel);
        return removeInside(root, rel, opts);
      },
    });
  } catch (cause) {
    const notUndone = [];
    for (const { rel, before } of journal.reverse()) {
      try {
        if (sameSnapshot(snapshot(root, rel), before)) {
          if (before === null) pruneEmptyParents(root, path.dirname(resolveInside(root, rel))); // made for a write that failed
          continue;
        }
        if (before === null || before.link !== undefined) removeInside(root, rel);
        if (before?.link !== undefined) fs.symlinkSync(before.link, resolveInside(root, rel));
        else if (before) writeInside(root, rel, before.data, { mode: before.mode });
      } catch {
        notUndone.push(rel);
      }
    }
    throw Object.assign(new Error(cause?.message ?? String(cause)), { cause, notUndone });
  }
};

/** Recursive file listing (POSIX relative paths), skipping junk files and never following links. */
export const listFiles = (root, { skipDirs = new Set(["node_modules", ".git", "__pycache__"]) } = {}) => {
  const out = [];
  if (!exists(root)) return out;
  const visit = (dir) => {
    const entries = fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    for (const e of entries) {
      if (isJunk(e.name)) continue;
      const abs = path.join(dir, e.name);
      if (e.isDirectory()) {
        if (!skipDirs.has(e.name)) visit(abs);
      } else if (e.isFile()) {
        out.push(toPosix(path.relative(root, abs)));
      }
    }
  };
  visit(root);
  return out;
};

/**
 * Content hash of a file (see contentHash), "symlink", "not-a-file", or undefined when absent.
 * `recorded` is the hash the manifest holds for the file. A manifest written by CLI <= 1.0.3 holds
 * raw-byte hashes: when the bytes on disk still match one, the file is unchanged and the recorded
 * hash is returned as is.
 */
export const hashFileIfExists = (abs, recorded = null) => {
  let st;
  try {
    st = fs.lstatSync(abs);
  } catch (err) {
    // A4: only a path that is not there counts as absent. Any other error (EACCES, EBUSY, EPERM) is
    // thrown: taken as "absent", the file would be reported deleted and a rollback would remove it.
    if (err.code === "ENOENT" || err.code === "ENOTDIR") return undefined;
    throw err;
  }
  if (st.isSymbolicLink()) return "symlink";
  if (!st.isFile()) return "not-a-file";
  const buf = fs.readFileSync(abs);
  const hash = contentHash(buf);
  if (recorded && recorded !== hash && sha256(buf) === recorded) return recorded;
  return hash;
};

/** True when another process with this id runs. */
const isAlive = (pid) => {
  if (pid === process.pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (err) {
    return err.code === "EPERM";
  }
};

/** Remove the temp files that atomicWrite left next to these files in a process that was killed. */
export const removeStaleTemps = (root, rels) => {
  const names = new Map(); // directory -> base names
  for (const rel of rels) {
    const abs = resolveInside(root, rel);
    if (crossesLink(root, path.dirname(abs))) continue;
    names.set(path.dirname(abs), (names.get(path.dirname(abs)) ?? new Set()).add(path.basename(abs)));
  }
  for (const [dir, bases] of names) {
    try {
      const stale = fs.readdirSync(dir).filter((e) => {
        const [, base, pid] = /^\.(.+)\.redevkit-(\d+)-[0-9a-f]{8}\.tmp$/.exec(e) ?? [];
        return bases.has(base) && !isAlive(Number(pid)); // a command whose lock was taken over may still be writing
      });
      for (const e of stale) fs.rmSync(path.join(dir, e), { force: true });
      if (stale.length) pruneEmptyParents(root, dir);
    } catch {
      // no such directory, or a file in use: best effort
    }
  }
};

export const cleanupPendingTemps = () => {
  for (const tmp of pendingTemps) {
    try {
      fs.rmSync(tmp, { force: true });
    } catch {
      // best effort
    }
  }
  pendingTemps.clear();
};

/** Test hook: number of atomic-write temp files still in flight (used by test/core.test.js). */
export const pendingTempCount = () => pendingTemps.size;
