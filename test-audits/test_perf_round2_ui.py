"""Round 2 of the performance pass, interface audits: a faster audit reports what the slower one reported.

What the first round changed and a differential run against the audits of before caught:

* R4-1 react_performance_checker read the waterfalls, the barrel imports and the ``<img>`` hint in a text without
  comments made by ``mask_source``, which knows no JSX: ``<p>src/* files</p>`` blanked the rest of the file and
  ``<p>a // b</p>`` the rest of the line.
* R4-2 i18n_checker and schema_validator read a Latin-1 byte as U+FFFD, which is no letter: the text or the model
  around it was not read. UTF-16 and a byte order mark are still decoded.
* R4-3 ux_audit took the strings out of ``console``/``logger`` calls of a scroll handler, and with them the code in
  ``${...}`` of a template literal.
* ux_audit read fonts, ``will-change`` and the throttle of a scroll handler without comments: a ``/*`` in the text
  of a page hid the styles and scripts up to the next ``*/``.
* accessibility_checker looked for the skip link and the native navigation in another text than before, and a
  FAIL became a PASS.
* lighthouse_audit: a report with ``runtimeError`` or ``audits`` of an unexpected type passed, and a judged report
  was SKIPPED when stderr named a missing Chrome.
* playwright_runner: the watchdog and the DevTools sessions leave no thread and stop nothing after a cancel.
"""
from __future__ import annotations

import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

accessibility_checker = load_audit("accessibility_checker")
common = load_audit("audit_common")
i18n_checker = load_audit("i18n_checker")
lighthouse = load_audit("lighthouse_audit")
playwright = load_audit("playwright_runner")
react_performance_checker = load_audit("react_performance_checker")
schema_validator = load_audit("schema_validator")
ux_audit = load_audit("ux_audit")

URL = "http://localhost:9/"
NEXT = json.dumps({"dependencies": {"next": "16.0.0", "react": "19.0.0"}})


def react_findings(project) -> tuple[set, set]:
    """(file: issue of every warning, the same of every hint) of the React audit of ``project``."""
    checker = react_performance_checker.PerformanceChecker(str(project.root))
    with mock.patch("builtins.print"):
        checker.run()
    return ({f"{one['file']}: {one['issue']}" for one in checker.warnings},
            {f"{one['file']}: {one['issue']}" for one in checker.info})


class ReactPerformanceReadsJsxText(unittest.TestCase):
    """R4-1."""

    def test_a_comment_mark_in_jsx_text_hides_no_code(self):
        with TempProject() as project:
            project.write("package.json", NEXT)
            project.write("components/index.ts", "export * from './A'\nexport * from './B'\n")
            project.write("components/A.tsx", "export const A = () => null\n")
            project.write("components/B.tsx", "export const B = () => null\n")
            project.write("app/waterfall/page.tsx",
                          "export function Hint() { return <p>src/* files</p> }\n"
                          "export async function load() {\n  const a = await getA()\n  const b = await getB()\n  return [a, b]\n}\n")
            project.write("app/image/page.tsx",
                          "export default function Page() {\n  return <p>use // here <img src=\"/photo.jpg\" /></p>\n}\n")
            project.write("app/barrel/page.tsx",
                          "export const hint = <p>glob a /* b</p>\nimport { A } from '../../components'\n"
                          "export default function Page() { return <A /> }\n")
            project.write("app/url/page.tsx",
                          "export const docs = <a href=\"x\">see // docs</a>\n"
                          "export async function both() {\n  const a = await one() // first\n  const b = await two()\n}\n")
            warnings, hints = react_findings(project)
        waterfall = "Consecutive awaits (possible waterfall; fine if the second depends on the first)"
        self.assertIn(f"app/waterfall/page.tsx: {waterfall}", warnings)
        self.assertIn(f"app/url/page.tsx: {waterfall}", warnings)
        self.assertIn("app/barrel/page.tsx: Potential barrel imports detected", warnings)
        self.assertIn("app/image/page.tsx: Using <img> instead of next/image", hints)

    def test_the_quick_checks_before_a_regex_change_no_result(self):
        with TempProject() as project:
            project.write("package.json", NEXT)
            project.write("app/page.tsx", "export default function Page() { return <p>nothing to wait for</p> }\n")
            project.write("app/lib.ts", "export const importantValue = 1\n")
            warnings, hints = react_findings(project)
        self.assertEqual((warnings, hints), (set(), set()))

    def test_an_index_with_one_module_is_no_barrel_and_the_answer_is_kept_per_folder(self):
        with TempProject() as project:
            project.write("package.json", NEXT)
            project.write("ui/index.ts", "export * from './Button'\n")
            project.write("ui/Button.tsx", "export const Button = () => null\n")
            project.write("kit/index.ts", "export * from './A'\nexport { B } from './B'\n")
            for name in ("one", "two"):
                project.write(f"app/{name}.tsx", "import { Button } from '../ui'\nexport const X = () => <Button />\n")
                project.write(f"app/{name}-kit.tsx", "import { A } from '../kit'\nexport const Y = () => <A />\n")
            warnings, _ = react_findings(project)
        self.assertEqual(warnings, {"app/one-kit.tsx: Potential barrel imports detected",
                                    "app/two-kit.tsx: Potential barrel imports detected"})


