"""R10: test_runner.py, lint_runner.py and playwright_runner.py, findings RF-19 to RF-26.

RF-27 is in test_r7_review_ui.py, which runs the page script. The outputs were captured from pnpm 12.30.1,
node 24.19.0, Python 3.14, tsdown 0.23.12, Go 1.27.5, bun 1.5.0, AVA and Jasmine; those of Gradle follow its
``testLogging`` format (not run).
"""
from __future__ import annotations

import json
import re
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit

audit_common = load_audit("audit_common")
lint_runner = load_audit("lint_runner")
test_runner = load_audit("test_runner")


def run_result(output: str, returncode: int = 0, framework: str = "npm test"):
    done = audit_common.CommandResult(returncode, output, "", False)
    with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
        return test_runner.run_tests(["fake"], project.root, framework=framework)


def summary(output: str, returncode: int = 0):
    result = run_result(output, returncode)
    return (result["status"], *(result[f"tests_{key}"] for key in ("run", "passed", "failed", "skipped")))


class Rf19DevEngines(unittest.TestCase):
    PNPM = {"packageManager": {"name": "pnpm", "version": "^12.30.1", "onFail": "download"}}

    def detect(self, package, files=(), found=lambda name: name):
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=found), \
                mock.patch.object(lint_runner, "which", side_effect=found):
            project.write("package.json", json.dumps(package))
            for name in files:
                project.write(name, "")
                (project.root / name).chmod(0o755)
            return test_runner.detect_test_framework(project.root), lint_runner.detect_project_type(project.root)["linters"][0]

    def test_the_manager_of_dev_engines_runs_the_scripts(self):
        info, lint = self.detect({"scripts": {"test": "node --test", "lint": "node l.js"}, "devEngines": self.PNPM})
        self.assertEqual(info["cmd"], ["pnpm", "run", "test"])
        self.assertEqual(lint["cmd"], ["pnpm", "run", "lint"])
        # pnpm hands a "--" to the script
        self.assertEqual(test_runner.scoped_command(info["cmd"], info["framework"], ["a.test.js"]), ["pnpm", "run", "test", "a.test.js"])

    def test_without_that_manager_nothing_can_run(self):
        info, lint = self.detect({"scripts": {"test": "node --test", "lint": "node l.js"}, "devEngines": self.PNPM},
                                 found=lambda name: None if name == "pnpm" else name)
        self.assertIsNone(info["cmd"])
        self.assertIn("pnpm not found on PATH", json.dumps(info))
        self.assertIn("pnpm not found on PATH", json.dumps(lint))

    def test_npm_stays_when_it_is_accepted(self):
        for engines in (None, {}, [], {"packageManager": {"name": "npm"}}, {"packageManager": "pnpm"}, {"runtime": {"name": "node"}},
                        {"packageManager": {"name": "pnpm", "onFail": "warn"}},
                        {"packageManager": [{"name": "pnpm"}, {"name": "npm"}]}):
            with self.subTest(engines):
                info, lint = self.detect({"scripts": {"test": "node --test", "lint": "node l.js"}, "devEngines": engines})
                self.assertEqual(info["cmd"], ["npm", "test"])
                self.assertEqual(lint["cmd"], ["npm", "run", "lint"])

    def test_coverage_goes_through_the_script(self):
        call = (["vitest", "run"], True)
        self.assertEqual(test_runner._script_coverage_command(["npm", "test"], call), ["npm", "test", "--", "--coverage"])
        self.assertEqual(test_runner._script_coverage_command(["pnpm", "run", "test"], call), ["pnpm", "run", "test", "--coverage"])


class Rf20GlobInAPath(unittest.TestCase):
    def test_node_never_gets_a_path_it_reads_as_a_glob(self):
        for path in ("app/[id]/a.test.js", "app/{a}/b.test.js", "a?.test.js"):
            self.assertIsNone(test_runner.scoped_command(["npm", "test"], "node --test", [path]), path)

    def test_other_paths_and_runners_keep_the_scope(self):
        self.assertEqual(test_runner.scoped_command(["npm", "test"], "node --test", ["app/(g) x/a.test.js"])[-1], "app/(g) x/a.test.js")
        self.assertEqual(test_runner.scoped_command(["npm", "test"], "vitest", ["app/[id]/a.test.js"])[-1], "app/[id]/a.test.js")


class Rf21SkippedClass(unittest.TestCase):
    TAIL = "\n" + "-" * 70 + "\nRan {} in 0.000s\n\n{}\n"

    def test_a_green_test_beside_a_skipped_class(self):
        shown = "test_a (test_a.A.test_a) ... ok\nsetUpClass (test_a.T) ... skipped 'no db'\n"
        self.assertEqual(summary(shown + self.TAIL.format("1 test", "OK (skipped=1)")), ("passed", 2, 1, 0, 1))
        self.assertEqual(summary(".s" + self.TAIL.format("1 test", "OK (skipped=1)")), ("passed", 2, 1, 0, 1))  # Django
        documented = "test_a (test_a.A.test_a)\nReads the page ... ok\nsetUpClass (test_a.T) ... skipped 'no db'\n"
        self.assertEqual(summary(documented + self.TAIL.format("1 test", "OK (skipped=1)")), ("passed", 2, 1, 0, 1))

    def test_a_suite_without_a_green_test_stays_skipped(self):
        for shown, ran, end in (
                ("connecting ... ok\ntest_a (test_a.A.test_a) ... skipped 'x'\n", "1 test", "OK (skipped=1)"),
                ("setUpClass (test_a.T) ... skipped 'no db'\n", "0 tests", "OK (skipped=1)"),
                ("test_a (test_a.A.test_a) ... expected failure\n", "1 test", "OK (expected failures=1)")):
            self.assertEqual(summary(shown + self.TAIL.format(ran, end))[0], "skipped", shown)

    def test_ordinary_counts_stay_the_same(self):
        self.assertEqual(summary("..s." + self.TAIL.format("4 tests", "OK (skipped=1)")), ("passed", 4, 3, 0, 1))
        self.assertEqual(summary(".F" + self.TAIL.format("2 tests", "FAILED (failures=1)"), 1), ("failed", 2, 1, 1, 0))


