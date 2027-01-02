"""Optional external tools of the audits: Semgrep and Gitleaks (security_scan.py), axe-core (playwright_runner.py).

The built-in rules always run and are the only ones that can fail an audit. A tool is a reserve: what only it
sees is reported as a warning, a finding of the built-in rules keeps its severity, and the verdict is the
same with or without the tool. Nothing is installed and nothing of the audited project is run:

* Semgrep and Gitleaks are taken from an absolute folder of PATH outside the project (the repository that
  contains the audited folder), or from the variable that names them (not from a command line option: the
  security scan may run without asking).
* Semgrep gets the files of the pattern scan one by one, never the folder: a folder obeys the
  ``.semgrepignore`` of the project and can run a program that its ``.git/config`` names. Its rules are
  ``p/default`` or ``REDEVKIT_SEMGREP_CONFIG``, never a file of the project.
* Gitleaks gets the configuration of the kit and no ignore file, so those of the project have no say.
* axe-core is JavaScript of the project: it runs only inside the page that the browser has open, only when a
  package.json of the project declares it, and last, under a watchdog outside the page.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Tuple

from audit_common import NO_CWD_LOOKUP, batch_file, run_external, unsafe_batch_argument, which_in

OFF_VARIABLE = "REDEVKIT_EXTERNAL_TOOLS"  # "off": no Semgrep, Gitleaks or axe-core
TOOL_VARIABLES = {"semgrep": "REDEVKIT_SEMGREP", "gitleaks": "REDEVKIT_GITLEAKS"}
CONFIG_VARIABLE = "REDEVKIT_SEMGREP_CONFIG"
DEFAULT_CONFIG = "p/default"
REGISTRY = ("semgrep.dev", 443)
REACH_SECONDS = 3
SEMGREP_TIMEOUT = 120  # all the commands of one audit together
GITLEAKS_TIMEOUT = 60
GITLEAKS_GRACE = 5  # Gitleaks stops by itself first, and reports what it read
GITLEAKS_MINIMUM = "8.19.1"  # `dir` of 8.19.0 fails
GITLEAKS_TIMEOUT_SINCE = (8, 29)  # the first version with --timeout
GITLEAKS_LISTS_SINCE = (8, 25)  # the first one that obeys [[allowlists]]; every version obeys [allowlist]
IGNORE_MAX_BYTES = 1024 * 1024
VERSION_TIMEOUT = 10
RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
FOUND_INSIDE = "found only inside the project"


def switched_off() -> bool:
    return os.environ.get(OFF_VARIABLE, "").strip().lower() == "off"


def _real(path: Any) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def inside(path: Any, folder: Any) -> bool:
    """True when ``path`` is ``folder`` or lies in it, links followed."""
    real, root = _real(path), _real(folder)
    if real == root or real.startswith(root.rstrip(os.sep) + os.sep):
        return True
    # A volume that ignores case (macOS): realpath keeps the spelling it was given, so ask the file system.
    parts, wanted = Path(real).parts, Path(root).parts
    head = parts[:len(wanted)]
    if [unicodedata.normalize("NFC", part).casefold() for part in head] != [unicodedata.normalize("NFC", part).casefold() for part in wanted]:
        return False
    try:
        return os.path.samefile(Path(*head), root)
    except OSError:
        return False


def project_root(folder: Path) -> Path:
    """The repository that contains ``folder`` (the nearest ``.git``, a folder or the file of a worktree),
    else ``folder``. The home folder and a drive root are never taken for it."""
    start = Path(os.path.realpath(str(folder)))
    home = _real(os.path.expanduser("~"))
    for parent in (start, *start.parents):
        if parent == parent.parent or _real(parent) == home:
            break
        if os.path.exists(parent / ".git"):
            return parent
    return start


def _path_folders() -> List[str]:
    folders = (folder.strip('"') for folder in os.environ.get("PATH", os.defpath).split(os.pathsep))
    return [folder for folder in folders if os.path.isabs(folder)]


def find_tool(name: str, project: Path) -> Tuple[Optional[str], str]:
    """(executable, ""), (None, "") when there is none, or (None, why the one that is there is not used)."""
    variable = TOOL_VARIABLES[name]
    root = project_root(project)
    named = os.environ.get(variable, "").strip()
    if named:
        if not (os.path.isabs(named) and os.path.isfile(named) and os.access(named, os.X_OK)):
            return None, f"{variable} must name an executable file by its absolute path"
        if inside(named, root):
            return None, f"{variable} names a file inside the project, which is never run"
        return named, ""
    planted = False
    for folder in _path_folders():
        found = which_in(folder, name)
        if found and not (inside(folder, root) or inside(found, root)):
            return found, ""
        planted = planted or bool(found)
    return None, FOUND_INSIDE if planted else ""


def _child_path(executable: str, project: Path) -> str:
    """PATH of a tool: its folder and the folders outside the project, so nothing it starts comes from there."""
    root = project_root(project)
    folders = [os.path.dirname(os.path.abspath(executable))] + [f for f in _path_folders() if not inside(f, root)]
    return os.pathsep.join(dict.fromkeys(folders))


@contextlib.contextmanager
def work_folder() -> Iterator[Path]:
    """A new temporary folder for one run of a tool, removed also after a timeout or an error."""
    folder = tempfile.mkdtemp(prefix="redevkit-tools-")
    try:
        yield Path(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _encodes(text: str) -> bool:
    """False for a name that no report can quote: a lone surrogate (Windows), bytes that are not UTF-8 (Linux)."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


