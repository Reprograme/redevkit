"""R13: test_runner.py, validation_runner.py, lighthouse_audit.py, bundle_analyzer.py and schema_validator.py,
findings RUN-01 to RUN-08 of the audit of 2.1.0.

The outputs were captured from Playwright 1.66, Bun 1.5 and Lighthouse 13.9.1.
"""
from __future__ import annotations

import contextlib
import io
import json
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

audit_common = load_audit("audit_common")
bundle_analyzer = load_audit("bundle_analyzer")
lighthouse_audit = load_audit("lighthouse_audit")
schema_validator = load_audit("schema_validator")
test_runner = load_audit("test_runner")
validation_runner = load_audit("validation_runner")

UNITTEST = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.fail()\n"
JS_TEST = "test('a', () => { throw new Error('red') })\n"


def package(script=None, **more):
    return json.dumps({**({"scripts": {"test": script}} if script else {}), **more})


def json_tail(output):
    return json.loads(output[output.rindex("\n{\n") + 1:])


class SubfolderSuites(unittest.TestCase):
    """RUN-01."""

    NODE = {"package.json": package("node --test"), "test/root.test.js": "require('node:assert')\n"}
    PYTEST = {"backend/requirements.txt": "pytest\n", "backend/tests/test_a.py": "def test_a(): assert 0\n"}
    MOCHA = {"backend/package.json": package("mocha 'src/**/*.spec.ts'", name="@acme/server"), "backend/src/a.spec.ts": JS_TEST}

    def suites(self, *groups, pytest=True):
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name), \
                mock.patch.object(test_runner, "python_module_available", side_effect=lambda name, python=None: pytest):
            for files in groups:
                for name, content in files.items():
                    project.write(name, content)
            return test_runner.detect_test_framework(project.root)["other_suites"]

    def script(self, text, *groups, **more):
        return self.suites({"package.json": package(text, **more)}, *groups)

    def test_the_run_and_the_json_name_the_suite(self):
        done = audit_common.CommandResult(0, "ℹ tests 2\nℹ pass 2\nℹ fail 0\n", "", False)
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name), \
                mock.patch.object(test_runner, "run_external", return_value=done):
            for name, content in {**self.NODE, **self.PYTEST}.items():
                project.write(name, content)
            code, out = run_main(test_runner, [str(project.root)])
        self.assertEqual((code, json_tail(out)["status"], json_tail(out)["suites_not_run"]), (0, "passed", ["pytest (backend/)"]))
        self.assertRegex(out, r"(?m)^SKIPPED \(pytest \(backend/\) suite found, but the detected test command does not name it: ")
        self.assertIn("[PASS] All tests passed (not run: pytest (backend/))", out)

    def test_another_stack(self):
        web = {"frontend/package.json": package("vitest run"), "frontend/src/App.test.tsx": JS_TEST}
        root = {"requirements.txt": "pytest\n", "tests/test_a.py": "def test_a(): pass\n"}
        laravel = {"composer.json": json.dumps({"require-dev": {"phpunit/phpunit": "^11"}, "scripts": {"dev": "npm run dev"}}),
                   "vendor/bin/phpunit": ""}
        for expected, groups in (
            (["pytest (backend/)"], (self.NODE, self.PYTEST)),
            (["unittest (backend/)"], (self.NODE, {"backend/tests/test_a.py": UNITTEST})),  # no manifest
            (["go test (server/)"], (self.NODE, {"server/go.mod": "module x\n", "server/a_test.go": ""})),
            (["npm test (frontend/)"], (root, web)),
            (["npm test (frontend/)"], (laravel, web)),  # the npm of another composer script runs no test
            (["pytest (backend/)", "npm test (apps/web/)"], (self.NODE, self.PYTEST, {name.replace("frontend", "apps/web"): text
                                                                                       for name, text in web.items()})),
        ):
            with self.subTest(expected=expected, root=sorted(groups[0])):
                self.assertEqual(self.suites(*groups), expected)

    def test_the_same_stack_in_a_package_of_its_own(self):
        go = {"go.mod": "module x\n", "a_test.go": ""}
        crate = {"crates/core/Cargo.toml": "[package]\n", "crates/core/src/lib.rs": "#[test]\nfn a() {}\n"}
        workspace = '[workspace]\nmembers = ["crates/*"]\n'
        for expected, groups in (
            (["npm test (backend/)"], (self.NODE, self.MOCHA)),  # node --test does not read .spec.ts
            (["go test (tools/)"], (go, {"tools/go.mod": "module y\n", "tools/b_test.go": ""})),  # ./... stays in its module
            ([], ({"Cargo.toml": workspace}, crate)),
            (["cargo test (crates/core/)"], ({"Cargo.toml": workspace + "[package]\nname = 'x'\n"}, crate)),
            ([], ({"Cargo.toml": workspace + 'default-members = [".", "crates/core"]\n[package]\nname = "x"\n'}, crate)),
        ):
            with self.subTest(expected=expected, root=groups[0]):
                self.assertEqual(self.suites(*groups), expected)

    def test_a_command_that_names_the_folder(self):
        for script in ("node --test && cd backend && npm test", "node --test && npm --prefix backend test", "node --test && npm run test:backend",
                       "node --test && yarn workspace @acme/server test", "node --test && npm run test:api", "run-p 'test:*'",
                       'concurrently "npm:test:*"', 'concurrently "node --test" "npm run test:api"', "bash scripts/test.sh", "make test"):
            with self.subTest(script=script):
                manifest = json.dumps({"scripts": {"test": script, "test:api": "npm --prefix backend test"}})
                steps = {"scripts/test.sh": "node --test\n(cd backend && npm test)\n", "Makefile": "test:\n\t$(MAKE) -C backend test\n"}
                self.assertEqual(self.suites({"package.json": manifest}, steps, self.MOCHA), [])
        self.assertEqual(self.script("node --test", self.MOCHA, scripts={
            "test": "node --test", "posttest": "npm --prefix backend test"}), [])
        for script in ("node --test --exclude backend", "bash scripts/other.sh", "pnpm -r --filter '!backend' test"):
            self.assertEqual(self.script(script, self.MOCHA), ["npm test (backend/)"], script)

    def test_a_command_that_goes_through_the_packages(self):
        npm = {"workspaces": ["backend", "packages/*"]}
        for script in ("npm test --workspaces", "npm run test -ws --if-present", "yarn workspaces foreach -Ap run test", "turbo run test",
                       "pnpm -r test", "pnpm --recursive run test", "bun run --filter '*' test", "lerna run test", "nx run-many -t test",
                       "turbo run test --filter=...[main]"):
            self.assertEqual(self.script(script, self.MOCHA, **npm), [], script)
        # The workspaces alone run nothing, a filter runs what it names, and a folder outside them is not reached.
        for script in ("node --test", "pnpm --filter web test", "turbo run test --filter=web", "nx test web"):
            self.assertEqual(self.script(script, self.MOCHA, **npm), ["npm test (backend/)"], script)
        self.assertEqual(self.script("npm test --workspaces", self.MOCHA, workspaces=["packages/*"]), ["npm test (backend/)"])
        for text, expected in (("packages:\n  - 'packages/*'\n  # all\n  - backend\ncatalog:\n  - x\n", []),
                               ("packages: [packages/*]\n", ["npm test (backend/)"]), ("packages:\n  - '**'\n  - '!backend'\n", ["npm test (backend/)"])):
            self.assertEqual(self.script("pnpm -r test", self.MOCHA, {"pnpm-workspace.yaml": text}), expected, text)
        # A Python package of a Turborepo: its package.json runs pytest.
        self.assertEqual(self.script("turbo run test", self.PYTEST, {"backend/package.json": package("pytest")}), [])
        self.assertEqual(self.script("nx run-many -t test", self.PYTEST, {"backend/project.json": "{}"}), [])

    def test_a_runner_of_the_root_that_collects_the_folder(self):
        backend = {"backend/package.json": package("vitest run"), "backend/src/a.test.ts": JS_TEST}
        self.assertEqual(self.suites(self.NODE, backend), [])  # node --test reads every *.test.ts below
        for script, config, expected in (
            ("vitest run", "", True), ("vitest run --config vitest.config.ts", "", True), ("jest --ci", "", True), ("bun test", "", True),
            ("vitest run src", "", False), ("vitest run --dir src", "", False), ("node --test 'test/**/*.js'", "", False),
            ("node --import tsx --test '**/*.test.ts'", "", True), ("c8 node --test", "", True),
            ("vitest run", "test: { include: ['**/*.test.ts'], coverage: { include: ['src/**'], exclude: ['backend/**'] } }", True),
            ("vitest run", "test: { include: ['src/**/*.test.ts'] }", False), ("vitest run", "optimizeDeps: { include: ['react'] }", True),
            ("vitest run", "test: { exclude: [...configDefaults.exclude, 'backend/**'] }", False),
            ("vitest run", "test: { exclude: ['e2e/**'] }", True), ("vitest run", "test: { projects: ['backend', 'web'] }", True),
            ("vitest run", "// include: ['src/**']\ntest: {}", True),
        ):
            with self.subTest(script=script, config=config):
                self.assertEqual(self.script(script, backend, {"vitest.config.ts": f"export default {{ {config} }}\n"}),
                                 [] if expected else ["npm test (backend/)"])
        for options, expected in (({"roots": ["<rootDir>/src"]}, False), ({"testMatch": ["**/?(*.)+(spec|test).[jt]s?(x)"]}, True),
                                  ({"testPathIgnorePatterns": ["/node_modules/", "/backend/"]}, False), ({"projects": ["<rootDir>/backend"]}, True)):
            self.assertEqual(self.script("jest", backend, jest=options), [] if expected else ["npm test (backend/)"], options)

    def test_the_python_of_the_root_that_collects_the_folder(self):
        root = {"requirements.txt": "pytest\n", "tests/test_a.py": "def test_a(): pass\n"}
        backend = {**self.PYTEST, "backend/pyproject.toml": "[tool.pytest.ini_options]\n"}
        self.assertEqual(self.suites(root, backend), [])
        self.assertEqual(self.script("node --test && pytest", self.PYTEST), [])
        self.assertEqual(self.suites(self.NODE, root, backend), ["pytest"])  # the suite of the root holds it
        for text, expected in (("testpaths = tests backend/tests", []), ("testpaths =\n    tests\n    backend\n", []), ("testpaths = tests", 1),
                               ("addopts = --ignore=backend", 1), ("norecursedirs = backend .git", 1), ("norecursedirs = old", [])):
            self.assertEqual(self.suites(root, backend, {"pytest.ini": f"[pytest]\n{text}\n"}), expected and ["pytest (backend/)"], text)

    def test_folders_without_a_suite_of_the_project(self):
        kotlin = "class ExampleUnitTest {\n  @Test fun a() {}\n}\n"
        for files in (
            {"frontend/package.json": package("react-scripts test"), "frontend/src/App.js": ""},  # nothing to run
            {"frontend/package.json": package('echo "Error: no test specified" && exit 1'), "frontend/a.test.jsx": ""},
            {"backend/pyproject.toml": "[tool.pytest.ini_options]\n", "backend/app.py": ""},
            {"scripts/test_data.py": "ROWS = 3\n"},
            {"examples/requirements.txt": "pytest\n", "examples/test_a.py": "def test_a(): pass\n"},
            {"examples/api/requirements.txt": "pytest\n", "examples/api/test_a.py": "def test_a(): pass\n"},
            {"node_modules/x/package.json": package("mocha"), "vendor/requirements.txt": "pytest\n", "vendor/test_a.py": "def test_a(): pass\n"},
            {".venv/requirements.txt": "pytest\n", ".venv/test_a.py": "def test_a(): pass\n"},
            {"env3/pyvenv.cfg": "", "env3/requirements.txt": "pytest\n", "env3/test_a.py": "def test_a(): pass\n"},
            {"android/build.gradle": "", "android/app/src/test/java/ExampleUnitTest.kt": kotlin},
        ):
            with self.subTest(files=sorted(files)):
                self.assertEqual(self.suites(self.NODE, files), [])
        self.assertEqual(self.suites(self.NODE, {"android/build.gradle": "", "android/app/src/test/java/PayTest.kt": kotlin}), ["gradle (android/)"])

    def test_long_configuration_lines_take_linear_time(self):
        for text in ("include: [" * 8000, "exclude: ['" * 8000, "coverage: {" * 8000, "packages:" + "\n " * 40000, "coverage: { a: { " * 5000):
            started = time.monotonic()
            test_runner._config_reaches(text, "backend")
            with TempProject() as project:
                project.write("pnpm-workspace.yaml", text)
                test_runner._workspace_patterns(project.root)
            self.assertLess(time.monotonic() - started, 5, text[:20])


