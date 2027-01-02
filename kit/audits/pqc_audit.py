#!/usr/bin/env python3
"""REDEVKIT post-quantum cryptography inventory.

Static, read-only inventory of the cryptography a project uses, ranked against
the six actions of NSA advisory PP-26-4956 ("Immediate Actions to Push Toward
Post-Quantum", December 2026) and a target profile:

* ``commercial`` (default): interoperable migration; hybrid ML-KEM key exchange
  (RFC 10024 groups such as ``X25519MLKEM768``), the defaults of OpenSSL 3.5+
  and Go 1.24+. This profile is REDEVKIT's choice for systems outside U.S.
  National Security Systems, not an NSA requirement.
* ``cnsa2``: the strict CNSA 2.0 profile of the advisory (ML-KEM-1024,
  ML-DSA-87, LMS/XMSS, AES-256, SHA-384/512). AES-128 and AES-192, SHA-256,
  ML-KEM-512, ML-KEM-768, ML-DSA-44, ML-DSA-65 and SLH-DSA are leads only here.

Every finding is a LEAD to confirm in context (what the call does, its
parameters, the data it protects, its exposure), never a verdict. Comments are
removed before matching, and so is what a configuration switches off (``!RC4``
in a cipher list, ``SSLProtocol all -TLSv1``, ``OP_NO_TLSv1``,
``jdk.tls.disabledAlgorithms``); Markdown and plain-text documents are not read;
lockfiles are listed, not matched (their hashes are noise). Test files are
scanned and marked ``context: test``: they are inventory, never a reason to
fail ``--fail-on``.

Trust material (certificates, keys, keystores) is listed by path and kind
only: at most the first 64 KiB of a PEM file are read to find its
``-----BEGIN ...-----`` labels (every label, so a certificate followed by its
private key is a private key), and no byte of key material is ever printed.
Hard-coded secrets are ranked by ``security_scan.py``, not here.

Run by the ``redevkit-post-quantum`` command and by the VERIFY lines of the
tasks it plans. It is deliberately NOT part of ``verify_all.py`` or
``checklist.py``: the post-quantum audit runs only when the user asks for it.

Exit codes: 0 no finding at or above ``--fail-on`` (default ``none``), 1 such
a finding exists outside test files, 2 usage error, 3 nothing to scan.
"""
from __future__ import annotations

import argparse
import ast
import configparser
import itertools
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helpers must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import add_exclusion_arguments, is_requirements_file, path_filter_from_args, read_text  # noqa: E402
from security_scan import code_views  # noqa: E402  (comment stripping shared with the security scan)


