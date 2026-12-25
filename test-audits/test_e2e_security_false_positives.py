"""Found by the E2E run (scenario B): security_scan.py flagged a zero-dependency Node API.

- "Missing lock file" (high) for a package.json that declares no dependencies.
- "No obvious security-header configuration" for any project with a package.json, including
  CLIs, libraries and plain JSON APIs on node:http.
"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit

security_scan = load_audit("security_scan")


class TestSecurityFalsePositives(unittest.TestCase):
    def deps(self, package):
        with TempProject() as project, mock.patch.object(security_scan, "which", return_value=None):
            project.write("package.json", json.dumps(package))
            return security_scan.scan_dependencies(str(project.root))

    def configuration(self, files):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            return security_scan.scan_configuration(str(project.root))

    def test_no_lock_file_needed_without_dependencies(self):
        result = self.deps({"name": "x", "scripts": {"test": "node --test"}})
        self.assertFalse(any(f.get("type") == "Missing lock file" for f in result["findings"]))
        self.assertEqual(result["skipped"], [], "npm audit is not applicable, not skipped")
        self.assertTrue(str(result["npm_audit"]).startswith("not_applicable"))

    def test_lock_file_still_required_with_dependencies(self):
        result = self.deps({"name": "x", "dependencies": {"left-pad": "1.0.0"}})
        self.assertTrue(any(f.get("type") == "Missing lock file" for f in result["findings"]))

    def test_plain_node_api_is_not_a_web_ui_project(self):
        result = self.configuration({"package.json": '{"name": "api"}', "src/server.js": "require('node:http')\n"})
        self.assertEqual(result["checks"]["security_headers_config"], "not_applicable")

    def test_web_framework_still_requires_headers(self):
        result = self.configuration({"package.json": '{"dependencies": {"express": "^5"}}', "package-lock.json": "{}"})
        self.assertIs(result["checks"]["security_headers_config"], False)
        result = self.configuration({"index.html": "<!doctype html>"})
        self.assertIs(result["checks"]["security_headers_config"], False)


if __name__ == "__main__":
    unittest.main()
