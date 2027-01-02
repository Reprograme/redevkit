#!/usr/bin/env python3
"""Shared helpers for the REDEVKIT audits (imported, never run directly).

Path exclusion
--------------
Every audit that walks the project uses ``PathFilter``. A path is excluded by
the LAST matching rule of, in order:

1. the shared defaults (``DEFAULT_EXCLUDED_DIRS`` and
   ``DEFAULT_EXCLUDED_FILES``: dependencies, vendored code, build output,
   caches, generated reports, minified assets, agent folders) and the extra
   directories of the calling audit;
2. the project's ``.gitignore`` files (root and nested, each relative to its
   own directory) and ``.git/info/exclude`` (disable with ``--no-gitignore``).
   As in git, they never exclude a file that git tracks (``git ls-files``): a
   ``.env`` committed before it was ignored is still published. A ``!`` rule
   of this layer includes again a folder of the defaults only when it names it
   (``!dist/``; ``!*/`` does not), and never installed dependencies
   (``THIRD_PARTY_DIRS``);
3. the user's patterns: ``.redevkit/audit-ignore`` (one pattern per line),
   then every ``--exclude PATTERN`` given on the command line.

All patterns use ``.gitignore`` syntax (``dir/``, ``*.ext``, ``/anchored``,
``a/**/b``, ``!re-include``) and are evaluated on the path RELATIVE to the
project root, segment by segment, case-insensitively: the location of the
project itself never matters, and ``build`` never matches ``app-builder``.

``build``, ``dist``, ``out``, ``coverage`` and ``vendor`` are also ordinary names of
source folders (``src/commands/build/``). Below the root such a folder is output or
third-party code only where a tool would write it: next to a package manifest, inside
a folder of served assets, or when it holds the index file of the tool
(``PathFilter._is_source_folder``).

Server-rendered templates
-------------------------
``.php`` and ``.phtml`` files are templates only when markup remains after
their PHP blocks are removed (controllers, models and config are pure code).
``mask_server_code`` replaces every ``<?php ... ?>`` / ``<?= ... ?>`` block
with ``{...}``, the same "dynamic value" marker the JSX-aware checks already
understand, so ``alt="<?= $alt ?>"`` is a non-empty value and
``<img src="<?= $x ?>">`` no longer ends the tag at the ``?>``.

Dependency manifests
--------------------
``DEPENDENCY_ECOSYSTEMS`` is the one table of manifests and the lock files of
each ecosystem; ``unlocked_manifest`` applies it. ``security_scan.py`` and
``dependency_analyzer.py`` both use it, so they agree on every project.

External commands
-----------------
Every audit starts external tools (``npm``, ``tsc``, ``lighthouse``, the
project's test command, the other audit scripts) through ``run_external``:

* the command never reads the terminal: its stdin is the null device, and the
  environment says ``CI=1`` (kept when the caller already set ``CI``),
  ``NO_COLOR=1`` and ``FORCE_COLOR=0``, so test runners run once instead of
  entering watch mode, nothing prompts and the output carries no colour codes;
* the command runs in its own process group; when the time limit expires the
  WHOLE process tree is killed (on Windows ``npm.cmd`` is a ``cmd.exe`` that
  starts ``node``: killing only the first process leaves ``node`` running and
  holding the output pipes);
* the output is read incrementally, so what was printed before a timeout is
  kept, and no wait on the pipes is unbounded.
"""
from __future__ import annotations

import ast
import configparser
import fnmatch
import json
import os
import posixpath
import re
import signal
import stat
import subprocess
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple, Union
from urllib.parse import unquote, urlsplit

DEFAULT_EXCLUDED_DIRS: Tuple[str, ...] = (
    # version control, editors and agent folders
    ".git", ".hg", ".svn", ".idea", ".vscode", ".agents", ".claude", ".codex", ".redevkit",
    # third-party dependencies and vendored code
    "node_modules", "bower_components", "jspm_packages", "vendor", ".venv", "venv",
    "site-packages", ".yarn", ".pnpm-store",
    # build output and framework caches
    "dist", "build", "out", ".next", ".nuxt", ".svelte-kit", ".output", ".turbo", ".cache",
    ".parcel-cache", ".vercel", ".angular", "storybook-static",
    # tool caches
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox", ".gradle",
    # generated reports
    "coverage", ".nyc_output", "htmlcov", "playwright-report", "test-results", "blob-report",
)
DEFAULT_EXCLUDED_FILES: Tuple[str, ...] = (
    "*.min.js", "*.min.mjs", "*.min.cjs", "*.min.css", "*.map",
)
# Default folders whose name is also common for source code (see PathFilter._is_source_folder).
AMBIGUOUS_DIRS = frozenset({"build", "dist", "out", "coverage", "vendor"})
PACKAGE_MANIFESTS: Tuple[str, ...] = (
    "package.json", "composer.json", "go.mod", "pyproject.toml", "setup.py", "Gemfile", "Cargo.toml", "pubspec.yaml",
    "build.gradle", "build.gradle.kts", "pom.xml", "CMakeLists.txt", "Podfile",
)
ASSET_DIRS = frozenset({"public", "static", "assets", "wwwroot"})  # served files: public/vendor, wwwroot/lib/x/dist
OUTPUT_INDEXES: Tuple[str, ...] = ("autoload.php", "modules.txt",  # Composer and Go vendor folders
                                   # Coverage reports; block-navigation.js is in every Istanbul HTML report
                                   "lcov.info", "lcov-report", "coverage-final.json", "coverage-summary.json",
                                   "clover.xml", "cobertura-coverage.xml", "block-navigation.js",
                                   # Sphinx: the HTML folder itself, or the build folder above it
                                   "objects.inv", "searchindex.js", "html/objects.inv", "doctrees")
# Installed dependencies: no .gitignore rule brings them back (.redevkit/audit-ignore can).
THIRD_PARTY_DIRS = frozenset({"node_modules", ".git", ".venv", "venv", "site-packages"})
GIT_TIMEOUT = 60
# What a git hook sets for its own repository (see ``git rev-parse --local-env-vars``): with it, git would take the
# current folder as the top of the working tree. The configuration (GIT_CONFIG_*, a safe.directory) stays.
GIT_REPOSITORY_VARIABLES = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
})
USER_IGNORE_FILE = ".redevkit/audit-ignore"
SERVER_TEMPLATE_SUFFIXES = frozenset({".php", ".phtml"})
SERVER_CODE_MARKER = "{...}"
_TEST_FILE = re.compile(r"\.(?:test|spec|cy|e2e)\.[cm]?[jt]sx?\Z|_test\.dart\Z", re.IGNORECASE)
_TEST_DIRS = frozenset({"__tests__", "__mocks__", "cypress"})
_JSX = re.compile(r"(?:\breturn\b|=>|&&|\|\||\?\?|[(:]|(?<!\()\?)\s*\(?\s*<(?:>|[A-Za-z][\w.]*(?:\s+[\w-]+\s*=|\s*/?>))")
# JSX always closes a tag somewhere in the file.
_JSX_CLOSE = re.compile(r"</(?:[A-Za-z]|>)|/>")
# How a comment, a string and a regular expression of JavaScript start, and what each goes on with.
_JS_TEXT = re.compile(r"//[^\n]*|/\*|['\"`]|(?<=[=(,:!&|?;\[])\s?/(?![/*])")
_JS_REST = {
    "'": re.compile(r"(?:[^'\\\n]|\\.)*", re.DOTALL), '"': re.compile(r"(?:[^\"\\\n]|\\.)*", re.DOTALL),
    "`": re.compile(r"(?:[^`\\]|\\.)*", re.DOTALL), "/": re.compile(r"(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*(?:\]|(?=\n|\Z)))*", re.DOTALL),
}


def _without_js_text(text: str) -> str:
    """``text`` without its comments, strings and regular expressions: "at new Promise (<anonymous>)" and /[&<>]/ are no JSX."""
    kept: List[str] = []
    position, written = 0, 0
    unclosed = dict.fromkeys(_JS_REST, 0)  # up to here a quote of this kind closes nowhere: each text is read once
    while True:
        match = _JS_TEXT.search(text, position)
        if match is None:
            return "".join(kept) + text[written:]
        kind, end = match.group().strip(), match.end()
        if kind == "/*":
            close = text.find("*/", end)
            end = len(text) if close == -1 else close + 2
        elif kind in _JS_REST:
            position = end
            if end <= unclosed[kind]:
                continue
            end = _JS_REST[kind].match(text, end).end()  # type: ignore[union-attr]
            if text[end:end + 1] != kind:
                unclosed[kind] = end  # the apostrophe of a text (Don't)
                continue
            end += 1
        kept += [text[written:match.start()], '""']
        position = written = end


