// Figuras em SVG. Largura 511 = largura útil da página em pt, para o texto sair no tamanho declarado.
import { K } from "./lib.mjs";

const f1 = (n) => +n.toFixed(1);
const W = 511;
const T = (x, y, s, { z = 9.5, c = "#1b2330", a = "start", b = 0, f = "" } = {}) =>
  `<text x="${f1(x)}" y="${f1(y)}" font-size="${z}" fill="${c}" text-anchor="${a}"${b ? ' font-weight="600"' : ""} font-family="${f === "t" ? "Titulo" : f === "m" ? "Consolas" : "Segoe UI"}">${String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;")}</text>`;
const lines = (x, y, arr, o = {}, lh = 12.5) => arr.map((s, i) => T(x, y + i * lh, s, o)).join("");
let uid = 0;
const svg = (h, inner, label, w = W) => `<svg viewBox="0 0 ${w} ${h}" overflow="visible" role="img" aria-label="${label}">${inner}</svg>`;
// Painel escuro com grade fina e uma luz principal
const stage = (h, lx = 180, ly = 90, r = 300) => { const i = ++uid; return `<defs><radialGradient id="st${i}" gradientUnits="userSpaceOnUse" cx="${lx}" cy="${ly}" r="${r}"><stop offset="0" stop-color="#1d4f9e" stop-opacity=".75"/><stop offset=".55" stop-color="#12315f" stop-opacity=".35"/><stop offset="1" stop-color="#0a1628" stop-opacity="0"/></radialGradient><pattern id="sg${i}" width="14" height="14" patternUnits="userSpaceOnUse"><path d="M14 0H0V14" fill="none" stroke="#23406a" stroke-width=".3"/></pattern></defs><rect width="${W}" height="${h}" rx="4" fill="#0a1628"/><rect width="${W}" height="${h}" rx="4" fill="url(#sg${i})"/><rect width="${W}" height="${h}" rx="4" fill="url(#st${i})"/>`; };

// ---------- projeção isométrica ----------
const mix = (a, b, t) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("");
const iso = (ox, oy, k = .36) => (x, y, z = 0) => [ox + (x - y) * .866, oy + (x + y) * k - z];
const poly = (pts, fill, extra = "") => `<polygon points="${pts.map(([x, y]) => `${f1(x)},${f1(y)}`).join(" ")}" fill="${fill}" ${extra}/>`;
// Caixa: topo claro, lado esquerdo médio, lado direito na sombra, fio de luz nas arestas da frente
const block = (P, x, y, z, w, d, h, c, { op = 1, edge = .55 } = {}) => {
  const a = P(x, y, z + h), b = P(x + w, y, z + h), e = P(x + w, y + d, z + h), g = P(x, y + d, z + h);
  const e0 = P(x + w, y + d, z), g0 = P(x, y + d, z), b0 = P(x + w, y, z), i = ++uid;
  return `<g opacity="${op}"><linearGradient id="bt${i}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${mix(c, "#ffffff", .3)}"/><stop offset="1" stop-color="${c}"/></linearGradient>`
    + poly([g, e, e0, g0], mix(c, "#06101f", .42)) + poly([e, b, b0, e0], mix(c, "#06101f", .66)) + poly([a, b, e, g], `url(#bt${i})`)
    + `<polyline points="${[g, e, b].map(([X, Y]) => `${f1(X)},${f1(Y)}`).join(" ")}" fill="none" stroke="#fff" stroke-opacity="${edge}" stroke-width=".5"/></g>`;
};
const NAVY = "#1c3a68", STEEL = "#5d7596", BLUE = "#2f74ea", CYAN = "#3a93e8", ORANGE = "#f07c12", GREEN = "#1fa56c", GRAY = "#8495ac";

