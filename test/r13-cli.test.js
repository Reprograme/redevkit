// Regression tests of the audit of 2.1.0, CLI (CLI-01 to CLI-08). The home directory is always a simulated one.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { isHomeDir } from "../src/commands/init.js";
import { measureCatalog } from "../src/core/catalog-budget.js";
import { loadRuntimeEntries, renderAll } from "../src/core/render.js";
import { denyMissesPowerShell, heldByDeny, mergeClaudeSettings, offeredEntries, removedByUser } from "../src/core/runtime-config.js";
import { cli, has, inTerminal, read, rm, ROOT, tmpProject, treeState, write } from "./helpers.js";

const SETTINGS = ".claude/settings.json";
const CONFIG = ".codex/config.toml";
const MANIFEST = ".redevkit/manifest.json";
const json = (v) => `${JSON.stringify(v, null, 2)}\n`;
const at = (dir, rel) => path.join(dir, ...rel.split("/"));
const inProject = (fn) => () => {
  const dir = tmpProject();
  try {
    fn(dir);
  } finally {
    rm(dir);
  }
};
const ok = (args, dir, env) => {
  const r = cli(args, dir, env);
  assert.equal(r.status, 0, r.stderr + r.stdout);
  return r.stdout;
};
const init = (dir, target = "both") => ok(["init", "--target", target, "--lang", "en", "--yes"], dir);
const settingsOf = (dir) => JSON.parse(read(dir, SETTINGS));
const allowOf = (dir) => settingsOf(dir).permissions.allow;
const manifestOf = (dir) => JSON.parse(read(dir, MANIFEST));
const doctor = (dir) => {
  const r = cli(["doctor", "--json"], dir);
  return { status: r.status, issues: JSON.parse(r.stdout).issues };
};
const issuesOf = (dir, file) => doctor(dir).issues.filter((i) => i.file === file).map((i) => `${i.level}: ${i.message}`);
const { claudeAllow } = loadRuntimeEntries();
const bash = claudeAllow.filter((e) => e.startsWith("Bash("));
const powershell = claudeAllow.filter((e) => e.startsWith("PowerShell("));
const twin = (e) => e.replace(/^Bash\(/, "PowerShell(");

/** The state 2.1.0 left: only the Bash entries, without the ones in `removed`. */
const as210 = (dir, { removed = [], settings = {} } = {}) => {
  write(dir, SETTINGS, json({ ...settings, permissions: { ...settings.permissions, allow: bash.filter((e) => !removed.includes(e)) } }));
  const m = manifestOf(dir);
  Object.assign(m.config, { claudeAllow: bash, claudeOffered: bash });
  write(dir, MANIFEST, json(m));
};

// ---------------------------------------------------------------- CLI-01: the PowerShell tool of Claude Code

test("CLI-01: every Bash entry has its PowerShell twin, and the other way round", () => {
  assert.equal(bash.length, 60, "54 up to 2.3.1; 2.4.0 adds five test runners and git check-ignore");
  assert.deepEqual(powershell, bash.map(twin));
  assert.equal(claudeAllow.length, bash.length * 2);
});

test("CLI-01: update gives the twins to an installation of 2.1.0, once, and uninstall removes them", inProject((dir) => {
  write(dir, SETTINGS, json({ model: "x", permissions: { allow: ["PowerShell(Get-Date)"] } }));
  init(dir, "claude");
  as210(dir, { settings: { model: "x" } });
  const s = settingsOf(dir);
  s.permissions.allow.push("PowerShell(Get-Date)");
  write(dir, SETTINGS, json(s));
  assert.match(issuesOf(dir, SETTINGS).join(), new RegExp(`^warn: ${bash.length} managed allow entr\\(ies\\) never added \\(run redevkit update\\)$`));
  assert.match(ok(["update"], dir), new RegExp(`settings\\.json: \\+${bash.length}`));
  assert.deepEqual(allowOf(dir).filter((e) => e !== "PowerShell(Get-Date)"), claudeAllow);
  assert.match(ok(["update"], dir), /Nothing to do/);
  assert.deepEqual(issuesOf(dir, SETTINGS), []);
  ok(["uninstall", "--yes"], dir);
  assert.deepEqual(settingsOf(dir), { model: "x", permissions: { allow: ["PowerShell(Get-Date)"] } });
}));

test("CLI-01: the twin of a Bash entry the user removed stays out until --restore", inProject((dir) => {
  init(dir, "claude");
  const removed = ["Bash(npm test *)", "Bash(py -3 .redevkit/audits/ux_audit.py *)"];
  as210(dir, { removed });
  ok(["update"], dir);
  const out = [...removed, ...removed.map(twin)];
  const left = claudeAllow.filter((e) => !out.includes(e));
  assert.deepEqual([...allowOf(dir)].sort(), [...left].sort());
  assert.match(ok(["update"], dir), /Nothing to do/);
  assert.match(issuesOf(dir, SETTINGS).join(), /^info: 4 managed allow entr\(ies\) absent: removed by you/);
  // Offered now: removing only the PowerShell form later is a decision about that form.
  write(dir, SETTINGS, json({ permissions: { allow: allowOf(dir).filter((e) => e !== "PowerShell(go test *)") } }));
  assert.match(ok(["update"], dir), /Nothing to do/);
  assert.ok(allowOf(dir).includes("Bash(go test *)") && !allowOf(dir).includes("PowerShell(go test *)"));
  ok(["update", "--restore"], dir);
  assert.deepEqual([...allowOf(dir)].sort(), [...claudeAllow].sort());
}));

test("CLI-01: a twin follows the decision about the old text of its Bash entry too (1.5.2)", () => {
  const { claude: offered } = offeredEntries({ claudeAllow: ["Bash(npx jest *)"] });
  assert.equal(removedByUser("PowerShell(npx --no-install jest *)", [], offered), true, "the old Bash text was removed");
  assert.equal(removedByUser("PowerShell(npx --no-install jest *)", ["Bash(npx jest *)"], offered), false, "it is there");
  assert.equal(removedByUser("PowerShell(python .redevkit/audits/ux_audit.py *)", [], offered), true, "the old wildcard was removed");
  assert.equal(removedByUser("PowerShell(deno test *)", [], offered), false, "never offered in any form");
});

test("CLI-01: a Bash deny rule turns the PowerShell tool off, and the entries do not turn it on again", inProject((dir) => {
  const deny = { permissions: { deny: ["Bash(git push *)"] } };
  assert.deepEqual(heldByDeny(claudeAllow, deny.permissions), powershell);
  assert.deepEqual(heldByDeny(claudeAllow, { deny: ["Bash"] }), powershell, "the whole tool");
  for (const p of [undefined, {}, { deny: ["Read(.env)", "BashOutput"] }, { ask: ["Bash(git push *)"] }, { deny: ["Bash(git push *)", "PowerShell(git push *)"] }, { deny: "Bash" }]) assert.deepEqual(heldByDeny(claudeAllow, p), [], JSON.stringify(p));
  write(dir, SETTINGS, json(deny));
  const r = init(dir, "claude");
  assert.match(r, new RegExp(`! \\.claude\\/settings\\.json: the ${powershell.length} permissions of the PowerShell tool stay out`));
  assert.deepEqual(allowOf(dir), bash);
  assert.match(ok(["update"], dir), /Nothing to do/);
  assert.match(issuesOf(dir, SETTINGS).join(), new RegExp(`^info: ${powershell.length} PowerShell allow entries left out: permissions\\.deny`));
  // With the PowerShell form of the rule they come, and are not taken for entries the user removed.
  write(dir, SETTINGS, json({ permissions: { ...settingsOf(dir).permissions, deny: ["Bash(git push *)", "PowerShell(git push *)"] } }));
  assert.match(ok(["update"], dir), new RegExp(`\\+${powershell.length}`));
  assert.deepEqual([allowOf(dir), issuesOf(dir, SETTINGS)], [claudeAllow, []]);
  // A deny rule written after the installation: doctor says that it does not cover the tool.
  write(dir, SETTINGS, json({ permissions: { ...settingsOf(dir).permissions, ...deny.permissions } }));
  assert.match(issuesOf(dir, SETTINGS).join(), /^warn: permissions\.deny has Bash rules, which do not cover the PowerShell tool/);
  assert.equal(denyMissesPowerShell({ deny: ["Bash(x)"], allow: ["Bash(y)"] }), false, "the tool is off");
}));

test("CLI-01: entries a deny rule keeps out do not forget that the user had removed them", () => {
  const r = mergeClaudeSettings(json({ permissions: { allow: bash, deny: ["Bash(x)"] } }), claudeAllow, { managed: claudeAllow, offered: claudeAllow });
  assert.deepEqual([r.added, r.held, r.offered], [[], powershell, claudeAllow]);
});

// ---------------------------------------------------------------- CLI-02: rollback names the edits it takes away

const LOST = /^! These files had changes made after that operation.*?: (.*)\. The version from before the rollback is in (.*)\.$/m;

test("CLI-02: rollback names the notes and the settings written after the operation, and where they are", inProject((dir) => {
  write(dir, SETTINGS, json({ model: "x" }));
  write(dir, CONFIG, 'model = "m"\n');
  write(dir, "AGENTS.md", "# Team\n\nUse tabs.\n");
  init(dir);
  write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\nRun pnpm.\n`);
  write(dir, SETTINGS, json({ ...settingsOf(dir), env: { A: "1" } }));
  write(dir, CONFIG, read(dir, CONFIG).replace('"m"', '"n"'));
  const before = treeState(dir);
  const dry = ok(["rollback", "--dry-run"], dir);
  assert.match(dry, /^! These files have changes made after that operation.*: AGENTS\.md, \.claude\/settings\.json, \.codex\/config\.toml\. /m);
  assert.deepEqual(treeState(dir), before);
  const [, files, safety] = LOST.exec(ok(["rollback"], dir)) ?? [];
  assert.equal(files, `AGENTS.md, ${SETTINGS}, ${CONFIG}`);
  assert.equal(read(dir, "AGENTS.md"), "# Team\n\nUse tabs.\n");
  assert.match(fs.readFileSync(path.join(dir, safety, "AGENTS.md"), "utf8"), /Run pnpm\./);
}));

test("CLI-02: a file that is not UTF-8 is compared too", inProject((dir) => {
  write(dir, CONFIG, 'model = "m"\n');
  init(dir);
  fs.writeFileSync(at(dir, CONFIG), Buffer.from(read(dir, CONFIG).replace('"m"', '"observa\xe7\xe3o"'), "latin1"));
  assert.match(ok(["rollback", "--dry-run"], dir), /^! These files have changes made after that operation.*: \.codex\/config\.toml\. /m);
}));

test("CLI-02: also when the file is removed whole, and when a kit file was edited", inProject((dir) => {
  write(dir, SETTINGS, json({ model: "x" }));
  init(dir, "claude"); // no AGENTS.md before: the rollback deletes it
  write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\nRun pnpm.\n`);
  const skill = ".claude/skills/redevkit-new/SKILL.md";
  write(dir, skill, `${read(dir, skill)}\nmine\n`);
  assert.equal(LOST.exec(ok(["rollback"], dir))?.[1], `AGENTS.md, ${skill}`);
  assert.equal(has(dir, "AGENTS.md"), false);
}));