class Latin1TextIsStillRead(unittest.TestCase):
    """R4-2."""

    def test_schema_with_a_latin1_byte_in_a_model_name(self):
        with TempProject() as project:
            schema = project.root / "prisma" / "schema.prisma"
            schema.parent.mkdir()
            schema.write_bytes(b"model Caf\xe9 {\n  id Int @id\n  userId Int\n}\n// \xe1\n")
            issues = schema_validator.validate_prisma_schema(schema)
        self.assertEqual(issues, ["Model 'Caf' missing createdAt field (recommended)",
                                  "Consider adding @@index([userId]) for better query performance in Caf"])

    def test_schema_in_utf16_or_with_a_byte_order_mark_is_decoded(self):
        text = "model user {\n  id Int @id\n  createdAt DateTime\n}\n"
        for encoding in ("utf-16", "utf-8-sig", "utf-8"):
            with self.subTest(encoding), TempProject() as project:
                schema = project.root / "schema.prisma"
                schema.write_bytes(text.encode(encoding))
                self.assertEqual(schema_validator.validate_prisma_schema(schema), ["Model 'user' should be PascalCase"])

    def hardcoded(self, data: bytes) -> list[str]:
        with TempProject() as project:
            page = project.root / "src" / "Page.tsx"
            page.parent.mkdir()
            page.write_bytes(data)
            report = i18n_checker.check_hardcoded_strings(project.root, [page], True)
        return [issue["text"] for issue in report["issues"]]

    def test_jsx_text_with_latin1_bytes_is_a_finding(self):
        source = "export default function Page() {\n  return <p>Olá, você está aí hoje</p>\n}\n"
        found = self.hardcoded(source.encode("latin-1"))
        self.assertEqual(len(found), 1, found)
        self.assertNotIn("\ufffd", found[0])
        self.assertTrue(found[0].startswith("Ol, voc est a"), found)

    def test_jsx_text_in_utf16_is_a_finding(self):
        source = "export default function Page() {\n  return <p>Welcome back to the store</p>\n}\n"
        for encoding in ("utf-16", "utf-8-sig", "utf-8"):
            with self.subTest(encoding):
                self.assertEqual(self.hardcoded(source.encode(encoding)), ["Welcome back to the store"])

    def test_the_setup_is_found_in_a_latin1_file(self):
        with TempProject() as project:
            page = project.root / "src" / "Page.tsx"
            page.parent.mkdir()
            page.write_bytes("// café\nconst { t } = useTranslation()\n".encode("latin-1"))
            self.assertTrue(i18n_checker.project_uses_i18n(project.root, [page], []))


def ux_issues(name: str, source: str) -> list[str]:
    with TempProject() as project:
        page = project.write(name, source)
        auditor = ux_audit.UXAuditor(root=str(project.root))
        auditor.audit_file(str(page))
        return auditor.issues


SCROLL_WRITE = "Scroll handler animating layout properties"


