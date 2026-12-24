"""Round 9: what the corrections of 1.5.3 stopped seeing in ``security_scan.py`` and ``pqc_audit.py``.

Each rule is tested on both sides: what must be found, and the neighbours that must stay clean. Every secret here is
invented; the private-key headers are joined at run time.
"""
from __future__ import annotations

import json
import time
import unittest

from audit_helpers import TempProject, load_audit, run_main

security = load_audit("security_scan")
pqc = load_audit("pqc_audit")

HEADER = "-----BEGIN " + "PRIVATE KEY-----"
SQL = "SQL string interpolation"


def pq_findings(line, name="a.py"):
    with TempProject() as project:
        project.write(name, line + "\n")
        return pqc.scan(str(project.root), "commercial")["findings"]


class Base(unittest.TestCase):
    def names(self, scan, rel, text):
        with TempProject() as project:
            project.write(rel, text)
            return [(f["line"], f.get("pattern") or f["type"], f["severity"]) for f in getattr(security, scan)(str(project.root))["findings"]]

    def check(self, scan, expected, cases):
        for rel, text in cases:
            with self.subTest(text[:120], file=rel):
                self.assertEqual([(name, severity) for _, name, severity in self.names(scan, rel, text)], expected)


class NvSeg1RsaSizes(Base):
    def test_a_weak_key_of_any_library_is_critical(self):
        for line in (
            "forge.pki.rsa.generateKeyPair(1024)", "rsa.generateKeyPair(512, 0x10001, cb)", "$rsa->createKey(1024)",
            "rsa.GenerateMultiPrimeKey(rand.Reader, 2, 1024)", "rsa.GenerateKey(rand.New(rand.NewSource(1)), 1024)",
            "const s = 'RSA/1024';", "log('RSA key 1024')", "RSA.generate(int(1024))", 'rsa.generateKeyPair(parseInt("1024", 10))',
            "rsa.generateKeyPair({workers: navigator.hardwareConcurrency, bits: 1024})", "RSA.gen_key(1024, 65537)",
            "pki.rsa.createKeyPairGenerationState(1024, 0x10001)", "RSA.generateKeys(1024)", 'RSA.generate("1024")', "RSA.generate(bits or 1024)",
            "paramiko.RSAKey.generate(1024)", "Rsa::generate_with_e(1024, &e)", "rsa.generateKeyPairFromSeed(seed, 512)", "x = {'RSA': 1024}", "x = ['RSA', '1024']", "new RSA(1024)", "RSA private key 1024",
        ):
            with self.subTest(line):
                self.assertIn(("PQ101", "critical"), {(f["rule"], f["severity"]) for f in pq_findings(line, "a.js")})

    def test_another_number_near_rsa_is_not_its_size(self):
        for line in (
            'log("RSA-4096 signature is 512 bytes")', "data = RSA.encrypt(payload[:1024])", "keys: {type: RSA, size: 4096, cache: 1024}",
            "subtle.decrypt({ name: 'RSA-OAEP' }, key, buf.slice(0, 512))", "rsa.DecryptPKCS1v15(nil, k, make([]byte, 1024))",
            "rsa.generateKeyPair({bits: 2048, workLoad: 512})", "rsa.generateKeyPair(4096, 'SHA-512')", "rsa.createSign('SHA-512')",
            "rsa.generateSignature(data, 512)", "x = { rsa: 512, ec: 64 }", "alg = 'RSA/512'", "rsa.create(buf, 0, 1024)", "RSA.generate(4096); buf = read(1024)", "RSA.new(File.read(p, 1024))",
            "RSA key: 1024 bytes read", "decrypt(d, rsa_key, 1024)", "RSA.import_key(f.read(1024))", "rsa.generateKeyPair(2048, 0x10001)",
        ):
            with self.subTest(line):
                self.assertNotIn("PQ101", {f["rule"] for f in pq_findings(line, "a.js")})

    def test_a_long_line_is_read_quickly(self):
        started = time.monotonic()
        for seed in ("rsa.generateKey(", "rsa.new((((", "rsa.generate" + "key" * 5000 + " ", "RSA key "):
            list(pqc.match_rules((seed * 40000)[:300_000], "commercial"))
        self.assertLess(time.monotonic() - started, 30)


