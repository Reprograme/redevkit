"""R8, REL-16: a tool of the test script that waits for the package install is SKIPPED, not FAIL, also
when its command has another name than its package (``tsc`` of ``typescript``) and node_modules exists."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit

test_runner = load_audit("test_runner")
lint_runner = load_audit("lint_runner")


def missing(script, deps, installed=(), on_path=("node",), installs=True):
    """What the runner finds missing in a project whose install left out some packages (``installs``)."""
    with TempProject() as project:
        if installs:
            project.write("node_modules/other/package.json", "{}")
        with mock.patch.object(test_runner, "local_bin", side_effect=lambda _, name: name if name in installed else None), \
                mock.patch.object(test_runner, "which", side_effect=lambda name: name if name in on_path else None):
            return test_runner._missing_script_tool(project.root, {"test": script}, {name: "1" for name in deps})


class TestToolOfAnotherPackage(unittest.TestCase):
    TOOLS = (
        ("tsc --noEmit && node --test", "typescript", "tsc"),
        ("ng test", "@angular/cli", "ng"),
        ("nest build && node --test", "@nestjs/cli", "nest"),
        ("npx playwright test", "@playwright/test", "playwright"),
        ("cucumber-js", "@cucumber/cucumber", "cucumber-js"),
        ("biome check . && node --test", "@biomejs/biome", "biome"),
    )

    def test_a_declared_package_that_is_not_installed(self):
        for script, package, tool in self.TOOLS:
            for installs in (True, False):
                with self.subTest(script, installs=installs):
                    self.assertEqual(missing(script, [package], installs=installs), tool)

    def test_an_installed_tool_or_one_on_the_path_runs(self):
        for script, package, tool in self.TOOLS:
            with self.subTest(script):
                self.assertIsNone(missing(script, [package], installed=(tool,)))
                self.assertIsNone(missing(script, [package], on_path=("node", tool)))

    def test_a_tool_that_no_package_declares_is_a_broken_script(self):
        for script, deps in (("tsc --noEmit", ["left-pad"]), ("ng test", ["typescript"]), ("jset", ["jest"])):
            with self.subTest(script):
                self.assertIsNone(missing(script, deps))

    def test_the_run_is_skipped(self):
        with TempProject() as project:
            project.write("package.json", json.dumps(
                {"scripts": {"test": "tsc --noEmit && node --test"}, "devDependencies": {"typescript": "5"}}))
            project.write("node_modules/other/package.json", "{}")
            with mock.patch.object(test_runner, "which", side_effect=lambda name: name if name in ("npm", "node") else None):
                detected = test_runner.detect_test_framework(project.root)
        self.assertIn("tsc is not in node_modules/.bin", detected["skip_reason"])


class TestLintScript(unittest.TestCase):
    def missing(self, script, deps, on_path=()):
        with TempProject() as project, \
                mock.patch.object(lint_runner, "which", side_effect=lambda name: name if name in on_path else None):
            return lint_runner.missing_lint_command(project.root, {"lint": script}, {name: "1" for name in deps})

    def test_the_compiler_of_the_machine_is_not_the_one_of_the_project(self):
        self.assertIn("tsc is not installed", self.missing("tsc --noEmit", ["typescript"], on_path=("tsc",)) or "")

    def test_a_script_run_by_node_is_not_judged_by_the_types_of_node(self):
        self.assertIsNone(self.missing("node scripts/lint.mjs", ["@types/node"], on_path=("node",)))


if __name__ == "__main__":
    unittest.main()