def is_test_file(path: Path) -> bool:
    """A test renders fragments (``render(<button />)``) that no user sees. ``path`` is relative to the project:
    a folder above it may be called ``cypress``."""
    return _TEST_FILE.search(path.name) is not None or not _TEST_DIRS.isdisjoint(path.parts)


# Views in a language that the audits of pages do not read. The second group also writes configuration and mail (nginx.conf.j2).
_VIEW_SUFFIXES = {".ejs", ".twig", ".haml", ".slim", ".pug", ".cshtml", ".razor", ".heex", ".jsp"}
_TEMPLATE_SUFFIXES = {".erb", ".eex", ".j2", ".jinja", ".jinja2", ".njk", ".hbs", ".handlebars", ".mustache", ".liquid", ".ftl", ".leaf"}
_ANGULAR_TEMPLATE = re.compile(r"@Component\s*\(\s*\{(?:(?!\n\}\)).){0,4000}?\btemplate\s*:\s*([`'\"])(?:(?!\1).){0,4000}?<(?!/|router-outlet\b|ng-)[a-z]", re.DOTALL)


def views_not_read(project: Path, path_filter: "PathFilter", paths: Optional[Sequence[Path]] = None) -> Optional[str]:
    """What an audit of pages did not read, counted: ``3 .erb, 2 Angular inline (app/views/home/index.html.erb, ...)``; None without any.
    A green result for the static pages of ``public/`` says nothing about them."""
    counts: Dict[str, int] = {}
    names: List[str] = []
    source_paths = paths if paths is not None else path_filter.walk(project)
    for path in source_paths:
        rel, suffix = path.relative_to(project), path.suffix.lower()
        inner = Path(path.stem).suffix.lower()
        html = inner in (".html", ".htm")
        kind = ""
        if suffix in _VIEW_SUFFIXES and (html or not inner) or suffix in _TEMPLATE_SUFFIXES and (html or not inner and "views" in rel.parts):
            kind = suffix
        elif suffix == ".ts" and not is_test_file(rel):
            try:
                text = read_text(path)
            except OSError:
                continue
            kind = "Angular inline" if "@Component" in text and _ANGULAR_TEMPLATE.search(text) else ""
        if kind:
            counts[kind] = counts.get(kind, 0) + 1
            names.append(rel.as_posix())
    if not counts:
        return None
    listed = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")
    return f"views that this audit does not read: {', '.join(f'{count} {kind}' for kind, count in sorted(counts.items()))} ({listed})"


def holds_jsx(path: Path) -> bool:
    """A ``.js`` file with JSX (``app/layout.js`` of create-next-app without TypeScript)."""
    try:
        text = read_text(path)
        if _JSX.search(text) is None or _JSX_CLOSE.search(text) is None:
            return False
        code = _without_js_text(text)
        return _JSX.search(code) is not None and _JSX_CLOSE.search(code) is not None
    except OSError:
        return False


# --------------------------------------------------------------------------
# .gitignore-style patterns
# --------------------------------------------------------------------------

class Rule:
    """One compiled ``.gitignore`` pattern."""

    __slots__ = ("pattern", "regex", "negate", "dir_only", "wildcard")

    def __init__(self, pattern: str, regex: "re.Pattern[str]", negate: bool, dir_only: bool) -> None:
        self.pattern = pattern
        self.regex = regex
        self.negate = negate
        self.dir_only = dir_only
        # The last segment names no particular file or folder: ``*``, ``build*``, ``a/**``.
        self.wildcard = any(char in pattern.rstrip("/").rpartition("/")[2] for char in "*?[")

    def matches(self, rel: str, is_dir: bool) -> bool:
        if self.dir_only and not is_dir:
            return False
        return self.regex.match(rel) is not None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Rule({self.pattern!r})"


# The POSIX classes git accepts inside ``[...]``, without "/", which a class never matches.
_POSIX_CLASSES: Dict[str, str] = {
    "alnum": "0-9A-Za-z", "alpha": "A-Za-z", "blank": " \\t", "cntrl": "\\x00-\\x1f\\x7f", "digit": "0-9",
    "graph": "!-.0-~", "lower": "a-z", "print": " -.0-~", "punct": "!-.:-@\\[-`{-~", "space": "\\s", "upper": "A-Z",
    "xdigit": "0-9A-Fa-f",
}
_POSIX_CLASS = re.compile(r"\[:([a-z]*):\]")


def _class_to_regex(pattern: str, start: int) -> Tuple[Optional[str], int]:
    """Translate a ``[...]`` class starting at ``start``; (None, start) if unterminated.

    A backslash makes the next character literal, as in git. An unknown POSIX class raises
    ``re.error``: git matches nothing with such a pattern.
    """
    i = start + 1
    negate = False
    if i < len(pattern) and pattern[i] in "!^":
        negate = True
        i += 1
    body = ""
    first = True
    while i < len(pattern) and (first or pattern[i] != "]"):
        first = False  # a leading "]" is literal: "[!]]" must not compile to "[^/]]"
        posix = _POSIX_CLASS.match(pattern, i)
        if posix:
            if posix.group(1) not in _POSIX_CLASSES:
                raise re.error(f"unknown character class {posix.group(0)}")
            body += _POSIX_CLASSES[posix.group(1)]
            i = posix.end()
            continue
        escaped = pattern[i] == "\\"
        i += escaped
        if i < len(pattern):  # an unescaped "-" is a range
            body += "\\" + pattern[i] if pattern[i] in "\\^[]" or (escaped and pattern[i] == "-") else pattern[i]
        i += 1
    if i >= len(pattern):
        return None, start
    if negate:
        return f"[^/{body}]", i + 1
    return f"[{body}]", i + 1


def glob_to_regex(pattern: str) -> str:
    """Translate a gitignore glob (without anchoring) to a regex body."""
    out: List[str] = []
    i, n = 0, len(pattern)
    while i < n:
        char = pattern[i]
        if char == "*":
            if pattern.startswith("**", i):
                at_segment_start = i == 0 or pattern[i - 1] == "/"
                after = i + 2
                if at_segment_start and after == n:
                    out.append(".*")
                    i = after
                    continue
                if at_segment_start and pattern[after] == "/":
                    out.append("(?:.*/)?")
                    i = after + 1
                    continue
                while i < n and pattern[i] == "*":
                    i += 1
                out.append("[^/]*")
                continue
            out.append("[^/]*")
            i += 1
        elif char == "?":
            out.append("[^/]")
            i += 1
        elif char == "[":
            translated, end = _class_to_regex(pattern, i)
            if translated is None:
                out.append(re.escape(char))
                i += 1
            else:
                out.append(translated)
                i = end
        elif char == "\\" and i + 1 < n:
            out.append(re.escape(pattern[i + 1]))
            i += 2
        else:
            out.append(re.escape(char))
            i += 1
    return "".join(out)


def compile_pattern(line: str) -> Optional[Rule]:
    """Compile one ``.gitignore`` line; None for blank lines, comments and patterns ``re`` rejects."""
    text = line.rstrip("\r\n")
    if not text.endswith("\\ "):  # trailing spaces are ignored unless escaped
        text = text.rstrip(" \t")
    if not text or text.startswith("#"):
        return None
    original = text
    negate = text.startswith("!")
    if negate:
        text = text[1:]
    elif text.startswith("\\!") or text.startswith("\\#"):
        text = text[1:]
    dir_only = text.endswith("/")
    text = text.rstrip("/")
    if not text:
        return None
    anchored = "/" in text
    text = text.lstrip("/")
    if not text:
        return None
    try:
        body = glob_to_regex(text)
        if not anchored:
            body = "(?:.*/)?" + body
        regex = re.compile(f"^{body}$", re.IGNORECASE | re.DOTALL)
    except re.error:
        # A pattern git accepts but ``re`` does not (for example the reversed
        # range in ``*.[a-Z]``): ignore the rule instead of crashing the audit.
        return None
    return Rule(original, regex, negate, dir_only)


def compile_patterns(lines: Iterable[str]) -> List[Rule]:
    rules: List[Rule] = []
    for line in lines:
        rule = compile_pattern(line)
        if rule is not None:
            rules.append(rule)
    return rules


