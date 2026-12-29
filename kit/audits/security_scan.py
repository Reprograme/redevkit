#!/usr/bin/env python3
"""REDEVKIT security scanner.

Performs lightweight checks for dependency hygiene, hard-coded secrets,
dangerous code patterns, and common security misconfiguration. The rules run on
this machine and send nothing; what the external tools send is in the README.

The scanner needs nothing installed. It is a guardrail, not a
replacement for a full SAST/SCA product.

External tools (the audit of npm, pnpm, Yarn or Bun, and Semgrep and Gitleaks when installed) are resolved on PATH
(``npm.cmd`` on Windows, never one inside the scanned project) and run without a shell. When a sub-tool
cannot run, the report says ``SKIPPED (<reason>)`` for it; a failure is never silently swallowed.

The rules here are frozen, and only they can fail the audit: what only a tool sees is reported as a warning
(see ``external_tools``), and only an error of an existing rule is corrected.
"""
from __future__ import annotations

import argparse
import base64
import bisect
import contextvars
import functools
import io
import itertools
import json
import os
import re
import shutil
import sys
import tempfile
import textwrap
import time
import tokenize
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import external_tools  # noqa: E402  (Semgrep and Gitleaks, when installed; the rules here are frozen)
from audit_common import (  # noqa: E402
    DEPENDENCY_ECOSYSTEMS, NO_CWD_LOOKUP, PathFilter, add_exclusion_arguments, declares_dependencies,
    find_locks, has_dependency_manifest, lock_files, package_manifests, path_filter_from_args, pnpm_packages, run_external,
    text_encoding, unlocked_manifest, which, workspace_root, yaml_flow_items,
)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
NPM_AUDIT_TIMEOUT = 90


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


