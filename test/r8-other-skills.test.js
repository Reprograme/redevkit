// Review 8, slice other-skills: the recipes the knowledge skills teach are run, not only read.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { detectPython, spawnArgs, which } from "../src/commands/doctor.js";
import { KIT_ROOT } from "../src/core/render.js";
import { extraFiles } from "../src/core/targets/codex.js";
import { rm, tmpProject, treeState, write } from "./helpers.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, "skills", rel), "utf8");
const flat = (rel) => raw(rel).replace(/\s+/g, " ");
/** The code of the first `lang` fence after `heading`. */
const fence = (text, heading, lang) => {
  const start = text.indexOf(heading);
  assert.notEqual(start, -1, heading);
  const m = text.slice(start).match(new RegExp("```" + lang + "\\n([\\s\\S]*?)```"));
  assert.ok(m, `no ${lang} block after ${heading}`);
  return m[1];
};

const win = process.platform === "win32";
/** Git Bash on Windows (the `bash` of the PATH may be the one of WSL), else the bash of the system. */
const BASH = (() => {
  if (!win) return "bash";
  const git = spawnSync("git", ["--exec-path"], { encoding: "utf8" });
  const exe = git.stdout ? path.resolve(git.stdout.trim(), "..", "..", "..", "bin", "bash.exe") : "";
  return exe && fs.existsSync(exe) ? exe : null;
})();
const bash = (script, cwd) =>
  spawnSync(BASH, ["-c", `${win ? 'export PATH="/usr/bin:$PATH"; ' : ""}${script}`], { cwd, encoding: "utf8", timeout: 60_000 });
const NO_BASH = !BASH || spawnSync(BASH, ["-c", "exit 0"]).status !== 0 ? "no bash" : false;