class Aus29Match(Base):
    def test_a_string_between_the_algorithm_and_the_size_is_masked(self):
        for line in (
            'setup("RSA", pw="hunter2SECRET", bits=2048)', 'setup("RSA", credentials="hunter2SECRET", bits=2048)',
            'setup("RSA", senha="hunter2SECRET", bits=2048)', 'setup("RSA", "hunter2SECRET", 2048)', "setup('RSA', `hunter2SECRET`, 2048)",
            'setup("RSA", "hunter2SECRET-2048")', 'setup("RSA", login["hunter2SECRET"], 2048)', "x = {alg: RSA, pw: hunter2SECRET, size: 2048}",
            "load_rsa(rsa, b'hunter2SECRET', bits=2048)", "load_rsa(rsa, rb'hunter2SECRET', bits=2048)", "setup('RSA', f'hunter2SECRET', 2048)",
            "k = RSA.import_key(data, passphrase=b'hunter2SECRET'); n = 2048",
        ):
            with self.subTest(line):
                found = pq_findings(line)
                self.assertIn("PQ102", {f["rule"] for f in found})
                self.assertNotIn("hunter2", json.dumps(found))

    def test_a_secret_of_a_command(self):
        for line in ("openssl genrsa -k hunter2SECRET 1024", "npm publish --otp hunter2SECRET --provenance", "npm publish --otp=hunter2SECRET --provenance"):
            with self.subTest(line), TempProject() as project:
                project.write("a.sh", line + "\n")
                code, out = run_main(pqc, [str(project.root), "--report", str(project.root / "report.md")])
                written = (project.root / "report.md").read_text(encoding="utf-8")
                self.assertEqual((code, "hunter2" in out, "hunter2" in written, "a.sh" in written), (0, False, False, True))

    def test_the_evidence_stays(self):
        for group in ("getDiffieHellman('modp2'", "createDiffieHellmanGroup('modp5'"):
            self.assertEqual([f["match"] for f in pq_findings("x = crypto.%s)" % group, "a.js") if f["rule"] == "PQ108"], [group])
        line = "generateKeyPairSync('rsa', { hash: 'sha256', format: 'pem', modulusLength: 2048 })"
        self.assertEqual({f["rule"]: f["match"] for f in pq_findings(line, "a.js")}["PQ102"], line[len("generateKeyPairSync('"):-3])