def utf8_stdio() -> None:
    """Write UTF-8 to stdout/stderr on every platform (Windows consoles default to a code page)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
PROFILES = ("commercial", "cnsa2")
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
MAX_FILE_BYTES = 2 * 1024 * 1024
SELF_PATH = Path(__file__).resolve()

ACTIONS = {
    1: "Inventory cryptography",
    2: "TLS 1.3 with approved profiles",
    3: "Post-quantum CAs and roots of trust",
    4: "Certificates, PKI and code signing",
    5: "Software and firmware updates that enable PQC",
    6: "Triage what cannot be upgraded",
}

# --------------------------------------------------------------------------
# File classes
# --------------------------------------------------------------------------

DOC_SUFFIXES = frozenset({".md", ".markdown", ".mdx", ".rst", ".adoc", ".txt"})
C_FAMILY_SUFFIXES = frozenset({
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".vue", ".svelte",
    ".go", ".java", ".kt", ".kts", ".scala", ".groovy", ".cs", ".rs", ".c", ".cc", ".cpp",
    ".h", ".hpp", ".swift", ".m", ".dart", ".astro",
})
CODE_SUFFIXES = C_FAMILY_SUFFIXES | {".py", ".php", ".phtml", ".rb"}
CONFIG_SUFFIXES = frozenset({
    ".json", ".yaml", ".yml", ".toml", ".ini", ".conf", ".cnf", ".cfg", ".properties", ".xml",
    ".tf", ".hcl", ".sh", ".bash", ".zsh", ".ps1", ".psm1", ".bat", ".cmd", ".gradle",
    ".csproj", ".fsproj", ".vbproj",
})
CONFIG_NAMES = frozenset({
    "Directory.Packages.props", "packages.config",
    "Dockerfile", "Containerfile", "Caddyfile", "Jenkinsfile", "sshd_config", "ssh_config",
    "Makefile", "Procfile", "main.cf", "master.cf", "web.config", "app.config",
})
LOCKFILES = frozenset({
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
    "poetry.lock", "Pipfile.lock", "uv.lock", "go.sum", "Cargo.lock", "Gemfile.lock",
    "composer.lock", "packages.lock.json", "gradle.lockfile",
})
TRUST_SUFFIXES = frozenset({
    ".pem", ".crt", ".cer", ".der", ".key", ".pub", ".csr", ".p7b", ".p7c",
    ".p12", ".pfx", ".jks", ".keystore", ".bks",
})
KEYSTORE_SUFFIXES = frozenset({".p12", ".pfx", ".jks", ".keystore", ".bks"})
SSH_KEY_NAME = re.compile(r"^id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?(?:\.pub)?$")  # the names ssh-keygen gives
# A copy of one (id_rsa_old, id_rsa.bak, id_ed25519-work): a private key when its header says so. Not id_rsa.py.
SSH_KEY_COPY = re.compile(r"^id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?(?:[_-][\w-]+|\.(?:old|bak|orig|backup))(?:\.pub)?$")
PEM_LABEL = re.compile(rb"-----BEGIN ([A-Z0-9 ]{3,40})-----")
PEM_READ_BYTES = 64 * 1024  # enough for a certificate chain followed by its key; only the labels are kept
TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "testdata", "fixtures", "e2e", "test-audits"})
TEST_NAME = re.compile(r"(?:\.(?:test|spec)\.[^.]+$)|(?:^test_.+\.py$)|(?:_test\.(?:py|go)$)|(?:Tests?\.(?:java|kt|cs)$)")


def file_kind(path: Path) -> Optional[str]:
    """``code``, ``config``, ``trust``, ``lockfile``, ``doc`` or None (not read)."""
    name = path.name
    suffix = path.suffix.lower()
    if name in LOCKFILES:
        return "lockfile"
    if suffix in TRUST_SUFFIXES or SSH_KEY_NAME.match(name) or SSH_KEY_COPY.match(name):
        return "trust"
    if suffix in DOC_SUFFIXES:
        return "doc"
    if name.startswith(".env"):
        return None  # secrets files belong to security_scan.py
    if suffix in CODE_SUFFIXES:
        return "code"
    if suffix in CONFIG_SUFFIXES or name in CONFIG_NAMES or name.lower().startswith("dockerfile") or suffix == ".dockerfile":
        return "config"
    return None


def is_test_path(rel: str) -> bool:
    parts = rel.split("/")
    return any(part.lower() in TEST_DIRS for part in parts[:-1]) or bool(TEST_NAME.search(parts[-1]))


def _blank(match: "re.Match[str]") -> str:
    """The matched text as spaces: line numbers and columns stay."""
    return re.sub(r"[^\r\n]", " ", match.group(0))


XML_SUFFIXES = frozenset({".xml", ".csproj", ".fsproj", ".vbproj", ".props", ".config"})
XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
POWERSHELL_COMMENT = re.compile(r"<#.*?#>", re.DOTALL)
# What starts a comment after white space on a line that holds a value; "#" for a suffix not listed.
END_OF_LINE_COMMENTS: Dict[str, Tuple[str, ...]] = {
    ".tf": ("#", "//"), ".hcl": ("#", "//"), ".json": ("//",), ".ini": ("#", ";"),
    ".properties": (), ".bat": (), ".cmd": (), **{suffix: () for suffix in XML_SUFFIXES},
}


def _without_end_comment(line: str, markers: Sequence[str]) -> str:
    """``line`` up to the first marker that follows white space and is outside quotes."""
    if not any(marker in line for marker in markers):
        return line
    index = 0
    while index < len(line):
        char = line[index]
        if char == "\\":
            index += 2
            continue
        if char in "\"'":
            end = line.find(char, index + 1)
            index = end + 1 if end != -1 else index + 1  # a lone quote is an apostrophe
            continue
        if index and line[index - 1].isspace() and line.startswith(tuple(markers), index):
            return line[:index]
        index += 1
    return line


def strip_config_comments(text: str, path: Path) -> str:
    """Blank the comments of configuration and scripts, keeping line numbers.

    Whole-line comments (``#``, ``;``, ``//``, ``REM``) in every file, ``<!-- -->`` in XML,
    ``<# #>`` in PowerShell, and the end-of-line comments of ``END_OF_LINE_COMMENTS``.
    """
    suffix = path.suffix.lower()
    if suffix in XML_SUFFIXES:
        text = XML_COMMENT.sub(_blank, text)
    elif suffix in {".ps1", ".psm1"}:
        text = POWERSHELL_COMMENT.sub(_blank, text)
    markers = END_OF_LINE_COMMENTS.get(suffix, ("#",))
    out = []
    for line in text.split("\n"):  # "\n" only, the break every line number counts: not a form feed or U+2028
        stripped = line.lstrip()
        out.append("" if stripped.startswith(("#", ";", "//", "REM ", "rem ")) else _without_end_comment(line, markers))
    return "\n".join(out)


def without_comments(text: str, path: Path, kind: str) -> str:
    if kind == "code" or path.suffix.lower() == ".gradle":  # Groovy, commented like Java
        return code_views(text, path.suffix)[0]
    return strip_config_comments(text, path)


# --------------------------------------------------------------------------
# What a configuration switches off is not in use
# --------------------------------------------------------------------------

_APACHE_PROTOCOLS = re.compile(r"\bSSL(?:Proxy)?Protocol(?:(?:[ \t]|\\\r?\n)+[+-]?[\w.]+)+", re.IGNORECASE)
# The value of a deny list (JDK ``jdk.tls.disabledAlgorithms`` and friends, Postfix ``*_exclude_ciphers``):
# a -D option, a quoted string (``setProperty(name, "...")``, JSON, XML) or a plain list. A call that edits
# the list (``.replace("TLSv1, ", "")``, ``sed``) may switch a protocol on, so it does not match.
_DENY_LIST = re.compile(
    r"(?<=[\"'])-D[\w.]*disabledAlgorithms=(?:(?![ \t]-)[^\"'\r\n])*|-D[\w.]*disabledAlgorithms=[^\s\"']*|"
    r"(?:disabledAlgorithms|exclude_ciphers)(?:"
    r"[\"']?\s*(?:[=:,]|value\s*=)\s*(?:\w+\.getProperty\([^()\r\n]*\)\s*\+\s*)?"
    r"(?:\"[^\"\r\n]*\"(?:\s*\+\s*\"[^\"\r\n]*\")*|'[^'\r\n]*')|"
    r"[ \t]*[=:](?:[ \t]|\\\r?\n)*[A-Za-z0-9](?:(?![ \t]-)[\w.,*+&/ \t-]|[<>=!]=?(?=[ \t]*\d)|\\\r?\n)*)")
# Jetty ``setExcludeProtocols("TLSv1")``, JSON ``"excludeProtocols": ["TLSv1"]``.
_EXCLUDED = re.compile(r"\b(?:set|add)Exclude(?:Protocols|CipherSuites)\s*\([^()]{0,2000}\)"
                       r"|[\"'](?:exclude|disabled?|deny)[dD]?_?(?:Protocols|Cipher(?:Suite)?s)[\"']\s*:\s*\[[^\[\]]{0,2000}\]", re.IGNORECASE)
# OpenSSH: a list that starts with "-" is removed, as a whole, from the default set.
_SSH_REMOVED = re.compile(
    r"\b(?:Ciphers|MACs|KexAlgorithms|\w*KeyAlgorithms|\w*AcceptedAlgorithms|\w*KeyTypes|CASignatureAlgorithms)"
    r"(?:[ \t]+|[ \t]*=[ \t]*)[\"']?-[\w@.,*?-]+", re.IGNORECASE)
_END = r"(?=[\s:;,\"'\\]|$)"
# One element of a cipher or protocol list that starts with "!" or "-" (OpenSSL cipher strings, Apache,
# Postfix). The sign must open the element: "-" also joins the parts of a name (ECDHE-RSA-RC4-SHA) and
# opens a command option (openssl dgst -sha1). ``${VAR:-RC4}`` is a shell default, so RC4 is in use.
_OFF_ELEMENT = re.compile(
    r"(?P<default>\$\{\w+:-)|"
    r"(?:(?<=[\s:,=\"'])|^)![\w+.@*-]+" + _END + r"|"
    r"(?<=:)-[\w+.@*][\w+.@*-]*" + _END + r"|"
    r"(?:(?<=[\s,=\"'])|^)-(?:TLSv1(?:[._][0-3])?|SSLv[23])" + _END, re.MULTILINE)
_CIPHER_DIRECTIVE = re.compile(r"\b(?:ssl_ciphers|SSL(?:Proxy)?CipherSuite|CipherString|\w*cipherlist)\b|\bciphers[\"']?\s*[:=]", re.IGNORECASE)
_REMOVED_CIPHER = re.compile(r"(?<=[\s,=\"'])-[\w+.@*][\w+.@*-]*" + _END)
_NO_PROTOCOL = re.compile(r"\b\w*NO_(?:TLSv1(?:_[0-3])?|SSLv[23])\b")  # OP_NO_TLSv1, SSL_OP_NO_TLSv1_1
# protocols &= ~SecurityProtocolType.Ssl3, ~(SslProtocols.Tls | SslProtocols.Tls11)
_DOTNET_CLEARED = re.compile(r"~\s*(?:\([^()\n]{0,200}\)|(?:\w+\.)*(?:SecurityProtocolType|SslProtocols)\.\w+)")
_FLAG_CLEARED = re.compile(r"~|clear_options", re.IGNORECASE)  # options &= ~OP_NO_TLSv1 switches TLS 1.0 on


def _apache_protocols(match: "re.Match[str]") -> str:
    """The directive without what it removes; ``all`` stays while it still turns TLS 1.0 or 1.1 on."""
    old = set()
    for token in re.findall(r"[+-]?[\w.]+", match.group(0))[1:]:
        names = {"tlsv1", "tlsv1.1"} if token.lstrip("+-").lower() == "all" else {token.lstrip("+-").lower()}
        old = old - names if token.startswith("-") else old | (names & {"tlsv1", "tlsv1.1"})
    return re.sub(r"(?<=\s)(?:-[\w.]+" + ("" if old else r"|\+?all\b") + ")", _blank, match.group(0), flags=re.IGNORECASE)


def without_disabled(text: str) -> str:
    """``text`` with the algorithms and protocols it switches off blanked, keeping line numbers."""
    text = _APACHE_PROTOCOLS.sub(_apache_protocols, text)
    text = _DENY_LIST.sub(_blank, text)
    text = _EXCLUDED.sub(_blank, text)
    text = _DOTNET_CLEARED.sub(lambda match: _blank(match) if "Protocol" in match.group(0) else match.group(0), text)
    text = _SSH_REMOVED.sub(_blank, text)
    text = _OFF_ELEMENT.sub(lambda match: match.group(0) if match.group("default") else _blank(match), text)
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if _CIPHER_DIRECTIVE.search(line) and "openssl " not in line:
            line = _REMOVED_CIPHER.sub(_blank, line)
        if "NO_" in line and not _FLAG_CLEARED.search(line):
            line = _NO_PROTOCOL.sub(_blank, line)
        lines[index] = line
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Rules (one table: detection + severity per profile)
# --------------------------------------------------------------------------

class Rule(NamedTuple):
    rule_id: str
    action: int
    kind: str  # "vulnerability" (the algorithm or setting is the problem) or "lead" (look closer)
    label: str
    pattern: "re.Pattern[str]"
    severity: Dict[str, str]  # per profile; a profile missing here turns the rule off
    # A hit is dropped when this pattern (per profile) matches the same line or one of the next
    # ``skip_window`` lines (a group list written over several lines).
    skip_if: Optional[Dict[str, "re.Pattern[str]"]] = None
    skip_window: int = 0


def _re(expr: str, flags: int = 0) -> "re.Pattern[str]":
    return re.compile(expr, flags)


I = re.IGNORECASE
# A group list that keeps the library default ("auto") or names a hybrid ML-KEM group is fine;
# under cnsa2 only ML-KEM-1024 counts (ML-KEM-768 and X25519 hybrids are not CNSA 2.0), and
# "auto" does not: the OpenSSL 3.5+ default prefers X25519MLKEM768.
GROUP_OK = {
    "commercial": _re(r"MLKEM|ML-KEM|ML_KEM|\bauto\b", I),
    "cnsa2": _re(r"MLKEM1024|ML-KEM-1024|ML_KEM_1024", I),
}
# The classical curve next to a hybrid group on the same line is its recorded fallback.
HYBRID_BESIDE = {"commercial": _re(r"ML[-_]?KEM", I), "cnsa2": GROUP_OK["cnsa2"]}
# HMAC is no finding (post-quantum.md, section 2); LMS and XMSS are approved with SHA-256.
SHA256_OK = _re(r"hmac|\bLMS|\bHSS\b|\bXMSS", I)

# The call that makes an RSA key, up to the size: rsa.generateKeyPair(, $rsa->createKey(, rsa.GenerateMultiPrimeKey(rand.Reader, 2,
# RSA.gen_key(. A nested call is skipped whole (its numbers are of another thing), except a conversion: int(1024). In an object the
# option is named, because ``workLoad: 512`` is no size. The first argument only for a name that says no "key": rsa.create(buffer, 0, 1024).
_KEY_VERB = r"(?:generate|create|new|gen)"
_RSA_KEY_CALL = (r"\bRSA(?:Key)?(?:->|::|\.)(?:"
                 r"(?:generate(?:_with_e(?:xp)?)?|create|new|gen)\s*\((?:[^(),{}\"']{0,60}(?<![\w.-]))?|"
                 r"\w{0,20}" + _KEY_VERB + r"\w{0,20}(?:key|pair)\w{0,20}\s*\((?:[^(){}]|\((?:[^()]|\([^()]{0,100}\)){0,100}\)){0,200}(?<![\w.-])|"
                 r"\w{0,20}" + _KEY_VERB + r"\w{0,20}\s*\(\s*\{[^{}]{0,200}\b(?:bits|size)[\"']?\s*:\s*)"
                 r"(?:(?:\w{0,9}int|number)\(\s*)?[\"']?(?:512|1024)\b")

# A gap between two words is at most 200 characters: farther apart (a minified bundle) they are not one
# call, and an open gap makes the search quadratic on a long line.
RULES: Tuple[Rule, ...] = (
    # --- Action 1: algorithm inventory ---
    Rule("PQ101", 1, "vulnerability", "RSA key of 512 or 1024 bits (broken without a quantum computer)",
         # The number must be the size of the key: 512 is also a hash and the bytes of an RSA-4096 signature,
         # and 1024 the size of a buffer. "RSA/512" and {rsa: 512} are as often a hash or a signature.
         _re(r"\bRSA(?:[-_ ]?(?:512|1024)|/1024)\b|\bRSA[\"']?\s*(?:[,(]\s*[\"']?(?:512|1024)|(?::|=>?)\s*[\"']?1024)\b|\bRSA\b[^;\n]{0,40}?\b1024[- ]?bits?\b|"
             r"\bRSA[-_ ](?:(?:public|private)[-_ ])?keys?(?:[-_ ]?pair)?\s*(?:[:=]\s*|of\s+|with\s+)?(?:512|1024)\b(?!\s*bytes)|"
             + _RSA_KEY_CALL + r"|\bRSA(?:::|\.)(?:new|generate)\s+(?:512|1024)\b|\bRSA_generate_key(?:_ex)?\([^()]{0,200}\b(?:512|1024)\b|"
             r"\bRSA\b.{0,200}\.initialize\(\s*(?:512|1024)\b|rsa_keygen_bits\b[\"']?\s*[:=,(]?\s*(?:\w+\s*,\s*)?(?:512|1024)\b|"
             r"\bRSA\b.{0,200}\b(?:key[_ -]?(?:size|length|bits)|modulus(?:_?length|_?bits)?)\b[\"']?\s*[:=,(]?\s*(?:512|1024)\b(?!\s*/)|"
             r"\bRSA\b[^;\n]{0,40}?\b(?:size|bits)\b[\"']?\s*[:=]\s*(?:512|1024)\b|"
             r"\bssh-keygen\b(?=.{0,200}\brsa\b).{0,200}-b\s*(?:512|1024)\b|"
             r"rsa:(?:512|1024)\b|key_size\s*=\s*(?:512|1024)\b|rsa_bits\s*=\s*(?:512|1024)\b|"
             r"modulusLength\s*:\s*(?:512|1024)\b|GenerateKey\([^)]{0,200}\b(?:512|1024)\s*\)|"
             r"\bRSAKeyGenParameterSpec\(\s*(?:512|1024)\b|\bprivate_key_bits\b[\"']?\s*(?:=>|[:=])\s*(?:512|1024)\b|^\s*default_bits\s*=\s*(?:512|1024)\b|"
             r"\bNodeRSA\(\s*\{\s*b\s*:\s*(?:512|1024)\b|\bgenerateKeyPair\(\s*(?:512|1024)\b|\bTYPE_RSA\s*,\s*(?:512|1024)\b|"
             r"\bRsaPrivateKey::new(?:_with_exp)?\([^()]{0,100},\s*(?:512|1024)\b|"
             r"\bgenrsa\b.{0,200}\b(?:512|1024)\b|RSACryptoServiceProvider\(\s*(?:512|1024)\b", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ102", 1, "vulnerability", "RSA-2048 (quantum-vulnerable; below the CNSA 1.0 minimum of 3072)",
         _re(r"\bRSA[-_ ]?2048\b|\bRSA\b.{0,200}\b2048\b|rsa:2048\b|key_size\s*=\s*2048\b|rsa_bits\s*=\s*2048\b|"
             r"modulusLength\s*:\s*2048\b|GenerateKey\([^)]{0,200}\b2048\s*\)|\bgenrsa\b.{0,200}\b2048\b|"
             r"RSACryptoServiceProvider\(\s*2048\b", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ103", 1, "lead", "RSA key generation or RSA primitive (quantum-vulnerable)",
         _re(r"generateKeyPair(?:Sync)?\(\s*['\"]rsa|rsa\.generate_private_key|RSA\.generate\(|"
             r"KeyPairGenerator\.getInstance\(\s*\"RSA\"|rsa\.GenerateKey\(|RSA_PKCS1|publicEncrypt\(|privateDecrypt\("),
         {"commercial": "medium", "cnsa2": "high"}),
    # (?<![\w-]) keeps ML-DSA and SLH-DSA (post-quantum) and ECDSA out.
    Rule("PQ104", 1, "vulnerability", "DSA signatures",
         _re(r"(?<![\w-])DSA\b|\bssh-dss\b|DSAPrivateKey|\bdsa\.(?:generate_private_key|GenerateKey|GenerateParameters)\b|"
             r"[\"']crypto/dsa[\"']|generateKeyPair(?:Sync)?\(\s*['\"]dsa['\"]|\bdsaparam\b|\bgendsa\b|"
             r"\bssh-keygen\b.{0,200}-t\s*dsa\b"),
         {"commercial": "high", "cnsa2": "high"}),
    Rule("PQ105", 1, "vulnerability", "EdDSA (Ed25519/Ed448): quantum-vulnerable signature, not in CNSA",
         _re(r"\bEdDSA\b|\b[Ee]d(?:25519|448)\b"),
         {"commercial": "medium", "cnsa2": "high"}),
    # (?!MLKEM) keeps the hybrid groups SecP256r1MLKEM768 and friends out.
    Rule("PQ106", 1, "vulnerability", "Elliptic curve other than P-384/P-521 (quantum-vulnerable)",
         _re(r"\b(?:nist)?P-?(?:224|256)\b|secp(?:224|256)[rk]1(?!MLKEM)|prime256v1|brainpool", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ107", 1, "lead", "Classical-only X25519/X448 key exchange (fine as a fallback next to a hybrid group)",
         _re(r"(?<![A-Za-z0-9])[Xx](?:25519|448)(?!MLKEM)\b"),
         {"commercial": "info", "cnsa2": "medium"}),
    Rule("PQ108", 1, "vulnerability", "Weak Diffie-Hellman group (below 2048 bits)",
         _re(r"\bmodp(?:768|1024|1536)\b|dh_group(?:1|2|5)\b|diffie-hellman-group1-sha1|"
             r"(?:getDiffieHellman|createDiffieHellmanGroup)\(\s*['\"]modp(?:1|2|5)['\"]|"  # Node: 768, 1024 and 1536 bits
             r"DiffieHellman\w{0,40}\([^)]{0,200}\b(?:512|768|1024)\b|dhparam\b.{0,200}\b(?:512|1024)\b", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ109", 1, "vulnerability", "Diffie-Hellman of 2048 bits (below the CNSA 1.0 minimum)",
         _re(r"\bffdhe2048\b|\bmodp(?:2048|14)\b|dh_group14\b|diffie-hellman-group14", I),
         {"commercial": "low", "cnsa2": "high"}),
    Rule("PQ110", 1, "vulnerability", "Pairing-based cryptography (not in CNSA)",
         _re(r"\bBLS12[-_]?381\b|\bBN254\b|\balt_bn128\b|\bbn256\b", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ111", 1, "lead", "MD5 or SHA-1 (critical when it signs or certifies; harmless as a cache key)",
         _re(r"\bMD5\b|\bmd5\(|\bSHA-?1\b|\bsha1\b|\bssh-rsa\b|\b(?:SHA1|MD5)with\w*|"
             r"\bEVP_(?:md5|sha1)\b|\b(?:MD5|SHA1)_Init\b|\b(?:md5|sha1)(?:_file|Hex)\b|\b(?:MD5|SHA1)(?:CryptoServiceProvider|Managed|Cng)\b", I),
         {"commercial": "medium", "cnsa2": "medium"}),
    # Single DES only in its API spellings (case-sensitive), so the word "des" in prose never matches.
    Rule("PQ112", 1, "vulnerability", "Obsolete symmetric cipher (DES, 3DES, RC4, Blowfish)",
         # DES-CBC3-SHA is the OpenSSL name of 3DES; TLS_RSA_WITH_3DES_EDE_CBC_SHA the IANA name of the suite.
         _re(r"\b(?:3DES|DESede|DES-EDE3?|des-ede3?(?:-cbc)?|DES-CBC3|RC4|ARCFOUR|Blowfish)\b|"
             r"(?<=_WITH_)(?:3DES_EDE|DES(?:40)?|RC4)_|"
             r"(?-i:\bDES(?:/|\.new\(|_(?:CBC|ECB)\b|-(?:CBC|ECB)\b)|\bdes-(?:cbc|ecb)\b)|"
             # The same ciphers by the name of a function or a class: PyCryptodome, Go, CryptoJS, Node, .NET, JCA, OpenSSL.
             r"\bDES3\.new\(|\bARC4\.new\(|\bTripleDES\b|['\"](?:des3|bf-cbc)['\"]|\bdes\.New(?:TripleDES)?Cipher\b|"
             r"\bCryptoJS\.(?:DES|TripleDES|RC4)\b|\bEVP_(?:des_\w+|rc4\w*|rc2_\w+|bf_\w+)\b|"
             r"\b(?:DES|RC4|RC2|BF)_(?:set_key|ecb_encrypt|cbc_encrypt|encrypt)\w*\(|"
             r"\b(?:DES|RC2|TripleDES)CryptoServiceProvider\b|(?-i:getInstance\(\s*\"DES\"|\bDES(?:ede)?KeySpec\b|\b(?:DES|RC2|TripleDES)\.Create\()|"
             r"\bopenssl\b.{0,200}\s-?des3?\b|\bMCRYPT_(?:3DES|DES|RC2|RC4|ARCFOUR|BLOWFISH)\b", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ113", 1, "vulnerability", "AES-128 or AES-192 (CNSA 2.0 requires AES-256)",
         _re(r"(?<![A-Za-z0-9])aes[-_ ]?(?:128|192)(?!\d)", I),
         {"cnsa2": "low"}),
    Rule("PQ114", 1, "lead", "Pre-standard name (Kyber/Dilithium): move to ML-KEM/ML-DSA (FIPS 203/204)",
         _re(r"\bKyber\d*|X25519Kyber768Draft00|\bDilithium\d*", I),
         {"commercial": "medium", "cnsa2": "medium"}),
    # The advisory accepts P-384, P-521 and RSA of 3072 bits or more as an interim step, so this is
    # inventory, not a problem. Reported only on a line no rule of CLASSICAL_RULES already covers.
    Rule("PQ116", 1, "lead", "Other classical public-key cryptography, such as P-384, P-521 or RSA of 3072 bits or more "
         "(quantum-vulnerable: inventory; confirm the use and the size)",
         _re(r"\b(?:nist)?P-?(?:384|521)\b|secp(?:384|521)r1(?!MLKEM)|\bECDSA\b|\bECDH\b|withECDSA|"
             r"\bECDsa(?:Cng|OpenSsl)\b|\bECDiffieHellman|createECDH\(|generateKeyPair(?:Sync)?\(\s*['\"]ec['\"]|"
             r"getInstance\(\s*\"(?:EC|RSA)\b|\bRSA(?:CryptoServiceProvider|Cng|OpenSsl)\b|\bRSA\.Create\(|"
             r"\bRSA-(?:OAEP|PSS)\b|\bRSASSA-PKCS1|\brsa-sha2-(?:256|512)\b|\bRSA[-_: ]?(?:3072|4096|7680|8192)\b|"
             r"\brsa_bits\b|\bgenrsa\b|\bgenpkey\b.{0,200}\b(?:RSA|EC)\b|\becparam\b|"
             r"\bssh-keygen\b.{0,200}\brsa\b", I),
         {"commercial": "info", "cnsa2": "low"},
         skip_if=HYBRID_BESIDE),
    Rule("PQ117", 1, "vulnerability", "Post-quantum algorithm outside CNSA 2.0 (ML-KEM-512, ML-DSA-44, ML-DSA-65, SLH-DSA): "
         "use ML-KEM-1024 or ML-DSA-87",
         _re(r"ML[-_]?KEM[-_]?512(?!\d)|ML[-_]?DSA[-_]?(?:44|65)(?!\d)|(?<![A-Za-z0-9])SLH[-_]?DSA", I),
         {"cnsa2": "medium"}),
    # An image digest or an integrity value (sha256:<hex>, sha256-<base64>) is an identifier.
    Rule("PQ118", 1, "lead", "SHA-224 or SHA-256 (CNSA 2.0 requires SHA-384 or SHA-512; HMAC-SHA256 needs no task)",
         _re(r"(?:\b|\bEVP_)SHA(?:2-|[-_])?(?:224|256)(?:with\w+)?\b(?!/192)(?![:-][A-Za-z0-9+/=]{32})", I),
         {"cnsa2": "low"},
         skip_if={"cnsa2": SHA256_OK}),
    # --- Action 2: TLS ---
    # What the line switches off (-TLSv1, OP_NO_TLSv1, disabledAlgorithms) was blanked by without_disabled.
    Rule("PQ201", 2, "vulnerability", "TLS 1.0/1.1 or SSL (obsolete, RFC 8996)",
         _re(r"TLSv1(?![.\d_])|TLSv1\.[01]\b|TLSv1_[01]\b|TLS1_[01]_VERSION|\bSSLv[23]\b|"
             # Node secureProtocol, OpenSSL and Python names. SSLv23 is the flexible one: it negotiates TLS 1.3 too.
             r"\b(?:TLSv1(?:_1)?|SSLv[23])_(?:(?:client|server)_)?method\b|PROTOCOL_SSLv[23]\b|"
             r"PROTOCOL_TLSv1(?:_1)?\b|VersionTLS1[01]\b|(?i:\bSSL(?:Proxy)?Protocol\s+\+?all\b)|"
             r"\bSecurityProtocolType\.(?:Ssl3|Tls|Tls11)\b|\bSslProtocols\.(?:Ssl[23]|Tls|Tls11)\b|"
             r"--tlsv1(?:\.[01])?(?![.\w])|"  # curl: this version or later
             # Azure, AWS load balancers, Caddy, Go.
             r"\bTLS1_[01]\b|\b(?i:min(?:imum)?_?tls_?version)[\"']?\s*[:=]\s*[\"'](?:TLS)?1\.[01]\b|"
             r"\bELBSecurityPolicy-TLS(?:13)?-1-[01]-|(?<![\w.-])tls1\.[01]\b|\bVersionSSL30\b"),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ202", 2, "lead", "TLS 1.2 enabled (no post-quantum key exchange in TLS 1.2)",
         _re(r"TLSv1\.2|TLSv1_2|VersionTLS12|TLS1_2_VERSION"),
         {"commercial": "low", "cnsa2": "medium"}),
    Rule("PQ203", 2, "lead", "TLS group list set without a hybrid ML-KEM group (overrides the post-quantum default)",
         _re(r"ssl_ecdh_curve|ecdhCurve|CurvePreferences|SSLOpenSSLConfCmd\s+(?:Groups|Curves)|"
             r"(?-i:^\s*(?:Groups|Curves)\s*=\s*[\"']?[*?/]?(?:[Xx](?:25519|448)|P-|secp|prime|ffdhe|brainpool))|set1_groups|SSL_CTX_set1_curves", I),
         {"commercial": "medium", "cnsa2": "high"},
         skip_if=GROUP_OK, skip_window=5),
    Rule("PQ204", 2, "lead", "Hybrid group outside CNSA 2.0 (ML-KEM-768 or an X25519 hybrid): use SecP384r1MLKEM1024",
         _re(r"X25519MLKEM768|SecP256r1MLKEM768|MLKEM768X25519|ML[-_]?KEM[-_]?768", I),
         {"cnsa2": "medium"}),
    # --- Action 3: CAs and roots of trust ---
    Rule("PQ301", 3, "lead", "Certificate authority, issuer or trust bundle",
         _re(r"BEGIN CERTIFICATE|openssl\s+(?:req|ca)\b|kind:\s*(?:Cluster)?Issuer\b|cert-manager|"
             r"step-ca|acmpca|certificate_authority|caBundle|trust_?anchor", I),
         {"commercial": "info", "cnsa2": "info"}),
    # --- Action 4: certificates, tokens and code signing ---
    Rule("PQ401", 4, "vulnerability", "JWT/JWS algorithm that is quantum-vulnerable (RS*, PS*, ES*)",
         _re(r"\b(?:RS|PS|ES)(?:256|384|512)\b"),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ402", 4, "lead", "Code or artifact signing step",
         _re(r"\bcosign\b|sigstore|gpg\s+(?:--\S+\s+)*--(?:detach-)?sign|\bsigntool\b|\bjarsigner\b|"
             r"\bcodesign\b|\bminisign\b|notation\s+sign|npm\s+publish\s+[^\n]{0,200}--provenance", I),
         {"commercial": "info", "cnsa2": "info"}),
)

CLASSICAL_RULES = frozenset({"PQ101", "PQ102", "PQ103", "PQ106", "PQ401"})  # more precise than PQ116

PQC_PRESENT = _re(
    r"\b(?:ML[-_]?KEM(?:[-_]?(?:512|768|1024))?|ML[-_]?DSA(?:[-_]?(?:44|65|87))?|SLH[-_]?DSA|X25519MLKEM768|"
    r"SecP256r1MLKEM768|SecP384r1MLKEM1024|X448MLKEM1024|MLKEM768X25519|MLKEM(?:512|768|1024)|"
    r"XMSS|HSS[-_]?LMS|LMS_SHA256)\b", I)

# --------------------------------------------------------------------------
# Dependencies and runtimes (action 5)
# --------------------------------------------------------------------------

ECOSYSTEMS = ("npm", "pypi", "go", "cargo", "jvm", "gem", "composer", "nuget")
# library name -> (note, provides post-quantum algorithms, ecosystems where the name is this library)
CRYPTO_LIBRARIES: Dict[str, Tuple[str, bool, FrozenSet[str]]] = {
    # JavaScript / TypeScript
    "node-forge": ("RSA/ECC toolkit, classical algorithms only", False, frozenset({"npm"})),
    "elliptic": ("ECC only", False, frozenset({"npm"})),
    "jsrsasign": ("RSA/ECDSA and JWS, classical only", False, frozenset({"npm"})),
    "node-rsa": ("RSA only", False, frozenset({"npm"})),
    "tweetnacl": ("X25519/Ed25519, classical only", False, frozenset({"npm"})),
    "crypto-js": ("symmetric ciphers and hashes, includes DES/RC4", False, frozenset({"npm"})),
    "jsonwebtoken": ("JWT: check the algorithms it signs with", False, frozenset({"npm", "cargo"})),
    "jose": ("JOSE: check the algorithms it signs with", False, frozenset({"npm", "pypi", "cargo"})),
    "openpgp": ("OpenPGP: check the key algorithms", False, frozenset({"npm"})),
    "@noble/curves": ("ECC only", False, frozenset({"npm"})),
    "@noble/post-quantum": ("ML-KEM/ML-DSA/SLH-DSA", True, frozenset({"npm"})),
    # Python
    "cryptography": ("pyca/cryptography: ML-KEM/ML-DSA depend on the OpenSSL it links", False, frozenset({"pypi"})),
    "pycryptodome": ("classical algorithms", False, frozenset({"pypi"})),
    "pycryptodomex": ("classical algorithms", False, frozenset({"pypi"})),
    "pycrypto": ("UNMAINTAINED since 2013: replace", False, frozenset({"pypi"})),
    "pyopenssl": ("OpenSSL bindings: PQC depends on the OpenSSL version", False, frozenset({"pypi"})),
    "rsa": ("RSA only", False, frozenset({"pypi", "npm", "cargo"})),
    "ecdsa": ("ECDSA only", False, frozenset({"pypi", "npm", "cargo"})),
    "pyjwt": ("JWT: check the algorithms it signs with", False, frozenset({"pypi"})),
    "python-jose": ("JOSE: check the algorithms it signs with", False, frozenset({"pypi"})),
    "paramiko": ("SSH: check the host key and kex algorithms", False, frozenset({"pypi"})),
    "pynacl": ("X25519/Ed25519, classical only", False, frozenset({"pypi"})),
    "liboqs-python": ("Open Quantum Safe bindings", True, frozenset({"pypi"})),
    "oqs": ("Open Quantum Safe bindings", True, frozenset({"pypi", "cargo"})),
    # Go
    "golang.org/x/crypto": ("Go extended crypto: check the algorithms used", False, frozenset({"go"})),
    "github.com/cloudflare/circl": ("includes ML-KEM/ML-DSA", True, frozenset({"go"})),
    "github.com/golang-jwt/jwt": ("JWT: check the algorithms it signs with", False, frozenset({"go"})),
    # Rust
    "ring": ("classical algorithms", False, frozenset({"cargo"})),
    "rustls": ("TLS: hybrid ML-KEM depends on the version and crypto provider", False, frozenset({"cargo"})),
    "ed25519-dalek": ("Ed25519, classical only", False, frozenset({"cargo"})),
    "x25519-dalek": ("X25519, classical only", False, frozenset({"cargo"})),
    "p256": ("P-256, classical only", False, frozenset({"cargo"})),
    "ml-kem": ("ML-KEM", True, frozenset({"cargo"})),
    "ml-dsa": ("ML-DSA", True, frozenset({"cargo"})),
    "pqcrypto": ("post-quantum algorithms", True, frozenset({"pypi", "cargo"})),
    # JVM
    "bcprov": ("Bouncy Castle: recent versions include ML-KEM/ML-DSA", False, frozenset({"jvm"})),
    "bcpkix": ("Bouncy Castle PKIX", False, frozenset({"jvm"})),
    "jjwt": ("JWT: check the algorithms it signs with", False, frozenset({"jvm"})),
    "nimbus-jose-jwt": ("JOSE: check the algorithms it signs with", False, frozenset({"jvm"})),
    # Ruby, PHP, .NET
    "rbnacl": ("X25519/Ed25519, classical only", False, frozenset({"gem"})),
    "phpseclib/phpseclib": ("classical algorithms", False, frozenset({"composer"})),
    "firebase/php-jwt": ("JWT: check the algorithms it signs with", False, frozenset({"composer"})),
    "BouncyCastle.Cryptography": ("Bouncy Castle .NET: recent versions include ML-KEM/ML-DSA", False, frozenset({"nuget"})),
    "System.IdentityModel.Tokens.Jwt": ("JWT: check the algorithms it signs with", False, frozenset({"nuget"})),
}
UNMAINTAINED = {"pycrypto"}
# Artifact families: bcprov-jdk18on, bcprov-lts8on, bcpkix-jdk18on, jjwt-api, jjwt-impl.
JVM_FAMILIES = frozenset({"bcprov", "bcpkix", "jjwt"})
TEXT_MANIFESTS = frozenset({
    "requirements.txt", "requirements.in", "requirements-dev.txt", "pyproject.toml", "Pipfile",
    "setup.cfg", "setup.py", "go.mod", "Cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts",
    "Gemfile", "libs.versions.toml",
})
JSON_MANIFESTS = {
    "package.json": ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"),
    "composer.json": ("require", "require-dev"),
}
DOTNET_PROJECTS = frozenset({".csproj", ".fsproj", ".vbproj"})
DOTNET_MANIFESTS = frozenset({"Directory.Packages.props", "packages.config"})
DOTNET_PACKAGE = re.compile(
    r"<(?:(?:Global)?PackageReference|PackageVersion)\b[^>]*?\s(?:Include|Update)\s*=\s*[\"']([^\"']+)|"
    r"<package\b[^>]*?\sid\s*=\s*[\"']([^\"']+)")
MAVEN_ARTIFACT = re.compile(r"<artifactId>\s*([^<\s]+)\s*</artifactId>")
TOML_TABLE = re.compile(r"^\[+([^\]]+)\]+\s*$")
TOML_KEY = re.compile(r"^((?:[\w.-]|\"[^\"]*\"|'[^']*')+)\s*=")
TOML_STRING = re.compile(r"\"[^\"]*\"|'[^']*'")
SETUP_REQUIRE_KEYS = ("install_requires", "setup_requires", "tests_require")
GO_VERSION = re.compile(r"^go\s+(\d+)\.(\d+)", re.MULTILINE)
FROM_IMAGE = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(\S+)", re.MULTILINE | re.IGNORECASE)
RUNTIME_IMAGES = ("node", "python", "golang", "openjdk", "eclipse-temurin", "amazoncorretto", "nginx", "httpd", "caddy", "haproxy", "envoy")


def _library_pattern(name: str) -> "re.Pattern[str]":
    family = r"(?:-[\w.]+)*" if name in JVM_FAMILIES else ""
    return re.compile(r"(?<![\w./@-])" + re.escape(name) + family + r"(?![\w-])", re.IGNORECASE)


LIBRARY_PATTERNS = {name: _library_pattern(name) for name in CRYPTO_LIBRARIES}


def is_manifest(path: Path) -> bool:
    return (path.name in TEXT_MANIFESTS or path.name in JSON_MANIFESTS or path.name in DOTNET_MANIFESTS
            or path.suffix.lower() in DOTNET_PROJECTS or is_requirements_file(path))


def _ecosystem(path: Path) -> str:
    """The package registry a manifest names its dependencies from."""
    if path.name in DOTNET_MANIFESTS or path.suffix.lower() in DOTNET_PROJECTS:
        return "nuget"
    return {"package.json": "npm", "composer.json": "composer", "go.mod": "go", "Cargo.toml": "cargo", "pom.xml": "jvm",
            "build.gradle": "jvm", "build.gradle.kts": "jvm", "libs.versions.toml": "jvm", "Gemfile": "gem"}.get(path.name, "pypi")


def _toml_dependencies(text: str) -> str:
    """The dependency tables and arrays of a ``pyproject.toml`` or ``Cargo.toml``.

    A line scan (``tomllib`` needs Python 3.11): the author, the description and the
    configuration of the tools never name a dependency.
    """
    kept: List[str] = []
    in_table = in_key = False
    depth = 0  # open brackets of a value written over several lines
    for raw in re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', '""', text).splitlines():
        line = _without_end_comment(raw, ("#",)).strip()
        header = TOML_TABLE.match(line) if depth == 0 else None
        if header:
            # [dependencies], [target.'cfg(unix)'.dev-dependencies], [dependencies.ring], [dependency-groups]
            in_table = bool(re.search(r"(?:^|[.-])dependencies(?:\.|$)|^dependency-groups\b", header.group(1).strip()))
            if in_table:
                kept.append(line.replace(".", " "))  # [dependencies.ring] declares ring
            continue
        if depth == 0:
            key = TOML_KEY.match(line)
            in_key = bool(key and re.search(r"(?:dependencies|^requires)$", key.group(1)))
        if in_table or in_key:
            kept.append(line)
        bare = TOML_STRING.sub("", line)
        depth = max(depth + sum(map(bare.count, "[{")) - sum(map(bare.count, "]}")), 0)
    return "\n".join(kept)


def _setup_cfg_dependencies(text: str) -> str:
    parser = configparser.RawConfigParser(strict=False)
    parser.read_string(text)
    values = [parser.get("options", key, fallback="") for key in SETUP_REQUIRE_KEYS]
    if parser.has_section("options.extras_require"):
        values += [value or "" for _, value in parser.items("options.extras_require")]
    return "\n".join(values)


def _setup_py_requirements(text: str) -> str:
    """The strings of a ``setup.py`` that have the form of a requirement (``name``, ``name>=1``, ``name[extra]``),
    wherever the script keeps them, except the metadata of the package."""
    metadata = {"name", "author", "maintainer", "description", "long_description", "keywords", "license", "platforms"}
    tree = ast.parse(text)
    skipped = {id(inner) for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg in metadata
               for inner in ast.walk(node.value)}
    return "\n".join(
        line.strip() for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skipped
        for line in node.value.splitlines() if re.match(r"\s*[A-Za-z0-9][\w.-]*\s*(?:$|[\[(<>=!~;@,])", line))


def _dependency_text(name: str, body: str) -> str:
    """The part of a text manifest that declares dependencies; all of it when it does not parse."""
    try:
        if name in {"pyproject.toml", "Cargo.toml"}:
            return _toml_dependencies(body)
        if name == "setup.cfg":
            return _setup_cfg_dependencies(body)
        if name == "setup.py":
            return _setup_py_requirements(body)
    except (configparser.Error, SyntaxError, ValueError, RecursionError):
        return body
    if name == "pom.xml":
        return "\n".join(MAVEN_ARTIFACT.findall(body))
    if name.startswith("build.gradle"):  # quoted coordinates: "group:name:version" or name: "..."
        return "\n".join(part for quoted in re.findall(r"\"([^\"\n]*)\"|'([^'\n]*)'", body)
                         for part in "".join(quoted).split(":") if not re.search(r"\s", part))
    return body


def scan_manifest(path: Path, rel: str, text: Optional[str] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(crypto libraries declared, runtime declarations) of one dependency manifest."""
    libraries: List[Dict[str, Any]] = []
    runtimes: List[Dict[str, Any]] = []
    text = read_text(path) if text is None else text
    name = path.name
    declared: List[str] = []
    known = [lib for lib, entry in CRYPTO_LIBRARIES.items() if _ecosystem(path) in entry[2]]
    if name in JSON_MANIFESTS:
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        if isinstance(data, dict):
            for key in JSON_MANIFESTS[name]:
                if isinstance(data.get(key), dict):
                    declared.extend(data[key].keys())
            engines = data.get("engines")
            if name == "package.json" and isinstance(engines, dict) and engines.get("node"):
                runtimes.append({"file": rel, "runtime": "node", "declared": str(engines["node"]),
                                 "note": "confirm the bundled OpenSSL (node -p process.versions.openssl): hybrid ML-KEM groups need OpenSSL 3.5+"})
        declared_lower = {d.lower() for d in declared}
        for lib in known:
            if lib in declared or lib.lower() in declared_lower:
                libraries.append(_library_entry(rel, lib))
    elif name in DOTNET_MANIFESTS or path.suffix.lower() in DOTNET_PROJECTS:
        found = DOTNET_PACKAGE.findall(XML_COMMENT.sub("", text))
        declared = [(reference or package).lower() for reference, package in found]
        libraries.extend(_library_entry(rel, lib) for lib in known if lib.lower() in declared)
    else:
        body = without_comments(text, path, "code" if file_kind(path) == "code" else "config")
        declaring = _dependency_text(name, body)
        for lib in known:
            if LIBRARY_PATTERNS[lib].search(declaring):
                libraries.append(_library_entry(rel, lib))
        if name == "go.mod":
            match = GO_VERSION.search(body)
            if match:
                major, minor = int(match.group(1)), int(match.group(2))
                runtimes.append({"file": rel, "runtime": "go", "declared": f"{major}.{minor}",
                                 "note": "Go 1.24+ enables X25519MLKEM768 by default in crypto/tls" if (major, minor) >= (1, 24)
                                 else "below Go 1.24: crypto/tls has no hybrid ML-KEM default"})
    return libraries, runtimes


def _library_entry(rel: str, lib: str) -> Dict[str, Any]:
    note, pqc, _ = CRYPTO_LIBRARIES[lib]
    return {"file": rel, "library": lib, "note": note, "pqc": pqc}


def scan_runtime_file(path: Path, rel: str) -> List[Dict[str, Any]]:
    name = path.name
    text = read_text(path)
    if name in {".nvmrc", ".node-version"}:
        value = text.strip().splitlines()[0] if text.strip() else ""
        return [{"file": rel, "runtime": "node", "declared": value,
                 "note": "confirm the bundled OpenSSL (node -p process.versions.openssl): hybrid ML-KEM groups need OpenSSL 3.5+"}]
    if name.startswith("Dockerfile") or name == "Containerfile":
        out = []
        for image in FROM_IMAGE.findall(strip_config_comments(text, path)):
            base = image.split("/")[-1].split(":")[0].split("@")[0].lower()
            if base in RUNTIME_IMAGES:
                out.append({"file": rel, "runtime": f"image {base}", "declared": image,
                            "note": "confirm the image's OpenSSL or TLS library version and its default key-exchange groups"})
        return out
    return []


def trust_material(path: Path, rel: str) -> Dict[str, Any]:
    """Kind of a certificate/key file, from its name and its PEM label only."""
    suffix = path.suffix.lower()
    if suffix in KEYSTORE_SUFFIXES:
        return {"file": rel, "kind": "keystore", "note": "container not opened; list its entries with the owner"}
    if SSH_KEY_NAME.match(path.name):
        kind = "ssh-public-key" if path.name.endswith(".pub") else "ssh-private-key"
        return {"file": rel, "kind": kind, "note": ""}
    try:
        with open(path, "rb") as handle:
            head = handle.read(PEM_READ_BYTES)
    except OSError as error:
        return {"file": rel, "kind": "unreadable", "note": str(error)}
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):  # what ``>`` writes in Windows PowerShell 5.1
        head = head.decode("utf-16", errors="ignore").encode("ascii", errors="ignore")
    labels = [match.group(1).decode("ascii") for match in PEM_LABEL.finditer(head)]
    # A file that holds a private key anywhere (a certificate followed by its key) is a private key.
    label = next((item for item in labels if "PRIVATE KEY" in item), labels[0] if labels else "")
    if "PRIVATE KEY" in label:
        kind = "ssh-private-key" if SSH_KEY_COPY.match(path.name) else "private-key"
    elif SSH_KEY_COPY.match(path.name) and path.name.endswith(".pub"):
        kind = "ssh-public-key"
    elif "CERTIFICATE REQUEST" in label:
        kind = "certificate-request"
    elif "CERTIFICATE" in label:
        kind = "certificate"
    elif "PUBLIC KEY" in label:
        kind = "public-key"
    elif suffix in {".der", ".cer", ".crt"}:
        kind = "certificate"
    else:
        kind = "unknown"
    return {"file": rel, "kind": kind, "note": ""}


