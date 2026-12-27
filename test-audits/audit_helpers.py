"""Shared helpers for the audit regression tests.

Run from the repository root:

    python -m unittest discover -s test-audits -v
"""
from __future__ import annotations

import contextlib
import importlib
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # never leave __pycache__ inside kit/audits

# The git of these tests and of the audits they run is the same on every machine (TAA-02): no GIT_* variable of
# a hook (its GIT_DIR is this repository), no configuration of the user or the system, no ~/.config/git/ignore
# (read also without a configuration), no repository around the temporary folder. Needs git 2.32 or newer.
for _name in [name for name in os.environ if name.startswith("GIT_")]:
    del os.environ[_name]
os.environ.update(
    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=tempfile.gettempdir(),
    GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.excludesFile", GIT_CONFIG_VALUE_0=os.devnull,
)
# Semgrep or Gitleaks installed on this machine would add findings: the tests of those tools clear this and fake them.
os.environ["REDEVKIT_EXTERNAL_TOOLS"] = "off"

TESTS_DIR = Path(__file__).resolve().parent
AUDITS_DIR = TESTS_DIR.parent / "kit" / "audits"
FIXTURES_DIR = TESTS_DIR / "fixtures"


def load_audit(name: str):
    """Import ``kit/audits/<name>.py`` under its own name, as the audits import each other.

    One copy per module: a mock set on the returned module reaches the audits that use it (TAU-06).
    """
    if str(AUDITS_DIR) not in sys.path:
        sys.path.insert(0, str(AUDITS_DIR))
    return importlib.import_module(name)


def run_main(module, argv: Sequence[str]) -> Tuple[int, str]:
    """Call ``module.main(argv)`` and return (exit code, captured stdout)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = module.main(list(argv))
        except SystemExit as exc:  # argparse errors
            code = exc.code if isinstance(exc.code, int) else 2
    return code, buffer.getvalue()


class TempProject:
    """Context manager: a temp directory, optionally seeded from fixtures/<bug>."""

    def __init__(self, fixture: Optional[str] = None, subdir: str = ""):
        self.fixture = fixture
        self.subdir = subdir
        self._tmp: Optional[tempfile.TemporaryDirectory] = None
        self.root = Path()

    def __enter__(self) -> "TempProject":
        self._tmp = tempfile.TemporaryDirectory(prefix="redevkit-audit-")
        self.root = Path(self._tmp.name) / self.subdir if self.subdir else Path(self._tmp.name)
        self.root.mkdir(parents=True, exist_ok=True)
        if self.fixture:
            shutil.copytree(FIXTURES_DIR / self.fixture, self.root, dirs_exist_ok=True)
        return self

    def __exit__(self, *exc) -> None:
        assert self._tmp is not None
        self._tmp.cleanup()

    def write(self, relative: str, content: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path
