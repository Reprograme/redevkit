"""1.5.3 audit, slice AUU-W: accessibility_checker, seo_checker, geo_checker and ux_audit.

Each class names the finding it covers (AUU-*, SKF-*, TAB-*). Every rule is checked in both directions: the
reported case, and the nearest code that must keep its verdict.
"""
from __future__ import annotations

import json
import time
import unittest

from audit_helpers import TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
seo = load_audit("seo_checker")
geo = load_audit("geo_checker")
ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")
i18n = load_audit("i18n_checker")

BUTTON = "Native button without accessible text or label"
INPUT = "Native input without id, name, aria-label, or aria-labelledby"
CLICK = "Non-interactive element with onClick lacks role, tabIndex, or keyboard handler"
ROLE_BUTTON = "role='button' requires tabIndex and a keyboard handler"
LANG = "Missing lang attribute on <html>"
SKIP = "Document body is missing a skip-to-main-content link"
TABINDEX = "Avoid positive tabIndex values"
AUTOPLAY = "Autoplay media should be muted"
TITLE, DESCRIPTION, OPEN_GRAPH = "Missing <title> tag", "Missing meta description", "Missing Open Graph tags"
HEAD_ISSUES = [TITLE, DESCRIPTION, OPEN_GRAPH]
ALT = "Image missing alt attribute"


def ux_audit(content: str, name: str = "page.tsx"):
    with TempProject() as project:
        project.write(name, content)
        auditor = ux.UXAuditor()
        auditor.audit_file(str(project.root / name))
    return auditor


def texts(found, marker: str):
    return [text for text in found if marker in text]


class SourceCase(unittest.TestCase):
    def reports(self, check, issue, sources):
        for source in sources:
            with self.subTest(source, reported=True):
                self.assertIn(issue, check(source))

    def accepts(self, check, issue, sources):
        for source in sources:
            with self.subTest(source, reported=False):
                self.assertNotIn(issue, check(source))


class PageCase(SourceCase):
    """SEO and GEO verdicts of a file of a project."""

    def seo(self, name, content):
        with TempProject() as project:
            return seo.check_page(project.write(name, content), project.root)["issues"]

    def geo(self, files, page=None):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            page = page or next(iter(files))
            return geo.check_page(project.root / page, project.root)

    def geo_main(self, files, folder=""):
        with TempProject(subdir=folder) as project:
            for name, content in files.items():
                project.write(name, content)
            return run_main(geo, [str(project.root)])


class TestAuu03InertiaHead(PageCase):
    def test_the_head_component_of_a_page(self):
        for head in ('<Head title="Users" />', "<Head><title>Users</title></Head>"):
            for package in ("@inertiajs/react", "@inertiajs/inertia-react"):
                page = f"import {{ Head, Link }} from '{package}'\nexport default () => <>{head}<h1>Users</h1></>\n"
                with self.subTest(page):
                    self.assertEqual(self.seo("resources/js/Pages/Users/Index.jsx", page), [])

    def test_other_heads_are_still_judged(self):
        head = "<html lang='en'><head>{}</head><body><h1>x</h1></body></html>"
        importmap = '<script type="importmap">{"imports": {"@inertiajs/react": "/r.js"}}</script>'
        self.assertEqual(self.seo("index.html", head.replace("{}", importmap)), HEAD_ISSUES)
        page = "// import { Head } from '@inertiajs/react'\nimport Head from './Head'\nexport default () => <Head title='x' />\n"
        self.assertEqual(self.seo("src/pages/a.jsx", page), HEAD_ISSUES)


class TestAuu04PublicPages(PageCase):
    VITE = ('<!doctype html>\n<html lang="en">\n  <head><title>app</title></head>\n  <body>\n    <div id="root"></div>\n'
            '    <script type="module" src="/src/main.tsx"></script>\n  </body>\n</html>\n')
    PAGE = "<html><body><main><h1>T</h1><h2>a</h2><h2>b</h2></main></body></html>"

    def test_an_app_shell_is_not_a_page(self):
        shells = {
            "vite": self.VITE,
            "vite ssr": self.VITE.replace("></div>", "><!--app-html--></div>"),
            "create react app": self.VITE.replace("<div", "<noscript>You need to enable JavaScript.</noscript><div"),
            "two containers": self.VITE.replace("<div", '<div id="modal"></div><div'),
            "spinner": self.VITE.replace("></div>", '><div class="spinner"><span></span></div></div>'),
            "mounted on the body": self.VITE.replace('<div id="root"></div>', ""),
            "angular": '<!doctype html><html><head><base href="/"></head><body><app-root></app-root></body></html>',
            "sveltekit": '<!doctype html><html><head>%sveltekit.head%</head><body><div style="display: contents">'
                         "%sveltekit.body%</div></body></html>",
        }
        for label, shell in shells.items():
            with self.subTest(label):
                code, out = self.geo_main({"index.html": shell, "src/App.tsx": "export default () => <h1>x</h1>"})
                self.assertEqual(code, 3, out)
                self.assertRegex(out, r"(?m)^SKIPPED \(no public web pages found")
                self.assertIn("index.html", out)  # says which file it did not judge

    def test_a_component_template_is_not_a_page(self):
        for name in ("button", "button.component"):
            with self.subTest(name):
                code, out = self.geo_main({f"src/app/{name}.html": "<button>{{ label }}</button>", f"src/app/{name}.ts": "x"})
                self.assertEqual(code, 3, out)

    def test_documents_are_still_judged(self):
        for label, files in {
                "no heading": {"index.html": "<html><body><p>x</p></body></html>"},
                "empty body": {"index.html": "<html><body></body></html>"},
                "fragment": {"about.html": "<p>x</p>"},
                "with a script of its own": {"about.html": "<!doctype html><body><p>x</p></body>", "about.ts": "x"},
                "loading text": {"index.html": self.VITE.replace("></div>", ">Welcome</div>")}}.items():
            with self.subTest(label):
                code, out = self.geo_main(files)
                self.assertEqual(code, 1, out)
        self.assertEqual(self.geo_main({"index.html": self.PAGE})[0], 0)
        self.assertEqual(self.geo_main({"index.html": self.VITE.replace("></div>", "><h1>T</h1><h2>a</h2><h2>b</h2></div>")})[0], 0)

    def test_a_shell_next_to_pages_is_named_and_does_not_count(self):
        code, out = self.geo_main({"index.html": self.VITE, "about.html": self.PAGE})
        self.assertEqual(code, 0, out)
        self.assertIn("Found 1 public pages", out)
        self.assertIn("index.html", out)


