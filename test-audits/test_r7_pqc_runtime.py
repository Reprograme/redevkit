"""Review 7, slice pqc-runtime: regression tests for the verified findings.

pqc_audit (AUI-11, AUI-12, AUI-13, AUI-19, AUI-22, AUI-23, AUI-24, AUI-43),
lighthouse_audit (AUI-32, AUI-40) and playwright_runner (the ``networkidle`` note).
"""
from __future__ import annotations

import json
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

pqc = load_audit("pqc_audit")
lighthouse = load_audit("lighthouse_audit")
playwright = load_audit("playwright_runner")


def rules_of(line: str, name: str = "deploy/site.conf", profile: str = "commercial"):
    """Rule IDs reported for a one-file project."""
    with TempProject() as p:
        p.write(name, line + "\n")
        return {f["rule"] for f in pqc.scan(str(p.root), profile)["findings"]}


def libraries_of(name: str, content: str):
    with TempProject() as p:
        p.write(name, content)
        return {item["library"] for item in pqc.scan(str(p.root))["crypto_libraries"]}


class Cases(unittest.TestCase):
    def check(self, cases, present=(), absent=(), profile="commercial"):
        for name, line in cases:
            with self.subTest(line=line, profile=profile):
                found = rules_of(line, name, profile)
                self.assertLessEqual(set(present), found)
                self.assertFalse(set(absent) & found, found)


class TestAui11RsaSizes(Cases):
    def test_the_size_of_a_hash_is_not_a_key_size(self):
        self.check((
            ("a.js", '{ name: "RSA-PSS", modulusLength: 4096, hash: "SHA-512" }'),
            ("a.js", 'const alg = "RSA-OAEP-512";'),
            ("a.js", 'const a = { kty: "RSA", hash: "SHA3-512", other: "SHA 512" };'),
            ("sshd_config", "HostKeyAlgorithms rsa-sha2-512,rsa-sha2-256"),
        ), absent={"PQ101"})

    def test_weak_keys_are_still_critical(self):
        self.check((
            ("a.js", '{ name: "RSA-PSS", modulusLength: 1024, hash: "SHA-512" }'),
            ("a.py", "key = RSA.generate(1024)"),
            ("a.py", "key = RSA.generate(512)"),
            ("a.js", 'const spec = "RSA-1024";'),
            ("a.tf", 'key_algorithm = "RSA_1024"'),
            ("a.sh", "openssl req -newkey rsa:1024 -sha512 -out c"),
            ("a.sh", "openssl genrsa -out k 1024"),
            ("a.cs", "var rsa = new RSACryptoServiceProvider(1024);"),
        ), present={"PQ101"})
        self.check((("a.tf", 'key_algorithm = "RSA_2048"'), ("a.sh", "openssl genrsa -out k 2048")), present={"PQ102"})


