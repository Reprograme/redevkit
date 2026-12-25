"""R10: what an independent review of the corrections of this round found: wrong passes, correct projects that failed,
a password in a snippet and expressions that were slow on long text. Each rule is tested on both sides.
"""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
common = load_audit("audit_common")
dependencies = load_audit("dependency_analyzer")
geo = load_audit("geo_checker")
lint_runner = load_audit("lint_runner")
mobile = load_audit("mobile_audit")
security = load_audit("security_scan")
seo = load_audit("seo_checker")
test_runner = load_audit("test_runner")
ux = load_audit("ux_audit")

RN = "import { ScrollView, Text } from 'react-native';\n"


def run(module, files, *argv):
    with TempProject() as project:
        for name, content in files.items():
            project.write(name, content if isinstance(content, str) else json.dumps(content))
        return run_main(module, [str(project.root), *argv])


class Geo(unittest.TestCase):
    PAGE = "export default function Page() {\n  return <main><h1>Title</h1><p>Text</p></main>\n}\n"

    def left_out(self, files):
        return "marked noindex" in run(geo, files)[1]

    def test_a_noindex_behind_a_condition_leaves_nothing_out(self):
        for layout in ('<meta name="robots" content={isProd ? "index,follow" : "noindex"} />', '{!isProd && <meta name="robots" content="noindex" />}'):
            text = f'export default function L({{children}}) {{ return <html lang="en"><head>{layout}</head><body>{{children}}</body></html> }}\n'
            self.assertFalse(self.left_out({"app/layout.tsx": text, "app/page.tsx": self.PAGE}), layout)
        for head in ("export async function generateMetadata() {\n  if (!p) return { robots: { index: false } };\n  return { title };\n}\n",
                     "export const metadata = { title: 'x' };\nconst preview = { robots: { index: false } };\n",
                     "export const metadata = { robots: { index: isProd } };\n"):
            self.assertFalse(self.left_out({"app/page.tsx": head + self.PAGE}), head)

    def test_a_noindex_that_always_holds(self):
        for head in ("export const metadata: Metadata = { title: 'x', robots: { index: false, follow: false } };\n",
                     "export const metadata = { robots: 'noindex, nofollow' };\n"):
            self.assertTrue(self.left_out({"app/page.tsx": head + self.PAGE}), head)
        for meta in ('<meta name="robots" content="noindex">', '<meta content="noindex, follow" name="robots">'):
            self.assertTrue(self.left_out({"a.html": f"<html><head>{meta}</head><body><h1>a</h1></body></html>"}), meta)

    def test_a_page_that_redirects_and_also_draws(self):
        self.assertFalse(self.left_out({"app/page.tsx": 'export default function P() {\n  if (!x) redirect("/a");\n  const el = <div><h1>a</h1></div>;\n  return el;\n}\n'}))
        self.assertTrue(self.left_out({"app/page.tsx": 'export default function P() {\n  redirect("/a");\n}\n'}))


class ScrollViewLists(unittest.TestCase):
    def test_a_list_that_grows(self):
        for source in (
            "function A({ data }) {\n  const rows = [];\n  data.forEach(d => { rows.push(d); });\n  return <ScrollView>{rows.map(r => <Text key={r.id}>{r.t}</Text>)}</ScrollView>;\n}\n",
            "const rows = [first];\nload(d => rows.push(d));\nfunction A() {\n  return <ScrollView>{rows.map(r => <Text key={r.id}>{r.t}</Text>)}</ScrollView>;\n}\n",
            "function B() {\n  const items = ['a', 'b'];\n  return <Text>{items.length}</Text>;\n}\nfunction A({ items }) {\n  return <ScrollView>{items.map(r => <Text key={r.id}>{r.t}</Text>)}</ScrollView>;\n}\n",
            "const A = ({ items }: Props) => <ScrollView>{items.map(r => <Text key={r.id}>{r.t}</Text>)}</ScrollView>;\nconst B = () => {\n  const items = ['a'];\n  return items;\n};\n",
        ):
            self.assertEqual(run(mobile, {"src/A.tsx": RN + source})[0], 1, source)

    def test_a_short_list_in_the_file(self):
        for source in ("const TABS = ['a', 'b'];\n", "const TABS: string[] = [\n  'a',\n  'b',\n];\n", "const TABS = [{ id: 1 }, { id: 2 }] as const;\n"):
            text = RN + source + "export function A() {\n  return <ScrollView>{TABS.map(r => <Text key={r.id}>{r.t}</Text>)}</ScrollView>;\n}\n"
            self.assertEqual(run(mobile, {"src/A.tsx": text})[0], 0, source)


