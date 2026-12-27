"""Review 8, slice ui-m: mobile, i18n and React performance audits.

AUU-01/02/19/20/21/34/35/36 and SKM-26/34/35 (mobile_audit), AUU-22/23/24/37 (i18n_checker),
AUU-25/38/39 (react_performance_checker).
"""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

i18n = load_audit("i18n_checker")
mobile = load_audit("mobile_audit")
react = load_audit("react_performance_checker")

RN = "import { View, Pressable, ScrollView, FlatList } from 'react-native';\n"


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


class MobileCase(unittest.TestCase):
    def issues(self, code, marker):
        return [text for text in mobile_findings(RN + code).issues if marker in text]

    def warnings(self, code, marker):
        return [text for text in mobile_findings(RN + code).warnings if marker in text]


class TestTokenInAsyncStorage(MobileCase):
    """AUU-01: only what is written decides, not the name of a secure store somewhere in the file."""

    HEAD = "import AsyncStorage from '@react-native-async-storage/async-storage';\n"
    PERSIST = "create(persist((set) => ({ %s: null }), { name: 'x', storage: createJSONStorage(() => AsyncStorage) }));\n"

    def insecure(self, code):
        return len(self.issues(self.HEAD + code, "[Security]"))

    def test_naming_a_secure_store_silences_nothing(self):
        write = "AsyncStorage.setItem('token', token);\n"
        for code in (
            "// TODO: move this to SecureStore\n" + write,
            "/* Keychain */ " + write,
            "const message = 'Keychain is unavailable';\n" + write,
            "import * as SecureStore from 'expo-secure-store';\nSecureStore.setItemAsync('refresh_token', r);\n"
            "AsyncStorage.setItem('access_token', a);\n",
            "if (Platform.OS === 'web') { AsyncStorage.setItem('token', t); } else { SecureStore.setItemAsync('token', t); }\n",
            "SecureStore.setItemAsync('pin', pin);\n" + self.PERSIST % "token",
            "// SecureStore.setItemAsync('token', t)\nconst token = 1;\n" + self.PERSIST % "theme",
            "SecureStore.setItemAsync('pin', p);\nconst config = { key: 'root', storage: AsyncStorage };\nconst init = { token: null };\n",
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 1)

    def test_other_values_next_to_a_secure_store_pass(self):
        for code in (
            "SecureStore.setItemAsync('token', token);\nAsyncStorage.setItem('theme', 'dark');\n",
            "const token = await SecureStore.getItemAsync('token');\n" + self.PERSIST % "theme",
            "await Keychain.setGenericPassword('u', token);\n" + self.PERSIST % "theme",
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 0)

    def test_ciphertext_passes(self):
        for code in (
            "AsyncStorage.setItem('auth_token', encryptedToken);",
            "AsyncStorage.setItem('auth_token', await encrypt(token));",
            "AsyncStorage.setItem(TOKEN_KEY, CryptoJS.AES.encrypt(token, key).toString());",
            "AsyncStorage.setItem('session', JSON.stringify({ accessToken: encrypt(accessToken) }));",
            "AsyncStorage.setItem('auth_token', JSON.stringify(encrypted));",
            "AsyncStorage.multiSet([['auth_token', encrypt(token)], ['theme', 'dark']]);",
            "class LargeSecureStore {\n  async setItem(key: string, value: string) {\n"
            "    const encrypted = await this._encrypt(key, value);\n    await AsyncStorage.setItem(key, encrypted);\n  }\n}\n"
            "createClient(url, anon, { auth: { storage: new LargeSecureStore(), autoRefreshToken: true } });",
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 0)

    def test_the_word_encrypt_is_no_free_pass(self):
        for code in (
            "AsyncStorage.setItem('encrypted_token', token);",
            "AsyncStorage.setItem('token', unencryptedToken);",
            "AsyncStorage.setItem('token', tokenToEncrypt);",
            "AsyncStorage.setItem('token', decipher(blob));",
            "AsyncStorage.setItem('token', secure ? encrypt(token) : token);",
            "AsyncStorage.setItem('auth', JSON.stringify({ token, encrypted: false }));",
            "AsyncStorage.setItem('auth', JSON.stringify({ accessToken: encrypt(a), refreshToken: r }));",
            "AsyncStorage.multiSet([['access_token', encrypt(a)], ['refresh_token', r]]);",
            "AsyncStorage.setItem('token', token); // encrypted",
        ):
            with self.subTest(code):
                self.assertEqual(self.insecure(code), 1)


