"""1.5.0: known false positives and gaps of the audit scripts, one test group per script.

- security_scan: headers set in Next.js middleware/proxy were invisible ("No obvious security-header
  configuration" although ``middleware.ts`` sets a CSP); a CORS wildcard written as a template literal
  was missed; ``dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(x) }}`` was a high finding.
- ux_audit: pure-CSS scroll-driven animations FAILED asking for requestAnimationFrame; touch targets
  were measured against 44px (AAA) on any ``height`` (``line-height: 20px``, icons, dividers); OKLCH and
  ``color-mix()`` tokens were "without HSL"; View Transitions were "routing without page transitions".
- seo_checker: ``alt=""`` (the mark of a decorative image) failed the audit.
- accessibility_checker: ``<li role="menuitem" tabindex="0" onclick onkeydown>`` was reported, and so was
  any JSX element whose attributes follow an arrow function (``onClick={() => go()}`` cut the tag).
- react_performance_checker: ``<img>`` in a Next.js project was a warning even for SVGs, OG images and
  static exports; it is now an INFO hint that never blocks.
"""
from __future__ import annotations

import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

security_scan = load_audit("security_scan")
ux_audit = load_audit("ux_audit")
seo = load_audit("seo_checker")
a11y = load_audit("accessibility_checker")
react = load_audit("react_performance_checker")

NEXT_PACKAGE = '{"dependencies": {"next": "14.0.0", "react": "18.2.0"}}'
HEADERS_MIDDLEWARE = (
    "import { NextResponse } from 'next/server'\n"
    "export function middleware(req) {\n"
    "  const res = NextResponse.next()\n"
    "  res.headers.set('Content-Security-Policy', \"default-src 'self'\")\n"
    "  return res\n"
    "}\n"
)


class TestSecurityScanHeaders(unittest.TestCase):
    def config(self, files):
        with TempProject() as project:
            project.write("package.json", NEXT_PACKAGE)
            for rel, text in files.items():
                project.write(rel, text)
            return security_scan.scan_configuration(str(project.root))

    def missing_headers(self, result):
        return any(f.get("issue") == "No obvious security-header configuration found" for f in result["findings"])

    def test_headers_in_middleware_or_proxy_count(self):
        for rel in ("middleware.ts", "middleware.js", "middleware.mjs", "src/middleware.ts", "proxy.ts", "src/proxy.ts"):
            with self.subTest(rel):
                result = self.config({"next.config.js": "module.exports = {}\n", rel: HEADERS_MIDDLEWARE})
                self.assertFalse(self.missing_headers(result), result["findings"])
                self.assertIs(result["checks"]["security_headers_config"], True)

    def test_monorepo_app_middleware_counts(self):
        result = self.config({
            "apps/web/next.config.js": "module.exports = {}\n",
            "apps/web/middleware.ts": HEADERS_MIDDLEWARE,
        })
        self.assertFalse(self.missing_headers(result), result["findings"])

    def test_middleware_without_headers_still_reports_the_missing_headers(self):
        result = self.config({"middleware.ts": "export function middleware() {}\n"})
        self.assertTrue(self.missing_headers(result))

    def test_next_headers_in_another_file_count_only_when_imported(self):
        # In a Next.js app a header written in another file reaches a response only through the middleware or
        # next.config.*: a file that neither of them imports does not count.
        files = {
            "next.config.js": "module.exports = {}\n",
            "src/lib/headers.ts": HEADERS_MIDDLEWARE,
            "src/lib/middleware.ts": HEADERS_MIDDLEWARE,
            "src/app/page.ts": "export const x = 1\n",
        }
        self.assertTrue(self.missing_headers(self.config(files)))
        importer = "import { middleware as headers } from './src/lib/headers'\nexport const middleware = headers\n"
        self.assertFalse(self.missing_headers(self.config({**files, "middleware.ts": importer})))


class TestSecurityScanCors(unittest.TestCase):
    def findings(self, rel, text):
        with TempProject() as project:
            project.write(rel, text)
            result = security_scan.scan_configuration(str(project.root))
        # a bare next.config.js is a web project without security headers: not what these tests are about
        return [f["issue"] for f in result["findings"] if not f["issue"].startswith("No obvious security-header")]

    def test_wildcard_in_any_quote_style(self):
        for quote in ('"', "'", "`"):
            with self.subTest(quote):
                text = f"module.exports = {{ headers: [{{ key: 'Access-Control-Allow-Origin', value: {quote}*{quote} }}] }}\n"
                self.assertEqual(self.findings("next.config.js", text), ["CORS wildcard"])

    def test_wildcard_set_in_middleware(self):
        text = "export function middleware() { res.headers.set('Access-Control-Allow-Origin', `*`) }\n"
        self.assertEqual(self.findings("middleware.ts", text), ["CORS wildcard"])

    def test_specific_origin_is_fine(self):
        for value in ('"https://app.example.com"', "`https://${host}`", "'*.example.com'"):
            with self.subTest(value):
                text = f"module.exports = {{ key: 'Access-Control-Allow-Origin', value: {value} }}\n"
                self.assertEqual(self.findings("next.config.js", text), [])


