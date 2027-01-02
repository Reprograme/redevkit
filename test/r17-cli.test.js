// Release 3.0.0: the Antigravity target in the CLI commands. Each test stands alone (the suite may be
// split by test name). SAFETY: `doctor` runs with an empty PATH (helpers.js, agentFreeEnv) or with a
// PATH that holds only the fake agy of the test.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { parseTargets } from "../src/commands/init.js";
import { which } from "../src/commands/doctor.js";
import { loadRuntimeEntries, renderAll } from "../src/core/render.js";
import { antigravityRules } from "../src/core/runtime-config.js";
import { agentFreeEnv, cli, has, read, rm, tmpProject, treeState, write } from "./helpers.js";

const MANIFEST = ".redevkit/manifest.json";
const ALL = ["claude", "codex", "antigravity"];
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}${r.stdout}`);
  return r;
};
const init = (dir, target, lang = "en") => ok(["init", "--target", target, "--lang", lang, "--yes"], dir);

/** Runs `body` in a fresh temp project, removed at the end. */
const inProject = (body) => () => {
  const dir = tmpProject();
  try {
    body(dir);
  } finally {
    rm(dir);
  }
};

/** What the agents read: every file of their folders (the config files included) and the context files. */
const agentTree = (dir) => Object.fromEntries(Object.entries(treeState(dir)).filter(([rel]) => /^(?:\.claude|\.agents|\.codex)\/|^(?:AGENTS|CLAUDE)\.md$/.test(rel)));

/** The agent tree of a first install of `target`, in a project of its own. */
const freshTree = (target, lang = "en") => {
  const dir = tmpProject();
  try {
    init(dir, target, lang);
    return agentTree(dir);
  } finally {
    rm(dir);
  }
};

/** The managed files are the ones the render produces for these targets, and no other file is in their folders. */
const assertInstalled = (dir, targets, lang = "en") => {
  const { files } = renderAll({ targets, lang });
  const manifest = manifestOf(dir);
  assert.deepEqual(manifest.targets, targets);
  assert.deepEqual(Object.keys(manifest.files).sort(), [...files.keys()].sort());
  for (const [rel, content] of files) assert.equal(read(dir, rel), String(content), rel);
  const config = new Set([".claude/settings.json", ".codex/config.toml"]);
  const stray = Object.keys(treeState(dir)).filter((rel) => /^(?:\.claude|\.agents|\.codex)\//.test(rel) && !files.has(rel) && !config.has(rel));
  assert.deepEqual(stray, []);
};

/** The JSON block of rules in the output of init, target add or doctor. */
const printedRules = (stdout) => {
  const at = stdout.indexOf('{\n  "permissions"');
  assert.notEqual(at, -1, stdout);
  return JSON.parse(stdout.slice(at, stdout.indexOf("\n}", at) + 2)).permissions.allow;
};
const RULES = antigravityRules(loadRuntimeEntries().claudeAllow);

// ---------------------------------------------------------------- --target

test("r17 cli: --target takes a name, a list, both or all, in the order of the targets", () => {
  assert.equal(parseTargets(undefined), null);
  assert.deepEqual(parseTargets("antigravity"), ["antigravity"]);
  assert.deepEqual(parseTargets("Antigravity, Claude"), ["claude", "antigravity"]);
  assert.deepEqual(parseTargets("antigravity,codex"), ["codex", "antigravity"]);
  assert.deepEqual(parseTargets("both"), ["claude", "codex"], "both stays Claude Code and Codex");
  assert.deepEqual(parseTargets("all"), ALL);
});

test("r17 cli: an unknown or repeated target is a usage error and nothing is written", inProject((dir) => {
  for (const [value, message] of [
    ["claude,cursor", /Invalid target: claude,cursor\. Use claude, codex, antigravity/],
    ["both,antigravity", /Invalid target/],
    ["all,claude", /Invalid target/],
    ["antigravity,", /Invalid target/],
    ["antigravity,antigravity", /Repeated target: antigravity\./],
    ["codex,claude,codex", /Repeated target: codex\./],
  ]) {
    const r = cli(["init", "--target", value, "--lang", "en", "--yes"], dir);
    assert.equal(r.status, 2, value);
    assert.match(r.stderr, message, value);
    assert.deepEqual(fs.readdirSync(dir), [], value);
  }
}));

// ---------------------------------------------------------------- init

test("r17 cli: init antigravity alone installs .agents only and shows the rules without writing them", inProject((dir) => {
  const r = init(dir, "antigravity");
  assertInstalled(dir, ["antigravity"]);
  for (const rel of ["CLAUDE.md", ".claude", ".codex"]) assert.equal(has(dir, rel), false, rel);
  assert.equal(has(dir, ".agents/agents/debugger.md"), true);
  assert.equal(has(dir, ".agents/skills/redevkit-deploy/agents/openai.yaml"), false);
  assert.match(r.stdout, /Next step in Antigravity: \/redevkit-new/);
  assert.match(r.stdout, /~\/\.gemini\/antigravity-cli\/settings\.json/);
  assert.match(r.stdout, /Settings › Permissions › Terminal commands, [^.]*command\(\.\.\.\)/);
  assert.match(r.stdout, /Antigravity: [^\n]*\.agents\/agents\/[^\n]*(?:trust|confiar)/);
  assert.match(r.stdout, /with \\ in place of \\\\/);
  assert.deepEqual(printedRules(r.stdout), RULES);
  assert.deepEqual(Object.keys(treeState(dir)).filter((rel) => /settings\.json|\.gemini/.test(rel)), []);
}));

test("r17 cli: init claude and antigravity installs both", inProject((dir) => {
  const r = init(dir, "claude,antigravity");
  assertInstalled(dir, ["claude", "antigravity"]);
  assert.equal(has(dir, ".codex"), false);
  assert.deepEqual(printedRules(r.stdout), RULES);
}));

test("r17 cli: init codex and antigravity writes one skill file for the two and the personas of each", inProject((dir) => {
  init(dir, "codex,antigravity");
  assertInstalled(dir, ["codex", "antigravity"]);
  const phase = read(dir, ".agents/skills/redevkit-tasks/SKILL.md");
  assert.match(phase, /^disable-slash-command: true$/m);
  assert.match(phase, /^description: "\[internal\] /m, "the Codex form is there too");
  assert.equal(has(dir, ".agents/skills/redevkit-deploy/agents/openai.yaml"), true);
  assert.equal(has(dir, ".codex/agents/debugger.toml"), true);
  assert.equal(has(dir, ".agents/agents/debugger.md"), true);
}));

test("r17 cli: init all in pt-BR installs the three and prints the rules in Portuguese", inProject((dir) => {
  const r = init(dir, "all", "pt-BR");
  assertInstalled(dir, ALL, "pt-BR");
  assert.match(r.stdout, /instalado \(claude\+codex\+antigravity, pt-BR\)/);
  assert.match(r.stdout, /Próximo passo no Antigravity: \/redevkit-new/);
  assert.match(r.stdout, /Onde colar: na lista permissions\.allow/);
  assert.match(r.stdout, /com \\ no lugar de \\\\/);
  assert.deepEqual(printedRules(r.stdout), RULES);
}));

test("r17 cli: without Antigravity no rules are shown", inProject((dir) => {
  for (const target of ["claude", "codex", "both"]) {
    const r = init(dir, target);
    assert.doesNotMatch(r.stdout, /Antigravity|"permissions"/, target);
  }
}));

test("r17 cli: a dry run of init all writes nothing", inProject((dir) => {
  ok(["init", "--target", "all", "--lang", "en", "--dry-run"], dir);
  assert.deepEqual(fs.readdirSync(dir), []);
}));

test("r17 cli: init names the other folders Antigravity reads and GEMINI.md, and leaves them alone", inProject((dir) => {
  const mine = { ".agent/rules/a.md": "a\n", "_agents/b.md": "b\n", "_agent/c.md": "c\n", "GEMINI.md": "# mine\n" };
  for (const [rel, text] of Object.entries(mine)) write(dir, rel, text);
  const r = init(dir, "antigravity");
  assert.match(r.stdout, /Detected in this project: GEMINI\.md, \.agent, _agents, _agent$/m);
  for (const [rel, text] of Object.entries(mine)) assert.equal(read(dir, rel), text, rel);
}));

test("r17 cli: init --target replaces the three targets with Antigravity alone and removes the rest", inProject((dir) => {
  init(dir, "all");
  const r = init(dir, "antigravity");
  assert.match(r.stdout, /the files of claude, codex will be removed/);
  assertInstalled(dir, ["antigravity"]);
  assert.equal(has(dir, ".codex"), false);
  assert.equal(has(dir, ".claude"), false);
}));

// ---------------------------------------------------------------- target add | remove

test("r17 cli: adding Antigravity to Codex and removing it gives back the Codex files", inProject((dir) => {
  init(dir, "codex");
  const added = ok(["target", "add", "antigravity"], dir);
  assert.deepEqual(printedRules(added.stdout), RULES);
  assertInstalled(dir, ["codex", "antigravity"]);
  assert.deepEqual(agentTree(dir), freshTree("codex,antigravity"));
  ok(["target", "remove", "antigravity"], dir);
  assertInstalled(dir, ["codex"]);
  assert.equal(has(dir, ".agents/agents"), false);
  assert.deepEqual(agentTree(dir), freshTree("codex"));
}));

test("r17 cli: adding Codex to Antigravity and removing it leaves no Codex artifact", inProject((dir) => {
  init(dir, "antigravity");
  const added = ok(["target", "add", "codex"], dir);
  assert.doesNotMatch(added.stdout, /"permissions"/);
  assertInstalled(dir, ["codex", "antigravity"]);
  ok(["target", "remove", "codex"], dir);
  assertInstalled(dir, ["antigravity"]);
  assert.equal(has(dir, ".codex"), false);
  assert.equal(has(dir, ".agents/skills/redevkit-deploy/agents"), false);
  assert.deepEqual(agentTree(dir), freshTree("antigravity"));
}));

test("r17 cli: removing Codex from the three, then Claude, ends with Antigravity alone", inProject((dir) => {
  init(dir, "all");
  ok(["target", "remove", "codex"], dir);
  assertInstalled(dir, ["claude", "antigravity"]);
  ok(["target", "remove", "claude"], dir);
  assertInstalled(dir, ["antigravity"]);
  const r = cli(["target", "remove", "antigravity"], dir);
  assert.equal(r.status, 2);
  assert.match(r.stderr, /Cannot remove the last target/);
}));

test("r17 cli: adding Antigravity to Claude and removing it leaves no .agents", inProject((dir) => {
  init(dir, "claude");
  ok(["target", "add", "antigravity"], dir);
  assertInstalled(dir, ["claude", "antigravity"]);
  ok(["target", "remove", "antigravity"], dir);
  assertInstalled(dir, ["claude"]);
  assert.equal(has(dir, ".agents"), false);
}));

test("r17 cli: a target added twice or absent is a notice, and an unknown one a usage error", inProject((dir) => {
  init(dir, "antigravity");
  assert.match(ok(["target", "add", "antigravity"], dir).stdout, /Target antigravity is already installed/);
  assert.match(ok(["target", "remove", "codex"], dir).stdout, /Target codex is not installed/);
  for (const name of ["all", "both", "claude,codex"]) {
    const r = cli(["target", "add", name], dir);
    assert.equal(r.status, 2, name);
    assert.match(r.stderr, /Use claude, codex or antigravity\./, name);
  }
}));

test("r17 cli: the user's own files in .agents survive add, remove and uninstall", inProject((dir) => {
  const mine = {
    ".agents/rules/mine.md": "my rule\n",
    ".agents/workflows/ship.md": "my workflow\n",
    ".agents/skills/my-skill/SKILL.md": "---\nname: my-skill\ndescription: mine\n---\n\nmine\n",
    ".agents/agents/my-agent.md": "---\nname: my-agent\ndescription: mine\n---\n\nmine\n",
    // Same name as a persona of the kit: never overwritten.
    ".agents/agents/debugger.md": "---\nname: debugger\ndescription: my debugger\n---\n\nmine\n",
  };
  for (const [rel, text] of Object.entries(mine)) write(dir, rel, text);
  const intact = (when) => {
    for (const [rel, text] of Object.entries(mine)) assert.equal(read(dir, rel), text, `${when}: ${rel}`);
  };
  const r = init(dir, "codex,antigravity");
  assert.match(r.stdout, /! \.agents\/agents\/debugger\.md/);
  assert.equal(manifestOf(dir).files[".agents/agents/debugger.md"], undefined);
  intact("init");
  ok(["target", "remove", "codex"], dir);
  intact("remove codex");
  ok(["target", "add", "codex"], dir);
  intact("add codex");
  ok(["target", "remove", "antigravity"], dir);
  intact("remove antigravity");
  ok(["target", "add", "antigravity"], dir);
  intact("add antigravity");
  ok(["update"], dir);
  intact("update");
  ok(["uninstall", "--yes"], dir);
  intact("uninstall");
  assert.deepEqual(Object.keys(treeState(dir)).filter((rel) => rel.startsWith(".agents/")).sort(), Object.keys(mine).sort());
}));

test("r17 cli: a shared skill the user edited is kept as a conflict when the targets change", inProject((dir) => {
  const skill = ".agents/skills/redevkit-tasks/SKILL.md";
  init(dir, "codex");
  const edited = `${read(dir, skill)}\nmy note\n`;
  write(dir, skill, edited);
  const r = ok(["target", "add", "antigravity"], dir);
  assert.match(r.stdout, /! \.agents\/skills\/redevkit-tasks\/SKILL\.md \(changed both locally and upstream\)/);
  assert.equal(read(dir, skill), edited);
  const copies = fs.readdirSync(path.join(dir, ".redevkit", "conflicts")).filter((n) => n !== ".gitignore");
  assert.equal(copies.length, 1);
  assert.match(read(dir, `.redevkit/conflicts/${copies[0]}/${skill}`), /disable-slash-command/);
  ok(["target", "remove", "antigravity"], dir);
  assert.equal(read(dir, skill), edited, "back to Codex alone, it is just a local change");
  assert.equal(manifestOf(dir).conflicts, undefined);
}));

test("r17 cli: an openai.yaml the user edited stays when Codex goes, and is no longer managed", inProject((dir) => {
  const yaml = ".agents/skills/redevkit-deploy/agents/openai.yaml";
  init(dir, "codex,antigravity");
  const edited = `${read(dir, yaml)}# mine\n`;
  write(dir, yaml, edited);
  const r = ok(["target", "remove", "codex"], dir);
  assert.match(r.stdout, /openai\.yaml \(file changed locally but removed upstream\)/);
  assert.equal(read(dir, yaml), edited);
  assert.equal(manifestOf(dir).files[yaml], undefined);
  assert.equal(has(dir, ".agents/skills/redevkit-post-quantum/agents/openai.yaml"), false, "the ones not edited go");
}));

