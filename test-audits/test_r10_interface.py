"""R10: the interface audits, findings RF-45 to RF-63, RF-77 and RF-79.

These audits stop the pipeline with exit 1, so each rule is checked in both directions: the real problem that must
fail and the nearest legitimate code that must pass.
"""
from __future__ import annotations

import json
import unittest

from audit_helpers import TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
seo = load_audit("seo_checker")
geo = load_audit("geo_checker")
ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")
i18n = load_audit("i18n_checker")

RN = "import { View, Text, Pressable, ScrollView, AppState, Animated } from 'react-native';\n"
PAGE = '<!DOCTYPE html><html lang="en"><head><title>A page</title><meta name="description" content="d">' \
       '<meta property="og:title" content="t"></head><body>{}</body></html>'


def run(module, files, *argv, subdir=""):
    with TempProject(subdir=subdir) as project:
        for name, content in files.items():
            project.write(name, content if isinstance(content, str) else json.dumps(content))
        return run_main(module, [str(project.root), *argv])


class Both(unittest.TestCase):
    def fails(self, module, files, text=""):
        code, out = run(module, files)
        self.assertEqual(code, 1, (files, out))
        self.assertIn(text, out)

    def passes(self, module, files):
        code, out = run(module, files)
        self.assertEqual(code, 0, (files, out))
        return out


class Rf45Formats(Both):
    BAD = {
        "src/App.vue": "<template><button></button><div @click='x'></div></template>\n",
        "src/A.svelte": "<button on:click={f}></button>\n",
        "src/pages/index.astro": "---\nconst a = 1;\n---\n<button></button>\n",
        "app/page.js": "export default function P() { return <button></button>; }\n",
    }
    GOOD = {
        "src/App.vue": "<template><button @click='x'>Save</button><button v-text=\"label\"></button></template>\n",
        "src/A.svelte": "<button on:click={f}>Save</button>\n",
        "src/pages/index.astro": "---\nconst html = '<button></button>';\n---\n<button>Save</button><button set:html={label} />\n",
        "app/page.js": "export default function P() { return <button>Save</button>; }\n",
    }

    def test_accessibility_reads_the_components(self):
        index = {"index.html": PAGE.format('<div id="app"></div>')}
        for name, source in self.BAD.items():
            self.fails(a11y, {**index, name: source}, name.rsplit("/", 1)[1])
        for name, source in self.GOOD.items():
            self.passes(a11y, {**index, name: source})

    def test_a_js_file_without_jsx_is_no_page(self):
        self.assertEqual(run(a11y, {"src/a.js": "export const a = '<button></button>'; if (a < b) { c() }\n"})[0], 3)

    def test_text_that_looks_like_jsx_is_none(self):
        for line in ("const a = 'at new Promise (<anonymous>)';", "s.replace(/[&<>]/g, x); const b = '&<>';", "// return <button></button>", "/* (<p>) */",
                     "const c = `(<button></button>)`;", 'const d = "a: <title>";', "if (a < b) { c() }"):
            self.assertEqual(run(a11y, {"src/a.js": line + "\nexport default 1;\n"})[0], 3, line)
        for line in ("return <p>Don't</p>", "return (\n    <main>\n      it's\n    </main>\n  )", "return a ? <b>x</b> : null", "return <A.B c={1} />", "return <></>"):
            self.assertEqual(run(a11y, {"src/a.js": "// it's\nexport function A() {\n  %s;\n}\n" % line})[0], 0, line)

    def test_ux_reads_the_style_languages(self):
        for name in ("src/a.scss", "src/a.sass", "src/a.less"):
            self.fails(ux, {name: "a { color: #7c3aed }\n", "src/b.css": "a { color: #111 }\n"}, "PURPLE")
            self.passes(ux, {name: "a { color: #2563eb }\n"})
        self.fails(ux, {"src/a.astro": "---\n---\n<p style='color:#7c3aed'>x</p>\n"}, "PURPLE")


