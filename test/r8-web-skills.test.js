// Regression guards for the frontend architecture, performance and web skill findings of the 1.5.3
// audit (SKW-01..SKW-22).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, "skills", rel), "utf8").replace(/\r\n/g, "\n");
// Collapse line wraps so that a rule reads as one sentence wherever the file breaks it.
const read = (rel) => raw(rel).replace(/\s+/g, " ");
const blocks = (md, lang) => md.split("```" + lang + "\n").slice(1).map((b) => b.split("\n```")[0]);
/** The [selectors, declarations] of each rule of a flat CSS block. */
const rules = (css) =>
  [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => [m[1].trim(), m[2].trim()]);

test("SKW-01/02/12: a feature that reached Baseline is not labelled Limited", () => {
  const overlays = read("frontend-architecture/references/native-overlays.md");
  const newly = /Newly available: ([\s\S]*?) Limited, no Safari: ([\s\S]*?) Limited, Chromium only: ([\s\S]*?)Anchor positioning/.exec(overlays);
  assert.ok(newly, "the support list keeps its three groups");
  for (const feature of ["`closedby`", '`popover="hint"`']) {
    assert.ok(newly[1].includes(feature), `${feature} is Newly available`);
    assert.ok(!(newly[2] + newly[3]).includes(feature), `${feature} is not Limited`);
  }
  for (const feature of ['`hidden="until-found"`', "`moveBefore()`"]) assert.ok(newly[2].includes(feature), feature);
  assert.doesNotMatch(overlays, /`popover="hint"` are Limited|`position-try-fallbacks` as Limited/);

  assert.match(read("i18n-localization/references/dates-times-temporal.md"), /`Temporal` is Newly available/);
  const loading = read("performance-profiling/references/loading.md");
  assert.match(loading, /`blocking="render"` is Newly available/);
  assert.match(loading, /Speculation Rules [^.]*\. Limited \(no Firefox; Safari only prefetches\)/);
  assert.match(read("performance-profiling/references/heavy-compute.md"), /JSPI \(`-sJSPI`, Newly available\)/);
  const controls = read("frontend-architecture/references/form-controls.md");
  assert.match(controls, /`background-clip: border-area` is Newly available/);
  assert.match(controls, /typed `attr\(\)` is Newly available/);
  assert.match(read("frontend-architecture/references/native-widgets.md"), /`corner-shape: bevel` \(Limited, no Firefox\)/);
});

test("SKW-03: only an icon marked as directional is mirrored in RTL", () => {
  const css = blocks(raw("i18n-localization/SKILL.md"), "css").join("\n");
  const mirrored = rules(css).filter(([, body]) => /scaleX\(-1\)|scale: -1/.test(body));
  assert.equal(mirrored.length, 1);
  const [selector, body] = mirrored[0];
  assert.match(selector, /^\.icon-directional:dir\(rtl\)$/); // :dir() also respects a dir="ltr" island
  assert.doesNotMatch(body, /transform/); // the icon keeps its own transform
});

