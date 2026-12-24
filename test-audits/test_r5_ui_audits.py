"""Review 5, slice audits-ui: false positives and false negatives of the UI audits.

Each test names the report item (RELATAGY A*/M*/B*, RELATCLA G-*) it covers.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
import unittest.mock
from pathlib import Path

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")
i18n = load_audit("i18n_checker")
seo = load_audit("seo_checker")
api = load_audit("api_validator")
react = load_audit("react_performance_checker")
playwright = load_audit("playwright_runner")


def ux_audit(content: str, name: str = "page.tsx"):
    with TempProject() as project:
        project.write(name, content)
        auditor = ux.UXAuditor()
        auditor.audit_file(str(project.root / name))
    return auditor


def mobile_audit(content: str, name: str = "main.dart"):
    with TempProject() as project:
        project.write(name, content)
        auditor = mobile.MobileAuditor()
        auditor.audit_file(str(project.root / name))
    return auditor


def texts(auditor, marker: str):
    return [text for text in auditor.issues + auditor.warnings if marker in text]


class TestAccessibilityJsx(unittest.TestCase):
    """A10: the ``>`` of an arrow function in a JSX attribute does not end the tag."""

    def test_arrow_functions_in_inputs_media_and_buttons(self):
        self.assertEqual(a11y.check_content('<input onChange={(e) => set(e.target.value)} aria-label="Busca" />'), [])
        self.assertEqual(a11y.check_content("<video autoPlay onEnded={() => next()} muted />"), [])
        self.assertEqual(a11y.check_content('<button onClick={() => go()}>Save</button>'), [])

    def test_real_problems_behind_arrow_functions_are_found(self):
        self.assertIn("Native button without accessible text or label",
                      a11y.check_content("<button onClick={() => {}}></button>"))
        self.assertIn("Native input without id, name, aria-label, or aria-labelledby",
                      a11y.check_content("<input onChange={(e) => set(e.target.value)} />"))
        self.assertIn("Autoplay media should be muted",
                      a11y.check_content("<video autoPlay onEnded={() => next()} />"))


class TestUxAudit(unittest.TestCase):
    def test_a11_css_scroll_progress_selector_is_not_js_scroll_code(self):
        css = ".scroll-progress { animation: grow linear; animation-timeline: scroll(); }\n"
        auditor = ux_audit(css, "progress.css")
        self.assertEqual(auditor.issues, [])
        self.assertEqual(texts(ux_audit("<p>Scroll down to see your progress</p>"), "throttling"), [])
        handler = "window.addEventListener('scroll', () => { bar.style.width = progress(window.scrollY) })\n"
        self.assertEqual(len(texts(ux_audit(handler, "app.tsx"), "throttling")), 1)

    def test_a12_img_alt_after_an_arrow_function_or_in_a_comment(self):
        alt = "Missing img alt text"
        self.assertEqual(texts(ux_audit('<img onError={() => setErr(true)} alt="Logo" src="/a.png" />'), alt), [])
        self.assertEqual(texts(ux_audit('{/* <img src="/a.png"> */}<p>x</p>'), alt), [])
        self.assertEqual(texts(ux_audit('<img alt = "x" src="/a.png">', "page.html"), alt), [])
        self.assertEqual(len(texts(ux_audit('<img onError={() => x} src="/a.png" />'), alt)), 1)
        self.assertEqual(texts(ux_audit("<img {...props} />"), alt), [])
        # a PHP block is masked as {...}: it is not a spread, so the missing alt is still found
        self.assertEqual(len(texts(ux_audit('<img src="<?= base_url(\'a.png\') ?>">', "view.php"), alt)), 1)

    def test_a12_hidden_and_button_inputs_need_no_label(self):
        labels = "Form inputs without labels"
        for snippet in ('<form><input type="hidden" name="csrf" value="x" /><button>Go</button></form>',
                        '<form><input type="submit" value="Send" /></form>',
                        '<span id="l">Name</span><input aria-labelledby="l" />'):
            with self.subTest(snippet):
                self.assertEqual(texts(ux_audit(snippet, "page.html"), labels), [])
        self.assertEqual(len(texts(ux_audit('<form><input type="text" name="q" /></form>', "page.html"), labels)), 1)

    def test_m15_serial_position_reads_link_text(self):
        nav = '<nav><Link to="/">Home</Link><Link to="/a">A</Link><Link to="/b">B</Link><Link to="/c">Contact</Link></nav>'
        self.assertEqual(texts(ux_audit(nav), "Serial Position"), [])
        nav_last_plain = nav.replace("Contact", "Blog")
        self.assertEqual(len(texts(ux_audit(nav_last_plain), "Serial Position")), 1)

    def test_m15_color_heuristics(self):
        self.assertEqual(texts(ux_audit('<div class="bg-gray-50 text-gray-900">ok</div>'), "low-contrast"), [])
        self.assertEqual(len(texts(ux_audit('<div class="bg-white text-gray-200">x</div>'), "low-contrast")), 1)
        self.assertEqual(len(texts(ux_audit('<div class="bg-zinc-900 text-gray-800">x</div>'), "low-contrast")), 1)
        self.assertEqual(texts(ux_audit('<div style="border: 1px solid #000">x</div>'), "Pure black"), [])
        self.assertEqual(len(texts(ux_audit(".t { color: #000; }", "a.css"), "Pure black")), 1)
        # red and near-black are not blue; "menu" is every navigation, not food
        self.assertEqual(texts(ux_audit('<p style="color:#FF0000; background:#1a1a1a">Our menu</p>'), "Blue color"), [])
        self.assertEqual(len(texts(ux_audit('<p style="color:#2563eb">Fresh food daily</p>'), "Blue color")), 1)

    def test_m15_small_target_after_an_arrow_function(self):
        self.assertEqual(len(texts(ux_audit('<button onClick={() => go()} className="h-4">Go</button>'), "Fitts")), 1)

    def test_m15_dead_checks_now_read_their_values(self):
        self.assertEqual(len(texts(ux_audit(".t { text-shadow: 0 0 4px red, 0 0 8px red; }", "g.css"), "Text glow")), 1)
        self.assertEqual(texts(ux_audit(".t { text-shadow: 0 1px 2px #333; }", "g.css"), "Text glow"), [])
        weights = texts(ux_audit('<p class="font-medium">a</p><p class="font-semibold">b</p>'), "Adjacent font weights")
        self.assertEqual(len(weights), 1)
        self.assertIn("500/600", weights[0])

    def test_m15_heading_line_height_message_matches_the_threshold(self):
        found = texts(ux_audit('<h1 style="line-height: 1.8">T</h1>', "page.html"), "Heading has line-height")
        self.assertEqual(len(found), 1)
        self.assertIn("(>1.5)", found[0])
        self.assertEqual(texts(ux_audit('<h1 style="line-height: 1.4">T</h1>', "page.html"), "Heading has line-height"), [])

    def test_b11_findings_name_the_relative_path(self):
        with TempProject() as project:
            project.write("app/a/page.tsx", '<img src="/x.png">')
            project.write("app/b/page.tsx", "<p>ok</p>")
            code, out = run_main(ux, [str(project.root)])
        self.assertEqual(code, 1)
        self.assertIn("[Accessibility] app/a/page.tsx: Missing img alt text", out)

    def test_a13_json_output_when_skipped(self):
        with TempProject() as project:
            code, out = run_main(ux, [str(project.root), "--json"])
        self.assertEqual(code, 3)
        data = json.loads(out)  # review 6 (A13): only JSON, the verdict is a value in it
        self.assertEqual(data["status"], "skipped")
        self.assertEqual(data["verdict"], "SKIPPED (no frontend source files found)")


class TestMobileTouchTargets(unittest.TestCase):
    """G-01 (decision 2): only touchable widgets and their styles; 10-43 is below the 44 minimum."""

    FLUTTER = "import 'package:flutter/material.dart';\n"
    RN = "import { View, Pressable, StyleSheet } from 'react-native';\n"

    def targets(self, content, name):
        return texts(mobile_audit(content, name), "[Touch Target]")

    def test_spacers_icons_and_avatars_are_not_targets(self):
        flutter = self.FLUTTER + (
            "Widget build(c) => Column(children: [Text('a'), SizedBox(height: 16),\n"
            "  IconButton(icon: Icon(Icons.close, size: 16), onPressed: close),\n"
            "  Container(width: 32, height: 32, child: Image.asset('a.png'))]);\n")
        self.assertEqual(self.targets(flutter, "main.dart"), [])
        rn = self.RN + "const styles = StyleSheet.create({ icon: { width: 24, height: 24 }, avatar: { width: 32 } });\n"
        self.assertEqual(self.targets(rn, "a.tsx"), [])

    def test_small_touchables_are_found(self):
        cases = {
            "wrapper.dart": self.FLUTTER + "SizedBox(width: 30, height: 30, child: IconButton(icon: x, onPressed: f))\n",
            "child.dart": self.FLUTTER + "InkWell(onTap: f, child: Container(width: 36, height: 36))\n",
            "own.dart": self.FLUTTER + "GestureDetector(onTap: f, child: x)\nMaterialButton(height: 30, onPressed: f)\n",
            "inline.tsx": self.RN + "<Pressable onPress={() => go()} style={{ width: 30, height: 40 }} />\n",
            "ref.tsx": self.RN + "<Pressable style={styles.tap} />\nconst styles = StyleSheet.create({ tap: { height: 43 } });\n",
            "named.tsx": self.RN + "const styles = StyleSheet.create({ closeButton: { width: 20 } });\n",
        }
        expected = {"wrapper.dart": 2, "child.dart": 2, "own.dart": 1, "inline.tsx": 2, "ref.tsx": 1, "named.tsx": 1}
        for name, content in cases.items():
            with self.subTest(name):
                self.assertEqual(len(self.targets(content, name)), expected[name], self.targets(content, name))

    def test_44_and_larger_or_percent_pass(self):
        rn = self.RN + "<Pressable style={{ width: 44, height: 48, minWidth: 20 }} />\nconst s = { button: { width: '30%' } };\n"
        self.assertEqual(self.targets(rn, "ok.tsx"), [])


class TestMobileHeuristics(unittest.TestCase):
    """M16: React Native units and the broken color regexes."""

    RN = "import { Text } from 'react-native';\n"

    def test_react_native_units(self):
        self.assertEqual(texts(mobile_audit(self.RN + "const s = { lineHeight: 24 };\n", "a.tsx"), "lineHeight"), [])
        self.assertEqual(len(texts(mobile_audit(self.RN + "const s = { lineHeight: 2.2 };\n", "a.tsx"), "lineHeight")), 1)
        self.assertEqual(texts(mobile_audit(self.RN + "const s = { fontSize: 24 };\n", "a.tsx"), " sp "), [])

    def test_color_regexes(self):
        self.assertEqual(texts(mobile_audit(self.RN + "const a = '#E91E63'; const b = '#ffffff';\n", "a.tsx"), "low contrast"), [])
        self.assertEqual(len(texts(mobile_audit(self.RN + "const a = '#EEEEEE'; const b = '#ffffff';\n", "a.tsx"), "low contrast")), 1)
        self.assertEqual(texts(mobile_audit(self.RN + "const a = '#800000';\n", "a.tsx"), "Hardcoded gray"), [])
        self.assertEqual(len(texts(mobile_audit(self.RN + "const a = '#808080';\n", "a.tsx"), "Hardcoded gray")), 1)
        self.assertEqual(texts(mobile_audit(self.RN + "const c = isLight ? light : dark;\n", "a.tsx"), "No dark mode"), [])

    def test_multi_line_scrollview_map_is_found(self):
        rn = ("import { ScrollView } from 'react-native';\nconst L = () => (\n<ScrollView>\n"
              "  {items.map(i => <Item key={i.id} />)}\n</ScrollView>);\n")
        self.assertEqual(len(texts(mobile_audit(rn, "list.tsx"), "ScrollView with .map()")), 1)
        form = "import { ScrollView } from 'react-native';\n<ScrollView>\n  <Form />\n</ScrollView>\nconst n = rows.map(r => r.id);\n"
        self.assertEqual(texts(mobile_audit(form, "form.tsx"), "ScrollView with .map()"), [])

    def test_no_bare_except_left(self):
        self.assertNotIn("except:", (AUDITS_DIR / "mobile_audit.py").read_text("utf-8"))


class TestI18nLocaleLayout(unittest.TestCase):
    """G-03 (decision 4) and A14: only a locale layout's JSON files are languages."""

    def languages(self, files):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            report = i18n.audit(project.root)
        return report["locale_check"]["languages"], report["locale_check"]["issues"]

    def test_g03_non_locale_json_next_to_a_flat_layout(self):
        languages, issues = self.languages({
            "locales/en.json": '{"a": 1, "b": 2}', "locales/pt-BR.json": '{"a": 1, "b": 2}',
            "locales/config.json": '{"x": 1}'})
        self.assertEqual((languages, issues), (["en", "pt-BR"], []))

    def test_g03_non_locale_json_next_to_a_nested_layout(self):
        languages, issues = self.languages({
            "locales/en/common.json": '{"a": 1}', "locales/de/common.json": '{"a": 1}', "locales/config.json": '{"x": 1}'})
        self.assertEqual((languages, issues), (["de", "en"], []))

    def test_a14_locale_named_data_file_outside_a_locale_folder(self):
        languages, issues = self.languages({
            "locales/en.json": '{"a": 1, "b": 2}', "locales/pt.json": '{"a": 1, "b": 2}', "data/id.json": '{"rows": []}',
            "src/ast.json": '{"type": "Program"}'})
        self.assertEqual((languages, issues), (["en", "pt"], []))

    def test_flat_locale_files_without_a_locale_folder_name_still_count(self):
        languages, issues = self.languages({"src/en.json": '{"a": 1, "b": 2}', "src/fr.json": '{"a": 1}'})
        self.assertEqual(languages, ["en", "fr"])
        self.assertEqual(len(issues), 1)

    def test_b11_dunder_tests_folder_is_skipped(self):
        languages, _ = self.languages({
            "locales/en.json": '{"a": 1}', "locales/fr.json": '{"a": 1}', "src/__tests__/locales/de.json": '{}'})
        self.assertEqual(languages, ["en", "fr"])


