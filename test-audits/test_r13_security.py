"""Round 13 (audit of the released 2.1.0, items SEG-01 to SEG-13): security_scan, dependency_analyzer, code_state.

Each rule is tested on both sides: what must be found, and the correct code beside it that must stay clean. The class
names carry the item of the audit. Every secret is invented and joined at run time.
"""
from __future__ import annotations

import base64
import json
import subprocess
import time
import unittest
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

security = load_audit("security_scan")
dependencies = load_audit("dependency_analyzer")
code_state = load_audit("code_state")

CP = 'const cp = require("child_process");\n'


class Base(unittest.TestCase):
    maxDiff = None

    def scan(self, name, text, kind="patterns"):
        with TempProject() as project:
            project.write(name, text)
            code, out = run_main(security, [str(project.root), "--scan-type", kind])
        return code, [f for scan in json.loads(out)["scans"].values() for f in scan["findings"]]

    def bad(self, name, *lines, severity="critical", before="", kind="patterns"):
        for line in lines:
            with self.subTest(line):
                _, found = self.scan(name, before + line + "\n", kind)
                self.assertIn(severity, [f["severity"] for f in found], found)

    def clean(self, name, *lines, before="", kind="patterns"):
        for line in lines:
            with self.subTest(line):
                self.assertEqual(self.scan(name, before + line + "\n", kind)[1], [])


class Seg01SelectInSmallLetters(Base):
    def test_a_list_of_columns_is_sql(self):
        for columns in ("max(price)", "u.id, u.nome as n", "distinct city", "u.*", "count(distinct u.id) total", "coalesce(max(id), 0)",
                        "case when a then 1 else 0 end", "u.id, sum(q) * 2", "'x' as kind, id", "top 10 id", "count(*),\n  id"):
            self.bad("a.py", f'cur.execute(f"""select {columns} from users u where id = {{uid}}""")')
        self.bad("a.js", 'db.query("select u.id, count(*) as n from users u where u.id = " + id)', 'db.query(`select "id", "name" from users where id = ${id}`)')
        self.bad("a.php", '$q = "select count(*) from users where id = $id";', before="<?php\n")

    def test_words_and_parameters_stay_clean(self):
        self.clean("a.js", 'alert("select the best option from " + n)', 'alert("Please select a file from " + n)', 'alert("select your file from " + n)',
                   'db.query("select count(*) from users where id = ?", [id])')
        self.clean("a.py", 'cur.execute("select count(*), u.name nome from users u where id = %s", (uid,))')


class Seg02ClauseAddedLater(Base):
    def test_php(self):
        self.bad("a.php", '$sql .= " AND name = \'" . $_GET["name"] . "\'";', '$sql .= " AND id = $_GET[id]";', '$sql .= " AND id = {$row[\'id\']}";',
                 "$sql .= ' AND id = ' . $id;", '$sql .= " AND a = 1 AND name LIKE \'%$name%\'";', '$sql .= "\n  AND id = " . $this->id;',
                 '$sql .= " AND a = :a OR b = \'$b\'";', '$sql = $sql . " AND id = " . $id;', '$sql .= " and id = " . $id;',
                 '$sql .= " AND id = " . trim($_GET["id"]);', '$sql .= " AND a = \'x_$b\'";', before="<?php\n")

    def test_php_with_a_safe_value(self):
        self.clean("a.php", '$sql .= " AND id = " . (int) $_GET["id"];', '$sql .= " AND id = " . intval($_GET["id"]);', '$sql .= " AND id = " . $pdo->quote($name);',
                   '$sql .= " AND id = {$db->quote($x)}";', '$sql .= " AND id IN ($placeholders)";', '$sql .= " AND id = :id";', '$sql .= " AND $column = ?";',
                   '$sql .= " AND id IN (" . implode(",", array_fill(0, count($ids), "?")) . ")";', '$sql .= " AND id > ? LIMIT " . $n;',
                   '$text .= " and total = $n";', '$html .= "<a href=\'" . $u . "\'>";', before="<?php\n")

    def test_python(self):
        self.bad("a.py", "q += f\" AND name = '{name}'\"", 'q += rf" AND id = {i}"', 'q += f""" AND id = {i}"""', 'q += (f" AND id = {i}")', 'q += (" AND a = 1"\n      f" AND b = {b}")',
                 'q = q + f" AND id = {i}"', 'q += " AND id = %s" % i', 'q += " AND id = {}".format(i)', 'sql += f" and id = {i}"', "q += f\" AND id = {request.args['params']}\"")
        self.clean("a.py", 'q += f" AND id IN ({placeholders})"', "q += f\" AND id IN ({','.join('?' * len(ids))})\"", 'q += " AND id = %s"', 'q += f" AND {column} = ?"',
                   'q += f" AND id = {int(i)}"', 'q += f" AND id = :p{n}"', 'q += f" AND id = ${n}"', 'message += f" and total = {n}"')

    def test_javascript_reads_every_hole_and_the_request(self):
        self.bad("a.js", "q += ` AND id = ${req.params.id}`;", "q += ` AND a = $1 AND id = ${id}`;", "q = q + ` AND id = ${id}`;", "sql += ` and id = ${id}`;")
        self.clean("a.js", "q += ` AND id = ${Number(id)}`;", 'q += ` AND id IN (${ids.map(() => "?").join(",")})`;', "q += ` AND id = $${n}`;", "text += ` and id = ${id}`;")