def _read_lines(path: Path) -> List[str]:
    """Lines of a ``.gitignore``, as git reads it: never UTF-16 (its rules would hide files that git commits)."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            return handle.read().splitlines()
    except OSError:
        return []


def default_patterns(extra_dirs: Iterable[str] = ()) -> List[str]:
    dirs = list(DEFAULT_EXCLUDED_DIRS) + [d for d in extra_dirs if d not in DEFAULT_EXCLUDED_DIRS]
    return [f"{name}/" for name in dirs] + list(DEFAULT_EXCLUDED_FILES)


def git_env() -> Dict[str, str]:
    """The environment of a read-only git command that finds the repository from its working folder."""
    env = {name: value for name, value in os.environ.items() if name.upper() not in GIT_REPOSITORY_VARIABLES}
    # git status would otherwise refresh .git/index and take its lock (git before 2.15 ignores the variable)
    return {**env, "GIT_OPTIONAL_LOCKS": "0"}


def _tracked_files(root: Path) -> Optional[List[str]]:
    """Paths (posix, relative to ``root``) that git tracks below ``root``, submodules included; None when git
    is missing or fails, or outside a repository."""
    git = which("git")
    if not git:
        return None
    for options in (["--recurse-submodules"], []):  # git fails on a broken submodule: then without the submodules
        try:
            # fsmonitor off: reading the index must not start a program that the audited repository configures.
            proc = subprocess.run(
                [git, "-c", "core.fsmonitor=false", "ls-files", "-z", "--cached", *options], cwd=str(root),
                env=git_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=GIT_TIMEOUT, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if proc.returncode == 0:
            return [item.decode("utf-8", errors="surrogateescape") for item in proc.stdout.split(b"\0") if item]
    return None


def ignores_case(folder: Path | str, names: Optional[Iterable[str]] = None) -> bool:
    """True when the file system of ``folder`` ignores case (Windows and macOS by default).

    Probed on the folder, not assumed from the OS (a Windows folder can be case-sensitive, a Linux
    volume can ignore case): an entry whose name with the case swapped names the same file. Reads only.
    ``names``: the entries of the folder, when the caller has listed it. False when it cannot tell (a
    folder that cannot be listed, no name with a letter), which hides no file from an audit.
    """
    if names is None:
        try:
            names = os.listdir(str(folder))
        except OSError:
            return False
    for name in names:
        swapped = name.swapcase()
        if swapped == name or swapped.swapcase() != name:
            continue  # no letter to swap, or a swap that changes the length
        # lstat, not samefile: a broken symlink cannot be followed, yet its name still answers.
        try:
            entry = os.lstat(os.path.join(str(folder), name))
        except OSError:
            continue  # gone since the listing: probe the next entry
        try:
            return os.path.samestat(entry, os.lstat(os.path.join(str(folder), swapped)))
        except OSError:
            return False  # the swapped name does not exist: case-sensitive
    return False


def _tracked_name(path: str) -> str:
    """A path as ``_is_tracked`` compares it: in any case, and with the accents composed (git on macOS gives
    composed names, while the file system may keep them decomposed)."""
    return unicodedata.normalize("NFC", path).casefold()


# --------------------------------------------------------------------------
# PathFilter
# --------------------------------------------------------------------------

class PathFilter:
    """Decide which project paths an audit may read (see the module docstring)."""

    def __init__(
        self,
        root: Path | str,
        *,
        extra_dirs: Iterable[str] = (),
        user_patterns: Sequence[str] = (),
        defaults: bool = True,
        gitignore: bool = True,
        config: bool = True,
    ) -> None:
        self.root = Path(root).resolve()
        base = default_patterns(extra_dirs) if defaults else [f"{name}/" for name in extra_dirs]
        self._base_rules = compile_patterns(base)
        user: List[str] = []
        self.config_file: Optional[Path] = None
        if config:
            candidate = self.root / USER_IGNORE_FILE
            if candidate.is_file():
                self.config_file = candidate
                try:
                    user.extend(read_text(candidate).splitlines())
                except OSError:
                    pass
        user.extend(user_patterns)
        self._user_rules = compile_patterns(user)
        self.user_patterns = [rule.pattern for rule in self._user_rules]
        self.gitignore = gitignore
        self._gitignore_rules: Dict[str, List[Rule]] = {}
        self._outer_rules = self._repository_rules() if gitignore else []
        self._dir_cache: Dict[str, bool] = {}
        self._dir_entries_cache: Dict[Path, Tuple[Set[str], Set[str], bool]] = {}
        self._opened_cache: Dict[str, bool] = {"": False}
        self._tracked: Optional[Tuple[Set[str], Set[str]]] = None
        self.tracked_unknown = False  # a repository whose tracked files git did not list

    # -- rules ----------------------------------------------------------
    def _repository_rules(self) -> List[Tuple[str, List[Rule]]]:
        """(path of the project below it, rules) of each folder between the top of the repository and a
        project kept in a subfolder. Empty when those rules ignore the project itself: git tracks none of
        it then, and they would hide every file."""
        if (self.root / ".git").exists():
            return []
        top = next((folder for folder in self.root.parents if (folder / ".git").exists()), None)
        if top is None:
            return []
        layers = []
        for folder in reversed([parent for parent in self.root.parents if parent == top or top in parent.parents]):
            lines = _read_lines(folder / ".git" / "info" / "exclude") if folder == top else []
            rules = compile_patterns(lines + _read_lines(folder / ".gitignore"))
            if rules:
                layers.append((self.root.relative_to(folder).as_posix(), rules))
        for depth in range(1, len(self.root.relative_to(top).parts) + 1):
            part = top.joinpath(*self.root.relative_to(top).parts[:depth])
            ignored = False
            for inner, rules in layers:
                folder = self.root.parents[len(inner.split("/")) - 1]
                if folder in part.parents:
                    for rule in rules:
                        if rule.matches(part.relative_to(folder).as_posix(), True):
                            ignored = not rule.negate
            if ignored:
                return []
        return [] if layers and self._hide_everything(layers) else layers

    def _hide_everything(self, layers: List[Tuple[str, List[Rule]]]) -> bool:
        """True when the rules above the project match all of its files (``app/*``, ``*.*``), as if it were ignored."""
        def ignored(path: str, is_dir: bool) -> bool:
            result = False
            for inner, rules in layers:
                for rule in rules:
                    if rule.matches(f"{inner}/{path}", is_dir):
                        result = not rule.negate
            return result

        seen = 0
        for folder, folders, files in os.walk(self.root):
            base = Path(folder).relative_to(self.root).as_posix()
            prefix = "" if base == "." else f"{base}/"
            folders[:] = [name for name in folders if name not in (".git", "node_modules") and not ignored(prefix + name, True)]
            if any(not ignored(prefix + name, False) for name in files):
                return False
            seen += 1
            if seen > 2000:
                return False
        return True

    def _rules_for_base(self, base: str) -> List[Rule]:
        """Rules of the .gitignore in directory ``base`` (relative, '' = root)."""
        if not self.gitignore:
            return []
        cached = self._gitignore_rules.get(base)
        if cached is not None:
            return cached
        folder = self.root / base if base else self.root
        lines: List[str] = []
        if not base:
            exclude = self.root / ".git" / "info" / "exclude"
            if exclude.is_file():
                lines.extend(_read_lines(exclude))
        ignore = folder / ".gitignore"
        if ignore.is_file():
            lines.extend(_read_lines(ignore))
        rules = compile_patterns(lines)
        self._gitignore_rules[base] = rules
        return rules

    def _match_both(self, rel: str, is_dir: bool, gitignore: bool = True) -> Tuple[bool, bool]:
        """Return ``(excluded_with_gitignore, excluded_without_gitignore)`` in one pass."""
        by_default = False
        for rule in self._base_rules:
            if rule.matches(rel, is_dir):
                by_default = not rule.negate
        if by_default and is_dir and self._is_source_folder(rel):
            by_default = False
        with_ignore = by_default
        if gitignore:
            name = rel.rpartition("/")[2].lower()
            parts = rel.split("/")
            layers = [(f"{inner}/{rel}", rules) for inner, rules in self._outer_rules]
            layers += [("/".join(parts[depth:]), self._rules_for_base("/".join(parts[:depth]))) for depth in range(len(parts))]
            for sub, rules in layers:
                for rule in rules:
                    if not rule.matches(sub, is_dir):
                        continue
                    if rule.negate and by_default and is_dir and (rule.wildcard or name in THIRD_PARTY_DIRS):
                        continue  # "!*/" answers an earlier "*": it says nothing about the shared defaults
                    with_ignore = not rule.negate
        without_ignore = by_default
        for rule in self._user_rules:
            if rule.matches(rel, is_dir):
                val = not rule.negate
                with_ignore = val
                without_ignore = val
        return with_ignore, without_ignore

    def _match(self, rel: str, is_dir: bool, gitignore: bool) -> bool:
        """The last matching rule for ``rel`` itself; ``gitignore`` False leaves that layer out."""
        with_ignore, without_ignore = self._match_both(rel, is_dir, gitignore=gitignore)
        return with_ignore if gitignore else without_ignore

    def _dir_entries(self, folder: Path) -> Tuple[Set[str], Set[str], bool]:
        """Cached ``(all_entry_names, file_names, fold)`` for ``folder`` using a single ``os.scandir`` call.
        ``fold``: the folder ignores case (``ignores_case``), and the names are in lower case."""
        cached = self._dir_entries_cache.get(folder)
        if cached is not None:
            return cached
        all_names: Set[str] = set()
        file_names: Set[str] = set()
        try:
            with os.scandir(str(folder)) as it:
                for entry in it:
                    all_names.add(entry.name)
                    try:
                        if entry.is_file():
                            file_names.add(entry.name)
                    except OSError:
                        pass
        except OSError:
            pass
        fold = ignores_case(folder, all_names)
        if fold:
            all_names, file_names = {name.lower() for name in all_names}, {name.lower() for name in file_names}
        result = (all_names, file_names, fold)
        self._dir_entries_cache[folder] = result
        return result

    def _is_source_folder(self, rel: str) -> bool:
        """True when a folder the defaults exclude by an ambiguous name (``src/commands/build``) holds source code.

        A tool writes ``build/``, ``dist/``, ``coverage/`` or ``vendor/`` next to the manifest of its package
        or into a folder of served assets. At the project root the name decides, as documented.
        """
        parent, _, name = rel.rpartition("/")
        if not parent or name.lower() not in AMBIGUOUS_DIRS:
            return False
        if ASSET_DIRS.intersection(parent.lower().split("/")):
            return False
        rel_dir = self.root / rel
        rel_all, _, fold = self._dir_entries(rel_dir)
        for index in OUTPUT_INDEXES:
            key = index.lower() if fold else index
            if "/" in index:
                if (rel_dir / index).exists():
                    return False
            elif key in rel_all and (rel_dir / index).exists():
                return False
        _, parent_files, fold = self._dir_entries(self.root / parent)
        return not any((manifest.lower() if fold else manifest) in parent_files for manifest in PACKAGE_MANIFESTS)

    def _is_tracked(self, rel: str, is_dir: bool) -> bool:
        """True for a file that git tracks and for a folder that holds one (git runs once, when first needed)."""
        if self._tracked is None:
            listed = _tracked_files(self.root)
            if listed is None:
                self.tracked_unknown = any((folder / ".git").exists() for folder in (self.root, *self.root.parents))
            files = {_tracked_name(path) for path in listed or ()}
            folders = {path[:end] for path in files for end, char in enumerate(path) if char == "/"}
            self._tracked = (files, folders)
        return _tracked_name(rel) in self._tracked[1 if is_dir else 0]

    def _opened(self, folder: str) -> bool:
        """True inside a folder that .gitignore excludes and that is entered only for the tracked files it holds."""
        cached = self._opened_cache.get(folder)
        if cached is None:
            with_ignore, without_ignore = self._match_both(folder, True, True)
            cached = self._opened(folder.rpartition("/")[0]) or (
                with_ignore and not without_ignore and self._is_tracked(folder, True))
            self._opened_cache[folder] = cached
        return cached

    def _decide(self, rel: str, is_dir: bool) -> bool:
        if not self.gitignore:
            return self._match(rel, is_dir, False)
        with_ignore, without_ignore = self._match_both(rel, is_dir, True)
        if with_ignore:
            # git ignores only what it does not track: for a tracked path the .gitignore layer does not count.
            return without_ignore or not self._is_tracked(rel, is_dir)
        return self._opened(rel.rpartition("/")[0]) and not self._is_tracked(rel, is_dir)

    # -- queries ---------------------------------------------------------
    def relative(self, path: Path | str) -> Optional[str]:
        """Path relative to the project root (posix), or None when outside it."""
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        try:
            rel = candidate.relative_to(self.root)
        except ValueError:
            try:
                rel = candidate.resolve().relative_to(self.root)
            except (ValueError, OSError):
                return None
        text = rel.as_posix()
        return "" if text == "." else text

    def _dir_excluded(self, rel: str) -> bool:
        cached = self._dir_cache.get(rel)
        if cached is None:
            cached = self._decide(rel, True)
            self._dir_cache[rel] = cached
        return cached

    def excluded_rel(self, rel: str, is_dir: bool) -> bool:
        """True when ``rel`` (posix, relative to the root) or one of its parents is excluded."""
        if not rel:
            return False
        parts = rel.split("/")
        for depth in range(1, len(parts)):
            if self._dir_excluded("/".join(parts[:depth])):
                return True
        return self._dir_excluded(rel) if is_dir else self._decide(rel, False)

    def is_excluded(self, path: Path | str, is_dir: Optional[bool] = None) -> bool:
        """True when ``path`` (absolute or relative to the root) or one of its parents is excluded.

        Public convenience API: the audits call ``excluded_rel`` (they already hold the posix
        relative path); this wrapper takes any path, finds out whether it is a folder when
        ``is_dir`` is None, and is what the regression tests use. Keep it.
        """
        rel = self.relative(path)
        if rel is None:
            return False
        if is_dir is None:
            is_dir = (self.root / rel).is_dir() if rel else True
        return self.excluded_rel(rel, is_dir)

    def walk(self, start: Path | str | None = None,
             onerror: Optional[Callable[[OSError], None]] = None) -> Iterator[Path]:
        """Yield every non-excluded file under ``start`` (default: the root), sorted.

        ``onerror`` receives the error of a folder that cannot be listed (``os.walk``);
        without it such a folder is skipped.
        """
        top = Path(start) if start is not None else self.root
        if not top.is_absolute():
            top = self.root / top
        top_rel = self.relative(top)
        if top_rel is None or (top_rel and self.excluded_rel(top_rel, True)):
            return
        for current, dirs, files in os.walk(str(top), onerror=onerror):
            current_rel = self.relative(current) or ""
            prefix = f"{current_rel}/" if current_rel else ""
            dirs[:] = sorted(d for d in dirs if not self._dir_excluded(prefix + d))
            for name in sorted(files):
                if not self._decide(prefix + name, False):
                    yield Path(current) / name

    def describe(self) -> str:
        """One line for the audit header."""
        extras = []
        if self.gitignore:
            self._is_tracked("", False)
            extras.append(".gitignore (git did not list the tracked files: a versioned file that it ignores is not read)"
                          if self.tracked_unknown else ".gitignore")
        if self.config_file is not None:
            extras.append(USER_IGNORE_FILE)
        if self.user_patterns:
            extras.append(f"{len(self.user_patterns)} user pattern(s)")
        return "Excluded: defaults" + ("".join(f" + {item}" for item in extras))


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def add_exclusion_arguments(parser) -> None:
    """Add ``--exclude`` (repeatable) and ``--no-gitignore`` to an argparse parser."""
    parser.add_argument(
        "--exclude", action="append", default=[], metavar="PATTERN",
        help="Exclude paths matching this .gitignore-style pattern, relative to the project "
             f"root (repeatable; also read from {USER_IGNORE_FILE})",
    )
    parser.add_argument(
        "--no-gitignore", action="store_true",
        help="Do not read the project's .gitignore files",
    )


def path_filter_from_args(root: Path | str, args, **kwargs) -> PathFilter:
    return PathFilter(
        root,
        user_patterns=list(getattr(args, "exclude", None) or []),
        gitignore=not getattr(args, "no_gitignore", False),
        **kwargs,
    )


# --------------------------------------------------------------------------
# Reading sources and server-rendered templates
# --------------------------------------------------------------------------

def text_encoding(path: Path | str) -> str:
    """``utf-16`` for a file that starts with its byte order mark (``>`` of Windows PowerShell 5.1), else UTF-8."""
    with open(path, "rb") as handle:
        return "utf-16" if handle.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"


def read_text(path: Path | str) -> str:
    """Read a source file as UTF-8, or as UTF-16 with a BOM (BOM stripped), never failing on odd bytes."""
    with open(path, "rb") as handle:
        data = handle.read()
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return data.decode(encoding, errors="replace").replace("\r\n", "\n").replace("\r", "\n")


_PHP_OPEN = re.compile(r"<\?(?:php\b|=)?", re.IGNORECASE)
_HEREDOC = re.compile(r"<<<[ \t]*([\"']?)([A-Za-z_]\w*)\1[^\n]*\n")
_BLADE_COMMENT = re.compile(r"\{\{--.*?--\}\}", re.DOTALL)
_MARKUP_TAG = re.compile(r"<(?:!doctype\b|[A-Za-z][\w:.-]*(?=[\s/>]))", re.IGNORECASE)


def _skip_quoted(text: str, i: int) -> int:
    quote = text[i]
    i += 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == quote:
            return i + 1
        i += 1
    return len(text)


def _php_block_end(text: str, i: int) -> int:
    """Index just after the ``?>`` closing the PHP block that starts at ``i``."""
    n = len(text)
    while i < n:
        if text.startswith("?>", i):
            return i + 2
        char = text[i]
        if char in "'\"`":
            i = _skip_quoted(text, i)
        elif text.startswith("<<<", i):
            match = _HEREDOC.match(text, i)
            if not match:
                i += 3
                continue
            closing = re.compile(r"^[ \t]*" + re.escape(match.group(2)) + r"\b", re.MULTILINE)
            found = closing.search(text, match.end())
            i = found.end() if found else n
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        elif char == "#" or text.startswith("//", i):
            while i < n and text[i] != "\n" and not text.startswith("?>", i):
                i += 1
        else:
            i += 1
    return n


def mask_server_code(text: str) -> str:
    """Replace PHP blocks with ``{...}`` (keeping line numbers) and drop Blade comments."""
    text = _BLADE_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    out: List[str] = []
    pos = 0
    while True:
        match = _PHP_OPEN.search(text, pos)
        if not match:
            out.append(text[pos:])
            break
        out.append(text[pos:match.start()])
        end = _php_block_end(text, match.end())
        out.append(SERVER_CODE_MARKER + "\n" * text.count("\n", match.start(), end))
        pos = end
    return "".join(out)


def is_server_template_suffix(path: Path | str) -> bool:
    return Path(path).suffix.lower() in SERVER_TEMPLATE_SUFFIXES


def has_markup(text: str) -> bool:
    """True when the text contains an HTML/XML tag (call it on masked text)."""
    return _MARKUP_TAG.search(text) is not None


_ASTRO_CODE = re.compile(r"\A\ufeff?\s*---[ \t]*\n.*?\n---[ \t]*(?=\n|\Z)", re.DOTALL)


def read_markup_source(path: Path | str) -> Optional[str]:
    """Source of a page-like file, with server code masked.

    Returns None for a ``.php``/``.phtml`` file that holds no markup once its
    PHP code is removed (a controller, model or config file, not a view).
    """
    text = read_text(path)
    if not is_server_template_suffix(path):
        # The code block that opens an Astro file is no markup.
        return _ASTRO_CODE.sub(lambda code: re.sub(r"[^\n]", " ", code.group()), text) if Path(path).suffix.lower() == ".astro" else text
    masked = mask_server_code(text)
    return masked if has_markup(masked) else None


# --------------------------------------------------------------------------
# Dependency manifests and lock files
# --------------------------------------------------------------------------

class Ecosystem(NamedTuple):
    """One package ecosystem: the manifests that declare dependencies, and any one of the files that lock them."""

    key: str
    label: str
    manifests: Tuple[str, ...]
    locks: Tuple[str, ...]


# The only table of manifests and lock files: security_scan.py and dependency_analyzer.py both read it.
DEPENDENCY_ECOSYSTEMS: Tuple[Ecosystem, ...] = (
    Ecosystem("node", "JavaScript", ("package.json",),
              ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb")),
    Ecosystem("python", "Python", ("pyproject.toml", "setup.py", "setup.cfg", "requirements.in"),
              ("poetry.lock", "uv.lock", "pdm.lock", "pylock.toml", "Pipfile.lock", "requirements.txt",
               "requirements.lock", "requirements-lock.txt", "requirements/base.txt", "requirements/main.txt",
               "requirements/prod.txt", "requirements/production.txt")),
    Ecosystem("pipenv", "Python/Pipenv", ("Pipfile",), ("Pipfile.lock",)),
    Ecosystem("php", "PHP", ("composer.json",), ("composer.lock",)),
    Ecosystem("ruby", "Ruby", ("Gemfile",), ("Gemfile.lock",)),
    Ecosystem("rust", "Rust", ("Cargo.toml",), ("Cargo.lock",)),
    Ecosystem("go", "Go", ("go.mod",), ("go.sum",)),
)
DEPENDENCY_MANIFESTS: Tuple[str, ...] = tuple(name for eco in DEPENDENCY_ECOSYSTEMS for name in eco.manifests)
NODE_DEPENDENCY_SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
_REQUIREMENTS_NAME = re.compile(r"(?:^|[-_.])requirements[^/\\]*\.txt$", re.IGNORECASE)


def is_requirements_file(path: Path | str) -> bool:
    """A pip requirements file: ``requirements*.txt``, ``dev-requirements.txt`` or ``requirements/*.txt``."""
    path = Path(path)
    return bool(_REQUIREMENTS_NAME.search(path.name)) or (
        path.suffix.lower() == ".txt" and path.parent.name.lower() == "requirements")


def requirement_lines(text: str) -> List[str]:
    """The requirements of a pip requirements file: no comments, no options (``-r``, ``-c``, ``-e``, ``--hash``)."""
    lines = []
    for raw in re.sub(r"\\\r?\n", " ", text).splitlines():
        line = re.sub(r"(?:^|\s)#.*$", "", raw).strip()  # as pip: "#" starts a comment after white space
        if line and not line.startswith("-"):
            lines.append(re.split(r"\s--", line, maxsplit=1)[0].strip())
    return lines


# One line of a pyproject.toml: a table header, or the key of a value (a list item such as "requests>=2" is neither).
_TOML_LINE = re.compile(
    r"^[ \t]*(?:\[\[?(?P<table>[^\[\]\n]+)\]\]?[ \t]*(?:#[^\n]*)?$"
    r"|(?P<key>(?:[\w-]+|\"[^\"\n]*\"|'[^'\n]*')(?:[ \t]*\.[^=\n]*)?)[ \t]*=[ \t]*(?P<value>\S?))", re.MULTILINE)
_TOML_TEXT_BLOCK = re.compile(r"\"\"\".*?\"\"\"|\'\'\'.*?\'\'\'", re.DOTALL)
_DEPENDENCY_TABLES = ("project.optional-dependencies", "dependency-groups", "tool.poetry.dev-dependencies",
                      "tool.poetry.group", "tool.poetry.dependencies")


def _pyproject_declares_by_lines(text: str) -> bool:
    """The answer of ``_pyproject_declares`` where ``tomllib`` is missing (Python 3.9 and 3.10)."""
    text = _TOML_TEXT_BLOCK.sub('""', text)
    table = ""
    for match in _TOML_LINE.finditer(text):
        name = re.sub(r"[\s\"']", "", match.group("table") or match.group("key"))
        if match.group("table") is not None:
            path = table = name
        else:
            path = f"{table}.{name}" if table else name
        parent = next((item for item in _DEPENDENCY_TABLES if path.startswith(item + ".")), None)
        if parent and path.lower() != "tool.poetry.dependencies.python":  # Python itself is no dependency
            return True
        if match.group("table") is not None or path not in ("project.dependencies", *_DEPENDENCY_TABLES):
            continue
        inside = re.sub(r"^(?:\s|#[^\n]*)+", "", text[match.end("value"):])  # what follows the "[" or "{"
        if inside[:1] in ("]", "}"):
            continue
        if path != "tool.poetry.dependencies" or any(
                item.lower() != "python" for item in re.findall(r"([\w.-]+)[\"']?\s*=", inside.partition("\n")[0])):
            return True
    return False


def _pyproject_declares(text: str) -> bool:
    try:
        import tomllib  # Python 3.11+
    except ImportError:
        return _pyproject_declares_by_lines(text)
    data = tomllib.loads(text)
    table = data.get("project") if isinstance(data.get("project"), dict) else {}
    if table.get("dependencies") or table.get("optional-dependencies") or data.get("dependency-groups"):
        return True
    tool = data.get("tool") if isinstance(data.get("tool"), dict) else {}
    poetry = tool.get("poetry") if isinstance(tool.get("poetry"), dict) else {}
    poetry_deps = poetry.get("dependencies") if isinstance(poetry.get("dependencies"), dict) else {}
    return bool(any(key.lower() != "python" for key in poetry_deps) or poetry.get("dev-dependencies") or poetry.get("group"))


def _setup_py_declares(text: str) -> bool:
    names = {"install_requires", "extras_require"}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.keyword):
            empty = isinstance(node.value, (ast.List, ast.Tuple)) and not node.value.elts or (
                isinstance(node.value, ast.Dict) and not node.value.keys)
            if node.arg is None or (node.arg in names and not empty):  # arg None: setup(**options), unknown
                return True
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in names:
            return True  # {"install_requires": [...]} or options["install_requires"] = ...
    return False


def _setup_cfg_declares(text: str) -> bool:
    parser = configparser.RawConfigParser(strict=False)
    parser.read_string(text)
    return bool(
        parser.get("options", "install_requires", fallback="").strip()
        or (parser.has_section("options.extras_require") and parser.items("options.extras_require"))
    )


def _composer_declares(text: str) -> bool:
    data = json.loads(text)
    if not isinstance(data, dict):
        return True
    if data.get("type") not in (None, "project"):
        return False  # a published package (library, plugin, bundle, ...): Composer ignores its lock file
    # Packages are vendor/name; php, ext-*, lib-* and composer-*-api are the platform, never locked.
    return any("/" in str(name) for key in ("require", "require-dev") if isinstance(data.get(key), dict) for name in data[key])


def _go_mod_declares(text: str) -> bool:
    """True when a module that is not replaced by a local folder is required (only those reach go.sum)."""
    required, local, block = set(), set(), ""
    for raw in text.splitlines():
        words = raw.split("//", 1)[0].split()
        if not words:
            continue
        if words[-1].endswith("("):
            block = words[0].rstrip("(")
            continue
        if words[0] == ")":
            block = ""
            continue
        directive, args = (block, words) if block else (words[0], words[1:])
        if directive == "require" and args:
            required.add(args[0].strip('"'))
        elif directive == "replace" and "=>" in args[:-1] and args[args.index("=>") + 1].startswith((".", "/")):
            local.add(args[0].strip('"'))
    return bool(required - local)


def _package_json_declares(text: str) -> bool:
    data = json.loads(text)
    if not isinstance(data, dict):
        return True
    return any(isinstance(data.get(key), dict) and data[key] for key in NODE_DEPENDENCY_SECTIONS)


_DECLARES: Dict[str, Callable[[str], bool]] = {
    "package.json": _package_json_declares,
    "pyproject.toml": _pyproject_declares,
    "setup.py": _setup_py_declares,
    "setup.cfg": _setup_cfg_declares,
    "requirements.in": lambda text: bool(requirement_lines(text)),
    "composer.json": _composer_declares,
    "go.mod": _go_mod_declares,
}


def declares_dependencies(manifest: Path | str) -> bool:
    """False only when the manifest declares nothing a lock file would hold.

    A ``pyproject.toml`` or ``setup.cfg`` that only configures tools, a ``go.mod`` without
    ``require`` and a ``package.json`` without dependencies need no lock file. A manifest that
    cannot be read or parsed answers True, and so do the ones that are not analysed.
    """
    check = _DECLARES.get(Path(manifest).name)
    if check is None:
        return True
    try:
        return check(read_text(manifest))
    except (OSError, ValueError, SyntaxError, RecursionError, configparser.Error):  # JSON and TOML errors are ValueError
        return True


def workspace_root(folder: Path) -> Path:
    """The npm, Yarn or pnpm workspace that holds ``folder``, inside the same repository; else ``folder``."""
    for inner, parent in zip((folder, *folder.parents), folder.parents):
        if (inner / ".git").exists():
            break
        try:
            package = json.loads(read_text(parent / "package.json"))
        except (OSError, ValueError, RecursionError):
            package = None
        workspaces = package.get("workspaces") if isinstance(package, dict) else None
        patterns = workspaces.get("packages") if isinstance(workspaces, dict) else workspaces
        if is_workspace_member(folder.relative_to(parent).as_posix(), patterns) or is_workspace_member(folder.relative_to(parent).as_posix(), pnpm_packages(parent)):
            return workspace_root(parent)  # a member may have members of its own (a worktree of Yarn)
    return folder


def package_manifests(root: Path) -> List[Path]:
    """The ``package.json`` of ``root`` and those of the folders below it, installed packages left out."""
    found = [root / "package.json"]
    for current, folders, files in os.walk(str(root)):
        folders[:] = sorted(name for name in folders if name != "node_modules" and not name.startswith("."))
        if "package.json" in files and Path(current) != root:
            found.append(Path(current) / "package.json")
    return found


def yaml_flow_items(text: str) -> List[str]:
    """The items of a YAML list written between brackets, which may have comments and commas between quotes (``"{apps,packages}/*"``)."""
    return re.findall(r"\"[^\"]*\"|'[^']*'|[^\s,][^,]*", re.sub(r"(?<!\S)#.*", "", text))


def pnpm_packages(folder: Path) -> Optional[List[str]]:
    """The ``packages`` of ``pnpm-workspace.yaml``; only the root when it lists none, None without the file."""
    try:
        text = read_text(folder / "pnpm-workspace.yaml")
    except (OSError, ValueError):
        return None
    block = re.search(r"^packages:[ \t]*(?:\[([^\]]*)\]|(?:#[^\n]*)?\n((?:[ \t]*(?:-[^\n]*|#[^\n]*)?(?:\n|\Z))*))", text, re.MULTILINE)
    if block is None:
        return []
    if block.group(1) is not None:
        items = yaml_flow_items(block.group(1))
    else:
        items = [re.sub(r"\s#.*", "", line.strip()[1:]) for line in block.group(2).split("\n") if line.strip().startswith("-")]
    return [item.strip().strip("\"'") for item in items if item.strip()]


def _without_braces(glob: str) -> List[str]:
    """``{apps,packages}/*`` as ``apps/*`` and ``packages/*``; a glob with too many combinations stays as it is."""
    globs = [glob]
    while len(globs) < 100:
        found = next(((item, match) for item in globs for match in [re.search(r"\{([^{}]*,[^{}]*)\}", item)] if match), None)
        if not found:
            break
        item, match = found
        globs.remove(item)
        globs += [item[:match.start()] + part + item[match.end():] for part in match.group(1).split(",")]
        globs = list(dict.fromkeys(globs))
    return globs


def workspace_folders(root: Path, patterns: Sequence[str]) -> List[Path]:
    """The folders with a package.json that the workspace patterns take (``packages/@acme/*``, ``libs/**``)."""
    def inside(folder: Path) -> List[Path]:
        try:
            return sorted(path for path in folder.iterdir() if path.is_dir() and not path.is_symlink()
                          and path.name != "node_modules" and not path.name.startswith("."))
        except OSError:
            return []

    found: Dict[Path, None] = {}
    for glob in [glob for pattern in patterns if not pattern.startswith("!") for glob in _without_braces(pattern)]:
        folders = [root]
        for part in [part for part in glob.split("/") if part not in ("", ".")]:
            if part == "**":
                deep = list(folders)
                for folder in deep:  # the loop also reads the folders that it adds
                    if len(folder.relative_to(root).parts) < 6:
                        deep += inside(folder)
                folders = deep
            else:
                folders = [path for folder in folders for path in inside(folder) if fnmatch.fnmatchcase(path.name, part)]
        found.update(dict.fromkeys(path for path in folders if path != root and (path / "package.json").is_file()))
    return [path for path in found if is_workspace_member(path.relative_to(root).as_posix(), list(patterns))]


def is_workspace_member(path: str, patterns: object) -> bool:
    """True when the workspace patterns take the folder ``path`` (relative to the workspace) and none leaves it out."""
    if not isinstance(patterns, list):
        return False
    globs = [glob for pattern in patterns if isinstance(pattern, str) for glob in _without_braces(pattern)]
    def matches(items: List[str]) -> bool:
        # ``libs/**`` takes ``libs`` too, and ``!libs/**`` leaves it out
        items = [part for item in items for part in (item, re.sub(r"/\*\*/?$", "", item))]
        return any(rule.matches(path, True) for rule in compile_patterns("/" + re.sub(r"^(?:\./|/)", "", item) for item in items))
    return matches([item for item in globs if not item.startswith("!")]) and not matches([item[1:] for item in globs if item.startswith("!")])


def _text_of(path: Path) -> str:
    try:
        return read_text(path)
    except (OSError, ValueError):
        return ""


def _has_its_own_lock(folder: Path, workspace: Path) -> bool:
    """True when the package manager reads the lock file of ``folder``, a member of ``workspace``, and not the one of the workspace.

    Yarn 2 and later takes a member with a ``yarn.lock`` for another project; pnpm writes one lock file for each
    member when ``sharedWorkspaceLockfile`` is false. For the others that file is a leftover from before the workspace.
    """
    if (folder / "yarn.lock").exists() and re.search(r"^__metadata:", _text_of(workspace / "yarn.lock"), re.M):
        return True
    return (folder / "pnpm-lock.yaml").exists() and bool(
        re.search(r"^sharedWorkspaceLockfile:[ \t]*false\b", _text_of(workspace / "pnpm-workspace.yaml"), re.M)
        or re.search(r"^[ \t]*shared-workspace-lockfile[ \t]*=[ \t]*false\b", _text_of(workspace / ".npmrc"), re.M))


def find_locks(folder: Path, root: Path, names: Sequence[str]) -> Tuple[Path, List[str]]:
    """The folder whose lock files hold the dependencies of ``folder``, and their names (none: ``folder`` itself).

    For a member of a JavaScript workspace, that workspace; else ``folder`` or the nearest parent inside ``root``.
    """
    if "package-lock.json" in names:
        root = workspace_root(root)
        workspace = workspace_root(folder)
        if workspace != folder and (workspace == root or root in workspace.parents) and not _has_its_own_lock(folder, workspace):
            locks = [name for name in names if (workspace / name).exists()]
            if locks:
                return workspace, locks
    for place in (folder, *folder.parents):
        locks = [name for name in names if (place / name).exists()]
        if locks:
            return place, locks
        if place == root or root not in place.parents:
            break
    return folder, []


def lock_files(folder: Path, root: Path, names: Sequence[str]) -> List[str]:
    """Names of the lock files that hold the dependencies of ``folder``: see ``find_locks``."""
    return find_locks(folder, root, names)[1]


def unlocked_manifest(folder: Path, ecosystem: Ecosystem, root: Optional[Path] = None) -> Optional[str]:
    """The manifest of ``folder`` that declares dependencies while no lock file holds them, or None.

    ``root`` is the project folder where the search for a lock file in the parents stops
    (default: ``folder`` itself).
    """
    declaring = next((name for name in ecosystem.manifests
                      if (folder / name).is_file() and declares_dependencies(folder / name)), None)
    if declaring is None or lock_files(folder, root or folder, ecosystem.locks):
        return None
    return declaring


def has_dependency_manifest(folder: Path) -> bool:
    """True when ``folder`` holds a manifest of the table or a pip requirements file (``requirements/*.txt`` included)."""
    if any((folder / name).is_file() for name in DEPENDENCY_MANIFESTS):
        return True
    return any(is_requirements_file(path) and path.is_file()
               for pattern in ("*.txt", "requirements/*.txt") for path in folder.glob(pattern))


# --------------------------------------------------------------------------
# External commands
# --------------------------------------------------------------------------

PIPE_GRACE_SECONDS = 5   # bounded wait for the output pipes once the process ended or was killed
TREE_KILL_SECONDS = 20   # bounded wait for the tool that kills the process tree
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_CMD_METACHARACTERS = frozenset("&|<>^()")
# Expanded by cmd.exe inside double quotes too (%VAR%, !VAR! with delayed expansion), or able to
# close the quotes ("): an argument of a .cmd/.bat that holds one cannot be passed safely.
_CMD_UNQUOTABLE = frozenset('%!"\r\n')


# cmd.exe also looks in the current directory first: npm.cmd or tsc.cmd that starts a bare ``node`` would
# run a ``node.cmd`` of the audited project. Added to the environment of the tools an audit runs on its own
# account; not to the project's own scripts, which may rely on that lookup.
NO_CWD_LOOKUP: Mapping[str, str] = {"NoDefaultCurrentDirectoryInExePath": "1"}
_STARTABLE = (".com", ".exe", ".bat", ".cmd")


def which_in(folder: Path | str, name: str) -> Optional[str]:
    """Path of the executable ``name`` inside ``folder`` and nowhere else, or None.

    ``shutil.which`` is not used in the audits: on Windows it looks in the current directory
    first, also when it gets a ``path``, so an ``npm.cmd`` committed in the audited project
    replaced the real one.
    """
    names = [name]
    if os.name == "nt":
        allowed = [ext.lower() for ext in os.environ.get("PATHEXT", "").split(os.pathsep) if ext.lower() in _STARTABLE]
        extensions = allowed or list(_STARTABLE)
        names = [name] if name.lower().endswith(tuple(extensions)) else []  # node_modules/.bin/tsc is a shell script
        names += [name + ext for ext in extensions]
    for candidate in names:
        path = os.path.join(str(folder), candidate)
        try:
            st = os.stat(path)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode) and (os.name == "nt" or os.access(path, os.X_OK)):
            return path
    return None