class TestSeoChecker(unittest.TestCase):
    """M18."""

    HEAD = '<html><head><title>T</title><meta name="description" content="d"></head><body>{}</body></html>'

    def test_img_alt_parsing(self):
        for snippet in ('<img onLoad={() => setOk(1)} alt="x" src="/a.png" />', '{/* <img src="/a.png"> */}',
                        '<img alt = "x" src="/a.png">', "<img {...props} />"):
            with self.subTest(snippet):
                self.assertNotIn("Image missing alt attribute", seo.check_content(snippet))
        self.assertIn("Image missing alt attribute", seo.check_content('<img onLoad={() => x} src="/a.png" />'))

    def test_open_graph_is_not_blog_or_dialog(self):
        self.assertIn("Missing Open Graph tags", seo.check_content(self.HEAD.format("blog: dialog: x")))
        page = self.HEAD.replace("</head>", '<meta property="og:title" content="T"></head>').format("x")
        self.assertNotIn("Missing Open Graph tags", seo.check_content(page))

    def test_a_seo_component_writes_the_head(self):
        head = '<Head><meta charSet="utf-8" /></Head>\n'
        self.assertEqual(seo.check_content(head + '<NextSeo title="x" />\n'), [])
        self.assertIn("Missing <title> tag", seo.check_content(head + "<Hero />\n"))

    def test_service_store_and_story_pages(self):
        for name in ("services.html", "our-story.php", "store.html"):
            self.assertTrue(seo.is_page_file(Path(name)), name)
        for name in ("Button.stories.tsx", "store.tsx", "userService.tsx"):
            self.assertFalse(seo.is_page_file(Path(name)), name)