class Seg03Rails(Base):
    def test_a_value_in_a_piece_of_sql(self):
        self.bad("a.rb", "User.where(\"name = '#{params[:name]}'\")", "User.where(\"#{quoted_table_name}.a = 1 AND name = '#{name}'\")", "User.where(\"name = '\" + name + \"'\")",
                 "User.where 'id = ' + id", "User.where.not(\"name = '#{n}'\")", "User.where([\"name = '#{n}' AND a = ?\", a])", "User.where(\"name = '%s'\" % n)",
                 'User.order("#{params[:sort]} ASC")', 'User.reorder(Arel.sql("#{params[:sort]} ASC"))', 'User.order(params[:sort] + " ASC")',
                 'User.group(:a).having("count(*) > #{n}")', 'User.find_by_sql("select u.* from users u where id = #{id}")', "scope :x, ->(n) { where(\"name = '#{n}'\") }",
                 "User.where(\"a = 1\" \\\n  \" AND name = '#{n}'\")", "User.where(\"name LIKE '%#{sanitize_sql_like(q)}%'\")")  # it escapes % and _, not the quote

    def test_a_name_is_worth_a_look_only(self):
        self.bad("a.rb", 'User.where("#{column} = ?", id)', 'User.order("#{sort} #{direction}")', severity="medium")
        self.assertEqual(self.scan("a.rb", 'User.where("#{column} = ?", id)\n')[0], 0)

    def test_parameters_and_other_methods(self):
        self.clean("a.rb", 'User.where("name = ?", params[:name])', 'User.where(name: "#{a} b")', "User.where([\"name = '%s'\", n])", 'User.where("id = #{id.to_i}")',
                   'User.where("id = #{connection.quote(n)}")', 'User.where("#{User.table_name}.id = ?", id)', 'User.where("status = #{User::ACTIVE}")', 'User.where("id = #{user.id}")',
                   "User.where(\"kind = '#{self.class.name}'\")", 'User.where("id IN (#{placeholders})", *ids)', 'User.order("name DESC")', 'User.where("a = 1 " + "AND b = 2")',
                   'User.where("name LIKE ?", "%#{User.sanitize_sql_like(q)}%")', 'puts "order #{n} pizzas"', 'items.group("#{x}")', "# User.where(\"name = '#{n}'\")")