class TestIndexAsKey(MobileCase):
    """AUU-02 and AUU-35."""

    def index_key(self, code):
        return len(self.issues(code, "Using index as key"))

    def test_the_index_parameter_whatever_its_name(self):
        extractors = ("(item, index) => index.toString()", "(_, i) => String(i)", "(_, index) => index", "(item, i) => `row-${i}`",
                      "(item: Item, i: number): string => { return `${i}`; }", "({ id }, i) => i + ''", "(item, i) => 'row' + i",
                      "(item, i, ) => i.toString()", "function (item, i) { return String(i); }",
                      "(item: Record<string, Row>, i) => (\n  i.toString()\n)")
        for function in extractors:
            for code in (f"<FlatList keyExtractor={{{function}}} />", f"const keyExtractor = {function};\n<FlatList keyExtractor={{keyExtractor}} />",
                         f"const byRow = useCallback({function}, []);\n<FlatList keyExtractor={{byRow}} />"):
                with self.subTest(code):
                    self.assertEqual(self.index_key(code), 1)
        self.assertEqual(self.index_key("function rowKey(item, i) {\n  return String(i);\n}\n<FlatList keyExtractor={rowKey} />"), 1)
        for code in ("{d.map((x, i) => <Text key={i}>a</Text>)}", "{d.map((x, i) => (\n  <Row\n    key={`row-${i}`} />\n))}",
                     "{d.map(function (x, n) { return <Row key={String(n)} />; })}", "{d.map((x, cardIndex) => <Card key={cardIndex} />)}",
                     "{Array.from(items).map((x, i) => <Row key={i} />)}", "{[...Array(d.length)].map((_, i) => <Row key={i} v={d[i]} />)}",
                     "{d.map((x, i, all) => <Row key={'r' + i} />)}", "{d?.flatMap(({ a }: Item, i: number) => [<Row key={i.toString()} />])}"):
            with self.subTest(code):
                self.assertEqual(self.index_key(code), 1)

    def test_a_key_from_the_data_passes(self):
        for code in (
            "<FlatList keyExtractor={(item) => item.id} />",
            "<FlatList keyExtractor={(item, index) => item.id} />",
            "<FlatList keyExtractor={(item, index) => `${item.id}-${index}`} />",
            "<FlatList keyExtractor={(item, i) => item.id + i} />",
            "<FlatList keyExtractor={(item, i) => i + '-' + item.id} />",
            "<FlatList keyExtractor={(item, i) => ids[i]} />",
            "<FlatList keyExtractor={(item) => item.id} getItemLayout={(d, i) => i} />",
            "{d.map((x, i) => <Row key={x.id} testID={`row-${i}`} onPress={() => select(i)} />)}",
            "{d.map(({ id }, i) => <Row key={id} n={i} />)}",
            "{d.map((x, i) => <Row key={`${x.id}-${i}`} />)}",
            "// {d.map((x, i) => <Row key={i} />)}\n",
            "const label = (item, i) => String(i);\n<FlatList keyExtractor={byId} />",
            "{sections.map((s) => s.rows.map((r, i) => <Row key={r.id} n={i} />))}",
            # placeholders of a fixed length have no data to take a key from and never reorder
            "{[...Array(3)].map((_, i) => <Skeleton key={i} />)}",
            "{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} />)}",
            "{new Array(3).fill(0).map((_, i) => <Skeleton key={i} />)}",
        ):
            with self.subTest(code):
                self.assertEqual(self.index_key(code), 0)

    def test_auu35_a_state_that_ends_in_index_is_no_list_index(self):
        for code, count in (("<View key={selectedIndex} />", 0), ("<View key={activeIndex} />", 0), ("<View key={`tab-${currentIndex}`} />", 0),
                            ("<Row key={index} />", 1), ("<Row key={rowIndex} />", 1), ("<Row key={itemIndex} />", 1),
                            ("<Row key={`row-${index}`} />", 1)):
            with self.subTest(code):
                self.assertEqual(self.index_key(code), count)


