"""Review 5, slice audits-core: regression tests for the verified findings.

security_scan (C3, G-02, A7, A8, M19), geo_checker (C2, B11), lighthouse_audit (A15, A13,
unpinned fix hint), audit_common (M22, A15), validation_runner (G-13), pqc_audit (A17, A18,
M26, B11, G-14), bundle_analyzer (A13, B11), dependency_analyzer (A13, M21, G-05, G-17),
schema_validator (M17), type_coverage (M20), lint_runner (M23), test_runner (A6, M24,
G-16), code_state (B9), verify_all (B11).
"""
from __future__ import annotations

import json
import os
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

security = load_audit("security_scan")
geo = load_audit("geo_checker")
lighthouse = load_audit("lighthouse_audit")
common = load_audit("audit_common")
runner = load_audit("validation_runner")
pqc = load_audit("pqc_audit")
bundle = load_audit("bundle_analyzer")
deps = load_audit("dependency_analyzer")
schema = load_audit("schema_validator")
types = load_audit("type_coverage")
lint = load_audit("lint_runner")
tests = load_audit("test_runner")
code_state = load_audit("code_state")
verify_all = load_audit("verify_all")

# Built at run time so no file in the repository looks like a key or a secret.
BEGIN, END = "-----BEGIN ", "-----END "


def pem(label: str) -> str:
    return f"{BEGIN}{label}-----\\nBODY\\n{END}{label}-----"


def secret_types(project: Path):
    return [(f["file"], f["type"]) for f in security.scan_secrets(str(project))["findings"]]


def patterns(project: Path):
    return [(f["file"], f["line"], f["pattern"]) for f in security.scan_code_patterns(str(project))["findings"]]