# --------------------------------------------------------------------------
# Scan
# --------------------------------------------------------------------------

def normalize_scope(project: Path, value: str) -> str:
    """``--only`` value as a posix path relative to the project ('' = the whole project)."""
    candidate = Path(value)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(project)
        except ValueError:
            raise ValueError(f"--only path outside the project: {value}") from None
    # "src/../lib" is "lib", and "../other" is outside the project (a usage error, not 0 files).
    normalized = os.path.normpath(candidate.as_posix()).replace("\\", "/")
    if normalized == ".." or normalized.startswith("../"):
        raise ValueError(f"--only path outside the project: {value}")
    parts = [part for part in normalized.split("/") if part not in {"", "."}]
    return "/".join(_names_on_disk(project, parts))


def _names_on_disk(project: Path, parts: List[str]) -> List[str]:
    """``parts`` as the file system spells them: ``SRC`` opens ``src`` on Windows and macOS, and the walk
    reports ``src``. macOS also opens a name whose accents are decomposed by the composed one. A path that
    does not exist stays as written."""
    if not project.joinpath(*parts).exists():
        return parts
    folder, names = project, []
    for part in parts:
        try:
            entries = os.listdir(folder)
        except OSError:
            entries = []
        if part not in entries:
            wanted = unicodedata.normalize("NFC", part).casefold()
            part = next((entry for entry in entries if unicodedata.normalize("NFC", entry).casefold() == wanted), part)
        names.append(part)
        folder = folder / part
    return names