class Seg04ShellCommands(Base):
    def test_every_spelling_of_promisify(self):
        for util in ("util.promisify", 'require("util").promisify', "require('node:util').promisify", "promisify"):
            for function in ('require("child_process").exec', "require('node:child_process').exec", "cp.exec"):
                self.bad("a.js", f"const run = {util}({function});\nrun(`ls ${{d}}`);", severity="high", before=CP)
                self.clean("a.js", f"const run = {util}({function});\nrun('git status');", before=CP)
        self.bad("a.js", 'const { exec: sh } = require("child_process");\nconst run = util.promisify(sh);\nrun("ls " + d);',
                 'import { exec } from "child_process";\nawait promisify(exec)(`ls ${d}`);', severity="high")
        self.clean("a.js", "const read = promisify(fs.readFile);\nread(path);", "const run = promisify(cp.execFile);\nrun('ls', [d]);", before=CP)

    def test_node_starts_a_shell(self):
        self.bad("a.js", 'cp.spawn("sh", ["-c", "ls " + d]);', "cp.spawn('bash', ['-lc', `ls ${d}`], { stdio: 'inherit' });", 'cp.execFile("cmd.exe", ["/c", command], done);',
                 'cp.spawnSync(win ? "cmd" : "/bin/sh", [win ? "/c" : "-c", command]);', 'require("child_process").spawn("sh", ["-c", command]);', severity="high", before=CP)
        self.clean("a.js", 'cp.spawn("sh", ["-c", "ls -la"]);', "cp.spawn('sh', ['-c', 'ls \"$1\"', '_', d]);", 'const CMD = "ls";\ncp.spawn("sh", ["-c", CMD]);', 'cp.spawn("ls", [d]);',
                   'cp.spawn("python", ["-c", code]);', 'cp.spawn("cmd", ["/c", "npm", "run", name]);', 'cp.spawn("cmd", ["/c", ...args]);', before=CP)
        self.bad("a.js", 'const [CMD] = list;\ncp.spawn("sh", ["-c", CMD]);', severity="high", before=CP)

    def test_python_starts_a_shell(self):
        self.bad("a.py", 'subprocess.run(["sh", "-c", "ls " + d])', 'subprocess.Popen(["/bin/bash", "-lc", f"ls {d}"])', severity="high", before="import subprocess\n")
        self.clean("a.py", 'subprocess.run(["sh", "-c", "ls -la"])', "subprocess.run([\"sh\", \"-c\", 'ls \"$1\"', \"_\", d])", 'subprocess.run(["sh", "-c", SCRIPT])',
                   'subprocess.run(["sh", "-c", """ls\n-la"""])', before="import subprocess\n")

    def test_ruby(self):
        self.bad("a.rb", 'system("ls " + params[:d])', 'system "ls " + d', "system('ls ' + d)", 'system("ls %s" % d)', "%x(ls #{params[:d]})", "x = %x{ls #{d}}", "x = %x[ls #{d}]", "x = %x|ls #{d}|",
                 'IO.popen("ls " + d)', 'Open3.capture2e("ls " + d)', "system(params[:cmd])", 'system("ls -#{f} " + Shellwords.escape(d))', severity="high")
        self.clean("a.rb", 'system("ls", d)', 'system("ls " + Shellwords.escape(d))', 'system("ls " + d.shellescape)', 'system("ls " + "-la")', 'system("ls " + DIR)', "%x(ls -la)",
                   "x = %x(ls #{Shellwords.escape(d)})", 'IO.popen(["ls", d])', "puts \"system('ls ' + d)\"", "puts '%x(ls #{d})'", "# %x(ls #{d})")

    def test_java(self):
        java = "class A { void f() { %s } }"
        self.bad("A.java", *(java % call for call in (
            'Runtime.getRuntime().exec(r.getParameter("cmd"));', 'Runtime run = Runtime.getRuntime(); run.exec("ls " + c);', 'Runtime run = Runtime.getRuntime(); run.exec(r.getHeader("x"));')), severity="high")
        self.clean("A.java", *(java % call for call in (
            'Runtime.getRuntime().exec("ls -la");', 'Runtime.getRuntime().exec(new String[]{"ls", r.getParameter("d")});', 'regex.exec(r.getParameter("d"));')))


