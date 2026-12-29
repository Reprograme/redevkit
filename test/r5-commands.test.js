// Review 5, slice "commands": guards for the decisions applied to kit/commands and kit/context.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT, renderAll } from "../src/core/render.js";

const read = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8").replace(/\s+/g, " ");

test("r5 D-08: an enhance delta written without approval leaves Plan approved: no, also after a feature switch", () => {
  const enhance = read("commands/redevkit-enhance/SKILL.md");
  assert.match(enhance, /A delta written without that approval always leaves `- Plan approved: no` in `active\.md`: when the line holds a date/);
  assert.match(enhance, /then set `- Plan approved: no` until step 4: the date on that line belonged to the previous feature/);
  assert.match(enhance, /\| G2 \| Step 4, the approval of the change plan stands in for it \|/);
  assert.doesNotMatch(enhance, /or `\{\{CMD:redevkit-create\}\}`, which implements the approved tasks/);
});

test("r5 E9: the verify decides the convergence round once and converge uses it for every feature", () => {
  assert.match(read("commands/redevkit-verify/SKILL.md"), /Decide the convergence round once, before the first converge call/);
  assert.match(read("phases/redevkit-converge/SKILL.md"), /When the caller passes the round \(the verify decides it once per run, before its first call, and passes the same value for every feature in scope\), use that value/);
});

test("r5 D-09: verify G5 fires only when the failed verdict would go to the debug command", () => {
  assert.match(read("commands/redevkit-test/references/loops.md"), /and that verdict would hand off to the debug command, or when rounds without convergence reaches 3/);
});

test("r5 D-10: deploy --rollback is not blocked by the verified-code precondition", () => {
  assert.match(read("commands/redevkit-deploy/SKILL.md"), /`--rollback` skips this precondition: it restores an earlier artifact, not the current code/);
});

test("r5 G-04: an api project audits with --no-runtime", () => {
  assert.match(read("commands/redevkit-verify/references/execution.md"), /\| `api` \| `checklist\.py` \| `--no-runtime`/);
});

test("r5 X2 and D-11: new edits MEMORY.md in place; the static preview server is pinned", () => {
  const nw = read("commands/redevkit-new/SKILL.md");
  assert.doesNotMatch(nw, /regenerate/);
  assert.match(nw, /Never write it whole from memory/);
  const detection = read("commands/redevkit-preview/references/detection.md");
  assert.match(detection, /`npx serve@<version> \.`/);
  assert.doesNotMatch(detection, /npx (?:-y |--yes )?serve(?!@<version>)/);
});

test("r5 M49: the Claude Code Bash tool limit is not rendered for Codex", () => {
  const { perTarget } = renderAll({ targets: ["claude", "codex"], lang: "en" });
  assert.match(perTarget.claude.get(".claude/skills/redevkit-test/references/runner.md"), /Bash tool accepts up to 600000 ms/);
  assert.doesNotMatch(perTarget.codex.get(".agents/skills/redevkit-test/references/runner.md"), /Bash tool|600000/);
});

test("r5 follow-up: deploy templates allow n/a (rollback) in both languages; status defers the last entry to memanager", () => {
  for (const lang of ["en", "pt-BR"]) assert.match(read(`templates/${lang}/reports/deploy.md`), /OK \/ BLOCKED \/ OVERRIDDEN \/ n\/a \(rollback\)/, lang);
  assert.match(read("commands/redevkit-deploy/SKILL.md"), /The report's precondition status is `n\/a \(rollback\)`/);
  assert.match(read("commands/redevkit-status/SKILL.md"), /\| Last memory entry \| The date of the 📖 line, as `\{\{SKILL:redevkit-memanager\}\}` defines it/);
});

test("r5 follow-up: converge shares one Convergence section per verify run", () => {
  const c = read("phases/redevkit-converge/SKILL.md");
  assert.match(c, /The convergence round \(`first` or `later`\), when `\{\{CMD:redevkit-verify\}\}` passes it/);
  assert.match(c, /when an earlier call of the same verify run already appended that run's section, adding tasks at its end/);
  assert.match(c, /unless an earlier call of the same verify run already appended this run's section: then add the tasks at its end, with no new heading/);
});
