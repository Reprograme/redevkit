#!/usr/bin/env python3
"""Offline dependency hygiene analyzer for common package ecosystems.

Manifests are found with one directory walk under the shared exclusion policy
(``audit_common.PathFilter``; node_modules is never entered). A package.json
without dependencies, a pyproject.toml or setup.cfg that only configures tools,
or a go.mod without ``require`` needs no lock file, and a workspace package
(npm, Cargo, uv, ...) is covered by a lock file in any parent directory inside
the project. Manifests and lock files come from the table of ``audit_common``,
shared with ``security_scan.py``. With no manifest the audit is SKIPPED.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    DEPENDENCY_ECOSYSTEMS, DEPENDENCY_MANIFESTS, NODE_DEPENDENCY_SECTIONS, PathFilter, add_exclusion_arguments,
    is_requirements_file, lock_files, path_filter_from_args, read_text, requirement_lines, unlocked_manifest,
)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
SEVERITY = {"none": 99, "low": 1, "medium": 2, "high": 3, "critical": 4}
MAX_LISTED = 20  # findings in the summary output
JS_LOCK_FILES = next(eco.locks for eco in DEPENDENCY_ECOSYSTEMS if eco.key == "node")
# "" is npm's own spelling of "*"; "x" and ">=0" accept every version too.
_OPEN_VERSION = re.compile(r"(?:|latest|next|[*x](?:\.[*x]){0,2}|>=?\s*0(?:\.(?:0|[*x])){0,2})")
_REMOTE_PREFIXES = ("http://", "https://", "git://", "git+http://", "git+https://", "git+ssh://", "ssh://", "git@")
_GIT_URL = re.compile(r"(?:git[+:@]|ssh:|https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org)/[^/#]+/[^/#]+/?(?:#|$))"
                      r"|\.git(?:#|$)")
_GIT_SHORTHAND = re.compile(r"(?:(?:github|gitlab|bitbucket|gist):\S+|[a-z0-9][\w-]*/[\w.-]+(?:#\S*)?)")  # owner/repo is GitHub
_COMMIT_REF = re.compile(r"#[0-9a-f]{7,64}$")
# A version-control URL of pip: git+https://host/a/b.git@<ref>#egg=b. Only a commit cannot change (a revision number in Subversion);
# neither can an archive, except the one of a branch.
_VCS_REQUIREMENT = re.compile(r"(?:^|@|\s)\s*(?P<vcs>git|hg|svn|bzr)\+[\w+.-]+:(?://[^/\s]*)?(?P<path>[^\s#;]*)", re.IGNORECASE)
_VCS_COMMIT = re.compile(r"@(?:[0-9a-f]{7,64})$", re.IGNORECASE)
_BRANCH_ARCHIVE = re.compile(r"/archive/(?:refs/heads/|(?:HEAD|main|master|develop|trunk)(?:/|\.(?:zip|tar)))")
_EDITABLE = re.compile(r"^[ \t]*(?:-e|--editable)(?:[ \t]+|=)[\"']?((?:git|hg|svn|bzr)\+[^\s\"']+)", re.MULTILINE | re.IGNORECASE)
_REQUIREMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\s*(?:\[[^]]*\])?\s*(?=$|[(<>=!~])")


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def iter_manifests(root: Path, path_filter: Optional[PathFilter] = None):
    path_filter = path_filter if path_filter is not None else PathFilter(root)
    for path in path_filter.walk(root):
        if path.name in DEPENDENCY_MANIFESTS or is_requirements_file(path):
            yield path


def _without_credentials(detail: str) -> str:
    """The report goes to files and chats: git+https://oauth2:<token>@host loses its user and password ("git" alone is no secret)."""
    detail = re.sub(r"(?<=://)(?!git@)[^/\s]+@", "<redacted>@", detail)
    return re.sub(r"([?&][\w-]*(?:token|key|password|secret|sig|signature)=)[^&\s#]+", r"\1<redacted>", detail, flags=re.IGNORECASE)


def add(findings: list[dict[str, Any]], severity: str, issue: str, path: Path, detail: str) -> None:
    detail = _without_credentials(detail)
    findings.append({"severity": severity, "issue": issue, "file": path.as_posix(), "detail": detail})


def _package_name(path: Path) -> Optional[str]:
    try:
        data = json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return None
    return str(data["name"]) if isinstance(data, dict) and data.get("name") else None


