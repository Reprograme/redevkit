"""Audit 1.5.2, slice sec-scan: regression tests for ``security_scan.py``.

AUI-01 (secrets in JSON, .env, YAML, INI and dictionaries), AUI-02 (SQL built in PHP, Ruby, Go, Java),
AUI-04 (tagged templates), AUI-05 (false secrets), AUI-17 (more sinks and extensions), AUI-18 (false
exec/verify/yaml.load findings), AUI-19 (regular expression literals), AUI-20 (lock files), AUI-21
(CORS over two lines), AUI-44 (masked snippets), NOVO-03 (exception markers).

Every secret here is invented. The ones with a published prefix are joined at run time, so no file of the
repository looks like it holds one.
"""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

security = load_audit("security_scan")
dependencies = load_audit("dependency_analyzer")

KEY = "sk9fFAKEinvented0000abcd1234"
PASSWORD = "S3nhaForte!2026"
PASSWORD2 = "S3nhaForte2026"
AZURE_KEY = "aB3d" * 21 + "ab=="


def scan(files, *args):
    """(exit code, report) of the real command on a project with these files."""
    with TempProject() as project:
        for rel, text in files.items():
            path = project.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        code, out = run_main(security, [str(project.root), *args])
    return code, json.loads(out)


def graded(rel, text):
    """(type, severity) of every secret found; the exit code must follow from the severities."""
    code, report = scan({rel: text}, "--scan-type", "secrets")
    found = [(f["type"], f["severity"]) for f in report["scans"]["secrets"]["findings"]]
    assert code == (1 if any(severity in ("high", "critical") for _, severity in found) else 0), (code, found)
    assert (report["summary"]["overall_status"] == "[OK] SECURE") == (not found), found
    return found


def secrets(rel, text):
    """Types of the secrets found, none of them below ``high``."""
    found = graded(rel, text)
    assert all(severity != "medium" for _, severity in found), found
    return [kind for kind, _ in found]


def patterns(rel, text):
    _, report = scan({rel: text}, "--scan-type", "patterns")
    return [(f["line"], f["pattern"]) for f in report["scans"]["code_patterns"]["findings"]]


class Base(unittest.TestCase):
    maxDiff = None

    def each(self, function, cases):
        for rel, text, expected in cases:
            with self.subTest(file=rel, text=text):
                self.assertEqual(function(rel, text), expected)