class Rf46SharedPreferences(Both):
    IMPORT = "import 'package:flutter/material.dart';\nimport 'package:shared_preferences/shared_preferences.dart';\n"

    def test_a_token(self):
        self.fails(mobile, {"lib/a.dart": self.IMPORT + "void f() async { await prefs.setString('auth_token', token); }\n"}, "flutter_secure_storage")
        self.fails(mobile, {"lib/a.dart": "import 'package:flutter/material.dart';\nFuture<void> f(p) => _prefs!.setString('access_token', p);\n"}, "flutter_secure_storage")
        for line in ("await prefs.setString('theme', mode);", "// await prefs.setString('auth_token', token);",
                     "final prefs = EncryptedSharedPreferences(); await prefs.setString('auth_token', token);", "await secureStorage.write(key: 'auth_token', value: token);", "await prefs.setString('push_token', token);"):
            self.passes(mobile, {"lib/a.dart": self.IMPORT + "void f() async { %s }\n" % line})


class Rf47ShortLists(Both):
    def screen(self, expression, before=""):
        return {"src/a.tsx": RN + before + "export const A = () => <ScrollView>{%s.map(t => <Text key={t.id}>{t.t}</Text>)}</ScrollView>;\n" % expression}

    def test_a_list_written_in_the_file(self):
        tabs = "const TABS = [{ id: 1, t: 'a' }, { id: 2, t: 'b' }];\n"
        self.passes(mobile, self.screen("TABS", tabs))
        self.passes(mobile, self.screen("['a', 'b']"))
        self.passes(mobile, self.screen("Array.from({ length: 3 })"))

    def test_a_list_of_data(self):
        for expression, before in (("xs", ""), ("[...items]", ""), ("props.TABS", "const TABS = [1];\n"), ("data['a']", ""),
                                   ("rows", "const rows = [...items];\n"), ("Array.from(items)", "")):
            self.fails(mobile, self.screen(expression, before), "ScrollView with .map()")


class Rf48ImagesNobodySees(Both):
    def test_pixel_and_open_graph_image(self):
        pixel = '<noscript><img height="1" width="1" style="display:none" src="https://x.test/tr"/></noscript><h1>A</h1>'
        og = ("import { ImageResponse } from 'next/og';\nexport default function I() {\n"
              "  return new ImageResponse(<div><img src='https://x.test/a.png' /></div>);\n}\n")
        page = "export const metadata = { title: 'a', description: 'b' };\nexport default function P() { return <h1>A</h1>; }\n"
        for module in (seo, ux):
            self.passes(module, {"index.html": PAGE.format(pixel)})
            self.passes(module, {"app/opengraph-image.tsx": og, "app/page.tsx": page})
            self.fails(module, {"index.html": PAGE.format('<h1>A</h1><img src="a.png">')}, "alt")


class Rf49RootLayout(Both):
    PLAIN = "export default function L({ children }) { return <html lang='en'><body>{children}</body></html>; }\n"
    HEAD = "export default function L({ children }) { return <html lang='en'><head><link rel='x' /></head><body>{children}</body></html>; }\n"
    PAGE = "export default function P() { return <h1>A</h1>; }\n"
    TITLED = "export const metadata = { title: 'a' };\n" + PAGE

    def test_a_site_without_any_metadata(self):
        self.fails(seo, {"app/layout.tsx": self.PLAIN, "app/page.tsx": self.PAGE})

    def test_metadata_somewhere(self):
        self.passes(seo, {"app/layout.tsx": self.PLAIN, "app/page.tsx": self.TITLED})
        self.passes(seo, {"app/layout.tsx": "export const metadata = { title: 'a' };\n" + self.PLAIN, "app/page.tsx": self.PAGE})
        self.passes(seo, {"app/layout.tsx": self.HEAD, "app/page.tsx": self.TITLED})
        self.fails(seo, {"app/layout.tsx": self.HEAD, "app/page.tsx": self.TITLED, "app/b/page.tsx": self.PAGE})