// ---------------------------------------------------------------- update, rollback, uninstall

test("r17 cli: update of the three targets is idempotent", inProject((dir) => {
  init(dir, "all");
  const before = treeState(dir);
  const r = ok(["update"], dir);
  assert.match(r.stdout, /Nothing to do/);
  assert.deepEqual(treeState(dir), before);
}));

test("r17 cli: update of an installation made by a 2.x version adds nothing of Antigravity and loses nothing", inProject((dir) => {
  init(dir, "both");
  const manifest = manifestOf(dir);
  write(dir, MANIFEST, `${JSON.stringify({ ...manifest, version: "2.5.0" }, null, 2)}\n`);
  const before = agentTree(dir);
  ok(["update"], dir);
  assert.deepEqual(manifestOf(dir).targets, ["claude", "codex"]);
  assert.deepEqual(manifestOf(dir).files, manifest.files);
  assert.deepEqual(manifestOf(dir).config, manifest.config);
  assert.deepEqual(agentTree(dir), before);
  assert.equal(has(dir, ".agents/agents"), false);
  assert.deepEqual(Object.entries(before).filter(([, text]) => /antigravity|disable-slash-command/i.test(text)).map(([rel]) => rel), []);
}));

test("r17 cli: rollback of target add antigravity restores the Codex tree", inProject((dir) => {
  init(dir, "codex");
  const before = agentTree(dir);
  ok(["target", "add", "antigravity"], dir);
  ok(["rollback"], dir);
  assert.deepEqual(manifestOf(dir).targets, ["codex"]);
  assert.deepEqual(agentTree(dir), before);
  assert.equal(has(dir, ".agents/agents"), false);
}));

