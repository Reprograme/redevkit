"""R10: audit_common.py, lint_runner.py, code_state.py and dependency_analyzer.py, findings RF-12 to RF-18."""
from __future__ import annotations

import json
import os
import subprocess
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

common = load_audit("audit_common")
code_state = load_audit("code_state")
dependency_analyzer = load_audit("dependency_analyzer")
lint_runner = load_audit("lint_runner")
security_scan = load_audit("security_scan")


def git(folder, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   cwd=folder, check=True, capture_output=True)


class Rf12RuffSkipsTheKit(unittest.TestCase):
    def test_the_folders_of_the_kit_are_excluded(self):
        with TempProject() as project, mock.patch.object(lint_runner, "python_tool", return_value=["ruff"]):
            project.write("ruff.toml", "")
            command = next(linter["cmd"] for linter in lint_runner.detect_project_type(project.root)["linters"]
                           if linter["name"] == "ruff")
        self.assertIn("--extend-exclude", command)  # --exclude would replace the defaults and the user's own list
        self.assertEqual(command[command.index("--extend-exclude") + 1].split(","), [".redevkit", ".claude", ".agents", ".codex"])
        self.assertEqual(command[-1], ".")


class Rf13RulesOfTheRepositoryAbove(unittest.TestCase):
    def names(self, folder):
        folder = folder.resolve()
        return sorted(path.relative_to(folder).as_posix() for path in common.PathFilter(folder).walk())

    def test_gitignore_files_above_the_project_apply(self):
        with TempProject() as project:
            git(project.root, "init", "-q")
            project.write(".gitignore", ".env.local\n/web/gen/\n/other/\nkeep.log\n")
            project.write("apps/.gitignore", "*.tmp\n")
            project.write(".git/info/exclude", "private.js\n")
            for name in (".env.local", "gen/a.js", "a.js", "other/b.js", "private.js", "keep.log"):
                project.write(f"web/{name}", "x\n")
            project.write("web/.gitignore", "!keep.log\n")
            project.write("apps/api/x.tmp", "x\n")
            project.write("apps/api/x.js", "x\n")
            # "/other/" is anchored to the top: web/other stays; the rules of the project win over the outer ones.
            self.assertEqual(self.names(project.root / "web"), [".gitignore", "a.js", "keep.log", "other/b.js"])
            self.assertEqual(self.names(project.root / "apps" / "api"), ["x.js"])

    def test_a_tracked_file_is_read_even_when_a_rule_above_matches_it(self):
        with TempProject() as project:
            git(project.root, "init", "-q")
            project.write("web/.env", "A=1\n")
            git(project.root, "add", "-A")
            project.write(".gitignore", ".env\n")
            self.assertEqual(self.names(project.root / "web"), [".env"])

    def test_rules_that_ignore_the_project_itself_hide_nothing(self):
        for rule in ("web/\n", "/web\n", "web/*\n", "*.*\n"):
            with self.subTest(rule), TempProject() as project:
                git(project.root, "init", "-q")
                project.write(".gitignore", rule)
                project.write("web/a.js", "x\n")
                self.assertEqual(self.names(project.root / "web"), ["a.js"])

    def test_a_folder_above_that_is_no_repository_has_no_say(self):
        with TempProject() as project:
            project.write(".gitignore", "a.js\n")
            project.write("web/a.js", "x\n")
            self.assertEqual(self.names(project.root / "web"), ["a.js"])

    def test_a_local_secret_ignored_above_is_no_finding(self):
        with TempProject() as project:
            git(project.root, "init", "-q")
            project.write(".gitignore", ".env.local\n")
            project.write("web/a.js", "export const a = 1;\n")
            project.write("web/.env.local", "AWS_ACCESS_KEY_ID=AKIA" + "Q3EGRZ7XN5TKVB2J\n")
            self.assertEqual(run_main(security_scan, [str(project.root / "web")])[0], 0)
            project.write(".gitignore", "")
            self.assertEqual(run_main(security_scan, [str(project.root / "web")])[0], 1)


