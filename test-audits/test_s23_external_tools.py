"""S23: Semgrep and Gitleaks, when installed outside the project, warn beside security_scan.py.

The built-in rules always run and are the only ones that can fail the audit: what only a tool sees is a
warning, and a finding of the built-in rules keeps its severity. Without the tools, and with
``--no-external-tools``, the audit is what it was before them. A tool that fails is named in the report
and in the text, and does not change the verdict. Nothing of the audited project is ever run.

Every tool here is a fake: a Python script behind a .cmd (Windows) or sh (elsewhere) shim in a
temporary folder outside the project. It records how it was started and answers what S23_SPEC says.
"""
from __future__ import annotations

import ast
import base64
import contextlib
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import TempProject, load_audit, run_main

audit_common = load_audit("audit_common")
external_tools = load_audit("external_tools")
security_scan = load_audit("security_scan")

WINDOWS = os.name == "nt"

FAKE = r'''
import json, os, subprocess, sys, time

name, args = sys.argv[1], sys.argv[2:]
here = os.path.dirname(os.path.abspath(__file__))
spec = json.loads(os.environ.get("S23_SPEC", "{}")).get(name, {})
mode = spec.get("mode", "ok")
if name == "gitleaks" and args == ["version"]:
    print(spec.get("version", "8.99.0"))
    sys.exit(0)
keep = ("SEMGREP_", "GITLEAKS_", "GIT_", "PYTHON", "PATH", "NODEFAULT")
entry = {"args": args, "cwd": os.getcwd(), "env": {k: v for k, v in os.environ.items() if k.upper().startswith(keep)}}
if name == "gitleaks":
    with open(args[args.index("--config") + 1], encoding="utf-8") as handle:
        entry["config"] = handle.read()
    entry["ignore"] = os.listdir(args[args.index("--gitleaks-ignore-path") + 1])
with open(os.path.join(here, name + ".log"), "a", encoding="utf-8") as log:
    log.write(json.dumps(entry) + "\n")

if mode == "hang":
    child = ("import sys,time\nfor _ in range(80):\n open(sys.argv[1],'a').write('.'); time.sleep(0.1)")
    subprocess.Popen([sys.executable, "-c", child, os.path.join(here, "heartbeat")])
    time.sleep(8)
    sys.exit(0)
def report(text):
    """Semgrep prints its report; Gitleaks writes it where --report-path says ("-" too, as 8.21 did)."""
    if name == "semgrep":
        print(text)
    else:
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as handle:
            handle.write(text)

if name == "gitleaks" and "--timeout" in args:
    number = spec.get("version", "8.99.0").split(".")
    if not (number[0].isdigit() and (int(number[0]), int(number[1])) >= (8, 29)):
        sys.stderr.write("Error: unknown flag: --timeout\n")
        sys.exit(126)
if mode == "garbage":
    report("<html>SECRETLEAK</html>")
    sys.exit(0)

if name == "semgrep":
    if mode == "fatal":
        sys.stderr.write("Fatal error near password = SECRETLEAK\n")
        sys.exit(spec.get("code", 2))
    files = args[args.index("--") + 1:]
    results = []
    for r in spec.get("results", []):
        if r["path"] in files:
            results.append({
                "check_id": r["rule"], "path": r["path"].replace("/", os.sep),
                "start": {"line": r["line"]}, "end": {"line": r.get("end", r["line"])},
                "extra": {"severity": r.get("severity", "ERROR"), "lines": "SECRETLEAK", "message": "uses SECRETLEAK",
                          "metadata": {"category": r.get("category", "security"), "cwe": r.get("cwe", ["CWE-94: Code Injection"]),
                                       "confidence": r.get("confidence", "HIGH")}},
            })
    scanned, errors = files, []
    if mode == "zero":
        scanned = []
    if mode == "partial":
        scanned = [f for f in files if f != spec["missing"]]
        errors = [{"level": "warn", "type": "Timeout", "path": spec["missing"].replace("/", os.sep), "message": "SECRETLEAK"}]
    print(json.dumps({"version": "1.999.0", "results": results, "errors": errors,
                      "paths": {"scanned": [p.replace("/", os.sep) for p in scanned]}}))
    sys.exit(0)

if mode == "error":
    sys.stderr.write("6:00PM ERR could not load SECRETLEAK\n")
    sys.exit(1)
target = args[1].replace("\\", "/")
found = [{"RuleID": r["rule"], "StartLine": r["line"], "EndLine": r.get("end", r["line"]),
          "StartColumn": r.get("column", 1), "EndColumn": r.get("end_column", 2000), "Match": "SECRETLEAK",
          "Secret": "SECRETLEAK", "File": target + "/" + r["path"]} for r in spec.get("results", [])]
report(json.dumps(found))
if mode == "partial":
    sys.stderr.write('6:00PM ERR failed scan directory error="context deadline exceeded"\n6:00PM WRN partial scan completed\n')
    sys.exit(1)
if found:
    sys.stderr.write("6:00PM WRN leaks found: %d\n" % len(found))
sys.exit(10 if found else 0)
'''

VULNERABLE = "import os\n\n\ndef run(user):\n    os.system('ls ' + user)\n    return eval(user)\n"  # lines 5 and 6
SAFE = "def add(a, b):\n    return a + b\n"


def shim(folder: Path, name: str) -> Path:
    """An executable ``name`` in ``folder`` that runs the fake beside it."""
    if WINDOWS:
        path = folder / f"{name}.cmd"
        path.write_bytes(f'@"{sys.executable}" "%~dp0fake.py" {name} %*\r\n'.encode("oem"))
    else:
        path = folder / name
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake.py" {name} "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    return path


