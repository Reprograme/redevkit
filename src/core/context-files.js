// AGENTS.md managed block and CLAUDE.md pointer/migration (D07, D40, D50, §4.4).

export const BEGIN = "<!-- REDEVKIT:BEGIN (managed by the redevkit CLI; edit outside this block) -->";
export const END = "<!-- REDEVKIT:END -->";
const BEGIN_RE = /<!--\s*REDEVKIT:BEGIN[^>]*-->/;
const END_RE = /<!--\s*REDEVKIT:END\s*-->/;
const count = (re, text) => (text.match(new RegExp(re.source, "g")) ?? []).length;

export const NOTES_HEADING = { "pt-BR": "## Notas do projeto", en: "## Project notes" };

const nl = (s) => s.replace(/\r\n?/g, "\n");

/** `text` (LF) with the line endings most lines of `like` use, so an edit does not change them. */
export const withEolOf = (text, like) => {
  const lines = (String(like ?? "").match(/\n/g) ?? []).length;
  const crlf = (String(like ?? "").match(/\r\n/g) ?? []).length;
  return crlf > lines - crlf ? nl(text).replace(/\n/g, "\r\n") : text;
};

export const wrapBlock = (block) => `${BEGIN}\n\n${block.trim()}\n\n${END}`;

/**
 * True when CLAUDE.md content already imports AGENTS.md: "@AGENTS.md" anywhere, except in code and comments.
 * Claude Code reads the path up to the next space, so in "@AGENTS.md, always" it looks for another file.
 */
export const importsAgents = (content) =>
  /(?:^|\s)@(?:\.\/)?AGENTS\.md(?:#\S*)?(?=\s|$)/.test(
    nl(content)
      .replace(/^[ \t]*(`{3,}(?=[^`\n]*$)|~{3,}(?!~))[\s\S]*?(?:^[ \t]*\1|$(?![\s\S]))/gm, "")
      .replace(/<!--[\s\S]*?-->/g, "")
      .replace(/`[^`\n]*`/g, ""),
  );

/** True when CLAUDE.md is a link to AGENTS.md that git checked out as text (Windows, core.symlinks=false). */
export const isLinkText = (content) => /^(?:\.\/)?AGENTS\.md\s*$/.test(content);

/**
 * Locate the managed block. Returns {start, end} offsets or null; throws on malformed markers,
 * including a second BEGIN or END (a merge conflict or a pasted copy, M8): only one block may exist.
 */
export const findBlock = (text) => {
  const b = BEGIN_RE.exec(text);
  const e = END_RE.exec(text);
  if (!b && !e) return null;
  if (!b || !e || e.index < b.index || count(BEGIN_RE, text) > 1 || count(END_RE, text) > 1) throw new Error("AGENTS.md has a malformed REDEVKIT block (BEGIN/END markers mismatch)");
  return { start: b.index, end: e.index + e[0].length, inner: text.slice(b.index + b[0].length, e.index).trim() };
};

/** Insert or replace the managed block, leaving the rest of the file as it is. Idempotent. */
export const upsertAgentsBlock = (existing, block, lang) => {
  if (existing === null || existing === undefined || existing.trim() === "") {
    return `${wrapBlock(block)}\n\n${NOTES_HEADING[lang] ?? NOTES_HEADING.en}\n`;
  }
  const wrapped = withEolOf(wrapBlock(block), existing);
  const found = findBlock(existing);
  if (found) return existing.slice(0, found.start) + wrapped + existing.slice(found.end);
  // Insert at the top, keeping the user's content below.
  return `${wrapped}${withEolOf("\n\n", existing)}${existing.replace(/^(?:\r?\n)+/, "")}`;
};

/** Remove the managed block (uninstall): only the blank lines around it change, never the notes. */
export const removeAgentsBlock = (existing) => {
  if (!existing) return existing;
  const found = findBlock(existing);
  if (!found) return existing;
  const before = existing.slice(0, found.start).replace(/(?:\r?\n)+$/, "");
  const after = existing.slice(found.end).replace(/^(?:\r?\n)+/, "");
  return before && after ? `${before}${withEolOf("\n\n", existing)}${after}` : before ? `${before}${withEolOf("\n", existing)}` : after;
};

/** True when AGENTS.md holds nothing but the empty notes heading that init creates. */
export const isEmptyNotes = (text) => Object.values(NOTES_HEADING).includes(text.trim());

export const blockInner = (existing) => {
  if (!existing) return null;
  const found = findBlock(nl(existing));
  return found ? found.inner : null;
};

/** True when CLAUDE.md content is (any language variant of) the pointer. */
export const isPointer = (content, pointers) => {
  const norm = (s) => nl(s).trim().replace(/\s+/g, " ");
  return pointers.some((p) => norm(p) === norm(content));
};

/** True when CLAUDE.md holds a line that is not the pointer's, a heading or an HTML comment. */
export const hasContentBesidesPointer = (content, pointers) => {
  const known = new Set(["@AGENTS.md", ...pointers.flatMap((p) => nl(p).split("\n").map((l) => l.trim()))]);
  return nl(content).replace(/<!--[\s\S]*?-->/g, "").split("\n").map((l) => l.trim()).some((l) => l && !/^#{1,6}\s/.test(l) && !known.has(l));
};

/** Without the lines `drop` accepts, except inside a fenced code block (there they are an example). */
const dropLines = (text, drop) => {
  let fence = null;
  return text
    .split("\n")
    .filter((line) => {
      const mark = /^[ \t]*(`{3,}|~{3,})(.*)$/.exec(line);
      if (fence) {
        if (mark && mark[1].startsWith(fence) && !mark[2].trim()) fence = null;
        return true;
      }
      if (mark && !(mark[1][0] === "`" && mark[2].includes("`"))) fence = mark[1];
      return !drop(line);
    })
    .join("\n");
};

