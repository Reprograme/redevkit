#!/usr/bin/env node
// Entry point. The guard compares real paths so it works through npm shims, symlinks and
// paths with spaces or accents (lesson from AG Kit H1). The path is resolved as node resolves it:
// `node bin/redevkit`, without the extension, runs this file too.
import { realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { main } from "../src/cli.js";

const invokedDirectly = (() => {
  try {
    return import.meta.url === pathToFileURL(realpathSync(createRequire(import.meta.url).resolve(process.argv[1]))).href;
  } catch {
    return false;
  }
})();

if (invokedDirectly) await main();

export { main };
