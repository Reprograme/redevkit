// Kit validation (source and rendered trees). Used by `redevkit doctor`, `validate-kit` and tests.
// Reimplements in JS what AG Kit's validate_kit.py did (P3: encoding errors reported, links that
// leave the directory checked, no hard-coded exceptions beyond the documented legacy-path ones).
import path from "node:path";
import { parse as tomlParse } from "smol-toml";
import { measureCatalog } from "./catalog-budget.js";
import { asList, parseFrontmatter } from "./frontmatter.js";
import { listFiles, readText } from "./fsutil.js";
import { BLOCKS, LANGS, loadRuntimeEntries, packageVersion, renderAgentsBlock, renderAll, renderClaudePointer, renderTarget, TARGET_IDS } from "./render.js";
import { TOOLS as ANTIGRAVITY_TOOLS } from "./targets/antigravity.js";

export const NAMES = {
  command: ["redevkit-new", "redevkit-brainstorm", "redevkit-plan", "redevkit-create", "redevkit-enhance", "redevkit-test", "redevkit-debug", "redevkit-verify", "redevkit-preview", "redevkit-deploy", "redevkit-status", "redevkit-post-quantum"],
  memory: ["redevkit-memanager"],
  phase: [
    "redevkit-constitution", "redevkit-specify", "redevkit-clarify", "redevkit-tasks", "redevkit-analyze", "redevkit-checklist", "redevkit-implement", "redevkit-converge",
    "redevkit-orchestrate", "redevkit-route", "redevkit-bug-assess", "redevkit-bug-fix", "redevkit-bug-test",
    "redevkit-assess-intake", "redevkit-assess-research", "redevkit-assess-define", "redevkit-assess-shape", "redevkit-assess-decide",
  ],
  persona: [
    "backend-specialist", "code-archaeologist", "database-architect", "debugger", "devops-engineer", "documentation-writer", "explorer-agent", "frontend-specialist",
    "game-developer", "mobile-developer", "orchestrator", "penetration-tester", "performance-optimizer", "product-owner", "project-planner", "qa-automation-engineer",
    "security-auditor", "seo-specialist", "test-engineer",
  ],
  knowledge: [
    "api-patterns", "app-builder", "architecture", "bash-linux", "batch-operations", "clean-code", "code-review-checklist", "code-review-graph", "context-compression",
    "database-design", "deployment-procedures", "design-spec", "documentation-templates", "frontend-architecture", "frontend-design", "game-development", "geo-fundamentals",
    "i18n-localization", "lint-and-validate", "mcp-builder", "mobile-design", "nextjs-react-expert", "nodejs-best-practices", "performance-profiling", "powershell-windows",
    "python-patterns", "red-team-tactics", "rust-pro", "seo-fundamentals", "server-management", "simplify-code", "skillify", "systematic-debugging", "tailwind-patterns",
    "tdd-workflow", "testing-patterns", "vulnerability-scanner", "web-design-guidelines", "webapp-testing",
  ],
};

export const MAX_DESCRIPTION = 160;
export const AGENTS_BLOCK_MAX_LINES = 150;
export const AGENTS_BLOCK_MAX_BYTES = 8 * 1024;

