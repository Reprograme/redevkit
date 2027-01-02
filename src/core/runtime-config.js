// Managed runtime configuration (D51): only permissions.allow in .claude/settings.json and two
// keys in .codex/config.toml. Nothing else is ever written.
import { isDeepStrictEqual } from "node:util";
import { parse as tomlParse } from "smol-toml";
import { withEolOf } from "./context-files.js";

export const MARK = "# redevkit:managed";

const nl = (s) => s.replace(/\r\n?/g, "\n");
const stripBom = (s) => (s.charCodeAt(0) === 0xfeff ? s.slice(1) : s);

/**
 * What every CLI up to 1.5.2 offered. Its manifests record only what it wrote (config.claudeAllow,
 * config.codexKeys): an entry the user already had is not there, although it had been offered.
 */
const OFFERED_1_5_2 = [
  "Bash(git status *)", "Bash(git rev-parse *)", "Bash(git branch --show-current)", "Bash(npm test *)", "Bash(npm run test *)", "Bash(pnpm test *)", "Bash(yarn test *)",
  "Bash(npx vitest run *)", "Bash(npx jest *)", "Bash(npx playwright test *)", "Bash(pytest *)", "Bash(python -m pytest *)", "Bash(go test *)", "Bash(cargo test *)",
  "Bash(dotnet test *)", "Bash(python .redevkit/audits/*)", "Bash(python3 .redevkit/audits/*)", "Bash(py -3 .redevkit/audits/*)",
];
const CODEX_1_5_2 = [
  { table: "features", key: "default_mode_request_user_input", value: "true" },
  { table: "skills", key: "max_context_tokens", value: "10000" },
];

/**
 * Entries that changed their text, new to old: the user's decision about the old one still counts. Up
 * to 1.5.2 one wildcard covered every audit script; now each safe script has its own entry.
 */
const RENAMED = {
  "Bash(npx --no-install vitest run *)": "Bash(npx vitest run *)",
  "Bash(npx --no-install jest *)": "Bash(npx jest *)",
  "Bash(npx --no-install playwright test *)": "Bash(npx playwright test *)",
};
const oldText = (entry) => RENAMED[entry] ?? entry.replace(/^(Bash\((?:python3?|py -3) \.redevkit\/audits\/)\w+\.py \*\)$/, "$1*)");

const keyId = ({ table, key }) => `${table}.${key}`;

/**
 * The entries an earlier run offered, written by it or already there: one of them that is not in the
 * file now was removed by the user. `config` is the manifest's; claudeOffered and codexOffered are
 * absent in manifests up to 1.5.2, and when that config file could never be read.
 */
export const offeredEntries = (config) => {
  const seen = (offered, written, until152) => (Array.isArray(written) ? [...new Set([...(offered ?? until152), ...written])] : (offered ?? []));
  const keys = config?.codexKeys;
  return {
    claude: seen(config?.claudeOffered, config?.claudeAllow, OFFERED_1_5_2),
    codex: seen(config?.codexOffered, Array.isArray(keys) ? keys.map(keyId) : null, CODEX_1_5_2.map(keyId)),
  };
};

/**
 * True when `entry`, which is not in the list `allow`, was offered before (also under its old text). A
 * PowerShell entry, new in 2.1.1, follows the decision about its Bash twin.
 */