class TestSecurityScanSanitizedInnerHtml(unittest.TestCase):
    def lines(self, source, name="Comment.tsx"):
        with TempProject() as project:
            project.write(name, source)
            findings = security_scan.scan_code_patterns(str(project.root))["findings"]
        return [f["line"] for f in findings if f["pattern"] == "dangerouslySetInnerHTML"]

    def test_a_sanitizer_call_as_the_whole_value_is_not_a_finding(self):
        for value in (
            "DOMPurify.sanitize(html)",
            "DOMPurify.sanitize(html, { USE_PROFILES: { html: true } })",
            "DOMPurify.sanitize(html) as string",
            "purify.sanitize(html),",
            "sanitizeHtml(html, { allowedTags: ['b'] })",
            "filterXSS(html)",
            "DOMPurify.sanitize(`<b>${(a)}</b>`)",
        ):
            with self.subTest(value):
                self.assertEqual(self.lines(f"const A = () => <div dangerouslySetInnerHTML={{{{ __html: {value} }}}} />\n"), [])

    def test_multi_line_jsx_and_create_element_form(self):
        multi = "const A = () => (\n  <div\n    dangerouslySetInnerHTML={{\n      __html: DOMPurify.sanitize(html),\n    }}\n  />\n)\n"
        self.assertEqual(self.lines(multi), [])
        create = "h('div', { dangerouslySetInnerHTML: { __html: DOMPurify.sanitize(html) } })\n"
        self.assertEqual(self.lines(create), [])

    def test_raw_or_partly_sanitized_values_are_still_findings(self):
        for value in (
            "html",
            "props.html",
            "DOMPurify.sanitize(html) + html",
            "html + DOMPurify.sanitize(html)",
            "sanitize(html)",
            "cleanup(DOMPurify.sanitize(html))",
            "DOMPurify.sanitize(html) || html",
            "'DOMPurify.sanitize(html)'",
        ):
            with self.subTest(value):
                self.assertEqual(self.lines(f"const A = () => <div dangerouslySetInnerHTML={{{{ __html: {value} }}}} />\n"), [1])

    def test_only_the_raw_use_of_a_file_is_reported(self):
        source = (
            "const A = () => <p dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(a) }} />\n"
            "const B = () => <p dangerouslySetInnerHTML={{ __html: b }} />\n"
            "const C = () => <p dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(c) }} />\n"
        )
        self.assertEqual(self.lines(source), [2])

    def test_a_raw_value_stays_a_blocking_finding(self):
        with TempProject() as project:
            project.write("src/Raw.tsx", "export const R = ({ h }) => <div dangerouslySetInnerHTML={{ __html: h }} />\n")
            code, out = run_main(security_scan, [str(project.root), "--scan-type", "patterns"])
        self.assertEqual(code, 1, out)
        self.assertIn("dangerouslySetInnerHTML", out)


