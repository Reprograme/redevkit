"""Review 7, slice ui-b: i18n, mobile, React, bundle, API and schema audits.

AUI-08/33/34 (api_validator), AUI-09/10/36/37 (i18n_checker), AUI-14/26/27/39/40/41 and SK1-30
(mobile_audit), AUI-29/40 (react_performance_checker), AUI-31 (bundle_analyzer), AUI-35 (schema_validator).
"""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit, run_main

i18n = load_audit("i18n_checker")
mobile = load_audit("mobile_audit")
react = load_audit("react_performance_checker")
bundle = load_audit("bundle_analyzer")
api = load_audit("api_validator")
schema = load_audit("schema_validator")

RN = "import { View, Pressable, StyleSheet } from 'react-native';\n"


def run(module, files, *options):
    with TempProject() as project:
        for name, content in files.items():
            project.write(name, content if isinstance(content, str) else json.dumps(content))
        return run_main(module, [str(project.root), *options])


def mobile_findings(content, name="a.tsx"):
    with TempProject() as project:
        auditor = mobile.MobileAuditor()
        auditor.audit_file(str(project.write(name, content)))
    return auditor


def mentions(findings, marker):
    return [text for text in findings if marker in text]


class TestI18nNestedFolders(unittest.TestCase):
    """AUI-09: the language is the locale code below locales/, at any depth."""

    def test_identity_at_any_depth(self):
        cases = {
            "locales/en/auth/login.json": ("en", "locales/auth/login"),
            "locales/en/a/b/c.json": ("en", "locales/a/b/c"),
            "src/io/locales/en/auth/login.json": ("en", "src/io/locales/auth/login"),  # "io" is a language code
            "i18n/locales/pt-BR/shop/cart.json": ("pt-BR", "i18n/locales/shop/cart"),
            "i18n/en/messages/home.json": ("en", "i18n/messages/home"),  # a locale-folder name below the language
            "locales/auth/en.json": ("en", "locales/auth"),
            "locales/en/en.json": ("en", "locales"),
        }
        with TempProject() as project:
            for path, expected in cases.items():
                with self.subTest(path):
                    self.assertEqual(i18n.locale_identity(project.root / path, project.root), expected)

    def test_equal_languages_with_subfolders_pass(self):
        files = {f"locales/{lang}/{name}.json": {"a": "1", "b": "2"} for lang in ("en", "pt")
                 for name in ("auth/login", "shop/cart")}
        code, out = run(i18n, files)
        self.assertEqual(code, 0, out)
        self.assertIn("Languages: en, pt\n", out)

    def test_a_missing_key_in_a_subfolder_fails(self):
        code, out = run(i18n, {"locales/en/auth/login.json": {"a": "1", "b": "2"}, "locales/pt/auth/login.json": {"a": "1"}})
        self.assertEqual(code, 1, out)
        self.assertIn("locales/auth/login [pt] - Missing 1 key(s) present in en: b", out)

    def test_other_json_next_to_a_deep_layout_is_not_a_language(self):
        deep = {"en/auth/login.json": {"a": "1"}, "pt/auth/login.json": {"a": "1"}}
        for extra in ("locales/config.json", "locales/schema/keys.json"):
            with self.subTest(extra):
                files = {f"locales/{name}": content for name, content in deep.items()}
                code, out = run(i18n, {**files, extra: {"x": "1"}})
                self.assertEqual((code, "Languages: en, pt\n" in out), (0, True), out)
        files = {f"i18n/locales/{name}": content for name, content in deep.items()}
        code, out = run(i18n, {**files, "i18n/config.json": {"x": "1"}})
        self.assertEqual((code, "Languages: en, pt\n" in out), (0, True), out)


