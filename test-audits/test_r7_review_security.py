"""Audit 1.5.2, review of the security fixes: regression tests for ``security_scan.py`` and ``pqc_audit.py``.

F1 and F15 (time on one long line), F2 (validation rules, types and format strings), F3 (name/value pairs),
F4 (``prod.env``), F5 (fallback of an environment variable), F6 (YAML spellings, one ``kind`` per document),
F7 (connection strings), F8 (string forms), F9 (raw SQL after a nested template), F10 (``eval`` in a ternary),
F11 (code in ``messages/``), F12 (``rejectUnauthorized`` that is read), F13 (3DES and TLS 1.0 by their OpenSSL
names), F14 (more files and token prefixes), X1 (where security headers are set).

Every credential here is invented. The ones with a published prefix are joined at run time.
"""
from __future__ import annotations

import json
import time
import unittest

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

security = load_audit("security_scan")
pqc = load_audit("pqc_audit")

P = "S3nha2026"
K = "aB3dE5fG7hJ9"


def write(project, files):
    for rel, text in files.items():
        path = project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))


def scan(files, kind, *args):
    with TempProject() as project:
        write(project, files)
        code, out = run_main(security, [str(project.root), "--scan-type", kind, *args])
    return code, json.loads(out)


def secrets(rel, text):
    """Severity of every secret found, in the order of the file."""
    _, report = scan({rel: text}, "secrets")
    return [f["severity"] for f in sorted(report["scans"]["secrets"]["findings"], key=lambda f: f["line"])]


def patterns(rel, text):
    _, report = scan({rel: text}, "patterns")
    return [(f["line"], f["pattern"]) for f in report["scans"]["code_patterns"]["findings"]]


class Base(unittest.TestCase):
    maxDiff = None

    def each(self, function, cases):
        for rel, text, expected in cases:
            with self.subTest(file=rel, text=text):
                self.assertEqual(function(rel, text), expected)

    def found(self, severity, *cases):
        self.each(secrets, [(rel, text, [severity]) for rel, text in cases])

    def clean(self, *cases):
        self.each(secrets, [(rel, text, []) for rel, text in cases])