class Rf22Gradle(unittest.TestCase):
    def test_the_lines_of_test_logging_are_counted(self):
        text = "> Task :test\n\nATest > a() PASSED\n\nATest > b > c() SKIPPED\n\nBUILD SUCCESSFUL in 1s\n3 actionable tasks: 3 executed\n"
        self.assertEqual(summary(text), ("passed", 2, 1, 0, 1))
        self.assertEqual(summary("ATest > a() SKIPPED\n\nBUILD SUCCESSFUL in 1s\n")[0], "skipped")
        self.assertEqual(summary("ATest > a() PASSED\nATest > b() FAILED\n")[0], "failed")

    def test_a_task_is_no_test(self):
        self.assertEqual(summary("> Task :compile > x PASSED\nBUILD SUCCESSFUL in 1s\n")[0], "skipped")


class Rf23Tsdown(unittest.TestCase):
    def test_a_bundler_is_no_test(self):
        self.assertEqual(summary("ℹ dist/index.js  0.10 kB\n✔ Build complete in 25ms\n")[0], "skipped")

    def test_a_test_with_a_similar_title_is_one(self):
        for title in ("build creates files", "build completes"):
            self.assertEqual(summary(f"✔ {title}\n")[0], "passed", title)


class Rf24GoVerbose(unittest.TestCase):
    def test_a_result_behind_printed_text_is_counted(self):
        self.assertEqual(summary("=== RUN   TestA\nx--- PASS: TestA (0.00s)\nPASS\nok  \tm\t0.002s\n"), ("passed", 1, 1, 0, 0))

    def test_a_suite_with_only_failures_is_counted(self):
        text = "=== RUN   TestA\n    a_test.go:5: no\n--- FAIL: TestA (0.00s)\nFAIL\nexit status 1\nFAIL\tm\t0.002s\n"
        self.assertEqual(summary(text, 1), ("failed", 1, 0, 1, 0))

    def test_without_v_a_failure_alone_is_no_total(self):
        self.assertFalse(run_result("--- FAIL: TestA (0.00s)\n    a_test.go:5: no\nFAIL\nFAIL\tm\t0.002s\n", 1)["counts_parsed"])


class Rf25NoTestFiles(unittest.TestCase):
    def test_a_project_without_tests_is_skipped(self):
        for name, text in (("bun", "bun test v1.5.0\n\nNo tests found!\n\nerror: 0 test files matching **{.test,.spec}.{js,ts}\n"),
                           ("AVA", "\n  ✘ Couldn’t find any files to test\n"),
                           ("Jasmine", "Started\n\n\nNo specs found\nFinished in 0.001 seconds\nIncomplete: No specs found\n")):
            result = run_result(text, 1)
            self.assertEqual(result["status"], "skipped", name)
            self.assertIn("no tests found", json.dumps(result), name)

    def test_a_file_that_does_not_load_is_a_failure(self):
        for text in ("Error: No tests found\n", "error: Cannot find module 'x' from 'a.test.js'\n"):
            self.assertEqual(run_result(text, 1)["status"], "failed", text)


class Rf26RubyGems(unittest.TestCase):
    def framework(self, files):
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name):
            for name, text in {"bin/rails": "", "test/a_test.rb": "", **files}.items():
                project.write(name, text)
            return test_runner.detect_test_framework(project.root)["framework"]

    def test_a_mention_of_rspec_is_no_rspec(self):
        for files in ({"Gemfile": "gem 'rails'\n# gem 'rspec-rails'\n"}, {"Gemfile": "gem 'rails'\ngem 'rubocop-rspec'\n"},
                      {"Gemfile": "gem 'rails'\n", "Gemfile.lock": "GEM\n  specs:\n    rspec-expectations (3.13.0)\n"}):
            self.assertEqual(self.framework(files), "rails test", files)

    def test_the_gem_is_found(self):
        for files in ({"Gemfile": "gem 'rspec-rails', '~> 7'\n"}, {"Gemfile": 'group :test do\n  gem "rspec"\nend\n'},
                      {"Gemfile": 'gem("rspec")\n'}, {"Gemfile": "", "Gemfile.lock": "GEM\n  specs:\n    rspec (3.13.0)\n"}):
            self.assertEqual(self.framework(files), "rspec", files)


class PatternsStayLinear(unittest.TestCase):
    def test_long_lines(self):
        for line in ("a > " * 40000, "--- PASS: " * 20000, "x" * 200000):
            for pattern in (test_runner._GRADLE_TEST if hasattr(test_runner, "_GRADLE_TEST") else re.compile("x"), test_runner._GO_TEST):
                pattern.findall(line + "\n")  # a quadratic pattern would take minutes


if __name__ == "__main__":
    unittest.main()
