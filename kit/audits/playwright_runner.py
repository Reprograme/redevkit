#!/usr/bin/env python3
"""Run a Playwright smoke or lightweight accessibility test against a URL.

Playwright is an optional dependency, imported in a guarded block. The page
opens in the browser already installed (Chrome, then Edge, then a Chromium that
Playwright already has); nothing is downloaded. When the package or every
browser is missing, the audit is SKIPPED (exit 3), never PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence
from urllib.parse import urlparse

try:  # optional dependency
    from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
except ImportError:
    sync_playwright = None
    PlaywrightTimeout = TimeoutError  # type: ignore[assignment,misc]

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
SETTLE_MS = 5000  # longest wait for the network to go quiet after the load event


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def valid_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise argparse.ArgumentTypeError("URL must start with http:// or https://")
    return value


def positive_ms(value: str) -> int:
    """A navigation time limit in milliseconds, greater than 0 (0 would disable Playwright's limit)."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value}") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("the time limit must be greater than 0 milliseconds")
    return number


BROWSER_CHANNELS = ("chrome", "msedge", None)  # None: a Chromium Playwright already has
# Playwright's messages for a browser that is not on this machine (or not made for this platform).
# A browser that is here and cannot start, because libraries of the system are missing, prints another "-deps" hint.
BROWSER_MISSING = (r"playwright install(?!-deps)", r"Executable doesn't exist", r"is not found", r"is not supported on")
NO_BROWSER_REASON = "no installed Chrome or Edge, and no Chromium that Playwright already has"
HTML_TYPES = ("text/html", "application/xhtml+xml")


def browser_missing(message: str) -> bool:
    return any(re.search(marker, message) for marker in BROWSER_MISSING)


def launch_installed(runtime):
    """Launch the first installed browser; launching never downloads one."""
    for channel in BROWSER_CHANNELS:
        try:
            return runtime.chromium.launch(headless=True, **({"channel": channel} if channel else {}))
        except Exception as exc:  # noqa: BLE001 - this browser is missing; try the next one
            if not browser_missing(str(exc)):
                raise
    return None


def run_test(url: str, screenshot: bool, accessibility_only: bool, timeout_ms: int) -> dict:
    if sync_playwright is None:
        return {"url": url, "status": "skipped", "passed": False, "reason": "Playwright is not installed for this Python",
                "fix": "pip install playwright==<version> (pin the version, as for any dependency; "
                       "the installed Chrome or Edge is used; no browser download)"}

    result = {"url": url, "timestamp": datetime.now(timezone.utc).isoformat(), "status": "pending"}
    try:
        with sync_playwright() as runtime:
            browser = launch_installed(runtime)
            if browser is None:
                result.update({"status": "skipped", "passed": False, "reason": NO_BROWSER_REASON,
                               "fix": "install Chrome or Edge; never `playwright install`"})
                return result
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            console_errors: list[str] = []
            page_errors: list[str] = []
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            page.on("pageerror", lambda error: page_errors.append(str(error)))

            response = page.goto(url, wait_until="load", timeout=timeout_ms)
            status_code = response.status if response else None
            content_type = (response.headers.get("content-type", "") if response else "").lower()
            if not content_type or content_type.startswith(HTML_TYPES):
                try:  # let a client-rendered page finish; one that polls is never idle, and that is no failure
                    page.wait_for_load_state("networkidle", timeout=min(SETTLE_MS, timeout_ms))
                except PlaywrightTimeout:
                    pass
            title = page.title()

            # Accessible names as browsers compute them, in short: text, aria-label, aria-labelledby, title,
            # an <img alt> or <svg><title> inside (a logo link), a <label>, the value of a button-like input, a
            # placeholder. What is not shown (a file input that a visible button opens) needs no name.
            accessibility = page.evaluate(
                """() => {
                    const text = (el) => (el.innerText || el.textContent || '').trim();
                    const attr = (el, name) => (el.getAttribute(name) || '').trim();
                    const labelledBy = (el) => attr(el, 'aria-labelledby').split(/\\s+/).filter(Boolean)
                        .map(id => document.getElementById(id)).filter(Boolean).map(text).join(' ').trim();
                    const named = (el) => text(el) || attr(el, 'aria-label') || labelledBy(el) || attr(el, 'title')
                        || [...el.querySelectorAll('img[alt], [aria-label]')].some(child => attr(child, 'alt') || attr(child, 'aria-label'))
                        || [...el.querySelectorAll('svg title')].some(child => child.textContent.trim())
                        || [...(el.labels || [])].some(text);
                    const shown = (el) => !el.closest('[aria-hidden="true"]')
                        && (!el.checkVisibility || el.checkVisibility({visibilityProperty: true, checkVisibilityCSS: true}));
                    // Browsers give only submit and reset a label of their own.
                    const selfNamed = (el) => el.tagName === 'INPUT' && (['submit', 'reset'].includes(el.type)
                        || (el.type === 'button' && attr(el, 'value'))
                        || (el.type === 'image' && (attr(el, 'alt') || attr(el, 'value'))));
                    const interactive = [...document.querySelectorAll('button, a[href], input, select, textarea')];
                    return {
                        images_total: document.querySelectorAll('img').length,
                        images_without_alt: [...document.querySelectorAll('img:not([alt])')].filter(el => shown(el)
                            && !['none', 'presentation'].includes(attr(el, 'role')) && !attr(el, 'aria-label') && !labelledBy(el) && !attr(el, 'title')).length,
                        buttons_without_name: [...document.querySelectorAll('button')].filter(el => shown(el) && !named(el)).length,
                        links_without_name: [...document.querySelectorAll('a[href]')].filter(el => shown(el) && !named(el)).length,
                        inputs_without_label: [...document.querySelectorAll('input:not([type=hidden]), select, textarea')].filter(el => {
                            return shown(el) && !selfNamed(el) && !attr(el, 'aria-label') && !labelledBy(el) && !attr(el, 'title') && !attr(el, 'placeholder')
                                && ![...(el.labels || [])].some(named);
                        }).length,
                        h1_count: document.querySelectorAll('h1').length,
                        interactive_count: interactive.length,
                    };
                }"""
            )

            result.update({
                "page": {"title": title, "final_url": page.url, "status_code": status_code},
                "accessibility": accessibility,
                "console_errors": console_errors[:20],
                "page_errors": page_errors[:20],
            })

            if not accessibility_only:
                navigation = page.evaluate(
                    """() => {
                        const entry = performance.getEntriesByType('navigation')[0];
                        if (!entry) return {};
                        return {
                            dom_content_loaded_ms: Math.round(entry.domContentLoadedEventEnd),
                            load_complete_ms: Math.round(entry.loadEventEnd),
                            response_ms: Math.round(entry.responseEnd),
                        };
                    }"""
                )
                result["performance"] = navigation
                result["elements"] = {
                    "links": page.locator("a").count(),
                    "buttons": page.locator("button").count(),
                    "inputs": page.locator("input").count(),
                    "images": page.locator("img").count(),
                    "forms": page.locator("form").count(),
                }

            if screenshot:
                screenshot_dir = Path(tempfile.gettempdir()) / "redevkit_screenshots"
                screenshot_dir.mkdir(parents=True, exist_ok=True)
                screenshot_path = screenshot_dir / f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png"
                page.screenshot(path=str(screenshot_path), full_page=True)
                result["screenshot"] = str(screenshot_path)

            context.close()
            browser.close()

            blocking_a11y = sum(accessibility[key] for key in ("images_without_alt", "buttons_without_name", "links_without_name", "inputs_without_label"))
            loaded = status_code is not None and status_code < 400
            if loaded and content_type and not content_type.startswith(HTML_TYPES):
                # An API answer (JSON, text) has no title and no page to check: not a FAIL, and not verified.
                result.update({"status": "skipped", "passed": False,
                               "reason": f"the URL did not return an HTML page (content-type: {content_type.split(';')[0]})"})
                return result
            result["passed"] = bool(loaded and title and not page_errors and blocking_a11y == 0)
            result["status"] = "success" if result["passed"] else "failed"
    except Exception as exc:  # noqa: BLE001 - report any runtime failure
        message = str(exc)
        if browser_missing(message):
            result.update({"status": "skipped", "passed": False, "reason": NO_BROWSER_REASON})
        else:
            result.update({"status": "error", "passed": False, "error": message})
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Run a Playwright smoke test")
    parser.add_argument("url", type=valid_url)
    parser.add_argument("--screenshot", action="store_true")
    parser.add_argument("--a11y", action="store_true", help="Run only lightweight accessibility checks")
    parser.add_argument("--timeout-ms", type=positive_ms, default=30000, metavar="MS",
                        help="Time limit of the page navigation in milliseconds (default 30000)")
    args = parser.parse_args(argv)
    result = run_test(args.url, args.screenshot, args.a11y, args.timeout_ms)
    if result.get("status") == "skipped":  # the output is one JSON object: the orchestrators read the verdict from this value
        result["verdict"] = f"SKIPPED ({result['reason']})"
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result.get("status") == "skipped":
        return EXIT_SKIPPED
    return EXIT_PASS if result.get("passed") else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
