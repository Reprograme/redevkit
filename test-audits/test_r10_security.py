"""Round 10 (audit of the released 1.5.3): ``security_scan.py`` and ``pqc_audit.py``.

Each rule is tested on both sides: what must be found, and the correct code beside it that must stay clean. The class
names carry the item of the audit. Every secret is invented; private-key headers are joined at run time.
"""
from __future__ import annotations

import json
import random
import string
import unittest

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

security = load_audit("security_scan")
pqc = load_audit("pqc_audit")

HEADER = "-----BEGIN " + "PRIVATE KEY-----"
P = "Zq7SECRETx9"


class Base(unittest.TestCase):
    maxDiff = None

    def scan(self, files, kind="all"):
        """(exit code, findings without those about lock files and headers, report) of a project."""
        files = files if isinstance(files, dict) else dict([files])
        with TempProject() as project:
            for name, text in files.items():
                project.write(name, text)
            code, out = run_main(security, [str(project.root), "--scan-type", kind])
        report = json.loads(out)
        return code, [f for scan in report["scans"].values() for f in scan["findings"]], report

    def bad(self, kind, severity, *cases):
        for case in cases:
            with self.subTest(case):
                _, found, _ = self.scan(case, kind)
                self.assertIn(severity, [f["severity"] for f in found], found)

    def clean(self, kind, *cases):
        for case in cases:
            with self.subTest(case):
                self.assertEqual(self.scan(case, kind)[1], [])


class Rf28SqlOverSeveralLines(Base):
    def test_a_value_inside_the_chain_is_found(self):
        self.bad("patterns", "critical",
                 ("a.py", 'cur.execute(f"SELECT * FROM users "\n            f"WHERE id = {uid}")\n'),
                 ("a.py", 'cur.execute("SELECT * FROM users "\n            f"WHERE id = {uid}")\n'),
                 ("a.py", 'q = ("SELECT * FROM users "\n     "WHERE id = {}").format(uid)\n'),
                 ("a.py", 'q = ("SELECT * FROM users "\n     "WHERE name = \'%s\'" % name)\n'),
                 ("a.py", 'q = """SELECT *\nFROM users\nWHERE id = {}""".format(uid)\n'))
        self.bad("patterns", "high" if security.SQL_CONCATENATION[1] == "high" else "critical",
                 ("a.py", 'q = "SELECT * FROM users WHERE id IN (" + ",".join(ids) + ")"\n'),
                 ("a.js", 'const q = "SELECT * FROM users WHERE id = ".concat(id);\n'),
                 ("A.java", 'class A { void f() { sb.append("SELECT * FROM users WHERE id = ").append(id); } }\n'))
        self.bad("patterns", security.SQL_TEMPLATE[1],
                 ("a.js", 'const q = "SELECT * FROM users " +\n  `WHERE id = ${id}`;\n'))
        self.assertTrue(self.scan(("a.js", 'q += ` WHERE id = ${id}`;\n'), "patterns")[1])

    def test_parameters_and_prose_stay_clean(self):
        self.clean("patterns",
                   ("a.py", 'cur.execute("SELECT * FROM users "\n            "WHERE id = %s", (uid,))\n'),
                   ("a.py", 'cur.execute("SELECT * FROM users WHERE id IN (" + ",".join(["%s"] * len(ids)) + ")", ids)\n'),
                   ("a.py", 'msg = ("Select a plan from "\n       "the list, {}").format(name)\n'),
                   ("a.py", 'print("SELECT done")\nprint(f"{n} rows")\n'),
                   ("a.js", 'const q = "SELECT * FROM users " +\n  "WHERE id = $1";\ndb.query(q, [id]);\n'),
                   ("A.java", 'class A { void f() { sb.append("SELECT * FROM users").append(" WHERE id = ?"); } }\n'))