const SHELLS = ["powershell.exe", "pwsh"].filter((s) => spawnSync(s, ["-NoProfile", "-Command", "exit 0"], { timeout: 60_000 }).status === 0);
const NO_PS = SHELLS.length ? false : "no PowerShell";
/** Runs a script file, as a user would, in the working directory `cwd`. */
const ps = (shell, script, cwd) => {
  const file = path.join(path.dirname(cwd), "script.ps1");
  fs.writeFileSync(file, script);
  return spawnSync(shell, ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", file], { cwd, encoding: "utf8", timeout: 60_000 });
};

const BATCH = "batch-operations/SKILL.md";
// Route folders of Next.js: read as a wildcard, `[id]` is the folder `d`, and `[...slug]` too on 5.1.
const TREE = {
  "src/aaa/header.ts": "export const HEADER = oldPattern();\r\n",
  "src/app/d/page.tsx": "export const D = oldPattern();\n",
  "src/app/[id]/page.tsx": "// the id route has no match\n",
  "src/app/[locale]/page.tsx": "// the locale route has no match\r\n",
  "src/app/[locale]/about us/ação.tsx": 'const ç = "ação"; oldPattern(); oldPatternX(); OLDPATTERN();\r\nno final newline',
  "src/app/[...slug]/page.tsx": "oldPattern(1);\n",
  "src/lib/bom.ts": '\uFEFFoldPattern("é");\r\n',
  "src/lib/untouched.ts": "a\r\nb\r\n",
  "src/lib/notes.txt": "oldPattern\n",
};
const EXPECTED = Object.fromEntries(
  Object.entries(TREE).map(([k, v]) => [k, k.endsWith(".txt") ? v : v.replace(/\boldPattern\b/g, "newPattern")]),
);
const tree = () => {
  const dir = tmpProject();
  for (const [rel, text] of Object.entries(TREE)) write(dir, rel, text);
  return dir;
};

test("r8 SKO-02: the PowerShell batch changes only the files that match, also under [id], [locale] and [...slug]", { skip: NO_PS }, () => {
  const script = fence(raw(BATCH), "### Step 3", "powershell");
  for (const shell of SHELLS) {
    const dir = tree();
    try {
      const r = ps(shell, script, dir);
      assert.equal(r.status, 0, `${shell}: ${r.stderr}`);
      assert.deepEqual(treeState(dir), EXPECTED, shell);
    } finally {
      rm(dir);
    }
  }
});

test("r8 SKO-02: a file that is not UTF-8 stops the PowerShell batch before any write, with a non-zero exit", { skip: NO_PS }, () => {
  const script = fence(raw(BATCH), "### Step 3", "powershell");
  for (const shell of SHELLS) {
    const dir = tree();
    try {
      write(dir, "src/zzz/latin1.ts", Buffer.from("// \xe9\noldPattern();\n", "latin1"));
      const before = treeState(dir);
      const r = ps(shell, script, dir);
      assert.notEqual(r.status, 0, shell);
      assert.match(r.stderr + r.stdout, /latin1\.ts/, shell);
      assert.deepEqual(treeState(dir), before, shell);
    } finally {
      rm(dir);
    }
  }
});

test("r8 SKO-10: the PowerShell preview lists the same files as grep, bracketed folders included", { skip: NO_PS }, () => {
  const script = fence(raw(BATCH), "### Step 2", "powershell");
  const want = Object.keys(TREE).filter((k) => TREE[k] !== EXPECTED[k]).length;
  for (const shell of SHELLS) {
    const dir = tree();
    try {
      const r = ps(shell, `$n = @(${script.replace(/^#.*\n/gm, "")}).Count\n"matches=$n"`, dir);
      assert.match(r.stdout, new RegExp(`matches=${want}\\b`), `${shell}: ${r.stdout}${r.stderr}`);
    } finally {
      rm(dir);
    }
  }
});

test("r8 SKO-01/SKO-17: the sed batch keeps CRLF, leaves files without the pattern alone and honors the exclusion", { skip: NO_BASH }, () => {
  const lines = fence(raw(BATCH), "### Step 3", "bash").split("\n").filter((l) => l.startsWith("find src "));
  assert.equal(lines.length, 2, "the GNU command, then the BSD one of macOS");
  const command = lines[process.platform === "darwin" ? 1 : 0];
  const dir = tree();
  try {
    const untouched = path.join(dir, "src", "lib", "untouched.ts");
    const old = new Date("2020-01-01T00:00:00Z");
    fs.utimesSync(untouched, old, old);
    const r = bash(command, dir);
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(treeState(dir), EXPECTED);
    assert.equal(fs.statSync(untouched).mtimeMs, old.getTime(), "a file without the pattern was rewritten");

    const exclude = raw(BATCH).match(/`(! -name "[^"]+")`/);
    assert.ok(exclude, "no exclusion for find");
    for (const [rel, text] of Object.entries({ ...TREE, "src/lib/api.generated.ts": "oldPattern();\n" })) write(dir, rel, text);
    const e = bash(command.replace("-exec", `${exclude[1]} -exec`), dir);
    assert.equal(e.status, 0, e.stderr);
    assert.deepEqual(treeState(dir), { ...EXPECTED, "src/lib/api.generated.ts": "oldPattern();\n" });
  } finally {
    rm(dir);
  }
});

test("r8 SKO-05: the PowerShell script template fails when a native command fails", { skip: NO_PS }, () => {
  const template = fence(raw("powershell-windows/SKILL.md"), "## 11. Script Template", "powershell");
  const run = (code) => {
    const native = `& "${process.execPath}" -e "process.exit(${code})"`;
    const script = template.replace(/^( *)npm run build$/m, `$1${native}`);
    assert.notEqual(script, template, "the template shows no native command");
    return script;
  };
  for (const shell of SHELLS) {
    const dir = tmpProject("x");
    try {
      const bad = ps(shell, run(3), dir);
      assert.equal(bad.status, 1, shell);
      assert.doesNotMatch(bad.stdout, /\[OK\]/, shell);
      const good = ps(shell, run(0), dir);
      assert.equal(good.status, 0, `${shell}: ${good.stdout}${good.stderr}`);
      assert.match(good.stdout, /\[OK\] Done/, shell);
    } finally {
      rm(dir);
    }
  }
});

test("r8 SKO-04: discarding the stderr of a native command under Stop does not end a script that succeeded", { skip: NO_PS }, () => {
  const m = raw("powershell-windows/SKILL.md").match(/`(& \{ \$ErrorActionPreference = "Continue"; )git fetch( 2>\$null \})`/);
  assert.ok(m, "no recipe");
  for (const shell of SHELLS) {
    const dir = tmpProject("x");
    try {
      const native = `& "${process.execPath}" -e "console.error(1); process.exit(4)"`;
      const r = ps(shell, `$ErrorActionPreference = "Stop"\n${m[1]}${native}${m[2]}\n"code=$LASTEXITCODE pref=$ErrorActionPreference"\n`, dir);
      assert.match(r.stdout, /code=4 pref=Stop/, `${shell}: ${r.stdout}${r.stderr}`);
    } finally {
      rm(dir);
    }
  }
});

test("r8 SKO-26: the read loop keeps a last line without a newline", { skip: NO_BASH }, () => {
  const loop = fence(raw("bash-linux/SKILL.md"), "### Read file line by line", "bash");
  const dir = tmpProject("x");
  try {
    for (const text of ["a\n b\\t", "a\n b\\t\n"]) {
      write(dir, "file.txt", text);
      assert.equal(bash(loop, dir).stdout, "a\n b\\t\n");
    }
  } finally {
    rm(dir);
  }
});

test("r8 SKO-16: the simplified example makes the same calls in the same order for any iterable", () => {
  const js = fence(raw("simplify-code/SKILL.md"), "### 3. Deep Nesting", "javascript");
  const [before, after] = js.split("// ✅").map((part, i) => (i ? `// ${part}` : part));
  const calls = (code, data) => {
    const seen = [];
    const process = new Function("doSomething", `${code}\nreturn process`)((item, ...rest) => {
      seen.push([item.id, rest.length]);
      if (item.next) item.next.active = false;
    });
    process(data);
    return seen;
  };
  const items = () => {
    const second = { id: 2, active: true };
    return [{ id: 1, active: true, next: second }, second, { id: 3, active: false }, { id: 4, active: true }];
  };
  for (const make of [() => items(), () => new Set(items()), () => new Map(items().map((i) => [i.id, i])).values()]) {
    const expected = calls(before, { items: make() });
    assert.deepEqual(expected, [[1, 0], [4, 0]]);
    assert.deepEqual(calls(after, { items: make() }), expected);
  }
  for (const data of [null, undefined, {}, { items: null }]) assert.deepEqual(calls(after, data), []);
});

test("r8 SKO-13/SKO-28/SKO-25: the UTF-8 rows of the modernization table convert in the same direction", () => {
  const rows = raw("clean-code/references/modern-javascript.md").split("\n").filter((l) => l.startsWith("| "));
  const row = (legacy) => {
    const found = rows.filter((l) => l.split(" | ")[0].includes(legacy));
    assert.equal(found.length, 1, legacy);
    return found[0].split(" | ");
  };
  const s = "\u00c3\u00a7\u00c3\u00a3"; // the UTF-8 bytes of "çã", one character each
  const replacement = row("decodeURIComponent(escape(s))")[1].match(/`([^`]+)`/)[1];
  assert.equal(new Function("s", `return ${replacement}`)(s), decodeURIComponent(escape(s)));
  assert.throws(() => new Function("s", `return ${replacement}`)("\u00e9"));
  const encode = row("unescape(encodeURIComponent(s))")[1].match(/`([^`]+)`/)[1];
  assert.deepEqual([...new Function("s", `return ${encode}`)("çã")], [...unescape(encodeURIComponent("çã"))].map((c) => c.charCodeAt(0)));
  assert.match(row("String.fromCharCode(...bytes)")[2], /not UTF-8/);
  assert.match(row("copy[i] = v")[2], /RangeError/);
});

test("r8 SKO-06/SKO-15: a check runs a tool the project has, never one npx downloads, and a missing one is SKIPPED", () => {
  for (const skill of ["lint-and-validate", "testing-patterns", "webapp-testing", "tdd-workflow", "clean-code"]) {
    assert.doesNotMatch(raw(`${skill}/SKILL.md`), /npx (?!--no-install)(eslint|tsc|prettier|vitest|jest|playwright)\b/, skill);
  }
  const lint = flat("lint-and-validate/SKILL.md");
  assert.match(lint, /`npx --no-install tsc --noEmit`/);
  assert.match(lint, /only when the project has it \(`node_modules\/\.bin\/<tool>`/);
  assert.match(lint, /`SKIPPED \(<tool> not installed\)`/);
  assert.match(lint, /`SKIPPED \(not configured\)`[^.]*does not block/);
});

test("r8 SKO-07/SKO-08/SKO-18/SKO-19: the security references keep classical clients, opt-in preload and a priority per leaf", () => {
  const pq = raw("vulnerability-scanner/references/post-quantum.md");
  const groups = pq.match(/`ssl_ecdh_curve ([^;`]+);`/)[1].split(":");
  assert.deepEqual(groups, ["X25519MLKEM768", "X25519", "secp256r1", "secp384r1"]);
  const hsts = raw("vulnerability-scanner/references/browser-hardening.md").split("\n").find((l) => l.startsWith("| `Strict-Transport-Security`"));
  assert.doesNotMatch(hsts.split(" | ")[1], /preload/);
  const checklists = raw("vulnerability-scanner/references/checklists.md");
  const a01 = checklists.slice(checklists.indexOf("### A01"), checklists.indexOf("### A02"));
  assert.match(a01, /IDOR/);
  assert.match(a01, /SSRF/);
  const leaves = raw("vulnerability-scanner/SKILL.md").split("\n").filter((l) => /── CVSS/.test(l));
  assert.equal(leaves.length, 3);
  for (const l of leaves) assert.match(l, /→ (CRITICAL|HIGH|Schedule)/, l);
});

test("r8 SKO-14: an accepted post-quantum exception never hides a file from the other audits", () => {
  const pq = flat("vulnerability-scanner/references/post-quantum.md");
  const guard = pq.slice(pq.indexOf("**CI guard:**"), pq.indexOf("**Live-traffic detection:**"));
  assert.match(guard, /`--exclude <file>`/);
  assert.match(guard, /Never use `\.redevkit\/audit-ignore`/);
  assert.doesNotMatch(guard, /fixed or recorded as exceptions/);
});

test("r8 SKO-12: skillify writes the same Codex policy the kit writes for a user-only skill", () => {
  const md = raw("skillify/SKILL.md");
  const [[file, body]] = extraFiles("command", { name: "x", invocation: "user-only" });
  assert.ok(md.includes(file.replace("/x/", "/<name>/")), file);
  assert.ok(md.replace(/^ {2}/gm, "").includes(body.replace(/^ {2}/gm, "")), body);
});

test("r8 SKO-11: context-compression never promises that a summary frees the window", () => {
  const md = flat("context-compression/SKILL.md");
  assert.match(md, /nothing it writes removes what is already there/);
  assert.match(md, /suggest `\/compact`/);
  assert.doesNotMatch(md, /compress now|compress immediately/i);
});

test("r8 DOC-03: the MCP reference says which sessions load .mcp.json without asking", () => {
  const md = flat("mcp-builder/references/configure-mcp.md");
  assert.match(md, /In an interactive session, Claude Code asks for approval before using project-scoped servers/);
  assert.match(md, /`claude -p`, the Agent SDK and cloud sessions [^.]*load them without asking/);
  assert.match(md, /`disabledMcpjsonServers` or `--strict-mcp-config`/);
});

test("r8 FAS-02/FAS-13: who may create DESIGN.md, and when git bisect may change the checkout", () => {
  const spec = flat("design-spec/SKILL.md");
  assert.match(spec, /created by the DESIGN\.md gate of `\{\{CMD:redevkit-plan\}\}`, or by `\{\{CMD:redevkit-enhance\}\}` after its step 4 is approved/);
  assert.match(spec, /Outside those two [^.]*do not create it/);
  const debug = flat("systematic-debugging/SKILL.md");
  assert.match(debug, /`git bisect` changes the checkout: only with the user's consent and a clean working tree, ended with `git bisect reset`; never in `--auto`/);
  assert.match(raw("systematic-debugging/SKILL.md"), /^git bisect good <known-good-sha>\n[^`]*^git bisect reset\b/m);
});

