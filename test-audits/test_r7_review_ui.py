"""1.5.2 audit, review of the UI audits: correct code that an earlier fix of the round had started to fail.

Each class names the review finding (F1 to F10) it covers. The rule behind them: when the source cannot
establish the defect (attributes from a spread, a binding or the server, a label or a <head> written elsewhere),
the audit does not fail. Every rule is checked in both directions.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

a11y = load_audit("accessibility_checker")
seo = load_audit("seo_checker")
geo = load_audit("geo_checker")
ux = load_audit("ux_audit")
mobile = load_audit("mobile_audit")
playwright = load_audit("playwright_runner")

INPUT = "Native input without id, name, aria-label, or aria-labelledby"
BUTTON = "Native button without accessible text or label"
CLICK = "Non-interactive element with onClick lacks role, tabIndex, or keyboard handler"
LANG = "Missing lang attribute on <html>"
ALT = "Image missing alt attribute"
HEAD_ISSUES = ["Missing <title> tag", "Missing meta description", "Missing Open Graph tags"]


class SourceCase(unittest.TestCase):
    def each(self, sources, check):
        for source in sources:
            with self.subTest(source=source):
                check(source)


class TestF1LabelledInputs(SourceCase):
    """The accessibility and UX audits (and playwright_runner.py) accept the same names for a field."""

    T3_POST = ('<form onSubmit={(e) => { e.preventDefault(); createPost.mutate({ name }); }}>\n  <input\n    type="text"\n'
               '    placeholder="Title"\n    value={name}\n    onChange={(e) => setName(e.target.value)}\n'
               '    className="w-full rounded-full px-4 py-2"\n  />\n  <button type="submit">Submit</button>\n</form>')

    def test_named_or_not_displayed(self):
        def passes(source):
            self.assertNotIn(INPUT, a11y.check_content(source))
            self.assertFalse(ux.needs_form_labels(source))
        self.each([
            self.T3_POST,
            '<input className="field" aria-label="Search" />', '<input className="field" aria-labelledby="t" />',
            '<input className="field" title="Search" />', '<input className="field" placeholder={t("search")} />',
            '<label>Search <input className="field" /></label>',
            '<input type="file" ref={r} className="hidden" onChange={up} />', '<input type="file" class="d-none">',
            '<input type="file" ref={r} style={{ display: "none" }} />', '<input type="file" hidden />',
            '<input className={cn("peer hidden", className)} type="checkbox" />',
            '<input type="checkbox" aria-hidden="true" tabIndex={-1} className="native" />',
            '<input type="file" ref={r} className={styles.file} /><button onClick={() => r.current?.click()}>Upload</button>',
        ], passes)

    def test_without_a_name(self):
        def fails(source):
            self.assertIn(INPUT, a11y.check_content(source))
            self.assertTrue(ux.needs_form_labels(source))
        self.each([
            '<input type="text" className="field" value={q} onChange={(e) => setQ(e.target.value)} />',
            '<input type="checkbox" className="overflow-hidden" />', '<input className="md:hidden" />',
            '<input className="hidden md:block" />', '<input class="d-none d-md-block">',
            '<input type="file" className="file" />', '<input hidden={false} className="field" />',
            '<input type="text" className="field" /><button onClick={() => ref.current.click()}>x</button>',
        ], fails)
        self.assertIn(INPUT, a11y.check_content('<input className="field" placeholder="" />'))

    def test_the_label_of_an_id_may_be_in_another_file(self):
        field = '<Field /><input id="email" type="email" className="field" />'
        self.assertNotIn(INPUT, a11y.check_content(field))
        self.assertFalse(ux.needs_form_labels(field))
        self.assertTrue(ux.needs_form_labels('<html lang="en"><body><input id="email"></body></html>'))
        self.assertTrue(ux.needs_form_labels('<input id="a" /><input className="b" />'))


class TestAttributesPrintedByTheServer(unittest.TestCase):
    """``<?= $attrs ?>`` and Blade's ``{{ $attributes }}`` may carry the alt or the label; a value printed by PHP may not."""

    def issues(self, name, source):
        with TempProject() as project:
            path = project.write(name, source)
            auditor = ux.UXAuditor()
            auditor.audit_file(str(path))
            return a11y.check_accessibility(path) + seo.check_page(path)["issues"] + auditor.issues

    def test_among_the_attributes(self):
        for name, attributes in (("a.php", "<?= $attrs ?>"), ("a.php", 'class="x" <?php echo $attrs; ?>'),
                                 ("a.blade.php", "{{ $attributes->merge(['class' => 'x']) }}"), ("a.blade.php", "{!! $attributes !!}")):
            for tag in ("img", "input"):
                with self.subTest(tag=tag, attributes=attributes):
                    self.assertEqual(self.issues(name, f"<div><{tag} {attributes}></div>"), [])

    def test_inside_a_value(self):
        for name, value in (("a.php", "<?= $x ?>"), ("a.blade.php", "{{ $x }}")):
            with self.subTest(value):
                self.assertEqual(len(self.issues(name, f'<div><img src="{value}"></div>')), 2)
                self.assertEqual(len(self.issues(name, f'<div><input value="{value}"></div>')), 2)
        # a block on one field says nothing about the others
        self.assertTrue(ux.needs_form_labels("<input {...}><input value={...}>"))