# Secrets recognised by their own shape, whatever the name of the key or the file format. Secrets
# recognised by the name of the key are the job of ``_named_secrets``.
SECRET_PATTERNS: Tuple[Tuple[Tuple[str, ...], str, str, str], ...] = (  # a pattern runs when the file holds one of its words, in lower case
    (("bearer",), r"bearer\s+[a-zA-Z0-9\-_.]{16,}", "Bearer Token", "critical"),  # see ``_bearer_severity``
    # A long-term (AKIA) or temporary (ASIA) key ID, in its letter case: "slovakia..." and a hash are none.
    (("akia", "asia"), r"(?-i:(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9]))", "AWS Access Key", "critical"),
    # Azure connection strings and shared access signatures.
    (("accountkey=", "sharedaccesskey="), r"\b(?:AccountKey|SharedAccessKey)=[A-Za-z0-9+/]{20,}={0,2}", "Azure Credential", "critical"),
    (("sig=",), r"\bsv=\d{4}-\d\d-\d\d&[^\s\"']{0,600}?\bsig=[A-Za-z0-9%+/]{20,}", "Azure Credential", "critical"),
    # Only a URL that holds a literal password: ``redis://localhost:6379`` is an address.
    (("mongodb", "postgres", "mysql", "mariadb", "redis", "sqlserver", "mssql"),
     r"(?:mongodb|postgres(?:ql)?|mysql|mariadb|rediss?|sqlserver|mssql)(?:\+\w+)?://[^\s\"'`/@:]{0,200}:(?!\d+(?:/|$))(?P<password>[^\s\"'`@]{1,300})@[^\s\"'`]+",
     "Database Connection String", "critical"),
    # PKCS#8 (``PRIVATE KEY``, ``ENCRYPTED PRIVATE KEY``) and the typed headers (``RSA``, ``EC``,
    # ``DSA``, ``OPENSSH`` ``PRIVATE KEY``; ``PGP PRIVATE KEY BLOCK``). A public key is no secret, and
    # neither is a header that is only looked for: ``startsWith("...")``, ``replace("...", "")``, ``"..." in key``.
    # It is a key when the string after it starts like one: ``append("...").append("MIIEvQ...")``.
    (("-----begin",),
     r"-----BEGIN\s+(?:[A-Z0-9]+\s+){0,2}PRIVATE\s+KEY(?:\s+BLOCK)?-----(?!(?:\\[rn])*[\"'`](?:\s*\)|\s*,\s*(?:\"\"|'')|\s+in\b)"
     r"(?![\s\S]{0,200}?[\"'`](?:\\[rn]|\s)*(?-i:MII(?!..jAN)[A-Za-z0-9+/]|MI[GH][A-Za-z0-9+/]AgE|MHcCA|MHQCA|MC4CA|b3BlbnNz|Proc-Type:)))",
     "Private Key", "critical"),
    # It starts a word (or follows ``%20`` or ``\n``): from every "eyJ" of a long run the search was quadratic.
    (("eyj",), r"(?:(?<![A-Za-z0-9_-])|(?<=%[0-9A-Fa-f]{2})|(?<=\\[nrt]))eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "JWT Token", "high"),
    # Tokens with a published prefix (letter case matters).
    (("k_live_",), r"(?-i:\b[sr]k_live_[0-9A-Za-z]{16,})", "Stripe Live Key", "critical"),
    (("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"), r"(?-i:\b(?:gh[pousr]_[0-9A-Za-z]{30,}|ghs_[0-9A-Za-z]{1,40}_eyJ[0-9A-Za-z_.-]{30,}|github_pat_[0-9A-Za-z_]{30,}))", "GitHub Token", "critical"),
    (("xox", "xapp-"), r"(?-i:\b(?:xox[abeprs]-[0-9A-Za-z-]{20,}|xapp-\d-[0-9A-Z]+-\d+-[0-9A-Za-z]{20,}))", "Slack Token", "critical"),
)
# ``includes("-----BEGIN PRIVATE KEY-----")`` looks for the header, whatever comes after it.
_HEADER_LOOKUP = re.compile(
    r"(?:starts_?with|ends_?with|includes?|index(?:of)?|contains|has_?prefix|match(?:es)?|search|replace\w*|split|strpos|str_\w+|test|equals?"
    r"|assert\w*|expect\w*|in_array|trim\w*|strip\w*|removeprefix|g?sub)\s*\((?:[^()\"'`\n]{0,80},)?\s*[\"'`]$", re.IGNORECASE)
_HEADER_ALONE = re.compile(r"(?:\\[rn])*[\"'`]\s*[,)]")
# More published prefixes. The first item is searched as plain text before the pattern runs.
TOKEN_PATTERNS: Tuple[Tuple[str, "re.Pattern[str]", str, str], ...] = (
    ("sk-", re.compile(r"\bsk-(?:(?:proj|svcacct|admin)-[0-9A-Za-z_-]{20,}|[0-9A-Za-z]{48}\b)"), "OpenAI Key", "critical"),
    ("sk_org_", re.compile(r"\bsk_org_(?!test_)(?:live_)?[0-9A-Za-z]{16,}"), "Stripe Organization Key", "critical"),
    ("sk-ant-", re.compile(r"\bsk-ant-[a-z]+\d\d-[0-9A-Za-z_-]{20,}"), "Anthropic Key", "critical"),
    ("SG.", re.compile(r"\bSG\.[0-9A-Za-z_-]{16,32}\.[0-9A-Za-z_-]{30,64}"), "SendGrid Key", "critical"),
    ("gl", re.compile(r"\bgl(?:pat|dt|rt)-[0-9A-Za-z_-]{20,}"), "GitLab Token", "critical"),
    ("npm_", re.compile(r"\bnpm_[0-9A-Za-z]{36}"), "npm Token", "critical"),
    ("sb_secret_", re.compile(r"\bsb_secret_[0-9A-Za-z_-]{20,}"), "Supabase Secret Key", "critical"),
    ("base64:", re.compile(r"(?<![A-Za-z0-9])APP_KEY[\"']?\s*[=:,]\s*[\"']?base64:[A-Za-z0-9+/]{43}="), "Laravel App Key", "critical"),
    ("whsec_", re.compile(r"\bwhsec_[0-9A-Za-z+/]{24,}"), "Webhook Signing Secret", "high"),
    ("hooks.slack.com", re.compile(r"\bhooks\.slack\.com/services/T\w+/B\w+/[0-9A-Za-z]{20,}"), "Slack Webhook", "high"),
    # The key of a browser (Maps, Firebase) is public by design and limited in the console: worth a look only.
    # Server keys (the language-model API of Google) have the same shape, so a name that says nothing about a
    # browser keeps the severity of the rule by name: see ``_is_browser_key``.
    ("AIza", re.compile(r"\bAIza[0-9A-Za-z_-]{35}"), "Google API Key", "medium"),
)
_MASKED_TOKEN = re.compile(r"([xX*])\1{5}")  # sk-proj-xxxxxxxx in a manual
_GOOGLE_BROWSER_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{35}")
_BROWSER_KEY_NAME = re.compile(r"maps|places|firebase|browser|public|vite_|react_app_", re.IGNORECASE)
_FIREBASE_CONFIG = re.compile(r"\b(?:firebaseConfig|authDomain|messagingSenderId)\b")

# Applied to code with strings AND comments removed, so text inside string
# literals (documentation, error messages) never triggers them.
# eval/exec are flagged as calls of the builtin only: a method or member call
# (``regex.exec(``, ``model.eval()``, ``$pdo->exec(``, ``Foo::exec(``) is not one.
DANGEROUS_PATTERNS: Tuple[Tuple[str, str, str, str], ...] = (
    (r"(?<![.$:])(?<!->)\beval\s*\(", "eval() usage", "critical", "Code injection risk"),
    (r"(?<![.$:])(?<!->)\bexec\s*\(", "exec() usage", "critical", "Code injection risk"),
    (r"(?-i:new\s+Function\s*\()", "Function constructor", "high", "Code injection risk"),
    (r"child_process\.exec\s*\(", "child_process.exec", "high", "Command injection risk"),
    (r"subprocess\.(?:call|run|Popen|check_call|check_output)\s*\([^\n]{0,1000}shell\s*=\s*True", "subprocess shell=True", "high", "Command injection risk"),
    (r"\bos\.(?:system|popen)\s*\(", "os.system usage", "high", "Command injection risk"),
    (r"dangerouslySetInnerHTML", "dangerouslySetInnerHTML", "high", "XSS risk"),
    (r"\.innerHTML\s*(?:\+|\|\||\?\?|&&)?=(?!=)", "innerHTML assignment", "medium", "XSS risk"),
    (r"\.outerHTML\s*(?:\+|\|\||\?\?|&&)?=(?!=)", "outerHTML assignment", "medium", "XSS risk"),
    (r"\.insertAdjacentHTML\s*\(", "insertAdjacentHTML", "medium", "XSS risk"),
    (r"\b(?:setHTMLUnsafe|parseHTMLUnsafe|createContextualFragment)\s*\(", "unsafe HTML parsing", "medium", "XSS risk"),
    (r"document\.write(?:ln)?\s*\(", "document.write", "medium", "XSS risk"),
    # What ``dangerouslySetInnerHTML`` is to React. A value that is one sanitizer call is accepted here too.
    (r"(?<![\w-])v-html\s*=", "v-html", "high", "XSS risk"),
    (r"\{@html\b", "{@html}", "high", "XSS risk"),
    # Python's ``False`` only: ``let needsToVerify = false`` is another thing. ``ssl_verify=False`` counts,
    # ``email_verify = False`` does not, and neither does a comparison with ``CERT_NONE``.
    (r"(?-i:(?<![A-Za-z0-9_])(?:ssl_|tls_|cert_|https?_|_)?verify\s*=\s*False\b"
     r"|\b(?:verify_(?:ssl|tls|certs?)|VERIFY_(?:SSL|TLS|CERTS?)|(?:SSL|TLS)_VERIFY|check_hostname)\s*=\s*False\b"
     r"|(?:(?<![=!<>])=\s*|:[ \t]*)(?:\w+\.)?CERT_NONE\b|\b_create_unverified_context\b)", "SSL verification disabled", "high", "MITM risk"),
    (r"\brejectUnauthorized\s*[:=]\s*false\b", "SSL verification disabled", "high", "MITM risk"),  # see ``_is_other_use``
    (r"\bInsecureSkipVerify\s*[:=]\s*true\b", "SSL verification disabled", "high", "MITM risk"),
    (r"disable[_-]?ssl(?!\w{0,40}[\"']?\??\s*[:=]\s*(?:(?:false|bool|boolean)\b|0\b))(?!\w{0,40}\s+bool\b)", "SSL disabled", "high", "MITM risk"),
    (r"pickle\.loads?\s*\(", "pickle usage", "high", "Unsafe deserialization risk"),
    (r"yaml\.(?:unsafe_|full_)?load(?:_all)?\s*\(", "yaml.load usage", "high", "Unsafe deserialization risk"),
)
# Languages a rule is about, when it is not every one: ``yaml.load`` of js-yaml 4 is safe, and a bare
# ``exec(`` in Go or Java is a function of the project.
RULE_SUFFIXES: Dict[str, set] = {
    "eval() usage": {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".mts", ".cts", ".vue", ".svelte", ".py", ".rb", ".php"},
    "os.system usage": {".py"},
    "yaml.load usage": {".py"},
    "v-html": {".vue"},
    "{@html}": {".svelte"},
}
RULE_SUFFIXES["exec() usage"] = RULE_SUFFIXES["eval() usage"]
# The same Python functions under another name: ``from os import system``, ``from yaml import load as read``, ``import pickle as pk``.
_PYTHON_RULES: Dict[str, Tuple[str, "re.Pattern[str]"]] = {
    "os": ("os.system usage", re.compile(r"system|popen")),
    "pickle": ("pickle usage", re.compile(r"loads?")),
    "yaml": ("yaml.load usage", re.compile(r"(?:unsafe_|full_)?load(?:_all)?")),
}
_PYTHON_FROM = re.compile(
    r"^[ \t]*from[ \t]+(os|c?[pP]ickle|_pickle|yaml)[ \t]+import[ \t]*(\([^()]{0,2000}\)|(?:\\\r?\n|[^\n;]){1,2000})", re.MULTILINE)
_PYTHON_IMPORT_AS = re.compile(r"^[ \t]*import[ \t]+(?:[\w., \t]*,[ \t]*)?(os|c?[pP]ickle|_pickle|yaml)[ \t]+as[ \t]+(\w+)", re.MULTILINE)
_PYTHON_IMPORTED = re.compile(r"(\w+)(?:\s+as\s+(\w+))?\s*(?:,|\)|$)")
# A command-line flag lives inside a string literal (``["curl", "--insecure", url]``), so this
# rule runs on the comment-free source with its strings kept. The same for the value "0".
STRING_PATTERNS: Tuple[Tuple[str, str, str, str], ...] = (
    # Any origin with cookies: the package answers with the origin of the request. (?s: the options stand on several lines.
    (r"\bcors\s*\(\s*\{(?=[^{}]{0,1000}\borigin\s*:\s*true\b)(?=[^{}]{0,1000}\bcredentials\s*:\s*true\b)"
     r"|\bCORS\s*\((?=[^()]{0,1000}\borigins\s*=\s*\[?\s*[\"']\*[\"'])(?=[^()]{0,1000}\bsupports_credentials\s*=\s*True\b)"
     r"|\bCORSMiddleware\b(?=[^()]{0,1000}\ballow_origins\s*=\s*\[\s*[\"']\*[\"'])(?=[^()]{0,1000}\ballow_credentials\s*=\s*True\b)",
     "CORS: any origin with credentials", "high", "Cross-origin access"),
    # The same as a function whose only answer is yes: origin: (origin, callback) => callback(null, true).
    (r"\bcors\s*\(\s*\{(?=[^{}]{0,1000}\borigin\s*(?::\s*(?:function\b\s*\w*)?\s*)?\(\s*\w+\s*,\s*(?P<answer>\w+)\s*\)\s*(?:=>\s*)?\{?\s*(?:return\s+)?"
     r"(?P=answer)\s*\(\s*null\s*,\s*true\s*\))(?=(?:[^{}]|\{[^{}]{0,300}\}){0,1000}\bcredentials\s*:\s*true\b)",
     "CORS: any origin with credentials", "high", "Cross-origin access"),
    (r"--insecure\b", "Insecure flag", "medium", "Security disabled"),
    (r"\bNODE_TLS_REJECT_UNAUTHORIZED[\"']?\]?\s*[:=]\s*[\"'`]?0\b", "SSL verification disabled", "high", "MITM risk"),
    (r"[\"']rejectUnauthorized[\"'](?:\s*:|\]\s*=)\s*false\b", "SSL verification disabled", "high", "MITM risk"),
)
# ``subprocess.run(\n    cmd,\n    shell=True)``: the call written over several lines (the line rule
# above sees one line). Reported at the line of ``subprocess.``.
SHELL_TRUE_CALL = re.compile(
    r"subprocess\.(?:call|run|Popen|check_call|check_output)\s*\((?:[^()]|\([^()]*\))*?\bshell\s*=\s*True")
# The other ways to the same functions. JavaScript: the names a file gives to ``child_process`` and to its ``exec``.
_CHILD_PROCESS = r"[\"'](?:node:)?child_process[\"']"
_CHILD_PROCESS_NAME = re.compile(
    r"\bimport\s+(?:\*\s*as\s+)?(\w+)\s*(?:,\s*\{[^{}]*\}\s*)?from\s*" + _CHILD_PROCESS
    + r"|\b(?:const|let|var|import)\s+(\w+)\s*=\s*(?:await\s+)?(?:require|import)\s*\(\s*" + _CHILD_PROCESS)
_CHILD_PROCESS_PARTS = re.compile(r"\{([^{}]*)\}\s*(?:from\s*|=\s*(?:await\s+)?(?:require|import)\s*\(\s*)" + _CHILD_PROCESS)
_EXEC_RENAMED = re.compile(r"\bexec(?:Sync)?\s*(?:\bas\b|:)\s*(\w+)")
_CHILD_PROCESS_LOADED = re.compile(r"\b(?:from|import|require)\s*\(?\s*" + _CHILD_PROCESS)
# promisify(exec), util.promisify(cp.exec), require("util").promisify(require("child_process").exec): kept under a name, or called at once.
_PROMISIFY = r"(?:\b(?:\w+|require\s*\(\s*[\"'](?:node:)?util[\"']\s*\))\s*\.\s*)?\bpromisify\s*\(\s*"
_EXEC_PROMISIFIED = re.compile(
    r"(?:\b(\w+)\s*=\s*|(?<![\w$.]))" + _PROMISIFY + r"(?:(?:\w+|require\s*\(\s*" + _CHILD_PROCESS + r"\s*\))\s*\.\s*)?(\w+)\s*,?\s*\)(\s*\()?")
_CHILD_PROCESS_INLINE = re.compile(r"\b(?:require|import)\s*\(\s*" + _CHILD_PROCESS + r"\s*\)\s*\)?\s*\.\s*exec(?:Sync)?\s*\(")
_SPAWN = re.compile(r"(?<![\w$])(?:spawn|execFile)(?:Sync)?\s*\(")
# spawn("sh", ["-c", command]): the shell is the program, so its command line has the same risk without ``shell: true``.
_JS_SHELL_PROGRAM = re.compile(r"[\"'`](?:/(?:usr/)?bin/)?(?:(?:ba|z|da|k)?sh|cmd(?:\.exe)?|(?:powershell|pwsh)(?:\.exe)?)[\"'`]", re.IGNORECASE)
_JS_SHELL_COMMAND = re.compile(r"[\"'`](?:-[a-z]*c|/c|-command)[\"'`]\s*,(?!\s*\.\.\.)", re.IGNORECASE)
_CALL_LENGTH = 1500  # characters read of one call, from its name to its ``shell`` option
_SHELL_OPTION = re.compile(r"\bshell\s*:\s*true\b")
# execSync("git rev-parse HEAD"), exec(`ls`, cb), execSync("git " + "log"): nothing to inject into. Neither is a constant of the file in
# capitals: ``const CMD = "npm i"`` (a lower-case name may be another variable where it is used).
_JS_PLAIN_LITERAL = r"(?:\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\$]|\\.|\$(?!\{))*`)"
_JS_CONSTANT = _JS_PLAIN_LITERAL + r"(?:\s*\+\s*" + _JS_PLAIN_LITERAL + r")*"
_PHP_CONSTANT_ARGUMENT = re.compile(r"\s*(?:'(?:[^'\\]|\\.)*'|\"(?:[^\"\\$]|\\.)*\")\s*[,)]", re.DOTALL)
_JS_CONSTANT_ARGUMENT = re.compile(r"\s*" + _JS_CONSTANT + r"\s*[,)]")
_JS_CONSTANT_ITEM = re.compile(r"\s*" + _JS_CONSTANT + r"\s*[,\])]")
_JS_NAMED_CONSTANT = re.compile(
    r"^(?:export[ \t]+)?const[ \t]+([A-Z][A-Z0-9_]*)[ \t]*=\s*" + _JS_CONSTANT
    + r"(?:\s*;|[ \t\r]*(?:\Z|\n\s*(?:\Z|(?!(?:in|instanceof|as|satisfies)\b)[A-Za-z_$}@])))", re.MULTILINE)
_JS_NAME_ARGUMENT = re.compile(r"\s*([A-Z][A-Z0-9_]*)\s*[,)\]]")
# Python: ``run(cmd, shell=True)`` in a file that imports subprocess, whatever the name of the function.
_IMPORTS_SUBPROCESS = re.compile(r"^[ \t]*(?:import\s[^\n]*\bsubprocess\b|from\s+subprocess\s+import\b)", re.MULTILINE)
_SHELL_TRUE = re.compile(r"\bshell\s*=\s*True\b")
_CALLEE = re.compile(r"[\w.]+\s*$")
_PY_SHELL_ARGUMENT = re.compile(
    r"(?<![\w.])(?:\w+\s*\.\s*)?(?:run|call|check_call|check_output|Popen|create_subprocess_exec)\s*\(\s*[\[(]?\s*"
    r"[\"'](?:/(?:usr/)?bin/)?(?:ba|z|da)?sh[\"']\s*,\s*[\"']-[a-z]*c[\"']\s*,\s*")
_PY_CONSTANT_ITEM = re.compile(r"[A-Z][A-Z0-9_]*\s*[,\])]")
_ASYNC_SHELL = re.compile(r"(?<![\w.])(?:asyncio\s*\.\s*)?create_subprocess_shell\s*\(")
_GETOUTPUT = re.compile(r"(?<![\w.])(?:\w+\s*\.\s*)?get(?:status)?output\s*\(")

# SQL-building rules (S3). SQL lives inside string literals, so these rules run
# on the comment-free source BEFORE strings are stripped. They do not require
# the concatenated operand to be quoted: ``"SELECT ... " + userId`` matches.
# ``select`` in small letters is also an English word, so what stands before ``from`` must be a list of columns: *, a name, a quoted
# name, a call (``count(distinct u.id)``), CASE ... END, a sum of them. A second name without ``as`` counts only after a dot or a
# call (``u.name nome``): "select your file from" is a sentence.
_SQL_NAME = r"(?:[\w.]+|\\?[`\"][\w.]+\\?[`\"]|\[\w+\])"
_SQL_CALL = r"[\w.]+\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)"
_SQL_ALIAS = r"(?:\s+as\s+(?:" + _SQL_NAME + r"|'\w+'))"
_SQL_COLUMN = (
    r"(?:" + _SQL_CALL + r"(?:\s*(?:[-+*/]|\|\|)\s*(?:" + _SQL_CALL + r"|[\w.]+))*(?:" + _SQL_ALIAS + r"|\s+(?!(?:from|as)\b)\w+)?"
    r"|\w+\.\w+\s+(?!(?:from|as)\b)\w+"
    r"|case\s+(?:[\w.]+\s+)?when\s[^\"`;]{1,300}?\send\b" + _SQL_ALIAS + r"?"
    r"|(?:'[\w -]{0,40}'|\((?:[^()\n]|\([^()\n]{0,80}\)){1,200}\))" + _SQL_ALIAS
    + r"|(?:\*|\w+\.\*|" + _SQL_NAME + r"(?:\s*(?:[*+]|\|\|)\s*[\w.]+)*)" + _SQL_ALIAS + r"?)"
)
# Each column but the last is taken whole, with its comma, and never read again another way (what an atomic group does; Python
# has them from 3.11 on only): with two readings of ``u.id`` the time doubled at every column of a list that ends in something else.
_SQL_COLUMNS = r"(?:(?=(?P<column>" + _SQL_COLUMN + r"\s*,\s*))(?P=column))*" + _SQL_COLUMN
_SQL_KEYWORD = (
    r"(?:\bSELECT\b(?!(?<=[\"']SELECT)[\"'])"  # not the name of a tag: el.tagName === 'SELECT'
    r"|(?i:\binsert\s+into\b|\bupdate\s+[\w.\"`\[\]]+\s+set\b|\bdelete\s+from\b"
    r"|\bselect\s+(?:distinct\s+|top\s+\d+\s+)?" + _SQL_COLUMNS + r"\s+from\b))"
)
# "SQL string concatenation" is ``<keyword> ... + operand`` or ``operand + ... <keyword>`` on
# one line, where an operand is ``[A-Za-z_$][\w$.\[\]()]*``. It is not a single regex: that
# regex rescanned the rest of the line from every ``x +`` and was quadratic in the line
# length (87 s for a 400 KB single-line bundle). ``_sql_concatenation_lines`` reads each
# line once.
SQL_CONCATENATION = ("SQL string concatenation", "critical", "SQL injection risk")
_SQL_KEYWORD_RE = re.compile(_SQL_KEYWORD)
_PLUS_OPERAND = re.compile(r"\+\s*[A-Za-z_$]")
_OPERAND_START = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$")
_OPERAND_PUNCTUATION = frozenset("_$.[]()")
_OPERAND_GAP = 200  # white space (line breaks included) accepted between "+" and its operand
# A string that holds a keyword and, after it, a hole (``{`` of an f-string, ``${`` of a template). Each string
# is read once (``_interpolated_sql``): as one regular expression, every keyword of a long seed without a
# hole searched the rest of the string again (0.76 MB took 19 s).
SQL_F_STRING = ("SQL f-string", "critical", "SQL injection risk")
SQL_TEMPLATE = ("SQL template literal interpolation", "critical", "SQL injection risk")
_F_STRING = re.compile(r"\b(?:[fF][rR]?|[rR][fF])(?P<q>\"\"\"|'''|\"|')")
_REST_OF_STRING = {
    '"': re.compile(r"[^\"\\\n]*(?:\\.[^\"\\\n]*)*"), "'": re.compile(r"[^'\\\n]*(?:\\.[^'\\\n]*)*"),
}
SQL_PATTERNS: Tuple[Tuple["re.Pattern[str]", str, str, str], ...] = (
    # The formatted string is the one that holds the keyword: execute("SELECT ... %s", ("%d" % n,)) is safe.
    # One rule per quote; ``_closes_sql`` checks that the quote is the one that opened the string. ("a" "b"
    # is one string in Python.)
    (
        re.compile(_SQL_KEYWORD + r"(?:[^\n\"\\]|\\.|\"[ \t]+\"){0,1000}\"{1,3}(?P<after>\s*(?:%\s*(?:[A-Za-z_(]|[\"'][^\"'\n]{1,5}[\"']\.join\()|\.format\s*\())"),
        "SQL string formatting", "critical", "SQL injection risk",
    ),
    (
        re.compile(_SQL_KEYWORD + r"(?:[^\n'\\]|\\.|'[ \t]+'){0,1000}'{1,3}(?P<after>\s*(?:%\s*(?:[A-Za-z_(]|[\"'][^\"'\n]{1,5}[\"']\.join\()|\.format\s*\())"),
        "SQL string formatting", "critical", "SQL injection risk",
    ),
)
# A tagged template sends every ``${value}`` as a parameter (postgres.js, Prisma, Drizzle, Kysely, slonik).
# Only these tags: ``String.raw`` and ``dedent`` return a plain string.
_SQL_TAG = re.compile(r"(?:\b(?:sql|SQL|tx|trx)|\$queryRaw|\$executeRaw)\s*(?:<[^`()]*>)?\s*$")
# sql`... ${sql.raw(id)}` is not a parameter; sql.raw("ASC") is a constant.
_RAW_IN_TAG = re.compile(r"(?:\$\{\s*|\w\s*\.\s*)(?:raw|unsafe)\(\s*(?![\s\"']|`[^`$]*`\s*\))")
_TEMPLATE_TEXT = re.compile(r"\\.|`|\$\{", re.DOTALL)
_TEMPLATE_CODE = re.compile(r"[`{}]|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'")

# SQL built inside or around ONE string literal (PHP, Ruby, Go, Java): ``_literal_sql_lines``.
SQL_INTERPOLATION = ("SQL string interpolation", "critical", "SQL injection risk")
# A table, a column list or a prefix cannot be a bound parameter: these names in these places are accepted.
_SQL_NAME_PLACE = r"(?i:\b(?:from|join|into|update|table)\s+\\?[`\"\[]?)"
_PHP_SAFE = re.compile(
    r"\{?\$(?:this->)?wpdb->\w+\}?|\$\w*(?i:placeholders?)\w*"
    r"|" + _SQL_NAME_PLACE + r"\{?\$(?!_)[\w>\[\]'\"-]*(?i:table|prefix|schema)\w*(?:['\"]?\]|->\w+)?\}?")
_PHP_VARIABLE = re.compile(r"(?<!\\)\$[A-Za-z_]|(?<!\\)\{\$")
_PHP_WHOLE_VARIABLE = re.compile(r"\{?(\$\w+)(?![\w\[]|->)\}?")
_PHP_JOIN = re.compile(r"\s*\.\s*")
_PHP_CAST = re.compile(r"\((?:int|integer|float|bool)\)\s*\$?")
_PHP_OPERAND = re.compile(r"\$\w+(?:->\w+|::\$?\w+|\[[^\]\n]*\])*")
_PHP_CALL = re.compile(r"\\?[A-Za-z_][\w\\]*(?:::\w+)*")
_PHP_ESCAPE = re.compile(r"(?:quote\w*|\w*escape\w*|esc_\w+|prepare|intval|floatval|absint|count|implode|join)$", re.IGNORECASE)
_PHP_JOINED = re.compile(r"(?:implode|join)$", re.IGNORECASE)  # joins the items as they are
_PHP_REQUEST = re.compile(r"\$_(?:GET|POST|REQUEST|COOKIE|SERVER)\b")
# Data of the request in PHP, JavaScript and Ruby, and its keys (``$_POST["quote"]`` names no function).
_REQUEST = re.compile(
    r"\$_(?:GET|POST|REQUEST|COOKIE|SERVER)\b|\$request\b|\brequest\s*\(\s*[\"']|\breq(?:uest)?\.(?:query(?:_params)?|body|params?|cookies|headers|args|form|values|GET|POST)\b"
    r"|\bctx\.(?:query|params|request)\b|\b(?:params|cookies)\[")
_REQUEST_KEY = re.compile(r"((?:\$_\w+|\b(?:params|query|body|cookies|headers))\s*\[)[^\]\n]{0,200}\]")
# What makes a value safe: a call (``$db->quote($x)``), a cast, or a function passed by name (``array_map("intval", $ids)``).
_SQL_ESCAPED = re.compile(
    r"\((?:int|integer|float|bool)\)\s*(?:\$\w+(?:->\w+|\[[^\]\n]{0,200}\])*)?|\.to_[if]\b|&:to_[if]\b"
    r"|(?<![\w$])(?P<name>quote\w*|\w*escape\w*|esc_\w+|intval|floatval|absint|to_[if]|parseInt|parseFloat|Number|Integer|Float|is_numeric|ctype_digit"
    r"|create\w*Parameter|md5|sha1|crc32|count|strlen|bin2hex|date)(?P<after>\s*\(|[\"'])?", re.IGNORECASE)
_ITEM_BEFORE = re.compile(r"map\s*[({][^;]{0,40}(?:=>|\breturn|\|)[\s\"'`.+${]{0,8}[\w$>.:-]*$")  # array_map(fn($i) => (int) $i, $ids)
_MARKER_LIST = re.compile(r"placeholder|\b(?:array_fill|str_repeat|fill)\s*\(|[\"']\?[\"']", re.IGNORECASE)
_RUBY_SAFE = re.compile(
    r"#\{[^{}]*\b(?:quote\w*|sanitize_sql(?!_like)\w*|placeholders?)\b[^{}]*\}|#\{[^{}]*\.to_i\}"
    r"|" + _SQL_NAME_PLACE + r"#\{[\w.:]*(?i:table|prefix|schema)\w*\}")
# Rails: a piece of SQL as an argument, User.where("name = '#{name}'"). Only the methods below; without a receiver, as in a scope,
# ``order`` is too common a word unless it has its parenthesis. A constant and the name of a table are accepted.
_RUBY_FRAGMENT = re.compile(
    r"(?:\.\s*(?:re)?order|(?<![\w.@$:])(?:re)?order(?=\s*\()|(?:\.\s*|(?<![\w.@$:]))(?:where(?:\s*\.\s*not)?|having|find_by_sql|count_by_sql))"
    r"(?:\s*\(\s*|[ \t]+)(?:\[\s*|Arel\.sql\s*\(\s*)?(?=[\"']|params\[[^\]\n]{1,60}\]\s*\+)")
_RUBY_ANY_HOLE = re.compile(r"#\{[^{}\n]*\}")
_RUBY_TABLE_HOLE = re.compile(r"#\{[\w.:@]*(?:table|alias)\w*\s*\}(?=[`\"\\]{0,2}\.)")  # "#{posts_table}.id = 1"
_RUBY_ARGUMENTS = r"\((?:[^()\n]|\([^()\n]{0,80}\)){0,200}\)"
# One term of a hole that is no text of a user: a constant (User.statuses[:active] too), a number, a quoted value, a query, a date.
_RUBY_SQL_SAFE = re.compile(
    r"\s*(?:-?\d[\w.]*|(?:::)?[A-Z]\w*(?:::[A-Z]\w*)*(?:(?:\.\w+)?\[\s*(?::\w+|\"\w+\"|'\w+')\s*\])?"
    r"|[\w.:@]*(?:\btable_name|\bprimary_key|\bclass\.name|\.id|\bquoted\w*)|[\w.:@]*placeholders?(?:" + _RUBY_ARGUMENTS + r")?(?:\.join" + _RUBY_ARGUMENTS + r")?"
    r"|[\w.:@]*\b(?:quote\w*|sanitize_sql(?!_like)\w*|Integer|Float)(?:\s*" + _RUBY_ARGUMENTS + r"|[ \t]+[\w.@]+)"
    r"|[^\n]*(?:\.to_[if](?:\(\))?(?:\.to_s)?|\.to_sql|\.(?:map|collect)\(&:(?:to_[if]|id)\)(?:\.join" + _RUBY_ARGUMENTS + r")?)"
    r"|(?:(?:Date|Time|DateTime)\.(?:zone\.)?(?:today|now|current)|\d+\.\w+\.(?:ago|from_now))(?:\.\w+(?:\([^(){}\n]{0,40}\))?)*)\s*")
_PLUS_JOIN = re.compile(r"\s*\+\s*")
_SQL_HOLE = re.compile(r"\{?\$[\w>-]+\}?|#\{[^{}]*\}|%(?:\d+\$|\[\d+\])?[svq]")  # read as a name by ``_is_sql``
_FORMAT_CALL = re.compile(r"(?:\bSprintf|\bFprintf|\bString\s*\.\s*format)\s*\(\s*(?:&?[\w.]+\s*,\s*)?$")
_FORMATTED_CALL = re.compile(r"\s*\)?\s*\.\s*formatted\s*\(")
_FORMAT_NAME = re.compile(r"(?i:\b(?:select|from|join|into|update|table|order\s+by|group\s+by)\s+[`\"\[]?)%(?:\d+\$|\[\d+\])?[+#-]?[svq]")
_FORMAT_IN = re.compile(r"(?i:\bin\s*\(\s*)%(?:\d+\$|\[\d+\])?[sv]\s*\)")
_FORMAT_LIST = re.compile(r"placeholder|\bRepeat\(|nCopies", re.IGNORECASE)
_FORMAT_TEXT = re.compile(r"%(?:\d+\$|\[\d+\])?[+#-]?\d*[svqS]")
# The same in PHP, Ruby and JavaScript, by any function named so (``util.format``, ``vsprintf``, ``$this->sprintf``). A query is also put
# together from parts there ("... WHERE %s"): ``_formats_a_value`` looks at the place and at the argument of each mark.
_SCRIPT_FORMAT_CALL = re.compile(r"(\w*(?:format|printf))(?:\s*\(\s*|[ \t]+)$", re.IGNORECASE)
_JS_FORMAT = re.compile(r"(?:format|printf)\s*\(|\.\s*replace\s*\(\s*[\"']%s", re.IGNORECASE)
_COMMA = re.compile(r"\s*,")
_REPLACED_CALL = re.compile(r"\s*\)?\s*\.\s*replace\s*\(\s*([\"'])%s\1")  # "... = '%s'".replace("%s", name)
_RUBY_PERCENT = re.compile(r"\s*%\s*(?=\[)")  # "... = '%s'" % [name]
_NAMED_FORMAT = re.compile(r"(\$?\w+)\s*=\s*$")  # $sql = "... = '%s'"; sprintf($sql, $name)
_FORMAT_MARK = re.compile(r"%(?:(?P<number>\d+)\\?\$)?[-+0#]*\d*(?:\.\d+)?(?P<type>[bcdeEfFgGosuxXipjOIL%])")
# Where a value goes when it is not between single quotes: after a comparison, LIKE, LIMIT, OFFSET, and in the list of IN and VALUES.
# The only item of a list is a list itself: ``IN (%s)``, ``VALUES (%s)``.
_VALUE_BEFORE = re.compile(
    r"(?i:(?:(?<!-)[=<>]|\b(?:like|limit|offset))\s*(?:\\?\"[^\"'%]{0,40})?|\b(?:in|values)\s*\((?P<items>[^()]*,)?\s*)$")
_PLAIN_VALUE = re.compile(r"\s*[@$]{0,2}[A-Za-z_][\w$]*(?:(?:->|::\$?|\??\.)\w+|\[[^\]\n]{0,200}\])*[!?]?\s*")
_FIXED_ARGUMENT = re.compile(r"\s*(?:\"[^\"$#\\]*\"|'[^'\\]*'|-?[\d.]+|(?:\w+::)?[A-Z][A-Z0-9_]*)\s*")
_SAFE_NAME = re.compile(r"quoted|escaped|(?<!un)safe|placeholder", re.IGNORECASE)
_SQL_PART_NAME = re.compile(r"param|marker|bind|sql|\bcol|column|field|table|alias|expr|cast|clause", re.IGNORECASE)
_ARGUMENT_TOKEN = re.compile(r"[\"'`()\[\]{},;\n]")
_LIST_ARGUMENT = re.compile(r"\s*(?:array\s*\(|\[)")
_ARGUMENTS_LENGTH = 2000


# ``dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(html) }}`` hands React a sanitized value, which
# is the documented way to use it, so it is not a finding. Only a value that IS one sanitizer call counts:
# ``sanitize(a) + b``, a bare variable or an unknown helper stay findings (the scanner does no data flow).
_INNER_HTML_NAME = re.compile(r"dangerouslySetInnerHTML", re.IGNORECASE)
_INNER_HTML_VALUE = re.compile(r"\s*(?:=\s*\{|:)\s*\{\s*__html\s*:\s*")
_SANITIZER_CALL = re.compile(r"(?:(?:DOMPurify|purify)\s*\.\s*sanitize|sanitizeHtml|filterXSS)\s*\(", re.IGNORECASE)
_LESS_THAN_ESCAPED = re.compile(r"\s*\.\s*replace(?:All)?\s*\(\s*(?:/</g|[\"']<[\"'])\s*,\s*[\"'`]\\\\u003[cC][\"'`]\s*\)\s*,?\s*\}")
_AFTER_SANITIZER_CALL = re.compile(r"\s*(?:as\s+string\s*)?,?\s*\}")
# Where the value of ``el.innerHTML = ...`` ends: a line that starts with an operator continues it.
_AFTER_HTML_VALUE = re.compile(r"[ \t\r]*(?:as[ \t]+string[ \t\r]*)?(?:[;,)}\]]|\Z|\n(?!\s*[-+*/%.?|&(\[`]))")
_HTML_SINKS = {"innerHTML assignment", "outerHTML assignment", "insertAdjacentHTML"}


# --------------------------------------------------------------------------
# Secrets found by the name of a key: the name AND the shape of the value decide.
# --------------------------------------------------------------------------

# How the name of a key ends. ``pass`` only as a word (``DB_PASS``, ``dbPass``; not ``compass``).
# ``DB_PASSWORD_PROD``, ``JWT_SECRET_V2``, ``passwordStaging``, ``PASSWORD1``: the environment or the number of the secret.
_NAME_SUFFIX = r"(?:[_.-]?(?:prod(?:uction)?|staging|stg|live|dev(?:elopment)?|primary|secondary|v?\d{1,2}))"
_SECRET_NAME = (
    r"(?:(?:azure|google)[\w.-]{0,60}?(?:key|credentials?|connection[_.-]?string|sas(?:[_.-]?url)?)"
    r"|api[_.-]?key|token|password|passwd|passphrase|pwd|(?<![a-z])pass|(?-i:(?<=[a-z0-9])Pass)"
    r"|secret(?:[_.-]?(?:key(?:[_.-]?base)?|access[_.-]?key))?"
    r"|(?:access|private|encryption|signing|master)[_.-]?key)"
    + _NAME_SUFFIX + "?"
)
# A literal: "v", 'v', `v` (JavaScript and Go), """v""", b"v", r"v", @"v" (C#).
_LITERAL = r"(?:(?:[bru]{1,2}|@)(?=[\"']))?(?P<q>\"\"\"|'''|[\"'`])(?P<value>(?:\\.|(?!(?P=q))[^\\\n])+)(?P=q)"
_TYPE = r"&?(?:'static\s+)?[a-z_$][\w.$]*(?:<[^<>\n=]{0,60}>|\[[^\[\]\n=]{0,60}\])*"  # string, Optional[str], Foo.Bar<T>
_ASSIGNED = r"[!?]?\s*(?P<sep>=>|:=|:\s*" + _TYPE + r"(?:\s*[|&]\s*" + _TYPE + r")*\s*=(?![=>])|(?<=[ \t])string\s*=(?!=)|[=:]|,)\s*"
# ``name = "v"``, ``"name": "v"``, ``cfg["name"] = "v"``, ``'name' => 'v'``, ``name := "v"``,
# ``name: string = "v"``, ``name string = "v"``, ``name = ("v"``, ``name = []byte("v"``, ``define('NAME', 'v')``;
# in YAML also ``name: &anchor "v"`` and ``name: !!str "v"``.
_QUOTED_SECRET = re.compile(
    _SECRET_NAME + r"(?P<kq>[\"']?)\]?" + _ASSIGNED + r"(?:(?:&[\w-]+|!!str)[ \t]+){0,2}(?:\[\]byte)?(?:\(\s*)?" + _LITERAL + r"(?!\s*:)",
    re.IGNORECASE,
)
# The value used when an environment variable is missing: ``process.env.X || "v"``, ``os.getenv("X", "v")``,
# ``os.environ.get("X") or "v"``, ``ENV.fetch("X", "v")``, ``ENV.fetch("X") { "v" }``, ``env('X', 'v')``, ``getenv('X') ?: 'v'``.
_ENV_CALL = (r"(?:get_?env\w{0,40}|\benv(?:\.[a-z]\w*)?|\bENV\.fetch|environ\.(?:get|setdefault)|getOrDefault|\bconfig(?:\.get)?|SetDefault)"
             r"\(\s*[\"'][\w.-]+[\"']")
_ENV_FALLBACK = re.compile(
    r"(?P<read>(?:\b(?:process|import\.meta|Bun)\.env(?:\.\w+|\[\s*[\"']\w+[\"']\s*\])|(?:\bENV|\b_ENV|\b_SERVER|\benviron)\[\s*[\"']\w+[\"']\s*\]"
    r"|" + _ENV_CALL + r"\s*\))!?\s*(?:\|\||\?\?|\?:|\bor\b|\{)"
    r"|" + _ENV_CALL + r"\s*,\s*(?:default\s*=)?)\s*\(?" + _LITERAL,
    re.IGNORECASE,
)
_ENV_READ_NAME = re.compile(r"\b(?:process|meta|Bun)\.env\.(\w+)|[\"']([\w.-]+)[\"']", re.IGNORECASE)
_ENDS_AS_SECRET = re.compile(r"[\w$.-]*" + _SECRET_NAME, re.IGNORECASE)
_ASSIGNED_BEFORE = re.compile(r"(?P<key>[\w$.-]*" + _SECRET_NAME + r")[\"']?\]?" + _ASSIGNED + r"(?:\(\s*)?(?:\w+\.){0,3}$", re.IGNORECASE)
# ``${DB_PASSWORD:-v}`` (Compose, shell) and ``${db.password:v}`` (Spring) inside a longer value.
_DEFAULT_INSIDE = re.compile(
    r"\$\{(?P<key>[\w.-]*" + _SECRET_NAME + r")(?::(?![-=?+])|:?[-=])(?P<value>[^{}$\"'\s]+)\}", re.IGNORECASE)
# One ``NAME=value`` or ``name: value`` per line, the value without quotes. ``- NAME=value`` is an
# item of a Docker Compose ``environment`` list.
_UNQUOTED_SECRET = re.compile(
    r"^\ufeff?[ \t]*(?:export[ \t]+|-[ \t]+[\"']?)?[\"']?(?P<key>[\w.-]*" + _SECRET_NAME + r")[\"']?"
    r"[ \t]*[=:][ \t]*(?P<value>[^\s\"'][^\n]*)$",
    re.IGNORECASE | re.MULTILINE,
)
_UNQUOTED_SUFFIXES = {".yaml", ".yml", ".ini", ".conf", ".cfg", ".cnf", ".properties"}  # and every environment file (``_is_env_file``)
_TRAILING_COMMENT = re.compile(r"\s+[#;].*$")
_YAML_SUFFIXES = {".yaml", ".yml"}
_RESOURCE_SUFFIXES = _YAML_SUFFIXES | {".json", ".tf", ".tfvars"}  # files where ``secret`` often names a resource
_YAML_DOCUMENT = re.compile(r"^---(?=\s|$)", re.MULTILINE)
_YAML_NODE_PREFIX = re.compile(r"(?:(?:&[^\s,\[\]{}]+|!!str)[ \t]+)+")  # password: &anchor value, password: !!str value
# ``password: |`` or ``password:`` with the value on the next line.
_YAML_NEXT_LINE = re.compile(
    r"^(?P<indent>[ \t]*(?:-[ \t]+)*)[\"']?(?P<key>[\w.-]*" + _SECRET_NAME + r")[\"']?[ \t]*:(?:[ \t]+(?:&[\w-]+|!!str))*"
    r"[ \t]*(?P<block>[|>][-+0-9]{0,2})?[ \t]*(?:#[^\n]*)?\n(?P<inner>[ \t]+)(?P<value>[^\s\"'][^\n]*)$", re.IGNORECASE | re.MULTILINE)
_YAML_NOT_A_SCALAR = re.compile(r"-[ \t]|[#&*!|>@`{\[]|[\"'\w.$/-]+[ \t]*:(?:\s|$)")
_NEXT_INDENT = re.compile(r"\n(?:[ \t]*\n)*(?P<indent>[ \t]*)\S")
_YAML_FLOW = re.compile(r"\{[^{}]{1,2000}\}")  # db: {user: app, password: v}
_FLOW_SECRET = re.compile(
    r"(?<=[{,\s])[\"']?(?P<key>[\w.-]*" + _SECRET_NAME + r")[\"']?\s*:\s+(?:(?:&[\w-]+|!!str)[ \t]+)*"
    r"(?P<value>[^\s\"'&*!|>@`\[\]{},][^,{}\[\]\n]*)", re.IGNORECASE)
# ``- name: DB_PASSWORD`` / ``value: v`` (Kubernetes, Helm), ``{"name": "DB_PASSWORD", "value": "v"}`` (ECS), either order.
_PAIR_SUFFIXES = {".yaml", ".yml", ".json", ".tf", ".tfvars", ".toml"}
_PAIR_NAME = r"(?<![\w.-])(?:parameter)?(?:name|key)[\"']?\s*[:=]\s*[\"']?(?P<key>[\w./-]*" + _SECRET_NAME + r")(?![\w./-])[\"']?"
_PAIR_VALUE = (r"[\"']?(?<![\w.-])(?:parameter)?value[\"']?\s*[:=]\s*(?:(?:&[\w-]+|!!str)[ \t]+)*(?:(?P<q>[\"'])(?P<quoted>(?:\\.|(?!(?P=q))[^\\\n])+)(?P=q)"
               r"|(?P<plain>[^\s\"',{}\[\]&*!|>@`][^\n,{}]{0,500}))")
_PAIR_GLUE = r"(?:[ \t]*#[^\n]*)?\s*(?:,\s*)?"
_NAME_VALUE = (
    re.compile(_PAIR_NAME + _PAIR_GLUE + r"(?:\"\w+\"\s*:\s*(?:\"[^\"\n]{0,200}\"|\w+)\s*,\s*){0,2}" + _PAIR_VALUE, re.IGNORECASE),
    re.compile(_PAIR_VALUE + _PAIR_GLUE + r"[\"']?" + _PAIR_NAME + r"(?=\s*(?:[,}#\n]|$))", re.IGNORECASE),
)
# Shell scripts and Dockerfiles: a value is one word, and "$" in it is a variable.
_SHELL_SUFFIXES = {".sh", ".bash", ".zsh"}
_SHELL_SECRET = re.compile(
    r"(?:^|[;&|(]|\b(?:export|local|readonly|env|declare(?:[ \t]+-\w+)*))[ \t]*(?P<key>\w*" + _SECRET_NAME + r")=(?P<value>[^\s\"'`;&|()<>]+)",
    re.IGNORECASE | re.MULTILINE)
_DOCKER_VARIABLES = re.compile(r"^[ \t]*(?:ENV|ARG)[ \t]+(?P<body>[^\n\\]*(?:\\[\s\S][^\n\\]*)*)", re.IGNORECASE | re.MULTILINE)
_DOCKER_SECRET = re.compile(r"(?<!\S)(?P<key>\w*" + _SECRET_NAME + r")=(?P<value>[^\s\"']+)", re.IGNORECASE)
_DOCKER_OLD_FORM = re.compile(r"(?P<key>\w*" + _SECRET_NAME + r")[ \t]+(?P<value>[^\s=][^\n]*)", re.IGNORECASE)  # ENV NAME value
_GROOVY_SECRET = re.compile(r"(?<![\w.$\"'-])(?P<key>\w*" + _SECRET_NAME + r")[ \t]+" + _LITERAL + r"(?!\s*:)", re.IGNORECASE)  # password 'v' (Gradle)
_NPMRC_SECRET = re.compile(r"^[ \t]*(?:[^\s=]*:)?(?P<key>_authToken|_auth|_password)[ \t]*=[ \t]*(?P<value>[^\s\"']+)", re.MULTILINE)
_SHELL_VARIABLE = re.compile(r"\$[\w({@*#?!$-]")

# A literal password inside a connection string, judged by its shape like the value of a password key.
# Like in ``SECRET_PATTERNS``, a pattern runs when the file holds one of its words.
_IN_CONNECTION_STRING = (
    # scheme://user:password@host; https://user:...@host is how a manual writes it
    (("://",), re.compile(r"(?<=[a-z0-9])://(?!(?<=http://|ttps://)user(?:name)?:)[^\s\"'`/@:<>\[\]{}]{0,200}:(?P<value>[^\s\"'`/@?#<>\[\]{}]{1,200})@[\w\[$]", re.IGNORECASE)),
    # jdbc:mysql://db/app?user=app&password=v
    (("password=", "pwd="), re.compile(r"(?<!http)(?<!https)://[^\s\"'`]{1,300}?[?&;](?P<key>password|pwd)=(?P<value>[^&;\"'`\s]{1,200})", re.IGNORECASE)),
    # user:password@tcp(host:3306)/db (Go, MySQL)
    (("@tcp(", "@unix("), re.compile(r"(?<![\w.-])[\w.-]{1,60}:(?P<value>[^\s\"'`@/:]{1,200})@(?:tcp|unix)\(", re.IGNORECASE)),
)
# Server=db;User Id=sa;Password=v (ADO.NET, ODBC, OLE DB), host=db user=app password=v (PostgreSQL). In a
# configuration file a known field stands before or after the password; in code see ``_literal_connection_passwords``.
_CONNECTION_FIELD = (r"(?:server|data source|host|database|dbname|initial catalog|user(?: ?id|name)?|uid|port|dsn|driver|provider"
                     r"|persist security info|encrypt|trustservercertificate)")
_IN_FIELD_LIST = (
    (("password", "pwd"), re.compile(r"\b" + _CONNECTION_FIELD + r"[ ]?=[^\"'`\n]{0,500}?[;\s][ ]?(?P<key>password|pwd)[ ]?=[ ]?(?P<value>[^;&\"'`\s]{1,200})", re.IGNORECASE)),
    (("password", "pwd"), re.compile(r"\b(?P<key>password|pwd)[ ]?=[ ]?(?P<value>[^;&\"'`\s]{1,200});[ ]?" + _CONNECTION_FIELD + r"[ ]?=", re.IGNORECASE)),
)
_CONNECTION_PASSWORD = re.compile(
    r"(?<![\w.-])(?P<key>password|pwd)[ ]?=[ ]?(?P<value>\{[^{}\"'`\n]{1,200}\}|[^;&\"'`\s]{1,200})", re.IGNORECASE)
_FIRST_FIELD = re.compile(r"[ ]*(?:[A-Za-z][\w .-]{0,40}=[^;]*;|(?:" + _CONNECTION_FIELD + r"|\w{1,40})[ ]?=[ ]?\S*\s)", re.IGNORECASE)
_FIELD_AFTER = re.compile(r";[ ]*(?:[\"'`]|[A-Za-z][\w .-]{0,40}=)|[ ]+\w{1,40}[ ]?=")
_CONNECTION_LEAD = 700  # characters read before a password, back to the quote that opens the string
_OPEN_HOLE = re.compile(r"\{[A-Za-z_][\w.]*[\[(]")  # f"...;Pwd={os.environ['X']}"
# Generated files: every name in them is a package name (``csrf-token: 2.1.0``).
_LOCK_FILE_NAMES = {"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "composer.lock", "deno.lock"}
# Translation files: a value is a label unless it holds a digit.
_LANGUAGE = (r"(?:ar|bg|bn|ca|cs|da|de|el|en|es|et|fa|fi|fr|gl|he|hi|hr|hu|id|it|ja|ko|lt|lv|ms|nb|nl|no|pl|pt|ro|ru|sk|sl|sr"
             r"|sv|th|tr|uk|ur|vi|zh)(?:[-_][a-z]{2,4})?")
_LOCALE_FOLDER = r"(?:^|/)(?:locales?|i18n|l10n|lang|langs|languages|translations?"
_LOCALE_PATH = re.compile(
    _LOCALE_FOLDER + r"|messages)/|(?:^|/)messages(?:_\w+)?\.\w+$|_[a-z]{2}(?:_[a-z]{2})?\.properties$"
    r"|(?:^|/)" + _LANGUAGE + r"\.(?:json|ya?ml)$", re.IGNORECASE)
# Labels kept in code need both: a folder of translations, and in it a language or a file of texts (``lang/en/auth.php``,
# ``locales/pt-BR.ts``), or the name ``messages.ts``. ``src/messages/kafka.js`` and ``src/it.ts`` are code.
_LOCALE_CODE_PATH = re.compile(
    _LOCALE_FOLDER + r")/(?:.*/)?(?:" + _LANGUAGE + r"(?:/.*|\.\w+)|(?:translations?|strings|resources|labels)\.\w+)$"
    r"|(?:^|/)messages\.\w+$", re.IGNORECASE)

# A value that only repeats what the field is (``password: "Password"``, ``csrfToken: "csrf-token"``,
# ``"password": "string"``), or its label in another language, is no secret.
_FIELD_WORDS = frozenset("""
password passwd pwd pass passphrase passcode token secret key api apikey credential credentials auth oauth bearer
access refresh session csrf xsrf id user username email login signin signup name value field form input label text
type string str number integer boolean bool object null none undefined required optional default enabled disabled
hidden masked redacted new old current confirm confirmation repeat reset forgot forgotten change update show hide
invalid wrong incorrect missing expired weak x client public private
csrfmiddlewaretoken
passwort kennwort wachtwoord contrasena clave senha palavra passe mot de motdepasse losenord passord adgangskode
kodeord salasana haslo heslo jelszo parola parole parool lozinka geslo sifre sandi lykilord slaptazodis
""".split())
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_REPEATED = re.compile(r"([*xX.•_-])\1{2,}")

# The value names another place: a template, a variable, a function call, a secret manager.
_TEMPLATE = re.compile(r"\$\{|\{\{|#\{|<%|\$\((?=[A-Za-z_][\w./-]*[\s)]|\s*[<./\"'$~])")
_VARIABLE = re.compile(
    r"\$(?:[A-Z_][A-Z0-9_]*|[A-Za-z_]+(?:->\w+|\[[^\]]*\])*)"  # $DB_PASSWORD, $password; not $ecret2026
    r"|%\w+%|%env\(.*|%\(?\w*\)?s|<[^>]*>|\[[^\]]*\]|\{[^{}]*\}|\(\(.*\)\)"
    r"|@?[A-Za-z_][\w.]*\(.*\)|enc[\[(].*"
    r"|(?:process\.env|import\.meta\.env|os\.environ|secrets|env|vars?|local|config|props|this|self)\.[\w.\[\]\"']+"
    r"|(?:vault|op|ssm|sm|secretsmanager|awssm|gcpsm|doppler|keyvault|env|ref\+\w+|arn:aws[\w-]*):\S+",
    re.IGNORECASE)
_VARIABLE_CASE = re.compile(r"\$[A-Za-z_]*[a-z]\w*")
_VARIABLE_DEFAULT = re.compile(r"\$\{(?:[\w.-]+:(?![-=?+])|\w+:?[-=])([^{}$]+)\}")  # Compose ${DB_PASSWORD:-value}, Spring ${db.password:value}
# What describes the field and holds no value of it: a validation rule (Laravel ``required|min:8``, CodeIgniter
# ``min_length[8]``), a type or a column (``string|null``, ``varchar(60)``, the cast ``hashed``).
_RULE = re.compile(
    r"(?:accepted|after|alpha(?:_dash|_num(?:eric)?)?|array|bail|before|between|boolean|confirmed|current_password|date|declined"
    r"|different|digits(?:_between)?|email|exists|filled|in|integer|ip|is_unique|json|lowercase|matches|max(?:_?length)?|min(?:_?length)?"
    r"|missing|mimes|not_?(?:in|regex)|nullable|numeric|present|prohibited|regex(?:_match)?|required(?:_\w+)?|same|size|sometimes"
    r"|starts_with|ends_with|string|trim|ulid|unique|uppercase|url|uuid|valid_\w+)(?P<arguments>[:\[].*)?", re.IGNORECASE)
_RULE_ALONE = re.compile(r"(?:required|nullable|sometimes|confirmed|filled|prohibited)(?:_\w+)?", re.IGNORECASE)
_COLUMN_TYPE = (
    r"\??(?:str|string|secretstr|(?:var|nvar|n)?char|varchar2|(?:tiny|medium|long)?text|n?clob|blob|bytea|(?:var)?binary|u?int(?:8|16|32|64)?"
    r"|integer|bigint|bool|boolean|number|numeric|date|datetime|timestamp|jsonb?|uuid|array|list|collection|object|null|nil|none|undefined"
    r"|unknown|any|hashed|encrypted|optional|required|nullable|unique|index|uniq)(?:\(\d+(?:,\d+)?\)|\[\d*\]|:\d+)?[?!]?")
_COLUMN = re.compile(_COLUMN_TYPE + r"(?:[|&:,/]" + _COLUMN_TYPE + r")*", re.IGNORECASE)
_FORMAT_HOLE = re.compile(r"%(?:\(\w+\))?[sdvqr](?![A-Za-z0-9])|\{(?:[A-Za-z_]\w*|\d?)\}")  # "token=%s", "Token {key}": a quoted string of code
_TERMINAL_COLOR = re.compile(r"\\(?:033|x1b|e|u001b)\[", re.IGNORECASE)  # PASS="\033[32mPASS\033[0m"
_HEX_COLOR = re.compile(r"#(?:[0-9a-f]{3,4}){1,2}", re.IGNORECASE)  # the "token" of a theme
_VERSION = r"[~^<>=!]{0,3}v?\d+(?:\.(?:\d+|[xX*]))*(?:[-+.][0-9A-Za-z.+-]*)?"
_VERSION_RANGE = re.compile(_VERSION + r"(?:(?:\|\||,)" + _VERSION + r")*")  # white space is already ruled out
_VERSION_HINT = re.compile(r"\d\.[\dxX*]|^[~^<>=]")
_PACKAGE_SOURCE = re.compile(
    r"(?:npm|workspace|file|link|portal|patch|catalog|jsr|github|gitlab|bitbucket|git(?:\+\w+)?|ssh):", re.IGNORECASE)
_URL = re.compile(r"(?:https?|wss?|ftp)://(?![^/\s:@]*:[^/\s@]+@)", re.IGNORECASE)  # not https://user:password@host
_PATH = re.compile(r"(?:~|\.{1,2})?/|[A-Za-z]:[\\/]")
_FILE_NAME = re.compile(
    r"[\w./\\-]+\.(?:json|pem|key|crt|cer|p12|pfx|jks|txt|ya?ml|env|html?|[cm]?[jt]sx?|vue|svelte|php|py|rb|sh|css|svg|png|md|conf|ini|toml)",
    re.IGNORECASE)
_CODE_GLUE = re.compile(r"[+.].*[+.]|[,)\]};].*", re.DOTALL)  # minified ``"&token="+e.token+"&x="``
_ENV_NAME = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+")
# ``postgres-credentials-v2``, ``wildcard-tls-2026``: words and a version, the name of a resource.
# No word fits two alternatives ("v1" did): that made a failed match exponential in the number of words.
_RESOURCE_WORD = r"(?:[a-z]+\d{0,2}|v\d{3,4}|\d{1,4})"
_RESOURCE_NAME = re.compile(_RESOURCE_WORD + r"(?:[-_./]" + _RESOURCE_WORD + r")+")
_REFERENCE_KEY = re.compile(r"(?:tls|pull|external|sealed)[_.-]?secret$|existing[_.-]?secret[\w.-]*$", re.IGNORECASE)
_DNS_NAME = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)+")
# Word-only values (``_is_weak_secret``): letters, digits and symbols of one token; no "/", "." or ":" (a Vault
# path, a property name).
_WEAK_VALUE = re.compile(r"[\w@!#$%^&*+=?~-]+")
_CONSTANT_NAME = re.compile(r"[A-Za-z@_./:-]+")
_NAME_ROLE_WORDS = frozenset(
    "screen page route view modal input field form request requested success failure event action bcrypt"
    " hash hashed digest encrypted column mismatch".split())
# What code writes under the key of a field and is no secret: the selector of an input, a pattern, an icon.
_SELECTOR_OR_PATTERN = re.compile(
    r"(?:css=)?[\w#.>:-]*\[(?:type|name|id|for|placeholder|autocomplete|formcontrolname|aria-[a-z]+|data-[a-z-]+)"
    r"(?:[~|^$*]?=(?:\\?[\"'])?[\w-]+(?:\\?[\"'])?)?\][\w#.>:-]*"
    r"|\^.*(?:\(\?[=!:]|\[[^\]]+\]|\\[dwsS]|\.[*+{]).*\$", re.IGNORECASE)
_SELECTOR = re.compile(r"(?:css=)?(?:input|form|div|label)?[#.](?P<name>[a-z][\w-]*)(?::[a-z-]+)?")  # #password, input#id_password1
_TEXT_KEY = re.compile(r"[A-Za-z]+(?:[_-][A-Za-z]+)*\d{0,2}(?:\.[A-Za-z]+(?:[_-][A-Za-z]+)*\d{0,2})+")  # validation.password.required
_ICON = re.compile(r"(?:[a-z]+(?:-[a-z]+)*:|(?:mdi|fa[bdlrs]?|bi|ti|ri|ph|pi|icon|lucide|tabler)-)?(?P<name>[a-z]+(?:-[a-z]+)*)")
_ICON_WORDS = frozenset("""lock unlock key eye shield password fingerprint user mail outline outlined fill filled solid regular bold thin
light duotone slash off on open closed check circle square alert alt variant asterisk vpn reset line round rounded sharp""".split())
# What the key of a translated text has, and a password written with dots (prod.db.password) has not.
_TEXT_WORDS = frozenset("""error errors validation validations label labels placeholder placeholders required invalid mismatch message messages
title titles hint hints help helper text texts expired form forms field fields settings auth login signin signup register registration
common page pages tooltip description missing short weak confirm confirmation i18n translation translations profile account users
modal dialog button buttons header headers view views nav menu""".split())
_PUBLIC_ID = re.compile(r"(?:G|GT|GTM|UA|AW|DC)-[A-Z0-9]{4,}(?:-\d+)?")  # Google Analytics, Tag Manager, Ads
_SITE_KEY = re.compile(r"site[_.-]?key$", re.IGNORECASE)  # reCAPTCHA: sent to every browser, unlike its secret key
_CREDENTIAL_WORD = re.compile(r"(?:password|passwd|pass|secret|token|key|[_-])+")  # password, secret-key
_NOT_A_CREDENTIAL = re.compile(
    r"true|false|yes|no|on|off|always|never|auto|automatic|inherit|prompt|ask|read|write|plain|plaintext|todo|tbd"
    r"|fixme|unset|empty|(?:replace|insert|enter|put|set|add|change)[_-].+|.+[_-]here", re.IGNORECASE)
_DURATION = re.compile(r"\d+(?:ms|[smhdw]|secs?|seconds?|mins?|minutes?|hours?|days?|weeks?|months?|years?)", re.IGNORECASE)
# ``reset_password: always``, ``showPassword: hover`` are options about a password. A bare ``pass`` is a result.
_SETTING_KEY = re.compile(
    r"(?:^|[_.-])(?i:show|hide|reset|change|forgot|allow|permit|require|use|enable|disable|validate|verify|check|has|is|with|need"
    r"|missing|invalid)(?:[_.-]|(?=[A-Z]))[\w.-]*$|^pass$")
_EXAMPLE_FILE = re.compile(r"(?:^|[._-])(?:example|sample|template|tmpl|dist)(?:[._-]|$)", re.IGNORECASE)
_SECRET_MANAGER_KIND = re.compile(r"^kind:\s*(?:(?:Cluster)?ExternalSecret|SecretProviderClass)\b", re.MULTILINE)  # names only
_RANDOM_SEGMENT = re.compile(r"(?=[^/]*[a-z])(?=[^/]*[A-Z])(?=[^/]*\d)[A-Za-z0-9+=]{20,}")


def _is_reference(value: str) -> bool:
    """The value points at another place (template, variable, call, secret manager), it is not the secret."""
    if _TEMPLATE.search(value):
        return True
    if not _VARIABLE.fullmatch(value):
        return False
    # The ignore-case match above also accepts ``$ecret2026``: a name with lower case and a digit is a literal.
    return not (_VARIABLE_CASE.fullmatch(value) and re.search(r"\d", value))


def _is_location_or_version(value: str) -> bool:
    if _URL.match(value) or _PACKAGE_SOURCE.match(value) or _FILE_NAME.fullmatch(value) or _DURATION.fullmatch(value):
        return True
    if _PATH.match(value):  # base64 may start with "/" too: a long random segment is not a path
        return not any(_RANDOM_SEGMENT.fullmatch(part) for part in value.split("/"))
    return len(value) <= 80 and bool(_VERSION_HINT.search(value)) and _VERSION_RANGE.fullmatch(value) is not None


def _describes_the_field(value: str) -> bool:
    """A validation rule, a type or a column definition."""
    rules = value.split("|")
    if len(rules) > 1:
        described = sum(_RULE.fullmatch(rule) is not None for rule in rules) * 2 >= len(rules)  # "|" is also legal inside a regex: rule
    else:
        rule = _RULE.fullmatch(value)
        described = _RULE_ALONE.fullmatch(value) is not None or (rule is not None and rule.group("arguments") is not None)
    return described or _COLUMN.fullmatch(value) is not None


def _names_a_part_of_the_page(value: str) -> bool:
    """A selector (``#password``), a pattern, an icon (``mdi-lock``) or the key of a translated text (``errors.password.short``)."""
    if len(value) > 200:
        return False
    words = [word.lower() for word in _WORD.findall(value)]
    if _TEXT_KEY.fullmatch(value) and not _TEXT_WORDS.isdisjoint(words) and all(len(word) < 3 for word in words if word.isdigit()):
        return not any(_is_random_letters(part) for part in value.split("."))
    selector = _SELECTOR.fullmatch(value)
    if selector:
        named = [word.lower() for word in _WORD.findall(selector.group("name"))]
        return all(word in _FIELD_WORDS or (word.isdigit() and len(word) < 3) for word in named)
    icon = _ICON.fullmatch(value)
    if icon and (icon.group("name") != value or "-" in value):
        return all(word in _ICON_WORDS for word in icon.group("name").split("-"))
    return _SELECTOR_OR_PATTERN.fullmatch(value) is not None


def _names_the_field(key: str, value: str) -> bool:
    """True for a value made only of field words and of the words of its own key."""
    text = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).strip("*:?!.… ")
    if not re.fullmatch(r"[A-Za-z0-9_./:-]+", text):
        return False
    segments = [part for part in re.split(r"[_./:-]+", text) if part]
    if len(segments) > 1:
        segments = [part for part in segments if not re.fullmatch(r"v?\d{1,4}", part)]
    words = [word.lower() for part in segments for word in _WORD.findall(part)]
    if words and _ENV_NAME.fullmatch(text) and words[-1] in _FIELD_WORDS:
        return True  # apiKey: "OPENAI_API_KEY" is the name of a variable
    own = {word.lower() for word in _WORD.findall(key)}
    # At least one word of the field: "postgres" for POSTGRES_PASSWORD is the password, not its label.
    return any(word in _FIELD_WORDS for word in words) and all(word in _FIELD_WORDS or word in own for word in words)


_ENDS_IN_SUFFIX = re.compile(_NAME_SUFFIX + "$", re.IGNORECASE)


def _secret_kind(key: str) -> Tuple[str, str]:
    """(type, severity) of a key whose name ends like ``_SECRET_NAME``."""
    key = _ENDS_IN_SUFFIX.sub("", key)
    name = re.sub(r"[_.\-]", "", key).lower()
    if name.endswith("secretaccesskey"):
        return "AWS Secret", "critical"
    if "azure" in name:
        return "Azure Credential", "critical"
    if "google" in name:
        return "GCP Credential", "critical"
    if name.endswith("apikey"):
        return "API Key", "high"
    if name.endswith("token"):
        return "Token", "high"
    if name.endswith(("password", "passwd", "passphrase", "pwd", "pass")):
        return "Password", "high"
    return "Secret", "high"


