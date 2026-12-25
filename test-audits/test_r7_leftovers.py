"""1.5.2 audit, slice leftovers: attribute names in the UI audits, and the two ``Animated`` of React Native.

LEFT-06: ``data-testid="x"`` is not ``id``, and nothing inside a value is an attribute. LEFT-07: Reanimated's
``Animated.View`` has no ``useNativeDriver``. Every rule is checked in both directions.
"""
from __future__ import annotations

import time
import unittest

from audit_helpers import TempProject, load_audit

a11y = load_audit("accessibility_checker")
seo = load_audit("seo_checker")
geo = load_audit("geo_checker")
ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")

INPUT = "Native input without id, name, aria-label, or aria-labelledby"
BUTTON = "Native button without accessible text or label"
CLICK = "Non-interactive element with onClick lacks role, tabIndex, or keyboard handler"
ROLE_BUTTON = "role='button' requires tabIndex and a keyboard handler"
AUTOPLAY = "Autoplay media should be muted"
SKIP = "Document body is missing a skip-to-main-content link"
ALT = "Image missing alt attribute"


class IssueCase(unittest.TestCase):
    def assert_issue(self, module, issue, sources):
        for source in sources:
            with self.subTest(source=source):
                self.assertIn(issue, module.check_content(source))

    def assert_no_issue(self, module, issue, sources):
        for source in sources:
            with self.subTest(source=source):
                self.assertNotIn(issue, module.check_content(source))