class TestAui12SwitchedOff(Cases):
    OFF = {"PQ101", "PQ104", "PQ108", "PQ111", "PQ112", "PQ201"}

    def test_what_a_configuration_switches_off_is_no_finding(self):
        self.check((
            ("site.conf", "SSLProtocol all -SSLv3 -TLSv1 -TLSv1.1"),
            ("site.conf", "sslprotocol ALL -sslv3 -tlsv1 -tlsv1.1"),
            ("site.conf", "SSLProtocol all \\\n  -SSLv3 -TLSv1 \\\n  -TLSv1.1"),
            ("site.conf", "SSLProtocol -all +TLSv1.2 +TLSv1.3"),
            ("a.py", "ctx.options |= ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1"),
            ("a.js", "const o = { secureOptions: constants.SSL_OP_NO_TLSv1 };"),
            ("site.conf", "ssl_ciphers HIGH:!aNULL:!MD5:!3DES:!RC4;"),
            ("site.conf", "ssl_ciphers 'ECDHE+AESGCM:!RC4';"),
            ("site.conf", 'SSLCipherSuite "EECDH+AESGCM !aNULL !3DES !MD5"'),
            ("site.conf", "ssl_ciphers DEFAULT:-RC4-SHA:-3DES;"),
            ("site.conf", 'SSLCipherSuite "HIGH -RC4 -MD5"'),
            ("a.js", "const list = ['HIGH', '!MD5', '!RC4'].join(':');"),
            ("a.sh", "postconf -e 'smtpd_tls_protocols = !SSLv2, !SSLv3, !TLSv1, !TLSv1.1'"),
            ("a.sh", "postconf -e 'smtpd_tls_exclude_ciphers = MD5, DES, RC4'"),
            ("sshd_config", "Ciphers -3des-cbc,arcfour,blowfish-cbc"),
            ("sshd_config", "MACs -hmac-sha1,hmac-md5"),
            ("sshd_config", "KexAlgorithms -diffie-hellman-group1-sha1,diffie-hellman-group14-sha1"),
        ), absent=self.OFF)

    def test_jdk_disabled_algorithms_in_every_form(self):
        value = "SSLv3, TLSv1, TLSv1.1, RC4, DES, MD5withRSA, 3DES_EDE_CBC"
        self.check((
            ("a.properties", f"jdk.tls.disabledAlgorithms={value}"),
            ("a.properties", "jdk.tls.disabledAlgorithms=SSLv3, RC4, \\\n    MD5withRSA, RSA keySize < 1024, \\\n    3DES_EDE_CBC, DSA"),
            ("a.properties", "jdk.certpath.disabledAlgorithms=MD2, MD5, SHA1 jdkCA & usage TLSServer, RSA keySize < 1024"),
            ("A.java", f'Security.setProperty("jdk.tls.disabledAlgorithms", "{value}");'),
            ("A.java", 'Security.setProperty("jdk.tls.disabledAlgorithms",\n  "SSLv3, TLSv1, " +\n  "RC4, 3DES");'),
            ("a.yaml", f'jdk.tls.disabledAlgorithms: "{value}"'),
            ("a.xml", f'<property name="jdk.tls.disabledAlgorithms" value="{value}"/>'),
            ("a.sh", 'JAVA_OPTS="-Djdk.tls.disabledAlgorithms=SSLv3,TLSv1,RC4"'),
        ), absent=self.OFF)

    def test_what_stays_on_is_still_critical(self):
        self.check((
            ("site.conf", "SSLProtocol all -SSLv3"),  # the Apache default keeps TLS 1.0 and 1.1
            ("site.conf", "SSLProtocol all"),
            ("site.conf", "sslprotocol ALL -SSLv3"),
            ("site.conf", "SSLProtocol all -SSLv3 -TLSv1"),
            ("site.conf", "SSLProtocol all -SSLv3 -TLSv1.1"),
            ("site.conf", "SSLProxyProtocol +all -SSLv3"),
            ("site.conf", "SSLProtocol -all +TLSv1 +TLSv1.2"),
            ("site.conf", "ssl_protocols TLSv1 TLSv1.2;"),
            ("a.yaml", "protocols:\n  - TLSv1\n  - TLSv1.2"),
            ("a.py", "ctx = ssl.SSLContext(ssl.PROTOCOL_TLSv1)"),
            ("a.go", "cfg.MinVersion = tls.VersionTLS10"),
            ("a.py", "ctx.options &= ~ssl.OP_NO_TLSv1"),  # clears the flag: TLS 1.0 is on again
            ("a.yaml", "policy: legacy-TLSv1"),
            ("A.java", 'Security.setProperty(p, Security.getProperty("jdk.tls.disabledAlgorithms").replace("TLSv1, ", ""));'),
            ("a.sh", "sed -i '/^jdk.tls.disabledAlgorithms=/s/TLSv1, //' java.security"),
            ("a.sh", 'JAVA_OPTS="-Djdk.tls.disabledAlgorithms=SSLv3 -Dhttps.protocols=TLSv1"'),
        ), present={"PQ201"})

    def test_a_hyphen_inside_a_name_or_an_option_hides_nothing(self):
        self.check((
            ("site.conf", "ssl_ciphers ECDHE-RSA-RC4-SHA:HIGH;"),
            ("site.conf", "ssl_ciphers HIGH:!aNULL:RC4-SHA;"),
            ("a.sh", "openssl enc -aes-256-cbc -des-ede3-cbc -in f"),
            ("a.sh", 'LIST="${CIPHERS:-RC4:HIGH}"'),
            ("sshd_config", "Ciphers +3des-cbc,aes256-ctr"),
        ), present={"PQ112"})
        self.check((
            ("sshd_config", "MACs hmac-sha1,hmac-md5"),
            ("a.sh", "openssl dgst -sha1 -sign k f"),
            ("a.py", 'subprocess.run(["openssl", "dgst", "-sha1", "-sign", "k", "f"])'),
            ("a.sh", "HASH=${ALG:-sha1}"),
            ("a.js", "if (!md5(body)) throw new Error('x');"),
            ("sshd_config", "HostKeyAlgorithms +ssh-rsa"),
        ), present={"PQ111"})

    def test_fail_on_critical_can_be_turned_on_after_the_fix(self):
        with TempProject() as p:
            p.write("site.conf", "SSLProtocol all -SSLv3 -TLSv1 -TLSv1.1\nSSLCipherSuite HIGH:!RC4:!3DES:!MD5\n")
            self.assertEqual(run_main(pqc, [str(p.root), "--fail-on", "critical"])[0], 0)
            p.write("site.conf", "SSLProtocol all -SSLv3\n")
            self.assertEqual(run_main(pqc, [str(p.root), "--fail-on", "critical"])[0], 1)