class TestSecurityScan(unittest.TestCase):
    def test_c3_every_private_key_header_is_found(self):
        labels = ("PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY", "DSA PRIVATE KEY",
                  "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY", "PGP PRIVATE KEY BLOCK")
        with TempProject() as p:
            for index, label in enumerate(labels):
                p.write(f"k{index}.js", f'const k = "{pem(label)}";\n')
            p.write("pub.js", f'const k = "{pem("PUBLIC KEY")}";\n')
            found = secret_types(p.root)
        self.assertEqual(sorted(name for name, kind in found if kind == "Private Key"),
                         sorted(f"k{index}.js" for index in range(len(labels))))

    def test_g02_ui_text_is_not_a_password_or_token(self):
        with TempProject() as p:
            p.write("src/messages.ts", 'export const m = {\n  password: "Enter your password",\n'
                                       '  resetToken: "The reset link has expired",\n'
                                       '  api_key: "Paste your API key here",\n};\n')
            p.write("src/config.ts", 'const password = "' + "hunter2" * 2 + '";\nconst token = "' + "a1B2c3D4e5" * 2 + '";\n')
            found = secret_types(p.root)
        self.assertEqual(sorted(found), [("src/config.ts", "Password"), ("src/config.ts", "Token")])

    def test_a7_comments_are_not_configuration(self):
        with TempProject() as p:
            p.write("package.json", '{"dependencies": {"next": "15.0.0"}}')
            p.write("next.config.js", "// TODO: add Content-Security-Policy\n"
                                      "// Never send Access-Control-Allow-Origin: \"*\"\n"
                                      "module.exports = {};\n")
            result = security.scan_configuration(str(p.root))
        issues = [f["issue"] for f in result["findings"]]
        self.assertEqual(issues, ["No obvious security-header configuration found"])

    def test_a7_bare_wildcard_in_nginx_is_found_and_a_commented_one_is_not(self):
        with TempProject() as p:
            p.write("deploy/nginx.conf", "# add_header Access-Control-Allow-Origin *;\n"
                                         "add_header Access-Control-Allow-Origin *;\n")
            p.write("other/nginx.conf", "# add_header Access-Control-Allow-Origin *;\n"
                                        "add_header Access-Control-Allow-Origin https://a.example;\n")
            result = security.scan_configuration(str(p.root))
        self.assertEqual([(f.get("file"), f["issue"]) for f in result["findings"]],
                         [("deploy/nginx.conf", "CORS wildcard")])

    def test_a8_insecure_flag_inside_a_string_is_found(self):
        with TempProject() as p:
            p.write("fetch.py", 'import subprocess\nsubprocess.run(["curl", "--insecure", url])\n# --insecure\n')
            found = patterns(p.root)
        self.assertEqual(found, [("fetch.py", 2, "Insecure flag")])

    def test_m19_multiline_shell_true_and_sql_fstring(self):
        with TempProject() as p:
            p.write("run.py", 'import subprocess\nsubprocess.run(\n    cmd,\n    shell=True,\n)\n'
                              'subprocess.run(cmd, shell=True)\n'
                              'q = f"""\n    SELECT * FROM users\n    WHERE id = {user_id}\n"""\n'
                              'safe = f"""\n    SELECT 1\n"""\n')
            found = patterns(p.root)
        self.assertIn(("run.py", 2, "subprocess shell=True"), found)
        self.assertIn(("run.py", 6, "subprocess shell=True"), found)
        self.assertIn(("run.py", 7, "SQL f-string"), found)
        self.assertEqual(len([f for f in found if f[2] == "SQL f-string"]), 1)
        self.assertEqual(len([f for f in found if f[2] == "subprocess shell=True"]), 2)

    def test_m19_env_files_are_not_code(self):
        with TempProject() as p:
            p.write(".env", "# DISABLE_SSL=false\nDISABLE_SSL=true\n")
            result = security.scan_code_patterns(str(p.root))
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["scanned_files"], 0)

    def test_m19_patterns_only_with_a_manifest_and_no_code_is_skipped(self):
        with TempProject() as p:
            p.write("package.json", "{}")
            code, out = run_main(security, [str(p.root), "--scan-type", "patterns", "--output", "summary"])
            all_code, _ = run_main(security, [str(p.root), "--scan-type", "deps", "--output", "summary"])
        self.assertEqual(code, 3, out)
        self.assertIn("SKIPPED (no source, configuration or dependency file to scan)", out)
        self.assertEqual(all_code, 0)

    def test_m19_unusual_line_breaks_keep_the_line_numbers(self):
        with TempProject() as p:
            p.write("a.js", "const s = 'x\u2028y';\n\x0c\neval(code);\n"
                            "el.dangerouslySetInnerHTML = {{ __html: DOMPurify.sanitize(h) }};\n")
            (p.root / "a.js").write_bytes((p.root / "a.js").read_text("utf-8").replace("\r\n", "\n").encode("utf-8"))
            found = patterns(p.root)
        self.assertEqual(found, [("a.js", 3, "eval() usage")])


class TestGeoChecker(unittest.TestCase):
    def test_c2_unclosed_backtick_is_linear(self):
        # 26 repetitions: the old regex took over 10 s, so this fails; with 40 it never came back (TAA-04).
        with TempProject() as p:
            page = p.write("app/blog/page.tsx", "export default () => <main><h1>T</h1><h2>a</h2><h2>b</h2>"
                                                "{'`'}" + "a." * 26 + "</main>\n")
            started = time.monotonic()
            result = geo.check_page(page, p.root)
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertIn("Single H1 heading (clear topic)", result["passed"])

    def test_b11_imported_images_are_not_page_content(self):
        with TempProject() as p:
            p.write("app/docs/hero.png", "<h1>not text</h1>")
            page = p.write("app/docs/page.tsx", 'import hero from "./hero.png";\n'
                                                "export default () => <main><h1>T</h1><h2>a</h2><h2>b</h2></main>;\n")
            result = geo.check_page(page, p.root)
        self.assertIn("Single H1 heading (clear topic)", result["passed"])

    def test_b11_printed_average_and_verdict_agree(self):
        with TempProject() as p:
            p.write("a.html", "<h1>a</h1>")
            p.write("b.html", "<h1>b</h1>")
            scores = iter([59, 60])
            with mock.patch.object(geo, "check_page", side_effect=lambda page, root: {
                    "file": page.name, "passed": [], "issues": [], "score": next(scores)}):
                code, out = run_main(geo, [str(p.root)])
        self.assertIn("AVERAGE GEO SCORE: 60%", out)
        self.assertEqual(json.loads(out[out.index("{"):])["passed"], True)
        self.assertEqual(code, 0)