class Aui01SecretsInConfigurationFormats(Base):
    def test_secrets_the_scanner_called_secure(self):
        self.each(secrets, [
            ("config.json", '{"api_key": "%s", "password": "%s"}' % (KEY, PASSWORD), ["API Key", "Password"]),
            (".env", "API_KEY=%s\n" % KEY, ["API Key"]),
            (".env", "DB_PASSWORD=%s\n" % PASSWORD, ["Password"]),
            (".env", "AWS_SECRET_ACCESS_KEY=wJalrFAKEinventedFAKEinvented0000000000\n", ["AWS Secret"]),
            (".env.production", "JWT_SECRET=inventedFAKEjwtsecret1234567890\n", ["Secret"]),
            ("config.yaml", "db:\n  password: %s\n" % PASSWORD2, ["Password"]),
            ("app.ini", "[db]\npassword = %s\n" % PASSWORD2, ["Password"]),
            ("settings.py", 'CONFIG = {"password": "%s", "api_key": "%s"}\n' % (PASSWORD, KEY), ["Password", "API Key"]),
            ("cfg.js", 'module.exports = { "password": "%s", "apiKey": "%s" };\n' % (PASSWORD, KEY), ["Password", "API Key"]),
            ("auth.js", "const clientSecret = 'inventedFAKEsecret1234567890';\n", ["Secret"]),
            # neighbours of the same formats
            (".env", "\ufeffexport DB_PASS='x'\nexport DB_PASS=%s # prod\n" % PASSWORD2, ["Password"]),
            (".env", "API_KEY = %s\n" % KEY, ["API Key"]),
            (".env", "SMTP_PASSWORD=ab#12cdEF\n", ["Password"]),
            (".env", "DB_PASSWORD=$ecret2026\n", ["Password"]),
            (".env", "ADMIN_PASSWORD=/aB3dE5fG7hJ9kLmN2pQ4rS6tU8+x=\n", ["Password"]),
            (".env", "API_TOKEN=kJhGfDsAqWeRtYuIoP\n", ["Token"]),
            (".env", "DB_PASSWORD=Sup3rS3cret!\n", ["Password"]),
            (".env", "DB_PASSWORD=${X:-%s}\n" % PASSWORD2, ["Password"]),
            ("cfg.js", 'const password = "${X:-%s}";\n' % PASSWORD2, ["Password"]),
            ("config.json", '{"password":\n  "%s"}' % PASSWORD, ["Password"]),
            ("docker-compose.yml", "services:\n  db:\n    environment:\n      - POSTGRES_PASSWORD=%s\n" % PASSWORD2, ["Password"]),
            ("docker-compose.yml", 'services:\n  db:\n    environment:\n      - "POSTGRES_PASSWORD=%s"\n' % PASSWORD2, ["Password"]),
            ("docker-compose.yml", "environment:\n  DB_PASSWORD: ${DB_PASSWORD:-%s}\n" % PASSWORD2, ["Password"]),
            ("docker-compose.yml", "environment:\n  JWT_SECRET: my-super-secret-key-2024\n", ["Secret"]),
            ("application.properties", "spring.datasource.password=%s\n" % PASSWORD2, ["Password"]),
            ("cfg.py", 'os.environ["DB_PASSWORD"] = "%s"\n' % PASSWORD, ["Password"]),
            ("config.php", "<?php return ['password' => '%s'];\n" % PASSWORD, ["Password"]),
            ("wp-config.php", "<?php define( 'DB_PASSWORD', '%s' );\n" % PASSWORD, ["Password"]),
            ("main.go", 'package main\nfunc f() { password := "%s" }\n' % PASSWORD, ["Password"]),
            ("cfg.ts", 'const password: string = "%s";\n' % PASSWORD, ["Password"]),
            ("settings.py", "SECRET_KEY = 'x7k2m9invented0q8w5'\n", ["Secret"]),
        ])

    def test_secrets_it_already_found(self):
        self.each(secrets, [
            (".env", 'API_KEY="%s"\nDB_PASSWORD="%s"\n' % (KEY, PASSWORD), ["API Key", "Password"]),
            ("config.yaml", 'db:\n  password: "%s"\n' % PASSWORD2, ["Password"]),
            ("config.toml", '[db]\npassword = "%s"\n' % PASSWORD2, ["Password"]),
            ("cfg.js", 'const apiKey = "%s";\n' % KEY, ["API Key"]),
            ("cfg.js", 'const password = "correct-horse-battery-staple";\n', ["Password"]),
            ("cfg.js", 'const password = "hunterhunter";\nconst db = { password: "secret" };\n', ["Password", "Password"]),
            ("cfg.js", 'const k = "AKIA' + 'ABCDEFGHIJKLMNOP";\n', ["AWS Access Key"]),
            ("cfg.js", 'const u = "postgres://u:senha@host/db";\n', ["Database Connection String"]),
        ])

    def test_values_that_are_not_secrets(self):
        clean = [
            (".env", "TOKEN=${TOKEN}\nDB_PASSWORD=$DB_PASS\nAPI_KEY=\nJWT_SECRET=\"\"\n"),
            (".env", "PASSWORD=changeme\nJWT_SECRET=your-secret-key-2024\nAPI_KEY=xxxxxxxxxxxx\nTOKEN=<token-2024-here>\n"),
            (".env", "TLS_PRIVATE_KEY=/etc/ssl/private/site2026.key\nGOOGLE_APPLICATION_CREDENTIALS=./service-account-1.json\n"),
            (".env", "PASSWORD_MIN_LENGTH=12\nTOKEN_URL=https://a.example/oauth2/token\nPWD=/home/app2/site\n"),
            ("ci.yml", "env:\n  token: ${{ secrets.X }}\n"),
            ("ci.yml", "permissions:\n  id-token: write\n"),
            ("k8s.yaml", "spec:\n  secretName: tls-2026-cert\n"),
            ("stack.yml", "Password: !Ref DbPassword2\nToken: !vault |\n  abc\nsecret: *anchor2026\npassword: |\n  x\n"),
            ("sealed.yaml", "apiVersion: bitnami.com/v1alpha1\nkind: SealedSecret\nspec:\n  encryptedData:\n    password: AgBy3i4OJSWK1invented2\n"),
            ("secrets.yaml", "password: ENC[AES256_GCM,data:inv3nted,type:str]\n"),
            ("es.json", '{"password": "Contraseña", "token": "Identificador", "api_key": "Clave de API"}'),
            ("locales/fi/auth.json", '{"password": "käyttäjän", "resetPassword": "vaihdasalasana", "newPassword": "Uusi*salasana"}'),
            ("lang/zh-CN.yaml", "tfa_secret: 2FA密钥设置说明\n"),
            ("a.rb", 'INDIFFERENT_ACCESS_KEY = "_hash_with_indifferent_access"\n'),
            ("openapi.json", '{"properties": {"password": "string", "token": "string", "secret": "required"}}'),
            ("package-lock.json", '{"packages": {"x": {"dependencies": {"csrf-token": "^2.1.0-beta.1"}}}}'),
            ("pnpm-lock.yaml", "packages:\n  generate-password: a1b2c3d4e5\n"),
            # the false positives of the first proposed fix
            ("package.json", '{"dependencies": {"generate-password": "^1.7.1", "csrf-token": "^2.1.0-beta.1",'
                             ' "check-password-strength": ">=2.0.10", "my-token": "npm:@scope/token@1.2.3",'
                             ' "x-password": "1.x||2.x", "y-token": "github:org/repo#abc123"}}'),
            ("pubspec.yaml", "dependencies:\n  flutter_password: ^1.7.1\n"),
            ("values.yaml", "auth:\n  existingSecret: postgres-credentials-v2\n  tlsSecret: wildcard-tls-2026\n"),
            ("values.yaml", 'auth:\n  existingSecret: "app-secret-7f9c4b"\n  secret: "postgres-credentials-v2"\n'),
            ("docker-compose.yml", "services:\n  db:\n    environment:\n      POSTGRES_PASSWORD_FILE: /run/secrets/pw1\n"
                                   "      POSTGRES_PASSWORD: ${DB_PASSWORD}\n      MYSQL_PASSWORD: ${PW:?set it 1st}\n"),
            ("config.json", '{"api_key": "OPENAI_API_KEY", "password": "%DB_PASSWORD%", "token": "{{ token2 }}"}'),
            ("routes.json", '{"resetPassword": "/reset-password/v2", "token": "https://a.example/v2/token"}'),
            ("tokenizer.json", '{"eos_token": "<|im_end_2|>", "unk_token": "[UNK_100]"}'),
            ("messages.json", '{"Invalid token": "Token2invalido"}'),
        ]
        self.each(secrets, [(rel, text, []) for rel, text in clean])

    def test_a_word_as_credential_of_a_configuration_file_is_medium(self):
        password, token, secret, key = (
            [("Password", "medium")], [("Token", "medium")], [("Secret", "medium")], [("API Key", "medium")])
        self.each(graded, [
            # "[OK] SECURE" before: the same value was found only between quotes
            (".env", "DB_PASSWORD=supersecret\n", password),
            (".env", "API_TOKEN=hunter2\n", token),
            (".env", "JWT_SECRET=mysecretkey\n", secret),
            (".env", "SECRET_KEY=django-insecure-abc\n", secret),
            (".env", "DB_PASSWORD=correct-horse-battery\n", password),
            ("config.yml", "db:\n  password: correcthorse\n", password),
            ("docker-compose.yml", "services:\n  db:\n    environment:\n      POSTGRES_PASSWORD: postgres\n", password),
            # the same rule in every format and spelling
            (".env", "DB_PASSWORD=supersecret # local\n", password),
            (".env", "export MYSQL_ROOT_PASSWORD=root\n", password),
            (".env", "DB_PASS=admin\n", password),
            (".env", "DB_PASSWORD=password\nJWT_SECRET=secret\n", password + secret),
            (".env", "API_KEY=mydevkey\n", key),
            (".env", "MINIO_ACCESS_KEY=minioadmin\n", secret),
            (".env", "AWS_SECRET_ACCESS_KEY=minioadmin\n", [("AWS Secret", "medium")]),
            (".env.production", 'DB_PASSWORD="supersecret"\n', password),
            ("app.ini", "[db]\npassword = supersecret\n", password),
            ("app.conf", "db.password = supersecret\n", password),
            ("application.properties", "spring.datasource.password=supersecret\n", password),
            ("config.toml", '[db]\npassword = "supersecret"\n', password),
            ("config.yml", 'db:\n  password: "supersecret"\n  passwd: letmein\n', password + password),
            ("config.yml", "oauth:\n  client_secret: supersecret\n  clientSecret: my-app-secret\n", secret + secret),
            ("config.yml", "api:\n  token: my-token-2024\n", token),
            ("docker-compose.yml", "environment:\n  - POSTGRES_PASSWORD=postgres\n", password),
            ("docker-compose.yml", "environment:\n  DB_PASSWORD: ${DB_PASSWORD:-postgres}\n", password),
            ("config.json", '{"password": "supersecret"}', password),
            ("config.json", '{"password": "hunterhunter"}', password),
            # in code the assignment itself says what the word is
            ("app.py", 'DB_PASSWORD = "supersecret"\n', [("Password", "high")]),
            ("app.py", 'cfg = {"password": "supersecret"}\n', [("Password", "high")]),
            ("app.py", 'postgres_password = "postgres"\n', [("Password", "high")]),
        ])

    def test_words_that_are_no_credential(self):
        clean = [
            (".env", "DB_PASSWORD=\nAPI_TOKEN=changeme\nJWT_SECRET=your-secret\nSECRET_KEY=<secret>\nTOKEN=xxx\n"),
            (".env", "DB_PASSWORD=change-this-password\nAPI_TOKEN=insert-token-here\nAPI_KEY=todo\n"),
            (".env", "DB_PASSWORD=$DB_PASS\nAPI_TOKEN=${TOKEN}\nJWT_SECRET=vault:kv/app\nAPI_KEY=OPENAI_API_KEY\n"),
            (".env", "DB_PASSWORD=/run/secrets/db\nAPI_TOKEN=https://a.example/token\n"),
            (".env", "PASSWORD_MIN_LENGTH=8\nTOKEN_TTL=3600\nREQUIRE_PASSWORD=true\nUSE_TOKEN=always\nTOKEN=false\nACCESS_TOKEN=15minutes\n"),
            (".env.example", "DB_PASSWORD=supersecret\nJWT_SECRET=mysecretkey\n"),
            (".env.sample", "DB_PASSWORD=postgres\n"), (".env.template", "DB_PASSWORD=postgres\n"), (".env.dist", "DB_PASSWORD=postgres\n"),
            ("config.example.yml", "password: postgres\n"),
            ("values.yaml", "auth:\n  existingSecret: regcred\n  existingSecretKey: \"admin-password-key\"\n  secretName: my-secret\n  tlsSecret: wildcard\n  secret: my-secret\n"),
            ("externalsecret.yaml", "kind: ExternalSecret\nspec:\n  data:\n    - secretKey: dbcredentials\n"),
            ("ci.yml", "permissions:\n  id-token: write\nsecrets: inherit\n"),
            ("openapi.yaml", "properties:\n  password: string\n  token: string\n  resetPassword: always\n"),
            ("config.yml", "ui:\n  showPassword: hover\n  password: required\n  token: refs/heads/main\n  password: errors.password.empty\n"),
            ("es.json", '{"password": "contrasenha", "token": "identificador"}'),
            ("config/locales/pt-BR.yml", "pt-BR:\n  password: segredo\n  new_password: novasenha\n"),
            ("Labels_fr.properties", "login.password=motsecret\n"),
            ("tests.yml", "result:\n  pass: success\n"),
        ]
        self.each(graded, [(rel, text, []) for rel, text in clean])

    def test_an_example_file_still_shows_a_real_secret(self):
        self.assertEqual(graded(".env.example", "API_KEY=%s\n" % KEY), [("API Key", "high")])

    def test_a_development_compose_file_passes_the_default_gate_only(self):
        files = {"docker-compose.yml": "services:\n  db:\n    environment:\n      POSTGRES_PASSWORD: postgres\n"}
        code, report = scan(files)
        self.assertEqual((code, report["summary"]["overall_status"]), (0, "[?] REVIEW RECOMMENDED"))
        self.assertEqual(scan(files, "--fail-on", "medium")[0], 1)

    def test_ignored_env_file_is_not_read(self):
        code, report = scan({".gitignore": ".env\n", ".env": "API_KEY=%s\n" % KEY, "a.js": "const a = 1;\n"},
                            "--scan-type", "secrets")
        self.assertEqual((code, report["summary"]["total_findings"]), (0, 0))

    def test_a_secret_is_never_printed(self):
        with TempProject() as project:
            project.write("config.json", '{"api_key": "%s", "password": "%s"}' % (KEY, PASSWORD))
            project.write(".env", "DB_PASS=%s\n" % PASSWORD2)
            _, out = run_main(security, [str(project.root)])
        findings = json.dumps(json.loads(out)["scans"]["secrets"]["findings"])
        self.assertIn("DB_PASS", findings)
        for value in (KEY, PASSWORD, PASSWORD2, KEY[-4:], PASSWORD[-4:], PASSWORD2[-4:]):
            self.assertNotIn(value, findings)