class TestAui13Inventory(Cases):
    LINES = (
        ("a.py", "key = ec.generate_private_key(ec.SECP384R1())"),
        ("a.js", 'const e = createECDH("secp384r1");'),
        ("a.js", '{ namedCurve: "secp521r1" }'),
        ("a.js", '{ name: "ECDSA", namedCurve: "P-384" }'),
        ("A.java", 'Signature.getInstance("SHA384withECDSA");'),
        ("A.java", 'KeyPairGenerator.getInstance("EC");'),
        ("a.cs", "var r = new RSACryptoServiceProvider(4096);"),
        ("a.cs", "var r = RSA.Create(4096);"),
        ("a.cs", "var e = ECDsa.Create();"),
        ("a.sh", "openssl genrsa -out k 4096"),
        ("a.sh", "ssh-keygen -t rsa -b 4096 -f k"),
        ("a.js", '{ name: "RSA-OAEP", modulusLength: 3072 }'),
    )

    def test_classical_keys_of_an_accepted_size_are_inventory(self):
        for profile, severity in (("commercial", "info"), ("cnsa2", "low")):
            for name, line in self.LINES:
                with self.subTest(line=line, profile=profile), TempProject() as p:
                    p.write(name, line + "\n")
                    report = pqc.scan(str(p.root), profile)
                    self.assertEqual([(f["rule"], f["severity"], f["kind"]) for f in report["findings"]],
                                     [("PQ116", severity, "lead")])
                    self.assertFalse(pqc.should_fail(report, "critical"))

    def test_no_second_finding_and_no_noise(self):
        self.assertEqual(rules_of('{ name: "ECDSA", namedCurve: "P-256" }', "a.js"), {"PQ106"})
        self.assertEqual(rules_of("HostKeyAlgorithms ecdsa-sha2-nistp256", "sshd_config"), {"PQ106"})
        self.assertNotIn("PQ116", rules_of("ssl_ecdh_curve SecP384r1MLKEM1024:secp384r1;", profile="cnsa2"))
        self.assertEqual(rules_of('const sku = "AP3844"; const verse = "record";', "a.js"), set())