def which(name: str) -> Optional[str]:
    """Absolute path of the executable ``name`` on PATH (``npm`` -> ``npm.cmd`` on Windows), or None.

    Never the current directory: only the absolute folders of PATH are searched (see ``which_in``).
    """
    for folder in os.environ.get("PATH", os.defpath).split(os.pathsep):
        folder = folder.strip('"')
        found = which_in(folder, name) if os.path.isabs(folder) else None
        if found:
            return found
    return None


def venv_folders(project_path: Path) -> List[Path]:
    """The virtual environments (``.venv``, ``venv``) of the project and, for a folder of a repository
    (``backend/`` of a monorepo), of the folders above it up to the root of the repository."""
    folders = [project_path]
    root = next((folder for folder in (project_path, *project_path.parents) if (folder / ".git").exists()), None)
    if root is not None:
        folders += [folder for folder in project_path.parents if folder == root or root in folder.parents]
    return [folder / name for folder in folders for name in (".venv", "venv") if (folder / name).is_dir()]


def local_bin(project_path: Path, name: str) -> Optional[str]:
    """node_modules/.bin executable of the project or of a parent folder (workspaces hoist
    dependencies, and npm itself looks there); never downloads with npx."""
    for parent in (project_path, *project_path.parents):
        found = which_in(parent / "node_modules" / ".bin", name)
        if found:
            return found
    return None


