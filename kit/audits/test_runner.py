#!/usr/bin/env python3
"""
Test Runner - Unified test execution and coverage reporting.
Runs the project's tests based on project type.

Usage:
    python test_runner.py <project_path> [--cmd COMMAND] [--coverage] [--timeout SECONDS]
                                         [--log FILE] [--paths FILE [FILE ...]]

The runner is agnostic of the test suite: ``--cmd`` runs any test command (the project's
declared one, ``tech.md`` > Dev environment > Test) with the same time limit, log and
verdict. A ``{paths}`` word in it marks where test files go. The command runs without a
shell: leading ``NAME=value`` words set environment variables, and shell operators
(``&&``, ``|``, ``;``, redirections) are a usage error (exit 2): put chained steps in a
project script. Without ``--cmd`` the command is detected:

    - Node.js: npm test, jest, vitest (project-local binaries only, no downloads)
    - PHP: Pest or PHPUnit from vendor/bin (``composer.json`` ``config.bin-dir``), else the
      ``composer test`` script, else a global ``phpunit`` next to a phpunit.xml
    - Python: pytest when the project declares or needs it, else ``manage.py test`` in a
      Django project, else unittest (the project's .venv/venv interpreter when it exists,
      otherwise the current interpreter)
    - Go (go test -v ./...), Rust (cargo test), .NET (dotnet test), Ruby (rspec, rails test),
      Java with Maven (mvnw or mvn -B test). Gradle prints no test result by default, so
      it needs a declared command whose output shows the results.

``--paths`` runs only the given test files (relative to the project). vitest, jest
(directly, or through ``npm test --`` when the script is that one command), a
``node --test`` script without positional arguments, pytest, unittest, Django, Pest, PHPUnit
(several files from PHPUnit 10.4), rspec, rails test, go test (the packages of the files) and
a declared command with ``{paths}`` take test files; any other test command cannot, so the
whole suite runs and the output says so (``Scope: full suite (...)``, JSON
``"scope": "full suite"`` with ``"paths_ignored"``). A path that does not exist or lies
outside the project is a usage error (exit 2).

Executables are resolved on PATH (npm resolves to npm.cmd on Windows, never
to one in the current directory). The test command runs through audit_common.run_external: it cannot
read the terminal (no watch mode, no prompt) and the whole process tree is
killed when the time limit expires.

Verdict (the exit code follows the 0/1/2/3 contract of the audits):

* PASS (0): the command exited 0 and its output shows that tests ran: a
  recognised summary (unittest, pytest, jest, vitest, node:test, mocha, bun, PHPUnit,
  Pest, RSpec, Jasmine, minitest, cargo, Maven Surefire, dotnet, Playwright, go test -v,
  ExUnit, Bats, the ones of ``_LINE_SUMMARIES``, or a generic "N passed") with at least one passed test and no failed one, or,
  for a format the runner does not parse, a line that says a test passed ("ok 1", a check
  mark, "PASS file"; never a bare count such as "12 tests") and none of a failed one. Both are read in what the test script
  itself printed (npm's pretest and posttest output, echoed command lines and build
  or server lines such as "✓ 34 modules transformed" do not count; the names that Turborepo, Nx,
  pnpm and others put before each line are removed first); see ``_read_output``.
* SKIPPED (3): no test command, runner or declared framework not installed,
  the summary says zero tests ran (a file without any test that node --test counts as one
  is not a test), that every test was skipped (0 passed, 0 failed,
  skipped/pending/ignored > 0) or that only xfail tests ran, the runner reported that it found no
  test file, or the command exited 0 without any test result in its output (for
  example ``"test": "echo ok"``). Nothing was verified: never PASS.
* FAIL (1): any other non-zero exit code, a recognised summary with failed tests
  even when the command exited 0 (observed failures take precedence; every summary
  of the output is added up), a failure line of any known runner in an output that
  exited 0, npm's hooks included (``_FAILURE_SIGNALS``), and a timeout. When a line may be
  a failure or a log line ("2 failed"), it is a failure, unless a known runner printed its
  own summary with passed tests and no failed one. A timeout prints a ``[TIMEOUT]`` line and
  the JSON carries ``"status": "timeout"`` and ``"timed_out": true``.

Code state: when the project is the one this script is installed in (``<project>/.redevkit/audits/``),
the last line before the JSON is ``Tree fingerprint: sha256:...`` (JSON ``"tree_fingerprint"``): what
``code_state.py .`` prints for the code as the run left it. It is left out, and never changes the verdict,
for a subfolder given as the project (the reports record the code state of the whole project), when it
cannot be computed, or when it would take more than ``TREE_FINGERPRINT_SECONDS``: run ``code_state.py`` then.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import functools
import importlib.util
import json
import math
import os
import re
import shlex
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import is_workspace_member, workspace_folders, workspace_root, local_bin, pnpm_packages, run_external, strip_ansi, unsafe_batch_argument, venv_folders, which, which_in  # noqa: E402

tomllib: Any
try:
    import tomllib  # Python 3.11+
except ImportError:  # Python 3.9 and 3.10: pyproject.toml is read by a line scan
    tomllib = None

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
TIMEOUT_SECONDS = 300  # default of --timeout
TAIL_LINES = 40  # lines of test output shown (the end: failures and the summary are there)
TREE_FINGERPRINT_SECONDS = 0.5  # the Tree fingerprint line is printed only when it costs less than this
NO_TESTS_EXIT_CODES = {5}  # pytest "no tests collected", unittest "NO TESTS RAN" (3.12+)
PYTHON_FRAMEWORKS = {"pytest", "unittest"}  # the only commands whose exit 5 means "no tests"
NPM_PLACEHOLDER = "no test specified"  # `npm init` default: echo "Error: no test specified" && exit 1
VITEST_COVERAGE_PROVIDERS = ("@vitest/coverage-v8", "@vitest/coverage-istanbul")
COVERAGE_PROVIDER_MISSING = "coverage provider not installed"
COVERAGE_UNSUPPORTED = "coverage not supported for this test command"
COVERAGE_DECLARED = "coverage not supported for a declared command (add the coverage flags to --cmd)"
NO_TEST_RESULT = "the test command exited 0 but its output shows no test result"
PATHS_TOKEN = "{paths}"  # in --cmd: replaced by the --paths files, removed without them
NO_PATHS_TOKEN = "the declared command has no {paths} token"
SHELL_OPERATOR = re.compile(r"^[;&|<>()]+$|^\d+>")  # a whole word made of operators, or "2>file"
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
DOTNET_PROJECTS = ("*.sln", "*.slnx", "*.csproj", "*.fsproj", "*.vbproj")
# dotnet prints its summary in the OS language ("Aprovado! – Com falha: 0, ..."): English keeps it parseable.
# npm announces its scripts at the log level "notice" (npm 12): a "loglevel=warn" in .npmrc would hide
# where pretest ends and test begins. Nx may print only "3 tasks: 3 succeeded": the static style shows
# what the tasks printed. Python writes to a pipe in the ANSI code page on Windows: accents were lost, and
# a print("✓") failed the test. A NAME=value word of --cmd overrides these.
RUNNER_ENV = {"DOTNET_CLI_UI_LANGUAGE": "en", "VSLANG": "1033", "npm_config_loglevel": "notice",
              "NX_DEFAULT_OUTPUT_STYLE": "static", "PYTHONIOENCODING": "utf-8"}
# A test script that is only `node --test` plus flags takes test files after `npm test --`;
# with a positional argument (a folder, a glob) the files would run in addition to it.
NODE_TEST_SCRIPT = re.compile(r"^node --test(?: --[A-Za-z][\w-]*(?:=\S+)?)*$")
# Vitest options that take the next word as their value. After any other one ("--run", "--coverage",
# an option this list lacks) a word is read as a test filter: the whole suite runs and the output says so.
VITEST_VALUE_OPTIONS = {
    "-c", "--config", "-r", "--root", "--dir", "-p", "--project", "--environment", "--pool", "--reporter", "--outputFile",
    "--mode", "-t", "--testNamePattern", "--shard", "--testTimeout", "--hookTimeout", "--teardownTimeout",
    "--maxWorkers", "--maxConcurrency", "--retry", "--bail", "--exclude", "--configLoader", "--tagsFilter",
}
PACKAGE_MANAGERS = ("npm", "pnpm", "yarn", "bun")
# Words of a package.json script that the shell itself runs: never a tool to install.
SHELL_COMMANDS = {
    "break", "call", "command", "copy", "cp", "del", "do", "done", "echo", "elif", "else", "eval", "exec", "exit",
    "export", "fi", "for", "if", "mkdir", "move", "mv", "popd", "rem", "rm", "rmdir", "set", "sleep", "source",
    "start", "test", "then", "trap", "true", "false", "type", "unset", "wait", "while",
}


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def node_package_installed(project_path: Path, package: str) -> bool:
    """True when ``node_modules/<package>`` exists in the project or in a parent folder."""
    return any(
        (parent / "node_modules" / package / "package.json").is_file()
        for parent in (project_path, *project_path.parents)
    )


def _venv_python(project_path: Path) -> Optional[str]:
    """Interpreter of the project's virtual environment (``.venv`` or ``venv``, or that of its repository), None without one."""
    for venv in venv_folders(project_path):
        for relative in (("Scripts", "python.exe"), ("bin", "python"), ("bin", "python3")):
            candidate = venv / relative[0] / relative[1]
            if candidate.is_file():
                return str(candidate)
    return None


def project_python(project_path: Path) -> str:
    """Interpreter of the project's virtual environment, else the current one."""
    return _venv_python(project_path) or sys.executable


def python_module_available(module: str, python: Optional[str] = None) -> bool:
    """True when ``module`` can be imported by ``python`` (default: the current interpreter)."""
    if python and os.path.normcase(python) != os.path.normcase(sys.executable):
        probe = f"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec({module!r}) else 1)"
        try:
            done = run_external([python, "-c", probe], timeout=30)
        except OSError:
            return False
        return done.returncode == 0 and not done.timed_out
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _python_project(project_path: Path) -> bool:
    markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "pytest.ini", "tox.ini", "Pipfile")
    return any((project_path / name).exists() for name in markers)


# A requirement ("pytest", "pytest[testing]>=8", "pytest==8.3 ; python_version>'3.8'",
# "pytest @ https://..."): the distribution name and nothing that is not a requirement after it.
_REQUIREMENT = re.compile(
    r"^\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[[^\]]*\])?\s*"
    r"(?:(?:[<>=!~]=?|===)[^;@]*)?\s*(?:@[^;]*)?\s*(?:;.*)?$"
)
_INI_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_INI_KEY = re.compile(r"^([^=:\s][^=:]*?)\s*[=:]\s*(.*)$")
_TOML_TABLE = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*$")
_TOML_KEY = re.compile(r"""^\s*("[^"]*"|'[^']*'|[A-Za-z0-9_.-]+)\s*=\s*(.*)$""")
_TOML_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'')


def _names_pytest(requirement: str) -> bool:
    """True for a requirement of pytest or of a pytest plugin (``pytest-cov``, ``pytest_mock``).

    A plugin depends on pytest and only runs under it. ``flake8-pytest-style`` or
    ``types-pytest`` are other tools: their name does not start with ``pytest``.
    """
    match = _REQUIREMENT.match(requirement)
    if not match:
        return False
    name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
    return name == "pytest" or name.startswith("pytest-")


def _requirement_lines(text: str) -> List[str]:
    """The requirement lines of a requirements file or of an INI value: comments
    (a ``#`` at the start or after a space) and option lines (``-r``, ``--hash``) removed."""
    lines = []
    for line in text.splitlines():
        line = re.sub(r"(?:^|\s)[#;].*$", "", line).strip()
        if line and not line.startswith("-"):
            lines.append(line)
    return lines


def _ini_sections(text: str) -> Dict[str, Dict[str, str]]:
    """Sections of an INI file (setup.cfg, tox.ini): name -> key -> value, continuation
    lines joined with newlines. Lenient: comment lines are dropped, duplicates are merged."""
    sections: Dict[str, Dict[str, str]] = {}
    section: Optional[Dict[str, str]] = None
    key: Optional[str] = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped[0] in "#;":
            continue
        header = _INI_SECTION.match(line)
        if header:
            section = sections.setdefault(header.group(1).strip().lower(), {})
            key = None
            continue
        if section is None:
            continue
        if line[0] in " \t" and key is not None:
            section[key] += "\n" + stripped
            continue
        pair = _INI_KEY.match(stripped)
        if pair:
            key = pair.group(1).strip().lower()
            section[key] = pair.group(2)
    return sections


def _ini_declares_pytest(text: str, config_sections: Sequence[str], requirement_keys: Sequence[str]) -> bool:
    """A pytest section (``[tool:pytest]``, ``[pytest]``), or pytest in a requirement value."""
    sections = _ini_sections(text)
    if any(name in sections for name in config_sections):
        return True
    for name, values in sections.items():
        for key, value in values.items():
            # setup.cfg: [options] install_requires/tests_require, [options.extras_require] any
            # key; tox.ini: deps of any [testenv...] section.
            wanted = key in requirement_keys or name == "options.extras_require"
            if wanted and any(_names_pytest(line) for line in _requirement_lines(value)):
                return True
    return False


def _toml_requirements(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """(requirement strings, Poetry dependency names) of a parsed pyproject.toml."""
    def table(value: Any) -> Dict[str, Any]:
        return value if isinstance(value, dict) else {}

    def strings(value: Any) -> List[str]:
        return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []

    project, tool = table(data.get("project")), table(data.get("tool"))
    requirements = strings(project.get("dependencies"))
    for group in table(project.get("optional-dependencies")).values():
        requirements += strings(group)
    for group in table(data.get("dependency-groups")).values():  # PEP 735
        requirements += strings(group)
    requirements += strings(table(tool.get("uv")).get("dev-dependencies"))
    for group in table(table(tool.get("pdm")).get("dev-dependencies")).values():
        requirements += strings(group)
    for env in table(table(tool.get("hatch")).get("envs")).values():
        requirements += strings(table(env).get("dependencies")) + strings(table(env).get("extra-dependencies"))
    poetry = table(tool.get("poetry"))
    names = list(table(poetry.get("dependencies"))) + list(table(poetry.get("dev-dependencies")))
    for group in table(poetry.get("group")).values():
        names += list(table(table(group).get("dependencies")))
    return requirements, names


def _toml_strip_comment(line: str) -> str:
    """``line`` without its ``#`` comment (a ``#`` inside a string is kept)."""
    quote = ""
    escaped = False
    for index, char in enumerate(line):
        if quote:
            if escaped:
                escaped = False  # the character after a backslash (\" too) never closes the string
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "#":
            return line[:index]
    return line


def _toml_scan_declares_pytest(text: str) -> bool:
    """Line scan of pyproject.toml without ``tomllib`` (Python 3.9, 3.10) or when it does not
    parse: a ``[tool.pytest...]`` table, a ``pytest`` key in a dependencies table (Poetry), or
    a pytest requirement string in a dependencies table or array. Comments are ignored."""
    table, key = "", ""
    depth = 0  # open brackets of a multi-line array
    for raw in text.splitlines():
        line = _toml_strip_comment(raw).strip()
        if not line:
            continue
        header = _TOML_TABLE.match(line) if depth == 0 else None
        if header:
            table, key = header.group(1).replace(" ", "").replace('"', "").replace("'", ""), ""
            if table == "tool.pytest" or table.startswith("tool.pytest."):
                return True
            continue
        if depth == 0:
            pair = _TOML_KEY.match(line)
            if not pair:
                continue
            key, line = pair.group(1).strip("\"'"), pair.group(2)
            if "dependencies" in table and _names_pytest(key):
                return True  # [tool.poetry.dependencies] pytest = "^8"
        in_dependencies = ("dependencies" in key or "dependencies" in table or table == "dependency-groups"
                           or table.startswith("dependency-groups."))
        if in_dependencies:
            for match in _TOML_STRING.finditer(line):
                if _names_pytest(match.group(1) if match.group(1) is not None else match.group(2)):
                    return True
        depth = max(depth + line.count("[") - line.count("]"), 0)  # strings with brackets are rare
    return False


def _pyproject_declares_pytest(text: str) -> bool:
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except ValueError:  # TOMLDecodeError: the line scan still reads the declarations
            data = None
        if isinstance(data, dict):
            if isinstance(data.get("tool"), dict) and "pytest" in data["tool"]:
                return True  # [tool.pytest.ini_options]
            requirements, names = _toml_requirements(data)
            return any(_names_pytest(item) for item in requirements + names)
    return _toml_scan_declares_pytest(text)


def _pipfile_declares_pytest(text: str) -> bool:
    """A ``pytest`` key in a package table of a Pipfile (``[packages]``, ``[dev-packages]``)."""
    table = ""
    for raw in text.splitlines():
        line = _toml_strip_comment(raw)
        header = _TOML_TABLE.match(line)
        if header:
            table = header.group(1)
            continue
        pair = _TOML_KEY.match(line)
        if pair and table in ("packages", "dev-packages") and _names_pytest(pair.group(1).strip("\"'")):
            return True
    return False


def _pytest_configured(project_path: Path) -> bool:
    """True when the project declares pytest: ``pytest.ini`` or ``conftest.py``, a pytest
    section (``[tool.pytest.ini_options]``, ``[tool:pytest]`` in setup.cfg, ``[pytest]`` in
    tox.ini), or pytest (or a ``pytest-*`` plugin) in a requirement of ``requirements*.txt``,
    the pyproject.toml dependency lists, setup.cfg options, tox.ini ``deps`` or a Pipfile. The word in a
    comment or in another tool's name (``flake8-pytest-style``) is not a declaration."""
    if (project_path / "pytest.ini").exists() or (project_path / "conftest.py").exists():
        return True
    checks = [(path, lambda text: any(_names_pytest(line) for line in _requirement_lines(text)))
              for path in sorted(project_path.glob("requirements*.txt"))]
    checks += [
        (project_path / "pyproject.toml", _pyproject_declares_pytest),
        (project_path / "setup.cfg", lambda text: _ini_declares_pytest(
            text, ("tool:pytest",), ("install_requires", "tests_require", "setup_requires"))),
        (project_path / "tox.ini", lambda text: _ini_declares_pytest(text, ("pytest",), ("deps",))),
        (project_path / "Pipfile", _pipfile_declares_pytest),
    ]
    for path, declares in checks:
        try:
            if path.is_file() and declares(path.read_text("utf-8", errors="ignore")):
                return True
        except OSError:
            continue
    return False


def _package_holds_tests(folder: Path, seen: Optional[set] = None) -> bool:
    """True when a package below ``folder`` holds a ``test*.py``: unittest discovery from
    ``folder`` reaches it (it descends only into folders with ``__init__.py``, at any depth)."""
    seen = set() if seen is None else seen
    try:
        real = os.path.realpath(str(folder))
        if real in seen:
            return False  # a symlink loop
        seen.add(real)
        entries = sorted(entry for entry in folder.iterdir() if entry.is_dir())
    except OSError:
        return False
    for entry in entries:
        if (entry / "__init__.py").is_file() and (any(entry.glob("test*.py")) or _package_holds_tests(entry, seen)):
            return True
    return False


def _unittest_start_dirs(project_path: Path) -> List[str]:
    """Start directories for ``unittest discover``, relative to the project.

    From the project root unittest only finds ``test*.py`` in the root and in packages
    below it, so the usual ``tests/test_x.py`` without ``tests/__init__.py`` is invisible
    ("no tests found" although tests exist, even failing ones). Every supported location
    that holds tests is a start: the root when it has a ``test*.py`` or a package below it
    holds one (``tests/`` with ``__init__.py``, ``mypkg/tests/``), and each of
    ``tests``/``test`` that is not a package and holds one. A package folder is never a
    start of its own: the root discovery finds it, and it does not enter a folder that is
    not a package, so no test is discovered twice.
    """
    root_tests = any(project_path.glob("test*.py")) or _package_holds_tests(project_path)
    starts = ["."] if root_tests else []
    for name in ("tests", "test"):
        folder = project_path / name
        if folder.is_dir() and not (folder / "__init__.py").exists() and any(folder.glob("test*.py")):
            starts.append(name)
    # A folder below tests/ or test/ that no start reaches (tests/unit/ without __init__.py):
    # discovery would skip its tests in silence, even failing ones. It becomes a start of its own.
    for name in ("tests", "test"):
        for folder in _test_folders(project_path / name):
            rel = folder.relative_to(project_path).as_posix()
            if not any(_discovery_reaches(project_path, start, rel) for start in starts):
                starts.append(rel)
    return starts


_SKIPPED_TEST_DIRS = {"__pycache__", "node_modules", "fixtures", "site-packages"}
_NOT_PROJECT_CODE = {"venv", "env", "vendor", "build", "dist"}  # not entered from the project root


def _test_folders(top: Path) -> List[Path]:
    """Folders below ``top`` (not ``top`` itself) that hold a ``test*.py``, in sorted order.
    Hidden folders, ``__pycache__``, ``node_modules``, ``fixtures`` and symlinked folders are not entered."""
    found: List[Path] = []
    if not top.is_dir():
        return found
    for current, dirs, files in os.walk(str(top)):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _SKIPPED_TEST_DIRS
                         and not os.path.islink(os.path.join(current, d)))
        path = Path(current)
        if path != top and any(f.startswith("test") and f.endswith(".py") for f in files):
            found.append(path)
    return found


def _discovery_reaches(project_path: Path, start: str, rel: str) -> bool:
    """True when ``unittest discover -s start`` finds the tests of folder ``rel``: it is the
    start, or every folder from below the start down to ``rel`` is a package."""
    if rel == start:
        return True
    prefix = "" if start == "." else start + "/"
    if not rel.startswith(prefix):
        return False
    parts = rel[len(prefix):].split("/")
    base = project_path if start == "." else project_path / start
    for index in range(len(parts)):
        if not (base.joinpath(*parts[: index + 1]) / "__init__.py").is_file():
            return False
    return True


# ``unittest discover`` takes one start directory. Several starts run one after the other,
# each ``discover -v -s <start> -t <start>`` in its own process, so a start never sees the
# modules or the sys.path entries of another (tests/helpers.py and test/helpers.py each
# import their own, also inside a test). Each prints its own summary; the runner adds them
# up. Exit code: 1 when a start failed, 5 when no start ran a test (as unittest 3.12+),
# else 0.
UNITTEST_MULTI = (
    "import subprocess, sys\n"
    "codes = []\n"
    "for start in sys.argv[1:]:\n"
    "    print('[unittest] discover -s ' + start, flush=True)\n"
    "    codes.append(subprocess.call([sys.executable, '-m', 'unittest', 'discover', '-v', '-s', start, '-t', start]))\n"
    "sys.exit(1 if any(code not in (0, 5) for code in codes) else 5 if all(code == 5 for code in codes) else 0)\n"
)
UNITTEST_MULTI_LABEL = '"<unittest discover -s START, one process per start>"'  # shown instead of the script


def _unittest_command(python: str, project_path: Path) -> List[str]:
    """``unittest discover`` of every start directory (see ``_unittest_start_dirs``)."""
    starts = _unittest_start_dirs(project_path)
    if len(starts) > 1:
        return [python, "-c", UNITTEST_MULTI, *starts]
    extra = ["-s", starts[0]] if starts and starts[0] != "." else []
    return [python, "-m", "unittest", "discover", "-v", *extra]


# ``--paths`` with unittest: each argument is a start folder and the modules to run from it,
# joined with "::". One process per start, for the same reason as above. As in discovery, the
# start comes first in sys.path, so ``import helpers`` finds the sibling of the test module.
UNITTEST_PATHS = (
    "import subprocess, sys\n"
    "run = ('import os, sys, unittest; sys.path.insert(0, os.path.abspath(sys.argv[1])); '\n"
    "       'unittest.main(module=None, argv=[\"python -m unittest\", \"-v\", *sys.argv[2:]])')\n"
    "codes = []\n"
    "for group in sys.argv[1:]:\n"
    "    start, *modules = group.split('::')\n"
    "    print('[unittest] ' + start + ': ' + ' '.join(modules), flush=True)\n"
    "    codes.append(subprocess.call([sys.executable, '-c', run, start, *modules]))\n"
    "sys.exit(1 if any(code not in (0, 5) for code in codes) else 5 if all(code == 5 for code in codes) else 0)\n"
)
UNITTEST_PATHS_LABEL = '"<unittest of the given modules, one process per START::MODULE>"'
_LABELS = {UNITTEST_MULTI: UNITTEST_MULTI_LABEL, UNITTEST_PATHS: UNITTEST_PATHS_LABEL}