class TestAuu05CustomElements(SourceCase):
    def test_names_with_a_hyphen_are_not_native_elements(self):
        for source in ("<button-group></button-group>", "<input-otp></input-otp>", "<video-player autoplay></video-player>",
                       "<select-menu></select-menu>", "<div-x onclick='a()'></div-x>", "<button>Save</button><button-group></button-group>"):
            with self.subTest(source):
                self.assertEqual(a11y.check_content(source), [])
        self.assertEqual(seo.check_content("<img-comparison-slider></img-comparison-slider><head-banner></head-banner>"), [])
        self.assertFalse(ux.has_img_without_alt("<img-comparison-slider></img-comparison-slider>"))
        self.assertFalse(ux.needs_form_labels("<input-otp></input-otp>"))

    def test_native_elements_and_dotted_components(self):
        for source, issue in (("<button></button>", BUTTON), ("<input/>", INPUT), ("<video autoplay></video>", AUTOPLAY),
                              ("<button><button-icon></button-icon></button>", None)):
            with self.subTest(source):
                self.assertEqual(a11y.check_content(source), [issue] if issue else [])
        self.assertEqual(a11y.check_content("<Label.Root>Name <input /></Label.Root>"), [])


class TestAuu06NothingIsCutInSilence(unittest.TestCase):
    def run_audit(self, module, files, *options):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            return run_main(module, [str(project.root), *options])

    def report(self, out):
        return json.loads(out[out.index("\n{\n"):])

    def test_seo_ties_each_problem_to_its_file(self):
        files = {f"p{n}.html": '<img src="a.png">' for n in range(8)}
        files["zz.html"] = ('<html><head><title>T</title><meta property="og:title" content="T"></head>'
                            "<body><h1>x</h1></body></html>")
        code, out = self.run_audit(seo, files)
        self.assertEqual(code, 1)
        self.assertIn(f"zz.html: {DESCRIPTION}", out)
        for n in range(8):
            self.assertIn(f"p{n}.html: {ALT}", out)
        report = self.report(out)
        self.assertEqual(len(report["findings"]), 9)
        self.assertIn({"file": "zz.html", "issues": [DESCRIPTION]}, report["findings"])

    def test_accessibility_lists_every_file(self):
        code, out = self.run_audit(a11y, {f"p{n:02}.html": "<button></button>" for n in range(25)})
        self.assertEqual(code, 1)
        for n in range(25):
            self.assertIn(f"\np{n:02}.html:\n  - {BUTTON}", out)
        self.assertEqual(len(self.report(out)["findings"]), 25)

    def test_ux_mobile_and_i18n(self):
        code, out = self.run_audit(ux, {f"p{n:02}.tsx": '<img src="a.png">' for n in range(14)})
        self.assertEqual((code, out.count("Missing img alt text")), (1, 14))
        rn = "import { Pressable } from 'react-native';\n<Pressable style={{ width: 20 }} />\n"
        code, out = self.run_audit(mobile, {f"p{n:02}.tsx": rn for n in range(14)})
        self.assertEqual((code, out.count("[Touch Target]")), (1, 14))
        files = {f"p{n:02}.tsx": f"<button>Delete account number {'x' * n}</button>" for n in range(40)}
        _, out = self.run_audit(i18n, files, "--strict")
        self.assertEqual(out.count("[MEDIUM]"), 40)

    def test_a_shortened_list_says_so(self):
        for module, files in (
                (seo, {f"p{n:03}.html": '<img src="a.png">' for n in range(230)}),
                (a11y, {f"p{n:03}.html": "<button></button>" for n in range(230)}),
                (ux, {f"p{n:03}.tsx": '<img src="a.png">' for n in range(230)})):
            with self.subTest(module.__name__):
                self.assertRegex(self.run_audit(module, files)[1], r"\.\.\. and 30 more")
        # warnings are advisory: the text shows the first ones and says how many are left
        _, out = self.run_audit(ux, {f"p{n:02}.tsx": "<h1>a</h1>" for n in range(20)})
        total = int(out.split("[*] WARNINGS (")[1].split(")")[0])
        self.assertIn(f"... and {total - 15} more", out)

    def test_geo_shows_every_issue_of_a_failing_page(self):
        _, out = self.run_audit(geo, {"blog/a.html": "<p>x</p>"})
        for issue in ("No H1", "two H2", "no author", "no publication date"):
            self.assertIn(issue, out)


