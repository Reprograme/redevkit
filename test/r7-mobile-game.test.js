// Audit 1.5.2, slice mobile-game: guards for mobile-design and game-development text fixes
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const KIT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "kit", "skills");
const mobile = (name) => fs.readFileSync(path.join(KIT, "mobile-design", "references", `${name}.md`), "utf8");
const game = (name) => fs.readFileSync(path.join(KIT, "game-development", "references", `${name}.md`), "utf8");
const refs = fs.readdirSync(path.join(KIT, "mobile-design", "references")).map((f) => f.replace(/\.md$/, ""));

/** Every call of `name` in a text, up to its closing parenthesis. */
const calls = (text, name) =>
  [...text.matchAll(new RegExp(`\\b${name}(?:<\\w+>)?\\(`, "g"))].map((m) => {
    let depth = 1;
    let i = m.index + m[0].length;
    for (; depth && i < text.length; i++) depth += text[i] === "(" ? 1 : text[i] === ")" ? -1 : 0;
    return text.slice(m.index, i);
  });
/** The arguments of a call, without what is nested in them: a `child:` left there is the call's own. */
const ownArgs = (call) => {
  let text = call.slice(call.indexOf("(") + 1, -1);
  for (let prev = ""; prev !== text; ) [prev, text] = [text, text.replace(/\([^()]*\)|\{[^{}]*\}|\[[^[\]]*\]/g, "")];
  return text;
};

test("r7 SK1-24: every ValueListenableBuilder with a child places it in the builder", () => {
  const seen = [];
  for (const name of refs) {
    for (const call of calls(mobile(name), "ValueListenableBuilder").filter((c) => /\bchild:/.test(ownArgs(c)))) {
      assert.match(call, /child!/, `${name}: ${call}`);
      seen.push(name);
    }
  }
  assert.deepEqual([...new Set(seen)].sort(), ["mobile-performance", "quick-reference"]);
});

test("r7 SK1-25: the cached image example sets one cache dimension", () => {
  assert.match(calls(mobile("mobile-performance"), "CachedNetworkImage")[0], /^\s*memCacheWidth:/m);
  for (const name of refs) {
    for (const call of calls(mobile(name), "CachedNetworkImage")) {
      assert.ok(!(/^\s*memCacheWidth:/m.test(call) && /^\s*memCacheHeight:/m.test(call)), `${name}: ${call}`);
    }
  }
});

test("r7 SK1-26: no reference sends equally important destinations to a drawer", () => {
  const drawer = /5\+ destinations|All important → Drawer|More than 5 top-level destinations|6\+ → drawer|For 6\+, drawer/i;
  for (const name of refs) assert.doesNotMatch(mobile(name), drawer, name);
});

test("r7 SK1-34: predictive back is not tied to Android 14", () => {
  for (const name of refs) {
    for (const line of mobile(name).split("\n").filter((l) => /predictive back/i.test(l))) {
      assert.doesNotMatch(line, /Android 14\+/, `${name}: ${line}`);
    }
  }
});

test("r7 SK1-37: iOS system colors are named, never copied as hex", () => {
  const hex = /#(007AFF|0A84FF|34C759|30D158|FF3B30|FF453A|FF9500|FF9F0A|FFCC00|FFD60A|AF52DE|BF5AF2|FF2D55|FF375F|5AC8FA|64D2FF|5856D6|5E5CE6|30B0C7|40C8E0|00C7BE|63E6E2|32ADE6|A2845E|AC8E68|8E8E93)\b/i;
  for (const name of refs) assert.doesNotMatch(mobile(name), hex, name);
});

test("r7 SK1-41: the text color table keeps 4.5:1 for every readable role", () => {
  const lum = (h) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => {
    const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  };
  const table = mobile("mobile-color-system");
  for (const role of ["Primary", "Secondary", "Tertiary"]) {
    const row = table.match(new RegExp(`^\\| ${role} \\| (#[0-9A-F]{6})[^|]*\\| (#[0-9A-F]{6})`, "m"));
    assert.ok(row, role);
    for (const bg of ["#FFFFFF", "#F5F5F5"]) assert.ok(ratio(row[1], bg) >= 4.5, `${role} ${row[1]} on ${bg}`);
    for (const bg of ["#000000", "#121212", "#2C2C2C"]) assert.ok(ratio(row[2], bg) >= 4.5, `${role} ${row[2]} on ${bg}`);
  }
  assert.doesNotMatch(mobile("mobile-typography"), /^\| (Secondary|Tertiary|Disabled) text \| #/m);
});

test("r7 SK1-44: native touch targets are in pt/dp; px stays only for WCAG", () => {
  for (const line of mobile("touch-psychology").split("\n").filter((l) => /\d ?px/.test(l))) {
    assert.match(line, /WCAG|CSS px|24px circle|2\.5\.[58]/, line);
  }
});

test("r7 SK1-49: frame numbers stay last in the asset naming pattern", () => {
  const art = game("game-art");
  assert.match(art, /\[type\]_\[object\]_\[variant\]_\[state\]_\[frame\]\.\[ext\]/);
  assert.match(art, /spr_player_idle_01\.png/);
});
