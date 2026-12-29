#!/usr/bin/env python3
"""Analyze built JavaScript/CSS asset sizes without external dependencies.

Only known build-output roots are scanned, and SKIP_DIRS (node_modules, ...)
is pruned by path segment inside them. Build output is what this audit
measures, so the shared defaults and .gitignore (which exclude dist/ and
build/) do not apply here; the user's patterns (.redevkit/audit-ignore and
--exclude) do. Code that only the server runs is not counted (see
_server_output and _node_entries). Without build output, or with build output
that holds no JavaScript or CSS asset, the audit is SKIPPED: build the project first.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
SKIP_DIRS = {"node_modules", ".git", ".agents", ".claude", ".codex", ".redevkit", ".venv", "venv", "__pycache__"}
# Client output of Next.js, Vite and others, Create React App, React Router/Remix, SvelteKit (adapter-static),
# Laravel Vite and Nuxt/Nitro.
# ``out/_next/static`` comes before ``.next/static``: a static export copies one into the other (see analyze).
BUILD_ROOTS = ("out/_next/static", ".next/static", "dist", "build/static", "build/assets", "build/client", "build/_app",
               "public/build", ".output/public")
SEVERITY = {"none": 99, "low": 1, "medium": 2, "high": 3, "critical": 4}


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def bundle_filter(root: Path, user_patterns: Sequence[str] = ()) -> PathFilter:
    """SKIP_DIRS + the user's patterns; never the shared defaults or .gitignore."""
    return PathFilter(root, extra_dirs=SKIP_DIRS, user_patterns=user_patterns, defaults=False, gitignore=False)


def iter_build_files(build_root: Path, path_filter: Optional[PathFilter] = None):
    """Walk one build root, pruning SKIP_DIRS by segment."""
    path_filter = path_filter if path_filter is not None else bundle_filter(build_root)
    yield from path_filter.walk(build_root)