class TestCommentedCode(MobileCase):
    """AUU-19 and AUU-36."""

    def test_auu19_commented_code_raises_no_issue(self):
        for code in (
            "<Pressable style={styles.tap} />\nconst styles = { tap: { minHeight: 48 /* was height: 20 */ } };",
            "{/* <Pressable style={{ width: 20, height: 20 }} /> */}",
            "<ScrollView>\n  {/* items.map(renderRow) */}\n  <Form />\n</ScrollView>",
            "// Animated.timing(widthAnim, { toValue: 1 })",
        ):
            with self.subTest(code):
                self.assertEqual(mobile_findings(RN + code).issues, [])

    def test_auu36_only_an_import_makes_a_file_mobile(self):
        for code in ("// shared with the react-native app\nexport const A = () => <div>a</div>;\n",
                     "const platform = 'react-native';\n", "// a MaterialApp for the web\nexport const a = 1;\n"):
            with self.subTest(code):
                self.assertEqual(mobile_findings(code).mobile_files, 0)
        code, out = run(mobile, {"src/a.tsx": "// shared with the react-native app\nexport const A = () => <div>a</div>;\n"})
        self.assertEqual(code, 3, out)
        self.assertIn("SKIPPED (no React Native", out)

    def test_auu36_every_form_of_import_counts(self):
        for code in ("import { View } from 'react-native';", "import {\n  View,\n} from \"react-native\";", "import 'react-native-gesture-handler';",
                     "const { View } = require('react-native');", "const rn = await import('react-native');", "export { View } from 'react-native';",
                     "import Animated from 'react-native-reanimated';", "import { useNavigation } from '@react-navigation/native';",
                     "import AsyncStorage from '@react-native-async-storage/async-storage';",
                     "import NetInfo from '@react-native-community/netinfo';", "import { render } from '@testing-library/react-native';"):
            with self.subTest(code):
                self.assertEqual(mobile_findings(code).mobile_files, 1)
        self.assertEqual(mobile_findings("import 'package:flutter/material.dart';\n", "a.dart").mobile_files, 1)

    def test_a_file_that_only_imports_async_storage_is_still_judged(self):
        code = "import AsyncStorage from '@react-native-async-storage/async-storage';\nAsyncStorage.setItem('token', t);\n"
        self.assertEqual(len(mobile_findings(code, "a.ts").issues), 1)