def _in_scope(rel: str, only: Sequence[str]) -> bool:
    if not only:
        return True
    return any(rel == prefix or rel.startswith(prefix.rstrip("/") + "/") for prefix in only)


_SECRET_NAME = r"(?:passw(?:or)?d|pwd?|senha|credential|passphrase|\w{0,40}pass|secret|token|api_?key)\w{0,40}"
_QUOTED = r"(?:[bruf]{0,2}(?:\"(?:\\.|[^\"\\])*(?:\"|$)|'(?:\\.|[^'\\])*(?:'|$))|`[^`]*(?:`|$))"
_SECRET_IN_MATCH = re.compile(
    r"(\b" + _SECRET_NAME + r"[\"']?\s*(?:=>|[:=,])\s*)(?:" + _QUOTED + r"|[^\s\"'`,;(){}\[\]]+)"  # password="v", passphrase: v
    # -passout pass:v, -storepass v, ssh-keygen -N v, openssl -k v, npm --otp v
    r"|((?:^|\s)(?:--?(?:\w{0,40}pass(?:word|phrase|in|out)?|[\w-]{0,40}(?:otp|pin|secret|token|key))|-[NPkK])(?:[ =]\s*))(?:" + _QUOTED + r"|\S+)"
    r"|(://[^\s:/@]{0,200}:)[^\s@]+(?=@)", re.IGNORECASE)