class F01F15Time(unittest.TestCase):
    """One line of 1 or 2 MB. Work repeated per match takes minutes here; the limit is wide for a busy machine."""

    LIMIT = 60

    def timed(self, rel, text):
        with TempProject() as project:
            write(project, {rel: text, "index.html": "x"})
            started = time.monotonic()
            found = security.scan_secrets(str(project.root))["findings"]
            code = security.scan_code_patterns(str(project.root))["findings"]
            security.scan_configuration(str(project.root))
            self.assertLess(time.monotonic() - started, self.LIMIT, rel)
        return found, code

    def test_many_secrets_on_one_line(self):
        user = '{"id":%d,"email":"u%d@example.org","password":"u%dpass","address":{"street":"Main St %d","city":"X"}},'
        for size in (1_000_000, 2_000_000):
            count = size // 100
            text = "[" + "".join(user % (i, i, i, i) for i in range(count)) + "{}]"
            with self.subTest(size=len(text)):
                found, _ = self.timed("users.json", text)
                self.assertEqual(len(found), count)

    def test_every_new_rule_on_one_line(self):
        size = 1_000_000
        units = {
            "pairs.json": '{"name":"DB_PASSWORD","value":"S3nha2026"},', "conn.json": '"Server=db;User Id=sa;Password=S3nha2026;",',
            "jwt.json": '"eyJabc.eyJabc.abc",', "cors.json": '"allowCredentials":true,"origin":"a",', "a.js": 'x=process.env.DB_PASSWORD||"S3nha2026";',
            "b.js": "user=a;", "c.js": "a://b?password=", "d.js": "getenv", "e.js": 'a?b.rejectUnauthorized:false,', "a.sh": "export DB_PASSWORD=S3nha2026;",
            "f.ts": "token:a|", "g.ts": "await sql`SELECT ${a}`;", "a.yaml": "{user: app, password: S3nha2026}, ", "b.yaml": "password:\n\n",
            "c.yaml": "---\nkind: Secret\npassword: S3nha2026\n",
        }
        for rel, unit in units.items():
            with self.subTest(rel):
                self.timed(rel, unit * (size // len(unit)))
        with self.subTest("white space after a key"):
            self.timed("spaces.json", '"password":' + " " * size)

    def test_a_long_run_of_directive_marks_in_a_component(self):
        for unit in (":", "v-"):
            with self.subTest(unit):
                self.timed("a.vue", "<template>" + unit * (200_000 // len(unit)) + "</template>")

    def test_a_large_sql_seed(self):
        seed = "".join("INSERT INTO products (id, name) VALUES (%d, 'Product %d');\n" % (i, i) for i in range(17_000))
        for rel, text in (("seed.js", "export const up = `\n%s`;\n" % seed), ("seed.py", 'SQL = f"""\n%s"""\n' % seed),
                          ("line.py", 'SQL = f"%s"\n' % seed.replace("\n", " "))):
            with self.subTest(rel):
                self.assertEqual(self.timed(rel, text)[1], [])

    def test_the_marker_still_covers_its_line_only(self):
        text = 'const password = "%s", token = "%s"; // nosec\nconst dbPassword = "%s";\n' % (P, K, P)
        _, report = scan({"a.js": text}, "secrets")
        self.assertEqual([f["line"] for f in report["scans"]["secrets"]["findings"]], [2])


class F02Descriptions(Base):
    def test_rules_types_and_format_strings_are_no_secret(self):
        self.clean(
            ("app/Http/Requests/StoreUserRequest.php", "<?php\nreturn [\n  'password' => 'required|string|min:8|confirmed',\n  'api_token' => 'nullable|string|max:80',\n];\n"),
            ("a.php", "<?php $rules['password'] = 'required|min:8'; $r = ['password' => 'required|confirmed', 'pass' => 'required|min_length[8]'];\n"),
            ("a.php", "<?php return ['password' => 'min:8', 'token' => 'exists:users,token2', 'api_token' => 'nullable', 'secret' => 'required_with:email|min:12'];\n"),
            ("a.php", "<?php $r = ['password' => 'required|regex:/^(?=.*[a-z])(a|b)[0-9]+$/|confirmed'];\n"),
            ("User.php", "<?php class U { protected $casts = ['password' => 'hashed', 'api_token' => 'encrypted', 'secret' => 'encrypted:array']; }\n"),
            ("schema.js", 'const t = { password: "varchar(255)", token: "string|null", secret: "bytea", accessToken: "string?" };\n'),
            ("schema.json", '{"password": "varchar(255)", "token": "text|null", "secret": "char(32)", "api_key": "string(64)"}'),
            ("a.py", 'x = {"password": "%s", "token": "token=%s"}\nurl(token="Token {key}")\npassword = "pw-{}".format(x)\napi_key = "key-%(name)s"\n'),
            # a type, a column or a rule on its own, that no other rule recognises
            ("schema.js", 'const t = { password: "uint64" };\n'), ("a.php", "<?php $c = ['password' => 'uint64'];\n"),
            ("schema.json", '{"password": "hashed"}'), ("a.js", 'const r = { password: "required_2fa", token: "nullable_1" };\n'),
        )

    def test_a_password_with_the_same_signs_is_found(self):
        self.found("high", ("a.php", "<?php $c = ['password' => 'aB3|xY9|kk'];\n"), ("a.js", 'const password = "string2026";\n'),
                   ("a.js", 'const password = "min8max9x";\n'), (".env", "DB_PASSWORD=aB3%sx{y}\n"))


class F03NameValuePairs(Base):
    def test_pairs(self):
        self.found("high",
                   ("k.yaml", "env:\n  - name: DB_PASSWORD\n    value: \"%s\"\n" % P), ("k.yaml", "- name: DB_PASSWORD # prod\n  value: %s # x\n" % P),
                   ("k.yaml", "- value: %s\n  name: DB_PASSWORD\n" % P), ("k.yaml", 'env:\n  - {name: DB_PASSWORD, value: "%s"}\n' % P),
                   ("values.yaml", "extraEnv:\n  - name: API_TOKEN\n    value: %s\n" % K),
                   ("task.json", '{"environment":[{"name":"DB_PASSWORD","value":"%s"}]}' % P), ("task.json", '{"Value":"%s","Name":"DB_PASSWORD"}' % P),
                   ("t.json", '{"name": "DB_PASSWORD",\n "type": "PLAINTEXT",\n "value": "%s"}' % P),
                   ("c.json", '[{"ParameterKey":"DbPassword","ParameterValue":"%s"}]' % P),
                   ("main.tf", 'environment = [{ name = "DB_PASSWORD", value = "%s" }]\n' % P))
        self.found("medium", ("k.yaml", "- name: DB_PASSWORD\n  value: postgres\n"))

    def test_neighbours(self):
        self.clean(
            ("k.yaml", "env:\n  - name: DB_PASSWORD\n    valueFrom:\n      secretKeyRef:\n        name: db-secret-2024\n        key: password\n  - name: LOG\n    value: debug2024x\n"),
            ("k.yaml", "env:\n  - name: FOO\n    value: abc12345\n  - name: DB_PASSWORD\n    valueFrom: {}\n"),
            ("k.yaml", "env:\n  - name: DB_PASSWORD_FILE\n    value: /run/secrets/pw2024\n  - name: API_TOKEN\n    value: $(OTHER_TOKEN2)\n  - name: DB_PASSWORD\n    value: \"\"\n"),
            ("t.json", '[{"name":"A","value":"abc12345"},{"name":"DB_PASSWORD","valueFrom":"arn:aws:ssm:us-east-1:1:parameter/x"}]'),
            ("p.json", '[{"key":"password","value":"{{password}}"},{"name":"color-token","value":"#1a2b3cff"},{"key":"token","value":"enabled"}]'),
            ("i.json", '[{"key":"password","value":"Contraseña"},{"key":"forgot.password","value":"Forgot password 2?"}]'),
        )


class F04EnvironmentFiles(Base):
    def test_any_env_name(self):
        for rel in ("config/prod.env", "docker.env.local", ".flaskenv", ".env"):
            self.found("high", (rel, "DB_PASSWORD=%s\n" % P))
        self.found("medium", ("prod.env", "DB_PASSWORD=supersecret\n"))

    def test_neighbours(self):
        self.clean(("example.env", "DB_PASSWORD=postgres\n"), ("prod.env.example", "DB_PASSWORD=postgres\n"),
                   ("prod.env", "DB_PASSWORD=${X}\nTOKEN=\nPASSWORD=changeme\n"), ("vite.env.d.ts", "interface E { readonly VITE_TOKEN: string }\n"))


class F05Fallbacks(Base):
    def test_a_password_shaped_fallback_is_high(self):
        self.found("high",
                   ("a.js", 'const JWT_SECRET = process.env.JWT_SECRET || "%s";\n' % K), ("a.ts", 'const s = process.env.JWT_SECRET ?? "%s";\n' % K),
                   ("a.js", 'module.exports = { password: process.env.PW || "%s" };\n' % P), ("a.ts", 'const t = (import.meta.env.VITE_API_KEY || "%s");\n' % K),
                   ("a.py", 'x = os.getenv("SECRET_KEY", "%s")\n' % K), ("a.py", 'x = os.environ.get("DB_PASSWORD", "%s")\n' % P),
                   ("a.py", 'JWT_SECRET = os.environ.get("JWT") or "%s"\n' % K), ("a.py", 'S = config("SECRET_KEY", default="%s")\n' % K),
                   ("a.php", "<?php return ['password' => env('DB_PASSWORD', '%s')];\n" % P), ("a.php", "<?php $p = getenv('DB_PASSWORD') ?: '%s';\n" % P),
                   ("a.php", "<?php $p = $_ENV['DB_PASSWORD'] ?? '%s';\n" % P), ("a.rb", 'k = ENV.fetch("SECRET_KEY_BASE", "%s")\n' % K),
                   ("a.rb", 'k = ENV.fetch("API_KEY") { "%s" }\n' % K), ("a.go", 'p := getEnv("DB_PASSWORD", "%s")\n' % P),
                   ("A.java", 'String p = System.getenv().getOrDefault("DB_PASSWORD", "%s");\n' % P), ("A.java", '@Value("${db.password:%s}") String p;\n' % P),
                   ("application.yml", "password: ${DB_PASSWORD:%s}\n" % P))

    def test_a_word_as_fallback_is_a_development_default(self):
        self.found("medium", ("a.js", 'const s = process.env.JWT_SECRET || "secret";\n'), ("a.py", 'x = os.getenv("API_TOKEN", "supersecret")\n'),
                   ("a.js", "const p = process.env['DB_PASSWORD'] ?? 'postgres';\n"), ("application.yml", "url: x://${U}:${DB_PASSWORD:postgres}@h\n"))

    def test_neighbours(self):
        self.clean(
            ("a.js", 'const a = process.env.JWT_SECRET || ""; const b = process.env.TOKEN_URL || "https://x.example/token2"; const d = process.env.JWT_SECRET || "change-me";\n'),
            ("a.js", 'const u = process.env.DB_USER || "postgres1"; const p = process.env.DB_PASSWORD || other; if (process.env.TOKEN) { "use strict1" }\n'),
            ("a.py", 'a = os.getenv("DB_NAME", "app2024x")\nb = os.getenv("API_KEY", None)\nc = os.environ.get("SECRET_KEY") or make("abc12345")\n'),
            ("a.php", "<?php return ['password' => env('DB_PASSWORD', ''), 'token' => env('T_TOKEN', null), 'name' => env('DB_DATABASE', 'laravel2')];\n"),
            ("a.rb", 'x = ENV.fetch("API_KEY") { raise "missing API_KEY1" }\ny = ENV["DB_PASSWORD"] || ""\n'),
        )


class F06Yaml(Base):
    def test_spellings(self):
        self.found("high", *[("c.yaml", text % P) for text in (
            "password: &dbpw %s\nother: *dbpw\n", 'password: &dbpw "%s"\n', "password: !!str %s\n", "password: |\n  %s\n", "db:\n  password: >-\n    %s\n  user: a\n",
            "password:\n  %s\n", "db: {user: app, password: %s}\n", "users:\n  - password:\n      %s\n    name: x\n")])
        self.found("medium", ("c.yaml", "password: |\n  supersecret\n"))

    def test_the_kind_is_of_one_document(self):
        self.found("high", ("all.yaml", "kind: SealedSecret\nspec: {}\n---\nkind: Secret\nstringData:\n  password: %s\n" % P))
        self.found("medium", ("all.yaml", "kind: ExternalSecret\n---\nkind: ConfigMap\ndata:\n  DB_PASSWORD: supersecret\n"))
        _, report = scan({"all.yaml": "kind: SealedSecret\n---\nkind: Secret\nstringData:\n  password: %s\n" % P}, "secrets")
        self.assertEqual(report["scans"]["secrets"]["findings"][0]["line"], 5)

    def test_neighbours(self):
        self.clean(
            ("v.yaml", "password:\n  S3nha2026\n  and more words\n"), ("v.yaml", "password:\n  *dbpw2024x\n"),  # the value on the next line
            ("v.yaml", "password:\n  type: string1\n  min: 8\ntoken:\n  - abc12345\nsecret:\n  enabled: true1\n"),
            ("v.yaml", "password: *dbpw2024\ntoken: &tok ${X}\nsecret: !Ref Secret2024\npassword: |\n  line one has words\n  line two 2024\n"),
            ("v.yaml", 'password: {type: string, minLength: 8}\nx: {password: string, token: $ref}\ny: {{ .Values.password }}\nz: "{{ .Values.auth.password2 }}"\n'),
            ("v.yaml", "description: |\n  Set the {user, password: value} pair\n  password:\n    see the manual, section2\n"),
            ("s.yaml", "kind: SealedSecret\nspec:\n  encryptedData:\n    password: AgBy3i4OJSWK1invented2\n---\nkind: ConfigMap\ndata:\n  LOG: debug\n"),
        )


class F07ConnectionStrings(Base):
    def test_passwords(self):
        ado = "Server=db;Database=app;User Id=sa;Password=%s;" % P
        self.found("critical", (".env", "DATABASE_URL=sqlserver://sa:%s@db:1433\n" % P))
        self.found("high", ("appsettings.json", json.dumps({"ConnectionStrings": {"Default": ado}})), (".env", "ConnectionStrings__Default=%s\n" % ado),
                   ("a.js", 'const c = "%s";\n' % ado), ("c.json", '{"c":"Password=%s;Server=db"}' % P),
                   ("a.properties", "u=jdbc:mysql://db/app?user=app&password=%s\n" % P), ("a.properties", "u=jdbc:sqlserver://h;user=sa;password=%s;x=1\n" % P),
                   (".env", "AMQP_URL=amqp://app:%s@mq:5672\n" % P), (".env", "MAIL_URL=smtp://app:%s@mail:587\n" % P),
                   (".env", "REPO=https://bob:%s@git.example.org/x.git\n" % P), ("a.go", 'd := "host=localhost user=pg password=%s dbname=x"\n' % P),
                   ("a.go", 'd := "root:%s@tcp(127.0.0.1:3306)/db"\n' % P))
        self.found("medium", ("a.js", 'const u = "amqp://guest:guest@localhost";\n'))

    def test_the_password_is_not_printed(self):
        _, report = scan({"c.json": '{"c":"Server=db;User Id=sa;Password=%s"}' % P}, "secrets")
        self.assertNotIn(P[-4:], json.dumps(report["scans"]["secrets"]["findings"]))

    def test_neighbours(self):
        self.clean(
            ("a.js", 'fetch("https://a.example:8080/x@y"); const s = "https://unpkg.com/react@18.2:x@1"; const g = "https://${user}:${pass}@h/x";\n'),
            ("a.js", 'const h = "https://user:pass@example.com"; const k = "https://user:hunter2x@example.com"; const v = "http://[::1]:3000/@fs";\n'),
            ("a.js", 'x = `amqp://${u}:${p}@h`; y = "amqp://%s:%s@h"; z = "smtp://<user>:<pass1>@host";\n'),
            ("a.js", "var user=e;if(a){password=t.value2;f()}host=b;password=getPassword(c1);\n"),
            ("appsettings.json", '{"A":"Server=db;Trusted_Connection=True;","B":"Server=db;User Id=sa;Password=${DB_PASSWORD1};","C":"Server=.;User Id=sa;Password=yourStrong(!)Password1;"}'),
            ("a.go", 'package main\nvar d = fmt.Sprintf("host=%s user=%s password=%s dbname=%s", h, u, p, n)\nvar e = fmt.Sprintf("%s:%s@tcp(%s)/x", u, p, h)\n'),
            ("a.properties", "u=jdbc:mysql://db/app?user=${U}&password=${P1}\n"),
        )


class F08StringForms(Base):
    def test_forms(self):
        self.found("high", ("a.js", "const password = `%s`;\n" % P), ("a.go", "password := `%s`\n" % P), ("a.go", 'const password string = "%s"\n' % P),
                   ("a.go", 'var jwtSecret = []byte("%s")\n' % K), ("a.py", 'SECRET_KEY = b"%s"\n' % K), ("a.py", 'password = r"%s"\n' % P),
                   ("a.py", 'password = """%s"""\n' % P), ("a.py", 'password = (\n    "%s"\n)\n' % P), ("a.py", 'password: Optional[str] = "%s"\n' % P),
                   ("a.toml", 'password = """%s"""\n' % P), ("a.ts", 'const password: string | undefined = "%s";\n' % P),
                   ("a.ts", 'private readonly token?: Foo.Bar = "%s";\n' % K))

    def test_neighbours(self):
        self.clean(
            ("a.js", 'const token = `${a}-b1c2d3e4`; const password = `Enter your password 1`;\n'),
            ("a.py", 'password = """\nmulti 1\n"""\npassword = b""\ndef f(password: Optional[str] = None, user="admin1234"): pass\n'),
            ("a.ts", 'function f(password: string, name = "admin12345") {}\nconst token: Token = make("abc12345");\ntype A = { password: string; b: "x1234567" }\n'),
            ("a.go", 'package main\nvar token string = os.Getenv("X1")\nvar secret = []byte(os.Getenv("SECRET2"))\n'),
            ("a.rb", "password = `openssl rand -hex 12`\n"),
        )


class F09F10F12Code(Base):
    def test_raw_sql_after_a_nested_template(self):
        name = "SQL template literal interpolation"
        self.each(patterns, [
            ("a.js", "await sql`SELECT * FROM t ${c ? sql`WHERE a = ${a}` : sql``} ORDER BY ${sql.raw(req.query.sort)}`;\n", [(1, name)]),
            ("a.js", "await sql`SELECT * FROM t ORDER BY ${c ? sql.raw(x) : sql``}`;\n", [(1, name)]),
            ("a.js", "await sql`SELECT * FROM t ${f({a: '}`'})} ${sql.unsafe(x)}`;\n", [(1, name)]),
            # after the end of a tagged template, and in a plain one beside it
            ("a.js", "await sql`SELECT * FROM t WHERE a = ${a}`; q(`SELECT * FROM t WHERE b = ${b}`);\n", [(1, name)]),
            ("a.js", "await sql`SELECT * FROM t WHERE a = ${a}`; sql.raw(x);\n", []),
            ("a.js", "await sql`SELECT * FROM t ${c ? sql`WHERE a = ${a}` : sql``} AND x IN (SELECT y FROM z WHERE w = ${w})`;\n", []),
            ("a.js", 'await sql`SELECT * FROM t ORDER BY a ${asc ? sql.raw( "ASC") : sql.raw(`DESC`)}`;\n', []),
        ])

    def test_a_call_in_a_ternary_is_no_declaration(self):
        self.each(patterns, [
            ("a.js", "const x = cond ?\n  eval(code) : fallback;\n", [(2, "eval() usage")]),
            ("a.ts", "const x = cond ?\n  exec(cmd) : other\n", [(2, "exec() usage")]),
            ("a.ts", "interface Db {\n  exec(): Promise<void>;\n  exec(): Result\n  exec(): number\n}\n", []),
        ])

    def test_an_option_that_is_read(self):
        name = "SSL verification disabled"
        self.each(patterns, [
            ("a.js", "const o = { strictSsl: secure ? !!options.rejectUnauthorized : false };\n", []),
            ("a.js", "const o = { strictSsl: secure ? rejectUnauthorized : false };\n", []),
            ("a.js", "const o = { a: 1, rejectUnauthorized: false };\n", [(1, name)]),
            ("a.js", "const o = {\n  rejectUnauthorized: false,\n};\noptions.rejectUnauthorized = false;\n", [(2, name), (4, name)]),
            ("a.js", 'const o = { "rejectUnauthorized": false };\no["rejectUnauthorized"] = false;\n', [(1, name), (2, name)]),
            ("a.rb", "Client.new(rejectUnauthorized: false)\n", [(1, name)]),
        ])


class F11TranslationFiles(Base):
    def test_code_is_no_translation_file(self):
        for rel in ("src/messages/kafka.js", "src/it.ts", "src/no.js", "src/lang/config.js", "src/i18n/index.ts"):
            self.found("high", (rel, 'export const password = "supersecret";\n'))

    def test_translations_in_code_and_data(self):
        self.clean(("src/locales/pt-BR.ts", 'export default { password: "palavrachave" };\n'), ("lang/de/auth.php", "<?php return ['password' => 'geheimeswort'];\n"),
                   ("src/messages.ts", 'export const m = { password: "Geheimwort" };\n'), ("messages/de.json", '{"password": "geheimeswort"}'),
                   ("src/it.json", '{"password": "parolachiave"}'))


class F14FilesAndTokens(Base):
    def test_files(self):
        self.found("high", ("Dockerfile", "FROM node\nENV A=1 \\\n    DB_PASSWORD=%s \\\n    B=2\n" % P), ("Dockerfile", "ENV DB_PASSWORD %s\n" % P),
                   ("api.dockerfile", 'ARG API_KEY="%s"\n' % K), ("prod.tfvars", 'db_password = "%s"\n' % P), ("main.tf", 'x "y" "z" {\n  password = "%s"\n}\n' % P),
                   ("deploy.sh", "export DB_PASSWORD=%s\n" % P), ("deploy.sh", "DB_PASSWORD=%s npm start\n" % P), (".npmrc", "//r.example/:_authToken=%sx9\n" % K),
                   (".env", ("DB_PASSWORD=%s\r\n" % P).encode("utf-16")))
        self.found("medium", ("a.sh", "PGPASSWORD=postgres psql\n"), ("t.tfvars", 'db_password = "postgres"\n'))

    def test_neighbours_in_files(self):
        self.clean(
            ("a.sh", 'export DB_PASSWORD="abc$SUFFIX1x"\nexport API_TOKEN=abc$SUFFIX1x\n'), ("Dockerfile", "ENV DB_PASSWORD=abc$SUFFIX1x\n"),
            (".env", "GOOGLE_APPLICATION_CREDENTIALS=service-account-1.json\n"),
            ("a.sh", 'export DB_PASSWORD="$1"\nTOKEN=$(cat /run/token1)\nPASSWORD="${X:-}"\nTOKEN="${A}:${B1}x2"\nPASS="\\033[0;32mPASS1\\033[0m"\nAPI_KEY=`cat key1`\nPASS=$((PASS+1))\necho "${TOKEN:0:8}"\n'),
            ("Dockerfile", "FROM node:20\nARG NPM_TOKEN\nENV NODE_ENV=production DB_PASSWORD=$DB_PASSWORD1\nENV API_KEY=${API_KEY2}\nENV PASSWORD_FILE=/run/secrets/x1\nARG SECRET_KEY_BASE=dummy\n"),
            (".npmrc", "//registry.npmjs.org/:_authToken=${NPM_TOKEN}\nregistry=https://r.example\n"),
            ("main.tf", 'variable "db_password" {\n  type = string\n}\nx "y" "z" {\n  password = var.db_password\n  secret = "my-app-secret-2024"\n  password = "${random_password.db2.result}"\n}\n'),
        )

    def test_published_prefixes(self):
        body = "aB3dE5fG7hJ9kLmN2pQ4rS6tU8vW0xY2zA4bC6dE8fG"
        cases = [("critical", "sk-" + "proj-" + body), ("critical", "sk-" + "ant-api03-" + body), ("critical", "SG" + "." + body[:22] + "." + body),
                 ("critical", "gl" + "pat-" + body[:20]), ("critical", "npm" + "_" + body[:36]), ("high", "whsec" + "_" + body[:32]),
                 ("high", "https://hooks.slack" + ".com/services/T0AB1/B0AB1/" + body[:24]), ("medium", "AI" + "za" + body[:35])]
        for severity, token in cases:
            self.found(severity, ("a.js", 'const x = "%s";\n' % token), (".env", "SERVICE=%s\n" % token))

    def test_masked_tokens_and_look_alikes(self):
        x = "x" * 40
        self.clean(("a.js", 'const a = "sk-' + 'proj-%s"; const b = "sk-' % x + 'ant-..."; const c = "https://hooks.slack' + '.com/services/T000/B000/%s";\n' % ("X" * 24)),
                   ("a.js", 'const a = "task-project-aaaaaaaaaaaaaaaaaaaaaaaaaaaa"; const n = "npm_config_registry_default_value_abcdefghij_klmnop"; const z = "SG.UTF";\n'))

    def test_the_limits_of_the_readme_are_true(self):
        readme = (AUDITS_DIR / "README.md").read_text("utf-8")
        limits = readme[readme.index("Limits of the secret scan"):readme.index("**Accepted value.**")]
        for word in ("`.pem`", "C#", "XML", "`pqc_audit.py`", "Markdown"):
            self.assertIn(word, limits)
        for rel, text in (("server.key", "-----BEGIN PRIVATE KEY-----\nMII\n"), ("web.xml", "<password>%s</password>\n" % P), ("A.cs", 'string password = "%s";\n' % P)):
            self.assertEqual(scan({rel: text}, "secrets")[0], 3, rel)  # nothing read


class F13PostQuantum(unittest.TestCase):
    def rules(self, rel, text):
        with TempProject() as project:
            write(project, {rel: text})
            _, out = run_main(pqc, [str(project.root), "--output", "json"])
        return {f["rule"] for f in json.loads(out)["findings"]}

    def test_openssl_names(self):
        for rule, rel, text in (
            ("PQ112", "nginx.conf", 'ssl_ciphers "DES-CBC3-SHA:!RC4";\n'), ("PQ112", "nginx.conf", 'ssl_ciphers "ECDHE-RSA-DES-CBC3-SHA";\n'),
            ("PQ112", "a.go", "package main\nvar c = []uint16{tls.TLS_RSA_WITH_3DES_EDE_CBC_SHA}\n"),
            ("PQ112", "a.go", "package main\nvar c = []uint16{tls.TLS_RSA_WITH_RC4_128_SHA}\n"),
            ("PQ201", "a.js", 'const o = { secureProtocol: "TLSv1_method" };\n'), ("PQ201", "a.js", 'const o = { secureProtocol: "TLSv1_1_client_method" };\n'),
            ("PQ201", "a.py", "ctx = ssl.SSLContext(ssl.PROTOCOL_SSLv3)\n"),
        ):
            with self.subTest(text):
                self.assertIn(rule, self.rules(rel, text))

    def test_the_line_after_a_comment_of_several_lines(self):
        with TempProject() as project:
            write(project, {"a.xml": '<a>\n<!-- one\ntwo\nthree -->\n<b v="x"/>\n<c ssl="TLSv1"/>\n</a>\n'})
            _, out = run_main(pqc, [str(project.root), "--output", "json"])
        self.assertEqual([(f["rule"], f["line"]) for f in json.loads(out)["findings"]], [("PQ201", 6)])

    def test_neighbours(self):
        for rule, rel, text in (
            ("PQ112", "nginx.conf", 'ssl_ciphers "HIGH:!DES-CBC3-SHA:!3DES:!RC4";\n'), ("PQ201", "a.js", 'const o = { secureProtocol: "TLSv1_2_method" };\n'),
            ("PQ201", "a.js", 'const o = { secureProtocol: "SSLv23_method" };\n'), ("PQ201", "a.py", "ctx = ssl.SSLContext(ssl.PROTOCOL_SSLv23)\n"),
            ("PQ112", "a.properties", "jdk.tls.disabledAlgorithms=SSLv3, TLS_RSA_WITH_3DES_EDE_CBC_SHA\n"),
        ):
            with self.subTest(text):
                self.assertNotIn(rule, self.rules(rel, text))


EXPRESS = {"package.json": '{"dependencies": {"express": "5", "helmet": "8"}}'}
STATIC = {"index.html": "<!doctype html>"}
NEXT = {"package.json": '{"dependencies": {"next": "16"}}'}


class X1SecurityHeaders(unittest.TestCase):
    def check(self, expected, base, *cases):
        for files in cases:
            with self.subTest(files):
                _, report = scan({**base, **files}, "config")
                result = report["scans"]["configuration"]
                self.assertIs(result["checks"]["security_headers_config"], expected)
                self.assertEqual(any("security-header" in f["issue"] for f in result["findings"]), not expected)

    def test_middleware_packages_and_headers_set_by_hand(self):
        self.check(True, EXPRESS, {"app.js": 'const helmet = require("helmet");\napp.use(helmet());\n'}, {"app.js": 'app.use(require("helmet")());\n'},
                   {"src/app.ts": 'import helmet from "helmet";\napp.use(helmet());\n'}, {"s.js": "import helmet from '@fastify/helmet';\nawait app.register(helmet);\n"},
                   {"s.js": "const helmet = require('koa-helmet');\napp.use(helmet());\n"}, {"s.ts": "import { secureHeaders } from 'hono/secure-headers';\napp.use(secureHeaders());\n"},
                   {"s.js": 'app.use((q, r, n) => { r.setHeader("X-Frame-Options", "DENY"); n(); });\n'}, {"s.js": "res.set({ 'Content-Security-Policy': csp });\n"})

    def test_hosts_servers_and_pages(self):
        header = "X-Frame-Options"
        self.check(True, STATIC, {"public/_headers": "/*\n  %s: DENY\n" % header}, {"netlify.toml": '[[headers]]\n  for = "/*"\n  [headers.values]\n    %s = "DENY"\n' % header},
                   {"vercel.json": '{"headers":[{"source":"/(.*)","headers":[{"key":"%s","value":"DENY"}]}]}' % header},
                   {"staticwebapp.config.json": '{"globalHeaders":{"%s":"DENY"}}' % header}, {"nginx.conf": "add_header %s DENY;\n" % header},
                   {"docker/default.conf": "add_header %s DENY;\n" % header}, {"nginx/default.conf.template": "add_header %s DENY;\n" % header},
                   {".htaccess": 'Header set %s "DENY"\n' % header}, {"Caddyfile": "header {\n  %s DENY\n}\n" % header},
                   {"web.config": '<add name="%s" value="DENY"/>\n' % header}, {"traefik.yml": "headers:\n  stsSeconds: 31536000\n"},
                   {"index.html": "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'\">"})

    def test_frameworks(self):
        self.check(True, STATIC, {"app/settings.py": "MIDDLEWARE = [\n 'django.middleware.security.SecurityMiddleware',\n]\n"},
                   {"config/application.rb": "module A\n class Application < Rails::Application\n end\nend\n"},
                   {"app/Http/Middleware/H.php": "<?php class H { function handle($r, $n) { $x = $n($r); $x->headers->set('X-Frame-Options', 'DENY'); return $x; } }\n"},
                   {"src/Sec.java": "class Sec { SecurityFilterChain f(HttpSecurity h) { return h.build(); } }\n"},
                   {"pom.xml": "<artifactId>spring-boot-starter-security</artifactId>\n"}, {"Program.cs": "app.UseHsts();\n"}, {"Program.cs": "app.UseSecurityHeaders();\n"},
                   {"main.go": 'package main\nfunc f() { w.Header().Set("X-Frame-Options", "DENY") }\n'},
                   {"package.json": '{"dependencies": {"nuxt": "4", "nuxt-security": "2"}}',
                    "nuxt.config.ts": "export default defineNuxtConfig({ modules: ['nuxt-security'] });\n"})

    def test_next(self):
        inline = 'export default { async headers() { return [{ source: "/(.*)", headers: [{ key: "X-Frame-Options", value: "DENY" }] }] } }\n'
        module = 'export const securityHeaders = [{ key: "X-Frame-Options", value: "DENY" }];\n'
        self.check(True, NEXT, {"next.config.ts": inline},
                   {"next.config.ts": 'import { securityHeaders } from "./config/security-headers";\nexport default {};\n', "config/security-headers.ts": module})
        self.check(False, NEXT, {"next.config.ts": "export default {};\n", "config/security-headers.ts": module},
                   {"config/security-headers.ts": module})  # Next.js known by its dependency only

    def test_a_header_that_is_not_set(self):
        self.check(False, EXPRESS, {}, {"app.js": '// const helmet = require("helmet"); app.use(helmet());\n'}, {"app.js": 'const helmet = require("helmet");\napp.listen(1);\n'},
                   {"test/app.test.js": 'const helmet = require("helmet"); app.use(helmet());\n'},
                   {"s.js": 'const v = req.headers["x-frame-options"]; res.removeHeader("X-Frame-Options"); check(["Content-Security-Policy", "x"]);\n'})
        self.check(False, STATIC, {"_headers": "/*\n  Cache-Control: no-store\n# X-Frame-Options: DENY\n"}, {"nginx.conf": "# add_header X-Frame-Options DENY;\nproxy_hide_header X-Frame-Options;\n"},
                   {".htaccess": "Header unset X-Frame-Options\n"}, {"Caddyfile": "header -X-Frame-Options\n"}, {"openapi.yaml": "headers:\n  X-Frame-Options: {}\n"},
                   {"index.html": '<!-- <meta http-equiv="Content-Security-Policy" content="x"> -->'}, {".github/workflows/ci.yml": "run: curl -I x | grep X-Frame-Options\n"},
                   {"S.java": "class S { SecurityFilterChain f(HttpSecurity h) { return h.headers(x -> x.disable()).build(); } }\n"})

    def test_a_public_asset_rule_in_headers_is_no_cors_finding(self):
        code, report = scan({**STATIC, "_headers": "/fonts/*\n  Access-Control-Allow-Origin: *\n/*\n  X-Frame-Options: DENY\n"}, "config")
        self.assertEqual((code, report["summary"]["total_findings"]), (0, 0))

    def test_credentials_with_a_wildcard(self):
        for text, issues in (('{"allowCredentials": true, "origin": "*"}', ["Credentials with wildcard CORS"]), ('{"allowCredentials": true,\n "origin": "*"}', []),
                             ('{"origin": "*", "allowCredentials": true}', [])):
            with self.subTest(text):
                _, report = scan({"cors.json": text}, "config")
                self.assertEqual([f["issue"] for f in report["scans"]["configuration"]["findings"]], issues)


if __name__ == "__main__":
    unittest.main()