def _is_env_file(path: Path) -> bool:
    """``.env``, ``.env.local``, ``.flaskenv``, and also ``prod.env`` or ``docker.env.local``."""
    name = path.name.lower()
    if name.startswith(".env") or name.endswith((".env", ".flaskenv")):
        return True
    return ".env." in name and path.suffix.lower() not in CODE_EXTENSIONS | CONFIG_EXTENSIONS


def _is_dockerfile(path: Path) -> bool:
    name = path.name.lower()
    return name.startswith(("dockerfile", "containerfile")) or name.endswith(".dockerfile")


def _is_groovy(path: Path) -> bool:
    return path.suffix.lower() in {".gradle", ".groovy"} or path.name.lower().startswith("jenkinsfile")


# Languages of which only the secrets are read: no rule for dangerous code knows them.
SECRET_ONLY_CODE = {".kt", ".swift", ".dart", ".cs", ".rs"}


def _is_code(path: Path) -> bool:
    """Files whose quoted strings are judged as in a programming language."""
    return path.suffix.lower() in CODE_EXTENSIONS | SECRET_ONLY_CODE | {".astro", ".kts"} or _is_groovy(path)


_TERRAFORM_DEFAULT = re.compile(
    r"\bvariable\s+\"(?P<key>[\w-]*" + _SECRET_NAME + r")\"\s*\{[^{}]{0,1000}?\bdefault\s*=\s*\"(?P<value>[^\"\n]+)\"", re.IGNORECASE)


# A private key in a file of its own: the names of ssh-keygen and their copies (id_rsa_old, id_ed25519.bak), as in
# ``pqc_audit.py``; never id_rsa.pub nor id_rsa.py. A certificate or a public key inside is no finding.
_SSH_KEY_NAME = re.compile(r"id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?(?:[_-][\w-]+|\.(?:old|bak|orig|backup))?")
_KEY_FILE_BYTES = 64 * 1024  # a Keynote presentation ends in .key too, and is large


def _is_key_file(path: Path) -> bool:
    if _is_env_file(path):
        return False  # ``.env.key``
    return path.suffix.lower() in {".pem", ".key"} or _SSH_KEY_NAME.fullmatch(path.name) is not None


def _key_file_source(path: Path) -> str:
    with open(path, "rb") as handle:
        data = handle.read(_KEY_FILE_BYTES)
    return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="ignore")


def _is_secret_file(path: Path) -> bool:
    """Files that only the secret scan reads, on top of code and configuration."""
    return (path.suffix.lower() in _SHELL_SUFFIXES | {".properties", ".tf", ".tfvars", ".cfg", ".cnf"} or path.name == ".npmrc"
            or _is_env_file(path) or _is_dockerfile(path) or _is_code(path) or _is_key_file(path))


def _secret_strength(key: str, value: str, quoted_key: bool, quoted_value: bool, path: Path, locale: bool, weak: bool,
                     default: bool = False) -> str:
    """Decide from the shape of ``value`` whether ``key`` holds a literal secret: "strong", "weak" or "".

    "strong" is a value shaped like a secret. "weak" (only when ``weak`` allows it) is a word in a
    configuration file (``DB_PASSWORD=supersecret``): a credential, or a development default. In code
    a quoted word is "strong": there the assignment itself says what it is; a password of four or five
    characters, and a value that looks like the name of a constant, are "weak". ``default``: the value of a
    missing variable, or a part of a connection string, judged in every language as in configuration.
    """
    value = value[:4096]  # its start tells the shape; the checks below are not made for a line of 1 MB
    key = _ENDS_IN_SUFFIX.sub("", key)
    variable = _VARIABLE_DEFAULT.fullmatch(value)
    if variable:
        value, quoted_value = variable.group(1), False
    kind = _secret_kind(key)[0]
    code = _is_code(path)
    if kind == "GCP Credential" and (_PUBLIC_ID.fullmatch(value) or _SITE_KEY.search(key)):
        return ""
    if (re.search(r"\s", value) or _is_placeholder(value) or _is_reference(value) or _is_location_or_version(value)
            or (_CODE_GLUE.fullmatch(value) and not _looks_random(value)) or _describes_the_field(value) or _TERMINAL_COLOR.search(value) or _HEX_COLOR.fullmatch(value)):
        return ""
    if quoted_value and code and _FORMAT_HOLE.search(value) and not _looks_random(value):
        return ""
    if _names_the_field(key, value):
        # "secret" is a word for the field, and also a password people do use. The value of an environment
        # variable is never a label: POSTGRES_PASSWORD=password is the password.
        environment = _is_env_file(path) or key.isupper()
        if not (kind == "Password" and value.lower() == "secret") and not (environment and _CREDENTIAL_WORD.fullmatch(value)):
            return ""
    if quoted_value and not _is_env_file(path) and (code or not key.isupper()) and _names_a_part_of_the_page(value):
        return ""
    if _REFERENCE_KEY.search(key) and _DNS_NAME.fullmatch(value):
        return ""  # Helm: existingSecret, tlsSecret name a Secret object
    if value.isalpha() and (not value.isascii() or (kind != "Password" and value.istitle())):
        return ""  # a label in some language
    if locale and not value.isascii():
        return ""
    if _is_strong_secret(kind, key, value, quoted_key, quoted_value, path, locale):
        if not (quoted_value and _is_constant_name(kind, value)):
            return "strong"
        return "weak" if weak else ""
    short = kind == "Password" and quoted_value and not quoted_key and len(value) < 6  # DB_PASSWORD = "admin"
    if weak and (default or not code or short) and _is_weak_secret(kind, key, value, path):
        return "weak"
    return ""


def _looks_random(value: str) -> bool:
    """A generated password or key (``9k)%s^q@!...``): what looks like code or a format mark in it is chance."""
    return (len(value) >= 12 and re.search(r"[A-Za-z]", value) is not None and re.search(r"\d", value) is not None
            and len(set("@#^*!$%&").intersection(value)) >= 3 and not set("@#^").isdisjoint(value))


def _is_constant_name(kind: str, value: str) -> bool:
    """``"myapp_access_token"``, ``"ResetPasswordScreen"``: the name of a key, an error or a screen, not its secret."""
    if not _CONSTANT_NAME.fullmatch(value):
        return False
    words = {word.lower() for word in _WORD.findall(value)}
    if kind == "Token":
        return "token" in words and "secret" not in words
    return kind == "Password" and "password" in words and not words.isdisjoint(_NAME_ROLE_WORDS)


def _is_random_letters(value: str) -> bool:
    """kJhGfDsAqWeRtYuI: letters in random case are no words."""
    return value.isalpha() and len(value) >= 16 and len(_WORD.findall(value)) * 2.5 > len(value)


def _is_strong_secret(kind: str, key: str, value: str, quoted_key: bool, quoted_value: bool, path: Path, locale: bool) -> bool:
    if len(value) < (6 if kind == "Password" else 10 if kind in {"API Key", "Token"} and quoted_value else 8):
        return False
    code = _is_code(path)
    letter = re.search(r"[^\W\d_]", value)
    digit = re.search(r"\d", value) is not None or _is_random_letters(value)
    symbol = re.search(r"[^\w\s./:\\-]", value)
    if quoted_value and not quoted_key and not locale and (code or digit or symbol):
        named_secret = "secret" in key.lower() and code  # not every ``..._KEY``
        if kind not in {"Secret", "Password"} or named_secret or key.lower().endswith("password"):
            return True
    if kind == "Password":
        if value.isdigit() or (letter and digit) or (letter and symbol and not locale):
            return True
        return code and quoted_value and not locale and value.isalpha() and value.islower() and len(value) >= 8
    if not (letter and digit):
        return False
    # In Kubernetes and Helm files a name such as ``secret`` often holds the name of a Secret object. An
    # UPPER_CASE key is an environment variable and holds the value itself.
    names_resource = path.suffix.lower() in _RESOURCE_SUFFIXES and not key.isupper()
    return not (names_resource and _RESOURCE_NAME.fullmatch(value))


def _is_weak_secret(kind: str, key: str, value: str, path: Path) -> bool:
    """A word, or words and digits, as the credential of a configuration file."""
    suffix = path.suffix.lower()
    if kind == "Password" and value.isdigit() and len(value) in (4, 5):
        return not _SETTING_KEY.search(key[-80:]) and not key.lower().endswith("pass")  # "pass" also counts results
    if not re.search(r"[A-Za-z]", value) or not _WEAK_VALUE.fullmatch(value):
        return False
    # JSON holds more plain data than settings; "pass" also counts results there.
    shortest = 4 if kind == "Password" and not (suffix == ".json" and key.lower().endswith("pass")) else 6
    if len(value) < shortest + 2 * (suffix == ".json" and kind != "Password"):
        return False
    if _NOT_A_CREDENTIAL.fullmatch(value) or _SETTING_KEY.search(key[-80:]) or _REFERENCE_KEY.search(key):
        return False
    # In Kubernetes and Helm files a bare ``secret`` holds the name of a Secret object.
    return not (suffix in _RESOURCE_SUFFIXES and re.search(r"(?:^|\.)secret$", key))


_ODD_CASE = {0x130: "i", 0x131: "i", 0x17F: "s", 0x212A: "k"}  # letters that IGNORECASE takes for these ASCII ones
_ODD_LETTER = re.compile("[\u0130\u0131\u017f\u212a]")
# How a match of ``_QUOTED_SECRET``, ``_ENV_FALLBACK`` and ``_CONNECTION_PASSWORD`` starts.
_SECRET_NAME_START = re.compile(r"azure|google|api|token|pass|pwd|secret|access|private|encryption|signing|master")
_ENV_READ_START = re.compile(r"process|import\.meta|bun|get_?env|_?env|_server|getordefault|config|setdefault")
_PASSWORD_START = re.compile(r"password|pwd")


def _lowered(text: str) -> str:
    """``text`` in lower case, every character at its place."""
    return (text.translate(_ODD_CASE) if _ODD_LETTER.search(text) else text).lower()


def _matches(pattern: "re.Pattern[str]", start: "re.Pattern[str]", text: str, lowered: str) -> Iterator["re.Match[str]"]:
    """``pattern.finditer(text)``, tried only where ``start`` finds how a match begins in ``lowered``.

    A pattern that ignores case and begins with alternatives is tried by ``re`` at every character: most of
    the time of the scan.
    """
    candidate = start.search(lowered)
    while candidate:
        match = pattern.match(text, candidate.start())
        if match:
            yield match
        candidate = start.search(lowered, match.end() if match else candidate.start() + 1)


def _named_secrets(content: str, path: Path, rel: str) -> List[Tuple[int, int, str, bool]]:
    """(start, end, key, weak) of every literal secret recognised by the name of its key."""
    if path.name in _LOCK_FILE_NAMES:
        return []
    if path.suffix.lower() not in _YAML_SUFFIXES or not _YAML_DOCUMENT.search(content):
        return _named_secrets_of(content, path, rel)
    # What the ``kind`` of a Kubernetes object says is true of its own document only.
    found: List[Tuple[int, int, str, bool]] = []
    start = 0
    for end in [separator.start() for separator in _YAML_DOCUMENT.finditer(content)] + [len(content)]:
        found += [(start + first, start + last, key, weak) for first, last, key, weak in _named_secrets_of(content[start:end], path, rel)]
        start = end
    return found


def _named_secrets_of(content: str, path: Path, rel: str) -> List[Tuple[int, int, str, bool]]:
    """``_named_secrets`` of a whole file, or of one document of a YAML file."""
    suffix = path.suffix.lower()
    code = _is_code(path)
    lowered = _lowered(content)
    if suffix in _YAML_SUFFIXES and re.search(r"^kind:\s*SealedSecret\b", content, re.MULTILINE):
        return []  # encrypted values, made to be committed
    locale = (_LOCALE_CODE_PATH if code else _LOCALE_PATH).search(rel) is not None
    shell = suffix in _SHELL_SUFFIXES or _is_dockerfile(path)
    weak = not locale and not _EXAMPLE_FILE.search(path.name) and not _SECRET_MANAGER_KIND.search(content)
    found: List[Tuple[int, int, str, bool]] = []

    def judge(start: int, end: int, key: str, value: str, default: bool = False, words: bool = True) -> None:
        """A value without quotes, or one that is no plain ``name = "value"``."""
        strength = _secret_strength(key, value, False, False, path, locale, weak and words, default)
        if strength:
            found.append((start, end, key, strength == "weak"))

    for match in _matches(_QUOTED_SECRET, _SECRET_NAME_START, content, lowered):
        quoted = match.group("q")
        if (quoted == "`" and suffix not in _JS_SUFFIXES | {".go", ".astro"}) or (shell and quoted == '"' and _SHELL_VARIABLE.search(match.group("value"))):
            continue  # a command, or a text with a variable in it
        start = match.start()
        floor = max(0, start - 80)
        while start > floor and (content[start - 1].isalnum() or content[start - 1] in "_$.-"):
            start -= 1
        quote = match.group("kq")
        before = content[max(0, start - 40):start]
        if quote:
            if not before.endswith(quote) or before[:-1].rstrip().endswith("?"):
                continue  # the end of a phrase ("Invalid token": "..."), or a ternary
        elif suffix == ".vue" and before.endswith((":", "@")):
            continue  # :password="form.password" binds an expression
        if match.group("sep") == "," and not re.search(r"\bdefine\s*\(\s*[\"']$", before):
            continue
        key = re.split(r"[\"'\]\s=:,]", content[start:match.start("value")], maxsplit=1)[0]
        strength = _secret_strength(key, match.group("value"), bool(quote), True, path, locale, weak)
        if strength:
            found.append((start, match.end(), key, strength == "weak"))
    if _is_groovy(path):
        for match in _GROOVY_SECRET.finditer(content):
            strength = _secret_strength(match.group("key"), match.group("value"), False, True, path, locale, weak)
            if strength:
                found.append((match.start(), match.end(), match.group("key"), strength == "weak"))
    if suffix in _UNQUOTED_SUFFIXES or _is_env_file(path):
        for match in _UNQUOTED_SECRET.finditer(content):
            value = _TRAILING_COMMENT.sub("", match.group("value")).rstrip()
            if match.group(0).lstrip("\ufeff \t").startswith("-"):
                value = value.rstrip("\"'")  # - "NAME=value"
            if suffix in _YAML_SUFFIXES:
                value = _YAML_NODE_PREFIX.sub("", value, count=1)
                if value[:1] in tuple("&*!|>@`{[\"'"):
                    continue  # an alias, a tag (!Ref, !vault), a block, a flow collection, or a string (read above)
            judge(match.start("key"), match.end(), match.group("key"), value)
    if suffix in _YAML_SUFFIXES:
        for match in _YAML_NEXT_LINE.finditer(content):
            following = _NEXT_INDENT.match(content, match.end())
            inner, outer = len(match.group("inner")), len(match.group("indent"))
            if inner <= outer or (following and len(following.group("indent")) > outer):
                continue  # another key, or a value of several lines
            if match.group("block") or not _YAML_NOT_A_SCALAR.match(match.group("value")):
                value = match.group("value") if match.group("block") else _TRAILING_COMMENT.sub("", match.group("value"))
                judge(match.start("key"), match.end(), match.group("key"), value.rstrip())
        for flow in _YAML_FLOW.finditer(content):
            for match in _FLOW_SECRET.finditer(flow.group(0)):
                judge(flow.start() + match.start("key"), flow.start() + match.end(), match.group("key"), match.group("value").rstrip())
    if suffix in _PAIR_SUFFIXES:
        for pattern in _NAME_VALUE:
            for match in pattern.finditer(content):
                key, value = match.group("key"), match.group("quoted") or _TRAILING_COMMENT.sub("", match.group("plain")).rstrip()
                # Lists of names and values also hold plain data: a word counts for a variable or a password.
                judge(match.start(), match.end(), key, value, words=key.isupper() or _secret_kind(key)[0] == "Password")
    if suffix == ".tf":
        for match in _TERRAFORM_DEFAULT.finditer(content):
            judge(match.start("value"), match.end(), match.group("key"), match.group("value"))
    if suffix in _SHELL_SUFFIXES:
        for match in _SHELL_SECRET.finditer(content):
            if not _SHELL_VARIABLE.search(match.group("value")):
                judge(match.start("key"), match.end(), match.group("key"), match.group("value"))
    elif shell:
        for line in _DOCKER_VARIABLES.finditer(content):
            old_form = _DOCKER_OLD_FORM.fullmatch(content, line.start("body"), line.end("body"))
            for match in [old_form] if old_form else _DOCKER_SECRET.finditer(content, line.start("body"), line.end("body")):
                if not _SHELL_VARIABLE.search(match.group("value")):
                    judge(match.start("key"), match.end(), match.group("key"), match.group("value").strip().strip("\"'"))
    elif path.name == ".npmrc":
        for match in _NPMRC_SECRET.finditer(content):
            judge(match.start("key"), match.end(), match.group("key"), match.group("value"))
    for match in _matches(_ENV_FALLBACK, _ENV_READ_START, content, lowered):
        if match.group("q") == "`" and suffix not in _JS_SUFFIXES:
            continue
        names = [a or b for a, b in _ENV_READ_NAME.findall(content[match.start():match.start("value")])]
        name = names[0] if names else ""
        if not _ENDS_AS_SECRET.fullmatch(name):
            assigned = _ASSIGNED_BEFORE.search(content, max(0, match.start() - 120), match.start())
            name = assigned.group("key") if assigned and assigned.group("sep") != "," else ""
        if name:
            judge(match.start(), match.end(), name, match.group("value"), default=True)
    if not code or suffix == ".java":
        for match in _DEFAULT_INSIDE.finditer(content):
            judge(match.start(), match.end(), match.group("key"), match.group("value"), default=True)
    for words, pattern in _IN_CONNECTION_STRING + (() if code else _IN_FIELD_LIST):
        for match in pattern.finditer(content) if any(word in lowered for word in words) else ():
            judge(match.start("value"), match.end(), match.groupdict().get("key") or "password", match.group("value"), default=True)
    if code:
        for start, end, key, value in _literal_connection_passwords(content, lowered):
            judge(start, end, key, value, default=True)
    return found


def _literal_connection_passwords(content: str, lowered: str) -> List[Tuple[int, int, str, str]]:
    """(start, end, key, value) of each ``Password=v`` inside a string literal that is a list of ``field=value``.

    The first field may have any name (``Driver=``, ``Provider=``, ``DSN=``, ``sslmode=``): what tells a
    connection string from ``connect("abc", password=pw)`` is that the string itself starts with a field.
    """
    found: List[Tuple[int, int, str, str]] = []
    for match in _matches(_CONNECTION_PASSWORD, _PASSWORD_START, content, lowered):
        start, value = match.start(), match.group("value")
        floor = max(0, start - _CONNECTION_LEAD)
        floor = max(floor, content.rfind("\n", floor, start) + 1)
        opening = max(content.rfind(quote, floor, start) for quote in "\"'`")
        while opening > floor and content[opening - 1] == "\\":
            opening = max(content.rfind(quote, floor, opening) for quote in "\"'`")
        if opening == -1:
            continue
        lead = content[opening + 1:start]
        # "Driver=x;Server=" + host + ";Uid=sa;Pwd=v": a later piece of the string starts with the separator.
        if lead.startswith(";") and content[max(0, opening - 20):opening].rstrip()[-1:] in ("+", "."):
            pass
        elif lead.strip():
            if lead[-1] not in "; \t" or not _FIRST_FIELD.match(lead):
                continue
        elif not _FIELD_AFTER.match(content, match.end()):
            continue
        if value.startswith("{") and value.endswith("}") and not re.fullmatch(r"\{[\w.]*\}", value):
            value = value[1:-1]  # ODBC quotes a value with braces: PWD={a;b}
        if not _OPEN_HOLE.match(value):
            found.append((match.start("value"), match.end(), match.group("key"), value))
    return found


def _inner_html_severity(code: str, source: str, end: int) -> str:
    """"" for a sanitizer call, a constant string, or JSON with its "<" escaped (the JSON-LD of the Next.js guide).

    ``JSON.stringify(data)`` alone is "medium": "</script>" inside the data closes the script.
    """
    head = _INNER_HTML_VALUE.match(code, end)
    if head is None:
        return "high"
    value = _INNER_HTML_VALUE.match(source, end)
    constant = value and re.compile(r"\s*" + _JS_CONSTANT + r"\s*,?\s*\}").match(source, value.end())
    if constant and not _SANITIZER_CALL.search(constant.group()):  # a quoted call is a forgotten one
        return ""
    call = re.compile(r"JSON\s*\.\s*stringify\s*(?=\()").match(code, head.end())
    if call:
        close = _closing_parenthesis(code, call.end())
        if _LESS_THAN_ESCAPED.match(source, close):
            return ""
        if _AFTER_SANITIZER_CALL.match(code, close):
            return "medium"
    return "" if _sanitized_inner_html(code, end) else "high"


def _sanitized_inner_html(code: str, end: int) -> bool:
    """True when the ``dangerouslySetInnerHTML`` whose name ends at ``end`` receives one sanitizer call.

    ``code`` is the source without comments and strings, so a parenthesis inside a string never
    unbalances the call.
    """
    head = _INNER_HTML_VALUE.match(code, end)
    call = _SANITIZER_CALL.match(code, head.end()) if head else None
    if call is None:
        return False
    depth, index, stop = 1, call.end(), min(len(code), call.end() + 5000)
    while index < stop and depth:
        depth += (code[index] == "(") - (code[index] == ")")
        index += 1
    return depth == 0 and _AFTER_SANITIZER_CALL.match(code, index) is not None


def _sanitized_directive(source: str, end: int) -> bool:
    """The same for ``v-html="..."`` and ``{@html ...}``; ``end`` is the index after ``v-html=`` or ``{@html``."""
    opening = re.compile(r"\s*([\"']?)\s*").match(source, end)
    call = _SANITIZER_CALL.match(source, opening.end()) if opening else None
    if opening is None or call is None:
        return False
    close = _closing_parenthesis(source, call.end() - 1)
    return re.compile(r"\s*" + (opening.group(1) or r"\}")).match(source, close) is not None


# PHP, Blade, Twig, ERB and Jinja write into a script of the page: that text is no constant.
_FILLED_BY_THE_SERVER = re.compile(r"<[?%]|\{\{|\{!!|\{%|@(?:json|js|lang)\b|#\{")


def _safe_html_value(code: str, source: str, start: int) -> bool:
    """True when the value at ``start`` is a constant text or one sanitizer call, and nothing is added to it."""
    constant = re.compile(r"\s*" + _JS_CONSTANT).match(source, start)
    if constant:
        return not _FILLED_BY_THE_SERVER.search(constant.group()) and not _SANITIZER_CALL.search(constant.group()) and _AFTER_HTML_VALUE.match(source, constant.end()) is not None
    call = _SANITIZER_CALL.match(code, re.compile(r"\s*").match(code, start).end())  # type: ignore[union-attr]
    return call is not None and _AFTER_HTML_VALUE.match(code, _closing_parenthesis(code, call.end() - 1)) is not None


def _raw_inner_html_lines(code: str, source: str) -> Dict[int, str]:
    """Line (1-based) -> severity of every ``dangerouslySetInnerHTML`` whose value is not known to be safe."""
    lines: Dict[int, str] = {}
    for match in _INNER_HTML_NAME.finditer(code):
        severity = _inner_html_severity(code, source, match.end())
        line = code.count("\n", 0, match.start()) + 1
        if severity and lines.get(line) != "high":
            lines[line] = severity
    return lines


SEVERITY_RANK = {"none": 99, "low": 1, "medium": 2, "high": 3, "critical": 4}
# Directory exclusion is the shared policy of audit_common.PathFilter
# (defaults + .gitignore + .redevkit/audit-ignore + --exclude).
CODE_EXTENSIONS = {
    ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".mts", ".cts", ".vue", ".svelte", ".py", ".go", ".java", ".rb", ".php",
}
CONFIG_EXTENSIONS = {".json", ".yaml", ".yml", ".toml", ".env", ".ini", ".conf"}
PLACEHOLDER_MARKERS = (
    "YOUR_", "EXAMPLE", "CHANGEME", "CHANGE_ME", "REPLACE_ME", "PLACEHOLDER",
    "DUMMY", "SAMPLE", "FAKE_", "TEST_TOKEN", "TEST_KEY", "YOUR-", "CHANGE-ME", "REPLACE-ME",
    "EBY8VDM02XNOCQFL", "USEDEVELOPMENTSTORAGE",  # the Azure storage emulator: its public key, its connection string
)
_YOUR_VALUE = re.compile(r"your(?=[A-Z])|your(?:strong|secret|password|token|api)")  # yourStrong(!)Password, yourpassword
# On the line of the finding: ``redevkit: allow-secret``, or ``nosec`` that opens a comment of any language.
ALLOW_MARKER = re.compile(r"redevkit: allow-secret|(?:#|//|/\*|<!--|;|--)\s*nosec\b", re.IGNORECASE)
# For a dangerous pattern or SQL that a person reviewed, on the line of the finding and in a comment. The reason is
# required, and the finding stays in the report as "low".
ALLOW_PATTERN = re.compile(r"redevkit: allow-pattern\s*\(\s*([^()\n]*[^\W\d_]{3}[^()\n]*)\)", re.IGNORECASE)
SELF_PATH = Path(__file__).resolve()


def _new_result(tool: str, status: str) -> Dict[str, Any]:
    return {"tool": tool, "findings": [], "status": status, "scanned_files": 0, "skipped": []}


def _filter_for(project: Path, path_filter: Optional[PathFilter]) -> PathFilter:
    return path_filter if path_filter is not None else PathFilter(project)


def _iter_files(project: Path, extensions: set, path_filter: Optional[PathFilter] = None,
                also: Optional[Callable[[Path], bool]] = None):
    for path in _filter_for(project, path_filter).walk(project):
        if path.name == SELF_PATH.name and path.resolve() == SELF_PATH:
            continue
        if path.suffix.lower() in extensions or path.name.startswith(".env") or (also is not None and also(path)):
            yield path


_ACTIVE_SOURCE_CACHE: contextvars.ContextVar[Optional[Tuple[Dict[Path, str], List[int]]]] = contextvars.ContextVar(
    "_ACTIVE_SOURCE_CACHE", default=None
)
_MAX_SOURCE_CACHE_BYTES = 64 * 1024 * 1024


@functools.lru_cache(maxsize=512)
def _compile_cached(pattern: str, flags: int = 0) -> "re.Pattern[str]":
    return re.compile(pattern, flags)


def _line_starts(text: str) -> List[int]:
    starts = [0]
    pos = text.find("\n")
    while pos != -1:
        starts.append(pos + 1)
        pos = text.find("\n", pos + 1)
    return starts


def _read_source(path: Path) -> str:
    """The text of a file: UTF-8, or UTF-16 when its byte order mark says so (what ``>`` writes in Windows PowerShell 5.1)."""
    state = _ACTIVE_SOURCE_CACHE.get()
    if state is not None and path in state[0]:
        return state[0][path]
    # Keep compatibility with tests that monkeypatch Path.read_text directly.
    if getattr(Path.read_text, "__qualname__", "") != "Path.read_text":
        text = path.read_text(text_encoding(path), errors="ignore")
        byte_len = len(text.encode("utf-8", "replace"))
    else:
        data = path.read_bytes()
        encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
        text = data.decode(encoding, errors="ignore")
        byte_len = len(data)
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if state is not None and state[1][0] + byte_len <= _MAX_SOURCE_CACHE_BYTES:
        state[0][path] = text
        state[1][0] += byte_len
    return text


def _relative(path: Path, project: Path) -> str:
    try:
        return path.relative_to(project).as_posix()
    except ValueError:
        return path.as_posix()


def _is_placeholder(value: str) -> bool:
    upper = value.upper()
    return (any(marker in upper for marker in PLACEHOLDER_MARKERS) or _REPEATED.fullmatch(value) is not None
            or _YOUR_VALUE.match(value) is not None)


def _is_unset_password(value: str) -> bool:
    """The password part of a database URL is a template, a placeholder or an upper-case label."""
    return _is_reference(value) or _is_placeholder(value) or (value.isupper() and _names_the_field("", value))


def _redact(value: str) -> str:
    value = value.strip().replace("\n", " ")
    if len(value) <= 12:
        return "<redacted>"
    return f"{value[:4]}…{value[-4:]}"


def _blank(chunk: str) -> str:
    return re.sub(r"[^\r\n]", " ", chunk)


_PY_STRING_TYPES = {tokenize.STRING}
for _name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END", "TSTRING_START", "TSTRING_MIDDLE", "TSTRING_END"):
    if hasattr(tokenize, _name):
        _PY_STRING_TYPES.add(getattr(tokenize, _name))


def _python_views(text: str) -> Tuple[str, str]:
    """Return (code without comments, code without comments and strings)."""
    split = io.StringIO(text).readlines()  # "\n" only, as tokenize reads it (splitlines also breaks at \u2028)
    no_comments = [list(line) for line in split]
    no_strings = [list(line) for line in split]

    def blank(target: List[List[str]], start: Tuple[int, int], end: Tuple[int, int]) -> None:
        (srow, scol), (erow, ecol) = start, end
        for row in range(srow, erow + 1):
            if not (1 <= row <= len(target)):
                continue
            line = target[row - 1]
            begin = scol if row == srow else 0
            finish = ecol if row == erow else len(line)
            for col in range(begin, min(finish, len(line))):
                if line[col] not in "\r\n":
                    line[col] = " "

    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                blank(no_comments, tok.start, tok.end)
                blank(no_strings, tok.start, tok.end)
            elif tok.type in _PY_STRING_TYPES:
                blank(no_strings, tok.start, tok.end)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return "".join("".join(line) for line in no_comments), "".join("".join(line) for line in no_strings)


_JS_SUFFIXES = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte"}
# A "/" opens a regular expression literal after one of these, or after one of these words; after a
# value it divides. "<", ">" (except "=>"), ")" and "}" are left out: ``</b>``, ``/>`` and divisions (_opens_regex has their exceptions).
_REGEX_AFTER = frozenset("(,=:[!&|?{;+-*%~^")
_REGEX_AFTER_WORD = re.compile(r"(?:^|[^\w$.])(?:return|typeof|case|void|delete|throw|in|of|new|do|else|yield|await)$")
_REGEX_LITERAL = re.compile(r"/(?:\\[^\n]|\[(?:\\[^\n]|[^\]\\\n]){0,500}\]|[^/\\\[\n]){1,2000}/[A-Za-z]*")
# JavaScript: a quote right after a letter opens a string only after one of these words (``return'x'``).
_WORD_BEFORE_QUOTE = re.compile(r"(?<![\w$.])(?:return|typeof|case|void|delete|throw|in|of|else|yield|await|from|import|as|default)$")
_URL_BEFORE = re.compile(r"(?<![A-Za-z])(?!default:)[A-Za-z]{2,10}:$")
_PHP_OPEN = re.compile(r"<\?(?:php\b|=)", re.IGNORECASE)
_PHP_HEREDOC = re.compile(r"<<<[ \t]*(?P<q>[\"']?)(?P<id>[A-Za-z_]\w*)(?P=q)[^\n]*(?=\n)")
_RUBY_HEREDOC = re.compile(r"<<[~-]?(?P<q>[\"'`]?)(?P<id>[A-Z_]\w*)(?P=q)[^\n]*(?=\n)")


def _heredoc_end(text: str, opening: Optional["re.Match[str]"], unterminated: set) -> int:
    """Index after the heredoc that ``opening`` starts, or -1. ``unterminated``: names with no end ahead."""
    if opening is None or opening.group("id") in unterminated:
        return -1
    close = re.compile(r"\n[ \t]*" + opening.group("id") + r"\b").search(text, opening.end())
    if close is None:
        unterminated.add(opening.group("id"))
        return -1
    return close.end()


_METHOD_AFTER_REGEX = re.compile(_REGEX_LITERAL.pattern + r"\.[A-Za-z]")
_CONDITION = re.compile(r"(?<![\w$.])(?:if|while|for(?:\s+await)?)\s*$")


