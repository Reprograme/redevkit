#!/usr/bin/env node
// Entry point. The guard compares real paths so it works through npm shims, symlinks and
// paths with spaces or accents (lesson from AG Kit H1). The path is resolved as node resolves it:
// `node bin/redevkit`, without the extension, runs this file too.
// An unsupported system or Node.js stops here (src/platform.js). So the CLI is imported only after that
// check, and this file keeps to syntax an old Node.js parses (no top-level await): a static import of
// src/cli.js would load it and its dependencies first, and fail there before the message.
import { realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { unsupportedReason } from "../src/platform.js";

const invokedDirectly = (() => {
  try {
    return import.meta.url === pathToFileURL(realpathSync(createRequire(import.meta.url).resolve(process.argv[1]))).href;
  } catch {
    return false;
  }
})();

const main = (argv) => import("../src/cli.js").then((cli) => cli.main(argv));

if (invokedDirectly) {
  const reason = unsupportedReason(process.platform, process.versions.node);
  if (reason) {
    process.stderr.write(`${reason}\n`);
    process.exitCode = 1;
  } else {
    // A command that never settles exits 13, as it did with a top-level await.
    let settled = false;
    process.on("exit", (code) => {
      if (!settled && code === 0) process.exitCode = 13;
    });
    main().then(() => {
      settled = true;
    });
  }
}

export { main };