class TestTouchTargets(MobileCase):
    """AUU-20 and SKM-35."""

    def targets(self, code):
        return self.issues(code, "[Touch Target]")

    def test_a_plain_box_named_after_a_button_is_no_target(self):
        for code in (
            "<Pressable style={styles.row}><Text>a</Text><View style={[styles.radioButton, on && styles.radioButtonSelected]} /></Pressable>\n"
            "const styles = { row: { minHeight: 48 }, radioButton: { width: 20, height: 20 }, radioButtonSelected: { width: 12 } };",
            "<Pressable style={styles.row}><View style={styles.radioButton} /></Pressable>\n"
            "const styles = { row: { minHeight: 48 }, radioButton: { width: 20 } };",
            "<View style={styles.buttonContainer}><Pressable style={{ height: 48 }} /></View>\nconst styles = { buttonContainer: { height: 40 } };",
            "<Animated.View style={styles.tabBarButtonDot} />\nconst styles = { tabBarButtonDot: { width: 10 } };",
            "<Pressable hitSlop={12}><View style={styles.closeButton} /></Pressable>\nconst styles = { closeButton: { width: 24 } };",
        ):
            with self.subTest(code):
                self.assertEqual(self.targets(code), [])

    def test_a_box_that_is_the_target_still_fails(self):
        styles = "\nconst styles = { closeButton: { width: 30 } };"
        for code in (
            "<Pressable style={styles.closeButton} />",
            "<TouchableOpacity onPress={() => close()}>\n  <View style={styles.closeButton}><X /></View>\n</TouchableOpacity>",
            "<TouchableWithoutFeedback onPress={close}><View style={styles.closeButton} /></TouchableWithoutFeedback>",
            "<GestureDetector gesture={tap}><Animated.View style={styles.closeButton} /></GestureDetector>",
            "<View {...pan.panHandlers} style={styles.closeButton} />",
            "<View onStartShouldSetResponder={() => true} style={styles.closeButton} />",
            "<Text onPress={close} style={styles.closeButton}>x</Text>",
            "<View style={styles.closeButton} /><AnimatedPressable style={styles.closeButton} />",
            "<Link style={styles.closeButton} />",
            "<Pressable onPress={close}>\n  {({ pressed }) => (\n    <View style={[styles.closeButton, pressed && styles.on]} />\n  )}\n</Pressable>",
            "",  # not used in this file: judged by its name
        ):
            with self.subTest(code):
                self.assertEqual(len(self.targets(code + styles)), 1)

    def test_skm35_44_to_47_is_an_android_warning(self):
        def warned(code, name="a.tsx"):
            found = mobile_findings(RN + code, name)
            self.assertEqual([text for text in found.issues if "[Touch Target]" in text], [])
            return [text for text in found.warnings if "48dp" in text]

        for size in (44, 47):
            found = warned(f"<Pressable style={{{{ width: {size}, height: {size} }}}} />")
            self.assertEqual(len(found), 1, found)
            self.assertIn(f"[Android] a.tsx: Touchable size {size}px", found[0])
        self.assertEqual(warned("<Pressable style={{ width: 48, height: 48 }} />"), [])
        self.assertEqual(warned("<Pressable hitSlop={2} style={{ width: 44, height: 44 }} />"), [])
        self.assertEqual(warned("<View style={{ width: 44 }} />"), [])
        self.assertEqual(warned("<Pressable style={{ width: 44 }} />", "a.ios.tsx"), [])
        failing = mobile_findings(RN + "<Pressable style={{ width: 43 }} />")
        self.assertEqual(len([text for text in failing.issues if "[Touch Target]" in text]), 1)
        self.assertEqual([text for text in failing.warnings if "48dp" in text], [])


class TestEffectsAndLists(MobileCase):
    """AUU-21 and AUU-34."""

    def test_auu21_add_listener_needs_a_cleanup(self):
        for code, count in (
            ("useEffect(() => { Keyboard.addListener('keyboardDidShow', () => {}); }, []);", 1),
            ("useEffect(() => { new NativeEventEmitter(Mod).addListener('x', cb); }, []);", 1),
            ("useEffect(() => { return Keyboard.addListener('keyboardDidShow', cb); }, []);", 1),  # an object, not a function
            ("useEffect(() => DeviceEventEmitter.addListener('x', cb), []);", 1),
            ("useEffect(() => { return navigation.addListener('focus', cb); }, []);", 0),  # returns its unsubscribe function
            ("useEffect(() => navigation.addListener('focus', cb), []);", 0),
            ("useEffect(() => { const s = Keyboard.addListener('x', cb); return () => s.remove(); }, []);", 0),
            ("const go = () => { Keyboard.addListener('x', cb); };\nuseEffect(() => { load(); }, []);", 0),
        ):
            with self.subTest(code):
                self.assertEqual(len(self.issues(code, "[Memory Leak]")), count)

    def test_auu34_a_map_in_a_handler_renders_nothing(self):
        for code, count in (
            ("<ScrollView><Pressable onPress={() => save(items.map(i => i.id))} /></ScrollView>", 0),
            ("<ScrollView\n  onScroll={(e) => { log(xs.map(f)); }}>\n  <Form onSubmit={() => { send({ ids: xs.map(f) }); }} />\n</ScrollView>", 0),
            ("<ScrollView onScroll={(e) => log(e)}>{items.map(i => <Item key={i.id} />)}</ScrollView>", 1),
            ("<ScrollView>{items.map(renderRow)}</ScrollView>", 1),
            ("<ScrollView>\n  {items.map((i) => {\n    return <Item key={i.id} onPress={() => go(i)} />;\n  })}\n</ScrollView>", 1),
        ):
            with self.subTest(code):
                self.assertEqual(len(self.issues(code, "ScrollView with .map()")), count)


