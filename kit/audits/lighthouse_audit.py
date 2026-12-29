#!/usr/bin/env python3
"""Run a Lighthouse audit and enforce configurable quality thresholds.

The ``lighthouse`` CLI is resolved on PATH (``lighthouse.cmd`` on Windows,
never the one of the current directory) and run without a shell through audit_common.run_external: when
``--timeout`` expires, Lighthouse and the browser it started are killed. When
the CLI is not installed or cannot start, or finds no Chrome, the audit is SKIPPED
(exit 3), never PASS. A page that does not load, or a category Lighthouse could not
score, is ``"status": "error"`` with the cause (exit 1), never a score of 0. On Windows ``lighthouse.cmd`` runs through cmd.exe: run_external quotes
its arguments and refuses a URL holding ``%`` or ``!`` (cmd.exe expands them even
inside quotes), which is SKIPPED with that reason.

The output is one JSON object; a skipped run carries ``"verdict": "SKIPPED (<reason>)"``. ``final_url`` is
the page that was measured: when the URL led to another page (a login), ``note`` says so.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional, Sequence
from urllib.parse import urlparse

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import NO_CWD_LOOKUP, UnsafeCommandLine, leads_elsewhere, run_external, which  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
CATEGORIES = (("performance", "performance"), ("accessibility", "accessibility"),
              ("best-practices", "best_practices"), ("seo", "seo"))
# chrome-launcher's messages when the machine has no Chrome (the second one on Linux).
CHROME_MISSING = ("No Chrome installations found", "The CHROME_PATH environment variable must be set")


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
    if any(char in value for char in '"\r\n\t '):
        raise argparse.ArgumentTypeError("URL must not contain quotes or white space (percent-encode them; on Windows a URL with % or ! cannot reach the Lighthouse CLI, which is then SKIPPED)")
    return value


def score_threshold(value: str) -> int:
    """A minimum category score: an integer from 0 to 100 (Lighthouse scores are percentages)."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value}") from None
    if not 0 <= number <= 100:
        raise argparse.ArgumentTypeError(f"a score threshold must be between 0 and 100: {value}")
    return number