test("r17 cli: rollback of target remove antigravity brings its files back", inProject((dir) => {
  init(dir, "codex,antigravity");
  const before = agentTree(dir);
  ok(["target", "remove", "antigravity"], dir);
  ok(["rollback"], dir);
  assert.deepEqual(manifestOf(dir).targets, ["codex", "antigravity"]);
  assert.deepEqual(agentTree(dir), before);
}));

test("r17 cli: uninstall of the three targets leaves no file of the kit", inProject((dir) => {
  init(dir, "all");
  ok(["uninstall", "--yes"], dir);
  for (const rel of [".agents", ".codex", ".claude", MANIFEST, ".redevkit/audits", ".redevkit/templates"]) assert.equal(has(dir, rel), false, rel);
}));

test("r17 cli: status lists Antigravity among the targets", inProject((dir) => {
  init(dir, "all");
  assert.match(ok(["status"], dir).stdout, /Targets: claude, codex, antigravity/);
  assert.deepEqual(JSON.parse(ok(["status", "--json"], dir).stdout).targets, ALL);
}));

// ---------------------------------------------------------------- doctor

/** A folder with only a fake agy, which prints a version as the real one does. */
const fakeAgy = (dir) => {
  const bin = path.join(path.dirname(dir), "fake bin");
  fs.mkdirSync(bin);
  if (process.platform === "win32") fs.writeFileSync(path.join(bin, "agy.cmd"), "@echo 9.8.7\r\n");
  else fs.writeFileSync(path.join(bin, "agy"), "#!/bin/sh\necho 9.8.7\n", { mode: 0o755 });
  assert.ok(which("agy", agentFreeEnv({ PATH: bin }))?.startsWith(bin), "SAFETY: only the fake agy resolves");
  assert.equal(which("agy", agentFreeEnv()), null, "SAFETY: no agy on the empty PATH");
  return bin;
};
const doctorReport = (dir, env) => JSON.parse(cli(["doctor", "--json"], dir, env).stdout);

