"""1.5.2 audit, slice ui-a: ux_audit, accessibility_checker, seo_checker and geo_checker.

Each test class names the finding (AUI-*) it covers. Every rule is checked in both directions: the reported
case, and the neighbour that must keep its verdict.
"""
from __future__ import annotations

import json
import re
import time
import unittest
from pathlib import Path

from audit_helpers import TESTS_DIR, TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
ux = load_audit("ux_audit")
seo = load_audit("seo_checker")
geo = load_audit("geo_checker")

BUTTON = "Native button without accessible text or label"
SKIP = "Document body is missing a skip-to-main-content link"
AUTOPLAY = "Autoplay media should be muted"
INPUT = "Native input without id, name, aria-label, or aria-labelledby"
HEAD_ISSUES = ["Missing <title> tag", "Missing meta description", "Missing Open Graph tags"]


def ux_audit(content: str, name: str = "page.tsx"):
    with TempProject() as project:
        project.write(name, content)
        auditor = ux.UXAuditor()
        auditor.audit_file(str(project.root / name))
    return auditor


def texts(found, marker: str):
    return [text for text in found if marker in text]


def one_line(unit: str, size: int) -> str:
    return (unit * (size // len(unit) + 1))[:size]


class TestAui03LinearTime(unittest.TestCase):
    """A 100 KB file on one line hung the audit: 25 KB took 2 s (prose) and 8 s (HTML), and it grew as n^2 and n^3."""

    # The fixed audit needs about 0.1 s for each of these files; the old one needed from 40 s to many minutes.
    LIMIT = 15
    SIZE = 150_000

    def assert_quick(self, function, label):
        started = time.monotonic()
        function()
        self.assertLess(time.monotonic() - started, self.LIMIT, label)

    def test_reported_inputs(self):
        for unit in ("Lorem ipsum dolor sit amet, consectetur text. ", '<div class="card"><span>word</span></div>'):
            source = one_line(unit, self.SIZE)
            self.assert_quick(lambda: ux_audit(source, "a.html"), unit)

    def test_other_long_lines(self):
        for unit in ("<div class=x ", "<a ", "<p", "<button>", "<a b={", "scroll gradient ", "useEffect return ", "1", "/*"):
            source = one_line(unit, self.SIZE)
            self.assert_quick(lambda: ux_audit(source), f"ux {unit}")
            self.assert_quick(lambda: a11y.check_content(source), f"accessibility {unit}")
            self.assert_quick(lambda: seo.check_content(source), f"seo {unit}")

    def test_line_pattern_answers_as_the_greedy_regex(self):
        pattern = ux._line_pattern("useEffect", "return", "gsap")
        for text, expected in (
                ("useEffect(() => { return () => gsap.killAll() })", True),
                ("useEffect return x useEffect return gsap", True), ("useEffect return useEffect gsap", True),
                ("return useEffect gsap", False), ("useEffect gsap return", False), ("useEffect return\ngsap", False)):
            with self.subTest(text):
                self.assertEqual(bool(pattern.search(text)), expected)

    def test_findings_on_a_long_line_are_kept(self):
        source = one_line('<div class="card"><span>word</span></div>', 100_000) + '<img src="/a.png">'
        self.assertEqual(len(texts(ux_audit(source, "a.html").issues, "Missing img alt text")), 1)
        self.assertTrue(ux.has_small_touch_targets("plain text .btn { height: 20px }"))
        self.assertTrue(ux.has_small_touch_targets("@media print { .btn { height: 20px } }"))


class TestAui06CommentMarksInStrings(unittest.TestCase):
    BROKEN = '<button></button>\n<img src="/a.png">\n<div onClick={go}>x</div>\n{/* end */}\n'

    def assert_all_audits_fail(self, first_line: str):
        with TempProject() as project:
            project.write("app/page.tsx", f"{first_line}\n{self.BROKEN}")
            for audit in (a11y, seo, ux):
                code, out = run_main(audit, [str(project.root)])
                self.assertEqual(code, 1, f"{audit.__name__}: {first_line}\n{out}")

    def test_a_glob_or_mime_type_in_a_string_hides_nothing(self):
        for first_line in (
                '<label htmlFor="foto">Foto</label><input type="file" id="foto" accept="image/*" />',
                "fetch(url, { headers: { Accept: '*/*' } });",
                'const icons = import.meta.glob("./*.svg");',
                "const pages = import.meta.glob('/src/pages/*.tsx');",
                'import type { A } from "@/*";',
                "const type = `image/*`;",
                "const all = `${base}/*`;",
                'const path = url.replace(/\\/*$/, "");',
                '<label htmlFor="f">F</label><input id="f" accept="\n  image/*,\n  .pdf" />',
                "<p>Accepts image/* files</p>",
                "<p>Don't {/* note */} it's</p>; const a = 'x/*';"):
            with self.subTest(first_line):
                self.assert_all_audits_fail(first_line)

    def test_an_attribute_after_the_mark_is_kept(self):
        self.assertEqual(a11y.check_content('<input type="file" accept="image/*" aria-label="Foto" />\n{/* end */}'), [])
        self.assertEqual(a11y.check_content('<input placeholder="see // here" aria-label="Search" />'), [])

    def test_real_comments_are_still_removed(self):
        for comment in ('{/* <img src="/a.png"> */}', '/* <img src="/a.png"> */', '<!-- <img src="/a.png"> -->',
                        '// <img src="/a.png">', '<!-- don\'t --><!-- <img src="/a.png"> -->',
                        "<p>Don't</p> {/* <img src=\"/a.png\"> */} <p>it's</p>", '/* a *//* <img src="/a.png"> */',
                        "const css = `\n/* <img src='/a.png'> */`;", "const html = `<!-- <img src='/a.png'> -->`;",
                        '{/* accept="image/*" <img src="/a.png"> */}', '/** a "quote */ // <img src="/a.png">'):
            with self.subTest(comment):
                self.assertNotIn("Image missing alt attribute", seo.check_content(comment + "\n<p>x</p>"))

    def test_lengths_and_lines_are_stable(self):
        source = "a /* x\ny */ b // c\n`\n/* z */` '/*' <!-- q\n -->\n/* open"
        clean = a11y.strip_comments(source)
        self.assertEqual([len(line) for line in clean.split("\n")], [len(line) for line in source.split("\n")])
        self.assertIn("'/*'", clean)
        self.assertTrue(clean.endswith("/* open"))
        for word in ("x", "y", "c", "z", "q"):
            self.assertNotIn(word, clean)


class TestAui07HeadWrittenByTheFramework(unittest.TestCase):
    HEAD = '<html lang="en"><head><link rel="preconnect" href="https://x.test" /></head><body>{children}</body></html>'

    def issues(self, name: str, content: str):
        with TempProject() as project:
            project.write(name, content)
            self.assertIn(name, [path.relative_to(project.root).as_posix() for path in seo.find_pages(project.root)])
            return seo.check_page(project.root / name, project.root)["issues"]

    def test_correct_framework_files_pass(self):
        layout = "export default function Layout({ children }) { return (" + self.HEAD + ") }\n"
        cases = {
            "metadata": ("app/layout.tsx", 'export const metadata: Metadata = { title: "T", description: "d" };\n' + layout),
            "generateMetadata": ("app/layout.tsx", "export async function generateMetadata({ params }) { return {} }\n" + layout),
            "arrow": ("app/layout.tsx", "export const generateMetadata = async () => ({});\n" + layout),
            "re-export": ("app/layout.tsx", "export { viewport, metadata } from './seo';\n" + layout),
            "document": ("pages/_document.tsx", 'import { Html, Head } from "next/document";\nexport default () => <Html lang="en"><Head /></Html>;\n'),
            "app": ("pages/_app.tsx", 'import Head from "next/head";\nexport default ({ Component, pageProps }) => <><Head>'
                                      '<meta name="viewport" content="width=device-width" /></Head><Component {...pageProps} /></>;\n'),
            "react router": ("app/root.tsx", '<html lang="en"><head><Meta /><Links /></head><body /></html>'),
        }
        for label, (name, content) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.issues(name, content), [])

    def test_other_heads_are_still_checked(self):
        for name, content in (
                ("app/layout.tsx", "// export const metadata = {}\nexport default () => " + self.HEAD),
                ("app/layout.tsx", "const metadata = { title: 'T' };\nexport default () => " + self.HEAD),
                ("pages/about.tsx", 'import Head from "next/head";\nexport default () => <Head><link rel="icon" href="/f.ico" /></Head>;'),
                ("index.html", '<html lang="en"><head><link rel="icon" href="/f.ico"></head><body></body></html>')):
            with self.subTest(content):
                self.assertEqual(self.issues(name, content), HEAD_ISSUES)

    def test_the_other_checks_still_run_on_a_metadata_page(self):
        issues = seo.check_content('export const metadata = {};\n<main><h1>a</h1><h1>b</h1><img src="/a.png" /></main>')
        self.assertEqual(issues, ["Multiple H1 tags (2)", "Image missing alt attribute"])


class TestAui15GsapAndScroll(unittest.TestCase):
    def gsap(self, content, name="Box.tsx"):
        return texts(ux_audit(content, name).issues, "GSAP")

    def test_gsap_cleanup(self):
        clean = (
            "useGSAP(() => { gsap.to('.a', { x: 1 }) }, { scope: ref });",
            "useEffect(() => {\n const ctx = gsap.context(() => {});\n return () => ctx.revert();\n}, []);",
            "useEffect(() => {\n gsap.to(el, { x: 1 });\n return () => gsap.killTweensOf(el);\n}, []);",
            "// one day: gsap\nexport const A = () => <p>x</p>;",
            "import useScrollTrigger from '@mui/material/useScrollTrigger';\nconst on = useScrollTrigger();")
        for content in clean:
            with self.subTest(content):
                self.assertEqual(self.gsap(content), [])
        self.assertEqual(self.gsap('<script src="gsap.min.js"></script><script>gsap.to(".a", { x: 1 })</script>', "index.html"), [])

    def test_gsap_leaks_are_still_found(self):
        for name in ("Box.tsx", "Box.vue"):
            self.assertEqual(len(self.gsap("useEffect(() => { gsap.to(el, { x: 1 }) }, []);", name)), 1)
        self.assertEqual(len(self.gsap("useEffect(() => { gsap.to(el, { x: 1 }) }, []); // kill() later")), 1)

    def scroll(self, content):
        return texts(ux_audit(content).issues, "Scroll handler")

    def test_a_class_or_a_state_key_is_not_a_layout_write(self):
        for content in (
                '<ul onScroll={handle} className="absolute left-0 h-full" />',
                "<ul onScroll={(e) => { if (e.target.scrollTop === top) load() }} style={{ height: 1 }} />",
                "<ul onScroll={(e) => setPos({ top: e.currentTarget.scrollTop })} />",      # state, not a style write
                "<ul onScroll={(e) => { pos.current.top = e.currentTarget.scrollTop }} />",  # a ref that holds a number
                "<ul onScroll={(e) => { el.style.transform = `translateY(${y}px)` }} />",
                '<ul onScroll={handle} onClick={() => { el.style.left = "1px" }} />',
                '<ul onScroll={() => { if (el.style.top === "0px") stop() }} />'):
            with self.subTest(content):
                self.assertEqual(self.scroll(content), [])

    def test_layout_writes_in_the_handler_are_found(self):
        for content in (
                '<ul onScroll={(e) => { el.style.left = "1px"; }} />',
                '<ul\n  onScroll={(e) => {\n    ref.current.style.height = `${e.target.scrollTop}px`;\n  }}\n/>',
                '<ul onScroll={() => el.style.setProperty("top", y)} />',
                "const onScroll = () => { bar.style.width = `${p}%`; };",
                "const onScroll = ({ target }) => { bar.style.width = target.scrollTop; };",
                "function onScroll(e) {\n  bar.style['top'] = 1;\n}"):
            with self.subTest(content):
                self.assertEqual(len(self.scroll(content)), 1)


class TestAui16PurpleBanIsADefault(unittest.TestCase):
    CSS = ".btn { background: #7c3aed; }\n"

    def run_ux(self, design, css=CSS, target=""):
        with TempProject() as project:
            project.write("web/a.css", css)
            if design is not None:
                project.write("DESIGN.md", design)
            code, out = run_main(ux, [str(project.root / target), "--json"])
        report = json.loads(out)
        return code, texts(report["issues"], "[Color]"), texts(report["warnings"], "urple")

    def test_a_purple_declared_in_design_md_is_a_warning(self):
        for design in ("Primary: #7c3aed (brand)\n", 'colors:\n  primary: "#5B21B6"\n',
                       "| `colors.primary` | #7C3AED | Brand; do not use for body text |\n"):
            with self.subTest(design):
                code, issues, warnings = self.run_ux(design)
                self.assertEqual((code, issues, len(warnings)), (0, [], 1))
        # another purple of the same family, as a class
        self.assertEqual(self.run_ux("Primary: #5b21b6\n", ".a { @apply bg-violet-800; }\n")[0], 0)
        # a subfolder and a single file find the same DESIGN.md
        self.assertEqual(self.run_ux("Primary: #7c3aed\n", target="web")[0], 0)
        self.assertEqual(self.run_ux("Primary: #7c3aed\n", target="web/a.css")[0], 0)

    def test_purple_still_blocks_by_default(self):
        templates = TESTS_DIR.parent / "kit" / "templates"
        designs = [None, "Primary: #0f766e\n", "Info: #4f46e5, rose #ec4899, surface #f5f3ff\n",
                   "- Don't use purple (#8b5cf6).\n", "<!-- old: #7c3aed -->\nPrimary: #0f766e\n"]
        designs += [(templates / lang / "design.md").read_text("utf-8") for lang in ("en", "pt-BR")]
        for design in designs:
            with self.subTest((design or "none")[:40]):
                code, issues, _ = self.run_ux(design)
                self.assertEqual((code, len(issues)), (1, 1))
        self.assertIn("DESIGN.md", self.run_ux(None)[1][0])

    def test_a_pale_tint_is_not_a_primary_or_accent_color(self):
        for css in (".a { border-color: #ede9fe; }\n", ".a { @apply bg-purple-100; }\n"):
            code, issues, warnings = self.run_ux(None, css)
            self.assertEqual((code, issues, len(warnings)), (0, [], 1), css)
        self.assertEqual(self.run_ux(None, ".a { border-color: #ede9fe; color: #7c3aed; }\n")[0], 1)


class TestAui25Accessibility(unittest.TestCase):
    PAGE = '<html lang="pt"><body>{}<header><nav><a href="/x">X</a></nav></header><main id="conteudo">x</main></body></html>'

    def test_skip_links(self):
        for link in ('<a href="#conteudo">Ir para o conteúdo</a>', "<SkipLink />", "<SkipNavLink>Skip</SkipNavLink>",
                     '<a onClick={() => go()} href="#inhalt">Inhalt</a>', '<Link href={"#principal"}>Principal</Link>'):
            with self.subTest(link):
                self.assertNotIn(SKIP, a11y.check_content(self.PAGE.replace("{}", link)))
        inside = self.PAGE.replace("{}", "").replace("<header>", '<header><a href="#conteudo">Ir para o conteúdo</a>')
        self.assertNotIn(SKIP, a11y.check_content(inside))

    def test_links_that_do_not_skip(self):
        for link in ("", '<a href="#">Topo</a>', '<a href="/home">Home</a>', "<SkipForward />", "<Skeleton />"):
            with self.subTest(link):
                self.assertIn(SKIP, a11y.check_content(self.PAGE.replace("{}", link)))
        anchors = self.PAGE.replace("{}", "").replace('<a href="/x">X</a>', '<a href="#precos">Preços</a>')
        self.assertIn(SKIP, a11y.check_content(anchors))

    def test_buttons_with_a_name(self):
        for button in (
                '<button title="Fechar"></button>', "<button {...props}></button>", "<button {...props} />",
                '<button title="Fechar"><svg/></button>', '<button aria-label="Fechar"><svg/></button>',
                "<button><svg><title>Fechar</title><path d='M0' /></svg></button>",
                '<button><svg aria-label="Fechar"><path /></svg></button>', '<button><img src="x.png" alt="Fechar"></button>',
                "<button><img src={x} alt={label} /></button>", "<button><svg/> Fechar</button>",
                '<button><svg/><span class="sr-only">Fechar</span></button>', "<button><svg/>{label}</button>",
                "<button><svg/><Label /></button>", "<button><CloseIcon /></button>", "<button>{children}</button>",
                '<button><svg/><span id="label"></span></button>',
                "<button onClick={() => go()}>Ir</button>", "<button type='submit' style={{ display: 'none' }} ref={r} />",
                '<button type="submit" hidden></button>'):
            with self.subTest(button):
                self.assertNotIn(BUTTON, a11y.check_content(button))

    def test_buttons_without_a_name(self):
        for button in (
                "<button></button>", '<button title=""></button>', '<button class="md:hidden"><svg/></button>', "<button><svg/></button>",
                '<button><i class="icon"></i></button>',
                "<button><svg viewBox='0 0 1 1'><path d='M0' /></svg></button>", '<button><img src="x.png"></button>',
                '<button><img src="x.png" alt=""></button>', '<button><span class="icon"><svg><use href="#x" /></svg></span></button>',
                "<button onClick={() => close()}>\n  <svg onLoad={() => x} />{' '}\n</button>",
                '<button type="button" onClick={go} />\n<p>text</p>\n<button>Save</button>'):
            with self.subTest(button):
                self.assertIn(BUTTON, a11y.check_content(button))

    def test_autoplay(self):
        for video in ("<video autoPlay={false} />", "<video autoPlay muted />", '<video data-autoplay="1"></video>'):
            self.assertNotIn(AUTOPLAY, a11y.check_content(video), video)
        for video in ("<video autoPlay />", "<video autoPlay={true} />", "<video autoPlay muted={false} />", '<video autoplay="false"></video>'):
            self.assertIn(AUTOPLAY, a11y.check_content(video), video)


class TestAui28FontFamilies(unittest.TestCase):
    def families(self, content, name="a.css"):
        return texts(ux_audit(content, name).issues, "font families detected")

    def test_one_family_is_counted_once(self):
        cases = {
            "no final semicolon": "".join(f".c{i} {{ color: red; font-family: Inter }}\n" for i in range(5)),
            "style attributes": "".join(f'<p style="font-family: Inter">text {i}</p>' for i in range(5)),
            "single quotes": "".join(f"<p style='font-family: \"Open Sans\", serif'>text {i}</p>" for i in range(5)),
            "variables": ".a{font-family:var(--font-sans);}.b{font-family:var(--font-mono);}.c{font-family:unset;}"
                         ".d{font-family:inherit !important;}.e{font-family:ui-monospace,monospace;}",
            "system stacks": ".a{font-family:ui-sans-serif,system-ui;}.b{font-family:ui-serif;}.c{font-family:ui-monospace;}"
                             ".d{font-family:-apple-system,BlinkMacSystemFont;}.e{font-family:Inter;}",
            "font-face": "@font-face { font-family: 'Open Sans'; src: url(a.woff2) }\n@font-face { font-family: 'Noto Serif' }\n"
                         ".a { font-family: 'Open Sans', sans-serif }\n.b { font-family: \"Noto Serif\" }\n",
            "important": ".a{font-family:Inter!important;}.b{font-family:Inter !important;}.c{font-family:Inter;}.d{font-family: 'Inter' !important;}",
            "google font url": "@import url('https://fonts.googleapis.com/css2?family=Inter');\n.a{font-family:Inter}.b{font-family:Lora}"
                               ".c{font-family:Karla}",
        }
        for label, content in cases.items():
            with self.subTest(label):
                self.assertEqual(self.families(content, "a.css" if "<p" not in content else "a.html"), [])

    def test_four_families_still_fail(self):
        css = ".a{font-family:Inter}.b{font-family:'Open Sans',serif}.c{font-family:\"Lora\"}.d{font-family:Karla !important}"
        self.assertIn("4 font families", self.families(css)[0])
        links = "".join(f'<link href="https://fonts.googleapis.com/css2?family={name}" rel="stylesheet">\n' for name in ("Inter", "Lora", "Karla", "Roboto"))
        self.assertIn("4 font families", " ".join(self.families(links, "a.html")))

    def test_will_change_without_a_final_semicolon(self):
        self.assertEqual(len(texts(ux_audit(".a { will-change: width }", "a.css").issues, "will-change")), 1)
        self.assertEqual(texts(ux_audit(".a { will-change: transform }", "a.css").issues, "will-change"), [])


class TestAui30GeoContent(unittest.TestCase):
    HERO = "export const Hero = () => <><h1>T</h1><h2>a</h2><h2>b</h2></>;\n"

    def score(self, files, page="app/about/page.tsx"):
        with TempProject() as project:
            for name, content in files.items():
                project.write(name, content)
            return geo.check_page(project.root / page, project.root)["score"]

    def test_components_behind_an_alias_are_followed(self):
        page = 'import { Hero } from "{}";\nexport default () => <Hero />;\n'
        cases = {
            "relative": ({"components/hero.tsx": self.HERO}, "../../components/hero", "app/about/page.tsx"),
            "root": ({"components/hero.tsx": self.HERO}, "@/components/hero", "app/about/page.tsx"),
            "src": ({"src/components/hero/index.tsx": self.HERO}, "@/components/hero", "src/app/about/page.tsx"),
            "tsconfig": ({"lib/web/hero.tsx": self.HERO,
                          "tsconfig.json": '{\n  // aliases\n  "compilerOptions": { "paths": { "@web/*": ["./lib/web/*"], } },\n}'},
                         "@web/hero", "app/about/page.tsx"),
            "baseUrl": ({"src/ui/hero.tsx": self.HERO, "jsconfig.json": '{"compilerOptions": {"baseUrl": "src"}}'},
                        "ui/hero", "app/about/page.tsx"),
            "workspace": ({"apps/web/components/hero.tsx": self.HERO}, "@/components/hero", "apps/web/app/about/page.tsx"),
            "generated ui": ({"components/ui/hero.tsx": self.HERO}, "@/components/ui/hero", "app/about/page.tsx"),
        }
        for label, (files, specifier, name) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.score({**files, name: page.replace("{}", specifier)}, name), 70)
        lazy = 'const Hero = dynamic(() => import("@/components/hero"));\nexport default () => <Hero />;\n'
        self.assertEqual(self.score({"components/hero.tsx": self.HERO, "app/about/page.tsx": lazy}), 70)

    def test_missing_headings_are_still_reported(self):
        page = 'import { Hero } from "@/components/hero";\nimport x from "react";\nexport default () => <Hero />;\n'
        self.assertEqual(self.score({"components/hero.tsx": "export const Hero = () => <p>x</p>;\n", "app/about/page.tsx": page}), 0)
        self.assertEqual(self.score({"app/about/page.tsx": page, "tsconfig.json": "not json"}), 0)

    def test_a_ui_primitive_adds_no_second_h1(self):
        page = 'import { H1 } from "@/components/ui/typography";\nexport default () => <><h1>T</h1><h2>a</h2><h2>b</h2></>;\n'
        files = {"components/ui/typography.tsx": "export const H1 = (p) => <h1 {...p} />;\n", "app/about/page.tsx": page}
        self.assertEqual(self.score(files), 70)

    def test_comments_and_shell_lines_are_not_headings(self):
        page = "<html><body>{}<h1>T</h1><h2>a</h2><h2>b</h2></body></html>"
        for extra in ("", "<!-- <h1>velho</h1> -->", "<pre>\n# npm install\n# npm test\n</pre>"):
            with self.subTest(extra):
                self.assertEqual(self.score({"index.html": page.replace("{}", extra)}, "index.html"), 70)
        self.assertEqual(self.score({"index.html": page.replace("{}", "<h1>two</h1>")}, "index.html"), 35)

    def test_markdown_headings_still_count(self):
        page = 'import Post from "./post.mdx";\nexport default () => <Post />;\n'
        markdown = "# Title\n\n{/* # old */}\n## One\n\n```bash\n# not a heading\n```\n\n## Two\n"
        self.assertEqual(self.score({"app/about/page.tsx": page, "app/about/post.mdx": markdown}), 70)
        commented = "# Title\n\n{/*\n# old\n*/}\n<!--\n# older\n-->\n## One\n\n## Two\n"
        self.assertEqual(self.score({"app/about/page.tsx": page, "app/about/post.mdx": commented}), 70)

    def test_the_cap_is_reported(self):
        with TempProject() as project:
            for index in range(103):
                project.write(f"p{index:03}.html", "<h1>T</h1><h2>a</h2><h2>b</h2>")
            _, out = run_main(geo, [str(project.root)])
            self.assertIn("Found 103 public pages; analyzing the first 100", out)
            self.assertEqual(len(geo.find_web_pages(project.root)), 100)