/**
 * Content to migrate from an existing CLAUDE.md: drop a bare "@AGENTS.md" line (self-import) and a
 * copy of the managed block (AGENTS.md may hold only one). Throws on malformed block markers.
 */
export const migratableContent = (content) =>
  dropLines(removeAgentsBlock(nl(content)), (line) => ["@AGENTS.md", "@./AGENTS.md"].includes(line.trim())).trim();

/**
 * True when the user's part of AGENTS.md already has `notes` (from migratableContent), as whole lines:
 * a CLAUDE.md that was a copy. A fragment of a line, or a text only the block has, does not count.
 */
export const hasNotes = (agentsText, notes) => `\n${removeAgentsBlock(nl(agentsText))}\n`.includes(`\n${notes}\n`);

/** Append migrated CLAUDE.md content to AGENTS.md (outside the block). */
export const appendMigratedNotes = (agentsText, migrated, lang, date) => {
  const heading =
    lang === "pt-BR"
      ? `## Notas do projeto (migrado de CLAUDE.md em ${date})`
      : `## Project notes (migrated from CLAUDE.md on ${date})`;
  // The empty heading a new AGENTS.md ends with gives way to the dated one.
  const empty = new RegExp(`(?:^|\\r?\\n)(?:${Object.values(NOTES_HEADING).join("|")})[ \\t]*$`);
  const trimEnd = (s) => s.replace(/(?:\r?\n)*$/, "");
  const base = trimEnd(trimEnd(agentsText).replace(empty, ""));
  return `${base}${withEolOf(`\n\n${heading}\n\n${migrated}\n`, agentsText)}`;
};

/** Minimal unified-style diff for the confirmation prompt (D40). */
export const simpleDiff = (before, after, label = "CLAUDE.md") => {
  const a = nl(before).split("\n");
  const b = nl(after).split("\n");
  const lines = [`--- ${label} (current)`, `+++ ${label} (new)`];
  for (const l of a) lines.push(`- ${l}`);
  for (const l of b) lines.push(`+ ${l}`);
  return lines.join("\n");
};