class FlakyTests(unittest.TestCase):
    """RUN-02."""

    FLAKY = ("Running 2 tests using 1 worker\n\n  1 flaky\n    [chromium] › a.spec.ts:3:1 › a ─────\n  1 passed (1.2m)\n")

    def run_tests(self, output):
        done = audit_common.CommandResult(0, output, "", False)
        with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
            return run_main(test_runner, [str(project.root), "--cmd", "node run.js"])

    def test_a_retry_does_not_hide_them(self):
        code, out = self.run_tests(self.FLAKY)
        data = json_tail(out)
        self.assertEqual((code, data["tests_passed"], data["tests_flaky"]), (0, 2, 1))  # the verdict stays
        self.assertIn("[PASS] All tests passed (1 only in a retry)\n", out)
        self.assertRegex(out, r"(?m)^FLAKY: 1 test\(s\) failed and passed only in a retry")
        code, out = self.run_tests(self.FLAKY.replace("  1 flaky\n    [chromium] › a.spec.ts:3:1 › a ─────\n", ""))
        self.assertEqual((code, json_tail(out)["tests_flaky"]), (0, 0))
        self.assertNotIn("FLAKY", out)

    def test_an_empty_ci_reaches_the_command(self):  # --cmd "CI= npx --no-install playwright test"
        self.assertEqual(test_runner.parse_command("CI= npx --no-install playwright test")[0], {"CI": ""})
        self.assertEqual(audit_common.command_env({"CI": ""})["CI"], "")


