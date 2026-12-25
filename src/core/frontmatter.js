// Tolerant frontmatter parser for the small YAML subset used by the kit (H5: CRLF safe).
// Supports: `key: value`, quoted strings, flow lists `[a, b]`, block lists (`- item`),
// one level of nested maps (`metadata:` + indented `key: value`), comments, booleans/numbers and values
// that go on in the next lines.

const FENCE = /^---[ \t]*$/;

const unquote = (raw) => {
  const v = raw.trim();
  if (v.startsWith('"') && v.endsWith('"') && v.length >= 2) {
    try {
      return JSON.parse(v);
    } catch {
      return v.slice(1, -1);
    }
  }
  if (v.startsWith("'") && v.endsWith("'") && v.length >= 2) return v.slice(1, -1).replace(/''/g, "'");
  return v;
};

const stripComment = (v) => {
  // Remove ` # comment` outside quotes. Inside "...", a backslash escapes the next character, so
  // "C:\\" closes the string (M10).
  let inS = false;
  let inD = false;
  for (let i = 0; i < v.length; i += 1) {
    const c = v[i];
    if (inD && c === "\\") i += 1;
    else if (c === "'" && !inD) inS = !inS;
    else if (c === '"' && !inS) inD = !inD;
    else if (c === "#" && !inS && !inD && (i === 0 || /\s/.test(v[i - 1]))) return v.slice(0, i).trimEnd();
  }
  return v;
};

/** Split a flow list's inner text on the commas outside quotes (M10: ["a, b", c] has two items). */
const splitFlow = (inner) => {
  const out = [];
  let start = 0;
  let quote = null;
  for (let i = 0; i < inner.length; i += 1) {
    const c = inner[i];
    if (quote) {
      if (c === "\\" && quote === '"') i += 1;
      else if (c === quote) quote = null;
    } else if (c === '"' || c === "'") quote = c;
    else if (c === ",") {
      out.push(inner.slice(start, i));
      start = i + 1;
    }
  }
  out.push(inner.slice(start));
  return out;
};

const scalar = (raw) => {
  const v = stripComment(raw).trim();
  if (v === "") return "";
  if (v.startsWith("[") && v.endsWith("]")) {
    const inner = v.slice(1, -1).trim();
    if (!inner) return [];
    // Each item typed like a block list item (`- 1` is a number there): review 6, M10.
    return splitFlow(inner).map((s) => scalar(s)).filter((s) => s !== "");
  }
  if (v === "{}") return {};
  if (v === "true") return true;
  if (v === "false") return false;
  if (v === "null" || v === "~") return null;
  if (/^-?\d+(\.\d+)?$/.test(v)) return Number(v);
  return unquote(v);
};

/** `key: value` or `key:`, with a plain or quoted key. A plain key holds no ": " and starts with no indicator. */
const PAIR = /^("[^"]*"|'[^']*'|(?:[^\s"'#&*!|>%@`{}[\],?:-]|[?:-](?=\S))(?:(?!:\s|\s#).)*?)\s*:(?:\s+(.*)|\s*)$/;
const ITEM = /^-(?:\s+(.*)|\s*)$/;
/** Block scalar indicator with its optional chomping and indentation marks: "|", ">-", "|2+". */
const BLOCK = /^[|>](?:[-+]?[1-9]?|[1-9][-+])$/;

const indentOf = (line) => /^\s*/.exec(line)[0].length;