// Grade de peças sobre uma placa
const tiles = (P, z, S, nx, ny, total, c, h, gap = .28) => {
  const m = S * .09, cw = (S - 2 * m) / nx, ch = (S - 2 * m) / ny; let o = "", n = 0;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (n++ < total) o += block(P, m + i * cw + cw * gap / 2, m + j * ch + ch * gap / 2, z, cw * (1 - gap), ch * (1 - gap), typeof h === "function" ? h(i, j, n - 1) : h, typeof c === "function" ? c(n - 1) : c);
  return o;
};
const LAYERS = [ // de baixo para cima
  ["Instalador (CLI)", "Copia, atualiza e remove o kit.", GRAY, (P, z, S) => block(P, S * .2, S * .2, z, S * .6, S * .6, S * .05, "#33486a") + block(P, S * .32, S * .32, z + S * .05, S * .36, S * .36, S * .05, GRAY)],
  [`${K.commands.length} comandos`, "O que você chama na conversa.", BLUE, (P, z, S) => tiles(P, z, S, 4, 3, 12, BLUE, S * .05)],
  [`${K.phases.length} fases internas`, "Etapas que os comandos repetem.", CYAN, (P, z, S) => tiles(P, z, S, 6, 3, 18, CYAN, S * .035)],
  [`${Object.keys(K.personas).length} agentes e ${K.skills.length} skills`, "Quem executa e o que consulta.", "#6fb1ff", (P, z, S) => tiles(P, z, S, 5, 4, 19, "#5a9cf0", (i, j) => S * (.05 + ((i * 7 + j * 5) % 4) * .022), .42)],
  ["Memória e artefatos", "O que fica gravado no projeto.", GREEN, (P, z, S) => [0, 1, 2, 3].map((i) => block(P, S * (.14 + i * .045), S * (.14 + i * .045), z + i * S * .035, S * .6, S * .6, S * .018, i === 3 ? GREEN : mix(GREEN, "#ffffff", .25 - i * .05))).join("")],
  ["7 pontos de decisão", "Onde tudo para e espera você.", ORANGE, (P, z, S) => tiles(P, z, S, 4, 2, 7, ORANGE, S * .1, .5)],
];
const stack = (ox, oy, S, step, { k = .36, guide = true } = {}) => {
  const P = iso(ox, oy, k), i = ++uid; let o = `<defs><radialGradient id="sh${i}"><stop offset="0" stop-color="#4c93ff" stop-opacity=".5"/><stop offset="1" stop-color="#4c93ff" stop-opacity="0"/></radialGradient></defs>`;
  const c = P(S / 2, S / 2, 0); o += `<ellipse cx="${f1(c[0])}" cy="${f1(c[1] + S * .1)}" rx="${f1(S * 1.15)}" ry="${f1(S * .5)}" fill="url(#sh${i})"/>`;
  const top = (LAYERS.length - 1) * step, pos = [];
  if (guide) o += [[0, 0]].map(([x, y]) => { const a = P(x, y, 0), b = P(x, y, top); return `<path d="M${a.map(f1)}L${b.map(f1)}" stroke="#7fb0ff" stroke-width=".5" stroke-dasharray="2 3"/>`; }).join("");
  LAYERS.forEach(([, , col, draw], n) => {
    const z = n * step;
    o += block(P, 0, 0, z - S * .045, S, S, S * .045, NAVY, { op: .94 }) + draw(P, z, S);
    if (guide && n < LAYERS.length - 1) o += [[S, 0], [0, S], [S, S]].map(([x, y]) => { const a = P(x, y, z), b = P(x, y, z + step - S * .045); return `<path d="M${a.map(f1)}L${b.map(f1)}" stroke="#7fb0ff" stroke-width=".5" stroke-dasharray="2 3"/>`; }).join("");
    pos.push([P(S, 0, z), col]);
  });
  return { o, pos };
};