class Aui05FalseSecrets(Base):
    def test_common_code_is_clean(self):
        public_key = "AAAAB3NzaC1yc2EAAAADAQABAAABAQC" + "x" * 80
        clean = [
            ("a.js", 'const url = "redis://localhost:6379";\n'),
            ("a.js", 'const url = "postgres://localhost/app_test";\n'),
            ("a.js", 'const url = "postgres://localhost:5432/app?owner=a@b";\n'),
            ("a.js", 'const url = "postgres://app@localhost:5432/app";\n'),
            ("a.js", "const url = `postgres://${DB_USER}:${DB_PASS}@db/app`;\n"),
            ("a.py", 'URL = "postgres://%s:%s@db/app" % (user, pw)\nU2 = f"mysql://{user}:{password}@db/app"\n'),
            (".env.example", "DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE\nREDIS_URL=redis://:<password>@host\n"),
            ("docker-compose.yml", "environment:\n  REDIS_URL: redis://redis:6379\n  DATABASE_URL: postgres://${U:-app}:${P:-app}@db/app\n"),
            ("a.js", 'const googleMapsUrl = "https://maps.google.com";\nconst googleAnalyticsId = "G-ABC123";\n'),
            ("a.js", 'const azureRegion = "eastus";\nconst azureKeyVaultUrl = "https://x.vault.example";\n'),
            (".env", "AZURE_STORAGE_CONNECTION_STRING=UseDevelopmentStorage=true\n"),
            ("a.js", 'const pub = "ssh-rsa %s user@host";\n' % public_key),
            ("a.js", 'const routes = { forgotPassword: "/forgot-password", resetPassword: "reset-password" };\n'),
            ("a.js", 'const csrfToken = "csrf-token";\nconst names = { apiKey: "x-api-key", token: "Identificador" };\n'),
            ("a.vue", '<template><Login :password="form.password2" /></template>\n'),
            ("bundle.js", 'x("a?b&token="+e.token2+"&c="+d);y("&password="+e.password+"&z=");\n'),
            ("a.js", 'const kind = show ? "password" : "text-input-2";\n'),
        ]
        labels = ("Contraseña", "Password", "Passwort", "Wachtwoord", "Password*", "Пароль", "current-password")
        clean += [("a.js", 'const labels = { password: "%s" };\n' % label) for label in labels]
        self.each(secrets, [(rel, text, []) for rel, text in clean])

    def test_real_credentials_are_still_found(self):
        connection = "DefaultEndpointsProtocol=https;AccountName=app;AccountKey=%s;EndpointSuffix=core.windows.net" % AZURE_KEY
        sas = "https://app.blob.core.windows.net/c?sv=2024-11-04&ss=b&sig=aB3dE5fG7hJ9kLmN2pQ4rS6t%2Bx%3D"
        database = ["Database Connection String"]
        self.each(secrets, [
            ("a.js", 'const url = "mysql://root:S3nha@h/db";\n', database),
            ("a.js", 'const url = "mongodb+srv://u:senha@host/db";\n', database),
            ("a.py", 'url = "postgresql+psycopg2://u:senha@host/db"\n', database),
            ("a.js", 'const url = "redis://:S3nhaRedis2026@cache.internal:6379";\n', database),
            ("a.js", 'const url = "postgres://app:p@ss1234@db.internal/app";\n', database),
            ("a.js", 'const url = "postgres://app:ab/cd1234@db.internal/app";\n', database),
            ("a.js", 'const url = "postgres://app:%40bcd1234@db.internal/app";\n', database),
            ("app.ini", "[db]\nurl = mysql://root:S3nha@h/db\n", database),
            (".env.example", "DATABASE_URL=postgres://user:password@localhost\n", database),
            ("a.js", 'const GOOGLE_API_KEY = "AIzaFAKEinvented0000000000000000000000";\n', ["GCP Credential"]),
            ("a.js", 'const AZURE_CLIENT_SECRET = "inventedFAKEazure000000";\n', ["Azure Credential"]),
            ("a.py", 'AZURE_STORAGE_CONNECTION_STRING = "%s"\n' % connection, ["Azure Credential"]),
            (".env", "AZURE_STORAGE_CONNECTION_STRING=%s\n" % connection, ["Azure Credential"]),
            (".env", "STORAGE=%s\n" % connection, ["Azure Credential"]),
            ("a.py", 'AZURE_BLOB_SAS_URL = "%s"\n' % sas, ["Azure Credential"]),
            ("a.py", 'AZURE_BLOB_SAS = "%s"\n' % sas.split("?")[1], ["Azure Credential"]),
        ])