# An apostrophe after a letter opens no string (don't), except after the prefix of a Python one: b'...', rb'...'.
_STRING_IN_LINE = re.compile(
    r"\"(?:\\.|[^\"\\])*(?:\"|$)|(?:(?<![A-Za-z])|(?<=\W[bBrRuUfF])|(?<=\W[bBrRfF][bBrRfF]))'(?:\\.|[^'\\])*(?:'|$)|`[^`]*(?:`|$)")
# What a string between an algorithm and its size may say: another algorithm, a format, a size.
_PLAIN_IN_MATCH = re.compile(
    r"(?:\W?(?:RSA|DSA|EC|ECDSA|SHA|MD5|AES|3?DES|EDE|RC[24]|CBC|GCM|ECB|CTR|OAEP|PSS|PKCS|MGF|SPKI|PEM|DER|JWK|RS|PS|ssh|modp|ffdhe|group|curve"
    r"|prime|secp|nist|X|P|v|[rk]1|KEM|ML|bits?|size|\d{1,5})){1,6}", re.IGNORECASE)


def _matched_text(line: str, found: "re.Match[str]") -> str:
    """The evidence of a finding, cut at 120 characters. A gap of a rule may span a password: it never goes to a report.

    A string that stands between the algorithm and the number is masked, whatever its name.
    """
    start, end = found.span()
    pieces, position = [], start
    for string in _STRING_IN_LINE.finditer(line) if end - start > 8 else ():
        first, last = string.start() + 1, string.end() - 1
        if string.start() < start or first >= end:
            continue  # the string of the algorithm
        if last >= end:  # the string of the number: "...-2048"
            last = start + len(line[start:end].rstrip("0123456789"))
        if last - first > 3 and not _PLAIN_IN_MATCH.fullmatch(line, first, last):
            pieces += [line[position:first], "<redacted>"]
            position = last
    text = "".join(pieces) + line[position:end]
    return _SECRET_IN_MATCH.sub(lambda match: (match.group(1) or match.group(2) or match.group(3)) + "<redacted>", text.strip())[:120]