test("SKW-04: a calendar date is formatted in UTC, an instant in a real zone", () => {
  const md = read("i18n-localization/references/dates-times-temporal.md");
  assert.match(md, /calendar dates as `YYYY-MM-DD` strings and format them with `timeZone: "UTC"`, never the user's zone/);
  const show = (timeZone) => new Intl.DateTimeFormat("pt-BR", { timeZone }).format(new Date("2025-03-09"));
  assert.equal(show("UTC"), "09/03/2025");
  assert.equal(show("America/Sao_Paulo"), "08/03/2025"); // why the rule exists
});

test("SKW-05: the indeterminate dash never reaches a radio, whose dot shows only when checked", () => {
  const css = rules(blocks(raw("frontend-architecture/references/form-controls.md"), "css")[0]);
  const dash = css.filter(([selector]) => selector.includes(":indeterminate"));
  assert.ok(dash.length > 0);
  for (const [selector] of dash) assert.match(selector, /\[type="checkbox"\]/, selector);
  const dot = css.find(([selector]) => selector === '.check[type="radio"]::before');
  assert.ok(dot, "the radio mark has its own rule");
  assert.doesNotMatch(dot[1], /scale/); // it inherits scale: 0 until :checked
  assert.match(dot[1], /border: [\d.]+em solid currentColor/); // borders survive forced colors
});

test("SKW-06: the INP example sends the metric id, which the server groups by", () => {
  const md = raw("performance-profiling/references/field-measurement.md");
  const code = blocks(md, "js").find((b) => b.startsWith("// inp.js")).replace(/^import .*$/gm, "");
  const sent = [];
  const metric = {
    id: "v6-1", value: 250, navigationType: "navigate", navigationURL: "https://example.com/",
    attribution: { longAnimationFrameEntries: [], interactionTarget: "#a" },
  };
  new Function("onINP", "queueMetric", code)((report) => { report(metric); report({ ...metric, value: 300 }); }, (e) => sent.push(e));
  assert.deepEqual(sent.map((e) => [e.id, e.value]), [["v6-1", 250], ["v6-1", 300]]);
  assert.equal(sent[0].navigationType, "navigate");
  assert.equal(sent[0].navigationURL, "https://example.com/");
  assert.match(md.replace(/\s+/g, " "), /keeps only the last value per `id`/);
});

test("SKW-13: the context menu opens from the keyboard and waits for the pointer release", async () => {
  const js = blocks(raw("frontend-architecture/references/native-overlays.md"), "js").find((b) => b.includes('"contextmenu"'));
  assert.ok(js, "the recipe is code");
  const page = new EventTarget();
  const item = new EventTarget();
  const anchor = { style: {} };
  let opened = 0;
  const menu = { showPopover: ({ source }) => { assert.equal(source, anchor); opened += 1; } };
  new Function("addEventListener", "item", "anchor", "menu", js)(page.addEventListener.bind(page), item, anchor, menu);
  const fire = async (target, type, init = {}) => {
    const event = Object.assign(new Event(type, { cancelable: true }), init);
    target.dispatchEvent(event);
    await new Promise((resolve) => setTimeout(resolve, 5));
    return event;
  };

  const key = await fire(item, "contextmenu", { button: -1, buttons: 0, clientX: 10, clientY: 20 });
  assert.equal(opened, 1, "Menu key and Shift+F10 send contextmenu alone");
  assert.ok(key.defaultPrevented);
  assert.deepEqual(anchor.style, { left: "10px", top: "20px" });

  await fire(page, "pointerdown", { button: 2 }); // Windows: contextmenu after the release
  await fire(page, "pointerup", { button: 2 });
  await fire(item, "contextmenu", { button: 2 });
  assert.equal(opened, 2);

  await fire(page, "pointerdown", { button: 2 }); // macOS, Linux: contextmenu at the press
  await fire(item, "contextmenu", { button: 2 });
  assert.equal(opened, 2, "light dismiss would close it at the release");
  await fire(page, "pointerup", { button: 2 });
  assert.equal(opened, 3);

  await fire(page, "pointerdown", { button: 0, ctrlKey: true }); // Ctrl+click on Windows is a click
  await fire(page, "pointerup", { button: 0, ctrlKey: true });
  await fire(item, "pointerup", { button: 0, ctrlKey: true });
  assert.equal(opened, 3);
});

test("SKW-07/09: the DESIGN.md linter command works on Windows and its Tailwind export carries a warning", () => {
  const md = read("design-spec/SKILL.md");
  assert.match(md, /npx -p @google\/design\.md@<version> designmd lint DESIGN\.md/);
  assert.doesNotMatch(md, /npx @google\/design\.md/);
  assert.match(md, /empty output is not a passing lint/);
  assert.match(md, /`css-tailwind`[^.]*`@theme`/);
});

test("SKW-17: the DESIGN.md schema and section list include motion", () => {
  const md = raw("design-spec/SKILL.md");
  const yaml = blocks(md, "yaml")[0];
  assert.match(yaml, /^motion:\n {2}<token-name>:\n {4}duration: \d+ms\n/m);
  const tree = [...blocks(md, "text")[0].matchAll(/^## (.+)$/gm)].map((m) => m[1]);
  const table = [...md.matchAll(/^\| \d+ \| ([^|]+?) \|/gm)].map((m) => m[1]);
  assert.deepEqual(tree, table);
  assert.deepEqual(table.slice(5, 9), ["Shapes", "Motion & Micro-interaction", "Voice & Content Strategy", "Components"]);
});

test("SKW-15: the IME rule lives in one place, with its Safari and React cases", () => {
  assert.doesNotMatch(raw("i18n-localization/SKILL.md"), /isComposing/);
  assert.match(read("i18n-localization/SKILL.md"), /frontend-architecture\}\}\/references\/forms\.md` › Enter to submit with an IME/);
  const forms = raw("frontend-architecture/references/forms.md");
  assert.match(forms, /^## Enter to submit with an IME$/m);
  assert.match(forms, /event\.isComposing \|\| event\.keyCode === 229/);
});

test("SKW-22: the bundle budget is worded as bundle_analyzer.py compares it", () => {
  const audit = fs.readFileSync(path.join(KIT_ROOT, "audits", "bundle_analyzer.py"), "utf8");
  assert.match(audit, /kib >= file_fail_kib/);
  for (const skill of ["nextjs-react-expert", "performance-profiling"]) {
    const md = read(`${skill}/SKILL.md`);
    assert.match(md, /250 KiB or more[^.]*750 KiB or more[^.]*2048 KiB or more/, skill);
    assert.doesNotMatch(md, /(warn|fail) above \d+ KiB/, skill);
  }
});

test("SKW-10/16/18/19: retired products, unmaintained tools and v4 facts", () => {
  assert.doesNotMatch(raw("geo-fundamentals/SKILL.md"), /Custom GPT/);
  const perf = read("performance-profiling/SKILL.md");
  assert.doesNotMatch(perf, /clinic/i);
  assert.doesNotMatch(perf, /Lab tools \(Lighthouse\) cannot measure INP/);
  assert.match(perf, /Lighthouse navigation run[^.]* cannot measure INP/);
  const tailwind = raw("tailwind-patterns/SKILL.md");
  assert.match(tailwind, /`@tailwindcss\/postcss`/);
  assert.match(tailwind, /^\| `@apply` directive \|.*`@reference\b/m);
});

test("AUU-32: seo-fundamentals describes the H1 rule that seo_checker.py applies", () => {
  const rule = /no more than one H1 shown at a time/i;
  const audit = fs.readFileSync(path.join(KIT_ROOT, "audits", "seo_checker.py"), "utf8");
  assert.match(audit, rule);
  assert.match(audit, /if h1_count > 1:/); // a page without an H1 is not reported
  const md = read("seo-fundamentals/SKILL.md");
  assert.match(md, rule);
  assert.match(md, /does not report a page without an H1/);
  assert.doesNotMatch(md, /a single H1/);
});