def _unittest_paths_command(python: str, project_path: Path, paths: Sequence[str]) -> List[str]:
    """The unittest command of selected test files, each imported from the folder discovery
    imports it from: the closest one above the file that is not a package."""
    if any(not path.endswith(".py") for path in paths):
        return [python, "-m", "unittest", "-v", *paths]  # a folder: unittest reports what it cannot load
    groups: Dict[str, List[str]] = {}
    for path in paths:
        parts = Path(path).with_suffix("").parts
        top = len(parts) - 1
        while top > 0 and project_path.joinpath(*parts[:top], "__init__.py").is_file():
            top -= 1
        groups.setdefault("/".join(parts[:top]) or ".", []).append(".".join(parts[top:]))
    if list(groups) == ["."]:
        return [python, "-m", "unittest", "-v", *paths]
    return [python, "-c", UNITTEST_PATHS, *("::".join([start, *modules]) for start, modules in groups.items())]


def _empty_result() -> Dict[str, Any]:
    return {
        "type": "unknown",
        "framework": None,
        "cmd": None,
        "coverage_cmd": None,
        "coverage_skip_reason": COVERAGE_UNSUPPORTED,
        "paths_skip_reason": None,  # why --paths files cannot be handed to a framework that takes files
        "only_runner": None,  # the test runner, when the command runs nothing else (see _judge_output)
        "skip_reason": "no test framework detected",
        "other_suites": [],  # suites that the command does not run
    }


def _runnable(result: Dict[str, Any], framework: str, cmd: List[str],
              coverage_cmd: Optional[List[str]] = None,
              coverage_skip_reason: str = COVERAGE_UNSUPPORTED) -> Dict[str, Any]:
    result.update({
        "framework": framework, "cmd": cmd, "coverage_cmd": coverage_cmd,
        "coverage_skip_reason": coverage_skip_reason, "skip_reason": None,
    })
    return result


def _not_runnable(result: Dict[str, Any], framework: Optional[str], reason: str) -> Dict[str, Any]:
    result.update({"framework": framework, "cmd": None, "skip_reason": reason})
    return result


def _read_json(path: Path) -> Dict[str, Any]:
    """The JSON object in ``path`` (a BOM is accepted), {} when unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _shell_words(text: str) -> List[str]:
    """The words of a command line, shell operators as words of their own. ValueError on
    unbalanced quotes. Quotes group words; on Windows a backslash is a path separator, not an
    escape; ``#`` is an ordinary character (``mvn -Dtest=Class#method``)."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|<>()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    if os.name == "nt":
        lexer.escape = ""
    return list(lexer)


# "set CI=1 && eslint .", outside of quotes: cmd.exe keeps the space before "&&" in the value.
_SET_BY_CMD = re.compile(r""""[^"]*"|'[^']*'|(?<![\w-])(set) ([A-Za-z_]\w*=[^&|<>()"']*)(?=&)""", re.IGNORECASE)


def _script_steps(script: Any, groups: bool = False) -> Optional[List[List[str]]]:
    """The commands of one package.json script as word lists: steps joined with ``&&``, ``||``,
    ``|`` or ``;`` are split, redirections and leading NAME=value words are dropped. None when
    the script cannot be read. With ``groups``, the parentheses of a subshell are steps too
    and the leading NAME=value words stay."""
    if not isinstance(script, str):
        return None
    if groups and os.name == "nt":
        script = _SET_BY_CMD.sub(lambda match: f'{match.group(1)} "{match.group(2)}"' if match.group(1) else match.group(0), script)
    try:
        words = _shell_words(script)
    except ValueError:
        return None
    steps: List[List[str]] = [[]]
    redirected = False
    for word in words:
        if SHELL_OPERATOR.match(word):
            redirected = "<" in word or ">" in word
            if not redirected:
                steps += [[mark] for mark in word if groups and mark in "()"] + [[]]
        elif redirected:
            redirected = False  # the file of the redirection
        elif steps[-1] or groups or not ENV_ASSIGNMENT.match(word):
            steps[-1].append(word)
    return [step for step in steps if step]


def _delegated_script(step: Sequence[str], scripts: Dict[str, Any]) -> Optional[str]:
    """The script of the same package.json that a step such as ``npm run test:unit`` runs."""
    if len(step) < 2 or step[0] not in PACKAGE_MANAGERS:
        return None
    own = list(step[1: step.index("--")] if "--" in step else step[1:])
    names = [word for word in own if word not in ("-s", "--silent")]
    if names and names[0] in ("run", "run-script"):
        names = names[1:]
    elif step[0] == "npm" and names[:1] != ["test"]:
        return None
    # Another option (--workspace, --prefix) may run the script of another package.
    if not names or any(word.startswith("-") for word in names) or names[0] not in scripts:
        return None
    return names[0]


def _script_commands(scripts: Dict[str, Any], name: str, seen: Optional[set] = None) -> List[List[str]]:
    """Every command the script ``name`` runs, ``npm run other`` replaced by the commands of
    ``other``. Empty when the script cannot be read."""
    seen = set() if seen is None else seen
    seen.add(name)
    commands: List[List[str]] = []
    for step in _script_steps(scripts.get(name)) or []:
        other = _delegated_script(step, scripts)
        if other and other not in seen:
            commands += _script_commands(scripts, other, seen)
        else:
            commands.append(step)
    return commands


def _script_framework(commands: Sequence[Sequence[str]], declared: Sequence[str]) -> Optional[str]:
    """The declared framework the commands of the test script name; the first declared one when
    they call a package manager in a way that hides what runs (``npm test --workspaces``)."""
    for name in declared:
        if any(re.search(rf"(?<![\w-]){name}(?![\w-])", " ".join(command)) for command in commands):
            return name
    opaque = any(command[0] in PACKAGE_MANAGERS for command in commands)
    return declared[0] if opaque and declared else None


def _framework_call(scripts: Dict[str, Any], framework: str) -> Optional[Tuple[List[str], bool]]:
    """(arguments, options pass) of ``framework`` when it is all the test script runs, directly or
    through ``npm run other``; else None. Options do not pass through an ``npm run`` without
    ``--``: npm keeps them for itself."""
    name, options_pass = "test", True
    extra: List[str] = []
    seen: set = set()
    while name not in seen:
        seen.add(name)
        steps = _script_steps(scripts.get(name))
        if not steps or len(steps) != 1:
            return None
        step = steps[0]
        other = _delegated_script(step, scripts)
        if other is None:
            position = next((i for i, word in enumerate(step) if Path(word).stem.lower() == framework), None)
            return None if position is None else (step[position + 1:] + extra, options_pass)
        options_pass = options_pass and (step[0] != "npm" or "--" in step)
        extra = [word for word in step[step.index(other) + 1:] if word != "--"] + extra
        name = other
    return None


def _script_takes_files(call: Optional[Tuple[List[str], bool]], framework: str) -> bool:
    """True when files added after ``npm test --`` are the only tests ``framework`` runs."""
    if call is None:
        return False
    arguments, options_pass = call
    if framework == "jest":  # --runTestsByPath must reach jest; it replaces the patterns of the script
        return options_pass
    if arguments[:1] and arguments[0] in ("run", "watch", "dev"):
        arguments = arguments[1:]
    # vitest adds the files to the filters of the script ("vitest run src", "vitest --run src"). Only
    # the word after an option that takes a value is no filter ("--config vite.config.ts").
    for index, word in enumerate(arguments):
        if not word.startswith("-") and (index == 0 or arguments[index - 1] not in VITEST_VALUE_OPTIONS):
            return False
    return True


def script_manager(pkg: Any) -> str:
    """The package manager that runs the scripts: npm, unless ``devEngines.packageManager`` asks only for
    others (``pnpm init`` writes it since pnpm 11). npm then refuses every script (EBADDEVENGINES).
    Shared with lint_runner.py."""
    engines = pkg.get("devEngines") if isinstance(pkg, dict) else None
    wanted = engines.get("packageManager") if isinstance(engines, dict) else None
    entries = [entry for entry in (wanted if isinstance(wanted, list) else [wanted]) if isinstance(entry, dict)]
    names = [entry.get("name") for entry in entries]
    if not entries or "npm" in names or entries[-1].get("onFail") in ("warn", "ignore"):
        return "npm"
    return next((name for name in names if name in PACKAGE_MANAGERS), "npm")


def _script_coverage_command(run: List[str], call: Optional[Tuple[List[str], bool]]) -> Optional[List[str]]:
    """``npm test`` with coverage on, or None when the script runs more than the framework, keeps the
    option for itself (``npm run`` without ``--``) or has coverage options of its own: given twice,
    ``--coverage`` is an error in vitest."""
    if call is None:
        return None
    arguments, options_pass = call
    own = [word for word in arguments if re.match(r"--(?:no-)?(?:coverage|collect-?coverage)\b", word, re.IGNORECASE)]
    if own:
        already_on = all(re.match(r"--(?:coverage(?:\.enabled)?|collectCoverage)(?:=true)?$", word) for word in own)
        return run if already_on else None
    if not options_pass:
        return None
    return [*run, "--", "--coverage"] if len(run) == 2 else [*run, "--coverage"]


# Packages whose commands have other names (npm view <package> bin, 2026-12).
PACKAGE_COMMANDS = {
    "typescript": "tsc", "@angular/cli": "ng", "@nestjs/cli": "nest", "@playwright/test": "playwright",
    "@babel/cli": "babel", "@cucumber/cucumber": "cucumber-js", "@web/test-runner": "wtr web-test-runner",
    "@wdio/cli": "wdio", "@vue/cli-service": "vue-cli-service", "@stencil/core": "stencil", "jest-cli": "jest",
}


def tool_names(deps: Dict[str, Any]) -> set:
    """Names under which a script may call a declared package: "eslint", "biome" for "@biomejs/biome",
    "tsc" for "typescript". Types have no command: "@types/node" is not "node"."""
    packages = {name for name in deps if not name.startswith("@types/")}
    return (packages | {name.rsplit("/", 1)[-1] for name in packages}
            | {command for name in packages for command in PACKAGE_COMMANDS.get(name, "").split()})


def _started_tool(command: Sequence[str], declared: set) -> str:
    """The first word of a command, or the declared tool it starts through ``npx``, ``pnpm exec``, ``yarn``, ..."""
    words = [word for word in command[1:] if not word.startswith("-")]
    if command[0] in PACKAGE_MANAGERS and words[:1] and words[0] in ("exec", "run", "x"):
        words = words[1:]
    launcher = command[0] in PACKAGE_MANAGERS or command[0] in ("npx", "pnpx", "bunx")
    return words[0] if launcher and words[:1] and words[0] in declared else command[0]


def _without_cross_env(command: Sequence[str]) -> Sequence[str]:
    """``cross-env NAME=value vitest run`` as ``vitest run``."""
    if command[0] not in ("cross-env", "cross-env-shell"):
        return command
    first = next((i for i, word in enumerate(command[1:], 1) if not ENV_ASSIGNMENT.match(word)), 0)
    return command[first:]


def script_tools(scripts: Dict[str, Any], names: Sequence[str], declared: set) -> List[str]:
    """The tools that the scripts ``names`` start in the project folder, in order: the first word of
    each command, without shell words, paths and expansions. Shared with lint_runner.py."""
    tools: List[str] = []
    for name in names:
        for command in _script_commands(scripts, name):
            tool = _started_tool(command, declared)
            if tool in ("cd", "pushd"):
                break  # the next commands run in another folder, with its own node_modules
            if re.match(r"^[A-Za-z@][\w@.-]*$", tool) and tool.lower() not in SHELL_COMMANDS:
                tools.append(tool)
    return tools


def _missing_script_tool(project_path: Path, scripts: Dict[str, Any], deps: Dict[str, Any]) -> Optional[str]:
    """A tool of the test script (or of its npm hooks) that waits for the package install, or None.

    Without it ``npm test`` can only fail with "command not found", which says nothing about the
    code. A tool that is missing although the packages are installed, and that no dependency
    names, is a broken script: it runs and fails.
    """
    folders = (project_path, *project_path.parents)
    if not deps or any((folder / ".pnp.cjs").is_file() for folder in folders):  # Yarn PnP has no node_modules
        return None
    installed = any((folder / "node_modules").is_dir() for folder in folders)
    declared = tool_names(deps)
    for tool in script_tools(scripts, ("pretest", "test", "posttest"), declared):
        if (not installed or tool in declared) and not local_bin(project_path, tool) and not which(tool):
            return tool
    return None