class TestMessagesAgreeWithTheSkill(MobileCase):
    """SKM-26 and SKM-34."""

    def test_skm26_sizes_and_backgrounds_the_skill_asks_for(self):
        code = ("const dark = useColorScheme() === 'dark';\nconst s = { title: { fontSize: 34 }, hero: { fontSize: 57 }, "
                "light: { backgroundColor: '#FFFFFF' } };\n")
        found = mobile_findings(RN + code).warnings
        self.assertEqual([text for text in found if "very large" in text or "OLED-optimized" in text], [])
        self.assertEqual(len(self.warnings("const s = { fontSize: 72 };", "very large")), 1)

    def test_skm26_contrast_asks_for_aa(self):
        found = self.warnings("const a = '#EEEEEE'; const b = '#ffffff';", "low contrast")
        self.assertEqual(len(found), 1)
        self.assertIn("AA (4.5:1", found[0])

    def test_skm34_the_system_font_is_not_custom(self):
        for font, count in (("'System'", 0), ('"System"', 0), ("'Inter'", 2), ("'SystemX'", 2)):
            with self.subTest(font):
                self.assertEqual(len(self.warnings(f"const s = {{ fontFamily: {font} }};", "Custom font without")), count)
        self.assertEqual(len(self.warnings("const s = { a: { fontFamily: 'System' }, b: { fontFamily: 'Inter' } };", "Custom font without")), 2)


