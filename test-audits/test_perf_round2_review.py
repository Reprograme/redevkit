"""Second review of the performance round, the audits.

R22-1: ``run_external`` kept the first 64 MiB of an output and dropped the rest, where a test runner prints its
summary: a run that ended with "2 failed" after a first "3 passed" was a PASS.
R22-2: the probe that asks whether the rules above a project hide all of its files left out more folders than
``.git`` and ``node_modules``: with a file in ``dist/`` that those rules do not match, they stopped applying.
R21-S1: the JSON report of the orchestrators holds the output of an audit as one string, one line of the file
however long: a tool that reads files line by line cuts it, and the warnings of an audit that passed were lost.
``--log FILE`` writes the output of every check as plain text; the JSON report is the one of before.
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

audit_common = load_audit("audit_common")
validation_runner = load_audit("validation_runner")

MIB = 1024 * 1024
FIRST, LAST = "3 passed in 0.1s\n", "2 failed, 1 passed in 0.2s\n"
ROWS = 65 * 13108  # rows of 80 bytes: a little over 65 MiB
# A runner that prints a summary, more than 64 MiB of output, then the summary that counts.
NOISY = (
    "import sys\n"
    "out = sys.stdout.buffer\n"
    f"out.write({FIRST.encode()!r})\n"
    "block = (b'.' * 79 + b'\\n') * 13108\n"
    "for _ in range(65):\n"
    "    out.write(block)\n"
    f"out.write({LAST.encode()!r})\n"
)

LONG = "long: " + "x" * 3000
WARNINGS = [f"[WARN] src/page-{number}.html:{number}: image without alt text ({'a' * 40})" for number in range(60)]
PRINTED = ["[UX AUDIT] 60 files checked", "", "[*] WARNINGS (60), ação não bloqueante:", *WARNINGS, LONG, "[PASS] no blocking issue"]
# argv: project, exit code, file with the text to print ("-": nothing), text for stderr ("|" is a line break)
FAKE = (
    "import pathlib, sys\n"
    "sys.stdout.reconfigure(encoding='utf-8', newline='\\n')\n"
    "code, printed, noted = sys.argv[2:5]\n"
    "sys.stdout.write(pathlib.Path(printed).read_text(encoding='utf-8') if printed != '-' else '')\n"
    "sys.stderr.write(noted.replace('|', '\\n'))\n"
    "raise SystemExit(int(code))\n"
)
BROKEN = "====\n[FAIL] 2 blocking issues"  # no line break at the end
SKIPPING = "[i18n] nothing here\nSKIPPED (nothing to read)\n"
# The keys of the JSON report before the performance round (commit 787a697).
REPORT_KEYS = ["project", "audits_dir", "started_at", "finished_at", "status", "exit_code", "success", "results"]
RESULT_KEYS = ["name", "category", "status", "required", "duration_seconds", "command", "stdout", "stderr", "reason", "notes"]

def git(folder, *args: str) -> None:
    subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=folder, check=True, capture_output=True)


class OutputIsKeptWhole(unittest.TestCase):
    def test_the_end_of_an_output_over_64_mib_is_kept(self):
        # The whole runner (test_runner.py --cmd) reads this much output in about 15 s: the command layer is
        # tested here, and test_a06 covers "failed tests in the summary of a command that exited 0" -> FAIL.
        done = audit_common.run_external([sys.executable, "-c", NOISY], timeout=300)
        self.assertEqual((done.returncode, done.timed_out), (0, False))
        self.assertGreater(len(done.stdout), 64 * MIB)
        self.assertEqual(len(done.stdout), len(FIRST) + ROWS * 80 + len(LAST))
        self.assertEqual(done.stdout[:len(FIRST)], FIRST)
        self.assertEqual(done.stdout[-len(LAST) - 80:], "." * 79 + "\n" + LAST)
        self.assertEqual(done.stderr, "")

    def test_no_size_limit_is_left(self):
        self.assertFalse(hasattr(audit_common, "MAX_OUTPUT_BYTES"))
        self.assertNotIn("truncated", Path(audit_common.__file__).read_text(encoding="utf-8"))


class RulesAboveTheProject(unittest.TestCase):
    def names(self, folder: str):
        with TempProject() as project:
            git(project.root, "init", "-q")
            project.write(".gitignore", "*.*\n")
            project.write(f"app/{folder}/Makefile", "all:\n")
            project.write("app/local.js", "x\n")
            app = (project.root / "app").resolve()
            return sorted(path.relative_to(app).as_posix() for path in audit_common.PathFilter(app).walk())

    def test_a_file_the_rules_do_not_match_keeps_them_in_force(self):
        # `*.*` does not match dist/Makefile, so it does not hide the whole project: it applies, and local.js,
        # which it matches, is not read (the folder itself is left out by default).
        for folder in ("dist", "build", "venv", "__pycache__"):
            with self.subTest(folder):
                self.assertEqual(self.names(folder), [])

    def test_only_git_and_node_modules_are_left_out_of_the_question(self):
        # Nothing else is looked at in node_modules/: every other file is matched, the rules hide the project
        # itself and have no say (test_r10_core: "rules that ignore the project itself hide nothing").
        self.assertEqual(self.names("node_modules"), ["local.js"])


class LogOfEveryCheck(unittest.TestCase):
    def run_suite(self, *extra: str, log: str = "out/audits.log", prepare=None):
        """Run five fake audits; (exit code, console text, text of the log or None, JSON report or None)."""
        with TempProject() as project, tempfile.TemporaryDirectory(prefix="redevkit-fake-") as scratch:
            audits = Path(scratch) / "audits"
            audits.mkdir()
            (audits / "fake.py").write_text(FAKE, encoding="utf-8")
            texts = {}
            for name, text in (("printed", "\n".join(PRINTED) + "\n"), ("broken", BROKEN), ("skipping", SKIPPING)):
                texts[name] = Path(scratch) / f"{name}.txt"
                texts[name].write_bytes(text.encode("utf-8"))  # write_text(newline=) needs Python 3.10
            spec = validation_runner.CheckSpec
            suite = (
                spec("UX Audit", "fake.py", "P4 UX", args=("0", str(texts["printed"]), "note one|note two|")),
                spec("Broken", "fake.py", "P4 UX", args=("1", str(texts["broken"]), "")),
                spec("Skipping", "fake.py", "P5 Words", args=("3", str(texts["skipping"]), "ignored")),
                spec("Silent", "fake.py", "P5 Words", args=("0", "-", "")),
                spec("Missing", "missing.py", "P5 Words", required=True),
            )
            if prepare:
                prepare(Path(scratch))
            target, report = Path(scratch) / log, Path(scratch) / "report.json"
            argv = [str(project.root), "--report", str(report), *(("--log", str(target)) if log else ()), *extra]
            with mock.patch.object(validation_runner, "AUDITS_DIR", audits):
                code, said = run_main(mock.Mock(main=lambda args: validation_runner.run_suite("T", "S", "d", suite, args)), argv)
            said = re.sub(r"\(\d+\.\ds", "(Ns", re.sub(r"Duration: [\d.]+s", "Duration: Ns", said))
            log_text = target.read_text(encoding="utf-8") if target.is_file() else None
            for folder in (str(Path(scratch).resolve()), scratch, str(project.root.resolve())):
                said, log_text = said.replace(folder, "<F>"), log_text and log_text.replace(folder, "<F>")
            return code, said, log_text, json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None

    def test_the_output_of_every_check_under_its_line_of_the_summary(self):
        code, said, log, _ = self.run_suite()
        self.assertEqual(code, 1)  # written when the suite fails too
        self.assertNotIn(WARNINGS[0], said)  # the orchestrator prints the output of a failed audit only
        # The line of each check is the one of the summary, in its order.
        summary = [line for line in said.splitlines() if re.match(r"\[(PASS|FAIL|ERROR|SKIPPED)\] (\(required\) )?P\d ", line)]
        self.assertEqual(len(summary), 5, said)
        self.assertRegex(summary[4], r"^\[SKIPPED\] \(required\) P5 Words / Missing - SKIPPED \(script not found")
        self.assertEqual([line[3:] for line in log.splitlines() if line.startswith("## ")], summary)
        self.assertEqual(log.split("\n"), [
            "## [PASS] P4 UX / UX Audit", *PRINTED, "--- stderr", "note one", "note two",
            "## [FAIL] P4 UX / Broken - exit code 1", "====", "[FAIL] 2 blocking issues",
            "## [SKIPPED] P5 Words / Skipping - SKIPPED (nothing to read)",  # a skipped check: its line only
            "## [PASS] P5 Words / Silent",
            f"## {summary[4]}",
            "",
        ])

    def test_nothing_else_changes_with_the_log(self):
        code, said, log, report = self.run_suite()
        plain_code, plain_said, no_log, plain_report = self.run_suite(log="")
        self.assertEqual((code, said), (plain_code, plain_said))
        self.assertEqual((log is None, no_log), (False, None))
        # Without the time each check took and the values that hold the temporary folder (command, a reason).
        same = lambda data: [[item[key] for key in ("name", "category", "status", "required", "stdout", "stderr", "notes")]
                             + [item["reason"].split("script not found")[0]] for item in data["results"]]
        self.assertEqual(same(report), same(plain_report))
        self.assertEqual([report[key] for key in ("status", "exit_code", "success")], [plain_report[key] for key in ("status", "exit_code", "success")])
        self.assertEqual([item["status"] for item in report["results"]], ["passed", "failed", "skipped", "passed", "skipped"])

    def test_the_json_report_is_the_one_of_before(self):
        _, _, _, report = self.run_suite()
        self.assertEqual(list(report), REPORT_KEYS)
        for item in report["results"]:
            self.assertEqual(list(item), RESULT_KEYS)
        audit = report["results"][0]
        self.assertEqual((audit["stdout"], audit["stderr"]), ("\n".join(PRINTED) + "\n", "note one\nnote two\n"))
        self.assertFalse(hasattr(validation_runner, "output_lines"))

    def test_an_unusable_log_path_is_a_usage_error_before_the_suite(self):
        def a_file(scratch: Path) -> None:
            (scratch / "file").write_text("x", encoding="utf-8")
            (scratch / "folder").mkdir()

        for log, message in (("folder", "--log must be a file, not a directory: "), ("file/audits.log", "--log is inside a file, not a directory: "),
                             ("report.json", "--report and --log name the same file: ")):
            with self.subTest(log), contextlib.redirect_stderr(io.StringIO()) as errors:
                # run_main keeps stderr to itself: the message of argparse is read from the parser.
                with mock.patch.object(validation_runner.argparse.ArgumentParser, "error", side_effect=SystemExit(2)) as refused:
                    code, said, written, report = self.run_suite(log=log, prepare=a_file)
                self.assertEqual((code, "[RUN]" in said, written, report), (2, False, None, None), errors.getvalue())
                self.assertTrue(refused.call_args.args[0].startswith(message), refused.call_args.args[0])

    def test_a_log_that_cannot_be_written_keeps_the_verdict(self):
        with mock.patch.object(validation_runner, "write_log", side_effect=PermissionError("denied")):
            code, said, log, report = self.run_suite()
        self.assertEqual((code, log, report["exit_code"]), (1, None, 1))
        self.assertIn("[WARN] Log not written: denied", said)
        self.assertNotIn("Log not written", self.run_suite()[1])


if __name__ == "__main__":
    unittest.main()