export const explodida = () => {
  const H = 326, { o, pos } = stack(158, 232, 118, 41);
  return svg(H, stage(H, 158, 165, 290) + o + pos.map(([[x, y], c], n) => {
    const ty = y - 1, [t, d] = LAYERS[n];
    return `<path d="M${f1(x + 3)} ${f1(ty)}H322" stroke="${mix(c, "#ffffff", .25)}" stroke-width=".7"/><circle cx="${f1(x + 3)}" cy="${f1(ty)}" r="2" fill="${mix(c, "#ffffff", .25)}"/>` + T(329, ty - 1, t, { z: 12, c: "#fff", f: "t" }) + T(329, ty + 12, d, { c: "#c9d8ee" });
  }).join(""), "Vista explodida do kit em seis camadas: instalador, comandos, fases internas, agentes e skills, memória e artefatos, pontos de decisão");
};
export const capaManual = () => `<ellipse cx="400" cy="470" rx="420" ry="360" fill="url(#lcv)"/>` + stack(405, 606, 186, 64, { k: .36 }).o;

// ---------- painel 3D de contagens ----------
export const painel = () => {
  const H = 212, s = 2.5, data = [["Comandos", K.commands.length, BLUE], ["Fases internas", K.phases.length, CYAN], ["Agentes", Object.keys(K.personas).length, GREEN], ["Skills", K.skills.length, ORANGE]];
  let o = stage(H, 255, 60, 330), top = "";
  data.forEach(([l, v, c], i) => {
    const P = iso(78 + i * 118, 124, .34);
    o += block(P, -15, -15, -6, 78, 78, 6, NAVY) + block(P, 0, 0, 0, 48, 48, v * s, c);
    const q = P(24, 24, v * s); top += T(q[0], q[1] + 7, v, { z: 19, c: "#0a1628", a: "middle", f: "t" }) + T(q[0], 198, l, { z: 12, c: "#fff", a: "middle", f: "t" });
  });
  return svg(H, o + top, "Contagens do kit: 12 comandos, 18 fases internas, 19 agentes e 39 skills");
};

// ---------- terreno em curvas de nível ----------
const field = (peaks) => (x, y) => peaks.reduce((s, [px, py, r, h]) => s + h * Math.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * r * r)), 0);
const contour = (F, w, h, lv, st, proj) => {
  let d = ""; const at = (a, b, va, vb) => a + (b - a) * (lv - va) / (vb - va);
  for (let y = 0; y < h; y += st) for (let x = 0; x < w; x += st) {
    const v = [F(x, y), F(x + st, y), F(x + st, y + st), F(x, y + st)], e = [];
    if ((v[0] > lv) !== (v[1] > lv)) e.push([at(x, x + st, v[0], v[1]), y]);
    if ((v[1] > lv) !== (v[2] > lv)) e.push([x + st, at(y, y + st, v[1], v[2])]);
    if ((v[2] > lv) !== (v[3] > lv)) e.push([at(x, x + st, v[3], v[2]), y + st]);
    if ((v[3] > lv) !== (v[0] > lv)) e.push([x, at(y, y + st, v[0], v[3])]);
    for (let i = 0; i + 1 < e.length; i += 2) { const a = proj(...e[i], lv), b = proj(...e[i + 1], lv); d += `M${f1(a[0])} ${f1(a[1])}L${f1(b[0])} ${f1(b[1])}`; }
  }
  return d;
};
const smooth = (pts) => pts.reduce((d, p, i) => { if (!i) return `M${p.map(f1)}`; const a = pts[i - 1], z = pts[i - 2] ?? a, n = pts[i + 1] ?? p; return d + `C${f1(a[0] + (p[0] - z[0]) / 6)} ${f1(a[1] + (p[1] - z[1]) / 6)} ${f1(p[0] - (n[0] - a[0]) / 6)} ${f1(p[1] - (n[1] - a[1]) / 6)} ${f1(p[0])} ${f1(p[1])}`; }, "");

