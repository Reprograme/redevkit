"""R9: test_runner.py, findings NV-TST-1 to NV-TST-5 and AUT-08.

The outputs follow the source of each tool (Catch2 catch_reporter_helpers.cpp, cmCTestTestHandler.cxx, Boost.Test
plain_report_formatter.ipp, Nette ConsolePrinter.php, shunit2, Bazel TerminalTestResultNotifier.java, kaocha report.clj,
atoum result/cli.php, dart test expanded.dart and compact.dart, TAP::Formatter::Base, Behat i18n.php, gotestsum summary.go,
trial reporter.py, Next.js output/log.ts, Playwright webServerPlugin.ts); CTest 4.5, shunit2 and trial also ran.
"""
from __future__ import annotations

import json
import shutil
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

audit_common = load_audit("audit_common")
test_runner = load_audit("test_runner")

SKIPPED_BY_CTEST = "\nTotal Test time (real) =   0.04 sec\n\nThe following tests did not run:\n\t  2 - sk (Skipped)\n\t  3 - dis (Disabled)\n"
PROVE = "Files={}, Tests={},  1 wallclock secs ( 0.03 usr  0.01 sys +  0.05 cusr  0.02 csys =  0.11 CPU)\nResult: {}\n"
DONE = "\nDONE {} in 0.012s\n"
BAZEL = "INFO: Build completed successfully, 3 total actions\n//app:a_test    {}\n\nExecuted {}.\n"


def run_result(output: str, returncode: int = 0):
    done = audit_common.CommandResult(returncode, output, "", False)
    with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
        return test_runner.run_tests(["fake"], project.root, framework="npm test")


def summary(output: str):
    result = run_result(output)
    return (result["status"], *(result[f"tests_{key}"] for key in ("run", "passed", "failed", "skipped")))


class TestGreenSuites(unittest.TestCase):
    """NV-TST-3: a green suite of these runners was SKIPPED."""

    COUNTED = {
        "Catch2": ("Randomness seeded to: 1\n" + "=" * 79 + "\nAll tests passed (3 assertions in 2 test cases)\n\n", (2, 2, 0, 0)),
        "Catch2, one": ("All tests passed (1 assertion in 1 test case)\n", (1, 1, 0, 0)),
        "Catch2 with a skip": ("test cases: 3 | 2 passed | 1 skipped\nassertions: 4 | 4 passed\n", (3, 2, 0, 1)),
        "CTest 3": ("1/2 Test #1: a ....   Passed    0.01 sec\n\n100% tests passed, 0 tests failed out of 2\n", (2, 2, 0, 0)),
        "CTest 4": ("\n100% tests passed out of 2\n" + SKIPPED_BY_CTEST, (2, 1, 0, 1)),
        "Nette": ("PHP 8.3 | php | 8 threads\n\n..s\n\n\nOK (3 tests, 1 skipped, 0.5 seconds)\n", (3, 2, 0, 1)),
        "Nette, one": ("\nOK (1 test, 0.1 seconds)\n", (1, 1, 0, 0)),
        "shUnit2": ("testA\ntestB\n\nRan 2 tests.\n\nOK\n", (2, 2, 0, 0)),
        "shUnit2 with a skip": ("testA\ntestB\n\nRan 2 tests.\n\nOK (skipped=1)\n", (2, 1, 0, 1)),
        "shUnit2 with JUnit": ("\nRan 1 test.\n\nJUnit XML file o.xml was saved.\n\nOK\n", (1, 1, 0, 0)),
        "Bazel": (BAZEL.format("PASSED in 0.1s", "1 out of 1 test: 1 test passes"), (1, 1, 0, 0)),
        "Bazel, cached": (BAZEL.format("(cached) PASSED in 0.1s", "0 out of 2 tests: 2 tests pass"), (2, 2, 0, 0)),
        "Bazel, detailed": ("Test cases: finished with 2 passing, 1 skipped and 0 failing out of 3 test cases\n\n"
                            "Executed 1 out of 1 test: 1 test passes.\n", (3, 2, 0, 1)),
        "Bazel, shell test": ("Test cases: finished with 0 passing, 0 skipped and 0 failing out of 1 test cases (some targets did "
                              "not have test case information)\n\nExecuted 1 out of 1 test: 1 test passes.\n", (1, 1, 0, 0)),
        "kaocha": ("[(..)]\n2 tests, 4 assertions, 0 failures.\n", (2, 2, 0, 0)),
        "kaocha with a pending": ("[(.P)]\n2 tests, 1 assertions, 1 pending, 0 failures.\n", (2, 1, 0, 1)),
        "atoum": ("Success (1 test, 2/2 methods, 0 void method, 0 skipped method, 5 assertions)!\n", (2, 2, 0, 0)),
        "atoum with a skip": ("Success (2 tests, 1/3 method, 1 void method, 1 skipped method, 5 assertions)!\n", (3, 1, 0, 2)),
        "dart": ("00:00 +0: a\n00:01 +3: All tests passed!\n", (3, 3, 0, 0)),
        "dart with a skip": ("00:01 +3 ~1: All tests passed!\n", (4, 3, 0, 1)),
        "flutter, compact": ("00:01 +3 ~1: 1 skipped test.\n\n00:01 +3 ~1: All other tests passed!      \n", (4, 3, 0, 1)),
        "prove": ("t/a.t .. ok\nAll tests successful.\n" + PROVE.format(1, 3, "PASS"), (3, 3, 0, 0)),
        "prove -v": ("t/a.t ..\n1..3\nok 1 - a\nok 2 # skip no db\nnot ok 3 - c # TODO later\nok\n" + PROVE.format(1, 3, "PASS"), (3, 1, 0, 2)),
        "gotestsum": ("✓  a (2ms)\n" + DONE.format("3 tests, 1 skipped"), (3, 2, 0, 1)),
        "trial": ("Ran 3 tests in 0.004s\n\nPASSED (skips=1, expectedFailures=1, successes=1)\n", (3, 1, 0, 1)),
        "trial, all green": ("Ran 3 tests in 0.004s\n\nPASSED (successes=3)\n", (3, 3, 0, 0)),
    }

    def test_with_counts(self):
        for name, (output, counts) in self.COUNTED.items():
            with self.subTest(name):
                self.assertEqual(summary(output), ("passed", *counts))

    def test_without_counts(self):
        for name, output in {
            "Boost": "Running 3 test cases...\n\n*** No errors detected\n",
            "Boost, stderr first": "\n*** No errors detected\nRunning 3 test cases...\n",
            "uvu": "  Total:     3\n  Passed:    3\n  Skipped:   0\n",
            "words before the verb": "All 5 integration tests have passed\n",
            "subtests": "12 subtests passed\n",
            "check marks": "  ✓ adds\n  ✓ is ready in time\n",
            "one check mark": "✔ You can delete a post\n",
        }.items():
            with self.subTest(name):
                self.assertEqual(run_result(output)["status"], "passed")


