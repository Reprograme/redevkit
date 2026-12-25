"""The output contract of the audits: verdict text, exit code, required checks, thresholds.

TAU-01 to TAU-04: 22 one-line mutations of kit/audits (five audits that always pass, a failing
linter reported as PASS, a Security Scan with ``--fail-on none``...) went through the whole suite.
Each audit runs here on a small project it must fail and on one it must pass, and both the exit
code, which the orchestrators read, and the printed verdict, which people read, are checked. The
two audits of a running page are in ``test_r7_contract_runtime.py``.
"""
from __future__ import annotations

import json
import sys
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

common = load_audit("audit_common")
runner = load_audit("validation_runner")
checklist = load_audit("checklist")
verify_all = load_audit("verify_all")
lint_runner = load_audit("lint_runner")
dependency_analyzer = load_audit("dependency_analyzer")
geo_checker = load_audit("geo_checker")
api_validator = load_audit("api_validator")

MOBILE = """import {{ Pressable, Text }} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

export default function App() {{
  AsyncStorage.setItem('{key}', 'abc');
  return (
    <Pressable style={{{{ height: {height} }}}} onPress={{save}}>
      <Text>ok</Text>
    </Pressable>
  );
}}
"""
HEAD = ('<title>Bakery in Lisbon</title><meta name="description" content="Fresh bread every day">'
        '<meta property="og:title" content="Bakery"><meta name="viewport" content="width=device-width, initial-scale=1">')
SPEC = {"openapi": "3.0.3", "info": {"title": "x", "version": "1"}}
OPERATION = {"/a": {"get": {"summary": "a", "responses": {"200": {"description": "ok"}}}}}

# audit -> ((files, arguments, text of the verdict) that must FAIL, the same that must PASS)
VERDICTS = {
    "security_scan": (
        ({"src/app.js": "eval(input);\n"}, ["--output", "summary"], "eval"),
        ({"src/app.js": "console.log(1);\n"}, ["--output", "summary"], "[OK] SECURE"),
    ),
    "dependency_analyzer": (
        ({"package.json": '{"dependencies": {"a": "*"}}', "package-lock.json": "{}"}, [],
         "[HIGH] package.json: Unbounded dependency version - a: *"),
        ({"package.json": '{"dependencies": {"a": "^1.0.0"}}', "package-lock.json": "{}"}, [],
         "[PASS] No dependency hygiene issues detected."),
    ),
    "type_coverage": (
        ({"a.ts": "".join(f"const x{n}: any = {n};\n" for n in range(60))}, [], "[X] TYPE SAFETY: 1 blocking issue(s)"),
        ({"a.ts": "const x: number = 1;\n"}, [], "[OK] TYPE SAFETY: ACCEPTABLE"),
    ),
    "ux_audit": (
        ({"src/page.tsx": '<img src="/x.png">'}, [], "STATUS: FAIL"),
        ({"src/page.tsx": '<img src="/x.png" alt="A cat">'}, [], "STATUS: PASS"),
    ),
    "accessibility_checker": (
        ({"src/page.tsx": '<img src="/x.png">\n<input type="text">\n'}, [], '"passed": false'),
        ({"src/page.tsx": "<p>ok</p>\n"}, [], '"passed": true'),
    ),
    "seo_checker": (
        ({"index.html": '<html><head></head><body><img src="a.png"></body></html>'}, [], '"passed": false'),
        ({"index.html": f'<html lang="en"><head>{HEAD}</head><body><h1>Bakery</h1></body></html>'}, [], '"passed": true'),
    ),
    "geo_checker": (
        ({"index.html": "<p>x</p>"}, [], '"passed": false'),
        ({"index.html": "<h1>Bakery</h1><h2>Bread</h2><h2>Cakes</h2>"}, [], '"passed": true'),
    ),
    "mobile_audit": (
        ({"App.tsx": MOBILE.format(key="token", height=10)}, [], "STATUS: FAIL"),
        ({"App.tsx": MOBILE.format(key="theme", height=48)}, [], "STATUS: PASS"),
    ),
    "react_performance_checker": (
        ({"src/a.jsx": "import { Button } from '@/components';\nexport default () => <Button />;\n",
          "src/components/index.js": "export * from './Button';\nexport * from './Card';\n"},
         ["--fail-on-warnings"], "[WARNINGS] (1)"),
        ({"src/a.jsx": "export default () => <p>ok</p>;\n"}, ["--fail-on-warnings"], "[SUCCESS] No major performance issues"),
    ),
    "bundle_analyzer": (
        ({"dist/app.js": "x" * (751 * 1024)}, [], "[HIGH]"),
        ({"dist/app.js": "x"}, [], "Assets: 1"),
    ),
    "i18n_checker": (
        ({"locales/en.json": '{"a": "A", "b": "B"}', "locales/pt.json": '{"a": "A"}'}, [], "[FAIL] Blocking i18n issues found."),
        ({"locales/en.json": '{"a": "A"}', "locales/pt.json": '{"a": "A"}'}, [], "[PASS] No blocking i18n issues."),
    ),
    "api_validator": (
        ({"openapi.json": json.dumps(SPEC)}, [], "[X] Fix critical issues before deployment"),
        ({"openapi.json": json.dumps({**SPEC, "paths": OPERATION})}, [], "[OK] API validation passed"),
    ),
    "test_runner": (
        ({"fake.py": "print('3 passed, 1 failed')\nraise SystemExit(1)\n"}, ["--cmd", f'"{sys.executable}" fake.py'], "[FAIL]"),
        ({"fake.py": "print('OK (3 tests, 4 assertions)')\n"}, ["--cmd", f'"{sys.executable}" fake.py'], "[PASS]"),
    ),
}