class PytestOnlyTests(unittest.TestCase):
    """RUN-03."""

    def suites(self, files, installed=("django",)):
        with TempProject() as project, mock.patch.object(
                test_runner, "python_module_available", side_effect=lambda name, python=None: name in installed):
            for name, content in files.items():
                project.write(name, content)
            info = test_runner.detect_test_framework(project.root)
            return info["framework"], info["other_suites"]

    def test_tests_that_unittest_cannot_see(self):
        base = {"requirements.txt": "requests\n", "tests/test_a.py": UNITTEST}
        for extra in ({"tests/test_b.py": "def test_b(): assert 0\n"}, {"src/app/test_c.py": UNITTEST}, {"tests/calc_test.py": UNITTEST}):
            with self.subTest(extra=extra):
                self.assertEqual(self.suites({**base, **extra}), ("unittest", ["pytest"]))
                self.assertEqual(self.suites({**base, **extra}, installed=("pytest",)), ("pytest", []))
        self.assertEqual(self.suites({**base, "tests/helpers.py": "def test_data(): pass\n"}), ("unittest", []))

    def test_tests_that_django_cannot_see(self):
        base = {"manage.py": "import django\n", "requirements.txt": "django\n", "polls/tests.py": UNITTEST, "tests/unit/test_x.py": UNITTEST}
        self.assertEqual(self.suites(base), ("django", []))
        self.assertEqual(self.suites({**base, "polls/test_views.py": "def test_view(): assert 0\n"}), ("django", ["pytest"]))
        self.assertEqual(self.suites({**base, "worker/requirements.txt": "x\n", "worker/tests/test_job.py": UNITTEST}),
                         ("django", ["unittest (worker/)"]))  # no __init__.py: the discovery of Django stops there