class TestI18nLocales(unittest.TestCase):
    def audit(self, files):
        code, out = run(i18n, files, "--json")
        report = json.loads(out)["locale_check"]
        return code, report["languages"], [f"{item['file']}: {item['issue']}" for item in report["issues"]], report["notes"]

    def test_auu22_the_language_next_to_another_name(self):
        for en, pt, language in (("src/i18n/messages.en.json", "src/i18n/messages.pt.json", "pt"),
                                 ("locales/en.common.json", "locales/pt.common.json", "pt"),
                                 ("locales/translation_en.json", "locales/translation_pt_BR.json", "pt_BR"),
                                 ("locales/my_app_en.json", "locales/my_app_pt.json", "pt"),
                                 ("locales/messages-en.json", "locales/messages-pt-BR.json", "pt-BR"),
                                 ("locales/en/home.en.json", "locales/pt/home.pt.json", "pt")):
            with self.subTest(en):
                code, languages, issues, _ = self.audit({en: {"a": "1", "b": "2"}, pt: {"a": "1"}})
                self.assertEqual((code, languages), (1, ["en", language]))
                self.assertEqual(len(issues), 1)
                self.assertIn("Missing 1 key(s) present in en: b", issues[0])
                self.assertEqual(self.audit({en: {"a": "1"}, pt: {"a": "1"}})[0], 0)

    def test_auu22_two_namespaces_are_not_two_languages(self):
        code, languages, issues, _ = self.audit({f"locales/{name}.json": {"a": "x"} for name in ("home.en", "shop.en", "home.pt", "shop.pt")})
        self.assertEqual((code, languages, issues), (0, ["en", "pt"], []))

    def test_auu22_a_source_file_without_a_code_is_noted_not_compared(self):
        files = {"src/locale/messages.json": {"a": "1", "b": "2"}, "src/locale/messages.fr.json": {"a": "1", "b": "2"},
                 "src/locale/messages.de.json": {"a": "1", "b": "2"}}
        code, languages, issues, notes = self.audit(files)
        self.assertEqual((code, languages, issues), (0, ["de", "fr"], []))
        self.assertEqual(notes, ["SKIPPED (no locale code in the name, not compared: locale/messages)"])

    def test_auu22_languages_named_by_a_folder_are_still_compared(self):
        code, languages, issues, notes = self.audit({"i18n/english/app.json": {"a": "1", "b": "2"}, "i18n/spanish/app.json": {"a": "1"}})
        self.assertEqual((code, languages, len(issues), notes), (1, ["english", "spanish"], 1, []))

    def test_auu22_a_word_that_is_also_a_code_is_no_language(self):
        files = {f"i18n/{folder}/{name}.json": {"a": "1", "b": "2"} for folder in ("english", "spanish") for name in ("app", "how-to")}
        self.assertEqual(self.audit(files)[:3], (0, ["english", "spanish"], []))
        code, languages, issues, _ = self.audit({**files, "i18n/spanish/how-to.json": {"a": "1"}})
        self.assertEqual((code, languages, len(issues)), (1, ["english", "spanish"], 1))
        self.assertEqual(self.audit({"locales/messages.en.json": {"a": "1"}, "locales/how_to.json": {"b": "1"}})[:3], (0, ["en"], []))

    def test_auu24_a_regional_variant_holds_only_the_differences(self):
        for files in ({"locales/en.json": {"color": "a", "save": "b"}, "locales/en-GB.json": {"color": "c"}},
                      {"locales/en.json": {"a": "1", "b": "2"}, "locales/pt.json": {"a": "1", "b": "2"}, "locales/pt_BR.json": {}},
                      {"locales/en/x.json": {"a": "1"}, "locales/zh-Hant/x.json": {"a": "1"}, "locales/zh-Hant-HK/y.json": {}}):
            with self.subTest(files):
                code, _, issues, notes = self.audit(files)
                self.assertEqual((code, issues), (0, []))
                self.assertEqual(len(notes), 1)
                self.assertIn("fall back to", notes[0])

    def test_auu24_what_no_parent_has_is_missing(self):
        code, _, issues, _ = self.audit({"locales/en.json": {"a": "1", "b": "2"}, "locales/pt-BR.json": {"a": "1"}})
        self.assertEqual((code, issues), (1, ["locales [pt-BR]: Missing 1 key(s) present in en: b"]))
        code, _, issues, _ = self.audit({"locales/en.json": {"a": "1", "b": "2"}, "locales/pt.json": {"a": "1"}, "locales/pt-BR.json": {}})
        self.assertEqual((code, len(issues)), (1, 2))
        # the extra keys of the parent are reported once
        issues = self.audit({"locales/en.json": {"a": "1"}, "locales/pt.json": {"a": "1", "z": "1"}, "locales/pt-BR.json": {}})[2]
        self.assertEqual(issues, ["locales [pt]: Has 1 extra key(s) not in en"])


