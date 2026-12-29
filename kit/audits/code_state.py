#!/usr/bin/env python3
"""Code state - a content fingerprint of the project's working tree.

Usage:
    python code_state.py [project] [--json] [--expect FINGERPRINT]

The test and verify commands record the output in their report; the verify and
deploy commands recompute it and compare. Two code states are the same when
their ``Tree fingerprint`` is equal.

The fingerprint is a SHA-256 over the sorted list of ``<file sha256>  <path>``
lines, so it changes whenever a file is added, removed, renamed or edited,
tracked by git or not. It never depends on the shell or on the commit history: a
commit changes it only when it adds files that did not count while untracked (a new
file under ``vendor/``, ``build/`` or ``dist/``: see below).
Two fingerprints are comparable only when both were computed the same way (the
``Files hashed`` line names it: ``git ls-files`` or ``directory walk``), because
the two lists differ: a tracked ``.vscode/settings.json`` is in the first only.

* git repository: every tracked file, plus every untracked file that git does
  not ignore and that is not dependency, build or report output (the shared
  defaults of ``audit_common``). A submodule (a gitlink, mode 160000) counts
  with the files of its checkout, by the same rule and under its path, so a
  local edit inside it and a checkout of another revision change the
  fingerprint; a submodule that is not checked out counts with the commit the
  index records for it.
  A nested repository that is not a submodule (an untracked folder with its
  own ``.git``, such as a clone that was never added) counts the same way, with
  the files git lists in it (tracked plus untracked, not ignored), under its
  path;
* no git: every file the shared defaults and the project's ``.gitignore``
  files do not exclude. The same walk is used when the project lies inside
  another repository that ignores the project folder (a project kept under an
  ignored ``temp/`` of some other checkout), or when git lists no file at all
  for a project that is not the repository root: git would hash nothing, and
  an edit would leave the fingerprint unchanged.

The executable bit counts too. A file whose git index mode is ``100755`` (for
an untracked file or without git: a file with an execute bit, on a POSIX file
system only; Windows has none) is hashed as ``<file sha256>+x  <path>``, so
``git update-index --chmod=+x`` changes the fingerprint, and so does ``chmod +x`` (of
a tracked file: once it is staged). Any
other file keeps the plain line: the fingerprint of a project without
executable files does not change with this rule.

A folder whose files cannot be listed (a nested repository that git cannot
read, a folder the walk cannot open) or a file that exists and cannot be read
(locked, no permission) is never left out in silence: the fingerprint is then
``n/a (code state unavailable: ...)``, naming the folder or the file, and
``--expect`` prints ``Compare: DIFFERENT`` (exit 1), because nothing can be
compared.

Never part of the fingerprint: ``.redevkit/``, ``specs/`` and the agent folders
(``.claude/``, ``.agents/``, ``.codex/``) at the project root, because reports
and memory are written after a run and must not make the code look changed.
When the file system of the project folder ignores case (Windows by default;
probed by ``ignores_case``) these names match in any case: ``SPECs/``
there is the ``specs/`` folder the kit writes to. On a case-sensitive file
system ``Specs/`` is another folder, and it is code.

Read-only: it runs ``git rev-parse``, ``git branch``, ``git status``,
``git ls-files`` and ``git check-ignore`` and reads files; it writes nothing, not
even the refreshed ``.git/index`` that ``git status`` saves by default
(``GIT_OPTIONAL_LOCKS=0``).

Exit codes: 0 computed (with ``--expect``: same fingerprint), 1 with
``--expect``: different fingerprint, 2 usage error.
"""
from __future__ import annotations

import argparse
import contextvars
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_common import PathFilter, git_env, which  # noqa: E402

EXIT_SAME, EXIT_DIFFERENT, EXIT_USAGE = 0, 1, 2
GIT_TIMEOUT = 60
CHUNK = 1024 * 1024
PREFIX = "sha256:"
STATUS_FAILED = "n/a (git status failed)"  # an error or the time limit: never reported as "clean"
# Root-level folders that hold reports, memory and agent files, never project code.
RESERVED_ROOT_DIRS: Tuple[str, ...] = (".redevkit", "specs", ".claude", ".agents", ".codex", ".git")
MAX_CHANGED_LISTED = 50
POSIX_MODES = os.name != "nt"  # Windows file systems have no execute bit
EXECUTABLE_MARK = "+x"  # appended to the file hash: a 64-digit hex hash cannot end with it


