"""R17: the audits on macOS, whose volumes ignore case by default and may keep the accents of a name decomposed.

The macOS volume is simulated, so these tests run on every system: ``os.lstat`` or ``os.path.samefile``
answers as that file system would, and ``ps`` prints what the BSD one prints.

Decision: "this folder ignores case" is probed on the folder (``audit_common.ignores_case``), never taken
from ``os.name``: macOS ignores case, Linux does not, and each volume can be set the other way.
"""
from __future__ import annotations

import contextlib
import os
import subprocess
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit

audit_common = load_audit("audit_common")
code_state = load_audit("code_state")
external_tools = load_audit("external_tools")
pqc_audit = load_audit("pqc_audit")

COMPOSED, DECOMPOSED = (unicodedata.normalize(form, "café") for form in ("NFC", "NFD"))


@contextlib.contextmanager
def volume(ignores: bool):
    """``os.lstat`` of a volume that ignores case, or of one that does not; yields the paths it was asked for."""
    real, asked = os.lstat, []

    def lstat(path, *args, **kwargs):
        asked.append(str(path))
        folder, name = os.path.split(str(path))
        entries = os.listdir(folder)
        if name not in entries:
            same = [entry for entry in entries if entry.casefold() == name.casefold()] if ignores else []
            if not same:
                raise FileNotFoundError(str(path))
            path = os.path.join(folder, same[0])
        return real(path, *args, **kwargs)

    with mock.patch.object(os, "lstat", side_effect=lstat):
        yield asked


class TestR17CaseProbe(unittest.TestCase):
    def test_the_answer_is_the_volume_s_whatever_the_system(self):
        for ignores in (True, False):
            with self.subTest(ignores=ignores), TempProject() as project:
                project.write("Readme.md", "x\n")
                with volume(ignores):
                    self.assertIs(audit_common.ignores_case(project.root), ignores)
                    self.assertIs(audit_common.ignores_case(project.root, ["123", "Readme.md"]), ignores)

    def test_when_it_cannot_tell_the_answer_is_no(self):
        with TempProject() as project:
            self.assertFalse(audit_common.ignores_case(project.root / "missing"))
            self.assertFalse(audit_common.ignores_case(project.root))  # empty
            project.write("123", "x\n")
            self.assertFalse(audit_common.ignores_case(project.root))  # no letter to swap

    def test_it_writes_nothing_and_does_not_grow_with_the_folder(self):
        with TempProject() as project:
            for number in range(200):
                project.write(f"file{number}.js", "x\n")
            before = sorted(os.listdir(project.root)), os.stat(project.root).st_mtime_ns
            with volume(True) as asked:
                self.assertTrue(audit_common.ignores_case(project.root))
            self.assertEqual(len(asked), 2)  # one entry and its other spelling
            self.assertEqual((sorted(os.listdir(project.root)), os.stat(project.root).st_mtime_ns), before)

    def test_code_state_asks_the_same_probe(self):
        self.assertIs(code_state.ignores_case, audit_common.ignores_case)


class TestR17BuildFolders(unittest.TestCase):
    """``pkg/build`` is the output of a package when ``pkg`` holds its manifest, in any spelling the volume takes."""

    def excluded(self, project: TempProject, ignores: bool) -> bool:
        with mock.patch.object(audit_common, "ignores_case", return_value=ignores):
            return audit_common.PathFilter(project.root).is_excluded("pkg/build/app.js", False)

    def test_the_manifest_in_another_case(self):
        with TempProject() as project:
            project.write("pkg/Package.json", "{}\n")
            project.write("pkg/build/app.js", "x\n")
            self.assertTrue(self.excluded(project, True))
            self.assertFalse(self.excluded(project, False))  # another file there: build/ is source code

    def test_the_manifest_as_written_counts_on_both_volumes(self):
        with TempProject() as project:
            project.write("pkg/package.json", "{}\n")
            project.write("pkg/build/app.js", "x\n")
            self.assertTrue(self.excluded(project, True))
            self.assertTrue(self.excluded(project, False))

    def test_each_folder_answers_for_itself(self):
        # A volume mounted below the project may differ from the one of the project.
        with TempProject() as project:
            project.write("pkg/coverage/Lcov.info", "x\n")
            with mock.patch.object(audit_common, "ignores_case", side_effect=lambda folder, _names: folder.name == "coverage"):
                path_filter = audit_common.PathFilter(project.root)
                self.assertEqual(path_filter._dir_entries(project.root / "pkg" / "coverage")[0::2], ({"lcov.info"}, True))
                self.assertEqual(path_filter._dir_entries(project.root / "pkg")[0::2], ({"coverage"}, False))

    def test_one_probe_per_folder_not_per_file(self):
        with TempProject() as project:
            project.write("pkg/package.json", "{}\n")
            for number in range(50):
                project.write(f"pkg/build/{number}.js", "x\n")
            with mock.patch.object(audit_common, "ignores_case", return_value=True) as probe:
                path_filter = audit_common.PathFilter(project.root)
                for number in range(50):
                    path_filter.is_excluded(f"pkg/build/{number}.js", False)
                    path_filter._is_source_folder("pkg/build")
        self.assertEqual(probe.call_count, 2)  # pkg and pkg/build