class TestAui19RegexLiterals(Cases):
    """The comment stripping is security_scan.code_views; this checks that the inventory benefits."""

    def test_a_regex_literal_neither_hides_code_nor_keeps_comments(self):
        self.check((("a.js", 'u.replace(/https?:\\/\\//, ""); const p = "TLSv1";'),), present={"PQ201"})
        self.check((("a.js", 's.replace(/`/g, ""); // TLSv1'),), absent={"PQ201"})


class TestAui22Cnsa2(Cases):
    BELOW = (
        ("a.js", 'createHash("sha256")', "PQ118", "low"),
        ("A.java", 'Signature.getInstance("SHA256withRSA");', "PQ118", "low"),
        ("a.js", 'createCipheriv("aes-192-gcm", k, iv)', "PQ113", "low"),
        ("a.c", "EVP_aes_128_gcm();", "PQ113", "low"),
        ("a.js", 'const a = "ML-DSA-44";', "PQ117", "medium"),
        ("a.js", 'const a = "ML-DSA-65";', "PQ117", "medium"),
        ("a.js", 'import { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";', "PQ117", "medium"),
        ("a.js", 'const a = "ML-KEM-512";', "PQ117", "medium"),
        ("a.js", 'const a = "SLH-DSA-SHA2-256s";', "PQ117", "medium"),
        ("a.js", "ml_kem768.keygen();", "PQ204", "medium"),
    )

    def test_parameters_below_the_profile_are_reported_only_there(self):
        for name, line, rule, severity in self.BELOW:
            with self.subTest(line=line), TempProject() as p:
                p.write(name, line + "\n")
                strict = {f["rule"]: f["severity"] for f in pqc.scan(str(p.root), "cnsa2")["findings"]}
                self.assertEqual(strict.get(rule), severity)
                self.assertNotIn(rule, {f["rule"] for f in pqc.scan(str(p.root), "commercial")["findings"]})

    def test_what_the_profile_accepts_is_silent(self):
        self.check((
            ("a.js", 'const a = "ML-KEM-1024"; const b = "ML-DSA-87";'),
            ("a.js", 'createHash("sha384"); createHash("sha512");'),
            ("a.js", 'createCipheriv("aes-256-gcm", k, iv)'),
            ("a.js", 'const a = "LMS_SHA256_M24_H20"; const b = "LMS SHA-256/192";'),
            ("a.js", 'createHmac("sha256", key)'),
            ("A.java", 'Mac.getInstance("HmacSHA256");'),
            ("a.yaml", "image: node@sha256:" + "a1" * 32),
        ), absent={"PQ113", "PQ117", "PQ118", "PQ204"}, profile="cnsa2")