class Rf50Barrels(Both):
    HERO = ("export function Hero() { return <section><h1>What it does</h1><h2>How</h2><p>Text</p><h2>Why</h2><p>Text</p><h2>FAQ</h2>"
            "<p>By Ana Lima, updated 2026-01-02</p></section>; }\n")
    CONFIG = {"compilerOptions": {"paths": {"@/*": ["./*"]}}}

    def score(self, files):
        code, out = run(geo, {"tsconfig.json": self.CONFIG, **files})
        return int(out.split("page.tsx: ")[1].split("%")[0]), out

    def test_the_heading_behind_an_index_or_two_levels(self):
        page = 'import { Hero } from "@/components/home";\nexport default function P() { return <Hero />; }\n'
        direct = self.score({"app/x/page.tsx": page.replace("home", "home/hero"), "components/home/hero.tsx": self.HERO})[0]
        self.assertGreaterEqual(direct, 50)
        for index in ('export * from "./hero";\n', 'export { Hero } from "./hero";\n', 'export { H as Hero } from "./hero";\n'):
            hero = self.HERO.replace("function Hero", "function H") if "H as" in index else self.HERO
            self.assertEqual(self.score({"app/x/page.tsx": page, "components/home/index.ts": index, "components/home/hero.tsx": hero})[0], direct, index)
        levels = {"app/x/page.tsx": page, "components/home/index.tsx": 'import { Hero as H } from "./hero";\nexport const Hero = () => <H />;\n',
                  "components/home/hero.tsx": self.HERO}
        self.assertEqual(self.score(levels)[0], direct)

    def test_a_component_the_page_does_not_import(self):
        page = 'import { Other } from "@/components/home";\nexport default function P() { return <Other />; }\n'
        _, out = self.score({"app/x/page.tsx": page, "components/home/index.ts": 'export { Hero } from "./hero";\nexport { Other } from "./other";\n',
                             "components/home/hero.tsx": self.HERO, "components/home/other.tsx": "export const Other = () => <p>x</p>;\n"})
        self.assertIn("H1", out)

    def test_a_circular_import_ends(self):
        self.score({"app/x/page.tsx": 'import { A } from "@/components/a";\nexport default function P() { return <A />; }\n',
                    "components/a.tsx": 'import { B } from "./b";\nexport const A = () => <B />;\n',
                    "components/b.tsx": 'import { A } from "./a";\nexport const B = () => <A />;\n'})


class Rf51PagesNobodyCites(Both):
    HOME = {"app/page.tsx": "export default function P() { return <main><h1>What Acme does</h1><h2>How</h2><h2>Why</h2></main>; }\n"}
    PRIVATE = "export default function P() { return <p>x</p>; }\n"

    def test_pages_left_out(self):
        home = run(geo, self.HOME)[1]
        self.assertIn("page.tsx", home)
        for files in ({"app/a/page.tsx": "export const metadata = { robots: { index: false } };\n" + self.PRIVATE},
                      {"app/(app)/layout.tsx": "export const metadata = { robots: { index: false } };\nexport default ({ children }) => children;\n",
                       "app/(app)/a/page.tsx": self.PRIVATE},
                      {"app/a/page.tsx": "import { redirect } from 'next/navigation';\nexport default function P() { redirect('/y'); }\n"}):
            out = run(geo, {**self.HOME, **files})[1]
            self.assertNotIn("a/page.tsx: ", out, files)
            self.assertIn("Not scored: 1 page(s) marked noindex or that only redirect", out)
        for name in ("404.html", "pages/404.tsx"):
            self.assertNotIn("404", run(geo, {**self.HOME, name: self.PRIVATE})[1].split("-" * 60)[1], name)

    def test_pages_that_stay(self):
        for name, source in (("app/a/page.tsx", "import { redirect } from 'next/navigation';\nexport default function P() { if (x) redirect('/y'); return <p>x</p>; }\n"),
                             ("app/[slug]/page.tsx", self.PRIVATE)):
            self.assertIn(f"{name}: ", run(geo, {**self.HOME, name: source})[1])

    def test_the_home_page_of_a_group_or_a_locale(self):
        score = run(geo, self.HOME)[1].split("page.tsx: ")[1].split("%")[0]
        for name in ("app/[locale]/page.tsx", "app/(marketing)/page.tsx", "app/[lang]/(site)/page.tsx"):
            out = run(geo, {name: self.HOME["app/page.tsx"]})[1]
            self.assertEqual(out.split("page.tsx: ")[1].split("%")[0], score, name)


