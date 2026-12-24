// `npm pack --dry-run` contains only the "files" allowlist and no Python bytecode (lesson H4).
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export const packFiles = () => {
  // Fixed command string, no user input: a shell is needed on Windows to resolve npm.cmd.
  const r = spawnSync("npm pack --dry-run --json --ignore-scripts", { cwd: root, encoding: "utf8", shell: true });
  if (r.status !== 0) throw new Error(`npm pack failed: ${r.stderr}`);
  // npm ≤ 11 prints an array of packages; npm ≥ 12 prints an object keyed by package name.
  const start = r.stdout.search(/^[[{]/m);
  const data = JSON.parse(r.stdout.slice(start < 0 ? 0 : start));
  const pkg = Array.isArray(data) ? data[0] : Object.values(data)[0];
  return pkg.files.map((f) => f.path.replace(/\\/g, "/"));
};

/** What the package may hold. Written here on purpose: read from package.json, it would accept any mistake made there. */
const ALLOW = ["bin", "src", "kit", "LICENSE", "NOTICE", "README.md", "README.pt-BR.md", "CHANGELOG.md", "package.json"];

export const checkPack = (files) => {
  const problems = [];
  for (const f of files) {
    if (!ALLOW.some((a) => f === a || f.startsWith(`${a}/`))) problems.push(`not in allowlist: ${f}`);
    if (/__pycache__|\.pyc$/.test(f)) problems.push(`python bytecode: ${f}`);
    if (/(^|\/)(desktop\.ini|thumbs\.db|\.ds_store)$/i.test(f)) problems.push(`junk file: ${f}`);
  }
  for (const must of ["bin/redevkit.js", "src/cli.js", "kit/context/AGENTS.block.md", "LICENSE", "NOTICE", "README.md"]) {
    if (!files.includes(must)) problems.push(`missing from package: ${must}`);
  }
  return problems;
};

/** Real paths: through a link or a junction, argv[1] keeps the path of the link and import.meta.url does not. */
const isMain = () => {
  try {
    return fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false; // no argv[1], or not a file (node -e)
  }
};

if (isMain()) {
  const files = packFiles();
  const problems = checkPack(files);
  console.log(`${files.length} files in package`);
  for (const p of problems) console.log(`ERROR ${p}`);
  process.exitCode = problems.length ? 1 : 0;
}
