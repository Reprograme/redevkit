"""Review 7, slice core: regression tests for the verified findings.

lint_runner (AUD-02, AUD-03, AUD-04, AUD-12, AUD-27, NOVO-01), type_coverage (AUD-02, AUD-10,
AUD-17, AUD-24), dependency_analyzer (AUD-05, AUD-23, AUI-20), code_state (AUD-18, AUD-19, AUD-20),
validation_runner (AUD-11, AUD-26) and the executable lookup shared by every audit (AUD-21).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

common = load_audit("audit_common")
lint = load_audit("lint_runner")
types = load_audit("type_coverage")
deps = load_audit("dependency_analyzer")
code_state = load_audit("code_state")
runner = load_audit("validation_runner")
checklist = load_audit("checklist")

WINDOWS = os.name == "nt"
SHIM = ".cmd" if WINDOWS else ""


def install(project, folder: str, name: str, body: str = "") -> Path:
    """An executable ``name`` in ``folder`` of the project (a .cmd on Windows, a sh script elsewhere)."""
    text = f"@echo off\r\n{body}\r\n" if WINDOWS else f"#!/bin/sh\n{body}\n"
    path = project.write(f"{folder}/{name}{SHIM}" if folder else f"{name}{SHIM}", "")
    path.write_bytes(text.encode("utf-8"))
    path.chmod(0o755)
    return path


def tree(root: Path) -> dict:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


@contextlib.contextmanager
def working_directory(folder: Path):
    previous = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(previous)


def fake_tsc(calls: list):
    """``tsc`` as TypeScript 4.9 to 7.0 behaves: a file that holds ``TYPE-ERROR`` fails, a configuration
    without input files and with references checks nothing, ``UNBUILT`` is an import from an unbuilt project."""
    def run(cmd, cwd=None, timeout=None, env=None, merge_stderr=False):
        calls.append(list(cmd))
        config = Path(cmd[cmd.index("-p") + 1])
        data = json.loads(config.read_text("utf-8"))
        names = data["files"] if "files" in data else [p.name for p in sorted(config.parent.glob("*.ts"))]
        if "--showConfig" in cmd:
            shown = {"compilerOptions": data.get("compilerOptions", {}), "references": data.get("references", [])}
            if names:
                shown["files"] = names
            return common.CommandResult(0, json.dumps(shown), "", False)
        texts = [(name, (config.parent / name).read_text("utf-8")) for name in names]
        errors = [f"{name}(1,1): error TS2322: wrong" for name, text in texts if "TYPE-ERROR" in text]
        for name, text in texts:
            if "UNBUILT" in text:
                errors += [f"{name}(1,1): error TS6305: Output file has not been built",
                           f"{name}(2,1): error TS2339: Property 'a' does not exist on type 'C'."]
        return common.CommandResult(2 if errors else 0, "\n".join(errors), "", False)
    return run


@contextlib.contextmanager
def with_fake_tsc(project):
    install(project, "node_modules/.bin", "tsc")
    calls: list = []
    with mock.patch.object(types, "run_external", fake_tsc(calls)):
        yield calls


class Aud02ProjectReferences(unittest.TestCase):
    def solution(self, project, app: str = "export const n = 1;\n") -> None:
        project.write("package.json", '{"devDependencies": {"typescript": "5"}}')
        project.write("tsconfig.json", '{"files": [], "references": [{"path": "./tsconfig.app.json"}, {"path": "./lib"}]}')
        project.write("tsconfig.app.json", '{"files": ["app.ts"], "compilerOptions": {"composite": true}}')
        project.write("lib/tsconfig.json", '{"files": ["lib.ts"]}')
        project.write("app.ts", app)
        project.write("lib/lib.ts", "export const l = 1;\n")

    def test_an_error_in_a_referenced_project_fails_both_audits(self):
        with TempProject() as project, with_fake_tsc(project):
            self.solution(project, "TYPE-ERROR\n")
            lint_code, lint_out = run_main(lint, [str(project.root)])
            type_code, type_out = run_main(types, [str(project.root)])
        self.assertEqual((lint_code, type_code), (1, 1))
        self.assertIn("[FAIL] tsc", lint_out)
        self.assertIn("tsconfig.app.json", lint_out)
        self.assertIn("tsc -p tsconfig.app.json (exit 2):", type_out)
        self.assertIn("error TS2322", type_out)

    def test_clean_references_pass_and_the_project_is_not_written(self):
        with TempProject() as project, with_fake_tsc(project) as calls:
            self.solution(project)
            before = tree(project.root)
            lint_code, lint_out = run_main(lint, [str(project.root)])
            type_code, type_out = run_main(types, [str(project.root)])
            self.assertEqual(tree(project.root), before)
            self.assertEqual((lint_code, type_code), (0, 0), lint_out + type_out)
            self.assertIn("[PASS] tsc", lint_out)
            self.assertIn("compiler passed for 2 project(s)", type_out)  # the solution itself checks nothing
            composite = [cmd for cmd in calls if "--noEmit" in cmd and cmd[-1].endswith("tsconfig.app.json")]
            self.assertEqual(len(composite), 2)
            for cmd in calls:
                self.assertNotIn("-b", cmd)
            for cmd in composite:  # tsc writes this file even with --noEmit
                info = Path(cmd[cmd.index("--tsBuildInfoFile") + 1])
                self.assertTrue(info.is_absolute(), info)  # tsc would write a relative one below the tsconfig folder
                self.assertNotIn(project.root.resolve(), info.resolve().parents)

    def test_unbuilt_references_are_skipped_not_failed(self):
        with TempProject() as project, with_fake_tsc(project):
            self.solution(project, "UNBUILT\n")
            lint_code, lint_out = run_main(lint, [str(project.root)])
            type_code, type_out = run_main(types, [str(project.root)])
        self.assertEqual((lint_code, type_code), (3, 3), lint_out)  # lib/ was checked, but a real error may hide (NV-AUD-1)
        for out in (lint_out, type_out):
            self.assertIn("SKIPPED (tsc for tsconfig.app.json: not checked", out)

    def test_missing_and_outside_references(self):
        with TempProject(subdir="repo") as project, with_fake_tsc(project):
            project.write("tsconfig.json", '{"files": [], "references": [{"path": "./nope"}]}')
            missing = types.compile_tsconfigs([project.root / "tsconfig.json"], project.root, 60)
            project.write("tsconfig.json", '{"files": [], "references": [{"path": "../other"}]}')
            outside = types.compile_tsconfigs([project.root / "tsconfig.json"], project.root, 60)
        self.assertEqual([run["status"] for run in missing], ["failed"])
        self.assertEqual([run["status"] for run in outside], ["skipped"])  # nothing checked is never a pass
        self.assertIn("no file checked", outside[0]["reason"])

    def test_reference_cycles_end(self):
        with TempProject() as project, with_fake_tsc(project):
            project.write("a/tsconfig.json", '{"files": ["a.ts"], "references": [{"path": "../b"}]}')
            project.write("b/tsconfig.json", '{"files": ["b.ts"], "references": [{"path": "../a"}]}')
            project.write("a/a.ts", "")
            project.write("b/b.ts", "")
            runs = types.compile_tsconfigs([project.root / "a/tsconfig.json"], project.root, 60)
        self.assertEqual([run["status"] for run in runs], ["passed", "passed"])

    def test_a_tsc_timeout_is_still_a_lint_failure(self):
        timed_out = common.CommandResult(None, "", "", True)
        with TempProject() as project, with_fake_tsc(project):
            self.solution(project)
            with mock.patch.object(types, "run_external", return_value=timed_out):
                code, out = run_main(lint, [str(project.root)])
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?m)^\[TIMEOUT\] tsc - timeout after 120s")


class Aud03NoRootTsconfig(unittest.TestCase):
    def test_typescript_dependency_without_a_root_tsconfig_is_skipped(self):
        with TempProject() as project, with_fake_tsc(project) as calls:
            project.write("package.json", '{"devDependencies": {"typescript": "5"}}')
            project.write("packages/a/tsconfig.json", "{}")
            with mock.patch.object(lint, "_nearest_tsconfig", return_value=None):  # no stray one above the temp folder
                code, out = run_main(lint, [str(project.root)])
        self.assertEqual(code, 3, out)
        self.assertIn("SKIPPED (no tsconfig.json at the project root", out)
        self.assertEqual(calls, [])

    def test_the_tsconfig_of_a_parent_folder_is_used(self):
        with TempProject() as project, with_fake_tsc(project):
            project.write("tsconfig.json", '{"files": ["bad.ts"]}')
            project.write("bad.ts", "TYPE-ERROR\n")
            project.write("packages/a/package.json", '{"devDependencies": {"typescript": "5"}}')
            self.assertEqual(lint._nearest_tsconfig(project.root / "packages/a"), project.root / "tsconfig.json")
            code, out = run_main(lint, [str(project.root / "packages/a")])
        self.assertEqual(code, 1, out)


class Aud04LintNotInstalled(unittest.TestCase):
    def linter(self, project, script, extra=None, on_path=("npm",)):
        project.write("package.json", json.dumps({"scripts": {"lint": script}, **(extra or {})}))
        with mock.patch.object(lint, "which", side_effect=lambda name: f"/bin/{name}" if name in on_path else None):
            return lint.detect_project_type(project.root)["linters"][0]

    def test_no_node_modules_is_skipped(self):
        with TempProject() as project:
            linter = self.linter(project, "eslint .", {"devDependencies": {"eslint": "9"}})
            self.assertIsNone(linter["cmd"])
            self.assertIn("run the package install first", linter["skip_reason"])

    def test_a_binary_with_another_name_than_its_package(self):
        with TempProject() as project:
            (project.root / "node_modules").mkdir()
            extra = {"devDependencies": {"@biomejs/biome": "2"}}
            for script in ("biome check .", "NODE_ENV=x biome check .", "echo start && biome check . || exit 1"):
                with self.subTest(script):
                    self.assertIn("biome is not installed", self.linter(project, script, extra)["skip_reason"])
            install(project, "node_modules/.bin", "biome")
            self.assertEqual(self.linter(project, "biome check .", extra)["cmd"], ["/bin/npm", "run", "lint"])

    def test_scripts_that_need_no_package_still_run(self):
        with TempProject() as project:
            windows = ("node_modules\\.bin\\x .",) if os.name == "nt" else ()  # elsewhere the backslash is an escape
            for script in (*windows, "exit 1", "node scripts/lint.js", "./lint.sh", "cd packages/a && node x.js", "echo 'unbalanced", "\"$TOOL\" .", "node a.js > out.txt 2>&1"):
                with self.subTest(script):
                    self.assertEqual(self.linter(project, script, on_path=("npm", "node"))["cmd"], ["/bin/npm", "run", "lint"])


class Aud12PythonTools(unittest.TestCase):
    def reasons(self, project):
        with mock.patch.object(lint, "python_tool", side_effect=lambda name: [name]):
            linters = lint.detect_project_type(project.root)["linters"]
        return {linter["name"]: linter["skip_reason"] for linter in linters}

    def test_a_tool_the_project_does_not_use_never_runs(self):
        for name, text in (("requirements.txt", "requests==2.0\n# ruff would be nice\nmypy-extensions==1.0\n"),
                           ("pyproject.toml", '[project]\nname = "x"\ndependencies = ["ruff-lsp-client", "requests"]\n'),
                           ("setup.cfg", "[flake8]\nmax-line-length = 100\n")):
            with self.subTest(name), TempProject() as project:
                project.write(name, text)
                reasons = self.reasons(project)
                self.assertIn("not configured or declared", reasons["ruff"])
                self.assertIn("not configured or declared", reasons["mypy"])

    def test_configured_or_declared_tools_run(self):
        cases = (
            ("ruff", {"ruff.toml": ""}), ("ruff", {".ruff.toml": ""}), ("ruff", {"pyproject.toml": "[tool.ruff.lint]\n"}),
            ("ruff", {"requirements-dev.txt": "ruff==0.9.1\n"}), ("ruff", {"requirements/dev.txt": "ruff\n"}),
            ("ruff", {"pyproject.toml": '[dependency-groups]\ndev = [\n  "ruff>=0.9",\n]\n'}),
            ("ruff", {"pyproject.toml": '[tool.poetry.group.dev.dependencies]\nruff = "^0.9"\n'}),
            ("ruff", {".pre-commit-config.yaml": "repos:\n  - repo: https://github.com/astral-sh/ruff-pre-commit\n"}),
            ("mypy", {"mypy.ini": "[mypy]\n"}), ("mypy", {".mypy.ini": "[mypy]\n"}), ("mypy", {"setup.cfg": "[mypy]\nstrict = true\n"}),
            ("mypy", {"pyproject.toml": "[[tool.mypy.overrides]]\n"}), ("mypy", {"setup.py": "extras = {'dev': ['mypy']}\n"}),
        )
        for name, files in cases:
            with self.subTest(name=name, files=files), TempProject() as project:
                project.write("requirements.txt", "requests==2.0\n")
                for path, text in files.items():
                    project.write(path, text)
                self.assertIsNone(self.reasons(project)[name])

    def test_a_tool_of_the_project_environment_runs(self):
        with TempProject() as project:
            project.write("requirements.txt", "requests==2.0\n")
            tool = install(project, f".venv/{'Scripts' if WINDOWS else 'bin'}", "ruff")
            with mock.patch.object(lint, "python_tool", return_value=["ruff-on-path"]):  # preferred to the one on PATH
                linters = lint.detect_project_type(project.root)["linters"]
        self.assertEqual(linters[0]["cmd"][0].lower(), str(tool).lower())

    def test_no_cache_folder_is_created(self):
        with TempProject() as project, mock.patch.object(lint, "python_tool", side_effect=lambda name: [name]):
            project.write("pyproject.toml", "[tool.ruff]\n[tool.mypy]\n")
            ruff, mypy = lint.detect_project_type(project.root)["linters"]
            self.assertIn("--no-cache", ruff["cmd"])
            self.assertIn(f"--cache-dir={os.devnull}", mypy["cmd"])
            (project.root / ".mypy_cache").mkdir()  # the project already has one: use it
            self.assertEqual(lint.detect_project_type(project.root)["linters"][1]["cmd"], ["mypy", "."])


class Novo01Colours(unittest.TestCase):
    def test_colour_codes_of_a_tool_never_reach_the_report(self):
        code = "print('\\x1b[1m\\x1b[91mF401\\x1b[0m unused')"
        done = common.run_external([sys.executable, "-c", code], timeout=30)
        self.assertEqual(done.stdout, "F401 unused\n")
        with TempProject() as project:
            result = lint.run_linter({"name": "x", "cmd": [sys.executable, "-c", code], "skip_reason": None}, project.root)
        self.assertEqual(result["output"], "F401 unused\n")


class Aud27UnsafeFolder(unittest.TestCase):
    @unittest.skipUnless(WINDOWS, "cmd.exe rule")
    def test_the_message_names_the_path_of_the_command(self):
        with self.assertRaises(common.UnsafeCommandLine) as raised:
            common.run_external(["C:/x100%y!/node_modules/.bin/eslint.cmd", "."])
        self.assertIn("the path of the command", str(raised.exception))
        with self.assertRaises(common.UnsafeCommandLine) as raised:
            common.run_external(["C:/x/eslint.cmd", "a%b"])
        self.assertIn("argument 'a%b'", str(raised.exception))


class Aud10PythonSourceEncoding(unittest.TestCase):
    def test_bom_and_declared_encoding_are_parsed(self):
        with TempProject() as project:
            (project.root / "bom.py").write_bytes(b"\xef\xbb\xbfdef f(x: int) -> int:\n    return x\n")
            (project.root / "latin.py").write_bytes(b"# -*- coding: latin-1 -*-\nNAME = '\xe9'\n")
            self.assertEqual(types.check_python_coverage(project.root)["stats"]["parse_errors"], 0)
            project.write("broken.py", "def f(:\n")
            self.assertEqual(types.check_python_coverage(project.root)["stats"]["parse_errors"], 1)


class Aud17ExplicitAny(unittest.TestCase):
    TYPES = (
        "let a: any;", "let a: any[] = [];", "f(x as any);", "f(x satisfies any);", "const x = <any>y;",
        "let m: Record<string, any>;", "let m: Map<string, any[]>;", "let m: Foo<A, any, B>;", "let m: Foo<{ a: string }, any>;",
        "let u: string | any;", "let u: 'a' | any;", "let u: any | string;", "let u: Array<any | string>;", "let v: string & any;",
        "type A = any;", "type A<T> = any;", "type A = string | any;", "type A =\n  | string\n  | any;", "type A = { x: string } & any;",
        "type F = () => any;", "type F = new (a: string) => any;", "let t: [string, any];", "let t: [any, string][];",
        "let t: Array<[string, any]>;", "let r: [...any[]];", "let t: readonly any[];", "let z: (string | any)[];",
        "type G<T = any> = T;", "class C<T, U = any> {}", "function f<T extends any>(x: T) {}", "type K = keyof any;",
        "type P = (x: unknown) => x is any;", "type C1<T> = T extends string ? any : never;", "useState<any>(null);",
        "const f = (x: string): any => x;", "let v = y as string | any;", "let c = x as any as Foo;",
        "let y: Map<string, any> | null = a > b ? null : c;",
    )
    VALUES = (
        "const y = any;", "const { a, any } = o;", "f(a, any, b);", "if (x < any.length) {}", "if (a < any && b > c) {}",
        "const z = a | any;", "return a | any;", "f(a | any);", "if (a & any) {}", "Promise.any([a, b]);",
        "import { x as any } from 'l';", "export { y as any };", "const s = 'x as any';", "// x: any", "const q = c ? any : d;",
        "a[any] = 1;", "[a, any].forEach(f);", "x => any(x);", "let anything: anyThing;", "typeof any;", "items.some(any => any.ok);",
        "const o = { any: 1 };", "const l = <p>Note: any user can</p>;",
    )

    def count(self, *lines: str) -> int:
        with TempProject() as project:
            project.write("src/a.tsx", "\n".join(lines) + "\n")
            return types.check_typescript_coverage(project.root)["stats"]["any_count"]

    def test_every_type_position_counts_once(self):
        for line in self.TYPES:
            with self.subTest(line):
                self.assertEqual(self.count(line), 1)
        self.assertEqual(self.count(*self.TYPES), len(self.TYPES))

    def test_a_value_called_any_does_not_count(self):
        for line in self.VALUES:
            with self.subTest(line):
                self.assertEqual(self.count(line), 0)
        self.assertEqual(self.count(*self.VALUES), 0)

    def test_mts_and_cts_are_read_and_declaration_files_are_not(self):
        with TempProject() as project:
            for name in ("a.mts", "b.cts", "c.d.mts", "d.d.cts", "e.d.ts"):
                project.write(name, "export const x: any = 1;\n")
            result = types.check_typescript_coverage(project.root)
        self.assertEqual((result["files"], result["stats"]["any_count"]), (2, 2))


class Aud24SmallPythonSample(unittest.TestCase):
    def test_a_helper_script_warns_and_a_real_sample_fails(self):
        with TempProject() as project:
            project.write("build.py", "def main(): pass\n")
            code, out = run_main(types, [str(project.root)])
            self.assertEqual(code, 0, out)
            self.assertIn("[!] Fully annotated Python functions: 0% (of 1", out)
            project.write("app.py", "".join(f"def f{i}(x): pass\n" for i in range(9)))
            code, out = run_main(types, [str(project.root)])
        self.assertEqual(code, 1, out)
        self.assertIn("[X] Fully annotated Python functions: 0%", out)


class DependencyCase(unittest.TestCase):
    def analyze(self, files: dict) -> list:
        with TempProject() as project:
            for path, text in files.items():
                project.write(path, text if isinstance(text, str) else json.dumps(text))
            self.report = deps.analyze(project.root)
        return [(finding["severity"], finding["detail"]) for finding in self.report["findings"]]

    def package(self, **sections) -> list:
        return self.analyze({"package.json": sections, "package-lock.json": "{}"})


class Aud05PeerDependencies(DependencyCase):
    def test_a_broad_peer_range_is_fine(self):
        for spec in ("*", ">=17", ""):
            with self.subTest(spec):
                self.assertEqual(self.package(peerDependencies={"react": spec}), [])

    def test_a_peer_range_does_not_hide_the_dependency(self):
        found = self.package(dependencies={"react": "latest"}, peerDependencies={"react": ">=17"})
        self.assertEqual(found, [("high", "react: latest")])
        self.assertEqual(self.report["manifests"][0]["dependencies"], 1)  # distinct names

    def test_a_workspace_link_is_no_open_version(self):
        found = self.analyze({
            "package.json": {"private": True, "workspaces": ["packages/*"]}, "package-lock.json": "{}",
            "packages/ui/package.json": {"name": "@acme/ui"},
            "packages/web/package.json": {"dependencies": {"@acme/ui": "*", "left-pad": "*"}},
        })
        self.assertEqual(found, [("high", "left-pad: *")])


class Aud23VersionSpecifiers(DependencyCase):
    SHA = "0123456789abcdef0123456789abcdef01234567"

    def test_open_versions(self):
        for spec in ("*", "", "x", "X", ">=0", ">= 0.0.0", "latest", "next", "npm:react@latest", "npm:@s/react"):
            with self.subTest(spec):
                self.assertEqual([severity for severity, _ in self.package(dependencies={"a": spec})], ["high"])
        for spec in ("^1.0.0", "1.x", ">=1", ">=0.5", "1", "npm:react@18.2.0", "workspace:*", "file:../a", "link:./a", "catalog:"):
            with self.subTest(spec):
                self.assertEqual(self.package(dependencies={"a": spec}), [])

    def test_git_references(self):
        pinned = (f"git+https://github.com/o/a.git#{self.SHA}", f"git+ssh://git@host/o/a.git#{self.SHA}",
                  f"github:o/a#{self.SHA}", f"o/a#{self.SHA}", f"https://github.com/o/a#{self.SHA}")
        for spec in pinned:
            with self.subTest(spec):
                self.assertEqual(self.package(dependencies={"a": spec}), [])
        for spec, severity in (("git+https://github.com/o/a.git", "high"), ("git+https://github.com/o/a.git#main", "high"),
                               ("https://example.com/a.tgz", "high"), (f"https://example.com/a.tgz#{self.SHA}", "high"),
                               ("github:o/b#main", "medium"), ("o/c", "medium"), ("gitlab:o/c", "medium")):
            with self.subTest(spec):
                self.assertEqual([found for found, _ in self.package(dependencies={"a": spec})], [severity])

    def test_requirements(self):  # SEG-13: a git URL is pinned by a commit; the "@abc" that stood here could be a branch
        found = self.analyze({"requirements.txt": (
            "-c constraints.txt\n-r base.txt\n--index-url https://x\n# comment\n"
            'flask>=2 ; python_version == "3.9"\ndjango  # was ==4.2\nrequests==2.*\n'
            'attrs==23.1.0 ; python_version >= "3.8"  # pinned\nurllib3[socks]===2.0\n'
            "idna==3.4 \\\n    --hash=sha256:aaaa\npkg @ https://x/pkg.whl#sha256=bb\n"
            f"git+https://x/y.git@{self.SHA}#egg=y\n"
        )})
        self.assertEqual([detail for _, detail in found],
                         ['flask>=2 ; python_version == "3.9"', "django", "requests==2.*"])
        self.assertEqual(self.report["manifests"][0]["dependencies"], 8)

    def test_every_usual_requirements_file_is_read(self):
        for name in ("requirements-test.txt", "requirements/base.txt", "dev-requirements.txt", "requirements_ci.txt"):
            with self.subTest(name):
                self.assertEqual(self.analyze({name: "flask\n"}), [("medium", "flask")])
        self.assertEqual(self.analyze({"notes.txt": "flask\n", "docs/list.txt": "flask\n"}), [])
        self.assertEqual(self.report["manifest_count"], 0)


class Aui20ManifestTable(DependencyCase):
    NOTHING_TO_LOCK = {
        "go.mod": "module x\n\ngo 1.22\n// require example.com/a v1.0.0\n",
        "setup.cfg": "[flake8]\nmax-line-length = 100\n",
        "setup.py": "from setuptools import setup\nsetup(name='x', install_requires=[])\n",
        "pyproject.toml": "[tool.ruff]\nline-length = 100\n",
        "package.json": '{"name": "x", "dependencies": {}}',
        "requirements.in": "# nothing yet\n-c constraints.txt\n",
        "composer.json": '{"require": {"php": ">=8.2", "ext-json": "*"}}',
    }
    TO_LOCK = {
        "go.mod": "module x\n\nrequire (\n\texample.com/a v1.0.0 // indirect\n)\n",
        "setup.cfg": "[options]\ninstall_requires =\n    requests>=2\n",
        "setup.py": "from setuptools import setup\nsetup(name='x', install_requires=['requests'])\n",
        "pyproject.toml": '[project]\nname = "x"\ndependencies = ["requests>=2"]\n',
        "package.json": '{"dependencies": {"a": "1.0.0"}}',
        "requirements.in": "requests\n",
        "composer.json": '{"type": "project", "require": {"php": ">=8.2", "monolog/monolog": "^3"}}',
        "Pipfile": '[packages]\nrequests = "*"\n',
        "Gemfile": "source 'https://rubygems.org'\ngem 'rake'\n",
        "Cargo.toml": '[package]\nname = "x"\n',
    }

    def test_only_manifests_with_dependencies_need_a_lock_file(self):
        for name, text in self.NOTHING_TO_LOCK.items():
            with self.subTest(name):
                self.assertEqual(self.analyze({name: text}), [])
                self.assertEqual(self.report["manifest_count"], 1)  # it is a manifest: checked, not SKIPPED
        for name, text in self.TO_LOCK.items():
            with self.subTest(name):
                self.assertEqual(len(self.analyze({name: text})), 1)

    def test_a_lock_file_of_the_ecosystem_is_enough(self):
        for eco in common.DEPENDENCY_ECOSYSTEMS:
            manifest = eco.manifests[0]
            for lock in eco.locks:
                with self.subTest(manifest=manifest, lock=lock):
                    self.assertEqual(self.analyze({manifest: self.TO_LOCK[manifest], lock: ""}), [])

    def test_declarations_that_look_like_others(self):
        for name, text, expected in (
            ("go.mod", "module x\nrequire example.com/a v0.0.0\nreplace example.com/a => ../a\n", False),
            ("go.mod", "module x\nrequire example.com/a v1.0.0\nreplace example.com/a => example.com/b v1.0.0\n", True),
            ("go.mod", "module x\nexclude (\n\texample.com/a v1.0.0\n)\n", False),
            ("composer.json", '{"type": "library", "require": {"a/b": "^1"}}', False),
            ("composer.json", '{"require-dev": {"phpunit/phpunit": "^11"}}', True),
            ("setup.py", "from setuptools import setup\nsetup(**options)\n", True),
            ("setup.cfg", "[options.extras_require]\ndev =\n    pytest\n", True),
            ("package.json", "not json", True), ("setup.py", "def broken(:\n", True),
        ):
            with self.subTest(name=name, text=text), TempProject() as project:
                self.assertEqual(common.declares_dependencies(project.write(name, text)), expected)

    def test_manifests_that_are_not_parsed_always_ask_for_their_lock_file(self):
        security = load_audit("security_scan")
        for name in ("Pipfile", "Gemfile", "Cargo.toml"):
            with self.subTest(name), TempProject() as project:
                self.assertEqual(len(self.analyze({name: ""})), 1)
                project.write(name, "")
                code, out = run_main(security, [str(project.root), "--scan-type", "deps"])
                messages = [f["message"] for f in json.loads(out)["scans"]["dependencies"]["findings"]]
                self.assertEqual((code, len(messages)), (1, 1), out)
                self.assertIn(name, messages[0])
                self.assertNotIn("declares", messages[0])  # nobody read whether it does

    def test_two_manifests_of_one_folder_are_one_finding(self):
        found = self.analyze({"pyproject.toml": self.TO_LOCK["pyproject.toml"], "setup.py": self.TO_LOCK["setup.py"]})
        self.assertEqual(len(found), 1)


def run_git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                   cwd=str(root), check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class CodeState(unittest.TestCase):
    def test_aud18_an_unreadable_file_makes_the_state_unavailable(self):
        real = open

        def locked(path, *args, **kwargs):
            if str(path).endswith("b.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)

        with TempProject() as project:
            project.write("a.txt", "a")
            project.write("b.txt", "b")
            with mock.patch.object(code_state, "open", locked, create=True):
                state = code_state.compute(project.root)
                code, out = run_main(code_state, [str(project.root), "--expect", "sha256:" + "0" * 64])
        self.assertEqual(state["tree_fingerprint"], "n/a (code state unavailable: cannot read b.txt (Permission denied))")
        self.assertEqual(code, 1)
        self.assertIn("Compare: DIFFERENT (code state unavailable: cannot read b.txt", out)

    def test_aud18_a_deleted_tracked_file_is_an_ordinary_change(self):
        with TempProject() as project:
            project.write("a.txt", "a")
            fingerprint, count = code_state.tree_fingerprint(project.root, ["a.txt", "gone.txt", "gone/b.txt"])
        self.assertEqual(count, 1)
        self.assertTrue(fingerprint.startswith("sha256:"))

    @unittest.skipUnless(common.which("git"), "git is needed")
    def test_aud19_the_git_index_is_not_rewritten(self):
        with TempProject() as project:
            path = project.write("a.txt", "a")
            run_git(project.root, "init", "-q")
            run_git(project.root, "add", "a.txt")
            run_git(project.root, "commit", "-qm", "x")
            os.utime(path, (1_600_000_000, 1_600_000_000))  # same content, stale index entry
            index = project.root / ".git" / "index"
            before = hashlib.sha256(index.read_bytes()).hexdigest()
            state = code_state.compute(project.root)
            self.assertEqual(hashlib.sha256(index.read_bytes()).hexdigest(), before)
        self.assertEqual(state["working_tree"], "clean")

    @unittest.skipUnless(common.which("git"), "git is needed")
    def test_aud20_a_failed_status_is_never_clean(self):
        real = code_state._git
        with TempProject() as project:
            project.write("a.txt", "a")
            run_git(project.root, "init", "-q")
            with mock.patch.object(code_state, "_git", side_effect=lambda p, *a: None if a[0] == "status" else real(p, *a)):
                code, out = run_main(code_state, [str(project.root)])
        self.assertEqual(code, 0)
        self.assertIn("Working tree: n/a (git status failed)", out)
        self.assertIn("Changed files: n/a", out)


class Orchestrators(unittest.TestCase):
    def suite(self, project, *extra: str, scripts=(("ok.py", 0), ("bad.py", 1), ("late.py", 0))):
        """Run a suite of one-line audits; returns (exit code, output)."""
        with tempfile.TemporaryDirectory(prefix="redevkit-fake-audits-") as audits:
            for name, code in scripts:
                Path(audits, name).write_text(f"raise SystemExit({code})\n", encoding="utf-8")
            specs = [runner.CheckSpec(name, name, "C", required=True) for name, _ in scripts]
            with mock.patch.object(runner, "AUDITS_DIR", Path(audits)):
                module = mock.Mock(main=lambda argv: runner.run_suite("T", "S", "d", specs, argv))
                return run_main(module, [str(project.root), *extra])

    def test_aud11_an_unusable_report_path_is_a_usage_error_before_the_suite(self):
        with TempProject() as project:
            project.write("file", "x")
            for target in (project.root, project.root / "file" / "report.json"):
                with self.subTest(target=target.name):
                    code, out = self.suite(project, "--report", str(target))
                    self.assertEqual((code, "[RUN]" in out), (2, False))

    def test_aud11_a_failed_write_keeps_the_verdict(self):
        with TempProject() as project, mock.patch.object(runner, "write_report", side_effect=PermissionError("denied")):
            report = str(project.root / "r.json")
            passed, out = self.suite(project, "--report", report, scripts=(("ok.py", 0),))
            failed, _ = self.suite(project, "--report", report)
        self.assertEqual((passed, failed), (0, 1))
        self.assertIn("[WARN] Report not written: denied", out)

    def test_aud11_a_new_folder_is_still_created(self):
        with TempProject() as project:
            target = project.root / "reports" / "new" / "r.json"
            code, _ = self.suite(project, "--report", str(target), scripts=(("ok.py", 0),))
            self.assertEqual((code, json.loads(target.read_text("utf-8"))["status"]), (0, "passed"))

    def test_aud26_the_checks_that_did_not_run_are_listed(self):
        with TempProject() as project:
            target = project.root / "r.json"
            code, out = self.suite(project, "--stop-on-fail", "--report", str(target))
            results = json.loads(target.read_text("utf-8"))["results"]
        self.assertEqual(code, 1)
        self.assertEqual([result["status"] for result in results], ["passed", "failed", "skipped"])
        self.assertIn("not run: --stop-on-fail", results[2]["reason"])
        self.assertIn("Checks: 3 | Passed: 1 | Failed: 1 | Errors: 0 | Skipped: 1", out)
        self.assertNotIn("[RUN]  late.py", out)


class Aud21ExecutableLookup(unittest.TestCase):
    """A planted npm, git or tsc of the audited project never replaces the real one."""

    @contextlib.contextmanager
    def planted(self, *names: str):
        with TempProject(subdir="repo") as project:
            for name in names:
                install(project, "", name)
            real = project.root.parent / "real"
            real.mkdir()
            env = {"PATH": os.pathsep.join(["", ".", "repo", str(real)])}
            with working_directory(project.root), mock.patch.dict(os.environ, env):
                os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
                yield project, real

    def test_the_current_directory_is_never_searched(self):
        with self.planted("npm", "git") as (project, real):
            self.assertIsNone(common.which("npm"))
            for name in ("npm", "git"):
                path = real / f"{name}{SHIM}"
                path.write_bytes(b"")
                path.chmod(0o755)
                self.assertEqual(os.path.normcase(common.which(name) or ""), os.path.normcase(str(path)))

    def test_a_folder_lookup_stays_in_the_folder(self):
        with self.planted("tsc", "ruff") as (project, real):
            (project.root / "node_modules" / ".bin").mkdir(parents=True)
            self.assertIsNone(common.which_in(project.root / "node_modules" / ".bin", "tsc"))
            self.assertIsNone(common.local_bin(project.root, "tsc"))
            self.assertIsNone(types._local_tsc(project.root / "tsconfig.json"))
            self.assertIsNone(lint.venv_tool(project.root, "ruff"))
            local = install(project, "node_modules/.bin", "tsc")
            self.assertEqual(os.path.normcase(common.local_bin(project.root, "tsc") or ""), os.path.normcase(str(local)))

    @unittest.skipUnless(WINDOWS, "PATHEXT")
    def test_windows_ignores_the_shell_script_next_to_the_shim(self):
        with TempProject() as project:
            project.write("bin/eslint", "#!/bin/sh\n")
            self.assertIsNone(common.which_in(project.root / "bin", "eslint"))
            project.write("bin/eslint.cmd", "@echo off\n")
            self.assertTrue((common.which_in(project.root / "bin", "eslint") or "").lower().endswith("eslint.cmd"))
            self.assertTrue((common.which_in(project.root / "bin", "eslint.cmd") or "").lower().endswith("eslint.cmd"))

    def test_no_audit_uses_shutil_which(self):
        for path in sorted(Path(common.__file__).parent.glob("*.py")):
            with self.subTest(path.name):
                self.assertNotRegex(path.read_text("utf-8"), r"shutil\.which\(")

    def test_the_static_audits_execute_nothing_of_the_project(self):
        with self.planted("npm", "git", "node") as (project, real):
            marker = project.root / "marker"
            for name in ("npm", "git", "node"):
                install(project, "", name, f'echo x>"{marker}"')
            project.write("package.json", '{"dependencies": {"a": "1.0.0"}}')
            project.write("package-lock.json", "{}")
            before = tree(project.root)
            for script in ("security_scan", "code_state", "type_coverage", "dependency_analyzer"):
                with self.subTest(script):
                    run_main(load_audit(script), ["."])
                    self.assertEqual(tree(project.root), before)

    @unittest.skipUnless(WINDOWS, "cmd.exe rule")
    def test_a_shim_that_starts_a_bare_node_does_not_find_the_planted_one(self):
        with self.planted("node") as (project, real):
            install(project, "", "node", "echo HIJACKED")
            shim = install(project, "tools", "tsc", "node -v")
            with mock.patch.dict(os.environ, {"PATH": str(Path(os.environ["SystemRoot"]) / "System32")}):
                control = common.run_external([str(shim)], cwd=project.root, timeout=30)
                done = common.run_external([str(shim)], cwd=project.root, timeout=30, env=common.NO_CWD_LOOKUP)
        self.assertIn("HIJACKED", control.stdout)  # without the variable the shim does run the planted node
        self.assertNotIn("HIJACKED", done.stdout)

    def test_the_audits_start_their_tools_with_that_protection(self):
        security, lighthouse = load_audit("security_scan"), load_audit("lighthouse_audit")
        with TempProject() as project:
            install(project, "node_modules/.bin", "tsc")
            project.write("package.json", '{"dependencies": {"a": "1.0.0"}}')
            project.write("package-lock.json", "{}")
            project.write("tsconfig.json", '{"files": ["a.ts"]}')
            project.write("a.ts", "export const a = 1;\n")
            for module, args in ((types, [str(project.root)]), (security, [str(project.root), "--scan-type", "deps"]),
                                 (lighthouse, ["http://localhost:9/"])):
                failed = common.CommandResult(1, "", "", False)
                with self.subTest(module.__name__), mock.patch.object(module, "run_external", return_value=failed) as run, \
                        mock.patch.object(module, "which", lambda name: name, create=True):
                    run_main(module, args)
                    self.assertTrue(run.call_args_list)
                    for call in run.call_args_list:
                        self.assertIn("NoDefaultCurrentDirectoryInExePath", call.kwargs.get("env") or {}, call)  # its value does not matter


if __name__ == "__main__":
    unittest.main()
