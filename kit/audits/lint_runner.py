#!/usr/bin/env python3
"""
Lint Runner - Unified linting and type checking.
Runs the linters that apply to the project type.

Usage:
    python lint_runner.py <project_path>

Supports:
    - Node.js: npm run lint, eslint, tsc --noEmit (node_modules/.bin of the project or of a
      parent folder, where workspaces hoist them; never npx)
    - Python: ruff check, mypy (the project's .venv/venv, else a PATH executable, else a
      module of the current interpreter)

A linter that is not installed is SKIPPED, never FAIL and never PASS. When
every linter is skipped the script exits 3 (SKIPPED).

Each linter runs through audit_common.run_external (no terminal input, whole
process tree killed after TIMEOUT_SECONDS). A linter that times out is a
failure: it prints a ``[TIMEOUT]`` line and its JSON entry has
``"timed_out": true``.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import run_external  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
TIMEOUT_SECONDS = 120  # per linter
MAX_LINTERS = 4  # npm lint or eslint, tsc, ruff, mypy: the orchestrators allow MAX_LINTERS * TIMEOUT_SECONDS


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def which(name: str) -> Optional[str]:
    return shutil.which(name)


def local_bin(project_path: Path, name: str) -> Optional[str]:
    """node_modules/.bin executable of the project or of a parent folder (workspaces hoist
    dependencies), as test_runner.py and type_coverage.py look it up."""
    for parent in (project_path, *project_path.parents):
        folder = parent / "node_modules" / ".bin"
        if folder.is_dir():
            found = shutil.which(name, path=str(folder))
            if found:
                return found
    return None


def venv_tool(project_path: Path, name: str) -> Optional[List[str]]:
    """A Python tool installed in the project's ``.venv``/``venv`` (as test_runner.py prefers it)."""
    for venv in (".venv", "venv"):
        for scripts in ("Scripts", "bin"):
            folder = project_path / venv / scripts
            found = shutil.which(name, path=str(folder)) if folder.is_dir() else None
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
            return [sys.executable, "-m", name]
    except (ImportError, ValueError):
        pass
    return None


def _linter(name: str, cmd: Optional[List[str]], args: List[str], missing: str) -> Dict[str, Any]:
    if cmd is None:
        return {"name": name, "cmd": None, "skip_reason": missing}
    return {"name": name, "cmd": cmd + args, "skip_reason": None}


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
            npm = which("npm")
            result["linters"].append(
                _linter("npm lint", [npm] if npm else None, ["run", "lint"], "npm not found on PATH")
            )
        elif "eslint" in deps:
            eslint = local_bin(project_path, "eslint")
            result["linters"].append(
                _linter("eslint", [eslint] if eslint else None, ["."],
                        "eslint is not installed in node_modules/.bin")
            )

        if "typescript" in deps or (project_path / "tsconfig.json").exists():
            tsc = local_bin(project_path, "tsc")
            result["linters"].append(
                _linter("tsc", [tsc] if tsc else None, ["--noEmit"],
                        "tsc is not installed in node_modules/.bin")
            )

    python_markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")
    if any((project_path / name).exists() for name in python_markers):
        result["type"] = "python" if result["type"] == "unknown" else f"{result['type']}+python"
        result["linters"].append(_linter("ruff", venv_tool(project_path, "ruff") or python_tool("ruff"), ["check", "."], "ruff is not installed"))
        if (project_path / "mypy.ini").exists() or (project_path / "pyproject.toml").exists():
            result["linters"].append(_linter("mypy", venv_tool(project_path, "mypy") or python_tool("mypy"), ["."], "mypy is not installed"))

    return result


def run_linter(linter: Dict[str, Any], cwd: Path) -> Dict[str, Any]:
    """Run one linter. ``status`` is passed, failed or skipped; a timeout is failed with ``timed_out``."""
    result: Dict[str, Any] = {"name": linter["name"], "status": "skipped", "timed_out": False, "output": "", "error": ""}
    if not linter.get("cmd"):
        result["error"] = linter.get("skip_reason") or "not available"
        return result
    try:
        proc = run_external(linter["cmd"], cwd=cwd, timeout=TIMEOUT_SECONDS)
    except FileNotFoundError:
        result["error"] = f"command not found: {linter['cmd'][0]}"
        return result
    except OSError as exc:
        result["error"] = f"could not start {linter['cmd'][0]}: {exc}"
        return result

    result["output"] = (proc.stdout or "")[:2000]
    if proc.timed_out:
        result["status"] = "failed"
        result["timed_out"] = True
        result["error"] = f"timeout after {TIMEOUT_SECONDS}s (the process tree was killed)"
        return result
    result["error"] = (proc.stderr or "")[:500]
    result["status"] = "passed" if proc.returncode == 0 else "failed"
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
        elif result["status"] == "skipped":
            print(f"  [SKIP] {linter['name']}: SKIPPED ({result['error']})")
        elif result["timed_out"]:
            print(f"  [TIMEOUT] {linter['name']}: {result['error']}")
        else:
            print(f"  [FAIL] {linter['name']}")
            if result["error"]:
                print(f"  Error: {result['error'][:200]}")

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
