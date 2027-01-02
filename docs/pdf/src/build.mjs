// Gera os três guias. Uso: node docs/pdf/src/build.mjs [manual|agentes|leigos]   (ver ../README.md)
import { execFile, execFileSync } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { HERE, REPO, page } from "./lib.mjs";

const run = promisify(execFile), OUT = join(HERE, ".."), TMP = join(REPO, ".work", "pdf");
mkdirSync(TMP, { recursive: true });
const PY = process.env.PYTHON ?? "python";
const CHROME = process.env.CHROME ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(existsSync);
const font = join(TMP, "titulo.ttf");
if (!existsSync(font)) execFileSync(PY, [join(HERE, "finish.py"), "font", font], { stdio: "inherit" });

const DOCS = { manual: "RDKMANUAL", agentes: "RDKAGENTS", leigos: "RDK4DUMMIES" };
const pick = process.argv.slice(2).filter((a) => DOCS[a]);
await Promise.all((pick.length ? pick : Object.keys(DOCS)).map(async (d) => {
  const doc = (await import(`./${d}.mjs`)).default, html = join(TMP, `${d}.html`), raw = join(TMP, `${d}.pdf`), dom = join(TMP, `${d}.dom.html`);
  writeFileSync(html, page({ ...doc, font: pathToFileURL(font).href }));
  const chrome = (...a) => run(CHROME, ["--headless=new", "--disable-gpu", "--no-first-run", "--allow-file-access-from-files", "--virtual-time-budget=8000", ...a, pathToFileURL(html).href], { maxBuffer: 1 << 28 });
  const [{ stdout }] = await Promise.all([
    chrome(`--user-data-dir=${join(TMP, `a-${d}`)}`, "--dump-dom"),
    chrome(`--user-data-dir=${join(TMP, `b-${d}`)}`, "--no-pdf-header-footer", `--print-to-pdf=${raw}`),
  ]);
  writeFileSync(dom, stdout);
  const meta = join(TMP, `${d}.json`); writeFileSync(meta, JSON.stringify({ title: doc.title, subject: doc.subject, keywords: doc.keywords, report: JSON.parse(stdout.match(/id="report">(.*?)<\/script>/s)[1].replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&")) }));
  const r = await run(PY, [join(HERE, "finish.py"), "pdf", raw, meta, join(OUT, `${DOCS[d]}.pdf`)], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  process.stdout.write(r.stdout + r.stderr);
}));