def plant(folder: Path) -> Path:
    """Both fake tools in ``folder``, which is made."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fake.py").write_text(FAKE, encoding="utf-8")
    for name in ("semgrep", "gitleaks"):
        shim(folder, name)
    return folder


VENV = Path(".venv") / ("Scripts" if WINDOWS else "bin")


def calls(folder: Path, name: str) -> list:
    log = folder / f"{name}.log"
    return [json.loads(line) for line in log.read_text("utf-8").splitlines()] if log.exists() else []


class ToolCase(unittest.TestCase):
    @contextlib.contextmanager
    def tools(self, spec=None, names=("semgrep", "gitleaks"), env=None):
        """Fake tools in a folder outside the project, the only folder on PATH."""
        with tempfile.TemporaryDirectory(prefix="redevkit-fake-tools-") as tmp:
            folder = Path(tmp)
            (folder / "fake.py").write_text(FAKE, encoding="utf-8")
            for name in names:
                shim(folder, name)
            with mock.patch.dict(os.environ, {"PATH": str(folder), "S23_SPEC": json.dumps(spec or {})}), \
                    mock.patch.object(external_tools, "registry_reachable", return_value=True):
                for name in ("REDEVKIT_EXTERNAL_TOOLS", "REDEVKIT_SEMGREP", "REDEVKIT_GITLEAKS", "REDEVKIT_SEMGREP_CONFIG"):
                    os.environ.pop(name, None)
                os.environ.update(env or {})
                yield folder

    def scan(self, project, *argv):
        code, out = run_main(security_scan, [str(project.root), *argv])
        return code, json.loads(out), out

    def text(self, project, *argv):
        return run_main(security_scan, [str(project.root), "--output", "summary", *argv])

    @staticmethod
    def findings(report, scan="code_patterns"):
        return report["scans"][scan]["findings"]

    @staticmethod
    def warnings(report, scan="code_patterns"):
        return report["scans"][scan].get("warnings", [])

    @staticmethod
    def comparable(report):
        report = dict(report)
        report.pop("timestamp")
        return report


def semgrep(*results, **other):
    return {"semgrep": {"results": list(results), **other}}


def gitleaks(*results, **other):
    return {"gitleaks": {"results": list(results), **other}}


def hit(line, rule="python.lang.security.audit.demo", path="a.py", **other):
    return {"path": path, "line": line, "rule": rule, **other}


class TestS23Detection(ToolCase):
    def test_tools_on_path_add_warnings_and_say_that_they_ran(self):
        spec = semgrep(hit(5, cwe=["CWE-78: OS Command Injection"]), hit(1, "python.lang.security.other", cwe=["CWE-79: XSS"]))
        with self.tools(spec), TempProject() as project:
            project.write("a.py", VULNERABLE)
            code, report, _ = self.scan(project)
            _, text = self.text(project)
        self.assertEqual(code, 1)
        by_line = {(f["line"], f["category"]): f for f in self.findings(report)}
        self.assertEqual(by_line[(5, "Command injection risk")]["engines"], ["builtin", "semgrep"])
        self.assertEqual(by_line[(5, "Command injection risk")]["pattern"], "os.system usage")
        self.assertEqual(by_line[(5, "Command injection risk")]["rule_id"], "python.lang.security.audit.demo")
        self.assertNotIn((1, "XSS risk"), by_line)  # only the tool saw it: a warning, no finding
        [added] = self.warnings(report)
        self.assertEqual((added["engines"], added["pattern"], added["severity"], added["cwe"], added["advisory"]),
                         (["semgrep"], "other", "high", ["CWE-79"], True))
        self.assertNotIn("engines", by_line[(6, "Code injection risk")])  # a finding of the built-in rules alone keeps its shape
        engines = report["summary"]["engines"]
        self.assertEqual(engines["semgrep"], {"status": "ran", "version": "1.999.0", "rules": "p/default",
                                              "files_given": 1, "files_scanned": 1})
        self.assertEqual((engines["gitleaks"]["status"], engines["gitleaks"]["version"]), ("ran", "8.99.0"))
        self.assertNotIn("note", report["summary"])
        self.assertIn("External tools: ", text)
        self.assertNotIn("XSS risk", report["scans"]["code_patterns"]["by_category"])

    def test_without_tools_the_audit_is_what_it_was_plus_one_line(self):
        with self.tools(names=()), TempProject() as project:
            project.write("a.py", VULNERABLE)
            off_code, off, _ = self.scan(project, "--no-external-tools")
            off_text_code, off_text = self.text(project, "--no-external-tools")
            code, report, _ = self.scan(project)
            text_code, text = self.text(project)
        self.assertEqual((code, text_code), (off_code, off_text_code))
        note = report["summary"].pop("note")
        self.assertIn("semgrep and gitleaks not installed", note)
        self.assertEqual(self.comparable(report), self.comparable(off))
        extra = [line for line in text.splitlines() if line not in off_text.splitlines()]
        self.assertEqual(extra, [f"External tools: {note}"])
        self.assertEqual(len(text.splitlines()), len(off_text.splitlines()) + 1)
        self.assertNotIn("SKIPPED", extra[0])

    def test_one_tool_of_the_two(self):
        with self.tools(names=("gitleaks",)), TempProject() as project:
            project.write("a.py", SAFE)
            code, report, _ = self.scan(project)
        self.assertEqual(code, 0)
        self.assertEqual(list(report["summary"]["engines"]), ["gitleaks"])
        self.assertIn("semgrep not installed", report["summary"]["note"])

    def test_a_scan_type_asks_only_its_tool_and_an_empty_project_none(self):
        with self.tools() as folder:
            with TempProject() as project:
                project.write("a.py", SAFE)
                self.scan(project, "--scan-type", "secrets")
                self.assertEqual((len(calls(folder, "semgrep")), len(calls(folder, "gitleaks"))), (0, 1))
                self.scan(project, "--scan-type", "config")
                self.scan(project, "--scan-type", "deps")
                self.assertEqual((len(calls(folder, "semgrep")), len(calls(folder, "gitleaks"))), (0, 1))
            with TempProject() as project:
                project.write("notes.md", "text")
                code, report, _ = self.scan(project)
                self.assertEqual(code, 3)
                self.assertNotIn("engines", report["summary"])
                self.assertNotIn("note", report["summary"])
                self.assertEqual((len(calls(folder, "semgrep")), len(calls(folder, "gitleaks"))), (0, 1))

    def test_a_tool_planted_in_the_project_is_never_run(self):
        with self.tools(names=()) as folder, TempProject() as project:
            project.write("a.py", SAFE)
            binaries = project.root / "node_modules" / ".bin"
            binaries.mkdir(parents=True)
            for place in (project.root, binaries):
                (place / "fake.py").write_text(FAKE, encoding="utf-8")
                shim(place, "semgrep")
                shim(place, "gitleaks")
            before = os.getcwd()
            os.chdir(project.root)
            try:
                for path in (os.pathsep.join(["", ".", "node_modules/.bin"]),
                             os.pathsep.join([str(project.root), str(binaries)])):
                    with self.subTest(path), mock.patch.dict(os.environ, {"PATH": path}):
                        code, report, _ = self.scan(project)
                        self.assertEqual(code, 0)
                        self.assertEqual([calls(place, name) for place in (folder, project.root, binaries)
                                          for name in ("semgrep", "gitleaks")], [[]] * 6)
                # A PATH folder of the project is named in the note; a relative one is never searched at all.
                self.assertIn("semgrep and gitleaks found only inside the project", report["summary"]["note"])
                self.assertEqual((report["summary"].get("engines"), report["summary"]["skipped"]), (None, []))
            finally:
                os.chdir(before)

    def test_a_tool_inside_the_repository_of_the_audited_folder_is_never_run(self):
        for kind in ("folder", "file"):  # a clone, and a worktree or a submodule
            with self.subTest(kind), self.tools() as outside, TempProject() as project:
                if kind == "folder":
                    (project.root / ".git").mkdir()
                else:
                    project.write(".git", "gitdir: /elsewhere/.git/worktrees/x\n")
                project.write("src/deep/a.py", SAFE)
                audited = str(project.root / "src" / "deep")
                venv = plant(project.root / VENV)
                with mock.patch.dict(os.environ, {"PATH": str(venv)}):
                    code, out = run_main(security_scan, [audited])
                    report = json.loads(out)
                    self.assertEqual((code, calls(venv, "semgrep") + calls(venv, "gitleaks")), (0, []))
                    self.assertIn("semgrep and gitleaks found only inside the project", report["summary"]["note"])
                    self.assertEqual((report["summary"].get("engines"), report["summary"]["skipped"]), (None, []))
                # One outside the repository still works, also behind the one inside; the latter is not on its PATH.
                with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([str(venv), str(outside)])}):
                    report = json.loads(run_main(security_scan, [audited])[1])
                self.assertEqual({e["status"] for e in report["summary"]["engines"].values()}, {"ran"})
                self.assertEqual(calls(venv, "semgrep") + calls(venv, "gitleaks"), [])
                self.assertNotIn(".venv", calls(outside, "semgrep")[0]["env"]["PATH"])
                with mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP": str(shim(venv, "semgrep"))}):
                    report = json.loads(run_main(security_scan, [audited, "--scan-type", "patterns"])[1])
                self.assertIn("inside the project", report["summary"]["engines"]["semgrep"]["reason"])
                self.assertEqual(calls(venv, "semgrep"), [])

    def test_without_a_repository_the_project_is_the_audited_folder(self):
        with self.tools(names=()), TempProject() as project:
            project.write("src/a.py", SAFE)
            venv = plant(project.root / VENV)
            with mock.patch.dict(os.environ, {"PATH": str(venv)}):
                report = json.loads(run_main(security_scan, [str(project.root / "src")])[1])
            self.assertEqual({e["status"] for e in report["summary"]["engines"].values()}, {"ran"})

    def test_the_home_folder_is_not_taken_for_the_repository(self):
        with self.tools(names=()), TempProject() as home:
            (home.root / ".git").mkdir()  # dotfiles
            home.write("code/app/a.py", SAFE)
            installed = plant(home.root / ".local" / "bin")
            environment = {"PATH": str(installed), "HOME": str(home.root), "USERPROFILE": str(home.root)}
            with mock.patch.dict(os.environ, environment):
                executable, problem = external_tools.find_tool("semgrep", home.root / "code" / "app")
        self.assertEqual((problem, Path(executable or "").stem), ("", "semgrep"))

    def test_the_variable_that_names_a_tool(self):
        with self.tools(names=()) as folder, TempProject() as project:
            project.write("a.py", SAFE)
            (folder / "elsewhere").mkdir()
            (folder / "elsewhere" / "fake.py").write_text(FAKE, encoding="utf-8")
            outside = shim(folder / "elsewhere", "semgrep")
            with mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP": str(outside)}):
                _, report, _ = self.scan(project, "--scan-type", "patterns")
                self.assertEqual(report["summary"]["engines"]["semgrep"]["status"], "ran")
                self.assertEqual(len(calls(folder / "elsewhere", "semgrep")), 1)
            (project.root / "fake.py").write_text(FAKE, encoding="utf-8")
            inside = shim(project.root, "semgrep")
            for value, word in ((str(inside), "inside the project"), (outside.name, "absolute path"),
                                (str(folder / "missing"), "absolute path")):
                with self.subTest(value), mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP": value}):
                    _, report, _ = self.scan(project, "--scan-type", "patterns")
                    engine = report["summary"]["engines"]["semgrep"]
                    self.assertEqual(engine["status"], "skipped")
                    self.assertIn(word, engine["reason"])
                    self.assertEqual(calls(project.root, "semgrep"), [])

    def test_the_switch(self):
        spec = semgrep(hit(5, cwe=["CWE-78"]), hit(1))
        with self.tools(spec) as folder, TempProject() as project:
            project.write("a.py", VULNERABLE)
            _, flag, _ = self.scan(project, "--no-external-tools")
            for value in ("off", "OFF", " off "):
                with self.subTest(value), mock.patch.dict(os.environ, {"REDEVKIT_EXTERNAL_TOOLS": value}):
                    _, variable, _ = self.scan(project)
                    self.assertEqual(self.comparable(variable), self.comparable(flag))
                    self.assertNotIn("External tools", self.text(project)[1])
            self.assertEqual(calls(folder, "semgrep") + calls(folder, "gitleaks"), [])
        self.assertNotIn("engines", flag["summary"])
        self.assertNotIn("note", flag["summary"])


class TestS23SemgrepRun(ToolCase):
    def test_the_command_and_its_environment(self):
        env = {"SEMGREP_APP_TOKEN": "t0ken", "SEMGREP_URL": "http://elsewhere", "SEMGREP_RULES": "p/other",
               "PYTHONPATH": ".", "REDEVKIT_SEMGREP_CONFIG": ""}
        with self.tools(env=env) as folder, TempProject() as project:
            project.write("src/b.js", "const a = 1;\n")
            project.write("a.py", SAFE)
            project.write(".semgrep.yml", "rules: []\n")
            project.write(".semgrepignore", "*\n")
            project.write("data.json", "{}")
            self.scan(project, "--scan-type", "patterns")
            call = calls(folder, "semgrep")[0]
            project_path = os.path.realpath(project.root)
        args, child = call["args"], call["env"]
        self.assertEqual(args[:9], ["scan", "--metrics=off", "--disable-version-check", "--disable-nosem",
                                    "--no-rewrite-rule-ids", "--json", "--config", "p/default", "--"])
        self.assertEqual(sorted(args[9:]), ["a.py", "src/b.js"])  # the files of the pattern scan, never a folder
        self.assertEqual(os.path.realpath(call["cwd"]), project_path)
        self.assertEqual((child["SEMGREP_SEND_METRICS"], child["SEMGREP_ENABLE_VERSION_CHECK"], child["PYTHONUTF8"]), ("off", "0", "1"))
        for name in ("SEMGREP_APP_TOKEN", "SEMGREP_URL", "SEMGREP_RULES", "PYTHONPATH"):
            self.assertNotIn(name, child)
        for name in ("SEMGREP_SETTINGS_FILE", "SEMGREP_LOG_FILE"):
            temporary = Path(child[name]).parent
            self.assertFalse(temporary.exists(), f"{temporary} was left behind")
            self.assertFalse(external_tools.inside(temporary, project_path))
        count = int(child["GIT_CONFIG_COUNT"])
        self.assertEqual(count, 2)  # the one of the tests, and the override
        self.assertEqual((child["GIT_CONFIG_KEY_1"], child["GIT_CONFIG_VALUE_1"]), ("core.fsmonitor", "false"))
        self.assertFalse(Path(child["GIT_DIR"]).exists())
        self.assertEqual(child["NoDefaultCurrentDirectoryInExePath".upper() if WINDOWS else "NoDefaultCurrentDirectoryInExePath"], "1")
        self.assertFalse([p for p in child["PATH"].split(os.pathsep) if not os.path.isabs(p) or external_tools.inside(p, project_path)])

    def test_the_rules_come_from_the_variable_or_the_registry_never_from_the_project(self):
        with self.tools() as folder, TempProject() as project:
            project.write("a.py", SAFE)
            own = folder / "rules.yml"
            own.write_text("rules: []\n", encoding="utf-8")
            planted = project.write("rules.yml", "rules: []\n")
            for value, used in ((str(own), str(own)), ("p/security-audit", "p/security-audit")):
                with self.subTest(value), mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP_CONFIG": value}):
                    self.scan(project, "--scan-type", "patterns")
                    self.assertEqual(calls(folder, "semgrep")[-1]["args"][7], used)
            before = len(calls(folder, "semgrep"))
            for value in (str(planted), "rules.yml", "./rules.yml"):
                with self.subTest(value), mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP_CONFIG": value}):
                    code, report, _ = self.scan(project, "--scan-type", "patterns")
                    engine = report["summary"]["engines"]["semgrep"]
                    self.assertEqual((code, engine["status"]), (0, "skipped"))
                    self.assertIn("REDEVKIT_SEMGREP_CONFIG", engine["reason"])
            self.assertEqual(len(calls(folder, "semgrep")), before)

    def assert_built_in_stands(self, spec, word, **env):
        """The tool is named as not run, the verdict and the findings are those without it."""
        with self.tools(spec, env=env), TempProject() as project:
            for name, source in (("a.py", VULNERABLE), ("ok.py", SAFE)):
                project.write(name, source)
            _, off, _ = self.scan(project, "--scan-type", "patterns", "--no-external-tools")
            code, report, out = self.scan(project, "--scan-type", "patterns")
            text_code, text = self.text(project, "--scan-type", "patterns")
            project.write("a.py", SAFE)
            clean_code, _, _ = self.scan(project, "--scan-type", "patterns")
        engine = report["summary"]["engines"]["semgrep"]
        self.assertEqual((code, text_code, clean_code), (1, 1, 0))  # never red by itself
        self.assertEqual(engine["status"], "skipped")
        self.assertIn(word, engine["reason"])
        self.assertEqual(self.findings(report), self.findings(off))
        self.assertIn(f"semgrep: {engine['reason']}", report["summary"]["skipped"])
        self.assertIn(f"SKIPPED (semgrep: {engine['reason']})", text)
        for output in (out, text):
            self.assertNotIn("SECRETLEAK", output)

    def test_fatal_exit(self):
        self.assert_built_in_stands(semgrep(mode="fatal"), "exit 2")

    def test_invalid_rules(self):
        self.assert_built_in_stands(semgrep(mode="fatal", code=7), "rules file")

    def test_output_that_is_not_json(self):
        self.assert_built_in_stands(semgrep(mode="garbage"), "not JSON")

    def test_no_rule_loaded_is_no_clean_scan(self):
        self.assert_built_in_stands(semgrep(mode="zero"), "no rule")

    def test_a_partial_scan_keeps_its_findings_and_says_partial(self):
        spec = semgrep(hit(1), mode="partial", missing="ok.py")
        with self.tools(spec), TempProject() as project:
            project.write("a.py", SAFE)
            project.write("ok.py", SAFE)
            code, report, out = self.scan(project, "--scan-type", "patterns")
            _, text = self.text(project, "--scan-type", "patterns")
        engine = report["summary"]["engines"]["semgrep"]
        self.assertEqual((code, engine["status"], engine["files_given"], engine["files_scanned"]), (0, "partial", 2, 1))
        self.assertIn("1 of 2", engine["reason"])
        self.assertEqual((len(self.findings(report)), len(self.warnings(report))), (0, 1))
        self.assertIn("SKIPPED (semgrep: ", text)
        self.assertNotIn("SECRETLEAK", out + text)

    def test_timeout_kills_the_tree_and_removes_the_temporary_folder(self):
        with self.tools(semgrep(mode="hang")) as folder, TempProject() as project, \
                mock.patch.object(external_tools, "SEMGREP_TIMEOUT", 2):
            project.write("a.py", SAFE)
            started = time.monotonic()
            code, report, _ = self.scan(project, "--scan-type", "patterns")
            elapsed = time.monotonic() - started
            heartbeat = folder / "heartbeat"
            before = heartbeat.stat().st_size if heartbeat.exists() else 0
            time.sleep(0.7)
            after = heartbeat.stat().st_size if heartbeat.exists() else 0
            temporary = Path(calls(folder, "semgrep")[0]["env"]["SEMGREP_LOG_FILE"]).parent
        self.assertEqual((code, report["summary"]["engines"]["semgrep"]["status"]), (0, "skipped"))
        self.assertIn("timed out after 2s", report["summary"]["engines"]["semgrep"]["reason"])
        self.assertLess(elapsed, 7)
        self.assertEqual(before, after, "a process of the tool survived the timeout")
        self.assertFalse(temporary.exists())

    def test_offline_says_so_without_starting_semgrep(self):
        with self.tools() as folder, TempProject() as project:
            project.write("a.py", SAFE)
            with mock.patch.object(external_tools, "registry_reachable", return_value=False):
                code, report, _ = self.scan(project, "--scan-type", "patterns")
                _, text = self.text(project, "--scan-type", "patterns")
                self.assertEqual(calls(folder, "semgrep"), [])
                self.assertEqual((code, report["summary"]["engines"]["semgrep"]["status"]), (0, "skipped"))
                self.assertIn("SKIPPED (semgrep: no network for the rules)", text)
                own = folder / "rules.yml"
                own.write_text("rules: []\n", encoding="utf-8")
                with mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP_CONFIG": str(own)}):  # a local file needs no network
                    _, report, _ = self.scan(project, "--scan-type", "patterns")
                self.assertEqual(report["summary"]["engines"]["semgrep"]["status"], "ran")

    def test_many_files_go_in_several_commands(self):
        with self.tools() as folder, TempProject() as project:
            names = [f"src/{'long_name_' * 8}{number:03}.py" for number in range(400)]
            for name in names:
                project.write(name, SAFE)
            _, report, _ = self.scan(project, "--scan-type", "patterns")
            given = [call["args"][9:] for call in calls(folder, "semgrep")]
        self.assertGreater(len(given), 1)
        self.assertEqual(sorted(name for batch in given for name in batch), sorted(names))
        self.assertTrue(all(sum(len(name) + 3 for name in batch) < (8000 if WINDOWS else 30_000) for batch in given))
        engine = report["summary"]["engines"]["semgrep"]
        self.assertEqual((engine["status"], engine["files_given"], engine["files_scanned"]), ("ran", 400, 400))


class TestS23Union(ToolCase):
    def run_patterns(self, source, *results, name="a.py"):
        with self.tools(semgrep(*results)), TempProject() as project:
            project.write(name, source)
            _, off, _ = self.scan(project, "--scan-type", "patterns", "--no-external-tools")
            code, report, out = self.scan(project, "--scan-type", "patterns")
        return code, self.findings(off), self.findings(report), report, out

    def test_a_finding_that_both_see_keeps_the_built_in_level(self):
        source = "function f(e, v) {\n  e.innerHTML = v;\n}\n"  # the built-in rule: medium
        code, off, found, report, _ = self.run_patterns(source, hit(2, path="a.js", cwe=["CWE-79: XSS"]), name="a.js")
        self.assertEqual([f["severity"] for f in off], ["medium"])
        self.assertEqual([(f["severity"], f["engines"], f["pattern"]) for f in found],
                         [("medium", ["builtin", "semgrep"], "innerHTML assignment")])
        self.assertEqual((code, report["summary"]["high"], report["summary"]["total_findings"]), (0, 0, 1))
        self.assertEqual((self.warnings(report), "tool_warnings" in report["summary"]), ([], False))

    def test_a_tool_never_removes_lowers_or_raises_a_built_in_finding(self):
        other = (hit(6, severity="INFO", cwe=["CWE-95"]), hit(5, severity="CRITICAL", cwe=["CWE-78"]))
        for results in ((), other):
            with self.subTest(len(results)):
                code, off, found, report, _ = self.run_patterns(VULNERABLE, *results)
                self.assertEqual(code, 1)
                self.assertEqual([(f["line"], f["pattern"], f["severity"], f["snippet"]) for f in found],
                                 [(f["line"], f["pattern"], f["severity"], f["snippet"]) for f in off])
                self.assertEqual(self.warnings(report), [])

    def test_one_warning_for_each_line_and_class(self):
        results = (hit(1, "r.one", severity="WARNING", cwe=["CWE-89"]), hit(1, "r.two", cwe=["CWE-89"]),
                   hit(1, "r.three", cwe=["CWE-79"]), hit(1, "r.four", cwe=["CWE-1336: SSTI"], end=2),
                   hit(2, "r.five", severity="INFO", cwe=["CWE-1336"]))
        _, _, _, report, _ = self.run_patterns("a = 1\nb = 2\n", *results)
        self.assertEqual(sorted((f["line"], f["category"], f["severity"], f["rule_id"]) for f in self.warnings(report)),
                         [(1, "CWE-1336", "high", "r.four"), (1, "SQL injection risk", "high", "r.two"), (1, "XSS risk", "high", "r.three")])

    def test_the_levels_are_those_of_the_tool_and_none_fails(self):
        raw = "python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query"
        results = (hit(1, raw, cwe=["CWE-89"], confidence="LOW"), hit(2, "r.warn", severity="WARNING"),
                   hit(3, "r.info", severity="INFO"), hit(4, "r.critical", severity="CRITICAL", confidence=None))
        code, _, found, report, _ = self.run_patterns("a = 1\nb = 2\nc = 3\nd = 4\n", *results)
        self.assertEqual({f["line"]: f["severity"] for f in self.warnings(report)}, {1: "high", 2: "medium", 3: "low", 4: "high"})
        self.assertEqual((code, found, report["summary"]["total_findings"]), (0, [], 0))
        self.assertEqual(report["summary"]["tool_warnings"], {"total": 4, "critical": 0, "high": 2, "medium": 1, "low": 1})

    def test_percent_literals_of_ruby_are_masked_in_the_snippet_of_a_tool_finding(self):
        lines = ["a = login(%q(SecretOne123456) + x)", "b = login(password: %q{Pct!SecretTwo4455})",
                 "c = login(%(SecretThree(11)Secret), %Q[SecretFour998877])", "d = login(%|SecretFive12345|, %w[SecretSix1 SecretSix2])",
                 "e = login(x % (y + z), n %= 3)"]
        results = [hit(number, "r.ruby", path="a.rb", cwe=["CWE-327"]) for number in range(1, len(lines) + 1)]
        _, _, _, report, out = self.run_patterns("\n".join(lines) + "\n", *results, name="a.rb")
        self.assertNotIn("Secret", out.replace("SECRETLEAK", ""))
        snippets = {f["line"]: f["snippet"] for f in self.warnings(report)}
        self.assertEqual(snippets[1], "a = login(%q(<redacted>) + x)")
        self.assertEqual(snippets[2], "b = login(password: %q{<redacted>})")
        self.assertEqual(snippets[5], "e = login(x % (y + z), n %= 3)")

    def test_the_built_in_reading_of_ruby_strings_is_untouched_by_the_masking_of_snippets(self):
        source = 'def a(dir)\n  system("ls " + dir)\n  system("ping %s" % dir)\nend\n'
        with self.tools(), TempProject() as project:
            project.write("a.rb", source)
            _, report, _ = self.scan(project, "--scan-type", "patterns")
        self.assertEqual([f["line"] for f in self.findings(report)], [2, 3])

    def test_only_security_rules_and_no_secret_rules(self):
        results = (hit(1, "r.style", category="maintainability"), hit(1, "generic.secrets.security.detected-key"),
                   hit(1, "r.none", category=None))
        _, _, found, report, _ = self.run_patterns("a = 1\n", *results)
        self.assertEqual(found + self.warnings(report), [])

    def test_the_reviewed_marker_covers_a_tool_finding_too(self):
        source = "a = load(x)  # redevkit: allow-pattern (x is a constant of this file)\n"
        code, _, _, report, _ = self.run_patterns(source, hit(1))
        self.assertEqual((code, "tool_warnings" in report["summary"]), (0, False))  # accepted: not counted
        self.assertEqual([(f["severity"], f["severity_before"], f["accepted"]) for f in self.warnings(report)],
                         [("low", "high", "x is a constant of this file")])

    def test_the_snippet_is_masked_and_the_text_of_the_tool_is_dropped(self):
        source = 'login("admin", password="hunter2hunter2")  # hunter2hunter2\n'
        _, _, _, report, out = self.run_patterns(source, hit(1))
        self.assertEqual(self.warnings(report)[0]["snippet"], "login(<redacted>, password=<redacted>)")
        self.assertNotIn("hunter2", out)
        self.assertNotIn("SECRETLEAK", out)


def jwt(role: str) -> str:
    parts = [json.dumps({"alg": "HS256", "typ": "JWT"}), json.dumps({"iss": "supabase", "role": role, "exp": 2000000000})]
    return ".".join([base64.urlsafe_b64encode(p.encode()).rstrip(b"=").decode() for p in parts] + ["s3cr3tS1gnature0f43ch4racters"])


class TestS23Gitleaks(ToolCase):
    def run_secrets(self, files, *results, spec=None):
        with self.tools(spec or gitleaks(*results)) as folder, TempProject() as project:
            for name, source in files.items():
                project.write(name, source)
            _, off, _ = self.scan(project, "--scan-type", "secrets", "--no-external-tools")
            code, report, out = self.scan(project, "--scan-type", "secrets")
            _, text = self.text(project, "--scan-type", "secrets")
            self.calls = calls(folder, "gitleaks")
            self.project = os.path.realpath(project.root)
            self.temporary = not Path(self.calls[0]["cwd"]).exists()
        self.assertNotIn("SECRETLEAK", out + text)
        return code, self.findings(off, "secrets"), self.findings(report, "secrets"), report

    def secret_warnings(self, report):
        return self.warnings(report, "secrets")

    def test_the_command(self):
        files = {"a.py": SAFE, "node_modules/x/b.js": "1", "src/deep/c.js": "1", "public/logo.png": "x", ".next/d.js": "1"}
        self.run_secrets(files)
        call = self.calls[0]
        args = call["args"]
        self.assertEqual(args[0], "dir")
        self.assertEqual(os.path.realpath(args[1]), self.project)
        for flag in ("--ignore-gitleaks-allow", "--redact=100", "--no-banner", "--no-color"):
            self.assertIn(flag, args)
        options = {name: args[args.index(name) + 1] for name in ("--exit-code", "--report-format", "--log-level", "--timeout")}
        self.assertEqual(options, {"--exit-code": "10", "--report-format": "json", "--log-level": "warn", "--timeout": "60"})
        self.assert_report_in_the_work_folder(call)
        self.assertEqual(call["ignore"], [])  # no ignore file: the project's own cannot hide a finding
        self.assertFalse(external_tools.inside(call["cwd"], self.project))
        self.assertTrue(self.temporary)
        config = call["config"]
        self.assertIn("useDefault = true", config)
        paths = config.split("paths = ")[1]
        for folder in ("node_modules", "public", ".next"):  # not one file of the audit in them
            self.assertIn(f"\\\\Q{folder}\\\\E", paths)
        self.assertNotIn("\\\\Qsrc\\\\E", paths)

    def assert_report_in_the_work_folder(self, call):
        target = call["args"][call["args"].index("--report-path") + 1]
        self.assertEqual(os.path.normcase(os.path.realpath(os.path.dirname(target))), os.path.normcase(os.path.realpath(call["cwd"])))

    def test_the_folders_left_out_in_the_form_that_each_version_obeys(self):
        files = {"a.py": SAFE, "src/c.py": SAFE, "node_modules/x/b.js": "1", "src/node_modules/d.js": "1"}
        for version, table in (("8.19.1", "[allowlist]"), ("8.24.3", "[allowlist]"), ("8.25.0", "[[allowlists]]"),
                               ("8.30.1", "[[allowlists]]"), ("set by build", "[[allowlists]]")):
            with self.subTest(version):
                self.run_secrets(files, spec=gitleaks(version=version))
                config = self.calls[0]["config"]
                self.assertEqual([line for line in config.splitlines() if "allowlist" in line], [table])
        # The expression is one of Go: \Q...\E quotes what is between them. It takes either separator of a path.
        text = json.loads(config.split("paths = [")[1].rsplit("]", 1)[0])
        pattern = re.sub(r"\\Q(.*?)\\E", lambda found: re.escape(found.group(1)), text)
        root = self.project.replace("\\", "/")
        for separator in ("/", "\\"):
            under = lambda relative: (root + "/" + relative).replace("/", separator)
            for relative, left_out in (("node_modules/x/b.js", True), ("src/node_modules/d.js", True), ("src/c.py", False), ("a.py", False)):
                with self.subTest(separator + relative):
                    self.assertEqual(bool(re.search(pattern, under(relative))), left_out)

    def test_older_versions_get_no_time_limit_flag(self):
        for version, flag in (("8.19.1", False), ("8.21.2", False), ("8.28.0", False), ("8.29.0", True), ("set by build", False)):
            with self.subTest(version):
                spec = gitleaks({"rule": "github-pat", "path": "a.py", "line": 1}, version=version)
                _, _, _, report = self.run_secrets({"a.py": SAFE}, spec=spec)
                self.assertEqual((report["summary"]["engines"]["gitleaks"]["status"], len(self.secret_warnings(report))), ("ran", 1))
                self.assertEqual("--timeout" in self.calls[0]["args"], flag)
                self.assert_report_in_the_work_folder(self.calls[0])

    def test_two_keys_of_a_line_are_two_findings(self):
        def at(rule, column, line=1):
            return {"rule": rule, "path": "a.py", "line": line, "column": column, "end_column": column + 8}

        results = (at("databricks-api-token", 1), at("linear-api-key", 20), at("linear-api-key", 40), at("linear-api-key", 40),
                   at("doppler-api-token", 60), at("generic-api-key", 1, line=2), at("github-pat", 1, line=2))
        _, _, _, report = self.run_secrets({"a.py": SAFE}, *results)
        self.assertEqual(sorted((f["line"], f["rule_id"]) for f in self.secret_warnings(report)), [
            (1, "databricks-api-token"), (1, "doppler-api-token"), (1, "linear-api-key"), (1, "linear-api-key"),
            (2, "generic-api-key"), (2, "github-pat")])

    def test_a_built_in_finding_takes_the_key_that_shares_its_characters(self):
        files = {"a.py": 'key = "AKIAZZ7QK2M9X4PLBT3R"\n'}
        _, off, found, report = self.run_secrets(files, {"rule": "aws-access-token", "path": "a.py", "line": 1, "column": 8, "end_column": 27},
                                                 {"rule": "linear-api-key", "path": "a.py", "line": 1, "column": 40, "end_column": 50})
        self.assertEqual(found, [{**off[0], "engines": ["builtin", "gitleaks"], "rule_id": "aws-access-token"}])
        self.assertEqual([f["rule_id"] for f in self.secret_warnings(report)], ["linear-api-key"])

    def test_another_key_on_the_line_of_a_built_in_finding_is_not_hidden_in_it(self):
        line = '{"password": "admin", "other": "qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"}\n'  # built-in: a medium password
        first = line.index("qqqq") + 1
        code, off, found, report = self.run_secrets({"c.json": line}, {"rule": "databricks-api-token", "path": "c.json",
                                                                      "line": 1, "column": first, "end_column": first + 35})
        self.assertEqual([(f["type"], f["severity"]) for f in off], [("Password", "medium")])
        self.assertEqual((code, found), (0, off))
        self.assertEqual([(f["rule_id"], f["severity"]) for f in self.secret_warnings(report)], [("databricks-api-token", "critical")])

    def test_an_ignore_file_that_can_hide_findings_makes_the_scan_partial(self):
        cases = (("{native}:github-pat:1", "partial"), ("{posix}:github-pat:1", "partial"), ("0a1b:{native}:github-pat:1", "partial"),
                 ("a.py:github-pat:1", "ran"), ("# {native}:github-pat:1", "ran"))
        for line, status in cases:
            with self.subTest(line), self.tools(gitleaks()), TempProject() as project:
                project.write("a.py", SAFE)
                real = os.path.realpath(project.root)
                entry = line.format(native=os.path.join(real, "a.py"), posix=Path(real, "a.py").as_posix())
                project.write(".gitleaksignore", entry + "\n")
                _, report, _ = self.scan(project, "--scan-type", "secrets")
                engine = report["summary"]["engines"]["gitleaks"]
                self.assertEqual(engine["status"], status)
                if status == "partial":
                    self.assertIn(".gitleaksignore", engine["reason"])
                    self.assertIn(f"gitleaks: {engine['reason']}", report["summary"]["skipped"])

    def test_new_and_known_secrets(self):
        files = {"a.py": 'key = "AKIAZZ7QK2M9X4PLBT3R"\nvalue = 1\nother = 2\n'}
        code, off, found, report = self.run_secrets(files, {"rule": "aws-access-token", "path": "a.py", "line": 1},
                                                    {"rule": "private-key", "path": "a.py", "line": 2},
                                                    {"rule": "generic-api-key", "path": "a.py", "line": 3},
                                                    {"rule": "gcp-api-key", "path": "a.py", "line": 3})
        self.assertEqual([(f["line"], f["type"]) for f in off], [(1, "AWS Access Key")])
        self.assertEqual(code, 1)  # the built-in rule's
        self.assertEqual([(f["line"], f["type"], f["severity"], f["engines"], f["rule_id"]) for f in found],
                         [(1, "AWS Access Key", "critical", ["builtin", "gitleaks"], "aws-access-token")])
        warned = self.secret_warnings(report)
        self.assertEqual([(f["line"], f["type"], f["severity"], f["engines"], f["advisory"]) for f in warned], [
            (2, "gitleaks: private-key", "critical", ["gitleaks"], True),
            (3, "gitleaks: generic-api-key", "high", ["gitleaks"], True),
            (3, "gitleaks: gcp-api-key", "medium", ["gitleaks"], True),
        ])
        self.assertEqual({f["preview"] for f in warned}, {"<redacted>"})
        self.assertEqual(report["scans"]["secrets"]["by_severity"], {"critical": 1, "high": 0, "medium": 0, "low": 0})
        self.assertEqual(report["summary"]["total_findings"], 1)

    def test_only_the_files_of_the_audit(self):
        files = {"a.py": SAFE, "README.md": "text\n", "node_modules/x/b.js": "1\n", ".env": "A=1\n"}
        _, _, _, report = self.run_secrets(files, {"rule": "github-pat", "path": "README.md", "line": 1},
                                           {"rule": "github-pat", "path": "node_modules/x/b.js", "line": 1},
                                           {"rule": "github-pat", "path": ".env", "line": 1})
        self.assertEqual([f["file"] for f in self.secret_warnings(report)], [".env"])

    def test_the_exceptions_of_the_kit_hold_for_the_tool(self):
        anon, service = jwt("anon"), jwt("service_role")
        lines = [
            'a = "x9Qk2mVb7Lp4Tz8Rw3Nc"  # redevkit: allow-secret (fixture)',
            f'b = "{anon}"',
            'RECAPTCHA_SITE_KEY = "6LcAbCdEfGhIjKlMnOpQrStUvWxYz0123456789"',
            'ga = "G-AB12CD34EF"',
            f'c = "{service}"',
            'SITE_KEY = "6LcPublic"; API_SECRET = "x9Qk2mVb7Lp4Tz8Rw3Nc"',
        ]
        second = lines[5].index("x9Qk") + 1
        results = [{"rule": "generic-api-key", "path": "a.py", "line": 1}, {"rule": "jwt", "path": "a.py", "line": 2, "column": 6},
                   {"rule": "generic-api-key", "path": "a.py", "line": 3}, {"rule": "generic-api-key", "path": "a.py", "line": 4},
                   {"rule": "jwt", "path": "a.py", "line": 5, "column": 6},
                   {"rule": "generic-api-key", "path": "a.py", "line": 6, "column": second - 14, "end_column": second + 20}]
        _, _, found, report = self.run_secrets({"a.py": "\n".join(lines) + "\n"}, *results)
        both = found + self.secret_warnings(report)
        self.assertEqual(sorted(f["line"] for f in both if "gitleaks" in f.get("engines", [])), [5, 6])

    def assert_built_in_stands(self, mode, status, word):
        files = {"a.py": 'key = "AKIAZZ7QK2M9X4PLBT3R"\n'}
        code, off, found, report = self.run_secrets(files, spec=gitleaks(mode=mode))
        engine = report["summary"]["engines"]["gitleaks"]
        self.assertEqual((code, engine["status"]), (1, status))
        self.assertIn(word, engine["reason"])
        self.assertEqual(found, off)
        self.assertIn(f"gitleaks: {engine['reason']}", report["summary"]["skipped"])

    def test_error_exit(self):
        self.assert_built_in_stands("error", "skipped", "exit 1; Gitleaks 8.19.1 or newer is needed")

    def test_output_that_is_not_json(self):
        self.assert_built_in_stands("garbage", "skipped", "not JSON")

    def test_timeout(self):
        with mock.patch.object(external_tools, "GITLEAKS_TIMEOUT", 1), mock.patch.object(external_tools, "GITLEAKS_GRACE", 1):
            self.assert_built_in_stands("hang", "skipped", "timed out after 1s")

    def test_a_partial_scan_keeps_its_findings(self):
        code, _, _, report = self.run_secrets({"a.py": SAFE}, spec=gitleaks({"rule": "github-pat", "path": "a.py", "line": 1}, mode="partial"))
        self.assertEqual((code, report["summary"]["engines"]["gitleaks"]["status"], len(self.secret_warnings(report))),
                         (0, "partial", 1))


class TestS23Warnings(ToolCase):
    SERIOUS = {**semgrep(hit(1, cwe=["CWE-327"]), hit(2, severity="CRITICAL", cwe=["CWE-79"])),
               **gitleaks({"rule": "github-pat", "path": "a.py", "line": 2}, {"rule": "generic-api-key", "path": "b.json", "line": 1})}
    LINE = "TOOL WARNINGS (advisory): 4 finding(s) that only a tool saw (1 critical, 3 high); they never fail the audit"

    def project(self, project):
        project.write("a.py", SAFE)
        project.write("b.json", '{"k": "v"}\n')

    def test_what_only_the_tools_see_never_fails_and_cannot_be_missed(self):
        with self.tools(self.SERIOUS), TempProject() as project:
            self.project(project)
            _, off, _ = self.scan(project, "--no-external-tools")
            for threshold in ("low", "medium", "high", "critical"):
                with self.subTest(threshold):
                    off_code, _, _ = self.scan(project, "--fail-on", threshold, "--no-external-tools")
                    code, report, _ = self.scan(project, "--fail-on", threshold)
                    self.assertEqual(code, off_code)
            code, text = self.text(project)
        self.assertEqual(code, 0)
        summary = dict(report["summary"])
        self.assertEqual(summary.pop("tool_warnings"), {"total": 4, "critical": 1, "high": 3, "medium": 0, "low": 0})
        summary.pop("engines")
        self.assertEqual(summary, off["summary"])  # totals and status: the built-in rules only
        for name, scan in report["scans"].items():
            scan.pop("warnings", None)
            self.assertEqual(scan, off["scans"][name])
        lines = text.splitlines()
        self.assertIn(f"Status: {off['summary']['overall_status']}", lines)
        self.assertIn(self.LINE, lines)
        self.assertEqual(sum(line.startswith("  Warnings (only a tool saw them") for line in lines), 2)
        shown = [line for line in lines if line.startswith("    - {")]
        self.assertEqual(len(shown), 4)
        for word in ("'severity': 'critical'", "'rule_id': 'github-pat'", "'engines': ['gitleaks']", "'advisory': True"):
            self.assertTrue(any(word in line for line in shown), word)

    def test_a_built_in_finding_fails_as_before_beside_warnings(self):
        with self.tools(semgrep(hit(1, cwe=["CWE-79"]))), TempProject() as project:
            project.write("a.py", VULNERABLE)
            off_code, off, _ = self.scan(project, "--no-external-tools")
            code, report, _ = self.scan(project)
        self.assertEqual((code, off_code), (1, 1))
        self.assertEqual(report["summary"]["tool_warnings"]["total"], 1)
        self.assertEqual(report["summary"]["overall_status"], off["summary"]["overall_status"])

    def test_a_marker_or_an_exclusion_silences_a_warning(self):
        spec = {**semgrep(hit(1, cwe=["CWE-327"])), **gitleaks({"rule": "github-pat", "path": "a.py", "line": 2})}
        source = "a = 1  # redevkit: allow-pattern (a constant)\nb = 2  # redevkit: allow-secret\n"
        with self.tools(spec), TempProject() as project:
            project.write("a.py", source)
            _, marked, _ = self.scan(project)
            _, excluded, _ = self.scan(project, "--exclude", "a.py")
            _, text = self.text(project)
        self.assertEqual(self.warnings(marked, "secrets"), [])
        self.assertEqual([(f["severity"], f["accepted"]) for f in self.warnings(marked)], [("low", "a constant")])
        for report in (marked, excluded):
            self.assertNotIn("tool_warnings", report["summary"])
        self.assertNotIn("TOOL WARNINGS", text)

    def test_a_tool_that_breaks_changes_no_verdict(self):
        for name in ("run_semgrep", "run_gitleaks"):
            with self.subTest(name), self.tools(), TempProject() as project, \
                    mock.patch.object(external_tools, name, side_effect=RuntimeError("SECRETLEAK")):
                project.write("a.py", VULNERABLE)
                off_code, off, _ = self.scan(project, "--no-external-tools")
                code, report, out = self.scan(project)
                engine = report["summary"]["engines"][name[4:]]
                self.assertEqual((code, engine), (off_code, {"status": "skipped", "reason": "it failed (RuntimeError)"}))
                self.assertEqual(report["scans"], off["scans"])
                self.assertNotIn("SECRETLEAK", out)


class TestS23Runners(ToolCase):
    """The orchestrators show the warnings with the check, and pass or fail as with the tools off."""

    def test_checklist_and_verify_all_show_the_warnings_and_keep_their_verdict(self):
        with self.tools(TestS23Warnings.SERIOUS) as folder, TempProject() as project:
            rules = folder / "rules.yml"
            rules.write_text("rules: []\n", encoding="utf-8")  # a local file: no look for the registry
            project.write("a.py", SAFE)
            project.write("b.json", '{"k": "v"}\n')
            for suite in (load_audit("checklist"), load_audit("verify_all")):
                with self.subTest(suite.__name__), mock.patch.dict(os.environ, {"REDEVKIT_SEMGREP_CONFIG": str(rules)}):
                    argv = [str(project.root), "--no-runtime", "--no-tests"]
                    with mock.patch.dict(os.environ, {"REDEVKIT_EXTERNAL_TOOLS": "off"}):
                        off_code, off_out = run_main(suite, argv)
                    report = folder / "report.json"
                    code, out = run_main(suite, [*argv, "--report", str(report)])
                    checks = {one["name"]: one for one in json.loads(report.read_text("utf-8"))["results"]}
                    security = checks["Security Scan"]
                    self.assertEqual(code, off_code)
                    self.assertEqual(security["status"], "passed")
                    self.assertIn(TestS23Warnings.LINE, security["notes"])
                    self.assertGreaterEqual(out.count(f"         {TestS23Warnings.LINE}"), 1)  # in the summary
                    self.assertIn(f"       {TestS23Warnings.LINE}", out.splitlines())  # and under the check as it ends
                    self.assertNotIn("TOOL WARNINGS", off_out)


class TestS23Names(ToolCase):
    """A file or folder name that does not encode to UTF-8: a lone surrogate (Windows), other bytes (Linux)."""

    BAD = "n\udcff"

    def make(self, folder):
        try:
            folder.mkdir(parents=True)
        except (OSError, UnicodeError):
            self.skipTest("the file system takes no such name")

    def test_the_audit_goes_on_and_says_what_was_not_checked(self):
        spec = {**semgrep(hit(5, cwe=["CWE-78"])), **gitleaks()}
        with self.tools(spec), TempProject() as project:
            project.write("a.py", VULNERABLE)
            self.make(project.root / "empty" / self.BAD)
            code, report, _ = self.scan(project)
            self.assertEqual((code, {e["status"] for e in report["summary"]["engines"].values()}), (1, {"ran"}))
            self.make(project.root / "used" / self.BAD)
            (project.root / "used" / self.BAD / "k.py").write_text(SAFE, encoding="utf-8")
            code, report, _ = self.scan(project)
            _, text = self.text(project)
        engines = report["summary"]["engines"]
        self.assertEqual((code, {e["status"] for e in engines.values()}), (1, {"partial"}))
        for engine in engines.values():
            self.assertIn("not valid Unicode", engine["reason"])
        self.assertIn("SKIPPED (gitleaks: ", text)

    def test_a_project_folder_with_such_a_name_is_not_checked_by_the_tools(self):
        spec = {**semgrep(hit(1)), **gitleaks()}
        with self.tools(spec) as folder, TempProject() as temporary:
            root = temporary.root / self.BAD
            self.make(root)
            (root / "a.py").write_text(VULNERABLE, encoding="utf-8")
            report = json.loads(run_main(security_scan, [str(root)])[1])
            self.assertEqual(calls(folder, "semgrep") + calls(folder, "gitleaks"), [])
        engines = report["summary"]["engines"]
        self.assertEqual({e["status"] for e in engines.values()}, {"skipped"})
        for engine in engines.values():
            self.assertIn("not valid Unicode", engine["reason"])


class TestS23Helpers(unittest.TestCase):
    def test_no_module_of_the_audits_gives_a_module_level_name_twice(self):
        for path in sorted(Path(security_scan.__file__).parent.glob("*.py")):
            names = []
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    names.append(node.name)
                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    names += [target.id for target in targets if isinstance(target, ast.Name)]
            with self.subTest(path.name):
                self.assertEqual(sorted({name for name in names if names.count(name) > 1}), [])

    def test_a_proxy_skips_the_reachability_check(self):
        refused = mock.patch("socket.create_connection", side_effect=OSError("refused"))
        with refused, mock.patch("urllib.request.getproxies", return_value={"https": "http://proxy:3128"}):
            self.assertTrue(external_tools.registry_reachable())
        with refused as connect, mock.patch("urllib.request.getproxies", return_value={"no": "localhost"}):
            self.assertFalse(external_tools.registry_reachable())
        self.assertEqual(connect.call_args.args[0], ("semgrep.dev", 443))

    def test_variables_can_be_taken_from_a_command(self):
        code = "import os; print(os.environ.get('S23_GONE'))"
        with mock.patch.dict(os.environ, {"S23_GONE": "here"}):
            done = audit_common.run_external([sys.executable, "-c", code], timeout=20, unset=("S23_GONE",))
        self.assertEqual(done.stdout.strip(), "None")


if __name__ == "__main__":
    unittest.main()