export const mapa = () => {
  const H = 300, F = field([[90, 95, 52, 1], [215, 205, 50, 1.05], [330, 90, 50, 1.15], [440, 205, 46, 1.3], [500, 40, 50, .5], [30, 260, 50, .5]]), flat = (x, y) => [x, y];
  let o = stage(H, 330, 110, 320);
  for (let i = 1; i <= 15; i++) o += `<path d="${contour(F, 511, 300, i * .085, 7, flat)}" stroke="${mix("#2b5a9c", "#9cc9ff", i / 15)}" stroke-opacity="${f1(.35 + i * .03)}" stroke-width="${i % 5 ? .45 : .9}" fill="none"/>`;
  const st = [[90, 95], [215, 205], [330, 90], [440, 205]], way = smooth([[28, 48], [90, 95], [150, 158], [215, 205], [280, 150], [330, 90], [392, 140], [440, 205]]);
  o += `<path d="${way}" stroke="#0a1628" stroke-width="5" fill="none"/><path d="${way}" stroke="#ff9a3d" stroke-width="2" fill="none"/>`;
  const R = [["Descoberta", "new · brainstorm", "Regras e ideia avaliada", 104, 62], ["Construção", "plan · create · enhance", "Plano aprovado, código com testes", 92, 244], ["Qualidade", "test · debug · verify", "Prova do que funciona", 346, 52], ["Entrega", "deploy", "Só quando você manda", 372, 245]];
  R.forEach(([t, c, d, x, y], i) => { const w = [150, 196, 146, 128][i]; o += `<rect x="${x - 8}" y="${y - 15}" width="${w}" height="46" rx="2" fill="#0a1628" fill-opacity=".86"/>` + T(x, y, t, { z: 12, c: "#fff", f: "t" }) + T(x, y + 12.5, c, { z: 8, c: "#ffb877", f: "m" }) + T(x, y + 25, d, { z: 9.5, c: "#d5e3f7" }); });
  st.forEach(([x, y], i) => { o += `<circle cx="${x}" cy="${y}" r="10" fill="#ff9a3d" stroke="#0a1628" stroke-width="2"/>` + T(x, y + 4.2, i + 1, { z: 12, c: "#0a1628", a: "middle", f: "t" }); });
  return svg(H, o, "Mapa das quatro regiões do método: descoberta, construção, qualidade e entrega, ligadas por uma rota");
};
export const capaLeigos = () => {
  const F = field([[70, 60, 42, .75], [170, 170, 48, 1.1], [285, 80, 46, 1.35], [300, 260, 50, .9], [60, 260, 46, .7]]), P = iso(300, 420, .42), pr = (x, y, z) => P(x, y, z * 120);
  let o = `<ellipse cx="330" cy="610" rx="400" ry="260" fill="url(#lcv)"/><g transform="translate(-95 -215) scale(1.34)">`;
  for (let i = 1; i <= 24; i++) o += `<path d="${contour(F, 340, 320, i * .055, 6, pr)}" stroke="${mix("#245aa8", "#b9d8ff", i / 24)}" stroke-opacity="${f1(.4 + i * .022)}" stroke-width="${i % 4 ? .6 : 1.1}" fill="none"/>`;
  const pts = [[10, 300], [60, 260], [110, 215], [170, 170], [225, 120], [285, 80]].map(([x, y]) => pr(x, y, F(x, y) + .03));
  o += `<path d="${smooth(pts)}" stroke="#ff9a3d" stroke-opacity=".25" stroke-width="9" fill="none" stroke-linecap="round"/><path d="${smooth(pts)}" stroke="#ff9a3d" stroke-width="2.6" fill="none" stroke-linecap="round"/>`;
  return o + [0, 1, 3].map((i) => `<circle cx="${f1(pts[i][0])}" cy="${f1(pts[i][1])}" r="5.500" fill="#0a1628" stroke="#ff9a3d" stroke-width="2.2"/>`).join("") + `<circle cx="${f1(pts[5][0])}" cy="${f1(pts[5][1])}" r="8" fill="#2cc787" stroke="#fff" stroke-width="2"/></g>`;
};