class NvSeg2Sprintf(Base):
    def test_a_value_formatted_into_sql(self):
        self.check("scan_code_patterns", [(SQL, "critical")], (
            ("a.php", "<?php\n$q = sprintf(\"SELECT * FROM users WHERE name = '%s'\", $_POST['name']);\n"),
            ("a.php", "<?php\n$q = sprintf('SELECT * FROM users WHERE name = \\'%s\\'', $name);\n"),
            ("a.php", "<?php\n$q = sprintf(\"SELECT * FROM %s WHERE a = '%s' AND b = '%s'\", $t, esc_sql($a), $b);\n"),
            ("a.php", "<?php\n$q = vsprintf(\"SELECT * FROM users WHERE name LIKE '%%%s%%'\", $args);\n"),
            ("a.php", "<?php\n$q = sprintf('SELECT * FROM t WHERE id IN (%s)', implode(',', $_POST['ids']));\n"),
            ("a.js", "const q = util.format(\"SELECT * FROM users WHERE name = '%s'\", name);\n"),
            ("a.ts", "const q = format(`SELECT * FROM users WHERE id = %s`, id);\n"),
            ("a.rb", "q = format(\"SELECT * FROM users WHERE name = '%s'\", name)\n"),
            ("a.rb", "q = sprintf \"SELECT * FROM users WHERE name = '%s'\", name\n"),
        ))

    def test_each_mark_is_judged_with_its_own_argument(self):
        self.check("scan_code_patterns", [(SQL, "critical")], [("a.php", "<?php\n" + line + "\n") for line in (
            "$q = sprintf(\"SELECT * FROM t WHERE a = '%s' AND id = %d\", $_GET['a'], intval($id));",
            "$q = sprintf(\"SELECT * FROM %s WHERE a = '%s'\", $db->quoteName($t), $_GET['a']);",
            "$q = sprintf(\"SELECT * FROM t WHERE a = '%s' LIMIT %d\", $_GET['a'], (int) $n);",
            "$q = sprintf(\"SELECT * FROM t WHERE a = '%2\\$s' AND b = '%1\\$s'\", esc_sql($a), $b);",
            "$q = vsprintf(\"SELECT * FROM t WHERE a = '%s' AND b = '%s'\", [esc_sql($a), $b]);",
            "$q = sprintf('SELECT a FROM t WHERE a = %s ORDER BY %s', $db->quote($x), $_GET['order']);",
            "$q = sprintf(\"SELECT * FROM t WHERE a = '%s'\", $_POST['quote']);",
            "$f = \"SELECT * FROM t WHERE a = '%s'\"; $q = sprintf($f, $x);",
        )] + [
            ("a.js", "q = util.format(\"SELECT * FROM %s WHERE a = '%s'\", mysql.escapeId(t), req.query.a);\n"),
            ("a.js", "q = \"SELECT * FROM t WHERE a = '%s'\".replace('%s', x);\n"),
            ("a.vue", "<template><p>Don't</p></template><script>q = util.format(\"SELECT * FROM t WHERE a = '%s'\", x);</script>\n"),
            ("a.rb", "q = \"SELECT * FROM t WHERE a = '%s'\" % [params[:a]]\n"),
            ("a.rb", "q = format('SELECT * FROM t WHERE a = %s AND b = %s', conn.quote(a), params[:b])\n"),
        ])
        self.check("scan_code_patterns", [], [("a.php", "<?php\n" + line + "\n") for line in (
            "$q = sprintf('SELECT * FROM t WHERE a = %1$s OR b = %1$s', $db->quote($x));",
            "$q = sprintf(\"SELECT * FROM t WHERE a = '%s' AND b = %d\", esc_sql($_GET['a']), (int) $_GET['b']);",
            "$q = sprintf(\"SELECT * FROM t WHERE p = '%s' AND k = '%s'\", md5($_POST['p']), 'fixed');",
        )] + [
            ("a.rb", "q = \"SELECT * FROM t WHERE a = %s\" % [conn.quote(params[:a])]\n"),
            ("a.rb", "q = format('SELECT * FROM t WHERE a = %s', params[:a].to_i)\n"),
            ("a.js", "q = format('SELECT * FROM t WHERE a = %s', Number(req.query.a));\n"),
        ])

    def test_a_column_a_table_or_an_expression_is_no_value(self):
        self.check("scan_code_patterns", [], [("a.php", "<?php\n$q = sprintf(" + call + ");\n") for call in (
            "'SELECT %s, %s FROM %s WHERE id = ?', $colA, $colB, $table", "'SELECT * FROM t WHERE a = 1 AND %s', $this->buildFilter()",
            "'SELECT * FROM a JOIN b ON a.id = %s.a_id', $alias", "'SELECT MAX(%s.id) FROM t', $alias", "'SELECT COALESCE(%s, 0) FROM t', $c",
            "'SELECT a.*, %s AS total FROM a', $e", "'SELECT * FROM t WHERE x = %s', $qb->createNamedParameter($x)",
            "'UPDATE %1$s SET %2$s = %3$s, %4$s = %4$s WHERE %2$s <> %3$s;', $this->quoteTableName($t), $this->quoteColumnName('b'), $this->castToBool(false), $this->quoteColumnName('s')",
        )])
        self.check("scan_code_patterns", [(SQL, "critical")], (("a.php", "<?php\n$q = sprintf('SELECT %s FROM %s', $c, $_GET['t']);\n"),))

    def test_long_lines_of_formats_are_read_quickly(self):
        started = time.monotonic()
        self.names("scan_code_patterns", "a.rb", "format 'SELECT a FROM t WHERE a = %s', x " * 2400)
        self.names("scan_code_patterns", "a.php", "<?php " + "$q='SELECT * FROM t WHERE id IN ('.implode(',', $_GET[" * 1800)
        self.assertLess(time.monotonic() - started, 12)

    def test_the_snippet_hides_the_value_of_a_password(self):
        with TempProject() as project:
            project.write("a.php", "<?php\n" + "".join(
                "$q = sprintf('SELECT * FROM t WHERE a = %%s AND %s = \"hunter2SECRET\"', $_GET['a']);\n" % name for name in ("senha", "pass", "pw", "user_pw")))
            found = security.scan_code_patterns(str(project.root))["findings"]
        self.assertEqual((len(found), "hunter2" in json.dumps(found)), (4, False))

    def test_escaped_values_names_and_lists_of_markers(self):
        self.check("scan_code_patterns", [], (
            ("a.php", "<?php\n$q = sprintf(\"SELECT * FROM users WHERE user='%s' AND pin='%s'\", mysqli_real_escape_string($c, $u), $c->quote($p));\n"),
            ("a.php", "<?php\n$q = $wpdb->prepare(sprintf('SELECT * FROM %s WHERE id = %%d', $table), $id);\n"),
            ("a.php", "<?php\n$q = sprintf('SELECT * FROM t WHERE id IN (%s)', implode(',', array_fill(0, count($_POST['ids']), '%d')));\n"),
            ("a.php", "<?php\n$q = sprintf('INSERT INTO t (%s) VALUES (%s)', implode(',', $cols), implode(',', $marks));\n"),
            ("a.php", "<?php\n$q = sprintf('SELECT * FROM t WHERE id = %d', $_GET['id']);\n"),
            ("a.php", "<?php\n$q = $wpdb->prepare(\"SELECT * FROM t WHERE n = '%s'\", $_GET['n']);\n"),
            ("a.php", "<?php\necho sprintf('Delete from cart: %s', $x);\n"),
            ("a.js", "console.log(\"SELECT * FROM users WHERE name = '%s'\", name);\nmysql.format('SELECT * FROM t WHERE a = ?', [a]);\n"),
            ("a.js", "const q = format('SELECT * FROM %I WHERE name = %L', t, n);\n"),
            ("a.rb", "q = format('SELECT * FROM users WHERE id = %d AND n = %s', id, conn.quote(name))\n"),
        ))