def _closes_condition(written: List[str]) -> bool:
    """True when the ")" that ends the pieces in ``written`` closes the one of an ``if``, a ``while`` or a ``for``."""
    text, depth = "".join(written[-400:]).rstrip(), 0
    for index in range(len(text) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(text[index], 0)
        if depth == 0:
            return _CONDITION.search(text, max(0, index - 20), index) is not None
    return False


def _opens_regex(written: List[str], after: bool = False) -> bool:
    """True when a "/" that follows the pieces in ``written`` starts a regular expression literal.

    ``after``: a method is called on what the "/" would open (``/x/.test(s)``). A statement that starts with a
    regular expression does that, so after a "}" (on the line before) or a condition the rest is a division or a text.
    """
    before = gap = ""
    for piece in reversed(written):
        if before:
            before = piece + before
        else:
            before = piece.rstrip()
            gap = piece[len(before):] + gap
        if len(before) >= 16:
            break
    if not before:
        return True
    if before.endswith(("++", "--")):
        return False  # i++ / 2
    if before[-1] == "!":
        return not re.search(r"[\w)\]]!$", before)  # TypeScript: total! / 2
    if before[-1] == "}":
        return after and "\n" in gap
    if before[-1] == ")":
        return after and _closes_condition(written)
    return before[-1] in _REGEX_AFTER or before.endswith("=>") or _REGEX_AFTER_WORD.search(before) is not None


# ``<p>Use the ` key</p>``: a text right after the tag that opens it, and no other backtick before the same tag closes.
# It is searched in the source without strings and comments: ``'<li>Total: ' + `${n}</li>` `` holds no tag.
_JSX_TEXT_BEFORE = re.compile(
    r"<(?P<tag>[A-Za-z][\w.:-]{0,60})(?:\s+[\w:-]{1,60}(?:=(?:\s+|\{[^{}]{0,200}\}))?){0,20}\s*>(?=[^<>]*\w)[^<>{}`;=()+]*$")


def _in_jsx_text(text: str, index: int, quote: str, written: List[str]) -> bool:
    """True when the quote at ``index`` is a character of the text between two tags: ``Don't``, ``the 90's``, ``6" pipe``.

    ``written``: the pieces of the source before it, without strings and comments.
    """
    before = text[index - 1:index] if index else ""
    if quote == "`":
        if text.find("<", max(0, index - 300), index) == -1:
            return False
        opening = _JSX_TEXT_BEFORE.search("".join(written[-300:])[-300:])
        return opening is not None and re.compile(r"[^`]{0,300}?</" + re.escape(opening.group("tag")) + r"\s*>").match(text, index + 1) is not None
    if before.isdigit():
        return True
    return quote == "'" and before.isalpha() and not _WORD_BEFORE_QUOTE.search(text, max(0, index - 12), index)


def _generic_views(text: str, suffix: str = "", literals: Optional[List[Tuple[int, int, bool]]] = None) -> Tuple[str, str]:
    """C-family sources: return (without comments, without comments and strings).

    ``suffix`` selects what differs between the languages: ``#`` comments (PHP except the attributes
    ``#[...]``, Ruby), regular expression literals (JavaScript, TypeScript), heredocs and strings over
    several lines (PHP, Ruby), raw strings without escapes (Go), and the text between JSX tags: the
    apostrophe of ``Don't`` opens no string and the "//" of ``http://x`` no comment. ``literals``, when given, receives
    (start, end, interpolates) for every string literal.
    """
    php, ruby, script = suffix == ".php", suffix == ".rb", suffix in _JS_SUFFIXES
    in_code = not php or _PHP_OPEN.search(text) is None  # False in the markup around the PHP blocks
    heredoc = _PHP_HEREDOC if php else _RUBY_HEREDOC if ruby else None
    unterminated: set = set()
    no_comments: List[str] = []
    no_strings: List[str] = []
    i, n = 0, len(text)
    while i < n:
        two = text[i:i + 2]
        char = text[i]
        if php and two == "<?" and not in_code and _PHP_OPEN.match(text, i):
            in_code = True
        elif php and two == "?>":
            in_code = False
        if (two == "//" and not ruby and not (script and _URL_BEFORE.search(text, max(0, i - 12), i) and text[i + 2:i + 3].strip())) or ((php or ruby) and in_code and char == "#" and two != "#["):
            end = text.find("\n", i)
            end = n if end == -1 else end
            tag = text.find("?>" if in_code else "<?", i, end) if php else -1
            if tag != -1:
                end = tag  # "?>" ends a PHP comment, and "<?" ends what looks like one in the markup
            chunk = _blank(text[i:end])
            no_comments.append(chunk)
            no_strings.append(chunk)
            i = end
        elif two == "/*" and not ruby:
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            chunk = _blank(text[i:end])
            no_comments.append(chunk)
            no_strings.append(chunk)
            i = end
        elif char == "/" and script:
            regex_match = _REGEX_LITERAL.match(text, i)
            if regex_match and _opens_regex(no_comments, _METHOD_AFTER_REGEX.match(text, i) is not None):
                end = regex_match.end()
                no_comments.append(text[i:end])
                no_strings.append(_blank(text[i:end]))
                i = end
            else:
                no_comments.append(char)
                no_strings.append(char)
                i += 1
        elif two == "<<" and heredoc and in_code:
            opening = heredoc.match(text, i)
            end = _heredoc_end(text, opening, unterminated) if opening else -1
            if end != -1:
                if literals is not None and opening:
                    literals.append((i, end, opening.group("q") != "'"))
                no_comments.append(text[i:end])
                no_strings.append(_blank(text[i:end]))
                i = end
            else:
                no_comments.append(char)
                no_strings.append(char)
                i += 1
        elif char in "\"'`" and not (script and _in_jsx_text(text, i, char, no_strings)):
            escapes = char != "`" or suffix != ".go"
            several_lines = char == "`" or (php and in_code)
            end = i + 1
            if suffix == ".java" and text.startswith('"""', i):  # text block
                close = text.find('"""', i + 3)
                end = n if close == -1 else close + 2
            while end < n:
                if text[end] == "\\" and escapes:
                    end += 2
                    continue
                if text[end] == char:
                    end += 1
                    break
                if text[end] == "\n" and not several_lines:
                    break
                end += 1
            end = min(end, n)
            chunk = text[i:end]
            if literals is not None and in_code:
                literals.append((i, end, char != "'"))
            if php and not in_code and chunk.rfind("<?") > chunk.rfind("?>"):
                in_code = True  # markup text such as "Don't <?php" hid the opening tag
            no_comments.append(chunk)
            no_strings.append(_blank(chunk))
            i = end
        else:
            no_comments.append(char)
            no_strings.append(char)
            i += 1
    return "".join(no_comments), "".join(no_strings)


_COMPONENT_PART = re.compile(
    r"<!--.*?(?:-->|\Z)|<style\b.*?(?:</style\s*>|\Z)|<script\b[^>]*>(?P<code>.*?)(?=</script\s*>|\Z)",
    re.DOTALL | re.IGNORECASE)
# A quoted attribute value is text, except in a directive, where it is code (``@click="run(x)"``).
# A quote right after a letter or a digit is an apostrophe or a unit of the text (``Don't``, ``6"``).
_MARKUP_STRING = re.compile(
    r"(?P<directive>(?:[@:#]|\bv-|\bon)[\w.:\[\]-]{0,100}\s*=\s*)(?:\"[^\"]*\"|'[^'\n]*')|(?<!\w)(?:\"[^\"]*\"|'[^'\n]*')")


def _component_views(text: str, suffix: str) -> Tuple[str, str]:
    """Vue and Svelte components: the ``<script>`` blocks are JavaScript, the rest is markup."""
    no_comments: List[str] = []
    no_strings: List[str] = []

    def markup(chunk: str) -> None:
        no_comments.append(chunk)
        no_strings.append(_MARKUP_STRING.sub(lambda m: m.group(0) if m.group("directive") else _blank(m.group(0)), chunk))

    position = 0
    for part in _COMPONENT_PART.finditer(text):
        markup(text[position:part.start()])
        position = part.end()
        if part.group("code") is None:
            blank = _blank(part.group(0))
            no_comments.append(blank)
            no_strings.append(blank)
        else:
            markup(text[part.start():part.start("code")])
            source, code = _generic_views(part.group("code"), suffix)
            no_comments.append(source)
            no_strings.append(code)
    markup(text[position:])
    return "".join(no_comments), "".join(no_strings)


def _script_only(text: str) -> str:
    """The ``<script>`` blocks of a component, every character at its place; the rest is blank."""
    pieces, position = [], 0
    for part in _COMPONENT_PART.finditer(text):
        if part.group("code") is not None:
            pieces += [_blank(text[position:part.start("code")]), part.group("code")]
            position = part.end("code")
    return "".join(pieces) + _blank(text[position:])


def code_views(text: str, suffix: str) -> Tuple[str, str]:
    """(source without comments, source without comments and strings), every character at its place."""
    suffix = suffix.lower()
    if suffix == ".py":
        return _python_views(text)
    if suffix in {".vue", ".svelte"}:
        return _component_views(text, suffix)
    return _generic_views(text, suffix)


def _operand_before(text: str, plus: int) -> Optional[int]:
    """Index of the last character of the operand that precedes the ``+`` at ``plus``, or None."""
    index = plus - 1
    floor = max(0, plus - _OPERAND_GAP)
    while index >= floor and text[index].isspace():
        index -= 1
    end = index
    while index >= 0 and (text[index].isalnum() or text[index] in _OPERAND_PUNCTUATION):
        if text[index] in _OPERAND_START:
            return end  # an identifier starts inside the run that ends right before the "+"
        index -= 1
    return None


_EXPRESSION_MARK = re.compile(r"[()\[\]{},;+]")
_CALLED = re.compile(r"(?P<name>\.\s*(?:append|concat|format|formatted|replace)\s*)$|(?P<text>(?<![\w$])(?:s?printf|Sprint\w*|format|join|trim|dedent)\s*)$|(?<![\w$])(?:return|in|and|or|not|yield|await|if|elif|case|throw)\s*$|[\w$\])>]\s*$")
_CHAIN_GOES_ON = re.compile(r"\s*(?:[+)]|\.\s*append\s*\()")
_LIST_JOINED_AFTER = re.compile(r"\s*\.\s*join\s*\(")
# "WHERE id = ", " ORDER BY ": a part of a query, unlike the "%" of a parameter.
_PART_OF_SQL = re.compile(
    r"\b(?:where|and|or|having|on|set)\b[^\n]*(?:[=<>]|\b(?:in|like)\b)|\b(?:order\s+by|group\s+by|limit|offset|values|from|join|into)\b|\w\s*=\s*'?[\"'`]$",
    re.IGNORECASE)
_PYTHON_LITERAL_START = re.compile(r"\"\"\"|'''|\"|'")


def _literal_spans(text: str, suffix: str = "") -> List[Tuple[int, int]]:
    """(start, end) of every string literal of ``text``, its quotes included."""
    spans: List[Tuple[int, int]] = []
    if suffix != ".py":  # this reader knows the regular expressions (/`/g) and the apostrophes of JSX
        literals: List[Tuple[int, int, bool]] = []
        _generic_views(_script_only(text) if suffix in {".vue", ".svelte"} else text, suffix, literals)  # @click="run('...' + id)" is code
        last = never_closed = 0
        for start, end, _interpolates in literals:
            if start < last:
                continue
            last = end
            if text[start] == "`" and suffix != ".go" and never_closed < 20 and text.find("${", start, end) != -1:
                close = _template_end(text, start)  # past the templates nested in it
                never_closed += close == -1
                last = max(end, close)
            spans.append((start, last))
        return spans
    never_close = set()
    opening = _PYTHON_LITERAL_START.search(text)
    while opening:
        start, quote, position = opening.start(), opening.group(0), opening.end()
        if quote not in never_close:
            end = _literal_end(text, start, quote)
            if end == -1:
                never_close.add(quote)
            elif text[end - 1] == quote[-1] and end > position:  # else the line ended first: an apostrophe
                spans.append((start, end))
                position = end
        opening = _PYTHON_LITERAL_START.search(text, position)
    return spans


def _joined_to_sql(text: str, start: int, end: int, spans: List[Tuple[int, int]], keywords: List[int]) -> Optional[List[int]]:
    """Where the line ``start:end`` joins a value to a literal with SQL, by ``+``; None when it cannot be told.

    The value and the literal are operands of one expression: in ``query("... LIKE ?", ["%" + name + "%"])`` the
    ``+`` belongs to another argument, and in ``"SET total = total + price"`` to the SQL itself. One pass over the line.
    """
    first = bisect.bisect_right(spans, (start, len(text))) - 1
    first = first if first >= 0 and spans[first][1] > start else first + 1
    holds = {}  # start of a literal -> its keyword
    for keyword in keywords:
        index = bisect.bisect_right(spans, (keyword, len(text))) - 1
        if index < 0 or spans[index][1] <= keyword:
            if text[keyword - 1:keyword] == ".":
                continue  # QueryTypes.SELECT
            # Not in a string: a heredoc when the line has none, or %q(...) of Ruby.
            return None if re.search(r"[\"'`]|%[qQ]?[(\[{|<]", text[start:end]) else []
        holds.setdefault(spans[index][0], keyword)
    found: List[int] = []
    # What is open: [keyword of its SQL, end of the operand before a "+", has a "+ value", bracket, called by name, a call,
    # for a list what its other items hold (SQL, a "+ value"), whether this item has a part of a query]
    stack: List[List[Any]] = [[None, None, False, "", False, False, None, False, False]]

    def put(frame: List[Any], keyword: Optional[int], plus: bool) -> None:
        if keyword is not None:
            frame[0] = keyword
            if frame[1] is not None:
                found.append(frame[1])
        if plus:
            frame[2] = True
        if frame[0] is not None and frame[2] and frame[1] is None:
            found.append(frame[0])
        if frame[6] is not None and frame[2] and frame[8]:
            found.append(frame[6])  # ["SELECT ...", "WHERE id = " + id], joined here or later

    position = start
    mark = _EXPRESSION_MARK.search(text, position, end)
    while position < end:
        frame = stack[-1]
        if mark is not None and mark.start() < position:
            mark = _EXPRESSION_MARK.search(text, position, end)
        at = mark.start() if mark else end
        if first < len(spans) and spans[first][0] <= at:  # a literal comes first
            begin, position = spans[first]
            first += 1
            if begin in holds and not (text[begin] == "`" and _SQL_TAG.search(text, max(0, begin - 400), begin)):
                put(frame, holds[begin], False)
            elif frame[6] is not None and not frame[8] and _PART_OF_SQL.search(text, begin, min(position, begin + 300)):
                frame[8] = True
                put(frame, None, False)
            continue
        if mark is None:
            break
        position, char = mark.end(), mark.group(0)
        if char == "+":
            if text[position:position + 1] in ("+", "=") or text[at - 1:at] == "+":
                continue
            before = _operand_before(text, at)
            if frame[0] is None and before is not None:
                frame[1] = before
            if before is not None or _PLUS_OPERAND.match(text, at):
                put(frame, None, True)
        elif char in "([{":
            called = _CALLED.search(text, max(0, at - 60), at)
            word = called is not None and re.match(r"[a-z]{2,6}\s*$", called.group(0)) is not None
            stack.append([None, None, False, char, called is not None and called.group("name") is not None, called is not None and not word, None, False, False])
            texts = called is not None and (called.group("text") is not None or (called.group("name") or "").strip(". \t").startswith("format"))
            stack[-1].append(texts)  # what it returns is the text: format("SELECT %s ... = ", names) + id
        elif char in ",;":
            if char == ",":
                frame[6], frame[7] = frame[0] if frame[6] is None else frame[6], frame[7] or frame[2]
            else:
                frame[6], frame[7] = None, False
            frame[:3], frame[8] = [None, None, False], False
        elif len(stack) == 1:  # it was opened on an earlier line
            if char != ")" or not _CHAIN_GOES_ON.match(text, position):
                frame[:3] = [None, None, False]
        else:
            stack.pop()
            outer = stack[-1]
            if char == ")":
                if frame[9] and _CHAIN_GOES_ON.match(text, position):
                    put(outer, frame[0] if frame[6] is None else frame[6], False)
                elif not frame[5] or _CHAIN_GOES_ON.match(text, position) and text[position:].lstrip()[:1] == ".":
                    put(outer, frame[0], frame[2])
                elif frame[4] and outer[0] is not None:
                    put(outer, None, frame[2])
            elif char == "]" and _LIST_JOINED_AFTER.match(text, position):
                keyword = frame[0] if frame[6] is None else frame[6]
                if keyword is not None and (frame[2] or frame[7]):
                    found.append(keyword)
    return found


def _sql_concatenation_lines(text: str, suffix: str = "") -> List[int]:
    """Lines (1-based) where a literal with SQL and a ``+ operand`` / ``operand +`` are one expression.

    Linear in the size of the text: per line that holds a keyword, one search after the first keyword, one pass over
    the ``+`` signs before the last keyword and, when one of them is there, one pass over the line (``_joined_to_sql``).
    """
    line_starts = [0]
    position = text.find("\n")
    while position != -1:
        line_starts.append(position + 1)
        position = text.find("\n", position + 1)

    def line_of(index: int) -> int:
        return bisect.bisect_right(line_starts, index)

    places: Dict[int, List[int]] = {}
    spans: Optional[List[Tuple[int, int]]] = None
    keywords: Dict[int, Tuple[int, int]] = {}  # line -> (end of its first keyword, start of its last keyword)
    for match in _SQL_KEYWORD_RE.finditer(text):
        line = line_of(match.start())
        first_end = keywords[line][0] if line in keywords else match.end()
        keywords[line] = (first_end, match.start())
        places.setdefault(line, []).append(match.start())

    lines: List[int] = []
    for line, (first_end, last_start) in keywords.items():
        line_start = line_starts[line - 1]
        line_end = line_starts[line] - 1 if line < len(line_starts) else len(text)
        # <keyword> ... + operand (the operand may be on the next line)
        after = _PLUS_OPERAND.search(text, first_end, min(len(text), line_end + _OPERAND_GAP))
        candidates = [line] if after and after.start() <= line_end else []
        # operand + ... <keyword> (the operand may be on the previous line)
        plus = text.find("+", line_start, last_start)
        while plus != -1:
            operand_end = _operand_before(text, plus)
            if operand_end is not None:
                candidates.append(line_of(operand_end))
                break
            plus = text.find("+", plus + 1, last_start)
        if candidates:
            spans = _literal_spans(text, suffix) if spans is None else spans
            joined = _joined_to_sql(text, line_start, line_end, spans, places[line])
            lines += candidates if joined is None else [line_of(place) for place in joined]
    return sorted(set(lines))


_LITERAL_START = re.compile(r"\"\"\"|'''|\"|(?<![A-Za-z]{2})'|`")  # not the apostrophe of a text (Don't)
_LITERAL_JOINED = re.compile(r"[fFrRbBuU]{0,2}(?P<q>\"\"\"|'''|[\"'`])")
_SPACE = re.compile(r"\s*")
_REST_OF_TEMPLATE = re.compile(r"[^`\\]*(?:\\[\s\S][^`\\]*)*")
_SQL_VERB = re.compile(r"\b(?:select|insert|update|delete)\b", re.IGNORECASE)
_OPERAND_AFTER = re.compile(r"[A-Za-z_$]")
# q += " WHERE id = " + id: a clause that ends in a comparison and receives a variable.
_SQL_CLAUSE_ADDED = re.compile(
    r"\+=\s*(?P<q>[\"'`])\s*(?:WHERE|AND|OR|HAVING|where)\b(?:(?!(?P=q))[^\n]){0,200}?(?:[=<>]|\b(?:LIKE|like)\b|\b(?:IN|in)\s*\()\s*['%]{0,2}(?P=q)\s*\+\s*[A-Za-z_$]")

# The same with the value inside the string, by language: PHP $q .= " AND id = $id", also joined with "."; Python q += f" AND id = {i}",
# also with % and format(); JavaScript q += ` AND id = ${id}`. ``q = q + "..."`` counts as ``q += "..."``.
_CLAUSE_ADDED = {
    ".php": re.compile(r"(?:\.=|(?<![\w$])(\$\w+)\s*=\s*\1\s*\.)\s*(?=[\"'])"),
    ".py": re.compile(r"(?:\+=|(?<![\w.])([\w.]+)\s*=\s*\1\s*\+)\s*(?:\(\s*)?(?=[fFrRbBuU]{0,2}[\"'])"),
    ".js": re.compile(r"(?:\+=|(?<![\w$.])([\w$.]+)\s*=\s*\1\s*\+)\s*(?=`)"),
}
# Small "and" and "or" are English words: they count when the variable is named like a query.
_CLAUSE_WORD = re.compile(r"[\s(]*(?:(?:WHERE|AND|OR|HAVING|where)|(?P<small>and|or|having))\b")
_QUERY_NAME = re.compile(r"(?:(?:sql|query|where|stmt|consulta)[\w\])\"']*|(?<![A-Za-z0-9])q)\s*$", re.IGNORECASE)
_VALUE_PLACE = re.compile(r"(?i:[=<>]|\b(?:like|between)\b|\bin\s*\((?:[^()]*,)?)\s*\\?[\"']?%?$")  # where the text before a hole ends
_CLAUSE_LENGTH = 2000


_HTML_ATTRIBUTE = re.compile(r"<[a-z]\w*(?:\s+[\w-]+=(?:\\?\"[^\"<>]*\"|'[^'<>]*'))*\s+[\w-]+=\s*\\?[\"']?$", re.IGNORECASE)


def _takes_a_value(before: str, query: bool = True) -> bool:
    """True when what follows the SQL ``before`` is a value: after a comparison, in the list of IN, or between single quotes.

    ``query``: the text is known to be SQL (its variable is named so). Without it, quotes alone say nothing: "AND '$name'".
    """
    if _VALUE_PLACE.search(before[-200:]) and not _HTML_ATTRIBUTE.search(before[-300:]):
        return True
    return query and before.count("'") % 2 == 1


_PHP_TEXT = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'", re.DOTALL)
_PHP_HOLE = re.compile(r"(?<!\\)(?:\{\$[^{}\n]{0,200}\}|\$\{\w+\}|\$[A-Za-z_]\w*(?:->\w+|\[[^\]\n]{0,100}\])?)")
_PY_FIELD = re.compile(r"\{\{|\{(?P<hole>[^{}\n]{0,300})\}")
_JS_FIELD = re.compile(r"\$\{(?P<hole>(?:[^{}`]|\{[^{}`]{0,200}\}|`[^`]{0,200}`){0,300})\}?")
_PY_FORMAT_FIELD = re.compile(r"%(?:\(\w+\))?[sr]|(?<!\{)\{(?:\w*(?:\[\w+\])?)(?:![rsa])?\}")
_PY_FORMATTED = re.compile(r"\s*(?:%\s*(?=[\w(\"'\[{])|\.\s*format\s*\()")


# ``IN (?, ?, ?)`` for a list of bound parameters is written with a hole: {",".join("?" * len(ids))}, ${ids.map(() => "?").join(",")},
# or a variable named after the marks. Each term of the hole must be such a list: ``name + placeholders`` brings a value.
_MARK = r"(?:\(\s*)?(?:\?|%s|\$\$\{[^{}\n]{1,40}\})(?:\s*,\s*(?:\?|%s))*(?:\s*\))?,?\s*"
_MARK_TAIL = r"(?:\s*\.\s*(?:join|slice|substring|trim)\([^()\n]{0,40}\)|\s*\[[^\[\]\n]{0,20}\])*\s*"
_MARK_TERM = re.compile(
    r"\s*[\"'`](?:[?,\s()]|%s)*[\"'`]\s*"  # "?", ", "
    r"|\s*(?:"
    r"[\"'][^\"'\n]{0,5}[\"']\s*\.\s*join\(\s*[\[(]?\s*[\"']" + _MARK + r"[\"']\s*[\])]?\s*(?:\*|for\b)[^\"'\n]{1,200}\)"  # ",".join("?" * n)
    r"|\(?\s*[\"']" + _MARK + r"[\"']\s*\*[^\"'\n]{1,100}"  # ("?," * n)[:-1]
    r"|[^\"'`\n]{1,200}?(?:=>\s*(?:\{\s*return\s+)?|\bfill\(\s*)[\"'`]" + _MARK + r"[\"'`]\s*;?\s*\}?\s*\)"  # ids.map(() => "?")
    r"|[\"'`]" + _MARK + r"[\"'`]\s*\.\s*repeat\([^\"'`\n]{1,100}\)"
    r"|[\w.]+\([^\n]{0,100}?\b(?:nCopies\([^\"\n]{1,80}|Repeat\(\s*)\"" + _MARK + r"\"[^\n]{0,80}\)"  # Java, Go
    r")" + _MARK_TAIL)
_MARK_NAMED = (
    r"\s*(?:[\"'][^\"'\n]{0,5}[\"']\s*\.\s*join\(\s*%s\s*\)|%s(?:\((?:[^()\n]|\([^()\n]{0,80}\)){0,100}\))?)" + _MARK_TAIL.replace("%", "%%"))
_MARK_NAME = re.compile(_MARK_NAMED % ((r"(?:[\w$]+\.){0,5}(?i:\w*(?:placeholder|question_?mark|qmark)\w*|_?ph)",) * 2))
_MARK_WEAK_NAME = re.compile(_MARK_NAMED % ((r"(?i:marks?)",) * 2))  # also the grade of a student: only where the file builds marks
_MARK_BUILT = re.compile(
    r"[\"']" + _MARK + r"[\"']\s*[\])]?\s*(?:\*|for\b)|(?:=>\s*|\bfill\(\s*|\breturn\s+)[\"'`]" + _MARK + r"[\"'`]"
    r"|[\"'`]" + _MARK + r"[\"'`]\s*\.\s*repeat\(|\bnCopies\([^()\n]{0,80}\"\?|\bRepeat\(\s*\"\?")
_Marks = Tuple[bool, frozenset]  # (the file builds a list of marks, the variables that hold nothing else)


def _terms(expression: str, operators: str) -> List[str]:
    """The parts of ``expression`` between ``operators`` (one character each) that stand in no string and no bracket."""
    terms, depth, start, quote = [], 0, 0, ""
    for index, char in enumerate(expression):
        if quote:
            quote = "" if char == quote and expression[index - 1] != "\\" else quote
        elif char in "\"'`":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif depth == 0 and char in operators and expression[index + 1:index + 2] != ">" and expression[index - 1:index] != "=":
            if expression[start:index].strip():
                terms.append(expression[start:index])
            start = index + 1
    return [*terms, expression[start:]]


def _only_marks(expression: str, marks: _Marks) -> bool:
    """True when every term of ``expression`` is a list of parameter marks."""
    if _REQUEST.search(expression):
        return False
    return all(term.strip() in marks[1] or _MARK_TERM.fullmatch(term) or _MARK_NAME.fullmatch(term)
               or (marks[0] and _MARK_WEAK_NAME.fullmatch(term)) for term in _terms(expression.replace("?.", "."), "+|&?:"))


_ASSIGNED_NAME = re.compile(r"(?<![\w$.>-])(\$?[A-Za-z_]\w*)[ \t]*[.+]?=(?![=>~])[ \t]*((?:[^\n;{]|\{[^{}\n]{0,200}\}?){0,300})")
# One mark with a name: ":p" + i, f":p{i}", `@p${i}`, ':p' . $i
_NAMED_MARK = re.compile(
    r"\s*[fF]?[\"'`][:@$]\w*(?:\$?\{[^{}\n]{1,40}\}|\$\w+)?[\"'`](?:\s*[+.]\s*(?:str\(\s*)?\$?\w+(?:\s*\))?(?:\s*\+\s*\d+)?)?\s*")
_PHP_MARK_TERM = re.compile(
    r"\s*(?:[\"'][?,\s()]*[\"']|(?:\w+\(\s*(?:[\"'][^\"'\n]{0,5}[\"']\s*,\s*)?)?(?:str_repeat\(\s*|array_fill\([^\"'\n]{1,100})[\"'][?,\s()]+[\"'][^\"'\n]{0,100}\)"
    r"(?:\s*,\s*(?:[\"'][^\"'\n]{0,5}[\"']|-?\d+)){0,2}\s*\)?"
    r"|(?:implode|join)\(\s*[\"'][^\"'\n]{0,5}[\"']\s*,\s*(?:array_pad\(\s*(?:\[\s*\]|array\(\s*\))\s*,[^\"'\n]{1,100},\s*[\"']\?[\"']\s*\)"
    r"|array_map\(\s*(?:static\s+)?(?:fn|function)\s*\([^()\n]{0,80}\)\s*(?:=>\s*|\{\s*return\s+)[\"']\?[\"']\s*;?\s*\}?\s*,[^()\n]{1,100}(?:\([^()\n]{0,60}\))?\s*\))\s*\))\s*")


_PHP_MARKS_CUT = re.compile(r"(?:r?trim|substr)\(\s*(\$\w+)\s*,[^()\n]{1,40}\)")
_WPDB_MARK = re.compile(r"(?<=[\"', ])%[sdf](?=[\"', ])")
_VALUE_GOES_ON = re.compile(r"\s*[.+](?!\+)")


@functools.lru_cache(maxsize=2)  # asked for by two rules, and only for a file that has a hole to judge
def _marks_of(text: str, suffix: str) -> _Marks:
    """What a file says about parameter marks. A variable counts when every value it receives is a mark, and it is no parameter."""
    built = _MARK_BUILT.search(text) is not None
    php = suffix == ".php"
    names: Dict[str, bool] = {}
    marked: set = set()
    wordpress = php and "$wpdb->prepare" in text  # its marks are %s, %d and %f
    # PSR-12 writes a parameter per line; what "use (...)" brings into a closure is no parameter.
    signature = r"\s*&?\s*\w*\s*\((?:[^(){;]|\([^()]*\)){0,600}?" if php else r"[^\n{;]{0,300}?"
    for assigned in _ASSIGNED_NAME.finditer(text):
        name, value = assigned.group(1), assigned.group(2).rstrip(" \t\r,")
        cut = _PHP_MARKS_CUT.fullmatch(value) if php else None
        if cut and cut.group(1) == name:
            continue  # $marks = rtrim($marks, ',')
        if wordpress:
            value = _WPDB_MARK.sub("?", value)
        if names.get(name, True):
            goes_on = _VALUE_GOES_ON.match(text, assigned.end()) is not None  # $in = "(" and, on the next line, . implode(...)
            names[name] = not goes_on and ( _NAMED_MARK.fullmatch(value) is not None or (
                all(_PHP_MARK_TERM.fullmatch(term) for term in _terms(value, ".")) if php else _only_marks(value, (False, frozenset()))))
            marked.update([name] if "?" in value or "%s" in value or _NAMED_MARK.fullmatch(value) else [])
    # At least one mark: $orderBy = '' is the default of a parameter, or a text that another function fills.
    only = [name for name, marks in names.items() if marks and name in marked][:50]
    for name in list(only):
        used = r"(?<![\w$])" + re.escape(name) + r"(?!\w)"
        if re.search(r"\b(?:function|def|fn)\b" + signature + used + r"|(?:\[|\blist\()[^\]()\n;]{0,200}?" + used + r"[^\]()\n;]{0,200}[\])]\s*(?:=(?![=>])|\)\s*\{)"  # [$in, $params] = ...
                     r"|\bas\s+(?:\$\w+\s*=>\s*)?&?" + used + r"|\bfor\s*\(?\s*(?:const\s+|let\s+|var\s+)?[\w, \[(]{0,80}?" + used
                     + r"[\w, \])]{0,80}\b(?:in|of)\b|" + used + r"(?:[^()\n]{0,200}\))?\s*=>", text):
            only.remove(name)
    return built, frozenset(only)


# What makes one term of a hole safe: a number or text of the code, a constant in capitals, or a call that is the whole term.
_CONSTANT_TERM = re.compile(r"\s*(?:-?\d[\d.]*|\"[^\"\n]*\"|'[^'\n]*'|(?:\w+\.)*[A-Z][A-Z0-9_]+(?:\.value)?)\s*")
_SAFE_CALL = re.compile(
    r"\s*[\w$>:.\\-]*?(?<![\w$])(?!\w*(?:html|ur[il]|regex))(?:quote\w*|\w*escape\w*|esc_\w+|intval|floatval|absint|parseInt|parseFloat|Number|BigInt|int|float|len|count|strlen"
    r"|create\w*Parameter|bind\w*|(?:add|next|new|make)_?(?:bind\w*|(?:named_?|positional_?)?param\w*|placeholder\w*))\s*(?=\()", re.IGNORECASE)
_AFTER_SAFE_CALL = re.compile(r"(?:\s*\.\s*(?:to_?s(?:tring)?|toFixed|trim|strip)\([^()\n]{0,40}\))*\s*", re.IGNORECASE)
_CAST_TERM = re.compile(r"\s*\((?:int|integer|float|bool)\)\s*\$[\w>\[\]'\"-]+\s*")
# Every item is a number or is escaped: ",".join(str(int(i)) for i in ids), ",".join(map(str, map(int, ids))), ids.map(Number).join(",")
_SAFE_ITEMS = re.compile(
    r"\s*[\"'][^\"'\n]{0,5}[\"']\s*\.\s*join\(\s*[\[(]?\s*(?:(?:str|repr)\(\s*)?(?:int|float)\((?:[^()\n]|\([^()\n]{0,80}\)){1,100}\)\s*\)?\s*for\b[^\"'\n]{1,200}\)\s*"
    r"|\s*[\"'][^\"'\n]{0,5}[\"']\s*\.\s*join\(\s*map\(\s*str\s*,\s*map\(\s*(?:int|float)\s*,[^\"'\n]{1,200}\)\s*"
    r"|[^\"'`\n+|?]{1,100}\.\s*map\(\s*(?:Number|parseInt|parseFloat|BigInt|[\w$.]*\.escape)\s*\)\s*\.\s*join\([^()\n]{0,20}\)\s*")
_FORMAT_SPEC = re.compile(r"(?P<value>.*?)(?:![rsa])?(?::(?P<spec>[^:\"'()\[\]{}]*))?", re.DOTALL)
_PARAMETER_NAME = re.compile(r"\s*[\w$.]*param[\w$.]*(?:\((?:[^()\n]|\([^()\n]{0,80}\)){0,100}\))?\s*", re.IGNORECASE)


def _is_accepted_value(argument: str, marks: _Marks, python: bool = False) -> bool:
    """True for the text of a hole that brings parameter marks (``{placeholders}``) or values made safe (``{int(x)}``), and nothing else."""
    if python:
        spec = _FORMAT_SPEC.fullmatch(argument)
        if spec and spec.group("spec") and spec.group("spec")[-1] in "dfeg":
            return True  # {i:d} refuses a string
        argument = spec.group("value") if spec else argument
    if _only_marks(argument, marks):
        return True
    for term in _terms(argument.replace("?.", "."), "+-*/|&?:"):
        if _CONSTANT_TERM.fullmatch(term) or _CAST_TERM.fullmatch(term) or _SAFE_ITEMS.fullmatch(term):
            continue
        if _only_marks(term, marks) or (_PARAMETER_NAME.fullmatch(term) and not _REQUEST.search(term)):
            continue
        call = _SAFE_CALL.match(term)
        if call is None or _AFTER_SAFE_CALL.fullmatch(term, _closing_parenthesis(term, call.end())) is None:
            return False
    return True


def _php_clause_value(text: str, position: int, marks: _Marks, query: bool) -> bool:
    """True when the PHP chain at ``position`` (strings and operands joined with ".") puts a value into the clause."""
    body, limit = "", position + _CLAUSE_LENGTH
    for _ in range(50):
        literal = _PHP_TEXT.match(text, position, limit)
        if literal:
            piece = literal.group(0)[1:-1]
            for hole in _PHP_HOLE.finditer(piece) if literal.group(0)[0] == '"' else ():
                name = hole.group(0)
                value = "$" + name[2:-1] if name.startswith("${") else name.strip("{}")
                if (_takes_a_value(body + piece[:hole.start()], query) or _requests(name)) and not _PHP_SAFE.fullmatch(name) and not _is_accepted_value(value, marks):
                    return True
            body += piece
            position = literal.end()
        else:
            end, risky = _php_operand(text, position, body)
            if end == -1:
                return False
            if risky and (_takes_a_value(body, query) or _requests(text[position:end])) and not _is_accepted_value(text[position:end], marks):
                return True
            body += "x"
            position = end
        join = _PHP_JOIN.match(text, position)
        if join is None:
            return False
        position = join.end()
    return False


def _python_clause_value(text: str, position: int, marks: _Marks, query: bool) -> bool:
    """The same for the Python strings at ``position``, one or more side by side."""
    body = ""
    for _ in range(50):
        literal = _LITERAL_JOINED.match(text, position)
        if literal is None or literal.group("q") == "`":
            break
        end = _literal_end(text, literal.start("q"), literal.group("q"))
        if end == -1:
            return False
        piece = text[literal.end():min(end - len(literal.group("q")), literal.end() + _CLAUSE_LENGTH)]
        for hole in _PY_FIELD.finditer(piece) if "f" in literal.group(0).lower() else ():
            if hole.group("hole") and _takes_a_value(body + piece[:hole.start()], query) and not _is_accepted_value(hole.group("hole"), marks, True):
                return True
        body += piece.replace("{", "{{") if "f" in literal.group(0).lower() else piece
        position = _SPACE.match(text, end).end()  # type: ignore[union-attr]
    if text[position:position + 1] == ")":
        position += 1
    formatted = _PY_FORMATTED.match(text, position)
    if formatted is None:
        return False
    several = formatted.group(0).endswith("(") or text[formatted.end()] == "("  # .format(a, b), % (a, b) and % a
    start = formatted.end() + (several and not formatted.group(0).endswith("("))
    values = [re.sub(r"^\s*\w+\s*=(?!=)", "", text[slice(*span)]) for span in _arguments(text, start, 20, {}, several)]
    if values and all(_is_accepted_value(value, marks) for value in values):
        return False
    return any(_takes_a_value(body[:field.start()], query) for field in _PY_FORMAT_FIELD.finditer(body))


def _js_clause_value(text: str, position: int, marks: _Marks, query: bool) -> bool:
    """The same for the JavaScript template literal at ``position``."""
    position, stop = position + 1, position + _CLAUSE_LENGTH
    start = position
    token = _TEMPLATE_TEXT.search(text, position, stop)
    while token and token.group(0) != "`":
        position = token.end()
        if token.group(0) == "${":
            hole = _JS_FIELD.match(text, token.start(), stop)
            if _takes_a_value(text[start:token.start()], query) and not (hole and _is_accepted_value(hole.group("hole"), marks)):
                return True
            position = max(position, hole.end() if hole else position)
        token = _TEMPLATE_TEXT.search(text, position, stop)
    return False


def _added_clauses(text: str, suffix: str) -> List[int]:
    """Index of every clause that is added to a query and holds a value: see ``_CLAUSE_ADDED``."""
    language = ".js" if suffix in _JS_SUFFIXES else suffix
    if language not in _CLAUSE_ADDED:
        return []
    holds_value = {".php": _php_clause_value, ".py": _python_clause_value, ".js": _js_clause_value}[language]
    found: List[int] = []
    for added in _CLAUSE_ADDED[language].finditer(text):
        opening = _LITERAL_JOINED.match(text, added.end())
        word = _CLAUSE_WORD.match(text, opening.end()) if opening else None
        if word is None:
            continue
        query = _QUERY_NAME.search(added.group(1) or text[max(0, added.start() - 60):added.start()]) is not None
        if (query or not word.group("small")) and holds_value(text, added.end(), _marks_of(text, suffix), query):
            found.append(added.end())
    return found


def _literal_end(text: str, start: int, quote: str) -> int:
    """Index after the string literal that ``quote`` opens at ``start``; -1 for one that never closes."""
    if len(quote) == 3:
        close = text.find(quote, start + 3)
        return -1 if close == -1 else close + 3
    end = (_REST_OF_TEMPLATE if quote == "`" else _REST_OF_STRING[quote]).match(text, start + 1).end()  # type: ignore[union-attr]
    if text[end:end + 1] == quote:
        return end + 1
    return -1 if quote == "`" else end


_CONCAT_CALL = re.compile(r"\s*\.\s*concat\(\s*[A-Za-z_$]")
_APPEND_JOIN = re.compile(r"\s*\)\s*(?:;\s*\w+\s*)?\.\s*append\(\s*")  # Java: sb.append("...").append(id)
_CHAIN_FORMATTED = re.compile(r"\s*(?P<close>\)?)\s*(?:(?P<percent>%)\s*[A-Za-z_(\[{]|\.\s*format\s*\()")
_FIELD_HOLE = re.compile(r"(?<!\{)\{(?:\{\{)*(?!\{)")
_PERCENT_HOLE = re.compile(r"(?<!%)(?:%%)*%(?:\(\w+\))?[-+#0 ]*\d*(?:\.\d+)?[sdifru]")
_IN_LIST_OPEN = re.compile(r"\bin\s*\(\s*'?$", re.IGNORECASE)
_LIST_JOIN = re.compile(r"\s*\.\s*join\(")
_MARKERS = re.compile(r"placeholder|\bph\b|marks?\b|param|[\"'](?:\?|%s)[\"']", re.IGNORECASE)


def _chain_builds_sql(text: str, opened: int, last: int, pieces: List[Tuple[int, int, str]]) -> str:
    """How the literals of a chain without a final "+ variable" receive a value: "f", "format", "join" or "".

    ``opened`` is where the first one starts (its prefix included) and ``last`` the index after the last one.
    """
    body = "".join(text[first:end] for first, end, _kind in pieces)
    keyword = _SQL_KEYWORD_RE.search(body)
    if keyword is None or not _is_sql(body):
        return ""
    offset = 0
    for first, end, kind in pieces:
        begin = first + max(0, keyword.end() - offset)
        if len(pieces) > 1 and kind and begin < end and (_FIELD_HOLE.search(text, begin, end) if kind == "f" else text.find("${", begin, end) != -1):
            return "f" if kind == "f" else "template"
        offset += end - first
    if len(pieces) > 1 and pieces[-1][1] - pieces[-1][0] <= 3 and _LIST_JOIN.match(text, last):
        lead = body[:len(body) - (pieces[-1][1] - pieces[-1][0])]
        call = _LIST_JOIN.match(text, last)
        close = _closing_parenthesis(text, call.end() - 1)  # type: ignore[union-attr]
        if _IN_LIST_OPEN.search(lead) and not _MARKERS.search(text, call.end(), close):  # type: ignore[union-attr]
            return "join"
    formatted = _CHAIN_FORMATTED.match(text, last)
    if formatted is None or not (_PERCENT_HOLE if formatted.group("percent") else _FIELD_HOLE).search(body):
        return ""
    if formatted.group("close"):  # ("..." "...").format(x), and not execute("..." "...") % x
        before = text[max(0, opened - _OPERAND_GAP):opened].rstrip()
        if not before.endswith("(") or re.search(r"[\w\])]$", before[:-1]) and not re.search(r"\b(?:return|in|and|or|not|yield|await)$", before[:-1]):
            return ""
    return "format"


def _joined_sql_starts(text: str, suffix: str, built: Optional[List[Tuple[int, str, bool]]] = None) -> List[int]:
    """Index of the SQL keyword of every chain of literals (``"SELECT ... " +\n "WHERE id = " + id``) that ends in a variable.

    The literals may be on several lines, and in Python also side by side without "+". Each one is read once.
    ``built`` receives (index of the keyword, how, is a phrase) of the chains that hold the value themselves:
    see ``_chain_builds_sql``.
    """
    python, script = suffix == ".py", suffix in _JS_SUFFIXES
    if not _SQL_VERB.search(text):
        return []
    starts: List[int] = []
    never_close = set()  # quotes with no end ahead
    opening = _LITERAL_START.search(text)
    while opening:
        pieces: List[Tuple[int, int, str]] = []  # the literals of the chain
        position = opening.end()
        start, quote = opening.start(), opening.group(0)
        prefix = re.search(r"(?<![A-Za-z0-9_])[fFrRbBuU]{1,2}$", text[max(0, start - 3):start]) if python else None
        opened = start - len(prefix.group(0)) if prefix else start
        kind = "f" if prefix and "f" in prefix.group(0).lower() else "$" if script and quote == "`" else ""
        while quote not in never_close:
            end = _literal_end(text, start, quote)
            if end == -1:
                never_close.add(quote)
                break
            pieces.append((start + len(quote), end - len(quote), kind))
            position = end
            join = _PLUS_JOIN.match(text, end) or (_APPEND_JOIN.match(text, end) if suffix == ".java" else None)
            after = join.end() if join else _SPACE.match(text, end).end() if python else len(text)  # type: ignore[union-attr]
            following = _LITERAL_JOINED.match(text, after)
            if following is None:
                ends_in_variable = (join and _OPERAND_AFTER.match(text, after)) or (script and _CONCAT_CALL.match(text, end))
                how = "" if ends_in_variable or built is None or not (python or script) else _chain_builds_sql(text, opened, end, pieces)
                if ends_in_variable or how:
                    body = "".join(text[first:last] for first, last, _kind in pieces)
                    keyword = _SQL_KEYWORD_RE.search(body) if _is_sql(body) else None
                    offset = keyword.start() if keyword else 0
                    for first, last, _kind in pieces if keyword else ():
                        if offset < last - first:
                            if how:
                                built.append((first + offset, how, _in_phrase(body, keyword, len(body))))  # type: ignore[union-attr, arg-type]
                            else:
                                starts.append(first + offset)
                            break
                        offset -= last - first
                break
            start, quote = following.start("q"), following.group("q")
            kind = "f" if python and "f" in following.group(0).lower() else "$" if script and quote == "`" else ""
        opening = _LITERAL_START.search(text, position)
    return starts


# "Select items from the list: " + total is a message. It is told from a query by its form, and stays a
# finding of ``medium`` severity: the first word is capitalised, or the keyword comes after other words.
_SQL_CLAUSE = re.compile(
    r"(?i:\b(?:where|values|order\s+by|group\s+by|having|limit|join|union|returning)\b|\bset\s+[\w.\"`\[\]]+\s*=)|\b(?:FROM|INTO|SET)\b")
_SELECT_AS_A_WORD = re.compile(r"SELECT\s+(?!(?:distinct|all|top|case|count)\b)[a-z]+\s+[a-z]+\b(?!\s*[,.(=])")
_WORDS_BEFORE = re.compile(r"(?!(?:with|explain|union|begin|create|replace|if|as|exists|all)\b)[A-Za-z][\w' ,-]*\s", re.IGNORECASE)
_PHRASE_SCOPE = 1000


def _in_phrase(text: str, keyword: "re.Match[str]", end: int) -> bool:
    """True when the SQL ``keyword`` belongs to a sentence; ``end`` is where its string or statement ends."""
    word, start = keyword.group(0), keyword.start()
    end = min(end, start + _PHRASE_SCOPE)
    if _SQL_CLAUSE.search(text, start, end):
        return False
    if word == "SELECT":
        return _SELECT_AS_A_WORD.match(text, start, end) is not None and not re.search(r"\bfrom\b", text[start:end])
    if re.search(r"[\"'`]", word):
        return True  # Select "Export" from ${menu}: a quoted column and no other clause
    if not re.fullmatch(r"[A-Za-z][a-z\s]+", word):
        return False  # a list of columns, a quoted name, FROM in capitals
    before = text[max(text.rfind(mark, max(0, start - 200), start) for mark in "\"'`\n") + 1:start]
    return not before.strip() if word[0].isupper() else _WORDS_BEFORE.fullmatch(before) is not None


def _statement_end(text: str, line_end: int) -> int:
    """End of the last line that a concatenation started on the line ending at ``line_end`` goes on to."""
    for _ in range(10):
        following = text[line_end + 1:line_end + 200].lstrip()
        if line_end >= len(text) or not (text[max(0, line_end - 200):line_end].rstrip().endswith("+") or following[:1] in tuple("+\"'")):
            break
        next_end = text.find("\n", line_end + 1)
        line_end = len(text) if next_end == -1 else next_end
    return line_end


# logger.info("delete from queue " + id), $logger->info(...), Rails.logger.warn "...", console.log(`...`): text that is written, never run.
_LOG_CALL = re.compile(
    r"\s*(?:[\w$@#\\]+\s*(?:\??\.|->|::)\s*){0,5}(?:[$@#]{0,2}|\\(?:\w+\\){0,6})(?:\w*log(?:ger|ging)?|console)\s*(?:\??\.|->|::)\s*"
    r"(?:log|debug|info|warn|warning|error|trace|fatal|critical|exception|notice|print|println|(?:debug|info|warn|error|fatal|print)f)"
    r"(?:\s*\(\s*|[ \t]+)(?=[fF$]?[\"'`])", re.IGNORECASE)
# In the code between the texts: a call, also without parentheses (conn.delete "DELETE ..." of Ruby), an assignment or another statement.
# After the SQL of the message: another statement, a call that goes on in the next line or one that joins a value to its text.
_RUNS_LATER = re.compile(r";\s*[^\s}]|[\w$>]\s*\(\s*\Z|[\w$>]\s*\([^()\"]*\"\"\s*[+.]\s*[\w$@(]")
_CLOSED_CALL = re.compile(r"\([^()]*\)")
_RUNS_A_TEXT = re.compile(r"[\w$>]\s*\(|;|(?<![=!<>])=(?!=)|(?<![\w$])(?!(?:if|unless|else|or|and|in|not|return)\s)[\w$]{2,}[?!]?[ \t]+\"")


# What opens a value in a text, and the braces of the code in it; the braces of a message ({"op": "delete from cart"}) open nothing.
_VALUE_BRACES = {
    ".py": re.compile(r"(?P<text>\{\{)|(?P<value>\{)|\}"),
    ".rb": re.compile(r"(?P<value>#\{)|(?P<text>\{)|\}"),
    ".php": re.compile(r"(?P<value>\{\$|\$\{)|(?P<text>\{)|\}"),
}
_JS_VALUE_BRACES = re.compile(r"(?P<value>\$\{)|(?P<text>\{)|\}")


def _line_is_logged(text: str, start: int, end: int, spans: List[Tuple[int, int]], suffix: str = "") -> bool:
    """True when all the SQL of the line ``start:end`` is in the texts that a logger writes. ``spans``: the literals of ``text``.

    Not when a call receives it: ``logger.info("rows: " + db.query("DELETE ... " + id))``.
    """
    opening = _LOG_CALL.match(text, start, end)
    if opening is None:
        before = text.rfind("\n", 0, max(0, start - 1)) + 1
        opening = _LOG_CALL.match(text, before, end) if text[before:start].rstrip().endswith("(") else None
    if opening is None:
        return False
    keywords = [keyword.start() for keyword in _SQL_KEYWORD_RE.finditer(text, opening.end(), end)]
    index = max(0, bisect.bisect_right(spans, (opening.end(), len(text))) - 1)
    code, position = [], opening.end()
    seen, depth = -1, 0  # the literal of the last keyword; that keyword is in a value of the text: `rows: ${db.query(`DELETE ...`)}`
    for keyword in keywords:
        while index < len(spans) and spans[index][1] <= keyword:
            if spans[index][0] >= position:
                code.append(text[position:spans[index][0]] + '""')
                position = spans[index][1]
            index += 1
        if index == len(spans) or spans[index][0] > keyword:
            return False  # not in a text
        read, depth = (read, depth) if seen == index else (spans[index][0], 0)
        plain = suffix == ".py" and "f" not in text[max(0, spans[index][0] - 2):spans[index][0]].lower()
        for brace in () if plain else _VALUE_BRACES.get(suffix, _JS_VALUE_BRACES).finditer(text, read, keyword):
            if brace.lastgroup is None:
                depth = max(0, depth - 1)
            elif brace.lastgroup == "value" or depth:
                depth += len(brace.group()) if suffix == ".py" else 1
        seen, read = index, keyword
        if depth:
            return False
    if not keywords:
        return False
    code.append(text[position:max(position, spans[index][0])] + '"')
    between = "".join(code)
    for _nested in range(5):  # a call that ended before the SQL received none of it: "job " + job.name() + ": delete from ..."
        between = _CLOSED_CALL.sub("", between)
    if _RUNS_A_TEXT.search(between):
        return False
    rest, position = [], spans[index][1]
    index += 1
    while index < len(spans) and spans[index][0] < end:
        rest.append(text[position:spans[index][0]] + '""')
        position = spans[index][1]
        index += 1
    rest.append(text[position:max(position, end)])
    return _RUNS_LATER.search("".join(rest)) is None


def _line_is_phrase(text: str, start: int, end: int) -> bool:
    """True when every SQL keyword of the line ``start:end`` belongs to a sentence."""
    keywords = list(itertools.islice(_SQL_KEYWORD_RE.finditer(text, start, end), 20))
    statement = _statement_end(text, end) if keywords else end
    return 0 < len(keywords) < 20 and all(_in_phrase(text, keyword, statement) for keyword in keywords)


def _is_sql(text: str) -> bool:
    text = _SQL_HOLE.sub("t", text)  # UPDATE $table SET ...
    match = _SQL_KEYWORD_RE.search(text)
    # A bare SELECT needs its FROM: "SELECT took #{ms} ms" is a log message.
    return match is not None and (match.group(0) != "SELECT" or re.search(r"\bfrom\b", text[match.end():], re.IGNORECASE) is not None)


def _php_operand(text: str, start: int, body: str) -> Tuple[int, bool]:
    """(end, builds SQL from a variable) of the PHP operand at ``start`` of a ``.`` chain; end -1: not an operand."""
    cast = _PHP_CAST.match(text, start)
    operand = _PHP_OPERAND.match(text, cast.end() - 1 if cast and text[cast.end() - 1] == "$" else start)
    if operand:
        name = operand.group(0)
        context = body[-20:] + name
        risky = cast is None and not any(safe.end() == len(context) for safe in _PHP_SAFE.finditer(context))
    else:
        operand = _PHP_CALL.match(text, start)
        if not operand:
            return -1, False
        name, risky = operand.group(0), False
    end = operand.end()
    if text[end:end + 1] == "(":
        close = _closing_parenthesis(text, end)
        if _PHP_ESCAPE.search(name):
            risky = _PHP_JOINED.search(name) is not None and _requests(text[end:min(close, end + 500)])
        elif not risky:
            risky = cast is None and _PHP_REQUEST.search(text, end, close) is not None
        end = close
    return end, risky


_PARENTHESIS = re.compile(r"[()]")


def _closing_parenthesis(code: str, start: int, limit: int = 5000) -> int:
    """Index after the ")" that closes the "(" at ``start`` (or the end of what was read)."""
    depth, stop = 0, min(len(code), start + limit)
    for match in _PARENTHESIS.finditer(code, start, stop):
        depth += 1 if match.group(0) == "(" else -1
        if depth == 0:
            return match.end()
    return stop


def _without_escapes(argument: str) -> Tuple[str, bool]:
    """(``argument`` without the values it escapes, whether it escapes any)."""
    argument = _REQUEST_KEY.sub(r"\1]", argument)
    rest, position, escaped = [], 0, False
    for match in _SQL_ESCAPED.finditer(argument):
        if match.start() < position or (match.group("name") and not match.group("after")):
            continue  # inside another one, or the name of a variable or of a property
        if _ITEM_BEFORE.search(argument, max(0, match.start() - 60), match.start()) and len(_REQUEST.findall(argument)) < 2:
            return "", True  # done to every item of the list
        end = match.end()
        if match.group("name"):
            if not match.group("after").endswith("("):  # passed by name: it is applied to every item
                return "", True
            if match.group("name").lower() in {"is_numeric", "ctype_digit"}:
                return "", True
            end = _closing_parenthesis(argument, end - 1)
        elif match.group(0).endswith((")", " ")):  # (int) trim($x)
            opening = re.compile(r"[\w$>:-]*\(").match(argument, end)
            end = _closing_parenthesis(argument, opening.end() - 1) if opening else end
        elif not match.group(0).startswith("("):  # params[:id].to_i, ids.map(&:to_i)
            return "", True
        escaped = True
        rest.append(argument[position:match.start()])
        position = end
    return "".join(rest) + argument[position:], escaped


def _requests(argument: str) -> bool:
    """True when ``argument`` holds data of the request that nobody escaped."""
    if not _REQUEST.search(argument) or _MARKER_LIST.search(argument):
        return False
    return _REQUEST.search(_without_escapes(argument)[0]) is not None


def _arguments(text: str, start: int, count: int, strings: Dict[int, Tuple[int, bool]], open_call: bool) -> List[Tuple[int, int]]:
    """(start, end) of the first ``count`` arguments from ``start`` on. ``open_call``: "(" was read, so the call ends at its ")"."""
    found: List[Tuple[int, int]] = []
    limit, depth, position, begin = min(len(text), start + _ARGUMENTS_LENGTH), 0, start, start
    while len(found) < count:
        token = _ARGUMENT_TOKEN.search(text, position, limit)
        if token is None:
            position = limit
            break
        mark, position = token.group(0), token.end()
        if mark in "\"'`":
            position = max(position, strings[token.start()][0]) if token.start() in strings else position
        elif mark in "([{":
            depth += 1
        elif mark in ")]}":
            depth -= 1
            if depth < 0:
                position -= 1
                break
        elif depth == 0 and mark == ",":
            found.append((begin, token.start()))
            begin = position
        elif depth == 0 and not open_call and (mark == ";" or (mark == "\n" and text[begin:token.start()].strip())):
            position -= 1
            break
    if len(found) < count and text[begin:position].strip():
        found.append((begin, position))
    return found


def _formats_a_value(text: str, start: int, body: str, strings: Dict[int, Tuple[int, bool]], open_call: bool, spread: bool) -> bool:
    """True when the format string ``body`` puts into the SQL a value, or any data of the request, that nobody escaped.

    ``start`` is where its arguments begin. ``spread``: they are the items of one list (``vsprintf``, ``%`` of Ruby).
    """
    marks: List[Tuple[int, str]] = []  # (argument, "quoted" | "value" | "")
    order = quotes = read = 0
    for mark in _FORMAT_MARK.finditer(body):
        if mark.group("type") == "%":
            continue
        quotes += body.count("'", read, mark.start())
        read = mark.start()
        number = int(mark.group("number")) - 1 if mark.group("number") else order
        order += mark.group("number") is None
        if mark.group("type") not in "sjO":
            continue
        place = "quoted" if quotes % 2 else ""
        before = None if place else _VALUE_BEFORE.search(body, max(0, mark.start() - 300), mark.start())
        after = body[mark.end():mark.end() + 1]
        if before and not re.match(r"[\w.(`]", after) and not (before.group(0).rstrip().endswith("(") and body[mark.end():].lstrip()[:1] == ")"):
            place = "value"
        marks.append((number, place))
        if len(marks) == 100:
            break
    if not marks:
        return False
    count = max(number for number, _ in marks) + 1
    spans = _arguments(text, start, 1 if spread else count, strings, open_call)
    if spread and spans and _LIST_ARGUMENT.match(text, *spans[0]):
        spans = _arguments(text, _LIST_ARGUMENT.match(text, *spans[0]).end(), count, strings, True)  # type: ignore[union-attr]
        spread = False
    for number, place in marks:
        if number < len(spans):
            argument = text[slice(*spans[number])]
        elif spans and (spread or text[slice(*spans[-1])].lstrip().startswith(("...", "*"))):
            argument = text[slice(*spans[-1])]
        elif place == "quoted":
            return True  # the arguments could not be told apart
        else:
            continue
        if _requests(argument):
            return True
        if not place or _MARKER_LIST.search(argument) or _FIXED_ARGUMENT.fullmatch(argument) or _without_escapes(argument)[1]:
            continue
        if place == "quoted" and not (_PLAIN_VALUE.fullmatch(argument) and _SAFE_NAME.search(argument)):
            return True
        if place == "value" and not spread and _PLAIN_VALUE.fullmatch(argument) and not _SAFE_NAME.search(argument) and not _SQL_PART_NAME.search(argument):
            return True
    return False


def _format_call(text: str, start: int, end: int, suffix: str, strings: Dict[int, Tuple[int, bool]], body: str) -> bool:
    """True when the literal ``start:end`` is the format of a call (PHP, Ruby, JavaScript) that puts a value into the SQL."""
    call = _SCRIPT_FORMAT_CALL.search(text, max(0, start - 80), start)
    comma = _COMMA.match(text, end)
    if call and comma and (suffix == ".rb" or "(" in call.group(0)):
        return _formats_a_value(text, comma.end(), body, strings, "(" in call.group(0), call.group(1).lower().startswith("v"))
    replaced = _REPLACED_CALL.match(text, end) if suffix in _JS_SUFFIXES else None
    if replaced:
        comma = _COMMA.match(text, replaced.end())
        return comma is not None and _formats_a_value(text, comma.end(), body, strings, True, False)
    percent = _RUBY_PERCENT.match(text, end) if suffix == ".rb" else None
    if percent:
        return _formats_a_value(text, percent.end(), body, strings, False, True)
    name = _NAMED_FORMAT.search(text, max(0, start - 80), start)
    if name is None or "%" not in body:
        return False
    used = re.compile(r"\b(v?)s?printf\s*\(\s*" + re.escape(name.group(1)) + r"\s*,|\bformat\s*\(\s*" + re.escape(name.group(1)) + r"\s*,", re.IGNORECASE)
    call = used.search(text, end, end + _ARGUMENTS_LENGTH)
    return call is not None and _formats_a_value(text, call.end(), body, strings, True, bool(call.group(1)))


def _literal_sql_lines(text: str, suffix: str) -> List[int]:
    """Lines (1-based) of the string literals that hold SQL and receive a variable.

    Each literal is judged on its own, together with the literals joined to it, so a query with bound
    parameters after ``logger("lookup");`` is never read as part of that string.
    """
    literals: List[Tuple[int, int, bool]] = []
    _generic_views(text, suffix, literals)
    ends = {start: (end, interpolates) for start, end, interpolates in literals}
    joined = set()  # literals already read as part of an earlier one
    lines: List[int] = []

    def only_marks() -> frozenset:
        return _marks_of(text, ".php")[1]  # $in = str_repeat("?,", 3) . "?"

    for start, end, interpolates in literals:
        if start in joined:
            continue
        body, dynamic = "", False
        position = start
        while position in ends:  # the literal and the ones joined to it
            joined.add(position)
            end, interpolates = ends[position]
            piece = text[position:end]
            body += piece[1:-1]
            if suffix == ".php" and interpolates:
                rest = _PHP_WHOLE_VARIABLE.sub(lambda hole: "" if hole.group(1) in only_marks() else hole.group(0), _PHP_SAFE.sub("", piece))
                dynamic = dynamic or _PHP_VARIABLE.search(rest) is not None
            elif suffix == ".rb" and interpolates:
                dynamic = dynamic or "#{" in _RUBY_SAFE.sub("", piece)
            position = end
            if suffix == ".php":
                join = _PHP_JOIN.match(text, position)
                while join and join.end() not in ends:
                    after, risky = _php_operand(text, join.end(), body)
                    if after == -1:
                        break
                    dynamic = dynamic or (risky and text[join.end():after].strip() not in only_marks())
                    position = after
                    join = _PHP_JOIN.match(text, position)
                position = join.end() if join else -1
            elif suffix != ".rb":
                join = _PLUS_JOIN.match(text, position)
                position = join.end() if join else -1
            else:
                position = -1
        if suffix in {".go", ".java"}:
            called = _FORMAT_CALL.search(text, max(0, start - 80), start) or (suffix == ".java" and _FORMATTED_CALL.match(text, end))
            if not called:
                continue
            shape = _FORMAT_NAME.sub("", body.replace("%%", ""))
            if _FORMAT_LIST.search(text, end, end + 300):
                shape = _FORMAT_IN.sub("", shape)  # IN (%s) filled with "?, ?, ?"
            dynamic = _FORMAT_TEXT.search(shape) is not None
        if (dynamic or ("%" in body and suffix not in {".go", ".java"})) and _is_sql(body) and (
                dynamic or _format_call(text, start, end, suffix, ends, body)):
            lines.append(text.count("\n", 0, start) + 1)
    return lines


def _template_end(text: str, start: int, limit: int = 5000) -> int:
    """Index after the backtick that closes the template opened at ``start``, past the templates nested in it.

    -1 when it does not close within ``limit`` characters.
    """
    inside = ["`"]  # what is open: a template, or a "{" of the code in it
    position, stop = start + 1, min(len(text), start + limit)
    while inside:
        token = (_TEMPLATE_TEXT if inside[-1] == "`" else _TEMPLATE_CODE).search(text, position, stop)
        if token is None:
            return -1
        position = token.end()
        if token.group(0) == "`" and inside[-1] == "`" or token.group(0) == "}":
            inside.pop()
        elif token.group(0) in {"`", "{", "${"}:
            inside.append(token.group(0)[-1])
    return position


def _interpolated_sql(text: str) -> Tuple[List[Tuple[int, bool]], List[Tuple[int, bool]]]:
    """(start, is a phrase) of every f-string, and of every template literal, that puts a value into SQL."""
    f_strings: List[Tuple[int, bool]] = []
    position = 0
    opening = _F_STRING.search(text)
    while opening:
        quote = opening.group("q")
        if len(quote) == 3:
            end = text.find(quote, opening.end())
            end = len(text) if end == -1 else end
        else:
            end = _REST_OF_STRING[quote].match(text, opening.end()).end()  # type: ignore[union-attr]
        keyword = _SQL_KEYWORD_RE.search(text, opening.end(), end)
        if keyword and text.find("{", keyword.end(), end) != -1:
            f_strings.append((opening.start(), _in_phrase(text, keyword, end)))
        opening = _F_STRING.search(text, end)

    templates: List[Tuple[int, bool]] = []
    start = text.find("`")
    while start != -1:
        close = text.find("`", start + 1)
        end = len(text) if close == -1 else close
        keyword = _SQL_KEYWORD_RE.search(text, start + 1, end)
        if keyword and text.find("${", keyword.end(), end) != -1:
            if not _SQL_TAG.search(text, max(0, start - 400), start):
                templates.append((start, _in_phrase(text, keyword, end)))
            else:  # the values are parameters, except what raw() or unsafe() puts in
                whole = _template_end(text, start)
                if _RAW_IN_TAG.search(text, start, max(whole, end)):
                    templates.append((start, False))
                elif whole != -1:
                    close = text.find("`", whole)
        start = close
    return f_strings, templates


def _closes_sql(text: str, match: "re.Match[str]", line_start: int) -> bool:
    """False for a quote inside the SQL: ``"SELECT ... LIKE '%name%'"`` is not ``'...' % name``."""
    single, double = text.rfind("'", line_start, match.start()), text.rfind('"', line_start, match.start())
    after = match.group("after")
    if single == double:  # no quote before the keyword: a line inside a triple-quoted string
        return re.match(r"%\w", after) is None
    return text[match.start("after") - 1] == ("'" if single > double else '"')


# Only a hole that is alone in the list of IN or VALUES is accepted: see ``_only_marks``.
_MARK_HINT = re.compile(r"[\"'`(]\s*(?:\?|%s|\$\$\{)|placeholder|mark|ph", re.IGNORECASE)
_IN_LIST = r"\b(?i:in|values)\s*\(?\s*"
_LIST_TEXT = r"(?:[^{}\n]|\{[^{}\n]{0,80}\}){1,300}?"
_LIST_HOLES = (
    re.compile(_IN_LIST + r"(?P<cut>\$?\{(?P<list>" + _LIST_TEXT + r")\})\s*(?:\)|[\"'`])"),
    re.compile(_IN_LIST + r"(?P<cut>(?P<q>[\"'])\s*\+\s*(?P<list>[^;\n]{1,300}?)\s*\+\s*(?P=q))\s*\)"),
)
_LIST_JOINED = r"(?:[\"'][^\"'\n]{1,5}[\"']\s*\.\s*join\((?:[^()\n]|\([^()\n]{0,100}\)){1,200}\)|[\w.]+(?:\([^()\n]{0,100}\))?)"
_LIST_FORMATTED = re.compile(
    _IN_LIST + r"(?:%s|\{\w*\})\s*\)[^\"']{0,500}[\"']{1,3}\s*(?P<cut>(?:%\s*(?:\(\s*(?P<a>" + _LIST_JOINED + r")\s*,?\s*\)|(?P<b>" + _LIST_JOINED + r"))"
    r"|\.\s*format\(\s*(?:\w+\s*=\s*)?(?P<c>" + _LIST_JOINED + r")\s*\)))")


def _without_mark_lists(source: str, suffix: str) -> str:
    """``source`` with white space where a list of parameter marks is put into the SQL. Every offset stays the same."""
    def cut(match: "re.Match[str]") -> str:
        groups = match.groupdict()
        marks = next(groups[name] for name in ("list", "a", "b", "c") if groups.get(name))
        if not _only_marks(marks, _marks_of(source, suffix)):
            return match.group(0)
        start, end = match.start("cut") - match.start(), match.end("cut") - match.start()
        return match.group(0)[:start] + _blank(match.group("cut")) + match.group(0)[end:]

    text = source
    for pattern in (*_LIST_HOLES, _LIST_FORMATTED):
        text = pattern.sub(cut, text)
    return text


def _rails_fragments(text: str) -> List[Tuple[int, bool]]:
    """(start, is only a name) of the calls of Rails that receive SQL text with a variable in it.

    A value (``where("name = '#{name}'")``, ``where("id = " + id)``) and the data of the request (``order("#{params[:sort]} ASC")``)
    are an injection. Another variable where a column goes (``where("#{column} = ?", id)``) is often a name of the project itself.
    """
    found: List[Tuple[int, bool]] = []
    for call in _RUBY_FRAGMENT.finditer(text):
        body, name, value = "", False, False
        for piece in _ruby_chain(text, call.end()):
            holes = [(0, piece)]
            if piece[0] in "\"'":
                holes = [(hole.start(), hole.group(0)) for hole in _RUBY_ANY_HOLE.finditer(piece[:-1])] if piece[0] == '"' else []
            for start, hole in holes:
                before = body + piece[1:start]
                if (start and _RUBY_TABLE_HOLE.match(piece, start)) or all(
                        _RUBY_SQL_SAFE.fullmatch(term) for term in _terms(hole[2:-1] if start else hole, "+-*/|")):
                    continue
                marks = itertools.islice(re.finditer("%s", before), 20) if hole is piece else ()  # "name = '%s'" % name
                if _takes_a_value(before) or _REQUEST.search(hole) or any(_takes_a_value(before[:mark.start()]) for mark in marks):
                    value = True
                else:
                    name = True
            body += piece[1:-1] if piece[0] in "\"'" else "x"
        if value or name:
            found.append((call.end(), not value))
    return found


def find_sql_injection(text_without_comments: str, suffix: str = "") -> List[Tuple[int, str, str, str]]:
    """Return (line, name, severity, category) for SQL built from variables."""
    text = text_without_comments
    if suffix.lower() != ".php" and _SQL_VERB.search(text) and _MARK_HINT.search(text):
        text = _without_mark_lists(text, suffix.lower())
    line_starts = [0] + [m.end() for m in re.finditer("\n", text)]
    found: List[Tuple[int, str, str, str]] = []
    seen = set()

    has_log = re.search(r"log(?:ger|ging)?\s*(?:\??\.|->|::)|console\s*\.", text, re.IGNORECASE) is not None
    literals: List[Tuple[int, int]] = []

    def add(line: int, phrase: bool, name: str, severity: str, category: str) -> None:
        if (line, name) not in seen:
            seen.add((line, name))
            if not phrase and has_log:
                literals.extend(() if literals else _literal_spans(text, suffix.lower()))
                phrase = _line_is_logged(text, line_starts[line - 1], line_starts[line] - 1 if line < len(line_starts) else len(text), literals, suffix.lower())
            found.append((line, name, "medium" if phrase else severity, category))

    def line_of(start: int) -> int:
        return bisect.bisect_right(line_starts, start)

    def is_phrase(line: int) -> bool:
        return _line_is_phrase(text, line_starts[line - 1], line_starts[line] - 1 if line < len(line_starts) else len(text))

    built: List[Tuple[int, str, bool]] = []
    joined = [line_of(start) for start in _joined_sql_starts(text, suffix.lower(), built)]
    added = [line_of(match.start("q")) for match in _SQL_CLAUSE_ADDED.finditer(text)]
    added += [line_of(start) for start in _added_clauses(text_without_comments, suffix.lower())]
    for line in sorted(set(_sql_concatenation_lines(text, suffix.lower()) + joined + added)):
        add(line, is_phrase(line), *SQL_CONCATENATION)
    script = suffix.lower() in _JS_SUFFIXES and _JS_FORMAT.search(text) is not None and re.search(r"%(?:\d+\$)?s", text) is not None
    if suffix.lower() in {".php", ".rb", ".go", ".java"} or script:
        for line in sorted(set(_literal_sql_lines(_script_only(text) if suffix.lower() in {".vue", ".svelte"} else text, suffix.lower()))):
            add(line, is_phrase(line), *SQL_INTERPOLATION)
    if suffix.lower() == ".rb":
        reported = {line for line, *_rule in found}
        for start, name in _rails_fragments(text):
            if line_of(start) not in reported:
                add(line_of(start), name, *SQL_INTERPOLATION)
    f_strings, templates = _interpolated_sql(text)
    for start, phrase in f_strings:
        add(line_of(start), phrase, *SQL_F_STRING)
    for start, phrase in templates:
        add(line_of(start), phrase, *SQL_TEMPLATE)
    for pattern, *rule in SQL_PATTERNS:
        for match in pattern.finditer(text):
            line = line_of(match.start())
            if _closes_sql(text, match, line_starts[line - 1]):
                keyword = _SQL_KEYWORD_RE.match(text, match.start())
                add(line, keyword is not None and _in_phrase(text, keyword, match.end()), *rule)
    for start, how, phrase in built:
        if not any(line == line_of(start) for line, *_rule in found):  # reported already by a rule above
            add(line_of(start), phrase, *{"f": SQL_F_STRING, "template": SQL_TEMPLATE, "join": SQL_CONCATENATION}.get(how, SQL_PATTERNS[0][1:]))
    return found


def _skip(result: Dict[str, Any], reason: str) -> None:
    result["skipped"].append(reason)


def _unreadable(result: Dict[str, Any], rel: str) -> None:
    """A file that was counted and could not be opened (locked, no permission) was not scanned: say so."""
    result["scanned_files"] -= 1
    result["unreadable"] = result.get("unreadable", 0) + 1
    _skip(result, f"{rel}: could not be read")


# Lock file -> the package manager that wrote it, the only one that can audit it.
_LOCK_MANAGERS = {
    "package-lock.json": "npm", "npm-shrinkwrap.json": "npm", "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn", "bun.lock": "bun", "bun.lockb": "bun",
}
_AUDIT_LEVELS = ("critical", "high", "moderate", "low")


def _package_json(project: Path) -> Dict[str, Any]:
    try:
        data = json.loads(_data_of(project, "package.json"))
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _node_manager(project: Path) -> str:
    """The package manager of ``project`` (npm without a lock file: its own error is the reason)."""
    ecosystem = next(item for item in DEPENDENCY_ECOSYSTEMS if item.key == "node")
    locks = lock_files(project, project, ecosystem.locks)
    managers = [_LOCK_MANAGERS[name] for name in locks]
    declared = str(_package_json(project).get("packageManager", "")).partition("@")[0]
    return declared if declared in managers else managers[0] if managers else "npm"


def _lock_folder(project: Path) -> Path:
    """The folder with the lock file of ``project``: its own, or that of the workspace it belongs to."""
    ecosystem = next(item for item in DEPENDENCY_ECOSYSTEMS if item.key == "node")
    return find_locks(project, project, ecosystem.locks)[0]


def _is_berry_lock(project: Path) -> bool:
    """True when the ``yarn.lock`` of ``project`` (or of its workspace root) is of Yarn 2 or later."""
    return re.search(r"^__metadata:", _data_of(_lock_folder(project), "yarn.lock"), re.M) is not None


def _node_audit_command(manager: str, berry: bool) -> List[str]:
    if manager == "pnpm":  # never another pnpm than the one found: pnpm 10 (first option) and 11 would switch to ``packageManager``
        return ["pnpm", "audit", "--config.manage-package-manager-versions=false", "--config.pm-on-fail=ignore", "--json"]
    return ["yarn", "npm", "audit", "--all", "--recursive", "--json"] if berry else [manager, "audit", "--json"]


def _no_audit_command(manager: str, berry: bool, answer: str) -> Optional[str]:
    """Why the Yarn or Bun that answered ``--version`` cannot audit this project, None when it can.

    Both take a command they do not know for a script (``yarn npm`` in Yarn 1, ``yarn audit`` in Yarn 2 and later,
    ``bun audit`` before 1.2.15), and a lock file of the other Yarn gives no answer or a wrong one.
    """
    found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)([-+]\S+)?", answer)
    if not found:
        return f"{manager} --version gave no version" + (f" ({answer[:120]})" if answer else "")
    release = tuple(int(part) for part in found.groups()[:3])
    if manager == "yarn" and berry != (release >= (2, 0, 0)):
        return f"yarn.lock was written by Yarn {'2 or later' if berry else '1'}, and the yarn found here is {answer}"
    since = (1, 2, 15) if manager == "bun" else (2, 4, 0) if berry else (1, 12, 0)
    # a pre-release of the first release with the command may not have it yet
    return f"{manager} {answer} has no audit command" if release < since or (release == since and found.group(4)) else None