class TestI18nPlurals(unittest.TestCase):
    """AUI-10: a plural form is required only in the languages that have it."""

    PLURAL = {"item_one": "{{count}} item", "item_other": "{{count}} items"}

    def compare(self, base, other, language):
        return run(i18n, {"locales/en/c.json": base, f"locales/{language}/c.json": other})

    def test_languages_with_only_other_need_no_one(self):
        for language in ("ja", "zh-CN", "zh_Hant", "ko", "vi", "id", "th"):
            with self.subTest(language):
                code, out = self.compare(self.PLURAL, {"item_other": "x"}, language)
                self.assertEqual(code, 0, out)

    def test_languages_with_one_still_need_it(self):
        for language in ("pt", "pt-BR", "es", "fr", "de", "pl", "ar"):
            with self.subTest(language):
                code, out = self.compare(self.PLURAL, {"item_other": "x"}, language)
                self.assertEqual(code, 1, out)
                self.assertIn("Missing 1 key(s) present in en: item_one", out)

    def test_other_and_ordinary_keys_are_always_needed(self):
        self.assertIn("Missing 1 key(s) present in en: item_other", self.compare(self.PLURAL, {"a": "1"}, "ja")[1])
        code, out = self.compare({"step_one": "a", "step_two": "b", "x": "c"}, {"x": "c"}, "ja")
        self.assertEqual(code, 1)  # no step_other: ordinary keys
        self.assertIn("Missing 2 key(s)", out)

    def test_ordinals_and_nested_forms(self):
        ordinal = {f"place_ordinal_{form}": "x" for form in ("one", "two", "few", "other")}
        self.assertEqual(self.compare(ordinal, {"place_ordinal_other": "x"}, "pt")[0], 0)
        code, out = self.compare(ordinal, {"place_ordinal_other": "x"}, "fr")
        self.assertEqual(code, 1)
        self.assertIn("Missing 1 key(s) present in en: place_ordinal_one", out)
        nested = {"item": {"one": "a", "other": "b"}}
        self.assertEqual(self.compare(nested, {"item": {"other": "b"}}, "ja")[0], 0)
        self.assertEqual(self.compare(nested, {"item": {"other": "b"}}, "pt")[0], 1)

    def test_forms_only_the_other_language_has_are_not_extra(self):
        polish = {**self.PLURAL, "item_few": "x", "item_many": "x"}
        code, out = self.compare(self.PLURAL, polish, "pl")
        self.assertEqual((code, "extra key" in out), (0, False), out)
        self.assertIn("Has 1 extra key(s)", self.compare(self.PLURAL, {**self.PLURAL, "item_few": "x"}, "de")[1])


class TestI18nPoAndAccents(unittest.TestCase):
    PO = 'msgid "a"\nmsgstr "b"\n'

    def test_aui36_only_po_files_is_skipped(self):
        files = {"locale/pt/LC_MESSAGES/django.po": self.PO, "locale/es/LC_MESSAGES/django.po": ""}
        code, out = run(i18n, files)
        self.assertEqual(code, 3, out)
        self.assertIn("SKIPPED (.po files not validated)", out)
        self.assertNotIn("[PASS]", out)
        code, out = run(i18n, files, "--json")
        self.assertEqual((code, json.loads(out)["verdict"]), (3, "SKIPPED (.po files not validated)"))

    def test_aui36_po_files_with_code_are_a_skipped_sub_check(self):
        code, out = run(i18n, {"locale/pt/LC_MESSAGES/django.po": self.PO, "app.py": "x = 1\n"})
        self.assertEqual(code, 0, out)
        self.assertIn("\nSKIPPED (.po files not validated)\n", out)

    def hard_coded(self, name, content):
        code, out = run(i18n, {name: content}, "--strict", "--json")
        return [item["text"] for item in json.loads(out)["code_check"]["issues"]]

    def test_aui37_accented_text_is_found(self):
        for text in ("Página inicial", "Olá mundo", "Início rápido", "École", "Üben Sie", "Привет мир", "Welcome home"):
            with self.subTest(text):
                self.assertEqual(self.hard_coded("a.tsx", f"<h1>{text}</h1>\n"), [text])
                self.assertEqual(self.hard_coded("b.vue", f'<input placeholder="{text}">\n'), [text])
        self.assertEqual(self.hard_coded("c.py", 'flash("É necessário entrar")\n'), ["É necessário entrar"])

    def test_aui37_lowercase_text_is_still_ignored(self):
        for text in ("welcome home", "página inicial", "água fria", "привет мир"):
            with self.subTest(text):
                self.assertEqual(self.hard_coded("a.tsx", f"<h1>{text}</h1>\n"), [])