class Novo03Markers(Base):
    URL = 'const url = "mysql://root:S3nha@h/db";'

    def test_markers_on_the_line_of_the_finding(self):
        found = ["Database Connection String"]
        self.each(secrets, [
            ("a.js", self.URL + " // redevkit: allow-secret\n", []),
            ("a.js", self.URL + " // nosec\n", []),
            ("a.js", self.URL + " /* nosec: fixture */\n", []),
            ("a.py", 'URL = "mysql://root:S3nha@h/db"  # nosec\n', []),
            (".env", "DB_PASSWORD=%s # redevkit: allow-secret\n" % PASSWORD2, []),
            # the limits the README documents
            ("a.js", "// redevkit: allow-secret\n" + self.URL + "\n", found),
            ("a.js", self.URL + " // nosecurity\n", found),
            ("a.js", self.URL + ' log("nosec");\n', found),
        ])

    def test_a_marker_is_only_for_secrets(self):
        self.assertEqual(patterns("a.js", "eval(x); // redevkit: allow-secret\n"), [(1, "eval() usage")])

    def test_the_markers_are_documented(self):
        readme = (AUDITS_DIR / "README.md").read_text("utf-8")
        triage = (AUDITS_DIR.parent / "commands/redevkit-verify/references/execution.md").read_text("utf-8")
        for text in (readme, triage):
            self.assertIn("redevkit: allow-secret", text)
        self.assertIn("nosec", readme)


SQL = "SQL string interpolation"