class Rf29ShellCommands(Base):
    def test_a_command_line_with_a_variable(self):
        self.bad("patterns", "high",
                 ("a.php", '<?php system($_GET["cmd"]);\n'), ("a.php", '<?php $o = shell_exec("ls " . $dir);\n'),
                 ("a.php", '<?php passthru("ls $dir");\n'), ("a.php", '<?php $h = popen("tar cf $name", "r");\n'),
                 ("a.php", '<?php $p = proc_open("ls $dir", $spec, $pipes);\n'), ("a.php", "<?php $o = `ls $dir`;\n"),
                 ("a.rb", 'system("ls #{dir}")\n'), ("a.rb", "out = `ls #{dir}`\n"),
                 ("a.go", 'package main\nfunc f(x string) { exec.Command("sh", "-c", x).Run() }\n'),
                 ("A.java", 'class A { void f(String x) { Runtime.getRuntime().exec("ls " + x); } }\n'),
                 ("a.py", 'import asyncio\nasync def f(d):\n    await asyncio.create_subprocess_shell(f"ls {d}")\n'))

    def test_constant_escaped_and_other_calls_stay_clean(self):
        self.clean("patterns",
                   ("a.php", '<?php system("ls -la");\n'), ("a.php", '<?php system("ls " . escapeshellarg($dir));\n'),
                   ("a.php", '<?php $this->system($x); Kernel::system($x);\nfunction system2($x) {}\n'), ("a.php", "<?php $o = `ls`;\n"),
                   ("a.rb", 'system("ls")\nsystem("ls", dir)\n'), ("a.rb", 'system("ls #{dir.shellescape}")\n'),
                   ("a.rb", 'system("ls #{Shellwords.escape(dir)}")\n'),
                   ("a.go", 'package main\nfunc f(x string) { exec.Command("git", "log", x).Run() }\n'),
                   ("a.go", 'package main\nfunc f() { exec.Command("sh", "-c", "ls").Run() }\n'),
                   ("A.java", 'class A { void f() { Runtime.getRuntime().exec("ls"); } }\n'),
                   ("a.py", 'import asyncio\nasync def f():\n    await asyncio.create_subprocess_shell("ls")\n'))


class Rf30PrivateKeyFiles(Base):
    def test_a_versioned_key_is_critical(self):
        for name in ("server.key", "certs/server.pem", "id_rsa", "id_ed25519", "id_rsa_old", "id_ecdsa.bak"):
            with self.subTest(name):
                code, found, _ = self.scan({name: HEADER + "\nMIIabc\n", "a.js": "x()\n"})
                self.assertEqual((code, [(f["type"], f["severity"]) for f in found if f.get("type") == "Private Key"]), (1, [("Private Key", "critical")]))

    def test_utf16_and_large_files(self):
        with TempProject() as project:
            (project.root / "a.key").write_bytes(b"\xff\xfe" + (HEADER + "\nx\n").encode("utf-16-le"))
            (project.root / "slides.key").write_bytes(b"PK\x03\x04" + b"\x00" * 300_000)
            self.assertEqual([f["file"] for f in security.scan_secrets(str(project.root))["findings"]], ["a.key"])

    def test_public_material_stays_clean(self):
        self.clean("secrets", ("server.pem", "-----BEGIN CERTIFICATE-----\nMIIabc\n-----END CERTIFICATE-----\n"),
                   ("public.pem", "-----BEGIN PUBLIC KEY-----\nMIIabc\n"), ("id_rsa.pub", "ssh-rsa AAAA me\n"),
                   ("id_rsa_notes", "remember to rotate password=Zq7SECRETx9\n"))

    def test_audit_ignore_is_the_way_out(self):
        self.clean("secrets", {"test/server.key": HEADER + "\nx\n", ".redevkit/audit-ignore": "test/server.key\n"})


