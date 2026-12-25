// RELATORIO1, slice SKM: guards for the mobile-design and game-development references
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { ROOT } from "./helpers.js";

const SKILLS = path.join(ROOT, "kit", "skills");
const read = (...rel) => fs.readFileSync(path.join(SKILLS, ...rel), "utf8");
const mobile = (name) => read("mobile-design", "references", `${name}.md`);
const game = (name) => read("game-development", "references", `${name}.md`);
/** The text from a heading (its start is enough) to the next heading of the same or a higher level. */
const section = (text, heading) => {
  const start = text.indexOf(`\n${heading}`);
  assert.ok(start >= 0, heading);
  const level = heading.match(/^#+/)[0].length;
  const rest = text.slice(start + 1);
  const end = rest.slice(1).search(new RegExp(`\\n#{1,${level}} `));
  return end < 0 ? rest : rest.slice(0, end + 1);
};

/**
 * Runs the loadState() of the navigation example. Returns the state it restored and whether the
 * screen was released. `linking` is the object the example passes to its container.
 */
const coldStart = async ({ systemUrl = null, linking = {}, saved, fail = false }) => {
  const code = section(mobile("mobile-navigation"), "## 7.")
    .match(/const loadState = (async \(\) => \{[\s\S]*?\n {2}\});/);
  assert.ok(code, "loadState");
  const seen = { state: undefined, ready: false };
  const load = new Function("AsyncStorage", "Linking", "linking", "setInitialState", "setIsReady",
    `return ${code[1]}`)(
    { getItem: async () => { if (fail) throw new Error("storage"); return saved ?? null; } },
    { getInitialURL: async () => systemUrl },
    linking,
    (s) => { seen.state = s; },
    (r) => { seen.ready = r; });
  await load();
  return seen;
};
const SAVED = JSON.stringify({ routes: [{ name: "Old" }] });

test("r8 SKM-01: a link that opens the app wins over the saved navigation state", async () => {
  const opened = await coldStart({ systemUrl: "myapp://product/123", saved: SAVED });
  assert.deepEqual(opened, { state: undefined, ready: true });
});

test("r8 SKM-01: a notification URL from linking.getInitialURL wins too", async () => {
  const linking = { getInitialURL: async () => "myapp://chat/7" };
  assert.deepEqual(await coldStart({ linking, saved: SAVED }), { state: undefined, ready: true });
});

test("r8 SKM-01: without a link the saved state comes back, and bad state still opens the app", async () => {
  assert.deepEqual(await coldStart({ saved: SAVED }), { state: JSON.parse(SAVED), ready: true });
  const noNotification = { getInitialURL: async () => undefined };
  assert.deepEqual(await coldStart({ linking: noNotification, saved: SAVED }),
    { state: JSON.parse(SAVED), ready: true });
  assert.deepEqual(await coldStart({ saved: "{broken" }), { state: undefined, ready: true });
  assert.deepEqual(await coldStart({ fail: true }), { state: undefined, ready: true });
});

test("r8 SKM-02: the persistence section keeps Expo Router projects out of NavigationContainer", () => {
  const before = section(mobile("mobile-navigation"), "## 7.").split("```javascript")[0];
  assert.match(before, /Expo Router/);
  assert.match(before, /do not[^.]*NavigationContainer/i);
});

test("r8 SKM-03: Expo Go is offered only for learning", () => {
  for (const line of mobile("decision-trees").split("\n").filter((l) => l.includes("Expo Go"))) {
    assert.match(line, /learn/i, line);
  }
});

test("r8 SKM-04/SKM-15: getItemLayout examples accept what FlatList passes and are memoized", () => {
  for (const name of ["mobile-performance", "quick-reference"]) {
    const text = mobile(name);
    const typed = [...text.matchAll(/const getItemLayout = useCallback\(\s*\((\w+): ([^,]+), index: number\)/g)];
    assert.equal(typed.length, 1, name);
    // RN types the list as ArrayLike, possibly undefined (RN 0.88+) or null (RN 0.85)
    for (const part of [/ArrayLike<Item>/, /\bnull\b/, /\bundefined\b/]) assert.match(typed[0][2], part, name);
  }
  const list = mobile("quick-reference").match(/with all optimizations[\s\S]*?<FlatList([\s\S]*?)\/>/);
  assert.ok(list);
  assert.doesNotMatch(list[1], /=>/, "no inline function in the fully optimized list");
});

test("r8 SKM-05: no Flutter example sets the deprecated cacheExtent", () => {
  assert.doesNotMatch(mobile("mobile-performance"), /\bcacheExtent:/);
});

test("r8 SKM-07: the Android dialog never puts a destructive action in the dismiss slot", () => {
  const rules = section(mobile("platform-android"), "### Dialogs").split("\n").filter((l) => /destructive/i.test(l));
  assert.ok(rules.length);
  for (const line of rules) assert.doesNotMatch(line, /on (the )?left/i, line);
  assert.match(rules.join("\n"), /confirm/i);
});

test("r8 SKM-08: silent re-authentication is single-flight, retries once and survives a bad network", () => {
  const flow = section(mobile("mobile-backend"), "### Silent Re-authentication");
  assert.match(flow, /one refresh at a time/i);
  assert.match(flow, /retry[^\n]*once/i);
  assert.match(flow, /(network error|5xx)[^\n]*keep the session/i);
  assert.doesNotMatch(flow, /Failure → Force logout/);
});

test("r8 SKM-09: the request signature covers method, query and nonce, and replays are refused", () => {
  const signing = section(mobile("mobile-backend"), "### Request Signing");
  const input = signing.match(/HMAC\(([\s\S]*?), key\)/);
  assert.ok(input);
  for (const part of ["method", "query", "timestamp", "nonce", "body"]) assert.match(input[1], new RegExp(part), part);
  assert.match(signing, /X-Nonce/);
  assert.match(signing, /constant[- ]time/i);
  assert.match(signing, /nonce[^\n]*(seen|used|repeated)/i);
});

test("r8 SKM-10: only a forged attestation is refused; an unsupported device is not locked out", () => {
  const rule = section(mobile("mobile-backend"), "### Device Attestation");
  assert.doesNotMatch(rule, /Reject if attestation fails/);
  assert.match(rule, /reject[^\n]*(forged|invalid)/i);
  assert.match(rule, /(unsupported|outage)[\s\S]*lower trust/i);
});

test("r8 SKM-11: a world-scale rule in meters also gives the Unreal unit", () => {
  for (const name of ["vr-ar", "game-art"]) {
    const lines = game(name).split("\n");
    const at = lines.findIndex((l) => /1 unit = 1 m/.test(l));
    assert.ok(at >= 0, name);
    assert.match(lines.slice(at, at + 2).join(" "), /Unreal[^.]*1 cm|1 cm[^.]*Unreal/, name);
  }
});

test("r8 SKM-12: no frame rate below the 60 fps target is called acceptable", () => {
  const block = section(mobile("mobile-performance"), "### The 60fps Imperative");
  assert.doesNotMatch(block.split("\n").find((l) => l.includes("45-60 fps")), /acceptable|"Smooth"/);
});

test("r8 SKM-13: every screen transition target matches the timing guide", () => {
  const guide = mobile("mobile-performance").match(/\| Page transition \| \d+-(\d+)ms/)[1];
  assert.match(mobile("mobile-testing"), new RegExp(`\\*\\*Screen transition\\*\\* \\| ≤ ${guide}ms`));
  assert.match(section(mobile("mobile-navigation"), "### Custom Transitions"), new RegExp(`≤ ${guide}ms`));
});

test("r8 SKM-14/SKM-16: one framework tree, and it covers an existing React Native app", () => {
  const trees = fs.readdirSync(path.join(SKILLS, "mobile-design", "references"))
    .filter((f) => read("mobile-design", "references", f).includes("WHAT ARE YOU BUILDING?"));
  assert.deepEqual(trees, ["decision-trees.md"]);
  assert.match(mobile("decision-trees"), /Existing React Native app/);
});

test("r8 SKM-17: every drawer recommendation says where a new Android app goes instead", () => {
  const nav = mobile("mobile-navigation");
  const use = nav.slice(nav.indexOf("USE Drawer when"), nav.indexOf("AVOID Drawer when"));
  assert.match(use, /existing app/i);
  for (const [name, text] of [["navigation tree", section(nav, "## 1.")],
    ["decision tree", section(mobile("decision-trees"), "## 3.")]]) {
    const lines = text.split("\n");
    lines.forEach((l, i) => {
      if (/\bdrawer\b/i.test(l) && !/deprecating/.test(l)) {
        const rule = lines.slice(i, i + 2).join(" ");
        assert.match(rule, /existing apps/i, `${name}: ${l}`);
        assert.match(rule, /\brail\b/i, `${name}: ${l}`);
      }
    });
  }
});

test("r8 SKM-19: the optional worksheet is not a validation item", () => {
  const t = mobile("mobile-design-thinking");
  assert.match(t, /Optional Worksheet/);
  assert.doesNotMatch(t, /Did I fill the Mobile Design Commitment/);
  assert.doesNotMatch(t, /Process is Mandatory|DECOMPOSITION \(MANDATORY\)/);
});

test("r8 SKM-25: example status colors are readable as text in both themes", () => {
  const lum = (h) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);
  for (const role of ["Success", "Warning", "Info"]) {
    const row = mobile("mobile-color-system").match(new RegExp(`^\\| ${role} \\|.*$`, "m"))[0];
    const [light, dark] = row.match(/#[0-9A-F]{6}/g);
    assert.ok(dark, `${role}: a light and a dark example`);
    for (const bg of ["#FFFFFF", "#F5F5F5"]) assert.ok(ratio(light, bg) >= 4.5, `${role} ${light} on ${bg}`);
    for (const bg of ["#000000", "#121212", "#2C2C2C"]) assert.ok(ratio(dark, bg) >= 4.5, `${role} ${dark} on ${bg}`);
  }
});

test("r8 SKM-30: rendering follows the display refresh, not an unbounded loop", () => {
  const rule = read("game-development", "SKILL.md").match(/^- Rendering:.*(\n {2}.*)*/m)[0];
  assert.doesNotMatch(rule, /as fast as possible/i);
  assert.match(rule, /refresh/);
});

test("r8 SKM-33: the version check has one source for a forced update", () => {
  const versioning = section(mobile("mobile-backend"), "## 4.");
  assert.doesNotMatch(versioning, /"force_update"/);
  const order = ["client < minimum", "client < latest", "Otherwise"].map((s) => versioning.indexOf(s));
  assert.ok(order.every((n) => n > 0), "three branches");
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
});
