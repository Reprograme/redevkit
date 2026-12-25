"""R9: type_coverage.py, lint_runner.py, audit_common.py, code_state.py and schema_validator.py, findings NV-AUD-1 to NV-AUD-5."""
from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main
from test_r7_core import with_fake_tsc

common = load_audit("audit_common")
code_state = load_audit("code_state")
lint = load_audit("lint_runner")
schema = load_audit("schema_validator")
types = load_audit("type_coverage")

HAS_GIT = shutil.which("git") is not None


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=folder, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class TestUnbuiltReferences(unittest.TestCase):
    """NV-AUD-1."""

    def run_both(self, app: str):
        with TempProject() as project, with_fake_tsc(project):
            project.write("package.json", '{"devDependencies": {"typescript": "5"}}')
            project.write("tsconfig.json", '{"files": [], "references": [{"path": "./app"}, {"path": "./lib"}]}')
            project.write("app/tsconfig.json", '{"files": ["a.ts"], "references": [{"path": "../lib"}]}')
            project.write("lib/tsconfig.json", '{"files": ["lib.ts"]}')
            project.write("app/a.ts", app)
            project.write("lib/lib.ts", "export const l = 1;\n")
            return run_main(lint, [str(project.root)]), run_main(types, [str(project.root)])

    def test_a_real_error_is_named_and_nothing_passes(self):
        (lint_code, lint_out), (type_code, type_out) = self.run_both("UNBUILT TYPE-ERROR\n")
        self.assertEqual((lint_code, type_code), (3, 3))
        for out in (lint_out, type_out):
            self.assertRegex(out, r"SKIPPED \(tsc for app/tsconfig\.json: [^\n]*2 other error\(s\) may be real: a\.ts\(1,1\): error TS2322")
        self.assertNotIn("[PASS] tsc", lint_out)
        self.assertNotIn("ACCEPTABLE", type_out)

    def test_neighbours(self):
        for app, expected in (("export const n = 1;\n", 0), ("TYPE-ERROR\n", 1)):
            with self.subTest(app):
                (lint_code, _), (type_code, _) = self.run_both(app)
                self.assertEqual((lint_code, type_code), (expected, expected))


@unittest.skipUnless(HAS_GIT, "git is not installed")
class TestGitEnvironment(unittest.TestCase):
    """NV-AUD-2."""

    def test_the_repository_of_a_hook_is_not_taken_for_the_project(self):
        with TempProject() as project:
            project.write("web/.env", "KEY=1\n")
            project.write("web/a.txt", "a\n")
            git(project.root, "init", "-q")
            git(project.root, "add", ".")
            project.write(".gitignore", ".env\n")
            web = project.root / "web"
            plain = code_state.git_files(web)
            hook = {"GIT_DIR": str(project.root / ".git"), "GIT_INDEX_FILE": ".git/index", "GIT_PREFIX": ""}
            with mock.patch.dict(os.environ, hook):
                self.assertEqual(code_state.git_files(web), plain)
                self.assertFalse(common.PathFilter(web).is_excluded(".env", False))
            self.assertEqual(plain, [".env", "a.txt"])

    def test_the_configuration_stays(self):
        with mock.patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1", "GIT_WORK_TREE": "x"}):
            env = common.git_env()
        self.assertEqual((env.get("GIT_CONFIG_COUNT"), env.get("GIT_WORK_TREE"), env["GIT_OPTIONAL_LOCKS"]), ("1", None, "0"))


class TestGeneratedFolders(unittest.TestCase):
    """NV-AUD-3."""

    def excluded(self, folder: str, *files: str) -> bool:
        with TempProject() as project:
            for name in files:
                project.write(f"{folder}/{name}", "x\n")
            return common.PathFilter(project.root).is_excluded(folder, True)

    def test_reports_and_sites_are_output(self):
        for folder, name in (
            ("reports/coverage", "block-navigation.js"), ("reports/coverage", "clover.xml"), ("reports/coverage", "coverage-summary.json"),
            ("reports/coverage", "cobertura-coverage.xml"), ("docs/build", "html/objects.inv"), ("docs/build", "doctrees/index.doctree"),
            ("docs/build", "objects.inv"), ("docs/out", "searchindex.js"),
        ):
            with self.subTest(name):
                self.assertTrue(self.excluded(folder, "index.html", name))

    def test_source_code_stays(self):
        for folder, files in (
            ("src/commands/build", ("index.js",)), ("app/coverage", ("index.html", "base.js", "coverage.xml")),
            ("tests/out", ("index.html",)), ("src/build", ("html/index.html", "search.js")),
        ):
            with self.subTest(folder):
                self.assertFalse(self.excluded(folder, *files))


class TestEscapesInAClass(unittest.TestCase):
    """NV-AUD-4."""

    PATTERNS = (r"h[a\]b]", r"h[\]]", r"h[!\]]", r"h[^a\]]", r"h[a\-c]", r"h[a-c]", r"h[\a-c]", r"h[+-\]]", r"h[\\]", r"h[\d]", r"h[]a]",
                r"h[a\]", r"h[\[:digit:]", r"h[[:digit:]\]]", r"h[\^a]", r"h[\!a]")

    @unittest.skipUnless(HAS_GIT, "git is not installed")
    def test_the_same_answer_as_git(self):
        names = [f"h{char}" for char in "abcd]-[^!+1gi"] + ["h", "h]b]", "hab]", "hd]", "h1]"]
        with TempProject() as project:
            git(project.root, "init", "-q")
            for pattern in self.PATTERNS:
                project.write(".gitignore", pattern + "\n")
                # the audits always ignore case (kit/audits/README.md), git only where the file system does
                asked = subprocess.run(["git", "-c", "core.ignorecase=true", "check-ignore", "--no-index", "-z", "--stdin"], cwd=project.root,
                                       input="\0".join(names).encode() + b"\0", capture_output=True, check=False)
                path_filter = common.PathFilter(project.root)
                with self.subTest(pattern):
                    self.assertEqual({name for name in names if path_filter.is_excluded(name, False)}, set(asked.stdout.decode().split("\0")) - {""})


class TestDrizzleSchemas(unittest.TestCase):
    """NV-AUD-5."""

    def found(self, text: str) -> bool:
        with TempProject() as project:
            project.write("src/db/index.ts", text)
            return bool(schema.find_schema_files(project.root))

    def test_tables_of_a_named_schema(self):
        core = "import { pgSchema, integer } from 'drizzle-orm/pg-core';\n"
        self.assertTrue(self.found(core + "export const s = pgSchema('app');\nexport const users = s.table('users', { id: integer() });\n"))
        self.assertTrue(self.found("import { mysqlSchema } from \"drizzle-orm/mysql-core\";\nexport const s = mysqlSchema(\"app\");\n"))
        self.assertTrue(self.found("import { integer } from 'drizzle-orm/pg-core';\nimport { s } from './schemas';\n"
                                   "export const users = s.table(\n  'users',\n  { id: integer() });\n"))

    def test_other_code_is_no_schema(self):
        orm = "import { eq } from 'drizzle-orm';\n"
        self.assertFalse(self.found(orm + "console.table('rows', ['id']);\ndb.table('users');\n"))
        self.assertFalse(self.found("export const s = pgSchema('app');\n"))


if __name__ == "__main__":
    unittest.main()
