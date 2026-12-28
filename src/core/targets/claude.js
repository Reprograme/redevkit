// Claude Code target: skills in .claude/skills, personas as subagents in .claude/agents (D17).
import { asList, stringifyFrontmatter } from "../frontmatter.js";

export const id = "claude";

export const paths = {
  skillDir: (name) => `.claude/skills/${name}`,
  skillFile: (name) => `.claude/skills/${name}/SKILL.md`,
  persona: (name) => `.claude/agents/${name}.md`,
};

export const placeholders = {
  CMD: (x) => `/${x}`,
  SKILL: (x) => paths.skillFile(x),
  SKILLDIR: (x) => paths.skillDir(x),
  PERSONA: (x) => paths.persona(x),
  DELEGATE: (x) => `delegate to the \`${x}\` subagent with the Agent tool (\`subagent_type: "${x}"\`)`,
  ARGS: () => "$ARGUMENTS",
  ASK: () =>
    [
      "**Asking the user:** use the AskUserQuestion tool. One question at a time, at most 3 options,",
      "the recommended option first and labeled \"(Recommended)\", at most 5 questions in this command.",
      "Ask only what changes scope or architecture and record every assumption. In `--auto` or",
      "non-interactive runs (`claude -p`), do not ask: adopt the recommendation and record it as an",
      "assumption, unless this file keeps the question for the user or says to stop. Gates G1-G7",
      "always stop for the user.",
    ].join("\n"),
};

/** Frontmatter for a skill (command, phase, memory or knowledge). */
export const skillFrontmatter = (kind, data) => {
  const pairs = [
    ["name", data.name],
    ["description", data.description],
  ];
  if (kind === "command" || kind === "memory") {
    if (data["argument-hint"]) pairs.push(["argument-hint", data["argument-hint"]]);
  }
  if (kind === "phase") pairs.push(["user-invocable", false]);
  if (data.invocation === "user-only") pairs.push(["disable-model-invocation", true]);
  if (kind === "knowledge" && data.paths) {
    const list = asList(data.paths);
    if (list.length) pairs.push(["paths", list]);
  }
  return stringifyFrontmatter(pairs);
};

/** Subagent file `.claude/agents/<name>.md`. */
export const personaFile = (data, body) => {
  const pairs = [
    ["name", data.name],
    ["description", data.description],
  ];
  // On Windows the PowerShell tool may stand in for Bash; a name the runtime does not have is ignored.
  const tools = asList(data.tools).flatMap((tool) => (tool === "Bash" ? [tool, "PowerShell"] : [tool]));
  if (tools.length) pairs.push(["tools", tools.join(", ")]);
  pairs.push(["model", "inherit"]);
  const skills = asList(data.skills);
  if (skills.length) pairs.push(["skills", skills]);
  // Always one blank line between the frontmatter and the body, whatever the body starts with (review 6, B8).
  return `${stringifyFrontmatter(pairs)}\n\n${body.replace(/^\n+/, "")}`;
};

/** Thin skill that points at the subagent (D17). */
export const personaSkill = (data) => {
  // The kit's coordinator is a role of the main session, never a subagent (redevkit-route).
  if (data.name === "orchestrator") {
    const role = stringifyFrontmatter([
      ["name", data.name],
      ["description", "Role of the main session; never a subagent."],
    ]);
    return `${role}

# ${data.name} (role)

Do not start \`${data.name}\` as a subagent. In this session, read \`${paths.persona(data.name)}\`
and follow \`${paths.skillFile("redevkit-orchestrate")}\`.
`;
  }
  // Short on purpose (RC1 catalog budget): the subagent's own description is already listed by
  // the Agent tool, so the pointer skill only needs to be findable by name.
  const fm = stringifyFrontmatter([
    ["name", data.name],
    ["description", `Persona pointer: delegate to the ${data.name} subagent.`],
  ]);
  return `${fm}

# ${data.name} (persona)

This skill is a pointer to the \`${data.name}\` specialist.

- To delegate work to it, use the Agent tool with \`subagent_type: "${data.name}"\`.
- Its full instructions are in \`${paths.persona(data.name)}\`. If you cannot delegate, read
  that file and apply it inline.
- Subagents never ask the user directly; they return open questions to the caller.
`;
};

export const extraFiles = () => [];