class TestApiValidator(unittest.TestCase):
    """G-19 (decision: a warning) and A16."""

    def test_missing_error_handling_is_a_warning(self):
        with TempProject() as project:
            project.write("api/__init__.py", "")
            project.write("routes/index.ts", "import users from './users';\nexport default [users];\n")
            code, out = run_main(api, [str(project.root)])
        self.assertEqual(code, 0, out)
        self.assertIn("[!] No error handling found", out)

    def test_empty_json_spec_fails_like_yaml(self):
        for content in ("{}", "[]"):
            with self.subTest(content), TempProject() as project:
                project.write("openapi.json", content)
                code, out = run_main(api, [str(project.root)])
            self.assertEqual(code, 1, out)
        with TempProject() as project:
            project.write("openapi.json", json.dumps({
                "openapi": "3.0.3", "info": {"title": "T", "version": "1", "description": "d"},
                "paths": {"/a": {"get": {"summary": "s", "responses": {"200": {"description": "ok"}}}}}}))
            code, out = run_main(api, [str(project.root)])
        self.assertEqual(code, 0, out)


class TestReactPerformance(unittest.TestCase):
    """B10."""

    def test_a_version_tag_is_not_the_next_package(self):
        with TempProject() as project:
            project.write("package.json", json.dumps({"dependencies": {"vue": "3.5.0", "vue-router": "next"}}))
            checker = react.PerformanceChecker(str(project.root))
        self.assertFalse(checker.is_next_project)
        self.assertFalse(checker.is_react_project)
        with TempProject() as project:
            project.write("package.json", "\ufeff" + json.dumps({"dependencies": {"next": "15.0.0", "react": "19.0.0"}}))
            checker = react.PerformanceChecker(str(project.root))
        self.assertTrue(checker.is_next_project)

    def test_img_source_after_an_arrow_function(self):
        self.assertFalse(react.PerformanceChecker._has_optimizable_img('<img onError={() => x} src="/a.svg" />'))
        self.assertTrue(react.PerformanceChecker._has_optimizable_img('<img onError={() => x} src="/a.png" />'))