class Rf52Translations(Both):
    def test_an_empty_translation(self):
        out = run(i18n, {"locales/en.json": {"a": "Save", "b": ""}, "locales/pt.json": {"a": "", "b": ""}})[1]
        self.assertIn("MEDIUM", out)
        self.assertIn("a", out)
        self.assertNotIn("MEDIUM", run(i18n, {"locales/en.json": {"a": "Save", "b": ""}, "locales/pt.json": {"a": "Salvar", "b": ""}})[1])

    def test_files_that_are_not_read_are_named(self):
        for suffix in ("ts", "js", "yml", "php"):
            code, out = run(i18n, {f"src/locales/en.{suffix}": "x", f"src/locales/pt.{suffix}": "x"})
            self.assertEqual(code, 3, (suffix, out))
            self.assertIn(f"SKIPPED (.{suffix} files not validated)", out)
        out = run(i18n, {"src/locales/index.ts": "x", "locales/en.json": {"a": "A"}, "locales/pt.json": {"a": "A"}})[1]
        self.assertNotIn("not validated", out)

    def test_the_stop_at_a_hundred_is_said(self):
        files = {f"src/a{n}.tsx": "export const A = () => <p>Save the whole document now</p>;\n" for n in range(120)}
        out = run(i18n, {**files, "locales/en.json": {"a": "A"}, "locales/pt.json": {"a": "A"}})[1]
        self.assertRegex(out, r"(?i)first 100|100 (?:files|findings)")


class Rf53TestFiles(Both):
    def test_a_test_is_no_screen(self):
        good = {"src/B.tsx": "export const B = () => <button>Save</button>;\n"}
        bad = "test('a', () => { render(<button></button>); });\n"
        for name in ("src/B.test.tsx", "src/B.spec.jsx", "src/__tests__/B.tsx", "cypress/B.tsx"):
            self.passes(a11y, {**good, name: bad})
        self.fails(a11y, {**good, "src/C.tsx": "export const C = () => <button></button>;\n"})
        token = RN + "import AsyncStorage from '@react-native-async-storage/async-storage';\nAsyncStorage.setItem('token', 'x');\n"
        app = {"src/A.tsx": RN + "export const A = () => <View><Text>a</Text></View>;\n"}
        self.passes(mobile, {**app, "__tests__/a.test.tsx": token})
        self.fails(mobile, {**app, "src/a.tsx": token})

    def test_a_project_below_a_folder_named_after_a_test_tool(self):
        locales = {"locales/en.json": {"a": "A", "b": "B"}, "locales/pt.json": {"a": "A"}}
        text = {"src/a.tsx": "export const A = () => <p>Save the whole document now</p>;\n"}
        plain = run(i18n, {**locales, **text})
        below = run(i18n, {**locales, **text}, subdir="cypress/app")
        self.assertIn("src/a.tsx", plain[1].replace("\\", "/"))
        self.assertIn("src/a.tsx", below[1].replace("\\", "/"))
        self.fails_below = run(a11y, {"src/C.tsx": "export const C = () => <button></button>;\n"}, subdir="__tests__/app")
        self.assertEqual(self.fails_below[0], 1)


class Rf54IconButtons(Both):
    def button(self, body, source="lucide-react", names="Trash2, X"):
        return {"src/a.tsx": f'import {{ {names} }} from "{source}";\nexport const A = () => <button onClick={{f}}>{body}</button>;\n'}

    def test_an_icon_is_no_name(self):
        self.fails(a11y, self.button("<Trash2 />"))
        self.fails(a11y, self.button("<Trash2 size={16} />", "@heroicons/react/24/solid"))
        self.fails(a11y, self.button("<FaTrash />", "react-icons/fa", "FaTrash"))

    def test_a_name_beside_the_icon(self):
        for body in ("<Trash2 /> Delete", '<Trash2 aria-label="Delete" />', '<Trash2 /><span className="sr-only">Delete</span>', "<Trash2 />{label}",
                     "<Trash2 /><Label />"):
            self.passes(a11y, self.button(body))
        self.passes(a11y, self.button("<Label />", "./label", "Label"))