class Rf31InnerHtml(Base):
    TAG = '<script type="application/ld+json" dangerouslySetInnerHTML={{ __html: %s }} />;\n'

    def test_escaped_json_and_constants_stay_clean(self):
        self.clean("patterns", ("a.tsx", "const a = " + self.TAG % "JSON.stringify(jsonLd).replace(/</g, '\\\\u003c')"),
                   ("a.tsx", "const a = " + self.TAG % '"<b>fixed</b>"'))

    def test_json_alone_is_a_warning_and_the_rest_fails(self):
        for value, severity in (("JSON.stringify(jsonLd)", "medium"), ("html", "high"), ("`<b>${x}</b>`", "high"),
                                ("JSON.stringify(a) + b", "high"), ("JSON.stringify(a).replace(/</g, '<')", "high"), ("'DOMPurify.sanitize(html)'", "high")):
            with self.subTest(value):
                self.assertEqual([f["severity"] for f in self.scan(("a.tsx", "const a = " + self.TAG % value), "patterns")[1]], [severity])


class Rf32DebugMode(Base):
    def test_development_files_do_not_fail(self):
        for name, text in ((".env.example", "DEBUG=true\n"), (".env.development", "DEBUG=true\n"), ("config/dev.json", '{"debug": true}\n')):
            with self.subTest(name):
                code, found, _ = self.scan((name, text), "config")
                self.assertEqual((code, [f["severity"] for f in found if f["issue"] == "Debug mode enabled"]), (0, ["low"]))
        self.assertEqual(self.scan(("Cargo.toml", "[profile.release]\ndebug = true\n"), "config")[:2], (0, []))

    def test_production_still_fails(self):
        for name in (".env", ".env.production"):
            with self.subTest(name):
                self.assertEqual(self.scan((name, "DEBUG=true\n"), "config")[0], 1)


class Rf33NodeExec(Base):
    IMPORT = 'const { exec } = require("child_process");\n'

    def test_constant_and_variable(self):
        self.clean("patterns", ("a.js", self.IMPORT + 'exec("git rev-parse HEAD", cb);\n'))
        for call in ('exec("ls " + d, cb);\n', "exec(`ls ${d}`, cb);\n", "exec(d, cb);\n"):
            with self.subTest(call):
                self.assertEqual(self.scan(("a.js", self.IMPORT + call), "patterns")[0], 1)


class Rf34NamesWithASuffix(Base):
    def test_environment_and_number(self):
        self.bad("secrets", "high", *((".env", f"{name}=Xk29vLmQ7r\n") for name in
                                      ("DB_PASSWORD_PROD", "API_KEY_PROD", "JWT_SECRET_V2", "PASSWORD1", "DB_PASSWORD_STAGING")),
                 ("a.js", 'const passwordProd = "Xk29vLmQ7r";\n'))

    def test_labels_and_versions_stay_clean(self):
        self.clean("secrets", ("a.js", 'const l = { password1: "Password", password2: "Confirm password" };\n'),
                   (".env", "DB_PASSWORD_PROD=${DB_PASSWORD}\nTOKEN_V2=\n"), ("a.js", 'const tokenV2 = "auth-token-v2";\n'))


class Rf35DjangoKeys(Base):
    def test_a_generated_key_is_never_taken_for_a_template(self):
        self.bad("secrets", "high", ("settings.py", 'SECRET_KEY = "k2$(x9@q!7m^z&p4v#c1"\n'))
        source = random.Random(20261225)
        alphabet = string.ascii_lowercase + string.digits + "!@#$%^&*(-_=+)"
        with TempProject() as project:
            for n in range(400):
                project.write(f"s{n}.py", 'SECRET_KEY = "%s"\n' % "".join(source.choice(alphabet) for _ in range(50)))
            missed = 400 - len({f["file"] for f in security.scan_secrets(str(project.root))["findings"]})
        self.assertLessEqual(missed, 4)  # 5% in 1.5.3

    def test_templates_stay_clean(self):
        self.clean("secrets", ("a.py", 'password = "%s"\n'), ("a.js", 'const u = "&token=" + x;\n'), ("a.sh", 'DB_PASSWORD="$(cat /run/secrets/db)"\n'),
                   ("a.yml", "password: $(DB_PASSWORD)\n"))