# A page for the script of playwright_runner.py, on Node.js: elements with a tag, attributes, a text and children.
PAGE_STUB = """
const node = ({ tag, attrs = {}, text = '', children = [] }) => {
  const inside = children.map(node);
  return {
    tagName: tag.toUpperCase(), type: attrs.type || '', id: attrs.id || '', innerText: text, textContent: text, labels: [],
    getAttribute: name => attrs[name] ?? null, closest: () => null, checkVisibility: () => true,
    querySelectorAll: selector => select(inside, selector),
  };
};
const select = (list, selector) => list.filter(el => selector.split(',').some(part => {
  const [, tag, not, name] = part.trim().match(/^(?:svg )?(\\w*)(?:(:not\\()?\\[([\\w-]+)[^\\]]*\\]\\)?)?$/);
  if (tag && el.tagName !== tag.toUpperCase()) return false;
  if (name === 'type') return el.type !== 'hidden';
  return !name || (el.getAttribute(name) !== null) !== Boolean(not);
}));
const page = JSON.parse(process.argv[1]).map(node);
globalThis.CSS = { escape: String };
globalThis.document = {
  querySelectorAll: selector => select(page, selector), querySelector: () => null,
  getElementById: id => page.find(el => el.id === id) || null,
};
console.log(JSON.stringify((%s)()));
"""