// ---------- agentes ----------
export const GROUPS = [
  ["Coordenação e planejamento", "Decide o que fazer e em que ordem.", ORANGE, ["orchestrator", "product-owner", "project-planner", "explorer-agent", "code-archaeologist"]],
  ["Construção de produto", "Escreve o código de cada plataforma.", BLUE, ["frontend-specialist", "backend-specialist", "mobile-developer", "game-developer", "database-architect"]],
  ["Qualidade, testes e performance", "Prova que funciona e acelera.", GREEN, ["test-engineer", "qa-automation-engineer", "debugger", "performance-optimizer"]],
  ["Segurança", "Procura o que está exposto.", "#7a8fb0", ["security-auditor", "penetration-tester"]],
  ["Operação e comunicação", "Publica, divulga e documenta.", "#55b4e8", ["devops-engineer", "seo-specialist", "documentation-writer"]],
];
const cast = (P, S, lift) => { // 19 colunas em 5 fileiras, uma por grupo
  let o = block(P, -S * .25, -S * .25, -S * .12, S * 5.5, S * 5.5, S * .12, NAVY, { op: .95 }); const ends = [];
  GROUPS.forEach(([, , c, m], g) => { o += block(P, -S * .08, g * S * 1.02, 0, S * 5.16, S * .92, S * .06, mix(NAVY, c, .28)); m.forEach((_, i) => { o += block(P, i * S * 1.02 + S * .14, g * S * 1.02 + S * .14, S * .06, S * .62, S * .62, lift * (1 + ((i * 3 + g * 2) % 4) * .28), c); }); ends.push([P(S * 5.08, g * S * 1.02 + S * .46, S * .06), c]); });
  return { o, ends };
};
export const elenco = () => {
  const H = 268, { o, ends } = cast(iso(150, 84, .36), 29, 22), ys = [34, 84, 134, 184, 234];
  return svg(H, stage(H, 170, 110, 290) + o + ends.map(([[x, y], c], i) => `<path d="M${f1(x)} ${f1(y)}L${312} ${ys[i] - 4}H322" stroke="${mix(c, "#ffffff", .35)}" stroke-width=".7" fill="none"/><circle cx="${f1(x)}" cy="${f1(y)}" r="2" fill="${mix(c, "#ffffff", .35)}"/>` + T(328, ys[i], GROUPS[i][0], { z: 12, c: "#fff", f: "t" }) + T(328, ys[i] + 13, `${GROUPS[i][3].length} agentes. ${GROUPS[i][1]}`, { c: "#c9d8ee", z: 8 })).join(""), "Os 19 agentes em cinco grupos de trabalho");
};
export const capaAgentes = () => `<ellipse cx="360" cy="560" rx="430" ry="330" fill="url(#lcv)"/>` + cast(iso(300, 430, .4), 60, 50).o;