class Aui02SqlBuiltInOtherLanguages(Base):
    def php(self, body):
        return "<?php\n" + body + "\n"

    def test_injections_are_found(self):
        go = 'package main\nimport "fmt"\nfunc f(id string) string { return %s }\n'
        self.each(patterns, [
            ("a.php", self.php('$q = "SELECT * FROM users WHERE id = $id";'), [(2, SQL)]),
            ("a.php", self.php('$q = "SELECT * FROM users WHERE id = {$id}";'), [(2, SQL)]),
            ("a.php", self.php('$q = "SELECT * FROM users WHERE id = " . $_GET["id"];'), [(2, SQL)]),
            ("a.php", self.php("$q = 'SELECT * FROM users WHERE id = ' . $id . ' LIMIT 1';"), [(2, SQL)]),
            ("a.php", self.php("$q = 'SELECT * FROM ' . $wpdb->prefix . 'posts WHERE id = ' . $id;"), [(2, SQL)]),
            ("a.php", self.php("$q = 'DELETE FROM users WHERE id = ' . trim($_POST['id']);"), [(2, SQL)]),
            ("a.php", self.php("$q = 'SELECT * FROM ' . $_POST['table'] . ' LIMIT 1';"), [(2, SQL)]),
            # the chain goes on after a cast, which is safe itself
            ("a.php", self.php("$q = 'SELECT * FROM users WHERE id = ' . (int) $id . ' AND name = ' . $_GET['n'];"), [(2, SQL)]),
            ("a.php", self.php('$q = "UPDATE $table SET name = \'$name\'";'), [(2, SQL)]),
            ("a.php", self.php('$q = "\n  SELECT *\n  FROM users\n  WHERE id = $id\n";\n$x = 1;'), [(2, SQL)]),
            ("a.php", self.php('$q = <<<SQL\n  SELECT * FROM users WHERE name = \'$name\'\nSQL;\neval($x);'), [(2, SQL), (5, "eval() usage")]),
            ("a.php", self.php('$r = $wpdb->get_row("SELECT * FROM {$wpdb->prefix}posts WHERE id = $id");'), [(2, SQL)]),
            ("a.php", "<p>Don't</p>\n<?php\n$q = \"SELECT * FROM users WHERE id = $id\"; ?>\n", [(3, SQL)]),
            ("a.go", go % 'fmt.Sprintf("SELECT * FROM users WHERE id = %s", id)', [(3, SQL)]),
            ("a.go", go % "fmt.Sprintf(`SELECT * FROM users WHERE id = '%[1]v'`, id)", [(3, SQL)]),
            ("a.go", go % 'fmt.Sprintf("SELECT * FROM %s WHERE id = \'%s\'", t, id)', [(3, SQL)]),
            ("a.rb", 'q = "SELECT * FROM users WHERE id = #{params[:id]}"\n', [(1, SQL)]),
            ("a.rb", "q = <<~SQL\n  SELECT * FROM users WHERE id = #{id}\nSQL\neval(x)\n", [(1, SQL), (4, "eval() usage")]),
            ("A.java", 'class A { String f(String id) { return String.format("SELECT * FROM users WHERE id = %s", id); } }\n', [(1, SQL)]),
            ("A.java", 'String q = String.format(\n  "SELECT * FROM users " +\n  "WHERE id = \'%s\'", id);\n', [(2, SQL)]),
            ("A.java", 'String q = "SELECT * FROM users WHERE id = %s".formatted(id);\n', [(1, SQL)]),
        ])

    def test_concatenation_with_plus_is_still_found(self):
        name = "SQL string concatenation"
        self.each(patterns, [
            ("a.go", 'package main\nfunc f(id string) string { return "SELECT * FROM users WHERE id = " + id }\n', [(2, name)]),
            ("A.java", 'class A { String f(String id) { return "SELECT * FROM users WHERE id = " + id; } }\n', [(1, name)]),
            ("a.js", 'const q = "SELECT * FROM users WHERE id = " + id;\n', [(1, name)]),
        ])

    def test_bound_parameters_and_identifiers_are_clean(self):
        clean = [
            ("a.php", self.php('$st = $pdo->prepare("SELECT * FROM users WHERE id = :id");\n$st->execute(["id" => $id]);')),
            # the closing quote of an earlier string is not the start of the query
            ("a.php", self.php('logger("lookup");\nDB::select(\'select * from users where id = ?\', [$id]);')),
            ("a.php", self.php('$dsn = "mysql:host=localhost;dbname=app";\n$pdo = new PDO($dsn, $user, $pass);\n'
                               "$st = $pdo->prepare('SELECT * FROM users WHERE id = ?');\n$st->execute([$id]);")),
            ("a.php", self.php('$st = $pdo->prepare("SELECT * FROM users WHERE id = ?");\n$st->execute([$id]);\necho "done $id";')),
            ("a.php", self.php('$r = $wpdb->get_row($wpdb->prepare("SELECT * FROM {$wpdb->prefix}posts WHERE id = %d", $id));')),
            ("a.php", self.php('$r = $wpdb->get_var("SELECT COUNT(*) FROM $wpdb->posts");')),
            ("a.php", self.php("$r = $wpdb->get_var('SELECT COUNT(*) FROM ' . $wpdb->prefix . 'posts');")),
            ("a.php", self.php('$st = $this->db->prepare("SELECT * FROM {$this->table} WHERE id = :id");')),
            ("a.php", self.php('$st = $db->prepare("SELECT * FROM users WHERE id IN ($placeholders)");')),
            ("a.php", self.php("$q = 'SELECT * FROM users WHERE id = ' . (int) $id . ' AND n = ' . $pdo->quote($n);")),
            ("a.php", self.php("$q = 'SELECT * FROM users WHERE id = $id';")),
            ("a.php", self.php("echo '<p>' . $x . '</p>'; // SELECT * FROM users WHERE id = $id")),
            ("a.go", 'package main\nfunc f() { db.Query("SELECT * FROM users WHERE id = $1", id) }\n'),
            ("a.go", 'package main\nfunc f(id int) string { return fmt.Sprintf("SELECT * FROM users WHERE id = %d", id) }\n'),
            ("a.go", 'package main\nfunc f() string { return fmt.Sprintf("SELECT * FROM %s WHERE id = $1", tableName) }\n'),
            ("a.go", 'package main\nfunc f() string { return fmt.Sprintf("SELECT * FROM t WHERE id IN (%s)", strings.Join(placeholders, ",")) }\n'),
            ("a.go", 'package main\nfunc f() { log.Print(fmt.Sprintf("read %s", x)); db.Query("SELECT * FROM t WHERE id = $1", id) }\n'),
            ("a.rb", 'User.where("name = ?", params[:name])\nlogger.info "SELECT took #{ms} ms"\n'),
            ("a.php", self.php("$q = $db->prepare('SELECT * FROM `' . $this->options['prefix'] . 'cache` WHERE id = :id');")),
            ("a.rb", 'sql = "SELECT * FROM #{table_name} WHERE id = #{connection.quote(id)}"\n'),
            ("a.rb", 'sql = "SELECT * FROM \\"#{Base.migrations_table_name}\\" WHERE id = #{params[:id].to_i}"\n'),
            ("A.java", 'String q = String.format("%s rows", n); PreparedStatement p = c.prepareStatement("SELECT * FROM t WHERE id = ?");\n'),
        ]
        self.each(patterns, [(rel, text, []) for rel, text in clean])

    def test_python_rules_stay_inside_one_string(self):
        self.each(patterns, [
            ("a.py", 'cache.get(f"user:{uid}", lambda: db.run("SELECT * FROM users WHERE id = :id", {"id": uid}))\n', []),
            ("a.py", 'cur.execute("SELECT * FROM users WHERE id = %s", ("%d" % uid,))\n', []),
            ("a.py", "cur.execute(\"SELECT * FROM users WHERE name LIKE '%foo%'\")\n", []),
            ("a.py", 'q = """\n  SELECT * FROM users WHERE name LIKE \'%foo%\'\n"""\n', []),
            ("a.js", "db.all(\"SELECT * FROM t WHERE strftime('%Y', d) = ?\", [y]);\n", []),
            ("a.py", 'q = f"SELECT \\"name\\" FROM users WHERE id = {uid}"\n', [(1, "SQL f-string")]),
            ("a.py", "q = f'SELECT * FROM users WHERE id = \"{uid}\"'\n", [(1, "SQL f-string")]),
            ("a.py", "q = \"SELECT * FROM users WHERE name = '%s'\" % name\n", [(1, "SQL string formatting")]),
            ("a.py", 'q = "SELECT * FROM users " "WHERE name = {}".format(name)\n', [(1, "SQL string formatting")]),
            ("a.py", 'q = """SELECT * FROM users WHERE name = %s""" % name\n', [(1, "SQL string formatting")]),
        ])


