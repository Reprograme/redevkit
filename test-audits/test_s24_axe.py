"""S24: playwright_runner.py runs the axe-core of the project, when there is one, in the page it opened.

Every result of axe-core is a warning: only the checks of the script pass or fail the page. The file of the
project runs in the page only. The browser is a fake: what the audit sends to the page runs on Node.js, with
a fake axe source.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

external_tools = load_audit("external_tools")
playwright = load_audit("playwright_runner")
validation_runner = load_audit("validation_runner")

NODE = shutil.which("node")
URL = "http://localhost:9/"

FAKE_AXE = """/*! axe v9.9.9
 * a fake
 */
globalThis.axe = { version: "9.9.9", run: async () => ({ violations: VIOLATIONS }) };
"""

# Node.js in the place of the page: it runs the expression and waits for its promise, as CDP does.
PAGE = """
globalThis.document = {};
(async () => {
  try {
    const value = await (0, eval)(require('fs').readFileSync(0, 'utf8'));
    console.log(JSON.stringify({ result: { value } }));
  } catch (error) {
    console.log(JSON.stringify({ exceptionDetails: { text: 'Uncaught', exception: { description: String(error) } } }));
  }
  process.exit(0);
})();
"""


def violation(rule, impact, *tags, nodes=1):
    return {"id": rule, "impact": impact, "tags": list(tags) or ["wcag2a"], "help": f"help of {rule}",
            "nodes": [{"target": [f"#el{number}"]} for number in range(nodes)], "description": "not reported"}


@unittest.skipUnless(NODE, "Node.js is not on PATH")
class TestS24Axe(unittest.TestCase):
    def setUp(self):
        self.sent = []
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("REDEVKIT_EXTERNAL_TOOLS", None)

    def install(self, project, violations=(), folder="node_modules/axe-core", source=None, declare="axe-core"):
        """axe-core in node_modules, and (unless ``declare`` is None) a package.json that declares it."""
        source = FAKE_AXE.replace("VIOLATIONS", json.dumps(list(violations))) if source is None else source
        if declare and not (project.root / "package.json").exists():
            project.write("package.json", json.dumps({"devDependencies": {declare: "^4"}}))
        return project.write(f"{folder}/axe.min.js", source)

    def cdp(self, method, params):
        self.assertEqual(method, "Runtime.evaluate")
        self.sent.append(params)
        done = subprocess.run([NODE, "-e", PAGE], input=params["expression"], capture_output=True, text=True,
                              encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def run_audit(self, project, *argv, content_type="text/html", title="Home", send=None, pid=4321, full=False,
                  unnamed_images=0, close_error=None):
        """``pid``: what the browser gives as its process; a real one only with ``send``, which then stands for the page."""
        page = mock.MagicMock(url=URL)
        page.goto.return_value = mock.Mock(status=200, headers={"content-type": content_type})
        page.title.return_value = title
        counted = {"images_total": unnamed_images, "images_without_alt": unnamed_images, "buttons_without_name": 0,
                   "links_without_name": 0, "inputs_without_label": 0, "h1_count": 1, "interactive_count": 0}
        page.evaluate.side_effect = lambda script: {} if "getEntriesByType" in script else counted
        page.locator.return_value.count.return_value = 1
        browser = mock.MagicMock()
        browser.close.side_effect = close_error
        processes = [{"type": "renderer", "id": 1}] + ([] if pid is None else [{"type": "browser", "id": pid}])
        browser.new_browser_cdp_session.return_value.send.return_value = {"processInfo": processes}
        self.browser = browser
        context = browser.new_context.return_value
        context.new_page.return_value = page
        context.new_cdp_session.return_value.send.side_effect = send or self.cdp
        # No test may stop a process by a number it made up.
        stopper = contextlib.nullcontext() if send else mock.patch.object(playwright, "kill_pid_tree")
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser), stopper:
            code, out = run_main(playwright, [URL, *([] if full else ["--a11y"]), "--project", str(project.root), *argv])
        self.out = out
        return code, json.loads(out)

    def test_every_result_of_axe_is_a_warning_and_the_page_passes(self):
        found = [violation("label", "critical", nodes=7), violation("color-contrast", "serious"),
                 violation("region", "moderate"), violation("tabindex", "serious", "best-practice"), violation("x", "minor")]
        with TempProject() as project:
            self.install(project, found)
            code, result = self.run_audit(project)
        self.assertEqual((code, result["status"], result["passed"]), (0, "success", True))
        axe = result["axe"]
        self.assertEqual((axe["status"], axe["version"]), ("ran", "9.9.9"))
        self.assertEqual([(w["rule"], w["severity"]) for w in axe["warnings"]], [
            ("label", "critical"), ("color-contrast", "serious"), ("tabindex", "serious"), ("region", "moderate"), ("x", "minor")])
        self.assertEqual(axe["warnings"][0], {"tool": "axe-core", "rule": "label", "severity": "critical", "help": "help of label",
                                              "elements": 7, "selectors": ["#el0", "#el1", "#el2"], "advisory": True})
        line = ("TOOL WARNINGS (advisory): 5 from axe-core (1 critical, 2 serious, 1 moderate, 1 minor); "
                "they never fail the page")
        self.assertEqual(result["note"], line)
        self.assertEqual(validation_runner.WARNING_LINE.findall(self.out), [line])  # what the runners show
        self.assertNotIn("axe_note", result)

    def test_no_result_is_no_warning_line(self):
        with TempProject() as project:
            self.install(project)
            code, result = self.run_audit(project)
        self.assertEqual((code, result["axe"]["warnings"], "note" in result), (0, [], False))

    def test_the_built_in_check_fails_the_page_with_or_without_axe(self):
        with TempProject() as project:
            self.install(project, [violation("image-alt", "critical")])
            off_code, off = self.run_audit(project, "--no-external-tools", unnamed_images=1)
            code, result = self.run_audit(project, unnamed_images=1)
        self.assertEqual((off_code, off["status"]), (1, "failed"))
        self.assertEqual((code, result["status"], len(result["axe"]["warnings"])), (1, "failed", 1))
        self.assertEqual(result["accessibility"], off["accessibility"])

    def test_the_warnings_show_with_the_check_of_the_runners(self):
        with TempProject() as project:
            self.install(project, [violation("label", "critical")])
            _, result = self.run_audit(project)
            project.write("audits/playwright_runner.py", f"print({self.out!r})\n")
            spec = validation_runner.CheckSpec("Playwright Smoke Test", "playwright_runner.py", "P8 Runtime", target="url")
            with contextlib.redirect_stdout(io.StringIO()) as shown:
                validation_runner.run_check(spec, project.root / "audits", project.root, URL)
        self.assertIn(f"       {result['note']}", shown.getvalue().splitlines())

    def test_a_tool_that_breaks_or_leaves_a_broken_browser_changes_no_verdict(self):
        with TempProject() as project:
            self.install(project, [violation("label", "critical")])
            with mock.patch.object(external_tools, "find_axe", side_effect=RuntimeError("boom")):
                code, result = self.run_audit(project)
            self.assertEqual((code, result["axe"]), (0, {"status": "skipped", "reason": "it failed (RuntimeError)"}))
            code, result = self.run_audit(project, close_error=RuntimeError("Target page, context or browser has been closed"))
        self.assertEqual((code, result["status"], result["axe"]["status"]), (0, "success", "ran"))

    def test_without_axe_the_result_is_that_of_before_plus_one_note(self):
        with TempProject() as project:
            off_code, off = self.run_audit(project, "--no-external-tools")
            code, result = self.run_audit(project)
        note = result.pop("axe_note")
        self.assertIn("npm install --save-dev axe-core", note)
        self.assertNotIn("SKIPPED", note)
        for one in (off, result):
            one.pop("timestamp")
        self.assertEqual((code, result), (off_code, off))
        self.assertEqual(self.sent, [])

    def test_the_switch(self):
        with TempProject() as project:
            self.install(project, [violation("label", "critical")])
            code, result = self.run_audit(project, "--no-external-tools")
            with mock.patch.dict(os.environ, {"REDEVKIT_EXTERNAL_TOOLS": "off"}):
                again, other = self.run_audit(project)
        for one in (result, other):
            self.assertNotIn("axe", one)
            self.assertNotIn("axe_note", one)
        self.assertEqual((code, again, self.sent), (0, 0, []))

    def assert_not_used(self, project, word):
        code, result = self.run_audit(project)
        self.assertEqual((code, result["status"]), (0, "success"))
        self.assertEqual(result["axe"]["status"], "skipped")
        self.assertIn(word, result["axe"]["reason"])
        self.assertEqual(result["axe_verdict"], f"SKIPPED (axe-core: {result['axe']['reason']})")

    def test_only_a_file_that_is_axe_core_is_read_into_the_page(self):
        with TempProject() as project:
            self.install(project, source="PRIVATE KEY: not axe")
            self.assert_not_used(project, "not an axe-core build")
        self.assertEqual(self.sent, [])

    def test_a_file_too_large_is_not_read(self):
        with TempProject() as project, mock.patch.object(external_tools, "AXE_MAX_BYTES", 50):
            self.install(project)
            self.assert_not_used(project, "larger than")
        self.assertEqual(self.sent, [])

    def test_an_axe_that_fails_in_the_page_is_skipped(self):
        with TempProject() as project:
            self.install(project, source="/*! axe v0 */\nthrow new Error('boom in axe');")
            self.assert_not_used(project, "boom in axe")

    def test_the_time_in_the_page_is_bounded(self):
        with TempProject() as project, mock.patch.object(external_tools, "AXE_TIMEOUT_MS", 200):
            self.install(project, source="/*! axe v0 */\nglobalThis.axe = { run: () => new Promise(() => setTimeout(() => {}, 30000)) };")
            self.assert_not_used(project, "did not finish")
        self.assertEqual(self.sent[0]["timeout"], 200)  # CDP stops a script that never yields

    def test_where_axe_core_is_found(self):
        label = [violation("label", "critical")]
        for folder in ("node_modules/axe-core", "node_modules/@axe-core/playwright/node_modules/axe-core"):
            with self.subTest(folder), TempProject() as project:
                self.install(project, label, folder=folder, declare="@axe-core/playwright" if "@axe-core" in folder else "axe-core")
                if "@axe-core" in folder:
                    project.write("node_modules/@axe-core/playwright/package.json", "{}")
                self.assertEqual(len(self.run_audit(project)[1]["axe"]["warnings"]), 1)
        with self.subTest("a workspace hoists it to the root of the repository"), TempProject(subdir="apps/web") as project:
            repository = project.root.parent.parent
            (repository / ".git").mkdir()
            target = repository / "node_modules" / "axe-core"
            target.mkdir(parents=True)
            (target / "axe.min.js").write_text(FAKE_AXE.replace("VIOLATIONS", json.dumps(label)), encoding="utf-8")
            (repository / "package.json").write_text('{"devDependencies": {"axe-core": "^4"}}', encoding="utf-8")
            project.write("package.json", '{"name": "web"}')
            self.assertEqual(len(self.run_audit(project)[1]["axe"]["warnings"]), 1)
        with self.subTest("never above the repository"), TempProject(subdir="apps/web") as project:
            (project.root / ".git").mkdir()
            project.write("package.json", '{"devDependencies": {"axe-core": "^4"}}')
            target = project.root.parent / "node_modules" / "axe-core"
            target.mkdir(parents=True)
            (target / "axe.min.js").write_text(FAKE_AXE.replace("VIOLATIONS", json.dumps(label)), encoding="utf-8")
            code, result = self.run_audit(project)
            self.assertEqual((code, "axe_note" in result), (0, True))

    def test_an_axe_the_project_does_not_declare_is_not_run(self):
        transitive = '{"devDependencies": {"eslint-config-next": "15"}}'
        for manifest in (None, transitive, "not json", '{"devDependencies": null}', "[1]"):
            with self.subTest(manifest), TempProject() as project:
                self.install(project, [violation("label", "critical")], declare=None)
                if manifest is not None:
                    project.write("package.json", manifest)
                code, result = self.run_audit(project)
                self.assertEqual((code, "axe" in result, self.sent), (0, False, []))
                self.assertIn("package.json", result["axe_note"])
                self.assertIn("npm install --save-dev axe-core", result["axe_note"])
                self.assertNotIn("SKIPPED", result["axe_note"])

    def test_any_dependency_group_declares_it(self):
        groups = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
        for group in groups:
            for name in ("axe-core", "@axe-core/playwright"):
                with self.subTest((group, name)), TempProject() as project:
                    project.write("package.json", json.dumps({group: {name: "^4"}}))
                    self.install(project, [violation("label", "critical")])
                    self.assertEqual(len(self.run_audit(project)[1]["axe"]["warnings"]), 1)

    def test_declared_and_not_installed_is_a_note(self):
        with TempProject() as project:
            project.write("package.json", '{"devDependencies": {"axe-core": "^4"}}')
            code, result = self.run_audit(project)
        self.assertEqual((code, "axe" in result), (0, False))
        self.assertIn("not installed", result["axe_note"])
        self.assertNotIn("SKIPPED", result["axe_note"])

    def test_selectors_show_no_value_of_a_query_or_a_fragment(self):
        targets = ['a[href="/reset?token=SECRET1&next=SECRET2"]', 'a[href$="cb#access_token=SECRET3"]', "img[src='/i.png?SECRET4']",
                   'a[href="/x?sig=SECRET5', '#main > a[title="Why?"]', 'a[href="#"]']
        found = [{"id": "link-name", "impact": "serious", "tags": ["wcag2a"], "help": "h", "nodes": [{"target": [one]} for one in group]}
                 for group in (targets[:3], targets[3:])]
        with TempProject() as project:
            self.install(project, found)
            _, result = self.run_audit(project)
        self.assertNotIn("SECRET", self.out)
        self.assertEqual([one for warning in result["axe"]["warnings"] for one in warning["selectors"]], [
            'a[href="/reset?token=...&next=..."]', 'a[href$="cb#access_token=..."]', "img[src='/i.png?...']",
            'a[href="/x?sig=...', '#main > a[title="Why?"]', 'a[href="#"]'])

    def test_what_the_page_answers_is_bounded(self):
        source = ("/*! axe v0 */\nglobalThis.axe = { version: 'x'.repeat(1e6), run: async () => ({ violations: [{ id: 'y'.repeat(1e5),"
                  " impact: 'critical', tags: [], help: 'h'.repeat(1e5), nodes: [{ target: ['z'.repeat(1e5)] }] }] }) };")
        with TempProject() as project:
            self.install(project, source=source)
            code, result = self.run_audit(project)
        self.assertEqual((code, result["axe"]["status"]), (0, "ran"))
        self.assertLess(len(self.out), 4000)

    def test_a_page_that_never_yields_again_costs_only_axe(self):
        browser_process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(browser_process.kill)

        def hung(method, params):
            browser_process.wait(timeout=30)  # a pending call ends when the browser is gone
            raise RuntimeError("Target page, context or browser has been closed")

        with TempProject() as project, mock.patch.object(external_tools, "AXE_WATCHDOG_SECONDS", 1):
            self.install(project, [violation("label", "critical")])
            code, result = self.run_audit(project, send=hung, pid=browser_process.pid, full=True)
        self.assertEqual((code, result["status"], result["axe"]["status"]), (0, "success", "skipped"))
        self.assertIn("did not finish in 1 s", result["axe"]["reason"])
        self.assertIn("the browser was stopped", result["axe"]["reason"])
        self.assertEqual(result["axe_verdict"], f"SKIPPED (axe-core: {result['axe']['reason']})")
        self.assertEqual((result["elements"]["links"], result["performance"]), (1, {}))  # the smoke test stands
        self.assertIsNotNone(browser_process.poll())

    def test_axe_runs_after_the_checks_of_the_page(self):
        order = []
        with TempProject() as project:
            self.install(project)

            def send(method, params):
                order.append(("axe", self.browser.new_context.return_value.new_page.return_value.locator.call_count))
                return {"result": {"value": {"version": "9", "violations": []}}}

            with mock.patch.object(playwright, "kill_pid_tree"):
                code, _ = self.run_audit(project, send=send, full=True)
        self.assertEqual((code, order), (0, [("axe", 5)]))

    def test_without_the_process_of_the_browser_axe_is_not_started(self):
        with TempProject() as project:
            self.install(project, [violation("label", "critical")])
            code, result = self.run_audit(project, pid=None)
        self.assertEqual((code, result["axe"]["status"], self.sent), (0, "skipped", []))

    def test_no_axe_for_an_answer_that_is_no_page(self):
        with TempProject() as project:
            self.install(project, [violation("label", "critical")])
            code, result = self.run_audit(project, content_type="application/json", title="")
        self.assertEqual((code, result["status"]), (3, "skipped"))
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