class WorkspaceLocks(unittest.TestCase):
    PACKAGE = {"name": "demo", "dependencies": {"left-pad": "1.3.0"}}

    def missing(self, folder, root, extra=()):
        with TempProject() as project:
            project.write("package.json", json.dumps(root))
            project.write("package-lock.json", "{}")
            for name, text in extra:
                project.write(name, text)
            project.write(f"{folder}/package.json", json.dumps(self.PACKAGE))
            return common.lock_files(project.root / folder, project.root / folder, ("package-lock.json", "pnpm-lock.yaml")) == []

    def test_only_a_member_uses_the_lock_of_the_root(self):
        for folder, workspaces in (("examples/demo", ["packages/*"]), ("packages/demo", ["packages/*", "!packages/demo"]), ("a/packages/demo", ["packages/*"])):
            self.assertTrue(self.missing(folder, {"workspaces": workspaces}), workspaces)
        for folder, workspaces in (("packages/demo", ["packages/*"]), ("packages/demo", ["./packages/demo"]), ("packages/a/demo", {"packages": ["packages/**"]})):
            self.assertFalse(self.missing(folder, {"workspaces": workspaces}), workspaces)

    def test_pnpm(self):
        for text, missing in (("packages:\n  - 'apps/*'  # apps\n  - \"packages/*\"\n", False), ("packages: ['packages/*']\n", False), ("packages:\n- packages/*\n\ncatalog:\n  a: 1\n", False),
                              ("packages:\n  - 'apps/*'\ncatalog:\n  x: 1\n", True), ("packages:\n  - packages/*\n  - '!packages/demo'\n", True)):
            self.assertEqual(self.missing("packages/demo", {}, [("pnpm-workspace.yaml", text)]), missing, text)


class ImagesWithoutAlt(unittest.TestCase):
    def test_an_image_that_a_script_shows_needs_its_alt(self):
        for image in ('<img class="carousel hidden js-reveal" src="/a.png">', '<img hidden src="/a.png">'):
            page = f'<html lang="en"><body><h1>a</h1>{image}</body></html>'
            self.assertIn("alt", " ".join(seo.check_content(page)), image)
            self.assertTrue(ux.has_img_without_alt(page), image)

    def test_a_tracking_pixel(self):
        for image in ('<img height="1" width="1" src="https://x/tr?id=1">', '<img height="1" width="1" style="display:none" src="https://x/tr">',
                      "<img height={1} width={1} style={{ display: 'none' }} src='https://x/tr' />"):
            self.assertFalse(ux.has_img_without_alt(f"<div>{image}</div>"), image)
            self.assertNotIn("alt", " ".join(seo.check_content(f"<div>{image}</div>")), image)


class LintPlaceholder(unittest.TestCase):
    def test_a_script_that_cannot_be_read_is_no_placeholder(self):
        self.assertFalse(lint_runner.checks_nothing({"lint": "npm run lint:js && npm run lint:css", "lint:js": "node bad.js it's", "lint:css": "echo no css"}))
        self.assertTrue(lint_runner.checks_nothing({"lint": "npm run lint:css", "lint:css": "echo no css"}))


