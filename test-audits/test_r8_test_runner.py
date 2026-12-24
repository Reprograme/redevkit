"""R8: test_runner.py and playwright_runner.py, findings AUT-01 to AUT-23 and CMD-05 (code part).

The root of AUT-01, 02, 03, 06, 07, 08, 09 and 23: exit 0 plus any "test signal" was PASS when the
runner did not read the summary. A line is now evidence only when it says that a test passed. The
outputs follow the source of each runner (Playwright reporters/base.ts, VSTest ConsoleLogger.cs,
collision Style.php, AVA reporters/default.js, ExUnit cli_formatter.ex) or were printed by the real one.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main
from test_r7_review_ui import FAKE_PAGE

audit_common = load_audit("audit_common")
test_runner = load_audit("test_runner")
playwright = load_audit("playwright_runner")

FILES = "A total of 1 test files matched the specified pattern.\n"
NO_TEST = "No test is available in C:\\x\\App.dll. Make sure that test discoverer & executors are registered.\n"
VSTEST = "{:<9}- Failed: {:>5}, Passed: {:>5}, Skipped: {:>5}, Total: {:>5}, Duration: 1 ms - App.dll (net10.0)\n"
GO_SKIPPED = "=== RUN   TestA\n    a_test.go:5: no database\n--- SKIP: TestA (0.00s)\nPASS\nok  \tx/a\t0.003s\n"


def run_result(output: str, returncode: int = 0, framework: str = "npm test"):
    done = audit_common.CommandResult(returncode, output, "", False)
    with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
        return test_runner.run_tests(["fake"], project.root, framework=framework)


def summary(output: str, returncode: int = 0):
    result = run_result(output, returncode)
    return (result["status"], *(result[f"tests_{key}"] for key in ("run", "passed", "failed", "skipped")))


def json_tail(out: str) -> dict:
    return json.loads(out[out.rindex("\n{") + 1:])


class TestNothingRanIsNeverPass(unittest.TestCase):
    ALL_SKIPPED = {
        "playwright": ("Running 3 tests using 1 worker\n°°°\n  3 skipped\n", 3),
        "playwright shard": ("Running 2 tests using 2 workers, shard 1 of 2\n\n  1 skipped\n  1 did not run\n", 2),
        "dotnet": (FILES + "  Skipped Calc.T0\n\n" + VSTEST.format("Skipped!", 0, 0, 3, 3), 3),
        "pest todos": ("  Tests:    2 todos (0 assertions)\n  Duration: 0.10s\n", 2),
        "pest todo": ("  Tests:    1 todo (0 assertions)\n", 1),
        "pest incomplete": ("  Tests:    1 incomplete (0 assertions)\n", 1),
        "pest mixed": ("  Tests:    1 incomplete, 2 todos, 1 skipped, 1 pending (0 assertions)\n", 5),
        "ExUnit 1.19": ("3 tests, 0 failures, 3 skipped\n", 3),
        "ExUnit doctests": ("1 doctest, 2 properties, 3 tests, 0 failures, 6 skipped (4 excluded)\n", 6),
        "bats": (" - a (skipped)\n - b (skipped)\n\n2 tests, 0 failures, 2 skipped\n", 2),
        "test-unit": ("2 tests, 0 assertions, 0 failures, 0 errors, 1 pendings, 1 omissions, 0 notifications\n", 2),
        "go -v": (GO_SKIPPED, 1),
        "go -v subtests": ("--- PASS: TestA (0.00s)\n    --- SKIP: TestA/x (0.00s)\n        a_test.go:9: later\n"
                           "    --- SKIP: TestA/y (0.00s)\nPASS\nok  \tx/a\t0.003s\n", 2),
    }
    NO_COUNT = {
        "TAP": ("1..2\nok 1 a # skip\nok 2 - b # SKIP later\n", "all tests were skipped"),
        "TAP todo": ("1..1\nok 1 - a # TODO not built\n", "all tests were skipped"),
        "ava": ("  - a\n  - b\n\n  2 tests skipped\n", "all tests were skipped"),
        "ava todo": ("  1 test todo\n", "all tests were skipped"),
        "VSTest, normal verbosity": (FILES + "Test Run Successful.\nTotal tests: 3\n    Skipped: 3\n", "all tests were skipped"),
        "dotnet without tests": (FILES + NO_TEST, "no tests found"),
        "dotnet filter": (FILES + "No test matches the given testcase filter `X` in C:\\x\\App.dll\n", "no tests found"),
        "ExUnit 1.20": ("Result: 0 tests, 3 skipped\n", test_runner.NO_TEST_RESULT),
        "Ant": ("Tests run: 3, Failures: 0, Errors: 0, Skipped: 3, Time elapsed: 0.1 sec\n", test_runner.NO_TEST_RESULT),
        "XCTest": ("Executed 2 tests, with 2 tests skipped and 0 failures (0 unexpected) in 0.1 (0.1) seconds\n",
                   test_runner.NO_TEST_RESULT),
        "a bare count": ("Running 12 tests\nfound 3 specs\n12 tests\n", test_runner.NO_TEST_RESULT),
        "a count that denies it": ("3 tests not passed\n3 skipped 0 succeeded\n", test_runner.NO_TEST_RESULT),
        "next build": (" ✓ Compiled successfully in 2.1s\n ✓ Finished TypeScript in 1.0s\n ✓ Linting and checking validity of types\n"
                       " ✓ Collecting page data\n ✓ Generating static pages (5/5)\n ✓ Finalizing page optimization\n",
                       test_runner.NO_TEST_RESULT),
        "madge": ("✔ No circular dependency found!\n", test_runner.NO_TEST_RESULT),
    }

    def test_every_test_skipped(self):
        for name, (output, skipped) in self.ALL_SKIPPED.items():
            with self.subTest(name):
                self.assertEqual(summary(output), ("skipped", skipped, 0, 0, skipped))
                self.assertEqual(run_result(output)["error"], f"all tests were skipped ({skipped} skipped, 0 passed)")

    def test_no_line_says_that_a_test_passed(self):
        for name, (output, reason) in self.NO_COUNT.items():
            with self.subTest(name):
                result = run_result(output)
                self.assertEqual((result["status"], result["error"]), ("skipped", reason))

    def test_risky_tests_without_an_assertion(self):
        for output in ("  Tests:    2 risky (0 assertions)\n",
                       "OK, but there were issues!\nTests: 2, Assertions: 0, Risky: 2.\n"):
            self.assertEqual((summary(output), run_result(output)["error"]), (("skipped", 2, 0, 0, 0), "no test passed"))
        for output in ("  Tests:    2 risky (3 assertions)\n",  # coverage metadata is missing, the checks ran
                       "OK, but there were issues!\nTests: 2, Assertions: 3, Risky: 2.\n"):
            self.assertEqual(summary(output), ("passed", 2, 2, 0, 0))

    def test_one_passed_test_is_enough(self):
        for name, output, expected in (
            ("playwright", "Running 3 tests using 1 worker\n\n  1 skipped\n  2 passed (1.2s)\n", ("passed", 3, 2, 0, 1)),
            ("playwright flaky", "Running 2 tests using 1 worker\n\n  1 flaky\n    a.spec.ts:3:1 › a ────\n  1 passed (1.2m)\n",
             ("passed", 2, 2, 0, 0)),
            ("dotnet", FILES + VSTEST.format("Passed!", 0, 3, 0, 3) + FILES + VSTEST.format("Skipped!", 0, 0, 2, 2),
             ("passed", 5, 3, 0, 2)),
            ("dotnet, a project without tests", FILES + NO_TEST + FILES + VSTEST.format("Passed!", 0, 3, 0, 3), ("passed", 3, 3, 0, 0)),
            ("pest", "  Tests:    2 todos, 1 incomplete, 3 passed (3 assertions)\n", ("passed", 6, 3, 0, 3)),
            ("pest issues", "  Tests:    1 deprecated, 2 warnings, 1 notice, 1 passed (5 assertions)\n", ("passed", 5, 5, 0, 0)),
            ("ExUnit", "1 doctest, 3 tests, 0 failures, 1 skipped (2 excluded)\n", ("passed", 4, 3, 0, 1)),
            ("test-unit", "3 tests, 4 assertions, 0 failures, 0 errors, 1 pendings, 0 omissions, 0 notifications\n100% passed\n",
             ("passed", 3, 2, 0, 1)),
            ("go -v", GO_SKIPPED + "--- PASS: TestB (0.00s)\nPASS\nok  \tx/b\t0.003s\n", ("passed", 2, 1, 0, 1)),
        ):
            with self.subTest(name):
                self.assertEqual(summary(output), expected)
        for name, output in (
            ("TAP", "ok 1 - a # SKIP\nok 2 - b\n"), ("ava", "  ✔ a\n  - b\n  ─\n\n  1 test passed\n  1 test skipped\n"),
            ("go", "ok  \tx/a\t0.003s\n"), ("JUnit 4", "OK (3 tests)\n"), ("GoogleTest", "[  PASSED  ] 3 tests.\n"),
            ("clojure", "Ran 3 tests containing 5 assertions.\n0 failures, 0 errors.\n"),
            ("XCTest", "Executed 5 tests, with 2 tests skipped and 0 failures (0 unexpected) in 0.1 (0.1) seconds\n"),
            ("VSTest, normal verbosity", "Test Run Successful.\nTotal tests: 3\n     Passed: 2\n    Skipped: 1\n"),
            ("Ant", "Tests run: 13, Failures: 0, Errors: 0, Skipped: 3, Time elapsed: 0.1 sec\n"),
            ("build, then tests", "✓ Compiled successfully\n✓ adds\n"), ("words", "12 tests completed\n"),
        ):
            with self.subTest(name):
                self.assertEqual(run_result(output)["status"], "passed")

    def test_failures_stay_failures(self):
        for name, output in (
            ("playwright", "Running 2 tests using 1 worker\n\n  1 failed\n    a.spec.ts:3:1 › a ────\n  1 passed (1s)\n"),
            ("playwright interrupted", "Running 2 tests using 1 worker\n\n  1 interrupted\n    a.spec.ts:3:1 › a ────\n  1 passed (1s)\n"),
            ("pest", "  Tests:    1 failed, 2 passed (5 assertions)\n"),
            ("pest, then PHPUnit", "  Tests:    2 passed (5 assertions)\nFAILURES!\n"),
            ("go -v", "--- FAIL: TestA (0.00s)\n    --- FAIL: TestA/x (0.00s)\n--- PASS: TestB (0.00s)\nFAIL\nFAIL\tx/a\t0.003s\n"),
            ("ExUnit invalid", "3 tests, 0 failures, 3 invalid\n"),
        ):
            with self.subTest(name):
                self.assertEqual(run_result(output)["status"], "failed")

    def test_a_log_line_does_not_fail_a_green_pest_suite(self):  # AUT-12
        self.assertEqual(run_result("Import failures: 2\n  Tests:    3 passed (3 assertions)\n")["status"], "passed")

    def test_long_lines_are_read_in_linear_time(self):
        started = time.monotonic()
        for line in ("1 tests, " * 40000, "Tests: " + "1 a (1 assertions " * 20000, "12 tests ok " * 30000 + "skipped",
                     "Tests run: 3 " * 30000 + "Skipped: 3", "Executed 1 tests, with " * 20000, "ok 1 # " * 40000):
            run_result(line + "\n")
        self.assertLess(time.monotonic() - started, 20)


class TestTotals(unittest.TestCase):
    def test_the_total_counts_the_skipped_tests_in_every_format(self):  # AUT-18
        for output in (
            "Tests:       1 skipped, 2 passed, 3 total\n", "      Tests  2 passed | 1 skipped (3)\n",
            "=== 2 passed, 1 skipped in 0.02s ===\n", "  2 passing (3ms)\n  1 pending\n", " 2 pass\n 1 skip\n 0 fail\n",
            "test result: ok. 2 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n", "ℹ tests 3\nℹ pass 2\nℹ fail 0\nℹ skipped 1\n",
            "Tests: 3, Assertions: 2, Skipped: 1.\n", "3 examples, 0 failures, 1 pending\n",
            "Ran 3 tests in 0.001s\n\nOK (skipped=1)\n",
        ):
            with self.subTest(output):
                self.assertEqual(summary(output), ("passed", 3, 2, 0, 1))


class TestPythonOutput(unittest.TestCase):
    """TAA-10: on Windows a Python that writes to a pipe uses the ANSI code page, and the runner reads UTF-8."""

    def run_module(self, body):
        with TempProject() as project, mock.patch.object(test_runner, "python_module_available", return_value=False), \
                mock.patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):  # the same on every system
            project.write("test_a.py", "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        " + body + "\n")
            return run_main(test_runner, [str(project.root)])

    def test_accents_arrive_whole(self):
        code, out = self.run_module("print('Ação concluída: não'); self.fail('descrição errada')")
        self.assertEqual(code, 1)
        self.assertIn("Ação concluída: não", out)
        self.assertIn("descrição errada", out)

    def test_a_character_outside_the_code_page_does_not_fail_the_test(self):
        code, out = self.run_module("print('\u2713 ok')")
        self.assertEqual(code, 0, out)


class TestNodeFiles(unittest.TestCase):
    """AUT-09."""

    def run_files(self, files, *extra, reporter=""):
        with TempProject() as project:
            project.write("package.json", json.dumps({"name": "x", "scripts": {"test": "node --test" + reporter}}))
            for name, content in files.items():
                project.write(name, content)
            code, out = run_main(test_runner, [str(project.root), *extra])
        data = json_tail(out)
        return code, data["tests_run"], data["tests_passed"], data.get("reason")

    @unittest.skipUnless(shutil.which("npm"), "npm is not installed")
    def test_a_file_that_tests_nothing_is_no_test(self):
        stub = "// TODO: assert.equal(add(1, 1), 2)\n"
        for reporter in ("", " --test-reporter=spec", " --test-reporter=tap"):
            with self.subTest(reporter):
                self.assertEqual(self.run_files({"a.test.js": stub, "test/b.js": ""}, reporter=reporter), (3, 0, 0, "no tests found"))
                real = {"a.test.js": stub, "test/b.test.js": "require('node:test')('adds', () => {});\n"}
                self.assertEqual(self.run_files(real, reporter=reporter), (0, 1, 1, None))
                script = {"a.test.js": "require('node:assert').equal(1, 1);\n", "b.test.js": "if (1 !== 1) throw new Error('x');\n"}
                self.assertEqual(self.run_files(script, reporter=reporter), (0, 2, 2, None))
        self.assertEqual(self.run_files({"src.js": "module.exports = 1;\n"}, "--paths", "src.js"), (3, 0, 0, "no tests found"))

    @unittest.skipUnless(shutil.which("npm"), "npm is not installed")
    def test_a_test_may_have_the_name_of_a_file(self):
        files = {"a.test.js": "require('node:test')('src/x.js', () => {});\n", "src/x.js": "module.exports = 1;\n"}
        self.assertEqual(self.run_files(files), (0, 1, 1, None))


class TestExitCodeOfAnEmptyRun(unittest.TestCase):
    """AUT-10."""

    def test_another_step_that_fails_is_a_failure(self):
        for output, code in (
            ("No tests found, exiting with code 0\nsrc/a.ts(1,7): error TS2322\n", 2),
            ("No test files found, exiting with code 0\nboom\n", 1),
            ("No tests found, exiting with code 1\nsrc/a.ts(1,7): error TS2322\n", 2),
            ("No tests executed!\nphpstan: 3 errors found\n", 1),
        ):
            with self.subTest(output):
                self.assertEqual(run_result(output, code)["status"], "failed")

    def test_the_runner_without_tests_is_still_skipped(self):
        for output, code, framework in (
            ("No tests found, exiting with code 1\n", 1, "jest"),
            ("No test files found, exiting with code 1\n", 1, "vitest"),
            ("No test files found in shard 1/2\n", 1, "vitest"),
            ("No tests found, exiting with code 0\nNo test files found, exiting with code 1\n", 1, "npm test"),
            ("No tests executed!\n", 1, "phpunit"), ("No tests executed!\n", 1, "pest"),
        ):
            with self.subTest(output):
                result = run_result(output, code, framework)
                self.assertEqual((result["status"], result["error"]), ("skipped", "no tests found"))


class TestNodeCommands(unittest.TestCase):
    def detect(self, scripts, deps=("vitest", "jest"), installed=("vitest", "jest"), provider=True):
        scripts = {"test": scripts} if isinstance(scripts, str) else scripts
        with TempProject() as project, \
                mock.patch.object(test_runner, "local_bin", side_effect=lambda _, name: f"/bin/{name}" if name in installed else None), \
                mock.patch.object(test_runner, "which", side_effect=lambda name: name):
            project.write("package.json", json.dumps({"scripts": scripts, "devDependencies": {name: "1" for name in deps}}))
            if provider:
                project.write("node_modules/@vitest/coverage-v8/package.json", "{}")
            return test_runner.detect_test_framework(project.root)

    def test_coverage_runs_the_script_of_the_project(self):  # AUT-04
        through = ["npm", "test", "--", "--coverage"]
        for scripts, expected in (
            ("jest --config jest.integration.js --runInBand", through),
            ("vitest run --config vitest.e2e.config.ts", through),
            ("vitest run src", through),
            ("cross-env TZ=UTC jest", through),
            ({"test": "npm run unit --", "unit": "vitest run --project e2e"}, through),
            ({"test": "npm run unit", "unit": "vitest run --project e2e"}, None),  # npm would keep --coverage
            ("vitest run --coverage", ["npm", "test"]),  # given twice it is an error in vitest
            ("jest --collectCoverage", ["npm", "test"]),
            ("vitest run --coverage.enabled=false", None),
            ("jest --no-coverage", None),
            ("vitest run && node last.js", None),
        ):
            with self.subTest(scripts):
                info = self.detect(scripts)
                self.assertEqual(info["coverage_cmd"], expected)
                self.assertEqual(info["cmd"], ["npm", "test"])
        self.assertEqual(self.detect("vitest run", provider=False)["coverage_skip_reason"], test_runner.COVERAGE_PROVIDER_MISSING)
        self.assertEqual(self.detect({"build": "x"}, deps=("vitest",))["coverage_cmd"], ["/bin/vitest", "run", "--coverage"])

    @unittest.skipUnless(os.name == "nt" and shutil.which("npm"), "cmd.exe runs .cmd files on Windows only")
    def test_coverage_in_a_folder_with_a_percent_sign(self):  # AUT-04 and AUT-16, with the npm of this machine
        with TempProject(subdir="pct 50% cov") as project:
            project.write("package.json", json.dumps({"scripts": {"test": "jest --config red.js"}, "devDependencies": {"jest": "1"}}))
            project.write("node_modules/.bin/jest.cmd", "@echo off\r\necho args: %*\r\necho Tests:       3 passed, 3 total\r\n")
            code, out = run_main(test_runner, [str(project.root), "--coverage"])
        self.assertEqual((code, json_tail(out)["coverage"]), (0, "collected"), out)
        self.assertRegex(out, r"args: --config red\.js \"?--coverage")

    def test_the_framework_of_the_workspace_root(self):  # AUT-19
        for script in ("vitest run", "npx vitest run", "cross-env CI=1 vitest run"):
            info = self.detect(script, deps=())
            self.assertEqual((info["framework"], info["paths_skip_reason"]), ("vitest", None), script)
        self.assertEqual(self.detect("node --test", deps=())["framework"], "node --test")
        self.assertEqual(self.detect("node tools/jest.js", deps=())["framework"], "npm test")
        self.assertEqual(self.detect("vitest run", deps=(), installed=())["framework"], "npm test")


class TestScope(unittest.TestCase):
    def test_a_folder_of_a_go_project_runs_its_packages(self):  # AUT-11
        with TempProject() as project:
            project.write("pkg/a_test.go", "")
            for path, package in (("pkg", "./pkg/..."), (".", "./..."), ("pkg/a_test.go", "./pkg")):
                cmd = test_runner.scoped_command(["go", "test", "-v", "./..."], "go test", [path], project.root)
                self.assertEqual(cmd, ["go", "test", "-v", package])

    def test_several_files_need_phpunit_10_4(self):  # AUT-14
        paths = ["tests/ATest.php", "tests/BTest.php"]
        with TempProject() as project:
            for version, takes in (("9.6.20", False), ("10.3.5", False), ("v10.4.0", True), ("12.0.1", True)):
                project.write("vendor/composer/installed.json",
                              json.dumps({"packages": [{"name": "phpunit/phpunit", "version": version}]}))
                for framework in ("phpunit", "pest"):
                    with self.subTest(version=version, framework=framework):
                        cmd = test_runner.scoped_command(["php", framework], framework, paths, project.root)
                        self.assertEqual(cmd, ["php", framework, *paths] if takes else None)
                        one = test_runner.scoped_command(["php", framework], framework, paths[:1], project.root)
                        self.assertEqual(one, ["php", framework, paths[0]])

    def test_a_label_of_the_running_line_is_not_a_command(self):  # CMD-05
        for label in (test_runner.UNITTEST_MULTI_LABEL, test_runner.UNITTEST_PATHS_LABEL):
            with TempProject() as project, mock.patch.object(test_runner, "run_external") as run:
                code, out = run_main(test_runner, [str(project.root), "--cmd", f"python -c {label} {{paths}}"])
            self.assertEqual(code, 2, out)
            self.assertIn("run without --cmd", out)
            run.assert_not_called()


class TestOtherSuites(unittest.TestCase):
    """AUT-05."""

    PYTHON = {"requirements.txt": "requests\n", "tests/test_a.py": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"}
    PHP = {"composer.json": json.dumps({"require-dev": {"phpunit/phpunit": "^11"}}), "vendor/bin/phpunit": ""}

    def suites(self, files, script="node --test"):
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name):
            project.write("package.json", json.dumps({"scripts": {"test": script}}))
            for name, content in files.items():
                project.write(name, content)
            return test_runner.detect_test_framework(project.root)["other_suites"]

    def test_a_suite_of_another_stack_is_named(self):
        go = {"go.mod": "module x\n", "pkg/a_test.go": ""}
        rust = {"Cargo.toml": "", "src/lib.rs": "#[cfg(test)]\nmod t {\n    #[test]\n    fn a() {}\n}\n"}
        for files, expected in ((self.PHP, ["phpunit"]), (self.PYTHON, ["unittest"]), (go, ["go test"]), (rust, ["cargo test"]),
                                ({**self.PHP, **self.PYTHON}, ["phpunit", "unittest"])):
            with self.subTest(expected):
                self.assertEqual(self.suites(files), expected)

    def test_a_stack_without_tests_or_that_the_script_runs_is_not(self):
        self.assertEqual(self.suites({}), [])
        self.assertEqual(self.suites({"requirements.txt": "mkdocs\n", "composer.json": "{}", "go.mod": "", "Cargo.toml": "",
                                      "src/lib.rs": "fn a() {}\n", "App.csproj": "<Project/>", "pom.xml": ""}), [])
        for script in ("node --test && php vendor/bin/phpunit", "vitest run && composer test", "npm run php && php artisan test"):
            self.assertEqual(self.suites(self.PHP, script), [], script)
        self.assertEqual(self.suites(self.PYTHON, "node --test && python -m unittest"), [])

    def test_the_run_says_so(self):
        done = audit_common.CommandResult(0, "ℹ tests 2\nℹ pass 2\nℹ fail 0\n", "", False)
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name), \
                mock.patch.object(test_runner, "run_external", return_value=done):
            project.write("package.json", json.dumps({"scripts": {"test": "node --test"}}))
            for name, content in self.PHP.items():
                project.write(name, content)
            code, out = run_main(test_runner, [str(project.root)])
            declared_code, declared = run_main(test_runner, [str(project.root), "--cmd", "node --test"])
        self.assertEqual((code, json_tail(out)["suites_not_run"]), (0, ["phpunit"]))
        self.assertRegex(out, r"(?m)^SKIPPED \(phpunit suite found, ")  # the orchestrators copy this line
        self.assertIn("[PASS] All tests passed (not run: phpunit)", out)
        self.assertEqual(declared_code, 0)
        self.assertNotIn("phpunit", declared)


class TestPlaywrightRunner(unittest.TestCase):
    NODE = shutil.which("node")

    def accessibility(self, *elements):
        def evaluate(script):
            done = subprocess.run([self.NODE, "-e", FAKE_PAGE % script, json.dumps(elements)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)

        page = mock.MagicMock(url="http://localhost:9/")
        page.goto.return_value = mock.Mock(status=200, headers={"content-type": "text/html"})
        page.title.return_value = "Home"
        page.evaluate.side_effect = evaluate
        browser = mock.MagicMock()
        browser.new_context.return_value.new_page.return_value = page
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser):
            return playwright.run_test("http://localhost:9/", False, True, 30000)["accessibility"]

    @unittest.skipUnless(NODE, "Node.js is not on PATH")
    def test_only_submit_and_reset_name_themselves(self):  # AUT-13
        for kind, attrs, missing in (
            ("button", {}, 1), ("button", {"value": " "}, 1), ("button", {"value": "Go"}, 0), ("button", {"aria-label": "Go"}, 0),
            ("submit", {}, 0), ("reset", {}, 0), ("image", {}, 1), ("image", {"alt": "Go"}, 0),
        ):
            with self.subTest(kind=kind, attrs=attrs):
                found = self.accessibility({"tag": "input", "type": kind, "attrs": attrs})
                self.assertEqual(found["inputs_without_label"], missing)

    @unittest.skipUnless(NODE, "Node.js is not on PATH")
    def test_an_image_that_is_not_shown_needs_no_alt(self):  # AUT-15
        hidden = ({"tag": "img", "shown": False}, {"tag": "img", "inside": ['[aria-hidden="true"]']})
        found = self.accessibility(*hidden, {"tag": "img", "attrs": {"alt": ""}})
        self.assertEqual((found["images_total"], found["images_without_alt"]), (3, 0))
        self.assertEqual(self.accessibility(*hidden, {"tag": "img"})["images_without_alt"], 1)

    def test_missing_system_libraries_are_not_a_missing_browser(self):  # AUT-22
        self.assertFalse(playwright.browser_missing(
            "Host system is missing dependencies to run browsers.\nPlease install them with the following command:\n\n"
            "    sudo npx playwright install-deps\n"))
        for message in ("Executable doesn't exist at /x/chrome\nPlease run the following command:\n    playwright install\n",
                        "Chromium distribution 'chrome' is not found at /opt/google/chrome/chrome\nRun \"playwright install chrome\"",
                        "Please run: playwright install"):
            self.assertTrue(playwright.browser_missing(message), message)


if __name__ == "__main__":
    unittest.main()