class Seg05PythonNames(Base):
    def test_the_function_under_any_name(self):
        self.bad("a.py", "import yaml\nyaml.unsafe_load(x)", "import yaml\nyaml.unsafe_load_all(x)", "import yaml as y\ny.load(x)", 'from os import system\nsystem("ls " + d)',
                 'from os import (\n    path,\n    popen as p,\n)\np("ls " + d)', "from yaml import load, Loader\nload(x, Loader=Loader)", "from pickle import loads as read\nread(b)",
                 "import pickle as pk\npk.loads(b)", severity="high")

    def test_the_safe_functions(self):
        self.clean("a.py", "from yaml import safe_load as load\nload(x)", "from yaml import load, SafeLoader\nload(x, Loader=SafeLoader)", 'from os import system\nsystem("clear")',
                   "from json import loads\nloads(b)", "from pickle import dumps\ndumps(b)", "from pickle import loads\nself.loads(b)", 'text = "from os import system"\nsystem(d)',
                   "from pickle import loads as read\ndef read(b): pass")


class Seg06PhpExecWithEscapes(Base):
    def test_both_sides(self):
        self.clean("a.php", 'exec("ls " . escapeshellarg($d), $o);', 'exec("ls " . escapeshellarg($d) . " 2>&1", $o, $code);', 'exec(sprintf("ls %s", escapeshellarg($d)));',
                   'exec(PHP_BINARY . " -l " . escapeshellarg($d));', 'exec("ls " . implode(" ", array_map("escapeshellarg", $files)));', before="<?php\n")
        self.bad("a.php", 'exec("ls " . $d);', 'exec("ls " . escapeshellarg($d) . " " . $x);', "exec($command, $o);", 'exec(file_get_contents("php://input"));',
                 'exec("ls " . escapeshellarg($d) . file_get_contents("x"));', before="<?php\n")


class Seg08ListOfMarks(Base):
    PY_LISTS = ("{','.join('?' * len(ids))}", "{', '.join(['%s'] * len(ids))}", "{','.join('?' for _ in ids)}", "{placeholders}", "{ph}")

    def test_python(self):
        for marks in self.PY_LISTS:
            self.clean("a.py", f'c.execute(f"SELECT * FROM t WHERE id IN ({marks}) AND a = ?", ids)', f'c.execute(f"INSERT INTO t VALUES ({marks})", row)')
        for marks in ("placeholders", '",".join("?" * len(ids))', '",".join(["%s"] * len(ids))'):
            self.clean("a.py", f'c.execute("SELECT * FROM t WHERE id IN (%s)" % {marks}, ids)', f'c.execute("SELECT * FROM t WHERE id IN (%s)" % ({marks},), ids)',
                       f'c.execute("SELECT * FROM t WHERE id IN ({{}})".format({marks}), ids)', f'c.execute("SELECT * FROM t WHERE id IN (" + {marks} + ")", ids)')

    def test_javascript(self):
        for marks in ('ids.map(() => "?").join(",")', "ids.map((_, i) => `$${i + 1}`).join(',')", 'Array(n).fill("?").join(",")', "placeholders"):
            self.clean("a.js", f"db.query(`SELECT * FROM t WHERE id IN (${{{marks}}}) AND a = ?`, ids);", f'db.query("SELECT * FROM t WHERE id IN (" + {marks} + ")", ids);')
        self.clean("a.js", 'db.query(`INSERT INTO t (a, b) VALUES ${rows.map(() => "(?, ?)").join(", ")}`, flat);')

    def test_values_are_still_found(self):
        self.bad("a.py", "c.execute(f\"SELECT * FROM t WHERE id IN ({','.join(ids)})\")", 'c.execute(f"SELECT * FROM t WHERE id IN ({placeholders}) AND a = {a}", ids)',
                 "c.execute(f\"SELECT * FROM t WHERE a = '{a}' AND id IN ({placeholders})\", ids)", "c.execute(f\"SELECT * FROM t WHERE id IN ({request.args['placeholders']})\")",
                 "c.execute(\"SELECT * FROM t WHERE a = '%s' AND id IN (%s)\" % (a, placeholders))", 'c.execute("SELECT * FROM t WHERE id IN (%s)" % ",".join(ids))',
                 'c.execute("SELECT * FROM t WHERE id IN (" + placeholders + ") AND a = " + a)')
        self.bad("a.js", 'db.query(`SELECT * FROM t WHERE id IN (${ids.join(",")})`);', 'db.query(`SELECT * FROM t WHERE id IN (${ids.map(x => x || "?").join(",")})`);',
                 "db.query(`SELECT * FROM t WHERE id IN (${placeholders}) AND a = ${a}`, ids);", "db.query(`SELECT * FROM t WHERE id IN (${req.query.placeholders})`);",
                 'db.query("SELECT * FROM t WHERE id IN (" + placeholders + ")" +\n  " AND a = " + a);')