def _version_issue(spec: str, peer: bool) -> Optional[tuple[str, str]]:
    """(severity, issue) of a package.json version specifier, or None when it is acceptable."""
    normalized = spec.strip().lower()
    if normalized.startswith("npm:"):  # alias: npm:<name>@<version>, judged by its version
        name, _, version = normalized[4:].rpartition("@")
        normalized = version if name else "latest"
    if _OPEN_VERSION.fullmatch(normalized):
        # npm recommends peer ranges as broad as possible: the consumer's own dependency picks the version.
        return None if peer else ("high", "Unbounded dependency version")
    if normalized.startswith(_REMOTE_PREFIXES):
        if _GIT_URL.search(normalized) and _COMMIT_REF.search(normalized):
            return None  # a commit cannot change
        return "high", "Dependency fetched from mutable remote"
    if _GIT_SHORTHAND.fullmatch(normalized) and not _COMMIT_REF.search(normalized):
        return "medium", "Git dependency is not pinned to a commit"
    return None


def analyze_package_json(path: Path, root: Path, findings: list[dict[str, Any]],
                         local_packages: Any = frozenset(),
                         preloaded: Any = None) -> dict[str, Any]:
    """``local_packages``: names of the project's own packages; ``"@acme/ui": "*"`` links a workspace."""
    if preloaded is not None:
        if isinstance(preloaded, Exception):
            add(findings, "high", "Invalid package.json", path.relative_to(root), str(preloaded))
            return {"file": path.relative_to(root).as_posix(), "dependencies": 0}
        data = preloaded
    else:
        try:
            data = json.loads(path.read_text("utf-8-sig"))  # npm accepts a UTF-8 BOM
        except (OSError, ValueError) as exc:  # ValueError: invalid JSON or invalid UTF-8
            add(findings, "high", "Invalid package.json", path.relative_to(root), str(exc))
            return {"file": path.relative_to(root).as_posix(), "dependencies": 0}
    if not isinstance(data, dict):
        add(findings, "high", "Invalid package.json", path.relative_to(root), "top-level value is not an object")
        return {"file": path.relative_to(root).as_posix(), "dependencies": 0}

    deps: set[str] = set()
    reported: set[tuple[str, str]] = set()
    for section in NODE_DEPENDENCY_SECTIONS:  # one by one: the same name may be in two sections
        values = data.get(section)
        if not isinstance(values, dict):
            continue
        deps.update(values)
        for name, value in values.items():
            spec = str(value)
            issue = _version_issue(spec, section == "peerDependencies")
            if issue is None or (name, spec) in reported:
                continue
            if name in local_packages and issue[1].startswith("Unbounded"):
                continue
            reported.add((name, spec))
            shown = spec if spec.strip() else '""'
            add(findings, issue[0], issue[1], path.relative_to(root), f"{name}: {shown}")

    locks = lock_files(path.parent, root, JS_LOCK_FILES)
    if deps and not locks:  # a manifest without dependencies has nothing to lock
        add(findings, "high", "Missing JavaScript lock file", path.relative_to(root), "Add and commit one package-manager lock file.")
    elif len(locks) > 1:
        add(findings, "medium", "Multiple JavaScript lock files", path.relative_to(root), ", ".join(locks))
    return {"file": path.relative_to(root).as_posix(), "dependencies": len(deps), "lock_files": locks}


