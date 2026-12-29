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
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import is_requirements_file, local_bin, read_text, run_external, strip_ansi, venv_folders, which, which_in, workspace_root  # noqa: E402
from code_state import code_before, rewritten_files  # noqa: E402
from test_runner import _PACKAGE_FOLDERS, ENV_ASSIGNMENT, PACKAGE_MANAGERS, _RUN_TEXT, _SCRIPT_STARTERS, _StartedCommands, _names_folder, resolve_executable, _script_commands, _script_steps, _subfolders, packages_of, script_manager, script_tools, tool_names  # noqa: E402  (package.json scripts are read in one way)
from type_coverage import compile_tsconfigs  # noqa: E402  (the same tsc runs as the type audit)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
TIMEOUT_SECONDS = 120  # per linter
OUTPUT_CHARS = 4000  # end of a linter's output kept in the JSON
OUTPUT_LINES = 30  # last lines of a failed linter shown on the console
WARNING_LINES = 200  # last lines of a linter that passed with warnings shown on the console
WARNING_CHARS = 1000  # of each of those lines (a JSON formatter prints one line): tools that read a file cut a long line
KIT_DIRS = (".redevkit", ".claude", ".agents", ".codex")  # installed by the kit: never the project's code (mypy skips dot folders by itself)
MAX_LINTERS = 4  # npm lint or eslint, tsc, ruff, mypy: the orchestrators allow MAX_LINTERS * TIMEOUT_SECONDS


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def venv_tool(project_path: Path, name: str, own: bool = False) -> Optional[List[str]]:
    """A Python tool installed in the project's ``.venv``/``venv`` or in that of its repository (as test_runner.py
    prefers it). ``own``: only the project's, which also says that the project chose the tool."""
    for venv in [folder for folder in venv_folders(project_path) if not own or folder.parent == project_path]:
        for scripts in ("Scripts", "bin"):
            found = which_in(venv / scripts, name)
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


# The option that makes a linter rewrite the files, and the linters that only check without it.
_WRITES = re.compile(r"--(?:fix|fix-type|fix-suggestions|fix-dangerously|write|apply|apply-unsafe|unsafe|unsafe-fixes)(?:=(?!false).*)?$")
_CHECKERS = {"eslint", "eslint_d", "oxlint", "stylelint", "biome", "rome", "ruff", "xo", "standard", "semistandard", "ts-standard", "tslint",
             "next", "ng", "markdownlint", "markdownlint-cli2", "prettier", "vue-cli-service", "expo", "wp-scripts"}
_PYTHON_RUNNERS = {"poetry", "pipenv", "uv", "pdm", "hatch", "rye"}  # "poetry run ruff": its environment may be out of the project
CRLF_CHECKOUT = os.name == "nt"  # git gives CRLF to the files of a checkout there, and "--fix" did not fail for it
# A problem that ESLint prints, and one that is only that line ending.
_PROBLEM = re.compile(r"^\s*\d+:\d+\s+(error|warning)\b(.*)$", re.MULTILINE | re.IGNORECASE)  # "Error:" is of next lint
_LINE_ENDING = re.compile(r"Delete `\u240d`|Expected linebreaks to be 'LF' but found 'CRLF'")


# A warning in a line that a linter printed: the word, when it is not part of the name of an option, a rule or a
# file (--max-warnings, no-warning-comments, src/warnings.ts), the sign, "[Warning/rule]" (ESLint, unix format) or
# a count in JSON ("warningCount":2; "severity":1 alone is not one). Not what says that there is none:
# "0 warnings", "No ESLint warnings or errors", "warnings: 0", "warnings":[].
_WARNING = re.compile(r"(?<![-\w/\\.])warn(?:ing)?s?(?![-\w/\\]|\.\w)|\u26a0|\[warn(?:ing)?/|\"warningCount\"\s*:\s*[1-9]", re.IGNORECASE)
_NO_WARNING = re.compile(r"\b(?:0|no|zero|without)\s+(?:[\w-]+\s+){0,2}?warn(?:ing)?s?\b"
                         r"|\bwarn(?:ing)?s?\"?\s*[:=]\s*(?:0\b|\[\s*\])", re.IGNORECASE)