def kib_limit(value: str) -> int:
    """A size limit in KiB: a whole number, 0 or more."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value}") from None
    if number < 0:
        raise argparse.ArgumentTypeError(f"a size limit cannot be negative: {value}")
    return number


def human_bytes(value: int) -> str:
    units = ("B", "KiB", "MiB", "GiB")
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


def _node_entries(root: Path) -> set[Path]:
    """The files that package.json gives to Node.js: the ``bin`` commands and ``node dist/server.js`` in a ``start`` script."""
    try:
        package = json.loads((root / "package.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return set()
    package = package if isinstance(package, dict) else {}
    commands, scripts = package.get("bin"), package.get("scripts")
    names = list(commands.values()) if isinstance(commands, dict) else [commands]
    for name, script in (scripts.items() if isinstance(scripts, dict) else ()):
        if name.split(":")[0] == "start" and isinstance(script, str):
            names += re.findall(r"(?<![\w./-])node(?:[ \t]+-[^\s]+)*[ \t]+[\"']?([^\s\"'-][^\s\"']*)", script)
    paths = [(root / name).resolve() for name in names if isinstance(name, str) and name.strip()]
    return {*paths, *(path.with_name(path.name + ".js") for path in paths if path.name)}  # "node dist/main" is dist/main.js


def _server_output(path: Path, build_root: Path) -> bool:
    """A file that browsers never load: below ``server/`` next to ``client/`` or ``browser/`` (Astro, Angular,
    Vite SSR), or below ``_worker.js/`` (Cloudflare)."""
    folder = build_root
    for name in path.relative_to(build_root).parts[:-1]:
        if name in ("client", "browser"):
            return False  # a "server" folder below it is part of what the browser loads
        if name == "_worker.js" or name == "server" and any((folder / other).is_dir() for other in ("client", "browser")):
            return True
        folder = folder / name
    return False


def analyze(root: Path, file_warn_kib: int, file_fail_kib: int, total_fail_kib: int,
            path_filter: Optional[PathFilter] = None) -> dict[str, Any]:
    path_filter = path_filter if path_filter is not None else bundle_filter(root)
    assets: list[dict[str, Any]] = []
    seen: set[Path] = set()
    exported: dict[str, tuple[int, str]] = {}  # out/_next/static: path below it -> (size, sha256)
    measured: list[str] = []
    node_entries = _node_entries(root)
    server_files = 0
    for relative in BUILD_ROOTS:
        build_root = root / relative
        if not build_root.is_dir():
            continue
        copies = 0
        counted = len(assets)
        for path in iter_build_files(build_root, path_filter):
            if path.suffix.lower() not in {".js", ".mjs", ".css"}:
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            if resolved in node_entries or _server_output(path, build_root):
                server_files += 1
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            below = path.relative_to(build_root).as_posix()
            digest: Optional[tuple[int, str]] = None
            if relative == "out/_next/static":
                digest = (len(data), hashlib.sha256(data).hexdigest())
                exported[below] = digest
            elif relative == ".next/static" and below in exported:
                if exported[below] == (len(data), hashlib.sha256(data).hexdigest()):
                    copies += 1  # ``output: 'export'`` copied it to out/; an old out/ does not hide the current build
                    continue
            assets.append({
                "file": path.relative_to(root).as_posix(),
                "type": path.suffix.lower().lstrip("."),
                "bytes": len(data),
                "gzip_bytes": len(gzip.compress(data, compresslevel=6)),
            })
        if len(assets) > counted or not copies:
            measured.append(relative)

    findings: list[dict[str, Any]] = []
    for asset in assets:
        kib = asset["bytes"] / 1024
        if kib >= file_fail_kib:
            findings.append({"severity": "high", "issue": "Oversized asset", "file": asset["file"], "size": human_bytes(asset["bytes"])})
        elif kib >= file_warn_kib:
            findings.append({"severity": "medium", "issue": "Large asset", "file": asset["file"], "size": human_bytes(asset["bytes"])})

    js_total = sum(a["bytes"] for a in assets if a["type"] in {"js", "mjs"})
    if js_total and js_total / 1024 >= total_fail_kib:  # no JavaScript asset: no JavaScript payload
        findings.append({"severity": "high", "issue": "Large total JavaScript payload", "file": "<all JS assets>", "size": human_bytes(js_total)})

    assets.sort(key=lambda item: item["bytes"], reverse=True)
    counts = {severity: sum(f["severity"] == severity for f in findings) for severity in ("critical", "high", "medium", "low")}
    return {
        "project": str(root),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "build_roots_checked": measured,
        "asset_count": len(assets),
        "server_files_not_counted": server_files,
        "totals": {
            "bytes": sum(a["bytes"] for a in assets),
            "gzip_bytes": sum(a["gzip_bytes"] for a in assets),
            "javascript_bytes": js_total,
            "css_bytes": sum(a["bytes"] for a in assets if a["type"] == "css"),
        },
        "largest_assets": assets[:30],
        "findings": findings,
        "summary": {"total": len(findings), **counts},
    }


def builds_elsewhere(root: Path, path_filter: PathFilter) -> list[str]:
    """The build output of the front ends below the root (``client/dist``), which this audit measures one at a time. A
    ``dist`` without a page or an ``assets`` folder is the one of a library or of a server."""
    found = []
    for folder in (path.parent for path in path_filter.walk(root) if path.name == "package.json"):
        rel = folder.relative_to(root).as_posix()
        if folder != root:
            found += [f"{rel}/{relative}" for relative in BUILD_ROOTS if (folder / relative).is_dir() and (
                relative != "dist" or (folder / "dist/index.html").is_file() or (folder / "dist/assets").is_dir())]
    return found


def should_fail(report: dict[str, Any], threshold: str) -> bool:
    if threshold == "none":
        return False
    rank = SEVERITY[threshold]
    return any(report["summary"].get(level, 0) and value >= rank for level, value in SEVERITY.items() if level != "none")


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit generated JavaScript and CSS bundle sizes")
    parser.add_argument("project", nargs="?", default=".")
    parser.add_argument("--output", choices=["json", "summary"], default="summary")
    parser.add_argument("--file-warn-kib", type=kib_limit, default=250, metavar="KIB",
                        help="An asset of at least this size is a medium finding (default 250)")
    parser.add_argument("--file-fail-kib", type=kib_limit, default=750, metavar="KIB",
                        help="An asset of at least this size is a high finding (default 750)")
    parser.add_argument("--total-js-fail-kib", type=kib_limit, default=2048, metavar="KIB",
                        help="All JavaScript assets together of at least this size are a high finding (default 2048)")
    parser.add_argument("--fail-on", choices=list(SEVERITY), default="high")
    add_exclusion_arguments(parser)  # --no-gitignore is accepted and has no effect here
    args = parser.parse_args(argv)
    root = Path(args.project).resolve()
    if not root.is_dir():
        parser.error(f"Project directory does not exist: {root}")
    path_filter = bundle_filter(root, args.exclude)
    report = analyze(root, args.file_warn_kib, args.file_fail_kib, args.total_js_fail_kib, path_filter)
    elsewhere = builds_elsewhere(root, path_filter)
    hint = f"not measured: {', '.join(elsewhere[:5])}{', ...' if len(elsewhere) > 5 else ''}; run this audit on that folder" if elsewhere else ""
    report["not_measured"] = elsewhere
    reason = ""
    if not report["build_roots_checked"]:
        reason = f"no build output in this folder; {hint}" if hint else "no build output found (" + ", ".join(BUILD_ROOTS) + "); build the project first"
    elif not report["asset_count"]:
        reason = "no JavaScript or CSS asset in " + ", ".join(report["build_roots_checked"]) + "; nothing to measure"
        if report["server_files_not_counted"]:
            reason = reason.replace("asset in", "asset for the browser in", 1)
    if reason:
        if args.output == "json":
            # One JSON object (no text after it); its "verdict" is the SKIPPED line.
            report.update({"status": "skipped", "reason": reason, "verdict": f"SKIPPED ({reason})"})
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(f"Bundle Analysis: {root}")
            print(f"SKIPPED ({reason})")
        return EXIT_SKIPPED
    if args.output == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        totals = report["totals"]
        print(f"Bundle Analysis: {root}")
        print(f"Assets: {report['asset_count']} | Raw: {human_bytes(totals['bytes'])} | Gzip: {human_bytes(totals['gzip_bytes'])}")
        if report["server_files_not_counted"]:
            print(f"Not counted: {report['server_files_not_counted']} server file(s) that browsers do not load")
        if hint:
            print(f"SKIPPED ({hint})")
        for asset in report["largest_assets"][:10]:
            print(f"{human_bytes(asset['bytes']):>10} ({human_bytes(asset['gzip_bytes'])} gzip)  {asset['file']}")
        for finding in report["findings"]:
            print(f"[{finding['severity'].upper()}] {finding['issue']}: {finding['file']} ({finding['size']})")
    return EXIT_FAIL if should_fail(report, args.fail_on) else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