class BunFilter(unittest.TestCase):
    """RUN-08."""

    OUTPUT = ("a test: bun test v1.5.0 (1a2b3c4d)\na test: \na test:  2 pass\na test:  0 fail\na test: Ran 2 tests across 1 file. [9.00ms]\n"
              "a test: Exited with code 0\nb test: bun test v1.5.0 (1a2b3c4d)\nb test:  1 pass\nb test:  0 fail\n"
              "b test: Ran 1 test across 1 file. [8.00ms]\nb test: Exited with code 0\n")

    def result(self, output, code=0):
        with TempProject() as project, mock.patch.object(
                test_runner, "run_external", return_value=audit_common.CommandResult(code, output, "", False)):
            result = test_runner.run_tests(["bun"], project.root, framework="npm test")
        return result["status"], result["tests_run"], result["tests_failed"]

    def test_the_tests_of_every_package_count(self):
        self.assertEqual(self.result(self.OUTPUT), ("passed", 3, 0))
        self.assertEqual(self.result(self.OUTPUT.replace("b test:  0 fail", "b test:  1 fail").replace(
            "b test: Exited with code 0", "b test: Exited with code 1"), 1)[0], "failed")
        self.assertEqual(self.result("a build: bundled 3 modules\na build: Exited with code 0\n")[0], "skipped")