class TestMobileMemoryLeak(unittest.TestCase):
    """AUI-14: each useEffect is judged by its own body and its own returned value."""

    def leaks(self, code):
        return len(mentions(mobile_findings(RN + code).issues, "[Memory Leak]"))

    def test_effects_with_a_cleanup_or_without_a_subscription(self):
        for code in (
            "useEffect(() => { const unsubscribe = store.subscribe(cb); return unsubscribe; }, []);",
            "useEffect(() => { return store.subscribe(cb); }, []);",
            "useEffect(() => store.subscribe(cb), []);",
            "useEffect(() => { ref.current.focus(); }, []);",
            "useEffect(() => { load(); }, []);\nconst go = () => api.subscribeNewsletter(email);",
            "useEffect(() => { load(); }, []);\nconst go = () => { store.subscribe(cb); };",
            "useEffect(() => { const s = AppState.addEventListener('change', f); return () => s.remove(); }, []);",
            "useEffect(() => { const s = AppState.addEventListener('change', f); return () => { s.remove(); }; }, []);",
            "useEffect(function () { const u = s.subscribe(cb); return function () { u(); }; }, []);",
            # the cleanup may be conditional, on its own line, or in parentheses
            "useEffect(() => { if (ready) { const u = s.subscribe(cb); return () => u(); } }, [ready]);",
            "useEffect(() => { if (!ready) return undefined; const u = s.subscribe(cb); return u; }, []);",
            "useEffect(() => {\n  const u = s.subscribe(cb);\n  return (\n    () => u()\n  );\n}, []);",
            "useEffect(() => { for (const x of xs) { list.push(x.subscribe(cb)); } return () => clear(list); }, []);",
            "useEffect(() => { // store.subscribe(cb)\n  log('x.subscribe(y)'); }, []);",
            "useEffect(() => NetInfo.addEventListener(cb), []);",  # returns its unsubscribe function
        ):
            with self.subTest(code):
                self.assertEqual(self.leaks(code), 0)

    def test_effects_that_leak(self):
        for code in (
            "useEffect(() => { store.subscribe(cb); }, []);",
            "useEffect(() => { AppState.addEventListener('change', cb); }, []);",
            "useEffect(() => { if (!ready) return; store.subscribe(cb); }, []);",
            "useEffect(() => {\n  if (!ready) return\n  store.subscribe(cb)\n}, []);",
            "useEffect(() => { if (!ready) return null; store.subscribe(cb); }, []);",
            "useEffect(() => { store.subscribe(() => { return 1; }); }, []);",
            "useEffect(() => { store.subscribe(function (x): number { return x; }); }, []);",
            "useEffect(() => { store.subscribe({ next(x) { return x; } }); }, []);",
            "useEffect(async () => { const u = store.subscribe(cb); return u; }, []);",
            "useEffect(() => { const t = `${'}'} ${a}`; store.subscribe(cb); }, []);",
            # AppState returns a subscription object, which React does not call
            "useEffect(() => AppState.addEventListener('change', cb), []);",
            # one effect cleans up, the other does not
            "useEffect(() => { const u = a.subscribe(cb); return () => u(); }, []);\nuseEffect(() => { b.subscribe(cb); }, []);",
            "useEffect(() => { store.subscribe(cb); }, []);\nfunction App() { return () => null; }",
        ):
            with self.subTest(code):
                self.assertEqual(self.leaks(code), 1)

    def test_mask_keeps_positions_and_is_linear(self):
        text = "a // it's\n'b' + `c ${d(`e`)} f` /* g\n */ + \"h\\\"i\" don't"
        self.assertEqual(len(mobile.mask_source(text)), len(text))
        self.assertEqual(mobile.mask_source(text).split(), ["a", "+", "+", "don't"])
        self.assertIn("`c ${d(`e`)} f`", mobile.mask_source(text, strings=False))
        self.assertIn("https://x.y", mobile.mask_source("<Text>https://x.y</Text>"))
        started = time.perf_counter()
        mobile_findings(RN + "useEffect(() => { s.subscribe(cb); return () => { f({ a: `x${1}` }); }; }, []);\n" * 4000)
        self.assertLess(time.perf_counter() - started, 20)


