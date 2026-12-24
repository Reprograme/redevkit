"""Review 6: regression tests for the audit findings of the third verification report.

A13 (--json stays pure JSON when SKIPPED: ux_audit, mobile_audit, i18n_checker,
playwright_runner), A15 (URL hint names the Windows % limit), M19 (next.config.cjs),
M16 (mobile_audit leftovers), B11 (Lighthouse that cannot start is SKIPPED; pqc .conf).
"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")
i18n = load_audit("i18n_checker")
playwright = load_audit("playwright_runner")
lighthouse = load_audit("lighthouse_audit")
runner = load_audit("validation_runner")
security = load_audit("security_scan")
pqc = load_audit("pqc_audit")


class A13PureJsonWhenSkipped(unittest.TestCase):
    def assert_pure_json_skip(self, code, out):
        self.assertEqual(code, 3)
        data = json.loads(out)  # nothing after the JSON object
        self.assertEqual(data["status"], "skipped")
        self.assertTrue(data["verdict"].startswith("SKIPPED ("))
        # The orchestrators still read the reason (a JSON string value).
        self.assertEqual(runner._skip_notes(out), [data["verdict"]])

    def test_ux_mobile_i18n(self):
        for module in (ux, mobile, i18n):
            with self.subTest(module=module.__name__), TempProject() as p:
                p.write("README.md", "# nothing to audit\n")
                self.assert_pure_json_skip(*run_main(module, [str(p.root), "--json"]))

    def test_text_mode_keeps_the_skipped_line(self):
        with TempProject() as p:
            p.write("README.md", "# nothing to audit\n")
            code, out = run_main(mobile, [str(p.root)])
        self.assertEqual(code, 3)
        self.assertIn("SKIPPED (no React Native or Flutter source files found)", out)

    def test_playwright_without_the_python_package(self):
        with mock.patch.object(playwright, "sync_playwright", None):
            self.assert_pure_json_skip(*run_main(playwright, ["http://localhost:1"]))


class A15UrlHint(unittest.TestCase):
    def test_hint_names_the_windows_percent_limit(self):
        for module in (lighthouse, runner):
            with self.subTest(module=module.__name__):
                with self.assertRaises(Exception) as ctx:
                    module.valid_url("http://localhost/a b")
                self.assertIn("% or !", str(ctx.exception))


class M19NextConfigCjs(unittest.TestCase):
    def test_headers_in_next_config_cjs_count(self):
        with TempProject() as p:
            p.write("package.json", '{"dependencies": {"next": "15.0.0"}}')
            p.write("next.config.cjs", "module.exports = { async headers() { return [{ source: '/(.*)', "
                                       "headers: [{ key: 'Content-Security-Policy', value: \"default-src 'self'\" }] }]; } };\n")
            result = security.scan_configuration(str(p.root))
        self.assertTrue(result["checks"]["security_headers_config"])
        self.assertNotIn("No obvious security-header configuration found", [f["issue"] for f in result["findings"]])


class M16MobileLeftovers(unittest.TestCase):
    def audit(self, name, content):
        with TempProject() as p:
            path = p.write(name, content)
            auditor = mobile.MobileAuditor(root=str(p.root))
            auditor.audit_file(str(path))
        return auditor

    def test_multi_line_animated_timing_of_a_layout_value(self):
        auditor = self.audit("a.tsx", "import { Animated } from 'react-native';\n"
                                      "Animated.timing(\n  widthAnim,\n  { toValue: 200, duration: 300 }\n).start();\n")
        self.assertTrue(any("Animating layout properties" in i for i in auditor.issues), auditor.issues)

    def test_transform_animation_is_not_layout(self):
        auditor = self.audit("b.tsx", "import { Animated } from 'react-native';\n"
                                      "Animated.timing(scale, { toValue: 1 }).start();\nconst s = { width: 10 };\n")
        self.assertFalse(any("Animating layout properties" in i for i in auditor.issues), auditor.issues)

    def test_flutter_import_with_double_quotes(self):
        auditor = self.audit("main.dart", 'import "package:flutter/material.dart";\nvoid main() {}\n')
        self.assertEqual(auditor.files_checked, 1)
        self.assertEqual(auditor.get_report()["mobile_files"], 1)


class B11LighthouseCannotStart(unittest.TestCase):
    def test_permission_error_is_skipped_not_an_error(self):
        with mock.patch.object(lighthouse, "which", return_value="/usr/bin/lighthouse"), \
                mock.patch.object(lighthouse, "run_external", side_effect=PermissionError("not executable")):
            result = lighthouse.run_lighthouse("http://localhost:1")
        self.assertEqual(result["status"], "skipped")
        self.assertIn("could not start", result["reason"])

    def test_unsafe_command_line_is_still_skipped_with_its_reason(self):
        with mock.patch.object(lighthouse, "which", return_value="lighthouse.cmd"), \
                mock.patch.object(lighthouse, "run_external", side_effect=lighthouse.UnsafeCommandLine("holds %")):
            result = lighthouse.run_lighthouse("http://localhost:1/%41")
        self.assertEqual(result["status"], "skipped")
        self.assertIn("cannot receive this command line", result["reason"])

    def test_pqc_conf_files_are_still_config_by_their_suffix(self):
        from pathlib import Path
        for name in ("nginx.conf", "NGINX.CONF", "haproxy.cfg"):
            with self.subTest(name=name):
                self.assertEqual(pqc.file_kind(Path("deploy") / name), "config")


if __name__ == "__main__":
    unittest.main()