class LighthouseRedirect(unittest.TestCase):
    """RUN-04."""

    def audit(self, asked, final, score=0.9):
        warnings = [f"The page may not be loading as expected because your test URL ({asked}) was redirected to {final}."] if asked != final else []
        categories = {key: {"score": score, "auditRefs": []} for key, _ in lighthouse_audit.CATEGORIES}

        def run(command, **_):
            path = next(word for word in command if word.startswith("--output-path=")).split("=", 1)[1]
            Path(path).write_text(json.dumps({"finalDisplayedUrl": final, "runWarnings": warnings, "categories": categories, "audits": {}}), "utf-8")
            return audit_common.CommandResult(0, "", "", False)

        with mock.patch.object(lighthouse_audit, "which", return_value="lighthouse"), \
                mock.patch.object(lighthouse_audit, "run_external", side_effect=run):
            code, out = run_main(lighthouse_audit, [asked])
        return code, json.loads(out), validation_runner._skip_notes(out)

    def test_the_page_that_was_measured_is_named(self):
        code, data, notes = self.audit("http://localhost:3000/dashboard", "http://localhost:3000/login?next=%2Fdashboard")
        self.assertEqual((code, data["passed"], data["final_url"]), (0, True, "http://localhost:3000/login?next=%2Fdashboard"))
        self.assertEqual(len(data["warnings"]), 1)
        self.assertEqual(notes, [data["note"]])  # the summary of the orchestrators shows it
        self.assertIn("/dashboard was not measured: it led to http://localhost:3000/login", data["note"])

    def test_the_same_page_has_no_note(self):
        for asked, final in (("http://a.com", "https://www.a.com/"), ("http://a.com/", "http://a.com/pt"), ("http://a.com/blog", "http://a.com/pt-BR/blog/"),
                             ("http://a.com/x", "http://a.com/x#top")):
            code, data, notes = self.audit(asked, final)
            self.assertEqual((code, data["final_url"], notes), (0, final, []), asked)
            self.assertNotIn("note", data)
        for asked, final in (("http://a.com/", "http://a.com/login"), ("http://a.com/", "https://sso.example.com/"), ("http://a.com/a", "http://a.com/a/b")):
            self.assertEqual(len(self.audit(asked, final)[2]), 1, asked + final)


class ServerBundles(unittest.TestCase):
    """RUN-05."""

    BIG = "x" * (900 * 1024)

    def analyze(self, files, *options):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            code, out = run_main(bundle_analyzer, [str(project.root), "--output", "json", *options])
        return code, json.loads(out)

    def test_code_of_the_server_is_not_a_payload(self):
        for files in (
            {"dist/client/_astro/a.js": "a", "dist/server/entry.mjs": self.BIG},
            {"dist/shop/browser/main.js": "a", "dist/shop/server/chunks/a.mjs": self.BIG},
            {"dist/_astro/a.js": "a", "dist/_worker.js/index.js": self.BIG},
            {"dist/assets/a.js": "a", "dist/cli.js": self.BIG, "package.json": json.dumps({"bin": {"x": "./dist/cli.js"}})},
            {"dist/assets/a.js": "a", "dist/main.js": self.BIG,
             "package.json": json.dumps({"scripts": {"start": "nest start", "start:prod": "node --enable-source-maps dist/main"}})},
        ):
            with self.subTest(files=sorted(files)):
                code, report = self.analyze(files)
                self.assertEqual((code, report["asset_count"], report["server_files_not_counted"]), (0, 1, 1))

    def test_what_the_browser_loads_still_counts(self):
        for files in (
            {"dist/client/assets/server/a.js": self.BIG, "dist/client/assets/client/b.js": ""}, {"dist/server/a.js": self.BIG},
            {"dist/assets/a.js": self.BIG, "package.json": json.dumps({"main": "dist/assets/a.js", "scripts": {"build": "node dist/assets/a.js"}})},
            {"dist/client/a.js": self.BIG, "dist/server/a.js": ""},
        ):
            with self.subTest(files=sorted(files)):
                self.assertEqual(self.analyze(files)[0], 1)

    def test_a_package_for_node_only_is_skipped(self):
        cli = {"dist/cli.mjs": self.BIG, "package.json": json.dumps({"bin": "dist/cli.mjs"})}
        code, report = self.analyze(cli)
        self.assertEqual((code, report["verdict"]), (3, "SKIPPED (no JavaScript or CSS asset for the browser in dist; nothing to measure)"))
        self.assertEqual(self.analyze({"dist/lib.js": self.BIG, ".redevkit/audit-ignore": "dist/\n"})[0], 3)  # the documented way out
        self.assertEqual(self.analyze({"dist/a.js": self.BIG, "package.json": "[1"})[0], 1)