export const removedByUser = (entry, allow, offered) => {
  if (offered.includes(entry) || (offered.includes(oldText(entry)) && !allow.includes(oldText(entry)))) return true;
  const twin = entry.replace(/^PowerShell\(/, "Bash(");
  return twin !== entry && !allow.includes(twin) && removedByUser(twin, allow, offered);
};

const hasRule = (permissions, tool, lists) => lists.some((k) => Array.isArray(permissions?.[k]) && permissions[k].some((e) => typeof e === "string" && (e === tool || e.startsWith(`${tool}(`))));

/**
 * The entries that would weaken a rule of the user. On Windows with Git Bash, a Bash deny rule turns the
 * PowerShell tool off, because the rule does not cover it, and a PowerShell rule keeps the tool on
 * (code.claude.com/docs/en/tools-reference, "Bash deny rules also turn off the PowerShell tool"). So a
 * file that denies a Bash command and has no PowerShell rule does not get the PowerShell entries.
 */
export const heldByDeny = (entries, permissions) =>
  hasRule(permissions, "Bash", ["deny"]) && !hasRule(permissions, "PowerShell", ["allow", "ask", "deny"]) ? entries.filter((e) => e.startsWith("PowerShell(")) : [];

/** True when the PowerShell tool stays on beside a Bash deny rule that has no PowerShell form. */
export const denyMissesPowerShell = (permissions) => hasRule(permissions, "Bash", ["deny"]) && hasRule(permissions, "PowerShell", ["allow"]) && !hasRule(permissions, "PowerShell", ["ask", "deny"]);

/**
 * Merge allow entries into settings.json text.
 * `managed` lists the entries the CLI added before (manifest config.claudeAllow) and `offered` those
 * the user has already seen (offeredEntries). An offered one that is no longer in the file was
 * removed by the user and stays out, unless `restore` (CLI-04); a managed one that left the kit is
 * taken out of the file (CLI-05). `held` are the ones a deny rule of the user keeps out (heldByDeny).
 * Returns { ok, text, added, retired, held, owned and offered (for the manifest), error, created }. On
 * invalid JSON: ok=false and nothing to write.
 */
export const mergeClaudeSettings = (existing, entries, { managed = [], offered = managed, restore = false } = {}) => {
  let data = {};
  const missing = existing === null || existing === undefined;
  const fresh = () => `${JSON.stringify({ permissions: { allow: [...entries] } }, null, 2)}\n`;
  // The file a first init cut short created (no manifest, no backup): ours, as in the first run.
  if (!managed.length && !offered.length && !missing && String(existing).replace(/\r\n/g, "\n") === fresh()) return { ok: true, text: String(existing), added: [], retired: [], owned: [...entries], offered: [...entries], created: true, changed: false };
  const ours = managed.filter((e) => entries.includes(e));
  // The whole file was removed: the same decision for every entry.
  if (missing && offered.length && !restore) return { ok: true, text: null, added: [], retired: [], owned: ours, offered: [...entries], created: false, changed: false };
  const created = missing;
  if (!created) {
    const src = stripBom(String(existing));
    if (src.trim() !== "") {
      try {
        data = JSON.parse(src);
      } catch (err) {
        return { ok: false, error: `invalid JSON: ${err.message}` };
      }
      if (typeof data !== "object" || data === null || Array.isArray(data)) return { ok: false, error: "settings root is not an object" };
    }
  }
  if (data.permissions !== undefined && (typeof data.permissions !== "object" || data.permissions === null || Array.isArray(data.permissions))) {
    return { ok: false, error: "permissions is not an object" };
  }
  data.permissions = data.permissions ?? {};
  if (data.permissions.allow !== undefined && !Array.isArray(data.permissions.allow)) return { ok: false, error: "permissions.allow is not an array" };
  const left = new Set(managed.filter((e) => !entries.includes(e)));
  const before = data.permissions.allow ?? [];
  const retired = before.filter((e) => left.has(e));
  const allow = before.filter((e) => !left.has(e));
  const held = heldByDeny(entries, data.permissions);
  const added = [];
  for (const e of entries) {
    if (!allow.includes(e) && !held.includes(e) && (restore || !removedByUser(e, before, offered))) {
      allow.push(e);
      added.push(e);
    }
  }
  data.permissions.allow = allow;
  return {
    ok: true,
    text: withEolOf(`${JSON.stringify(data, null, 2)}\n`, existing),
    added,
    retired,
    held,
    owned: [...new Set([...ours, ...added])],
    offered: entries.filter((e) => !held.includes(e) || offered.includes(e)),
    created,
    changed: added.length > 0 || retired.length > 0 || created,
  };
};

/**
 * Remove previously added entries. Returns { ok, text|null (null = delete file), removed }: `text` is
 * undefined when none of the entries is in the file, which is then left alone (M6, as A16 for Codex).
 */
export const unmergeClaudeSettings = (existing, entries, { deleteIfEmpty = false } = {}) => {
  if (existing === null || existing === undefined) return { ok: true, text: undefined, removed: [] };
  let data;
  try {
    data = JSON.parse(stripBom(String(existing)));
  } catch (err) {
    return { ok: false, error: `invalid JSON: ${err.message}` };
  }
  const allow = data?.permissions?.allow;
  if (!Array.isArray(allow)) return { ok: true, text: undefined, removed: [] };
  const set = new Set(entries);
  const removed = allow.filter((e) => set.has(e));
  if (removed.length === 0) return { ok: true, text: undefined, removed };
  data.permissions.allow = allow.filter((e) => !set.has(e));
  if (data.permissions.allow.length === 0) delete data.permissions.allow;
  if (Object.keys(data.permissions).length === 0) delete data.permissions;
  if (deleteIfEmpty && Object.keys(data).length === 0) return { ok: true, text: null, removed };
  return { ok: true, text: withEolOf(`${JSON.stringify(data, null, 2)}\n`, existing), removed };
};

/** A line the CLI wrote: the marker ends it, outside a comment line or a string of the user that quotes it. */
const isOwnedLine = (l) => /^(?!\s*#).*\s# redevkit:managed(?: inline=[A-Za-z0-9_.-]+)?\s*$/.test(l);

const headerRe = (table) => new RegExp(`^\\s*\\[\\s*${table.replace(/\./g, "\\.")}\\s*\\]\\s*(#.*)?$`);
const anyHeaderRe = /^\s*\[\[?[^\]]+\]\]?\s*(#.*)?$/;

const getPath = (obj, table, key) => {
  let cur = obj;
  for (const part of table.split(".")) {
    if (cur === null || typeof cur !== "object") return undefined;
    cur = cur[part];
  }
  return cur && typeof cur === "object" ? cur[key] : undefined;
};

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Marker of a key added inside the user's inline table: "# redevkit:managed inline=<table>.<key>". */
const INLINE_TAG = `${MARK} inline=`;
const inlineTagRe = /\s*# redevkit:managed inline=([A-Za-z0-9_.-]+)/g;
const inlineTagOf = (table, key) => new RegExp(`\\s*${esc(INLINE_TAG)}${esc(`${table}.${key}`)}(?![A-Za-z0-9_.-])`);

/**
 * Index of the line that holds `table.key` when the CLI wrote it, or -1. That is a managed line whose
 * key path, read under the current [header], is `table.key` (`key = ...` under [table], a dotted
 * `table.key = ...` line, or a dotted line under a parent header), or a managed inline table tagged
 * exactly "inline=table.key". A managed `key` of another table is not (review 6, B4).
 */
const managedLine = (lines, table, key) => {
  const want = `${table}.${key}`;
  const tag = inlineTagOf(table, key);
  let current = "";
  for (const [i, l] of lines.entries()) {
    const header = /^\s*\[\s*([^\][]+?)\s*\]\s*(?:#.*)?$/.exec(l);
    if (header) {
      current = header[1];
      continue;
    }
    if (anyHeaderRe.test(l)) {
      current = null; // [[array of tables]]: never one of ours
      continue;
    }
    if (!isOwnedLine(l)) continue;
    if (tag.test(l)) return i;
    const lhs = /^\s*([A-Za-z0-9_.-]+)\s*=/.exec(l)?.[1];
    if (lhs && current !== null && (current ? `${current}.${lhs}` : lhs) === want) return i;
  }
  return -1;
};

/** Lines with the marker of `table.key` removed: the value is the user's from now on (CLI-21). */
const releaseEntry = (lines, table, key) => {
  const i = managedLine(lines, table, key);
  if (i < 0) return lines;
  const tag = inlineTagOf(table, key);
  const l = lines[i];
  return lines.with(i, tag.test(l) ? l.replace(tag, "") : l.replace(new RegExp(`\\s*${esc(MARK)}`), ""));
};

/** Top-level `<table> = {` line (single-segment table name, bare or quoted). */
const inlineDefRe = (table) => new RegExp(`^\\s*(?:${esc(table)}|"${esc(table)}"|'${esc(table)}')\\s*=\\s*\\{`);

/**
 * Scan the single-line inline table that opens at `open` ("{"). Returns { close, entries } with the
 * raw [start, end) span of every top-level entry, or null when the line is not something this
 * scanner understands (multi-line table, comment inside, unbalanced quotes...).
 */
const scanInlineTable = (line, open) => {
  let depth = 0;
  let start = open + 1;
  const entries = [];
  for (let i = open; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"' || ch === "'") {
      let j = i + 1;
      while (j < line.length && line[j] !== ch) j += ch === '"' && line[j] === "\\" ? 2 : 1;
      if (j >= line.length) return null;
      i = j;
    } else if (ch === "#") {
      return null;
    } else if (ch === "{" || ch === "[") {
      depth += 1;
    } else if (ch === "}" || ch === "]") {
      depth -= 1;
      if (depth === 0) {
        if (ch !== "}") return null;
        entries.push({ start, end: i });
        return { close: i, entries };
      }
    } else if (ch === "," && depth === 1) {
      entries.push({ start, end: i });
      start = i + 1;
    }
  }
  return null;
};

/** Index of the top-level line that defines `table` as an inline table, or -1. */
const inlineDefLine = (lines, table) => {
  if (table.includes(".")) return -1;
  const firstHeader = lines.findIndex((l) => anyHeaderRe.test(l));
  const re = inlineDefRe(table);
  return lines.findIndex((l, i) => (firstHeader === -1 || i < firstHeader) && re.test(l));
};

/** Add `key = value` inside the inline table on `line`, keeping the user's formatting; null if unsure. */
const insertInline = (line, table, key, value) => {
  const open = inlineDefRe(table).exec(line)[0].length - 1;
  const scan = scanInlineTable(line, open);
  if (!scan || !/^\s*(#.*)?$/.test(line.slice(scan.close + 1))) return null;
  const head = line.slice(0, scan.close);
  const ws = /\s*$/.exec(head)[0];
  const body = head.slice(0, head.length - ws.length);
  const inserted = body.endsWith("{") ? `${body} ${key} = ${value} ` : `${body}, ${key} = ${value}${ws}`;
  return `${inserted}${line.slice(scan.close)}   ${INLINE_TAG}${table}.${key}`;
};

const entryKey = (text) => text.split("=")[0].trim().replace(/^["']|["']$/g, "");

/** Remove `key` from the inline table on `line` (the reverse of insertInline), or null. */
const removeInline = (line, table, key) => {
  const m = inlineDefRe(table).exec(line);
  if (!m) return null;
  const open = m[0].length - 1;
  const scan = scanInlineTable(line, open);
  if (!scan) return null;
  const { entries } = scan;
  const idx = entries.findIndex((e) => entryKey(line.slice(e.start, e.end)) === key);
  if (idx < 0) return null;
  const e = entries[idx];
  if (entries.filter((x) => line.slice(x.start, x.end).trim() !== "").length === 1) return `${line.slice(0, open + 1)}${line.slice(scan.close)}`; // only entry: "{}"
  const valueEnd = e.start + line.slice(e.start, e.end).trimEnd().length;
  if (idx > 0) return line.slice(0, entries[idx - 1].end) + line.slice(valueEnd); // drop ", key = value"
  const lead = /^\s*/.exec(line.slice(e.start, e.end))[0].length;
  return line.slice(0, e.start + lead) + line.slice(entries[1].start).replace(/^\s*/, "");
};

/** Candidate lines with one managed entry added, or null when there is no safe edit. */
const insertEntry = (lines, parsed, table, key, value) => {
  const out = [...lines];
  const line = `${key} = ${value}   ${MARK}`;
  const h = out.findIndex((l) => headerRe(table).test(l));
  if (h >= 0) {
    out.splice(h + 1, 0, line);
    return out;
  }
  const inline = inlineDefLine(out, table);
  if (inline >= 0) {
    // Table written inline (`features = { custom = true }`): it is closed, so neither a [table]
    // header nor a dotted key may extend it. The key goes inside the braces instead (A17).
    const edited = insertInline(out[inline], table, key, value);
    if (edited === null) return null;
    out[inline] = edited;
    return out;
  }
  if (parsed[table.split(".")[0]] !== undefined) {
    // Table defined through dotted keys (or implicitly by a [table.sub] header): add a dotted key
    // before the first header.
    const firstHeader = out.findIndex((l) => anyHeaderRe.test(l));
    const dotted = `${table}.${key} = ${value}   ${MARK}`;
    if (firstHeader === -1) out.push(dotted);
    else out.splice(firstHeader, 0, dotted);
    return out;
  }
  if (out.length && out[out.length - 1].trim() !== "") out.push("");
  out.push(`[${table}]   ${MARK}`, line);
  return out;
};

const toText = (lines) => (lines.length ? `${lines.join("\n")}\n` : "");
const asJson = (v) => JSON.stringify(v, (_, x) => (typeof x === "bigint" ? `${x}n` : x));

/**
 * True when `next` is `before` plus exactly `table.key = value`: the edit added the entry and changed
 * nothing else. A fresh parse of the result is the judge, never the line edit itself.
 */
const addsOnly = (before, next, table, key, value) => {
  try {
    if (asJson(getPath(next, table, key)) !== asJson(tomlParse(`v = ${value}`).v)) return false;
    const copy = JSON.parse(asJson(next));
    const parts = table.split(".");
    const chain = [copy];
    for (const part of parts) chain.push(chain[chain.length - 1][part]);
    delete chain[chain.length - 1][key];
    // Tables the edit created must be empty again once the key is gone; drop them before comparing.
    for (let i = parts.length; i >= 1; i -= 1) {
      let prev = before;
      for (const part of parts.slice(0, i)) prev = prev && typeof prev === "object" ? prev[part] : undefined;
      if (prev === undefined && Object.keys(chain[i]).length === 0) delete chain[i - 1][parts[i - 1]];
    }
    return asJson(copy) === asJson(before);
  } catch {
    return false;
  }
};

/** True when a parsed value equals the one written as TOML source text. */
const isValue = (parsed, source) => {
  try {
    return asJson(parsed) === asJson(tomlParse(`v = ${source}`).v);
  } catch {
    return false;
  }
};

/** True when `next` is `before` with exactly `table.key` changed to `value`. */
const changesOnly = (before, next, table, key, value) => {
  const without = (o) => {
    const copy = JSON.parse(asJson(o));
    delete table.split(".").reduce((cur, part) => cur[part], copy)[key];
    return copy;
  };
  return isValue(getPath(next, table, key), value) && isDeepStrictEqual(without(before), without(next));
};

/** Lines with our `table.key` set to a new value, or null when the line has a shape we do not edit. */
const updateEntry = (lines, table, key, value) => {
  const i = managedLine(lines, table, key);
  const tag = inlineTagOf(table, key);
  if (!tag.test(lines[i])) {
    const m = /^(\s*[A-Za-z0-9_.-]+\s*=\s*).*?(\s*# redevkit:managed.*)$/.exec(lines[i]);
    return m && lines.with(i, `${m[1]}${value}${m[2]}`);
  }
  const removed = removeInline(lines[i].replace(tag, ""), table, key);
  const edited = removed === null ? null : insertInline(removed, table, key, value);
  return edited === null ? null : lines.with(i, edited);
};

const sameKey = (table, key) => (k) => k.table === table && k.key === key;

/**
 * The managed keys recorded in the manifest with the value the CLI wrote. Manifests up to 1.5.2 did
 * not record it: the value those versions wrote stands in, never the current kit's.
 */
export const codexRecords = (codexKeys) => (Array.isArray(codexKeys) ? codexKeys : []).map((k) => ({ ...k, value: k.value ?? CODEX_1_5_2.find(sameKey(k.table, k.key))?.value }));

/**
 * Merge managed keys into config.toml preserving comments (line edits; smol-toml only detects).
 * entries: [{table, key, value}] where value is TOML source text.
 * Each entry is added and validated on its own (a new parse must show the entry and nothing else
 * changed): an entry that cannot be added safely is skipped and reported, the others still apply.
 * `managed` lists the keys written before (codexRecords) and `offered` the "table.key" of those the
 * user has already seen (offeredEntries). An offered one that is gone was removed by the user and
 * stays out, unless `restore` (CLI-04). A managed one whose value is not the one written was changed
 * by the user: it is kept and loses its marker (CLI-21). One still as written follows the kit's new
 * value.
 * Returns { ok, text, added: [{table,key,value}], updated: [same], kept: [{table,key,userValue}],
 * skipped: [{table,key,value}], owned: [{table,key,value}] and offered (for the manifest), error,
 * changed }. A skipped key does not count as offered: the user never had it in the file.
 */
export const mergeCodexConfig = (existing, entries, { managed = [], offered = managed.map(keyId), restore = false } = {}) => {
  const src = existing === null || existing === undefined ? "" : nl(stripBom(String(existing)));
  let parsed = {};
  try {
    parsed = src.trim() ? tomlParse(src) : {};
  } catch (err) {
    return { ok: false, error: `invalid TOML: ${err.message}` };
  }
  let lines = src === "" ? [] : src.replace(/\n$/, "").split("\n");
  const added = [];
  const updated = [];
  const kept = [];
  const skipped = [];
  const owned = [];
  let released = 0;
  for (const { table, key, value } of entries) {
    const current = getPath(parsed, table, key);
    const record = managed.find(sameKey(table, key));
    if (current !== undefined) {
      if (managedLine(lines, table, key) < 0) {
        kept.push({ table, key, userValue: current });
        continue;
      }
      const written = record?.value ?? value;
      if (!isValue(current, written)) {
        lines = releaseEntry(lines, table, key);
        released += 1;
        kept.push({ table, key, userValue: current });
        continue;
      }
      const candidate = isValue(current, value) ? null : updateEntry(lines, table, key, value);
      let next = null;
      try {
        next = candidate ? tomlParse(toText(candidate)) : null;
      } catch {
        next = null;
      }
      const ok = Boolean(next) && changesOnly(parsed, next, table, key, value);
      if (ok) {
        lines = candidate;
        parsed = next;
        updated.push({ table, key, value });
      }
      owned.push({ table, key, value: ok ? value : written });
      continue;
    }
    if (offered.includes(keyId({ table, key })) && !restore) {
      if (record) owned.push(record);
      continue; // removed by the user: remembered, not written again
    }
    const candidate = insertEntry(lines, parsed, table, key, value);
    let next = null;
    try {
      next = candidate ? tomlParse(toText(candidate)) : null;
    } catch {
      next = null;
    }
    if (!next || !addsOnly(parsed, next, table, key, value)) {
      skipped.push({ table, key, value });
      continue;
    }
    lines = candidate;
    parsed = next;
    added.push({ table, key, value });
    owned.push({ table, key, value });
  }
  const seen = entries.filter((e) => !skipped.some(sameKey(e.table, e.key))).map(keyId);
  return { ok: true, text: withEolOf(toText(lines), existing), added, updated, kept, skipped, owned, offered: seen, changed: added.length + updated.length + released > 0 };
};

/**
 * Remove every managed line and every key added inside an inline table; drop managed table headers
 * left without keys. A key of `managed` (codexRecords) whose value is not the one the CLI wrote is the
 * user's: it stays, without the marker (CLI-21).
 * Returns { ok, text, removed, kept }: `removed` counts keys, never headers (CLI-22); `text` is
 * undefined when nothing changed (leave the file alone, A16) and null when the file would be left
 * empty (delete it).
 */
export const unmergeCodexConfig = (existing, managed = []) => {
  if (existing === null || existing === undefined) return { ok: true, text: undefined, removed: 0, kept: [] };
  const src = nl(stripBom(String(existing)));
  let lines = src.replace(/\n$/, "").split("\n");
  const out = [];
  const kept = [];
  let removed = 0;
  let touched = false; // the text changed without a key being removed
  let parsed = {};
  try {
    parsed = tomlParse(src);
  } catch {
    // not valid TOML: the values cannot be compared, only marked lines are removed
  }
  for (const { table, key, value } of managed) {
    const current = getPath(parsed, table, key);
    if (value === undefined || current === undefined || managedLine(lines, table, key) < 0 || isValue(current, value)) continue;
    lines = releaseEntry(lines, table, key);
    kept.push({ table, key, userValue: current });
    touched = true;
  }
  for (let i = 0; i < lines.length; i += 1) {
    const l = lines[i];
    if (!isOwnedLine(l)) {
      out.push(l);
      continue;
    }
    const tags = [...l.matchAll(inlineTagRe)].map((m) => m[1]);
    if (tags.length) {
      let edited = l.replace(inlineTagRe, "");
      let undone = 0;
      for (const tag of tags) {
        const dot = tag.lastIndexOf(".");
        const next = removeInline(edited, tag.slice(0, dot), tag.slice(dot + 1));
        if (next !== null) {
          edited = next;
          undone += 1;
        }
      }
      try {
        tomlParse(edited);
      } catch {
        out.push(l); // cannot be undone safely: leave the line as it is
        continue;
      }
      out.push(edited);
      removed += undone;
      if (edited !== l) touched = true;
      continue;
    }
    if (anyHeaderRe.test(l.replace(MARK, ""))) {
      // Managed header: keep it (unmarked) if unmanaged keys remain below it.
      let j = i + 1;
      let hasUserKeys = false;
      while (j < lines.length && !anyHeaderRe.test(lines[j])) {
        if (lines[j].trim() && !lines[j].trim().startsWith("#") && !isOwnedLine(lines[j])) hasUserKeys = true;
        j += 1;
      }
      if (hasUserKeys) out.push(l.replace(MARK, "").trimEnd());
      touched = true;
      continue;
    }
    removed += 1;
  }
  if (removed === 0 && !touched) return { ok: true, text: undefined, removed: 0, kept };
  while (out.length && out[out.length - 1].trim() === "") out.pop();
  const text = out.length ? withEolOf(`${out.join("\n")}\n`, existing) : "";
  return { ok: true, text: text.trim() === "" ? null : text, removed, kept };
};

/** Report which managed entries are present (doctor). */
export const codexEntriesPresent = (existing, entries) => {
  if (!existing) return entries.map((e) => ({ ...e, present: false }));
  let parsed;
  try {
    parsed = tomlParse(nl(stripBom(existing)));
  } catch {
    return entries.map((e) => ({ ...e, present: false, invalid: true }));
  }
  return entries.map((e) => ({ ...e, present: getPath(parsed, e.table, e.key) !== undefined }));
};

/** `managed` with the values an operation cut short (`cut`, its records) had already written in config.toml. */
export const withCutCodex = (existing, managed, cut) => {
  let data;
  try {
    data = tomlParse(stripBom(String(existing ?? "")));
  } catch {
    return managed; // mergeCodexConfig reports it
  }
  const written = cut.filter((c) => { try { return asJson(getPath(data, c.table, c.key)) === asJson(tomlParse(`v = ${c.value}`).v); } catch { return false; } });
  const ids = new Set(written.map(keyId));
  return [...managed.filter((m) => !ids.has(keyId(m))), ...written];
};

/** An argument list in a Windows rule: no character that starts another command, a substitution or a redirection. */
const PLAIN_ARGS = "( [^;&|<>`$(){}\\r\\n]*)?";
const AUDIT_RULE = /^(python3?|py -3) \.redevkit\/audits\/(\w+)\.py \*$/;
const escapeRegex = (s) => s.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&").replace(/\\\//g, "/");

/**
 * The same permissions as rules of Antigravity, `command(...)` of `permissions.allow`. The CLI only
 * shows them: they are global settings of the user (D51). The single source is `claudeAllow`
 * (kit/runtime/claude-allow.json); an entry with no form here throws, so a test sees it.
 *
 * The form depends on the system (docs/notas-runtime.md, "Antigravity"). In a POSIX shell a rule is a
 * prefix: by its documentation a simple redirection to a file and a chain of commands still match one,
 * so the CLI says it there (antigravityRulesPosix). In PowerShell and cmd it compares the whole line, and a `regex:` that ends in `( .*)?` also lets `<allowed command>; <any other>` run: the
 * arguments there leave out what could start another command.
 */
export const antigravityRules = (claudeAllow, { platform = process.platform } = {}) => {
  const entries = new Set();
  for (const entry of claudeAllow) {
    const m = /^(Bash|PowerShell)\(([^()*;&|<>`$\r\n]+?)( \*)?\)$/.exec(entry);
    if (!m) throw new Error(`no Antigravity rule for ${entry}`);
    // Each Bash entry has a PowerShell twin; Antigravity has one tool for every shell.
    entries.add(`${m[2]}${m[3] ?? ""}`);
  }
  if (platform !== "win32") return [...entries].filter((e) => !e.startsWith("py -3 ")).map((e) => `command(${e.replace(/ \*$/, "")})`);
  const rules = [];
  const audits = { launchers: new Set(), scripts: new Set() };
  for (const e of entries) {
    const audit = AUDIT_RULE.exec(e);
    if (audit) {
      audits.launchers.add(audit[1]);
      audits.scripts.add(audit[2]);
    } else rules.push(e.endsWith(" *") ? `command(regex:${escapeRegex(e.slice(0, -2))}${PLAIN_ARGS})` : `command(${e})`);
  }
  if (audits.scripts.size) rules.push(`command(regex:(${[...audits.launchers].join("|")}) \\.redevkit/audits/(${[...audits.scripts].join("|")})\\.py${PLAIN_ARGS})`);
  return rules;
};