class TestLighthouseAndCommandLines(unittest.TestCase):
    def test_a15_the_command_goes_through_the_batch_file_check(self):
        with mock.patch.object(lighthouse, "which", return_value="C:/npm/lighthouse.cmd"), \
                mock.patch.object(lighthouse, "run_external",
                                  side_effect=lighthouse.UnsafeCommandLine("holds %")) as run:
            code, out = run_main(lighthouse, ["http://localhost:3000/caf%C3%A9"])
        self.assertIsInstance(run.call_args.args[0], list)  # never a pre-built string that skips the check
        self.assertEqual(code, 3)
        report = json.loads(out)  # one JSON object, nothing after it
        self.assertTrue(report["verdict"].startswith("SKIPPED (Lighthouse cannot receive this command line"))
        self.assertFalse(hasattr(lighthouse, "windows_command_line"))

    def test_missing_cli_prints_one_json_object_with_a_pinned_fix(self):
        with mock.patch.object(lighthouse, "which", return_value=None):
            code, out = run_main(lighthouse, ["http://localhost:9"])
        report = json.loads(out)
        self.assertEqual(code, 3)
        self.assertEqual(report["verdict"], "SKIPPED (Lighthouse CLI not found on PATH)")
        self.assertIn("lighthouse@<version>", report["fix"])
        self.assertEqual(runner._skip_notes(out), ["SKIPPED (Lighthouse CLI not found on PATH)"])

    def test_a15_batch_file_path_is_checked_too(self):
        self.assertEqual(common.unsafe_batch_argument(["C:/a%b%/npm.cmd", "x"]), "C:/a%b%/npm.cmd")
        self.assertIsNone(common.unsafe_batch_argument(["C:/ab/npm.cmd", "a&b"]))

    def test_m22_negated_class_starting_with_a_bracket(self):
        rule = common.compile_pattern("[!]]")
        self.assertTrue(rule.matches("a", False))
        self.assertFalse(rule.matches("]", False))
        positive = common.compile_pattern("[]a]")
        self.assertTrue(positive.matches("]", False) and positive.matches("a", False))
        self.assertFalse(positive.matches("b", False))


class TestSkipNotes(unittest.TestCase):
    def test_g13_a_skipped_test_is_not_a_skipped_check(self):
        out = ("tests/test_db.py::test_query SKIPPED (no db)                  [ 50%]\n"
               "  [SKIP] mypy: SKIPPED (mypy is not installed)\n"
               "[SKIP] ruff - SKIPPED (ruff is not installed)\n"
               '  "overall_status": "SKIPPED (no source)",\n'
               "SKIPPED (coverage provider not installed)\n")
        self.assertEqual(runner._skip_notes(out), [
            "SKIPPED (mypy is not installed)", "SKIPPED (ruff is not installed)",
            "SKIPPED (no source)", "SKIPPED (coverage provider not installed)",
        ])