class Code(unittest.TestCase):
    def found(self, name, text, kind="patterns"):
        code, out = run(security, {name: text}, "--scan-type", kind)
        return [finding for scan in json.loads(out)["scans"].values() for finding in scan["findings"]]

    def test_php_commands(self):
        for line in ("system('make build', $status);", "proc_open('php worker.php', $descriptorspec, $pipes);", "proc_open(['git', 'log', $ref], $spec, $pipes);",
                     "proc_open(array('git', $ref), $spec, $pipes);", "exec('ls', $out);", "system('convert ' . escapeshellarg($f), $code);"):
            self.assertEqual(self.found("a.php", f"<?php\n{line}\n"), [], line)
        for line in ('shell_exec(vsprintf("convert %s %s", [$in, $out]));', 'system("make $target", $status);', 'exec("ls $dir", $out);', "exec('ls ' . $dir);", 'proc_open("git log $ref", $spec, $pipes);'):
            self.assertTrue(self.found("a.php", f"<?php\n{line}\n"), line)

    def test_clauses_added_to_a_query(self):
        for line in ("text += ` and total = ${total}`;", 'q += ` AND id IN (${ids.map(() => "?").join(", ")})`;', "q += ` AND id IN (${placeholders})`;"):
            self.assertEqual(self.found("a.js", f"{line}\n"), [], line)
        for line in ("q += ` WHERE id = ${id}`;", "q += ` where id = ${req.query.id}`;", "q += ` AND name LIKE '%${name}%'`;"):
            self.assertTrue(self.found("a.js", f"{line}\n"), line)

    def test_constant_commands_of_go(self):
        head = 'package main\nimport "os/exec"\nfunc f(x string) {\n\t'
        for line in ('exec.Command("sh", "-c", `ps aux | grep nginx`)', 'exec.Command("sh", "-c", "echo " +\n\t\t"hi").Run()'):
            self.assertEqual(self.found("a.go", f"{head}{line}\n}}\n"), [], line)
        for line in ('exec.Command("sh", "-c", "echo " + x)', 'exec.Command("sh", "-c", `echo ` + x)', 'exec.Command("sh", "-c", x)'):
            self.assertTrue(self.found("a.go", f"{head}{line}\n}}\n"), line)

    def test_a_formatted_command_of_java(self):
        source = 'class A {{ void f(String host) throws Exception {{ Runtime.getRuntime().exec({}); }} }}\n'
        self.assertTrue(self.found("A.java", source.format('String.format("ping %s", host)')))
        self.assertEqual(self.found("A.java", source.format('"ping localhost"')), [])

    def test_a_password_read_from_a_command(self):
        for name, line in (("ci.yml", "run: |\n  export DB_PASSWORD=$(</run/secrets/db)"), ("deploy.sh", 'DB_PASSWORD="$(./get.sh)"'), (".env", "DB_PASSWORD=$(./get-secret.sh)"),
                           ("a.sh", 'DB_PASSWORD="$("$HOME"/get.sh)"')):
            self.assertEqual(self.found(name, f"{line}\n", "secrets"), [], line)
        self.assertTrue(self.found("deploy.sh", 'DB_PASSWORD="Zq7SECRETx9"\n', "secrets"))

    def test_an_environment_file_that_ends_in_key(self):
        for name in (".env.key", ".env.pem"):
            self.assertTrue(self.found(name, "DB_PASSWORD=Zq7SECRETx9\n", "secrets"), name)

    def test_an_escaped_quote_does_not_show_the_password(self):
        for name, line in (("a.php", "<?php\n$q = \"INSERT INTO users (name, password) VALUES ('$name', 'Xy\\'bSecret9')\";\n"),
                           ("a.js", "const q = `INSERT INTO users (name, password) VALUES ('${name}', 'It\\'s_bSecret9')`;\n"),
                           ("b.php", "<?php\n$q = 'INSERT INTO users (name, password) VALUES (\\'' . $n . '\\', \\'bSecret9\\')';\n"),
                           ("c.php", "<?php\n$q = \"SELECT * FROM users WHERE id = $id AND password = 'Xy\\'bSecret9'\";\n")):
            found = self.found(name, line)
            self.assertTrue(found, line)
            self.assertNotIn("bSecret9", json.dumps(found), line)


