// The language of init in any case: `pt-br` was refused, and a first install stopped with nothing written.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { cli, inTerminal, rm, tmpProject } from "./helpers.js";

const langOf = (dir) => JSON.parse(fs.readFileSync(path.join(dir, ".redevkit", "manifest.json"), "utf8")).lang;

/** Runs `check` in a new project folder, removed at the end. */
const inProject = (check) => {
  const dir = tmpProject();
  try {
    check(dir);
  } finally {
    rm(dir);
  }
};

for (const [typed, lang] of [["pt-br", "pt-BR"], ["PT-BR", "pt-BR"], ["EN", "en"], ["", "pt-BR"]]) {
  test(`init installs when "${typed}" is typed at the language question`, () => inProject((dir) => {
    const r = inTerminal(["init", "--target", "claude"], dir, `${typed}\n`);
    assert.equal(r.status, 0, r.stderr);
    assert.equal(langOf(dir), lang);
  }));
}

test("--lang takes any case, and the manifest keeps the name of the kit", () => inProject((dir) => {
  const r = cli(["init", "--yes", "--target", "claude", "--lang", "pt-br"], dir);
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /instalado \(claude, pt-BR\)/);
  assert.equal(langOf(dir), "pt-BR");
}));

test("a language the kit does not have is still refused, as it was typed, with nothing written", () => inProject((dir) => {
  for (const r of [cli(["init", "--yes", "--lang", "PT-pt"], dir), inTerminal(["init", "--target", "claude"], dir, "PT-pt\n")]) {
    assert.equal(r.status, 2);
    assert.match(r.stderr, /PT-pt/);
  }
  assert.deepEqual(fs.readdirSync(dir), []);
}));
