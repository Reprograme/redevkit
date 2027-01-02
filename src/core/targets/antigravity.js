// Google Antigravity target (App, IDE and the agy CLI): skills in .agents/skills, personas as
// subagents in .agents/agents. Facts and probes: docs/notas-runtime.md, "Antigravity".
import { asList, stringifyFrontmatter } from "../frontmatter.js";

export const id = "antigravity";

export const paths = {
  skillDir: (name) => `.agents/skills/${name}`,
  skillFile: (name) => `.agents/skills/${name}/SKILL.md`,
  persona: (name) => `.agents/agents/${name}.md`,
};

export const placeholders = {
  CMD: (x) => `/${x}`,
  SKILL: (x) => paths.skillFile(x),
  SKILLDIR: (x) => paths.skillDir(x),
  PERSONA: (x) => paths.persona(x),
  DELEGATE: (x) =>
    `delegate to the \`${x}\` subagent with \`invoke_subagent\` (\`TypeName: "${x}"\`); if it is not available, read \`${paths.persona(x)}\` and apply it inline`,
  ARGS: () => "the request the user wrote alongside this skill invocation",
  ASK: () =>
    [
      "**Asking the user:** if the `ask_question` tool is available, use it: one question per call, at",
      "most 3 options, the recommended option first and labeled \"(Recommended)\". Otherwise ask ONE",
      "plain-text question that states your recommendation and why, with the alternatives in prose (no",
      "numbered multiple choice). At most 5 questions in this command; ask only what changes scope or",
      "architecture and record every assumption. In `agy -p`, `--auto` or other non-interactive runs, do",
      "not ask: adopt the recommendation and record it as an assumption, unless this file keeps the",
      "question for the user or says to stop. Gates G1-G7 always stop and report to the user.",
    ].join("\n"),
};

/** Tool names of the kit (Claude's) and what they are in Antigravity. validate-kit fails on any other. */
export const TOOLS = {
  Read: ["read_file"],
  Glob: ["read_file"],
  Grep: ["read_file"],
  Edit: ["edit_file"],
  Write: ["write_file"],
  Bash: ["run_command", "manage_task"],
  WebSearch: ["search_web"],
  WebFetch: ["search_web"],
  Agent: ["invoke_subagent"],
};
/** What a persona without `tools` gets: everything but delegation. An agent file without tools only reads. */
const ALL_TOOLS = ["Read", "Edit", "Write", "Bash", "WebSearch"];

/** A phase leaves the `/` menu. No field stops the model from activating a skill. */
export const skillPairs = (kind) => (kind === "phase" ? [["disable-slash-command", true]] : []);

export const skillFrontmatter = (kind, data) =>
  stringifyFrontmatter([
    ["name", data.name],
    ["description", data.description],
    ...skillPairs(kind),
  ]);

/** Subagent file `.agents/agents/<name>.md`. */
export const personaFile = (data, body) => {
  const tools = asList(data.tools);
  const pairs = [
    ["name", data.name],
    ["description", data.description],
    ["tools", [...new Set((tools.length ? tools : ALL_TOOLS).flatMap((tool) => TOOLS[tool] ?? []))]],
    // The kit's coordinator is a role of the main session, never a subagent (redevkit-route).
    ["subagent", data.name !== "orchestrator"],
    ["mainAgent", false],
  ];
  return `${stringifyFrontmatter(pairs)}\n\n${body.replace(/^\n+/, "")}`;
};

export const extraFiles = () => [];