class Aui04TaggedTemplates(Base):
    def test_parameterised_tags_are_clean(self):
        query = "`SELECT * FROM users WHERE id = ${id}`"
        clean = [
            "const rows = await sql%s;\n" % query,
            "const rows = await prisma.$queryRaw%s;\n" % query,
            "const rows = await prisma.$queryRaw<User[]>%s;\n" % query,
            "const rows = await prisma.$queryRaw<{ id: number; name: string }[]>%s;\n" % query,
            "const q = Prisma.sql%s;\n" % query,
            "const r = await db.execute(sql<number>%s);\n" % query,
            "await prisma.$executeRaw`\n  UPDATE users SET name = ${name}\n  WHERE id = ${id}`;\n",
            "await sql.begin(async (tx) => { await tx%s; });\n" % query,
        ]
        self.each(patterns, [("a.ts", text, []) for text in clean])

    def test_plain_templates_are_still_found(self):
        query = "`SELECT * FROM users WHERE id = ${id}`"
        found = [(1, "SQL template literal interpolation")]
        self.each(patterns, [
            ("a.ts", "const rows = await prisma.$queryRawUnsafe(%s);\n" % query, found),
            ("a.ts", "await sql.unsafe(%s);\n" % query, found),
            ("a.ts", "const sql = %s;\n" % query, found),
            ("a.ts", "const nosql = %s;\n" % query, found),
            ("a.ts", "const q = String.raw%s;\n" % query, found),
            ("a.ts", "await sql`SELECT * FROM users WHERE id = ${sql.raw(id)}`;\n", found),
        ])


class Aui17SinksAndExtensions(Base):
    def test_sinks(self):
        shell, system, tls = "subprocess shell=True", "os.system usage", "SSL verification disabled"
        self.each(patterns, [
            ("a.py", "import subprocess\nout = subprocess.check_output(cmd, shell=True)\n", [(2, shell)]),
            ("a.py", "import subprocess\nsubprocess.check_call(\n    cmd,\n    shell=True,\n)\n", [(2, shell)]),
            ("a.py", "import os\nos.system(cmd)\nos.popen('ls ' + d)\n", [(2, system), (3, system)]),
            ("a.py", 'import os\nos.system(f"rm {name}")\n', [(2, system)]),
            ("a.js", "const agent = new https.Agent({ rejectUnauthorized: false });\n", [(1, tls)]),
            ("a.js", "process.env.NODE_TLS_REJECT_UNAUTHORIZED = 0;\n", [(1, tls)]),
            ("a.js", 'process.env["NODE_TLS_REJECT_UNAUTHORIZED"] = "0";\n', [(1, tls)]),
            ("a.go", "package main\nvar c = &tls.Config{InsecureSkipVerify: true}\n", [(2, tls)]),
            # legitimate neighbours
            ("a.py", 'out = subprocess.check_output(["git", "log"])\n', []),
            ("a.py", 'os.system("clear")\nos.system("cls" if os.name == "nt" else "clear")\n', []),
            ("a.js", 'const a = { rejectUnauthorized: true };\nif (process.env.NODE_TLS_REJECT_UNAUTHORIZED === "0") stop();\n', []),
        ])

    def test_token_prefixes(self):
        self.each(secrets, [
            ("a.js", 'const k = "sk_' + 'live_4eC39Hinvented0zdp7dc";\n', ["Stripe Live Key"]),
            ("a.js", 'const k = "ghp' + '_1A2b3C4d5E6f7G8h9I0j1K2l3M4n5O6p7Q8r";\n', ["GitHub Token"]),
            ("a.js", 'const k = "xox' + 'b-123456789012-1234567890123-inventedInvented";\n', ["Slack Token"]),
            ("a.js", 'const k = "pk_' + 'live_4eC39Hinvented0zdp7dc";\n', []),
            ("a.css.js", 'const c = "ghp_card";\n', []),
        ])

    def test_components_and_module_extensions_are_read(self):
        found = [(1, "eval() usage")]
        self.each(patterns, [
            ("b.mts", "eval(x);\n", found),
            ("d.cts", "eval(x);\n", found),
            ("c.svelte", "<script>eval(x)</script>\n", found),
            ("c.svelte", "<button on:click={() => eval(x)}>a</button>\n", found),
            ("a.vue", '<button @click="eval(x)">a</button>\n', found),
            ("a.vue", "<template><p>Don't use `this`: https://a.example</p></template>\n<script setup>\n// eval(a)\neval(x);\n</script>\n",
             [(4, "eval() usage")]),
            ("a.vue", '<!-- eval(x) -->\n<template><p title="eval(x)">{{ a }}</p></template>\n'
                      "<script setup>\nconst a = ref(1);\n</script>\n<style>.a{color:red}</style>\n", []),
        ])

    def test_vue_project_is_not_secure_with_an_eval_in_a_component(self):
        code, report = scan({"package.json": '{"name": "x"}', "App.vue": "<script>\neval(x)\n</script>\n"})
        self.assertEqual((code, report["summary"]["critical"]), (1, 1))

    def test_tls_switch_in_configuration(self):
        for rel, text in ((".env", "NODE_TLS_REJECT_UNAUTHORIZED=0\n"),
                          ("package.json", '{"scripts": {"dev": "NODE_TLS_REJECT_UNAUTHORIZED=0 node a.js"}}')):
            with self.subTest(rel):
                code, report = scan({rel: text}, "--scan-type", "config")
                self.assertEqual(code, 1)
                self.assertEqual(report["scans"]["configuration"]["findings"][0]["issue"], "TLS certificate verification disabled")
        self.assertEqual(scan({".env": "NODE_TLS_REJECT_UNAUTHORIZED=1\n"}, "--scan-type", "config")[0], 0)