class TestTagAttributes(unittest.TestCase):
    def test_names_and_values(self):
        cases = {
            ' type="text"id="x">': {"type": '"text"', "id": '"x"'},
            " data-id=1 htmlFor='y' disabled/>": {"data-id": "1", "htmlfor": "'y'", "disabled": ""},
            ' id = "x">': {"id": '"x"'},
            ' onChange={(e) => { form.id = "}" }} value={`${a}`}>': {
                "onchange": '{(e) => { form.id = "}" }}', "value": "{`${a}`}"},
            ' href=/a/id=5 name=b>': {"href": "/a/id=5", "name": "b"},
            ' :id="a" v-bind:alt="b" [title]="c" [attr.role]="d" th:lang="e">': {
                "id": '"a"', "alt": '"b"', "title": '"c"', "role": '"d"', "lang": '"e"'},
            " {...rest} a={...x}>": {a11y.SPREAD: "{...rest}", "a": "{...x}"},
            " {...}for='x'>": {a11y.SERVER_ATTRIBUTES: "{...}", "for": "'x'"},
            ' broken="x': {"broken": '"x'},
            " broken={x": {"broken": "{x"},
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(a11y.tag_attributes(text), expected)

    def test_linear_time(self):
        for unit in ("a ", 'a="b" ', "a={", "{", '"', "{...", "a" + " " * 50, '\\"'):
            text = "<input " + unit * (150_000 // len(unit)) + ">"
            started = time.monotonic()
            a11y.check_content(text)
            self.assertLess(time.monotonic() - started, 15, unit)
        text = "<label>" + '<input data-id="x">' * 8_000
        started = time.monotonic()
        a11y.check_content(text)
        self.assertLess(time.monotonic() - started, 15, "labels")


class TestLeft06Accessibility(IssueCase):
    def test_unlabelled_inputs(self):
        self.assert_issue(a11y, INPUT, [
            '<input type="text" data-testid="x">',
            '<input data-id="x" data-name="y" data-title="z">',
            '<input value={v} onChange={(e) => set({...form, a: e.target.value})} />',
            '<input value={v} onChange={() => { form.id = 1; form.name="a" }} />',
            '<input pattern="id=\\d+">',
            '<input data-type="hidden">',
            '<input type="button" data-value="x">',
            '<label>Name</label><input data-testid="x">',
            '<Label htmlFor="a" /><input data-testid="x" />',
        ])

    def test_labelled_or_unknown_inputs(self):
        self.assert_no_issue(a11y, INPUT, [
            '<input id="x">', "<input id=x>", '<input\n  id="x">', '<input type="text"id="x">', '<input ID = "x">',
            '<input name="q">', '<input aria-label="Search">', '<input aria-labelledby="t">', '<input title="Search">',
            '<input :id="x">', '<input v-bind:id="x">', '<input [id]="x">', '<input th:id="x">',
            "<input {...props} />", "<input value={v} {...register('a')} />", "<input {...}>",
            '<input data-testid="x" id="y">',
            '<input type="hidden" data-id="x">', '<input type={"hidden"} />', "<input type=hidden>",
            '<input type="button" value="Go">', '<input type="image" alt="Go">', "<input type='submit'>",
        ])

    def test_an_input_inside_a_label_is_labelled(self):
        self.assert_no_issue(a11y, INPUT, [
            '<label>Name <input data-testid="x"></label>',
            '<label className="a"><span>Name</span><input value={v} onChange={() => set({...f})} /></label>',
            '<Label>Name <input data-testid="x" /></Label>',
        ])

    def test_role_and_click(self):
        self.assert_no_issue(a11y, ROLE_BUTTON, ['<div data-role="button">x</div>'])
        self.assert_issue(a11y, ROLE_BUTTON, [
            '<div role="button">x</div>', '<div role="button" data-tabindex="0" onKeyDown={k}>x</div>'])
        self.assert_no_issue(a11y, CLICK, [
            '<div data-onclick="x">x</div>',
            '<div role="button" tabIndex={0} onClick={go} onKeyDown={k}>x</div>',
            "<div role=button tabindex=0 onclick='go()' onkeydown = 'k()'>x</div>"])
        self.assert_issue(a11y, CLICK, [
            '<div onClick={go}>x</div>',
            '<div data-role="button" tabIndex={0} onClick={go} onKeyDown={k}>x</div>'])

    def test_other_attributes(self):
        lang = "Missing lang attribute on <html>"
        self.assert_issue(a11y, lang, ['<html data-lang="en">'])
        self.assert_no_issue(a11y, lang, ['<html class="a" lang="en">', "<html lang={locale}>"])
        self.assert_no_issue(a11y, "Avoid positive tabIndex values", ['<a data-tabindex="2">x</a>'])
        self.assert_issue(a11y, "Avoid positive tabIndex values", ['<a tabindex="2">x</a>', "<Tab tabIndex={2} />"])
        self.assert_no_issue(a11y, AUTOPLAY, ['<video src="/autoplay/a.mp4">', "<video autoplay muted>",
                                              "<video autoPlay={false} />", "<video autoPlay muted={quiet} />"])
        self.assert_issue(a11y, AUTOPLAY, ['<video autoplay src="/muted.mp4">', "<video autoPlay muted={false} />"])

    def test_skip_link(self):
        page = '<html lang="en"><body>{}<main id="main"></main></body></html>'
        self.assert_no_issue(a11y, SKIP, [
            page.format('<div data-role="navigation"></div>'),
            page.format('<a href="#main">Skip</a><nav></nav>')])
        self.assert_issue(a11y, SKIP, [page.format('<nav><button data-href="#main">x</button></nav>')])

    def test_buttons(self):
        self.assert_issue(a11y, BUTTON, [
            '<button data-aria-label="x"><svg/></button>',
            "<button onClick={() => { el.title = 'x' }}><svg/></button>",
            "<button onClick={() => set({...state, open: !hidden})}><svg/></button>",
            '<button><img src="/i?alt=media"></button>'])
        self.assert_no_issue(a11y, BUTTON, [
            '<button aria-label="Close"><svg/></button>', '<button title="Close"><svg/></button>',
            "<button {...props}><svg/></button>", "<button hidden><svg/></button>",
            '<button><img src="/i" alt="Close"></button>'])


class TestLeft06OtherAudits(IssueCase):
    def test_seo_alt(self):
        self.assert_issue(seo, ALT, [
            '<img data-alt="x" src="a.png">',
            '<img src="https://host.example/o/a.png?alt=media&token=1">',
            "<img src={a} onLoad={() => set({...state, ready: true})} />"])
        self.assert_no_issue(seo, ALT, [
            '<img src="a.png" alt="A">', '<img src="a.png"alt="">', "<img {...props} />", '<img :alt="text">',
            '<img data-alt="x" alt="A">', "<img {...}>"])

    def test_seo_linked_image(self):
        issue = "Linked image has empty alt attribute (the link has no text or accessible name)"
        self.assert_issue(seo, issue, ['<a href="/" data-title="x"><img src="a.png" alt=""></a>'])
        self.assert_no_issue(seo, issue, [
            '<a href="/"><img data-alt="" src="a.png" alt="Home"></a>',
            '<a href="/" title="Home"><img src="a.png" alt=""></a>',
            '<a href="/" aria-label="Home"><img src="a.png" alt=""></a>'])

    def test_seo_description(self):
        issue = "Missing meta description"
        self.assert_issue(seo, issue, ['<head><title>T</title><div data-name="description"></div></head>'])
        self.assert_no_issue(seo, issue, ['<head><title>T</title><meta name="description" content="x"></head>'])

    def test_ux_labels_and_alt(self):
        for source in ('<input type="text" data-title="x">', '<input data-type="hidden">',
                       "<input value={v} onChange={() => set({...form, a: 1})} />"):
            self.assertTrue(ux.needs_form_labels(source), source)
        for source in ('<input type="hidden">', "<input type={'submit'} />", '<input placeholder="Name">',
                       '<input title="Name">', "<input {...props} />", '<label for="a">A</label><input id="a">',
                       '<input :placeholder="t">', "<input {...}>"):
            self.assertFalse(ux.needs_form_labels(source), source)
        self.assertTrue(ux.has_img_without_alt('<img data-alt="x" src="/i?alt=media">'))
        for source in ('<img alt="">', '<img :alt="t">', "<img {...props} />"):
            self.assertFalse(ux.has_img_without_alt(source), source)

    def test_geo_date(self):
        def dated(markup):
            with TempProject() as project:
                page = project.write("blog/a.html", f"<h1>T</h1><h2>a</h2><h2>b</h2>{markup}")
                return "Publication date found" in geo.check_page(page, project.root)["passed"]
        self.assertFalse(dated('<div data-datetime="x">y</div>'))
        for markup in ('<time datetime="2026-01-01">y</time>', "<time dateTime={d}>y</time>", '{"datePublished": "x"}'):
            self.assertTrue(dated(markup), markup)


class TestLeft07Animated(unittest.TestCase):
    MISSING = "Animated component without useNativeDriver"
    REANIMATED = "import Animated, {\n  useSharedValue,\n} from 'react-native-reanimated';\n"

    def warned(self, content, marker=MISSING):
        with TempProject() as project:
            auditor = mobile.MobileAuditor()
            auditor.audit_file(str(project.write("a.tsx", content)))
        return any(marker in warning for warning in auditor.warnings)

    def test_reanimated_has_no_such_option(self):
        view = "const A = () => <Animated.View style={s} />;\n"
        for source in (
                self.REANIMATED + view,
                "import { View } from 'react-native'\n" + self.REANIMATED + view,
                'import * as Animated from "react-native-reanimated";\n' + view,
                "const Animated = require('react-native-reanimated').default;\n" + view,
                self.REANIMATED + "// import { Animated } from 'react-native'; Animated.timing(v)\n" + view):
            self.assertFalse(self.warned(source), source)

    def test_the_api_of_react_native_still_needs_it(self):
        timing = "Animated.timing(v, { toValue: 1 }).start();\n"
        for source in (
                "import { Animated } from 'react-native';\n" + timing,
                "import { View } from 'react-native';\nimport { useSharedValue } from 'react-native-reanimated';\n" + timing,
                "import Reanimated from 'react-native-reanimated';\nimport { Animated } from 'react-native';\n" + timing,
                self.REANIMATED + "import { Animated as RNAnimated } from 'react-native';\nRN" + timing,
                self.REANIMATED + "const { Animated: RNAnimated } = require('react-native');\nRN" + timing):
            self.assertTrue(self.warned(source), source)

    def test_native_driver_turned_on_or_off(self):
        source = "import { Animated } from 'react-native';\nAnimated.timing(v, { toValue: 1, useNativeDriver: %s });\n"
        self.assertFalse(self.warned(source % "true"))
        self.assertTrue(self.warned(source % "false", "Animation with useNativeDriver: false"))


if __name__ == "__main__":
    unittest.main()