# The manager runs in a copy that holds data only (``_audit_copy``). These stay for what the copy cannot decide: a git
# dependency of an old lock file (its ``prepare`` script), and Corepack, whose shims stand in for pnpm and Yarn.
_AUDIT_ENVIRONMENT = {**NO_CWD_LOOKUP, "npm_config_ignore_scripts": "true", "npm_config_git": "git-is-not-used-by-this-audit",
                      "YARN_IGNORE_PATH": "1", "YARN_ENABLE_SCRIPTS": "0", "YARN_ENABLE_TELEMETRY": "0", "COREPACK_ENV_FILE": "0",
                      "COREPACK_ENABLE_UNSAFE_CUSTOM_URLS": "0", "COREPACK_ENABLE_DOWNLOAD_PROMPT": "0",
                      "GIT_ALLOW_PROTOCOL": "none"}  # Yarn 1 resolves what the lock file does not have

_RELEASE = r"\d+\.\d+\.\d+(?:[-+][\w.+-]+)?"
_MANIFEST_DATA = ("name", "version", "private", "workspaces", "dependencies", "devDependencies", "optionalDependencies",
                  "peerDependencies", "peerDependenciesMeta", "bundleDependencies", "bundledDependencies", "overrides", "resolutions")
_NPMRC_DATA = re.compile(
    r"[ \t]*((?:@[\w.~-]+:)?registry|//[^\s=]+:(?:_authToken|_auth|username|_password|email|certfile|keyfile)"
    r"|always-auth|strict-ssl|cafile|ca|proxy|https-proxy|noproxy)[ \t]*=[ \t]*(\S[^\r\n]*)")