BAD_PROJECT_NAME = "the name of the project folder is not valid Unicode"


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


class ToolRun(NamedTuple):
    """One tool in one audit. ``status``: "ran", "partial" or "skipped" (nothing was checked by it)."""

    status: str
    version: str
    findings: List[Dict[str, Any]]
    reason: str
    counts: Dict[str, Any]

    def report(self) -> Dict[str, Any]:
        report = {"status": self.status, "version": self.version, **self.counts}
        if self.reason:
            report["reason"] = self.reason
        return report


# --------------------------------------------------------------------------
# Semgrep
# --------------------------------------------------------------------------

_REGISTRY_RULES = re.compile(r"[prs]/[\w.-]+(?:[/:][\w.-]+)*")  # Semgrep reads such a name from semgrep.dev, not from a file
_SEMGREP_FLAGS = ("scan", "--metrics=off", "--disable-version-check", "--disable-nosem", "--no-rewrite-rule-ids",
                  "--json", "--config")
# What would send the run to another server or account, scan only a difference, load Python code of the
# current folder or point git at another repository.
_SEMGREP_UNSET = ("SEMGREP_APP_TOKEN", "SEMGREP_API_TOKEN", "SEMGREP_URL", "SEMGREP_APP_URL", "SEMGREP_RULES",
                  "SEMGREP_BASELINE_COMMIT", "SEMGREP_BASELINE_REF", "PYTHONPATH", "PYTHONHOME", "GIT_WORK_TREE")
_SEMGREP_LEVELS = {"CRITICAL": "high", "ERROR": "high", "HIGH": "high", "WARNING": "medium", "MEDIUM": "medium",
                   "INFO": "low", "LOW": "low"}
# The class of a finding is the one of the built-in rules when a CWE says so.
_CWE_CLASSES = {
    "89": "SQL injection risk", "564": "SQL injection risk",
    "77": "Command injection risk", "78": "Command injection risk", "88": "Command injection risk",
    "94": "Code injection risk", "95": "Code injection risk", "96": "Code injection risk",
    "79": "XSS risk", "80": "XSS risk", "83": "XSS risk", "87": "XSS risk",
    "502": "Unsafe deserialization risk", "295": "MITM risk", "297": "MITM risk",
    "346": "Cross-origin access", "942": "Cross-origin access",
}
_CWE = re.compile(r"CWE-(\d+)")


def semgrep_rules(project: Path) -> Tuple[Optional[str], str]:
    """(value of ``--config``, "") or (None, why the variable is refused). Never a file of the project."""
    named = os.environ.get(CONFIG_VARIABLE, "").strip()
    if not named:
        return DEFAULT_CONFIG, ""
    if _REGISTRY_RULES.fullmatch(named) or named.startswith("https://"):
        return named, ""
    if not (os.path.isabs(named) and os.path.exists(named)):
        return None, f"{CONFIG_VARIABLE} must be the absolute path of a rules file or a registry name such as p/default"
    if inside(named, project):
        return None, f"{CONFIG_VARIABLE} names rules inside the audited project, which are never used"
    return named, ""