const PYTHON = detectPython().python?.command.split(" ");

test("r8 SKO-29: the scanner findings dom-xss.md announces are the ones security_scan.py reports", { skip: PYTHON ? false : "no Python" }, () => {
  // name in the reference -> [file, raw use, the same use with a sanitizer]
  const HIGH = {
    dangerouslySetInnerHTML: ["a.jsx", "const a = <p dangerouslySetInnerHTML={{ __html: x }} />;", "const a = <p dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(x) }} />;"],
    "v-html": ["b.vue", '<template><p v-html="x"></p></template>', '<template><p v-html="purify.sanitize(x)"></p></template>'],
    "{@html}": ["c.svelte", "<p>{@html x}</p>", "<p>{@html sanitizeHtml(x)}</p>"],
  };
  const MEDIUM = Object.fromEntries(
    [[".innerHTML =", "el.innerHTML = X"], [".outerHTML =", "el.outerHTML = X"], ["insertAdjacentHTML()", 'el.insertAdjacentHTML("beforeend", X)'], ["setHTMLUnsafe()", "el.setHTMLUnsafe(X)"], ["parseHTMLUnsafe()", "Document.parseHTMLUnsafe(X)"], ["createContextualFragment()", "range.createContextualFragment(X)"], ["document.write()", "document.write(X)"], ["document.writeln()", "document.writeln(X)"]]
      .map(([name, code], i) => [name, [`m${i}.js`, `${code.replace("X", "x")};`, `${code.replace("X", "DOMPurify.sanitize(x)")};`]]),
  );
  const UNSEEN = {
    "script.src": ["u0.js", "script.src = x;"],
    "setTimeout()": ["u1.js", 'setTimeout("run(" + x + ")", 10);'],
    srcdoc: ["u2.js", "frame.srcdoc = x;"],
    ":innerHTML": ["u3.vue", '<template><p :innerHTML="x"></p></template>'],
    "script.textContent": ["u4.js", "script.textContent = x;"],
    'el["innerHTML"]': ["u5.js", 'el["innerHTML"] = x;'],
    "[innerHTML]": ["u6.ts", "const template = '<p [innerHTML]=\"x\"></p>';"],
    "set:html": ["u7.astro", "<p set:html={x} />"],
    "v-html": ["u8.js", "const template = '<p v-html=\"x\"></p>';"],
  };
  const severities = (column) => {
    const dir = tmpProject("x");
    try {
      for (const row of [HIGH, MEDIUM, UNSEEN].flatMap(Object.values)) if (row[column]) write(dir, `src/${row[0]}`, `${row[column]}\n`);
      const [command, args, options] = spawnArgs(which(PYTHON[0]), [...PYTHON.slice(1), "-B", path.join(KIT_ROOT, "audits", "security_scan.py"), dir, "--scan-type", "patterns", "--output", "json"]);
      const r = spawnSync(command, args, { encoding: "utf8", timeout: 60_000, ...options });
      const found = {};
      const visit = (o) => {
        if (!o || typeof o !== "object") return;
        if (o.severity && o.file) found[path.posix.basename(o.file.replaceAll("\\", "/"))] = o.severity;
        else Object.values(o).forEach(visit);
      };
      visit(JSON.parse(r.stdout));
      return found;
    } finally {
      rm(dir);
    }
  };
  const expect = (group, severity) => Object.fromEntries(Object.values(group).map((row) => [row[0], severity]));
  assert.deepEqual(severities(1), { ...expect(HIGH, "high"), ...expect(MEDIUM, "medium") });
  const kept = Object.fromEntries(Object.entries(MEDIUM).slice(3));
  assert.deepEqual(severities(2), expect(kept, "medium"), "a sanitizer call clears the high ones and the first three medium ones (SEG-3)");

  const md = flat("vulnerability-scanner/references/dom-xss.md");
  const text = md.slice(md.indexOf("## Known Scanner Findings"), md.indexOf("## States to Test"));
  const [medium, high, unseen] = [/reports every (.*?) as medium/, /as medium.*?\. (.*?) are high/, /does not see (.*?): review/].map((re) => (text.match(re) ?? ["", ""])[1]);
  const names = (part) => [...part.matchAll(/`([^`]+)`/g)].map((m) => m[1]).filter((n) => !/^\.(redevkit|vue|svelte)/.test(n)).sort();
  assert.deepEqual(names(medium), Object.keys(MEDIUM).sort());
  assert.deepEqual(names(high), Object.keys(HIGH).sort());
  assert.deepEqual(names(unseen), Object.keys(UNSEEN).sort());
});

test("r8 SKO-09/SKO-27: one definition of the code state and of the test execution", () => {
  assert.match(flat("testing-patterns/SKILL.md"), /`\{\{CMD:redevkit-test\}\}` step 5 records it \(`code_state\.py`, Tree fingerprint included\)/);
  const clean = flat("clean-code/SKILL.md");
  assert.match(clean, /`\{\{SKILL:lint-and-validate\}\}` › When Checks Run/);
  assert.doesNotMatch(clean, /otherwise the `tech\.md` test command/);
});