class ScrollHandlerLogStrings(unittest.TestCase):
    """R4-3."""

    def handler(self, body: str) -> bool:
        issues = ux_issues("App.tsx", f"export function App() {{\n  window.addEventListener('scroll', () => {{ {body} }})\n  return null\n}}\n")
        return any(SCROLL_WRITE in issue for issue in issues)

    def test_code_in_a_template_substitution_of_a_log_call_writes(self):
        self.assertTrue(self.handler("logger.info(`top: ${el.style.top = y}`)"))
        self.assertTrue(self.handler("console.debug(`w ${bar.style.setProperty('width', w)}`)"))

    def test_code_after_a_log_string_with_an_open_parenthesis_writes(self):
        self.assertTrue(self.handler('console.log("(x"); const { style } = bar; style["left"] = x; done()'))
        self.assertTrue(self.handler('console.log("(x"); bar.style.width = x + "px"; done()'))

    def test_a_write_next_to_a_log_call_writes(self):
        self.assertTrue(self.handler('console.log("moved"); bar.style.width = x + "px"'))

    def test_the_text_of_a_log_string_writes_nothing(self):
        self.assertFalse(self.handler('console.log("bar.style.width = 1")'))
        self.assertFalse(self.handler("logger.warn('el.style.top = 0 was skipped', reason)"))


class CommentsOfFontsAndWillChange(unittest.TestCase):
    """What a comment mark in the text of a page must not hide, and what a real comment still hides."""

    PAGE = ("<template>\n<p>a /* b</p>\n</template>\n<script setup>\n{script}\n</script>\n"
            "<style scoped>\n{style}\n.t::after{{content:\"*/\"}}\n</style>\n")

    def test_text_with_a_comment_mark_hides_no_style(self):
        issues = ux_issues("V.vue", self.PAGE.format(script="const a = 1", style=".s{will-change: left}"))
        self.assertTrue(any("will-change on 'left'" in issue for issue in issues), issues)
        fonts = "h1{font-family: Inter}\np{font-family: Roboto}\ni{font-family: Lato}\nb{font-family: Poppins}"
        issues = ux_issues("V.vue", self.PAGE.format(script="const a = 1", style=fonts))
        self.assertTrue(any("4 font families detected" in issue for issue in issues), issues)

    def test_text_with_a_comment_mark_hides_no_scroll_handler(self):
        script = "window.addEventListener('scroll', () => { const progress = window.scrollY / total; draw(progress) })"
        issues = ux_issues("index.html", f"<html><body>\n<p>a /* b</p>\n<script>{script}</script>\n<p>5 */ 3</p>\n</body></html>\n")
        self.assertTrue(any("Scroll-driven animation without throttling" in issue for issue in issues), issues)

    def test_a_commented_out_rule_is_not_counted(self):
        issues = ux_issues("a.css", "/* .c{will-change: top} */\n/* h1{font-family: A} p{font-family: B} */\n"
                                    "/* i{font-family: C} b{font-family: D} */\n.d{color: red}\n")
        self.assertEqual([issue for issue in issues if "will-change" in issue or "font families" in issue], [])

    def test_a_commented_out_throttle_does_not_count_as_one(self):
        script = ("// requestAnimationFrame(draw)\n"
                  "window.addEventListener('scroll', () => { const progress = window.scrollY / total; draw(progress) })")
        issues = ux_issues("page.js", f"export const P = () => <div />\n{script}\n")
        self.assertTrue(any("Scroll-driven animation without throttling" in issue for issue in issues), issues)

    def test_the_spans_of_strip_comments_are_those_it_blanked(self):
        source = "a /* one */ b // two\n<!-- three --> `x /* four */ y` c\n"
        spans: list = []
        stripped = accessibility_checker.strip_comments(source, spans=spans)
        self.assertEqual(stripped, accessibility_checker.strip_comments(source))
        self.assertEqual([source[start:end] for start, end in spans], ["/* one */", "// two", "/* four */"])
        self.assertTrue(all(not stripped[start:end].strip() for start, end in spans))
        self.assertEqual(len(stripped), len(source))

    def test_only_a_comment_with_a_tag_is_read_again(self):
        source = "/* a */ x /* <b> */ y // <i>\n"
        spans: list = []
        stripped = accessibility_checker.strip_comments(source, spans=spans)
        self.assertEqual(ux_audit.with_markup_comments(source, stripped, spans), "        x /* <b> */ y // <i>\n")
        self.assertIs(ux_audit.with_markup_comments("/* a */ x", "        x", [(0, 7)]), "        x")