class TestNothingRan(unittest.TestCase):
    ALL_SKIPPED = {
        "Catch2": ("test cases: 2 | 2 skipped\nassertions: - none -\n", 2),
        "Catch2, skipped after an assertion": ("test cases: 1 | 1 skipped\nassertions: 1 | 1 passed\n", 1),
        "CTest": ("\n100% tests passed, 0 tests failed out of 1\n" + SKIPPED_BY_CTEST, 1),
        "Nette": ("\nOK (2 tests, 2 skipped, 0.1 seconds)\n", 2),
        "shUnit2": ("testA\n\nRan 1 test.\n\nOK (skipped=2)\n", 2),
        "Bazel, detailed": ("Test cases: finished with 0 passing, 3 skipped and 0 failing out of 3 test cases\n\n"
                            "Executed 1 out of 1 test: 1 test passes.\n", 3),
        "Bazel": ("Executed 0 out of 1 test: 1 was skipped.\n", 1),
        "kaocha": ("[(P)]\n1 tests, 0 assertions, 1 pending, 0 failures.\n", 1),
        "atoum": ("Success (1 test, 0/2 method, 0 void method, 2 skipped methods, 0 assertion)!\n", 2),
        "dart": ("00:00 +0 ~2: All tests skipped.\n", 2),
        "prove -v": ("t/c.t ..\n1..2\nok 1 # skip x\nok 2 # skip y\nok\n" + PROVE.format(1, 2, "PASS"), 2),
        "gotestsum": ("✓  pkg (1ms)\n" + DONE.format("3 tests, 3 skipped"), 3),
        "gotestsum, subtests": ("✓  pkg (1ms)\n\n=== Skipped\n=== SKIP: pkg TestA/x (0.00s)\n=== SKIP: pkg TestA/y/z (0.00s)\n"
                                + DONE.format("4 tests, 2 skipped"), 2),
        "trial": ("Ran 3 tests in 0.004s\n\nPASSED (skips=3)\n", 3),
    }

    def test_all_skipped(self):
        for name, (output, count) in self.ALL_SKIPPED.items():
            with self.subTest(name):
                result = run_result(output)
                self.assertEqual((result["status"], result["tests_passed"], result["tests_skipped"]), ("skipped", 0, count))
                self.assertIn("all tests were skipped", result["error"])

    def test_no_test(self):
        for name, output in {
            "Catch2": "No tests ran\n", "CTest": "Test project /x\nNo tests were found!!!\n", "Nette": "No tests found\n",
            "shUnit2": "\nRan 0 tests.\n\nOK\n", "kaocha": "[()]\n0 tests, 0 assertions, 0 failures.\n", "dart": "No tests ran.\n",
            "prove": "t/b.t .. skipped: no db\n" + PROVE.format(1, 0, "NOTESTS"),
            "gotestsum": "∅  pkg\n" + DONE.format("0 tests"), "trial": "Ran 0 tests in 0.000s\n\nPASSED\n",
        }.items():
            with self.subTest(name):
                result = run_result(output)
                self.assertEqual((result["status"], result["error"]), ("skipped", "no tests found"))
        self.assertEqual(run_result("No test running.\n")["status"], "skipped")  # atoum

    def test_undefined_steps(self):
        """NV-TST-2."""
        for output in ("3 scenarios (3 undefined)\n9 steps (3 passed, 6 undefined)\n0m0.02s (9.14Mb)\n",
                       "1 scenario (1 pending)\n3 steps (1 passed, 1 pending, 1 skipped)\n", "No scenarios\nNo steps\n"):
            with self.subTest(output):
                self.assertEqual(run_result(output)["status"], "skipped")
        self.assertEqual(summary("2 scenarios (1 passed, 1 undefined)\n6 steps (4 passed, 2 undefined)\n"), ("passed", 1, 1, 0, 0))