# A page for the script of playwright_runner.py: elements with a tag, a text, attributes and what the browser computes.
FAKE_PAGE = """
const elements = JSON.parse(process.argv[1]).map(spec => ({
  tagName: spec.tag.toUpperCase(), type: spec.type || '', id: (spec.attrs || {}).id || '', innerText: spec.text || '',
  labels: (spec.labels || []).map(text => ({ innerText: text, getAttribute: () => null, querySelectorAll: () => [], closest: () => null })),
  getAttribute(name) { const v = (spec.attrs || {})[name]; return v === undefined ? null : v; },
  closest(selector) { return (spec.inside || []).includes(selector) ? {} : null; },
  querySelectorAll() { return []; },
  ...(spec.old ? {} : { checkVisibility: () => spec.shown !== false }),
}));
const one = (el, part) => {
  const [, tag, not, name] = part.trim().match(/^(\\w+)(?:(:not\\()?\\[([\\w-]+)[^\\]]*\\]\\)?)?$/);
  if (el.tagName !== tag.toUpperCase()) return false;
  if (!name) return true;
  if (name === 'type') return el.type !== 'hidden';
  return not ? el.getAttribute(name) === null : el.getAttribute(name) !== null;
};
globalThis.CSS = { escape: String };
globalThis.document = {
  querySelectorAll: selector => elements.filter(el => selector.split(',').some(part => one(el, part))),
  querySelector: () => null, getElementById: () => null,
};
console.log(JSON.stringify((%s)()));
"""


