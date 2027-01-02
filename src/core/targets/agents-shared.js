// Codex and Antigravity both read .agents/skills: with the two installed, each skill is one file that
// holds both forms side by side. The personas stay apart (.codex/agents, .agents/agents).
import { stringifyFrontmatter } from "../frontmatter.js";

/** A code span with a command or persona in it: the whole span is repeated, arguments included. */
const SPAN = /`[^`\n]*\{\{\s*(?:CMD|PERSONA):[a-z0-9-]+\s*\}\}[^`\n]*`/g;
const IN_SPAN = /\{\{\s*(CMD|SKILL|SKILLDIR|PERSONA):([a-z0-9-]+)\s*\}\}/g;
const ANY = /\{\{\s*([A-Z]+)(?::([a-z0-9-]+))?\s*\}\}/g;

export const combine = (codex, antigravity) => {
  const targets = [codex, antigravity];
  const unique = (values) => [...new Set(values)];
  const either = (name) => (x) => unique(targets.map((t) => t.placeholders[name](x))).join("` or `");
  const ask = (target, label) => target.placeholders.ASK().replace("**Asking the user:**", `**On ${label}:** to ask the user,`);
  return {
    id: "codex+antigravity",
    ids: targets.map((t) => t.id),
    paths: { skillDir: codex.paths.skillDir, skillFile: codex.paths.skillFile },
    placeholders: {
      CMD: either("CMD"),
      SKILL: either("SKILL"),
      SKILLDIR: either("SKILLDIR"),
      PERSONA: either("PERSONA"),
      DELEGATE: (x) => `on Codex, ${codex.placeholders.DELEGATE(x)}; on Antigravity, ${antigravity.placeholders.DELEGATE(x)}`,
      ARGS: () => unique(targets.map((t) => t.placeholders.ARGS())).join(" or "),
      ASK: () => `${ask(codex, "Codex")}\n\n${ask(antigravity, "Antigravity")}`,
    },
    /** Inside the block of one target, the placeholders take the form of that target alone. */
    resolveBlocks: (text) =>
      targets.reduce((out, t) => out.replace(new RegExp(`\\{\\{#${t.id}\\}\\}[\\s\\S]*?\\{\\{/${t.id}\\}\\}`, "g"), (block) => block.replace(ANY, (match, name, arg) => t.placeholders[name]?.(arg) ?? match)), text),
    /** `{{CMD:x}} --auto` in a code span becomes `$x --auto` or `/x --auto`. */
    expandSpans: (text) =>
      text.replace(SPAN, (span) => unique(targets.map((t) => span.replace(IN_SPAN, (_, name, arg) => t.placeholders[name](arg)))).join(" or ")),
    skillFrontmatter: (kind, data) => stringifyFrontmatter([...codex.skillPairs(kind, data), ...antigravity.skillPairs(kind)]),
    extraFiles: codex.extraFiles,
  };
};
