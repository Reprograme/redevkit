// Audit of 1.5.3 (RELATORIO1, section 10): guards for the SKF fixes in the frontend-design skill.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const ref = (name) => fs.readFileSync(path.join(KIT_ROOT, `skills/frontend-design/references/${name}.md`), "utf8");
const flat = (md) => md.replace(/\s*\n\s*/g, " ");
const blocks = (md, lang) => md.split("```" + lang + "\n").slice(1).map((b) => b.split("\n```")[0]);
const lineWith = (md, text) => {
  const lines = md.split("\n").filter((l) => l.includes(text));
  assert.equal(lines.length, 1, `exactly one line with "${text}"`);
  return lines[0];
};

function contrast(a, b) {
  const luminance = (hex) => {
    const [r, g, bl] = [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test("r8 SKF-01/16: the packages named are the ones that do the job", () => {
  const canvas = ref("html-in-canvas");
  assert.match(canvas, /`@zumer\/snapdom`/);
  assert.doesNotMatch(canvas, /`snapdom`/); // on npm: an unrelated state library
  const devicon = lineWith(ref("directives"), "**Alternative: devicon**");
  assert.match(devicon, /`devicon` npm package/);
  assert.doesNotMatch(devicon, /svgr/); // an SVG-to-React converter, no logos in it
});

test("r8 SKF-02: the texture size comes from getElementImageDefaultSize, not from ElementImage", () => {
  const row = lineWith(ref("html-in-canvas"), "| Texture size |");
  assert.match(row, /`canvas\.getElementImageDefaultSize\(el\)`: `\{ width, height \}`/);
  assert.doesNotMatch(row, /captureElementImage\(el\)`: `width`/);
});

test("r8 SKF-03: support labels match Firefox 154/162 and Safari 27.3", () => {
  const crossDocument = flat(ref("view-transitions").split("## Cross-Document Transitions")[1].split("\n- Name shared")[0]);
  assert.match(crossDocument, /Newly available/);
  assert.doesNotMatch(crossDocument, /Limited|no Firefox/);

  const type = ref("type-rendering");
  const textBox = flat(type.split("## Optical Alignment with text-box")[1].split("```css")[0]);
  assert.match(textBox, /Newly available/);
  assert.doesNotMatch(textBox, /no Firefox/);
  assert.doesNotMatch(type, /no `text-box`/);
  assert.match(type, /`text-decoration-inset` \(Newly available\)/);

  const effects = ref("effects-shapes");
  assert.match(effects, /`background-clip: border-area` \(Newly available\)/);
  assert.match(flat(effects), /Gradient interpolation spaces are Widely available/);

  const css = ref("modern-css");
  assert.match(css, /`@function` \(Limited, no Firefox\)/);
  assert.match(css, /`@supports at-rule\(@name\)` \(Newly available\)/);
});

test("r8 SKF-03: the default gradient example needs no support guard", () => {
  const [gradient] = blocks(ref("effects-shapes"), "css");
  assert.match(gradient, /linear-gradient\(to bottom in oklab,/);
  assert.doesNotMatch(gradient, /@supports|--in-oklab/);
});

test("r8 SKF-04: a recorded single mode declares one scheme and passes the pre-flight", () => {
  const box = lineWith(ref("preflight"), "**Dark mode**");
  assert.match(box, /single-mode/);
  assert.match(box, /only its scheme/);
  const motion = ref("motion-performance");
  assert.match(lineWith(motion, "**Both strategies, always:**"), /single-mode design .*declares only its scheme/);
  // One criterion for the exception, stated in 6.C and cited everywhere else.
  assert.doesNotMatch(motion, /unless the brand insists|unless the brief is print-emulating/);
  assert.match(flat(ref("color-theming")), /recorded single-mode design \(Section 6\.C/);
  assert.match(ref("style-minimalist"), /`color-scheme: light`/);
  assert.match(lineWith(ref("style-brutalist"), "**Color mode (Section 6.C):**"), /only its scheme/);
});

test("r8 SKF-05: the minimalist variant gives form controls a 3:1 border on every surface it names", () => {
  const md = ref("style-minimalist");
  assert.doesNotMatch(md, /every card, divider, and border/);
  const control = lineWith(md, "Form Control Borders").match(/#[0-9A-F]{6}/)[0];
  const surfaces = ["Canvas / Background", "Primary Surface"].flatMap(
    (label) => lineWith(md, label).split("(no pure")[0].match(/#[0-9A-F]{6}/g),
  );
  assert.equal(surfaces.length, 4);
  for (const s of surfaces) assert.ok(contrast(control, s) >= 3, `${control} on ${s}: ${contrast(control, s)}`);
});

test("r8 SKF-06: a clipped control keeps a focus ring that survives forced colors", () => {
  const rule = flat(ref("effects-shapes").split("## Border Shapes and Outlines")[1].split("\n## ")[0]);
  assert.doesNotMatch(rule, /show focus with color/);
  assert.match(rule, /:has\(> :focus-visible\) \{ outline:/);
  assert.match(rule, /negative `outline-offset`/);
});

test("r8 SKF-07: a failing update rejects to the caller only, with no unhandled rejection", () => {
  const helper = blocks(ref("view-transitions"), "js")[0];
  const script = `
    const seen = [];
    process.on("unhandledRejection", (e) => seen.push("unhandled " + e.message));
    globalThis.ViewTransition = class { get types() { return null; } };
    globalThis.document = {
      startViewTransition(update) { // as in browsers: three separate promises reject with the update's error
        const run = Promise.resolve().then(update);
        return { updateCallbackDone: run.then(() => {}), ready: run.then(() => {}), finished: run.then(() => {}) };
      },
    };
    ${helper}
    await swapView(() => { throw new Error("boom"); }, () => null).catch((e) => seen.push("caller " + e.message));
    await new Promise((r) => setTimeout(r, 50));
    console.log(JSON.stringify(seen));`;
  const run = spawnSync(process.execPath, ["--input-type=module", "-e", script], { encoding: "utf8" });
  assert.equal(run.status, 0, run.stderr);
  assert.deepEqual(JSON.parse(run.stdout), ["caller boom"]);
});

test("r8 SKF-08: the magnetic effect has a path without Motion", () => {
  const rule = lineWith(ref("motion-performance"), "**Magnetic Micro-physics:**");
  assert.doesNotMatch(rule, /EXCLUSIVELY/);
  assert.match(rule, /without it, custom properties written from the handler/);
});

test("r8 SKF-10: the horizontal pan is a named region, focusable when it scrolls natively", () => {
  const pan = blocks(ref("motion-performance"), "tsx")[1];
  assert.match(pan, /HorizontalPan\(\{ children, label \}: \{ children: React\.ReactNode; label: string \}\)/);
  assert.match(pan, /<section ref=\{wrap\} aria-label=\{label\}/);
  const reduce = pan.split('mm.add("(prefers-reduced-motion: reduce)"')[1];
  assert.match(reduce, /section\.tabIndex = 0;/);
  assert.match(reduce, /section\.removeAttribute\("tabindex"\)/);
});

test("r8 SKF-11: each style variant states what it overrides and what it never does", () => {
  for (const name of ["style-minimalist", "style-brutalist"]) {
    const rule = lineWith(ref(name), "**Precedence:**");
    assert.match(rule, /Section 9/, name);
    for (const kept of ["contrast", "reduced motion", "em-dash", "real data"]) assert.ok(rule.includes(kept), `${name}: ${kept}`);
  }
  assert.match(ref("ai-tells"), /style variant .*counts as that call/);
});

test("r8 SKF-12: a pre-flight box that cannot apply is N/A with a reason, never a guess", () => {
  const md = ref("preflight");
  assert.match(md, /N\/A with the reason/);
  assert.match(md.trimEnd().split("\n").at(-1), /N\/A/);
  for (const box of ["**Serif discipline**", "**Premium-consumer palette check**"]) {
    assert.match(lineWith(md, box), /when the brief or the caller names it/, box);
  }
  const directives = ref("directives");
  for (const rule of ["**If a serif is justified**", "**Palette-rotation rule:**"]) {
    assert.match(lineWith(directives, rule), /when you know/, rule);
  }
});

test("r8 SKF-13: one dash rule and one descender reserve in every file", () => {
  const tells = ref("ai-tells");
  assert.doesNotMatch(tells, /when used as a separator/);
  assert.match(lineWith(tells, "en-dash form too"), /anywhere visible/);
  const md = ref("preflight");
  assert.match(lineWith(md, "**ZERO em-dashes"), /en-dashes \(`–`\)/);
  assert.match(lineWith(md, "**Italic descender clearance**"), /`pb-1` or `mb-1`/);
});

test("r8 SKF-14: status dots, locale strips and version footers have one rule each", () => {
  const tells = ref("ai-tells").split("### 9.F")[1].split("### 9.G")[0];
  const bullets = tells.split("\n").filter((l) => l.startsWith("- "));
  const about = (re) => bullets.filter((l) => re.test(l.split(/[.:]/)[0])).length;
  assert.equal(about(/status dots/i), 1);
  assert.equal(about(/locale/i), 1);
  assert.equal(about(/version footers/i), 1);
  const md = ref("preflight");
  assert.match(lineWith(md, "**No locale"), /travel-focused brand.*physical venue/);
  assert.match(lineWith(md, "**No decorative dots**"), /one per page section/);
});

test("r8 SKF-15: the light-dark() default comes first, the media-query block only for an older policy", () => {
  const md = ref("color-theming");
  const [first, second] = blocks(md, "css");
  assert.match(first, /color-scheme: light dark;[\s\S]*--surface: light-dark\(/);
  assert.doesNotMatch(first, /@media|@supports/);
  assert.match(second, /@media \(prefers-color-scheme: dark\)[\s\S]*@supports \(color: light-dark/);
  const between = md.split(first)[1].split(second)[0];
  assert.match(flat(between), /recorded policy older than `light-dark\(\)`/);
});

test("r8 SKF-17: the oklch rule names the hue a neutral written in oklch() keeps", () => {
  const rule = flat(ref("color-theming").split("## Tints and Mixing")[1].split("```")[0]);
  assert.match(rule, /Never `in oklch` with neutrals/);
  assert.doesNotMatch(rule, /powerless hue to 0deg/);
  assert.match(rule, /written in `oklch\(\)` keeps its hue/);
});

test("r8 SKF-18/19/20, AUU-15: what the skill says about ux_audit.py matches the script", () => {
  const scroll = flat(ref("scroll-effects").split("- **Audit.**")[1].split("```")[0]);
  assert.doesNotMatch(scroll, /IntersectionObserver/); // it does not run on every frame: never flagged
  assert.match(scroll, /a scroll listener next to `scroll…progress`/);
  assert.match(flat(ref("responsive-layout")), /`height`, `min-height`, `block-size` or `min-block-size` of 10 to 23px/);
  assert.match(flat(ref("color-theming")), /hex values in `--color-\*`, `primary-\*` or `secondary-\*` names still gets the warning/);
});

test("r8 XCT-02: the skill says how an intended purple passes the audit, and the ban keeps its definition", () => {
  const skill = fs.readFileSync(path.join(KIT_ROOT, "skills/frontend-design/SKILL.md"), "utf8");
  const ban = flat(skill.split("### Purple Ban")[1].split("\n## ")[0]);
  assert.match(ban, /purple or violet as the primary color or the default accent/);
  assert.match(ban, /fails any strong purple: record an intended one \(a chart series\) with its hex color in `DESIGN\.md`/);
});