class TestMobileTouchTargets(unittest.TestCase):
    """AUI-26."""

    def targets(self, code):
        return mentions(mobile_findings(RN + code).issues, "[Touch Target]")

    def test_parts_of_a_control_and_hit_slop_pass(self):
        for code in (
            "const styles = { buttonIcon: { width: 20, height: 20 } };",
            "const styles = { buttonDivider: { height: 16 }, btnLabel: { height: 20 } };",
            "<Pressable hitSlop={12} style={{ width: 24, height: 24 }} />",
            "<Pressable hitSlop={{ top: 10, bottom: 10, left: 12, right: 12 }} style={{ width: 24, height: 24 }} />",
            "<Pressable hitSlop={SLOP} style={{ width: 24 }} />",  # a constant: cannot tell
            "<Pressable hitSlop={12} style={styles.closeButton} />\nconst styles = { closeButton: { width: 24, height: 24 } };",
        ):
            with self.subTest(code):
                self.assertEqual(self.targets(code), [])

    def test_real_small_targets_fail(self):
        for code in (
            "const styles = { iconButton: { width: 24 } };",
            "const styles = { button: { height: 30 } };",
            "const styles = { buttonWithIcon: { height: 30 } };",
            "<Pressable hitSlop={2} style={{ width: 24 }} />",
            "<Pressable hitSlop={{ top: 20, bottom: 20 }} style={{ width: 24, height: 24 }} />",
            "<Pressable style={styles.buttonIcon} />\nconst styles = { buttonIcon: { width: 20 } };",
            # the same style with and without hitSlop
            "<Pressable hitSlop={12} style={styles.b} /><Pressable style={styles.b} />\nconst styles = { b: { width: 24 } };",
        ):
            with self.subTest(code):
                self.assertEqual(len(self.targets(code)), 1)
        self.assertIn("size 24px + hitSlop = 28px < 44px", self.targets("<Pressable hitSlop={2} style={{ width: 24 }} />")[0])


class TestMobileKeysAndStorage(unittest.TestCase):
    """AUI-27."""

    def test_flatlist_without_key_extractor_is_a_warning(self):
        auditor = mobile_findings("import { FlatList } from 'react-native';\n<FlatList data={d} renderItem={r} />\n")
        self.assertEqual(auditor.issues, [])
        self.assertEqual(len(mentions(auditor.warnings, "without keyExtractor. Items without a `key` or `id`")), 1)

    def test_index_as_key(self):
        for code, count in (("<Row key={index} />", 1), ("<Row key={`row-${index}`} />", 1), ("<Row key={rowIndex} />", 1),
                            ("<Row key={item.id} onPress={() => select(index)} />", 0), ("<Row key={item.id} />", 0)):
            with self.subTest(code):
                self.assertEqual(len(mentions(mobile_findings(RN + code).issues, "Using index as key")), count)

    STORAGE = RN + "import AsyncStorage from '@react-native-async-storage/async-storage';\n"

    def insecure(self, code):
        return len(mentions(mobile_findings(self.STORAGE + code).issues, "[Security]"))

    def test_other_values_in_async_storage_pass(self):
        for code in (
            'import { tokens } from "./theme";\nAsyncStorage.setItem("theme", "dark");',
            'AsyncStorage.setItem("theme", "dark"); // never the token',
            "const token = await login();\nAsyncStorage.setItem('lastUser', name);",
            'import { tokens } from "./theme";\ncreate(persist(f, { name: "theme", storage: createJSONStorage(() => AsyncStorage) }));',
            'AsyncStorage.removeItem("token");',
            'import { getToken } from "./auth";\ncreate(persist(f, { name: "theme", storage: createJSONStorage(() => AsyncStorage) }));',
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 0)

    def test_tokens_in_async_storage_fail(self):
        for code in (
            'AsyncStorage.setItem("token", jwt);',
            "await AsyncStorage.setItem(\n  'session',\n  JSON.stringify({ accessToken }),\n);",
            'AsyncStorage.multiSet([["user", u], ["refresh_token", r]]);',
            "const KEY = 'auth_token';\nAsyncStorage.setItem(KEY, value);",
            "const KEYS = { auth: '@app/token' };\nAsyncStorage.setItem(KEYS.auth, value);",
            "create(persist((set) => ({ token: null }), { name: 'auth', storage: createJSONStorage(() => AsyncStorage) }));",
            "createClient(url, key, { auth: { storage: AsyncStorage, autoRefreshToken: true } });",
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 1)
        renamed = RN + "import store from '@react-native-async-storage/async-storage';\nstore.setItem('token', t);"
        self.assertEqual(len(mentions(mobile_findings(renamed).issues, "[Security]")), 1)