class Rf14LockOfTheWorkspace(unittest.TestCase):
    def code(self, files, repository=True):
        with TempProject() as project:
            if repository:
                git(project.root, "init", "-q")
            for name, text in files.items():
                project.write(name, text)
            project.write("apps/web/package.json", '{"dependencies": {"react": "19.0.0"}}')
            return run_main(dependency_analyzer, [str(project.root / "apps" / "web")])[0]

    def test_the_lock_at_the_root_of_the_workspace_counts(self):
        workspace = json.dumps({"workspaces": ["apps/*"]})
        self.assertEqual(self.code({"package.json": workspace, "package-lock.json": "{}"}), 0)
        self.assertEqual(self.code({"package.json": workspace, "package-lock.json": "{}"}, repository=False), 0)
        self.assertEqual(self.code({"package.json": "{}", "pnpm-workspace.yaml": "packages: [apps/*]\n", "pnpm-lock.yaml": ""}), 0)

    def test_a_lock_of_an_unrelated_folder_above_does_not_count(self):
        self.assertEqual(self.code({"package.json": "{}", "package-lock.json": "{}"}), 1)
        self.assertEqual(self.code({"package.json": json.dumps({"workspaces": ["apps/*"]})}), 1)  # no lock at all
        self.assertEqual(self.code({"package.json": json.dumps({"workspaces": ["apps/*"]}), "package-lock.json": "{}",
                                    "apps/web/.git/HEAD": "ref: refs/heads/main\n"}, repository=False), 1)  # another repository


class Rf15RequirementsFolder(unittest.TestCase):
    def test_a_requirements_folder_is_a_resolution(self):
        for name, code in (("requirements/base.txt", 0), ("requirements/production.txt", 0), ("requirements.lock", 0),
                           ("requirements-lock.txt", 0), ("requirements/dev.txt", 1), ("docs/requirements.txt", 1)):
            with self.subTest(name), TempProject() as project:
                project.write("pyproject.toml", '[project]\ndependencies = ["django"]\n')
                project.write(name, "django==5.0\n")
                self.assertEqual(run_main(dependency_analyzer, [str(project.root)])[0], code)


class Rf16PlaceholderLint(unittest.TestCase):
    def reason(self, scripts):
        with TempProject() as project, mock.patch.object(lint_runner, "which", return_value="npm"):
            project.write("package.json", json.dumps({"scripts": scripts}))
            linter = lint_runner.detect_project_type(project.root)["linters"][0]
            self.assertEqual(linter["name"], "npm lint")
            return linter

    def test_a_script_that_checks_nothing_is_skipped(self):
        for script in ("echo 'Add lint script here'", 'echo "no lint yet" && exit 0', "exit 0", "true", ":"):
            with self.subTest(script):
                linter = self.reason({"lint": script})
                self.assertIsNone(linter["cmd"])
                self.assertIn("only prints a message or exits", json.dumps(linter))

    def test_a_script_that_runs_something_still_runs(self):
        for scripts in ({"lint": "echo a && node l.js"}, {"lint": "echo a && exit 1"}, {"lint": "exit 1"},
                        {"lint": "echo done", "prelint": "node l.js"}, {"lint": "echo a | node l.js"}):
            with self.subTest(scripts):
                self.assertIsNotNone(self.reason(scripts)["cmd"])

    def test_the_exit_code_is_skipped(self):
        with TempProject() as project:
            project.write("package.json", json.dumps({"scripts": {"lint": "exit 0"}}))
            self.assertEqual(run_main(lint_runner, [str(project.root)])[0], 3)


class Rf17NoFsmonitor(unittest.TestCase):
    def test_the_program_of_the_repository_does_not_run(self):
        with TempProject(subdir="p") as project:
            git(project.root, "init", "-q")
            project.write("a", "a")
            marker = project.root.parent / "ran"
            hook = project.write("hook.sh", f'#!/bin/sh\ntouch "{marker.as_posix()}"\n')
            os.chmod(hook, 0o755)
            git(project.root, "config", "core.fsmonitor", f'"{hook.as_posix()}"')
            code_state.compute(project.root)
            self.assertFalse(marker.exists())


class Rf18RepositoryOfAnotherUser(unittest.TestCase):
    def test_the_state_is_unavailable_and_never_the_same(self):
        with TempProject() as project:
            git(project.root, "init", "-q")
            project.write("a.py", "a = 1\n")
            project.write("log.txt", "one\n")
            git(project.root, "add", "-A")
            project.write(".gitignore", "log.txt\n")
            with mock.patch.dict(os.environ, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}):
                before = code_state.compute(project.root)
                self.assertIn("safe.directory", before["tree_fingerprint"])
                self.assertNotIn("not a git repository", before["head"])
                project.write("log.txt", "two\n")
                output = run_main(code_state, [str(project.root), "--expect", before["tree_fingerprint"]])[1]
            self.assertIn("DIFFERENT (code state unavailable", output)

    def test_a_project_without_git_still_has_a_fingerprint(self):
        with TempProject() as project, mock.patch.dict(os.environ, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}):
            project.write("a.py", "a = 1\n")
            state = code_state.compute(project.root)
            self.assertIn("not a git repository", state["head"])
            self.assertNotIn("unavailable", state["tree_fingerprint"])


if __name__ == "__main__":
    unittest.main()