class SkipLinkIsJudgedAsBefore(unittest.TestCase):
    PAGE = "export default function P(){ return (<html lang=\"en\"><body>%s<Header /><main>x</main></body></html>) }\n"

    def audit(self, files: dict) -> tuple:
        with TempProject() as project:
            for name, source in files.items():
                project.write(name, source)
            code, out = run_main(accessibility_checker, [str(project.root)])
        return code, accessibility_checker.SKIP_LINK_ISSUE in out

    def test_a_link_after_two_slashes_in_a_page_is_no_skip_link_for_the_other_files(self):
        skip = "<html lang=\"en\"><body>\n// <a href=\"#main\">Skip to content</a>\n<main id=\"main\">x</main></body></html>\n"
        self.assertEqual(self.audit({"skip.html": skip, "Page.tsx": self.PAGE % ""}), (1, True))

    def test_a_file_with_a_nav_in_a_comment_keeps_its_issue(self):
        skip = "<html lang=\"en\"><body><a href=\"#main\">Skip to content</a><main id=\"main\">x</main></body></html>\n"
        self.assertEqual(self.audit({"skip.html": skip, "Page.tsx": self.PAGE % "{/* <nav> */}"}), (1, True))

    def test_a_component_may_render_the_link_that_another_file_holds(self):
        skip = "<html lang=\"en\"><body><a href=\"#main\">Skip to content</a><main id=\"main\">x</main></body></html>\n"
        self.assertEqual(self.audit({"skip.html": skip, "Page.tsx": self.PAGE % ""}), (0, False))


GOOD = {"performance": 0.9, "accessibility": 0.9, "best-practices": 0.9, "seo": 0.9}
NO_CHROME = "Runtime error encountered: No Chrome installations found."


class LighthouseReportIsNeverAPassByMistake(unittest.TestCase):
    def audit(self, text=None, returncode=0, stderr="", scores=None, **parts):
        """``text``: the JSON that the CLI writes (None: nothing, unless ``scores``); ``parts``: keys added to a report with ``scores``."""
        if scores is not None:
            text = json.dumps({"categories": {name: {"score": value} for name, value in scores.items()},
                               "audits": {"largest-contentful-paint": {"numericValue": 1234.5}}, **parts})

        def cli(command, **kwargs):
            target = next(part for part in command if part.startswith("--output-path=")).split("=", 1)[1]
            if text is not None:
                Path(target).write_text(text, encoding="utf-8")
            return common.CommandResult(returncode, "", stderr, False)

        with mock.patch.object(lighthouse, "which", return_value="/fake/lighthouse"), \
                mock.patch.object(lighthouse, "run_external", side_effect=cli):
            code, out = run_main(lighthouse, [URL])
        data = json.loads(out)
        return code, data["status"], data.get("passed")

    def test_no_chrome_without_a_report_is_skipped(self):
        self.assertEqual(self.audit(returncode=1, stderr=NO_CHROME), (3, "skipped", None))

    def test_a_report_is_judged_whatever_stderr_says(self):
        self.assertEqual(self.audit(scores=dict(GOOD, accessibility=0.1), returncode=1, stderr=NO_CHROME), (1, "success", False))
        self.assertEqual(self.audit(scores=GOOD, returncode=1, stderr=NO_CHROME), (0, "success", True))

    def test_a_runtime_error_of_any_type_is_an_error(self):
        for value in ({"code": "NO_FCP", "message": "no paint"}, "the page crashed", ["x"], 1):
            with self.subTest(value=value):
                self.assertEqual(self.audit(scores=GOOD, runtimeError=value), (1, "error", False))
        self.assertEqual(self.audit(scores=GOOD, runtimeError={}), (0, "success", True))

    def test_a_report_that_cannot_be_read_is_an_error(self):
        for text in ("[]", '"x"', "null", "3", "{not json", ""):
            with self.subTest(text=text):
                self.assertEqual(self.audit(text=text), (1, "error", False))
        good = {"categories": {name: {"score": value} for name, value in GOOD.items()}, "audits": {}}
        for part, value in (("audits", [1]), ("audits", None), ("audits", {"largest-contentful-paint": [1]}),
                            ("categories", [1]), ("categories", None), ("categories", dict(good["categories"], seo="x"))):
            with self.subTest(part=part, value=value):
                self.assertEqual(self.audit(text=json.dumps(dict(good, **{part: value}))), (1, "error", False))
        self.assertEqual(self.audit(text=json.dumps(good)), (0, "success", True))

    def test_a_category_without_a_score_is_an_error_with_odd_audit_references(self):
        categories = dict({name: {"score": value} for name, value in GOOD.items()}, seo={"score": None, "auditRefs": "abc"})
        self.assertEqual(self.audit(text=json.dumps({"categories": categories, "audits": {}})), (1, "error", False))
        categories["seo"] = {"score": None, "auditRefs": [{"id": "a"}, "junk"]}
        report = {"categories": categories, "audits": {"a": {"id": "a", "scoreDisplayMode": "error", "errorMessage": "E"}}}
        self.assertEqual(self.audit(text=json.dumps(report)), (1, "error", False))