class NvSeg4Implode(Base):
    def test_items_of_the_request(self):
        query = "<?php\n$q = \"SELECT * FROM users WHERE id IN (\" . %s . \")\";\n"
        self.check("scan_code_patterns", [(SQL, "critical")], [("a.php", query % call) for call in (
            'implode(",", $_POST["ids"])', 'join(",", $_GET["quote"])', 'trim($_GET["id"])')])
        self.check("scan_code_patterns", [], [("a.php", query % call) for call in (
            'implode(",", array_map("intval", $_POST["ids"]))', 'implode(",", array_fill(0, count($_POST["ids"]), "?"))', 'implode(",", $marks)')])

    def test_a_function_that_escapes_every_item(self):
        query = "<?php\n$q = sprintf('SELECT * FROM t WHERE id IN (%%s)', %s);\n"
        self.check("scan_code_patterns", [], [("a.php", query % call) for call in (
            'implode(",", array_map(fn($i) => (int) $i, $_POST["ids"]))', 'implode(",", array_map(function ($i) { return intval($i); }, $_POST["ids"]))',
        )] + [("a.js", "q = format('SELECT * FROM t WHERE a IN (%s)', req.body.ids.map(x => mysql.escape(x)).join(','));\n")])
        self.check("scan_code_patterns", [(SQL, "critical")], [("a.php", query % call) for call in (
            'implode(",", array_map(fn($i) => trim($i), $_POST["ids"]))', '$_GET["a"] . implode(",", array_map(fn($i) => (int) $i, $_POST["ids"]))')])