def _detect_node(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    package_json = project_path / "package.json"
    if not package_json.exists():
        return None
    result["type"] = "node"
    try:
        pkg = json.loads(package_json.read_text(encoding="utf-8-sig"))  # npm accepts a BOM
    except (OSError, ValueError) as exc:  # ValueError: invalid JSON or invalid UTF-8
        pkg = {}
        result["skip_reason"] = f"package.json could not be read: {exc}"
    scripts = pkg.get("scripts", {}) if isinstance(pkg, dict) else {}
    deps: Dict[str, Any] = {}
    if isinstance(pkg, dict):
        for section in ("dependencies", "devDependencies"):
            if isinstance(pkg.get(section), dict):
                deps.update(pkg[section])

    scripts = scripts if isinstance(scripts, dict) else {}
    test_script = scripts.get("test")
    placeholder = isinstance(test_script, str) and NPM_PLACEHOLDER in test_script
    has_script = not placeholder and "test" in scripts
    declared = [name for name in ("vitest", "jest") if name in deps]
    commands = _script_commands(scripts, "test") if has_script else []
    # A workspace package runs the vitest or jest that the root package.json declares.
    declared += [name for name in ("vitest", "jest") if name not in declared and local_bin(project_path, name)
                 and any(_started_tool(_without_cross_env(command), {name}) == name for command in commands)]
    framework = declared[0] if declared else None
    if commands:
        # The script decides what runs, not the dependency list: jest may be declared (for its
        # types, for another package) while the tests run with ``node --test``.
        framework = _script_framework(commands, declared)

    coverage_cmd = None
    coverage_skip_reason = COVERAGE_UNSUPPORTED
    binary = local_bin(project_path, framework) if framework else None
    call = _framework_call(scripts, framework) if framework and has_script else None
    manager = script_manager(pkg)
    npm = which(manager) if has_script else None
    # pnpm hands a "--" to the script: the options follow "pnpm run test" directly.
    run = [str(npm), "test"] if manager == "npm" else [str(npm), "run", "test"]
    # Coverage goes through the script: the framework alone would drop its --config, --project, folder
    # and environment, and judge another set of tests.
    script_coverage = _script_coverage_command(run, call) if npm else None
    if has_script and not script_coverage:
        pass
    elif framework == "vitest":
        if binary and any(node_package_installed(project_path, name) for name in VITEST_COVERAGE_PROVIDERS):
            coverage_cmd = script_coverage or [binary, "run", "--coverage"]
        else:
            # Without its provider ``vitest --coverage`` fails before running any test.
            coverage_skip_reason = COVERAGE_PROVIDER_MISSING
    elif framework == "jest" and binary:
        coverage_cmd = script_coverage or [binary, "--coverage"]

    if placeholder and not framework:
        # Not a test command: the next stacks are tried, else SKIPPED.
        result["skip_reason"] = "package.json test script is the npm placeholder (no test specified)"
        return None
    if framework and not binary:
        # The declared framework is not installed: `npm test` could only fail with
        # "command not found". Nothing can be verified until the dependencies are installed.
        return _not_runnable(
            result, framework, f"{framework} is not installed in node_modules/.bin (run the package install first)"
        )
    if has_script:
        if not framework and isinstance(test_script, str) and NODE_TEST_SCRIPT.match(test_script.strip()):
            framework = "node --test"
        if not npm:
            return _not_runnable(result, framework or "npm test", f"{manager} not found on PATH")
        missing = _missing_script_tool(project_path, scripts, deps)
        if missing:
            return _not_runnable(
                result, framework or "npm test",
                f"{missing} is not in node_modules/.bin or on PATH (run the package install first)"
            )
        only = [name for name in ("vitest", "jest", *_PLAIN_SUMMARY_LINES) if _framework_call(scripts, name)]
        result["only_runner"] = "node --test" if framework == "node --test" else only[0] if len(only) == 1 else None
        if framework in ("vitest", "jest") and not _script_takes_files(call, framework):
            result["paths_skip_reason"] = f"the test script does not hand selected files to {framework} alone"
        return _runnable(result, framework or "npm test", run, coverage_cmd, coverage_skip_reason)
    nx = local_bin(project_path, "nx") if framework and (project_path / "nx.json").is_file() else None
    if nx and task_plan("nx", ["run-many", "-t", "test"], ["test"], project_path, {}) == []:
        others = _nx_test_names(project_path)
        if others:
            return _not_runnable(result, "nx", f"no project of the Nx workspace has a task test, but some have {', '.join(others)}: "
                                 f"run each one that is a test suite with --cmd \"npx nx run-many -t <name>\"")
        nx = None  # no project has a task for its tests: the framework at the root runs them
    if nx:  # each project has its own configuration: the framework alone, at the root, reads them wrong
        result["paths_skip_reason"] = "nx runs the tests of each project"
        return _runnable(result, "nx", [nx, "run-many", "-t", "test"], None, COVERAGE_UNSUPPORTED)
    if framework:
        cmd = [binary, "run"] if framework == "vitest" else [binary]
        return _runnable(result, framework, cmd, coverage_cmd, coverage_skip_reason)
    named = [name for name in scripts if re.match(r"tests?[:_-]", name) and not re.search(r"[:_-](?:watch\w*|ui|debug|inspect|cov\w*)(?![^:_-])", name)]
    if named:
        result["skip_reason"] = (f"package.json has no test script, but has {', '.join(named)}: run each one that is a test suite "
                                 f"with --cmd \"{manager} run <name>\"")
    return None  # a package.json without tests (a PHP or Python app's front end): next stacks


def _phpunit_version(project_path: Path) -> Optional[Tuple[int, int]]:
    """(major, minor) of the installed phpunit/phpunit (vendor/composer/installed.json)."""
    data: Any
    try:
        data = json.loads((project_path / "vendor" / "composer" / "installed.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    packages = data.get("packages", []) if isinstance(data, dict) else data  # Composer 2 / Composer 1
    for package in packages if isinstance(packages, list) else []:
        if isinstance(package, dict) and package.get("name") == "phpunit/phpunit":
            match = re.match(r"v?(\d+)(?:\.(\d+))?", str(package.get("version", "")))
            return (int(match.group(1)), int(match.group(2) or 0)) if match else None
    return None


def _detect_php(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    composer_json = project_path / "composer.json"
    configs = ("phpunit.xml", "phpunit.xml.dist", "phpunit.dist.xml")
    has_config = any((project_path / name).is_file() for name in configs)
    if not composer_json.is_file() and not has_config:
        return None
    result["type"] = "php"
    composer = _read_json(composer_json)
    deps: Dict[str, Any] = {}
    for section in ("require", "require-dev"):
        if isinstance(composer.get(section), dict):
            deps.update(composer[section])
    config = composer.get("config") if isinstance(composer.get("config"), dict) else {}
    bin_dir = str(config.get("bin-dir") or "vendor/bin").strip("/\\") or "vendor/bin"
    packages = {"pest": "pestphp/pest", "phpunit": "phpunit/phpunit"}
    php = which("php")
    for name, package in packages.items():  # Pest first: it runs the PHPUnit tests too
        if (project_path / bin_dir / name).is_file():
            if not php:
                return _not_runnable(result, name, "php not found on PATH")
            return _runnable(result, name, [php, f"{bin_dir}/{name}"])
    declared = [name for name, package in packages.items() if package in deps]
    if declared:
        return _not_runnable(
            result, declared[0], f"{declared[0]} is not installed in {bin_dir} (run composer install first)"
        )
    scripts = composer.get("scripts") if isinstance(composer.get("scripts"), dict) else {}
    if "test" in scripts:
        composer_bin = which("composer")
        if not composer_bin:
            return _not_runnable(result, "composer test", "composer not found on PATH")
        return _runnable(result, "composer test", [composer_bin, "test"])
    global_phpunit = which("phpunit") if has_config else None
    if global_phpunit:
        return _runnable(result, "phpunit", [global_phpunit])
    result["skip_reason"] = "no PHP test runner (Pest or PHPUnit in composer.json, a composer test script)"
    return None


def _python_tests_present(project_path: Path) -> bool:
    """A pytest configuration or a test module: the project's tests are Python."""
    if _pytest_configured(project_path):
        return True
    for folder in (project_path, project_path / "tests", project_path / "test"):
        if folder.is_dir() and (any(folder.glob("test_*.py")) or any(folder.glob("*_test.py"))):
            return True
    return False


def _python_test_modules(project_path: Path) -> List[Path]:
    """Every ``test*.py`` and ``*_test.py`` of the project, outside environments, build output,
    fixtures and hidden folders."""
    return [path for path in _project_files(project_path)
            if path.name.endswith("_test.py") or (path.name.startswith("test") and path.name.endswith(".py"))]


def _undeclared_pytest_use(project_path: Path, by_name: bool = False) -> Optional[str]:
    """What the test modules say about pytest when no file declares it: ``"required"`` when one
    imports pytest, ``"needed"`` when some tests are invisible to unittest (test functions, plain
    ``Test`` classes, ``*_test.py`` modules, folders its discovery does not reach), else None.
    ``by_name`` leaves the folders out: Django has a discovery of its own."""
    needed = False
    plain, mixins = set(), set()  # ``class Common:`` with tests, and those that ``class FooTest(Common, TestCase)`` runs
    starts = _unittest_start_dirs(project_path)
    for path in _python_test_modules(project_path):
        try:
            body = ast.parse(path.read_bytes()).body
        except (OSError, SyntaxError, ValueError, RecursionError):
            continue  # the test run itself reports it
        for node in body:
            if isinstance(node, ast.Import) and any(name.name.split(".")[0] == "pytest" for name in node.names):
                return "required"
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "pytest" and not node.level:
                return "required"
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                needed = True
            if isinstance(node, ast.ClassDef):
                if len(node.bases) > 1:
                    mixins |= {base.id if isinstance(base, ast.Name) else getattr(base, "attr", "") for base in node.bases}
                tests = any(isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test")
                            for item in node.body)
                folder = path.parent.relative_to(project_path).as_posix()
                if tests and not node.bases and path.name.startswith("test"):
                    plain.add(node.name)
                elif tests and (not path.name.startswith("test")
                              or not by_name and not any(_discovery_reaches(project_path, start, folder) for start in starts)):
                    needed = True
    return "needed" if needed or plain - mixins else None


def _django_project(project_path: Path) -> bool:
    """True when the root ``manage.py`` is Django's (``startproject`` writes DJANGO_SETTINGS_MODULE in it)."""
    try:
        text = (project_path / "manage.py").read_text("utf-8", errors="ignore")
    except OSError:
        return False
    return "DJANGO_SETTINGS_MODULE" in text or re.search(r"^\s*(?:from|import) django\b", text, re.MULTILINE) is not None


def _detect_python(project_path: Path, result: Dict[str, Any], require_tests: bool = False) -> Optional[Dict[str, Any]]:
    """With ``require_tests`` (before the other stacks) a Python manifest and Python tests are
    needed. As the last resort one of them is enough: the test modules of a project without a
    manifest must not hide the suite of its ``go.mod``. A Django project counts as one with tests:
    they live in its apps (``polls/tests.py``)."""
    django = _django_project(project_path)
    tests_present = django or _python_tests_present(project_path)
    if require_tests:
        if not _python_project(project_path) or not tests_present:
            return None
    elif not _python_project(project_path) and not tests_present and not any(
            _test_folders(project_path / name) for name in ("tests", "test")):
        return None
    result["type"] = "python"
    python = project_python(project_path)
    declared = _pytest_configured(project_path)
    undeclared_use = None if declared else _undeclared_pytest_use(project_path)
    if django and not declared and undeclared_use != "required":
        # Django's own runner loads the settings and creates the test database; unittest and a pytest
        # without pytest-django cannot import the models. It must not ask about an old test database.
        if not python_module_available("django", python):
            return _not_runnable(result, "django", f"django is not installed for {python}")
        result["pytest_only_tests"] = _undeclared_pytest_use(project_path, by_name=True) == "needed"
        return _runnable(result, "django", [python, "manage.py", "test", "--noinput"])
    if (declared or undeclared_use) and python_module_available("pytest", python):
        # pytest reads test_*.py only: without a declaration, the files unittest reads count too.
        extra = [] if declared else ["-o", "python_files=test*.py *_test.py"]
        cmd = [python, "-m", "pytest", "-v", *extra]
        result["only_runner"] = "pytest"
        if python_module_available("pytest_cov", python):
            return _runnable(result, "pytest", cmd,
                             [python, "-m", "pytest", "--cov", "--cov-report=term-missing", *extra])
        return _runnable(result, "pytest", cmd, None, COVERAGE_PROVIDER_MISSING)
    if declared or undeclared_use == "required":
        return _not_runnable(result, "pytest", f"pytest is not installed for {python}")
    result["only_runner"] = "unittest"
    result["pytest_only_tests"] = undeclared_use == "needed"
    return _runnable(result, "unittest", _unittest_command(python, project_path))


def _detect_tool(result: Dict[str, Any], kind: str, framework: str, tool: str, args: List[str],
                 coverage_args: Optional[List[str]] = None) -> Dict[str, Any]:
    result["type"] = kind
    found = which(tool)
    if not found:
        return _not_runnable(result, framework, f"{tool} not found on PATH")
    return _runnable(result, framework, [found, *args], [found, *coverage_args] if coverage_args else None)


def _detect_go(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not (project_path / "go.mod").is_file():
        return None
    # Without -v go prints only "ok <package>", also when every test in it called t.Skip.
    return _detect_tool(result, "go", "go test", "go", ["test", "-v", "./..."], ["test", "-v", "-cover", "./..."])


def _detect_rust(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not (project_path / "Cargo.toml").is_file():
        return None
    return _detect_tool(result, "rust", "cargo test", "cargo", ["test"])


def _detect_dotnet(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    solutions = sorted(p.name for pattern in ("*.sln", "*.slnx") for p in project_path.glob(pattern))
    projects = sorted(p.name for pattern in DOTNET_PROJECTS[2:] for p in project_path.glob(pattern))
    if not solutions and not projects:
        return None
    if len(solutions) > 1 or (not solutions and len(projects) > 1):
        result["type"] = "dotnet"
        return _not_runnable(result, "dotnet test",
                             "several .NET solution or project files at the root: declare the test command (--cmd)")
    return _detect_tool(result, "dotnet", "dotnet test", "dotnet", ["test", *solutions])


def _detect_ruby(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    gemfile = project_path / "Gemfile"
    if not gemfile.is_file():
        return None
    result["type"] = "ruby"
    gems = ""
    for name in ("Gemfile", "Gemfile.lock"):
        try:
            gems += (project_path / name).read_text("utf-8", errors="ignore")
        except OSError:
            continue
    if (project_path / ".rspec").is_file() or re.search(
            r"""^[ \t]*gem[ (]+["']rspec(?:-rails|-core)?["']|^    rspec(?:-rails|-core)? \(""", gems, re.MULTILINE):
        bundle = which("bundle")
        if not bundle:
            return _not_runnable(result, "rspec", "bundle not found on PATH")
        return _runnable(result, "rspec", [bundle, "exec", "rspec"])
    if (project_path / "bin" / "rails").is_file() and (project_path / "test").is_dir():
        ruby = which("ruby")
        if not ruby:
            return _not_runnable(result, "rails test", "ruby not found on PATH")
        return _runnable(result, "rails test", [ruby, "bin/rails", "test"])
    result["skip_reason"] = "no Ruby test runner (rspec in the Gemfile, or bin/rails with a test folder)"
    return None


def _detect_jvm(project_path: Path, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if (project_path / "pom.xml").is_file():
        result["type"] = "java"
        wrapper = which_in(project_path, "mvnw")  # mvnw.cmd on Windows
        if wrapper:
            return _runnable(result, "maven", [wrapper, "-B", "test"])
        return _detect_tool(result, "java", "maven", "mvn", ["-B", "test"])
    gradle = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
    if any((project_path / name).is_file() for name in gradle):
        result["type"] = "java"
        return _not_runnable(result, "gradle", "Gradle prints no test result by default: declare a test command "
                             "whose output shows the results (--cmd)")
    return None


def detect_test_framework(project_path: Path) -> Dict[str, Any]:
    """Detect the test command. ``cmd`` is None and ``skip_reason`` set when it cannot run.

    ``coverage_cmd`` is None when coverage cannot be collected; ``coverage_skip_reason``
    then says why. The stacks are tried in order; a stack whose manifest exists but whose
    tests cannot be found lets the next one try (a Laravel ``package.json`` without a test
    script, a Python helper ``requirements.txt`` in a Go project). Python claims the project
    early only when it has Python tests or a pytest configuration; otherwise it comes last,
    with unittest discovery as the fallback. ``other_suites`` names the suites that the command
    leaves out: other stacks of the root, and the suites of its subfolders (``pytest (backend/)``).
    """
    found = _detect(project_path)
    suites = found["other_suites"]
    found["other_suites"] = [name for _, name in suites]
    if found["framework"]:
        # The pytest that is not installed (see _detect) comes last: it would read every folder.
        folders = _folder_suites(project_path, found, dict([(found["type"], found["framework"]), *suites]))
        found["other_suites"] += folders
        # An "e2e" package whose test script is Playwright is already there, as "npm test (e2e/)".
        named = [re.sub(r"^npm test \((.*)/\)$", r"\1", name) for name in folders if name.startswith("npm test (")]
        started = [rel for rel in named if _package_test_starts_browser(project_path / rel)]
        scripts = _read_json(project_path / "package.json").get("scripts")
        script = found["type"] == "node" and isinstance(scripts, dict) and "test" in scripts
        composer = _composer_entries(project_path, ["test"]) if found["framework"] == "composer test" else None
        browser, found["browser_runs"] = _browser_suites(
            project_path, [[["npm", "test"]]] if script else composer or [[command] for command in _all_commands(project_path, found)])
        found["other_suites"] += [name for name in browser
                                  if not any(name.endswith(f" ({rel}/)") for rel in started)]
    return found


def _detect(folder: Path) -> Dict[str, Any]:
    """The first stack of ``folder`` with a test command; ``other_suites`` holds (stack, name) pairs."""
    result = _empty_result()
    for index, detector in enumerate(_DETECTORS):
        found = detector(folder, result)
        if found is not None:
            found["other_suites"] = _other_suites(folder, found, _DETECTORS[index + 1:-1])
            if found.get("pytest_only_tests"):  # tests that the command cannot see, and pytest is not installed
                found["other_suites"].insert(0, ("python", "pytest"))
            return found
    return result


_DETECTORS = (
    _detect_node, _detect_php, lambda path, found: _detect_python(path, found, require_tests=True),
    _detect_go, _detect_rust, _detect_dotnet, _detect_ruby, _detect_jvm, _detect_python,
)
# The commands that may run the tests of a stack from the script of another one.
_STACK_COMMANDS = {
    "php": r"phpunit|pest|paratest|artisan|php|composer", "python": r"pytest|unittest|tox|nox|python[\d.]*|py|uv|poetry",
    "go": r"go", "rust": r"cargo", "dotnet": r"dotnet", "ruby": r"rspec|rails|rake|bundle|ruby", "java": r"mvnw?|gradlew?",
}
# The browser suites that live beside the unit tests, with a command of their own ("test:e2e").
_BROWSER_CONFIGS = {"playwright": re.compile(r"^playwright(?:[.-]\w+)*\.config\.[cm]?[jt]s$"), "cypress": re.compile(r"^cypress\.config\.[cm]?[jt]s$")}
_BROWSER_TEST_FILE = re.compile(r"[._-](?:test|spec|e2e|pw)\.[cm]?[jt]sx?$")
# The words before the name of a package.json script.
_SCRIPT_STARTERS = {*PACKAGE_MANAGERS, "npm-run-all", "npm-run-all2", "run-s", "run-p", "concurrently", "start-server-and-test",
                    "start-test", "turbo", "nx", "lerna", "lage", "moon", "rush", "wireit"}
# The test files of the stacks whose manifest alone does not say that there are tests: (end of the name, text in it).
_STACK_TESTS = {
    "go": (("_test.go",), r""), "rust": ((".rs",), r"#\[(?:\w+::)*test\b"), "ruby": (("_spec.rb", "_test.rb"), r""),
    "dotnet": (("proj",), r"Microsoft\.NET\.Test\.Sdk|IsTestProject|MSTest\.Sdk"), "java": ((".java", ".kt"), r"@Test\b"),
}


def _project_files(project_path: Path) -> Iterator[Path]:
    """Every file outside environments, dependencies, build output, fixtures and hidden folders."""
    for current, dirs, files in os.walk(str(project_path)):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _SKIPPED_TEST_DIRS | _NOT_PROJECT_CODE
                         and not os.path.islink(os.path.join(current, d))
                         and not os.path.isfile(os.path.join(current, d, "pyvenv.cfg")))
        yield from (Path(current) / name for name in sorted(files))


def _holds_tests(project_path: Path, kind: str) -> bool:
    """True when the project has a test file of this stack (PHP and Python are detected by their tests)."""
    if kind not in _STACK_TESTS:
        return True
    ends, content = _STACK_TESTS[kind]
    for path in _project_files(project_path):
        # Android Studio, React Native and Capacitor write these two samples in every new android/ folder.
        if path.name.endswith(ends) and path.stem not in ("ExampleUnitTest", "ExampleInstrumentedTest"):
            try:
                if re.search(content, path.read_text("utf-8", errors="ignore")):
                    return True
            except OSError:
                continue
    return False


# Workspace conventions: a folder of one of these names holds packages, each with its own suite.
_PACKAGE_FOLDERS = {"apps", "packages", "services", "libs", "modules", "projects", "crates", "src"}
_SAMPLE_FOLDERS = {"example", "examples", "sample", "samples", "demo", "demos", "template", "templates", "testdata",
                   "third_party", "external", "target", "out", "coverage", "tmp", "temp"}
_JS_TEST_FILE = re.compile(r"(?:^|/)(?:__tests__|tests?|specs?|e2e)/(?:[^/]+/)*[^/]+\.[cm]?[jt]sx?$"
                           r"|(?:[._-]|(?:^|/))(?:test|spec|cy|e2e)\.[cm]?[jt]sx?$")
# The files a runner collects below the folder it starts in, when nothing narrows it.
_COLLECTED = {"vitest": re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$"),
              "jest": re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$|/__tests__/.*\.[cm]?[jt]sx?$"),
              "bun": re.compile(r"[._](?:test|spec)\.[cm]?[jt]sx?$")}  # node --test: _NODE_TEST_FILE
_JS_VALUE_OPTIONS = VITEST_VALUE_OPTIONS | {
    "--require", "--import", "--loader", "--experimental-loader", "--env-file", "--test-reporter", "--test-concurrency",
    "--test-reporter-destination", "--test-name-pattern", "--test-timeout", "--env", "--testEnvironment", "-w",
    "--coverageDirectory", "--reporters", "--timeout",
}
_JS_NARROWING = re.compile(r"(?:--(?:root|dir|rootDir|roots|testMatch|testRegex|testPathPatterns?|projects?|selectProjects)(?:=|$))")
_CONFIG_LIST = r"""\[(?:"[^"\n]*"|'[^'\n]*'|`[^`]*`|[^\]"'`]){0,2000}\]"""  # the limit keeps the search linear
_CONFIG_KEY = re.compile(r"\b(exclude|testPathIgnorePatterns|include|dir|root|rootDir|roots|testMatch|projects|workspace)\b"
                         rf"""["']?\s*:\s*({_CONFIG_LIST}|"[^"\n]*"|'[^'\n]*')""")
_CONFIG_COVERAGE = re.compile(r"\b(?:coverage|typecheck)[\"']?\s*:\s*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}")
_CONFIG_STRING = re.compile(r"""["'`]([^"'`\n]*)["'`]""")
_LEFT_OUT = re.compile(r"(?:--(?:exclude|ignore|ignore-glob|testPathIgnorePatterns|deselect)(?:=|\s+)|(?<!\S)[\"']?!)\S+")
# Commands whose steps are in a file of the project.
_STEP_FILES = {"make": ("GNUmakefile", "makefile", "Makefile"), "just": ("justfile", "Justfile", ".justfile"),
               "task": ("Taskfile.yml", "Taskfile.yaml"), "tox": ("tox.ini",), "nox": ("noxfile.py",)}
_SCRIPT_HOSTS = {"node", "tsx", "ts-node", "bun", "deno", "bash", "sh", "zsh", "pwsh", "powershell", "python", "python3", "py"}


def _names_folder(text: str, names: Sequence[str]) -> bool:
    return any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) for name in names)


def _pattern_reaches(entry: str, rel: str) -> bool:
    """True when the path or glob ``entry`` holds files of ``rel`` ("packages", "packages/*/tests", "**/x")."""
    entry = re.sub(r"^(?:\./)+|/+$", "", entry)
    for want, have in zip(entry.split("/"), rel.split("/")):
        if want == "**" or entry in ("", "."):
            return True
        if not any(fnmatch.fnmatchcase(have, option) for option in (want[1:-1].split(",") if re.fullmatch(r"\{[^{}]*\}", want) else [want])):
            return False
    return True


def _pattern_is_folder(entry: str, names: Sequence[str]) -> bool:
    """True when ``entry`` leaves out the whole folder, not a part of it (``tests/e2e`` for ``tests``)."""
    entry = re.sub(r"^.*?(?:=|\s)|[\"']", "", entry) if entry.startswith("-") else entry
    entry = re.sub(r"^[\"'!]*(?:<rootDir>)?(?:\.?/)*(?:\*\*/)?|(?:/\*{1,2})*/?[\"']?$", "", entry)
    return any(name == entry or name.startswith(entry + "/") for name in names if entry)


def _file_text(path: Path) -> str:
    try:
        return path.read_text("utf-8", errors="ignore")[:200_000]
    except OSError:
        return ""


def _all_commands(project_path: Path, found: Dict[str, Any]) -> List[List[str]]:
    """Every command that the detected one starts, its npm hooks and the scripts behind ``run-p test:*`` or
    ``concurrently "npm:test:*"`` included."""
    if found["type"] == "node":
        scripts = _read_json(project_path / "package.json").get("scripts")
        scripts = scripts if isinstance(scripts, dict) else {}
        queue = [name for name in ("pretest", "test", "posttest") if name in scripts]
    elif found["framework"] == "composer test":
        scripts = _read_json(project_path / "composer.json").get("scripts")
        # "@test:unit" is another script, as "npm run test:unit" in a package.json; "@php" and "@composer" are commands.
        scripts = {name: " && ".join(re.sub(r"^@(?!php |composer |putenv )", "npm run ", str(step)) for step in
                                     (steps if isinstance(steps, list) else [steps]))
                   for name, steps in scripts.items()} if isinstance(scripts, dict) else {}
        queue = ["test"]
    else:
        scripts, queue = {}, []
    if not queue:
        return [[Path(word).stem for word in found["cmd"] or [found["framework"]]]]
    commands: List[List[str]] = []
    for name in queue:  # the loop also reads the names it adds
        for command in _script_commands(scripts, name):
            commands.append(command)
            inner = [step for word in command if " " in word for step in _script_steps(word) or []]
            commands += inner
            for step in (command, *inner):
                if step[0] in (*PACKAGE_MANAGERS, "npm-run-all", "npm-run-all2", "run-s", "run-p", "concurrently"):
                    words = [re.sub(r"^(?:npm|pnpm|yarn|bun):", "", word) for word in step[1:]]
                    queue += [script for script in scripts if script not in queue
                              and any(fnmatch.fnmatchcase(script, word) for word in words)]
    return commands


def _step_files_text(project_path: Path, commands: Sequence[Sequence[str]]) -> str:
    """The text of the project's scripts that the commands start: ``bash scripts/test.sh``, ``make test``."""
    text = ""
    for command in commands:
        names = list(_STEP_FILES.get(command[0], ())) if command else []
        if command and "--test" not in command and (command[0] in _SCRIPT_HOSTS or "/" in command[0]):
            names += [word for word in command if re.search(r"\.(?:[cm]?[jt]s|sh|ps1|cmd|bat|py)$", word)][:1]
        text += "".join("\n" + _file_text(project_path / name) for name in names)
    return text


def _workspace_patterns(project_path: Path) -> List[str]:
    """The folders of the JavaScript workspace packages ("packages/*"), as the root declares them."""
    declared = _read_json(project_path / "package.json").get("workspaces")
    if isinstance(declared, dict):  # Yarn 1: {"packages": [...], "nohoist": [...]}
        declared = declared.get("packages")
    patterns = [*(declared if isinstance(declared, list) else [])]
    patterns += pnpm_packages(project_path) or []
    listed = _read_json(project_path / "lerna.json").get("packages")
    patterns += listed if isinstance(listed, list) else []
    return [re.sub(r"^\./|/+$", "", str(pattern).strip()) for pattern in patterns]


def _runs_package(project_path: Path, folder: Path, command: Sequence[str]) -> bool:
    """True when a command that goes through the packages (``pnpm -r test``, ``turbo run test``) reaches ``folder``."""
    words = {Path(word).stem if "/" in word else word for word in command}
    values = [word.split("=", 1)[1] if "=" in word else after for word, after in zip(command, [*command[1:], ""])
              if re.match(r"(?:--(?:filter|scope|projects)|-F)(?:=|$)", word) or (word == "-p" and "nx" in words)]
    filtered = bool(values)
    values = [value for value in values if not value.startswith("!")]
    nx = "nx" in words and bool(words & {"run-many", "affected"})
    through = (nx or bool(words & {"turbo", "lerna", "lage", "moon", "rush"})
               or "npm" in words and bool(words & {"--workspaces", "--ws", "-ws", "--workspaces=true"})
               or "pnpm" in words and bool(words & {"-r", "--recursive"}) or "yarn" in words and "workspaces" in words
               or filtered and bool(words & {"pnpm", "bun"}))
    # A filter without a wildcard selects the packages it names, and this one is not among them.
    if not through or (values and not any("*" in value or "..." in value or value.startswith("[") for value in values)):
        return False
    if nx and (folder / "project.json").is_file():
        return True
    package = _read_json(folder / "package.json")
    scripts: Any = package.get("scripts") if isinstance(package.get("scripts"), dict) else {}
    if not package or not (nx or any(word.lstrip(":") in scripts for word in command)):
        return False
    patterns = _workspace_patterns(project_path)
    rel = folder.relative_to(project_path).as_posix()
    return not patterns or is_workspace_member(rel, patterns)


def _strip_js_comments(text: str, suffix: str = ".js") -> str:
    """Strip JS/TS comments while preserving strings, template literals, and globs (e.g. ``src/**/*.ts``)."""
    try:
        from security_scan import code_views
        return code_views(text, suffix or ".js")[0]
    except Exception:
        return _JS_COMMENT.sub("", text)


def _config_reaches(text: str, rel: str) -> bool:
    """False when a Vitest or Jest configuration limits the tests to folders other than ``rel``."""
    name, top = rel.rsplit("/", 1)[-1], rel.split("/")[0]
    for key, value in _CONFIG_KEY.findall(_CONFIG_COVERAGE.sub("", _strip_js_comments(text, ".ts"))):
        entries = [re.sub(r"^(?:<rootDir>)?(?:\.?/)*", "", entry) for entry in _CONFIG_STRING.findall(value)]
        if key in ("exclude", "testPathIgnorePatterns"):
            if any(_pattern_is_folder(entry, [rel, name]) for entry in entries):
                return False
        elif entries and not all(entry.endswith(".json") for entry in entries) and (key != "include" or "*" in value) and not any(  # optimizeDeps.include names packages
                entry in ("", ".") or entry.startswith("**") or entry.split("/")[0] == "*" and "/" in entry or fnmatch.fnmatchcase(rel, entry)
                or _names_folder(entry.split("/")[0], [top]) for entry in entries):
            return False
    return True


def _js_runner_reaches(project_path: Path, folder: Path, command: Sequence[str]) -> bool:
    """True when a command that starts Vitest, Jest, ``bun test`` or ``node --test`` in the root collects a
    test file of ``folder`` too: they read every folder below unless an argument or their configuration says less."""
    stems = [Path(word).stem.lower() for word in command]
    tool: Optional[str] = next((name for name in ("vitest", "jest") if name in stems), None)
    if tool:
        arguments = list(command[stems.index(tool) + 1:])
    elif stems[:2] == ["bun", "test"]:
        tool, arguments = "bun", list(command[2:])
    elif "--test" in command and stems[0] != "bun" and {"node", "tsx"} & set(stems):  # also "c8 node --test"
        start = next(index for index, name in enumerate(stems) if name in ("node", "tsx"))
        tool, arguments = "node", [word for word in command[start + 1:] if word != "--test"]
    else:
        return False
    if tool == "vitest" and arguments[:1] and arguments[0] in ("run", "watch", "dev"):
        arguments = arguments[1:]
    if tool != "node" and any(_JS_NARROWING.match(word) or tool == "vitest" and word in ("-r", "-p") for word in arguments):
        return False
    chosen = [word for index, word in enumerate(arguments) if not word.startswith("-")
              and (index == 0 or arguments[index - 1] not in _JS_VALUE_OPTIONS | {"-r"})]
    rel = folder.relative_to(project_path).as_posix()
    if chosen and not any(_pattern_reaches(word, rel) for word in chosen):
        return False
    if tool in ("vitest", "jest"):
        given = [word.split("=", 1)[1] if "=" in word else after for word, after in zip(arguments, [*arguments[1:], ""])
                 if re.match(r"(?:--config|-c)(?:=|$)", word)]
        files = [project_path / name for name in given] or [
            path for name in (("vitest.config", "vite.config") if tool == "vitest" else ("jest.config",))
            for path in sorted(project_path.glob(name + ".*"))]
        texts = [_file_text(path) for path in files]
        if tool == "jest":
            texts.append(json.dumps(_read_json(project_path / "package.json").get("jest") or {}))
        texts += ["projects: [" + ",".join(f'"{entry}"' for entry in _CONFIG_STRING.findall(_file_text(path))) + "]"
                  for path in project_path.glob("vitest.workspace.*") if tool == "vitest"]
        if not all(_config_reaches(text, rel) for text in texts):
            return False
    collected = _COLLECTED.get(str(tool), _NODE_TEST_FILE)
    return any(collected.search("/" + path.relative_to(project_path).as_posix()) for path in _project_files(folder))


def _python_tests(folder: Path) -> List[Path]:
    """The test modules of ``folder`` that define a test."""
    return [path for path in _python_test_modules(folder)
            if re.search(r"^[ \t]*(?:async[ \t]+)?def[ \t]+test", _file_text(path), re.MULTILINE)]


def _python_reaches(project_path: Path, folder: Path, framework: str) -> bool:
    """True when the Python suite of the root collects the tests of ``folder`` too."""
    rel = folder.relative_to(project_path).as_posix()
    if framework == "pytest":
        for name in ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg"):
            text = _file_text(project_path / name).replace("\r", "")
            if any(_pattern_is_folder(entry, [rel]) for entry in _LEFT_OUT.findall(text)):
                return False
            for key, value in re.findall(r"^[ \t]*(testpaths|norecursedirs)[ \t]*=[ \t]*(\[[^\]]*\]|[^\n]*(?:\n[ \t]+[^\n]*)*)",
                                         text, re.MULTILINE):
                entries = [re.sub(r"^\./|/+$", "", entry) for entry in re.split(r"[\s,\[\]\"']+", value) if entry]
                named = any(entry in (".", rel) or rel.startswith(entry + "/") or fnmatch.fnmatchcase(rel, entry) for entry in entries)
                if key == "norecursedirs" and named:
                    return False
                if key == "testpaths" and entries and not any(_pattern_reaches(entry, rel) for entry in entries) and not any(entry.startswith(rel + "/") for entry in entries):
                    return False
        return True
    starts = ["."] if framework == "django" else _unittest_start_dirs(project_path)
    return all(any(_discovery_reaches(project_path, start, path.parent.relative_to(project_path).as_posix()) for start in starts)
               for path in _python_tests(folder))


def _manifest_reaches(project_path: Path, folder: Path, kind: str) -> bool:
    """True when the manifest of the root says that its suite includes ``folder``, of the same stack."""
    rel = folder.relative_to(project_path).as_posix()
    if kind == "rust":  # without default-members, a root crate is the only one that "cargo test" runs
        text = _file_text(project_path / "Cargo.toml")
        lists = dict(re.findall(r"^[ \t]*(default-members|members)[ \t]*=[ \t]*(\[[^\]]*\])", text, re.MULTILINE))
        members = lists.get("default-members") or ("" if re.search(r"^\[package\]", text, re.MULTILINE) else lists.get("members", ""))
        return any(fnmatch.fnmatchcase(rel, re.sub(r"^\./|/+$", "", entry)) for entry in _CONFIG_STRING.findall(members))
    files = {"php": ("phpunit*.xml*",), "java": ("pom.xml", "settings.gradle*"), "dotnet": ("*.sln", "*.slnx")}.get(kind, ())
    return any(_names_folder(_file_text(path).replace("\\", "/"), [rel]) for name in files for path in project_path.glob(name))


def _folder_suites(project_path: Path, found: Dict[str, Any], roots: Dict[str, str]) -> List[str]:
    """The suites of the folders of the project (``backend/``, ``apps/api/``) that no command of the root
    reaches, as ``pytest (backend/)``. ``roots`` maps each stack of the root to its framework."""
    commands = _all_commands(project_path, found)
    text = " ".join(word for command in commands for word in command)
    skipped = _LEFT_OUT.findall(text)
    text = _LEFT_OUT.sub(" ", text)
    files_text = _step_files_text(project_path, commands)

    def covered(folder: Path, kind: str) -> bool:
        names = [folder.relative_to(project_path).as_posix(), folder.name]
        package = _read_json(folder / "package.json").get("name")
        names += [package] if isinstance(package, str) and package else []
        if any(_pattern_is_folder(entry, names) for entry in skipped):
            return False
        if _names_folder(text + files_text, names) or any(_runs_package(project_path, folder, command) for command in commands):
            return True
        if kind == "node":
            tools = r"npm|pnpm|yarn|bun|npx" if found["type"] != "node" else r"(?!)"
            return any(_js_runner_reaches(project_path, folder, command) for command in commands) or _names_tool(text, tools)
        if kind == "python":
            runner = roots.get("python") or next((name for name in ("pytest", "unittest") if _names_tool(text, name)), None)
            return _python_reaches(project_path, folder, runner) if runner else _names_tool(text, "tox|nox")
        return _manifest_reaches(project_path, folder, kind) if kind in roots else _names_tool(text, _STACK_COMMANDS[kind])

    def has_tests(folder: Path, kind: str) -> bool:
        if kind == "node" and any(_JS_TEST_FILE.search(path.relative_to(folder).as_posix()) for path in _project_files(folder)):
            return True
        return bool(_python_tests(folder)) if kind in ("node", "python") else _holds_tests(folder, kind)

    suites: List[str] = []
    queue = [(folder, True) for folder in _subfolders(project_path)]
    for folder, direct in queue:
        inner = _detect(folder)
        if inner["framework"]:
            rel = folder.relative_to(project_path).as_posix()
            suites += [f"{name} ({rel}/)" for kind, name in [(inner["type"], inner["framework"]), *inner["other_suites"]]
                       if (kind != inner["type"] or name == inner["framework"]) and has_tests(folder, kind) and not covered(folder, kind)]
        elif direct and folder.name in _PACKAGE_FOLDERS:
            queue += [(package, False) for package in _subfolders(folder)]
    return suites


def _subfolders(folder: Path) -> List[Path]:
    """The folders directly below that may hold a part of the project: no dependencies, build output, samples or links."""
    try:
        return sorted(path for path in folder.iterdir() if path.is_dir() and not path.is_symlink() and not path.name.startswith(".")
                      and path.name not in _SKIPPED_TEST_DIRS | _NOT_PROJECT_CODE | _SAMPLE_FOLDERS
                      and not (path / "pyvenv.cfg").is_file())
    except OSError:
        return []


def _names_tool(text: str, tools: str) -> bool:
    return re.search(rf"(?<![\w-])(?:{tools})(?![\w-])", text) is not None


def _browser_configs(base: Path) -> Dict[str, Path]:
    """The Playwright and Cypress configurations of a package, by tool: in its folder and up to two below it
    ("tests/e2e/playwright.config.ts"), never in another package."""
    found: Dict[str, Path] = {}
    folders = [base]
    for folder in folders:  # the loop also reads the folders it adds
        if len(folder.relative_to(base).parts) < 2:
            folders += [inner for inner in _subfolders(folder) if not (inner / "package.json").is_file()]
        for tool, pattern in _BROWSER_CONFIGS.items():
            if tool not in found:
                found.update({tool: path for path in sorted(folder.glob(tool + "*.config.*"))[:9] if pattern.match(path.name)})
    return found


def _package_test_starts_browser(package: Path) -> bool:
    started = _StartedCommands(package, [])
    started.follow([["npm", "test"]], package)
    return bool(started.runs)


def _has_browser_tests(tool: str, config: Path, project_path: Path) -> bool:
    """True when the folder of the configuration has a test file of ``tool``. A Playwright ``testDir`` says where."""
    if tool == "cypress":
        return any(re.search(r"\.cy\.[cm]?[jt]sx?$|/cypress/e2e/.*\.[cm]?[jt]sx?$", path.as_posix()) for path in _project_files(config.parent))
    for value in re.findall(r"\btestDir\s*:\s*([^\n]*?)(?:,[ \t]*$|,\s*\w+\s*:|\}|$)", _strip_js_comments(_file_text(config), config.suffix), re.MULTILINE):
        names = _CONFIG_STRING.findall(value)  # also path.join(__dirname, 'e2e'); a variable says nothing
        folder = Path(os.path.normpath(config.parent.joinpath(*names)))
        if names and folder.is_relative_to(project_path) and any(_BROWSER_TEST_FILE.search(path.name) for path in _project_files(folder)):
            return True
    def uses_it(path: Path) -> bool:  # imports it, itself or through its fixtures ("../fixtures", "@fixtures"), or asks for a page
        text = _file_text(path)
        if "@playwright/" in text or re.search(r"\(\s*\{[^{}()]*\bpage\b[^{}()]*\}[^()]*\)\s*=>", text):
            return True
        files = [_js_module(path.parent, name) for name in re.findall(r"\bfrom\s*[\"'](\.[^\"']*)[\"']", text)]
        return any(file and "@playwright/" in _file_text(file) for file in files)

    return any(_JS_TEST_FILE.search(path.relative_to(config.parent).as_posix()) and uses_it(path) for path in _project_files(config.parent))


def _browser_runs(tool: str, commands: Sequence[Sequence[str]]) -> Tuple[int, int]:
    """How many commands run the tests of ``tool`` (not its installer, nor a path: ``eslint src cypress``), and how many
    of them run component tests only."""
    action = {"playwright": "test", "cypress": "run"}[tool]
    runs = components = 0
    for command in commands:
        names = [re.sub(r"(?<=\w)@.*$|(?<=^cypress)-cloud$", "", Path(word).stem) for word in command]
        if command[0] not in ("echo", "printf") and tool in names and action in command[names.index(tool) + 1:]:
            runs += 1
            components += any(word == "--component" or "playwright-ct" in word for word in command)
    return runs, components


def _nx_targets(words: Sequence[str]) -> Tuple[List[str], List[str]]:
    """The targets and the projects of the words after ``nx``: ``e2e web``, ``run web:e2e``, ``run-many -t test e2e``."""
    targets: List[str] = []
    for index, word in enumerate(words):
        name, _, value = word.partition("=")
        if name in ("-t", "--target", "--targets"):
            rest = words[index + 1:]
            end = next((i for i, after in enumerate(rest) if after.startswith("-")), len(rest))
            targets += re.split(r"[,\s]+", value) if value else [target for after in rest[:end] for target in after.split(",")]
    first = [word for word in words[:2] if not word.startswith("-")]
    if first[:1] == ["run"] and ":" in first[-1]:
        project, target = first[1].split(":")[:2]
        return [target], [project]
    if first and first[0] not in ("run", "run-many", "affected"):
        return [first[0]], first[1:]
    return targets, []


def packages_of(project_path: Path) -> List[Path]:
    """The project, the folders up to two levels below it that have a package.json, and the packages of its workspace."""
    packages = [project_path]
    for folder in _subfolders(project_path):
        packages += [path for path in (folder, *_subfolders(folder)) if (path / "package.json").is_file()]
    packages += [path for path in workspace_folders(project_path, _workspace_patterns(project_path)) if path not in packages]
    return packages


# The options whose value is a folder, or a package by its folder or name, and the packages left out.
_WHERE_OPTIONS = {**dict.fromkeys(("--prefix", "-C", "--dir", "--cwd"), "folder"), **dict.fromkeys(("--exclude", "--ignore"), "out"),
                  **dict.fromkeys(("-w", "--workspace", "--filter", "-F", "--scope", "--projects", "--include", "workspace"), "package"),
                  # Their value is not the name of a script: "pnpm -r --workspace-concurrency 1 lint".
                  **dict.fromkeys(("--workspace-concurrency", "--concurrency", "--reporter", "--loglevel", "-j", "--jobs"), "nothing")}
# Those of concurrently whose value is a text: -n "eslint,style lint".
_TEXT_OPTIONS = {"-s", "--success", "-m", "--max-processes", "--restart-tries", "--restart-after", "-l", "--prefix-length", "-n", "--names", "-c", "--prefix-colors", "-p", "--prefix", "-t", "--timestamp-format"}
# The programs that run a command given as one word: concurrently "eslint .", sh -c "eslint .".
_RUN_TEXT = {"npm-run-all", "npm-run-all2", "run-s", "run-p", "concurrently", "start-server-and-test", "start-test",
             "sh", "bash", "zsh", "dash", "cmd", "powershell", "pwsh", "cross-env-shell"}
_PACKAGE_SCRIPT = re.compile(r"^(?:npm|pnpm|yarn|bun|node):(\S+)")  # concurrently npm:lint:*
# The tools that run the script of each package.
_THROUGH_PACKAGES = {"turbo", "nx", "lerna", "lage", "moon", "rush"}
_ALL_PACKAGES = {"npm": {"-ws", "--ws", "--workspaces", "--workspaces=true"}, "pnpm": {"-r", "--recursive"}, "yarn": {"workspaces"}}
_CONFIG_OPTIONS = {"playwright": ("-c", "--config"), "cypress": ("-C", "--config-file", "-P", "--project")}


# The arguments of these are names of scripts, each with its own: run-s "lint:js -- --cache" lint:css.
_RUN_NAMED = {"npm-run-all", "npm-run-all2", "run-s", "run-p"}


class _Task(NamedTuple):
    """A task of a plan: the script of a package, or a command that the configuration holds."""

    folder: Path
    script: str
    commands: Sequence[Tuple[str, List[str]]] = ()  # each with the arguments that it gets
    passed: Sequence[str] = ()
    env: Mapping[str, str] = {}
    clear: bool = True  # False: the executor of a plugin, whose command is not known


# The options of nx itself. It hands the others to the task: nx run-many -t lint --max-warnings=0.
_NX_OPTIONS = {"-t", "--target", "--targets", "-p", "--projects", "--exclude", "--all", "--parallel", "--maxparallel", "--runner", "--batch", "--tui",
               "--skipnxcache", "--disablenxcache", "--skipremotecache", "--disableremotecache", "--nxbail", "--nxignorecycles", "--outputstyle", "--verbose",
               "--base", "--head", "--files", "--uncommitted", "--untracked", "-c", "--configuration", "--prod", "--graph", "--excludetaskdependencies",
               "--cloud", "--dte", "--agents", "--project", "--tuiautoexit", "--skipsync", "--stdin", "--ifexists", "--runmigrations", "--affected", "--tag"}
# The commands of nx that start no task: it would format the files for "nx format:write --graph".
_NOT_TASKS = {"format", "format:check", "format:write", "sync", "sync:check", "exec", "migrate", "reset", "graph", "show", "release", "generate", "g", "add",
              "init", "report", "list", "daemon", "connect", "repair", "watch", "view-logs", "login", "logout", "import", "mcp", "configure-ai-agents"}
# The options of nx:run-commands. It writes the others after the command: {"command": "eslint .", "options": {"fix": true}}.
_COMMAND_OPTIONS = {"command", "commands", "cwd", "parallel", "color", "env", "readyWhen", "envFile", "tty", "usePty", "streamOutput", "description",
                    "forwardAllArgs", "args", "__unparsed__"}


def _nx_task(root: Path, task: Dict[str, Any], target: Dict[str, Any], passed: List[str]) -> _Task:
    env: Dict[str, str] = {}
    for file in (root / ".env", root / ".env.local", root / task["projectRoot"] / ".env", root / task["projectRoot"] / ".env.local"):  # nx loads them
        env.update((name, value.strip("\"'")) for name, value in re.findall(r"^(?:export[ \t]+)?(\w+)[ \t]*=[ \t]*([^\r\n#$]*?)[ \t]*$", _file_text(file), re.MULTILINE))
    env = {name: value for name, value in env.items() if name not in os.environ}
    options = {**(target.get("options") or {}), **((target.get("configurations") or {}).get(task["target"].get("configuration")) or {})}
    package, executor = root / task["projectRoot"], target.get("executor")
    if executor == "nx:run-script":
        return _Task(package, str(options.get("script") or task["target"]["target"]), passed=passed, env=env)
    if executor == "nx:noop":
        return _Task(package, "")
    given = options.get("commands") or [options.get("command")]
    args = options.get("args") or []
    more = [*_shell_words(" ".join(map(str, args)) if isinstance(args, list) else str(args)),
            *(f"--{name}={str(value).lower() if isinstance(value, bool) else value}" for name, value in options.items()
              if name not in _COMMAND_OPTIONS and isinstance(value, (str, int, float))), *passed]
    commands: List[Tuple[str, List[str]]] = []
    for item in given if isinstance(given, list) else [given]:
        item = item if isinstance(item, dict) else {"command": item}
        text = item.get("command")
        text = " ".join(map(str, text)) if isinstance(text, list) else text
        if executor != "nx:run-commands" or not isinstance(text, str) or "{args" in text or options.get("envFile"):
            return _Task(package, "", clear=False)
        commands.append((text, more if item.get("forwardAllArgs", options.get("forwardAllArgs", True)) else []))
    env.update((name, str(value)) for name, value in (options.get("env") or {}).items())
    return _Task(root / str(options.get("cwd") or ""), "", commands, passed, env)


@functools.lru_cache(maxsize=256)
def _told_cached(tool: str, words: Tuple[str, ...], folder: Path, env: Tuple[Tuple[str, str], ...]) -> Optional[Dict[str, Any]]:
    program = resolve_executable(folder, tool)
    if not program:
        return None
    end = words.index("--") if "--" in words else len(words)
    try:
        ran = run_external([program, *words[:end], "--dry=json" if tool == "turbo" else "--graph=stdout"], cwd=folder, timeout=60,
                           env={**dict(env), "TURBO_TELEMETRY_DISABLED": "1", "NX_DAEMON": "false", "NX_TUI": "false", "NX_NO_CLOUD": "true"})
        start = re.search(r"^\{", ran.stdout or "", re.MULTILINE)
        told = json.JSONDecoder().raw_decode(ran.stdout, start.start())[0] if start and ran.returncode == 0 else None
    except (OSError, ValueError):
        return None
    return told if isinstance(told, dict) else None


def _told(tool: str, words: Tuple[str, ...], folder: Path, env: Tuple[Tuple[str, str], ...]) -> Optional[Dict[str, Any]]:
    return _told_cached(tool, words, folder, tuple(sorted(env)))


def task_plan(tool: str, words: Sequence[str], names: Sequence[str], folder: Path, env: Mapping[str, str]) -> Optional[List[_Task]]:
    """What ``turbo run lint`` or ``nx run-many -t lint`` starts, in its order, as the tool itself tells it without running
    it: the packages, the tasks that others depend on and the commands of the configuration. None when it does not tell."""
    configs = ("nx.json",) if tool == "nx" else ("turbo.json", "turbo.jsonc")  # that of a package extends the one of the root: ["//"]
    root = next((path for path in (folder, *folder.parents) if any(
        (path / name).is_file() and not re.search(r'"extends"\s*:\s*\[\s*"//"', _file_text(path / name)) for name in configs)), None)
    if root is None or not names or tool == "nx" and next((word for word in words if not word.startswith("-")), "") in _NOT_TASKS:
        return None
    told = _told(tool, tuple(words), folder, tuple(env.items()))
    if told is None:
        return None
    passed = list(words[words.index("--") + 1:]) if "--" in words else []
    if tool == "nx" and "--" not in words:
        own = True
        for word in words:
            own = re.sub(r"(?<=\w)-|(?<=^--)no-|=.*", "", word).lower() in _NX_OPTIONS if word.startswith("-") else own
            passed += [] if own else [word]
    try:
        return _plan_of(tool, told, root, names, passed)
    except (KeyError, TypeError, AttributeError, ValueError):  # the format of another version
        return None


def _nx_test_names(folder: Path) -> List[str]:
    """The tasks of an Nx workspace without a ``test`` that have a name of tests: ``test:unit``, ``unit-test``."""
    told = _told("nx", ("run-many", "-t", "test"), folder, ()) or {}
    try:
        names = {name for node in told["graph"]["nodes"].values() for name in node["data"]["targets"]}
    except (KeyError, TypeError, AttributeError):
        return []
    return sorted(name for name in names if re.search(r"(?<![a-z])(?:unittests?|tests?|testing|specs?|unit|vitest|jest|pytest)(?![a-z])", re.sub(r"(?<=[a-z])(?=[A-Z])", "-", name).lower())
                  and "e2e" not in name.lower())  # not "inspect"; "e2e-ci--src/a.spec.ts" is of Playwright or Cypress


def _plan_of(tool: str, told: Dict[str, Any], root: Path, names: Sequence[str], passed: List[str]) -> List[_Task]:
    plan: Dict[str, _Task] = {}
    needs: Dict[str, List[str]] = {}
    if tool == "turbo":
        for task in told["tasks"]:  # its cliArguments names them for every task, and only those asked for get them
            needs[task["taskId"]] = task["dependencies"]
            asked = task["task"] in names or task["taskId"] in names  # a repository with one package names no directory
            package = root / str(task.get("directory") or "").replace("\\", "/")
            script = (_read_json(package / "package.json").get("scripts") or {}).get(task["task"])
            plan[task["taskId"]] = _Task(package, task["task"], passed=passed if asked else [],
                                         clear=isinstance(script, str) or task.get("command") in ("", "<NONEXISTENT>"))
    else:
        needs = {name: [other["id"] if isinstance(other, dict) else other for other in others]  # nx 24 gives {"id": "a:build"}
                 for name, others in told["tasks"]["dependencies"].items()}
        for name, task in told["tasks"]["tasks"].items():
            target = task["target"]
            plan[name] = _nx_task(root, task, told["graph"]["nodes"][target["project"]]["data"]["targets"][target["target"]],
                                  passed if target["target"] in names else [])
    order: List[str] = []
    waiting = [(name, False) for name in reversed(list(plan))]
    seen: set = set()
    while waiting:
        name, ready = waiting.pop()
        if ready:
            order.append(name)
        elif name in plan and name not in seen:
            seen.add(name)
            waiting += [(name, True), *((other, False) for other in needs.get(name) or [])]
    return [plan[name] for name in order]


class _Started:
    """A command that ``_StartedCommands`` followed: its words, its folder, its variables (``CI=1 eslint .``)."""

    def __init__(self, step: List[str], folder: Path, env: Dict[str, str], sure: bool, origin: Path) -> None:
        self.step, self.folder, self.env = step, folder, env
        self.sure = sure  # the text in quotes of `eslint --rule "no-console: off"` is not surely a command
        self.origin = origin  # where it was written: "pnpm -r exec tsc" starts here and runs in the folder of each package
        self.scripts = ""  # "all" when it only starts scripts, each a step of its own; "some" when a part is not known
        self.passed: List[str] = []  # the arguments that it hands to those scripts


class _StartedCommands:
    """The commands that those of the project start, and the runs of Playwright and Cypress with their package.
    A command is followed as the package manager does: in its folder (``cd e2e``, ``--prefix e2e``), in the packages
    it selects (``--filter web``, ``turbo run e2e``), through the script with that name in each of them."""

    def __init__(self, project_path: Path, packages: Sequence[Path]) -> None:
        self.root = project_path
        self.packages = [package for package in packages if package != project_path]
        patterns = _workspace_patterns(project_path)  # a package of its own is in no filter and in no "--workspaces"
        self.members = [package for package in self.packages if not patterns or (package / "project.json").is_file()
                        or is_workspace_member(package.relative_to(project_path).as_posix(), patterns)]
        self.runs: List[Tuple[str, Path, bool]] = []  # tool, package, component tests only
        self.steps: List[_Started] = []
        self._seen: set = set()
        self._depth = 0
        self._scripts: Dict[Path, Dict[str, Any]] = {}
        self._names: Dict[Path, List[str]] = {}
        for package in (project_path, *self.packages):
            manifest = self._load(package)
            rel = package.relative_to(project_path).as_posix()
            self._names[package] = [rel, *(name for name in (manifest.get("name"), _read_json(package / "project.json").get("name"),
                                                             package.name) if isinstance(name, str) and name)]

    def _load(self, package: Path) -> Dict[str, Any]:
        manifest = _read_json(package / "package.json")
        self._scripts[package] = manifest["scripts"] if isinstance(manifest.get("scripts"), dict) else {}
        return manifest

    def scripts(self) -> List[Dict[str, Any]]:
        return list(self._scripts.values())

    def _package_of(self, folder: Path) -> Path:
        for path in (folder, *folder.parents):  # "cd ../.." from the package that is audited: a script of the workspace
            if path not in self._scripts and self.root not in path.parents and (path / "package.json").is_file():
                self._load(path)
            if path in self._scripts:
                return path
        return self.root

    def _selected(self, values: Sequence[str], left_out: Sequence[str]) -> List[Path]:
        """The packages of the workspace that filters name: ``web``, ``@app/*``, ``./apps/*``, ``web...``, ``!web``. All without a filter."""
        def matches(package: Path, value: str) -> bool:
            value = re.sub(r"^(?:\./)+|/+$", "", re.sub(r"\.\.\.|\^|[{}]", "", value))
            return value.startswith("[") or any(fnmatch.fnmatchcase(name, value) for name in self._names[package]) \
                or self._names[package][0].startswith(value + "/")

        wanted = [value for value in values if not value.startswith("!")]
        unwanted = [*left_out, *(value[1:] for value in values if value.startswith("!"))]
        return [package for package in self.members if (not wanted or any(matches(package, value) for value in wanted))
                and not any(matches(package, value) for value in unwanted)]

    def follow(self, steps: Sequence[Sequence[str]], folder: Path, sure: bool = True, env: Optional[Mapping[str, str]] = None) -> None:
        """Follows the steps of one script or command, which starts in ``folder``."""
        if self._depth > 60 or len(self.steps) > 2000:  # scripts that start each other without end
            return
        self._depth += 1
        outer: List[Path] = []
        before = folder
        env = dict(env or {})
        for words in steps:
            end = next((index for index, word in enumerate(words) if not ENV_ASSIGNMENT.match(word)), len(words))
            step = list(words[end:])
            if not step:
                continue
            if step[0] == "(":
                outer.append(folder)
            elif step[0] == ")":
                folder = outer.pop() if outer else folder
            elif step[0] == "cd" and len(step) > 1:
                folder, before = before if step[-1] == "-" else Path(os.path.normpath(folder / step[-1])), folder
            elif step[0].lower() == "set" and len(step) > 1 and ENV_ASSIGNMENT.match(step[1]):  # cmd.exe: set CI=1&& eslint .
                env.update([self._set_by_cmd(" ".join(step[1:]), folder)] if os.name == "nt" else [])
            elif step[0] not in ("echo", "printf"):
                self._step(step, folder, {**env, **dict(word.split("=", 1) for word in words[:end])}, sure)
        self._depth -= 1

    @staticmethod
    def _set_by_cmd(given: str, folder: Path) -> Tuple[str, str]:
        """The variable of ``set ROOT=%CD%&& eslint .``: cmd.exe reads ``%CD%`` before it runs the line."""
        name, _, value = given.partition("=")
        known = {"CD": str(folder), **{key.upper(): text for key, text in os.environ.items()}}
        return name, re.sub(r"%([^%=:]+)%", lambda match: known.get(match.group(1).upper(), match.group(0)), value)

    def _step(self, step: List[str], folder: Path, env: Dict[str, str], sure: bool) -> None:
        origin = folder
        stems = [Path(word).stem for word in step]
        start = next((index for index, stem in enumerate(stems) if stem in _SCRIPT_STARTERS), None)
        for index in range(start + 1 if start is not None and stems[start] in PACKAGE_MANAGERS else len(step), len(step)):
            if stems[index] in _SCRIPT_STARTERS and stems[index] not in PACKAGE_MANAGERS:
                start = index  # "pnpm turbo run lint", "yarn run-s a b"
                break
            if not step[index].startswith("-") and step[index] not in ("exec", "x", "dlx"):
                break
        together = start is not None and stems[start] == "concurrently"
        # "cross-env CI=1 npm run lint:js": the script gets it too.
        inner = {**env, **dict(word.split("=", 1) for word in step[:start] if ENV_ASSIGNMENT.match(word))} \
            if start is not None or stems[0] == "cross-env-shell" else env
        for index, word in enumerate(step):
            text = " " in word and (_RUN_TEXT - {"cross-env-shell"}) & set(stems[:index])  # sh -c "CI=1 eslint ."
            if ENV_ASSIGNMENT.match(word) and not text or start is not None and stems[start] in _RUN_NAMED and index > start:
                continue
            if together and (index <= start or word.startswith("-") or step[index - 1] in _TEXT_OPTIONS or _PACKAGE_SCRIPT.match(word)):
                continue
            if together or " " in word:
                self.follow(_script_steps(word, groups=True) or [], folder, sure and bool(_RUN_TEXT & set(stems)), inner)
        words, tool = (step, "npx") if start is None else (step[start + 1:], stems[start])
        # The options that say where, and the words left.
        rest: List[str] = []
        selected: List[str] = []
        left_out: List[str] = []
        index = 0
        says_where = tool in _THROUGH_PACKAGES or tool in PACKAGE_MANAGERS or step[0] == "npx"  # not "concurrently --prefix"
        while index < len(words):
            word = words[index]
            name, equals, value = word.partition("=")
            takes = "package" if (tool, name) == ("nx", "-p") else _WHERE_OPTIONS.get(name)
            if word == "--" or any(Path(word).stem == browser and _browser_runs(browser, [words[index:]])[0] for browser in _BROWSER_CONFIGS):
                rest += words[index:]  # the options of the tool
                break
            if tool == "pnpm" and word in ("-w", "--workspace-root"):
                above = workspace_root(folder)
                folder, takes = self.root if above == folder and self.root in folder.parents else above, None
            if not takes or not says_where or not (equals or index + 1 < len(words)):
                rest.append(word)
                index += 1
                continue
            value = value if equals else words[index + 1]
            index += 1 if equals else 2
            if takes == "nothing":
                pass
            elif takes == "folder":
                folder = Path(os.path.normpath(folder / value))
            else:
                (selected if takes == "package" else left_out).extend(value.split(","))
        targets: List[str] = []
        if tool == "nx":
            targets, projects = _nx_targets(rest)
            selected += projects
        through = tool in _THROUGH_PACKAGES or bool(_ALL_PACKAGES.get(tool, set()) & set(rest))
        if (selected or through) and self.packages:
            places = [(package, package) for package in self._selected(selected, left_out)]
            # These also take the root, which no filter and no "--workspaces" names.
            if tool == "yarn" and "foreach" in rest and not selected or any(word.startswith("--include-workspace-root") for word in rest):
                places.append((self.root, self.root))
        else:
            places = [(self._package_of(folder), folder)]
        # "pnpm --filter web exec eslint ." runs in the folder of web.
        started = [_Started(step, place, env, sure, origin) for _package, place in places] or [_Started(step, folder, env, sure, origin)]
        self.steps += started
        for browser in _BROWSER_CONFIGS:
            runs, components = _browser_runs(browser, [step])
            if runs:
                self._tool_runs(browser, step, places, bool(components))
        if start is None:
            return
        names = targets if tool == "nx" else self.script_names(tool, rest)
        passed = words[words.index("--") + 1:] if "--" in words else \
            words[words.index(names[0]) + 1:] if tool in ("pnpm", "yarn", "bun") and names and names[0] in words else []
        own = {word.split(" ")[0]: word.split(" -- ", 1)[1].split() for word in words if " -- " in word} if tool in _RUN_NAMED else {}
        plan = task_plan(tool, step[start + 1:], names, origin, inner) if tool in ("turbo", "nx") else None
        for task in plan or []:
            if task.script:
                if task.folder not in self._scripts:
                    self._load(task.folder)
                self._script(task.folder, task.script, task.passed, {**inner, **task.env})
            for text, more in task.commands:
                self._follow_with(_script_steps(text, groups=True) or [], more, task.folder, {**inner, **task.env})
        found = {(package, wanted, name) for package, _folder in places for wanted in names for name in self._scripts[package]
                 if fnmatch.fnmatchcase(name, wanted)} if plan is None else set()
        for wanted in names:  # run-s runs them in this order
            for package, _folder in places:
                for name in self._scripts[package]:
                    if (package, wanted, name) in found:
                        self._script(package, name, own.get(wanted, passed), inner)
        if plan is not None:
            scripts = "all" if all(task.clear for task in plan) else "some"
        elif not places or (selected or through) and folder != self.root and self.root not in folder.parents \
                or tool in _THROUGH_PACKAGES and tool != "lerna" and (found or set(names) & set(self._scripts[self.root])):
            scripts = "some"  # what the tool adds is not known: the tasks that others depend on, those of the root
        elif not found and not together:
            scripts = ""
        elif tool in _RUN_NAMED or together:
            scripts = "all" if {wanted for _package, wanted, _name in found} == set(names) else "some"
        else:  # lerna run lint: with nx.json it runs the tasks that others depend on too
            scripts = "some" if tool == "lerna" and any("dependsOn" in _file_text(package / file) for package in self._scripts
                                                        for file in ("nx.json", "package.json", "project.json")) else "all"
        for item in started:
            item.passed = [*passed, *(word for words_of in own.values() for word in words_of), *(word for task in plan or [] for word in task.passed)]
            item.scripts = scripts
        if scripts != "all" and any("e2e" in target for target in targets):  # the target of an Nx plugin has no script
            places += [(self.root, self.root)] if not selected or not places else []  # a project without package.json
            self.runs += [(browser, package, False) for package in dict.fromkeys(place for place, _folder in places)
                          if package == self.root or not any(target in self._scripts[package] for target in targets if "e2e" in target)
                          for browser in _browser_configs(package)]

    @staticmethod
    def script_names(tool: str, words: Sequence[str]) -> List[str]:
        words = list(words[:words.index("--")] if "--" in words else words)
        given = [word for word in words if not word.startswith("-")]
        words = [re.sub(r"^(?:npm|pnpm|yarn|bun):", "", word) for word in given]
        if tool == "concurrently":  # its other words are commands
            return [match.group(1) for match in map(_PACKAGE_SCRIPT.match, given) if match]
        if tool not in PACKAGE_MANAGERS:
            return [word.split(" ")[0] for word in words]  # run-p a "b -- --headed", turbo run a b, concurrently npm:a
        while words and words[0] in ("workspaces", "foreach"):
            words = words[1:]
        if words[:1] and words[0] in ("run", "run-script"):
            return words[1:2]
        if tool == "npm":
            return ["test"] if words[:1] and words[0] in ("test", "t", "tst") else []
        return ["test" if word == "t" else word for word in words[:1] if (tool, word) != ("bun", "test")]

    def _script(self, package: Path, name: str, passed: Sequence[str], env: Mapping[str, str]) -> None:
        for script in ("pre" + name, name, "post" + name):
            more = tuple(passed) if script == name else ()
            if script in self._scripts[package] and (package, script, more, *sorted(env.items())) not in self._seen:
                self._seen.add((package, script, more, *sorted(env.items())))
                self._follow_with(_script_steps(self._scripts[package][script], groups=True) or [], more, package, env)

    def _follow_with(self, given: Sequence[Sequence[str]], more: Sequence[str], folder: Path, env: Mapping[str, str]) -> None:
        steps = [list(step) for step in given]
        last = next((step for step in reversed(steps) if step[0] not in ("(", ")")), None)
        if last:  # the package manager writes the arguments at the end of the script
            last += more
        self.follow(steps, folder, env=env)

    def _tool_runs(self, browser: str, step: Sequence[str], places: Sequence[Tuple[Path, Path]], components: bool) -> None:
        for _package, folder in places:
            for word, after in zip(step, [*step[1:], ""]):
                name, equals, value = word.partition("=")
                if name in _CONFIG_OPTIONS[browser]:
                    folder = Path(os.path.normpath(folder / (value if equals else after)))
            self.runs.append((browser, self._package_of(folder), components))


def _composer_entries(project_path: Path, words: Sequence[str]) -> List[List[List[str]]]:
    """The steps of each entry of the composer.json script that ``composer <words>`` runs, and of the scripts
    it starts (``@test:unit``, ``@composer lint``). Composer runs each entry on its own, from the root."""
    scripts = _read_json(project_path / "composer.json").get("scripts")
    scripts = scripts if isinstance(scripts, dict) else {}
    entries: List[List[List[str]]] = []
    names = [word for word in words if word not in ("run", "run-script") and not word.startswith("-")][:1]
    for name in names:  # the loop also reads the names it adds
        script = scripts.get(name)
        for entry in script if isinstance(script, list) else [script]:
            steps = _script_steps(entry, groups=True) or []
            first = steps[0] if steps else [""]
            if first[0].startswith("@") and first[0] not in ("@php", "@putenv"):
                called = [word for word in [first[0][1:], *first[1:]] if word not in ("composer", "run", "run-script") and not word.startswith("-")][:1]
                names += [other for other in called if other not in names]
            entries.append(steps)
    return entries


def _browser_suites(project_path: Path, commands: Sequence[Sequence[Sequence[str]]]) -> Tuple[List[str], Dict[str, int]]:
    """Playwright and Cypress when the project, or a package in it (``playwright (apps/web/)``), has their
    configuration and tests and no script of a package.json shows that the command starts them: ``npm test`` runs
    Vitest or Jest, and the browser tests have a script of their own (``test:e2e``). Also how many runs of each
    tool the scripts do show. A Makefile or a shell script is not read: ``_ran_after_all`` looks at the output.
    ``commands`` has the steps of each command."""
    packages = packages_of(project_path)
    configs = {package: found for package in packages for found in [_browser_configs(package)] if found}
    known = dict.fromkeys(_BROWSER_CONFIGS, 0)
    if not configs:
        return [], known
    started = _StartedCommands(project_path, packages)
    for steps in commands:
        started.follow(steps, project_path)
    suites: List[str] = []
    for package, found in configs.items():
        manifests = [_read_json(folder / "package.json").get("scripts") for folder in dict.fromkeys((project_path, package))]
        scripts = [step for manifest in manifests if isinstance(manifest, dict) for script in manifest.values() for step in _script_steps(script) or []]
        scripts += [step for command in scripts for word in command if " " in word for step in _script_steps(word) or []]
        rel = "" if package == project_path else f" ({package.relative_to(project_path).as_posix()}/)"
        for tool, config in found.items():
            runs = [components for name, place, components in started.runs if (name, place) == (tool, package)]
            every, component = _browser_runs(tool, scripts)
            known[tool] += len(runs)
            # Component tests are the suite only when no script runs others.
            if not (runs and (not all(runs) or every == component)) and _has_browser_tests(tool, config, project_path):
                suites.append(tool + rel)
    return suites, known


# What each tool prints when it runs tests, with any of its reporters for people.
_BROWSER_OUTPUT = {"playwright": re.compile(r"\bRunning \d+ tests? using \d+ workers?\b"), "cypress": re.compile(r"\(Run Starting\)")}


def _ran_after_all(suites: Sequence[str], known: Dict[str, int], output: str) -> List[str]:
    """The browser suites that did run: a Makefile, a shell script or a container started them, and the output has
    more runs of the tool than the scripts showed, enough for every suite of that tool."""
    text = strip_ansi(output)
    ran: List[str] = []
    for tool, pattern in _BROWSER_OUTPUT.items():
        named = [suite for suite in suites if suite.split(" ")[0] == tool]
        if named and len(pattern.findall(text)) >= len(named) + known.get(tool, 0):
            ran += named
    return ran


# The number of test files in the summary of Vitest ("Test Files  8 passed (8)") and Jest ("Test Suites: 8 passed, 8 total").
_FILES_RUN = re.compile(r"^[ \t]*Test Files[ \t]+[^\n]*\((\d+)\)[ \t]*$|^Test Suites:[^\n]*?\b(\d+) total\b", re.MULTILINE)


def _files_left_out(output: str, asked: int) -> int:
    """How many of the ``--paths`` files Vitest or Jest did not collect (outside its ``include``, a file of
    another runner): it says nothing about them, and its result covers only the rest."""
    counts = _FILES_RUN.findall(strip_ansi(output).replace("\r", ""))
    return max(0, asked - int(counts[0][0] or counts[0][1])) if len(counts) == 1 else 0


def _other_suites(project_path: Path, found: Dict[str, Any], detectors: Sequence[Any]) -> List[Tuple[str, str]]:
    """(stack, framework) of the other stacks of the folder, which the detected command does not name."""
    commands = [[Path(word).stem for word in found["cmd"] or []]]
    if found["type"] == "node":
        scripts = _read_json(project_path / "package.json").get("scripts")
        commands += _script_commands(scripts, "test") if isinstance(scripts, dict) else []
    elif found["type"] == "php":
        commands.append([json.dumps(_read_json(project_path / "composer.json").get("scripts") or {})])
    words = " ".join(word for command in commands for word in command)
    suites: List[Tuple[str, str]] = []
    for detector in detectors:
        other = detector(project_path, _empty_result())
        if other and other["type"] != found["type"] and _holds_tests(project_path, other["type"]) \
                and not _names_tool(words, _STACK_COMMANDS[other["type"]]):
            suites.append((other["type"], other["framework"]))
    return suites


# --------------------------------------------------------------------------
# Declared command (--cmd)
# --------------------------------------------------------------------------

def parse_command(text: str) -> Tuple[Dict[str, str], List[str]]:
    """Split a declared test command into (environment, argv). ValueError when unusable.

    Words are read by ``_shell_words``. Leading ``NAME=value`` words become environment
    variables. Shell operators are refused (the command runs without a shell), and so is a
    ``{paths}`` inside another word (``--filter={paths}``), which would reach the command as is.
    """
    try:
        words = _shell_words(text)
    except ValueError as exc:  # unbalanced quotes
        raise ValueError(f"cannot parse the test command: {exc}") from None
    operators = [word for word in words if SHELL_OPERATOR.match(word)]
    if operators:
        raise ValueError(
            f"shell operators are not supported ({' '.join(operators)}): the command runs without a shell; "
            "put the steps in a project script (npm, composer, make) and declare that"
        )
    if any(word in _LABELS.values() or f'"{word}"' in _LABELS.values() for word in words):
        raise ValueError("it holds a <...> label that the Running: line shows instead of a script of the runner: "
                         "run without --cmd, the runner detects this command itself")
    embedded = [word for word in words if PATHS_TOKEN in word and word != PATHS_TOKEN]
    if embedded:
        raise ValueError(
            f"{PATHS_TOKEN} must be a word of its own, not part of {embedded[0]!r}: it is replaced by one word per file"
        )
    env: Dict[str, str] = {}
    while words and ENV_ASSIGNMENT.match(words[0]):
        name, _, value = words.pop(0).partition("=")
        env[name] = value
    if not words:
        raise ValueError("the test command is empty")
    return env, words


# Programs that a project does not install for itself: a file with their name in node_modules/.bin is not the real one.
_FROM_PATH = {*PACKAGE_MANAGERS, "npx", "pnpx", "bunx", "node", "deno", "php", "composer", "git", "make"}


def resolve_executable(project_path: Path, name: str) -> Optional[str]:
    """Path of the command's executable: a path is taken relative to the project, a bare name is looked up
    where the project installs its tools (node_modules/.bin, vendor/bin, ``.venv`` or ``venv``), as the
    detection does, then on PATH. ``python -m pytest`` of tech.md is then the Python of the project."""
    if "/" in name or "\\" in name:
        candidate = Path(name) if Path(name).is_absolute() else project_path / name
        return which_in(candidate.parent, candidate.name) or (str(candidate) if candidate.is_file() else None)
    if name in _FROM_PATH:
        return which(name) or local_bin(project_path, name)
    if re.fullmatch(r"python3?(?:\.exe)?", name):
        return project_python(project_path)  # as the detection; on Windows "python" may be the stub of the Store
    if re.fullmatch(r"python3\.\d+(?:\.exe)?", name):
        return _venv_python(project_path) or which(name)
    # "playwright test" is of Node also in a repository whose .venv has the playwright of Python.
    found = local_bin(project_path, name) or which_in(project_path / "vendor" / "bin", name)
    for venv in venv_folders(project_path):
        found = found or which_in(venv / "Scripts", name) or which_in(venv / "bin", name)
    return found or which(name)


def _framework_of(argv: Sequence[str]) -> Optional[str]:
    """Known runner named in a declared command (exit 5 of pytest/unittest means no tests)."""
    names = [Path(word).stem.lower() for word in argv]
    for known in ("pytest", "unittest", "vitest", "jest", "pest", "phpunit", "rspec"):
        if known in names:
            return known
    return None


def _only_runner(argv: Sequence[str]) -> Optional[str]:
    """The runner that a declared command starts itself (``npx jest``, ``python -m pytest``), else None:
    a script (``npm run jest``, ``make pytest``) may run anything around it."""
    words = list(argv)
    if words[0] in ("npx", "pnpx", "bunx"):
        words = words[1:]
    elif words[0] in PACKAGE_MANAGERS and words[1:2] == ["exec"]:
        words = words[2:]
    while words and words[0].startswith("-"):
        words = words[1:]
    name = Path(words[0]).stem.lower() if words else ""
    if re.match(r"(?:python[\d.]*|py)$", name) and words[1:2] == ["-m"] and len(words) > 2:
        name = words[2]
    if name == "node" and "--test" in words:
        name = "node --test"
    return name if name in _OWN_FAILURES or name in _PLAIN_SUMMARY_LINES else None


def declared_command(project_path: Path, text: str) -> Dict[str, Any]:
    """The detection result for ``--cmd``. ValueError when the command cannot be parsed."""
    env, argv = parse_command(text)
    result = _empty_result()
    result.update({"type": "declared", "framework": _framework_of(argv), "env": env,
                   "coverage_skip_reason": COVERAGE_DECLARED, "declared": True})
    composer = Path(argv[0]).stem == "composer"
    result["other_suites"], result["browser_runs"] = _browser_suites(project_path, _composer_entries(project_path, argv[1:]) if composer else [[argv]])
    launcher = argv[0] == "py" and _venv_python(project_path) and not re.match(r"-\d|-V:", " ".join(argv[1:2]))
    executable = resolve_executable(project_path, "python" if launcher else argv[0])
    if not executable:
        return _not_runnable(result, result["framework"], f"command not found: {argv[0]}")
    result["cmd"] = [executable, *argv[1:]]
    result["skip_reason"] = None
    result["only_runner"] = _only_runner(argv)
    return result


def scoped_command(cmd: List[str], framework: Optional[str], paths: Sequence[str],
                   project_path: Optional[Path] = None) -> Optional[List[str]]:
    """``cmd`` restricted to the test files ``paths``, or None when the runner cannot take files.

    ``npm test`` passes the files after ``--`` only when the framework is known (vitest, jest,
    or a script that is only ``node --test`` plus flags): an arbitrary test script may ignore
    or misread them.
    """
    if framework == "node --test" and any(re.search(r"[*?\[\]{}]", path) for path in paths):
        return None  # node reads "app/[id]/a.test.js" as a glob: another file would run, or none
    if framework in ("vitest", "node --test", "pytest", "rspec", "rails test"):
        extra = list(paths)
    elif framework == "jest":
        extra = ["--runTestsByPath", *paths]
    elif framework in ("phpunit", "pest"):  # Pest hands its arguments to PHPUnit
        version = _phpunit_version(project_path) if project_path else None
        # Before 10.4 PHPUnit reads the first file and ignores the others in silence.
        if len(paths) > 1 and (version < (10, 4) if version else framework == "phpunit"):
            return None
        extra = list(paths)
    elif framework == "unittest":  # the files replace discovery
        if project_path is None:
            return [cmd[0], "-m", "unittest", "-v", *paths]
        return _unittest_paths_command(cmd[0], project_path, paths)
    elif framework == "django":  # a dotted module name or a folder, never a file
        extra = [path[:-3].replace("/", ".") if path.endswith(".py") else path for path in paths]
    elif framework == "go test":
        # go test takes packages: the one of a file, every one below a folder
        folders = {(Path(path) / "..." if project_path and (project_path / path).is_dir() else Path(path).parent).as_posix()
                   for path in paths}
        packages = sorted("." if folder == "." else f"./{folder}" for folder in folders)
        return [word for word in cmd if word != "./..."] + packages
    else:
        return None
    if len(cmd) == 2 and cmd[1] == "test":  # npm test
        return [*cmd, "--", *extra]
    return [*cmd, *extra]


def _runs_one_phpunit_file(project_path: Path, framework: Optional[str], cmd: List[str], paths: Sequence[str]) -> bool:
    """True when a declared command hands several files to a PHPUnit before 10.4, itself or through a wrapper
    (``php artisan test {paths}``, ``composer test {paths}``), whose name says nothing about the version."""
    if framework in ("phpunit", "pest"):
        return not scoped_command(cmd, framework, paths, project_path)
    wrapper = {"composer", "artisan", "sail", "paratest"} & {Path(word).stem for word in cmd}
    return bool(wrapper and _phpunit_version(project_path)) and not scoped_command(cmd, "phpunit", paths, project_path)


def _paths_for_the_tool(project_path: Path, framework: Optional[str], cmd: List[str], paths: Sequence[str]) -> Tuple[List[str], Optional[str]]:
    """``paths`` as the tool behind a declared command reads them, or the reason why it cannot take them: with
    ``app/[id]/a.test.js`` it would leave that file out and say nothing."""
    if _runs_one_phpunit_file(project_path, framework, cmd, paths):
        return [], "this PHPUnit runs only the first of several files"
    if any(re.search(r"[\[\](){}*?+^$|]", path) for path in paths):
        started = _StartedCommands(project_path, packages_of(project_path))
        started.follow([cmd], project_path)
        jest = any({"jest", "react-scripts"} & {Path(word).stem for word in step} and "--runTestsByPath" not in [*step, *cmd] for step in (item.step for item in started.steps))
        if jest or any(tool == "playwright" for tool, _package, _components in started.runs):  # they read regular expressions
            return [re.sub(r"[\[\](){}*?+^$|]", ".", path) for path in paths], None
        if any("--test" in step and {"node", "tsx"} & {Path(word).stem for word in step} for step in (item.step for item in started.steps)) \
                and scoped_command(cmd, "node --test", paths) is None:
            return [], "node --test reads the path of a file as a pattern"
    return list(paths), None


def fill_paths(cmd: List[str], paths: Sequence[str]) -> List[str]:
    """A declared command with its ``{paths}`` token replaced by ``paths`` (removed without)."""
    filled: List[str] = []
    for word in cmd:
        filled.extend(paths if word == PATHS_TOKEN else [word])
    return filled


def resolve_paths(project_path: Path, paths: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Project-relative POSIX paths and the list of invalid entries (missing or outside)."""
    relative: List[str] = []
    invalid: List[str] = []
    for raw in paths:
        candidate = Path(raw)
        full = (candidate if candidate.is_absolute() else project_path / candidate).resolve()
        try:
            rel = full.relative_to(project_path)
        except ValueError:
            invalid.append(f"{raw} (outside the project)")
            continue
        if not full.exists():
            invalid.append(f"{raw} (not found)")
            continue
        relative.append(rel.as_posix())
    return relative, invalid


# --------------------------------------------------------------------------
# Reading the test output
# --------------------------------------------------------------------------

# unittest; Twisted trial ("PASSED (skips=3)"); shUnit2 ("Ran 3 tests.", then "OK (skipped=3)", where it counts asserts)
_UNITTEST_RAN = re.compile(r"^Ran (\d+) tests?(?: in |\.\n\n(?:JUnit XML file [^\n]*\n\n)?(?=OK|FAILED))", re.MULTILINE)
_UNITTEST_RESULT = re.compile(r"^(?:OK|PASSED|FAILED)(?: \(([^)\n]*)\))?[ \t]*$", re.MULTILINE)
# The tests that unittest shows as passed: "test_a (test_x.A.test_a) ... ok" with -v, a dot of the line above the
# summary without it. A class skipped in setUpClass, and each skipped subTest, is in "skipped=" but not in "Ran".
_UNITTEST_OK = re.compile(r"^\w+ \([\w.<>]+\)(?:\n[^\n]+)? \.\.\. ok[ \t]*$", re.MULTILINE)
_UNITTEST_DOTS = re.compile(r"^([.sFExu]+)\n-{70}\nRan \d+ tests? in ", re.MULTILINE)
_TRIAL_KEYS = {"skips": "skipped", "expectedFailures": "expected failures", "unexpectedSuccesses": "unexpected successes"}
# Vitest and Jest print a file/suite summary ("Test Files  3 passed", "Test Suites: 3 passed")
# before the test summary ("Tests  22 passed (22)", "Tests: 20 passed, 22 total"): count tests.
_TESTS_LINE = re.compile(r"^[ \t]*Tests:?[ \t]+(\S[^\n]*)$", re.MULTILINE)
# Pest ends the line with its assertions: "Tests:    2 todos, 1 incomplete, 3 passed (3 assertions)"
_PEST_LINE = re.compile(r"\d [a-z]+ \((\d+) assertions?[^)\n]{0,80}\)[ \t]*$")
# node --test summary: "ℹ tests 2" (spec reporter) or "# tests 2" (TAP reporter).
_NODE_TEST = re.compile(
    r"^[ \t]*[^\sA-Za-z0-9]{1,2}[ \t]+(tests|pass|fail|cancelled|skipped|todo)[ \t]+(\d+)[ \t]*$", re.MULTILINE
)
# The line of a test file: "✔ test/a.test.js (40.1ms)", or "ok 1 - test/a.test.js" in TAP (a backslash is doubled).
_NODE_FILE_LINE = re.compile(r"^(?:✔ (?P<spec>\S[^\n]*\.[cm]?[jt]s) \(\d[\d.]*ms\)|ok \d+ - (?P<tap>\S[^\n]*\.[cm]?[jt]s))[ \t]*$", re.MULTILINE)
# The files that node --test looks for: *.test.js, *-test.js, *_test.js, test-*.js, test.js, and any below test/.
_NODE_TEST_FILE = re.compile(r"/test/|/(?:[^/]*[._-]test|test-[^/]*|test)\.[cm]?[jt]s$")
_JS_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\\\"'])//[^\n]*", re.DOTALL)
# ``import { strictEqual as eq } from "node:assert"``: the names it gives check, whatever they are called.
_JS_ASSERT = re.compile(r"\bimport\b[ \t]*([\w$\s{},*]{1,500}?)\bfrom\b[ \t]*[\"'](?:node:)?(?:assert|chai|expect)(?:/\w+)?[\"']"
                        r"|\b(?:const|let|var)\s+([\w$\s{},:]{1,500}?)\s*=\s*require\(\s*[\"'](?:node:)?(?:assert|chai|expect)(?:/\w+)?[\"']\s*\)")
_JS_CHECK = re.compile(r"\b(?:assert\w*(?:\.\w+)*|expect|ok|equal|\w+Equal|rejects|throws)\s*\("
                       r"|(?<![.\w])(?:match|test|it|describe|suite)\s*\(|\.should\b")
# What ends a script that checks something by itself; execSync throws when the command fails.
_JS_STOP = re.compile(r"\bthrow\b|\bprocess\.exit|\bexec(?:File)?Sync\s*\(")
# A module of the project that a script loads: group 1 holds the names it gives, group 2 or 3 is its path.
_JS_IMPORT = re.compile(r"\b(?:import|export)\b[ \t]*(?:([\w$\s{},*]{1,500}?)\bfrom\b[ \t]*)?[\"'](\.[^\"'\n]*)[\"']"
                        r"|(?:\b(?:const|let|var)\s+([\w$\s{},:]{1,500}?)\s*=\s*(?:await\s+)?)?\b(?:require|import)\s*\(\s*[\"'](\.[^\"'\n]*)[\"']\s*\)")
_JS_SUFFIXES = ("", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", "/index.js", "/index.mjs", "/index.cjs", "/index.ts")
_PYTEST_SUMMARY = re.compile(  # pytest 9 adds "2 subtests passed"
    r"^(?:=+ )?((?:\d+ (?:subtests )?[a-z]+(?:, )?)+) in \d+(?:\.\d+)?s(?: \([\d:]+\))?(?: =+)?[ \t]*$", re.MULTILINE
)
_PYTEST_NOTHING = re.compile(r"^(?:=+ )?no tests ran in \d", re.MULTILINE)
_MOCHA = re.compile(r"^[ \t]*(\d+) (passing|failing|pending)\b", re.MULTILINE)
# PHPUnit: "OK (5 tests, 10 assertions)", or "Tests: 5, Assertions: 9, Failures: 1, Skipped: 1."
_PHPUNIT_OK = re.compile(r"^OK \((\d+) tests?, \d+ assertions?\)", re.MULTILINE)
_PHPUNIT_TOTALS = re.compile(r"^Tests: (\d+), Assertions: \d+((?:, [A-Z][A-Za-z ]*: \d+)*)\.?[ \t]*$", re.MULTILINE)
_BUN = re.compile(r"^[ \t]*(\d+) (pass|fail|skip|todo)[ \t]*$", re.MULTILINE)  # bun test: one count per line
# RSpec "3 examples, 1 failure, 1 pending"; Jasmine "3 specs, 1 failure, 1 pending spec"
_RSPEC = re.compile(r"^(\d+) (?:examples?|specs?), (\d+) failures?(?:, (\d+) pending)?", re.MULTILINE)
_MINITEST = re.compile(r"^(\d+) runs, \d+ assertions, (\d+) failures, (\d+) errors, (\d+) skips", re.MULTILINE)
_CARGO = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed;(?: (\d+) ignored;)?", re.MULTILINE)  # one line per test binary
# Maven Surefire: the per-class lines end with "Time elapsed"; the per-module totals do not.
_SUREFIRE = re.compile(
    r"^(?:\[\w+\] )?Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)[ \t]*$", re.MULTILINE
)
_DOTNET_SUMMARY = re.compile(
    r"Test summary: total: (\d+)[,;] failed: (\d+)[,;] succeeded: (\d+)(?:[,;] skipped: (\d+))?", re.IGNORECASE
)
_DOTNET_PROJECT = re.compile(r"(?:Passed|Failed|Skipped)!\s+[-–]\s+Failed:\s+(\d+),\s+Passed:\s+(\d+),\s+Skipped:\s+(\d+),\s+Total:\s+(\d+)")
# Playwright prints "Running 3 tests using 1 worker", then one count per line.
_PLAYWRIGHT_RUN = re.compile(r"^Running \d+ tests? using \d+ workers?", re.MULTILINE)
_PLAYWRIGHT_COUNT = re.compile(r"^  (\d+) (passed|failed|flaky|skipped|did not run|interrupted)(?: \(\d[\d.]*[a-z]+\))?[ \t]*$",
                               re.MULTILINE)
# go test -v: one line per test, the subtests ("TestA/case") below their parent.
# A test that printed no line end has its result behind the text: "loading--- SKIP: TestA (0.00s)".
_GO_TEST = re.compile(r"^(?P<before>[^\n]*?)--- (?P<state>PASS|SKIP|FAIL): (?P<name>\S+) \(\d[\d.]*s\)[ \t]*$", re.MULTILINE)
# Gradle with testLogging events: "CalcTest > adds() PASSED"
_GRADLE_TEST = re.compile(r"^(?!> )(?=\S[^\n]*? > )([^\n]+) (PASSED|SKIPPED|FAILED)[ \t]*$", re.MULTILINE)
_GO_RUN = re.compile(r"=== RUN +(\S+)")


def _go_results(output: str) -> List["re.Match[str]"]:
    """The result lines of ``go test -v``. One behind other text counts only for a test that ``=== RUN`` announced:
    a test may print the output of another ``go test``."""
    announced = set(_GO_RUN.findall(output))
    return [match for match in _GO_TEST.finditer(output) if not match["before"].strip() or match["name"] in announced]


# ExUnit up to 1.19 "1 doctest, 3 tests, 0 failures, 1 skipped (2 excluded)", Bats "3 tests, 0 failures, 1 skipped",
# test-unit "3 tests, 4 assertions, 0 failures, 0 errors, 1 pendings, 0 omissions, 0 notifications"
_COUNT_LINE = re.compile(r"^(?=[^\n]{0,80}(?:tests?|property|properties), )((?:\d+ [\w-]+, )+)(\d+) failures?((?:, \d+ [a-z]+(?: run)?)*)"
                         r"(?: \(\d+ excluded\))?[ \t]*$", re.MULTILINE)
# Runners that print one line per run, "total" being the number of tests in it. What did not pass is in the groups
# "failed" and "skipped", else in the words of the line (_LINE_FAILED, _LINE_SKIPPED).
_LINE_SUMMARIES = {
    "catch2": re.compile(r"^All tests passed \(\d+ assertions? in (?P<total>\d+) test cases?\)$"
                         r"|^test cases: +(?P<cases>\d+) \|[^\n]*$", re.MULTILINE),
    # CTest 3 "100% tests passed, 0 tests failed out of 2", CTest 4 "100% tests passed out of 2": skipped tests included
    "ctest": re.compile(r"^\d+% tests passed(?:, (?P<failed>\d+) tests? failed)? out of (?P<total>\d+)$", re.MULTILINE),
    "prove": re.compile(r"^Files=\d+, Tests=(?P<total>\d+), [^\n]*\nResult: (?:PASS|NOTESTS)$", re.MULTILINE),
    "nette": re.compile(r"^(?:OK|FAILURES!) \((?P<total>\d+) tests?, [^\n]*\bseconds\)$", re.MULTILINE),
    "kaocha": re.compile(r"^(?P<total>\d+) tests, \d+ assertions, (?:\d+ errors, )?(?:\d+ pending, )?\d+ failures\.$", re.MULTILINE),
    "atoum": re.compile(r"^(?:Success|Failure) \(\d+ tests?, \d+/(?P<total>\d+) methods?, \d+ void methods?, [^\n]*\)!$", re.MULTILINE),
    # Bazel counts test targets; with --test_summary=detailed the line above counts the test cases
    "bazel": re.compile(r"^(?:Test cases: finished with \d+ passing, (?P<skipped>\d+) skipped and (?P<failed>\d+) failing"
                        r" out of (?P<cases>[1-9]\d*) test cases\n+)?Executed \d+ out of (?P<total>\d+) tests?: [^\n]*$", re.MULTILINE),
    "gotestsum": re.compile(r"^DONE(?: \d+ runs,)? (?P<total>\d+) tests\b[^\n]* in \d[\d.]*s$", re.MULTILINE),
    "dart": re.compile(r"^\d+:\d\d \+(?P<passed>\d+)(?: ~(?P<skipped>\d+))?(?: -(?P<failed>\d+))?: "  # dart test, flutter test
                       r"(?:All (?:other )?tests passed!|All tests skipped\.|Some tests failed\.)", re.MULTILINE),
}
_LINE_FAILED = re.compile(r"\b(\d+) (?:failures?|failed(?! as expected)|fails?|errors?|exceptions?|uncompleted methods?)\b")
_LINE_SKIPPED = re.compile(r"\b(\d+) (?:skipped|(?:was|were) skipped|pending|void methods?|not run)\b")
# The tests that these runners count as passed, and name elsewhere as skipped.
_LINE_NOT_RUN = {
    "ctest": re.compile(r"^\t *\d+ - [^\n]* \(Skipped\)$", re.MULTILINE),
    # prove -v; the subtests are indented, and are not in the total
    "prove": re.compile(r"^(?:not )?ok\b[^\n]*(?<!\\)#[ \t]*(?i:skip|todo)", re.MULTILINE),
}
_GOTESTSUM_SKIPPED = re.compile(r"^=== SKIP: (\S+ \S+) \(", re.MULTILINE)
_GENERIC = re.compile(r"\b(\d+)\s+(?:tests?\s+)?(passed|failed)\b")  # case-sensitive: "test_2 PASSED" is a test name
# What the tests of a generic format are called next to a count.
_TEST_NOUN = (r"(?:tests?|specs?|suites?|scenarios?|examples?|assertions?|expectations?|checks?|cases?"
              r"|test (?:files?|cases?|suites?))")
# A count that goes on as a sentence ("3 failed retries simulated", "1 failed login attempt recorded")
# is a log line of the application. "2 failed", "2 failed: a, b", "2 failed - 3 passed", "1 failed out
# of 4" and "2 failed modules" are not: when in doubt, the count is a result.
_SENTENCE = re.compile(
    r"[ \t]+(?!(?:and|or|but|with|without|in|of|out|on|at|after|for|from|because|due|while|when|as|to|by|during|since)\b)"
    r"[^\W\d][\w'-]*[ \t]+[^\W\d]", re.IGNORECASE
)
_NAMES_TESTS = re.compile(rf"\b{_TEST_NOUN}\b", re.IGNORECASE)
# The line of one test ("✔ shows 1 failed login", "ok 3 - …", Playwright's "ok 1 a.spec.ts:3:1 › …"):
# or a line of its source in an error report ("> 3 | test('shows 2 failed')"): the numbers in it
# are part of the title. "✓ 5 passed" is a count.
_TEST_TITLE = re.compile(r"^[ \t]*(?:[✓✔√][ \t]+(?!\d+[ \t]+(?:tests?[ \t]+)?(?:passed|failed)\b)|ok[ \t]+\d+\b"
                         r"|(?:>[ \t]*)?\d+ \|)|^[^\n]* › ")
# Cucumber counts the steps again below the scenarios: "3 scenarios (3 passed)", "9 steps (9 passed)".
_CUCUMBER_STEPS = re.compile(r"^(\d+ scenarios? [^\n]*\n)\d+ steps? [^\n]*$", re.MULTILINE)
_NO_TEST_FILES = re.compile(
    r"(?:No test files found(?:, exiting with code)?|No tests found, exiting with code)(?: (?P<code>\d+))?|^No tests executed!"
    # bun test, AVA, Jasmine. Not the "Error: No tests found" of Playwright: a spec that cannot be loaded prints it too.
    r"|^(?:error: 0 test files matching |No tests found!$)|Couldn[’']t find any files to test$|^Incomplete: No specs found$",
    re.IGNORECASE | re.MULTILINE
)
# go test exits 0 for a package in which no test was selected: "ok pkg 0.003s [no tests to run]",
# with a "PASS" line under the warning when verbose. Nothing ran there.
_GO_NO_TESTS = re.compile(
    r"^testing: warning: no tests to run\n(?:PASS$)?|^ok[ \t][^\n]*\[no tests to run\][ \t]*$", re.MULTILINE
)
# npm prints the script it runs ("> node a.js"; npm 12: "npm notice run node a.js"), yarn and bun
# "$ node a.js": the words of a command line are not a test result.
_COMMAND_ECHO = re.compile(r"^(?:> |\$ |npm notice )[^\n]*$", re.MULTILINE)
# What builds, linters and task runners count.
_BUILD_NOUN = (r"files?|modules?|pages?|routes?|migrations?|packages?|tasks?|projects?|chunks?|assets?|images?|links?|rules?|builds?|jobs?"
               r"|warnings?|not")
# Each line says that a test passed. A bare count does not ("Running 3 tests", "Total tests: 3", "3 tests
# skipped", "A total of 1 test files matched"): every test in it may have been skipped, or there is none.
_TEST_EVIDENCE = (
    # "5 passed", "5 unit tests passed"; not "3 migrations succeeded"
    re.compile(rf"\b[1-9]\d*\s+(?:(?:(?!not\b)[^\W\d][\w-]*\s+)?(?:sub|doc)?(?:{_TEST_NOUN}|features?|stories|properties)\s+"
               r"(?:(?:have|has|were|was|are|is|all|successfully)\s+)?)?(?:pass|passed|passing|succeeded|successful)\b", re.IGNORECASE),
    # "8 snapshots passed", "3 smoke scripts passed": a script may name its tests as it likes; not "12 files passed"
    re.compile(rf"^[ \t]*(?:[✓✔√][ \t]*)?[1-9]\d*[ \t]+(?:(?!not\b)[^\W\d][\w-]*[ \t]+)?(?!(?:{_BUILD_NOUN})\b)[^\W\d][\w-]*[ \t]+passed\b",
               re.IGNORECASE | re.MULTILINE),
    re.compile(rf"\b[1-9]\d*[ \t]+{_TEST_NOUN}[ \t]+(?:completed?|ok)\b(?![^\n]{0,80}\bskipped\b)", re.IGNORECASE),
    re.compile(r"\b(?:passed|succeeded):\s*[1-9]\d*\b", re.IGNORECASE),  # dotnet, uvu
    re.compile(r"^\*\*\* No errors detected$", re.MULTILINE),    # Boost.Test, which fails when it has no test to run
    re.compile(r"^OK \([1-9]\d* tests?\)", re.MULTILINE),       # JUnit 4
    re.compile(r"^\[  PASSED  \] [1-9]\d* tests?\b", re.MULTILINE),  # GoogleTest
    re.compile(r"^Ran [1-9]\d* tests containing \d+ assertions\.\s+0 failures, 0 errors\b", re.MULTILINE),  # clojure.test
    re.compile(r"\bExecuted ([1-9]\d*) tests?, with (?!\1 tests? skipped\b)[^\n]{0,40}\b0 failures\b"),  # XCTest
    re.compile(r"\bExecuted\s+[1-9]\d*\s+of\b"),                 # karma
    re.compile(r"\bTests run:\s*([1-9]\d*)\b(?![^\n]{0,80}\bSkipped:\s*\1\b)"),  # JUnit, Maven Surefire
    re.compile(r"^ok\s+\d+\b(?![^\n]*#[ \t]*(?i:skip|todo))", re.MULTILINE),  # TAP: "ok 1 - adds", not "ok 2 - b # SKIP"
    # go test: "ok  pkg  0.012s", or "ok  pkg  (cached)" for a package whose passing result is cached
    re.compile(r"^ok\s+\S+\s+(?:\(?\d[\d.]*m?s\)?|\(cached\))", re.MULTILINE),
    re.compile(r"^[ \t]*(?:---[ \t]+)?PASS\b", re.MULTILINE),    # jest "PASS src/a.test.js", go "--- PASS:"
)
# Check marks of spec reporters. The steps of a build ("✓ 34 modules transformed", "✓ Compiled successfully", "✔ Generated
# Prisma Client"), a server ("✓ Ready in 1200ms") and the verdict of a linter ("✔ No circular dependency found!") are no tests.
_CHECK_MARK = re.compile(
    r"^[ \t]*[✓✔√][ \t]+(?!(?i:\d+\s+(?:modules?|files?|pages?|routes?)\b|(?:(?:vite|client|server|nitro|nuxt)\s+)*(?:built|warmed up)\b"
    r"|types generated\b|build complete in \d|test run with 0 tests\b|building\b|compiled\b"
    r"|done\b|finished\b|completed in\b|linting\b|collecting\b|generat(?:ing|ed)\b|finali[sz]ing\b|checking\b|starting\b|ready\b"
    r"|you can preview\b|all good\b|browser application bundle\b|index html generation\b"
    r"|no (?:eslint|circular|dependency violations|issues|problems|vulnerabilities)\b))\S", re.MULTILINE)
# Next.js lists the experiments of its configuration with check marks.
_NEXT_EXPERIMENTS = re.compile(r"^- Experiments \(use with caution\):\n(?:  \S [^\n]*\n?)+", re.MULTILINE)
# Tests that the output of an uncounted runner reports as not run: AVA "2 tests skipped", TAP, VSTest "    Skipped: 3".
_SKIPPED_TESTS = re.compile(r"^[ \t]*[1-9]\d* tests? (?:skipped|todo)[ \t]*$|^ok[ \t]+\d+\b[^\n]*#[ \t]*(?i:skip|todo)"
                            r"|^[ \t]+Skipped: [1-9]\d*[ \t]*$", re.MULTILINE)
# dotnet test exits 0 for a project in which it finds no test, or none that the filter selects. CTest, Nette Tester,
# Catch2 and dart test have their own line.
_DOTNET_NO_TESTS = re.compile(r"^No test (?:is available in|matches the given testcase filter) "
                              r"|^No tests (?:were found!!!|found|ran\.?)$", re.MULTILINE)
# Failures reported in the output, whatever the summary the parser picked. A command that exits 0
# while one of these lines is present (a wrapper that loses an exit code, two suites where the last
# one is green) is FAIL: an observed failure always wins. Each has the shape one runner prints.
_UNITTEST_FAILED = re.compile(r"^FAILED \((?:[A-Za-z ]+=\d+(?:, )?)+\)[ \t]*$", re.MULTILINE)
_PYTEST_FAILED = re.compile(r"^(?:=+ )?(?:\d+ (?:subtests )?[a-z]+, )*[1-9]\d* (?:failed|errors?)(?:, \d+ (?:subtests )?[a-z]+)*"
                            r" in \d+(?:\.\d+)?s\b", re.MULTILINE)
# jest, vitest: a file that cannot be loaded fails only in the files line ("Test Files  1 failed | 2 passed")
_JEST_FAILED = re.compile(r"^[ \t]*(?:Tests|Test Files|Test Suites):?[ \t]+[^\n]*\b[1-9]\d* failed\b", re.MULTILINE)
_NODE_FAILED = re.compile(r"^[ \t]*[^\sA-Za-z0-9]{1,2}[ \t]+(?:fail|cancelled)[ \t]+[1-9]\d*[ \t]*$", re.MULTILINE)
# go test ("FAIL<tab>pkg  0.01s"), jest file ("FAIL src/a.test.js"): a path or a package follows,
# so "FAIL fast mode enabled" is a log line.
_FAIL_LINE = re.compile(r"^(?:--- FAIL:|FAIL\t|FAIL[ \t]+[^\n]*[./\\]\w)", re.MULTILINE)
_FAILURE_SIGNALS = (
    _UNITTEST_FAILED, _PYTEST_FAILED, _JEST_FAILED, _NODE_FAILED, _FAIL_LINE,
    re.compile(r"^not ok \d+\b(?![^\n]*#\s*(?i:todo|skip))", re.MULTILINE),                     # TAP
    re.compile(r"^[ \t]*[1-9]\d* failing\b", re.MULTILINE),                                     # mocha
    re.compile(r"^[ \t]*\d+ pass\n(?:[ \t]*\d+ (?:skip|todo)\n)*[ \t]*[1-9]\d* fail[ \t]*$", re.MULTILINE),  # bun test
    re.compile(r"^[ \t]*[1-9]\d* failed[ \t]*\n[ \t]+[^\n]* › ", re.MULTILINE),                  # Playwright, then the tests
    re.compile(r"^[ \t]*─+[ \t]*\n[ \t]*\n[ \t]*[1-9]\d* tests? failed[ \t]*$", re.MULTILINE),   # AVA
    # Any runner: "2 failed, 1 passed" on one line, or both counts alone on two lines in a row
    re.compile(rf"^[ \t]*[1-9]\d* (?:{_TEST_NOUN} )?failed\b(?:[^\n]*\b|:?[ \t]*\n[ \t]*)\d+ (?:{_TEST_NOUN} )?passed\b", re.MULTILINE),
    re.compile(rf"^[ \t]*\d+ (?:{_TEST_NOUN} )?passed\b[^\n]*\b[1-9]\d* (?:{_TEST_NOUN} )?failed\b", re.MULTILINE),
    re.compile(rf"^[ \t]*\d+ (?:{_TEST_NOUN} )?passed[ \t]*\n[ \t]*[1-9]\d* (?:{_TEST_NOUN} )?failed:?[ \t]*$", re.MULTILINE),
    # Turborepo "Failed:    web#test", Nx " NX   3 tasks: 2 succeeded, 1 failed" and "✖ nx run web:test"
    re.compile(r"^(?:Failed:[ \t]+\S+#\S|[ \t]*(?:NX|Lerna \(powered by Nx\))[ \t]{2,}[^\n]*\bfailed[ \t]*$|[ \t]*[✖×][ \t]+nx run )",
               re.MULTILINE),
    re.compile(r"^\*\*\* (?:[1-9]\d* failures? (?:is|are) detected|Errors were detected in the test|The test \w+ \"[^\n]*\" (?:was aborted|has timed out))",
               re.MULTILINE),                                                                    # Boost.Test
    re.compile(r"^Files=\d+, Tests=\d+, [^\n]*\nResult: FAIL$", re.MULTILINE),                  # prove
    re.compile(r"^FAILED \| \d+ passed\b", re.MULTILINE),                                        # deno test
    re.compile(r"\bExecuted \d+ of \d+\b[^\n]{0,40}(?:\([1-9]\d* FAILED\)| ERROR\b| DISCONNECTED\b)"),  # karma
    re.compile(r"^(?:FAILURES|ERRORS)!$", re.MULTILINE),                                         # PHPUnit
    re.compile(r"^Tests: \d+, Assertions: \d+, [^\n]*\b(?:Failures|Errors): [1-9]", re.MULTILINE),  # PHPUnit
    re.compile(r"^\d+ (?:examples?|specs?), [1-9]\d* failures?", re.MULTILINE),                  # RSpec, Jasmine
    re.compile(r"^\d+ runs, \d+ assertions, (?:[1-9]\d* failures|\d+ failures, [1-9]\d* errors)", re.MULTILINE),  # minitest
    re.compile(r"^test result: FAILED\.", re.MULTILINE),                                         # cargo
    re.compile(r"^(?:\[\w+\] )?Tests run: \d+, (?:Failures: [1-9]|Failures: \d+, Errors: [1-9])", re.MULTILINE),  # Surefire
    re.compile(r"Test summary: total: \d+[,;] failed: [1-9]", re.IGNORECASE),                    # dotnet
    re.compile(r"\bFailed!\s+[-–]\s+Failed:\s+[1-9]"),                                           # dotnet (per project)
)
# The failure shapes of a runner that is all the test command runs: with its own green summary, the
# shapes of the others are words of the application ("FAIL src/x.js simulated" in a node --test suite).
_OWN_FAILURES = {
    "unittest": (_UNITTEST_FAILED,), "pytest": (_PYTEST_FAILED,), "node --test": (_NODE_FAILED,),
    "jest": (_JEST_FAILED, _FAIL_LINE), "vitest": (_JEST_FAILED, _FAIL_LINE),
}
# Plain summaries: a line that starts with "2 failed", "2 failed tests", "2 failed out of 9", "2 fail". An
# application words its log that way too ("1 failed, 1 imported"), so they are read only where no known
# summary with passed tests already answers.
_PLAIN_FAILURES = (
    re.compile(rf"^[ \t]*[1-9]\d* (?:tests? )?failed(?:[ \t]*(?:$|[^\w\s])|[ \t]+(?:in|of|out|and|but|with|{_TEST_NOUN})\b)",
               re.MULTILINE),
    re.compile(r"^[ \t]*[1-9]\d* fail[ \t]*$", re.MULTILINE),
)
# The count lines of the runners whose summary is a plain one, for a test command that runs only them.
_PLAIN_SUMMARY_LINES = {
    "playwright": re.compile(r"^  \d+ (?:passed|failed)(?: \(\d[\d.]*[a-z]+\))?$"),
    "ava": re.compile(r"^  \d+ tests? (?:passed|failed)$"),
}
# Failures in a format the runner knows no summary of: the counterpart of the evidence above, read
# only when no known summary decides and never in the title of one test.
_GENERIC_FAILURES = (
    re.compile(rf"\b[1-9]\d*[ \t]+(?:[\w-]+[ \t]+)?{_TEST_NOUN}[ \t]+(?:failed|failing)\b", re.IGNORECASE),  # "2 checks failed"
    re.compile(r"\b(?:failed|failures):[ \t]*[1-9]\d*\b", re.IGNORECASE),    # JUnit "Tests run: 3,  Failures: 1", VSTest
)
# ExUnit "5 tests, 2 failures", XCTest "Executed 5 tests, with 2 failures": the second after the first.
_TEST_COUNT = re.compile(rf"\b\d+[ \t]+(?:[\w-]+[ \t]+)?{_TEST_NOUN}\b", re.IGNORECASE)
_FAILURE_COUNT = re.compile(r"\b[1-9]\d*[ \t]+(?:failures?|errors?)\b", re.IGNORECASE)
# Same, for an output without any count: the line of a failed test ("✖ 3 problems" is ESLint).
_FAILED_TEST_LINE = re.compile(r"^[ \t]*(?:[✖✗✘×][ \t]+(?!\d+[ \t]+problems?\b)\S|(?:---[ \t]+)?FAIL\b)")
# npm announces each lifecycle script it runs: "> app@1.0.0 pretest" (npm 6 and pnpm add the folder),
# "npm notice run app@1.0.0 pretest" from npm 12, without "name@version" when package.json has no
# name. The command itself follows in the same form: "> cargo test" announces no script. "pretest:unit"
# is a hook as well ("posttest:unit" is not read: no line says where the script that ran it goes on).
_NPM_STAGE = r"((?:pre|post)?test|(?:pre)?test:[\w:.-]+)"
_NPM_LIFECYCLE = re.compile(rf"^(?:> |npm notice run )(?:(?:\S+@\S*|@) {_NPM_STAGE}(?:\s.*)?|{_NPM_STAGE})$")

# Task runners relay the output of many scripts and put a name before every line. Every rule above
# reads the start of a line, so the name is removed first and the lines of each task are put together
# (they are mixed when tasks run at the same time). Group 1 is the name, group 2 the task in it.
_LINE_PREFIXES = {
    "turbo": re.compile(r"^((?:(?:@[\w.-]+/)?[\w.-]+|//):([A-Za-z][\w:.-]*)):(?: |$)"),        # "@acme/web:test: "
    "pnpm": re.compile(r"^(\S+ ([A-Za-z][\w:.-]*))(?::(?: |$)|(?=\$ ))"),                      # "packages/web test: "
    "nx": re.compile(r"^((?:@[\w.-]+/)?[\w.-]+()):(?: |$)"),                                   # Nx, Lerna: "web: "
    "label": re.compile(r"^(\[[\w@][^\]\n]*\]()):?(?: |$)"),                                   # concurrently, Yarn: "[0] "
    "compose": re.compile(r"^((?!ok\b|FAILED\b)[A-Za-z][\w.-]*()) +\|(?: |$)"),                # docker compose: "web-1  | "
}
# "web: " and "packages/web test: " may be ordinary text ("Error: ", "Test Files: "). They are names when the
# same prefix also announces a script ("web: > web@1.0.0 test", "packages/web test$ vitest run"); "bun run --filter"
# names it only at the end ("web test: Exited with code 0").
_ANNOUNCED = {"pnpm": re.compile(r"^(\S+ [A-Za-z][\w:.-]*)(?:\$ |: Exited with code \d+$)"),
              "nx": re.compile(r"^((?:@[\w.-]+/)?[\w.-]+): (?:> |\$ |npm notice run )")}
_NX_TASK = re.compile(r"^> nx run ((?:@[\w.-]+/)?[^\s:]+):(\S+)")
_LERNA_TASK = re.compile(r"^> ((?:@[\w.-]+/)?[^\s:]+):(\S+)")  # only in the output of Lerna: npm echoes commands with "> " too
_TIMESTAMP = re.compile(r"^\[?(?:\d{4}-\d\d-\d\d[T ])?\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?\]?(?:[ \t]|$)")
_MAX_PREFIXES = 3  # nested task runners: docker compose, with times, that runs turbo
_TEST_TASK = re.compile(r"^test|(?:^|[:._-])(?:tests?|specs?|e2e|unit|integration|vitest|jest)(?=$|[:._-])", re.IGNORECASE)
_HOOK_TASK = re.compile(r"^(?:pre|post)test\b")
_UNKNOWN_TASK = "?"
# What a task runner says about the tasks themselves: "2 successful" counts tasks, not tests.
_TASK_REPORT = re.compile(
    r"^(?:[ \t]*Tasks:[ \t]+\d+ successful, \d+ total|[ \t]*Cached:[ \t]+\d+ cached, \d+ total"
    r"|[ \t]*(?:NX|Lerna \(powered by Nx\))[ \t]{2,}(?![^\n]*\bfailed[ \t]*$)[^\n]*|lerna (?:info|notice|success) [^\n]*"
    r"|[ \t]*[✓✔√][ \t]+(?:nx run [^\n]*|\d+/\d+ succeeded\b[^\n]*))[ \t]*$", re.MULTILINE
)


def _count(word: str, text: str) -> int:
    match = re.search(r"(\d+)\s+" + word + r"\b", text)
    return int(match.group(1)) if match else 0


def _parse_counts(output: str, result: Dict[str, Any]) -> bool:
    """Fill ``tests_run``/``tests_passed``/``tests_failed``/``tests_skipped`` from the summary.

    Returns True when a summary was recognised (then ``tests_run`` 0 really means "no test
    ran"), False when the format is unknown (the counts stay 0). ``tests_skipped`` counts the
    tests the runner reported as skipped, pending, ignored, incomplete or todo: they ran
    nothing, so they are never counted as passed.

    ``tests_expected_failures`` counts the tests that failed as they were expected to (xfail):
    not failures, and not passed either. ``generic`` is True when no known runner printed the
    summary (a plain "N passed").

    ``tests_run`` is the total of the summary: passed, failed, skipped and expected failures.

    An output may hold several summaries of the same runner (several unittest starts, a
    wrapper script that runs one suite after another): they are added up, so a failure reported
    before a later green summary is never lost. When two runners printed a summary, only the first
    format recognised below is counted; a failure of the other is still found by ``_FAILURE_SIGNALS``.
    """
    output = strip_ansi(output) if "\x1b" in output else output
    passed = failed = run = skipped = expected = 0
    result["generic"] = False

    rans = list(_UNITTEST_RAN.finditer(output))
    if rans:  # unittest: one summary per run (several starts, a wrapper that runs several suites)
        outcomes = list(_UNITTEST_RESULT.finditer(output))
        numbers: Dict[str, int] = {}
        for index, ran in enumerate(rans):
            run += int(ran.group(1))
            end = rans[index + 1].start() if index + 1 < len(rans) else len(output)
            outcome = next((m for m in outcomes if ran.end() <= m.start() < end), None)  # its OK/FAILED line
            for key, value in re.findall(r"([A-Za-z ]+)=(\d+)", outcome.group(1) if outcome and outcome.group(1) else ""):
                key = _TRIAL_KEYS.get(key.strip(), key.strip())
                numbers[key] = numbers.get(key, 0) + int(value)
        failed = numbers.get("failures", 0) + numbers.get("errors", 0) + numbers.get("unexpected successes", 0)
        skipped = numbers.get("skipped", 0)
        expected = numbers.get("expected failures", 0)
        shown = len(_UNITTEST_OK.findall(output)) or sum(dots.count(".") for dots in _UNITTEST_DOTS.findall(output))
        passed = max(run - failed - skipped - expected, min(shown, run), 0)
        run = max(run, passed + failed + skipped + expected)
    else:
        tests_lines = [m.group(1) for m in _TESTS_LINE.finditer(output)
                       if re.search(r"\d+\s+(?:passed|failed|total|skipped|todo|expected fail)\b", m.group(1))
                       or _PEST_LINE.search(m.group(1))]
        node: Dict[str, int] = {}
        pytest_summaries: List[str] = []
        mocha: Dict[str, int] = {}
        bun: Dict[str, int] = {}
        if not tests_lines:
            for m in _NODE_TEST.finditer(output):
                node[m.group(1)] = node.get(m.group(1), 0) + int(m.group(2))
            if "tests" not in node:
                pytest_summaries = [m.group(1) for m in _PYTEST_SUMMARY.finditer(output)]  # one per session
                if not pytest_summaries:
                    for m in _MOCHA.finditer(output):  # one summary per run, added up
                        mocha[m.group(2)] = mocha.get(m.group(2), 0) + int(m.group(1))
                    if "passing" not in mocha:
                        for m in _BUN.finditer(output):
                            bun[m.group(2)] = bun.get(m.group(2), 0) + int(m.group(1))
        if tests_lines:  # jest, vitest: one summary per run, added up
            # Jest ends the line with "3 total", Vitest with "(3)", Pest with "(3 assertions)": "Tests: 3 passed"
            # is another tool's.
            result["generic"] = not all(re.search(r"\d total\b|\(\d+\)[ \t]*$", details) or _PEST_LINE.search(details)
                                        for details in tests_lines)
            for details in tests_lines:
                line_passed, line_failed = _count("passed", details), _count("failed", details)
                line_expected = _count("expected fail", details)  # vitest test.fails
                line_skipped = _count("skipped", details) + _count("todos?", details)
                pest = _PEST_LINE.search(details)
                if pest:
                    line_skipped += _count("incomplete", details) + _count("pending", details)
                    # Pest names a test after its issue: these ran and did not fail, as in the total of PHPUnit.
                    # In a run without any assertion the risky ones checked nothing.
                    line_passed += sum(_count(word, details) for word in ("deprecated", "notices?", "warnings?"))
                    risky = _count("risky", details)
                    line_passed, run = (line_passed, run + risky) if pest.group(1) == "0" else (line_passed + risky, run)
                total = re.search(r"(\d+)\s+total\b", details)
                passed, failed, expected = passed + line_passed, failed + line_failed, expected + line_expected
                skipped += line_skipped
                run += int(total.group(1)) if total else line_passed + line_failed + line_expected + line_skipped
        elif "tests" in node:  # node --test (spec and TAP reporters): one summary per run, added up
            run, passed = node["tests"], node.get("pass", 0)
            failed = node.get("fail", 0) + node.get("cancelled", 0)
            skipped = node.get("skipped", 0) + node.get("todo", 0)
        elif pytest_summaries:  # one summary line per pytest session, added up
            for details in pytest_summaries:
                passed += _count("passed", details)
                failed += _count("failed", details) + _count("errors?", details)
                skipped += _count("skipped", details)
                expected += _count("xfailed", details)
                run += _count("xpassed", details)  # ran, and was not expected to pass
            run += passed + failed + expected + skipped
        elif _PYTEST_NOTHING.search(output):
            pass  # recognised: zero tests
        elif _PLAYWRIGHT_RUN.search(output) and _PLAYWRIGHT_COUNT.search(output):
            totals: Dict[str, int] = {}
            for m in _PLAYWRIGHT_COUNT.finditer(output):
                totals[m.group(2)] = totals.get(m.group(2), 0) + int(m.group(1))
            passed = totals.get("passed", 0) + totals.get("flaky", 0)  # flaky: passed in a retry
            result["tests_flaky"] = totals.get("flaky", 0)  # shown apart: a retry must not hide them
            failed = totals.get("failed", 0) + totals.get("interrupted", 0)
            skipped = totals.get("skipped", 0) + totals.get("did not run", 0)
            run = passed + failed + skipped
        elif "passing" in mocha:
            passed, failed, skipped = mocha["passing"], mocha.get("failing", 0), mocha.get("pending", 0)
            run = passed + failed + skipped
        elif "pass" in bun and "fail" in bun:  # bun test always prints both lines
            passed, failed, skipped = bun["pass"], bun["fail"], bun.get("skip", 0) + bun.get("todo", 0)
            run = passed + failed + skipped
        elif _PHPUNIT_OK.search(output) or _PHPUNIT_TOTALS.search(output):
            # One summary per run ("OK (...)" or the totals line), added up: a red run followed
            # by a green one (composer test running two suites) is still red.
            for ok in _PHPUNIT_OK.finditer(output):
                run, passed = run + int(ok.group(1)), passed + int(ok.group(1))
            for line in _PHPUNIT_TOTALS.finditer(output):
                numbers = {key.strip().lower(): int(value) for key, value in re.findall(r"([A-Za-z ]+): (\d+)", line.group(2))}
                line_failed = numbers.get("failures", 0) + numbers.get("errors", 0)
                line_skipped = numbers.get("skipped", 0) + numbers.get("incomplete", 0)
                run, failed, skipped = run + int(line.group(1)), failed + line_failed, skipped + line_skipped
                risky = numbers.get("risky", 0) if ", Assertions: 0" in line.group(0) else 0  # they checked nothing
                passed += max(int(line.group(1)) - line_failed - line_skipped - risky, 0)
        elif _RSPEC.search(output):  # one summary per run, added up
            for rspec in _RSPEC.finditer(output):
                line_run, line_failed, line_skipped = int(rspec.group(1)), int(rspec.group(2)), int(rspec.group(3) or 0)
                run, failed, skipped = run + line_run, failed + line_failed, skipped + line_skipped
                passed += max(line_run - line_failed - line_skipped, 0)
        elif _MINITEST.search(output):  # one summary per run, added up
            for minitest in _MINITEST.finditer(output):
                line_run = int(minitest.group(1))
                line_failed, line_skipped = int(minitest.group(2)) + int(minitest.group(3)), int(minitest.group(4))
                run, failed, skipped = run + line_run, failed + line_failed, skipped + line_skipped
                passed += max(line_run - line_failed - line_skipped, 0)
        elif _CARGO.search(output):  # unit, integration and doc tests: one summary each
            for match in _CARGO.finditer(output):
                passed, failed = passed + int(match.group(1)), failed + int(match.group(2))
                skipped += int(match.group(3) or 0)
            run = passed + failed + skipped
        elif _SUREFIRE.search(output):  # one total per Maven module
            for match in _SUREFIRE.finditer(output):
                run += int(match.group(1))
                failed += int(match.group(2)) + int(match.group(3))
                skipped += int(match.group(4))
            passed = max(run - failed - skipped, 0)
        elif _DOTNET_SUMMARY.search(output):  # one summary per `dotnet test` run, added up
            for summary in _DOTNET_SUMMARY.finditer(output):
                run, failed = run + int(summary.group(1)), failed + int(summary.group(2))
                passed, skipped = passed + int(summary.group(3)), skipped + int(summary.group(4) or 0)
        elif _DOTNET_PROJECT.search(output):  # one line per test project
            for match in _DOTNET_PROJECT.finditer(output):
                failed, passed, run = failed + int(match.group(1)), passed + int(match.group(2)), run + int(match.group(4))
                skipped += int(match.group(3))
        elif (tests := _go_results(output)) and any(m["state"] != "FAIL" or _GO_RUN.search(output) for m in tests):  # without -v only the failures have a line
            for m, following in zip(tests, [*tests[1:], None]):
                if following and following["name"].startswith(m["name"] + "/"):
                    continue  # the subtests count, not their parent: it passes when all of them are skipped
                passed, failed = passed + (m["state"] == "PASS"), failed + (m["state"] == "FAIL")
                skipped += m["state"] == "SKIP"
            run = passed + failed + skipped
        elif _GRADLE_TEST.search(output):  # one line per test
            results = _GRADLE_TEST.findall(output)
            # The test-retry plugin prints a flaky test once for each attempt.
            last_pass = {name: index for index, (name, state) in enumerate(results) if state == "PASSED"}
            states = [state for index, (name, state) in enumerate(results) if state != "FAILED" or last_pass.get(name, -1) < index]
            passed, failed, skipped = (states.count(state) for state in ("PASSED", "FAILED", "SKIPPED"))
            run = len(states)
        elif (count_matches := list(_COUNT_LINE.finditer(output))):  # one summary per run, added up
            for line in count_matches:
                kinds = re.findall(r"(\d+) ([\w-]+)", line.group(1))
                line_run = sum(int(number) for number, kind in kinds if not kind.startswith("assertion"))
                line_failed = int(line.group(2)) + _count("errors?", line.group(3)) + _count("invalid", line.group(3))
                line_skipped = sum(_count(word, line.group(3)) for word in ("skipped", "skips", "pendings?", "omissions?", "not run"))
                run, failed, skipped = run + line_run, failed + line_failed, skipped + line_skipped
                passed += max(line_run - line_failed - line_skipped, 0)
        elif (line_hits := {name: list(pattern.finditer(output)) for name, pattern in _LINE_SUMMARIES.items()}) and any(line_hits.values()):
            for name, matches in line_hits.items():
                if not matches:
                    continue
                for match in matches:
                    line_run, line_failed, line_skipped, line_expected = _line_counts(match)
                    run, failed, skipped = run + line_run, failed + line_failed, skipped + line_skipped
                    expected += line_expected
                    passed += max(line_run - line_failed - line_skipped - line_expected, 0)
                if name in _LINE_NOT_RUN:
                    not_run = min(len(_LINE_NOT_RUN[name].findall(output)), passed)
                    passed, skipped = passed - not_run, skipped + not_run
            if line_hits.get("gotestsum"):
                # go test counts a test besides its subtests: it passes when all of them are skipped.
                names = [match.group(1) for match in _GOTESTSUM_SKIPPED.finditer(output)]
                parents = {name[:end] for name in names for end, char in enumerate(name) if char == "/" and " " in name[:end]}
                above = min(len(parents.difference(names)), passed)
                run, passed = run - above, passed - above
        else:
            counts = _generic_counts(output)
            if counts is None:
                return False
            passed, failed = counts
            run = passed + failed
            result["generic"] = True

    result["tests_run"], result["tests_passed"], result["tests_failed"] = run, passed, failed
    result["tests_skipped"], result["tests_expected_failures"] = skipped, expected
    return True


def _line_counts(match: "re.Match[str]") -> Tuple[int, int, int, int]:
    """(run, failed, skipped, expected failures) of one line of ``_LINE_SUMMARIES``."""
    groups, line = match.groupdict(), match.group(0)
    failed = int(groups["failed"]) if groups.get("failed") else sum(int(n) for n in _LINE_FAILED.findall(line))
    skipped = int(groups["skipped"]) if groups.get("skipped") else sum(int(n) for n in _LINE_SKIPPED.findall(line))
    if groups.get("passed"):
        return int(groups["passed"]) + failed + skipped, failed, skipped, 0
    return int(groups.get("cases") or groups["total"]), failed, skipped, _count("failed as expected", line)


def _generic_counts(output: str) -> Optional[Tuple[int, int]]:
    """(passed, failed) of the plain "N passed" and "N failed" counts of the output, added up, or
    None without any. The title of one test and a log line that goes on as a sentence ("1 failed
    login attempt recorded") hold no count; a line with both counts is always a summary."""
    totals = {"passed": 0, "failed": 0}
    in_sentences = {"passed": 0, "failed": 0}
    found: set = set()
    for line in _CUCUMBER_STEPS.sub(r"\1", output).split("\n"):
        counts = list(_GENERIC.finditer(line))
        if not counts:
            continue
        sentence = False
        if len({match.group(2) for match in counts}) == 1:
            if _TEST_TITLE.match(line):
                continue
            end = counts[-1].end()
            sentence = bool(_SENTENCE.match(line, end)) and not _NAMES_TESTS.search(line, end)
        for match in counts:
            (in_sentences if sentence else totals)[match.group(2)] += int(match.group(1))
            found.update([] if sentence else [match.group(2)])
    if "passed" in found or totals["failed"]:  # "0 failed" alone does not say that a test ran
        return totals["passed"], totals["failed"]
    if in_sentences["passed"]:  # the runner words its results that way: the failures count too
        return in_sentences["passed"], in_sentences["failed"]
    return None


def _task_streams(output: str, depth: int = 0) -> List[Tuple[str, str]]:
    """(task, output) of every script a task runner (Turborepo, Nx, Lerna, pnpm, concurrently,
    docker compose) relayed, without the names it puts before the lines; the lines of one script
    stay together. The task is "" for the lines without a name and _UNKNOWN_TASK when the name does not
    tell it: "[1]" may be the tests or the server they need."""
    lines = output.split("\n")
    stamped = sum(1 for line in lines if _TIMESTAMP.match(line))
    if stamped * 2 > sum(1 for line in lines if line.strip()):
        lines = [_TIMESTAMP.sub("", line, count=1) for line in lines]
    announced = {kind: {match.group(1) for line in lines for match in [pattern.match(line)] if match}
                 for kind, pattern in _ANNOUNCED.items()}
    announced["nx"] |= {match.group(1) for line in lines for match in [_NX_TASK.match(line)] if match}
    found: List[Tuple[str, List[Any]]] = []  # each line with its possible names
    uses: Dict[Tuple[str, str], int] = {}
    for line in lines:
        names = []
        for kind, pattern in _LINE_PREFIXES.items():
            match = pattern.match(line)
            if match and (kind not in announced or match.group(1) in announced[kind]):
                names.append((kind, match))
                uses[kind, match.group(1)] = uses.get((kind, match.group(1)), 0) + 1
        found.append((line, names))
    streams: Dict[Tuple[str, str], Tuple[str, List[str]]] = {("", ""): ("", [])}
    for line, names in found:
        # One line with a name may be a message of a tool ("app:start: ..."); a task runner repeats it.
        used = next(((kind, match) for kind, match in names if uses[kind, match.group(1)] > 1), None)
        if used is None or depth >= _MAX_PREFIXES:
            streams["", ""][1].append(line)
        else:
            kind, match = used
            task = match.group(2) or ("" if kind == "nx" else _UNKNOWN_TASK)  # Nx and Lerna relay only the task they run
            streams.setdefault((kind, match.group(1)), (task, []))[1].append(line[match.end():])
    result = []
    for key, (task, relayed) in streams.items():
        text = "\n".join(relayed)
        inner = _task_streams(text, depth + 1) if key != ("", "") else [("", text)]
        result += [(inner_task or task, inner_text) for inner_task, inner_text in inner]
    return result


@functools.lru_cache(maxsize=4)
def _read_output(output: str) -> Tuple[Tuple[str, str], ...]:
    """(role, text) of every script that printed something, without colours, names of task runners,
    echoed command lines and counts of tasks. Roles: "test"; "hook", npm's ``pretest`` and
    ``posttest``; "other", another task of a task runner (the ``build`` a Turborepo runs before
    ``test``); "unknown". Only a test shows that tests ran: "✓ 34 modules transformed" in a hook or a
    build is no test evidence."""
    streams = _task_streams(strip_ansi(output) if "\x1b" in output else output)
    lerna = "Lerna (powered by Nx)" in output

    def announced_task(line: str) -> Optional[str]:
        match = _NX_TASK.match(line) or (_LERNA_TASK.match(line) if lerna else None)
        return match.group(2) if match else None

    tasks = [task for task, _ in streams]
    tasks += [task for _, text in streams for line in text.split("\n") for task in [announced_task(line)] if task]
    has_test_task = any(_TEST_TASK.search(task) for task in tasks)

    def role(task: str) -> str:
        if task == _UNKNOWN_TASK:
            return "unknown"
        if _HOOK_TASK.match(task):
            return "hook"
        return "other" if task and has_test_task and not _TEST_TASK.search(task) else "test"

    sections: List[Tuple[str, List[str]]] = []
    for task, text in streams:
        sections.append((role(task), []))
        for line in text.split("\n"):
            stage = _NPM_LIFECYCLE.match(line)
            started = (stage.group(1) or stage.group(2)) if stage else announced_task(line)
            if started:
                sections.append((role(started), []))
            sections[-1][1].append(line)
    return tuple((name, _TASK_REPORT.sub("", _COMMAND_ECHO.sub("", "\n".join(lines)))) for name, lines in sections)


def _shows_tests(section: str, marks: bool = True) -> bool:
    """True when what one test script printed shows that tests ran (``marks`` False: by more than a check
    mark). A runner that found no test file ran none, whatever else the script printed."""
    if _NO_TEST_FILES.search(section):
        return False
    text = _CUCUMBER_STEPS.sub(r"\1", _NEXT_EXPERIMENTS.sub("", _GO_NO_TESTS.sub("", section)))
    return any(pattern.search(text) for pattern in _TEST_EVIDENCE) or (marks and _CHECK_MARK.search(text) is not None)


def has_test_evidence(output: str) -> bool:
    """True when the output of an unrecognised runner still shows that tests were executed
    (by the test script itself: npm's pretest and posttest output does not count)."""
    return any(_shows_tests(text) for role, text in _read_output(output) if role in ("test", "unknown"))


def _exit_means_no_tests(output: str, returncode: int, framework: Optional[str]) -> bool:
    """True when a runner that found no test explains this exit code, not another step of the script:
    "exiting with code 0" (``--passWithNoTests``) does not, nor does the "No tests executed!" with which
    PHPUnit exits 0 by default, unless PHPUnit is what ran."""
    for match in _NO_TEST_FILES.finditer(strip_ansi(output)):
        if "executed" in match.group(0).lower():
            if framework in ("phpunit", "pest"):
                return True
        elif (match.group("code") or str(returncode)) == str(returncode):
            return True
    return False


def generic_failure(text: str, counted: bool) -> Optional[str]:
    """The first line that reports a failed test in a format without a known summary, or None.
    With ``counted`` ("N passed" was read) the line of one failed test does not decide: a retried
    test prints one and passes in the end."""
    for line in text.split("\n"):
        if _TEST_TITLE.match(line):
            continue
        tests = _TEST_COUNT.search(line)
        if (tests and _FAILURE_COUNT.search(line, tests.end())) or any(p.search(line) for p in _GENERIC_FAILURES):
            return line.strip()
        if not counted and _FAILED_TEST_LINE.match(line) and not re.search(r"#\s*(?:todo|skip)", line, re.IGNORECASE):
            return line.strip()
    return None


def failure_signal(output: str) -> Optional[str]:
    """The first line of the output that reports a failed test (any known runner), or None."""
    return _failure_line("\n".join(text for _, text in _read_output(output)), _FAILURE_SIGNALS + _PLAIN_FAILURES)


def _failure_line(text: str, patterns: Sequence["re.Pattern[str]"]) -> Optional[str]:
    """The first line of ``text`` that one of ``patterns`` matches, or None."""
    found = [match for pattern in patterns for match in [pattern.search(text)] if match]
    if not found:
        return None
    first = min(found, key=lambda match: match.start())
    start = text.rfind("\n", 0, first.start()) + 1
    end = text.find("\n", first.start())
    return text[start:end if end != -1 else len(text)].strip()


def _only_summary_counts(section: str, runner: str) -> str:
    """``section`` without the lines that hold a count ("1 failed, 1 imported") in another shape than
    the summary of ``runner``: what the application under test logged."""
    shape = _PLAIN_SUMMARY_LINES[runner]
    return "\n".join(line for line in section.split("\n") if shape.match(line) or not _GENERIC.search(line))


_COUNT_KEYS = ("tests_run", "tests_passed", "tests_failed", "tests_skipped", "tests_expected_failures", "tests_flaky")


def _js_module(folder: Path, name: str) -> Optional[Path]:
    """The file that ``import "./name"`` loads (TypeScript sources import ``./a.js`` for ``a.ts``), or None."""
    names = [name + suffix for suffix in _JS_SUFFIXES] + [re.sub(r"js$", "ts", name)]
    return next((folder / found for found in names if (folder / found).is_file()), None)


def _js_checks(path: Path, script: bool, depth: int = 0) -> bool:
    """True when a JavaScript file checks something: by itself, or through a module of the project that it
    only loads (``import "./suite.js"``) or whose names it uses (``check()``), up to two files away. An import
    that nothing uses is no check. ``script``: a ``throw`` counts too, as in the code that a test calls; the
    one in a module that is only loaded (a setup file) does not."""
    try:
        code = _strip_js_comments(path.read_text("utf-8", errors="ignore"), path.suffix)
    except (OSError, ValueError):
        return False
    if _JS_CHECK.search(code) or (script and _JS_STOP.search(code)):
        return True

    def names_of(given: str) -> List[str]:
        return re.findall(r"[\w$]+", re.sub(r"[\w$*]+\s*(?:\bas\b|:)", "", given))

    for match in _JS_ASSERT.finditer(code):
        names = names_of(match.group(1) or match.group(2))
        if any(re.search(rf"(?<![\w$.]){re.escape(name)}\s*[.(]", code[match.end():]) for name in names):
            return True
    rest = _JS_IMPORT.sub("", code)
    for match in _JS_IMPORT.finditer(code) if depth < 2 else ():
        names = names_of(match.group(1) or match.group(3) or "")
        used = code[match.end():].lstrip().startswith("(") or any(  # require("./check")(), check()
            re.search(rf"(?<![\w$.]){re.escape(name)}(?![\w$])", rest) for name in names)
        module = _js_module(path.parent, match.group(2) or match.group(4))
        if module and (used or not names) and _js_checks(module, used, depth + 1):
            return True
    return False


def _node_files_without_tests(text: str, project_path: Path, cmd: Sequence[str]) -> int:
    """How many of the tests that ``node --test`` counted as passed are files that test nothing: Node
    reports a file that registers no test as one passed test with the name of the file. A script that
    checks something by itself (``assert.equal(...)``) or through another file is a test.

    A test may have the name of a file too: only the files that Node looks for, or that the command
    names, are read."""
    asked = {os.path.normcase(str(project_path / word)) for word in cmd[1:]}
    files = 0
    for match in _NODE_FILE_LINE.finditer(text):
        name = match.group("spec") or match.group("tap").replace("\\\\", "\\")
        path = project_path / name
        looked_for = bool(_NODE_TEST_FILE.search("/" + name.replace("\\", "/")))
        if not looked_for and os.path.normcase(str(path)) not in asked:
            continue
        # Any module may hold a "throw"; at the top of a test script it is the check.
        files += path.is_file() and not _js_checks(path, looked_for)
    return files


def _judge_output(output: str, only_runner: Optional[str], result: Dict[str, Any], project_path: Optional[Path] = None,
                  cmd: Sequence[str] = ()) -> Tuple[bool, Optional[str]]:
    """Fill the counts of ``result`` and return (some test script shows that tests ran in a format
    without counts, the line that reports a failure or None).

    Every script is read on its own (a monorepo tests each package with one). The summary of a known
    runner with passed tests answers for the script that printed it: there "1 failed, 1 imported" is
    a log line of the application, and only the shapes of ``_FAILURE_SIGNALS`` (of ``only_runner``
    alone, when the command runs nothing else) still report a failure, as in a build or a server
    that runs next to the tests. Anywhere else a line that may be a result is one.
    """
    evidence, signal = False, None
    sections = []
    for role, text in _read_output(output):
        if role == "test" and only_runner in _PLAIN_SUMMARY_LINES:
            text = _only_summary_counts(text, str(only_runner))
        counts: Dict[str, Any] = {}
        sections.append((role, text, counts, _parse_counts(text, counts)))
    # Next to the summary of a known runner, or to one that found no test, the check marks of a script without a name
    # are those of a server.
    summary = any((parsed and not counts["generic"]) or _NO_TEST_FILES.search(text)
                  for role, text, counts, parsed in sections if role in ("test", "unknown"))
    for role, text, counts, parsed in sections:
        marks = role == "test" or not summary
        known = parsed and not counts["generic"]
        if known and project_path and _NODE_TEST.search(text):
            files = min(_node_files_without_tests(text, project_path, cmd), counts["tests_passed"])
            counts["tests_passed"], counts["tests_run"] = counts["tests_passed"] - files, counts["tests_run"] - files
        if role == "unknown":
            role = "test" if known or _shows_tests(text) else "other"
        shapes = _FAILURE_SIGNALS + _PLAIN_FAILURES
        # These summaries say nothing about another tool of the same script: a failure after the last one is not hidden.
        ends = [match.end() for pattern in _LINE_SUMMARIES.values() for match in pattern.finditer(text)] if known else []
        if ends and role == "test" and not signal:
            after = text[max(ends):]
            signal = _failure_line(after, shapes) or generic_failure(after, counted=False)
        if known and counts["tests_passed"] > 0:
            shapes = _OWN_FAILURES.get(str(only_runner), _FAILURE_SIGNALS) if role == "test" else _FAILURE_SIGNALS
        elif role == "other":
            shapes = _FAILURE_SIGNALS
        signal = signal or _failure_line(text, shapes)
        if role == "test":
            for key in _COUNT_KEYS:
                result[key] += counts.get(key, 0)
            result["counts_parsed"] = result["counts_parsed"] or parsed
            evidence = evidence or (not parsed and _shows_tests(text, marks))
            if not signal and not known:
                signal = generic_failure(text, counted=parsed)
        elif role == "hook" and not signal and counts.get("tests_failed", 0) > 0:
            signal = f"{counts['tests_failed']} failed in the pretest or posttest script"
    return evidence, signal


def run_tests(cmd: List[str], cwd: Path, timeout: Optional[float] = None,
              framework: Optional[str] = None, env: Optional[Dict[str, str]] = None,
              only_runner: Optional[str] = None) -> Dict[str, Any]:
    """Run tests and return results. ``status`` is passed, failed, skipped or timeout.

    ``env`` holds extra environment variables (the ``NAME=value`` words of a declared command).
    ``only_runner`` names the runner when the command runs nothing else (see ``_judge_output``).

    ``output`` is the full combined stdout and stderr, in the order the runner wrote it;
    ``error`` is the reason of a skipped, failed or timed-out run.
    """
    limit = TIMEOUT_SECONDS if timeout is None else timeout
    result: Dict[str, Any] = {
        "status": "failed",
        "output": "",
        "error": "",
        "exit_code": None,
        "timed_out": False,
        "counts_parsed": False,
        "duration_seconds": 0.0,
        "tests_run": 0,
        "tests_passed": 0,
        "tests_failed": 0,
        "tests_skipped": 0,
        "tests_expected_failures": 0,
        "tests_flaky": 0,
    }
    started = time.monotonic()
    try:
        proc = run_external(cmd, cwd=cwd, timeout=limit, env={**RUNNER_ENV, **(env or {})}, merge_stderr=True)
    except FileNotFoundError:
        result["status"] = "skipped"
        result["error"] = f"command not found: {cmd[0]}"
        return result
    except OSError as exc:
        result["status"] = "skipped"
        result["error"] = f"could not start {cmd[0]}: {exc}"
        return result
    result["duration_seconds"] = round(time.monotonic() - started, 1)

    combined = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    result["output"] = combined
    result["exit_code"] = proc.returncode
    evidence, signal = _judge_output(combined, only_runner, result, cwd, cmd)
    if proc.timed_out:
        result["status"] = "timeout"
        result["timed_out"] = True
        result["error"] = (
            f"timed out after {limit:g}s and the process tree was killed "
            "(watch mode, a prompt, or a suite slower than the limit: see --timeout)"
        )
    elif proc.returncode == 0:
        if result["counts_parsed"] and result["tests_failed"] > 0:
            # The summary shows failed tests although the command exited 0 (a wrapper script that
            # loses the exit code): the observed failures decide.
            result["status"] = "failed"
            result["error"] = f"{result['tests_failed']} failed test(s) in the summary although the command exited 0"
        elif signal:
            # A failure the parsed summary does not count (another runner's summary, a red suite
            # before a green one): the observed failure decides.
            result["status"] = "failed"
            result["error"] = f"the output reports a failure although the command exited 0: {signal[:200]}"
        elif result["tests_passed"] > 0 or evidence:
            result["status"] = "passed"
        elif result["counts_parsed"] and result["tests_passed"] == 0 and result["tests_expected_failures"] > 0:
            # Only xfail tests ran: nothing that should work was seen working.
            result["status"] = "skipped"
            result["error"] = f"no test passed ({result['tests_expected_failures']} expected failure(s), " \
                              f"{result['tests_skipped']} skipped)"
        elif result["counts_parsed"] and result["tests_passed"] == 0 and result["tests_skipped"] > 0:
            # Every test that ran was skipped (pending, ignored, todo): nothing was verified.
            result["status"] = "skipped"
            result["error"] = f"all tests were skipped ({result['tests_skipped']} skipped, 0 passed)"
        elif result["counts_parsed"] and result["tests_run"] == 0:
            # e.g. `node --test` without test files, unittest before 3.12: nothing was verified.
            result["status"] = "skipped"
            result["error"] = "no tests found"
        elif result["counts_parsed"] and result["tests_passed"] == 0:
            result["status"] = "skipped"
            result["error"] = "no test passed"
        else:
            result["status"] = "skipped"
            # PHPUnit exits 0 with "No tests executed!", go test with "[no tests to run]"
            text = "\n".join(text for role, text in _read_output(combined) if role != "hook")
            nothing_ran = _NO_TEST_FILES.search(text) or _GO_NO_TESTS.search(text) or _DOTNET_NO_TESTS.search(text)
            result["error"] = "no tests found" if nothing_ran else \
                "all tests were skipped" if _SKIPPED_TESTS.search(text) else NO_TEST_RESULT
    elif framework in PYTHON_FRAMEWORKS and proc.returncode in NO_TESTS_EXIT_CODES and result["tests_failed"] == 0:
        result["status"] = "skipped"
        result["error"] = "no tests found"
    elif result["tests_run"] == 0 and _exit_means_no_tests(combined, proc.returncode, framework) and not failure_signal(combined):
        # vitest and jest exit 1 when they find no test file: nothing was verified.
        result["status"] = "skipped"
        result["error"] = "no tests found"
    else:
        result["status"] = "failed"
        result["error"] = f"exit code {proc.returncode}"
    return result


def _positive_seconds(value: str) -> float:
    """A finite time limit greater than 0: ``nan``, ``inf`` and overflowing values such as
    ``1e999`` (which float() turns into ``inf``) are a usage error before any process starts."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value}") from None
    if not math.isfinite(seconds):
        raise argparse.ArgumentTypeError(f"the time limit must be a finite number of seconds: {value}")
    if seconds <= 0:
        raise argparse.ArgumentTypeError("the time limit must be greater than 0")
    return seconds


def _write_log(path: Path, text: str) -> Optional[str]:
    """Write the full output; return an error message instead of raising."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        return str(exc)
    return None


def _installed_in(project_path: Path) -> bool:
    """True when this script is ``<project_path>/.redevkit/audits/test_runner.py``: the copy the kit installed there."""
    audits = Path(__file__).resolve().parent
    return (audits.name, audits.parent.name) == ("audits", ".redevkit") and os.path.samefile(audits.parent.parent, project_path)


def tree_fingerprint(project_path: Path) -> Optional[str]:
    """The ``sha256:...`` that ``code_state.py .`` prints as Tree fingerprint, for the code as it is now; None
    when the project is not the one this script is installed in, or when it cannot be computed in
    ``TREE_FINGERPRINT_SECONDS``. Never raises: the code state is not part of the verdict."""
    try:
        if not _installed_in(project_path):
            return None  # a subfolder (test_runner.py backend): the reports record the code state of the whole project
        import code_state  # the same computation, by construction
        fingerprint = code_state.compute_fingerprint(project_path, TREE_FINGERPRINT_SECONDS)[0]
        return fingerprint if fingerprint.startswith(code_state.PREFIX) else None  # "n/a (...)": code_state.py gives the reason
    except Exception:  # TimeLimit, a missing code_state.py, anything else
        return None


def _report_code_state(project_path: Path, output: Dict[str, Any]) -> None:
    """Print the Tree fingerprint line and add it to the JSON, when ``tree_fingerprint`` gives one."""
    fingerprint = tree_fingerprint(project_path)
    if fingerprint:
        print(f"Tree fingerprint: {fingerprint}")
        output["tree_fingerprint"] = fingerprint


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Run the project's test suite")
    parser.add_argument("project", nargs="?", default=".")
    parser.add_argument(
        "--cmd", metavar="COMMAND",
        help="The project's test command (any test suite) instead of detection; a {paths} word marks where "
             "--paths files go. No shell: leading NAME=value words set variables, operators are refused",
    )
    parser.add_argument("--coverage", action="store_true", help="Run with coverage when supported")
    parser.add_argument(
        "--timeout", type=_positive_seconds, default=None, metavar="SECONDS",
        help=f"Time limit of the test command (default {TIMEOUT_SECONDS}); the process tree is killed when it expires",
    )
    parser.add_argument("--log", type=Path, metavar="FILE", help="Write the full combined test output to FILE")
    parser.add_argument(
        "--paths", nargs="+", metavar="FILE",
        help="Run only these test files (relative to the project); runners that cannot take files run the whole suite",
    )
    args = parser.parse_args(argv)
    timeout = TIMEOUT_SECONDS if args.timeout is None else args.timeout

    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE
    paths: List[str] = []
    if args.paths:
        paths, invalid = resolve_paths(project_path, args.paths)
        if invalid:
            print(json.dumps({"error": "invalid --paths: " + "; ".join(invalid)}))
            return EXIT_USAGE
    if args.cmd is not None:
        try:
            parse_command(args.cmd)
        except ValueError as exc:
            print(json.dumps({"error": f"invalid --cmd: {exc}"}))
            return EXIT_USAGE
    if args.log and args.log.is_dir():  # refused before the suite runs, not after it
        print(json.dumps({"error": f"invalid --log: {args.log} is a folder"}))
        return EXIT_USAGE

    print(f"\n{'=' * 60}")
    print("[TEST RUNNER] Unified Test Execution")
    print(f"{'=' * 60}")
    print(f"Project: {project_path}")
    print(f"Coverage: {'enabled' if args.coverage else 'disabled'}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    info = declared_command(project_path, args.cmd) if args.cmd is not None else detect_test_framework(project_path)
    declared = bool(info.get("declared"))
    print(f"Command source: {'declared (--cmd)' if declared else 'detected'}")
    print(f"Type: {info['type']}")
    print(f"Framework: {info['framework']}")
    print("-" * 60)

    output: Dict[str, Any] = {
        "script": "test_runner",
        "project": str(project_path),
        "command_source": "declared" if declared else "detected",
        "type": info["type"],
        "framework": info["framework"],
    }

    other_suites = list(info.get("other_suites") or [])

    def say_not_run(suites: Sequence[str]) -> None:
        for suite in suites:  # the first stack with a test command runs, the others must not go unnoticed
            print(f"SKIPPED ({suite} suite found, but the {'declared' if declared else 'detected'} test command does not name it: "
                  "declare one command that runs every suite (--cmd), or run this one with its own --cmd)")

    # A browser suite waits for the output of the run, which shows whether it ran.
    waiting = [suite for suite in other_suites if info["cmd"] and suite.split(" ")[0] in _BROWSER_OUTPUT]
    say_not_run([suite for suite in other_suites if suite not in waiting])
    if other_suites:
        output["suites_not_run"] = other_suites

    skip_reason = None if info["cmd"] else info["skip_reason"] or "no test command"
    if info["cmd"] and os.name == "nt" and unsafe_batch_argument(info["cmd"]) == str(info["cmd"][0]):
        # The folder of the project (its node_modules/.bin, its mvnw.cmd): no argument to correct.
        skip_reason = (f"cannot run {info['cmd'][0]}: cmd.exe expands % ! \" in the path of a .cmd/.bat even "
                       "inside quotes; use a project folder without these characters")
    if skip_reason:
        say_not_run(waiting)
        print(f"SKIPPED ({skip_reason})")
        # The same keys as a run (nothing ran: no exit code, no scope, zero counts), so a reader needs no special case.
        output.update({
            "command": None, "status": "skipped", "timed_out": False, "exit_code": None, "duration_seconds": 0.0,
            "tests_run": 0, "tests_passed": 0, "tests_failed": 0, "tests_skipped": 0, "tests_flaky": 0,
            "counts_parsed": False,
            "coverage": "skipped (no test command)" if args.coverage else "not requested", "scope": None,
            "reason": skip_reason,
        })
        _report_code_state(project_path, output)
        print(json.dumps(output, indent=2))
        return EXIT_SKIPPED

    cmd = info["cmd"]
    coverage = "not requested"
    if args.coverage and info["coverage_cmd"]:
        cmd, coverage = info["coverage_cmd"], "collected"
    elif args.coverage:
        coverage = f"skipped ({info['coverage_skip_reason']})"
    scope = "full suite"
    paths_ignored: Optional[str] = None
    if declared:
        if paths and PATHS_TOKEN not in cmd:
            paths_ignored = NO_PATHS_TOKEN
            scope = f"full suite ({paths_ignored})"
        given = paths
        if paths and not paths_ignored:
            given, paths_ignored = _paths_for_the_tool(project_path, info["framework"], cmd, paths)
            scope = f"full suite ({paths_ignored})" if paths_ignored else f"paths ({len(paths)})"
        cmd = fill_paths(cmd, [] if paths_ignored else given)
    elif paths:
        blocked = info.get("paths_skip_reason")
        scoped = None if blocked else scoped_command(cmd, info["framework"], paths, project_path)
        if scoped:
            cmd, scope = scoped, f"paths ({len(paths)})"
        else:
            paths_ignored = blocked or f"{info['framework'] or 'this test command'} cannot run selected test files"
            scope = f"full suite ({paths_ignored})"
    unsafe = unsafe_batch_argument(cmd) if os.name == "nt" else None
    if unsafe is not None:
        # cmd.exe would expand it even inside quotes: a file name could change the command or its exit code.
        print(json.dumps({"error": f"cannot pass {unsafe!r} to {Path(cmd[0]).name}: cmd.exe expands % ! \" "
                                   "and line breaks even inside quotes; rename the file or declare a command "
                                   "that is not a .cmd/.bat"}))
        return EXIT_USAGE
    print(f"Scope: {scope}")
    env_words = [f"{name}={value}" for name, value in (info.get("env") or {}).items()]
    # An argument with a space is shown in quotes, so that the line can be declared as it is.
    shown = [_LABELS.get(word) or (f'"{word}"' if index and re.search(r"\s", word) and '"' not in word else word) for index, word in enumerate(cmd)]
    print(f"Running: {' '.join([*env_words, *shown])}")
    print(f"Time limit: {timeout:g}s")
    if coverage.startswith("skipped"):
        # The suite still runs: a missing coverage tool must not turn passing tests into FAIL.
        print(f"SKIPPED ({info['coverage_skip_reason']})")
    print("-" * 60)

    result = run_tests(cmd, project_path, timeout=timeout, framework=info["framework"], env=info.get("env"),
                       only_runner=info.get("only_runner"))
    lines = strip_ansi(result["output"]).rstrip("\n").split("\n") if result["output"].strip() else []
    if len(lines) > TAIL_LINES:
        print(f"... ({len(lines) - TAIL_LINES} earlier lines omitted; --log FILE keeps the full output)")
    for line in lines[-TAIL_LINES:]:
        print(line)

    log_path: Optional[Path] = args.log.resolve() if args.log else None
    log_error = _write_log(log_path, result["output"]) if log_path else None

    # A failed run may stop before it counts its files (jest --bail): only a green one can hide the others.
    # The files of a folder are not known here, so a folder among the paths leaves nothing to compare.
    counted = scope.startswith("paths") and result["status"] == "passed" and all((project_path / name).is_file() for name in paths)
    missing = _files_left_out(result["output"], len(set(paths))) if counted else 0
    if missing:
        output["paths_not_run"] = missing
    ran = _ran_after_all(waiting, info.get("browser_runs") or {}, result["output"])
    other_suites = [suite for suite in other_suites if suite not in ran]
    output.pop("suites_not_run", None)
    if other_suites:
        output["suites_not_run"] = other_suites
    say_not_run([suite for suite in waiting if suite not in ran])

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    if result["status"] == "passed":
        flaky = [f"{result['tests_flaky']} only in a retry"] if result["tests_flaky"] else []
        left_out = [f"not run: {', '.join(other_suites)}"] if other_suites else []
        if missing:
            left_out.append(f"{missing} of the {len(set(paths))} files of --paths did not run")
        print("[PASS] All tests passed" + (f" ({'; '.join([*flaky, *left_out])})" if flaky or left_out else ""))
    elif result["status"] == "skipped":
        print(f"SKIPPED ({result['error']})")
    elif result["status"] == "timeout":
        print(f"[TIMEOUT] Test command {result['error']}")
    else:
        print(f"[FAIL] Some tests failed ({result['error']})")

    if result["tests_run"] > 0 or result["tests_skipped"] > 0:
        skipped = f", {result['tests_skipped']} skipped" if result["tests_skipped"] else ""
        print(
            f"Tests: {result['tests_run']} total, {result['tests_passed']} passed, "
            f"{result['tests_failed']} failed{skipped}"
        )
    if missing:
        print(f"SKIPPED ({missing} of the {len(set(paths))} files of --paths did not run: the test command does not collect them; "
              "run them with the command of their own suite (--cmd))")
    if result["tests_flaky"]:
        print(f"FLAKY: {result['tests_flaky']} test(s) failed and passed only in a retry: not green, record them in the report")
    if log_path:
        print(f"Log: could not write {log_path}: {log_error}" if log_error else f"Log: {log_path}")

    output.update({
        "command": cmd,
        "status": result["status"],
        "timed_out": result["timed_out"],
        "exit_code": result["exit_code"],
        "duration_seconds": result["duration_seconds"],
        "tests_run": result["tests_run"],
        "tests_passed": result["tests_passed"],
        "tests_failed": result["tests_failed"],
        "tests_skipped": result["tests_skipped"],
        "tests_flaky": result["tests_flaky"],
        "counts_parsed": result["counts_parsed"],
        "coverage": coverage,
        "scope": "paths" if scope.startswith("paths") else "full suite",
    })
    if paths:
        output["paths"] = paths
    if paths_ignored:
        output["paths_ignored"] = paths_ignored
    if result["status"] != "passed":
        output["reason"] = result["error"]
    if log_path and not log_error:
        output["log"] = str(log_path)
    _report_code_state(project_path, output)  # after the run and its log: the code as the tests left it
    print("\n" + json.dumps(output, indent=2))
    return {"passed": EXIT_PASS, "skipped": EXIT_SKIPPED}.get(result["status"], EXIT_FAIL)


if __name__ == "__main__":
    raise SystemExit(main())
