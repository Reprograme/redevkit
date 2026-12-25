#!/usr/bin/env python3
"""
Lint Runner - Unified linting and type checking.
Runs the linters that apply to the project type.

Usage:
    python lint_runner.py <project_path>

Supports:
    - Node.js: npm run lint, eslint, tsc --noEmit (node_modules/.bin of the project or of a
      parent folder, where workspaces hoist them; never npx). tsc needs a tsconfig.json at
      the root or in a parent folder, and also checks the projects it references
    - Python: ruff check, mypy, each only when the project configures it, declares it as a
      dependency or has it in its .venv/venv (then: that .venv/venv, else a PATH executable,
      else a module of the current interpreter)

A linter that is not installed (the package install did not run, or a command of the
``lint`` script is not found) is SKIPPED, never FAIL and never PASS. When every linter is
skipped the script exits 3 (SKIPPED). tsc, ruff and mypy run without writing into the
project (no ``.tsbuildinfo``, no new cache folder).

Each linter runs through audit_common.run_external (no terminal input, whole
process tree killed after TIMEOUT_SECONDS). A linter that times out is a
failure: it prints a ``[TIMEOUT]`` line and its JSON entry has
``"timed_out": true``.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import is_requirements_file, local_bin, read_text, run_external, which, which_in  # noqa: E402
from test_runner import _script_commands, _script_steps, script_manager, script_tools, tool_names  # noqa: E402  (package.json scripts are read in one way)
from type_coverage import compile_tsconfigs  # noqa: E402  (the same tsc runs as the type audit)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
TIMEOUT_SECONDS = 120  # per linter
OUTPUT_CHARS = 4000  # end of a linter's output kept in the JSON
OUTPUT_LINES = 30  # last lines of a failed linter shown on the console
KIT_DIRS = (".redevkit", ".claude", ".agents", ".codex")  # installed by the kit: never the project's code (mypy skips dot folders by itself)
MAX_LINTERS = 4  # npm lint or eslint, tsc, ruff, mypy: the orchestrators allow MAX_LINTERS * TIMEOUT_SECONDS


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def venv_tool(project_path: Path, name: str) -> Optional[List[str]]:
    """A Python tool installed in the project's ``.venv``/``venv`` (as test_runner.py prefers it)."""
    for venv in (".venv", "venv"):
        for scripts in ("Scripts", "bin"):
            found = which_in(project_path / venv / scripts, name)
            if found:
                return [found]
    return None


def python_tool(name: str) -> Optional[List[str]]:
    """Resolve a Python tool: executable on PATH, else ``sys.executable -m <name>``."""
    executable = which(name)
    if executable:
        return [executable]
    try:
        if importlib.util.find_spec(name) is not None:
            # "-m" alone would run a ruff.py or mypy/ of the project folder instead of the tool
            if sys.version_info >= (3, 11):
                return [sys.executable, "-P", "-m", name]
            # No -P before 3.11: the same, by hand (with -c, sys.path starts with the current folder)
            return [sys.executable, "-c", f"import runpy, sys; sys.path.pop(0); sys.argv[0] = {name!r}; "
                                          f"runpy.run_module({name!r}, run_name='__main__', alter_sys=True)"]
    except (ImportError, ValueError):
        pass
    return None


def _linter(name: str, cmd: Optional[List[str]], args: List[str], missing: str) -> Dict[str, Any]:
    if cmd is None:
        return {"name": name, "cmd": None, "skip_reason": missing}
    return {"name": name, "cmd": cmd + args, "skip_reason": None}


def missing_lint_command(project_path: Path, scripts: Dict[str, Any], deps: Dict[str, Any]) -> Optional[str]:
    """Why ``npm run lint`` cannot find its linter (the package install did not run), or None.

    The commands are the ones test_runner.py reads: a step after ``cd web`` has its own node_modules,
    and a script that names no tool of this folder (``node scripts/lint.mjs``) runs as declared. A
    declared package is looked up in node_modules/.bin only: a global eslint is not the project's.
    """
    declared = tool_names(deps)
    for tool in script_tools(scripts, ("prelint", "lint", "postlint"), declared):
        if not local_bin(project_path, tool) and (tool in declared or not which(tool)):
            return f"{tool} is not installed (run the package install first)"
    return None