class Rf36PasswordsInTheSnippet(Base):
    def test_masked(self):
        for text in ("$q = \"INSERT INTO users (user, pass) VALUES ('$n', '%s')\";", "$q = \"INSERT INTO users (user, pass, x) VALUES ('$n', '%s', '$x')\";",
                     "$q = \"ALTER ROLE app PASSWORD '%s' VALID UNTIL '$d'\"; $r = \"SELECT 1 FROM t WHERE id = $id\";",
                     "$q = \"SELECT * FROM t WHERE credential = '%s' AND id = $id\";",
                     "$q = \"SELECT pgp_sym_decrypt(v, '%s') FROM t WHERE id = $id\";",
                     "$q = \"SELECT * FROM dblink('host=h password=%s', 'x') WHERE id = $id\";"):
            with self.subTest(text):
                found = self.scan(("a.php", "<?php " + text % P + "\n"), "patterns")[1]
                self.assertTrue(found)
                self.assertNotIn(P, json.dumps(found))

    def test_the_rest_of_the_sql_is_shown(self):
        snippet = self.scan(("a.php", "<?php $q = \"SELECT name FROM users WHERE id = '$id'\";\n"), "patterns")[1][0]["snippet"]
        self.assertIn("SELECT name FROM users WHERE id = '$id'", snippet)


class Rf38CorsInTheApplication(Base):
    def test_any_origin_with_credentials(self):
        self.bad("patterns", "high", ("a.js", "app.use(cors({ origin: true, credentials: true }));\n"),
                 ("a.js", "app.use(cors({\n  credentials: true,\n  origin: true,\n}));\n"),
                 ("a.py", 'app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)\n'),
                 ("a.py", 'CORS(app, origins="*", supports_credentials=True)\n'))

    def test_a_list_or_no_credentials_stay_clean(self):
        self.clean("patterns", ("a.js", 'app.use(cors({ origin: ["https://a.com"], credentials: true }));\n'), ("a.js", "app.use(cors({ origin: true }));\n"),
                   ("a.js", 'app.use(cors({ origin: "*" }));\n'), ("a.py", 'app.add_middleware(CORSMiddleware, allow_origins=["*"])\n'),
                   ("a.py", 'app.add_middleware(CORSMiddleware, allow_origins=["https://a.com"], allow_credentials=True)\n'))


class Rf39ExampleDatabaseUrl(Base):
    def test_a_word_in_an_example_file_is_a_warning(self):
        for rel, password, expected in ((".env.example", "password", "medium"), ("config.sample.json", "postgres", "medium"), (".env.example", "S3nha2026", "critical"),
                                        (".env", "password", "critical"), ("a.js", "password", "critical")):
            with self.subTest(rel, password=password):
                url = f"postgresql://user:{password}@localhost:5432/db"
                text = f"DATABASE_URL={url}\n" if rel.startswith(".env") else f'{{"url": "{url}"}}\n' if rel.endswith("json") else f'const u = "{url}";\n'
                self.assertEqual([f["severity"] for f in self.scan((rel, text), "secrets")[1]], [expected])


class Rf40SecretsOfOtherLanguages(Base):
    def test_a_literal_is_found(self):
        self.bad("secrets", "high", ("a.kt", f'val password = "{P}"\n'), ("a.kt", f'const val API_KEY: String = "{P}"\n'), ("a.swift", f'let apiKey: String = "{P}"\n'),
                 ("a.dart", f"const String password = '{P}';\n"), ("A.cs", f'private const string Password = "{P}";\n'), ("A.cs", f'var password = @"{P}";\n'),
                 ("a.rs", f'const PASSWORD: &str = "{P}";\n'), ("a.rs", f"static API_KEY: &'static str = \"{P}\";\n"))

    def test_labels_and_reads_stay_clean(self):
        self.clean("secrets", ("a.kt", 'val token = prefs.getString("token", null)\nval password: String? = null\n'), ("a.swift", 'let password = "Password"\nvar token: String { get }\n'),
                   ("a.dart", "final token = await storage.read(key: 'token');\n"), ("A.cs", 'public string Password { get; set; }\nvar token = config["Token"];\n'),
                   ("a.rs", 'let password = env::var("DB_PASSWORD")?;\n'))

    def test_the_result_says_that_only_secrets_were_searched(self):
        code, _, report = self.scan(("Main.kt", "fun main() {}\n"))
        self.assertEqual(code, 0)
        self.assertIn("no rule for dangerous code reads .kt files: only their secrets were searched", report["summary"]["skipped"])
        self.assertNotIn("only their secrets", json.dumps(self.scan({"Main.kt": "fun main() {}\n", "a.py": "x = 1\n"})[2]))
        code, _, report = self.scan(("Main.kt", "fun main() {}\n"), "patterns")
        self.assertEqual((code, report["summary"]["overall_status"][:9]), (3, "SKIPPED ("))


