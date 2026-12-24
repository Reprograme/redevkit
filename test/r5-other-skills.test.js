// Review 5, slice other-skills: guards for knowledge-skill fixes (RELATAGY M36/M37, RELATCLA F1-13/F1-21/J36).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const fence = (text, lang) => {
  const m = text.match(new RegExp("```" + lang + "\\n([\\s\\S]*?)```"));
  assert.ok(m, `no ${lang} block`);
  return m[1];
};

test("r5 M37: the PowerShell batch rewrites only matching files, case-sensitive, UTF-8 without BOM", () => {
  const ps = fence(raw("skills/batch-operations/SKILL.md").split("### Step 3")[1], "powershell");
  assert.match(ps, /if \(\$text -cmatch '\\boldPattern\\b'\)/);
  assert.match(ps, /-creplace '\\boldPattern\\b', 'newPattern'/);
  assert.match(ps, /New-Object System\.Text\.UTF8Encoding \$false/);
  assert.match(ps, /\[IO\.File\]::WriteAllText\(/);
  const code = ps.split("\n").filter((l) => !l.trim().startsWith("#")).join("\n");
  assert.doesNotMatch(code, /Set-Content|\s-replace\s/);
});

test("r5 M36: the simplify-code example keeps the callback's arguments", () => {
  const js = fence(raw("skills/simplify-code/SKILL.md"), "javascript");
  assert.doesNotMatch(js, /\.forEach\(doSomething\)\s*$/m);
  assert.match(js.split("// ✅")[1], /\bdoSomething\(item\)/);
});

test("r5 F1-13/J36: optional tools in these skills install an exact version", () => {
  const files = [
    "skills/code-review-graph/SKILL.md",
    "skills/code-review-graph/references/installation.md",
    "skills/design-spec/SKILL.md",
    "skills/mcp-builder/references/configure-mcp.md",
    "skills/webapp-testing/SKILL.md",
  ];
  const unpinned = [
    /(pipx|pip) install code-review-graph(?!==<version>)/,
    /uvx code-review-graph(?!@<version>)/,
    /@upstash\/context7-mcp(?!@<version>)/,
    /npx @google\/design\.md(?!@<version>)/,
    /pip install playwright(?!==<version>)/,
    /some-mcp-package(?!@<version>)/,
    /npx -y <package>(?!@<version>)/,
  ];
  for (const rel of files) {
    const text = raw(rel).replace("An\n  unpinned `npx -y <package>`", "");
    for (const re of unpinned) assert.doesNotMatch(text, re, `${rel}: ${re}`);
  }
});
