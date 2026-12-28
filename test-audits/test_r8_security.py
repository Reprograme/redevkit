"""Audit of the 1.5.3 tree, slice AUS: regression tests for ``security_scan.py`` and ``pqc_audit.py``.

Every secret here is invented. The ones with a published prefix are joined at run time, so no file of the
repository looks like it holds one.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

security = load_audit("security_scan")
pqc = load_audit("pqc_audit")
common = load_audit("audit_common")

PASSWORD = "S3cretPass123"
HEADERS = '{"dependencies": {"express": "5.1.0"}}'


def write_all(project, files):
    for rel, content in files.items():
        path = project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))


def scan(files, *args):
    """(exit code, report) of the real command on a project with these files."""
    with TempProject() as project:
        write_all(project, files)
        code, out = run_main(security, [str(project.root), *args])
    return code, json.loads(out)


def secrets(rel, text):
    _, report = scan({rel: text}, "--scan-type", "secrets")
    return [(f["type"], f["severity"]) for f in report["scans"]["secrets"]["findings"]]


def patterns(rel, text):
    _, report = scan({rel: text}, "--scan-type", "patterns")
    return [(f["line"], f["pattern"], f["severity"]) for f in report["scans"]["code_patterns"]["findings"]]


def leads(files, profile="commercial"):
    with TempProject() as project:
        write_all(project, files)
        return pqc.scan(str(project.root), profile)


def rules(line, name="a.py"):
    return {f["rule"] for f in leads({name: line + "\n"})["findings"]}


class Base(unittest.TestCase):
    maxDiff = None

    def each(self, check, cases):
        for rel, text, expected in cases:
            with self.subTest(text[:110], file=rel):
                self.assertEqual(check(rel, text), expected)


class Aus01TrackedFileThatMatchesGitignore(Base):
    """The fix is ``PathFilter`` of ``audit_common.py`` (AUC-01); this locks its effect on the two scanners."""

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_a_tracked_file_is_read_and_an_ignored_one_is_not(self):
        with TempProject() as project:
            write_all(project, {
                ".env": "DB_PASSWORD=%s\n" % PASSWORD, "app.py": "print(1)\n",
                "server.pem": "-----BEGIN RSA " + "PRIVATE KEY-----\nabc\n",
            })
            for command in (["init", "-q"], ["add", ".env", "app.py", "server.pem"]):
                subprocess.run(["git", "-C", str(project.root), *command], check=True, capture_output=True)
            write_all(project, {".gitignore": ".env*\n*.pem\n", ".env.local": "DB_PASSWORD=%s\n" % PASSWORD})
            code, out = run_main(security, [str(project.root), "--scan-type", "secrets"])
            found = [f["file"] for f in json.loads(out)["scans"]["secrets"]["findings"]]
            keys = [f["file"] for f in pqc.scan(str(project.root))["findings"] if f["rule"] == "PQ115"]
        self.assertEqual((code, found, keys), (1, [".env", "server.pem"], ["server.pem"]))


class Aus02ConnectionStrings(Base):
    def test_a_string_that_opens_with_any_field(self):
        high = [("Password", "high")]
        driver = "Driver={ODBC Driver 18 for SQL Server};"
        self.each(secrets, [
            ("a.py", 'c = pyodbc.connect("%sServer=tcp:x.net,1433;Database=app;Uid=sa;Pwd=%s;")\n' % (driver, PASSWORD), high),
            ("a.py", 'c = pyodbc.connect(f"DRIVER={{ODBC Driver 18}};SERVER={host};UID=sa;PWD=%s")\n' % PASSWORD, high),
            ("a.js", 'const c = "Provider=MSOLEDBSQL;Data Source=db;User ID=sa;Password=%s;";\n' % PASSWORD, high),
            ("A.java", 'String c = "Persist Security Info=True;Server=db;Password=%s";\n' % PASSWORD, high),
            ("a.py", 'c = connect("sslmode=require host=db user=app password=%s")\n' % PASSWORD, high),
            ("a.go", 'package a\nvar c = "connect_timeout=5 host=db user=app password=%s"\n' % PASSWORD, high),
            ("a.py", 'c = "Application Name=x;Server=db;Pwd=%s"\n' % PASSWORD, high),
            ("a.py", 'c = "DSN=prod;PWD=%s"\n' % PASSWORD, high),
            ("a.js", 'const c = "Encrypt=yes;Server=db;Pwd=%s";\n' % PASSWORD, high),
            ("a.js", 'const c = "Password=%s;Persist Security Info=True;Server=db";\n' % PASSWORD, high),
            ("a.py", 'c = "password=%s host=db user=app"\n' % PASSWORD, high),
            # pyodbc, as its manual writes it: one literal per line
            ("a.py", 'c = connect(\n    "%s"\n    "SERVER=db;"\n    "UID=sa;"\n    "PWD=%s;"\n)\n' % (driver, PASSWORD), high),
            ("a.py", "c = connect('DRIVER={SQL Server};SERVER=' + host + ';UID=sa;PWD=%s')\n" % PASSWORD, high),
            ("a.js", "const c = 'Server=' + host + ';Pwd=%s';\n" % PASSWORD, high),
            # as before: configuration files, and the fields that were already known
            (".env", "CS=%sServer=db;Uid=sa;Pwd=%s;\n" % (driver, PASSWORD), high),
            ("appsettings.json", '{"Default": "%sServer=db;Uid=sa;Password=%s"}\n' % (driver, PASSWORD), high),
            ("a.js", 'const c = "Server=db;User Id=sa;Password=%s";\n' % PASSWORD, high),
            ("a.py", 'c = "%sServer=db;Uid=sa;Pwd=myPassword"\n' % driver, [("Password", "medium")]),
            ("a.py", 'c = "%sServer=db;Uid=sa;Pwd=supersecret"\n' % driver, [("Password", "medium")]),
        ])
        code, report = scan({"a.py": 'c = "%sServer=db;Uid=sa;Pwd=%s;"\n' % (driver, PASSWORD)})
        self.assertEqual((code, report["summary"]["overall_status"]), (1, "[!] HIGH RISK ISSUES"))

    def test_what_holds_no_literal_password(self):
        driver = "Driver={ODBC Driver 18};Server=db;"
        self.each(secrets, [(rel, text, []) for rel, text in (
            ("a.py", 'c = connect("abc", host=h, password=pw_from_vault1)\n'),
            ("a.py", 'c = connect("abc", host="h", user="u", password=settings.pw2)\n'),
            ("a.py", 'c = f"%sUid=sa;Pwd={password1};"\n' % driver),
            ("a.py", "c = f\"%sUid=sa;Pwd={os.environ['DB_PWD1']};\"\n" % driver),
            ("a.py", 'c = "%sUid=sa;Pwd=%%s" %% pw1\n' % driver),
            ("a.js", "const c = `%sUid=sa;Pwd=${pw1};`;\n" % driver),
            ("a.js", 'const c = "%sUid=sa;Pwd=" + pw1 + ";";\n' % driver),
            ("a.js", 'const u = "a=1&password=" + p1; const t = "sort by user name, password=required;";\n'),
            ("a.rb", 'a = "x"; host=h1; password=pw1abc; b = "y"\n'),
            ("a.py", 'help = "Connect with user=admin password=hunter22"\n'),
            ("a.js", 'if (a == "x" && password=="S3x" ) { b = c; }\n'),
        )])

    def test_a_long_line_of_pairs_is_read_quickly(self):
        lines = ['x = "' + "a b c d e f g h=" * 4000 + 'z"\n', 'x = "' + "k=v;" * 20000 + '"\n',
                 'x = "' + "password=ab1;" * 6000 + '"\n', 'x = "' + "k=a b c d e f g h i j " * 3000 + '"\n']
        with TempProject() as project:
            for index, line in enumerate(lines):
                project.write("a%d.py" % index, line)
            started = time.monotonic()
            security.scan_secrets(str(project.root))
            self.assertLess(time.monotonic() - started, 10)


CONCAT = "SQL string concatenation"


def sql(rel, text):
    return [(line, name) for line, name, _ in patterns(rel, text)]


class Aus06SqlOverSeveralLines(Base):
    def test_a_chain_that_continues_on_the_next_line(self):
        found = [(1, CONCAT)]
        self.each(sql, [
            ("a.js", 'const q = "SELECT * FROM users " +\n  "WHERE id = " + req.params.id;\ndb.query(q);\n', found),
            ("a.ts", 'const q = "SELECT * FROM users "\n  + "WHERE id = "\n  + id;\n', found),
            ("A.java", 'String q = "SELECT * FROM users " +\n  "WHERE a = 1 " +\n  "AND id = " + id;\n', found),
            ("a.go", 'var q = "SELECT * FROM users " +\n  "WHERE id = " + id\n', found),
            ("a.py", 'q = ("SELECT * FROM users " +\n     "WHERE id = " + uid)\n', found),
            ("a.py", 'q = ("SELECT * FROM users "\n     "WHERE id = " + uid)\n', found),
            ("a.py", 'q = """SELECT *\nFROM users\nWHERE id = """ + uid\n', found),
            ("a.js", 'const q = "select id " +\n  "from users where id = " + id;\n', found),
            ("a.js", 'q += " WHERE name = \'" + name + "\'";\n', found),
            ("a.py", 'q += " AND id = " + uid\n', found),
            ("a.js", 'const q = "SELECT * FROM users WHERE id = " +\n  id;\n', found),
        ])

    def test_literals_only_and_other_strings(self):
        self.each(sql, [(rel, text, []) for rel, text in (
            ("a.js", 'const q = "SELECT * FROM users " +\n  "WHERE id = ?";\ndb.query(q, [id]);\nconst x = "a" + b;\n'),
            ("a.js", 'const q = "SELECT * FROM users " + // + id\n  "WHERE id = $1";\n'),
            ("a.py", 'q = ("SELECT * FROM users "\n     "WHERE id = %s")\nx = "a" + b\n'),
            ("a.js", 'log("SELECT * FROM users",\n  "id = " + id);\n'),
            ("a.js", 'msg += " and count = " + n; text += " AND " + other;\n'),
            ("a.js", 'const t = "Please SELECT an option " +\n  "of the list: " + name;\n'),
        )])

    def test_many_literals_are_read_quickly(self):
        started = time.monotonic()
        for text in ('q = "SELECT * FROM t " +\n' + '"a" +\n' * 40000 + "1;\n", '"SELECT"+' * 40000 + "\n", "'\"`" * 60000 + "SELECT * FROM t\n"):
            security.find_sql_injection(text, ".js")
        self.assertLess(time.monotonic() - started, 10)


class Aus07Commands(Base):
    @staticmethod
    def risky(rel, text):
        return [line for line, _, severity in patterns(rel, text) if severity in ("high", "critical")]

    def test_javascript(self):
        require = 'const cp = require("child_process");\n'
        self.each(self.risky, [
            ("a.js", 'require("child_process").exec("ls " + dir);\n', [1]),
            ("a.mjs", 'import cp from "node:child_process";\ncp.exec(`ls ${dir}`);\n', [2]),
            ("a.ts", 'import * as proc from "child_process";\nproc.execSync(cmd);\n', [2]),
            ("a.js", 'const { execSync } = require("child_process");\nexecSync("git log " + ref);\n', [2]),
            ("a.js", 'import { exec as run } from "node:child_process";\nrun(cmd);\n', [2]),
            ("a.js", 'const { execSync: sh } = require("child_process");\nsh(`rm ${x}`);\n', [2]),
            ("a.js", 'const child_process = require("child_process");\nchild_process.execSync(cmd);\n', [2]),
            ("a.js", 'const { exec } = require("child_process");\nconst execAsync = promisify(exec);\nexecAsync(`ls ${dir}`);\n', [3]),
            ("a.js", require + "cp.spawn(cmd, { shell: true });\n", [2]),
            ("a.js", 'import { spawn } from "child_process";\nspawn("npm", args, {\n  stdio: "inherit",\n  shell: true,\n});\n', [2]),
            ("a.js", 'child_process.exec("ls " + dir);\n', [1]),  # as before, once
        ])
        self.each(self.risky, [(rel, text, []) for rel, text in (
            ("next.config.js", 'const { execSync } = require("child_process");\nconst v = execSync("git rev-parse HEAD").toString();\n'),
            ("a.js", require + "cp.execSync(`git status`, { cwd: dir });\ncp.exec('ls', cb);\n"),
            ("a.js", require + 'log("call execSync(cmd) or cp.exec(cmd)");\n'),
            ("a.js", require + 'cp.execFile("git", ["log", ref], cb); cp.spawn("git", ["log", ref]);\n'),
            ("a.js", require + 'cp.spawn("npm", ["run", "build"], { stdio: "inherit", shell: true });\n'),
            ("a.js", require + "const m = /a(b)/.exec(text); re.exec(text);\n"),
            ("a.js", "db.execSync(sql); execSync(sql); model.exec(x);\n"),  # not child_process
            ("a.js", 'const s = "require(\'child_process\').exec(cmd)";\n'),
        )])

    def test_python(self):
        self.each(self.risky, [
            ("a.py", "from subprocess import run\nrun(cmd, shell=True)\n", [2]),
            ("a.py", "import subprocess as sp\nsp.run(cmd, shell=True)\n", [2]),
            ("a.py", "from subprocess import Popen as P\nP(\n    cmd,\n    env=f(g(h())),\n    shell=True)\n", [2]),
            ("a.py", "import subprocess\nsubprocess.getoutput('ls ' + d)\n", [2]),
            ("a.py", "from subprocess import getoutput\nx = getoutput(cmd)\n", [2]),
            ("a.py", "import subprocess\nsubprocess.run(\n    cmd,\n    shell=True)\n", [2]),  # as before, once
            ("a.py", "import subprocess\nsubprocess.run(cmd, shell=True)\n", [2]),
            ("a.py", "from subprocess import run\nrun(cmd, shell=False)\nrun([a, b])\n", []),
            ("a.py", "import subprocess\ndef run(cmd, shell=True):\n    pass\n", []),
            ("a.py", "import subprocess\nsubprocess.getoutput('git status')\n", []),
            ("a.py", "from invoke import run\nrun(cmd, shell=True)\n", []),
            ("a.py", 'import subprocess\nx = "run(cmd, shell=True)"\n', []),
        ])


class Aus14Sko29XssSinks(Base):
    def test_component_directives(self):
        self.each(patterns, [
            ("a.vue", '<template><div v-html="userInput"></div></template>\n', [(1, "v-html", "high")]),
            ("a.vue", "<template>\n<p>Don't</p><div v-html='a + DOMPurify.sanitize(b)'></div></template>\n", [(2, "v-html", "high")]),
            ("a.vue", '<template><i v-html="DOMPurify.sanitize(a) + b"></i></template>\n', [(1, "v-html", "high")]),
            ("a.svelte", "<div>{@html raw}</div>\n", [(1, "{@html}", "high")]),
            ("a.svelte", "<p>Don't {@html raw} can't</p>\n", [(1, "{@html}", "high")]),
            ("a.svelte", "{@html DOMPurify.sanitize(a) + b}\n", [(1, "{@html}", "high")]),
            ("a.vue", '<template><div v-html="DOMPurify.sanitize(x, { A: [1] })"></div></template>\n', []),
            ("a.svelte", "<div>{@html DOMPurify.sanitize(raw)}</div>\n{@html sanitizeHtml(raw) }\n", []),
            ("a.vue", '<template><!-- <div v-html="x"></div> --><my-v-html-x /></template>\n', []),
            ("a.svelte", '<script>\nconst doc = "{@html raw}"; // {@html raw}\n</script>\n<!-- {@html raw} -->\n', []),
        ])

    def test_dom_sinks(self):
        self.each(patterns, [
            ("a.js", "el.outerHTML = raw;\n", [(1, "outerHTML assignment", "medium")]),
            ("a.js", 'el.insertAdjacentHTML("beforeend", raw);\n', [(1, "insertAdjacentHTML", "medium")]),
            ("a.js", "el.setHTMLUnsafe(raw);\nDocument.parseHTMLUnsafe(raw);\n",
             [(1, "unsafe HTML parsing", "medium"), (2, "unsafe HTML parsing", "medium")]),
            ("a.js", 'const a = el.outerHTML; if (el.outerHTML === b) {}\n// el.outerHTML = x\nel.setHTML(raw);\nlog("setHTMLUnsafe(x)");\n', []),
        ])


class Aus03MoreSecretFiles(Base):
    def test_files_that_hold_secrets(self):
        stripe = "sk_" + "live_Ab3dEf6hIj9kLm2nOp5qRs8t"
        high = [("Password", "high")]
        self.each(secrets, [
            ("src/index.astro", '---\nconst stripe = "%s";\n---\n<p />\n' % stripe, [("Stripe Live Key", "critical")]),
            ("src/index.astro", '---\nconst DB_PASSWORD = "supersecret";\n---\n', high),
            ("build.gradle", 'def dbPassword = "%s"\n' % PASSWORD, high),
            ("build.gradle", "credentials {\n  username 'ci'\n  password '%s'\n}\n" % PASSWORD, high),
            ("build.gradle.kts", 'password = "%s"\n' % PASSWORD, high),
            ("Jenkinsfile", "environment { DB_PASSWORD = '%s' }\n" % PASSWORD, high),
            ("deploy.groovy", "def password = '%s'\n" % PASSWORD, high),
            ("my.cnf", "[client]\npassword=%s\n" % PASSWORD, high),
            ("setup.cfg", "[db]\npassword = %s\n" % PASSWORD, high),
        ])
        self.each(secrets, [(rel, text, []) for rel, text in (
            ("build.gradle", 'password = System.getenv("DB_PASSWORD")\npassword project.property("dbPassword1")\npassword "${dbPassword1}"\n'),
            ("Jenkinsfile", "environment { DB_PASSWORD = credentials('db-password-1') }\n"),
            ("setup.cfg", "[metadata]\nname = token-tools\nlicense = MIT\n"),
            ("my.cnf", "[client]\npassword=\n#password=%s1x\n" % "your_password"),
            ("src/index.astro", "---\nconst token = Astro.cookies.get('token1');\n---\n<input type=\"password\" />\n"),
        )])


class Aus05ConstantNames(Base):
    def test_a_name_is_not_a_high_secret(self):
        medium = [("Token", "medium")]
        self.each(secrets, [
            ("a.js", 'export const ACCESS_TOKEN = "myapp_access_token";\n', medium),
            ("a.js", 'const SESSION_TOKEN = "next-auth.session-token";\n', []),  # the name of a cookie
            ("a.js", "const AUTH_TOKEN = '@MyApp:token';\n", medium),
            ("a.js", 'const INVALID_TOKEN = "invalid_token_error";\n', medium),
            ("a.py", 'CSRF_TOKEN = "__RequestVerificationToken"\n', medium),
            ("a.py", 'CSRF_TOKEN = "csrfmiddlewaretoken"\n', []),
            ("a.js", 'const ResetPassword = "ResetPasswordScreen";\n', [("Password", "medium")]),
            ("a.js", 'export const Routes = { ForgotPassword: "ForgotPasswordScreen" };\n', [("Password", "medium")]),
        ])

    def test_real_values_stay_high(self):
        self.each(secrets, [
            ("a.js", 'const JWT_SECRET = "my-jwt-secret";\n', [("Secret", "high")]),
            ("a.js", 'const password = "my-secret-password";\n', [("Password", "high")]),
            ("a.js", 'const API_TOKEN = "my-secret-token";\n', [("Token", "high")]),
            ("a.js", 'const API_TOKEN = "kJhGfDsAqWeRtYuIoPlK";\n', [("Token", "high")]),
            ("a.js", 'const API_TOKEN = "token_9f8e7d6c5b4a";\n', [("Token", "high")]),
            ("a.js", 'const password = "Password!page";\n', [("Password", "high")]),
        ])


class Aus09To13PublishedShapes(Base):
    def test_bearer_in_prose(self):
        self.each(secrets, [(rel, text, []) for rel, text in (
            ("a.js", "// Use Bearer authentication-based access for this route\n"),
            ("a.js", 'msg = "Missing bearer authorization_header_value";\n'),
            ("a.yaml", "description: Send the bearer tokens.provided_by_server\nscheme: bearer authentication_required\n"),
        )])
        found = [("Bearer Token", "critical")]
        self.each(secrets, [
            ("a.js", 'h = "Bearer 9f8e7d6c5b4a39281706";\n', found),
            ("a.js", "h = 'bearer kJhGfDsAqWeRtYuIoPlK';\n", found),
            ("a.sh", 'curl -H "Authorization: Bearer abcd1234efgh5678" x\n', found),
            ("a.js", 'h = "Bearer my-super-secret-value";\n', [("Bearer Token", "medium")]),  # a word where a token goes
        ])

    def test_aws_key_ids(self):
        body = "IOSFODNN7ABCDEFG"
        found = [("AWS Access Key", "critical")]
        self.each(secrets, [
            ("a.js", 'const a = "slovakiaregionbratislavaoffice"; makiaveliTheoryOfPowerAndState();\n', []),
            ("package-lock.json", '{"integrity": "sha512-Xpakiab3cd4ef5gh6ij7kl8mn9AKIA%sx=="}\n' % body, []),
            (".env", "AWS_ACCESS_KEY_ID=ASIA%s\n" % body, found),
            (".env", "ID=AKIA%s\n" % body, found),
            ("a.js", 'x("s3/AKIA%s/20261224"); \n' % body, found),
            ("a.js", 'x("key_AKIA%s");\n' % body, found),
        ])

    def test_public_identifiers(self):
        browser = "AIza" + "SyB3dEf6hIj9kLm2nOp5qRs8tUv1wXy4zA0"
        self.assertEqual(len(browser), 39)
        config = 'const firebaseConfig = {\n  apiKey: "%s",\n  authDomain: "x.firebaseapp.com" };\n' % browser
        self.each(secrets, [
            ("a.js", config, [("Google API Key", "medium")]),
            (".env", "GOOGLE_MAPS_KEY=%s\n" % browser, [("Google API Key", "medium")]),
            (".env", "NEXT_PUBLIC_GOOGLE_API_KEY=%s\n" % browser, [("Google API Key", "medium")]),
            (".env", "GOOGLE_RECAPTCHA_SITE_KEY=6LeIxAcTAAAAAJcZVRqyHh71UMIEGNQ_MXjiZKhI\n", []),
            (".env", "GOOGLE_ANALYTICS_KEY=G-4XKQ9ZT2LM\n", []),
            # a server key has the same shape (Gemini), and a secret beside a public name stays one
            (".env", "GEMINI_API_KEY=%s\n" % browser, [("API Key", "high")]),
            (".env", "GOOGLE_API_KEY=%s\n" % browser, [("GCP Credential", "critical")]),
            ("A.java", 'public static final String GOOGLE_API_KEY = "%s"; // public\n' % browser, [("GCP Credential", "critical")]),
            (".env", "GOOGLE_RECAPTCHA_SECRET_KEY=6LeIxAcTAAAAAGG4vFI1TnRWxMZNFuojJ4WifJWe\n", [("GCP Credential", "critical")]),
            (".env", "GOOGLE_ANALYTICS_API_KEY=aB3dE5fG7hJ9kLmN2pQ4\n", [("GCP Credential", "critical")]),
        ])

    def test_a_private_key_header_that_is_only_looked_for(self):
        header = "-----BEGIN " + "PRIVATE KEY-----"
        found = [("Private Key", "critical")]
        self.each(secrets, [
            ("a.js", 'if (!key.startsWith("%s")) throw e;\n' % header, []),
            ("a.js", "x = key.replace('%s', '').replace(\"%s\\n\", \"\");\n" % (header, header), []),
            ("a.py", 'if "%s" in key:\n    pass\n' % header, []),
            ("a.js", 'const key = "%s";\n' % header, found),
            ("a.js", 'const key = "%s" +\n  "MIIEvQ";\n' % header, found),
            ("a.js", 'const key = ["%s", "MIIEvQ"].join("");\n' % header, found),
            ("a.js", "const key = `%s\nMIIEvQ`;\n" % header, found),
            ("a.json", '{"k": "%s\\nMIIEvQ"}\n' % header, found),
        ])

    def test_credentials_of_current_services(self):
        supabase = "sb_" + "secret_Ab3dEf6hIj9kLm2nOp5qRs8t"
        app_key = "base64:" + "aB3dE5fG7hJ" * 3 + "aB3dE5fG7h="
        self.assertEqual(len(app_key), 7 + 44)
        self.each(secrets, [
            (".env", "SUPABASE_SERVICE_ROLE_KEY=%s\n" % supabase, [("Supabase Secret Key", "critical")]),
            ("a.ts", 'createClient(url, "%s");\n' % supabase, [("Supabase Secret Key", "critical")]),
            (".env", "APP_KEY=%s\n" % app_key, [("Laravel App Key", "critical")]),
            ("compose.yaml", "environment:\n  - APP_KEY=%s\n" % app_key, [("Laravel App Key", "critical")]),
            ("a.js", 'x("xapp-' + '1-A0B1C2D3E4F-1234567890123-%s");\n' % ("9f8e7d6c" * 8), [("Slack Token", "critical")]),
            ("a.js", 'new OpenAI("sk-' + '%s");\n' % ("aB3dE5fG7hJ9" * 4), [("OpenAI Key", "critical")]),
        ])
        self.each(secrets, [(rel, text, []) for rel, text in (
            ("a.ts", 'createClient(url, "sb_publishable_Ab3dEf6hIj9kLm2nOp5qRs8t");\n'),
            (".env.example", "APP_KEY=\nSUPABASE_SERVICE_ROLE_KEY=sb_secret_xxxxxxxxxxxxxxxxxxxxxxxx\n"),
            (".env.example", "APP_KEY=base64:your-key-here\n"),
            ("a.js", 'el.className = "sk-container-id-1 task-%s";\n' % ("aB3dE5fG7hJ9" * 4)),
        )])


class Aus12SqlInPhrases(Base):
    @staticmethod
    def severities(rel, text):
        return [severity for _, _, severity in patterns(rel, text)]

    def test_a_phrase_does_not_fail_the_gate(self):
        self.each(self.severities, [
            ("a.js", "const t = `Select files from ${source}`;\n", ["medium"]),
            ("a.js", 'const t = "Select items from the list: " + total;\n', ["medium"]),
            ("a.js", 'toast("Delete from favorites: " + item.name);\n', ["medium"]),
            ("a.js", 'label("Please SELECT an option" + suffix);\n', ["medium"]),
            ("a.py", 'log("Could not delete from cache: " + key)\n', ["medium"]),
            ("a.js", "if (el.tagName === 'SELECT') name = prefix + el.name;\n", []),
            ("a.js", "await page.eval(`(() => { if (e.tagName === 'SELECT') { e.value = ${v}; } })()`);\n", []),
        ])

    def test_queries_stay_critical_in_any_letter_case(self):
        self.each(self.severities, [(rel, text, ["critical"]) for rel, text in (
            ("a.js", 'q = "Delete from users where id=" + id;\n'),
            ("a.js", 'q = "Select name, email from users where id=" + id;\n'),
            ("a.js", 'q = "Select * from users " + filter;\n'),
            ("a.js", 'q = "Update users set name=" + name;\n'),
            ("a.js", 'q = "Insert into users values (" + v;\n'),
            ("a.js", 'q = "Select name from users " +\n  "where id = " + id;\n'),
            ("a.js", 'q = "select name from users " + tail;\n'),
            ("a.js", 'q = "SELECT name FROM users " + tail;\n'),
            ("a.js", 'q = "SELECT " + cols + " FROM t";\n'),
            ("a.js", 'q = "SELECT distinct name " + rest;\n'),
            ("a.js", "q = `SELECT ${cols} FROM t`;\n"),
            ("a.js", "q = `Select name\n from users\n where id = ${id}`;\n"),
            ("a.py", 'q = f"with x as (select a from t) select b from x{tail}"\n'),
        )])


class Aus15TlsInPython(Base):
    def test_every_way_to_turn_it_off(self):
        name = [(1, "SSL verification disabled", "high")]
        self.each(patterns, [("a.py", text + "\n", name) for text in (
            "configuration.verify_ssl = False", "Elasticsearch(u, verify_certs=False)", "c = ssl._create_unverified_context()",
            "ctx.verify_mode = ssl.CERT_NONE", "ctx.check_hostname = False", "requests.get(u, verify=False)", "self.verify = False",
            "ssl_verify=False", "tls_verify = False", "VERIFY_SSL = False", 'o = {"cert_reqs": ssl.CERT_NONE}',
        )])
        self.each(patterns, [("a.py", text + "\n", []) for text in (
            "email_verify = False", "is_verify = False", "ctx.verify_mode = ssl.CERT_REQUIRED", "ctx.check_hostname = True",
            "if ctx.verify_mode == ssl.CERT_NONE: raise E", "verify_ssl = True",
        )])


class Aus20To21Headers(Base):
    @staticmethod
    def header_check(files):
        with TempProject() as project:
            write_all(project, files)
            return security.scan_configuration(str(project.root))["checks"]["security_headers_config"]

    def check(self, cases):
        for files, expected in cases:
            with self.subTest(files):
                self.assertIs(self.header_check(files) if expected != "not_applicable" else
                              self.header_check(files) == "not_applicable", expected if expected != "not_applicable" else True)

    def test_frameworks_of_other_languages(self):
        csproj = '<Project Sdk="Microsoft.NET.Sdk%s"></Project>\n'
        self.check((
            ({"requirements.txt": "Django>=5.2\n", "settings.py": "MIDDLEWARE = []\n"}, False),
            ({"requirements/base.txt": "flask==3.1\n"}, False),
            ({"pyproject.toml": '[project]\nname = "x"\ndependencies = ["fastapi[standard]>=0.120"]\n'}, False),
            ({"pyproject.toml": '[tool.poetry.dependencies]\nflask = "^3.1"\n'}, False),
            ({"Gemfile": "gem 'sinatra'\n"}, False),
            ({"composer.json": '{"require": {"laravel/framework": "^12.0"}}'}, False),
            ({"pom.xml": "<artifactId>spring-boot-starter-web</artifactId>\n"}, False),
            ({"build.gradle.kts": 'implementation("org.springframework.boot:spring-boot-starter-web")\n'}, False),
            ({"App.csproj": csproj % ".Web"}, False),
            ({"requirements.txt": "django\n", "settings.py": 'MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]\n'}, True),
            ({"Gemfile": "gem 'rails'\n", "config/application.rb": "class Application < Rails::Application\nend\n"}, True),
            ({"requirements.txt": "click==8.1\n# flask\nflask-less\n", "cli.py": "print(1)\n"}, "not_applicable"),
            ({"pyproject.toml": '[project]\nname = "x"\ndescription = "like flask"\ndependencies = ["click"]\n'}, "not_applicable"),
            ({"Gemfile": "gem 'rspec'\n# gem 'rails'\n"}, "not_applicable"),
            ({"composer.json": '{"require": {"monolog/monolog": "^3"}}'}, "not_applicable"),
            ({"App.csproj": csproj % ""}, "not_applicable"),
        ))

    def test_removing_a_header_does_not_set_it(self):
        def app(line):
            return {"package.json": HEADERS, "app.js": line + "\n"}
        self.check([(app(line), False) for line in (
            "proxyRes.headers['x-frame-options'] = undefined;", "res.setHeader('X-Frame-Options', '');",
            "const BLOCK = { 'content-security-policy': true, 'x-frame-options': true };", "h({ 'Content-Security-Policy': false });",
            "res.headers['X-Frame-Options'] = null;",
        )] + [(app(line), True) for line in (
            "res.setHeader('X-Frame-Options', 'DENY');", "x = { key: 'X-Frame-Options', value: v };", "h['X-Frame-Options'] = 'DENY';",
            "res.setHeader('Content-Security-Policy', csp);", "h = { 'X-Frame-Options': dev ? '' : 'DENY' };",
        )] + [({"package.json": HEADERS, "a.php": "<?php header('X-Frame-Options: DENY');\n"}, True)])


class Aus22To24Report(Base):
    def test_moderate_and_low_vulnerabilities_are_findings(self):
        output = json.dumps({"metadata": {"vulnerabilities": {"critical": 0, "high": 0, "moderate": 7, "low": 3}}})
        with TempProject("S2") as project, mock.patch.object(security, "which", return_value="npm"), \
                mock.patch.object(security, "run_external", return_value=common.CommandResult(1, output, "", False)):
            codes = {level: run_main(security, [str(project.root), "--scan-type", "deps", "--fail-on", level])[0]
                     for level in ("low", "medium", "high")}
            report = security.run_full_scan(str(project.root), "deps")
        self.assertEqual(codes, {"low": 1, "medium": 1, "high": 0})
        self.assertEqual((report["summary"]["medium"], report["summary"]["low"]), (1, 1))
        self.assertEqual(report["summary"]["overall_status"], "[?] REVIEW RECOMMENDED")

    def test_the_summary_shows_the_worst_first_and_says_what_it_cut(self):
        with TempProject() as project:
            write_all(project, {".env.a%02d" % i: "DB_PASSWORD=supersecret\n" for i in range(12)})
            write_all(project, {"z.py": 'k = "AKIA' + 'IOSFODNN7ABCDEFG"\n'})
            _, out = run_main(security, [str(project.root), "--scan-type", "secrets", "--output", "summary"])
        listed = [line for line in out.splitlines() if line.startswith("  - ")]
        self.assertEqual(len(listed), 10)
        self.assertIn("z.py", listed[0])
        self.assertIn("  ... 3 more in the JSON output", out)

    def test_a_file_that_cannot_be_read_is_said(self):
        real = security._read_source

        def locked(path):
            if path.name in {".env", "db.py"}:
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(security, "_read_source", locked):
            code, report = scan({".env": "DB_PASSWORD=%s\n" % PASSWORD, "db.py": "x = 1\n"})
            self.assertEqual(code, 3)
            self.assertTrue(report["summary"]["overall_status"].startswith("SKIPPED ("), report["summary"])
            self.assertIn("could not be read", report["summary"]["overall_status"])
            self.assertEqual({scan["scanned_files"] for scan in report["scans"].values()}, {0})
            code, report = scan({".env": "DB_PASSWORD=%s\n" % PASSWORD, "ok.py": "x = 1\n"})
        self.assertEqual((code, report["summary"]["skipped"]), (0, [".env: could not be read"]))
        self.assertEqual(report["scans"]["secrets"]["scanned_files"], 1)


class Aus26SqlSnippet(Base):
    @staticmethod
    def snippets(rel, text):
        _, report = scan({rel: text}, "--scan-type", "patterns")
        return [f["snippet"] for f in report["scans"]["code_patterns"]["findings"]]

    def test_a_password_in_a_query_is_masked(self):
        for text in (
            "q = \"SELECT * FROM users WHERE password = '%s' AND id = \" + uid" % PASSWORD,
            "q = \"SELECT * FROM t WHERE api_key='%s+$x' AND id = \" + uid" % PASSWORD,
            "q = 'SELECT * FROM t WHERE pwd = \\'%s\\' AND id = ' + uid" % PASSWORD,
            "q = \"INSERT INTO users (name, password) VALUES ('adm', '%s', \" + x + \")\"" % PASSWORD,
            "q = \"SELECT * FROM t WHERE \" + column + \" AND other_long_column_name = 1 AND another_one = 2 AND a_token = '%s%s'\"" % (PASSWORD, "x" * 40),
        ):
            with self.subTest(text):
                found = self.snippets("a.py", text + "\n")
                self.assertEqual(len(found), 1)
                self.assertNotIn(PASSWORD[:6], found[0])
                self.assertIn("SELECT" if "SELECT" in text else "INSERT", found[0])

    def test_the_evidence_stays(self):
        for text in ("q = \"SELECT * FROM t WHERE status = 'active' AND token = '\" + name", "q = f\"SELECT * FROM t WHERE token = '{name}"):
            with self.subTest(text):
                found = self.snippets("a.py", text + ("'\"" if "{" in text else "") + "\n")
                self.assertEqual([snippet[:len(text)] for snippet in found], [text])


class Aus25And27Speed(Base):
    def timed(self, limit, files):
        with TempProject() as project:
            write_all(project, files)
            started = time.monotonic()
            security.run_full_scan(str(project.root), "secrets")
            pqc.scan(str(project.root))
            self.assertLess(time.monotonic() - started, limit)

    def test_a_name_of_many_segments(self):
        self.timed(3, {"a.yaml": "my_secret: %sv1_\n" % ("v1-" * 24)})
        for name in ("postgres-credentials-v2", "wildcard-tls-2026", "app.v1.users", "v1-api-v2"):
            self.assertIsNotNone(security._RESOURCE_NAME.fullmatch(name), name)

    def test_long_lines(self):
        self.timed(6, {"a.yaml": "value: a " * 6000 + "\n"})
        self.timed(6, {"a.js": "eyJ" * 40000 + "\n"})
        self.timed(8, {"a.js": "DiffieHellman" * 50000 + "\n"})

    def test_a_token_in_every_usual_place(self):
        token = "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1"
        self.each(secrets, [("a.js", text, [("JWT Token", "high")]) for text in (
            'x("%s");\n' % token, 'x("?t=%s");\n' % token, 'x("Bearer%%20%s");\n' % token, 'x("\\n%s");\n' % token)])


class Aus28To31Pqc(Base):
    def test_line_numbers_count_line_feeds_only(self):
        for name, text, line in (("a.c", "int a;\n\f\nint b;\nMD5(x);\n", 4), ("a.py", 'a = "\u2028"\nmd5(x)\n', 2),
                                 ("a.conf", "a\x0bb\nssl_ciphers RC4;\n", 2)):
            with self.subTest(name):
                self.assertEqual([f["line"] for f in leads({name: text})["findings"]], [line])
        report = leads({"a.conf": "a\x0bb\ngroups X25519MLKEM768;\n"})
        self.assertEqual([item["line"] for item in report["pqc_present"]], [2])

    def test_the_match_holds_no_password(self):
        for name, line in (
            ("a.py", 'setup("RSA", password="hunter2SECRET", bits=2048)'),
            ("a.sh", "openssl genrsa -aes256 -passout pass:hunter2SECRET 2048"),
            ("a.sh", 'ssh-keygen -t rsa -N "hunter2SECRET" -b 2048'),
            ("a.sh", "keytool -genkeypair -keyalg RSA -storepass hunter2SECRET -keysize 2048"),
            ("a.yaml", "a: {type: RSA, passphrase: hunter2SECRET, size: 2048}"),
            ("a.py", 'setup("RSA", password="hunter2SECRET%s", bits=2048)' % ("x" * 110)),
        ):
            with self.subTest(line):
                report = leads({name: line + "\n"})
                self.assertIn("PQ102", {f["rule"] for f in report["findings"]})
                self.assertNotIn("hunter2", json.dumps(report["findings"]))

    def test_a_manifest_without_cryptography_was_read(self):
        for name, text in (("requirements.txt", "requests==2.32.0\n"), ("Gemfile", "gem 'rails'\n")):
            with self.subTest(name), TempProject() as project:
                project.write(name, text)
                code, out = run_main(pqc, [str(project.root)])
                self.assertEqual((code, json.loads(out)["summary"]["status"]), (0, "NO LEADS"))
        self.assertTrue(leads({"notes.txt": "x\n"})["summary"]["status"].startswith("SKIPPED"))

    def test_the_note_of_a_library_is_true_for_its_ecosystem(self):
        def notes(name, text):
            return {item["library"]: item["note"] for item in leads({name: text})["crypto_libraries"]}
        cargo = notes("Cargo.toml", '[dependencies]\nrsa = "0.9"\necdsa = "0.16"\nring = "0.17"\ncryptography = "1"\n')
        self.assertEqual(set(cargo), {"rsa", "ecdsa", "ring"})
        self.assertNotIn("Python", " ".join(cargo.values()))
        self.assertNotIn("Python", " ".join(notes("package.json", '{"dependencies": {"rsa": "1", "elliptic": "6"}}').values()))
        self.assertEqual(notes("package.json", '{"dependencies": {"ring": "1", "cryptography": "1"}}'), {})
        self.assertEqual(set(notes("requirements.txt", "rsa\necdsa\ncryptography\npyjwt\n")), {"rsa", "ecdsa", "cryptography", "pyjwt"})
        for name, entry in pqc.CRYPTO_LIBRARIES.items():
            self.assertLessEqual(entry[2], set(pqc.ECOSYSTEMS), name)


class Aus08And16And19Rules(Base):
    def present(self, rule, lines):
        for name, line in lines:
            with self.subTest(line=line):
                self.assertIn(rule, rules(line, name))

    def absent(self, rule, lines):
        for name, line in lines:
            with self.subTest(line=line):
                self.assertNotIn(rule, rules(line, name))

    def test_obsolete_ciphers(self):
        self.present("PQ112", (
            ("a.py", "c = DES3.new(k)"), ("a.py", "c = ARC4.new(k)"), ("a.py", "algorithms.TripleDES(k)"),
            ("a.go", "b, _ := des.NewCipher(k)"), ("a.go", "b, _ := des.NewTripleDESCipher(k)"),
            ("a.js", "CryptoJS.DES.encrypt(a, b)"), ("a.js", "CryptoJS.TripleDES.encrypt(a, b)"),
            ("a.js", "createCipheriv('des3', k, iv)"), ("a.js", "createCipheriv('bf-cbc', k, iv)"),
            ("a.cs", "var a = TripleDES.Create();"), ("a.cs", "new DESCryptoServiceProvider()"),
            ("A.java", 'SecretKeyFactory.getInstance("TripleDES")'), ("a.c", "EVP_des_ede3_cbc();"), ("a.c", "EVP_rc4();"),
            ("a.c", "RC4_set_key(&k, 16, d);"), ("a.c", "DES_ecb_encrypt(a, b);"),
        ))
        self.absent("PQ112", (
            ("a.c", "AES_set_encrypt_key(k, 256, &a); EVP_aes_256_gcm();"), ("a.js", "describe('des', () => {});"),
            ("a.js", "const s = 'des fichiers';"), ("a.conf", "ssl_ciphers HIGH:!TripleDES;"),
            ("a.properties", "jdk.tls.disabledAlgorithms=RC4, TripleDES"),
        ))
        self.present("PQ111", (("a.c", "EVP_md5();"), ("a.c", "EVP_sha1();"), ("a.c", "MD5_Init(&c);"), ("a.c", "SHA1_Init(&c);")))
        self.absent("PQ111", (("a.c", "EVP_sha256(); SHA256_Init(&c);"),))

    def test_dsa_groups_and_old_tls(self):
        self.present("PQ104", (
            ("a.py", "dsa.generate_private_key(key_size=3072)"), ("a.go", "dsa.GenerateParameters(p, r, s)"), ("a.go", 'import "crypto/dsa"'),
            ("a.js", "generateKeyPairSync('dsa', o)"), ("a.sh", "openssl dsaparam -out p 2048"), ("a.sh", "openssl gendsa p"),
            ("a.sh", "ssh-keygen -t dsa"),
        ))
        self.absent("PQ104", (("a.py", "ecdsa.generate_private_key(c)"), ("a.py", "ml_dsa.generate_private_key()"),
                              ("a.py", "slh_dsa.GenerateKey()"), ("a.sh", "ssh-keygen -t ecdsa")))
        self.present("PQ108", (("a.js", "getDiffieHellman('modp2')"), ("a.js", "createDiffieHellmanGroup('modp1')"),
                               ("a.js", "createDiffieHellman(1024)")))
        self.absent("PQ108", (("a.js", "getDiffieHellman('modp15')"), ("a.js", "getDiffieHellman('modp14')")))
        self.present("PQ109", (("a.js", "getDiffieHellman('modp14')"),))
        self.present("PQ201", (
            ("a.cs", "p = SecurityProtocolType.Tls11 | SecurityProtocolType.Tls12;"), ("a.cs", "o.SslProtocols = SslProtocols.Tls;"),
            ("a.sh", "curl --tlsv1.0 https://x"),
        ))
        self.absent("PQ201", (
            ("a.cs", "p = SecurityProtocolType.Tls12; q = SslProtocols.Tls13;"), ("a.sh", "curl --tlsv1.2 https://x"), ("a.sh", "curl --no-tlsv1 x"),
            ("a.cs", "ServicePointManager.SecurityProtocol &= ~SecurityProtocolType.Ssl3;"),
            ("a.cs", "p &= ~(SecurityProtocolType.Ssl3 | SecurityProtocolType.Tls);"),
        ))

    def test_rsa_key_size(self):
        self.absent("PQ101", (
            ("a.js", 'log("RSA-4096 signature is 512 bytes")'), ("a.py", "data = RSA.encrypt(payload[:1024])"),
            ("a.js", "subtle.decrypt({ name: 'RSA-OAEP' }, key, buf.slice(0, 512))"), ("a.yaml", "keys: {type: RSA, size: 4096, cache: 1024}"),
            ("a.go", "rsa.DecryptPKCS1v15(nil, k, make([]byte, 1024))"),
        ))
        self.present("PQ101", (
            ("a.py", "RSA.generate(1024)"), ("a.py", "rsa.generate_private_key(public_exponent=65537, key_size=1024)"),
            ("a.py", "rsa.generate_private_key(65537, 1024)"), ("a.py", "rsa.newkeys(1024)"),
            ("a.go", "rsa.GenerateKey(rand.Reader, 1024)"), ("a.js", "generateKeyPairSync('rsa', { modulusLength: 1024 })"),
            ("A.java", 'KeyPairGenerator g = KeyPairGenerator.getInstance("RSA"); g.initialize(1024);'),
            ("a.sh", "openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:1024"), ("a.sh", "ssh-keygen -t rsa -b 1024"),
            ("a.sh", "ssh-keygen -b 1024 -t rsa"), ("a.sh", "keytool -genkeypair -keyalg RSA -keysize 1024"),
            ("a.rb", "OpenSSL::PKey::RSA.new(1024)"), ("a.rb", "OpenSSL::PKey::RSA.generate 1024"), ("a.cs", "RSA.Create(1024)"),
            ("a.json", '{"kty": "RSA", "size": 1024}'), ("a.tf", 'rsa_bits = 1024'),
            ("a.yaml", "privateKey: {algorithm: RSA, size: 1024}"), ("a.js", 'const s = "RSA 1024 bits";'),
            ("a.c", "RSA_generate_key_ex(rsa, 1024, e, NULL);"), ("a.c", "EVP_PKEY_CTX_set_rsa_keygen_bits(ctx, 1024);"),
            ("a.ps1", "New-SelfSignedCertificate -KeyAlgorithm RSA -KeyLength 1024"), ("a.py", "generate_key('RSA', 1024)"),
        ))


class Aus17And18Files(Base):
    KEY = "-----BEGIN OPENSSH " + "PRIVATE KEY-----\nabc\n"

    def keys(self, files):
        return sorted(f["file"] for f in leads(files)["findings"] if f["rule"] == "PQ115")

    def test_ssh_keys_under_the_usual_names(self):
        names = ("id_ed25519_sk", "id_rsa_old", "id_rsa.bak", "id_ecdsa-work", "id_rsa")
        self.assertEqual(self.keys({"keys/" + name: self.KEY for name in names}), sorted("keys/" + name for name in names))
        self.assertEqual(self.keys({"id_ed25519_sk.pub": "sk-ssh-ed25519 AAAA x\n", "id_rsa.py": "x = 1\n", "id_ecdsa.ts": "x;\n",
                                    "id_rsa.md": self.KEY, "identity.py": "x = 1\n", "id_rsa_notes": "remember to rotate\n"}), [])

    def test_a_key_in_utf_16(self):
        text = "-----BEGIN RSA " + "PRIVATE KEY-----\nabc\n"
        self.assertEqual(self.keys({"server.key": b"\xff\xfe" + text.encode("utf-16-le"), "server.pem": b"\xfe\xff" + text.encode("utf-16-be"),
                                    "id_rsa_win": b"\xff\xfe" + text.encode("utf-16-le")}), ["id_rsa_win", "server.key", "server.pem"])

    def test_every_requirements_file_is_a_manifest(self):
        for name in ("requirements-prod.txt", "requirements/base.txt", "dev-requirements.txt", "requirements.txt"):
            with self.subTest(name), TempProject() as project:
                project.write(name, "pycrypto==2.6.1\n")
                code, out = run_main(pqc, [str(project.root), "--fail-on", "high"])
                report = json.loads(out)
                self.assertEqual((code, [f["rule"] for f in report["findings"]]), (1, ["PQ501"]))
                self.assertEqual(report["scanned"]["documents_not_read"], 0)


class Aus32ShortPasswords(Base):
    def test_a_short_word_as_a_password_in_code(self):
        self.each(secrets, [
            ("a.py", 'DB_PASSWORD = "admin"\n', [("Password", "medium")]),
            ("a.py", 'password = "root"\n', [("Password", "medium")]),
            ("a.py", 'password = "qwerty"\n', [("Password", "high")]),
            (".env", "DB_PASSWORD=admin\n", [("Password", "medium")]),
        ])


class Aus33To34Shapes(Base):
    def test_the_value_and_the_form_decide(self):
        self.each(patterns, [
            ("a.js", "const o = { disableSsl: false };\n", []),
            ("a.go", "package a\ntype T struct { DisableSSL bool }\n", []),
            ("a.ts", "interface O { disableSslVerification?: boolean }\nconst o = { disableSslVerification: false };\n", []),
            ("a.js", "const o = new function() { this.x = 1; };\n", []),
            ("a.js", "const o = { disableSsl: true };\n", [(1, "SSL disabled", "high")]),
            ("a.py", "connect(disable_ssl=True)\n", [(1, "SSL disabled", "high")]),
            ("a.js", 'const f = new Function("a", body);\n', [(1, "Function constructor", "high")]),
            ("a.py", "import yaml\nyaml.load_all(stream)\n", [(2, "yaml.load usage", "high")]),
            ("a.py", "import yaml\nyaml.load_all(stream, Loader=yaml.SafeLoader)\n", []),
        ])

    def test_text_between_tags_hides_nothing(self):
        raw = "dangerouslySetInnerHTML={{__html: raw}}"
        self.each(patterns, [
            ("a.jsx", "const a = <p>Don't</p>; el.innerHTML = userInput;\n", [(1, "innerHTML assignment", "medium")]),
            ("a.tsx", "<p>See http://x.io <span %s /></p>\n" % raw, [(1, "dangerouslySetInnerHTML", "high")]),
            ("a.tsx", "<p>Don't <span %s /></p>\n" % raw, [(1, "dangerouslySetInnerHTML", "high")]),
            ("a.js", "<p>Don't <span %s /></p>\n" % raw, [(1, "dangerouslySetInnerHTML", "high")]),
            ("a.tsx", "const a = 'eval(x)'; // eval(x)\nswitch (a) { case'a-1':return'eval(x)-'; default: // eval(x)\n}\n", []),
            ("a.tsx", "const o = { a: 1, // eval(x)\n  b://eval(x)\n 2 };\nfoo(a, 'http://x', eval2); // it's eval(x)\n", []),
        ])


if __name__ == "__main__":
    unittest.main()