class TestMobileMessages(unittest.TestCase):
    """SK1-30 and AUI-39: the seven messages that contradicted the skill and the libraries."""

    def test_the_wrong_advice_is_gone(self):
        auditor = mobile_findings(
            RN + "import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';\n"
            "const s = { title: { fontSize: 16, lineHeight: 24 }, note: { fontSize: 11, color: '#000000' } };\n"
            "<Tab.Navigator><Tab.Screen name='a' /></Tab.Navigator>\n")
        for marker in ("lazy", "BackHandler", "allowFontScaling", "Pure black", "minimum", "lineHeight"):
            with self.subTest(marker):
                self.assertEqual(mentions(auditor.warnings + auditor.issues, marker), [])

    def test_text_scaling_turned_off(self):
        for code in ("<Text allowFontScaling={false}>a</Text>", "Text.defaultProps = { allowFontScaling: false };",
                     "Text.defaultProps.allowFontScaling = false;"):
            with self.subTest(code):
                self.assertEqual(len(mentions(mobile_findings(RN + code).warnings, "allowFontScaling is off")), 1)
        self.assertEqual(mentions(mobile_findings(RN + "<Text allowFontScaling>a</Text>").warnings, "allowFontScaling"), [])

    def test_line_height_and_font_size(self):
        for value in ("1.5", "2.2"):
            found = mentions(mobile_findings(RN + f"const s = {{ lineHeight: {value} }};").warnings, "lineHeight")
            self.assertEqual(len(found), 1, value)
            self.assertIn(f"{value} dp in React Native, not a ratio", found[0])
        self.assertEqual(mentions(mobile_findings(RN + "const s = { lineHeight: 1.5 * size };").warnings, "lineHeight"), [])
        self.assertEqual(len(mentions(mobile_findings(RN + "const s = { fontSize: 10 };").warnings, "below the 11 pt/sp")), 1)

    def test_token_storage_advice_is_not_deprecated(self):
        source = (AUDITS_DIR / "mobile_audit.py").read_text("utf-8")
        self.assertNotIn("EncryptedSharedPreferences", source)
        self.assertIn("expo-secure-store or react-native-keychain", source)

    def test_sk1_39_native_driver_is_not_limited_to_transform_and_opacity(self):
        code = "Animated.timing(v, { toValue: 1, useNativeDriver: false }).start();"
        found = mentions(mobile_findings(RN + code).warnings, "useNativeDriver: false")
        self.assertEqual(len(found), 1)
        self.assertNotIn("only supports", found[0])
        self.assertIn("non-layout properties (transform, opacity, colors, borderRadius...)", found[0])

    def test_sk1_29_memoisation_advice_names_the_react_compiler(self):
        code = "<FlatList renderItem={({ item }) => <Row />} />\n" + "<Pressable onPress={() => go()} />\n" * 4
        warnings = mobile_findings(RN + code).warnings
        for marker in ("without React.memo", "without useCallback", "inline arrow functions"):
            with self.subTest(marker):
                found = mentions(warnings, marker)
                self.assertEqual(len(found), 1)
                self.assertIn("React Compiler", found[0])