class NvSeg3PrivateKey(Base):
    def test_a_key_put_together_with_calls(self):
        self.check("scan_secrets", [("Private Key", "critical")], (
            ("A.java", 'sb.append("%s").append("\\nMIIEvQabc");\n' % HEADER),
            ("A.java", 'sb.append("%s\\n")\n  .append("MIIEvQabc\\n");\n' % HEADER),
            ("a.js", 'lines.push("%s");\nlines.push("MHcCAQEEIabc");\n' % HEADER),
            ("a.js", 'lines.push("%s");\nlines.push("MIGHAgEAMBMG");\n' % HEADER),
            ("a.js", 'k = ["%s", "", "MIIEvQabc"].join("");\n' % HEADER),
        ))

    def test_a_header_without_a_key(self):
        self.check("scan_secrets", [], (
            ("a.js", 'if (!key.startsWith("%s")) throw new Error("MIME type application");\n' % HEADER),
            ("a.js", 'k = k.replace("%s", "").replace("\\n", "");\n' % HEADER),
            ("A.java", 'sb.append("%s\\n").append(encoded).append("\\n");\n' % HEADER),
            ("a.js", 'if (k.includes("%s")) throw new Error("MIGRATION needed: convert the key");\n' % HEADER),
            ("a.js", 'k = k.replace("%s", "");\nconst PUB = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA";\n' % HEADER),
            ("a.js", 'if (k.includes("%s")) await import("src/authentication/providers/oauth/pkcs8/index");\n' % HEADER),
        ))


class NvSeg5Json(Base):
    def test_a_short_word_as_a_password(self):
        self.check("scan_secrets", [("Password", "medium")], (("c.json", '{"password":"admin"}'), ("c.json", '{"db_password":"root"}')))
        self.check("scan_secrets", [], [("c.json", text) for text in (
            '{"password":"text"}', '{"password":"abc"}', '{"password":"none"}', '{"pass":"skip"}', '{"showPassword":"hover"}', '{"token":"admin"}')])


class NvSeg6And7Commands(Base):
    CHILD = 'const { execSync } = require("child_process");\n'

    def test_a_long_line_of_calls_is_read_quickly(self):
        started = time.monotonic()
        self.names("scan_code_patterns", "a.py", "subprocess.run(" * 24000)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(self.names("scan_code_patterns", "a.py", "subprocess.run(cmd, shell=True)\n"), [(1, "subprocess shell=True", "high")])

    def test_a_constant_command(self):
        self.check("scan_code_patterns", [], [("a.js", self.CHILD + text) for text in (
            'execSync("git log " + "--oneline");\n', "execSync(\"a\" +\n  'b' + `c`, { cwd });\n", 'const CMD = "npm i";\nexecSync(CMD);\n')])
        self.check("scan_code_patterns", [("child_process.exec", "high")], [("a.js", self.CHILD + text) for text in (
            'execSync("a" + "b" + c);\n', 'let CMD = "npm i";\nexecSync(CMD);\n', 'const CMD = "npm i " + x;\nexecSync(CMD);\n',
            'const CMD = "npm";\nexecSync(CMD + x);\n', 'const cmd = "npm i";\nfunction f(cmd) { execSync(cmd); }\n')])


    def test_a_constant_in_capitals_that_is_not_one(self):
        self.check("scan_code_patterns", [("child_process.exec", "high")], [("a.ts", self.CHILD + text) for text in (
            'const CMD = "rm -rf "\n + process.argv[2];\nexecSync(CMD);\n', 'const CMD = "rm"\n  .replace("rm", x);\nexecSync(CMD);\n',
            'const CMD = "ls"\r\n + x;\r\nexecSync(CMD);\r\n', 'const CMD = "ls " // base\n + x;\nexecSync(CMD);\n',
            'const CMD = "ls";\nfunction f(CMD) { execSync(CMD); }\n', 'const CMD = "ls";\nfunction f() { let CMD = x; execSync(CMD); }\n',
            'const CMD = "ls";\nconst g = CMD => execSync(CMD);\n', 'const CMD = "ls";\nconst g = ({ CMD }) => execSync(CMD);\n',
            'const CMD = "ls";\nconst g = (a, CMD: string) => { execSync(CMD); };\n')])
        self.check("scan_code_patterns", [], [("a.ts", self.CHILD + text) for text in (
            'const CMD = "ls"\nexecSync(CMD)\n', 'const CMD = "ls" // c\nlog(CMD);\nexecSync(CMD, { cwd: d });\n',
            'export const CMD = "ls";\r\nif (x) { execSync(CMD); }\r\n', 'const CMD = "ls";\nconst o = { run: () => execSync(CMD) };\n')])

    def test_many_constants_are_read_quickly(self):
        started = time.monotonic()
        self.names("scan_code_patterns", "a.js", self.CHILD + "".join('const C%d = "a";\nexecSync(C%d);\n' % (i, i) for i in range(6000)))
        self.assertLess(time.monotonic() - started, 10)


