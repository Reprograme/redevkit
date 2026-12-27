#!/usr/bin/env python3
"""Shared process runner for the REDEVKIT audit orchestrators.

``checklist.py`` and ``verify_all.py`` import this module. Every audit script
lives in the same directory as this file (``.redevkit/audits/`` once
installed), so scripts are resolved with ``Path(__file__).parent``.

Exit-code contract of every audit script:

* ``0`` - PASS
* ``1`` - FAIL (findings at or above the failure threshold)
* ``2`` - usage error or missing input path
* ``3`` - SKIPPED (the audit could not run or does not apply; the script
  prints a ``SKIPPED (<reason>)`` line)

Exit-code contract of the orchestrators (``run_suite``):

* ``0`` - at least one check ran and none failed (skipped checks, required or
  not, are listed in the summary as not verified)
* ``1`` - any check failed or errored
* ``2`` - usage error (argparse, missing project directory)
* ``3`` - SKIPPED: every check was skipped, nothing was verified; the summary
  prints ``SKIPPED (<reason>)``

Time limits: every audit runs through ``audit_common.run_external`` with the
limit of its ``CheckSpec``; when it expires the audit and everything it
started are killed and the check is an ``error`` ("timed out after Ns") that
keeps the output printed so far. An audit that runs external tools has its own
shorter limits, so the limit here is always the audit's worst case plus
``TIMEOUT_MARGIN``: the audit reports its own timeout (with the evidence)
before the orchestrator has to kill it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import run_external  # noqa: E402

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_SKIPPED = 3

AUDITS_DIR = Path(__file__).resolve().parent
# An audit's own SKIPPED line: at the start of a line (indented or not), after "name: " or
# "name - " ([SKIP] lines of lint_runner.py), or as a JSON string value ("overall_status":
# "SKIPPED (...)"). A test runner's "tests/a.py::test_b SKIPPED (no db)" in the output tail of
# test_runner.py is a skipped TEST, not a skipped check, and is not copied into the notes.
SKIP_LINE = re.compile(r"(?:^[ \t]*|(?<=: )|(?<=- )|(?<=\"))SKIPPED \((?P<reason>[^\n]*)\)", re.MULTILINE)
FLAKY_LINE = re.compile(r"^FLAKY: [^\n]+$", re.MULTILINE)  # test_runner.py: a PASS with tests that needed a retry
# security_scan.py and playwright_runner.py (in its JSON): what only an external tool saw, which fails nothing.
WARNING_LINE = re.compile(r"(?:^|(?<=\"))TOOL WARNINGS \(advisory\): [^\n\"]+", re.MULTILINE)
TRAILING_JSON = re.compile(r"^\{\n(?:[ ][^\n]*\n)*\}\s*\Z", re.MULTILINE)  # json.dumps(..., indent=2) at the end
TIMEOUT_LINE = re.compile(r"^[ \t]*\[TIMEOUT\][ \t]+(?P<reason>[^\n]+)$", re.MULTILINE)

# Limits of the checks whose audit has its own time limits (see the module docstring).
TIMEOUT_MARGIN = 60
DEFAULT_CHECK_TIMEOUT = 300
TEST_CHECK_TIMEOUT = 300 + TIMEOUT_MARGIN        # test_runner.py: TIMEOUT_SECONDS (its --timeout default)
LINT_CHECK_TIMEOUT = 4 * 120 + TIMEOUT_MARGIN    # lint_runner.py: MAX_LINTERS * TIMEOUT_SECONDS
LIGHTHOUSE_CHECK_TIMEOUT = 180 + TIMEOUT_MARGIN  # lighthouse_audit.py: --timeout default
# security_scan.py: its own rules and npm audit keep the limit of any audit; Semgrep 120 s and Gitleaks 60 s
# come on top, so that a tool that only warns does not use up the time of the rules.
SECURITY_CHECK_TIMEOUT = DEFAULT_CHECK_TIMEOUT + 120 + 60 + TIMEOUT_MARGIN


def utf8_stdio() -> None:
    """Force UTF-8 on stdout/stderr when the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


@dataclass(frozen=True)
class CheckSpec:
    name: str
    script: str
    category: str
    target: str = "project"  # "project" | "url" | "none"
    required: bool = False
    args: Tuple[str, ...] = ()
    timeout: int = DEFAULT_CHECK_TIMEOUT
    excludes: bool = False  # the script walks the project: forward --exclude / --no-gitignore
    tests: bool = False  # runs the project's test suite: SKIPPED with --no-tests


@dataclass
class CheckResult:
    name: str
    category: str
    status: str  # "passed" | "failed" | "skipped" | "error"
    required: bool
    duration_seconds: float = 0.0
    command: List[str] = field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    reason: str = ""
    notes: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == "passed"