_NPMRC_FILES = ("cafile", "certfile", "keyfile")
_YAML_LINE = re.compile(r"( *)(\"[^\"\\]+\"|'[^']+'|[\w@/.-][^\s\"'#{}\[\]]*):(?:[ \t]+(\"[^\"\\]*\"|'[^']*'|[\w/.@~$^=<+-][^\s\"'#{}\[\]]*(?: [^\s\"'#{}\[\]]+)*))?[ \t]*(?:#.*)?")
_YARNRC_DATA = ("npmRegistryServer", "npmAuditRegistry", "npmAuthToken", "npmAuthIdent", "npmAlwaysAuth",
                "httpProxy", "httpsProxy", "enableStrictSsl", "httpsCaFilePath", "caFilePath")
_YARNRC_BLOCKS = ("npmRegistries", "catalog", "catalogs", "packageExtensions")
_YARNRC_MAPS = ("catalog", "catalogs", "packageExtensions")
_YAML_MAP_LINE = re.compile(r"( *)(\"[^\"$\\]+\"|'[^'$\\]+'|[\w@/.-][^\s\"'#{}\[\]$\\:]*):[ \t]+\{[^$\\]*\}(?=[ \t]*(?:#.*)?$)")  # ``"lodash@*": {dependencies: {a: 1}}``
# Left out of the copy: without them the audit would ask another registry.
_REGISTRY_KEYS = ("registry", "npmRegistryServer", "npmAuditRegistry")
_PUBLIC_REGISTRY = re.compile(r"https://registry\.(?:npmjs\.org|yarnpkg\.com)/?")


_PROXY_KEYS = ("proxy", "https-proxy", "httpProxy", "httpsProxy")  # not ``//npm-proxy.example.com/:_authToken``


def _may_be_copied(key: str, value: str) -> bool:
    """False for a setting that would send what is of the user to an address that the project chooses.

    The managers put environment variables in place of ``${NAME}`` (``\\u0024`` in a quoted value of ``.npmrc`` is a ``$``
    too), and a proxy reads what the user's own credentials are sent with.
    """
    return "$" not in key + value and key not in _PROXY_KEYS and ("\\" not in value or key == "ca")


def _data_of(folder: Path, name: str) -> str:
    try:
        return (folder / name).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _yaml_list(text: str, key: str) -> List[str]:
    """The plain items of a top-level list of a YAML file, in a block or between brackets."""
    block = re.search(rf"^[\"']?{key}[\"']?:[ \t]*(?:\[([^\]]*)\]|(?:#.*)?((?:\n[ \t]*(?:-.*|#.*)?)*))", text, re.M)
    if not block:
        return []
    items = yaml_flow_items(block.group(1)) if block.group(1) is not None else re.findall(r"^[ \t]*-(.*)$", block.group(2), re.M)
    return [item for item in (part.split(" #")[0].strip().strip("\"'") for part in items) if re.fullmatch(r"[\w@/.*{},-]+", item)]


def _pnpm_ignored(config: Any) -> Dict[str, List[str]]:
    """The advisories that the team accepted (``audit``, before pnpm 11.16 ``auditConfig``): ``pnpm audit`` leaves them out."""
    config = config if isinstance(config, dict) else {}
    lists = {key: config[key] for key in ("ignore", "ignoreGhsas", "ignoreCves") if isinstance(config.get(key), list)}
    lists = {key: [item for item in items if isinstance(item, str) and re.fullmatch(r"(?:GHSA|CVE)-[\w-]+", item)] for key, items in lists.items()}
    return {key: items for key, items in lists.items() if items}


def _npmrc_data(folder: Path, left_out: List[str]) -> List[str]:
    lines = []
    for key, value in (match.groups() for match in map(_NPMRC_DATA.fullmatch, _data_of(folder, ".npmrc").splitlines()) if match):
        if key.rpartition(":")[2] in _NPMRC_FILES:
            value = value.strip().strip("\"'").replace("\\", "/")
            value = value if value.startswith("~/") else (folder / value).as_posix()  # a relative path is of the project
        if _may_be_copied(key, value):
            lines.append(f"{key}={value}")
        else:
            left_out.append(key)
    return lines


def _yarnrc_data(folder: Path, left_out: List[str]) -> List[str]:
    """The known settings of ``.yarnrc.yml``, each value written again between double quotes."""
    text = _data_of(folder, ".yarnrc.yml")
    lines: List[str] = []
    block, dropped = "", None  # dropped: the indent of a map whose key was left out, and with it what it holds
    for line in filter(re.compile(r"[ \t]*[^\s#]").match, text.splitlines()):
        depth = len(line) - len(line.lstrip())
        if dropped is not None and depth > dropped:
            continue
        one_line = _YAML_MAP_LINE.match(line)
        if one_line and (block if one_line.group(1) else one_line.group(2).strip("\"'")) in _YARNRC_MAPS:
            lines.append(one_line.group(0))  # it sets nothing else: copied as it is
            block, dropped = block if one_line.group(1) else "", None
            continue
        match = _YAML_LINE.fullmatch(line)
        dropped = None if match else depth
        if not match:
            continue
        indent, key, value = match.group(1), match.group(2).strip("\"'"), (match.group(3) or "").strip("\"'")
        if not indent:
            block = key if key in _YARNRC_BLOCKS and match.group(3) is None else ""
        if not (block if indent or block == key else key in _YARNRC_DATA and match.group(3) is not None):
            continue
        if key in ("httpsCaFilePath", "caFilePath"):
            value = (folder / value).as_posix()
        if (block in _YARNRC_MAPS and "$" not in key + value) or _may_be_copied(key, value):  # there a key is a package
            lines.append(f"{indent}{json.dumps(key)}:" + (f" {json.dumps(value)}" if match.group(3) is not None else ""))
        else:
            left_out.append(key)
            dropped = len(indent)
    left_out += [key for key in _REGISTRY_KEYS if re.search(rf"^[\"']?{key}[\"']?[ \t]*:", text, re.M)
                 and not any(line.startswith(f'"{key}": ') for line in lines)]
    for key in ("npmAuditIgnoreAdvisories", "npmAuditExcludePackages", "unsafeHttpWhitelist"):
        items = _yaml_list(text, key)
        lines += [f"{key}: {json.dumps(items)}"] if items else []
    return lines


def _audit_copy(root: Path, project: Path, manager: str, work: Path) -> List[str]:
    """Write in ``work`` what an audit reads of ``root``, the folder with the lock file, and nothing that can run.

    A package manager started in the project obeys its configuration, and too many keys of it name a program:
    ``prefix`` of ``.npmrc`` (npm on Windows), ``yarnPath``, ``plugins``, ``.pnpmfile.cjs``, ``pnpmHomeDir``, ``storeDir``
    and ``userConfig`` of ``pnpm-workspace.yaml``, and ``scripts``. So only known data is copied: the declared
    dependencies, the lock file, the registry with its credentials, and the advisories that Yarn and pnpm leave out.
    Returns the names of the settings left out by ``_may_be_copied``.
    """
    left_out: List[str] = []
    for manifest in package_manifests(root):  # all of them: each manager has its own rules for what is a member
        source = _package_json(manifest.parent)
        data = {key: source[key] for key in _MANIFEST_DATA if key in source}
        # the exact release of a package manager; a URL would be a program of the project
        if re.fullmatch(r"(?:npm|pnpm|yarn|bun)@" + _RELEASE, str(source.get("packageManager", ""))):
            data["packageManager"] = source["packageManager"]
        ignored = _pnpm_ignored(source["pnpm"].get("auditConfig")) if manager == "pnpm" and isinstance(source.get("pnpm"), dict) else {}
        if ignored:  # read by pnpm 10 and earlier
            data["pnpm"] = {"auditConfig": ignored}
        engines = source.get("devEngines")
        engine = engines.get("packageManager") if isinstance(engines, dict) else None
        if isinstance(engine, dict) and engine.get("name") == manager in ("pnpm", "yarn") and re.fullmatch(_RELEASE, str(engine.get("version", ""))):
            data["devEngines"] = {"packageManager": {key: engine[key] for key in ("name", "version", "onFail") if isinstance(engine.get(key), str)}}  # for Corepack
        target = work / manifest.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data), encoding="utf-8")
    for name in _LOCK_MANAGERS:
        if (root / name).is_file():
            shutil.copyfile(root / name, work / name)
    npmrc = _npmrc_data(root, left_out) + (_npmrc_data(project, left_out) if project != root and manager != "npm" else [])  # npm ignores that of a member
    # the audit asks the registry of all packages: one of a scope is needed only when it is of the user too
    npmrc = [line for line in npmrc if not line.startswith("@") or _is_known_to_the_user(line.partition("=")[2].strip("\"' "))]
    if manager == "pnpm":
        block = ""
        workspace = _data_of(root, "pnpm-workspace.yaml").replace("\r\n", "\n") + "\n"
        # pnpm 12 finds the lock file from the folder of a member only when ``packages`` names it
        settings: Dict[str, Any] = {"packages": [glob for glob in pnpm_packages(root) or [] if ".." not in glob] or ["."]}
        # only the lists: ``audit.level`` would hide what is below it
        for name, one_line, lines in re.findall(r"^[\"']?(audit|auditConfig)[\"']?:[ \t]*(?:\{(.*)\}[ \t]*)?(?:#.*)?\n((?:(?:[ \t]+.*|#.*)?\n)*)", workspace, re.M):
            accepted = re.sub(r"[\"']?\b(ignore|ignoreGhsas|ignoreCves)[\"']?[ \t]*:[ \t]*(\[[^\[\]]*\])[ \t]*,?[ \t]*", r"\n\1: \2\n", one_line) or textwrap.dedent(re.sub(r"^[ \t]*#.*$", "", lines, flags=re.M))
            ignored = _pnpm_ignored({key: _yaml_list(accepted, key) for key in ("ignore", "ignoreGhsas", "ignoreCves")})
            settings.update({name: ignored} if ignored else {})
        for line in workspace.splitlines():
            name, _, value = line.partition(":")
            name = name.strip("\"' \t")
            block = block if line[:1] in " \t#" else name
            pairs = [(name, value)]
            if name == block == "registries" and value.strip().startswith("{"):
                pairs = [(key.strip("\"' \t{"), address) for key, _, address in (item.partition(":") for item in value.partition("}")[0].split(","))]
            for key, address in pairs:
                address = address.partition(" #")[0].strip().strip("\"'")
                if address and (key == block == "registry" or (key, block) == ("default", "registries")):
                    if _may_be_copied("registry", address) and re.fullmatch(r"https?://\S+", address):
                        npmrc.append(f"registry={address}")
                    else:
                        left_out.append("registry")
        # stops pnpm from looking for another one in the parent folders
        (work / "pnpm-workspace.yaml").write_text("".join(f"{key}: {json.dumps(value)}\n" for key, value in settings.items()), encoding="utf-8")
    if manager == "yarn":
        left_out[:] = [key for key in left_out if key != "registry"]  # the audit of Yarn does not take it from .npmrc
        classic = [line for line in _data_of(root, ".yarnrc").splitlines() if re.fullmatch(r"registry[ \t]+\"?https?://[^\s\"$\\]+\"?[ \t]*", line)]
        (work / ".yarnrc").write_text("\n".join(classic) + "\n", encoding="utf-8")
        (work / ".yarnrc.yml").write_text("\n".join(_yarnrc_data(root, left_out)) + "\n", encoding="utf-8")
    if npmrc:
        (work / ".npmrc").write_text("\n".join(npmrc) + "\n", encoding="utf-8")
    return left_out


def _named_registries(work: Path, berry: bool) -> List[str]:
    """The addresses of the registry that the settings of the copy, all of the project, name."""
    npm = ((".npmrc", r"^registry=(.*)$"), (".yarnrc", r"^registry[ \t]+(.*)$"))
    return [address.strip().strip("\"'") for name, pattern in (((".yarnrc.yml", r"^\"(?:npmRegistryServer|npmAuditRegistry)\": (.*)$"),) if berry else npm)
            for address in re.findall(pattern, _data_of(work, name), re.M)]


def _is_known_to_the_user(address: str) -> bool:
    """True for the public registry, and for one that the configuration of the user (files, environment) names."""
    if _PUBLIC_REGISTRY.fullmatch(address):
        return True
    own = [value for name, value in os.environ.items() if name.lower() in ("npm_config_registry", "yarn_npm_registry_server", "bun_config_registry")]
    named = {name.lower(): Path(value) for name, value in os.environ.items() if value}
    home, npm = Path.home(), which("npm")
    files = [named.get("npm_config_userconfig", home / ".npmrc"), home / ".yarnrc.yml", home / ".bunfig.toml"]
    files += [named[name] for name in ("npm_config_globalconfig",) if name in named]  # npm config set -g
    files += [folder / "etc" / "npmrc" for folder in (*([named["appdata"] / "npm"] if "appdata" in named else []), *([Path(npm).parent.parent] if npm else []))]
    # pnpm config set
    files += [folder / name for folder in (*([named["localappdata"] / "pnpm" / "config"] if "localappdata" in named else []), named.get("xdg_config_home", home / ".config") / "pnpm",
                                           home / "Library" / "Preferences" / "pnpm") for name in ("rc", "auth.ini", "config.yaml")]
    own += [line for file in files for line in _data_of(file.parent, file.name).splitlines() if line.strip()[:1] not in ("#", ";")]
    # over http, a credential that the user keeps for https would travel in the open: the user must name it so too, or its port
    found = re.match(r"(https?:)(//(?:\[[\da-f:.]+\]|[^/?#@:\[\s]+))(:\d+)?(?:/|$)", address, re.IGNORECASE)
    scheme, host, port = found.groups("") if found else ("", "", "")
    host = (scheme if scheme.lower() == "http:" and not port else "") + host + port
    return bool(host) and any(re.search(re.escape(host.lower()) + r"(?![\w.:-])", line.lower()) for line in own)


# What a package manager needs to start and to reach the network, and nothing that may be a secret of a registry.
_NEEDED_VARIABLE = re.compile(
    r"PATH|PATHEXT|SYSTEMROOT|SYSTEMDRIVE|WINDIR|COMSPEC|OS|TEMP|TMP|TMPDIR|LANG|LC_\w+|PROGRAM(?:FILES|DATA)\S*|PROCESSOR_ARCHITECTURE|NUMBER_OF_PROCESSORS"
    r"|(?:HTTPS?|NO|ALL)_PROXY|NODE_OPTIONS|NODE_EXTRA_CA_CERTS|SSL_CERT_(?:FILE|DIR)|COREPACK_(?:HOME|ROOT)|BUN_INSTALL|PNPM_HOME|(?:NVM|FNM|VOLTA|ASDF|MISE|NODENV)_\w+", re.IGNORECASE)


def _anonymous(work: Path) -> Dict[str, str]:
    """Variables that give the package manager an empty home folder: no credential of the user is there to be sent."""
    home = str(work / ".redevkit-home")
    corepack = os.environ.get("COREPACK_HOME") or str(Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "node" / "corepack")
    # Yarn 2 and later read the .yarnrc.yml of every parent folder, on Windows also that of the home folder
    copied = dict(re.findall(r"^\"(\w+)\": (\".*\")$", _data_of(work, ".yarnrc.yml"), re.M))
    return {**{name: home for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME")}, "COREPACK_HOME": corepack,
            "npm_config_userconfig": os.path.join(home, ".npmrc"), "npm_config_globalconfig": os.path.join(home, "npmrc"),
            "YARN_NPM_AUTH_TOKEN": json.loads(copied.get("npmAuthToken", '""')), "YARN_NPM_AUTH_IDENT": json.loads(copied.get("npmAuthIdent", '""'))}


def _copy_problem(root: Path, manager: str, work: Path) -> Optional[str]:
    """Why the audit cannot run in a copy at ``work``, None when it can."""
    if root == work or root in work.parents:
        return "the folder for temporary files is inside the project"
    try:
        json.loads(_data_of(root, "package.json") or "{}")
    except (ValueError, RecursionError):
        return "package.json is not valid JSON"
    for name in (name for name, owner in _LOCK_MANAGERS.items() if owner == manager):
        if re.search(r"^(?:<<<<<<<|>>>>>>>) ", _data_of(root, name), re.M):  # pnpm 11 and earlier would find nothing in it
            return f"{name} has the marks of a merge conflict: solve it and run this audit again"
    if manager == "bun" and re.search(r"^[ \t]*(?:\"?registry\"?[ \t]*=|\[install\.(?:registry|scopes))", _data_of(root, "bunfig.toml"), re.M):
        return "bunfig.toml names a registry, which this audit does not read"
    if manager == "yarn":  # Yarn 2 and later read the file of every parent; the one of the user is theirs
        for folder in work.parents:
            settings = _data_of(folder, ".yarnrc.yml") if folder != Path.home() else ""
            if "plugins" in settings or "\\" in settings:
                return f"{(folder / '.yarnrc.yml').as_posix()} may load plugins"
    return None


def _audit_error(data: Any) -> Optional[str]:
    if not isinstance(data, dict):
        return "unexpected output format"
    if data.get("error"):
        error = data["error"]
        detail = (error.get("summary") or error.get("message") or error.get("code") or data.get("message")) if isinstance(error, dict) else str(error)
        return str(detail).splitlines()[0] if detail else "failed"
    if data.get("type") == "error" and "data" in data:  # Yarn 1
        return (str(data["data"]).splitlines() or ["failed"])[0]
    return None


def _count_severities(severities: Iterable[Any]) -> Dict[str, int]:
    found = [str(item).lower() for item in severities]
    return {level: found.count(level) for level in _AUDIT_LEVELS}


def _audit_counts(command: Sequence[str], raw: str, returncode: Optional[int]) -> Tuple[Optional[Dict[str, int]], str]:
    """(vulnerabilities by severity, "") or (None, why the output holds no answer)."""
    try:
        documents = [json.loads(raw)]
    except json.JSONDecodeError:
        try:  # Yarn writes one JSON document per line
            documents = [json.loads(line) for line in raw.split("\n") if line.strip()]
        except json.JSONDecodeError:
            return None, f"output is not JSON (exit {returncode})"
    if list(command[:2]) == ["yarn", "npm"]:
        advisories = [item.get("children") for item in documents if isinstance(item, dict)]
        advisories = [item for item in advisories if isinstance(item, dict) and "Severity" in item]
        if advisories:  # Yarn 4; a deprecated package is listed too, and is no vulnerability
            return _count_severities(item["Severity"] for item in advisories if not str(item.get("ID", "")).endswith("(deprecation)")), ""
    if command[0] == "bun":  # the answer of the registry: {"package": [{"severity": "high", ...}]}
        data = documents[0]
        if len(documents) == 1 and isinstance(data, dict) and all(isinstance(item, list) for item in data.values()):
            entries = [entry for items in data.values() for entry in items]
            return _count_severities(entry.get("severity") for entry in entries if isinstance(entry, dict)), ""
        return None, _audit_error(data) or "unexpected output format"
    for data in documents:  # npm, pnpm, Yarn 2 and 3: one document; Yarn 1: the ``auditSummary`` line
        summary = data.get("data") if isinstance(data, dict) and data.get("type") == "auditSummary" else data.get("metadata") if isinstance(data, dict) else None
        counts = summary.get("vulnerabilities") if isinstance(summary, dict) else None
        if isinstance(counts, dict) and not _audit_error(data):
            if command[0] == "pnpm" and isinstance(data.get("advisories"), dict):  # the metadata still counts the ignored ones
                return _count_severities(item.get("severity") for item in data["advisories"].values() if isinstance(item, dict)), ""
            return {level: int(counts.get(level, 0) or 0) for level in _AUDIT_LEVELS}, ""
    return None, next(filter(None, map(_audit_error, documents)), "no vulnerability metadata in output")


def _dependency_audit(project: Path, result: Dict[str, Any], limit: float = NPM_AUDIT_TIMEOUT) -> None:
    """Known vulnerabilities, asked to the package manager whose lock file the project has.

    ``security_scan.py`` runs without a permission prompt, so no code of the project may run: see ``_audit_copy``.
    """
    project = project.resolve()
    manager = _node_manager(project)
    berry = manager == "yarn" and _is_berry_lock(project)
    command = _node_audit_command(manager, berry)
    label = f"{manager} audit"
    program = which(manager)
    # npm's own message says enough; for the others, name the command that answers.
    hint = "" if manager == "npm" else f"; run `{' '.join(item for item in command if item.startswith('--all') or item == '--recursive' or item[:1] != '-')}`"
    if not program:
        _skip(result, f"{label}: {manager} not found on PATH{hint}")
        return
    left_out = ""
    work = None
    try:
        work = Path(tempfile.mkdtemp(prefix="redevkit-dependencies-")).resolve()
        root = _lock_folder(project)
        reason = _copy_problem(root, manager, work)
        if not reason:
            keys = list(dict.fromkeys(_audit_copy(root, project, manager, work)))
            left_out = f" (not used: {', '.join(keys)} of the project, with an environment variable or a proxy)" if keys else ""
            environment, unset = _AUDIT_ENVIRONMENT, []
            unknown = [address for address in _named_registries(work, berry) if not _is_known_to_the_user(address)]
            if unknown and manager == "yarn" and not berry:  # it asks the public registry, and reads the .npmrc of every parent folder
                for name in (".npmrc", ".yarnrc"):
                    (work / name).unlink(missing_ok=True)
            elif unknown:
                left_out += f" (asked without your credentials: the project names {unknown[0]}, and your own configuration does not)"
                environment = {**_AUDIT_ENVIRONMENT, **_anonymous(work)}
                unset = [name for name in os.environ if not _NEEDED_VARIABLE.fullmatch(name)]
            folder = work / project.relative_to(root)
            deadline = time.monotonic() + limit
            if set(_REGISTRY_KEYS).intersection(keys):
                reason = "the project sets its registry in a form that this audit does not use, such as an environment variable"
            elif manager in ("yarn", "bun"):
                asked = run_external([program, "--version"], cwd=folder, timeout=limit, env=environment, unset=unset)
                if asked.timed_out:
                    reason = f"timed out after {limit:.0f}s while checking {manager} --version"
                else:
                    answer = ((asked.stdout or "").strip() or (asked.stderr or "").strip()).splitlines()
                    reason = _no_audit_command(manager, berry, answer[-1].strip() if answer else "")
            remaining = deadline - time.monotonic()
            if not reason and remaining < 1:
                reason = f"timed out after {limit:.0f}s"
        if reason:
            _skip(result, f"{label}: {reason}{'' if 'merge conflict' in reason else hint}")
            return
        proc = run_external([program, *command[1:]], cwd=folder, timeout=max(1.0, remaining), env=environment, unset=unset)
    except (OSError, RecursionError) as exc:
        _skip(result, f"{label}: could not run {manager} ({exc})")
        return
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
    if proc.timed_out:
        _skip(result, f"{label}: timed out after {limit:.0f}s{left_out}{hint}")
        return

    raw = (proc.stdout or "").strip()
    if not raw and manager == "yarn" and command[1] == "npm" and proc.returncode == 0:
        counts, reason = _count_severities([]), ""  # Yarn 2 and later: nothing to report
    else:
        raw = raw or (proc.stderr or "").strip()
        counts, reason = _audit_counts(command, raw, proc.returncode) if raw else (None, f"no output (exit {proc.returncode})")
        if counts is None and manager == "yarn" and (proc.stdout or "").strip() and (proc.stderr or "").strip():
            error = _audit_counts(command, (proc.stderr or "").strip(), proc.returncode)[1]  # Yarn 1: the error is there
            reason = reason if error.startswith(("no vulnerability", "output is not")) else error
    if counts is None:
        _skip(result, f"{label}: {reason}{left_out}{hint}")
        return
    result["npm_audit"] = counts
    for name, count in counts.items():
        if count:
            result["findings"].append({
                "type": label, "severity": "medium" if name == "moderate" else name,
                "message": f"{count} {name} dependency vulnerabilities.",
            })


# A package.json here is a sample or the input of a test: nobody installs it with the project.
_SAMPLE_PACKAGES = {"fixtures", "__fixtures__", "__tests__", "test", "tests", "testdata", "example", "examples", "sample", "samples", "demo", "demos",
                    "template", "templates", "third_party", "external"}


def _packages_apart(project: Path, path_filter: Optional[PathFilter]) -> Tuple[List[Path], List[Path], List[str]]:
    """The folders below ``project`` whose dependencies the audit of its root does not see (``frontend/`` beside
    ``backend/``): those with a lock file of their own, those without any, and the names of the samples with one."""
    ecosystem = next(item for item in DEPENDENCY_ECOSYSTEMS if item.key == "node")
    locked: List[Path] = []
    unlocked: List[Path] = []
    samples: List[str] = []
    for path in (path_filter or PathFilter(project)).walk(project):
        folder = path.parent
        if path.name != "package.json" or folder == project:
            continue
        if _SAMPLE_PACKAGES.intersection(folder.relative_to(project).parts):
            samples += [folder.relative_to(project).as_posix() + "/"] if lock_files(folder, folder, ecosystem.locks) and declares_dependencies(path) else []
            continue
        place, locks = find_locks(folder, folder, ecosystem.locks)
        workspace = _package_json(folder).get("workspaces") or (folder / "pnpm-workspace.yaml").is_file()
        if not declares_dependencies(path) and not workspace:
            continue
        if locks and place == folder:
            locked.append(folder)
        elif not locks and workspace_root(folder) == folder:
            unlocked.append(folder)
    return locked, unlocked, samples


def _audit_packages_apart(project: Path, path_filter: Optional[PathFilter], result: Dict[str, Any], stop: float) -> None:
    locked, unlocked, samples = _packages_apart(project, path_filter)
    if samples:
        result["samples_not_audited"] = samples
    for folder in locked:
        name, left = folder.relative_to(project).as_posix() + "/", stop - time.monotonic()
        if left < 1:
            _skip(result, f"{name}: its dependencies were not audited, the {NPM_AUDIT_TIMEOUT}s are over; run this audit on that folder")
            continue
        own = _new_result("dependency_scanner", "")
        _dependency_audit(folder, own, left)
        result["findings"] += [{**item, "file": name + "package.json", "message": f"{name}: {item['message']}"} for item in own["findings"]]
        result["skipped"] += [f"{name}: {reason}" for reason in own["skipped"]]
        if "npm_audit" in own:
            result.setdefault("npm_audit_folders", {})[name] = own["npm_audit"]
    if unlocked:
        names = ", ".join(folder.relative_to(project).as_posix() + "/" for folder in unlocked[:5])
        _skip(result, f"known vulnerabilities not checked, no lock file: {names}{f' and {len(unlocked) - 5} more' if len(unlocked) > 5 else ''}")


def scan_dependencies(project_path: str, path_filter: Optional[PathFilter] = None) -> Dict[str, Any]:
    """The manifests and lock files of the root, and the known vulnerabilities of every package that has a lock file."""
    project, stop = Path(project_path), time.monotonic() + NPM_AUDIT_TIMEOUT
    result = _new_result("dependency_scanner", "[OK] Supply chain checks passed")

    for ecosystem in DEPENDENCY_ECOSYSTEMS:  # the table and the rules shared with dependency_analyzer.py
        manifest = unlocked_manifest(project, ecosystem)
        if manifest:
            result["findings"].append({
                "type": "Missing lock file",
                "severity": "high",
                "ecosystem": ecosystem.key,
                "message": f"{ecosystem.key}: no supported lock file for {manifest}.",
            })

    if (project / "package.json").exists() or (project / "pnpm-lock.yaml").is_file():  # pnpm needs no manifest in the root of a workspace
        # A workspace root may declare nothing: its lock file holds what the packages declare.
        workspace = _package_json(project).get("workspaces") or (project / "pnpm-workspace.yaml").is_file()
        if declares_dependencies(project / "package.json") or workspace:
            _dependency_audit(project, result)
        else:
            result["npm_audit"] = "not_applicable (no dependencies)"
    _audit_packages_apart(project, path_filter, result, stop)

    if result["findings"]:
        result["status"] = "[!] Dependency risks found"
    elif result.get("skipped"):
        result["status"] = "[OK] No risk in what was checked: see SKIPPED"
    return result


def _lines(text: str) -> List[str]:
    """Lines of ``text`` split at "\\n" only, the break every line number here counts.

    ``str.splitlines`` also breaks at \\x0c, \\x1c-\\x1e, \\x85, \\u2028 and \\u2029: one of them in a
    file shifted every later line (an allow marker read on the wrong line, a sanitized
    ``dangerouslySetInnerHTML`` mixed up with a raw one).
    """
    lines = text.splitlines()
    if len(lines) == text.count("\n") + (bool(text) and not text.endswith("\n")):
        return lines  # no other line break in the text: the same lines
    return text.split("\n")


_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,2000}\.(eyJ[A-Za-z0-9_-]{8,4000})\.[A-Za-z0-9_-]+")


def _supabase_role(payload: str) -> str:
    """The role of an API key of Supabase, from the payload of its JWT; "" for every other token."""
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, RecursionError):  # not base64, not UTF-8, not JSON, or a thousand lists inside one another
        return ""
    issued = isinstance(data, dict) and str(data.get("iss", "")).startswith("supabase")
    return str(data.get("role", "")) if issued else ""


def _bearer_severity(content: str, match: "re.Match[str]") -> str:
    """"critical" for a token, "medium" for words where a token goes, "" for the word "bearer" in a phrase."""
    token = match.group(0).split(None, 1)[1]
    if re.search(r"\d", token) or _is_random_letters(token):
        return "critical"
    opening, after = content[match.start() - 1:match.start()], content[match.end():match.end() + 1]
    return "medium" if opening and opening in "\"'`" and opening == after else ""


def _is_browser_key(content: str, start: int, end: int, key: str) -> bool:
    """A Google key that is sent to the browser: its name says so (Maps), or it stands in a Firebase configuration."""
    return _GOOGLE_BROWSER_KEY.search(content, start, end) is not None and (
        _BROWSER_KEY_NAME.search(key) is not None or _FIREBASE_CONFIG.search(content, max(0, start - 300), end + 300) is not None)