class Aui18FalseSinks(Base):
    def test_definitions_and_safe_calls_are_clean(self):
        clean = [
            ("a.ts", "interface Db {\n  exec(sql: string): void;\n  exec(): Promise<void>;\n}\n"),
            ("a.ts", "interface Db {\n  exec(\n    sql: string,\n  ): void;\n}\n"),
            ("a.ts", "class Db {\n  async exec(...args: string[]): Promise<{ id: string }> {\n  }\n}\n"),
            ("a.js", "class Db {\n  exec(sql) {\n    return this.run(sql);\n  }\n}\nfunction exec(a) { }\n"),
            ("a.py", "class Db:\n    def exec(self, x):\n        return x\n    async def eval(self, x):\n        return x\n"),
            ("a.php", "<?php\nclass Db { public function exec($sql) { return 1; } }\n"),
            ("a.rb", "def self.exec(sql)\nend\n"),
            ("A.java", "class A {\n  int exec(String sql) throws E {\n    return 1;\n  }\n}\n"),
            ("a.go", "package main\nfunc (d *Db) exec(q string) error {\n\treturn nil\n}\n"),
            ("a.js", "let needsToVerify = false;\n"),
            ("a.py", "import yaml\ndata = yaml.load(f, Loader=yaml.SafeLoader)\nd2 = yaml.load(f, yaml.CSafeLoader)\n"),
            ("a.py", "import yaml\ndata = yaml.load(\n    f,\n    Loader=yaml.SafeLoader,\n)\n"),
            ("a.py", "from ruamel.yaml import YAML\nyaml = YAML()\ndata = yaml.load(f)\n"),
            ("a.js", "import yaml from 'js-yaml';\nconst d = yaml.load(text);\n"),
            ("a.js", 'if (el.innerHTML === "") { go(); }\nif (el.innerHTML == x) { go(); }\n'),
        ]
        self.each(patterns, [(rel, text, []) for rel, text in clean])

    def test_real_calls_are_still_found(self):
        call, tls = "exec() usage", "SSL verification disabled"
        self.each(patterns, [
            ("a.js", "exec(cmd);\nexec(cmd, { cwd: d });\nif (exec(q)) {\n}\n", [(1, call), (2, call), (3, call)]),
            ("a.js", "exec(`rm ${x}`);\nconst r = a ? exec(b) : { c: 1 };\nvoid exec(cmd);\n", [(1, call), (2, call), (3, call)]),
            ("a.js", "exec(\n  cmd,\n);\n", [(1, call)]),
            ("a.js", "const f=x=>exec(x);\n", [(1, call)]),
            ("a.py", "exec(code)\n", [(1, call)]),
            ("a.php", "<?php\nexec(command: $userInput);\nif (exec($cmd)) {\n}\n", [(2, call), (3, call)]),
            ("a.py", "import yaml\nyaml.load(f)\nyaml.load(f, Loader=yaml.Loader)\n", [(2, "yaml.load usage"), (3, "yaml.load usage")]),
            ("a.py", "requests.get(u, verify=False)\nclient(ssl_verify=False)\nx.verify = False\n", [(1, tls), (2, tls), (3, tls)]),
            ("a.js", 'el.innerHTML = x;\nel.innerHTML += y;\n', [(1, "innerHTML assignment"), (2, "innerHTML assignment")]),
        ])


class Aui19RegexLiterals(Base):
    def test_a_regex_literal_does_not_hide_the_code_after_it(self):
        found = [(3, "eval() usage")]
        one = [(1, "eval() usage")]
        self.each(patterns, [
            ("a.js", 's = s.replace(/`/g, "");\nconst a = 1;\neval(x);\n', found),
            ("a.js", "const parts = s.split(/`/);\nconst a = 1;\neval(x);\n", found),
            ("a.js", 'u = u.replace(/https?:\\/\\//, ""); eval(x);\n', one),
            ("a.ts", "const f = (s: string) => /[/`]/.test(s);\nconst a = 1;\neval(x);\n", found),
            ("a.tsx", "return /`/.test(s);\nconst a = 1;\neval(x);\n", found),
            # a division is not a regular expression
            ("a.js", "i++ / 2; eval(x); j / 3;\n", one),
            ("a.js", "a = b / 2; eval(x); c = d / 3;\n", one),
            ("a.js", "a = f(b) / 2; eval(x); c = d[0] / 3;\n", one),
            ("a.ts", "a = total! / 2; eval(x); c = d / 3;\n", one),
            ("a.jsx", 'const a = <p><b>x</b><img src="x"/></p>; eval(x); const c = <i>y</i>;\n', one),
            # raw strings of Go have no escapes, and Ruby has no // comments
            ("a.rb", "u = %r{https://a.example}; eval(x)\n", one),
            ("a.js", "const r = /eval(x)/;\n", []),
        ])

    def test_raw_go_string(self):
        text = 'package main\nvar a = strings.Replace(p, `\\`, "/", -1)\nvar c = &tls.Config{InsecureSkipVerify: true}\n'
        self.assertEqual(patterns("a.go", text), [(3, "SSL verification disabled")])

    def test_views_keep_every_position(self):
        sources = {
            ".js": 'a(/[/"]`/g, "x\\"y"); // c\n/* d\n */ b = `t${1}\n`; i / 2\n',
            ".php": "<p>Don't # <?php # c ?> x</p>\n<?php $a = 'x\ny'; $b = <<<EOT\n it's\nEOT;\n// c ?> z\n",
            ".rb": "x = <<~SQL # c\n #{a}\nSQL\ny = 'a' # c\n",
            ".vue": "<!-- a -->\n<script>\nconst a = /'/; // b\n</script>\n<style>\na{}\n</style>",
            ".java": 'String a = """\n x "y"\n """; // c\n',
            ".go": 'a := `\\` // c\n',
            ".py": 'a = f"{x}" # c\n',
        }
        for suffix, text in sources.items():
            for view in security.code_views(text, suffix):
                with self.subTest(suffix):
                    self.assertEqual(len(view), len(text))
                    self.assertEqual([i for i, c in enumerate(view) if c == "\n"], [i for i, c in enumerate(text) if c == "\n"])
                    self.assertTrue(all(a in (b, " ") for a, b in zip(view, text)))


class Aui20LockFiles(Base):
    def deps(self, files):
        with mock.patch.object(security, "which", return_value=None):
            code, report = scan(files, "--scan-type", "deps")
        return code, [f["ecosystem"] for f in report["scans"]["dependencies"]["findings"]]

    def test_nothing_to_lock(self):
        self.assertEqual(self.deps({"go.mod": "module example.com/x\n\ngo 1.24\n"}), (0, []))
        self.assertEqual(self.deps({"setup.cfg": "[flake8]\nmax-line-length = 100\n"}), (0, []))
        self.assertEqual(self.deps({"package.json": '{"name": "x"}'}), (0, []))

    def test_dependencies_without_a_lock_file(self):
        self.assertEqual(self.deps({"go.mod": "module example.com/x\n\nrequire github.com/a/b v1.2.3\n"}), (1, ["go"]))
        self.assertEqual(self.deps({"setup.cfg": "[options]\ninstall_requires =\n    requests\n"}), (1, ["python"]))
        self.assertEqual(self.deps({"composer.json": '{"require": {"monolog/monolog": "^3.0"}}'}), (1, ["php"]))
        self.assertEqual(self.deps({"Pipfile": '[packages]\nrequests = "*"\n'}), (1, ["pipenv"]))
        self.assertEqual(self.deps({"composer.json": '{"require": {"monolog/monolog": "^3.0"}}', "composer.lock": "{}"}), (0, []))

    def test_both_audits_agree_on_what_a_manifest_is(self):
        manifests = {
            "go.mod": "module example.com/x\n", "setup.cfg": "[flake8]\n", "composer.json": "{}", "Pipfile": "",
            "package.json": "{}", "Cargo.toml": "", "Gemfile": "", "requirements.txt": "",
        }
        for name, text in manifests.items():
            with self.subTest(name), TempProject() as project, mock.patch.object(security, "which", return_value=None):
                (project.root / name).write_bytes(text.encode("utf-8"))
                mine, _ = run_main(security, [str(project.root), "--scan-type", "deps"])
                other, _ = run_main(dependencies, [str(project.root)])
                self.assertNotEqual(mine, 3)
                self.assertNotEqual(other, 3)