def analyze_requirements(path: Path, root: Path, findings: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        text = read_text(path)
        requirements = requirement_lines(text) + _EDITABLE.findall(text)  # -e git+https://...: an option that names a dependency
    except OSError as exc:
        add(findings, "high", "Unreadable requirements file", path.relative_to(root), str(exc))
        return {"file": path.relative_to(root).as_posix(), "dependencies": 0}
    unpinned = [line for line in requirements if not _exactly_pinned(line)]
    for spec in unpinned:
        add(findings, "medium", "Python dependency is not exactly pinned", path.relative_to(root), spec)
    return {"file": path.relative_to(root).as_posix(), "dependencies": len(requirements), "unpinned": len(unpinned)}


def _exactly_pinned(requirement: str) -> bool:
    """True for ``name==1.2`` (a ``==`` in the environment marker is no pin), a local path and a URL that cannot change."""
    text = requirement.split(";", 1)[0]
    remote = _VCS_REQUIREMENT.search(text)
    if remote:
        revision = r"@\d+$" if remote.group("vcs").lower() in ("svn", "bzr") else _VCS_COMMIT
        return re.search(revision, remote.group("path")) is not None
    if _BRANCH_ARCHIVE.search(text):
        return False
    name = _REQUIREMENT.match(text)
    if not name:
        return True  # name @ https://.../package.whl, ./package.whl
    versions = text[name.end():].strip().strip("()").split(",")
    return any(re.fullmatch(r"\s*={2,3}\s*[^\s*]+\s*", version) for version in versions)


def analyze(root: Path, path_filter: Optional[PathFilter] = None) -> dict[str, Any]:
    root = root.resolve()
    path_filter = path_filter if path_filter is not None else PathFilter(root)
    findings: list[dict[str, Any]] = []
    manifests: list[dict[str, Any]] = []
    named = list(iter_manifests(root, path_filter))
    packages = [p for p in named if p.name == "package.json"]
    parsed_packages: dict[Path, Any] = {}
    local_packages: set[Optional[str]] = set()
    for path in packages:
        try:
            data = json.loads(path.read_text("utf-8-sig"))
        except (OSError, ValueError) as exc:
            parsed_packages[path] = exc
            local_packages.add(None)
        else:
            parsed_packages[path] = data
            local_packages.add(str(data["name"]) if isinstance(data, dict) and data.get("name") else None)
    for path in packages:
        manifests.append(analyze_package_json(path, root, findings, local_packages, preloaded=parsed_packages[path]))
    for path in (p for p in named if is_requirements_file(p)):
        manifests.append(analyze_requirements(path, root, findings))

    # Lightweight presence checks for other ecosystems, one finding per folder and ecosystem.
    other_manifests = sum(p.name in DEPENDENCY_MANIFESTS for p in named) - len(packages)
    for ecosystem in DEPENDENCY_ECOSYSTEMS:
        if ecosystem.key == "node":
            continue
        for folder in sorted({p.parent for p in named if p.name in ecosystem.manifests}):
            manifest = unlocked_manifest(folder, ecosystem, root)  # a workspace member uses the root lock file
            if manifest:
                # the project folder is the one security_scan.py judges, with the same severity
                add(findings, "high" if folder == root else "medium", f"No recognized {ecosystem.label} lock/resolution file", (folder / manifest).relative_to(root),
                    f"Expected one of: {', '.join(ecosystem.locks)}")

    counts = {severity: sum(f["severity"] == severity for f in findings) for severity in ("critical", "high", "medium", "low")}
    return {
        "project": str(root),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "manifests": manifests,
        "manifest_count": len(manifests) + other_manifests,
        "findings": findings,
        "summary": {"total": len(findings), **counts},
    }


def should_fail(report: dict[str, Any], threshold: str) -> bool:
    if threshold == "none":
        return False
    rank = SEVERITY[threshold]
    return any(report["summary"].get(level, 0) and value >= rank for level, value in SEVERITY.items() if level != "none")


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Analyze dependency pinning and lock-file hygiene without network access")
    parser.add_argument("project", nargs="?", default=".")
    parser.add_argument("--output", choices=["json", "summary"], default="summary")
    parser.add_argument("--fail-on", choices=list(SEVERITY), default="high")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    root = Path(args.project).resolve()
    if not root.is_dir():
        parser.error(f"Project directory does not exist: {root}")
    report = analyze(root, path_filter_from_args(root, args))
    if not report["manifest_count"]:
        reason = "no dependency manifest found"
        if args.output == "json":  # one JSON object; its "verdict" is the SKIPPED line
            report.update({"status": "skipped", "reason": reason, "verdict": f"SKIPPED ({reason})"})
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(f"Dependency Analysis: {root}")
            print(f"SKIPPED ({reason})")
        return EXIT_SKIPPED
    if args.output == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        s = report["summary"]
        print(f"Dependency Analysis: {root}")
        print(f"Findings: {s['total']} (critical={s['critical']}, high={s['high']}, medium={s['medium']}, low={s['low']})")
        ordered = sorted(report["findings"], key=lambda finding: -SEVERITY[finding["severity"]])  # the reason of a FAIL first
        for finding in ordered[:MAX_LISTED]:
            print(f"[{finding['severity'].upper()}] {finding['file']}: {finding['issue']} - {finding['detail']}")
        if len(ordered) > MAX_LISTED:
            print(f"... and {len(ordered) - MAX_LISTED} more (--output json lists them all)")
        if not report["findings"]:
            print("[PASS] No dependency hygiene issues detected.")
    return EXIT_FAIL if should_fail(report, args.fail_on) else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
