"""PQ1: pqc_audit.py, the post-quantum inventory behind redevkit-post-quantum (1.4.0).

The scanner is a lead generator: it must find the classic weak spots, stay quiet on
comments, documents, lockfiles and post-quantum names (ML-DSA is not DSA, X25519MLKEM768
is not a classical curve), never print key material, honour the shared path filter and
never fail a CI guard because of test files. It must also stay out of verify_all.py and
checklist.py: the post-quantum audit runs only when the user asks for it.
"""
from __future__ import annotations

import json
import unittest

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

pqc = load_audit("pqc_audit")

# Built at run time so no file in the repository looks like a private key.
PEM_PRIVATE = "-----BEGIN " + "PRIVATE KEY-----\nSECRETBODYMARKER\n-----END " + "PRIVATE KEY-----\n"


def rules_at(report, rel):
    return {(f["rule"], f["line"]) for f in report["findings"] if f["file"] == rel}


class TestPq1Detection(unittest.TestCase):
    def test_classic_weak_spots_are_found_with_the_profile_severity(self):
        with TempProject() as p:
            p.write("src/keys.js", "const k = generateKeyPairSync('rsa', { modulusLength: 1024 });\n"
                                   "jwt.sign(payload, key, { algorithm: 'RS256' });\n")
            p.write("deploy/nginx.conf", "ssl_protocols TLSv1.1 TLSv1.2;\nssl_ecdh_curve prime256v1;\n")
            commercial = pqc.scan(str(p.root), "commercial")
            cnsa2 = pqc.scan(str(p.root), "cnsa2")
        by_rule = {f["rule"]: f for f in commercial["findings"]}
        self.assertEqual(by_rule["PQ101"]["severity"], "critical")       # RSA-1024
        self.assertEqual(by_rule["PQ201"]["severity"], "critical")       # TLS 1.1
        self.assertEqual(by_rule["PQ401"]["severity"], "medium")         # RS256, commercial
        self.assertIn("PQ203", by_rule)                                  # group list without ML-KEM
        self.assertEqual({f["rule"]: f for f in cnsa2["findings"]}["PQ401"]["severity"], "high")

    def test_post_quantum_names_are_not_classical_findings(self):
        with TempProject() as p:
            p.write("src/pq.go", 'cfg.CurvePreferences = []tls.CurveID{tls.X25519MLKEM768, tls.X25519}\n'
                                 'sig := mldsa.Sign(key, msg) // ML-DSA-87 and SLH-DSA are post-quantum\n'
                                 'alg := "ML-DSA-87"\n'
                                 'group := "SecP256r1MLKEM768"\n')
            report = pqc.scan(str(p.root), "commercial")
        rules = {r for r, _ in rules_at(report, "src/pq.go")}
        self.assertNotIn("PQ104", rules)   # ML-DSA is not DSA
        self.assertNotIn("PQ106", rules)   # SecP256r1MLKEM768 is a hybrid group, not P-256
        self.assertNotIn("PQ203", rules)   # the group list includes ML-KEM
        self.assertTrue(report["pqc_present"])

    def test_python_ssl_alias_is_not_a_finding_but_sslv3_is(self):
        with TempProject() as p:
            p.write("src/a.py", "ctx = ssl.SSLContext(ssl.PROTOCOL_SSLv23)\n")
            p.write("src/b.py", "options = ['SSLv3']\n")
            report = pqc.scan(str(p.root), "commercial")
        self.assertEqual(rules_at(report, "src/a.py"), set())
        self.assertIn(("PQ201", 1), rules_at(report, "src/b.py"))

    def test_aes128_matters_only_in_cnsa2(self):
        with TempProject() as p:
            p.write("src/c.js", "crypto.createCipheriv('aes-128-gcm', key, iv);\n")
            self.assertEqual(rules_at(pqc.scan(str(p.root), "commercial"), "src/c.js"), set())
            self.assertIn(("PQ113", 1), rules_at(pqc.scan(str(p.root), "cnsa2"), "src/c.js"))