class TestAuu07To09Names(SourceCase):
    def test_auu07_an_empty_icon_element_names_nothing(self):
        self.reports(a11y.check_content, BUTTON, (
            '<button><i class="fa fa-trash"></i></button>', '<button><span class="icon-close"></span></button>',
            '<button><i class="fa fa-x" aria-hidden="true"></i></button>', "<button>\n  <span></span><span></span>\n</button>",
            "<button onClick={() => go()}><i className={icon} /></button>"))

    def test_auu07_names_that_the_source_shows_or_a_script_writes(self):
        self.accepts(a11y.check_content, BUTTON, (
            '<button><i class="fa fa-trash"></i> Delete</button>', '<button><i class="material-icons">close</i></button>',
            '<button><i class="fa fa-x"></i><span class="sr-only">Close</span></button>', "<button><i class='x'></i>{label}</button>",
            '<button><span v-text="label"></span></button>', '<button><span id="label"></span></button>',
            '<button><i class="x" aria-label="Close"></i></button>', '<button aria-label="Close"><i class="x"></i></button>',
            '<button><span [innerHTML]="label"></span></button>', '<button><span [textContent]="label"></span></button>',
            '<button><span th:text="#{save}"></span></button>', "<button><span ref={label} /></button>",
            '<button><span translate="SAVE"></span></button>', '<button><span data-i18n="save"></span></button>'))
        self.reports(a11y.check_content, BUTTON, ('<button><i translate="no" class="x"></i></button>',))

    def test_auu08_a_comment_is_no_name(self):
        self.reports(a11y.check_content, BUTTON, (
            "<button onClick={x}>{/* close icon */}<svg><path/></svg></button>", "<button>{/* TODO */}</button>"))
        self.accepts(a11y.check_content, BUTTON, ("<button>{/* c */}{label}</button>", "<button>{/* c */}Close</button>"))

    def test_auu09_empty_values(self):
        self.reports(a11y.check_content, BUTTON, ('<button aria-label=""></button>', "<button aria-label={''}></button>"))
        self.reports(a11y.check_content, INPUT, (
            '<input aria-label="">', '<input aria-labelledby="">', '<input title="">', '<input aria-label={""} />'))
        self.reports(a11y.check_content, LANG, ('<html lang="">', "<html lang={''}>", '<html lang=" ">'))
        self.accepts(a11y.check_content, BUTTON, ("<button aria-label={label}></button>", '<button :aria-label="x"></button>'))
        self.accepts(a11y.check_content, LANG, (
            "<html lang={locale}>", '<html th:lang="${l}">', '<html lang="{{ $l }}">', '<html lang="{...}">', "<html lang=en>"))
        link = '<a href="/" {}><img src="/a.png" alt=""></a>'
        self.assertEqual(len(seo.check_content(link.replace("{}", 'aria-label=""'))), 1)
        self.assertEqual(seo.check_content(link.replace("{}", 'aria-label="Home"')), [])