class SkippedReasons(unittest.TestCase):
    """RUN-06."""

    def test_the_summary_says_why_nothing_ran(self):
        script = 'print("SKIPPED (eslint is not installed (run the package install first))")\nprint("SKIPPED (no linter could run)")\nraise SystemExit(3)\n'
        flaky = 'print("FLAKY: 1 test(s) failed and passed only in a retry: not green, record them in the report")\n'
        with TempProject() as project, contextlib.redirect_stdout(io.StringIO()) as out:
            project.write("lint.py", script)
            project.write("tests.py", flaky)
            results = [validation_runner.run_check(validation_runner.CheckSpec(name, f"{name}.py", "P1", required=True), project.root, project.root, None)
                       for name in ("lint", "tests")]
            code = validation_runner.print_summary("S", results, datetime.now(timezone.utc))
        lint, tests = results
        self.assertEqual((lint.status, lint.reason, lint.notes),
                         ("skipped", "no linter could run", ["SKIPPED (eslint is not installed (run the package install first))"]))
        summary = out.getvalue().split("Checks: 2")[1]
        self.assertRegex(summary, r"\[SKIPPED\] \(required\) P1 / lint - SKIPPED \(no linter could run\)\n +SKIPPED \(eslint is not installed")
        self.assertEqual((code, tests.status, len(tests.notes)), (0, "passed", 1))
        self.assertRegex(summary, r"\[PASS\] P1 / tests\n +FLAKY: 1 test")

    def test_a_single_reason_is_not_repeated(self):
        with TempProject() as project, contextlib.redirect_stdout(io.StringIO()):
            project.write("a.py", 'print("SKIPPED (no URL)")\nraise SystemExit(3)\n')
            result = validation_runner.run_check(validation_runner.CheckSpec("a", "a.py", "P1"), project.root, project.root, None)
        self.assertEqual((result.reason, result.notes), ("no URL", []))


class PrismaWithoutModels(unittest.TestCase):
    """RUN-07."""

    SOURCE = 'datasource db {\n  provider = "postgresql"\n}\n'

    def run_schema(self, files):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            return run_main(schema_validator, [str(project.root)])

    def test_nothing_read_is_not_a_pass(self):
        for text in ("", "this is not prisma {{{", self.SOURCE, "// model User {\n// }\n", "model User {\n  id Int @id\n"):
            code, out = self.run_schema({"prisma/schema.prisma": text})
            self.assertEqual(code, 3, text)
            self.assertRegex(out, r"(?m)^SKIPPED \(no model found in the Prisma schema")
            self.assertNotIn("No schema issues found", out)

    def test_a_model_or_an_enum_is_checked(self):
        model = "model User {\n  id Int @id\n  createdAt DateTime\n}\n"
        self.assertEqual(self.run_schema({"prisma/schema.prisma": self.SOURCE, "prisma/models/user.prisma": model})[0], 0)
        code, out = self.run_schema({"prisma/schema.prisma": "enum role {\n  ADMIN\n}\n"})
        self.assertEqual(code, 0)
        self.assertIn("Enum 'role' should be PascalCase", out)


if __name__ == "__main__":
    unittest.main()