class TestAui23Libraries(unittest.TestCase):
    def test_jvm_php_and_dotnet_packages_are_found(self):
        artifact = "<dependency><artifactId>{}</artifactId></dependency>"
        pom = "".join(map(artifact.format, ("bcprov-jdk18on", "bcpkix-jdk18on", "jjwt-api", "nimbus-jose-jwt")))
        self.assertEqual(libraries_of("pom.xml", f"<project>{pom}</project>"),
                         {"bcprov", "bcpkix", "jjwt", "nimbus-jose-jwt"})
        self.assertEqual(libraries_of("build.gradle", "dependencies {\n  implementation 'org.bouncycastle:bcprov-jdk18on:1.80'\n}\n"),
                         {"bcprov"})
        self.assertEqual(libraries_of("composer.json", '{"require": {"phpseclib/phpseclib": "^3", "firebase/php-jwt": "^6"}}'),
                         {"phpseclib/phpseclib", "firebase/php-jwt"})
        project = ('<Project><ItemGroup><PackageReference Include="BouncyCastle.Cryptography" Version="2.5.0" />\n'
                   '<!-- <PackageReference Include="System.IdentityModel.Tokens.Jwt" /> --></ItemGroup></Project>')
        self.assertEqual(libraries_of("App/App.csproj", project), {"BouncyCastle.Cryptography"})
        central = '<Project><PackageVersion Include="System.IdentityModel.Tokens.Jwt" Version="8.0.0" /></Project>'
        self.assertEqual(libraries_of("Directory.Packages.props", central), {"System.IdentityModel.Tokens.Jwt"})

    def test_a_dotnet_project_alone_is_scanned(self):
        with TempProject() as p:
            p.write("App.csproj", "<Project></Project>")
            self.assertEqual(run_main(pqc, [str(p.root)])[0], 0)

    def test_prose_and_authors_are_not_libraries(self):
        prose = 'name = "x"\nauthors = [{name = "Jose Silva"}]\ndescription = "a ring buffer"\n'
        self.assertEqual(libraries_of("pyproject.toml", f"[project]\n{prose}dependencies = []\n[tool.x]\nkeys = ['rsa']\n"), set())
        self.assertEqual(libraries_of("Cargo.toml", '[package]\nauthors = ["Jose"]\ndescription = "a ring buffer"\n'), set())
        self.assertEqual(libraries_of("setup.cfg", "[metadata]\nauthor = Jose Silva\ndescription = a ring buffer\n"), set())
        self.assertEqual(libraries_of("setup.py", 'setup(name="ring", author="Jose", description="rsa")\n'), set())
        self.assertEqual(libraries_of("pom.xml", "<project><developer><name>Jose</name></developer>"
                                                 "<description>a ring buffer</description></project>"), set())
        self.assertEqual(libraries_of("build.gradle", "description = 'a ring buffer by jose'\n"), set())

    def test_every_dependency_table_is_read(self):
        cases = (
            ("pyproject.toml", '[project]\ndescription = """\nopen [ bracket\n"""\ndependencies = [\n  "requests[socks]",\n  "PyJWT[crypto]>=2",  # rsa was here\n]\n', {"pyjwt"}),
            ("pyproject.toml", '[project.optional-dependencies]\nssh = ["paramiko"]\n', {"paramiko"}),
            ("pyproject.toml", '[dependency-groups]\ndev = ["pynacl"]\n', {"pynacl"}),
            ("pyproject.toml", '[tool.poetry.group.dev.dependencies]\necdsa = "^0.19"\n[tool.black]\nx = "rsa"\n', {"ecdsa"}),
            ("Cargo.toml", '[dependencies]\nring = "0.17"\n[features]\nrustls = []\n', {"ring"}),
            ("Cargo.toml", '[target.\'cfg(unix)\'.dependencies]\np256 = { version = "0.13" }\n', {"p256"}),
            ("Cargo.toml", '[dependencies.ed25519-dalek]\nversion = "2"\n', {"ed25519-dalek"}),
            ("setup.cfg", "[options]\ninstall_requires =\n    rsa>=4\n", {"rsa"}),
            ("setup.py", 'REQUIRES = ["cryptography>=42", "rsa"]\nsetup(install_requires=REQUIRES)\n', {"cryptography", "rsa"}),
        )
        for name, content, expected in cases:
            with self.subTest(content=content):
                self.assertEqual(libraries_of(name, content), expected)


class TestAui24OnlyCase(unittest.TestCase):
    def test_only_follows_the_case_rules_of_the_file_system(self):
        with TempProject() as p:
            p.write("src/a.js", "algorithm: 'RS256'\n")
            if not (p.root / "SRC").exists():
                self.assertEqual(run_main(pqc, [str(p.root), "--only", "SRC"])[0], 2)
                self.skipTest("case-sensitive file system")
            for value in ("SRC", "Src/", "SRC/A.js"):
                with self.subTest(value):
                    code, out = run_main(pqc, [str(p.root), "--only", value])
                    report = json.loads(out)
                    self.assertEqual((code, len(report["findings"])), (0, 1))
                    self.assertTrue(report["scope"][0].startswith("src"))