class TestPlaywrightAgrees(unittest.TestCase):
    """The page script, run by Node.js on a stub of the page (no browser): what is not displayed needs no name."""

    NODE = shutil.which("node")

    def run_page(self, *elements):
        def evaluate(script):
            done = subprocess.run([self.NODE, "-e", FAKE_PAGE % script, json.dumps(elements)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)

        page = mock.MagicMock(url="http://localhost:9/")
        page.goto.return_value = mock.Mock(status=200, headers={"content-type": "text/html"})
        page.title.return_value = "Home"
        page.evaluate.side_effect = evaluate
        browser = mock.MagicMock()
        browser.new_context.return_value.new_page.return_value = page
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser):
            result = playwright.run_test("http://localhost:9/", False, True, 30000)
        found = result["accessibility"]
        return result["status"], [found[key] for key in ("inputs_without_label", "buttons_without_name", "links_without_name")]

    @unittest.skipUnless(NODE, "Node.js is not on PATH")
    def test_an_empty_label_gives_no_name(self):
        """RF-27: ``<label><input type="checkbox"></label>`` has no name."""
        for labels, count in (([""], 1), (["", "Name"], 0), (["Name"], 0)):
            field = {"tag": "input", "type": "checkbox", "inside": ["label"], "labels": labels}
            with self.subTest(labels):
                self.assertEqual(self.run_page(field)[1], [count, 0, 0])

    @unittest.skipUnless(NODE, "Node.js is not on PATH")
    def test_names_and_visibility(self):
        upload = {"tag": "button", "text": "Upload"}
        ok = [
            (upload, {"tag": "input", "type": "file", "shown": False}), ({"tag": "button", "shown": False},),
            ({"tag": "a", "attrs": {"href": "/"}, "shown": False},),
            ({"tag": "input", "type": "checkbox", "inside": ['[aria-hidden="true"]']},),
            ({"tag": "input", "type": "text", "attrs": {"placeholder": "Title"}},), ({"tag": "input", "type": "text", "inside": ["label"], "labels": ["Name"]},),
            ({"tag": "input", "type": "hidden"},), ({"tag": "button", "labels": ["Dark mode"]},),
        ]
        for elements in ok:
            with self.subTest(elements):
                self.assertEqual(self.run_page(*elements), ("success", [0, 0, 0]))
        for elements, counts in (
                ((upload, {"tag": "input", "type": "file"}), [1, 0, 0]), (({"tag": "button"},), [0, 1, 0]),
                (({"tag": "button", "labels": [""]},), [0, 1, 0]), (({"tag": "a", "attrs": {"href": "/"}},), [0, 0, 1]),
                (({"tag": "textarea"}, {"tag": "select", "shown": False}), [1, 0, 0]),
                (({"tag": "input", "type": "text", "old": True},), [1, 0, 0])):  # a browser without checkVisibility
            with self.subTest(elements):
                self.assertEqual(self.run_page(*elements), ("failed", counts))


class TestF2ExpressionsAreUnits(SourceCase):
    VALUES = (
        's.replace(/"/g, "")', "s.replace(/'/g, '')", "s.replace(/['\"]/g, \"\")", "s.replace(/[/}]/g, '')",
        "e => set(e.target.value.replace(/\"/g, ''))", "(e) => { if (/[{]/.test(e)) { go({ a: { b: 1 } }) } }",
        "`${a ? `<b>\"}` : '}'}\"`", '() => { return /"/.test(s) }', "a / b > c ? 'x>' : \"'\"",
        "<i>it's</i>", "<b>Don't, it's</b>", "<i a={x} />", '{ "a>": 1 }',
    )

    def test_attributes_after_an_expression_are_read(self):
        for value in self.VALUES:
            with self.subTest(value):
                image = f"<img src={{{value}}} alt=\"Photo\" />\n<p>it's \"x\" it's</p>\n"
                self.assertEqual(seo.check_content(image), [])
                self.assertFalse(ux.has_img_without_alt(image))
                field = f'<input value={{{value}}} id="name" />\n<p>don\'t</p>'
                self.assertNotIn(INPUT, a11y.check_content(field))
                self.assertEqual(a11y.tag_attributes(f' a={{{value}}} alt="x">'), {"a": f"{{{value}}}", "alt": '"x"'})

    def test_a_missing_attribute_is_still_found(self):
        for value in self.VALUES:
            with self.subTest(value):
                self.assertEqual(seo.check_content(f'<img src={{{value}}} data-x="y" /><p alt="z">it\'s</p>'), [ALT])
                self.assertIn(INPUT, a11y.check_content(f'<input value={{{value}}} />\n<p id="x">don\'t</p>'))

    def test_an_expression_that_never_balances_hides_nothing(self):
        source = '<img src={(a} alt="Photo" title={ />'
        self.assertIn(a11y.SPREAD, a11y.tag_attributes(source[4:]))
        self.assertEqual(seo.check_content(source), [])

    def test_a_slash_that_is_no_regex(self):
        for text, end in (("{a / b} / {c}", 7), ("{<a href='/x' />}", 17), ("{x ? <br/> : <br />}", 20), ("{f(/}/)}", 8),
                          ("{(/", -1), ("{`${`}`}`}", 10), ("{return'}'}", 11)):
            with self.subTest(text):
                self.assertEqual(a11y._balanced_tag_end(text, 0, "}"), end)


