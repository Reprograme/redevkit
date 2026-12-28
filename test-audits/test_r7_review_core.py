"""Review of the core audits (F1 to F7): test_runner, lint_runner and type_coverage.

* F1: task runners put a name before every line, which hid what a line says: zero tests or only a
  ``pretest`` were PASS in a Turborepo, and a test title with "3 failed logins" was FAIL.
* F2: plain ``tsc`` on the projects of a Vue solution failed the untouched official templates.
* F3: an application log line "1 failed, 1 imported" failed a green suite.
* F4: ``cd web && eslint .`` was "eslint is not installed".
* F5: a Django project ran with unittest, which cannot import its models.
* F6: ``vitest --run src`` was reported as limited to the files of ``--paths``.
* F7: failures that only a hook counts had no test.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

common = load_audit("audit_common")
tests = load_audit("test_runner")
lint = load_audit("lint_runner")
types = load_audit("type_coverage")

NODE = "✔ adds (1ms)\n{}ℹ tests 1\nℹ suites 0\nℹ pass 1\nℹ fail 0\nℹ cancelled 0\nℹ skipped 0\nℹ todo 0\n"
NODE_GREEN, NODE_RED = NODE.format(""), "✖ adds (1ms)\nℹ tests 1\nℹ pass 0\nℹ fail 1\n"
JEST = "PASS ./a.test.js\n  ✓ {} (1 ms)\n\nTest Suites: 1 passed, 1 total\nTests:       1 passed, 1 total\n"
NOTHING = "No test files found, exiting with code 0\n"
TURBO_REPORT = "\n Tasks:    2 successful, 2 total\nCached:    0 cached, 2 total\n  Time:    732ms \n"
BANNER = "\n> {0}@1.0.0 {1}\n> node x.js\n\n"
HOOK_ONLY = BANNER.format("a", "pretest") + "✓ hook output\n" + BANNER.format("a", "test") + "done\n"


def run_result(output: str, returncode: int = 0, **options):
    done = common.CommandResult(returncode, output, "", False)
    with TempProject() as project, mock.patch.object(tests, "run_external", return_value=done):
        return tests.run_tests(["fake"], project.root, framework="npm test", **options)


def named(prefix: str, output: str) -> str:
    return "".join(f"{prefix}{line}\n" for line in output.rstrip("\n").split("\n"))


# What each task runner printed around a script, copied from real runs (docker compose from its documentation).
RELAYED = {
    "turbo": lambda name, text: named(f"{name}:test: ", "cache miss, executing 1\n" + BANNER.format(name, "test") + text),
    "turbo, scoped package": lambda name, text: named(f"@acme/{name}:test:unit: ", "cache miss, executing 1\n" + text),
    "pnpm -r": lambda name, text: f"packages/{name} test$ node x.js\n" + named(f"packages/{name} test: ", text + "Done\n"),
    "nx or lerna, stream": lambda name, text: named(f"{name}: ", f"npm notice run {name}@1.0.0 test\n" + text),
    "nx, static": lambda name, text: f"\n> nx run {name}:test\n" + BANNER.format(name, "test") + text,
    "npm --workspaces": lambda name, text: BANNER.format(name, "test") + text,
    "concurrently": lambda name, text: named(f"[{name}] ", text + "npm test exited with code 0\n"),
    "concurrently, times": lambda name, text: named("[2026-12-24 02:43:39.071] ", text),
    "docker compose": lambda name, text: named(f"{name}-1  | ", text + "bye\n"),
    "docker compose, turbo": lambda name, text: named("ci-1  | ", named(f"{name}:test: ", "cache miss\n" + text)),
    "CI times": lambda name, text: "".join(
        f"2026-12-24T10:00:{index % 60:02}.123Z {line}\n" for index, line in enumerate(text.rstrip("\n").split("\n"))),
}


class F1TaskRunners(unittest.TestCase):
    def test_zero_tests_are_never_a_pass(self):
        for output in (
            RELAYED["turbo"]("a", NOTHING) + RELAYED["turbo"]("b", NOTHING) + TURBO_REPORT,
            "\n NX   Running target test for 1 projects:\n\n> nx run a:test\n\nNo tests found, exiting with code 0\n\n"
            " NX   Successfully ran target test for 1 projects\n",
            "No tests found, exiting with code 0\n✔  nx run a:test (1s)\n    ✔    2/2 succeeded [0 read from cache]\n",
            RELAYED["pnpm -r"]("a", NOTHING),
            "✓ client bundle\n" + NOTHING,
        ):
            with self.subTest(output):
                result = run_result(output)
                self.assertEqual((result["status"], result["error"]), ("skipped", "no tests found"))

    def test_the_number_of_tasks_is_no_evidence(self):
        for output in (TURBO_REPORT, "\n NX   3 tasks: 3 succeeded\n\nRe-run with --output-style=static to inline logs.\n",
                       "lerna success run Ran npm script 'test' in 3 packages in 0.4s:\nlerna success - a\n"):
            with self.subTest(output):
                self.assertEqual(run_result(output)["error"], tests.NO_TEST_RESULT)
        self.assertEqual(tests.RUNNER_ENV["NX_DEFAULT_OUTPUT_STYLE"], "static")  # Nx hides what the tasks print otherwise

    def test_only_a_hook_or_a_build_ran(self):
        build = named("a:build: ", BANNER.format("a", "build") + "✓ client bundle\n12 tests passed\n")
        for name, output in {
            "turbo hook": named("a:test: ", HOOK_ONLY) + TURBO_REPORT,
            "pnpm hook": "packages/a pretest$ node pre.js\npackages/a pretest: ✓ hook output\npackages/a pretest: Done\n"
                         "packages/a test$ node x.js\npackages/a test: Done\n",
            "nx hook": named("a: ", "npm notice run a@1.0.0 pretest\n✓ hook output\nnpm notice run a@1.0.0 test\nnothing\n"),
            "turbo build": build + named("a:test: ", "cache miss\ndone\n") + TURBO_REPORT,
            "nx build": "> nx run a:build\n\n✓ client bundle\n\n> nx run a:test\n\ndone\n",
            "pretest:unit": BANNER.format("a", "pretest:unit") + "✓ hook output\n" + BANNER.format("a", "test:unit") + "done\n",
            "next lint": "✔ No ESLint warnings or errors\n",
        }.items():
            with self.subTest(name):
                self.assertEqual(run_result(output)["status"], "skipped")

    def test_a_check_task_without_a_test_task_still_shows_tests(self):
        self.assertEqual(run_result(named("a:check: ", "cache miss\n✓ adds\n") + TURBO_REPORT)["status"], "passed")

    def test_green_suites_pass_with_the_right_counts(self):
        title = JEST.format("locks after 3 failed logins")
        for name, relay in RELAYED.items():
            with self.subTest(name):
                result = run_result(relay("a", title) + relay("b", title) + (TURBO_REPORT if "turbo" in name else ""))
                self.assertEqual((result["status"], result["tests_run"], result["tests_failed"]), ("passed", 2, 0), result["error"])

    def test_red_next_to_green_fails(self):
        reds = {"node": NODE_RED, "mocha": "  1 passing (3ms)\n  1 failing\n", "own runner": "2 failed, 1 passed\n",
                "vitest": " Test Files  1 failed (1)\n      Tests  1 failed (1)\n", "TAP": "TAP version 13\nnot ok 1 - b\n1..1\n"}
        for name, relay in RELAYED.items():
            for red_name, red in reds.items():
                with self.subTest(name=name, red=red_name):
                    self.assertEqual(run_result(relay("a", NODE_GREEN) + relay("b", red))["status"], "failed")
                    self.assertEqual(run_result(relay("b", red) + relay("a", NODE_GREEN))["status"], "failed")

    def test_mixed_lines_are_put_together(self):
        a, b = (RELAYED["turbo"](name, HOOK_ONLY + JEST.format("x")).splitlines(True) for name in "ab")
        result = run_result("".join(line for pair in zip(a, b) for line in pair))
        self.assertEqual((result["status"], result["tests_run"]), ("passed", 2))

    def test_packages_are_judged_one_by_one(self):
        # One package skips everything and the other one passes: tests ran.
        skipped = "Tests:       2 skipped, 2 total\n"
        result = run_result(RELAYED["turbo"]("a", skipped) + RELAYED["turbo"]("b", NODE_GREEN))
        self.assertEqual((result["status"], result["tests_passed"], result["tests_skipped"]), ("passed", 1, 2))
        self.assertEqual(run_result(RELAYED["turbo"]("a", skipped))["status"], "skipped")

    def test_a_failed_task_with_a_lost_exit_code_fails(self):
        for report in ("Failed:    b#test\n", "\n NX   3 tasks: 2 succeeded, 1 failed\n", "✖ nx run b:test\n"):
            with self.subTest(report):
                self.assertEqual(run_result(RELAYED["turbo"]("a", NODE_GREEN) + report)["status"], "failed")

    def test_a_server_next_to_the_tests_is_no_test(self):
        for server in (named("[0] ", "listening\n1 failed, 1 imported\n"), named("db-1   | ", "1 failed\nready\n"),
                       named("a:build: ", "1 failed, 1 imported\nbuilt\n")):
            tested = named("[1] ", NODE_GREEN) if server.startswith("[") else RELAYED["docker compose"]("web", NODE_GREEN) \
                if server.startswith("db") else named("a:test: ", NODE_GREEN)
            with self.subTest(server):
                self.assertEqual(run_result(server + tested)["status"], "passed")
                self.assertEqual(run_result(server)["status"], "failed" if "build" in server else "skipped")

    def test_ordinary_text_is_not_a_name(self):
        for text in ("Tests: 3 passed, 3 total\nTests: 2 passed, 2 total\n", "ok | 3 passed | 0 failed (1ms)\nok | 2 passed | 0 failed (1ms)\n"):
            with self.subTest(text):
                self.assertEqual(run_result(text)["tests_run"], 5)
        self.assertEqual(run_result("FAILED | 1 passed | 2 failed (1ms)\nFAILED | 1 passed | 1 failed (1ms)\n")["status"], "failed")
        self.assertEqual(run_result("app:start: ✓ ready\ndone\n")["status"], "skipped")  # a task runner repeats the name
        self.assertEqual([task for task, _ in tests._task_streams("Error: a\nError: b\nTest Files: 1\nTest Files: 2\n")], [""])

    def test_a_non_zero_exit_is_never_a_pass(self):
        for name, relay in RELAYED.items():
            with self.subTest(name):
                self.assertEqual(run_result(relay("a", NODE_GREEN), returncode=1)["status"], "failed")

    def test_names_are_read_in_linear_time(self):
        started = time.monotonic()
        for text in ("a:b: " * 40000, "[a] " * 50000, "10:00:00 " * 30000, "a:" * 100000, "NX  " * 50000,
                     "".join(f"p{index}:test: x\n" for index in range(5000)) * 2):
            run_result(f"{text}\n{text}\n")
        self.assertLess(time.monotonic() - started, 20)


class F3ApplicationLogs(unittest.TestCase):
    LOGS = ("1 failed, 1 imported", "2 failed", "2 failed: a, b", "  1 failed (retrying)", "1 test failed", "2 failed out of 5",
            "2 fail", "2 failed - see log", "1 failed!", "3 failed logins")
    KNOWN = {
        "node": NODE,
        "vitest": " ✓ a.test.js (1 test) 2ms\n{}\n Test Files  1 passed (1)\n      Tests  1 passed (1)\n",
        "jest": "PASS ./a.test.js\n{}\nTest Suites: 1 passed, 1 total\nTests:       1 passed, 1 total\n",
        "pytest": "a.py::test_a PASSED\n{}\n===== 1 passed in 0.01s =====\n",
        "unittest": "{}\n----\nRan 1 test in 0.000s\n\nOK\n",
        "phpunit": "{}\nOK (1 test, 1 assertion)\n",
        "cargo": "{}\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n",
        "mocha": "  a\n    ✔ b\n{}\n\n  1 passing (3ms)\n",
    }

    def test_a_log_line_does_not_fail_a_known_green_summary(self):
        for name, summary in self.KNOWN.items():
            for line in self.LOGS:
                with self.subTest(name=name, line=line):
                    result = run_result(summary.format(line + "\n"))
                    self.assertEqual((result["status"], result["tests_failed"]), ("passed", 0), result["error"])

    def test_mocha_suite_title(self):
        self.assertEqual(run_result("  2 failed\n    ✔ b\n\n  1 passing (3ms)\n")["status"], "passed")

    def test_the_report_of_another_runner_still_fails(self):
        for name, red in {
            "playwright": "  1 failed\n    [chromium] › a.spec.js:3:1 › b ────\n",
            "ava": "  ✘ [fail]: a\n  ─\n\n  1 test failed\n",
            "bun": " 2 pass\n 1 skip\n 1 fail\n",
            "one line": "2 failed, 1 passed\n",
            "one line, reversed": "1 passed, 2 failed\n",
            "two lines": "2 tests failed\n1 test passed\n",
            "two lines, reversed": "1 passed\n2 failed\n",
        }.items():
            for summary in self.KNOWN.values():
                with self.subTest(name):
                    self.assertEqual(run_result(red + summary.format(""))["status"], "failed")
                    self.assertEqual(run_result(summary.format("") + red)["status"], "failed")

    def test_without_a_known_green_summary_the_line_is_a_failure(self):
        for output in ("2 failed\n", "✓ adds\n2 failed\n", "2 failed: a, b\n3 passed\n", "Tests: 3 passed\n2 failed\n",
                       "1 failed\nℹ tests 0\nℹ pass 0\nℹ fail 0\n"):
            with self.subTest(output):
                self.assertEqual(run_result(output)["status"], "failed")

    def test_the_only_runner_of_the_command_decides_the_shape(self):
        for runner, summary, line, chained in (
            ("node --test", NODE, "FAIL src/x.js simulated", "failed"),
            ("node --test", NODE, "not ok 3 simulated", "failed"),
            ("pytest", self.KNOWN["pytest"], "FAIL src/x.js simulated", "failed"),
            ("playwright", "{}\n  2 passed (1.2s)\n", "1 failed, 1 imported", "failed"),
            ("ava", "{}\n  ─\n\n  2 tests passed\n", "Import: 1 failed", "failed"),
        ):
            with self.subTest(runner=runner, line=line):
                output = summary.format(line + "\n")
                self.assertEqual(run_result(output, only_runner=runner)["status"], "passed")
                self.assertEqual(run_result(output)["status"], chained)  # another runner may be in the command
        for runner, red in (("node --test", NODE_RED), ("jest", "FAIL ./b.test.js\n" + JEST.format("a")),
                            ("pytest", "===== 1 failed, 1 passed in 0.01s =====\n"), ("ava", "  ─\n\n  1 test failed\n  1 test passed\n"),
                            ("playwright", "  1 failed\n    a.spec.js:3:1 › b ────\n  1 passed (322ms)\n")):
            with self.subTest(runner=runner):
                self.assertEqual(run_result(red, only_runner=runner)["status"], "failed")

    def test_the_only_runner_is_found(self):
        for command, runner in (("npx jest --ci", "jest"), ("python3 -m pytest -q", "pytest"), ("node --test", "node --test"),
                                ("pnpm exec playwright test", "playwright"), ("vendor/bin/pest", None), ("npm run jest", None),
                                ("make pytest", None), ("npx", None)):
            with self.subTest(command):
                self.assertEqual(tests._only_runner(command.split()), runner)

        def only(script):
            with TempProject() as project, mock.patch.object(tests, "which", side_effect=lambda name: name), \
                    mock.patch.object(tests, "local_bin", side_effect=lambda _project, name: name):
                project.write("package.json", json.dumps({"scripts": {"test": script}, "devDependencies": {"jest": "1", "ava": "1"}}))
                return tests.detect_test_framework(project.root)["only_runner"]

        self.assertEqual([only(script) for script in ("jest", "ava", "node --test", "jest && ava", "jest || exit 0")],
                         ["jest", "ava", "node --test", None, None])


class F7Hooks(unittest.TestCase):
    def test_a_failure_only_the_counts_of_a_hook_show(self):
        for order in ("pretest", "posttest"):
            hook, own = BANNER.format("a", order) + "Checks: 2 failed\n", BANNER.format("a", "test") + NODE_GREEN
            result = run_result(hook + own if order == "pretest" else own + hook)
            self.assertEqual(result["status"], "failed", order)
            self.assertIn("2 failed in the pretest or posttest script", result["error"])
        self.assertEqual(run_result(BANNER.format("a", "test") + NODE.format("Checks: 2 failed\n"))["status"], "passed")

    def test_cancelled_tests_are_counted_as_failed(self):
        result = run_result("ℹ tests 3\nℹ pass 1\nℹ fail 0\nℹ cancelled 2\n")
        self.assertEqual((result["status"], result["tests_failed"]), ("failed", 2))


class F6VitestFilters(unittest.TestCase):
    def test_a_word_after_a_flag_is_a_filter(self):
        for script, takes_files in (
            ("vitest --run src", False), ("vitest --coverage src", False), ("vitest run --silent src", False), ("vitest run src", False),
            ("vitest --run", True), ("vitest --run --config vitest.config.js", True), ("vitest run -t adds --reporter dot", True),
            ("vitest run --coverage.enabled=false", True),
        ):
            with self.subTest(script):
                call = tests._framework_call({"test": script}, "vitest")
                self.assertEqual(tests._script_takes_files(call, "vitest"), takes_files)


MANAGE = """import os, sys, unittest
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "site1.settings")
if __name__ == "__main__":
    assert sys.argv[1:3] == ["test", "--noinput"], sys.argv
    unittest.main(module=None, argv=["manage.py", *(sys.argv[3:] or ["polls.tests"])])