class TestAui43CommentsReportAndGaps(Cases):
    def test_end_of_line_and_xml_comments_are_ignored(self):
        self.check((
            ("site.conf", "ssl_protocols TLSv1.3; # antes: TLSv1"),
            ("a.yaml", "note: it's fine  # TLSv1"),
            ("a.xml", "<a><!-- TLSv1.1\n RC4 --></a>"),
            ("a.ps1", "<# TLSv1\n RC4 #>\n$x = 1"),
            ("main.tf", 'min = "TLSv1.3" // not TLSv1'),
            ("build.gradle", "def a = 1 // TLSv1\n/* RC4 */"),
        ), absent={"PQ201", "PQ112"})

    def test_a_marker_inside_a_value_is_no_comment(self):
        self.check((
            ("a.sh", "echo \"a # b\" TLSv1"),
            ("a.yaml", "url: https://x/#a TLSv1"),
            ("a.properties", "protocols=a #b TLSv1"),
        ), present={"PQ201"})

    def test_a_report_that_cannot_be_written_is_a_usage_error(self):
        with TempProject() as p:
            p.write("src/a.js", "const a = 1;\n")
            for target in (p.root / "src", p.root / "src" / "a.js" / "r.json"):
                with self.subTest(target.name):
                    code, out = run_main(pqc, [str(p.root), "--report", str(target)])
                    self.assertEqual(code, 2)
                    self.assertIn("--report cannot be written", json.loads(out)["error"])

    def test_skipped_says_why_nothing_was_read(self):
        with TempProject() as p:
            p.write("big.js", "a" * (pqc.MAX_FILE_BYTES + 1))
            code, out = run_main(pqc, [str(p.root)])
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["summary"]["status"], "SKIPPED (no file could be read: big.js: larger than 2 MB, not read)")

    def test_a_file_that_looks_binary_is_a_gap(self):
        with TempProject() as p:
            (p.root / "a.ps1").write_bytes("$p = 'TLSv1'\n".encode("utf-16"))
            p.write("b.js", "const a = 1;\n")
            self.assertEqual(pqc.scan(str(p.root))["gaps"], ["a.ps1: binary or UTF-16 content, not read"])