# The size of an RSA key on another line than the algorithm: JCA, cert-manager.
_WEAK_RSA_BLOCK = _re(
    r"KeyPairGenerator\.getInstance\(\s*\"RSA\"[^;]{0,100};(?:(?!getInstance\()[\s\S]){0,400}?\.initialize\(\s*(?P<a>512|1024)\b|"
    r"\balgorithm:[ \t]*[\"']?RSA[\"']?[ \t\r]*\n(?:[ \t]+(?:encoding|rotationPolicy):[^\n]*\n)*[ \t]+size:[ \t]*(?P<b>512|1024)\b|"
    r"\bsize:[ \t]*(?P<c>512|1024)[ \t\r]*\n(?:[ \t]+(?:encoding|rotationPolicy):[^\n]*\n)*[ \t]+algorithm:[ \t]*[\"']?RSA\b")


_PQ101_RULE = next(rule for rule in RULES if rule.rule_id == "PQ101")
_RULE_HINTS: Dict[str, Tuple[str, ...]] = {
    "PQ101": ("rsa", "key_size", "moduluslength", "generatekey", "private_key_bits", "default_bits", "generatekeypair", "genrsa"),
    "PQ102": ("rsa", "key_size", "moduluslength", "generatekey", "private_key_bits", "default_bits", "generatekeypair", "genrsa"),
    "PQ103": ("rsa", "generatekeypair", "publicencrypt", "privatedecrypt"),
    "PQ104": ("dsa", "ssh-dss"),
    "PQ105": ("eddsa", "ed25519", "ed448"),
    "PQ106": ("p-224", "p224", "p-256", "p256", "secp224", "secp256", "prime256v1", "brainpool"),
    "PQ107": ("x25519", "x448"),
    "PQ108": ("modp", "dh_group", "diffie", "dhparam"),
    "PQ109": ("ffdhe2048", "modp", "dh_group14", "diffie-hellman-group14"),
    "PQ110": ("bls12", "bn254", "alt_bn128", "bn256"),
    "PQ111": ("md5", "sha-1", "sha1", "ssh-rsa"),
    "PQ112": ("des", "rc4", "rc2", "arcfour", "arc4", "blowfish", "bf-cbc", "bf_"),
    "PQ113": ("aes",),
    "PQ114": ("kyber", "dilithium"),
    "PQ116": ("p-384", "p384", "p-521", "p521", "secp384", "secp521", "ecdsa", "ecdh", "ec", "rsa", "genrsa", "genpkey", "ecparam"),
    "PQ117": ("kem", "dsa"),
    "PQ118": ("sha",),
    "PQ201": ("tls", "ssl"),
    "PQ202": ("tls",),
    "PQ203": ("curve", "groups", "curves"),
    "PQ204": ("kem",),
    "PQ301": ("certificate", "openssl", "issuer", "cert-manager", "step-ca", "acmpca", "cabundle", "trust"),
    "PQ401": ("256", "384", "512"),
    "PQ402": ("cosign", "sigstore", "gpg", "signtool", "jarsigner", "codesign", "minisign", "notation", "provenance"),
}


