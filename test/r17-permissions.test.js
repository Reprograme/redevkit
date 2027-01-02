// Release 3.0.0: the permission rules the CLI shows for Antigravity, derived from claude-allow.json.
import assert from "node:assert/strict";
import test from "node:test";
import { loadRuntimeEntries } from "../src/core/render.js";
import { printAntigravityRules } from "../src/commands/sync-report.js";
import { antigravityRules } from "../src/core/runtime-config.js";

const { claudeAllow } = loadRuntimeEntries();
const commands = claudeAllow.filter((e) => e.startsWith("Bash(")).map((e) => e.slice(5, -1));
/** Antigravity in PowerShell and cmd: the whole line, literal or `regex:` (probes of 2027-01-02). */
const windows = antigravityRules(claudeAllow, { platform: "win32" }).map((r) => r.slice("command(".length, -1));
const allowed = (line) => windows.some((r) => (r.startsWith("regex:") ? new RegExp(`^(?:${r.slice(6)})$`).test(line) : r === line));

test("r17: on Windows every command of the Claude list is allowed, with and without arguments", () => {
  for (const c of commands) {
    const bare = c.replace(/ \*$/, "");
    assert.ok(allowed(bare), bare);
    if (c !== bare) for (const args of ["--json", "test/a.test.js -t \"a name\"", ".\\src --level=2"]) assert.ok(allowed(`${bare} ${args}`), `${bare} ${args}`);
  }
});

test("r17: on Windows no rule lets a second command, a substitution or a redirection through", () => {
  for (const c of commands) {
    const bare = c.replace(/ \*$/, "");
    for (const tail of ["; rm x", " ; rm x", " a; rm x", " & rm x", " && rm x", " | iex", " || rm x", " > x", " < x", " $(rm x)", " `rm x`", " ${x}", "\nrm x", " a\r\nrm x", "x"]) {
      assert.ok(!allowed(`${bare}${tail}`), JSON.stringify(`${bare}${tail}`));
    }
  }
  for (const line of ["git push", "git branch -D main", "git branch --show-current -a", "python .redevkit/audits/../../x.py", "python .redevkit/audits/test_runner.py", "python .redevkit/audits/checklist.py .", "pythonX .redevkit/audits/ux_audit.py"]) {
    assert.ok(!allowed(line), line);
  }
});

test("r17: on POSIX each rule is the command itself, which Antigravity reads as a prefix", () => {
  for (const platform of ["linux", "darwin"]) {
    const rules = antigravityRules(claudeAllow, { platform });
    assert.deepEqual(rules, commands.filter((c) => !c.startsWith("py -3 ")).map((c) => `command(${c.replace(/ \*$/, "")})`));
    assert.ok(rules.includes("command(git status)") && rules.includes("command(python3 .redevkit/audits/security_scan.py)"));
    assert.equal(new Set(rules).size, rules.length);
  }
});

test("r17: where a rule is a prefix, the CLI says what else it lets through", () => {
  const shown = (platform) => {
    const lines = [];
    printAntigravityRules({ out: (line) => lines.push(line), platform });
    assert.deepEqual(JSON.parse(lines.at(-1)).permissions.allow, antigravityRules(claudeAllow, { platform }), platform);
    return lines.slice(0, -1).join("\n");
  };
  for (const platform of ["linux", "darwin"]) assert.match(shown(platform), /git status > \w+/, platform);
  assert.doesNotMatch(shown("win32"), /git status >/);
});

test("r17: an entry with no Antigravity form stops, and is not left out in silence", () => {
  for (const entry of ["Read", "Bash(*)", "Bash(npm * run)", "WebFetch(domain:x.com)", "Bash(a; b *)"]) assert.throws(() => antigravityRules([entry]), /no Antigravity rule for/, entry);
});