def scan_secrets(project_path: str, path_filter: Optional[PathFilter] = None,
                 spans: Optional[List[Optional[Tuple[int, int]]]] = None) -> Dict[str, Any]:
    """``spans``: filled with the columns of each finding on its line (None over several lines), for Gitleaks."""
    project = Path(project_path).resolve()
    result = _new_result("secret_scanner", "[OK] No secrets detected")
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

    for path in _iter_files(project, CODE_EXTENSIONS | CONFIG_EXTENSIONS, path_filter, _is_secret_file):
        result["scanned_files"] += 1
        key_file = _is_key_file(path)
        try:
            content = _key_file_source(path) if key_file else _read_source(path)
        except OSError:
            _unreadable(result, _relative(path, project))
            continue
        lines = _lines(content)
        line_starts = _line_starts(content)
        accepted: Dict[int, bool] = {}  # line -> has an allow marker; a line may hold thousands of secrets
        rel = _relative(path, project)
        candidates: List[Tuple[int, int, str, str, str]] = []
        lowered = _lowered(content)
        for words, pattern, secret_type, severity in SECRET_PATTERNS:
            if key_file and secret_type != "Private Key":
                continue
            for match in _compile_cached(pattern, re.IGNORECASE).finditer(content) if any(word in lowered for word in words) else ():
                matched = match.group(0)
                password = match.groupdict().get("password")
                if _is_placeholder(matched) or (password and _is_unset_password(password)):
                    continue
                if (secret_type == "Private Key" and _HEADER_ALONE.match(content, match.end())
                        and _HEADER_LOOKUP.search(content, max(0, match.start() - 120), match.start())):
                    continue
                grade = _bearer_severity(content, match) if secret_type == "Bearer Token" else severity
                if password and password.isalpha() and _EXAMPLE_FILE.search(path.name):
                    grade = "medium"  # user:password@localhost in .env.example: what nearly every project writes there
                if grade:
                    candidates.append((match.start(), match.end(), secret_type, grade, _redact(matched)))
        for prefix, token, secret_type, severity in () if key_file else TOKEN_PATTERNS:
            for match in token.finditer(content) if prefix in content else ():
                if not _is_placeholder(match.group(0)) and not _MASKED_TOKEN.search(match.group(0)):
                    candidates.append((match.start(), match.end(), secret_type, severity, _redact(match.group(0))))
        for start, end, key, weak in () if key_file else _named_secrets(content, path, rel):
            secret_type, severity = _secret_kind(key)
            if weak or _is_browser_key(content, start, end, key):
                severity = "medium"  # shown, but a development default does not fail the default gate
            candidates.append((start, end, secret_type, severity, f"{key[-40:]}: <redacted>"))

        # The two JWT keys of Supabase: ``anon`` is public by design (the browser sends it), ``service_role`` skips every access rule.
        public = []
        for match in _JWT.finditer(content) if "eyJ" in content and not key_file else ():
            role = _supabase_role(match.group(1))
            if role == "anon":
                public.append(match.span())
            elif role == "service_role":
                candidates.append((*match.span(), "Supabase Secret Key", "critical", _redact(match.group(0))))
        if public:
            candidates = [item for item in candidates if not any(start < item[1] and item[0] < end for start, end in public)]

        # One secret found by two rules is one finding: the most severe, then the most specific.
        candidates.sort(key=lambda item: -SEVERITY_RANK[item[3]])
        reported: List[Tuple[int, int]] = []  # sorted and disjoint, so only the two neighbours can overlap
        for start, end, secret_type, severity, preview in candidates:
            place = bisect.bisect(reported, (start, end))
            if any(start < other_end and other_start < end for other_start, other_end in reported[max(0, place - 1):place + 1]):
                continue
            line = bisect.bisect_right(line_starts, start)
            last_line = bisect.bisect_left(line_starts, end, line)
            for number in range(line, last_line + 1):
                if number not in accepted:
                    accepted[number] = ALLOW_MARKER.search(lines[number - 1]) is not None
            if any(accepted[number] for number in range(line, last_line + 1)):
                continue
            reported.insert(place, (start, end))
            result["findings"].append({
                "file": rel, "line": line, "type": secret_type, "severity": severity, "preview": preview,
            })
            if spans is not None:
                spans.append((start - line_starts[line - 1], end - line_starts[line - 1]) if last_line == line else None)
            counts[severity] += 1

    _grade_secrets(result, counts)
    return result


def _grade_secrets(result: Dict[str, Any], counts: Dict[str, int]) -> None:
    result["by_severity"] = counts
    if counts["critical"]:
        result["status"] = "[!!] CRITICAL: Potential secrets exposed"
    elif counts["high"]:
        result["status"] = "[!] HIGH: Potential secrets found"
    elif sum(counts.values()):
        result["status"] = "[?] Potential secrets need review"


# ``def exec``, ``async def eval``, ``def self.exec``, ``function exec``, ``function &exec``.
_DEFINED_BEFORE = re.compile(r"\b(?:def|function)\b\s*(?:self\.|\*|&)?\s*$")
_MEMBER_MODIFIERS = re.compile(r"[ \t]*(?:(?:public|private|protected|static|abstract|async|override|declare|get|set)[ \t]+)*")
_TYPED_PARAMETER = re.compile(r"\s*(?:\.\.\.)?\w+\s*\??\s*:")
_BODY_AFTER = re.compile(r"[ \t]*\{")
_RETURN_TYPE_AFTER = re.compile(r"[ \t]*:[ \t]*[\w<>\[\]|&., ]+(?:\{[^{}\n]*\}[\w<>\[\]|&., ]*)?(?:;|\{[^\n]*)?[ \t]*(?:\n|$)")
_EXPRESSION_BEFORE = re.compile(r"(?:\?|\b(?:await|return|typeof|void|new|throw|yield))\s*$")
_READ_BEFORE = re.compile(r"[?.!&|=]\s*$")
_SAFE_YAML_LOADER =re.compile(r"\bC?(?:Safe|Base)Loader\b")
_PLAIN_STRING = r"[bBuUrR]{0,2}(?:\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
# os.system("clear"), os.system("cls" if os.name == "nt" else "clear"): nothing to inject into.
_CONSTANT_ARGUMENT = re.compile(
    r"\s*" + _PLAIN_STRING + r"(?:\s*if\s+[\w.]+(?:\(\))?\s*==\s*" + _PLAIN_STRING + r"\s*else\s*" + _PLAIN_STRING + r")?\s*[,)]")


def _python_names(code: str) -> Dict[str, str]:
    """Rule name -> pattern of the calls that reach its functions by an imported or a renamed name."""
    names: Dict[str, set] = {}
    for module, imported in _PYTHON_FROM.findall(code):
        rule, functions = _PYTHON_RULES[module.lower().lstrip("_c")]
        for name, alias in _PYTHON_IMPORTED.findall(imported.replace("\\", " ")):
            if functions.fullmatch(name):
                names.setdefault(rule, set()).add(re.escape(alias or name))
    for module, alias in _PYTHON_IMPORT_AS.findall(code):
        rule, functions = _PYTHON_RULES[module.lower().lstrip("_c")]
        names.setdefault(rule, set()).add(re.escape(alias) + r"\s*\.\s*(?:" + functions.pattern + ")")
    return {rule: r"(?-i:(?<![\w.])(?:" + "|".join(sorted(calls)) + r")\s*\()" for rule, calls in names.items()}


def _is_other_use(name: str, code: str, source: str, start: int, end: int, suffix: str) -> bool:
    """True when the text at ``start:end`` looks like the rule ``name`` and is something else.

    ``code`` has no comments and no strings, ``source`` keeps the strings; both have the same offsets.
    ``end`` is the index after the "(" of a call.
    """
    if name in {"eval() usage", "exec() usage"}:
        line_start = code.rfind("\n", 0, start) + 1
        if _DEFINED_BEFORE.search(code, max(line_start, start - 60), start):
            return True
        if name == "exec() usage" and suffix == ".php" and _PHP_CONSTANT_ARGUMENT.match(source, end):
            return True  # exec('git rev-parse HEAD', $lines): as system() with a constant command
        if name == "exec() usage" and suffix == ".php" and _php_shell_escaped(source[end:_first_argument_end(code, end - 1)]):
            return True  # exec("ls " . escapeshellarg($d), $lines): as system()
        if suffix not in _JS_SUFFIXES:
            return False
        if name == "exec() usage" and "child_process" in source and _JS_CONSTANT_ARGUMENT.match(source, end):
            return True  # const { exec } = require("child_process"); exec("git rev-parse HEAD", cb)
        close = _closing_parenthesis(code, end - 1)
        if _TYPED_PARAMETER.match(source, end) or _BODY_AFTER.match(code, close):
            return True  # exec(sql: string): void;   exec(sql) {
        # exec(): Promise<void>;   JavaScript has no return types, and after "?" it is a branch: cond ?\n exec(x) : y;
        return (suffix not in {".js", ".mjs", ".cjs", ".jsx"} and not _EXPRESSION_BEFORE.search(code[max(0, start - 200):start])
                and _MEMBER_MODIFIERS.fullmatch(code, line_start, start) is not None
                and _RETURN_TYPE_AFTER.match(code, close) is not None)
    if name == "SSL verification disabled":
        # strict ? !!options.rejectUnauthorized : false   reads the option
        return ":" in code[start:end] and _READ_BEFORE.search(code[max(0, start - 200):start]) is not None
    if name in {"v-html", "{@html}"}:
        return _sanitized_directive(source, end)
    if name in _HTML_SINKS:
        if name == "insertAdjacentHTML":  # insertAdjacentHTML("beforeend", html): the text is the second argument
            position = re.compile(r"\s*" + _JS_PLAIN_LITERAL + r"\s*,").match(source, end)
            if position is None:
                return False
            end = position.end()
        return _safe_html_value(code, source, end)
    if name in {"os.system usage", "pickle usage", "yaml.load usage"} and _DEFINED_BEFORE.search(code, max(0, start - 60), start):
        return True  # def load(path): in a file that imports another load
    if name == "os.system usage":
        return _CONSTANT_ARGUMENT.match(source, end) is not None
    if name == "yaml.load usage":
        if _SAFE_YAML_LOADER.search(code, end, _closing_parenthesis(code, end - 1)):
            return True
        # ruamel.yaml: ``yaml = YAML(); yaml.load(f)`` builds no arbitrary object.
        return re.search(r"\bruamel\b", code) is not None and re.search(r"^\s*import\s+yaml\b", code, re.MULTILINE) is None
    return False


_BRACKET = re.compile(r"[()\[\]{};]")


_CAPITALS = re.compile(r"(?<![\w$.])[A-Z][A-Z0-9_]*(?![\w$])")


def _named_constants(source: str, code: str) -> set:
    """Names of the constant strings of a file that nothing else in it has: no variable, no parameter, no assignment."""
    names = set(_JS_NAMED_CONSTANT.findall(source))
    uses: Dict[str, List["re.Match[str]"]] = {name: [] for name in names}
    for use in _CAPITALS.finditer(code) if names else ():
        if use.group(0) in names:
            uses[use.group(0)].append(use)
    return {name for name in names if len(uses[name]) <= 50 and _is_declared_once(uses[name], code)}


def _is_declared_once(uses: List["re.Match[str]"], code: str) -> bool:
    declared = 0
    for use in uses:
        if re.compile(r"\s*(?:\?\s*)?(?::[^=;(){}\n]{0,100})?(?:[-+*/%&|?^<>]{1,3})?=(?!=)").match(code, use.end()):
            declared += 1  # NAME = ..., NAME: string = ..., NAME += ..., NAME => ...
            continue
        depth = 0
        for bracket in _BRACKET.finditer(code, use.end(), use.end() + 500):
            depth += {"(": 1, "[": 1, "{": 1, ";": 0}.get(bracket.group(0), -1)
            if bracket.group(0) == ";" and depth == 0:
                break
            if depth < 0 and bracket.group(0) == "]" and not re.compile(r"\s*=(?!=)").match(code, bracket.end()):
                depth = 0  # an item of a list, itself read by what closes around it; [NAME] = ... gives it a value
                continue
            if depth < 0:  # what holds the name closes: a list of parameters goes before "=>", "{" or a type
                if bracket.group(0) != ")" or re.compile(r"\s*(?:=>|\{|:)").match(code, bracket.end()):
                    return False
                break
    return declared == 1


def _child_process_calls(code: str, source: str) -> List[Tuple[int, str]]:
    """(start, rule name) of the calls of ``child_process`` that run a variable command in a shell."""
    if "child_process" not in source:
        return []
    found = [(match.start(), match.end()) for match in _CHILD_PROCESS_INLINE.finditer(source) if code[match.start()] != " "]
    objects = {match.group(1) or match.group(2) for match in _CHILD_PROCESS_NAME.finditer(source)}
    parts = _CHILD_PROCESS_PARTS.findall(source)
    calls: List[Tuple[int, str]] = []
    loaded = _CHILD_PROCESS_LOADED.search(source) is not None
    if loaded:
        # A bare ``exec(`` is the finding "exec() usage" already.
        functions = {name for part in parts for name in _EXEC_RENAMED.findall(part)} | {"execSync"}
        for match in _EXEC_PROMISIFIED.finditer(source):
            if match.group(2) == "exec" or match.group(2) in functions:
                if match.group(1):
                    functions.add(match.group(1))
                elif match.group(3) and code[match.start()] != " ":
                    found.append((match.start(), match.end()))
        names = [re.escape(name) for name in sorted(functions - {"exec"})] + [re.escape(name) + r"\s*\.\s*exec(?:Sync)?" for name in sorted(objects)]
        found += [(match.start(), match.end()) for match in re.finditer(r"(?<![\w$.])(?:" + "|".join(names) + r")\s*\(", code)]
    constants = _named_constants(source, code) if found else set()
    for start, end in found:
        name = _JS_NAME_ARGUMENT.match(source, end)
        if not _JS_CONSTANT_ARGUMENT.match(source, end) and not (name and name.group(1) in constants):
            calls.append((start, "child_process.exec"))
    spawned = list(_SPAWN.finditer(code)) if loaded else []
    if spawned and not found:
        constants = _named_constants(source, code)
    for match in spawned:
        close = _closing_parenthesis(code, match.end() - 1, _CALL_LENGTH)
        first = _first_argument_end(code, match.end() - 1)
        command = _JS_SHELL_COMMAND.search(source, first, close) if _JS_SHELL_PROGRAM.search(source, match.end(), first) else None
        if command:
            name = _JS_NAME_ARGUMENT.match(source, command.end())
            if not _JS_CONSTANT_ITEM.match(source, command.end()) and not (name and name.group(1) in constants):
                calls.append((match.start(), "child_process shell command"))
                continue
        option = _SHELL_OPTION.search(code, match.end(), close)
        options = code.rfind("{", match.end(), option.start()) if option else -1
        if options != -1 and (re.search(r"[A-Za-z_$]", code[match.end():options]) or "${" in source[match.end():options]):
            calls.append((match.start(), "child_process shell: true"))
    return calls


def _is_python_constant(source: str, position: int) -> bool:
    """True when the item of a list at ``position`` is constant text, or a name in capitals."""
    if _PY_CONSTANT_ITEM.match(source, position):
        return True
    for _ in range(50):
        literal = _LITERAL_JOINED.match(source, position)
        if literal is None or "f" in literal.group(0).lower() or literal.group("q") == "`":
            return False
        end = _literal_end(source, literal.start("q"), literal.group("q"))
        if end == -1:
            return False
        position = _SPACE.match(source, end).end()  # type: ignore[union-attr]
        if source[position:position + 1] in tuple(",])"):
            return True
    return False


def _subprocess_calls(code: str, source: str) -> List[Tuple[int, str]]:
    """The same for Python: ``shell=True`` under any name of the function, and ``getoutput``."""
    calls: List[Tuple[int, str]] = []
    asynchronous = [(match.start(), "asyncio subprocess shell") for match in _ASYNC_SHELL.finditer(code)
                    if not _CONSTANT_ARGUMENT.match(source, match.end())
                    and not _DEFINED_BEFORE.search(code, max(0, match.start() - 60), match.start())]
    if not _IMPORTS_SUBPROCESS.search(code):
        return asynchronous
    for match in _SHELL_TRUE.finditer(code):
        depth = 0
        for parenthesis in reversed(list(_PARENTHESIS.finditer(code, max(0, match.start() - _CALL_LENGTH), match.start()))):
            depth += 1 if parenthesis.group(0) == "(" else -1
            if depth == 1:
                callee = _CALLEE.search(code, max(0, parenthesis.start() - 200), parenthesis.start())
                if callee and not _DEFINED_BEFORE.search(code, max(0, callee.start() - 60), callee.start()):
                    calls.append((callee.start(), "subprocess shell=True"))
                break
    calls += asynchronous
    calls += [(match.start(), "subprocess shell command") for match in _PY_SHELL_ARGUMENT.finditer(source)
              if code[match.start()] != " " and not _is_python_constant(source, match.end())]
    calls += [(match.start(), "subprocess.getoutput") for match in _GETOUTPUT.finditer(code)
              if not _CONSTANT_ARGUMENT.match(source, match.end())
              and not _DEFINED_BEFORE.search(code, max(0, match.start() - 60), match.start())]
    return calls


_PHP_SHELL = re.compile(r"(?<![\w$>:\\])\\?(?:system|shell_exec|passthru|popen|proc_open)\s*(?=\()", re.IGNORECASE)
_PHP_ESCAPED_LIST = re.compile(r"\barray_map\s*\(\s*[\"']escapeshellarg[\"']\s*,\s*\$\w+(?:->\w+)?\s*\)", re.IGNORECASE)
# What may stand beside an escaped argument: text, a constant, and the functions that only put text together.
_PHP_SHELL_TEXT = re.compile(r"(?:\s|[.,()\[\]\"'\\]|\b[A-Z][A-Z0-9_]*\b(?!\s*\()|\b(?:sprintf|implode|join)\s*(?=\())*")
_PHP_SHELL_PROGRAM = re.compile(
    r"[\s(]*(?:(?:\"\s*\"|'\s*')\s*\.\s*)*(?:sprintf\s*\(\s*[\"']\s*[\"']?%(?:1\$)?s[^\"']*[\"']\s*,\s*)?(?:escapeshellarg\s*\([^()\n]*\$|(?:implode|join)\s*\([^$\n]*\barray_map\s*\()", re.IGNORECASE)
_PHP_SHELL_ESCAPE = re.compile(r"\bescapeshell(?:arg|cmd)\s*\(", re.IGNORECASE)
_RUBY_SHELL = re.compile(
    r"(?<![\w.@$:])(?:Kernel\.|IO\.|Open3\.|Process\.)?(?:system|popen[23]?e?|capture2e?|capture3|spawn)(?:\s*\(\s*|[ \t]+)(?=[\"']|params\[|request\.)")
_RUBY_PERCENT_X = re.compile(  # %x(ls #{dir})
    r"(?<![\w)\]])%x(?:\((?:#\{[^{}\n]*\}|#(?!\{)|[^()#])*\)|\[(?:#\{[^{}\n]*\}|#(?!\{)|[^\[\]#])*\]"
    r"|\{(?:#\{[^{}\n]*\}|#(?!\{)|[^{}#])*\}|(?P<mark>[|!/])[^\n]*?(?P=mark))")
_RUBY_HOLE = re.compile(r"#\{(?!\s*(?:Shellwords\.|[\w.@]+\.shellescape\b))")
_SHELL_LITERAL = r"(?:\"(?:[^\"\\\n]|\\.)*\"|`[^`]{0,5000}`)"  # Go, Java: a constant command may be joined over lines
_SHELL_ARGUMENT = re.compile(r"\"(?:/bin/|/usr/bin/)?(?:ba|z)?sh\"\s*,\s*\"-l?c\"\s*,(?!\s*" + _SHELL_LITERAL + r"(?:\s*\+\s*" + _SHELL_LITERAL + r")*\s*[,)}])")
# What a Ruby string is joined to: "ls " + dir, "ls %s" % dir. A name in capitals is a constant.
_RUBY_LITERAL = re.compile(r"\"(?:#\{[^{}\n]*\}|#(?!\{)|[^\"\\#]|\\.)*\"|'(?:[^'\\]|\\.)*'", re.DOTALL)
_RUBY_JOIN = re.compile(r"\s*(?:\+|<<|%(?!\w)|\\\r?\n)\s*")
_RUBY_OPERAND = re.compile(r"(?=[A-Za-z_@$:\[(])(?:[\w.:@$!?&]|\([^()\n]*\)|\[[^\[\]\n]*\])+")
_RUBY_SHELL_SAFE = re.compile(r"\bShellwords\.|\.shell(?:escape|join)\b|\.to_[if]\b")
_RUBY_CONSTANT = re.compile(r"(?:::)?[A-Z]\w*(?:::[A-Z]\w*)*")
_JAVA_RUNTIME = re.compile(r"\bRuntime\s+(\w+)\s*[=;,)]")
_JAVA_REQUEST = re.compile(r"\.\s*(?:getParameter(?:Values)?|getHeader|getQueryString|getPathInfo)\s*\(")
_JAVA_EXEC = re.compile(r"\bgetRuntime\s*\(\s*\)\s*\.\s*exec\s*(?=\()|\b(?:runtime|rt)\s*\.\s*exec\s*(?=\()")


def _first_argument_end(code: str, start: int) -> int:
    """Index of the "," after the first argument of the call whose "(" is at ``start``, or of its ")"."""
    depth, stop = 0, min(len(code), start + _CALL_LENGTH)
    for match in re.compile(r"[()\[\]{},]").finditer(code, start, stop):
        if match.group() != ",":
            depth += 1 if match.group() in "([{" else -1
        if depth == 0 or (depth == 1 and match.group() == ","):
            return match.start()
    return stop


def _ruby_chain(text: str, start: int) -> List[str]:
    """The strings (with their quotes) and the other operands of the Ruby expression that starts at ``start``, in order."""
    pieces: List[str] = []
    position = start
    for _ in range(50):
        limit = position + _ARGUMENTS_LENGTH
        piece = _RUBY_LITERAL.match(text, position, limit) or _RUBY_OPERAND.match(text, position, limit)
        if piece is None:
            break
        pieces.append(piece.group(0))
        join = _RUBY_JOIN.match(text, piece.end())
        if join is None:
            break
        position = join.end()
    return pieces


def _without_shell_escapes(argument: str) -> str:
    argument = _PHP_ESCAPED_LIST.sub("", argument)
    escape = _PHP_SHELL_ESCAPE.search(argument)
    for _ in range(20):
        if escape is None:
            break
        argument = argument[:escape.start()] + argument[_closing_parenthesis(argument, escape.end() - 1):]
        escape = _PHP_SHELL_ESCAPE.search(argument)
    return argument


def _php_shell_variable(argument: str) -> bool:
    """True when the command line ``argument`` of PHP receives a variable that ``escapeshellarg`` does not cover."""
    return re.search(r"(?<!\\)\$[A-Za-z_]", re.sub(r"'(?:[^'\\]|\\.)*'", "''", _without_shell_escapes(argument))) is not None


def _php_shell_escaped(argument: str) -> bool:
    """True when every value of the command line ``argument`` is an argument that ``escapeshellarg`` covers, and there is one.

    ``escapeshellcmd`` lets a value add options to the command, and a variable in the first word is the program itself.
    """
    rest = _without_shell_escapes(argument)
    if rest == argument or _php_shell_variable(argument) or re.search(r"\bescapeshellcmd\b", argument, re.IGNORECASE) or _PHP_SHELL_PROGRAM.match(argument):
        return False
    return _PHP_SHELL_TEXT.fullmatch(re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "", rest)) is not None


def _shell_calls(text: str, code: str, source: str, suffix: str) -> List[Tuple[int, str]]:
    """The same for PHP, Ruby, Go and Java: a command line that receives a variable. A constant one is no finding."""
    calls: List[Tuple[int, str]] = []
    if suffix in {".php", ".rb"}:
        literals: List[Tuple[int, int, bool]] = []
        if "`" in source:
            _generic_views(source, suffix, literals)
        for start, end, _interpolates in literals:
            if source[start] == "`" and (_PHP_VARIABLE if suffix == ".php" else _RUBY_HOLE).search(source, start, end):
                calls.append((start, "shell command (backticks)"))
    if suffix == ".php":
        for match in _PHP_SHELL.finditer(code):
            if _DEFINED_BEFORE.search(code, max(0, match.start() - 60), match.start()):
                continue
            argument = source[match.end() + 1:_first_argument_end(code, match.end())]
            if match.group().strip().lower().endswith("proc_open") and re.match(r"\s*(?:\[|array\s*\()", argument, re.IGNORECASE):
                continue  # a list of arguments runs without a shell
            if _php_shell_variable(argument):
                calls.append((match.start(), "shell command"))
    elif suffix == ".rb":
        for match in _RUBY_SHELL.finditer(source):
            if code[match.start()] != source[match.start()]:
                continue  # inside a string
            if source[match.end()] == '"' and _RUBY_HOLE.search(source, match.end(), _REST_OF_STRING['"'].match(source, match.end() + 1).end()):  # type: ignore[union-attr]
                calls.append((match.start(), "shell command"))
                continue
            if any(_RUBY_HOLE.search(piece) if piece[0] == '"' else
                   piece[0] != "'" and not _RUBY_SHELL_SAFE.search(piece) and not _RUBY_CONSTANT.fullmatch(piece)
                   for piece in _ruby_chain(source, match.end())):
                calls.append((match.start(), "shell command"))
        for match in _RUBY_PERCENT_X.finditer(text):  # the views read its "#{" as a comment
            if code[match.start()] == "%" and _RUBY_HOLE.search(match.group(0)):
                calls.append((match.start(), "shell command (%x)"))
    else:
        calls += [(match.start(), "shell command") for match in _SHELL_ARGUMENT.finditer(source)]
    if suffix == ".java":
        runtimes = [re.escape(name) for name in sorted(set(_JAVA_RUNTIME.findall(code)))]
        named = re.compile(r"\b(?:" + "|".join(runtimes) + r")\s*\.\s*exec\s*(?=\()").finditer(code) if runtimes else ()
        for match in {match.end(): match for match in itertools.chain(_JAVA_EXEC.finditer(code), named)}.values():
            argument = code[match.end():_closing_parenthesis(code, match.end())]
            if _JAVA_REQUEST.search(code, match.end(), _first_argument_end(code, match.end())) and not re.match(r"\(\s*new\s+String\b", argument):
                calls.append((match.start(), "Runtime.exec"))  # the request gives the command
            elif re.search(r"\+\s*[A-Za-z_]|[A-Za-z_\])]\s*\+|\bString\s*\.\s*format\s*\(|\.\s*formatted\s*\(", argument):
                calls.append((match.start(), "Runtime.exec"))
    return calls


_SNIPPET_LENGTH = 120
_SQL_EVIDENCE = re.compile(r"\b(?:select|insert|update|delete|from|where|into)\b", re.IGNORECASE)
# The value a query compares with (or gives to) a column of a secret name, and the values of an INSERT that has one.
# ``'" + name + "'`` and ``'{name}'`` are the evidence, not a value.
# A literal that opens with ``\'`` ends with it; in one that opens with ``'`` it is an escaped quote.
_NO_HOLE = r"(?![\"'`]|\$[{A-Za-z_]|#?\{|%[sdv(])"
_SQL_VALUE = r"(?:\\'" + _NO_HOLE + r"(?:\\[^'\n]|[^'\"\\\n])+(?:\\?'|$)|'" + _NO_HOLE + r"(?:\\[^\n]|[^'\"\\\n])+(?:'|$))"
# Between double quotes only one word: ``password = " + x + "`` is the end of a string and the start of another.
_SQL_WORD = r"\\?\"(?!\$|#?\{|%[sdv(])[^\s\"'`+\\]+\\?\""
_SQL_SECRET_VALUE = re.compile(
    r"((?:(?:pass|pwd|(?<![a-z])pw|senha|secret|credential|token|api_?key)\w*[`\"\]]?\s*(?:=|<>|!=|\blike\b)|\bidentified\s+by|\bpassword(?=\s*\\?'))\s*)(?:" + _SQL_VALUE + "|" + _SQL_WORD + ")", re.IGNORECASE)
# Every literal of VALUES in its turn: a search for values alone took the quote that closes '$name' for one that opens.
_SQL_LITERAL = re.compile(r"\\'((?:\\[^'\n]|[^'\\\n])*)(?:\\?'|$)|'((?:\\[^\n]|[^'\\\n])*)(?:'|$)")
_SQL_HOLE_FIRST = re.compile(r"[\"'`]|\$[{A-Za-z_]|#?\{|%[sdv(]")
_SQL_SECRET_INSERT = re.compile(r"\binsert\b[^()]*\([^()]*(?:pass|pwd|(?<![a-z])pw|senha|secret|token|api_?key)[^()]*\)\s*values\b", re.IGNORECASE)
_FLAG_EVIDENCE = re.compile(r"^[\"'`]?(?:--insecure|NODE_TLS_REJECT_UNAUTHORIZED)[\"'`]?$")  # the flag alone, nothing beside it
_QUOTED_TEXT = re.compile(r"([\"'`])((?:\\.|(?!\1).)*)(?:\1|$)")


# pgp_sym_decrypt(v, 'key'), AES_ENCRYPT('v', 'key'); dblink('host=x password=y').
_SQL_CIPHER_CALL = re.compile(r"\b(?:pgp_sym_(?:en|de)crypt\w*|aes_(?:en|de)crypt)\s*\([^()\n]*", re.IGNORECASE)
_SNIPPET_CONNECTION = re.compile(r"\b(?:host|hostaddr|dbname|user|port)=[^\s'\"]", re.IGNORECASE)
_SNIPPET_PASSWORD = re.compile(r"(\bpassword=)(?!\$|#?\{|%[sdv(])[^\s'\"]+", re.IGNORECASE)


def _masked_sql_literal(match: "re.Match[str]") -> str:
    """``'<redacted>'``, but the literal itself when it is empty or starts with a hole (``'$name'``)."""
    value = match.group(1) or match.group(2)
    return match.group(0) if not value or _SQL_HOLE_FIRST.match(value) else "'<redacted>'"


def _snippet(original: str, source: str, code: str, evidence: Optional["re.Pattern[str]"]) -> str:
    """The line of a finding, cut at 120 characters, without its comments and with its strings masked.

    A string next to a dangerous call may be a credential (``auth=("user", "...")``), and the snippet goes
    to the reports. ``source`` and ``code`` are the same line without comments, and without comments and
    strings: where they differ is a string. A string of up to three characters stays, and so does one that
    matches ``evidence`` (the SQL text without the value of a password, the flag).
    """
    begin = len(original) - len(original.lstrip())
    stop = min(begin + _SNIPPET_LENGTH, len(original), len(source), len(code))
    pieces: List[str] = []
    index = begin
    while index < stop:
        if source[index] == code[index]:
            if source[index] == original[index]:
                pieces.append(original[index])
            index += 1
            continue
        end = last = index
        while end < stop and (source[end] != code[end] or source[end].isspace()):
            if source[end] != code[end]:
                last = end
            end += 1
        text = source[index:last + 1]
        keep = len(text) <= 5 or (evidence is not None and evidence.search(text))
        pieces.append(text if keep else "<redacted>")
        index = last + 1
    line = "".join(pieces).strip()
    if evidence is _SQL_EVIDENCE:
        line = _SQL_SECRET_VALUE.sub(r"\1'<redacted>'", line)
        line = _SQL_CIPHER_CALL.sub(lambda call: _SQL_LITERAL.sub(_masked_sql_literal, call.group()), line)
        if _SNIPPET_CONNECTION.search(line):
            line = _SNIPPET_PASSWORD.sub(r"\1<redacted>", line)
        insert = _SQL_SECRET_INSERT.search(line)
        return line if insert is None else line[:insert.end()] + _SQL_LITERAL.sub(_masked_sql_literal, line[insert.end():])
    if evidence is not None:
        return line
    # A file the tokenizer could not read to its end still has its strings here.
    return _QUOTED_TEXT.sub(lambda m: m.group(0) if len(m.group(2)) < 4 else "<redacted>", line)


def _accept_reviewed(finding: Dict[str, Any], line_number: int, views: Tuple[List[str], ...]) -> None:
    """``redevkit: allow-pattern (reason)`` on the line: the finding stays, as "low"."""
    if 0 < line_number <= len(views[0]):
        # In a comment only: the same text in a string is data.
        marker = ALLOW_PATTERN.search(views[0][line_number - 1])
        if marker and not ALLOW_PATTERN.search(views[1][line_number - 1]):
            finding.update(severity="low", accepted=marker.group(1).strip(), severity_before=finding["severity"])


def _grade_patterns(result: Dict[str, Any]) -> None:
    by_category: Dict[str, int] = {}
    for finding in result["findings"]:
        by_category[finding["category"]] = by_category.get(finding["category"], 0) + 1
    result["by_category"] = by_category
    critical = sum(f["severity"] == "critical" for f in result["findings"])
    high = sum(f["severity"] == "high" for f in result["findings"])
    if critical:
        result["status"] = f"[!!] CRITICAL: {critical} dangerous pattern(s)"
    elif high:
        result["status"] = f"[!] HIGH: {high} risky pattern(s)"
    elif result["findings"]:
        result["status"] = "[?] Patterns need review"


def scan_code_patterns(project_path: str, path_filter: Optional[PathFilter] = None) -> Dict[str, Any]:
    project = Path(project_path).resolve()
    result = _new_result("pattern_scanner", "[OK] No dangerous patterns")

    def record(path: Path, line_number: int, name: str, severity: str, category: str, views: Tuple[List[str], ...],
               evidence: Optional["re.Pattern[str]"] = None) -> None:
        known = line_number <= len(views[0])
        finding: Dict[str, Any] = {
            "file": _relative(path, project), "line": line_number,
            "pattern": name, "severity": severity, "category": category,
            "snippet": _snippet(*(view[line_number - 1] for view in views), evidence) if known else "",
        }
        _accept_reviewed(finding, line_number, views)
        result["findings"].append(finding)

    only_secrets = set()
    for path in _iter_files(project, CODE_EXTENSIONS | SECRET_ONLY_CODE, path_filter):
        if path.suffix.lower() in SECRET_ONLY_CODE:
            only_secrets.add(path.suffix.lower())
            continue
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue  # .env files: configuration values, read by the secret and config scans, not code
        result["scanned_files"] += 1
        try:
            text = _read_source(path)
        except OSError:
            _unreadable(result, _relative(path, project))
            continue
        suffix = path.suffix.lower()
        without_comments, without_strings = code_views(text, suffix)
        views = (_lines(text), _lines(without_comments), _lines(without_strings))

        # 1. Rules that read string literals first, while they are still present.
        for line_number, name, severity, category in find_sql_injection(without_comments, suffix):
            record(path, line_number, name, severity, category, views, _SQL_EVIDENCE)
        line_starts = _line_starts(without_strings)  # the same in every view
        for pattern, name, severity, category in STRING_PATTERNS:
            for line_number in sorted({
                bisect.bisect_right(line_starts, match.start())
                for match in _compile_cached(pattern, re.IGNORECASE).finditer(without_comments)
            }):
                record(path, line_number, name, severity, category, views, _FLAG_EVIDENCE)

        # 2. Everything else on code without strings or comments: one finding per rule and line.
        raw_inner_html = _raw_inner_html_lines(without_strings, without_comments)  # a sanitized value is not a finding
        found: Dict[Tuple[int, int], Tuple[str, str, str]] = {}
        command_lines = set()
        renamed = _python_names(without_strings) if suffix == ".py" else {}
        for order, (pattern, name, severity, category) in enumerate(DANGEROUS_PATTERNS):
            if suffix not in RULE_SUFFIXES.get(name, CODE_EXTENSIONS):
                continue
            if name in renamed:
                pattern = f"{pattern}|{renamed[name]}"
            for match in _compile_cached(pattern, re.IGNORECASE).finditer(without_strings):
                line_number = bisect.bisect_right(line_starts, match.start())
                if (line_number, order) in found or (name == "dangerouslySetInnerHTML" and line_number not in raw_inner_html):
                    continue
                if _is_other_use(name, without_strings, without_comments, match.start(), match.end(), suffix):
                    continue
                if category == "Command injection risk":
                    command_lines.add(line_number)
                found[(line_number, order)] = (name, raw_inner_html[line_number] if name == "dangerouslySetInnerHTML" else severity, category)
        for (line_number, _order), rule in sorted(found.items()):
            record(path, line_number, *rule, views)
        commands = [(match.start(), "subprocess shell=True") for match in SHELL_TRUE_CALL.finditer(without_strings)]
        if suffix == ".py":
            commands += _subprocess_calls(without_strings, without_comments)
        elif suffix in _JS_SUFFIXES:
            commands += _child_process_calls(without_strings, without_comments)
        elif suffix in {".php", ".rb", ".go", ".java"}:
            commands += _shell_calls(text, without_strings, without_comments, suffix)
        for start, name in sorted(commands):
            line_number = bisect.bisect_right(line_starts, start)
            if line_number not in command_lines:
                command_lines.add(line_number)
                record(path, line_number, name, "high", "Command injection risk", views)

    if only_secrets and not result["scanned_files"]:
        result["not_covered"] = 1
        _skip(result, f"no rule for dangerous code reads {', '.join(sorted(only_secrets))} files: only their secrets were searched")
    _grade_patterns(result)
    return result