class Tau01VerdictAndExitCode(unittest.TestCase):
    def check(self, position: int, code: int) -> None:
        for name, cases in VERDICTS.items():
            files, arguments, text = cases[position]
            with self.subTest(name), TempProject() as project:
                for path, content in files.items():
                    project.write(path, content)
                got, out = run_main(load_audit(name), [str(project.root), *arguments])
                self.assertEqual(got, code, out)
                self.assertIn(text, out)

    def test_a_project_with_a_blocking_problem_exits_1(self):
        self.check(0, 1)

    def test_a_correct_project_exits_0(self):
        self.check(1, 0)

    def test_every_audit_of_the_suites_has_a_case(self):
        # lint_runner is below; the runtime audits are in test_r7_contract_runtime.py; schema_validator never fails.
        elsewhere = {"lint_runner", "lighthouse_audit", "playwright_runner", "schema_validator"}
        scripts = {spec.script[:-len(".py")] for module in (checklist, verify_all) for spec in module.SUITE}
        self.assertEqual(scripts, set(VERDICTS) | elsewhere)

    def test_schema_issues_are_advisory(self):
        schema = "model a {\n  name String\n}\n"
        with TempProject() as project:
            project.write("prisma/schema.prisma", schema)
            code, out = run_main(load_audit("schema_validator"), [str(project.root)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("No schema issues found!", out)

    def test_geo_passes_from_a_score_of_60(self):
        for score, expected in ((59, 1), (60, 0)):
            with self.subTest(score), TempProject() as project, \
                    mock.patch.object(geo_checker, "check_page",
                                      return_value={"file": "index.html", "score": score, "issues": [], "passed": []}):
                project.write("index.html", "<h1>x</h1>")
                code, out = run_main(geo_checker, [str(project.root)])
                self.assertEqual(code, expected, out)
                self.assertIn(f"AVERAGE GEO SCORE: {score}%", out)


class Tau02LintVerdict(unittest.TestCase):
    def lint(self, ruff_exit: int):
        def tool(name):
            return [sys.executable, "-c", f"raise SystemExit({ruff_exit})"] if name == "ruff" else None

        with TempProject("S7") as project, mock.patch.object(lint_runner, "python_tool", side_effect=tool):
            return run_main(lint_runner, [str(project.root)])

    def test_a_linter_that_exits_with_an_error_fails_the_audit(self):
        for exit_code in (1, 2):
            with self.subTest(exit_code):
                code, out = self.lint(exit_code)
                self.assertEqual(code, 1, out)
                self.assertIn("[FAIL] ruff", out)
                self.assertIn('"status": "failed"', out)

    def test_a_clean_linter_passes_the_audit(self):
        code, out = self.lint(0)
        self.assertEqual(code, 0, out)
        self.assertIn("[PASS] ruff", out)


class Tau03Orchestrators(unittest.TestCase):
    def suite(self, stop: bool):
        specs = (runner.CheckSpec("Bad", "bad.py", "X"), runner.CheckSpec("Good", "good.py", "X"))
        with TempProject() as project, mock.patch("builtins.print"):
            project.write("audits/bad.py", "raise SystemExit(1)\n")
            project.write("audits/good.py", "raise SystemExit(0)\n")
            results = runner.execute_suite(specs, project.root / "audits", project.root, None, stop)
        return [(result.name, result.status) for result in results], runner.suite_exit_code(results)

    def test_stop_on_fail_stops_and_lists_what_did_not_run(self):
        self.assertEqual(self.suite(True), ([("Bad", "failed"), ("Good", "skipped")], 1))
        self.assertEqual(self.suite(False), ([("Bad", "failed"), ("Good", "passed")], 1))

    def test_required_checks_and_the_security_threshold(self):
        # The list in kit/audits/README.md. `required` marks a SKIPPED check in the summary and the report.
        for module in (checklist, verify_all):
            with self.subTest(module.__name__):
                self.assertEqual({spec.name for spec in module.SUITE if spec.required},
                                 {"Security Scan", "Lint Check", "Lighthouse Audit"})
                security = next(spec for spec in module.SUITE if spec.name == "Security Scan")
                self.assertEqual(security.args, ("--output", "summary", "--fail-on", "high"))

    def test_a_skipped_required_check_is_named_in_the_summary(self):
        for required in (True, False):
            spec = runner.CheckSpec("Lint Check", "skip.py", "X", required=required)
            with self.subTest(required=required), TempProject() as project:
                project.write("audits/skip.py", "print('SKIPPED (no linter)')\nraise SystemExit(3)\n")
                with mock.patch.object(runner, "AUDITS_DIR", project.root / "audits"):
                    module = mock.Mock(main=lambda argv, spec=spec: runner.run_suite("T", "S", "d", (spec,), argv))
                    code, out = run_main(module, [str(project.root)])
                self.assertEqual(code, 3, out)
                self.assertEqual("Required check(s) SKIPPED (not verified): Lint Check" in out, required, out)


class Tau04DependencyRules(unittest.TestCase):
    def issues(self, files):
        with TempProject() as project:
            for path, content in files.items():
                project.write(path, content)
            return [(f["severity"], f["issue"]) for f in dependency_analyzer.analyze(project.root)["findings"]]

    def test_versions_that_accept_anything(self):
        for spec, expected in (("*", 1), ("latest", 1), ("next", 1), ("1.0.0", 0), ("^1.2.3", 0), ("~1.2", 0)):
            with self.subTest(spec):
                found = self.issues({"package.json": json.dumps({"dependencies": {"a": spec}}), "package-lock.json": "{}"})
                self.assertEqual(found, [("high", "Unbounded dependency version")] * expected)

    def test_missing_lock_file(self):
        manifest = json.dumps({"dependencies": {"a": "1.0.0"}})
        self.assertEqual(self.issues({"package.json": manifest}), [("high", "Missing JavaScript lock file")])
        self.assertEqual(self.issues({"package.json": manifest, "pnpm-lock.yaml": ""}), [])
        self.assertEqual(self.issues({"package.json": '{"name": "a"}'}), [])  # nothing to lock

    def test_requirements_files(self):
        self.assertEqual(self.issues({"requirements.txt": "requests>=2\nflask==3.0.0\n"}),
                         [("medium", "Python dependency is not exactly pinned")])
        self.assertEqual(self.issues({"requirements.txt": "flask==3.0.0\n"}), [])


class Tau04OtherRules(unittest.TestCase):
    def test_openapi_yaml_without_paths(self):
        for text, expected in (("openapi: 3.0.0\ninfo:\n  title: x\n", 1), ("openapi: 3.0.0\npaths:\n  /a:\n    get: {}\n", 0)):
            with self.subTest(text), TempProject() as project:
                project.write("openapi.yaml", text)
                code, out = run_main(api_validator, [str(project.root)])
                self.assertEqual(code, expected, out)
                self.assertEqual("[X] No paths defined" in out, bool(expected), out)

    def test_git_info_exclude_is_honoured(self):
        with TempProject() as project:
            project.write(".git/info/exclude", "secret/\n")
            project.write("secret/a.js", "x")
            project.write("src/a.js", "x")
            with_git = common.PathFilter(project.root)
            without = common.PathFilter(project.root, gitignore=False)
            self.assertEqual([path.name for path in with_git.walk(project.root) if path.parent.name == "secret"], [])
            self.assertTrue(with_git.is_excluded(project.root / "secret" / "a.js"))
            self.assertFalse(with_git.is_excluded(project.root / "src" / "a.js"))
            self.assertFalse(without.is_excluded(project.root / "secret" / "a.js"))


if __name__ == "__main__":
    unittest.main()
