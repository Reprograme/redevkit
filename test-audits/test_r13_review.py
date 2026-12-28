"""R13: what the independent review of the 2.1.1 changes found in the runner and in the interface audits.

Most cases are false notices: a suite that the command does run must not be called "not run".
"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
geo = load_audit("geo_checker")
lighthouse_audit = load_audit("lighthouse_audit")
seo = load_audit("seo_checker")
test_runner = load_audit("test_runner")

JS_TEST = "test('a', () => {})\n"
UNITTEST = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
HEAD = '<head><title>A page</title><meta name="description" content="d"><meta property="og:title" content="t"></head>'


def run(module, files):
    with TempProject() as project:
        for name, content in files.items():
            project.write(name, content)
        return run_main(module, [str(project.root)])


class SuiteNotices(unittest.TestCase):
    PACKAGES = {name: content for folder in ("apps/web", "packages/ui") for name, content in {
        f"{folder}/package.json": json.dumps({"name": folder.split("/")[1], "scripts": {"test": "vitest run"}}),
        f"{folder}/src/a.test.ts": JS_TEST}.items()}

    def suites(self, files, pytest=True):
        with TempProject() as project, mock.patch.object(test_runner, "which", side_effect=lambda name: name), \
                mock.patch.object(test_runner, "python_module_available", side_effect=lambda name, python=None: pytest):
            for name, content in files.items():
                project.write(name, content)
            return test_runner.detect_test_framework(project.root)["other_suites"]

    def workspace(self, script, **files):
        root = {"package.json": json.dumps({"scripts": {"test": script}, "workspaces": ["apps/*", "packages/*"]})}
        return self.suites({**root, **self.PACKAGES, **{name.replace("__", "."): text for name, text in files.items()}})

    def test_configurations_that_leave_no_package_out(self):
        for script, files in (
            ("vitest run", {"vitest__config__ts": "export default { root: '.', test: { globals: true } }"}),
            ("vitest run", {"vitest__config__ts": "export default { plugins: [tsconfigPaths({ projects: ['./tsconfig.json'] })] }"}),
            ("vitest run", {"vitest__config__ts": "export default { test: { typecheck: { include: ['types/**/*.ts'] } } }"}),
            ("vitest run", {"vitest__config__ts": "export default { test: { exclude: ['apps/web/e2e/**'] } }"}),
            ("jest", {"jest__config__js": "module.exports = { rootDir: '.', testRegex: '.*\\\\.spec\\\\.ts$' }"}),
            ("jest", {"jest__config__js": "module.exports = { testPathIgnorePatterns: ['<rootDir>/packages/ui/dist'] }"}),
        ):
            with self.subTest(files=files):
                self.assertEqual(self.workspace(script, **files), [])

    def test_arguments_that_leave_no_package_out(self):
        for script in ("vitest run packages apps", "vitest run --exclude apps/web/e2e", "jest packages/ apps/",
                       "node --test 'packages/**/*.test.ts' 'apps/**/*.test.ts'", "pnpm --filter '!e2e' test", "moon run :test"):
            with self.subTest(script=script):
                self.assertEqual(self.workspace(script), [])

    def test_a_package_left_out_is_still_named(self):
        for script, files in (
            ("vitest run packages", {}),
            ("vitest run --exclude apps/web", {}),
            ("vitest run", {"vitest__config__ts": "export default { test: { exclude: ['apps/**'] } }"}),
            ("vitest run", {"vitest__config__ts": "export default { test: { include: ['packages/**/*.test.ts'] } }"}),
        ):
            with self.subTest(script=script, files=files):
                self.assertEqual(self.workspace(script, **files), ["npm test (apps/web/)"])

    def test_python(self):
        ini = "[pytest]\ntestpaths = {}\naddopts = {}\n"
        for paths, options, expected in (("tests", "--ignore=tests/integration", []), ("tests", "--ignore=tests", ["unittest (tests/)"]),
                                         ("packages/*/tests", "-q", ["unittest (tests/)"]), ("te*", "-q", [])):
            with self.subTest(paths=paths, options=options):
                self.assertEqual(self.suites({"pytest.ini": ini.format(paths, options), "tests/test_a.py": UNITTEST}), expected)

    def test_a_mixin_is_run_by_unittest(self):
        mixin = "from unittest import TestCase\nclass Common:\n    def test_a(self): pass\n"
        used = mixin + "class FooTest(Common, TestCase):\n    pass\n"
        self.assertEqual(self.suites({"tests/__init__.py": "", "tests/test_a.py": used}, pytest=False), [])
        self.assertEqual(self.suites({"tests/__init__.py": "", "tests/test_a.py": UNITTEST + mixin}, pytest=False), ["pytest"])


class Interface(unittest.TestCase):
    def test_the_title_of_an_mui_icon_is_a_name(self):
        icon = 'import DeleteIcon from "@mui/icons-material/Delete";\nexport const B = () => <button><DeleteIcon {}/></button>;\n'
        self.assertEqual(run(a11y, {"src/B.tsx": icon.format('titleAccess="Delete" ')})[0], 0)
        self.assertEqual(run(a11y, {"src/B.tsx": icon.format("")})[0], 1)

    def test_templates_without_a_heading_are_named(self):
        page = '<!DOCTYPE html><html lang="en">' + HEAD + "<body>{}</body></html>"
        code, out = run(geo, {"templates/index.html": page.format("<h1>Shop {{ name }}</h1><p>Text</p>"),
                              "templates/about.html": page.format("<p>{{ text }}</p>"), "templates/base.html": page.format("{% block a %}{% endblock %}")})
        self.assertIn("SKIPPED (1 HTML template(s) without an <h1> of their own were not scored: templates/about.html)", out, code)

    def test_a_page_component_in_a_folder_named_public_is_read(self):
        page = "export default function P() { return <main><h1>About</h1><p>Text</p></main>; }\n"
        self.assertIn("Found 1 public page", run(geo, {"src/pages/public/About.jsx": page})[1])

    def test_a_component_passed_as_a_value_is_used(self):
        files = "const Header = () => <h1>A</h1>;\nexport default function P() { return <Layout header={Header}><h1>B</h1></Layout>; }\n"
        self.assertIn("Multiple H1", run(seo, {"src/pages/index.tsx": files})[1])
        exported = "const A = () => <h1>A</h1>;\nconst B = () => <h1>B</h1>;\nexport { A };\nexport { B };\n"  # not a use
        self.assertNotIn("Multiple H1", run(seo, {"src/pages/index.tsx": exported})[1])

    def test_the_same_page_under_another_spelling(self):
        host = "http://localhost:3000"
        for asked, final in (("/sobre-nós", "/sobre-n%C3%B3s"), ("/index.html", "/"), ("/", "/zh-Hans"), ("/a/", "/a"),
                             ("/en/about", "/about"), ("/", "/#/"), ("/#/a", "/#/a/?tab=1"), ("/a", "/a#section"), ("/a#x", "/a#y"), ("/#!/a", "/#/a"), ("/pt-BR/about", "/en/about"),
                             ("/#/en/login", "/#/login"), ("/es-419/a", "/a"), ("/pt-br/a", "/pt-BR/a"), ("/a/../b", "/b"),
                             ("/a", "/a;jsessionid=9"), ("/en/", "/pt-BR"), ("", "/")):
            self.assertFalse(lighthouse_audit.leads_elsewhere(host + asked, host + final), asked)
        for asked, final in (("/dashboard", "/login"), ("/", "/login"), ("/a", "/a/b"),
                             ("/#/dashboard", "/#/login"), ("/", "/#/login"), ("/#!/a", "/#!/b"), ("/me", "/"), ("/en/about", "/login"), ("/pt-BR/a", "/en/b")):
            self.assertTrue(lighthouse_audit.leads_elsewhere(host + asked, host + final), asked)
        for asked, final, other in (("https://café.test/", "https://xn--caf-dma.test/", False), ("http://h.test/", "https://www.h.test/", False),
                                    ("http://h:3000/", "http://h:4000/", True), ("http://h:80/", "http://h/", False),
                                    ("http://h/", "chrome-error://chromewebdata/", True)):
            self.assertEqual(lighthouse_audit.leads_elsewhere(asked, final), other, asked)


if __name__ == "__main__":
    unittest.main()
