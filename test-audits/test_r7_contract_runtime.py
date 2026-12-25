"""The output contract of the two audits of a running page (TAU-04): Playwright and Lighthouse.

No browser and no network: a fake page and a fake Lighthouse CLI. What the fakes replace is only
what those tools answer; the verdict, the thresholds and the exit code are the ones of the audits.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import load_audit, run_main

common = load_audit("audit_common")
playwright = load_audit("playwright_runner")
lighthouse = load_audit("lighthouse_audit")

URL = "http://localhost:9/"
ACCESSIBLE = {"images_total": 1, "images_without_alt": 0, "buttons_without_name": 0, "links_without_name": 0,
              "inputs_without_label": 0, "h1_count": 1, "interactive_count": 0}
GOOD = {"performance": 0.9, "accessibility": 0.9, "best-practices": 0.9, "seo": 0.9}


class FakePage:
    url = URL

    def __init__(self, status=200, title="Home", page_error=None, raises=None, problem=None):
        self.status, self.name, self.page_error, self.raises = status, title, page_error, raises
        self.accessibility = dict(ACCESSIBLE, **({problem: 1} if problem else {}))
        self.handlers = {}

    def on(self, event, handler):
        self.handlers[event] = handler

    def goto(self, *args, **kwargs):
        if self.raises:
            raise RuntimeError(self.raises)
        if self.page_error:
            self.handlers["pageerror"](self.page_error)
        return mock.Mock(status=self.status, headers={"content-type": "text/html; charset=utf-8"})

    def wait_for_load_state(self, *args, **kwargs):
        pass

    def title(self):
        return self.name

    def evaluate(self, script):
        return self.accessibility if "images_without_alt" in script else {}

    def locator(self, selector):
        return mock.Mock(count=lambda: 0)


class PlaywrightVerdict(unittest.TestCase):
    def smoke(self, **page):
        browser = mock.Mock()
        browser.new_context.return_value.new_page.return_value = FakePage(**page)
        with mock.patch.object(playwright, "sync_playwright", mock.MagicMock()), \
                mock.patch.object(playwright, "launch_installed", return_value=browser):
            code, out = run_main(playwright, [URL])
        data = json.loads(out)
        return code, data["status"], data["passed"]

    def test_a_page_that_works_passes(self):
        self.assertEqual(self.smoke(), (0, "success", True))

    def test_each_blocking_problem_fails(self):
        for page in ({"status": 500}, {"status": 404}, {"title": ""}, {"page_error": "x is not defined"},
                     {"problem": "images_without_alt"}, {"problem": "buttons_without_name"},
                     {"problem": "links_without_name"}, {"problem": "inputs_without_label"}):
            with self.subTest(**page):
                self.assertEqual(self.smoke(**page), (1, "failed", False))

    def test_a_page_that_cannot_be_opened_is_an_error(self):
        self.assertEqual(self.smoke(raises="net::ERR_CONNECTION_REFUSED"), (1, "error", False))


class LighthouseVerdict(unittest.TestCase):
    def audit(self, *arguments, scores=None, timed_out=False):
        def cli(command, **kwargs):
            if timed_out:
                return common.CommandResult(None, "", "", True)
            target = next(part for part in command if part.startswith("--output-path=")).split("=", 1)[1]
            report = {"categories": {name: {"score": value} for name, value in scores.items()},
                      "audits": {"largest-contentful-paint": {"numericValue": 1234.5}}}
            Path(target).write_text(json.dumps(report), encoding="utf-8")
            return common.CommandResult(0, "", "", False)

        with mock.patch.object(lighthouse, "which", return_value="/fake/lighthouse"), \
                mock.patch.object(lighthouse, "run_external", side_effect=cli):
            code, out = run_main(lighthouse, [URL, *arguments])
        return code, json.loads(out)

    def test_scores_and_metrics_come_from_the_report(self):
        code, data = self.audit(scores=dict(GOOD, seo=0.93))
        self.assertEqual((code, data["status"], data["passed"]), (0, "success", True), data)
        self.assertEqual(data["scores"], {"performance": 90, "accessibility": 90, "best_practices": 90, "seo": 93})
        self.assertEqual(data["metrics"], {"lcp_ms": 1234.5})

    def test_default_minimum_of_each_category(self):
        for key, name, minimum in (("performance", "performance", 50), ("accessibility", "accessibility", 80),
                                   ("best-practices", "best_practices", 80), ("seo", "seo", 80)):
            with self.subTest(key):
                self.assertEqual(self.audit(scores=dict(GOOD, **{key: minimum / 100}))[0], 0)
                code, data = self.audit(scores=dict(GOOD, **{key: (minimum - 1) / 100}))
                self.assertEqual((code, data["passed"], data["failed_thresholds"]), (1, False, [name]))

    def test_a_threshold_option_replaces_the_default(self):
        self.assertEqual(self.audit("--min-seo", "95", scores=GOOD)[0], 1)
        self.assertEqual(self.audit("--min-seo", "10", scores=dict(GOOD, seo=0.2))[0], 0)

    def test_a_timeout_is_an_error_not_skipped(self):
        code, data = self.audit(timed_out=True)
        self.assertEqual((code, data["status"], data["passed"]), (1, "error", False))
        self.assertIn("timed out after 180s", data["error"])


if __name__ == "__main__":
    unittest.main()