class TestUxAuditFalsePositives(unittest.TestCase):
    def audit(self, content, name="page.html"):
        with TempProject() as project:
            project.write(name, content)
            auditor = ux_audit.UXAuditor()
            auditor.audit_file(str(project.root / name))
        return auditor

    def texts(self, auditor, marker):
        return [text for text in auditor.issues + auditor.warnings if marker in text]

    def test_css_scroll_driven_animation_needs_no_throttling(self):
        css = (
            "@keyframes reveal { from { opacity: 0 } to { opacity: 1 } }\n"
            ".card { animation: reveal linear both; animation-timeline: view(); animation-range: entry 0% cover 30%; }\n"
            ".bar { animation: reveal linear; animation-timeline: scroll(root); }\n"
            ".hero { view-timeline: --hero block; }\n"
            ".strip { scroll-timeline: --strip inline; scroll-timeline-name: --strip; }\n"
            "@media (prefers-reduced-motion: reduce) { .card { animation: none } }\n"
        )
        auditor = self.audit(css, "reveal.css")
        self.assertEqual(self.texts(auditor, "throttling"), [])
        self.assertEqual(auditor.issues, [])
        self.assertTrue(auditor.get_report()["compliant"])

    def test_javascript_scroll_code_still_needs_throttling(self):
        script = "el.addEventListener('scroll', () => { bar.style.width = progress + '%' })\n"
        self.assertEqual(len(self.texts(self.audit(script, "app.tsx"), "throttling")), 1)
        throttled = "el.addEventListener('scroll', () => requestAnimationFrame(() => { bar.style.width = progress + '%' }))\n"
        self.assertEqual(self.texts(self.audit(throttled, "app.tsx"), "throttling"), [])
        # a CSS timeline next to real scroll code does not hide the scroll code
        mixed = ".a { animation-timeline: view(); }\n" + script
        self.assertEqual(len(self.texts(self.audit(mixed, "app.tsx"), "throttling")), 1)

    def test_small_targets_use_the_wcag_2_5_8_minimum(self):
        small = [
            ".btn { height: 20px; }",
            ".icon-button { min-height: 16px }",
            "@media (min-width: 40em) { a.nav-link { height: 18px } }",
            '<button class="h-5 px-2">Go</button>',
            '<a class="h-4" href="/">Go</a>',
            '<button style="height: 22px">Go</button>',
        ]
        for snippet in small:
            with self.subTest(snippet):
                found = self.texts(self.audit(snippet), "Fitts")
                self.assertEqual(len(found), 1, found)
                self.assertIn("24px", found[0])
        fine = [
            ".btn { height: 24px; }",
            ".btn { height: 36px; }",
            ".copy { line-height: 20px; }",
            "button { max-height: 12px }",
            ".divider { height: 12px; }",
            ".rule { height: 1px; }",
            '<button class="h-6 px-2">Go</button>',
            '<button class="h-10 px-2">Go</button>',
            '<svg class="h-4 w-4"></svg>',
            '<img class="h-5" alt="">',
        ]
        for snippet in fine:
            with self.subTest(snippet):
                self.assertEqual(self.texts(self.audit(snippet), "Fitts"), [])

    def test_modern_color_functions_count_as_a_palette(self):
        for tokens in (
            ":root { --color-primary: oklch(0.6 0.15 250); }",
            ":root { --color-primary: #0a7; --color-secondary: color-mix(in oklab, var(--color-primary), white 20%); }",
            ":root { --color-primary: lab(55% 20 -40); }",
            ":root { --color-primary: oklab(0.6 0.1 0.1); }",
            ":root { --color-primary: hsl(200 50% 40%); }",
            ":root { --color-primary: color(display-p3 0.2 0.5 0.9); }",
        ):
            with self.subTest(tokens):
                self.assertEqual(self.texts(self.audit(tokens + "\n.a { color: var(--color-primary) }", "tokens.css"), "Color variables"), [])
        plain = ":root { --color-primary: #0a7; --color-secondary: #135; }\n.a { color: var(--color-primary) }"
        self.assertEqual(len(self.texts(self.audit(plain, "tokens.css"), "Color variables")), 1)

    def test_view_transitions_are_page_transitions(self):
        routed = "import { useRouter } from 'next/router'\nconst r = useRouter()\n"
        for extra in (
            "document.startViewTransition(() => r.push('/x'))",
            "@view-transition { navigation: auto; }",
            "<Link to='/x' viewTransition>x</Link>",
            "<ViewTransition><Page /></ViewTransition>",
            "<ClientRouter />",
            ".hero { view-transition-name: hero }",
        ):
            with self.subTest(extra):
                self.assertEqual(self.texts(self.audit(routed + extra + "\n", "app.tsx"), "page transitions"), [])
        self.assertEqual(len(self.texts(self.audit(routed, "app.tsx"), "page transitions")), 1)
        self.assertEqual(self.texts(self.audit(routed + "<AnimatePresence />\n", "app.tsx"), "page transitions"), [])


