"""Review 8, slice core: regression tests for AUC-01 to AUC-25 and TAA-09.

audit_common (path filter, pyproject.toml without tomllib, UTF-16), code_state, lint_runner, type_coverage,
dependency_analyzer, bundle_analyzer, api_validator, schema_validator and the output of a failed check.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

common = load_audit("audit_common")
security = load_audit("security_scan")
pqc = load_audit("pqc_audit")
code_state = load_audit("code_state")
lint = load_audit("lint_runner")
types = load_audit("type_coverage")
deps = load_audit("dependency_analyzer")
bundle = load_audit("bundle_analyzer")
api = load_audit("api_validator")
schema = load_audit("schema_validator")
runner = load_audit("validation_runner")

SHIM = ".cmd" if os.name == "nt" else ""
AWS_KEY = "AKIA" + "Q7RSTUVWX2YZ3ABC"  # the shape of a key, split so that this file holds none


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                    "-c", "core.autocrlf=false", *args], cwd=str(root), check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


def commit(project, *paths: str) -> None:
    if not (project.root / ".git").exists():
        git(project.root, "init", "-q", ".")
    git(project.root, "add", "-f", "--", *(paths or (".",)))
    git(project.root, "commit", "-q", "-m", "x")


def write_all(project, files: dict) -> None:
    for name, text in files.items():
        project.write(name, text)


def install(project, folder: str, name: str, windows: str, posix: str) -> None:
    path = project.write(f"{folder}/{name}{SHIM}", "")
    path.write_bytes((f"@echo off\r\n{windows}\r\n" if SHIM else f"#!/bin/sh\n{posix}\n").encode("utf-8"))
    path.chmod(0o755)


def walked(project, **options) -> list:
    path_filter = common.PathFilter(project.root, **options)
    return [path_filter.relative(path) for path in path_filter.walk()]


def fingerprint(project) -> str:
    return code_state.compute(project.root)["tree_fingerprint"]


class TrackedFilesAreNotIgnored(unittest.TestCase):
    """AUC-01 (and AUS-01)."""

    def test_a_secret_committed_before_it_was_ignored_is_found(self):
        with TempProject() as project:
            write_all(project, {".env": f"AWS_ACCESS_KEY_ID={AWS_KEY}\n", "app.js": "export const a = 1;\n",
                                "server.key": "-----BEGIN RSA PRIVATE " + "KEY-----\nAAAA\n"})
            commit(project)
            project.write(".gitignore", ".env\n*.key\n")
            commit(project)
            code, out = run_main(security, [str(project.root), "--output", "summary"])
            pqc_code, pqc_out = run_main(pqc, [str(project.root), "--fail-on", "critical"])
        self.assertEqual(code, 1, out)
        self.assertNotIn("[OK] SECURE", out)
        self.assertEqual(pqc_code, 1, pqc_out)
        self.assertIn("server.key", pqc_out)

    def test_a_local_ignored_file_is_still_not_read(self):
        with TempProject() as project:
            write_all(project, {".gitignore": ".env\n", "app.js": "export const a = 1;\n"})
            commit(project)
            project.write(".env", f"AWS_ACCESS_KEY_ID={AWS_KEY}\n")
            self.assertEqual(run_main(security, [str(project.root), "--output", "summary"])[0], 0)

    def test_an_ignored_folder_shows_only_its_tracked_files(self):
        with TempProject() as project:
            write_all(project, {"uploads/.gitkeep": "", "uploads/keep/a.txt": "a", "app.js": "1"})
            commit(project)
            project.write(".gitignore", "uploads/\n")
            write_all(project, {"uploads/local.env": "x", "uploads/keep/local.txt": "x", "uploads/private/deep/x.txt": "x"})
            self.assertEqual(walked(project), [".gitignore", "app.js", "uploads/.gitkeep", "uploads/keep/a.txt"])
            path_filter = common.PathFilter(project.root)
            self.assertTrue(path_filter.is_excluded("uploads/private", True))
            self.assertTrue(path_filter.is_excluded("uploads/private/deep/x.txt"))
            self.assertFalse(path_filter.is_excluded("uploads/keep/a.txt"))

    def test_the_other_layers_apply_to_tracked_files_too(self):
        with TempProject() as project:
            write_all(project, {".gitignore": "dist/\nlegacy/\n", "dist/app.js": "1", "legacy/a.js": "1",
                                "old/b.js": "1", "src/a.min.js": "1", "src/a.js": "1"})
            commit(project)
            self.assertEqual(walked(project, user_patterns=["old/"]), [".gitignore", "legacy/a.js", "src/a.js"])

    def test_a_project_in_a_subfolder_of_the_repository(self):
        with TempProject() as project:
            write_all(project, {"web/.env": "x", "web/a.js": "1"})
            commit(project)
            project.write("web/.gitignore", ".env\n")
            path_filter = common.PathFilter(project.root / "web")
            found = [path_filter.relative(path) for path in path_filter.walk()]
        self.assertEqual(found, [".env", ".gitignore", "a.js"])

    def test_without_git_the_rules_apply_to_every_file_and_a_repository_says_so(self):
        with TempProject() as project:
            write_all(project, {".env": "x", "a.js": "1"})
            commit(project)
            project.write(".gitignore", ".env\n")
            with mock.patch.object(common, "which", return_value=None):
                path_filter = common.PathFilter(project.root)
                found = [path_filter.relative(path) for path in path_filter.walk()]
                self.assertIn("did not list the tracked files", path_filter.describe())
            self.assertEqual(found, [".gitignore", "a.js"])
            self.assertEqual(common.PathFilter(project.root).describe(), "Excluded: defaults + .gitignore")
        with TempProject() as project, mock.patch.object(common, "which", return_value=None):
            if not any((folder / ".git").exists() for folder in project.root.resolve().parents):  # TEMP may be in a repository
                self.assertEqual(common.PathFilter(project.root).describe(), "Excluded: defaults + .gitignore")


class SourceFoldersWithAnOutputName(unittest.TestCase):
    """AUC-03 and AUC-04."""

    SOURCE = ("src/commands/build/index.js", "app/vendor/page.tsx", "app/coverage/page.tsx", "lib/out/a.js", "src/dist/a.js")
    OUTPUT = {
        "build/a.js": (), "dist/a.js": (), "vendor/a.js": (), "coverage/a.js": (), "out/a.js": (),
        "packages/a/dist/a.js": ("packages/a/package.json",), "packages/a/coverage/a.js": ("packages/a/package.json",),
        "android/app/build/a.js": ("android/app/build.gradle",), "api/vendor/a.go": ("api/go.mod",),
        "public/vendor/a.js": (), "public/build/assets/a.js": (), "wwwroot/lib/bootstrap/dist/a.js": (),
        "plugins/x/vendor/a.php": ("plugins/x/vendor/autoload.php",), "reports/coverage/a.js": ("reports/coverage/lcov.info",),
        "src/node_modules/b/index.js": (), "src/.next/a.js": (),
    }

    def test_source_is_read_and_output_is_not(self):
        with TempProject() as project:
            project.write("package.json", "{}")
            for name in self.SOURCE:
                project.write(name, "x")
            for name, others in self.OUTPUT.items():
                write_all(project, {name: "x", **{other: "" for other in others}})
            found = walked(project)
        for name in self.SOURCE:
            self.assertIn(name, found)
        for name in self.OUTPUT:
            self.assertNotIn(name, found)

    def test_the_security_scan_reads_a_command_called_build(self):
        with TempProject() as project:
            project.write("package.json", "{}")
            project.write("src/commands/build/index.js", f'const key = "{AWS_KEY}";\neval(process.argv[2]);\n')
            code, out = run_main(security, [str(project.root), "--output", "summary"])
        self.assertEqual(code, 1, out)

    def test_the_user_can_still_exclude_it(self):
        with TempProject() as project:
            project.write("src/build/a.js", "x")
            self.assertEqual(walked(project, user_patterns=["build/"]), [])

    def test_untracked_source_changes_the_code_state_and_output_does_not(self):
        with TempProject() as project:
            write_all(project, {"src/a.py": "a = 1\n", "package.json": "{}", "packages/a/package.json": "{}"})
            commit(project)
            before = fingerprint(project)
            write_all(project, {"dist/a.js": "x", "packages/a/dist/a.js": "x", "src/node_modules/b/i.js": "x"})
            self.assertEqual(fingerprint(project), before)
            for name in ("src/build/index.py", "lib/vendor/a.py", "app/coverage/a.py", "src/commands/build/a.py"):
                with self.subTest(name):
                    project.write(name, "v1\n")
                    added = fingerprint(project)
                    self.assertNotEqual(added, before)
                    project.write(name, "v2\n")
                    before = fingerprint(project)
                    self.assertNotEqual(added, before)


class GitignorePatterns(unittest.TestCase):
    """AUC-05 and AUC-25."""

    def test_a_whitelist_does_not_bring_back_the_defaults(self):
        files = {".gitignore": "*\n!*/\n!*.py\n!*.json\n!.gitignore\n", "package.json": "{}", "src/a.py": "1", "src/b.txt": "1",
                 "node_modules/left-pad/package.json": "{}", ".venv/lib/x.py": "1", "dist/a.py": "1"}
        with TempProject() as project:
            write_all(project, files)
            self.assertEqual(walked(project), [".gitignore", "package.json", "src/a.py"])
            self.assertIn("node_modules/left-pad/package.json", walked(project, user_patterns=["!node_modules/"]))

    def test_a_rule_that_names_the_folder_still_does(self):
        with TempProject() as project:
            write_all(project, {".gitignore": "!dist/\n!node_modules/\n", "dist/a.js": "1", "node_modules/b/a.js": "1"})
            self.assertEqual(walked(project), [".gitignore", "dist/a.js"])

    def test_posix_classes(self):
        for pattern, yes, no in (
            ("tmp[[:digit:]]", ("tmp1",), ("tmpd", "tmp:", "tmp[")),
            ("x[![:digit:]]", ("xa",), ("x1", "x/")),
            ("x[[:alpha:]_]", ("xb", "x_"), ("x1", "x:")),
            ("x[[:punct:]]", ("x-", "x]", "x["), ("xa", "x/", "x ")),
            ("x[a-c]", ("xb",), ("xd",)), ("x[!]]", ("xa",), ("x]",)), ("x[]a]", ("x]", "xa"), ("xb",)),
        ):
            rule = common.compile_pattern(pattern)
            for name in yes:
                self.assertTrue(rule.matches(name, False), (pattern, name))
            for name in no:
                self.assertFalse(rule.matches(name, False), (pattern, name))
        self.assertIsNone(common.compile_pattern("x[[:nothing:]]"))


class PyprojectWithoutTomllib(unittest.TestCase):
    """AUC-02."""

    CASES = {
        '[project]\nname = "x"\n[project.optional-dependencies]\nweb = ["flask"]\n': True,
        '[project.optional-dependencies] # extras\n\n# web\n"web" = ["flask"]\n': True,
        '[project.optional-dependencies]\npython = ["ipython"]\n': True,
        '[project]\noptional-dependencies.web = ["flask"]\n': True,
        '[project]\noptional-dependencies = {web = ["flask"]}\n': True,
        '[project]\ndependencies = [\n  # one\n  "flask>=3",\n]\n': True,
        'project.dependencies = ["flask"]\n': True,
        '[dependency-groups]\ndev = ["pytest"]\n': True,
        '[tool.poetry.dependencies]\npython = "^3.9"\nflask = "3"\n': True,
        '[tool.poetry.dependencies.flask]\nversion = "3"\n': True,
        '[tool.poetry]\ndependencies = {python = "^3.9", flask = "3"}\n': True,
        '[tool.poetry.group.dev.dependencies]\npytest = "8"\n': True,
        '[project.optional-dependencies]\n\n[tool.ruff]\nselect = ["E"]\n': False,
        '[project]\nname = "x"\ndependencies = []\noptional-dependencies = {}\n': False,
        '[project]\ndependencies = [\n  # none yet\n]\n': False,
        '[tool.poetry.dependencies]\npython = "^3.9"\n': False,
        '[tool.poetry]\ndependencies = {python = "^3.9"}\n': False,
        '[tool.uv]\ndev-dependencies = ["pytest"]\n': False,
        '[tool.hatch.envs.default]\ndependencies = ["pytest"]\n': False,
        '[project]\ndescription = """\n[project.optional-dependencies]\nweb = 1\n"""\n': False,
    }

    def test_the_line_scan_answers_as_tomllib(self):
        for text, expected in self.CASES.items():
            with self.subTest(text), mock.patch.dict(sys.modules, {"tomllib": None}):  # import tomllib fails, as in 3.9
                self.assertEqual(common._pyproject_declares(text), expected)

    @unittest.skipIf(sys.version_info < (3, 11), "tomllib is in the standard library from 3.11 on")
    def test_the_cases_are_right(self):
        for text, expected in self.CASES.items():
            with self.subTest(text):
                self.assertEqual(common._pyproject_declares(text), expected)


class Utf16Files(unittest.TestCase):
    """AUC-06."""

    def utf16(self, project, name: str, text: str) -> None:
        project.write(name, "").write_bytes(b"\xff\xfe" + text.replace("\n", "\r\n").encode("utf-16-le"))

    def test_requirements_types_and_audit_ignore(self):
        with TempProject() as project:
            self.utf16(project, "requirements.txt", "flask>=1.0\nrequests\nruff==0.14.0\n")
            found = deps.analyze(project.root)["findings"]
            self.assertTrue(lint.uses_python_tool(project.root, "ruff"))
            self.utf16(project, "src/a.ts", "export let a: any;\n" * 30)
            code, out = run_main(types, [str(project.root)])
            self.utf16(project, ".redevkit/audit-ignore", "src/\n")
            self.assertEqual(walked(project), ["requirements.txt"])
        self.assertEqual([item["detail"] for item in found], ["flask>=1.0", "requests"])
        self.assertEqual(code, 1, out)
        self.assertIn("30 explicit 'any'", out)

    def test_a_utf16_gitignore_hides_nothing_because_git_does_not_read_it(self):
        with TempProject() as project:
            self.utf16(project, ".gitignore", ".env\n")
            project.write(".env", "x")
            self.assertIn(".env", walked(project))


class CodeStateStatus(unittest.TestCase):
    """TAA-09."""

    def test_untracked_files_are_shown_whatever_the_git_configuration(self):
        with TempProject() as project:
            project.write("a.js", "1")
            commit(project)
            git(project.root, "config", "status.showUntrackedFiles", "no")
            project.write("new.js", "1")
            state = code_state.compute(project.root)
        self.assertEqual((state["working_tree"], state["changed_files"]), ("dirty", ["?? new.js"]))


class LintRunner(unittest.TestCase):
    def linters(self, files: dict) -> dict:
        with TempProject() as project:
            write_all(project, files)
            return {item["name"]: item for item in lint.detect_project_type(project.root)["linters"]}

    def test_every_python_project_the_readme_names_is_recognised(self):  # AUC-07
        for files in ({"Pipfile": '[dev-packages]\nruff = "*"\n'}, {"ruff.toml": ""}, {"mypy.ini": "[mypy]\n"},
                      {"requirements-dev.txt": "ruff==0.14.0\n"}, {f".venv/{'Scripts' if SHIM else 'bin'}/ruff{SHIM}": ""}):
            with self.subTest(files), TempProject() as project:
                write_all(project, {"app.py": "a = 1\n", **files})
                for path in project.root.rglob("ruff*"):
                    path.chmod(0o755)
                info = lint.detect_project_type(project.root)
                self.assertEqual((info["type"], [item["name"] for item in info["linters"]]), ("python", ["ruff", "mypy"]))
        self.assertEqual(self.linters({"package.json": "{}", "requirements/readme.md": "ruff"}), {})

    def test_mypy_gets_a_path_only_when_the_configuration_names_none(self):  # AUC-08
        own = "[mypy]\nfiles = src\n"
        for files, dot in (
            ({"pyproject.toml": '[tool.mypy]\nfiles = ["src"]\n'}, False),
            ({"pyproject.toml": '[tool.mypy] # types\nstrict = true\npackages = "app"\n\n[tool.x]\na = 1\n'}, False),
            ({"mypy.ini": own}, False), ({".mypy.ini": "[mypy]\nmodules: app\n"}, False),
            ({"setup.cfg": "[mypy]\nfiles =\n    src\n    tests\n"}, False),
            ({"mypy.ini": "[mypy]\nstrict = True\n", "pyproject.toml": '[tool.mypy]\nfiles = ["src"]\n'}, True),  # no merge
            ({"mypy.ini": "", "setup.cfg": own}, True),
            ({"pyproject.toml": "[tool.mypy]\nstrict = true\n"}, True),
            ({"pyproject.toml": "[tool.mypy]\nfiles = []\n"}, True),
            ({"mypy.ini": "[mypy]\nfiles =\nstrict = True\n"}, True),
            ({"pyproject.toml": '[tool.mypy]\nstrict = true\n[tool.x]\nfiles = ["src"]\n'}, True),
        ):
            with self.subTest(files), mock.patch.object(lint, "python_tool", return_value=["mypy"]):
                self.assertEqual(self.linters(files)["mypy"]["cmd"][-1] == ".", dot)

    @unittest.skipUnless(shutil.which("npm"), "npm is not installed")
    def test_the_summary_of_a_failed_linter_is_shown(self):  # AUC-09
        script = ("for (let i = 0; i < 300; i++) console.log('src/file' + i + '.js: error no-unused-vars');\n"
                  "console.log('[TIMEOUT] of the linter');console.error('THE-SUMMARY 300 problems');process.exitCode = 1;\n")
        with TempProject() as project:
            write_all(project, {"package.json": '{"name": "a", "version": "1.0.0", "scripts": {"lint": "node lint.js"}}',
                                "lint.js": script})
            code, out = run_main(lint, [str(project.root)])
            spec = runner.CheckSpec("Lint Check", "lint_runner.py", "Code", timeout=120)
            with mock.patch("sys.stdout.write") as write:
                result = runner.run_check(spec, AUDITS_DIR, project.root, None)
            shown = "".join(str(call.args[0]) for call in write.call_args_list)
        self.assertEqual(code, 1)
        self.assertIn("  | THE-SUMMARY 300 problems", out)
        self.assertIn("THE-SUMMARY", json.loads(out[out.index("\n{") + 1:])["checks"][0]["output"])
        self.assertIn("  | THE-SUMMARY 300 problems", shown)
        self.assertEqual(result.reason, "exit code 1")  # the linter's own [TIMEOUT] line is not the audit's

    def test_an_audit_that_prints_only_json_is_still_shown(self):
        text = json.dumps({"status": "error", "error": "net::ERR"}, indent=2) + "\n"
        with mock.patch("sys.stdout.write") as write:
            runner._print_failure_output(runner.CheckResult("a", "b", "failed", False, stdout=text))
        self.assertIn("net::ERR", "".join(str(call.args[0]) for call in write.call_args_list))

    def test_before_python_311_a_project_file_does_not_replace_the_tool(self):  # AUC-15
        with TempProject() as project:
            write_all(project, {"site/ruff/__init__.py": "", "work/ruff.py": "print('PROJECT FILE')\n",
                                "site/ruff/__main__.py": "import sys\nprint('THE TOOL', sys.argv[1:], __name__)\n"})
            with mock.patch.object(lint, "which", return_value=None), \
                    mock.patch.object(lint.importlib.util, "find_spec", return_value=object()), \
                    mock.patch.object(sys, "version_info", (3, 9, 13)):
                command = lint.python_tool("ruff")
            env = {**os.environ, "PYTHONPATH": str(project.root / "site"), "PYTHONDONTWRITEBYTECODE": "1"}
            env.pop("PYTHONSAFEPATH", None)
            done = subprocess.run([*command, "check"], cwd=str(project.root / "work"), env=env, stdout=subprocess.PIPE, check=True)
        self.assertEqual(done.stdout.decode().strip(), "THE TOOL ['check'] __main__")


class TypeCoverage(unittest.TestCase):
    def run_types(self, files: dict) -> tuple:
        with TempProject() as project:
            write_all(project, files)
            return run_main(types, [str(project.root)])

    def test_typescript_that_was_not_compiled_says_so(self):  # AUC-10
        code, out = self.run_types({"src/a.ts": 'export const n: number = "text";\n'})
        self.assertEqual(code, 0)
        self.assertIn("SKIPPED (tsc: no tsconfig.json", out)

    def test_a_reference_outside_the_audited_files_is_named(self):  # AUC-11
        def tsc(cmd, cwd=None, timeout=None, env=None, merge_stderr=False):
            text = Path(cmd[-1]).read_text("utf-8") if "--showConfig" in cmd else ""
            return common.CommandResult(0, text, "", False)

        with TempProject() as project:
            write_all(project, {
                "tsconfig.json": '{"references": [{"path": "./a"}, {"path": "./legacy"}, {"path": "./legacy"}]}',
                "a/tsconfig.json": '{"files": ["a.ts"], "references": [{"path": "../legacy"}]}',
                "legacy/tsconfig.json": '{"files": ["b.ts"]}'})
            install(project, "node_modules/.bin", "tsc", "", "")
            path_filter = common.PathFilter(project.root, user_patterns=["legacy/"])
            with mock.patch.object(types, "run_external", tsc):
                runs = types.compile_tsconfigs([project.root / "tsconfig.json"], project.root, 60, path_filter)
        self.assertEqual([(Path(run["config"]).parent.name, run["status"]) for run in runs],
                         [("legacy", "skipped"), ("a", "passed")])
        self.assertIn("outside the audited files", runs[0]["reason"])

    def test_every_spelling_of_python_any(self):  # AUC-20
        for source, expected in (
            ("import typing\ndef f(a: typing.Any) -> typing.Any: ...\n", 2),
            ("import typing as t\ndef f(a: t.Any) -> t.Any: ...\n", 2),
            ("from typing import Any as A\ndef f(a: A) -> A: ...\n", 2),
            ("from typing import Any\ndef f(a: 'list[Any]') -> 'Any': ...\nx: 'Any' = 1\n", 3),
            ("from typing import Any\ndef f(a: Any) -> None: ...\n", 1),
            ("from typing import Literal\ndef f(a: Literal['Any']) -> None: ...\nx = 'Any'\n", 0),
            ("import mock\nx = mock.Any\ny: 'not a type' = 1\n", 0),
        ):
            with self.subTest(source), TempProject() as project:
                project.write("a.py", source)
                self.assertEqual(types.check_python_coverage(project.root)["stats"]["any_count"], expected)

    def test_any_inside_a_template_literal(self):  # AUC-21
        for source, expected in (
            ("const m = `Falha: ${(e as any).message}`;", 1), ("const m = `${x as any} ${y as any}`;", 2),
            ("const m = `${f({ a: { b: x as any } })}`;", 1), ("const m = x as any;", 1),
            ("const m = `(e as any) ${'x as any'} \\${x as any}`;", 0), ("const s = '`${x as any}`';", 0),
            ("// `${x as any}`\nconst n = 1;", 0), ("const m = `${any.length}`;", 0),
        ):
            with self.subTest(source):
                self.assertEqual(types.count_any_types(source, ".ts"), expected)

    def test_code_for_a_newer_python_is_not_judged(self):  # AUC-22
        newer = f'[project]\nrequires-python = ">=3.{sys.version_info[1] + 1}"\n'
        broken, good = "def f(:\n", "def f(a: int) -> int:\n    return a\n"
        code, out = self.run_types({"pyproject.toml": newer, "a.py": broken, "b.py": good})
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED (1 Python file(s) not checked", out)
        code, out = self.run_types({"pyproject.toml": newer, "a.py": broken})
        self.assertEqual(code, 3, out)  # nothing was read: never a pass
        for text in ('[project]\nrequires-python = ">=3.9,<3.99"\n', ""):
            code, out = self.run_types({"pyproject.toml": text, "a.py": broken, "b.py": good})
            self.assertEqual(code, 1, out)

    def test_required_python(self):
        for name, text, expected in (
            ("pyproject.toml", '[project]\nrequires-python = ">=3.10,<4"\n', (3, 10)),
            ("pyproject.toml", '[project]\nrequires-python = "~=3.12"\n', (3, 12)),
            ("pyproject.toml", '[tool.poetry.dependencies]\npython = "^3.11"\n', (3, 11)),
            ("setup.cfg", "[options]\npython_requires = >=3.10\n", (3, 10)),
            ("setup.py", 'setup(python_requires=">=3.8, !=3.12.1, <=3.13")\n', (3, 8)),
            ("README.md", "", (0, 0)),
        ):
            with self.subTest(text), TempProject() as project:
                project.write(name, text)
                self.assertEqual(types.required_python(project.root), expected)


class DependencySummary(unittest.TestCase):
    """AUC-13."""

    def test_the_reason_of_the_failure_is_printed_first_and_nothing_is_cut_in_silence(self):
        with TempProject() as project:
            project.write("a/requirements.txt", "".join(f"pkg{n}>=1\n" for n in range(40)))
            project.write("b/package.json", '{"dependencies": {"evil": "*"}}')
            project.write("b/package-lock.json", "{}")
            code, out = run_main(deps, [str(project.root)])
        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertIn("medium=40", lines[1])
        self.assertTrue(lines[2].startswith("[HIGH] b/package.json"), lines[2])
        self.assertIn("... and 21 more", lines[-1])


class BundleRoots(unittest.TestCase):
    def analyze(self, files: dict) -> dict:
        with TempProject() as project:
            write_all(project, files)
            return json.loads(run_main(bundle, [str(project.root), "--output", "json"])[1])

    def test_an_old_export_does_not_hide_the_current_build(self):  # AUC-12
        big = "x" * 1_000_000
        report = self.analyze({"out/_next/static/old.js": "x", ".next/static/main.js": big})
        self.assertEqual([item["file"] for item in report["findings"]], [".next/static/main.js"])
        # every file of the old export is still in the build, which has a new one
        report = self.analyze({"out/_next/static/a.js": "x", ".next/static/a.js": "x", ".next/static/main.js": big})
        self.assertEqual((report["asset_count"], len(report["findings"])), (2, 1))
        report = self.analyze({"out/_next/static/a.js": "old", ".next/static/a.js": big})
        self.assertEqual(len(report["findings"]), 1)

    def test_sveltekit_static_output(self):  # AUC-23
        report = self.analyze({"build/_app/immutable/x.js": "x" * 1_000_000})
        self.assertEqual([item["file"] for item in report["findings"]], ["build/_app/immutable/x.js"])


class ApiAndSchema(unittest.TestCase):
    def spec(self, document: dict) -> tuple:
        with TempProject() as project:
            project.write("openapi.json", json.dumps(document))
            return run_main(api, [str(project.root)])

    def test_extensions_and_wrong_types_in_a_spec(self):  # AUC-16
        info = {"title": "t", "version": "1", "description": "d"}
        get = {"get": {"summary": "s", "responses": {}}, "parameters": [], "x-owner": "me"}
        code, out = self.spec({"openapi": "3.0.3", "info": info, "paths": {"x-note": "text", "x-list": [1], "/a": get}})
        self.assertEqual(code, 0, out)
        self.assertIn("1 endpoints defined", out)
        for change, cause in (({"paths": None}, "'paths' is not an object"), ({"paths": []}, "'paths' is not an object"),
                              ({"info": None}, "'info' is not an object"), ({"paths": {"/a": "text"}}, "/a: not an object"),
                              ({"paths": {"/a": {"get": None}}}, "GET /a: not an object")):
            with self.subTest(change):
                code, out = self.spec({"openapi": "3.0.3", "info": info, "paths": {"/a": get}, **change})
                self.assertEqual(code, 1)
                self.assertIn(cause, out)
                self.assertNotIn("Parse error", out)

    def test_api_file_names(self):  # AUC-17
        for name in ("apiClient", "apiRouter", "apiV2", "userApi.service", "userApi", "ApiClient", "api", "user-api", "api_client"):
            self.assertTrue(api.is_api_file(Path(f"src/{name}.ts"), Path(".")), name)
        for name in ("capital", "apis", "apiary", "rapid", "userapi", "userApis", "napi"):
            self.assertFalse(api.is_api_file(Path(f"src/{name}.ts"), Path(".")), name)

    def test_only_the_first_field_of_an_index_is_covered(self):  # AUC-18
        model = "model Tag {{\n  id Int @id\n  createdAt DateTime\n  userId Int\n\n  {}\n}}\n"
        for index, covered in (("@@index([createdAt, userId])", False), ("@@unique([createdAt, userId])", False),
                               ("@@index([userId])", True), ("@@index([userId(sort: Desc), createdAt])", True),
                               ("@@index(fields: [userId])", True), ("@@index([\n    userId,\n    createdAt\n  ])", True)):
            with self.subTest(index), TempProject() as project:
                issues = schema.validate_prisma_schema(project.write("schema.prisma", model.format(index)))
                self.assertEqual(issues == [], covered, issues)

    def test_drizzle_tables_are_found_by_content(self):  # AUC-19
        table = 'import { pgTable } from "drizzle-orm/pg-core";\nexport const a = pgTable("a", {});\n'
        with TempProject() as project:
            write_all(project, {"src/db/schema.ts": table, "src/db/schema/posts.ts": table,
                                "src/db/index.ts": 'import { drizzle } from "drizzle-orm/node-postgres";\n',
                                "src/ui/table.ts": "export const a = pgTable(1);\n"})
            found = [(kind, path.relative_to(project.root).as_posix()) for kind, path in schema.find_schema_files(project.root)]
            code, out = run_main(schema, [str(project.root)])
        self.assertEqual(found, [("drizzle", "src/db/schema.ts"), ("drizzle", "src/db/schema/posts.ts")])
        self.assertEqual(code, 3)
        self.assertIn("SKIPPED (Drizzle schemas found, not validated)", out)


if __name__ == "__main__":
    unittest.main()
