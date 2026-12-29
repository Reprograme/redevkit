"""Review of the performance round: what the faster audits must still do as before.

No result cache (every run runs every audit), read-only checks side by side with the output, the report
and the order of side effects of a one-by-one run, Ctrl+C while checks run side by side, the rules that
the round had changed (PQ102, the checkers of a package, the text decoding, the Semgrep batches, the
case probe) and the Tree fingerprint line of test_runner.py.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from audit_helpers import AUDITS_DIR, TempProject, load_audit

audit_common = load_audit("audit_common")
checklist = load_audit("checklist")
code_state = load_audit("code_state")
external_tools = load_audit("external_tools")
pqc_audit = load_audit("pqc_audit")
test_runner = load_audit("test_runner")
type_coverage = load_audit("type_coverage")
validation_runner = load_audit("validation_runner")
verify_all = load_audit("verify_all")

ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
PAGE = ("<!doctype html><html lang='en'><head><title>Hi</title><meta name='description' content='d'>"
        "<meta property='og:title' content='Hi'></head><body><h1>Hi</h1></body></html>\n")

# argv: project, name, seconds, exit code, folder of the time stamps
READER = (
    "import pathlib, sys, time\n"
    "project, name, seconds, code, stamps = sys.argv[1:6]\n"
    "pathlib.Path(stamps, name + '.start').write_text(repr(time.time()))\n"
    "time.sleep(float(seconds))\n"
    "print(name + ': marker ' + ('present' if pathlib.Path(project, 'marker.txt').exists() else 'absent'))\n"
    "if code == '3':\n"
    "    print('SKIPPED (nothing to read)')\n"
    "pathlib.Path(stamps, name + '.end').write_text(repr(time.time()))\n"
    "raise SystemExit(int(code))\n"
)
WRITER = "import pathlib, sys\npathlib.Path(sys.argv[1], 'marker.txt').write_text('x')\nprint('written')\n"
# argv: project, number, folder: one more byte every 0.1 s for 30 s
BEAT = (
    "import pathlib, sys, time\n"
    "path = pathlib.Path(sys.argv[3], sys.argv[2] + '.txt')\n"
    "for _ in range(300):\n"
    "    with open(path, 'a') as handle:\n"
    "        handle.write('x')\n"
    "    time.sleep(0.1)\n"
)


def normalized(text: str) -> str:
    return re.sub(r"Duration: [\d.]+s", "Duration: Ns", re.sub(r"\(\d+\.\ds", "(Ns", text))


class NoResultCache(unittest.TestCase):
    def test_every_run_runs_every_audit_and_leaves_nothing_behind(self):
        # R8-F1: a second run on the same code answered from a cache in the temporary folder, which did not
        # know the files git ignores: a false PASS. Now nothing is kept between two runs.
        with TempProject() as project, tempfile.TemporaryDirectory(prefix="redevkit-tmp-") as scratch:
            project.write("index.html", PAGE)
            report = Path(scratch) / "report.json"
            env = {**ENV, "TEMP": scratch, "TMP": scratch, "TMPDIR": scratch}
            env.pop("REDEVKIT_NO_CACHE", None)
            runs = []
            for _ in range(2):
                done = subprocess.run(
                    [sys.executable, "-B", str(AUDITS_DIR / "checklist.py"), str(project.root), "--no-tests", "--no-runtime",
                     "--report", str(report)], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
                runs.append((done, json.loads(report.read_text(encoding="utf-8"))))
            for done, data in runs:
                self.assertNotIn("(cached)", done.stdout)
                ran = [result for result in data["results"] if result["command"]]
                self.assertIn("SEO Check", [result["name"] for result in ran if result["status"] == "passed"], done.stdout)
                self.assertTrue(all(result["duration_seconds"] > 0 for result in ran), [(r["name"], r["duration_seconds"]) for r in ran])
            self.assertEqual([entry for entry in os.listdir(scratch) if entry != "report.json"], [])

    def test_the_cache_switches_are_gone(self):
        self.assertFalse(hasattr(validation_runner.CheckSpec("a", "a.py", "c"), "cacheable"))
        for module in (validation_runner, audit_common):
            source = Path(module.__file__).read_text(encoding="utf-8")
            for name in ("REDEVKIT_NO_CACHE", "REDEVKIT_TRACKED_FILES_CACHE", "redevkit-audit-cache"):
                self.assertNotIn(name, source)

    def test_each_audit_lists_the_tracked_files_itself(self):
        # V8: a file named by the environment said which files git tracks. A tracked file that .gitignore
        # matches is read, whatever that variable says.
        with TempProject() as project, tempfile.TemporaryDirectory(prefix="redevkit-tmp-") as scratch:
            project.write(".gitignore", "kept/\n")
            project.write("kept/page.html", PAGE)
            git = ["git", "-c", "core.autocrlf=false"]
            subprocess.run([*git, "init", "-q"], cwd=project.root, check=True, capture_output=True)
            subprocess.run([*git, "add", "-f", "kept/page.html", ".gitignore"], cwd=project.root, check=True, capture_output=True)
            lie = Path(scratch) / "tracked.json"
            lie.write_text(json.dumps({"root": os.path.normcase(str(project.root.resolve())), "files": [], "tracked_unknown": False}),
                           encoding="utf-8")
            with mock.patch.dict(os.environ, {"REDEVKIT_TRACKED_FILES_CACHE": str(lie)}):
                path_filter = audit_common.PathFilter(project.root.resolve())
                self.assertFalse(path_filter.is_excluded(project.root.resolve() / "kept" / "page.html", False))


class SideBySide(unittest.TestCase):
    def suite(self, stamps: str):
        spec = validation_runner.CheckSpec
        return (
            spec("Slow reader", "reader.py", "P0 First", args=("slow", "1.5", "0", stamps), parallel_safe=True),
            spec("Fast reader", "reader.py", "P0 First", args=("fast", "0", "1", stamps), parallel_safe=True),
            spec("Writer", "writer.py", "P1 Second"),
            spec("Late reader", "reader.py", "P1 Second", args=("late", "0.3", "0", stamps), parallel_safe=True),
            spec("Skipping reader", "reader.py", "P2 Third", args=("skip", "0", "3", stamps), parallel_safe=True),
            spec("Missing", "missing.py", "P2 Third"),
        )

    def run_suite(self, jobs: str):
        with TempProject() as project, tempfile.TemporaryDirectory(prefix="redevkit-fake-") as scratch:
            audits = Path(scratch) / "audits"
            audits.mkdir()
            (audits / "reader.py").write_text(READER, encoding="utf-8")
            (audits / "writer.py").write_text(WRITER, encoding="utf-8")
            report = Path(scratch) / "report.json"
            buffer = io.StringIO()
            with mock.patch.object(validation_runner, "AUDITS_DIR", audits), mock.patch.dict(os.environ, {"REDEVKIT_JOBS": jobs}), \
                    contextlib.redirect_stdout(buffer):
                code = validation_runner.run_suite("T", "S", "d", self.suite(scratch), [str(project.root), "--report", str(report)])
            results = json.loads(report.read_text(encoding="utf-8"))["results"]
            stamps = {path.name: float(path.read_text()) for path in Path(scratch).iterdir() if path.suffix in (".start", ".end")}
            text = buffer.getvalue().replace(str(project.root.resolve()), "<P>")
            for folder in (str(Path(scratch).resolve()), scratch):
                text = text.replace(folder, "<S>")
            return code, normalized(text), results, stamps

    def test_the_output_and_the_report_are_those_of_a_one_by_one_run(self):
        code, text, results, stamps = self.run_suite("4")
        one_code, one_text, one_results, _ = self.run_suite("1")
        self.assertLess(stamps["fast.start"], stamps["slow.end"], "the two readers of the first group did not run side by side")
        self.assertEqual((code, text), (one_code, one_text))
        keys = ("name", "category", "status", "required", "reason", "notes", "stderr")
        self.assertEqual([[item[key] for key in keys] for item in results], [[item[key] for key in keys] for item in one_results])
        self.assertEqual([(item["name"], item["status"]) for item in results], [
            ("Slow reader", "passed"), ("Fast reader", "failed"), ("Writer", "passed"), ("Late reader", "passed"),
            ("Skipping reader", "skipped"), ("Missing", "skipped")])
        self.assertEqual(code, 1)
        # Every check below the header of its category, and nothing else between them.
        self.assertNotIn("PARALLEL", text)
        order = [text.index(mark) for mark in (
            "P0 First", "[RUN]  Slow reader", "[PASS] Slow reader", "[RUN]  Fast reader", "[FAIL] Fast reader", "fast: marker absent",
            "P1 Second", "[RUN]  Writer", "[PASS] Writer", "[RUN]  Late reader", "[PASS] Late reader",
            "P2 Third", "[RUN]  Skipping reader", "[SKIP] Skipping reader: SKIPPED (nothing to read)", "[SKIP] Missing: SKIPPED (script not found")]
        self.assertEqual(order, sorted(order), text)

    def test_a_check_that_writes_runs_between_the_readers_as_the_suite_lists_them(self):
        # The readers after a writer (the linters, the test suite) read what it left: `tsc` of a lint script wrote
        # dist/tsconfig.tsbuildinfo, and Bundle Analysis, which ran before it, answered as if dist/ did not exist.
        _, _, results, stamps = self.run_suite("4")
        said = {item["name"]: item["stdout"].strip() for item in results}
        self.assertEqual(said["Slow reader"], "slow: marker absent")
        self.assertEqual(said["Fast reader"], "fast: marker absent")
        self.assertEqual(said["Late reader"], "late: marker present")
        self.assertIn("skip: marker present", said["Skipping reader"])
        self.assertLess(stamps["slow.end"], stamps["late.start"])

    def test_the_groups_of_both_suites(self):
        names = lambda suite, groups: [[suite[position].script[:-3] for position in group] for group in groups]  # noqa: E731
        for suite in (checklist.SUITE, verify_all.SUITE):
            for spec in suite:
                # Linters and tests may write files; the runtime checks use the one running app.
                if spec.script in ("lint_runner.py", "test_runner.py", "lighthouse_audit.py", "playwright_runner.py"):
                    self.assertFalse(spec.parallel_safe, spec.script)
                else:
                    self.assertTrue(spec.parallel_safe, spec.script)
        groups = validation_runner._groups
        self.assertEqual(names(checklist.SUITE, groups(checklist.SUITE, AUDITS_DIR, None, True)), [
            ["security_scan"], ["lint_runner"],
            ["type_coverage", "schema_validator", "test_runner", "ux_audit", "accessibility_checker", "seo_checker",
             "lighthouse_audit", "playwright_runner"]])  # --no-tests and no URL: these three start nothing
        self.assertEqual(names(checklist.SUITE, groups(checklist.SUITE, AUDITS_DIR, "http://localhost:1", False)), [
            ["security_scan"], ["lint_runner"], ["type_coverage", "schema_validator"], ["test_runner"],
            ["ux_audit", "accessibility_checker", "seo_checker"], ["lighthouse_audit"], ["playwright_runner"]])
        full = names(verify_all.SUITE, groups(verify_all.SUITE, AUDITS_DIR, None, True))
        self.assertEqual(full[:2], [["security_scan", "dependency_analyzer"], ["lint_runner"]])
        self.assertEqual(len(full), 3)
        self.assertEqual(sum(len(group) for group in full), len(verify_all.SUITE))

    def test_one_job_and_stop_on_fail_run_one_by_one(self):
        spec = validation_runner.CheckSpec("A", "a.py", "c", parallel_safe=True)
        passed = validation_runner.CheckResult("A", "c", "passed", False)
        for jobs, stop in (("1", False), ("4", True)):
            with self.subTest(jobs=jobs, stop=stop), mock.patch.dict(os.environ, {"REDEVKIT_JOBS": jobs}), \
                    mock.patch.object(validation_runner, "ThreadPoolExecutor") as pool, \
                    mock.patch.object(validation_runner, "run_check", return_value=passed) as run, \
                    mock.patch.object(validation_runner.CONSOLE, "header"):
                results = validation_runner.execute_suite([spec, spec, spec], Path(), Path(), None, stop_on_fail=stop)
                self.assertEqual((len(results), run.call_count), (3, 3))
                pool.assert_not_called()
        with mock.patch.dict(os.environ, {"REDEVKIT_JOBS": "nonsense"}):
            self.assertGreaterEqual(validation_runner._max_jobs(), 2)
        with mock.patch.dict(os.environ, {"REDEVKIT_JOBS": "0"}):
            self.assertEqual(validation_runner._max_jobs(), 1)

    def test_the_documented_limits_and_notes_are_those_of_before(self):
        for suite in (checklist.SUITE, verify_all.SUITE):
            playwright = next(spec for spec in suite if spec.script == "playwright_runner.py")
            self.assertEqual(playwright.timeout, 120)  # README: "Orchestrator check: Playwright | 120 s"
        self.assertIn("| Orchestrator check: Playwright | 120 s |", (AUDITS_DIR / "README.md").read_text(encoding="utf-8"))
        # The reason of a JSON verdict keeps its quoted words.
        out = json.dumps({"verdict": 'SKIPPED (cannot run "npm test")'}, indent=2)
        self.assertEqual(validation_runner._skip_notes(out), ['SKIPPED (cannot run \\"npm test\\")'])
        self.assertIn("`REDEVKIT_JOBS`", (AUDITS_DIR / "README.md").read_text(encoding="utf-8"))


class Interrupted(unittest.TestCase):
    def test_ctrl_c_stops_the_checks_that_run_side_by_side(self):
        # V4: the main thread waited for the first check without a limit (on Windows Ctrl+C does not end such a
        # wait), the checks went on to their time limits and the ones waiting still started.
        driver = (
            "import _thread, sys, threading, time\n"
            "from pathlib import Path\n"
            "sys.dont_write_bytecode = True\n"
            "audits, fake, project, beats = sys.argv[1:5]\n"
            "sys.path.insert(0, audits)\n"
            "import validation_runner as runner\n"
            "runner.AUDITS_DIR = Path(fake)\n"
            "specs = tuple(runner.CheckSpec(f'Beat {n}', 'beat.py', 'P0', args=(str(n), beats), parallel_safe=True) for n in range(3))\n"
            "def interrupt():\n"  # once two checks run and the third waits for a free place
            "    limit = time.monotonic() + 25\n"
            "    while time.monotonic() < limit and not all(Path(beats, f'{n}.txt').exists() for n in (0, 1)):\n"
            "        time.sleep(0.05)\n"
            "    time.sleep(0.5)\n"
            "    _thread.interrupt_main()\n"
            "threading.Thread(target=interrupt, daemon=True).start()\n"
            "raise SystemExit(runner.run_suite('T', 'S', 'd', specs, [project]))\n"
        )
        interrupted = subprocess.run([sys.executable, "-B", "-c", "raise KeyboardInterrupt"], capture_output=True, env=ENV, timeout=60)
        with TempProject() as project, tempfile.TemporaryDirectory(prefix="redevkit-fake-") as scratch:
            beats = Path(scratch) / "beats"
            beats.mkdir()
            (Path(scratch) / "beat.py").write_text(BEAT, encoding="utf-8")
            (Path(scratch) / "driver.py").write_text(driver, encoding="utf-8")
            started = time.monotonic()
            done = subprocess.run(
                [sys.executable, "-B", str(Path(scratch) / "driver.py"), str(AUDITS_DIR), scratch, str(project.root), str(beats)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", env={**ENV, "REDEVKIT_JOBS": "2"}, timeout=120)
            seconds = time.monotonic() - started
            self.assertLess(seconds, 25, done.stdout + done.stderr)  # each check alone goes on for 30 s
            self.assertIn("KeyboardInterrupt", done.stderr)
            self.assertEqual(done.returncode, interrupted.returncode)  # as any Python program that Ctrl+C ends
            self.assertNotIn(done.returncode, (0, 1, 2, 3))
            self.assertNotIn("[PASS]", done.stdout)
            self.assertNotIn("[FAIL]", done.stdout)
            self.assertEqual(sorted(path.name for path in beats.iterdir()), ["0.txt", "1.txt"])  # the third never started
            time.sleep(0.5)
            sizes = [path.stat().st_size for path in sorted(beats.iterdir())]
            time.sleep(0.7)
            self.assertEqual([path.stat().st_size for path in sorted(beats.iterdir())], sizes, "an audit is still running")

    def test_kill_running_commands_ends_a_command_awaited_in_another_thread(self):
        answers = []
        worker = threading.Thread(target=lambda: answers.append(
            audit_common.run_external([sys.executable, "-c", "import time; time.sleep(30)"], timeout=60)))
        started = time.monotonic()
        worker.start()
        deadline = time.monotonic() + 10
        killed = 0
        while not killed and time.monotonic() < deadline:
            killed = audit_common.kill_running_commands()
            time.sleep(0.05)
        worker.join(20)
        self.assertEqual(killed, 1)
        self.assertFalse(worker.is_alive())
        self.assertLess(time.monotonic() - started, 20)
        self.assertFalse(answers[0].timed_out)
        self.assertNotEqual(answers[0].returncode, 0)
        self.assertEqual(audit_common.kill_running_commands(), 0)


class RestoredRules(unittest.TestCase):
    def hits(self, line: str, profile: str = "commercial"):
        return [(rule.rule_id, matched) for _, rule, matched in pqc_audit.match_rules(line, profile)]

    def test_pq102_is_the_rule_of_before(self):
        # R3-2, R3-3: a 2048 that follows RSA on the line is reported, also after a larger key or a port.
        for line in ("RSA key 2048, port: 2048", "rsa bits 2048 port=2048", "RSA-4096 preferred, fallback 2048",
                     "const key = 'RSA-4096'; const maxBytes = 2048;", 'createKey({ alg: "RSA", timeout: 5000, bits: 2048 })'):
            for profile in ("commercial", "cnsa2"):
                with self.subTest(line=line, profile=profile):
                    self.assertIn("PQ102", [rule for rule, _ in self.hits(line, profile)])
        # The hit of ssh-keygen starts at "rsa", and a size before the type stays the lead it was.
        self.assertEqual(self.hits("ssh-keygen -t rsa -b 2048"), [("PQ102", "rsa -b 2048")])
        self.assertEqual([rule for rule, _ in self.hits("ssh-keygen -b 2048 -t rsa")], ["PQ116"])

    def test_the_rules_skipped_by_their_key_words_lose_no_hit(self):
        # The key words only say which rules cannot match a text: with or without them the hits are the same.
        def reference(text: str, profile: str):
            lines = text.split("\n")
            for index, line in enumerate(lines):
                hits = []
                for rule in pqc_audit.RULES:
                    if profile not in rule.severity:
                        continue
                    match = rule.pattern.search(line)
                    if not match:
                        continue
                    skip = rule.skip_if.get(profile) if rule.skip_if else None
                    if skip is not None and any(skip.search(near) for near in lines[index:index + 1 + rule.skip_window]):
                        continue
                    hits.append((rule, pqc_audit._matched_text(line, match)))
                covered = any(rule.rule_id in pqc_audit.CLASSICAL_RULES for rule, _ in hits)
                for rule, matched in hits:
                    if not (covered and rule.rule_id == "PQ116"):
                        yield index + 1, rule.rule_id, matched

        words = [
            "RSA", "rsa", "RSA-2048", "RSA_4096", "2048", "1024", "512", "3072", "4096", "ssh-keygen", "-t", "-b", "-b 2048", "genrsa", "genpkey",
            "openssl", "key_size=2048", "key_size = 1024", "rsa:2048", "rsa_bits=2048", "modulusLength: 2048", "GenerateKey(rand, 2048)",
            "RSACryptoServiceProvider(2048", "generateKeyPairSync('rsa'", "publicEncrypt(", "DSA", "ssh-dss", "ECDSA", "ML-DSA-65", "SLH-DSA",
            "Ed25519", "ed448", "EdDSA", "P-256", "secp256k1", "prime256v1", "P-384", "secp521r1", "X25519", "x448", "ECDH", "ecparam",
            "modp2048", "ffdhe2048", "dh_group14", "diffie-hellman-group14-sha1", "dhparam", "bls12-381", "bn254", "alt_bn128", "MD5", "md5(",
            "SHA-1", "sha1", "ssh-rsa", "SHA-256", "sha256", "hashlib.sha256(", "hmac.new(k, m, hashlib.sha256)", "HMAC-SHA256", "SHA384",
            "sha512", "DES", "3DES", "des-ede3", "RC4", "arcfour", "Blowfish", "bf-cbc", "AES-128", "AES-256-GCM", "aes128", "aes_256",
            "Kyber", "kyber768", "Dilithium", "ML-KEM-768", "ML-KEM-1024", "X25519MLKEM768", "kem", "TLSv1", "TLSv1.2", "TLS 1.3",
            "ssl_protocols", "SSLv3", "minVersion: 'TLSv1.2'", "curves", "groups", "ssl_ecdh_curve", "certificate", "issuer", "cert-manager",
            "cabundle", "trust", "cosign", "sigstore", "gpg --sign", "signtool", "jarsigner", "codesign", "minisign", "provenance", "port: 2048",
            "maxBytes = 2048", "timeout: 5000", "bits:", "size:", "algorithm:", "=", ":", ",", "(", ")", "'", '"', "const", "key", "x", "256", "384",
        ]
        chooser = random.Random(20261228)
        lines = [" ".join(chooser.choice(words) for _ in range(chooser.randint(1, 6))) for _ in range(4000)]
        texts = lines[:1500] + ["\n".join(lines[start:start + 5]) for start in range(1500, 4000, 5)] + ["\n".join(lines), "", "\n\n"]
        compared = 0
        for profile in ("commercial", "cnsa2"):
            for text in texts:
                expected = list(reference(text, profile))
                compared += len(expected)
                self.assertEqual([(line, rule.rule_id, matched) for line, rule, matched in pqc_audit.match_rules(text, profile)], expected, text[:300])
        self.assertGreater(compared, 5000)
        self.assertGreaterEqual({rule for _, rule, _ in reference("\n".join(lines), "cnsa2")}, {"PQ101", "PQ102", "PQ104", "PQ116", "PQ118"})

    def test_a_package_names_its_own_checkers_only(self):
        # R3-1: the checkers of the workspace root counted for every package, so a package that tsc can check
        # was SKIPPED ("the project uses astro check") and its type errors were no longer a FAIL.
        with TempProject() as project:
            project.write("package.json", json.dumps({"private": True, "workspaces": ["packages/*"],
                                                      "devDependencies": {"@astrojs/check": "1", "vue-tsc": "2"}}))
            project.write("packages/api/package.json", json.dumps({"name": "api", "devDependencies": {"typescript": "5"}}))
            tsconfig = project.write("packages/api/tsconfig.json", "{}")
            self.assertEqual(type_coverage.declared_checkers(tsconfig), set())
            self.assertEqual(type_coverage.declared_checkers(project.root / "tsconfig.json"), {"astro check", "vue-tsc"})

    def test_typescript_text_is_decoded_as_before(self):
        # R3-5: bytes that are not UTF-8 are left out, not replaced: the words around them are still read.
        with TempProject() as project:
            (project.root / "a.ts").write_bytes(b"export const x: an\xffy = 1;\n")
            with mock.patch.object(type_coverage, "_run_typescript_compilers", return_value=[]):
                result = type_coverage.check_typescript_coverage(project.root)
            self.assertEqual(result["stats"]["any_count"], 1)

    def test_semgrep_batches_keep_their_size(self):
        # R3-4: larger batches on POSIX lost more files when one batch reached the time limit.
        names = [f"src/{number:05d}.py" for number in range(4000)]  # 4000 * (12 + 3) = 60000 characters

        class Posix:  # the size never depends on the system: the same batches under any os.name
            name = "posix"

            def __getattr__(self, attribute):
                return getattr(os, attribute)

        with mock.patch.object(external_tools, "batch_file", return_value=False), mock.patch.object(external_tools, "os", Posix()):
            batches, refused = external_tools._batches(["semgrep", "scan"], names)
        self.assertEqual(refused, 0)
        self.assertEqual([name for batch in batches for name in batch], names)
        self.assertEqual(len(batches), 3)
        self.assertTrue(all(sum(len(name) + 3 for name in batch) <= 30000 for batch in batches))

    def test_a_volume_without_inodes_that_ignores_case(self):
        # FAT, exFAT and some network shares answer inode 0 for every file: the two spellings are the same file.
        with TempProject() as project:
            project.write("Readme.md", "x\n")
            names = {"Readme.md", "rEADME.MD"}
            real = os.lstat
            there = real(str(project.root / "Readme.md"))
            no_inode = os.stat_result((there.st_mode, 0, there.st_dev, *there[3:]))

            def lstat(path, *args, **kwargs):
                if os.path.basename(str(path)) in names:
                    return no_inode
                return real(path, *args, **kwargs)

            with mock.patch.object(code_state.os, "lstat", side_effect=lstat):
                self.assertTrue(code_state.ignores_case(project.root))


class FingerprintOfTheRun(unittest.TestCase):
    """R7-5: test_runner.py prints the Tree fingerprint of code_state.py for the code as the run left it."""

    TEST = ("import pathlib, unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n"
            "        pathlib.Path('written-by-the-test.txt').write_text('x')\n        self.assertTrue(True)\n")

    def install(self, root: Path) -> Path:
        audits = root / ".redevkit" / "audits"
        audits.mkdir(parents=True)
        for script in AUDITS_DIR.glob("*.py"):
            shutil.copyfile(script, audits / script.name)
        return audits

    def run_script(self, audits: Path, script: str, *args: str, cwd: Path):
        done = subprocess.run([sys.executable, "-B", str(audits / script), *args], cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=ENV, timeout=300)
        return done.returncode, done.stdout

    def state_line(self, audits: Path, cwd: Path) -> str:
        code, out = self.run_script(audits, "code_state.py", ".", cwd=cwd)
        self.assertEqual(code, 0, out)
        return next(line for line in out.splitlines() if line.startswith("Tree fingerprint: "))

    def test_the_line_is_the_one_of_code_state_after_the_run(self):
        for with_git in (False, True):
            with self.subTest(git=with_git), TempProject() as project:
                root = project.root.resolve()
                audits = self.install(root)
                project.write("test_it.py", self.TEST)
                if with_git:
                    subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
                    subprocess.run(["git", "add", "test_it.py"], cwd=root, check=True, capture_output=True)
                before = self.state_line(audits, root)
                code, out = self.run_script(audits, "test_runner.py", ".", "--log", ".redevkit/tmp/test-output.log", cwd=root)
                self.assertEqual(code, 0, out)
                self.assertTrue((root / ".redevkit" / "tmp" / "test-output.log").is_file())
                lines = out.rstrip("\n").split("\n")
                start = max(index for index, line in enumerate(lines) if line == "{")
                data = json.loads("\n".join(lines[start:]))  # the JSON is still the end of the output
                after = self.state_line(audits, root)
                self.assertRegex(after, r"^Tree fingerprint: sha256:[0-9a-f]{64}$")
                self.assertNotEqual(after, before)  # the test wrote a file: the line is the code after the run
                self.assertEqual([line for line in lines if line.startswith("Tree fingerprint")], [after])
                self.assertEqual(lines[start - 2:start], [after, ""])  # the last line of text
                self.assertEqual(data["tree_fingerprint"], after[len("Tree fingerprint: "):])
                self.assertEqual(list(data)[-1], "tree_fingerprint")

    def test_no_line_for_a_subfolder_or_another_copy_of_the_script(self):
        with TempProject() as project:
            root = project.root.resolve()
            audits = self.install(root)
            project.write("backend/test_it.py", self.TEST)
            for args, cwd in ((["backend"], root), (["."], root / "backend")):
                with self.subTest(args=args):
                    code, out = self.run_script(audits, "test_runner.py", *args, cwd=cwd)
                    self.assertEqual(code, 0, out)
                    self.assertNotIn("Tree fingerprint", out)
                    self.assertNotIn("tree_fingerprint", out)
            # The script of the kit's own folder is installed nowhere.
            done = subprocess.run([sys.executable, "-B", str(AUDITS_DIR / "test_runner.py"), "backend"], cwd=root, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", env=ENV, timeout=300)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertNotIn("ingerprint", done.stdout)
            self.assertIsNone(test_runner.tree_fingerprint(root))

    def run_main(self, project: Path, **patches):
        done = audit_common.CommandResult(0, "Ran 2 tests in 0.01s\n\nOK\n", "", False)
        buffer = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(test_runner, "run_external", return_value=done))
            stack.enter_context(mock.patch.object(test_runner, "_installed_in", return_value=True))
            for name, patch in patches.items():
                stack.enter_context(mock.patch.object(code_state, name, **patch))
            stack.enter_context(contextlib.redirect_stdout(buffer))
            code = test_runner.main([str(project), "--cmd", "python -m unittest"])
        return code, buffer.getvalue()

    def test_a_fingerprint_that_cannot_be_computed_changes_nothing(self):
        with TempProject() as project:
            project.write("test_it.py", self.TEST)
            code, out = self.run_main(project.root)
            self.assertEqual(code, 0, out)
            self.assertRegex(out, r"(?m)^Tree fingerprint: sha256:[0-9a-f]{64}$")
            self.assertIn('"tree_fingerprint": "sha256:', out)
            plain = re.sub(r"(?m)^Tree fingerprint: .*\n|,\n  \"tree_fingerprint\": \"[^\"]+\"", "", out)
            for patch in ({"side_effect": RuntimeError("boom")}, {"side_effect": code_state.TimeLimit()}, {"side_effect": OSError("gone")},
                          {"return_value": ("n/a (code state unavailable: cannot read a.db (locked))", "git", False)}):
                with self.subTest(patch=patch):
                    code, out = self.run_main(project.root, compute_fingerprint=patch)
                    self.assertEqual(code, 0, out)
                    self.assertNotIn("ingerprint", out)
                    self.assertEqual(re.sub(r'"duration_seconds": [\d.]+|Time: [\d: -]+', "", out),
                                     re.sub(r'"duration_seconds": [\d.]+|Time: [\d: -]+', "", plain))

    def test_a_run_without_a_test_command_has_the_line_too(self):
        with TempProject() as project:
            project.write("notes.txt", "no test here\n")
            buffer = io.StringIO()
            with mock.patch.object(test_runner, "_installed_in", return_value=True), contextlib.redirect_stdout(buffer):
                code = test_runner.main([str(project.root)])
            lines = buffer.getvalue().rstrip("\n").split("\n")
            start = lines.index("{")
            self.assertEqual(code, 3, buffer.getvalue())
            self.assertRegex(lines[start - 1], r"^Tree fingerprint: sha256:[0-9a-f]{64}$")
            self.assertTrue(lines[start - 2].startswith("SKIPPED ("), lines[start - 2])
            data = json.loads("\n".join(lines[start:]))
            self.assertEqual((data["status"], "Tree fingerprint: " + data["tree_fingerprint"]), ("skipped", lines[start - 1]))
            self.assertEqual(data["tree_fingerprint"], code_state.compute(project.root.resolve())["tree_fingerprint"])

    def test_the_fingerprint_gives_up_at_its_time_limit(self):
        with TempProject() as project:
            for number in range(20):
                project.write(f"src/{number}.txt", str(number))
            root = project.root.resolve()
            whole = code_state.compute(root)["tree_fingerprint"]
            self.assertEqual(code_state.compute_fingerprint(root)[0], whole)
            self.assertEqual(code_state.compute_fingerprint(root, 30)[0], whole)
            with self.assertRaises(code_state.TimeLimit):
                code_state.compute_fingerprint(root, -1)
            self.assertEqual(code_state.compute(root)["tree_fingerprint"], whole)  # the limit of one call is not kept
            # A git that the limit stops is no "git fails": the walk must not answer in its place.
            subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "add", "-A"], cwd=root, check=True, capture_output=True)
            self.assertEqual(code_state.compute_fingerprint(root, 30)[1], "git")
            real = subprocess.run

            def slow(command, *args, **kwargs):
                if "ls-files" in command:
                    time.sleep(0.3)
                    raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))
                return real(command, *args, **kwargs)

            with mock.patch.object(code_state.subprocess, "run", side_effect=slow), self.assertRaises(code_state.TimeLimit):
                code_state.compute_fingerprint(root, 0.25)
            self.assertLessEqual(test_runner.TREE_FINGERPRINT_SECONDS, 0.5)


if __name__ == "__main__":
    unittest.main()