def weak_rsa_blocks(text: str, lowered: Optional[str] = None) -> Iterable[Tuple[int, Rule, str]]:
    hay = text.lower() if lowered is None else lowered
    if "rsa" not in hay:
        return
    for match in _WEAK_RSA_BLOCK.finditer(text):
        name = match.lastgroup or "a"
        yield text.count("\n", 0, match.start(name)) + 1, _PQ101_RULE, f"RSA {match.group(name)}"


def match_rules(text: str, profile: str, lines: Optional[Sequence[str]] = None,
                lowered: Optional[str] = None) -> Iterable[Tuple[int, Rule, str]]:
    """(line number, rule, matched text) for every rule hit in ``text`` (comments already removed)."""
    hay = text.lower() if lowered is None else lowered
    active_rules = [
        rule for rule in RULES
        if profile in rule.severity
        and (rule.rule_id not in _RULE_HINTS or any(hint in hay for hint in _RULE_HINTS[rule.rule_id]))
    ]
    if not active_rules:
        return
    all_lines = text.split("\n") if lines is None else lines
    for index, line in enumerate(all_lines):
        if not line:
            continue
        hits: List[Tuple[Rule, str]] = []
        for rule in active_rules:
            match = rule.pattern.search(line)
            if not match:
                continue
            skip = rule.skip_if.get(profile) if rule.skip_if else None
            if skip is not None:
                start = index
                end = index + 1 + rule.skip_window
                if any(skip.search(near) for near in all_lines[start:end]):
                    continue
            hits.append((rule, _matched_text(line, match)))
        covered = any(rule.rule_id in CLASSICAL_RULES for rule, _ in hits)
        for rule, matched in hits:
            if not (covered and rule.rule_id == "PQ116"):
                yield index + 1, rule, matched


