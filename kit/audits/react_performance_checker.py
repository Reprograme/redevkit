#!/usr/bin/env python3
"""
React Performance Checker
Static performance audit for React/Next.js projects, based on the Vercel
Engineering React best practices.

The tree is walked once per scan root; every check reads from that single
file list. Findings are advisory WARNINGs (consecutive ``await`` statements
may be legitimately dependent), so they block only with ``--fail-on-warnings``.
INFO hints (``<img>`` instead of next/image) never block, not even then.

Paths follow the shared exclusion policy (``audit_common.PathFilter``). The
next/image advice is given only to Next.js projects.

Usage:
    python react_performance_checker.py <project_path> [--fail-on-warnings] [--exclude PATTERN]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, path_filter_from_args  # noqa: E402
from accessibility_checker import _opening_tag_end  # noqa: E402  (JSX-aware end of an opening tag)
from mobile_audit import _closing_parenthesis, mask_source  # noqa: E402  (code without comments and strings)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3

SOURCE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx")

# A component is PascalCase with at least one lowercase letter (so constants
# such as API_URL or MAX never match) and is either a function declaration or
# a const bound to a function expression / arrow function / memo / forwardRef.
_PASCAL = r"[A-Z](?=[A-Za-z0-9]*[a-z])[A-Za-z0-9]*"
COMPONENT_PATTERN = re.compile(
    r"(?:^|[^\w$.])(?:export\s+(?:default\s+)?)?"
    r"(?:function\s+(" + _PASCAL + r")\s*[<(]"
    r"|(?:const|let|var)\s+(" + _PASCAL + r")\s*(?::\s*[^=\n]+)?=\s*"
    r"(?:React\.)?(?:memo\s*\(|forwardRef\s*[<(]|function\b|async\s*\(|\([^)\n]*\)\s*(?::\s*[^=\n]+)?=>|[A-Za-z_$][\w$]*\s*=>))",
    re.MULTILINE,
)
# An ``await`` up to the first character of the word after it, and a line that starts with an await, which may be
# assigned to a name, ``{ data }`` or ``[rows]``.
_AWAITED = re.compile(r"await(?=(\s+)\w)")
_STARTS_WITH_AWAIT = re.compile(
    r"(?:(?:const|let|var)\s+(?:\w+|\{[^{}\n]*\}|\[[^\[\]\n]*\])\s*(?::[^=\n]+)?=\s*)?await\s+\w")
_NOT_SPACE = re.compile(r"\S")


def has_consecutive_awaits(content: str) -> bool:
    """Two awaits on consecutive lines (the empty ones between them do not count): the word that the first one
    awaits is on a line, and the next line with text starts with the second one.

    The answer of a search for ``await\\s+\\w+.*?\\n\\s*`` followed by ``_STARTS_WITH_AWAIT``, in linear time: that
    expression read the rest of the line again for every await of a long line (a minified file)."""
    awaited = [found.end(1) for found in _AWAITED.finditer(content)]  # where the awaited word starts
    index, start, after_await = 0, 0, False
    while index < len(awaited) or after_await:
        end = content.find("\n", start)
        if end == -1:
            end = len(content)
        text = _NOT_SPACE.search(content, start, end)
        if text:
            if after_await and _STARTS_WITH_AWAIT.match(content, text.start()):
                return True
            after_await = index < len(awaited) and awaited[index] < end
            while index < len(awaited) and awaited[index] < end:
                index += 1
        if end == len(content):
            break
        start = end + 1
    return False
# ``fetch(`` or ``window.fetch(``, not ``refetch(`` or ``router.prefetch(``.
FETCH_CALL = re.compile(r"(?<![\w$])fetch\(")
# The start of a named function: ``function load``, ``const load = async () =>``, ``const load = useCallback(``.
FUNCTION_DECLARATION = re.compile(
    r"\bfunction\s+([\w$]+)|\b(?:const|let|var)\s+([\w$]+)\s*(?::[^=\n]+)?=\s*"
    r"(?=async\b|function\b|(?:React\.)?useCallback\b|\(|[\w$]+\s*=>)")

# The names (group 1) and the module (group 2) of a value import.
IMPORT_CLAUSE = re.compile(r"\bimport\s+(?!type\s+(?!from\b))([\w$\s,{}*]{1,2000}?)\s*\bfrom\s*['\"]([^'\"\n]+)['\"]")
# A value import of a local module: ./ui, ../ui, @/components, ~/components.
LOCAL_IMPORT = re.compile(r"\bimport\b(?!\s+type\s)(?:(?!\bimport\b)[^;'\"])*?\bfrom\s*['\"]((?:[@~]|\.{1,2})/[^'\"]*|\.{1,2})['\"]")
# ``export * from './a'``, ``export { A } from './a'``: the module an index file re-exports.
RE_EXPORT = re.compile(r"\bexport\s+(?!type\s)(?:\*(?:\s+as\s+\w+)?|\{[^{}]*\})\s*from\s*['\"]([^'\"]+)['\"]")

# <img> instead of next/image (Section 6) is only a hint, and not even that when next/image cannot help:
# a static export / ``images.unoptimized`` project, an SVG or data: source (next/image does not optimize
# them), an OG image (``ImageResponse`` renders <img> on purpose) or a line the project already allowed
# with ``@next/next/no-img-element``.
NEXT_CONFIG_NAMES = ("next.config.js", "next.config.mjs", "next.config.ts", "next.config.cjs")
_CONFIG_COMMENTS = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
NO_IMAGE_OPTIMIZATION = re.compile(r"\bunoptimized\s*:\s*true\b|\boutput\s*:\s*[\"'`]export[\"'`]")
IMG_HINT_NOT_NEEDED = re.compile(r"\bImageResponse\b|next/og\b|no-img-element")
_IMG_START = re.compile(r"<img\b")
_IMG_SRC = re.compile(r"\bsrc\s*=\s*(?:\{\s*)?(?:\"([^\"]*)\"|'([^']*)'|`([^`]*)`|([^\s}>]*))")
_NOT_OPTIMIZABLE_SRC = re.compile(r"\.svg(?:[?#]|$)|^(?:data|blob):", re.IGNORECASE)


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def _dependency_names(package_text: str) -> set:
    """Package names in the dependency fields of a package.json (a value such as ``"pkg": "next"`` is a
    version tag, not the Next.js package). Unreadable JSON falls back to a ``"name":`` key search."""
    try:
        data = json.loads(package_text.lstrip("\ufeff"))  # npm accepts a UTF-8 BOM
    except ValueError:
        return {name for name in ("next", "react") if re.search(rf'"{name}"\s*:', package_text)}
    names = set()
    if isinstance(data, dict):
        for field in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            if isinstance(data.get(field), dict):
                names.update(data[field])
    return names


def find_components(content: str) -> List[str]:
    return [a or b for a, b in COMPONENT_PATTERN.findall(content)]


def _statement_end(code: str, start: int) -> int:
    """Index of the end of the statement of the masked ``code`` that ``start`` is in: a ``;`` or a line that ends complete."""
    depth = 0
    for token in re.compile(r"[(\[{]|[)\]}]|;|\n").finditer(code, start):
        if token.group() in "([{":
            depth += 1
        elif token.group() in ")]}":
            depth -= 1
            if depth < 0:
                return token.start()
        elif depth == 0 and (token.group() == ";" or not code[start:token.start()].rstrip().endswith(("=", "=>"))):
            return token.start()
    return len(code)


def fetches_in_effect(content: str) -> bool:
    """True when a ``useEffect`` calls ``fetch``, itself or through a function of the same file that it calls or is given."""
    if "useEffect" not in content or not FETCH_CALL.search(content):
        return False
    code = mask_source(content)
    called = set()
    for effect in re.finditer(r"\buseEffect\s*\(", code):
        setup = code[effect.end():_closing_parenthesis(code, effect.end())]
        if FETCH_CALL.search(setup):
            return True
        called.update(re.findall(r"(?<![\w$.])([\w$]+)\s*\(", setup), re.findall(r"\A\s*([\w$]+)\s*(?:,|\Z)", setup))
    return any(FETCH_CALL.search(code, declared.end(), _statement_end(code, declared.end()))
               for declared in FUNCTION_DECLARATION.finditer(code) if (declared.group(1) or declared.group(2)) in called)


class PerformanceChecker:
    def __init__(self, project_path: str, path_filter: Optional[PathFilter] = None):
        self.project_path = Path(project_path).resolve()
        self.path_filter = path_filter if path_filter is not None else PathFilter(self.project_path)
        self.warnings: List[Dict[str, str]] = []
        self.info: List[Dict[str, str]] = []  # hints: never block, not even with --fail-on-warnings
        self.passed: List[str] = []
        self.walk_count = 0
        self.is_react_project = False
        self.is_next_project = False
        self.images_unoptimized = False  # next.config: static export or images.unoptimized
        self.bases = [self.project_path]  # folders "@/" and "~/" imports are resolved from
        self.scan_roots = self._discover_scan_roots()
        self._files: Optional[Dict[Path, str]] = None

    def _discover_scan_roots(self) -> List[Path]:
        """Prefer actual React source roots over generated or unrelated files.

        With ``src/``, the ``app/`` and ``pages/`` folders next to it count too: they are the routes of
        the project (Next.js ignores ``src/app`` and ``src/pages`` when the root has them).
        """
        candidates = []
        for base in (self.project_path, self.project_path / "web"):
            package_json = base / "package.json"
            if not package_json.exists():
                continue
            try:
                package_text = package_json.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            dependencies = _dependency_names(package_text)
            if not dependencies & {"next", "react"}:
                continue
            self.is_react_project = True
            if "next" in dependencies:
                self.is_next_project = True
                self.images_unoptimized = self.images_unoptimized or self._next_config_unoptimized(base)
            if base not in self.bases:
                self.bases.append(base)
            if (base / "src").is_dir():
                candidates.extend(base / name for name in ("src", "app", "pages") if (base / name).is_dir())
            else:
                candidates.append(base)
        return candidates or [self.project_path]

    @staticmethod
    def _next_config_unoptimized(base: Path) -> bool:
        """True when ``next.config.*`` in ``base`` sets ``images.unoptimized`` or ``output: 'export'``."""
        for name in NEXT_CONFIG_NAMES:
            try:
                text = (base / name).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if NO_IMAGE_OPTIMIZATION.search(_CONFIG_COMMENTS.sub("", text)):
                return True
        return False

    def _walk_tree(self, root: Path) -> Iterable[Path]:
        """Single os.walk of one scan root under the shared exclusion policy."""
        self.walk_count += 1
        for path in self.path_filter.walk(root):
            if path.name.endswith(SOURCE_EXTENSIONS):
                yield path

    @property
    def files(self) -> Dict[Path, str]:
        """Source files and their contents, loaded with one pass per tree."""
        if self._files is None:
            loaded: Dict[Path, str] = {}
            seen = set()
            for root in self.scan_roots:
                for path in self._walk_tree(root):
                    resolved = path.resolve()
                    if resolved in seen:
                        continue
                    seen.add(resolved)
                    try:
                        loaded[path] = path.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
            self._files = loaded
        return self._files

    def _iter_files(self, extensions: Sequence[str]):
        suffixes = tuple(f".{ext}" for ext in extensions)
        for path, content in self.files.items():
            if path.name.endswith(suffixes):
                yield path, content

    def _rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.project_path).as_posix()
        except ValueError:
            return path.as_posix()

    def _warn(self, path: Path, issue: str, fix: str, section: str, severity: str = "WARNING") -> None:
        self.warnings.append({
            "file": self._rel(path), "type": severity, "issue": issue, "fix": fix, "section": section,
        })

    def _note(self, path: Path, issue: str, fix: str, section: str) -> None:
        self.info.append({"file": self._rel(path), "type": "INFO", "issue": issue, "fix": fix, "section": section})

    def check_waterfalls(self) -> None:
        """Sequential awaits (Section 1). Advisory: they may be dependent.

        This check, the barrel imports and the ``<img>`` hint read the source as it is: ``mask_source`` knows no JSX,
        and ``<p>src/* files</p>`` or ``<p>a // b</p>`` would blank the code that follows.
        """
        print("\n[*] Checking for waterfalls (sequential awaits)...")
        for path, content in self._iter_files(["ts", "tsx", "js", "jsx"]):
            if has_consecutive_awaits(content):
                self._warn(
                    path,
                    "Consecutive awaits (possible waterfall; fine if the second depends on the first)",
                    "Use Promise.all() when the awaited calls are independent",
                    "1-async-eliminating-waterfalls.md",
                )

    def check_barrel_imports(self) -> None:
        """Barrel imports (Section 2): an import of an ``index`` file that re-exports several modules."""
        print("[*] Checking for barrel imports...")
        self._barrel_cache: dict[tuple[Path, str], bool] = {}
        for path, content in self._iter_files(["ts", "tsx", "js", "jsx"]):
            if "import" not in content:
                continue
            if any(self._is_barrel(path, spec) for spec in dict.fromkeys(LOCAL_IMPORT.findall(content))):
                self._warn(path, "Potential barrel imports detected", "Import directly from specific files",
                           "2-bundle-bundle-size-optimization.md")

    def _is_barrel(self, importer: Path, spec: str) -> bool:
        """True when ``spec`` resolves to an index file that re-exports two or more modules.

        ``Button/index.tsx`` that holds the component, or re-exports only it, is not a barrel. An explicit
        ``.../index`` that cannot be resolved still counts.
        """
        spec = re.sub(r"/index\.[jt]sx?$", "/index", spec)
        cache_key = (importer.parent, spec)
        cached = getattr(self, "_barrel_cache", {}).get(cache_key)
        if cached is not None:
            return cached
        if spec[0] in "@~":
            targets = [base / folder / spec[2:] for base in self.bases for folder in ("src", "", "app")]
        else:
            targets = [importer.parent / spec]
        answer = spec.endswith("/index")
        for target in targets:
            if spec not in (".", "..") and any(Path(f"{target}{ext}").is_file() for ext in SOURCE_EXTENSIONS):
                if target.name != "index":
                    answer = False  # ./ui.tsx wins over ./ui/index.tsx
                    break
                target = target.parent
            for ext in SOURCE_EXTENSIONS:
                candidate = target / f"index{ext}"
                if candidate in self.files:
                    index = self.files[candidate]
                else:
                    try:
                        index = candidate.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                answer = len(set(RE_EXPORT.findall(index))) >= 2
                break
            else:
                continue
            break
        if hasattr(self, "_barrel_cache"):
            self._barrel_cache[cache_key] = answer
        return answer

    def check_dynamic_imports(self) -> None:
        """Large components imported statically (Section 2), using one import index."""
        print("[*] Checking for missing dynamic imports...")
        ts_files = list(self._iter_files(["ts", "tsx"]))
        large = {path.stem for path, content in ts_files if len(content) > 10000}
        if not large:
            return
        for path, content in ts_files:
            if "dynamic(" in content:
                continue
            imported = set()
            for clause, module in IMPORT_CLAUSE.findall(mask_source(content, strings=False)):
                names = set(re.findall(r"[A-Za-z_$][\w$]*", re.sub(r"\btype\s+(?!as\b|from\b)[\w$]+", "", clause)))
                # a package may export the name of a local file (Tooltip of recharts)
                imported |= names if re.match(r"\.|[@~]/", module) else names & {module.split("/")[-1]}
            for name in sorted((imported & large) - {path.stem}):
                self._warn(path, f"Large component {name} imported statically", "Use dynamic() for code splitting",
                           "2-bundle-bundle-size-optimization.md")
                break

    def check_useEffect_fetching(self) -> None:
        """Data fetching in useEffect (Section 4)."""
        print("[*] Checking for useEffect data fetching...")
        for path, content in self._iter_files(["ts", "tsx"]):
            if fetches_in_effect(content):
                self._warn(path, "Data fetching in useEffect", "Consider using SWR or React Query for deduplication",
                           "4-client-client-side-data-fetching.md")

    def check_missing_memoization(self) -> None:
        """Components with props and no memo (Section 5)."""
        print("[*] Checking for missing memoization...")
        for path, content in self._iter_files(["tsx", "jsx"]):
            if not find_components(content):
                continue
            if "React.memo" in content or "memo(" in content:
                continue
            if "props:" in content or "Props>" in content or re.search(r"\(\s*\{[^)]*\}\s*:\s*\w*Props\b", content):
                self._warn(path, "Component with props not memoized", "Consider using React.memo if props are stable",
                           "5-rerender-re-render-optimization.md")

    @staticmethod
    def _has_optimizable_img(content: str) -> bool:
        """True when a ``<img>`` of ``content`` could be a next/image (not an SVG, data: or blob: source)."""
        for match in _IMG_START.finditer(content):
            tag = content[match.end():_opening_tag_end(content, match.end())]  # onError={() => ...} keeps going
            src = _IMG_SRC.search(tag)
            value = next((group for group in src.groups() if group is not None), "") if src else None
            if value is None or not _NOT_OPTIMIZABLE_SRC.search(value):
                return True  # no src attribute (spread props) counts: cannot tell
        return False

    def check_image_optimization(self) -> None:
        """<img> instead of next/image (Section 6): an INFO hint, never a warning."""
        print("[*] Checking for image optimization...")
        if not self.is_next_project:
            return  # next/image only exists in Next.js projects
        if self.images_unoptimized:
            return  # static export / images.unoptimized: next/image would not optimize anything
        for path, content in self._iter_files(["ts", "tsx", "js", "jsx"]):
            if "<img" not in content or "next/image" in content or IMG_HINT_NOT_NEEDED.search(content):
                continue
            if self._has_optimizable_img(content):
                self._note(path, "Using <img> instead of next/image", "Use next/image for automatic optimization "
                           "(not needed for SVG, data: URIs, OG images or with images.unoptimized / output: 'export')",
                           "6-rendering-rendering-performance.md")

    def generate_report(self) -> None:
        print("\n" + "=" * 60)
        print("REACT PERFORMANCE AUDIT REPORT")
        print("=" * 60)
        print(f"\n[WARNINGS] ({len(self.warnings)})")
        for warning in self.warnings[:10]:
            print(f"  - {warning['file']}\n    Issue: {warning['issue']}\n    Fix: {warning['fix']}\n    Reference: {warning['section']}\n")
        if len(self.warnings) > 10:
            print(f"  ... and {len(self.warnings) - 10} more warnings")
        if self.info:
            print(f"\n[INFO] ({len(self.info)}) hints, not blocking")
            for note in self.info[:10]:
                print(f"  - {note['file']}\n    Hint: {note['issue']}\n    Fix: {note['fix']}\n    Reference: {note['section']}\n")
            if len(self.info) > 10:
                print(f"  ... and {len(self.info) - 10} more hints")
        print("\n" + "=" * 60)
        print("SUMMARY:")
        print(f"  Warnings: {len(self.warnings)}")
        print(f"  Info: {len(self.info)}")
        print(f"  Files scanned: {len(self.files)}")
        print("=" * 60)
        if not self.warnings:
            print("\n[SUCCESS] No major performance issues detected!")
        else:
            print("\n[REVIEW] Review the findings above (WARNINGs are advisory)")

    def applicable(self) -> bool:
        if self.is_react_project:
            return bool(self.files)
        return any(path.suffix in {".tsx", ".jsx"} for path in self.files)

    def run(self) -> None:
        """Run all checks and print the report; the findings are in ``warnings`` and ``info``."""
        print("=" * 60)
        print("React Performance Checker (Vercel Engineering)")
        print("=" * 60)
        print(f"Scanning: {self.project_path}")
        self.check_waterfalls()
        self.check_barrel_imports()
        self.check_dynamic_imports()
        self.check_useEffect_fetching()
        self.check_missing_memoization()
        self.check_image_optimization()
        self.generate_report()


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit React/Next.js performance patterns")
    parser.add_argument("project_path", nargs="?", default=".")
    parser.add_argument("--fail-on-warnings", action="store_true", help="Treat advisory warnings as blocking")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)

    if not os.path.isdir(args.project_path):
        parser.error(f"Path not found: {args.project_path}")

    checker = PerformanceChecker(args.project_path, path_filter_from_args(Path(args.project_path).resolve(), args))
    if not checker.applicable():
        if checker.is_react_project:
            folders = ", ".join(checker._rel(root) for root in checker.scan_roots)
            print(f"SKIPPED (no .ts, .tsx, .js or .jsx source file in {'the project' if folders == '.' else folders})")
        else:
            print("SKIPPED (not a React project: no react/next dependency and no .jsx/.tsx files)")
        return EXIT_SKIPPED
    checker.run()
    return EXIT_FAIL if args.fail_on_warnings and checker.warnings else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
