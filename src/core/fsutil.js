// File-system helpers: atomic writes, symlink-safe removal, hashing, path normalization.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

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

export const readText = (p) => {
  const raw = fs.readFileSync(p, "utf8");
  return raw.charCodeAt(0) === 0xfeff ? raw.slice(1) : raw;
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

/** Write a file atomically: temp file in the same directory + rename (Y18, C2). */
export const atomicWrite = (abs, data) => {
  const dir = path.dirname(abs);
  fs.mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.${path.basename(abs)}.redevkit-${process.pid}-${crypto.randomBytes(4).toString("hex")}.tmp`);
  pendingTemps.add(tmp);
  try {
    fs.writeFileSync(tmp, data);
    try {
      fs.renameSync(tmp, abs);
    } catch (err) {
      // Windows can refuse rename over a file held open by another process; fall back to copy.
      if (err.code === "EPERM" || err.code === "EACCES" || err.code === "EBUSY") {
        fs.copyFileSync(tmp, abs);
        fs.rmSync(tmp, { force: true });
      } else {
        throw err;
      }
    }
  } finally {
    pendingTemps.delete(tmp);
    if (fs.existsSync(tmp)) fs.rmSync(tmp, { force: true });
  }
};

/** Write a project-relative file, refusing to write through links. */
export const writeInside = (root, rel, data) => {
  const abs = resolveInside(root, rel);
  if (crossesLink(root, abs)) throw new Error(`Refusing to write through a symbolic link: ${rel}`);
  atomicWrite(abs, data);
};

/**
 * Preflight of writeInside/removeInside: throws the same error they would, without touching the
 * disk. Commands check every path first so a refusal never leaves a half-applied operation.
 */
export const assertWritable = (root, rel) => {
  const abs = resolveInside(root, rel);
  if (crossesLink(root, abs)) throw new Error(`Refusing to write through a symbolic link: ${rel}`);
  // A3: a file where a parent directory must be, or a directory where the file must be, would make
  // the write fail halfway through the operation (ENOTDIR, EISDIR): refuse it here instead.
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
    const last = i === segs.length - 1;
    if (!last && !st.isDirectory()) throw new Error(`A file is in the way of ${rel}: ${toPosix(path.relative(rootAbs, current))} is not a directory`);
    if (last && st.isDirectory()) throw new Error(`Refusing to overwrite a directory with a file: ${rel}`);
  }
  return abs;
};

export const assertRemovable = (root, rel) => {
  const abs = resolveInside(root, rel);
  if (crossesLink(root, path.dirname(abs))) throw new Error(`Refusing to delete through a symbolic link: ${rel}`);
  let st = null;
  try {
    st = fs.lstatSync(abs);
  } catch {
    // absent: nothing to delete
  }
  if (st?.isDirectory()) throw new Error(`Refusing to delete a directory as a file: ${rel}`);
  return abs;
};

/** Delete one project-relative file, never following links; prune empty parents up to root. */
export const removeInside = (root, rel, { pruneParents = true } = {}) => {
  const abs = resolveInside(root, rel);
  const parent = path.dirname(abs);
  if (crossesLink(root, parent)) throw new Error(`Refusing to delete through a symbolic link: ${rel}`);
  let st;
  try {
    st = fs.lstatSync(abs);
  } catch {
    return false;
  }
  if (st.isDirectory()) throw new Error(`Refusing to delete a directory as a file: ${rel}`);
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