class Seg09CorsFunction(Base):
    def test_a_function_that_accepts_every_origin(self):
        self.bad("a.js", "app.use(cors({ origin: (o, cb) => cb(null, true), credentials: true }));", "app.use(cors({ origin(o, cb) { cb(null, true) }, credentials: true }));",
                 "app.use(cors({ credentials: true, origin: function (o, done) { return done(null, true); } }));", severity="high")
        self.clean("a.js", "app.use(cors({ origin: (o, cb) => cb(null, true) }));", "app.use(cors({ origin: (o, cb) => cb(null, allowed.has(o)), credentials: true }));",
                   'app.use(cors({ origin: (o, cb) => { if (ok(o)) { cb(null, true) } else { cb(new Error("no")) } }, credentials: true }));')


def jwt(**payload):
    parts = [base64.urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip("=") for part in ({"alg": "HS256", "typ": "JWT"}, payload)]
    return ".".join([*parts, "Zq7Kx2mPv4LbN8cRt6WyH3dSf5Gj9Ta1"])


class Seg10And12Tokens(Base):
    def test_published_prefixes(self):
        self.bad("a.js", f'const t = "ghs_{"123456"}_{jwt(iat=1700000000)}";', 'const t = "sk_org_' + '9Zq7Kx2mPv4LbN8cRt6WyH3d";', 'const t = "ghs_' + '16C7e42F292c6912E7710c838347Ae178B4a";', kind="secrets")
        self.clean("a.js", 'const t = "ghs_token_name";', 'const t = "sk_org_name";', kind="secrets")

    def test_only_the_anon_key_of_supabase_is_public(self):
        anon = jwt(iss="supabase", ref="abcdefghijklmnopqrst", role="anon", iat=1700000000)
        self.clean("a.js", f'const supabase = createClient(url, "{anon}");', f'const c = {{ apiKey: "{anon}" }};', f'const h = {{ Authorization: "Bearer {anon}" }};', kind="secrets")
        self.bad("a.js", f'createClient(url, "{jwt(iss="supabase", role="service_role")}");', kind="secrets")
        for payload in ({"iss": "supabase", "role": "authenticated"}, {"iss": "https://x.example", "role": "anon"}, {"role": "anon"}, {"iss": "supabase", "note": '"role": "anon"'}):
            self.bad("a.js", f'const t = "{jwt(**payload)}";', severity="high", kind="secrets")
        self.bad("a.js", f'const t = ["{anon}", "{jwt(sub="1")}"];', 'const t = "eyJhbGciOiJIUzI1NiJ9.eyJpc3MiOiJzdX.abc";', severity="high", kind="secrets")