NEXT_CONFIG_NAMES = {"next.config.js", "next.config.mjs", "next.config.cjs", "next.config.ts"}
MIDDLEWARE_NAMES = {"middleware.ts", "middleware.js", "middleware.mjs", "proxy.ts", "proxy.js", "proxy.mjs"}
WEB_FRAMEWORKS = {"next", "nuxt", "vite", "@angular/core", "react-dom", "vue", "svelte", "astro", "express", "fastify", "koa", "hono", "@nestjs/core"}


def _looks_like_web_project(project: Path) -> bool:
    """A project that serves pages or uses a web framework (security headers apply).

    A bare package.json (CLI, library, plain JSON API on node:http) is not enough.
    """
    indicators = (
        "next.config.js", "next.config.mjs", "next.config.cjs", "next.config.ts", "vite.config.ts", "vite.config.js",
        "nuxt.config.ts", "angular.json", "nginx.conf", "index.html", "public/index.html", "src/index.html",
    )
    if any((project / name).exists() for name in indicators):
        return True
    return not WEB_FRAMEWORKS.isdisjoint(_root_dependencies(project)) or _uses_backend_framework(project)


# The same for the other languages: manifests of the project root -> how they name a web framework.
_PYTHON_WEB = r"(?:django|flask|fastapi)"
_BACKEND_FRAMEWORKS: Tuple[Tuple[Tuple[str, ...], "re.Pattern[str]"], ...] = (
    (("requirements*.txt", "requirements/*.txt"), re.compile(r"^[ \t]*" + _PYTHON_WEB + r"(?![\w.-])", re.IGNORECASE | re.MULTILINE)),
    # "flask>=3" in a list of requirements, or ``flask = "^3"`` in a table (Poetry, Pipenv); not a description.
    (("pyproject.toml", "Pipfile"), re.compile(
        r"[\"']" + _PYTHON_WEB + r"[ \t]*(?:\[[^\]\"'\n]*\])?[ \t]*(?:[<>=!~;@][^\"'\n]*)?[\"'](?=[ \t]*(?:[,\]#]|$))"
        r"|^[\"']?" + _PYTHON_WEB + r"[\"']?[ \t]*=", re.IGNORECASE | re.MULTILINE)),
    (("Gemfile",), re.compile(r"^[ \t]*gem[ \t(]+[\"'](?:rails|sinatra)[\"']", re.MULTILINE)),
    (("composer.json",), re.compile(r"\"(?:laravel/framework|symfony/framework-bundle)\"\s*:")),
    (("pom.xml", "build.gradle", "build.gradle.kts"), re.compile(r"\bspring-boot-starter-web(?:flux)?\b")),
    (("*.csproj",), re.compile(r"\bMicrosoft\.NET\.Sdk\.Web\b")),
)
_KEYWORDS_LIST = re.compile(r"^[ \t]*keywords[ \t]*=[ \t]*\[[^\]]*\]", re.MULTILINE)


def _uses_backend_framework(project: Path) -> bool:
    for names, pattern in _BACKEND_FRAMEWORKS:
        for path in (found for name in names for found in sorted(project.glob(name))):
            try:
                if pattern.search(_KEYWORDS_LIST.sub("", _read_source(path))):
                    return True
            except OSError:
                continue
    return False


def _root_dependencies(project: Path) -> Dict[str, Any]:
    try:
        data = json.loads((project / "package.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    deps: Dict[str, Any] = {}
    for key in ("dependencies", "devDependencies"):
        if isinstance(data, dict) and isinstance(data.get(key), dict):
            deps.update(data[key])
    return deps


def _depends_on_next(project: Path) -> bool:
    return "next" in _root_dependencies(project)


_JS_CONFIG_SUFFIXES = {".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"}
_HASH_COMMENT_SUFFIXES = {".yaml", ".yml", ".toml", ".ini", ".conf", ".env"}
_HASH_COMMENT = re.compile(r"(?:^|(?<=\s))#[^\n]*", re.MULTILINE)


def _config_without_comments(content: str, path: Path) -> str:
    """Configuration text without its comments, line numbers kept.

    A commented-out header (``// TODO: add Content-Security-Policy``) is no configuration, and a
    comment that names a forbidden value is no finding. JavaScript/TypeScript files lose ``//``
    and ``/* */`` comments (strings kept); YAML, TOML, INI, ``.conf`` and ``.env`` files lose
    ``#`` comments that start a line or follow white space. JSON has no comments.
    """
    suffix = path.suffix.lower()
    if suffix in _JS_CONFIG_SUFFIXES:
        return _generic_views(content, suffix)[0]
    if suffix in _HASH_COMMENT_SUFFIXES or _is_env_file(path) or path.name.lower() in _HASH_COMMENT_NAMES or ".conf." in path.name:
        return _HASH_COMMENT.sub("", content)
    return content


# --------------------------------------------------------------------------
# Where a web project sets its security headers
# --------------------------------------------------------------------------

_HEADER_NAME = r"(?:Content-Security-Policy(?:-Report-Only)?|Strict-Transport-Security|X-Frame-Options|Referrer-Policy)"
_HEADER_IN_CONFIG = re.compile(_HEADER_NAME + r"|frame-ancestors", re.IGNORECASE)
# Files of a host or a server that hold response headers, besides ``.conf``, ``.conf.template`` and YAML (Kubernetes, Traefik, Amplify).
_HEADER_FILE_NAMES = NEXT_CONFIG_NAMES | {
    "vercel.json", "_headers", "netlify.toml", "staticwebapp.config.json", "firebase.json", "serve.json", ".htaccess", "caddyfile", "web.config",
}
_HASH_COMMENT_NAMES = {"_headers", ".htaccess", "caddyfile"}
# nginx ``proxy_hide_header``, Apache ``Header unset``, IIS ``<remove name=...>``, Caddy ``-X-Frame-Options``.
_HEADER_REMOVED = re.compile(r"^[^\n]*(?:\bproxy_hide_header\b|\bfastcgi_hide_header\b|\bunset\b|<remove\b|(?<=[ \t])-" + _HEADER_NAME + r")[^\n]*$",
                             re.IGNORECASE | re.MULTILINE)
_HEADER_KEYS = re.compile(r"\b(?:stsSeconds|frameDeny|customFrameOptionsValue|contentSecurityPolicy|nelmio_security)\b", re.IGNORECASE)  # Traefik, Symfony
_CSP_META = re.compile(r"<meta\b[^>]{0,300}?\bhttp-?equiv\s*=\s*[{\"']*Content-Security-Policy\b", re.IGNORECASE)
# A header set by hand: ``setHeader("X-Frame-Options", ...)``, ``{"X-Frame-Options": ...}``, ``headers["X-Frame-Options"] = ...``,
# ``{key: "X-Frame-Options", value: ...}``, ``header("X-Frame-Options: DENY")``. Reading one has no value beside it, and an
# empty value, ``undefined`` or ``true`` (a list of headers to block) removes it.
_HEADER_VALUE = r"(?!\s*(?:(?:undefined|null|none|nil|false|true)\b|''|\"\"|``))"
_HEADER_SET = re.compile(
    r"[\"'`]" + _HEADER_NAME + r"[\"'`]\s*(?::|=>|\]\s*=(?!=))" + _HEADER_VALUE
    + r"|(?:\(|\bkey[\"']?\s*:)\s*[\"'`]" + _HEADER_NAME + r"[\"'`]\s*," + _HEADER_VALUE
    + r"|\bheader\s*\(\s*[\"']" + _HEADER_NAME + r"\s*:(?!\s*[\"'])", re.IGNORECASE)
_HEADER_PACKAGE = r"[\"'](?:(?:@fastify/|fastify-|koa-)?helmet|hono/secure-headers|next-secure-headers|nosecone|@nosecone/[\w-]+|lusca)[\"']"
_HEADER_IMPORT = re.compile(
    r"\bimport\s+(?:\*\s*as\s+)?(?P<imported>\w+)?[^;\"'()]{0,300}?\bfrom\s*" + _HEADER_PACKAGE
    + r"|(?:\b(?:const|let|var)\s+(?P<required>\w+)\s*=\s*)?\b(?:require|import)\s*\(\s*" + _HEADER_PACKAGE)
# What a framework does by itself, or a middleware of it: language -> its marks in the code.
_HEADER_FRAMEWORKS: Tuple[Tuple[set, "re.Pattern[str]"], ...] = (
    ({".js", ".mjs", ".cjs", ".ts", ".mts"}, re.compile(r"[\"']nuxt-security[\"']|\bcsp\s*:\s*(?:\{|true\b)")),  # nuxt, svelte and astro configuration
    ({".py"}, re.compile(r"django\.middleware\.(?:security\.SecurityMiddleware|clickjacking\.XFrameOptionsMiddleware)|\bcsp\.middleware\."
                         r"|\bSECURE_HSTS_SECONDS\s*=\s*[1-9]|\bTalisman\s*\(")),
    ({".rb"}, re.compile(r"<\s*(?:::)?Rails::Application\b|\bSecureHeaders::Configuration\b")),  # Rails sends X-Frame-Options and others by default
    ({".php"}, re.compile(r"\bFrameGuard\b|\bAddCspHeaders\b|\bSecureHeaders(?:Middleware)?::class\b|\bNelmioSecurityBundle\b")),
    ({".java", ".kt"}, re.compile(r"\bSecurity(?:Web)?FilterChain\b|@EnableWeb(?:Flux)?Security\b")),  # Spring Security, the same
    ({".cs"}, re.compile(r"\bUse(?:Hsts|SecurityHeaders|Csp|Xfo)\s*\(")),
    ({".go"}, re.compile(r"\bmiddleware\.Secure(?:WithConfig)?\(|\bsecure\.New\(|/helmet(?:/v\d+)?\"")),
)
_FRAMEWORK_CONFIG = re.compile(r"(?:nuxt|svelte|astro)\.config\.\w+")
_HEADERS_OFF = re.compile(  # Spring ``headers(h -> h.disable())``, Rails ``default_headers.clear``
    r"\bheaders\s*\(\s*(?:\w+\s*->\s*\w+\s*\.\s*disable\s*\(|\w+::disable)|\bheaders\(\)\s*\.\s*disable\s*\(|\bdefault_headers\s*(?:=\s*\{\s*\}|\.clear\b)")
_SPRING_SECURITY = re.compile(r"\bspring-boot-starter-security\b")
_TEST_PATH = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?|e2e|fixtures|examples?|\.github)/|(?:^|/)(?:openapi|swagger)[^/]*$|\.(?:test|spec)\.\w+$|_test\.\w+$|(?:^|/)test_[^/]*$", re.IGNORECASE)
_LOCAL_IMPORT = re.compile(r"(?:\bfrom\s*|\b(?:require|import)\s*\(\s*)[\"'](?:\.{1,2}|@|~)/(?:[^\"'\n]*/)?([\w.-]+)[\"']")


def _imports_header_package(source: str, code: str) -> bool:
    """True when the file imports helmet or the like and uses it. ``code`` is ``source`` without strings."""
    for match in _HEADER_IMPORT.finditer(source):
        name = match.group("imported") or match.group("required")
        if not name or len(re.findall(r"\b" + name + r"\b", code)) > 1:
            return True
    return False


def _sets_security_headers(path: Path, rel: str, by_hand: bool) -> bool:
    """True when this file sets the headers. ``by_hand``: a header written in application code counts."""
    name, suffix = path.name.lower(), path.suffix.lower()
    server = (name in _HEADER_FILE_NAMES or suffix in {".conf", ".yaml", ".yml"} or ".conf." in name)
    if not (server or suffix in CODE_EXTENSIONS | {".html", ".astro", ".kt", ".cs", ".gradle", ".kts"} or name == "pom.xml") or _TEST_PATH.search(rel):
        return False
    try:
        text = _read_source(path)
    except OSError:
        return False
    if server:
        found = _HEADER_IN_CONFIG.search(text) or _HEADER_KEYS.search(text)
        if not found:
            return False
        text = re.sub(r"<!--.*?-->", "", _config_without_comments(text, path), flags=re.DOTALL)
        text = _HEADER_REMOVED.sub("", text)
        return bool(_HEADER_IN_CONFIG.search(text) or _HEADER_KEYS.search(text))
    if name in {"pom.xml", "build.gradle", "build.gradle.kts"}:
        return _SPRING_SECURITY.search(re.sub(r"<!--.*?-->|^\s*//[^\n]*", "", text, flags=re.DOTALL | re.MULTILINE)) is not None
    if suffix in {".html", ".astro"}:
        return _CSP_META.search(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)) is not None

    def marks(source: str) -> bool:
        framework = any(suffix in suffixes and pattern.search(source) and (suffix not in _JS_SUFFIXES or _FRAMEWORK_CONFIG.fullmatch(name))
                        for suffixes, pattern in _HEADER_FRAMEWORKS)
        return framework or _CSP_META.search(source) is not None or (by_hand and _HEADER_SET.search(source) is not None)

    if not marks(text) and not _HEADER_IMPORT.search(text):
        return False  # the comments are removed only in the few files that name a header
    source, code = code_views(text, suffix)
    return not _HEADERS_OFF.search(source) and (marks(source) or _imports_header_package(source, code))


def _credentials_with_wildcard(content: str) -> bool:
    """``allowCredentials`` ... ``true`` ... ``origin`` ... ``*`` in this order on one line, each word searched once."""
    lowered = content.lower()
    start = lowered.find("allowcredentials")
    while start != -1:
        end = lowered.find("\n", start)
        end = len(lowered) if end == -1 else end
        position = start
        for word in ("true", "origin", "*"):
            position = lowered.find(word, position, end)
            if position == -1:
                break
        else:
            return True
        start = lowered.find("allowcredentials", end)
    return False


_LOCAL_SETTINGS = re.compile(r"(?:^|[._-])(?:example|sample|template|dist|dev|development|local|test|testing)(?:[._-]|$)", re.IGNORECASE)


def scan_configuration(project_path: str, path_filter: Optional[PathFilter] = None) -> Dict[str, Any]:
    project = Path(project_path).resolve()
    result = _new_result("config_scanner", "[OK] Configuration checks passed")
    checks: Dict[str, Any] = {}
    patterns = (
        (r'"DEBUG"\s*:\s*true', "Debug mode enabled", "high"),
        (r"\bdebug\s*=\s*True", "Debug mode enabled", "high"),
        (r'"CORS_ALLOW_ALL"\s*:\s*true', "CORS allows every origin", "high"),
        # A quoted "*" anywhere after the name, or a bare * right after it (nginx ``add_header
        # Access-Control-Allow-Origin *;``, Apache ``Header set Access-Control-Allow-Origin *``), but
        # not the "*" of another Access-Control-* header. ``"key"`` and ``"value"`` may be on two lines.
        (r'Access-Control-Allow-Origin(?:(?:(?!Access-Control-)[^\n])*["\'`]\*["\'`]|["\'`]?[ \t]*[:=,]?[ \t]*\*(?=[\s;]|$)'
         r'|["\'`]?\s*,?\s*["\'`]?value["\'`]?\s*[:=]\s*["\'`]?\*(?=["\'`\s,;}]|$))'
         r'|\bvalue["\'`]?\s*[:=]\s*["\'`]\*["\'`]\s*,\s*["\'`]?key["\'`]?\s*[:=]\s*["\'`]Access-Control-Allow-Origin\b',
         "CORS wildcard", "high"),
        # Set in a .env file, a package.json script or a workflow.
        (r'\bNODE_TLS_REJECT_UNAUTHORIZED["\']?\s*[:=]\s*["\']?0\b', "TLS certificate verification disabled", "high"),
    )

    extra_names = {"next.config.js", "next.config.mjs", "next.config.cjs", "next.config.ts", "webpack.config.js", ".eslintrc.js", "nginx.conf"}
    has_security_headers = False
    files = list(_filter_for(project, path_filter).walk(project))
    # Next.js middleware (``proxy`` from Next 16) is where many apps set their security headers. It is a
    # .ts/.js file, so it is read by place, not by extension (the rules above read no other .ts/.js file):
    # next to a next.config.* (or the project root) or in its src/.
    app_dirs = {project} | {path.parent for path in files if path.name in NEXT_CONFIG_NAMES}
    next_imports: set = set()  # names of the local modules that the middleware and next.config.* import
    middleware_files = {
        directory / name
        for directory in (base for app in app_dirs for base in (app, app / "src"))
        for name in MIDDLEWARE_NAMES
    }
    for path in files:
        filename = path.name
        if path.resolve() == SELF_PATH:
            continue
        is_middleware = path in middleware_files
        if (path.suffix.lower() not in CONFIG_EXTENSIONS and filename not in extra_names
                and not _is_env_file(path) and not is_middleware):
            continue
        result["scanned_files"] += 1
        try:
            content = _config_without_comments(_read_source(path), path)
        except OSError:
            _unreadable(result, _relative(path, project))
            continue
        if is_middleware or filename in NEXT_CONFIG_NAMES:
            has_security_headers = has_security_headers or _HEADER_IN_CONFIG.search(content) is not None
            next_imports.update(Path(name).stem for name in _LOCAL_IMPORT.findall(content))
        for pattern, issue, severity in patterns:
            if issue == "Debug mode enabled":
                if filename == "Cargo.toml":
                    continue  # [profile.release] debug = true: symbols for a profiler
                if _LOCAL_SETTINGS.search(filename):
                    severity = "low"
            if re.search(pattern, content, re.IGNORECASE):
                result["findings"].append({"file": _relative(path, project), "issue": issue, "severity": severity})
        if _credentials_with_wildcard(content):
            result["findings"].append({"file": _relative(path, project), "issue": "Credentials with wildcard CORS", "severity": "critical"})

    if _looks_like_web_project(project):
        # In a Next.js app a header written in any other file reaches no response by itself: it counts when
        # the middleware or next.config.* imports that file.
        next_app = _depends_on_next(project) or any(path.name in NEXT_CONFIG_NAMES for path in files)
        for path in files if not has_security_headers else ():
            if path.resolve() != SELF_PATH and _sets_security_headers(path, _relative(path, project), not next_app or path.stem in next_imports):
                has_security_headers = True
                result["scanned_files"] = max(result["scanned_files"], 1)  # something was checked, also in a site of HTML files only
                break
        checks["security_headers_config"] = has_security_headers
        if not checks["security_headers_config"]:
            result["findings"].append({
                "issue": "No obvious security-header configuration found",
                "severity": "medium",
                "recommendation": "Configure CSP, HSTS, frame-ancestors/X-Frame-Options, and Referrer-Policy as appropriate.",
            })
    else:
        checks["security_headers_config"] = "not_applicable"
    result["checks"] = checks

    if any(f["severity"] == "critical" for f in result["findings"]):
        result["status"] = "[!!] CRITICAL: Configuration issues"
    elif any(f["severity"] == "high" for f in result["findings"]):
        result["status"] = "[!] HIGH: Configuration review needed"
    elif result["findings"]:
        result["status"] = "[?] Configuration review recommended"
    return result


# --------------------------------------------------------------------------
# What Semgrep and Gitleaks add, when they are installed (see external_tools)
# --------------------------------------------------------------------------

_JWT_RULES = frozenset({"jwt", "jwt-base64", "generic-api-key"})
_LAST_NAME = re.compile(r"([\w.-]+)[\"']?\]?\s*(?:=>|:=|[:=])")
# ``%q(...)``, ``%{...}``, ``%w[...]``: the views of Ruby do not read these as strings. ``x % (y)`` is a modulo.
_PERCENT_LITERAL = re.compile(r"%[qQwWiIxsr]?(?!<redacted>)([(\[{<|/!^~])")
_BRACKETS = {"(": ")", "[": "]", "{": "}", "<": ">"}


def _mask_ruby_literals(snippet: str) -> str:
    """The content of every percent literal of more than three characters masked; an unclosed one, to the end."""
    pieces: List[str] = []
    done = 0
    for match in _PERCENT_LITERAL.finditer(snippet):
        if match.start() < done:
            continue  # inside the literal just masked
        opener, end, depth = match.group(1), match.end(), 1
        closer = _BRACKETS.get(opener, opener)
        while end < len(snippet):
            if snippet[end] == "\\":
                end += 1
            elif snippet[end] == closer:
                depth -= 1
                if not depth:
                    break
            elif snippet[end] == opener:
                depth += 1
            end += 1
        if end - match.end() > 3:
            pieces.append(snippet[done:match.end()] + "<redacted>")
            done = end
    return "".join(pieces) + snippet[done:]


def _add_code_findings(project: Path, result: Dict[str, Any], found: List[Dict[str, Any]]) -> None:
    views_of: Dict[str, Optional[Tuple[List[str], ...]]] = {}
    added: List[Tuple[Dict[str, Any], int, None]] = []
    for item in found:
        name, line = item["file"], item["line"]
        if name not in views_of:
            try:
                text = _read_source(project / name)
            except OSError:
                views_of[name] = None
            else:
                views_of[name] = (_lines(text), *map(_lines, code_views(text, Path(name).suffix.lower())))
        views = views_of[name]
        known = views is not None and 0 < line <= len(views[0])
        snippet = _snippet(*(view[line - 1] for view in views), None) if known else ""
        finding = {
            "file": name, "line": line, "pattern": item["rule_id"].rsplit(".", 1)[-1], "severity": item["severity"],
            "category": item["category"], "snippet": _mask_ruby_literals(snippet) if name.lower().endswith(".rb") else snippet,
            "rule_id": item["rule_id"], "cwe": item["cwe"],
        }
        if known:
            _accept_reviewed(finding, line, views)
        added.append((finding, item["end"], None))
    warnings = external_tools.merge(result["findings"], added, "semgrep")
    if warnings:
        result["warnings"] = warnings


def _excepted_secret(lines: List[str], item: Dict[str, Any]) -> bool:
    """What the built-in secret scan accepts, a finding of Gitleaks accepts too: the marker, the public keys."""
    first = item["line"]
    if not 0 < first <= len(lines):
        return False
    if any(ALLOW_MARKER.search(line) for line in lines[first - 1:item["end"]]):
        return True
    line = lines[first - 1]
    # Gitleaks counts the columns of a later line one further: a column of margin covers both.
    start = max(0, item["start_column"] - 2)
    end = item["end_column"] if item["end"] == first and item["end_column"] else len(line)
    if item["rule_id"] in _JWT_RULES and any(
            _supabase_role(match.group(1)) == "anon" and match.start() < end and start < match.end()
            for match in _JWT.finditer(line)):
        return True
    if item["rule_id"] != "generic-api-key":
        return False
    names = _LAST_NAME.findall(line[:end])
    public = any(_PUBLIC_ID.fullmatch(word) for word in re.findall(r"[\w-]+", line[start:end]))
    return public or bool(names and _SITE_KEY.search(names[-1]))


def _add_secret_findings(project: Path, result: Dict[str, Any], found: List[Dict[str, Any]],
                         spans: List[Optional[Tuple[int, int]]]) -> None:
    lines_of: Dict[Path, List[str]] = {}
    added: List[Tuple[Dict[str, Any], int, Tuple[str, int, int]]] = []
    for item in found:
        path = item["file"]
        if path not in lines_of:
            try:
                lines_of[path] = _lines(_read_source(path))
            except OSError:
                lines_of[path] = []
        if not _excepted_secret(lines_of[path], item):
            added.append(({
                "file": _relative(path, project), "line": item["line"], "type": f"gitleaks: {item['rule_id']}",
                "severity": item["severity"], "preview": "<redacted>", "rule_id": item["rule_id"],
            }, item["end"], (item["rule_id"], item["start_column"], item["end_column"])))  # the secret itself is redacted
    warnings = external_tools.merge(result["findings"], added, "gitleaks", spans)
    if warnings:
        result["warnings"] = warnings


def _run_tool(name: str, project: Path, path_filter: PathFilter, result: Dict[str, Any],
              spans: List[Optional[Tuple[int, int]]]) -> Dict[str, Any]:
    """Runs one tool and puts what only it sees in ``result["warnings"]``; returns what the report says about it."""
    executable, problem = external_tools.find_tool(name, project)
    if executable is None:
        if problem in ("", external_tools.FOUND_INSIDE):
            return {"status": "absent", "reason": problem}
        return {"status": "skipped", "reason": problem}
    if name == "semgrep":
        rules, problem = external_tools.semgrep_rules(project)
        if rules is None:
            return {"status": "skipped", "reason": problem}
        if external_tools.needs_registry(rules) and not external_tools.registry_reachable():
            return {"status": "skipped", "rules": rules, "reason": "no network for the rules"}
        files = [_relative(path, project) for path in _iter_files(project, CODE_EXTENSIONS, path_filter)
                 if path.suffix.lower() in CODE_EXTENSIONS]  # the files the pattern rules read
        with external_tools.work_folder() as work:
            run = external_tools.run_semgrep(executable, project, files, rules, work)
        _add_code_findings(project, result, run.findings)
    else:
        files = list(_iter_files(project, CODE_EXTENSIONS | CONFIG_EXTENSIONS, path_filter, _is_secret_file))
        with external_tools.work_folder() as work:
            run = external_tools.run_gitleaks(executable, project, files, work)
        _add_secret_findings(project, result, run.findings, spans)
    return run.report()


class _CachedWalkFilter:
    """Proxy over ``PathFilter`` that caches ``walk(project)`` across scanners within one ``run_full_scan``."""

    def __init__(self, inner: PathFilter, root: Path) -> None:
        self._inner = inner
        self._root = root
        self._files: Optional[List[Path]] = None

    def walk(self, start: Path | str | None = None, onerror: Optional[Callable[[OSError], None]] = None):
        start_dir = Path(start).resolve() if start is not None else self._root
        if onerror is None and start_dir == self._root:
            if self._files is None:
                self._files = list(self._inner.walk(start))
            return iter(self._files)
        return self._inner.walk(start, onerror=onerror)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def run_full_scan(project_path: str, scan_type: str = "all", path_filter: Optional[PathFilter] = None,
                  external: bool = True) -> Dict[str, Any]:
    """``external``: add the warnings of Semgrep and Gitleaks, when installed and not switched off. They are no
    part of the findings, the totals, the status or the exit code."""
    project = str(Path(project_path).resolve())
    real_filter = _filter_for(Path(project), path_filter)
    cached_filter = _CachedWalkFilter(real_filter, Path(project))
    report: Dict[str, Any] = {
        "project": project,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scan_type": scan_type,
        "scans": {},
        "summary": {
            "total_findings": 0, "critical": 0, "high": 0, "medium": 0, "low": 0,
            "skipped": [], "overall_status": "[OK] SECURE",
        },
    }
    scanners: Dict[str, Tuple[str, Callable[..., Dict[str, Any]]]] = {
        "deps": ("dependencies", scan_dependencies),
        "secrets": ("secrets", scan_secrets),
        "patterns": ("code_patterns", scan_code_patterns),
        "config": ("configuration", scan_configuration),
    }
    tools = {"secrets": "gitleaks", "patterns": "semgrep"} if external and not external_tools.switched_off() else {}
    engines: Dict[str, Dict[str, Any]] = {}
    token = _ACTIVE_SOURCE_CACHE.set(({}, [0]))
    try:
        for key, (name, scanner) in scanners.items():
            if scan_type not in {"all", key}:
                continue
            spans: List[Optional[Tuple[int, int]]] = []
            scan_result = scan_secrets(project, cached_filter, spans) if key == "secrets" else scanner(project, cached_filter)
            report["scans"][name] = scan_result
            if key in tools and scan_result["scanned_files"]:
                try:
                    engines[tools[key]] = _run_tool(tools[key], Path(project), cached_filter, scan_result, spans)
                except Exception as exc:  # noqa: BLE001 - a tool that fails changes no verdict
                    engines[tools[key]] = {"status": "skipped", "reason": f"it failed ({type(exc).__name__})"}
            skipped = report["summary"]["skipped"]
            skipped.extend(reason for reason in scan_result.get("skipped", []) if reason not in skipped)  # one file, several scans
            findings = scan_result.get("findings", [])
            report["summary"]["total_findings"] += len(findings)
            for finding in findings:
                severity = finding.get("severity", "low")
                if severity in {"critical", "high", "medium", "low"}:
                    report["summary"][severity] += 1
    finally:
        _ACTIVE_SOURCE_CACHE.reset(token)

    summary = report["summary"]
    if summary["critical"]:
        summary["overall_status"] = "[!!] CRITICAL ISSUES FOUND"
    elif summary["high"]:
        summary["overall_status"] = "[!] HIGH RISK ISSUES"
    elif summary["total_findings"]:
        summary["overall_status"] = "[?] REVIEW RECOMMENDED"
    elif _nothing_scanned(report):
        # No file of a kind this scanner reads and no dependency manifest: nothing was
        # checked, so the result is SKIPPED (exit 3), never "[OK] SECURE".
        summary["nothing_scanned"] = True
        unread = summary["skipped"]
        more = f"; {len(unread) - 1} more" if len(unread) > 1 else ""
        cause = "" if any(scan.get("not_covered") for scan in report["scans"].values()) else "no file could be read: "
        summary["overall_status"] = f"SKIPPED ({cause}{unread[0]}{more})" if unread else f"SKIPPED ({NOTHING_TO_SCAN})"
    elif summary["skipped"]:
        summary["overall_status"] = "[OK] SECURE in what was checked: see SKIPPED"
    # A tool that is not installed, or only inside the project, is one note; one that is there and did not
    # do its whole work is a SKIPPED line. Neither changes the status or the exit code.
    absent = {name: engines[name]["reason"] for name in ("semgrep", "gitleaks")
              if engines.get(name, {}).get("status") == "absent"}
    present = {name: engines[name] for name in ("semgrep", "gitleaks") if name in engines and name not in absent}
    if present:
        summary["engines"] = present
        summary["skipped"].extend(f"{name}: {engine['reason']}" for name, engine in present.items() if engine.get("reason"))
    if absent:
        summary["note"] = external_tools.absent_note(absent)
    warned = [finding for scan in report["scans"].values() for finding in scan.get("warnings", [])
              if not finding.get("accepted")]
    if warned:
        summary["tool_warnings"] = external_tools.count_by_severity(warned, ("critical", "high", "medium", "low"))
    return report


NOTHING_TO_SCAN = "no source, configuration or dependency file to scan"


def _nothing_scanned(report: Dict[str, Any]) -> bool:
    project = Path(report["project"])
    # A dependency manifest counts only when the dependency scan ran (not with --scan-type patterns).
    manifests_checked = "dependencies" in report["scans"] and (
        has_dependency_manifest(project) or (project / "pnpm-lock.yaml").is_file() or "npm_audit_folders" in report["scans"]["dependencies"])
    return (
        # An audit that was skipped (npm) had something to check; a file that could not be read was not checked.
        all(len(scan.get("skipped", [])) == scan.get("unreadable", 0) + scan.get("not_covered", 0) for scan in report["scans"].values())
        and all(scan.get("scanned_files", 0) == 0 for scan in report["scans"].values())
        and not manifests_checked
    )


def _should_fail(report: Dict[str, Any], threshold: str) -> bool:
    if threshold == "none":
        return False
    required_rank = SEVERITY_RANK[threshold]
    return any(
        report["summary"].get(severity, 0) > 0 and rank >= required_rank
        for severity, rank in SEVERITY_RANK.items()
        if severity != "none"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Run lightweight local security checks")
    parser.add_argument("project_path", nargs="?", default=".", help="Project directory to scan")
    parser.add_argument("--scan-type", choices=["all", "deps", "secrets", "patterns", "config"], default="all")
    parser.add_argument("--output", choices=["json", "summary"], default="json")
    parser.add_argument(
        "--fail-on", choices=["none", "low", "medium", "high", "critical"], default="high",
        help="Return exit code 1 when a finding at or above this severity exists (default: high)",
    )
    parser.add_argument("--no-external-tools", action="store_true",
                        help="Built-in rules only, also when Semgrep or Gitleaks is installed (or REDEVKIT_EXTERNAL_TOOLS=off)")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project = Path(args.project_path).resolve()
    if not project.is_dir():
        print(json.dumps({"error": f"Directory not found: {project}"}))
        return EXIT_USAGE

    path_filter = path_filter_from_args(project, args)
    report = run_full_scan(str(project), args.scan_type, path_filter, external=not args.no_external_tools)
    report["excluded"] = path_filter.describe()
    if args.output == "summary":
        summary = report["summary"]
        print(f"\n{'=' * 60}\nSecurity Scan: {report['project']}\n{'=' * 60}")
        print(path_filter.describe())
        print(f"Status: {summary['overall_status']}")
        print(f"Total Findings: {summary['total_findings']}")
        print(f"  Critical: {summary['critical']}\n  High: {summary['high']}\n  Medium: {summary['medium']}\n  Low: {summary['low']}")
        if "tool_warnings" in summary:
            print(external_tools.warnings_line(summary["tool_warnings"], "finding(s) that only a tool saw", "audit"))
        for reason in summary["skipped"]:
            print(f"  SKIPPED ({reason})")
        tools_line = external_tools.describe(summary)
        if tools_line:
            print(tools_line)
        print("=" * 60)
        for name, scan in report["scans"].items():
            print(f"\n{name.upper()}: {scan['status']}")
            for reason in scan.get("skipped", []):
                print(f"  SKIPPED ({reason})")
            if scan.get("samples_not_audited"):
                print(f"  Not audited, samples: {', '.join(scan['samples_not_audited'][:5])}{', ...' if len(scan['samples_not_audited']) > 5 else ''}")
            findings = sorted(scan.get("findings", []), key=lambda finding: -SEVERITY_RANK.get(finding.get("severity", "low"), 0))
            for finding in findings[:10]:
                print(f"  - {finding}")
            if len(findings) > 10:
                print(f"  ... {len(findings) - 10} more in the JSON output")
            warnings = scan.get("warnings", [])
            if warnings:
                print("  Warnings (only a tool saw them; a `redevkit:` marker or an exclusion silences one):")
                for finding in warnings[:10]:
                    print(f"    - {finding}")
                if len(warnings) > 10:
                    print(f"    ... {len(warnings) - 10} more in the JSON output")
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["summary"].get("nothing_scanned"):
        return EXIT_SKIPPED
    return EXIT_FAIL if _should_fail(report, args.fail_on) else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