// ---------- diagramas claros ----------
const node = (x, y, w, h, t, d, c = "#10233f", fg = "#fff", dc = "#c9d8ee", o = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="3" fill="${c}" ${o}/>` + T(x + w / 2, y + (d ? 15 : h / 2 + 3.5), t, { c: fg, a: "middle", b: 1 }) + (d ? lines(x + w / 2, y + 27, d, { z: 8, c: dc, a: "middle" }, 10.5) : "");
const head = (id, c) => `<marker id="${id}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6.500" markerHeight="6.500" orient="auto"><path d="M0 0L8 4L0 8Z" fill="${c}"/></marker>`;
const defs = () => { const i = ++uid; return [`<defs>${head(`a${i}`, "#1b5bd7")}${head(`r${i}`, "#b91c2b")}${head(`o${i}`, "#a84a04")}${head(`k${i}`, "#4a5566")}</defs>`, (d, k = "a", dash = 0) => `<path d="${d}" fill="none" stroke="${{ a: "#1b5bd7", r: "#b91c2b", o: "#a84a04", k: "#4a5566" }[k]}" stroke-width="1.1" ${dash ? 'stroke-dasharray="3 2.500"' : ""} marker-end="url(#${k}${i})"/>`]; };
const gate = (x, y, t, red) => `<path d="M${x} ${y - 10}L${x + 12} ${y}L${x} ${y + 10}L${x - 12} ${y}Z" fill="${red ? "#b91c2b" : "#ffb066"}"/>` + T(x, y + 3, t, { z: 8, c: red ? "#fff" : "#1b2330", a: "middle", b: 1 });
const RED = ["#fcecee", "#8f1420", "#8f1420", 'stroke="#b91c2b" stroke-width=".8"'], PALE = ["#eaf0f8", "#16305a", "#4a5566"];

export const pipeline = () => {
  const [d, a] = defs(); let o = d;
  o += node(0, 44, 60, 42, "new", ["memória", "e regras"]) + node(92, 44, 66, 42, "plan", ["spec, plano", "e tarefas"], "#1b5bd7", "#fff", "#e6eefb") + node(206, 44, 62, 42, "create", ["feature", "nova"]) + node(300, 44, 62, 42, "test", ["só a spec", "ativa"], "#1b5bd7", "#fff", "#e6eefb") + node(394, 44, 62, 42, "verify", ["o projeto", "inteiro"], "#1b5bd7", "#fff", "#e6eefb");
  o += a("M60 65H90") + a("M158 65H204") + gate(181, 65, "G2") + a("M268 65H298") + a("M362 65H392") + T(377, 59, "PASS", { z: 8, c: "#0c7a4d", a: "middle", b: 1 });
  o += node(40, 0, 74, 24, "brainstorm", null, ...PALE) + a("M30 42V12H38", "k", 1) + a("M114 12H125V42", "k", 1) + T(122, 9, "ideia vaga", { z: 8, c: "#4a5566" });
  o += node(206, 134, 62, 42, "enhance", ["mudança no", "que existe"]) + a("M150 155H204") + gate(177, 155, "G2") + T(146, 158, "já existe", { z: 8, c: "#4a5566", a: "end" }) + a("M268 148H284V76H298") + a("M215 134V110H125V88", "k", 1) + T(131, 106, "mudança grande", { z: 8, c: "#4a5566" });
  o += node(300, 134, 62, 42, "debug", ["causa e", "regressão"], ...PALE) + a("M322 86V132", "o") + a("M340 134V88", "o") + T(345, 113, "até 5×", { z: 8, c: "#a84a04" });
  o += node(394, 134, 62, 42, "debug", ["causa e", "regressão"], ...PALE) + a("M416 86V132", "o") + a("M434 134V88", "o") + T(439, 113, "até 3×", { z: 8, c: "#a84a04" });
  o += a("M425 44V26H237V42", "k", 1) + T(331, 22, "faltou construir", { z: 8, c: "#4a5566", a: "middle" });
  o += node(300, 212, 156, 34, "G5: limite de correções", ["a cadeia para e pergunta a você"], ...RED) + a("M331 176V210", "r", 1) + a("M425 176V210", "r", 1);
  o += node(0, 212, 268, 34, "converged+verified", ["único veredito que libera a publicação"], "#e9f6f0", "#0c5c3a", "#0c5c3a", 'stroke="#0c7a4d" stroke-width=".8"');
  o += `<path d="M456 65H492V194H134" fill="none" stroke="#0c7a4d" stroke-width="1.100"/><path d="M134 194V210" stroke="#0c7a4d" stroke-width="1.100"/><path d="M130.800 204.500L134 210.500L137.200 204.500Z" fill="#0c7a4d"/>`;
  o += a("M134 246V272") + gate(134, 284, "G6") + a("M146 284H204") + node(206, 268, 94, 34, "deploy", ["só você dispara"], "#ffb066", "#1b2330", "#1b2330");
  return svg(304, o, "Fluxo do método: new, plan, create ou enhance, test, verify e deploy, com os laços de correção e os pontos de decisão");
};
export const render = () => {
  const [d, a] = defs(); let o = d + node(0, 72, 112, 66, "kit/", ["comandos, fases, personas,", "skills, modelos", "e auditorias"]) + node(160, 72, 112, 66, "CLI redevkit", ["adapta ao agente, faz", "backup e guarda o", "manifesto"], "#1b5bd7", "#fff", "#e6eefb") + a("M112 105H158");
  [["Claude Code", [".claude/skills · .claude/agents", ".claude/settings.json · CLAUDE.md"]], ["OpenAI Codex", [".agents/skills · .codex/agents", ".codex/config.toml"]], ["Antigravity", [".agents/skills · .agents/agents", "sem arquivo de configuração"]], ["Para todos", ["AGENTS.md (bloco gerenciado)", ".redevkit/ (memória, modelos, auditorias)"]]].forEach(([t, l], i) => { const y = i * 54; o += `<rect x="322" y="${y}" width="189" height="48" rx="3" fill="#f3f6fa" stroke="#b7c3d4" stroke-width=".6"/>` + T(332, y + 15, t, { b: 1, c: "#16305a" }) + lines(332, y + 28, l, { z: 8, c: "#3a4556" }, 11) + a(`M272 105C296 105 296 ${y + 24} 320 ${y + 24}`); });
  return svg(212, o, "A CLI lê a pasta kit e grava os arquivos no formato do Claude Code, do Codex, do Antigravity e os comuns a todos");
};
export const ritmo = () => { // mesmas 6 tarefas, três ritmos
  const H = 166; let o = stage(H, 120, 60, 320);
  const rows = [["1 por vez", 1, ["Gasta o limite do plano", "mais devagar."]], ["até 3 (recomendado)", 3, ["O ritmo padrão do kit."]], ["até 6", 6, ["Termina antes, gasta", "mais rápido."]]];
  let y = 30; const u = 52;
  rows.forEach(([t, n, s]) => {
    const hh = n * 9 - 2; o += T(16, y + 7, t, { z: 12, c: "#fff", f: "t" }) + lines(16, y + 20, s, { z: 8, c: "#c9d8ee" }, 10.5);
    for (let i = 0; i < 6; i++) o += `<rect x="${176 + Math.floor(i / n) * u}" y="${y + (i % n) * 9}" width="${u - 4}" height="7" rx="1.500" fill="${["#4f93f5", "#3a7fe6", "#2f74ea", "#6fb1ff", "#5a9cf0", "#8cc0ff"][i]}"/>`;
    const e = 176 + Math.ceil(6 / n) * u - 4; o += `<path d="M${e + 4} ${y - 3}V${y + Math.max(hh, 7) + 3}" stroke="#ff9a3d" stroke-width="1.200"/>`; y += Math.max(hh, 12 + s.length * 10.5) + 8;
  });
  return svg(H, o + T(176, 16, "tempo →", { z: 8, c: "#a9bfdd" }) + T(495, 16, "6 tarefas em todos os casos", { z: 8, c: "#a9bfdd", a: "end" }), "As mesmas seis tarefas com um, até três ou até seis subagentes: muda o tempo, não o trabalho");
};
export const memoria = () => {
  const H = 232, cx = 255, cy = 116; let o = stage(H, 255, 116, 260);
  const S = [["constitution.md", "regras do projeto", 84, 34], ["project.md", "visão e escopo", 84, 98], ["system.md", "padrões e decisões", 84, 162], ["tech.md", "stack e comandos", 255, 200], ["active.md", "o que está em andamento", 426, 34], ["changelog.md", "histórico", 426, 98], ["user.md e topics/", "preferências e assuntos", 426, 162], ["MEMORY.md", "índice, lido primeiro", 255, 26]];
  S.forEach(([t, d, x, y]) => { o += `<path d="M${cx} ${cy}L${x} ${y}" stroke="#5f8fd6" stroke-width=".8"/>`; });
  const P = iso(cx, cy - 27, .36); o += `<ellipse cx="${cx}" cy="${cy}" rx="72" ry="40" fill="#0d1e38"/>` + [0, 1, 2, 3].map((i) => block(P, 0, 0, i * 8 - 8, 56, 56, 4, i === 3 ? GREEN : mix(GREEN, "#17335f", .7 - i * .18))).join("");
  S.forEach(([t, d, x, y], i) => { o += `<rect x="${x - 70}" y="${y - 18}" width="140" height="36" rx="3" fill="#10233f" stroke="${i === 7 ? "#ff9a3d" : "#3b66a3"}" stroke-width=".8"/>` + T(x, y - 3, t, { c: "#fff", a: "middle", b: 1 }) + T(x, y + 10, d, { z: 8, c: "#c9d8ee", a: "middle" }); });
  return svg(H, o, "A memória do projeto e seus arquivos, com MEMORY.md como índice");
};
export const quadrante = () => {
  const H = 264, x0 = 64, y0 = 18, w = 210, h = 102; let o = stage(H, 400, 70, 330);
  const q = [[1, 0, "Use o REDEVKIT", "O projeto vive e o erro custa caro.", "#0c7a4d"], [0, 0, "Faça um piloto", "Curto, mas um erro pesa.", "#1d4a8f"], [1, 1, "Use só parte", "Dura, mas o erro é barato.", "#1d4a8f"], [0, 1, "Peça direto à IA", "Descartável e sem risco.", "#33455f"]];
  q.forEach(([i, j, t, d, c]) => { const x = x0 + i * (w + 5), y = y0 + j * (h + 5); o += `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="3" fill="${c}"/>` + T(x + 14, y + 44, t, { z: 19, c: "#fff", f: "t" }) + T(x + 14, y + 63, d, { c: "#fff" }); });
  o += T(x0, 246, "vida curta", { c: "#c9d8ee" }) + T(x0 + 425, 246, "vida longa →", { c: "#c9d8ee", a: "end" }) + T(x0 + 212, 246, "Duração do projeto", { c: "#fff", a: "middle", b: 1 });
  o += `<g transform="rotate(-90 44 122)">${T(44, 122, "Custo do erro →", { c: "#fff", a: "middle", b: 1 })}</g>`;
  return svg(H, o, "Quadrante de decisão: duração do projeto por custo do erro");
};
export const trilha = () => { // 6 etapas para leigos
  const [d, a] = defs(), E = [["Ideia", "o que incomoda"], ["Spec", "o que construir"], ["Plano", "como construir"], ["Código", "teste antes"], ["Verificação", "prova do todo"], ["Publicação", "só você manda"]]; let o = d;
  E.forEach(([t, s], i) => { const x = i * 87; o += node(x, 14, 76, 44, t, [s], i === 4 ? "#0c7a4d" : i === 5 ? "#ffb066" : i === 3 ? "#1b5bd7" : "#10233f", i === 5 ? "#1b2330" : "#fff", i === 5 ? "#1b2330" : "#e6eefb"); if (i < 5) o += a(`M${x + 76} 36H${x + 86}`); });
  [["G1", 0, "regras"], ["G2", 2, "você aprova o plano"], ["G5", 4, "limite de correções"], ["G6", 5, "você publica"]].forEach(([g, i, t]) => { const x = i * 87 + 38; o += `<path d="M${x} 58V72" stroke="#a84a04" stroke-width=".8"/>` + gate(x, 82, g) + T(x, 103, t, { z: 8, c: "#4a5566", a: "middle" }); });
  return svg(108, o, "Caminho de uma funcionalidade, da ideia à publicação, com os pontos em que a IA para");
};