class TestFailuresStillDecide(unittest.TestCase):
    """The summary of one green run does not hide a red one of the same tool in a command that exits 0."""

    def test_a_red_run_next_to_a_green_one(self):
        for name, output in {
            "Catch2": "All tests passed (3 assertions in 2 test cases)\ntest cases: 3 | 2 passed | 1 failed\nassertions: 3 | 2 passed | 1 failed\n",
            "CTest": "100% tests passed out of 2\n\n50% tests passed, 1 tests failed out of 2\n",
            "Boost": "Running 1 test case...\n*** No errors detected\nRunning 2 test cases...\n*** 1 failure is detected in the test module \"m\"\n",
            "Boost, abort": "*** No errors detected\n*** The test module \"m\" was aborted; see standard output for details\n",
            "Nette": "OK (3 tests, 0.5 seconds)\nFAILURES! (3 tests, 1 failure, 0.5 seconds)\n",
            "shUnit2": "Ran 2 tests.\n\nOK\n\nRan 1 test.\n\nFAILED (failures=1)\n",
            "Bazel": "Executed 3 out of 3 tests: 2 tests pass and 1 fails locally.\n",
            "kaocha": "2 tests, 4 assertions, 0 failures.\n2 tests, 4 assertions, 1 errors, 0 failures.\n",
            "atoum": "Success (1 test, 2/2 methods, 0 void method, 0 skipped method, 5 assertions)!\nFailure (1 test, 2/2 methods, 0 void "
                     "method, 0 skipped method, 0 uncompleted method, 1 failure, 0 error, 0 exception)!\n",
            "dart": "00:01 +3: All tests passed!\n00:01 +3 -1: Some tests failed.\n",
            "prove": PROVE.format(1, 3, "PASS") + PROVE.format(1, 3, "FAIL"),
            "gotestsum": DONE.format("3 tests") + DONE.format("3 tests, 1 failure"),
            "trial": "Ran 1 tests in 0.1s\n\nPASSED (successes=1)\nRan 2 tests in 0.1s\n\nFAILED (expectedFailures=1, errors=1)\n",
        }.items():
            with self.subTest(name):
                self.assertEqual(run_result(output)["status"], "failed")


