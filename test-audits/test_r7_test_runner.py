"""R7: test_runner.py findings of the 1.5.2 audit (AUD-01, 04, 06 to 09, 11, 13 to 16, 22, 25, 27).

* AUD-01, AUD-15: npm 12 announces scripts as ``npm notice run ...`` (npm 11: ``> ...``), and the
  counts were read from the whole output: what ``pretest`` printed made ``"test": "echo ok"`` PASS.
* AUD-06, AUD-16: red Jasmine, Karma, Bun, Deno and generic outputs with exit 0 were PASS, Go
  packages without tests too; log lines and test titles with "1 failed" were FAIL.
* AUD-07, AUD-22: ``#`` cut the declared command; ``--filter={paths}`` reached it as is.
* AUD-04, AUD-08: the framework came from the dependencies, not from the test script.
* AUD-09: ``--paths`` with unittest lost the ``sys.path`` of discovery.
* AUD-13, AUD-14: Python projects without a manifest; pytest used only because it is installed.
* AUD-11, AUD-25, AUD-27: ``--log`` to a folder, xfail-only runs, the skipped JSON, ``%`` in the
  project path.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

audit_common = load_audit("audit_common")
test_runner = load_audit("test_runner")

NODE_GREEN = "ℹ tests 2\nℹ pass 2\nℹ fail 0\n"
CASE = "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        {}\n"


def run_result(output: str, returncode: int = 0, framework: str = "npm test"):
    done = audit_common.CommandResult(returncode, output, "", False)
    with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
        return test_runner.run_tests(["fake"], project.root, framework=framework)


def status(output: str, returncode: int = 0) -> str:
    return run_result(output, returncode)["status"]


def json_tail(out: str) -> dict:
    return json.loads(out[out.rindex("\n{") + 1:])


class TestNpmHooks(unittest.TestCase):
    """AUD-01 and AUD-15."""

    BANNERS = tuple(text.format for text in (
        "> app@1.0.0 {0}\n> {1}\n\n",                          # npm 7 to 11
        "> {0}\n> {1}\n\n",                                    # the same, package.json without a name
        "> app@1.0.0 {0} /home/me/app\n> {1}\n\n",             # npm 6, pnpm
        "npm notice run app@1.0.0 {0}\nnpm notice run {1}\n",  # npm 12
        "npm notice run @me/app@1.0.0 {0}\nnpm notice run {1}\n",
        "npm notice run {0}\nnpm notice run {1}\n",
    ))

    def test_hook_output_is_not_a_test_result(self):
        for banner in self.BANNERS:
            for printed in ("✓ lint ok\n", "12 passed\n", "Tests:       12 passed, 12 total\n"):
                for command in ("node l.js", "cargo test", "yarn test"):  # "> cargo test" starts no script
                    before = banner("pretest", command) + printed + banner("test", "echo ok") + "ok\n"
                    after = banner("test", "echo ok") + "ok\n" + banner("posttest", command) + printed
                    self.assertEqual((status(before), status(after)), ("skipped", "skipped"), printed)

    def test_echoed_command_line_is_not_a_test_result(self):
        for banner in self.BANNERS:
            result = run_result(banner("test", 'node build.js --label "run 3 tests" "4 passed"') + "done\n")
            self.assertEqual((result["status"], result["error"]), ("skipped", test_runner.NO_TEST_RESULT))
        self.assertEqual(status('$ node build.js --label "run 3 tests"\ndone\n'), "skipped")  # yarn, bun

    def test_results_of_the_test_script_still_count(self):
        for banner in self.BANNERS:
            hook = banner("pretest", "node l.js") + "✓ lint ok\n"
            self.assertEqual(status(hook + banner("test", "node t.js") + "  ✓ adds numbers\n"), "passed")
            result = run_result(hook + "9 passed\n" + banner("test", "node --test") + NODE_GREEN)
            self.assertEqual((result["status"], result["tests_run"]), ("passed", 2))

    def test_failure_in_a_hook_still_fails(self):
        for banner in self.BANNERS:
            for red in ("  2 failing\n", "2 failed, 1 passed\n"):
                output = banner("pretest", "node l.js") + red + banner("test", "node --test") + NODE_GREEN
                self.assertEqual(status(output), "failed", red)

    def test_npm_is_asked_to_announce_each_script(self):
        # npm 12 hides the banner under loglevel=warn; npm 11 always prints it, so the real one below may not notice.
        done = audit_common.CommandResult(0, "ok\n", "", False)
        with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done) as run:
            test_runner.run_tests(["npm", "test"], project.root, framework="npm test")
        self.assertEqual(run.call_args.kwargs["env"].get("npm_config_loglevel"), "notice")

    @unittest.skipUnless(shutil.which("npm"), "npm is not installed")
    def test_installed_npm(self):
        # The npm of this machine, whatever its banner; "loglevel=warn" hides the one of npm 12.
        package = {"name": "app", "version": "1.0.0", "scripts": {"pretest": "echo 12 passed", "test": "echo ok"}}
        for npmrc in ("", "loglevel=warn\n"):
            with self.subTest(npmrc=npmrc), TempProject() as project:
                project.write("package.json", json.dumps(package))
                project.write(".npmrc", npmrc)
                code, out = run_main(test_runner, [str(project.root)])
                self.assertEqual(code, 3, out)
                package_green = dict(package, scripts={"pretest": "echo lint", "test": "echo 3 passed"})
                project.write("package.json", json.dumps(package_green))
                code, out = run_main(test_runner, [str(project.root)])
                self.assertEqual((code, json_tail(out)["tests_run"]), (0, 3), out)


class TestGenericEvidence(unittest.TestCase):
    """AUD-06 and AUD-16: every output here comes with exit 0."""

    RED = {
        "jasmine": "Started\n..FF.\n\n5 specs, 2 failures\nFinished in 0.01 seconds\n",
        "jasmine pending": "3 specs, 1 failure, 1 pending spec\n",
        "karma": "Chrome 120 (Linux): Executed 5 of 5 (2 FAILED) (0.01 secs / 0.005 secs)\n",
        "karma error": "Chrome 120 (Linux): Executed 3 of 5 ERROR (0.01 secs / 0.005 secs)\n",
        "bun": "bun test v1.2.0\n\n 2 pass\n 1 fail\n 3 expect() calls\nRan 3 tests across 1 file. [12.00ms]\n",
        "red then green": "2 failed, 1 passed\n0 failed, 3 passed\n",
        "deno red then green": "FAILED | 1 passed | 2 failed (12ms)\n\nok | 3 passed | 0 failed (10ms)\n",
        "deno red then node": "FAILED | 1 passed | 2 failed (12ms)\n" + NODE_GREEN,
        "vitest broken file": " Test Files  1 failed | 2 passed (3)\n      Tests  2 passed (2)\n",
        "ExUnit": "5 tests, 2 failures\n",
        "XCTest": "Executed 5 tests, with 2 failures (0 unexpected) in 0.01 (0.02) seconds\n",
        "JUnit 4": "Tests run: 3,  Failures: 1\n",
        "checks": "3 checks passed\n2 checks failed\n",
        "marks": "✓ adds\n✖ subtracts\n",
        "PASS and FAIL lines": "PASS adds two numbers\nFAIL subtracts two numbers\n",
        # The formats that the lookahead first proposed for AUD-16 turned into a pass or a skip.
        "colon": "3 passed\n2 failed:\n  a\n  b\n",
        "exclamation": "3 passed, 2 failed!\n",
        "dash": "2 failed - 3 passed\n",
        "tests colon": "2 tests failed:\n3 tests passed\n",
        "slash": "2 failed / 3 passed\n",
        "and": "3 passed and 2 failed\n",
        "no separator": "3 passed 2 failed\n",
        "out of": "1 failed out of 4\n",
        "noun": "3 passed\n2 failed tests in the login module\n",
        "noun, more words": "3 passed\n2 failed integration tests\n",
        "same line sentence": "5 passed, 2 failed modules of the app\n",
        "worded summary": "3 passed remote module checks\n2 failed remote module checks\n",
        "worded summary without a test noun": "3 passed remote modules\n2 failed remote modules\n",
        "check mark summary": "✔ Finished: 3 passed, 2 failed\n",
        "ava": "  ✔ a\n  ✘ [fail]: b Test failed via `t.fail()`\n  ─\n\n  1 test failed\n",
        "playwright": "  ok 1 a.spec.js:2:1 › a (0ms)\n  x  2 a.spec.js:3:1 › b (3ms)\n\n  1 failed\n"
                      "    a.spec.js:3:1 › b ────\n  1 passed (322ms)\n",
        "playwright then node": "  1 failed\n    a.spec.js:3:1 › b ────\n  1 passed (322ms)\n" + NODE_GREEN,
        "cucumber": "3 scenarios (1 failed, 2 passed)\n9 steps (1 failed, 2 skipped, 6 passed)\n",
        "pytest": "===== 1 failed, 2 passed, 1 warning in 61.10s (0:01:01) =====\n" + NODE_GREEN,
        "pytest errors": "2 passed, 1 error in 0.50s\n" + NODE_GREEN,
        "pytest subtests": "2 failed, 1 passed, 2 subtests passed in 0.05s\n" + NODE_GREEN,
        "jest file": "FAIL src/a.test.js\n" + NODE_GREEN,
        "jest project": "FAIL unit src/a.test.js (5.1 s)\n" + NODE_GREEN,
        "go package": "FAIL\tapp\t0.01s\n" + NODE_GREEN,
        "go build": "FAIL\tapp [build failed]\nok  \tapp/b\t0.01s\n",
    }
    GREEN = {
        "jasmine": "5 specs, 0 failures\n",
        "jasmine pending": "2 specs, 0 failures, 1 pending spec\n",
        "karma": "Chrome 120 (Linux): Executed 5 of 5 SUCCESS (0.01 secs / 0.005 secs)\nTOTAL: 5 SUCCESS\n",
        "bun": " 3 pass\n 0 fail\n 3 expect() calls\nRan 3 tests across 1 file. [12.00ms]\n",
        "deno": "ok | 3 passed | 0 failed (10ms)\n",
        "go": "ok  \tpkg/a\t0.003s\nok  \tpkg/b\t0.003s [no tests to run]\n",
        "and": "5 passed and 0 failed\n",
        "no separator": "5 passed 0 failed\n",
        "colon": "Result: 5 passed: all good\n",
        "ExUnit": "5 tests, 0 failures\n",
        "JUnit 5": "[         3 tests successful      ]\n[         0 tests failed          ]\n",
        "eslint warnings": "✖ 3 problems (0 errors, 3 warnings)\n\n✓ adds\n",
        # AUD-16: words of the application, not results.
        "log line, go": "3 failed retries simulated\nok  \tpkg\t0.003s\n",
        "log line, TAP": "1 failed login attempt recorded\nok 1 - login\n",
        "log line, node": "3 errors fixed in 2 files\n" + NODE_GREEN,
        "FAIL log line, node": "FAIL fast mode enabled\n" + NODE_GREEN,
        "log line, playwright": "1 failed login attempt recorded\n  2 passed (594ms)\n",
        # Titles of passing tests (real AVA and Playwright outputs).
        "ava title": "  ✔ shows 1 failed login attempt\n  ✔ c\n  ─\n\n  2 tests passed\n  1 test skipped\n",
        "ava short title": "  ✔ shows 1 failed login\n  ─\n\n  1 test passed\n",
        "playwright title": "  ok 1 a.spec.js:2:1 › shows 2 failed (0ms)\n  ✓  2 a.spec.js:3:1 › 3 failed (0ms)\n\n  2 passed (1s)\n",
        "playwright flaky": "  x  1 g.spec.js:4:1 › flaky (5ms)\n  ok 2 g.spec.js:4:1 › flaky (retry #1) (3ms)\n\n"
                            "      3 | test(\"shows 2 failed\",()=>{});\n    > 4 | test(\"flaky\",()=>{});\n\n  1 flaky\n"
                            "    g.spec.js:4:1 › flaky ────\n  2 passed (594ms)\n",
        "TAP title": "ok 1 - reports 2 failed\nok 2 - reports 2 checks failed\n",
    }

    def test_red_output_is_never_a_pass(self):
        for name, output in self.RED.items():
            with self.subTest(name):
                self.assertEqual(status(output), "failed")

    def test_green_output_passes(self):
        for name, output in self.GREEN.items():
            with self.subTest(name):
                result = run_result(output)
                self.assertEqual((result["status"], result["tests_failed"]), ("passed", 0), result["error"])

    def test_counts_are_added_up(self):
        for output, expected in (
            ("2 failed, 1 passed\n0 failed, 3 passed\n", (6, 4, 2)),
            (" 2 pass\n 1 skip\n 1 fail\n", (4, 2, 1)),
            ("5 specs, 2 failures, 1 pending spec\n", (5, 2, 2)),
            ("3 scenarios (3 passed)\n9 steps (9 passed)\n", (3, 3, 0)),
            ("===== 1 passed, 1 skipped, 2 subtests passed in 0.01s =====\n", (2, 1, 0)),
        ):
            with self.subTest(output):
                result = run_result(output)
                self.assertTrue(result["counts_parsed"])
                self.assertEqual((result["tests_run"], result["tests_passed"], result["tests_failed"]), expected)

    def test_output_without_any_executed_test_is_skipped(self):
        for output, reason in (
            ("ok  \tpkg\t0.003s [no tests to run]\n", "no tests found"),
            ("testing: warning: no tests to run\nPASS\nok  \tpkg\t0.003s [no tests to run]\n", "no tests found"),
            (" 0 pass\n 3 skip\n 0 fail\nRan 3 tests across 1 file. [5.00ms]\n", "all tests were skipped (3 skipped, 0 passed)"),
            ("1 spec, 0 failures, 1 pending spec\n", "all tests were skipped (1 skipped, 0 passed)"),
            ("0 specs, 0 failures\n", "no tests found"),
        ):
            with self.subTest(output):
                result = run_result(output)
                self.assertEqual((result["status"], result["error"]), ("skipped", reason))

    def test_long_lines_are_read_in_linear_time(self):
        started = time.monotonic()
        for line in (" " * 200000 + "x", "12 tests " * 40000, "1 passed, " * 30000, "ok 1 " * 50000, "Executed 1 of 2 " * 20000):
            run_result(line + "\n")
        self.assertLess(time.monotonic() - started, 20)  # under a second; minutes when a pattern backtracks

    def test_missing_test_files_do_not_hide_a_failure(self):
        nothing = "No test files found, exiting with code 1\n"
        self.assertEqual(status(nothing, 1), "skipped")
        self.assertEqual(status("FAIL src/a.test.js\n" + nothing, 1), "failed")

    def test_expected_failures_alone_are_skipped_with_their_own_reason(self):  # AUD-25 (e)
        for output in ("Ran 1 test in 0.000s\n\nOK (expected failures=1)\n",
                       "===== 1 xfailed in 0.03s =====\n",
                       " Test Files  1 passed (1)\n      Tests  1 expected fail (1)\n"):
            with self.subTest(output):
                result = run_result(output)
                self.assertEqual((result["status"], result["error"]),
                                 ("skipped", "no test passed (1 expected failure(s), 0 skipped)"))
        self.assertEqual(run_result("===== 1 xpassed in 0.03s =====\n")["error"], "no test passed")
        self.assertEqual(status("===== 1 passed, 1 xfailed in 0.03s =====\n"), "passed")


class TestDeclaredCommand(unittest.TestCase):
    def test_hash_does_not_cut_the_command(self):  # AUD-07
        self.assertEqual(test_runner.parse_command("mvn -Dtest=MyTest#testOne verify")[1],
                         ["mvn", "-Dtest=MyTest#testOne", "verify"])
        self.assertEqual(test_runner.parse_command("dotnet test src/C#/App.sln --q")[1],
                         ["dotnet", "test", "src/C#/App.sln", "--q"])

    def test_paths_token_inside_a_word_is_a_usage_error(self):  # AUD-22
        with TempProject() as project:
            for command in ("node a.js --filter={paths}", "FILES={paths} node a.js", "node a.js tests/{paths}"):
                with self.subTest(command):
                    code, out = run_main(test_runner, [str(project.root), "--cmd", command])
                    self.assertEqual(code, 2, out)
                    self.assertIn("must be a word of its own", out)
        for command in ("node a.js {paths}", 'node a.js --filter "{paths}"'):
            self.assertIn("{paths}", test_runner.parse_command(command)[1])

    def test_log_to_a_folder_is_refused_before_the_run(self):  # AUD-11
        with TempProject() as project, mock.patch.object(test_runner, "run_external") as run:
            code, out = run_main(test_runner, [str(project.root), "--cmd", "node a.js", "--log", str(project.root)])
        self.assertEqual(code, 2, out)
        run.assert_not_called()


class TestNodeScript(unittest.TestCase):
    """AUD-04 and AUD-08."""

    def detect(self, scripts, deps=("vitest", "jest"), installed=("vitest", "jest"), node_modules=True, on_path=("npm", "node")):
        def local_bin(_project, name):
            return f"/bin/{name}" if name in installed else None

        with TempProject() as project, mock.patch.object(test_runner, "local_bin", side_effect=local_bin), \
                mock.patch.object(test_runner, "which", side_effect=lambda name: name if name in on_path else None):
            scripts = {"test": scripts} if isinstance(scripts, str) else scripts
            project.write("package.json", json.dumps({"scripts": scripts, "devDependencies": {name: "1" for name in deps}}))
            if node_modules:
                (project.root / "node_modules").mkdir()
            info = test_runner.detect_test_framework(project.root)
            info["scoped"] = None if info.get("paths_skip_reason") or not info["cmd"] else test_runner.scoped_command(
                info["cmd"], info["framework"], ["a.test.js"], project.root)
        return info

    def test_the_script_decides_the_framework(self):
        info = self.detect("node --test", installed=(), node_modules=False)  # jest and vitest not installed
        self.assertEqual((info["framework"], info["cmd"]), ("node --test", ["npm", "test"]))
        info = self.detect("node --test")
        self.assertEqual((info["framework"], info["scoped"]), ("node --test", ["npm", "test", "--", "a.test.js"]))
        self.assertIsNone(info["coverage_cmd"])
        self.assertEqual(self.detect("jest")["framework"], "jest")
        self.assertEqual(self.detect("node node_modules/jest/bin/jest.js")["framework"], "jest")

    def test_missing_framework_is_skipped_when_the_script_needs_it(self):
        for scripts in ("vitest run && node last.js", "cross-env CI=1 vitest run", "npm test --workspaces",
                        {"test": "npm run test:unit", "test:unit": "vitest run"}):
            with self.subTest(scripts):
                info = self.detect(scripts, deps=("vitest",), installed=(), node_modules=False, on_path=("npm", "node", "cross-env"))
                self.assertIsNone(info["cmd"])
                self.assertIn("vitest is not installed", info["skip_reason"])

    def test_files_go_only_to_a_script_that_is_one_framework_command(self):
        files = ["npm", "test", "--", "a.test.js"]
        jest_files = ["npm", "test", "--", "--runTestsByPath", "a.test.js"]
        for scripts, expected in (
            ("vitest run", files),
            ("vitest run --config vite.config.ts --coverage.enabled=false", files),
            ("CI=1 vitest run", files),
            ("cross-env CI=1 vitest run", files),
            ({"test": "npm run test:unit", "test:unit": "vitest run"}, files),
            ("jest --config jest.config.js", jest_files),
            ("jest src", jest_files),  # --runTestsByPath replaces the pattern
            ({"test": "npm run test:unit --", "test:unit": "jest"}, jest_files),
            ("vitest run && node last.js", None),
            ("vitest run; node last.js", None),
            ("vitest run | tee log.txt", None),
            ("tsc && vitest run", None),
            ("vitest run src", None),  # vitest would add the file to the folder
            ({"test": "npm run test:unit src", "test:unit": "vitest run"}, None),
            ({"test": "npm run test:unit", "test:unit": "jest"}, None),  # npm would keep --runTestsByPath
            ({"test": "npm run test:unit && npm run e2e", "test:unit": "vitest run", "e2e": "node e.js"}, None),
        ):
            with self.subTest(scripts):
                info = self.detect(scripts, on_path=("npm", "node", "cross-env", "tee", "tsc"))
                self.assertEqual(info["scoped"], expected)

    def test_full_suite_is_reported_for_a_chained_script(self):
        done = audit_common.CommandResult(0, "      Tests  2 passed (2)\n", "", False)
        with TempProject() as project, mock.patch.object(test_runner, "local_bin", return_value="vitest"), \
                mock.patch.object(test_runner, "which", return_value="npm"), \
                mock.patch.object(test_runner, "run_external", return_value=done) as run:
            project.write("package.json", json.dumps({
                "scripts": {"test": "vitest run && node last.js"}, "devDependencies": {"vitest": "1"}}))
            project.write("a.test.js", "")
            code, out = run_main(test_runner, [str(project.root), "--paths", "a.test.js", "--coverage"])
        self.assertEqual(code, 0, out)
        self.assertEqual(run.call_args.args[0], ["npm", "test"])  # coverage would leave last.js out
        self.assertEqual(json_tail(out)["scope"], "full suite")
        self.assertIn("vitest alone", json_tail(out)["paths_ignored"])

    def test_tool_that_waits_for_the_install_is_skipped(self):  # AUD-04
        info = self.detect("mocha", deps=("mocha",), installed=(), node_modules=False)
        self.assertIsNone(info["cmd"])
        self.assertIn("mocha is not in node_modules/.bin or on PATH", info["skip_reason"])
        hook = {"pretest": "eslint .", "test": "node --test"}
        self.assertIn("eslint is not in", self.detect(hook, deps=("eslint",), node_modules=False)["skip_reason"])
        # Declared later than the last install.
        self.assertIsNone(self.detect("mocha", deps=("mocha",), installed=())["cmd"])
        for script, deps, node_modules in (
            ("mocha", (), False),              # nothing declared: the script itself is broken, FAIL
            ("mocah", ("mocha",), True),       # a typo with the packages installed, FAIL
            ("echo ok && node t.js", ("mocha",), False),
            ("cd app && mocha", ("husky",), False),
            ("./run-tests.sh", ("husky",), False),
        ):
            with self.subTest(script):
                self.assertEqual(self.detect(script, deps=deps, installed=(), node_modules=node_modules)["cmd"], ["npm", "test"])


class TestUnittestPaths(unittest.TestCase):
    """AUD-09."""

    def run_paths(self, files, *paths):
        with TempProject() as project, mock.patch.object(test_runner, "python_module_available", return_value=False), \
                mock.patch.object(test_runner, "project_python", return_value=sys.executable):
            project.write("requirements.txt", "")
            for name, content in files.items():
                project.write(name, content)
            code, out = run_main(test_runner, [str(project.root), "--paths", *paths])
        return code, out, json_tail(out)

    def test_sibling_module_is_found_as_in_the_full_suite(self):
        test = "import helpers\n" + CASE
        files = {"tests/helpers.py": "VALUE = 'tests'\n", "test/helpers.py": "VALUE = 'test'\n",
                 "tests/test_a.py": test.format("self.assertEqual(helpers.VALUE, 'tests')"),
                 "tests/test_b.py": test.format("self.fail('not selected')"),
                 "test/test_c.py": test.format("self.assertEqual(helpers.VALUE, 'test')")}
        code, out, data = self.run_paths(files, "tests/test_a.py")
        self.assertEqual((code, data["tests_run"], data["scope"]), (0, 1, "paths"), out)
        code, out, data = self.run_paths(files, "tests/test_a.py", "test/test_c.py")  # one process per start
        self.assertEqual((code, data["tests_run"]), (0, 2), out)
        code, out, data = self.run_paths(files, "tests/test_a.py", "tests/test_b.py")
        self.assertEqual((code, data["tests_passed"], data["tests_failed"]), (1, 1, 1), out)

    def test_packages_keep_their_dotted_name(self):
        files = {"tests/__init__.py": "", "tests/helpers.py": "VALUE = 1\n", "tests/unit/__init__.py": "",
                 "tests/unit/test_a.py": "from ..helpers import VALUE\n" + CASE.format("self.assertEqual(VALUE, 1)")}
        code, out, data = self.run_paths(files, "tests/unit/test_a.py")
        self.assertEqual((code, data["tests_run"]), (0, 1), out)
        nested = {f"src/{name}": content for name, content in files.items()}
        code, out, data = self.run_paths(nested, "src/tests/unit/test_a.py")
        self.assertEqual((code, data["tests_run"]), (0, 1), out)

    def test_module_that_cannot_be_imported_fails(self):
        code, out, data = self.run_paths({"tests/test_a.py": "import nope_nope\n"}, "tests/test_a.py")
        self.assertEqual((code, data["status"]), (1, "failed"), out)


class TestPythonDetection(unittest.TestCase):
    """AUD-13 and AUD-14."""

    GREEN = CASE.format("pass")

    def detect(self, files, pytest_installed, tools=()):
        def available(module, _python=None):
            return pytest_installed and module == "pytest"

        with TempProject() as project, mock.patch.object(test_runner, "python_module_available", side_effect=available), \
                mock.patch.object(test_runner, "which", side_effect=lambda name: name if name in tools else None):
            for name, content in files.items():
                project.write(name, content)
            return test_runner.detect_test_framework(project.root)

    def test_projects_without_a_manifest_are_detected(self):
        function = "def test_ok():\n    assert True\n"
        for files, installed, missing in (
            ({"conftest.py": "", "tests/test_a.py": function}, "pytest", None),
            ({"requirements-dev.txt": "pytest\n", "tests/test_a.py": function}, "pytest", None),
            ({"Pipfile": '[dev-packages]\npytest = "*"  # runner\n', "test_a.py": function}, "pytest", None),
            ({"tests/test_a.py": self.GREEN}, "unittest", "unittest"),
            ({"tests/unit/test_a.py": self.GREEN}, "unittest", "unittest"),
            ({"Pipfile": '[packages]\nrequests = "*"\n', "tests.py": self.GREEN}, "unittest", "unittest"),
        ):
            with self.subTest(list(files)):
                info = self.detect(files, pytest_installed=True)
                self.assertEqual((info["framework"], info["type"]), (installed, "python"))
                info = self.detect(files, pytest_installed=False)
                self.assertEqual(info["framework"] if info["cmd"] else None, missing)
        self.assertEqual(self.detect({"README.md": ""}, True)["skip_reason"], "no test framework detected")
        found = self.detect({"package.json": json.dumps({"scripts": {"test:watch": "a", "test:unit:watch": "a", "test:watchAll": "a", "test:inspect": "a", "test:db": "a", "test:unit": "node --test", "test:e2e": "playwright test", "test:e2e-ui": "a"}})}, True)
        self.assertIsNone(found["cmd"])
        self.assertIn('no test script, but has test:db, test:unit, test:e2e: run each one that is a test suite with --cmd "npm run <name>"', found["skip_reason"])

    def test_python_files_without_a_manifest_do_not_hide_another_stack(self):
        files = {"go.mod": "module x\n", "tests/test_e2e.py": self.GREEN}
        self.assertEqual(self.detect(files, True, tools=("go",))["framework"], "go test")
        files["requirements.txt"] = "requests\n"
        self.assertEqual(self.detect(files, True, tools=("go",))["type"], "python")  # as before

    def test_unittest_project_does_not_depend_on_an_installed_pytest(self):
        files = {"requirements.txt": "requests\n", "tests.py": CASE.format("self.fail('red')"), "test_b.py": self.GREEN}
        for pytest_installed in (True, False):
            self.assertEqual(self.detect(files, pytest_installed)["framework"], "unittest")

    def test_undeclared_pytest_tests_still_run_with_pytest(self):
        manifest = {"requirements.txt": "requests\n"}
        widened = ["-m", "pytest", "-v", "-o", "python_files=test*.py *_test.py"]  # tests.py is not hidden
        for files in (
            {"test_a.py": "def test_ok():\n    assert True\n"},
            {"test_a.py": "class TestA:\n    def test_ok(self):\n        assert True\n"},
            {"a_test.py": self.GREEN},                  # unittest reads test*.py only
            {"app/core/test_a.py": self.GREEN},         # its discovery enters packages only
        ):
            with self.subTest(files):
                self.assertEqual(self.detect({**manifest, **files}, True)["cmd"][1:], widened)
                self.assertEqual(self.detect({**manifest, **files}, False)["framework"], "unittest")
        # A module that imports pytest cannot run without it: SKIPPED, not a FAIL.
        imported = {**manifest, "test_a.py": "import pytest\n" + self.GREEN}
        self.assertEqual(self.detect(imported, True)["cmd"][1:], widened)
        self.assertIn("pytest is not installed", self.detect(imported, False)["skip_reason"])
        # Another folder's tests are not the project's.
        other = {**manifest, "test_a.py": self.GREEN, "venv/lib/test_x.py": "import pytest\n", "tests/fixtures/test_y.py": "import pytest\n"}
        self.assertEqual(self.detect(other, True)["framework"], "unittest")
        self.assertEqual(self.detect({"pytest.ini": "[pytest]\n", "test_a.py": self.GREEN}, True)["cmd"][1:], ["-m", "pytest", "-v"])


class TestSkippedRuns(unittest.TestCase):
    def test_json_without_a_command_has_every_key_of_a_run(self):  # AUD-25 (d)
        done = audit_common.CommandResult(1, "1 failed\n", "", False)
        with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
            _, out = run_main(test_runner, [str(project.root), "--cmd", f'"{sys.executable}" t.py'])
            ran = json_tail(out)
            code, out = run_main(test_runner, [str(project.root)])
            skipped = json_tail(out)
        self.assertEqual(code, 3)
        self.assertEqual(set(ran), set(skipped))
        self.assertIsNone(skipped["scope"])

    @unittest.skipUnless(os.name == "nt", "cmd.exe runs .cmd files on Windows only")
    def test_percent_in_the_project_folder_is_skipped(self):  # AUD-27
        with TempProject(subdir="x100%y!") as project:
            project.write("package.json", json.dumps({"devDependencies": {"vitest": "1"}}))
            project.write("node_modules/.bin/vitest.cmd", "@echo off\r\n")
            project.write("a.test.js", "")
            for extra in ([], ["--paths", "a.test.js"]):
                code, out = run_main(test_runner, [str(project.root), *extra])
                self.assertEqual(code, 3, out)
                self.assertIn("use a project folder without these characters", json_tail(out)["reason"])


if __name__ == "__main__":
    unittest.main()