class Rf41AcceptedPattern(Base):
    SQL = 'cur.execute(f"SELECT * FROM {TABLE} WHERE id = %s", (i,))'

    def test_a_reason_in_a_comment_accepts_and_the_finding_stays(self):
        for rel, text in (("a.py", self.SQL + "  # redevkit: allow-pattern (TABLE is a constant of this file)\n"),
                          ("a.js", "eval(x); // redevkit: allow-pattern (sandboxed worker)\n"),
                          ("a.tsx", "const a = <p dangerouslySetInnerHTML={{ __html: html }} /* redevkit: allow-pattern (sanitized on the server) */ />;\n")):
            with self.subTest(rel):
                code, found, _ = self.scan((rel, text), "patterns")
                self.assertEqual((code, [f["severity"] for f in found]), (0, ["low"]))
                self.assertTrue(found[0]["accepted"])
                self.assertIn(found[0]["severity_before"], ("high", "critical"))

    def test_no_reason_no_comment_or_another_line_changes_nothing(self):
        for text in (self.SQL + "  # redevkit: allow-pattern\n", self.SQL + "  # redevkit: allow-pattern ()\n", self.SQL + "  # redevkit: allow-pattern (--)\n",
                     "# redevkit: allow-pattern (reviewed)\n" + self.SQL + "\n", self.SQL + "  # redevkit: allow-secret\n",
                     self.SQL + '; log("redevkit: allow-pattern (reviewed)")\n'):
            with self.subTest(text):
                self.assertEqual(self.scan(("a.py", text), "patterns")[0], 1)

    def test_it_never_covers_a_secret(self):
        self.assertEqual(self.scan(("a.js", f'const password = "{P}"; // redevkit: allow-pattern (local default)\n'), "secrets")[0], 1)

    def test_the_markers_are_documented(self):
        for path in (AUDITS_DIR / "README.md", AUDITS_DIR.parent / "commands/redevkit-verify/references/execution.md"):
            self.assertIn("redevkit: allow-pattern", path.read_text("utf-8"))


class Rf43TerraformDefault(Base):
    def test_default_of_a_secret_variable(self):
        self.bad("secrets", "high", ("a.tf", 'variable "db_password" {\n  type    = string\n  default = "%s"\n}\n' % P))
        self.clean("secrets", ("a.tf", 'variable "db_password" {\n  type = string\n}\n'), ("a.tf", 'variable "db_password" {\n  default = ""\n}\n'),
                   ("a.tf", 'variable "token_name" {\n  default = "%s"\n}\n' % P))


class PqcBase(unittest.TestCase):
    def rules(self, rel, text):
        with TempProject() as project:
            project.write(rel, text)
            return {(f["rule"], f["severity"]) for f in pqc.scan(str(project.root), "commercial")["findings"]}

    def each(self, rule, *cases):
        for rel, text in cases:
            with self.subTest(text, file=rel):
                self.assertIn((rule, "critical"), self.rules(rel, text))

    def none(self, rule, *cases):
        for rel, text in cases:
            with self.subTest(text, file=rel):
                self.assertNotIn(rule, {name for name, _ in self.rules(rel, text)})