def needs_registry(rules: str) -> bool:
    return _REGISTRY_RULES.fullmatch(rules) is not None


def registry_reachable() -> bool:
    """False when semgrep.dev cannot be reached directly: Semgrep would retry for about 100 s and then fail.

    With a proxy the check says nothing, so it is left to Semgrep.
    """
    from urllib.request import getproxies  # imported here: an audit without Semgrep does not pay for it

    if any(getproxies().get(scheme) for scheme in ("https", "http", "all")):
        return True
    import socket

    answered: List[bool] = []

    def connect() -> None:
        try:
            socket.create_connection(REGISTRY, timeout=REACH_SECONDS).close()
            answered.append(True)
        except OSError:
            pass

    probe = threading.Thread(target=connect, daemon=True)  # a name lookup has no time limit of its own
    probe.start()
    probe.join(REACH_SECONDS)
    return bool(answered)


def _semgrep_env(executable: str, project: Path, work: Path) -> Dict[str, str]:
    try:
        count = max(0, int(os.environ.get("GIT_CONFIG_COUNT") or 0))
    except ValueError:
        count = 0
    return {
        **NO_CWD_LOOKUP,
        "PATH": _child_path(executable, project),
        "PYTHONUTF8": "1",
        "SEMGREP_SEND_METRICS": "off",
        "SEMGREP_ENABLE_VERSION_CHECK": "0",
        "SEMGREP_SETTINGS_FILE": str(work / "settings.yml"),  # not the ones of the user, with a login
        "SEMGREP_LOG_FILE": str(work / "semgrep.log"),
        # git reads no configuration of the project, which may name programs that it runs.
        "GIT_DIR": str(work / "no-repository"),
        "GIT_CONFIG_COUNT": str(count + 1),
        f"GIT_CONFIG_KEY_{count}": "core.fsmonitor",
        f"GIT_CONFIG_VALUE_{count}": "false",
    }


def _batches(command: Sequence[str], files: Sequence[str]) -> Tuple[List[List[str]], int]:
    """The files in commands that the system can start; also how many a .cmd shim cannot receive."""
    shim = batch_file(command)
    budget = (8000 if shim else 30000) - sum(len(part) + 3 for part in command)
    batches: List[List[str]] = []
    size = refused = 0
    for name in files:
        if shim and unsafe_batch_argument([command[0], name]) == name:
            refused += 1
            continue
        if not batches or size + len(name) + 3 > budget:
            batches.append([])
            size = 0
        batches[-1].append(name)
        size += len(name) + 3
    return batches, refused