class Rf55WholePage(Both):
    FIELD = '<input type="email" name="email" id="email">'

    def test_a_field_of_a_complete_page(self):
        self.fails(a11y, {"a.html": PAGE.format(self.FIELD)}, "no <label for> with its id")
        self.passes(a11y, {"a.html": PAGE.format('<label for="email">Email</label>' + self.FIELD)})
        self.passes(a11y, {"a.html": PAGE.format("{% csrf_token %}" + self.FIELD)})
        self.passes(a11y, {"a.html": PAGE.format('<input type="email" aria-label="Email" name="email">')})
        self.passes(a11y, {"src/a.tsx": "export const A = () => <input id='email' name='email' />;\n"})


class Rf56CorrectPatterns(Both):
    HEADER = "import { Header } from './Header';\nexport default ({ children }) => <html lang='en'><body><Header /><main id='main'>{children}</main></body></html>;\n"

    def test_the_skip_link_of_the_header(self):
        self.passes(a11y, {"src/Layout.tsx": self.HEADER, "src/Header.tsx": "export const Header = () => <header><a href='#main'>Skip to main content</a><nav>x</nav></header>;\n"})
        self.fails(a11y, {"src/Layout.tsx": self.HEADER, "src/Header.tsx": "export const Header = () => <header><nav>x</nav></header>;\n"}, "skip")

    def test_backdrop_and_options(self):
        self.passes(a11y, {"src/a.tsx": "export const A = () => <div aria-hidden=\"true\" onClick={close} />;\n"})
        combobox = "export const A = () => <><input aria-label='City' %s /><ul role='listbox'><li role='option' onClick={pick}>x</li></ul></>;\n"
        self.passes(a11y, {"src/a.tsx": combobox % "aria-activedescendant={id}"})
        self.fails(a11y, {"src/a.tsx": combobox % ""}, "onClick")
        self.fails(a11y, {"src/a.tsx": "export const A = () => <div onClick={close}>x</div>;\n"}, "onClick")


class Rf57OneHeadingAtATime(Both):
    def test_components_of_one_file(self):
        meta = "export const metadata = { title: 'a', description: 'b' };\n"
        empty = meta + "function Empty() { return <h1>E</h1>; }\n"
        self.passes(seo, {"app/page.tsx": empty + "export default function P() { if (x) return <Empty />; return <h1>H</h1>; }\n"})
        self.fails(seo, {"app/page.tsx": empty + "export default function P() { return <><Empty /><h1>H</h1></>; }\n"}, "Multiple H1")


class Rf58Purples(Both):
    def test_shadcn_and_tailwind_config(self):
        self.fails(ux, {"src/a.css": ":root { --primary: 262.1 83.3% 57.8%; }\n"}, "PURPLE")
        self.passes(ux, {"src/a.css": ":root { --primary: 221.2 83.2% 53.3%; --chart-1: 262.1 83.3% 57.8%; }\n"})
        config = "export default { theme: { extend: { colors: { primary: '%s' } } } };\n"
        css = {"src/a.css": "a { color: #111 }\n"}
        self.fails(ux, {**css, "tailwind.config.ts": config % "#7c3aed"}, "PURPLE")
        self.passes(ux, {**css, "tailwind.config.ts": config % "#2563eb"})

    def test_a_purple_declared_in_any_notation(self):
        css = {"src/a.css": "a { color: oklch(0.54 0.25 293) }\n"}
        for color in ("oklch(0.54 0.25 293)", "rgb(124, 58, 237)", "hsl(262 83% 58%)"):
            self.passes(ux, {**css, "DESIGN.md": f"- Accent: {color}\n"})
        self.fails(ux, {**css, "DESIGN.md": "- Accent: oklch(0.6 0.2 250)\n"}, "PURPLE")