/** `antigravityOk`: allowed in a file that Antigravity reads, and so only in its blocks of the source. */
export const FORBIDDEN = [
  { id: "antigravity", re: /antigravity/i, antigravityOk: true },
  { id: "gemini", re: /gemini/i, antigravityOk: true },
  { id: "run_command", re: /run_command/, antigravityOk: true },
  { id: "ViewCodeItem", re: /ViewCodeItem/ },
  { id: "FindByName", re: /FindByName/ },
  { id: ".specify/", re: /\.specify\//, legacyOk: true },
  { id: "bare /memory/", re: /(?<!\.redevkit)\/memory\//, legacyOk: true },
  { id: "CODEBASE.md", re: /CODEBASE\.md/ },
];

/** Files allowed to mention legacy memory paths (they detect and import them). */
export const LEGACY_OK = [/(^|\/)redevkit-new\/SKILL\.md$/, /(^|\/)redevkit-memanager\/references\/legacy-import\.md$/];

// Kit placeholders start with an uppercase name or #/ (JSX `style={{ a: 1 }}` is not one).
const LEFTOVER = /\{\{\s*[A-Z#/][^}\n]*\}\}/g;
const LINK = /!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;

const stripCode = (text) => text.replace(/```[\s\S]*?```/g, "").replace(/`[^`\n]*`/g, "");

/** Relative link targets in a Markdown text (outside code). */
export const relativeLinks = (text) => {
  const out = [];
  for (const m of stripCode(text).matchAll(LINK)) {
    const target = m[1];
    if (/^([a-z][a-z0-9+.-]*:|#|\/)/i.test(target) || target.includes("{{")) continue;
    const file = target.split("#")[0];
    try {
      out.push(decodeURIComponent(file));
    } catch {
      out.push(file); // malformed %-escape (e.g. "100%.md"): check the literal path, never crash doctor
    }
  }
  return out.filter(Boolean);
};

const QUOTED = /"(?:[^"\\]|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*"|'(?:[^']|'')*'/g;
const Q = "\u0001"; // stands for a well-formed quoted string
const PLAIN = /^(?![-?:](?:\s|$))[^\s,[\]{}#&*!|>'"%@`\u0001](?:(?!:\s|:$|\s#)[^\u0001])*$/;
const isFlowList = (v) => /^\[.*\]$/.test(v) && (/^\[\s*\]$/.test(v) || v.slice(1, -1).split(",").every((s) => s.trim() === Q || (PLAIN.test(s.trim()) && !/^[-?:]|[[\]{}"':]/.test(s.trim()))));

/**
 * Frontmatter values the kit's tolerant parser reads but a strict YAML parser rejects or reads as
 * something else (authoring guide §3: quote a value with `: `, `#`, `[`, `{` or a leading symbol).
 */
export const unsafeYamlValues = (text) => {
  const m = /^\uFEFF?---[ \t]*\n([\s\S]*?)\n---[ \t]*(?:\n|$)/.exec(text.replace(/\r\n?/g, "\n"));
  if (!m) return [];
  const out = [];
  m[1].split("\n").forEach((line, i) => {
    const kv = /^\s*(?:- +)?([A-Za-z0-9_.-]+):(?:[ \t]+(.*))?$/.exec(line) ?? /^\s*(-) +(.*)$/.exec(line);
    const value = (kv?.[2] ?? "").trim();
    if (!value) return;
    const bare = value.replace(QUOTED, Q);
    if (bare !== Q && !isFlowList(bare) && !PLAIN.test(value)) out.push(`line ${i + 2}: quote the value of "${kv[1]}" with double quotes (strict YAML)`);
  });
  return out;
};

const issue = (level, file, message) => ({ level, file, message });

const checkText = (rel, text, issues, { kitRules = true, antigravity = false } = {}) => {
  if (text.includes("�")) issues.push(issue("error", rel, "invalid UTF-8 (replacement character found)"));
  if (!kitRules) return;
  const legacy = LEGACY_OK.some((re) => re.test(rel));
  for (const f of FORBIDDEN) {
    if ((f.legacyOk && legacy) || (f.antigravityOk && antigravity)) continue;
    const m = f.re.exec(text);
    if (m) {
      const line = text.slice(0, m.index).split("\n").length;
      issues.push(issue("error", rel, `forbidden term "${f.id}" at line ${line}`));
    }
  }
};

/** Validate the kit source (names, frontmatter, placeholders, ARGS, persona skills). */
export const validateSource = (kit) => {
  const issues = [];
  const skillNames = new Set(kit.skills.map((s) => s.dir));
  const personaNames = new Set(kit.personas.map((p) => p.file.replace(/\.md$/, "")));
  const commandNames = new Set(kit.skills.filter((s) => s.kind === "command" || s.kind === "memory").map((s) => s.dir));

  for (const kind of ["command", "memory", "phase", "knowledge"]) {
    const have = new Set(kit.skills.filter((s) => s.kind === kind).map((s) => s.dir));
    for (const n of NAMES[kind]) if (!have.has(n)) issues.push(issue("error", `kit/${kind}`, `missing ${kind} skill "${n}"`));
    for (const n of have) if (!NAMES[kind].includes(n)) issues.push(issue("error", `kit/${kind}`, `unexpected ${kind} skill "${n}"`));
  }
  for (const n of NAMES.persona) if (!personaNames.has(n)) issues.push(issue("error", "kit/personas", `missing persona "${n}"`));
  for (const n of personaNames) if (!NAMES.persona.includes(n)) issues.push(issue("error", "kit/personas", `unexpected persona "${n}"`));

  const checkPlaceholders = (rel, text) => {
    // A placeholder in lower or mixed case is not replaced by the render either (JSX and Jinja braces are not one).
    for (const m of text.matchAll(/\{\{\s*(cmd|skill|skilldir|persona|delegate|ask|args|lang|version)(?::[a-z0-9-]+)?\s*\}\}/gi)) {
      if (!/^[A-Z]/.test(m[1])) issues.push(issue("error", rel, `unknown placeholder ${m[0]}`));
    }
    // Any other `{{name:value}}` without spaces is a misspelled one: `{{personna:debugger}}`.
    for (const m of text.matchAll(/\{\{([a-z][A-Za-z]*):[a-z0-9-]+\}\}/g)) {
      if (!/^(?:cmd|skill|skilldir|persona|delegate|ask|args|lang|version)$/i.test(m[1])) issues.push(issue("error", rel, `unknown placeholder ${m[0]}`));
    }
    for (const m of text.matchAll(/\{\{\s*([A-Z#/][^}\n]*?)\s*\}\}/g)) {
      const inner = m[1];
      if (/^[#/]/.test(inner) && BLOCKS.includes(inner.slice(1))) continue;
      const pm = /^([A-Z]+)(?::([a-z0-9-]+))?$/.exec(inner);
      if (!pm) {
        issues.push(issue("error", rel, `unknown placeholder {{${inner}}}`));
        continue;
      }
      const [, name, arg] = pm;
      const ok =
        (["ASK", "ARGS", "LANG", "VERSION"].includes(name) && !arg) ||
        (name === "CMD" && commandNames.has(arg)) ||
        ((name === "SKILL" || name === "SKILLDIR") && skillNames.has(arg)) ||
        ((name === "PERSONA" || name === "DELEGATE") && personaNames.has(arg));
      if (!ok) issues.push(issue("error", rel, `invalid placeholder {{${inner}}}`));
    }
    // Each block closes before the next one opens: the render does not read nested blocks.
    let open = null;
    let balanced = true;
    for (const [, mark, name] of text.matchAll(/\{\{([#/])([a-z]+)\}\}/g)) {
      if (!BLOCKS.includes(name)) continue;
      if (mark === "#" ? open !== null : open !== name) balanced = false;
      open = mark === "#" ? name : null;
    }
    if (!balanced || open !== null) issues.push(issue("error", rel, "unbalanced {{#target}} blocks"));
  };

  for (const s of kit.skills) {
    const rel = `kit/${s.source.replace(/\\/g, "/")}`;
    for (const e of s.errors) issues.push(issue("error", rel, `frontmatter: ${e}`));
    if (s.data.name !== s.dir) issues.push(issue("error", rel, `name "${s.data.name}" must equal directory "${s.dir}"`));
    const d = String(s.data.description ?? "");
    if (!d) issues.push(issue("error", rel, "missing description"));
    if (d.length > MAX_DESCRIPTION) issues.push(issue("error", rel, `description has ${d.length} chars (max ${MAX_DESCRIPTION})`));
    if (/\n/.test(d)) issues.push(issue("error", rel, "description must be one line"));
    if (s.data.context === "fork") issues.push(issue("error", rel, "context: fork is not allowed"));
    if (s.kind === "command" && !s.data["short-description"]) issues.push(issue("warn", rel, "command without short-description"));
    const sd = s.data["short-description"];
    if (sd && String(sd).length > 60) issues.push(issue("warn", rel, "short-description over 60 chars"));
    const args = (s.body.match(/\{\{\s*ARGS\s*\}\}/g) ?? []).length + s.files.reduce((n, f) => n + (f.text.match(/\{\{\s*ARGS\s*\}\}/g) ?? []).length, 0);
    if ((s.kind === "command" || s.kind === "memory") && args !== 1) issues.push(issue("error", rel, `{{ARGS}} must appear exactly once (found ${args}) (T6)`));
    if (s.kind !== "command" && s.kind !== "memory" && args > 0) issues.push(issue("error", rel, "{{ARGS}} is only for commands and redevkit-memanager"));
    if (s.data.invocation && s.data.invocation !== "user-only") issues.push(issue("error", rel, `invalid invocation "${s.data.invocation}"`));
    checkPlaceholders(rel, s.body);
    for (const f of s.files) {
      const frel = `kit/${path.posix.join(path.posix.dirname(s.source.replace(/\\/g, "/")), f.rel)}`;
      if (!/^references\/[^/]+\.md$/.test(f.rel)) issues.push(issue("error", frel, "skill directories may only hold SKILL.md and references/*.md"));
      checkPlaceholders(frel, f.text);
    }
  }
  for (const p of kit.personas) {
    const rel = `kit/${p.source}`;
    for (const e of p.errors) issues.push(issue("error", rel, `frontmatter: ${e}`));
    const name = p.file.replace(/\.md$/, "");
    if (p.data.name !== name) issues.push(issue("error", rel, `name must equal file name "${name}"`));
    const d = String(p.data.description ?? "");
    if (!d) issues.push(issue("error", rel, "missing description"));
    if (d.length > MAX_DESCRIPTION) issues.push(issue("error", rel, `description has ${d.length} chars (max ${MAX_DESCRIPTION})`));
    for (const tool of asList(p.data.tools)) if (!Object.hasOwn(ANTIGRAVITY_TOOLS, tool)) issues.push(issue("error", rel, `tool "${tool}" has no Antigravity name (src/core/targets/antigravity.js)`));
    const skills = asList(p.data.skills);
    if (skills.length > 3) issues.push(issue("error", rel, `persona preloads ${skills.length} skills (max 3)`));
    for (const sk of skills) if (!skillNames.has(sk)) issues.push(issue("error", rel, `unknown skill "${sk}" in skills:`));
    for (const sk of skills) {
      const target = kit.skills.find((s) => s.dir === sk);
      if (target?.data.invocation === "user-only") issues.push(issue("error", rel, `skill "${sk}" cannot be preloaded (user-only)`));
      // Claude Code hides a skill with `paths` until a matching file is read: the persona would start without it.
      if (target?.data.paths) issues.push(issue("error", rel, `skill "${sk}" cannot be preloaded (it has paths:)`));
    }
    if (/\{\{\s*ARGS\s*\}\}/.test(p.body)) issues.push(issue("error", rel, "{{ARGS}} is not allowed in personas"));
    checkPlaceholders(rel, p.body);
  }
  return issues;
};

const CLAUDE_SKILL_KEYS = new Set(["name", "description", "argument-hint", "user-invocable", "disable-model-invocation", "paths"]);
const CODEX_SKILL_KEYS = new Set(["name", "description", "metadata"]);
const ANTIGRAVITY_SKILL_KEYS = new Set(["name", "description", "disable-slash-command"]);
const SKILL_KEYS = { claude: CLAUDE_SKILL_KEYS, codex: CODEX_SKILL_KEYS, antigravity: ANTIGRAVITY_SKILL_KEYS };
const ANTIGRAVITY_AGENT_KEYS = new Set(["name", "description", "tools", "subagent", "mainAgent"]);
const ANTIGRAVITY_TOOL_NAMES = new Set(Object.values(ANTIGRAVITY_TOOLS).flat());
const CLAUDE_AGENT_KEYS = new Set(["name", "description", "tools", "model", "skills"]);

/**
 * Validate one rendered target (Map<rel, content>).
 * `doctor` checks the files of a project, which the user may edit (CLI-06): it turns off `kitRules`,
 * the maintainers' rules for the kit's own text (vocabulary, placeholders, frontmatter keys, size
 * limits), and passes `onDisk(rel)`, so a link to a file of the user is not broken. What stops an
 * agent from loading a file (frontmatter, TOML, a link to nothing) is an error in both.
 * `shared`: Codex and Antigravity are both installed, and .agents/skills has the form of the two.
 */
export const validateRendered = (files, targetId, { kitRules = true, onDisk = () => false, shared = false } = {}) => {
  const issues = [];
  const readers = shared ? ["codex", "antigravity"] : [targetId];
  const keys = new Set(files.keys());
  for (const [rel, raw] of files) {
    if (!/\.(md|toml|yaml|json)$/.test(rel) && rel !== ".redevkit/.gitignore") continue;
    const text = String(raw);
    const left = kitRules && text.match(LEFTOVER);
    if (left) issues.push(issue("error", rel, `leftover placeholder ${left[0]}`));
    checkText(rel, text, issues, { kitRules, antigravity: rel.startsWith(".agents/") && readers.includes("antigravity") });
    if (rel.endsWith(".md")) {
      for (const link of relativeLinks(text)) {
        const resolved = path.posix.normalize(path.posix.join(path.posix.dirname(rel), link));
        if (resolved.startsWith("..")) issues.push(issue("error", rel, `link leaves the project: ${link}`));
        else if (!keys.has(resolved) && !keys.has(resolved.replace(/\/$/, "") + "/SKILL.md") && !onDisk(resolved.replace(/\/$/, ""))) issues.push(issue("error", rel, `broken link: ${link}`));
      }
    }
    if (/^\.(claude|agents)\/skills\/[^/]+\/.+\/SKILL\.md$/.test(rel)) issues.push(issue("error", rel, "nested SKILL.md (RC3): sub-skills must be references/*.md"));
    if (/\/SKILL\.md$/.test(rel)) {
      const { data, errors, hasFrontmatter } = parseFrontmatter(text);
      if (!hasFrontmatter) issues.push(issue("error", rel, "missing frontmatter"));
      for (const e of errors) issues.push(issue("error", rel, `frontmatter: ${e}`));
      if (kitRules) for (const k of Object.keys(data)) if (!readers.some((t) => SKILL_KEYS[t].has(k))) issues.push(issue("error", rel, `frontmatter key "${k}" not allowed for ${targetId}`));
      if (!data.name || !data.description) issues.push(issue("error", rel, "name and description are required"));
      if (kitRules && String(data.description ?? "").length > MAX_DESCRIPTION) issues.push(issue("error", rel, "description over 160 chars"));
    }
    if (targetId === "claude" && /^\.claude\/agents\/[^/]+\.md$/.test(rel)) {
      // M7: the subagent frontmatter is checked as fully as a SKILL.md's.
      const { data, errors, hasFrontmatter } = parseFrontmatter(text);
      if (!hasFrontmatter) issues.push(issue("error", rel, "missing frontmatter"));
      for (const e of errors) issues.push(issue("error", rel, `frontmatter: ${e}`));
      if (!data.name || !data.description) issues.push(issue("error", rel, "name and description are required"));
      if (kitRules) for (const k of Object.keys(data)) if (!CLAUDE_AGENT_KEYS.has(k)) issues.push(issue("error", rel, `agent key "${k}" not allowed`));
      if (kitRules && asList(data.skills).length > 3) issues.push(issue("error", rel, "more than 3 preloaded skills"));
    }
    if (targetId === "antigravity" && /^\.agents\/agents\/[^/]+\.md$/.test(rel)) {
      const { data, errors, hasFrontmatter } = parseFrontmatter(text);
      if (!hasFrontmatter) issues.push(issue("error", rel, "missing frontmatter"));
      for (const e of errors) issues.push(issue("error", rel, `frontmatter: ${e}`));
      if (!data.name || !data.description) issues.push(issue("error", rel, "name and description are required"));
      for (const k of ["subagent", "mainAgent"]) if (data[k] !== undefined && typeof data[k] !== "boolean") issues.push(issue("error", rel, `${k} must be true or false`));
      if (kitRules) for (const k of Object.keys(data)) if (!ANTIGRAVITY_AGENT_KEYS.has(k)) issues.push(issue("error", rel, `agent key "${k}" not allowed`));
      if (kitRules) for (const tool of asList(data.tools)) if (!ANTIGRAVITY_TOOL_NAMES.has(tool)) issues.push(issue("error", rel, `unknown tool "${tool}"`));
    }
    if (targetId === "codex" && /^\.codex\/agents\/[^/]+\.toml$/.test(rel)) {
      try {
        const parsed = tomlParse(text);
        for (const k of ["name", "description", "developer_instructions"]) if (typeof parsed[k] !== "string" || !parsed[k]) issues.push(issue("error", rel, `missing ${k}`));
      } catch (err) {
        issues.push(issue("error", rel, `invalid TOML: ${err.message}`));
      }
    }
  }
  const budget = measureCatalog(files, targetId);
  if (budget.tokens !== undefined) {
    const size = `the names, paths and descriptions of the skills and agents take about ${budget.tokens} tokens`;
    if (!budget.withinLimit) issues.push(issue("error", `catalog:${targetId}`, `${size} (limit ${budget.limit})`));
    else if (!budget.withinSoftLimit) issues.push(issue("warn", `catalog:${targetId}`, `${size}, over half of the ${budget.limit} that Antigravity shares with the MCP tools: past the limit, the largest entries are listed by name only`));
  } else if (!budget.withinLimit) issues.push(issue("error", `catalog:${targetId}`, `catalog descriptions total ${budget.total} chars (limit ${budget.limit})`));
  else if (!budget.withinSoftLimit) issues.push(issue("warn", `catalog:${targetId}`, `catalog descriptions total ${budget.total} chars: above the ${budget.softLimit}-char fallback listing budget, so on small-context models the least-used descriptions may be dropped (names stay listed)`));
  return { issues, budget };
};

/** `kitRules` as in validateRendered: `doctor` turns the vocabulary rules off. `targets`: the installed ones. */
export const validateAgentsBlock = (block, { kitRules = true, targets = [] } = {}) => {
  const issues = [];
  // A final newline is not an extra line (M7): the same count as doctor, which passes the inner text.
  const lines = block.replace(/\n$/, "").split("\n").length;
  const bytes = Buffer.byteLength(block, "utf8");
  if (lines > AGENTS_BLOCK_MAX_LINES) issues.push(issue("error", "AGENTS.md block", `${lines} lines (max ${AGENTS_BLOCK_MAX_LINES})`));
  if (bytes > AGENTS_BLOCK_MAX_BYTES) issues.push(issue("error", "AGENTS.md block", `${bytes} bytes (max ${AGENTS_BLOCK_MAX_BYTES})`));
  const left = kitRules && block.match(LEFTOVER);
  if (left) issues.push(issue("error", "AGENTS.md block", `leftover placeholder ${left[0]}`));
  checkText("AGENTS.md block", block, issues, { kitRules, antigravity: targets.includes("antigravity") });
  return { issues, lines, bytes };
};

/** Every non-empty set of targets, in the order of TARGET_IDS. */
export const TARGET_SETS = Array.from({ length: 2 ** TARGET_IDS.length - 1 }, (_, i) => TARGET_IDS.filter((_, bit) => (i + 1) & (1 << bit)));

/** Full kit validation: source + every target, alone and together, in both languages + audits text. */
export const validateKit = ({ kit, kitRoot, langs = ["pt-BR", "en"] }) => {
  const issues = [...validateSource(kit)];
  const budgets = {};
  const blocks = {};
  // M7: one report per problem, however many languages render it; the largest size of each.
  const push = (i) => {
    if (!issues.some((x) => x.file === i.file && x.message === i.message)) issues.push(i);
  };
  const largest = (a, b) => (!a || b.total > a.total ? b : a);
  for (const lang of langs) {
    const { perTarget, files } = renderAll({ targets: TARGET_IDS, lang, kitRoot, kit });
    const common = [...files].filter(([rel]) => rel.startsWith(".redevkit/"));
    const check = (rendered, t, options) => {
      const r = validateRendered(new Map([...common, ...rendered]), t, options);
      for (const i of r.issues) push(i);
      budgets[t] = largest(budgets[t], r.budget);
    };
    for (const t of TARGET_IDS) check(renderTarget(kit, t, { lang, version: packageVersion() }), t);
    for (const t of ["codex", "antigravity"]) check(perTarget[t], t, { shared: true });
    for (const [rel, content] of files) {
      if (rel.startsWith(".redevkit/audits/") && rel.endsWith(".py")) {
        const found = [];
        checkText(rel, String(content), found);
        for (const i of found) push(i);
      }
      if (rel.startsWith(".redevkit/templates/") && /\{\{\s*[A-Z#/]/.test(String(content))) issues.push(issue("error", rel, "templates must not contain {{...}}"));
    }
    for (const targets of TARGET_SETS) {
      const block = renderAgentsBlock({ targets, lang, kitRoot });
      const r = validateAgentsBlock(block, { targets });
      const k = `${targets.join("+")}`;
      blocks[k] = { lines: Math.max(r.lines, blocks[k]?.lines ?? 0), bytes: Math.max(r.bytes, blocks[k]?.bytes ?? 0) };
      for (const i of r.issues) push(i);
    }
  }
  // The render re-quotes the values, so only the source shows a frontmatter that is not strict YAML.
  // The design.md template is out: its token maps follow the DESIGN.md format, not the kit subset.
  for (const file of listFiles(kitRoot)) {
    const rel = file.replace(/\\/g, "/");
    if (!rel.endsWith(".md") || /^templates\/[^/]+\/design\.md$/.test(rel)) continue;
    for (const e of unsafeYamlValues(readText(path.join(kitRoot, file)))) push(issue("error", `kit/${rel}`, `frontmatter: ${e}`));
  }
  // M7: the runtime entries and the CLAUDE.md pointers are kit files too (init reads them).
  try {
    const { claudeAllow, codexEntries } = loadRuntimeEntries(kitRoot);
    if (!Array.isArray(claudeAllow) || !claudeAllow.length || !claudeAllow.every((e) => typeof e === "string" && e)) {
      push(issue("error", "kit/runtime/claude-allow.json", "expected a non-empty list of strings"));
    }
    if (!codexEntries.length) push(issue("error", "kit/runtime/codex-config.toml", "no table.key entry found"));
    for (const e of codexEntries) {
      try {
        tomlParse(`v = ${e.value}`);
      } catch (err) {
        push(issue("error", "kit/runtime/codex-config.toml", `${e.table}.${e.key}: invalid TOML value (${err.message})`));
      }
    }
  } catch (err) {
    push(issue("error", "kit/runtime", `cannot read the runtime entries: ${err.message}`));
  }
  for (const lang of LANGS) {
    const rel = `kit/context/CLAUDE.${lang}.md`;
    try {
      if (!/^@AGENTS\.md\s*$/m.test(renderClaudePointer({ lang, kitRoot }))) push(issue("error", rel, "does not import @AGENTS.md"));
    } catch (err) {
      push(issue("error", rel, `cannot read: ${err.message}`));
    }
  }
  return { issues, budgets, blocks };
};