class TestPlaywrightRunner(unittest.TestCase):
    """A9, G-04, M25 (the page itself needs a browser; these check the decisions around it)."""

    def test_unsupported_platform_message_is_a_missing_browser(self):
        self.assertTrue(playwright.browser_missing("Chromium distribution 'msedge' is not supported on linux"))
        self.assertTrue(playwright.browser_missing("Executable doesn't exist at /x"))
        self.assertFalse(playwright.browser_missing("sandbox crashed"))
        self.assertIn("Chromium that Playwright already has", playwright.NO_BROWSER_REASON)

    def unnamed(self, *elements):
        """The names of the counts that are not zero, for a page with these elements."""
        def evaluate(script):
            done = subprocess.run([shutil.which("node"), "-e", PAGE_STUB % script, json.dumps(elements)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)

        page = unittest.mock.MagicMock(url="http://localhost:9/")
        page.goto.return_value = unittest.mock.Mock(status=200, headers={"content-type": "text/html"})
        page.title.return_value = "Home"
        page.evaluate.side_effect = evaluate
        browser = unittest.mock.MagicMock()
        browser.new_context.return_value.new_page.return_value = page
        with unittest.mock.patch.object(playwright, "sync_playwright", unittest.mock.MagicMock()), \
                unittest.mock.patch.object(playwright, "launch_installed", return_value=browser):
            found = playwright.run_test("http://localhost:9/", False, True, 30000)["accessibility"]
        return [key for key in ("inputs_without_label", "buttons_without_name", "links_without_name") if found[key]]

    @unittest.skipUnless(shutil.which("node"), "Node.js is not on PATH")
    def test_accessible_name_rules_in_the_page_script(self):
        def element(tag, *children, **attrs):
            return {"tag": tag, "attrs": {name.replace("_", "-"): value for name, value in attrs.items()}, "children": children}

        def link(child):
            return element("a", child, href="/")

        label = {"tag": "span", "attrs": {"id": "name"}, "text": "Name"}
        named = [
            element("input", type="submit"), element("input", type="reset"), element("input", type="button", value="Go"),
            element("input", type="image", alt="Go"), element("input", type="text", placeholder="Name"),
            element("input", type="text", aria_labelledby="name"), element("button", aria_labelledby="other name"),
            element("button", title="Close"), link(element("img", alt="Home")), link(element("i", aria_label="Home")),
            link({"tag": "title", "text": "Home"}),  # of an <svg>
        ]
        for item in named:
            with self.subTest(item):
                self.assertEqual(self.unnamed(label, item), [])
        for item, count in (
                (element("input", type="button"), "inputs_without_label"), (element("input", type="image"), "inputs_without_label"),
                (element("input", type="text", aria_labelledby="other"), "inputs_without_label"),
                (element("button", aria_labelledby="other"), "buttons_without_name"),
                (link(element("img", alt="")), "links_without_name"), (link({"tag": "title", "text": " "}), "links_without_name")):
            with self.subTest(item):
                self.assertEqual(self.unnamed(label, item), [count])

    def test_install_hint_pins_a_version(self):
        with unittest.mock.patch.object(playwright, "sync_playwright", None):
            result = playwright.run_test("http://localhost:9", False, False, 1000)
        self.assertIn("playwright==<version>", result["fix"])

    def test_non_html_response_is_skipped_not_failed(self):
        class Response:
            status = 200
            headers = {"content-type": "application/json; charset=utf-8"}

        class Page:
            url = "http://localhost:9/api"

            def on(self, *args):
                pass

            def goto(self, *args, **kwargs):
                return Response()

            def title(self):
                return ""

            def evaluate(self, script):
                return {"images_total": 0, "images_without_alt": 0, "buttons_without_name": 0, "links_without_name": 0,
                        "inputs_without_label": 0, "h1_count": 0, "interactive_count": 0}

            def locator(self, selector):
                return unittest.mock.Mock(count=lambda: 0)

        class Context:
            def new_page(self):
                return Page()

            def close(self):
                pass

        class Browser:
            def new_context(self, **kwargs):
                return Context()

            def close(self):
                pass

        class Runtime:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with unittest.mock.patch.object(playwright, "sync_playwright", Runtime), \
                unittest.mock.patch.object(playwright, "launch_installed", lambda runtime: Browser()):
            result = playwright.run_test("http://localhost:9/api", False, False, 1000)
            code, out = run_main(playwright, ["http://localhost:9/api"])
        self.assertEqual(result["status"], "skipped")
        self.assertIn("application/json", result["reason"])
        self.assertEqual(code, 3)
        self.assertIn("SKIPPED (the URL did not return an HTML page", out)



if __name__ == "__main__":
    unittest.main()
