// Review 5, slice app-refs: guards for nextjs-react-expert, app-builder and mobile-design fixes
// (RELATAGY A26, A27, A29, M33, M34, M35, M40, B13; RELATCLA I-57, I-70, J36).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { KIT_ROOT } from "../src/core/render.js";

const raw = (rel) => fs.readFileSync(path.join(KIT_ROOT, rel), "utf8");
const NEXT = "skills/nextjs-react-expert/references/";
const APP = "skills/app-builder/references/";

test("r5 A26: the after() example awaits the logging and states the Server Component limit", () => {
  const t = raw(NEXT + "3-server-server-side-performance.md");
  assert.match(t, /await logUserAction\(\{ sessionCookie, userAgent \}\)/);
  assert.match(t, /in a Server Component they throw/);
});

test("r5 A29: the parallel route handler cannot leak an unhandled rejection", () => {
  const t = raw(NEXT + "1-async-eliminating-waterfalls.md");
  assert.match(t, /configPromise\.catch\(\(\) => \{\}\)/);
  assert.match(t, /if \(!session\) return/);
});

test("r5 A27: getCookie splits at the first '=' and the cache is invalidated", () => {
  const t = raw(NEXT + "7-js-javascript-performance.md");
  assert.doesNotMatch(t, /c\.split\('='\)/);
  assert.match(t, /pair\.indexOf\('='\)/);
  assert.match(t, /addEventListener\('visibilitychange'[^`]*cookieCache = null/);
});

test("r5 M33: the updateTag example is a real Server Action", () => {
  const t = raw(NEXT + "9-cache-components.md");
  assert.match(t, /^'use server'/m);
  assert.doesNotMatch(t, /data: any/);
});

test("r5 M40/J36: no floating tags or unpinned code tools in these references", () => {
  for (const rel of [APP + "template-nextjs-saas.md", APP + "template-nextjs-fullstack.md",
    APP + "template-react-native-app.md", NEXT + "6-rendering-rendering-performance.md"]) {
    const t = raw(rel);
    assert.doesNotMatch(t, /(?:npm (?:i|install|add)|pnpm (?:i|add)|yarn add|bun add) [^\n`]*\b(?:next-auth|nativewind)@(?!<version>|\d)|npx (?:-y |--yes )?svgo(?!@)/, rel);
  }
});

test("r5 I-57: NativeWind v5 steps drop the v4 Babel preset", () => {
  const t = raw(APP + "template-react-native-app.md");
  assert.doesNotMatch(t, /"nativewind\/babel"|jsxImportSource: "nativewind"/);
  assert.match(t, /withNativewind/);
});

test("r5 B13: globals.css sits inside app/ in the SaaS tree", () => {
  assert.doesNotMatch(raw(APP + "template-nextjs-saas.md"), /└── app\/globals\.css/);
});

test("r5 M34/M35: mobile snippets are valid in their fences and recover from corrupt state", () => {
  const perf = raw("skills/mobile-design/references/mobile-performance.md");
  const js = perf.match(/```javascript\n\/\/ React Native Reanimated\n([\s\S]*?)```/);
  assert.ok(js, "Reanimated spring block");
  assert.doesNotMatch(js[1], /SpringDescription/);
  assert.doesNotMatch(perf, /^useNativeDriver: true$/m);
  assert.match(raw("skills/mobile-design/references/mobile-navigation.md"), /\} finally \{\n\s+setIsReady\(true\)/);
});

test("r5 I-70: no deprecated EncryptedSharedPreferences recommendation", () => {
  for (const rel of ["skills/mobile-design/SKILL.md", "skills/mobile-design/references/decision-trees.md"]) {
    for (const line of raw(rel).split("\n").filter((l) => l.includes("EncryptedSharedPreferences"))) {
      assert.match(line, /deprecated/, `${rel}: ${line}`);
    }
  }
});