class UnlistedFolder(Exception):
    """A project folder whose files cannot be listed: the code state is unavailable."""


class UnreadableFile(Exception):
    """A project file that exists and cannot be read: the code state is unavailable."""


class TimeLimit(Exception):
    """``compute_fingerprint`` was given a time limit and the project needs more: there is no answer."""


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


_CURRENT_GIT_EXE: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("redevkit_git_exe", default=None)
# time.monotonic() at which compute_fingerprint(seconds=...) gives up; None: no limit (code_state.py itself).
_DEADLINE: contextvars.ContextVar[Optional[float]] = contextvars.ContextVar("redevkit_fingerprint_deadline", default=None)


def _in_time() -> None:
    deadline = _DEADLINE.get()
    if deadline is not None and time.monotonic() > deadline:
        raise TimeLimit()


def _git_timeout() -> float:
    """The limit of one git call: ``GIT_TIMEOUT``, or what is left of the time limit. Raises ``TimeLimit`` when none is."""
    _in_time()
    deadline = _DEADLINE.get()
    return GIT_TIMEOUT if deadline is None else min(GIT_TIMEOUT, max(0.05, deadline - time.monotonic()))


def _git(project: Path, *args: str) -> Optional[bytes]:
    """Output of a read-only git command, or None when git is missing or the command fails."""
    git = _CURRENT_GIT_EXE.get()
    if git is None:
        git = which("git")
    if not git:
        return None
    try:
        proc = subprocess.run(
            [git, "-c", "core.quotepath=off", "-c", "core.fsmonitor=false", *args],
            cwd=str(project),
            env=git_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_git_timeout(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        _in_time()  # a git that the time limit stopped did not fail: no other way of listing may take its place
        return None
    return proc.stdout if proc.returncode == 0 else None


def _probe_git(project: Path, git_exe: Optional[str]) -> Tuple[bool, bool, bool]:
    """Return ``(in_git, is_repo_root, refused_dubious_ownership)`` in a single git call."""
    if not git_exe:
        return False, False, False
    try:
        proc = subprocess.run(
            [git_exe, "-c", "core.quotepath=off", "-c", "core.fsmonitor=false",
             "rev-parse", "--is-inside-work-tree", "--show-toplevel"],
            cwd=str(project),
            env={**git_env(), "LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_git_timeout(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        _in_time()
        return False, False, False
    if proc.returncode != 0:
        return False, False, b"dubious ownership" in proc.stderr
    lines = proc.stdout.decode("utf-8", errors="replace").splitlines()
    in_git = bool(lines) and lines[0].strip() == "true"
    top = lines[1].strip() if len(lines) > 1 else ""
    try:
        is_root = bool(top) and os.path.samefile(top, str(project))
    except OSError:
        is_root = False
    return in_git, is_root, False


def _text(value: Optional[bytes]) -> str:
    return (value or b"").decode("utf-8", errors="replace").strip()


def ignores_case(project: Path) -> bool:
    """True when the file system of the project folder ignores case (Windows by default).

    Probed on the project itself, not assumed from the OS (a Windows folder can be
    case-sensitive, a Linux volume can ignore case): a root entry whose name with the case
    swapped names the same file. A root without a cased entry holds no reserved folder.
    """
    try:
        names = os.listdir(str(project))
    except OSError:
        return False
    for name in names:
        swapped = name.swapcase()
        if swapped == name or swapped.swapcase() != name:
            continue  # no letter to swap, or a swap that changes the length
        # lstat, not samefile: a broken symlink cannot be followed, yet its name still answers.
        try:
            entry = os.lstat(str(project / name))
        except OSError:
            continue  # gone since the listing: probe the next entry
        try:
            return os.path.samestat(entry, os.lstat(str(project / swapped)))
        except OSError:
            return False  # the swapped name does not exist: case-sensitive
    return False


def _reserved(rel: str, ignore_case: bool = False) -> bool:
    """True for a path inside a reserved root folder (in any case when the volume ignores case)."""
    first = rel.split("/", 1)[0]
    return (first.lower() if ignore_case else first) in RESERVED_ROOT_DIRS


def _split_z(value: bytes) -> List[str]:
    return [item.decode("utf-8", errors="surrogateescape") for item in value.split(b"\0") if item]


def _index_entries(project: Path) -> Optional[Dict[str, Tuple[str, str]]]:
    """Every index entry: path -> (mode, object id), or None when git fails. Modes: ``100644``, ``100755``
    (executable), ``120000`` (symlink), ``160000`` (submodule, whose object id is the recorded commit)."""
    raw = _git(project, "ls-files", "-z", "--stage")
    if raw is None:
        return None
    entries: Dict[str, Tuple[str, str]] = {}
    for item in _split_z(raw):
        meta, _, rel = item.partition("\t")
        fields = meta.split()
        if len(fields) == 3:
            entries[rel] = (fields[0], fields[1])
    return entries


def _gitlinks(project: Path) -> Dict[str, str]:
    """Submodule entries of the index (mode 160000): path -> recorded commit."""
    return {rel: oid for rel, (mode, oid) in (_index_entries(project) or {}).items() if mode == "160000"}


def _posix_executable(path: Path) -> bool:
    """True for a regular file with an execute bit, on a file system that has one (POSIX)."""
    if not POSIX_MODES:
        return False
    try:
        mode = os.lstat(str(path)).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and bool(mode & 0o111)


def _add_nested(project: Path, rel: str, files: Set[str], gitlinks: Optional[Dict[str, str]],
                executables: Optional[Set[str]], seen: Optional[Set[str]] = None) -> bool:
    """Add the files of the repository checked out at ``rel`` (a submodule or a nested
    repository) under its path; False when git cannot list them."""
    nested = project / rel
    real = os.path.realpath(str(nested))
    if seen is not None and real in seen:
        return True
    inner_links: Dict[str, str] = {}
    inner_executables: Set[str] = set()
    inner = git_files(nested, gitlinks=inner_links, top=False, executables=inner_executables, seen=seen)
    if inner is None:
        return False
    files.update(f"{rel}/{path}" for path in inner)
    if gitlinks is not None:
        gitlinks.update({f"{rel}/{path}": commit for path, commit in inner_links.items()})
    if executables is not None:
        executables.update(f"{rel}/{path}" for path in inner_executables)
    return True


def git_files(project: Path, ignore_case: bool = False, gitlinks: Optional[Dict[str, str]] = None,
              top: bool = True, executables: Optional[Set[str]] = None,
              seen: Optional[Set[str]] = None) -> Optional[List[str]]:
    """Tracked files plus untracked, not ignored, not generated files; None outside git.

    A checked-out submodule contributes its own files (the same rule, recursively) under its
    path. A submodule that is not checked out stays one entry, and ``gitlinks`` (when given)
    receives its recorded commit for ``tree_fingerprint``. An untracked folder with its own
    ``.git`` (a nested repository that is not a submodule; git lists it as one ``lib/``
    entry) contributes its files the same way. An untracked folder whose files git cannot
    list raises ``UnlistedFolder``: it is never dropped in silence. ``executables`` (when
    given) receives the executable files: index mode ``100755`` for a tracked file, the
    execute bit (POSIX only) for an untracked one. The reserved root folders apply only to
    the project itself (``top``), never inside a submodule or a nested repository.
    """
    token = _CURRENT_GIT_EXE.set(_CURRENT_GIT_EXE.get() or which("git")) if top else None
    try:
        index = _index_entries(project)
        untracked = _git(project, "ls-files", "-z", "--others", "--exclude-standard")
        if index is None or untracked is None:
            return None
        visited = set() if seen is None else set(seen)
        visited.add(os.path.realpath(str(project)))
        generated = PathFilter(project, gitignore=False, config=False)
        files: Set[str] = set()
        for rel, (mode, oid) in index.items():
            if top and _reserved(rel, ignore_case):
                continue
            if mode == "160000":
                checked_out = (project / rel / ".git").exists()
                if checked_out:
                    if _add_nested(project, rel, files, gitlinks, executables, seen=visited):
                        continue
                    # Its recorded commit would hide the edits made inside it: never in silence.
                    raise UnlistedFolder(f"{rel}/ (git fails in this submodule)")
                if gitlinks is not None:
                    gitlinks[rel] = oid
            elif mode == "100755" and executables is not None:
                executables.add(rel)
            files.add(rel)
        for rel in _split_z(untracked):
            folder = rel.endswith("/")
            rel = rel.rstrip("/")
            if (top and _reserved(rel, ignore_case)) or generated.excluded_rel(rel, folder):
                continue
            if folder:
                if (project / rel / ".git").exists() and _add_nested(project, rel, files, gitlinks, executables, seen=visited):
                    continue
                raise UnlistedFolder(f"{rel}/ (git fails in this nested repository)")
            if executables is not None and _posix_executable(project / rel):
                executables.add(rel)
            files.add(rel)
        return sorted(files)
    finally:
        if token is not None:
            _CURRENT_GIT_EXE.reset(token)


def walked_files(project: Path, ignore_case: bool = False, executables: Optional[Set[str]] = None) -> List[str]:
    """Every file the shared defaults and the .gitignore files do not exclude (no git).

    ``executables`` (when given) receives the files with an execute bit (POSIX only). A
    folder that cannot be opened raises ``UnlistedFolder``.
    """
    # The walk replaces a git that lists nothing of the project: the rules above it would hide every file again.
    path_filter = PathFilter(project, config=False)
    path_filter._outer_rules = []
    errors: List[OSError] = []
    files = []
    for path in path_filter.walk(onerror=errors.append):
        _in_time()
        rel = path_filter.relative(path)
        if rel and not _reserved(rel, ignore_case):
            files.append(rel)
            if executables is not None and _posix_executable(path):
                executables.add(rel)
    for error in errors:
        rel = path_filter.relative(error.filename) if error.filename else None
        if rel is None or not _reserved(rel, ignore_case):
            raise UnlistedFolder(f"{rel if rel is not None else error.filename}/ ({error.strerror or error})")
    return sorted(files)


def _file_digest(path: Path) -> Optional[str]:
    """SHA-256 of a file's bytes (of the link target for a symlink); None when there is no file there.

    A file that exists and cannot be read (locked, no permission) raises ``OSError``.
    """
    try:
        mode = os.lstat(str(path)).st_mode
        if stat.S_ISLNK(mode):
            return hashlib.sha256(b"link:" + os.readlink(str(path)).encode("utf-8", "surrogateescape")).hexdigest()
        if not stat.S_ISREG(mode):
            return None  # a folder, a socket, ...
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b""):
                digest.update(chunk)
                _in_time()
        return digest.hexdigest()
    except (FileNotFoundError, NotADirectoryError):
        return None  # deleted from the working tree


def tree_fingerprint(project: Path, files: Sequence[str], gitlinks: Optional[Dict[str, str]] = None,
                     executables: Optional[Set[str]] = None) -> Tuple[str, int]:
    """(fingerprint, number of files hashed) for the given relative posix paths.

    A path in ``gitlinks`` (a submodule that is not checked out) is hashed by its recorded
    commit. A path in ``executables`` gets ``+x`` after its hash; the line of any other path
    is the same as before the executable bit counted.
    """
    total = hashlib.sha256()
    count = 0
    for rel in files:
        _in_time()
        if gitlinks and rel in gitlinks:
            digest: Optional[str] = hashlib.sha256(b"gitlink:" + gitlinks[rel].encode("ascii", "replace")).hexdigest()
        else:
            try:
                digest = _file_digest(project / rel)
            except OSError as exc:  # left out, its edits would never change the fingerprint
                raise UnreadableFile(f"{rel} ({exc.strerror or exc})") from exc
        if digest is None:
            continue
        if executables and rel in executables:
            digest += EXECUTABLE_MARK
        total.update(f"{digest}  {rel}\n".encode("utf-8", "surrogateescape"))
        count += 1
    return PREFIX + total.hexdigest(), count


def _changed(project: Path, ignore_case: bool = False) -> Optional[List[str]]:
    magic = "exclude,icase" if ignore_case else "exclude"  # the same matching as _reserved
    excludes = [f":({magic}){name}" for name in RESERVED_ROOT_DIRS if name != ".git"]
    # --untracked-files: a user's status.showUntrackedFiles=no would report a new file as "clean".
    status = _git(project, "status", "--porcelain", "--untracked-files=normal", "--", ".", *excludes)
    if status is None:
        return None
    return [line for line in status.decode("utf-8", errors="replace").splitlines() if line.strip()]


def _repository_root(project: Path) -> bool:
    """True when ``project`` is the top folder of its git working tree."""
    top = _text(_git(project, "rev-parse", "--show-toplevel"))
    try:
        return bool(top) and os.path.samefile(top, str(project))
    except OSError:
        return False


def ignored_by_enclosing_repo(project: Path, is_repo_root: Optional[bool] = None) -> bool:
    """True when ``project`` sits inside another repository's working tree that ignores it."""
    if is_repo_root is True or (is_repo_root is None and _repository_root(project)):
        return False
    return _git(project, "check-ignore", "-q", "--", ".") is not None  # exit 0: ignored


def _git_refuses(project: Path) -> bool:
    """True when git finds a repository and refuses to read it because another user owns it."""
    git = which("git")
    if not git:
        return False
    try:
        proc = subprocess.run([git, "rev-parse", "--is-inside-work-tree"], cwd=str(project), env={**git_env(), "LC_ALL": "C"},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=GIT_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode != 0 and b"dubious ownership" in proc.stderr


# What a linter writes for itself and not into the code: its cache, its log and its report.
_LINTER_OUTPUT = re.compile(r"(?:^|/)\.[^/]*cache$|\.(?:tsbuildinfo|log|sarif)$|report[^/]*\.(?:json|xml|html|txt)$", re.IGNORECASE)
UNREADABLE = "unreadable"


def _digest_or_mark(path: Path) -> Optional[str]:
    try:
        return _file_digest(path)
    except OSError:  # a database that another program holds open
        return UNREADABLE


def _edited(project: Path) -> Optional[List[str]]:
    """The tracked files whose content is not the one of the git index (``git diff`` reads the line endings as git
    converts them); None outside git."""
    listed = None if ignored_by_enclosing_repo(project) else _git(
        project, "diff", "--name-only", "--no-ext-diff", "--relative", "-z")
    return None if listed is None else _split_z(listed)


def code_before(project: Path) -> Optional[Dict[str, Any]]:
    """What ``rewritten_files`` needs to know before a command that may edit the code: the SHA-256 of the files that
    git does not keep as they are (it knows the others, so a large project costs no more), or of every file without
    git. None when the files cannot be listed."""
    token = _CURRENT_GIT_EXE.set(_CURRENT_GIT_EXE.get() or which("git"))
    try:
        try:
            edited = _edited(project)
            ignore_case = ignores_case(project)
            if edited is None:
                untracked = walked_files(project, ignore_case)
                index: Dict[str, Tuple[str, str]] = {}
            else:
                untracked_raw = _git(project, "ls-files", "-z", "--others", "--exclude-standard")
                index_opt = _index_entries(project)
                if untracked_raw is None or index_opt is None:
                    return None
                index = index_opt
                generated = PathFilter(project, gitignore=False, config=False)
                untracked = [rel for rel in _split_z(untracked_raw)
                             if not generated.excluded_rel(rel, rel.endswith("/"))]
            # A tracked file is code whatever its name: templates/report.html.
            files = [*(edited or []), *(rel for rel in untracked if not _LINTER_OUTPUT.search(rel))]
        except (UnlistedFolder, OSError):
            return None
        # A submodule, or a repository inside this one: git names only its folder.
        inside = [*(rel for rel, (mode, _) in index.items() if mode == "160000"), *(rel.rstrip("/") for rel in untracked if rel.endswith("/"))]
        nested = {rel: code_before(project / rel) for rel in inside if (project / rel / ".git").exists() and not _reserved(rel, ignore_case)}
        if None in nested.values():
            return None
        return {"index": index, "nested": nested,
                "files": {rel: _digest_or_mark(project / rel) for rel in files if not rel.endswith("/") and not _reserved(rel, ignore_case)}}
    finally:
        _CURRENT_GIT_EXE.reset(token)


def rewritten_files(project: Path, before: Dict[str, Any]) -> List[str]:
    """The files that changed or are gone since ``code_before``. A new file is not one of them."""
    token = _CURRENT_GIT_EXE.set(_CURRENT_GIT_EXE.get() or which("git"))
    try:
        known, index = before["files"], before["index"]
        ignore_case = ignores_case(project)
        now = _index_entries(project) if index else {}
        # If git fails while reading the index, do NOT diff against {} (that would flag every tracked file).
        index_changed = [rel for rel in index if now.get(rel) != index[rel]] if (index and now is not None) else []
        # Also what a script like lint-staged rewrote and added to the index.
        suspects = [*((_edited(project) or []) if index else []), *index_changed]
        changed = {rel for rel in suspects if rel not in known and not _reserved(rel, ignore_case)
                   and not (project / rel).is_dir()}  # a folder: the commit of a submodule
        for rel, digest in known.items():
            current = _digest_or_mark(project / rel)
            if UNREADABLE not in (digest, current) and current != digest:
                changed.add(rel)
        for folder, state in before["nested"].items():
            changed.update(f"{folder}/{rel}" for rel in rewritten_files(project / folder, state))
        return sorted(changed)
    finally:
        _CURRENT_GIT_EXE.reset(token)


def _compute_tree(project: Path) -> Tuple[bool, bool, bool, bool, str, str, int, Optional[str]]:
    """Compute git membership and tree fingerprint without running HEAD/branch/status commands."""
    in_git, is_repo_root, failing = _probe_git(project, _CURRENT_GIT_EXE.get())
    enclosing_ignores = in_git and ignored_by_enclosing_repo(project, is_repo_root=is_repo_root)
    if enclosing_ignores:
        in_git = False  # the enclosing repository lists none of the project's files
    ignore_case = ignores_case(project)
    gitlinks: Dict[str, str] = {}
    executables: Set[str] = set()
    basis = "git"
    unavailable: Optional[str] = None
    try:
        files = git_files(project, ignore_case, gitlinks, executables=executables) if in_git else None
        if files == [] and not is_repo_root:
            files = None  # a project inside a repository that lists nothing of it: walk instead
        if files is None:
            in_git = False
            basis = "walk"
            gitlinks, executables = {}, set()
            files = walked_files(project, ignore_case, executables)
        fingerprint, count = tree_fingerprint(project, files, gitlinks, executables)
    except UnlistedFolder as exc:
        unavailable = f"cannot list {exc}"
    except UnreadableFile as exc:
        unavailable = f"cannot read {exc}"
    if failing:
        unavailable = "git refuses this repository: another user owns it (git config safe.directory)"
    if unavailable is not None:
        fingerprint, count = f"n/a (code state unavailable: {unavailable})", 0
    return in_git, enclosing_ignores, failing, ignore_case, basis, fingerprint, count, unavailable


def compute_fingerprint(project: Path, seconds: Optional[float] = None) -> Tuple[str, str, bool]:
    """``(tree_fingerprint, basis, ignores_case)`` as ``compute`` gives them, without HEAD, branch or ``git status``.

    With ``seconds`` it raises ``TimeLimit`` when the project needs more time than that (the test runner
    prints the fingerprint only when it costs almost nothing).
    """
    git_exe = which("git")
    token = _CURRENT_GIT_EXE.set(git_exe)
    limit = _DEADLINE.set(None if seconds is None else time.monotonic() + seconds)
    try:
        _, _, _, ignore_case, basis, fingerprint, _, _ = _compute_tree(project)
        return fingerprint, basis, ignore_case
    finally:
        _DEADLINE.reset(limit)
        _CURRENT_GIT_EXE.reset(token)


def compute(project: Path) -> Dict[str, Any]:
    """The code state of ``project`` as a dictionary (see the module docstring)."""
    git_exe = which("git")
    token = _CURRENT_GIT_EXE.set(git_exe)
    try:
        in_git, enclosing_ignores, failing, ignore_case, basis, fingerprint, count, unavailable = _compute_tree(project)

        state: Dict[str, Any] = {
            "script": "code_state",
            "project": str(project),
            "git": in_git,
            "basis": basis,
            "tree_fingerprint": fingerprint,
            "files": count,
        }
        if unavailable is not None:
            state["unavailable"] = unavailable
        if in_git:
            head = _text(_git(project, "rev-parse", "--verify", "--quiet", "HEAD"))
            changed = _changed(project, ignore_case)
            state.update({
                "head": head or "none",
                "branch": _text(_git(project, "branch", "--show-current")) or "n/a (detached HEAD)",
                "working_tree": STATUS_FAILED if changed is None else "dirty" if changed else "clean",
                "changed_files": changed or [],
            })
        else:
            state.update({
                "head": ("n/a (ignored by the enclosing git repository)" if enclosing_ignores else
                         "n/a (git fails in this repository)" if failing else "n/a (not a git repository)"),
                "branch": "n/a",
                "working_tree": "n/a",
                "changed_files": [],
            })
        return state
    finally:
        _CURRENT_GIT_EXE.reset(token)


def normalize_fingerprint(value: str) -> str:
    text = value.strip().strip("`").strip().lower()
    return text if text.startswith(PREFIX) else PREFIX + text


def same_state(expected: str, current: str) -> bool:
    """True when both fingerprints are equal; an ``n/a`` one is never the same as anything."""
    return current.startswith(PREFIX) and expected == current


def print_state(state: Dict[str, Any]) -> None:
    print("Code state")
    print(f"Commit (HEAD): {state['head']}")
    print(f"Branch: {state['branch']}")
    print(f"Working tree: {state['working_tree']}")
    changed = state["changed_files"]
    print(f"Changed files: {'n/a' if state['working_tree'] == STATUS_FAILED else len(changed) or 'none'}")
    for line in changed[:MAX_CHANGED_LISTED]:
        print(f"  {line}")
    if len(changed) > MAX_CHANGED_LISTED:
        print(f"  ... ({len(changed) - MAX_CHANGED_LISTED} more)")
    print(f"Tree fingerprint: {state['tree_fingerprint']}")
    source = "git ls-files (tracked + untracked, not ignored)" if state["basis"] == "git" else "directory walk"
    print(f"Files hashed: {state['files']} ({source}; reports, memory and agent folders excluded)")


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Print the code state (content fingerprint) of a project")
    parser.add_argument("project", nargs="?", default=".")
    parser.add_argument("--json", action="store_true", help="Print only the JSON object")
    parser.add_argument(
        "--expect", metavar="FINGERPRINT",
        help="Compare with a recorded Tree fingerprint: prints SAME or DIFFERENT, exit 0 or 1",
    )
    args = parser.parse_args(argv)

    project = Path(args.project).resolve()
    if not project.is_dir():
        parser.error(f"Project directory does not exist: {project}")

    state = compute(project)
    if args.expect is not None:
        expected = normalize_fingerprint(args.expect)
        state["expected"] = expected
        state["same"] = same_state(expected, state["tree_fingerprint"])

    if args.json:
        print(json.dumps(state, indent=2, ensure_ascii=False))
    else:
        print_state(state)
        if args.expect is not None:
            print(f"Expected: {state['expected']}")
            unavailable = f" (code state unavailable: {state['unavailable']})" if state.get("unavailable") else ""
            print("Compare: SAME" if state["same"] else f"Compare: DIFFERENT{unavailable}")
    if args.expect is not None and not state["same"]:
        return EXIT_DIFFERENT
    return EXIT_SAME


if __name__ == "__main__":
    raise SystemExit(main())