# Not the linter's: a notice of Node.js, and the command that a package manager repeats before running a script.
_NOT_THE_LINTER = re.compile(r"\(node:\d+\)|\(Use `node|\s*[>$] ")
# What the commands of the linter that main() is running printed when they passed, whole: the JSON keeps the end.
_PASSED_OUTPUT: List[str] = []


def warning_lines(text: str) -> List[str]:
    """The lines with text of what a linter that passed printed, when one of them is a warning; none when it
    printed no warning. In doubt they are warnings: the reader of the audit has no other way to see them."""
    lines = [line.rstrip() for line in strip_ansi(text).splitlines() if line.strip()]
    said = (_NO_WARNING.sub("", line) for line in lines if not _NOT_THE_LINTER.match(line))
    return lines if any(_WARNING.search(line) for line in said) else []


def _program(word: str) -> str:
    """The tool that a word names: ``eslint``, ``eslint@9``, ``@biomejs/biome``, ``node_modules/eslint/bin/eslint.js``;
    nothing for a folder with the name of a tool (``tsc -p apps/next``)."""
    word = re.sub(r"(?<=[^/\\])@[^/\\]*$", "", word)
    parts = re.split(r"[\\/]", word)
    return Path(word).stem if len(parts) == 1 or word.startswith("@") or {"node_modules", ".bin", "bin"} & set(parts) else ""


def _only_line_endings(command: Sequence[str], folder: Path, env: Dict[str, str],
                       deadline: Optional[float] = None) -> bool:
    """True when Biome accepts each file with CRLF or with LF: a checkout has the first, a file just written may have
    the second, and ``--write`` accepts both."""
    options = r"--(?:max-diagnostics|diagnostic-level)"  # given twice, Biome refuses them
    words = [word for before, word in zip(["", *command], command) if not re.match(options, word) and not re.fullmatch(options, before)]
    level = [] if "--error-on-warnings" in command else ["--diagnostic-level=error"]
    rejected = []
    for ending in ("crlf", "lf"):
        titles: set = set()
        for limit in ("none", "200"):  # Biome before 1.9 knows no "none"
            remaining = TIMEOUT_SECONDS if deadline is None else (deadline - time.monotonic())
            if remaining < 1:
                return False
            try:
                ran = run_external([*words, f"--line-ending={ending}", f"--max-diagnostics={limit}", *level], cwd=folder,
                                   timeout=min(TIMEOUT_SECONDS, remaining), merge_stderr=True, env=env)
            except OSError:
                return False
            if ran.returncode == 0:
                return True
            # "a.js format": the file and what it breaks
            titles = {line.split("\u2501")[0].strip() for line in strip_ansi(ran.stdout).splitlines() if "\u2501\u2501" in line} - {"check", "format", "ci"}
            if titles or ran.timed_out:
                break
        if limit == "200" and len(titles) > 150:  # the list may be cut
            return False
        rejected.append(titles)
    return all(rejected) and not rejected[0] & rejected[1]


# The words that may stand before the tool: "pnpm --filter web exec eslint", "poetry run ruff", "python -m ruff".
_BEFORE_TOOL = {*PACKAGE_MANAGERS, "npx", "pnpx", "bunx", "exec", "x", "dlx", "run", "node", "bun", "py", "workspaces", "foreach", "lerna", "nx", "cross-env", "cross-env-shell", "env",
                "dotenv", "env-cmd", "time", *_PYTHON_RUNNERS}


def _checker(step: Sequence[str]) -> Optional[int]:
    """The index of the linter that a command starts; None when it starts another (``knip --exclude eslint``)."""
    for index, word in enumerate(step):
        before = step[index - 1] if index else ""
        if before in ("-p", "--package", "-i", "-c", "-e"):  # npx -p eslint, dotenv -e .env
            continue
        if _program(word) in _CHECKERS:
            return index
        stem = Path(word).stem
        wraps = word.startswith("-") or before.startswith("-") or "workspace" in (word, before) or ENV_ASSIGNMENT.match(word) \
            or stem in _BEFORE_TOOL or re.fullmatch(r"python[\d.]*", stem)
        if not wraps and "--" not in step[index + 1:]:  # doppler run -- eslint .
            return None
    return None


