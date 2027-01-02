// Catalog budget per target (D46, RC1): the sum of the skill descriptions the runtime lists.
import { parseFrontmatter } from "./frontmatter.js";

export const BUDGET_LIMIT = 12000; // plan §4.3 initial limit, per target
// Claude Code lists skills within 1% of the context window, 8,000 characters as fallback (RC1). The
// listing holds the names too: `total` is only the descriptions, `names` what the names add.
// Codex limits the catalog to ~2% of the context (8,000 characters fallback) unless
// skills.max_context_tokens is raised (the CLI raises it, D51).
export const SOFT_LIMIT = 8000;

// Antigravity gives 20,000 tokens to the name, path and description of every skill and subagent and to
// the MCP tools of the user, together; past it, the largest entries are listed by name only.
export const ANTIGRAVITY_LIMIT = 20000;
export const ANTIGRAVITY_SOFT_LIMIT = 10000;

const measureAntigravity = (files) => {
  const entries = [];
  for (const [rel, content] of files) {
    if (!/^\.agents\/(?:skills\/[^/]+\/SKILL|agents\/[^/]+)\.md$/.test(rel)) continue;
    const { data } = parseFrontmatter(String(content));
    const description = String(data.description ?? "");
    entries.push({ name: String(data.name ?? rel), description, length: description.length, path: rel.length });
  }
  const sum = (size) => entries.reduce((s, e) => s + size(e), 0);
  const total = sum((e) => e.length);
  const names = sum((e) => e.name.length);
  const tokens = Math.ceil((total + names + sum((e) => e.path)) / 4);
  return {
    target: "antigravity",
    count: entries.length,
    total,
    names,
    combined: total + names,
    tokens,
    limit: ANTIGRAVITY_LIMIT,
    softLimit: ANTIGRAVITY_SOFT_LIMIT,
    withinLimit: tokens <= ANTIGRAVITY_LIMIT,
    withinSoftLimit: tokens <= ANTIGRAVITY_SOFT_LIMIT,
    longest: [...entries].sort((a, b) => b.length - a.length).slice(0, 5),
  };
};

/** files: Map<rel, content> rendered for ONE target. */
export const measureCatalog = (files, targetId) => {
  if (targetId === "antigravity") return measureAntigravity(files);
  const entries = [];
  const isSkill = targetId === "claude" ? /^\.claude\/skills\/[^/]+\/SKILL\.md$/ : /^\.agents\/skills\/[^/]+\/SKILL\.md$/;
  for (const [rel, content] of files) {
    if (!isSkill.test(rel)) continue;
    const { data } = parseFrontmatter(String(content));
    const description = String(data.description ?? "");
    entries.push({ name: String(data.name ?? rel), description, length: description.length });
  }
  const total = entries.reduce((s, e) => s + e.length, 0);
  const names = entries.reduce((s, e) => s + e.name.length, 0);
  const combined = total + names;
  return {
    target: targetId,
    count: entries.length,
    total,
    names,
    combined,
    limit: BUDGET_LIMIT,
    softLimit: SOFT_LIMIT,
    withinLimit: total <= BUDGET_LIMIT,
    withinSoftLimit: total <= SOFT_LIMIT,
    withinCombinedSoftLimit: combined <= SOFT_LIMIT,
    longest: [...entries].sort((a, b) => b.length - a.length).slice(0, 5),
  };
};