class TestAuu10SlashesInText(SourceCase):
    def test_text_hides_nothing(self):
        self.reports(a11y.check_content, BUTTON, (
            "<p>a // b</p><button></button>", "<p>see //cdn.example.com</p><button></button>",
            "<p><b>a</b> // b</p><button></button>", "<p>{a} // b</p><button></button>", "<p onClick={() => go()}>a // b // c</p><button></button>",
            "<html lang='x'><body><p class=\"x\">a, // b</p><button></button></body></html>"))
        self.assertEqual(seo.check_content('<p>a // b</p><img src="a.png">'), [ALT])
        self.assertEqual(len(ux_audit('<p>a // b</p><img src="a.png">').issues), 1)

    def test_comments_are_still_removed(self):
        image = '<img src="/a.png">'
        self.accepts(seo.check_content, ALT, (
            f"<script>go(); // {image}\n</script>", f"const f = () => // {image}\n  1", f"useState<string>() // {image}",
            f"const a = <b>x</b> // {image}", f"  <Foo /> // {image}\n", f"x ? <Foo /> : null // {image}",
            f"<ul>{{list.map((x) => ( // {image}\n  <li /> ))}}</ul>", f"<div\n  a={{b}} // {image}\n/>", f"// {image}"))

    def test_a_long_line_is_linear(self):
        for unit in ("<p> // ", "<p>{ // } ", "<a b={ // ", "a // "):
            started = time.monotonic()
            a11y.strip_comments("<p>" + unit * (150_000 // len(unit)))
            self.assertLess(time.monotonic() - started, 15, unit)


class TestAuu11And12(SourceCase):
    def test_auu11_only_the_attribute_counts(self):
        self.accepts(a11y.check_content, TABINDEX, (
            "const tabIndex = 2; return <div>{tabIndex}</div>", "function Tab({ tabIndex = 1 }) { return <b>x</b> }",
            "<Foo render={() => { const tabIndex = 2; return tabIndex }} />", "<p>tabindex=3</p>", '<div data-tabindex="2" />',
            "<div tabIndex={-1} />"))
        self.reports(a11y.check_content, TABINDEX, (
            "<div tabIndex={2}/>", '<p tabindex="3">', "<Box tabIndex={5}/>", '<my-box tabindex="1">', '<Tabs.Item tabIndex="1" />',
            '<li :tabindex="2">', "<A icon={<B tabIndex={2} />} />", "ref.current.tabIndex = 2"))

    def page(self, body):
        return f'<html lang="en"><body>{body}</body></html>'

    def test_auu12_navigation_after_the_content(self):
        nav = '<nav><a href="/x">X</a></nav>'
        self.accepts(a11y.check_content, SKIP, (
            self.page(f"<main><h1>x</h1></main><footer>{nav}</footer>"), self.page("<main><article><header>x</header></article></main>"),
            self.page(f'<div role="main"><h1>x</h1>{nav}</div>'), self.page(f"<h1>x</h1><footer>{nav}</footer>")))
        self.reports(a11y.check_content, SKIP, (
            self.page(f"{nav}<main>x</main><footer>{nav}</footer>"), self.page(f"{nav}<h1>x</h1>"),
            self.page(f"<main-layout>{nav}<main>x</main></main-layout>"), self.page(f"<header>x</header><main>{nav}</main>")))


class TestAuu13LabelOfAnotherElement(SourceCase):
    def test_labels(self):
        page = '<html lang="en"><body>{}</body></html>'
        for body in ('<a href="/" title="Home">H</a><input type="text"><input type="text">', '<img alt="x" title="t"><input>',
                     '<input placeholder="Search"><input id="b"><select id="c"></select>', '<nav aria-label="Main"></nav><input>'):
            with self.subTest(body):
                self.assertTrue(ux.needs_form_labels(page.replace("{}", body)))
        for body in ('<label for="a">A</label><input id="a">', '<input placeholder="Search"><input aria-label="B">',
                     '<Label htmlFor="a">A</Label><input id="a" />'):
            with self.subTest(body):
                self.assertFalse(ux.needs_form_labels(page.replace("{}", body)))


class TestAuu14And28PurpleBan(unittest.TestCase):
    MARK = "PURPLE DETECTED"

    def verdict(self, content, name="a.css"):
        auditor = ux_audit(content, name)
        return bool(texts(auditor.issues, self.MARK)), bool(texts(auditor.warnings, "Pale purple"))

    def test_every_notation_of_a_purple(self):
        for value in ("#7e22ce", "#800080", "#d946ef", "#9b59b6", "#6b21a8", "#c026d3", "#7E22CEFF", "#80f", "rgb(139, 92, 246)",
                      "rgba(139,92,246,.6)", "rgb(139 92 246 / 80%)", "rgb(55% 36% 96%)", "oklch(0.6 0.25 300)", "oklch(60% 0.25 300deg)",
                      "oklab(0.6 0.12 -0.2)", "hsl(270, 80%, 50%)", "hsl(270 80% 50% / 1)", "hsl(0.75turn 80% 50%)", "rebeccapurple", "blueviolet", "purple",
                      "purple url(x.png)", "purple !important", "linear-gradient(90deg, purple, #fff)"):
            with self.subTest(value):
                self.assertEqual(self.verdict(f".a {{ background: {value}; }}"), (True, False))
                self.assertEqual(self.verdict(f".a {{ --brand: {value} }}"), (True, False))
        for hex_color in "8b5cf6 a855f7 9333ea 7c3aed 6d28d9 a78bfa c4b5fd".split():  # the former fixed list
            self.assertTrue(self.verdict(f".a {{ color: #{hex_color} }}")[0], hex_color)

    def test_markup_and_style_objects(self):
        for source in ("<p style={{ color: 'purple' }}>x</p>", "<p style={{ margin: 0, backgroundColor: \"violet\" }}>x</p>",
                       '<p style="color: purple">x</p>', '<p style="color: purple; margin: 0">x</p>', '<rect fill="purple" />',
                       '<rect fill="#7e22ce" />', '<p className="bg-[#7e22ce]">x</p>', '<p className="bg-purple-700">x</p>',
                       '<p className="bg-[oklch(0.6_0.25_300)]">x</p>', "<p style={{ color: '#80f' }}>x</p>"):
            with self.subTest(source):
                self.assertTrue(self.verdict(source, "a.tsx")[0])

    def test_other_colors(self):
        for value in ("#6366f1", "#4f46e5", "#ec4899", "#db2777", "#2563eb", "#6b7280", "#1e1b2e", "#111827", "#ffffff", "#e11",
                      "rgb(79, 70, 229)", "hsl(220, 80%, 50%)", "oklch(0.6 0.2 250)", "oklch(0.6 0 300)", "hsl(270 5% 50%)",
                      "rgb(from var(--a) r g b)", "var(--purple)", "indigo", "red"):
            with self.subTest(value):
                self.assertEqual(self.verdict(f".a {{ background: {value}; }}"), (False, False))

    def test_pale_tints_only_warn(self):
        for value in ("#ede9fe", "lavender", "rgba(139, 92, 246, 0.08)", "rgb(139 92 246 / 10%)"):
            with self.subTest(value):
                self.assertEqual(self.verdict(f".a {{ background: {value}; }}"), (False, True))

    def test_words_and_numbers_in_text_are_no_color(self):
        for source in ("<p>Color: purple</p>", "<p>Color: purple; size: M</p>", "<li>Cor: violeta</li>", "<p>Order #808</p>",
                       "<p>Fixes: #808 and #909</p>", '<a href="#800080">x</a>', "const p = { name: 'Shirt', label: 'Color: purple' }",
                       "const p = { name: 'Shirt', color: 'purple' }", "<option value='purple'>Purple</option>",
                       "<p>rgb and purple</p>", "&#800080;"):
            with self.subTest(source):
                self.assertEqual(self.verdict(source, "a.tsx"), (False, False))

    def test_the_same_hex_in_design_md_lifts_the_ban(self):
        with TempProject() as project:
            project.write("a.css", ".a { background: oklch(0.6 0.25 300); color: #7e22ce }")
            self.assertEqual(run_main(ux, [str(project.root)])[0], 1)
            project.write("DESIGN.md", "Surface: #1e1b2e\n")  # a dark neutral declares no purple
            self.assertEqual(run_main(ux, [str(project.root)])[0], 1)
            project.write("DESIGN.md", "Primary: #7e22ce\n")
            self.assertEqual(run_main(ux, [str(project.root)])[0], 0)


class TestAuu15And29Scroll(unittest.TestCase):
    def issues(self, source, marker):
        return len(texts(ux_audit(source).issues, marker))

    def test_auu15_an_intersection_observer_is_not_a_scroll_listener(self):
        for source in ("new IntersectionObserver(([e]) => e.target.classList.add('animate-in'))",
                       "new IntersectionObserver(cb, opts); // animate once"):
            with self.subTest(source):
                self.assertEqual(ux_audit(source).issues, [])
        listener = "el.addEventListener('scroll', () => show(progress))"
        self.assertEqual(self.issues(listener, "without throttling"), 1)

    def test_auu29_native_scroll_listeners(self):
        for source in ("window.onscroll = () => { ref.current.style.top = '1px' }", "window.onscroll = function () {\n  bar.style.width = p;\n}",
                       "window.onscroll = () => bar.style.width = p;", "document.onscroll = async (e) => { bar.style['top'] = 1 }",
                       "window.addEventListener('scroll', () => { bar.style.top = y })", "el.addEventListener(\"scroll\", function onMove(e) {\n  bar.style.height = y;\n})",
                       "window.addEventListener('scroll', () => bar.style.setProperty('left', y), { passive: true })",
                       "window.addEventListener('scroll', throttle(() => {\n  bar.style.width = p;\n}, 16))",
                       '<ul onscroll="this.style.top = 1">'):
            with self.subTest(source):
                self.assertEqual(self.issues(source, "Scroll handler"), 1)

    def test_auu29_neighbours(self):
        for source in ("window.addEventListener('scroll', () => { bar.style.transform = `scaleX(${p})` })",
                       "window.addEventListener('resize', () => { bar.style.width = w })",
                       "window.addEventListener('scroll', handle); function other() { bar.style.width = w }",
                       "window.addEventListener('scroll', handle)\nfunction other() { bar.style.width = w }",
                       "window.onscroll = handle;\nfunction other() { bar.style.width = w }", "window.onscroll = null\nbar.style.width = w",
                       "if (window.onscroll === f) { bar.style.width = w }"):
            with self.subTest(source):
                self.assertEqual(self.issues(source, "Scroll handler"), 0)


class TestAuu16HeadTags(PageCase):
    HEAD = ('<html lang="en"><head><title>T</title><meta name="description" content="d">'
            '<meta property="og:title" content="T"></head><body><h1>x</h1>{}</body></html>')

    def check(self, old, new, body=""):
        return seo.check_content(self.HEAD.replace(old, new).replace("{}", body))

    def test_what_is_not_the_tag(self):
        self.assertEqual(self.check("", ""), [])
        self.assertEqual(self.check('<meta name="description" content="d">', "", '<textarea name="description"></textarea>'), [DESCRIPTION])
        self.assertEqual(self.check("<title>T</title>", "", "<svg><title>Logo</title></svg>"), [TITLE])
        self.assertEqual(self.check("<title>T</title>", "", "<svg onLoad={() => x}><title>Logo</title></svg>"), [TITLE])
        for empty in ("<title></title>", "<title>\n</title>", "<title />"):
            self.assertEqual(self.check("<title>T</title>", empty), [TITLE], empty)
        self.assertEqual(self.check('<meta property="og:title" content="T">', "", "<p>the og: prefix</p>"), [OPEN_GRAPH])

    def test_other_forms_of_the_tag(self):
        for old, new in (
                ("<title>T</title>", "<title>\n  T\n</title>"), ("<title>T</title>", "<title>{title}</title>"),
                ("<title>T</title>", '<title th:text="${title}"></title>'), ("<title>T</title>", "<TITLE>T</TITLE>"),
                ("<title>T</title>", '<svg /><title data-x="1">T</title><svg></svg>'),
                ('name="description"', "name={'description'}"), ('name="description"', "NAME=description"), ("<meta", "<META"),
                ('property="og:title"', "property={`og:${key}`}"), ('property="og:title"', "property={key}"),
                ('<meta property="og:title" content="T">', "{tags.map((tag) => <meta key={tag.name} {...tag} />)}"),
                ('property="og:title"', 'name="og:title"')):
            with self.subTest(new):
                self.assertEqual(self.check(old, new), [])
        self.assertEqual(self.check("</head>", ""), [])  # a partial that leaves the <head> open

    def test_a_php_view(self):
        page = self.HEAD.replace("<title>T</title>", "<title><?= $title ?></title>").replace('content="d"', 'content="<?= $d ?>"')
        self.assertEqual(self.seo("a.php", page), [])
        self.assertEqual(self.seo("a.php", page.replace("<title><?= $title ?></title>", "")), [TITLE])


class TestAuu17AlternativeHeadings(PageCase):
    MULTIPLE = "Multiple H1"

    ALTERNATIVES = {
        "returns": "export default function Home() {\n  if (loading) return <h1>Loading</h1>;\n  return <main><h1>Home</h1></main>;\n}",
        "return in a block": "export default function Home({ a, b }: Props): JSX.Element {\n  if (a) {\n    return (\n      <h1>A</h1>\n    );\n  }\n"
                             "  return (<main><h1>Home</h1></main>);\n}",
        "switch": "function Home() { switch (x) { case 1: return <h1>1</h1>; case 2: return <h1>2</h1>; default: return <h1>3</h1> } }",
        "arrow": "const Home = () => {\n  if (error) { return <h1>Error</h1> }\n  return <h1>Home</h1>\n}",
        "ternary": "export default () => ok ? <h1>Ok</h1> : <h1>Error</h1>;",
        "ternary in markup": "export default () => <main>{ok ? (\n  <div className=\"a\"><h1>Ok</h1><p>Don't</p></div>\n) : (\n  <h1>Error</h1>\n)}</main>;",
        "nested ternary": "export default () => <main>{a ? <h1>A</h1> : b ? <h1>B</h1> : <h1>C</h1>}</main>;",
    }
    TOGETHER = {
        "plain": "export default () => <main><h1>a</h1><h1>b</h1></main>;",
        "one branch": "export default () => <main>{ok ? <><h1>A</h1><h1>B</h1></> : <h1>C</h1>}</main>;",
        "after a ternary": "export default () => <main>{ok ? <h1>A</h1> : <h1>B</h1>}<h1>C</h1></main>;",
        "one return": "function Home() { if (x) return null; return <main><h1>a</h1><p>Really? (yes) : no</p><h1>b</h1></main> }",
        "the word return": "function Home() { return <main><h1>a</h1><p>Our return (new) policy. Can I return it?</p><h1>b</h1></main> }",
        "two components": "function A() { return <h1>a</h1> }\nfunction B() { return <h1>b</h1> }\nexport default () => <><A /><B /></>;",
        "both": "function Home() { const top = <h1>a</h1>; if (x) return <>{top}<h1>b</h1></>; return top }",
    }

    def test_one_heading_at_a_time(self):
        for label, source in self.ALTERNATIVES.items():
            with self.subTest(label):
                self.assertEqual(texts(self.seo("pages/index.tsx", source), self.MULTIPLE), [])
                self.assertEqual(texts(self.geo({"app/a/page.tsx": source})["issues"], "H1"), [])

    def test_headings_shown_together(self):
        for label, source in self.TOGETHER.items():
            with self.subTest(label):
                self.assertEqual(len(texts(self.seo("pages/index.tsx", source), self.MULTIPLE)), 1)
                self.assertEqual(len(texts(self.geo({"app/a/page.tsx": source})["issues"], self.MULTIPLE)), 1)

    def test_server_templates(self):
        one = {
            "a.php": "<?php if ($ok): ?><h1>A</h1><?php else: ?><h1>B</h1><?php endif; ?>",
            "b.php": "<?php if ($ok) { ?><h1>A</h1><?php } elseif ($b) { ?><h1>B</h1><?php } else { ?><h1>C</h1><?php } ?>",
            "c.blade.php": "@if ($ok)<h1>A</h1>@else<h1>B</h1>@endif",
            "d.html": "{% if ok %}<h1>A</h1>{% else %}<h1>B</h1>{% endif %}",
            "e.php": "<?php if ($a): ?><h1>A</h1><?php foreach ($x as $y): ?><p>x</p><?php endforeach; ?><?php else: ?><h1>B</h1><?php endif ?>",
        }
        two = {
            "a.php": "<?php if ($ok): ?><h1>A</h1><?php endif; ?><h1>B</h1>",
            "b.php": "<?php if ($ok) { ?><h1>A</h1><?php } else { ?><h1>B</h1><?php } ?><h1>C</h1>",
            "c.blade.php": "<h1>T</h1>@if ($ok)<h1>A</h1>@else<h1>B</h1>@endif",
            "d.html": "{% if ok %}<h1>A</h1>{% endif %}{% if b %}<h1>B</h1>{% endif %}",
            "e.html": "<h1>A</h1><p>Our return policy : (new)</p><h1>B</h1>",
        }
        for pages, count in ((one, 0), (two, 1)):
            for name, source in pages.items():
                with self.subTest(source):
                    self.assertEqual(len(texts(self.seo(name, f"<main>{source}</main>"), self.MULTIPLE)), count)
                    self.assertEqual(len(texts(self.geo({name: f"<main>{source}</main>"})["issues"], self.MULTIPLE)), count)

    def test_modules_that_are_shown_together(self):
        page = 'import A from "@/components/A";\nimport B from "@/components/B";\nexport default () => <><A /><B /></>;\n'
        module = "export default function X() {{ if (a) return <h1>{}</h1>; return <h1>x</h1> }}\n"
        files = {"app/a/page.tsx": page, "components/A.tsx": module.format("a"), "components/B.tsx": module.format("b")}
        self.assertEqual(texts(self.geo(files)["issues"], "H1"), ["Multiple H1 headings (2) - confusing for AI"])

    def test_a_long_line_is_linear(self):
        for unit in ("<h1>a</h1> ? <", "{(", "return <h1>", "{ if (a) }", "x ? (", "'a", ") : ("):
            started = time.monotonic()
            seo.check_content(unit * (150_000 // len(unit)))
            self.assertLess(time.monotonic() - started, 15, unit)


class TestAuu18And33GeoPaths(PageCase):
    def test_auu18_the_folder_of_the_project_does_not_count(self):
        # UI-01: a page without an <h2> is no longer the bad one, a page with two <h1> is.
        for body, code in (("<h1>T</h1><p>x</p>", 0), ("<h1>T</h1><h1>U</h1>", 1)):
            page = f"<html><body>{body}</body></html>"
            self.assertEqual([self.geo_main({"index.html": page}, folder)[0] for folder in ("app", "site")], [code, code])
        for name in ("app/page.tsx", "src/app/page.tsx"):
            self.assertEqual(self.geo({name: "export default () => <h1>T</h1>"})["issues"], [])

    def test_auu33_a_listing_is_not_an_article(self):
        page = "export default () => <main><h1>T</h1><h2>a</h2><h2>b</h2></main>;"
        for name in ("app/blog/page.tsx", "pages/blog/index.tsx", "blog/index.html", "app/(site)/blog/(list)/page.tsx",
                     "app/blog/category/[slug]/page.tsx", "blog/page/2/index.html"):
            with self.subTest(name):
                self.assertEqual(self.geo({name: page})["issues"], [])
        for name in ("app/blog/[slug]/page.tsx", "pages/blog/[slug].tsx", "blog/my-post.html", "posts/my-post/index.html",
                     "app/news/2026/[slug]/page.tsx"):
            with self.subTest(name):
                self.assertEqual(self.geo({name: page})["issues"], ["Article has no author attribution", "Article has no publication date"])


class TestAuu26And27Controls(SourceCase):
    def test_auu26_select_and_textarea(self):
        self.reports(a11y.check_content, INPUT.replace("input", "select"), ('<input placeholder="q"><select><option>a</option></select>',))
        self.reports(a11y.check_content, INPUT.replace("input", "textarea"), ("<textarea></textarea>", '<textarea class="x" />'))
        for source in ("<label>A <select></select></label>", '<select id="a"></select>', '<textarea aria-label="A"></textarea>',
                       '<textarea placeholder="A" />', "<Select /><selectedcontent></selectedcontent>", "<select {...field} />",
                       '<select name="a"></select>', '<select class="hidden"></select>'):
            with self.subTest(source):
                self.assertEqual(a11y.check_content(source), [])

    def test_auu27_click_directives(self):
        self.reports(a11y.check_content, CLICK, (
            '<div @click="open = true">x</div>', '<div x-on:click="open = true">x</div>', '<li wire:click="go">x</li>',
            '<span (click)="go()">x</span>', '<div v-on:click.prevent="go">x</div>', '<div @click.stop="go">x</div>',
            '<div role="button" tabindex="0" @click="go">x</div>'))
        for source in (
                '<div @click.outside="open = false">x</div>', '<div @click.prevent.outside="open = false">x</div>', "<div @click.stop>x</div>",
                '<div x-on:click.away="open = false">x</div>', '<button @click="go">x</button>', '<div x-data="{ click: 1 }">x</div>',
                '<div role="button" tabindex="0" @click="go" @keydown.enter="go">x</div>',
                '<div role="button" tabindex="0" (click)="go()" (keydown.enter)="go()">x</div>',
                '<div role="button" tabindex="0" wire:click="go" wire:keydown.enter="go">x</div>',
                '<div role="button" tabindex="0" x-on:click="go" x-on:keyup.space="go">x</div>'):
            with self.subTest(source):
                self.assertEqual(a11y.check_content(source), [])
        self.assertEqual(a11y.check_content('<div role="button" @keydown.enter="go">x</div>'), [ROLE_BUTTON])


class TestAuu30To32(PageCase):
    def test_auu30_will_change_lists(self):
        for value, count in (("transform, width", 1), ("opacity,height", 1), ("width", 1), ("transform, opacity", 0), ("auto", 0)):
            with self.subTest(value):
                self.assertEqual(len(texts(ux_audit(f".a {{ will-change: {value}; }}", "a.css").issues, "will-change")), count)

    def test_auu31_every_page_is_analyzed(self):
        with TempProject() as project:
            for n in range(60):
                project.write(f"p{n:02}.html", "<h1>x</h1>")
            project.write("zz.html", '<img src="a.png">')
            code, out = run_main(seo, [str(project.root)])
        self.assertEqual(code, 1, out)
        self.assertIn('"files_checked": 61', out)

    def test_auu32_no_h1_is_not_a_finding(self):
        """Documented: a template or an app shell has none; only more than one is reported."""
        self.assertEqual(seo.check_content("<body><p>x</p></body>"), [])


class TestSkfAndTabUxHeuristics(unittest.TestCase):
    def warned(self, content, marker, name="a.css"):
        return bool(texts(ux_audit(content, name).warnings, marker))

    def test_skf18_translucent_backgrounds(self):
        for value in ("rgba(255,255,255,.12)", "rgb(255 255 255 / .12)", "hsl(0 0% 100% / 10%)", "oklch(1 0 0 / .1)", "#ffffff1f", "#fff2",
                      "color-mix(in oklab, white 10%, transparent)", "rgb(var(--c) / .5)", "var(--glass)",
                      "\n    linear-gradient(135deg, rgb(255 255 255 / .30), rgb(255 255 255 / .08))"):
            for name in ("background", "background-color"):
                with self.subTest(value):
                    self.assertFalse(self.warned(f".a {{ {name}: {value}; backdrop-filter: blur(8px); }}", "Glassmorphism"))
        for value in ("#fff", "#ffffff", "white", "rgb(255 255 255)", "hsl(0 0% 100%)"):
            with self.subTest(value):
                self.assertTrue(self.warned(f".a {{ background: {value}; backdrop-filter: blur(8px); }}", "Glassmorphism"))
        self.assertFalse(self.warned('<p class="bg-zinc-900/50" style="backdrop-filter: blur(8px)">x</p>', "Glassmorphism", "a.html"))

    def test_skf19_logical_sizes(self):
        for rule in ("button { min-block-size: 16px; }", ".btn { block-size: 16px; }", "button { min-height: 16px; }"):
            self.assertTrue(self.warned(rule, "Small targets"), rule)
        for rule in ("button { max-block-size: 16px; }", "button { contain-intrinsic-block-size: 16px; }", "button { min-inline-size: 16px; }",
                     "button { min-block-size: 24px; }", ".divider { block-size: 12px; }"):
            self.assertFalse(self.warned(rule, "Small targets"), rule)

    def test_skf20_properties_that_are_no_palette(self):
        for css in (":root { color-scheme: light dark; }", "@media (prefers-color-scheme: dark) { .t { margin: 0 } }",
                    ".t { forced-color-adjust: none; print-color-adjust: exact; }", "@media (color-gamut: p3) { .t { margin: 0 } }"):
            self.assertFalse(self.warned(css, "Color variables"), css)
        for css in (":root { --color-primary: #0a7; }", ":root { color-scheme: dark; --color-a: #0a7; }", ".a { color: var(--primary-500); }"):
            self.assertTrue(self.warned(css, "Color variables"), css)

    def test_tab15_every_family_of_a_google_fonts_url(self):
        def families(query):
            return texts(ux_audit(f'<link href="https://fonts.googleapis.com/{query}" rel="stylesheet">', "a.html").issues, "font families")
        for query in ("css2?family=Inter&family=Lora&family=Karla&family=Roboto", "css2?family=Inter:wght@400;700&amp;family=Lora&amp;family=Karla&amp;family=Roboto+Mono&amp;display=swap",
                      "css?family=Inter|Lora|Karla|Roboto"):
            with self.subTest(query):
                self.assertIn("4 font families", " ".join(families(query)))
        for query in ("css2?family=Inter&family=Lora", "css2?family=Inter:wght@400&family=Inter:ital&display=swap"):
            with self.subTest(query):
                self.assertEqual(families(query), [])


if __name__ == "__main__":
    unittest.main()