class TestF3EffectReturnType(unittest.TestCase):
    RN = "import { AppState } from 'react-native';\n"

    def leaks(self, code):
        with TempProject() as project:
            auditor = mobile.MobileAuditor()
            auditor.audit_file(str(project.write("a.tsx", self.RN + code)))
        return len([issue for issue in auditor.issues if "[Memory Leak]" in issue])

    def test_typed_effects(self):
        body = "const s = AppState.addEventListener('change', (x) => { if (x) go(); });"
        for types in ("(): (() => void) =>", "(): void | (() => void) =>", "(): () => void =>", "(): undefined | (() => void) =>",
                      "(): ReturnType<EffectCallback> =>", "function (): () => void", "(): Cleanup<{ a: () => void }> =>"):
            with self.subTest(types):
                self.assertEqual(self.leaks(f"useEffect({types} {{ {body} return () => s.remove(); }}, []);"), 0)
                self.assertEqual(self.leaks(f"useEffect({types} {{ {body} }}, []);"), 1)
        self.assertEqual(self.leaks("useEffect((): (() => void) => store.subscribe(cb), []);"), 0)
        self.assertEqual(self.leaks("useEffect((): void => { store.subscribe(cb); }, []);"), 1)
        self.assertEqual(self.leaks("useEffect((): any => AppState.addEventListener('change', cb), []);"), 1)

    def test_brackets_in_a_regex_or_a_template_are_not_code(self):
        for call in ("a.subscribe((t) => t.replace(/}/g, ''))", r"a.subscribe((t) => /\)/.test(t))",
                     "a.subscribe((t) => t.replace(/['\"]/g, ''))", "a.subscribe(`x/${b ? `}` : '{'}`, h)",
                     r"a.subscribe((t) => t.split(/https?:\/\//)[1])"):
            with self.subTest(call):
                self.assertEqual(self.leaks(f"useEffect(() => {{ const s = {call}; return () => s(); }}, []);"), 0)
                self.assertEqual(self.leaks(f"useEffect(() => {{ const s = {call}; }}, []);"), 1)
        self.assertIn("a / b; c / d", mobile.mask_source("a / b; c / d"))


class TestF4ButtonNamesFromElsewhere(SourceCase):
    SVG = '<svg viewBox="0 0 1 1"><path d="M0"/></svg>'

    def view(self, name, source):
        with TempProject() as project:
            return a11y.check_accessibility(project.write(name, source))

    def test_attributes_of_the_server(self):
        for name, attributes in (
                ("icon-button.blade.php", "{{ $attributes->merge(['type' => 'button', 'class' => 'icon-btn']) }}"),
                ("a.blade.php", "type=\"button\" {!! $attributes !!}"), ("a.php", 'type="button" <?= $attrs ?>'),
                ("a.php", "<?php echo $attrs; ?>"), ("a.html", "{{ attrs }}"), ("a.html", "{% html_attrs attrs %}")):
            with self.subTest(attributes):
                self.assertEqual(self.view(name, f"<div><button {attributes}>{self.SVG}</button></div>"), [])
        for attributes in ('type="button" class="{{ $class }}"', 'type="button" onclick="<?= $go ?>"'):
            with self.subTest(attributes):
                self.assertEqual(self.view("a.blade.php", f"<button {attributes}>{self.SVG}</button>"), [BUTTON])

    def test_spreads_labels_and_tooltips(self):
        self.each([
            f"<button {{...props}}>{self.SVG}</button>", f'<button v-bind="$attrs">{self.SVG}</button>',
            f'<button x-bind="trigger">{self.SVG}</button>', '<button x-text="label"></button>',
            f'<label>Dark mode<button type="button" role="switch">{self.SVG}</button></label>',
            f'<label htmlFor="d">Dark mode</label><button id="d" role="switch">{self.SVG}</button>',
            f'<button id={{id}}>{self.SVG}</button><Label htmlFor={{id}}>Dark mode</Label>',
            f'<Tooltip title="Delete">\n  <button onClick={{go}}>{self.SVG}</button>\n</Tooltip>',
            f'<button type="submit" className="hidden">{self.SVG}</button>',
        ], lambda source: self.assertNotIn(BUTTON, a11y.check_content(source)))

    def test_buttons_without_a_name(self):
        self.each([
            f"<button>{self.SVG}</button>", f'<button id="d">{self.SVG}</button><label htmlFor="e">E</label>',
            f"<label>Dark mode</label><button>{self.SVG}</button>", f'<button id="d">{self.SVG}</button>',
            f'<Card title="Settings"><button>{self.SVG}</button></Card>', f'<button v-bind:class="c">{self.SVG}</button>',
            f'<button className="hidden md:flex">{self.SVG}</button>', f'<button class="md:hidden">{self.SVG}</button>',
        ], lambda source: self.assertIn(BUTTON, a11y.check_content(source)))

    def test_other_rules_with_attributes_from_elsewhere(self):
        for name, source in (("header.php", "<html <?php language_attributes(); ?>><body></body></html>"),
                             ("html.jsx", "<html {...props.htmlAttributes}><body /></html>")):
            self.assertNotIn(LANG, self.view(name, source))
        self.assertIn(LANG, self.view("a.php", '<html class="<?= $c ?>"><body></body></html>'))
        self.assertNotIn(CLICK, a11y.check_content("<li {...getItemProps({ item })} onClick={go}>x</li>"))
        self.assertIn(CLICK, a11y.check_content("<li onClick={() => set({ ...item })}>x</li>"))