class Console:
    def __init__(self) -> None:
        enabled = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        self.bold = "\033[1m" if enabled else ""
        self.cyan = "\033[96m" if enabled else ""
        self.green = "\033[92m" if enabled else ""
        self.yellow = "\033[93m" if enabled else ""
        self.red = "\033[91m" if enabled else ""
        self.end = "\033[0m" if enabled else ""

    def header(self, text: str) -> None:
        line = "=" * 70
        print(f"\n{self.bold}{self.cyan}{line}\n{text.center(70)}\n{line}{self.end}\n")

    def passed(self, text: str) -> None:
        print(f"{self.green}[PASS] {text}{self.end}")

    def skipped(self, text: str) -> None:
        print(f"{self.yellow}[SKIP] {text}{self.end}")

    def failed(self, text: str) -> None:
        print(f"{self.red}[FAIL] {text}{self.end}")

    def info(self, text: str) -> None:
        print(text)


CONSOLE = Console()


def valid_url(value: str) -> str:
    """``--url`` must be a usable http(s) URL: a bad one is a usage error (exit 2) of the
    orchestrator, not a failure of each runtime check."""
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise argparse.ArgumentTypeError("URL must start with http:// or https://")
    if any(char in value for char in '"\r\n\t '):
        raise argparse.ArgumentTypeError("URL must not contain quotes or white space (percent-encode them; on Windows a URL with % or ! cannot reach the Lighthouse CLI, which is then SKIPPED)")
    return value


