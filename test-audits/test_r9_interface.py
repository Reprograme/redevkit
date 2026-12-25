"""1.5.3 audit, round r9: the interface audits (ux, i18n, GEO, SEO, mobile, accessibility) and two shared rules.

These audits end with exit 1 and stop the pipeline, so each rule is checked in both directions: the legitimate
code that must pass, and the nearest real problem that must still fail. Each class names the items it covers.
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
deps = load_audit("dependency_analyzer")
security = load_audit("security_scan")

RN = "import { View, Pressable, ScrollView } from 'react-native';\n"
STORAGE = RN + "import AsyncStorage from '@react-native-async-storage/async-storage';\n"


def run(module, files, *argv):
    """(exit code, output) of an audit on a project with these files."""
    with TempProject() as project:
        for name, content in files.items():
            project.write(name, content if isinstance(content, str) else json.dumps(content))
        return run_main(module, [str(project.root), *argv])


class PurpleCase(unittest.TestCase):
    def purple(self, content, name):
        code, out = run(ux, {name: content}, "--json")
        found = "PURPLE DETECTED" in out
        self.assertEqual(code == 1, found, out)
        return found

    def check(self, name, banned, accepted):
        for expected, sources in ((True, banned), (False, accepted)):
            for source in sources:
                with self.subTest(name=name, source=source, purple=expected):
                    self.assertEqual(self.purple(source, name), expected)


class TestPurpleNamesAndIds(PurpleCase):
    """NV-UI-1, NV-UI-2, B:AUU-14."""

    def test_the_name_of_a_file_is_no_color(self):
        self.check("a.css", banned=(
            "a{background:url(x.png) purple}", "a{background:purple url(purple.png)}",
            "a{background:url(\"data:image/svg+xml;utf8,<svg fill='#7c3aed'/>\")}"), accepted=(
            "a{background:url(purple.png)}", "a{background:no-repeat url( img/purple.png )}", "a{background:url('purple.png')}",
            "a{fill:url(#a0f)}"))

    def test_an_id_with_the_letters_of_a_hex_color(self):
        self.check("a.tsx", banned=(), accepted=(
            "document.querySelector('#cafe')", "scrollTo('#cafe')", "watch({ trigger: \"#cafe\" })", "<a data-target='#cafe'>x</a>",
            "<rect fill='url(#a0f)' />", "const o = { color: 'red', trigger: '#cafe' }", "const color = 'red'\nconst id = '#cafe'\n",
            "const color = 'red';\nconst el = $('#cafe')", "const border = document.querySelector('#cafe')",
            "setColor('red'), go('#cafe')", "<A color='red' to='#cafe' />"))
        self.check("a.css", banned=(), accepted=(
            ":is(#dad, #mum){color:#fff}", ".color:is(#dad){margin:0}", ".btn-primary:hover, #dad, .x{margin:0}"))

    def test_a_short_hex_color_still_fails(self):
        self.check("a.css", accepted=(), banned=(
            "a{background:#a0f}", "a{border:1px solid #a0f}", "a{--brand:#a0f}", "a{color:#808}", "a{color:#a0f !important}",
            "a{background:linear-gradient(90deg, #a0f, #fff)}", "a{box-shadow:0 0 4px #a0f, 0 0 2px #000}"))
        self.check("a.tsx", accepted=(), banned=(
            "const c = { primary: '#a0f' }", '{"primary": "#a0f"}', "const p = { main: '#a0f' }", "const violet = { 500: '#a0f' }",
            "<rect fill='#a0f' />", "<A color={on ? '#fff' : '#a0f'} />", "const colors: string[] = ['#fff', '#a0f']",
            "new THREE.Color('#a0f')", "g.addColorStop(0, '#a0f')", "ctx.fillStyle = '#a0f'", "<p className='bg-[#a0f]' />",
            "<p style={{ border: '1px solid #a0f' }} />", "<p style={{ background: `linear-gradient(90deg, #a0f, #fff)` }} />",
            "const [color, setColor] = useState('#a0f')"))
        self.check("a.html", accepted=(), banned=(
            '<meta name="theme-color" content="#a0f">', "<p style='color:#a0f'>x</p>", "<style>a{color:#a0f}</style>"))
        self.check("a.vue", accepted=(), banned=("<template><A :color=\"'#a0f'\" /></template>",))


class TestPurpleInComments(PurpleCase):
    """NV-UI-7: only the code counts, and removing the comments hides no code."""

    def test_comments(self):
        self.check("a.css", accepted=("a{color:red}\n/* before: #7c3aed */",), banned=(
            "/* accent */ a{color:#7c3aed}", "a{background:url(//cdn.x/a.png);color:#7c3aed}"))
        self.check("a.tsx", accepted=("// #7c3aed\nconst a = 1", "{/* <p className='bg-purple-600' /> */}"), banned=(
            "<a href='https://x.y'>x</a>; const c = '#7c3aed'", "<p className='text-purple-600'>a // b</p>"))
        self.check("a.html", accepted=("<p>x</p><!-- purple: #7c3aed -->",), banned=(
            "<p>\nSee // note <b style='color:#7c3aed'>x</b></p>",))


class TestTailwindColorVariables(PurpleCase):
    """NV-UI-9."""

    def test_variables(self):
        self.check("a.css", banned=("a{color:var(--color-violet-600)}", "a{color:var( --color-purple-500, red)}"), accepted=(
            "a{color:var(--color-blue-600)}", "a{color:var(--color-violet-100)}", "a{color:var(--color-violet-button)}",
            "a{color:var(--my-color-violet-600)}"))
        self.check("a.tsx", banned=("<p className='bg-(--color-violet-600)' />",), accepted=("<p className='bg-(--color-brand)' />",))


class TestUxHeuristics(unittest.TestCase):
    def glass(self, css, name="a.css"):
        return "Glassmorphism fail" in run(ux, {name: css}, "--json")[1]

    def test_nv_web_1_the_background_of_the_rule_with_the_blur(self):
        blur = "backdrop-filter:blur(8px)"
        for css in (f".g{{{blur};background:#ffffff}} body{{background:var(--bg)}}",
                    f".g{{{blur};background-color:white}} .btn{{background:transparent}}",
                    f"@media (min-width:1px){{.g{{background:#fff;{blur}}}}} .b{{background:rgb(0 0 0 / .1)}}", f".g{{{blur}}}"):
            with self.subTest(css):
                self.assertTrue(self.glass(css))
        for css in (f".g{{{blur};background:var(--glass)}} body{{background:#fff}}", f".g{{{blur}}} .h{{background:#fff8}}",
                    f".g{{{blur};background:none}} .h{{background:#fff8}}", f".g{{{blur};background:#fff;background:#fff8}}",
                    f".g{{{blur};background:#fff8}} @media (prefers-reduced-transparency:reduce){{.g{{backdrop-filter:none;background:#fff}}}}",
                    ".blob{filter:blur(40px);background:#0a7} .h{background:#fff8}"):
            with self.subTest(css):
                self.assertFalse(self.glass(css))
        self.assertFalse(self.glass('<p class="backdrop-blur bg-white/10" style="backdrop-filter: blur(8px)">x</p>', "a.html"))

    def test_nv_tst_6_icon_fonts_are_no_text_families(self):
        def fails(*families, css=""):
            query = "&".join(f"family={family}" for family in families)
            page = f'<link href="https://fonts.googleapis.com/css2?{query}" rel="stylesheet"><style>{css}</style>'
            return "font families detected" in run(ux, {"a.html": page}, "--json")[1]
        text = ("Inter", "Lora", "Karla")
        for icons in ("Material+Symbols+Outlined:opsz,wght@24,400", "Material+Icons", "Material+Icons+Round"):
            with self.subTest(icons):
                self.assertFalse(fails(*text, icons))
                self.assertTrue(fails(*text, "Roboto", icons))
        self.assertFalse(fails(*text, css="i{font-family:'Font Awesome 6 Free'} b{font-family:bootstrap-icons}"))
        self.assertTrue(fails(*text, "Rubicon"))


class TestI18nBase(unittest.TestCase):
    """NV-UI-3."""

    def audit(self, **locales):
        code, out = run(i18n, {f"locales/{name.replace('_', '-')}.json": dict.fromkeys(keys, "x") for name, keys in locales.items()}, "--json")
        return code, [(item["severity"], item["file"], item["issue"]) for item in json.loads(out)["locale_check"]["issues"]]

    def test_the_most_complete_english_is_the_base(self):
        code, issues = self.audit(en_US="ab", en_GB="a", pt_BR="a")
        self.assertEqual(code, 1)
        self.assertIn(("high", "locales [pt-BR]", "Missing 1 key(s) present in en-US: b"), issues)

    def test_a_partial_variant_of_the_base_language_does_not_block(self):
        code, issues = self.audit(en_US="ab", en_GB="a", pt_BR="ab")
        self.assertEqual((code, issues), (0, [("medium", "locales [en-GB]", "Missing 1 key(s) present in en-US: b")]))

    def test_en_itself_comes_first(self):
        code, issues = self.audit(en="a", en_US="ab", pt="a")
        self.assertEqual((code, issues), (0, [("medium", "locales [en-US]", "Has 1 extra key(s) not in en")]))
        self.assertEqual(self.audit(en="ab", pt="a")[0], 1)
        self.assertEqual(self.audit(en_GB="ab", en_US="ab", pt_BR="ab"), (0, []))


class TestGeoPages(unittest.TestCase):
    PAGE = "<!doctype html><html><head><title>x</title></head><body>{}</body></html>"
    SCRIPT = '<script type="module" src="/src/main.ts"></script>'

    def test_nv_ui_4_a_shell_with_a_loading_screen(self):
        for body in ("<app-root>Loading...</app-root>", '<div id="root"><img src="logo.svg"></div>' + self.SCRIPT,
                     '<div id="app"><div class="splash"><svg><title>Acme</title><path d="M0 0"/></svg><p>Carregando…</p></div></div>' + self.SCRIPT,
                     '<div id="root">Loading</div><div id="modal"></div>' + self.SCRIPT):
            with self.subTest(body):
                code, out = run(geo, {"index.html": self.PAGE.format(body)})
                self.assertEqual(code, 3, out)
                self.assertIn("index.html", out)

    def test_nv_ui_4_a_page_with_content_is_judged(self):
        for body in ('<div id="root">Welcome</div>' + self.SCRIPT, '<div id="root">Loading...</div>',
                     '<div id="content">Loading...</div>' + self.SCRIPT, '<div id="app"><h2>Loading docks</h2></div>' + self.SCRIPT,
                     '<div id="app"><p>Our loading docks serve the whole city, every day of the week.</p></div>' + self.SCRIPT,
                     '<div id="root">Loading...</div><footer>Acme Inc.</footer>' + self.SCRIPT):
            with self.subTest(body):
                self.assertEqual(run(geo, {"index.html": self.PAGE.format(body)})[0], 1)

    def test_nv_ui_5_author_and_search_pages_are_listings(self):
        page = "export default () => <main><h1>T</h1><h2>a</h2><h2>b</h2></main>"
        for name in ("app/blog/author/[name]/page.tsx", "app/blog/authors/page.tsx", "app/blog/search/page.tsx", "pages/blog/search.tsx"):
            with self.subTest(name):
                self.assertEqual(run(geo, {name: page})[0], 0)
        for name in ("app/blog/[slug]/page.tsx", "app/blog/[author]/[slug]/page.tsx", "pages/blog/research.tsx"):
            with self.subTest(name):
                self.assertEqual(run(geo, {name: page})[0], 1)


class TestMobile(unittest.TestCase):
    def codes(self, expected, head, sources):
        for source in sources:
            with self.subTest(source, expected=expected):
                code, out = run(mobile, {"src/a.tsx": head + source})
                self.assertEqual(code, expected, out)

    def test_nv_ui_6_tokens_that_are_no_credential(self):
        self.codes(0, STORAGE, ("AsyncStorage.setItem('themeTokens', JSON.stringify(tokens))",
                                "AsyncStorage.setItem('tokenizer_cache', JSON.stringify(cache))"))
        self.codes(1, STORAGE, ("AsyncStorage.setItem('tokens', JSON.stringify(tokens))", "AsyncStorage.setItem('auth', JSON.stringify(tokens))",
                                "AsyncStorage.setItem('themeTokens', JSON.stringify({ accessToken }))", "AsyncStorage.setItem('tokenValue', v)",
                                "AsyncStorage.setItem('themeTokens', tokens.accessToken)"))

    def test_nv_ui_8_a_local_file_named_after_react_native(self):
        for expected, names in ((3, ("../react-native-compat", "./react-native", "@/lib/react-native-x", "src/react-native-compat",
                                     "vite-plugin-react-native-web", "eslint-plugin-react-native")),
                                (0, ("react-native", "react-native/Libraries/x", "react-native-svg", "lucide-react-native",
                                     "@stripe/stripe-react-native", "@shopify/react-native-skia", "@react-native/assets",
                                     "@react-navigation/native"))):
            for name in names:
                with self.subTest(name):
                    self.assertEqual(run(mobile, {"src/a.tsx": f"import x from '{name}';\n"})[0], expected)

    def test_b_auu_34_a_map_that_renders_no_list(self):
        self.codes(0, RN, (
            "<ScrollView><Chart data={xs.map(x => x.v)} /></ScrollView>", "<ScrollView><Text>{Math.max(...xs.map(x => x.v))}</Text></ScrollView>",
            "<ScrollView><Text>{names.map(n => n.x).join(', ')}</Text></ScrollView>",
            "<ScrollView>\n  <Text>{names\n    .map(n => n.x)\n    .join(', ')}</Text>\n</ScrollView>",
            "<ScrollView snapToOffsets={xs.map((_, i) => i * 9)}><A /></ScrollView>"))
        self.codes(1, RN, (
            "<ScrollView>\n{items.map(renderRow)}\n</ScrollView>", "<ScrollView>{open && (\n  items.map(r => renderRow(r)))}</ScrollView>",
            "<ScrollView>{(items || []).map(renderRow)}</ScrollView>", "<ScrollView>{a ? items.map(renderRow) : null}</ScrollView>",
            "<ScrollView><S header={xs.map(x => <Row />)} /></ScrollView>", "<ScrollView><S header={<View>{xs.map(renderRow)}</View>} /></ScrollView>",
            "<ScrollView>{React.Children.toArray(xs.map(x => <Row />))}</ScrollView>", "<ScrollView>{[...xs.map(renderRow)]}</ScrollView>",
            "<ScrollView>{xs?.map(x => (\n  <Row names={x.names.join(',')} />\n))}</ScrollView>",
            "<ScrollView><Text>:) (</Text>{xs.map(renderRow)}</ScrollView>",
            "<ScrollView><Chart data={xs.map(x => x.v)} />{xs.map(renderRow)}</ScrollView>"))

    def test_b_auu_34_is_linear_on_broken_files(self):
        for unit in ("<ScrollView data={a.map(", "<ScrollView>{a.map(", "(", "a={<X ", ")}]", "{", "a.map(x)"):
            with self.subTest(unit):
                source = RN + "<ScrollView>" + unit * (60_000 // len(unit))
                started = time.perf_counter()
                mobile.maps_inside_scrollview(source)
                self.assertLess(time.perf_counter() - started, 10)

    def test_b_skm_35_a_size_for_each_platform(self):
        def warned(source):
            code, out = run(mobile, {"src/a.tsx": RN + source}, "--json")
            return code, "below Android" in out
        select = "<Pressable style={{Platform.select({{ ios: {{ height: {0}, width: {0} }}, android: {{ height: {1}, width: {1} }} }})}} />"
        self.assertEqual(warned(select.format(44, 48)), (0, False))
        self.assertEqual(warned(select.format(48, 44)), (0, True))
        self.assertEqual(warned(select.format(43, 48)), (1, False))
        self.assertEqual(warned("<Pressable style={{ height: 44 }} />"), (0, True))

    def test_nv_mob_2_says_where_the_e2e_runs(self):
        out = run(mobile, {"src/a.test.tsx": "import { render } from '@testing-library/react-native';\ntest('a', () => {});\n"}, "--json")[1]
        self.assertIn("a real Android device, the iOS simulator and a smoke test on a real iPhone", out)

    def test_sk1_39_native_driver_message_names_the_version(self):
        _, out = run(mobile, {"src/a.tsx": "import { Animated } from 'react-native';\nAnimated.timing(v, { toValue: 1, useNativeDriver: false }).start();"})
        self.assertIn("need React Native 0.89 or later", out)


class TestAccessibility(unittest.TestCase):
    BUTTON = "Native button without accessible text or label"

    def test_b_auu_07_the_icon_of_a_library_is_no_name(self):
        for icon in ('<i data-lucide="trash"></i>', '<i data-feather="x"></i>', '<span class="iconify" data-icon="mdi:home"></span>',
                     '<i data-testid="x" class="fa fa-x"></i>'):
            with self.subTest(icon):
                self.assertIn(self.BUTTON, a11y.check_content(f"<button>{icon}</button>"))
                self.assertEqual(a11y.check_content(f"<button>{icon} Delete</button>"), [])
                self.assertEqual(a11y.check_content(f'<button aria-label="Delete">{icon}</button>'), [])
        for body in ('<span data-i18n="save"></span>', '<span data-bind="text: save"></span>', '<span data-label="save"></span>',
                     '<span data-iconic-text="save"></span>'):
            with self.subTest(body):
                self.assertEqual(a11y.check_content(f"<button>{body}</button>"), [])

    def test_b_auu_10_two_slashes_in_the_text_of_a_page(self):
        text = "<p>\nSee // note <img src=a> <button></button>\n</p>"
        for name in ("a.html", "a.php"):
            with self.subTest(name):
                self.assertIn(self.BUTTON, run(a11y, {name: text})[1])
                self.assertIn("Image missing alt attribute", run(seo, {name: text})[1])
                self.assertIn("Missing img alt text", run(ux, {name: text}, "--json")[1])
        for source in ("<script>\n// <button></button>\nlet a = 1; // <img src=a>\n</script>", "<!-- // <button></button> -->",
                       "<style>\n// <button></button>\n</style>"):
            with self.subTest(source):
                self.assertEqual(run(a11y, {"a.html": source})[0], 0)
        self.assertEqual(run(a11y, {"a.tsx": "const a = 1;\n// <button></button>\n"})[0], 0)


class TestSeo(unittest.TestCase):
    def test_b_auu_17_the_two_sides_of_a_condition(self):
        for source, count in (
                ("{a && <h1>x</h1>}{!a && <h1>y</h1>}", 1), ("{!s.busy && (\n  <h1>x</h1>\n)}\n<p/>\n{s.busy && <h1>y</h1>}", 1),
                ("{a && b && <h1>x</h1>}{!a && <h1>y</h1>}", 1), ("{!!a && <h1>x</h1>}{!a && <h1>y</h1>}", 1),
                ("{!a && (b ? <h1>x</h1> : <h1>y</h1>)}{a && <h1>z</h1>}", 1),
                ("{a && <h1>x</h1>}{b && <h1>y</h1>}", 2), ("{a && <h1>x</h1>}{a && <h1>y</h1>}", 2),
                ("{a && <h1>x</h1>}{!a && <h1>y</h1>}<h1>z</h1>", 2), ("{a && <h1>x</h1>}{!b && <h1>y</h1>}", 2),
                ("{a && <><h1>x</h1><h1>y</h1></>}{!a && <h1>z</h1>}", 2), ("{a || b && <h1>x</h1>}{!a && <h1>y</h1>}", 2)):
            with self.subTest(source):
                page = f"export default function P() {{\n  return (\n    <main>{source}</main>\n  );\n}}\n"
                self.assertEqual(seo.h1_shown_together(page), count)
                self.assertEqual("Multiple H1" in run(seo, {"app/page.tsx": page})[1], count > 1)

    def test_nv_ui_9_an_empty_meta_description(self):
        page = '<html><head><title>T</title><meta property="og:title" content="T">{}</head><body></body></html>'
        for meta in ('<meta name="description" content="">', '<meta name="description" content=" " />', ""):
            with self.subTest(meta):
                self.assertEqual(seo.check_content(page.format(meta)), ["Missing meta description"])
        for meta in ('<meta name="description" content="A shop">', '<meta name="description" content={description} />',
                     '<meta name="description" content="" id="description">', '<meta name="description" content="" data-rh="true">',
                     '<meta name="description" content=""><meta name="description" content="A shop">'):
            with self.subTest(meta):
                self.assertEqual(seo.check_content(page.format(meta)), [])


class TestSharedRules(unittest.TestCase):
    def test_a_aui_19_a_regex_that_starts_a_statement(self):
        for source in ("if (a) {}\n/`/.test(s);\neval(x);", "if (a) /`/.test(s);\neval(x);", "while (f(a)) /`/.test(s);\neval(x);",
                       "let a = i++ / 2; eval(x); j / 3;", "let a = (b) / 2; eval(x); j / 3;", "let a = o.if(b) / 2; eval(x); j / 3;",
                       "let a = {}\n / 2; eval(x); j / 3;", "const j = <A b={c}\n/>; eval(x); <B />;"):
            with self.subTest(source):
                self.assertIn("eval(x)", security.code_views(source, ".tsx")[1])
                self.assertEqual(run(security, {"src/a.tsx": source})[0], 1)
        for source in ("if (a) /eval(x)/.test(s);", "if (a) {}\n/eval(x)/.test(s);"):
            with self.subTest(source):
                self.assertNotIn("eval(x)", security.code_views(source, ".tsx")[1])

    def test_a_aui_20_one_verdict_for_a_project_without_a_lock_file(self):
        for name, text in {"Pipfile": "[packages]\n", "composer.json": '{"require": {"a/b": "^1"}}', "Gemfile": "gem 'rake'\n",
                           "go.mod": "module x\nrequire example.com/a v1.0.0\n", "package.json": '{"dependencies": {"a": "1.0.0"}}'}.items():
            with self.subTest(name):
                self.assertEqual([run(deps, {name: text})[0], run(security, {name: text}, "--scan-type", "deps")[0]], [1, 1])
        self.assertEqual(run(deps, {"go.mod": "module x\n"})[0], 0)
        code, out = run(deps, {"examples/a/Pipfile": "[packages]\n", "Pipfile": "", "Pipfile.lock": ""})
        self.assertEqual(code, 0, out)
        code, out = run(deps, {"services/a/composer.json": '{"require": {"a/b": "^1"}}'})
        self.assertEqual(code, 0, out)  # only a folder below: a warning, as before
        self.assertIn("[MEDIUM]", out)


class TestReviewOfTheRound(PurpleCase):
    """What an independent review of these changes reproduced."""

    def test_a_line_comment_in_the_code_of_vue_and_svelte(self):
        old = '// before: <img src="/logo.png">\n'
        shown = '<img src="/a.png">'
        for name, start, end in (
            ("a.vue", '<script setup lang="ts" generic="T extends Record<string, unknown>">\n', "</script>\n<template><p>x</p>{}</template>\n"),
            ("b.vue", "<script setup lang='ts' generic='T extends Item<string>'>\n", "</script>\n<template><p>x</p>{}</template>\n"),
            ("a.svelte", '<script lang="ts" generics="T extends Item<string>">\n', "</script>\n<p>x</p>{}\n"),
            ("b.svelte", "<button onclick={() => {\n", "go(); }}>Go</button>{}\n"),
            ("c.svelte", "<button onclick={() => { ", "go(); }}>Go</button>{}\n"),
        ):
            with self.subTest(name):
                self.assertNotIn("Missing img alt", run(ux, {name: start + old + end.format("")})[1])
                self.assertIn("Missing img alt", run(ux, {name: start + old + end.format(shown)})[1])

    def test_a_blanked_comment_after_a_brace_is_read_once(self):
        page = "export default function P() {\n const cfg = {\n /* " + "old code\n" * 6000 + "*/ a: 1 };\n return <div><h1>A</h1><h1>B</h1></div>;\n}\n"
        started = time.monotonic()
        self.assertEqual(seo.h1_shown_together(a11y.strip_comments(page)), 2)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(seo.h1_shown_together("<>{a && <h1/>}{ ! a && <h1/>}{ !!a && <h1/>}</>"), 2)

    def test_many_titles_in_a_loading_screen(self):
        started = time.monotonic()
        geo._is_loading_screen('<div id="root">' + "<title>" * 15000 + "</div>", "<script>")
        self.assertLess(time.monotonic() - started, 3)

    def test_a_short_hex_color_that_starts_with_a_digit(self):
        self.check("a.tsx", banned=(
            "const theme = { colors: { cta: '#80f' } };", "const COLORS = { action: '#80f' };", "<LinearGradient colors={['#80f', '#0ff']} />",
            '<Icon tint="#80f" />', "el.style.setProperty('--cta', '#80f');", "const B = styled.button`background: ${p => p.on ? '#80f' : '#fff'}`;"),
            accepted=("const text = 'closes (#808)';", "const a = ['#808'];", "document.querySelector('#cafe');"))
        self.check("a.css", banned=("a{filter:drop-shadow(0 0 4px #a0f)}", "a{text-decoration:underline #a0f}", "a{column-rule:1px solid #a0f}",
                                    "a{-webkit-text-stroke:1px #a0f}"), accepted=("a:is(#dad, #a0f){color:red}",))

    def test_many_short_colors(self):
        # The growth, in CPU time, not a limit in seconds: a slow machine with other modules beside this
        # one passed 5 s with no defect. Four times the colors take about 4 times as long; 16 when quadratic.
        def cpu(colors):
            started = time.process_time()
            ux._purple_colors("const a = [" + '"#a0f",' * colors + "]")
            return time.process_time() - started

        self.assertLess(cpu(14000), 9 * max(cpu(3500), 0.05))


if __name__ == "__main__":
    unittest.main()