class TestI18nHardCodedText(unittest.TestCase):
    def texts(self, content, name="a.tsx"):
        out = run(i18n, {name: content}, "--strict", "--json")[1]
        return [(item["line"], item["text"]) for item in json.loads(out)["code_check"]["issues"]]

    HOOK = "const { t } = useTranslation();\n"

    def test_auu23_a_half_translated_file_is_read(self):
        code = self.HOOK + "<h1>{t('title')}</h1>\n<button>Delete your account</button>\n"
        self.assertEqual(self.texts(code), [(3, "Delete your account")])
        self.assertEqual(self.texts("<h1>{{ $t('title') }}</h1>\n<p>Delete your account</p>\n", "a.vue"), [(2, "Delete your account")])

    def test_auu23_the_text_of_trans_is_a_message(self):
        for code in ("<Trans>Hello world</Trans>", "<Trans i18nKey=\"a\" components={{ b: <b /> }}>\n  Hello <b>Dear friend</b>\n</Trans>"):
            with self.subTest(code):
                self.assertEqual(self.texts(self.HOOK + code + "\n<p>Still fixed</p>")[-1][1], "Still fixed")
                self.assertEqual(len(self.texts(self.HOOK + code + "\n<p>Still fixed</p>")), 1)
        self.assertEqual(self.texts(self.HOOK + '<Trans i18nKey="a" />\n<p>Still fixed</p>\n<Trans>Hello world</Trans>'), [(3, "Still fixed")])
        self.assertEqual(self.texts(self.HOOK + "<Transition><p>Still fixed</p></Transition>"), [(2, "Still fixed")])

    def test_auu23_commented_code_is_not_ui_text(self):
        self.assertEqual(self.texts(self.HOOK + "{/* <button>Delete your account</button> */}\n"), [])

    def test_auu37_messages_labels_and_numbers_are_text(self):
        for text in ("Error saving your profile", "Warning: this cannot be undone", "Your e-mail:", "Save (draft)", "Step 1 of 3",
                     "Terms &amp; conditions"):
            with self.subTest(text):
                self.assertEqual(self.texts(f"<p>{text}</p>"), [(1, text)])
                self.assertEqual(self.texts(f'<input placeholder="{text}" />'), [(1, text)])

    def test_auu37_code_is_not_text(self):
        for code in ("<p>Error</p>", '<Alert title="Warning" />', "const a: Promise<Foo> = load(b);\nreturn <p>{a}</p>;",
                     "const [a] = useState<Foo>(new Map());\nreturn (<b>{a}</b>);", "{n > Limit && ok(1) && (<b>{n}</b>)}",
                     "<b>{xs.map((x): Foo => Bar(x))}</b>", "<a>https://example.com</a>"):
            with self.subTest(code):
                self.assertEqual(self.texts(code), [])


class TestReact(unittest.TestCase):
    PACKAGE = {"dependencies": {"react": "19.0.0"}}

    def warnings(self, files, marker):
        with TempProject() as project:
            for name, content in {"package.json": json.dumps(self.PACKAGE), **files}.items():
                project.write(name, content)
            checker = react.PerformanceChecker(str(project.root))
            with mock.patch("sys.stdout"):
                checker.run()
        return [item["issue"] for item in checker.warnings if marker in item["issue"]]

    def test_auu25_no_source_file_is_skipped(self):
        for files in ({}, {"src/app.py": "x = 1\n", "frontend/App.tsx": "export const a = 1;\n"}):
            with self.subTest(files):
                code, out = run(react, {"package.json": self.PACKAGE, **files})
                self.assertEqual(code, 3, out)
                self.assertIn("\nSKIPPED (no .ts, .tsx, .js or .jsx source file in ", "\n" + out)
                self.assertNotIn("SUCCESS", out)
                self.assertNotIn("not a React project", out)
        self.assertEqual(run(react, {"package.json": self.PACKAGE, "src/a.ts": "export const a = 1;\n"})[0], 0)

    def test_auu38_a_fetch_outside_the_effect(self):
        head = "import { useEffect } from 'react';\n"
        for code, count in (
            ("<button onClick={() => fetch('/x')} />", 0),
            ("useEffect(() => { focus(); }, []);\nconst save = () => fetch('/x');", 0),
            ("useEffect(() => {\n  // fetch('/x')\n  log('fetch(');\n}, []);", 0),
            ("useEffect(() => { fetch('/x').then(set); }, []);", 1),
            ("React.useEffect(() => { (async () => { set(await fetch('/x')); })(); }, []);", 1),
            # a function of the file that the effect calls or is given
            ("const load = async () => {\n  set(await fetch('/x'));\n};\nuseEffect(() => { load(); }, []);", 1),
            ("const load = useCallback(async () => {\n  await fetch('/x');\n}, []);\nuseEffect(() => { load(); }, [load]);", 1),
            ("useEffect(() => { load(); }, []);\nasync function load() {\n  await fetch('/x');\n}", 1),
            ("function load() {\n  fetch('/x');\n}\nuseEffect(load, []);", 1),
            ("const load = () => {\n  focus();\n};\nconst save = () => fetch('/x');\nuseEffect(() => { load(); }, []);", 0),
            ("const load = useCallback(() => { focus() }, [])\nconst save = () => fetch('/x')\nuseEffect(() => { load() }, [load])", 0),
            ("const load = () =>\n  fetch('/x')\nuseEffect(() => { load() }, [])", 1),
        ):
            with self.subTest(code):
                self.assertEqual(len(self.warnings({"src/a.tsx": head + code}, "useEffect")), count)

    BIG = "export const x = 1;\n" + "// filler\n" * 1200

    def test_auu39_every_name_of_the_import_counts(self):
        for statement in ("import { Header, Chart } from './Chart';", "import { Chart } from './Chart';", "import Chart from '@/ui/Chart';",
                          "import Page, { Chart } from './charts';", "import {\n  Header,\n  Chart as C,\n} from \"./Chart\";",
                          "import * as Chart from './Chart';", "import Chart from 'components/Chart';",
                          "import { type Props, Chart } from './Chart'"):
            with self.subTest(statement):
                self.assertEqual(self.warnings({"src/a.tsx": statement, "src/ui/Chart.tsx": self.BIG}, "statically"),
                                 ["Large component Chart imported statically"])

    def test_auu39_types_packages_and_comments_do_not(self):
        big = {"src/ui/Chart.tsx": self.BIG, "src/type.ts": self.BIG, "src/ui/Tooltip.tsx": self.BIG}
        for statement in ("import type { X } from './type';", "import type Chart from './Chart';", "import { type Chart, x } from './x';",
                          "import { LineChart, Tooltip } from 'recharts';", "// import Chart from './Chart';\n"):
            with self.subTest(statement):
                self.assertEqual(self.warnings({"src/a.tsx": statement, **big}, "statically"), [])