class Aus34JsxText(Base):
    def test_a_tag_inside_a_string_is_no_jsx(self):
        self.check("scan_code_patterns", [("eval() usage", "critical")], [("a.js", line + "\neval(req.query.x);\n") for line in (
            "const h = '<li>Total: ' + `${n}</li>`;", "const l = ['<option>All', `<option>${x}</option>`];", "// <p>text\nconst a = `x</p>`;")]
            + [("a.vue", "<script>\nconst o = '<p>x ' + `${a}</p>`;\neval(z)\n</script>\n")])
        self.check("scan_code_patterns", [], (("a.js", "const l = '<p>All ' + `${x}</p>`;\nconst msg = `never call eval(x)`;\n"),))

    def test_a_slash_that_opens_no_regex_hides_nothing(self):
        self.check("scan_code_patterns", [("dangerouslySetInnerHTML", "high")], (
            ("a.jsx", "<p>{cur}\n/{total} <b dangerouslySetInnerHTML={{__html: raw}} /></p>\n"),))
        self.check("scan_code_patterns", [("eval() usage", "critical")], (
            ("a.js", "do { x++ } while (x < 5) / eval(y) / 2;\n"), ("a.js", "const r = fn(function(){ return 1 }\n/eval(z)/1);\n"),
            ("a.js", "if (a) {}\n/`/.test(s);\neval(x);\n")))

    def test_a_quote_of_the_text_hides_nothing(self):
        raw = "dangerouslySetInnerHTML={{__html: raw}}"
        self.check("scan_code_patterns", [("dangerouslySetInnerHTML", "high")], (
            ("a.jsx", "<p>Best of the 90's <b %s /></p>\n" % raw), ("a.jsx", '<p>A 6" pipe <span %s /></p>\n' % raw),
            ("a.tsx", "const a = <p className=\"x\">Use the ` key</p>;\nconst b = <p %s />;\n" % raw),
        ))

    def test_strings_and_templates_are_still_text(self):
        self.check("scan_code_patterns", [], [("a.tsx", text) for text in (
            "const a = `<p>x ${b} eval(x)</p>`;\n", "const A = styled.p<Props>`eval(x)`;\nconst t = html<T>`eval(x) </T>`;\n",
            "f(1,'eval(x)',2,\"eval(x)\");x=a?1:'eval(x)';\n", "const a = <p>the {`eval(x)`}</p>;\n", "const a = <p>run `eval(x)`</p>;\n")])


class NvApp4Sinks(Base):
    def test_other_ways_to_the_same_sinks(self):
        self.check("scan_code_patterns", [("innerHTML assignment", "medium")], [("a.js", "a.innerHTML %s x;\n" % op) for op in ("=", "+=", "||=", "??=", "&&=")])
        self.check("scan_code_patterns", [], [("a.js", "a.innerHTML %s x;\n" % op) for op in ("==", "===", "||", "&&", "??")])


class SecretScanSpeed(Base):
    def test_a_match_is_found_from_any_start(self):
        """The scan looks for how a key begins, in lower case, before it runs the pattern."""
        self.check("scan_secrets", [("Password", "high")], (
            ("a.js", 'const compassecretPassword = "S3cretPass1";\n'), ("a.js", 'x("\u0130\u0130"); const PASSWORD = "S3cretPass1";\n'),
        ))
        self.check("scan_secrets", [("Secret", "high")], (("a.js", 'const pa\u017f\u017fword = "S3cretPass1";\n'),))
        self.check("scan_secrets", [("Token", "medium")], (("a.js", 'const c = process.env.X_TOKEN || "abcdef";\n'), ("a.py", 'c = os.getenv("X_TOKEN", "abcdef")\n')))


if __name__ == "__main__":
    unittest.main()