class TestAui38Author(unittest.TestCase):
    def has_author(self, text):
        with TempProject() as project:
            project.write("blog/a.html", f"<h1>T</h1><h2>a</h2><h2>b</h2><p>{text}</p>")
            result = geo.check_page(project.root / "blog" / "a.html", project.root)
        return "Author attribution found" in result["passed"]

    def test_words_that_name_no_author(self):
        for text in ("Send the Authorization header", "authorize the app", "an authorised user", "a certificate authority",
                     "unauthorized", "authorization_code", "authoritative DNS", "authoring tools", "no name"):
            self.assertFalse(self.has_author(text), text)

    def test_author_fields(self):
        for text in ("author: Ana", "{authorName}", "{post.authorId}", "{authorImage}", "{authorInfo}", "{authorItems}",
                     "the authors", 'rel="author"', '"author": {"@type": "Person"}', "byline"):
            self.assertTrue(self.has_author(text), text)


class TestAui41And42Report(unittest.TestCase):
    def test_no_passed_checks_counter(self):
        with TempProject() as project:
            project.write("a.html", "<p>Hello</p>")
            code, out = run_main(ux, [str(project.root)])
            _, as_json = run_main(ux, [str(project.root), "--json"])
        self.assertEqual(code, 0)
        self.assertNotIn("PASSED CHECKS", out)
        self.assertNotIn("passed_checks", json.loads(as_json))

    def test_one_warning_for_a_plain_hero(self):
        def hero(content):
            return texts(ux_audit(content).warnings, "Hero section")
        self.assertEqual(len(hero("<h1>a</h1>")), 1)
        self.assertEqual(hero('<h1 class="animate-in">a</h1>'), [])
        self.assertEqual(hero('<h1 class="bg-teal-600">a</h1>'), [])

    def test_the_source_names_only_files_of_the_kit(self):
        source = Path(ux.__file__).read_text("utf-8")
        for stale in ("80+", "visual-effects.md", "color-system.md", "animation-guide.md", "motion-graphics.md"):
            self.assertNotIn(stale, source)
        kit = {path.name for path in (TESTS_DIR.parent / "kit").rglob("*.md")} | {"DESIGN.md"}  # DESIGN.md: of the user's project
        for audit in (ux, load_audit("mobile_audit")):
            named = set(re.findall(r"[\w-]+\.md\b", Path(audit.__file__).read_text("utf-8")))
            self.assertLessEqual(named, kit, audit.__name__)


if __name__ == "__main__":
    unittest.main()