class TestMarksThatAreNoTests(unittest.TestCase):
    READY = " ✓ Starting...\n ✓ Ready in 1200ms\n"

    def test_builds_and_servers(self):
        """AUT-08."""
        for output in (
            self.READY, "✔ Generated Prisma Client (v6.1.0) to ./node_modules/@prisma/client in 41ms\n", " ✓ Checking validity of types\n",
            "✔ Client built in 900ms\n✔ Nuxt Nitro server built in 2s\n✔ You can preview this build using node .output/server/index.mjs\n",
            "✔ Browser application bundle generation complete.\n✔ Index html generation complete.\n", "✓ No issues found\n", "✓ All good!\n",
            "12 files passed\n", "3 migrations succeeded\n", "✓ 12 files checked\n",
            "▲ Next.js 16.1.0\n- Local:         http://localhost:3000\n- Experiments (use with caution):\n  ✓ viewTransition\n  · cpus: 4\n\n" + self.READY,
        ):
            with self.subTest(output):
                self.assertEqual(run_result(output)["status"], "skipped")

    def test_a_server_next_to_skipped_tests(self):
        """NV-TST-1."""
        server = "[WebServer]  ✓ Starting...\n[WebServer]  ✓ Ready in 1200ms\n[WebServer]  ✓ a label that no list has\n"
        for output in (server + "\nRunning 3 tests using 1 worker\n°°°\n  3 skipped\n",
                       "[0]  ✓ Ready in 1s\n[0]  ✓ Route table loaded\n[1] Tests:       3 skipped, 3 total\n[1] Time: 1 s\n"):
            with self.subTest(output):
                self.assertEqual(summary(output), ("skipped", 3, 0, 0, 3))
        self.assertEqual(summary(server + "\nRunning 3 tests using 1 worker\n  1 skipped\n  2 passed (1.2s)\n"), ("passed", 3, 2, 0, 1))

    def test_a_script_without_a_name_is_still_read(self):
        self.assertEqual(run_result("[0] ✓ adds\n[0] ✓ subtracts\n[1] listening\n[1] closed\n")["status"], "passed")
        self.assertEqual(run_result("[0] ✓ adds\n[0] ✗ subtracts\n[1] Tests:  1 passed, 1 total\n[1] Time: 1 s\n")["status"], "failed")


@unittest.skipUnless(shutil.which("npm"), "npm is not installed")
class TestNodeFilesThatDelegate(unittest.TestCase):
    """NV-TST-5."""

    def run_files(self, files):
        with TempProject() as project:
            project.write("package.json", json.dumps({"name": "x", "scripts": {"test": "node --test"}}))
            for name, content in files.items():
                project.write(name, content)
            return run_main(test_runner, [str(project.root)])[0]

    def test_a_file_that_delegates_is_a_test(self):
        suite = "import assert from 'node:assert';\nassert.equal(1, 1);\n"
        check = "export function check(a, b) { if (a !== b) throw new Error('x'); }\n"
        for name, files in {
            "suite": {"a.test.mjs": "import './suite.mjs';\n", "suite.mjs": suite},
            "two files away": {"a.test.mjs": "import './all.mjs';\n", "all.mjs": "export * from './suite.mjs';\n", "suite.mjs": suite},
            "helper": {"a.test.mjs": "import { check as same } from './check.mjs';\nsame(1, 1);\n", "check.mjs": check},
            "namespace": {"a.test.mjs": "import * as lib from './check.mjs';\nlib.check(1, 1);\n", "check.mjs": check},
            "require": {"a.test.js": "const { check } = require('./check');\ncheck(1, 1);\n",
                        "check.js": "exports.check = (a, b) => { if (a !== b) throw new Error('x'); };\n"},
            "called at once": {"a.test.js": "require('./run')();\n", "run/index.js": "module.exports = () => { if (0) throw 1; };\n"},
            "command": {"a.test.js": "require('child_process').execFileSync(process.execPath, ['--version']);\n"},
        }.items():
            with self.subTest(name):
                self.assertEqual(self.run_files(files), 0)

    def test_a_file_that_only_imports_is_not(self):
        add = "export function add(a, b) { if (a == null) throw new Error('a'); return a + b; }\n"
        for name, files in {
            "unused": {"a.test.mjs": "import { add } from './add.mjs';\n// TODO: assert.equal(add(1, 1), 2)\n", "add.mjs": add},
            "setup": {"a.test.mjs": "import './setup.mjs';\n// TODO\n", "setup.mjs": "if (!process.version) throw new Error('v');\n"},
            "nothing checked": {"a.test.mjs": "import { n } from './n.mjs';\nconsole.log(n);\n", "n.mjs": "export const n = 1;\n"},
            "missing": {"a.test.js": "try { require('./nope'); } catch {}\n"},
            "cycle": {"a.test.mjs": "import './b.mjs';\n", "b.mjs": "import './a.test.mjs';\n"},
        }.items():
            with self.subTest(name):
                self.assertEqual(self.run_files(files), 3)


