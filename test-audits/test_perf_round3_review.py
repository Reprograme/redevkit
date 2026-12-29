"""Third review of the performance round, the audits.

R32-C1: a linter that passed with warnings left them only in the JSON of lint_runner.py, as the end of one long
string: the log of the orchestrators could not give them. They are printed, marked as the lines of a failed one.
R32-C2: the ``--log`` and ``--report`` files of an earlier run stayed when the run could not write its own or
never got there: they are removed before the suite starts.
R32-C3: two searches read the rest of a long line again for each ``await`` or ``ScrollView`` on it (a minified
file: 40 s and more). They are linear, with the answers of before.
R4-C1: the removal of R32-C2 looked at the resolved path, so it deleted the file that a link names. The path as
given decides: a link is left as it is.
R4-C2: the warnings of ESLint in its ``unix`` and ``json`` formats were not seen; a printed line is cut at
1,000 characters (a JSON formatter prints one line).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

lint = load_audit("lint_runner")
mobile = load_audit("mobile_audit")
react = load_audit("react_performance_checker")
validation_runner = load_audit("validation_runner")

STYLISH = ("\n{root}/src/a.js\n  3:7  warning  'unused' is assigned a value but never used  no-unused-vars\n"
           "  9:1  warning  Unexpected console statement  no-console\n\n{root}/src/b.js\n  1:1  warning  Missing JSDoc  jsdoc/require-jsdoc\n\n"
           "\u2716 3 problems (0 errors, 3 warnings)\n\n")
# The search that has_consecutive_awaits() replaces.
OLD_WATERFALL = re.compile(
    r"await\s+\w+.*?\n\s*"
    r"(?:(?:const|let|var)\s+(?:\w+|\{[^{}\n]*\}|\[[^\[\]\n]*\])\s*(?::[^=\n]+)?=\s*)?await\s+\w+")
ROW = "{xs.map(x => <Row />)}"


class WarningsOfALinterThatPassed(unittest.TestCase):
    def run_linter(self, text: str, exit_code: int = 0, name: str = "eslint"):
        """lint_runner.py over one linter that prints ``text``: (exit code, printed text before the JSON, JSON)."""
        with TempProject() as project:
            printed = project.write("printed.txt", "")
            printed.write_bytes(text.encode("utf-8"))  # write_text(newline=) needs Python 3.10
            code = ("import pathlib, sys\nsys.stdout.reconfigure(encoding='utf-8', newline='\\n')\n"
                    "sys.stdout.write(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))\n" f"raise SystemExit({exit_code})\n")
            linters = [{"name": name, "cmd": [sys.executable, "-c", code, str(printed)]}]
            with mock.patch.object(lint, "detect_project_type", return_value={"type": "node", "linters": linters}), \
                    mock.patch.object(lint, "linters_not_run", return_value=[]):
                exit_code, out = run_main(lint, [str(project.root)])
        at = out.rindex("\n{\n")
        return exit_code, out[:at], json.loads(out[at:])

    def marked(self, text: str):
        return [line[4:] for line in text.splitlines() if line.startswith("  | ")]

    def test_the_warnings_are_printed_with_their_files(self):
        text = STYLISH.format(root="/repo")
        code, said, data = self.run_linter(text)
        self.assertEqual(self.marked(said), [line for line in text.splitlines() if line.strip()])
        self.assertLess(said.index("  [PASS] eslint"), said.index("  | /repo/src/a.js"))
        # The verdict and the JSON are those of before.
        self.assertEqual((code, data["status"]), (0, "passed"))
        self.assertEqual(data["checks"], [{"name": "eslint", "status": "passed", "timed_out": False, "output": text, "error": ""}])
        self.assertIn("\n[PASS] eslint\n", said)

    def test_a_linter_without_a_warning_prints_nothing_more(self):
        for text in ("", "\u2714 No ESLint warnings or errors\n", "Found 0 warnings and 0 errors.\nFinished in 5ms on 3 files with 90 rules.\n",
                     "\n> app@1.0.0 lint\n> eslint . --max-warnings 0 --report-unused-disable-directives-severity warn\n\n",
                     "$ eslint --max-warnings=0 src\nDone in 0.52s.\n", "All checks passed!\n", "Success: no issues found in 3 source files\n",
                     "Checked 5 files in 3ms. No fixes applied.\n", "src/warnings.ts: ok\n  1:1  ok  no-warning-comments\n",
                     "(node:4242) ExperimentalWarning: Importing JSON modules is an experimental feature\n"
                     "(Use `node --trace-warnings ...` to show where the warning was created)\n",
                     "\u2716 0 problems (0 errors, 0 warnings)\n", "Warnings: 0\nno errors or warnings\n"):
            with self.subTest(text):
                code, said, data = self.run_linter(text)
                self.assertEqual((code, self.marked(said), data["checks"][0]["output"]), (0, [], text))
                self.assertTrue(said.rstrip().endswith("[PASS] eslint"), said)

    def test_in_doubt_the_lines_are_printed(self):
        for text in ("warning: `ruff <path>` is deprecated. Use `ruff check <path>` instead.\nAll checks passed!\n",
                     "Found 2 warnings and 0 errors.\n", "./src/a.tsx\n12:5  Warning: 'x' is never used.  no-unused-vars\n",
                     "[warn] src/a.js\n", "\u26a0 2 problems\n", "Checked 5 files in 3ms. Found 10 warnings.\n", "WARN  deprecated config\n"):
            with self.subTest(text):
                code, said, _ = self.run_linter(text)
                self.assertEqual((code, self.marked(said)), (0, text.splitlines()))

    def test_the_unix_and_json_formats_of_eslint(self):
        unix = "/repo/src/a.js:3:7: 'unused' is assigned a value but never used. [Warning/no-unused-vars]\n\n1 problem\n"
        code, said, _ = self.run_linter(unix)
        self.assertEqual((code, self.marked(said)), (0, [unix.splitlines()[0], "1 problem"]))
        message = '{"ruleId":"no-console","severity":1,"message":"Unexpected console statement.","line":1,"column":1}'
        counts = '"errorCount":0,"fatalErrorCount":0,"warningCount":%d,"fixableErrorCount":0,"fixableWarningCount":0'
        warned = '[{"filePath":"/repo/src/a.js","messages":[%s],%s}]' % (message, counts % 1)
        code, said, _ = self.run_linter(warned + "\n")
        self.assertEqual((code, self.marked(said)), (0, [warned]))
        # No warning: the count says so, whatever else the line holds.
        for text in ('[{"filePath":"/repo/src/a.js","messages":[],%s,"usedDeprecatedRules":[]}]' % (counts % 0),
                     '[{"filePath":"/repo/src/a.js","messages":[{"severity":1}],%s}]' % (counts % 0),
                     '[{"source":"a.css","deprecations":[],"invalidOptionWarnings":[],"parseErrors":[],"errored":false,"warnings":[]}]',
                     "/repo/src/a.js:3:7: fine [Info/no-unused-vars]", "> app@1.0.0 lint\n> eslint . --format unix --max-warnings 0"):
            with self.subTest(text):
                self.assertEqual(self.marked(self.run_linter(text + "\n")[1]), [])

    def test_a_long_line_is_cut_and_says_so(self):
        messages = ",".join('{"ruleId":"no-console","severity":1,"message":"Unexpected console statement.","line":%d,"column":1}' % line for line in range(1, 60))
        text = '[{"filePath":"/repo/src/a.js","messages":[%s],"errorCount":0,"warningCount":59}]' % messages
        code, said, data = self.run_linter(text + "\nlast line\n")
        self.assertGreater(len(text), 4 * lint.WARNING_CHARS)
        self.assertEqual((code, self.marked(said)), (0, [f"{text[:1000]} ... ({len(text) - 1000} more characters cut)", "last line"]))
        self.assertEqual(lint.WARNING_CHARS, 1000)
        exact = "x" * 1000  # whole
        self.assertEqual(self.marked(self.run_linter(exact + "\nwarning: w\n")[1]), [exact, "warning: w"])

    def test_more_than_the_json_keeps_and_a_count_of_what_is_left_out(self):
        lines = [f"src/file{number}.js:{number}:1: warning: unused variable 'value{number}' (no-unused-vars)" for number in range(150)]
        code, said, data = self.run_linter("\n".join(lines) + "\n150 warnings\n")
        self.assertEqual((code, self.marked(said)), (0, [*lines, "150 warnings"]))
        self.assertNotIn(lines[0], data["checks"][0]["output"])  # the JSON keeps the end, as before
        self.assertEqual(len(data["checks"][0]["output"]), lint.OUTPUT_CHARS)
        self.assertNotIn("omitted", said)
        lines = [f"src/file{number}.js:{number}:1: warning: w" for number in range(lint.WARNING_LINES + 25)]
        code, said, _ = self.run_linter("\n".join(lines) + "\n")
        self.assertEqual((code, self.marked(said)), (0, lines[25:]))
        self.assertIn("  ... (25 earlier lines omitted; run the linter itself for all of them)\n  | src/file25.js:25:1: warning: w\n", said)

    def test_a_failed_linter_is_printed_as_before(self):
        lines = [f"src/file{number}.js:{number}:1: warning: w" for number in range(50)] + ["src/a.js:1:1: error: e"]
        code, said, data = self.run_linter("\n".join(lines) + "\n", exit_code=1)
        self.assertEqual((code, data["status"], self.marked(said)), (1, "failed", lines[-lint.OUTPUT_LINES:]))
        self.assertIn("  [FAIL] eslint: exit code 1\n  | src/file21.js", said)

    def test_only_the_linter_that_warned(self):
        # What one linter printed is not printed again under the next one.
        with TempProject() as project:
            quiet = [sys.executable, "-c", "print('All checks passed!')"]
            loud = [sys.executable, "-c", "print('a.py:1:1: warning: w')"]
            linters = [{"name": "first", "cmd": loud}, {"name": "second", "cmd": quiet}]
            with mock.patch.object(lint, "detect_project_type", return_value={"type": "python", "linters": linters}), \
                    mock.patch.object(lint, "linters_not_run", return_value=[]):
                code, out = run_main(lint, [str(project.root)])
        self.assertEqual((code, out.count("  | ")), (0, 1))
        self.assertIn("  [PASS] first\n  | a.py:1:1: warning: w\n\nRunning: second...\n  [PASS] second\n\n", out)

    def test_the_log_of_the_orchestrator_has_them(self):
        with TempProject() as project:
            project.write("package.json", '{"name": "a", "version": "1.0.0", "scripts": {"lint": "node lint.js"}}')
            project.write("lint.js", "console.log('src/a.js\\n  3:7  warning  never used  no-unused-vars\\n\\n1 problem (0 errors, 1 warning)');\n")
            log = project.root / "tmp" / "audits.log"
            suite = (validation_runner.CheckSpec("Lint Check", "lint_runner.py", "P1 Code Quality", timeout=120),)
            code, said = run_main(mock.Mock(main=lambda args: validation_runner.run_suite("T", "S", "d", suite, args)), [str(project.root), "--log", str(log)])
            written = log.read_text(encoding="utf-8")
        self.assertEqual(code, 0, said)
        self.assertIn("## [PASS] P1 Code Quality / Lint Check\n", written)
        self.assertIn("  [PASS] npm lint\n", written)
        for line in ("src/a.js", "  3:7  warning  never used  no-unused-vars", "1 problem (0 errors, 1 warning)"):
            self.assertIn(f"\n  | {line}\n", written)


class TheFilesOfAnEarlierRun(unittest.TestCase):
    def run_suite(self, project, *extra: str, scripts=(("ok.py", 0),)):
        audits = project.root / "fake-audits"
        audits.mkdir(exist_ok=True)
        for name, code in scripts:
            (audits / name).write_text(f"print('{name} of this run')\nraise SystemExit({code})\n", encoding="utf-8")
        suite = [validation_runner.CheckSpec(name, name, "C") for name, _ in scripts]
        with mock.patch.object(validation_runner, "AUDITS_DIR", audits):
            return run_main(mock.Mock(main=lambda args: validation_runner.run_suite("T", "S", "d", suite, args)), [str(project.root), *extra])

    def old_files(self, project):
        log, report = project.write("out/audits.log", "## [PASS] C / old\n"), project.write("out/report.json", '{"status": "passed"}\n')
        return log, report, ("--log", str(log), "--report", str(report))

    def test_a_run_that_cannot_write_leaves_no_old_file(self):
        with TempProject() as project:
            log, report, options = self.old_files(project)
            with mock.patch.object(validation_runner, "write_log", side_effect=PermissionError("denied")), \
                    mock.patch.object(validation_runner, "write_report", side_effect=PermissionError("denied")):
                code, said = self.run_suite(project, *options, scripts=(("bad.py", 1),))
            self.assertEqual((code, log.exists(), report.exists()), (1, False, False))
            self.assertIn("[WARN] Log not written: denied", said)
            self.assertNotIn("earlier run", said)

    def test_a_run_that_is_stopped_leaves_no_old_file(self):
        with TempProject() as project:
            log, report, options = self.old_files(project)
            with mock.patch.object(validation_runner, "execute_suite", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.run_suite(project, *options)
            self.assertEqual((log.exists(), report.exists()), (False, False))

    def test_a_run_writes_its_own(self):
        with TempProject() as project:
            log, report, options = self.old_files(project)
            code, said = self.run_suite(project, *options)
            self.assertEqual((code, log.read_text(encoding="utf-8")), (0, "## [PASS] C / ok.py\nok.py of this run\n"))
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["results"][0]["name"], "ok.py")
            self.assertNotIn("[WARN]", said)

    def test_an_old_file_that_cannot_be_removed_is_named(self):
        with TempProject() as project:
            log, report, options = self.old_files(project)
            plain_code, plain = self.run_suite(project, scripts=(("bad.py", 1),))
            with mock.patch.object(validation_runner.os, "remove", side_effect=PermissionError("in use")), \
                    mock.patch.object(validation_runner, "write_log", side_effect=PermissionError("denied")):
                code, said = self.run_suite(project, *options, scripts=(("bad.py", 1),))
            self.assertEqual((code, plain_code), (1, 1))  # the verdict is the one of the suite
            for path in (log, report):
                self.assertIn(f"[WARN] {path.resolve()} is of an earlier run and could not be removed: in use\n", said)
            self.assertLess(said.index("is of an earlier run"), said.index("[RUN]"))
            self.assertEqual(log.read_text(encoding="utf-8"), "## [PASS] C / old\n")

    def test_nothing_is_removed_when_the_run_is_refused_and_never_a_folder(self):
        with TempProject() as project:
            log, report, _ = self.old_files(project)
            folder = project.root / "folder"
            folder.mkdir()
            (folder / "kept.txt").write_text("x", encoding="utf-8")
            code, said = self.run_suite(project, "--report", str(report), "--log", str(folder))
            self.assertEqual((code, "[RUN]" in said), (2, False))
            self.assertEqual((report.read_text(encoding="utf-8"), (folder / "kept.txt").exists()), ('{"status": "passed"}\n', True))
            code, _ = run_main(mock.Mock(main=lambda args: validation_runner.run_suite("T", "S", "d", [], args)),
                               [str(project.root / "missing"), "--log", str(log)])
            self.assertEqual((code, log.exists()), (2, True))


class ALinkIsLeftAsItIs(unittest.TestCase):
    """R4-C1. Windows refuses to create a link without a privilege: one test says what the path as given decides,
    with ``os.path.islink`` answered for it, and one uses a real link where the system makes one."""

    run_suite = TheFilesOfAnEarlierRun.run_suite

    def test_the_path_as_given_decides(self):
        with TempProject() as project:
            log, report = project.write("out/audits.log", "old log\n"), project.write("out/report.json", "old report\n")
            given = {"--log": str(project.root / "out" / "x" / ".." / "audits.log"), "--report": str(project.root / "out" / "x" / ".." / "report.json")}
            (project.root / "out" / "x").mkdir()
            real, asked = os.path.islink, []

            def islink(path):
                asked.append(os.fspath(path))
                return os.fspath(path) == given["--log"] or real(path)

            with mock.patch.object(validation_runner.os.path, "islink", side_effect=islink), \
                    mock.patch.object(validation_runner, "write_log", side_effect=PermissionError("denied")), \
                    mock.patch.object(validation_runner, "write_report", side_effect=PermissionError("denied")):
                code, said = self.run_suite(project, "--log", given["--log"], "--report", given["--report"])
            self.assertLessEqual(set(given.values()), set(asked))  # as given, not resolved
            # The link stays, with what it names; the plain file of the earlier run is removed.
            self.assertEqual((code, log.read_text(encoding="utf-8"), report.exists()), (0, "old log\n", False))
            self.assertNotIn("earlier run", said)

    def test_a_real_link_and_a_folder_that_is_a_link(self):
        with TempProject() as project:
            kept = project.write("elsewhere/kept.log", "old log\n")
            plain = project.write("real/report.json", "old report\n")
            (project.root / "out").mkdir()
            link, folder = project.root / "out" / "audits.log", project.root / "linked"
            try:
                os.symlink(kept, link)
                os.symlink(project.root / "real", folder, target_is_directory=True)
            except (OSError, NotImplementedError) as refused:
                self.skipTest(f"this system does not create symbolic links: {refused}")
            options = ("--log", str(link), "--report", str(folder / "report.json"))
            with mock.patch.object(validation_runner, "write_log", side_effect=PermissionError("denied")), \
                    mock.patch.object(validation_runner, "write_report", side_effect=PermissionError("denied")):
                code, _ = self.run_suite(project, *options)
            # Only the last component counts: the report below a folder that is a link is a plain file.
            self.assertEqual((code, link.is_symlink(), kept.read_text(encoding="utf-8"), plain.exists()), (0, True, "old log\n", False))
            code, _ = self.run_suite(project, *options)  # written through the link, as before
            self.assertEqual((code, link.is_symlink(), kept.read_text(encoding="utf-8")), (0, True, "## [PASS] C / ok.py\nok.py of this run\n"))
            self.assertEqual(json.loads(plain.read_text(encoding="utf-8"))["status"], "passed")


class LongLines(unittest.TestCase):
    def test_a_long_line_is_read_once(self):
        native = "import {ScrollView} from 'react-native';\n"
        row = "{f(a.map(x => x.v))} "
        for name, search, source in (
                ("awaits", react.has_consecutive_awaits, "async function f(){" + "const a = await f(" * 60_000 + "}\n"),
                ("awaits and a line after them", react.has_consecutive_awaits, "await f(x); " * 60_000 + "\nreturn 1;\n"),
                ("tags", mobile.maps_inside_scrollview, native + "<ScrollView " * 100_000 + "\n"),
                ("names", mobile.maps_inside_scrollview, native + "ScrollView " * 100_000 + "\n"),
                ("maps", mobile.maps_inside_scrollview, native + "ScrollView xs.map(f).join(',')\n" + "{a.map(x => <B/>)} " * 30_000 + "\n"),
                ("values", mobile.maps_inside_scrollview, native + "<ScrollView " + row * 30_000 + "\n")):
            with self.subTest(name):
                started = time.perf_counter()
                self.assertIs(search(source), False)
                self.assertLess(time.perf_counter() - started, 15)  # under a second; 40 s and more before

    def test_consecutive_awaits_as_the_search_before(self):
        expected = {
            "": False, "await a\nawait b": True, "await a\n\n\n  await b": True, "await a; x\nconst r = await b": True,
            "await a\nconst { d } = await b": True, "await a\nlet [r] = await b": True, "await a\nconst r: T = await b": True,
            "await a\nconst r =\n await b": True, "await a\r\nawait b": True, "await a \xa0\n\x0c await b": True,
            "await  \n\n a\n\n\nvar {a, b}\n:\nT=\nawait\n\nb": False, "await  \n\n a\n\n\nvar {a, b}\n: T=\nawait\n\nb": True, "const a = await\n  foo()\n  await bar()": True,
            "xawait a\nyawait b": False, "xawait a\nawaitb c": False, "xawait a\nawait b": True, "await 1\nawait 2": True, "await a.b(\n)\nawait c": False, "await a\n// c\nawait b": False,
            "await\nawait x\n": False, "await a\n x await b": False, "await a\nawait": False, "await a\nawait (": False,
            "await (a)\nawait b": False, "await a\nconst [x] = y, z = await b": False, "await a\nconst {a\n} = await c": False,
            "await a\nconstx = await b": False, "await a\nconst  await b": False, "a\nawait a\n": False, "await a await b": False,
            "await a\nreturn await b": False, "x = await a\n\ty = await b": False, "const [a, b] = await Promise.all([f(), g()])\n": False,
        }
        for source, answer in expected.items():
            with self.subTest(source):
                self.assertEqual((react.has_consecutive_awaits(source), bool(OLD_WATERFALL.search(source))), (answer, answer))

    def test_a_map_after_scrollview_on_its_line_as_before(self):
        expected = {
            f"<ScrollView style={{s}}>{ROW}": True, f"x ScrollView {ROW}": True, f"{ROW}\nconst S = ScrollView; {ROW}": True,
            f"<ScrollView>\n</ScrollView>\n<ScrollView {ROW}": True, f"Animated.ScrollView {ROW}\r\n": True, "ScrollView.map(": True,
            f"ScrollView {{ys.map(f)}} {ROW}": True, f"<ScrollView>\n{ROW}": False, f"ScrollView\n{ROW}": False, f"{ROW} <ScrollView>": False,
            "<ScrollView data={xs.map(f)}>": False, f"ScrollView xs.map(f).join(',')\n{ROW}": False, f"ScrollVie {ROW} w": False, "": False,
        }
        for source, answer in expected.items():
            with self.subTest(source):
                self.assertIs(mobile.maps_inside_scrollview(source), answer)
        self.assertEqual([mobile._map_after_scrollview_on_its_line(source) for source in ("ScrollView .map(", ".map( ScrollView", "ScrollView\n.map(",
                                                                                         "ScrollView\nScrollView x.map(", "ScrollView.map")],
                         [True, False, False, True, False])


if __name__ == "__main__":
    unittest.main()