class TestPqcAudit(unittest.TestCase):
    def test_a17_certificate_followed_by_its_key_is_a_private_key(self):
        with TempProject() as p:
            p.write("certs/server.pem", pem("CERTIFICATE").replace("\\n", "\n") + "\n"
                    + pem("RSA PRIVATE KEY").replace("\\n", "\n") + "\n")
            report = pqc.scan(str(p.root))
            open_report = pqc.scan(str(p.root), path_filter=common.PathFilter(p.root, gitignore=False))
        self.assertEqual(report["trust_material"][0]["kind"], "private-key")
        finding = [f for f in report["findings"] if f["rule"] == "PQ115"][0]
        self.assertIn("not ignored by git", finding["label"])
        self.assertIn("key material never printed", finding["label"])
        self.assertNotIn("content not read", finding["label"])
        self.assertNotIn("BODY", json.dumps(report))
        open_label = [f for f in open_report["findings"] if f["rule"] == "PQ115"][0]["label"]
        self.assertIn("--no-gitignore", open_label)
        self.assertNotIn("not ignored by git", open_label)

    def test_a18_only_paths_are_normalised(self):
        with TempProject() as p:
            project = p.root / "app"
            (project / "src").mkdir(parents=True)
            (p.root / "other").mkdir()
            (project / "lib").mkdir()
            (project / "lib" / "a.js").write_text("const c = 'prime256v1';\n", encoding="utf-8")
            outside, out = run_main(pqc, [str(project), "--only", "../other"])
            inside, out2 = run_main(pqc, [str(project), "--only", "src/../lib"])
        self.assertEqual(outside, 2, out)
        self.assertIn("outside the project", out)
        self.assertEqual(inside, 0, out2)
        self.assertEqual(json.loads(out2)["scanned"]["code_files"], 1)

    def test_a18_test_manifests_never_fail_and_requirements_is_not_a_document(self):
        with TempProject() as p:
            p.write("tests/requirements.txt", "pycrypto==2.6.1\n")
            code, out = run_main(pqc, [str(p.root), "--fail-on", "high"])
        report = json.loads(out)
        self.assertEqual([(f["rule"], f["context"]) for f in report["findings"]], [("PQ501", "test")])
        self.assertEqual(report["scanned"]["documents_not_read"], 0)
        self.assertEqual(code, 0)

    def test_a18_unreadable_manifest_is_a_gap(self):
        with TempProject() as p:
            p.write("package.json", "{}")
            p.write("src/a.js", "const x = 1;\n")
            with mock.patch.object(pqc, "scan_manifest", side_effect=PermissionError("denied")):
                report = pqc.scan(str(p.root))
        self.assertEqual(report["gaps"], ["package.json: denied"])

    def test_m26_auto_is_not_cnsa2_and_lowercase_ed448(self):
        with TempProject() as p:
            p.write("nginx.conf", "ssl_ecdh_curve auto;\n")
            p.write("sign.js", "crypto.generateKeyPairSync('ed448');\n")
            p.write("bun.lock", "{}\n")
            commercial = pqc.scan(str(p.root), "commercial")
            cnsa2 = pqc.scan(str(p.root), "cnsa2")
        self.assertNotIn("PQ203", {f["rule"] for f in commercial["findings"]})
        self.assertIn("PQ203", {f["rule"] for f in cnsa2["findings"]})
        self.assertIn("PQ105", {f["rule"] for f in commercial["findings"]})
        self.assertEqual(commercial["lockfiles"], ["bun.lock"])