class TestF5InjectedHead(SourceCase):
    PAGE = '<html lang="en"><head><meta charset="utf-8" />{}</head><body><main>{{children}}</main></body></html>'

    def issues(self, name, source):
        with TempProject() as project:
            return seo.check_page(project.write(name, source), project.root)["issues"]

    def test_the_marker_of_each_framework(self):
        for name, marker in (
                ("src/app.html", "%sveltekit.head%"), ("app/root.tsx", "<Meta nonce={nonce} /><Links />"),
                ("app/routes/__root.tsx", "<HeadContent />"), ("src/html.jsx", "{props.headComponents}"),
                ("src/entry-server.tsx", "{assets}"), ("index.html", "<title>App</title><!--app-head-->"),
                ("header.php", "<?php wp_head(); // plugins ?>"), ("header.php", "<?php get_template_part('partials/head'); ?>"),
                ("layout.php", "<?= $this->renderSection('meta') ?>"), ("layout.php", "<?php include 'head.php' ?>"),
                ("app.blade.php", "@vite('resources/js/app.js') @inertiaHead"), ("app.blade.php", "<x-inertia::head />"),
                ("app.blade.php", "<title>@yield('title')</title> @yield('meta')"), ("app.blade.php", "@include('partials.head')"),
                ("app.html", '{{ vite("resources/js/app.tsx") }} {{ inertia_head }}'), ("app.html", "{{.Head}}"),
                ("base.html", "<title>x</title>{% block head %}{% endblock %}"), ("app/page.tsx", "<DefaultSeo {...seo} />"),
                ("pages/index.tsx", "{ready && <SEO title={title} />}"), ("pages/index.tsx", "{children}")):
            with self.subTest(marker):
                self.assertEqual(self.issues(name, self.PAGE.replace("{}", marker)), [])

    def test_a_head_without_an_injection_point_is_judged(self):
        for name, extra in (
                ("index.html", ""), ("index.html", "<!-- head --><!-- Meta tags -->"), ("index.html", "%PUBLIC_URL%"),
                ("index.html", '<script>const head = {title: "children"}</script>'), ("index.html", "<style>@media print{head{a:b}}</style>"),
                ("app/root.tsx", "<Links /><Scripts />"), ("app/root.tsx", "<MetaPixel id={id} />"),
                ("app/root.tsx", "{import.meta.env.DEV && <Dev />}{dev}"), ("app/root.tsx", '<link href={head} rel="icon" />'),
                ("app/root.tsx", "{/* <Meta /> */}"), ("a.php", "<?php // wp_head(); ?>"), ("a.php", "<!-- <?php wp_head(); ?> -->"),
                ("a.php", "<?php $title = 'x'; ?><?php if ($head): ?><link><?php endif; ?>"), ("a.php", "<?php the_styles(); ?>"),
                ("a.blade.php", "@vite('resources/js/app.js') @stack('scripts') {{-- @inertiaHead --}}"),
                ("a.blade.php", "@if ($title) <link> @endif")):
            with self.subTest(extra):
                self.assertEqual(self.issues(name, self.PAGE.replace("{}", extra)), HEAD_ISSUES)
        # A marker in the body writes nothing to the <head>.
        page = '<html><head><link rel="icon" /></head><body><Meta />{head}</body></html>'
        self.assertEqual(self.issues("app/root.tsx", page), HEAD_ISSUES)
        self.assertEqual(self.issues("app/root.tsx", "<head /><Meta />"), HEAD_ISSUES)

    def test_the_other_checks_still_run(self):
        source = self.PAGE.replace("{}", "<?php wp_head(); ?>").replace("<main>", '<main><img src="a.png">')
        self.assertEqual(self.issues("header.php", source), [ALT])