def checks_nothing(scripts: Dict[str, Any]) -> bool:
    """True for a placeholder (``echo "no lint yet"``, ``exit 0``): npm exits 0 and nothing was linted."""
    names = [name for name in ("prelint", "lint", "postlint") if name in scripts]
    seen: set = set()  # also the scripts that they run (npm run lint:js)
    commands = [command for name in names for command in _script_commands(scripts, name, seen)]
    if any(_script_steps(scripts.get(name)) is None for name in seen):
        return False  # an unbalanced quote: what it runs cannot be read
    return all(command[0].lower() in ("echo", "true", ":") or command in (["exit"], ["exit", "0"]) for command in commands)


def _read(path: Path) -> str:
    try:
        return read_text(path) if path.is_file() else ""
    except OSError:
        return ""


def uses_python_tool(project_path: Path, name: str) -> bool:
    """True when the project configures ruff or mypy, or declares it as a requirement or a pre-commit hook.

    A tool that merely exists on this machine would judge the project by rules it never chose,
    and the verdict would change from one machine to the next.
    """
    configs = {"ruff": ("ruff.toml", ".ruff.toml"), "mypy": ("mypy.ini", ".mypy.ini")}[name]
    if any((project_path / config).is_file() for config in configs):
        return True
    pyproject = _read(project_path / "pyproject.toml")
    if re.search(rf"^\s*\[\[?\s*tool\.{name}\s*[\].]", pyproject, re.MULTILINE):
        return True
    if name == "mypy" and re.search(r"^\[mypy[\]-]", _read(project_path / "setup.cfg"), re.MULTILINE):
        return True
    hook = {"ruff": "ruff-pre-commit", "mypy": "mirrors-mypy"}[name]
    if re.search(rf"^[^#\n]*{hook}", _read(project_path / ".pre-commit-config.yaml"), re.MULTILINE):
        return True
    declared = [pyproject] + [_read(project_path / other) for other in
                              ("setup.cfg", "setup.py", "tox.ini", "Pipfile", "noxfile.py", "requirements.in")]
    declared += [_read(path) for pattern in ("*.txt", "requirements/*.txt")
                 for path in sorted(project_path.glob(pattern)) if is_requirements_file(path)]
    # A requirement line (ruff==0.9), a quoted requirement ("mypy>=1.8") or a key (ruff = "*").
    requirement = re.compile(rf"(?:^|[\"'])[ \t]*{name}[ \t]*(?:\[[^\]\n]*\])?[ \t]*(?:$|[\"'<>=!~;,@])", re.MULTILINE)
    return any(requirement.search(re.sub(r"(?:^|(?<=\s))#[^\n]*", "", text)) for text in declared)


def mypy_names_its_files(project_path: Path) -> bool:
    """True when the configuration mypy reads sets ``files``, ``packages`` or ``modules``: a path on the
    command line would replace them. mypy reads one file, the first of this list that applies."""
    for name, section in (("mypy.ini", "mypy"), (".mypy.ini", "mypy"), ("pyproject.toml", "tool.mypy"), ("setup.cfg", "mypy")):
        if not (project_path / name).is_file():
            continue
        body = re.search(rf"^\[{re.escape(section)}\][ \t]*(?:[#;][^\n]*)?\n(.*?)(?=^\[|\Z)", _read(project_path / name),
                         re.MULTILINE | re.DOTALL)
        if body or name.endswith("mypy.ini"):  # mypy.ini applies also without a [mypy] section
            # An empty value names nothing; in an INI file it may go on in the next, indented line.
            return bool(body and re.search(r"^(?:files|packages|modules)[ \t]*[=:](?![ \t]*\[\s*\])(?:[ \t]*|[ \t]*\n[ \t]+)[^\s#;]",
                                           body.group(1), re.MULTILINE))
    return False


def _python_linter(project_path: Path, name: str, args: List[str]) -> Dict[str, Any]:
    venv = venv_tool(project_path, name)
    if venv is None and not uses_python_tool(project_path, name):
        return _linter(name, None, args, f"{name} is not configured or declared by the project")
    return _linter(name, venv or python_tool(name), args, f"{name} is not installed")