class TestMobilePatterns(unittest.TestCase):
    """AUI-40 and AUI-41."""

    def warnings(self, code, marker):
        return mentions(mobile_findings(RN + code).warnings, marker)

    def test_spacing_without_a_unit(self):
        self.assertEqual(len(self.warnings("<Pressable />\nconst s = { row: { gap: 4 } };", "[Touch Spacing]")), 1)
        self.assertEqual(len(self.warnings("<Pressable />\nconst Row = styled.View({ gap: 4px });", "[Touch Spacing]")), 1)
        for value in ("0", "8", "40", "'4%'"):
            with self.subTest(value):
                self.assertEqual(self.warnings(f"<Pressable />\nconst s = {{ margin: {value} }};", "[Touch Spacing]"), [])

    def test_primary_action_is_a_control(self):
        self.assertEqual(len(self.warnings('<Pressable testID="submit-primary" onPress={go} />', "[Thumb Zone]")), 1)
        self.assertEqual(len(self.warnings("<Button onPress={() => go()} testID={'hero-cta'} />", "[Thumb Zone]")), 1)
        for code in ('const orders = [{ id: "confirm-order" }];', '<Text testID="submit-error">x</Text>',
                     '<Pressable testID="octane" />'):
            with self.subTest(code):
                self.assertEqual(self.warnings(code, "[Thumb Zone]"), [])

    def test_inline_handlers_are_jsx_props(self):
        props = "<Pressable onPress={() => go()} />\n" * 5
        self.assertEqual(len(self.warnings(props, "5 inline arrow functions")), 1)
        alert = "Alert.alert('a', 'b', [" + "{ text: 'x', onPress: () => go() }," * 4 + "]);"
        self.assertEqual(self.warnings(alert, "inline arrow functions"), [])

    def test_no_passed_checks_counter(self):
        code, out = run(mobile, {"a.tsx": RN})
        self.assertEqual((code, "PASSED CHECKS" in out), (0, False), out)
        self.assertNotIn("passed_checks", json.loads(run(mobile, {"a.tsx": RN}, "--json")[1]))