class Seg13PipFromGit(unittest.TestCase):
    COMMIT = "da39a3ee5e6b4b0d3255bfef95601890afd80709"

    def findings(self, line):
        with TempProject() as project:
            project.write("requirements.txt", line + "\n")
            return dependencies.analyze(project.root)["findings"]

    def test_a_branch_a_tag_or_nothing_is_not_pinned(self):
        for line in ("git+https://github.com/a/b@main", "c @ git+https://github.com/a/c", "git+https://github.com/a/b@v1.2", "git+ssh://git@github.com/a/b.git", "-e git+https://github.com/a/b@main#egg=b",
                     "hg+https://h.example/a@tip", "svn+https://s.example/a/trunk", "https://github.com/a/b/archive/main.zip", "b @ https://github.com/a/b/archive/refs/heads/dev.tar.gz"):
            with self.subTest(line):
                self.assertEqual([(f["severity"], f["issue"]) for f in self.findings(line)], [("medium", "Python dependency is not exactly pinned")])

    def test_a_commit_or_a_file_is(self):
        for line in (f"git+https://github.com/a/b@{self.COMMIT}", f'c[x] @ git+https://github.com/a/c.git@{self.COMMIT}#egg=c ; python_version > "3"', f"-e git+ssh://git@github.com/a/b.git@{self.COMMIT}#egg=b",
                     "svn+https://s.example/a/trunk@2019#egg=a", "https://x.example/b-1.0-py3-none-any.whl", "b @ https://github.com/a/b/archive/refs/tags/v1.zip", "./b.whl", "-e .", "a==1.0"):
            with self.subTest(line):
                self.assertEqual(self.findings(line), [])


class Seg07And11Texts(unittest.TestCase):
    def test_a_new_file_of_an_output_folder_counts_once_it_is_committed(self):
        with TempProject() as project:
            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=project.root, check=True, capture_output=True)

            def fingerprint():
                return json.loads(run_main(code_state, [str(project.root), "--json"])[1])

            git("init", "-q")
            project.write("a.py", "x = 1\n")
            git("add", "a.py")
            git("commit", "-qm", "a")
            before = fingerprint()
            project.write("vendor/m.py", "y = 1\n")
            self.assertEqual(fingerprint_value(fingerprint()), fingerprint_value(before))
            git("add", "vendor/m.py")
            git("commit", "-qm", "b")
            self.assertNotEqual(fingerprint_value(fingerprint()), fingerprint_value(before))
        readme = (AUDITS_DIR / "README.md").read_text("utf-8")
        row = next(line for line in readme.splitlines() if line.startswith("| Independent of |"))
        self.assertIn("except one that adds files that were not hashed while untracked", row)

    def test_both_scanners_report_a_key_file(self):
        with TempProject() as project:
            project.write("server.key", "-----BEGIN " + "PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END " + "PRIVATE KEY-----\n")
            _, out = run_main(security, [str(project.root), "--scan-type", "secrets"])
            self.assertIn('"Private Key"', out)
            _, out = run_main(load_audit("pqc_audit"), [str(project.root), "--output", "json"])
            self.assertIn('"PQ115"', out)
        skill = (AUDITS_DIR.parent / "commands" / "redevkit-post-quantum" / "SKILL.md").read_text("utf-8")
        self.assertNotIn("does not read key files", skill)
        self.assertIn("count it once", skill)


def fingerprint_value(state):
    return next(value for value in state.values() if str(value).startswith("sha256:"))