"""


class F5Django(unittest.TestCase):
    CASE = ("import os, unittest\nassert os.environ['DJANGO_SETTINGS_MODULE']  # as a model import does\n"
            "class T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual({}, 1)\n")

    def run_project(self, *args, modules=("django", "pytest"), value=1, **files):
        with TempProject() as project, mock.patch.object(tests, "project_python", return_value=sys.executable), \
                mock.patch.object(tests, "python_module_available", side_effect=lambda name, _python=None: name in modules):
            for name, content in {"manage.py": MANAGE, "requirements.txt": "django==5.2\n", "polls/__init__.py": "",
                                  "polls/tests.py": self.CASE.format(value), **files}.items():
                project.write(name, content)
            code, out = run_main(tests, [str(project.root), *args])
        return code, json.loads(out[out.rindex("\n{") + 1:])

    def test_the_default_layout_runs_with_manage_py(self):
        for modules in (("django",), ("django", "pytest")):
            code, data = self.run_project(modules=modules)
            self.assertEqual((code, data["framework"], data["tests_run"]), (0, "django", 1), data)
        code, data = self.run_project(value=2)
        self.assertEqual((code, data["tests_failed"]), (1, 1))

    def test_without_django_it_is_skipped(self):
        code, data = self.run_project(modules=("pytest",))
        self.assertEqual(code, 3)
        self.assertIn("django is not installed", data["reason"])

    def test_paths_become_labels(self):
        code, data = self.run_project("--paths", "polls/tests.py")
        self.assertEqual((code, data["scope"], data["command"][-1]), (0, "paths", "polls.tests"))
        self.assertEqual(tests.scoped_command(["py", "manage.py", "test"], "django", ["polls"])[-1], "polls")

    def test_detection(self):
        def detect(files):
            with TempProject() as project, mock.patch.object(tests, "which", side_effect=lambda name: name), \
                    mock.patch.object(tests, "python_module_available", return_value=True):
                for name, content in files.items():
                    project.write(name, content)
                return tests.detect_test_framework(project.root)["framework"]

        self.assertEqual(detect({"manage.py": MANAGE}), "django")  # no manifest
        self.assertEqual(detect({"manage.py": MANAGE, "requirements.txt": "", "go.mod": "module x\n"}), "django")
        # A declaration of pytest (pytest-django) decides, and so does a test module that needs it.
        self.assertEqual(detect({"manage.py": MANAGE, "requirements.txt": "pytest-django\n"}), "pytest")
        self.assertEqual(detect({"manage.py": MANAGE, "polls/test_a.py": "import pytest\n"}), "pytest")
        # Another tool's manage.py.
        self.assertEqual(detect({"manage.py": "from flask_script import Manager\n", "requirements.txt": "flask\n"}), "unittest")


class F4LintScript(unittest.TestCase):
    def linter(self, scripts, deps=("husky",), installed=(), on_path=("npm", "node"), node_modules=True):
        scripts = {"lint": scripts} if isinstance(scripts, str) else scripts
        with TempProject() as project, \
                mock.patch.object(lint, "which", side_effect=lambda name: name if name in on_path else None), \
                mock.patch.object(lint, "local_bin", side_effect=lambda _project, name: name if name in installed else None):
            project.write("package.json", json.dumps({"scripts": scripts, "devDependencies": {name: "1" for name in deps}}))
            if node_modules:
                (project.root / "node_modules").mkdir()
            return lint.detect_project_type(project.root)["linters"][0]

    def test_a_script_the_audit_cannot_judge_runs_as_declared(self):
        for script in ("cd web && eslint .", "pushd web && eslint .", "node scripts/lint.mjs", "npm --prefix web run lint",
                       "npm run lint --workspaces", "./lint.sh"):
            for node_modules in (True, False):
                with self.subTest(script=script, node_modules=node_modules):
                    self.assertEqual(self.linter(script, node_modules=node_modules)["cmd"], ["npm", "run", "lint"])

    def test_a_linter_that_waits_for_the_install_is_still_skipped(self):
        everywhere = ("npm", "node", "npx", "yarn", "pnpm", "eslint")
        for scripts, deps in (("eslint .", ("eslint",)), ("eslint . && cd web", ("eslint",)), ("npx eslint .", ("eslint",)),
                              ("yarn eslint .", ("eslint",)), ("pnpm exec biome check", ("@biomejs/biome",)),
                              ({"lint": "npm run lint:js", "lint:js": "eslint ."}, ("eslint",))):
            for node_modules in (True, False):
                with self.subTest(scripts=scripts, node_modules=node_modules):  # a global eslint is not the project's
                    linter = self.linter(scripts, deps, on_path=everywhere, node_modules=node_modules)
                    self.assertIsNone(linter["cmd"])
                    self.assertIn("run the package install first", linter["skip_reason"])
                    self.assertIsNotNone(self.linter(scripts, deps, ("eslint", "biome"), everywhere, node_modules)["cmd"])


def fake_checkers(calls: list):
    """tsc cannot resolve a component import; vue-tsc and svelte-check read components."""
    def run(cmd, cwd=None, timeout=None, env=None, merge_stderr=False):
        calls.append([Path(cmd[0]).stem, *cmd[1:]])
        tool, config = Path(cmd[0]).stem, Path(cmd[-1])
        data = json.loads(config.read_text("utf-8"))
        extends = data.get("extends")
        if extends and not (config.parent / extends).is_file():
            return common.CommandResult(2, f"error TS5083: Cannot read file '{(config.parent / extends).as_posix()}'.", "", False)
        if "--showConfig" in cmd:
            return common.CommandResult(0, json.dumps(data), "", False)
        errors = []
        for name in data.get("files", []):
            text = (config.parent / name).read_text("utf-8")
            for extension in (".vue", ".svelte", ".astro"):
                if tool == "tsc" and f"./App{extension}'" in text:
                    errors.append(f"{name}(1,17): error TS2307: Cannot find module './App{extension}' or its corresponding type declarations.")
            if "TYPE-ERROR" in text:
                errors.append(f"{name}(2,1): error TS2322: wrong")
        return common.CommandResult(2 if errors else 0, "\n".join(errors), "", False)
    return run


class F2ComponentFrameworks(unittest.TestCase):
    @contextlib.contextmanager
    def solution(self, package, extension=".vue", tools=("tsc",), extra=""):
        """The layout of the official templates: a solution with an app and a node configuration."""
        calls: list = []
        with TempProject() as project, mock.patch.object(types, "run_external", fake_checkers(calls)):
            for tool in tools:
                shim = project.write(f"node_modules/.bin/{tool}{'.cmd' if os.name == 'nt' else ''}", "")
                shim.chmod(0o755)
            project.write("package.json", json.dumps({"devDependencies": {"typescript": "5"}, **package}))
            project.write("tsconfig.json", '{"files": [], "references": [{"path": "./tsconfig.app.json"}, {"path": "./tsconfig.node.json"}]}')
            project.write("tsconfig.app.json", json.dumps({"files": ["src/main.ts"], "include": ["src/**/*.ts", f"src/**/*{extension}"],
                                                           "compilerOptions": {"composite": True}}))
            project.write("tsconfig.node.json", '{"files": ["vite.config.ts"], "include": ["vite.config.ts"]}')
            project.write("src/main.ts", f"import App from './App{extension}'\n{extra}\n")
            project.write("vite.config.ts", "export default {}\n")
            yield project, calls

    def audit(self, project):
        before = sorted(path for path in project.root.rglob("*"))
        lint_code, lint_out = run_main(lint, [str(project.root)])
        type_code, type_out = run_main(types, [str(project.root)])
        self.assertEqual(sorted(path for path in project.root.rglob("*")), before)
        return (lint_code, type_code), lint_out + type_out

    def test_a_vue_project_is_checked_with_vue_tsc(self):
        for package in ({"scripts": {"build": "vue-tsc -b && vite build"}}, {"scripts": {"type-check": "vue-tsc --build"}},
                        {"devDependencies": {"typescript": "5", "vue-tsc": "3"}}, {}):  # {}: installed, not declared
            with self.subTest(package), self.solution(package, tools=("tsc", "vue-tsc")) as (project, calls):
                codes, out = self.audit(project)
                self.assertEqual(codes, (0, 0), out)
                self.assertIn("compiler passed for 2 project(s)", out)  # the references are really checked
                checked = [call for call in calls if call[0] == "vue-tsc" and "--showConfig" not in call and "app" in Path(call[-1]).name]
                self.assertEqual(len(checked), 2)
                for call in checked:
                    self.assertIn("--noEmit", call)
                    self.assertNotIn("-b", call)
                    info = Path(call[call.index("--tsBuildInfoFile") + 1])
                    self.assertTrue(info.is_absolute(), info)  # tsc would write a relative one below the tsconfig folder
                    self.assertNotIn(project.root.resolve(), info.resolve().parents)

    def test_a_type_error_still_fails(self):
        for package, tools in (({"scripts": {"build": "vue-tsc -b"}}, ("tsc", "vue-tsc")), ({}, ("tsc", "vue-tsc")), ({}, ("tsc",))):
            with self.subTest(package=package, tools=tools), self.solution(package, tools=tools, extra="TYPE-ERROR") as (project, _):
                codes, out = self.audit(project)
                self.assertEqual(codes, (1, 1), out)
                self.assertIn(f"{tools[-1]} -p tsconfig.app.json (exit 2)", out)
                self.assertIn("error TS2322", out)

    def test_a_checker_that_is_not_installed_is_skipped(self):
        with self.solution({"scripts": {"build": "vue-tsc -b"}}) as (project, _):
            codes, out = self.audit(project)
            self.assertEqual(codes, (3, 3), out)
            self.assertIn("vue-tsc is not installed", out)
        with self.solution({}) as (project, _):  # nothing says how to check the components: the rest is checked
            codes, out = self.audit(project)
            self.assertEqual(codes, (0, 0), out)
            self.assertIn("SKIPPED (tsc for tsconfig.app.json: tsc cannot read the .vue files", out)
            self.assertIn("compiler passed for 1 project(s)", out)

    def test_svelte_check_reads_the_components_and_tsc_the_rest(self):
        package = {"scripts": {"check": "svelte-check --tsconfig ./tsconfig.app.json && tsc -p tsconfig.node.json"}}
        with self.solution(package, ".svelte", ("tsc", "svelte-check")) as (project, calls):
            codes, out = self.audit(project)
            self.assertEqual(codes, (0, 0), out)
            ran = {(call[0], Path(call[-1]).name) for call in calls if "--showConfig" not in call}
            self.assertEqual(ran, {("svelte-check", "tsconfig.app.json"), ("tsc", "tsconfig.node.json")})
            self.assertEqual([call[1:-1] for call in calls if call[0] == "svelte-check"][0], ["--tsconfig"])

    def test_a_checker_that_writes_into_the_project_never_runs(self):
        for package, extension in (
            ({"scripts": {"check": "svelte-kit sync && svelte-check"}, "devDependencies": {"typescript": "5", "@sveltejs/kit": "2"}}, ".svelte"),
            ({"devDependencies": {"typescript": "5", "@astrojs/check": "0.9"}}, ".astro"),
        ):
            with self.subTest(package), self.solution(package, extension, ("tsc", "svelte-check", "astro")) as (project, calls):
                codes, out = self.audit(project)
                self.assertIn("which writes generated types", out)
                self.assertNotIn(1, codes)
                self.assertEqual({call[0] for call in calls}, {"tsc"})

    def test_a_configuration_the_framework_generates(self):
        with self.solution({}) as (project, _):
            project.write("tsconfig.json", '{"extends": "./.svelte-kit/tsconfig.json"}')
            codes, out = self.audit(project)
            self.assertEqual(codes, (3, 3), out)
            self.assertIn("it extends .svelte-kit/tsconfig.json, which the framework generates", out)
            project.write("tsconfig.json", '{"extends": "./base.json"}')  # not generated: a broken configuration
            self.assertEqual(self.audit(project)[0], (1, 1))

    def test_what_a_package_declares(self):
        with TempProject() as project:
            project.write("package.json", json.dumps({"scripts": {"a": "run-p x", "b": "my-vue-tsc-fork"}}))
            project.write("web/package.json", json.dumps({"scripts": {"check": "astro check && vue-tsc -b"}}))
            self.assertEqual(types.declared_checkers(project.root / "tsconfig.json"), set())
            self.assertEqual(types.declared_checkers(project.root / "web/src/tsconfig.json"), {"astro check", "vue-tsc"})
            project.write("package.json", "[]")
            self.assertEqual(types.declared_checkers(project.root / "tsconfig.json"), set())


if __name__ == "__main__":
    unittest.main()