class TestReactPerformance(unittest.TestCase):
    """AUI-29 and the script's part of AUI-40."""

    PACKAGE = {"dependencies": {"react": "19.0.0"}}
    BARREL = "export * from './Button';\nexport { Card } from './Card';\n"

    def warnings(self, files, marker):
        with TempProject() as project:
            for name, content in {"package.json": json.dumps(self.PACKAGE), **files}.items():
                project.write(name, content)
            checker = react.PerformanceChecker(str(project.root))
            with mock.patch("sys.stdout"):
                checker.run()
        return [item["file"] for item in checker.warnings if marker in item["issue"]]

    def test_barrel_imports_are_resolved(self):
        for spec, barrel in (("@/components", "src/components/index.ts"), ("./ui", "src/ui/index.tsx"),
                             ("~/components", "src/components/index.js"), ("./ui/index", "src/ui/index.ts"),
                             ("./ui/index.js", "src/ui/index.ts")):
            for statement in (f"import {{ Button }} from '{spec}';", f"import {{\n  Button,\n  Card,\n}} from \"{spec}\";"):
                with self.subTest(statement):
                    self.assertEqual(self.warnings({"src/Page.tsx": statement, barrel: self.BARREL}, "barrel"), ["src/Page.tsx"])
        self.assertEqual(self.warnings({"src/Page.tsx": "import { a } from '@/lib/index';"}, "barrel"), ["src/Page.tsx"])

    def test_imports_that_are_not_barrels(self):
        cases = {
            "component folder": {"src/Page.tsx": "import Button from './Button';", "src/Button/index.tsx": "export default function Button() {}"},
            "single re-export": {"src/Page.tsx": "import { Button } from './Button';", "src/Button/index.ts": "export { Button } from './Button';"},
            "file before folder": {"src/Page.tsx": "import { a } from './ui';", "src/ui.ts": "export const a = 1;", "src/ui/index.ts": self.BARREL},
            "types only": {"src/Page.tsx": "import type { Props } from './ui';", "src/ui/index.ts": self.BARREL},
            "package": {"src/Page.tsx": "import { Button } from '@acme/ui';"},
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.assertEqual(self.warnings(files, "barrel"), [])

    def test_waterfall_with_destructuring(self):
        for target in ("{ data }", "[rows]", "b", "b: Row[]", "{ data: rows }"):
            with self.subTest(target):
                code = f"const a = await getA();\nconst {target} = await getB();\n"
                self.assertEqual(self.warnings({"src/a.ts": code}, "awaits"), ["src/a.ts"])
        self.assertEqual(self.warnings({"src/a.ts": "const a = await getA();\nuse(a);\nconst b = await getB();\n"}, "awaits"), [])

    def test_fetch_in_an_effect(self):
        for call, expected in (("fetch('/x')", 1), ("window.fetch('/x')", 1), ("refetch()", 0), ("router.prefetch('/x')", 0)):
            with self.subTest(call):
                code = f"useEffect(() => {{ {call} }}, []);"
                self.assertEqual(len(self.warnings({"src/a.tsx": code}, "useEffect")), expected)

    def test_root_app_folder_is_scanned_next_to_src(self):
        code = "const a = await getA();\nconst b = await getB();\n"
        files = {"src/lib/a.ts": code, "app/page.tsx": code, "pages/x.tsx": code, "scripts/x.ts": code}
        self.assertEqual(sorted(self.warnings(files, "awaits")), ["app/page.tsx", "pages/x.tsx", "src/lib/a.ts"])

    def test_no_critical_section_that_can_never_fill(self):
        code, out = run(react, {"package.json": self.PACKAGE, "src/a.tsx": "export const a = 1;\n"})
        self.assertEqual((code, "CRITICAL" in out.upper()), (0, False), out)


class TestBundleRoots(unittest.TestCase):
    """AUI-31."""

    CHUNKS = {f"chunks/{n}.js": "x" * (220 * 1024) for n in range(5)}

    def under(self, folder):
        return {f"{folder}/{name}": text for name, text in self.CHUNKS.items()}

    def test_a_static_export_is_counted_once(self):
        files = {**self.under(".next/static"), **self.under("out/_next/static")}
        code, out = run(bundle, files, "--output", "json")
        report = json.loads(out)
        self.assertEqual((code, report["asset_count"], report["build_roots_checked"]), (0, 5, ["out/_next/static"]))
        # an excluded or empty export leaves the build itself
        report = json.loads(run(bundle, files, "--output", "json", "--exclude", "out/")[1])
        self.assertEqual(report["asset_count"], 5)
        self.assertTrue(report["largest_assets"][0]["file"].startswith(".next/static/"))

    def test_framework_outputs_are_found(self):
        for folder in (".next/static", "build/client/assets", "public/build/assets", ".output/public/_nuxt", "dist/assets"):
            with self.subTest(folder):
                code, out = run(bundle, self.under(folder), "--output", "json")
                self.assertEqual((code, json.loads(out)["asset_count"]), (0, 5))


class TestApiValidator(unittest.TestCase):
    ROUTES = {f"api/r{n:02}.ts": "export const a = 1;\n" for n in range(20)}
    INFO = {"title": "T", "version": "1", "description": "d"}

    def test_aui08_a_spec_after_many_routes_is_validated(self):
        code, out = run(api, {**self.ROUTES, "docs/openapi.json": {"info": self.INFO}})
        self.assertEqual(code, 1, out)
        self.assertIn("Found 21 API files; analyzing 1 OpenAPI/Swagger spec(s) and the first 15 of 20 code files", out)
        specs = {f"docs/s{n:02}.openapi.json": {"openapi": "3.0.3", "paths": {}} for n in range(20)}
        code, out = run(api, {**specs, "docs/z.openapi.json": {"info": self.INFO}})
        self.assertEqual(code, 1, out)  # more specs than the limit: all of them are read
        self.assertNotIn("; analyzing", run(api, {"api/a.ts": "x"})[1])

    def test_aui33_openapi_31(self):
        cases = (
            ({"openapi": "3.1.0", "info": self.INFO, "webhooks": {}}, 0),
            ({"openapi": "3.2.0", "info": self.INFO, "components": {}}, 0),
            ({"openapi": "3.1.0", "info": self.INFO}, 1),
            ({"openapi": "3.0.3", "info": self.INFO, "webhooks": {}}, 1),
            ({"openapi": "3.1.0", "info": self.INFO, "paths": {"/a": {"get": {}}}}, 0),
            ({"openapi": "3.0.3", "info": self.INFO, "paths": {"/a": {"get": {}}}}, 1),
            ({"swagger": "2.0", "info": self.INFO, "paths": {"/a": {"get": {}}}}, 1),
        )
        for spec, expected in cases:
            with self.subTest(spec):
                code, out = run(api, {"openapi.json": spec})
                self.assertEqual(code, expected, out)

    def test_aui33_yaml_sections(self):
        cases = (
            ("openapi: 3.1.0\ninfo: {}\nwebhooks: {}\n", 0),
            ("openapi: '3.0.3'\ninfo: {}\npaths: {}\n", 0),
            ("openapi: 3.0.3\ninfo: {}\nwebhooks: {}\n", 1),
            ("openapi: 3.1.0\ninfo: {}\n", 1),
            ("openapi: 3.0.3\ninfo: {}\n# paths: later\n", 1),
            ('{"openapi": "3.0.3", "paths": {}}', 0),
        )
        for text, expected in cases:
            with self.subTest(text):
                code, out = run(api, {"openapi.yaml": text})
                self.assertEqual(code, expected, out)
        self.assertIn("Not validated: YAML operations", run(api, {"openapi.yaml": cases[0][0]})[1])

    def test_aui34_words_inside_other_words(self):
        found = {"validation": "Input validation present", "auth": "Authentication/authorization detected",
                 "log": "Logging present", "errors": "Error handling present"}
        code, out = run(api, {"routes/a.js": 'a.join(","); // blog.x author, blogger.y\nconst t = { country: 1 };\n'})
        for text in found.values():
            self.assertNotIn(text, out)
        for source, key in (("Joi.object({})", "validation"), ("log.info(x)", "log"), ("req.log.warn(x)", "log"),
                            ("logger.info(x)", "log"), ("app.use(authMiddleware)", "auth"), ("requireAuth()", "auth"),
                            ("authorize(x)", "auth"), ("headers.authorization", "auth"), ("try { a() } finally {}", "errors")):
            with self.subTest(source):
                self.assertIn(found[key], run(api, {"routes/a.js": source})[1])


class TestSchemaValidator(unittest.TestCase):
    """AUI-35."""

    def issues(self, model):
        with TempProject() as project:
            return schema.validate_prisma_schema(project.write("schema.prisma", model))

    def test_braces_in_a_default_do_not_end_the_model(self):
        self.assertEqual(self.issues('model A {\n  meta Json @default("{}")\n  id Int @id\n  createdAt DateTime\n}\n'), [])
        found = self.issues('model A {\n  meta Json @default("{}")\n  createdAt DateTime\n}\nmodel B {\n  id Int @id\n  createdAt DateTime\n}\n')
        self.assertEqual(found, ["Model 'A' might be missing an @id field"])

    def test_fields_that_already_have_an_index(self):
        model = "model A {{\n  id Int @id\n  createdAt DateTime\n  teamId Int\n  userId Int {}\n{}\n}}\n"
        advice = "Consider adding @@index([userId]) for better query performance in A"
        for attribute, block in (("@unique", ""), ("", "  @@id([userId, teamId])"), ("", "  @@unique([userId, teamId])"),
                                 ("", "  @@unique(name: \"u\", fields: [userId, teamId])"), ("", "  @@index([userId])"),
                                 ("", "  @@index(fields: [userId(sort: Desc)])")):
            with self.subTest(attribute + block):
                self.assertNotIn(advice, self.issues(model.format(attribute, block)))
        for attribute, block in (("", ""), ("", "  @@id([teamId, userId])"), ("// @unique", ""), ("", "  // @@index([userId])")):
            with self.subTest(attribute + block):
                self.assertIn(advice, self.issues(model.format(attribute, block)))

    def test_multi_file_schema_and_the_limit(self):
        model = "model P {\n  id Int @id\n  createdAt DateTime\n}\n"
        code, out = run(schema, {"prisma/models/post.prisma": model})
        self.assertEqual(code, 0, out)
        self.assertIn("Validating: prisma/models/post.prisma (prisma)", out)
        code, out = run(schema, {f"prisma/models/m{n:02}.prisma": model for n in range(15)})
        self.assertIn("Found 15 schema files; analyzing the first 10", out)


if __name__ == "__main__":
    unittest.main()