def _checking(step: Sequence[str]) -> Tuple[Optional[List[str]], bool]:
    """``step`` without the option that rewrites files (None: the tool is not known), and whether it had one."""
    index = _checker(step)
    if index is None:
        writes = any(_WRITES.match(word) for word in step)
        return (None if writes else list(step)), writes
    tool, words = _program(step[index]), list(step[index + 1:])
    # Remove every "--fix-type" option along with its following value word.
    cleaned: List[str] = []
    skip_next = False
    for word in words:
        if skip_next:
            skip_next = False
            continue
        if word == "--fix-type":
            skip_next = True
            continue
        cleaned.append(word)
    words = cleaned
    if "--" in words and Path(step[0]).stem == "npm":  # "npm exec eslint -- .": npm keeps it for itself
        words.remove("--")
    kept = [word for word in words if not _WRITES.match(word) and (tool, word) != ("prettier", "-w")]
    writes = kept != words
    if tool == "prettier" and writes and not {"-l", "--list-different"} & set(kept):  # it refuses both together
        kept.insert(0, "--check")
        if CRLF_CHECKOUT and not any(word.startswith("--end-of-line") for word in kept):
            kept[1:1] = ["--end-of-line", "auto"]
    if tool == "ruff" and kept[:1] == ["format"] and not {"--check", "--diff"} & set(kept):  # it writes by default
        kept, writes = [*kept, "--check"], True
    if tool == "vue-cli-service" and kept[:1] == ["lint"] and "--no-fix" not in kept:  # it fixes by default
        kept, writes = [*kept, "--no-fix"], True
    return [tool, *kept], writes


def _expanded(folder: Path, word: str) -> List[str]:
    if not re.search(r"[*?]", word) or word.startswith(("-", "/")):
        return []
    try:
        return sorted(path.relative_to(folder).as_posix() for path in folder.glob(word))
    except (ValueError, NotImplementedError, OSError):
        return []


def lint_without_fixes(project_path: Path) -> Tuple[List[Tuple[List[str], Path, Dict[str, str]]], Optional[str]]:
    """The commands of a ``lint`` script that rewrites files (``eslint . --fix``, the one that NestJS and create-vue
    write), each without that option and with its folder and variables, or why they cannot run. Nothing for a script that
    only checks: an audit that changed the code would leave it different from the one that the tests ran on. No step is
    left out in silence: it runs without the option, it runs as it is, or there is a reason."""
    top = workspace_root(project_path)  # a package may start the script of another: npm run lint -w web
    started = _StartedCommands(top, packages_of(top))
    started.follow([["npm", "run", "lint"]], project_path)
    commands: List[Tuple[List[str], Path, Dict[str, str]]] = []
    quoted = {text for scripts in started.scripts() for script in scripts.values() if isinstance(script, str)
              for pair in re.findall(r"\"([^\"]*)\"|'([^']*)'", script) for text in pair}  # the shell expands none of these
    rewrites = False
    reason: Optional[str] = None
    for item in started.steps:
        words, folder, env, sure = item.step, item.folder, item.env, item.sure
        # "cross-env CI=1 eslint .": the variables of the script stay.
        end = next((index for index, word in enumerate(words) if not ENV_ASSIGNMENT.match(word) and Path(word).stem not in ("cross-env", "cross-env-shell", "env")), len(words))
        env = {**env, **dict(word.split("=", 1) for word in words[:end] if "=" in word)}
        step = words[end:]
        if not sure and any(_WRITES.match(word) for word in step):  # emulators:exec "eslint . --fix"
            rewrites, reason = True, f"the lint script rewrites files ({' '.join(step)[:80]}): declare one that only checks"
        if not sure or not step or step[0].lower() in ("true", ":", "exit"):
            continue
        if not item.scripts and _RUN_TEXT & {Path(word).stem for word in words} and any(" " in word for word in step):
            continue  # sh -c "eslint . --fix": the command in quotes is a step of its own
        if item.scripts:  # each script is a step of its own, with the arguments that it gets
            writes = any(_WRITES.match(word) for word in step if item.scripts == "some" or word not in item.passed)  # turbo run lint --fix
            rewrites = rewrites or writes
            if writes or item.scripts == "some":
                reason = f"a part of the lint script cannot be checked apart ({' '.join(step)[:80]}): declare one that only checks"
            continue
        check, writes = _checking(step)
        rewrites = rewrites or writes
        if _checker(step) is None:  # as it is, from where it was written: pnpm -r exec tsc
            folder = item.origin
            if check and os.name != "nt":  # the shell of the script expands shellcheck scripts/*.sh
                check = [part for word in check for part in (word not in quoted and _expanded(folder, word) or [word])]
        tool = resolve_executable(folder, check[0]) if check else None  # "uv run ruff": the one of the .venv
        command = [tool, *check[1:]] if check and tool else []
        runner = which(step[0]) if check and not tool and step[0] in _PYTHON_RUNNERS and "run" in step else None
        if check and runner:
            command = [runner, *step[1:_checker(step)], *check]
        if check is None:
            reason = f"the lint script rewrites files ({' '.join(step)[:80]}): declare one that only checks"
        elif not command:
            reason = reason or f"{check[0]} is not installed (run the package install first)"
        elif (command, folder, env) not in commands:
            commands.append((command, folder, env))
    return (commands, reason) if rewrites else ([], None)