/** True while a quoted string or a flow list/map that starts the value is still open: it goes on in the next line. */
const isOpenValue = (raw) => {
  if (raw.startsWith('"')) return /^"(?:[^"\\]|\\.)*$/.test(raw);
  if (raw.startsWith("'")) return /^'(?:[^']|'')*$/.test(raw);
  if (!/^[[{]/.test(raw)) return false;
  const bare = raw.replace(/"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'/g, "");
  return (bare.match(/[[{]/g) ?? []).length > (bare.match(/[\]}]/g) ?? []).length;
};

/**
 * Split a Markdown document into frontmatter data and body.
 * Returns { data, body, hasFrontmatter, errors }.
 * A value may go on in the next lines, as in YAML (`doctor` reads files the user wrote): a quoted or
 * flow value until it closes, a plain one while the lines are more indented than its key. A more
 * indented `key: value` after a plain value is not valid YAML and stays an error.
 */
export const parseFrontmatter = (text) => {
  const src = (text.charCodeAt(0) === 0xfeff ? text.slice(1) : text).replace(/\r\n?/g, "\n");
  const lines = src.split("\n");
  if (!FENCE.test(lines[0] ?? "")) return { data: {}, body: src, hasFrontmatter: false, errors: [] };
  let end = -1;
  for (let i = 1; i < lines.length; i += 1) {
    if (FENCE.test(lines[i])) {
      end = i;
      break;
    }
  }
  if (end === -1) return { data: {}, body: src, hasFrontmatter: false, errors: ["unterminated frontmatter"] };

  const data = {};
  const errors = [];
  let currentKey = null; // key whose value continues on indented lines
  let last = null; // the last value read, { raw, indent, put }, which the next line may continue
  let i = 1;
  const read = (raw, indent, put) => {
    const value = raw.trim();
    if (BLOCK.test(stripComment(value))) {
      // Block scalar: collect the more indented lines verbatim.
      const block = [];
      while (i + 1 < end && (indentOf(lines[i + 1]) > indent || lines[i + 1].trim() === "")) {
        i += 1;
        block.push(lines[i].replace(/^\s{2}/, ""));
      }
      put(value.startsWith("|") ? block.join("\n").trimEnd() : block.join(" ").replace(/\s+/g, " ").trim());
      last = null;
      return;
    }
    last = { raw: /^[[{]/.test(value) ? stripComment(value) : value, indent, put };
    put(scalar(value));
  };
  /** Adds `line` to the last value when it goes on there. */
  const continues = (line) => {
    if (!last) return false;
    const t = line.trim();
    const closed = !isOpenValue(last.raw);
    // A comment ends a plain value, and a closed quoted or flow value has nothing after it.
    if (closed && (indentOf(line) <= last.indent || !last.raw || /^["'[{]/.test(last.raw) || stripComment(last.raw) !== last.raw || /:(\s|$)/.test(stripComment(t)))) return false;
    last.raw += ` ${/^[[{]/.test(last.raw) ? stripComment(t) : t}`;
    last.put(scalar(last.raw));
    return true;
  };
  for (; i < end; i += 1) {
    const line = lines[i];
    const t = line.trim();
    if (!t) continue;
    if (last && isOpenValue(last.raw)) {
      if ((indentOf(line) > 0 || /^[[{]/.test(last.raw)) && continues(line)) continue;
      errors.push(`line ${i + 1}: the value before this line is not closed`);
      last = null;
    }
    if (t.startsWith("#")) {
      last = null;
      continue;
    }
    const indent = indentOf(line);
    // The items of a list may start in the column of their key.
    const item = ITEM.exec(t);
    if (currentKey !== null && (indent > 0 || (item && (data[currentKey] === null || Array.isArray(data[currentKey]))))) {
      if (item) {
        if (!Array.isArray(data[currentKey])) data[currentKey] = [];
        const list = data[currentKey];
        const at = list.length;
        read(item[1] ?? "", indent, (v) => (list[at] = v));
        continue;
      }
      const m = PAIR.exec(t);
      if (m) {
        if (typeof data[currentKey] !== "object" || data[currentKey] === null || Array.isArray(data[currentKey])) data[currentKey] = {};
        const map = data[currentKey];
        read(m[2] ?? "", indent, (v) => (map[unquote(m[1])] = v));
        continue;
      }
      if (continues(line)) continue;
      if (data[currentKey] === null) {
        const key = currentKey;
        read(t, 0, (v) => (data[key] = v)); // the value starts in the line after its key
        continue;
      }
      errors.push(`line ${i + 1}: cannot parse "${t}"`);
      continue;
    }
    if (indent > 0 && continues(line)) continue;
    const m = PAIR.exec(line);
    if (!m) {
      errors.push(`line ${i + 1}: expected "key: value"`);
      currentKey = null;
      last = null;
      continue;
    }
    const key = unquote(m[1]);
    if (Object.prototype.hasOwnProperty.call(data, key)) errors.push(`line ${i + 1}: duplicate key "${key}"`);
    // M10: "key:  # note" opens a map or list like "key:"; "|-", "|+", ">-", ">+" are block scalars
    // too (the chomping indicator is accepted; the value is trimmed at the end either way).
    const raw = m[2] ?? "";
    if (stripComment(raw).trim() === "") {
      data[key] = null;
      currentKey = key;
      last = null;
    } else {
      read(raw, 0, (v) => (data[key] = v));
      currentKey = null;
    }
  }
  if (last && isOpenValue(last.raw)) errors.push(`line ${end + 1}: the value before this line is not closed`);
  const body = lines.slice(end + 1).join("\n");
  return { data, body, hasFrontmatter: true, errors };
};

/** Normalize a list-like value (flow list, comma string or array) into an array of strings. */
export const asList = (value) => {
  if (value === null || value === undefined || value === "") return [];
  if (Array.isArray(value)) return value.map(String).map((s) => s.trim()).filter(Boolean);
  return String(value).split(",").map((s) => s.trim()).filter(Boolean);
};

const PLAIN_SAFE = /^[A-Za-z0-9_./(][^\n\r]*$/; // a CR is a line break in YAML: quote it (M10)

/** Quote a YAML scalar only when needed. */
export const yamlScalar = (value) => {
  if (typeof value === "boolean" || typeof value === "number") return String(value);
  const s = String(value);
  const needsQuote =
    !PLAIN_SAFE.test(s) ||
    /:\s|:$|\s#|^[-?:,[\]{}#&*!|>'"%@`]/.test(s) ||
    /^(true|false|null|yes|no|on|off|~)$/i.test(s) ||
    /^-?\d+(\.\d+)?$/.test(s) ||
    s !== s.trim();
  return needsQuote ? JSON.stringify(s) : s;
};

/** Serialize an ordered list of [key, value] pairs (value may be a nested object) as frontmatter. */
export const stringifyFrontmatter = (pairs) => {
  const out = ["---"];
  for (const [key, value] of pairs) {
    if (value === undefined || value === null) continue;
    if (Array.isArray(value) && value.length === 0) out.push(`${key}: []`); // M10: "key:" alone reads back as null
    else if (typeof value === "object" && !Array.isArray(value) && Object.keys(value).length === 0) out.push(`${key}: {}`);
    else if (Array.isArray(value)) {
      out.push(`${key}:`);
      for (const item of value) out.push(`  - ${yamlScalar(item)}`);
    } else if (typeof value === "object") {
      out.push(`${key}:`);
      for (const [k, v] of Object.entries(value)) if (v !== undefined && v !== null) out.push(`  ${k}: ${yamlScalar(v)}`);
    } else {
      out.push(`${key}: ${yamlScalar(value)}`);
    }
  }
  out.push("---");
  return out.join("\n");
};