class TestPq1Noise(unittest.TestCase):
    def test_comments_documents_and_lockfiles_are_not_matched(self):
        with TempProject() as p:
            p.write("src/a.js", "// legacy: RSA 1024 and TLSv1.1 were removed\nconst ok = 1;\n")
            p.write("src/b.py", "# RSA 1024\nx = 1\n")
            p.write("deploy/site.conf", "# ssl_protocols TLSv1;\nlisten 443 ssl;\n")
            p.write("README.md", "We used RSA 1024 and TLSv1.0 before.\n")
            p.write("package-lock.json", '{"integrity": "sha1-abcdef"}\n')
            report = pqc.scan(str(p.root), "commercial")
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["lockfiles"], ["package-lock.json"])
        self.assertEqual(report["scanned"]["documents_not_read"], 1)

    def test_gitignored_and_excluded_paths_are_not_scanned(self):
        with TempProject() as p:
            p.write(".gitignore", "local/\n")
            p.write("local/dev.js", "generateKeyPairSync('rsa', { modulusLength: 1024 })\n")
            p.write("node_modules/x/index.js", "generateKeyPairSync('rsa', { modulusLength: 1024 })\n")
            p.write("src/ok.js", "const a = 1;\n")
            report = pqc.scan(str(p.root), "commercial")
        self.assertEqual(report["findings"], [])

    def test_only_limits_the_scope(self):
        with TempProject() as p:
            p.write("svc-a/k.js", "algorithm: 'RS256'\n")
            p.write("svc-b/k.js", "algorithm: 'RS256'\n")
            report = pqc.scan(str(p.root), "commercial", only=["svc-a"])
        self.assertEqual({f["file"] for f in report["findings"]}, {"svc-a/k.js"})


class TestPq1TestFilesAndExitCodes(unittest.TestCase):
    def test_test_files_are_inventory_and_never_fail_the_guard(self):
        with TempProject() as p:
            p.write("tests/keys.test.js", "generateKeyPairSync('rsa', { modulusLength: 1024 })\n")
            p.write("src/ok.js", "const a = 1;\n")
            code, out = run_main(pqc, [str(p.root), "--fail-on", "critical"])
            self.assertEqual(code, 0)
            report = json.loads(out)
            self.assertEqual(report["findings"][0]["context"], "test")
            p.write("src/bad.js", "generateKeyPairSync('rsa', { modulusLength: 1024 })\n")
            code, _ = run_main(pqc, [str(p.root), "--fail-on", "critical"])
            self.assertEqual(code, 1)
            code, _ = run_main(pqc, [str(p.root)])
            self.assertEqual(code, 0, "the default --fail-on is none: an inventory never fails by itself")

    def test_nothing_to_scan_is_skipped_never_clean(self):
        with TempProject() as p:
            p.write("README.md", "docs only\n")
            code, out = run_main(pqc, [str(p.root)])
        self.assertEqual(code, 3)
        self.assertTrue(json.loads(out)["summary"]["status"].startswith("SKIPPED"))

    def test_usage_error(self):
        code, _ = run_main(pqc, ["/definitely/not/here"])
        self.assertEqual(code, 2)


class TestPq1Inventory(unittest.TestCase):
    def test_trust_material_is_listed_by_kind_and_key_bytes_never_printed(self):
        with TempProject() as p:
            p.write("certs/server.pem", "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n")
            p.write("certs/server.key", PEM_PRIVATE)
            (p.root / "certs" / "store.p12").write_bytes(b"\x30\x82\x00\x00")
            code, out = run_main(pqc, [str(p.root)])
        self.assertNotIn("SECRETBODYMARKER", out)
        kinds = {t["file"]: t["kind"] for t in json.loads(out)["trust_material"]}
        self.assertEqual(kinds, {"certs/server.pem": "certificate", "certs/server.key": "private-key",
                                 "certs/store.p12": "keystore"})
        self.assertEqual(code, 0)

    def test_crypto_libraries_and_runtimes_are_inventoried(self):
        with TempProject() as p:
            p.write("package.json", json.dumps({"engines": {"node": ">=20"},
                                                "dependencies": {"node-forge": "^1", "@noble/post-quantum": "^0.4"}}))
            p.write("requirements.txt", "pycrypto==2.6.1\nrequests\n")
            p.write("go.mod", "module x\n\ngo 1.22\n")
            p.write("Dockerfile", "FROM node:20-alpine\n")
            report = pqc.scan(str(p.root), "commercial")
        libs = {(l["file"], l["library"]): l["pqc"] for l in report["crypto_libraries"]}
        self.assertEqual(libs[("package.json", "node-forge")], False)
        self.assertEqual(libs[("package.json", "@noble/post-quantum")], True)
        self.assertIn(("requirements.txt", "pycrypto"), libs)
        self.assertNotIn(("requirements.txt", "requests"), libs)
        rules = {f["rule"] for f in report["findings"]}
        self.assertIn("PQ501", rules)   # unmaintained pycrypto
        self.assertIn("PQ502", rules)   # go 1.22
        runtimes = {(r["file"], r["runtime"]) for r in report["runtimes"]}
        self.assertTrue({("package.json", "node"), ("go.mod", "go"), ("Dockerfile", "image node")} <= runtimes)