class TestLinearTime(unittest.TestCase):
    def test_repeated_openings(self):
        for unit in ("d.map((x, i) => <A key={i} ", "keyExtractor = (a, b) => ", "<ScrollView onPress={() => a.map(", "import a b c ",
                     "const a b c ", "AsyncStorage.setItem('token', encrypt(", "useEffect(load, "):
            source = "import 'react-native';" + unit * (60_000 // len(unit))
            with self.subTest(unit), TempProject() as project:
                path = project.write("src/a.tsx", source)
                project.write("package.json", json.dumps(TestReact.PACKAGE))
                project.write("src/Big.tsx", TestReact.BIG)
                started = time.monotonic()
                mobile.MobileAuditor().audit_file(str(path))
                run_main(react, [str(project.root)])
                run_main(i18n, [str(project.root), "--strict"])
                # Under 0.5 s here. In quadratic time it was 9 s, and over 30 s on a slow CI machine.
                self.assertLess(time.monotonic() - started, 5)

    def test_a_statement_ends_where_the_next_one_starts(self):
        # Without a semicolon, the first ``import`` or ``const`` used to take the statements after it with it.
        animated = "Animated.timing(v, { toValue: 1 }).start();\n"
        for before in ("", "// import from\n", "import './side'\n", "let count: number\n", "import a\n"):
            with self.subTest(before):
                source = before + "const { Animated } = require('react-native')\n" + animated
                self.assertTrue(mobile.uses_react_native_animated(source, source))
                source = before + "import Animated from 'react-native-reanimated'\n" + animated
                self.assertFalse(mobile.uses_react_native_animated(source, source))
                self.assertEqual(react.LOCAL_IMPORT.findall(before + "import { a } from './ui'\n"), ["./ui"])
                self.assertEqual(react.LOCAL_IMPORT.findall(before + "import type { A } from './ui'\n"), [])

    def test_effects_around_a_call_that_is_never_closed(self):
        leak = "useEffect(() => { AppState.addEventListener('change', f) }, [])\n"
        clean = "useEffect(() => { const s = x.addListener(f); return () => s.remove() }, [])\n"
        for code, expected in ((leak, True), (clean, False), (") " + leak, True), (clean + leak, True),
                               ("useEffect(load, " + leak, True), ("useEffect(load, " + clean, False),
                               ("useEffect(load, useEffect(load, ", False), (leak + "useEffect(load, ", True),
                               ("useEffect(load, [])\n" + leak, True)):
            with self.subTest(code):
                self.assertIs(mobile.has_leaking_effect(code), expected)


if __name__ == "__main__":
    unittest.main()
