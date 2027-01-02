// Review 7, slice other-skills: guards for recipes that lost data, skipped tests or hit the wrong target.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, "skills", rel), "utf8");

test("r7 SK3-01: a zero-downtime rename writes both columns before the backfill, and the backfill covers rows that differ", () => {
  const md = raw("database-design/references/migrations.md");
  const at = (s) => {
    const i = md.indexOf(s);
    assert.notEqual(i, -1, s);
    return i;
  };
  assert.ok(at("deploy code that writes both") < at("Backfill: copy old to new in every row where they differ"));
  assert.ok(at("Backfill: copy old to new") < at("deploy code that reads new"));
  assert.ok(at("deploy code that reads new") < at("drop old (destructive: gate G4)"));
  assert.match(md, /Add as nullable → deploy code that fills it → backfill the nulls → add NOT NULL/);
  assert.match(md, /backfill only when no instance of the previous code is running/);
});

test("r7 SK3-02/SK3-03: the port is freed by its listener only, and the test glob is quoted", () => {
  const bash = raw("bash-linux/SKILL.md");
  assert.match(bash, /`kill \$\(lsof -t -iTCP:3000 -sTCP:LISTEN\)`/);
  assert.doesNotMatch(bash, /lsof -t -i :/);
  const node = raw("nodejs-best-practices/SKILL.md");
  assert.match(node, /node --test "src\/\*\*\/\*\.test\.ts"/);
  assert.doesNotMatch(node, /node --test src\//);
});

test("r7 SK3-15: every step of the batch uses word boundaries and the same globs", () => {
  const md = raw("batch-operations/SKILL.md");
  const lines = md.split("\n");
  const greps = lines.filter((l) => l.startsWith("grep "));
  assert.equal(greps.length, 5);
  for (const l of greps) {
    assert.match(l, /^grep -r[lcn]w /, l);
    assert.match(l, /--include="\*\.ts" --include="\*\.tsx"/, l);
  }
  const seds = lines.filter((l) => l.startsWith("find src "));
  assert.equal(seds.length, 2); // GNU sed (Linux, Git Bash), then the BSD sed of macOS
  for (const l of seds) assert.match(l, /-name "\*\.ts" -o -name "\*\.tsx"/, l);
  assert.match(seds[0], /sed -i -b 's\/\\boldPattern\\b\/newPattern\/g'/);
  assert.match(seds[1], /sed -i '' 's\/\[\[:<:\]\]oldPattern\[\[:>:\]\]\/newPattern\/g'/);
  assert.equal(md.match(/\$_\.Extension -in '\.ts', '\.tsx'/g).length, 2);
});

test("r7 SK3-04/SK3-05: PowerShell reads JSON as UTF-8 and counts arrays with one falsy element", () => {
  const md = raw("powershell-windows/SKILL.md");
  assert.match(md, /`Get-Content "file\.json" -Raw -Encoding UTF8 \\\| ConvertFrom-Json`/);
  assert.match(md, /\$null -ne \$array -and @\(\$array\)\.Count -gt 0/);
});

test("r7 SK3-18: the MCP examples never store a literal key", () => {
  const md = raw("mcp-builder/references/configure-mcp.md");
  assert.match(md, /--env 'API_KEY=\$\{API_KEY\}'/);
  // JSON and TOML values, then the command line: a secret is always a reference to the environment.
  const name = "[A-Z0-9_]*(?:KEY|TOKEN|SECRET)[A-Z0-9_]*";
  assert.doesNotMatch(md, new RegExp(`["']?\\b${name}["']?\\s*[:=]\\s*["'](?!\\$)[^"']+["']`));
  assert.doesNotMatch(md, new RegExp(`--env\\s+["']?${name}=(?!\\$)`));
});
