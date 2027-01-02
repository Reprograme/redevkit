// The systems and the Node.js versions the CLI supports. package.json says the same in "engines" and
// "os" (test/r11-platform.test.js), but npm only warns about "engines" by default, so bin/redevkit.js
// asks here before it loads anything else. No import and no recent syntax in this file: it has to load
// where the rest of the CLI cannot.

export const NODE_MIN = 26;
/** As process.platform spells them: macOS, Linux and Windows. */
export const SYSTEMS = ["darwin", "linux", "win32"];

/**
 * Why the CLI cannot run on `platform` (process.platform) with Node.js `version`
 * (process.versions.node), or null when it can. In English and Portuguese: no manifest, which holds
 * the language, has been read yet.
 */
export function unsupportedReason(platform, version) {
  const lines = [];
  if (SYSTEMS.indexOf(platform) === -1) {
    lines.push(`redevkit: ${platform} is not supported, only Linux, macOS and Windows. Nothing was changed.`);
    lines.push(`redevkit: o ${platform} não é suportado, só Linux, macOS e Windows. Nada foi alterado.`);
  }
  if (Number.parseInt(version, 10) < NODE_MIN) {
    lines.push(`redevkit: Node.js ${NODE_MIN} or later is required, this is Node.js ${version}. Nothing was changed.`);
    lines.push(`redevkit: é preciso o Node.js ${NODE_MIN} ou mais novo, este é o Node.js ${version}. Nada foi alterado.`);
  }
  return lines.length ? lines.join("\n") : null;
}