def _nearest_tsconfig(project_path: Path) -> Optional[Path]:
    """The tsconfig.json that tsc uses in this folder: its own, else the one of the nearest parent."""
    return next((parent / "tsconfig.json" for parent in (project_path, *project_path.parents)
                 if (parent / "tsconfig.json").is_file()), None)


def detect_project_type(project_path: Path) -> Dict[str, Any]:
    """Detect project type and the linters that apply."""
    result: Dict[str, Any] = {"type": "unknown", "linters": []}

    package_json = project_path / "package.json"
    if package_json.exists():
        result["type"] = "node"
        try:
            pkg = json.loads(package_json.read_text(encoding="utf-8-sig"))  # npm accepts a BOM
        except (OSError, ValueError):  # ValueError: invalid JSON or invalid UTF-8
            pkg = {}
        scripts = pkg.get("scripts", {}) if isinstance(pkg, dict) else {}
        deps: Dict[str, Any] = {}
        if isinstance(pkg, dict):
            for section in ("dependencies", "devDependencies"):
                if isinstance(pkg.get(section), dict):
                    deps.update(pkg[section])

        if isinstance(scripts, dict) and "lint" in scripts:
            manager = script_manager(pkg)
            npm = which(manager)
            optional = pkg.get("optionalDependencies")
            packages = {**deps, **(optional if isinstance(optional, dict) else {})}
            missing = missing_lint_command(project_path, scripts, packages) if npm else f"{manager} not found on PATH"
            if not missing and checks_nothing(scripts):
                missing = "the lint script only prints a message or exits: it runs no linter"
            result["linters"].append(
                _linter("npm lint", None if missing else [str(npm)], ["run", "lint"], missing or "")
            )
        elif "eslint" in deps:
            eslint = local_bin(project_path, "eslint")
            result["linters"].append(
                _linter("eslint", [eslint] if eslint else None, ["."],
                        "eslint is not installed in node_modules/.bin")
            )

        if "typescript" in deps or (project_path / "tsconfig.json").exists():
            tsc = local_bin(project_path, "tsc")
            tsconfig = _nearest_tsconfig(project_path)
            if tsconfig is None:  # tsc would print its help and exit 1
                result["linters"].append(_linter("tsc", None, [], "no tsconfig.json at the project root (type_coverage.py "
                                                                  "checks the ones of the packages)"))
            else:
                linter = _linter("tsc", [tsc] if tsc else None, ["--noEmit"], "tsc is not installed in node_modules/.bin")
                linter["tsconfig"] = tsconfig
                result["linters"].append(linter)

    python_markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")
    if any((project_path / name).exists() for name in python_markers) or any(
            venv_tool(project_path, name) or uses_python_tool(project_path, name) for name in ("ruff", "mypy")):
        result["type"] = "python" if result["type"] == "unknown" else f"{result['type']}+python"
        result["linters"].append(_python_linter(project_path, "ruff", ["check", "--no-cache", "--extend-exclude", ",".join(KIT_DIRS), "."]))
        # An existing cache is used, none is created: the audit writes nothing in the project.
        no_cache = [] if (project_path / ".mypy_cache").is_dir() else [f"--cache-dir={os.devnull}"]
        target = [] if mypy_names_its_files(project_path) else ["."]
        result["linters"].append(_python_linter(project_path, "mypy", [*no_cache, *target]))

    return result


def run_tsc(tsconfig: Path, result: Dict[str, Any]) -> Dict[str, Any]:
    """Type-check ``tsconfig`` and the projects it references (see ``type_coverage.compile_tsconfigs``)."""
    root = tsconfig.parent
    runs = compile_tsconfigs([tsconfig], root, TIMEOUT_SECONDS)
    failed = [run for run in runs if run["status"] == "failed"]
    skipped = [run for run in runs if run["status"] == "skipped"]
    notes = [f"{run.get('tool', 'tsc')} for {os.path.relpath(run['config'], root)}: {run['reason']}".replace("\\", "/")
             for run in skipped]
    result["output"] = "\n".join(f"{os.path.relpath(run['config'], root)}:\n{run['output']}" for run in failed)[-OUTPUT_CHARS:]
    if failed:
        result["status"] = "failed"
        result["error"] = f"{' and '.join(sorted({run.get('tool', 'tsc') for run in failed}))} failed for {len(failed)} project(s)"
    elif any(run.get("timed_out") for run in skipped):
        result.update(status="failed", timed_out=True,
                      error=f"timeout after {TIMEOUT_SECONDS}s (the process tree was killed)")
    elif len(skipped) < len(runs) and not any(run.get("unbuilt") for run in skipped):
        result["status"] = "passed"
        result["skipped_checks"] = notes
    else:
        result["error"] = "; ".join(notes)
    return result