class TestF6DesignNegation(unittest.TestCase):
    def verdict(self, design):
        with TempProject() as project:
            project.write("a.css", ".btn { background: #7c3aed; }\n")
            project.write("DESIGN.md", design)
            code, out = run_main(ux, [str(project.root), "--json"])
        return code, len(json.loads(out)["issues"])

    def test_declared(self):
        for design in (
                "- **Primária:** use no botão principal e no link: `#7c3aed`", "| Primária | usada no CTA | `#7C3AED` |",
                "Primario, en el botón y no en fondos: #7c3aed", "Cor da marca, sem gradiente: `#7c3aed`",
                "Primary, no gradients: `#7c3aed`", "Avoid gradients; primary: #7c3aed", '---\ncolors:\n  primary: "#7c3aed"\n---',
                "## Don'ts\n- Neon\n## Colors\n- Primary `#7c3aed`", "## Do's and Don'ts\n- Do: `#7c3aed` for links"):
            with self.subTest(design):
                self.assertEqual(self.verdict(design), (0, 0))

    def test_forbidden(self):
        for design in (
                "Don't use purple (#7c3aed)", "Do not use `#7c3aed`", "| Avoid | #7c3aed |", "No purple (#7c3aed)", "not #7c3aed",
                "Não use roxo: #7c3aed", "Evite #7c3aed", "Sem roxo (`#7c3aed`)", "No usar morado #7c3aed", "**Don't:** use `#7c3aed`",
                "## Don'ts\n\n- Purple gradients (`#7c3aed`)", "## Não faça\n### Cores\n- Roxo `#7c3aed`",
                "**Avoid:**\n- Purple `#7c3aed`", "# Design\n## Anti-patterns\n- `#7c3aed`\n"):
            with self.subTest(design):
                self.assertEqual(self.verdict(design), (1, 1))


class TestF7Bindings(SourceCase):
    def test_vue_and_svelte_forms(self):
        self.each(["<img {src} {alt}>", "<img :src :alt>", '<img v-bind="attrs">', '<img src="x" alt>', "<img v-bind:alt />",
                   "<img {{ $attributes->merge(['class' => 'a']) }}>"],
                  lambda source: self.assertFalse(ux.has_img_without_alt(source)))
        self.each(["<input {id} {placeholder} bind:value>", '<input v-bind="$attrs" :value="modelValue">', "<input :placeholder>"],
                  lambda source: self.assertFalse(ux.needs_form_labels(source)))

    def test_what_is_missing_is_still_found(self):
        self.each(["<img {src}>", "<img :src>", '<img v-bind:src="x">', '<img :class="{ alt }">'],
                  lambda source: self.assertTrue(ux.has_img_without_alt(source)))
        self.each(["<input bind:value>", '<input v-model="x" :disabled>'],
                  lambda source: self.assertTrue(ux.needs_form_labels(source)))