def timers() -> list:
    return [thread for thread in threading.enumerate() if isinstance(thread, threading.Timer)]


class PlaywrightWatchdogAndSessions(unittest.TestCase):
    def setUp(self):
        self.before = set(timers())

    def assert_no_timer_left(self):
        for thread in set(timers()) - self.before:
            thread.join(5)
            self.assertFalse(thread.is_alive(), "a watchdog timer is still running")

    def test_a_canceled_watchdog_stops_nothing(self):
        with mock.patch.object(playwright, "kill_pid_tree") as kill:
            dog = playwright.Watchdog(4321, 0.05)
            dog.cancel()
            time.sleep(0.2)
            dog.stop()  # the timer had already started its function when the cancel came
        kill.assert_not_called()
        self.assertFalse(dog.fired)
        self.assert_no_timer_left()

    def test_a_watchdog_that_fires_stops_the_tree_once(self):
        with mock.patch.object(playwright, "kill_pid_tree") as kill:
            dog = playwright.Watchdog(4321, 0.01)
            dog.timer.join(5)
            dog.cancel()
        kill.assert_called_once_with(4321)
        self.assertTrue(dog.fired)
        self.assert_no_timer_left()

    def test_cancel_and_fire_at_the_same_time(self):
        """Whatever wins, ``fired`` says whether the browser was stopped."""
        with mock.patch.object(playwright, "kill_pid_tree") as kill:
            dogs = []
            for number in range(200):
                dog = playwright.Watchdog(number, 0.001)
                if number % 2:
                    time.sleep(0.001)
                dog.cancel()
                dogs.append(dog)
            for dog in dogs:
                dog.timer.join(5)
        self.assertEqual(sorted(call.args[0] for call in kill.call_args_list), [dog.pid for dog in dogs if dog.fired])
        self.assert_no_timer_left()

    def test_the_session_that_asks_for_the_process_is_detached(self):
        browser = mock.MagicMock()
        session = browser.new_browser_cdp_session.return_value
        session.send.return_value = {"processInfo": [{"type": "renderer", "id": 1}, {"type": "browser", "id": 77}]}
        self.assertEqual(playwright.browser_process(browser), 77)
        session.detach.assert_called_once_with()
        session.detach.side_effect = RuntimeError("Target closed")
        self.assertEqual(playwright.browser_process(browser), 77)
        session.send.side_effect = RuntimeError("no such domain")
        self.assertIsNone(playwright.browser_process(browser))
        browser.new_browser_cdp_session.side_effect = RuntimeError("not Chromium")
        self.assertIsNone(playwright.browser_process(browser))

    def test_the_session_of_axe_is_detached_and_a_failure_of_that_changes_nothing(self):
        context, page = mock.MagicMock(), mock.MagicMock()
        session = context.new_cdp_session.return_value
        session.send.return_value = {"result": {"value": {"version": "9", "violations": []}}}
        ran = {"status": "ran", "version": "9", "warnings": []}
        self.assertEqual(playwright.run_axe(context, page, "axe = 1"), ran)
        session.detach.assert_called_once_with()
        session.detach.side_effect = RuntimeError("Target closed")
        self.assertEqual(playwright.run_axe(context, page, "axe = 1"), ran)
        session.send.side_effect = RuntimeError("Target closed\nmore")
        self.assertEqual(playwright.run_axe(context, page, "axe = 1"), {"status": "skipped", "reason": "Target closed"})
        self.assertEqual(session.detach.call_count, 3)

    def smoke(self, page, *argv):
        browser = mock.MagicMock()
        browser.new_browser_cdp_session.return_value.send.return_value = {"processInfo": [{"type": "browser", "id": 4321}]}
        browser.new_context.return_value.new_page.return_value = page
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser):
            code, out = run_main(playwright, [URL, "--no-external-tools", *argv])
        return code, json.loads(out)

    def page(self, evaluate):
        page = mock.MagicMock(url=URL)
        page.goto.return_value = mock.Mock(status=200, headers={"content-type": "text/html"})
        page.title.return_value = "Home"
        page.evaluate.side_effect = evaluate
        page.locator.return_value.count.return_value = 1
        return page

    def test_a_page_that_stops_answering_is_an_error_and_leaves_no_thread(self):
        stopped = threading.Event()

        def evaluate(script):
            if not stopped.wait(20):  # what a page that never yields does to the call, until its browser is stopped
                raise AssertionError("the watchdog did not stop the browser")
            raise RuntimeError("Target page, context or browser has been closed")

        with mock.patch.object(playwright, "kill_pid_tree", side_effect=lambda pid: stopped.set()) as kill, \
                mock.patch.object(playwright, "PAGE_GRACE_SECONDS", 0):
            code, result = self.smoke(self.page(evaluate), "--timeout-ms", "300")
        kill.assert_called_once_with(4321)
        self.assertEqual((code, result["status"], result["passed"]), (1, "error", False))
        self.assertIn("the page stopped answering", result["error"])
        self.assert_no_timer_left()

    def test_a_page_that_answers_passes_and_leaves_no_thread(self):
        counted = {"images_total": 0, "images_without_alt": 0, "buttons_without_name": 0, "links_without_name": 0,
                   "inputs_without_label": 0, "h1_count": 1, "interactive_count": 0}
        with mock.patch.object(playwright, "kill_pid_tree") as kill:
            code, result = self.smoke(self.page(lambda script: {} if "getEntriesByType" in script else counted))
        kill.assert_not_called()
        self.assertEqual((code, result["status"], result["passed"]), (0, "success", True))
        self.assert_no_timer_left()

    def test_a_detach_that_never_returns_ends_with_the_watchdog_of_axe(self):
        stopped = threading.Event()
        counted = {"images_total": 0, "images_without_alt": 0, "buttons_without_name": 0, "links_without_name": 0,
                   "inputs_without_label": 0, "h1_count": 1, "interactive_count": 0}
        page = self.page(lambda script: {} if "getEntriesByType" in script else counted)
        browser = mock.MagicMock()
        browser.new_browser_cdp_session.return_value.send.return_value = {"processInfo": [{"type": "browser", "id": 4321}]}
        context = browser.new_context.return_value
        context.new_page.return_value = page
        session = context.new_cdp_session.return_value
        session.send.return_value = {"result": {"value": {"version": "9", "violations": []}}}

        def detach():
            if not stopped.wait(20):
                raise AssertionError("the watchdog did not stop the browser")
            raise RuntimeError("Target page, context or browser has been closed")

        session.detach.side_effect = detach
        context.close.side_effect = lambda: (_ for _ in ()).throw(RuntimeError("closed")) if stopped.is_set() else None
        tools = playwright.external_tools
        with TempProject() as project, mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser), \
                mock.patch.object(playwright, "kill_pid_tree", side_effect=lambda pid: stopped.set()) as kill, \
                mock.patch.object(tools, "switched_off", return_value=False), \
                mock.patch.object(tools, "axe_declared", return_value=True), \
                mock.patch.object(tools, "find_axe", return_value=("axe = 1", "")), \
                mock.patch.object(tools, "AXE_WATCHDOG_SECONDS", 0.3):
            code, out = run_main(playwright, [URL, "--project", str(project.root)])
        result = json.loads(out)
        kill.assert_called_once_with(4321)
        # every check of the page was done, and axe-core answered: the verdict is theirs
        self.assertEqual((code, result["status"], result["passed"], result["axe"]["status"]), (0, "success", True, "ran"))
        self.assert_no_timer_left()

    def test_an_error_of_the_page_checks_is_never_a_pass(self):
        def evaluate(script):
            raise RuntimeError("Execution context was destroyed")

        with mock.patch.object(playwright, "kill_pid_tree") as kill:
            code, result = self.smoke(self.page(evaluate))
        kill.assert_not_called()
        self.assertEqual((code, result["status"], result["passed"]), (1, "error", False))
        self.assert_no_timer_left()


if __name__ == "__main__":
    unittest.main()