test("r17 cli: doctor shows the version of agy, and none when it is not on PATH", inProject((dir) => {
  init(dir, "antigravity");
  const env = { PATH: fakeAgy(dir) };
  assert.equal(doctorReport(dir, env).tools.agy, "9.8.7");
  assert.match(ok(["doctor"], dir, env).stdout, /· codex - · agy 9\.8\.7$/m);
  const without = doctorReport(dir);
  assert.equal(without.tools.agy, null);
  assert.equal(without.ok, true, JSON.stringify(without.issues));
  assert.match(ok(["doctor"], dir).stdout, /· agy -$/m);
}));

test("r17 cli: doctor of each set with Antigravity has no error and shows the rules and tokens", inProject((dir) => {
  for (const target of ["antigravity", "claude,antigravity", "codex,antigravity", "all"]) {
    init(dir, target);
    const report = doctorReport(dir);
    assert.deepEqual(report.issues.filter((i) => i.level === "error"), [], target);
    assert.deepEqual(report.antigravityRules, RULES, target);
    assert.equal(report.budgets.antigravity.limit, 20000, target);
    const text = ok(["doctor"], dir).stdout;
    assert.match(text, /^catalog antigravity: \d+ skills and agents, about \d+\/20000 tokens$/m, target);
    assert.doesNotMatch(text, /catalog antigravity: .*chars/, target);
    assert.deepEqual(printedRules(text), RULES, target);
    assert.match(text, /No errors\.\s*$/, target);
  }
}));

