"""Round 1 performance and runtime-bug regression tests."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit

bundle_analyzer = load_audit("bundle_analyzer")
code_state = load_audit("code_state")
geo_checker = load_audit("geo_checker")
lighthouse_audit = load_audit("lighthouse_audit")
lint_runner = load_audit("lint_runner")
pqc_audit = load_audit("pqc_audit")
security_scan = load_audit("security_scan")
seo_checker = load_audit("seo_checker")
test_runner = load_audit("test_runner")
type_coverage = load_audit("type_coverage")
ux_audit = load_audit("ux_audit")


class TestPerfRound1(unittest.TestCase):
    def test_code_state_rewritten_files_survives_git_index_failure(self):
        with TempProject() as project:
            f = project.write("a.txt", "hello\n")
            before = {
                "index": {"a.txt": ("100644", "abc123"), "b.txt": ("100644", "def456")},
                "nested": {},
                "files": {},
            }
            with mock.patch.object(code_state, "_index_entries", return_value=None), \
                    mock.patch.object(code_state, "_edited", return_value=None):
                self.assertEqual(code_state.rewritten_files(project.root, before), [])
            self.assertTrue(f.exists())

    def test_lint_runner_strips_all_fix_type_flags_and_respects_deadline(self):
        cleaned, writes = lint_runner._checking(["eslint", "--fix-type", "problem", "--fix-type", "layout", "--fix", "."])
        self.assertTrue(writes)
        self.assertEqual(cleaned, ["eslint", "."])

        with mock.patch.object(lint_runner, "run_external") as run_ext:
            self.assertFalse(lint_runner._only_line_endings(["biome", "check", "."], Path("."), {}, deadline=0.0))
            run_ext.assert_not_called()

    def test_test_runner_strip_js_comments_preserves_globs(self):
        cfg = 'export default { include: ["src/**/*.ts"], /* comment */ exclude: ["dist/**"] };'
        self.assertTrue(test_runner._config_reaches(cfg, "src/app.test.ts"))
        self.assertFalse(test_runner._config_reaches(cfg, "other/app.test.ts"))

    def test_bundle_analyzer_handles_root_bin_path(self):
        with TempProject() as project:
            project.write("package.json", json.dumps({"bin": {"cli": "/"}}))
            entries = bundle_analyzer._node_entries(project.root)
            self.assertIsInstance(entries, set)

    def test_lighthouse_audit_handles_non_dict_json(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            tmp_path = Path(tf.name)
        try:
            def fake_run(cmd, **_kw):
                out_arg = next(a for a in cmd if a.startswith("--output-path="))
                Path(out_arg.split("=", 1)[1]).write_text("[]", encoding="utf-8")
                return mock.Mock(timed_out=False, returncode=0, stdout="", stderr="")

            with mock.patch.object(lighthouse_audit, "which", return_value="lighthouse"), \
                    mock.patch.object(lighthouse_audit, "run_external", side_effect=fake_run):
                res = lighthouse_audit.run_lighthouse("http://127.0.0.1:1234", timeout=10)
            self.assertEqual(res["status"], "error")
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_ux_audit_ignores_comments_and_onscroll_strings(self):
        with TempProject() as project:
            page = project.write(
                "App.tsx",
                "/* font-family: A; font-family: B; font-family: C; font-family: D; */\n"
                "/* will-change: width; */\n"
                "/* track scroll progress */\n"
                "export function App() {\n"
                "  return <div onScroll={() => console.log('el.style.width = 1')}>ok</div>;\n"
                "}\n",
            )
            auditor = ux_audit.UXAuditor(root=str(project.root))
            auditor.audit_file(str(page))
            self.assertEqual(auditor.issues, [])

    def test_seo_checker_handles_uppercase_svg_and_img(self):
        with TempProject() as project:
            page = project.write("index.html", "<HTML><HEAD><SVG><Title>Icon</Title></SVG></HEAD><BODY><Img src='a.png'></BODY></HTML>\n")
            res = seo_checker.check_page(page, project.root)
            self.assertIn("Missing <title> tag", res["issues"])
            self.assertIn("Image missing alt attribute", res["issues"])

    def test_pqc_audit_pq102_and_pq118_precision(self):
        # R3-2: a 2048 after RSA on the line is a hit, whatever stands before the number (the rule of 2.3.1).
        rsa_hits = list(pqc_audit.match_rules("const key = 'RSA-4096'; const maxBytes = 2048;", "commercial"))
        self.assertTrue(any(rule.rule_id == "PQ102" for _, rule, _ in rsa_hits))

        # Same-line HMAC-SHA256 is skipped, while standalone SHA-256 on the next line is NOT hidden.
        same_line_hmac = list(pqc_audit.match_rules('tag = hmac.new(k, m, hashlib.sha256)', "cnsa2"))
        self.assertFalse(any(rule.rule_id == "PQ118" for _, rule, _ in same_line_hmac))
        next_line_sha = list(pqc_audit.match_rules(
            "tag = hmac.new(k, m, hashlib.sha256)\ndigest = hashlib.sha256(body).hexdigest()\n",
            "cnsa2",
        ))
        self.assertTrue(any(line == 2 and rule.rule_id == "PQ118" for line, rule, _ in next_line_sha))

        # PQ102 must still flag RSA-2048 when unrelated config keys appear earlier on the same line.
        rsa_with_timeout = list(pqc_audit.match_rules('createKey({ alg: "RSA", timeout: 5000, bits: 2048 })', "commercial"))
        self.assertTrue(any(rule.rule_id == "PQ102" for _, rule, _ in rsa_with_timeout))

        # PQ104 must detect ssh-dss even without substring "dsa".
        with TempProject() as project:
            project.write("sshd_config", "HostKeyAlgorithms +ssh-dss\n")
            res = pqc_audit.scan(str(project.root), "commercial")
            self.assertTrue(any(f["rule"] == "PQ104" for f in res["findings"]))

    def test_security_scan_detects_crlf_multiline_yaml_secret(self):
        with TempProject() as project:
            (project.root / "crlf.yaml").write_bytes(b"db:\r\n  password:\r\n    supersecret999!\r\n")
            res = security_scan.scan_secrets(str(project.root))
            self.assertTrue(any(f["file"].endswith("crlf.yaml") for f in res["findings"]))

    def test_test_runner_parse_counts_partial_matches(self):
        py_counts: dict = {}
        test_runner._parse_counts("  # pass 1\n=== 3 passed, 1 xfailed in 0.1s ===\n", py_counts)
        self.assertFalse(py_counts.get("generic", True))
        self.assertEqual(py_counts.get("tests_passed"), 3)
        self.assertEqual(py_counts.get("tests_expected_failures"), 1)

        bun_counts: dict = {}
        test_runner._parse_counts("  1 failing\n 4 pass\n 1 fail\n", bun_counts)
        self.assertEqual(bun_counts.get("tests_passed"), 4)
        self.assertEqual(bun_counts.get("tests_failed"), 1)

    def test_geo_checker_behind_barrel_handles_sibling_reexports(self):
        with TempProject() as project:
            root = project.root.resolve()
            index = project.write("index.ts", "export { Foo } from './sub';\nexport { Bar } from './sub';\n").resolve()
            project.write("sub/index.ts", "export { Foo } from './foo';\nexport { Bar } from './bar';\n")
            project.write("sub/foo.ts", "export const Foo = 1;\n")
            project.write("sub/bar.ts", "export const Bar = 2;\n")
            found = {p.resolve().relative_to(root).as_posix() for p in geo_checker._behind_barrel(index, {"Foo", "Bar"}, root)}
            self.assertEqual(found, {"sub/foo.ts", "sub/bar.ts"})

    def test_ux_audit_preserves_inline_style_write_inside_console_log(self):
        with TempProject() as project:
            page = project.write(
                "App.tsx",
                "export function App() {\n"
                "  return <div onScroll={() => console.log('top', el.style['top'] = '10px')}>ok</div>;\n"
                "}\n",
            )
            auditor = ux_audit.UXAuditor(root=str(project.root))
            auditor.audit_file(str(page))
            self.assertTrue(any("Scroll handler animating layout properties" in i for i in auditor.issues))

    def test_type_coverage_main_excludes_declaration_files(self):
        import contextlib
        import io

        with TempProject() as project:
            project.write("types.d.ts", "export const x: any = 1;\n")
            project.write("mod.d.mts", "export const y: any = 2;\n")
            project.write("cjs.d.cts", "export const z: any = 3;\n")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = type_coverage.main([str(project.root)])
            self.assertEqual(rc, type_coverage.EXIT_SKIPPED)

            project.write("app.ts", "export const ok: number = 1;\n")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = type_coverage.main([str(project.root)])
            self.assertEqual(rc2, type_coverage.EXIT_PASS)
            self.assertIn("No explicit 'any' escape hatches found", buf2.getvalue())


if __name__ == "__main__":
    unittest.main()
