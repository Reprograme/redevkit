#!/usr/bin/env node
// Builds e2e/RESULTS.md from the result.json of the given run directories.
// Usage: node e2e/summarize.mjs [--note <text>] <runDir> [<runDir> …]
// Pass the runs that failed too: a summary with only the approved ones misleads (DOC-03).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const dirs = process.argv.slice(2);
const ni = dirs.indexOf("--note");
const note = ni >= 0 ? dirs.splice(ni, 2)[1] : null;
if (!dirs.length || (ni >= 0 && !note?.trim())) {
  // B6: without run directories there is nothing to summarize; never overwrite RESULTS.md with "0 de 0".
  console.error("Usage: node e2e/summarize.mjs [--note <text>] <runDir> [<runDir> …]");
  process.exit(2);
}
const readJson = (file) => (fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : null);
const rows = [];
const details = [];
for (const dir of dirs) {
  // E2E-08: a summary may join runs of several rounds and kit versions, so each row says which one it
  // is: <round>/<folder of the run>. An older run has the start only in the name of its work folder
  // and the kit only in the log of its init.
  const run = path.resolve(dir).split(path.sep).slice(-2).join("/");
  const recorded = readJson(path.join(dir, "steps.json"));
  const steps = recorded?.steps ?? [];
  const minutes = Math.round(steps.reduce((s, x) => s + (x.seconds ?? 0), 0) / 60);
  const r = readJson(path.join(dir, "result.json"));
  const startMs = /-(\d{13})[\\/][^\\/]+$/.exec(recorded?.workDir ?? r?.workDir ?? "")?.[1];
  const started = r?.startedAt ?? recorded?.startedAt ?? (startMs ? new Date(Number(startMs)).toISOString() : null);
  const initLog = path.join(dir, "00-init.log");
  const kit = r?.kit ?? recorded?.kit ?? (fs.existsSync(initLog) ? /^REDEVKIT (\d\S*)/m.exec(fs.readFileSync(initLog, "utf8"))?.[1] : null);
  const origin = `${run} | ${kit ?? "—"} | ${started?.slice(0, 10) ?? "—"}`;
  if (!r) {
    // A session that ran and has no verdict is not one that never ran (E2E-04).
    rows.push(`| ${path.basename(dir)} | ${origin} | — | ${steps.length ? "no verdict" : "not run"} | ${steps.length ? `${minutes} min` : "—"} |`); // as many cells as the header (MD056)
    continue;
  }
  const passed = r.results.filter((x) => x.ok).length;
  rows.push(`| ${r.id} | ${origin} | ${passed}/${r.results.length} | ${r.verdict ?? (r.passed ? "PASS" : "FAIL")} | ${minutes} min |`);
  details.push(`### ${r.id} (${run})`, "", "| Check | Result | Detail |", "| --- | --- | --- |");
  // A URL in a detail (the preview's http://localhost:8000) goes in backticks: a bare URL is MD034.
  // B6: CR, LF or CRLF all end a Markdown line. B7: trailing ** . , : ; are not part of a URL.
  const cell = (text) =>
    String(text ?? "")
      .replace(/\|/g, "/")
      .replace(/\r\n|\r|\n/g, " ")
      .slice(0, 160)
      .replace(/(?<!`)\bhttps?:\/\/[^\s`)]+/g, (m) => {
        const url = m.replace(/[*.,:;]+$/, "");
        return `\`${url}\`${m.slice(url.length)}`;
      });
  for (const x of r.results) details.push(`| ${x.name} | ${x.ok === null ? "SKIPPED" : x.ok ? "PASS" : "FAIL"} | ${cell(x.detail)} |`);
  details.push("");
}
const allPass = rows.every((r) => r.includes("| PASS |"));
const out = [
  "# Resultados do E2E",
  "",
  `Gerado por \`e2e/summarize.mjs\` em ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC. Roteiro e checagens em [README.md](README.md).`,
  "",
  "| Run | Rodada | Kit | Início | Checagens | Veredito | Duração dos passos |",
  "| --- | --- | --- | --- | --- | --- | --- |",
  ...rows,
  "",
  `**Resultado:** ${rows.filter((r) => r.includes("| PASS |")).length} de ${rows.length} aprovados${allPass ? "." : " (ver detalhes)."}`,
  "",
  ...(note ? [note.trim(), ""] : []),
  "## Detalhes",
  "",
  ...details,
];
fs.writeFileSync(path.join(HERE, "RESULTS.md"), `${out.join("\n").replace(/\n+$/, "")}\n`);
console.log(out.slice(0, 12).join("\n"));