class TestPqcLinear(unittest.TestCase):
    def test_long_lines_are_scanned_in_linear_time(self):
        chunks = ("!abc.", ":-abc", "-a ", "disabledAlgorithms=a, ", "SSLProtocol all ", " #'x", "NO_", "RSA ", "sha256 ")
        for chunk in chunks:
            with self.subTest(chunk):
                text = chunk * (200_000 // len(chunk))
                started = time.perf_counter()
                body = pqc.without_disabled(pqc.strip_config_comments(text, Path("a.conf")))
                list(pqc.match_rules(body, "cnsa2"))
                # well under a second; the margin is for a loaded machine, and a quadratic pattern needs minutes
                self.assertLess(time.perf_counter() - started, 20)


def lighthouse_run(report=None, stderr="", returncode=1):
    """``run_lighthouse`` with a fake CLI that writes ``report`` to its --output-path."""
    def fake(command, timeout, env=None):
        if report is not None:
            path = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--output-path="))
            Path(path).write_text(json.dumps(report), encoding="utf-8")
        return mock.Mock(returncode=returncode, stdout="", stderr=stderr, timed_out=False)

    with mock.patch.object(lighthouse, "which", return_value="lighthouse"), \
            mock.patch.object(lighthouse, "run_external", side_effect=fake):
        code, out = run_main(lighthouse, ["http://localhost:9/"])
    return code, json.loads(out)


def categories(**scores):
    values = {"performance": 0.9, "accessibility": 1, "best-practices": 1, "seo": 1, **scores}
    return {key: {"score": value, "auditRefs": [{"id": "tbt"}]} for key, value in values.items()}


class TestAui32Lighthouse(unittest.TestCase):
    def test_a_page_that_does_not_load_is_an_error_with_its_cause(self):
        code, result = lighthouse_run({
            "runtimeError": {"code": "FAILED_DOCUMENT_REQUEST", "message": "net::ERR_CONNECTION_REFUSED"},
            "categories": categories(performance=None, accessibility=None, seo=None)})
        self.assertEqual((code, result["status"], result["code"]), (1, "error", "FAILED_DOCUMENT_REQUEST"))
        self.assertIn("ERR_CONNECTION_REFUSED", result["error"])
        self.assertNotIn("scores", result)

    def test_a_category_without_a_score_is_an_error_not_a_zero(self):
        audits = {"tbt": {"id": "tbt", "scoreDisplayMode": "error", "errorMessage": "NO_LCP"}}
        code, result = lighthouse_run({"categories": categories(performance=None), "audits": audits}, returncode=0)
        self.assertEqual((code, result["status"], result["passed"]), (1, "error", False))
        self.assertIsNone(result["scores"]["performance"])
        self.assertEqual(result["scores"]["seo"], 100)
        self.assertEqual(result["failed_audits"], {"performance": ["tbt: NO_LCP"]})

    def test_a_real_zero_and_a_good_run_keep_their_verdicts(self):
        code, result = lighthouse_run({"categories": categories(performance=0)}, returncode=0)
        self.assertEqual((code, result["status"], result["failed_thresholds"]), (1, "success", ["performance"]))
        code, result = lighthouse_run({"categories": categories()}, returncode=0)
        self.assertEqual((code, result["passed"]), (0, True))

    def test_no_chrome_is_skipped_and_other_failures_are_errors(self):
        for message in ("No Chrome installations found.",
                        "The CHROME_PATH environment variable must be set to a Chrome/Chromium executable no older than Chrome stable."):
            code, result = lighthouse_run(stderr=f"Runtime error encountered: {message}\n")
            self.assertEqual(code, 3, message)
            self.assertEqual(result["verdict"], "SKIPPED (Lighthouse found no installed Chrome)")
        code, result = lighthouse_run(stderr="Unable to connect to Chrome\n")
        self.assertEqual((code, result["status"]), (1, "error"))

    def test_aui40_no_inp_in_a_navigation_run(self):
        audits = {"interaction-to-next-paint": {"numericValue": 1}, "total-blocking-time": {"numericValue": 2}}
        self.assertEqual(lighthouse_run({"categories": categories(), "audits": audits}, returncode=0)[1]["metrics"], {"tbt_ms": 2.0})


class TestPlaywrightSettles(unittest.TestCase):
    def run_page(self, idle_error=None):
        page = mock.MagicMock(url="http://localhost:9/")
        page.goto.return_value = mock.Mock(status=200, headers={"content-type": "text/html"})
        page.title.return_value = "Home"
        page.evaluate.return_value = {key: 0 for key in (
            "images_without_alt", "buttons_without_name", "links_without_name", "inputs_without_label")}
        page.wait_for_load_state.side_effect = idle_error
        browser = mock.MagicMock()
        browser.new_context.return_value.new_page.return_value = page
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser):
            return page, playwright.run_test("http://localhost:9/", False, True, 30000)

    def test_a_page_that_never_goes_idle_is_still_checked(self):
        # Playwright's own class is no TimeoutError of Python, which stands in for it where the package is not installed.
        idle = type("FakePlaywrightTimeout", (Exception,), {})
        with mock.patch.object(playwright, "PlaywrightTimeout", idle):
            page, result = self.run_page(idle("Timeout 5000ms exceeded."))
        self.assertEqual(result["status"], "success", result)
        self.assertEqual(page.goto.call_args.kwargs["wait_until"], "load")
        self.assertLess(page.wait_for_load_state.call_args.kwargs["timeout"], 30000)

    def test_another_failure_is_still_an_error(self):
        self.assertEqual(self.run_page(RuntimeError("Target page has been closed"))[1]["status"], "error")


if __name__ == "__main__":
    unittest.main()