# What a linter prints when "--fix" would still change something although it accepted the code: a warning.
_MAY_FIX = re.compile(r"fixable|(?<!\b0 )\bwarn(?:ing)?s?\b", re.IGNORECASE)
# The options that keep such a warning out of what is read: oxlint --quiet fixes what it does not tell.
_SAYS_LESS = re.compile(r"-[qof]$|--(?:quiet|silent|diagnostic-level|max-diagnostics|reporter|reporter-file|format|formatter|custom-formatter|"
                        r"output-file|log-?level|log-kind|log-file)(?:=|$)")


def _nothing_to_fix(linter: Dict[str, Any], runs: Sequence[Dict[str, Any]], left: float) -> bool:
    """True when the script itself would rewrite nothing: each command accepted the code as it is, and
    said all that it had to say, without a warning."""
    for (command, folder, env), run in zip(linter["commands"], runs):
        text = "\n".join(line for line in strip_ansi(run["output"]).splitlines() if not re.match(r"\(node:\d+\)|\(Use `node", line))
        quiet = _checker(command) is not None and any(_SAYS_LESS.match(word) for word in command[1:])
        if run["status"] != "passed" or run.get("line_endings") or quiet or _MAY_FIX.search(text):
            return False
        if "--end-of-line" in command:  # prettier accepted CRLF, which the script would rewrite
            at = command.index("--end-of-line")
            strict = {"name": linter["name"], "cmd": [*command[:at], *command[at + 2:]], "env": env, "timeout": max(left, 1)}
            if run_linter(strict, folder)["status"] != "passed":
                return False
    return True


def run_script(linter: Dict[str, Any], project_path: Path) -> Dict[str, Any]:
    """Run the ``lint`` script of the project. What it starts cannot always be read (a tool that formats without an
    option, a script of its own), so the files are compared: a script that changed them has not passed. When its
    commands pass without ``--fix`` and leave nothing to fix, the script itself runs too and has the last word: it knows
    its variables, its shell and its task runner better than this file."""
    top = workspace_root(project_path)  # the script of a package may start one of the workspace: cd ../.. && npm run lint
    before, stop = code_before(top), time.monotonic() + TIMEOUT_SECONDS
    result = run_linter(linter, project_path)
    runs = result.pop("runs", None)
    if runs and result["status"] == "passed":
        if _nothing_to_fix(linter, runs, stop - time.monotonic()) and stop - time.monotonic() > 1:
            real = run_linter({"name": linter["name"], "cmd": linter["cmd"], "timeout": stop - time.monotonic()}, project_path)
            if real["timed_out"]:
                result["note"] += "; there was no time to run the script itself"
            elif real["status"] == "passed":
                result["note"] += ", then the script itself ran and passed"
            else:
                result = {**real, "error": f"{real['error']}: the lint script fails, although its commands pass without --fix"}
        else:
            result["note"] += "; the script itself did not run, since it could change files"
    changed = rewritten_files(top, before) if before else []
    if before is None:
        result["note"] = "; ".join(filter(None, (result.get("note"), "whether the script changed files is not known: they cannot be listed")))
    if changed:
        names = ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
        note = f"the lint script changed {len(changed)} file(s) of the project ({names}): review them, run the tests again " \
               "and declare a script that only checks"
        result.update(status="failed", error=f"{result['error']}; {note}" if result["error"] else note, changed_files=changed)
        result.pop("note", None)
    return result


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