class UnsafeCommandLine(OSError):
    """An argument that cmd.exe would interpret, given to a .cmd/.bat: the command is not started."""


def batch_file(cmd: Sequence[str]) -> bool:
    """True when the executable of ``cmd`` is a Windows batch file (``npm.cmd``, ``runtests.bat``)."""
    return bool(cmd) and Path(str(cmd[0])).suffix.lower() in (".cmd", ".bat")


def past_batch_file(cmd: Sequence[str]) -> Optional[List[str]]:
    """``prettier.cmd --check "!dist/**"`` as ``node prettier.cjs --check "!dist/**"``: what the file that npm, pnpm and
    Yarn write in node_modules/.bin starts, for the arguments that cmd.exe would expand. None when there is no need or
    the file is another."""
    if not batch_file(cmd) or not any(_CMD_UNQUOTABLE.intersection(str(arg)) for arg in cmd):
        return None
    found = re.search(r'"%(?:~dp0|dp0%)\\?([^"%]+)"\s+%\*', _text_of(Path(str(cmd[0]))))
    script = Path(os.path.normpath(Path(str(cmd[0])).parent / found.group(1).replace("\\", "/"))) if found else None
    node = which("node")
    if not script or not node or not script.is_file() or batch_file([node]):
        return None
    if not re.fullmatch(r"\.[cm]?js", script.suffix.lower()):
        try:
            with open(script, "rb") as handle:
                head = handle.read(256).decode("utf-8-sig", errors="replace")
        except OSError:
            return None
        if not re.match(r"#!.*\bnode\b", head):  # turbo/bin/turbo has no ".js"
            return None
    return [node, str(script), *(str(arg) for arg in cmd[1:])]


