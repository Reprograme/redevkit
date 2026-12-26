"""R13: the interface audits, findings UI-01 to UI-16 of the audit of 2.1.0.

Each rule is checked in both directions: the case that was missed (or wrongly failed), and the nearest one that must
keep its verdict.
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

HEAD = '<head><title>A page</title><meta name="description" content="d"><meta property="og:title" content="t"></head>'
PAGE = f'<!DOCTYPE html><html lang="en">{HEAD}<body>{{}}</body></html>'
TSX = "export default function P() {{ return <main>{}</main>; }}\n"


def run(module, files, *argv):
    with TempProject() as project:
        for name, content in files.items():
            if isinstance(content, bytes):
                path = project.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            else:
                project.write(name, content if isinstance(content, str) else json.dumps(content))
        return run_main(module, [str(project.root), *argv])


class Both(unittest.TestCase):
    def fails(self, module, files, text="", *argv):
        code, out = run(module, files, *argv)
        self.assertEqual(code, 1, (files, out))
        self.assertIn(text, out)
        return out

    def passes(self, module, files, *argv):
        code, out = run(module, files, *argv)
        self.assertEqual(code, 0, (files, out))
        return out

    def skips(self, module, files, text="", *argv):
        code, out = run(module, files, *argv)
        self.assertEqual(code, 3, (files, out))
        self.assertIn(text, out)
        return out


class Ui01Subheadings(Both):
    BYLINE = '<p>By the author</p><time dateTime="2026-01-02">2 Jan</time>'

    def test_only_an_article_needs_subheadings(self):
        for name in ("app/login/page.tsx", "app/contato/page.tsx", "pages/privacy.tsx", "app/blog/page.tsx"):
            self.passes(geo, {name: TSX.format("<h1>Entrar</h1><form />")})
        self.passes(geo, {"contact.html": PAGE.format("<h1>Contact</h1><p>a@b.test</p>")})
        for name in ("app/blog/first/page.tsx", "pages/posts/first.tsx"):
            self.fails(geo, {name: TSX.format("<h1>A post</h1><p>Text</p>" + self.BYLINE)}, "two H2")
            self.passes(geo, {name: TSX.format("<h1>A post</h1><h2>a</h2><h2>b</h2>" + self.BYLINE)})
        self.fails(geo, {"blog/first.html": PAGE.format("<h1>A post</h1><p>Text</p>" + self.BYLINE)}, "two H2")

    def test_a_page_still_needs_one_h1(self):
        self.fails(geo, {"app/login/page.tsx": TSX.format("<p>Entrar</p>")}, "No H1")
        self.fails(geo, {"app/login/page.tsx": TSX.format("<h1>a</h1><h1>b</h1>")}, "Multiple H1")
        self.assertIn(": 35%", self.fails(geo, {"app/login/page.tsx": TSX.format("<h2>a</h2><h2>b</h2>")}, "No H1"))

    def test_the_form_that_writes_an_article(self):
        for name in ("templates/blog/create.html", "blog/edit.html"):
            self.passes(geo, {name: "<h1>New post</h1><form></form>"})
        self.passes(geo, {"app/posts/[id]/edit/page.tsx": TSX.format("<h1>Edit</h1><form />")})

    def test_the_body_of_an_article_from_elsewhere(self):
        for body in ("<MDX code={x} />", "<div dangerouslySetInnerHTML={{ __html: post.html }} />", "<PortableText value={x} />"):
            self.passes(geo, {"app/blog/first/page.tsx": TSX.format("<h1>A post</h1>" + body + self.BYLINE)})
        self.passes(geo, {"app/blog/[slug]/page.tsx": TSX.format("<h1>{post.title}</h1><article>{post.body}</article>" + self.BYLINE)})
        self.passes(geo, {"blog/show.php": "<h1><?= $post->title ?></h1><?= $post->body ?>" + self.BYLINE})
        self.fails(geo, {"blog/first.php": "<?php $a = 1; ?><h1>A post</h1><p>Text</p>" + self.BYLINE}, "two H2")
        # the author and the date are still asked for
        self.fails(geo, {"app/blog/[slug]/page.tsx": TSX.format("<h1>{post.title}</h1><MDX />")}, "no author")


class Ui02FlutterTokens(Both):
    WRITE = "class S {{ Future<void> save(String token) async {{ await {}.setString('{}', token); }} }}\n"

    def test_a_file_without_the_flutter_import(self):
        for source in ("import 'package:shared_preferences/shared_preferences.dart';\n" + self.WRITE.format("p", "auth_token"),
                       "import 'preferences.dart';\n" + self.WRITE.format("prefs", "access_token"),
                       "import 'locator.dart';\n" + self.WRITE.format("_preferences!", "jwt"),
                       "class S { S(this.box); final SharedPreferences box; void f(t) => box.setString('refresh_token', t); }\n"):
            self.fails(mobile, {"lib/session.dart": source}, "flutter_secure_storage")

    def test_what_is_no_token_in_shared_preferences(self):
        head = "import 'package:shared_preferences/shared_preferences.dart';\n"
        for key in ("theme", "push_token"):
            self.passes(mobile, {"lib/session.dart": head + self.WRITE.format("prefs", key).replace("token)", "x)").replace("String token", "String x")})
        for source in (self.WRITE.format("cache", "auth_token"), "// prefs.setString('auth_token', token);\nclass A {}\n",
                       "Future<void> f(token) => storage.write(key: 'auth_token', value: token);\n"):
            self.skips(mobile, {"lib/session.dart": source})
        self.skips(mobile, {"src/a.ts": "prefs.setString('auth_token', token);\n"})

    def test_an_expo_file(self):
        store = "import {} from 'expo-sqlite/kv-store';\nexport const save = (token: string) => {}.{}('auth_token', token);\n"
        for name, method in (("AsyncStorage", "setItem"), ("Storage", "setItem"), ("Storage", "setItemSync")):
            self.fails(mobile, {"src/session.ts": store.format(name, name, method)}, "AsyncStorage (insecure)")
        self.passes(mobile, {"src/session.ts": store.format("Storage", "Storage", "setItem").replace("auth_token', token", "theme', mode")})
        self.passes(mobile, {"src/s.ts": "import * as SecureStore from 'expo-secure-store';\nexport const f = (t) => SecureStore.setItemAsync('auth_token', t);\n"})
        rows = "import { Link } from '%s';\nexport const A = () => xs.map((x, i) => <Link key={i} href={x.url} />);\n"
        self.fails(mobile, {"app/a.tsx": rows % "expo-router"}, "index as key")
        self.skips(mobile, {"app/a.tsx": rows % "next/link"})

    def test_expo_on_a_server_or_in_a_configuration_is_no_screen(self):
        for source in ("import { Expo } from 'expo-server-sdk';\nnew Expo();\n", "import { ExpoConfig } from 'expo/config';\nexport default {};\n",
                       "const { getDefaultConfig } = require('expo/metro-config');\n", "import x from 'exponential';\n"):
            self.skips(mobile, {"src/a.ts": source})


class Ui03PublicFolder(Both):
    GOOD, BAD = PAGE.format("<h1>Home</h1>"), PAGE.format("<p>x</p>")

    def test_a_static_site_in_public(self):
        self.passes(geo, {"public/index.html": self.GOOD})
        self.fails(geo, {"public/index.html": self.BAD}, "public/index.html: 0%")
        self.fails(geo, {"public/index.html": self.GOOD, "public/about/index.html": self.BAD}, "public/about/index.html: 0%")
        self.passes(geo, {"apps/web/public/index.php": "<?php $a = 1; ?><h1>Home</h1>"})

    def test_the_assets_of_an_app(self):
        app = {"app/page.tsx": TSX.format("<h1>Home</h1>")}
        self.assertNotIn("offline", self.passes(geo, {**app, "public/offline.html": self.BAD}))
        shell = PAGE.format('<div id="root"></div>')
        self.skips(geo, {"public/index.html": shell, "public/offline.html": self.BAD}, "app shell only: public/index.html")
        front = "<?php require __DIR__.'/../vendor/autoload.php';\n$app->run();\n"
        self.skips(geo, {"public/index.php": front, "public/offline.html": self.BAD}, "add !public/")

    def test_the_pattern_of_the_user(self):
        self.skips(geo, {"public/about.html": self.BAD}, "add !public/ to .redevkit/audit-ignore")
        self.fails(geo, {"public/about.html": self.BAD, ".redevkit/audit-ignore": "!public/\n"}, "public/about.html: 0%")
        self.fails(geo, {"public/about.html": self.BAD}, "public/about.html: 0%", "--exclude", "!public/")
        self.fails(geo, {"components/index.html": self.BAD}, "components/index.html: 0%", "--exclude", "!components/")
        self.skips(geo, {"public/index.html": self.GOOD}, "", "--exclude", "public/")


class Ui04ServerTemplates(Both):
    CHILD = '{{% extends "base.html" %}}{{% block content %}}{}{{% endblock %}}\n'
    BASE = '<!DOCTYPE html><html lang="pt"><body><header><h1>Site</h1></header>{% block content %}{% endblock %}</body></html>'

    def test_bases_and_parts_are_no_pages(self):
        files = {"templates/base.html": self.BASE, "templates/_card.html": "<div>{{ item }}</div>", "templates/nav.html": "<nav>{{ user }}</nav>",
                 "templates/registration/login.html": self.CHILD.format("<h2>Login</h2>"), "templates/home.html": self.CHILD.format("<h1>Home</h1>"),
                 "_layouts/post.html": "<h1>{{ page.title }}</h1>{{ content }}"}
        out = self.passes(geo, files)
        self.assertIn("Found 1 public pages", out)
        self.assertIn("templates/home.html: 70%", out)
        self.skips(geo, {"templates/layout.html": '<html xmlns:th="x"><body><h1 th:text="${t}">T</h1></body></html>'}, "1 HTML template(s)")

    def test_a_static_page_is_read_whatever_its_name(self):
        for name in ("base.html", "layout.html", "about.html"):
            self.fails(geo, {name: PAGE.format("<p>x</p>")}, f"{name}: 0%")
        self.fails(geo, {"templates/home.html": self.CHILD.format("<h1>a</h1><h1>b</h1>")}, "Multiple H1")
        # template code inside a script does not make a template
        self.fails(geo, {"a.html": PAGE.format("<p>x</p><script>const a = '{{ x }}';</script>")}, "a.html: 0%")


class Ui05Branches(Both):
    ONE = {
        "src/pages/a.vue": ("<template><h1 v-if='a > b'>1</h1>\n<h1 v-else-if=\"c\">2</h1>\n<h1 v-else>3</h1></template>",
                            "<template><div><section v-if='a'><div><h1>1</h1></div></section><section v-else><h1>2</h1></section></div></template>",
                            "<template><input v-if='a'><h1 v-else>1</h1></template>"),
        "src/routes/+page.svelte": ("{#if a}<h1>1</h1>{:else if b}<h1>2</h1>{:else}<h1>3</h1>{/if}",
                                    "{#await p}<h1>1</h1>{:then v}<h1>2</h1>{:catch e}<h1>3</h1>{/await}",
                                    "{#if a}<h1>1</h1>{:else}{#each xs as x}<p>{x}</p>{:else}<h1>none</h1>{/each}{/if}"),
        "app/routes/a.tsx": ("export function Empty(){return <div><h1>Vazio</h1></div>}\nexport function Err(): JSX.Element | null {return <div><h1>Erro</h1></div>}",
                             "export const Mail = () => <Html><h1>Code</h1></Html>;\nexport default function R() { return <main><h1>Sign up</h1></main>; }",
                             "export const Mail = () => (<Html><h1>Code</h1></Html>);\nexport default function R() { return <main><h1>Sign up</h1></main>; }"),
    }
    TWO = {
        "src/pages/a.vue": ("<template><h1 v-if='a'>1</h1><h1>2</h1></template>", "<template><h1 v-if='a'>1</h1><h1 v-if='b'>2</h1></template>",
                            "<template><div v-if='a'><h1>1</h1><h1>2</h1></div><div v-else><p>x</p></div></template>",
                            "<template><h1 v-if='a'>1</h1><h1 v-else>2</h1><h1>3</h1></template>"),
        "src/routes/+page.svelte": ("{#if a}<h1>1</h1>{/if}<h1>2</h1>", "{#if a}<h1>1</h1><h1>2</h1>{:else}<p>x</p>{/if}",
                                    "{#each xs as x}<h1>1</h1>{/each}<h1>2</h1>"),
        "app/routes/a.tsx": ("export function A(){return <div><h1>1</h1><h1>2</h1></div>}",
                             "const Top = () => <h1>1</h1>;\nexport default function R() { return <main><Top /><h1>2</h1></main>; }"),
    }

    def test_branches_and_components_count_as_one(self):
        for name, sources in self.ONE.items():
            for source in sources:
                self.passes(seo, {name: source})

    def test_two_on_the_same_page(self):
        for name, sources in self.TWO.items():
            for source in sources:
                self.fails(seo, {name: source}, "Multiple H1 tags (2)")

    def test_two_components_of_a_module_on_one_page(self):
        parts = "export function Hero() { return <h1>a</h1>; }\nexport function Foot() { return <h1>b</h1>; }\n"
        page = 'import { Hero, Foot } from "./parts";\n'
        self.fails(geo, {"app/a/page.tsx": page + TSX.format("<Hero /><Foot />"), "app/a/parts.tsx": parts}, "Multiple H1")
        self.passes(geo, {"app/a/page.tsx": page + TSX.format("<Hero />"), "app/a/parts.tsx": parts})

    def test_long_sources_are_linear(self):
        for source in ("<p v-if='a'>x" * 1500 + "<h1 v-else>1</h1>", "<div v-if='a'>x</div><div v-else>y</div>\n" * 15000,
                       "{#if a " * 60000, "<a \"" * 60000 + " v-else", "export const A = () => <p>x</p>;\n" * 4000):
            start = time.perf_counter()
            seo.h1_shown_together(source)
            self.assertLess(time.perf_counter() - start, 8, source[:30])


class Ui06MetadataNote(Both):
    LAYOUT = "export const metadata = %s;\nexport default ({ children }) => <html lang='en'><body>{children}</body></html>;\n"
    HOME = {"app/page.tsx": TSX.format("<h1>A</h1>")}

    def test_what_was_not_judged_is_said(self):
        for metadata, gaps in (("{ title: 'a' }", "sets description, openGraph)"), ("{ title: '', description: \"\" }", "sets title, description, openGraph)"),
                               ("{ title: 'a', openGraph: { description: 'x' } }", "sets description)"), ("{ ...shared }", "app/layout.tsx)")):
            out = self.passes(seo, {**self.HOME, "app/layout.tsx": self.LAYOUT % metadata})
            self.assertRegex(out, r"(?m)^SKIPPED \(description and Open Graph not judged: the Next\.js Metadata API")
            self.assertIn(gaps, out)
            self.assertNotIn("No SEO issues found!", out)

    def test_no_note_when_the_metadata_is_complete(self):
        for files in ({"app/layout.tsx": self.LAYOUT % "{ title: { default: 'a' }, description: 'b', openGraph: { images: ['x'] } }"},
                      {"app/layout.tsx": self.LAYOUT % "{ title, description }", "app/opengraph-image.png": b"x"}):
            self.assertNotIn("SKIPPED", self.passes(seo, {**self.HOME, **files}))
        self.assertNotIn("SKIPPED", self.passes(seo, {"index.html": PAGE.format("<h1>A</h1>")}))

    def test_other_frameworks_that_write_the_head(self):
        out = self.passes(seo, {"src/app.html": "<html lang='en'><head>%sveltekit.head%</head><body>%sveltekit.body%</body></html>"})
        self.assertIn("SKIPPED (title, description and Open Graph not checked where a framework or a template writes the head: src/app.html)", out)

    def test_a_missing_title_still_fails(self):
        self.fails(seo, {**self.HOME, "app/layout.tsx": "export default ({ children }) => <html lang='en'><body>{children}</body></html>;\n"}, "No page metadata")


class Ui07ExpoHtml(Both):
    HTML = ("import { ScrollViewStyleReset } from 'expo-router/html';\nexport default function Root({ children }) {\n"
            "  return <html lang='en'><head><meta charSet='utf-8' /><ScrollViewStyleReset /></head><body>{children}</body></html>;\n}\n")

    def test_the_html_of_expo_router(self):
        self.passes(seo, {"src/app/+html.tsx": self.HTML})
        self.fails(seo, {"src/app/+html.tsx": self.HTML.replace("expo-router/html", "./reset")}, "Missing <title>")


class Ui08FlutterTargets(Both):
    def screen(self, widget):
        return {"lib/a.dart": "import 'package:flutter/material.dart';\nWidget f() => " + widget + ";\n"}

    def test_a_small_target_beside_a_callback(self):
        for widget in ("GestureDetector(onTap: () => go(), child: Container(width: 24, height: 24))",
                       "InkWell(onTap: () { if (a) { go(')'); } }, child: SizedBox(height: 30, child: x))",
                       "GestureDetector(onTap: busy ? null : () => go(1, 2), child: const SizedBox(width: 24.0))",
                       "InkWell(borderRadius: BorderRadius.circular(8), child: Container(padding: EdgeInsets.all(2), height: 30))",
                       "MaterialButton(onPressed: () { go(); }, height: 36)",
                       "SizedBox(key: ValueKey(1), height: 32, child: TextButton(onPressed: () => go(), child: Text('a')))",
                       "SizedBox(width: 24, child: IconButton(onPressed: go, icon: x))"):
            self.fails(mobile, self.screen(widget), "[Touch Target]")

    def test_what_is_no_small_target(self):
        for widget in ("GestureDetector(onTap: () => go(), child: Container(width: 48, height: 48.0))",
                       "GestureDetector(onTap: () { box(width: 24); }, child: Container(width: 48))",
                       "InkWell(onTap: () => go(), child: Row(children: [SizedBox(width: 12), Icon(Icons.add, size: 24)]))",
                       "IconButton(onPressed: () => go(), icon: const Icon(Icons.add, size: 24))",
                       "Column(children: [SizedBox(height: 16), TextButton(onPressed: () => go(), child: Text('a'))])",
                       "SizedBox(height: 24, child: Text('a'))"):
            self.passes(mobile, self.screen(widget))

    def test_a_target_inside_a_callback(self):
        self.fails(mobile, self.screen("TextButton(onPressed: () => show(SizedBox(height: 30, child: TextButton(onPressed: go, child: x))), child: y)"), "30px")

    def test_long_sources_are_linear(self):
        start = time.perf_counter()
        for source in ("InkWell(onTap: () { go(); }, child: " * 20000, "TextButton(a, " + "(" * 200000, "TextButton(" + "a: 1, " * 60000):
            mobile.flutter_targets(source)
        self.assertLess(time.perf_counter() - start, 10)


class Ui09ChartColors(Both):
    def test_the_chart_variables_of_shadcn(self):
        for value in ("oklch(0.627 0.265 303.9)", "hsl(280 65% 60%)", "280 65% 60%", "#8b5cf6", "purple", "var(--color-violet-500)"):
            self.passes(ux, {"src/a.css": ".dark { --chart-4: %s; --color-chart-5: %s; }\n" % (value, value)})
            self.fails(ux, {"src/a.css": ".dark { --primary: %s; }\n" % value}, "PURPLE")
        self.fails(ux, {"src/a.css": ".dark { --chart-4: #111; --accent: oklch(0.627 0.265 303.9); }\n"}, "PURPLE")
        self.fails(ux, {"src/a.css": ".x { --flowchart-4: #8b5cf6; }\n"}, "PURPLE")


class Ui10ListsOfObjects(Both):
    def check(self, base, other):
        return {"locales/en.json": base, "locales/pt-BR.json": other}

    def test_a_text_that_is_missing_in_a_list(self):
        base = {"faq": [{"q": "Q1", "a": "A1"}, {"q": "Q2", "a": "A2"}]}
        self.fails(i18n, self.check(base, {"faq": [{"q": "P1"}]}), "faq.0.a, faq.1.a, faq.1.q")
        self.fails(i18n, self.check(base, {"faq": []}), "faq.0.a")
        self.passes(i18n, self.check(base, {"faq": [{"q": "P1", "a": "R1"}, {"q": "P2", "a": "R2"}]}))
        self.assertIn("without a translation (empty text): faq.1.a", self.passes(i18n, self.check(base, {"faq": [{"q": "P1", "a": "R1"}, {"q": "P2", "a": ""}]})))

    def test_other_lists(self):
        self.passes(i18n, self.check({"words": ["a", "b", "c"]}, {"words": ["a"]}))
        self.passes(i18n, self.check({"a": "A", "faq": []}, {"a": "A", "faq": [{"q": "P1"}]}))


class Ui11PagesNotRead(Both):
    def test_geo_names_the_formats(self):
        self.skips(geo, {"src/pages/index.astro": "<h1>A</h1>", "src/pages/b.astro": "<h1>B</h1>"}, "not read by this audit: 2 Astro)")
        self.skips(geo, {"app/routes/home.tsx": TSX.format("<h1>A</h1>"), "app/routes/api.ts": "export const loader = 1;\n"},
                   "1 React Router or TanStack Router)")
        out = self.passes(geo, {"app/page.tsx": TSX.format("<h1>A</h1>"), "app/blog/a/page.mdx": "# A\n"})
        self.assertRegex(out, r"(?m)^SKIPPED \(page\(s\) found and not read by this audit: 1 MDX\)")
        for name, source in (("server/routes/users.js", "module.exports = 1;\n"), ("src/Card.vue", "<template><p/></template>"), ("docs/pages/a.md", "# a\n")):
            self.assertIn("SKIPPED (no public web pages found)", self.skips(geo, {name: source}))

    def test_seo_names_the_docs_folder(self):
        bad = "<html lang='en'><head></head><body></body></html>"
        self.skips(seo, {"docs/index.html": bad, "docs/a.html": bad}, "SKIPPED (no page files found; 2 in docs/ not read: to include them, add !docs/")
        self.fails(seo, {"docs/index.html": bad}, "Missing <title>", "--exclude", "!docs/")
        self.assertIn("SKIPPED (no page files found)", self.skips(seo, {"docs/a.md": "# a\n"}))

    def test_seo_reads_the_page_about_the_api(self):
        bad = "<html lang='en'><head></head><body></body></html>"
        for name in ("api.html", "setup.html", "types.html", "config.html", "hooks.html"):
            self.fails(seo, {name: bad}, "Missing <title>")
        for name in ("404.html", "error.html", "button.test.html", "pages/api.tsx"):
            self.skips(seo, {name: bad})


class Ui12SvelteKit(Both):
    def test_the_template_of_a_server_is_no_empty_page(self):
        for name, body, head in (("src/app.html", "<div style='display: contents'>%sveltekit.body%</div>", "%sveltekit.head%"),
                                 ("index.html", "<div id='root'><!--app-html--></div><script src='/a.js'></script>", "")):
            out = self.skips(geo, {name: f"<!doctype html><html><head>{head}</head><body>{body}</body></html>"})
            self.assertIn(f"Not scored: {name} (the template that the server", out)
            self.assertNotIn("empty page", out)
        out = self.skips(geo, {"index.html": "<!doctype html><html><head></head><body><div id='root'></div></body></html>"})
        self.assertIn("sees an empty page, unless the app prerenders", out)


class Ui13IconPackages(Both):
    def test_an_icon_of_each_package_is_no_name(self):
        for line in ("import { X } from '@lucide/svelte';", "import X from '@lucide/svelte/icons/x';", "import { X } from 'lucide-svelte';",
                     "import { X } from '@tabler/icons-svelte';"):
            source = "<script>\n%s\n</script>\n<button onclick={f}><X />%s</button>\n"
            self.fails(a11y, {"src/A.svelte": source % (line, "")}, "button")
            self.passes(a11y, {"src/A.svelte": source % (line, " Close")})
        for package in ("@lucide/vue", "@heroicons/vue/24/outline", "@phosphor-icons/vue"):
            source = "<script setup>\nimport { X } from '%s'\n</script>\n<template><button @click='f'><X /></button></template>\n"
            self.fails(a11y, {"src/A.vue": source % package}, "button")
            self.passes(a11y, {"src/A.vue": (source % package).replace("<button ", "<button aria-label='Close' ")})
        self.fails(a11y, {"src/a.tsx": "import DeleteIcon from '@mui/icons-material/Delete';\nexport const A = () => <button><DeleteIcon /></button>;\n"}, "button")
        self.passes(a11y, {"src/a.tsx": "import Delete from './Delete';\nexport const A = () => <button><Delete /></button>;\n"})


class Ui14HundredStrings(Both):
    def test_the_limit_counts_strings(self):
        lines = "".join(f"<p>Fixed text number {n}</p>" for n in range(150))
        out = run(i18n, {"locales/en.json": {"a": "A"}, "locales/pt.json": {"a": "A"}, "src/a.tsx": f"export const A = () => <>{lines}</>;\n",
                         "src/b.tsx": "export const B = () => <p>Another fixed text</p>;\n"})[1]
        self.assertIn("stopped at the first 100 strings, after 1 of 2 code files", out)


class Ui15HtmlInputs(Both):
    def test_the_verification_file_of_a_search_engine(self):
        home = {"index.html": PAGE.format("<h1>A</h1>")}
        yandex = "<html><head><meta charset='UTF-8'></head><body>Verification: 0123456789abcdef</body></html>"
        for name, text in (("google123abc.html", "google-site-verification: google123abc.html"), ("yandex_0123456789abcdef.html", yandex)):
            for module in (geo, seo, a11y):
                self.assertNotIn(name, self.passes(module, {**home, name: text}))
        self.fails(geo, {**home, "googlemaps.html": PAGE.format("<p>x</p>")}, "googlemaps.html: 0%")

    def test_utf_16(self):
        self.assertIn("index.html: 70%", self.passes(geo, {"index.html": PAGE.format("<h1>Olá</h1>").encode("utf-16")}))
        self.fails(geo, {"index.html": PAGE.format("<h1>a</h1><h1>b</h1>").encode("utf-16")}, "Multiple H1")


class Ui16UpperCaseTags(Both):
    def test_html_ignores_the_case(self):
        for name in ("INDEX.HTML", "a.htm", "a.php"):
            page = "<!DOCTYPE HTML><HTML><BODY><FORM><INPUT TYPE=TEXT></FORM><BUTTON></BUTTON><IMG SRC=A.PNG></BODY></HTML>"
            out = self.fails(a11y, {name: page})
            for issue in ("Native input", "Native button", "Missing lang"):
                self.assertIn(issue, out)
            self.fails(ux, {name: page}, "alt")
            good = '<HTML LANG="en"><BODY><INPUT TYPE=TEXT ID=a ARIA-LABEL="City"><BUTTON>Go</BUTTON><IMG SRC=A.PNG ALT="A"></BODY></HTML>'
            self.passes(a11y, {name: good})

    def test_components_keep_their_case(self):
        self.passes(a11y, {"src/a.tsx": "export const A = () => <><Input /><Button><X /></Button></>;\n"})
        script = '<script type="text/babel">const A = () => <Button><Input /></Button>;</script>'
        self.passes(a11y, {"index.html": PAGE.format("<h1>A</h1>" + script)})
        self.fails(a11y, {"index.html": PAGE.format("<SCRIPT>const a = 1;</SCRIPT><BUTTON></BUTTON>")}, "Native button")


if __name__ == "__main__":
    unittest.main()