def positive_seconds(value: str) -> int:
    """A time limit in whole seconds, greater than 0."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value}") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("the time limit must be greater than 0")
    return number


def run_lighthouse(url: str, timeout: int = 180) -> dict:
    executable = which("lighthouse")
    if not executable:
        return {"url": url, "status": "skipped", "reason": "Lighthouse CLI not found on PATH", "fix": "npm install -g lighthouse@<version> (resolve <version> with npm view lighthouse version)"}

    output_path: Optional[Path] = None
    try:
        fd, raw_path = tempfile.mkstemp(prefix="redevkit-lighthouse-", suffix=".json")
        os.close(fd)
        output_path = Path(raw_path)
        command = [
            executable,
            url,
            "--output=json",
            f"--output-path={output_path}",
            "--chrome-flags=--headless --no-sandbox --disable-dev-shm-usage",
            "--only-categories=performance,accessibility,best-practices,seo",
            "--quiet",
        ]
        # A .cmd/.bat shim (Windows) runs through cmd.exe: run_external quotes every argument (an
        # unquoted "&" in the URL would end the command there) and refuses one cmd.exe would expand.
        try:
            proc = run_external(command, timeout=timeout, env=NO_CWD_LOOKUP)
        except UnsafeCommandLine:
            raise
        except OSError as exc:  # not found, not executable, blocked: the CLI cannot start (SKIPPED)
            return {"url": url, "status": "skipped", "reason": f"Lighthouse could not start: {exc}"}
        if proc.timed_out:
            return {"url": url, "status": "error", "error": f"Lighthouse timed out after {timeout}s"}
        if proc.returncode != 0 and (not output_path.exists() or output_path.stat().st_size == 0):
            if any(marker in proc.stderr for marker in CHROME_MISSING):
                return {"url": url, "status": "skipped", "reason": "Lighthouse found no installed Chrome",
                        "fix": "install Chrome, or set CHROME_PATH to an installed Chrome or Chromium"}
            return {"url": url, "status": "error", "error": "Lighthouse execution failed", "stderr": proc.stderr[-1200:]}
        report = json.loads(output_path.read_text("utf-8"))
        if not isinstance(report, dict):
            return {"url": url, "status": "error", "error": "Lighthouse wrote non-object JSON report"}
        runtime_error = report.get("runtimeError")
        if runtime_error:  # the page did not load: Lighthouse still writes a report, without scores
            detail = runtime_error if isinstance(runtime_error, dict) else {"message": str(runtime_error)}
            return {"url": url, "status": "error", "code": detail.get("code"),
                    "error": detail.get("message") or "Lighthouse could not load the page"}
        categories, audits = report.get("categories", {}), report.get("audits", {})
        # A report that cannot be read is an error, never a page without findings.
        if not all(isinstance(part, dict) and all(isinstance(one, dict) for one in part.values()) for part in (categories, audits)):
            return {"url": url, "status": "error", "error": "Lighthouse wrote a report whose categories or audits are not objects"}
        scores, unscored = {}, {}
        for key, label in CATEGORIES:
            category = categories.get(key, {})
            score = category.get("score")
            scores[label] = None if score is None else round(float(score) * 100)
            if score is None:  # one audit that errors leaves the whole category without a score
                refs = category.get("auditRefs") if isinstance(category.get("auditRefs"), list) else []
                failed = (audits.get(ref.get("id"), {}) for ref in refs if isinstance(ref, dict))
                unscored[label] = [f"{audit.get('id')}: {audit.get('errorMessage') or 'error'}" for audit in failed
                                   if audit.get("scoreDisplayMode") == "error"]
        metrics = {}
        for key, label in (  # a navigation run has no INP: that audit needs a timespan with interactions
            ("largest-contentful-paint", "lcp_ms"),
            ("cumulative-layout-shift", "cls"),
            ("total-blocking-time", "tbt_ms"),
        ):
            value = audits.get(key, {}).get("numericValue")
            if value is not None:
                metrics[label] = round(float(value), 3)
        measured = {"url": url, "final_url": report.get("finalDisplayedUrl") or report.get("finalUrl") or url}
        if leads_elsewhere(url, measured["final_url"]):  # not a failure, and the orchestrators copy this line
            measured["note"] = f"SKIPPED ({url} was not measured: it led to {measured['final_url']}, whose scores these are)"
        details = {"warnings": report.get("runWarnings") or [], "scores": scores, "metrics": metrics}
        if unscored:
            return {**measured, "status": "error", "error": f"Lighthouse gave no score for: {', '.join(unscored)}",
                    "failed_audits": unscored, **details}
        return {**measured, "status": "success", **details}
    except UnsafeCommandLine as exc:
        return {"url": url, "status": "skipped", "reason": f"Lighthouse cannot receive this command line: {exc}"}
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"url": url, "status": "error", "error": str(exc)}
    finally:
        if output_path:
            output_path.unlink(missing_ok=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Run Lighthouse and enforce score thresholds")
    parser.add_argument("url", type=valid_url)
    parser.add_argument("--min-performance", type=score_threshold, default=50, metavar="SCORE",
                        help="Minimum performance score, 0-100 (default 50)")
    parser.add_argument("--min-accessibility", type=score_threshold, default=80, metavar="SCORE",
                        help="Minimum accessibility score, 0-100 (default 80)")
    parser.add_argument("--min-best-practices", type=score_threshold, default=80, metavar="SCORE",
                        help="Minimum best-practices score, 0-100 (default 80)")
    parser.add_argument("--min-seo", type=score_threshold, default=80, metavar="SCORE",
                        help="Minimum SEO score, 0-100 (default 80)")
    parser.add_argument("--timeout", type=positive_seconds, default=180, metavar="SECONDS",
                        help="Time limit of Lighthouse (default 180)")
    args = parser.parse_args(argv)

    result = run_lighthouse(args.url, args.timeout)
    if result.get("status") == "skipped":
        # One JSON object (no text after it); the verdict line the orchestrators read is in it.
        result["verdict"] = f"SKIPPED ({result['reason']})"
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return EXIT_SKIPPED
    thresholds = {
        "performance": args.min_performance,
        "accessibility": args.min_accessibility,
        "best_practices": args.min_best_practices,
        "seo": args.min_seo,
    }
    failures = []
    if result.get("status") == "success":
        failures = [name for name, minimum in thresholds.items() if result["scores"].get(name, 0) < minimum]
        result["thresholds"] = thresholds
        result["failed_thresholds"] = failures
        result["passed"] = not failures
    else:
        result["passed"] = False
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return EXIT_PASS if result["passed"] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