def run_linter(linter: Dict[str, Any], cwd: Path) -> Dict[str, Any]:
    """Run one linter. ``status`` is passed, failed or skipped; a timeout is failed with ``timed_out``."""
    result: Dict[str, Any] = {"name": linter["name"], "status": "skipped", "timed_out": False, "output": "", "error": ""}
    if not linter.get("cmd"):
        result["error"] = linter.get("skip_reason") or "not available"
        return result
    if linter.get("tsconfig"):
        return run_tsc(linter["tsconfig"], result)
    try:
        proc = run_external(linter["cmd"], cwd=cwd, timeout=TIMEOUT_SECONDS, merge_stderr=True)
    except FileNotFoundError:
        result["error"] = f"command not found: {linter['cmd'][0]}"
        return result
    except OSError as exc:
        result["error"] = f"could not start {linter['cmd'][0]}: {exc}"
        return result

    result["output"] = (proc.stdout or "")[-OUTPUT_CHARS:]  # the end: linters print their totals last
    if proc.timed_out:
        result["status"] = "failed"
        result["timed_out"] = True
        result["error"] = f"timeout after {TIMEOUT_SECONDS}s (the process tree was killed)"
        return result
    result["status"] = "passed" if proc.returncode == 0 else "failed"
    if result["status"] == "failed":
        result["error"] = f"exit code {proc.returncode}"
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Run the project's linters and type checkers")
    parser.add_argument("project", nargs="?", default=".")
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print(f"\n{'=' * 60}")
    print("[LINT RUNNER] Unified Linting")
    print(f"{'=' * 60}")
    print(f"Project: {project_path}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    info = detect_project_type(project_path)
    print(f"Type: {info['type']}")
    print(f"Linters: {len(info['linters'])}")
    print("-" * 60)

    if not info["linters"]:
        reason = "no linters apply to this project type"
        print(f"SKIPPED ({reason})")
        print(json.dumps({"script": "lint_runner", "project": str(project_path), "type": info["type"],
                          "checks": [], "status": "skipped", "reason": reason}, indent=2))
        return EXIT_SKIPPED

    results = []
    for linter in info["linters"]:
        print(f"\nRunning: {linter['name']}...")
        result = run_linter(linter, project_path)
        results.append(result)
        if result["status"] == "passed":
            print(f"  [PASS] {linter['name']}")
            for note in result.get("skipped_checks", []):
                print(f"  SKIPPED ({note})")
        elif result["status"] == "skipped":
            print(f"  [SKIP] {linter['name']}: SKIPPED ({result['error']})")
        elif result["timed_out"]:
            print(f"  [TIMEOUT] {linter['name']}: {result['error']}")
        else:
            print(f"  [FAIL] {linter['name']}: {result['error']}")
            for line in result["output"].rstrip().splitlines()[-OUTPUT_LINES:]:
                print(f"  | {line}")  # marked: a "[TIMEOUT]" or "SKIPPED (...)" line of the linter is not the audit's

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for r in results:
        if r["status"] == "skipped":
            print(f"[SKIP] {r['name']} - SKIPPED ({r['error']})")
        elif r["timed_out"]:
            print(f"[TIMEOUT] {r['name']} - {r['error']}")
        else:
            print(f"[{'PASS' if r['status'] == 'passed' else 'FAIL'}] {r['name']}")

    failed = [r for r in results if r["status"] == "failed"]
    ran = [r for r in results if r["status"] != "skipped"]
    status = "failed" if failed else ("passed" if ran else "skipped")
    if status == "skipped":
        print("SKIPPED (no linter could run)")
    print("\n" + json.dumps({"script": "lint_runner", "project": str(project_path), "type": info["type"],
                             "checks": results, "status": status}, indent=2))
    return {"passed": EXIT_PASS, "skipped": EXIT_SKIPPED}.get(status, EXIT_FAIL)


if __name__ == "__main__":
    raise SystemExit(main())