class ReviewOfTheRound(Base):
    """What an independent review of these rules found: each case with the correct code beside it."""

    def test_a_list_of_columns_is_read_in_one_way(self):
        columns = {"dotted": "u.id, ", "case": "case when a then b end, ", "call": "f(x), ", "nested call": "f(g(x), 1) + 2, ", "quoted": '"a", ', "alias": "u.id nome, ",
                   "text": "'a' as b, ", "sum": "a * b, ", "bracket": "(a - b) as c, ", "star": "u.*, "}
        for name, column in columns.items():
            for end in ("(select 1) as z", "(select 1) as z from t", "(o.total - o.discount) as net", "x from t", "?"):
                with self.subTest(name, end=end):
                    begin = time.perf_counter()
                    security.find_sql_injection(f"x = 'select {column * 40}{end}'\n", ".py")
                    self.assertLess(time.perf_counter() - begin, 0.5)
        self.assertEqual(self.scan("a.py", 'q = f"select ' + "u.id, " * 40 + '(o.a - o.b) as net from o where id = {i}"\n')[1][0]["severity"], "critical")

    def test_no_run_of_quotes_is_read_twice(self):
        source = 'import subprocess\nrun(["sh", "-c", ' + '""' * 4000 + "x"
        begin = time.perf_counter()
        security._subprocess_calls(source, source)
        self.assertLess(time.perf_counter() - begin, 1)

    def test_php_exec_of_a_program_the_user_picks(self):
        self.bad("a.php", "exec(escapeshellcmd($_POST['cmd']));", "exec(\"tar -xf \" . escapeshellcmd($_GET['f']));", "exec(escapeshellarg($_GET['cmd']));",
                 'exec(sprintf("%s -l", escapeshellarg($cmd)));', 'exec(implode(" ", array_map("escapeshellarg", $words)));', before="<?php\n")
        self.clean("a.php", 'exec(escapeshellarg(PHP_BINARY) . " -l " . escapeshellarg($f));', before="<?php\n")

    def test_a_list_of_marks_hides_no_value(self):
        for name, query in (("a.js", "db.query(%s);"), ("a.py", "c.execute(%s)")):
            self.bad(name, query % '"INSERT INTO t VALUES (" + userId + ", " + placeholders + ")"', query % '"SELECT * FROM t WHERE a IN (" + ids + ", 1) AND b IN (" + placeholders + ")"')
        self.bad("a.js", "db.query(`INSERT INTO t VALUES (${name + placeholders})`);", "db.query(`INSERT INTO t VALUES (${name || placeholders})`);",
                 'db.query(`INSERT INTO t VALUES (${name || ids.map(() => "?").join(",")})`);')
        self.bad("a.py", 'c.execute(f"INSERT INTO r VALUES ({student.marks})")', 'c.execute(f"INSERT INTO r VALUES ({marks})")', 'c.execute(f"INSERT INTO r VALUES ({benchmark.mark})")',
                 'marks = ",".join("?" * n)\nc.execute(f"INSERT INTO r VALUES ({student.marks})")')

    def test_a_variable_that_holds_only_marks(self):
        built = 'marks = ",".join("?" * n)\n'
        self.clean("a.py", built + 'c.execute(f"INSERT INTO r VALUES ({marks})", row)', 'some = ",".join("?" * n)\nc.execute(f"SELECT * FROM t WHERE id IN ({some})", ids)',
                   'p = f":p{i}"\nq += f" AND id = {p}"')
        self.bad("a.py", 'some = ",".join("?" * n)\nsome = ",".join(ids)\nc.execute(f"SELECT * FROM t WHERE id IN ({some})")',
                 'some = ",".join("?" * n)\ndef f(some):\n    c.execute(f"SELECT * FROM t WHERE id IN ({some})")')
        self.clean("a.php", "$in = str_repeat('?,', count($a) - 1) . '?';\n$sql .= \" AND id IN ($in)\";", "$marks = implode(',', array_fill(0, $n, '?'));\n$sql .= \" AND id IN ($marks)\";",
                   "$p = ':p' . $i;\n$sql .= \" AND id = $p\";", '$sql .= " AND id = " . $this->bind($x);', before="<?php\n")
        self.bad("a.php", "$in = implode(',', $ids);\n$sql .= \" AND id IN ($in)\";", "$in = '?';\n$in = $_GET['x'];\n$sql .= \" AND id IN ($in)\";",
                 "$in = '?';\nfunction f($in) { $sql .= \" AND id IN ($in)\"; }", '$sql .= " AND id = " . $this->getParam("id");', before="<?php\n")

    def test_values_of_the_code_itself(self):
        self.clean("a.rb", 'User.where("status = #{User.statuses[:active]}")', 'User.where("id IN (#{scope.to_sql})")', "User.where(\"d > '#{Date.today}'\")", "User.where(\"d > '#{Time.zone.now - 7.days}'\")",
                   'User.where("id IN (#{ids.map(&:to_i).join(",")})")')
        self.clean("a.py", 'q += f" AND status = {STATUS_ACTIVE}"', "q += f\" AND id IN ({','.join(str(int(i)) for i in ids)})\"", 'q += f" AND id = {i:d}"', 'q += " AND a = %s AND b = %s" % (int(a), int(b))')
        self.clean("a.js", 'q += ` AND a IN (${ids.map(Number).join(",")})`;', "q += ` AND a = ${Number(a) || 0}`;")
        self.bad("a.rb", 'User.where("id = #{record.data[:active]}")')
        self.bad("a.py", "q += f\" AND id IN ({','.join(str(i) for i in ids)})\"", 'q += " AND a = %s AND b = %s" % (int(a), b)')

    def test_one_escape_covers_one_value(self):
        self.bad("a.js", "q += ` AND a = ${db.escape(a) + b}`;", "q += ` AND a = ${parseInt(a) || a}`;", "q += ` AND a = ${escapeHtml(a)}`;")
        self.clean("a.js", "q += ` AND a = ${db.escape(a)}`;")
        self.bad("a.py", 'q += f" AND a = {int(a) + b}"')
        self.bad("a.rb", 'User.where("id = #{params[:quote_id]}")', 'User.where("id = #{row[:quote_id]}")', 'User.where("id = #{connection.quote(a) + b}")')

    def test_a_quoted_word_in_a_sentence_fails_nothing(self):
        for line in ("alert(\"Select 'All' from \" + menu);", 'alert(`Select "Export" from ${menu}`);', "alert(\"Select 'All' as the first from \" + menu);"):
            with self.subTest(line):
                code, found = self.scan("a.js", line + "\n")
                self.assertEqual((code, {f["severity"] for f in found} - {"medium"}), (0, set()))
        self.bad("a.js", 'db.query(`select "id" from users where id = ${id}`);')

    def test_text_that_is_no_query(self):
        self.clean("a.php", '$html .= " OR <a href=\'$url\'>";', "$html .= ' OR <a class=\"x\" href=\"' . $url . '\">';", '$msg .= " AND \'$name\'";', before="<?php\n")
        self.bad("a.php", '$sql .= " AND f(\'$name\')";', '$text .= " AND a<b AND c=\'$name\'";', before="<?php\n")

    def test_the_token_of_a_url_is_not_printed(self):
        token = "glpat-" + "Zq7Kx2mPv4LbN8cRt6Wy"
        with TempProject() as project:
            project.write("requirements.txt", f"git+https://oauth2:{token}@host.example/a.git@main\nb @ git+https://{token}@host.example/b\ngit+ssh://git@host.example/c.git\n")
            project.write("package.json", json.dumps({"dependencies": {"a": f"git+https://x:{token}@host.example/a.git#main", "b": f"https://host.example/b.tgz?access_token={token}"}}))
            for output in ("json", "summary"):
                _, out = run_main(dependencies, [str(project.root), "--output", output])
                self.assertNotIn(token, out)
                self.assertIn("<redacted>@host.example/a.git@main", out)
                self.assertIn("ssh://git@host.example/c.git", out)

    def test_a_token_with_a_thousand_lists_is_no_crash(self):
        deep = base64.urlsafe_b64encode(b"[" * 2900).decode().rstrip("=")
        self.assertEqual(security._supabase_role(deep), "")
        with mock.patch.object(security.json, "loads", side_effect=RecursionError):
            self.assertEqual(security._supabase_role("e30"), "")


class LongLines(unittest.TestCase):
    def test_the_new_rules_read_a_long_line_once(self):
        seeds = {".py": ("select f(a),", "select case when ", 'q += f" AND a = {', 'q += " AND a = %s" % ', " IN ({a", ' IN (%s)" % ",".join('), ".js": ("q += ` AND a = ${`", ' IN (" + ', "cors({origin: (o, cb) => "),
                 ".php": ('$q .= " AND a = $x', "$q = $q . ' AND "), ".rb": ('x.where("#{a}" + \n', 'x.where("a" + b[')}
        for suffix, texts in seeds.items():
            for seed in texts:
                with self.subTest(seed):
                    begin = time.perf_counter()
                    security.find_sql_injection(seed * (60000 // len(seed)), suffix)
                    self.assertLess(time.perf_counter() - begin, 5)


if __name__ == "__main__":
    unittest.main()