class Rf37OldAlgorithms(PqcBase):
    JAVA = 'KeyPairGenerator kpg = KeyPairGenerator.getInstance("RSA");\nkpg.initialize(%d);\n'

    def test_rsa_1024(self):
        self.each("PQ101", ("A.java", self.JAVA % 1024), ("a.php", '<?php openssl_pkey_new(["private_key_bits" => 1024]);\n'),
                  ("openssl.cnf", "[req]\ndefault_bits = 1024\n"), ("cert.yaml", "spec:\n  privateKey:\n    algorithm: RSA\n    size: 1024\n"),
                  ("a.phtml", '<?php openssl_pkey_new(["private_key_bits" => 1024]);\n'))
        self.none("PQ101", ("A.java", self.JAVA % 4096), ("cert.yaml", "spec:\n  privateKey:\n    algorithm: RSA\n    size: 4096\n"),
                  ("A.java", self.JAVA % 4096 + 'KeyGenerator k = KeyGenerator.getInstance("HmacSHA1");\nk.initialize(512);\n'))

    def test_des(self):
        self.each("PQ112", ("A.java", 'Cipher c = Cipher.getInstance("DES");\n'), ("A.cs", "var d = DES.Create();\n"), ("a.php", "<?php mcrypt_encrypt(MCRYPT_DES, $k, $d);\n"),
                  ("a.sh", "openssl genrsa -des3 -out k.pem 2048\n"))
        self.none("PQ112", ("a.sh", "openssl enc -aes-256-cbc -d -in a\n"), ("A.cs", "var d = Aes.Create();\n"))

    def test_tls_1_0(self):
        self.each("PQ201", ("a.tf", 'min_tls_version = "TLS1_0"\n'), ("b.tf", 'ssl_policy = "ELBSecurityPolicy-TLS-1-0-2015-04"\n'), ("Caddyfile", "tls {\n  protocols tls1.0 tls1.2\n}\n"),
                  ("a.go", "package main\nvar c = tls.Config{MinVersion: tls.VersionSSL30}\n"), ("api.Dockerfile", "ENV V=TLSv1.0\nRUN curl --tlsv1.0 https://x\n"))
        self.none("PQ201", ("a.tf", 'min_tls_version = "TLS1_2"\n'), ("b.tf", 'ssl_policy = "ELBSecurityPolicy-TLS13-1-2-2021-06"\n'))


class Rf42Rf44(PqcBase):
    def test_groups_is_a_common_name(self):
        self.none("PQ203", ("a.py", "groups = [1]\n"), ("a.py", "    Groups = make()\n"))
        self.assertIn("PQ203", {name for name, _ in self.rules("openssl.cnf", "[tls]\nGroups = X25519:P-256\n")})

    def test_sizes_of_other_libraries(self):
        self.each("PQ101", ("a.js", "const k = new NodeRSA({b: 1024});\n"), ("a.py", "k.generate_key(crypto.TYPE_RSA, 1024)\n"),
                  ("a.rs", "let k = RsaPrivateKey::new(&mut rng, 1024)?;\n"))
        self.none("PQ101", ("a.js", "const k = new NodeRSA({b: 3072});\n"), ("a.js", "x = { rsa: 512 };\n"))

    def test_what_is_switched_off(self):
        self.none("PQ201", ("A.java", 'f.setExcludeProtocols("TLSv1", "TLSv1.1");\n'), ("a.json", '{"excludeProtocols": ["TLSv1", "TLSv1.1"]}\n'))
        self.each("PQ201", ("A.java", 'f.setIncludeProtocols("TLSv1");\n'))

    def test_the_password_of_a_key_option_is_masked(self):
        with TempProject() as project:
            project.write("a.sh", "tool RSA --key %s 1024\n" % P)
            self.assertNotIn(P, json.dumps(pqc.scan(str(project.root), "commercial")["findings"]))


if __name__ == "__main__":
    unittest.main()