class TestSeoEmptyAlt(unittest.TestCase):
    def test_decorative_image_with_empty_alt_passes(self):
        for tag in ('<img src="/d.svg" alt="">', "<img src='/d.svg' alt=''>", '<img src="/d.svg" alt="" />', '<img src="/d.svg" alt={""} />'):
            with self.subTest(tag):
                self.assertEqual(seo.check_content(f"<main><h1>T</h1>{tag}</main>"), [])

    def test_missing_alt_still_fails(self):
        self.assertEqual(seo.check_content('<img src="/a.png">'), ["Image missing alt attribute"])
        self.assertEqual(seo.check_content('<img src="/a.png" alt="">\n<img src="/b.png">'), ["Image missing alt attribute"])
        self.assertEqual(seo.check_content('<img alt="x" src="/a.png">'), [])

    def test_empty_alt_as_the_only_content_of_a_link_fails(self):
        message = "Linked image has empty alt attribute (the link has no text or accessible name)"
        self.assertEqual(seo.check_content('<a href="/"><img src="/logo.png" alt=""></a>'), [message])
        self.assertEqual(seo.check_content('<a href="/">\n  <img src="/logo.png" alt="" />\n</a>'), [message])
        for fine in (
            '<a href="/" aria-label="Home"><img src="/logo.png" alt=""></a>',
            '<a href="/" title="Home"><img src="/logo.png" alt=""></a>',
            '<a href="/"><img src="/logo.png" alt="">Home</a>',
            '<a href="/"><img src="/logo.png" alt="Acme"></a>',
            '<a href="/">Home</a><img src="/d.svg" alt="">',
        ):
            with self.subTest(fine):
                self.assertEqual(seo.check_content(fine), [])


class TestAccessibilityInteractiveRoles(unittest.TestCase):
    ISSUE = "Non-interactive element with onClick lacks role, tabIndex, or keyboard handler"

    def test_interactive_role_with_tabindex_and_key_handler_passes(self):
        for snippet in (
            '<li role="menuitem" tabindex="0" onclick="go()" onkeydown="k(event)">Item</li>',
            "<li role='menuitem' tabindex='0' onclick='go()' onkeyup='k(event)'>Item</li>",
            '<li role="menuitem" tabIndex={0} onClick={go} onKeyDown={k}>Item</li>',
            '<span role="tab" tabindex="-1" onclick="go()" onkeydown="k()">Tab</span>',
            '<div role="checkbox" tabindex="0" onclick="go()" onkeypress="k()">Check</div>',
            '<div role="button" tabindex="0" onclick="go()" onkeydown="k()">Go</div>',
        ):
            with self.subTest(snippet):
                self.assertEqual(a11y.check_content(snippet), [])

    def test_jsx_arrow_functions_do_not_cut_the_tag(self):
        # ``onClick={() => go()}`` holds a ">" : the attributes after it (onKeyDown, tabIndex) were lost.
        for snippet in (
            '<li role="menuitem" tabIndex={0} onClick={() => go()} onKeyDown={(e) => k(e)}>Item</li>',
            '<div onClick={() => go()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && go()}>Go</div>',
            "<li onClick={() => go()} role='menuitem' tabIndex={0} onKeyUp={() => k()}>Item</li>",
        ):
            with self.subTest(snippet):
                self.assertEqual(a11y.check_content(snippet), [])

    def test_click_without_keyboard_support_still_fails(self):
        for snippet in (
            '<li onclick="go()">Plain</li>',
            '<li role="menuitem" onclick="go()">No tabindex, no key handler</li>',
            '<li role="menuitem" tabindex="0" onclick="go()">No key handler</li>',
            '<li role="menuitem" onclick="go()" onkeydown="k()">Not focusable</li>',
            '<li role="presentation" tabindex="0" onclick="go()" onkeydown="k()">Not an interactive role</li>',
            '<li tabindex="0" onclick="go()" onkeydown="k()">No role</li>',
            '<div onClick={() => go()}>x</div>',
            '<li role="menuitem" tabIndex={0} onClick={() => go()}>No key handler</li>',
        ):
            with self.subTest(snippet):
                self.assertEqual(a11y.check_content(snippet), [self.ISSUE])

    def test_menu_with_native_buttons_passes(self):
        menu = '<ul role="menubar"><li role="none"><button role="menuitem" onclick="go()">Item</button></li></ul>'
        self.assertEqual(a11y.check_content(menu), [])
        menu_jsx = '<ul role="menubar"><li role="none"><button role="menuitem" onClick={() => go()}>Item</button></li></ul>'
        self.assertEqual(a11y.check_content(menu_jsx), [])

    def test_role_button_div_keeps_its_own_rule(self):
        message = "role='button' requires tabIndex and a keyboard handler"
        self.assertIn(message, a11y.check_content('<div role="button" onClick={() => go()} tabIndex={0}>x</div>'))
        self.assertNotIn(
            message, a11y.check_content('<div role="button" onClick={() => go()} tabIndex={0} onKeyDown={() => k()}>x</div>')
        )

    def test_exit_codes_through_main(self):
        with TempProject() as project:
            project.write("ok/Menu.tsx", '<li role="menuitem" tabIndex={0} onClick={() => go()} onKeyDown={(e) => k(e)}>x</li>\n')
            code, out = run_main(a11y, [str(project.root)])
        self.assertEqual(code, 0, out)
        with TempProject() as project:
            project.write("bad/menu.html", '<li role="menuitem" onclick="go()">x</li>\n')
            code, out = run_main(a11y, [str(project.root)])
        self.assertEqual(code, 1, out)