def scan(project_path: str, profile: str = "commercial", path_filter=None, only: Sequence[str] = ()) -> Dict[str, Any]:
    project = Path(project_path).resolve()
    if path_filter is None:
        from audit_common import PathFilter
        path_filter = PathFilter(project)
    only = [scope for scope in (normalize_scope(project, p) for p in only) if scope]
    findings: List[Dict[str, Any]] = []
    pqc_present: List[Dict[str, Any]] = []
    trust: List[Dict[str, Any]] = []
    libraries: List[Dict[str, Any]] = []
    runtimes: List[Dict[str, Any]] = []
    lockfiles: List[str] = []
    gaps: List[str] = []
    counts = {"code": 0, "config": 0, "doc": 0, "manifest": 0}
    # The walk applies .gitignore unless --no-gitignore.
    private_key_label = (
        "Private key file in the project"
        + (", not ignored by git" if getattr(path_filter, "gitignore", True) else " (.gitignore not applied: --no-gitignore)")
        + " (kind from its name or PEM label; key material never printed)"
    )

    for path in path_filter.walk(project):
        if (path.name == SELF_PATH.name and path.resolve() == SELF_PATH) or path.is_symlink():
            continue
        rel = path.relative_to(project).as_posix()
        if not _in_scope(rel, only):
            continue
        kind = file_kind(path)
        manifest = is_manifest(path)
        is_runtime_file = path.name in {".nvmrc", ".node-version"} or path.name.startswith("Dockerfile") or path.name == "Containerfile"
        if manifest:
            try:
                libs, rts = scan_manifest(path, rel)
                counts["manifest"] += 1
            except OSError as error:
                gaps.append(f"{rel}: {error}")
                libs, rts = [], []
            libraries.extend(libs)
            runtimes.extend(rts)
            for lib in libs:
                if lib["library"] in UNMAINTAINED:
                    findings.append(_finding(5, "vulnerability", "PQ501", "Unmaintained cryptography library",
                                             "high", rel, 0, lib["library"], "test" if is_test_path(rel) else "config"))
        if is_runtime_file:
            try:
                runtimes.extend(scan_runtime_file(path, rel))
            except OSError as error:
                gaps.append(f"{rel}: {error}")
        if kind is None:
            continue
        if kind == "doc":
            if not manifest:  # requirements*.txt was read above as a manifest
                counts["doc"] += 1
            continue
        if kind == "lockfile":
            lockfiles.append(rel)
            continue
        if kind == "trust":
            item = trust_material(path, rel)
            trust.append(item)
            if item["kind"] in {"private-key", "ssh-private-key"}:
                findings.append(_finding(1, "vulnerability", "PQ115", private_key_label,
                                         "critical", rel, 0, item["kind"], "test" if is_test_path(rel) else "config"))
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                gaps.append(f"{rel}: larger than 2 MB, not read")
                continue
            raw_bytes = path.read_bytes()
            if b"\0" in raw_bytes[:8192]:
                gaps.append(f"{rel}: binary or UTF-16 content, not read")
                continue
            enc = "utf-16" if raw_bytes[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
            text = raw_bytes.decode(enc, errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        except OSError as error:
            gaps.append(f"{rel}: {error}")
            continue
        counts[kind] += 1
        context = "test" if is_test_path(rel) else kind
        body = without_disabled(without_comments(text, path, kind))
        body_lower = body.lower()
        body_lines = body.split("\n")
        seen = set()
        for number, rule, matched in itertools.chain(
            match_rules(body, profile, lines=body_lines, lowered=body_lower),
            weak_rsa_blocks(body, lowered=body_lower),
        ):
            key = (number, rule.rule_id)
            if key in seen:
                continue
            seen.add(key)
            findings.append(_finding(rule.action, rule.kind, rule.rule_id, rule.label,
                                     rule.severity[profile], rel, number, matched, context))
        if any(tok in body_lower for tok in ("kem", "dsa", "xmss", "lms")):
            for number, line in enumerate(body_lines, 1):
                match = PQC_PRESENT.search(line)
                if match:
                    pqc_present.append({"file": rel, "line": number, "match": match.group(0), "context": context})

    for runtime in runtimes:
        if runtime["runtime"] == "go" and runtime["note"].startswith("below"):
            findings.append(_finding(5, "lead", "PQ502", "Go below 1.24: no hybrid ML-KEM default in crypto/tls",
                                     "low", runtime["file"], 0, f"go {runtime['declared']}",
                                     "test" if is_test_path(runtime["file"]) else "config"))

    findings.sort(key=lambda f: (-SEVERITY_RANK[f["severity"]], f["context"] == "test", f["action"], f["file"], f["line"]))
    for index, finding in enumerate(findings, 1):
        finding["id"] = f"PQ-F{index:03d}"
    summary: Dict[str, Any] = {level: 0 for level in SEVERITY_RANK}
    for finding in findings:
        summary[finding["severity"]] += 1
    summary["total"] = len(findings)
    summary["in_tests"] = sum(1 for f in findings if f["context"] == "test")
    summary["by_action"] = {str(a): sum(1 for f in findings if f["action"] == a) for a in ACTIONS}
    nothing = counts["code"] + counts["config"] + counts["manifest"] == 0 and not trust and not libraries and not runtimes
    if nothing and gaps:
        more = f"; {len(gaps) - 1} more in gaps" if len(gaps) > 1 else ""
        summary["status"] = f"SKIPPED (no file could be read: {gaps[0]}{more})"
    elif nothing:
        summary["status"] = "SKIPPED (no source, configuration, manifest or certificate file to scan)"
    else:
        summary["status"] = "REVIEW" if findings else "NO LEADS"
    return {
        "tool": "pqc_audit",
        "project": str(project),
        "profile": profile,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": only or ["."],
        "scanned": {"code_files": counts["code"], "config_files": counts["config"],
                    "manifests": counts["manifest"], "documents_not_read": counts["doc"], "lockfiles_listed": len(lockfiles)},
        "summary": summary,
        "findings": findings,
        "pqc_present": pqc_present,
        "trust_material": trust,
        "crypto_libraries": libraries,
        "runtimes": runtimes,
        "lockfiles": lockfiles,
        "gaps": gaps,
        "actions": {str(k): v for k, v in ACTIONS.items()},
        "not_covered": [
            "live endpoints (negotiated TLS groups are confirmed in a handshake, never by this scan)",
            "contents of certificates, keys and keystores (algorithm and size need the owner or a read-only openssl command)",
            "infrastructure outside the repository (load balancers, CDN, HSM/KMS, vendor products)",
            "cryptography the rules do not name (numeric identifiers, wrappers, less common APIs): no leads is not no cryptography",
        ],
    }


def _finding(action: int, kind: str, rule_id: str, label: str, severity: str, rel: str, line: int,
             matched: str, context: str) -> Dict[str, Any]:
    return {"action": action, "kind": kind, "rule": rule_id, "label": label, "severity": severity,
            "file": rel, "line": line, "match": matched, "context": context}


def should_fail(report: Dict[str, Any], threshold: str) -> bool:
    if threshold == "none":
        return False
    rank = SEVERITY_RANK[threshold]
    return any(f["context"] != "test" and SEVERITY_RANK[f["severity"]] >= rank for f in report["findings"])


def print_summary(report: Dict[str, Any], excluded: str) -> None:
    summary = report["summary"]
    print(f"\n{'=' * 60}\nPost-quantum inventory: {report['project']}\nProfile: {report['profile']}\n{'=' * 60}")
    print(excluded)
    scanned = report["scanned"]
    print(f"Status: {summary['status']}")
    print(f"Files: {scanned['code_files']} code, {scanned['config_files']} configuration, {scanned['manifests']} dependency manifests, "
          f"{scanned['documents_not_read']} documents not read, {scanned['lockfiles_listed']} lockfiles listed")
    print(f"Findings: {summary['total']} ({summary['in_tests']} in tests)")
    for level in ("critical", "high", "medium", "low", "info"):
        print(f"  {level}: {summary[level]}")
    for action, title in ACTIONS.items():
        print(f"  action {action} ({title}): {summary['by_action'][str(action)]}")
    for finding in report["findings"][:40]:
        where = f"{finding['file']}:{finding['line']}" if finding["line"] else finding["file"]
        print(f"  - {finding['id']} [{finding['severity']}] A{finding['action']} {where} {finding['label']} ({finding['match']})"
              + (" [test]" if finding["context"] == "test" else ""))
    if len(report["findings"]) > 40:
        print(f"  ... {len(report['findings']) - 40} more in the JSON output")
    print(f"Post-quantum algorithms already present: {len(report['pqc_present'])}")
    print(f"Trust material: {len(report['trust_material'])} file(s); crypto libraries: {len(report['crypto_libraries'])}; "
          f"runtime declarations: {len(report['runtimes'])}")
    for gap in report["gaps"]:
        print(f"  gap: {gap}")
    print("=" * 60)


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Static post-quantum cryptography inventory (leads, not verdicts)")
    parser.add_argument("project_path", nargs="?", default=".", help="Project directory to scan")
    parser.add_argument("--profile", choices=PROFILES, default="commercial")
    parser.add_argument("--only", action="append", default=[], metavar="PATH",
                        help="Limit the scan to this path, relative to the project (repeatable)")
    parser.add_argument("--output", choices=["json", "summary"], default="json")
    parser.add_argument("--report", metavar="FILE",
                        help="Also write the JSON report to FILE (UTF-8; parent folders are created)")
    parser.add_argument("--fail-on", choices=["none", "low", "medium", "high", "critical"], default="none",
                        help="Exit 1 when a finding outside test files is at or above this severity (default: none)")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project = Path(args.project_path).resolve()
    if not project.is_dir():
        print(json.dumps({"error": f"Directory not found: {project}"}))
        return EXIT_USAGE
    for value in args.only:
        try:
            scope = normalize_scope(project, value)
        except ValueError as error:
            print(json.dumps({"error": str(error)}))
            return EXIT_USAGE
        if not (project / scope).exists():
            print(json.dumps({"error": f"--only path not found: {value}"}))
            return EXIT_USAGE
    path_filter = path_filter_from_args(project, args)
    report = scan(str(project), args.profile, path_filter, args.only)
    report["excluded"] = path_filter.describe()
    if args.report:
        target = Path(args.report)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
        except OSError as error:  # a folder, a read-only file, a parent that is a file
            print(json.dumps({"error": f"--report cannot be written: {error}"}))
            return EXIT_USAGE
    if args.output == "summary":
        print_summary(report, report["excluded"])
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["summary"]["status"].startswith("SKIPPED"):
        return EXIT_SKIPPED
    return EXIT_FAIL if should_fail(report, args.fail_on) else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