def unsafe_batch_argument(cmd: Sequence[str]) -> Optional[str]:
    """The first word of a batch-file command (its path included) that cmd.exe would expand even
    quoted, or None (also when ``run_external`` starts it without cmd.exe)."""
    if not batch_file(cmd) or past_batch_file(cmd):
        return None
    return next((str(arg) for arg in cmd if _CMD_UNQUOTABLE.intersection(str(arg))), None)


class CommandResult(NamedTuple):
    """Outcome of ``run_external``. ``returncode`` is None only when a killed process could not be reaped."""

    returncode: Optional[int]
    stdout: str
    stderr: str
    timed_out: bool


def strip_ansi(text: str) -> str:
    """Remove terminal colour and cursor sequences (some tools colour piped output on Windows)."""
    return _ANSI_ESCAPE.sub("", text)


def command_env(extra: Optional[Mapping[str, str]] = None, unset: Sequence[str] = ()) -> Dict[str, str]:
    """Environment of every external command: non-interactive and without colours."""
    env = {name: value for name, value in os.environ.items() if name not in unset}
    if not env.get("CI"):
        env["CI"] = "1"  # vitest, jest, react-scripts, npx: run once, no watch mode, no prompt
    env["NO_COLOR"] = "1"
    env["FORCE_COLOR"] = "0"
    if extra:
        env.update(extra)
    return env