class TestBundleAndDependencies(unittest.TestCase):
    def test_b11_zero_total_limit_without_javascript(self):
        with TempProject() as p:
            p.write("dist/app.css", "body{}")
            code, out = run_main(bundle, [str(p.root), "--total-js-fail-kib", "0"])
        self.assertEqual(code, 0, out)

    def test_a13_json_skips_print_one_json_object(self):
        with TempProject() as p:
            code, out = run_main(bundle, [str(p.root), "--output", "json"])
            dcode, dout = run_main(deps, [str(p.root), "--output", "json"])
        self.assertEqual((code, dcode), (3, 3))
        self.assertTrue(json.loads(out)["verdict"].startswith("SKIPPED (no build output found"))
        self.assertEqual(json.loads(dout)["verdict"], "SKIPPED (no dependency manifest found)")
        self.assertEqual(runner._skip_notes(dout), ["SKIPPED (no dependency manifest found)"])

    def test_m21_workspaces_tool_only_pyproject_and_git_urls(self):
        with TempProject() as p:
            p.write("Cargo.toml", "[workspace]\nmembers = ['crates/a']\n")
            p.write("Cargo.lock", "")
            p.write("crates/a/Cargo.toml", "[package]\nname = 'a'\n")
            p.write("tools/pyproject.toml", "[tool.ruff]\nline-length = 100\n")
            p.write("svc/pyproject.toml", "[project]\nname = 's'\ndependencies = ['httpx']\n")
            p.write("package.json", '{"dependencies": {"a": "git+https://github.com/o/a.git", '
                                    '"b": "git+ssh://git@github.com/o/b.git", "c": "1.0.0"}}')
            p.write("package-lock.json", "{}")
            report = deps.analyze(p.root)
        found = sorted((f["file"], f["issue"]) for f in report["findings"])
        self.assertEqual(found, [
            ("package.json", "Dependency fetched from mutable remote"),
            ("package.json", "Dependency fetched from mutable remote"),
            ("svc/pyproject.toml", "No recognized Python lock/resolution file"),
        ])


class TestSchemaTypesLint(unittest.TestCase):
    def test_m17_index_of_another_model_does_not_count(self):
        with TempProject() as p:
            path = p.write("prisma/schema.prisma",
                           "model Post {\n  id Int @id\n  createdAt DateTime\n  authorId Int\n}\n"
                           "model Comment {\n  id Int @id\n  createdAt DateTime\n  authorId Int\n"
                           "  @@index([authorId])\n}\n")
            issues = schema.validate_prisma_schema(path)
        self.assertEqual(issues, ["Consider adding @@index([authorId]) for better query performance in Post"])

    def test_m20_any_in_strings_and_comments_and_tsc_evidence(self):
        with TempProject() as p:
            p.write("src/a.ts", "// cast as any here\nconst s = 'x as any';\nconst v = y as any;\n")
            p.write("packages/web/tsconfig.json", "{}")
            run = {"config": str(p.root / "packages/web/tsconfig.json"), "status": "failed", "returncode": 2,
                   "output": "src/a.ts(3,5): error TS2322: Type 'x' is not assignable"}
            with mock.patch.object(types, "_run_typescript_compilers", return_value=[run]):
                result = types.check_typescript_coverage(p.root)
        self.assertEqual(result["stats"]["any_count"], 1)
        self.assertIn("    tsc -p packages/web/tsconfig.json (exit 2):", result["issues"])
        self.assertIn("      src/a.ts(3,5): error TS2322: Type 'x' is not assignable", result["issues"])

    def test_m20_unreadable_file_is_skipped(self):
        with TempProject() as p:
            p.write("src/a.ts", "const v: any = 1;\n")
            p.write("b.py", "def f(x: int) -> int:\n    return x\n")
            denied = PermissionError("denied")  # TAA-01: the TypeScript part reads text, the Python part bytes
            with mock.patch.object(Path, "read_text", side_effect=denied), \
                    mock.patch.object(Path, "read_bytes", side_effect=denied):
                ts = types.check_typescript_coverage(p.root)
                py = types.check_python_coverage(p.root)
        self.assertEqual(ts["stats"]["any_count"], 0)
        self.assertEqual(py["stats"]["parse_errors"], 0)
        self.assertEqual((py["files"], py["stats"]["typed_functions"]), (1, 0))  # seen, not counted

    def test_m23_hoisted_node_bin_and_project_venv(self):
        with TempProject() as p:
            exe = ".cmd" if os.name == "nt" else ""
            for rel in (f"node_modules/.bin/eslint{exe}", f"pkg/.venv/{'Scripts' if os.name == 'nt' else 'bin'}/ruff"
                        + (".exe" if os.name == "nt" else "")):
                target = p.write(rel, "")
                target.chmod(0o755)
            (p.root / "pkg").mkdir(exist_ok=True)
            self.assertIsNotNone(lint.local_bin(p.root / "pkg", "eslint"))
            self.assertIsNotNone(lint.venv_tool(p.root / "pkg", "ruff"))
            self.assertIsNone(lint.venv_tool(p.root, "ruff"))


