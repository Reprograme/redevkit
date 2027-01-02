// Componentes dos guias em PDF: texto com marcação leve -> HTML, e a paginação em A4.
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const HERE = dirname(fileURLToPath(import.meta.url));
export const REPO = join(HERE, "..", "..", "..");
const kit = (...p) => join(REPO, "kit", ...p);
const names = (dir) => readdirSync(kit(dir)).map((f) => f.replace(/\.md$/, "")).sort();

// Números e listas saem do próprio kit, para o guia não envelhecer em silêncio.
export const K = {
  version: JSON.parse(readFileSync(join(REPO, "package.json"), "utf8")).version,
  commands: names("commands"), phases: names("phases"), skills: names("skills"),
  personas: Object.fromEntries(names("personas").map((n) => {
    const head = readFileSync(kit("personas", `${n}.md`), "utf8").split(/^---$/m)[1];
    const list = (k) => head.match(new RegExp(`^${k}: *(.*)$`, "m"))[1].split(/, */);
    return [n, { tools: list("tools"), skills: list("skills") }];
  })),
};

export const logo = readFileSync(join(HERE, "logo.svg"), "utf8").trim();
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
// `código`, **negrito** e [texto](link).
export const md = (s) => String(s).split(/(`[^`]+`)/).map((x) => x.startsWith("`")
  ? `<code${x.length < 32 ? ' class="nb"' : ""}>${x.length < 32 ? esc(x.slice(1, -1)) : esc(x.slice(1, -1)).replace(/(?<!&lt;)([/_])/g, "$1<wbr>")}</code>`
  : esc(x).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>')).join("");

let ids = 0;
export const h2 = (t) => `<h2 id="s${++ids}" data-keep data-toc="2">${md(t)}</h2>`;
export const h3 = (t) => `<h3 data-keep>${md(t)}</h3>`;
export const p = (t) => `<p>${md(t)}</p>`;
export const ul = (items, cls = "") => `<ul class="${cls}">${items.map((i) => `<li>${md(i)}</li>`).join("")}</ul>`;
export const table = (head, rows, widths = []) => `<table data-split>${widths.length ? `<colgroup>${widths.map((w) => `<col style="width:${w}%">`).join("")}</colgroup>` : ""}<thead><tr>${head.map((c) => `<th scope="col">${md(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${md(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
export const note = (kind, title, text) => `<div class="note ${kind}"><div class="t">${md(title)}</div><p>${md(text)}</p></div>`;
const shell = (s) => esc(s).split("\n").map((l) => l
  .replace(/^(\$ )/, '<span class="p">$1</span>')
  .replace(/((?:^|\s)#(?!#).*)$/, '<span class="c">$1</span>')
  .replace(/^(WARN)/, '<span class="w">$1</span>').replace(/^(Nenhum erro\.|REDEVKIT .* instalado.*)$/, '<span class="g">$1</span>')).join("\n");
export const pre = (s) => `<pre>${shell(s)}</pre>`;
export const term = (title, s) => `<div class="term"><div class="cap">${md(title)}</div>${pre(s)}</div>`;
export const cols = (cls, ...c) => `<div class="cols ${cls}">${c.map((x) => `<div>${[x].flat().join("")}</div>`).join("")}</div>`;
export const box = (cls, ...c) => `<div class="box ${cls}">${c.join("")}</div>`;
export const fig = (svg, cap) => `<figure class="fig">${svg}<figcaption class="cap">${md(cap)}</figcaption></figure>`;
export const steps = (items) => `<div class="steps">${items.map(([cmd, t], i) => `<div class="step"><div class="n">${i + 1}</div><div>${cmd ? pre(cmd) : ""}<p>${md(t)}</p></div></div>`).join("")}</div>`;
export const next = (t) => `<div class="next"><div class="t">Próximo passo</div><p>${md(t)}</p></div>`;
export const close = (ex, em) => `<div class="close"><div class="ex"><h3>Exercício</h3><p>${md(ex)}</p></div><div class="em"><h3>Em uma frase</h3><p>${md(em)}</p></div></div>`;
export const cmd = (name, desc, dl, ex) => `<div class="cmd"><div><h3>${name}</h3><p>${md(desc)}</p></div><div><dl>${dl.map(([a, b]) => `<dt>${a}</dt><dd>${md(b)}</dd>`).join("")}</dl>${pre(ex)}</div></div>`;
export const brand = `<div class="brand">${logo}<span>Reprograme</span></div>`;

const grid = (w, h, id) => `<defs><pattern id="g${id}" width="18" height="18" patternUnits="userSpaceOnUse"><path d="M18 0H0V18" fill="none" stroke="#27466f" stroke-width=".35"/></pattern><radialGradient id="l${id}"><stop offset="0" stop-color="#2c6fe6" stop-opacity=".55"/><stop offset="1" stop-color="#0a1628" stop-opacity="0"/></radialGradient></defs><rect width="${w}" height="${h}" fill="url(#g${id})"/>`;
export const opener = (n, title, desc, small = false) => {
  const H = small ? 112 : 140;
  return `<header class="opener ${small ? "small" : ""}" id="c${n}" data-break data-chapter="${esc(title)}" data-n="${n}"><svg viewBox="0 0 595 ${H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${grid(595, H, `o${n}`)}<ellipse cx="520" cy="20" rx="260" ry="150" fill="url(#lo${n})"/></svg><div class="n" aria-hidden="true">${String(n).padStart(2, "0")}</div><div><h1 data-toc="1">${md(title)}</h1><p>${md(desc)}</p></div></header>`;
};
export const coverArt = (inner) => `<svg class="art" viewBox="0 0 595 842" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${grid(595, 842, "cv")}${inner}</svg>`;
export const cover = ({ art, title, sub, lead, meta }) => `<section class="page cover">${coverArt(art)}<div class="in">${brand}<h1>${title}</h1><div class="sub">${sub}</div><p class="lead">${md(lead)}</p><div class="meta">${meta.map(([a, b]) => `<div><span>${a}</span>${b}</div>`).join("")}</div></div></section>`;
export const back = (title, lines, code) => `<section class="page cover">${coverArt('<ellipse cx="300" cy="300" rx="420" ry="330" fill="url(#lcv)"/>')}<div class="in"><div style="margin-top:210pt">${brand}</div><p class="big" style="margin-top:26pt;max-width:400pt">${md(title)}</p><div style="margin-top:20pt;max-width:330pt">${pre(code)}</div><div class="meta">${lines.map(([a, b]) => `<div><span>${a}</span>${md(b)}</div>`).join("")}</div></div></section>`;
// Sumário: a paginação preenche a partir dos títulos (data-toc) e, se houver, dos blocos.
export const toc = (blocks) => `<nav class="toc" data-toc-here='${JSON.stringify(blocks ?? null)}' aria-label="Sumário"></nav>`;

function paginate() { // roda dentro do navegador
  const src = document.querySelector("main"), out = document.querySelector("#out"), D = window.DOC;
  const pages = []; let pg, body, where = "";
  const over = () => { const r = body.getBoundingClientRect(); let b = 0; for (const c of body.children) b = Math.max(b, c.getBoundingClientRect().bottom); return b > r.bottom + .5; };
  const open = () => {
    pg = document.createElement("section"); pg.className = "page"; body = document.createElement("div"); body.className = "pb"; pg.append(body); out.append(pg);
    pages.push({ pg, body }); pages.at(-1).where = where;
  };
  const chain = () => { const k = []; while (body.lastElementChild?.hasAttribute("data-keep")) { k.unshift(body.lastElementChild); body.lastElementChild.remove(); } return k; };
  for (const h of src.querySelectorAll(":scope > [data-keep]")) { // o parágrafo que apresenta figura ou tabela não fica para trás
    const q = h.nextElementSibling; if (q?.matches("p") && q.nextElementSibling?.matches("figure, table, .cols, .steps, .box")) q.setAttribute("data-keep", "");
  }
  for (const el of [...src.children]) {
    if (el.matches(".cover")) { out.append(el); pages.push({ pg: el }); body = null; continue; }
    if (el.dataset.chapter) where = `${D.unit} ${el.dataset.n} · ${el.dataset.chapter}`;
    if (!body || el.hasAttribute("data-break")) open();
    body.append(el);
    if (!over()) continue;
    if (el.hasAttribute("data-split")) { // tabela: leva as linhas que sobram, com o cabeçalho
      let t = el;
      for (;;) {
        const rows = [...t.tBodies[0].rows], rest = [];
        while (rows.length > 2 && over()) { const r = rows.pop(); r.remove(); rest.unshift(r); }
        if (over()) { rest.forEach((r) => t.tBodies[0].append(r)); t.remove(); const k = chain(); open(); body.append(...k, t); if (!over()) break; continue; }
        if (!rest.length) break;
        if (rest.length === 1 && rows.length > 3) { const r = rows.pop(); r.remove(); rest.unshift(r); }
        const n = t.cloneNode(true); n.tBodies[0].replaceChildren(...rest); open(); body.append(n); t = n;
        if (!over()) break;
      }
      continue;
    }
    el.remove(); const k = chain(); open(); body.append(...k, el);
  }
  const N = pages.length, rep = [];
  pages.forEach((q, i) => {
    q.pg.id = `p${i + 1}`;
    if (!q.body) return;
    const f = document.createElement("footer"); f.className = "foot";
    f.innerHTML = `${D.logo}<span>${D.foot}</span><span class="where"></span><span class="num">${i + 1} / ${N}</span>`;
    f.querySelector(".where").textContent = q.where; q.pg.append(f);
  });
  const at = (e) => pages.findIndex((q) => q.pg.contains(e)) + 1;
  const marks = [...out.querySelectorAll("[data-toc]")].map((e) => ({ l: +e.dataset.toc, t: e.textContent, id: (e.closest(".opener") ?? e).id, n: e.closest(".opener")?.dataset.n, pg: at(e) }));
  for (const nav of out.querySelectorAll("[data-toc-here]")) {
    const blocks = JSON.parse(nav.dataset.tocHere); let sec;
    for (const m of marks) {
      if (m.l === 1) {
        const b = blocks?.find((x) => x[1] === +m.n); if (b) { const d = document.createElement("div"); d.className = "blk"; d.textContent = b[0]; nav.append(d); }
        sec = document.createElement("section"); nav.append(sec); sec.innerHTML = `<a class="ch" href="#${m.id}"><b>${m.n}</b><span></span><span class="pg">${m.pg}</span></a>`;
      } else if (sec && !blocks) { sec.insertAdjacentHTML("beforeend", `<a class="it" href="#${m.id}"><span></span><span class="pg">${m.pg}</span></a>`); } else continue;
      sec.lastElementChild.querySelector("span").textContent = m.t;
    }
  }
  pages.forEach((q, i) => {
    if (!q.body) return; body = q.body; const r = body.getBoundingClientRect();
    const flow = [...body.children].filter((c) => !c.matches(".next,.close")), b = Math.max(...flow.map((c) => c.getBoundingClientRect().bottom));
    const wide = [...body.querySelectorAll("*")].filter((c) => !c.closest("svg") && c.getBoundingClientRect().right > r.right + 1 && !c.closest(".opener")).map((c) => c.tagName + ":" + c.textContent.slice(0, 40));
    rep.push({ page: i + 1, fill: Math.round(100 * (b - r.top) / r.height), pinned: !!body.querySelector(":scope > .next, :scope > .close"), over: over(), wide });
  });
  src.remove(); const s = document.createElement("script"); s.type = "application/json"; s.id = "report"; s.textContent = JSON.stringify({ rep, marks }); document.body.append(s);
}

export const page = ({ title, foot, unit, css = "", font, body }) => `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>${title}</title><style>${readFileSync(join(HERE, "base.css"), "utf8").replace("FONTE_TITULO", font)}${css}</style></head><body><main>${body.flat(9).join("\n")}</main><div id="out"></div><script>window.DOC=${JSON.stringify({ foot, unit, logo })};document.fonts.load("12px Titulo").then(()=>document.fonts.ready).then(${paginate});</script></body></html>`;