class TestR17Names(unittest.TestCase):
    def test_a_tracked_file_with_a_decomposed_name(self):
        # git on macOS composes the names it lists; the file system gives them as they were written.
        with TempProject() as project, mock.patch.object(audit_common, "_tracked_files", return_value=[f"{COMPOSED}/a.js"]):
            path_filter = audit_common.PathFilter(project.root)
            self.assertTrue(path_filter._is_tracked(f"{DECOMPOSED}/a.js", False))
            self.assertTrue(path_filter._is_tracked(DECOMPOSED, True))
            self.assertFalse(path_filter._is_tracked("cafe/a.js", False))

    def test_pqc_only_takes_the_name_on_disk(self):
        with TempProject() as project:
            project.write(f"{DECOMPOSED}/a.py", "x\n")
            with mock.patch.object(Path, "exists", return_value=True):  # macOS opens it by either spelling
                self.assertEqual(pqc_audit._names_on_disk(project.root, [COMPOSED.upper(), "a.py"]), [DECOMPOSED, "a.py"])


class TestR17ToolsInsideTheProject(unittest.TestCase):
    """A tool inside the project is never run, also when PATH spells the project folder in another case."""

    def inside(self, ignores: bool, name: str = "Bin", spelled: str = "BIN") -> bool:
        with TempProject() as project:
            root = project.root.resolve() / name
            tool = project.write(f"{name}/app/semgrep", "x\n").resolve()
            other = Path(str(root.parent).upper()) / spelled / "app" / tool.name

            def same(path):
                return unicodedata.normalize("NFC", str(path)).casefold()

            def samefile(one, another):
                return ignores and same(one) == same(another)

            # POSIX keeps the spelling it was given: no normcase, and no realpath that would correct it.
            with mock.patch.object(external_tools, "_real", side_effect=str), \
                    mock.patch.object(os.path, "samefile", side_effect=samefile):
                return external_tools.inside(other, root)

    def test_the_volume_decides(self):
        self.assertTrue(self.inside(True))
        self.assertFalse(self.inside(False))

    def test_the_other_spelling_of_an_accent(self):
        self.assertTrue(self.inside(True, DECOMPOSED, COMPOSED))
        self.assertFalse(self.inside(True, DECOMPOSED, "cafe"))

    def test_another_folder_is_not_inside(self):
        with TempProject() as one, TempProject() as other:
            self.assertFalse(external_tools.inside(one.root, other.root))
            self.assertFalse(external_tools.inside(one.root.parent, one.root))


class TestR17BsdTools(unittest.TestCase):
    def test_the_descendants_are_read_from_the_ps_of_bsd(self):
        listing = b"    1     0\n  300     1\n  301   300\n12345   301\n  900     1\n"  # right-aligned columns
        done = subprocess.CompletedProcess([], 0, listing)
        with mock.patch.object(audit_common.subprocess, "run", return_value=done) as run:
            self.assertEqual(sorted(audit_common._descendant_pids(300)), [301, 12345])
        self.assertEqual(run.call_args.args[0], ["ps", "-A", "-o", "pid=", "-o", "ppid="])  # no GNU option

    def test_the_readme_says_how_to_detect_python_without_timeout(self):
        readme = (AUDITS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("On macOS without GNU `timeout`, drop the `timeout 10` prefix", readme)


if __name__ == "__main__":
    unittest.main()