class TestF8HeadingsOfOtherModules(unittest.TestCase):
    def issues(self, page, **modules):
        with TempProject() as project:
            for name, content in modules.items():
                project.write(f"components/{name}.tsx", content)
            path = project.write("app/about/page.tsx", page)
            return " ".join(geo.check_page(path, project.root)["issues"])

    def test_the_heading_of_the_page_wins(self):
        page = ('import {{ Empty }} from "{}";\nexport default () => <main><h1>T</h1><h2>a</h2><h2>b</h2>'
                "{{x ? <p/> : <Empty/>}}</main>;\n")
        for path in ("@/components/Empty", "../../components/Empty"):
            with self.subTest(path):
                self.assertEqual(self.issues(page.format(path), Empty="export const Empty = () => <h1>Nothing here</h1>;"), "")

    def test_two_headings_are_still_reported(self):
        self.assertIn("Multiple H1", self.issues("export default () => <><h1>a</h1><h1>b</h1><h2>c</h2></>;"))
        page = 'import A from "@/components/A";\nimport B from "@/components/B";\nexport default () => <><A /><B /></>;\n'
        self.assertIn("Multiple H1", self.issues(page, A="export default () => <h1>a</h1>;", B="export default () => <h1>b</h1>;"))
        self.assertIn("No H1", self.issues(page, A="export default () => <p>a</p>;", B="export default () => <p>b</p>;"))


class TestF9OtherTokens(unittest.TestCase):
    def insecure(self, code):
        with TempProject() as project:
            auditor = mobile.MobileAuditor()
            auditor.audit_file(str(project.write("a.ts", "import { View } from 'react-native';\n" + code)))
        return any("[Security]" in issue for issue in auditor.issues)

    def test_values_that_are_no_credential(self):
        for code in ("AsyncStorage.setItem('theme', JSON.stringify(tokens.dark));", "AsyncStorage.setItem('expoPushToken', t);",
                     "AsyncStorage.setItem('theme', JSON.stringify(tokens));", "const KEY = 'fcm_token';\nAsyncStorage.setItem(KEY, t);",
                     "AsyncStorage.setItem('EXPO_PUSH_TOKEN', pushToken);",
                     "create(persist((set) => ({ pushToken: null }), { storage: createJSONStorage(() => AsyncStorage) }));"):
            with self.subTest(code):
                self.assertFalse(self.insecure(code))

    def test_credentials(self):
        for code in ("AsyncStorage.setItem('tokens', JSON.stringify(tokens));", "AsyncStorage.setItem('auth', JSON.stringify(tokens));",
                     "AsyncStorage.setItem('user', JSON.stringify({ accessToken }));", "AsyncStorage.setItem('token_v2', t);",
                     "AsyncStorage.multiSet([['pushToken', p], ['refreshToken', r]]);", "AsyncStorage.setItem('theme', token);"):
            with self.subTest(code):
                self.assertTrue(self.insecure(code))


class TestF10LinearTime(unittest.TestCase):
    def test_tags_that_end_far_away(self):
        for unit, end in (("<button ", ">"), ("<a b={(/[", ""), ("<Pressable style={s.a} ", ">"), ("AsyncStorage.setItem(a, ", ")"),
                          ("<head>{", ""), ("<div a={`${", ""), ("<img a={/", "")):
            source = "import 'react-native';" + unit * (100_000 // len(unit)) + end
            with self.subTest(unit), TempProject() as project:
                path = project.write("a.tsx", source)
                started = time.monotonic()
                a11y.check_accessibility(path)
                seo.check_page(path, project.root)
                ux.UXAuditor().audit_file(str(path))
                mobile.MobileAuditor().audit_file(str(path))
                self.assertLess(time.monotonic() - started, 30)


if __name__ == "__main__":
    unittest.main()
