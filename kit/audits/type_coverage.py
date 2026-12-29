#!/usr/bin/env python3
"""Pragmatic TypeScript and Python type-safety checker.

The checker prefers real compiler output when a local TypeScript compiler is
available. Its source fallback focuses on explicit escape hatches such as
``any`` and ``@ts-ignore``; inferred TypeScript return types are not treated as
coverage failures.

A ``tsconfig.json`` that only lists ``references`` checks nothing by itself, so
each project it references is compiled on its own. The compiler writes nothing
into the audited project (its ``.tsbuildinfo`` goes to a temporary folder). A project
that declares ``vue-tsc`` or ``svelte-check`` is checked with it, because plain
``tsc`` cannot read ``.vue`` and ``.svelte`` files.

A compiler that is missing, cannot start or times out is reported as
``SKIPPED (<reason>)``; it never counts as a pass, and the audit exits 3 when
no ``tsconfig.json`` was compiled. The same line says that no
``tsconfig.json`` was found, that a referenced project lies outside the audited
files, and that Python files need a newer Python than the one running the audit.
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    NO_CWD_LOOKUP, PathFilter, add_exclusion_arguments, local_bin, path_filter_from_args, read_text, run_external,
    text_encoding,
)
from security_scan import code_views  # noqa: E402  (comment and string stripping shared with the security scan)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
TSC_TIMEOUT = 180  # per tsconfig.json
TSC_TOTAL_BUDGET = 240  # all compiler runs together: stays under the orchestrators' limit for this audit
TSC_OUTPUT_LINES = 20  # last lines of a failed tsc run shown as evidence
MIN_FUNCTIONS_TO_FAIL = 10  # fewer Python functions: a low annotation ratio is a warning
# Directory exclusion: the shared policy of audit_common.PathFilter.


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def _walk(project: Path, path_filter: Optional[PathFilter] = None):
    """Yield non-excluded files (shared policy, by segment relative to the project)."""
    path_filter = path_filter if path_filter is not None else PathFilter(project)
    yield from path_filter.walk(project)


def _source_files(project: Path, suffixes: set[str], path_filter: Optional[PathFilter] = None) -> list[Path]:
    files: list[Path] = []
    for path in _walk(project, path_filter):
        if path.suffix.lower() not in suffixes:
            continue
        if path.name.endswith((".d.ts", ".d.mts", ".d.cts")):
            continue
        files.append(path)
    return sorted(files)


def _local_tsc(tsconfig: Path) -> Path | None:
    found = local_bin(tsconfig.parent, "tsc")
    return Path(found) if found else None


class _TscUnavailable(Exception):
    """tsc gave no answer; ``args`` are the reason and whether a time limit is the cause."""


def _show_config(proc: Any) -> dict[str, Any]:
    """The resolved configuration ``tsc --showConfig`` printed (``extends`` applied), or {}."""
    try:
        data = json.loads(proc.stdout) if proc.returncode == 0 else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _output(proc: Any) -> str:
    return "\n".join(part.strip() for part in (proc.stdout, proc.stderr) if part.strip())


def _reference_paths(config: dict[str, Any], tsconfig: Path) -> list[Path]:
    paths = []
    for reference in config.get("references") or []:
        target = reference.get("path") if isinstance(reference, dict) else None
        if isinstance(target, str):
            path = Path(os.path.normpath(tsconfig.parent / target))
            paths.append(path if path.suffix.lower() == ".json" else path / "tsconfig.json")
    return paths


# Plain tsc cannot read these component files; the project type-checks them with another tool.
_CHECKERS = {".vue": "vue-tsc", ".svelte": "svelte-check", ".astro": "astro check"}
_CHECKER_PACKAGES = {"vue-tsc": "vue-tsc", "svelte-check": "svelte-check", "@astrojs/check": "astro check",
                     "@sveltejs/kit": "@sveltejs/kit"}  # not a checker: svelte-check loads it, and it writes .svelte-kit/
_COMPONENT_IMPORT = re.compile(r"error TS\d+: [^\n]*?['\"][^'\"\n]+(\.vue|\.svelte|\.astro)['\"]")
_MAY_INCLUDE_SVELTE = re.compile(r"\.svelte$|(?:^|/)[^/.]*$|(?:^|/)\.{1,2}$")  # "src/**/*.svelte", "src", "**/*", "."
# "extends": "./.svelte-kit/tsconfig.json": a folder that the framework generates.
_GENERATED_CONFIG = re.compile(r"error TS5083: Cannot read file '([^'\n]*[\\/]\.[\w-]+[\\/][^'\n]*)'")


def declared_checkers(tsconfig: Path) -> set[str]:
    """What the package of ``tsconfig`` names in a script or a dependency: checkers of ``_CHECKERS``, SvelteKit."""
    package = next((parent / "package.json" for parent in tsconfig.parents if (parent / "package.json").is_file()), None)
    try:
        data = json.loads(package.read_text(encoding="utf-8-sig")) if package else {}
    except (OSError, ValueError):
        return set()
    if not isinstance(data, dict):
        return set()
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    commands = "\n".join(str(script) for script in scripts.values())
    found = {name for name in _CHECKERS.values() if re.search(rf"(?<![\w-]){name}(?![\w-])", commands)}
    for section in ("dependencies", "devDependencies"):
        if isinstance(data.get(section), dict):
            found |= {checker for name, checker in _CHECKER_PACKAGES.items() if name in data[section]}
    return found


def compile_tsconfigs(tsconfigs: Sequence[Path], project: Path, budget: float,
                      path_filter: Optional[PathFilter] = None) -> list[dict[str, Any]]:
    """Type-check each configuration and the projects it references, writing nothing in the project.

    ``tsc -p`` on a "solution" tsconfig (no input files, only ``references``) checks nothing and
    exits 0, so every referenced project inside ``project`` gets its own ``tsc -p``. ``tsc -b``
    would follow the references but writes ``.tsbuildinfo`` files, also with ``--noEmit``.

    A project that declares ``vue-tsc`` or ``svelte-check`` is checked with it: tsc cannot read the
    components. ``astro check`` and SvelteKit write generated types, so such a project is skipped.
    """
    runs: list[dict[str, Any]] = []
    path_filter = path_filter if path_filter is not None else PathFilter(project)
    deadline = time.monotonic() + budget
    queue = [Path(path) for path in tsconfigs]
    seen: set[str] = set()

    def run(name: str, compiler: Path | str, tsconfig: Path, *args: str) -> Any:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _TscUnavailable(f"{name} not run: the {budget:.0f}s budget of this audit is spent", True)
        limit = min(TSC_TIMEOUT, remaining)
        options = ["--tsconfig"] if name == "svelte-check" else ["--pretty", "false", "-p"]
        try:
            proc = run_external([str(compiler), *args, *options, str(tsconfig)],
                                cwd=tsconfig.parent, timeout=limit, env=NO_CWD_LOOKUP)
        except OSError as exc:
            raise _TscUnavailable(f"{name} could not start: {exc}", False) from exc
        if proc.timed_out:
            raise _TscUnavailable(f"{name} timed out after {limit:.0f}s", True)
        return proc

    def checker(name: str, tsconfig: Path) -> str:
        """Path of the installed ``vue-tsc`` or ``svelte-check``."""
        found = local_bin(tsconfig.parent, name)
        if found is None:
            raise _TscUnavailable(f"{name} is not installed, and tsc cannot read the components of this project", False)
        return found

    with tempfile.TemporaryDirectory(prefix="redevkit-tsc-") as scratch:
        while queue:
            tsconfig = queue.pop(0)
            key = os.path.normcase(os.path.normpath(str(tsconfig)))
            if key in seen:
                continue
            seen.add(key)
            if not tsconfig.is_file():  # only a reference can be missing; tsc -b fails on it too
                runs.append({"config": str(tsconfig), "status": "failed", "returncode": 1,
                             "output": "error TS6053: referenced project not found"})
                continue
            compiler = _local_tsc(tsconfig)
            if compiler is None:
                runs.append({"config": str(tsconfig), "status": "skipped", "reason": "local tsc not installed"})
                continue
            declared = declared_checkers(tsconfig)
            tool, command = "tsc", str(compiler)
            try:
                if "vue-tsc" in declared:  # tsc that also reads .vue files, with the same options
                    tool, command = "vue-tsc", checker("vue-tsc", tsconfig)
                config = _show_config(run(tool, command, tsconfig, "--showConfig"))
                references = _reference_paths(config, tsconfig)
                inside = [path for path in references if path_filter.relative(path) and not path_filter.is_excluded(path, False)]
                queue.extend(inside)
                if inside or config.get("files"):  # else the line below says that nothing was checked
                    for path in references:
                        rkey = os.path.normcase(os.path.normpath(str(path)))
                        if path not in inside and rkey not in seen:
                            seen.add(rkey)
                            runs.append({"config": str(path), "status": "skipped",
                                         "reason": "referenced project outside the audited files"})
                if references and not config.get("files"):
                    if not inside:
                        runs.append({"config": str(tsconfig), "status": "skipped",
                                     "reason": "solution tsconfig: no file checked, its references are outside the audited files"})
                    continue  # a solution: the references are the check
                options = config.get("compilerOptions") or {}
                args = ["--noEmit"]
                if options.get("emitDeclarationOnly"):
                    args += ["--emitDeclarationOnly", "false"]  # TypeScript < 5 refuses it together with --noEmit
                if options.get("composite") or options.get("incremental"):
                    args += ["--tsBuildInfoFile", os.path.join(scratch, f"{len(seen)}.tsbuildinfo")]  # written even with --noEmit
                # svelte-check is not for a tsconfig.node.json that includes "vite.config.ts" alone.
                svelte = "svelte-check" in declared and any(
                    _MAY_INCLUDE_SVELTE.search(str(pattern)) for pattern in config.get("include") or [""])
                if "astro check" in declared or (svelte and "@sveltejs/kit" in declared):
                    name = "svelte-check with SvelteKit" if svelte else "astro check"
                    raise _TscUnavailable(f"the project uses {name}, which writes generated types; run its own type check", False)
                if svelte:
                    tool, command, args = "svelte-check", checker("svelte-check", tsconfig), []
                proc = run(tool, command, tsconfig, *args)
                output = _output(proc)
                components = {match.group(1) for match in _COMPONENT_IMPORT.finditer(output)} if proc.returncode else set()
                if tool == "tsc" and components:  # no declaration says how to check them
                    if components == {".vue"} and local_bin(tsconfig.parent, "vue-tsc"):
                        tool, command = "vue-tsc", checker("vue-tsc", tsconfig)
                        proc = run(tool, command, tsconfig, *args)
                        output = _output(proc)
                    elif all(_COMPONENT_IMPORT.search(line) for line in output.splitlines() if "error TS" in line):
                        raise _TscUnavailable(f"tsc cannot read the {' and '.join(sorted(components))} files it imports; "
                                              "run the project's own type check", False)
            except _TscUnavailable as exc:
                entry = {"config": str(tsconfig), "status": "skipped", "tool": tool, "reason": exc.args[0],
                         "timed_out": exc.args[1]}
                runs.append(entry)
                continue
            generated = _GENERATED_CONFIG.search(output)
            if proc.returncode != 0 and generated and not os.path.exists(generated.group(1)):
                entry = {"config": str(tsconfig), "status": "skipped", "tool": tool,
                         "reason": f"not checked: it extends {os.path.relpath(generated.group(1), tsconfig.parent)}, which the "
                                   "framework generates; run the project's own type check".replace("\\", "/")}
                runs.append(entry)
            elif proc.returncode != 0 and "error TS6305:" in output:
                # The declarations of a referenced project were never built: its imports are ``any``, and
                # that causes errors of many kinds (TS7006, TS2339, TS4112, ...) in correct code. The others
                # cannot be told from real ones: they are named, and the type check is not a pass.
                others = [line.strip() for line in output.splitlines() if "error TS" in line and "error TS6305:" not in line]
                hidden = f". {len(others)} other error(s) may be real: {' | '.join(others[:3])}" if others else ""
                entry = {"config": str(tsconfig), "status": "skipped", "tool": tool, "unbuilt": True,
                         "reason": "not checked: it imports from referenced projects that are not built; "
                                   f"run the project's own {tool} -b{hidden}"}
                runs.append(entry)
            else:
                entry = {"config": str(tsconfig), "status": "passed" if proc.returncode == 0 else "failed", "tool": tool,
                         "returncode": proc.returncode, "output": output[-4000:]}
                runs.append(entry)
    return runs


def _run_typescript_compilers(project: Path, path_filter: Optional[PathFilter] = None,
                              tsconfigs: Optional[Sequence[Path]] = None) -> list[dict[str, Any]]:
    configs = sorted(tsconfigs) if tsconfigs is not None else sorted(path for path in _walk(project, path_filter) if path.name == "tsconfig.json")
    return compile_tsconfigs(configs, project, TSC_TOTAL_BUDGET, path_filter)


def _display(config: str, project_path: Path) -> str:
    """A tsconfig.json path relative to the project (monorepos hold several)."""
    try:
        return Path(config).relative_to(project_path).as_posix()
    except ValueError:
        return Path(config).as_posix()


_TS_TOKEN = re.compile(r"[A-Za-z_$][\w$]*|\d[\w.]*|=>|\.\.\.|\?\.|&&|\|\||\?\?|[=!<]=+|\S")
_IMPORT_LIST = re.compile(r"\b(?:import|export)\s+(?:type\s+)?(?:[\w$]+\s*,\s*)?\{[^}]*\}")
_WORD = re.compile(r"[A-Za-z_$]")
_BEFORE_TYPE = {":", "=>", "as", "satisfies", "is", "extends", "keyof", "readonly"}
_AFTER_ANY = {"extends", "as", "satisfies", "in", "instanceof"}  # the only words that may follow the type on its line
_PAIRS = {")": "(", "]": "[", "}": "{"}
_TYPE_SPAN = 2000  # tokens searched for the bracket around a type: no real type is longer


class _TypePositions:
    """Counts the ``any`` types of TypeScript code whose comments and strings are blank.

    Decides by position, not by the word: the token before the type (``:``, ``=>``, ``as``, ...),
    or, inside ``<...>``, ``[...]``, ``(...)``, a union or an alias, the token before that
    construct. A variable called ``any`` (``f(a, any)``, ``a | any``, ``x < any.length``) is no type.
    """

    def __init__(self, code: str) -> None:
        code = _IMPORT_LIST.sub(lambda match: " " * len(match.group(0)), code)
        found = list(_TS_TOKEN.finditer(code))
        self.tokens = [match.group(0) for match in found]
        self.same_line = [index + 1 < len(found) and "\n" not in code[match.end():found[index + 1].start()]
                          for index, match in enumerate(found)]
        self.match: dict[int, int] = {}
        self._neg_angle_fail: set[int] = set()
        stack: list[int] = []
        for index, token in enumerate(self.tokens):
            if token in "([{":
                stack.append(index)
            elif token in _PAIRS:
                if stack and self.tokens[stack[-1]] == _PAIRS[token]:
                    opener = stack.pop()
                    self.match[opener], self.match[index] = index, opener

    def token(self, index: int) -> str:
        return self.tokens[index] if 0 <= index < len(self.tokens) else ""

    def count(self) -> int:
        return sum(token == "any" and self._can_end_type(index) and self._type_at(index)
                   for index, token in enumerate(self.tokens))

    def _can_end_type(self, index: int) -> bool:
        following = self.token(index + 1)
        if following == "?.":
            return False
        if not self.same_line[index]:
            return True
        return following not in ("(", ".") and (not _WORD.match(following) or following in _AFTER_ANY)

    def _angle(self, index: int, step: int) -> Optional[int]:
        """The ``<`` or ``>`` that pairs with the one at ``index``, or None (a comparison)."""
        depth = 0
        for _ in range(_TYPE_SPAN):
            if not 0 <= index < len(self.tokens):
                break
            token = self.tokens[index]
            if token in "<>":
                depth += 1 if (token == "<") == (step > 0) else -1
                if depth == 0:
                    return index
            elif token in "([{" or token in _PAIRS:
                pair = self.match.get(index)
                if pair is None or (pair - index) * step < 0:
                    return None  # the enclosing bracket ends first
                index = pair
            elif token in (";", "&&", "||"):
                return None
            index += step
        return None

    def _opener(self, index: int) -> Optional[int]:
        """The bracket (``(``, ``[``, ``{`` or the ``<`` of type arguments) or the ``;`` before ``index``."""
        index -= 1
        for _ in range(_TYPE_SPAN):
            if index < 0:
                break
            token = self.tokens[index]
            if token in "([{" or token == ";":
                return index
            if token in _PAIRS:
                index = self.match.get(index, 0)
            elif token == ">":
                if index not in self._neg_angle_fail:
                    pair = self._angle(index, -1)
                    if pair is None:
                        self._neg_angle_fail.add(index)
                    else:
                        index = pair
            elif token == "<" and self._angle(index, 1) is not None:
                return index
            index -= 1
        return None

    def _operand_start(self, index: int) -> int:
        """First token of the type operand that ends at ``index`` (``Map<K, V>[]``, ``a.B``, ``keyof T``)."""
        while index >= 0:
            token = self.token(index)
            if token in _PAIRS or token == ">":
                pair = self._angle(index, -1) if token == ">" else self.match.get(index)
                if pair is None:
                    return index
                index = pair
                before = self.token(index - 1)
                if before and (_WORD.match(before) or before in ")]>") and before not in _BEFORE_TYPE:
                    index -= 1
                    continue
            elif self.token(index - 1) == ".":
                index -= 2
                continue
            while self.token(index - 1) in ("keyof", "readonly", "typeof", "unique", "infer"):
                index -= 1
            return index
        return 0

    def _alias(self, equals: int) -> bool:
        """True for the ``=`` of ``type Name<T> =``."""
        name = equals - 1
        if self.token(name) == ">":
            pair = self._angle(name, -1)
            if pair is None:
                return False
            name = pair - 1
        return self.token(name - 1) == "type"

    def _type_at(self, index: int) -> bool:
        """True when the expression that starts at ``index`` is a type."""
        while index > 0:
            before = self.tokens[index - 1]
            if before in _BEFORE_TYPE:
                return True
            if before in "|&":
                previous = self.token(index - 2)
                operand = _WORD.match(previous) or previous[:1].isdigit() or previous in (")", "]", "}", ">")
                index = self._operand_start(index - 2) if operand and previous not in _BEFORE_TYPE else index - 1
            elif before in "([":
                index -= 1
            elif before == "<":
                return self._angle(index - 1, 1) is not None
            elif before in (",", "...", "=", "?"):
                if before == "=" and self._alias(index - 1):
                    return True
                opener = self._opener(index - 1)
                if before == "?":  # T extends U ? any : V
                    return "extends" in self.tokens[(opener or 0):index - 1]
                if opener is None or (before == "=" and self.tokens[opener] != "<"):
                    return False
                if self.tokens[opener] == "<":
                    return True  # Record<string, any>, <T = any>
                if self.tokens[opener] != "[":
                    return False
                index = opener  # [string, any]: a tuple when the bracket is in a type position
            else:
                return False
        return False


# What code_views blanks: a string, or a template literal up to the next backtick.
_QUOTED = re.compile(r"\"(?:\\.|[^\"\\\n])*\"?|'(?:\\.|[^'\\\n])*'?|`(?:\\.|[^`\\])*`?", re.DOTALL)


_SUBST_TOKEN = re.compile(r"\\.|\$\{", re.DOTALL)
_SUPPRESSION_PATTERN = re.compile(r"@ts-(?:ignore|nocheck)")


def _substitutions(template: str) -> list[str]:
    """The code of each ``${...}`` of a template literal."""
    found = []
    position = 0
    while True:
        match = _SUBST_TOKEN.search(template, position)
        if match is None:
            return found
        position = match.end()
        if match.group(0) != "${":
            continue  # an escaped character: \${ is text
        depth, start = 1, position
        while position < len(template) and depth:
            depth += {"{": 1, "}": -1}.get(template[position], 0)
            position += 1
        found.append(template[start:position - 1])


def count_any_types(content: str, suffix: str) -> int:
    """Explicit ``any`` types of a TypeScript source, those inside the ``${...}`` of a template literal included."""
    no_comments, code = code_views(content, suffix)
    count = _TypePositions(code).count()
    if "`" in no_comments:
        for match in _QUOTED.finditer(no_comments):
            if match.group(0)[0] == "`" and code[match.start()] != "`":  # blank there: code_views read a template too
                count += sum(_TypePositions(code_views(part, suffix)[1]).count() for part in _substitutions(match.group(0)))
    return count


def check_typescript_coverage(project_path: Path, path_filter: Optional[PathFilter] = None,
                              files: Optional[list[Path]] = None,
                              tsconfigs: Optional[Sequence[Path]] = None) -> dict[str, Any]:
    issues: list[str] = []
    passed: list[str] = []
    ts_files = files if files is not None else _source_files(project_path, {".ts", ".tsx", ".mts", ".cts"}, path_filter)
    stats: dict[str, Any] = {
        "any_count": 0,
        "suppression_count": 0,
        "files_with_any": 0,
        "compiler_runs": [],
    }

    if not ts_files:
        return {"type": "typescript", "files": 0, "passed": [], "issues": ["[!] No TypeScript files found"], "stats": stats}

    for file_path in ts_files:
        try:
            content = file_path.read_text(text_encoding(file_path), errors="ignore")
        except OSError:
            continue  # unreadable (removed, permission): not counted
        # ``as any`` in a string or a comment is no escape hatch; suppressions live in comments.
        any_count = count_any_types(content, file_path.suffix)
        stats["any_count"] += any_count
        stats["files_with_any"] += int(any_count > 0)
        stats["suppression_count"] += len(_SUPPRESSION_PATTERN.findall(content))

    any_fail_threshold = max(10, math.ceil(len(ts_files) * 0.25))
    suppression_fail_threshold = max(3, math.ceil(len(ts_files) * 0.05))

    if stats["any_count"] == 0:
        passed.append("[OK] No explicit 'any' escape hatches found")
    elif stats["any_count"] > any_fail_threshold:
        issues.append(
            f"[X] {stats['any_count']} explicit 'any' usages exceed the project threshold of {any_fail_threshold}"
        )
    else:
        issues.append(
            f"[!] {stats['any_count']} explicit 'any' usages across {stats['files_with_any']} file(s)"
        )

    if stats["suppression_count"] > suppression_fail_threshold:
        issues.append(
            f"[X] {stats['suppression_count']} TypeScript suppression comments exceed the threshold of {suppression_fail_threshold}"
        )
    elif stats["suppression_count"]:
        issues.append(f"[!] {stats['suppression_count']} TypeScript suppression comment(s) found")
    else:
        passed.append("[OK] No @ts-ignore or @ts-nocheck suppressions found")

    stats["compiler_runs"] = _run_typescript_compilers(project_path, path_filter, tsconfigs=tsconfigs)
    failed_runs = [run for run in stats["compiler_runs"] if run["status"] == "failed"]
    completed_runs = [run for run in stats["compiler_runs"] if run["status"] == "passed"]
    if failed_runs:
        issues.append(f"[X] TypeScript compiler failed for {len(failed_runs)} project(s)")
        for run in failed_runs:  # the evidence: the end of the compiler output
            option = "--tsconfig" if run.get("tool") == "svelte-check" else "-p"
            issues.append(f"    {run.get('tool', 'tsc')} {option} {_display(run['config'], project_path)} (exit {run['returncode']}):")
            issues.extend(f"      {line}" for line in run["output"].splitlines()[-TSC_OUTPUT_LINES:])
    elif completed_runs:
        passed.append(f"[OK] TypeScript compiler passed for {len(completed_runs)} project(s)")
    if not stats["compiler_runs"]:
        issues.append("SKIPPED (tsc: no tsconfig.json in the audited files, TypeScript was not compiled)")
    for run in stats["compiler_runs"]:
        if run["status"] == "skipped":
            issues.append(f"SKIPPED ({run.get('tool', 'tsc')} for {_display(run['config'], project_path)}: {run['reason']})")

    passed.append(f"[OK] Analyzed {len(ts_files)} TypeScript files")
    # No compiler read any tsconfig.json (tsc not installed, timeout): the types were not checked.
    unbuilt = any(run.get("unbuilt") for run in stats["compiler_runs"])
    uncompiled = bool(stats["compiler_runs"]) and all(run["status"] == "skipped" for run in stats["compiler_runs"])
    return {"type": "typescript", "files": len(ts_files), "passed": passed, "issues": issues, "stats": stats, "unbuilt": unbuilt,
            "uncompiled": uncompiled}


def _annotation_complete(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    positional = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    relevant = [arg for arg in positional if arg.arg not in {"self", "cls"}]
    args_typed = all(arg.annotation is not None for arg in relevant)
    varargs_typed = node.args.vararg is None or node.args.vararg.annotation is not None
    kwargs_typed = node.args.kwarg is None or node.args.kwarg.annotation is not None
    return args_typed and varargs_typed and kwargs_typed and node.returns is not None


def _any_references(tree: ast.AST) -> int:
    """Uses of ``typing.Any``, also under another name and in an annotation written as a string."""
    modules = {"typing", "typing_extensions"}
    names = {"Any"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {item.asname for item in node.names if item.asname and item.name in ("typing", "typing_extensions")}
        elif isinstance(node, ast.ImportFrom) and node.module in ("typing", "typing_extensions"):
            names |= {item.asname for item in node.names if item.asname and item.name == "Any"}

    def count(root: ast.AST) -> int:
        total = 0
        for node in ast.walk(root):
            if isinstance(node, ast.Name):
                total += node.id in names
            elif isinstance(node, ast.Attribute):
                total += node.attr == "Any" and isinstance(node.value, ast.Name) and node.value.id in modules
            else:
                # Only a whole annotation: the string of Literal["Any"] is no type.
                note = getattr(node, "returns", None) or getattr(node, "annotation", None)
                if isinstance(note, ast.Constant) and isinstance(note.value, str):
                    try:
                        total += count(ast.parse(note.value.strip(), mode="eval"))
                    except (SyntaxError, ValueError):
                        pass
        return total

    return count(tree)


def required_python(project_path: Path) -> tuple[int, int]:
    """The lowest Python version the project declares for itself, or (0, 0)."""
    declared = []
    for name, pattern in (("pyproject.toml", r"^[ \t]*requires-python[ \t]*=[ \t]*[\"']([^\"'\n]*)"),
                          ("pyproject.toml", r"^[ \t]*python[ \t]*=[ \t]*[\"']([^\"'\n]*)"),  # Poetry
                          ("setup.cfg", r"^[ \t]*python_requires[ \t]*=[ \t]*([^\n]*)"),
                          ("setup.py", r"\bpython_requires[ \t]*=[ \t]*[\"']([^\"'\n]*)")):
        try:
            declared += re.findall(pattern, read_text(project_path / name), re.MULTILINE)
        except OSError:
            continue
    # Lower bounds only: "<4", "<=3.12" and "!=3.10.1" say nothing about the grammar the code needs.
    bounds = re.findall(r"(?:>=?|~=?|={2,3}|\^)[ \t]*(\d+)\.(\d+)", " ".join(declared))
    return max(((int(major), int(minor)) for major, minor in bounds), default=(0, 0))


def _analyze_python_ast(tree: ast.AST) -> tuple[int, int, int]:
    """Single-pass AST scan returning ``(typed_functions, untyped_functions, any_references)``."""
    modules = {"typing", "typing_extensions"}
    names = {"Any"}
    typed = 0
    untyped = 0
    name_ids: list[str] = []
    attr_refs: list[tuple[str, str]] = []
    string_notes: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _annotation_complete(node):
                typed += 1
            else:
                untyped += 1
            if isinstance(node.returns, ast.Constant) and isinstance(node.returns.value, str):
                string_notes.append(node.returns.value)
        elif isinstance(node, ast.Import):
            modules |= {item.asname for item in node.names if item.asname and item.name in ("typing", "typing_extensions")}
        elif isinstance(node, ast.ImportFrom) and node.module in ("typing", "typing_extensions"):
            names |= {item.asname for item in node.names if item.asname and item.name == "Any"}
        elif isinstance(node, ast.Name):
            name_ids.append(node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr == "Any" and isinstance(node.value, ast.Name):
                attr_refs.append((node.value.id, node.attr))
        else:
            note = getattr(node, "returns", None) or getattr(node, "annotation", None)
            if isinstance(note, ast.Constant) and isinstance(note.value, str):
                string_notes.append(note.value)

    def count_eval(root: ast.AST) -> int:
        total = 0
        for sub in ast.walk(root):
            if isinstance(sub, ast.Name):
                total += sub.id in names
            elif isinstance(sub, ast.Attribute):
                total += sub.attr == "Any" and isinstance(sub.value, ast.Name) and sub.value.id in modules
            else:
                note = getattr(sub, "returns", None) or getattr(sub, "annotation", None)
                if isinstance(note, ast.Constant) and isinstance(note.value, str):
                    try:
                        total += count_eval(ast.parse(note.value.strip(), mode="eval"))
                    except (SyntaxError, ValueError):
                        pass
        return total

    any_total = sum(1 for nid in name_ids if nid in names)
    any_total += sum(1 for mod, _attr in attr_refs if mod in modules)
    for note_str in string_notes:
        try:
            any_total += count_eval(ast.parse(note_str.strip(), mode="eval"))
        except (SyntaxError, ValueError):
            pass
    return typed, untyped, any_total


def check_python_coverage(project_path: Path, path_filter: Optional[PathFilter] = None,
                          files: Optional[list[Path]] = None) -> dict[str, Any]:
    issues: list[str] = []
    passed: list[str] = []
    py_files = files if files is not None else _source_files(project_path, {".py"}, path_filter)
    stats = {"typed_functions": 0, "untyped_functions": 0, "any_count": 0, "parse_errors": 0, "newer_python": 0}
    # ast reads the grammar of this interpreter: code of a project for a newer Python is not judged by it.
    too_old = required_python(project_path) > sys.version_info[:2]

    if not py_files:
        return {"type": "python", "files": 0, "passed": [], "issues": ["[!] No Python files found"], "stats": stats}

    for file_path in py_files:
        try:
            source = file_path.read_bytes()  # bytes: Python itself handles a BOM and an encoding declaration
        except OSError:
            continue  # unreadable (removed, permission): not counted
        try:
            tree = ast.parse(source, filename=str(file_path))
        except (SyntaxError, ValueError):  # ValueError: null bytes (Python < 3.12)
            stats["newer_python" if too_old else "parse_errors"] += 1
            continue
        typed, untyped, any_refs = _analyze_python_ast(tree)
        stats["typed_functions"] += typed
        stats["untyped_functions"] += untyped
        stats["any_count"] += any_refs

    if stats["newer_python"]:
        issues.append(f"SKIPPED ({stats['newer_python']} Python file(s) not checked: they need a newer Python than "
                      f"{sys.version_info[0]}.{sys.version_info[1]}, which runs this audit)")
        if stats["newer_python"] == len(py_files):  # nothing was read: no ratio, no count
            return {"type": "python", "files": len(py_files), "checked": 0, "passed": [], "issues": issues, "stats": stats}

    total = stats["typed_functions"] + stats["untyped_functions"]
    typed_ratio = (stats["typed_functions"] / total * 100) if total else 100.0
    stats["typed_ratio"] = round(typed_ratio, 2)

    if stats["parse_errors"]:
        issues.append(f"[X] {stats['parse_errors']} Python file(s) could not be parsed")
    if typed_ratio >= 65:
        passed.append(f"[OK] Fully annotated Python functions: {typed_ratio:.0f}%")
    elif typed_ratio >= 40:
        issues.append(f"[!] Fully annotated Python functions: {typed_ratio:.0f}%")
    elif total < MIN_FUNCTIONS_TO_FAIL:  # a helper script is no sample of the project's typing
        issues.append(f"[!] Fully annotated Python functions: {typed_ratio:.0f}% (of {total}; "
                      f"blocking only from {MIN_FUNCTIONS_TO_FAIL} functions)")
    else:
        issues.append(f"[X] Fully annotated Python functions: {typed_ratio:.0f}%")

    any_fail_threshold = max(50, len(py_files) * 3)
    if stats["any_count"] == 0:
        passed.append("[OK] No Python Any references found")
    elif stats["any_count"] > any_fail_threshold:
        issues.append(
            f"[X] {stats['any_count']} Python Any references exceed the project threshold of {any_fail_threshold}"
        )
    else:
        issues.append(f"[!] {stats['any_count']} Python Any reference(s) found")

    passed.append(f"[OK] Analyzed {len(py_files)} Python files")
    return {"type": "python", "files": len(py_files), "passed": passed, "issues": issues, "stats": stats}


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Check TypeScript and Python type safety")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print("\n" + "=" * 60)
    print("  TYPE SAFETY CHECKER")
    print("=" * 60)
    path_filter = path_filter_from_args(project_path, args)
    print(path_filter.describe() + "\n")

    ts_files: list[Path] = []
    py_files: list[Path] = []
    tsconfigs: list[Path] = []
    ts_exts = {".ts", ".tsx", ".mts", ".cts"}
    for path in path_filter.walk(project_path):
        suffix = path.suffix.lower()
        if suffix in ts_exts and not path.name.endswith((".d.ts", ".d.mts", ".d.cts")):
            ts_files.append(path)
        elif suffix == ".py":
            py_files.append(path)
        if path.name == "tsconfig.json":
            tsconfigs.append(path)
    ts_files.sort()
    py_files.sort()
    tsconfigs.sort()

    results = [
        result
        for result in (
            check_typescript_coverage(project_path, path_filter, files=ts_files, tsconfigs=tsconfigs),
            check_python_coverage(project_path, path_filter, files=py_files),
        )
        if result["files"] > 0
    ]
    if not results:
        print("SKIPPED (no TypeScript or Python files found)")
        return EXIT_SKIPPED

    critical_issues = 0
    for result in results:
        print(f"\n[{result['type'].upper()}]\n" + "-" * 40)
        for item in result["passed"]:
            print(f"  {item}")
        for item in result["issues"]:
            print(f"  {item}")
            critical_issues += int(item.startswith("[X]"))

    print("\n" + "=" * 60)
    if not any(result.get("checked", result["files"]) for result in results):
        print("SKIPPED (no file could be checked; the reasons are above)")
        return EXIT_SKIPPED
    if critical_issues:
        print(f"[X] TYPE SAFETY: {critical_issues} blocking issue(s)")
        return EXIT_FAIL
    if any(result.get("unbuilt") for result in results):
        print("SKIPPED (type check incomplete: referenced TypeScript projects are not built; the configurations are above)")
        return EXIT_SKIPPED
    if any(result.get("uncompiled") for result in results):
        print("SKIPPED (type check incomplete: the TypeScript compiler did not run; the reasons are above)")
        return EXIT_SKIPPED
    print("[OK] TYPE SAFETY: ACCEPTABLE")
    return EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
