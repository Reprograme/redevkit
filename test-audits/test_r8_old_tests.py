"""R8: the tests older than 1.5.3 must not depend on the machine that runs them (findings TAA-02 and TAA-03)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from audit_helpers import TESTS_DIR

GIT = shutil.which("git")


class TestTheMachineDoesNotMatter(unittest.TestCase):
    """The tests run again in a process whose user has the setting that broke them."""

    def rerun(self, folder: str, env: dict, *names: str) -> None:
        temp = Path(folder) / "João"
        temp.mkdir()
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *names], cwd=str(TESTS_DIR), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
                              env={**os.environ, "TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp), **env})
        self.assertEqual(done.returncode, 0, done.stdout.decode("utf-8", "replace")[-4000:])

    def test_a_temporary_folder_with_an_accent(self):
        with tempfile.TemporaryDirectory(prefix="redevkit-audit-") as folder:
            self.rerun(folder, {"PYTHONUTF8": "0", "PYTHONIOENCODING": ""},
                       "test_s14_external_commands.TestS14RunExternal.test_command_runs_in_the_given_directory")

    @unittest.skipUnless(GIT, "git is not installed")
    def test_the_git_of_the_user(self):
        """A hook that refuses every commit, untracked files hidden, ``build/`` ignored everywhere, the GIT_DIR of a
        running hook, and a repository around the temporary folder."""
        with tempfile.TemporaryDirectory(prefix="redevkit-audit-") as folder:
            home = Path(folder) / "home"
            (home / "git").mkdir(parents=True)
            (home / "git" / "ignore").write_text("build/\n", encoding="utf-8")
            hook = home / "pre-commit"
            hook.write_bytes(b"#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            (home / "git" / "config").write_text(
                f'[status]\n\tshowUntrackedFiles = no\n[core]\n\thooksPath = "{home.as_posix()}"\n', encoding="utf-8")
            around = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
            subprocess.run([GIT, "init", "-q", folder], check=True, env=around)
            self.rerun(folder, {"XDG_CONFIG_HOME": str(home), "GIT_DIR": str(Path(folder) / ".git"),
                                "GIT_CONFIG_GLOBAL": str(home / "git" / "config")},
                       "test_c1_code_state", "test_a09_code_state_case", "test_b08_b09_code_state",
                       "test_r8_core.TrackedFilesAreNotIgnored")


if __name__ == "__main__":
    unittest.main()