class Aui21CorsWildcard(Base):
    def cors(self, rel, text):
        _, report = scan({rel: text}, "--scan-type", "config")
        return [f["issue"] for f in report["scans"]["configuration"]["findings"] if "CORS" in f["issue"]]

    def test_key_and_value_on_two_lines(self):
        header = {"key": "Access-Control-Allow-Origin", "value": "*"}
        swapped = {"value": "*", "key": "Access-Control-Allow-Origin"}
        next_config = ('module.exports = {\n  async headers() {\n    return [{ source: "/api/:path*", headers: [\n      {\n'
                       '        key: "Access-Control-Allow-Origin",\n        value: "*",\n      },\n    ] }];\n  },\n};\n')
        for label, rel, text in (
            ("several lines", "vercel.json", json.dumps({"headers": [{"source": "/a", "headers": [header]}]}, indent=2)),
            ("one line", "vercel.json", json.dumps({"headers": [{"source": "/a", "headers": [header]}]})),
            ("value first", "vercel.json", json.dumps({"headers": [{"source": "/a", "headers": [swapped]}]}, indent=2)),
            ("next.config.js", "next.config.js", next_config),
            ("yaml", "headers.yml", "- key: Access-Control-Allow-Origin\n  value: '*'\n"),
        ):
            with self.subTest(label):
                self.assertEqual(self.cors(rel, text), ["CORS wildcard"])

    def test_a_wildcard_of_another_header_is_not_a_wildcard_origin(self):
        headers = [{"key": "Access-Control-Allow-Origin", "value": "https://a.example"},
                   {"key": "Access-Control-Allow-Methods", "value": "*"}]
        for indent in (None, 2):
            with self.subTest(indent=indent):
                self.assertEqual(self.cors("vercel.json", json.dumps({"headers": headers}, indent=indent)), [])


class Aui44Snippets(Base):
    def snippet(self, text, rel="a.py"):
        _, report = scan({rel: text}, "--scan-type", "patterns")
        return report["scans"]["code_patterns"]["findings"][0]["snippet"]

    def test_strings_are_masked(self):
        secret = "SEGREDO-REAL-123"
        for rel, text in (
            ("a.py", 'r = requests.get(u, auth=("a","%s"), verify=False)\n' % secret),
            ("a.py", 'r = requests.get(u, auth=("a", pw, "%s"), verify=False)\n' % secret),
            ("a.py", 'r = requests.get(u, auth=(\'\', "it\'s %s"), verify=False)\n' % secret),
            ("a.py", "r = requests.get(u, verify=False)  # senha %s\n" % secret),
            ("a.py", 'x = """\n%s""", get(u, verify=False)\n' % secret),
            ("a.py", 'subprocess.run(["curl", "--insecure", "-u", "admin:%s", url])\n' % secret),
            ("a.py", 'subprocess.run("curl --insecure -u admin:%s " + url)\n' % secret),
            ("a.js", "const a = `x\n%s`; eval(b);\n" % secret),
            ("a.js", "eval(x, `%s" % secret + "a" * 200 + "`);\n"),
            ("a.py", 'def broken(:\n  x = """a\nget(u, "%s", verify=False)\n' % secret),
        ):
            with self.subTest(text):
                self.assertNotIn(secret, self.snippet(text, rel))

    def test_the_evidence_stays(self):
        self.assertEqual(self.snippet('r = requests.get(u, auth=("a", pw, "SEGREDO-REAL-123"), verify=False)\n'),
                         'r = requests.get(u, auth=("a", pw, <redacted>), verify=False)')
        self.assertIn("SELECT * FROM t WHERE id", self.snippet('q = "SELECT * FROM t WHERE id = " + user_id\n'))
        masked = self.snippet('connect("root", "SEGREDO-REAL-123").run("SELECT * FROM t WHERE id = " + user_id)\n')
        self.assertIn("SELECT * FROM t", masked)
        self.assertNotIn("SEGREDO", masked)
        self.assertIn('"--insecure"', self.snippet('subprocess.run(["curl", "--insecure", url])\n'))

    def test_a_very_long_line_is_cut_and_quick(self):
        unit = 'function f(a,b){return a+b.c(d)+e[0]+"x"+g}var h=i+j,k=l.m+n;'
        started = time.monotonic()
        snippet = self.snippet("eval(x);" + unit * 5000 + "\n", "a.js")
        self.assertLess(time.monotonic() - started, 15)
        self.assertLessEqual(len(snippet), 200)


class ScanIsLinear(unittest.TestCase):
    """The new rules on one long line of text that almost matches them."""

    def test_long_lines(self):
        size = 200_000
        units = {
            "a.js": ("password:'a',", "googlegooglegoogle", "(/[a", "sql`SELECT ${a}`;", "redis://a:", "AccountKey=aaaaaaaaaaaaaaaaaaaaa"),
            "a.rb": ("x <<A\n",), "a.php": ("<?php $x <<<A\n", "'<?php "), "a.env": ("A_TOKEN=ab1",), "a.yaml": ("- ",),
        }
        for rel, texts in units.items():
            for unit in texts:
                with self.subTest(rel=rel, unit=unit), TempProject() as project:
                    (project.root / rel).write_bytes((unit * (size // len(unit))).encode("utf-8"))
                    started = time.monotonic()
                    security.scan_secrets(str(project.root))
                    security.scan_code_patterns(str(project.root))
                    self.assertLess(time.monotonic() - started, 30)


class NoLeftovers(unittest.TestCase):
    def test_every_rule_with_a_language_list_exists(self):
        names = {name for _, name, _, _ in security.DANGEROUS_PATTERNS}
        self.assertLessEqual(set(security.RULE_SUFFIXES), names)
        for suffixes in security.RULE_SUFFIXES.values():
            self.assertLessEqual(suffixes, security.CODE_EXTENSIONS)


if __name__ == "__main__":
    unittest.main()