test("r17 cli: doctor without Antigravity shows no rules and warns of nothing of its own", inProject((dir) => {
  init(dir, "both");
  write(dir, "GEMINI.md", "# mine\n");
  write(dir, ".agent/skills/redevkit-new/SKILL.md", "old\n");
  const report = doctorReport(dir);
  assert.equal(report.antigravityRules, undefined);
  assert.deepEqual(report.issues.filter((i) => /GEMINI|\.agent\//.test(i.file)), []);
  assert.doesNotMatch(ok(["doctor"], dir).stdout, /"permissions"/);
}));

test("r17 cli: doctor warns of kit skills in the other folders, a long AGENTS.md and GEMINI.md", inProject((dir) => {
  init(dir, "antigravity", "pt-BR");
  for (const root of [".agent", "_agents", "_agent"]) write(dir, `${root}/skills/redevkit-new/SKILL.md`, "old copy\n");
  write(dir, ".agent/skills/my-skill/SKILL.md", "mine\n");
  write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\n${"x".repeat(24000)}\n`);
  write(dir, "GEMINI.md", "# mine\n");
  const { issues, ok: clean } = doctorReport(dir);
  assert.equal(clean, true, JSON.stringify(issues));
  const of = (file) => issues.filter((i) => i.file === file);
  for (const root of [".agent", "_agents", "_agent"]) {
    const [found] = of(`${root}/skills/`);
    assert.equal(found?.level, "warn", root);
    assert.match(found.message, /redevkit-new/);
    assert.doesNotMatch(found.message, /my-skill/);
  }
  assert.deepEqual(of("AGENTS.md").map((i) => i.level), ["warn"]);
  assert.match(of("AGENTS.md")[0].message, /24000 bytes/);
  assert.deepEqual(of("GEMINI.md").map((i) => i.level), ["info"]);
  assert.match(of("GEMINI.md")[0].message, /não grava/);
  assert.match(ok(["doctor"], dir).stdout, /^catálogo antigravity: \d+ skills e agentes, cerca de \d+\/20000 tokens$/m);
}));

test("r17 cli: doctor reports a managed Antigravity agent whose frontmatter is broken", inProject((dir) => {
  init(dir, "antigravity");
  const agent = ".agents/agents/debugger.md";
  write(dir, agent, read(dir, agent).replace("subagent: true", "subagent: maybe"));
  write(dir, ".agents/agents/test-engineer.md", "no frontmatter\n");
  write(dir, ".agents/agents/not-managed.md", "no frontmatter\n");
  const report = doctorReport(dir);
  assert.equal(report.ok, false);
  const errors = report.issues.filter((i) => i.level === "error").map((i) => `${i.file}: ${i.message}`);
  assert.ok(errors.includes(`${agent}: subagent must be true or false`), errors.join("\n"));
  assert.ok(errors.includes(".agents/agents/test-engineer.md: missing frontmatter"), errors.join("\n"));
  assert.ok(!errors.some((e) => e.includes("not-managed")), errors.join("\n"));
}));

test("r17 cli: --help names Antigravity", inProject((dir) => {
  const help = (args) => ok(args, dir).stdout.replace(/\s+/g, " ");
  assert.match(help(["--help"]), /Claude Code, Codex and Antigravity/);
  assert.match(help(["init", "--help"]), /claude \| codex \| antigravity, a comma-separated list, both \(claude and codex\) or all/);
  assert.match(help(["target", "add", "--help"]), /add claude, codex or antigravity/);
}));