class TestPq1ReviewFixes(unittest.TestCase):
    """Defects found by the independent review of 1.4.0, each reproduced first."""

    def test_signature_names_and_single_des_are_found(self):
        with TempProject() as p:
            p.write("src/Sig.java", 'Signature s = Signature.getInstance("SHA1withRSA");\n'
                                    'Cipher c = Cipher.getInstance("DES/CBC/PKCS5Padding");\n')
            p.write("src/d.py", "cipher = DES.new(key, DES.MODE_ECB)\nprint('des documentos')\n")
            report = pqc.scan(str(p.root), "commercial")
        java = rules_at(report, "src/Sig.java")
        self.assertIn(("PQ111", 1), java)
        self.assertIn(("PQ112", 2), java)
        self.assertEqual(rules_at(report, "src/d.py"), {("PQ112", 1)})
        self.assertEqual({f["severity"] for f in report["findings"] if f["rule"] == "PQ112"}, {"critical"})

    def test_cnsa2_accepts_only_ml_kem_1024_groups(self):
        with TempProject() as p:
            p.write("deploy/a.conf", "ssl_ecdh_curve X25519MLKEM768:X25519;\n")
            p.write("deploy/b.conf", "ssl_ecdh_curve SecP384r1MLKEM1024:secp384r1;\n")
            commercial = pqc.scan(str(p.root), "commercial")
            cnsa2 = pqc.scan(str(p.root), "cnsa2")
        self.assertEqual({r for r, _ in rules_at(commercial, "deploy/a.conf")} & {"PQ203", "PQ204"}, set())
        self.assertTrue({("PQ203", 1), ("PQ204", 1)} <= rules_at(cnsa2, "deploy/a.conf"))
        self.assertEqual({r for r, _ in rules_at(cnsa2, "deploy/b.conf")} & {"PQ203", "PQ204"}, set())

    def test_auto_and_multi_line_group_lists_are_not_findings(self):
        with TempProject() as p:
            p.write("deploy/n.conf", "ssl_ecdh_curve auto;\n")
            p.write("src/tls.go", "cfg := &tls.Config{\n\tCurvePreferences: []tls.CurveID{\n"
                                  "\t\ttls.X25519MLKEM768,\n\t\ttls.X25519,\n\t},\n}\n")
            report = pqc.scan(str(p.root), "commercial")
        self.assertNotIn("PQ203", {f["rule"] for f in report["findings"]})

    def test_private_key_files_are_critical_findings_here(self):
        with TempProject() as p:
            p.write("keys/server.key", PEM_PRIVATE.replace("BEGIN ", "BEGIN RSA ").replace("END ", "END RSA "))
            p.write("keys/id_ed25519", "opaque\n")
            p.write("keys/id_ed25519.pub", "ssh-ed25519 AAAA\n")
            code, out = run_main(pqc, [str(p.root), "--fail-on", "critical"])
        self.assertNotIn("SECRETBODYMARKER", out)
        keys = {(f["file"], f["severity"]) for f in json.loads(out)["findings"] if f["rule"] == "PQ115"}
        self.assertEqual(keys, {("keys/server.key", "critical"), ("keys/id_ed25519", "critical")})
        self.assertEqual(code, 1)

    def test_only_accepts_dot_slash_and_absolute_paths_and_rejects_missing_ones(self):
        with TempProject() as p:
            p.write("src/k.js", "algorithm: 'RS256'\n")
            for value in ("./src", "src/", str(p.root / "src")):
                code, out = run_main(pqc, [str(p.root), "--only", value])
                self.assertEqual(code, 0, value)
                self.assertEqual(len(json.loads(out)["findings"]), 1, value)
            code, _ = run_main(pqc, [str(p.root), "--only", "nope"])
            self.assertEqual(code, 2)

    def test_report_file_is_utf8_json_and_creates_its_folder(self):
        with TempProject() as p:
            p.write("src/k.js", "algorithm: 'RS256' // é\n")
            target = p.root / ".redevkit" / "tmp" / "pqc-scan.json"
            code, _ = run_main(pqc, [str(p.root), "--report", str(target), "--output", "summary"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(target.read_bytes().decode("utf-8"))["summary"]["total"], 1)


class TestPq1NeverAutomatic(unittest.TestCase):
    def test_not_part_of_the_verify_suites(self):
        for name in ("verify_all.py", "checklist.py"):
            self.assertNotIn("pqc_audit", (AUDITS_DIR / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