class Pages(unittest.TestCase):
    LAYOUT = 'export default function L({ children }) {\n  return <html lang="en"><body>{children}</body></html>\n}\n'

    def test_the_metadata_of_an_mdx_page_or_of_another_file(self):
        page = "export default function P() {\n  return <h1>a</h1>\n}\n"
        self.assertEqual(run(seo, {"app/layout.tsx": self.LAYOUT, "app/page.mdx": 'export const metadata = { title: "x" }\n\n# Hi\n'})[0], 0)
        self.assertEqual(run(seo, {"app/layout.tsx": 'export * from "./meta";\n' + self.LAYOUT, "app/page.tsx": page})[0], 0)
        self.assertEqual(run(seo, {"app/layout.tsx": self.LAYOUT, "app/page.tsx": page})[0], 1)

    def test_the_label_of_a_server_template(self):
        page = '<!DOCTYPE html><html lang="en"><body>{}</body></html>'
        for body in ('<label th:for="${#ids.next(\'name\')}">Name</label><input id="name" th:field="*{name}">', '<%= label("name") %><input id="name">', '@Html.LabelFor(m => m.Name)<input id="name">'):
            self.assertEqual(run(a11y, {"a.html": page.replace("{}", body)})[0], 0, body)
        self.assertEqual(run(a11y, {"a.html": page.replace("{}", '<input id="name">')})[0], 1)


class TestOutput(unittest.TestCase):
    def result(self, output):
        done = common.CommandResult(0, output, "", False)
        with TempProject() as project, mock.patch.object(test_runner, "run_external", return_value=done):
            result = test_runner.run_tests(["fake"], project.root, framework="x")
        return result["status"], result["tests_passed"], result["tests_failed"]

    def test_the_output_of_another_go_test(self):
        output = "=== RUN   TestOuter\n    runner_test.go:12: output: --- FAIL: TestInner (0.00s)\n--- PASS: TestOuter (0.00s)\nPASS\nok  \tx\t0.1s\n"
        self.assertEqual(self.result(output), ("passed", 1, 0))
        self.assertEqual(self.result("=== RUN   TestA\nloading--- FAIL: TestA (0.00s)\n=== RUN   TestB\n--- PASS: TestB (0.00s)\nFAIL\n")[2], 1)

    def test_a_gradle_test_that_passed_when_repeated(self):
        self.assertEqual(self.result("CalcTest > flaky() FAILED\n\nCalcTest > flaky() PASSED\n\nCalcTest > adds() PASSED\n\nBUILD SUCCESSFUL in 1s\n"), ("passed", 2, 0))
        self.assertEqual(self.result("CalcTest > adds() PASSED\n\nCalcTest > adds() FAILED\n\nBUILD SUCCESSFUL in 1s\n")[2], 1)


class LongText(unittest.TestCase):
    def quick(self, call, *args):
        start = time.perf_counter()
        call(*args)
        self.assertLess(time.perf_counter() - start, 4)

    def test_long_text_does_not_stop_an_audit(self):
        size = 200_000
        for piece in ("=/[", "'\\", "`\\", "=/", "'a\n", "=> <a ", "/*", "return <A /> `", "\"'"):
            self.quick(common._without_js_text, piece * (size // len(piece)))
        self.quick(ux.named_scroll_handlers, "addEventListener('scroll', f); const f = " + "a=>" * 60_000 + "g(1);")
        self.quick(ux.named_scroll_handlers, "addEventListener('scroll', f); const f = " + "a=>" * 40 + "g(1);")
        self.quick(geo._NAMED_IMPORT.findall, "import a " * (size // 9))
        self.quick(geo._NAMED_IMPORT.findall, "import" + " " * size)
        self.quick(ux._GSAP_SETUP.sub, "", "import a\n" * (size // 9))
        self.quick(mobile._literal_lists, "const a = [\n" * (size // 12))
        self.quick(mobile._literal_lists, "const a = [1];\n" * (size // 15) + "function f(" * 5000)
        self.quick(security._SQL_LITERAL.findall, "'\\" * (size // 2))

    def test_the_text_of_javascript(self):
        for source, kept in (("a('x') + /['\"]/ + b", "b"), ("<p>Don't</p>\n'x' c", "</p>"), ("// it's\n<b/>", "<b/>"), ("`${a}` <i/>", "<i/>"), ("x = /[/']/; <u/>", "<u/>")):
            self.assertIn(kept, common._without_js_text(source), source)
        self.assertNotIn("<b/>", common._without_js_text("'<b/>' `<b/>` \"<b/>\" /* <b/> */ // <b/>"))


if __name__ == "__main__":
    unittest.main()