def uses_python_tool(project_path: Path, name: str, _cache: Optional[Dict[Path, str]] = None) -> bool:
    """True when the project configures ruff or mypy, or declares it as a requirement or a pre-commit hook.

    A tool that merely exists on this machine would judge the project by rules it never chose,
    and the verdict would change from one machine to the next.
    """
    read = (lambda p: _cache[p] if p in _cache else _cache.setdefault(p, _read(p))) if _cache is not None else _read
    configs = {"ruff": ("ruff.toml", ".ruff.toml"), "mypy": ("mypy.ini", ".mypy.ini")}[name]
    if any((project_path / config).is_file() for config in configs):
        return True
    pyproject = read(project_path / "pyproject.toml")
    if re.search(rf"^\s*\[\[?\s*tool\.{name}\s*[\].]", pyproject, re.MULTILINE):
        return True
    if name == "mypy" and re.search(r"^\[mypy[\]-]", read(project_path / "setup.cfg"), re.MULTILINE):
        return True
    hook = {"ruff": "ruff-pre-commit", "mypy": "mirrors-mypy"}[name]
    if re.search(rf"^[^#\n]*{hook}", read(project_path / ".pre-commit-config.yaml"), re.MULTILINE):
        return True
    declared = [pyproject] + [read(project_path / other) for other in
                              ("setup.cfg", "setup.py", "tox.ini", "Pipfile", "noxfile.py", "requirements.in")]
    declared += [read(path) for pattern in ("*.txt", "requirements/*.txt")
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


def _python_linter(project_path: Path, name: str, args: List[str],
                   _cache: Optional[Dict[Path, str]] = None,
                   _own_cache: Optional[Dict[str, Optional[str]]] = None) -> Dict[str, Any]:
    own = _own_cache.get(name) if (_own_cache is not None and name in _own_cache) else venv_tool(project_path, name, own=True)
    if _own_cache is not None:
        _own_cache[name] = own
    if not own and not uses_python_tool(project_path, name, _cache=_cache):
        return _linter(name, None, args, f"{name} is not configured or declared by the project")
    return _linter(name, venv_tool(project_path, name) or python_tool(name), args, f"{name} is not installed")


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
            commands, reason = ([], None) if missing else lint_without_fixes(project_path)
            missing = missing or reason
            linter = _linter("npm lint", None if missing else [str(npm)], ["run", "lint"], missing or "")
            if commands and not missing:
                linter["commands"] = commands
            result["linters"].append(linter)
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
    py_cache: Dict[Path, str] = {}
    own_cache: Dict[str, Optional[str]] = {}
    has_py_tool = False
    has_marker = any((project_path / name).exists() for name in python_markers)
    if not has_marker:
        for name in ("ruff", "mypy"):
            own_cache[name] = venv_tool(project_path, name, own=True)
            if own_cache[name] or uses_python_tool(project_path, name, _cache=py_cache):
                has_py_tool = True
                break
    if has_marker or has_py_tool:
        result["type"] = "python" if result["type"] == "unknown" else f"{result['type']}+python"
        result["linters"].append(_python_linter(project_path, "ruff", ["check", "--no-cache", "--no-fix", "--extend-exclude", ",".join(KIT_DIRS), "."], _cache=py_cache, _own_cache=own_cache))
        # An existing cache is used, none is created: the audit writes nothing in the project.
        no_cache = [] if (project_path / ".mypy_cache").is_dir() else [f"--cache-dir={os.devnull}"]
        target = [] if mypy_names_its_files(project_path) else ["."]
        result["linters"].append(_python_linter(project_path, "mypy", [*no_cache, *target], _cache=py_cache, _own_cache=own_cache))

    return result


def linters_not_run(project_path: Path, linters: Sequence[Dict[str, Any]]) -> List[str]:
    """The linters that a folder of the project chose (``ruff (backend/)``) and that no linter of the root reaches."""
    scripts = _read_json_scripts(project_path)
    commands = [command for name in ("prelint", "lint", "postlint") if name in scripts for command in _script_commands(scripts, name)]
    started = _StartedCommands(project_path, packages_of(project_path))  # "turbo run lint" runs the script of each package
    started.follow([["npm", "run", "lint"]], project_path)
    ran = {(folder, Path(word).stem) for step, folder in ((item.step, item.folder) for item in started.steps) for word in step}
    text = " ".join(word for command in commands for word in command)
    here = {linter["name"] for linter in linters if linter.get("cmd")}
    # "ruff check ." and "ruff check" in the lint script of the root read every folder.
    here |= {tool for tool in ("ruff", "mypy") for command in commands if tool in {Path(word).stem for word in command}
             and ("." in command or not any((project_path / word).exists() for word in command))}
    found: List[str] = []
    folders = _subfolders(project_path)
    for folder in [*folders, *(inner for folder in folders if folder.name in _PACKAGE_FOLDERS for inner in _subfolders(folder))]:
        rel = folder.relative_to(project_path).as_posix()
        if _names_folder(text, [rel, folder.name]):
            continue
        names = [name for name in ("ruff", "mypy") if uses_python_tool(folder, name)]
        if "tsc" in here and (folder / "tsconfig.json").is_file() and not _tsconfig_reads(project_path, rel):
            found += [f"tsc ({rel}/)"] if (folder, "tsc") not in ran else []
        if not here & {"npm lint", "eslint"} and "lint" in _read_json_scripts(folder):
            names.append("npm lint")
        found += [f"{name} ({rel}/)" for name in names if name not in here and (folder, name) not in ran]
    return found


def _tsconfig_reads(project_path: Path, rel: str) -> bool:
    """False when the ``tsconfig.json`` of the root names its files or projects, and none of them is in ``rel``."""
    text = re.sub(r'("(?:[^"\\\n]|\\.)*")|//[^\n]*|/\*.*?\*/', lambda match: match.group(1) or "", _read(project_path / "tsconfig.json"), flags=re.DOTALL)
    named = re.findall(r'"(?:include|files)"\s*:\s*\[([^\]]*)\]', text)
    values = re.findall(r'"([^"]*)"', " ".join(named)) + re.findall(r'"path"\s*:\s*"([^"]*)"', text)
    first = [re.sub(r"^(?:\./)+", "", value).split("/")[0] for value in values]
    return not named or any("*" in name or name in (rel.split("/")[0], "", ".") for name in first)


def _read_json_scripts(folder: Path) -> Dict[str, Any]:
    try:
        manifest = json.loads(_read(folder / "package.json") or "{}")
    except ValueError:
        return {}
    scripts = manifest.get("scripts") if isinstance(manifest, dict) else None
    return scripts if isinstance(scripts, dict) else {}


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
    if linter.get("commands"):
        runs = []
        stop = time.monotonic() + TIMEOUT_SECONDS  # for all of them, as the script had
        for command, folder, env in linter["commands"]:
            left = TIMEOUT_SECONDS if not runs else stop - time.monotonic()
            tools = [str(parent / "node_modules" / ".bin") for parent in (folder, *folder.parents) if (parent / "node_modules" / ".bin").is_dir()]
            path_key = next((k for k in env if k.upper() == "PATH"), "PATH")
            base_path = env.get(path_key, os.environ.get("PATH", ""))
            env = {**env, path_key: os.pathsep.join([*tools, base_path])}  # as "npm run" does
            if left > 1:
                runs.append(run_linter({"name": linter["name"], "cmd": command, "env": env, "only_checks": True, "timeout": left}, folder))
            if left <= 1 or len(runs) > 1 and runs[-1]["timed_out"]:  # a script that runs them side by side may be in time
                late = {"status": "skipped", "timed_out": False, "output": "", "error": f"the {len(linter['commands'])} commands of the lint script, one "
                        f"after the other, did not end in {TIMEOUT_SECONDS}s: declare a script that only checks"}
                runs = runs if runs[0]["timed_out"] else [*(run for run in runs if not run["timed_out"]), {**result, **late}]
                break
            if runs[-1]["status"] == "failed" and CRLF_CHECKOUT and Path(command[0]).stem == "biome" \
                    and {"check", "format"} & set(command) and "line-ending" not in " ".join(command) \
                    and not runs[-1]["timed_out"] and _only_line_endings(command, folder, env, deadline=stop):
                runs[-1].update(status="passed", error="", line_endings=True)
        note = "the lint script rewrites files: its commands only checked (without --fix)"
        if any(run.get("line_endings") for run in runs):
            note += "; the CRLF line endings of this checkout are not counted"
        worst = min(runs, key=lambda run: 0 if run["timed_out"] else ("failed", "skipped", "passed").index(run["status"]) + 1)
        return {**{name: value for name, value in worst.items() if name != "line_endings"}, "runs": runs, "output": "\n".join(run["output"] for run in runs if run["status"] != "passed")[-OUTPUT_CHARS:],
                "note": note}
    limit_seconds = linter.get("timeout", TIMEOUT_SECONDS)
    try:
        proc = run_external(linter["cmd"], cwd=cwd, timeout=limit_seconds, merge_stderr=True, env=linter.get("env"))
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
        result["error"] = f"timeout after {limit_seconds:g}s (the process tree was killed)"
        return result
    result["status"] = "passed" if proc.returncode == 0 else "failed"
    text = strip_ansi(proc.stdout or "") if CRLF_CHECKOUT and result["status"] == "failed" and linter.get("only_checks") else ""
    problems = _PROBLEM.findall(text)
    others = [kind.lower() for kind, problem in problems if not _LINE_ENDING.search(problem)]
    limit = re.search(r"--max-warnings[= ](\d+)", " ".join(linter["cmd"]))  # with an error ESLint does not say that they are too many
    if len(problems) > len(others) and "error" not in others and not (limit and len(others) > int(limit.group(1))):
        result.update(status="passed", line_endings=True)  # the script of the project passes: it rewrites them
    if result["status"] == "failed":
        result["error"] = f"exit code {proc.returncode}"
    else:  # without the line endings that are not counted
        _PASSED_OUTPUT.append("\n".join(line for line in strip_ansi(proc.stdout or "").splitlines()
                                        if not (result.get("line_endings") and _PROBLEM.match(line) and _LINE_ENDING.search(line))))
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
    missed = linters_not_run(project_path, info["linters"])
    for name in missed:
        print(f"SKIPPED ({name} is not reached from this folder: run lint_runner.py on that folder too)")
    more = {"linters_not_run": missed} if missed else {}

    if not info["linters"]:
        reason = "no linters apply to this project type"
        print(f"SKIPPED ({reason})")
        print(json.dumps({"script": "lint_runner", "project": str(project_path), "type": info["type"],
                          "checks": [], "status": "skipped", "reason": reason, **more}, indent=2))
        return EXIT_SKIPPED

    results = []
    for linter in info["linters"]:
        print(f"\nRunning: {linter['name']}...")
        del _PASSED_OUTPUT[:]
        result = (run_script if linter["name"] == "npm lint" and linter["cmd"] else run_linter)(linter, project_path)
        results.append(result)
        if result["status"] == "passed":
            print(f"  [PASS] {linter['name']}")
            if result.get("note"):
                print(f"  Note: {result['note']}")
            for note in result.get("skipped_checks", []):
                print(f"  SKIPPED ({note})")
            warned = warning_lines("\n".join(_PASSED_OUTPUT))  # it passed with warnings: they are nowhere else
            if len(warned) > WARNING_LINES:
                print(f"  ... ({len(warned) - WARNING_LINES} earlier lines omitted; run the linter itself for all of them)")
            for line in warned[-WARNING_LINES:]:
                cut = f" ... ({len(line) - WARNING_CHARS} more characters cut)" if len(line) > WARNING_CHARS else ""
                print(f"  | {line[:WARNING_CHARS]}{cut}")
        elif result["status"] == "skipped":
            print(f"  [SKIP] {linter['name']}: SKIPPED ({result['error']})")
        elif result["timed_out"]:
            print(f"  [TIMEOUT] {linter['name']}: {result['error']}")
        else:
            print(f"  [FAIL] {linter['name']}: {result['error']}")
            if result.get("note"):  # the script of the project may pass: it fixes what this run only reports
                print(f"  Note: {result['note']}")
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
                             "checks": results, "status": status, **more}, indent=2))
    return {"passed": EXIT_PASS, "skipped": EXIT_SKIPPED}.get(status, EXIT_FAIL)


if __name__ == "__main__":
    raise SystemExit(main())