def windows_command_line(args: Sequence[str]) -> str:
    """Command line for a ``.cmd``/``.bat`` shim: also quotes arguments holding cmd.exe metacharacters.

    ``subprocess.list2cmdline`` quotes only white space, so ``http://host/?a=1&b=2`` given to
    ``lighthouse.cmd`` was cut at the ``&`` by cmd.exe, which then ran ``b=2 ...`` as a command.
    """
    parts: List[str] = []
    for arg in args:
        quoted = subprocess.list2cmdline([arg])
        if quoted == arg and _CMD_METACHARACTERS.intersection(arg):
            trailing = len(arg) - len(arg.rstrip("\\"))
            quoted = '"' + arg + "\\" * trailing + '"'
        parts.append(quoted)
    return " ".join(parts)


def _descendant_pids(pid: int) -> List[int]:
    """POSIX: every descendant of ``pid``, read from ``ps`` (best effort; [] when ps is missing)."""
    try:
        listing = subprocess.run(
            ["ps", "-A", "-o", "pid=", "-o", "ppid="], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=5, check=False,
        ).stdout.decode("ascii", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    children: Dict[int, List[int]] = {}
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            children.setdefault(int(parts[1]), []).append(int(parts[0]))
    found: List[int] = []
    queue = [pid]
    while queue:
        for child in children.get(queue.pop(), []):
            if child not in found:
                found.append(child)
                queue.append(child)
    return found


_LANGUAGE = re.compile(r"^/[A-Za-z]{2}(?:[-_][A-Za-z]{4})?(?:[-_](?:[A-Za-z]{2,4}|\d{3}))?(?=/|$)")  # /pt-BR, /zh-Hant-TW, /es-419


def _page_address(url: str) -> Tuple[str, Optional[int], str, str]:
    """(host, port, path, route of a hash router) of a URL, each in the one spelling that ``leads_elsewhere`` compares."""
    parts = urlsplit(url)
    host = re.sub(r"^www\.", "", parts.hostname or "")
    try:
        host = host.encode("idna").decode("ascii")  # a browser answers with the punycode name
    except UnicodeError:
        pass
    fragment = parts.fragment.split("?")[0].lstrip("!")
    path, route = (re.sub(r"/(?:index\.html?)?$", "", posixpath.normpath(re.sub(r";[^/]*|(?<=/)/+", "", unquote(text))) if text else "")
                   for text in (parts.path, fragment if fragment.startswith("/") else ""))
    return host, parts.port or {"http": 80, "https": 443}.get(parts.scheme), path, route


def leads_elsewhere(url: str, final_url: str) -> bool:
    """True when the browser ended on another page than the one asked for (``/dashboard`` on ``/login``). The same
    page in a language (``/`` on ``/pt-BR``, ``/en/about`` on ``/about`` or on ``/fr/about``), a final slash, https or
    www is not another one. ``#/login`` is the page of a hash router; ``#section`` is a place of the same page."""
    asked, final = _page_address(url), _page_address(final_url)
    if asked[0] != final[0] or (asked[1] != final[1] and urlsplit(url).scheme == urlsplit(final_url).scheme):
        return True
    for one, other in zip(asked[2:], final[2:]):
        if one != other and (not other or _LANGUAGE.sub("", one, count=1) != _LANGUAGE.sub("", other, count=1)):
            return True  # also /me on /: two letters may be a page, not a language
    return False


def kill_pid_tree(pid: int) -> None:
    """Kill the process ``pid`` and every process it started."""
    if os.name == "nt":
        root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
        taskkill = os.path.join(root, "System32", "taskkill.exe")
        try:
            subprocess.run(
                [taskkill if os.path.isfile(taskkill) else "taskkill", "/F", "/T", "/PID", str(pid)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=TREE_KILL_SECONDS, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        # The command leads its own session: its group covers the usual tree. A nested
        # run_external (an audit started by an orchestrator) leads another session, so the
        # descendants are also killed one by one.
        descendants = _descendant_pids(pid)
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
        for one in [*descendants, pid]:
            try:
                os.kill(one, signal.SIGKILL)
            except OSError:
                pass


def kill_process_tree(proc: "subprocess.Popen[bytes]") -> None:
    """Kill ``proc`` and every process it started. Call it only while ``proc`` is not reaped."""
    kill_pid_tree(proc.pid)
    try:
        proc.kill()
    except OSError:
        pass


# The commands run_external is waiting for, in any thread: an orchestrator that runs audits side by side
# is interrupted (Ctrl+C) in its main thread, while each audit is awaited in another one.
_RUNNING: "Set[subprocess.Popen[bytes]]" = set()
_RUNNING_LOCK = threading.Lock()


def kill_running_commands() -> int:
    """Kill the process tree of every command that ``run_external`` is waiting for, in any thread; the number
    killed. Each ``run_external`` then returns as after a command that ended by itself."""
    killed = 0
    with _RUNNING_LOCK:
        for proc in list(_RUNNING):
            # POSIX: while this lock is held the waiting thread cannot reap the process, so its PID cannot
            # pass to another one before the kill (a wait without a time limit holds it until the process
            # ends: then go on without it). Windows keeps the PID for as long as the handle is open.
            reaping = getattr(proc, "_waitpid_lock", None)
            held = reaping is not None and reaping.acquire(timeout=1)
            try:
                if proc.poll() is None:
                    kill_process_tree(proc)
                    killed += 1
            finally:
                if held:
                    reaping.release()
    return killed


def _pump(stream, sink: List[bytes]) -> None:
    """Reader thread: collect a pipe chunk by chunk (so a timeout keeps what was printed)."""
    try:
        descriptor = stream.fileno()
        while True:
            chunk = os.read(descriptor, 65536)
            if not chunk:
                break
            sink.append(chunk)
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass


def _decode_output(chunks: List[bytes]) -> str:
    # Colours are also stripped here: ruff, for one, takes any FORCE_COLOR value ("0" too) as "colour".
    text = strip_ansi(b"".join(list(chunks)).decode("utf-8", errors="replace"))
    return text.replace("\r\n", "\n").replace("\r", "\n")


def run_external(
    cmd: Union[Sequence[str], str],
    cwd: Union[Path, str, None] = None,
    timeout: Optional[float] = None,
    env: Optional[Mapping[str, str]] = None,
    merge_stderr: bool = False,
    unset: Sequence[str] = (),
) -> CommandResult:
    """Run an external command without a shell, never interactive, with a real time limit.

    ``env`` holds extra variables added to ``command_env()``, and ``unset`` names (in upper case) those of
    this process that the command does not get. With ``merge_stderr`` the two
    streams are read as one (in the order the tool wrote them) and ``stderr`` is empty.
    On timeout the whole process tree is killed and the result has ``timed_out`` True and
    the output produced so far. ``OSError`` (``FileNotFoundError`` included) is raised when
    the command cannot start.
    """
    options: Dict[str, object] = {}
    if os.name == "nt" and not isinstance(cmd, str):
        cmd = past_batch_file(cmd) or cmd
    if os.name == "nt" and not isinstance(cmd, str) and batch_file(cmd):
        # A .cmd/.bat runs through cmd.exe, which reads its arguments as a command line:
        # an unquoted "&" in a file name ran a second command. Quote what can be quoted, refuse the rest.
        unsafe = unsafe_batch_argument(cmd)
        if unsafe is not None:
            in_path = unsafe == str(cmd[0])
            word = "the path of the command" if in_path else "argument"
            raise UnsafeCommandLine(
                f"{word} {unsafe!r} holds a character cmd.exe expands even inside quotes "
                f"({''.join(sorted(_CMD_UNQUOTABLE - {chr(13), chr(10)}))} or a line break); "
                f"{Path(str(cmd[0])).name} cannot " + ("run from that folder: rename or move it" if in_path
                                                       else "receive it safely")
            )
        cmd = windows_command_line([str(part) for part in cmd])
    if os.name == "nt":
        options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        options["start_new_session"] = True
    proc = subprocess.Popen(  # an argument list (or a quoted Windows command line), never a shell
        cmd if isinstance(cmd, str) else [str(part) for part in cmd],
        cwd=str(cwd) if cwd is not None else None,
        env=command_env(env, unset),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge_stderr else subprocess.PIPE,
        **options,  # type: ignore[arg-type]
    )
    sinks: Dict[str, List[bytes]] = {"stdout": [], "stderr": []}
    readers: List[threading.Thread] = []
    timed_out = False
    with _RUNNING_LOCK:
        _RUNNING.add(proc)
    try:
        for name in ("stdout", "stderr"):
            stream = getattr(proc, name)
            if stream is not None:
                reader = threading.Thread(target=_pump, args=(stream, sinks[name]), daemon=True)
                reader.start()
                readers.append(reader)
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_process_tree(proc)
    except BaseException:  # Ctrl+C and the like: never leave the command running
        kill_process_tree(proc)
        raise
    finally:
        with _RUNNING_LOCK:
            _RUNNING.discard(proc)

    # A process that outlived the command and still holds a pipe must not block the audit.
    # The reader of a pipe that is still held goes on alone and closes it when it ends.
    deadline = time.monotonic() + PIPE_GRACE_SECONDS
    for reader in readers:
        reader.join(max(0.0, deadline - time.monotonic()))
    returncode = proc.poll()
    if returncode is None:
        try:
            returncode = proc.wait(timeout=PIPE_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            returncode = None
    return CommandResult(returncode, _decode_output(sinks["stdout"]), _decode_output(sinks["stderr"]), timed_out)