class Rf59NamedScrollHandlers(Both):
    def test_a_handler_of_the_same_file(self):
        source = "export function A() {\n  const h = () => { %s };\n  return <div onScroll={h}>x</div>;\n}\n"
        self.fails(ux, {"src/a.tsx": source % 'el.style.top = "1px"'})
        self.passes(ux, {"src/a.tsx": source % "setY(el.scrollTop)"})
        self.fails(ux, {"src/a.js": 'function h() { el.style.height = "1px"; }\nwindow.addEventListener("scroll", h);\nexport const A = () => <p>x</p>;\n'})


class Rf60GsapPlugin(Both):
    IMPORT = 'import gsap from "gsap";\nimport { ScrollTrigger } from "gsap/ScrollTrigger";\ngsap.registerPlugin(ScrollTrigger);\n'

    def test_registering_animates_nothing(self):
        self.passes(ux, {"src/a.tsx": self.IMPORT + "export const P = ({ children }) => children;\n"})
        self.fails(ux, {"src/a.tsx": self.IMPORT + "export function A() { useEffect(() => { gsap.to('.a', { x: 1 }); }, []); return <p>x</p>; }\n"}, "GSAP")


class Rf61Shadows(Both):
    def test_the_offset_of_a_shadow_is_no_size(self):
        sheet = RN + "const s = StyleSheet.create({ card: { shadowOffset: { width: 0, height: 2 }, height: %d, width: %d } });\nexport const A = () => <Pressable style={s.card}><Text>x</Text></Pressable>;\n"
        self.fails(mobile, {"src/a.tsx": sheet % (30, 30)})
        self.passes(mobile, {"src/a.tsx": sheet % (48, 48)})
        self.passes(mobile, {"src/a.tsx": RN + "export const A = () => <Pressable style={{ height: 48, shadowOffset: { width: 0, height: 12 } }}><Text>x</Text></Pressable>;\n"})


class Rf62FocusEffect(Both):
    def test_a_subscription_without_cleanup(self):
        source = RN + "export function A() { %s(%s); return <View />; }\n"
        leak, clean = "() => { AppState.addEventListener('change', f); }", "() => { const s = AppState.addEventListener('change', f); return () => s.remove(); }"
        for effect, wrap in (("useFocusEffect", "useCallback(%s, [])"), ("useLayoutEffect", "%s, []"), ("useEffect", "%s, []")):
            self.fails(mobile, {"src/a.tsx": source % (effect, wrap % leak)})
            self.passes(mobile, {"src/a.tsx": source % (effect, wrap % clean)})


class Rf63VueComment(Both):
    def test_a_commented_paragraph(self):
        locales = {"locales/en.json": {"a": "A"}, "locales/pt.json": {"a": "A"}}
        text = "<p>Save the whole document now</p>"
        self.assertNotIn("hard-coded string", run(i18n, {**locales, "src/a.vue": f"<template><div><!-- {text} --></div></template>\n"})[1])
        self.assertIn("hard-coded string", run(i18n, {**locales, "src/a.vue": f"<template><div>{text}</div></template>\n"})[1])


class Rf77NativeDriver(Both):
    def test_a_declared_false_gets_one_warning(self):
        source = RN + "Animated.timing(v, { toValue: 1%s }).start();\n"
        out = run(mobile, {"src/a.tsx": source % ", useNativeDriver: false"})[1]
        self.assertIn("Animation with useNativeDriver: false", out)
        self.assertNotIn("Animated component without useNativeDriver", out)
        self.assertIn("Animated component without useNativeDriver", run(mobile, {"src/a.tsx": source % ""})[1])


class Rf79FallbackFaces(Both):
    def face(self, name, source):
        return '@font-face { font-family: "%s"; src: %s; }\n' % (name, source)

    def test_a_metric_fallback_is_no_family(self):
        faces = "".join(self.face(n, 'url("a.woff2")') + self.face(n + " Fallback", 'local("Arial")') for n in ("Geist", "Geist Mono"))
        self.passes(ux, {"src/a.css": faces})
        four = "".join(self.face(n, 'url("a.woff2")') for n in ("Geist", "Lora", "Karla", "Sora"))
        self.fails(ux, {"src/a.css": four + self.face("Geist Fallback", 'local("Arial")')}, "font families")


if __name__ == "__main__":
    unittest.main()