def build_parser(description: str) -> argparse.ArgumentParser:
    """Single CLI definition shared by checklist.py and verify_all.py (P4)."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("project", nargs="?", default=".", help="Project path to validate")
    parser.add_argument("--url", type=valid_url, help="Running application URL for Lighthouse and Playwright")
    parser.add_argument(
        "--no-runtime",
        action="store_true",
        help="Skip every URL-based runtime check (Lighthouse, Playwright)",
    )
    parser.add_argument(
        "--no-tests",
        action="store_true",
        help="Do not run the project's test suite (its check is reported as SKIPPED); "
             "use it when the suite already ran for this code",
    )
    parser.add_argument("--stop-on-fail", action="store_true", help="Stop after the first failed check (the rest is reported as SKIPPED)")
    parser.add_argument("--report", type=Path, help="Write a machine-readable JSON report")
    parser.add_argument(
        "--exclude", action="append", default=[], metavar="PATTERN",
        help="Exclude paths matching this .gitignore-style pattern (relative to the project root) "
             "in every audit that scans files; repeatable",
    )
    parser.add_argument(
        "--no-gitignore", action="store_true",
        help="Audits that scan files do not read the project's .gitignore files",
    )
    return parser


NO_TESTS_REASON = "test suite not run (--no-tests); its evidence comes from a separate run"
NOT_RUN_REASON = "not run: --stop-on-fail stopped the suite at an earlier failure"


def select_specs(specs: Iterable[CheckSpec], no_runtime: bool) -> List[CheckSpec]:
    """Drop URL-based checks when ``--no-runtime`` is set."""
    return [spec for spec in specs if not (no_runtime and spec.target == "url")]


def _command_for(spec: CheckSpec, script: Path, project: Path, url: Optional[str],
                 exclude: Sequence[str] = (), no_gitignore: bool = False) -> Optional[List[str]]:
    command = [sys.executable, str(script)]
    if spec.target == "project":
        command.append(str(project))
    elif spec.target == "url":
        if not url:
            return None
        command.append(url)
    command.extend(spec.args)
    if spec.excludes:
        command.extend(f"--exclude={pattern}" for pattern in exclude)
        if no_gitignore:
            command.append("--no-gitignore")
    return command


def _skip_notes(stdout: str) -> List[str]:
    notes: List[str] = []
    for match in SKIP_LINE.finditer(stdout or ""):
        note = f"SKIPPED ({match.group('reason')})"
        if note not in notes:
            notes.append(note)
    return notes


def _child_env() -> Dict[str, str]:
    """Variables added to the environment run_external gives every audit script."""
    return {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def run_check(spec: CheckSpec, audits_dir: Path, project: Path, url: Optional[str],
              exclude: Sequence[str] = (), no_gitignore: bool = False, no_tests: bool = False) -> CheckResult:
    if no_tests and spec.tests:
        CONSOLE.skipped(f"{spec.name}: SKIPPED ({NO_TESTS_REASON})")
        return CheckResult(spec.name, spec.category, "skipped", spec.required, reason=NO_TESTS_REASON)
    script = audits_dir / spec.script
    if not script.is_file():
        reason = f"script not found: {script.name}"
        CONSOLE.skipped(f"{spec.name}: SKIPPED ({reason})")
        return CheckResult(spec.name, spec.category, "skipped", spec.required, reason=reason)

    command = _command_for(spec, script, project, url, exclude, no_gitignore)
    if command is None:
        reason = "URL not provided"
        CONSOLE.skipped(f"{spec.name}: SKIPPED ({reason})")
        return CheckResult(spec.name, spec.category, "skipped", spec.required, reason=reason)

    started = datetime.now(timezone.utc)
    CONSOLE.info(f"[RUN]  {spec.name} (time limit {spec.timeout}s)")
    try:
        proc = run_external(command, cwd=project, timeout=spec.timeout, env=_child_env())
    except OSError as exc:
        duration = (datetime.now(timezone.utc) - started).total_seconds()
        result = CheckResult(spec.name, spec.category, "error", spec.required, duration, command, reason=str(exc))
        CONSOLE.failed(f"{spec.name}: {exc}")
        return result

    duration = (datetime.now(timezone.utc) - started).total_seconds()
    stdout = proc.stdout or ""
    if proc.timed_out:
        # The audit and everything it started were killed; what it printed so far is kept.
        result = CheckResult(
            spec.name, spec.category, "error", spec.required, duration, command,
            stdout, proc.stderr or "", f"timed out after {spec.timeout}s",
        )
        CONSOLE.failed(f"{spec.name}: {result.reason}")
        _print_failure_output(result)
        return result
    notes = _skip_notes(stdout)
    if proc.returncode == EXIT_PASS:
        status, reason = "passed", ""
    elif proc.returncode == EXIT_SKIPPED:
        status = "skipped"
        reason = notes[-1][len("SKIPPED ("):-1] if notes else "audit reported SKIPPED"
        notes = notes[:-1]  # the last line is the verdict; the ones before it say why ("eslint is not installed")
    else:
        status, reason = "failed", f"exit code {proc.returncode}"
        timeout_line = TIMEOUT_LINE.search(stdout)
        if timeout_line:  # the audit hit its own time limit (test_runner.py, lint_runner.py)
            reason += f"; {timeout_line.group('reason').strip()}"
    notes += [line for line in FLAKY_LINE.findall(stdout) + WARNING_LINE.findall(stdout) if line not in notes]
    result = CheckResult(
        spec.name, spec.category, status, spec.required, duration,
        command, stdout, proc.stderr or "", reason=reason, notes=notes,
    )
    if status == "passed":
        CONSOLE.passed(f"{spec.name} ({duration:.1f}s)")
        for note in notes:
            CONSOLE.info(f"       {note}")
    elif status == "skipped":
        CONSOLE.skipped(f"{spec.name}: SKIPPED ({reason})")
        for note in notes:
            CONSOLE.info(f"       {note}")
    else:
        CONSOLE.failed(f"{spec.name} ({duration:.1f}s, exit {proc.returncode})")
        _print_failure_output(result)
    return result


def _print_failure_output(result: CheckResult, limit: int = 1600) -> None:
    # The JSON object some audits print after their text repeats it (lint_runner.py: the linter's output,
    # escaped) and would take the place of the evidence. --report keeps the whole output.
    shown = TRAILING_JSON.sub("", result.stdout)
    combined = "\n".join(part.strip() for part in (shown if shown.strip() else result.stdout, result.stderr) if part.strip())
    if combined:
        print(combined[-limit:])


def execute_suite(
    specs: Sequence[CheckSpec],
    audits_dir: Path,
    project: Path,
    url: Optional[str],
    stop_on_fail: bool = False,
    exclude: Sequence[str] = (),
    no_gitignore: bool = False,
    no_tests: bool = False,
) -> List[CheckResult]:
    results: List[CheckResult] = []
    current_category = ""
    for position, spec in enumerate(specs, start=1):
        if spec.category != current_category:
            current_category = spec.category
            CONSOLE.header(current_category)
        result = run_check(spec, audits_dir, project, url, exclude, no_gitignore, no_tests)
        results.append(result)
        if stop_on_fail and result.status in {"failed", "error"}:
            results.extend(CheckResult(rest.name, rest.category, "skipped", rest.required, reason=NOT_RUN_REASON)
                           for rest in specs[position:])
            break
    return results


def suite_success(results: Iterable[CheckResult]) -> bool:
    """True when no check failed or errored (skipped checks do not fail a suite)."""
    return all(result.status not in {"failed", "error"} for result in results)


def suite_exit_code(results: Sequence[CheckResult]) -> int:
    """1 on any failure, 3 when nothing ran (all skipped or no checks), else 0."""
    if not suite_success(results):
        return EXIT_FAIL
    if not any(result.status == "passed" for result in results):
        return EXIT_SKIPPED
    return EXIT_PASS


def suite_status(results: Sequence[CheckResult]) -> str:
    return {EXIT_PASS: "passed", EXIT_FAIL: "failed", EXIT_SKIPPED: "skipped"}[suite_exit_code(results)]


def print_summary(title: str, results: List[CheckResult], started: datetime) -> int:
    """Print the summary and return the suite exit code (see ``suite_exit_code``)."""
    CONSOLE.header(title)
    counts = {status: sum(r.status == status for r in results) for status in ("passed", "failed", "error", "skipped")}
    duration = (datetime.now(timezone.utc) - started).total_seconds()
    print(f"Duration: {duration:.1f}s")
    print(
        f"Checks: {len(results)} | Passed: {counts['passed']} | Failed: {counts['failed']} "
        f"| Errors: {counts['error']} | Skipped: {counts['skipped']}"
    )
    for result in results:
        if result.status == "skipped":
            flag = " (required)" if result.required else ""
            print(f"[SKIPPED]{flag} {result.category} / {result.name} - SKIPPED ({result.reason})")
            for note in result.notes:
                print(f"         {note}")
            continue
        marker = {"passed": "PASS", "failed": "FAIL", "error": "ERROR"}[result.status]
        detail = f" - {result.reason}" if result.reason else ""
        print(f"[{marker}] {result.category} / {result.name}{detail}")
        for note in result.notes:
            print(f"         {note}")
    required_skipped = [r.name for r in results if r.status == "skipped" and r.required]
    if required_skipped:
        CONSOLE.skipped(f"Required check(s) SKIPPED (not verified): {', '.join(required_skipped)}")
    code = suite_exit_code(results)
    if code == EXIT_FAIL:
        CONSOLE.failed("Validation found blocking failures")
    elif code == EXIT_SKIPPED:
        CONSOLE.skipped(f"SKIPPED (all {len(results)} check(s) skipped; nothing was verified)")
    elif counts["skipped"]:
        CONSOLE.passed(f"No blocking failures; {counts['skipped']} check(s) SKIPPED (not verified)")
    else:
        CONSOLE.passed("Validation completed successfully")
    return code


def write_report(path: Path, project: Path, audits_dir: Path, results: List[CheckResult], started: datetime) -> None:
    payload = {
        "project": str(project),
        "audits_dir": str(audits_dir),
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "status": suite_status(results),
        "exit_code": suite_exit_code(results),
        "success": suite_exit_code(results) == EXIT_PASS,
        "results": [asdict(result) for result in results],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def report_path_problem(path: Path) -> Optional[str]:
    """Why ``--report`` cannot be a file, known before the suite runs, or None."""
    if os.path.isdir(path):
        return f"--report must be a file, not a directory: {path}"
    parent = next((folder for folder in path.parents if os.path.exists(folder)), None)
    if parent is not None and not os.path.isdir(parent):
        return f"--report is inside a file, not a directory: {parent}"
    return None


def run_suite(title: str, summary_title: str, description: str, suite: Sequence[CheckSpec],
              argv: Optional[Sequence[str]] = None) -> int:
    """Entry point shared by checklist.py and verify_all.py."""
    utf8_stdio()
    parser = build_parser(description)
    args = parser.parse_args(argv)

    project = Path(args.project).resolve()
    if not project.is_dir():
        parser.error(f"Project directory does not exist: {project}")
    report = args.report.resolve() if args.report else None
    problem = report_path_problem(report) if report else None
    if problem:
        parser.error(problem)

    specs = select_specs(suite, args.no_runtime)
    started = datetime.now(timezone.utc)
    CONSOLE.header(title)
    print(f"Project: {project}\nAudits: {AUDITS_DIR}\nURL: {args.url or 'not provided'}")
    if args.no_runtime:
        print("Runtime checks: disabled (--no-runtime)")
    if args.no_tests:
        print("Test suite: not run (--no-tests)")
    if args.exclude or args.no_gitignore:
        flags = [f"--exclude={pattern}" for pattern in args.exclude] + (["--no-gitignore"] if args.no_gitignore else [])
        print(f"Exclusions forwarded to file-scanning audits: {' '.join(flags)}")

    results = execute_suite(
        specs, AUDITS_DIR, project, args.url, args.stop_on_fail,
        exclude=args.exclude, no_gitignore=args.no_gitignore, no_tests=args.no_tests,
    )
    code = print_summary(summary_title, results, started)
    if report:
        try:
            write_report(report, project, AUDITS_DIR, results, started)
            print(f"Report: {report}")
        except OSError as exc:  # the exit code is the verdict of the suite, not of the report file
            print(f"[WARN] Report not written: {exc}")
    return code