def _semgrep_finding(item: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    """A security finding of Semgrep, without its message and its lines: they may quote a secret of the code."""
    extra = item.get("extra") or {}
    metadata = extra.get("metadata") or {}
    rule = str(item.get("check_id", ""))
    if metadata.get("category") != "security" or ".secrets." in rule:  # secrets: the secret scan and Gitleaks
        return None
    severity = _SEMGREP_LEVELS.get(str(extra.get("severity", "")).upper(), "medium")
    cwe = metadata.get("cwe") or []
    numbers = [match.group(1) for match in map(_CWE.search, map(str, [cwe] if isinstance(cwe, str) else cwe)) if match]
    category = next((_CWE_CLASSES[number] for number in numbers if number in _CWE_CLASSES),
                    f"CWE-{numbers[0]}" if numbers else "Security rule")
    start = int(item["start"]["line"])
    end = int((item.get("end") or {}).get("line", start))
    return {"file": name, "line": start, "end": max(start, end), "rule_id": rule, "severity": severity,
            "category": category, "cwe": [f"CWE-{number}" for number in numbers]}


def _semgrep_exit(code: Optional[int], rules: str) -> str:
    if code == 7:
        return "the rules file is missing or invalid (exit 7)"
    downloaded = "; its rules may not have been downloaded" if code == 2 and needs_registry(rules) else ""
    return f"it failed (exit {code}{downloaded})"


def run_semgrep(executable: str, project: Path, files: Sequence[str], rules: str, work: Path) -> ToolRun:
    """Semgrep on ``files`` (paths relative to ``project``), in as many commands as the command line needs."""
    if not _encodes(str(project)):
        return ToolRun("skipped", "", [], BAD_PROJECT_NAME, {"rules": rules, "files_given": len(files), "files_scanned": 0})
    command = [executable, *_SEMGREP_FLAGS, rules, "--"]
    environment = _semgrep_env(executable, project, work)
    named = [name for name in files if _encodes(name)]  # one other name would make Semgrep fail for all
    batches, refused = _batches(command, named)
    names = {os.path.normcase(os.path.normpath(name)): name for name in files}

    def known(path: Any) -> Optional[str]:
        return names.get(os.path.normcase(os.path.normpath(str(path))))

    findings: List[Dict[str, Any]] = []
    scanned: set = set()
    broken: set = set()
    problems = [f"{refused} file name(s) that a .cmd cannot receive"] if refused else []
    if len(named) < len(files):
        problems.append(f"{len(files) - len(named)} file(s) under a name that is not valid Unicode")
    version, rule_errors = "", 0
    deadline = time.monotonic() + SEMGREP_TIMEOUT
    for batch in batches:
        remaining = deadline - time.monotonic()
        try:
            done = run_external(command + batch, cwd=project, timeout=remaining, env=environment,
                                unset=_SEMGREP_UNSET) if remaining > 0 else None
        except OSError as exc:
            problems.append(f"it could not start ({exc})")
            break
        if done is None or done.timed_out:
            problems.append(f"timed out after {SEMGREP_TIMEOUT}s")
            break
        if done.returncode != 0:
            problems.append(_semgrep_exit(done.returncode, rules))
            break
        try:
            data = _json(done.stdout)
            version = str(data.get("version", ""))
            scanned.update(filter(None, map(known, data["paths"]["scanned"])))
            for error in data.get("errors") or []:
                path = known(error.get("path", ""))
                if path:
                    broken.add(path)
                else:
                    rule_errors += 1
            for item in data.get("results") or []:
                try:
                    name = known(item.get("path", ""))
                    finding = _semgrep_finding(item, name) if name else None
                    if finding:
                        findings.append(finding)
                except (AttributeError, KeyError, TypeError, ValueError):
                    rule_errors += 1
        except (AttributeError, KeyError, TypeError, ValueError):
            problems.append("its output is not JSON of Semgrep (exit 0)")
            break

    counts = {"rules": rules, "files_given": len(files), "files_scanned": len(scanned)}
    if not scanned:
        return ToolRun("skipped", version, findings, "; ".join(problems) or "no rule for these files was loaded", counts)
    if len(scanned) < len(files):
        problems.append(f"{len(files) - len(scanned)} of {len(files)} file(s) not checked")
    if broken:
        problems.append(f"{len(broken)} file(s) not read to the end")
    if rule_errors:
        problems.append(f"{rule_errors} rule error(s)")
    return ToolRun("partial" if problems else "ran", version, findings, "; ".join(problems), counts)


# --------------------------------------------------------------------------
# Gitleaks
# --------------------------------------------------------------------------

# A key of a provider, known by its shape, is critical; a rule that reads a name or a general token is not.
_GITLEAKS_HIGH = frozenset({"generic-api-key", "jwt", "jwt-base64", "curl-auth-header", "curl-auth-user",
                            "kubernetes-secret-yaml", "nuget-config-password", "hashicorp-tf-password"})
_GITLEAKS_MEDIUM = frozenset({"gcp-api-key"})
_GITLEAKS_UNSET = ("GITLEAKS_CONFIG", "GITLEAKS_CONFIG_TOML")
# The default allowlist of Gitleaks is matched against the whole path: under such a folder it reads nothing.
_GITLEAKS_SKIPS = re.compile(r"/(?:node_modules|bower_components|vendor/(?:bundle|ruby)|(?:v?env|virtualenv)/lib(?:64)?)/")
_GITLEAKS_WARNING = re.compile(r"\b(?:WRN|ERR|FTL)\b")


def _other_folders(project: Path, files: Sequence[Path]) -> List[str]:
    """The topmost folders of the project that hold none of ``files``, relative, with "/"."""
    root = str(project)
    used = set()
    for path in files:
        relative = os.path.relpath(str(path.parent), root).replace(os.sep, "/")
        while relative not in (".", "") and relative not in used:
            used.add(relative)
            relative = os.path.dirname(relative)
    other: List[str] = []
    for folder, names, _files in os.walk(root):
        base = os.path.relpath(folder, root).replace(os.sep, "/")
        base = "" if base == "." else base + "/"
        for name in list(names):
            if base + name not in used:
                names.remove(name)
                # "\\" would end the quoted part of the expression; the other name cannot be written to the file.
                if "\\" not in name and _encodes(name):
                    other.append(base + name)
    return other


def _gitleaks_config(project: Path, files: Sequence[Path], single: bool = False) -> str:
    """The default rules of Gitleaks, without the folders the audit does not read (faster, same findings).
    ``single``: write [allowlist], for a version that ignores [[allowlists]]."""
    lines = ["[extend]", "useDefault = true", ""]
    priority = {"node_modules", ".git", ".venv", "venv", "dist", "build", "target", ".next"}
    folders = sorted(
        _other_folders(project, files),
        key=lambda f: (0 if f.rsplit("/", 1)[-1] in priority else 1, f),
    )[:1000]
    if folders:
        either = r"[/\\]"  # old versions give the paths of Windows with "\\"

        def quoted(path: str) -> str:
            return either.join(f"\\Q{part}\\E" if part else "" for part in path.split("/"))

        root = quoted(str(project).replace("\\", "/").rstrip("/"))
        names = "|".join(quoted(name) for name in folders)
        pattern = json.dumps(f"^{root}{either}(?:{names}){either}", ensure_ascii=False)  # a basic string of TOML too
        lines += ["[allowlist]" if single else "[[allowlists]]",
                  'description = "folders that the audit does not read"', f"paths = [{pattern}]", ""]
    return "\n".join(lines)


def _ignored_by_project(project: Path) -> bool:
    """Gitleaks also reads ``.gitleaksignore`` of the folder it scans, whatever ``--gitleaks-ignore-path`` says.
    An entry names a finding by its file: one with the absolute path of the project matches and hides it."""
    try:
        with open(project / ".gitleaksignore", "rb") as handle:
            data = handle.read(IGNORE_MAX_BYTES + 1)
    except OSError:
        return False
    if len(data) > IGNORE_MAX_BYTES:
        return True
    root = str(project).replace("\\", "/").rstrip("/").casefold()
    return any(root in line.replace("\\", "/").casefold()
               for line in data.decode("utf-8", errors="replace").splitlines() if not line.lstrip().startswith("#"))


def run_gitleaks(executable: str, project: Path, files: Sequence[Path], work: Path) -> ToolRun:
    """Gitleaks on the project; only what it finds in ``files``, the ones of the secret scan, is kept."""
    counts = {"rules": "default rules of Gitleaks", "files_given": len(files)}
    if _GITLEAKS_SKIPS.search(str(project).replace("\\", "/") + "/"):
        return ToolRun("skipped", "", [], "Gitleaks skips every file under the folder that holds the project", counts)
    if not _encodes(str(project)):
        return ToolRun("skipped", "", [], BAD_PROJECT_NAME, counts)
    version = ""
    try:
        nothing_ignored = work / "no-ignore-file"
        nothing_ignored.mkdir()
        environment = {**NO_CWD_LOOKUP, "PATH": _child_path(executable, project)}
        asked = run_external([executable, "version"], cwd=work, timeout=VERSION_TIMEOUT, env=environment,
                             unset=_GITLEAKS_UNSET)
        number = re.search(r"\d+(?:\.\d+)+", asked.stdout)
        version = number.group() if number else ""
        # Older versions have no time limit of their own: the one of the process covers them.
        release = tuple(map(int, version.split(".")[:2])) if number else None
        own_limit = release is not None and release >= GITLEAKS_TIMEOUT_SINCE
        config = work / "gitleaks.toml"
        single = release is not None and release < GITLEAKS_LISTS_SINCE
        config.write_text(_gitleaks_config(project, files, single), encoding="utf-8")
        report = work / "report.json"  # "-" is standard output only from some version on
        done = run_external(
            [executable, "dir", str(project), "--config", str(config), "--gitleaks-ignore-path", str(nothing_ignored),
             "--ignore-gitleaks-allow", "--redact=100", "--exit-code", "10", "--report-format", "json",
             "--report-path", str(report), "--no-banner", "--no-color", "--log-level", "warn",
             *(["--timeout", str(GITLEAKS_TIMEOUT)] if own_limit else [])],
            cwd=work, timeout=GITLEAKS_TIMEOUT + (GITLEAKS_GRACE if own_limit else 0), env=environment, unset=_GITLEAKS_UNSET)
    except OSError as exc:
        return ToolRun("skipped", version, [], f"it could not start ({exc})", counts)
    if done.timed_out:
        return ToolRun("skipped", version, [], f"timed out after {GITLEAKS_TIMEOUT}s", counts)
    cut_short = done.returncode == 1 and "partial scan" in done.stderr
    if done.returncode not in (0, 10) and not cut_short:
        reason = f"it failed (exit {done.returncode}; Gitleaks {GITLEAKS_MINIMUM} or newer is needed)"
        return ToolRun("skipped", version, [], reason, counts)

    wanted = {os.path.normcase(os.path.normpath(str(path))): path for path in files}
    findings: List[Dict[str, Any]] = []
    try:
        for item in _json(report.read_text(encoding="utf-8", errors="replace")):
            path = wanted.get(os.path.normcase(os.path.normpath(str(item["File"]))))
            if path is None:
                continue
            rule = str(item["RuleID"])
            line = int(item["StartLine"])
            findings.append({
                "file": path, "line": line, "end": max(line, int(item.get("EndLine") or line)), "rule_id": rule,
                "start_column": int(item.get("StartColumn") or 1), "end_column": int(item.get("EndColumn") or 0),
                "severity": "high" if rule in _GITLEAKS_HIGH else "medium" if rule in _GITLEAKS_MEDIUM else "critical",
            })
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        return ToolRun("skipped", version, [], f"its output is not JSON of Gitleaks (exit {done.returncode})", counts)
    problems = []
    if cut_short or any(_GITLEAKS_WARNING.search(line) and "leaks found" not in line for line in done.stderr.splitlines()):
        problems.append("the scan was cut short: Gitleaks reported an error or a warning")
    unnamed = sum(not _encodes(str(path)) for path in files)
    if unnamed:
        problems.append(f"{unnamed} file(s) under a name that is not valid Unicode not checked")
    if _ignored_by_project(project):
        problems.append(".gitleaksignore of the project has entries with an absolute path, which Gitleaks obeys")
    return ToolRun("partial" if problems else "ran", version, findings, "; ".join(problems), counts)


# --------------------------------------------------------------------------
# What the tools add to the findings, and what the report says about them
# --------------------------------------------------------------------------


def merge(findings: List[Dict[str, Any]], added: Iterable[Tuple[Dict[str, Any], int, Any]], tool: str,
          spans: Sequence[Optional[Tuple[int, int]]] = ()) -> List[Dict[str, Any]]:
    """Sorts what ``tool`` found (``added``: [(finding, its last line, identity)]) against the built-in ``findings``.

    A finding that a built-in one already reports (same file, overlapping lines and class; for a secret, shared
    characters) only adds the tool to it: its severity and its verdict stay. The others are returned as warnings,
    one for each file, overlapping lines and class, with the highest severity; two secrets stay two.

    ``identity`` of a secret: (rule, first column, last column), else None. ``spans``: for each built-in secret,
    its columns on its line, or None when it goes over several lines.
    """
    builtin: Dict[Tuple[str, int], List[int]] = {}  # (file, line) -> the built-in findings on it, in order
    for number, finding in enumerate(findings):
        builtin.setdefault((finding["file"], finding["line"]), []).append(number)
    warnings: List[Dict[str, Any]] = []
    seen: set = set()
    for new, last, identity in sorted(added, key=lambda item: (-RANK[item[0]["severity"]], item[0]["file"], item[0]["line"])):
        places = [(new["file"], line) for line in range(new["line"], last + 1)]
        twins = [number for place in places for number in builtin.get(place, ())
                 if findings[number].get("category") == new.get("category")
                 and (identity is None or _share(spans[number], identity, new["line"] == last))]
        if twins:
            twin = findings[min(twins)]
            engines = twin.setdefault("engines", ["builtin"])
            if tool not in engines:
                engines.append(tool)
            for key in ("rule_id", "cwe"):
                if key in new:
                    twin.setdefault(key, new[key])
            continue
        keys = [(place, new["category"]) for place in places] if identity is None else [(places[0], last, identity)]
        if seen.isdisjoint(keys):
            seen.update(keys)
            warnings.append({**new, "engines": [tool], "advisory": True})
    return warnings


def _share(span: Optional[Tuple[int, int]], identity: Tuple[str, int, int], one_line: bool) -> bool:
    """True when a secret of Gitleaks and a built-in one on its line are, as far as can be told, the same."""
    if span is None or not one_line or not identity[2]:
        return True
    return span[0] < identity[2] and identity[1] - 2 < span[1]  # Gitleaks counts a column further on later lines


def count_by_severity(findings: Iterable[Dict[str, Any]], levels: Sequence[str]) -> Dict[str, int]:
    counts = {"total": 0, **dict.fromkeys(levels, 0)}
    for finding in findings:
        counts["total"] += 1
        if finding["severity"] in levels:
            counts[finding["severity"]] += 1
    return counts


def warnings_line(counts: Dict[str, int], source: str, subject: str) -> str:
    """The line that keeps the warnings of the tools in sight; validation_runner.py shows it with the check."""
    levels = ", ".join(f"{number} {level}" for level, number in counts.items() if level != "total" and number)
    return f"TOOL WARNINGS (advisory): {counts['total']} {source} ({levels}); they never fail the {subject}"


def absent_note(tools: Dict[str, str]) -> str:
    """The one line about the tools that are not run: name -> why, "" for one that is not installed."""
    parts = []
    for why, text in ((FOUND_INSIDE, f"{FOUND_INSIDE}, so not run"), ("", "not installed")):
        names = [name for name, reason in tools.items() if reason == why]
        if names:
            parts.append(f"{' and '.join(names)} {text}")
    adds = "it only adds" if len(tools) == 1 else "they only add"
    return f"{'; '.join(parts)} (optional, {adds} warnings: .redevkit/audits/README.md)"


def describe(summary: Dict[str, Any]) -> str:
    """One line of the text output about the tools; "" when there is nothing to say."""
    parts = []
    for name, engine in summary.get("engines", {}).items():
        label = f"{name} {engine['version']}" if engine.get("version") else name
        if engine["status"] == "ran":
            parts.append(f"{label} ran" + (f" ({engine['rules']})" if name == "semgrep" else ""))
        else:
            parts.append(f"{label} partial" if engine["status"] == "partial" else f"{label} did not run")
    if summary.get("note"):
        parts.append(summary["note"])
    return f"External tools: {'; '.join(parts)}" if parts else ""


# --------------------------------------------------------------------------
# axe-core
# --------------------------------------------------------------------------

AXE_MAX_BYTES = 5 * 1024 * 1024
AXE_TIMEOUT_MS = 30000
AXE_WATCHDOG_SECONDS = 40  # outside the page: after it the browser is stopped
AXE_PACKAGES = ("axe-core", "@axe-core/playwright")
_DEPENDENCY_GROUPS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
MANIFEST_MAX_BYTES = 1024 * 1024
AXE_HEADER = "/*! axe v"
AXE_LEVELS = ("critical", "serious", "moderate", "minor")  # the impacts of axe-core
AXE_NOTE = ("axe-core not run: no package.json of the project declares it "
            "(optional: npm install --save-dev axe-core adds warnings of its WCAG rules)")
AXE_NOT_INSTALLED = "axe-core not run: package.json declares it and it is not installed (npm install)"
# Every text is cut in the page: a page or a build decides how long they are.
_AXE_REDUCE = (
    "report => { const cut = (value, length) => value == null ? null : String(value).slice(0, length); "
    "return { version: cut(axe.version, 40), violations: report.violations.slice(0, 200).map(v => ({ "
    "id: cut(v.id, 100), impact: cut(v.impact, 20), "
    "help: cut(v.help, 200), elements: v.nodes.length, "
    "selectors: v.nodes.slice(0, 3).map(n => cut([].concat(n.target).join(' '), 200)) })) }; }"
)


def _up_to_repository(project: Path) -> List[Path]:
    """``project`` and the folders above it, up to the root of its repository."""
    start = Path(os.path.realpath(str(project)))
    chain = [start, *start.parents]
    return chain[:chain.index(project_root(start)) + 1]


def axe_declared(project: Path) -> bool:
    """True when a package.json of the project or of a folder above it, up to the repository root (the one of a
    workspace), names axe-core or @axe-core/playwright in a dependency group. A copy that only another package
    brought into node_modules is not the project's choice."""
    for folder in _up_to_repository(project):
        try:
            with open(folder / "package.json", "rb") as handle:
                manifest = json.loads(handle.read(MANIFEST_MAX_BYTES).decode("utf-8-sig"))
            if any(name in (manifest.get(group) or {}) for group in _DEPENDENCY_GROUPS for name in AXE_PACKAGES):
                return True
        except (OSError, ValueError, AttributeError, TypeError, RecursionError):
            continue
    return False


def _axe_candidates(project: Path) -> Iterator[Path]:
    """Where axe.min.js of the project can be: its node_modules, and up to the repository root in a workspace."""
    for folder in _up_to_repository(project):
        modules = folder / "node_modules"
        yield modules / "axe-core" / "axe.min.js"
        wrapper = modules / "@axe-core" / "playwright"
        if wrapper.is_dir():
            yield wrapper / "node_modules" / "axe-core" / "axe.min.js"
            yield Path(os.path.realpath(wrapper)).parent.parent / "axe-core" / "axe.min.js"  # pnpm keeps it beside


def find_axe(project: Path) -> Tuple[Optional[str], str]:
    """(source of axe.min.js, ""), (None, "") when there is none, or (None, why the one there is not used).

    The source is only ever sent to the page; neither Python nor Node.js runs it.
    """
    for path in _axe_candidates(project):
        if not path.is_file():
            continue
        real = path.resolve()
        if real.name != "axe.min.js" or "node_modules" not in real.parts:  # a link to some other file
            return None, "axe.min.js links to a file outside node_modules"
        try:
            with open(real, "rb") as handle:
                data = handle.read(AXE_MAX_BYTES + 1)
        except OSError as exc:
            return None, f"axe.min.js could not be read ({exc.strerror})"
        if len(data) > AXE_MAX_BYTES:
            return None, f"axe.min.js is larger than {AXE_MAX_BYTES} bytes"
        source = data.decode("utf-8-sig", errors="replace")
        return (source, "") if source.startswith(AXE_HEADER) else (None, "axe.min.js is not an axe-core build")
    return None, ""


def axe_expression(source: str) -> str:
    """What the page evaluates: axe-core, one run with a time limit, and only the fields the report shows."""
    return (f"{source}\n;Promise.race([axe.run(document), new Promise((_, stop) => setTimeout(() => "
            f"stop(new Error('axe-core did not finish in {AXE_TIMEOUT_MS} ms')), {AXE_TIMEOUT_MS}))])"
            f".then({_AXE_REDUCE})")


_QUOTED_VALUE = re.compile(r"""(["'])((?:\\.|(?!\1)[^\\])*)(\1|\\?$)""")  # of a selector; a cut one has no end


def _without_values(selector: str) -> str:
    """The selector with the values of every query and fragment in it replaced: they may be tokens."""
    def mask(quoted: "re.Match[str]") -> str:
        text = quoted.group(2)
        start = re.search(r"[?#]", text)
        if not start:
            return quoted.group(0)
        parts = re.split(r"([?&#;])", text[start.start():])
        masked = "".join(part if part in ("", "?", "&", "#", ";") else
                         f"{part.partition('=')[0]}=..." if "=" in part else "..." for part in parts)
        return quoted.group(1) + text[:start.start()] + masked + quoted.group(3)

    return _QUOTED_VALUE.sub(mask, selector)


def _short(value: Any, length: int) -> Optional[str]:
    return None if value is None else str(value)[:length]


def axe_report(value: Dict[str, Any]) -> Dict[str, Any]:
    """Every result of axe-core is a warning: its impact is the severity, the most severe first."""
    warnings: List[Dict[str, Any]] = []
    for item in value["violations"]:
        elements = item.get("elements")
        warnings.append({
            "tool": "axe-core", "rule": _short(item.get("id"), 100), "severity": _short(item.get("impact"), 20),
            "help": _short(item.get("help"), 200), "elements": elements if isinstance(elements, int) else None,
            "selectors": [_without_values(str(one))[:200] for one in list(item.get("selectors") or [])[:3]],
            "advisory": True,
        })
    warnings.sort(key=lambda one: AXE_LEVELS.index(one["severity"]) if one["severity"] in AXE_LEVELS else len(AXE_LEVELS))
    return {"status": "ran", "version": _short(value.get("version"), 40), "warnings": warnings}