test("CLI-02: nothing is said when the user changed nothing, the migration of CLAUDE.md included", inProject((dir) => {
  write(dir, "AGENTS.md", "# Team\n");
  write(dir, "CLAUDE.md", "# Claude\n\nUse tabs.\n");
  write(dir, SETTINGS, '{"model":"x","permissions":{"allow":["Bash(ls)","Bash(npm test *)"]}}');
  write(dir, CONFIG, 'model = "m"\n[features]\nx = true\n');
  const before = treeState(dir);
  init(dir);
  assert.match(read(dir, "AGENTS.md"), /migrated from CLAUDE\.md[^\n]*\n\n# Claude\n\nUse tabs\./);
  assert.doesNotMatch(ok(["rollback", "--dry-run"], dir), /changes made after/);
  assert.doesNotMatch(ok(["rollback"], dir), /changes made after/);
  for (const f of Object.keys(before)) assert.equal(read(dir, f), before[f], f);
  // A line the user took out is given back: nothing is lost.
  init(dir);
  write(dir, "AGENTS.md", read(dir, "AGENTS.md").replace("# Team", ""));
  assert.doesNotMatch(ok(["rollback"], dir), /changes made after/);
}));

test("CLI-02: notes written after an uninstall are named too", inProject((dir) => {
  write(dir, "AGENTS.md", "# Team\n");
  init(dir, "claude");
  ok(["uninstall", "--yes"], dir);
  write(dir, "AGENTS.md", `${read(dir, "AGENTS.md")}\nRun pnpm.\n`);
  assert.equal(LOST.exec(ok(["rollback"], dir))?.[1], "AGENTS.md");
}));

test("CLI-02: files that an operation killed halfway had written are not taken for edits of the user", inProject((dir) => {
  init(dir, "claude");
  const kill = path.join(path.dirname(dir), "kill.mjs");
  fs.writeFileSync(kill, `import fs from "node:fs";
for (const k of ["renameSync", "copyFileSync"]) { const real = fs[k]; fs[k] = (...a) => { if (/projeto [^/]*\\/AGENTS\\.md$/.test(String(a[1]).replaceAll("\\\\", "/"))) process.reallyExit(137); return real(...a); }; }
`);
  const r = cli(["init", "--yes", "--lang", "pt-BR"], dir, { NODE_OPTIONS: `--import=${pathToFileURL(kill).href}` });
  assert.equal(r.status, 137, r.stdout + r.stderr);
  fs.rmSync(at(dir, ".redevkit/redevkit.lock"), { force: true });
  assert.ok(doctor(dir).issues.some((i) => /modified locally/.test(i.message)), "files of the killed run are on disk");
  const out = ok(["rollback"], dir);
  assert.doesNotMatch(out, /changes made after/);
  assert.match(out, /restored/);
}));

// ---------------------------------------------------------------- CLI-03: an unreadable manifest

const conflict = (text) => `<<<<<<< HEAD\n${text}=======\n${text}>>>>>>> other\n`;

test("CLI-03: with an unreadable manifest every command gives the way back that loses nothing first", inProject((dir) => {
  write(dir, "AGENTS.md", "# Team\n");
  init(dir);
  write(dir, MANIFEST, conflict(read(dir, MANIFEST)));
  const before = treeState(dir);
  for (const args of [["init", "--yes"], ["update"], ["status"], ["target", "remove", "codex"], ["uninstall", "--yes"], ["rollback"], ["rollback", "--dry-run"]]) {
    const r = cli(args, dir);
    assert.equal(r.status, 1, args.join(" "));
    const git = r.stderr.indexOf("git checkout HEAD -- .redevkit/manifest.json");
    const move = r.stderr.search(/mov[ae] \.redevkit\/manifest\.json/);
    assert.ok(git > 0 && move > git, `${args.join(" ")}: ${r.stderr}`);
    const rollback = r.stderr.indexOf("redevkit rollback");
    assert.ok(rollback === -1 || rollback > move, `${args.join(" ")}: the rollback comes last`);
    assert.deepEqual(treeState(dir), before, args.join(" "));
  }
  assert.match(issuesOf(dir, MANIFEST).join(), /^error: manifest is not valid JSON.*git checkout HEAD -- \.redevkit\/manifest\.json/s);
  // The backup of the first init is still restored on request.
  const [id] = fs.readdirSync(at(dir, ".redevkit/backups")).filter((f) => !f.startsWith("."));
  assert.match(cli(["rollback"], dir).stderr, new RegExp(`redevkit rollback --backup ${id}`));
  ok(["rollback", "--backup", id], dir);
  assert.equal(read(dir, "AGENTS.md"), "# Team\n");
  assert.equal(has(dir, ".claude"), false);
}));

test("CLI-03: with a backup that has a manifest, rollback still recovers the installation", inProject((dir) => {
  init(dir, "claude");
  ok(["target", "add", "codex"], dir);
  write(dir, MANIFEST, "{");
  ok(["rollback"], dir);
  assert.deepEqual(manifestOf(dir).targets, ["claude"]);
}));

const git = (dir, ...args) => spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", ...args], { cwd: dir, encoding: "utf8" });

test("CLI-03: the git recipe works in a real merge conflict", { skip: git(ROOT, "--version").status !== 0 }, inProject((dir) => {
  init(dir, "claude");
  git(dir, "init", "-q", "-b", "main");
  git(dir, "add", "-A");
  assert.equal(git(dir, "commit", "-qm", "a").status, 0);
  const stamp = (v) => write(dir, MANIFEST, json({ ...manifestOf(dir), lastRunId: v }));
  git(dir, "checkout", "-qb", "other");
  stamp("run-b");
  git(dir, "commit", "-qam", "b");
  git(dir, "checkout", "-q", "main");
  stamp("run-c");
  git(dir, "commit", "-qam", "c");
  assert.match(git(dir, "merge", "other").stdout, /CONFLICT.*manifest\.json/);
  assert.equal(cli(["update"], dir).status, 1);
  assert.equal(git(dir, "checkout", "HEAD", "--", MANIFEST).status, 0);
  assert.match(ok(["update"], dir), /Nothing to do/);
}));

test("CLI-03: the recipe without git recognizes the installed files and keeps the changed one", inProject((dir) => {
  init(dir);
  const [n, allow] = [Object.keys(manifestOf(dir).files).length, allowOf(dir)];
  const skill = ".claude/skills/redevkit-new/SKILL.md";
  write(dir, skill, `${read(dir, skill)}\nmine\n`);
  const agents = read(dir, "AGENTS.md");
  fs.renameSync(at(dir, MANIFEST), path.join(path.dirname(dir), "damaged.json"));
  assert.match(init(dir), new RegExp(`Files: 0 new, 0 updated, 0 removed, ${n - 1} unchanged, 1 conflicts`));
  assert.match(read(dir, skill), /\nmine\n$/);
  assert.deepEqual([read(dir, "AGENTS.md"), allowOf(dir)], [agents, allow]);
  assert.equal(Object.keys(manifestOf(dir).files).length, n - 1, "the changed one is the user's until it is settled");
}));

// ---------------------------------------------------------------- CLI-04: the home directory

const withHome = (home) => ({ HOME: home, USERPROFILE: home });

test("CLI-04: init refuses the home directory, also with --force, and accepts a project inside it", inProject((dir) => {
  const home = path.join(dir, "home");
  write(home, SETTINGS, json({ model: "x" }));
  const before = treeState(home);
  const env = withHome(home);
  fs.mkdirSync(path.join(home, "proj"));
  const spelled = [
    [["init", "--yes"], home], [["init", "--here", "--yes", "--force"], home], [["init", "--dry-run"], home],
    [["init", `${home}${path.sep}`, "--yes"], dir], [["init", "..", "--yes"], path.join(home, "proj")], [["init", "home/proj/..", "--yes"], dir],
  ];
  for (const [args, cwd] of spelled) {
    const r = cli([...args, "--lang", "en"], cwd, env);
    assert.equal(r.status, 2, `${args.join(" ")}: ${r.stdout}${r.stderr}`);
    assert.match(r.stderr, /is your home directory.*Nothing was changed.*--allow-home \(--force is not enough\)/);
    assert.deepEqual(treeState(home), before);
  }
  ok(["init", "proj", "--yes", "--target", "claude"], home, env);
  ok(["init", "new/deep", "--yes", "--target", "claude"], home, env);
  assert.ok(has(home, "proj/.redevkit/manifest.json") && has(home, "new/deep/.redevkit/manifest.json"));
  assert.equal(read(home, SETTINGS), before[SETTINGS]);
  ok(["init", "--yes", "--allow-home", "--target", "claude"], home, env);
  assert.ok(has(home, MANIFEST));
}));

test("CLI-04: the home directory is found by any name that leads to it", inProject((dir) => {
  const home = path.join(dir, "Home Folder");
  fs.mkdirSync(path.join(home, "proj"), { recursive: true });
  const is = (p) => isHomeDir(p, () => home);
  const link = path.join(dir, "link");
  fs.symlinkSync(home, link, "junction");
  try {
    assert.deepEqual([is(home), is(link), is(path.join(link, "proj")), is(path.join(home, "proj")), is(dir), is(path.join(dir, "none"))], [true, true, false, false, false, false]);
    assert.equal(isHomeDir(home, () => link), true, "the home directory itself is a link");
  } finally {
    fs.unlinkSync(link); // the link, before anything deletes the folder
  }
  if (process.platform === "win32") {
    assert.equal(is(home.toUpperCase()), true);
    const short = spawnSync("cmd.exe", ["/d", "/c", `for %I in ("${home}") do @echo %~sI`], { encoding: "utf8", windowsVerbatimArguments: true }).stdout.trim();
    assert.equal(is(short), true, short); // the long name where the drive has no 8.3 names
  }
  // A home directory the system does not know, or a relative one, never stops an installation.
  assert.equal(isHomeDir(dir, () => { throw new Error("ENOENT"); }), false);
  for (const h of ["", "."]) assert.equal(isHomeDir(process.cwd(), () => h), false);
  const missing = path.join(dir, "missing");
  assert.equal(isHomeDir(missing, () => missing), true, "not created yet");
}));

test("CLI-04: init shows the project directory before the questions, and in every other form", inProject((dir) => {
  const asked = inTerminal(["init"], dir, "claude\nen\n").stdout;
  // The folder as a process names it: the temp folder of macOS is a link, and there the link is followed.
  const shown = spawnSync(process.execPath, ["-p", "process.cwd()"], { cwd: dir, encoding: "utf8" }).stdout.trim();
  assert.ok(asked.indexOf(`Pasta do projeto: ${shown}`) >= 0 && asked.indexOf(`Pasta do projeto: ${shown}`) < asked.indexOf("Alvo da instalação"), asked);
  for (const args of [["init", "--dry-run", "--lang", "en"], ["init", "--yes", "--lang", "en"], ["init", "--yes"]]) assert.ok(ok(args, dir).startsWith(`Project directory: ${shown}\n`), args.join(" "));
}));

// ---------------------------------------------------------------- CLI-05, CLI-06: doctor

const blockOf = (text) => /(REDEVKIT:BEGIN[^\n]*\n)([\s\S]*?)(<!-- REDEVKIT:END)/.exec(text);

test("CLI-05: doctor finds an empty or cut block, and accepts the one that init wrote", inProject((dir) => {
  for (const args of [["--target", "claude", "--lang", "en"], ["--target", "both", "--lang", "pt-BR"], ["--target", "codex", "--lang", "pt-BR"]]) {
    ok(["init", "--yes", ...args], dir);
    assert.deepEqual(issuesOf(dir, "AGENTS.md"), [], args.join(" "));
  }
  const whole = read(dir, "AGENTS.md");
  const [, begin, inner, end] = blockOf(whole);
  write(dir, "AGENTS.md", `${whole.replace(/\n/g, "\r\n")}\r\nMine.\r\n`);
  assert.deepEqual(issuesOf(dir, "AGENTS.md"), [], "CRLF, and notes outside the block");
  const lines = inner.split("\n");
  for (const text of ["\n", lines.slice(0, 20).join("\n")]) {
    write(dir, "AGENTS.md", whole.replace(inner, () => text));
    assert.match(issuesOf(dir, "AGENTS.md").join(), /^error: \d+ line\(s\) of the REDEVKIT block are missing or changed: run redevkit update/);
    assert.equal(cli(["doctor"], dir).status, 1);
    ok(["update"], dir);
    assert.equal(read(dir, "AGENTS.md"), whole, "update writes it again");
  }
  // Text added inside: no rule is missing, but the next update takes the text away.
  write(dir, "AGENTS.md", whole.replace(begin, () => `${begin}\nUse pnpm.\n`));
  assert.match(issuesOf(dir, "AGENTS.md").join(), /^warn: the REDEVKIT block was edited/);
  // The block of another version cannot be compared.
  write(dir, "AGENTS.md", whole.replace(inner + end, () => `\nold rules\n${end}`));
  write(dir, MANIFEST, json({ ...manifestOf(dir), version: "2.1.0-old" }));
  assert.deepEqual(issuesOf(dir, "AGENTS.md"), []);
}));

test("CLI-06: init, update and doctor say that AGENTS.override.md hides AGENTS.md from Codex", inProject((dir) => {
  const NAME = "AGENTS.override.md";
  const re = /^! Codex reads AGENTS\.override\.md instead of the AGENTS\.md/m;
  fs.mkdirSync(path.join(dir, NAME));
  assert.doesNotMatch(ok(["init", "--dry-run", "--lang", "en"], dir), re, "a folder with that name");
  fs.rmdirSync(path.join(dir, NAME));
  write(dir, NAME, "# Mine\n");
  assert.doesNotMatch(init(dir, "claude"), re, "Claude Code does not read it");
  assert.deepEqual(issuesOf(dir, NAME), []);
  assert.match(ok(["target", "add", "codex"], dir), re);
  assert.match(ok(["update"], dir), re);
  assert.match(ok(["init", "--dry-run"], dir), re);
  assert.match(issuesOf(dir, NAME).join(), /^warn: Codex reads this file instead of AGENTS\.md/);
  fs.rmSync(path.join(dir, NAME));
  assert.doesNotMatch(ok(["update"], dir), re);
}));

// ---------------------------------------------------------------- the docs

const doc = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8").replace(/\s+/g, " ");

test("CLI-01, CLI-02, CLI-04, CLI-07: both READMEs tell the same", () => {
  for (const rel of ["README.md", "README.pt-BR.md"]) {
    const text = doc(rel);
    for (const s of ["`PowerShell(...)`", "`--allow-home`", "suppress_unstable_features_warning = true", "`AGENTS.override.md`", "`permissions.deny`"]) assert.ok(text.includes(s), `${rel}: ${s}`);
    assert.equal(text.split("`--allow-home`").length, 4, `${rel}: the option table, the text and the CLI reference`);
  }
  assert.match(doc("README.md"), /changes you made to `AGENTS\.md`[^.]* after that operation/);
  assert.match(doc("README.pt-BR.md"), /o que você mudou no `AGENTS\.md`[^.]* depois dessa operação/);
});

test("CLI-08: the runtime note gives the size of the catalog with the names, not only the descriptions", () => {
  const { perTarget } = renderAll({ targets: ["claude"], lang: "en" });
  const b = measureCatalog(perTarget.claude, "claude");
  assert.ok(b.names > 0 && b.total <= b.softLimit);
  const note = doc("docs/notas-runtime.md");
  assert.match(note, /só as descrições somam menos de 8\.000/);
  assert.equal(b.total + b.names > b.softLimit, /com os nomes, a listagem passa desse valor/.test(note));
});