class TestTestRunner(unittest.TestCase):
    def test_a6_cached_go_packages_are_test_evidence(self):
        out = "ok  \texample.com/app/pkg\t(cached)\n?   \texample.com/app/cmd\t[no test files]\n"
        self.assertTrue(tests.has_test_evidence(out))

    def test_m24_toml_comment_after_an_escaped_quote(self):
        self.assertEqual(tests._toml_strip_comment('name = "a\\" #b" # c'), 'name = "a\\" #b" ')
        self.assertEqual(tests._toml_strip_comment("x = 'a#b' # c"), "x = 'a#b' ")

    def test_m24_several_node_mocha_and_dotnet_summaries_add_up(self):
        node = "ℹ tests 2\nℹ pass 2\nℹ fail 0\n...\nℹ tests 3\nℹ pass 2\nℹ fail 1\n"
        mocha = "  2 passing\n\n  3 passing\n  1 failing\n"
        dotnet = ("Test summary: total: 2, failed: 0, succeeded: 2, skipped: 0\n"
                  "Test summary: total: 3, failed: 1, succeeded: 2, skipped: 0\n")
        for output, expected in ((node, (5, 4, 1)), (mocha, (6, 5, 1)), (dotnet, (5, 4, 1))):
            result = {}
            with self.subTest(output=output[:20]):
                self.assertTrue(tests._parse_counts(output, result))
                self.assertEqual((result["tests_run"], result["tests_passed"], result["tests_failed"]), expected)

    def test_g16_skip_json_has_the_documented_keys(self):
        with TempProject() as p:
            code, out = run_main(tests, [str(p.root)])
        report = json.loads(out[out.index("{"):])
        self.assertEqual(code, 3)
        for key in ("status", "timed_out", "exit_code", "duration_seconds", "tests_run", "tests_passed",
                    "tests_failed", "tests_skipped", "counts_parsed", "coverage", "reason"):
            self.assertIn(key, report)
        self.assertIsNone(report["exit_code"])


class TestCodeStateAndSuites(unittest.TestCase):
    def test_b9_submodule_git_cannot_list_is_never_dropped_in_silence(self):
        with TempProject() as p:
            (p.root / "sub" / ".git").mkdir(parents=True)

            def fake_git(project, *args):
                return b"sub\0" if "--cached" in args else b""

            with mock.patch.object(code_state, "_git", side_effect=fake_git), \
                    mock.patch.object(code_state, "_index_entries", return_value={"sub": ("160000", "abc")}), \
                    mock.patch.object(code_state, "_add_nested", return_value=False):
                with self.assertRaises(code_state.UnlistedFolder):
                    code_state.git_files(p.root)

    def test_b9_broken_symlink_first_still_probes_the_case(self):
        with TempProject() as p:
            try:
                os.symlink(str(p.root / "missing"), str(p.root / "Alink"))
            except (OSError, NotImplementedError):
                self.skipTest("symlinks need a privilege here")
            probe = p.root / "PROBE_case"
            probe.write_text("x", encoding="utf-8")
            expected = (p.root / "probe_CASE").exists()
            self.assertEqual(code_state.ignores_case(p.root), expected)

    def test_b11_the_smoke_test_is_not_called_e2e(self):
        names = [spec.name for spec in verify_all.SUITE]
        self.assertIn("Playwright Smoke Test", names)
        self.assertNotIn("Playwright E2E", names)


if __name__ == "__main__":
    unittest.main()