class TestPackagesWithAnotherCommand(unittest.TestCase):
    def test_nv_e2e_4_a_package_may_have_more_than_one_command(self):
        names = load_audit("test_runner").tool_names({"@web/test-runner": "1", "@vue/cli-service": "5", "@stencil/core": "4",
                                                      "jest-cli": "30", "typescript": "5", "@types/node": "24"})
        self.assertLessEqual({"wtr", "web-test-runner", "vue-cli-service", "stencil", "jest", "tsc"}, names)
        self.assertNotIn("node", names)


class TestReviewOfTheRound(unittest.TestCase):
    """What an independent review of these changes reproduced."""

    CTEST = "100% tests passed, 0 tests failed out of 1\n"

    def status(self, output):
        return run_result(output)["status"]

    def test_a_green_summary_does_not_hide_the_failure_after_it(self):
        dart, gotestsum = "00:01 +3: All tests passed!\n", "DONE 3 tests in 0.1s\n"
        for output in (self.CTEST + "2 failed\n", self.CTEST + "\u2717 config check failed\n", self.CTEST + "2 checks failed\n",
                       dart + "\u2717 golden check\n", gotestsum + "Tests run: 3,  Failures: 1\n"):
            with self.subTest(output):
                self.assertEqual(self.status(output), "failed")

    def test_the_log_of_the_application_before_it_is_no_failure(self):
        for output in ("1 failed, 1 imported\n" + self.CTEST, self.CTEST + "\nTotal Test time (real) =   0.04 sec\n",
                       "00:01 +3 ~1: 1 skipped test.\n\n00:01 +3 ~1: All other tests passed!\n"):
            with self.subTest(output):
                self.assertEqual(self.status(output), "passed")

    def test_a_server_next_to_a_runner_that_found_no_test(self):
        for output in ("[0] \u2714 Vite client built in 30ms\n[0] \u2714 Vite server built in 500ms\n[1] No tests found, exiting with code 0\n"
                       "[1] done\n",
                       "\u2714 Vite client warmed up in 30ms\n", "\u2714 Types generated in .nuxt\n"):
            with self.subTest(output):
                self.assertEqual(self.status(output), "skipped")

    def test_the_subtests_of_prove(self):
        self.assertEqual(summary("t/a.t ..\n    ok 1 - adds\n    ok 2 # skip no network\n    1..2\nok 1 - math\n1..1\nok\n"
                                 + PROVE.format(1, 1, "PASS")), ("passed", 1, 1, 0, 0))
        self.assertEqual(summary("t/a.t ..\nok 1 - reads \\#skip lines\n1..1\nok\n" + PROVE.format(1, 1, "PASS")), ("passed", 1, 1, 0, 0))

    def test_what_a_script_calls_its_tests(self):
        for line in ("25 fixtures passed", "3 smoke scripts passed", "8 snapshots passed", "3 contracts passed", "5 requests passed",
                     "9 steps passed", "3 test groups passed", "5 tests successfully passed", "\u2713 12 programs passed"):
            with self.subTest(line):
                self.assertEqual(self.status(line + "\n"), "passed")
        for line in ("12 files passed", "3 migrations passed", "4 lint rules passed", "0 fixtures passed", "3 migrations succeeded"):
            with self.subTest(line):
                self.assertEqual(self.status(line + "\n"), "skipped")

    def test_swift_with_every_xctest_skipped(self):
        empty = "\u2714 Test run with 0 tests passed after 0.001 seconds.\n"
        self.assertEqual(self.status("Executed 3 tests, with 3 tests skipped and 0 failures (0 unexpected) in 0.1 (0.2) seconds\n" + empty), "skipped")
        self.assertEqual(self.status("Executed 3 tests, with 1 test skipped and 0 failures (0 unexpected) in 0.1 (0.2) seconds\n" + empty), "passed")

    def test_an_assertion_under_another_name(self):
        checks = test_runner._js_checks
        for code, expected in {
            "import { strictEqual as eq } from 'node:assert';\neq(1 + 1, 2);\n": True,
            "const { strictEqual: eq } = require('assert/strict');\neq(1 + 1, 2);\n": True,
            "import check from 'node:assert';\ncheck.deepEqual([], []);\n": True,
            "import { strictEqual as eq } from 'node:assert';\n// eq(1, 2)\nconsole.log(1);\n": False,
        }.items():
            with self.subTest(code), TempProject() as project:
                self.assertEqual(checks(project.write("a.test.mjs", code) or project.root / "a.test.mjs", True), expected)


if __name__ == "__main__":
    unittest.main()