class TestReactImgHint(unittest.TestCase):
    def check(self, files, package=NEXT_PACKAGE):
        with TempProject() as project:
            project.write("package.json", package)
            for rel, text in files.items():
                project.write(rel, text)
            checker = react.PerformanceChecker(str(project.root))
            with mock.patch("sys.stdout"):
                checker.check_image_optimization()
        return checker

    PNG = {"src/Logo.tsx": "export function Logo() { return <img src='/hero.png' alt='Hero' /> }\n"}

    def test_png_in_a_next_project_is_only_an_info_hint(self):
        checker = self.check(self.PNG)
        self.assertEqual(checker.warnings, [])
        self.assertEqual([n["issue"] for n in checker.info], ["Using <img> instead of next/image"])
        self.assertEqual(checker.info[0]["type"], "INFO")

    def test_hint_never_blocks_not_even_with_fail_on_warnings(self):
        with TempProject() as project:
            project.write("package.json", NEXT_PACKAGE)
            project.write("src/Logo.tsx", self.PNG["src/Logo.tsx"])
            code, out = run_main(react, [str(project.root), "--fail-on-warnings"])
        self.assertEqual(code, 0, out)
        self.assertIn("[INFO] (1)", out)
        self.assertIn("Warnings: 0", out)

    def test_static_export_or_unoptimized_config_needs_no_hint(self):
        for name, config in (
            ("next.config.js", "module.exports = { images: { unoptimized: true } }\n"),
            ("next.config.mjs", "export default { output: 'export' }\n"),
            ("next.config.ts", 'const c = { output: "export" }\nexport default c\n'),
        ):
            with self.subTest(name):
                checker = self.check({**self.PNG, name: config})
                self.assertEqual((checker.warnings, checker.info), ([], []))

    def test_commented_out_config_does_not_count(self):
        config = "// output: 'export'\n/* images: { unoptimized: true } */\nmodule.exports = {}\n"
        self.assertEqual(len(self.check({**self.PNG, "next.config.js": config}).info), 1)

    def test_svg_data_and_blob_sources_need_no_hint(self):
        for src in ('"/logo.svg"', '"/logo.svg?v=2"', "'https://cdn.test/a.SVG'", "{`/i/${name}.svg`}", '"data:image/png;base64,AAAA"', '"blob:abc"'):
            with self.subTest(src):
                checker = self.check({"src/Logo.tsx": f"export const L = () => <img src={src} alt='' />\n"})
                self.assertEqual((checker.warnings, checker.info), ([], []))

    def test_one_optimizable_image_is_enough_for_the_hint(self):
        files = {"src/Logo.tsx": "export const L = () => <><img src='/a.svg' alt='' /><img src='/b.png' alt='' /></>\n"}
        self.assertEqual(len(self.check(files).info), 1)
        spread = {"src/Logo.tsx": "export const L = (p) => <img {...p} />\n"}
        self.assertEqual(len(self.check(spread).info), 1, "no literal src: cannot tell")

    def test_og_images_and_allowed_lines_need_no_hint(self):
        og = "import { ImageResponse } from 'next/og'\nexport default () => new ImageResponse(<img src='https://x.test/a.png' />)\n"
        self.assertEqual(self.check({"src/og.tsx": og}).info, [])
        allowed = "// eslint-disable-next-line @next/next/no-img-element\nexport const L = () => <img src='/a.png' alt='' />\n"
        self.assertEqual(self.check({"src/a.tsx": allowed}).info, [])

    def test_non_next_projects_and_next_image_users_are_untouched(self):
        self.assertEqual(self.check(self.PNG, '{"dependencies": {"react": "18.3.1", "vite": "5"}}').info, [])
        using = {"src/a.tsx": "import Image from 'next/image'\nexport const L = () => <><Image src='/a.png' alt='' width={1} height={1} /><img src='/b.png' alt='' /></>\n"}
        self.assertEqual(self.check(using).info, [])


if __name__ == "__main__":
    unittest.main()
